# Contributing to Brain

Brain is developed by a two-member team (**LEGION** and **LOQ**) for **COMPUTE 50 Round 2**.

## Team Roles

- **LEGION** — Project lead, intelligence, backend, and integration.
- **LOQ** — 3D environment, traffic simulation, and frontend.

*(Final module and directory boundaries will be confirmed once technology selection is complete.)*

## Git Workflow

1. **Work on feature branches:** Create a descriptive feature branch from `main` for new work (e.g., `feature/<topic>`).
2. **Coordinate before integrating:** Coordinate shared contract, interface, and architectural changes between LEGION and LOQ before merging into `main`.
3. **Protect `main`:** Do not force-push, rewrite published history, or commit directly to `main` during normal development without explicit project-lead authorization.
4. **Clean commits:** Never commit secrets, `.env` files, virtual environments, `node_modules`, build outputs, or large generated datasets.
