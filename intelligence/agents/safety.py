"""Safety Agent: independent pre-execution safety validation and fail-closed rule enforcement."""

from __future__ import annotations

from typing import Any

from intelligence.agents.base import BaseSpecializedAgent, identifier
from intelligence.optimization.signals import signal_option
from intelligence.routing.routes import RouteEvaluator
from intelligence.safety.commands import validate_envelope
from shared.constants import ManagementMode, MessageType
from shared.contracts import AgentObservation


class SafetyAgent(BaseSpecializedAgent):
    agent_id = "safety_agent"
    role = "Safety Agent"
    responsibility = (
        "Validates mode, epoch, freshness, expiry, legal lane routes, lane availability, "
        "residual storage, signal phase bounds, cooldowns, and emergency human approvals."
    )

    def __init__(self) -> None:
        super().__init__()
        self.validated_count = 0
        self.rejected_count = 0

    def validate_proposal(
        self,
        world: Any,
        capabilities: Any,
        review: Any,
        forecasts: dict[str, float],
        risks: dict[str, float],
        reserved: dict[str, int],
        cooldowns: dict[Any, Any],
        pending: dict[str, Any],
        reroute_cooldowns: dict[str, float],
        resource_fn: Any,
        blended_forecasts: dict[str, float] | None = None,
    ) -> str | None:
        s = world.snapshot
        t0 = self.begin_cycle(s.simulation_time_s)
        try:
            self.observation = AgentObservation(
                observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.agent_id),
                agent_id=self.agent_id,
                junction_id=None,
                simulation_time_s=s.simulation_time_s,
                network_context={"sequence": s.sequence, "mode": s.management_mode.value},
            )
            p = review.proposal
            params = p.target_parameters
            reason: str | None = None

            if s.management_mode != ManagementMode.AI_INJECTOR or s.mode_epoch != review.epoch:
                reason = "Management mode or epoch changed"
            elif s.simulation_time_s >= p.expires_at_s:
                reason = "Proposal expired"
            else:
                key, _ = resource_fn(p)
                if key in cooldowns or any(resource_fn(v.proposal)[0] == key for v in pending.values()):
                    reason = "Target reserved or cooling down"
                elif p.action_type == "set_signal_timing":
                    choice = signal_option(world, params["junction_id"], peer_load=forecasts)
                    if not capabilities.supports_signal_timing or not choice or choice["phase_id"] != params["phase_id"]:
                        reason = "Current green phase or downstream clearance unverified"
                    elif params.get("intent") == "upstream_metering":
                        if not choice.get("min_green_s", 3.0) <= params["green_duration_s"] < choice["previous_duration_s"]:
                            reason = "Metered green duration violates minimum green or is not a reduction"
                        elif any(
                            v.road_id in params.get("approach_roads", [])
                            and v.vehicle_class in ("ambulance", "police")
                            and v.state != "arrived"
                            for v in s.vehicles
                        ):
                            reason = "Emergency vehicle on approach precludes upstream metering"
                    else:
                        if not choice["previous_duration_s"] < params["green_duration_s"] <= choice["green_duration_s"]:
                            reason = "Green duration exceeds current pressure or fairness bound"
                        elif any(
                            world.readings[r].residual - reserved[r] <= slots or forecasts.get(r, 0.0) >= 0.9
                            for r, slots in params["receiving_slots"].items()
                        ):
                            reason = "Receiving road lacks spare storage"
                elif p.action_type == "reroute_vehicle":
                    v = next((v for v in s.vehicles if v.vehicle_id == params["vehicle_id"] and v.state != "arrived"), None)
                    evaluator = RouteEvaluator(world, blended_forecasts or forecasts, risks)
                    if not capabilities.supports_vehicle_rerouting or not v or v.remaining_route != params["old_route"]:
                        reason = "Vehicle route or engine capability changed"
                    else:
                        has_blocked = any(world.road_open(r) is False for r in v.remaining_route[1:])
                        if not has_blocked and reroute_cooldowns.get(v.vehicle_id, 0.0) > s.simulation_time_s:
                            reason = "Vehicle reroute cooldown active to prevent oscillation"
                        elif not evaluator.check_path(v, params["route"], reserved):
                            reason = "Route lacks legal continuous lanes or receiving capacity"
                        elif not has_blocked:
                            fresh = evaluator.alternatives(v, reserved)
                            if not fresh or fresh["route"] != params["route"]:
                                reason = "Route no longer meets improvement threshold"
                elif p.action_type == "emergency_priority":
                    if not capabilities.supports_emergency_priority:
                        reason = "Unsupported capability: supports_emergency_priority=False"
                    else:
                        v = next((v for v in s.vehicles if v.vehicle_id == params["vehicle_id"] and v.state != "arrived"), None)
                        if not v or v.vehicle_class not in ("ambulance", "police"):
                            reason = "Emergency vehicle is no longer active"
                        else:
                            ds = params.get("downstream_road")
                            if ds and ds in world.readings and world.readings[ds].residual is not None and world.readings[ds].residual < 1:
                                reason = "Downstream road lacks capacity for emergency priority"
                else:
                    reason = "Unsupported intervention"

            if reason is None:
                self.validated_count += 1
            else:
                self.rejected_count += 1
            self.recent_inputs = {"proposal_id": p.proposal_id, "action_type": p.action_type}
            self.recent_outputs = {
                "verdict": "approved" if reason is None else "rejected",
                "reason": reason,
                "validated_total": self.validated_count,
                "rejected_total": self.rejected_count,
            }
            self.end_cycle(t0, "active")
            return reason
        except Exception as exc:
            self.fail_cycle(t0, exc)
            raise

    def validate_command(self, cmd: Any, fresh_snapshot: Any, capabilities: Any, existing_commands: dict[str, Any]) -> str | None:
        return validate_envelope(cmd, fresh_snapshot, capabilities, existing_commands)

    def emit_verdict(self, decision_id: str, proposal_id: str, reason: str | None) -> Any:
        return self.message(
            "coordinator_agent",
            "safety_validation",
            MessageType.SAFETY_VALIDATION,
            {"decision_id": decision_id, "proposal_id": proposal_id, "approved": reason is None, "reason": reason},
            correlation=decision_id,
        )
