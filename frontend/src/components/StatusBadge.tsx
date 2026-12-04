import type { DecisionStatus, IncidentState, RunStatusValue } from '../types/contract';
import type { WsConnectionState } from '../services/wsClient';

export function RunStatusBadge({ status }: { status: RunStatusValue | null | undefined }) {
  const s = status ?? 'idle';
  const styles: Record<RunStatusValue, string> = {
    idle: 'bg-slate-800 text-slate-300 border-slate-700',
    running: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
    paused: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    completed: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
    stopped: 'bg-slate-700/60 text-slate-300 border-slate-600',
    error: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium uppercase tracking-wide ${styles[s]}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          s === 'running'
            ? 'animate-pulse bg-emerald-400'
            : s === 'error'
              ? 'bg-rose-400'
              : s === 'paused'
                ? 'bg-amber-400'
                : 'bg-slate-400'
        }`}
      />
      {s}
    </span>
  );
}

export function DecisionStatusBadge({ status }: { status: DecisionStatus }) {
  const styles: Record<DecisionStatus, string> = {
    proposed: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
    pending: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    approved: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
    rejected: 'bg-rose-500/15 text-rose-300 border-rose-500/40',
    applied: 'bg-teal-500/15 text-teal-300 border-teal-500/40',
    failed: 'bg-red-500/15 text-red-300 border-red-500/40',
  };

  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium uppercase tracking-wide ${styles[status]}`}
    >
      {status}
    </span>
  );
}

export function IncidentStatusBadge({ status }: { status: IncidentState['status'] }) {
  const styles: Record<IncidentState['status'], string> = {
    scheduled: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
    active: 'bg-rose-500/20 text-rose-300 border-rose-500/50',
    cleared: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium uppercase tracking-wide ${styles[status]}`}
    >
      {status}
    </span>
  );
}

export function WsStatusBadge({
  status,
  isMock,
}: {
  status: WsConnectionState;
  isMock: boolean;
}) {
  if (isMock) {
    return (
      <span className="inline-flex items-center rounded-md border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-300">
        WS Disabled (Mock Fixtures)
      </span>
    );
  }
  const styles: Record<WsConnectionState, string> = {
    disconnected: 'bg-slate-800 text-slate-300 border-slate-700',
    connecting: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
    connected: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
    reconnecting: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize ${styles[status]}`}
    >
      WS: {status}
    </span>
  );
}
