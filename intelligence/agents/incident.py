"""Incident Agent: detects disruptions from observable traffic behaviour without private ground truth."""

from __future__ import annotations

from collections import deque
from typing import Any

from intelligence.agents.base import BaseSpecializedAgent, identifier
from intelligence.ml.inference import SafeMLIncidentClassifier
from shared.constants import MessageType
from shared.contracts import AgentObservation


class RoadIncidentTracker:
    """Tracks observable disruption lifecycle on a single road."""

    def __init__(self) -> None:
        self.slow_since: float | None = None
        self.hypothesis: dict[str, Any] | None = None
        self.lifecycle_stage: str = "normal"
        self.recoveries: deque[dict[str, Any]] = deque(maxlen=16)
        self.last_time: float | None = None

    def observe(
        self,
        sim_time_s: float,
        reading: Any,
        road: Any,
        temporal: Any,
        road_open: bool | None,
        downstream_occ: float | None,
        discharge_expected: bool = True,
        active_intervention: bool = False,
    ) -> str | None:
        prev_stage = self.lifecycle_stage
        if self.last_time is not None and sim_time_s <= self.last_time:
            return None
        gap = self.last_time is not None and sim_time_s - self.last_time > 10.0
        self.last_time = sim_time_s
        blocked = road_open is False
        if gap or (not blocked and (reading is None or reading.queue is None)):
            self.slow_since = self.hypothesis = None
            self.lifecycle_stage = "normal"
            return None

        slow = reading is not None and reading.congestion is not None and reading.congestion >= 0.8
        occupied = reading is not None and reading.occupancy is not None and reading.occupancy >= 0.6
        low_discharge = (
            reading is not None
            and reading.flow is not None
            and reading.flow < 180.0 * road.lane_count
        ) or (
            temporal is not None
            and reading is not None
            and reading.queue is not None
            and temporal.rolling_departure_rate_veh_h is not None
            and temporal.rolling_departure_rate_veh_h < 120.0 * road.lane_count
            and reading.queue > 0
        )
        imbalance = (
            temporal is not None
            and temporal.instantaneous_vehicles > 0
            and temporal.avg_waiting_time_s is not None
            and temporal.avg_waiting_time_s >= 12.0
            and (downstream_occ is None or downstream_occ < 0.5)
        )

        disrupted_signal = blocked or (
            discharge_expected and slow and occupied and low_discharge and reading is not None and (reading.queue or 0) > 0
        ) or (discharge_expected and imbalance and slow)

        if disrupted_signal:
            if self.slow_since is None:
                self.slow_since = sim_time_s
            duration = sim_time_s - self.slow_since
            if blocked or duration >= 6.0:
                severity = 1.0 if blocked else min(1.0, (reading.occupancy if reading else None) or 0.75)
                evidence = 1.0 if blocked else min(1.0, 0.6 + duration / 60.0)
                self.hypothesis = {
                    "kind": "road_closure_or_blockage" if blocked else "persistent_abnormal_slowdown",
                    "road_id": road.road_id,
                    "detected_at_s": self.hypothesis["detected_at_s"] if self.hypothesis else sim_time_s,
                    "onset_s": self.slow_since,
                    "severity_ratio": round(severity, 3),
                    "evidence_score": round(evidence, 3),
                    "uncertainty": round(max(0.05, 1.0 - evidence), 3),
                    "speed_mps": reading.speed if reading else None,
                    "occupancy_ratio": reading.occupancy if reading else None,
                    "flow_veh_h": reading.flow if reading else None,
                }
                self.lifecycle_stage = "active_intervention" if active_intervention else "persistent_disruption"
            else:
                self.lifecycle_stage = "emerging_abnormality"
        elif discharge_expected:
            if self.hypothesis is not None and None not in (reading.speed, reading.occupancy, reading.flow):
                self.recoveries.append({**self.hypothesis, "recovered_at_s": sim_time_s})
                self.lifecycle_stage = "recovery"
            elif prev_stage == "recovery":
                self.lifecycle_stage = "resolved"
            else:
                self.lifecycle_stage = "normal"
            self.slow_since = None
            self.hypothesis = None
        elif self.hypothesis is None:
            # Normal red-signal waiting: do not misclassify stationary queue during red phase.
            self.slow_since = None
            self.lifecycle_stage = "normal"
        elif active_intervention:
            self.lifecycle_stage = "active_intervention"

        return self.lifecycle_stage if self.lifecycle_stage != prev_stage else None


class IncidentAgent(BaseSpecializedAgent):
    agent_id = "incident_agent"
    role = "Incident Agent"
    responsibility = (
        "Detects emerging disruptions, persistent slowdowns, and road closures purely from "
        "observable traffic behaviour while distinguishing normal red-signal queues."
    )

    def __init__(self, ml_classifier: SafeMLIncidentClassifier | None = None) -> None:
        super().__init__()
        self.trackers: dict[str, RoadIncidentTracker] = {}
        self.ml_classifier = ml_classifier if ml_classifier is not None else SafeMLIncidentClassifier()

    def run(
        self,
        world: Any,
        active_roads: set[str] | None = None,
        features_by_road: dict[str, dict[str, float]] | None = None,
    ) -> list:
        s = world.snapshot
        t0 = self.begin_cycle(s.simulation_time_s)
        active_roads = active_roads or set()
        messages = []
        try:
            ml_scores = self.ml_classifier.score_batch(world.road_ids, features_by_road) if features_by_road else {}
            green_roads = self._green_approach_roads(world)
            sig_juncs = {g for g in world.groups}
            transitions: list[tuple[str, str, dict[str, Any] | None]] = []
            for rid in world.road_ids:
                road = world.roads[rid]
                tracker = self.trackers.setdefault(rid, RoadIncidentTracker())
                to_j = road.to_junction_id
                discharge_expected = (to_j not in sig_juncs) or (rid in green_roads)
                ds_roads = world._outgoing_roads.get(to_j, ())
                ds_occs = [world.readings[d].occupancy for d in ds_roads if d in world.readings and world.readings[d].occupancy is not None]
                ds_occ = max(ds_occs) if ds_occs else None
                changed = tracker.observe(
                    s.simulation_time_s,
                    world.readings.get(rid),
                    road,
                    world.temporal.get(rid),
                    world.road_open(rid),
                    ds_occ,
                    discharge_expected=discharge_expected,
                    active_intervention=rid in active_roads,
                )
                if tracker.hypothesis is not None and rid in ml_scores:
                    tracker.hypothesis["ml_score"] = ml_scores[rid]
                if changed:
                    transitions.append((rid, changed, tracker.hypothesis))

            active_hypotheses = {
                rid: tr.hypothesis for rid, tr in self.trackers.items() if tr.hypothesis is not None
            }
            stages = {
                rid: tr.lifecycle_stage
                for rid, tr in self.trackers.items()
                if tr.lifecycle_stage != "normal"
            }
            ml_status = self.ml_classifier.status_summary()
            self.observation = AgentObservation(
                observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.agent_id),
                agent_id=self.agent_id,
                junction_id=None,
                simulation_time_s=s.simulation_time_s,
                local_road_states=[r for r in s.road_states if r.road_id in active_hypotheses],
                abnormal_measurements=sorted(stages.keys()),
                observable_obstructions=sorted(rid for rid in world.road_ids if world.road_open(rid) is False),
                network_context={"sequence": s.sequence, "active_disruptions": len(active_hypotheses), "ml_mode": ml_status["mode"]},
            )
            self.network_entities = sorted(active_hypotheses.keys())
            self.recent_inputs = {"roads_evaluated": len(world.road_ids), "green_approaches": len(green_roads), "ml_mode": ml_status["mode"]}
            self.recent_outputs = {
                "active_disruptions": len(active_hypotheses),
                "non_normal_roads": stages,
                "hypotheses": active_hypotheses,
                "ml_status": ml_status,
                "top_ml_scores": dict(sorted(ml_scores.items(), key=lambda x: -x[1])[:5]),
            }
            for rid, stage, hyp in transitions:
                if stage in ("persistent_disruption", "emerging_abnormality"):
                    messages.append(
                        self.message(
                            "coordinator_agent",
                            "incident_alert",
                            MessageType.INCIDENT_ALERT,
                            {"road_id": rid, "stage": stage, "hypothesis": hyp},
                        )
                    )
                elif stage in ("recovery", "resolved"):
                    messages.append(
                        self.message(
                            "coordinator_agent",
                            "recovery_update",
                            MessageType.RECOVERY_UPDATE,
                            {"road_id": rid, "stage": stage},
                        )
                    )
            self.end_cycle(t0, "active")
            return messages
        except Exception as exc:
            self.fail_cycle(t0, exc)
            raise

    @staticmethod
    def _green_approach_roads(world: Any) -> set[str]:
        s = world.snapshot
        green: set[str] = set()
        jstates = {j.junction_id: j for j in s.junction_states}
        signals = {sig.junction_id: sig for sig in s.signal_states}
        for jid, group in world.groups.items():
            st = jstates.get(jid)
            sig = signals.get(jid)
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

    def risk_map(self) -> dict[str, float]:
        return {
            rid: tr.hypothesis["evidence_score"]
            for rid, tr in self.trackers.items()
            if tr.hypothesis is not None
        }
