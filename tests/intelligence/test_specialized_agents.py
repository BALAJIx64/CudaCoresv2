"""Targeted tests for the eight specialized network-wide agents and live SUMO closed loop."""

from __future__ import annotations

import json
from pathlib import Path

from backend.runtime.owner import Runtime
from backend.runtime.replay import network
from backend.storage.journal import Journal
from shared.constants import (
    CommandStatus,
    IncidentSeverity,
    IncidentType,
    ManagementMode,
    VehicleClass,
    VehicleLifecycleState,
)
from shared.contracts import IncidentRequest, NetworkDefinition, Point3D, VehicleState
from simulation.adapters.mock_simulator import MockSimulator
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig


EXPECTED_ROLES = {
    "perception_agent",
    "incident_agent",
    "prediction_agent",
    "signal_agent",
    "routing_agent",
    "emergency_agent",
    "safety_agent",
    "coordinator_agent",
}


def test_exactly_eight_specialized_agents_independent_of_junction_count() -> None:
    for junction_count in (2, 4, 6, 8):
        eng = MockSimulator()
        rt = Runtime(eng, Journal(":memory:"))
        rt.start(SimulationConfig(network=network(junction_count), run_id=f"net_{junction_count}", step_duration_s=1.0))
        assert len(rt.control.agents) == 8
        assert set(rt.control.agents.keys()) == EXPECTED_ROLES
        assert len(rt.world.junction_observations) == len(rt.world.junction_ids)
        rt.lifecycle("stop")
        rt.journal.close()


def test_temporal_counting_duplicate_missing_and_stationary_vehicles() -> None:
    eng = MockSimulator()
    net = network(4)
    rt = Runtime(eng, Journal(":memory:"))
    rt.start(SimulationConfig(network=net, run_id="temporal_test", step_duration_s=1.0))

    # Step 1: initial vehicle stays stationary on same road -> should NOT be recounted as new arrival
    snap1 = eng.get_snapshot()
    v0 = snap1.vehicles[0]
    road0 = v0.road_id
    first_arrivals = rt.world.temporal[road0].interval_arrivals
    assert first_arrivals == 1

    # Duplicate snapshot is ignored cleanly
    assert rt.world.ingest(snap1) is False

    # Advance with missing sequence gap (sequence skips +2) and stationary vehicle on road0
    snap_gap = snap1.model_copy(
        update={
            "sequence": snap1.sequence + 3,
            "simulation_time_s": snap1.simulation_time_s + 2.0,
            "vehicles": [
                v0.model_copy(update={"speed_mps": 0.0, "simulation_time_s": snap1.simulation_time_s + 2.0})
            ],
        }
    )
    assert rt.world.ingest(snap_gap) is True
    assert rt.world.missing_sequences == 2
    assert rt.world.temporal[road0].interval_arrivals == 0
    assert rt.world.temporal[road0].avg_waiting_time_s >= 0.0

    # Continuity across MANUAL -> AI_INJECTOR -> MANUAL without resetting history
    rt2 = Runtime(MockSimulator(), Journal(":memory:"))
    rt2.start(SimulationConfig(network=net, run_id="mode_hist", step_duration_s=1.0))
    rt2.step()
    hist_len = len(rt2.world.history)
    rt2.mode(ManagementMode.AI_INJECTOR)
    rt2.step()
    assert len(rt2.world.history) > hist_len
    hist_ai = len(rt2.world.history)
    rt2.mode(ManagementMode.MANUAL)
    rt2.step()
    assert len(rt2.world.history) > hist_ai
    rt2.lifecycle("stop")
    rt2.journal.close()
    rt.lifecycle("stop")
    rt.journal.close()


def test_multi_horizon_prediction_accuracy_and_ml_export() -> None:
    eng = MockSimulator()
    rt = Runtime(eng, Journal(":memory:"))
    rt.start(SimulationConfig(network=network(4), run_id="pred_ml", step_duration_s=1.0))
    for _ in range(25):
        rt.step()

    summary = rt.control.prediction_agent.accuracy_summary()
    assert set(summary.keys()) == {"10s", "30s", "60s"}
    assert summary["10s"]["samples"] > 0
    assert summary["10s"]["mae_vehicles"] is not None
    assert summary["10s"]["rmse_vehicles"] is not None

    ml_records = rt.world.export_ml_records(horizons=(10.0, 30.0, 60.0))
    assert len(ml_records) > 0
    sample = ml_records[0]
    assert "features" in sample and "targets" in sample
    assert "cause_label" not in sample["features"]
    assert sample["targets"]["10s"] is not None
    rt.lifecycle("stop")
    rt.journal.close()


def test_live_sumo_specialized_agents_end_to_end() -> None:
    net_path = Path("data/networks/urban_district_v2.network.json")
    net = NetworkDefinition.model_validate(json.loads(net_path.read_text(encoding="utf-8")))
    eng = SumoSimulatorEngine(target_active_vehicles=120)
    rt = Runtime(eng, Journal(":memory:"), eng.observed_lanes)

    rt.start(SimulationConfig(network=net, run_id="sumo_phase6_e2e", seed=42, step_duration_s=0.2))
    try:
        assert len(rt.control.agents) == 8
        assert len(rt.world.junction_observations) == len(net.junctions)
        managed_count = sum(1 for j in rt.world.junction_observations.values() if j["is_managed"])
        passive_count = sum(1 for j in rt.world.junction_observations.values() if not j["is_managed"])
        assert managed_count == 8 and passive_count == len(net.junctions) - 8

        # 1. Normal traffic in MANUAL mode
        for _ in range(40):
            rt.step()
        assert rt.world.snapshot.is_mock is False
        assert len(rt.world.snapshot.vehicles) > 20
        assert rt.control.applied == 0  # MANUAL must never actuate AI commands

        # 2. Switch to AI_INJECTOR without reset and induce road blockage + demand surge
        t_before = rt.world.snapshot.simulation_time_s
        rt.mode(ManagementMode.AI_INJECTOR)
        assert rt.world.snapshot.simulation_time_s >= t_before

        interior = [r for r in rt.world.road_ids if r not in set(net.entry_gateways) and r not in set(net.exit_gateways)]
        busy_road = max(
            interior,
            key=lambda r: (rt.world.readings[r].queue or 0) if r in rt.world.readings else -1,
        )
        inc = rt.incident(
            IncidentRequest(
                incident_type=IncidentType.ROAD_BLOCKAGE,
                affected_road_ids=[busy_road],
                severity=IncidentSeverity.HIGH,
                cause_label="phase6_test_blockage",
            )
        )
        rt.incident(
            IncidentRequest(
                incident_type=IncidentType.DEMAND_SURGE,
                affected_road_ids=[net.entry_gateways[0]],
                severity=IncidentSeverity.MEDIUM,
                cause_label="phase6_test_surge",
            )
        )
        for _ in range(45):
            rt.step()

        # Verify IncidentAgent detected disruption purely from observable telemetry
        assert rt.control.incident_agent.trackers[busy_road].hypothesis is not None
        assert len(rt.control.messages) > 0

        # 3. Clear blockage & verify MANUAL restoration without reset
        rt.incident(incident_id=inc["incident_id"])
        for _ in range(15):
            rt.step()
        t_ai = rt.world.snapshot.simulation_time_s
        rt.mode(ManagementMode.MANUAL)
        rt.step()
        assert rt.world.snapshot.simulation_time_s > t_ai
        assert rt.world.snapshot.management_mode == ManagementMode.MANUAL
    finally:
        rt.lifecycle("stop")
        rt.journal.close()
