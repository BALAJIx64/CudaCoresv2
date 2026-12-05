"""Isolated versioned incident-data generation using existing SUMO infrastructure."""
import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

import pandas as pd

from intelligence.ml.dataset import DEFAULT_NETWORK_PATH, build_default_scenarios, run_single_scenario
from shared.contracts import NetworkDefinition


def generate(out_dir: Path, runs: int, workers: int, seed_offset: int):
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = build_default_scenarios(runs, duration_s=240)
    specs = [replace(s, scenario_id=f"incident_v2_{i:03d}_s{seed_offset+i*31}",
                     seed=seed_offset+i*31,
                     incidents=tuple(dict(inc, at_s=70.0+(i % 4)*10,
                                          dur_s=45.0+(i % 3)*10) for inc in s.incidents))
             for i, s in enumerate(specs)]
    net = NetworkDefinition.model_validate_json(DEFAULT_NETWORK_PATH.read_text(encoding="utf-8"))
    interior = sorted(r.road_id for r in net.roads if r.road_id not in set(net.entry_gateways + net.exit_gateways))
    updated = []
    for i, spec in enumerate(specs):
        if spec.scenario_type == "multi_disruption":
            first = spec.incidents[0]
            alternatives = [road for road in interior if road != first["road_id"]]
            second = dict(first, type="lane_obstruction", road_id=alternatives[i % len(alternatives)],
                          at_s=first["at_s"] + 10)
            spec = replace(spec, incidents=(first, second))
        updated.append(spec)
    specs = updated
    manifest_path = out_dir / "manifest.json"
    if manifest_path.exists():
        raise FileExistsError(f"Dataset manifest already exists: {manifest_path}")
    if (out_dir / "runs").exists() and any((out_dir / "runs").iterdir()):
        raise FileExistsError("Output run directory is not empty; select a new versioned directory")
    results, errors = [], []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(run_single_scenario, spec, out_dir, 2.0, True): spec for spec in specs}
        for future in as_completed(pending):
            spec = pending[future]
            try:
                path = future.result()
                frame = pd.read_parquet(path)
                results.append({"run_id": spec.scenario_id, "seed": spec.seed,
                                "scenario": spec.scenario_type, "incidents": spec.incidents,
                                "rows": len(frame), "labels": frame.incident_label.value_counts().to_dict(),
                                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
                print(f"Completed {spec.scenario_id}: {len(frame)} rows", flush=True)
            except Exception as exc:
                errors.append({"run_id": spec.scenario_id, "error": str(exc)})
                print(f"Failed {spec.scenario_id}: {exc}", flush=True)
    manifest_path.write_text(json.dumps({"dataset_id": "incident_v3", "schema_version": "3.0.0",
                                        "eligibility": "Current valid road reading or observed closure; no future targets required",
                                        "duration_s": 240,
                                        "runs": sorted(results, key=lambda r: r["run_id"]),
                                        "failures": errors}, indent=2), encoding="utf-8")
    return results, errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=12)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seed-offset", type=int, default=50000)
    args = parser.parse_args()
    if args.runs < 1 or args.workers < 1 or args.runs > 300:
        parser.error("runs must be 1..300 and workers must be positive")
    _, errors = generate(args.out_dir, args.runs, args.workers, args.seed_offset)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
