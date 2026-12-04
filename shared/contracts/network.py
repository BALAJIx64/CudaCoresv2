"""Directed, lane-aware road network and signal plan contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from shared.constants import JunctionType, MAX_MANAGED_JUNCTIONS, SCHEMA_VERSION, VehicleClass


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Point3D(StrictModel):
    x_m: float
    y_m: float
    z_m: float = 0.0


class JunctionDef(StrictModel):
    junction_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    junction_type: JunctionType
    is_managed: bool = False
    position: Point3D
    has_signal: bool = True


class LaneDef(StrictModel):
    lane_id: str = Field(min_length=1, max_length=80)
    index: int = Field(ge=0)
    width_m: float = Field(gt=0, le=10.0)
    speed_limit_mps: float = Field(gt=0, le=50.0)
    geometry: list[Point3D] = Field(min_length=2)
    allowed_classes: list[VehicleClass] = Field(min_length=1)


class RoadSegmentDef(StrictModel):
    road_id: str = Field(min_length=1, max_length=80)
    from_junction_id: str = Field(min_length=1, max_length=64)
    to_junction_id: str = Field(min_length=1, max_length=64)
    length_m: float = Field(gt=0)
    speed_limit_mps: float = Field(gt=0, le=50.0)
    lane_count: int = Field(ge=1, le=8)
    capacity_vehicles: int = Field(ge=1)
    is_one_way: bool = True
    lanes: list[LaneDef] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_lanes(self) -> RoadSegmentDef:
        if len(self.lanes) != self.lane_count:
            raise ValueError(f"Road {self.road_id}: lane_count ({self.lane_count}) != len(lanes) ({len(self.lanes)})")
        if self.from_junction_id == self.to_junction_id:
            raise ValueError(f"Road {self.road_id}: self-loop roads are invalid")
        lane_ids = [lane.lane_id for lane in self.lanes]
        if len(set(lane_ids)) != len(lane_ids):
            raise ValueError(f"Road {self.road_id}: duplicate lane_id")
        return self


class TurnDef(StrictModel):
    movement_id: str = Field(min_length=1, max_length=120)
    junction_id: str = Field(min_length=1, max_length=64)
    from_road_id: str = Field(min_length=1, max_length=80)
    from_lane_id: str = Field(min_length=1, max_length=80)
    to_road_id: str = Field(min_length=1, max_length=80)
    to_lane_id: str = Field(min_length=1, max_length=80)
    allowed_classes: list[VehicleClass] = Field(min_length=1)


class SignalPhaseDef(StrictModel):
    phase_id: str = Field(min_length=1, max_length=64)
    movement_ids: list[str] = Field(min_length=1)
    min_green_s: float = Field(ge=3.0)
    max_green_s: float = Field(gt=3.0)
    default_green_s: float = Field(ge=3.0)
    yellow_s: float = Field(ge=1.0, le=10.0)
    all_red_s: float = Field(ge=0.0, le=10.0)

    @model_validator(mode="after")
    def validate_bounds(self) -> SignalPhaseDef:
        if not (self.min_green_s <= self.default_green_s <= self.max_green_s):
            raise ValueError(f"Phase {self.phase_id}: default_green_s must lie within [min_green_s, max_green_s]")
        return self


class PhaseTransitionDef(StrictModel):
    from_phase_id: str = Field(min_length=1, max_length=64)
    to_phase_id: str = Field(min_length=1, max_length=64)


class SignalGroupDef(StrictModel):
    junction_id: str = Field(min_length=1, max_length=64)
    phases: list[SignalPhaseDef] = Field(min_length=1)
    valid_transitions: list[PhaseTransitionDef] = Field(default_factory=list)


class SignalPlanEntry(StrictModel):
    junction_id: str = Field(min_length=1, max_length=64)
    phase_id: str = Field(min_length=1, max_length=64)
    green_duration_s: float = Field(ge=3.0)


class SignalPlan(StrictModel):
    plan_id: str = Field(min_length=1, max_length=64)
    network_id: str = Field(min_length=1, max_length=64)
    entries: list[SignalPlanEntry] = Field(min_length=1)


class NetworkDefinition(StrictModel):
    network_id: str = Field(min_length=1, max_length=64)
    schema_version: str = Field(default=SCHEMA_VERSION)
    coordinate_system: Literal["local_cartesian_meters_z_up"] = "local_cartesian_meters_z_up"
    distance_unit: Literal["m"] = "m"
    speed_unit: Literal["m/s"] = "m/s"
    time_unit: Literal["s"] = "s"
    junctions: list[JunctionDef] = Field(min_length=1)
    roads: list[RoadSegmentDef] = Field(min_length=1)
    permitted_turns: list[TurnDef] = Field(min_length=1)
    signal_groups: list[SignalGroupDef] = Field(default_factory=list)
    entry_gateways: list[str] = Field(min_length=1)
    exit_gateways: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_graph(self) -> NetworkDefinition:
        junction_map = {j.junction_id: j for j in self.junctions}
        if len(junction_map) != len(self.junctions):
            raise ValueError("Duplicate junction_id in NetworkDefinition")

        managed_count = sum(1 for j in self.junctions if j.is_managed)
        if managed_count > MAX_MANAGED_JUNCTIONS:
            raise ValueError(f"At most {MAX_MANAGED_JUNCTIONS} managed junctions are permitted, got {managed_count}")

        road_map = {r.road_id: r for r in self.roads}
        if len(road_map) != len(self.roads):
            raise ValueError("Duplicate road_id in NetworkDefinition")

        lane_to_road: dict[str, str] = {}
        for road in self.roads:
            if road.from_junction_id not in junction_map or road.to_junction_id not in junction_map:
                raise ValueError(f"Road {road.road_id} references unknown junction")
            for lane in road.lanes:
                if lane.lane_id in lane_to_road:
                    raise ValueError(f"Duplicate lane_id across network: {lane.lane_id}")
                lane_to_road[lane.lane_id] = road.road_id

        movement_ids: set[str] = set()
        for turn in self.permitted_turns:
            if turn.junction_id not in junction_map:
                raise ValueError(f"Turn {turn.movement_id} references unknown junction {turn.junction_id}")
            if turn.from_road_id not in road_map or turn.to_road_id not in road_map:
                raise ValueError(f"Turn {turn.movement_id} references unknown road")
            if lane_to_road.get(turn.from_lane_id) != turn.from_road_id:
                raise ValueError(f"Turn {turn.movement_id}: from_lane_id {turn.from_lane_id} not on {turn.from_road_id}")
            if lane_to_road.get(turn.to_lane_id) != turn.to_road_id:
                raise ValueError(f"Turn {turn.movement_id}: to_lane_id {turn.to_lane_id} not on {turn.to_road_id}")
            if road_map[turn.from_road_id].to_junction_id != turn.junction_id:
                raise ValueError(f"Turn {turn.movement_id}: from_road does not enter {turn.junction_id}")
            if road_map[turn.to_road_id].from_junction_id != turn.junction_id:
                raise ValueError(f"Turn {turn.movement_id}: to_road does not exit {turn.junction_id}")
            if turn.movement_id in movement_ids:
                raise ValueError(f"Duplicate movement_id: {turn.movement_id}")
            movement_ids.add(turn.movement_id)

        for sg in self.signal_groups:
            if sg.junction_id not in junction_map:
                raise ValueError(f"SignalGroup references unknown junction {sg.junction_id}")
            phase_ids = {p.phase_id for p in sg.phases}
            for phase in sg.phases:
                for mid in phase.movement_ids:
                    if mid not in movement_ids:
                        raise ValueError(f"Signal phase {phase.phase_id} references unknown movement {mid}")
            for tr in sg.valid_transitions:
                if tr.from_phase_id not in phase_ids or tr.to_phase_id not in phase_ids:
                    raise ValueError(f"SignalGroup {sg.junction_id} transition references unknown phase")

        for gid in self.entry_gateways + self.exit_gateways:
            if gid not in road_map:
                raise ValueError(f"Gateway references unknown road_id {gid}")

        return self

    def validate_route(self, road_ids: list[str], vehicle_class: VehicleClass | None = None) -> tuple[bool, str]:
        if not road_ids:
            return False, "Route must contain at least one road"
        road_map = {r.road_id: r for r in self.roads}
        for rid in road_ids:
            if rid not in road_map:
                return False, f"Unknown road_id in route: {rid}"
        turns_by_pair: dict[tuple[str, str], list[TurnDef]] = {}
        for t in self.permitted_turns:
            turns_by_pair.setdefault((t.from_road_id, t.to_road_id), []).append(t)
        for idx in range(len(road_ids) - 1):
            pair = (road_ids[idx], road_ids[idx + 1])
            turns = turns_by_pair.get(pair)
            if not turns:
                return False, f"Prohibited or disconnected turn: {pair[0]} -> {pair[1]}"
            if vehicle_class is not None and not any(vehicle_class in t.allowed_classes for t in turns):
                return False, f"Turn {pair[0]} -> {pair[1]} prohibited for vehicle class {vehicle_class.value}"
        return True, "Valid route"
