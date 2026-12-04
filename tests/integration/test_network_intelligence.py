import json
import unittest

from backend.agents.coordinator import Policy, decide
from backend.agents.safety import validate_command
from backend.core.manager import RunManager
from backend.core.test_controller import DeterministicTestController


def active_state(junction="B"):
    controller = DeterministicTestController(incident_junction=junction)
    controller.start({"mode": "ai"})
    controller.state["simulation_time_s"] = 120
    controller._incidents()
    return controller.get_state()


class NetworkIntelligenceTests(unittest.TestCase):
    def test_each_junction_and_normal_conditions(self):
        for junction in "ABCD":
            with self.subTest(junction=junction):
                state = active_state(junction)
                batch = decide(state)
                self.assertEqual(len(batch["proposals"]), 1)
                command = batch["proposals"][0]["command"]
                option = next(o for o in state["signal_options"] if o["junction_id"] == command["junction_id"]
                              and o["phase_id"] == command["phase_id"])
                self.assertTrue(any(m.endswith(":" + command["junction_id"] + "_" + junction)
                                    for m in option["movement_ids"]))
                self.assertTrue(validate_command(command, state, 120, None)[0])
                messages = [json.loads(event["message"]) for event in batch["events"]]
                self.assertTrue(any(m["kind"] == "upstream_request" for m in messages))
                self.assertEqual({e["agent_id"] for e in batch["events"]}, set("ABCD"))
                state["incidents"][0]["status"] = "cleared"
                self.assertEqual(decide(state)["proposals"], [])

    def test_conflicting_requests_select_one_safe_candidate(self):
        state = active_state("A")
        state["incidents"].append({"incident_id": "second", "edge_id": "D_D_E",
                                   "junction_id": "D", "status": "active"})
        result = decide(state)
        self.assertEqual(len(result["proposals"]), 1)
        selected = [json.loads(e["message"]) for e in result["events"]
                    if json.loads(e["message"])["kind"] == "candidate_selected"][0]
        self.assertGreater(selected["alternatives_considered"], 1)

    def test_missing_measurements_and_spillback_prevent_intervention(self):
        state = active_state()
        option = next(o for o in state["signal_options"]
                      if o["junction_id"] == "A" and any(m.endswith(":A_B") for m in o["movement_ids"]))
        edge_id = option["movement_ids"][0].split(":")[0]
        edge = next(e for e in state["edges"] if e["edge_id"] == edge_id)
        edge["vehicle_count"] = None
        decisions = decide(state)["proposals"]
        self.assertTrue(all(d["command"]["phase_id"] != option["phase_id"] for d in decisions))
        edge["vehicle_count"] = 29
        decisions = decide(state)["proposals"]
        self.assertTrue(all(d["command"]["phase_id"] != option["phase_id"] for d in decisions))

    def test_network_pressure_selects_more_affected_road(self):
        state = active_state("B")
        edges = {edge["edge_id"]: edge for edge in state["edges"]}
        edges["A_B"]["vehicle_count"] = 25
        result = decide(state)
        self.assertEqual(result["proposals"][0]["command"]["junction_id"], "A")
        edges["A_B"]["vehicle_count"] = 31
        result = decide(state)
        self.assertTrue(all(d["command"]["junction_id"] != "A" for d in result["proposals"]))

    def test_unknown_incident_edge_capacity_prevents_intervention(self):
        state = active_state("B")
        incident_id = state["incidents"][0]["edge_id"]
        next(edge for edge in state["edges"] if edge["edge_id"] == incident_id)["storage_capacity_vehicles"] = None
        self.assertEqual(decide(state)["proposals"], [])

    def test_approval_reject_and_revalidation(self):
        manager = RunManager(simulator_factory=lambda: DeterministicTestController(start_s=0), tick_interval=3600,
                             policy=Policy(approval_upstream_occupancy=0.1))
        try:
            run = manager.call("start", {"scenario_id": "incident_b", "mode": "ai", "seed": 42})["run_id"]
            manager.call("step")
            decision = manager.call("snapshot", run, "decisions")[0]
            self.assertEqual(decision["status"], "pending")
            rejected = manager.call("approve", run, decision["decision_id"], False)
            self.assertEqual(rejected["status"], "rejected")
            for _ in range(30):
                manager.call("step")
            pending = manager.call("snapshot", run, "decisions")[-1]
            self.assertEqual(pending["status"], "pending")
            manager.runs[run]["state"]["incidents"][0]["status"] = "cleared"
            self.assertEqual(manager.call("approve", run, pending["decision_id"], True)["status"], "failed")
        finally:
            manager.call("shutdown")

    def test_execution_feedback_success_failure_and_recovery(self):
        for fail in (False, True):
            with self.subTest(fail=fail):
                manager = RunManager(simulator_factory=lambda: DeterministicTestController(
                    start_s=0, end_s=50, fail_execution=fail), tick_interval=3600)
                try:
                    run = manager.call("start", {"scenario_id": "incident_b", "mode": "ai", "seed": 42})["run_id"]
                    manager.call("step")
                    decision = manager.call("snapshot", run, "decisions")[0]
                    self.assertEqual(decision["status"], "approved")
                    manager.call("step")
                    decision = manager.call("snapshot", run, "decisions")[0]
                    self.assertEqual(decision["status"], "failed" if fail else "applied")
                    for _ in range(180):
                        manager.call("step")
                    decisions = manager.call("snapshot", run, "decisions")
                    if not fail:
                        self.assertTrue(any("restore" in d["reason"].lower() for d in decisions))
                        state = manager.call("snapshot", run, "state")
                        self.assertTrue(all(option["current_green_s"] == 30 for option in state["signal_options"]))
                finally:
                    manager.call("shutdown")

    def test_approved_command_waits_for_execution_feedback(self):
        manager = RunManager(simulator_factory=lambda: DeterministicTestController(start_s=0),
                             tick_interval=3600, policy=Policy(approval_upstream_occupancy=0.1))
        try:
            run = manager.call("start", {"scenario_id": "incident_b", "mode": "ai", "seed": 42})["run_id"]
            manager.call("step")
            decision = manager.call("snapshot", run, "decisions")[0]
            self.assertEqual(decision["status"], "pending")
            approved = manager.call("approve", run, decision["decision_id"], True)
            self.assertEqual(approved["status"], "approved")
            manager.call("step")
            self.assertEqual(manager.call("snapshot", run, "decisions")[0]["status"], "applied")
        finally:
            manager.call("shutdown")

    def test_controller_queue_evolves_after_green_reduction(self):
        controller = DeterministicTestController(start_s=0)
        state = controller.start({"mode": "ai"})
        option = state["signal_options"][0]
        edge_id = option["movement_ids"][0].split(":")[0]
        command = {"command_id": "test-command", "type": "set_green_duration",
                   "junction_id": option["junction_id"], "phase_id": option["phase_id"], "duration_s": 15}
        self.assertEqual(controller.apply_command(command)["status"], "accepted")
        for _ in range(60):
            state = controller.step()
        edge = next(item for item in state["edges"] if item["edge_id"] == edge_id)
        self.assertEqual(edge["outgoing_flow_per_min"], 5)
        self.assertGreater(edge["queue_length"], 3)


if __name__ == "__main__":
    unittest.main()
