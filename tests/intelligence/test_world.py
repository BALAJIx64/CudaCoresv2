from types import SimpleNamespace
import pytest
from shared.contracts import NetworkDefinition
from intelligence.world_model.model import WorldModel
from intelligence.forecasting.approach import Approach
from intelligence.routing.routes import RouteEvaluator
from intelligence.coordinator.control import Coordinator
from simulation.interface import SimulationConfig
from backend.runtime.replay import Scenario, network


def setup(count=2):
    n = network(count)
    engine = Scenario()
    engine.initialize(SimulationConfig(network=n,run_id="test",initial_mode="AI_INJECTOR"))
    engine.start()
    world = WorldModel(n,"test")
    s = engine.get_snapshot()
    assert world.ingest(s,engine.observed_lanes(s))
    return world, engine


def test_snapshot_isolation_order_and_matrices():
    w,e = setup()
    s = e.get_snapshot()
    assert not w.ingest(s)
    s.sequence = 4
    s.simulation_time_s = 4
    s.vehicles[0].simulation_time_s = 4
    s.road_states = []
    assert w.ingest(s)
    s.sequence = 20
    assert w.snapshot.sequence == 4
    assert not w.ingest(e.get_snapshot())
    m = w.matrices()
    assert m["missing_sequences"] == 3
    assert all(v is None for v in m["speed_mps"])
    assert m["adjacency"][m["junction_ids"].index("fork")][m["junction_ids"].index("merge")] == 2
    s.vehicles[0].lane_id = "invalid"
    with pytest.raises(ValueError):
        w.ingest(s)
    assert w.snapshot.sequence == 4


def test_lane_routes_capacity_closure_class_and_persistence():
    w,e = setup()
    v = w.snapshot.vehicles[0]
    paths = RouteEvaluator(w,{}, {})
    option = paths.alternatives(v,{})
    assert option["route"] == ["in","bypass","end"]
    assert not paths.check_path(v,option["route"],{"bypass":18})
    assert not paths.check_path(v,["in","end"],{})
    assert not paths.check_path(v.model_copy(update={"vehicle_class":"lorry"}),option["route"],{})
    s = e.step()
    w.ingest(s,dict(e.observed_lanes(s), **{"bypass-0":False}))
    assert paths.alternatives(v,{}) is None
    road = w.roads["slow"]
    approach = Approach()
    for t in range(0,21,2):
        r = SimpleNamespace(queue=t,congestion=.9,occupancy=.8,flow=0,speed=1,cost=120)
        approach.observe(t,r,road)
    assert approach.hypothesis["detected_at_s"] == 8  # Queue first becomes positive at t=2.
    assert approach.forecast.queue_vehicles == pytest.approx(30)
    assert approach.errors[-1] == pytest.approx(0)
    r.congestion = .1
    approach.observe(22,r,road)
    assert approach.recoveries[0]["recovered_at_s"] == 22
    approach.observe(24,None,road)
    assert approach.forecast is None


def test_agents_communicate_and_record_real_mock_acks():
    w,e = setup(8)
    c = Coordinator(w,e,lambda *args:None)
    c.cycle()
    assert len(c.agents) == 8
    assert any(m.payload["kind"] == "capacity_response" for m in c.messages)
    assert c.prediction_agent.storage_ratio_map()["slow"] > 0
    assert {r.command.command_type for r in c.pending.values()} == {"reroute_vehicle","set_signal_timing"}
    assert c.applied == 0
    s = e.step()
    w.ingest(s,e.observed_lanes(s))
    c.cycle()
    assert c.applied == 2
    assert not c.pending


def test_route_has_to_continue_from_the_arrival_lane():
    w,e = setup()
    data = w.network.model_dump()
    bypass = next(r for r in data["roads"] if r["road_id"]=="bypass")
    bypass["lanes"].append(bypass["lanes"][0] | {"lane_id":"bypass-1","index":1})
    bypass["lane_count"] = 2
    next(t for t in data["permitted_turns"] if t["movement_id"]=="bypass-end")["from_lane_id"]="bypass-1"
    revised = WorldModel(NetworkDefinition.model_validate(data),"test")
    s = e.get_snapshot()
    revised.ingest(s,{lane:True for lane in revised.lane_ids})
    assert not RouteEvaluator(revised,{},{}).check_path(s.vehicles[0],["in","bypass","end"],{})


def test_fully_closed_incumbent_has_no_fabricated_saving():
    w,e = setup()
    s = e.step()
    next(r for r in s.road_states if r.road_id=="slow").observable=False
    w.ingest(s,e.observed_lanes(s) | {"slow-0":False})
    choice = RouteEvaluator(w,{},{}).alternatives(s.vehicles[0],{})
    assert choice["closed_incumbent_roads"]==["slow"]
    assert choice["route"]==["in","bypass","end"]
    assert choice["old_cost_s"] is None and choice["saving_s"] is None


def test_simultaneous_slowdowns_and_normal_red_queue():
    w,e = setup()
    c = Coordinator(w,e,lambda *args:None)
    for i in range(1,6):
        s = e.get_snapshot()
        s.sequence, s.simulation_time_s = i,i*2
        s.vehicles[0].simulation_time_s = s.simulation_time_s
        for row in s.road_states:
            if row.road_id in ("in","slow","bypass"):
                row.queue_length_vehicles,row.occupancy_ratio,row.avg_speed_mps = 14,.8,1
        w.ingest(s,e.observed_lanes(s))
        c.cycle()
    assert c.incident_agent.trackers["in"].hypothesis
    assert c.incident_agent.trackers["slow"].hypothesis
    assert c.incident_agent.trackers["bypass"].hypothesis is None
    alerts = [m for m in c.messages if m.payload["kind"] == "incident_alert" and m.payload.get("stage") == "persistent_disruption"]
    assert {m.payload["road_id"] for m in alerts}=={"slow","in"}
