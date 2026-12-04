"""Adversarial checks using actual SUMO state and the public contract."""
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from backend.contracts.models import SimulationState
from backend.simulation.controller import SimulationController
from backend.simulation.scenarios import default_scenario
from test_simulation import have_sumo

pytestmark = pytest.mark.skipif(not have_sumo(), reason="SUMO binaries unavailable")


def test_lifecycle_and_reset():
    c = SimulationController()
    c.close()
    c.close()
    with pytest.raises(RuntimeError): c.get_state()
    with pytest.raises(RuntimeError): c.step()
    try:
        config = default_scenario("ai", duration_s=3)
        config["demand"] = []
        config["incidents"] = [{"incident_id": "early", "edge_id": "B_B_N", "start_s": 0, "end_s": 2, "capacity_factor": 0.5}]
        state = c.start(config)
        assert state["incidents"][0]["status"] == "active"
        assert c.connection.lane.getMaxSpeed("B_B_N_0") == pytest.approx(13.89 * 0.5 ** 2.5)
        assert c.connection.lane.getMaxSpeed("A_B_0") == pytest.approx(13.89)
        phase = state["signal_options"][0]
        command = {"command_id": "reset", "type": "set_green_duration", "junction_id": phase["junction_id"], "phase_id": phase["phase_id"], "duration_s": 10, "reason": "reset check"}
        assert c.apply_command(command)["status"] == "accepted"
        assert c.step()["simulation_time_s"] == 1
        state = c.start(default_scenario("baseline", duration_s=2))
        assert state["simulation_time_s"] == 0 and state["metrics"]["total_waiting_vehicle_s"] == 0
        assert all(o["current_green_s"] == 15 for o in state["signal_options"])
        assert c.apply_command(command)["status"] == "rejected"
        assert c.step()["status"] == "running"
        final = c.step()
        assert final["status"] == "completed" and final["simulation_time_s"] == 2
        with pytest.raises(RuntimeError): c.step()
        retained = json.loads(json.dumps(final))
        assert SimulationState.model_validate(retained).status == "completed"
        assert c.start(config)["simulation_time_s"] == 0
    finally:
        c.close()
    with pytest.raises(RuntimeError): c.step()


def test_waiting_matches_all_halted_sumo_vehicles():
    c = SimulationController()
    try:
        config = default_scenario(duration_s=200)
        for demand in config["demand"]:
            demand["vehicles_per_min"] = 30.0
        state = c.start(config)
        total = 0
        for _ in range(config["duration_s"]):
            state = c.step()
            raw = sum(c.connection.vehicle.getSpeed(v) < 0.1 for v in c.connection.vehicle.getIDList())
            total += raw
            assert state["metrics"]["total_waiting_vehicle_s"] == total, (state["simulation_time_s"], raw, total, state["metrics"]["total_waiting_vehicle_s"])
    finally:
        c.close()


def test_waiting_counts_halted_vehicle_inside_junction():
    c = SimulationController()
    try:
        config = default_scenario(duration_s=100)
        c.start(config)
        total = 0
        forced = False
        for _ in range(100):
            state = c.step()
            con = c.connection
            total += sum(con.vehicle.getSpeed(v) < 0.1 for v in con.vehicle.getIDList())
            assert state["metrics"]["total_waiting_vehicle_s"] == total
            internal = [v for v in con.vehicle.getIDList() if con.vehicle.getRoadID(v).startswith(":")]
            if internal and not forced:
                con.vehicle.setSpeedMode(internal[0], 0)
                con.vehicle.setSpeed(internal[0], 0)
                forced = True
            if forced and any(con.vehicle.getSpeed(v) < 0.1 for v in internal):
                break
        assert forced
    finally:
        c.close()


@pytest.mark.parametrize("seed", [1, 42, 123])
def test_seed_conservation_and_schema(seed):
    c = SimulationController()
    try:
        state = c.start(default_scenario(seed=seed, duration_s=70))
        departed = arrived = teleports = collisions = 0
        for _ in range(70):
            state = c.step()
            sim = c.connection.simulation
            departed += sim.getDepartedNumber()
            arrived += sim.getArrivedNumber()
            teleports += sim.getStartingTeleportNumber()
            collisions += sim.getCollidingVehiclesNumber()
            m = state["metrics"]
            assert (m["departed_vehicles"], m["completed_trips"]) == (departed, arrived)
            assert m["active_vehicles"] == len(c.connection.vehicle.getIDList())
            assert departed == arrived + m["active_vehicles"]
            SimulationState.model_validate(state)
        print(f"seed={seed} completed={arrived} active={state['metrics']['active_vehicles']} teleports={teleports} colliding_vehicles={collisions}")
        assert teleports == collisions == 0
        assert state["status"] == "completed"
    finally:
        c.close()


def test_invalid_incidents_and_startup_cleanup(monkeypatch):
    c = SimulationController()
    for field, value in (("capacity_factor", -0.1), ("capacity_factor", 1.1), ("edge_id", "missing")):
        config = default_scenario()
        config["incidents"][0][field] = value
        with pytest.raises(ValidationError): c.start(config)
        assert c.connection is None
    def fail(*args): raise RuntimeError("startup failure")
    monkeypatch.setattr(c, "_setup_signals", fail)
    with pytest.raises(RuntimeError, match="startup failure"):
        c.start(default_scenario())
    assert c.connection is None and c._temp is None


def test_missing_command_id_cannot_form_contract_result():
    from backend.contracts.models import CommandResult
    result = SimulationController().apply_command({})
    assert result == {"command_id": "", "status": "rejected", "reason": "command_id is required"}
    # Contract ambiguity: CommandResult forbids an empty identifier, so this
    # rejection cannot be serialized as that shared model without an agreed ID.
    with pytest.raises(ValidationError):
        CommandResult.model_validate(result)


def test_large_contract_seed_is_supported():
    c = SimulationController()
    config = default_scenario(seed=2 ** 31, duration_s=1)
    config["demand"] = []
    try:
        assert c.start(config)["simulation_time_s"] == 0
        assert c.step()["status"] == "completed"
    finally:
        c.close()


def test_due_departures_match_written_route_schedule(monkeypatch):
    import xml.etree.ElementTree as ET
    class BoundaryRandom:
        def __init__(self, seed): self.calls = 0
        def expovariate(self, rate):
            self.calls += 1
            return 1.00049 if self.calls == 1 else 1000
    monkeypatch.setattr("backend.simulation.controller.random.Random", BoundaryRandom)
    c = SimulationController()
    config = default_scenario(duration_s=25)
    config["demand"] = [{"origin_edge": "A_W_A", "destination_edge": "B_B_N", "vehicles_per_min": 120.0}]
    config["incidents"] = []
    try:
        c.start(config)
        route_file = Path(c._temp.name) / "routes.rou.xml"
        scheduled = [float(v.get("depart")) for v in ET.parse(route_file).getroot().findall("vehicle")]
        for _ in range(25):
            state = c.step()
            expected = sum(t <= state["simulation_time_s"] for t in scheduled) - state["metrics"]["departed_vehicles"]
            assert state["metrics"]["pending_departures"] == expected, (state["simulation_time_s"], state["metrics"]["pending_departures"], expected)
    finally:
        c.close()


def test_phase_command_timing_and_safety():
    c = SimulationController()
    try:
        state = c.start(default_scenario("ai", duration_s=180))
        options = state["signal_options"]
        for junction in "ABCD":
            assert len([o for o in options if o["junction_id"] == junction]) == 4
        a = next(o for o in options if o["junction_id"] == "A" and o["phase_id"] != "A:p0" and any(m.endswith(":A_B") for m in o["movement_ids"]))
        b = next(o for o in options if o["junction_id"] == "B" and o["phase_id"] != "B:p0")
        def cmd(o, duration, ident="cmd"):
            return {"command_id": ident, "type": "set_green_duration", "junction_id": o["junction_id"], "phase_id": o["phase_id"], "duration_s": duration, "reason": "test"}
        for invalid in ({**cmd(a,10), "junction_id":"X"}, {**cmd(a,10), "phase_id":"A:clearance"}, cmd(a,9), cmd(a,46)):
            assert c.apply_command(invalid)["status"] == "rejected"
        assert c.apply_command(cmd(a, 45))["status"] == "accepted"
        assert c.apply_command(cmd(a, 10, "replace"))["status"] == "accepted"
        assert c.apply_command(cmd(b, 11))["status"] == "accepted"
        phases_seen = set()
        for _ in range(150):
            state = c.step()
            phase_index = c.connection.trafficlight.getPhase("A")
            phases_seen.add(phase_index)
            if phase_index % 3 in (1, 2):
                assert c.apply_command(cmd(a, 10, "clearance"))["status"] == "accepted"
            selected = next(o for o in state["signal_options"] if o["phase_id"] == a["phase_id"])
            other = next(o for o in state["signal_options"] if o["phase_id"] == b["phase_id"])
            if selected["current_green_s"] == 10 and other["current_green_s"] == 11:
                break
        assert selected["current_green_s"] == 10 and other["current_green_s"] == 11
        assert any(i % 3 == 1 for i in phases_seen) and any(i % 3 == 2 for i in phases_seen)
    finally:
        c.close()


@pytest.mark.parametrize("factor", [0.0, 0.5, 1.0])
def test_incident_boundaries_and_factors(factor):
    c = SimulationController()
    config = default_scenario(duration_s=4)
    config["demand"] = []
    config["incidents"] = [{"incident_id": "i", "edge_id": "B_B_N", "start_s": 1,
                            "end_s": 3, "capacity_factor": factor}]
    try:
        state = c.start(config)
        assert state["incidents"][0]["status"] == "scheduled"
        assert c.connection.lane.getMaxSpeed("B_B_N_0") == pytest.approx(13.89)
        for t in range(1, 5):
            state = c.step()
            active = 1 <= t < 3
            assert state["incidents"][0]["status"] == ("active" if active else "cleared")
            speed = 13.89 * max(0.01, factor ** 2.5) if active else 13.89
            assert c.connection.lane.getMaxSpeed("B_B_N_0") == pytest.approx(speed)
            assert c.connection.lane.getMaxSpeed("A_B_0") == pytest.approx(13.89)
    finally:
        c.close()


def test_green_duration_takes_effect_on_next_occurrence():
    c = SimulationController()
    config = default_scenario("ai", duration_s=100)
    config["demand"] = []
    try:
        state = c.start(config)
        option = next(o for o in state["signal_options"] if o["junction_id"] == "A" and o["phase_id"] == "A:p0")
        cmd = {"command_id": "during-green", "type": "set_green_duration", "junction_id": "A",
               "phase_id": option["phase_id"], "duration_s": 10, "reason": "timing"}
        assert c.apply_command(cmd)["status"] == "accepted"
        observed = []
        for _ in range(100):
            state = c.step()
            observed.append((state["simulation_time_s"], c.connection.trafficlight.getPhase("A"),
                             next(o["current_green_s"] for o in state["signal_options"] if o["phase_id"] == "A:p0")))
        assert all(duration == 15 for t, phase, duration in observed if t < 77)
        new_green = [t for t, phase, duration in observed if phase == 0 and duration == 10]
        transitions = [(t, phase) for index, (t, phase, _) in enumerate(observed)
                       if index == 0 or phase != observed[index - 1][1]]
        print("phase transitions", transitions)
        assert new_green == list(range(77, 87))
        assert next(phase for t, phase, _ in observed if t == 87) == 1
    finally:
        c.close()


@pytest.mark.parametrize("end_s,final_status", [(4, "cleared"), (9, "active")])
def test_incident_at_or_beyond_horizon(end_s, final_status):
    c = SimulationController()
    config = default_scenario(duration_s=4)
    config["demand"] = []
    config["incidents"] = [{"incident_id": "late", "edge_id": "B_B_N", "start_s": 3,
                            "end_s": end_s, "capacity_factor": 0.5}]
    try:
        state = c.start(config)
        for _ in range(4):
            state = c.step()
        assert state["status"] == "completed"
        assert state["incidents"][0]["status"] == final_status
        expected = 13.89 if final_status == "cleared" else 13.89 * 0.5 ** 2.5
        assert c.connection.lane.getMaxSpeed("B_B_N_0") == pytest.approx(expected)
    finally:
        c.close()
