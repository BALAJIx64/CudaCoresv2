import { useEffect, useState } from "react";
import { Metrics, RunHeader, Trace, format, read, useConsole } from "../agents/console";

interface Arm {throughput_veh_h:number; mean_max_queue:number|null; mean_congestion:number|null; completed:number; unfinished:number; applied:number}
interface Comparison {network_id:string; is_mock:boolean; pairs:{seed:number;MANUAL:Arm;AI_INJECTOR:Arm}[]}
export function AnalyticsPage() {
  const session = useConsole();
  const [runs, setRuns] = useState<{run_id:string}[]>([]);
  const [selected, select] = useState("");
  const [history,setHistory] = useState<Metrics[]>([]);
  const [comparisons,setComparisons] = useState<Comparison[]>([]);
  const [historyError,setHistoryError] = useState("");
  const active = session.data?.status.run_id;
  useEffect(() => {
    const controller = new AbortController(), init={signal:controller.signal};
    async function load() {
      try {
        const [runs,results,records] = await Promise.all([read<{run_id:string}[]>("runs",init),
          read<Comparison[]>("comparisons",init), selected ? read<Metrics[]>(`runs/${encodeURIComponent(selected)}/metrics?limit=3600`,init) : Promise.resolve([])]);
        if (!controller.signal.aborted) {setRuns(runs);setComparisons(results);setHistory(records);setHistoryError("");}
      } catch(e) {if (!controller.signal.aborted) setHistoryError(String(e));}
    }
    void load();
    const refresh = setInterval(load,15000);
    return () => {controller.abort();clearInterval(refresh);};
  },[active, selected]);
  const samples = selected ? history : session.data?.samples ?? [];
  const m = selected ? history[history.length-1] : session.data?.metrics;
  const stats: [string,number|null|undefined][] = [["Active vehicles",m?.active_vehicles],["Speed · m/s",m?.avg_speed_mps],
    ["Observed wait · s",m?.avg_waiting_time_s],["Throughput · veh/h",m?.throughput_veh_per_h],["Trips completed",m?.completed_trips],
    ["Unfinished / unconfirmed",m?.unfinished_or_unconfirmed],["Observed trip · s",m?.avg_observed_trip_time_s],
    ["Emergency trip · s",m?.avg_observed_emergency_trip_s],["Max queue · veh",m?.max_queue_length_vehicles],
    ["Speed deficit ratio",m?.congestion_score],["Applied interventions",m?.applied_interventions],
    ["Rejected interventions",m?.rejected_interventions],["Safety violations",m?.safety_violations]];
  return <section className="brain-console"><RunHeader title="Performance Analytics" session={session}/>
    <p><label>Measurement window <select value={selected} onChange={e=>{select(e.target.value);setHistory([]);}}>
    <option value="">Current run</option>{runs.filter(r=>r.run_id!==active).map(r=><option key={r.run_id}>{r.run_id}</option>)}</select></label>
    {m && ` · ${m.is_mock ? "Synthetic observations" : "Simulator observations"} · ${format(m.simulation_time_s)} s`}</p>
    {historyError && <p role="alert">{historyError}</p>}
    <div className="brain-stats">{stats.map(([name,value])=><div className="brain-stat" key={name}>{name}<strong>{format(value)}</strong></div>)}</div>
    <article className="brain-panel"><h2>Queue history</h2><div className="brain-scroll"><table><thead><tr><th>Simulation time</th><th>Maximum queue</th><th>Mean speed</th><th>Completed trips</th></tr></thead><tbody>
    {samples.slice().reverse().map(s=><tr key={s.simulation_time_s}><td>{format(s.simulation_time_s)} s</td><td>{format(s.max_queue_length_vehicles)} vehicles</td><td>{format(s.avg_speed_mps)} m/s</td><td>{s.completed_trips}</td></tr>)}</tbody></table></div></article>
    {!selected && <article className="brain-panel"><h2>Applied changes</h2>{session.data?.decisions.filter(d=>d.acknowledgement?.status==="applied").map(d=><Trace key={d.record.decision_id} decision={d} busy={session.busy} act={session.act}/>)}</article>}
    <article className="brain-panel"><h2>Matched experiments</h2>{!comparisons.length && <p>No matched experiments have been recorded.</p>}
    {comparisons.map((c,i)=><details key={i}><summary>{c.network_id} · {c.pairs.length} seeds · {c.is_mock ? "synthetic replay" : "simulator execution"}</summary>
    <table><thead><tr><th>Seed / policy</th><th>Throughput · veh/h</th><th>Mean peak queue</th><th>Unfinished</th><th>Applied</th></tr></thead><tbody>
    {c.pairs.flatMap(p=>(["MANUAL","AI_INJECTOR"] as const).map(mode=><tr key={p.seed+mode}><td>{p.seed} / {mode}</td><td>{format(p[mode].throughput_veh_h)}</td><td>{format(p[mode].mean_max_queue)}</td><td>{p[mode].unfinished}</td><td>{p[mode].applied}</td></tr>))}</tbody></table></details>)}</article>
  </section>;
}
