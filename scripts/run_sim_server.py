"""Standalone SUMO simulation HTTP + WebSocket server with rolling performance telemetry."""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from pathlib import Path
from typing import Any

import psutil
import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from shared.constants import ManagementMode, SCHEMA_VERSION
from shared.contracts import IncidentRequest, NetworkDefinition, SignalPlan, SignalPlanEntry
from simulation.engine.sumo_engine import SumoSimulatorEngine
from simulation.interface import SimulationConfig

NETWORK_JSON = Path("data/networks/urban_district_v2.network.json")
META_JSON = Path("data/networks/urban_district_v2.metadata.json")

app = FastAPI(title="Brain V2 Simulation Server", version=SCHEMA_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class _SimState:
    def __init__(self) -> None:
        self.network = NetworkDefinition.model_validate_json(NETWORK_JSON.read_text(encoding="utf-8"))
        self.metadata = json.loads(META_JSON.read_text(encoding="utf-8")) if META_JSON.exists() else {}
        entries = [
            SignalPlanEntry(
                junction_id=sg.junction_id,
                phase_id=sg.phases[0].phase_id,
                green_duration_s=sg.phases[0].default_green_s,
            )
            for sg in self.network.signal_groups
        ]
        self.default_plan = SignalPlan(
            plan_id="manual-default-v2",
            network_id=self.network.network_id,
            entries=entries,
        )
        self.engine = SumoSimulatorEngine(target_active_vehicles=150)
        self.engine.initialize(
            SimulationConfig(
                run_id="live-sumo-run-1",
                network=self.network,
                seed=42,
                step_duration_s=0.2,
                initial_mode=ManagementMode.MANUAL,
                initial_signal_plan=self.default_plan,
            )
        )
        self.running_loop = False
        self.paused = False
        self.proc = psutil.Process()
        self.proc.cpu_percent(interval=None)
        self.step_history: deque[float] = deque(maxlen=60)
        self.last_perf: dict[str, float] = {
            "step_ms": 0.0,
            "step_avg_ms": 0.0,
            "step_p95_ms": 0.0,
            "step_max_ms": 0.0,
            "sumo_step_ms": 0.0,
            "telemetry_build_ms": 0.0,
            "serialize_ms": 0.0,
            "cpu_percent": 0.0,
            "rss_mb": 0.0,
            "sent_at_ms": time.time() * 1000.0,
        }
        self.ws_clients: set[WebSocket] = set()


state = _SimState()


class ModeRequest(BaseModel):
    mode: ManagementMode


class TargetVehiclesRequest(BaseModel):
    target_active_vehicles: int


def _build_payload(snap, step_ms: float, serialize_ms: float) -> dict[str, Any]:
    state.step_history.append(step_ms)
    hist = sorted(state.step_history)
    avg_ms = sum(hist) / len(hist)
    p95_ms = hist[min(len(hist) - 1, int(0.95 * len(hist)))]
    max_ms = hist[-1]
    mem_bytes = state.proc.memory_info().rss
    cpu_pct = state.proc.cpu_percent(interval=None)
    for child in state.proc.children(recursive=True):
        try:
            mem_bytes += child.memory_info().rss
            cpu_pct += child.cpu_percent(interval=None)
        except Exception:
            pass
    mem_mb = mem_bytes / (1024 * 1024)

    perf = {
        "step_ms": round(step_ms, 2),
        "step_avg_ms": round(avg_ms, 2),
        "step_p95_ms": round(p95_ms, 2),
        "step_max_ms": round(max_ms, 2),
        "sumo_step_ms": state.engine.last_sumo_step_ms,
        "telemetry_build_ms": state.engine.last_telemetry_build_ms,
        "serialize_ms": round(serialize_ms, 2),
        "cpu_percent": round(cpu_pct, 1),
        "rss_mb": round(mem_mb, 1),
        "sent_at_ms": round(time.time() * 1000.0, 2),
    }
    state.last_perf = perf
    return {
        "type": "telemetry",
        "snapshot": snap.model_dump(mode="json"),
        "counters": state.engine.get_counters(),
        "incidents": [inc.model_dump(mode="json") for inc in state.engine.list_active_incidents()],
        "step_ms": perf["step_ms"],
        "perf": perf,
    }


async def _sim_loop() -> None:
    while True:
        if state.running_loop and not state.paused:
            t0 = time.perf_counter()
            snap = await asyncio.to_thread(state.engine.step)
            step_ms = (time.perf_counter() - t0) * 1000.0

            t_ser0 = time.perf_counter()
            payload = _build_payload(snap, step_ms, 0.0)
            encoded = json.dumps(payload)
            ser_ms = (time.perf_counter() - t_ser0) * 1000.0
            payload["perf"]["serialize_ms"] = round(ser_ms, 2)
            encoded = json.dumps(payload)

            dead: list[WebSocket] = []
            for ws in list(state.ws_clients):
                try:
                    await asyncio.wait_for(ws.send_text(encoded), timeout=0.5)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                state.ws_clients.discard(ws)
        await asyncio.sleep(0.16)


@app.on_event("startup")
async def on_startup() -> None:
    asyncio.create_task(_sim_loop())


@app.get("/api/v1/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "schema_version": SCHEMA_VERSION,
        "running": state.running_loop,
        "paused": state.paused,
        "perf": state.last_perf,
    }


@app.get("/api/v1/capabilities")
def capabilities() -> dict[str, Any]:
    return state.engine.get_capabilities().model_dump(mode="json")


@app.get("/api/v1/network")
def get_network() -> dict[str, Any]:
    return state.network.model_dump(mode="json")


@app.get("/api/v1/world-metadata")
def get_world_metadata() -> dict[str, Any]:
    return state.metadata


@app.get("/api/v1/snapshot")
def get_snapshot() -> dict[str, Any]:
    return {
        "type": "telemetry",
        "snapshot": state.engine.get_snapshot().model_dump(mode="json"),
        "counters": state.engine.get_counters(),
        "incidents": [inc.model_dump(mode="json") for inc in state.engine.list_active_incidents()],
        "step_ms": state.last_perf["step_ms"],
        "perf": state.last_perf,
    }


@app.post("/api/v1/simulation/start")
def sim_start() -> dict[str, Any]:
    state.engine.start()
    state.running_loop = True
    state.paused = False
    return {"status": "started"}


@app.post("/api/v1/simulation/pause")
def sim_pause() -> dict[str, Any]:
    state.engine.pause()
    state.paused = True
    return {"status": "paused"}


@app.post("/api/v1/simulation/resume")
def sim_resume() -> dict[str, Any]:
    state.engine.resume()
    state.paused = False
    return {"status": "resumed"}


@app.post("/api/v1/simulation/step")
def sim_step() -> dict[str, Any]:
    if not state.running_loop:
        state.engine.start()
        state.running_loop = True
        state.paused = True
    was_paused = state.paused
    state.engine._paused = False
    t0 = time.perf_counter()
    snap = state.engine.step()
    step_ms = (time.perf_counter() - t0) * 1000.0
    if was_paused:
        state.engine.pause()
    return _build_payload(snap, step_ms, 0.0)


@app.post("/api/v1/simulation/reset")
def sim_reset() -> dict[str, Any]:
    state.running_loop = False
    state.paused = False
    state.step_history.clear()
    state.engine.reset()
    return {"status": "reset", "snapshot": state.engine.get_snapshot().model_dump(mode="json")}


@app.post("/api/v1/simulation/mode")
def set_mode(req: ModeRequest) -> dict[str, Any]:
    epoch = state.engine.set_management_mode(req.mode)
    return {"mode": req.mode.value, "mode_epoch": epoch}


@app.put("/api/v1/simulation/signal-plan")
def update_signal_plan(plan: SignalPlan) -> dict[str, Any]:
    try:
        state.engine.set_manual_signal_plan(plan)
        return {"status": "updated", "plan_id": plan.plan_id}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/simulation/signal-plan/reset")
def reset_signal_plan() -> dict[str, Any]:
    state.engine.set_manual_signal_plan(state.default_plan)
    return {"status": "reset", "plan_id": state.default_plan.plan_id}


@app.post("/api/v1/simulation/target-vehicles")
def set_target_vehicles(req: TargetVehiclesRequest) -> dict[str, Any]:
    count = max(10, min(300, req.target_active_vehicles))
    if state.engine._demand is not None:
        state.engine._demand._target_active = count
    return {"target_active_vehicles": count}


@app.post("/api/v1/incidents")
def create_incident(req: IncidentRequest) -> dict[str, Any]:
    inc = state.engine.create_incident(req)
    return inc.model_dump(mode="json")


@app.delete("/api/v1/incidents/{incident_id}")
def clear_incident(incident_id: str) -> dict[str, Any]:
    try:
        inc = state.engine.clear_incident(incident_id)
        return inc.model_dump(mode="json")
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.websocket("/ws/v1/telemetry")
async def ws_telemetry(ws: WebSocket) -> None:
    await ws.accept()
    state.ws_clients.add(ws)
    try:
        await ws.send_json(get_snapshot())
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        state.ws_clients.discard(ws)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
