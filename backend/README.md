# Running the Brain intelligence service

From the repository root, use the project's Python 3.11 environment. The service owns one simulator instance. Run a single Uvicorn worker.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.demo:app --port 8000
```

The demo serves a **synthetic eight-agent telemetry replay** with one congested approach. On a host authorized to run the frontend, start `npm run dev` in `frontend`, open `/agents`, start a run, and enable AI Injector. Select a junction to see its inputs and forecasts. Expand a decision to inspect both the submitted command and the acknowledgement. The replay has fixed traffic measurements. Acknowledged commands exercise the simulator interface and have no physical effect on this replay.

`backend.main:app` runs the foundation contract mock. On an authorized host with LOQ's integrated SUMO adapter, district assets, SUMO and TraCI installed, the corresponding entry point is `python -m uvicorn backend.live:create_live_app --factory`. Both dashboards use port 8000 by default. Set `VITE_API_BASE` to change the API origin. Use the same simulation owner for all clients.

## Integration inputs

The runtime accepts any `SimulatorEngine`. It discovers the network from its run configuration and verifies run, network, schema and provenance on incoming frames. A real run requires eight managed junctions. Elapsed simulation time drives decisions, forecasts, expiry and cooldowns. Wall-clock receipt time is reported separately. An engine that caches the pre-switch snapshot may confirm the mode epoch on the next step.

The optional `observed_lanes(snapshot)` adapter supplies current public lane availability as a mapping from lane ID to boolean. Omitted IDs are unknown. The shared v2.0.0 `RoadState.observable` field establishes measurement coverage only. The safety gate needs positive availability evidence before sending traffic onto a lane. Keep incident cause labels inside simulation and benchmark evaluation.

## Quantities and limitations

- Road storage and residual capacity are in vehicles. Residual storage is the smaller of observed free storage from occupancy and capacity minus visible active vehicles, floored at zero. Directed adjacency counts parallel roads. Routing follows individual legal lane turns, including vehicle-class permissions.
- The speed-deficit index is `max(0, 1 - observed speed / speed limit)`. Road travel time is length divided by observed speed bounded between 0.5 m/s and the speed limit. The route cost applies storage-load and disruption penalties to those seconds. A diversion must save at least five estimated seconds and 15% of the incumbent cost.
- Agents fit a local line through up to twelve queue observations. The ten-second prediction is clipped at zero. The dashboard reports matched-horizon absolute queue error. Estimated arrivals assume the supplied flow approximates discharge. Slowdown evidence requires six seconds of slow, occupied, low-flow traffic with a queue during expected discharge. The evidence score is a heuristic, not a calibrated probability.
- Signal proposals extend the current declared green by at most five seconds, subject to phase bounds, queue pressure, downstream storage and cooldown. The simulator owns clearance stages and safe restoration of manual timing. Automatic emergency-itinerary changes require human approval and a fresh safety check.
- A completed trip requires an observed arrival or an authoritative aggregate trip counter. Travel and waiting times are observed durations. Missing measurements stay unavailable. Ten-second post-command observations describe subsequent traffic. Attributing benefits requires a matched experiment.
- SQLite stores run metadata, event history and one-second metric samples in `data/brain.sqlite3`. The events WebSocket accepts `run_id` and an exclusive `after` cursor for replay. The telemetry WebSocket coalesces slow readers to the most recent authoritative snapshot.

## Matched replay and verification

```powershell
.\.venv\Scripts\python.exe -m backend.benchmark --seeds 11 29 --warmup 20 --steps 100
.\.venv\Scripts\python.exe -m pytest -q
node frontend/node_modules/typescript/bin/tsc -p frontend/tsconfig.json --noEmit
```

The benchmark feeds each policy the same config, seed and incident schedule, checks the complete post-warm-up starting snapshot, and records every arm. It reports unfinished vehicles and observed exposure alongside completed-trip distributions. For a real benchmark the engine must hold exogenous demand, vehicle profiles and arrivals fixed across arms. The seeded replay checks the comparison and persistence machinery. Its performance figures describe synthetic input only.
