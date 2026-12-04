# Brain V2 agent handover

Brain is a SUMO-based traffic management simulation with eight specialized agents, a shared world model, deterministic safety validation, approval gates and simulator acknowledgements. LEGION owns intelligence, backend and analytics. Member 1 owns simulation, the 3D world, simulation controls, public assets and network data. Treat those files as read-only.

## Checkpoint and environment

- Phase 10A started from feature/intelligence at 4dc2034. Origin main was f1486e6 at the last fetch.
- Existing untracked data/ml/runs contains 48 parquet files. Preserve them. data/ml/manifest.json describes the existing dataset.
- Python 3.11.16 runs from .venv-ml. Existing frontend dependencies support the production build.
- The existing live application reported SUMO 1.29.0, is_mock=false and MANUAL mode on 2026-12-05. Servers were already running at http://127.0.0.1:8000 and http://localhost:5173. Pages are /simulation, /agents and /analytics.
- If servers need starting, use `.venv-ml\Scripts\python.exe -m uvicorn backend.live:create_live_app --factory --host 127.0.0.1 --port 8000` and `npm run dev -- --port 5173` from frontend. Check existing listeners first.

## Current evidence and remaining work

- Baseline regression run passed 55 tests. The frontend production build passed with a large JavaScript chunk warning. Benchmark pairing was corrected to match seed IDs when an observation is missing, and its benchmark tests passed.
- Existing registry and evaluation records are in intelligence/ml/artifacts. Local joblib files are present. data/results/phase9_benchmark.json is present locally and ignored by Git.
- The Phase 10A incident dataset expansion, independent model comparison, full inference profiling, proactive intervention experiment, extended operational reliability run and artifact distribution are pending. The previous incident evaluation is recorded in intelligence/ml/artifacts/incident_evaluation.json and needs independent verification.
- The simulation adapter and city must remain untouched. Coordinate public telemetry or command limitations with Member 1.
- Before release, verify all three pages in a browser, real command effects and acknowledgements, forecast horizons and fallback, model provenance, reproducible installation and scientific benchmark demand matching. Preserve negative results and distinguish mock checks from SUMO execution.
- Next step is to inspect intelligence/ml/dataset.py and the existing train/test split, then generate a separate incident-focused dataset with independent seeds and untouched test runs.

## Verification

`.venv-ml\Scripts\python.exe -m pytest -q`

`npm run build` from frontend.
