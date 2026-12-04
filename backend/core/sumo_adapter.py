"""Adapt Member 2's controller to run management and execution receipts."""

import os

from backend.simulation.controller import SimulationController
from backend.simulation.scenarios import default_scenario


def sumo_scenarios():
    return [default_scenario(mode="baseline")]


class SumoAdapter:
    def __init__(self, controller=None):
        self.controller = controller or SimulationController()
        self.pending = {}
        self.feedback = []

    def start(self, config):
        # The official wheel provides SUMO_HOME. Respect an explicit installation.
        if not os.environ.get("SUMO_HOME"):
            try:
                import sumo
                os.environ["SUMO_HOME"] = sumo.SUMO_HOME
            except ImportError:
                pass
        self.pending.clear()
        self.feedback.clear()
        return self.controller.start(config)

    def get_state(self):
        return self.controller.get_state()

    def step(self):
        state = self.controller.step()
        for key, pending in list(self.pending.items()):
            junction, phase_id = key
            option = next((item for item in state["signal_options"]
                           if item["junction_id"] == junction and item["phase_id"] == phase_id), None)
            active = next((item for item in state["junctions"]
                           if item["junction_id"] == junction), None)
            if option and active and active["signal_phase_id"] == phase_id and option["current_green_s"] == pending["duration_s"]:
                self.feedback.append({"command_id": pending["command_id"], "status": "applied",
                                      "reason": "SUMO reports the requested setting in the active phase"})
                del self.pending[key]
            elif state["status"] == "completed":
                self.feedback.append({"command_id": pending["command_id"], "status": "failed",
                                      "reason": "Run ended before the next applicable green"})
                del self.pending[key]
        return state

    def apply_command(self, command):
        key = (command.get("junction_id"), command.get("phase_id"))
        if key in self.pending:
            return {"command_id": command["command_id"], "status": "rejected",
                    "reason": "A command is already awaiting this phase"}
        current = next((item for item in self.get_state()["signal_options"]
                        if (item["junction_id"], item["phase_id"]) == key), None)
        if current and current["current_green_s"] == command.get("duration_s"):
            return {"command_id": command["command_id"], "status": "rejected",
                    "reason": "Requested duration is already applied"}
        result = self.controller.apply_command(command)
        if result["status"] == "accepted":
            self.pending[key] = dict(command)
        return result

    def drain_command_feedback(self):
        result = self.feedback[:]
        self.feedback.clear()
        return result

    def close(self):
        self.pending.clear()
        self.controller.close()
