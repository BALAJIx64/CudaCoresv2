import { useCallback, useEffect, useMemo, useState } from "react";
import { Canvas } from "@react-three/fiber";
import type { ManagementMode, NetworkDefinition } from "../types/contracts";
import { simClient, type WorldMetadata } from "../simulation/simClient";
import { telemetryStore } from "../simulation/telemetryStore";
import { updateSimHeaderStatus } from "../simulation/simStatusStore";
import { CityEnvironment, type GraphicsQuality } from "../world/CityEnvironment";
import { RoadNetworkMesh } from "../world/RoadNetworkMesh";
import { TrafficSignals3D } from "../world/TrafficSignals3D";
import { InstancedVehicles } from "../world/InstancedVehicles";
import { CameraRig, type CameraCommand } from "../controls/CameraRig";
import { InspectionPanel, type SelectionTarget } from "../interactions/InspectionPanel";
import { ToolRail, type ActiveTool, type MapOverlaySettings } from "../controls/ToolRail";
import { BottomControlBar } from "../controls/BottomControlBar";
import { toThreePos } from "../world/coord";

export function SimulationPage() {
  const [network, setNetwork] = useState<NetworkDefinition | null>(null);
  const [metadata, setMetadata] = useState<WorldMetadata | null>(null);
  const [, setUiTick] = useState<number>(0);

  const [running, setRunning] = useState<boolean>(false);
  const [paused, setPaused] = useState<boolean>(false);
  const [targetVehicles, setTargetVehicles] = useState<number>(150);
  const [quality, setQuality] = useState<GraphicsQuality>("high");
  const [showPerfModal, setShowPerfModal] = useState<boolean>(false);

  const [activeTool, setActiveTool] = useState<ActiveTool>("select");
  const [inspectorOpen, setInspectorOpen] = useState<boolean>(true);
  const [showIncidentsDrawer, setShowIncidentsDrawer] = useState<boolean>(false);
  const [selection, setSelection] = useState<SelectionTarget>(null);
  const [highlightRouteEnabled, setHighlightRouteEnabled] = useState<boolean>(true);
  const [cameraCmd, setCameraCmd] = useState<CameraCommand | null>(null);
  const [followSelectedVehicle, setFollowSelectedVehicle] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [overlays, setOverlays] = useState<MapOverlaySettings>({
    showRoadIds: false,
    showJunctionIds: false,
    showSignals: true,
    showCongestion: true,
    showQueues: true,
    showBlockages: true,
    showEmergency: true,
    showRoutes: true,
    shadows: true,
  });

  // Instrument browser FPS + P95 frame time + JS heap outside React state
  useEffect(() => {
    let frames = 0;
    let lastReport = performance.now();
    let lastFrame = performance.now();
    const frameTimes: number[] = [];
    let rafId = 0;

    const tick = () => {
      const now = performance.now();
      frameTimes.push(now - lastFrame);
      lastFrame = now;
      frames += 1;

      if (now - lastReport >= 1000) {
        const fps = Math.round((frames * 1000) / (now - lastReport));
        const sorted = [...frameTimes].sort((a, b) => a - b);
        const avg = sorted.length > 0 ? sorted.reduce((a, b) => a + b, 0) / sorted.length : 0;
        const p95 = sorted.length > 0 ? sorted[Math.min(sorted.length - 1, Math.floor(0.95 * sorted.length))] : 0;
        const memInfo = (performance as unknown as { memory?: { usedJSHeapSize: number } }).memory;
        const heapMb = memInfo ? Math.round((memInfo.usedJSHeapSize / (1024 * 1024)) * 10) / 10 : null;
        telemetryStore.updateRenderPerf({
          fps,
          frameAvgMs: Math.round(avg * 100) / 100,
          frameP95Ms: Math.round(p95 * 100) / 100,
          jsHeapMb: heapMb,
        });
        frameTimes.length = 0;
        frames = 0;
        lastReport = now;
      }
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, []);

  // Subscribe UI panels to throttled ~3 Hz store updates (never every frame!)
  useEffect(() => {
    return telemetryStore.subscribeUi(() => {
      setUiTick((t) => (t + 1) % 1000000);
      const snap = telemetryStore.currSnapshot;
      if (snap) {
        updateSimHeaderStatus({
          simTimeS: snap.simulation_time_s,
          mode: snap.management_mode,
          modeEpoch: snap.mode_epoch,
        });
      }
    });
  }, []);

  useEffect(() => {
    simClient
      .getNetwork()
      .then((net) => setNetwork(net))
      .catch(async (err) => {
        setErrorMsg(`Simulation server unreachable: ${String(err)}`);
        try {
          const res = await fetch("/network_preview.json");
          if (res.ok) setNetwork((await res.json()) as NetworkDefinition);
        } catch {
          // ignore
        }
      });
    simClient
      .getWorldMetadata()
      .then((meta) => setMetadata(meta))
      .catch(async () => {
        try {
          const res = await fetch("/metadata_preview.json");
          if (res.ok) setMetadata((await res.json()) as WorldMetadata);
        } catch {
          // ignore
        }
      });

    const unsub = simClient.connectTelemetry(
      (pkt) => {
        telemetryStore.pushPacket(pkt);
        setErrorMsg(null);
      },
      (isConn) => {
        updateSimHeaderStatus({ connected: isConn });
      }
    );
    return unsub;
  }, []);

  const currSnap = telemetryStore.currSnapshot;
  const counters = telemetryStore.counters;
  const incidents = telemetryStore.incidents;
  const backendPerf = telemetryStore.backendPerf;
  const renderPerf = telemetryStore.renderPerf;

  const stats = useMemo(() => {
    const vehs = currSnap?.vehicles ?? [];
    const avgSpd = vehs.length > 0 ? vehs.reduce((s, v) => s + v.speed_mps, 0) / vehs.length : 0;
    const maxQ = (currSnap?.road_states ?? []).reduce(
      (m, r) => Math.max(m, r.queue_length_vehicles ?? 0),
      0
    );
    return { active: vehs.length, avgSpd, maxQ };
  }, [currSnap]);

  const blockedRoadIds = useMemo(() => {
    const s = new Set<string>();
    for (const inc of incidents) {
      for (const rid of inc.affected_road_ids) s.add(rid);
    }
    return s;
  }, [incidents]);

  const highlightedRoute = useMemo(() => {
    if (!overlays.showRoutes || !highlightRouteEnabled || selection?.kind !== "vehicle" || !currSnap) {
      return [];
    }
    const v = currSnap.vehicles.find((x) => x.vehicle_id === selection.id);
    return v ? v.remaining_route : [];
  }, [overlays.showRoutes, highlightRouteEnabled, selection, currSnap]);

  const followTarget = useMemo<[number, number, number] | null>(() => {
    if (!followSelectedVehicle || selection?.kind !== "vehicle" || !currSnap) return null;
    const v = currSnap.vehicles.find((x) => x.vehicle_id === selection.id);
    return v ? toThreePos(v.position, 2) : null;
  }, [followSelectedVehicle, selection, currSnap]);

  const issueCamera = useCallback((cmd: CameraCommand) => {
    setFollowSelectedVehicle(false);
    setCameraCmd(cmd);
  }, []);

  const handleToggleMode = async () => {
    const nextMode: ManagementMode =
      currSnap?.management_mode === "AI_INJECTOR" ? "MANUAL" : "AI_INJECTOR";
    await simClient.setMode(nextMode);
    const pkt = await simClient.getSnapshot();
    telemetryStore.pushPacket(pkt);
    telemetryStore.notifyUi();
  };

  const handleSelectEntity = useCallback(
    (kind: "vehicle" | "road" | "junction", id: string) => {
      if (activeTool === "vehicle" || activeTool === "accident") {
        if (kind !== "vehicle") return;
      } else if (activeTool === "road" || activeTool === "blockage") {
        if (kind !== "road") return;
      } else if (activeTool === "junction") {
        if (kind !== "junction") return;
      }
      setSelection({ kind, id });
      setInspectorOpen(true);
      setShowIncidentsDrawer(false);
    },
    [activeTool]
  );

  const fogFar = quality === "low" ? 1300 : quality === "medium" ? 1850 : 2500;
  const managedCount = network ? network.junctions.filter((j) => j.is_managed).length : 8;
  const passiveCount = network
    ? network.junctions.filter((j) => !j.is_managed && j.junction_type !== "gateway").length
    : 6;

  return (
    <div className="h-full w-full flex flex-col overflow-hidden bg-[#090d16]">
      {errorMsg && (
        <div className="bg-rose-950/90 text-rose-100 px-3 py-1 text-xs border-b border-rose-800 shrink-0">
          {errorMsg} — Run <code className="font-mono">python scripts/run_sim_server.py</code> to stream live SUMO telemetry.
        </div>
      )}

      <div className="flex-1 min-h-0 w-full flex relative overflow-hidden">
        <ToolRail
          activeTool={activeTool}
          onSelectTool={(t) => {
            setActiveTool(t);
            setShowIncidentsDrawer(false);
          }}
          showIncidentsDrawer={showIncidentsDrawer}
          onToggleIncidentsDrawer={() => {
            setShowIncidentsDrawer((s) => !s);
            setInspectorOpen(true);
          }}
          incidentCount={incidents.length}
          overlays={overlays}
          quality={quality}
          onQualityChange={(q) => {
            setQuality(q);
            setOverlays((o) => ({ ...o, shadows: q !== "low" }));
          }}
          onToggleOverlay={(k) => setOverlays((o) => ({ ...o, [k]: !o[k] }))}
          onCameraPreset={(p) => issueCamera({ type: p, nonce: Date.now() })}
          canFollowVehicle={selection?.kind === "vehicle"}
          followVehicle={followSelectedVehicle}
          onToggleFollowVehicle={() => setFollowSelectedVehicle((f) => !f)}
        />

        {/* Dominant 3D City Viewport */}
        <div className="flex-1 min-w-0 h-full relative">
          {network ? (
            <Canvas
              style={{ width: "100%", height: "100%", display: "block" }}
              shadows={quality !== "low" && overlays.shadows}
              dpr={quality === "low" ? 1 : [1, 1.5]}
              camera={{ fov: 44, near: 10, far: 3500, position: [0, 460, 560] }}
              onPointerMissed={() => setSelection(null)}
            >
              <color attach="background" args={["#6e93b8"]} />
              <fog attach="fog" args={["#6e93b8", 750, fogFar]} />
              <CityEnvironment network={network} quality={quality} />
              <RoadNetworkMesh
                network={network}
                metadata={metadata}
                roadStates={currSnap?.road_states ?? []}
                blockedRoadIds={blockedRoadIds}
                selectedRoadId={selection?.kind === "road" ? selection.id : null}
                highlightedRoute={highlightedRoute}
                showCongestion={overlays.showCongestion}
                showBlockages={overlays.showBlockages}
                onSelectRoad={(id) => handleSelectEntity("road", id)}
              />
              {overlays.showSignals && (
                <TrafficSignals3D
                  network={network}
                  junctionStates={currSnap?.junction_states ?? []}
                  signalStates={currSnap?.signal_states ?? []}
                  selectedJunctionId={selection?.kind === "junction" ? selection.id : null}
                  onSelectJunction={(id) => handleSelectEntity("junction", id)}
                />
              )}
              <InstancedVehicles
                selectedVehicleId={selection?.kind === "vehicle" ? selection.id : null}
                showEmergencyHighlight={overlays.showEmergency}
                onSelectVehicle={(id) => handleSelectEntity("vehicle", id)}
              />
              <CameraRig command={cameraCmd} followTarget={followTarget} />
            </Canvas>
          ) : (
            <div className="flex items-center justify-center h-full text-slate-400 text-sm">
              Loading 1.5 km × 1.5 km urban traffic district...
            </div>
          )}

          <div className="absolute top-3 left-3 pointer-events-none flex items-center gap-2 bg-[#0d1320]/85 backdrop-blur border border-slate-800 rounded-md px-2.5 py-1 text-[11px] text-slate-300">
            <span className="text-cyan-400 font-semibold uppercase">{activeTool}</span>
            <span className="text-slate-600">|</span>
            <span>{managedCount} Managed Junctions · {passiveCount} Passive Intersections · LHT</span>
          </div>

          {showPerfModal && (
            <div className="absolute bottom-3 right-3 z-30 w-72 bg-[#0b111e]/95 backdrop-blur border border-slate-700 rounded-lg p-3 shadow-2xl text-[11px] font-mono space-y-1.5">
              <div className="flex items-center justify-between border-b border-slate-800 pb-1 font-sans font-semibold text-xs text-cyan-300">
                <span>Live Telemetry & Perf Breakdown</span>
                <button onClick={() => setShowPerfModal(false)} className="text-slate-400 hover:text-white">✕</button>
              </div>
              <div className="flex justify-between"><span className="text-slate-400">Browser FPS</span><span className="text-emerald-400">{renderPerf.fps}</span></div>
              <div className="flex justify-between"><span className="text-slate-400">Frame Avg / P95</span><span>{renderPerf.frameAvgMs} / {renderPerf.frameP95Ms} ms</span></div>
              <div className="flex justify-between"><span className="text-slate-400">Draw Calls / Geos</span><span>{renderPerf.drawCalls} / {renderPerf.geometries}</span></div>
              <div className="flex justify-between"><span className="text-slate-400">JS Heap</span><span>{renderPerf.jsHeapMb !== null ? `${renderPerf.jsHeapMb} MB` : "N/A"}</span></div>
              <div className="border-t border-slate-800 my-1" />
              <div className="flex justify-between"><span className="text-slate-400">Step Avg / P95 / Max</span><span className="text-cyan-300">{backendPerf.step_avg_ms} / {backendPerf.step_p95_ms} / {backendPerf.step_max_ms} ms</span></div>
              <div className="flex justify-between"><span className="text-slate-400">SUMO Physics / Build</span><span>{backendPerf.sumo_step_ms} / {backendPerf.telemetry_build_ms} ms</span></div>
              <div className="flex justify-between"><span className="text-slate-400">JSON Ser / WS Lat</span><span>{backendPerf.serialize_ms} / {renderPerf.wsLatencyMs} ms</span></div>
              <div className="flex justify-between"><span className="text-slate-400">Python CPU / RSS</span><span>{backendPerf.cpu_percent}% / {backendPerf.rss_mb} MB</span></div>
            </div>
          )}
        </div>

        {network && (
          <InspectionPanel
            running={running}
            paused={paused}
            isOpen={inspectorOpen}
            onToggleOpen={() => setInspectorOpen((o) => !o)}
            activeTool={activeTool}
            showIncidentsDrawer={showIncidentsDrawer}
            network={network}
            metadata={metadata}
            snapshot={currSnap}
            selection={selection}
            incidents={incidents}
            highlightRouteEnabled={highlightRouteEnabled}
            onToggleHighlightRoute={() => setHighlightRouteEnabled((h) => !h)}
            onClearSelection={() => setSelection(null)}
            onFocusPoint={(x_m, y_m) =>
              issueCamera({ type: "focus_point", target: toThreePos({ x_m, y_m, z_m: 0 }), nonce: Date.now() })
            }
            onTriggerIncident={(payload) => {
              simClient.createIncident(payload).catch((e) => setErrorMsg(String(e)));
            }}
            onClearIncident={(id) => {
              simClient.clearIncident(id).catch((e) => setErrorMsg(String(e)));
            }}
            onUpdateSignalPlan={(plan) => {
              simClient.setSignalPlan(plan).catch((e) => setErrorMsg(String(e)));
            }}
            onResetSignalPlan={() => {
              simClient.resetSignalPlan().catch((e) => setErrorMsg(String(e)));
            }}
          />
        )}
      </div>

      <BottomControlBar
        running={running}
        paused={paused}
        mode={currSnap?.management_mode ?? "MANUAL"}
        modeEpoch={currSnap?.mode_epoch ?? 0}
        simTimeS={currSnap?.simulation_time_s ?? 0}
        sequence={currSnap?.sequence ?? 0}
        activeVehicles={stats.active}
        spawnedVehicles={counters.spawned_vehicles}
        completedTrips={counters.completed_trips}
        avgSpeedMps={stats.avgSpd}
        maxQueue={stats.maxQ}
        incidentCount={incidents.length}
        stepMs={backendPerf.step_avg_ms}
        stepP95Ms={backendPerf.step_p95_ms}
        fps={renderPerf.fps}
        drawCalls={renderPerf.drawCalls}
        wsLatencyMs={renderPerf.wsLatencyMs}
        showPerfModal={showPerfModal}
        onTogglePerfModal={() => setShowPerfModal((s) => !s)}
        targetVehicles={targetVehicles}
        onStart={async () => {
          await simClient.start();
          setRunning(true);
          setPaused(false);
          updateSimHeaderStatus({ running: true, paused: false });
        }}
        onPause={async () => {
          await simClient.pause();
          setPaused(true);
          updateSimHeaderStatus({ paused: true });
        }}
        onResume={async () => {
          await simClient.resume();
          setPaused(false);
          updateSimHeaderStatus({ paused: false });
        }}
        onStep={async () => {
          const pkt = await simClient.step();
          telemetryStore.pushPacket(pkt);
          telemetryStore.notifyUi();
        }}
        onReset={async () => {
          const res = await simClient.reset();
          setRunning(false);
          setPaused(false);
          setSelection(null);
          telemetryStore.reset(res.snapshot);
          updateSimHeaderStatus({ running: false, paused: false, simTimeS: 0 });
        }}
        onToggleMode={handleToggleMode}
        onTargetVehiclesChange={(val) => {
          setTargetVehicles(val);
          simClient.setTargetVehicles(val).catch(() => {});
        }}
      />
    </div>
  );
}
