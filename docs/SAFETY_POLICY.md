# Brain V2 — Safety & Mode Policy

1. **Mode Isolation:**
   - `MANUAL`: Brain may observe only; any AI `SimulatorCommand` submitted in `MANUAL` mode or with a mismatched `mode_epoch` is rejected.
   - `AI_INJECTOR`: Brain may issue validated commands.
2. **Ownership Transfer:**
   - Switching `AI_INJECTOR` -> `MANUAL` increments `mode_epoch`, invalidates all pending automatic interventions, and restores the configured manual signal policy via safe signal transitions without resetting the simulation or despawning vehicles.
3. **Safety Validation:**
   - All commands must pass legal movement, min/max green, phase transition validity, staleness (`expected_state_sequence`, `expires_at_s`), and spillback checks.
   - High-impact interventions requiring human approval must be revalidated against the latest `TrafficSnapshot` immediately before execution.
   - Manual emergency override remains available at all times.
