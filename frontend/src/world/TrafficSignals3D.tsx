import { useMemo } from "react";
import type { JunctionState, NetworkDefinition, SignalState } from "../types/contracts";
import { toThreePos } from "./coord";

interface TrafficSignals3DProps {
  network: NetworkDefinition;
  junctionStates: JunctionState[];
  signalStates: SignalState[];
  selectedJunctionId: string | null;
  onSelectJunction: (junctionId: string) => void;
}

export function TrafficSignals3D({
  network,
  junctionStates,
  signalStates,
  selectedJunctionId,
  onSelectJunction,
}: TrafficSignals3DProps) {
  const managedJunctions = useMemo(
    () => network.junctions.filter((j) => j.is_managed || j.has_signal),
    [network]
  );

  const jStateMap = useMemo(() => {
    const m = new Map<string, JunctionState>();
    for (const js of junctionStates) m.set(js.junction_id, js);
    return m;
  }, [junctionStates]);

  const sStateMap = useMemo(() => {
    const m = new Map<string, SignalState>();
    for (const ss of signalStates) m.set(ss.junction_id, ss);
    return m;
  }, [signalStates]);

  return (
    <group>
      {managedJunctions.map((j) => {
        const pos = toThreePos(j.position, 0);
        const js = jStateMap.get(j.junction_id);
        const ss = sStateMap.get(j.junction_id);
        const phase = js?.active_phase_id ?? "";
        const stateStr = ss?.state_string ?? "r";
        const isSelected = selectedJunctionId === j.junction_id;

        let beaconColor = "#22c55e";
        if (phase.includes("yellow") || stateStr.includes("y")) beaconColor = "#f59e0b";
        else if (phase.includes("all_red") || !/[gG]/.test(stateStr)) beaconColor = "#ef4444";

        return (
          <group
            key={j.junction_id}
            position={pos}
            onClick={(e) => {
              e.stopPropagation();
              onSelectJunction(j.junction_id);
            }}
          >
            {/* Junction selection/status ring */}
            <mesh position={[0, 0.14, 0]} rotation={[-Math.PI / 2, 0, 0]}>
              <ringGeometry args={[14.5, isSelected ? 18.5 : 16.2, 32]} />
              <meshBasicMaterial
                color={isSelected ? "#38bdf8" : beaconColor}
                transparent
                opacity={isSelected ? 0.9 : 0.45}
              />
            </mesh>

            {/* Signal Mast */}
            <mesh position={[11, 5.5, 11]} castShadow>
              <cylinderGeometry args={[0.35, 0.45, 11, 8]} />
              <meshStandardMaterial color="#475569" metalness={0.6} roughness={0.4} />
            </mesh>

            {/* Signal Head Housing */}
            <mesh position={[11, 11.2, 11]} castShadow>
              <boxGeometry args={[2.2, 2.2, 2.2]} />
              <meshStandardMaterial color="#0f172a" roughness={0.5} />
            </mesh>

            {/* Emissive Phase Beacon */}
            <mesh position={[11, 13.0, 11]}>
              <sphereGeometry args={[1.35, 12, 12]} />
              <meshStandardMaterial
                color={beaconColor}
                emissive={beaconColor}
                emissiveIntensity={1.8}
                roughness={0.2}
              />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}
