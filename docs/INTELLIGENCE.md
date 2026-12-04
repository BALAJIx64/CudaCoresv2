# Intelligence and integration

Set up Python 3.11 from the repository root and start the local API:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tests/integration/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests/integration -v
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The default adapter uses the shared mock fixtures. It does not run SUMO or execute
commands. Mock events and perception warnings identify illustrative data, while
run metrics are null. The mock scenario has only the sample demand and is not a
network performance experiment. A completed mock run cannot be compared as a
measured baseline or AI result.

RunManager accepts a simulator factory for integration. The controller is created,
started, stepped, queried, commanded and closed on a single worker thread. Its
factory must return the controller described in docs/API_CONTRACT.md. The manager
assigns an external run ID to each run. Integrate Member 2's real controller and
scenario catalogue before producing measurements. Integrate Member 1's validated
perception outputs and a human-confirmed scenario adapter before using observations
to configure demand. The current endpoint returns the supplied perception fixture.

The in-memory run history and stream reset when the server restarts. Only one run
can be active, including when paused. The WebSocket replays the run's messages in
sequence; reconnecting clients should also fetch the REST snapshot. Command
acceptance indicates scheduling and is logged separately from execution. The
current contract does not identify which command was actually executed, so an
accepted decision remains approved until explicit application feedback is
available. Rerouting is rejected by the safety layer.
