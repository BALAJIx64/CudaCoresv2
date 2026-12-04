"""Adapt Member 2's controller to run management and execution receipts."""

import os
import subprocess

from backend.contracts.topology import EDGE_ENDPOINTS, JUNCTION_COORDINATES
from backend.simulation.controller import _binary

from backend.simulation.controller import SimulationController
from backend.simulation.scenarios import default_scenario


def sumo_scenarios():
    return [default_scenario(mode="baseline")]


class SumoAdapter:
    def __init__(self, controller=None):
        self.controller = controller or SimulationController()
        self.pending = {}
        self.feedback = []

    @staticmethod
    def configure():
        # The official wheel provides SUMO_HOME. Respect an explicit installation.
        if not os.environ.get("SUMO_HOME"):
            try:
                import sumo
                os.environ["SUMO_HOME"] = sumo.SUMO_HOME
            except ImportError:
                pass

    def probe(self):
        self.configure()
        versions = {}
        for name in ("sumo", "netconvert"):
            try:
                result = subprocess.run([_binary(name), "--version"], check=True, capture_output=True, text=True, timeout=4)
            except OSError as exc:
                if getattr(exc, "winerror", None) == 4551:
                    raise OSError(
                        f"Windows Application Control blocked {_binary(name)} (WinError 4551). "
                        "Install signed Eclipse SUMO or allowlist sumo.exe/netconvert.exe, "
                        "or run with TRAFFICGRID_SIMULATOR=remote and BRAIN_SSH_HOST / BRAIN_SUMO_URL."
                    ) from exc
                raise
            versions[name] = result.stdout.splitlines()[0]
        return versions

    def geometry(self):
        con = self.controller.connection
        lanes = {lane: {"edge_id": con.lane.getEdgeID(lane), "shape": con.lane.getShape(lane),
                        "width_m": con.lane.getWidth(lane)} for lane in con.lane.getIDList()}
        roads = {edge: {"from": nodes[0], "to": nodes[1], "centerline": lanes[edge + "_0"]["shape"]}
                 for edge, nodes in EDGE_ENDPOINTS.items()}
        return {"network_id": "four-junction-v1", "coordinates": "SUMO Cartesian metres",
                "junctions": {j: con.junction.getPosition(j) for j in JUNCTION_COORDINATES},
                "roads": roads, "lanes": lanes, "signal_links": {
                    j: con.trafficlight.getControlledLinks(j) for j in JUNCTION_COORDINATES}}

    def telemetry(self):
        con = self.controller.connection
        return {"signals": {j: con.trafficlight.getRedYellowGreenState(j) for j in JUNCTION_COORDINATES},
                "vehicle_details": {v: {"heading_deg": con.vehicle.getAngle(v),
                                        "vehicle_class": con.vehicle.getVehicleClass(v),
                                        "length_m": con.vehicle.getLength(v), "width_m": con.vehicle.getWidth(v)}
                                    for v in con.vehicle.getIDList()}}

    def start(self, config):
        self.configure()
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
