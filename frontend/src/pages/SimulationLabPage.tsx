import { useEffect, useMemo, useState } from 'react';
import { Activity, Play, Radio, RefreshCw, Waypoints } from 'lucide-react';
import { TOPOLOGY_EDGES } from '../constants/topology';
import { RunStatusBadge, WsStatusBadge } from '../components/StatusBadge';
import { useTrafficGrid } from '../context/TrafficGridContext';
import type { Mode } from '../types/contract';
import { formatNullableNumber } from '../utils/formatters';

export function SimulationLabPage() {
  const {
    isMock,
    scenarios,
    activeRunId,
    runState,
    trackedRuns,
    wsStatus,
    wsLastSequence,
    wsStaleCount,
    wsError,
    actionLoading,
    startRun,
    pauseRun,
    resumeRun,
    stopRun,
    resyncActiveRun,
    replaySampleWebSocket,
  } = useTrafficGrid();

  const [selectedId, setSelectedId] = useState('');
  const [mode, setMode] = useState<Mode>('ai');
  const [seed, setSeed] = useState(42);

  useEffect(() => {
    if (scenarios.length > 0 && !scenarios.some((s) => s.scenario_id === selectedId)) {
      const first = scenarios[0];
      setSelectedId(first.scenario_id);
      setMode(first.mode);
      setSeed(first.seed);
    }
  }, [scenarios, selectedId]);

  const activeScenario = useMemo(
    () => scenarios.find((s) => s.scenario_id === selectedId) ?? null,
    [scenarios, selectedId]
  );

  const edgeStateMap = useMemo(() => {
    const map = new Map<string, NonNullable<typeof runState>['edges'][number]>();
    for (const edge of runState?.edges ?? []) {
      map.set(edge.edge_id, edge);
    }
    return map;
  }, [runState]);

  const status = runState?.status ?? 'idle';

  return (
    <div className="space-y-5">
      {/* Scenario Catalog & Launcher */}
      <section className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <h2 className="text-sm font-semibold text-slate-100">Scenario Configuration</h2>
          <div className="mt-3 flex flex-wrap items-end gap-3">
            <div>
              <label
                htmlFor="sim-scenario"
                className="mb-1 block text-xs font-medium text-slate-400"
              >
                Scenario
              </label>
              <select
                id="sim-scenario"
                value={selectedId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedId(id);
                  const found = scenarios.find((s) => s.scenario_id === id);
                  if (found) {
                    setMode(found.mode);
                    setSeed(found.seed);
                  }
                }}
                className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
              >
                {scenarios.map((sc) => (
                  <option key={sc.scenario_id} value={sc.scenario_id}>
                    {sc.scenario_id}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="sim-mode" className="mb-1 block text-xs font-medium text-slate-400">
                Mode
              </label>
              <select
                id="sim-mode"
                value={mode}
                onChange={(e) => setMode(e.target.value as Mode)}
                className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100"
              >
                <option value="ai">ai</option>
                <option value="baseline">baseline</option>
              </select>
            </div>

            <div>
              <label htmlFor="sim-seed" className="mb-1 block text-xs font-medium text-slate-400">
                Seed
              </label>
              <input
                id="sim-seed"
                type="number"
                min={0}
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="w-24 rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-sm text-slate-100"
              />
            </div>

            <button
              type="button"
              disabled={actionLoading || !selectedId}
              onClick={() =>
                void startRun({
                  scenario_id: selectedId,
                  mode,
                  seed: Number.isFinite(seed) && seed >= 0 ? Math.floor(seed) : 42,
                })
              }
              className="inline-flex items-center gap-1.5 rounded-md bg-sky-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              Launch Simulation
            </button>
          </div>

          {activeScenario ? (
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Demand Flows ({activeScenario.demand.length})
                </div>
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="pb-1">Origin</th>
                      <th className="pb-1">Destination</th>
                      <th className="pb-1 text-right">veh/min</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70 font-mono text-slate-200">
                    {activeScenario.demand.map((d, idx) => (
                      <tr key={idx}>
                        <td className="py-1">{d.origin_edge}</td>
                        <td className="py-1">{d.destination_edge}</td>
                        <td className="py-1 text-right">{d.vehicles_per_min}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Scheduled Incidents ({activeScenario.incidents.length})
                </div>
                {activeScenario.incidents.length === 0 ? (
                  <p className="text-xs text-slate-500">No scripted incidents.</p>
                ) : (
                  <table className="w-full text-left text-xs">
                    <thead className="text-slate-500">
                      <tr>
                        <th className="pb-1">ID</th>
                        <th className="pb-1">Edge</th>
                        <th className="pb-1">Window</th>
                        <th className="pb-1 text-right">Cap</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70 font-mono text-slate-200">
                      {activeScenario.incidents.map((inc) => (
                        <tr key={inc.incident_id}>
                          <td className="py-1">{inc.incident_id}</td>
                          <td className="py-1">{inc.edge_id}</td>
                          <td className="py-1">
                            {inc.start_s}s–{inc.end_s}s
                          </td>
                          <td className="py-1 text-right">{inc.capacity_factor}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">No scenario selected.</p>
          )}
        </div>

        {/* Stream & Lifecycle Diagnostics */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
              <Activity className="h-4 w-4 text-sky-400" />
              Run & Stream Diagnostics
            </h2>
            <RunStatusBadge status={status} />
          </div>

          <dl className="grid grid-cols-2 gap-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs">
            <div>
              <dt className="text-slate-500">Active Run ID</dt>
              <dd className="font-mono text-slate-200">{activeRunId ?? '—'}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Sim Time</dt>
              <dd className="font-mono text-slate-200">
                {runState ? `${runState.simulation_time_s}s` : '—'}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Last WS Sequence</dt>
              <dd className="font-mono text-slate-200">
                {wsLastSequence !== null ? `#${wsLastSequence}` : '—'}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Stale Dropped</dt>
              <dd className="font-mono text-slate-200">{wsStaleCount}</dd>
            </div>
          </dl>

          <div className="flex flex-wrap items-center gap-2">
            <WsStatusBadge status={wsStatus} isMock={isMock} />
            {wsError ? <span className="text-xs text-rose-300">{wsError}</span> : null}
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            <button
              type="button"
              disabled={actionLoading || status !== 'running'}
              onClick={() => void pauseRun()}
              className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 disabled:opacity-40"
            >
              Pause
            </button>
            <button
              type="button"
              disabled={actionLoading || status !== 'paused'}
              onClick={() => void resumeRun()}
              className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 disabled:opacity-40"
            >
              Resume
            </button>
            <button
              type="button"
              disabled={actionLoading || (status !== 'running' && status !== 'paused')}
              onClick={() => void stopRun()}
              className="rounded border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 disabled:opacity-40"
            >
              Stop
            </button>
            {activeRunId ? (
              <button
                type="button"
                disabled={actionLoading}
                onClick={() => void resyncActiveRun()}
                className="inline-flex items-center gap-1 rounded border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-xs text-sky-200"
              >
                <RefreshCw className="h-3 w-3" />
                Resync Snapshot
              </button>
            ) : null}
            {isMock ? (
              <button
                type="button"
                onClick={replaySampleWebSocket}
                className="rounded border border-amber-500/40 bg-amber-500/15 px-2.5 py-1 text-xs font-medium text-amber-200"
              >
                Replay WS Fixtures
              </button>
            ) : null}
          </div>

          {trackedRuns.length > 0 ? (
            <div className="border-t border-slate-800 pt-2">
              <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Session Runs
              </div>
              <ul className="max-h-28 space-y-1 overflow-y-auto font-mono text-[11px] text-slate-300">
                {trackedRuns.map((r) => (
                  <li key={r.run_id} className="flex justify-between">
                    <span>
                      {r.run_id} ({r.mode}, seed={r.seed})
                    </span>
                    <span className="text-slate-400">{r.status}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      </section>

      {/* Signal Options Table */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-3 flex items-center gap-2">
          <Radio className="h-4 w-4 text-emerald-400" />
          <h3 className="text-sm font-semibold text-slate-100">
            Exported Signal Options ({runState?.signal_options.length ?? 0})
          </h3>
        </div>
        {(runState?.signal_options ?? []).length === 0 ? (
          <p className="text-xs text-slate-500">
            No signal options available until a simulation run reports state.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Junction</th>
                  <th className="py-2 pr-3">Phase ID</th>
                  <th className="py-2 pr-3">Movements</th>
                  <th className="py-2 pr-3">Min Green</th>
                  <th className="py-2 pr-3">Current Green</th>
                  <th className="py-2">Max Green</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono text-slate-200">
                {runState?.signal_options.map((opt) => (
                  <tr key={`${opt.junction_id}-${opt.phase_id}`}>
                    <td className="py-2 pr-3">{opt.junction_id}</td>
                    <td className="py-2 pr-3">{opt.phase_id}</td>
                    <td className="py-2 pr-3">{opt.movement_ids.join(', ')}</td>
                    <td className="py-2 pr-3">{opt.min_green_s}s</td>
                    <td className="py-2 pr-3 text-emerald-300">{opt.current_green_s}s</td>
                    <td className="py-2">{opt.max_green_s}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* All 24 Logical Edges Telemetry */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-3 flex items-center gap-2">
          <Waypoints className="h-4 w-4 text-sky-400" />
          <h3 className="text-sm font-semibold text-slate-100">
            24-Edge Telemetry Matrix (topology + live state)
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Edge ID</th>
                <th className="py-2 pr-3">From → To</th>
                <th className="py-2 pr-3">Queue</th>
                <th className="py-2 pr-3">Vehicles / Cap</th>
                <th className="py-2 pr-3">Inflow</th>
                <th className="py-2 pr-3">Outflow</th>
                <th className="py-2">Incident</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 font-mono text-slate-200">
              {TOPOLOGY_EDGES.map((edge) => {
                const live = edgeStateMap.get(edge.edge_id);
                return (
                  <tr key={edge.edge_id} className={live ? '' : 'text-slate-500'}>
                    <td className="py-1.5 pr-3">{edge.edge_id}</td>
                    <td className="py-1.5 pr-3">
                      {edge.from_node} → {edge.to_node}
                    </td>
                    <td className="py-1.5 pr-3">{formatNullableNumber(live?.queue_length)}</td>
                    <td className="py-1.5 pr-3">
                      {formatNullableNumber(live?.vehicle_count)} /{' '}
                      {formatNullableNumber(live?.storage_capacity_vehicles)}
                    </td>
                    <td className="py-1.5 pr-3">
                      {formatNullableNumber(live?.incoming_flow_per_min, 'v/m', 1)}
                    </td>
                    <td className="py-1.5 pr-3">
                      {formatNullableNumber(live?.outgoing_flow_per_min, 'v/m', 1)}
                    </td>
                    <td className="py-1.5">
                      {live?.incident_active ? (
                        <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] text-rose-300">
                          ACTIVE
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
