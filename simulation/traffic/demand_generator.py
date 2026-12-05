"""Deterministic OD-based continuous vehicle demand & legal route generator."""

from __future__ import annotations

import random
from dataclasses import dataclass

import networkx as nx

from shared.constants import VehicleClass
from shared.contracts import NetworkDefinition

VTYPE_DEFINITIONS = """
  <vType id="car" vClass="passenger" accel="2.6" decel="4.5" length="4.5" width="1.8" maxSpeed="16.67" sigma="0.4" color="0.2,0.6,0.95"/>
  <vType id="bus" vClass="bus" accel="1.4" decel="3.5" length="11.0" width="2.5" maxSpeed="13.89" sigma="0.3" color="0.95,0.7,0.1"/>
  <vType id="lorry" vClass="truck" accel="1.2" decel="3.2" length="9.5" width="2.5" maxSpeed="13.89" sigma="0.3" color="0.65,0.45,0.3"/>
  <vType id="police" vClass="authority" accel="3.2" decel="5.0" length="4.8" width="1.9" maxSpeed="22.22" sigma="0.2" color="0.1,0.3,0.9"/>
  <vType id="ambulance" vClass="emergency" accel="3.2" decel="5.0" length="5.5" width="2.1" maxSpeed="22.22" sigma="0.2" color="0.95,0.2,0.2"/>
"""


@dataclass(frozen=True)
class TripSpec:
    vehicle_class: VehicleClass
    route_road_ids: tuple[str, ...]
    origin_road_id: str
    destination_road_id: str


class DemandGenerator:
    """Generates legal, deterministic, distributed trips across the urban district."""

    def __init__(
        self,
        network: NetworkDefinition,
        seed: int = 42,
        target_active_vehicles: int = 150,
    ) -> None:
        self._network = network
        self._rng = random.Random(seed)
        self._target_active = target_active_vehicles
        self._road_map = {r.road_id: r for r in network.roads}
        self._spawn_counter = 0
        self._rr_idx = 0
        self._surge_roads: dict[str, float] = {}

        self._class_graphs: dict[VehicleClass, nx.DiGraph] = {}
        self._od_pools: dict[VehicleClass, list[tuple[str, ...]]] = {}
        self._od_by_origin: dict[VehicleClass, list[list[tuple[str, ...]]]] = {}
        self._build_graphs_and_pools()

    def _build_graphs_and_pools(self) -> None:
        for vclass in VehicleClass:
            g = nx.DiGraph()
            for r in self._network.roads:
                if any(vclass in lane.allowed_classes for lane in r.lanes):
                    g.add_node(r.road_id, weight=r.length_m / max(r.speed_limit_mps, 1.0))
            for t in self._network.permitted_turns:
                if vclass in t.allowed_classes and t.from_road_id in g and t.to_road_id in g:
                    w = self._road_map[t.from_road_id].length_m / max(self._road_map[t.from_road_id].speed_limit_mps, 1.0)
                    g.add_edge(t.from_road_id, t.to_road_id, weight=w)
            self._class_graphs[vclass] = g

            pool: list[tuple[str, ...]] = []
            by_origin: dict[str, list[tuple[str, ...]]] = {}
            entries = [e for e in self._network.entry_gateways if e in g]
            exits = [x for x in self._network.exit_gateways if x in g]

            # Gateway -> Gateway OD pairs
            for orig in entries:
                for dest in exits:
                    if orig == dest:
                        continue
                    try:
                        path = nx.shortest_path(g, orig, dest, weight="weight")
                        if len(path) >= 2:
                            ok, _ = self._network.validate_route(path, vclass)
                            if ok:
                                tup = tuple(path)
                                pool.append(tup)
                                by_origin.setdefault(orig, []).append(tup)
                    except nx.NetworkXNoPath:
                        continue

            # Distributed internal district origins (prevents gateway insertion bottlenecks at 300 veh)
            internal_origins = [
                r.road_id
                for r in self._network.roads
                if r.road_id in g and r.road_id not in entries and r.road_id not in exits and r.length_m >= 120.0
            ]
            sampled_internal = internal_origins[:10]
            for orig in sampled_internal:
                for dest in exits[:4]:
                    if orig == dest:
                        continue
                    try:
                        path = nx.shortest_path(g, orig, dest, weight="weight")
                        if len(path) >= 3:
                            ok, _ = self._network.validate_route(path, vclass)
                            if ok:
                                tup = tuple(path)
                                pool.append(tup)
                                by_origin.setdefault(orig, []).append(tup)
                    except nx.NetworkXNoPath:
                        continue

            self._od_pools[vclass] = pool
            self._od_by_origin[vclass] = list(by_origin.values())

    def set_demand_surge(self, road_ids: list[str], multiplier: float) -> None:
        for rid in road_ids:
            if multiplier <= 1.0:
                self._surge_roads.pop(rid, None)
            else:
                self._surge_roads[rid] = multiplier

    def clear_demand_surges(self) -> None:
        self._surge_roads.clear()

    def next_vehicle_batch(
        self,
        in_system_count: int,
        max_spawn_per_step: int = 6,
        blocked_roads: set[str] | None = None,
    ) -> list[tuple[str, TripSpec]]:
        """Spawn vehicles smoothly based on total in-system vehicles (active + pending insertion)."""
        effective_target = self._target_active
        if self._surge_roads:
            effective_target = int(self._target_active * min(1.5, max(self._surge_roads.values()) * 0.65))

        deficit = effective_target - in_system_count
        if deficit <= 0:
            return []

        blocked = blocked_roads or set()
        to_spawn = min(max_spawn_per_step, deficit)
        batch: list[tuple[str, TripSpec]] = []

        for _ in range(to_spawn):
            vclass = self._pick_vehicle_class()
            groups = self._od_by_origin.get(vclass, [])
            pool = self._od_pools.get(vclass, [])
            if blocked:
                pool = [r for r in pool if r[0] not in blocked]
                groups = [
                    filtered
                    for b in groups
                    if (filtered := [r for r in b if r[0] not in blocked])
                ]
            if not pool:
                continue

            if self._surge_roads and self._rng.random() < 0.6:
                surge_pool = [r for r in pool if any(sr in r for sr in self._surge_roads)]
                route = self._rng.choice(surge_pool) if surge_pool else self._rng.choice(pool)
            elif groups:
                # Round-robin across origin buckets so spawns spread evenly over the entire city
                bucket = groups[self._rr_idx % len(groups)]
                self._rr_idx += 1
                route = self._rng.choice(bucket)
            else:
                route = self._rng.choice(pool)

            self._spawn_counter += 1
            vid = f"veh_{vclass.value}_{self._spawn_counter:05d}"
            batch.append(
                (
                    vid,
                    TripSpec(
                        vehicle_class=vclass,
                        route_road_ids=route,
                        origin_road_id=route[0],
                        destination_road_id=route[-1],
                    ),
                )
            )
        return batch

    def _pick_vehicle_class(self) -> VehicleClass:
        r = self._rng.random()
        if r < 0.68:
            return VehicleClass.CAR
        if r < 0.80:
            return VehicleClass.BUS
        if r < 0.92:
            return VehicleClass.LORRY
        if r < 0.96:
            return VehicleClass.POLICE
        return VehicleClass.AMBULANCE

    def find_alternative_route(
        self,
        from_road_id: str,
        to_road_id: str,
        vclass: VehicleClass,
        blocked_roads: set[str],
    ) -> list[str] | None:
        base_g = self._class_graphs.get(vclass)
        if base_g is None or from_road_id not in base_g or to_road_id not in base_g:
            return None
        g = base_g.copy()
        for br in blocked_roads:
            if br != from_road_id and br != to_road_id and br in g:
                g.remove_node(br)
        try:
            path = nx.shortest_path(g, from_road_id, to_road_id, weight="weight")
            ok, _ = self._network.validate_route(path, vclass)
            return path if ok else None
        except nx.NetworkXNoPath:
            return None
