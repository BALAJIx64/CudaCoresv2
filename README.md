# A.T.L.A.S

**Autonomous Traffic Learning and Adaptive System**

A.T.L.A.S is a simulation-first urban mobility platform built by Team CudaCores for COMPUTE 50. An autonomous SUMO traffic network supplies observations to eight specialized agents, which forecast conditions, coordinate proposals and explain safety-gated interventions.

## Explore the application

- **Home** (`/`) introduces the system.
- **Simulation** (`/simulation`) presents the 3D city, traffic and operator controls.
- **Intelligence** (`/agents`) shows agent messages, incident hypotheses, decisions and approvals.
- **Analytics** (`/analytics`) shows live measurements, forecasts and separately labelled offline comparisons.

![Simulation](docs/screenshots/simulation_page.png)

## How it works

Perception, Incident, Prediction, Signal, Routing, Emergency, Safety and Coordinator agents share a world model. The simulator remains the sole authority for traffic state. In **MANUAL** mode agents observe without automatic traffic-management actuation. In **AI_INJECTOR** mode they can propose interventions. Deterministic safety checks and human approval where required precede command submission. The interface distinguishes scheduled commands from simulator-confirmed outcomes.

The forecasting models estimate queues at 10, 30 and 60 seconds. Incident classifier output is advisory and can miss incidents or raise false alerts. Model availability and fallback status appear in the application.

## Run locally

Install Python 3.11, Node.js and Eclipse SUMO with TraCI and sumolib. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pip install traci sumolib scikit-learn pandas pyarrow joblib
cd frontend
npm ci
cd ..
```

Start one backend worker and the frontend in separate terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.live:create_live_app --factory --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm run dev -- --port 5173
```

Open [localhost:5173](http://localhost:5173). Set `SUMO_HOME` to the installed SUMO directory if needed. Existing trained model binaries are local artifacts and may be absent from a fresh checkout. The application reports fallback when a verified model cannot be loaded. See [HANDOVER.md](HANDOVER.md) and the scripts in `intelligence/ml/` for dataset and model work.

## Demonstration

Start the simulation and inspect moving traffic. Observe the agents in Manual mode, introduce a supported disruption, then enable AI Injector. Inspect a decision and its safety checks and wait for a simulator acknowledgement before describing an intervention as applied. Clear the disruption and observe subsequent traffic. Analytics separates live measurements from offline experiments.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
npm test
npm run build
```

The local 36-run incident experiment described in [HANDOVER.md](HANDOVER.md) detected three of eight held-out incident IDs with the balanced gradient candidate and recorded approximately 27 false alert episodes per simulation hour. No experimental incident model was promoted. These offline observations do not establish traffic improvements.

## Technology and ownership

The project uses Python, FastAPI, Pydantic, NumPy, NetworkX, scikit-learn, SUMO and TraCI. The interface uses React, TypeScript, Vite, Three.js and Recharts.

LOQ owns the simulator, city, vehicles and simulation controls. LEGION owns intelligence, backend, agent and analytics interfaces, and integration. Shared contracts require coordination. See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

The platform is a hackathon simulation and is not certified for control of real-world traffic infrastructure. The home eight-agent network diagram is an illustrative diagram, not a depiction of live simulator road geometry.
