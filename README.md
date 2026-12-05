# A.T.L.A.S — Autonomous Traffic Learning and Adaptive System

Built by **Team CudaCores** for **COMPUTE 50**, **A.T.L.A.S** is a simulation-first urban mobility and road-safety platform. An autonomous Eclipse SUMO 1.29.0 / TraCI 51-road, 22-junction urban traffic network streams live observations into a shared mathematical world model coordinated by eight specialized agents with deterministic safety validation and human approval gates.

## Explore the application

- **Home** (`/`) introduces A.T.L.A.S with an illustrative eight-agent network diagram and navigation.
- **Simulation** (`/simulation`) renders the interactive 3D urban district, autonomous vehicles, camera/layer presets, signal/vehicle/road inspectors, incident injection/clearance, and Light/Midnight Cyber Serif operator controls.
- **Intelligence** (`/agents`) displays live agent statuses, Physical and Logical network topology views, inter-agent messages, incident hypotheses, decision rationales, safety checks, and human approval controls.
- **Analytics** (`/analytics`) separates live simulator telemetry, trend charts, execution outcomes, and forecasting status from offline scientific evaluations.

### Screenshots

![Home](docs/screenshots/home_page.png)

![Simulation](docs/screenshots/simulation_page.png)

![Intelligence](docs/screenshots/agents_page.png)

![Analytics](docs/screenshots/analytics_page.png)

## Eight-agent architecture

Eight specialized agents collaborate over typed messages around a shared mathematical world model, while the simulator remains the sole authoritative writer of traffic state:

1. **Perception Agent** — Aggregates vehicle, lane, road, and signal telemetry while tracking discontinuities and missing sequence frames.
2. **Incident Agent** — Tracks corridor abnormalities, disruptions, road closures, and recovery lifecycle using deterministic rules paired with advisory ML scoring (`brain-incident-hgbc`).
3. **Prediction Agent** — Forecasts road queues and storage ratios at 10s, 30s, and 60s horizons (`brain-queue-10s` Random Forest models with statistical fallback).
4. **Signal Agent** — Coordinates with Prediction to optimize signal phase timings within legal clearance and duration bounds.
5. **Routing Agent** — Proposes continuous, class-permitted vehicle reroutes away from congested or blocked links.
6. **Emergency Agent** — Monitors emergency vehicles and requests priority corridor interventions (approval-gated).
7. **Safety Agent** — Deterministically checks mode/epoch validity, approval expiry, cooldowns, downstream receiving capacity, legal lane connectivity, and signal phase bounds before execution.
8. **Coordinator** — Reconciles agent proposals, arbitrates resource cooldowns, submits validated commands, and tracks simulator acknowledgements (`scheduled` -> `applied` / `failed` / `rejected`).

In **MANUAL** mode agents observe and communicate without automatic traffic actuation. In **AI_INJECTOR** mode they propose safety-gated interventions with explicit human approval where required.

## Run locally

Install Python 3.11+, Node.js, and Eclipse SUMO (`1.29.0` with `traci` and `sumolib`). Ensure `SUMO_HOME` points to your SUMO installation (for example `C:\Program Files\SUMO` on Windows). From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pip install traci sumolib scikit-learn pandas pyarrow joblib
cd frontend
npm ci
cd ..
```

Start the live SUMO backend and Vite frontend in separate terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.live:create_live_app --factory --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm run dev -- --port 5173
```

Open [http://localhost:5173](http://localhost:5173). Trained `.joblib` binaries (`forecast_queue_10s.joblib`, `forecast_queue_30s.joblib`, `forecast_queue_60s.joblib`, `incident_classifier.joblib`) live locally in `intelligence/ml/artifacts/` alongside tracked metadata (`registry.json`, `forecast_evaluation.json`, `incident_evaluation.json`). If `.joblib` binaries are absent in a fresh checkout, generate SUMO training runs and fit models using the scripts in `intelligence/ml/` (`dataset.py`, `train_forecast.py`, `train_incident.py`); otherwise the runtime automatically reports statistical fallback mode.

## Demonstration workflow

1. Open **Home** (`/`) and select **Launch simulation** to open **Simulation** (`/simulation`).
2. Confirm live vehicle movement, speed, and **MANUAL** monitoring mode.
3. Introduce a supported disruption (for example `road_blockage` via the ToolRail Blockage tool or incident controls).
4. Open **Intelligence** (`/agents`) to inspect Perception -> Incident/Prediction observations and inter-agent messages, plus Physical/Logical topology views.
5. Switch mode to **AI Injector**, observe collaborative proposals and deterministic Safety validation checks, authorize any approval-gated decisions, and verify simulator-confirmed (`applied` / `rejected`) acknowledgements.
6. Return to **Simulation**, clear the active incident, and observe post-clearance lifecycle recovery across `/simulation` and `/agents`.
7. Inspect live metrics, forecast status, and outcomes on **Analytics** (`/analytics`), then restore **MANUAL** mode.

## Verified capabilities and limitations

- **Verified capabilities:** Live Eclipse SUMO 1.29.0 execution (`51` road segments, `22` junctions — `8` managed, `6` passive — continuously spawning/moving traffic); `MANUAL` monitoring and `AI_INJECTOR` closed-loop proposals; deterministic safety validation with zero recorded safety violations; human approval gates and genuine simulator acknowledgements (`scheduled` / `applied` / `rejected` / `failed`); Cyber Serif Light/Midnight themes across all four routes; and automated Python + frontend regression checks (`62` pytest tests, `5` Vitest tests, `tsc --noEmit`, `vite build`).
- **Model & runtime latency limitations:** Forecasting models (`10s`, `30s`, `60s`) enforce a strict `120 ms` per-step CPU inference guard (`last_inference_ms` around `127 ms`–`214 ms` under load triggers automatic documented statistical fallback). The advisory incident classifier (`brain-incident-hgbc`, `1.1.0`) scored `0.513` held-out observation F1 (`3/8` held-out incident IDs detected, ~`27.39` false episodes/hour) in the 36-run offline evaluation documented in [HANDOVER.md](HANDOVER.md); candidate models from offline experiments do not replace production safety gating.
- **Simulation & UI limitations:** Physical topology edges in `/agents` are straight schematic links rather than full curved 3D road geometry. Under heavy concurrent CPU contention on the host, the runtime watchdog (`5 s` telemetry freshness guard) can transition the active run to `faulted` until restarted. When attaching to a simulation already started externally, the `/simulation` header pill initializes to `READY` until interacted with while `SUMO Live` and `SIM TIME` update live.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
npm test
npm run build
```

## Technology and ownership

The backend and intelligence layer use Python, FastAPI, Pydantic, NumPy, NetworkX, scikit-learn, SUMO, and TraCI. The frontend uses React, TypeScript, Vite, Three.js (`@react-three/fiber`), and Recharts.

LOQ owns the simulator, city, vehicles, and simulation controls. LEGION owns intelligence, backend, agent and analytics interfaces, and integration. Shared contracts require coordination. See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

The platform is a hackathon simulation and is not certified for control of real-world traffic infrastructure. The home eight-agent network diagram is an illustrative diagram, not a depiction of live simulator road geometry.
