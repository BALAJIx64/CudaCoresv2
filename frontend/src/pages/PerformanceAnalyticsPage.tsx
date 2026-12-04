import { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertCircle, BarChart3, GitCompareArrows, TrendingUp } from 'lucide-react';
import { useTrafficGrid } from '../context/TrafficGridContext';
import type { Metrics } from '../types/contract';
import { formatNullableNumber } from '../utils/formatters';

const METRIC_ROWS: Array<{
  key: keyof Metrics;
  label: string;
  unit?: string;
  lowerIsBetter?: boolean;
}> = [
  { key: 'completed_trips', label: 'Completed Trips', lowerIsBetter: false },
  { key: 'total_waiting_vehicle_s', label: 'Total Waiting Time', unit: 'veh·s', lowerIsBetter: true },
  { key: 'max_queue_vehicles', label: 'Max Edge Queue', unit: 'veh', lowerIsBetter: true },
  { key: 'active_vehicles', label: 'Active Vehicles', lowerIsBetter: true },
  { key: 'departed_vehicles', label: 'Departed Vehicles', lowerIsBetter: false },
  { key: 'pending_departures', label: 'Pending Departures', lowerIsBetter: true },
];

export function PerformanceAnalyticsPage() {
  const {
    isMock,
    trackedRuns,
    metricsHistory,
    comparison,
    comparisonLoading,
    comparisonError,
    fetchComparison,
  } = useTrafficGrid();

  const baselineCandidates = useMemo(
    () => trackedRuns.filter((r) => r.mode === 'baseline'),
    [trackedRuns]
  );
  const aiCandidates = useMemo(
    () => trackedRuns.filter((r) => r.mode === 'ai'),
    [trackedRuns]
  );

  const [baselineId, setBaselineId] = useState<string>(baselineCandidates[0]?.run_id ?? 'run_baseline');
  const [aiId, setAiId] = useState<string>(aiCandidates[0]?.run_id ?? 'run_ai');

  const hasMeasuredComparison = useMemo(() => {
    if (!comparison || isMock) return false;
    return METRIC_ROWS.some(
      (row) => comparison.baseline[row.key] !== null || comparison.ai[row.key] !== null
    );
  }, [comparison, isMock]);

  const countChartData = useMemo(() => {
    if (!comparison || !hasMeasuredComparison) return [];
    return [
      {
        name: 'Completed',
        Baseline: comparison.baseline.completed_trips,
        AI: comparison.ai.completed_trips,
      },
      {
        name: 'Max Queue',
        Baseline: comparison.baseline.max_queue_vehicles,
        AI: comparison.ai.max_queue_vehicles,
      },
      {
        name: 'Active Veh',
        Baseline: comparison.baseline.active_vehicles,
        AI: comparison.ai.active_vehicles,
      },
      {
        name: 'Departed',
        Baseline: comparison.baseline.departed_vehicles,
        AI: comparison.ai.departed_vehicles,
      },
      {
        name: 'Pending',
        Baseline: comparison.baseline.pending_departures,
        AI: comparison.ai.pending_departures,
      },
    ];
  }, [comparison, hasMeasuredComparison]);

  const handleCompare = () => {
    if (!baselineId.trim() || !aiId.trim()) return;
    void fetchComparison(baselineId.trim(), aiId.trim());
  };

  return (
    <div className="space-y-5">
      {/* Run Pair Selector */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label
                htmlFor="cmp-baseline"
                className="mb-1 block text-xs font-medium text-slate-400"
              >
                Baseline Run ID
              </label>
              <input
                id="cmp-baseline"
                type="text"
                list="baseline-run-options"
                value={baselineId}
                onChange={(e) => setBaselineId(e.target.value)}
                className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
              />
              <datalist id="baseline-run-options">
                {baselineCandidates.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.scenario_id} (seed={r.seed})
                  </option>
                ))}
              </datalist>
            </div>

            <div>
              <label htmlFor="cmp-ai" className="mb-1 block text-xs font-medium text-slate-400">
                AI Run ID
              </label>
              <input
                id="cmp-ai"
                type="text"
                list="ai-run-options"
                value={aiId}
                onChange={(e) => setAiId(e.target.value)}
                className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
              />
              <datalist id="ai-run-options">
                {aiCandidates.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.scenario_id} (seed={r.seed})
                  </option>
                ))}
              </datalist>
            </div>

            <button
              type="button"
              disabled={comparisonLoading || !baselineId.trim() || !aiId.trim()}
              onClick={handleCompare}
              className="inline-flex items-center gap-1.5 rounded-md bg-sky-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
            >
              <GitCompareArrows className="h-4 w-4" />
              {comparisonLoading ? 'Comparing…' : 'Compare Runs'}
            </button>
          </div>

          <div className="flex items-center gap-2 text-xs">
            {isMock ? (
              <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 font-medium text-amber-300">
                MOCK MODE — MEASURED METRICS DISABLED
              </span>
            ) : (
              <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-medium text-emerald-300">
                REAL MODE — MEASURED METRICS ONLY
              </span>
            )}
          </div>
        </div>

        {comparisonError ? (
          <p className="mt-3 text-xs text-rose-300">Comparison failed: {comparisonError}</p>
        ) : null}
      </section>

      {/* Comparison Status & Warnings */}
      {comparison ? (
        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <BarChart3 className="h-4 w-4 text-sky-400" />
              Baseline vs AI Network Comparison
            </h2>
            <span
              className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                comparison.comparable
                  ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                  : 'border-amber-500/40 bg-amber-500/15 text-amber-300'
              }`}
            >
              {comparison.comparable ? 'Comparable (Same Scenario/Seed)' : 'Not Comparable'}
            </span>
          </div>

          {comparison.warnings.length > 0 ? (
            <div className="mb-4 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
              <div className="mb-1 flex items-center gap-1.5 font-semibold">
                <AlertCircle className="h-4 w-4" />
                Comparison Warnings
              </div>
              <ul className="list-inside list-disc space-y-0.5">
                {comparison.warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          ) : null}

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Metric</th>
                  <th className="py-2 pr-3 text-right">Baseline</th>
                  <th className="py-2 pr-3 text-right">AI Agents</th>
                  <th className="py-2 text-right">Delta (AI − Baseline)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono text-slate-200">
                {METRIC_ROWS.map((row) => {
                  const baseVal = comparison.baseline[row.key];
                  const aiVal = comparison.ai[row.key];
                  const hasDelta = baseVal !== null && aiVal !== null;
                  const delta = hasDelta ? aiVal - baseVal : null;
                  const improved =
                    delta === null
                      ? null
                      : row.lowerIsBetter
                        ? delta < 0
                        : delta > 0;

                  return (
                    <tr key={row.key}>
                      <td className="py-2 pr-3 font-sans text-slate-300">{row.label}</td>
                      <td className="py-2 pr-3 text-right">
                        {formatNullableNumber(baseVal, row.unit)}
                      </td>
                      <td className="py-2 pr-3 text-right">
                        {formatNullableNumber(aiVal, row.unit)}
                      </td>
                      <td
                        className={`py-2 text-right ${
                          delta === null || delta === 0
                            ? 'text-slate-400'
                            : improved
                              ? 'text-emerald-300'
                              : 'text-rose-300'
                        }`}
                      >
                        {delta === null
                          ? '—'
                          : `${delta > 0 ? '+' : ''}${Math.round(delta)}${
                              row.unit ? ` ${row.unit}` : ''
                            }`}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Recharts BarChart only in Real Mode with non-null measured data */}
          {hasMeasuredComparison ? (
            <div className="mt-5 h-72 w-full rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <ResponsiveContainer width="100%" height="100%" minWidth={200} minHeight={220}>
                <BarChart data={countChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      fontSize: '12px',
                    }}
                  />
                  <Legend />
                  <Bar dataKey="Baseline" fill="#64748b" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="AI" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="mt-4 rounded-lg border border-dashed border-slate-800 bg-slate-950/40 p-5 text-center text-xs text-slate-400">
              {isMock
                ? 'Comparison chart is hidden in Mock Fixture mode (`comparison.json` contains null unmeasured values).'
                : 'No measured numeric values available yet to plot comparison chart.'}
            </div>
          )}
        </section>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-400">
          Enter a Baseline Run ID and AI Run ID above and click Compare Runs to inspect measured
          network performance.
        </div>
      )}

      {/* Session Measured Time-Series (Real Mode Only) */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <TrendingUp className="h-4 w-4 text-emerald-400" />
            Active Run Measured Time Series
          </h2>
          <span className="font-mono text-xs text-slate-400">
            {metricsHistory.length} sample(s)
          </span>
        </div>

        {isMock ? (
          <div className="rounded-lg border border-dashed border-amber-500/30 bg-amber-500/5 p-6 text-center text-xs text-amber-200">
            Measured time-series telemetry is disabled in Mock Fixture mode so fixture values are
            never mistaken for real simulation metrics.
          </div>
        ) : metricsHistory.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
            Start a live simulation run to record real-time metrics snapshots over simulation time.
          </div>
        ) : (
          <div className="h-72 w-full rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={metricsHistory}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis
                  dataKey="simulation_time_s"
                  stroke="#94a3b8"
                  fontSize={12}
                  tickFormatter={(v) => `${v}s`}
                />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    borderColor: '#334155',
                    fontSize: '12px',
                  }}
                />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="active_vehicles"
                  name="Active Vehicles"
                  stroke="#38bdf8"
                  dot={false}
                  strokeWidth={2}
                />
                <Line
                  type="monotone"
                  dataKey="completed_trips"
                  name="Completed Trips"
                  stroke="#10b981"
                  dot={false}
                  strokeWidth={2}
                />
                <Line
                  type="monotone"
                  dataKey="max_queue_vehicles"
                  name="Max Queue"
                  stroke="#f59e0b"
                  dot={false}
                  strokeWidth={2}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
    </div>
  );
}
