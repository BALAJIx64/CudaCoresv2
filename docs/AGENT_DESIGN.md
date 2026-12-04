# Brain V2 — Agent Design

- **Eight Logical Junction Agents:** One per managed junction, dynamically bound to `NetworkDefinition` managed junction IDs.
- **Cycle:** `TrafficSnapshot` -> World Model update -> Local `AgentObservation` -> Anomaly detection & congestion forecast -> `AgentMessage` exchange with neighbors -> `InterventionProposal` -> Network Coordinator conflict/spillback evaluation -> Safety validation -> Authorization -> `SimulatorCommand` -> `CommandAcknowledgement` -> `DecisionRecord`.
- **Explainability:** Every `DecisionRecord` captures observation evidence, forecasts, candidate alternatives, evaluation scores, rejected alternatives with reasons, safety checks, authorization status, command reference, and actual outcome. No hidden LLM chain-of-thought.
