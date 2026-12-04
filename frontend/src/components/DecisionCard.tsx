import { Check, X } from 'lucide-react';
import type { Decision } from '../types/contract';
import { formatCommandSummary } from '../utils/formatters';
import { DecisionStatusBadge } from './StatusBadge';

interface DecisionCardProps {
  decision: Decision;
  onDecide: (decisionId: string, approve: boolean) => void;
  disabled?: boolean;
}

export function DecisionCard({ decision, onDecide, disabled = false }: DecisionCardProps) {
  const actionable = decision.status === 'pending' || decision.status === 'proposed';

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/80 p-3.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs text-slate-400">{decision.decision_id}</span>
            <DecisionStatusBadge status={decision.status} />
            {decision.requires_approval ? (
              <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 text-[11px] font-medium text-amber-300">
                Approval Required
              </span>
            ) : (
              <span className="rounded border border-slate-700 bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-300">
                Advisory / Auto-eligible
              </span>
            )}
          </div>
          <div className="text-sm font-medium text-slate-100">
            {formatCommandSummary(decision.command)}
          </div>
          <p className="text-xs text-slate-400">{decision.reason}</p>
        </div>

        {actionable ? (
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={disabled}
              onClick={() => onDecide(decision.decision_id, true)}
              className="inline-flex items-center gap-1 rounded-md border border-emerald-500/50 bg-emerald-500/15 px-2.5 py-1.5 text-xs font-medium text-emerald-200 transition hover:bg-emerald-500/25 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Check className="h-3.5 w-3.5" />
              Approve
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onDecide(decision.decision_id, false)}
              className="inline-flex items-center gap-1 rounded-md border border-rose-500/50 bg-rose-500/15 px-2.5 py-1.5 text-xs font-medium text-rose-200 transition hover:bg-rose-500/25 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <X className="h-3.5 w-3.5" />
              Reject
            </button>
          </div>
        ) : null}
      </div>

      <div className="mt-2 flex flex-wrap gap-3 border-t border-slate-800/80 pt-2 font-mono text-[11px] text-slate-400">
        <span>cmd: {decision.command.command_id}</span>
        <span>type: {decision.command.type}</span>
        {decision.command.type === 'set_green_duration' ? (
          <>
            <span>junction: {decision.command.junction_id}</span>
            <span>phase: {decision.command.phase_id}</span>
            <span>duration: {decision.command.duration_s}s</span>
          </>
        ) : (
          <>
            <span>vehicles: {decision.command.vehicle_ids.join(', ')}</span>
            <span>route: {decision.command.edge_ids.join(' → ')}</span>
          </>
        )}
      </div>
    </div>
  );
}
