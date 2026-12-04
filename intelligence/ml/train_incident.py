"""Train and evaluate ML-assisted incident detection with validation-tuned threshold & event metrics."""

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
    open_flag = df["road_open_flag"].to_numpy(dtype=float)
    spd = np.nan_to_num(df["mean_speed_mps"].to_numpy(dtype=float), nan=15.0)
    occ = np.nan_to_num(df["occupancy_ratio"].to_numpy(dtype=float), nan=0.0)
    is_green = df["signal_is_green"].to_numpy(dtype=float)
    dur = df["time_since_observable_disruption_s"].to_numpy(dtype=float)
    return ((open_flag == 0.0) | ((is_green > 0.5) & (occ >= 0.55) & (spd < 3.0) & (dur >= 4.0))).astype(int)


def _apply_hysteresis(df: pd.DataFrame, raw_pred: np.ndarray, confirm_k: int = 2) -> np.ndarray:
    """Require confirm_k consecutive positive observations per (run_id, road_id) to suppress single-frame noise."""
    out = np.zeros_like(raw_pred)
    work = df[["run_id", "road_id", "simulation_time_s"]].copy()
    work["_idx"] = np.arange(len(df))
    work["_p"] = raw_pred
    for (_, _), grp in work.groupby(["run_id", "road_id"], sort=False):
        grp = grp.sort_values("simulation_time_s")
        streak = 0
        for idx, p in zip(grp["_idx"].to_numpy(), grp["_p"].to_numpy()):
            streak = streak + 1 if p == 1 else 0
            if streak >= confirm_k:
                out[idx] = 1
    return out


def _event_level_metrics(df: pd.DataFrame, y_true: np.ndarray, y_pred: np.ndarray, sim_hours: float) -> dict[str, Any]:
    """Evaluate distinct incident episodes (run_id, road_id) rather than only per-row counts."""
    work = df[["run_id", "road_id", "simulation_time_s"]].copy()
    work["yt"] = y_true
    work["yp"] = y_pred
    true_events = 0
    detected_events = 0
    false_alarm_events = 0
    latencies: list[float] = []

    for (_, _), grp in work.groupby(["run_id", "road_id"], sort=False):
        grp = grp.sort_values("simulation_time_s")
        yt = grp["yt"].to_numpy()
        yp = grp["yp"].to_numpy()
        ts = grp["simulation_time_s"].to_numpy()
        if yt.sum() > 0:
            true_events += 1
            t_onset = ts[np.argmax(yt == 1)]
            if yp[yt == 1].sum() > 0:
                detected_events += 1
                t_det = ts[(yt == 1) & (yp == 1)][0]
                latencies.append(max(0.0, float(t_det - t_onset)))
        elif yp.sum() > 0:
            false_alarm_events += 1

    return {
        "true_incident_events": true_events,
        "detected_incident_events": detected_events,
        "missed_incident_events": true_events - detected_events,
        "event_recall": round(detected_events / max(1, true_events), 4),
        "false_alarm_events_per_sim_hour": round(false_alarm_events / max(1e-3, sim_hours), 2),
        "mean_detection_latency_s": round(float(np.mean(latencies)), 2) if latencies else None,
    }


def train_and_evaluate_incident(
    dataset_path: Path = Path("data/ml/dataset.parquet"),
    manifest_path: Path = Path("data/ml/manifest.json"),
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
) -> dict[str, Any]:
    df = pd.read_parquet(dataset_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    split = split_by_run(df)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    if (artifacts_dir / "registry.json").exists():
        raise FileExistsError("Select a new candidate artifact directory to preserve existing models")
    registry = ModelRegistry(artifacts_dir)

    X_tr = split.train[FEATURE_COLUMNS].to_numpy(dtype=float)
    X_va = split.val[FEATURE_COLUMNS].to_numpy(dtype=float)
    X_te = split.test[FEATURE_COLUMNS].to_numpy(dtype=float)

    y_tr_bin = split.train["incident_label"].isin(["abnormal_slowdown", "road_closure"]).astype(int).to_numpy()
    y_va_bin = split.val["incident_label"].isin(["abnormal_slowdown", "road_closure"]).astype(int).to_numpy()
    y_te_bin = split.test["incident_label"].isin(["abnormal_slowdown", "road_closure"]).astype(int).to_numpy()

    total_test_sim_hours = max(
        1e-3,
        (split.test.groupby("run_id")["simulation_time_s"].max() - split.test.groupby("run_id")["simulation_time_s"].min()).sum() / 3600.0,
    )

    def binary_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
        p, r, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)
        cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
        fp, fn = int(cm[0][1]), int(cm[1][0])
        return {
            "precision": round(float(p), 4),
            "recall": round(float(r), 4),
            "f1": round(float(f1), 4),
            "confusion_matrix": cm,
            "false_alarms_per_sim_hour": round(fp / total_test_sim_hours, 2),
            "missed_disruption_rows": fn,
            "event_metrics": _event_level_metrics(split.test, y_true, y_pred, total_test_sim_hours),
        }

    candidates: dict[str, Any] = {}
    candidates["statistical_baseline"] = binary_metrics(y_te_bin, _statistical_baseline_predict(split.test))

    t0 = time.perf_counter()
    hgbc_bin = HistGradientBoostingClassifier(
        max_iter=220,
        learning_rate=0.05,
        max_depth=6,
        min_samples_leaf=20,
        class_weight="balanced",
        random_state=42,
    )
    hgbc_bin.fit(X_tr, y_tr_bin)
    tr_s = round(time.perf_counter() - t0, 3)

    # Tune probability threshold strictly on validation split (never on test!)
    va_probs = hgbc_bin.predict_proba(X_va)[:, 1]
    best_tau, best_va_f1 = 0.5, -1.0
    for tau in np.linspace(0.35, 0.90, 23):
        va_pred = _apply_hysteresis(split.val, (va_probs >= tau).astype(int), confirm_k=2)
        _, _, f1_v, _ = precision_recall_fscore_support(y_va_bin, va_pred, average="binary", zero_division=0)
        if f1_v > best_va_f1:
            best_va_f1 = float(f1_v)
            best_tau = float(tau)

    te_probs = hgbc_bin.predict_proba(X_te)[:, 1]
    p_hgbc_raw = (te_probs >= best_tau).astype(int)
    p_hgbc_hyst = _apply_hysteresis(split.test, p_hgbc_raw, confirm_k=2)

    candidates["hist_gradient_boosting_raw"] = binary_metrics(y_te_bin, p_hgbc_raw) | {"train_duration_s": tr_s, "threshold": round(best_tau, 3)}
    candidates["hist_gradient_boosting_hysteresis"] = binary_metrics(y_te_bin, p_hgbc_hyst) | {
        "train_duration_s": tr_s,
        "threshold": round(best_tau, 3),
        "val_f1": round(best_va_f1, 4),
    }

    t0 = time.perf_counter()
    iso = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("iso", IsolationForest(n_estimators=120, contamination=0.06, random_state=42, n_jobs=8)),
        ]
    )
    iso.fit(X_tr[y_tr_bin == 0])
    iso_s = round(time.perf_counter() - t0, 3)
    candidates["isolation_forest"] = binary_metrics(y_te_bin, (iso.predict(X_te) == -1).astype(int)) | {"train_duration_s": iso_s}

    raw_val_f1 = precision_recall_fscore_support(
        y_va_bin, (va_probs >= best_tau).astype(int), average="binary", zero_division=0
    )[2]
    baseline_val_f1 = precision_recall_fscore_support(
        y_va_bin, _statistical_baseline_predict(split.val), average="binary", zero_division=0
    )[2]
    best_name = ("hist_gradient_boosting_hysteresis" if best_va_f1 > raw_val_f1
                 else "hist_gradient_boosting_raw")
    promoted = max(best_va_f1, raw_val_f1) > baseline_val_f1
    art_path = artifacts_dir / "incident_classifier.joblib"
    joblib.dump(hgbc_bin, art_path, compress=3)
    if promoted:
        registry.register(
            key="incident_classifier",
            model_id="brain-incident-hgbc",
            model_version="1.1.0",
            task="incident_detection",
            model_type=best_name,
            dataset_id=manifest["dataset_id"],
            artifact_path=art_path,
            horizons_s=[0.0],
            training_seed=42,
            metrics=candidates[best_name],
            preprocessing={"threshold": round(best_tau, 3), "confirm_k": 2 if "hysteresis" in best_name else 1},
        )

    out = {
        "split": split.manifest,
        "test_sim_hours": round(total_test_sim_hours, 3),
        "selected": best_name if promoted else "statistical_baseline",
        "promoted": promoted,
        "selection_validation_f1": float(max(best_va_f1, raw_val_f1)),
        "baseline_validation_f1": float(baseline_val_f1),
        "tuned_threshold": round(best_tau, 3),
        "candidates": candidates,
    }
    (artifacts_dir / "incident_evaluation.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    res = train_and_evaluate_incident()
    print(json.dumps({"selected": res["selected"], "tuned_threshold": res["tuned_threshold"], "f1": res["candidates"][res["selected"]]["f1"], "event_metrics": res["candidates"][res["selected"]]["event_metrics"]}, indent=2))
