"""Independent local memories and proposals, delivered through contract messages."""
from collections import deque
from uuid import NAMESPACE_URL, uuid5

from shared.contracts import AgentMessage, AgentObservation, InterventionProposal
from intelligence.forecasting.approach import Approach
from intelligence.optimization.signals import signal_option
from intelligence.routing.routes import RouteEvaluator


def identifier(*parts):
    import json
    return uuid5(NAMESPACE_URL, json.dumps(parts, separators=(",", ":"))).hex


class JunctionAgent:
    def __init__(self, world, junction):
        self.junction = junction
        self.id = "agent_"+junction if len(junction) <= 58 else identifier("agent", junction)
        self.approaches = {rid: Approach() for rid, r in world.roads.items() if r.to_junction_id == junction}
        self.neighbors = sorted(set(world.road_graph.predecessors(junction)) | set(world.road_graph.successors(junction)))
        self.inbox = deque(maxlen=64)
        self.outbox = deque(maxlen=64)
        self.feedback = deque(maxlen=32)
        self.targets = {}
        self.peer_load = {}
        self.observation = None

    def observe(self, world, active_roads=None):
        s = world.snapshot
        active_roads = active_roads or set()
        self.peer_load.clear()
        self.targets = {target:owner for target,owner in self.targets.items()
                        if owner[1] is None or owner[1] > s.simulation_time_s}
        self.observation = AgentObservation(
            observation_id=identifier(s.run_id, s.sequence, s.mode_epoch, self.id),
            agent_id=self.id, junction_id=self.junction, simulation_time_s=s.simulation_time_s,
            local_road_states=[r for r in s.road_states if r.observable and r.road_id in self.approaches],
            network_context={"sequence": s.sequence, "is_mock": s.is_mock})
        group = world.groups.get(self.junction)
        green_roads = set()
        if group:
            state = next((j for j in s.junction_states if j.junction_id == self.junction), None)
            signal = next((sig for sig in s.signal_states if sig.junction_id == self.junction), None)
            if (state and signal and state.active_phase_id == signal.phase_id
                    and set(signal.state_string) <= set("rRgG") and set(signal.state_string) & set("gG")):
                green_roads = {world.movements[m].from_road_id for phase in group.phases
                               if phase.phase_id == signal.phase_id for m in phase.movement_ids}
        for rid, model in self.approaches.items():
            model.observe(s.simulation_time_s, world.readings.get(rid), world.roads[rid],
                          discharge_expected=not group or rid in green_roads,
                          active_intervention=rid in active_roads)

    def receive(self, msg):
        if any(m.message_id == msg.message_id for m in self.inbox):
            return False
        self.inbox.append(msg)
        if msg.payload["kind"] == "capacity_response":
            self.peer_load.update(msg.payload["predicted_storage_ratio"])
        if "target" in msg.payload:
            key = tuple(msg.payload["target"])
            status = msg.payload["status"]
            if status in ("awaiting approval","submitted","received","accepted","scheduled",
                          "execution unconfirmed after expiry","applied"):
                self.targets[key] = (msg.correlation_id,msg.payload.get("cooldown_until_s"))
            elif self.targets.get(key,(None,None))[0] == msg.correlation_id:
                del self.targets[key]
        return True

    def message(self, recipient, kind, category, payload, correlation=None):
        obs = self.observation
        msg = AgentMessage(message_id=identifier(obs.observation_id, recipient, kind, correlation, payload),
                           sender_agent_id=self.id, recipient_id=recipient, message_type=category,
                           simulation_time_s=obs.simulation_time_s, correlation_id=correlation or obs.observation_id,
                           payload=dict(kind=kind, junction_id=self.junction, **payload),
                           evidence_refs=[obs.observation_id])
        self.outbox.append(msg)
        return msg

    def candidates(self, world, capabilities, reserved):
        s = world.snapshot
        local = {r: a.forecast.predicted_storage_ratio for r, a in self.approaches.items() if a.forecast}
        risk = {r: a.hypothesis["evidence_score"] for r, a in self.approaches.items() if a.hypothesis}
        routes = RouteEvaluator(world, local | self.peer_load, risk)
        options = []
        if capabilities.supports_signal_timing and ("signal",self.junction) not in self.targets:
            choice = signal_option(world, self.junction, peer_load=self.peer_load)
            if choice and (choice.get("intent") == "upstream_metering"
                           or all(self.peer_load.get(r, 0) < .9 for r in choice["downstream"])):
                delta = abs(choice["green_duration_s"] - choice["previous_duration_s"])
                options.append(("set_signal_timing", choice, choice["approach_roads"]+choice["downstream"],
                                choice["pressure_vehicles"]*delta))
        # Emergency signal priority planning for approaching police/ambulance vehicles
        group = world.groups.get(self.junction)
        if group and ("signal", self.junction) not in self.targets:
            em_vehicles = [
                v for v in s.vehicles
                if v.road_id in self.approaches and v.state != "arrived"
                and v.vehicle_class in ("ambulance", "police") and len(v.remaining_route) >= 2
            ]
            if em_vehicles:
                ev = sorted(em_vehicles, key=lambda v: v.vehicle_id)[0]
                next_road = ev.remaining_route[1]
                target_phase = next(
                    (p for p in group.phases if any(
                        world.movements[m].from_road_id == ev.road_id and world.movements[m].to_road_id == next_road
                        for m in p.movement_ids
                    )),
                    None,
                )
                j_state = next((j for j in s.junction_states if j.junction_id == self.junction), None)
                if target_phase and j_state and j_state.active_phase_id != target_phase.phase_id:
                    ds_read = world.readings.get(next_road)
                    if ds_read is None or ds_read.residual is None or ds_read.residual >= 1:
                        params = {
                            "vehicle_id": ev.vehicle_id,
                            "corridor_junction_ids": [self.junction],
                            "target_phase_ids": {self.junction: target_phase.phase_id},
                            "approach_road": ev.road_id,
                            "downstream_road": next_road,
                            "supported": bool(capabilities.supports_emergency_priority),
                        }
                        options.append(("emergency_priority", params, [ev.road_id, next_road], 50.0))
        if capabilities.supports_vehicle_rerouting:
            vehicles = [v for v in s.vehicles if v.road_id in self.approaches and v.state != "arrived"
                        and ("vehicle",v.vehicle_id) not in self.targets
                        and any((world.readings.get(r) and (world.readings[r].congestion or 0) >= .5)
                                or self.peer_load.get(r, 0) >= .75 or world.road_open(r) is False
                                for r in v.remaining_route[1:])]
            for v in sorted(vehicles, key=lambda v: (v.vehicle_class not in ("ambulance", "police"), v.vehicle_id))[:12]:
                choice = routes.alternatives(v, reserved)
                if choice:
                    weight = 2 if v.vehicle_class in ("ambulance", "police") else 1
                    # Restoring reachability has no finite incumbent travel time to subtract.
                    score = choice["saving_s"] if choice["saving_s"] is not None else 0
                    options.append(("reroute_vehicle", choice, choice["route"], score*weight))
        for kind, params, roads, score in options:
            yield InterventionProposal(proposal_id=identifier(self.observation.observation_id, kind, params),
                                       proposing_agent_id=self.id, affected_road_ids=roads,
                                       affected_junction_ids=[self.junction], action_type=kind,
                                       target_parameters=params, expected_benefit=f"Estimated priority score {score:.2f}",
                                       estimated_downstream_impact="Uses observed spare downstream storage",
                                       safety_constraints=["current telemetry", "legal movement", "spare receiving capacity"],
                                       supporting_observation_ids=[self.observation.observation_id],
                                       expires_at_s=s.simulation_time_s+8), score

    def report(self):
        return dict(agent_id=self.id, junction_id=self.junction, neighbors=self.neighbors,
                    observation=self.observation, approaches={r:a.report() for r,a in self.approaches.items()},
                    received=[m.message_id for m in self.inbox], sent=[m.message_id for m in self.outbox],
                    feedback=list(self.feedback))
