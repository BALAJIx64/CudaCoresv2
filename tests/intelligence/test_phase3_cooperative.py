"""Phase 3 functional tests: network matrices, upstream metering, lifecycle, emergency priority, anti-oscillation."""

from __future__ import annotations

from backend.runtime.owner import Runtime
from backend.runtime.replay import Scenario, network
from backend.storage.journal import Journal
from intelligence.forecasting.approach import Approach
from intelligence.optimization.signals import signal_option
from intelligence.world_model.model import RoadReading, WorldModel
from shared.constants import CommandStatus, ManagementMode, VehicleClass, VehicleLifecycleState
from shared.contracts import (
    JunctionState,
    Point3D,
    RoadState,
    SignalState,
    TrafficSnapshot,
    VehicleState,
)
from simulation.interface import SimulationConfig


def _make_snapshot(
    net,
    run_id="r_p3",
    seq=1,
    t=10.0,
    mode=ManagementMode.AI_INJECTOR,
    epoch=1,
    slow_occ=0.85,
    end_occ=0.15,
    slow_queue=10,
    end_queue=0,
    active_phase="slow",
    vehicles=None,
):
    road_states = []
    for r in net.roads:
        if r.road_id == "slow":
            road_states.append(RoadState(
                road_id="slow", queue_length_vehicles=slow_queue, flow_veh_per_h=120.0,
                occupancy_ratio=slow_occ, avg_speed_mps=1.2, observable=True,
            ))
        elif r.road_id == "end":
            road_states.append(RoadState(
                road_id="end", queue_length_vehicles=end_queue, flow_veh_per_h=500.0,
                occupancy_ratio=end_occ, avg_speed_mps=8.0, observable=True,
            ))
        else:
            road_states.append(RoadState(
                road_id=r.road_id, queue_length_vehicles=1, flow_veh_per_h=600.0,
                occupancy_ratio=0.1, avg_speed_mps=9.0, observable=True,
            ))
    return TrafficSnapshot(
        run_id=run_id,
        network_id=net.network_id,
        sequence=seq,
        simulation_time_s=t,
        management_mode=mode,
        mode_epoch=epoch,
        vehicles=vehicles or [],
        road_states=road_states,
        junction_states=[JunctionState(junction_id="merge", active_phase_id=active_phase, phase_elapsed_s=10.0, phase_remaining_s=10.0)],
        signal_states=[SignalState(junction_id="merge", phase_id=active_phase, state_string="Gr")],
        is_mock=True,
    )


def test_world_model_matrices_include_pressure_downstream_risk_and_spillback():
    net = network(8)
    wm = WorldModel(net, "r_wm")
    snap = _make_snapshot(net, run_id="r_wm", slow_occ=0.88, end_occ=0.86, slow_queue=12, end_queue=8)
    access = {lane.lane_id: True for road in net.roads for lane in road.lanes}
    assert wm.ingest(snap, access)

    m = wm.matrices()
    slow_idx = m["road_ids"].index("slow")
    assert m["congestion_pressure"][slow_idx] > 0.5
    assert m["downstream_congestion_risk"][slow_idx] == 0.86
    assert m["predicted_spillback"][slow_idx] is True
    assert m["total_active_vehicles"] == 0
    assert m["network_mean_speed_mps"] is None


def test_downstream_congestion_triggers_bounded_upstream_metering():
    net = network(8)
    wm = WorldModel(net, "r_meter")
    # Downstream 'end' has high occupancy (0.85) -> 'merge' phase 'slow' must meter green down from 20s to 15s
    snap = _make_snapshot(net, run_id="r_meter", slow_occ=0.4, end_occ=0.85, slow_queue=4, end_queue=14)
    access = {lane.lane_id: True for road in net.roads for lane in road.lanes}
    wm.ingest(snap, access)

    choice = signal_option(wm, "merge", peer_load={"end": 0.85})
    assert choice is not None
    assert choice["intent"] == "upstream_metering"
    assert 15.0 <= choice["green_duration_s"] < 20.0


def test_incident_lifecycle_stages_from_normal_to_recovery():
    net = network(8)
    road = next(r for r in net.roads if r.road_id == "slow")
    ap = Approach()
    assert ap.lifecycle_stage == "normal"

    slow_reading = RoadReading(queue=10, flow=100.0, occupancy=0.85, speed=1.0, residual=3, cost=120.0, congestion=0.9)
    ap.observe(2.0, slow_reading, road, discharge_expected=True)
    assert ap.lifecycle_stage == "emerging_abnormality"

    ap.observe(9.0, slow_reading, road, discharge_expected=True, active_intervention=False)
    assert ap.lifecycle_stage == "persistent_disruption"

    ap.observe(12.0, slow_reading, road, discharge_expected=True, active_intervention=True)
    assert ap.lifecycle_stage == "active_intervention"

    clear_reading = RoadReading(queue=1, flow=700.0, occupancy=0.1, speed=9.5, residual=18, cost=12.6, congestion=0.05)
    ap.observe(15.0, clear_reading, road, discharge_expected=True, active_intervention=False)
    assert ap.lifecycle_stage == "recovery"
    assert len(ap.recoveries) == 1


def test_emergency_priority_planning_approval_and_unsupported_engine_outcome():
    class EmergencyScenario(Scenario):
        def get_snapshot(self):
            s = super().get_snapshot()
            amb = VehicleState(
                vehicle_id="amb_99",
                vehicle_class=VehicleClass.AMBULANCE,
                position=Point3D(x_m=150.0, y_m=0.0, z_m=0.0),
                heading_deg=90.0,
                speed_mps=12.0,
                acceleration_mps2=0.0,
                road_id="bypass",
                lane_id="bypass-0",
                destination_road_id="end",
                remaining_route=["bypass", "end"],
                state=VehicleLifecycleState.MOVING,
                simulation_time_s=s.simulation_time_s,
            )
            s.vehicles = [amb]
            return s

    # 1. Engine supports emergency_priority -> proposes & awaits human approval -> applies after authorize(True)
    rt = Runtime(EmergencyScenario(), Journal(":memory:"), lambda s: {l.lane_id: True for r in network(8).roads for l in r.lanes})
    rt.start(SimulationConfig(network=network(8), run_id="em_ok"))
    rt.mode(ManagementMode.AI_INJECTOR)
    pending = [d for d in rt.control.decisions.values() if d.proposal.action_type == "emergency_priority"]
    assert len(pending) == 1
    assert pending[0].record.outcome == "awaiting approval"
    res = rt.authorize(pending[0].record.decision_id, True)
    assert res["acknowledgement"].status == CommandStatus.ACCEPTED
    rt.step()
    assert rt.control.decisions[pending[0].record.decision_id].ack.status == CommandStatus.APPLIED
    rt.lifecycle("stop")
    rt.journal.close()

    # 2. Engine does NOT support emergency_priority -> explicit unsupported rejection, never fabricated
    class NoEmergencyScenario(EmergencyScenario):
        def get_capabilities(self):
            return super().get_capabilities().model_copy(update={"supports_emergency_priority": False})

    rt2 = Runtime(NoEmergencyScenario(), Journal(":memory:"), lambda s: {l.lane_id: True for r in network(8).roads for l in r.lanes})
    rt2.start(SimulationConfig(network=network(8), run_id="em_unsup"))
    rt2.mode(ManagementMode.AI_INJECTOR)
    rejected = [d for d in rt2.control.decisions.values() if d.proposal.action_type == "emergency_priority"]
    assert len(rejected) == 1
    assert rejected[0].record.outcome == "rejected"
    assert "Unsupported capability" in rejected[0].record.rejection_reasons["emergency_priority"]
    rt2.lifecycle("stop")
    rt2.journal.close()
