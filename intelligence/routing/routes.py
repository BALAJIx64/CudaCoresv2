"""Bounded alternative paths on legal lane transitions with storage-aware travel costs."""
from itertools import islice
import networkx as nx


class RouteEvaluator:
    def __init__(self, world, forecasts, risks):
        self.world = world
        self.forecasts = forecasts
        self.risks = risks

    def available(self, lane, vehicle, reserved):
        world = self.world
        rid = world.lane_road[lane]
        r = world.readings.get(rid)
        return (world.access.get(lane) is True and vehicle.vehicle_class in world.lanes.nodes[lane]["classes"]
                and r is not None and r.cost is not None and r.residual is not None
                and r.residual-reserved.get(rid, 0) >= 2
                and (rid in vehicle.remaining_route or reserved.get(rid, 0) < max(1, r.residual//4))
                and self.forecasts.get(rid, 0) < .9)

    def cost(self, rid, reserved):
        reading = self.world.readings.get(rid)
        if reading is None or reading.cost is None or reading.occupancy is None:
            return None
        # Penalize filling scarce storage and inferred disruption in units of travel seconds.
        load = max(reading.occupancy, self.forecasts.get(rid, 0))
        load += reserved.get(rid, 0)/self.world.roads[rid].capacity_vehicles
        return reading.cost * (1 + load**2 + self.risks.get(rid, 0))

    def check_path(self, vehicle, route, reserved):
        w = self.world
        if not route or route[0] != vehicle.road_id or route[-1] != vehicle.destination_road_id:
            return False
        if (len(set(route)) != len(route) or w.access.get(vehicle.lane_id) is not True
                or vehicle.vehicle_class not in w.lanes.nodes[vehicle.lane_id]["classes"]):
            return False
        lanes = {vehicle.lane_id}
        for road in route[1:]:
            lanes = {dest for lane in lanes for dest in w.lanes.successors(lane)
                     if w.lane_road[dest] == road and self.available(dest, vehicle, reserved)
                     and vehicle.vehicle_class in w.lanes[lane][dest]["classes"]}
            if not lanes:
                return False
        return True

    def alternatives(self, vehicle, reserved):
        w = self.world
        old = vehicle.remaining_route
        if not old or old[0] != vehicle.road_id or old[-1] != vehicle.destination_road_id or len(old) < 2:
            return None
        costs = [self.cost(rid, reserved) for rid in old[1:]]
        closed = [rid for rid in old[1:] if w.road_open(rid) is False]
        if None in costs and not closed:
            return None
        original = None if closed else sum(costs)
        graph = nx.DiGraph()
        terminal = object()
        graph.add_nodes_from((vehicle.lane_id, terminal))
        for src, dest, edge in w.lanes.edges(data=True):
            if vehicle.vehicle_class in edge["classes"] and self.available(dest, vehicle, reserved):
                graph.add_edge(src, dest, weight=self.cost(w.lane_road[dest], reserved))
        for lane in w.roads[vehicle.destination_road_id].lanes:
            if lane.lane_id in graph:
                graph.add_edge(lane.lane_id, terminal, weight=0.)
        candidates = []
        try:
            for path in islice(nx.shortest_simple_paths(graph, vehicle.lane_id, terminal, weight="weight"), 5):
                route = [w.lane_road[lane] for lane in path[:-1]]
                if route == old or not self.check_path(vehicle, route, reserved):
                    continue
                cost = sum(self.cost(r, reserved) for r in route[1:])
                candidates.append(dict(route=route, cost_s=cost, saving_s=original-cost if original is not None else None))
        except nx.NetworkXNoPath:
            pass
        threshold = max(5., .15 * original) if original is not None else None
        if not candidates or (threshold is not None and candidates[0]["saving_s"] < threshold):
            return None
        return dict(vehicle_id=vehicle.vehicle_id, old_route=old, old_cost_s=original,
                    closed_incumbent_roads=closed, alternatives=candidates, threshold_s=threshold,
                    rejected_routes=[dict(route=c["route"],cost_s=c["cost_s"],reason="Higher ranked legal path available")
                                     for c in candidates[1:]], **candidates[0])
