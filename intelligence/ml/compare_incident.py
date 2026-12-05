"""Evaluate incident candidates on independent runs without replacing production artifacts."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.pipeline import make_pipeline

from intelligence.ml.features import FEATURE_COLUMNS
from intelligence.ml.incident_events import evaluate_identified_events
from intelligence.ml.registry import ModelRegistry
from intelligence.ml.splits import split_by_run
from intelligence.ml.train_incident import _apply_hysteresis, _statistical_baseline_predict


def evaluate(directory: Path):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["failures"]:
        raise ValueError("Dataset contains failed runs")
    frame = pd.concat([pd.read_parquet(directory / "runs" / (item["run_id"] + ".parquet"))
                       for item in manifest["runs"]], ignore_index=True)
    split = split_by_run(frame)
    if split.val.empty or split.test.empty:
        raise ValueError("Separate validation and test runs are required")
    def data(part):
        return part[FEATURE_COLUMNS].to_numpy(dtype=float), part.incident_label.isin(
            ["road_closure", "abnormal_slowdown"]).astype(int).to_numpy()
    train_x, train_y = data(split.train)
    val_x, val_y = data(split.val)
    test_x, test_y = data(split.test)
    model, meta, error = ModelRegistry().load_verified_joblib("incident_classifier")
    if error:
        raise RuntimeError(error)
    models = {
        "production_v1_1": model,
        "balanced_forest": make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
            RandomForestClassifier(n_estimators=100, min_samples_leaf=5, class_weight="balanced",
                                   n_jobs=2, random_state=42)),
        "balanced_gradient": HistGradientBoostingClassifier(max_iter=160, max_depth=6,
            min_samples_leaf=20, class_weight="balanced", random_state=42),
    }
    hours = (split.test.groupby("run_id").simulation_time_s.agg(lambda v: v.max()-v.min()).sum()/3600)
    def event_metrics(pred):
        rows = split.test[["run_id", "road_id", "simulation_time_s", "event_ids"]].copy()
        rows["alert"] = pred.astype(bool)
        result = evaluate_identified_events(rows.to_dict("records"))
        result["false_alert_episodes_per_sim_hour"] = result["false_alert_episodes"]/hours if hours else None
        return result
    reports = {}
    for name, candidate in models.items():
        if name != "production_v1_1":
            candidate.fit(train_x, train_y)
            probabilities = candidate.predict_proba(val_x)[:, 1]
            trials = [(precision_recall_fscore_support(val_y,
                       _apply_hysteresis(split.val, (probabilities >= threshold).astype(int), confirm),
                       average="binary", zero_division=0)[2], threshold, confirm)
                      for threshold in (0.3, 0.5, 0.7, 0.85) for confirm in (1, 2)]
            _, threshold, confirm = max(trials)
        else:
            threshold = meta.get("preprocessing", {}).get("threshold", .85)
            confirm = meta.get("preprocessing", {}).get("confirm_k", 1)
        pred = _apply_hysteresis(split.test, (candidate.predict_proba(test_x)[:, 1] >= threshold).astype(int), confirm)
        if name == "production_v1_1":
            pred = pred * (split.test.observation_valid.to_numpy() > .5)
        precision, recall, f1, _ = precision_recall_fscore_support(test_y, pred, average="binary", zero_division=0)
        reports[name] = dict(threshold=threshold, confirm=confirm, precision=precision, recall=recall,
                             f1=f1, confusion_matrix=confusion_matrix(test_y,pred,labels=[0,1]).tolist(),
                             events=event_metrics(pred))
        reports[name]["scenarios"] = {}
        for scenario in sorted(split.test.scenario_type.unique()):
            mask = (split.test.scenario_type == scenario).to_numpy()
            p, r, f, _ = precision_recall_fscore_support(test_y[mask], pred[mask], average="binary", zero_division=0)
            reports[name]["scenarios"][scenario] = dict(precision=p, recall=r, f1=f, rows=int(mask.sum()))
    pred = _statistical_baseline_predict(split.test)
    p,r,f,_ = precision_recall_fscore_support(test_y,pred,average="binary",zero_division=0)
    reports["deterministic"] = dict(precision=p,recall=r,f1=f,
                                     confusion_matrix=confusion_matrix(test_y,pred,labels=[0,1]).tolist(),
                                     events=event_metrics(pred))
    result = dict(dataset=manifest["dataset_id"],split=split.manifest,test_hours=hours,
                  event_method="one-to-one offline incident IDs and alert episodes; sampled onset and recovery",
                  interpretation="Production scores are advisory; this threshold simulation does not reproduce IncidentAgent lifecycle.",
                  candidates=reports, promotion="none")
    (directory / "comparison.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.directory),indent=2))
