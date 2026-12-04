"""Versioned WebSocket event envelopes for Brain V2."""

from typing import Any, Literal

from pydantic import Field

from shared.constants import ManagementMode, SCHEMA_VERSION
from shared.contracts.network import StrictModel


class StreamEvent(StrictModel):
    event_id: str = Field(min_length=1, max_length=64)
    run_id: str = Field(min_length=1, max_length=64)
    schema_version: str = Field(default=SCHEMA_VERSION)
    sequence: int = Field(ge=0)
    simulation_time_s: float = Field(ge=0.0)
    event_type: Literal[
        "telemetry_snapshot",
        "agent_message",
        "decision_record",
        "command_acknowledgement",
        "mode_changed",
        "incident_updated",
    ]
    payload: dict[str, Any]


class ModeChangedPayload(StrictModel):
    previous_mode: ManagementMode
    new_mode: ManagementMode
    mode_epoch: int = Field(ge=0)
    cancelled_command_ids: list[str] = Field(default_factory=list)
