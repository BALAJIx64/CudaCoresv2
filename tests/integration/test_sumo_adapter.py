import unittest

from backend.core.sumo_adapter import SumoAdapter


class FakeController:
    def __init__(self):
        self.state = {"status": "running", "junctions": [{"junction_id": "A", "signal_phase_id": "A:p1"}],
                      "signal_options": [{"junction_id": "A", "phase_id": "A:p0", "current_green_s": 15}]}

    def get_state(self):
        return self.state

    def apply_command(self, command):
        return {"command_id": command["command_id"], "status": "accepted", "reason": "scheduled"}

    def step(self):
        return self.state

    def close(self):
        pass


class SumoAdapterTests(unittest.TestCase):
    def test_confirmation_requires_observed_phase_and_changed_duration(self):
        fake = FakeController()
        adapter = SumoAdapter(fake)
        command = {"command_id": "1", "type": "set_green_duration", "junction_id": "A",
                   "phase_id": "A:p0", "duration_s": 12, "reason": "test"}
        self.assertEqual(adapter.apply_command(command)["status"], "accepted")
        self.assertEqual(adapter.apply_command({**command, "command_id": "2"})["status"], "rejected")
        adapter.step()
        self.assertEqual(adapter.drain_command_feedback(), [])
        fake.state["signal_options"][0]["current_green_s"] = 12
        adapter.step()
        self.assertEqual(adapter.drain_command_feedback(), [])
        fake.state["junctions"][0]["signal_phase_id"] = "A:p0"
        adapter.step()
        self.assertEqual(adapter.drain_command_feedback()[0]["status"], "applied")
        self.assertEqual(adapter.apply_command(command)["status"], "rejected")

    def test_unexecuted_command_fails_at_end(self):
        fake = FakeController()
        adapter = SumoAdapter(fake)
        command = {"command_id": "1", "type": "set_green_duration", "junction_id": "A",
                   "phase_id": "A:p0", "duration_s": 12, "reason": "test"}
        adapter.apply_command(command)
        fake.state["status"] = "completed"
        adapter.step()
        self.assertEqual(adapter.drain_command_feedback()[0]["status"], "failed")
