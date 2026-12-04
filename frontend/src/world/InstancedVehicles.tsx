import { useMemo, useRef } from "react";
import { useFrame, ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import type { VehicleClass, VehicleState } from "../types/contracts";
import { telemetryStore } from "../simulation/telemetryStore";
import { createVehicleGeometries } from "./lowPolyModels";
import { headingDegToThreeYaw } from "./coord";

interface InstancedVehiclesProps {
  selectedVehicleId: string | null;
  showEmergencyHighlight: boolean;
  onSelectVehicle: (vehicleId: string) => void;
}

const MAX_PER_CLASS = 400;
const CAR_PALETTE = ["#f43f5e", "#22c55e", "#3b82f6", "#f8fafc", "#64748b", "#fb923c", "#06b6d4"];

function hashColor(id: string): string {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) | 0;
  return CAR_PALETTE[Math.abs(h) % CAR_PALETTE.length];
}

const CLASSES: VehicleClass[] = ["car", "bus", "lorry", "police", "ambulance"];

function lerpAngle(a: number, b: number, t: number): number {
  let diff = ((b - a + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return a + diff * t;
}

const _dummy = new THREE.Object3D();
const _color = new THREE.Color();
const _prevMap = new Map<string, VehicleState>();
const _grouped: Record<VehicleClass, VehicleState[]> = {
  car: [],
  bus: [],
  lorry: [],
  police: [],
  ambulance: [],
};

export function InstancedVehicles({
  selectedVehicleId,
  showEmergencyHighlight,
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
  const lastProcessedSeqRef = useRef<number>(-1);

  const vehicleGeos = useMemo(() => createVehicleGeometries(), []);
  const sharedSelGeo = useMemo(() => new THREE.RingGeometry(3.2, 4.6, 24), []);

  useFrame(({ gl }) => {
    const currSnap = telemetryStore.currSnapshot;
    const prevSnap = telemetryStore.prevSnapshot;
    if (!currSnap) return;

    if (currSnap.sequence !== lastProcessedSeqRef.current) {
      lastProcessedSeqRef.current = currSnap.sequence;
      _prevMap.clear();
      if (prevSnap) {
        for (let i = 0; i < prevSnap.vehicles.length; i++) {
          _prevMap.set(prevSnap.vehicles[i].vehicle_id, prevSnap.vehicles[i]);
        }
      }
      for (const c of CLASSES) {
        _grouped[c].length = 0;
        idLookupRef.current[c].length = 0;
      }
      for (let i = 0; i < currSnap.vehicles.length; i++) {
        const v = currSnap.vehicles[i];
        const arr = _grouped[v.vehicle_class];
        if (arr.length < MAX_PER_CLASS) {
          arr.push(v);
          idLookupRef.current[v.vehicle_class].push(v.vehicle_id);
        }
      }
    }

    const elapsed = performance.now() - telemetryStore.lastUpdateMs;
    const alpha = Math.max(0, Math.min(1, elapsed / 170));
    let selectedX = 0;
    let selectedZ = 0;
    let hasSelected = false;

    for (const cls of CLASSES) {
      const mesh = meshRefs.current[cls];
      if (!mesh) continue;
      const list = _grouped[cls];
      mesh.count = list.length;

      for (let i = 0; i < list.length; i++) {
        const v = list[i];
        const pv = _prevMap.get(v.vehicle_id);
        const cx = v.position.x_m;
        const cz = -v.position.y_m;
        const currYaw = headingDegToThreeYaw(v.heading_deg);

        let px = cx;
        let pz = cz;
        let yaw = currYaw;

        if (pv) {
          const prevYaw = headingDegToThreeYaw(pv.heading_deg);
          px = pv.position.x_m + (cx - pv.position.x_m) * alpha;
          pz = -pv.position.y_m + (cz + pv.position.y_m) * alpha;
          yaw = lerpAngle(prevYaw, currYaw, alpha);
        }

        _dummy.position.set(px, 0.12, pz);
        _dummy.rotation.set(0, yaw, 0);
        _dummy.scale.set(1, 1, 1);
        _dummy.updateMatrix();
        mesh.setMatrixAt(i, _dummy.matrix);

        if (v.state === "stopped_incident") {
          _color.set("#ef4444");
        } else if (v.vehicle_id === selectedVehicleId) {
          _color.set("#67e8f9");
        } else if (cls === "car") {
          _color.set(hashColor(v.vehicle_id));
        } else if (cls === "bus") {
          _color.set("#fbbf24");
        } else if (cls === "lorry") {
          _color.set(i % 2 === 0 ? "#e2e8f0" : "#93c5fd");
        } else if (cls === "police") {
          _color.set(showEmergencyHighlight ? "#ffffff" : "#e2e8f0");
        } else {
          _color.set(showEmergencyHighlight ? "#ffffff" : "#f1f5f9");
        }
        mesh.setColorAt(i, _color);

        if (v.vehicle_id === selectedVehicleId) {
          selectedX = px;
          selectedZ = pz;
          hasSelected = true;
        }
      }

      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
      if (!mesh.boundingSphere || mesh.boundingSphere.radius < 1200) {
        mesh.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0, 0), 1400);
      }
    }

    if (selRingRef.current) {
      selRingRef.current.visible = hasSelected;
      if (hasSelected) {
        selRingRef.current.position.set(selectedX, 0.25, selectedZ);
      }
    }

    telemetryStore.updateRenderPerf({
      drawCalls: gl.info.render.calls,
      geometries: gl.info.memory.geometries,
    });
  });

  const handleClick = (cls: VehicleClass) => (e: ThreeEvent<MouseEvent> & { instanceId?: number }) => {
    e.stopPropagation();
    if (e.instanceId === undefined) return;
    const vid = idLookupRef.current[cls][e.instanceId];
    if (vid) onSelectVehicle(vid);
  };

  return (
    <group>
      {CLASSES.map((cls) => (
        <instancedMesh
          key={cls}
          ref={(el) => {
            meshRefs.current[cls] = el;
          }}
          geometry={vehicleGeos[cls]}
          args={[vehicleGeos[cls], undefined, MAX_PER_CLASS]}
          frustumCulled={false}
          castShadow
          onClick={handleClick(cls)}
        >
          <meshStandardMaterial vertexColors roughness={0.35} metalness={0.2} />
        </instancedMesh>
      ))}

      <mesh ref={selRingRef} geometry={sharedSelGeo} visible={false} rotation={[-Math.PI / 2, 0, 0]}>
        <meshBasicMaterial color="#22d3ee" />
      </mesh>
    </group>
  );
}
