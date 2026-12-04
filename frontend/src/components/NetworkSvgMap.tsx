import { useMemo, useState } from 'react';
import { AlertTriangle, Car, Compass, Radio } from 'lucide-react';
import {
  computeDirectedEdgeGeometry,
  EXTERNAL_NODE_COORDINATES,
  JUNCTION_COORDINATES,
  metreToSvg,
  SVG_VIEWBOX,
  TOPOLOGY_EDGES,
  TOPOLOGY_JUNCTIONS,
} from '../constants/topology';
import type {
  EdgeId,
  EdgeState,
  IncidentState,
  JunctionId,
  JunctionState,
  SignalOption,
  SimulationState,
  VehicleState,
} from '../types/contract';
import { formatNullableNumber } from '../utils/formatters';
import { IncidentStatusBadge } from './StatusBadge';

type Selection =
  | { kind: 'junction'; id: JunctionId }
  | { kind: 'edge'; id: EdgeId }
  | { kind: 'vehicle'; id: string }
  | null;

interface NetworkSvgMapProps {
  state: SimulationState | null;
  isMock: boolean;
}

function getEdgeStrokeColor(edgeState: EdgeState | undefined, hasIncident: boolean): string {
  if (hasIncident) {
    return '#f43f5e';
  }
  if (!edgeState) {
    return '#334155';
  }
  const count = edgeState.vehicle_count;
  const cap = edgeState.storage_capacity_vehicles;
  const queue = edgeState.queue_length;

  if (count !== null && cap !== null && cap > 0) {
    const ratio = count / cap;
    if (ratio >= 0.75) return '#f97316';
    if (ratio >= 0.4) return '#eab308';
    return '#14b8a6';
  }
  if (queue !== null) {
    if (queue >= 8) return '#f97316';
    if (queue >= 3) return '#eab308';
    return '#14b8a6';
  }
  return '#38bdf8';
}

export function NetworkSvgMap({ state, isMock }: NetworkSvgMapProps) {
  const [selection, setSelection] = useState<Selection>({ kind: 'junction', id: 'A' });

  const edgeMap = useMemo(() => {
    const map = new Map<EdgeId, EdgeState>();
    for (const edge of state?.edges ?? []) {
      map.set(edge.edge_id, edge);
    }
    return map;
  }, [state]);

  const junctionMap = useMemo(() => {
    const map = new Map<JunctionId, JunctionState>();
    for (const junction of state?.junctions ?? []) {
      map.set(junction.junction_id, junction);
    }
    return map;
  }, [state]);

  const signalOptionsByJunction = useMemo(() => {
    const map = new Map<JunctionId, SignalOption[]>();
    for (const opt of state?.signal_options ?? []) {
      const list = map.get(opt.junction_id) ?? [];
      list.push(opt);
      map.set(opt.junction_id, list);
    }
    return map;
  }, [state]);

  const incidentsByEdge = useMemo(() => {
    const map = new Map<EdgeId, IncidentState[]>();
    for (const inc of state?.incidents ?? []) {
      const list = map.get(inc.edge_id) ?? [];
      list.push(inc);
      map.set(inc.edge_id, list);
    }
    return map;
  }, [state]);

  const incidentsByJunction = useMemo(() => {
    const map = new Map<JunctionId, IncidentState[]>();
    for (const inc of state?.incidents ?? []) {
      const list = map.get(inc.junction_id) ?? [];
      list.push(inc);
      map.set(inc.junction_id, list);
    }
    return map;
  }, [state]);

  const positionedVehicles = useMemo(() => {
    return (state?.vehicles ?? []).filter(
      (v): v is VehicleState & { x: number; y: number } => v.x !== null && v.y !== null
    );
  }, [state]);

  const unpositionedVehiclesCount = (state?.vehicles.length ?? 0) - positionedVehicles.length;

  const selectedJunctionState =
    selection?.kind === 'junction' ? junctionMap.get(selection.id) : undefined;
  const selectedSignalOptions =
    selection?.kind === 'junction' ? signalOptionsByJunction.get(selection.id) ?? [] : [];
  const selectedEdgeState = selection?.kind === 'edge' ? edgeMap.get(selection.id) : undefined;
  const selectedVehicle =
    selection?.kind === 'vehicle'
      ? state?.vehicles.find((v) => v.vehicle_id === selection.id)
      : undefined;

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">
            Four-Junction Network Topology (A–B–C–D)
          </h2>
          <p className="text-xs text-slate-400">
            24 directed edges · metre coordinates mapped to SVG with Y-axis inverted (North ↑)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-950/70 px-2 py-0.5 text-slate-300">
            <Compass className="h-3.5 w-3.5 text-sky-400" />
            200m × 200m Grid
          </span>
          {isMock ? (
            <span className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 font-medium text-amber-300">
              MOCK FIXTURE OVERLAY
            </span>
          ) : null}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="relative overflow-hidden rounded-lg border border-slate-800 bg-slate-950">
          {!state ? (
            <div className="pointer-events-none absolute inset-x-0 top-3 z-10 flex justify-center">
              <span className="rounded-full border border-slate-700 bg-slate-900/90 px-3 py-1 text-xs text-slate-300">
                No active simulation run — showing logical topology only
              </span>
            </div>
          ) : null}

          <svg
            viewBox={`0 0 ${SVG_VIEWBOX.width} ${SVG_VIEWBOX.height}`}
            className="h-auto w-full select-none"
            role="img"
            aria-label="TrafficGrid four-junction network SVG map"
          >
            <defs>
              <marker
                id="arrow-idle"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="5"
                markerHeight="5"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />
              </marker>
              <marker
                id="arrow-active"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="5"
                markerHeight="5"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#2dd4bf" />
              </marker>
              <marker
                id="arrow-incident"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="5"
                markerHeight="5"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="#f43f5e" />
              </marker>
            </defs>

            {/* Subtle coordinate grid lines */}
            <rect
              x={metreToSvg(0, 200).x}
              y={metreToSvg(0, 200).y}
              width={metreToSvg(200, 200).x - metreToSvg(0, 200).x}
              height={metreToSvg(0, 0).y - metreToSvg(0, 200).y}
              fill="none"
              stroke="#1e293b"
              strokeDasharray="4 4"
            />

            {/* External arm boundary labels */}
            {Object.entries(EXTERNAL_NODE_COORDINATES).map(([nodeId, coords]) => {
              const pt = metreToSvg(coords.x, coords.y);
              return (
                <g key={nodeId}>
                  <circle cx={pt.x} cy={pt.y} r={4} fill="#334155" />
                  <text
                    x={pt.x}
                    y={pt.y - 9}
                    textAnchor="middle"
                    className="fill-slate-500 font-mono text-[10px]"
                  >
                    {nodeId}
                  </text>
                </g>
              );
            })}

            {/* All 24 directed logical edges */}
            {TOPOLOGY_EDGES.map((edge) => {
              const geom = computeDirectedEdgeGeometry(edge.from_node, edge.to_node);
              if (!geom) return null;

              const edgeState = edgeMap.get(edge.edge_id);
              const edgeIncidents = incidentsByEdge.get(edge.edge_id) ?? [];
              const hasIncident =
                Boolean(edgeState?.incident_active) ||
                edgeIncidents.some((inc) => inc.status === 'active');
              const isSelected = selection?.kind === 'edge' && selection.id === edge.edge_id;
              const stroke = getEdgeStrokeColor(edgeState, hasIncident);
              const markerId = hasIncident
                ? 'url(#arrow-incident)'
                : edgeState
                  ? 'url(#arrow-active)'
                  : 'url(#arrow-idle)';

              return (
                <g
                  key={edge.edge_id}
                  onClick={() => setSelection({ kind: 'edge', id: edge.edge_id })}
                  className="cursor-pointer"
                >
                  {/* Invisible hit target */}
                  <line
                    x1={geom.x1}
                    y1={geom.y1}
                    x2={geom.x2}
                    y2={geom.y2}
                    stroke="transparent"
                    strokeWidth={12}
                  />
                  <line
                    x1={geom.x1}
                    y1={geom.y1}
                    x2={geom.x2}
                    y2={geom.y2}
                    stroke={stroke}
                    strokeWidth={isSelected ? 4 : hasIncident ? 3.5 : edgeState ? 2.8 : 1.75}
                    strokeDasharray={hasIncident ? '6 3' : undefined}
                    markerEnd={markerId}
                    opacity={edgeState || hasIncident || isSelected ? 0.95 : 0.65}
                  />

                  {/* Queue count pill when queue_length > 0 */}
                  {edgeState?.queue_length !== null &&
                  edgeState?.queue_length !== undefined &&
                  edgeState.queue_length > 0 ? (
                    <g transform={`translate(${geom.midX}, ${geom.midY})`}>
                      <rect
                        x={-13}
                        y={-8}
                        width={26}
                        height={16}
                        rx={4}
                        fill="#0f172a"
                        stroke="#f59e0b"
                        strokeWidth={1}
                      />
                      <text
                        x={0}
                        y={3.5}
                        textAnchor="middle"
                        className="fill-amber-300 font-mono text-[9px] font-semibold"
                      >
                        Q:{edgeState.queue_length}
                      </text>
                    </g>
                  ) : null}

                  {/* Active incident marker on edge */}
                  {hasIncident ? (
                    <g transform={`translate(${geom.midX}, ${geom.midY})`}>
                      <circle r={9} fill="#881337" stroke="#fb7185" strokeWidth={1.5} />
                      <text
                        x={0}
                        y={3.5}
                        textAnchor="middle"
                        className="fill-rose-100 font-mono text-[10px] font-bold"
                      >
                        !
                      </text>
                    </g>
                  ) : null}
                </g>
              );
            })}

            {/* Four primary intersections */}
            {TOPOLOGY_JUNCTIONS.map((j) => {
              const pt = metreToSvg(j.x, j.y);
              const jState = junctionMap.get(j.junction_id);
              const jIncidents = incidentsByJunction.get(j.junction_id) ?? [];
              const hasActiveIncident = jIncidents.some((inc) => inc.status === 'active');
              const isSelected = selection?.kind === 'junction' && selection.id === j.junction_id;

              return (
                <g
                  key={j.junction_id}
                  transform={`translate(${pt.x}, ${pt.y})`}
                  onClick={() => setSelection({ kind: 'junction', id: j.junction_id })}
                  className="cursor-pointer"
                  data-testid={`junction-node-${j.junction_id}`}
                >
                  {isSelected ? (
                    <circle r={27} fill="none" stroke="#38bdf8" strokeWidth={2} opacity={0.8} />
                  ) : null}
                  {hasActiveIncident ? (
                    <circle
                      r={24}
                      fill="none"
                      stroke="#f43f5e"
                      strokeWidth={2}
                      strokeDasharray="4 2"
                    />
                  ) : null}
                  <circle
                    r={20}
                    fill={jState ? '#0f172a' : '#111827'}
                    stroke={
                      hasActiveIncident
                        ? '#f43f5e'
                        : jState?.signal_phase_id
                          ? '#10b981'
                          : '#475569'
                    }
                    strokeWidth={2.5}
                  />
                  <text
                    x={0}
                    y={-1}
                    textAnchor="middle"
                    className="fill-slate-100 font-sans text-sm font-bold"
                  >
                    {j.junction_id}
                  </text>
                  <text
                    x={0}
                    y={11}
                    textAnchor="middle"
                    className="fill-slate-400 font-mono text-[8.5px]"
                  >
                    {jState?.signal_phase_id ?? 'unmeasured'}
                  </text>

                  {jState?.queue_length !== null && jState?.queue_length !== undefined ? (
                    <g transform="translate(18, -18)">
                      <rect
                        x={-12}
                        y={-7}
                        width={24}
                        height={14}
                        rx={7}
                        fill="#1e293b"
                        stroke="#38bdf8"
                        strokeWidth={1}
                      />
                      <text
                        x={0}
                        y={3}
                        textAnchor="middle"
                        className="fill-sky-300 font-mono text-[8.5px] font-semibold"
                      >
                        {jState.queue_length}
                      </text>
                    </g>
                  ) : null}
                </g>
              );
            })}

            {/* Actual vehicle positions mapped with Y-inversion */}
            {positionedVehicles.map((v) => {
              const pt = metreToSvg(v.x, v.y);
              const isHalted = v.speed_mps !== null && v.speed_mps <= 0.1;
              const isSelected = selection?.kind === 'vehicle' && selection.id === v.vehicle_id;
              const fill =
                v.speed_mps === null ? '#cbd5e1' : isHalted ? '#f59e0b' : '#22d3ee';

              return (
                <g
                  key={v.vehicle_id}
                  transform={`translate(${pt.x}, ${pt.y})`}
                  onClick={() => setSelection({ kind: 'vehicle', id: v.vehicle_id })}
                  className="cursor-pointer"
                  data-testid={`vehicle-marker-${v.vehicle_id}`}
                >
                  <circle
                    r={isSelected ? 7 : 5}
                    fill={fill}
                    stroke="#020617"
                    strokeWidth={1.5}
                  />
                  <text
                    x={0}
                    y={-8}
                    textAnchor="middle"
                    className="fill-cyan-200 font-mono text-[9px] font-medium"
                  >
                    {v.vehicle_id}
                  </text>
                </g>
              );
            })}
          </svg>

          {/* Compact legend */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 bg-slate-900/60 px-3 py-2 text-[11px] text-slate-400">
            <div className="flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Active Signal / Normal
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Queue / Halted Veh
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> Incident Active
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-cyan-400" /> Moving Vehicle
              </span>
            </div>
            {unpositionedVehiclesCount > 0 ? (
              <span className="text-amber-300">
                {unpositionedVehiclesCount} vehicle(s) with null coordinates
              </span>
            ) : null}
          </div>
        </div>

        {/* Right-hand selection inspector & active incidents */}
        <div className="flex flex-col gap-3">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Topology Inspector
              </span>
              <span className="font-mono text-[11px] text-slate-500">Click map item</span>
            </div>

            {selection?.kind === 'junction' ? (
              <div className="space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-100">
                    Junction {selection.id}
                  </span>
                  <span className="font-mono text-slate-400">
                    ({JUNCTION_COORDINATES[selection.id].x}m, {JUNCTION_COORDINATES[selection.id].y}m)
                  </span>
                </div>
                <dl className="grid grid-cols-2 gap-2 rounded bg-slate-900/80 p-2">
                  <div>
                    <dt className="text-slate-500">Phase ID</dt>
                    <dd className="font-mono text-slate-200">
                      {selectedJunctionState?.signal_phase_id ?? '—'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Queue</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedJunctionState?.queue_length, 'veh')}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Inflow</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedJunctionState?.incoming_flow_per_min, 'v/m', 1)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Outflow</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedJunctionState?.outgoing_flow_per_min, 'v/m', 1)}
                    </dd>
                  </div>
                </dl>

                <div className="space-y-1.5">
                  <div className="flex items-center gap-1 text-[11px] font-medium text-slate-400">
                    <Radio className="h-3 w-3 text-emerald-400" />
                    Controllable Signal Options
                  </div>
                  {selectedSignalOptions.length === 0 ? (
                    <p className="text-[11px] text-slate-500">
                      No signal option measurements reported for junction {selection.id}.
                    </p>
                  ) : (
                    selectedSignalOptions.map((opt) => (
                      <div
                        key={opt.phase_id}
                        className="rounded border border-slate-800 bg-slate-900 p-2 font-mono text-[11px]"
                      >
                        <div className="flex justify-between text-slate-200">
                          <span>{opt.phase_id}</span>
                          <span className="text-emerald-300">{opt.current_green_s}s</span>
                        </div>
                        <div className="mt-0.5 text-slate-400">
                          bounds: {opt.min_green_s}s–{opt.max_green_s}s
                        </div>
                        <div className="mt-0.5 text-slate-500">
                          {opt.movement_ids.join(', ')}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            ) : null}

            {selection?.kind === 'edge' ? (
              <div className="space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-slate-100">{selection.id}</span>
                  {selectedEdgeState?.incident_active ? (
                    <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-rose-300">
                      INCIDENT
                    </span>
                  ) : null}
                </div>
                <dl className="grid grid-cols-2 gap-2 rounded bg-slate-900/80 p-2">
                  <div>
                    <dt className="text-slate-500">Vehicles</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedEdgeState?.vehicle_count)}
                      {selectedEdgeState?.storage_capacity_vehicles !== null &&
                      selectedEdgeState?.storage_capacity_vehicles !== undefined
                        ? ` / ${selectedEdgeState.storage_capacity_vehicles}`
                        : ''}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Queue</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedEdgeState?.queue_length, 'veh')}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Inflow</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedEdgeState?.incoming_flow_per_min, 'v/m', 1)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Outflow</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedEdgeState?.outgoing_flow_per_min, 'v/m', 1)}
                    </dd>
                  </div>
                </dl>
                {!selectedEdgeState ? (
                  <p className="text-[11px] text-slate-500">
                    Edge omitted or unmeasured in current state payload.
                  </p>
                ) : null}
              </div>
            ) : null}

            {selection?.kind === 'vehicle' && selectedVehicle ? (
              <div className="space-y-2 text-xs">
                <div className="flex items-center gap-1.5 font-mono font-semibold text-cyan-300">
                  <Car className="h-3.5 w-3.5" />
                  Vehicle {selectedVehicle.vehicle_id}
                </div>
                <dl className="grid grid-cols-2 gap-2 rounded bg-slate-900/80 p-2">
                  <div>
                    <dt className="text-slate-500">Edge</dt>
                    <dd className="font-mono text-slate-200">{selectedVehicle.edge_id ?? '—'}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Speed</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedVehicle.speed_mps, 'm/s', 1)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">X (m)</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedVehicle.x, 'm', 1)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Y (m)</dt>
                    <dd className="font-mono text-slate-200">
                      {formatNullableNumber(selectedVehicle.y, 'm', 1)}
                    </dd>
                  </div>
                </dl>
              </div>
            ) : null}
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <AlertTriangle className="h-3.5 w-3.5 text-rose-400" />
              Incidents ({state?.incidents.length ?? 0})
            </div>
            {(state?.incidents ?? []).length === 0 ? (
              <p className="text-xs text-slate-500">No incidents reported in current state.</p>
            ) : (
              <ul className="space-y-2">
                {state?.incidents.map((inc) => (
                  <li
                    key={inc.incident_id}
                    className="flex items-center justify-between rounded border border-slate-800 bg-slate-900/80 px-2.5 py-2 text-xs"
                  >
                    <div>
                      <div className="font-mono font-medium text-slate-200">
                        {inc.incident_id} · {inc.edge_id}
                      </div>
                      <div className="text-[11px] text-slate-400">Junction {inc.junction_id}</div>
                    </div>
                    <IncidentStatusBadge status={inc.status} />
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
