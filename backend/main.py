import asyncio
from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend.contracts import DecisionApproval, HealthResponse, RunRequest
from backend.api import catalog, videos
from backend.core.records import STORE
from backend.core.remote_sumo import RemoteSumo
from backend.core.manager import RunManager
from backend.core.perception_adapter import annotated_video_path, configured_path
from backend.core.test_controller import DeterministicTestController
from backend.core.sumo_adapter import SumoAdapter


@asynccontextmanager
async def lifespan(app):
    mode = os.environ.get("TRAFFICGRID_SIMULATOR", "sumo")
    app.state.catalog = catalog.Catalog()
    app.state.videos = videos.Videos()
    app.state.mode = mode
    if mode in ("sumo", "remote"):
        app.state.manager = RunManager(simulator_factory=RemoteSumo if mode == "remote" else SumoAdapter,
                                       scenario_provider=app.state.catalog.scenarios, archive=STORE / "runs")
    elif mode == "test":
        app.state.manager = RunManager(simulator_factory=lambda: DeterministicTestController(start_s=5, end_s=90),
                                       scenario_provider=app.state.catalog.scenarios)
    elif mode == "mock":
        app.state.manager = RunManager(scenario_provider=app.state.catalog.scenarios)
    else:
        raise RuntimeError("TRAFFICGRID_SIMULATOR must be sumo, remote, mock or test")
    yield
    await asyncio.to_thread(app.state.videos.pool.shutdown, wait=True)
    await asyncio.to_thread(app.state.manager.call, 'shutdown')


app = FastAPI(title='Brain', lifespan=lifespan)
app.include_router(videos.router)
app.include_router(catalog.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
    allow_methods=['*'],
    allow_headers=['*'],
)


async def invoke(action, *args):
    try:
        return await asyncio.to_thread(app.state.manager.call, action, *args)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(status_code=503, detail=f"Simulator unavailable: {exc}") from exc


@app.get('/api/health')
def health() -> HealthResponse:
    return HealthResponse(status='ok')


@app.get('/api/scenarios')
async def get_scenarios():
    return await invoke('scenarios')


@app.get('/api/perception')
async def get_perception():
    try:
        return await invoke('perception')
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get('/api/perception/annotated-video')
async def get_annotated_video():
    if configured_path() is None:
        raise HTTPException(status_code=404, detail='No processed video configured')
    outputs = await get_perception()
    path = annotated_video_path(outputs[0])
    if path is None:
        raise HTTPException(status_code=404, detail='Annotated video is unavailable')
    return FileResponse(path, media_type='video/mp4')


@app.post('/api/runs')
async def start_run(request: RunRequest):
    return await invoke('start', request.model_dump(mode='json'))


@app.post('/api/runs/{run_id}/{action}')
async def control_run(run_id: str, action: str):
    if action not in ('pause', 'resume', 'stop'):
        raise HTTPException(status_code=404, detail='Unknown action')
    return await invoke('control', run_id, action)


@app.get('/api/runs/{run_id}/{field}')
async def run_data(run_id: str, field: str):
    if field == "renderer":
        return await invoke("renderer", run_id)
    if field == "geometry":
        geometry = await invoke("snapshot", run_id, "geometry")
        if geometry is None:
            raise HTTPException(409, "Live SUMO geometry unavailable")
        return geometry
    if field not in ('state', 'events', 'decisions', 'metrics'):
        raise HTTPException(status_code=404, detail='Unknown resource')
    if field == 'metrics':
        return (await invoke('snapshot', run_id, 'state'))['metrics']
    return await invoke('snapshot', run_id, field)


@app.post('/api/runs/{run_id}/decisions/{decision_id}')
async def approve_decision(run_id: str, decision_id: str, approval: DecisionApproval):
    return await invoke('approve', run_id, decision_id, approval.approve)


@app.get('/api/comparison')
async def comparison(baseline_id: str, ai_id: str):
    return await invoke('comparison', baseline_id, ai_id)


@app.websocket('/ws/runs/{run_id}')
async def stream(websocket: WebSocket, run_id: str):
    try:
        await invoke('snapshot', run_id, 'state')
    except HTTPException:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    sequence = 0
    try:
        while True:
            messages = await invoke('messages', run_id, sequence)
            for message in messages:
                await websocket.send_json(message)
                sequence = message['sequence']
            try:
                incoming = await asyncio.wait_for(websocket.receive(), timeout=0.1)
                if incoming['type'] == 'websocket.disconnect':
                    break
            except TimeoutError:
                pass
    except (WebSocketDisconnect, RuntimeError):
        return


@app.get('/api/readiness')
def readiness(scenario_id: str = "incident_b"):
    record = app.state.catalog.get(scenario_id)
    mode = app.state.mode
    simulator = None
    versions = None
    error = None
    try:
        if mode in ("sumo", "remote"):
            simulator = RemoteSumo() if mode == "remote" else SumoAdapter()
            versions = simulator.probe()
    except Exception as exc:
        error = str(exc)
    finally:
        if simulator:
            simulator.close()
    jobs = [videos.read(p) for p in app.state.videos.root.glob("*/job.json")]
    related = [j for j in jobs if j.get("config", {}).get("scenario_id") == scenario_id]
    statuses = [j.get("status") for j in related]
    if "processing" in statuses:
        video_status = "processing"
    elif "queued" in statuses:
        video_status = "queued"
    elif "completed" in statuses:
        video_status = "completed"
    elif "failed" in statuses:
        video_status = "failed"
    else:
        video_status = "idle"
    return {"simulation_mode": mode, "sumo_available": bool(versions), "sumo_versions": versions,
            "simulator_error": error, "network_id": catalog.NETWORK, "network_available": scenario_id in app.state.catalog.ids(),
            "scenario_validated": scenario_id == "incident_b" or bool(record and record.get("config")),
            "intelligence_available": True, "video_jobs": related,
            "video_processing_status": video_status,
            "perception_available": any(j["status"] == "completed" for j in related),
            "calibration_available": any(j["config"].get("calibration_reference") for j in related if j["status"] == "completed")}


@app.get('/api/runs')
async def list_runs():
    return await invoke("list_runs")


@app.get('/api/runs/{run_id}')
async def get_run(run_id: str):
    return await invoke("run_summary", run_id)


@app.get('/api/experiments/comparison')
async def experiment(baseline_id: str, ai_id: str):
    return await invoke("analysis", baseline_id, ai_id)
