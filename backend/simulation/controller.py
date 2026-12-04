"""Single-threaded, headless SUMO controller for the shared simulator contract."""
from collections import defaultdict, deque
import os
from pathlib import Path
import random
import shutil
import tempfile
import uuid
import xml.etree.ElementTree as ET

from backend.contracts.models import ScenarioConfig, SetGreenDurationCommand, SimulationState
from backend.contracts.topology import EDGE_ENDPOINTS, JUNCTION_COORDINATES
from .network import build_network, route


def _binary(name):
    home = os.environ.get("SUMO_HOME")
    candidate = Path(home) / "bin" / (name + (".exe" if os.name == "nt" else "")) if home else None
    result = str(candidate) if candidate and candidate.is_file() else shutil.which(name)
    if not result:
        raise RuntimeError(f"{name} not found; install SUMO and set SUMO_HOME or PATH")
    return result


class SimulationController:
    """Own one TraCI connection; all calls must be made by the same thread."""

    def __init__(self):
        self.connection = None
        self._temp = None

    def start(self, config):
        self.close()
        self.config = ScenarioConfig.model_validate(config)
        for item in self.config.demand:
            route(item.origin_edge, item.destination_edge)
        sumo, netconvert = _binary("sumo"), _binary("netconvert")
        try:
            import traci
        except ImportError as exc:
            raise RuntimeError("Install backend/simulation/requirements.txt to use TraCI") from exc
        self._temp = tempfile.TemporaryDirectory(prefix="trafficgrid_")
        try:
            directory = Path(self._temp.name)
            network = build_network(directory, netconvert)
            rng = random.Random(self.config.seed)
            vehicles = []
            for index, demand in enumerate(self.config.demand):
                if not demand.vehicles_per_min:
                    continue
                time = rng.expovariate(demand.vehicles_per_min / 60)
                serial = 0
                while time < self.config.duration_s:
                    vehicles.append((time, f"d{index}_{serial}", route(demand.origin_edge, demand.destination_edge)))
                    time += rng.expovariate(demand.vehicles_per_min / 60)
                    serial += 1
            vehicles.sort()
            # Count against the same millisecond schedule written for SUMO.
            self.departure_times = [float(f"{v[0]:.3f}") for v in vehicles]
            root = ET.Element("routes")
            for time, vehicle_id, edges in vehicles:
                vehicle = ET.SubElement(root, "vehicle", id=vehicle_id, depart=f"{time:.3f}")
                ET.SubElement(vehicle, "route", edges=" ".join(edges))
            routes = directory / "routes.rou.xml"
            ET.ElementTree(root).write(routes, encoding="utf-8", xml_declaration=True)
            label = "trafficgrid_" + uuid.uuid4().hex
            # The shared seed permits arbitrary nonnegative integers; SUMO's
            # command-line seed is a signed 32-bit integer.
            sumo_seed = self.config.seed % (2 ** 31)
            traci.start([sumo, "-n", str(network), "-r", str(routes), "--seed", str(sumo_seed),
                         "--step-length", "1", "--no-step-log", "true"], label=label)
            self.connection = traci.getConnection(label)
            self.run_id = label
            self.time = 0
            self.status = "running"
            self.waiting = self.max_queue = self.departed = self.completed = 0
            self.history = deque()
            self.last_edges = {}
            self.pending = {}
            self.phase_map = {}
            self.green_durations = {}
            self.previous_phase = {}
            self._setup_signals(traci, network)
            self._incidents()
            return self.get_state()
        except Exception:
            self.close()
            raise

    def _setup_signals(self, traci, network):
        root = ET.parse(network).getroot()
        for junction in JUNCTION_COORDINATES:
            links = self.connection.trafficlight.getControlledLinks(junction)
            movements = defaultdict(list)
            for index, alternatives in enumerate(links):
                for incoming, outgoing, _ in alternatives:
                    first = self.connection.lane.getEdgeID(incoming)
                    second = self.connection.lane.getEdgeID(outgoing)
                    if first in EDGE_ENDPOINTS and second in EDGE_ENDPOINTS:
                        movements[f"{first}:{second}"].append(index)
            requests = {int(r.attrib["index"]): r.attrib["foes"] for r in
                        root.find(f"junction[@id='{junction}']").findall("request")}
            if set(requests) != set(range(len(links))):
                raise RuntimeError(f"incomplete conflict matrix for {junction}")
            def conflict(left, right):
                return requests[left][-(right + 1)] == "1" or requests[right][-(left + 1)] == "1"

            # Deterministic exact graph coloring; 12 movements make exhaustive search small.
            items = sorted(movements.items(), key=lambda item: (-sum(
                conflict(a, b) for a in item[1] for other, indices in movements.items()
                if other != item[0] for b in indices), item[0]))
            best = [[item] for item in items]
            def color(position, groups):
                nonlocal best
                if len(groups) >= len(best):
                    return
                if position == len(items):
                    best = [group[:] for group in groups]
                    return
                item = items[position]
                for group in groups:
                    if all(not conflict(a, b) for a in item[1] for _, indices in group for b in indices):
                        group.append(item)
                        color(position + 1, groups)
                        group.pop()
                groups.append([item])
                color(position + 1, groups)
                groups.pop()
            color(0, [])
            phases = []
            self.phase_map[junction] = {}
            for number, group in enumerate(best):
                state = ["r"] * len(links)
                for movement, indices in group:
                    for index in indices:
                        state[index] = "G"
                phase_id = f"{junction}:p{number}"
                self.phase_map[junction][phase_id] = (len(phases), sorted(m for m, _ in group))
                self.green_durations[phase_id] = 15
                phases.extend([traci.trafficlight.Phase(15, "".join(state)),
                               traci.trafficlight.Phase(3, "".join("y" if c == "G" else "r" for c in state)),
                               traci.trafficlight.Phase(1, "r" * len(links))])
            if not phases:
                raise RuntimeError(f"no signal movements generated for {junction}")
            logic = traci.trafficlight.Logic("trafficgrid", 0, 0, phases)
            self.connection.trafficlight.setProgramLogic(junction, logic)
            self.connection.trafficlight.setProgram(junction, "trafficgrid")
            self.previous_phase[junction] = self.connection.trafficlight.getPhase(junction)

    def _incidents(self):
        for edge in EDGE_ENDPOINTS:
            factors = [i.capacity_factor for i in self.config.incidents
                       if i.edge_id == edge and i.start_s <= self.time < i.end_s]
            # A nonlinear speed restriction approximates a bottleneck; it is not
            # a calibrated mapping from the contract's relative capacity factor.
            self.connection.edge.setMaxSpeed(edge, 13.89 * max(0.01, min(factors, default=1.0) ** 2.5))

    def step(self):
        if not self.connection or self.status != "running":
            raise RuntimeError("simulation is not running")
        try:
            return self._step()
        except Exception:
            self.close()
            raise

    def _step(self):
        self._incidents()
        self.connection.simulationStep()
        self.time += 1
        self.departed += self.connection.simulation.getDepartedNumber()
        self.completed += self.connection.simulation.getArrivedNumber()
        entries, exits = defaultdict(int), defaultdict(int)
        active = set(self.connection.vehicle.getIDList())
        for vehicle in active:
            edge = self.connection.vehicle.getRoadID(vehicle)
            old = self.last_edges.get(vehicle)
            if edge in EDGE_ENDPOINTS and edge != old:
                if old:
                    exits[old] += 1
                entries[edge] += 1
                self.last_edges[vehicle] = edge
        for vehicle in set(self.last_edges) - active:
            exits[self.last_edges.pop(vehicle)] += 1
        self.history.append((self.time, dict(entries), dict(exits)))
        while self.history and self.history[0][0] <= self.time - 60:
            self.history.popleft()
        queues = [self.connection.edge.getLastStepHaltingNumber(edge) for edge in EDGE_ENDPOINTS]
        # Logical edge queues exclude SUMO's internal junction lanes, but the
        # contract's network waiting metric includes every halted vehicle.
        internal_halted = sum(self.connection.vehicle.getSpeed(v) < 0.1 for v in active
                              if self.connection.vehicle.getRoadID(v).startswith(":"))
        self.waiting += sum(queues) + internal_halted
        self.max_queue = max(self.max_queue, *queues)
        for junction, options in self.phase_map.items():
            phase = self.connection.trafficlight.getPhase(junction)
            if phase != self.previous_phase[junction]:
                for phase_id, (index, _) in options.items():
                    if phase == index:
                        if phase_id in self.pending:
                            self.green_durations[phase_id] = self.pending.pop(phase_id)
                        # simulationStep has already consumed the first second
                        # of this phase when its transition becomes observable.
                        self.connection.trafficlight.setPhaseDuration(junction, self.green_durations[phase_id] - 1)
                self.previous_phase[junction] = phase
        self._incidents()
        if self.time >= self.config.duration_s:
            self.status = "completed"
        return self.get_state()

    def get_state(self):
        if not self.connection:
            raise RuntimeError("simulation has not started")
        flows_in, flows_out = defaultdict(int), defaultdict(int)
        for _, entries, exits in self.history:
            for edge, count in entries.items(): flows_in[edge] += count
            for edge, count in exits.items(): flows_out[edge] += count
        scale = 60 / min(self.time, 60) if self.time else 0
        incidents = [{"incident_id": i.incident_id, "edge_id": i.edge_id,
                      "junction_id": next(n for n in EDGE_ENDPOINTS[i.edge_id] if n in JUNCTION_COORDINATES),
                      "status": "scheduled" if self.time < i.start_s else "active" if self.time < i.end_s else "cleared"}
                     for i in self.config.incidents]
        edges = []
        for edge, (start, end) in EDGE_ENDPOINTS.items():
            lane = self.connection.edge.getLaneNumber(edge)
            length = sum(self.connection.lane.getLength(f"{edge}_{i}") for i in range(lane))
            edges.append(dict(edge_id=edge, from_node=start, to_node=end,
                              queue_length=self.connection.edge.getLastStepHaltingNumber(edge),
                              vehicle_count=self.connection.edge.getLastStepVehicleNumber(edge),
                              storage_capacity_vehicles=int(length / 7.5),
                              incoming_flow_per_min=flows_in[edge] * scale, outgoing_flow_per_min=flows_out[edge] * scale,
                              incident_active=any(i["edge_id"] == edge and i["status"] == "active" for i in incidents)))
        junctions, options = [], []
        for junction, (x, y) in JUNCTION_COORDINATES.items():
            phase = self.connection.trafficlight.getPhase(junction)
            phase_id = next((p for p, (i, _) in self.phase_map[junction].items() if i == phase), f"{junction}:clearance")
            incoming = [e for e in edges if e["to_node"] == junction]
            outgoing = [e for e in edges if e["from_node"] == junction]
            junctions.append(dict(junction_id=junction, x=float(x), y=float(y), queue_length=sum(e["queue_length"] for e in incoming),
                                  signal_phase_id=phase_id, incoming_flow_per_min=sum(e["outgoing_flow_per_min"] for e in incoming),
                                  outgoing_flow_per_min=sum(e["incoming_flow_per_min"] for e in outgoing)))
            for pid, (_, movements) in self.phase_map[junction].items():
                options.append(dict(junction_id=junction, phase_id=pid, movement_ids=movements,
                                    min_green_s=10, max_green_s=45, current_green_s=self.green_durations[pid]))
        vehicles = []
        for vid in self.connection.vehicle.getIDList():
            x, y = self.connection.vehicle.getPosition(vid)
            edge = self.connection.vehicle.getRoadID(vid)
            vehicles.append(dict(vehicle_id=vid, x=x, y=y, edge_id=edge if edge in EDGE_ENDPOINTS else None,
                                 speed_mps=self.connection.vehicle.getSpeed(vid)))
        state = dict(run_id=self.run_id, simulation_time_s=self.time, status=self.status, mode=self.config.mode,
                     junctions=junctions, edges=edges, vehicles=vehicles, incidents=incidents, signal_options=options,
                     metrics=dict(active_vehicles=len(vehicles), completed_trips=self.completed,
                                  total_waiting_vehicle_s=float(self.waiting), max_queue_vehicles=self.max_queue,
                                  departed_vehicles=self.departed,
                                  pending_departures=max(0, sum(t <= self.time for t in self.departure_times) - self.departed)))
        return SimulationState.model_validate(state).model_dump()

    def apply_command(self, command):
        command_id = command.get("command_id", "") if isinstance(command, dict) else ""
        def rejected(reason): return {"command_id": command_id, "status": "rejected", "reason": reason}
        if not command_id or not isinstance(command_id, str):
            return rejected("command_id is required")
        if not self.connection or self.status != "running": return rejected("simulation is not running")
        if self.config.mode == "baseline": return rejected("baseline does not accept commands")
        if command.get("type") != "set_green_duration": return rejected("unsupported command type")
        try:
            cmd = SetGreenDurationCommand.model_validate(command)
        except ValueError:
            return rejected("invalid command")
        if cmd.phase_id not in self.phase_map[cmd.junction_id]: return rejected("unknown phase")
        if not 10 <= cmd.duration_s <= 45: return rejected("duration outside phase bounds")
        self.pending[cmd.phase_id] = cmd.duration_s
        return {"command_id": command_id, "status": "accepted", "reason": "scheduled"}

    def close(self):
        try:
            if self.connection is not None:
                try: self.connection.close()
                finally: self.connection = None
        finally:
            if self._temp is not None:
                self._temp.cleanup()
                self._temp = None
