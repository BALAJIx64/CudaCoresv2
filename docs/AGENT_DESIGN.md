# Brain V2 — Specialized Multi-Agent Design

BRAIN implements **eight specialized, network-wide logical agents** (`intelligence/agents/`), independent of junction count:

1. **Perception Agent (`perception_agent`)** — Normalizes `TrafficSnapshot` into temporal `WorldModel` observations, interval arrivals/departures, rolling 30 s rates, and per-junction state (covering both managed and passive junctions).
2. **Incident Agent (`incident_agent`)** — Evaluates observable speed deficits, queue growth, low discharge, occupancy, waiting imbalance, and road closures while distinguishing normal red-signal queues (`normal` → `emerging_abnormality` → `persistent_disruption` → `active_intervention` → `recovery` → `resolved`). Never consumes `IncidentGroundTruth.cause_label`.
3. **Prediction Agent (`prediction_agent`)** — Computes 10 s, 30 s, and 60 s queue, storage, travel-time, and spillback forecasts using linear regression blended with arrival/departure conservation, tracking MAE/RMSE against persistence baselines (`PredictorProtocol` ready for future trained ML models).
4. **Signal Agent (`signal_agent`)** — Proposes bounded green extensions, upstream metering, and signal restorations across signalized managed junctions without touching passive junctions or simulator phase transitions.
5. **Routing Agent (`routing_agent`)** — Evaluates legal lane-turn alternatives via `RouteEvaluator` with storage-penalized travel costs, capacity reservations, and reroute cooldowns.
6. **Emergency Agent (`emergency_agent`)** — Plans approval-gated priority corridors and emergency reroutes for active `ambulance` and `police` vehicles.
7. **Safety Agent (`safety_agent`)** — Fail-closed deterministic validation of mode, epoch, freshness, expiry, route legality, lane availability, residual storage, signal bounds, cooldowns, and human approval.
8. **Coordinator Agent (`coordinator_agent`)** — Arbitrates proposals, resolves resource conflicts, manages structured inter-agent messages, submits validated `SimulatorCommand`s, tracks acknowledgements, and measures 10 s post-command outcomes.

## Explainability

Every `DecisionRecord` captures observation evidence, multi-horizon forecasts, candidate alternatives, evaluation scores, rejected alternatives with reasons, safety checks, authorization status, command reference, and measured outcome. No hidden LLM chain-of-thought.
