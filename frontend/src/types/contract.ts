/**
 * TypeScript mirror of backend/contracts/models.py and docs/API_CONTRACT.md.
 * All JSON keys use snake_case; missing measurements remain null (never fabricated zero).
 */

export type JunctionId = 'A' | 'B' | 'C' | 'D';
export type Mode = 'baseline' | 'ai';
export type RunStatusValue = 'idle' | 'running' | 'paused' | 'completed' | 'stopped' | 'error';

export type EdgeId =
  | 'A_B'
  | 'B_A'
  | 'A_C'
  | 'C_A'
  | 'B_D'
  | 'D_B'
  | 'C_D'
  | 'D_C'
  | 'A_N_A'
  | 'A_A_N'
  | 'A_W_A'
  | 'A_A_W'
  | 'B_N_B'
  | 'B_B_N'
  | 'B_E_B'
  | 'B_B_E'
  | 'C_S_C'
  | 'C_C_S'
  | 'C_W_C'
  | 'C_C_W'
  | 'D_S_D'
  | 'D_D_S'
  | 'D_E_D'
  | 'D_D_E';

export interface DirectionalFlow {
  edge_id: EdgeId;
  vehicles_per_min: number | null;
}

export interface Observation {
  timestamp_s: number;
  window_s: number;
  vehicle_count: number | null;
  stationary_vehicles: number | null;
  incoming_vehicles_per_min: number | null;
  outgoing_vehicles_per_min: number | null;
  directional_flows: DirectionalFlow[];
  incident_suspected: boolean;
  incident_reason: string | null;
}

export interface PerceptionOutput {
  junction_id: JunctionId;
  source: 'recorded_video';
  duration_s: number;
  observations: Observation[];
  annotated_video_path: string | null;
  warnings: string[];
}

export interface PerceptionResponse extends PerceptionOutput {
  annotated_video_url?: string | null;
}

export interface Demand {
  origin_edge: EdgeId;
  destination_edge: EdgeId;
  vehicles_per_min: number;
}

export interface ScenarioIncident {
  incident_id: string;
  edge_id: EdgeId;
  start_s: number;
  end_s: number;
  capacity_factor: number;
}

export interface ScenarioConfig {
  scenario_id: string;
  mode: Mode;
  seed: number;
  duration_s: number;
  demand: Demand[];
  incidents: ScenarioIncident[];
}

export interface Metrics {
  active_vehicles: number | null;
  completed_trips: number | null;
  total_waiting_vehicle_s: number | null;
  max_queue_vehicles: number | null;
  departed_vehicles: number | null;
  pending_departures: number | null;
}

export interface JunctionState {
  junction_id: JunctionId;
  x: number;
  y: number;
  queue_length: number | null;
  signal_phase_id: string | null;
  incoming_flow_per_min: number | null;
  outgoing_flow_per_min: number | null;
}

export interface EdgeState {
  edge_id: EdgeId;
  from_node: string;
  to_node: string;
  queue_length: number | null;
  vehicle_count: number | null;
  storage_capacity_vehicles: number | null;
  incoming_flow_per_min: number | null;
  outgoing_flow_per_min: number | null;
  incident_active: boolean;
}

export interface VehicleState {
  vehicle_id: string;
  x: number | null;
  y: number | null;
  edge_id: EdgeId | null;
  speed_mps: number | null;
}

export interface IncidentState {
  incident_id: string;
  edge_id: EdgeId;
  junction_id: JunctionId;
  status: 'scheduled' | 'active' | 'cleared';
}

export interface SignalOption {
  junction_id: JunctionId;
  phase_id: string;
  movement_ids: string[];
  min_green_s: number;
  max_green_s: number;
  current_green_s: number;
}

export interface RunStatus {
  run_id: string;
  status: RunStatusValue;
}

export interface SimulationState extends RunStatus {
  simulation_time_s: number;
  mode: Mode;
  junctions: JunctionState[];
  edges: EdgeState[];
  vehicles: VehicleState[];
  incidents: IncidentState[];
  signal_options: SignalOption[];
  metrics: Metrics;
}

export interface SetGreenDurationCommand {
  command_id: string;
  type: 'set_green_duration';
  junction_id: JunctionId;
  phase_id: string;
  duration_s: number;
  reason: string;
}

export interface RerouteCommand {
  command_id: string;
  type: 'reroute';
  vehicle_ids: string[];
  edge_ids: EdgeId[];
  reason?: string | null;
}

export type Command = SetGreenDurationCommand | RerouteCommand;

export interface CommandResult {
  command_id: string;
  status: 'accepted' | 'rejected';
  reason: string;
}

export type DecisionStatus = 'proposed' | 'pending' | 'approved' | 'rejected' | 'applied' | 'failed';

export interface Decision {
  decision_id: string;
  command: Command;
  requires_approval: boolean;
  reason: string;
  status: DecisionStatus;
}

export interface AgentEvent {
  agent_id: string;
  message: string;
  simulation_time_s: number;
  event_id: string;
}

export interface DecisionBatch {
  proposals: Decision[];
  events: AgentEvent[];
}

export interface HealthResponse {
  status: 'ok';
}

export interface RunRequest {
  scenario_id: string;
  mode: Mode;
  seed: number;
}

export interface DecisionApproval {
  approve: boolean;
}

export interface Comparison {
  baseline: Metrics;
  ai: Metrics;
  comparable: boolean;
  warnings: string[];
}

export interface StatusPayload {
  status: RunStatusValue;
  run_id?: string | null;
}

export type WebSocketEnvelope =
  | {
      type: 'state';
      run_id: string;
      sequence: number;
      payload: SimulationState;
    }
  | {
      type: 'event';
      run_id: string;
      sequence: number;
      payload: AgentEvent;
    }
  | {
      type: 'decision';
      run_id: string;
      sequence: number;
      payload: Decision;
    }
  | {
      type: 'metrics';
      run_id: string;
      sequence: number;
      payload: Metrics;
    }
  | {
      type: 'status';
      run_id: string;
      sequence: number;
      payload: StatusPayload;
    };

export interface TopologyEdge {
  edge_id: EdgeId;
  from_node: string;
  to_node: string;
}

export interface TopologyJunction {
  junction_id: JunctionId;
  x: number;
  y: number;
}

export interface TopologyDefinition {
  junctions: TopologyJunction[];
  edges: TopologyEdge[];
}
