/** Shared TypeScript contract types aligned 1:1 with shared/contracts (schema v2.0.0). */

export const SCHEMA_VERSION = "2.0.0" as const;
export const MAX_MANAGED_JUNCTIONS = 8 as const;

export type ManagementMode = "MANUAL" | "AI_INJECTOR";
export type VehicleClass = "car" | "bus" | "lorry" | "police" | "ambulance";
export type VehicleLifecycleState =
  | "spawning"
  | "moving"
  | "waiting"
  | "braking"
  | "arrived"
  | "stopped_incident";

export type JunctionType = "t_junction" | "four_way" | "roundabout" | "irregular" | "gateway";

export type IncidentType =
  | "breakdown"
  | "accident"
  | "lane_obstruction"
  | "road_blockage"
  | "junction_failure"
  | "signal_failure"
  | "demand_surge";

export type IncidentSeverity = "low" | "medium" | "high" | "critical";
export type IncidentStatus = "scheduled" | "active" | "clearing" | "resolved";

export type CommandStatus =
  | "received"
  | "accepted"
  | "rejected"
  | "scheduled"
  | "applied"
  | "failed"
  | "expired"
  | "cancelled";

export type AuthorizationStatus =
  | "autonomous_approved"
  | "pending_approval"
  | "human_approved"
  | "human_rejected";

export type MessageType =
  | "observation_share"
  | "congestion_alert"
  | "proposal_request"
  | "coordination_directive"
  | "emergency_corridor";

export interface EngineCapabilities {
  engine_name: string;
  engine_version: string;
  is_mock: boolean;
  supports_vehicle_rerouting: boolean;
  supports_signal_timing: boolean;
  supports_emergency_priority: boolean;
  supports_incidents: boolean;
  supports_live_pause_resume: boolean;
}

export interface Point3D {
  x_m: number;
  y_m: number;
  z_m: number;
}

export interface JunctionDef {
  junction_id: string;
  name: string;
  junction_type: JunctionType;
  is_managed: boolean;
  position: Point3D;
  has_signal: boolean;
}

export interface LaneDef {
  lane_id: string;
  index: number;
  width_m: number;
  speed_limit_mps: number;
  geometry: Point3D[];
  allowed_classes: VehicleClass[];
}

export interface RoadSegmentDef {
  road_id: string;
  from_junction_id: string;
  to_junction_id: string;
  length_m: number;
  speed_limit_mps: number;
  lane_count: number;
  capacity_vehicles: number;
  is_one_way: boolean;
  lanes: LaneDef[];
}

export interface TurnDef {
  movement_id: string;
  junction_id: string;
  from_road_id: string;
  from_lane_id: string;
  to_road_id: string;
  to_lane_id: string;
  allowed_classes: VehicleClass[];
}

export interface SignalPhaseDef {
  phase_id: string;
  movement_ids: string[];
  min_green_s: number;
  max_green_s: number;
  default_green_s: number;
  yellow_s: number;
  all_red_s: number;
}

export interface PhaseTransitionDef {
  from_phase_id: string;
  to_phase_id: string;
}

export interface SignalGroupDef {
  junction_id: string;
  phases: SignalPhaseDef[];
  valid_transitions: PhaseTransitionDef[];
}

export interface SignalPlanEntry {
  junction_id: string;
  phase_id: string;
  green_duration_s: number;
}

export interface SignalPlan {
  plan_id: string;
  network_id: string;
  entries: SignalPlanEntry[];
}

export interface NetworkDefinition {
  network_id: string;
  schema_version: string;
  coordinate_system: "local_cartesian_meters_z_up";
  distance_unit: "m";
  speed_unit: "m/s";
  time_unit: "s";
  junctions: JunctionDef[];
  roads: RoadSegmentDef[];
  permitted_turns: TurnDef[];
  signal_groups: SignalGroupDef[];
  entry_gateways: string[];
  exit_gateways: string[];
}

export interface VehicleState {
  vehicle_id: string;
  vehicle_class: VehicleClass;
  position: Point3D;
  heading_deg: number;
  speed_mps: number;
  acceleration_mps2: number;
  road_id: string;
  lane_id: string;
  destination_road_id: string;
  remaining_route: string[];
  state: VehicleLifecycleState;
  simulation_time_s: number;
}

export interface RoadState {
  road_id: string;
  queue_length_vehicles: number | null;
  flow_veh_per_h: number | null;
  occupancy_ratio: number | null;
  avg_speed_mps: number | null;
  observable: boolean;
}

export interface JunctionState {
  junction_id: string;
  active_phase_id: string | null;
  phase_elapsed_s: number;
  phase_remaining_s: number | null;
}

export interface SignalState {
  junction_id: string;
  phase_id: string;
  state_string: string;
}

export interface TrafficSnapshot {
  run_id: string;
  network_id: string;
  schema_version: string;
  sequence: number;
  simulation_time_s: number;
  management_mode: ManagementMode;
  mode_epoch: number;
  vehicles: VehicleState[];
  road_states: RoadState[];
  junction_states: JunctionState[];
  signal_states: SignalState[];
  is_mock: boolean;
}

export interface IncidentRequest {
  incident_type: IncidentType;
  affected_road_ids: string[];
  affected_lane_ids: string[];
  affected_junction_ids: string[];
  severity: IncidentSeverity;
  duration_s: number | null;
  cause_label: string;
}

export interface AgentObservation {
  observation_id: string;
  agent_id: string;
  junction_id: string;
  simulation_time_s: number;
  local_road_states: RoadState[];
  abnormal_measurements: string[];
  observable_obstructions: string[];
  network_context: Record<string, unknown>;
}

export interface AgentMessage {
  message_id: string;
  sender_agent_id: string;
  recipient_id: string;
  message_type: MessageType;
  simulation_time_s: number;
  correlation_id: string;
  payload: Record<string, unknown>;
  evidence_refs: string[];
}

export interface InterventionProposal {
  proposal_id: string;
  proposing_agent_id: string;
  affected_road_ids: string[];
  affected_junction_ids: string[];
  action_type: "reroute_vehicle" | "set_signal_timing" | "emergency_priority";
  target_parameters: Record<string, unknown>;
  expected_benefit: string;
  estimated_downstream_impact: string;
  safety_constraints: string[];
  supporting_observation_ids: string[];
  expires_at_s: number;
}

export interface BaseSimulatorCommand {
  command_id: string;
  run_id: string;
  mode_epoch: number;
  issuing_component: string;
  expected_state_sequence: number;
  expires_at_s: number;
  authorization_status: AuthorizationStatus;
}

export interface RerouteVehicleCommand extends BaseSimulatorCommand {
  command_type: "reroute_vehicle";
  vehicle_id: string;
  new_route_road_ids: string[];
}

export interface SetSignalTimingCommand extends BaseSimulatorCommand {
  command_type: "set_signal_timing";
  junction_id: string;
  phase_id: string;
  green_duration_s: number;
}

export interface EmergencyPriorityCommand extends BaseSimulatorCommand {
  command_type: "emergency_priority";
  vehicle_id: string;
  corridor_junction_ids: string[];
  target_phase_ids: Record<string, string>;
}

export type SimulatorCommand =
  | RerouteVehicleCommand
  | SetSignalTimingCommand
  | EmergencyPriorityCommand;

export interface CommandAcknowledgement {
  command_id: string;
  run_id: string;
  status: CommandStatus;
  applied_state: Record<string, unknown> | null;
  reason: string;
  timestamp_s: number;
}

export interface DecisionRecord {
  decision_id: string;
  run_id: string;
  simulation_time_s: number;
  agent_id: string;
  observation_ids: string[];
  forecasts: Record<string, number>;
  candidate_alternatives: string[];
  evaluation_scores: Record<string, number>;
  rejected_alternatives: string[];
  rejection_reasons: Record<string, string>;
  safety_checks: string[];
  authorization_status: AuthorizationStatus;
  selected_intervention: string;
  command_id: string | null;
  outcome: string | null;
}

export interface EmergencyMetrics {
  active_emergency_vehicles: number;
  completed_emergency_trips: number;
  avg_emergency_delay_s: number | null;
}

export interface MetricsSnapshot {
  run_id: string;
  simulation_time_s: number;
  sampling_window_s: number;
  active_vehicles: number;
  spawned_vehicles: number;
  completed_trips: number;
  avg_speed_mps: number | null;
  avg_waiting_time_s: number | null;
  max_queue_length_vehicles: number;
  throughput_veh_per_h: number | null;
  congestion_score: number | null;
  emergency_vehicle_metrics: EmergencyMetrics;
  applied_interventions: number;
  safety_violations: number;
  is_mock: boolean;
}

export interface StreamEvent {
  event_id: string;
  run_id: string;
  schema_version: string;
  sequence: number;
  simulation_time_s: number;
  event_type:
    | "telemetry_snapshot"
    | "agent_message"
    | "decision_record"
    | "command_acknowledgement"
    | "mode_changed"
    | "incident_updated";
  payload: Record<string, unknown>;
}

export interface ModeChangedPayload {
  previous_mode: ManagementMode;
  new_mode: ManagementMode;
  mode_epoch: number;
  cancelled_command_ids: string[];
}
