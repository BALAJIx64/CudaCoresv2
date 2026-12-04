# Intelligence and integration

Set up Python 3.11 from the repository root and start the local API:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tests/integration/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests/integration -v
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The default simulator adapter uses the shared mock fixtures. It does not run SUMO or execute
commands. Mock events and perception warnings identify illustrative data, while
run metrics are null. The mock scenario has only the sample demand and is not a
network performance experiment. A completed mock run cannot be compared as a
measured baseline or AI result.

To process prerecorded traffic footage offline with the Member 1 pipeline, install
its dependencies and the ByteTrack assignment package in the virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/perception/requirements.txt "lap>=0.5.12"
.\.venv\Scripts\python.exe -m backend.perception.pipeline --video data/videos/pexels_3002736.mp4 --junction B --output data/processed/perception_actual.json --annotated-video data/processed/traffic_annotated.mp4 --weights models/perception/yolo11n.pt --device cuda:0 --frame-stride 3
```

Set the environment variable before starting the server to serve this output:

```powershell
$env:TRAFFICGRID_PERCEPTION_JSON = "data/processed/perception_actual.json"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs or http://127.0.0.1:8000/api/perception.
The returned `annotated_video_url`, when present, points to the associated
recorded clip at `/api/perception/annotated-video`. The configured JSON and
video must resolve inside `data/processed/`. An invalid or missing configured
JSON returns an error. Unset `TRAFFICGRID_PERCEPTION_JSON` to use the
explicitly labeled mock perception fixture. Directional flows require
clip-specific line calibration and a verified network mapping.

RunManager accepts a simulator factory for integration. The controller is created,
started, stepped, queried, commanded and closed on a single worker thread. Its
factory must return the controller described in docs/API_CONTRACT.md. The manager
assigns an external run ID to each run. Integrate Member 2's real controller and
scenario catalogue before producing measurements. Integrate Member 1's validated
perception outputs and a human-confirmed scenario adapter before using observations
to configure demand. The perception endpoint loads an offline validated result
when configured, or the supplied mock fixture when no result is configured.

The in-memory run history and stream reset when the server restarts. Only one run
can be active, including when paused. The WebSocket replays the run's messages in
sequence; reconnecting clients should also fetch the REST snapshot. Command
acceptance indicates scheduling and is logged separately from execution. The
current contract does not identify which command was actually executed, so an
accepted decision remains approved until explicit application feedback is
available. Rerouting is rejected by the safety layer.

For local intelligence verification, select the deterministic test controller
before starting the server:

```powershell
$env:TRAFFICGRID_SIMULATOR = "test"
```

This controller generates synthetic queue and phase data and provides explicit
command execution feedback. It is not SUMO and its values are not traffic
measurements. Run events identify it as mock data and metrics remain null.
Unset the variable to use the fixture-backed mock controller.

The rule-based policy uses the shared topology to identify upstream phases at
all four junctions. It ranks candidate phases using downstream pressure and
upstream occupancy and queue forecasts. It rejects decisions when necessary
storage or flow measurements are missing, when spillback thresholds are
exceeded, or when phase bounds and reduction limits are violated. Thresholds
are configured with `backend.agents.coordinator.Policy`. Higher-risk proposals
require approval and are revalidated at submission. Simulator acceptance is
distinct from execution, and only explicit command-ID feedback can mark a
decision applied. A real SUMO controller must supply that feedback separately
if application tracking is required.
