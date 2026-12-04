"""Persist the matched synthetic replay benchmark for the analytics page.

python -m backend.benchmark --seeds 11 29 --warmup 20 --steps 100
Real engines can call compare() with the same Runtime factory used by their API.
"""
import argparse
import json
from backend.main import ROOT
from backend.runtime.owner import Runtime
from backend.runtime.replay import Scenario, network
from backend.storage.journal import Journal
from intelligence.analytics.benchmark import Experiment, compare
from simulation.interface import SimulationConfig


def replay_runtime():
    engine = Scenario()
    return Runtime(engine, Journal(":memory:"), engine.observed_lanes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds",type=int,nargs="+",default=[11,29])
    parser.add_argument("--warmup",type=int,default=20)
    parser.add_argument("--steps",type=int,default=100)
    parser.add_argument("--database",default=str(ROOT/"data/brain.sqlite3"))
    args = parser.parse_args()
    journal = Journal(args.database)
    try:
        result = compare(replay_runtime,SimulationConfig(network=network(8),run_id="benchmark"),
                         Experiment(seeds=args.seeds,warmup_steps=args.warmup,measurement_steps=args.steps),journal)
        print(json.dumps(result,indent=2))
    finally:
        journal.close()
