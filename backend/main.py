import asyncio
from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend.contracts import DecisionApproval, HealthResponse, RunRequest
from backend.core.manager import RunManager
from backend.core.perception_adapter import annotated_video_path, configured_path
from backend.core.test_controller import DeterministicTestController
from backend.core.sumo_adapter import SumoAdapter, sumo_scenarios


@asynccontextmanager
async def lifespan(app):
    mode = os.environ.get("TRAFFICGRID_SIMULATOR", "sumo")
    if mode == "sumo":
        app.state.manager = RunManager(simulator_factory=SumoAdapter, scenario_provider=sumo_scenarios)
    elif mode == "test":
        app.state.manager = RunManager(simulator_factory=lambda: DeterministicTestController(start_s=5, end_s=90))
    elif mode == "mock":
        app.state.manager = RunManager()
    else:
        raise RuntimeError("TRAFFICGRID_SIMULATOR must be sumo, mock or test")
    yield
    await asyncio.to_thread(app.state.manager.call, 'shutdown')


app = FastAPI(title='Brain', lifespan=lifespan)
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
    except OSError as exc:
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
