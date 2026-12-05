"""Lightweight local ML model registry with SHA-256 checksum & schema verification."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from intelligence.ml.features import FEATURE_COLUMNS, FEATURE_SCHEMA_VERSION

DEFAULT_ARTIFACTS_DIR = Path("intelligence/ml/artifacts")
REGISTRY_FILENAME = "registry.json"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class ModelRegistry:
    """Manages versioned, checksum-verified ML model metadata and safe loading."""

    def __init__(self, artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR) -> None:
        self.artifacts_dir = artifacts_dir
        self.registry_path = artifacts_dir / REGISTRY_FILENAME

    def load_index(self) -> dict[str, Any]:
        if not self.registry_path.is_file():
            return {"schema_version": FEATURE_SCHEMA_VERSION, "models": {}}
        try:
            return json.loads(self.registry_path.read_text(encoding="utf-8"))
        except Exception:
            return {"schema_version": FEATURE_SCHEMA_VERSION, "models": {}}

    def register(
        self,
        key: str,
        model_id: str,
        model_version: str,
        task: str,
        model_type: str,
        dataset_id: str,
        artifact_path: Path,
        horizons_s: list[float],
        training_seed: int,
        metrics: dict[str, Any],
        preprocessing: dict[str, Any] | None = None,
        inference_requirements: list[str] | None = None,
    ) -> dict[str, Any]:
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        idx = self.load_index()
        entry = {
            "model_id": model_id,
            "model_version": model_version,
            "task": task,
            "model_type": model_type,
            "dataset_id": dataset_id,
            "feature_schema_version": FEATURE_SCHEMA_VERSION,
            "feature_columns": FEATURE_COLUMNS,
            "horizons_s": horizons_s,
            "training_seed": training_seed,
            "metrics": metrics,
            "preprocessing": preprocessing or {},
            "artifact_path": artifact_path.as_posix(),
            "artifact_sha256": file_sha256(artifact_path),
            "artifact_size_bytes": artifact_path.stat().st_size,
            "inference_requirements": inference_requirements or ["scikit-learn", "numpy"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        idx.setdefault("models", {})[key] = entry
        self.registry_path.write_text(json.dumps(idx, indent=2), encoding="utf-8")
        return entry

    def load_verified_joblib(self, key: str) -> tuple[Any | None, dict[str, Any] | None, str | None]:
        """Load a joblib artifact only after verifying schema version and SHA-256 integrity."""
        idx = self.load_index()
        entry = idx.get("models", {}).get(key)
        if not entry:
            return None, None, f"Model '{key}' not found in registry"
        if entry.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
            return None, entry, "Feature schema version mismatch"
        if entry.get("feature_columns") != FEATURE_COLUMNS:
            return None, entry, "Feature columns mismatch"

        art_path = Path(entry["artifact_path"])
        if not art_path.is_file():
            return None, entry, f"Artifact file missing: {art_path}"
        if file_sha256(art_path) != entry.get("artifact_sha256"):
            return None, entry, "Artifact SHA-256 checksum verification failed"

        try:
            import joblib

            model = joblib.load(art_path)
            return model, entry, None
        except Exception as exc:
            return None, entry, f"Artifact load error: {exc}"

