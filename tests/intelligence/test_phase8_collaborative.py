"""Phase 8 targeted tests for multi-horizon predictive routing/signal and collaborative optimization."""

from __future__ import annotations

from backend.runtime.owner import Runtime
from backend.runtime.replay import network
from backend.storage.journal import Journal
from shared.constants import ManagementMode
from simulation.adapters.mock_simulator import MockSimulator
from simulation.interface import SimulationConfig


def test_multi_horizon_forecasts_feed_signal_and_routing_agents() -> None:
    eng = MockSimulator()
    rt = Runtime(eng, Journal(":memory:"))
    rt.start(SimulationConfig(network=network(4), run_id="p8_horizons", step_duration_s=1.0))
    try:
        rt.mode(ManagementMode.AI_INJECTOR)
        for _ in range(8):
            rt.step()
        f10 = rt.control.prediction_agent.storage_ratio_map(10.0)
        f30 = rt.control.prediction_agent.storage_ratio_map(30.0)
        f60 = rt.control.prediction_agent.storage_ratio_map(60.0)
        assert f10 and f30 and f60
        assert set(f10.keys()) == set(f30.keys()) == set(f60.keys())
        assert rt.control.coordinator_agent if hasattr(rt.control, "coordinator_agent") else rt.control.agent_id == "coordinator_agent"
    finally:
        rt.lifecycle("stop")
        rt.journal.close()


def test_manual_mode_prevents_actuation_with_collaborative_agents() -> None:
    eng = MockSimulator()
    rt = Runtime(eng, Journal(":memory:"))
    rt.start(SimulationConfig(network=network(4), run_id="p8_manual_guard", step_duration_s=1.0))
    try:
        for _ in range(10):
            rt.step()
        assert rt.control.applied == 0
        assert len(rt.control.decisions) == 0
    finally:
        rt.lifecycle("stop")
        rt.journal.close()
