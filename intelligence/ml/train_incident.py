"""Train and evaluate ML-assisted incident detection models on held-out SUMO runs."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.metrics import classification_report, confusion_matrix, precision_recall_fscore_support
from sklearn.pipeline import Pipeline

from intelligence.ml.features import FEATURE_COLUMNS
from intelligence.ml.registry import DEFAULT_ARTIFACTS_DIR, ModelRegistry
from intelligence.ml.splits import split_by_run


def _statistical_baseline_predict(df: pd.DataFrame) -> np.ndarray:
    """Deterministic observable disruption detector baseline."""
    open_flag = df["road_open_flag"].to_numpy(dtype=float)
    spd = np.nan_to_num(df["mean_speed_mps"].to_numpy(dtype=float), nan=15.0)
    occ = np.nan_to_num(df["occupancy_ratio"].to_numpy(dtype=float), nan=0.0)
    is_green = df["signal_is_green"].to_numpy(dtype=float)
    dur = df["time_since_observable_disruption_s"].to_numpy(dtype=float)
    is_disrupted = (open_flag == 0.0) | ((is_green > 0.5) & (occ >= 0.55) & (spd < 3.0) & (dur >= 4.0))
    return is_disrupted.astype(int)


def train_and_evaluate_incident(
    dataset_path: Path = Path("data/ml/dataset.parquet"),
    manifest_path: Path = Path("data/ml/manifest.json"),
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
) -> dict[str, Any]:
    df = pd.read_parquet(dataset_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    split = split_by_run(df)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    registry = ModelRegistry(artifacts_dir)

    X_tr = split.train[FEATURE_COLUMNS].to_numpy(dtype=float)
    X_te = split.test[FEATURE_COLUMNS].to_numpy(dtype=float)

    # Binary disruption target: 1 = abnormal_slowdown or road_closure; 0 = normal or ordinary_congestion
    y_tr_bin = split.train["incident_label"].isin(["abnormal_slowdown", "road_closure"]).astype(int).to_numpy()
    y_te_bin = split.test["incident_label"].isin(["abnormal_slowdown", "road_closure"]).astype(int).to_numpy()

    # Multiclass target
    y_tr_mc = split.train["incident_label"].to_numpy()
    y_te_mc = split.test["incident_label"].to_numpy()

    total_test_sim_hours = max(1e-3, (split.test.groupby("run_id")["simulation_time_s"].max() - split.test.groupby("run_id")["simulation_time_s"].min()).sum() / 3600.0)

    def binary_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
        p, r, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)
        cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
        fp = int(cm[0][1])
        fn = int(cm[1][0])
        return {
            "precision": round(float(p), 4),
            "recall": round(float(r), 4),
            "f1": round(float(f1), 4),
            "confusion_matrix": cm,
            "false_alarms_per_sim_hour": round(fp / total_test_sim_hours, 2),
            "missed_disruption_rows": fn,
        }

    candidates: dict[str, Any] = {}

    # 1. Statistical baseline
    stat_pred = _statistical_baseline_predict(split.test)
    candidates["statistical_baseline"] = binary_metrics(y_te_bin, stat_pred)

    # 2. HistGradientBoostingClassifier (balanced binary + multiclass)
    t0 = time.perf_counter()
    hgbc_bin = HistGradientBoostingClassifier(
        max_iter=160,
        learning_rate=0.06,
        max_depth=6,
        class_weight="balanced",
        random_state=42,
    )
    hgbc_bin.fit(X_tr, y_tr_bin)
    tr_s = round(time.perf_counter() - t0, 3)
    p_hgbc_bin = hgbc_bin.predict(X_te)
    candidates["hist_gradient_boosting_binary"] = binary_metrics(y_te_bin, p_hgbc_bin) | {"train_duration_s": tr_s}

    hgbc_mc = HistGradientBoostingClassifier(
        max_iter=160,
        learning_rate=0.06,
        max_depth=6,
        class_weight="balanced",
        random_state=42,
    )
    hgbc_mc.fit(X_tr, y_tr_mc)
    p_hgbc_mc = hgbc_mc.predict(X_te)
    mc_rep = classification_report(y_te_mc, p_hgbc_mc, output_dict=True, zero_division=0)
    candidates["hist_gradient_boosting_multiclass"] = {
        "macro_f1": round(float(mc_rep["macro avg"]["f1-score"]), 4),
        "weighted_f1": round(float(mc_rep["weighted avg"]["f1-score"]), 4),
        "per_class": {
            k: {m: round(float(v), 4) for m, v in vals.items() if m in ("precision", "recall", "f1-score", "support")}
            for k, vals in mc_rep.items()
            if k not in ("accuracy", "macro avg", "weighted avg")
        },
    }

    # 3. IsolationForest (fit on normal train rows only)
    t0 = time.perf_counter()
    normal_tr = X_tr[y_tr_bin == 0]
    iso = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("iso", IsolationForest(n_estimators=120, contamination=0.06, random_state=42, n_jobs=8)),
        ]
    )
    iso.fit(normal_tr)
    tr_s = round(time.perf_counter() - t0, 3)
    p_iso = (iso.predict(X_te) == -1).astype(int)
    candidates["isolation_forest"] = binary_metrics(y_te_bin, p_iso) | {"train_duration_s": tr_s}

    promoted = candidates["hist_gradient_boosting_binary"]["f1"] > candidates["statistical_baseline"]["f1"]
    art_path = artifacts_dir / "incident_classifier.joblib"
    joblib.dump(hgbc_bin, art_path, compress=3)
    if promoted:
        registry.register(
            key="incident_classifier",
            model_id="brain-incident-hgbc",
            model_version="1.0.0",
            task="incident_detection",
            model_type="hist_gradient_boosting_binary",
            dataset_id=manifest["dataset_id"],
            artifact_path=art_path,
            horizons_s=[0.0],
            training_seed=42,
            metrics=candidates["hist_gradient_boosting_binary"],
        )

    out = {
        "split": split.manifest,
        "test_sim_hours": round(total_test_sim_hours, 3),
        "selected": "hist_gradient_boosting_binary" if promoted else "statistical_baseline",
        "promoted": promoted,
        "candidates": candidates,
    }
    (artifacts_dir / "incident_evaluation.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    res = train_and_evaluate_incident()
    print(json.dumps({k: res[k] for k in ("selected", "promoted", "test_sim_hours")}, indent=2))

