# Task 03: Simulation signal and incident validation

**Historical results:** Task 04B found that phase durations had an extra second after each transition, so the measured cycle in these runs was 80 seconds, despite the 76-second programmed target stated below. Task 04B corrected the timing; the preserved Task 03 evidence does not represent the corrected implementation.

## Scope

Work was performed on `feature/simulation` within `backend/simulation/` and `tests/simulation/`. No changes were committed, pushed, or merged. The shared contracts and topology identifiers were not changed.

## Signal plan

The previous fixed-time cycle assigned a separate 30-second green and four seconds of clearance to each of 12 movements, producing a 408-second cycle. The controller now uses the generated SUMO junction conflict matrices to group compatible movements into four protected-green phases at each junction. Each phase has 15 seconds green, three seconds yellow, and one second all-red: a 76-second cycle.

Regression checks compare each simultaneous protected green against SUMO's conflict matrix, verify that every contract movement is mapped, and check phase transitions. Signal options expose the actual movement groups. Commands apply to the entire selected phase, so reducing green for a movement into `A_B` also affects the other movements sharing that phase. Baseline runs reject control commands.

## Incident and demand

The default incident affects `B_B_N` from simulation second 60 until second 180. Its speed restriction is `max(0.01, capacity_factor ** 2.5)` times the original speed limit. For the default factor 0.5, the speed limit fell from 13.89 to approximately 2.46 m/s and was restored to 13.89 m/s at second 180. This nonlinear speed restriction is a simulation approximation, not a calibrated capacity reduction.

In the tested incident window, one vehicle exited the affected edge, compared with four without the incident. Three additional vehicles exited between seconds 180 and 200. The incident run also accumulated more network waiting than the no-incident run. This demonstrates a partial restriction and edge-level recovery for this particular scenario; it does not establish general performance across other traffic patterns.

Demand was not changed: eight origin–destination pairs each request eight vehicles per minute. The network remained congested at the 300-second horizon; recovery of the entire network was not observed.

## Experiments

The three runs used SUMO 1.29.0, seed 42, the same network, signal plan, demand and 300-second horizon. Manual commands test the control interface and do not represent agent decisions.

| Final measurement | No incident | Incident baseline | Incident, manual control |
| --- | ---: | ---: | ---: |
| Total waiting, halted vehicle-seconds | 24,972 | 25,526 | 25,823 |
| Maximum single-edge queue, vehicles | 25 | 25 | 25 |
| Completed trips | 73 | 68 | 67 |
| Active vehicles | 213 | 214 | 221 |
| Due but not inserted | 15 | 19 | 13 |
| Starting teleports | 0 | 0 | 0 |
| Colliding vehicles | 0 | 0 | 0 |

Waiting is calculated by summing the number of halted vehicles at each one-second simulation step. The full time series, including ten-second measurements, seconds 59 and 179, affected-edge occupancy and exits, upstream queues, network halted vehicles, cumulative metrics and incident status, is in [acceptance_results.json](../../tests/simulation/acceptance_results.json).

## Tests and environment

The final regression run used Python 3.11.9, SUMO/netconvert/TraCI 1.29.0, Pydantic 2.14.4 and pytest 9.2.0:

```powershell
$env:PATH = "$PWD\backend\simulation\.venv\Scripts;$env:PATH"
python -m pytest tests/simulation -q -s
```

Result: **4 passed in 201.74 seconds; 0 failed; 0 skipped**. The checks include deterministic execution, contract state validation, routes, signal conflicts and transitions, commands, incident timing and measured effects, and cleanup after an induced runtime error. No SUMO warnings appeared in the recorded run.

The independent headless CLI completed at second 300 and reported the incident as cleared:

```powershell
python -m backend.simulation --mode baseline --seed 42 --seconds 300
```

The current ignored virtual environment depends on a Python runtime in a temporary directory. [README.md](README.md) documents a reproducible setup using a persistent Python 3.11 installation; that replacement environment has not yet been created or verified.

## Integration notes and limitations

Member 4 should call the controller from one owning thread and close it after use. Read movement groupings from `signal_options` for each run, and account for shared-phase effects when applying metering. Internal SUMO junction positions use a null logical `edge_id`; clearance phases use `junction:clearance`. The incident factor is not a calibrated real-world capacity reduction, and the 300-second scenario still contains substantial unfinished traffic.
