import type { ManagementMode } from "../types/contracts";

interface BottomControlBarProps {
  running: boolean;
  paused: boolean;
  mode: ManagementMode;
  modeEpoch: number;
  simTimeS: number;
  sequence: number;
  activeVehicles: number;
  spawnedVehicles: number;
  completedTrips: number;
  avgSpeedMps: number;
  maxQueue: number;
  incidentCount: number;
  stepMs: number;
  stepP95Ms: number;
  fps: number;
  drawCalls: number;
  wsLatencyMs: number;
  showPerfModal: boolean;
  onTogglePerfModal: () => void;
  targetVehicles: number;
  onStart: () => void;
  onPause: () => void;
  onResume: () => void;
  onStep: () => void;
  onReset: () => void;
  onToggleMode: () => void;
  onTargetVehiclesChange: (val: number) => void;
}

export function BottomControlBar({
  running,
  paused,
  mode,
  modeEpoch,
  simTimeS,
  sequence,
  activeVehicles,
  completedTrips,
  avgSpeedMps,
  maxQueue,
  incidentCount,
  stepMs,
  stepP95Ms,
  fps,
  drawCalls,
  wsLatencyMs,
  showPerfModal,
  onTogglePerfModal,
  targetVehicles,
  onStart,
  onPause,
  onResume,
  onStep,
  onReset,
  onToggleMode,
  onTargetVehiclesChange,
}: BottomControlBarProps) {
  return (
    <footer className="h-20 shrink-0 bg-[#0b111e] border-t border-slate-800/90 px-4 flex items-center justify-between gap-4 z-20">
      {/* LEFT GROUP: Playback Controls */}
      <div className="flex items-center gap-2 shrink-0">
        {!running ? (
          <button
            onClick={onStart}
            className="px-4 py-2 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold tracking-wide transition-colors shadow-sm"
          >
            Start Simulation
          </button>
        ) : paused ? (
          <button
            onClick={onResume}
            className="px-4 py-2 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold tracking-wide transition-colors shadow-sm"
          >
            Resume
          </button>
        ) : (
          <button
            onClick={onPause}
            className="px-4 py-2 rounded-md bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold tracking-wide transition-colors shadow-sm"
          >
            Pause
          </button>
        )}
        <button
          onClick={onStep}
          className="px-3 py-2 rounded-md bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-medium transition-colors"
        >
          Step
        </button>
        <button
          onClick={onReset}
          className="px-3 py-2 rounded-md bg-slate-800 hover:bg-rose-900/70 border border-slate-700 text-slate-200 text-xs font-medium transition-colors"
        >
          Reset
        </button>
      </div>

      {/* CENTER GROUP: Time, Mode & Target Demand */}
      <div className="hidden md:flex items-center gap-4 px-4 py-1.5 rounded-lg bg-slate-900/75 border border-slate-800/90">
        <div className="text-left">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Sim Time</div>
          <div className="font-mono text-xs font-semibold text-slate-100 tabular-nums">
            {simTimeS.toFixed(1)} s <span className="text-slate-500 font-normal">· #{sequence}</span>
          </div>
        </div>

        <div className="h-7 w-px bg-slate-800" />

        <button
          onClick={onToggleMode}
          className={`px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
            mode === "AI_INJECTOR"
              ? "bg-violet-500/20 text-violet-300 border-violet-500/50 hover:bg-violet-500/30"
              : "bg-emerald-500/15 text-emerald-300 border-emerald-500/40 hover:bg-emerald-500/25"
          }`}
        >
          {mode} · Epoch {modeEpoch}
        </button>

        <div className="h-7 w-px bg-slate-800" />

        <div className="flex items-center gap-2">
          <div>
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Target Demand</div>
            <div className="font-mono text-xs text-slate-200 tabular-nums">{targetVehicles} vehicles</div>
          </div>
          <input
            type="range"
            min={30}
            max={300}
            step={10}
            value={targetVehicles}
            onChange={(e) => onTargetVehiclesChange(Number(e.target.value))}
            className="w-24 accent-cyan-400 cursor-pointer"
          />
        </div>
      </div>

      {/* RIGHT GROUP: Formatted Live Telemetry Stats */}
      <div className="flex items-center gap-4 shrink-0">
        <div className="text-right">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Active Vehicles</div>
          <div className="font-mono text-sm font-semibold text-cyan-300 tabular-nums">
            {activeVehicles}
          </div>
        </div>
        <div className="hidden xl:block text-right">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Completed</div>
          <div className="font-mono text-sm font-semibold text-emerald-400 tabular-nums">
            {completedTrips}
          </div>
        </div>
        <div className="text-right">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Avg Speed</div>
          <div className="font-mono text-sm font-semibold text-slate-100 tabular-nums">
            {avgSpeedMps.toFixed(1)} m/s
          </div>
        </div>
        <div className="text-right">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Max Queue</div>
          <div
            className={`font-mono text-sm font-semibold tabular-nums ${
              maxQueue > 4 ? "text-amber-400" : "text-slate-100"
            }`}
          >
            {maxQueue} veh
          </div>
        </div>
        <div className="text-right">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Incidents</div>
          <div
            className={`font-mono text-sm font-semibold tabular-nums ${
              incidentCount > 0 ? "text-rose-400" : "text-slate-100"
            }`}
          >
            {incidentCount}
          </div>
        </div>
        <button
          onClick={onTogglePerfModal}
          title="Click for full performance breakdown"
          className={`hidden lg:block text-right border-l border-slate-800 pl-3 rounded px-1.5 py-0.5 transition-colors ${
            showPerfModal ? "bg-cyan-500/15" : "hover:bg-slate-800/60"
          }`}
        >
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Perf & Telemetry</div>
          <div className="font-mono text-[11px] text-slate-300 tabular-nums">
            step {stepMs.toFixed(0)}ms (p95 {stepP95Ms.toFixed(0)}) · {drawCalls}dc ·{" "}
            <span className="text-emerald-400">{fps} FPS</span> · {wsLatencyMs.toFixed(0)}ms ws
          </div>
        </button>
      </div>
    </footer>
  );
}
