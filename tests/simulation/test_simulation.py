import json
from pathlib import Path
import shutil

import pytest
from backend.contracts.models import SimulationState
from backend.contracts.topology import EDGE_ENDPOINTS, MOVEMENT_JUNCTIONS
from backend.simulation.controller import SimulationController
from backend.simulation.network import route
from backend.simulation.scenarios import default_scenario


def test_routes_and_shared_scenario():
    config = json.loads(Path("data/samples/scenario.json").read_text())
    for demand in config["demand"] + default_scenario()["demand"]:
        path = route(demand["origin_edge"], demand["destination_edge"])
        assert path[0] == demand["origin_edge"] and path[-1] == demand["destination_edge"]
        assert all(EDGE_ENDPOINTS[a][1] == EDGE_ENDPOINTS[b][0] and
                   EDGE_ENDPOINTS[a][0] != EDGE_ENDPOINTS[b][1] for a, b in zip(path, path[1:]))
    with pytest.raises(ValueError):
        route("missing", "A_B")


def have_sumo():
    import os
    home = os.environ.get("SUMO_HOME", "")
    return bool((shutil.which("sumo") and shutil.which("netconvert")) or
                (home and (Path(home) / "bin" / ("sumo.exe" if os.name == "nt" else "sumo")).exists()
                 and (Path(home) / "bin" / ("netconvert.exe" if os.name == "nt" else "netconvert")).exists()))


@pytest.mark.skipif(not have_sumo(), reason="SUMO binaries unavailable")
def test_runs_commands_incidents_and_repeatability():
    pytest.importorskip("traci")
    config = json.loads(Path("data/samples/scenario.json").read_text())
    config["duration_s"] = 185
    def run(command=False, mode="ai"):
        controller = SimulationController()
        states = []
        try:
            config["mode"] = mode
            state = controller.start(config)
            SimulationState.model_validate(state)
            options = state["signal_options"]
            assert {m for o in options if o["junction_id"] == "A" for m in o["movement_ids"] if m.endswith(":A_B")} == {m for m, j in MOVEMENT_JUNCTIONS.items() if j == "A" and m.endswith(":A_B")}
            option = next(o for o in options if o["junction_id"] == "A" and any(m.endswith(":A_B") for m in o["movement_ids"]))
            cmd = dict(command_id="x", type="set_green_duration", junction_id="A", phase_id=option["phase_id"], duration_s=10, reason="test")
            assert controller.apply_command({**cmd, "duration_s": 100})["status"] == "rejected"
            if command:
                assert controller.apply_command(cmd)["status"] == ("rejected" if mode == "baseline" else "accepted")
            while state["status"] == "running":
                state = controller.step()
                if state["simulation_time_s"] in (59, 60, 179, 180):
                    states.append(state["incidents"][0]["status"])
            assert states == ["scheduled", "active", "active", "cleared"]
            SimulationState.model_validate(state)
            return state
        finally:
            controller.close()
    first, second = run(), run()
    for state in (first, second): state.pop("run_id")
    assert first == second
    baseline = run(True, "baseline")
    controlled = run(True)
    assert baseline["mode"] == "baseline" and controlled["mode"] == "ai"
    assert any(o["current_green_s"] == 10 for o in controlled["signal_options"])
