"""Phase 4 operational correctness, /api/v1/console topology, and demo scenario tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.runtime.replay import Scenario, network
from intelligence.optimization.signals import signal_option
from intelligence.world_model.model import WorldModel
from scripts.run_demo_scenarios import run_all_scenarios
from shared.constants import ManagementMode, VehicleClass, VehicleLifecycleState
from shared.contracts import JunctionState, Point3D, RoadState, SignalState, TrafficSnapshot, VehicleState


def _snap(net, slow_occ=0.4, end_occ=0.85, remaining=10.0, elapsed=10.0, vehicles=None):
    road_states = []
    for r in net.roads:
        if r.road_id == "slow":
            road_states.append(RoadState(
                road_id="slow", queue_length_vehicles=4, flow_veh_per_h=300.0,
                occupancy_ratio=slow_occ, avg_speed_mps=5.0, observable=True,
            ))
        elif r.road_id == "end":
            road_states.append(RoadState(
                road_id="end", queue_length_vehicles=10, flow_veh_per_h=150.0,
                occupancy_ratio=end_occ, avg_speed_mps=2.0, observable=True,
            ))
        else:
            road_states.append(RoadState(
                road_id=r.road_id, queue_length_vehicles=0, flow_veh_per_h=700.0,
                occupancy_ratio=0.1, avg_speed_mps=9.0, observable=True,
            ))
    return TrafficSnapshot(
        run_id="r_p4",
        network_id=net.network_id,
        sequence=1,
        simulation_time_s=10.0,
        management_mode=ManagementMode.AI_INJECTOR,
        mode_epoch=1,
        vehicles=vehicles or [],
        road_states=road_states,
        junction_states=[JunctionState(junction_id="merge", active_phase_id="slow", phase_elapsed_s=elapsed, phase_remaining_s=remaining)],
        signal_states=[SignalState(junction_id="merge", phase_id="slow", state_string="Gr")],
        is_mock=True,
    )


def test_upstream_metering_blocked_when_upstream_near_spillback():
    net = network(8)
    wm = WorldModel(net, "r_p4")
    access = {lane.lane_id: True for road in net.roads for lane in road.lanes}
    # Upstream 'slow' occupancy is 0.88 (>= 0.85) -> metering must NOT worsen upstream spillback
    wm.ingest(_snap(net, slow_occ=0.88, end_occ=0.85), access)
    choice = signal_option(wm, "merge", peer_load={"end": 0.85})
    assert choice is None or choice["intent"] != "upstream_metering"


def test_upstream_metering_blocked_when_emergency_vehicle_on_approach():
    net = network(8)
    wm = WorldModel(net, "r_p4")
    access = {lane.lane_id: True for road in net.roads for lane in road.lanes}
    amb = VehicleState(
        vehicle_id="amb_1",
        vehicle_class=VehicleClass.AMBULANCE,
        position=Point3D(x_m=120.0, y_m=0.0, z_m=0.0),
        heading_deg=90.0,
        speed_mps=8.0,
        acceleration_mps2=0.0,
        road_id="slow",
        lane_id="slow-0",
        destination_road_id="end",
        remaining_route=["slow", "end"],
        state=VehicleLifecycleState.MOVING,
        simulation_time_s=10.0,
    )
    wm.ingest(_snap(net, slow_occ=0.4, end_occ=0.85, vehicles=[amb]), access)
    choice = signal_option(wm, "merge", peer_load={"end": 0.85})
    assert choice is None or choice["intent"] != "upstream_metering"


def test_signal_restoration_when_downstream_clears():
    net = network(8)
    wm = WorldModel(net, "r_p4")
    access = {lane.lane_id: True for road in net.roads for lane in road.lanes}
    # Metered duration was 15s (elapsed 10 + remaining 5 = 15 < default 20), downstream 'end' is now clear (0.10)
    wm.ingest(_snap(net, slow_occ=0.3, end_occ=0.10, elapsed=10.0, remaining=5.0), access)
    choice = signal_option(wm, "merge", peer_load={"end": 0.10})
    assert choice is not None
    assert choice["intent"] == "signal_restoration"
    assert choice["green_duration_s"] == 20.0


def test_console_exposes_topology_and_matrices():
    app = create_app(Scenario, ":memory:", lambda: network(8), lambda e: e.observed_lanes, automatic_steps=False)
    with TestClient(app) as client:
        idle = client.get("/api/v1/console").json()
        assert idle["network"] is None
        assert idle["matrices"] is None

        client.post("/api/v1/simulation/start").raise_for_status()
        running = client.get("/api/v1/console").json()
        assert len(running["network"]["junctions"]) == 10
        assert sum(1 for j in running["network"]["junctions"] if j["is_managed"]) == 8
        assert "congestion_pressure" in running["matrices"]
        assert "predicted_spillback" in running["matrices"]
        client.post("/api/v1/simulation/stop").raise_for_status()


def test_all_three_hackathon_demo_scenarios_execute():
    res = run_all_scenarios()
    assert res["scenario_a_congestion"]["is_mock"] is True
    assert res["scenario_a_congestion"]["agents"] == 8
    assert res["scenario_b_breakdown"]["incident_cleared"] == "resolved"
    assert res["scenario_c_emergency"]["awaiting_approval_count"] == 1
    assert res["scenario_c_emergency"]["final_ack_status"] == "applied"
