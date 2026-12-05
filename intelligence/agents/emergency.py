"""Emergency Agent: corridor priority and blocked-route handling for ambulance and police vehicles."""

from __future__ import annotations

from typing import Any

from intelligence.agents.base import BaseSpecializedAgent, identifier
from intelligence.routing.routes import RouteEvaluator
from shared.constants import MessageType
from shared.contracts import AgentObservation, InterventionProposal


class EmergencyAgent(BaseSpecializedAgent):
    agent_id = "emergency_agent"
    role = "Emergency Agent"
    responsibility = (
        "Monitors active ambulance and police vehicles, plans legal priority corridors, "
        "and enforces human-approval gating for all emergency interventions."
    )

    def __init__(self) -> None:
        super().__init__()
        self.active_targets: dict[tuple[str, str], tuple[str, float | None]] = {}
        self.rejected_cooldowns: dict[tuple[str, str], float] = {}

    def receive(self, msg) -> bool:
        if not super().receive(msg):
            return False
        if "target" in msg.payload:
            key = tuple(msg.payload["target"])
            status = msg.payload.get("status", "")
            if status in (
                "awaiting approval",
                "submitted",
                "received",
                "accepted",
                "scheduled",
                "execution unconfirmed after expiry",
                "applied",
            ):
                self.active_targets[key] = (msg.correlation_id, msg.payload.get("cooldown_until_s"))
                self.rejected_cooldowns.pop(key, None)
            elif status == "rejected":
                if self.active_targets.get(key, (None, None))[0] == msg.correlation_id:
                    del self.active_targets[key]
                self.rejected_cooldowns[key] = msg.simulation_time_s + 8.0
            elif self.active_targets.get(key, (None, None))[0] == msg.correlation_id:
                del self.active_targets[key]
        return True

    def propose(
        self,
        world: Any,
        capabilities: Any,
        forecasts: dict[str, float],
        risks: dict[str, float],
        reserved: dict[str, int],
        busy_signals: set[str] | None = None,
    ) -> tuple[list[tuple[InterventionProposal, float]], list]:
        s = world.snapshot
        t0 = self.begin_cycle(s.simulation_time_s)
        self.active_targets = {
            k: owner for k, owner in self.active_targets.items() if owner[1] is None or owner[1] > s.simulation_time_s
        }
        self.rejected_cooldowns = {
            k: until for k, until in self.rejected_cooldowns.items() if until > s.simulation_time_s
        }
        proposed_signals_this_cycle: set[str] = set()
        busy = busy_signals or set()
        proposals: list[tuple[InterventionProposal, float]] = []
        messages = []
        try:
            emergency_vehs = [
                v for v in s.vehicles if v.state != "arrived" and v.vehicle_class in ("ambulance", "police")
            ]
            self.observation = AgentObservation(
                observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.agent_id),
                agent_id=self.agent_id,
                junction_id=None,
                simulation_time_s=s.simulation_time_s,
                local_road_states=[r for r in s.road_states if r.observable],
                network_context={"sequence": s.sequence, "active_emergency_vehicles": len(emergency_vehs)},
            )
            self.network_entities = [v.vehicle_id for v in emergency_vehs]

            evaluator = RouteEvaluator(world, forecasts, risks)
            for v in emergency_vehs:
                # 1. Approval-gated emergency reroute if incumbent route is blocked or slow
                if capabilities.supports_vehicle_rerouting and ("vehicle", v.vehicle_id) not in self.active_targets:
                    alt = evaluator.alternatives(v, reserved)
                    if alt:
                        score = 2.0 * float(alt["saving_s"] if alt["saving_s"] is not None else 60.0)
                        roads = sorted(set(alt["old_route"] + alt["route"]))
                        jid = world.roads[v.road_id].to_junction_id
                        pid = identifier(self.observation.observation_id, "em_reroute", v.vehicle_id, alt["route"])
                        prop = InterventionProposal(
                            proposal_id=pid,
                            proposing_agent_id=self.agent_id,
                            affected_road_ids=roads,
                            affected_junction_ids=[jid],
                            action_type="reroute_vehicle",
                            target_parameters=alt,
                            expected_benefit=f"Emergency reroute for {v.vehicle_id} ({v.vehicle_class.value})"[:256],
                            estimated_downstream_impact=f"Corridor {', '.join(alt['route'][1:])}".strip()[:256],
                            safety_constraints=["human approval required", "legal emergency lane access"],
                            supporting_observation_ids=[self.observation.observation_id],
                            expires_at_s=s.simulation_time_s + 5.0,
                        )
                        proposals.append((prop, score))

                # 2. Approval-gated emergency signal corridor priority (validated/rejected by SafetyAgent)
                if len(v.remaining_route) < 2:
                    continue
                next_road = v.remaining_route[1]
                cur_road_def = world.roads.get(v.road_id)
                if cur_road_def is None:
                    continue
                jid = cur_road_def.to_junction_id
                group = world.groups.get(jid)
                if (
                    group is None
                    or jid in busy
                    or jid in proposed_signals_this_cycle
                    or ("signal", jid) in self.active_targets
                    or ("signal", jid) in self.rejected_cooldowns
                ):
                    continue
                target_phase = next(
                    (
                        p
                        for p in group.phases
                        if any(
                            world.movements[m].from_road_id == v.road_id and world.movements[m].to_road_id == next_road
                            for m in p.movement_ids
                        )
                    ),
                    None,
                )
                if target_phase is None:
                    continue
                pid = identifier(self.observation.observation_id, "emergency_priority", v.vehicle_id, jid, target_phase.phase_id)
                prop = InterventionProposal(
                    proposal_id=pid,
                    proposing_agent_id=self.agent_id,
                    affected_road_ids=[v.road_id, next_road],
                    affected_junction_ids=[jid],
                    action_type="emergency_priority",
                    target_parameters={
                        "vehicle_id": v.vehicle_id,
                        "corridor_junction_ids": [jid],
                        "target_phase_ids": {jid: target_phase.phase_id},
                        "downstream_road": next_road,
                    },
                    expected_benefit=f"Clear corridor at {jid} ({target_phase.phase_id}) for {v.vehicle_id}"[:256],
                    estimated_downstream_impact=f"Advances {v.vehicle_class.value} onto {next_road}"[:256],
                    safety_constraints=["human approval required", "downstream road capacity >= 1"],
                    supporting_observation_ids=[self.observation.observation_id],
                    expires_at_s=s.simulation_time_s + 10.0,
                )
                proposals.append((prop, 100.0))
                proposed_signals_this_cycle.add(jid)
                messages.append(
                    self.message(
                        "coordinator_agent",
                        "emergency_corridor",
                        MessageType.EMERGENCY_CORRIDOR,
                        {"proposal_id": pid, "vehicle_id": v.vehicle_id, "junction_id": jid, "phase_id": target_phase.phase_id},
                        correlation=pid,
                    )
                )

            self.recent_inputs = {"active_emergency_vehicles": len(emergency_vehs)}
            self.recent_outputs = {"emergency_proposals": len(proposals)}
            self.end_cycle(t0, "active")
            return proposals, messages
        except Exception as exc:
            self.fail_cycle(t0, exc)
            raise
