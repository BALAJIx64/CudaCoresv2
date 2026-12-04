# Shared contract v1 — freeze before branching
All JSON uses snake_case, seconds, metres, vehicles/minute, nonnegative counts. IDs are case-sensitive. Missing measurements are null, never fabricated zero. Python modules import shared Pydantic models from backend.contracts; frontend mirrors types. M4 owns schemas. Examples are fixtures, not results.

## Topology
A=(0,200), B=(200,200), C=(0,0), D=(200,0), coordinates metres, y up. Bidirectional internal edge IDs A_B,B_A,A_C,C_A,B_D,D_B,C_D,D_C. Each junction has two external arms named by compass direction: A N/W, B N/E, C S/W, D S/E. External node IDs e.g. A_N; directed edge IDs A_N_A and A_A_N. Movement ID = incoming edge + ':' + outgoing edge, e.g. A_W_A:A_B. No U-turns in MVP. SUMO actual lane/phase mapping belongs to M2 and must be exported; never assume phase indices. A signal plan must meter all permitted movements feeding A_B, subject to phase constraints. Alternative route A_C,C_D,D_B only if destination and capacity permit. Blockage example on B_B_N (northbound exit), partial capacity reduction; M2 documents mechanism and actual effect.

## Perception boundary
`backend.perception.pipeline.analyze_video(video_path: str, junction_id: str, config: dict) -> dict` synchronous; config includes optional directional line definitions and mapping to approach IDs. Output:
```json
{"junction_id":"B","source":"recorded_video","duration_s":60,"observations":[{"timestamp_s":60,"window_s":60,"vehicle_count":45,"stationary_vehicles":20,"incoming_vehicles_per_min":30,"outgoing_vehicles_per_min":15,"directional_flows":[{"edge_id":"A_B","vehicles_per_min":12}],"incident_suspected":true,"incident_reason":"persistent stationary tracks"}],"annotated_video_path":null,"warnings":[]}
```
Directional flows may be empty if mapping unavailable; no automatic inference of network connectivity. Vehicle count = visible tracked vehicles at window end; flow = crossings/window duration × 60. Report confidence limitations in warnings. Paths are local, not URLs. M4 converts observations to scenario demand; no direct CV-to-TraCI coupling.

## Scenario and simulator boundary
`backend.simulation.controller.SimulationController` methods: `start(config: dict)->dict`, `step()->dict` (one simulated second), `get_state()->dict`, `apply_command(command: dict)->dict`, `close()->None`. All called from one owning worker/thread by M4. start resets prior run. step returns state. pause/resume managed by orchestrator stopping/resuming step calls. No autonomous AI inside simulator.
Scenario config example:
```json
{"scenario_id":"incident_b","mode":"ai","seed":42,"duration_s":300,"demand":[{"origin_edge":"A_W_A","destination_edge":"B_B_N","vehicles_per_min":20}],"incidents":[{"incident_id":"inc_b","edge_id":"B_B_N","start_s":60,"end_s":180,"capacity_factor":0.5}]}
```
M2 supplies default demand for all arms and valid routes, plus scenario fixtures. Capacity factor is intended relative capacity; report implemented approximation. Fixed baseline uses same incident schedule and demand.
State example (arrays contain all applicable objects in real runs):
```json
{"run_id":"run1","simulation_time_s":120,"status":"running","mode":"ai","junctions":[{"junction_id":"A","x":0,"y":200,"queue_length":12,"signal_phase_id":"A:p0","incoming_flow_per_min":20,"outgoing_flow_per_min":15}],"edges":[{"edge_id":"A_B","from_node":"A","to_node":"B","queue_length":8,"vehicle_count":14,"storage_capacity_vehicles":30,"incoming_flow_per_min":20,"outgoing_flow_per_min":15,"incident_active":false}],"vehicles":[{"vehicle_id":"v1","x":80,"y":200,"edge_id":"A_B","speed_mps":5}],"incidents":[{"incident_id":"inc_b","edge_id":"B_B_N","junction_id":"B","status":"active"}],"signal_options":[{"junction_id":"A","phase_id":"A:p0","movement_ids":["A_W_A:A_B"],"min_green_s":10,"max_green_s":45,"current_green_s":30}],"metrics":{"active_vehicles":14,"completed_trips":10,"total_waiting_vehicle_s":240,"max_queue_vehicles":12,"departed_vehicles":24,"pending_departures":0}}
```
Flow rolling window 60 s or elapsed time if shorter. Queue = halted vehicles (SUMO halting definition). Total waiting vehicle-seconds accumulates halted vehicle count each step; max queue is network maximum single-edge queue to date. Signal options expose controllable green phases only. M2 handles safe yellow/all-red transitions and rejects invalid commands independently of M4 safety checks.
Command example:
```json
{"command_id":"cmd1","type":"set_green_duration","junction_id":"A","phase_id":"A:p0","duration_s":15,"reason":"Reduce inflow to B"}
```
Apply duration to next applicable green phase; do not truncate clearance. Return {"command_id":"cmd1","status":"accepted","reason":"scheduled"}; statuses accepted/rejected. Optional reroute command type `reroute` with vehicle_ids and edge_ids; reject if unsupported or invalid. Accepted is not proof of execution; report applied signal state separately.

## Intelligence boundary
`backend.agents.coordinator.decide(state: dict) -> dict` returns `{"proposals":[],"events":[]}`; proposals contain `decision_id`, `command`, `requires_approval`, `reason`, `status` (proposed/pending/approved/rejected/applied/failed). Agent events contain `agent_id`, `message`, `simulation_time_s`, `event_id`. Safety checks current phase options, bounds, downstream storage, stale decisions and cooldown. Revalidate approvals against current state. Baseline never applies AI commands.

## HTTP and WebSocket
Base http://localhost:8000/api; frontend http://localhost:5173. JSON responses; errors FastAPI detail. GET /health → {"status":"ok"}; GET /scenarios → array of scenario configs; POST /runs with scenario_id, mode, seed → {run_id,status}; POST /runs/{id}/pause, /resume, /stop → {run_id,status}; GET /runs/{id}/state → state; GET /runs/{id}/events → event array; GET /runs/{id}/decisions → proposal array; POST /runs/{id}/decisions/{decision_id} with {"approve":true} → updated proposal; GET /runs/{id}/metrics → metrics; GET /comparison?baseline_id=...&ai_id=... → {baseline:metrics,ai:metrics,comparable:boolean,warnings:[]}; GET /perception → array of perception outputs with optional annotated_video_url (served local file, not arbitrary paths). Preprocess video by CLI for MVP; upload optional. One active simulation at a time; preserve finished run results. WS /ws/runs/{id} envelope {"type":"state|event|decision|metrics|status","run_id":"run1","sequence":1,"payload":{}}. Sequence increases per run; reconnect fetch REST snapshot. Status values idle/running/paused/completed/stopped/error. UI must label mock data and recorded footage explicitly. M4 provides fixtures in data/samples before branches start.
