import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import type {
  ManagementMode,
  NetworkDefinition,
  TrafficSnapshot,
} from "../types/contracts";
import { simClient, type IncidentRecord, type SimCounters } from "../simulation/simClient";
import { CityEnvironment } from "../world/CityEnvironment";
import { RoadNetworkMesh } from "../world/RoadNetworkMesh";
import { TrafficSignals3D } from "../world/TrafficSignals3D";
import { InstancedVehicles } from "../world/InstancedVehicles";
import { CameraRig, type CameraCommand } from "../controls/CameraRig";
import { InspectionPanel, type SelectionTarget } from "../interactions/InspectionPanel";
import { toThreePos } from "../world/coord";

export function SimulationPage() {
  const [network, setNetwork] = useState<NetworkDefinition | null>(null);
  const [prevSnap, setPrevSnap] = useState<TrafficSnapshot | null>(null);
  const [currSnap, setCurrSnap] = useState<TrafficSnapshot | null>(null);
  const [lastUpdateMs, setLastUpdateMs] = useState<number>(0);
  const [counters, setCounters] = useState<SimCounters>({
    spawned_vehicles: 0,
    completed_trips: 0,
    rerouted_vehicles: 0,
  });
  const [incidents, setIncidents] = useState<IncidentRecord[]>([]);
  const [stepMs, setStepMs] = useState<number>(0);
  const [connected, setConnected] = useState<boolean>(false);
  const [running, setRunning] = useState<boolean>(false);
  const [paused, setPaused] = useState<boolean>(false);
  const [shadows, setShadows] = useState<boolean>(true);
  const [targetVehicles, setTargetVehicles] = useState<number>(160);
  const [selection, setSelection] = useState<SelectionTarget>(null);
  const [cameraCmd, setCameraCmd] = useState<CameraCommand | null>(null);
  const [followSelectedVehicle, setFollowSelectedVehicle] = useState<boolean>(false);
  const [fps, setFps] = useState<number>(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const currSnapRef = useRef<TrafficSnapshot | null>(null);

  // FPS counter
  useEffect(() => {
    let frames = 0;
    let last = performance.now();
    let rafId = 0;
    const tick = () => {
      frames += 1;
      const now = performance.now();
      if (now - last >= 1000) {
        setFps(Math.round((frames * 1000) / (now - last)));
        frames = 0;
        last = now;
      }
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, []);

  // Load network & connect WebSocket telemetry
  useEffect(() => {
    simClient
      .getNetwork()
      .then((net) => setNetwork(net))
      .catch((err) => setErrorMsg(`Simulation server unreachable: ${String(err)}`));

    const unsub = simClient.connectTelemetry(
      (pkt) => {
        setPrevSnap(currSnapRef.current);
        currSnapRef.current = pkt.snapshot;
        setCurrSnap(pkt.snapshot);
        setLastUpdateMs(performance.now());
        setCounters(pkt.counters);
        setIncidents(pkt.incidents);
        setStepMs(pkt.step_ms);
        setErrorMsg(null);
      },
      (isConn) => setConnected(isConn)
    );
    return unsub;
  }, []);

  const stats = useMemo(() => {
    const vehs = currSnap?.vehicles ?? [];
    const avgSpd = vehs.length > 0 ? vehs.reduce((s, v) => s + v.speed_mps, 0) / vehs.length : 0;
    const maxQ = (currSnap?.road_states ?? []).reduce(
      (m, r) => Math.max(m, r.queue_length_vehicles ?? 0),
      0
    );
    return { active: vehs.length, avgSpd, maxQ };
  }, [currSnap]);

  const highlightedRoute = useMemo(() => {
    if (selection?.kind !== "vehicle" || !currSnap) return [];
    const v = currSnap.vehicles.find((x) => x.vehicle_id === selection.id);
    return v ? v.remaining_route : [];
  }, [selection, currSnap]);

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
    currSnapRef.current = pkt.snapshot;
    setCurrSnap(pkt.snapshot);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-56px)] bg-slate-950 text-slate-100 overflow-hidden">
      {/* Top Simulation Control Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 bg-slate-900 border-b border-slate-800 text-xs">
        <div className="flex items-center gap-2">
          <span
            className={`inline-block w-2.5 h-2.5 rounded-full ${
              connected ? "bg-emerald-400" : "bg-rose-500"
            }`}
          />
          <span className="font-semibold text-sm text-cyan-300">Brain V2 — 3D Urban Simulator</span>
          <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">
            t = {(currSnap?.simulation_time_s ?? 0).toFixed(1)}s · seq {currSnap?.sequence ?? 0}
          </span>
          <button
            onClick={handleToggleMode}
            className={`px-2.5 py-1 rounded font-semibold ${
              currSnap?.management_mode === "AI_INJECTOR"
                ? "bg-violet-600 hover:bg-violet-500 text-white"
                : "bg-emerald-700 hover:bg-emerald-600 text-white"
            }`}
          >
            Mode: {currSnap?.management_mode ?? "MANUAL"} (epoch {currSnap?.mode_epoch ?? 0})
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          {!running ? (
            <button
              onClick={async () => {
                await simClient.start();
                setRunning(true);
                setPaused(false);
              }}
              className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 font-medium"
            >
              Start
            </button>
          ) : paused ? (
            <button
              onClick={async () => {
                await simClient.resume();
                setPaused(false);
              }}
              className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 font-medium"
            >
              Resume
            </button>
          ) : (
            <button
              onClick={async () => {
                await simClient.pause();
                setPaused(true);
              }}
              className="px-2.5 py-1 rounded bg-amber-600 hover:bg-amber-500 font-medium"
            >
              Pause
            </button>
          )}
          <button
            onClick={async () => {
              const pkt = await simClient.step();
              setPrevSnap(currSnapRef.current);
              currSnapRef.current = pkt.snapshot;
              setCurrSnap(pkt.snapshot);
              setLastUpdateMs(performance.now());
              setCounters(pkt.counters);
              setIncidents(pkt.incidents);
              setStepMs(pkt.step_ms);
            }}
            className="px-2 py-1 rounded bg-slate-700 hover:bg-slate-600"
          >
            Step
          </button>
          <button
            onClick={async () => {
              await simClient.reset();
              setRunning(false);
              setPaused(false);
              setSelection(null);
            }}
            className="px-2 py-1 rounded bg-rose-700 hover:bg-rose-600"
          >
            Reset
          </button>

          <div className="flex items-center gap-1 ml-2 text-slate-300">
            <span>Vehicles: {targetVehicles}</span>
            <input
              type="range"
              min={30}
              max={300}
              step={10}
              value={targetVehicles}
              onChange={(e) => {
                const v = Number(e.target.value);
                setTargetVehicles(v);
                simClient.setTargetVehicles(v).catch(() => {});
              }}
              className="w-20"
            />
          </div>

          <button
            onClick={() => setShadows((s) => !s)}
            className="px-2 py-1 rounded bg-slate-800 border border-slate-700 hover:bg-slate-700"
          >
            Shadows: {shadows ? "High" : "Off"}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="bg-rose-900/90 text-rose-100 px-3 py-1.5 text-xs border-b border-rose-700">
          {errorMsg} — Run <code>python scripts/run_sim_server.py</code> to stream live SUMO telemetry.
        </div>
      )}

      {/* Main 3D Viewport + Inspector */}
      <div className="flex flex-1 min-h-0">
        <div className="relative flex-1 min-w-0">
          {network ? (
            <Canvas
              shadows={shadows}
              camera={{ fov: 45, near: 1, far: 4000, position: [0, 420, 520] }}
              onPointerMissed={() => setSelection(null)}
            >
              <color attach="background" args={["#0b1120"]} />
              <fog attach="fog" args={["#0b1120", 900, 2200]} />
              <CityEnvironment network={network} shadows={shadows} />
              <RoadNetworkMesh
                network={network}
                roadStates={currSnap?.road_states ?? []}
                selectedRoadId={selection?.kind === "road" ? selection.id : null}
                highlightedRoute={highlightedRoute}
                onSelectRoad={(id) => setSelection({ kind: "road", id })}
              />
              <TrafficSignals3D
                network={network}
                junctionStates={currSnap?.junction_states ?? []}
                signalStates={currSnap?.signal_states ?? []}
                selectedJunctionId={selection?.kind === "junction" ? selection.id : null}
                onSelectJunction={(id) => setSelection({ kind: "junction", id })}
              />
              <InstancedVehicles
                prevSnapshot={prevSnap}
                currSnapshot={currSnap}
                lastUpdateMs={lastUpdateMs}
                selectedVehicleId={selection?.kind === "vehicle" ? selection.id : null}
                onSelectVehicle={(id) => setSelection({ kind: "vehicle", id })}
              />
              <CameraRig command={cameraCmd} followTarget={followTarget} />
            </Canvas>
          ) : (
            <div className="flex items-center justify-center h-full text-slate-400 text-sm">
              Loading 1.5 km × 1.5 km urban district network...
            </div>
          )}

          {/* Camera Preset Overlay */}
          <div className="absolute top-3 left-3 flex flex-wrap gap-1.5 text-xs">
            <button
              onClick={() => issueCamera({ type: "perspective", nonce: Date.now() })}
              className="px-2.5 py-1 rounded bg-slate-900/85 border border-slate-700 hover:bg-slate-800"
            >
              Perspective
            </button>
            <button
              onClick={() => issueCamera({ type: "top_down", nonce: Date.now() })}
              className="px-2.5 py-1 rounded bg-slate-900/85 border border-slate-700 hover:bg-slate-800"
            >
              Top-Down
            </button>
            <button
              onClick={() => issueCamera({ type: "reset", nonce: Date.now() })}
              className="px-2.5 py-1 rounded bg-slate-900/85 border border-slate-700 hover:bg-slate-800"
            >
              Reset Camera
            </button>
            {selection?.kind === "vehicle" && (
              <button
                onClick={() => setFollowSelectedVehicle((f) => !f)}
                className={`px-2.5 py-1 rounded border ${
                  followSelectedVehicle
                    ? "bg-cyan-700 border-cyan-500 text-white"
                    : "bg-slate-900/85 border-slate-700 hover:bg-slate-800"
                }`}
              >
                {followSelectedVehicle ? "Following Vehicle" : "Follow Vehicle"}
              </button>
            )}
          </div>

          {/* Live Telemetry HUD */}
          <div className="absolute bottom-3 left-3 flex flex-wrap gap-2 bg-slate-900/90 border border-slate-700/80 rounded px-3 py-2 text-xs">
            <div>Active: <strong className="text-cyan-300">{stats.active}</strong></div>
            <div>Spawned: <strong>{counters.spawned_vehicles}</strong></div>
            <div>Completed: <strong className="text-emerald-400">{counters.completed_trips}</strong></div>
            <div>Avg Speed: <strong>{stats.avgSpd.toFixed(1)} m/s</strong></div>
            <div>Max Queue: <strong className="text-amber-300">{stats.maxQ}</strong></div>
            <div>Step: <strong>{stepMs.toFixed(1)} ms</strong></div>
            <div>FPS: <strong className="text-emerald-400">{fps}</strong></div>
          </div>
        </div>

        {network && (
          <InspectionPanel
            network={network}
            snapshot={currSnap}
            selection={selection}
            incidents={incidents}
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
    </div>
  );
}
