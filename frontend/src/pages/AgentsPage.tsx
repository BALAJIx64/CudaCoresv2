import { useMemo, useState } from "react";
import { RunHeader, Trace, format, useConsole } from "../agents/console";

function stageColor(stage: string) {
  if (stage === "persistent_disruption") return "#ef4444";
  if (stage === "emerging_abnormality" || stage === "active_intervention") return "#f59e0b";
  if (stage === "recovery") return "#38bdf8";
  return "#14b8a6";
}

export function AgentsPage() {
  const session = useConsole();
  const [selected, select] = useState("");
  const [senderFilter, setSenderFilter] = useState("");
  const [recipientFilter, setRecipientFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [corrFilter, setCorrFilter] = useState("");

  const { agents = [], messages = [], decisions = [], metrics, network, matrices } = session.data ?? {};
  const mergedMessages = useMemo(() => {
    const byId = new Map(messages.map((m) => [m.message_id, m]));
    for (const m of session.wsMessages) {
      byId.set(m.message_id, m);
    }
    return Array.from(byId.values()).slice(-120);
  }, [messages, session.wsMessages]);

  const agent = agents.find((a) => a.agent_id === selected) ?? agents[0];
  const pendingApprovals = decisions.filter((d) => d.record.outcome === "awaiting approval");

  // Derive junction layout from actual NetworkDefinition coordinates when available
  const positions = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    const juncs = network?.junctions ?? [];
    if (juncs.length > 0) {
      const xs = juncs.map((j) => j.x_m);
      const ys = juncs.map((j) => j.y_m);
      const minX = Math.min(...xs), maxX = Math.max(...xs);
      const minY = Math.min(...ys), maxY = Math.max(...ys);
      const spanX = Math.max(1, maxX - minX);
      const spanY = Math.max(1, maxY - minY);
      for (const j of juncs) {
        map.set(j.junction_id, {
          x: 50 + (380 * (j.x_m - minX)) / spanX,
          y: 260 - (210 * (j.y_m - minY)) / spanY,
        });
      }
      for (const a of agents) {
        const p = map.get(a.junction_id);
        if (p) map.set(a.agent_id, p);
      }
    } else {
      agents.forEach((a, i) => {
        const angle = (2 * Math.PI * i) / Math.max(1, agents.length) - Math.PI / 2;
        map.set(a.agent_id, { x: 240 + 155 * Math.cos(angle), y: 150 + 106 * Math.sin(angle) });
      });
    }
    map.set("coordinator", { x: 240, y: 155 });
    return map;
  }, [network, agents]);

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
  const roadIndex = new Map((matrices?.road_ids ?? []).map((id, idx) => [id, idx]));

  const selectedIncoming = network?.roads.filter((r) => r.to_junction_id === agent?.junction_id) ?? [];
  const selectedOutgoing = network?.roads.filter((r) => r.from_junction_id === agent?.junction_id) ?? [];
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
          <h2>Topology &amp; Agent Connectivity ({agents.length} agents)</h2>
          {!agents.length ? (
            <p>Waiting for a network definition and telemetry snapshot.</p>
          ) : (
            <svg className="brain-map" viewBox="0 0 480 310" aria-label="Topology-derived agent connectivity">
              <defs>
                <marker id="brain-arrow" viewBox="0 0 8 6" refX="8" refY="3" markerWidth="6" markerHeight="5" orient="auto">
                  <path d="M0 0L8 3L0 6" fill="#38bdf8" />
                </marker>
              </defs>
              {(network?.roads ?? []).map((r) => {
                const a = positions.get(r.from_junction_id);
                const b = positions.get(r.to_junction_id);
                if (!a || !b) return null;
                const idx = roadIndex.get(r.road_id);
                const pressure = idx != null ? matrices?.congestion_pressure?.[idx] : null;
                const stroke = pressure != null && pressure >= 0.7 ? "#ef4444" : pressure != null && pressure >= 0.35 ? "#f59e0b" : "#2b4252";
                return (
                  <line key={r.road_id} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={stroke} strokeWidth="2" opacity="0.75">
                    <title>{r.road_id} · pressure {format(pressure, 2)}</title>
                  </line>
                );
              })}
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
                    x2={b.x - 13 * ((b.x - a.x) / d)}
                    y2={b.y - 13 * ((b.y - a.y) / d)}
                    stroke="#38bdf8"
                    strokeDasharray="4 3"
                    markerEnd="url(#brain-arrow)"
                  >
                    <title>{String(m.payload.kind)} · {m.simulation_time_s} s</title>
                  </line>
                );
              })}
              <circle cx="240" cy="155" r="10" fill="#eab308" />
              <text x="240" y="177" textAnchor="middle">Coordinator</text>
              {agents.map((a) => {
                const p = positions.get(a.agent_id)!;
                const stages = Object.values(a.approaches).map((ap) => ap.lifecycle_stage ?? "normal");
                const worst = stages.includes("persistent_disruption")
                  ? "persistent_disruption"
                  : stages.includes("active_intervention")
                  ? "active_intervention"
                  : stages.includes("emerging_abnormality")
                  ? "emerging_abnormality"
                  : stages.includes("recovery")
                  ? "recovery"
                  : "normal";
                return (
                  <g
                    key={a.agent_id}
                    role="button"
                    tabIndex={0}
                    aria-label={a.junction_id}
                    onClick={() => select(a.agent_id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") select(a.agent_id);
                    }}
                  >
                    <circle
                      cx={p.x}
                      cy={p.y}
                      r={a === agent ? 12 : 9}
                      fill={stageColor(worst)}
                      stroke={a === agent ? "#f8fafc" : "#0b1116"}
                      strokeWidth={a === agent ? 2.5 : 1.5}
                    />
                    <text x={p.x} y={p.y + 22} textAnchor="middle">{a.junction_id}</text>
                  </g>
                );
              })}
            </svg>
          )}
        </article>

        <article className="brain-panel">
          <h2>Interactive Agent Inspection</h2>
          {agent ? (
            <>
              <div className="brain-tools">
                <select aria-label="Inspect junction" value={agent.agent_id} onChange={(e) => select(e.target.value)}>
                  {agents.map((a) => (
                    <option key={a.agent_id} value={a.agent_id}>
                      {a.junction_id} ({a.agent_id})
                    </option>
                  ))}
                </select>
                <span className="brain-badge">
                  Signal: {matrices?.signal_state?.[agent.junction_id] ?? "Unavailable"}
                </span>
                <span className="brain-badge">
                  Observed: {format(agent.observation?.simulation_time_s)} s
                </span>
              </div>
              <p>
                Incoming: {selectedIncoming.map((r) => r.road_id).join(", ") || Object.keys(agent.approaches).join(", ")} ·
                Outgoing: {selectedOutgoing.map((r) => r.road_id).join(", ") || "None"}
              </p>
              <table>
                <thead>
                  <tr>
                    <th>Approach</th>
                    <th>Stage</th>
                    <th>Queue (obs)</th>
                    <th>Occ</th>
                    <th>10s Forecast (est)</th>
                    <th>Pressure</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(agent.approaches).map(([road, ap]) => {
                    const local = agent.observation?.local_road_states.find((r) => r.road_id === road);
                    const idx = roadIndex.get(road);
                    const pressure = idx != null ? matrices?.congestion_pressure?.[idx] : null;
                    return (
                      <tr key={road}>
                        <td>{road}</td>
                        <td>{(ap.lifecycle_stage ?? "normal").replace(/_/g, " ")}</td>
                        <td>{format(local?.queue_length_vehicles, 0)}</td>
                        <td>{local?.occupancy_ratio != null ? `${Math.round(local.occupancy_ratio * 100)}%` : "Unavailable"}</td>
                        <td>{format(ap.forecast?.queue_vehicles)}</td>
                        <td>{format(pressure, 2)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p>
                Downstream capacity:{" "}
                {selectedOutgoing.length
                  ? selectedOutgoing
                      .map((r) => {
                        const idx = roadIndex.get(r.road_id);
                        const res = idx != null ? matrices?.residual_capacity_vehicles?.[idx] : null;
                        return `${r.road_id}: ${format(res, 0)} veh`;
                      })
                      .join(" · ")
                  : "No outgoing roads"}
              </p>
              <p>
                Recent messages ({selectedMessages.length}) · Agent decisions ({selectedDecisions.length})
              </p>
            </>
          ) : (
            <p>Waiting for junction observations.</p>
          )}
        </article>
      </div>

      <article className="brain-panel">
        <h2>Explainable Decision Records ({decisions.length})</h2>
        {decisions.length ? (
          decisions
            .slice()
            .reverse()
            .map((d) => <Trace key={d.record.decision_id} decision={d} act={session.act} busy={session.busy} />)
        ) : (
          <p>No intervention proposals recorded in this run.</p>
        )}
      </article>

      <article className="brain-panel">
        <h2>Live Inter-Agent Communication Timeline ({filteredMessages.length})</h2>
        <div className="brain-filters">
          <select aria-label="Filter sender" value={senderFilter} onChange={(e) => setSenderFilter(e.target.value)}>
            <option value="">All senders</option>
            {Array.from(new Set(mergedMessages.map((m) => m.sender_agent_id))).map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <select aria-label="Filter recipient" value={recipientFilter} onChange={(e) => setRecipientFilter(e.target.value)}>
            <option value="">All recipients</option>
            {Array.from(new Set(mergedMessages.map((m) => m.recipient_id))).map((r) => (
              <option key={r} value={r}>{r}</option>
            ))}
          </select>
          <select aria-label="Filter message type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="">All message types</option>
            {Array.from(new Set(mergedMessages.map((m) => m.message_type))).map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          <input
            aria-label="Filter correlation ID"
            placeholder="Correlation ID…"
            value={corrFilter}
            onChange={(e) => setCorrFilter(e.target.value)}
          />
        </div>
        <div className="brain-scroll">
          <table>
            <thead>
              <tr>
                <th>Sim time</th>
                <th>Type</th>
                <th>Sender → Recipient</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {filteredMessages.map((m) => (
                <tr key={m.message_id}>
                  <td>{format(m.simulation_time_s)} s</td>
                  <td>{m.message_type}</td>
                  <td>
                    {m.sender_agent_id} → {m.recipient_id}
                  </td>
                  <td>
                    <details>
                      <summary>{String(m.payload.kind)}</summary>
                      <pre>{JSON.stringify({ correlation: m.correlation_id, ...m.payload }, null, 2)}</pre>
                    </details>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </article>
    </section>
  );
}
