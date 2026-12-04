"""Simulation telemetry, vehicle state, and ground-truth incident contracts."""

from __future__ import annotations

from pydantic import Field, model_validator

from shared.constants import (
    IncidentSeverity,
    IncidentStatus,
    IncidentType,
    ManagementMode,
    SCHEMA_VERSION,
    VehicleClass,
    VehicleLifecycleState,
)
from shared.contracts.network import Point3D, StrictModel


class VehicleState(StrictModel):
    vehicle_id: str = Field(min_length=1, max_length=64)
    vehicle_class: VehicleClass
    position: Point3D
    heading_deg: float = Field(ge=0.0, lt=360.0)
    speed_mps: float = Field(ge=0.0)
    acceleration_mps2: float
    road_id: str = Field(min_length=1, max_length=80)
    lane_id: str = Field(min_length=1, max_length=80)
    destination_road_id: str = Field(min_length=1, max_length=80)
    remaining_route: list[str] = Field(default_factory=list)
    state: VehicleLifecycleState
    simulation_time_s: float = Field(ge=0.0)


class RoadState(StrictModel):
    road_id: str = Field(min_length=1, max_length=80)
    queue_length_vehicles: int | None = Field(default=None, ge=0)
    flow_veh_per_h: float | None = Field(default=None, ge=0.0)
    occupancy_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    avg_speed_mps: float | None = Field(default=None, ge=0.0)
    observable: bool = True


class JunctionState(StrictModel):
    junction_id: str = Field(min_length=1, max_length=64)
    active_phase_id: str | None = None
    phase_elapsed_s: float = Field(ge=0.0)
    phase_remaining_s: float | None = Field(default=None, ge=0.0)


class SignalState(StrictModel):
    junction_id: str = Field(min_length=1, max_length=64)
    phase_id: str = Field(min_length=1, max_length=64)
    state_string: str = Field(min_length=1)


class TrafficSnapshot(StrictModel):
    run_id: str = Field(min_length=1, max_length=64)
    network_id: str = Field(min_length=1, max_length=64)
    schema_version: str = Field(default=SCHEMA_VERSION)
    sequence: int = Field(ge=0)
    simulation_time_s: float = Field(ge=0.0)
    management_mode: ManagementMode
    mode_epoch: int = Field(ge=0)
    vehicles: list[VehicleState] = Field(default_factory=list)
    road_states: list[RoadState] = Field(default_factory=list)
    junction_states: list[JunctionState] = Field(default_factory=list)
    signal_states: list[SignalState] = Field(default_factory=list)
    is_mock: bool = False


class IncidentRequest(StrictModel):
    incident_type: IncidentType
    affected_road_ids: list[str] = Field(default_factory=list)
    affected_lane_ids: list[str] = Field(default_factory=list)
    affected_junction_ids: list[str] = Field(default_factory=list)
    severity: IncidentSeverity
    duration_s: float | None = Field(default=None, gt=0.0)
    cause_label: str = Field(min_length=1, max_length=120)


class IncidentGroundTruth(StrictModel):
    """Private simulation and evaluation record. Never expose cause_label to agent observations."""

    incident_id: str = Field(min_length=1, max_length=64)
    incident_type: IncidentType
    affected_road_ids: list[str] = Field(default_factory=list)
    affected_lane_ids: list[str] = Field(default_factory=list)
    affected_junction_ids: list[str] = Field(default_factory=list)
    activated_at_s: float = Field(ge=0.0)
    severity: IncidentSeverity
    status: IncidentStatus
    resolved_at_s: float | None = Field(default=None, ge=0.0)
    cause_label: str = Field(min_length=1, max_length=120)

    @model_validator(mode="after")
    def check_lifecycle(self) -> IncidentGroundTruth:
        if self.resolved_at_s is not None and self.resolved_at_s < self.activated_at_s:
            raise ValueError("resolved_at_s cannot precede activated_at_s")
        return self
