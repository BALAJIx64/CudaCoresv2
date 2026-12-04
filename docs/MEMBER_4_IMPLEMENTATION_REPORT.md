# Member 4 implementation report

## Status

The intelligence and integration implementation is available as uncommitted work
on `feature/intelligence`. It uses the shared Pydantic contracts and supplied
fixtures. Integration with the other members' implementations remains pending.

## Implemented components

### Coordination and safety

- The coordinator responds to an active incident at junction B. B requests
  upstream metering, A proposes shorter green durations for exposed phases that
  feed A_B, and C and D report available storage or that it is unknown.
- Queue forecasts use current queue plus net flow over the forecast horizon,
  bounded at zero. Missing measurements produce an unknown forecast.
- Safety validation checks run mode and status, decision age, cooldown, available
  phase and duration bounds, incident status, and A_B storage information.
- Accepted metering commands record their original durations for gradual recovery
  after the incident. Approval requests are revalidated before submission.
- Simulator acceptance is logged as scheduling. Decisions are not marked
  applied without application feedback.

### Backend and run management

- A worker thread owns simulator operations and serializes requests. It supports
  start, pause, resume, stop, completed-run history, decisions and event logs.
  One run can be active at a time, including while paused.
- The FastAPI application exposes the contract's health, scenario, perception,
  run-control, state, event, decision, metrics, approval and comparison routes.
  A WebSocket stream provides per-run sequence numbers and replay.
- Comparison checks run modes, scenario, seed, duration, demand, incident
  schedule, completion status and metric availability.
- The default simulator and perception adapters use illustrative fixtures.
  Mock runs return null metrics, reject command execution and are flagged as
  unsuitable for measured comparisons.

## Files changed

| File | Purpose |
| --- | --- |
| `backend/main.py` | HTTP and WebSocket routes, lifecycle, local frontend CORS |
| `backend/agents/coordinator.py` | Junction assessments, forecast and proposals |
| `backend/agents/safety.py` | Command validation and approval revalidation |
| `backend/analytics/comparison.py` | Baseline and AI comparison eligibility |
| `backend/core/manager.py` | Simulator worker, lifecycle, decisions and streams |
| `backend/core/mock_adapters.py` | Fixture-backed simulator and perception |
| `backend/requirements.txt` | Uvicorn standard extras for WebSocket support |
| `tests/integration/requirements.txt` | Backend and HTTP test dependencies |
| `tests/integration/test_intelligence.py` | Intelligence and API integration tests |
| `docs/INTELLIGENCE.md` | Setup, execution and integration notes |
| `docs/MEMBER_4_IMPLEMENTATION_REPORT.md` | This report |

## Verification

On Python 3.11.9, the following command passed all 17 tests:

```powershell
.\.venv\python311-env\Scripts\python.exe -m unittest discover -s tests/integration -q
```

The suite includes the original 10 contract tests and seven intelligence tests.
It covers incident proposals, safety checks, stale approval rejection, baseline
isolation, run lifecycle, WebSocket envelopes, mock acknowledgements and timing
recovery with a test controller. The test client emitted a Starlette deprecation
warning concerning its `httpx` integration. The previous dependency check
reported no broken requirements.

Install dependencies and run the application using the commands in
[`INTELLIGENCE.md`](INTELLIGENCE.md).

## Remaining integration and limitations

- Member 2's SUMO controller, complete demand catalogue and phase mappings need
  integration and end-to-end testing. A real controller can be supplied to
  `RunManager` through its simulator factory.
- Member 1's validated perception output and a human-confirmed
  observation-to-scenario adapter remain to be integrated.
- The current controller policy addresses the scripted B incident. It is not a
  general network optimizer. Rerouting is rejected by the safety layer.
- The supplied contract does not identify command execution feedback. Accepted
  commands remain approved until such feedback can be integrated.
- Run history is held in memory and is lost when the server restarts. Mock
  results do not establish real or simulated performance improvements.
- The implementation has not been committed or pushed.
