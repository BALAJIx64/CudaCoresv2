"""Phase 9 reproducible 5-seed matched SUMO scientific benchmark & statistical analysis."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from backend.runtime.owner import Runtime
from backend.storage.journal import Journal
from intelligence.ml.inference import SafeMLForecaster, SafeMLIncidentClassifier
from shared.constants import IncidentSeverity, IncidentType, ManagementMode
from shared.contracts import IncidentRequest, NetworkDefinition
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig


DEFAULT_NET_PATH = Path("data/networks/urban_district_v2.network.json")
DEFAULT_OUT_PATH = Path("data/results/phase9_benchmark.json")


def _run_arm(net: NetworkDefinition, scenario: str, seed: int, arm: str, target_road: str) -> dict[str, Any]:
    eng = SumoSimulatorEngine(target_active_vehicles=150)
    rt = Runtime(eng, Journal(":memory:"), eng.observed_lanes)
    rt.start(SimulationConfig(network=net, run_id=f"sci_{scenario}_{arm}_{seed}", seed=seed, step_duration_s=0.2))
    if arm == "ai_statistical":
        rt.control.prediction_agent.ml_forecaster = SafeMLForecaster(artifacts_dir=Path("nonexistent_dir"))
        rt.control.incident_agent.ml_classifier = SafeMLIncidentClassifier(artifacts_dir=Path("nonexistent_dir"))
    try:
        for _ in range(40):
            rt.step()
        if arm != "manual":
            rt.mode(ManagementMode.AI_INJECTOR)
        if scenario == "demand_surge":
            rt.incident(IncidentRequest(incident_type=IncidentType.DEMAND_SURGE, affected_road_ids=[net.entry_gateways[0]], severity=IncidentSeverity.MEDIUM, duration_s=30.0, cause_label="sci_surge"))
        elif scenario == "lane_obstruction":
            rt.incident(IncidentRequest(incident_type=IncidentType.LANE_OBSTRUCTION, affected_road_ids=[target_road], severity=IncidentSeverity.HIGH, duration_s=30.0, cause_label="sci_obs"))
        elif scenario == "multi_disruption":
            rt.incident(IncidentRequest(incident_type=IncidentType.LANE_OBSTRUCTION, affected_road_ids=[target_road], severity=IncidentSeverity.HIGH, duration_s=30.0, cause_label="sci_multi_1"))
            rt.incident(IncidentRequest(incident_type=IncidentType.DEMAND_SURGE, affected_road_ids=[net.entry_gateways[0]], severity=IncidentSeverity.MEDIUM, duration_s=30.0, cause_label="sci_multi_2"))

        for _ in range(250):
            rt.step()
        rep = rt.measure.report
        return {
            "seed": seed,
            "arm": arm,
            "scenario": scenario,
            "avg_speed_mps": round(float(rep["avg_speed_mps"]), 3) if rep["avg_speed_mps"] is not None else None,
            "avg_waiting_time_s": round(float(rep["avg_waiting_time_s"]), 3) if rep["avg_waiting_time_s"] is not None else None,
            "max_queue": int(rep["max_queue_length_vehicles"] or 0),
            "completed_trips": int(rep["completed_trips"] or 0),
            "unfinished": int(rep["unfinished_or_unconfirmed"] or 0),
            "applied": int(rep["applied_interventions"] or 0),
            "rejected": int(rep["rejected_interventions"] or 0),
            "safety_violations": int(rep["safety_violations"] or 0),
        }
    finally:
        rt.lifecycle("stop")
        rt.journal.close()


def _summarize(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"mean": None, "median": None, "std": None, "ci95_half": None}
    arr = np.array(values, dtype=float)
    std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
    ci = 1.96 * std / math.sqrt(len(arr)) if len(arr) > 1 else 0.0
    return {
        "mean": round(float(np.mean(arr)), 4),
        "median": round(float(np.median(arr)), 4),
        "std": round(std, 4),
        "ci95_half": round(ci, 4),
    }


def _paired_speed_differences(rows: list[dict[str, Any]], seeds: tuple[int, ...]) -> list[float]:
    speeds = {(r["seed"], r["arm"]): r["avg_speed_mps"] for r in rows}
    return [
        speeds[(seed, "ai_collaborative_ml")] - speeds[(seed, "manual")]
        for seed in seeds
        if speeds.get((seed, "ai_collaborative_ml")) is not None
        and speeds.get((seed, "manual")) is not None
    ]


def run_benchmark(
    seeds: tuple[int, ...] = (11, 29, 47, 73, 101),
    scenarios: tuple[str, ...] = ("normal", "demand_surge", "lane_obstruction", "multi_disruption"),
    out_path: Path = DEFAULT_OUT_PATH,
) -> dict[str, Any]:
    net = NetworkDefinition.model_validate(json.loads(DEFAULT_NET_PATH.read_text(encoding="utf-8")))
    gateways = set(net.entry_gateways) | set(net.exit_gateways)
    interior = sorted(r.road_id for r in net.roads if r.road_id not in gateways)
    target_road = interior[0]

    arms = ("manual", "ai_statistical", "ai_collaborative_ml")
    raw_rows: list[dict[str, Any]] = []
    summary: dict[str, Any] = {}

    for sc in scenarios:
        sc_rows: list[dict[str, Any]] = []
        for seed in seeds:
            for arm in arms:
                row = _run_arm(net, sc, seed, arm, target_road)
                sc_rows.append(row)
                raw_rows.append(row)

        arm_stats: dict[str, Any] = {}
        for arm in arms:
            sub = [r for r in sc_rows if r["arm"] == arm]
            arm_stats[arm] = {
                "avg_speed_mps": _summarize([r["avg_speed_mps"] for r in sub if r["avg_speed_mps"] is not None]),
                "avg_waiting_time_s": _summarize([r["avg_waiting_time_s"] for r in sub if r["avg_waiting_time_s"] is not None]),
                "max_queue": _summarize([float(r["max_queue"]) for r in sub]),
                "applied": _summarize([float(r["applied"]) for r in sub]),
                "safety_violations_total": sum(r["safety_violations"] for r in sub),
            }
        # Paired differences: ai_collaborative_ml vs manual
        paired_speed_diff = _paired_speed_differences(sc_rows, seeds)
        summary[sc] = {
            "arms": arm_stats,
            "paired_ml_vs_manual_speed_mps": _summarize(paired_speed_diff),
        }

    out = {
        "benchmark_id": "phase9_scientific_5seed",
        "is_synthetic_simulation": True,
        "seeds": list(seeds),
        "scenarios": list(scenarios),
        "summary": summary,
        "raw_rows": raw_rows,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    res = run_benchmark()
    print(json.dumps({sc: {a: v["avg_speed_mps"]["mean"] for a, v in d["arms"].items()} for sc, d in res["summary"].items()}, indent=2))
