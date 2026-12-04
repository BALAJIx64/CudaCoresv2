# Brain V2 — Integration Contract

- **Schema Version:** `2.0.0` (`shared/contracts/`).
- **Authoritative Graph:** `NetworkDefinition` defines a directed, lane-aware road graph (`junctions`, `roads`, `lanes`, `permitted_turns`, `signal_groups`, `signal_phases`, `valid_phase_transitions`, `entry_gateways`, `exit_gateways`). Matrices are derived views only.
- **Truth vs. Observation Separation:** `IncidentGroundTruth` (including `cause_label`) is private to simulation and benchmark evaluation. `AgentObservation` forbids privileged cause labels.
- **Command Lifecycle:** `SimulatorCommand` carries `command_id`, `run_id`, `mode_epoch`, `expected_state_sequence`, `expires_at_s`, and `authorization_status`.
- **Execution Acknowledgements:** `CommandAcknowledgement` strictly separates `received`, `accepted`, `scheduled` from `applied`, `failed`, `expired`, `cancelled`, `rejected`. An accepted command is never reported as applied until confirmed by the simulator.
