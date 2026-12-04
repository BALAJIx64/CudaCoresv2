# TrafficGrid AI repository instructions

Read [MASTER_PROMPT.md](docs/MASTER_PROMPT.md), [API_CONTRACT.md](docs/API_CONTRACT.md),
[GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md), and the matching member prompt before editing.

| Member | Branch | Owned paths |
| --- | --- | --- |
| 1 | `feature/perception` | `backend/perception/` |
| 2 | `feature/simulation` | `backend/simulation/` |
| 3 | `feature/frontend` | `frontend/` |
| 4 | `feature/intelligence` | `backend/agents/`, `backend/api/`, `backend/core/`, `backend/contracts/`, `backend/analytics/`, `backend/main.py`, integration dependencies, root files, shared fixtures and integration tests |

Coordinate shared contract changes with Member 4. Use shared fixtures during independent
development and keep module-specific dependencies in the owning module. Member 4 reviews
pull requests and merges to `main`.
