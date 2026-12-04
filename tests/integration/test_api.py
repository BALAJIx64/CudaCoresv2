from fastapi.testclient import TestClient
from backend.main import create_app
from backend.runtime.replay import Scenario,network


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
        result = c.post("/api/v1/simulation/start")
        assert result.status_code==409
        assert "eight" in result.json()["detail"]
        assert c.get("/api/v1/health").json()["state"]=="idle"
