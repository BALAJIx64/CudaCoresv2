"""Integration, safety, and responsive 8-agent closed-loop readiness tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.live import create_live_app
from backend.main import create_app
from backend.runtime.owner import Runtime
from backend.runtime.replay import network
from backend.storage.journal import Journal
from intelligence.analytics.benchmark import Experiment, compare
from intelligence.safety.commands import validate_envelope
from shared.constants import (
    AuthorizationStatus,
    CommandStatus,
    IncidentSeverity,
    IncidentType,
    ManagementMode,
    VehicleClass,
    VehicleLifecycleState,
)
from shared.contracts import (
    CommandAcknowledgement,
    EmergencyPriorityCommand,
    IncidentRequest,
    JunctionState,
    Point3D,
    RerouteVehicleCommand,
    RoadState,
    SetSignalTimingCommand,
    SignalState,
    TrafficSnapshot,
    VehicleState,
)
from simulation.adapters.mock_simulator import MockSimulator
from simulation.interface import SimulationConfig


class ResponsiveMockDistrictEngine(MockSimulator):
    """Explicitly mock 8-managed-junction simulator whose queues and routes respond to commands."""

    def reset(self):
        super().reset()
        self._spawned = 2
        self._completed = 0
        self._completed_emergency = 0
        self._extra_green_s = 0.0
        self._slow_blocked = False
        self._vehicles = [
            VehicleState(
                vehicle_id="car_1",
                vehicle_class=VehicleClass.CAR,
                position=Point3D(x_m=50.0, y_m=0.0, z_m=0.0),
                heading_deg=90.0,
                speed_mps=8.0,
                acceleration_mps2=0.0,
                road_id="in",
                lane_id="in-0",
                destination_road_id="end",
                remaining_route=["in", "slow", "end"],
                state=VehicleLifecycleState.MOVING,
                simulation_time_s=0.0,
            ),
            VehicleState(
                vehicle_id="amb_1",
                vehicle_class=VehicleClass.AMBULANCE,
                position=Point3D(x_m=20.0, y_m=0.0, z_m=0.0),
                heading_deg=90.0,
                speed_mps=9.0,
                acceleration_mps2=0.0,
                road_id="in",
                lane_id="in-0",
                destination_road_id="end",
                remaining_route=["in", "slow", "end"],
                state=VehicleLifecycleState.MOVING,
                simulation_time_s=0.0,
            ),
        ]

    def observed_lanes(self, snapshot):
        lanes = {lane.lane_id: True for road in self.get_network().roads for lane in road.lanes}
        if self._slow_blocked:
            lanes["slow-0"] = False
        return lanes

    def get_counters(self):
        return {
            "spawned_vehicles": self._spawned,
            "completed_trips": self._completed,
            "completed_emergency_trips": self._completed_emergency,
            "safety_violations": 0,
        }

    def create_incident(self, request):
        truth = super().create_incident(request)
        if "slow" in request.affected_road_ids:
            self._slow_blocked = True
        return truth

    def clear_incident(self, incident_id):
        truth = super().clear_incident(incident_id)
        self._slow_blocked = False
        return truth

    def submit_command(self, command):
        ack = super().submit_command(command)
        if ack.status == CommandStatus.ACCEPTED:
            # Mirror LOQ's SCHEDULED -> APPLIED transition
            ack = ack.model_copy(update={"status": CommandStatus.SCHEDULED, "reason": "Scheduled for next step"})
            self._commands[command.command_id] = ack
        return ack

    def step(self):
        cfg = self._require_config()
        if not self._running or self._paused:
            return self.get_snapshot()
        self._sequence += 1
        self._sim_time_s = round(self._sim_time_s + cfg.step_duration_s, 3)

        for cmd_id, cmd in list(self._pending_commands.items()):
            if isinstance(cmd, RerouteVehicleCommand):
                for v in self._vehicles:
                    if v.vehicle_id == cmd.vehicle_id:
                        v.remaining_route = list(cmd.new_route_road_ids)
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cfg.run_id,
                    status=CommandStatus.APPLIED,
                    applied_state={"route": cmd.new_route_road_ids},
                    reason="Applied vehicle reroute",
                    timestamp_s=self._sim_time_s,
                )
            elif isinstance(cmd, SetSignalTimingCommand):
                self._extra_green_s = max(0.0, cmd.green_duration_s - 20.0)
                self._commands[cmd_id] = CommandAcknowledgement(
                    command_id=cmd_id,
                    run_id=cfg.run_id,
                    status=CommandStatus.APPLIED,
                    applied_state={"green_duration_s": cmd.green_duration_s},
                    reason="Applied signal extension",
                    timestamp_s=self._sim_time_s,
                )
            del self._pending_commands[cmd_id]

        # Vehicles actually advance and respond to reroute / signal extension
        for v in self._vehicles:
            v.simulation_time_s = self._sim_time_s
            if v.state == VehicleLifecycleState.ARRIVED:
                continue
            if "bypass" in v.remaining_route and self._sim_time_s >= 4.0:
                v.road_id = "bypass"
                v.lane_id = "bypass-0"
                v.speed_mps = 9.0
                v.remaining_route = ["bypass", "end"]
            if v.road_id == "bypass" and self._sim_time_s >= 7.0:
                v.road_id = "end"
                v.lane_id = "end-0"
                v.remaining_route = ["end"]
                v.state = VehicleLifecycleState.ARRIVED
                self._completed += 1
                if v.vehicle_class == VehicleClass.AMBULANCE:
                    self._completed_emergency += 1
            elif v.road_id == "in" and self._slow_blocked and "bypass" not in v.remaining_route:
                v.speed_mps = 0.0
                v.state = VehicleLifecycleState.WAITING
        return self.get_snapshot()

    def get_snapshot(self):
        cfg = self._require_config()
        slow_queue = 10 if self._slow_blocked else (max(0, 8 - int(self._extra_green_s)) if self._sim_time_s >= 1.0 else 2)
        road_states = []
        for r in cfg.network.roads:
            if r.road_id == "slow":
                road_states.append(RoadState(
                    road_id="slow",
                    queue_length_vehicles=slow_queue,
                    flow_veh_per_h=120.0 if self._slow_blocked else 600.0,
                    occupancy_ratio=0.85 if self._slow_blocked else 0.35,
                    avg_speed_mps=1.0 if self._slow_blocked else 7.5,
                    observable=not self._slow_blocked,
                ))
            else:
                road_states.append(RoadState(
                    road_id=r.road_id,
                    queue_length_vehicles=0,
                    flow_veh_per_h=700.0,
                    occupancy_ratio=0.1,
                    avg_speed_mps=r.speed_limit_mps,
                    observable=True,
                ))
        return TrafficSnapshot(
            run_id=cfg.run_id,
            network_id=cfg.network.network_id,
            sequence=self._sequence,
            simulation_time_s=self._sim_time_s,
            management_mode=self._mode,
            mode_epoch=self._mode_epoch,
            vehicles=list(self._vehicles),
            road_states=road_states,
            junction_states=[
                JunctionState(
                    junction_id="merge",
                    active_phase_id="slow",
                    phase_elapsed_s=5.0,
                    phase_remaining_s=15.0 + self._extra_green_s,
                )
            ],
            signal_states=[SignalState(junction_id="merge", phase_id="slow", state_string="Gr")],
            is_mock=True,
        )


def test_emergency_priority_safety_envelope():
    sim = ResponsiveMockDistrictEngine()
    net = network(8)
    sim.initialize(SimulationConfig(run_id="r1", network=net, initial_mode=ManagementMode.AI_INJECTOR))
    snap = sim.get_snapshot()
    caps = sim.get_capabilities()

    # Non-emergency car must be rejected
    bad_car = EmergencyPriorityCommand(
        command_id="ep1",
        run_id="r1",
        mode_epoch=0,
        issuing_component="coordinator",
        expected_state_sequence=0,
        expires_at_s=30.0,
        authorization_status=AuthorizationStatus.HUMAN_APPROVED,
        vehicle_id="car_1",
        corridor_junction_ids=["merge"],
        target_phase_ids={"merge": "slow"},
    )
    assert "emergency vehicle" in validate_envelope(bad_car, snap, caps, {}).lower()

    # Unapproved ambulance must be rejected
    unapproved = bad_car.model_copy(update={
        "command_id": "ep2",
        "vehicle_id": "amb_1",
        "authorization_status": AuthorizationStatus.AUTONOMOUS_APPROVED,
    })
    assert "human approval" in validate_envelope(unapproved, snap, caps, {}).lower()

    # Human-approved ambulance with valid corridor passes
    approved = unapproved.model_copy(update={"command_id": "ep3", "authorization_status": AuthorizationStatus.HUMAN_APPROVED})
    assert validate_envelope(approved, snap, caps, {}) is None


def test_live_app_creates_app_and_returns_503_when_sumo_missing(monkeypatch):
    monkeypatch.setattr("simulation.engine.sumo_engine.SUMO_EXE", "missing_sumo.exe")
    app = create_live_app()
    with TestClient(app) as client:
        health = client.get("/api/v1/health").json()
        assert health["engine"]["engine_name"] == "eclipse-sumo-traci"
        assert health["engine"]["is_mock"] is False
        resp = client.post("/api/v1/simulation/start")
        assert resp.status_code == 503


def test_oserror_from_engine_maps_to_503_and_health_reports_availability():
    class FailingEngine(MockSimulator):
        def initialize(self, config):
            raise OSError("[WinError 4551] An Application Control policy has blocked this file")

    app = create_app(FailingEngine, ":memory:", lambda: network(8), availability=None, automatic_steps=False)
    with TestClient(app) as client:
        health = client.get("/api/v1/health").json()
        assert health["lane_availability_configured"] is False
        resp = client.post("/api/v1/simulation/start")
        assert resp.status_code == 503
        assert "4551" in resp.json()["detail"]


def test_responsive_8_agent_closed_loop_and_matched_comparison():
    def factory():
        engine = ResponsiveMockDistrictEngine()
        return Runtime(engine, Journal(":memory:"), engine.observed_lanes)

    result = compare(
        factory,
        SimulationConfig(network=network(8), run_id="cmp_v2", step_duration_s=0.5),
        Experiment(
            seeds=[7],
            warmup_steps=2,
            measurement_steps=16,
            incidents=[
                {
                    "at_step": 3,
                    "request": IncidentRequest(
                        incident_type=IncidentType.BREAKDOWN,
                        affected_road_ids=["slow"],
                        severity=IncidentSeverity.HIGH,
                        cause_label="private_test_breakdown",
                    ).model_dump(),
                }
            ],
        ),
    )
    pair = result["pairs"][0]
    assert result["is_mock"] is True
    assert pair["MANUAL"]["completed"] == 0
    assert pair["AI_INJECTOR"]["applied"] >= 1
    assert pair["AI_INJECTOR"]["completed"] >= 1
