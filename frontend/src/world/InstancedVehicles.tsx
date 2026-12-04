import { useMemo, useRef } from "react";
import { useFrame, ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import type { TrafficSnapshot, VehicleClass, VehicleState } from "../types/contracts";
import { headingDegToThreeYaw, toThreePos } from "./coord";

interface InstancedVehiclesProps {
  prevSnapshot: TrafficSnapshot | null;
  currSnapshot: TrafficSnapshot | null;
  lastUpdateMs: number;
  selectedVehicleId: string | null;
  onSelectVehicle: (vehicleId: string) => void;
}

const MAX_PER_CLASS = 350;

const CLASS_META: Record<
  VehicleClass,
  { dims: [number, number, number]; color: string; incidentColor: string }
> = {
  car: { dims: [1.9, 1.45, 4.3], color: "#38bdf8", incidentColor: "#ef4444" },
  bus: { dims: [2.5, 3.0, 10.6], color: "#f59e0b", incidentColor: "#ef4444" },
  lorry: { dims: [2.5, 3.2, 9.2], color: "#a8a29e", incidentColor: "#ef4444" },
  police: { dims: [2.0, 1.55, 4.6], color: "#2563eb", incidentColor: "#ef4444" },
  ambulance: { dims: [2.15, 2.3, 5.4], color: "#f8fafc", incidentColor: "#ef4444" },
};

const CLASSES: VehicleClass[] = ["car", "bus", "lorry", "police", "ambulance"];

function lerpAngle(a: number, b: number, t: number): number {
  let diff = ((b - a + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return a + diff * t;
}

export function InstancedVehicles({
  prevSnapshot,
  currSnapshot,
  lastUpdateMs,
  selectedVehicleId,
  onSelectVehicle,
}: InstancedVehiclesProps) {
  const meshRefs = useRef<Record<VehicleClass, THREE.InstancedMesh | null>>({
    car: null,
    bus: null,
    lorry: null,
    police: null,
    ambulance: null,
  });
  const selRingRef = useRef<THREE.Mesh>(null);
  const idLookupRef = useRef<Record<VehicleClass, string[]>>({
    car: [],
    bus: [],
    lorry: [],
    police: [],
    ambulance: [],
  });

  const prevMap = useMemo(() => {
    const m = new Map<string, VehicleState>();
    if (prevSnapshot) {
      for (const v of prevSnapshot.vehicles) m.set(v.vehicle_id, v);
    }
    return m;
  }, [prevSnapshot]);

  const groupedCurr = useMemo(() => {
    const g: Record<VehicleClass, VehicleState[]> = {
      car: [],
      bus: [],
      lorry: [],
      police: [],
      ambulance: [],
    };
    if (currSnapshot) {
      for (const v of currSnapshot.vehicles) {
        if (g[v.vehicle_class].length < MAX_PER_CLASS) {
          g[v.vehicle_class].push(v);
        }
      }
    }
    for (const c of CLASSES) {
      idLookupRef.current[c] = g[c].map((v) => v.vehicle_id);
    }
    return g;
  }, [currSnapshot]);

  const dummy = useMemo(() => new THREE.Object3D(), []);
  const colorObj = useMemo(() => new THREE.Color(), []);

  useFrame(() => {
    const elapsed = performance.now() - lastUpdateMs;
    const alpha = Math.max(0, Math.min(1, elapsed / 160));
    let selectedPos: [number, number, number] | null = null;

    for (const cls of CLASSES) {
      const mesh = meshRefs.current[cls];
      if (!mesh) continue;
      const list = groupedCurr[cls];
      const meta = CLASS_META[cls];
      mesh.count = list.length;

      for (let i = 0; i < list.length; i++) {
        const v = list[i];
        const pv = prevMap.get(v.vehicle_id);
        const currP = toThreePos(v.position, meta.dims[1] * 0.5 + 0.08);
        const currYaw = headingDegToThreeYaw(v.heading_deg);

        let px = currP[0];
        let py = currP[1];
        let pz = currP[2];
        let yaw = currYaw;

        if (pv) {
          const prevP = toThreePos(pv.position, meta.dims[1] * 0.5 + 0.08);
          const prevYaw = headingDegToThreeYaw(pv.heading_deg);
          px = prevP[0] + (currP[0] - prevP[0]) * alpha;
          pz = prevP[2] + (currP[2] - prevP[2]) * alpha;
          yaw = lerpAngle(prevYaw, currYaw, alpha);
        }

        dummy.position.set(px, py, pz);
        dummy.rotation.set(0, yaw, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);

        if (v.state === "stopped_incident") {
          colorObj.set(meta.incidentColor);
        } else if (v.vehicle_id === selectedVehicleId) {
          colorObj.set("#22d3ee");
        } else {
          colorObj.set(meta.color);
        }
        mesh.setColorAt(i, colorObj);

        if (v.vehicle_id === selectedVehicleId) {
          selectedPos = [px, 0.25, pz];
        }
      }

      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }

    if (selRingRef.current) {
      if (selectedPos) {
        selRingRef.current.visible = true;
        selRingRef.current.position.set(selectedPos[0], selectedPos[1], selectedPos[2]);
      } else {
        selRingRef.current.visible = false;
      }
    }
  });

  const handleClick = (cls: VehicleClass) => (e: ThreeEvent<MouseEvent> & { instanceId?: number }) => {
    e.stopPropagation();
    if (e.instanceId === undefined) return;
    const vid = idLookupRef.current[cls][e.instanceId];
    if (vid) onSelectVehicle(vid);
  };

  return (
    <group>
      {CLASSES.map((cls) => {
        const [w, h, l] = CLASS_META[cls].dims;
        return (
          <instancedMesh
            key={cls}
            ref={(el) => {
              meshRefs.current[cls] = el;
            }}
            args={[undefined, undefined, MAX_PER_CLASS]}
            frustumCulled={false}
            castShadow
            onClick={handleClick(cls)}
          >
            <boxGeometry args={[w, h, l]} />
            <meshStandardMaterial roughness={0.35} metalness={0.25} />
          </instancedMesh>
        );
      })}

      <mesh ref={selRingRef} visible={false} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[3.2, 4.4, 24]} />
        <meshBasicMaterial color="#22d3ee" />
      </mesh>
    </group>
  );
}
