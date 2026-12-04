import { useState } from "react";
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
import type { IncidentRecord } from "../simulation/simClient";

export type SelectionTarget =
  | { kind: "vehicle"; id: string }
  | { kind: "road"; id: string }
  | { kind: "junction"; id: string }
  | null;

interface InspectionPanelProps {
  network: NetworkDefinition;
  snapshot: TrafficSnapshot | null;
  selection: SelectionTarget;
  incidents: IncidentRecord[];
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
  network,
  snapshot,
  selection,
  incidents,
  onFocusPoint,
  onTriggerIncident,
  onClearIncident,
  onUpdateSignalPlan,
  onResetSignalPlan,
}: InspectionPanelProps) {
  const [blockDuration, setBlockDuration] = useState<number>(30);
  const [blockSeverity, setBlockSeverity] = useState<IncidentSeverity>("high");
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

  return (
    <aside className="w-80 shrink-0 bg-slate-900/95 border-l border-slate-700/80 text-slate-100 flex flex-col overflow-y-auto p-3 gap-3 text-xs">
      <div className="font-semibold text-sm tracking-wide text-cyan-300 border-b border-slate-700 pb-2">
        Inspector & Incidents
      </div>

      {!selection && (
        <div className="text-slate-400 bg-slate-800/60 rounded p-2.5">
          Click any <strong>vehicle</strong>, <strong>road</strong>, or <strong>managed junction</strong> in the 3D city to inspect live telemetry or trigger incidents.
        </div>
      )}

      {selection?.kind === "vehicle" && selectedVehicle && (
        <div className="bg-slate-800/80 rounded p-2.5 space-y-2 border border-slate-700">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-cyan-300">Vehicle: {selectedVehicle.vehicle_id}</span>
            <span className="px-1.5 py-0.5 rounded bg-slate-700 uppercase text-[10px]">
              {selectedVehicle.vehicle_class}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-1 text-slate-300">
            <div>Speed: <span className="text-white">{selectedVehicle.speed_mps.toFixed(1)} m/s</span></div>
            <div>State: <span className="text-white">{selectedVehicle.state}</span></div>
            <div>Road: <span className="text-white">{selectedVehicle.road_id}</span></div>
            <div>Lane: <span className="text-white">{selectedVehicle.lane_id}</span></div>
            <div className="col-span-2">Dest: <span className="text-white">{selectedVehicle.destination_road_id}</span></div>
            <div className="col-span-2 truncate" title={selectedVehicle.remaining_route.join(" -> ")}>
              Route ({selectedVehicle.remaining_route.length}):{" "}
              <span className="text-emerald-300">{selectedVehicle.remaining_route.join(" → ")}</span>
            </div>
          </div>
          <div className="flex flex-wrap gap-1.5 pt-1">
            <button
              onClick={() => onFocusPoint(selectedVehicle.position.x_m, selectedVehicle.position.y_m)}
              className="px-2 py-1 rounded bg-sky-700 hover:bg-sky-600 text-white"
            >
              Focus Camera
            </button>
            <button
              onClick={() =>
                onTriggerIncident({
                  incident_type: "accident",
                  affected_road_ids: [selectedVehicle.road_id],
                  affected_lane_ids: [selectedVehicle.lane_id],
                  severity: "high",
                  duration_s: 45,
                  cause_label: `vehicle_accident:${selectedVehicle.vehicle_id}`,
                })
              }
              className="px-2 py-1 rounded bg-rose-700 hover:bg-rose-600 text-white font-medium"
            >
              Cause Accident
            </button>
            <button
              onClick={() =>
                onTriggerIncident({
                  incident_type: "breakdown",
                  affected_road_ids: [selectedVehicle.road_id],
                  affected_lane_ids: [selectedVehicle.lane_id],
                  severity: "medium",
                  duration_s: 30,
                  cause_label: `vehicle_breakdown:${selectedVehicle.vehicle_id}`,
                })
              }
              className="px-2 py-1 rounded bg-amber-700 hover:bg-amber-600 text-white"
            >
              Breakdown
            </button>
          </div>
        </div>
      )}

      {selection?.kind === "road" && selectedRoadDef && (
        <div className="bg-slate-800/80 rounded p-2.5 space-y-2 border border-slate-700">
          <div className="font-semibold text-cyan-300">Road: {selectedRoadDef.road_id}</div>
          <div className="grid grid-cols-2 gap-1 text-slate-300">
            <div>Direction: <span className="text-white">{selectedRoadDef.is_one_way ? "One-Way" : "Two-Way Pair"}</span></div>
            <div>Lanes: <span className="text-white">{selectedRoadDef.lane_count}</span></div>
            <div>Limit: <span className="text-white">{(selectedRoadDef.speed_limit_mps * 3.6).toFixed(0)} km/h</span></div>
            <div>Length: <span className="text-white">{selectedRoadDef.length_m.toFixed(0)} m</span></div>
            <div>Queue: <span className="text-white">{selectedRoadState?.queue_length_vehicles ?? "N/A"}</span></div>
            <div>Occupancy: <span className="text-white">{selectedRoadState?.occupancy_ratio !== null && selectedRoadState?.occupancy_ratio !== undefined ? `${(selectedRoadState.occupancy_ratio * 100).toFixed(1)}%` : "N/A"}</span></div>
            <div>Flow: <span className="text-white">{selectedRoadState?.flow_veh_per_h?.toFixed(0) ?? "N/A"} veh/h</span></div>
            <div>Avg Spd: <span className="text-white">{selectedRoadState?.avg_speed_mps?.toFixed(1) ?? "N/A"} m/s</span></div>
            <div className="col-span-2">
              Status:{" "}
              <span className={selectedRoadState?.observable === false ? "text-rose-400 font-semibold" : "text-emerald-400"}>
                {selectedRoadState?.observable === false ? "BLOCKED / UNOBSERVABLE" : "OPEN"}
              </span>
            </div>
          </div>

          <div className="border-t border-slate-700 pt-2 space-y-1.5">
            <div className="flex items-center gap-2">
              <label className="text-slate-400">Duration (s):</label>
              <input
                type="number"
                min={5}
                max={300}
                value={blockDuration}
                onChange={(e) => setBlockDuration(Number(e.target.value) || 30)}
                className="w-16 bg-slate-900 border border-slate-600 rounded px-1.5 py-0.5 text-white"
              />
              <select
                value={blockSeverity}
                onChange={(e) => setBlockSeverity(e.target.value as IncidentSeverity)}
                className="bg-slate-900 border border-slate-600 rounded px-1 py-0.5 text-white"
              >
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                onClick={() =>
                  onTriggerIncident({
                    incident_type: "lane_obstruction",
                    affected_road_ids: [selectedRoadDef.road_id],
                    affected_lane_ids: [selectedRoadDef.lanes[0].lane_id],
                    severity: blockSeverity,
                    duration_s: blockDuration,
                    cause_label: "operator_partial_lane_blockage",
                  })
                }
                className="px-2 py-1 rounded bg-amber-700 hover:bg-amber-600 text-white"
              >
                Partial Lane Blockage
              </button>
              <button
                onClick={() =>
                  onTriggerIncident({
                    incident_type: "road_blockage",
                    affected_road_ids: [selectedRoadDef.road_id],
                    severity: blockSeverity,
                    duration_s: blockDuration,
                    cause_label: "operator_full_road_closure",
                  })
                }
                className="px-2 py-1 rounded bg-rose-700 hover:bg-rose-600 text-white"
              >
                Full Road Closure
              </button>
            </div>
          </div>
        </div>
      )}

      {selection?.kind === "junction" && selectedJunctionDef && (
        <div className="bg-slate-800/80 rounded p-2.5 space-y-2 border border-slate-700">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-cyan-300">{selectedJunctionDef.junction_id}</span>
            <span className="px-1.5 py-0.5 rounded bg-slate-700 text-[10px]">
              {selectedJunctionDef.is_managed ? `Agent: agent_${selectedJunctionDef.junction_id}` : "Passive"}
            </span>
          </div>
          <div className="text-slate-300">{selectedJunctionDef.name}</div>
          <div className="grid grid-cols-2 gap-1 text-slate-300">
            <div>Phase: <span className="text-white">{selectedJunctionState?.active_phase_id ?? "N/A"}</span></div>
            <div>Countdown: <span className="text-amber-300">{selectedJunctionState?.phase_remaining_s?.toFixed(1) ?? "N/A"} s</span></div>
          </div>

          <div className="text-slate-400">
            Incoming Queues:
            <div className="mt-1 space-y-0.5">
              {network.roads
                .filter((r) => r.to_junction_id === selectedJunctionDef.junction_id)
                .map((r) => {
                  const rs = snapshot?.road_states.find((s) => s.road_id === r.road_id);
                  return (
                    <div key={r.road_id} className="flex justify-between text-slate-300">
                      <span>{r.road_id}</span>
                      <span>{rs?.queue_length_vehicles ?? 0} veh</span>
                    </div>
                  );
                })}
            </div>
          </div>

          {selectedSignalGroup && (
            <div className="border-t border-slate-700 pt-2 space-y-1.5">
              <div className="flex items-center gap-2">
                <label className="text-slate-400">Green (s):</label>
                <input
                  type="number"
                  min={8}
                  max={90}
                  value={greenInput}
                  onChange={(e) => setGreenInput(Number(e.target.value) || 25)}
                  className="w-16 bg-slate-900 border border-slate-600 rounded px-1.5 py-0.5 text-white"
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
                  className="px-2 py-1 rounded bg-emerald-700 hover:bg-emerald-600 text-white"
                >
                  Apply Plan
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <button
                  onClick={() => onFocusPoint(selectedJunctionDef.position.x_m, selectedJunctionDef.position.y_m)}
                  className="px-2 py-1 rounded bg-sky-700 hover:bg-sky-600 text-white"
                >
                  Focus Camera
                </button>
                <button
                  onClick={onResetSignalPlan}
                  className="px-2 py-1 rounded bg-slate-700 hover:bg-slate-600 text-white"
                >
                  Reset Manual Plan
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
                  className="px-2 py-1 rounded bg-rose-700 hover:bg-rose-600 text-white"
                >
                  Signal Failure
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Active Incidents */}
      <div className="border-t border-slate-700 pt-2 space-y-1.5">
        <div className="font-semibold text-slate-200 flex justify-between">
          <span>Active Incidents ({incidents.length})</span>
        </div>
        {incidents.length === 0 && <div className="text-slate-500">No active incidents.</div>}
        {incidents.map((inc) => (
          <div key={inc.incident_id} className="bg-rose-950/50 border border-rose-800/70 rounded p-2 space-y-1">
            <div className="flex justify-between items-center">
              <span className="font-semibold text-rose-300 uppercase">{inc.incident_type}</span>
              <button
                onClick={() => onClearIncident(inc.incident_id)}
                className="px-1.5 py-0.5 rounded bg-emerald-700 hover:bg-emerald-600 text-white text-[10px]"
              >
                Clear
              </button>
            </div>
            <div className="text-slate-300 truncate">{inc.cause_label}</div>
          </div>
        ))}
      </div>
    </aside>
  );
}
