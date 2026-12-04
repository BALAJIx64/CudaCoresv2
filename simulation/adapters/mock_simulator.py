"""Explicitly labeled synthetic mock simulator for contract and integration testing."""

from __future__ import annotations

from uuid import uuid4

from shared.constants import (
    AuthorizationStatus,
    CommandStatus,
    IncidentStatus,
    ManagementMode,
    VehicleClass,
    VehicleLifecycleState,
)
from shared.contracts import (
    CommandAcknowledgement,
    IncidentGroundTruth,
    IncidentRequest,
    JunctionState,
    NetworkDefinition,
    Point3D,
    RoadState,
    SignalPlan,
    SignalState,
    SimulatorCommand,
    TrafficSnapshot,
    VehicleState,
)
from simulation.interface import EngineCapabilities, SimulationConfig


class MockSimulator:
    """Synthetic mock implementation of SimulatorEngine. Never represent outputs as real traffic."""

    def __init__(self) -> None:
        self._config: SimulationConfig | None = None
        self._running = False
        self._paused = False
        self._sequence = 0
        self._sim_time_s = 0.0
        self._mode = ManagementMode.MANUAL
        self._mode_epoch = 0
        self._manual_plan: SignalPlan | None = None
        self._commands: dict[str, CommandAcknowledgement] = {}
        self._pending_commands: dict[str, SimulatorCommand] = {}
        self._incidents: dict[str, IncidentGroundTruth] = {}
        self._vehicles: list[VehicleState] = []

    def get_capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            engine_name="mock-contract-simulator",
            engine_version="2.0.0",
            is_mock=True,
            supports_vehicle_rerouting=True,
            supports_signal_timing=True,
            supports_emergency_priority=True,
            supports_incidents=True,
            supports_live_pause_resume=True,
        )

    def initialize(self, config: SimulationConfig) -> None:
        self._config = config
        self._mode = config.initial_mode
        self._manual_plan = config.initial_signal_plan
        self.reset()

    def _require_config(self) -> SimulationConfig:
        if self._config is None:
            raise RuntimeError("Simulator is not initialized")
        return self._config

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

    def reset(self) -> None:
        cfg = self._require_config()
        self._running = False
        self._paused = False
        self._sequence = 0
        self._sim_time_s = 0.0
        self._mode = cfg.initial_mode
        self._mode_epoch = 0
        self._commands.clear()
        self._pending_commands.clear()
        self._incidents.clear()
        entry_road = cfg.network.entry_gateways[0]
        road_obj = next(r for r in cfg.network.roads if r.road_id == entry_road)
        exit_road = cfg.network.exit_gateways[0]
        self._vehicles = [
            VehicleState(
                vehicle_id="mock_veh_1",
                vehicle_class=VehicleClass.CAR,
                position=Point3D(x_m=0.0, y_m=0.0, z_m=0.0),
                heading_deg=90.0,
                speed_mps=8.0,
                acceleration_mps2=0.0,
                road_id=entry_road,
                lane_id=road_obj.lanes[0].lane_id,
                destination_road_id=exit_road,
                remaining_route=[entry_road, exit_road],
                state=VehicleLifecycleState.MOVING,
                simulation_time_s=0.0,
            )
        ]

    def get_network(self) -> NetworkDefinition:
        return self._require_config().network

    def get_snapshot(self) -> TrafficSnapshot:
        cfg = self._require_config()
        road_states = [
            RoadState(
                road_id=r.road_id,
                queue_length_vehicles=0,
                flow_veh_per_h=0.0,
                occupancy_ratio=0.0,
                avg_speed_mps=r.speed_limit_mps,
                observable=True,
            )
            for r in cfg.network.roads
        ]
        junction_states = [
            JunctionState(
                junction_id=j.junction_id,
                active_phase_id="p1" if j.has_signal else None,
                phase_elapsed_s=self._sim_time_s,
                phase_remaining_s=15.0 if j.has_signal else None,
            )
            for j in cfg.network.junctions
        ]
        signal_states = [
            SignalState(junction_id=sg.junction_id, phase_id=sg.phases[0].phase_id, state_string="GGrr")
            for sg in cfg.network.signal_groups
        ]
        return TrafficSnapshot(
            run_id=cfg.run_id,
            network_id=cfg.network.network_id,
            sequence=self._sequence,
            simulation_time_s=round(self._sim_time_s, 3),
            management_mode=self._mode,
            mode_epoch=self._mode_epoch,
            vehicles=list(self._vehicles),
            road_states=road_states,
            junction_states=junction_states,
            signal_states=signal_states,
            is_mock=True,
        )

    def step(self) -> TrafficSnapshot:
        cfg = self._require_config()
        if not self._running or self._paused:
            return self.get_snapshot()
        self._sequence += 1
        self._sim_time_s = round(self._sim_time_s + cfg.step_duration_s, 3)
        for v in self._vehicles:
            v.simulation_time_s = self._sim_time_s
        for cmd_id, cmd in list(self._pending_commands.items()):
            if self._sim_time_s > cmd.expires_at_s:
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cfg.run_id,
                    status=CommandStatus.EXPIRED,
                    reason="Command expired before execution",
                    timestamp_s=self._sim_time_s,
                )
            else:
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cfg.run_id,
                    status=CommandStatus.APPLIED,
                    applied_state={"command_type": cmd.command_type},
                    reason="Mock simulator applied command",
                    timestamp_s=self._sim_time_s,
                )
            del self._pending_commands[cmd_id]
        return self.get_snapshot()

    def set_management_mode(self, mode: ManagementMode) -> int:
        cfg = self._require_config()
        if mode != self._mode:
            self._mode = mode
            self._mode_epoch += 1
            if mode == ManagementMode.MANUAL:
                for cmd_id in list(self._pending_commands):
                    self._commands[cmd_id] = CommandAcknowledgement(
                        command_id=cmd_id,
                        run_id=cfg.run_id,
                        status=CommandStatus.CANCELLED,
                        reason="Cancelled due to switch to MANUAL mode",
                        timestamp_s=self._sim_time_s,
                    )
                    del self._pending_commands[cmd_id]
        return self._mode_epoch

    def set_manual_signal_plan(self, plan: SignalPlan) -> None:
        cfg = self._require_config()
        if plan.network_id != cfg.network.network_id:
            raise ValueError("SignalPlan network_id does not match active network")
        self._manual_plan = plan

    def submit_command(self, command: SimulatorCommand) -> CommandAcknowledgement:
        cfg = self._require_config()
        if command.command_id in self._commands:
            return CommandAcknowledgement(
                command_id=command.command_id,
                run_id=cfg.run_id,
                status=CommandStatus.REJECTED,
                reason="Duplicate command_id",
                timestamp_s=self._sim_time_s,
            )
        if command.run_id != cfg.run_id:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=cfg.run_id,
                status=CommandStatus.REJECTED,
                reason="run_id mismatch",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack
        if self._mode != ManagementMode.AI_INJECTOR:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=cfg.run_id,
                status=CommandStatus.REJECTED,
                reason="AI commands are forbidden in MANUAL mode",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack
        if command.mode_epoch != self._mode_epoch:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=cfg.run_id,
                status=CommandStatus.REJECTED,
                reason="Stale mode_epoch",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack
        if command.expected_state_sequence < self._sequence or self._sim_time_s > command.expires_at_s:
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=cfg.run_id,
                status=CommandStatus.EXPIRED,
                reason="Stale snapshot sequence or expired command",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack
        if command.authorization_status not in (
            AuthorizationStatus.AUTONOMOUS_APPROVED,
            AuthorizationStatus.HUMAN_APPROVED,
        ):
            ack = CommandAcknowledgement(
                command_id=command.command_id,
                run_id=cfg.run_id,
                status=CommandStatus.REJECTED,
                reason="Command lacks required authorization",
                timestamp_s=self._sim_time_s,
            )
            self._commands[command.command_id] = ack
            return ack
        if command.command_type == "reroute_vehicle":
            ok, reason = cfg.network.validate_route(command.new_route_road_ids)
            if not ok:
                ack = CommandAcknowledgement(
                    command_id=command.command_id,
                    run_id=cfg.run_id,
                    status=CommandStatus.REJECTED,
                    reason=reason,
                    timestamp_s=self._sim_time_s,
                )
                self._commands[command.command_id] = ack
                return ack

        ack = CommandAcknowledgement(
            command_id=command.command_id,
            run_id=cfg.run_id,
            status=CommandStatus.ACCEPTED,
            reason="Command accepted and scheduled for next simulation step",
            timestamp_s=self._sim_time_s,
        )
        self._commands[command.command_id] = ack
        self._pending_commands[command.command_id] = command
        return ack

    def get_command_status(self, command_id: str) -> CommandAcknowledgement | None:
        return self._commands.get(command_id)

    def create_incident(self, request: IncidentRequest) -> IncidentGroundTruth:
        self._require_config()
        inc_id = f"inc_{uuid4().hex[:8]}"
        truth = IncidentGroundTruth(
            incident_id=inc_id,
            incident_type=request.incident_type,
            affected_road_ids=request.affected_road_ids,
            affected_lane_ids=request.affected_lane_ids,
            affected_junction_ids=request.affected_junction_ids,
            activated_at_s=self._sim_time_s,
            severity=request.severity,
            status=IncidentStatus.ACTIVE,
            cause_label=request.cause_label,
        )
        self._incidents[inc_id] = truth
        return truth

    def clear_incident(self, incident_id: str) -> IncidentGroundTruth:
        self._require_config()
        if incident_id not in self._incidents:
            raise KeyError(f"Unknown incident_id: {incident_id}")
        inc = self._incidents[incident_id]
        inc.status = IncidentStatus.RESOLVED
        inc.resolved_at_s = self._sim_time_s
        return inc
