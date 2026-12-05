import { useEffect, useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Dashboard, Metrics, RunHeader, Trace, format, read, useConsole } from "../agents/console";

type Run = {run_id:string; status:string; engine:{is_mock:boolean}};
type Comparison = {network_id:string; is_mock:boolean; pairs:{seed:number; MANUAL: Record<string,number|null>; AI_INJECTOR:Record<string,number|null>; comparison_status?:string}[]};
type Scientific = {seeds:number[]; summary:Record<string,{arms:Record<string,{avg_speed_mps:{mean:number|null;std:number|null}; avg_waiting_time_s:{mean:number|null};max_queue:{mean:number|null};applied:{mean:number|null}}>}>};

function Chart({samples, field, title, unit, color}:{samples:Metrics[];field:keyof Metrics;title:string;unit:string;color:string}) {
  return <article className="brain-panel urban-chart"><div className="urban-panel-head"><div><p className="urban-eyebrow">SIMULATION TELEMETRY</p><h2>{title}</h2></div><span className="urban-count">{unit}</span></div>
    {samples.some(s=>typeof s[field] === "number") ? <div className="urban-chart-area"><ResponsiveContainer width="100%" height="100%">
      <AreaChart data={samples} margin={{top:10,right:10,bottom:5,left:0}}><defs><linearGradient id={String(field)} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={color} stopOpacity={0.35}/><stop offset="100%" stopColor={color} stopOpacity={0}/></linearGradient></defs>
        <CartesianGrid stroke="var(--grid-line)" strokeDasharray="3 8" vertical={false}/><XAxis dataKey="simulation_time_s" tickFormatter={v=>`${format(v,0)}s`} tick={{fill:"var(--muted)",fontSize:11}} minTickGap={30}/>
        <YAxis width={40} tick={{fill:"var(--muted)",fontSize:11}}/><Tooltip contentStyle={{background:"var(--surface)",border:"1px solid var(--border)",borderRadius:10,color:"var(--text)"}} labelFormatter={v=>`Simulation time ${format(Number(v))} s`} formatter={(value)=>[`${format(Number(value))} ${unit}`,title]}/>
        <Area type="monotone" dataKey={field} stroke={color} strokeWidth={2} fill={`url(#${String(field)})`} connectNulls={false} isAnimationActive={false}/></AreaChart></ResponsiveContainer></div> : <p className="urban-empty">No measurements available in this window.</p>}</article>;
}

export function AnalyticsPage() {
  const session=useConsole();
  const [runs,setRuns]=useState<Run[]>([]), [selected,setSelected]=useState(""), [history,setHistory]=useState<Metrics[]>([]);
  const [range,setRange]=useState(300), [comparisons,setComparisons]=useState<Comparison[]>([]), [scientific,setScientific]=useState<Scientific|null>(null);
  const [error,setError]=useState("");
  useEffect(()=>{
    const controller=new AbortController();
    const load=async()=>{
      try {
        const [list,comp,records] = await Promise.all([read<Run[]>("runs",{signal:controller.signal}),read<Comparison[]>("comparisons",{signal:controller.signal}),
          selected ? read<Metrics[]>(`runs/${encodeURIComponent(selected)}/metrics?limit=3600`,{signal:controller.signal}) : Promise.resolve([])]);
        const science=await read<Scientific | null>("benchmark/scientific",{signal:controller.signal}).catch(()=>null);
        if(!controller.signal.aborted){setRuns(list);setComparisons(comp);setHistory(records);setScientific(science?.summary ? science : null);setError("");}
      } catch(e) {if(!controller.signal.aborted)setError(String(e));}
    };
    void load(); const timer=setInterval(load,15000); return ()=>{controller.abort();clearInterval(timer);};
  },[selected,session.data?.status.run_id]);
  const all=selected ? history : session.data?.samples ?? [];
  const end=all[all.length-1]?.simulation_time_s ?? 0;
  const samples=all.filter(s=>range===0 || s.simulation_time_s>=end-range);
  const m=selected ? history[history.length-1] : session.data?.metrics;
  const status=session.data?.ml_status;
  const stats:[string,number|null|undefined,string][]=[
    ["Active vehicles",m?.active_vehicles,"vehicles"],["Average speed",m?.avg_speed_mps,"m/s"],["Average wait",m?.avg_waiting_time_s,"seconds"],
    ["Throughput",m?.throughput_veh_per_h,"vehicles / hour"],["Completed trips",m?.completed_trips,"journeys"],["Maximum queue",m?.max_queue_length_vehicles,"vehicles"],
    ["Applied interventions",m?.applied_interventions,"confirmed"],["Safety violations",m?.safety_violations,"reported"]];
  return <Dashboard><RunHeader title="Performance Analytics" session={session}/>
    <div className="urban-intro urban-intro-small"><div><p className="urban-eyebrow">PERFORMANCE ANALYTICS</p><h2>Understanding the flow.</h2><p>A closer look at how the network moves, waits and responds.</p></div></div>
    <div className="urban-toolbar"><label>Run <select value={selected} onChange={e=>{setSelected(e.target.value);setHistory([]);}}><option value="">Current run</option>{runs.filter(r=>r.run_id!==session.data?.status.run_id).map(r=><option key={r.run_id} value={r.run_id}>{r.run_id} · {r.engine.is_mock ? "mock" : "SUMO"}</option>)}</select></label>
      <label>Time range <select value={range} onChange={e=>setRange(Number(e.target.value))}><option value={60}>Last 60 s</option><option value={300}>Last 5 min</option><option value={900}>Last 15 min</option><option value={0}>All available</option></select></label>
      <span className={`brain-badge ${m?.is_mock ? "mock" : "live"}`}>{m ? m.is_mock ? "Synthetic observations" : selected ? "Historical SUMO observations" : "Live SUMO observations" : "Awaiting data"}</span></div>
    {error && <p role="alert">Historical measurements are temporarily unavailable.</p>}
    <div className="brain-stats">{stats.map(([name,value,unit])=><div className="brain-stat" key={name}><span>{name}</span><strong className="urban-value" key={String(value)}>{format(value)}</strong><small>{unit}</small></div>)}</div>
    <div className="brain-grid"><Chart samples={samples} field="avg_speed_mps" title="Network speed" unit="m/s" color="#819ba8"/><Chart samples={samples} field="avg_waiting_time_s" title="Average waiting time" unit="s" color="#bd8d79"/>
      <Chart samples={samples} field="max_queue_length_vehicles" title="Maximum road queue" unit="vehicles" color="#78968a"/><Chart samples={samples} field="active_vehicles" title="Active vehicles" unit="vehicles" color="#a8becf"/>
      <Chart samples={samples} field="throughput_veh_per_h" title="Network throughput" unit="veh/h" color="#718b96"/></div>
    <div className="brain-grid"><article className="brain-panel"><p className="urban-eyebrow">INTERVENTIONS</p><h2>Execution outcomes</h2><div className="urban-outcomes"><div><strong>{format(m?.applied_interventions,0)}</strong><span>Applied</span></div><div><strong>{format(m?.rejected_interventions,0)}</strong><span>Rejected or failed</span></div><div><strong>{format(m?.safety_violations,0)}</strong><span>Safety violations</span></div></div>
      {!selected && (session.data?.decisions.filter(d=>d.acknowledgement?.status==="applied").slice(-5).reverse().map(d=><Trace key={d.record.decision_id} decision={d} busy={session.busy} act={session.act}/>))}</article>
      <article className="brain-panel"><p className="urban-eyebrow">PREDICTIVE INTELLIGENCE</p><h2>Forecasting models</h2><div className="urban-model"><span>Forecast service</span><strong>{status?.live_prediction_ml?.mode?.replace(/_/g," ") ?? "Unavailable"}</strong><small>{status?.live_prediction_ml?.model_id ?? "Awaiting status"} {status?.live_prediction_ml?.model_version ?? ""}</small></div>
      <div className="urban-horizons">{["10","30","60"].map(h=><div key={h}><strong>{h}s</strong><span>Queue forecast</span><small>Observed MAE {format(session.data?.prediction_accuracy?.[h+"s"]?.mae_vehicles,2)}</small></div>)}</div>
      <p className="urban-muted">Incident classifier {status?.live_incident_ml?.mode?.replace(/_/g," ") ?? "unavailable"}. Its output is advisory and may miss disruptions or raise false alerts.</p></article></div>
    {!selected && <article className="brain-panel"><p className="urban-eyebrow">LIVE NETWORK</p><h2>Road congestion pressure</h2>
      <p className="urban-muted">Highest measured queue pressure across observed roads.</p>
      <div className="urban-roads">{(session.data?.matrices?.road_ids ?? []).map((id,i)=>({id,pressure:session.data?.matrices?.congestion_pressure?.[i]}))
        .filter((r):r is {id:string;pressure:number}=>r.pressure != null).sort((a,b)=>b.pressure-a.pressure).slice(0,6)
        .map(r=><div key={r.id}><span>{r.id}</span><div className="urban-bar"><i style={{width:`${Math.min(100,Math.max(0,r.pressure*100))}%`}}/></div><strong>{format(r.pressure,2)}</strong></div>)}</div>
      {!session.data?.matrices && <p className="urban-muted">Road measurements are unavailable.</p>}</article>}
    <article className="brain-panel"><p className="urban-eyebrow">OFFLINE EXPERIMENTS</p><h2>Manual & AI comparisons</h2><p className="urban-muted">Offline simulation experiments are separate from live observations. Results may include regressions.</p>
      {scientific ? <details><summary>Phase 9 · {scientific.seeds.length} seeds</summary><div className="brain-scroll"><table><thead><tr><th>Scenario</th><th>Policy</th><th>Speed · m/s</th><th>Wait · s</th><th>Queue</th><th>Applied</th></tr></thead><tbody>{Object.entries(scientific.summary).flatMap(([scenario,data])=>Object.entries(data.arms).map(([arm,v])=><tr key={scenario+arm}><td>{scenario.replace(/_/g," ")}</td><td>{arm.replace(/_/g," ")}</td><td>{format(v.avg_speed_mps.mean,3)}</td><td>{format(v.avg_waiting_time_s.mean)}</td><td>{format(v.max_queue.mean)}</td><td>{format(v.applied.mean)}</td></tr>))}</tbody></table></div></details> : <p className="urban-muted">Scientific benchmark data is unavailable on this installation.</p>}
      {comparisons.map((c,i)=><details key={i}><summary>{c.network_id} · {c.pairs.length} seeds · {c.is_mock ? "synthetic replay" : "simulation"}</summary><div className="brain-scroll"><table><thead><tr><th>Seed</th><th>Policy</th><th>Throughput · veh/h</th><th>Peak queue</th><th>Unfinished</th></tr></thead><tbody>{c.pairs.flatMap(p=>(["MANUAL","AI_INJECTOR"] as const).map(mode=><tr key={p.seed+mode}><td>{p.seed}</td><td>{mode === "MANUAL" ? "Manual" : "AI Injector"}</td><td>{format(p[mode].throughput_veh_h)}</td><td>{format(p[mode].mean_max_queue)}</td><td>{format(p[mode].unfinished)}</td></tr>))}</tbody></table></div></details>)}</article>
    <details className="brain-panel"><summary>About the forecast measurements</summary><p>Mean absolute error is the average difference between a queue forecast and a later observed queue, measured in vehicles. Lower values indicate smaller observed errors. Forecasts and observations are not a measure of causal benefit.</p></details>
  </Dashboard>;
}
