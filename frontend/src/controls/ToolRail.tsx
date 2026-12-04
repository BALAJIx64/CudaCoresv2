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
      <div className="w-16 h-full bg-[#0b111e] border-r border-slate-800/90 flex flex-col items-center py-3 gap-2">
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
              className={`group relative w-11 h-11 rounded-lg flex items-center justify-center transition-all border ${
                active
                  ? isDanger
                    ? "bg-rose-500/20 text-rose-300 border-rose-500/60 shadow-[0_0_12px_rgba(244,63,94,0.2)]"
                    : "bg-cyan-500/20 text-cyan-300 border-cyan-500/60 shadow-[0_0_12px_rgba(34,211,238,0.2)]"
                  : "bg-slate-900/70 text-slate-400 border-slate-800 hover:text-slate-100 hover:bg-slate-800/80 hover:border-slate-700"
              }`}
            >
              {t.icon}
              <span className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-14 whitespace-nowrap px-2 py-1 rounded bg-slate-900 border border-slate-700 text-[11px] font-medium text-slate-100 shadow-lg z-40">
                {t.label}
              </span>
            </button>
          );
        })}

        <div className="w-9 h-px bg-slate-800 my-1" />

        <button
          title="Incident Management"
          aria-label="Incident Management"
          onClick={() => {
            onToggleIncidentsDrawer();
            setOpenPopover(null);
          }}
          className={`group relative w-11 h-11 rounded-lg flex items-center justify-center border transition-all ${
            showIncidentsDrawer
              ? "bg-amber-500/20 text-amber-300 border-amber-500/60"
              : "bg-slate-900/70 text-slate-400 border-slate-800 hover:text-slate-100 hover:bg-slate-800/80"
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
          <span className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-14 whitespace-nowrap px-2 py-1 rounded bg-slate-900 border border-slate-700 text-[11px] font-medium text-slate-100 shadow-lg z-40">
            Active Incidents ({incidentCount})
          </span>
        </button>

        <button
          title="Camera Presets"
          aria-label="Camera Presets"
          onClick={() => setOpenPopover((p) => (p === "camera" ? null : "camera"))}
          className={`group relative w-11 h-11 rounded-lg flex items-center justify-center border transition-all ${
            openPopover === "camera"
              ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/60"
              : "bg-slate-900/70 text-slate-400 border-slate-800 hover:text-slate-100 hover:bg-slate-800/80"
          }`}
        >
          <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <rect x="2" y="6" width="14" height="12" rx="2" />
            <path d="M16 10l6-3v10l-6-3v-4z" strokeLinejoin="round" />
          </svg>
          <span className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-14 whitespace-nowrap px-2 py-1 rounded bg-slate-900 border border-slate-700 text-[11px] font-medium text-slate-100 shadow-lg z-40">
            Camera Controls
          </span>
        </button>

        <button
          title="Map Layers & Overlays"
          aria-label="Map Layers & Overlays"
          onClick={() => setOpenPopover((p) => (p === "layers" ? null : "layers"))}
          className={`group relative w-11 h-11 rounded-lg flex items-center justify-center border transition-all ${
            openPopover === "layers"
              ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/60"
              : "bg-slate-900/70 text-slate-400 border-slate-800 hover:text-slate-100 hover:bg-slate-800/80"
          }`}
        >
          <svg className="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <path d="M12 2L2 7l10 5 10-5-10-5z" />
            <path d="M2 12l10 5 10-5" />
            <path d="M2 17l10 5 10-5" />
          </svg>
          <span className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute left-14 whitespace-nowrap px-2 py-1 rounded bg-slate-900 border border-slate-700 text-[11px] font-medium text-slate-100 shadow-lg z-40">
            Map Layers & Overlays
          </span>
        </button>
      </div>

      {/* Camera Popover */}
      {openPopover === "camera" && (
        <div className="absolute left-[72px] bottom-16 w-56 bg-[#0f172a]/95 backdrop-blur-md border border-slate-700/90 rounded-lg shadow-2xl p-3 space-y-2 text-xs z-40">
          <div className="font-semibold text-slate-200 border-b border-slate-800 pb-1.5">
            Camera Controls
          </div>
          <div className="grid grid-cols-1 gap-1.5">
            <button
              onClick={() => onCameraPreset("perspective")}
              className="px-3 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 text-left text-slate-200 transition-colors"
            >
              Elevated Perspective
            </button>
            <button
              onClick={() => onCameraPreset("top_down")}
              className="px-3 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 text-left text-slate-200 transition-colors"
            >
              Top-Down Tactical View
            </button>
            <button
              onClick={() => onCameraPreset("reset")}
              className="px-3 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 text-left text-slate-200 transition-colors"
            >
              Reset Default Camera
            </button>
            <button
              disabled={!canFollowVehicle}
              onClick={onToggleFollowVehicle}
              className={`px-3 py-1.5 rounded-md text-left transition-colors ${
                !canFollowVehicle
                  ? "bg-slate-900 text-slate-600 cursor-not-allowed"
                  : followVehicle
                  ? "bg-cyan-600 text-white"
                  : "bg-slate-800 hover:bg-slate-700 text-slate-200"
              }`}
            >
              {followVehicle ? "Stop Following Vehicle" : "Follow Selected Vehicle"}
            </button>
          </div>
        </div>
      )}

      {/* Map Layers Popover */}
      {openPopover === "layers" && (
        <div className="absolute left-[72px] bottom-4 w-60 bg-[#0f172a]/95 backdrop-blur-md border border-slate-700/90 rounded-lg shadow-2xl p-3 space-y-2 text-xs z-40">
          <div className="font-semibold text-slate-200 border-b border-slate-800 pb-1.5">
            Map Layers & Quality
          </div>
          <div className="flex items-center justify-between pb-1.5 border-b border-slate-800">
            <span className="text-slate-300">Graphics Quality</span>
            <div className="flex gap-1">
              {(["low", "medium", "high"] as GraphicsQuality[]).map((q) => (
                <button
                  key={q}
                  onClick={() => onQualityChange(q)}
                  className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-semibold ${
                    quality === q
                      ? "bg-cyan-500/25 text-cyan-300 border border-cyan-500/50"
                      : "bg-slate-800 text-slate-400 hover:text-slate-200"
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
            <label key={key} className="flex items-center justify-between cursor-pointer py-0.5 text-slate-300 hover:text-white">
              <span>{label}</span>
              <input
                type="checkbox"
                checked={overlays[key]}
                onChange={() => onToggleOverlay(key)}
                className="accent-cyan-400 w-3.5 h-3.5"
              />
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
