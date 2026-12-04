import { useEffect, useState } from "react";
import { Metrics, RunHeader, Trace, format, read, useConsole } from "../agents/console";

interface Arm {
  throughput_veh_h: number;
  mean_max_queue: number | null;
  mean_congestion: number | null;
  completed: number;
  unfinished: number;
  applied: number;
}

interface Comparison {
  network_id: string;
  is_mock: boolean;
  pairs: { seed: number; MANUAL: Arm; AI_INJECTOR: Arm; comparison_status?: string }[];
}

function TrendChart({
  samples,
  pick,
  label,
  stroke,
}: {
  samples: Metrics[];
  pick: (m: Metrics) => number | null;
  label: string;
  stroke: string;
}) {
  if (samples.length < 2) return <p>Need at least two samples for {label}.</p>;
  const start = samples[0].simulation_time_s;
  const end = samples[samples.length - 1].simulation_time_s;
  const values = samples.map(pick).filter((v): v is number => v != null);
  if (!values.length || end <= start) return <p>No measurements available for {label}.</p>;
  const peak = Math.max(1, ...values);
  let connected = false;
  const path = samples
    .map((s) => {
      const val = pick(s);
      if (val == null) {
        connected = false;
        return "";
      }
      const segment = connected ? "L" : "M";
      connected = true;
      return `${segment}${48 + (620 * (s.simulation_time_s - start)) / (end - start)},${134 - (110 * val) / peak}`;
    })
    .join(" ");
  return (
    <svg viewBox="0 0 710 168" role="img" aria-label={label} style={{ width: "100%", maxHeight: "14rem" }}>
      <path d="M48 24 V134 H668" fill="none" stroke="#334155" />
      <path d={path} fill="none" stroke={stroke} strokeWidth="2.5" />
      <g fill="#94a3b8" fontSize="12">
        <text x="4" y="29">{format(peak)}</text>
        <text x="17" y="136">0</text>
        <text x="48" y="157">{format(start)} s</text>
        <text x="668" y="157" textAnchor="end">{format(end)} s</text>
      </g>
    </svg>
  );
}

export function AnalyticsPage() {
  const session = useConsole();
  const [runs, setRuns] = useState<{ run_id: string; status: string; engine: { is_mock: boolean } }[]>([]);
  const [selected, select] = useState("");
  const [history, setHistory] = useState<Metrics[]>([]);
  const [comparisons, setComparisons] = useState<Comparison[]>([]);
  const [historyError, setHistoryError] = useState("");
  const active = session.data?.status.run_id;

  useEffect(() => {
    const controller = new AbortController();
    const init = { signal: controller.signal };
    async function load() {
      try {
        const [runList, results, records] = await Promise.all([
          read<{ run_id: string; status: string; engine: { is_mock: boolean } }[]>("runs", init),
          read<Comparison[]>("comparisons", init),
          selected
            ? read<Metrics[]>(`runs/${encodeURIComponent(selected)}/metrics?limit=3600`, init)
            : Promise.resolve([]),
        ]);
        if (!controller.signal.aborted) {
          setRuns(runList);
          setComparisons(results);
          setHistory(records);
          setHistoryError("");
        }
      } catch (e) {
        if (!controller.signal.aborted) setHistoryError(String(e));
      }
    }
    void load();
    const refresh = setInterval(load, 15000);
    return () => {
      controller.abort();
      clearInterval(refresh);
    };
  }, [active, selected]);

  const samples = selected ? history : session.data?.samples ?? [];
  const m = selected ? history[history.length - 1] : session.data?.metrics;
  const stats: [string, number | null | undefined][] = [
    ["Active vehicles", m?.active_vehicles],
    ["Mean speed · m/s", m?.avg_speed_mps],
    ["Observed wait · s", m?.avg_waiting_time_s],
    ["Throughput · veh/h", m?.throughput_veh_per_h],
    ["Trips completed", m?.completed_trips],
    ["Unfinished", m?.unfinished_or_unconfirmed],
    ["Observed trip · s", m?.avg_observed_trip_time_s],
    ["Emergency trip · s", m?.avg_observed_emergency_trip_s],
    ["Max queue · veh", m?.max_queue_length_vehicles],
    ["Speed deficit ratio", m?.congestion_score],
    ["Applied / Rejected", m?.applied_interventions],
    ["Safety violations", m?.safety_violations],
  ];

  return (
    <section className="brain-console">
      <RunHeader title="Performance Analytics Centre" session={session} />
      <p>
        <label>
          Measurement window{" "}
          <select
            value={selected}
            onChange={(e) => {
              select(e.target.value);
              setHistory([]);
            }}
          >
            <option value="">Current run</option>
            {runs
              .filter((r) => r.run_id !== active)
              .map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.run_id} ({r.engine.is_mock ? "mock" : "simulator"} · {r.status})
                </option>
              ))}
          </select>
        </label>
        {m && (
          <>
            {" "}
            ·{" "}
            <span className={`brain-badge ${m.is_mock ? "mock" : "live"}`}>
              {m.is_mock ? "Synthetic observations (non-causal)" : "Simulator observations"}
            </span>{" "}
            · {format(m.simulation_time_s)} s
          </>
        )}
      </p>
      {historyError && <p role="alert">{historyError}</p>}

      <div className="brain-stats">
        {stats.map(([name, value]) => (
          <div className="brain-stat" key={name}>
            {name}
            <strong>{format(value)}</strong>
          </div>
        ))}
      </div>

      <div className="brain-grid">
        <article className="brain-panel">
          <h2>Queue-Length Trend</h2>
          <TrendChart samples={samples} pick={(s) => s.max_queue_length_vehicles} label="Max queue (vehicles)" stroke="#2dd4bf" />
        </article>
        <article className="brain-panel">
          <h2>Network Speed Trend</h2>
          <TrendChart samples={samples} pick={(s) => s.avg_speed_mps} label="Mean speed (m/s)" stroke="#38bdf8" />
        </article>
      </div>

      <article className="brain-panel">
        <h2>Telemetry Samples ({samples.length})</h2>
        <div className="brain-scroll">
          <table>
            <thead>
              <tr>
                <th>Sim time</th>
                <th>Max queue</th>
                <th>Mean speed</th>
                <th>Completed trips</th>
                <th>Throughput</th>
              </tr>
            </thead>
            <tbody>
              {samples
                .slice()
                .reverse()
                .map((s) => (
                  <tr key={s.simulation_time_s}>
                    <td>{format(s.simulation_time_s)} s</td>
                    <td>{format(s.max_queue_length_vehicles, 0)} veh</td>
                    <td>{format(s.avg_speed_mps)} m/s</td>
                    <td>{s.completed_trips}</td>
                    <td>{format(s.throughput_veh_per_h)} veh/h</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </article>

      {!selected && (
        <article className="brain-panel">
          <h2>Applied Changes</h2>
          {session.data?.decisions
            .filter((d) => d.acknowledgement?.status === "applied")
            .map((d) => <Trace key={d.record.decision_id} decision={d} busy={session.busy} act={session.act} />) ?? (
            <p>No applied interventions yet.</p>
          )}
        </article>
      )}

      {!selected && (
        <article className="brain-panel">
          <h2>Incident Detection &amp; Recovery</h2>
          <table>
            <thead>
              <tr>
                <th>Road</th>
                <th>Stage</th>
                <th>First detected</th>
                <th>Recovery observed</th>
              </tr>
            </thead>
            <tbody>
              {session.data?.agents.flatMap((a) =>
                Object.entries(a.approaches).flatMap(([road, ap]) => [
                  ...ap.recoveries.map((r) => (
                    <tr key={road + r.detected_at_s}>
                      <td>{road}</td>
                      <td>resolved</td>
                      <td>{format(r.detected_at_s)} s</td>
                      <td>{format(r.recovered_at_s)} s</td>
                    </tr>
                  )),
                  ...(ap.hypothesis
                    ? [
                        <tr key={road}>
                          <td>{road}</td>
                          <td>{(ap.lifecycle_stage ?? "persistent_disruption").replace(/_/g, " ")}</td>
                          <td>{format(ap.hypothesis.detected_at_s)} s</td>
                          <td>Active</td>
                        </tr>,
                      ]
                    : []),
                ])
              )}
            </tbody>
          </table>
        </article>
      )}

      <article className="brain-panel">
        <h2>Matched Baseline Comparisons ({comparisons.length})</h2>
        {!comparisons.length && <p>No matched experiments have been recorded.</p>}
        {comparisons.map((c, i) => (
          <details key={i}>
            <summary>
              {c.network_id} · {c.pairs.length} seeds ·{" "}
              <span className={`brain-badge ${c.is_mock ? "mock" : "live"}`}>
                {c.is_mock ? "synthetic replay (non-causal)" : "matched simulator comparison"}
              </span>
            </summary>
            <table>
              <thead>
                <tr>
                  <th>Seed / policy</th>
                  <th>Throughput · veh/h</th>
                  <th>Mean peak queue</th>
                  <th>Unfinished</th>
                  <th>Applied</th>
                </tr>
              </thead>
              <tbody>
                {c.pairs.flatMap((p) =>
                  (["MANUAL", "AI_INJECTOR"] as const).map((mode) => (
                    <tr key={p.seed + mode}>
                      <td>
                        {p.seed} / {mode}
                        <br />
                        {p.comparison_status}
                      </td>
                      <td>{format(p[mode].throughput_veh_h)}</td>
                      <td>{format(p[mode].mean_max_queue)}</td>
                      <td>{p[mode].unfinished}</td>
                      <td>{p[mode].applied}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
            <details>
              <summary>Trip distributions and incident measurements</summary>
              <pre>{JSON.stringify(c.pairs, null, 2)}</pre>
            </details>
          </details>
        ))}
      </article>
    </section>
  );
}
