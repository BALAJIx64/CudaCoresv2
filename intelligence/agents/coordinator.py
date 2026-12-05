"""Coordinator Agent (8th specialized agent): arbitrates proposals, conflicts, safety, and execution."""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any

from intelligence.agents.base import BaseSpecializedAgent, identifier
from intelligence.agents.emergency import EmergencyAgent
from intelligence.agents.incident import IncidentAgent
from intelligence.agents.perception import PerceptionAgent
from intelligence.agents.prediction import PredictionAgent
from intelligence.agents.routing import RoutingAgent
from intelligence.agents.safety import SafetyAgent
from intelligence.agents.signal import SignalAgent
from intelligence.ml.features import RollingFeatureExtractor
from shared.constants import AuthorizationStatus as Auth, CommandStatus, ManagementMode, MessageType
from shared.contracts import (
    AgentMessage,
    AgentObservation,
    DecisionRecord,
    EmergencyPriorityCommand,
    RerouteVehicleCommand,
    SetSignalTimingCommand,
)


@dataclass
class Review:
    record: DecisionRecord
    proposal: object
    epoch: int
    evidence: dict
    command: object = None
    ack: object = None
    history: list = field(default_factory=list)
    measured: dict | None = None
    awaiting_feedback: bool = False

    def report(self) -> dict[str, Any]:
        return dict(
            record=self.record,
            proposal=self.proposal,
            evidence=self.evidence,
            command=self.command,
            acknowledgement=self.ack,
            history=self.history,
            measured=self.measured,
        )


class CoordinatorAgent(BaseSpecializedAgent):
    agent_id = "coordinator_agent"
    role = "Coordinator Agent"
    responsibility = (
        "Arbitrates proposals from Signal, Routing, and Emergency agents using Incident "
        "and Prediction urgency, resolves conflicts, invokes Safety Agent, and tracks execution."
    )

    def __init__(self, world: Any, engine: Any, emit: Any) -> None:
        super().__init__()
        self.world, self.engine, self.emit = world, engine, emit
        self.caps = engine.get_capabilities()

        self.perception_agent = PerceptionAgent()
        self.incident_agent = IncidentAgent()
        self.prediction_agent = PredictionAgent()
        self.signal_agent = SignalAgent()
        self.routing_agent = RoutingAgent()
        self.emergency_agent = EmergencyAgent()
        self.safety_agent = SafetyAgent()
        self.feature_extractor = RollingFeatureExtractor()
        self.agents: dict[str, BaseSpecializedAgent] = {
            "perception_agent": self.perception_agent,
            "incident_agent": self.incident_agent,
            "prediction_agent": self.prediction_agent,
            "signal_agent": self.signal_agent,
            "routing_agent": self.routing_agent,
            "emergency_agent": self.emergency_agent,
            "safety_agent": self.safety_agent,
            "coordinator_agent": self,
        }

        self.messages: deque[AgentMessage] = deque(maxlen=512)
        self.decisions: dict[str, Review] = {}
        self.cooldowns: dict[Any, tuple[float, list[str]]] = {}
        self.reroute_cooldowns: dict[str, float] = {}
        self.applied = 0
        self.rejected = 0
        self.last_evaluation: tuple[int, float] | None = None
        self.commands: dict[str, Review] = {}
        self.pending: dict[str, Review] = {}
        self.approvals: dict[str, Review] = {}
        self.outcomes: dict[str, Review] = {}

    def deliver(self, msg: AgentMessage) -> None:
        self.messages.append(msg)
        recipient = self.agents.get(msg.recipient_id)
        if recipient is not None:
            recipient.receive(msg)
        self.emit("agent_message", msg)

    def reservations(self, exclude: Any = None) -> Counter:
        reserved = Counter()
        for key, (until, roads) in self.cooldowns.items():
            if key != exclude and until > self.world.snapshot.simulation_time_s:
                reserved.update(roads)
        for review in self.pending.values():
            key, roads = self.resource(review.proposal)
            if key != exclude and key not in self.cooldowns:
                reserved.update(roads)
        return reserved

    @staticmethod
    def resource(p: Any) -> tuple[tuple[str, str], list[str]]:
        params = p.target_parameters
        if p.action_type == "reroute_vehicle":
            return ("vehicle", params["vehicle_id"]), [r for r in params["route"][1:] if r not in params["old_route"]]
        if p.action_type == "emergency_priority":
            return ("signal", params["corridor_junction_ids"][0]), [params["downstream_road"]]
        return ("signal", params["junction_id"]), list(Counter(params["receiving_slots"]).elements())

    def safety(self, review: Review) -> str | None:
        return self.safety_agent.validate_proposal(
            world=self.world,
            capabilities=self.caps,
            review=review,
            forecasts=self.prediction_agent.storage_ratio_map(),
            risks=self.incident_agent.risk_map(),
            reserved=self.reservations(),
            cooldowns=self.cooldowns,
            pending=self.pending,
            reroute_cooldowns=self.reroute_cooldowns,
            resource_fn=self.resource,
            blended_forecasts=getattr(self, "_cycle_blended_forecasts", None),
        )

    def feedback(self, review: Review, kind: str) -> None:
        p = review.proposal
        proposer_id = p.proposing_agent_id if p.proposing_agent_id in self.agents else "signal_agent"
        status = review.record.outcome or review.record.authorization_status.value
        target, _ = self.resource(p)
        msg_type = (
            MessageType.APPROVAL_REQUEST
            if kind == "authorization_requested"
            else MessageType.EXECUTION_ACKNOWLEDGEMENT
            if kind == "execution_feedback"
            else MessageType.COORDINATION_DIRECTIVE
        )
        msg = AgentMessage(
            message_id=identifier(review.record.decision_id, kind, status),
            sender_agent_id=self.agent_id,
            recipient_id=proposer_id,
            message_type=msg_type,
            simulation_time_s=self.world.snapshot.simulation_time_s,
            correlation_id=review.record.decision_id,
            evidence_refs=p.supporting_observation_ids,
            payload=dict(
                kind=kind,
                status=status,
                road_ids=p.affected_road_ids,
                target=target,
                cooldown_until_s=self.cooldowns.get(target, (None,))[0],
            ),
        )
        proposer = self.agents[proposer_id]
        if proposer.receive(msg):
            self.deliver(msg)
            proposer.feedback_log.append(dict(decision_id=review.record.decision_id, status=status))
        self.emit("decision_record", review.report())

    def cycle(self) -> None:
        s = self.world.snapshot
        t0 = self.begin_cycle(s.simulation_time_s)
        try:
            self.reconcile()
            for k, (until, _) in list(self.cooldowns.items()):
                if until <= s.simulation_time_s:
                    del self.cooldowns[k]
            for rev in list(self.approvals.values()):
                if rev.epoch != s.mode_epoch or s.simulation_time_s >= rev.proposal.expires_at_s:
                    self.reject(rev, "Approval expired or mode changed")

            # Always run perception on every new frame; throttle full optimization/proposal cycle to >=2s.
            self.perception_agent.run(self.world)
            if self.last_evaluation and self.last_evaluation[0] == s.mode_epoch and s.simulation_time_s - self.last_evaluation[1] < 2.0:
                self.end_cycle(t0, "active")
                return
            self.last_evaluation = (s.mode_epoch, s.simulation_time_s)

            for msg in self.perception_agent.emit_updates(self.world):
                self.deliver(msg)

            active_roads = {
                r
                for rev in list(self.pending.values()) + list(self.outcomes.values())
                for r in rev.proposal.affected_road_ids
            }
            applied_by_road: dict[str, int] = {}
            for rev in self.decisions.values():
                if rev.ack and rev.ack.status == CommandStatus.APPLIED:
                    for r in rev.proposal.affected_road_ids:
                        applied_by_road[r] = applied_by_road.get(r, 0) + 1
            features_by_road = self.feature_extractor.extract(self.world, applied_by_road)

            for msg in self.incident_agent.run(self.world, active_roads=active_roads, features_by_road=features_by_road):
                self.deliver(msg)
            for msg in self.prediction_agent.run(self.world, features_by_road=features_by_road):
                self.deliver(msg)

            cap_req = self.signal_agent.message(
                "prediction_agent",
                "capacity_request",
                MessageType.CAPACITY_REQUEST,
                {"road_ids": list(self.world.road_ids[:16])},
            )
            self.deliver(cap_req)
            cap_rep = self.prediction_agent.message(
                "signal_agent",
                "capacity_response",
                MessageType.CAPACITY_RESPONSE,
                {"predicted_storage_ratio": self.prediction_agent.storage_ratio_map()},
                correlation=cap_req.correlation_id,
            )
            self.deliver(cap_rep)

            self.observation = AgentObservation(
                observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.agent_id),
                agent_id=self.agent_id,
                junction_id=None,
                simulation_time_s=s.simulation_time_s,
                network_context={"sequence": s.sequence, "mode": s.management_mode.value},
            )
            self.network_entities = list(self.world.junction_ids)

            if s.management_mode == ManagementMode.MANUAL:
                self.recent_inputs = {"mode": "MANUAL", "disruptions": len(self.incident_agent.risk_map())}
                self.recent_outputs = {"actuated": 0, "reason": "MANUAL mode — observation & forecasting only"}
                self.end_cycle(t0, "active")
                return

            forecasts = self.prediction_agent.storage_ratio_map(10.0)
            forecasts_30s = self.prediction_agent.storage_ratio_map(30.0)
            forecasts_60s = self.prediction_agent.storage_ratio_map(60.0)
            self._cycle_blended_forecasts = {
                r: round(0.50 * forecasts.get(r, 0.0) + 0.35 * forecasts_30s.get(r, 0.0) + 0.15 * forecasts_60s.get(r, 0.0), 4)
                for r in set(forecasts) | set(forecasts_30s) | set(forecasts_60s)
            }
            risks = self.incident_agent.risk_map()
            reserved = self.reservations()
            busy_signals = {k[1] for k in self.cooldowns if k[0] == "signal"} | {
                self.resource(r.proposal)[0][1]
                for r in list(self.pending.values()) + list(self.approvals.values())
                if self.resource(r.proposal)[0][0] == "signal"
            }

            em_props, em_msgs = self.emergency_agent.propose(
                self.world, self.caps, forecasts, risks, reserved, busy_signals=busy_signals
            )
            sig_props, sig_msgs = self.signal_agent.propose(
                self.world, self.caps, forecasts, reserved, forecasts_30s=forecasts_30s, forecasts_60s=forecasts_60s
            )
            rt_props, rt_msgs = self.routing_agent.propose(
                self.world, self.caps, forecasts, risks, reserved, self.reroute_cooldowns,
                forecasts_30s=forecasts_30s, forecasts_60s=forecasts_60s,
            )
            for msg in em_msgs + sig_msgs + rt_msgs:
                self.deliver(msg)

            candidates = em_props + sig_props + rt_props

            def collaborative_utility(item: tuple[Any, float]) -> tuple[bool, bool, float, float, str]:
                proposal, score = item
                params = proposal.target_parameters
                is_emergency = proposal.action_type == "emergency_priority" or proposal.proposing_agent_id == "emergency_agent"
                is_blocked = bool(params.get("closed_incumbent_roads"))
                urgency_bonus = 15.0 * max((risks.get(r, 0.0) for r in proposal.affected_road_ids), default=0.0)
                spill_penalty = 20.0 if any(forecasts_30s.get(r, 0.0) >= 0.85 for r in proposal.affected_road_ids) else 0.0
                utility = score + urgency_bonus - spill_penalty
                return (not is_emergency, not is_blocked, -utility, params.get("cost_s", 0.0), proposal.proposal_id)

            seen_resources: set[tuple[str, str]] = set()
            for proposal, score in sorted(candidates, key=collaborative_utility):
                res_key, _ = self.resource(proposal)
                if res_key in seen_resources:
                    self.deliver(
                        self.message(
                            proposal.proposing_agent_id,
                            "conflict_detected",
                            MessageType.CONFLICT_DETECTED,
                            {"proposal_id": proposal.proposal_id, "target": res_key, "reason": "Higher-priority proposal selected for target"},
                            correlation=proposal.proposal_id,
                        )
                    )
                    continue
                seen_resources.add(res_key)
                self.consider(proposal, score)

            self.recent_inputs = {"mode": "AI_INJECTOR", "proposals_received": len(candidates)}
            self.recent_outputs = {"applied": self.applied, "rejected": self.rejected, "pending_approvals": len(self.approvals)}
            self.end_cycle(t0, "active")
        except Exception as exc:
            self.fail_cycle(t0, exc)
            raise

    def consider(self, p: Any, score: float) -> None:
        s = self.world.snapshot
        decision_id = identifier(s.run_id, p.proposal_id)
        if decision_id in self.decisions:
            return
        emergency = p.action_type == "emergency_priority" or any(
            v.vehicle_id == p.target_parameters.get("vehicle_id") and v.vehicle_class in ("ambulance", "police")
            for v in s.vehicles
        )
        fc_map = {
            r: self.prediction_agent.trackers[r].forecasts[10.0].queue_vehicles
            for r in p.affected_road_ids
            if r in self.prediction_agent.trackers and 10.0 in self.prediction_agent.trackers[r].forecasts
        }
        hyps = [
            self.incident_agent.trackers[r].hypothesis
            for r in p.affected_road_ids
            if r in self.incident_agent.trackers and self.incident_agent.trackers[r].hypothesis
        ]
        record = DecisionRecord(
            decision_id=decision_id,
            run_id=s.run_id,
            simulation_time_s=s.simulation_time_s,
            agent_id=p.proposing_agent_id,
            observation_ids=p.supporting_observation_ids,
            forecasts=fc_map,
            candidate_alternatives=["retain current policy", p.action_type],
            evaluation_scores={"retain current policy": 0.0, p.action_type: float(score)},
            safety_checks=["validation pending"],
            selected_intervention=p.action_type,
            authorization_status=Auth.PENDING_APPROVAL if emergency else Auth.AUTONOMOUS_APPROVED,
        )
        obs_ref = self.agents[p.proposing_agent_id].observation if p.proposing_agent_id in self.agents else self.observation
        review = Review(
            record,
            p,
            s.mode_epoch,
            dict(
                observation=obs_ref,
                sequence=s.sequence,
                hypotheses=hyps,
                spare_vehicles={r: getattr(self.world.readings.get(r), "residual", None) for r in p.affected_road_ids},
                message_ids=[m.message_id for m in self.messages if m.correlation_id in (decision_id, p.proposal_id)],
            ),
        )
        self.decisions[decision_id] = review
        review.history.append("proposed")
        reason = self.safety(review)
        self.deliver(self.safety_agent.emit_verdict(decision_id, p.proposal_id, reason))
        if reason:
            return self.reject(review, reason)
        review.record.safety_checks = [
            "mode, epoch and expiry valid",
            "target available",
            "downstream storage checked",
            "continuous class-permitted route"
            if p.action_type == "reroute_vehicle"
            else "current phase, clearance and duration bounds checked",
        ]
        review.history.append("validated")
        if emergency:
            self.approvals[decision_id] = review
            review.record.outcome = "awaiting approval"
            self.feedback(review, "authorization_requested")
        else:
            self.execute(review)

    def reject(self, review: Review, reason: str) -> None:
        self.rejected += 1
        record = review.record
        self.approvals.pop(record.decision_id, None)
        record.rejected_alternatives = [review.proposal.action_type]
        record.rejection_reasons = {review.proposal.action_type: reason}
        record.selected_intervention = "retain current policy"
        record.outcome = "rejected"
        record.safety_checks.append(reason)
        review.history.append("rejected")
        self.feedback(review, "decision")

    def authorize(self, decision_id: str, approved: bool) -> dict[str, Any]:
        review = self.decisions[decision_id]
        if review.record.outcome != "awaiting approval":
            raise ValueError("Decision is no longer pending approval")
        self.approvals.pop(decision_id, None)
        if not approved:
            review.record.authorization_status = Auth.HUMAN_REJECTED
            self.reject(review, "Operator rejected proposal")
        else:
            review.record.authorization_status = Auth.HUMAN_APPROVED
            self.execute(review)
        return review.report()

    def execute(self, review: Review) -> None:
        reason = self.safety(review)
        if reason:
            return self.reject(review, reason)
        s, p = self.world.snapshot, review.proposal
        fields = dict(
            command_id=identifier(review.record.decision_id, "command"),
            run_id=s.run_id,
            mode_epoch=s.mode_epoch,
            issuing_component=self.agent_id,
            expected_state_sequence=s.sequence,
            expires_at_s=p.expires_at_s,
            authorization_status=review.record.authorization_status,
        )
        data = p.target_parameters
        if p.action_type == "reroute_vehicle":
            cmd = RerouteVehicleCommand(**fields, vehicle_id=data["vehicle_id"], new_route_road_ids=data["route"])
        elif p.action_type == "emergency_priority":
            cmd = EmergencyPriorityCommand(
                **fields,
                vehicle_id=data["vehicle_id"],
                corridor_junction_ids=data["corridor_junction_ids"],
                target_phase_ids=data["target_phase_ids"],
            )
        else:
            cmd = SetSignalTimingCommand(
                **fields,
                junction_id=data["junction_id"],
                phase_id=data["phase_id"],
                green_duration_s=data["green_duration_s"],
            )
        reason = self.safety_agent.validate_command(cmd, self.engine.get_snapshot(), self.caps, self.commands)
        if reason:
            return self.reject(review, reason)
        review.command = cmd
        review.record.command_id = cmd.command_id
        review.record.outcome = "submitted"
        review.history.extend(["authorized", "submitted"])
        self.commands[cmd.command_id] = self.pending[cmd.command_id] = review
        self.feedback(review, "decision")
        self.acknowledge(review, self.engine.submit_command(cmd))

    def acknowledge(self, review: Review, ack: Any) -> None:
        if ack is None:
            return
        if ack.command_id != review.command.command_id or ack.run_id != self.world.run_id:
            raise ValueError("Simulator acknowledgement identity mismatch")
        if review.ack:
            if review.ack.status == ack.status:
                return
            if not ack.is_valid_transition(review.ack.status, ack.status):
                raise ValueError("Invalid simulator acknowledgement transition")
        review.ack = ack
        review.record.outcome = ack.status.value
        review.history.append(ack.status.value)
        self.emit("command_acknowledgement", ack)
        if ack.is_terminal:
            self.pending.pop(ack.command_id, None)
        if ack.status == CommandStatus.APPLIED:
            self.applied += 1
            key, roads = self.resource(review.proposal)
            duration = review.proposal.target_parameters.get("cycle_s", 30.0)
            self.cooldowns[key] = (ack.timestamp_s + duration, roads)
            if review.proposal.action_type == "reroute_vehicle":
                self.reroute_cooldowns[review.proposal.target_parameters["vehicle_id"]] = ack.timestamp_s + 20.0
            self.outcomes[ack.command_id] = review
        elif ack.is_terminal:
            self.rejected += 1
        self.feedback(review, "execution_feedback")

    def reconcile(self) -> None:
        s = self.world.snapshot
        for cmd_id, review in list(self.pending.items()):
            self.acknowledge(review, self.engine.get_command_status(cmd_id))
            if cmd_id in self.pending and s.simulation_time_s > review.command.expires_at_s and not review.awaiting_feedback:
                review.awaiting_feedback = True
                review.record.outcome = "execution unconfirmed after expiry"
                self.feedback(review, "execution_feedback")
        for cmd_id, review in list(self.outcomes.items()):
            if s.simulation_time_s < review.ack.timestamp_s + 10.0:
                continue
            p = review.proposal.target_parameters
            queues = {r: getattr(self.world.readings.get(r), "queue", None) for r in review.proposal.affected_road_ids}
            vehicle = next((v for v in s.vehicles if v.vehicle_id == p.get("vehicle_id")), None)
            signal = next((j for j in s.junction_states if j.junction_id == p.get("junction_id")), None)
            review.measured = dict(
                observed_at_s=s.simulation_time_s,
                queue_vehicles=queues,
                observed_route=vehicle.remaining_route if vehicle else None,
                observed_signal=signal.model_dump() if signal else None,
                is_mock=s.is_mock,
            )
            review.history.append("outcome sampled")
            self.emit("decision_record", review.report())
            del self.outcomes[cmd_id]
