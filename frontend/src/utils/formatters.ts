export function formatNullableNumber(
  value: number | null | undefined,
  suffix = '',
  decimals = 0
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  const formatted = decimals > 0 ? value.toFixed(decimals) : String(Math.round(value));
  return suffix ? `${formatted} ${suffix}` : formatted;
}

export function formatSeconds(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  const mins = Math.floor(value / 60);
  const secs = Math.floor(value % 60);
  return `${value}s (${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')})`;
}

export function formatCommandSummary(
  command:
    | {
        type: 'set_green_duration';
        junction_id: string;
        phase_id: string;
        duration_s: number;
      }
    | {
        type: 'reroute';
        vehicle_ids: string[];
        edge_ids: string[];
      }
): string {
  if (command.type === 'set_green_duration') {
    return `Set ${command.junction_id} (${command.phase_id}) green → ${command.duration_s}s`;
  }
  return `Reroute ${command.vehicle_ids.length} vehicle(s) via ${command.edge_ids.join(' → ')}`;
}
