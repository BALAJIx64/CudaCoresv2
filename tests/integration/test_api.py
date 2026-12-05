from fastapi.testclient import TestClient
from backend.main import create_app
from backend.runtime.replay import Scenario,network
from backend.benchmark import replay_runtime
from shared.constants import ManagementMode
from shared.contracts import MetricsSnapshot
from simulation.interface import SimulationConfig
import pytest


def test_api_commands_streams_persistence_and_run_isolation(tmp_path):
    path = tmp_path/"journal.sqlite3"
    app = create_app(Scenario,path,lambda:network(8),lambda e:e.observed_lanes,automatic_steps=False)
    with TestClient(app) as c:
        assert c.get("/api/v1/health").json()["state"]=="idle"
        assert c.get("/api/v1/metrics").status_code==409
        run = c.post("/api/v1/simulation/start").json()["run_id"]
        assert len(c.get("/api/v1/agents").json())==8
        assert c.post("/api/v1/simulation/start").status_code==409
        assert c.post("/api/v1/simulation/mode",json={"mode":"AI_INJECTOR"}).status_code==200
        decision = c.get("/api/v1/decision-traces").json()[0]
        cid = decision["command"]["command_id"]
        assert c.get("/api/v1/commands/"+cid).json()["status"]=="accepted"
        with c.websocket_connect("/ws/v1/telemetry") as ws:
            snap = ws.receive_json()
            assert snap["is_mock"] and snap["run_id"]==run
        with c.websocket_connect("/ws/v1/telemetry?packet=true") as ws:
            pkt = ws.receive_json()
            assert pkt["type"]=="telemetry" and pkt["snapshot"]["run_id"]==run
            assert "counters" in pkt and "incidents" in pkt
        with c.websocket_connect("/ws/v1/events") as ws:
            first = ws.receive_json()
        with c.websocket_connect("/ws/v1/events?after="+str(first["cursor"])) as ws:
            second = ws.receive_json()
            assert first["cursor"]<second["cursor"]
        assert c.post("/api/v1/simulation/pause").json()["state"]=="paused"
        assert c.post("/api/v1/simulation/resume").json()["state"]=="running"
        assert c.post("/api/v1/incidents",json=dict(incident_type="accident",affected_road_ids=["missing"],
                      severity="high",cause_label="private")).status_code==409
        updated = c.post("/api/v1/incidents",json=dict(incident_type="accident",affected_road_ids=["slow"],
                      severity="high",cause_label="private")).json()
        assert "cause_label" not in updated
        assert c.delete("/api/v1/incidents/"+updated["incident_id"]).json()["status"]=="resolved"
        assert c.get("/api/v1/console").json()["metrics"]["is_mock"]
        assert c.post("/api/v1/simulation/reset").json()["run_id"]!=run
        assert c.get("/api/v1/commands/"+cid).status_code==404
        assert c.get(f"/api/v1/runs/{run}/metrics").json()[0]["is_mock"]
    with TestClient(app) as c:
        assert len(c.get("/api/v1/runs").json())==2
        assert c.get(f"/api/v1/runs/{run}/events").json()


def test_unavailable_production_network_fails_before_engine_initialization():
    class ProductionShape(Scenario):
        def get_capabilities(self):
            return super().get_capabilities().model_copy(update={"is_mock":False})
    app = create_app(ProductionShape,":memory:",lambda:network(2),automatic_steps=False)
    with TestClient(app) as c:
        # Agent count (8 specialized roles) is independent of junction count (2),
        # so startup proceeds to provenance verification and rejects mock frames for is_mock=False.
        result = c.post("/api/v1/simulation/start")
        assert result.status_code == 409
        assert "provenance" in result.json()["detail"].lower()
        assert c.get("/api/v1/health").json()["state"] == "faulted"


def test_cached_mode_transfer_waits_for_engine_frame():
    rt = replay_runtime()
    rt.start(SimulationConfig(network=network(),run_id="cached"))
    previous = rt.engine.get_snapshot
    cached = previous()
    rt.engine.get_snapshot = lambda:cached
    rt.mode(ManagementMode.AI_INJECTOR)
    assert rt.status()["requested_mode"] == "AI_INJECTOR"
    assert not rt.control.commands
    rt.engine.get_snapshot = previous
    rt.step()
    assert rt.status()["requested_mode"] is None
    assert len(rt.control.pending)==2
    rt.step()
    assert MetricsSnapshot.model_validate(rt.measure.contract).applied_interventions==2
    rt.lifecycle("stop")
    rt.journal.close()


def test_delivery_failure_keeps_a_durable_submitted_command():
    rt = replay_runtime()
    rt.start(SimulationConfig(network=network(),run_id="disconnect"))
    def disconnected(cmd):
        raise ConnectionError("engine unavailable")
    rt.engine.submit_command = disconnected
    with pytest.raises(ConnectionError):
        rt.mode(ManagementMode.AI_INJECTOR)
    assert rt.state=="faulted"
    history = rt.journal.events("disconnect",0,128)
    submitted = [e for e in history if e["event_type"]=="decision_record" and
                 e["payload"]["record"]["outcome"]=="submitted"]
    assert len(submitted)==1 and rt.control.applied==0
    rt.lifecycle("stop")
    rt.journal.close()
