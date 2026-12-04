"""Shared constants, enums, and state transition rules for Brain V2."""

from enum import Enum

SCHEMA_VERSION = "2.0.0"
MAX_MANAGED_JUNCTIONS = 8


class ManagementMode(str, Enum):
    MANUAL = "MANUAL"
    AI_INJECTOR = "AI_INJECTOR"


class VehicleClass(str, Enum):
    CAR = "car"
    BUS = "bus"
    LORRY = "lorry"
    POLICE = "police"
    AMBULANCE = "ambulance"


class VehicleLifecycleState(str, Enum):
    SPAWNING = "spawning"
    MOVING = "moving"
    WAITING = "waiting"
    BRAKING = "braking"
    ARRIVED = "arrived"
    STOPPED_INCIDENT = "stopped_incident"


class JunctionType(str, Enum):
    T_JUNCTION = "t_junction"
    FOUR_WAY = "four_way"
    ROUNDABOUT = "roundabout"
    IRREGULAR = "irregular"
    GATEWAY = "gateway"


class IncidentType(str, Enum):
    BREAKDOWN = "breakdown"
    ACCIDENT = "accident"
    LANE_OBSTRUCTION = "lane_obstruction"
    ROAD_BLOCKAGE = "road_blockage"
    JUNCTION_FAILURE = "junction_failure"
    SIGNAL_FAILURE = "signal_failure"
    DEMAND_SURGE = "demand_surge"


class IncidentSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentStatus(str, Enum):
    SCHEDULED = "scheduled"
    ACTIVE = "active"
    CLEARING = "clearing"
    RESOLVED = "resolved"


class CommandStatus(str, Enum):
    RECEIVED = "received"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SCHEDULED = "scheduled"
    APPLIED = "applied"
    FAILED = "failed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


TERMINAL_COMMAND_STATUSES = frozenset({
    CommandStatus.REJECTED,
    CommandStatus.APPLIED,
    CommandStatus.FAILED,
    CommandStatus.EXPIRED,
    CommandStatus.CANCELLED,
})

VALID_COMMAND_TRANSITIONS: dict[CommandStatus, frozenset[CommandStatus]] = {
    CommandStatus.RECEIVED: frozenset({CommandStatus.ACCEPTED, CommandStatus.REJECTED, CommandStatus.EXPIRED}),
    CommandStatus.ACCEPTED: frozenset({CommandStatus.SCHEDULED, CommandStatus.APPLIED, CommandStatus.FAILED, CommandStatus.EXPIRED, CommandStatus.CANCELLED}),
    CommandStatus.SCHEDULED: frozenset({CommandStatus.APPLIED, CommandStatus.FAILED, CommandStatus.EXPIRED, CommandStatus.CANCELLED}),
    CommandStatus.REJECTED: frozenset(),
    CommandStatus.APPLIED: frozenset(),
    CommandStatus.FAILED: frozenset(),
    CommandStatus.EXPIRED: frozenset(),
    CommandStatus.CANCELLED: frozenset(),
}


class AuthorizationStatus(str, Enum):
    AUTONOMOUS_APPROVED = "autonomous_approved"
    PENDING_APPROVAL = "pending_approval"
    HUMAN_APPROVED = "human_approved"
    HUMAN_REJECTED = "human_rejected"


class MessageType(str, Enum):
    OBSERVATION_SHARE = "observation_share"
    CONGESTION_ALERT = "congestion_alert"
    PROPOSAL_REQUEST = "proposal_request"
    COORDINATION_DIRECTIVE = "coordination_directive"
    EMERGENCY_CORRIDOR = "emergency_corridor"
    OBSERVATION_UPDATE = "observation_update"
    INCIDENT_ALERT = "incident_alert"
    FORECAST_UPDATE = "forecast_update"
    CAPACITY_REQUEST = "capacity_request"
    CAPACITY_RESPONSE = "capacity_response"
    INTERVENTION_PROPOSAL = "intervention_proposal"
    COUNTERPROPOSAL = "counterproposal"
    CONFLICT_DETECTED = "conflict_detected"
    SAFETY_VALIDATION = "safety_validation"
    APPROVAL_REQUEST = "approval_request"
    EXECUTION_ACKNOWLEDGEMENT = "execution_acknowledgement"
    RECOVERY_UPDATE = "recovery_update"
