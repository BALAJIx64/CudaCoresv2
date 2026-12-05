"""Multi-agent observations, messages, commands, acknowledgements, decisions, and metrics."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import Field, model_validator

from shared.constants import (
    AuthorizationStatus,
    CommandStatus,
    MessageType,
    TERMINAL_COMMAND_STATUSES,
    VALID_COMMAND_TRANSITIONS,
)
from shared.contracts.network import StrictModel
from shared.contracts.simulation import RoadState


class AgentObservation(StrictModel):
    """Agent-visible telemetry only. Privileged incident cause labels are strictly excluded."""

    observation_id: str = Field(min_length=1, max_length=64)
    agent_id: str = Field(min_length=1, max_length=64)
    junction_id: str | None = Field(default=None, min_length=1, max_length=64)
    simulation_time_s: float = Field(ge=0.0)
    local_road_states: list[RoadState] = Field(default_factory=list)
    abnormal_measurements: list[str] = Field(default_factory=list)
    observable_obstructions: list[str] = Field(default_factory=list)
    network_context: dict[str, Any] = Field(default_factory=dict)


class AgentMessage(StrictModel):
    message_id: str = Field(min_length=1, max_length=64)
    sender_agent_id: str = Field(min_length=1, max_length=64)
    recipient_id: str = Field(min_length=1, max_length=64)
    message_type: MessageType
    simulation_time_s: float = Field(ge=0.0)
    correlation_id: str = Field(min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)
    evidence_refs: list[str] = Field(default_factory=list)


class InterventionProposal(StrictModel):
    proposal_id: str = Field(min_length=1, max_length=64)
    proposing_agent_id: str = Field(min_length=1, max_length=64)
    affected_road_ids: list[str] = Field(min_length=1)
    affected_junction_ids: list[str] = Field(min_length=1)
    action_type: Literal["reroute_vehicle", "set_signal_timing", "emergency_priority"]
    target_parameters: dict[str, Any] = Field(default_factory=dict)
    expected_benefit: str = Field(min_length=1, max_length=256)
    estimated_downstream_impact: str = Field(min_length=1, max_length=256)
    safety_constraints: list[str] = Field(min_length=1)
    supporting_observation_ids: list[str] = Field(min_length=1)
    expires_at_s: float = Field(gt=0.0)


class BaseSimulatorCommand(StrictModel):
    command_id: str = Field(min_length=1, max_length=64)
    run_id: str = Field(min_length=1, max_length=64)
    mode_epoch: int = Field(ge=0)
    issuing_component: str = Field(min_length=1, max_length=64)
    expected_state_sequence: int = Field(ge=0)
    expires_at_s: float = Field(gt=0.0)
    authorization_status: AuthorizationStatus


class RerouteVehicleCommand(BaseSimulatorCommand):
    command_type: Literal["reroute_vehicle"] = "reroute_vehicle"
    vehicle_id: str = Field(min_length=1, max_length=64)
    new_route_road_ids: list[str] = Field(min_length=1)


class SetSignalTimingCommand(BaseSimulatorCommand):
    command_type: Literal["set_signal_timing"] = "set_signal_timing"
    junction_id: str = Field(min_length=1, max_length=64)
    phase_id: str = Field(min_length=1, max_length=64)
    green_duration_s: float = Field(ge=3.0, le=180.0)


class EmergencyPriorityCommand(BaseSimulatorCommand):
    command_type: Literal["emergency_priority"] = "emergency_priority"
    vehicle_id: str = Field(min_length=1, max_length=64)
    corridor_junction_ids: list[str] = Field(min_length=1)
    target_phase_ids: dict[str, str] = Field(min_length=1)


SimulatorCommand = Annotated[
    Union[RerouteVehicleCommand, SetSignalTimingCommand, EmergencyPriorityCommand],
    Field(discriminator="command_type"),
]


class CommandAcknowledgement(StrictModel):
    command_id: str = Field(min_length=1, max_length=64)
    run_id: str = Field(min_length=1, max_length=64)
    status: CommandStatus
    applied_state: dict[str, Any] | None = None
    reason: str = Field(min_length=1, max_length=256)
    timestamp_s: float = Field(ge=0.0)

    @property
    def is_terminal(self) -> bool:
        return self.status in TERMINAL_COMMAND_STATUSES

    @staticmethod
    def is_valid_transition(current: CommandStatus, nxt: CommandStatus) -> bool:
        return nxt in VALID_COMMAND_TRANSITIONS[current]


class DecisionRecord(StrictModel):
    decision_id: str = Field(min_length=1, max_length=64)
    run_id: str = Field(min_length=1, max_length=64)
    simulation_time_s: float = Field(ge=0.0)
    agent_id: str = Field(min_length=1, max_length=64)
    observation_ids: list[str] = Field(min_length=1)
    forecasts: dict[str, float] = Field(default_factory=dict)
    candidate_alternatives: list[str] = Field(min_length=1)
    evaluation_scores: dict[str, float] = Field(default_factory=dict)
    rejected_alternatives: list[str] = Field(default_factory=list)
    rejection_reasons: dict[str, str] = Field(default_factory=dict)
    safety_checks: list[str] = Field(min_length=1)
    authorization_status: AuthorizationStatus
    selected_intervention: str = Field(min_length=1, max_length=120)
    command_id: str | None = None
    outcome: str | None = None


class EmergencyMetrics(StrictModel):
    active_emergency_vehicles: int = Field(ge=0)
    completed_emergency_trips: int = Field(ge=0)
    avg_emergency_delay_s: float | None = Field(default=None, ge=0.0)


class MetricsSnapshot(StrictModel):
    """Explicit metric definitions. None indicates unavailable or zero-denominator."""

    run_id: str = Field(min_length=1, max_length=64)
    simulation_time_s: float = Field(ge=0.0)
    sampling_window_s: float = Field(gt=0.0)
    active_vehicles: int = Field(ge=0)
    spawned_vehicles: int = Field(ge=0)
    completed_trips: int = Field(ge=0)
    avg_speed_mps: float | None = Field(default=None, ge=0.0)
    avg_waiting_time_s: float | None = Field(default=None, ge=0.0)
    max_queue_length_vehicles: int = Field(ge=0)
    throughput_veh_per_h: float | None = Field(default=None, ge=0.0)
    congestion_score: float | None = Field(default=None, ge=0.0, le=1.0)
    emergency_vehicle_metrics: EmergencyMetrics
    applied_interventions: int = Field(ge=0)
    safety_violations: int = Field(ge=0)
    is_mock: bool = False

    @model_validator(mode="after")
    def validate_denominators(self) -> MetricsSnapshot:
        if self.active_vehicles == 0 and self.avg_speed_mps is not None:
            raise ValueError("avg_speed_mps must be None when active_vehicles is 0")
        return self
