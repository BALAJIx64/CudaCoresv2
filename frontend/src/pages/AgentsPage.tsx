import { useEffect, useMemo, useRef, useState } from "react";
import { Dashboard, RunHeader, Trace, format, useConsole } from "../agents/console";
import { agentName, messageText } from "../agents/messageText";

const roles = ["perception", "incident", "prediction", "signal", "routing", "emergency", "safety", "coordinator"];
const icons = ["◎", "◇", "⌁", "◉", "↗", "✚", "✓", "✳"];

export function AgentsPage() {
  const session = useConsole();
  const { agents = [], messages = [], decisions = [], metrics, matrices, incidents_observed = [], ml_status } = session.data ?? {};
  const [selected, setSelected] = useState("");
  const [category, setCategory] = useState("");
  const [autoScroll, setAutoScroll] = useState(true);
  const feed = useRef<HTMLDivElement>(null);
  const merged = useMemo(() => {
    const map = new Map([...messages, ...session.wsMessages].map(m => [m.message_id, m]));
    return Array.from(map.values()).sort((a,b) => a.simulation_time_s-b.simulation_time_s).slice(-200);
  }, [messages, session.wsMessages]);
  const filtered = merged.filter(m => (!selected || m.sender_agent_id === selected || m.recipient_id === selected) &&
    (!category || m.message_type === category));
  useEffect(() => { if (autoScroll && feed.current) feed.current.scrollTop = feed.current.scrollHeight; }, [filtered.length, filtered[filtered.length-1]?.message_id, autoScroll]);
  const active = agents.filter(a => a.status === "active").length;
  const queues = matrices?.queue_vehicles.filter((v): v is number => v != null) ?? [];
  const pressure = matrices?.congestion_pressure?.filter((v): v is number => v != null);
  const approvals = decisions.filter(d => d.record.outcome === "awaiting approval");
  const selectedAgent = agents.find(a => a.agent_id === selected);
  const stats: [string, string | number][] = [
    ["Active vehicles", format(metrics?.active_vehicles, 0)],
    ["Agents online", agents.length ? `${active} / ${agents.length}` : "Unavailable"],
    ["Average road queue", queues.length ? format(queues.reduce((a,b)=>a+b,0)/queues.length) : "Unavailable"],
    ["Observed incidents", session.data ? incidents_observed.filter(i => i.hypothesis).length : "Unavailable"],
    ["Decisions in view", session.data ? decisions.length : "Unavailable"],
    ["Applied", format(metrics?.applied_interventions, 0)],
    ["Failed in view", session.data ? decisions.filter(d=>d.acknowledgement?.status === "failed").length : "Unavailable"],
    ["Approvals in view", session.data ? approvals.length : "Unavailable"],
    ["Safety violations", format(metrics?.safety_violations, 0)],
  ];
  return <Dashboard>
    <RunHeader title="Intelligence Centre" session={session}/>
    <div className="urban-intro"><div><p className="urban-eyebrow">URBAN INTELLIGENCE / OPERATIONS</p>
      <h2>One network. Eight perspectives.</h2><p>Live observations, coordinated decisions and the evidence behind every action.</p></div>
      <div className="urban-orbit" aria-hidden="true"><span>◎</span></div></div>
    <div className="brain-stats">{stats.map(([label,value]) => <div className="brain-stat" key={label}><span>{label}</span><strong className="urban-value" key={String(value)}>{value}</strong></div>)}</div>
    {approvals.length > 0 && <article className="brain-panel urban-approval"><div className="urban-panel-head"><div><p className="urban-eyebrow">OPERATOR ACTION</p><h2>Approval requested</h2></div><span className="urban-count">{approvals.length} pending</span></div>
      <p>Approval is followed by a fresh safety check. Execution is confirmed separately.</p>{approvals.map(d => <Trace key={d.record.decision_id} decision={d} act={session.act} busy={session.busy}/>)}</article>}
    <div className="urban-main-grid"><div><article className="brain-panel"><div className="urban-panel-head"><div><p className="urban-eyebrow">COLLABORATIVE NETWORK</p><h2>Specialized agents</h2></div><button onClick={()=>setSelected("")}>Show all</button></div>
      <p className="urban-muted">Select an agent to follow its communication.</p>
      <div className="urban-agents">{roles.map((role,i) => {
        const agent = agents.find(a=>a.agent_id === role+"_agent");
        return <button key={role} className="urban-agent" data-selected={selected === agent?.agent_id} disabled={!agent}
          onClick={()=>setSelected(selected === agent?.agent_id ? "" : agent!.agent_id)}>
          <span className={`urban-agent-icon tone-${i}`}>{icons[i]}</span><span><strong>{agent?.role ?? agentName(role+"_agent")}</strong>
          <small>{agent ? agent.status.replace(/_/g," ") : "Awaiting connection"}</small></span><span className={`urban-dot ${agent?.status === "active" ? "online" : ""}`}/></button>;
      })}</div>
      {selectedAgent && <div className="urban-agent-detail"><strong>{selectedAgent.role}</strong><p>{selectedAgent.responsibility}</p><span>Last cycle {format(selectedAgent.last_run_s)} s · {format(selectedAgent.last_latency_ms,2)} ms</span>
        {selectedAgent.last_error && <p role="alert">{selectedAgent.last_error}</p>}
        <details><summary>Technical evidence</summary><pre>{JSON.stringify({inputs:selectedAgent.recent_inputs, outputs:selectedAgent.recent_outputs},null,2)}</pre></details></div>}
    </article>
    <article className="brain-panel"><div className="urban-panel-head"><div><p className="urban-eyebrow">OBSERVABLE CONDITIONS</p><h2>Incidents & forecasts</h2></div><span className="urban-count">{incidents_observed.filter(i=>i.hypothesis).length} active</span></div>
      {incidents_observed.filter(i=>i.hypothesis).length ? incidents_observed.filter(i=>i.hypothesis).slice(0,8).map(i=><div className="urban-condition" key={i.road_id}><span className="urban-alert-dot"/><div><strong>{i.road_id}</strong><p>{i.lifecycle_stage.replace(/_/g," ")} · detected {format(i.hypothesis?.detected_at_s)} s</p></div></div>) : <p className="urban-muted">No active incident hypotheses in the latest observation.</p>}
      <div className="urban-model"><span>Forecast model</span><strong>{ml_status?.live_prediction_ml?.mode?.replace(/_/g," ") ?? "Unavailable"}</strong><small>{ml_status?.live_prediction_ml?.model_id ?? "Awaiting model status"} {ml_status?.live_prediction_ml?.model_version ?? ""}</small></div>
      {pressure && <p className="urban-muted">{pressure.filter(v=>v >= .35).length} roads with congestion pressure ≥ 0.35, among {pressure.length} measured roads.</p>}
    </article></div>
    <article className="brain-panel urban-feed-panel"><div className="urban-panel-head"><div><p className="urban-eyebrow">LIVE COMMUNICATION</p><h2>Agent activity</h2></div><span className={`brain-badge ${session.wsState === "live" ? "live" : "warn"}`}>{session.wsState}</span></div>
      <div className="urban-feed-controls"><select aria-label="Filter agent" value={selected} onChange={e=>setSelected(e.target.value)}><option value="">All agents</option>{agents.map(a=><option value={a.agent_id} key={a.agent_id}>{a.role}</option>)}</select>
        <select aria-label="Filter category" value={category} onChange={e=>setCategory(e.target.value)}><option value="">All categories</option>{Array.from(new Set(merged.map(m=>m.message_type))).sort().map(t=><option key={t} value={t}>{t.replace(/_/g," ")}</option>)}</select>
        <button onClick={()=>setAutoScroll(!autoScroll)} aria-pressed={!autoScroll}>{autoScroll ? "Pause scroll" : "Resume scroll"}</button></div>
      <div className="urban-feed" ref={feed} aria-label="Agent communication">
        {filtered.length ? filtered.map(m=><div className="urban-message" key={m.message_id}><div className="urban-avatar">{agentName(m.sender_agent_id).slice(0,1)}</div><div className="urban-message-body">
          <div className="urban-message-meta"><strong>{agentName(m.sender_agent_id)}</strong><span>→ {agentName(m.recipient_id)}</span><time>{format(m.simulation_time_s)} s</time></div><p>{messageText(m)}</p>
          <details><summary>Evidence</summary><pre>{JSON.stringify({type:m.message_type,correlation:m.correlation_id,payload:m.payload,evidence:m.evidence_refs},null,2)}</pre></details></div></div>) : <p className="urban-empty">{session.wsState === "live" ? "No messages match this filter." : "Waiting for a live connection and agent messages."}</p>}
      </div></article></div>
    <article className="brain-panel"><div className="urban-panel-head"><div><p className="urban-eyebrow">DECISION HISTORY</p><h2>Interventions & outcomes</h2></div><span className="urban-count">{decisions.length} in view</span></div>
      {decisions.length ? <div className="brain-scroll">{decisions.slice(-30).reverse().map(d=><Trace key={d.record.decision_id} decision={d} act={session.act} busy={session.busy}/>)}</div> : <p className="urban-muted">No decisions recorded in this run.</p>}</article>
    <details className="brain-panel"><summary>Junction observations</summary>
      <div className="brain-scroll"><table><thead><tr><th>Junction</th><th>Vehicles</th><th>Queue</th><th>Speed · m/s</th><th>Phase</th><th>Observed at</th></tr></thead>
        <tbody>{(session.data?.junction_observations ?? []).map(j=><tr key={j.junction_id}><td>{j.name}</td><td>{format(j.vehicle_count,0)}</td><td>{format(j.queue_length_vehicles,0)}</td><td>{format(j.avg_speed_mps)}</td><td>{j.active_phase_id ?? "Unavailable"}</td><td>{format(j.simulation_time_s)} s</td></tr>)}</tbody></table></div>
    </details>
  </Dashboard>;
}
