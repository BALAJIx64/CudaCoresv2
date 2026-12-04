# Brain — Coding Agent Rules

Read `README.md`, `CONTRIBUTING.md`, `docs/PROBLEM_STATEMENT.md`, and `docs/PROJECT_DIRECTION.md` before making changes.

## Team Structure & Ownership

- **LEGION (Person 2):** `shared/`, `intelligence/`, `backend/`, `frontend/src/agents/`, `frontend/src/analytics/`, `tests/contracts/`, `tests/intelligence/`, `tests/safety/`, `tests/integration/`, `tests/benchmarks/`.
- **LOQ (Person 1):** `simulation/`, `frontend/src/world/`, `frontend/src/simulation/`, `frontend/src/interactions/`, `frontend/src/controls/`, `frontend/public/assets/`, `tests/simulation/`.
- Shared infrastructure (`docs/`, `pyproject.toml`, `frontend/src/types/`, `frontend/src/services/`, `frontend/src/layouts/`) requires cross-member coordination before modification.

## Mandatory Engineering Principles

1. **No legacy architecture assumptions:** Do not reintroduce CCTV, YOLO, ByteTrack, camera calibration, or the legacy A–B–C–D four-junction grid.
2. **No fabricated metrics:** All performance analytics and comparisons must come from actual simulation execution. Never present fixture or mock outputs as real simulation results.
3. **No hardcoded incident responses:** Agent assessments, coordination, and interventions must emerge from actual world-model telemetry and algorithmic evaluation.
4. **No decorative simulation presented as actual traffic behaviour:** Traffic flow, queues, and congestion must emerge from autonomous vehicle simulation.
5. **Simulator ownership invariant:** The simulator is the sole authoritative writer of traffic state. APIs, agents, and UI components must never mutate simulator state directly.
6. **Real command acknowledgements:** Distinguish `accepted`/`scheduled` from `applied`/`failed`. Never report an accepted command as executed until confirmed.
7. **Safety and authorization:** Validate every intervention against safety rules, legal road movements, and `MANUAL` vs `AI_INJECTOR` mode boundaries; revalidate approval-gated actions before execution.
8. **Actual execution and validation required:** Verify implemented behaviour against actual running code and tests before claiming completion.

## Git & Branching Rules

- `main` is the stable integration branch.
- Active development happens on `feature/simulation` (LOQ) and `feature/intelligence` (LEGION).
- `archive/pre-pivot` is preserved for historical reference only and must not be used for new development.
- Integrate via reviewed pull requests, synchronize with `main` regularly, and never force-push or rewrite published history.
- Never commit secrets, `.env` files, virtual environments, `node_modules`, or large generated artifacts.
