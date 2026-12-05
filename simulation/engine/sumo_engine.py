"""Authoritative Eclipse SUMO + TraCI implementation of SimulatorEngine using bulk subscriptions."""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import traci.constants as tc

from shared.constants import (
    AuthorizationStatus,
    CommandStatus,
    ManagementMode,
    VehicleClass,
    VehicleLifecycleState,
)
from shared.contracts import (
    CommandAcknowledgement,
    EmergencyPriorityCommand,
    IncidentGroundTruth,
    IncidentRequest,
    NetworkDefinition,
    Point3D,
    RerouteVehicleCommand,
    RoadState,
    SetSignalTimingCommand,
    SignalPlan,
    SimulatorCommand,
    TrafficSnapshot,
    VehicleState,
)
from simulation.control.signal_controller import SafeSignalController
from simulation.incidents.incident_manager import IncidentManager
from simulation.interface import EngineCapabilities, SimulationConfig
from simulation.traffic.demand_generator import DemandGenerator, VTYPE_DEFINITIONS
from simulation.world.district_builder import SUMO_VCLASS_MAP

SUMO_HOME = os.environ.get("SUMO_HOME", r"C:\Program Files\SUMO")
os.environ.setdefault("SUMO_HOME", SUMO_HOME)
SUMO_EXE = str(Path(SUMO_HOME) / "bin" / "sumo.exe")
NETCONVERT_EXE = str(Path(SUMO_HOME) / "bin" / "netconvert.exe")

DEFAULT_DISTRICT_NET = Path("data/networks/urban_district_v2.net.xml")

_VEH_SUB_VARS = [
    tc.VAR_POSITION,
    tc.VAR_ANGLE,
    tc.VAR_SPEED,
    tc.VAR_ROAD_ID,
    tc.VAR_LANE_ID,
    tc.VAR_ROUTE_INDEX,
]
_EDGE_SUB_VARS = [
    tc.LAST_STEP_VEHICLE_HALTING_NUMBER,
    tc.LAST_STEP_OCCUPANCY,
    tc.LAST_STEP_MEAN_SPEED,
    tc.LAST_STEP_VEHICLE_NUMBER,
]
_LANE_SUB_VARS = [
    tc.LANE_ALLOWED,
    tc.LANE_DISALLOWED,
]


def _build_temp_net_from_def(network: NetworkDefinition, out_dir: Path) -> Path:
    """Compile any NetworkDefinition into a SUMO .net.xml (LHT) for engine execution."""
    nod_path = out_dir / "custom.nod.xml"
    edg_path = out_dir / "custom.edg.xml"
    net_path = out_dir / "custom.net.xml"

    nod_lines = ["<nodes>"]
    for j in network.junctions:
        ntype = "traffic_light" if j.has_signal else "priority"
        nod_lines.append(f'  <node id="{j.junction_id}" x="{j.position.x_m:.2f}" y="{j.position.y_m:.2f}" type="{ntype}"/>')
    nod_lines.append("</nodes>")
    nod_path.write_text("\n".join(nod_lines), encoding="utf-8")

    edg_lines = ["<edges>"]
    for r in network.roads:
        allow = " ".join(SUMO_VCLASS_MAP[c] for c in r.lanes[0].allowed_classes)
        shape_pts = r.lanes[0].geometry
        shape_attr = ""
        if len(shape_pts) >= 2:
            shape_str = " ".join(f"{p.x_m:.2f},{p.y_m:.2f}" for p in shape_pts)
            shape_attr = f' shape="{shape_str}"'
        edg_lines.append(
            f'  <edge id="{r.road_id}" from="{r.from_junction_id}" to="{r.to_junction_id}" '
            f'numLanes="{r.lane_count}" speed="{r.speed_limit_mps:.2f}" allow="{allow}"{shape_attr}/>'
        )
    edg_lines.append("</edges>")
    edg_path.write_text("\n".join(edg_lines), encoding="utf-8")

    subprocess.run(
        [
            NETCONVERT_EXE,
            "-n", str(nod_path),
            "-e", str(edg_path),
            "-o", str(net_path),
            "--lefthand", "true",
            "--no-turnarounds", "true",
            "--offset.disable-normalization", "true",
            "--tls.yellow.time", "3",
            "--tls.allred.time", "1",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return net_path


class SumoSimulatorEngine:
    """Single-owner authoritative SUMO/TraCI simulator using bulk subscriptions."""

    def __init__(self, target_active_vehicles: int = 150) -> None:
        self._target_active_vehicles = target_active_vehicles
        self._config: SimulationConfig | None = None
        self._running = False
        self._paused = False
        self._sequence = 0
        self._sim_time_s = 0.0
        self._mode = ManagementMode.MANUAL
        self._mode_epoch = 0

        self._signals: SafeSignalController | None = None
        self._demand: DemandGenerator | None = None
        self._incidents: IncidentManager | None = None

        self._commands: dict[str, CommandAcknowledgement] = {}
        self._pending_commands: dict[str, SimulatorCommand] = {}
        self._scheduled_signal_cmds: dict[str, SetSignalTimingCommand] = {}
        self._rerouted_vehicles: set[str] = set()
        self._vehicle_routes: dict[str, list[str]] = {}
        self._vehicle_destinations: dict[str, str] = {}
        self._vehicle_classes: dict[str, VehicleClass] = {}
        self._prev_speeds: dict[str, float] = {}
        self._prev_vehicle_lanes: dict[str, str] = {}
        self._subscribed_vehicles: set[str] = set()
        self._subscribed_lanes: set[str] = set()

        self._spawned_count = 0
        self._completed_count = 0
        self._completed_emergency_count = 0
        self._arrived_vehicle_ids: set[str] = set()
        self._arrived_emergency_ids: set[str] = set()
        self._safety_violations_count = 0
        self._safety_violations_measured = False
        self._prev_colliding_ids: set[str] = set()
        self._prev_blocked_lane_violators: set[str] = set()
        self._last_observed_lanes: dict[str, bool] = {}
        self._last_observed_lanes_seq = -1
        self._in_system_count = 0
        self.last_sumo_step_ms = 0.0
        self.last_telemetry_build_ms = 0.0

        self._tmp_dir: tempfile.TemporaryDirectory[str] | None = None
        self._traci_label: str | None = None
        self._traci = None
        self._last_snapshot: TrafficSnapshot | None = None

    def get_capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            engine_name="eclipse-sumo-traci",
            engine_version="1.29.0",
            is_mock=False,
            supports_vehicle_rerouting=True,
            supports_signal_timing=True,
            supports_emergency_priority=True,
            supports_incidents=True,
            supports_live_pause_resume=True,
        )

    def _require_config(self) -> SimulationConfig:
        if self._config is None:
            raise RuntimeError("SumoSimulatorEngine is not initialized")
        return self._config

    def _close_traci(self) -> None:
        if self._traci is not None and self._traci_label is not None:
            try:
                self._traci.switch(self._traci_label)
                self._traci.close()
            except Exception:
                pass
        self._traci_label = None
        if self._tmp_dir is not None:
            try:
                self._tmp_dir.cleanup()
            except Exception:
                pass
            self._tmp_dir = None

    def initialize(self, config: SimulationConfig) -> None:
        self._close_traci()
        self._config = config
        self._mode = config.initial_mode
        self._mode_epoch = 0
        self.reset()

    def start(self) -> None:
        self._require_config()
        self._running = True
        self._paused = False

    def pause(self) -> None:
        self._require_config()
        if not self._running:
            raise RuntimeError("Simulator is not running")
        self._paused = True

    def resume(self) -> None:
        self._require_config()
        if not self._running:
            raise RuntimeError("Simulator is not running")
        self._paused = False

    def stop(self) -> None:
        self._running = False
        self._paused = False
        self._close_traci()

    def reset(self) -> None:
        cfg = self._require_config()
        self._close_traci()

        self._running = False
        self._paused = False
        self._sequence = 0
        self._sim_time_s = 0.0
        self._mode = cfg.initial_mode
        self._mode_epoch = 0
        self._commands.clear()
        self._pending_commands.clear()
        self._scheduled_signal_cmds.clear()
        self._rerouted_vehicles.clear()
        self._vehicle_routes.clear()
        self._vehicle_destinations.clear()
        self._vehicle_classes.clear()
        self._prev_speeds.clear()
        self._prev_vehicle_lanes.clear()
        self._subscribed_vehicles.clear()
        self._subscribed_lanes.clear()
        self._spawned_count = 0
        self._completed_count = 0
        self._completed_emergency_count = 0
        self._arrived_vehicle_ids.clear()
        self._arrived_emergency_ids.clear()
        self._safety_violations_count = 0
        self._safety_violations_measured = False
        self._prev_colliding_ids.clear()
        self._prev_blocked_lane_violators.clear()
        self._last_observed_lanes.clear()
        self._last_observed_lanes_seq = -1
        self._in_system_count = 0

        self._signals = SafeSignalController(cfg.network, cfg.initial_signal_plan)
        self._demand = DemandGenerator(cfg.network, seed=cfg.seed, target_active_vehicles=self._target_active_vehicles)
        self._incidents = IncidentManager(cfg.network, self._signals, self._demand)

        self._tmp_dir = tempfile.TemporaryDirectory(prefix="brain_sumo_")
        tmp_path = Path(self._tmp_dir.name)
        if cfg.network.network_id == "brain-urban-district-v2" and DEFAULT_DISTRICT_NET.exists():
            net_path = DEFAULT_DISTRICT_NET.resolve()
        else:
            net_path = _build_temp_net_from_def(cfg.network, tmp_path)

        rou_path = tmp_path / "initial.rou.xml"
        rou_path.write_text(f"<routes>\n{VTYPE_DEFINITIONS}\n</routes>\n", encoding="utf-8")

        cfg_path = tmp_path / "brain.sumocfg"
        cfg_path.write_text(
            f'<configuration>\n'
            f'  <input><net-file value="{net_path}"/><route-files value="{rou_path}"/></input>\n'
            f'  <time><begin value="0"/><step-length value="{cfg.step_duration_s}"/></time>\n'
            f'  <processing><time-to-teleport value="-1"/></processing>\n'
            f'</configuration>\n',
            encoding="utf-8",
        )

        import traci

        self._traci = traci
        self._traci_label = f"brain_{cfg.run_id}_{uuid4().hex[:6]}"
        traci.start(
            [
                SUMO_EXE,
                "-c", str(cfg_path),
                "--seed", str(cfg.seed),
                "--no-step-log", "true",
                "--no-warnings", "true",
            ],
            label=self._traci_label,
        )
        traci.switch(self._traci_label)
        self._signals.bind_sumo_tls(traci)

        # Subscribe to all edges and lanes once for zero-overhead telemetry extraction
        existing_lanes = set(traci.lane.getIDList())
        for road in cfg.network.roads:
            traci.edge.subscribe(road.road_id, _EDGE_SUB_VARS)
            for lane in road.lanes:
                if lane.lane_id in existing_lanes:
                    traci.lane.subscribe(lane.lane_id, _LANE_SUB_VARS)
                    self._subscribed_lanes.add(lane.lane_id)

        self._last_snapshot = self._build_snapshot()

    def _switch_traci(self):
        if self._traci is None or self._traci_label is None:
            raise RuntimeError("SUMO TraCI session is not active")
        self._traci.switch(self._traci_label)
        return self._traci

    def get_network(self) -> NetworkDefinition:
        return self._require_config().network

    def get_snapshot(self) -> TrafficSnapshot:
        self._require_config()
        if self._last_snapshot is None:
            self._last_snapshot = self._build_snapshot()
        return self._last_snapshot

    def set_management_mode(self, mode: ManagementMode) -> int:
        self._require_config()
        if mode != self._mode:
            self._mode = mode
            self._mode_epoch += 1
            if mode == ManagementMode.MANUAL:
                for cmd_id, cmd in list(self._pending_commands.items()):
                    ack = self._commands.get(cmd_id)
                    if ack and not ack.is_terminal:
                        self._commands[cmd_id] = CommandAcknowledgement(
                            command_id=cmd_id,
                            run_id=cmd.run_id,
                            status=CommandStatus.CANCELLED,
                            reason="Cancelled on switch to MANUAL mode",
                            timestamp_s=self._sim_time_s,
                        )
                self._pending_commands.clear()
                for cmd_id, cmd in list(self._scheduled_signal_cmds.items()):
                    ack = self._commands.get(cmd_id)
                    if ack and not ack.is_terminal:
                        self._commands[cmd_id] = CommandAcknowledgement(
                            command_id=cmd_id,
                            run_id=cmd.run_id,
                            status=CommandStatus.CANCELLED,
                            reason="Cancelled on switch to MANUAL mode",
                            timestamp_s=self._sim_time_s,
                        )
                self._scheduled_signal_cmds.clear()
                if self._signals is not None:
                    self._signals.restore_manual_plan()
        return self._mode_epoch

    def set_manual_signal_plan(self, plan: SignalPlan) -> None:
        self._require_config()
        if self._signals is None:
            raise RuntimeError("Signal controller unavailable")
        self._signals.set_manual_plan(plan)

    def submit_command(self, command: SimulatorCommand) -> CommandAcknowledgement:
        cfg = self._require_config()
        if command.command_id in self._commands:
            return CommandAcknowledgement(
                command_id=command.command_id,
                run_id=command.run_id,
                status=CommandStatus.REJECTED,
                reason="Duplicate command_id",
                timestamp_s=self._sim_time_s,
            )

        if command.run_id != cfg.run_id:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=command.run_id,
                status=CommandStatus.REJECTED,
                reason="Mismatched run_id",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack

        if self._mode != ManagementMode.AI_INJECTOR:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=command.run_id,
                status=CommandStatus.REJECTED,
                reason="Simulator is in MANUAL mode",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack

        if command.mode_epoch != self._mode_epoch:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=command.run_id,
                status=CommandStatus.REJECTED,
                reason=f"Stale mode_epoch {command.mode_epoch} != {self._mode_epoch}",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack

        if command.expires_at_s <= self._sim_time_s:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=command.run_id,
                status=CommandStatus.EXPIRED,
                reason="Command already expired at submission",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack

        if self._sequence - command.expected_state_sequence > 15:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=command.run_id,
                status=CommandStatus.REJECTED,
                reason=f"Stale expected_state_sequence {command.expected_state_sequence} vs {self._sequence}",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack

        if command.authorization_status == AuthorizationStatus.HUMAN_REJECTED:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=command.run_id,
                status=CommandStatus.REJECTED,
                reason="Command rejected by human operator",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack

        if command.authorization_status == AuthorizationStatus.PENDING_APPROVAL:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=command.run_id,
                status=CommandStatus.ACCEPTED,
                reason="Accepted pending human approval",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            self._pending_commands[command.command_id] = command
            return ack

        if isinstance(command, RerouteVehicleCommand):
            vclass = self._vehicle_classes.get(command.vehicle_id)
            ok, msg = cfg.network.validate_route(command.new_route_road_ids, vclass)
            if not ok:
                ack = CommandAcknowledgement(
                    command_id=command.command_id,
                    run_id=command.run_id,
                    status=CommandStatus.REJECTED,
                    reason=msg,
                    timestamp_s=self._sim_time_s,
                )
                self._commands[command.command_id] = ack
                return ack

        if isinstance(command, SetSignalTimingCommand) and self._signals is not None:
            ok, msg = self._signals.validate_phase_timing(
                command.junction_id, command.phase_id, command.green_duration_s
            )
            if not ok:
                ack = CommandAcknowledgement(
                    command_id=command.command_id,
                    run_id=command.run_id,
                    status=CommandStatus.REJECTED,
                    reason=msg,
                    timestamp_s=self._sim_time_s,
                )
                self._commands[command.command_id] = ack
                return ack

        ack = CommandAcknowledgement(
            command_id=command.command_id,
            run_id=command.run_id,
            status=CommandStatus.SCHEDULED,
            reason="Validated and scheduled for next simulation step",
            timestamp_s=self._sim_time_s,
        )
        self._commands[command.command_id] = ack
        self._pending_commands[command.command_id] = command
        return ack

    def get_command_status(self, command_id: str) -> CommandAcknowledgement | None:
        return self._commands.get(command_id)

    def create_incident(self, request: IncidentRequest) -> IncidentGroundTruth:
        self._require_config()
        if self._incidents is None:
            raise RuntimeError("Incident manager unavailable")
        traci = self._switch_traci()
        return self._incidents.create_incident(request, self._sim_time_s, traci)

    def clear_incident(self, incident_id: str) -> IncidentGroundTruth:
        self._require_config()
        if self._incidents is None:
            raise RuntimeError("Incident manager unavailable")
        traci = self._switch_traci()
        return self._incidents.clear_incident(incident_id, self._sim_time_s, traci)

    def step(self) -> TrafficSnapshot:
        cfg = self._require_config()
        if not self._running:
            raise RuntimeError("Simulator is not running")
        if self._paused:
            return self.get_snapshot()

        traci = self._switch_traci()

        # 1. Process scheduled commands
        self._apply_pending_commands(traci)

        # 2. Spawn continuous deterministic OD vehicles using accurate in-system count
        if self._demand is not None:
            blocked_roads = self._incidents.get_blocked_road_ids() if self._incidents is not None else set()
            batch = self._demand.next_vehicle_batch(self._in_system_count, blocked_roads=blocked_roads)
            for vid, trip in batch:
                if trip.origin_road_id in blocked_roads:
                    continue
                route_id = f"rt_{vid}"
                try:
                    route_list = list(trip.route_road_ids)
                    traci.route.add(route_id, route_list)
                    traci.vehicle.add(
                        vid,
                        route_id,
                        typeID=trip.vehicle_class.value,
                        depart="now",
                        departLane="best",
                        departSpeed="max",
                    )
                    self._vehicle_routes[vid] = route_list
                    self._vehicle_destinations[vid] = trip.destination_road_id
                    self._vehicle_classes[vid] = trip.vehicle_class
                    self._spawned_count += 1
                    self._in_system_count += 1
                except Exception:
                    continue

        # 3. Step incidents and safe signal controller
        if self._incidents is not None:
            self._incidents.step(self._sim_time_s, traci)
        if self._signals is not None:
            self._signals.step(cfg.step_duration_s, traci)

        # 4. Advance SUMO physics (1 IPC step)
        t_sumo0 = time.perf_counter()
        traci.simulationStep()
        self.last_sumo_step_ms = round((time.perf_counter() - t_sumo0) * 1000.0, 2)

        self._sequence += 1
        self._sim_time_s = float(traci.simulation.getTime())

        # Reconcile scheduled signal commands only after signal controller and SUMO step advance
        self._reconcile_scheduled_signal_commands()

        # Subscribe newly departed vehicles once; clean up arrived vehicles without duplicate counting
        for vid in traci.simulation.getDepartedIDList():
            if vid not in self._subscribed_vehicles:
                traci.vehicle.subscribe(vid, _VEH_SUB_VARS)
                self._subscribed_vehicles.add(vid)

        arrived_ids = traci.simulation.getArrivedIDList()
        if arrived_ids:
            for vid in arrived_ids:
                if vid not in self._arrived_vehicle_ids:
                    self._arrived_vehicle_ids.add(vid)
                    self._completed_count += 1
                    self._in_system_count = max(0, self._in_system_count - 1)
                    if self._vehicle_classes.get(vid) in (VehicleClass.AMBULANCE, VehicleClass.POLICE):
                        if vid not in self._arrived_emergency_ids:
                            self._arrived_emergency_ids.add(vid)
                            self._completed_emergency_count = len(self._arrived_emergency_ids)
                self._subscribed_vehicles.discard(vid)
                self._vehicle_routes.pop(vid, None)
                self._vehicle_destinations.pop(vid, None)
                self._vehicle_classes.pop(vid, None)
                self._prev_speeds.pop(vid, None)
                self._prev_vehicle_lanes.pop(vid, None)

        # Measure observable safety violations from SUMO collision state & blocked-lane intrusions
        colliding = set(traci.simulation.getCollidingVehiclesIDList())
        new_collisions = colliding - self._prev_colliding_ids
        if new_collisions:
            self._safety_violations_count += len(new_collisions)
        self._prev_colliding_ids = colliding

        t_tel0 = time.perf_counter()
        self._last_snapshot = self._build_snapshot()
        self.last_telemetry_build_ms = round((time.perf_counter() - t_tel0) * 1000.0, 2)
        self._safety_violations_measured = True
        return self._last_snapshot

    def _apply_pending_commands(self, traci) -> None:
        if not self._pending_commands:
            return
        active_subs = traci.vehicle.getAllSubscriptionResults()
        for cmd_id, cmd in list(self._pending_commands.items()):
            if cmd.expires_at_s <= self._sim_time_s:
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cmd.run_id,
                    status=CommandStatus.EXPIRED,
                    reason="Command expired before execution",
                    timestamp_s=self._sim_time_s,
                )
                self._pending_commands.pop(cmd_id, None)
                continue

            if cmd.authorization_status == AuthorizationStatus.PENDING_APPROVAL:
                continue

            if isinstance(cmd, RerouteVehicleCommand):
                if cmd.vehicle_id not in active_subs:
                    self._commands[cmd_id] = CommandAcknowledgement(
                        command_id=cmd_id,
                        run_id=cmd.run_id,
                        status=CommandStatus.FAILED,
                        reason=f"Vehicle {cmd.vehicle_id} is not active",
                        timestamp_s=self._sim_time_s,
                    )
                    self._pending_commands.pop(cmd_id, None)
                    continue
                try:
                    cur_road = active_subs[cmd.vehicle_id].get(tc.VAR_ROAD_ID, "")
                    new_route = list(cmd.new_route_road_ids)
                    if cur_road and not cur_road.startswith(":") and new_route[0] != cur_road:
                        new_route = [cur_road] + new_route
                    traci.vehicle.setRoute(cmd.vehicle_id, new_route)
                    self._vehicle_routes[cmd.vehicle_id] = new_route
                    self._vehicle_destinations[cmd.vehicle_id] = new_route[-1]
                    self._rerouted_vehicles.add(cmd.vehicle_id)
                    self._commands[cmd_id] = CommandAcknowledgement(
                        command_id=cmd_id,
                        run_id=cmd.run_id,
                        status=CommandStatus.APPLIED,
                        applied_state={"vehicle_id": cmd.vehicle_id, "route": new_route},
                        reason="Vehicle route updated in SUMO",
                        timestamp_s=self._sim_time_s,
                    )
                except Exception as exc:
                    self._commands[cmd_id] = CommandAcknowledgement(
                        command_id=cmd_id,
                        run_id=cmd.run_id,
                        status=CommandStatus.FAILED,
                        reason=f"SUMO setRoute failed: {exc}",
                        timestamp_s=self._sim_time_s,
                    )
                self._pending_commands.pop(cmd_id, None)

            elif isinstance(cmd, SetSignalTimingCommand):
                if self._signals is None:
                    self._commands[cmd_id] = CommandAcknowledgement(
                        command_id=cmd_id,
                        run_id=cmd.run_id,
                        status=CommandStatus.FAILED,
                        reason="Signal controller unavailable",
                        timestamp_s=self._sim_time_s,
                    )
                    self._pending_commands.pop(cmd_id, None)
                    continue
                ok, msg = self._signals.request_phase_timing(cmd.junction_id, cmd.phase_id, cmd.green_duration_s)
                if not ok:
                    self._commands[cmd_id] = CommandAcknowledgement(
                        command_id=cmd_id,
                        run_id=cmd.run_id,
                        status=CommandStatus.FAILED,
                        reason=msg,
                        timestamp_s=self._sim_time_s,
                    )
                else:
                    self._scheduled_signal_cmds[cmd_id] = cmd
                self._pending_commands.pop(cmd_id, None)

            elif isinstance(cmd, EmergencyPriorityCommand):
                if self._signals is None:
                    continue
                results: dict[str, str] = {}
                all_ok = True
                for jid in cmd.corridor_junction_ids:
                    pid = cmd.target_phase_ids.get(jid)
                    if not pid:
                        all_ok = False
                        results[jid] = "missing target phase"
                        continue
                    ok, msg = self._signals.request_phase_timing(jid, pid, 25.0)
                    if not ok:
                        all_ok = False
                    results[jid] = msg
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cmd.run_id,
                    status=CommandStatus.APPLIED if all_ok else CommandStatus.FAILED,
                    applied_state={"corridor": results} if all_ok else None,
                    reason="Emergency corridor signal priority scheduled" if all_ok else f"Partial/failed: {results}",
                    timestamp_s=self._sim_time_s,
                )
                self._pending_commands.pop(cmd_id, None)

    def _build_snapshot(self) -> TrafficSnapshot:
        cfg = self._require_config()
        traci = self._switch_traci()
        dt = max(cfg.step_duration_s, 1e-3)

        stopped_incidents = self._incidents.get_stopped_vehicle_ids() if self._incidents else set()
        blocked_roads = self._incidents.get_blocked_road_ids() if self._incidents else set()

        veh_subs = traci.vehicle.getAllSubscriptionResults()
        edge_subs = traci.edge.getAllSubscriptionResults()
        tls_subs = traci.trafficlight.getAllSubscriptionResults()
        lane_subs = traci.lane.getAllSubscriptionResults()
        blocked_lanes = self._incidents.get_blocked_lane_ids() if self._incidents else set()

        # Check active non-incident vehicles newly entering a disallowed blocked lane
        if blocked_lanes:
            violators: set[str] = set()
            for vid, data in veh_subs.items():
                if vid in stopped_incidents:
                    continue
                raw_lane = data.get(tc.VAR_LANE_ID, "")
                prev_lane = self._prev_vehicle_lanes.get(vid)
                if raw_lane in blocked_lanes and prev_lane is not None and prev_lane != raw_lane:
                    violators.add(vid)
            new_violators = violators - self._prev_blocked_lane_violators
            if new_violators:
                self._safety_violations_count += len(new_violators)
            self._prev_blocked_lane_violators = violators
        else:
            self._prev_blocked_lane_violators.clear()

        for vid, data in veh_subs.items():
            raw_lane = data.get(tc.VAR_LANE_ID, "")
            if raw_lane:
                self._prev_vehicle_lanes[vid] = raw_lane

        # Compute authoritative lane availability without inferring unmeasured lanes as open
        obs_lanes: dict[str, bool] = {}
        all_sumo_classes = {"passenger", "bus", "truck", "authority", "emergency"}
        for road in cfg.network.roads:
            for lane in road.lanes:
                ldata = lane_subs.get(lane.lane_id)
                if ldata is None:
                    # Genuinely unknown if SUMO did not publish a lane observation for this step
                    continue
                disallowed = set(ldata.get(tc.LANE_DISALLOWED, ()))
                allowed = set(ldata.get(tc.LANE_ALLOWED, ()))
                expected = (
                    {SUMO_VCLASS_MAP[vc] for vc in lane.allowed_classes if vc in SUMO_VCLASS_MAP}
                    if lane.allowed_classes
                    else all_sumo_classes
                )
                is_closed = (
                    lane.lane_id in blocked_lanes
                    or expected.issubset(disallowed)
                    or (bool(allowed) and not (expected & allowed))
                )
                obs_lanes[lane.lane_id] = not is_closed
        self._last_observed_lanes = obs_lanes
        self._last_observed_lanes_seq = self._sequence

        vehicles: list[VehicleState] = []
        default_entry = cfg.network.entry_gateways[0]

        for vid, data in veh_subs.items():
            x, y = data[tc.VAR_POSITION]
            angle = round(float(data[tc.VAR_ANGLE]), 2) % 360.0
            speed = max(0.0, float(data[tc.VAR_SPEED]))
            prev_spd = self._prev_speeds.get(vid, speed)
            accel = (speed - prev_spd) / dt
            self._prev_speeds[vid] = speed

            route = self._vehicle_routes.get(vid) or []
            r_idx = max(0, int(data.get(tc.VAR_ROUTE_INDEX, 0)))
            raw_road = data.get(tc.VAR_ROAD_ID, "")
            raw_lane = data.get(tc.VAR_LANE_ID, "")

            if raw_road.startswith(":") or not raw_road:
                road_id = route[min(r_idx, len(route) - 1)] if route else default_entry
                lane_id = f"{road_id}_0"
            else:
                road_id = raw_road
                lane_id = raw_lane if raw_lane and not raw_lane.startswith(":") else f"{road_id}_0"

            rem_route = route[r_idx:] if route else [road_id]
            dest_road = self._vehicle_destinations.get(vid) or (route[-1] if route else road_id)
            vclass = self._vehicle_classes.get(vid, VehicleClass.CAR)

            if vid in stopped_incidents:
                vstate = VehicleLifecycleState.STOPPED_INCIDENT
            elif speed < 0.25:
                vstate = VehicleLifecycleState.WAITING
            elif accel < -0.5:
                vstate = VehicleLifecycleState.BRAKING
            else:
                vstate = VehicleLifecycleState.MOVING

            vehicles.append(
                VehicleState(
                    vehicle_id=vid,
                    vehicle_class=vclass,
                    position=Point3D(x_m=round(x, 3), y_m=round(y, 3), z_m=0.0),
                    heading_deg=angle,
                    speed_mps=round(speed, 3),
                    acceleration_mps2=round(accel, 3),
                    road_id=road_id,
                    lane_id=lane_id,
                    destination_road_id=dest_road,
                    remaining_route=rem_route,
                    state=vstate,
                    simulation_time_s=round(self._sim_time_s, 3),
                )
            )

        road_states: list[RoadState] = []
        for r in cfg.network.roads:
            edata = edge_subs.get(r.road_id)
            if edata:
                halt = int(edata[tc.LAST_STEP_VEHICLE_HALTING_NUMBER])
                occ = min(1.0, max(0.0, float(edata[tc.LAST_STEP_OCCUPANCY])))
                avg_spd = max(0.0, float(edata[tc.LAST_STEP_MEAN_SPEED]))
                veh_n = int(edata[tc.LAST_STEP_VEHICLE_NUMBER])
                flow = round((veh_n * avg_spd / max(r.length_m, 1.0)) * 3600.0, 2)
                road_states.append(
                    RoadState(
                        road_id=r.road_id,
                        queue_length_vehicles=halt,
                        flow_veh_per_h=flow,
                        occupancy_ratio=round(occ, 4),
                        avg_speed_mps=round(avg_spd, 3),
                        observable=r.road_id not in blocked_roads,
                    )
                )
            else:
                road_states.append(RoadState(road_id=r.road_id, observable=r.road_id not in blocked_roads))

        j_states, s_states = (
            self._signals.get_states(tls_subs) if self._signals is not None else ([], [])
        )

        return TrafficSnapshot(
            run_id=cfg.run_id,
            network_id=cfg.network.network_id,
            sequence=self._sequence,
            simulation_time_s=round(self._sim_time_s, 3),
            management_mode=self._mode,
            mode_epoch=self._mode_epoch,
            vehicles=vehicles,
            road_states=road_states,
            junction_states=j_states,
            signal_states=s_states,
            is_mock=False,
        )

    def _reconcile_scheduled_signal_commands(self) -> None:
        if not self._scheduled_signal_cmds:
            return
        for cmd_id, cmd in list(self._scheduled_signal_cmds.items()):
            if self._signals is None:
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cmd.run_id,
                    status=CommandStatus.FAILED,
                    reason="Signal controller unavailable",
                    timestamp_s=self._sim_time_s,
                )
                self._scheduled_signal_cmds.pop(cmd_id, None)
                continue
            applied, msg = self._signals.is_phase_timing_applied(
                cmd.junction_id, cmd.phase_id, cmd.green_duration_s
            )
            if applied:
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cmd.run_id,
                    status=CommandStatus.APPLIED,
                    applied_state={
                        "junction_id": cmd.junction_id,
                        "phase_id": cmd.phase_id,
                        "green_duration_s": cmd.green_duration_s,
                    },
                    reason=msg,
                    timestamp_s=self._sim_time_s,
                )
                self._scheduled_signal_cmds.pop(cmd_id, None)
            elif "signal failure" in msg:
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cmd.run_id,
                    status=CommandStatus.FAILED,
                    reason=msg,
                    timestamp_s=self._sim_time_s,
                )
                self._scheduled_signal_cmds.pop(cmd_id, None)
            elif cmd.expires_at_s <= self._sim_time_s:
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cmd.run_id,
                    status=CommandStatus.EXPIRED,
                    reason="Signal timing command expired before phase became active",
                    timestamp_s=self._sim_time_s,
                )
                self._scheduled_signal_cmds.pop(cmd_id, None)

    def observed_lanes(self, snapshot: TrafficSnapshot) -> dict[str, bool]:
        """Return authoritative lane availability for the given snapshot without inferring open lanes."""
        if (
            self._config is None
            or snapshot.run_id != self._config.run_id
            or snapshot.sequence != self._last_observed_lanes_seq
        ):
            return {}
        return dict(self._last_observed_lanes)

    def get_counters(self) -> dict[str, int]:
        counters: dict[str, int] = {
            "spawned_vehicles": self._spawned_count,
            "completed_trips": self._completed_count,
            "completed_emergency_trips": self._completed_emergency_count,
            "rerouted_vehicles": len(self._rerouted_vehicles),
        }
        if self._safety_violations_measured:
            counters["safety_violations"] = self._safety_violations_count
        return counters

    def list_active_incidents(self) -> list[IncidentGroundTruth]:
        return self._incidents.list_active() if self._incidents is not None else []
