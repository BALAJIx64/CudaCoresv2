"""Pydantic models for the shared JSON contract in docs/API_CONTRACT.md."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .topology import EDGE_ENDPOINTS, JUNCTION_COORDINATES, MOVEMENT_JUNCTIONS

Identifier = Annotated[str, StringConstraints(min_length=1)]
NonnegativeInt = Annotated[int, Field(ge=0)]
NonnegativeNumber = Annotated[float, Field(ge=0)]
PositiveInt = Annotated[int, Field(gt=0)]
PositiveNumber = Annotated[float, Field(gt=0)]
JunctionId = Literal["A", "B", "C", "D"]
Mode = Literal["baseline", "ai"]
Status = Literal["idle", "running", "paused", "completed", "stopped", "error"]


def validate_edge_id(edge_id: str) -> str:
    if edge_id not in EDGE_ENDPOINTS:
        raise ValueError(f"unknown topology edge {edge_id!r}")
    return edge_id


EdgeId = Annotated[str, AfterValidator(validate_edge_id)]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class DirectionalFlow(ContractModel):
    edge_id: EdgeId
    vehicles_per_min: NonnegativeNumber | None


class Observation(ContractModel):
    timestamp_s: NonnegativeNumber
    window_s: PositiveNumber
    vehicle_count: NonnegativeInt | None
    stationary_vehicles: NonnegativeInt | None
    incoming_vehicles_per_min: NonnegativeNumber | None
    outgoing_vehicles_per_min: NonnegativeNumber | None
    directional_flows: list[DirectionalFlow]
    incident_suspected: bool
    incident_reason: str | None


class PerceptionOutput(ContractModel):
    junction_id: JunctionId
    source: Literal["recorded_video"]
    duration_s: NonnegativeNumber
    observations: list[Observation]
    annotated_video_path: str | None
    warnings: list[str]

    @model_validator(mode="after")
    def validate_observations(self) -> Self:
        for observation in self.observations:
            if observation.timestamp_s > self.duration_s:
                raise ValueError("observation timestamp is past the end of the video")
            for flow in observation.directional_flows:
                if self.junction_id not in EDGE_ENDPOINTS[flow.edge_id]:
                    raise ValueError("directional flow edge must meet the observed junction")
        return self


class PerceptionResponse(PerceptionOutput):
    annotated_video_url: str | None = None


class Demand(ContractModel):
    origin_edge: EdgeId
    destination_edge: EdgeId
    vehicles_per_min: NonnegativeNumber


class ScenarioIncident(ContractModel):
    incident_id: Identifier
    edge_id: EdgeId
    start_s: NonnegativeInt
    end_s: PositiveInt
    capacity_factor: Annotated[float, Field(ge=0, le=1)]

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        if self.end_s <= self.start_s:
            raise ValueError("incident end_s must be greater than start_s")
        return self


class ScenarioConfig(ContractModel):
    scenario_id: Identifier
    mode: Mode
    seed: NonnegativeInt
    duration_s: PositiveInt
    demand: list[Demand]
    incidents: list[ScenarioIncident]


class Metrics(ContractModel):
    active_vehicles: NonnegativeInt | None
    completed_trips: NonnegativeInt | None
    total_waiting_vehicle_s: NonnegativeNumber | None
    max_queue_vehicles: NonnegativeInt | None
    departed_vehicles: NonnegativeInt | None
    pending_departures: NonnegativeInt | None


class JunctionState(ContractModel):
    junction_id: JunctionId
    x: float
    y: float
    queue_length: NonnegativeInt | None
    signal_phase_id: Identifier | None
    incoming_flow_per_min: NonnegativeNumber | None
    outgoing_flow_per_min: NonnegativeNumber | None

    @model_validator(mode="after")
    def validate_coordinates(self) -> Self:
        if (self.x, self.y) != JUNCTION_COORDINATES[self.junction_id]:
            raise ValueError("junction coordinates do not match the shared topology")
        return self


class EdgeState(ContractModel):
    edge_id: EdgeId
    from_node: Identifier
    to_node: Identifier
    queue_length: NonnegativeInt | None
    vehicle_count: NonnegativeInt | None
    storage_capacity_vehicles: NonnegativeInt | None
    incoming_flow_per_min: NonnegativeNumber | None
    outgoing_flow_per_min: NonnegativeNumber | None
    incident_active: bool

    @model_validator(mode="after")
    def validate_endpoints(self) -> Self:
        if (self.from_node, self.to_node) != EDGE_ENDPOINTS[self.edge_id]:
            raise ValueError("edge endpoints do not match the shared topology")
        return self


class VehicleState(ContractModel):
    vehicle_id: Identifier
    x: float | None
    y: float | None
    edge_id: EdgeId | None
    speed_mps: NonnegativeNumber | None


class IncidentState(ContractModel):
    incident_id: Identifier
    edge_id: EdgeId
    junction_id: JunctionId
    status: Literal["scheduled", "active", "cleared"]

    @model_validator(mode="after")
    def validate_junction(self) -> Self:
        if self.junction_id not in EDGE_ENDPOINTS[self.edge_id]:
            raise ValueError("incident edge must meet the reported junction")
        return self


class SignalOption(ContractModel):
    junction_id: JunctionId
    phase_id: Identifier
    movement_ids: Annotated[list[Identifier], Field(min_length=1)]
    min_green_s: PositiveInt
    max_green_s: PositiveInt
    current_green_s: PositiveInt

    @model_validator(mode="after")
    def validate_option(self) -> Self:
        if not self.min_green_s <= self.current_green_s <= self.max_green_s:
            raise ValueError("green duration must be within the advertised bounds")
        for movement_id in self.movement_ids:
            if MOVEMENT_JUNCTIONS.get(movement_id) != self.junction_id:
                raise ValueError("movement must be a connected, non-U-turn movement at the junction")
        return self


class RunStatus(ContractModel):
    run_id: Identifier
    status: Status


class SimulationState(RunStatus):
    simulation_time_s: NonnegativeInt
    mode: Mode
    junctions: list[JunctionState]
    edges: list[EdgeState]
    vehicles: list[VehicleState]
    incidents: list[IncidentState]
    signal_options: list[SignalOption]
    metrics: Metrics


class SetGreenDurationCommand(ContractModel):
    command_id: Identifier
    type: Literal["set_green_duration"]
    junction_id: JunctionId
    phase_id: Identifier
    duration_s: PositiveInt
    reason: str


class RerouteCommand(ContractModel):
    command_id: Identifier
    type: Literal["reroute"]
    vehicle_ids: Annotated[list[Identifier], Field(min_length=1)]
    edge_ids: Annotated[list[EdgeId], Field(min_length=1)]
    reason: str | None = None

    @model_validator(mode="after")
    def validate_route(self) -> Self:
        for first_id, second_id in zip(self.edge_ids, self.edge_ids[1:]):
            origin, junction = EDGE_ENDPOINTS[first_id]
            start, destination = EDGE_ENDPOINTS[second_id]
            if junction != start or origin == destination:
                raise ValueError("reroute edges must connect without U-turns")
        return self


Command = Annotated[SetGreenDurationCommand | RerouteCommand, Field(discriminator="type")]


class CommandResult(ContractModel):
    command_id: Identifier
    status: Literal["accepted", "rejected"]
    reason: str


class Decision(ContractModel):
    decision_id: Identifier
    command: Command
    requires_approval: bool
    reason: str
    status: Literal["proposed", "pending", "approved", "rejected", "applied", "failed"]


class AgentEvent(ContractModel):
    agent_id: Identifier
    message: str
    simulation_time_s: NonnegativeInt
    event_id: Identifier


class DecisionBatch(ContractModel):
    proposals: list[Decision]
    events: list[AgentEvent]


class HealthResponse(ContractModel):
    status: Literal["ok"]


class RunRequest(ContractModel):
    scenario_id: Identifier
    mode: Mode
    seed: NonnegativeInt


class DecisionApproval(ContractModel):
    approve: bool


class Comparison(ContractModel):
    baseline: Metrics
    ai: Metrics
    comparable: bool
    warnings: list[str]


class WebSocketMessage(ContractModel):
    run_id: Identifier
    sequence: NonnegativeInt


class StateMessage(WebSocketMessage):
    type: Literal["state"]
    payload: SimulationState

    @model_validator(mode="after")
    def validate_run_id(self) -> Self:
        if self.payload.run_id != self.run_id:
            raise ValueError("WebSocket envelope and payload run_id must match")
        return self


class EventMessage(WebSocketMessage):
    type: Literal["event"]
    payload: AgentEvent


class DecisionMessage(WebSocketMessage):
    type: Literal["decision"]
    payload: Decision


class MetricsMessage(WebSocketMessage):
    type: Literal["metrics"]
    payload: Metrics


class StatusPayload(ContractModel):
    status: Status
    run_id: Identifier | None = None


class StatusMessage(WebSocketMessage):
    type: Literal["status"]
    payload: StatusPayload

    @model_validator(mode="after")
    def validate_run_id(self) -> Self:
        if self.payload.run_id is not None and self.payload.run_id != self.run_id:
            raise ValueError("WebSocket envelope and payload run_id must match")
        return self


WebSocketEnvelope = Annotated[
    StateMessage | EventMessage | DecisionMessage | MetricsMessage | StatusMessage,
    Field(discriminator="type"),
]
