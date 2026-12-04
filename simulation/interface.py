"""Engine-neutral simulator interface and capability discovery for Brain V2."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import Field

from shared.constants import ManagementMode
from shared.contracts import (
    CommandAcknowledgement,
    IncidentGroundTruth,
    IncidentRequest,
    NetworkDefinition,
    SignalPlan,
    SimulatorCommand,
    TrafficSnapshot,
)
from shared.contracts.network import StrictModel


class EngineCapabilities(StrictModel):
    engine_name: str = Field(min_length=1, max_length=64)
    engine_version: str = Field(min_length=1, max_length=64)
    is_mock: bool = False
    supports_vehicle_rerouting: bool = False
    supports_signal_timing: bool = False
    supports_emergency_priority: bool = False
    supports_incidents: bool = False
    supports_live_pause_resume: bool = False


class SimulationConfig(StrictModel):
    run_id: str = Field(min_length=1, max_length=64)
    network: NetworkDefinition
    seed: int = Field(default=42, ge=0)
    step_duration_s: float = Field(default=0.2, gt=0.0, le=1.0)
    initial_mode: ManagementMode = ManagementMode.MANUAL
    initial_signal_plan: SignalPlan | None = None


@runtime_checkable
class SimulatorEngine(Protocol):
    """Single-owner authoritative traffic state interface."""

    def get_capabilities(self) -> EngineCapabilities: ...

    def initialize(self, config: SimulationConfig) -> None: ...

    def start(self) -> None: ...

    def pause(self) -> None: ...

    def resume(self) -> None: ...

    def step(self) -> TrafficSnapshot: ...

    def stop(self) -> None: ...

    def reset(self) -> None: ...

    def get_network(self) -> NetworkDefinition: ...

    def get_snapshot(self) -> TrafficSnapshot: ...

    def set_management_mode(self, mode: ManagementMode) -> int: ...

    def set_manual_signal_plan(self, plan: SignalPlan) -> None: ...

    def submit_command(self, command: SimulatorCommand) -> CommandAcknowledgement: ...

    def get_command_status(self, command_id: str) -> CommandAcknowledgement | None: ...

    def create_incident(self, request: IncidentRequest) -> IncidentGroundTruth: ...

    def clear_incident(self, incident_id: str) -> IncidentGroundTruth: ...
