"""Base class and shared identity helpers for the eight specialized network-wide agents."""

from __future__ import annotations

import json
import time
from collections import deque
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from shared.constants import MessageType
from shared.contracts import AgentMessage, AgentObservation


def identifier(*parts: Any) -> str:
    """Deterministic UUID5 hex identifier from canonical JSON parts."""
    return uuid5(NAMESPACE_URL, json.dumps(parts, separators=(",", ":"), default=str)).hex


class BaseSpecializedAgent:
    """Common lifecycle, messaging, audit, and error-handling contract for specialized agents."""

    agent_id: str = "base_agent"
    role: str = "Base Agent"
    responsibility: str = ""

    def __init__(self) -> None:
        self.status: str = "idle"
        self.last_run_s: float | None = None
        self.last_latency_ms: float | None = None
        self.last_error: str | None = None
        self.observation: AgentObservation | None = None
        self.inbox: deque[AgentMessage] = deque(maxlen=64)
        self.outbox: deque[AgentMessage] = deque(maxlen=64)
        self.feedback_log: deque[dict[str, Any]] = deque(maxlen=32)
        self.recent_inputs: dict[str, Any] = {}
        self.recent_outputs: dict[str, Any] = {}
        self.network_entities: list[str] = []

    def begin_cycle(self, sim_time_s: float) -> float:
        self.last_error = None
        self.last_run_s = sim_time_s
        return time.perf_counter()

    def end_cycle(self, t0: float, status: str = "active") -> None:
        self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        self.status = status

    def fail_cycle(self, t0: float, exc: Exception) -> None:
        self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        self.status = "error"
        self.last_error = str(exc)

    def receive(self, msg: AgentMessage) -> bool:
        if any(m.message_id == msg.message_id for m in self.inbox):
            return False
        self.inbox.append(msg)
        return True

    def message(
        self,
        recipient: str,
        kind: str,
        category: MessageType | str,
        payload: dict[str, Any],
        correlation: str | None = None,
        evidence_refs: list[str] | None = None,
    ) -> AgentMessage:
        obs_id = self.observation.observation_id if self.observation else identifier(self.agent_id, self.last_run_s)
        sim_time = self.observation.simulation_time_s if self.observation else (self.last_run_s or 0.0)
        msg = AgentMessage(
            message_id=identifier(obs_id, self.agent_id, recipient, kind, correlation, payload),
            sender_agent_id=self.agent_id,
            recipient_id=recipient,
            message_type=category,
            simulation_time_s=sim_time,
            correlation_id=correlation or obs_id,
            payload=dict(kind=kind, agent_role=self.role, **payload),
            evidence_refs=evidence_refs or [obs_id],
        )
        self.outbox.append(msg)
        return msg

    def report(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "role": self.role,
            "responsibility": self.responsibility,
            "status": self.status,
            "last_run_s": self.last_run_s,
            "last_latency_ms": self.last_latency_ms,
            "last_error": self.last_error,
            "observation": self.observation.model_dump() if self.observation else None,
            "network_entities": self.network_entities[:32],
            "recent_inputs": self.recent_inputs,
            "recent_outputs": self.recent_outputs,
            "received": [m.message_id for m in self.inbox],
            "sent": [m.message_id for m in self.outbox],
            "feedback": list(self.feedback_log),
        }
