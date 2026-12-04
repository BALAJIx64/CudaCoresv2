"""Reproducible offline SUMO dataset generation using isolated SumoSimulatorEngine instances."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.runtime.owner import Runtime
from backend.storage.journal import Journal
from intelligence.ml.features import FEATURE_COLUMNS, FEATURE_SCHEMA_VERSION, TARGET_COLUMNS, RollingFeatureExtractor
from shared.constants import IncidentSeverity, IncidentType, ManagementMode
from shared.contracts import IncidentRequest, NetworkDefinition
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig


DEFAULT_NETWORK_PATH = Path("data/networks/urban_district_v2.network.json")
DEFAULT_ML_DIR = Path("data/ml")


def incident_observation_eligible(features: dict[str, float]) -> bool:
    """Include observed road readings and known closures; unknown coverage is missing."""
    return features["observation_valid"] >= 0.5 or features["road_open_flag"] == 0


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    scenario_type: str
    seed: int
    target_vehicles: int
    mode: ManagementMode
    duration_s: float
    incidents: tuple[dict[str, Any], ...]


def build_default_scenarios(num_runs: int = 48, duration_s: float = 160.0) -> list[ScenarioSpec]:
    """Build diverse, reproducible scenario specs across demand, mode, and incident types."""
    net = NetworkDefinition.model_validate(json.loads(DEFAULT_NETWORK_PATH.read_text(encoding="utf-8")))
    gateways = set(net.entry_gateways) | set(net.exit_gateways)
    interior_roads = sorted(r.road_id for r in net.roads if r.road_id not in gateways)
    managed_juncs = sorted(j.junction_id for j in net.junctions if j.is_managed)

    templates = [
        ("normal", 140, ()),
        ("low_demand", 55, ()),
        ("moderate_demand", 110, ()),
        ("high_demand", 200, ()),
        ("demand_surge", 130, ({"type": "demand_surge", "at_s": 30.0, "dur_s": 55.0, "slot": 0},)),
        ("breakdown", 140, ({"type": "breakdown", "at_s": 35.0, "dur_s": 60.0, "slot": 1},)),
        ("accident", 150, ({"type": "accident", "at_s": 40.0, "dur_s": 65.0, "slot": 2},)),
        ("lane_obstruction", 150, ({"type": "lane_obstruction", "at_s": 35.0, "dur_s": 60.0, "slot": 3},)),
        ("road_blockage", 150, ({"type": "road_blockage", "at_s": 40.0, "dur_s": 60.0, "slot": 4},)),
        ("signal_failure", 150, ({"type": "signal_failure", "at_s": 45.0, "dur_s": 50.0, "slot": 0},)),
        ("emergency_corridor", 160, ({"type": "lane_obstruction", "at_s": 30.0, "dur_s": 55.0, "slot": 5},)),
        (
            "multi_disruption",
            175,
            (
                {"type": "road_blockage", "at_s": 30.0, "dur_s": 55.0, "slot": 6},
                {"type": "demand_surge", "at_s": 45.0, "dur_s": 50.0, "slot": 0},
            ),
        ),
    ]

    specs: list[ScenarioSpec] = []
    for i in range(num_runs):
        sc_type, base_veh, inc_tpls = templates[i % len(templates)]
        seed = 1000 + i * 17
        mode = ManagementMode.AI_INJECTOR if (i % 3 == 2) else ManagementMode.MANUAL
        jitter = ((i // len(templates)) % 3 - 1) * 15
        veh = max(40, min(220, base_veh + jitter))
        resolved_incs: list[dict[str, Any]] = []
        for t in inc_tpls:
            slot = (t["slot"] + i) % len(interior_roads)
            j_slot = (t["slot"] + i) % len(managed_juncs)
            resolved_incs.append(
                {
                    "type": t["type"],
                    "at_s": t["at_s"],
                    "dur_s": t["dur_s"],
                    "road_id": interior_roads[slot],
                    "junction_id": managed_juncs[j_slot],
                    "gateway_id": net.entry_gateways[i % len(net.entry_gateways)],
                }
            )
        specs.append(
            ScenarioSpec(
                scenario_id=f"run_{i:03d}_{sc_type}_s{seed}",
                scenario_type=sc_type,
                seed=seed,
                target_vehicles=veh,
                mode=mode,
                duration_s=duration_s,
                incidents=tuple(resolved_incs),
            )
        )
    return specs


def _derive_incident_label(
    road_open: bool | None,
    gt_blocked: bool,
    gt_signal_fail: bool,
    gt_accident_or_breakdown: bool,
    congestion_pressure: float,
    speed_mps: float,
    speed_limit_mps: float,
) -> str:
    """Offline-only target label for Incident Agent ML evaluation (never in FEATURE_COLUMNS)."""
    if gt_blocked or road_open is False:
        return "road_closure"
    if gt_accident_or_breakdown or gt_signal_fail:
        return "abnormal_slowdown"
    if not math.isnan(speed_mps) and speed_mps < 0.45 * speed_limit_mps and not math.isnan(congestion_pressure) and congestion_pressure >= 0.35:
        return "ordinary_congestion"
    return "normal"


def run_single_scenario(spec: ScenarioSpec, out_dir: Path, sample_interval_s: float = 2.0, incident_only: bool = False) -> Path:
    """Execute one isolated SUMO run and write aligned feature-target Parquet rows."""
    runs_dir = out_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    out_file = runs_dir / f"{spec.scenario_id}.parquet"
    if out_file.exists() and out_file.stat().st_size > 0:
        return out_file

    net = NetworkDefinition.model_validate(json.loads(DEFAULT_NETWORK_PATH.read_text(encoding="utf-8")))
    eng = SumoSimulatorEngine(target_active_vehicles=spec.target_vehicles)
    rt = Runtime(eng, Journal(":memory:"), eng.observed_lanes)
    extractor = RollingFeatureExtractor()

    step_dt = 0.2
    total_steps = int(spec.duration_s / step_dt)
    sample_every = max(1, int(round(sample_interval_s / step_dt)))

    frames: list[tuple[float, dict[str, dict[str, float]], dict[str, dict[str, Any]]]] = []
    triggered: set[int] = set()
    active_inc_ids: list[tuple[str, float]] = []

    rt.start(SimulationConfig(network=net, run_id=spec.scenario_id, seed=spec.seed, step_duration_s=step_dt))
    try:
        if spec.mode == ManagementMode.AI_INJECTOR:
            rt.mode(ManagementMode.AI_INJECTOR)

        for step_idx in range(1, total_steps + 1):
            t_now = step_idx * step_dt
            for idx, inc in enumerate(spec.incidents):
                if idx not in triggered and t_now >= inc["at_s"]:
                    triggered.add(idx)
                    itype = IncidentType(inc["type"])
                    if itype == IncidentType.SIGNAL_FAILURE:
                        req = IncidentRequest(
                            incident_type=itype,
                            affected_junction_ids=[inc["junction_id"]],
                            severity=IncidentSeverity.HIGH,
                            duration_s=inc["dur_s"],
                            cause_label=f"offline_{spec.scenario_id}_{idx}",
                        )
                    elif itype == IncidentType.DEMAND_SURGE:
                        req = IncidentRequest(
                            incident_type=itype,
                            affected_road_ids=[inc["gateway_id"]],
                            severity=IncidentSeverity.MEDIUM,
                            duration_s=inc["dur_s"],
                            cause_label=f"offline_{spec.scenario_id}_{idx}",
                        )
                    else:
                        req = IncidentRequest(
                            incident_type=itype,
                            affected_road_ids=[inc["road_id"]],
                            severity=IncidentSeverity.HIGH,
                            duration_s=inc["dur_s"],
                            cause_label=f"offline_{spec.scenario_id}_{idx}",
                        )
                    gt = rt.incident(req)
                    active_inc_ids.append((gt["incident_id"], t_now + inc["dur_s"]))

            rt.step()

            if step_idx % sample_every == 0:
                world = rt.world
                s = world.snapshot
                applied_by_road: dict[str, int] = {}
                for rev in rt.control.decisions.values():
                    if rev.ack and rev.ack.status.value == "applied":
                        for r in rev.proposal.affected_road_ids:
                            applied_by_road[r] = applied_by_road.get(r, 0) + 1

                feats = extractor.extract(world, applied_by_road)
                active_gts = eng.list_active_incidents()
                gt_blocked_roads = {r for gt in active_gts if gt.incident_type == IncidentType.ROAD_BLOCKAGE for r in gt.affected_road_ids}
                gt_slow_roads = {
                    r
                    for gt in active_gts
                    if gt.incident_type in (IncidentType.BREAKDOWN, IncidentType.ACCIDENT, IncidentType.LANE_OBSTRUCTION)
                    for r in gt.affected_road_ids
                }
                gt_sig_juncs = {j for gt in active_gts if gt.incident_type == IncidentType.SIGNAL_FAILURE for j in gt.affected_junction_ids}

                obs_meta: dict[str, dict[str, Any]] = {}
                for rid in world.road_ids:
                    rd = world.readings.get(rid)
                    road_def = world.roads[rid]
                    f = feats[rid]
                    ds_occ = f["downstream_max_occ"]
                    occ_val = f["occupancy_ratio"]
                    spill = 1.0 if (not math.isnan(occ_val) and not math.isnan(f["queue_length_vehicles"]) and f["queue_length_vehicles"] > 0 and (occ_val >= 0.85 or (not math.isnan(ds_occ) and ds_occ >= 0.85))) else 0.0
                    obs_meta[rid] = {
                        "event_ids": sorted(gt.incident_id for gt in active_gts
                            if gt.incident_type in (IncidentType.BREAKDOWN, IncidentType.ACCIDENT,
                                                    IncidentType.LANE_OBSTRUCTION, IncidentType.ROAD_BLOCKAGE)
                            and rid in gt.affected_road_ids or
                            gt.incident_type == IncidentType.SIGNAL_FAILURE
                            and road_def.to_junction_id in gt.affected_junction_ids),
                        "queue": f["queue_length_vehicles"],
                        "travel_time": float(rd.cost) if (rd and rd.cost is not None) else np.nan,
                        "pressure": f["congestion_pressure"],
                        "downstream_risk": ds_occ,
                        "spillback": spill,
                        "incident_label": _derive_incident_label(
                            world.road_open(rid),
                            rid in gt_blocked_roads,
                            road_def.to_junction_id in gt_sig_juncs,
                            rid in gt_slow_roads,
                            f["congestion_pressure"],
                            f["mean_speed_mps"],
                            road_def.speed_limit_mps,
                        ),
                    }
                frames.append((s.simulation_time_s, feats, obs_meta))
    finally:
        rt.lifecycle("stop")
        rt.journal.close()

    # Align future targets strictly within this single run_id (skip warm-up t < 10s and tail without 60s horizon)
    horizons = (10.0, 30.0, 60.0)
    rows: list[dict[str, Any]] = []
    times = [f[0] for f in frames]
    for i, (t0, feats_map, meta_map) in enumerate(frames):
        if t0 < 10.0:
            continue
        if incident_only:
            for rid, feat in feats_map.items():
                if not incident_observation_eligible(feat):
                    continue
                rows.append({
                    "run_id": spec.scenario_id, "scenario_type": spec.scenario_type,
                    "seed": spec.seed, "mode": spec.mode.value, "road_id": rid,
                    "simulation_time_s": t0, **feat,
                    "incident_label": meta_map[rid]["incident_label"],
                    "event_ids": json.dumps(meta_map[rid]["event_ids"]),
                })
            continue
        idx_map: dict[float, int] = {}
        for h in horizons:
            target_t = t0 + h
            j = next((k for k in range(i + 1, len(times)) if times[k] >= target_t), None)
            if j is not None and times[j] - target_t <= 2.5:
                idx_map[h] = j
        if 10.0 not in idx_map or 30.0 not in idx_map or 60.0 not in idx_map:
            continue
        f10 = frames[idx_map[10.0]][2]
        f30 = frames[idx_map[30.0]][2]
        f60 = frames[idx_map[60.0]][2]
        for rid, feat in feats_map.items():
            if feat["observation_valid"] < 0.5:
                continue
            q10, q30, q60 = f10[rid]["queue"], f30[rid]["queue"], f60[rid]["queue"]
            if any(math.isnan(x) for x in (q10, q30, q60)):
                continue
            row = {
                "run_id": spec.scenario_id,
                "scenario_type": spec.scenario_type,
                "seed": spec.seed,
                "mode": spec.mode.value,
                "road_id": rid,
                "simulation_time_s": t0,
                **feat,
                "target_queue_10s": q10,
                "target_queue_30s": q30,
                "target_queue_60s": q60,
                "target_travel_time_10s": f10[rid]["travel_time"],
                "target_congestion_pressure_10s": f10[rid]["pressure"],
                "target_downstream_risk_10s": f10[rid]["downstream_risk"],
                "target_spillback_10s": f10[rid]["spillback"],
                "incident_label": meta_map[rid]["incident_label"],
            }
            rows.append(row)

    df = pd.DataFrame(rows)
    df.to_parquet(out_file, index=False)
    return out_file


def generate_dataset(
    num_runs: int = 48,
    duration_s: float = 160.0,
    workers: int = 4,
    out_dir: Path = DEFAULT_ML_DIR,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = build_default_scenarios(num_runs=num_runs, duration_s=duration_s)
    parquet_files: list[Path] = []
    failures: list[dict[str, str]] = []

    if workers <= 1:
        for idx, spec in enumerate(specs, 1):
            try:
                p = run_single_scenario(spec, out_dir)
                parquet_files.append(p)
                print(f"[{idx}/{len(specs)}] completed {spec.scenario_id}", flush=True)
            except Exception as exc:
                failures.append({"run_id": spec.scenario_id, "error": str(exc)})
                print(f"[{idx}/{len(specs)}] FAILED {spec.scenario_id}: {exc}", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(run_single_scenario, spec, out_dir): spec for spec in specs}
            for idx, fut in enumerate(as_completed(futs), 1):
                spec = futs[fut]
                try:
                    p = fut.result()
                    parquet_files.append(p)
                    print(f"[{idx}/{len(specs)}] completed {spec.scenario_id}", flush=True)
                except Exception as exc:
                    failures.append({"run_id": spec.scenario_id, "error": str(exc)})
                    print(f"[{idx}/{len(specs)}] FAILED {spec.scenario_id}: {exc}", flush=True)

    dfs = [pd.read_parquet(p) for p in sorted(parquet_files) if p.exists()]
    combined = pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()
    combined_path = out_dir / "dataset.parquet"
    combined.to_parquet(combined_path, index=False)

    sha256 = hashlib.sha256(combined_path.read_bytes()).hexdigest() if combined_path.exists() else ""
    manifest = {
        "dataset_id": f"sumo_urban_v2_{len(dfs)}runs",
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "is_synthetic_simulation": True,
        "simulator": "Eclipse SUMO 1.29.0 (urban_district_v2)",
        "num_runs_requested": num_runs,
        "num_runs_completed": len(dfs),
        "failures": failures,
        "total_rows": int(len(combined)),
        "feature_columns": FEATURE_COLUMNS,
        "target_columns": TARGET_COLUMNS,
        "scenario_distribution": combined["scenario_type"].value_counts().to_dict() if len(combined) else {},
        "mode_distribution": combined["mode"].value_counts().to_dict() if len(combined) else {},
        "incident_class_balance": combined["incident_label"].value_counts().to_dict() if len(combined) else {},
        "missing_rates": {
            col: round(float(combined[col].isna().mean()), 5)
            for col in FEATURE_COLUMNS + TARGET_COLUMNS
            if col in combined.columns
        },
        "target_summary": {
            col: {
                "mean": round(float(combined[col].mean()), 4),
                "std": round(float(combined[col].std()), 4),
                "p90": round(float(combined[col].quantile(0.9)), 4),
            }
            for col in ("target_queue_10s", "target_queue_30s", "target_queue_60s")
            if col in combined.columns and len(combined)
        },
        "dataset_sha256": sha256,
        "dataset_path": str(combined_path),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate offline SUMO ML dataset")
    parser.add_argument("--runs", type=int, default=48)
    parser.add_argument("--duration", type=float, default=160.0)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    manifest = generate_dataset(num_runs=args.runs, duration_s=args.duration, workers=args.workers)
    print(json.dumps({k: manifest[k] for k in ("dataset_id", "num_runs_completed", "total_rows", "incident_class_balance")}, indent=2))


if __name__ == "__main__":
    main()

