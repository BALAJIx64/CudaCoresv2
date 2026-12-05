"""Perception Agent: normalizes TrafficSnapshot into validated network & junction observations."""

from __future__ import annotations

from typing import Any

from intelligence.agents.base import BaseSpecializedAgent, identifier
from shared.constants import MessageType
from shared.contracts import AgentObservation


class PerceptionAgent(BaseSpecializedAgent):
    agent_id = "perception_agent"
    role = "Perception Agent"
    responsibility = (
        "Aggregates vehicle, road, lane, and signal telemetry into temporal network and "
        "junction observations while tracking missing frames and discontinuities."
    )

    def __init__(self) -> None:
        super().__init__()
        self._last_emitted_seq: int | None = None

    def run(self, world: Any) -> dict[str, Any]:
        s = world.snapshot
        t0 = self.begin_cycle(s.simulation_time_s)
        try:
            mats = world.matrices()
            observable_roads = [r for r in s.road_states if r.observable]
            abnormal = [
                rid
                for rid, rd in world.readings.items()
                if (rd.congestion is not None and rd.congestion >= 0.65)
                or (rd.occupancy is not None and rd.occupancy >= 0.75)
            ]
            obstructions = [rid for rid in world.road_ids if world.road_open(rid) is False]
            self.observation = AgentObservation(
                observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.agent_id),
                agent_id=self.agent_id,
                junction_id=None,
                simulation_time_s=s.simulation_time_s,
                local_road_states=observable_roads,
                abnormal_measurements=abnormal,
                observable_obstructions=obstructions,
                network_context={
                    "sequence": s.sequence,
                    "is_mock": s.is_mock,
                    "total_active_vehicles": mats["total_active_vehicles"],
                    "missing_sequences": world.missing_sequences,
                    "junction_count": len(world.junction_ids),
                    "road_count": len(world.road_ids),
                },
            )
            self.network_entities = list(world.junction_ids)
            self.recent_inputs = {
                "sequence": s.sequence,
                "vehicles": len(s.vehicles),
                "observable_roads": len(observable_roads),
                "missing_sequences": world.missing_sequences,
            }
            total_arrivals = sum(t.interval_arrivals for t in world.temporal.values())
            total_departures = sum(t.interval_departures for t in world.temporal.values())
            self.recent_outputs = {
                "active_vehicles": mats["total_active_vehicles"],
                "network_mean_speed_mps": mats["network_mean_speed_mps"],
                "interval_arrivals": total_arrivals,
                "interval_departures": total_departures,
                "abnormal_roads": abnormal[:10],
                "blocked_roads": obstructions[:10],
            }
            self.end_cycle(t0, "active")
            return mats
        except Exception as exc:
            self.fail_cycle(t0, exc)
            raise

    def emit_updates(self, world: Any) -> list:
        s = world.snapshot
        if self._last_emitted_seq == s.sequence:
            return []
        self._last_emitted_seq = s.sequence
        payload = {
            "sequence": s.sequence,
            "active_vehicles": self.recent_outputs.get("active_vehicles", 0),
            "abnormal_roads": self.recent_outputs.get("abnormal_roads", []),
            "blocked_roads": self.recent_outputs.get("blocked_roads", []),
        }
        return [
            self.message("incident_agent", "observation_update", MessageType.OBSERVATION_UPDATE, payload),
            self.message("prediction_agent", "observation_update", MessageType.OBSERVATION_UPDATE, payload),
        ]
