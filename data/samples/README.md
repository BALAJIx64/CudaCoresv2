# Contract fixtures

Label these fixtures as mock data wherever they appear in the UI. The perception,
scenario, state and green-duration command reproduce the examples in
`docs/API_CONTRACT.md`. The sample state intentionally describes a subset of the
network and labels the phase by its example ID. `topology.json` lists all four
junctions and 24 directed logical edges. Signal options from live SUMO runs
will contain the exported phase mappings.

`metrics.json` repeats the mock state metrics. `comparison.json` uses null
measurements and marks the runs as incomparable. `websocket.json` contains
one envelope per message type in sequence order.

## Bootstrap conventions

- Run modes are `baseline` and `ai`. The health endpoint is `/api/health`.
- Incident states are `scheduled`, `active`, and `cleared`. Simulation time,
  incident boundaries and command durations use whole seconds. Video timestamps
  and observation windows may use fractional seconds.
- The WebSocket route from the spec is `/ws/runs/{id}`. Status payloads contain
  `status` and may repeat the envelope's `run_id`. Sequence ordering is enforced
  by the eventual stream producer and consumer.
- Keep unresolved measurements as null. The state fixture demonstrates known
  sample values and deliberately omits network objects the example does not cover.
- Optional reroutes include `vehicle_ids` and a contiguous list of `edge_ids`.
  The simulator owns route suitability, support and command acceptance.
  The sample command result represents scheduling.
- During SUMO integration, Member 2 and Member 4 must agree how to expose
  transient internal lane positions through `VehicleState.edge_id`. The shared
  field currently accepts a logical edge identifier or null.
