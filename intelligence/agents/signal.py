"""Signal Agent: network-wide adaptive signal timing recommendations across managed junctions."""

from __future__ import annotations

from typing import Any

from intelligence.agents.base import BaseSpecializedAgent, identifier
from intelligence.optimization.signals import signal_option
from shared.constants import MessageType
from shared.contracts import AgentObservation, InterventionProposal


class SignalAgent(BaseSpecializedAgent):
    agent_id = "signal_agent"
    role = "Signal Agent"
    responsibility = (
        "Evaluates queue pressure, downstream storage, and upstream metering across all "
        "signalized managed junctions while leaving phase transitions to the simulator."
    )

    def __init__(self) -> None:
        super().__init__()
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
        reserved: dict[str, int],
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
        signal_junctions = sorted(world.groups.keys())
        try:
            self.observation = AgentObservation(
                observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.agent_id),
                agent_id=self.agent_id,
                junction_id=None,
                simulation_time_s=s.simulation_time_s,
                local_road_states=[r for r in s.road_states if r.observable],
                network_context={"sequence": s.sequence, "signal_junctions": len(signal_junctions)},
            )
            self.network_entities = signal_junctions
            if not capabilities.supports_signal_timing:
                self.recent_inputs = {"signal_junctions": len(signal_junctions), "supports_signal_timing": False}
                self.recent_outputs = {"proposals": 0}
                self.end_cycle(t0, "active")
                return proposals, messages

            f30 = forecasts_30s or {}
            f60 = forecasts_60s or {}
            blended_load = {
                r: max(forecasts.get(r, 0.0), 0.85 * f30.get(r, 0.0), 0.70 * f60.get(r, 0.0))
                for r in set(forecasts) | set(f30) | set(f60)
            }
            for jid in signal_junctions:
                if ("signal", jid) in self.active_targets:
                    continue
                choice = signal_option(world, jid, peer_load=blended_load)
                if not choice:
                    continue
                choice["horizon_used_s"] = 30.0 if any(f30.get(r, 0.0) >= 0.55 for r in choice["downstream"]) else 10.0
                if choice.get("intent") != "upstream_metering" and any(
                    blended_load.get(r, 0.0) >= 0.9 for r in choice["downstream"]
                ):
                    continue
                delta = abs(choice["green_duration_s"] - choice["previous_duration_s"])
                score = float(choice["pressure_vehicles"] * delta)
                roads = sorted(set(choice["approach_roads"] + choice["downstream"]))
                pid = identifier(self.observation.observation_id, "set_signal_timing", jid, choice["phase_id"], choice["green_duration_s"])
                intent = choice.get("intent", "green_extension")
                if intent == "upstream_metering":
                    benefit = (
                        f"Meter {choice['green_duration_s']:.1f}s at {jid} ({choice['phase_id']}) "
                        f"to relieve congested downstream {', '.join(choice['downstream'])}"
                    )
                elif intent == "signal_restoration":
                    benefit = f"Restore {jid} ({choice['phase_id']}) toward default {choice['green_duration_s']:.1f}s"
                else:
                    benefit = f"Extend {jid} ({choice['phase_id']}) to {choice['green_duration_s']:.1f}s for {choice['pressure_vehicles']} queued vehicles"

                prop = InterventionProposal(
                    proposal_id=pid,
                    proposing_agent_id=self.agent_id,
                    affected_road_ids=roads,
                    affected_junction_ids=[jid],
                    action_type="set_signal_timing",
                    target_parameters=choice,
                    expected_benefit=benefit[:256],
                    estimated_downstream_impact=f"Downstream roads: {', '.join(choice['downstream'])}".strip()[:256],
                    safety_constraints=["valid declared phase bounds", "downstream storage checked", "no conflicting emergency"],
                    supporting_observation_ids=[self.observation.observation_id],
                    expires_at_s=s.simulation_time_s + 5.0,
                )
                proposals.append((prop, score))
                messages.append(
                    self.message(
                        "coordinator_agent",
                        "intervention_proposal",
                        MessageType.INTERVENTION_PROPOSAL,
                        {"proposal_id": pid, "action_type": "set_signal_timing", "junction_id": jid, "score": score},
                        correlation=pid,
                    )
                )

            self.recent_inputs = {"signal_junctions": len(signal_junctions), "active_targets": len(self.active_targets)}
            self.recent_outputs = {
                "proposals": len(proposals),
                "proposed_junctions": [p.affected_junction_ids[0] for p, _ in proposals],
            }
            self.end_cycle(t0, "active")
            return proposals, messages
        except Exception as exc:
            self.fail_cycle(t0, exc)
            raise
