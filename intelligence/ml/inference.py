"""Safe, bounded live ML inference with automatic statistical fallback."""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

import numpy as np

from intelligence.ml.features import FEATURE_COLUMNS, RollingFeatureExtractor
from intelligence.ml.registry import DEFAULT_ARTIFACTS_DIR, ModelRegistry


class SafeMLForecaster:
    """Loads verified 10s/30s/60s queue regressors and falls back cleanly on any failure."""

    def __init__(self, artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR, timeout_ms: float = 120.0) -> None:
        self.registry = ModelRegistry(artifacts_dir)
        self.timeout_ms = timeout_ms
        self.models: dict[float, Any] = {}
        self.metadata: dict[float, dict[str, Any]] = {}
        self.fallback_reasons: dict[float, str] = {}
        self.last_inference_ms: float | None = None
        self.reload()

    def reload(self) -> None:
        self.models.clear()
        self.metadata.clear()
        self.fallback_reasons.clear()
        for h in (10.0, 30.0, 60.0):
            key = f"forecast_queue_{int(h)}s"
            model, meta, err = self.registry.load_verified_joblib(key)
            if err or model is None:
                self.fallback_reasons[h] = err or "Unavailable"
            else:
                self.models[h] = model
                if meta:
                    self.metadata[h] = meta

    def predict_batch(self, road_ids: list[str], features_by_road: dict[str, dict[str, float]]) -> dict[float, dict[str, float]]:
        """Predict queue lengths for all roads per loaded horizon; returns empty dict for any failed horizon."""
        if not self.models or not road_ids:
            return {}
        X = np.array(
            [[features_by_road[rid].get(col, np.nan) for col in FEATURE_COLUMNS] for rid in road_ids],
            dtype=float,
        )
        out: dict[float, dict[str, float]] = {}
        t0 = time.perf_counter()
        for h, model in list(self.models.items()):
            t_h = time.perf_counter()
            try:
                preds = model.predict(X)
                elapsed_ms = (time.perf_counter() - t_h) * 1000.0
                if elapsed_ms > self.timeout_ms:
                    self.fallback_reasons[h] = f"Inference exceeded {self.timeout_ms} ms ({elapsed_ms:.2f} ms)"
                    continue
                if len(preds) != len(road_ids) or not np.all(np.isfinite(preds)):
                    self.fallback_reasons[h] = "Non-finite ML prediction"
                    continue
                self.fallback_reasons.pop(h, None)
                out[h] = {rid: max(0.0, float(p)) for rid, p in zip(road_ids, preds) if features_by_road[rid].get("observation_valid", 0.0) > 0.5}
            except Exception as exc:
                self.fallback_reasons[h] = f"Inference error: {exc}"
        self.last_inference_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return out

    def status_summary(self) -> dict[str, Any]:
        active = bool(self.models)
        first_meta = next(iter(self.metadata.values()), None)
        return {
            "mode": "ml_active" if active else "statistical_fallback",
            "model_id": first_meta["model_id"] if first_meta else None,
            "model_version": first_meta["model_version"] if first_meta else None,
            "model_type": first_meta["model_type"] if first_meta else None,
            "dataset_id": first_meta["dataset_id"] if first_meta else None,
            "loaded_horizons_s": sorted(self.models.keys()),
            "fallback_reasons": {f"{int(h)}s": r for h, r in self.fallback_reasons.items()},
            "last_inference_ms": self.last_inference_ms,
        }


class SafeMLIncidentClassifier:
    """Loads verified incident classifier and provides disruption probability/score per road."""

    def __init__(self, artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR, timeout_ms: float = 20.0) -> None:
        self.registry = ModelRegistry(artifacts_dir)
        self.timeout_ms = timeout_ms
        self.model: Any = None
        self.metadata: dict[str, Any] | None = None
        self.fallback_reason: str | None = None
        self.last_inference_ms: float | None = None
        self.reload()

    def reload(self) -> None:
        model, meta, err = self.registry.load_verified_joblib("incident_classifier")
        self.model = model if not err else None
        self.metadata = meta
        self.fallback_reason = err

    def score_batch(self, road_ids: list[str], features_by_road: dict[str, dict[str, float]]) -> dict[str, float]:
        if self.model is None or not road_ids:
            return {}
        X = np.array(
            [[features_by_road[rid].get(col, np.nan) for col in FEATURE_COLUMNS] for rid in road_ids],
            dtype=float,
        )
        t0 = time.perf_counter()
        try:
            probs = self.model.predict_proba(X)[:, 1]
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.last_inference_ms = round(elapsed_ms, 3)
            if elapsed_ms > self.timeout_ms or len(probs) != len(road_ids) or not np.all(np.isfinite(probs)):
                self.fallback_reason = "Timeout or non-finite incident score"
                return {}
            self.fallback_reason = None
            return {
                rid: round(float(p), 4)
                for rid, p in zip(road_ids, probs)
                if features_by_road[rid].get("observation_valid", 0.0) > 0.5
            }
        except Exception as exc:
            self.fallback_reason = f"Incident inference error: {exc}"
            return {}

    def status_summary(self) -> dict[str, Any]:
        return {
            "mode": "ml_active" if self.model is not None else "statistical_fallback",
            "model_id": self.metadata["model_id"] if self.metadata else None,
            "model_version": self.metadata["model_version"] if self.metadata else None,
            "model_type": self.metadata["model_type"] if self.metadata else None,
            "dataset_id": self.metadata["dataset_id"] if self.metadata else None,
            "fallback_reason": self.fallback_reason,
            "last_inference_ms": self.last_inference_ms,
        }

