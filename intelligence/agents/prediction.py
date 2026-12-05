"""Prediction Agent: multi-horizon statistical queue, travel time, and spillback forecasting."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from math import sqrt
from statistics import mean
from typing import Any, Protocol

import numpy as np

from intelligence.agents.base import BaseSpecializedAgent, identifier
from intelligence.ml.inference import SafeMLForecaster
from shared.constants import MessageType
from shared.contracts import AgentObservation


@dataclass(frozen=True)
class HorizonForecast:
    made_at_s: float
    horizon_s: float
    queue_vehicles: float
    persistence_queue_vehicles: float
    growth_veh_s: float
    predicted_storage_ratio: float
    travel_time_s: float | None
    spillback_risk: float
    residual_error_vehicles: float
    samples: int


class PredictorProtocol(Protocol):
    """Clean interface allowing future trained ML models to drop into PredictionAgent."""

    def predict(self, samples: list[tuple[float, float]], reading: Any, road: Any, temporal: Any, horizon_s: float) -> HorizonForecast: ...


class StatisticalConservationPredictor:
    """Linear queue regression blended with conservation arrival/departure balance."""

    def predict(self, samples: list[tuple[float, float]], reading: Any, road: Any, temporal: Any, horizon_s: float) -> HorizonForecast:
        arr = np.array(samples, dtype=float)
        times = arr[:, 0] - arr[-1, 0]
        queues = arr[:, 1]
        slope = 0.0
        fit_rmse = 0.0
        if len(times) >= 2:
            slope, intercept = np.polyfit(times, queues, 1)
            fit_rmse = float(np.sqrt(np.mean((queues - (slope * times + intercept)) ** 2)))
        if temporal is not None and temporal.rolling_arrival_rate_veh_h is not None and temporal.rolling_departure_rate_veh_h is not None:
            conservation_slope = (temporal.rolling_arrival_rate_veh_h - temporal.rolling_departure_rate_veh_h) / 3600.0
            blended_slope = 0.65 * float(slope) + 0.35 * conservation_slope
        else:
            blended_slope = float(slope)
        estimate = max(0.0, float(reading.queue) + blended_slope * horizon_s)
        ratio = min(1.0, estimate / max(1, road.capacity_vehicles))
        travel = reading.cost
        if travel is not None and reading.flow:
            travel = max(road.length_m / road.speed_limit_mps, travel + (estimate - reading.queue) * 3600.0 / reading.flow)
        spillback = min(1.0, max(ratio, (reading.occupancy or 0.0)))
        return HorizonForecast(
            made_at_s=float(samples[-1][0]),
            horizon_s=horizon_s,
            queue_vehicles=round(estimate, 3),
            persistence_queue_vehicles=float(reading.queue),
            growth_veh_s=round(blended_slope, 4),
            predicted_storage_ratio=round(ratio, 4),
            travel_time_s=round(travel, 2) if travel is not None else None,
            spillback_risk=round(spillback, 4),
            residual_error_vehicles=round(fit_rmse, 3),
            samples=len(times),
        )


class RoadMultiHorizonTracker:
    def __init__(self, horizons: tuple[float, ...], predictor: PredictorProtocol) -> None:
        self.horizons = horizons
        self.predictor = predictor
        self.samples: deque[tuple[float, float]] = deque(maxlen=16)
        self.pending: dict[float, deque[HorizonForecast]] = {h: deque() for h in horizons}
        self.abs_errors: dict[float, deque[float]] = {h: deque(maxlen=120) for h in horizons}
        self.sq_errors: dict[float, deque[float]] = {h: deque(maxlen=120) for h in horizons}
        self.persistence_abs_errors: dict[float, deque[float]] = {h: deque(maxlen=120) for h in horizons}
        self.forecasts: dict[float, HorizonForecast] = {}
        self.last_time: float | None = None

    def observe(
        self,
        sim_time_s: float,
        reading: Any,
        road: Any,
        temporal: Any,
        ml_queues: dict[float, float] | None = None,
    ) -> None:
        if self.last_time is not None and sim_time_s <= self.last_time:
            return
        gap = self.last_time is not None and sim_time_s - self.last_time > max(self.horizons)
        self.last_time = sim_time_s
        if gap or reading is None or reading.queue is None:
            self.samples.clear()
            for q in self.pending.values():
                q.clear()
            self.forecasts.clear()
        if reading is None or reading.queue is None:
            return
        for h in self.horizons:
            pq = self.pending[h]
            while pq and pq[0].made_at_s + h <= sim_time_s:
                prior = pq.popleft()
                if sim_time_s - prior.made_at_s - h <= 2.0:
                    err = abs(reading.queue - prior.queue_vehicles)
                    self.abs_errors[h].append(err)
                    self.sq_errors[h].append(err * err)
                    self.persistence_abs_errors[h].append(abs(reading.queue - prior.persistence_queue_vehicles))
        self.samples.append((sim_time_s, float(reading.queue)))
        sample_list = list(self.samples)
        for h in self.horizons:
            fc = self.predictor.predict(sample_list, reading, road, temporal, h)
            if ml_queues and h in ml_queues:
                ml_q = round(max(0.0, float(ml_queues[h])), 3)
                ratio = min(1.0, ml_q / max(1, road.capacity_vehicles))
                travel = fc.travel_time_s
                if reading.cost is not None and reading.flow:
                    travel = round(max(road.length_m / road.speed_limit_mps, reading.cost + (ml_q - reading.queue) * 3600.0 / reading.flow), 2)
                fc = HorizonForecast(
                    made_at_s=fc.made_at_s,
                    horizon_s=h,
                    queue_vehicles=ml_q,
                    persistence_queue_vehicles=fc.persistence_queue_vehicles,
                    growth_veh_s=fc.growth_veh_s,
                    predicted_storage_ratio=round(ratio, 4),
                    travel_time_s=travel,
                    spillback_risk=round(min(1.0, max(ratio, reading.occupancy or 0.0)), 4),
                    residual_error_vehicles=fc.residual_error_vehicles,
                    samples=fc.samples,
                )
            self.forecasts[h] = fc
            self.pending[h].append(fc)

    def report(self) -> dict[str, Any]:
        primary = self.forecasts.get(self.horizons[0])
        metrics = {}
        for h in self.horizons:
            errs = self.abs_errors[h]
            sq = self.sq_errors[h]
            perr = self.persistence_abs_errors[h]
            metrics[f"{int(h)}s"] = {
                "mae_vehicles": round(mean(errs), 3) if errs else None,
                "rmse_vehicles": round(sqrt(mean(sq)), 3) if sq else None,
                "persistence_mae_vehicles": round(mean(perr), 3) if perr else None,
                "evaluated_samples": len(errs),
            }
        return {
            "forecast": asdict(primary) if primary else None,
            "horizons": {f"{int(h)}s": asdict(fc) for h, fc in self.forecasts.items()},
            "queue_mae_vehicles": metrics[f"{int(self.horizons[0])}s"]["mae_vehicles"],
            "accuracy_by_horizon": metrics,
        }


class PredictionAgent(BaseSpecializedAgent):
    agent_id = "prediction_agent"
    role = "Prediction Agent"
    responsibility = (
        "Forecasts 10 s, 30 s, and 60 s queue growth, travel times, and spillback risk "
        "across the network and tracks MAE/RMSE against persistence baselines."
    )

    def __init__(
        self,
        horizons: tuple[float, ...] = (10.0, 30.0, 60.0),
        predictor: PredictorProtocol | None = None,
        ml_forecaster: SafeMLForecaster | None = None,
    ) -> None:
        super().__init__()
        self.horizons = horizons
        self.predictor = predictor or StatisticalConservationPredictor()
        self.ml_forecaster = ml_forecaster if ml_forecaster is not None else SafeMLForecaster()
        self.trackers: dict[str, RoadMultiHorizonTracker] = {}
        self._last_alert_seq: int = -10

    def run(self, world: Any, features_by_road: dict[str, dict[str, float]] | None = None) -> list:
        s = world.snapshot
        t0 = self.begin_cycle(s.simulation_time_s)
        messages = []
        try:
            ml_preds = (
                self.ml_forecaster.predict_batch(world.road_ids, features_by_road)
                if features_by_road
                else {}
            )
            high_risk: dict[str, float] = {}
            for rid in world.road_ids:
                tr = self.trackers.setdefault(rid, RoadMultiHorizonTracker(self.horizons, self.predictor))
                road_ml = {h: preds[rid] for h, preds in ml_preds.items() if rid in preds}
                tr.observe(s.simulation_time_s, world.readings.get(rid), world.roads[rid], world.temporal.get(rid), ml_queues=road_ml or None)
                fc10 = tr.forecasts.get(self.horizons[0])
                if fc10 and fc10.spillback_risk >= 0.8:
                    high_risk[rid] = fc10.spillback_risk

            ml_status = self.ml_forecaster.status_summary()
            self.observation = AgentObservation(
                observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.agent_id),
                agent_id=self.agent_id,
                junction_id=None,
                simulation_time_s=s.simulation_time_s,
                local_road_states=[r for r in s.road_states if r.road_id in high_risk],
                abnormal_measurements=sorted(high_risk.keys()),
                network_context={"sequence": s.sequence, "horizons_s": list(self.horizons), "ml_mode": ml_status["mode"]},
            )
            self.network_entities = sorted(high_risk.keys())
            self.recent_inputs = {"roads_tracked": len(self.trackers), "horizons_s": list(self.horizons), "ml_mode": ml_status["mode"]}
            self.recent_outputs = {
                "high_risk_roads": high_risk,
                "ml_status": ml_status,
                "accuracy_summary": self.accuracy_summary(),
            }
            if high_risk and s.sequence - self._last_alert_seq >= 5:
                self._last_alert_seq = s.sequence
                messages.append(
                    self.message(
                        "coordinator_agent",
                        "forecast_update",
                        MessageType.FORECAST_UPDATE,
                        {"high_risk_roads": high_risk, "horizons_s": list(self.horizons)},
                    )
                )
            self.end_cycle(t0, "active")
            return messages
        except Exception as exc:
            self.fail_cycle(t0, exc)
            raise

    def storage_ratio_map(self, horizon_s: float | None = None) -> dict[str, float]:
        h = horizon_s or self.horizons[0]
        return {
            rid: tr.forecasts[h].predicted_storage_ratio
            for rid, tr in self.trackers.items()
            if h in tr.forecasts
        }

    def accuracy_summary(self) -> dict[str, Any]:
        summary = {}
        for h in self.horizons:
            errs = [e for tr in self.trackers.values() for e in tr.abs_errors[h]]
            sq = [e for tr in self.trackers.values() for e in tr.sq_errors[h]]
            perr = [e for tr in self.trackers.values() for e in tr.persistence_abs_errors[h]]
            summary[f"{int(h)}s"] = {
                "mae_vehicles": round(mean(errs), 3) if errs else None,
                "rmse_vehicles": round(sqrt(mean(sq)), 3) if sq else None,
                "persistence_mae_vehicles": round(mean(perr), 3) if perr else None,
                "samples": len(errs),
            }
        return summary
