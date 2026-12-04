"""Run the actual HTTP server and ticker with the explicitly synthetic eight-agent engine."""
import socket
import threading
from time import monotonic, sleep

import httpx
import uvicorn

from backend.main import create_app
from backend.runtime.replay import Scenario,network
from shared.contracts import MetricsSnapshot


def test_http_owner_advances_and_reports_applied_commands(tmp_path):
    app = create_app(Scenario,tmp_path/"live.sqlite3",lambda:network(8),lambda e:e.observed_lanes)
    server = uvicorn.Server(uvicorn.Config(app,log_level="error",ws="none"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        port = listener.getsockname()[1]
        worker = threading.Thread(target=server.run,kwargs={"sockets":[listener]},daemon=True)
        worker.start()
        try:
            deadline = monotonic()+10
            while not server.started and monotonic()<deadline:
                sleep(.02)
            assert server.started
            with httpx.Client(base_url=f"http://127.0.0.1:{port}/api/v1/",trust_env=False,timeout=3) as client:
                client.post("simulation/start").raise_for_status()
                assert len(client.get("agents").json()) == 8
                client.post("simulation/mode",json={"mode":"AI_INJECTOR"}).raise_for_status()
                deadline = monotonic()+5
                while monotonic()<deadline:
                    result = client.get("metrics")
                    if result.status_code==200:
                        metrics = MetricsSnapshot.model_validate(result.json())
                        if metrics.applied_interventions == 2:
                            break
                    sleep(.05)
                else:
                    raise AssertionError("No confirmed mock reroute and signal application")
                assert metrics.is_mock
                assert client.get("telemetry").json()["sequence"]>0
                assert client.get("simulation/mode").status_code==405
                client.post("simulation/stop").raise_for_status()
        finally:
            server.should_exit=True
            worker.join(5)
            assert not worker.is_alive()
