# Contributing to Brain

Brain is developed by a two-member team (**LEGION** and **LOQ**) for **COMPUTE 50 Round 2**.

## Active Branches

- **`main`** — Stable integration branch.
- **`feature/intelligence`** (LEGION) — Shared contracts, world model, 8 junction agents, coordinator, safety, backend APIs, Agent Intelligence Centre, Performance Analytics.
- **`feature/simulation`** (LOQ) — Traffic simulation engine, 3D urban district, autonomous vehicles, incidents, 3D rendering, World Simulator UI, telemetry, command execution.

Historical branches (`archive/pre-pivot`, `feature/perception`, `feature/frontend`) are preserved for reference only and must not be used for new development.

## Workflow

1. **Work on your assigned branch:** Develop on `feature/simulation` or `feature/intelligence`.
2. **Agree on shared contracts first:** Changes to `shared/contracts/`, `shared/events/`, or `docs/API_SPEC.md` must be agreed upon before implementation.
3. **Integrate via reviewed pull requests:** Merge into `main` through reviewed PRs and synchronize with `main` regularly.
4. **Protect `main` and history:** Never force-push or rewrite published history.
5. **Clean commits:** Never commit secrets, `.env` files, virtual environments, `node_modules`, build outputs, or large generated artifacts.
