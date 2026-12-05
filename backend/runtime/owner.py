"""Synchronous single-owner operations. The API serializes these on its event loop."""
from time import monotonic
from uuid import uuid4
from fastapi.encoders import jsonable_encoder

from intelligence.analytics.measure import Measurements
from intelligence.coordinator.control import Coordinator
from intelligence.world_model.model import WorldModel
from shared.constants import ManagementMode
from shared.events import StreamEvent
from simulation.interface import SimulationConfig


class Runtime:
    def __init__(self, engine, journal, availability=None):
        self.engine, self.journal = engine, journal
        # Optional observation adapter: same-frame public lane availability only.
        self.availability = availability
        self.config = self.world = self.control = self.measure = None
        self.state = "idle"
        self.error = None
        self.event_index = 0
        self.last_sample_s = None
        self.mode_transfer = None
        self.last_progress = None

    def emit(self, kind, payload):
        s = self.world.snapshot
        self.event_index += 1
        self.journal.event(StreamEvent(event_id=uuid4().hex, run_id=s.run_id, sequence=self.event_index,
                           simulation_time_s=s.simulation_time_s,event_type=kind,payload=jsonable_encoder(payload)))
        if kind == "decision_record" and payload["record"].outcome == "submitted":
            # Preserve the command identity if the following engine call loses its connection.
            self.journal.db.commit()

    def start(self, config: SimulationConfig):
        if self.state not in ("idle", "stopped"):
            raise ValueError("Stop the active run before starting another")
        if self.journal.exists(config.run_id):
            raise ValueError("Run ID already exists")
        world = WorldModel(config.network,config.run_id)
        control = Coordinator(world,self.engine,self.emit)
        if config.initial_signal_plan:
            self.validate_plan(config.initial_signal_plan, world)
        self.config = config
        self.world, self.control, self.measure = world, control, Measurements()
        self.event_index, self.last_sample_s, self.error, self.mode_transfer = 0, None, None, None
        with self.journal.transaction():
            self.journal.start(config,control.caps)
        try:
            self.engine.initialize(config)
            self.engine.start()
            self.set_state("running")
            self.consume(self.engine.get_snapshot())
        except Exception as exc:
            self.fault(exc)
            raise
        return self.status()

    def set_state(self, state):
        self.state = state
        with self.journal.transaction():
            self.journal.status(self.config.run_id,state)

    def fault(self, exc):
        self.error = str(exc)
        self.set_state("faulted")

    def require(self, *states):
        if self.state not in states:
            raise ValueError(f"Operation unavailable while {self.state}")

    def status(self):
        s = self.world.snapshot if self.world else None
        return dict(state=self.state,run_id=self.config.run_id if self.config else None,error=self.error,
                    sequence=s.sequence if s else None,simulation_time_s=s.simulation_time_s if s else None,
                    mode=s.management_mode if s else None,mode_epoch=s.mode_epoch if s else None,
                    requested_mode=self.mode_transfer[1] if self.mode_transfer else None,
                    lane_availability_configured=self.availability is not None,
                    engine=self.engine.get_capabilities())

    def consume(self, snapshot):
        if snapshot.is_mock != self.control.caps.is_mock:
            raise ValueError("Engine and observation provenance disagree")
        access = self.availability(snapshot) if self.availability else {}
        if self.world.ingest(snapshot,access):
            self.last_progress = monotonic()
            with self.journal.transaction():
                if self.mode_transfer:
                    previous, requested, epoch, pending = self.mode_transfer
                    if snapshot.mode_epoch < epoch:
                        raise ValueError("New telemetry still reflects a superseded management epoch")
                    if snapshot.mode_epoch != epoch or snapshot.management_mode != requested:
                        raise ValueError("Engine confirmed a different mode transfer")
                    self.control.reconcile()
                    self.emit("mode_changed",dict(previous_mode=previous,new_mode=requested,mode_epoch=epoch,
                              cancelled_command_ids=[k for k,v in pending.items() if v.ack and v.ack.status=="cancelled"]))
                    self.mode_transfer = None
                self.control.cycle()
                get_counters = getattr(self.engine, "get_counters", None)
                data = self.measure.observe(self.world,self.control,get_counters() if get_counters else None)
                if self.last_sample_s is None or snapshot.simulation_time_s-self.last_sample_s >= 1:
                    self.journal.sample(snapshot.run_id,snapshot.sequence,data)
                    self.last_sample_s = snapshot.simulation_time_s

    def step(self):
        self.require("running")
        try:
            self.consume(self.engine.step())
            if self.last_progress is not None and monotonic()-self.last_progress > max(5, 5*self.config.step_duration_s):
                raise TimeoutError("Simulator stopped publishing fresh telemetry")
        except Exception as exc:
            self.fault(exc)
            raise

    def lifecycle(self, action):
        if action == "pause":
            self.require("running")
            if not self.engine.get_capabilities().supports_live_pause_resume:
                raise ValueError("Pause unsupported")
            self.engine.pause()
            self.set_state("paused")
        elif action == "resume":
            self.require("paused")
            self.engine.resume()
            self.last_progress = monotonic()
            self.set_state("running")
        elif action == "stop":
            self.require("running","paused","faulted")
            if self.state != "faulted" and self.effective_mode() == ManagementMode.AI_INJECTOR:
                self.mode(ManagementMode.MANUAL)
            if self.mode_transfer and self.control.pending:
                with self.journal.transaction():
                    self.control.reconcile()
            self.engine.stop()
            self.set_state("stopped")
        elif action == "reset":
            self.require("stopped","paused","running","faulted")
            if self.state != "stopped":
                self.lifecycle("stop")
            # start() initializes a fresh run, including a fresh engine state and command ledger.
            return self.start(self.config.model_copy(update={"run_id":uuid4().hex}))
        else:
            raise ValueError("Unknown lifecycle action")
        return self.status()

    def effective_mode(self):
        if self.mode_transfer:
            return self.mode_transfer[1]
        return self.world.snapshot.management_mode if self.world and self.world.snapshot else None

    def mode(self, mode):
        self.require("paused","running")
        previous = self.effective_mode()
        if mode != previous:
            try:
                pending = dict(self.control.pending)
                epoch = self.engine.set_management_mode(mode)
                s = self.engine.get_snapshot()
                if epoch <= self.world.snapshot.mode_epoch:
                    raise RuntimeError("Engine did not advance the management epoch")
                self.mode_transfer = (previous,mode,epoch,pending)
                if s.mode_epoch == epoch:
                    self.consume(s)
            except Exception as exc:
                self.fault(exc)
                raise
        return self.status()

    def authorize(self, decision_id, approved):
        self.require("running","paused")
        if self.mode_transfer:
            raise ValueError("Awaiting mode confirmation in telemetry")
        try:
            fresh = self.engine.get_snapshot()
            self.consume(fresh)
            with self.journal.transaction():
                review = self.control.approvals.get(decision_id)
                if approved and review and self.availability and self.availability(fresh) != self.world.access:
                    self.control.reject(review,"Lane availability changed since the last versioned observation")
                    return review.report()
                return self.control.authorize(decision_id,approved)
        except (ConnectionError,TimeoutError) as exc:
            self.fault(exc)
            raise

    @staticmethod
    def validate_plan(plan, world):
        if plan.network_id != world.network.network_id:
            raise ValueError("Signal plan network mismatch")
        seen = set()
        for entry in plan.entries:
            group = world.groups.get(entry.junction_id)
            phase = next((p for p in group.phases if p.phase_id==entry.phase_id),None) if group else None
            key = (entry.junction_id,entry.phase_id)
            if key in seen or not phase or not phase.min_green_s <= entry.green_duration_s <= phase.max_green_s:
                raise ValueError("Unknown, duplicate or out-of-bounds manual phase")
            seen.add(key)

    def manual_plan(self, plan):
        self.require("running","paused")
        if self.mode_transfer or self.world.snapshot.management_mode != ManagementMode.MANUAL or not self.control.caps.supports_signal_timing:
            raise ValueError("Manual signal plans require MANUAL mode and signal timing capability")
        self.validate_plan(plan,self.world)
        self.engine.set_manual_signal_plan(plan)
        return dict(plan_id=plan.plan_id,status="submitted")

    def incident(self, request=None, incident_id=None):
        self.require("running","paused")
        if not self.control.caps.supports_incidents:
            raise ValueError("Incident controls unsupported")
        if request:
            if (set(request.affected_road_ids)-self.world.roads.keys() or
                set(request.affected_lane_ids)-self.world.lane_road.keys() or
                set(request.affected_junction_ids)-set(self.world.junction_ids)):
                raise ValueError("Incident references an unknown location")
            truth = self.engine.create_incident(request)
        else:
            truth = self.engine.clear_incident(incident_id)
        # Keep the privileged label out of public events and agent inputs.
        data = dict(incident_id=truth.incident_id,status=truth.status)
        with self.journal.transaction():
            self.emit("incident_updated",data)
        return data
