# Brain — Coding Agent Rules

Read `README.md`, `CONTRIBUTING.md`, `docs/PROBLEM_STATEMENT.md`, and `docs/PROJECT_DIRECTION.md` before making changes.

## Team Structure

- **LEGION** — Project lead, intelligence, backend, and integration.
- **LOQ** — 3D environment, traffic simulation, and frontend.

## Mandatory Engineering Principles

1. **No legacy architecture assumptions:** Do not reintroduce or reference the abandoned CCTV, YOLO, ByteTrack, camera calibration, or fixed A–B–C–D four-junction architecture.
2. **No fabricated metrics:** All performance analytics and comparisons must come from actual simulation execution. Never invent favorable numbers.
3. **No hardcoded incident responses:** Agent assessments, coordination, and interventions must emerge from actual world-model telemetry and algorithmic evaluation, never scripted to specific incident IDs or scenarios.
4. **No decorative simulation presented as actual traffic behaviour:** Traffic flow, queues, and congestion must emerge from autonomous vehicle simulation, not predefined congestion matrices or decorative animations.
5. **No unsafe or unauthorized interventions:** Every proposed intervention must be validated against safety regulations, legal road movements, and operational constraints, distinguishing autonomous actions from those requiring human approval.
6. **No architectural decisions without justification:** Do not introduce frameworks, engines, or dependencies without documented technical justification and team agreement.
7. **Actual execution and validation required:** Verify implemented behaviour against actual running code and tests before claiming completion.
8. **Git discipline:** Work on feature branches, never force-push or rewrite published history, and never commit secrets, virtual environments, or large generated artifacts.
