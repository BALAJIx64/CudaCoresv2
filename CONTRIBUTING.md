# Contributing to Brain

## Active Branches

- **`main`** — Stable integration branch.
- **`feature/brain-intelligence`** — Backend architecture, shared world model, road graph and dynamic matrices, multi-agent framework, communication, incident detection, congestion prediction, safety validation, routing, coordination, human authorization, decision explanations, APIs, and performance evaluation.
- **`feature/brain-simulation`** — Autonomous traffic simulation engine, predefined urban road network, vehicle spawning and lifecycle, navigation and driving behaviour, traffic rules, accident/breakdown simulation, emergency vehicles, telemetry, 3D environment/rendering, simulation UI, agent decision dashboard, and performance analytics frontend.

Historical branches (`archive/pre-pivot`, `feature/perception`, `feature/simulation`, `feature/frontend`, `feature/intelligence`) are preserved for reference only and must not be used for new development.

## Workflow

1. **Work on your assigned branch:** Develop on `feature/brain-intelligence` or `feature/brain-simulation`. Do not create ad-hoc branches or merge obsolete branches into active work.
2. **Agree on shared contracts first:** Shared API contracts, telemetry schemas, and cross-branch interfaces must be agreed upon before implementation.
3. **Coordinate cross-branch changes:** Coordinate any changes affecting the other branch before integrating.
4. **Integrate via reviewed pull requests:** Merge changes into `main` through reviewed pull requests, and synchronize your branch with `main` regularly.
5. **Protect `main` and history:** Never force-push or perform destructive history changes.
6. **Clean commits:** Never commit secrets, `.env` files, virtual environments, `node_modules`, build outputs, or large generated datasets.
