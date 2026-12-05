import { useState, type ReactNode } from "react";
import type { GraphicsQuality } from "../world/CityEnvironment";

export type ActiveTool =
  | "select"
  | "vehicle"
  | "road"
  | "junction"
  | "blockage"
  | "accident";

export interface MapOverlaySettings {
  showRoadIds: boolean;
  showJunctionIds: boolean;
  showSignals: boolean;
  showCongestion: boolean;
  showQueues: boolean;
  showBlockages: boolean;
  showEmergency: boolean;
  showRoutes: boolean;
  shadows: boolean;
}

interface ToolRailProps {
  activeTool: ActiveTool;
  onSelectTool: (tool: ActiveTool) => void;
  showIncidentsDrawer: boolean;
  onToggleIncidentsDrawer: () => void;
  incidentCount: number;
  overlays: MapOverlaySettings;
  quality: GraphicsQuality;
  onQualityChange: (q: GraphicsQuality) => void;
  onToggleOverlay: (key: keyof MapOverlaySettings) => void;
  onCameraPreset: (preset: "perspective" | "top_down" | "reset") => void;
  canFollowVehicle: boolean;
  followVehicle: boolean;
  onToggleFollowVehicle: () => void;
}

const TOOL_ITEMS: { id: ActiveTool; label: string; icon: ReactNode }[] = [
  {
    id: "select",
    label: "Select & Inspect",
    icon: (
      <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M4 4l7 16 2.5-6.5L20 11 4 4z" strokeLinejoin="round" />
      </svg>
    ),
  },
  {
    id: "vehicle",
    label: "Inspect Vehicles",
    icon: (
      <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M5 11l2-5h10l2 5" />
        <rect x="3" y="11" width="18" height="6" rx="2" />
        <circle cx="7" cy="17" r="1.5" />
        <circle cx="17" cy="17" r="1.5" />
      </svg>
    ),
  },
  {
    id: "road",
    label: "Inspect Roads",
    icon: (
      <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M6 20L9 4M18 20L15 4M12 6v3M12 12v3M12 18v2" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    id: "junction",
    label: "Inspect Junctions",
    icon: (
      <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M12 3v18M3 12h18" strokeLinecap="round" />
        <circle cx="12" cy="12" r="3" />
      </svg>
    ),
  },
  {
    id: "blockage",
    label: "Create Road Blockage",
    icon: (
      <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <rect x="3" y="7" width="18" height="6" rx="1" />
        <path d="M7 7l3 6M13 7l3 6M6 13v6M18 13v6" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    id: "accident",
    label: "Cause Vehicle Accident",
    icon: (
      <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M12 3L2 20h20L12 3z" strokeLinejoin="round" />
        <path d="M12 9v5M12 17h.01" strokeLinecap="round" />
      </svg>
    ),
  },
];

export function ToolRail({
  activeTool,
  onSelectTool,
  showIncidentsDrawer,
  onToggleIncidentsDrawer,
  incidentCount,
  overlays,
  quality,
  onQualityChange,
  onToggleOverlay,
  onCameraPreset,
  canFollowVehicle,
  followVehicle,
  onToggleFollowVehicle,
}: ToolRailProps) {
  const [openPopover, setOpenPopover] = useState<"camera" | "layers" | null>(null);

  return (
    <div className="relative z-20 flex h-full shrink-0">
      <div className="sim-rail w-16 h-full flex flex-col items-center py-3 gap-2">
        {TOOL_ITEMS.map((t) => {
          const active = activeTool === t.id && !showIncidentsDrawer;
          const isDanger = t.id === "blockage" || t.id === "accident";
          return (
            <button
              key={t.id}
              title={t.label}
              aria-label={t.label}
              onClick={() => {
                onSelectTool(t.id);
                setOpenPopover(null);
              }}
              className={`sim-tool-btn group relative w-11 h-11 rounded-xl flex items-center justify-center ${
                active ? (isDanger ? "is-danger" : "is-active") : ""
              }`}
            >
              {t.icon}
              <span className="sim-popover pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-14 whitespace-nowrap px-2.5 py-1 rounded-full text-[11px] font-medium shadow-lg z-40">
                {t.label}
              </span>
            </button>
          );
        })}

        <div className="sim-divider w-9 h-px my-1" />

        <button
          title="Incident Management"
          aria-label="Incident Management"
          onClick={() => {
            onToggleIncidentsDrawer();
            setOpenPopover(null);
          }}
          className={`sim-tool-btn group relative w-11 h-11 rounded-xl flex items-center justify-center ${
            showIncidentsDrawer ? "is-amber" : ""
          }`}
        >
          <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            <path d="M12 8v4M12 16h.01" strokeLinecap="round" />
          </svg>
          {incidentCount > 0 && (
            <span className="absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-full bg-rose-600 text-white text-[10px] font-bold flex items-center justify-center shadow">
              {incidentCount}
            </span>
          )}
          <span className="sim-popover pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-14 whitespace-nowrap px-2.5 py-1 rounded-full text-[11px] font-medium shadow-lg z-40">
            Active Incidents ({incidentCount})
          </span>
        </button>

        <button
          title="Camera Presets"
          aria-label="Camera Presets"
          onClick={() => setOpenPopover((p) => (p === "camera" ? null : "camera"))}
          className={`sim-tool-btn group relative w-11 h-11 rounded-xl flex items-center justify-center ${
            openPopover === "camera" ? "is-active" : ""
          }`}
        >
          <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <rect x="2" y="6" width="14" height="12" rx="2" />
            <path d="M16 10l6-3v10l-6-3v-4z" strokeLinejoin="round" />
          </svg>
          <span className="sim-popover pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-14 whitespace-nowrap px-2.5 py-1 rounded-full text-[11px] font-medium shadow-lg z-40">
            Camera Controls
          </span>
        </button>

        <button
          title="Map Layers & Overlays"
          aria-label="Map Layers & Overlays"
          onClick={() => setOpenPopover((p) => (p === "layers" ? null : "layers"))}
          className={`sim-tool-btn group relative w-11 h-11 rounded-xl flex items-center justify-center ${
            openPopover === "layers" ? "is-active" : ""
          }`}
        >
          <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M12 2L2 7l10 5 10-5-10-5z" />
            <path d="M2 12l10 5 10-5" />
            <path d="M2 17l10 5 10-5" />
          </svg>
          <span className="sim-popover pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-14 whitespace-nowrap px-2.5 py-1 rounded-full text-[11px] font-medium shadow-lg z-40">
            Map Layers & Overlays
          </span>
        </button>
      </div>

      {/* Camera Popover */}
      {openPopover === "camera" && (
        <div className="sim-popover absolute left-[72px] bottom-16 w-56 rounded-2xl shadow-2xl p-3.5 space-y-2 text-xs z-40">
          <div className="sim-serif sim-border-b text-sm font-medium pb-1.5">
            Camera Controls
          </div>
          <div className="grid grid-cols-1 gap-1.5">
            <button
              onClick={() => onCameraPreset("perspective")}
              className="sim-control-btn px-3 py-1.5 rounded-lg text-left"
            >
              Elevated Perspective
            </button>
            <button
              onClick={() => onCameraPreset("top_down")}
              className="sim-control-btn px-3 py-1.5 rounded-lg text-left"
            >
              Top-Down Tactical View
            </button>
            <button
              onClick={() => onCameraPreset("reset")}
              className="sim-control-btn px-3 py-1.5 rounded-lg text-left"
            >
              Reset Default Camera
            </button>
            <button
              disabled={!canFollowVehicle}
              onClick={onToggleFollowVehicle}
              className={`px-3 py-1.5 rounded-lg text-left border transition-colors ${
                !canFollowVehicle
                  ? "sim-pill sim-muted-text opacity-50 cursor-not-allowed"
                  : followVehicle
                  ? "bg-emerald-600 border-emerald-500 text-white"
                  : "sim-control-btn"
              }`}
            >
              {followVehicle ? "Stop Following Vehicle" : "Follow Selected Vehicle"}
            </button>
          </div>
        </div>
      )}

      {/* Map Layers Popover */}
      {openPopover === "layers" && (
        <div className="sim-popover absolute left-[72px] bottom-4 w-60 rounded-2xl shadow-2xl p-3.5 space-y-2 text-xs z-40">
          <div className="sim-serif sim-border-b text-sm font-medium pb-1.5">
            Map Layers &amp; Quality
          </div>
          <div className="sim-border-b flex items-center justify-between pb-1.5">
            <span className="sim-muted-text">Graphics Quality</span>
            <div className="flex gap-1">
              {(["low", "medium", "high"] as GraphicsQuality[]).map((q) => (
                <button
                  key={q}
                  onClick={() => onQualityChange(q)}
                  className={`px-2 py-0.5 rounded-full text-[10px] uppercase font-semibold border ${
                    quality === q
                      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/45"
                      : "sim-control-btn sim-muted-text"
                  }`}
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
          {(
            [
              ["showSignals", "Traffic Signal States"],
              ["showCongestion", "Congestion Visualization"],
              ["showQueues", "Queue Indicators"],
              ["showBlockages", "Road Blockage Overlays"],
              ["showEmergency", "Emergency Highlight"],
              ["showRoutes", "Selected Vehicle Route"],
              ["showJunctionIds", "Junction ID Labels"],
              ["showRoadIds", "Road ID Labels"],
              ["shadows", "3D Soft Shadows"],
            ] as [keyof MapOverlaySettings, string][]
          ).map(([key, label]) => (
            <label key={key} className="flex items-center justify-between cursor-pointer py-0.5 hover:opacity-90">
              <span>{label}</span>
              <input
                type="checkbox"
                checked={overlays[key]}
                onChange={() => onToggleOverlay(key)}
                className="accent-emerald-500 w-3.5 h-3.5"
              />
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
