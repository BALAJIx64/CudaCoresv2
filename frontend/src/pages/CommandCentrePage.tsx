import { useEffect, useState } from 'react';
import { Pause, Play, RefreshCw, RotateCcw, Square } from 'lucide-react';
import { DecisionCard } from '../components/DecisionCard';
import { KpiGrid } from '../components/KpiGrid';
import { NetworkSvgMap } from '../components/NetworkSvgMap';
import { RunStatusBadge } from '../components/StatusBadge';
import { useTrafficGrid } from '../context/TrafficGridContext';
import type { Mode } from '../types/contract';
import { formatSeconds } from '../utils/formatters';

interface CommandCentrePageProps {
  onNavigate?: (page: 'agents') => void;
}

export function CommandCentrePage({ onNavigate }: CommandCentrePageProps) {
  const {
    isMock,
    scenarios,
    scenariosLoading,
    scenariosError,
    activeRunId,
    runState,
    events,
    decisions,
    metrics,
    actionLoading,
    startRun,
    pauseRun,
    resumeRun,
    stopRun,
    resyncActiveRun,
    approveOrRejectDecision,
  } = useTrafficGrid();

  const [selectedScenarioId, setSelectedScenarioId] = useState<string>('');
  const [selectedMode, setSelectedMode] = useState<Mode>('ai');
  const [seed, setSeed] = useState<number>(42);

  useEffect(() => {
    if (scenarios.length > 0 && !scenarios.some((s) => s.scenario_id === selectedScenarioId)) {
      const first = scenarios[0];
      setSelectedScenarioId(first.scenario_id);
      setSelectedMode(first.mode);
      setSeed(first.seed);
    }
  }, [scenarios, selectedScenarioId]);

  const status = runState?.status ?? 'idle';
  const isRunning = status === 'running';
  const isPaused = status === 'paused';
  const hasActiveRun = Boolean(activeRunId) && (isRunning || isPaused);

  const pendingDecisions = decisions.filter(
    (d) => d.status === 'pending' || d.status === 'proposed'
  );

  const handleStart = () => {
    if (!selectedScenarioId) return;
    void startRun({
      scenario_id: selectedScenarioId,
      mode: selectedMode,
      seed: Number.isFinite(seed) && seed >= 0 ? Math.floor(seed) : 42,
    });
  };

  return (
    <div className="space-y-5">
      {/* Run Control Strip */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label
                htmlFor="cc-scenario"
                className="mb-1 block text-xs font-medium text-slate-400"
              >
                Scenario
              </label>
              <select
                id="cc-scenario"
                value={selectedScenarioId}
                onChange={(e) => {
                  const nextId = e.target.value;
                  setSelectedScenarioId(nextId);
                  const found = scenarios.find((s) => s.scenario_id === nextId);
                  if (found) {
                    setSelectedMode(found.mode);
                    setSeed(found.seed);
                  }
                }}
                disabled={scenariosLoading || scenarios.length === 0}
                className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100 focus:border-sky-500 focus:outline-none disabled:opacity-50"
              >
                {scenarios.length === 0 ? (
                  <option value="">No scenarios available</option>
                ) : (
                  scenarios.map((sc) => (
                    <option key={sc.scenario_id} value={sc.scenario_id}>
                      {sc.scenario_id} ({sc.duration_s}s)
                    </option>
                  ))
                )}
              </select>
            </div>

            <div>
              <label htmlFor="cc-mode" className="mb-1 block text-xs font-medium text-slate-400">
                Control Mode
              </label>
              <select
                id="cc-mode"
                value={selectedMode}
                onChange={(e) => setSelectedMode(e.target.value as Mode)}
                className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
              >
                <option value="ai">ai (Multi-Agent)</option>
                <option value="baseline">baseline (Fixed-Time)</option>
              </select>
            </div>

            <div>
              <label htmlFor="cc-seed" className="mb-1 block text-xs font-medium text-slate-400">
                Seed
              </label>
              <input
                id="cc-seed"
                type="number"
                min={0}
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="w-24 rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={actionLoading || !selectedScenarioId}
                onClick={handleStart}
                className="inline-flex items-center gap-1.5 rounded-md bg-sky-600 px-3.5 py-1.5 text-sm font-medium text-white transition hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Play className="h-4 w-4" />
                Start Run
              </button>

              <button
                type="button"
                disabled={actionLoading || !isRunning}
                onClick={() => void pauseRun()}
                className="inline-flex items-center gap-1.5 rounded-md border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-sm font-medium text-amber-200 transition hover:bg-amber-500/25 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Pause className="h-4 w-4" />
                Pause
              </button>

              <button
                type="button"
                disabled={actionLoading || !isPaused}
                onClick={() => void resumeRun()}
                className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-sm font-medium text-emerald-200 transition hover:bg-emerald-500/25 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <RotateCcw className="h-4 w-4" />
                Resume
              </button>

              <button
                type="button"
                disabled={actionLoading || !hasActiveRun}
                onClick={() => void stopRun()}
                className="inline-flex items-center gap-1.5 rounded-md border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-sm font-medium text-rose-200 transition hover:bg-rose-500/25 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Square className="h-4 w-4" />
                Stop
              </button>

              {activeRunId ? (
                <button
                  type="button"
                  disabled={actionLoading}
                  onClick={() => void resyncActiveRun()}
                  title="Fetch REST snapshot"
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-3 py-1.5 text-sm font-medium text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Sync
                </button>
              ) : null}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <div className="rounded-md border border-slate-800 bg-slate-950 px-3 py-1.5">
              <span className="text-slate-400">Run ID: </span>
              <span className="font-mono text-slate-200">{activeRunId ?? '—'}</span>
            </div>
            <div className="rounded-md border border-slate-800 bg-slate-950 px-3 py-1.5">
              <span className="text-slate-400">Sim Time: </span>
              <span className="font-mono text-slate-200">
                {formatSeconds(runState?.simulation_time_s)}
              </span>
            </div>
            <RunStatusBadge status={runState?.status} />
          </div>
        </div>

        {scenariosError ? (
          <p className="mt-3 text-xs text-rose-300">Failed to load scenarios: {scenariosError}</p>
        ) : null}
      </section>

      {/* Network Topology Visualization */}
      <NetworkSvgMap state={runState} isMock={isMock} />

      {/* Network KPIs */}
      <KpiGrid metrics={metrics} isMock={isMock} />

      {/* Agent Events & Operator Approvals */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-100">
              Decision & Approval Queue ({pendingDecisions.length} actionable)
            </h3>
            {onNavigate ? (
              <button
                type="button"
                onClick={() => onNavigate('agents')}
                className="text-xs font-medium text-sky-400 hover:text-sky-300"
              >
                Open Agent Centre →
              </button>
            ) : null}
          </div>

          {decisions.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-800 p-4 text-center text-xs text-slate-500">
              No proposals received for the current run yet.
            </p>
          ) : (
            <div className="space-y-2.5">
              {decisions.slice(0, 4).map((decision) => (
                <DecisionCard
                  key={decision.decision_id}
                  decision={decision}
                  disabled={actionLoading}
                  onDecide={(id, approve) => void approveOrRejectDecision(id, approve)}
                />
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-100">
              Live Agent Messages ({events.length})
            </h3>
            <span className="text-xs text-slate-400">Junctions A–D & Coordinator</span>
          </div>

          {events.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-800 p-4 text-center text-xs text-slate-500">
              No agent events recorded yet. Start a run to observe agent collaboration.
            </p>
          ) : (
            <ul className="max-h-80 space-y-2 overflow-y-auto pr-1">
              {events.slice(0, 10).map((evt) => (
                <li
                  key={evt.event_id}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs"
                >
                  <div className="flex items-center justify-between text-slate-400">
                    <span className="font-mono font-semibold text-sky-300">
                      Agent {evt.agent_id}
                    </span>
                    <span className="font-mono">t = {evt.simulation_time_s}s</span>
                  </div>
                  <p className="mt-1 text-slate-200">{evt.message}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
