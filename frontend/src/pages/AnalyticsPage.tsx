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
  const [scientific, setScientific] = useState<{
    seeds: number[];
    summary: Record<
      string,
      {
        arms: Record<
          string,
          {
            avg_speed_mps: { mean: number | null; std: number | null };
            avg_waiting_time_s: { mean: number | null };
            max_queue: { mean: number | null };
            applied: { mean: number | null };
            safety_violations_total: number;
          }
        >;
      }
    >;
  } | null>(null);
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
              {(session.data?.incidents_observed ?? []).flatMap((inc) => [
                ...inc.recoveries.map((r) => (
                  <tr key={inc.road_id + r.detected_at_s}>
                    <td>{inc.road_id}</td>
                    <td>resolved</td>
                    <td>{format(r.detected_at_s)} s</td>
                    <td>{format(r.recovered_at_s)} s</td>
                  </tr>
                )),
                ...(inc.hypothesis
                  ? [
                      <tr key={inc.road_id}>
                        <td>{inc.road_id}</td>
                        <td>{inc.lifecycle_stage.replace(/_/g, " ")}</td>
                        <td>{format(inc.hypothesis.detected_at_s)} s</td>
                        <td>Active</td>
                      </tr>,
                    ]
                  : []),
              ])}
            </tbody>
          </table>
        </article>
      )}

      <article className="brain-panel">
        <h2>Offline ML Model Evaluation &amp; Dataset Provenance</h2>
        {session.data?.ml_status?.dataset_manifest ? (
          <>
            <p>
              Dataset: <strong>{session.data.ml_status.dataset_manifest.dataset_id}</strong> (synthetic SUMO simulation ·{" "}
              {session.data.ml_status.dataset_manifest.num_runs_completed} independent runs ·{" "}
              {session.data.ml_status.dataset_manifest.total_rows.toLocaleString()} aligned rows · schema v
              {session.data.ml_status.dataset_manifest.feature_schema_version}). Held-out offline metrics are distinct from live traffic outcomes.
            </p>
            {session.data.ml_status.forecast_evaluation && (
              <table>
                <thead>
                  <tr>
                    <th>Horizon</th>
                    <th>Selected</th>
                    <th>Persistence MAE</th>
                    <th>Linear MAE</th>
                    <th>HGBR MAE / RMSE</th>
                    <th>RF MAE</th>
                    <th>PyTorch MLP MAE</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(session.data.ml_status.forecast_evaluation.horizons).map(([h, info]) => (
                    <tr key={h}>
                      <td>{h}</td>
                      <td>{info.selected}</td>
                      <td>{format(info.candidates.persistence?.overall?.mae, 3)}</td>
                      <td>{format(info.candidates.linear_conservation?.overall?.mae, 3)}</td>
                      <td>
                        {format(info.candidates.hist_gradient_boosting?.overall?.mae, 3)} /{" "}
                        {format(info.candidates.hist_gradient_boosting?.overall?.rmse, 3)}
                      </td>
                      <td>{format(info.candidates.random_forest?.overall?.mae, 3)}</td>
                      <td>{format(info.candidates.pytorch_mlp?.overall?.mae, 3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {session.data.ml_status.incident_evaluation && (
              <table style={{ marginTop: 10 }}>
                <thead>
                  <tr>
                    <th>Incident Detector ({session.data.ml_status.incident_evaluation.test_sim_hours} sim-hr test)</th>
                    <th>Precision</th>
                    <th>Recall</th>
                    <th>F1</th>
                    <th>False Alarms / sim-hr</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(session.data.ml_status.incident_evaluation.candidates)
                    .filter(([, m]) => m.f1 != null)
                    .map(([name, m]) => (
                      <tr key={name}>
                        <td>{name}</td>
                        <td>{format(m.precision, 3)}</td>
                        <td>{format(m.recall, 3)}</td>
                        <td>{format(m.f1, 3)}</td>
                        <td>{format(m.false_alarms_per_sim_hour, 2)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            )}
          </>
        ) : (
          <p>No offline ML evaluation manifest found yet. Run the offline SUMO ML pipeline to populate held-out metrics.</p>
        )}
      </article>

      <article className="brain-panel">
        <h2>Phase 9 Scientific Benchmark (5-Seed Matched SUMO)</h2>
        {scientific ? (
          <>
            <p>
              Offline matched-seed SUMO evaluation across seeds {scientific.seeds.join(", ")} (distinct from live telemetry).
            </p>
            <table>
              <thead>
                <tr>
                  <th>Scenario</th>
                  <th>Arm</th>
                  <th>Mean Speed (m/s)</th>
                  <th>Mean Wait (s)</th>
                  <th>Mean Max Queue</th>
                  <th>Applied</th>
                  <th>Safety Violations</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(scientific.summary).flatMap(([sc, data]) =>
                  Object.entries(data.arms).map(([arm, st]) => (
                    <tr key={`${sc}-${arm}`}>
                      <td>{sc}</td>
                      <td>{arm}</td>
                      <td>{format(st.avg_speed_mps.mean, 3)} ± {format(st.avg_speed_mps.std, 3)}</td>
                      <td>{format(st.avg_waiting_time_s.mean, 3)}</td>
                      <td>{format(st.max_queue.mean, 1)}</td>
                      <td>{format(st.applied.mean, 1)}</td>
                      <td>{st.safety_violations_total}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </>
        ) : (
          <p>No Phase 9 scientific benchmark results generated yet.</p>
        )}
      </article>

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
