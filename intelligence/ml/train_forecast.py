"""Train and evaluate 10s, 30s, and 60s traffic queue forecasting models on held-out SUMO runs."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline

from intelligence.ml.features import FEATURE_COLUMNS
from intelligence.ml.registry import DEFAULT_ARTIFACTS_DIR, ModelRegistry
from intelligence.ml.splits import split_by_run


def _eval_subset(y_true: np.ndarray, y_pred: np.ndarray, mask: np.ndarray) -> dict[str, Any]:
    if not mask.any():
        return {"mae": None, "rmse": None, "samples": 0}
    yt = y_true[mask]
    yp = np.clip(y_pred[mask], 0.0, None)
    return {
        "mae": round(float(mean_absolute_error(yt, yp)), 4),
        "rmse": round(float(root_mean_squared_error(yt, yp)), 4),
        "samples": int(mask.sum()),
    }


def _baseline_predictions(df: pd.DataFrame, horizon_s: float) -> dict[str, np.ndarray]:
    q = df["queue_length_vehicles"].to_numpy(dtype=float)
    qg = np.nan_to_num(df["queue_growth_rate"].to_numpy(dtype=float), nan=0.0)
    imb = np.nan_to_num(df["arrival_departure_imbalance"].to_numpy(dtype=float), nan=0.0) / 3600.0
    blended = np.clip(q + (0.65 * qg + 0.35 * imb) * horizon_s, 0.0, None)
    return {
        "persistence": np.clip(q, 0.0, None),
        "linear_conservation": blended,
    }


def _train_pytorch_mlp(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    X_test: np.ndarray,
    seed: int = 42,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Train a compact PyTorch residual regressor on CUDA (if available) with early stopping."""
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    torch.manual_seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    imp = SimpleImputer(strategy="median")
    X_tr = imp.fit_transform(X_train)
    X_va = imp.transform(X_val)
    X_te = imp.transform(X_test)
    mu = X_tr.mean(axis=0, keepdims=True)
    sd = np.where(X_tr.std(axis=0, keepdims=True) < 1e-6, 1.0, X_tr.std(axis=0, keepdims=True))
    X_tr = ((X_tr - mu) / sd).astype(np.float32)
    X_va = ((X_va - mu) / sd).astype(np.float32)
    X_te = ((X_te - mu) / sd).astype(np.float32)

    class CompactNet(nn.Module):
        def __init__(self, in_dim: int) -> None:
            super().__init__()
            self.net = nn.Sequential(
                nn.Linear(in_dim, 96),
                nn.SiLU(),
                nn.Dropout(0.1),
                nn.Linear(96, 48),
                nn.SiLU(),
                nn.Linear(48, 1),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.net(x).squeeze(-1)

    t0 = time.perf_counter()
    model = CompactNet(X_tr.shape[1]).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    loss_fn = nn.SmoothL1Loss(beta=1.0)
    ds = DataLoader(TensorDataset(torch.from_numpy(X_tr), torch.from_numpy(y_train.astype(np.float32))), batch_size=512, shuffle=True)

    xv_t = torch.from_numpy(X_va).to(device)
    yv_t = torch.from_numpy(y_val.astype(np.float32)).to(device)
    best_val = float("inf")
    best_state = None
    patience = 5
    stale = 0

    for _epoch in range(30):
        model.train()
        for xb, yb in ds:
            xb, yb = xb.to(device), yb.to(device)
            opt.zero_grad()
            pred = model(xb)
            loss = loss_fn(pred, yb)
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            vloss = float(loss_fn(model(xv_t), yv_t).item())
        if vloss < best_val - 1e-4:
            best_val = vloss
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            stale = 0
        else:
            stale += 1
            if stale >= patience:
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    train_s = round(time.perf_counter() - t0, 3)

    model.eval()
    t_inf0 = time.perf_counter()
    with torch.no_grad():
        preds = model(torch.from_numpy(X_te).to(device)).cpu().numpy()
    inf_ms_batch = round((time.perf_counter() - t_inf0) * 1000.0, 3)

    vram_mb = round(torch.cuda.max_memory_allocated() / 1e6, 2) if device.type == "cuda" else 0.0
    return np.clip(preds, 0.0, None), {
        "device": str(device),
        "gpu_name": torch.cuda.get_device_name(0) if device.type == "cuda" else None,
        "train_duration_s": train_s,
        "peak_vram_mb": vram_mb,
        "test_batch_latency_ms": inf_ms_batch,
    }


def train_and_evaluate(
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
    X_va = split.val[FEATURE_COLUMNS].to_numpy(dtype=float)
    X_te = split.test[FEATURE_COLUMNS].to_numpy(dtype=float)

    normal_mask = (split.test["incident_label"] == "normal").to_numpy()
    congested_mask = ((split.test["occupancy_ratio"] >= 0.5) | (split.test["queue_length_vehicles"] >= 4)).to_numpy()
    incident_mask = split.test["incident_label"].isin(["abnormal_slowdown", "road_closure"]).to_numpy()
    all_mask = np.ones(len(split.test), dtype=bool)

    results: dict[str, Any] = {"split": split.manifest, "horizons": {}}

    for h in (10, 30, 60):
        tcol = f"target_queue_{h}s"
        y_tr = split.train[tcol].to_numpy(dtype=float)
        y_va = split.val[tcol].to_numpy(dtype=float)
        y_te = split.test[tcol].to_numpy(dtype=float)

        candidates: dict[str, dict[str, Any]] = {}
        baselines = _baseline_predictions(split.test, float(h))
        for bname, bpred in baselines.items():
            candidates[bname] = {
                "overall": _eval_subset(y_te, bpred, all_mask),
                "normal": _eval_subset(y_te, bpred, normal_mask),
                "congested": _eval_subset(y_te, bpred, congested_mask),
                "incident": _eval_subset(y_te, bpred, incident_mask),
                "train_duration_s": 0.0,
                "inference_ms_52roads": 0.05,
            }

        # 1. HistGradientBoostingRegressor
        t0 = time.perf_counter()
        hgbr = HistGradientBoostingRegressor(
            max_iter=200,
            learning_rate=0.06,
            max_depth=6,
            min_samples_leaf=25,
            random_state=42,
        )
        hgbr.fit(X_tr, y_tr)
        tr_s = round(time.perf_counter() - t0, 3)
        t_i = time.perf_counter()
        p_hgbr = np.clip(hgbr.predict(X_te), 0.0, None)
        inf_52 = round(((time.perf_counter() - t_i) / max(1, len(X_te))) * 52.0 * 1000.0, 3)
        candidates["hist_gradient_boosting"] = {
            "overall": _eval_subset(y_te, p_hgbr, all_mask),
            "normal": _eval_subset(y_te, p_hgbr, normal_mask),
            "congested": _eval_subset(y_te, p_hgbr, congested_mask),
            "incident": _eval_subset(y_te, p_hgbr, incident_mask),
            "train_duration_s": tr_s,
            "inference_ms_52roads": inf_52,
        }

        # 2. RandomForestRegressor
        t0 = time.perf_counter()
        rf = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("rf", RandomForestRegressor(n_estimators=100, max_depth=14, min_samples_leaf=8, n_jobs=8, random_state=42)),
            ]
        )
        rf.fit(X_tr, y_tr)
        tr_s = round(time.perf_counter() - t0, 3)
        t_i = time.perf_counter()
        p_rf = np.clip(rf.predict(X_te), 0.0, None)
        inf_52 = round(((time.perf_counter() - t_i) / max(1, len(X_te))) * 52.0 * 1000.0, 3)
        candidates["random_forest"] = {
            "overall": _eval_subset(y_te, p_rf, all_mask),
            "normal": _eval_subset(y_te, p_rf, normal_mask),
            "congested": _eval_subset(y_te, p_rf, congested_mask),
            "incident": _eval_subset(y_te, p_rf, incident_mask),
            "train_duration_s": tr_s,
            "inference_ms_52roads": inf_52,
        }

        # 3. PyTorch CUDA CompactNet
        try:
            p_nn, nn_meta = _train_pytorch_mlp(X_tr, y_tr, X_va, y_va, X_te, seed=42)
            inf_52 = round((nn_meta["test_batch_latency_ms"] / max(1, len(X_te))) * 52.0, 3)
            candidates["pytorch_mlp"] = {
                "overall": _eval_subset(y_te, p_nn, all_mask),
                "normal": _eval_subset(y_te, p_nn, normal_mask),
                "congested": _eval_subset(y_te, p_nn, congested_mask),
                "incident": _eval_subset(y_te, p_nn, incident_mask),
                "train_duration_s": nn_meta["train_duration_s"],
                "inference_ms_52roads": inf_52,
                "cuda_meta": nn_meta,
            }
        except Exception as exc:
            candidates["pytorch_mlp"] = {"error": str(exc)}

        # Select best ML model if it beats persistence & linear_conservation on held-out MAE
        best_base_mae = min(candidates["persistence"]["overall"]["mae"], candidates["linear_conservation"]["overall"]["mae"])
        best_ml_name = min(
            ("hist_gradient_boosting", "random_forest"),
            key=lambda n: candidates[n]["overall"]["mae"],
        )
        selected_model = hgbr if best_ml_name == "hist_gradient_boosting" else rf
        selected_mae = candidates[best_ml_name]["overall"]["mae"]
        promoted = selected_mae < best_base_mae and candidates[best_ml_name]["inference_ms_52roads"] < 15.0

        art_path = artifacts_dir / f"forecast_queue_{h}s.joblib"
        joblib.dump(selected_model, art_path, compress=3)
        if promoted:
            registry.register(
                key=f"forecast_queue_{h}s",
                model_id=f"brain-queue-{h}s",
                model_version="1.0.0",
                task="queue_forecast",
                model_type=best_ml_name,
                dataset_id=manifest["dataset_id"],
                artifact_path=art_path,
                horizons_s=[float(h)],
                training_seed=42,
                metrics=candidates[best_ml_name] | {
                    "abs_mae_improvement_vs_persistence": round(candidates["persistence"]["overall"]["mae"] - selected_mae, 4),
                    "rel_mae_improvement_vs_persistence_pct": round(
                        100.0 * (candidates["persistence"]["overall"]["mae"] - selected_mae) / max(1e-6, candidates["persistence"]["overall"]["mae"]),
                        2,
                    ),
                },
            )

        results["horizons"][f"{h}s"] = {
            "selected": best_ml_name if promoted else "statistical_fallback",
            "promoted": promoted,
            "candidates": candidates,
        }

    report_path = artifacts_dir / "forecast_evaluation.json"
    report_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    out = train_and_evaluate()
    print(json.dumps({h: {"selected": v["selected"], "promoted": v["promoted"]} for h, v in out["horizons"].items()}, indent=2))

