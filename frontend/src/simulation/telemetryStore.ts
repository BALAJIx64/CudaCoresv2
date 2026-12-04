import type { TrafficSnapshot } from "../types/contracts";
import type { IncidentRecord, PerfMetrics, SimCounters, TelemetryPacket } from "./simClient";

export interface RenderPerfStats {
  fps: number;
  frameAvgMs: number;
  frameP95Ms: number;
  drawCalls: number;
  geometries: number;
  jsHeapMb: number | null;
  wsLatencyMs: number;
}

class TelemetryStore {
  prevSnapshot: TrafficSnapshot | null = null;
  currSnapshot: TrafficSnapshot | null = null;
  lastUpdateMs = 0;
  counters: SimCounters = { spawned_vehicles: 0, completed_trips: 0, rerouted_vehicles: 0 };
  incidents: IncidentRecord[] = [];
  backendPerf: PerfMetrics = {
    step_ms: 0,
    step_avg_ms: 0,
    step_p95_ms: 0,
    step_max_ms: 0,
    sumo_step_ms: 0,
    telemetry_build_ms: 0,
    serialize_ms: 0,
    cpu_percent: 0,
    rss_mb: 0,
    sent_at_ms: 0,
  };
  renderPerf: RenderPerfStats = {
    fps: 0,
    frameAvgMs: 0,
    frameP95Ms: 0,
    drawCalls: 0,
    geometries: 0,
    jsHeapMb: null,
    wsLatencyMs: 0,
  };

  private uiListeners = new Set<() => void>();
  private lastUiNotifyMs = 0;

  pushPacket(pkt: TelemetryPacket) {
    this.prevSnapshot = this.currSnapshot;
    this.currSnapshot = pkt.snapshot;
    this.lastUpdateMs = performance.now();
    this.counters = pkt.counters;
    this.incidents = pkt.incidents;
    if (pkt.perf) {
      this.backendPerf = pkt.perf;
      if (pkt.perf.sent_at_ms > 0) {
        const lat = Math.max(0, Date.now() - pkt.perf.sent_at_ms);
        this.renderPerf.wsLatencyMs = Math.round(lat * 10) / 10;
      }
    }

    // Throttle React UI panel updates to ~3 Hz so high-frequency vehicle frames never thrash React
    const now = performance.now();
    if (now - this.lastUiNotifyMs >= 320) {
      this.lastUiNotifyMs = now;
      this.notifyUi();
    }
  }

  reset(snap: TrafficSnapshot | null) {
    this.prevSnapshot = null;
    this.currSnapshot = snap;
    this.lastUpdateMs = performance.now();
    this.counters = { spawned_vehicles: 0, completed_trips: 0, rerouted_vehicles: 0 };
    this.incidents = [];
    this.notifyUi();
  }

  updateRenderPerf(partial: Partial<RenderPerfStats>) {
    this.renderPerf = { ...this.renderPerf, ...partial };
  }

  subscribeUi(fn: () => void): () => void {
    this.uiListeners.add(fn);
    return () => this.uiListeners.delete(fn);
  }

  notifyUi() {
    this.uiListeners.forEach((fn) => fn());
  }
}

export const telemetryStore = new TelemetryStore();
