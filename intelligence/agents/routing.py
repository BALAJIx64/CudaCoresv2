"""Routing Agent: network-wide legal lane-turn rerouting with anti-oscillation and capacity bounds."""

from __future__ import annotations

from typing import Any

from intelligence.agents.base import BaseSpecializedAgent, identifier
from intelligence.routing.routes import RouteEvaluator
from shared.constants import MessageType
from shared.contracts import AgentObservation, InterventionProposal


class RoutingAgent(BaseSpecializedAgent):
    agent_id = "routing_agent"
    role = "Routing Agent"
    responsibility = (
        "Computes legal lane-connected alternative routes using dynamic storage-penalized "
        "travel costs while bounding diversion rate and preventing route oscillation."
    )

    def __init__(self, max_proposals_per_cycle: int = 8) -> None:
        super().__init__()
        self.max_proposals_per_cycle = max_proposals_per_cycle
        self.active_targets: dict[tuple[str, str], tuple[str, float | None]] = {}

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
        reroute_cooldowns: dict[str, float],
        forecasts_30s: dict[str, float] | None = None,
        forecasts_60s: dict[str, float] | None = None,
    ) -> tuple[list[tuple[InterventionProposal, float]], list]:
        s = world.snapshot
        t0 = self.begin_cycle(s.simulation_time_s)
        self.active_targets = {
            k: owner for k, owner in self.active_targets.items() if owner[1] is None or owner[1] > s.simulation_time_s
        }
        proposals: list[tuple[InterventionProposal, float]] = []
        messages = []
        try:
            self.observation = AgentObservation(
                observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.agent_id),
                agent_id=self.agent_id,
                junction_id=None,
                simulation_time_s=s.simulation_time_s,
                local_road_states=[r for r in s.road_states if r.observable],
                network_context={"sequence": s.sequence, "active_vehicles": len(s.vehicles)},
            )
            if not capabilities.supports_vehicle_rerouting:
                self.recent_inputs = {"vehicles": len(s.vehicles), "supports_vehicle_rerouting": False}
                self.recent_outputs = {"proposals": 0}
                self.end_cycle(t0, "active")
                return proposals, messages

            f30 = forecasts_30s or {}
            f60 = forecasts_60s or {}
            blended_forecasts = {
                r: round(0.50 * forecasts.get(r, 0.0) + 0.35 * f30.get(r, 0.0) + 0.15 * f60.get(r, 0.0), 4)
                for r in set(forecasts) | set(f30) | set(f60)
            }
            evaluator = RouteEvaluator(world, blended_forecasts, risks)
            candidates: list[tuple[InterventionProposal, float]] = []
            for v in s.vehicles:
                if v.state == "arrived" or ("vehicle", v.vehicle_id) in self.active_targets:
                    continue
                # Emergency vehicle itineraries are coordinated by EmergencyAgent.
                if v.vehicle_class in ("ambulance", "police"):
                    continue
                has_blocked = any(world.road_open(r) is False for r in v.remaining_route[1:])
                if not has_blocked and reroute_cooldowns.get(v.vehicle_id, 0.0) > s.simulation_time_s:
                    continue
                alt = evaluator.alternatives(v, reserved)
                if not alt:
                    continue
                score = float(alt["saving_s"] if alt["saving_s"] is not None else 60.0)
                roads = sorted(set(alt["old_route"] + alt["route"]))
                junc_id = world.roads[v.road_id].to_junction_id
                pid = identifier(self.observation.observation_id, "reroute", v.vehicle_id, alt["route"])
                prop = InterventionProposal(
                    proposal_id=pid,
                    proposing_agent_id=self.agent_id,
                    affected_road_ids=roads,
                    affected_junction_ids=[junc_id],
                    action_type="reroute_vehicle",
                    target_parameters=alt,
                    expected_benefit=(
                        f"Bypass blocked road(s) {', '.join(alt['closed_incumbent_roads'])}"
                        if alt["closed_incumbent_roads"]
                        else f"Save {score:.1f}s estimated travel time for {v.vehicle_id}"
                    )[:256],
                    estimated_downstream_impact=f"Diverts onto {', '.join(alt['route'][1:])}".strip()[:256],
                    safety_constraints=["legal lane-turn continuity", "class permitted", "residual capacity reserved"],
                    supporting_observation_ids=[self.observation.observation_id],
                    expires_at_s=s.simulation_time_s + 5.0,
                )
                candidates.append((prop, score))

            candidates.sort(
                key=lambda item: (
                    not bool(item[0].target_parameters.get("closed_incumbent_roads")),
                    -item[1],
                    item[0].target_parameters.get("cost_s", 0.0),
                    item[0].proposal_id,
                )
            )
            any_blocked = any(world.road_open(r) is False for r in world.road_ids)
            limit = max(16, self.max_proposals_per_cycle) if any_blocked else self.max_proposals_per_cycle
            proposals = candidates[:limit]
            self.network_entities = sorted({r for p, _ in proposals for r in p.affected_road_ids})
            for prop, score in proposals:
                messages.append(
                    self.message(
                        "coordinator_agent",
                        "intervention_proposal",
                        MessageType.INTERVENTION_PROPOSAL,
                        {
                            "proposal_id": prop.proposal_id,
                            "action_type": "reroute_vehicle",
                            "vehicle_id": prop.target_parameters["vehicle_id"],
                            "score": score,
                        },
                        correlation=prop.proposal_id,
                    )
                )
            self.recent_inputs = {"vehicles_scanned": len(s.vehicles), "risk_roads": len(risks)}
            self.recent_outputs = {"candidate_reroutes": len(candidates), "selected_proposals": len(proposals)}
            self.end_cycle(t0, "active")
            return proposals, messages
        except Exception as exc:
            self.fail_cycle(t0, exc)
            raise
