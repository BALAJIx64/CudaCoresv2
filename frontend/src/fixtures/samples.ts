import type {
  AgentEvent,
  Command,
  CommandResult,
  Comparison,
  Decision,
  Metrics,
  PerceptionResponse,
  ScenarioConfig,
  SimulationState,
  TopologyDefinition,
  WebSocketEnvelope,
} from '../types/contract';
import { TOPOLOGY_EDGES, TOPOLOGY_JUNCTIONS } from '../constants/topology';

/**
 * Exact reproductions of data/samples/*.json contract fixtures.
 * Always display an explicit MOCK FIXTURE badge when rendered in the UI.
 */

export const SAMPLE_TOPOLOGY: TopologyDefinition = {
  junctions: TOPOLOGY_JUNCTIONS,
  edges: TOPOLOGY_EDGES,
};

export const SAMPLE_SCENARIO: ScenarioConfig = {
  scenario_id: 'incident_b',
  mode: 'ai',
  seed: 42,
  duration_s: 300,
  demand: [
    {
      origin_edge: 'A_W_A',
      destination_edge: 'B_B_N',
      vehicles_per_min: 20,
    },
  ],
  incidents: [
    {
      incident_id: 'inc_b',
      edge_id: 'B_B_N',
      start_s: 60,
      end_s: 180,
      capacity_factor: 0.5,
    },
  ],
};

export const SAMPLE_STATE: SimulationState = {
  run_id: 'run1',
  simulation_time_s: 120,
  status: 'running',
  mode: 'ai',
  junctions: [
    {
      junction_id: 'A',
      x: 0,
      y: 200,
      queue_length: 12,
      signal_phase_id: 'A:p0',
      incoming_flow_per_min: 20,
      outgoing_flow_per_min: 15,
    },
  ],
  edges: [
    {
      edge_id: 'A_B',
      from_node: 'A',
      to_node: 'B',
      queue_length: 8,
      vehicle_count: 14,
      storage_capacity_vehicles: 30,
      incoming_flow_per_min: 20,
      outgoing_flow_per_min: 15,
      incident_active: false,
    },
  ],
  vehicles: [
    {
      vehicle_id: 'v1',
      x: 80,
      y: 200,
      edge_id: 'A_B',
      speed_mps: 5,
    },
  ],
  incidents: [
    {
      incident_id: 'inc_b',
      edge_id: 'B_B_N',
      junction_id: 'B',
      status: 'active',
    },
  ],
  signal_options: [
    {
      junction_id: 'A',
      phase_id: 'A:p0',
      movement_ids: ['A_W_A:A_B'],
      min_green_s: 10,
      max_green_s: 45,
      current_green_s: 30,
    },
  ],
  metrics: {
    active_vehicles: 14,
    completed_trips: 10,
    total_waiting_vehicle_s: 240,
    max_queue_vehicles: 12,
    departed_vehicles: 24,
    pending_departures: 0,
  },
};

export const SAMPLE_PERCEPTION: PerceptionResponse[] = [
  {
    junction_id: 'B',
    source: 'recorded_video',
    duration_s: 60,
    observations: [
      {
        timestamp_s: 60,
        window_s: 60,
        vehicle_count: 45,
        stationary_vehicles: 20,
        incoming_vehicles_per_min: 30,
        outgoing_vehicles_per_min: 15,
        directional_flows: [
          {
            edge_id: 'A_B',
            vehicles_per_min: 12,
          },
        ],
        incident_suspected: true,
        incident_reason: 'persistent stationary tracks',
      },
    ],
    annotated_video_path: null,
    annotated_video_url: null,
    warnings: [],
  },
];

export const SAMPLE_COMMAND: Command = {
  command_id: 'cmd1',
  type: 'set_green_duration',
  junction_id: 'A',
  phase_id: 'A:p0',
  duration_s: 15,
  reason: 'Reduce inflow to B',
};

export const SAMPLE_COMMAND_RESULT: CommandResult = {
  command_id: 'cmd1',
  status: 'accepted',
  reason: 'scheduled',
};

export const SAMPLE_DECISION: Decision = {
  decision_id: 'decision1',
  command: SAMPLE_COMMAND,
  requires_approval: false,
  reason: 'Reduce inflow to B',
  status: 'proposed',
};

export const SAMPLE_EVENT: AgentEvent = {
  agent_id: 'B',
  message: 'Request upstream metering because the northbound exit is restricted.',
  simulation_time_s: 120,
  event_id: 'event1',
};

export const SAMPLE_METRICS: Metrics = {
  active_vehicles: 14,
  completed_trips: 10,
  total_waiting_vehicle_s: 240,
  max_queue_vehicles: 12,
  departed_vehicles: 24,
  pending_departures: 0,
};

export const SAMPLE_COMPARISON: Comparison = {
  baseline: {
    active_vehicles: null,
    completed_trips: null,
    total_waiting_vehicle_s: null,
    max_queue_vehicles: null,
    departed_vehicles: null,
    pending_departures: null,
  },
  ai: {
    active_vehicles: null,
    completed_trips: null,
    total_waiting_vehicle_s: null,
    max_queue_vehicles: null,
    departed_vehicles: null,
    pending_departures: null,
  },
  comparable: false,
  warnings: ['Mock fixture: no measured runs are available.'],
};

export const SAMPLE_WEBSOCKET_ENVELOPES: WebSocketEnvelope[] = [
  {
    type: 'state',
    run_id: 'run1',
    sequence: 1,
    payload: SAMPLE_STATE,
  },
  {
    type: 'event',
    run_id: 'run1',
    sequence: 2,
    payload: SAMPLE_EVENT,
  },
  {
    type: 'decision',
    run_id: 'run1',
    sequence: 3,
    payload: SAMPLE_DECISION,
  },
  {
    type: 'metrics',
    run_id: 'run1',
    sequence: 4,
    payload: SAMPLE_METRICS,
  },
  {
    type: 'status',
    run_id: 'run1',
    sequence: 5,
    payload: {
      status: 'running',
    },
  },
];
