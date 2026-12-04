import { useMemo, useState } from 'react';
import { Bot, CheckCircle2, MessageSquare, Search } from 'lucide-react';
import { DecisionCard } from '../components/DecisionCard';
import { useTrafficGrid } from '../context/TrafficGridContext';
import type { DecisionStatus } from '../types/contract';

const STATUS_FILTERS: Array<'all' | DecisionStatus> = [
  'all',
  'pending',
  'proposed',
  'approved',
  'rejected',
  'applied',
  'failed',
];

export function AgentDecisionCentrePage() {
  const {
    activeRunId,
    events,
    decisions,
    actionLoading,
    approveOrRejectDecision,
  } = useTrafficGrid();

  const [statusFilter, setStatusFilter] = useState<'all' | DecisionStatus>('all');
  const [agentFilter, setAgentFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');

  const filteredDecisions = useMemo(() => {
    if (statusFilter === 'all') return decisions;
    return decisions.filter((d) => d.status === statusFilter);
  }, [decisions, statusFilter]);

  const availableAgents = useMemo(() => {
    const ids = new Set<string>(['A', 'B', 'C', 'D']);
    for (const evt of events) {
      ids.add(evt.agent_id);
    }
    return ['all', ...Array.from(ids)];
  }, [events]);

  const filteredEvents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return events.filter((evt) => {
      if (agentFilter !== 'all' && evt.agent_id !== agentFilter) {
        return false;
      }
      if (q && !evt.message.toLowerCase().includes(q) && !evt.agent_id.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [events, agentFilter, searchQuery]);

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      {/* Decision & Operator Approval Queue */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-slate-100">
              Signal & Reroute Decisions ({filteredDecisions.length})
            </h2>
          </div>
          <span className="font-mono text-xs text-slate-400">
            Run: {activeRunId ?? 'none'}
          </span>
        </div>

        <div className="mb-3 flex flex-wrap gap-1.5">
          {STATUS_FILTERS.map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-md border px-2.5 py-1 text-xs capitalize transition ${
                statusFilter === st
                  ? 'border-sky-500/60 bg-sky-500/15 text-sky-200'
                  : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
              }`}
            >
              {st}
            </button>
          ))}
        </div>

        {filteredDecisions.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
            No decisions match filter `{statusFilter}`. Proposals appear when an AI run is active.
          </div>
        ) : (
          <div className="space-y-3">
            {filteredDecisions.map((decision) => (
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

      {/* Collaborative Agent Event Stream */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Bot className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-slate-100">
              Collaborative Agent Event Feed ({filteredEvents.length})
            </h2>
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter messages…"
              className="rounded-md border border-slate-700 bg-slate-950 py-1 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="mb-3 flex flex-wrap gap-1.5">
          {availableAgents.map((agent) => (
            <button
              key={agent}
              type="button"
              onClick={() => setAgentFilter(agent)}
              className={`rounded-md border px-2.5 py-1 font-mono text-xs transition ${
                agentFilter === agent
                  ? 'border-sky-500/60 bg-sky-500/15 text-sky-200'
                  : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
              }`}
            >
              {agent === 'all' ? 'All Agents' : agent}
            </button>
          ))}
        </div>

        {filteredEvents.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
            <MessageSquare className="mx-auto mb-2 h-5 w-5 text-slate-600" />
            No agent messages recorded for this filter.
          </div>
        ) : (
          <ul className="max-h-[540px] space-y-2.5 overflow-y-auto pr-1">
            {filteredEvents.map((evt) => (
              <li
                key={evt.event_id}
                className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs"
              >
                <div className="flex items-center justify-between text-slate-400">
                  <div className="flex items-center gap-2">
                    <span className="rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 font-mono font-semibold text-sky-300">
                      {evt.agent_id}
                    </span>
                    <span className="font-mono text-[11px] text-slate-500">{evt.event_id}</span>
                  </div>
                  <span className="font-mono">t = {evt.simulation_time_s}s</span>
                </div>
                <p className="mt-2 text-sm text-slate-200">{evt.message}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
