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
    <footer className="sim-bottombar min-h-[4.5rem] shrink-0 px-3 lg:px-5 py-2 flex items-center justify-between gap-2.5 lg:gap-4 z-20 overflow-x-auto">
      {/* LEFT GROUP: Playback Controls */}
      <div className="flex items-center gap-2 shrink-0">
        {!running ? (
          <button
            onClick={onStart}
            className="px-4 py-2 rounded-full bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold tracking-wide transition-colors"
          >
            Start Simulation
          </button>
        ) : paused ? (
          <button
            onClick={onResume}
            className="px-4 py-2 rounded-full bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold tracking-wide transition-colors"
          >
            Resume
          </button>
        ) : (
          <button
            onClick={onPause}
            className="px-4 py-2 rounded-full bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold tracking-wide transition-colors"
          >
            Pause
          </button>
        )}
        <button
          onClick={onStep}
          className="sim-control-btn px-3.5 py-2 rounded-full text-xs font-medium"
        >
          Step
        </button>
        <button
          onClick={onReset}
          className="sim-control-btn px-3.5 py-2 rounded-full text-xs font-medium hover:border-rose-500/50 hover:text-rose-400"
        >
          Reset
        </button>
      </div>

      {/* CENTER GROUP: Time, Mode & Target Demand */}
      <div className="sim-card hidden md:flex items-center gap-3 lg:gap-4 px-3.5 py-1.5 rounded-2xl shrink-0">
        <div className="text-left">
          <div className="sim-meta text-[9px] uppercase sim-muted-text">Sim Time</div>
          <div className="font-mono text-xs font-semibold tabular-nums whitespace-nowrap">
            {simTimeS.toFixed(1)} s <span className="sim-muted-text font-normal">· #{sequence}</span>
          </div>
        </div>

        <div className="sim-divider h-6 w-px" />

        <button
          onClick={onToggleMode}
          className={`px-3 py-1 rounded-full text-[11px] font-semibold border transition-colors whitespace-nowrap ${
            mode === "AI_INJECTOR"
              ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/45 hover:bg-emerald-500/25"
              : "sim-control-btn"
          }`}
        >
          {mode} · Epoch {modeEpoch}
        </button>

        <div className="sim-divider h-6 w-px" />

        <div className="flex items-center gap-2">
          <div>
            <div className="sim-meta text-[9px] uppercase sim-muted-text whitespace-nowrap">Target Demand</div>
            <div className="font-mono text-xs tabular-nums whitespace-nowrap">{targetVehicles} vehicles</div>
          </div>
          <input
            type="range"
            min={30}
            max={300}
            step={10}
            value={targetVehicles}
            onChange={(e) => onTargetVehiclesChange(Number(e.target.value))}
            aria-label="Target Vehicle Demand"
            className="w-20 lg:w-24 accent-emerald-500 cursor-pointer"
          />
        </div>
      </div>

      {/* RIGHT GROUP: Formatted Live Telemetry Stats */}
      <div className="flex items-center gap-3 lg:gap-4 shrink-0">
        <div className="text-right">
          <div className="sim-meta text-[9px] uppercase sim-muted-text">Active</div>
          <div className="font-mono text-sm font-semibold sim-accent-text tabular-nums">
            {activeVehicles}
          </div>
        </div>
        <div className="hidden xl:block text-right">
          <div className="sim-meta text-[9px] uppercase sim-muted-text">Completed</div>
          <div className="font-mono text-sm font-semibold text-emerald-400 tabular-nums">
            {completedTrips}
          </div>
        </div>
        <div className="text-right">
          <div className="sim-meta text-[9px] uppercase sim-muted-text">Speed</div>
          <div className="font-mono text-sm font-semibold tabular-nums whitespace-nowrap">
            {avgSpeedMps.toFixed(1)} m/s
          </div>
        </div>
        <div className="text-right">
          <div className="sim-meta text-[9px] uppercase sim-muted-text">Max Q</div>
          <div
            className={`font-mono text-sm font-semibold tabular-nums whitespace-nowrap ${
              maxQueue > 4 ? "text-amber-400" : ""
            }`}
          >
            {maxQueue} veh
          </div>
        </div>
        <div className="text-right">
          <div className="sim-meta text-[9px] uppercase sim-muted-text">Incidents</div>
          <div
            className={`font-mono text-sm font-semibold tabular-nums ${
              incidentCount > 0 ? "text-rose-400" : ""
            }`}
          >
            {incidentCount}
          </div>
        </div>
        <button
          onClick={onTogglePerfModal}
          title="Click for full performance breakdown"
          className={`sim-card hidden lg:block text-right rounded-xl px-2.5 py-1 transition-colors ${
            showPerfModal ? "border-emerald-500/50" : "hover:opacity-90"
          }`}
        >
          <div className="sim-meta text-[9px] uppercase sim-muted-text">Perf &amp; Telemetry</div>
          <div className="font-mono text-[11px] tabular-nums whitespace-nowrap">
            {stepMs.toFixed(0)}ms (p95 {stepP95Ms.toFixed(0)}) · {drawCalls}dc ·{" "}
            <span className="text-emerald-400">{fps} FPS</span>
          </div>
        </button>
      </div>
    </footer>
  );
}
