# Brain V2 — API & WebSocket Specification

## REST (`/api/v1`)
- `GET /api/v1/health` — Service health and active engine mode.
- `GET /api/v1/capabilities` — Simulator `EngineCapabilities` discovery.
- `GET /api/v1/network` — `NetworkDefinition`.
- `POST /api/v1/simulation/{start|pause|resume|stop|reset}` — Lifecycle controls.
- `POST /api/v1/simulation/mode` — Switch `MANUAL` / `AI_INJECTOR`.
- `PUT /api/v1/simulation/signal-plan` — Configure manual signal plan.
- `GET /api/v1/vehicles`, `GET /api/v1/roads`, `GET /api/v1/junctions` — Inspection.
- `POST /api/v1/incidents`, `DELETE /api/v1/incidents/{incident_id}` — Incident creation & clearance.
- `GET /api/v1/agents`, `GET /api/v1/agents/messages`, `GET /api/v1/decisions` — Intelligence inspection.
- `POST /api/v1/decisions/{decision_id}/authorize` — Human approval/rejection.
- `GET /api/v1/commands/{command_id}` — `CommandAcknowledgement` status.
- `GET /api/v1/metrics`, `GET /api/v1/comparisons` — Metrics & matched baseline comparisons.

## WebSocket (`/ws/v1`)
- `/ws/v1/telemetry` — Live `TrafficSnapshot` stream (5–10 Hz target).
- `/ws/v1/events` — `AgentMessage`, `DecisionRecord`, `CommandAcknowledgement`, and mode/incident events.
