import type { Metrics } from '../types/contract';
import { formatNullableNumber } from '../utils/formatters';

interface KpiGridProps {
  metrics: Metrics | null;
  isMock: boolean;
}

const METRIC_CARDS: Array<{
  key: keyof Metrics;
  label: string;
  unit?: string;
  hint: string;
}> = [
  { key: 'active_vehicles', label: 'Active Vehicles', hint: 'Currently in network' },
  { key: 'completed_trips', label: 'Completed Trips', hint: 'Exited network safely' },
  {
    key: 'total_waiting_vehicle_s',
    label: 'Total Waiting Time',
    unit: 'veh·s',
    hint: 'Cumulative halted vehicle-seconds',
  },
  {
    key: 'max_queue_vehicles',
    label: 'Max Edge Queue',
    unit: 'veh',
    hint: 'Peak single-edge halted queue',
  },
  { key: 'departed_vehicles', label: 'Departed Vehicles', hint: 'Entered simulation' },
  { key: 'pending_departures', label: 'Pending Departures', hint: 'Waiting to enter network' },
];

export function KpiGrid({ metrics, isMock }: KpiGridProps) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Network Metrics
        </h3>
        <span
          className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
            isMock
              ? 'border-amber-500/40 bg-amber-500/10 text-amber-300'
              : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
          }`}
        >
          {isMock ? 'MOCK FIXTURE METRICS' : 'MEASURED SIMULATION METRICS'}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        {METRIC_CARDS.map((card) => {
          const val = metrics ? metrics[card.key] : null;
          return (
            <div
              key={card.key}
              className="rounded-lg border border-slate-800 bg-slate-900/70 p-3"
              title={card.hint}
            >
              <div className="text-xs text-slate-400">{card.label}</div>
              <div className="mt-1 font-mono text-xl font-semibold text-slate-100">
                {formatNullableNumber(val)}
                {val !== null && card.unit ? (
                  <span className="ml-1 text-xs font-normal text-slate-400">{card.unit}</span>
                ) : null}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">{card.hint}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
