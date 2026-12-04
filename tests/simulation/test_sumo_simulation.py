"""Automated tests for Brain V2 urban district network, SUMO engine, signals, incidents, and commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from shared.constants import (
    AuthorizationStatus,
    CommandStatus,
    IncidentSeverity,
    IncidentStatus,
    IncidentType,
    ManagementMode,
    VehicleClass,
    VehicleLifecycleState,
)
from shared.contracts import (
    EmergencyPriorityCommand,
    IncidentRequest,
    NetworkDefinition,
    RerouteVehicleCommand,
    SetSignalTimingCommand,
    SignalPlan,
    SignalPlanEntry,
)
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig, SimulatorEngine
from simulation.traffic.demand_generator import DemandGenerator
from simulation.world.district_builder import build_district_artifacts

DISTRICT_JSON = Path("data/networks/urban_district_v2.network.json")


@pytest.fixture(scope="module")
def district_bundle(tmp_path_factory: pytest.TempPathFactory) -> tuple[NetworkDefinition, SignalPlan]:
    if DISTRICT_JSON.exists():
        net = NetworkDefinition.model_validate_json(DISTRICT_JSON.read_text(encoding="utf-8"))
        entries = [
            SignalPlanEntry(
                junction_id=sg.junction_id,
                phase_id=sg.phases[0].phase_id,
                green_duration_s=sg.phases[0].default_green_s,
            )
            for sg in sg_list(net)
        ]
        return net, SignalPlan(plan_id="manual-test-plan", network_id=net.network_id, entries=entries)
    out = tmp_path_factory.mktemp("net")
    _, net, plan = build_district_artifacts(out)
    return net, plan


def sg_list(net: NetworkDefinition):
    return net.signal_groups


def test_network_topology_and_reachability(district_bundle: tuple[NetworkDefinition, SignalPlan]) -> None:
    net, _ = district_bundle
    managed = [j for j in net.junctions if j.is_managed]
    assert len(managed) == 8
    passive = [j for j in net.junctions if not j.is_managed and j.junction_type.value != "gateway"]
    assert len(passive) == 6
    assert 35 <= len(net.roads) <= 60
    assert len(net.entry_gateways) == 8
    assert len(net.exit_gateways) == 8

    # Verify lorry restriction on narrow residential 1-way street
    ok_car, _ = net.validate_route(["R_P5_M8_1W", "R_M8_M7"], VehicleClass.CAR)
    ok_lorry, _ = net.validate_route(["R_P5_M8_1W", "R_M8_M7"], VehicleClass.LORRY)
    assert ok_car is True
    assert ok_lorry is False

    # Verify prohibited disconnected turn
    ok_bad, _ = net.validate_route(["R_G1_IN", "R_G6_OUT"], VehicleClass.CAR)
    assert ok_bad is False

    # Verify OD demand pools exist for all 5 vehicle classes
    demand = DemandGenerator(net, seed=123, target_active_vehicles=100)
    for vc in VehicleClass:
        assert len(demand._od_pools[vc]) > 0


def test_sumo_engine_spawning_movement_and_determinism(district_bundle: tuple[NetworkDefinition, SignalPlan]) -> None:
    net, plan = district_bundle
    assert isinstance(SumoSimulatorEngine(), SimulatorEngine)

    def run_seeded(seed: int) -> tuple[int, list[tuple[str, float, float]]]:
        eng = SumoSimulatorEngine(target_active_vehicles=60)
        eng.initialize(SimulationConfig(run_id=f"det_{seed}", network=net, seed=seed, initial_signal_plan=plan))
        eng.start()
        try:
            snap = None
            for _ in range(35):
                snap = eng.step()
            assert snap is not None
            assert snap.is_mock is False
            assert len(snap.vehicles) > 10
            coords = [(v.vehicle_id, v.position.x_m, v.position.y_m) for v in snap.vehicles[:5]]
            return len(snap.vehicles), coords
        finally:
            eng.stop()

    c1, p1 = run_seeded(77)
    c2, p2 = run_seeded(77)
    assert c1 == c2
    assert p1 == p2


def test_modes_commands_signal_transitions_and_incidents(district_bundle: tuple[NetworkDefinition, SignalPlan]) -> None:
    net, plan = district_bundle
    eng = SumoSimulatorEngine(target_active_vehicles=50)
    eng.initialize(SimulationConfig(run_id="sim_test_1", network=net, seed=99, initial_signal_plan=plan))
    eng.start()
    try:
        for _ in range(25):
            snap = eng.step()

        assert snap.management_mode == ManagementMode.MANUAL
        assert snap.mode_epoch == 0

        # 1. Command rejected in MANUAL mode
        cmd_manual = SetSignalTimingCommand(
            command_id="cmd_man_1",
            run_id="sim_test_1",
            mode_epoch=0,
            issuing_component="test",
            expected_state_sequence=snap.sequence,
            expires_at_s=snap.simulation_time_s + 20.0,
            authorization_status=AuthorizationStatus.AUTONOMOUS_APPROVED,
            junction_id="J_M1",
            phase_id=net.signal_groups[0].phases[0].phase_id,
            green_duration_s=25.0,
        )
        ack = eng.submit_command(cmd_manual)
        assert ack.status == CommandStatus.REJECTED

        # 2. Switch to AI_INJECTOR -> epoch becomes 1
        epoch = eng.set_management_mode(ManagementMode.AI_INJECTOR)
        assert epoch == 1

        # Duplicate command_id rejected
        ack_dup = eng.submit_command(cmd_manual)
        assert ack_dup.status == CommandStatus.REJECTED

        # Stale sequence rejected
        cmd_stale = cmd_manual.model_copy(
            update={"command_id": "cmd_stale_1", "mode_epoch": 1, "expected_state_sequence": 0}
        )
        assert eng.submit_command(cmd_stale).status == CommandStatus.REJECTED

        # Expired command rejected
        cmd_exp = cmd_manual.model_copy(
            update={"command_id": "cmd_exp_1", "mode_epoch": 1, "expires_at_s": 0.1}
        )
        assert eng.submit_command(cmd_exp).status == CommandStatus.EXPIRED

        # Valid SetSignalTimingCommand stays SCHEDULED until signal controller activates target phase
        target_sg = net.signal_groups[0]
        target_phase = target_sg.phases[-1].phase_id
        cmd_sig = SetSignalTimingCommand(
            command_id="cmd_sig_ok",
            run_id="sim_test_1",
            mode_epoch=1,
            issuing_component="test",
            expected_state_sequence=snap.sequence,
            expires_at_s=snap.simulation_time_s + 30.0,
            authorization_status=AuthorizationStatus.AUTONOMOUS_APPROVED,
            junction_id=target_sg.junction_id,
            phase_id=target_phase,
            green_duration_s=20.0,
        )
        assert eng.submit_command(cmd_sig).status == CommandStatus.SCHEDULED
        snap = eng.step()
        # Must NOT report APPLIED prematurely before yellow/all_red transition completes
        assert eng.get_command_status("cmd_sig_ok").status == CommandStatus.SCHEDULED

        # Safe transition check: never instantaneous conflicting green; APPLIED only once active
        seen_stages = set()
        applied_at_active = False
        for _ in range(60):
            snap = eng.step()
            j1 = next(j for j in snap.junction_states if j.junction_id == target_sg.junction_id)
            if ":" in (j1.active_phase_id or ""):
                seen_stages.add(j1.active_phase_id.split(":")[1])
            if eng.get_command_status("cmd_sig_ok").status == CommandStatus.APPLIED:
                assert j1.active_phase_id == target_phase
                applied_at_active = True
                break
        assert "yellow" in seen_stages or "all_red" in seen_stages
        assert applied_at_active is True

        # Invalid signal timing command rejected immediately
        cmd_sig_bad = cmd_sig.model_copy(
            update={
                "command_id": "cmd_sig_bad_phase",
                "expected_state_sequence": snap.sequence,
                "expires_at_s": snap.simulation_time_s + 20.0,
                "phase_id": "NON_EXISTENT_PHASE",
            }
        )
        assert eng.submit_command(cmd_sig_bad).status == CommandStatus.REJECTED

        # 3. Vehicle reroute command & invalid route rejection
        if snap.vehicles:
            v = snap.vehicles[0]
            cmd_bad_rt = RerouteVehicleCommand(
                command_id="cmd_bad_rt",
                run_id="sim_test_1",
                mode_epoch=1,
                issuing_component="test",
                expected_state_sequence=snap.sequence,
                expires_at_s=snap.simulation_time_s + 30.0,
                authorization_status=AuthorizationStatus.AUTONOMOUS_APPROVED,
                vehicle_id=v.vehicle_id,
                new_route_road_ids=["R_G1_IN", "R_G6_OUT"],
            )
            assert eng.submit_command(cmd_bad_rt).status == CommandStatus.REJECTED

        # 4. Pending approval command cancelled when switching back to MANUAL
        cmd_pend = cmd_sig.model_copy(
            update={
                "command_id": "cmd_pend_1",
                "expected_state_sequence": snap.sequence,
                "expires_at_s": snap.simulation_time_s + 30.0,
                "authorization_status": AuthorizationStatus.PENDING_APPROVAL,
            }
        )
        assert eng.submit_command(cmd_pend).status == CommandStatus.ACCEPTED
        epoch2 = eng.set_management_mode(ManagementMode.MANUAL)
        assert epoch2 == 2
        assert eng.get_command_status("cmd_pend_1").status == CommandStatus.CANCELLED

        # 5. Multiple simultaneous incidents: Accident + Road Blockage + Signal Failure
        target_veh = snap.vehicles[0]
        inc_acc = eng.create_incident(
            IncidentRequest(
                incident_type=IncidentType.ACCIDENT,
                affected_road_ids=[target_veh.road_id],
                affected_lane_ids=[target_veh.lane_id],
                severity=IncidentSeverity.HIGH,
                duration_s=6.0,
                cause_label=f"vehicle_accident:{target_veh.vehicle_id}",
            )
        )
        assert inc_acc.status == IncidentStatus.ACTIVE

        inc_blk = eng.create_incident(
            IncidentRequest(
                incident_type=IncidentType.ROAD_BLOCKAGE,
                affected_road_ids=["R_M1_M5"],
                severity=IncidentSeverity.CRITICAL,
                cause_label="manual_full_closure",
            )
        )
        inc_sig = eng.create_incident(
            IncidentRequest(
                incident_type=IncidentType.SIGNAL_FAILURE,
                affected_junction_ids=["J_M2"],
                severity=IncidentSeverity.HIGH,
                cause_label="controller_power_loss",
            )
        )

        for _ in range(20):
            snap = eng.step()

        # Verify blocked road is unobservable, observed_lanes reflects closure, and accident vehicle is stopped
        r_m1_m5 = next(r for r in snap.road_states if r.road_id == "R_M1_M5")
        assert r_m1_m5.observable is False
        obs = eng.observed_lanes(snap)
        m1_m5_lanes = [l.lane_id for l in next(r for r in net.roads if r.road_id == "R_M1_M5").lanes]
        assert all(obs.get(lid) is False for lid in m1_m5_lanes)
        assert eng.observed_lanes(snap.model_copy(update={"sequence": snap.sequence + 999})) == {}
        acc_v = next((v for v in snap.vehicles if v.vehicle_id == target_veh.vehicle_id), None)
        if acc_v is not None:
            assert acc_v.state == VehicleLifecycleState.STOPPED_INCIDENT
            assert acc_v.speed_mps == 0.0

        # Verify counters expose measured safety_violations & completed_emergency_trips
        counters = eng.get_counters()
        assert "completed_emergency_trips" in counters and counters["completed_emergency_trips"] >= 0
        assert "safety_violations" in counters and counters["safety_violations"] >= 0

        # Clear blockage and signal failure manually
        cleared_blk = eng.clear_incident(inc_blk.incident_id)
        assert cleared_blk.status == IncidentStatus.RESOLVED
        cleared_sig = eng.clear_incident(inc_sig.incident_id)
        assert cleared_sig.status == IncidentStatus.RESOLVED
        snap = eng.step()
        r_m1_m5_after = next(r for r in snap.road_states if r.road_id == "R_M1_M5")
        assert r_m1_m5_after.observable is True
        obs_after = eng.observed_lanes(snap)
        assert all(obs_after.get(lid) is True for lid in m1_m5_lanes)
    finally:
        eng.stop()
