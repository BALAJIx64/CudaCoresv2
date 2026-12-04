"""Run-scoped observation store with temporal aggregation and junction state."""
from collections import Counter, defaultdict, deque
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


@dataclass(frozen=True)
class RoadTemporalStats:
    instantaneous_vehicles: int
    interval_arrivals: int
    interval_departures: int
    rolling_arrival_rate_veh_h: float | None
    rolling_departure_rate_veh_h: float | None
    windowed_flow_veh_h: float | None
    avg_waiting_time_s: float | None
    lane_changes: int
    discontinuities: int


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
        self.junctions = {j.junction_id: j for j in self.network.junctions}
        self._incoming_roads = defaultdict(list)
        self._outgoing_roads = defaultdict(list)
        self._junction_movements = defaultdict(list)
        for r in self.roads.values():
            self._outgoing_roads[r.from_junction_id].append(r.road_id)
            self._incoming_roads[r.to_junction_id].append(r.road_id)
        for t in self.movements.values():
            self._junction_movements[t.junction_id].append(t.movement_id)
        self._road_degree = {
            rid: (len(self._incoming_roads[r.from_junction_id]), len(self._outgoing_roads[r.to_junction_id]))
            for rid, r in self.roads.items()
        }
        self._prev_vehicles: dict[str, tuple[str, str]] = {}
        self._vehicle_wait_s: dict[str, float] = {}
        self._last_sim_time_s: float | None = None
        self._road_arrival_events: dict[str, deque[tuple[float, int]]] = defaultdict(lambda: deque(maxlen=240))
        self._road_departure_events: dict[str, deque[tuple[float, int]]] = defaultdict(lambda: deque(maxlen=240))
        self.temporal: dict[str, RoadTemporalStats] = {}
        self.junction_observations: dict[str, dict] = {}
        self._ml_history: deque[tuple[float, dict[str, dict]]] = deque(maxlen=600)
        self._window_s = 30.0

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
        self._update_temporal_and_junctions(s)
        return True

    def _update_temporal_and_junctions(self, s: TrafficSnapshot) -> None:
        now = s.simulation_time_s
        dt = 0.0 if self._last_sim_time_s is None else max(0.0, now - self._last_sim_time_s)
        self._last_sim_time_s = now

        arrivals = Counter()
        departures = Counter()
        lane_changes = Counter()
        discontinuities = Counter()
        active_by_road: dict[str, list] = defaultdict(list)
        cur_vehicles: dict[str, tuple[str, str]] = {}

        for v in s.vehicles:
            if v.state == "arrived":
                continue
            cur_vehicles[v.vehicle_id] = (v.road_id, v.lane_id)
            active_by_road[v.road_id].append(v)
            if v.speed_mps < 0.25:
                self._vehicle_wait_s[v.vehicle_id] = self._vehicle_wait_s.get(v.vehicle_id, 0.0) + dt
            else:
                self._vehicle_wait_s.setdefault(v.vehicle_id, 0.0)

            prev = self._prev_vehicles.get(v.vehicle_id)
            if prev is None:
                # Newly spawned or newly observed vehicle on this road.
                arrivals[v.road_id] += 1
            else:
                prev_road, prev_lane = prev
                if prev_road != v.road_id:
                    arrivals[v.road_id] += 1
                    departures[prev_road] += 1
                    if not self.lanes.has_edge(prev_lane, v.lane_id) and self.roads[prev_road].to_junction_id != self.roads[v.road_id].from_junction_id:
                        discontinuities[v.road_id] += 1
                elif prev_lane != v.lane_id:
                    lane_changes[v.road_id] += 1

        for vid, (prev_road, _) in self._prev_vehicles.items():
            if vid not in cur_vehicles:
                departures[prev_road] += 1
                self._vehicle_wait_s.pop(vid, None)
        self._prev_vehicles = cur_vehicles

        cutoff = now - self._window_s
        elapsed_window = min(self._window_s, max(dt, now - self.history[0][0]) if self.history else dt)
        temporal: dict[str, RoadTemporalStats] = {}
        ml_frame: dict[str, dict] = {}
        sig_by_junc = {sig.junction_id: sig for sig in s.signal_states}
        jstate_by_junc = {js.junction_id: js for js in s.junction_states}

        for rid in self.road_ids:
            arr_q = self._road_arrival_events[rid]
            dep_q = self._road_departure_events[rid]
            if arrivals[rid]:
                arr_q.append((now, arrivals[rid]))
            if departures[rid]:
                dep_q.append((now, departures[rid]))
            while arr_q and arr_q[0][0] < cutoff:
                arr_q.popleft()
            while dep_q and dep_q[0][0] < cutoff:
                dep_q.popleft()
            arr_rate = (sum(c for _, c in arr_q) * 3600.0 / elapsed_window) if elapsed_window > 0 else None
            dep_rate = (sum(c for _, c in dep_q) * 3600.0 / elapsed_window) if elapsed_window > 0 else None
            vehs = active_by_road.get(rid, [])
            avg_wait = (
                sum(self._vehicle_wait_s.get(v.vehicle_id, 0.0) for v in vehs) / len(vehs)
                if vehs else 0.0
            )
            temporal[rid] = RoadTemporalStats(
                instantaneous_vehicles=len(vehs),
                interval_arrivals=arrivals[rid],
                interval_departures=departures[rid],
                rolling_arrival_rate_veh_h=round(arr_rate, 2) if arr_rate is not None else None,
                rolling_departure_rate_veh_h=round(dep_rate, 2) if dep_rate is not None else None,
                windowed_flow_veh_h=round(dep_rate, 2) if dep_rate is not None else None,
                avg_waiting_time_s=round(avg_wait, 3),
                lane_changes=lane_changes[rid],
                discontinuities=discontinuities[rid],
            )
            rd = self.readings.get(rid)
            to_j = self.roads[rid].to_junction_id
            jstate = jstate_by_junc.get(to_j)
            sig = sig_by_junc.get(to_j)
            in_deg, out_deg = self._road_degree[rid]
            ml_frame[rid] = {
                "run_id": s.run_id,
                "simulation_time_s": now,
                "road_id": rid,
                "instantaneous_vehicles": len(vehs),
                "interval_arrivals": arrivals[rid],
                "interval_departures": departures[rid],
                "arrival_rate_veh_h": temporal[rid].rolling_arrival_rate_veh_h,
                "departure_rate_veh_h": temporal[rid].rolling_departure_rate_veh_h,
                "queue_vehicles": rd.queue if rd else None,
                "speed_mps": rd.speed if rd else None,
                "occupancy_ratio": rd.occupancy if rd else None,
                "flow_veh_per_h": rd.flow if rd else None,
                "residual_capacity": rd.residual if rd else None,
                "signal_phase": jstate.active_phase_id if jstate else (sig.phase_id if sig else None),
                "in_degree": in_deg,
                "out_degree": out_deg,
                "capacity_vehicles": self.roads[rid].capacity_vehicles,
                "is_mock": s.is_mock,
            }
        self.temporal = temporal
        if self._ml_history and self._ml_history[-1][0] == now:
            self._ml_history.pop()
        self._ml_history.append((now, ml_frame))

        j_obs: dict[str, dict] = {}
        for jid in self.junction_ids:
            jdef = self.junctions[jid]
            inc = sorted(self._incoming_roads.get(jid, ()))
            out = sorted(self._outgoing_roads.get(jid, ()))
            lanes = sorted({l.lane_id for rid in inc + out for l in self.roads[rid].lanes})
            inc_vehs = [v for rid in inc for v in active_by_road.get(rid, ())]
            queues = [self.readings[r].queue for r in inc if r in self.readings and self.readings[r].queue is not None]
            speeds = [self.readings[r].speed for r in inc if r in self.readings and self.readings[r].speed is not None]
            occs = [self.readings[r].occupancy for r in inc if r in self.readings and self.readings[r].occupancy is not None]
            ds_res = [self.readings[r].residual for r in out if r in self.readings and self.readings[r].residual is not None]
            jstate = jstate_by_junc.get(jid)
            sig = sig_by_junc.get(jid)
            j_obs[jid] = {
                "junction_id": jid,
                "name": jdef.name,
                "is_managed": jdef.is_managed,
                "junction_type": jdef.junction_type.value,
                "incoming_road_ids": inc,
                "outgoing_road_ids": out,
                "lane_ids": lanes,
                "permitted_movements": sorted(self._junction_movements.get(jid, ())),
                "vehicle_count": len(inc_vehs),
                "arrival_count": sum(temporal[r].interval_arrivals for r in inc if r in temporal),
                "departure_count": sum(temporal[r].interval_departures for r in inc if r in temporal),
                "rolling_arrival_rate_veh_h": round(sum(temporal[r].rolling_arrival_rate_veh_h or 0.0 for r in inc), 2),
                "rolling_departure_rate_veh_h": round(sum(temporal[r].rolling_departure_rate_veh_h or 0.0 for r in inc), 2),
                "queue_length_vehicles": sum(queues) if queues else None,
                "avg_speed_mps": round(sum(speeds) / len(speeds), 3) if speeds else None,
                "occupancy_ratio": round(max(occs), 4) if occs else None,
                "waiting_time_s": round(
                    sum(self._vehicle_wait_s.get(v.vehicle_id, 0.0) for v in inc_vehs) / len(inc_vehs), 3
                ) if inc_vehs else 0.0,
                "active_phase_id": jstate.active_phase_id if jstate else (sig.phase_id if sig else None),
                "phase_elapsed_s": jstate.phase_elapsed_s if jstate else None,
                "phase_remaining_s": jstate.phase_remaining_s if jstate else None,
                "signal_state": sig.state_string if sig else None,
                "downstream_capacity_vehicles": sum(ds_res) if ds_res else None,
                "emergency_vehicles_present": [
                    v.vehicle_id for v in inc_vehs if v.vehicle_class in ("ambulance", "police")
                ],
                "simulation_time_s": now,
                "valid": bool(queues or speeds or not inc),
            }
        self.junction_observations = j_obs

    def export_ml_records(self, horizons: tuple[float, ...] = (10.0, 30.0, 60.0)) -> list[dict]:
        """Return timestamped feature windows paired with separately keyed future targets when elapsed."""
        entries = list(self._ml_history)
        records: list[dict] = []
        for idx, (t0, frame) in enumerate(entries):
            for rid, feats in frame.items():
                targets: dict[str, dict | None] = {}
                for h in horizons:
                    target_time = t0 + h
                    future = next((f[rid] for tf, f in entries[idx + 1:] if tf >= target_time and rid in f), None)
                    targets[f"{int(h)}s"] = (
                        {
                            "observed_at_s": future["simulation_time_s"],
                            "queue_vehicles": future["queue_vehicles"],
                            "speed_mps": future["speed_mps"],
                            "occupancy_ratio": future["occupancy_ratio"],
                        }
                        if future is not None
                        else None
                    )
                records.append({"features": feats, "targets": targets})
        return records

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
