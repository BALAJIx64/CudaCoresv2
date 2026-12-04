import { useState } from "react";
import { RunHeader, Trace, format, useConsole } from "../agents/console";

export function AgentsPage() {
  const session = useConsole();
  const [selected, select] = useState("");
  const {agents = [], messages = [], decisions = [], metrics} = session.data ?? {};
  const agent = agents.find(a => a.agent_id === selected) ?? agents[0];
  const positions = new Map(agents.map((a,i) => {
    const angle = 2*Math.PI*i/agents.length - Math.PI/2;
    return [a.agent_id, {x:240+155*Math.cos(angle), y:150+106*Math.sin(angle)}];
  }));
  positions.set("coordinator", {x:240,y:150});
  const links = new Map(messages.map(m => [m.sender_agent_id + "/" + m.recipient_id, m]));
  return <section className="brain-console"><RunHeader title="Agent Intelligence Centre" session={session}/>
    {metrics && <div className="brain-stats">
      <div className="brain-stat">Active vehicles<strong>{format(metrics.active_vehicles, 0)}</strong></div>
      <div className="brain-stat">Mean speed · m/s<strong>{format(metrics.avg_speed_mps)}</strong></div>
      <div className="brain-stat">Max queue · veh<strong>{format(metrics.max_queue_length_vehicles, 0)}</strong></div>
      <div className="brain-stat">Speed deficit<strong>{format(metrics.congestion_score, 2)}</strong></div>
      <div className="brain-stat">Applied actions<strong>{format(metrics.applied_interventions, 0)}</strong></div>
    </div>}
    <div className="brain-grid"><article className="brain-panel"><h2>Agent network</h2>
    {!agents.length ? <p>Waiting for a network definition.</p> : <svg className="brain-map" viewBox="0 0 480 310" aria-label="Observed agent communication">
      <defs><marker id="brain-arrow" viewBox="0 0 8 6" refX="8" refY="3" markerWidth="8" markerHeight="6" orient="auto"><path d="M0 0L8 3L0 6" fill="#51857b"/></marker></defs>
      {Array.from(links,([key,m]) => { const a=positions.get(m.sender_agent_id),b=positions.get(m.recipient_id);
        if (!a || !b) return null;
        const d=Math.hypot(a.x-b.x,a.y-b.y) || 1;
        return <line key={key} x1={a.x} y1={a.y} x2={b.x-13*(b.x-a.x)/d} y2={b.y-13*(b.y-a.y)/d} stroke="#9db9b2" markerEnd="url(#brain-arrow)"><title>{String(m.payload.kind)} · {m.simulation_time_s} s</title></line>;
      })}
      <circle cx="240" cy="150" r="12" fill="#dba458"/><text x="240" y="180" textAnchor="middle">Coordinator</text>
      {agents.map(a => {const p=positions.get(a.agent_id)!; return <g key={a.agent_id} role="button" tabIndex={0} aria-label={a.junction_id}
        onClick={() => select(a.agent_id)} onKeyDown={e => {if(e.key==="Enter" || e.key===" ") select(a.agent_id);}}>
        <circle cx={p.x} cy={p.y} r={a===agent ? 13 : 9} fill={a===agent ? "#145a49" : "#6c9e90"}/>
        <text x={p.x} y={p.y+29} textAnchor="middle">{a.junction_id}</text></g>;})}</svg>}</article>
    <article className="brain-panel"><h2>Junction inspection</h2>{agent ? <>
      <select aria-label="Inspect junction" value={agent.agent_id} onChange={e => select(e.target.value)}>{agents.map(a => <option key={a.agent_id} value={a.agent_id}>{a.junction_id}</option>)}</select>
      <p>{agent.agent_id} · observed at {format(agent.observation?.simulation_time_s)} s</p>
      <table><thead><tr><th>Approach</th><th>Stage</th><th>Queue now</th><th>10 s forecast</th><th>Mean absolute error</th></tr></thead><tbody>{Object.entries(agent.approaches).map(([road,a]) =>
        <tr key={road}><td>{road}</td><td>{(a.lifecycle_stage ?? "normal").replace(/_/g, " ")}</td><td>{format(agent.observation?.local_road_states.find(r=>r.road_id===road)?.queue_length_vehicles)}</td><td>{format(a.forecast?.queue_vehicles)}</td><td>{format(a.queue_mae_vehicles)}</td></tr>)}</tbody></table>
      {Object.entries(agent.approaches).filter(([,a]) => a.hypothesis).map(([road,a]) => <p key={road}>{road} · {a.hypothesis?.kind} since {format(a.hypothesis?.detected_at_s)} s</p>)}</> : <p>Waiting for junction observations.</p>}</article></div>
    <article className="brain-panel"><h2>Decision records</h2>{decisions.length ? decisions.slice().reverse().map(d=><Trace key={d.record.decision_id} decision={d} act={session.act} busy={session.busy}/>) : <p>No intervention proposals in this run.</p>}</article>
    <article className="brain-panel"><h2>Message traffic</h2><div className="brain-scroll"><table><thead><tr><th>Sim time</th><th>Sender → recipient</th><th>Message</th></tr></thead>
    <tbody>{messages.slice().reverse().map(m => <tr key={m.message_id}><td>{format(m.simulation_time_s)} s</td><td>{m.sender_agent_id} → {m.recipient_id}</td>
    <td><details><summary>{String(m.payload.kind)}</summary><pre>{JSON.stringify({correlation:m.correlation_id,...m.payload},null,2)}</pre></details></td></tr>)}</tbody></table></div></article>
  </section>;
}
