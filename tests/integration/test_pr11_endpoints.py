"""Integration tests for PR #11 simulation-UI compatibility endpoints and safety boundaries."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.runtime.replay import Scenario, network
from shared.constants import IncidentSeverity, IncidentType, ManagementMode
from shared.contracts import IncidentGroundTruth


class _SignalCapableScenario(Scenario):
    def __init__(self) -> None:
        super().__init__()
        self._target_active_vehicles = 150
        self.manual_reset_calls = 0
        self._signals = SimpleNamespace(restore_manual_plan=self._restore)
        self._active_incidents: list[IncidentGroundTruth] = []

    def _restore(self) -> None:
        self.manual_reset_calls += 1

    def create_incident(self, request):
        truth = super().create_incident(request)
        self._active_incidents.append(truth)
        return truth

    def list_active_incidents(self):
        return list(self._active_incidents)


def test_pr11_endpoints_respect_single_owner_and_mode_boundaries():
    app = create_app(_SignalCapableScenario, ":memory:", lambda: network(8), lambda e: e.observed_lanes, automatic_steps=False)
    with TestClient(app) as client:
        # Before start: world-metadata & network return 200 (idle) using default_network, snapshot/step return 409
        assert client.get("/api/v1/world-metadata").status_code == 200
        assert client.get("/api/v1/network").status_code == 200
        assert client.get("/api/v1/snapshot").status_code == 409
        assert client.post("/api/v1/simulation/step").status_code == 409
        assert client.post("/api/v1/simulation/target-vehicles", json={"target_active_vehicles": 180}).status_code == 409

        # Start run on synthetic-fork -> world-metadata for urban_district_v2 must return 404 (network mismatch)
        client.post("/api/v1/simulation/start").raise_for_status()
        assert client.get("/api/v1/world-metadata").status_code == 404

        # Invalid target_active_vehicles rejected with 422
        assert client.post("/api/v1/simulation/target-vehicles", json={"target_active_vehicles": 0}).status_code == 422
        assert client.post("/api/v1/simulation/target-vehicles", json={"target_active_vehicles": 220}).json() == {
            "target_active_vehicles": 220
        }

        # Create incident -> /api/v1/snapshot returns redacted cause_label
        client.post("/api/v1/incidents", json={
            "incident_type": IncidentType.ACCIDENT.value,
            "affected_road_ids": ["slow"],
            "severity": IncidentSeverity.HIGH.value,
            "cause_label": "secret_privileged_cause",
        }).raise_for_status()
        pkt = client.get("/api/v1/snapshot").json()
        assert pkt["type"] == "telemetry"
        assert pkt["incidents"][0]["cause_label"] == "redacted"

        # Step advances single-owner sequence
        seq0 = pkt["snapshot"]["sequence"]
        stepped = client.post("/api/v1/simulation/step").json()
        assert stepped["snapshot"]["sequence"] == seq0 + 1

        # Signal plan reset works in MANUAL mode, blocked in AI_INJECTOR mode
        assert client.post("/api/v1/simulation/signal-plan/reset").json() == {"status": "reset"}
        client.post("/api/v1/simulation/mode", json={"mode": ManagementMode.AI_INJECTOR.value}).raise_for_status()
        assert client.post("/api/v1/simulation/signal-plan/reset").status_code == 409

        client.post("/api/v1/simulation/stop").raise_for_status()
