# Brain

**Intelligent Multi-Agent Traffic Management and Road Safety System**

Brain is an intelligent, collaborative, adaptive, and explainable multi-agent traffic management system built for **COMPUTE 50 Round 2 (Problem Statement 2)**.

## Direction

Brain operates inside a **fully autonomous, synthetic 3D urban traffic environment** (~1.5 km x 1.5 km provisional district with eight agent-managed junctions). The simulation is the testing environment; the multi-agent intelligence system is the core product. CCTV and computer vision are excluded from the current scope (deferred only as a potential future extension).

## Team Structure (2 Members)

- **LEGION (Person 2)** — Shared contracts, world model, eight junction agents, network coordinator, safety validation, backend APIs, Agent Intelligence Centre, Performance Analytics, and integration.
- **LOQ (Person 1)** — Traffic simulation engine, 3D urban district, autonomous vehicles, interactive incidents, 3D rendering, World Simulator frontend, telemetry, and command execution.

## Application Interfaces

1. **Interactive 3D Simulation Environment** (`/simulation`)
2. **Brain Intelligence and Decision Centre** (`/agents`)
3. **Performance Analytics** (`/analytics`)

## Current Status

Architecture and shared executable contracts initialized (`v2.0.0`). Traffic engine selection (SUMO vs. alternative) remains provisional pending authorized runtime verification.

See `docs/PROBLEM_STATEMENT.md`, `docs/PROJECT_DIRECTION.md`, `docs/ARCHITECTURE.md`, and `docs/INTEGRATION_CONTRACT.md`.
