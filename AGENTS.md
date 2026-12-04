# TrafficGrid AI coding agent rules

Read CONTRIBUTING.md and its mandatory documentation before editing. Verify the current branch and inspect existing work. Use the shared contracts and fixtures.

| Member | Assigned branch | Owned paths |
| --- | --- | --- |
| 1 | `feature/perception` | `backend/perception/`, `models/perception/`, `tests/perception/` |
| 2 | `feature/simulation` | `backend/simulation/`, `tests/simulation/` |
| 3 | `feature/frontend` | `frontend/` |
| 4 | `feature/intelligence` | `backend/agents/`, `backend/analytics/`, `backend/api/`, `backend/core/`, `backend/contracts/`, `backend/main.py`, `backend/requirements.txt`, root files, `data/samples/`, `docs/`, `tests/integration/`, `scripts/` |

Edit only assigned paths. Coordinate changes needed in another subsystem with its owner and stop that portion of the work. Members 1, 2 and 3 must not modify shared files, contracts, topology, API specifications, entry points or integration fixtures. Member 4 coordinates contract changes with affected owners, updates fixtures and documentation, validates them, and communicates the version to the team.

Follow CONTRIBUTING.md for dependency management, reviews, tests and Git workflow. Report inconsistencies to Member 4. Request approval before changing protected files, committing or pushing. Never commit directly to main, modify remotes, force-push, rewrite published history, or merge a pull request without authorization.
