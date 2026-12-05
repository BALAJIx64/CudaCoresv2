import { useMemo, useState } from "react";
import type { AgentMessage } from "../types/contracts";
import type { ConsoleData, Decision } from "./console";
import { agentName } from "./messageText";

const roles = ["perception","incident","prediction","signal","routing","emergency","safety","coordinator"];
const colors = ["#38bdf8","#fbbf24","#c084fc","#2dd4bf","#60a5fa","#fb7185","#a3e635","#818cf8"];

export function routeOverlay(decision: Decision, now: number): {roads:string[]; state:"proposed"|"applied"} | null {
  if (decision.proposal.action_type !== "reroute_vehicle" || now-decision.record.simulation_time_s > 60) return null;
  const status = decision.acknowledgement?.status ?? decision.record.outcome;
  if (["failed","rejected","expired","cancelled"].includes(status ?? "")) return null;
  const route = decision.command?.command_type === "reroute_vehicle" ? decision.command.new_route_road_ids : decision.proposal.target_parameters.route;
  if (!Array.isArray(route) || !route.every(r=>typeof r==="string")) return null;
  return {roads:route, state:status === "applied" ? "applied" : "proposed"};
}

export function Topology({data,messages,onAgent}:{data:ConsoleData;messages:AgentMessage[];onAgent:(id:string)=>void}) {
  const [view,setView]=useState<"physical"|"logical">("physical");
  const [chosen,setChosen]=useState("");
  const [zoom,setZoom]=useState(1);
  const network=data.network;
  const junctions=network?.junctions ?? [];
  const points=useMemo(()=>{
    const map=new Map<string,{x:number;y:number}>();
    if (!junctions.length) return map;
    const xs=junctions.map(j=>j.x_m),ys=junctions.map(j=>j.y_m);
    const minX=Math.min(...xs), minY=Math.min(...ys), span=Math.max(Math.max(...xs)-minX,Math.max(...ys)-minY,1);
    junctions.forEach(j=>map.set(j.junction_id,{x:50+(j.x_m-minX)*600/span,y:650-(j.y_m-minY)*600/span}));
    return map;
  },[network]);
  const overlays=data.decisions.map(d=>routeOverlay(d,data.status.simulation_time_s ?? 0)).filter((v):v is NonNullable<typeof v>=>v!==null);
  const logical=new Map(roles.map((r,i)=>[r+"_agent",{x:350+235*Math.cos(2*Math.PI*i/8-Math.PI/2),y:350+235*Math.sin(2*Math.PI*i/8-Math.PI/2)}]));
  const edges=new Map(messages.slice(-40).map(m=>[m.sender_agent_id+"/"+m.recipient_id,m]));
  const road=network?.roads.find(r=>r.road_id===chosen);
  const junction=junctions.find(j=>j.junction_id===chosen);
  const index=data.matrices?.road_ids.indexOf(chosen) ?? -1;
  return <article className="brain-panel cyber-topology"><div className="urban-panel-head"><div><p className="urban-eyebrow">LIVE NETWORK</p><h2>Connections in motion.</h2></div>
    <div className="topology-controls"><button aria-pressed={view==="physical"} onClick={()=>{setView("physical");setChosen("");}}>Traffic network</button><button aria-pressed={view==="logical"} onClick={()=>{setView("logical");setChosen("");}}>Agent network</button></div></div>
    <p className="urban-muted">{view==="physical" ? "Road connections use junction coordinates. Lines are schematic, not road geometry." : "Connections show recent messages between specialized agents."}</p>
    <div className="topology-viewport"><div className="topology-zoom"><button onClick={()=>setZoom(Math.min(2,zoom+.25))} aria-label="Zoom in">+</button><button onClick={()=>setZoom(Math.max(.75,zoom-.25))} aria-label="Zoom out">−</button><button onClick={()=>setZoom(1)}>Fit</button></div>
    <svg viewBox={`${350-350/zoom} ${350-350/zoom} ${700/zoom} ${700/zoom}`} role="img" aria-label={view==="physical"?"Physical traffic network":"Logical agent network"}>
      {view==="physical" ? <>{network?.roads.map(r=>{const a=points.get(r.from_junction_id),b=points.get(r.to_junction_id);if(!a||!b)return null;
        const i=data.matrices?.road_ids.indexOf(r.road_id) ?? -1;const pressure=i>=0?data.matrices?.congestion_pressure[i]:null;
        const incident=data.incidents_observed?.find(v=>v.road_id===r.road_id && v.hypothesis);
        const overlay=overlays.find(o=>o.roads.includes(r.road_id)&&o.state==="applied") ?? overlays.find(o=>o.roads.includes(r.road_id));
        const color=overlay ? overlay.state==="applied"?"#10b981":"#60a5fa" : incident?"#fb7185" : pressure==null?"#64748b":pressure>=.7?"#fb923c":pressure>=.35?"#fbbf24":"#6b7280";
        return <line key={r.road_id} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={color} strokeWidth={chosen===r.road_id?8:4} strokeDasharray={overlay?.state==="proposed"||pressure==null?"8 6":undefined} onClick={()=>setChosen(r.road_id)}><title>{r.road_id}</title></line>})}
        {junctions.map(j=>{const p=points.get(j.junction_id);return p && <circle key={j.junction_id} cx={p.x} cy={p.y} r={j.is_managed?8:5} fill={chosen===j.junction_id?"#fff":j.is_managed?"#10b981":"#a1a1aa"} onClick={()=>setChosen(j.junction_id)}><title>{j.name}</title></circle>})}</> :
        <>{Array.from(edges,([key,m])=>{const a=logical.get(m.sender_agent_id),b=logical.get(m.recipient_id);return a&&b&&<line key={key} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={colors[roles.indexOf(m.sender_agent_id.replace("_agent",""))]} opacity=".45" strokeWidth="2"><title>{agentName(m.sender_agent_id)} to {agentName(m.recipient_id)}</title></line>})}
        {roles.map((r,i)=>{const p=logical.get(r+"_agent")!;return <g key={r} onClick={()=>onAgent(r+"_agent")} role="button" tabIndex={0} onKeyDown={e=>{if(e.key==="Enter"||e.key===" ")onAgent(r+"_agent")}}><circle cx={p.x} cy={p.y} r="22" fill="#111" stroke={colors[i]} strokeWidth="3"/><text x={p.x} y={p.y+42} fill={colors[i]} textAnchor="middle" fontSize="16">{r}</text></g>})}</>}
    </svg></div>
    <div className="topology-legend">Grey · observed road　 Amber · congestion　 Red · inferred disruption　 Blue dashed · proposed route　 Emerald · acknowledged route</div>
    {road && <p><strong>{road.road_id}</strong> · queue {index<0?"Unavailable":data.matrices?.queue_vehicles[index] ?? "Unavailable"} vehicles · occupancy {index<0?"Unavailable":data.matrices?.occupancy_ratio[index] ?? "Unavailable"} · capacity {road.capacity_vehicles} vehicles</p>}
    {junction && <p><strong>{junction.name}</strong> · {junction.is_managed?"Managed":"Passive"} junction · {network?.roads.filter(r=>r.from_junction_id===junction.junction_id||r.to_junction_id===junction.junction_id).length} connected roads</p>}
    {!network && view==="physical" && <p>Network metadata is unavailable.</p>}
  </article>;
}
