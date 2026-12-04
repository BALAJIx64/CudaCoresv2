import { useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  Bot,
  Camera,
  Database,
  FlaskConical,
  LayoutDashboard,
  RefreshCw,
  ServerCrash,
  Wifi,
} from 'lucide-react';
import { WsStatusBadge } from './components/StatusBadge';
import {
  type PageId,
  TrafficGridProvider,
  useTrafficGrid,
} from './context/TrafficGridContext';
import { AgentDecisionCentrePage } from './pages/AgentDecisionCentrePage';
import { CctvMonitoringPage } from './pages/CctvMonitoringPage';
import { CommandCentrePage } from './pages/CommandCentrePage';
import { PerformanceAnalyticsPage } from './pages/PerformanceAnalyticsPage';
import { SimulationLabPage } from './pages/SimulationLabPage';
import { getApiBaseUrl } from './services/config';

const NAV_ITEMS: Array<{ id: PageId; label: string; icon: typeof LayoutDashboard }> = [
  { id: 'command', label: 'Command Centre', icon: LayoutDashboard },
  { id: 'cctv', label: 'CCTV Monitoring', icon: Camera },
  { id: 'simulation', label: 'Simulation Lab', icon: FlaskConical },
  { id: 'agents', label: 'Agent & Decision Centre', icon: Bot },
  { id: 'analytics', label: 'Performance Analytics', icon: BarChart3 },
];

export function DashboardShell() {
  const [activePage, setActivePage] = useState<PageId>('command');
  const {
    dataSourceMode,
    setDataSourceMode,
    isMock,
    backendHealth,
    backendError,
    checkBackendHealth,
    refreshScenarios,
    refreshPerception,
    decisions,
    wsStatus,
    wsLastSequence,
    wsStaleCount,
    actionError,
    clearActionError,
  } = useTrafficGrid();

  const actionableCount = decisions.filter(
    (d) => d.status === 'pending' || d.status === 'proposed'
  ).length;

  const handleRetryBackend = async () => {
    const ok = await checkBackendHealth();
    if (ok && dataSourceMode === 'live') {
      await Promise.all([refreshScenarios(), refreshPerception()]);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      {/* Top Bar */}
      <header className="sticky top-0 z-20 border-b border-slate-800 bg-slate-950/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <LayoutDashboard className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-slate-100">
                  TrafficGrid AI
                </h1>
                <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                  CudaCores
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Software-Only Four-Junction Control Centre
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Explicit Data Source Toggle */}
            <div
              className="inline-flex rounded-lg border border-slate-800 bg-slate-900 p-0.5 text-xs"
              role="group"
              aria-label="Data source mode"
            >
              <button
                type="button"
                onClick={() => setDataSourceMode('live')}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition ${
                  !isMock
                    ? 'bg-emerald-500/20 text-emerald-200'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Wifi className="h-3.5 w-3.5" />
                Live Backend
              </button>
              <button
                type="button"
                onClick={() => setDataSourceMode('mock')}
                className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-medium transition ${
                  isMock
                    ? 'bg-amber-500/20 text-amber-200'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Database className="h-3.5 w-3.5" />
                Mock Fixtures
              </button>
            </div>

            <WsStatusBadge status={wsStatus} isMock={isMock} />

            {!isMock && wsLastSequence !== null ? (
              <span className="rounded border border-slate-800 bg-slate-900 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                seq #{wsLastSequence}
                {wsStaleCount > 0 ? ` (${wsStaleCount} stale ignored)` : ''}
              </span>
            ) : null}
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav
          aria-label="Primary pages"
          className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 pb-2"
        >
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActivePage(item.id)}
                aria-current={active ? 'page' : undefined}
                className={`inline-flex shrink-0 items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? 'bg-sky-500/15 text-sky-200 ring-1 ring-sky-500/40'
                    : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{item.label}</span>
                {item.id === 'agents' && actionableCount > 0 ? (
                  <span className="rounded-full bg-amber-500/25 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-200">
                    {actionableCount}
                  </span>
                ) : null}
              </button>
            );
          })}
        </nav>
      </header>

      {/* Main Content */}
      <main className="mx-auto w-full max-w-7xl flex-1 space-y-4 px-4 py-5">
        {isMock ? (
          <div
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200"
            data-testid="mock-mode-banner"
          >
            <div className="flex items-center gap-2">
              <Database className="h-4 w-4 text-amber-300" />
              <span>
                <strong>MOCK DATA MODE:</strong> Displaying shared contract fixtures from{' '}
                <code className="font-mono">data/samples/</code>. Not connected to live SUMO or
                live cameras.
              </span>
            </div>
            <button
              type="button"
              onClick={() => setDataSourceMode('live')}
              className="rounded border border-amber-400/40 bg-amber-500/15 px-2.5 py-1 font-medium text-amber-100 hover:bg-amber-500/25"
            >
              Switch to Live Backend
            </button>
          </div>
        ) : backendHealth === 'offline' ? (
          <div
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200"
            data-testid="backend-offline-banner"
          >
            <div className="flex items-start gap-2.5">
              <ServerCrash className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
              <div>
                <div className="font-semibold">
                  Backend Unreachable ({getApiBaseUrl()})
                </div>
                <p className="mt-0.5 text-rose-200/80">
                  {backendError ?? 'Health check failed.'} Start the FastAPI server or inspect the
                  dashboard using explicit Mock Fixtures.
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleRetryBackend()}
                className="inline-flex items-center gap-1 rounded border border-rose-400/40 bg-rose-500/15 px-2.5 py-1 font-medium text-rose-100 hover:bg-rose-500/25"
              >
                <RefreshCw className="h-3 w-3" />
                Retry Live
              </button>
              <button
                type="button"
                onClick={() => setDataSourceMode('mock')}
                className="rounded border border-amber-400/40 bg-amber-500/15 px-2.5 py-1 font-medium text-amber-100 hover:bg-amber-500/25"
              >
                Use Mock Fixtures
              </button>
            </div>
          </div>
        ) : null}

        {actionError ? (
          <div className="flex items-center justify-between gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-rose-300" />
              <span>{actionError}</span>
            </div>
            <button
              type="button"
              onClick={clearActionError}
              className="rounded px-2 py-0.5 text-rose-300 hover:bg-rose-500/20"
            >
              Dismiss
            </button>
          </div>
        ) : null}

        {activePage === 'command' ? (
          <CommandCentrePage onNavigate={(p) => setActivePage(p)} />
        ) : null}
        {activePage === 'cctv' ? <CctvMonitoringPage /> : null}
        {activePage === 'simulation' ? <SimulationLabPage /> : null}
        {activePage === 'agents' ? <AgentDecisionCentrePage /> : null}
        {activePage === 'analytics' ? <PerformanceAnalyticsPage /> : null}
      </main>

      <footer className="border-t border-slate-900 bg-slate-950 px-4 py-3 text-center text-[11px] text-slate-500">
        TrafficGrid AI · Software-only simulation &amp; prerecorded dataset dashboard · API:{' '}
        <span className="font-mono">{getApiBaseUrl()}</span>
      </footer>
    </div>
  );
}

export default function App() {
  return (
    <TrafficGridProvider>
      <DashboardShell />
    </TrafficGridProvider>
  );
}
