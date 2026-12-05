import { useEffect, useMemo, useRef, useState } from "react";
import { useFrame, ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import type { VehicleState } from "../types/contracts";
import { telemetryStore } from "../simulation/telemetryStore";
import { createVehicleGeometries } from "./lowPolyModels";
import { loadAllVehicleGlbs, type GlbVehicleModelKey } from "./glbPackLoader";
import { headingDegToThreeYaw } from "./coord";

interface InstancedVehiclesProps {
  selectedVehicleId: string | null;
  showEmergencyHighlight: boolean;
  allowPick?: boolean;
  onSelectVehicle: (vehicleId: string) => void;
}

const NOOP_RAYCAST = () => {};

type RenderSlot = GlbVehicleModelKey | "police" | "ambulance";

const RENDER_SLOTS: RenderSlot[] = [
  "sedan",
  "hatchback",
  "suv",
  "taxi",
  "sports_car",
  "van",
  "bus",
  "delivery_truck",
  "police",
  "ambulance",
];

const CAR_VARIANTS: GlbVehicleModelKey[] = ["sedan", "hatchback", "suv", "taxi", "sports_car"];
const LORRY_VARIANTS: GlbVehicleModelKey[] = ["delivery_truck", "van"];
const MAX_PER_SLOT = 350;

function hashIndex(id: string): number {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) | 0;
  return Math.abs(h);
}

function slotForVehicle(v: VehicleState): RenderSlot {
  if (v.vehicle_class === "police") return "police";
  if (v.vehicle_class === "ambulance") return "ambulance";
  if (v.vehicle_class === "bus") return "bus";
  if (v.vehicle_class === "lorry") return LORRY_VARIANTS[hashIndex(v.vehicle_id) % LORRY_VARIANTS.length];
  return CAR_VARIANTS[hashIndex(v.vehicle_id) % CAR_VARIANTS.length];
}

function lerpAngle(a: number, b: number, t: number): number {
  let diff = ((b - a + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return a + diff * t;
}

const _dummy = new THREE.Object3D();
const _color = new THREE.Color();
const _prevMap = new Map<string, VehicleState>();
const _grouped: Record<RenderSlot, VehicleState[]> = {
  sedan: [],
  hatchback: [],
  suv: [],
  taxi: [],
  sports_car: [],
  van: [],
  bus: [],
  delivery_truck: [],
  police: [],
  ambulance: [],
};

export function InstancedVehicles({
  selectedVehicleId,
  showEmergencyHighlight,
  allowPick = true,
  onSelectVehicle,
}: InstancedVehiclesProps) {
  const meshRefs = useRef<Record<RenderSlot, THREE.InstancedMesh | null>>({
    sedan: null,
    hatchback: null,
    suv: null,
    taxi: null,
    sports_car: null,
    van: null,
    bus: null,
    delivery_truck: null,
    police: null,
    ambulance: null,
  });
  const selRingRef = useRef<THREE.Mesh>(null);
  const idLookupRef = useRef<Record<RenderSlot, string[]>>({
    sedan: [],
    hatchback: [],
    suv: [],
    taxi: [],
    sports_car: [],
    van: [],
    bus: [],
    delivery_truck: [],
    police: [],
    ambulance: [],
  });
  const lastProcessedSeqRef = useRef<number>(-1);

  const fallbackGeos = useMemo(() => createVehicleGeometries(), []);
  const [glbGeos, setGlbGeos] = useState<Record<GlbVehicleModelKey, THREE.BufferGeometry> | null>(null);
  const sharedSelGeo = useMemo(() => new THREE.RingGeometry(3.2, 4.6, 24), []);

  useEffect(() => {
    let active = true;
    loadAllVehicleGlbs()
      .then((geos) => {
        if (active) setGlbGeos(geos);
      })
      .catch(() => {
        // Keep procedural fallback if GLBs fail to load
      });
    return () => {
      active = false;
    };
  }, []);

  const slotGeometries = useMemo<Record<RenderSlot, THREE.BufferGeometry>>(() => {
    if (!glbGeos) {
      return {
        sedan: fallbackGeos.car,
        hatchback: fallbackGeos.car,
        suv: fallbackGeos.car,
        taxi: fallbackGeos.car,
        sports_car: fallbackGeos.car,
        van: fallbackGeos.lorry,
        bus: fallbackGeos.bus,
        delivery_truck: fallbackGeos.lorry,
        police: fallbackGeos.police,
        ambulance: fallbackGeos.ambulance,
      };
    }
    return {
      ...glbGeos,
      police: fallbackGeos.police,
      ambulance: fallbackGeos.ambulance,
    };
  }, [fallbackGeos, glbGeos]);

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
      for (const slot of RENDER_SLOTS) {
        _grouped[slot].length = 0;
        idLookupRef.current[slot].length = 0;
      }
      for (let i = 0; i < currSnap.vehicles.length; i++) {
        const v = currSnap.vehicles[i];
        const slot = slotForVehicle(v);
        const arr = _grouped[slot];
        if (arr.length < MAX_PER_SLOT) {
          arr.push(v);
          idLookupRef.current[slot].push(v.vehicle_id);
        }
      }
    }

    const elapsed = performance.now() - telemetryStore.lastUpdateMs;
    const alpha = Math.max(0, Math.min(1, elapsed / 170));
    let selectedX = 0;
    let selectedZ = 0;
    let hasSelected = false;

    for (const slot of RENDER_SLOTS) {
      const mesh = meshRefs.current[slot];
      if (!mesh) continue;
      const list = _grouped[slot];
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
        } else if (slot === "police") {
          _color.set(showEmergencyHighlight ? "#ffffff" : "#e2e8f0");
        } else if (slot === "ambulance") {
          _color.set(showEmergencyHighlight ? "#ffffff" : "#f1f5f9");
        } else {
          // Preserve baked .glb vertex colors directly
          _color.set("#ffffff");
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

  const handleClick = (slot: RenderSlot) => (e: ThreeEvent<MouseEvent> & { instanceId?: number }) => {
    e.stopPropagation();
    if (e.instanceId === undefined) return;
    const vid = idLookupRef.current[slot][e.instanceId];
    if (vid) onSelectVehicle(vid);
  };

  return (
    <group>
      {RENDER_SLOTS.map((slot) => (
        <instancedMesh
          key={slot}
          ref={(el) => {
            meshRefs.current[slot] = el;
          }}
          geometry={slotGeometries[slot]}
          args={[slotGeometries[slot], undefined, MAX_PER_SLOT]}
          frustumCulled={false}
          castShadow
          raycast={allowPick ? undefined : NOOP_RAYCAST}
          onClick={allowPick ? handleClick(slot) : undefined}
        >
          <meshStandardMaterial vertexColors roughness={0.42} metalness={0.18} />
        </instancedMesh>
      ))}

      <mesh ref={selRingRef} geometry={sharedSelGeo} visible={false} rotation={[-Math.PI / 2, 0, 0]}>
        <meshBasicMaterial color="#22d3ee" />
      </mesh>
    </group>
  );
}
