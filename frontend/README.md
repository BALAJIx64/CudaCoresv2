# TrafficGrid AI — Frontend (`frontend/`)

React + TypeScript + Vite dashboard for Member 3 (`feature/frontend`), implementing the five-page TrafficGrid AI Control Centre against `docs/API_CONTRACT.md` and `backend/contracts/`.

## Pages

1. **Command Centre**: Scenario selection, run lifecycle controls (`start`, `pause`, `resume`, `stop`, manual REST resync), interactive 4-junction SVG network map (24 directed edges, Y-inverted metre-to-SVG projection, vehicle positions, signal phases, queue counts, active incidents), network KPIs, live agent messages, and quick decision approvals.
2. **CCTV Monitoring**: Prerecorded video observations (`GET /perception`) with explicit prerecorded-footage labels, `<video>` playback when `annotated_video_url` is provided, unavailable-video placeholders when `null`, warnings, directional flows, and suspected incident flags.
3. **Simulation Lab**: Scenario demand & incident schedule inspection, run launch controls, exported `signal_options` table, 24-edge telemetry matrix, and WebSocket sequence/reconnect diagnostics.
4. **Agent & Decision Centre**: Filterable decision/approval queue (`POST /runs/{id}/decisions/{decision_id}` with `{"approve": boolean}`) and searchable collaborative agent event log.
5. **Performance Analytics**: Baseline vs AI run comparison (`GET /comparison?baseline_id=...&ai_id=...`), comparability warnings, Recharts comparison bar chart, and live-mode session time-series chart. Measured metrics and charts are only shown for real measured backend runs; `null` values render as `—`.

## Setup & Commands

Run from `frontend/`:

```powershell
npm install
npm run dev
```

Vite serves the dashboard on `http://localhost:5173`.

### Production Build & Tests

```powershell
npm run build
npm test
```

## API & WebSocket Configuration

Copy `.env.example` to `.env` if you need custom endpoints:

- `VITE_API_BASE_URL` (default: `http://localhost:8000/api`)
- `VITE_WS_BASE_URL` (optional; derived automatically from `VITE_API_BASE_URL` as `ws://<host>/ws` or `wss://<host>/ws` when omitted)

## Mock Fixture Mode vs Live Backend Mode

- The dashboard starts in **Live Backend** mode and checks `GET /api/health`.
- If the backend is offline, it surfaces an explicit unreachable banner with **Retry Live** and **Use Mock Fixtures** actions.
- **Mock Fixtures** mode uses `src/fixtures/samples.ts` (reproducing `data/samples/*.json`) and displays explicit `MOCK DATA MODE` / `MOCK FIXTURE` badges. Recorded video and live simulation metrics are never fabricated.

## Current Limitations & Integration Notes

- Backend (`backend/api/` and `backend/main.py` owned by Member 4) must expose CORS for `http://localhost:5173` and serve `annotated_video_url` over HTTP when annotated perception videos are generated.
- `frontend/src/fixtures/samples.ts` mirrors `data/samples/*.json` so the Vite package builds independently inside `frontend/`. If Member 4 updates `data/samples/` or `backend/contracts/`, `src/types/contract.ts`, `src/constants/topology.ts`, and `src/fixtures/samples.ts` must be updated to match.
- Browser WebSocket reconnection automatically triggers REST snapshot reconciliation (`state`, `events`, `decisions`, `metrics`) and ignores envelopes with non-increasing `sequence` numbers per `run_id`.
