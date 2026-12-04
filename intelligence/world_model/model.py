"""Run-scoped observation store. Road vectors use sorted road IDs; null means unobserved."""
from collections import Counter, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from math import floor
from types import MappingProxyType

import networkx as nx
from shared.constants import SCHEMA_VERSION
from shared.contracts import NetworkDefinition, TrafficSnapshot


@dataclass(frozen=True)
class RoadReading:
    queue: int | None
    flow: float | None
    occupancy: float | None
    speed: float | None
    residual: int | None
    cost: float | None
    congestion: float | None


class WorldModel:
    def __init__(self, network: NetworkDefinition, run_id: str):
        self.network = network.model_copy(deep=True)
        self.run_id = run_id
        if network.schema_version != SCHEMA_VERSION:
            raise ValueError("Unsupported network schema")
        self.roads = {r.road_id: r for r in self.network.roads}
        self.lane_road = {l.lane_id: r.road_id for r in self.roads.values() for l in r.lanes}
        self.road_ids = sorted(self.roads)
        self.lane_ids = sorted(self.lane_road)
        self.junction_ids = sorted(j.junction_id for j in self.network.junctions)
        self.road_graph = nx.MultiDiGraph()
        self.road_graph.add_nodes_from(self.junction_ids)
        self.lanes = nx.DiGraph()
        self.movements = {t.movement_id: t for t in self.network.permitted_turns}
        for r in self.roads.values():
            self.road_graph.add_edge(r.from_junction_id, r.to_junction_id, key=r.road_id,
                                     distance_m=r.length_m, road_id=r.road_id)
            for lane in r.lanes:
                self.lanes.add_node(lane.lane_id, classes=set(lane.allowed_classes))
        for t in self.movements.values():
            classes = self.lanes.get_edge_data(t.from_lane_id, t.to_lane_id, {}).get("classes", set())
            self.lanes.add_edge(t.from_lane_id, t.to_lane_id, classes=classes | set(t.allowed_classes))
        self.groups = {g.junction_id: g for g in self.network.signal_groups}
        if len(self.groups) != len(self.network.signal_groups):
            raise ValueError("Duplicate signal group")
        for group in self.groups.values():
            if len({p.phase_id for p in group.phases}) != len(group.phases):
                raise ValueError("Ambiguous phase IDs")
            if any(self.movements[m].junction_id != group.junction_id
                   for p in group.phases for m in p.movement_ids):
                raise ValueError("Signal movement belongs to another junction")
        self.snapshot = None
        self.readings = {}
        self.history = deque(maxlen=180)
        self.access = {}
        self.received_at = None
        self.missing_sequences = 0

    def ingest(self, snapshot: TrafficSnapshot, lane_access=None):
        """lane_access is public, authoritative availability sampled with this frame.
        Absence of an availability observation cannot establish an open lane.
        """
        s = TrafficSnapshot.model_validate(snapshot.model_dump() if isinstance(snapshot, TrafficSnapshot) else snapshot)
        if (s.run_id, s.network_id, s.schema_version) != (self.run_id, self.network.network_id, SCHEMA_VERSION):
            raise ValueError("Snapshot belongs to another run, network or schema")
        old = self.snapshot
        if old:
            if s.sequence < old.sequence or s.mode_epoch < old.mode_epoch or s.simulation_time_s < old.simulation_time_s:
                return False
            if old.management_mode != s.management_mode and old.mode_epoch == s.mode_epoch:
                raise ValueError("Mode changed without advancing its epoch")
            if (s.sequence, s.mode_epoch) == (old.sequence, old.mode_epoch):
                return False
        for rows, key, known in [(s.road_states, "road_id", self.roads),
                                 (s.junction_states, "junction_id", self.junction_ids),
                                 (s.signal_states, "junction_id", self.junction_ids),
                                 (s.vehicles, "vehicle_id", None)]:
            ids = [getattr(row, key) for row in rows]
            if len(set(ids)) != len(ids) or (known is not None and set(ids).difference(known)):
                raise ValueError(f"Duplicate or unknown {key}")
        for v in s.vehicles:
            if abs(v.simulation_time_s-s.simulation_time_s) > 1e-3:
                raise ValueError("Vehicle sample has a different simulation timestamp")
            if (self.lane_road.get(v.lane_id) != v.road_id or v.destination_road_id not in self.roads
                    or set(v.remaining_route).difference(self.roads)):
                raise ValueError("Vehicle references unknown lane or road")
        access = dict(lane_access or {})
        if set(access).difference(self.lanes) or any(type(v) is not bool for v in access.values()):
            raise ValueError("Invalid lane availability observation")
        readings = {}
        counts = Counter(v.road_id for v in s.vehicles if v.state != "arrived")
        for row in s.road_states:
            if not row.observable:
                continue
            road = self.roads[row.road_id]
            occ, speed = row.occupancy_ratio, row.avg_speed_mps
            # Storage, not hourly service capacity. Use the more conservative occupancy estimate.
            residual = None if occ is None else max(0, min(floor(road.capacity_vehicles * (1-occ)),
                                                           road.capacity_vehicles - counts[row.road_id]))
            # Speed-deficit index and travel seconds, with a 0.5 m/s crawl floor.
            deficit = None if speed is None else max(0.0, 1-speed / road.speed_limit_mps)
            cost = None if speed is None else road.length_m / max(0.5, min(road.speed_limit_mps, speed))
            readings[row.road_id] = RoadReading(row.queue_length_vehicles, row.flow_veh_per_h,
                                                 occ, speed, residual, cost, deficit)
        if old:
            self.missing_sequences += max(0, s.sequence-old.sequence-1)
        self.snapshot, self.access = s, MappingProxyType(access)
        self.readings = MappingProxyType(readings)
        if self.history and self.history[-1][0] == s.simulation_time_s:
            self.history.pop()
        self.history.append((s.simulation_time_s, self.readings))
        self.received_at = datetime.now(timezone.utc)
        return True

    def matrices(self):
        s = self.snapshot
        def vector(field):
            return [getattr(self.readings.get(r), field, None) for r in self.road_ids]
        counts = Counter(v.lane_id for v in s.vehicles if v.state != "arrived")
        destinations = Counter(v.destination_road_id for v in s.vehicles if v.state != "arrived")
        outgoing_by_junction: dict[str, list[str]] = {}
        for r in self.roads.values():
            outgoing_by_junction.setdefault(r.from_junction_id, []).append(r.road_id)
        congestion_pressure = []
        downstream_risk = []
        predicted_spillback = []
        for r_id in self.road_ids:
            road = self.roads[r_id]
            rd = self.readings.get(r_id)
            if rd is None or rd.queue is None or rd.congestion is None:
                congestion_pressure.append(None)
            else:
                congestion_pressure.append(round((rd.queue / road.capacity_vehicles) * (1.0 + rd.congestion), 4))
            ds_roads = outgoing_by_junction.get(road.to_junction_id, [])
            ds_occ = [self.readings[d].occupancy for d in ds_roads if d in self.readings and self.readings[d].occupancy is not None]
            ds_val = round(max(ds_occ), 4) if ds_occ else None
            downstream_risk.append(ds_val)
            if rd is None or rd.occupancy is None or rd.queue is None:
                predicted_spillback.append(None)
            else:
                predicted_spillback.append(bool(rd.queue > 0 and (rd.occupancy >= 0.85 or (ds_val is not None and ds_val >= 0.85))))
        active_speeds = [v.speed_mps for v in s.vehicles if v.state != "arrived"]
        return dict(sequence=s.sequence, received_at=self.received_at, missing_sequences=self.missing_sequences,
                    road_ids=self.road_ids, lane_ids=self.lane_ids, junction_ids=self.junction_ids,
                    adjacency=nx.to_numpy_array(self.road_graph, nodelist=self.junction_ids, dtype=int).tolist(),
                    length_m=[self.roads[r].length_m for r in self.road_ids],
                    capacity_vehicles=[self.roads[r].capacity_vehicles for r in self.road_ids],
                    destination_demand_vehicles=[destinations[r] for r in self.road_ids],
                    lane_vehicles=[counts[lane] for lane in self.lane_ids],
                    estimated_lane_storage_ratio=[min(1., counts[lane] * self.roads[self.lane_road[lane]].lane_count /
                                                         self.roads[self.lane_road[lane]].capacity_vehicles)
                                                  for lane in self.lane_ids],
                    lane_open=[self.access.get(lane) for lane in self.lane_ids],
                    road_open=[self.road_open(r) for r in self.road_ids],
                    flow_veh_per_h=vector("flow"), occupancy_ratio=vector("occupancy"),
                    speed_mps=vector("speed"), queue_vehicles=vector("queue"), travel_time_s=vector("cost"),
                    residual_capacity_vehicles=vector("residual"), speed_deficit_ratio=vector("congestion"),
                    congestion_pressure=congestion_pressure,
                    downstream_congestion_risk=downstream_risk,
                    predicted_spillback=predicted_spillback,
                    network_mean_speed_mps=(sum(active_speeds) / len(active_speeds)) if active_speeds else None,
                    total_active_vehicles=len(active_speeds),
                    signal_state={row.junction_id: row.state_string for row in s.signal_states})

    def road_open(self, rid):
        statuses = [self.access.get(lane.lane_id) for lane in self.roads[rid].lanes]
        if any(statuses):
            return True
        return None if None in statuses else False
