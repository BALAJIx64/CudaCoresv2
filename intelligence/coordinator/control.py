"""Run-local coordinator. A bounded greedy selection ranks estimated vehicle-seconds.
Signal score is surplus queue times extra green; routing score is predicted time saved,
doubled for an emergency vehicle. Hard safety gates precede either objective.
"""
from collections import Counter, deque
from dataclasses import dataclass, field

from intelligence.agents.junction import JunctionAgent, identifier
from intelligence.optimization.signals import signal_option
from intelligence.routing.routes import RouteEvaluator
from intelligence.safety.commands import validate_envelope
from shared.constants import AuthorizationStatus as Auth, CommandStatus, ManagementMode
from shared.contracts import (
    AgentMessage,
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

    def report(self):
        return dict(record=self.record, proposal=self.proposal, evidence=self.evidence, command=self.command,
                    acknowledgement=self.ack, history=self.history, measured=self.measured)


class Coordinator:
    def __init__(self, world, engine, emit):
        self.world, self.engine, self.emit = world, engine, emit
        self.caps = engine.get_capabilities()
        junctions = [j.junction_id for j in world.network.junctions if j.is_managed]
        if not self.caps.is_mock and len(junctions) != 8:
            raise ValueError("Production network requires eight managed junctions")
        self.agents = {j: JunctionAgent(world, j) for j in sorted(junctions)}
        self.messages = deque(maxlen=512)
        self.decisions = {}
        self.cooldowns = {}
        self.reroute_cooldowns = {}
        self.applied = 0
        self.rejected = 0
        self.last_evaluation = None
        self.commands = {}
        self.pending = {}
        self.approvals = {}
        self.outcomes = {}

    def deliver(self, msg):
        self.messages.append(msg)
        self.emit("agent_message", msg)

    def exchange(self):
        for j, agent in self.agents.items():
            for n in agent.neighbors:
                peer = self.agents.get(n)
                if not peer:
                    continue
                request = agent.message(peer.id, "capacity_request", "proposal_request", {"roads": list(peer.approaches)})
                if peer.receive(request):
                    self.deliver(request)
                    loads = {r:a.forecast.predicted_storage_ratio for r,a in peer.approaches.items() if a.forecast}
                    reply = peer.message(agent.id, "capacity_response", "observation_share",
                                         {"predicted_storage_ratio": loads}, request.correlation_id)
                    agent.receive(reply)
                    self.deliver(reply)
            for r, a in agent.approaches.items():
                if a.hypothesis:
                    self.deliver(agent.message("coordinator", "slowdown_hypothesis", "congestion_alert",
                                               {"road_id":r, "hypothesis":a.hypothesis}))

    def feedback(self, review, kind):
        p = review.proposal
        agent = self.agents[p.affected_junction_ids[0]]
        status = review.record.outcome or review.record.authorization_status.value
        target, _ = self.resource(p)
        msg = AgentMessage(message_id=identifier(review.record.decision_id, kind, status),
                           sender_agent_id="coordinator", recipient_id=agent.id, message_type="coordination_directive",
                           simulation_time_s=self.world.snapshot.simulation_time_s,
                           correlation_id=review.record.decision_id, evidence_refs=p.supporting_observation_ids,
                           payload=dict(kind=kind, status=status, road_ids=p.affected_road_ids,
                                        target=target, cooldown_until_s=self.cooldowns.get(target,(None,))[0]))
        if agent.receive(msg):
            self.deliver(msg)
            agent.feedback.append(dict(decision_id=review.record.decision_id, status=status))
        self.emit("decision_record", review.report())

    def reservations(self, exclude=None):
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
    def resource(p):
        params = p.target_parameters
        if p.action_type == "reroute_vehicle":
            return ("vehicle", params["vehicle_id"]), [r for r in params["route"][1:] if r not in params["old_route"]]
        if p.action_type == "emergency_priority":
            return ("signal", params["corridor_junction_ids"][0]), [params["downstream_road"]]
        return ("signal", params["junction_id"]), list(Counter(params["receiving_slots"]).elements())

    def safety(self, review):
        w, p = self.world, review.proposal
        s, params = w.snapshot, p.target_parameters
        if s.management_mode != ManagementMode.AI_INJECTOR or s.mode_epoch != review.epoch:
            return "Management mode or epoch changed"
        if s.simulation_time_s >= p.expires_at_s:
            return "Proposal expired"
        key, _ = self.resource(p)
        if (key in self.cooldowns or any(self.resource(v.proposal)[0] == key for v in self.pending.values())):
            return "Target reserved or cooling down"
        reserved = self.reservations()
        forecasts = {r: a.forecast.predicted_storage_ratio for agent in self.agents.values()
                     for r,a in agent.approaches.items() if a.forecast}
        if p.action_type == "set_signal_timing":
            peer_load = self.agents[params["junction_id"]].peer_load if params["junction_id"] in self.agents else {}
            choice = signal_option(w, params["junction_id"], peer_load=peer_load)
            if not self.caps.supports_signal_timing or not choice or choice["phase_id"] != params["phase_id"]:
                return "Current green phase or downstream clearance unverified"
            if params.get("intent") == "upstream_metering":
                if not choice.get("min_green_s", 3.0) <= params["green_duration_s"] < choice["previous_duration_s"]:
                    return "Metered green duration violates minimum green or is not a reduction"
                if any(v.road_id in params.get("approach_roads", []) and v.vehicle_class in ("ambulance", "police")
                       and v.state != "arrived" for v in s.vehicles):
                    return "Emergency vehicle on approach precludes upstream metering"
            else:
                if not choice["previous_duration_s"] < params["green_duration_s"] <= choice["green_duration_s"]:
                    return "Green duration exceeds current pressure or fairness bound"
                if any(w.readings[r].residual-reserved[r] <= slots or forecasts.get(r, 0) >= .9
                       for r,slots in params["receiving_slots"].items()):
                    return "Receiving road lacks spare storage"
        elif p.action_type == "reroute_vehicle":
            v = next((v for v in s.vehicles if v.vehicle_id == params["vehicle_id"] and v.state != "arrived"), None)
            risks = {r:a.hypothesis["evidence_score"] for agent in self.agents.values()
                     for r,a in agent.approaches.items() if a.hypothesis}
            evaluator = RouteEvaluator(w, forecasts, risks)
            if not self.caps.supports_vehicle_rerouting or not v or v.remaining_route != params["old_route"]:
                return "Vehicle route or engine capability changed"
            has_blocked = any(w.road_open(r) is False for r in v.remaining_route[1:])
            if not has_blocked and self.reroute_cooldowns.get(v.vehicle_id, 0.0) > s.simulation_time_s:
                return "Vehicle reroute cooldown active to prevent oscillation"
            if not evaluator.check_path(v, params["route"], reserved):
                return "Route lacks legal continuous lanes or receiving capacity"
            fresh = evaluator.alternatives(v, reserved)
            if not fresh or fresh["route"] != params["route"]:
                return "Route no longer meets improvement threshold"
        elif p.action_type == "emergency_priority":
            if not self.caps.supports_emergency_priority:
                return "Unsupported capability: supports_emergency_priority=False"
            v = next((v for v in s.vehicles if v.vehicle_id == params["vehicle_id"] and v.state != "arrived"), None)
            if not v or v.vehicle_class not in ("ambulance", "police"):
                return "Emergency vehicle is no longer active"
            ds = params.get("downstream_road")
            if ds and ds in w.readings and w.readings[ds].residual is not None and w.readings[ds].residual < 1:
                return "Downstream road lacks capacity for emergency priority"
        else:
            return "Unsupported intervention"
        return None

    def cycle(self):
        s = self.world.snapshot
        self.reconcile()
        for k,(until, _) in list(self.cooldowns.items()):
            if until <= s.simulation_time_s:
                del self.cooldowns[k]
        for rev in list(self.approvals.values()):
            if rev.epoch != s.mode_epoch or s.simulation_time_s >= rev.proposal.expires_at_s:
                self.reject(rev, "Approval expired or mode changed")
        if self.last_evaluation and self.last_evaluation[0] == s.mode_epoch and s.simulation_time_s-self.last_evaluation[1] < 2:
            return
        self.last_evaluation = (s.mode_epoch, s.simulation_time_s)
        active_roads = {
            r
            for rev in list(self.pending.values()) + list(self.outcomes.values())
            for r in rev.proposal.affected_road_ids
        }
        for agent in self.agents.values():
            agent.observe(self.world, active_roads=active_roads)
        self.exchange()
        if s.management_mode == ManagementMode.MANUAL:
            return
        candidates = [item for agent in self.agents.values()
                      for item in agent.candidates(self.world, self.caps, self.reservations())]
        def priority(item):
            proposal, score = item
            params = proposal.target_parameters
            return (not bool(params.get("closed_incumbent_roads")), -score, params.get("cost_s",0), proposal.proposal_id)
        for proposal, score in sorted(candidates, key=priority):
            self.consider(proposal, score)

    def consider(self, p, score):
        s = self.world.snapshot
        agent = self.agents[p.affected_junction_ids[0]]
        decision_id = identifier(s.run_id, p.proposal_id)
        if decision_id in self.decisions:
            return
        self.deliver(agent.message("coordinator", p.action_type, "proposal_request",
                                   {"proposal_id": p.proposal_id, "score": score}, decision_id))
        # Human review for changes to an emergency vehicle itinerary or emergency signal priority.
        emergency = p.action_type == "emergency_priority" or any(
            v.vehicle_id == p.target_parameters.get("vehicle_id") and v.vehicle_class in ("ambulance", "police")
            for v in s.vehicles
        )
        record = DecisionRecord(decision_id=decision_id, run_id=s.run_id, simulation_time_s=s.simulation_time_s,
                                agent_id=agent.id, observation_ids=p.supporting_observation_ids,
                                forecasts={r:a.forecast.queue_vehicles for r,a in agent.approaches.items() if a.forecast},
                                candidate_alternatives=["retain current policy", p.action_type],
                                evaluation_scores={"retain current policy":0, p.action_type:score},
                                safety_checks=["validation pending"], selected_intervention=p.action_type,
                                authorization_status=Auth.PENDING_APPROVAL if emergency else Auth.AUTONOMOUS_APPROVED)
        review = Review(record, p, s.mode_epoch, dict(observation=agent.observation, sequence=s.sequence,
                        hypotheses=[a.hypothesis for a in agent.approaches.values() if a.hypothesis],
                        spare_vehicles={r:getattr(self.world.readings.get(r), "residual", None) for r in p.affected_road_ids},
                        message_ids=[m.message_id for m in self.messages if m.correlation_id in (decision_id, agent.observation.observation_id)]))
        self.decisions[decision_id] = review
        review.history.append("proposed")
        reason = self.safety(review)
        if reason:
            return self.reject(review, reason)
        review.record.safety_checks = ["mode, epoch and expiry valid", "target available", "downstream storage checked",
                                      "continuous class-permitted route" if p.action_type=="reroute_vehicle" else "current phase, clearance and duration bounds checked"]
        review.history.append("validated")
        if emergency:
            self.approvals[decision_id] = review
            review.record.outcome = "awaiting approval"
            self.feedback(review, "authorization_requested")
        else:
            self.execute(review)

    def reject(self, review, reason):
        self.rejected += 1
        record = review.record
        self.approvals.pop(record.decision_id,None)
        record.rejected_alternatives = [review.proposal.action_type]
        record.rejection_reasons = {review.proposal.action_type:reason}
        record.selected_intervention = "retain current policy"
        record.outcome = "rejected"
        record.safety_checks.append(reason)
        review.history.append("rejected")
        self.feedback(review, "decision")

    def authorize(self, decision_id, approved):
        review = self.decisions[decision_id]
        if review.record.outcome != "awaiting approval":
            raise ValueError("Decision is no longer pending approval")
        self.approvals.pop(decision_id,None)
        if not approved:
            review.record.authorization_status = Auth.HUMAN_REJECTED
            self.reject(review, "Operator rejected proposal")
        else:
            review.record.authorization_status = Auth.HUMAN_APPROVED
            self.execute(review)
        return review.report()

    def execute(self, review):
        reason = self.safety(review)
        if reason:
            return self.reject(review, reason)
        s, p = self.world.snapshot, review.proposal
        fields = dict(command_id=identifier(review.record.decision_id, "command"), run_id=s.run_id, mode_epoch=s.mode_epoch,
                      issuing_component="coordinator", expected_state_sequence=s.sequence,
                      expires_at_s=p.expires_at_s, authorization_status=review.record.authorization_status)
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
            cmd = SetSignalTimingCommand(**fields, junction_id=data["junction_id"], phase_id=data["phase_id"],
                                         green_duration_s=data["green_duration_s"])
        reason = validate_envelope(cmd,self.engine.get_snapshot(),self.caps,self.commands)
        if reason:
            return self.reject(review,reason)
        review.command = cmd
        review.record.command_id = cmd.command_id
        review.record.outcome = "submitted"
        review.history.extend(["authorized", "submitted"])
        self.commands[cmd.command_id] = self.pending[cmd.command_id] = review
        self.feedback(review, "decision")
        # An ambiguous delivery must never be retried as a new command.
        self.acknowledge(review, self.engine.submit_command(cmd))

    def acknowledge(self, review, ack):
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
            duration = review.proposal.target_parameters.get("cycle_s", 30.)
            self.cooldowns[key] = (ack.timestamp_s+duration, roads)
            if review.proposal.action_type == "reroute_vehicle":
                self.reroute_cooldowns[review.proposal.target_parameters["vehicle_id"]] = ack.timestamp_s + 20.0
            self.outcomes[ack.command_id] = review
        elif ack.is_terminal:
            self.rejected += 1
        self.feedback(review, "execution_feedback")

    def reconcile(self):
        s = self.world.snapshot
        for cmd_id, review in list(self.pending.items()):
            self.acknowledge(review, self.engine.get_command_status(cmd_id))
            if cmd_id in self.pending and s.simulation_time_s > review.command.expires_at_s and not review.awaiting_feedback:
                review.awaiting_feedback = True
                review.record.outcome = "execution unconfirmed after expiry"
                self.feedback(review, "execution_feedback")
        for cmd_id, review in list(self.outcomes.items()):
            if s.simulation_time_s < review.ack.timestamp_s+10:
                continue
            p = review.proposal.target_parameters
            queues = {r:getattr(self.world.readings.get(r), "queue", None) for r in review.proposal.affected_road_ids}
            vehicle = next((v for v in s.vehicles if v.vehicle_id == p.get("vehicle_id")), None)
            signal = next((j for j in s.junction_states if j.junction_id == p.get("junction_id")), None)
            review.measured = dict(observed_at_s=s.simulation_time_s, queue_vehicles=queues,
                                   observed_route=vehicle.remaining_route if vehicle else None,
                                   observed_signal=signal.model_dump() if signal else None,
                                   is_mock=s.is_mock)
            review.history.append("outcome sampled")
            self.emit("decision_record", review.report())
            del self.outcomes[cmd_id]
