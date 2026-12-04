"""Headless end-to-end SUMO acceptance measurements."""
import json
import pytest
from backend.contracts.models import SimulationState
from backend.contracts.topology import EDGE_ENDPOINTS, MOVEMENT_JUNCTIONS
from backend.simulation.controller import SimulationController
from backend.simulation.scenarios import default_scenario
from test_simulation import have_sumo

pytestmark = pytest.mark.skipif(not have_sumo(), reason="SUMO binaries unavailable")


def execute(mode, command=False, incident=True):
    config = default_scenario(mode=mode)
    if not incident:
        config["incidents"] = []
    controller = SimulationController()
    snapshots, speeds, phases, series = {}, {}, [], []
    through = 0
    teleports = collisions = 0
    try:
        state = controller.start(config)
        con = controller.connection
        assert len(state["edges"]) == len(EDGE_ENDPOINTS) == 24
        assert {m for o in state["signal_options"] for m in o["movement_ids"]} == set(MOVEMENT_JUNCTIONS)
        options = [o for o in state["signal_options"] if o["junction_id"] == "A"]
        assert {m for o in options for m in o["movement_ids"] if m.endswith(":A_B")} == {m for m in MOVEMENT_JUNCTIONS if m.endswith(":A_B")}
        for junction in "ABCD":
            logic = next(p for p in con.trafficlight.getAllProgramLogics(junction) if p.programID == "trafficgrid")
            assert len(logic.phases) == 12
            import xml.etree.ElementTree as ET
            root = ET.parse(controller._temp.name + "/network.net.xml").getroot()
            foes = {int(r.get("index")): r.get("foes") for r in root.find(f"junction[@id='{junction}']").findall("request")}
            for index in range(0, len(logic.phases), 3):
                green, yellow, red = logic.phases[index:index + 3]
                selected = [i for i, signal in enumerate(green.state) if signal == "G"]
                assert selected
                assert all(foes[a][-(b + 1)] == "0" and foes[b][-(a + 1)] == "0" for a in selected for b in selected if a != b)
                assert yellow.state == green.state.replace("G", "y")
                assert set(red.state) == {"r"}
                assert (yellow.duration, red.duration) == (3, 1)
        phase = next(o["phase_id"] for o in options[1:] if any(m.endswith(":A_B") for m in o["movement_ids"]))
        cmd = {"command_id": "meter", "type": "set_green_duration", "junction_id": "A", "phase_id": phase, "duration_s": 10, "reason": "acceptance test"}
        assert controller.apply_command({**cmd, "phase_id": "A:missing"})["status"] == "rejected"
        assert controller.apply_command({**cmd, "duration_s": 46})["status"] == "rejected"
        if command:
            assert controller.apply_command(cmd)["status"] == "accepted"
        while state["status"] == "running":
            state = controller.step()
            t = state["simulation_time_s"]
            phases.append(con.trafficlight.getPhase("A"))
            teleports += con.simulation.getStartingTeleportNumber()
            collisions += con.simulation.getCollidingVehiclesNumber()
            through += controller.history[-1][2].get("B_B_N", 0)
            if t % 10 == 0 or t in (1, 59, 179):
                SimulationState.model_validate(state)
                snapshots[t] = state
                speeds[t] = con.lane.getMaxSpeed("B_B_N_0")
                edges = {e["edge_id"]: e for e in state["edges"]}
                series.append({"t": t, "edge_queue": edges["B_B_N"]["queue_length"],
                               "edge_occupancy": edges["B_B_N"]["vehicle_count"],
                               "edge_exits_cumulative": through,
                               "upstream_queues": {e: edges[e]["queue_length"] for e in ("A_B", "D_B", "B_E_B", "B_N_B")},
                               "network_halted": sum(e["queue_length"] for e in state["edges"]),
                               "metrics": state["metrics"].copy(),
                               "incident": state["incidents"][0]["status"] if incident else "none"})
        assert teleports == 0 and collisions == 0
        assert state["metrics"]["departed_vehicles"] > 0
        assert state["metrics"]["completed_trips"] > 0
        if incident:
            assert [snapshots[t]["incidents"][0]["status"] for t in (59, 60, 179, 180)] == ["scheduled", "active", "active", "cleared"]
            assert speeds[60] == pytest.approx(speeds[59] * 0.5 ** 2.5)
            assert speeds[180] == pytest.approx(speeds[59])
        if command:
            assert next(o for o in state["signal_options"] if o["phase_id"] == phase)["current_green_s"] == 10
        # Each observed phase transition must advance through yellow and all-red;
        # commands must not jump directly between greens.
        assert all(b == a or b == (a + 1) % 12 for a, b in zip(phases, phases[1:]))
        for snap in snapshots.values():
            snap.pop("run_id")
        return {"snapshots": snapshots, "speeds": speeds, "phases": phases, "series": series, "teleports": teleports, "collisions": collisions}
    finally:
        controller.close()
        assert controller.connection is None


def test_full_acceptance():
    baseline = execute("baseline")
    repeat = execute("baseline")
    assert baseline == repeat
    manual = execute("ai", command=True)
    unrestricted = execute("baseline", incident=False)
    restricted_by_time = {point["t"]: point for point in baseline["series"]}
    free_by_time = {point["t"]: point for point in unrestricted["series"]}
    # Require both partial flow during the window and an observable recovery.
    incident_exits = restricted_by_time[179]["edge_exits_cumulative"] - restricted_by_time[60]["edge_exits_cumulative"]
    free_exits = free_by_time[179]["edge_exits_cumulative"] - free_by_time[60]["edge_exits_cumulative"]
    assert 0 < incident_exits < free_exits
    assert restricted_by_time[179]["metrics"]["total_waiting_vehicle_s"] > free_by_time[179]["metrics"]["total_waiting_vehicle_s"]
    assert restricted_by_time[200]["edge_exits_cumulative"] > restricted_by_time[180]["edge_exits_cumulative"]
    for name, run in (("baseline", baseline), ("manual", manual), ("no_incident", unrestricted)):
        final = run["snapshots"][300]
        edge = next(e for e in final["edges"] if e["edge_id"] == "B_B_N")
        print(name, json.dumps({"metrics": final["metrics"], "incident_edge": edge, "speeds": run["speeds"], "teleports": run["teleports"], "collisions": run["collisions"]}))
        print("SERIES", name, json.dumps(run["series"]))


def test_cleanup_after_runtime_error(monkeypatch):
    from pathlib import Path
    c = SimulationController()
    c.start(default_scenario())
    directory = Path(c._temp.name)
    def fail():
        raise RuntimeError("induced failure")
    monkeypatch.setattr(c, "_incidents", fail)
    with pytest.raises(RuntimeError, match="induced failure"):
        c.step()
    assert c.connection is None and c._temp is None
    assert not directory.exists()
