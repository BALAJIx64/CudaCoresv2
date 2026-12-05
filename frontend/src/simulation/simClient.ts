import { telemetryStore } from "./telemetryStore";
import type {
  EngineCapabilities,
  IncidentSeverity,
  IncidentStatus,
  IncidentType,
  ManagementMode,
  NetworkDefinition,
  SignalPlan,
  TrafficSnapshot,
} from "../types/contracts";

export interface IncidentRecord {
  incident_id: string;
  incident_type: IncidentType;
  affected_road_ids: string[];
  affected_lane_ids: string[];
  affected_junction_ids: string[];
  activated_at_s: number;
  severity: IncidentSeverity;
  status: IncidentStatus;
  resolved_at_s: number | null;
  cause_label: string;
}

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8000";
const WS_BASE = API_BASE.replace(/^http/, "ws");

export interface WorldLandmark {
  id: string;
  type: "hospital" | "police" | "park" | "industrial" | "commercial";
  name: string;
  x_m: number;
  y_m: number;
}

export interface WorldMetadata {
  network_id: string;
  traffic_convention: string;
  bounds_m: { min_x: number; max_x: number; min_y: number; max_y: number };
  roundabout?: { center_x: number; center_y: number; ring_radius_m: number; island_radius_m: number };
  junction_shapes?: Record<string, [number, number][]>;
  zones: Record<string, string>;
  landmarks: WorldLandmark[];
}

export interface SimCounters {
  spawned_vehicles: number;
  completed_trips: number;
  rerouted_vehicles: number;
}

export interface PerfMetrics {
  step_ms: number;
  step_avg_ms: number;
  step_p95_ms: number;
  step_max_ms: number;
  sumo_step_ms: number;
  telemetry_build_ms: number;
  serialize_ms: number;
  cpu_percent: number;
  rss_mb: number;
  sent_at_ms: number;
}

export interface TelemetryPacket {
  type: "telemetry";
  snapshot: TrafficSnapshot;
  counters: SimCounters;
  incidents: IncidentRecord[];
  step_ms: number;
  perf?: PerfMetrics;
}

async function reqJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${txt}`);
  }
  return res.json() as Promise<T>;
}

export interface SimHealth {
  status: string;
  state: "idle" | "running" | "paused" | "stopped" | "faulted";
  run_id: string | null;
  error: string | null;
  sequence: number | null;
  simulation_time_s: number | null;
  mode: ManagementMode | null;
  mode_epoch: number | null;
}

export const simClient = {
  getHealth: () => reqJson<SimHealth>("/api/v1/health"),
  getCapabilities: () => reqJson<EngineCapabilities>("/api/v1/capabilities"),
  getNetwork: () => reqJson<NetworkDefinition>("/api/v1/network"),
  getWorldMetadata: () => reqJson<WorldMetadata>("/api/v1/world-metadata"),
  getSnapshot: () => reqJson<TelemetryPacket>("/api/v1/snapshot"),
  start: () => reqJson<SimHealth>("/api/v1/simulation/start", { method: "POST" }),
  pause: () => reqJson<SimHealth>("/api/v1/simulation/pause", { method: "POST" }),
  resume: () => reqJson<SimHealth>("/api/v1/simulation/resume", { method: "POST" }),
  stop: () => reqJson<SimHealth>("/api/v1/simulation/stop", { method: "POST" }),
  step: () => reqJson<TelemetryPacket>("/api/v1/simulation/step", { method: "POST" }),
  reset: () => reqJson<SimHealth>("/api/v1/simulation/reset", { method: "POST" }),
  setMode: (mode: ManagementMode) =>
    reqJson<{ mode: ManagementMode; mode_epoch: number }>("/api/v1/simulation/mode", {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
  setSignalPlan: (plan: SignalPlan) =>
    reqJson<{ status: string }>("/api/v1/simulation/signal-plan", {
      method: "PUT",
      body: JSON.stringify(plan),
    }),
  resetSignalPlan: () =>
    reqJson<{ status: string }>("/api/v1/simulation/signal-plan/reset", { method: "POST" }),
  setTargetVehicles: (target_active_vehicles: number) =>
    reqJson<{ target_active_vehicles: number }>("/api/v1/simulation/target-vehicles", {
      method: "POST",
      body: JSON.stringify({ target_active_vehicles }),
    }),
  createIncident: (payload: {
    incident_type: IncidentType;
    affected_road_ids?: string[];
    affected_lane_ids?: string[];
    affected_junction_ids?: string[];
    severity: IncidentSeverity;
    duration_s?: number | null;
    cause_label: string;
  }) =>
    reqJson<IncidentRecord>("/api/v1/incidents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  clearIncident: (incidentId: string) =>
    reqJson<IncidentRecord>(`/api/v1/incidents/${encodeURIComponent(incidentId)}`, {
      method: "DELETE",
    }),
  connectTelemetry: (
    onPacket: (pkt: TelemetryPacket) => void,
    onStatus: (connected: boolean) => void
  ): (() => void) => {
    let closed = false;
    let ws: WebSocket | null = null;
    let timer: number | null = null;

    const connect = () => {
      if (closed) return;
      ws = new WebSocket(`${WS_BASE}/ws/v1/telemetry?packet=true`);
      ws.onopen = () => onStatus(true);
      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data) as Record<string, unknown>;
          if (data.type === "telemetry" && data.snapshot && typeof data.snapshot === "object") {
            onPacket(data as unknown as TelemetryPacket);
          } else if (
            typeof data.run_id === "string" &&
            typeof data.network_id === "string" &&
            typeof data.sequence === "number" &&
            Array.isArray(data.vehicles)
          ) {
            onPacket({
              type: "telemetry",
              snapshot: data as unknown as TrafficSnapshot,
              counters: telemetryStore.counters,
              incidents: telemetryStore.incidents,
              step_ms: 0,
            });
          }
        } catch {
          // ignore malformed frame
        }
      };
      ws.onclose = () => {
        onStatus(false);
        if (!closed) {
          timer = window.setTimeout(connect, 1500);
        }
      };
      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();
    return () => {
      closed = true;
      if (timer !== null) window.clearTimeout(timer);
      ws?.close();
    };
  },
};
