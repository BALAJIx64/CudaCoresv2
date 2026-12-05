import { useMemo, useState } from "react";
import type {
  IncidentSeverity,
  IncidentType,
  JunctionDef,
  JunctionState,
  NetworkDefinition,
  RoadSegmentDef,
  RoadState,
  SignalPlan,
  TrafficSnapshot,
  VehicleState,
} from "../types/contracts";
import type { IncidentRecord, WorldMetadata } from "../simulation/simClient";
import type { ActiveTool } from "../controls/ToolRail";

export type SelectionTarget =
  | { kind: "vehicle"; id: string }
  | { kind: "road"; id: string }
  | { kind: "junction"; id: string }
  | null;

type BlockageCategory =
  | "partial_lane"
  | "full_road"
  | "construction"
  | "debris"
  | "disabled_vehicle"
  | "accident_obstruction";

interface InspectionPanelProps {
  running: boolean;
  paused: boolean;
  isOpen: boolean;
  onToggleOpen: () => void;
  activeTool: ActiveTool;
  showIncidentsDrawer: boolean;
  network: NetworkDefinition;
  metadata: WorldMetadata | null;
  snapshot: TrafficSnapshot | null;
  selection: SelectionTarget;
  incidents: IncidentRecord[];
  highlightRouteEnabled: boolean;
  onToggleHighlightRoute: () => void;
  onClearSelection: () => void;
  onFocusPoint: (x_m: number, y_m: number) => void;
  onTriggerIncident: (payload: {
    incident_type: IncidentType;
    affected_road_ids?: string[];
    affected_lane_ids?: string[];
    affected_junction_ids?: string[];
    severity: IncidentSeverity;
    duration_s?: number | null;
    cause_label: string;
  }) => void;
  onClearIncident: (incidentId: string) => void;
  onUpdateSignalPlan: (plan: SignalPlan) => void;
  onResetSignalPlan: () => void;
}

export function InspectionPanel({
  running,
  paused,
  isOpen,
  onToggleOpen,
  activeTool,
  showIncidentsDrawer,
  network,
  metadata,
  snapshot,
  selection,
  incidents,
  highlightRouteEnabled,
  onToggleHighlightRoute,
  onClearSelection,
  onFocusPoint,
  onTriggerIncident,
  onClearIncident,
  onUpdateSignalPlan,
  onResetSignalPlan,
}: InspectionPanelProps) {
  const [blockCategory, setBlockCategory] = useState<BlockageCategory>("partial_lane");
  const [blockDuration, setBlockDuration] = useState<number>(120);
  const [blockSeverity, setBlockSeverity] = useState<IncidentSeverity>("high");
  const [blockLaneIdx, setBlockLaneIdx] = useState<number>(0);

  const [accidentConfirmOpen, setAccidentConfirmOpen] = useState<boolean>(false);
  const [accidentDuration, setAccidentDuration] = useState<number>(45);
  const [accidentSeverity, setAccidentSeverity] = useState<IncidentSeverity>("high");

  const [greenInput, setGreenInput] = useState<number>(25);

  const selectedVehicle: VehicleState | undefined =
    selection?.kind === "vehicle"
      ? snapshot?.vehicles.find((v) => v.vehicle_id === selection.id)
      : undefined;

  const selectedRoadDef: RoadSegmentDef | undefined =
    selection?.kind === "road"
      ? network.roads.find((r) => r.road_id === selection.id)
      : undefined;
  const selectedRoadState: RoadState | undefined =
    selection?.kind === "road"
      ? snapshot?.road_states.find((r) => r.road_id === selection.id)
      : undefined;

  const selectedJunctionDef: JunctionDef | undefined =
    selection?.kind === "junction"
      ? network.junctions.find((j) => j.junction_id === selection.id)
      : undefined;
  const selectedJunctionState: JunctionState | undefined =
    selection?.kind === "junction"
      ? snapshot?.junction_states.find((j) => j.junction_id === selection.id)
      : undefined;
  const selectedSignalGroup =
    selection?.kind === "junction"
      ? network.signal_groups.find((sg) => sg.junction_id === selection.id)
      : undefined;

  const roadActiveIncidents = useMemo(() => {
    if (!selectedRoadDef) return [];
    return incidents.filter((inc) => inc.affected_road_ids.includes(selectedRoadDef.road_id));
  }, [incidents, selectedRoadDef]);

  if (!isOpen) {
    return (
      <button
        onClick={onToggleOpen}
        title="Expand Inspector"
        className="sim-popover sim-accent-text absolute right-3 top-3 z-20 px-3 py-1.5 rounded-full text-xs font-medium shadow-lg"
      >
        Inspector ◀
      </button>
    );
  }

  const handleConfirmBlockage = (road: RoadSegmentDef) => {
    const isFull = blockCategory === "full_road";
    const lane = road.lanes[Math.min(blockLaneIdx, road.lanes.length - 1)] ?? road.lanes[0];
    onTriggerIncident({
      incident_type: isFull ? "road_blockage" : "lane_obstruction",
      affected_road_ids: [road.road_id],
      affected_lane_ids: isFull ? road.lanes.map((l) => l.lane_id) : [lane.lane_id],
      severity: blockSeverity,
      duration_s: blockDuration > 0 ? blockDuration : null,
      cause_label: `operator_${blockCategory}`,
    });
  };

  return (
    <aside className="sim-inspector w-80 shrink-0 h-full flex flex-col overflow-hidden text-xs z-20">
      {/* Header */}
      <div className="sim-border-b px-4 py-3 flex items-center justify-between">
        <span className="sim-serif text-base font-normal">
          {showIncidentsDrawer ? "Incident Management" : "Operations Inspector"}
        </span>
        <div className="flex items-center gap-1.5">
          {selection && (
            <button
              onClick={onClearSelection}
              className="sim-control-btn sim-muted-text px-2 py-0.5 rounded-full text-[10px]"
            >
              Clear
            </button>
          )}
          <button
            onClick={onToggleOpen}
            title="Collapse Inspector"
            className="sim-control-btn px-2 py-0.5 rounded-full text-[10px]"
          >
            ▶
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
        {!selection && !showIncidentsDrawer && (
          <div className="space-y-3">
            <div className="sim-card rounded-2xl p-3.5 space-y-2.5">
              <div className="sim-border-b flex items-center justify-between pb-2">
                <span className="sim-serif text-sm">Operations Overview</span>
                <span
                  className={`sim-meta px-2.5 py-0.5 rounded-full border text-[9px] font-semibold ${
                    !running
                      ? "sim-pill sim-muted-text"
                      : paused
                      ? "bg-amber-500/15 text-amber-400 border-amber-500/40"
                      : "bg-emerald-500/15 text-emerald-400 border-emerald-500/40"
                  }`}
                >
                  {!running ? "READY" : paused ? "PAUSED" : "LIVE"}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-y-2 text-[11px] font-mono tabular-nums">
                <div className="sim-muted-text">Active Vehicles</div>
                <div className="text-right sim-accent-text font-semibold">
                  {snapshot?.vehicles.length ?? 0}
                </div>
                <div className="sim-muted-text">Active Incidents</div>
                <div className="text-right text-rose-400 font-semibold">{incidents.length}</div>
                <div className="sim-muted-text">Managed Junctions</div>
                <div className="text-right">
                  {network.junctions.filter((j) => j.is_managed).length}
                </div>
                <div className="sim-muted-text">Passive Intersections</div>
                <div className="text-right">
                  {network.junctions.filter((j) => !j.is_managed && j.junction_type !== "gateway").length}
                </div>
                <div className="sim-muted-text">Road Segments</div>
                <div className="text-right">{network.roads.length}</div>
                <div className="sim-muted-text">Control Mode</div>
                <div className="text-right">{snapshot?.management_mode ?? "MANUAL"}</div>
              </div>
            </div>

            <div className="sim-card-subtle rounded-2xl p-3.5 space-y-1.5 text-[11px] sim-muted-text">
              <div className="font-medium">
                Active Tool: <span className="sim-accent-text sim-meta text-[10px] uppercase">{activeTool}</span>
              </div>
              <p className="leading-relaxed">Select a vehicle, road segment, or junction in the 3D city to inspect live SUMO telemetry, configure signal timings, or trigger road blockages and accidents.</p>
            </div>
          </div>
        )}

        {/* VEHICLE INSPECTOR */}
        {selection?.kind === "vehicle" && selectedVehicle && (
          <div className="sim-card rounded-2xl p-3.5 space-y-2.5">
            <div className="sim-border-b flex items-center justify-between pb-2">
              <div>
                <div className="sim-accent-text font-semibold font-mono">{selectedVehicle.vehicle_id}</div>
                <div className="sim-meta text-[9px] sim-muted-text uppercase">{selectedVehicle.vehicle_class}</div>
              </div>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                  selectedVehicle.state === "stopped_incident"
                    ? "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                    : "bg-emerald-500/15 text-emerald-400 border border-emerald-500/35"
                }`}
              >
                {selectedVehicle.state}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-y-1.5 gap-x-2 text-[11px] font-mono tabular-nums">
              <div className="sim-muted-text">Speed</div>
              <div className="text-right">
                {selectedVehicle.speed_mps.toFixed(1)} m/s ({(selectedVehicle.speed_mps * 3.6).toFixed(0)} km/h)
              </div>
              <div className="sim-muted-text">Accel</div>
              <div className="text-right">{selectedVehicle.acceleration_mps2.toFixed(2)} m/s²</div>
              <div className="sim-muted-text">Road / Lane</div>
              <div className="text-right truncate">{selectedVehicle.lane_id}</div>
              <div className="sim-muted-text">Destination</div>
              <div className="text-right">{selectedVehicle.destination_road_id}</div>
              <div className="sim-muted-text">Next Road</div>
              <div className="text-right sim-accent-text">
                {selectedVehicle.remaining_route[1] ?? "Final Leg"}
              </div>
              <div className="sim-muted-text">Remaining Legs</div>
              <div className="text-right">{selectedVehicle.remaining_route.length}</div>
              <div className="sim-muted-text">Waiting Time</div>
              <div className="text-right sim-muted-text">Unavailable</div>
              <div className="sim-muted-text">Incident State</div>
              <div className="text-right">
                {selectedVehicle.state === "stopped_incident" ? "Active Incident" : "None"}
              </div>
              <div className="sim-muted-text">Brain Rerouted</div>
              <div className="text-right sim-muted-text">Not flagged</div>
            </div>

            <div className="sim-card-subtle text-[11px] rounded-xl p-2.5">
              <div className="sim-muted-text mb-1">Current Route</div>
              <div className="sim-accent-text font-mono break-words">
                {selectedVehicle.remaining_route.join(" → ")}
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5 pt-1">
              <button
                onClick={() => onFocusPoint(selectedVehicle.position.x_m, selectedVehicle.position.y_m)}
                className="sim-control-btn px-3 py-1 rounded-full font-medium"
              >
                Focus Camera
              </button>
              <button
                onClick={onToggleHighlightRoute}
                className={`px-3 py-1 rounded-full border ${
                  highlightRouteEnabled
                    ? "bg-emerald-600 border-emerald-500 text-white"
                    : "sim-control-btn"
                }`}
              >
                {highlightRouteEnabled ? "Route On" : "Route Off"}
              </button>
              <button
                onClick={() => setAccidentConfirmOpen((o) => !o)}
                className="px-3 py-1 rounded-full bg-rose-700 hover:bg-rose-600 text-white font-semibold"
              >
                Cause Accident
              </button>
            </div>

            {(accidentConfirmOpen || activeTool === "accident") && (
              <div className="bg-rose-950/35 border border-rose-700/50 rounded-xl p-2.5 space-y-2">
                <div className="font-semibold text-rose-300">Confirm Vehicle Accident</div>
                <div className="flex items-center justify-between gap-2">
                  <span className="sim-muted-text">Duration (s)</span>
                  <input
                    type="number"
                    min={10}
                    max={300}
                    value={accidentDuration}
                    onChange={(e) => setAccidentDuration(Number(e.target.value) || 45)}
                    className="sim-control-input w-20 rounded-lg px-2 py-0.5"
                  />
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="sim-muted-text">Severity</span>
                  <select
                    value={accidentSeverity}
                    onChange={(e) => setAccidentSeverity(e.target.value as IncidentSeverity)}
                    className="sim-control-input rounded-lg px-2 py-0.5"
                  >
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="critical">Critical</option>
                  </select>
                </div>
                <button
                  onClick={() => {
                    const roadId = !selectedVehicle.road_id.startsWith(":")
                      ? selectedVehicle.road_id
                      : selectedVehicle.remaining_route.find((r) => !r.startsWith(":"));
                    const laneId =
                      selectedVehicle.lane_id && !selectedVehicle.lane_id.startsWith(":")
                        ? selectedVehicle.lane_id
                        : undefined;
                    onTriggerIncident({
                      incident_type: "accident",
                      affected_road_ids: roadId ? [roadId] : [],
                      affected_lane_ids: laneId ? [laneId] : [],
                      severity: accidentSeverity,
                      duration_s: accidentDuration,
                      cause_label: `vehicle_accident:${selectedVehicle.vehicle_id}`,
                    });
                    setAccidentConfirmOpen(false);
                  }}
                  className="w-full py-1.5 rounded-full bg-rose-600 hover:bg-rose-500 text-white font-semibold"
                >
                  Activate Accident in SUMO
                </button>
              </div>
            )}
          </div>
        )}

        {/* ROAD INSPECTOR & BLOCKAGE CONFIG */}
        {selection?.kind === "road" && selectedRoadDef && (
          <div className="sim-card rounded-2xl p-3.5 space-y-2.5">
            <div className="sim-border-b flex items-center justify-between pb-2">
              <div>
                <div className="sim-accent-text font-semibold font-mono">{selectedRoadDef.road_id}</div>
                <div className="sim-meta text-[9px] sim-muted-text uppercase">
                  {metadata?.zones?.[selectedRoadDef.road_id] ?? "arterial"} ·{" "}
                  {selectedRoadDef.is_one_way ? "One-Way" : "Two-Way"}
                </div>
              </div>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                  selectedRoadState?.observable === false
                    ? "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                    : roadActiveIncidents.length > 0
                    ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                    : "bg-emerald-500/15 text-emerald-400 border border-emerald-500/35"
                }`}
              >
                {selectedRoadState?.observable === false
                  ? "CLOSED"
                  : roadActiveIncidents.length > 0
                  ? "PARTIAL"
                  : "OPEN"}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-y-1.5 gap-x-2 text-[11px] font-mono tabular-nums">
              <div className="sim-muted-text">Lanes</div>
              <div className="text-right">{selectedRoadDef.lane_count}</div>
              <div className="sim-muted-text">Speed Limit</div>
              <div className="text-right">{(selectedRoadDef.speed_limit_mps * 3.6).toFixed(0)} km/h</div>
              <div className="sim-muted-text">Capacity</div>
              <div className="text-right">{selectedRoadDef.capacity_vehicles} veh</div>
              <div className="sim-muted-text">Occupancy</div>
              <div className="text-right">
                {selectedRoadState?.occupancy_ratio !== null && selectedRoadState?.occupancy_ratio !== undefined
                  ? `${(selectedRoadState.occupancy_ratio * 100).toFixed(1)}%`
                  : "Unavailable"}
              </div>
              <div className="sim-muted-text">Flow</div>
              <div className="text-right">
                {selectedRoadState?.flow_veh_per_h !== null && selectedRoadState?.flow_veh_per_h !== undefined
                  ? `${selectedRoadState.flow_veh_per_h.toFixed(0)} veh/h`
                  : "Unavailable"}
              </div>
              <div className="sim-muted-text">Avg Speed</div>
              <div className="text-right">
                {selectedRoadState?.avg_speed_mps !== null && selectedRoadState?.avg_speed_mps !== undefined
                  ? `${selectedRoadState.avg_speed_mps.toFixed(1)} m/s`
                  : "Unavailable"}
              </div>
              <div className="sim-muted-text">Queue</div>
              <div className="text-right text-amber-400">{selectedRoadState?.queue_length_vehicles ?? "Unavailable"}</div>
            </div>

            {/* Blockage Configuration Panel */}
            <div className="sim-card-subtle rounded-xl p-2.5 space-y-2">
              <div className="font-semibold text-amber-400">Configure Road Blockage</div>
              <select
                value={blockCategory}
                onChange={(e) => setBlockCategory(e.target.value as BlockageCategory)}
                className="sim-control-input w-full rounded-lg px-2 py-1"
              >
                <option value="partial_lane">Partial Lane Blockage</option>
                <option value="full_road">Full Road Closure</option>
                <option value="construction">Construction Zone</option>
                <option value="debris">Debris Obstruction</option>
                <option value="disabled_vehicle">Disabled Vehicle</option>
                <option value="accident_obstruction">Accident Obstruction</option>
              </select>

              {blockCategory !== "full_road" && selectedRoadDef.lane_count > 1 && (
                <div className="flex items-center justify-between">
                  <span className="sim-muted-text">Affected Lane</span>
                  <select
                    value={blockLaneIdx}
                    onChange={(e) => setBlockLaneIdx(Number(e.target.value))}
                    className="sim-control-input rounded-lg px-2 py-0.5"
                  >
                    {selectedRoadDef.lanes.map((l) => (
                      <option key={l.lane_id} value={l.index}>
                        Lane {l.index} ({l.lane_id})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="text-[10px] sim-muted-text block">Duration (s)</label>
                  <input
                    type="number"
                    min={0}
                    max={600}
                    value={blockDuration}
                    onChange={(e) => setBlockDuration(Number(e.target.value) || 0)}
                    className="sim-control-input w-full rounded-lg px-2 py-0.5"
                  />
                </div>
                <div>
                  <label className="text-[10px] sim-muted-text block">Severity</label>
                  <select
                    value={blockSeverity}
                    onChange={(e) => setBlockSeverity(e.target.value as IncidentSeverity)}
                    className="sim-control-input w-full rounded-lg px-2 py-0.5"
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="critical">Critical</option>
                  </select>
                </div>
              </div>

              {(() => {
                const isFull = blockCategory === "full_road";
                const lane =
                  selectedRoadDef.lanes[Math.min(blockLaneIdx, selectedRoadDef.lanes.length - 1)] ??
                  selectedRoadDef.lanes[0];
                const alreadyActive = roadActiveIncidents.some((inc) =>
                  isFull
                    ? inc.incident_type === "road_blockage"
                    : inc.incident_type === "road_blockage" || inc.affected_lane_ids.includes(lane.lane_id)
                );
                return (
                  <button
                    onClick={() => handleConfirmBlockage(selectedRoadDef)}
                    disabled={alreadyActive}
                    className="w-full py-1.5 rounded-full bg-rose-700 hover:bg-rose-600 disabled:opacity-45 disabled:cursor-not-allowed text-white font-semibold"
                  >
                    {alreadyActive ? "Blockage Already Active" : "Activate Blockage"}
                  </button>
                );
              })()}
              {roadActiveIncidents.length > 0 && (
                <button
                  onClick={() => roadActiveIncidents.forEach((inc) => onClearIncident(inc.incident_id))}
                  className="w-full py-1.5 rounded-full bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                >
                  Resolve Road Incident ({roadActiveIncidents.length})
                </button>
              )}
            </div>
          </div>
        )}

        {/* JUNCTION INSPECTOR */}
        {selection?.kind === "junction" && selectedJunctionDef && (
          <div className="sim-card rounded-2xl p-3.5 space-y-2.5">
            <div className="sim-border-b flex items-center justify-between pb-2">
              <div>
                <div className="sim-accent-text font-semibold font-mono">{selectedJunctionDef.junction_id}</div>
                <div className="text-[11px] sim-muted-text">{selectedJunctionDef.name}</div>
              </div>
              <span className="sim-pill px-2 py-0.5 rounded-full text-[10px] font-mono">
                {selectedJunctionDef.is_managed ? "Managed" : "Passive"}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-y-1.5 gap-x-2 text-[11px] font-mono tabular-nums">
              <div className="sim-muted-text">Active Phase</div>
              <div className="text-right">{selectedJunctionState?.active_phase_id ?? "Unsignalized"}</div>
              <div className="sim-muted-text">Countdown</div>
              <div className="text-right text-amber-400">
                {selectedJunctionState?.phase_remaining_s !== null && selectedJunctionState?.phase_remaining_s !== undefined
                  ? `${selectedJunctionState.phase_remaining_s.toFixed(1)} s`
                  : "N/A"}
              </div>
              <div className="sim-muted-text">Control Mode</div>
              <div className="text-right">{snapshot?.management_mode ?? "MANUAL"}</div>
            </div>

            <div className="sim-card-subtle rounded-xl p-2.5 space-y-1">
              <div className="text-[11px] sim-muted-text font-medium">Incoming Approaches</div>
              {network.roads
                .filter((r) => r.to_junction_id === selectedJunctionDef.junction_id)
                .map((r) => {
                  const rs = snapshot?.road_states.find((s) => s.road_id === r.road_id);
                  return (
                    <div key={r.road_id} className="flex justify-between text-[11px] font-mono">
                      <span>{r.road_id}</span>
                      <span className="text-amber-400">
                        {rs?.queue_length_vehicles ?? 0}q · {rs?.flow_veh_per_h?.toFixed(0) ?? 0}/h
                      </span>
                    </div>
                  );
                })}
            </div>

            {selectedSignalGroup && (
              <div className="sim-border-t pt-2.5 space-y-2">
                <div className="flex items-center gap-2">
                  <span className="sim-muted-text">Green (s):</span>
                  <input
                    type="number"
                    min={8}
                    max={90}
                    value={greenInput}
                    onChange={(e) => setGreenInput(Number(e.target.value) || 25)}
                    className="sim-control-input w-16 rounded-lg px-2 py-0.5"
                  />
                  <button
                    onClick={() =>
                      onUpdateSignalPlan({
                        plan_id: `manual-custom-${selectedJunctionDef.junction_id}`,
                        network_id: network.network_id,
                        entries: selectedSignalGroup.phases.map((p) => ({
                          junction_id: selectedJunctionDef.junction_id,
                          phase_id: p.phase_id,
                          green_duration_s: Math.max(p.min_green_s, Math.min(p.max_green_s, greenInput)),
                        })),
                      })
                    }
                    className="px-3 py-1 rounded-full bg-emerald-600 hover:bg-emerald-500 text-white font-medium"
                  >
                    Apply Plan
                  </button>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <button
                    onClick={() => onFocusPoint(selectedJunctionDef.position.x_m, selectedJunctionDef.position.y_m)}
                    className="sim-control-btn px-2.5 py-1 rounded-full"
                  >
                    Focus Camera
                  </button>
                  <button
                    onClick={onResetSignalPlan}
                    className="sim-control-btn px-2.5 py-1 rounded-full"
                  >
                    Reset Manual
                  </button>
                  <button
                    onClick={() =>
                      onTriggerIncident({
                        incident_type: "signal_failure",
                        affected_junction_ids: [selectedJunctionDef.junction_id],
                        severity: "high",
                        duration_s: 30,
                        cause_label: "operator_signal_failure",
                      })
                    }
                    className="px-2.5 py-1 rounded-full bg-rose-700 hover:bg-rose-600 text-white"
                  >
                    Signal Failure
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* ACTIVE INCIDENTS LIST */}
        <div className="sim-border-t pt-3 space-y-2">
          <div className="sim-serif text-sm flex items-center justify-between">
            <span>Active Incidents ({incidents.length})</span>
          </div>
          {incidents.length > 0 && (
            <div className="sim-muted-text text-[10px] leading-snug">
              Physical blockages persist until resolved or expired; AI Injector routes traffic and adjusts signals around them.
            </div>
          )}
          {incidents.length === 0 && (
            <div className="sim-muted-text text-[11px]">No active incidents.</div>
          )}
          {incidents.map((inc) => (
            <div
              key={inc.incident_id}
              className="bg-rose-950/30 border border-rose-800/50 rounded-xl p-2.5 space-y-1 text-[11px]"
            >
              <div className="flex justify-between items-center">
                <span className="font-semibold text-rose-300 uppercase">{inc.incident_type}</span>
                <button
                  onClick={() => onClearIncident(inc.incident_id)}
                  className="px-2.5 py-0.5 rounded-full bg-emerald-600 hover:bg-emerald-500 text-white text-[10px]"
                >
                  Resolve
                </button>
              </div>
              <div className="font-mono sim-muted-text truncate">{inc.cause_label}</div>
              <div className="sim-muted-text">
                t={inc.activated_at_s.toFixed(1)}s · {inc.severity} ·{" "}
                {inc.affected_road_ids.join(", ") || inc.affected_junction_ids.join(", ")}
              </div>
            </div>
          ))}
        </div>
      </div>
    </aside>
  );
}
