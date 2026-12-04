# Brain V2 — System Architecture

## 1. Layered Architecture

1. **Simulation Layer (`simulation/` — LOQ):**
   - Owns the 3D urban road network, autonomous vehicle spawning/navigation, traffic rules, signals, and interactive/randomized incidents.
   - Implements the engine-neutral `SimulatorEngine` Protocol (`simulation/interface.py`) so the rest of Brain is decoupled from TraCI/engine specifics.
   - **Single-Owner Invariant:** Only the simulator writes traffic state.

2. **Shared Integration Contracts (`shared/` — LEGION, agreed with LOQ):**
   - Versioned Pydantic v2 schemas (`NetworkDefinition`, `TrafficSnapshot`, `VehicleState`, `IncidentGroundTruth`, `AgentObservation`, `AgentMessage`, `InterventionProposal`, `SimulatorCommand`, `CommandAcknowledgement`, `DecisionRecord`, `MetricsSnapshot`).
   - Explicit units (`m`, `m/s`, `m/s^2`, `s`, `deg`, `veh/h`) and strict `extra="forbid"` validation.

3. **Multi-Agent Intelligence Layer (`intelligence/` — LEGION):**
   - **World Model (`world_model/`):** Maintains directed lane-aware road graph and derived traffic matrices from `TrafficSnapshot` telemetry.
   - **8 Logical Junction Agents (`agents/`):** Local assessment, anomaly detection, congestion forecasting, candidate generation, and peer messaging.
   - **Network Coordinator (`coordinator/`):** Conflict resolution, downstream impact evaluation, route/signal optimization, safety validation (`safety/`), human approval gating, and explainable `DecisionRecord` generation.

4. **Backend Runtime & API (`backend/` — LEGION):**
   - FastAPI REST + WebSocket server (`backend/main.py`), single-owner simulation runner (`runtime/`), SQLite persistence (`storage/`).

5. **Frontend Application (`frontend/` — LOQ + LEGION):**
   - React + TypeScript + Vite + Tailwind + Three.js/R3F + Recharts + React Flow.
   - Three routes: `/simulation` (LOQ), `/agents` (LEGION), `/analytics` (LEGION).

## 2. Timing & Decoupling Targets (Configurable)

- **Simulator step:** 0.1–0.2 simulation seconds.
- **Visual state publishing:** 5–10 updates per second (frontend interpolates between authoritative snapshots).
- **Agent evaluation:** ~2–5 simulation seconds (plus event-driven evaluation on safety-critical events).
- Agent decisions are strictly decoupled from browser rendering frame rate.
