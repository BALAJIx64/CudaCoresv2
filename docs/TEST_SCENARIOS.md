# Brain V2 — Test Scenarios & Benchmark Protocol

1. **Contract & Safety Tests (`tests/contracts/`, `tests/safety/`):**
   - Invalid IDs, prohibited turns, invalid routes, command status transitions, duplicate command IDs, stale snapshots/commands, `MANUAL` vs `AI_INJECTOR` boundaries, `IncidentGroundTruth` vs `AgentObservation` separation.
2. **Matched Baseline Comparison (`tests/benchmarks/`):**
   - Compare `MANUAL` vs `AI_INJECTOR` on identical `NetworkDefinition`, random seed, demand profile, incident schedule, and duration.
   - All reported metrics must come from actual simulation execution; synthetic/mock runs are explicitly flagged `is_mock=True`.
