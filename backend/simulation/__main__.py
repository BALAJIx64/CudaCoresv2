"""Run with python -m backend.simulation [--mode ai] [--seconds 300]."""
import argparse
import json
from .controller import SimulationController
from .scenarios import default_scenario

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("baseline", "ai"), default="baseline")
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    controller = SimulationController()
    try:
        state = controller.start(default_scenario(args.mode, args.seed, args.seconds))
        while state["status"] == "running":
            state = controller.step()
        print(json.dumps(state, indent=2))
    finally:
        controller.close()

if __name__ == "__main__":
    main()
