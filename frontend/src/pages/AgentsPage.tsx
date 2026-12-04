import { useMemo, useState } from "react";
import { RunHeader, Trace, format, useConsole } from "../agents/console";

function statusColor(status: string) {
  if (status === "error") return "#ef4444";
  if (status === "active") return "#14b8a6";
  return "#64748b";
}

function stageColor(stage: string) {
  if (stage === "persistent_disruption") return "#ef4444";
  if (stage === "emerging_abnormality" || stage === "active_intervention") return "#f59e0b";
  if (stage === "recovery") return "#38bdf8";
  return "#14b8a6";
}

export function AgentsPage() {
  const session = useConsole();
  const [selected, select] = useState("perception_agent");
  const [selectedJunction, selectJunction] = useState("");
  const [senderFilter, setSenderFilter] = useState("");
  const [recipientFilter, setRecipientFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [corrFilter, setCorrFilter] = useState("");

  const {
    agents = [],
    messages = [],
    decisions = [],
    metrics,
    matrices,
    junction_observations = [],
    incidents_observed = [],
    prediction_accuracy = {},
    ml_status,
  } = session.data ?? {};

  const mergedMessages = useMemo(() => {
    const byId = new Map(messages.map((m) => [m.message_id, m]));
    for (const m of session.wsMessages) {
      byId.set(m.message_id, m);
    }
    return Array.from(byId.values()).slice(-120);
  }, [messages, session.wsMessages]);

  const agent = agents.find((a) => a.agent_id === selected) ?? agents[0];
  const jObs = junction_observations.find((j) => j.junction_id === selectedJunction) ?? junction_observations[0];
  const pendingApprovals = decisions.filter((d) => d.record.outcome === "awaiting approval");

  const positions = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    const ringAgents = agents.filter((a) => a.agent_id !== "coordinator_agent");
    ringAgents.forEach((a, i) => {
      const angle = (2 * Math.PI * i) / Math.max(1, ringAgents.length) - Math.PI / 2;
      map.set(a.agent_id, { x: 240 + 155 * Math.cos(angle), y: 155 + 108 * Math.sin(angle) });
    });
    map.set("coordinator_agent", { x: 240, y: 155 });
    return map;
  }, [agents]);

  const availableCapacity = useMemo(() => {
    if (!matrices?.residual_capacity_vehicles) return null;
    const valid = matrices.residual_capacity_vehicles.filter((v): v is number => v != null);
    return valid.length ? valid.reduce((a, b) => a + b, 0) : null;
  }, [matrices]);

  const filteredMessages = useMemo(() => {
    const qCorr = corrFilter.trim().toLowerCase();
    return mergedMessages
      .filter((m) => {
        if (senderFilter && m.sender_agent_id !== senderFilter) return false;
        if (recipientFilter && m.recipient_id !== recipientFilter) return false;
        if (typeFilter && m.message_type !== typeFilter) return false;
        if (qCorr && !m.correlation_id.toLowerCase().includes(qCorr)) return false;
        return true;
      })
      .slice()
      .reverse();
  }, [mergedMessages, senderFilter, recipientFilter, typeFilter, corrFilter]);

  const links = new Map(mergedMessages.slice(-24).map((m) => [m.sender_agent_id + "/" + m.recipient_id, m]));
  const selectedDecisions = decisions.filter((d) => d.record.agent_id === agent?.agent_id);
  const selectedMessages = mergedMessages.filter(
    (m) => m.sender_agent_id === agent?.agent_id || m.recipient_id === agent?.agent_id
  );

  return (
    <section className="brain-console">
      <RunHeader title="Operational Intelligence Centre" session={session} />

      <div className="brain-stats">
        <div className="brain-stat">
          Active vehicles<strong>{format(metrics?.active_vehicles, 0)}</strong>
        </div>
        <div className="brain-stat">
          Mean speed · m/s<strong>{format(metrics?.avg_speed_mps)}</strong>
        </div>
        <div className="brain-stat">
          Max queue · veh<strong>{format(metrics?.max_queue_length_vehicles, 0)}</strong>
        </div>
        <div className="brain-stat">
          Speed deficit<strong>{format(metrics?.congestion_score, 2)}</strong>
        </div>
        <div className="brain-stat">
          Spare capacity · veh<strong>{format(availableCapacity, 0)}</strong>
        </div>
        <div className="brain-stat">
          Applied / Rejected
          <strong>
            {format(metrics?.applied_interventions, 0)} / {format(metrics?.rejected_interventions, 0)}
          </strong>
        </div>
      </div>

      {pendingApprovals.length > 0 && (
        <article className="brain-panel" aria-label="Pending human approvals">
          <h2>Pending Human Approvals ({pendingApprovals.length})</h2>
          {pendingApprovals.map((d) => (
            <Trace key={d.record.decision_id} decision={d} act={session.act} busy={session.busy} />
          ))}
        </article>
      )}

      <div className="brain-grid">
        <article className="brain-panel">
          <h2>Specialized Agent Architecture ({agents.length} roles)</h2>
          {!agents.length ? (
            <p>Waiting for telemetry snapshot to initialize the eight specialized agents.</p>
          ) : (
            <svg className="brain-map" viewBox="0 0 480 310" aria-label="Eight specialized agents connectivity">
              <defs>
                <marker id="brain-arrow" viewBox="0 0 8 6" refX="8" refY="3" markerWidth="6" markerHeight="5" orient="auto">
                  <path d="M0 0L8 3L0 6" fill="#38bdf8" />
                </marker>
              </defs>
              {Array.from(links, ([key, m]) => {
                const a = positions.get(m.sender_agent_id);
                const b = positions.get(m.recipient_id);
                if (!a || !b) return null;
                const d = Math.hypot(a.x - b.x, a.y - b.y) || 1;
                return (
                  <line
                    key={key}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x - 14 * ((b.x - a.x) / d)}
                    y2={b.y - 14 * ((b.y - a.y) / d)}
                    stroke="#38bdf8"
                    strokeDasharray="4 3"
                    markerEnd="url(#brain-arrow)"
                  >
                    <title>{String(m.payload.kind)} · {m.simulation_time_s} s</title>
                  </line>
                );
              })}
              {agents.map((a) => {
                const p = positions.get(a.agent_id)!;
                const isCoord = a.agent_id === "coordinator_agent";
                const label = a.role.replace(" Agent", "");
                return (
                  <g
                    key={a.agent_id}
                    role="button"
                    tabIndex={0}
                    aria-label={a.role}
                    onClick={() => select(a.agent_id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") select(a.agent_id);
                    }}
                  >
                    <circle
                      cx={p.x}
                      cy={p.y}
                      r={a === agent ? 13 : isCoord ? 11 : 9}
                      fill={isCoord ? "#eab308" : statusColor(a.status)}
                      stroke={a === agent ? "#f8fafc" : "#0b1116"}
                      strokeWidth={a === agent ? 2.5 : 1.5}
                    />
                    <text x={p.x} y={p.y + 22} textAnchor="middle">{label}</text>
                  </g>
                );
              })}
            </svg>
          )}
        </article>

        <article className="brain-panel">
          <h2>Interactive Specialized Agent Inspection</h2>
          {agent ? (
            <>
              <div className="brain-tools">
                <select aria-label="Inspect specialized agent" value={agent.agent_id} onChange={(e) => select(e.target.value)}>
                  {agents.map((a) => (
                    <option key={a.agent_id} value={a.agent_id}>
                      {a.role} ({a.agent_id})
                    </option>
                  ))}
                </select>
                <span className="brain-badge">Status: {agent.status}</span>
                <span className="brain-badge">Latency: {format(agent.last_latency_ms, 2)} ms</span>
                <span className="brain-badge">Run at: {format(agent.last_run_s)} s</span>
              </div>
              <p>{agent.responsibility}</p>
              {agent.last_error && <p className="brain-alert">{agent.last_error}</p>}
              <div className="brain-grid" style={{ marginTop: 8 }}>
                <div>
                  <strong>Structured Inputs</strong>
                  <pre className="brain-json">{JSON.stringify(agent.recent_inputs, null, 2)}</pre>
                </div>
                <div>
                  <strong>Structured Outputs</strong>
                  <pre className="brain-json">{JSON.stringify(agent.recent_outputs, null, 2)}</pre>
                </div>
              </div>
              <div className="brain-scroll" style={{ maxHeight: 140, marginTop: 8 }}>
                <table>
                  <thead>
                    <tr>
                      <th>Recent messages ({selectedMessages.length})</th>
                      <th>Peer</th>
                      <th>Time · s</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedMessages.slice(-8).reverse().map((m) => (
                      <tr key={m.message_id}>
                        <td>{String(m.payload.kind ?? m.message_type)}</td>
                        <td>{m.sender_agent_id === agent.agent_id ? `→ ${m.recipient_id}` : `← ${m.sender_agent_id}`}</td>
                        <td>{format(m.simulation_time_s)}</td>
                      </tr>
                    ))}
                    {selectedDecisions.slice(-3).map((d) => (
                      <tr key={d.record.decision_id}>
                        <td>Decision: {d.record.selected_intervention}</td>
                        <td>{d.record.outcome ?? "pending"}</td>
                        <td>{format(d.record.simulation_time_s)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <p>Waiting for specialized agent initialization.</p>
          )}
        </article>
      </div>

      <div className="brain-grid">
        <article className="brain-panel">
          <h2>Junction &amp; Approach Observations ({junction_observations.length})</h2>
          {jObs ? (
            <>
              <div className="brain-tools">
                <select aria-label="Inspect junction observation" value={jObs.junction_id} onChange={(e) => selectJunction(e.target.value)}>
                  {junction_observations.map((j) => (
                    <option key={j.junction_id} value={j.junction_id}>
                      {j.junction_id} · {j.is_managed ? "Managed" : "Passive"} ({j.junction_type})
                    </option>
                  ))}
                </select>
                <span className="brain-badge">Phase: {jObs.active_phase_id ?? "Unsignalized"}</span>
                <span className="brain-badge">Remaining: {format(jObs.phase_remaining_s)} s</span>
                <span className="brain-badge">Signal: {jObs.signal_state ?? "N/A"}</span>
              </div>
              <table>
                <tbody>
                  <tr><td>Incoming roads</td><td>{jObs.incoming_road_ids.join(", ") || "None"}</td></tr>
                  <tr><td>Outgoing roads</td><td>{jObs.outgoing_road_ids.join(", ") || "None"}</td></tr>
                  <tr><td>Vehicles / Queue</td><td>{jObs.vehicle_count} active · {format(jObs.queue_length_vehicles, 0)} queued</td></tr>
                  <tr><td>Interval arrivals / departures</td><td>+{jObs.arrival_count} / -{jObs.departure_count}</td></tr>
                  <tr><td>Rolling arrival / departure rate</td><td>{format(jObs.rolling_arrival_rate_veh_h, 0)} / {format(jObs.rolling_departure_rate_veh_h, 0)} veh/h</td></tr>
                  <tr><td>Mean speed / Occupancy / Wait</td><td>{format(jObs.avg_speed_mps)} m/s · {format(jObs.occupancy_ratio, 2)} · {format(jObs.waiting_time_s)} s</td></tr>
                  <tr><td>Downstream capacity / Emergency</td><td>{format(jObs.downstream_capacity_vehicles, 0)} veh · {jObs.emergency_vehicles_present.join(", ") || "None"}</td></tr>
                </tbody>
              </table>
            </>
          ) : (
            <p>Waiting for junction observations.</p>
          )}
        </article>

        <article className="brain-panel">
          <h2>Incident Lifecycle &amp; Multi-Horizon Forecasts</h2>
          <div className="brain-tools">
            <span className="brain-badge">
              Forecast ML:{" "}
              {ml_status?.live_prediction_ml?.mode === "ml_active"
                ? `${ml_status.live_prediction_ml.model_id} v${ml_status.live_prediction_ml.model_version}`
                : "Statistical Fallback"}
            </span>
            <span className="brain-badge">
              Incident ML:{" "}
              {ml_status?.live_incident_ml?.mode === "ml_active"
                ? `${ml_status.live_incident_ml.model_id} v${ml_status.live_incident_ml.model_version}`
                : "Statistical Fallback"}
            </span>
            {ml_status?.live_prediction_ml?.last_inference_ms != null && (
              <span className="brain-badge">ML Latency: {format(ml_status.live_prediction_ml.last_inference_ms, 2)} ms</span>
            )}
          </div>
          <table>
            <thead>
              <tr>
                <th>Horizon</th>
                <th>Forecast MAE (veh)</th>
                <th>RMSE (veh)</th>
                <th>Persistence MAE</th>
                <th>Samples</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(prediction_accuracy).map(([h, acc]) => (
                <tr key={h}>
                  <td>{h}</td>
                  <td>{format(acc.mae_vehicles, 3)}</td>
                  <td>{format(acc.rmse_vehicles, 3)}</td>
                  <td>{format(acc.persistence_mae_vehicles, 3)}</td>
                  <td>{acc.samples}</td>
                </tr>
              ))}
              {!Object.keys(prediction_accuracy).length && (
                <tr><td colSpan={5}>No prediction horizons evaluated yet.</td></tr>
              )}
            </tbody>
          </table>
          <div className="brain-scroll" style={{ maxHeight: 140, marginTop: 10 }}>
            <table>
              <thead>
                <tr>
                  <th>Road</th>
                  <th>Lifecycle stage</th>
                  <th>Evidence</th>
                  <th>Severity</th>
                </tr>
              </thead>
              <tbody>
                {incidents_observed.map((inc) => (
                  <tr key={inc.road_id}>
                    <td>{inc.road_id}</td>
                    <td style={{ color: stageColor(inc.lifecycle_stage) }}>{inc.lifecycle_stage}</td>
                    <td>{format(inc.hypothesis?.evidence_score, 2)}</td>
                    <td>{format(inc.hypothesis?.severity_ratio, 2)}</td>
                  </tr>
                ))}
                {!incidents_observed.length && (
                  <tr><td colSpan={4}>All roads normal from observable telemetry.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </article>
      </div>

      <article className="brain-panel">
        <h2>Explainable Decision Records ({decisions.length})</h2>
        {!decisions.length && <p>No intervention proposals recorded in this run.</p>}
        <div className="brain-scroll">
          {decisions.slice(-20).reverse().map((d) => (
            <Trace key={d.record.decision_id} decision={d} act={session.act} busy={session.busy} />
          ))}
        </div>
      </article>

      <article className="brain-panel">
        <h2>Live Inter-Agent Communication Timeline ({filteredMessages.length})</h2>
        <div className="brain-tools">
          <select aria-label="Filter sender" value={senderFilter} onChange={(e) => setSenderFilter(e.target.value)}>
            <option value="">All senders</option>
            {Array.from(new Set(mergedMessages.map((m) => m.sender_agent_id))).map((id) => (
              <option key={id} value={id}>{id}</option>
            ))}
          </select>
          <select aria-label="Filter recipient" value={recipientFilter} onChange={(e) => setRecipientFilter(e.target.value)}>
            <option value="">All recipients</option>
            {Array.from(new Set(mergedMessages.map((m) => m.recipient_id))).map((id) => (
              <option key={id} value={id}>{id}</option>
            ))}
          </select>
          <select aria-label="Filter message type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="">All types</option>
            {Array.from(new Set(mergedMessages.map((m) => m.message_type))).map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          <input
            aria-label="Filter correlation ID"
            placeholder="Correlation ID..."
            value={corrFilter}
            onChange={(e) => setCorrFilter(e.target.value)}
            style={{ background: "#0b1116", color: "#e2e8f0", border: "1px solid #2b4252", borderRadius: 4, padding: "4px 8px" }}
          />
        </div>
        <div className="brain-scroll">
          <table>
            <thead>
              <tr>
                <th>Time · s</th>
                <th>Sender</th>
                <th>Recipient</th>
                <th>Type</th>
                <th>Kind</th>
                <th>Correlation</th>
              </tr>
            </thead>
            <tbody>
              {filteredMessages.map((m) => (
                <tr key={m.message_id}>
                  <td>{format(m.simulation_time_s)}</td>
                  <td>{m.sender_agent_id}</td>
                  <td>{m.recipient_id}</td>
                  <td>{m.message_type}</td>
                  <td>{String(m.payload.kind ?? "-")}</td>
                  <td title={m.correlation_id}>{m.correlation_id.slice(0, 10)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </article>
    </section>
  );
}
