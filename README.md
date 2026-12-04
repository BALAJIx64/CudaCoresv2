# TrafficGrid AI

CudaCores' software-only traffic control centre for COMPUTE 50 PS2. This scaffold
contains the shared contracts, mock data, and a health endpoint. Start with
[docs/START_HERE.md](docs/START_HERE.md) and [AGENTS.md](AGENTS.md).

## Local setup

From the repository root in PowerShell, with Python 3.11 installed:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests/integration -v
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, run `Invoke-RestMethod http://127.0.0.1:8000/api/health`.
The response is `{"status":"ok"}`.

## Contracts and fixtures

Import Pydantic models from `backend.contracts`. Validate the `Command` and
`WebSocketEnvelope` discriminated unions with `pydantic.TypeAdapter`. See
[the wire contract](docs/API_CONTRACT.md) and [fixture notes](data/samples/README.md)
for payloads and bootstrap conventions.

All sample values are mock data for independent development. Member 2 owns
SUMO route validation, lane and phase mappings, and the capacity approximation.
Member 1 validates the footage and perception calibration. Member 3 scaffolds Vite.
Keep videos in `data/videos/`, generated output in `data/processed/`, and weights
in `models/`. Git tracks the starter specification in `docs/`.

## Team workflow

Clone the repository, switch to your assigned branch, and read the matching
member prompt in `docs/`. Use [AGENTS.md](AGENTS.md) for ownership and
[GIT_WORKFLOW.md](docs/GIT_WORKFLOW.md) for the pull request workflow.
