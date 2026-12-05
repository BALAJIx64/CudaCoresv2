"""Tests for offline ML dataset integrity, registry safety, fallback handling, and live ML integration."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from backend.runtime.owner import Runtime
from backend.runtime.replay import network
from backend.storage.journal import Journal
from intelligence.ml.features import FEATURE_COLUMNS, TARGET_COLUMNS
from intelligence.ml.inference import SafeMLForecaster, SafeMLIncidentClassifier
from intelligence.ml.registry import DEFAULT_ARTIFACTS_DIR, ModelRegistry
from intelligence.ml.splits import split_by_run
from shared.constants import ManagementMode
from shared.contracts import NetworkDefinition
from simulation.adapters.mock_simulator import MockSimulator
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig


def test_feature_schema_excludes_targets_and_ground_truth() -> None:
    assert not (set(FEATURE_COLUMNS) & set(TARGET_COLUMNS))
    assert "cause_label" not in FEATURE_COLUMNS
    assert "incident_label" not in FEATURE_COLUMNS


def test_run_level_split_prevents_run_and_window_leakage() -> None:
    rows = []
    for i in range(6):
        for t in (10.0, 12.0, 14.0):
            rows.append({"run_id": f"r{i}", "scenario_type": "normal", "seed": 100 + i, "simulation_time_s": t})
    df = pd.DataFrame(rows)
    sp = split_by_run(df)
    tr_ids = set(sp.train["run_id"])
    va_ids = set(sp.val["run_id"])
    te_ids = set(sp.test["run_id"])
    assert tr_ids and va_ids and te_ids
    assert not (tr_ids & va_ids) and not (tr_ids & te_ids) and not (va_ids & te_ids)


def test_missing_corrupted_and_nonfinite_ml_fallback(tmp_path: Path) -> None:
    # 1. Missing registry -> statistical fallback
    empty_reg = tmp_path / "empty_arts"
    fc_missing = SafeMLForecaster(artifacts_dir=empty_reg)
    inc_missing = SafeMLIncidentClassifier(artifacts_dir=empty_reg)
    assert fc_missing.status_summary()["mode"] == "statistical_fallback"
    assert inc_missing.status_summary()["mode"] == "statistical_fallback"
    assert fc_missing.predict_batch(["r1"], {"r1": {c: 0.0 for c in FEATURE_COLUMNS}}) == {}
    assert inc_missing.score_batch(["r1"], {"r1": {c: 0.0 for c in FEATURE_COLUMNS}}) == {}

    # 2. Tampered checksum -> fail closed
    art = tmp_path / "bad.joblib"
    art.write_bytes(b"corrupted")
    reg = ModelRegistry(tmp_path)
    reg.register(
        key="forecast_queue_10s",
        model_id="test",
        model_version="1.0.0",
        task="queue_forecast",
        model_type="rf",
        dataset_id="ds",
        artifact_path=art,
        horizons_s=[10.0],
        training_seed=1,
        metrics={},
    )
    art.write_bytes(b"tampered")
    model, _, err = reg.load_verified_joblib("forecast_queue_10s")
    assert model is None and "checksum" in (err or "").lower()

    # 3. Non-finite output -> rejected safely
    class NanModel:
        def predict(self, X):
            return np.full(len(X), np.nan)

    fc_nan = SafeMLForecaster(artifacts_dir=empty_reg)
    fc_nan.models[10.0] = NanModel()
    feats = {"r1": {c: 0.0 for c in FEATURE_COLUMNS} | {"observation_valid": 1.0}}
    assert fc_nan.predict_batch(["r1"], feats) == {}
    assert "Non-finite" in fc_nan.fallback_reasons[10.0]

    # 4. Timeout -> rejected safely
    fc_to = SafeMLForecaster(artifacts_dir=empty_reg, timeout_ms=0.0)
    class ZeroModel:
        def predict(self, X):
            return np.zeros(len(X))
    fc_to.models[10.0] = ZeroModel()
    assert fc_to.predict_batch(["r1"], feats) == {}


def test_live_sumo_runs_with_promoted_ml_models_and_manual_guard() -> None:
    if not (DEFAULT_ARTIFACTS_DIR / "registry.json").is_file():
        return
    net = NetworkDefinition.model_validate(json.loads(Path("data/networks/urban_district_v2.network.json").read_text(encoding="utf-8")))
    eng = SumoSimulatorEngine(target_active_vehicles=90)
    rt = Runtime(eng, Journal(":memory:"), eng.observed_lanes)
    rt.start(SimulationConfig(network=net, run_id="ml_live_smoke", seed=77, step_duration_s=0.2))
    try:
        for _ in range(30):
            rt.step()
        assert rt.control.applied == 0  # MANUAL mode must never actuate AI commands
        assert rt.control.prediction_agent.ml_forecaster.status_summary()["mode"] == "ml_active"
        assert rt.control.incident_agent.ml_classifier.status_summary()["mode"] == "ml_active"
        rt.mode(ManagementMode.AI_INJECTOR)
        for _ in range(25):
            rt.step()
        assert rt.control.prediction_agent.ml_forecaster.last_inference_ms is not None
    finally:
        rt.lifecycle("stop")
        rt.journal.close()

