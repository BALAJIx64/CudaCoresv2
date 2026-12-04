"""Shared online/offline inference-time feature extraction (zero future or ground-truth leakage)."""

from __future__ import annotations

from collections import Counter, deque
from math import sqrt
from typing import Any

import numpy as np

FEATURE_SCHEMA_VERSION = "1.0.0"

FEATURE_COLUMNS: list[str] = [
    # Current traffic features
    "vehicle_count",
    "arrival_rate_veh_h",
    "departure_rate_veh_h",
    "queue_length_vehicles",
    "mean_speed_mps",
    "speed_std_mps",
    "occupancy_ratio",
    "waiting_time_s",
    "residual_capacity",
    "congestion_pressure",
    "road_open_flag",
    "signal_is_green",
    "phase_elapsed_s",
    "phase_remaining_s",
    # Temporal features (strictly backward-looking)
    "lag_queue_1",
    "lag_queue_3",
    "rolling_mean_queue_5",
    "rolling_std_queue_5",
    "queue_growth_rate",
    "speed_change_rate",
    "arrival_departure_imbalance",
    "discharge_change_rate",
    "time_since_observable_disruption_s",
    # Spatial features
    "upstream_demand_veh",
    "downstream_max_occ",
    "downstream_min_residual",
    "neighbor_mean_speed_mps",
    "in_degree",
    "out_degree",
    "road_length_m",
    "lane_count",
    "capacity_vehicles",
    # Context features
    "heavy_vehicle_ratio",
    "emergency_present",
    "is_ai_injector",
    "recent_applied_interventions",
    "observation_valid",
]

TARGET_COLUMNS: list[str] = [
    "target_queue_10s",
    "target_queue_30s",
    "target_queue_60s",
    "target_travel_time_10s",
    "target_congestion_pressure_10s",
    "target_downstream_risk_10s",
    "target_spillback_10s",
]


class RollingFeatureExtractor:
    """Maintains bounded per-road backward-looking windows for both offline datasets and live agents."""

    def __init__(self, maxlen: int = 12) -> None:
        self._road_hist: dict[str, deque[dict[str, float]]] = {}
        self._disruption_onset: dict[str, float] = {}
        self._maxlen = maxlen

    def extract(
        self,
        world: Any,
        active_interventions_by_road: dict[str, int] | None = None,
    ) -> dict[str, dict[str, float]]:
        s = world.snapshot
        now = s.simulation_time_s
        interventions = active_interventions_by_road or {}
        is_ai = 1.0 if s.management_mode.value == "AI_INJECTOR" else 0.0

        veh_speeds_by_road: dict[str, list[float]] = {}
        heavy_by_road: Counter[str] = Counter()
        em_by_road: Counter[str] = Counter()
        total_by_road: Counter[str] = Counter()
        for v in s.vehicles:
            if v.state == "arrived":
                continue
            total_by_road[v.road_id] += 1
            veh_speeds_by_road.setdefault(v.road_id, []).append(v.speed_mps)
            if v.vehicle_class in ("bus", "lorry"):
                heavy_by_road[v.road_id] += 1
            if v.vehicle_class in ("ambulance", "police"):
                em_by_road[v.road_id] += 1

        sig_by_junc = {sig.junction_id: sig for sig in s.signal_states}
        jstate_by_junc = {js.junction_id: js for js in s.junction_states}
        green_roads = self._green_roads(world, sig_by_junc, jstate_by_junc)

        features_by_road: dict[str, dict[str, float]] = {}
        for rid in world.road_ids:
            road = world.roads[rid]
            rd = world.readings.get(rid)
            temp = world.temporal.get(rid)
            open_state = world.road_open(rid)
            valid = 1.0 if (rd is not None and rd.queue is not None) else 0.0

            q_val = float(rd.queue) if (rd and rd.queue is not None) else np.nan
            spd_val = float(rd.speed) if (rd and rd.speed is not None) else np.nan
            occ_val = float(rd.occupancy) if (rd and rd.occupancy is not None) else np.nan
            res_val = float(rd.residual) if (rd and rd.residual is not None) else np.nan
            arr_rate = float(temp.rolling_arrival_rate_veh_h) if (temp and temp.rolling_arrival_rate_veh_h is not None) else 0.0
            dep_rate = float(temp.rolling_departure_rate_veh_h) if (temp and temp.rolling_departure_rate_veh_h is not None) else 0.0
            wait_s = float(temp.avg_waiting_time_s) if (temp and temp.avg_waiting_time_s is not None) else 0.0
            pressure = (
                (q_val / max(1, road.capacity_vehicles)) * (1.0 + (rd.congestion or 0.0))
                if (rd and rd.queue is not None and rd.congestion is not None)
                else np.nan
            )

            v_spds = veh_speeds_by_road.get(rid, [])
            spd_std = float(np.std(v_spds)) if len(v_spds) >= 2 else 0.0

            to_j = road.to_junction_id
            jstate = jstate_by_junc.get(to_j)
            is_green = 1.0 if (to_j not in world.groups or rid in green_roads) else 0.0
            elapsed_s = float(jstate.phase_elapsed_s) if jstate else 0.0
            rem_s = float(jstate.phase_remaining_s) if (jstate and jstate.phase_remaining_s is not None) else 0.0

            # Spatial neighborhood
            inc_roads = world._incoming_roads.get(road.from_junction_id, ())
            out_roads = world._outgoing_roads.get(to_j, ())
            up_dem = float(sum(world.temporal[r].instantaneous_vehicles for r in inc_roads if r in world.temporal))
            ds_occs = [world.readings[r].occupancy for r in out_roads if r in world.readings and world.readings[r].occupancy is not None]
            ds_res = [world.readings[r].residual for r in out_roads if r in world.readings and world.readings[r].residual is not None]
            nb_spds = [world.readings[r].speed for r in list(inc_roads) + list(out_roads) if r in world.readings and world.readings[r].speed is not None]

            # Disruption timer from observable behavior only
            is_abn = (open_state is False) or (
                is_green > 0.5 and rd is not None and rd.congestion is not None and rd.congestion >= 0.75 and (rd.occupancy or 0.0) >= 0.5
            )
            if is_abn:
                self._disruption_onset.setdefault(rid, now)
                disrupt_dur = now - self._disruption_onset[rid]
            else:
                self._disruption_onset.pop(rid, None)
                disrupt_dur = 0.0

            hist = self._road_hist.setdefault(rid, deque(maxlen=self._maxlen))
            lag1_q = hist[-1]["q"] if len(hist) >= 1 else q_val
            lag3_q = hist[-3]["q"] if len(hist) >= 3 else lag1_q
            recent_qs = [h["q"] for h in list(hist)[-4:] if not np.isnan(h["q"])]
            if not np.isnan(q_val):
                recent_qs.append(q_val)
            rm_q = float(np.mean(recent_qs)) if recent_qs else np.nan
            rs_q = float(np.std(recent_qs)) if len(recent_qs) >= 2 else 0.0

            dt_prev = max(1e-3, now - hist[-1]["t"]) if hist else 1.0
            q_growth = (q_val - hist[-1]["q"]) / dt_prev if (hist and not np.isnan(q_val) and not np.isnan(hist[-1]["q"])) else 0.0
            spd_chg = (spd_val - hist[-1]["spd"]) / dt_prev if (hist and not np.isnan(spd_val) and not np.isnan(hist[-1]["spd"])) else 0.0
            dep_chg = (dep_rate - hist[-1]["dep"]) / dt_prev if hist else 0.0

            if not np.isnan(q_val) and not np.isnan(spd_val):
                hist.append({"t": now, "q": q_val, "spd": spd_val, "dep": dep_rate})

            n_tot = total_by_road[rid]
            in_deg, out_deg = world._road_degree[rid]
            features_by_road[rid] = {
                "vehicle_count": float(temp.instantaneous_vehicles if temp else n_tot),
                "arrival_rate_veh_h": arr_rate,
                "departure_rate_veh_h": dep_rate,
                "queue_length_vehicles": q_val,
                "mean_speed_mps": spd_val,
                "speed_std_mps": round(spd_std, 4),
                "occupancy_ratio": occ_val,
                "waiting_time_s": wait_s,
                "residual_capacity": res_val,
                "congestion_pressure": pressure,
                "road_open_flag": 1.0 if open_state is True else (0.0 if open_state is False else -1.0),
                "signal_is_green": is_green,
                "phase_elapsed_s": elapsed_s,
                "phase_remaining_s": rem_s,
                "lag_queue_1": lag1_q,
                "lag_queue_3": lag3_q,
                "rolling_mean_queue_5": rm_q,
                "rolling_std_queue_5": rs_q,
                "queue_growth_rate": round(q_growth, 4),
                "speed_change_rate": round(spd_chg, 4),
                "arrival_departure_imbalance": round(arr_rate - dep_rate, 2),
                "discharge_change_rate": round(dep_chg, 2),
                "time_since_observable_disruption_s": round(disrupt_dur, 2),
                "upstream_demand_veh": up_dem,
                "downstream_max_occ": float(max(ds_occs)) if ds_occs else np.nan,
                "downstream_min_residual": float(min(ds_res)) if ds_res else np.nan,
                "neighbor_mean_speed_mps": float(np.mean(nb_spds)) if nb_spds else np.nan,
                "in_degree": float(in_deg),
                "out_degree": float(out_deg),
                "road_length_m": float(road.length_m),
                "lane_count": float(road.lane_count),
                "capacity_vehicles": float(road.capacity_vehicles),
                "heavy_vehicle_ratio": (heavy_by_road[rid] / n_tot) if n_tot > 0 else 0.0,
                "emergency_present": 1.0 if em_by_road[rid] > 0 else 0.0,
                "is_ai_injector": is_ai,
                "recent_applied_interventions": float(interventions.get(rid, 0)),
                "observation_valid": valid,
            }
        return features_by_road

    @staticmethod
    def _green_roads(world: Any, sig_by_junc: dict, jstate_by_junc: dict) -> set[str]:
        green: set[str] = set()
        for jid, group in world.groups.items():
            st = jstate_by_junc.get(jid)
            sig = sig_by_junc.get(jid)
            if (
                st
                and sig
                and st.active_phase_id == sig.phase_id
                and set(sig.state_string) <= set("rRGg")
                and (set(sig.state_string) & set("gG"))
            ):
                for phase in group.phases:
                    if phase.phase_id == sig.phase_id:
                        green.update(world.movements[m].from_road_id for m in phase.movement_ids)
        return green

