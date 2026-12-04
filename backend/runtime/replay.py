"""Opt-in synthetic replay for exercising the decision UI without a traffic engine."""
from shared.contracts import NetworkDefinition, TrafficSnapshot
from shared.constants import VehicleClass
from simulation.adapters.mock_simulator import MockSimulator

def network(count=2):
    names = ["entry", "fork", "merge", "exit"] + [f"local-{i}" for i in range(max(0,count-2))]
    junctions = [dict(junction_id=n,name=n,junction_type="irregular",is_managed=n not in ("entry","exit"),
                      position={"x_m":i*100,"y_m":0}) for i,n in enumerate(names)]
    roads = []
    segments = [("in","entry","fork",100),("slow","fork","merge",120),
                ("bypass","fork","merge",140),("end","merge","exit",100)]
    extra = names[4:]
    positions = {j["junction_id"]:j["position"] for j in junctions}
    for i, dest in enumerate(extra):
        segments.append((f"side-{i}", extra[i-1] if i else "merge", dest, 100))
    if extra:
        segments.append(("return",extra[-1],"fork",120))
    for road_id,src,dest,length in segments:
        lane = dict(lane_id=road_id+"-0",index=0,width_m=3,speed_limit_mps=10,
                    allowed_classes=["car","ambulance"],geometry=[positions[src],positions[dest]])
        roads.append(dict(road_id=road_id,from_junction_id=src,to_junction_id=dest,length_m=length,
                          speed_limit_mps=10,lane_count=1,capacity_vehicles=20,lanes=[lane]))
    turns = []
    for a, _, j, _ in segments:
        for b, k, _, _ in segments:
            if j == k:
                turns.append(dict(movement_id=a+"-"+b, junction_id=j, from_road_id=a,to_road_id=b,
                                  from_lane_id=a+"-0",to_lane_id=b+"-0",allowed_classes=["car","ambulance"]))
    phases = [dict(phase_id=r,movement_ids=[r+"-end"],min_green_s=5,max_green_s=40,
                   default_green_s=20,yellow_s=3,all_red_s=1) for r in ("slow","bypass")]
    return NetworkDefinition(junctions=junctions,roads=roads,permitted_turns=turns,entry_gateways=["in"],
                             exit_gateways=["end"],network_id="synthetic-fork",
                             signal_groups=[dict(junction_id="merge",phases=phases,valid_transitions=[
                                 dict(from_phase_id="slow",to_phase_id="bypass"),dict(from_phase_id="bypass",to_phase_id="slow")])])

class Scenario(MockSimulator):
    """Replay deterministic measurements through the existing mock acknowledgement lifecycle."""
    def get_capabilities(self):
        return super().get_capabilities().model_copy(update={"engine_name":"synthetic-telemetry-replay"})

    def initialize(self, config):
        if config.network != network(sum(j.is_managed for j in config.network.junctions)):
            raise ValueError("Replay requires its own synthetic network")
        super().initialize(config)

    def get_snapshot(self):
        s = super().get_snapshot()
        v = s.vehicles[0].model_copy(deep=True)
        v.remaining_route = ["in","slow","end"]
        v.vehicle_class = self.vehicle_class
        s.vehicles = [v]
        for r in s.road_states:
            is_slow = r.road_id == "slow"
            r.queue_length_vehicles = 12 if is_slow else 0
            r.occupancy_ratio = .8 if is_slow else .1
            r.avg_speed_mps = 1 if is_slow else 10
        for j in s.junction_states:
            if j.junction_id == "merge":
                j.active_phase_id, j.phase_elapsed_s, j.phase_remaining_s = "slow", 5, 15
        return TrafficSnapshot.model_validate(s.model_dump())

    vehicle_class = VehicleClass.CAR

    def observed_lanes(self, snapshot):
        return {lane.lane_id:True for road in self.get_network().roads for lane in road.lanes}

    def get_counters(self):
        # The replay contains one initialized vehicle, with no subsequent arrivals or collisions.
        return dict(spawned_vehicles=1, completed_trips=0, completed_emergency_trips=0, safety_violations=0)
