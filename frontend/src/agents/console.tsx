import { useCallback, useEffect, useState } from "react";
import type {
  AgentMessage,
  AgentObservation,
  CommandAcknowledgement,
  DecisionRecord,
  EngineCapabilities,
  InterventionProposal,
  ManagementMode,
  SimulatorCommand,
} from "../types/contracts";
import "./console.css";
import "./urban.css";
import { NavLink } from "react-router-dom";
import { agentName } from "./messageText";

export interface Agent {
  agent_id: string;
  role: string;
  responsibility: string;
  status: string;
  last_run_s: number | null;
  last_latency_ms: number | null;
  last_error: string | null;
  observation: AgentObservation | null;
  network_entities: string[];
  recent_inputs: Record<string, unknown>;
  recent_outputs: Record<string, unknown>;
  received?: string[];
  sent?: string[];
  feedback?: { decision_id: string; status: string }[];
}

export interface JunctionObservation {
  junction_id: string;
  name: string;
  is_managed: boolean;
  junction_type: string;
  incoming_road_ids: string[];
  outgoing_road_ids: string[];
  lane_ids: string[];
  permitted_movements: string[];
  vehicle_count: number;
  arrival_count: number;
  departure_count: number;
  rolling_arrival_rate_veh_h: number | null;
  rolling_departure_rate_veh_h: number | null;
  queue_length_vehicles: number | null;
  avg_speed_mps: number | null;
  occupancy_ratio: number | null;
  waiting_time_s: number | null;
  active_phase_id: string | null;
  phase_elapsed_s: number | null;
  phase_remaining_s: number | null;
  signal_state: string | null;
  downstream_capacity_vehicles: number | null;
  emergency_vehicles_present: string[];
  simulation_time_s: number;
  valid: boolean;
}

export interface ObservedIncident {
  road_id: string;
  lifecycle_stage: string;
  hypothesis: {
    kind: string;
    detected_at_s: number;
    severity_ratio: number;
    evidence_score: number;
    uncertainty?: number;
  } | null;
  recoveries: { road_id: string; detected_at_s: number; recovered_at_s: number }[];
}

export interface HorizonAccuracy {
  mae_vehicles: number | null;
  rmse_vehicles: number | null;
  persistence_mae_vehicles: number | null;
  samples: number;
}

export interface Decision {
  record: DecisionRecord;
  proposal: InterventionProposal;
  evidence: Record<string, unknown>;
  acknowledgement: CommandAcknowledgement | null;
  history: string[];
  command: SimulatorCommand | null;
  measured: Record<string, unknown> | null;
}

export interface Metrics {
  simulation_time_s: number;
  active_vehicles: number;
  completed_trips: number;
  is_mock: boolean;
  avg_speed_mps: number | null;
  avg_waiting_time_s: number | null;
  avg_observed_trip_time_s: number | null;
  max_queue_length_vehicles: number | null;
  throughput_veh_per_h: number | null;
  congestion_score: number | null;
  avg_observed_emergency_trip_s: number | null;
  applied_interventions: number;
  rejected_interventions: number;
  safety_violations: number | null;
  unfinished_or_unconfirmed: number;
}

export interface NetworkSummary {
  network_id: string;
  junctions: { junction_id: string; name: string; is_managed: boolean; x_m: number; y_m: number }[];
  roads: { road_id: string; from_junction_id: string; to_junction_id: string; capacity_vehicles: number }[];
}

export interface MatricesSummary {
  road_ids: string[];
  occupancy_ratio: (number | null)[];
  queue_vehicles: (number | null)[];
  residual_capacity_vehicles: (number | null)[];
  congestion_pressure: (number | null)[];
  downstream_congestion_risk: (number | null)[];
  predicted_spillback: (boolean | null)[];
  signal_state: Record<string, string>;
  network_mean_speed_mps: number | null;
  total_active_vehicles: number;
}

export interface ConsoleData {
  status: {
    engine: EngineCapabilities;
    state: string;
    mode: ManagementMode | null;
    run_id: string | null;
    default_start: boolean;
    simulation_time_s: number | null;
    error: string | null;
    lane_availability_configured?: boolean;
  };
  agents: Agent[];
  messages: AgentMessage[];
  decisions: Decision[];
  metrics: Metrics | null;
  samples: Metrics[];
  network?: NetworkSummary | null;
  matrices?: MatricesSummary | null;
  junction_observations?: JunctionObservation[];
  incidents_observed?: ObservedIncident[];
  prediction_accuracy?: Record<string, HorizonAccuracy>;
  ml_status?: {
    dataset_manifest?: {
      dataset_id: string;
      num_runs_completed: number;
      total_rows: number;
      feature_schema_version: string;
    } | null;
    forecast_evaluation?: {
      horizons: Record<
        string,
        {
          selected: string;
          promoted: boolean;
          candidates: Record<
            string,
            {
              overall?: { mae: number | null; rmse: number | null; samples: number };
              inference_ms_52roads?: number;
              train_duration_s?: number;
            }
          >;
        }
      >;
    } | null;
    incident_evaluation?: {
      selected: string;
      promoted: boolean;
      test_sim_hours: number;
      candidates: Record<
        string,
        {
          precision?: number;
          recall?: number;
          f1?: number;
          false_alarms_per_sim_hour?: number;
        }
      >;
    } | null;
    live_prediction_ml?: {
      mode: string;
      model_id: string | null;
      model_version: string | null;
      model_type: string | null;
      last_inference_ms: number | null;
      fallback_reasons: Record<string, string>;
    } | null;
    live_incident_ml?: {
      mode: string;
      model_id: string | null;
      model_version: string | null;
      model_type: string | null;
      last_inference_ms: number | null;
      fallback_reason: string | null;
    } | null;
  } | null;
}

const host =
  (import.meta as ImportMeta & { env?: { VITE_API_BASE?: string } }).env?.VITE_API_BASE ??
  `${location.protocol}//${location.hostname}:8000`;
const wsHost = host.replace(/^http/, "ws");

export async function read<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(host + "/api/v1/" + path, init);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`);
  }
  return response.json();
}

export function useConsole() {
  const [data, setData] = useState<ConsoleData>();
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const [wsState, setWsState] = useState<"connecting" | "live" | "reconnecting">("connecting");
  const [wsMessages, setWsMessages] = useState<AgentMessage[]>([]);
  const [lastUpdate, setLastUpdate] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 2000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const refresh = async () => {
      try {
        const next = await read<ConsoleData>("console", { signal: controller.signal });
        if (!controller.signal.aborted) {
          setData(next);
          setLastUpdate(Date.now());
          setError("");
        }
      } catch (e) {
        if (!controller.signal.aborted) setError(String(e));
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, 1000);
      }
    };
    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, []);

  const activeRunId = data?.status.run_id ?? null;
  useEffect(() => {
    setWsMessages([]);
    if (!activeRunId) return;
    let disposed = false;
    let cursor = 0;
    let delay = 500;
    let socket: WebSocket | null = null;
    let retryTimer: ReturnType<typeof setTimeout>;
    const seenIds = new Set<string>();
    const recentIds: string[] = [];

    const connect = () => {
      if (disposed) return;
      setWsState(cursor > 0 ? "reconnecting" : "connecting");
      socket = new WebSocket(`${wsHost}/ws/v1/events?run_id=${encodeURIComponent(activeRunId)}&after=${cursor}`);
      socket.onopen = () => {
        if (disposed) return;
        delay = 500;
        setWsState("live");
      };
      socket.onmessage = (event) => {
        if (disposed) return;
        try {
          const parsed = JSON.parse(event.data) as {
            cursor?: number;
            event_id?: string;
            event_type?: string;
            payload?: AgentMessage;
          };
          if (typeof parsed.cursor === "number") cursor = Math.max(cursor, parsed.cursor);
          if (parsed.event_type === "agent_message" && parsed.payload) {
            const msgId = parsed.payload.message_id || parsed.event_id || String(parsed.cursor);
            if (!seenIds.has(msgId)) {
              seenIds.add(msgId);
              recentIds.push(msgId);
              if (recentIds.length > 1000) seenIds.delete(recentIds.shift()!);
              setWsMessages((prev) => [...prev.slice(-199), parsed.payload!]);
            }
          }
        } catch {
          /* ignore non-JSON frame */
        }
      };
      socket.onclose = () => {
        if (disposed) return;
        setWsState("reconnecting");
        retryTimer = setTimeout(connect, delay);
        delay = Math.min(8000, delay * 2);
      };
      socket.onerror = () => {
        socket?.close();
      };
    };
    connect();
    return () => {
      disposed = true;
      clearTimeout(retryTimer);
      socket?.close();
    };
  }, [activeRunId]);

  const act = useCallback(async (path: string, body?: unknown) => {
    setBusy(true);
    setActionError("");
    try {
      await read(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      setData(await read<ConsoleData>("console"));
    } catch (e) {
      setActionError(String(e));
    } finally {
      setBusy(false);
    }
  }, []);

  const connection = error ? "disconnected" : lastUpdate !== null && now - lastUpdate > 10000 ? "stale"
    : wsState === "live" ? "connected" : wsState;
  return { data, error: actionError || error, busy, act, wsState, wsMessages, connection };
}

export function Dashboard({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState(() => localStorage.getItem("brain-cyber-theme") === "light" ? "light" : "dark");
  const toggle = () => {
    const next = theme === "dark" ? "light" : "dark";
    localStorage.setItem("brain-cyber-theme", next);
    setTheme(next);
    window.dispatchEvent(new Event("atlas-theme-change"));
  };
  return <section className="brain-console" data-theme={theme}
    >
    <nav className="editorial-nav" aria-label="Main navigation">
      <NavLink to="/" className="editorial-wordmark">A.T.L.A.S</NavLink>
      <div className="editorial-links">{[["/","Home"],["/simulation","Simulation"],["/agents","Intelligence"],["/analytics","Analytics"]].map(([to,label])=><NavLink end={to==="/"} key={to} to={to}>{label}</NavLink>)}</div>
      <button className="editorial-theme" onClick={toggle} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>{theme === "dark" ? "Light" : "Midnight"} <span aria-hidden="true">◐</span></button>
    </nav>{children}
  </section>;
}

export function format(value: number | undefined | null, digits = 1) {
  return value == null || !Number.isFinite(value) ? "Unavailable" : value.toLocaleString(undefined, { maximumFractionDigits: digits });
}

export function RunHeader({ title, session }: { title: string; session: ReturnType<typeof useConsole> }) {
  const status = session.data?.status;
  return (
    <header className="brain-head">
      <div>
        <h1>{title}</h1>
        <p>
          {status ? (
            <>
              <span className={`brain-badge ${status.engine.is_mock ? "mock" : "live"}`}>
                {status.engine.is_mock ? "SYNTHETIC MOCK" : status.engine.engine_name}
              </span>{" "}
              · {status.state}
              {status.mode && ` · ${status.mode} · ${format(status.simulation_time_s)} s`} ·{" "}
              <span className={`brain-badge ${session.connection === "connected" ? "live" : "warn"}`}>
                {session.connection}
              </span>
            </>
          ) : (
            "Connecting to A.T.L.A.S…"
          )}
        </p>
      </div>
      {status && (
        <div className="brain-tools">
          {(status.state === "idle" || status.state === "stopped") && status.default_start && (
            <button disabled={session.busy} onClick={() => session.act("simulation/start")}>
              Start {status.engine.is_mock ? "synthetic run" : "run"}
            </button>
          )}
          {["running", "paused"].includes(status.state) && (
            <>
              <div className="urban-mode" aria-label="Management mode">
                {(["MANUAL", "AI_INJECTOR"] as const).map(mode => <button key={mode}
                  disabled={session.busy || status.mode === mode}
                  aria-pressed={status.mode === mode}
                  onClick={() => session.act("simulation/mode", { mode })}>
                  {mode === "MANUAL" ? "Manual" : "AI Injector"}
                </button>)}
              </div>
              <button
                disabled={session.busy}
                onClick={() => session.act("simulation/" + (status.state === "running" ? "pause" : "resume"))}
              >
                {status.state === "running" ? "Pause" : "Resume"}
              </button>
              <button className="danger" disabled={session.busy} onClick={() => session.act("simulation/stop")}>
                Stop
              </button>
            </>
          )}
        </div>
      )}
      {(session.error || status?.error) && <p role="alert">The service reported an error. Check the connection or try the action again.</p>}
    </header>
  );
}

export function Trace({
  decision,
  act,
  busy,
}: {
  decision: Decision;
  act: ReturnType<typeof useConsole>["act"];
  busy: boolean;
}) {
  const d = decision;
  const appliedState = d.acknowledgement?.applied_state as Record<string, unknown> | null | undefined;
  return (
    <details className="brain-trace">
      <summary>
        {d.proposal.action_type.replace(/_/g, " ")} · {agentName(d.record.agent_id)} · {format(d.record.simulation_time_s)} s ·{" "}
        <span className={`brain-badge ${d.record.outcome === "applied" ? "live" : d.record.outcome === "rejected" ? "alert" : "warn"}`}>
          {d.record.outcome}
        </span>
      </summary>
      <ol>
        {d.history.map((h, i) => (
          <li key={i}>{h}</li>
        ))}
      </ol>
      {d.record.outcome === "awaiting approval" && (
        <div className="brain-tools">
          {[true, false].map((approved) => (
            <button
              key={String(approved)}
              className={approved ? "primary" : "danger"}
              disabled={busy}
              onClick={() => act(`decisions/${d.record.decision_id}/authorize`, { approved })}
            >
              {approved ? "Approve & Revalidate" : "Reject"}
            </button>
          ))}
        </div>
      )}
      <div className="brain-tree" aria-label="Decision alternatives">
        <strong>
          {agentName(d.record.agent_id)} · observation at {format(d.record.simulation_time_s)} s · authorization{" "}
          {d.record.authorization_status.replace(/_/g, " ")}
        </strong>
        <ul>
          {d.record.candidate_alternatives.map((name) => (
            <li key={name}>
              <strong>{name.replace(/_/g, " ")}</strong> · score {format(d.record.evaluation_scores[name], 2)}
              <div>
                {d.record.rejection_reasons[name] ??
                  (d.record.selected_intervention === name ? d.record.outcome : "Alternative considered")}
              </div>
            </li>
          ))}
        </ul>
      </div>
      {d.command?.command_type === "set_signal_timing" && (
        <p>
          Signal {d.command.junction_id} / {d.command.phase_id} ·{" "}
          {String(d.proposal.target_parameters.intent ?? "adjustment").replace(/_/g, " ")} · prev{" "}
          {format(Number(d.proposal.target_parameters.previous_duration_s))} s → req{" "}
          {format(d.command.green_duration_s)} s
          {appliedState?.green_duration_s != null && ` → applied ${format(Number(appliedState.green_duration_s))} s`}
        </p>
      )}
      {d.command?.command_type === "reroute_vehicle" && (
        <p>
          Vehicle {d.command.vehicle_id} · {(Array.isArray(d.proposal.target_parameters.old_route) ? d.proposal.target_parameters.old_route : []).join(" → ")} →{" "}
          {d.command.new_route_road_ids.join(" → ")}
        </p>
      )}
      {d.command?.command_type === "emergency_priority" && (
        <p>
          Emergency {d.command.vehicle_id} · corridor {d.command.corridor_junction_ids.join(", ")} · auth{" "}
          {d.command.authorization_status}
        </p>
      )}
      {d.acknowledgement && (
        <p>
          Simulator reported <strong>{d.acknowledgement.status}</strong> at {format(d.acknowledgement.timestamp_s)} s ·{" "}
          {d.acknowledgement.reason}
        </p>
      )}
      <dl className="editorial-evidence">
        <div><dt>Expected benefit</dt><dd>{d.proposal.expected_benefit}</dd></div>
        <div><dt>Downstream assessment</dt><dd>{d.proposal.estimated_downstream_impact}</dd></div>
        <div><dt>Safety checks</dt><dd>{d.record.safety_checks.length ? d.record.safety_checks.join(" · ").replace(/_/g, " ") : "Awaiting validation"}</dd></div>
        {Object.entries(d.record.rejection_reasons).map(([name, reason]) => <div key={name}><dt>{name.replace(/_/g, " ")}</dt><dd>{reason}</dd></div>)}
        {Object.entries(d.record.forecasts).length > 0 && <div><dt>Forecast queue</dt><dd>{Object.entries(d.record.forecasts).map(([road,value])=>`${road}: ${format(value)} vehicles`).join(" · ")}</dd></div>}
        <div><dt>Outcome observation</dt><dd>{d.measured ? "A later traffic observation was recorded." : "Awaiting a later observation."}</dd></div>
      </dl>
    </details>
  );
}
