# Brain V2 — Project Direction

## 1. Confirmed Project Requirements

### 1.1 Vision & Scope
- **Product:** Brain — Intelligent Multi-Agent Traffic Management and Road Safety System.
- **Paradigm:** Simulation-first. Brain operates inside a fully autonomous, synthetic 3D urban traffic environment. The simulation is the testing environment; the multi-agent intelligence system is the core product.
- **Deferred Extension:** CCTV and computer vision are excluded from the active scope and recorded only as a potential future extension.

### 1.2 Provisional District & Autonomous Vehicles
- Fictional ~1.5 km x 1.5 km urban district (provisional, subject to performance benchmarking).
- **Exactly 8 agent-managed junctions** within ~12–16 total intersections (including passive intersections).
- Irregular, non-grid road geometry: straight and curved roads, one-way and two-way, single-lane and multi-lane, T-junctions, four-way intersections, roundabouts, residential/commercial/industrial zones, hospitals, police stations, and entry/exit gateways.
- Target 150–300 active vehicles (configurable): `car`, `bus`, `lorry`, `police`, `ambulance`.
- Normal vehicle navigation operates independently of Brain.

### 1.3 Operational Modes
- **`MANUAL`:** Operator-configured fixed signal plans; normal simulator routing; Brain may observe only and cannot issue traffic-management interventions.
- **`AI_INJECTOR`:** 8 junction agents assess traffic, communicate, and coordinate with the network coordinator; Brain proposes legal reroutes, safe signal timing adjustments, and emergency priority subject to safety validation and authorization.
- Mode switches must not reset the simulation, despawn vehicles, or fabricate improvements.

### 1.4 Three Principal Interfaces
1. **Interactive 3D Simulation Environment** (`/simulation`)
2. **Brain Intelligence and Decision Centre** (`/agents`)
3. **Performance Analytics** (`/analytics`)

---

## 2. Unresolved Technical Decisions

1. **Traffic Simulation Engine:** Eclipse SUMO (TraCI / `libsumo`) is preferred, **but provisional** because `sumo.exe` and `netconvert.exe` were previously blocked on LEGION by Windows Application Control (`WinError 4551`). Selection is gated on verified execution on an authorized machine (e.g., LOQ or allowlisted environment).
2. **External Reference & Asset Evaluation:** Remote evaluation of candidate repositories (`eclipse-sumo/sumo`, `TheAndreyZakharov/UrbanFlow-AI`, `sidewalklabs/sumo-web3d`, `jeroenvanriel/traffic-viz`) and 3D asset packs (Kenney, Poly Haven, Quaternius) is pending offline/TLS resolution.
3. **Database Schema & Benchmark Scenarios:** Final SQLite persistence tables and benchmark seed parameters will be finalized during backend and simulation implementation.
