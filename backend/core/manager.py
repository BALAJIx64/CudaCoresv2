"""Single-owner simulator worker, run history and event stream."""

import copy
import queue
import threading
import time
from concurrent.futures import Future
from uuid import uuid4

from backend.agents.coordinator import DEFAULT_POLICY, assess_phase, decide
from backend.agents.safety import validate_command
from backend.analytics.comparison import compare
from backend.contracts import CommandResult, Decision, RunRequest, SimulationState
from backend.core.mock_adapters import MockSimulator, scenarios
from backend.core.records import read, save
from backend.core.rendering import prepare_renderer_snapshot
from backend.core.perception_adapter import load_perceptions


class RunManager:
    def __init__(self, simulator_factory=MockSimulator, tick_interval=1.0, policy=DEFAULT_POLICY,
                 scenario_provider=scenarios, archive=None):
        self.simulator_factory = simulator_factory
        self.tick_interval = tick_interval
        self.policy = policy
        self.scenario_provider = scenario_provider
        self.requests = queue.Queue()
        self.archive = archive
        self.runs = {r['run_id']: r for path in archive.glob('*.json') for r in [read(path)]} if archive else {}
        self.active = None
        self.simulator = None
        self.worker = threading.Thread(target=self._worker, daemon=True, name="trafficgrid-simulator")
        self.worker.start()

    def call(self, action, *args):
        future = Future()
        self.requests.put((action, args, future))
        return future.result(timeout=15)

    def _worker(self):
        next_tick = time.monotonic() + self.tick_interval
        while True:
            timeout = max(0, next_tick - time.monotonic()) if self.active else None
            try:
                action, args, future = self.requests.get(timeout=timeout)
            except queue.Empty:
                try:
                    self._step()
                except Exception as exc:
                    self._fail(exc)
                next_tick = time.monotonic() + self.tick_interval
                continue
            try:
                if action == "shutdown":
                    if self.simulator:
                        self.simulator.close()
                    self.simulator = None
                    self.active = None
                    future.set_result(None)
                    return
                result = getattr(self, "_" + action)(*args)
                future.set_result(copy.deepcopy(result))
            except Exception as exc:
                future.set_exception(exc)
            if self.active and next_tick <= time.monotonic():
                try:
                    self._step()
                except Exception as exc:
                    self._fail(exc)
                next_tick = time.monotonic() + self.tick_interval

    def _publish(self, run, kind, payload):
        run["sequence"] += 1
        run["stream"].append({"type": kind, "run_id": run["run_id"], "sequence": run["sequence"],
                              "payload": copy.deepcopy(payload)})

    def _event(self, run, agent, message):
        event = {"event_id": uuid4().hex, "agent_id": agent, "message": message,
                 "simulation_time_s": run["state"]["simulation_time_s"]}
        run["events"].append(event)
        self._publish(run, "event", event)

    def _get(self, run_id):
        if run_id not in self.runs:
            raise KeyError("Run not found")
        return self.runs[run_id]

    def _scenarios(self):
        return self.scenario_provider()

    def _perception(self):
        return load_perceptions()

    def _start(self, request):
        request = RunRequest.model_validate(request)
        if self.active:
            raise ValueError("Another simulation is active")
        config = next((item for item in self.scenario_provider() if item["scenario_id"] == request.scenario_id), None)
        if config is None:
            raise KeyError("Scenario not found")
        config.update(mode=request.mode, seed=request.seed)
        run_id = uuid4().hex
        simulator = self.simulator_factory()
        try:
            simulator.start(config)
            state = simulator.get_state()
            state["run_id"] = run_id
            state = SimulationState.model_validate(state).model_dump(mode="json")
        except Exception:
            simulator.close()
            raise
        run = {"run_id": run_id, "config": config, "state": state, "status": "running",
               "events": [], "decisions": [], "decision_times": {}, "last_command_at": None,
               "last_assessment_at": None, "last_incidents": None,
               "restore_targets": {}, "stream": [], "sequence": 0,
               "pending_commands": {},
               "mock": isinstance(simulator, MockSimulator) or getattr(simulator, "is_test_controller", False)}
        try:
            run["geometry"] = simulator.geometry() if hasattr(simulator, "geometry") else None
            run["telemetry"] = simulator.telemetry() if hasattr(simulator, "telemetry") else {}
        except Exception:
            simulator.close()
            raise
        self.runs[run_id] = run
        self.active = run_id
        self.simulator = simulator
        if run["mock"]:
            self._event(run, "system", "MOCK simulator: test or fixture data is not a SUMO run or measured result.")
        self._publish(run, "status", {"status": "running"})
        self._publish(run, "state", state)
        return {"run_id": run_id, "status": "running"}

    def _step(self):
        run = self._get(self.active)
        if run["status"] != "running":
            return
        state = self.simulator.step()
        state["run_id"] = run["run_id"]
        state = SimulationState.model_validate(state).model_dump(mode="json")
        run["state"] = state
        if hasattr(self.simulator, "telemetry"):
            run["telemetry"] = self.simulator.telemetry()
        self._execution_feedback(run)
        self._publish(run, "state", state)
        self._publish(run, "metrics", state["metrics"])
        if state["mode"] == "ai":
            self._coordinate(run)
        if state["simulation_time_s"] >= run["config"]["duration_s"] or state["status"] == "completed":
            self._finish(run, "completed")

    def _coordinate(self, run):
        now = run["state"]["simulation_time_s"]
        incidents = tuple(sorted((item["incident_id"], item["status"])
                                 for item in run["state"]["incidents"]))
        if (incidents == run["last_incidents"] and run["last_assessment_at"] is not None
                and now - run["last_assessment_at"] < 30):
            return
        run["last_incidents"] = incidents
        run["last_assessment_at"] = now
        for pending in run["decisions"]:
            if pending["status"] == "pending" and now - run["decision_times"][pending["decision_id"]] > 30:
                pending["status"] = "failed"
                self._event(run, "safety", "Pending decision expired before approval")
                self._publish(run, "decision", pending)
        batch = decide(run["state"], self.policy)
        for event in batch["events"]:
            run["events"].append(event)
            self._publish(run, "event", event)
        for decision in batch["proposals"]:
            now = run["state"]["simulation_time_s"]
            if run["last_command_at"] is not None and now - run["last_command_at"] < 30:
                continue
            if any(d["status"] == "pending" for d in run["decisions"]):
                continue
            decision["status"] = "pending" if decision["requires_approval"] else "proposed"
            run["decisions"].append(decision)
            run["decision_times"][decision["decision_id"]] = now
            self._publish(run, "decision", decision)
            if not decision["requires_approval"]:
                self._submit(run, decision)
        if not batch["proposals"]:
            self._restore(run)

    def _execution_feedback(self, run):
        # The existing simulator contract has no execution receipt. Controllers
        # may expose this optional method when they can report command IDs.
        get_feedback = getattr(self.simulator, "drain_command_feedback", None)
        if get_feedback is None:
            return
        for feedback in get_feedback():
            if feedback.get("status") not in ("applied", "failed"):
                continue
            decision = run["pending_commands"].pop(feedback.get("command_id"), None)
            if decision is None:
                continue
            decision["status"] = feedback["status"]
            self._event(run, "simulator", f"Command {feedback['command_id']} {feedback['status']}: {feedback.get('reason', '')}")
            self._publish(run, "decision", decision)

    def _restore(self, run):
        now = run["state"]["simulation_time_s"]
        if run["last_command_at"] is not None and now - run["last_command_at"] < 30:
            return
        for option in run["state"]["signal_options"]:
            key = (option["junction_id"], option["phase_id"])
            target = run["restore_targets"].get(key)
            if target is None:
                continue
            if option["current_green_s"] >= target:
                del run["restore_targets"][key]
                continue
            duration = min(target, option["max_green_s"], option["current_green_s"] + 5)
            reason = "Gradually restore the green duration after the incident."
            decision = {
                "decision_id": uuid4().hex,
                "command": {"command_id": uuid4().hex, "type": "set_green_duration",
                            "junction_id": key[0], "phase_id": key[1],
                            "duration_s": duration, "reason": reason},
                "requires_approval": False, "reason": reason, "status": "proposed",
            }
            run["decisions"].append(decision)
            run["decision_times"][decision["decision_id"]] = now
            self._publish(run, "decision", decision)
            self._submit(run, decision, recovery_target=target)
            break

    def _submit(self, run, decision, recovery_target=None):
        now = run["state"]["simulation_time_s"]
        valid, reason = validate_command(decision["command"], run["state"],
                                         run["decision_times"][decision["decision_id"]],
                                         run["last_command_at"], recovery_target=recovery_target,
                                         policy=self.policy)
        if not valid:
            decision["status"] = "failed"
            self._event(run, "safety", reason)
        else:
            try:
                if recovery_target is None and not decision["requires_approval"]:
                    state = SimulationState.model_validate(run["state"])
                    option = next(o for o in state.signal_options if o.junction_id == decision["command"]["junction_id"]
                                  and o.phase_id == decision["command"]["phase_id"])
                    assessment, _ = assess_phase(state, option, self.policy)
                    if assessment["risk"] >= self.policy.approval_upstream_occupancy:
                        decision["requires_approval"] = True
                        decision["status"] = "pending"
                        self._publish(run, "decision", decision)
                        return decision
                result = CommandResult.model_validate(self.simulator.apply_command(decision["command"]))
                if result.command_id != decision["command"]["command_id"]:
                    raise ValueError("Simulator returned a different command ID")
                run["last_command_at"] = now
                if result.status == "accepted" and recovery_target is None:
                    command = decision["command"]
                    option = next(o for o in run["state"]["signal_options"]
                                  if o["junction_id"] == command["junction_id"]
                                  and o["phase_id"] == command["phase_id"])
                    key = (command["junction_id"], command["phase_id"])
                    run["restore_targets"].setdefault(key, option["current_green_s"])
                # Accepted means scheduled; only state feedback can establish application.
                decision["status"] = "approved" if result.status == "accepted" else "failed"
                if result.status == "accepted":
                    run["pending_commands"][result.command_id] = decision
                self._event(run, "simulator", f"Command {result.command_id} {result.status}: {result.reason}")
            except Exception as exc:
                decision["status"] = "failed"
                self._event(run, "simulator", f"Command submission failed: {exc}")
        self._publish(run, "decision", decision)
        return decision

    def _approve(self, run_id, decision_id, approve):
        run = self._get(run_id)
        decision = next((d for d in run["decisions"] if d["decision_id"] == decision_id), None)
        if decision is None:
            raise KeyError("Decision not found")
        if self.active != run_id or run["status"] != "running":
            raise ValueError("Approval requires an active running simulation")
        if decision["status"] != "pending":
            raise ValueError("Decision is not pending approval")
        if not approve:
            decision["status"] = "rejected"
            self._publish(run, "decision", decision)
            return decision
        decision["status"] = "approved"
        return self._submit(run, decision)

    def _finish(self, run, status):
        run["status"] = status
        run["state"]["status"] = status
        for decision in run["decisions"]:
            if decision["status"] in ("pending", "approved"):
                decision["status"] = "failed"
                self._event(run, "system", "Run ended without confirmed application of " + decision["decision_id"])
                self._publish(run, "decision", decision)
        self._publish(run, "status", {"status": status})
        try:
            self.simulator.close()
        finally:
            self.simulator = None
            self.active = None
        if self.archive:
            save(self.archive / (run["run_id"] + ".json"), {**run, "stream": [], "restore_targets": {}})

    def _list_runs(self):
        return [{k: run[k] for k in ("run_id", "status", "config", "mock")} for run in self.runs.values()]

    def _run_summary(self, run_id):
        run = self._get(run_id)
        return {
            "run_id": run["run_id"],
            "status": run["status"],
            "config": run["config"],
            "state": run["state"],
            "events": run["events"],
            "decisions": run["decisions"],
            "mock": run["mock"],
            "geometry_available": run.get("geometry") is not None,
        }

    def _renderer(self, run_id):
        run = self._get(run_id)
        network_id = run["config"].get("network_id", "four-junction-v1")
        return {**prepare_renderer_snapshot(run["state"], network_id, telemetry=run["telemetry"]),
                **run["telemetry"], "simulator_source": "development" if run["mock"] else "sumo"}

    def _analysis(self, baseline_id, ai_id):
        from backend.analytics.comparison import experiment
        return experiment(self._get(baseline_id), self._get(ai_id))

    def _fail(self, exc):
        if self.active:
            run = self.runs[self.active]
            self._event(run, "system", f"Simulator error: {exc}")
            self._finish(run, "error")

    def _control(self, run_id, action):
        run = self._get(run_id)
        if self.active != run_id:
            raise ValueError("Run is not active")
        if action == "stop":
            self._finish(run, "stopped")
        elif action == "pause" and run["status"] == "running":
            run["status"] = run["state"]["status"] = "paused"
            self._publish(run, "status", {"status": "paused"})
        elif action == "resume" and run["status"] == "paused":
            run["status"] = run["state"]["status"] = "running"
            self._publish(run, "status", {"status": "running"})
        else:
            raise ValueError("Invalid run transition")
        return {"run_id": run_id, "status": run["status"]}

    def _snapshot(self, run_id, field):
        return self._get(run_id)[field]

    def _comparison(self, baseline_id, ai_id):
        return compare(self._get(baseline_id), self._get(ai_id))

    def _messages(self, run_id, after):
        return [m for m in self._get(run_id)["stream"] if m["sequence"] > after]
