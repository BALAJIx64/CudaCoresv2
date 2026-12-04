"""Deterministic controller for intelligence tests, not a traffic simulator."""

from copy import deepcopy
from uuid import uuid4

from backend.contracts import SimulationState
from backend.contracts.topology import EDGE_ENDPOINTS, JUNCTION_COORDINATES, MOVEMENT_JUNCTIONS


class DeterministicTestController:
    is_test_controller = True

    def __init__(self, incident_junction="B", start_s=60, end_s=180, reject=False, fail_execution=False):
        self.junction = incident_junction
        self.start_s = start_s
        self.end_s = end_s
        self.reject = reject
        self.fail_execution = fail_execution
        self.pending = []
        self.feedback = []

    def start(self, config):
        metrics = {name: None for name in ("active_vehicles", "completed_trips",
                   "total_waiting_vehicle_s", "max_queue_vehicles", "departed_vehicles",
                   "pending_departures")}
        junctions = [
            {"junction_id": key, "x": coords[0], "y": coords[1], "queue_length": 3,
             "signal_phase_id": None, "incoming_flow_per_min": 10, "outgoing_flow_per_min": 10}
            for key, coords in JUNCTION_COORDINATES.items()
        ]
        edges = [
            {"edge_id": edge, "from_node": origin, "to_node": destination, "queue_length": 3,
             "vehicle_count": 5, "storage_capacity_vehicles": 30, "incoming_flow_per_min": 10,
             "outgoing_flow_per_min": 10, "incident_active": False}
            for edge, (origin, destination) in EDGE_ENDPOINTS.items()
        ]
        options = []
        for junction in JUNCTION_COORDINATES:
            targets = [edge for edge, (source, dest) in EDGE_ENDPOINTS.items()
                       if source == junction and dest in JUNCTION_COORDINATES]
            for index, target in enumerate(targets):
                movement = next(m for m, at in MOVEMENT_JUNCTIONS.items()
                                if at == junction and m.endswith(":" + target))
                options.append({"junction_id": junction, "phase_id": f"{junction}:p{index}",
                                "movement_ids": [movement], "min_green_s": 10,
                                "max_green_s": 45, "current_green_s": 30})
        incident_edge = next(edge for edge, (source, dest) in EDGE_ENDPOINTS.items()
                             if source == self.junction and dest not in JUNCTION_COORDINATES)
        self.state = {"run_id": uuid4().hex, "simulation_time_s": 0, "status": "running",
                      "mode": config["mode"], "junctions": junctions, "edges": edges,
                      "vehicles": [], "incidents": [{"incident_id": "test_incident",
                      "edge_id": incident_edge, "junction_id": self.junction, "status": "scheduled"}],
                      "signal_options": options, "metrics": metrics}
        self.queues = {edge["edge_id"]: float(edge["queue_length"]) for edge in edges}
        self._incidents()
        return self.get_state()

    def _incidents(self):
        current = self.state["simulation_time_s"]
        incident = self.state["incidents"][0]
        incident["status"] = ("scheduled" if current < self.start_s else
                              "active" if current < self.end_s else "cleared")
        for edge in self.state["edges"]:
            edge["incident_active"] = edge["edge_id"] == incident["edge_id"] and incident["status"] == "active"

    def step(self):
        self.state["simulation_time_s"] += 1
        self._incidents()
        for command in self.pending:
            status = "failed" if self.fail_execution else "applied"
            if status == "applied":
                option = next(o for o in self.state["signal_options"] if
                              o["junction_id"] == command["junction_id"] and o["phase_id"] == command["phase_id"])
                option["current_green_s"] = command["duration_s"]
            self.feedback.append({"command_id": command["command_id"], "status": status,
                                  "reason": "deterministic test controller"})
        self.pending.clear()
        # Synthetic service decreases with the shortest shared green on an approach.
        approach_greens = {}
        for option in self.state["signal_options"]:
            for movement in option["movement_ids"]:
                source = movement.split(":", 1)[0]
                approach_greens[source] = min(approach_greens.get(source, 30),
                                              option["current_green_s"])
        for edge in self.state["edges"]:
            edge["outgoing_flow_per_min"] = 10 * approach_greens.get(edge["edge_id"], 30) / 30
            change = (edge["incoming_flow_per_min"] - edge["outgoing_flow_per_min"]) / 60
            self.queues[edge["edge_id"]] = max(0, self.queues[edge["edge_id"]] + change)
            edge["queue_length"] = round(self.queues[edge["edge_id"]])
            edge["vehicle_count"] = max(edge["queue_length"], edge["vehicle_count"])
        return self.get_state()

    def get_state(self):
        return SimulationState.model_validate(deepcopy(self.state)).model_dump(mode="json")

    def apply_command(self, command):
        option = next((o for o in self.state["signal_options"] if o["junction_id"] == command.get("junction_id")
                       and o["phase_id"] == command.get("phase_id")), None)
        valid = (command.get("type") == "set_green_duration" and option is not None
                 and option["min_green_s"] <= command.get("duration_s", 0) <= option["max_green_s"])
        if not valid or self.reject:
            return {"command_id": command["command_id"], "status": "rejected", "reason": "test rejection"}
        self.pending.append(deepcopy(command))
        return {"command_id": command["command_id"], "status": "accepted", "reason": "test scheduled"}

    def drain_command_feedback(self):
        result = self.feedback[:]
        self.feedback.clear()
        return result

    def close(self):
        self.pending.clear()
