"""Explicit mock simulator and prerecorded perception fixtures."""

import copy
import json
from pathlib import Path
from uuid import uuid4

from backend.contracts import CommandResult, PerceptionOutput, ScenarioConfig, SimulationState

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"


def fixture(name):
    return json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def scenarios():
    return [ScenarioConfig.model_validate(fixture("scenario")).model_dump(mode="json")]


def perceptions():
    sample = fixture("perception")
    sample["warnings"].append("MOCK fixture; values are illustrative and not measured observations.")
    return [PerceptionOutput.model_validate(sample).model_dump(mode="json")]


class MockSimulator:
    """Replays a labeled fixture without claiming measured traffic or command execution."""

    def start(self, config):
        self.config = ScenarioConfig.model_validate(config)
        self.state = fixture("state")
        self.state.update(run_id=uuid4().hex, mode=self.config.mode, simulation_time_s=0, status="running")
        self.state["metrics"] = dict.fromkeys(self.state["metrics"])
        self.state["vehicles"] = []
        self.state["incidents"] = []
        self._update_incidents()
        return self.get_state()

    def _update_incidents(self):
        time = self.state["simulation_time_s"]
        self.state["incidents"] = [
            {"incident_id": incident.incident_id, "edge_id": incident.edge_id, "junction_id": "B",
             "status": "scheduled" if time < incident.start_s else "active" if time < incident.end_s else "cleared"}
            for incident in self.config.incidents
        ]

    def step(self):
        self.state["simulation_time_s"] += 1
        self._update_incidents()
        return self.get_state()

    def get_state(self):
        return SimulationState.model_validate(copy.deepcopy(self.state)).model_dump(mode="json")

    def apply_command(self, command):
        return CommandResult(command_id=command["command_id"], status="rejected",
                             reason="Mock simulator does not execute commands").model_dump(mode="json")

    def close(self):
        pass
