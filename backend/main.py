"""Brain API. Run one worker per authoritative simulator instance."""
import asyncio
import json
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import Field

from backend.runtime.owner import Runtime
from backend.storage.journal import Journal
from shared.constants import ManagementMode, SCHEMA_VERSION
from shared.contracts import IncidentRequest, NetworkDefinition, SignalPlan
from shared.contracts.network import StrictModel
from simulation.adapters.mock_simulator import MockSimulator
from simulation.interface import SimulationConfig

LOG = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]


class ModeRequest(StrictModel):
    mode: ManagementMode


class ApprovalRequest(StrictModel):
    approved: bool


class TargetVehiclesRequest(StrictModel):
    target_active_vehicles: int = Field(ge=1, le=2000)


def fixture_network():
    fixture = json.loads((ROOT/"data/fixtures/synthetic_sample.json").read_text(encoding="utf-8"))
    return NetworkDefinition.model_validate(fixture["network"])


def create_app(engine_factory=MockSimulator, db_path=ROOT/"data/brain.sqlite3", default_network=None,
               availability=None, automatic_steps=True):
    @asynccontextmanager
    async def lifespan(app):
        engine = engine_factory()
        rt = Runtime(engine, Journal(db_path), availability(engine) if availability else None)
        app.state.runtime = rt
        async def advance():
            while True:
                await asyncio.sleep(rt.config.step_duration_s if rt.config and rt.state=="running" else .1)
                if rt.state == "running":
                    try:
                        rt.step()
                    except Exception:
                        LOG.exception("Simulation step failed", extra={"run_id":rt.config.run_id})
        task = asyncio.create_task(advance()) if automatic_steps else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            try:
                if rt.state in ("running","paused","faulted"):
                    rt.lifecycle("stop")
            finally:
                rt.journal.close()

    app = FastAPI(title="Brain V2",version=SCHEMA_VERSION,lifespan=lifespan)
    app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],
                       allow_methods=["*"],allow_headers=["*"])

    def runtime():
        return app.state.runtime

    def observed():
        rt = runtime()
        if not rt.world or not rt.world.snapshot:
            raise HTTPException(409,"No telemetry received")
        return rt

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError):
        return JSONResponse(status_code=409,content={"detail":str(exc)})

    @app.exception_handler(KeyError)
    async def missing(request: Request, exc: KeyError):
        return JSONResponse(status_code=404,content={"detail":str(exc)})

    @app.exception_handler(OSError)
    @app.exception_handler(ConnectionError)
    @app.exception_handler(TimeoutError)
    async def unavailable(request: Request, exc: OSError):
        return JSONResponse(status_code=503,content={"detail":str(exc)})

    @app.get("/api/v1/health")
    async def health():
        rt = runtime()
        return dict(status="degraded" if rt.state=="faulted" else "ok",schema_version=SCHEMA_VERSION,**rt.status())

    @app.get("/api/v1/capabilities")
    async def capabilities():
        return runtime().engine.get_capabilities()

    @app.get("/api/v1/network")
    async def network():
        rt = runtime()
        if rt.world:
            return rt.world.network
        if default_network is not None:
            return default_network()
        raise HTTPException(409, "No telemetry received")

    @app.post("/api/v1/simulation/start")
    async def start(config: SimulationConfig | None=None):
        if config is None:
            if not default_network:
                raise HTTPException(422,"Supply a SimulationConfig for this engine")
            config = SimulationConfig(run_id=uuid4().hex,network=default_network())
        return runtime().start(config)

    @app.post("/api/v1/simulation/mode")
    async def mode(body: ModeRequest):
        return runtime().mode(body.mode)

    @app.put("/api/v1/simulation/signal-plan")
    async def plan(body: SignalPlan):
        return runtime().manual_plan(body)

    @app.post("/api/v1/simulation/signal-plan/reset")
    async def reset_signal_plan():
        rt = runtime()
        rt.require("running", "paused")
        if rt.mode_transfer or rt.world.snapshot.management_mode != ManagementMode.MANUAL:
            raise HTTPException(409, "Signal plan reset requires confirmed MANUAL mode")
        if not hasattr(rt.engine, "_signals") or rt.engine._signals is None:
            raise HTTPException(409, "Active engine does not expose a manual signal plan reset")
        rt.engine._signals.restore_manual_plan()
        return {"status": "reset"}

    @app.post("/api/v1/simulation/step")
    async def simulation_step():
        runtime().step()
        return _packet()

    @app.post("/api/v1/simulation/target-vehicles")
    async def set_target_vehicles(body: TargetVehiclesRequest):
        rt = runtime()
        rt.require("running", "paused")
        if not hasattr(rt.engine, "_target_active_vehicles"):
            raise HTTPException(409, "Active engine does not support dynamic target_active_vehicles")
        rt.engine._target_active_vehicles = body.target_active_vehicles
        return {"target_active_vehicles": rt.engine._target_active_vehicles}

    @app.post("/api/v1/simulation/{action}")
    async def lifecycle(action: str):
        return runtime().lifecycle(action)

    @app.post("/api/v1/incidents")
    async def create_incident(body: IncidentRequest):
        return runtime().incident(body)

    @app.delete("/api/v1/incidents/{incident_id}")
    async def clear_incident(incident_id: str):
        return runtime().incident(incident_id=incident_id)

    @app.get("/api/v1/vehicles")
    async def vehicles():
        return observed().world.snapshot.vehicles

    @app.get("/api/v1/roads")
    async def roads():
        return observed().world.snapshot.road_states

    @app.get("/api/v1/junctions")
    async def junctions():
        return observed().world.snapshot.junction_states

    @app.get("/api/v1/telemetry")
    async def telemetry():
        return observed().world.snapshot

    def _packet():
        rt = observed()
        get_counters = getattr(rt.engine, "get_counters", None)
        counters = get_counters() if get_counters else {
            "spawned_vehicles": 0,
            "completed_trips": 0,
            "rerouted_vehicles": 0,
        }
        list_incidents = getattr(rt.engine, "list_active_incidents", None)
        incidents = [
            {
                "incident_id": inc.incident_id,
                "incident_type": inc.incident_type.value,
                "affected_road_ids": inc.affected_road_ids,
                "affected_lane_ids": inc.affected_lane_ids,
                "affected_junction_ids": inc.affected_junction_ids,
                "activated_at_s": inc.activated_at_s,
                "severity": inc.severity.value,
                "status": inc.status.value,
                "resolved_at_s": inc.resolved_at_s,
                "cause_label": "redacted",
            }
            for inc in (list_incidents() if list_incidents else [])
        ]
        return {
            "type": "telemetry",
            "snapshot": rt.world.snapshot.model_dump(mode="json"),
            "counters": {
                "spawned_vehicles": counters.get("spawned_vehicles", 0),
                "completed_trips": counters.get("completed_trips", 0),
                "rerouted_vehicles": counters.get("rerouted_vehicles", 0),
            },
            "incidents": incidents,
            "step_ms": 0.0,
        }

    @app.get("/api/v1/world-metadata")
    async def world_metadata():
        meta_path = ROOT / "data/networks/urban_district_v2.metadata.json"
        if not meta_path.is_file():
            raise HTTPException(404, "World metadata unavailable")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        rt = runtime()
        if rt.world and rt.world.network.network_id != meta.get("network_id"):
            raise HTTPException(404, "World metadata unavailable for active network")
        return meta

    @app.get("/api/v1/snapshot")
    async def snapshot_packet():
        return _packet()

    @app.get("/api/v1/matrices")
    async def matrices():
        rt = observed()
        data = rt.world.matrices()
        forecasts = rt.control.prediction_agent.storage_ratio_map()
        risks = rt.control.incident_agent.risk_map()
        data["predicted_storage_ratio"] = [forecasts.get(r) for r in rt.world.road_ids]
        data["incident_evidence_score"] = [risks.get(r) for r in rt.world.road_ids]
        return data

    @app.get("/api/v1/agents")
    async def agents():
        return [a.report() for a in observed().control.agents.values()]

    @app.get("/api/v1/agents/messages")
    async def messages():
        return list(observed().control.messages)

    @app.get("/api/v1/forecasts")
    async def forecasts():
        return {r: tr.report() for r, tr in observed().control.prediction_agent.trackers.items()}

    @app.get("/api/v1/junctions/observations")
    async def junction_observations():
        return list(observed().world.junction_observations.values())

    @app.get("/api/v1/ml/status")
    async def ml_status():
        rt = runtime()
        from intelligence.ml.registry import DEFAULT_ARTIFACTS_DIR, ModelRegistry

        reg = ModelRegistry(DEFAULT_ARTIFACTS_DIR).load_index()
        f_eval_p = DEFAULT_ARTIFACTS_DIR / "forecast_evaluation.json"
        i_eval_p = DEFAULT_ARTIFACTS_DIR / "incident_evaluation.json"
        m_path = ROOT / "data/ml/manifest.json"
        return {
            "registry": reg,
            "dataset_manifest": json.loads(m_path.read_text(encoding="utf-8")) if m_path.is_file() else None,
            "forecast_evaluation": json.loads(f_eval_p.read_text(encoding="utf-8")) if f_eval_p.is_file() else None,
            "incident_evaluation": json.loads(i_eval_p.read_text(encoding="utf-8")) if i_eval_p.is_file() else None,
            "live_prediction_ml": rt.control.prediction_agent.ml_forecaster.status_summary() if rt.control else None,
            "live_incident_ml": rt.control.incident_agent.ml_classifier.status_summary() if rt.control else None,
        }

    @app.get("/api/v1/ml/records")
    async def ml_records(limit: int = Query(500, ge=1, le=5000)):
        rt = observed()
        return {
            "run_id": rt.world.run_id,
            "ml_model_trained": False,
            "horizons_s": list(rt.control.prediction_agent.horizons),
            "accuracy_by_horizon": rt.control.prediction_agent.accuracy_summary(),
            "records": rt.world.export_ml_records()[-limit:],
        }

    @app.get("/api/v1/decisions")
    async def decisions():
        return [d.record for d in list(observed().control.decisions.values())[-100:]]

    @app.get("/api/v1/decision-traces")
    async def traces():
        return [d.report() for d in list(observed().control.decisions.values())[-100:]]

    @app.get("/api/v1/approvals")
    async def approvals():
        return [d.report() for d in observed().control.decisions.values() if d.record.outcome=="awaiting approval"]

    @app.post("/api/v1/decisions/{decision_id}/authorize")
    async def authorize(decision_id: str, body: ApprovalRequest):
        return observed().authorize(decision_id,body.approved)

    @app.get("/api/v1/commands/{command_id}")
    async def command(command_id: str):
        review = observed().control.commands[command_id]
        return review.ack or {"command_id":command_id,"status":"unconfirmed"}

    @app.get("/api/v1/metrics")
    async def metrics():
        measure = observed().measure
        return measure.contract or Response(status_code=204)

    @app.get("/api/v1/metrics/observed")
    async def observed_metrics():
        return observed().measure.report

    @app.get("/api/v1/runs")
    async def runs():
        return runtime().journal.runs()

    @app.get("/api/v1/runs/{run_id}/metrics")
    async def samples(run_id: str, limit: int=Query(120,ge=1,le=3600)):
        return runtime().journal.samples(run_id,limit)

    @app.get("/api/v1/runs/{run_id}/events")
    async def events(run_id: str, after: int=Query(0,ge=0)):
        return runtime().journal.events(run_id,after)

    @app.get("/api/v1/comparisons")
    async def comparisons():
        return runtime().journal.comparisons()

    @app.get("/api/v1/benchmark/scientific")
    async def scientific_benchmark():
        p = ROOT / "data/results/phase9_benchmark.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    @app.get("/api/v1/console")
    async def console():
        rt = runtime()
        status = rt.status()
        status["default_start"] = default_network is not None
        if not rt.world or not rt.world.snapshot:
            return dict(status=status, agents=[], messages=[], decisions=[], metrics=None, samples=[],
                        network=None, matrices=None, junction_observations=[], incidents_observed=[],
                        prediction_accuracy={}, ml_status=await ml_status())
        net = rt.world.network
        net_summary = {
            "network_id": net.network_id,
            "junctions": [
                {
                    "junction_id": j.junction_id,
                    "name": j.name,
                    "is_managed": j.is_managed,
                    "x_m": j.position.x_m,
                    "y_m": j.position.y_m,
                }
                for j in net.junctions
            ],
            "roads": [
                {
                    "road_id": r.road_id,
                    "from_junction_id": r.from_junction_id,
                    "to_junction_id": r.to_junction_id,
                    "capacity_vehicles": r.capacity_vehicles,
                }
                for r in net.roads
            ],
        }
        inc_obs = [
            {
                "road_id": rid,
                "lifecycle_stage": tr.lifecycle_stage,
                "hypothesis": tr.hypothesis,
                "recoveries": list(tr.recoveries),
            }
            for rid, tr in rt.control.incident_agent.trackers.items()
            if tr.lifecycle_stage != "normal" or tr.recoveries
        ]
        return dict(
            status=status,
            agents=await agents(),
            messages=list(rt.control.messages)[-64:],
            decisions=await traces(),
            metrics=rt.measure.report,
            samples=rt.journal.samples(rt.config.run_id, 120),
            network=net_summary,
            matrices=await matrices(),
            junction_observations=list(rt.world.junction_observations.values()),
            incidents_observed=inc_obs,
            prediction_accuracy=rt.control.prediction_agent.accuracy_summary(),
            ml_status=await ml_status(),
        )

    @app.websocket("/ws/v1/{channel}")
    async def stream(ws: WebSocket, channel: str, after: int=Query(0,ge=0),run_id: str | None=None,
                     packet: bool=Query(False)):
        await ws.accept()
        if channel not in ("telemetry","events"):
            await ws.close(code=1008)
            return
        rt = runtime()
        last = None
        try:
            while True:
                s = rt.world.snapshot if rt.world else None
                selected = run_id or (s.run_id if s else None)
                if channel == "events" and selected:
                    batch = rt.journal.events(selected,after)
                    for event in batch:
                        await asyncio.wait_for(ws.send_json(event),timeout=2.)
                        after = event["cursor"]
                elif s and selected == s.run_id:
                    list_inc = getattr(rt.engine, "list_active_incidents", None)
                    inc_key = tuple((i.incident_id, i.status.value) for i in list_inc()) if (packet and list_inc) else ()
                    key = (s.run_id,s.sequence,s.mode_epoch,inc_key)
                    if key != last:
                        payload = _packet() if packet else s.model_dump(mode="json")
                        await asyncio.wait_for(ws.send_json(payload),timeout=2.)
                        last = key
                # Detect disconnects even while idle. Telemetry readers coalesce to the latest snapshot.
                try:
                    msg = await asyncio.wait_for(ws.receive(),timeout=.15)
                    if msg["type"]=="websocket.disconnect":
                        return
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect,RuntimeError):
            return
        except asyncio.TimeoutError:
            await ws.close(code=1013)
    return app


app = create_app(default_network=fixture_network)
