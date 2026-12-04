"""Phase 9 validation tests: multi-horizon ML loading, bounded queues, and reliability."""

from __future__ import annotations

import json
from pathlib import Path

from backend.runtime.owner import Runtime
from backend.runtime.replay import network
from backend.storage.journal import Journal
from intelligence.ml.features import RollingFeatureExtractor
from intelligence.ml.inference import SafeMLForecaster
from intelligence.ml.registry import DEFAULT_ARTIFACTS_DIR
from shared.constants import ManagementMode
from shared.contracts import NetworkDefinition
from simulation.adapters.mock_simulator import MockSimulator
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig


def test_all_three_forecast_horizons_load_without_timeout() -> None:
    if not (DEFAULT_ARTIFACTS_DIR / "registry.json").is_file():
        return
    fc = SafeMLForecaster()
    assert sorted(fc.models.keys()) == [10.0, 30.0, 60.0]
    net = NetworkDefinition.model_validate(json.loads(Path("data/networks/urban_district_v2.network.json").read_text(encoding="utf-8")))
    eng = SumoSimulatorEngine(target_active_vehicles=80)
    rt = Runtime(eng, Journal(":memory:"), eng.observed_lanes)
    rt.start(SimulationConfig(network=net, run_id="p9_3h", seed=17, step_duration_s=0.2))
    try:
        for _ in range(15):
            rt.step()
        feats = RollingFeatureExtractor().extract(rt.world)
        preds = fc.predict_batch(rt.world.road_ids, feats)
        assert sorted(preds.keys()) == [10.0, 30.0, 60.0]
    finally:
        rt.lifecycle("stop")
        rt.journal.close()


def test_extended_reliability_bounded_queues_and_mode_restoration() -> None:
    eng = MockSimulator()
    rt = Runtime(eng, Journal(":memory:"))
    rt.start(SimulationConfig(network=network(4), run_id="p9_rel", step_duration_s=1.0))
    try:
        for cycle in range(3):
            rt.mode(ManagementMode.AI_INJECTOR)
            for _ in range(25):
                rt.step()
            rt.mode(ManagementMode.MANUAL)
            for _ in range(10):
                rt.step()
        assert len(rt.control.messages) <= 512
        assert len(rt.world.history) <= 180
        assert rt.world.snapshot.management_mode == ManagementMode.MANUAL
    finally:
        rt.lifecycle("stop")
        rt.journal.close()
