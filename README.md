# BRAIN

**Intelligent Multi-Agent Traffic Management and Road Safety System**

> **Team CudaCores** · **COMPUTE 50 Round 2** · **Problem Statement 2:** *Intelligent Multi-Agent Traffic Management and Road Safety System*

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![TypeScript 5.7](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![Three.js](https://img.shields.io/badge/Three.js-0.172-000000?logo=threedotjs&logoColor=white)
![SUMO](https://img.shields.io/badge/Simulation-Eclipse%20SUMO%20%2F%20TraCI-orange)

BRAIN is a simulation-first, safety-gated, explainable multi-agent traffic intelligence platform. It couples an autonomous 3D urban traffic simulation (Eclipse SUMO + Three.js) with a mathematical world model, short-horizon queue forecasting, deterministic safety validation, and transparent operator dashboards.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Core Capabilities](#core-capabilities)
- [System Architecture](#system-architecture)
- [Specialized Multi-Agent Architecture (Target)](#specialized-multi-agent-architecture-target)
- [Application Workflow](#application-workflow)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [Installation and Prerequisites](#installation-and-prerequisites)
- [Running the Application](#running-the-application)
- [Testing and Evaluation](#testing-and-evaluation)
- [Screenshots](#screenshots)
- [Development Status and Roadmap](#development-status-and-roadmap)
- [Safety and Limitations](#safety-and-limitations)
- [Team and Contribution](#team-and-contribution)
- [License and Acknowledgements](#license-and-acknowledgements)

---

## Project Overview

Urban road networks face compounding delays from traffic congestion, unexpected breakdowns and accidents, signal timing rigidity, and delayed emergency response. Traditional junction controllers operate in isolation, reacting only after queues spill back across upstream intersections.

BRAIN addresses this with a **simulation-first architecture** built around:

1. **An Autonomous 3D Urban District:** A ~1.5 km × 1.5 km irregular, non-grid road network (`urban_district_v2`, 52 road segments, 8 managed signalized junctions, 6 passive intersections, left-hand traffic, roundabout, hospital, police station, and mixed urban zones) rendered in interactive 3D.
2. **Mathematical Traffic Analysis & Predictive Intelligence:** Continuous ingestion of vehicle positions, speeds, queue lengths, occupancy, and lane availability into a graph-backed `WorldModel`, paired with sliding-window linear queue-growth forecasting and observable slowdown detection.
3. **Proactive & Safety-Gated Coordination:** Instead of waiting for gridlock, the intelligence layer forecasts approach saturation, proposes bounded upstream metering or legal class-checked reroutes, enforces human approval for emergency priority corridors, and tracks every simulator command from submission to physical execution acknowledgement.

> **Scope note:** CCTV and computer vision are intentionally excluded from the current scope and recorded only as a potential future extension.

---

## Core Capabilities

| Capability | Status | Details |
| :--- | :--- | :--- |
| **Interactive 3D Urban Simulation (`/simulation`)** | **Implemented & Browser-Verified** | Renders Member 1's 52-segment 3D district, buildings, landmarks, roundabout, camera presets, tool rail, target demand slider, and Operations Inspector. |
| **Autonomous SUMO Traffic & TraCI Engine** | **Implemented / Env-Blocked on LEGION** | `SumoSimulatorEngine` (`simulation/engine/sumo_engine.py`) with deterministic OD demand, TraCI subscriptions, and `SafeSignalController` is implemented; blocked locally by Windows Application Control (`WinError 4551`). |
| **Traffic Signal Management** | **Implemented & Unit-Tested** | Conflict-free green/yellow/all-red phase transitions, bounded green extension/upstream metering (`signals.py`), and manual plan restoration on `MANUAL` mode switch. |
| **Incident Simulation** | **Implemented & Unit-Tested** | `IncidentManager` supports `breakdown`, `accident`, `lane_obstruction`, `road_blockage`, `signal_failure`, `junction_failure`, and `demand_surge` while isolating private `IncidentGroundTruth.cause_label` from agents. |
| **Manual & AI Injector Modes** | **Implemented & Verified (Mock + Tests)** | Live `MANUAL` ↔ `AI_INJECTOR` toggling increments `mode_epoch` without resetting simulation time or vehicles, cancels pending AI commands, and restores manual signal plans. |
| **Real-Time Telemetry & WebSockets** | **Implemented & Browser-Verified** | FastAPI REST API + coalesced `/ws/v1/telemetry` and replayable `/ws/v1/events` WebSockets backed by SQLite persistence (`data/brain.sqlite3`). |
| **Intelligence Monitoring & Decision Tracking (`/agents`)** | **Implemented & Browser-Verified (Mock)** | Displays agent connectivity topology, per-agent inspection, explainable `DecisionRecord` history, and filterable inter-agent message timelines. |
| **Performance Analytics (`/analytics`)** | **Implemented & Browser-Verified** | Displays current/historical run KPIs, queue/speed trend charts, telemetry samples, and matched-seed `MANUAL` vs. `AI_INJECTOR` baseline comparisons. |
| **Specialized 8-Agent Role Architecture** | **Implemented & Live-Verified** | Eight network-wide specialized agents (`Perception`, `Incident`, `Prediction`, `Signal`, `Routing`, `Emergency`, `Safety`, `Coordinator`) decoupled from junction count, with `/api/v1/ml/records` feature export. |
| **Trained Predictive ML Models** | **Implemented & Live-Verified** | `RandomForestRegressor` (10s/30s/60s queue forecasting) and `HistGradientBoostingClassifier` (incident detection) trained on 48 SUMO runs (112,276 rows), with SHA-256 registry & statistical fallback. |

---

## System Architecture

BRAIN enforces a **single-owner simulator invariant**: the simulator (`SimulatorEngine`) is the sole authoritative writer of traffic state. Backend APIs, intelligence agents, and UI components read snapshots and submit validated commands—never mutating simulation state directly.

```mermaid
flowchart LR
    SUMO["Existing SUMO Simulation & 3D City<br/>(SumoSimulatorEngine · SafeSignalController · IncidentManager)"]
    IFACE["Simulator Interface<br/>(SimulatorEngine Protocol · /api/v1 & /ws/v1)"]
    OBS["Traffic Observation Pipeline<br/>(TrafficSnapshot · observed_lanes · Measurements)"]
    WM["Shared World Model<br/>(NetworkX Road/Lane Graphs · RoadReading · History)"]
    AGENTS["Intelligence Agents<br/>(Current: 8 JunctionAgents | Target: 8 Role-Based Agents)"]
    SAFE["Safety Validation & Coordination<br/>(Coordinator · validate_envelope · Human Approval)"]
    CMD["Simulator Commands<br/>(Reroute · SetSignalTiming · EmergencyPriority)"]
    ACK["Execution Acknowledgements<br/>(ACCEPTED → SCHEDULED → APPLIED / FAILED / CANCELLED)"]
    UI["Intelligence & Analytics Dashboards<br/>(/simulation · /agents · /analytics)"]

    SUMO --> IFACE
    IFACE --> OBS
    OBS --> WM
    WM --> AGENTS
    AGENTS --> SAFE
    SAFE --> CMD
    CMD --> IFACE
    IFACE --> ACK
    ACK --> SAFE
    ACK --> UI
    WM --> UI
    SAFE --> UI
```

### Current vs. Target Intelligence Architecture

- **Current Implemented Architecture:** `CoordinatorAgent` ([coordinator.py](intelligence/agents/coordinator.py), exported as `Coordinator` in [control.py](intelligence/coordinator/control.py)) orchestrates **8 specialized, network-wide agents** ([intelligence/agents/](intelligence/agents/__init__.py))—`PerceptionAgent`, `IncidentAgent`, `PredictionAgent`, `SignalAgent`, `RoutingAgent`, `EmergencyAgent`, `SafetyAgent`, and `CoordinatorAgent`—completely decoupled from the number of junctions (tested across 2, 4, 6, 8, and the 22-junction `urban_district_v2` network).
- **Upcoming ML Phase:** Builds on `WorldModel.export_ml_records()` and `PredictorProtocol` to train and benchmark supervised ML models against the current statistical linear + conservation baselines.

---

## Specialized Multi-Agent Architecture (Target)

The finalized target architecture consists of **8 specialized, network-wide agents**. Agent count is independent of junction count, and agents rely on **deterministic mathematical, graph, optimization, and planned ML methods—not LLMs**:

| # | Agent | Primary Responsibility | Expected Inputs | Decision Mechanism | Outputs |
| :-: | :--- | :--- | :--- | :--- | :--- |
| **1** | **Perception Agent** | Normalizes simulator snapshots into validated network state | `TrafficSnapshot`, `observed_lanes` | Graph ingestion, residual capacity & speed-deficit calculation | `WorldModel` state, `RoadReading` vectors |
| **2** | **Incident Agent** | Detects emerging & persistent disruptions without ground-truth labels | `WorldModel` speed, occupancy, flow, queue history | Statistical slowdown heuristics & planned anomaly-detection ML | Observable slowdown hypotheses & lifecycle stages |
| **3** | **Prediction Agent** | Forecasts short-horizon queue growth, saturation, and travel times | Sliding-window `RoadReading` & historical telemetry | Linear regression (`np.polyfit`), arrival estimation & planned ML regressors | Horizon queue/storage forecasts & error metrics |
| **4** | **Signal Agent** | Optimizes green splits, upstream metering, and signal restoration | Junction states, phase bounds, downstream forecasts | Queue-pressure optimization & downstream spillback guards | `SetSignalTimingCommand` proposals |
| **5** | **Routing Agent** | Evaluates legal, class-valid alternative routes around bottlenecks | Lane graph, `observed_lanes`, vehicle destinations/routes | Bounded k-shortest paths (`NetworkX`) with storage-penalized travel cost | `RerouteVehicleCommand` proposals |
| **6** | **Emergency Agent** | Prioritizes ambulance and police corridors safely | Active emergency `VehicleState` positions & routes | Corridor junction identification & phase-alignment planning | Approval-gated `EmergencyPriorityCommand` proposals |
| **7** | **Safety Agent** | Enforces mode, epoch, staleness, legality, and approval invariants | Proposed commands, `TrafficSnapshot`, `EngineCapabilities` | Deterministic rule checks (`validate_envelope`, `validate_route`) | Approval/rejection verdicts & safety constraints |
| **8** | **Coordinator Agent** | Arbitrates competing proposals, cooldowns, and execution feedback | Agent proposals, reservations, `CommandAcknowledgement`s | Bounded greedy utility ranking & conflict/reservation resolution | Authorized `SimulatorCommand`s & `DecisionRecord`s |

---

## Application Workflow

1. **Start the Simulation:** Launch the single-owner backend and start a run (`MANUAL` mode by default). *(Live SUMO startup is blocked on LEGION by WDAC; verified up to `idle` 3D city rendering on `backend.live` and full stepping on `MockSimulator`.)*
2. **Observe Normal Traffic:** Stream `TrafficSnapshot` frames over `/ws/v1/telemetry` to the `/simulation` 3D viewport and `WorldModel`.
3. **Collect Traffic Measurements:** `Measurements` integrates vehicle speeds, waiting times, queue lengths, occupancy, and trip completions into SQLite (`data/brain.sqlite3`).
4. **Introduce an Incident:** Trigger a breakdown, accident, lane obstruction, or road blockage via the `/simulation` Incident Management panel or `/api/v1/incidents`. *(Unit-tested; live SUMO execution pending WDAC clearance.)*
5. **Enable `AI_INJECTOR`:** Switch management mode from `MANUAL` to `AI_INJECTOR` without resetting simulation time or vehicles.
6. **Detect & Forecast Disruptions:** `Approach` identifies persistent abnormal slowdowns from observable telemetry and extrapolates 10 s queue saturation.
7. **Coordinate Interventions:** Agents exchange load/capacity messages and submit signal metering, restoration, reroute, or approval-gated emergency priority proposals.
8. **Validate & Execute Commands:** `validate_envelope` and `SimulatorEngine.submit_command` enforce epoch/sequence/legality checks and emit `SCHEDULED` → `APPLIED` acknowledgements.
9. **Observe Recovery:** Once congestion clears, `Approach` transitions to `recovery` and `signal_option` restores default green timings; switching back to `MANUAL` cancels pending AI commands and restores manual plans.
10. **Compare Performance:** Inspect matched-seed `MANUAL` vs. `AI_INJECTOR` outcomes on `/analytics`.

---

## Technology Stack

### Current Implemented Technologies
- **Frontend:** React `18.3`, TypeScript `5.7`, Vite `6.2`, Three.js `0.172`, `@react-three/fiber` `8.17`, React Router `7.1`, ReactFlow `11.11`, Recharts `2.15`, Tailwind CSS `3.4`.
- **Backend & API:** Python `3.11+`, FastAPI `>=0.115`, Pydantic `>=2.7` (strict schema validation), Uvicorn `>=0.30`, WebSockets `>=12.0`, SQLite3 (`backend/storage/journal.py`).
- **Simulation:** Eclipse SUMO (`sumo.exe` / `netconvert.exe`), TraCI (`traci`), `sumolib`, plus explicit `MockSimulator` (`simulation/adapters/mock_simulator.py`).
- **Intelligence & Math:** NumPy `>=1.26` (`np.polyfit`, percentiles), NetworkX `>=3.2` (`MultiDiGraph` road network, `DiGraph` lane-turn routing, `shortest_simple_paths`).
- **Testing:** `pytest`, `httpx`, `tsc --noEmit`, `vitest` (configured in `frontend/package.json`).

### Planned ML Technologies (Next Phase)
- Trained short-horizon traffic forecasting and anomaly/incident-detection models (e.g., gradient-boosted trees / scikit-learn or lightweight PyTorch sequence models) trained on exported `WorldModel` and `Journal` telemetry windows—explicitly **not** yet implemented or trained.

---

## Repository Structure

```text
CudaCoresv2/
├── backend/                    # FastAPI app, single-owner runtime, SQLite journal, benchmark CLI
│   ├── live.py                 # Live SUMO FastAPI factory (create_live_app)
│   ├── main.py                 # Core create_app factory, REST & WebSocket endpoints
│   ├── demo.py                 # Synthetic 8-agent replay app factory
│   ├── benchmark.py            # Matched-seed MANUAL vs AI_INJECTOR CLI runner
│   ├── runtime/                # Synchronous Runtime owner & synthetic replay scenario
│   └── storage/                # SQLite Journal persistence (runs, events, metric samples)
├── configs/                    # Configuration directory
├── data/
│   ├── networks/               # urban_district_v2 (.net.xml, .network.json, .metadata.json)
│   ├── fixtures/               # Synthetic validation fixtures
│   └── brain.sqlite3           # Local SQLite run & telemetry store
├── docs/                       # Architecture, contracts, problem statement, safety policy & screenshots
│   └── screenshots/            # Real browser screenshots of /simulation, /agents, /analytics
├── frontend/                   # React + TypeScript + Three.js web application
│   ├── public/                 # Static network_preview.json & metadata_preview.json
│   └── src/
│       ├── world/              # Member 1: 3D city, roads, vehicles, signals, coordinate utils
│       ├── simulation/         # Member 1: simClient, telemetryStore, simStatusStore
│       ├── controls/           # Member 1: BottomControlBar, CameraRig, ToolRail
│       ├── interactions/       # Member 1: InspectionPanel
│       ├── agents/             # Member 2: Operational Intelligence Centre UI & topology
│       ├── analytics/          # Member 2: Analytics components
│       ├── pages/              # SimulationPage.tsx, AgentsPage.tsx, AnalyticsPage.tsx
│       └── types/              # Shared TypeScript contracts
├── intelligence/               # Multi-agent logic, world model, forecasting, routing, safety
│   ├── agents/                 # Current JunctionAgent implementation
│   ├── analytics/              # Telemetry-derived Measurements & matched benchmark compare()
│   ├── coordinator/            # Network Coordinator arbitration, cooldowns & approvals
│   ├── forecasting/            # Approach sliding-window queue forecast & slowdown detector
│   ├── optimization/           # Bounded green extension, upstream metering & restoration
│   ├── routing/                # Legal lane-turn RouteEvaluator
│   ├── safety/                 # validate_envelope boundary checks
│   └── world_model/            # Graph-backed WorldModel & RoadReading state
├── scripts/                    # Helper scripts (run_sim_server.py, run_demo_scenarios.py)
├── shared/                     # Strict Pydantic contracts (network, simulation, intelligence) & enums
├── simulation/                 # Member 1: SimulatorEngine protocol, SUMO adapter & mock
│   ├── engine/sumo_engine.py   # SumoSimulatorEngine (TraCI)
│   ├── control/                # SafeSignalController
│   ├── incidents/              # IncidentManager
│   ├── traffic/                # DemandGenerator
│   ├── world/                  # District builder
│   └── adapters/               # MockSimulator
└── tests/                      # Regression suite (benchmarks, contracts, integration, intelligence, safety, simulation)
```

---

## Installation and Prerequisites

### Prerequisites
- **Python:** `3.11+`
- **Node.js & npm:** Node.js 18+ / 20+ with `npm`
- **Eclipse SUMO:** Required for live traffic simulation (`sumo.exe`, `netconvert.exe`, `traci`, `sumolib`)

### Setup (Windows PowerShell)

```powershell
# 1. Create and activate Python virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install backend & test dependencies (from pyproject.toml)
pip install -e ".[dev]"

# 3. Install TraCI & sumolib if not bundled with your SUMO Python tools
pip install traci sumolib

# 4. Install frontend dependencies (reproducible lockfile install)
cd frontend
npm ci
cd ..
```

### Environment Variables

Copy `.env.example` to `.env` if customizing ports or API origins:
- `SUMO_HOME` — Path to your Eclipse SUMO installation (defaults in `sumo_engine.py` to `C:\Program Files\SUMO` on Windows; ensure `%SUMO_HOME%\bin` is on `PATH`).
- `VITE_API_BASE` — Optional frontend override for the backend HTTP origin (default: `http://127.0.0.1:8000`).
- `BRAIN_API_HOST`, `BRAIN_API_PORT`, `BRAIN_SIMULATOR_ENGINE` — Optional local config template values in `.env.example`.

*(Cross-platform note: On Linux/macOS, activate `.venv/bin/activate`, install `sumo` via your system package manager, and export `SUMO_HOME` before running Uvicorn.)*

---

## Running the Application

Run a **single Uvicorn worker** because the backend owns one stateful simulator instance.

### 1. Live SUMO Backend + Frontend Development Server

```powershell
# Terminal 1 — Live SUMO FastAPI backend (port 8000)
.\.venv\Scripts\python.exe -m uvicorn backend.live:create_live_app --factory --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend Vite dev server (port 5173)
cd frontend
npm run dev -- --port 5173
```

Open **`http://localhost:5173/`**:
- **`/simulation`** — Interactive 3D Urban Simulation
- **`/agents`** — Operational Intelligence Centre
- **`/analytics`** — Performance Analytics Centre

### 2. Frontend Production Build

```powershell
cd frontend
npm run build
```

### 3. Explicitly Labelled Mock / Benchmark Execution

- **Matched Synthetic Benchmark CLI:**
  ```powershell
  .\.venv\Scripts\python.exe -m backend.benchmark --seeds 11 29 --warmup 20 --steps 100
  ```
- **Contract Mock / Synthetic Demo Servers (`backend.main:create_app`, `backend.demo:app`):**
  ```powershell
  .\.venv\Scripts\python.exe -m uvicorn backend.demo:app --host 127.0.0.1 --port 8000
  ```
  > **Known limitation:** `backend.main:create_app` and `backend.demo:app` do not register a `default_start` config factory. Clicking **Start Simulation** in the UI (`POST /api/v1/simulation/start` with an empty body) returns `422 Unprocessable Entity` unless a valid `SimulationConfig` JSON payload is posted via the API.

---

## Testing and Evaluation

### Verified Validation Commands

```powershell
# Python regression suite (43 tests total)
.\.venv\Scripts\python.exe -m pytest -v

# TypeScript type-checking
cd frontend
npx tsc --noEmit

# Frontend production build
npm run build
```

### Observed Test Results (Current Host — LEGION)
- **Python (`pytest -v`):** **41 passed, 2 failed**
  - **Passed (41):** All tests in `tests/benchmarks/`, `tests/contracts/`, `tests/integration/`, `tests/intelligence/`, and `tests/safety/`.
  - **Failed (2):** `tests/simulation/test_sumo_simulation.py` (`test_sumo_engine_spawning_movement_and_determinism` and `test_modes_commands_signal_transitions_and_incidents`) fail on this workstation because Windows Application Control blocks `sumo.exe` (`OSError: [WinError 4551]`).
- **TypeScript (`npx tsc --noEmit`):** **Passed** (`exit 0`).
- **Frontend Production Build (`npm run build`):** **Passed** (`vite v6.4.6`, 81 modules transformed, `dist/` built).

### Manual vs. AI Evaluation Methodology
`intelligence/analytics/benchmark.py` (`compare()`) runs paired `MANUAL` and `AI_INJECTOR` arms for each seed in `Experiment.seeds`, executes identical warm-up steps and `ScheduledIncident` schedules, verifies identical post-warm-up snapshot fingerprints, and records `throughput_veh_per_h`, queue distributions, `avg_waiting_time_s`, `unfinished_or_unconfirmed`, `applied_interventions`, and `safety_violations`.

---

## Screenshots

### Interactive 3D Simulation (`/simulation`)
*Member 1's finalized 52-segment 3D urban district rendered live via `backend.live:create_live_app` (`GET /api/v1/network` & `GET /api/v1/world-metadata` returning `200`).*

![Interactive 3D Simulation Page](docs/screenshots/simulation_page.png)

### Operational Intelligence Centre (`/agents`)
*Agent topology, KPI summary cards, and explainable decision/message inspection.*

![Operational Intelligence Centre](docs/screenshots/agents_page.png)

### Performance Analytics Centre (`/analytics`)
*Run selector, queue/speed trends, telemetry samples, and matched `MANUAL` vs. `AI_INJECTOR` comparison tables.*

![Performance Analytics Centre](docs/screenshots/analytics_page.png)

---

## Development Status and Roadmap

- **Implemented:** 3D urban district & assets, `SumoSimulatorEngine` & `SafeSignalController`, `IncidentManager`, `MockSimulator`, `WorldModel`, 8 `JunctionAgent`s, `Approach` linear queue forecasting & slowdown detector, `RouteEvaluator`, `validate_envelope`, `Coordinator`, FastAPI + WebSocket + SQLite backend, and all 3 frontend pages.
- **Verified:** All 41 non-SUMO Python tests, TypeScript check, Vite production build, live `/simulation` 3D rendering & UI controls (`backend.live`), and full `/simulation` + `/agents` + `/analytics` end-to-end flows on `MockSimulator`.
- **Environment-Blocked (LEGION):** Live `sumo.exe` / `netconvert.exe` execution (`WinError 4551` WDAC policy block).
- **Upcoming:** Refactor `intelligence/` into the **8 network-wide specialized agents** (decoupled from junction count), add **trained predictive ML** models for forecasting & incident detection, and complete **full live SUMO benchmark validation** on an allowlisted host.

---

## Safety and Limitations

- **Simulation-Only Deployment:** BRAIN is a research and hackathon simulation system and is **not** certified or connected to real-world traffic signal hardware.
- **Legal Route & Signal Invariants:** All reroutes must pass `NetworkDefinition.validate_route` (connected lane transitions, vehicle class permissions, positive `observed_lanes` evidence). Signal timings are clamped to `[min_green_s, max_green_s]` with engine-owned yellow and all-red clearance phases.
- **Human-in-the-Loop Authorization:** `emergency_priority` and emergency vehicle reroutes require `AuthorizationStatus.HUMAN_APPROVED` and are revalidated before execution.
- **Command Acknowledgement Lifecycle:** Commands distinguish `ACCEPTED`, `SCHEDULED`, `APPLIED`, `REJECTED`, `EXPIRED`, `CANCELLED`, and `FAILED`.
- **Synthetic vs. Real Telemetry:** `TrafficSnapshot.is_mock` explicitly tags synthetic data; mock runs must never be presented as live SUMO results.

---

## Team and Contribution

**Team CudaCores** — Two-member modular architecture with strict ownership boundaries (see `AGENTS.md` and `CONTRIBUTING.md`):

- **Member 1 (LOQ):** Simulation engine (`simulation/`), 3D urban district (`frontend/src/world/`), simulation client/stores (`frontend/src/simulation/`), camera/tool controls (`frontend/src/controls/`), inspector (`frontend/src/interactions/`), `SimulationPage.tsx`, and `tests/simulation/`.
- **Member 2 (LEGION):** Multi-agent intelligence (`intelligence/`), shared contracts (`shared/`), backend API & persistence (`backend/`), Agent Intelligence & Analytics UI (`frontend/src/agents/`, `frontend/src/analytics/`), and contract/intelligence/safety/integration/benchmark tests.

---

## License and Acknowledgements

- **Repository License:** No `LICENSE` file is currently included in the repository root; usage is governed by the COMPUTE 50 hackathon project repository terms.
- **Acknowledgements & Attributions (`docs/ASSET_LICENSES.md`):**
  - **Eclipse SUMO** (`EPL-2.0`) — Traffic simulation engine & TraCI.
  - **FastAPI**, **Pydantic**, **Uvicorn**, **NetworkX**, **NumPy**, **pytest**.
  - **React**, **TypeScript**, **Vite**, **Three.js**, **React Three Fiber**, **ReactFlow**, **Recharts**, **Tailwind CSS**.
  - External 3D asset source references recorded in `docs/ASSET_LICENSES.md` (Kenney, Poly Haven, Quaternius — CC0).
