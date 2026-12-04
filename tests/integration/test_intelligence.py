import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from backend.agents.coordinator import decide, forecast
from backend.agents.safety import validate_command
from backend.contracts import WebSocketEnvelope
from backend.core.manager import RunManager
from backend.core.mock_adapters import MockSimulator, fixture
from backend.core.test_controller import DeterministicTestController
from backend.main import app


class IntelligenceTests(unittest.TestCase):
    def active_state(self, junction="B"):
        controller = DeterministicTestController(incident_junction=junction)
        controller.start({"mode": "ai"})
        controller.state["simulation_time_s"] = 120
        controller._incidents()
        return controller.get_state()

    def test_incident_decision_and_safety(self):
        state = self.active_state()
        batch = decide(state)
        self.assertEqual({event["agent_id"] for event in batch["events"]}, {"A", "B", "C", "D"})
        command = batch["proposals"][0]["command"]
        self.assertEqual(command["type"], "set_green_duration")
        self.assertTrue(validate_command(command, state, 120, None)[0])
        self.assertFalse(validate_command(command, state, 89, None)[0])
        self.assertFalse(validate_command(command, state, 120, 110)[0])
        invalid = dict(command, duration_s=999)
        self.assertFalse(validate_command(invalid, state, 120, None)[0])
        incoming = command["junction_id"]
        option = next(o for o in state["signal_options"] if o["junction_id"] == incoming and o["phase_id"] == command["phase_id"])
        edge_id = option["movement_ids"][0].split(":")[0]
        next(e for e in state["edges"] if e["edge_id"] == edge_id)["vehicle_count"] = None
        self.assertFalse(validate_command(command, state, 120, None)[0])
        self.assertEqual(forecast(10, 30, 20, 60), 20)
        self.assertIsNone(forecast(None, 30, 20))

    def test_baseline_does_not_propose(self):
        state = fixture("state")
        state["mode"] = "baseline"
        self.assertEqual(decide(state), {"proposals": [], "events": []})

    def test_worker_lifecycle_and_baseline(self):
        manager = RunManager(simulator_factory=lambda: DeterministicTestController(reject=True), tick_interval=3600)
        try:
            request = {"scenario_id": "incident_b", "mode": "baseline", "seed": 42}
            run_id = manager.call("start", request)["run_id"]
            with self.assertRaises(ValueError):
                manager.call("start", request)
            self.assertEqual(manager.call("control", run_id, "pause")["status"], "paused")
            manager.call("step")
            self.assertEqual(manager.call("snapshot", run_id, "state")["simulation_time_s"], 0)
            manager.call("control", run_id, "resume")
            for _ in range(61):
                manager.call("step")
            self.assertEqual(manager.call("snapshot", run_id, "decisions"), [])
            self.assertEqual(manager.call("snapshot", run_id, "state")["incidents"][0]["status"], "active")
            manager.call("control", run_id, "stop")
            self.assertEqual(manager.call("snapshot", run_id, "status"), "stopped")
        finally:
            manager.call("shutdown")

    def test_ai_incident_acknowledgement_and_recovery(self):
        manager = RunManager(simulator_factory=lambda: DeterministicTestController(reject=True), tick_interval=3600)
        try:
            run_id = manager.call("start", {"scenario_id": "incident_b", "mode": "ai", "seed": 42})["run_id"]
            for _ in range(61):
                manager.call("step")
            decisions = manager.call("snapshot", run_id, "decisions")
            self.assertGreater(len(decisions), 0)
            self.assertEqual(decisions[0]["status"], "failed")
            events = manager.call("snapshot", run_id, "events")
            self.assertTrue(any("test rejection" in e["message"] for e in events))
            for _ in range(120):
                manager.call("step")
            self.assertEqual(manager.call("snapshot", run_id, "state")["incidents"][0]["status"], "cleared")
            manager.call("control", run_id, "stop")
        finally:
            manager.call("shutdown")

    def test_approval_revalidates_stale_decision(self):
        manager = RunManager(tick_interval=3600)
        try:
            run_id = manager.call("start", {"scenario_id": "incident_b", "mode": "ai", "seed": 42})["run_id"]
            run = manager.runs[run_id]
            run["state"] = self.active_state()
            run["state"]["run_id"] = run_id
            decision = decide(run["state"])["proposals"][0]
            decision["status"] = "pending"
            decision["requires_approval"] = True
            run["decisions"].append(decision)
            run["decision_times"][decision["decision_id"]] = 80
            result = manager.call("approve", run_id, decision["decision_id"], True)
            self.assertEqual(result["status"], "failed")
            self.assertTrue(any("stale" in e["message"] for e in manager.call("snapshot", run_id, "events")))
            with self.assertRaises(ValueError):
                manager.call("approve", run_id, decision["decision_id"], True)
        finally:
            manager.call("shutdown")

    def test_accepted_timing_restores_after_incident(self):
        class AcceptingSimulator(DeterministicTestController):
            drain_command_feedback = None

            def apply_command(self, command):
                option = next(o for o in self.state["signal_options"] if o["junction_id"] == command["junction_id"] and o["phase_id"] == command["phase_id"])
                option["current_green_s"] = command["duration_s"]
                return {"command_id": command["command_id"], "status": "accepted", "reason": "scheduled"}

        manager = RunManager(simulator_factory=AcceptingSimulator, tick_interval=3600)
        try:
            run_id = manager.call("start", {"scenario_id": "incident_b", "mode": "ai", "seed": 42})["run_id"]
            for _ in range(300):
                manager.call("step")
            state = manager.call("snapshot", run_id, "state")
            self.assertTrue(all(o["current_green_s"] == 30 for o in state["signal_options"]))
            decisions = manager.call("snapshot", run_id, "decisions")
            self.assertTrue(any("restore" in decision["reason"] for decision in decisions))
            self.assertTrue(all(decision["status"] != "applied" for decision in decisions))
        finally:
            manager.call("shutdown")

    @patch.dict("os.environ", {"TRAFFICGRID_SIMULATOR": "mock"})
    def test_api_lifecycle_and_websocket(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/health").json(), {"status": "ok"})
            self.assertIn("MOCK", client.get("/api/perception").json()[0]["warnings"][-1])
            response = client.post("/api/runs", json={"scenario_id": "incident_b", "mode": "ai", "seed": 42})
            self.assertEqual(response.status_code, 200)
            run_id = response.json()["run_id"]
            with client.websocket_connect(f"/ws/runs/{run_id}") as ws:
                messages = [ws.receive_json() for _ in range(3)]
                for message in messages:
                    TypeAdapter(WebSocketEnvelope).validate_python(message)
                self.assertEqual([m["sequence"] for m in messages], [1, 2, 3])
            self.assertEqual(client.post(f"/api/runs/{run_id}/pause").json()["status"], "paused")
            self.assertEqual(client.post(f"/api/runs/{run_id}/resume").json()["status"], "running")
            self.assertEqual(client.post(f"/api/runs/{run_id}/stop").json()["status"], "stopped")
            self.assertIsNone(client.get(f"/api/runs/{run_id}/metrics").json()["completed_trips"])
            self.assertEqual(client.get("/api/runs/missing/state").status_code, 404)


if __name__ == "__main__":
    unittest.main()
