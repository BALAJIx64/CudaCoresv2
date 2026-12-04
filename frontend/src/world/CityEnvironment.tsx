import { memo, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { NetworkDefinition } from "../types/contracts";
import { createBuildingGeometries, type BuildingArchetype } from "./lowPolyModels";

export type GraphicsQuality = "low" | "medium" | "high";

interface CityEnvironmentProps {
  network: NetworkDefinition;
  quality: GraphicsQuality;
}

function createGrassTexture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "#5ea348";
    ctx.fillRect(0, 0, 128, 128);
    ctx.fillStyle = "#559941";
    ctx.fillRect(0, 0, 64, 64);
    ctx.fillRect(64, 64, 64, 64);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(90, 90);
  return tex;
}

function pointToSegmentDistSq(
  px: number,
  py: number,
  ax: number,
  ay: number,
  bx: number,
  by: number
): number {
  const vx = bx - ax;
  const vy = by - ay;
  const wx = px - ax;
  const wy = py - ay;
  const lenSq = vx * vx + vy * vy;
  if (lenSq < 1e-6) return wx * wx + wy * wy;
  const t = Math.max(0, Math.min(1, (wx * vx + wy * vy) / lenSq));
  const cx = ax + t * vx;
  const cy = ay + t * vy;
  const dx = px - cx;
  const dy = py - cy;
  return dx * dx + dy * dy;
}

function mulberry32(seed: number) {
  let a = seed;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

interface PlacedBuilding {
  x: number;
  z: number;
  sx: number;
  sy: number;
  sz: number;
  rotY: number;
  color: string;
}

const ARCHETYPES: BuildingArchetype[] = [
  "house",
  "townhouse",
  "apartment",
  "shop",
  "mall",
  "office",
  "factory",
];

export const CityEnvironment = memo(function CityEnvironment({ network, quality }: CityEnvironmentProps) {
  const shadows = quality !== "low";
  const shadowSize = quality === "high" ? 2048 : 1024;
  const vegRatio = quality === "low" ? 0.45 : quality === "medium" ? 0.75 : 1.0;

  const meshRefs = useRef<Record<BuildingArchetype, THREE.InstancedMesh | null>>({
    house: null,
    townhouse: null,
    apartment: null,
    shop: null,
    mall: null,
    office: null,
    factory: null,
  });
  const plotsRef = useRef<THREE.InstancedMesh>(null);
  const trunksRef = useRef<THREE.InstancedMesh>(null);
  const canopiesRef = useRef<THREE.InstancedMesh>(null);
  const pinesRef = useRef<THREE.InstancedMesh>(null);
  const rocksRef = useRef<THREE.InstancedMesh>(null);
  const lampsRef = useRef<THREE.InstancedMesh>(null);

  const grassTex = useMemo(() => createGrassTexture(), []);
  const buildingGeos = useMemo(() => createBuildingGeometries(), []);

  const { byArchetype, trees, pines, rocks, lamps } = useMemo(() => {
    const rng = mulberry32(2026);
    const segments: [number, number, number, number][] = [];
    for (const r of network.roads) {
      for (const l of r.lanes) {
        for (let i = 0; i < l.geometry.length - 1; i++) {
          const a = l.geometry[i];
          const b = l.geometry[i + 1];
          segments.push([a.x_m, a.y_m, b.x_m, b.y_m]);
        }
      }
    }

    const isClearOfRoads = (x: number, y: number, minDist: number) => {
      const minSq = minDist * minDist;
      for (const [ax, ay, bx, by] of segments) {
        if (pointToSegmentDistSq(x, y, ax, ay, bx, by) < minSq) return false;
      }
      if (Math.hypot(x - -60, y - 240) < 90) return false;
      if (Math.hypot(x - -500, y - -220) < 80) return false;
      if (Math.hypot(x - 440, y - 460) < 62) return false;
      if (Math.hypot(x - -450, y - 150) < 55) return false;
      if (Math.hypot(x - 130, y - -120) < 46) return false;
      return true;
    };

    const grouped: Record<BuildingArchetype, PlacedBuilding[]> = {
      house: [],
      townhouse: [],
      apartment: [],
      shop: [],
      mall: [],
      office: [],
      factory: [],
    };

    for (let gx = -640; gx <= 640; gx += 52) {
      for (let gy = -640; gy <= 640; gy += 52) {
        const x = gx + (rng() - 0.5) * 14;
        const y = gy + (rng() - 0.5) * 14;
        if (!isClearOfRoads(x, y, 27)) continue;
        if (rng() < 0.16) continue;

        const rotY = Math.floor(rng() * 4) * (Math.PI / 2);
        const distCenter = Math.hypot(x, y);

        if (distCenter < 250) {
          // Commercial Core: Office towers, Shopping complexes, Shops
          const r = rng();
          if (r < 0.36) {
            grouped.office.push({
              x,
              z: -y,
              sx: 18 + rng() * 8,
              sy: 16 + rng() * 14,
              sz: 18 + rng() * 8,
              rotY,
              color: rng() > 0.5 ? "#7dd3fc" : "#a5f3fc",
            });
          } else if (r < 0.68) {
            grouped.mall.push({
              x,
              z: -y,
              sx: 24 + rng() * 10,
              sy: 16 + rng() * 8,
              sz: 22 + rng() * 8,
              rotY,
              color: rng() > 0.5 ? "#fde047" : "#fbcfe8",
            });
          } else {
            grouped.shop.push({
              x,
              z: -y,
              sx: 16 + rng() * 6,
              sy: 14 + rng() * 6,
              sz: 16 + rng() * 6,
              rotY,
              color: rng() > 0.5 ? "#fed7aa" : "#c4b5fd",
            });
          }
        } else if (x > 160 && y < -140) {
          // SE Industrial District: Warehouses & Factories
          grouped.factory.push({
            x,
            z: -y,
            sx: 26 + rng() * 12,
            sy: 16 + rng() * 8,
            sz: 20 + rng() * 10,
            rotY,
            color: rng() > 0.5 ? "#cbd5e1" : "#fed7aa",
          });
        } else if (x > 150 && Math.abs(y) <= 180) {
          // East Market Commercial District
          const arch = rng() < 0.5 ? "shop" : "apartment";
          grouped[arch].push({
            x,
            z: -y,
            sx: 17 + rng() * 7,
            sy: 14 + rng() * 8,
            sz: 16 + rng() * 6,
            rotY,
            color: rng() > 0.5 ? "#bae6fd" : "#fde68a",
          });
        } else {
          // Residential & Civic Districts (NW, SW, North)
          const r = rng();
          if (r < 0.45) {
            grouped.house.push({
              x,
              z: -y,
              sx: 13 + rng() * 5,
              sy: 10 + rng() * 3,
              sz: 13 + rng() * 5,
              rotY,
              color: rng() < 0.33 ? "#fef3c7" : rng() < 0.66 ? "#fecdd3" : "#bbf7d0",
            });
          } else if (r < 0.75) {
            grouped.townhouse.push({
              x,
              z: -y,
              sx: 16 + rng() * 6,
              sy: 12 + rng() * 4,
              sz: 14 + rng() * 4,
              rotY,
              color: rng() > 0.5 ? "#fde68a" : "#e2e8f0",
            });
          } else {
            grouped.apartment.push({
              x,
              z: -y,
              sx: 18 + rng() * 6,
              sy: 14 + rng() * 7,
              sz: 16 + rng() * 6,
              rotY,
              color: rng() > 0.5 ? "#e0f2fe" : "#fce7f3",
            });
          }
        }
      }
    }

    const tList: { x: number; z: number; scale: number }[] = [];
    const pList: { x: number; z: number; scale: number }[] = [];
    const rList: { x: number; z: number; scale: number }[] = [];

    for (let i = 0; i < 24; i++) {
      const ang = rng() * Math.PI * 2;
      const rad = 16 + rng() * 25;
      const item = { x: -60 + Math.cos(ang) * rad, z: -(240 + Math.sin(ang) * rad), scale: 0.9 + rng() * 0.5 };
      if (i % 2 === 0) tList.push(item);
      else pList.push(item);
    }
    for (let i = 0; i < 45; i++) {
      const ang = rng() * Math.PI * 2;
      const rad = rng() * 60;
      const item = { x: -500 + Math.cos(ang) * rad, z: -(-220 + Math.sin(ang) * rad), scale: 0.9 + rng() * 0.6 };
      if (i % 2 === 0) tList.push(item);
      else pList.push(item);
    }
    for (let i = 0; i < 120; i++) {
      const x = (rng() - 0.5) * 1300;
      const y = (rng() - 0.5) * 1300;
      if (isClearOfRoads(x, y, 16)) {
        const item = { x, z: -y, scale: 0.8 + rng() * 0.55 };
        if (i % 3 === 0) pList.push(item);
        else tList.push(item);
      }
    }
    for (let i = 0; i < 28; i++) {
      const x = (rng() - 0.5) * 1200;
      const y = (rng() - 0.5) * 1200;
      if (isClearOfRoads(x, y, 20)) {
        rList.push({ x, z: -y, scale: 1.5 + rng() * 1.4 });
      }
    }

    const lampList: { x: number; z: number }[] = [];
    for (const r of network.roads) {
      if (r.lane_count < 2) continue;
      const pts = r.lanes[0].geometry;
      if (pts.length >= 2) {
        const mid = pts[Math.floor(pts.length / 2)];
        lampList.push({ x: mid.x_m + 3.2, z: -mid.y_m + 3.2 });
      }
    }

    return { byArchetype: grouped, trees: tList, pines: pList, rocks: rList, lamps: lampList };
  }, [network]);

  const allFlatBuildings = useMemo(() => {
    const arr: PlacedBuilding[] = [];
    for (const k of ARCHETYPES) arr.push(...byArchetype[k]);
    return arr;
  }, [byArchetype]);

  useEffect(() => {
    const dummy = new THREE.Object3D();
    const col = new THREE.Color();

    for (const arch of ARCHETYPES) {
      const mesh = meshRefs.current[arch];
      const list = byArchetype[arch];
      if (!mesh) continue;
      mesh.count = list.length;
      for (let i = 0; i < list.length; i++) {
        const b = list[i];
        dummy.position.set(b.x, 0.08, b.z);
        dummy.rotation.set(0, b.rotY, 0);
        dummy.scale.set(b.sx, b.sy, b.sz);
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);
        col.set(b.color);
        mesh.setColorAt(i, col);
      }
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    }

    const plots = plotsRef.current;
    if (plots) {
      plots.count = allFlatBuildings.length;
      for (let i = 0; i < allFlatBuildings.length; i++) {
        const b = allFlatBuildings[i];
        dummy.position.set(b.x, 0.05, b.z);
        dummy.rotation.set(0, b.rotY, 0);
        dummy.scale.set(b.sx * 1.28, 0.1, b.sz * 1.28);
        dummy.updateMatrix();
        plots.setMatrixAt(i, dummy.matrix);
      }
      plots.instanceMatrix.needsUpdate = true;
    }
  }, [byArchetype, allFlatBuildings]);

  const activeTreeCount = Math.floor(trees.length * vegRatio);
  const activePineCount = Math.floor(pines.length * vegRatio);

  useEffect(() => {
    const trunks = trunksRef.current;
    const canopies = canopiesRef.current;
    const pinesMesh = pinesRef.current;
    const rocksMesh = rocksRef.current;
    const lampsMesh = lampsRef.current;
    const dummy = new THREE.Object3D();

    if (trunks && canopies) {
      trunks.count = activeTreeCount;
      canopies.count = activeTreeCount;
      for (let i = 0; i < activeTreeCount; i++) {
        const t = trees[i];
        dummy.position.set(t.x, 1.8 * t.scale, t.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(t.scale, t.scale, t.scale);
        dummy.updateMatrix();
        trunks.setMatrixAt(i, dummy.matrix);

        dummy.position.set(t.x, 4.9 * t.scale, t.z);
        dummy.scale.set(t.scale, t.scale * 1.15, t.scale);
        dummy.updateMatrix();
        canopies.setMatrixAt(i, dummy.matrix);
      }
      trunks.instanceMatrix.needsUpdate = true;
      canopies.instanceMatrix.needsUpdate = true;
    }

    if (pinesMesh) {
      pinesMesh.count = activePineCount;
      for (let i = 0; i < activePineCount; i++) {
        const p = pines[i];
        dummy.position.set(p.x, 5.2 * p.scale, p.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(p.scale, p.scale * 1.4, p.scale);
        dummy.updateMatrix();
        pinesMesh.setMatrixAt(i, dummy.matrix);
      }
      pinesMesh.instanceMatrix.needsUpdate = true;
    }

    if (rocksMesh) {
      rocksMesh.count = quality === "low" ? 0 : rocks.length;
      rocks.forEach((r, i) => {
        dummy.position.set(r.x, 0.7 * r.scale, r.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(r.scale * 1.3, r.scale * 0.75, r.scale);
        dummy.updateMatrix();
        rocksMesh.setMatrixAt(i, dummy.matrix);
      });
      rocksMesh.instanceMatrix.needsUpdate = true;
    }

    if (lampsMesh) {
      lampsMesh.count = quality === "low" ? 0 : lamps.length;
      lamps.forEach((l, i) => {
        dummy.position.set(l.x, 4.0, l.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        lampsMesh.setMatrixAt(i, dummy.matrix);
      });
      lampsMesh.instanceMatrix.needsUpdate = true;
    }
  }, [trees, pines, rocks, lamps, activeTreeCount, activePineCount, quality]);

  return (
    <group>
      <ambientLight intensity={0.85} color="#f8fafc" />
      <hemisphereLight args={["#bae6fd", "#4d7c0f", 0.65]} />
      <directionalLight
        position={[420, 620, 340]}
        intensity={1.65}
        color="#fffbeb"
        castShadow={shadows}
        shadow-mapSize-width={shadowSize}
        shadow-mapSize-height={shadowSize}
        shadow-camera-left={-780}
        shadow-camera-right={780}
        shadow-camera-top={780}
        shadow-camera-bottom={-780}
        shadow-camera-near={50}
        shadow-camera-far={1800}
      />

      {/* Stylized Grass-Checker District Terrain */}
      <mesh position={[0, -0.05, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[2400, 2400]} />
        <meshStandardMaterial map={grassTex} roughness={0.95} />
      </mesh>

      {/* SW Parkside Green with Walking Ring */}
      <group position={[-500, 0, 220]}>
        <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <circleGeometry args={[72, 36]} />
          <meshStandardMaterial color="#4ade80" roughness={0.95} />
        </mesh>
        <mesh position={[0, 0.04, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[32, 36, 36]} />
          <meshStandardMaterial color="#e2e8f0" roughness={0.9} />
        </mesh>
      </group>

      {/* Landmark 1: City General Hospital Campus (NE: x=440, y=460 -> z=-460) */}
      <group position={[440, 0, -460]}>
        <mesh position={[0, 0.25, 0]} receiveShadow>
          <boxGeometry args={[84, 0.5, 68]} />
          <meshStandardMaterial color="#d2dae4" roughness={0.9} />
        </mesh>
        {/* Main Hospital Tower + Dark Roof Parapet */}
        <mesh position={[0, 12, 0]} castShadow={shadows} receiveShadow>
          <boxGeometry args={[52, 24, 28]} />
          <meshStandardMaterial color="#f8fafc" roughness={0.4} />
        </mesh>
        <mesh position={[0, 24.4, 0]}>
          <boxGeometry args={[53.2, 1.0, 29.2]} />
          <meshStandardMaterial color="#475569" roughness={0.7} />
        </mesh>
        {/* Horizontal Glass Window Bands (3 Floors) */}
        {[6, 12, 18].map((wy) => (
          <mesh key={wy} position={[0, wy, 0]}>
            <boxGeometry args={[52.4, 2.4, 28.4]} />
            <meshStandardMaterial color="#7dd3fc" roughness={0.25} />
          </mesh>
        ))}
        {/* West & East Wing Pavilions + Trim + Windows */}
        <mesh position={[-14, 8, 19]} castShadow={shadows}>
          <boxGeometry args={[22, 16, 18]} />
          <meshStandardMaterial color="#e0f2fe" roughness={0.4} />
        </mesh>
        <mesh position={[-14, 16.3, 19]}>
          <boxGeometry args={[22.8, 0.8, 18.8]} />
          <meshStandardMaterial color="#0284c7" roughness={0.5} />
        </mesh>
        {[5.5, 11.5].map((wy) => (
          <mesh key={wy} position={[-14, wy, 19]}>
            <boxGeometry args={[22.4, 2.2, 18.4]} />
            <meshStandardMaterial color="#38bdf8" roughness={0.25} />
          </mesh>
        ))}
        <mesh position={[14, 8, 19]} castShadow={shadows}>
          <boxGeometry args={[22, 16, 18]} />
          <meshStandardMaterial color="#e0f2fe" roughness={0.4} />
        </mesh>
        <mesh position={[14, 16.3, 19]}>
          <boxGeometry args={[22.8, 0.8, 18.8]} />
          <meshStandardMaterial color="#0284c7" roughness={0.5} />
        </mesh>
        {[5.5, 11.5].map((wy) => (
          <mesh key={wy} position={[14, wy, 19]}>
            <boxGeometry args={[22.4, 2.2, 18.4]} />
            <meshStandardMaterial color="#38bdf8" roughness={0.25} />
          </mesh>
        ))}
        {/* Entrance Canopy & Red Cross Helipad */}
        <mesh position={[0, 4.2, 29.5]} castShadow={shadows}>
          <boxGeometry args={[18, 0.8, 6]} />
          <meshStandardMaterial color="#dc2626" roughness={0.45} />
        </mesh>
        <mesh position={[0, 25.0, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[10.5, 12.2, 24]} />
          <meshStandardMaterial color="#e2e8f0" roughness={0.6} />
        </mesh>
        <mesh position={[0, 25.05, 0]}>
          <boxGeometry args={[16, 0.4, 4.5]} />
          <meshStandardMaterial color="#ef4444" emissive="#ef4444" emissiveIntensity={0.6} />
        </mesh>
        <mesh position={[0, 25.05, 0]}>
          <boxGeometry args={[4.5, 0.4, 16]} />
          <meshStandardMaterial color="#ef4444" emissive="#ef4444" emissiveIntensity={0.6} />
        </mesh>
      </group>

      {/* Landmark 2: Central Police HQ (West: x=-450, y=150 -> z=-150) */}
      <group position={[-450, 0, -150]}>
        <mesh position={[0, 0.25, 0]} receiveShadow>
          <boxGeometry args={[72, 0.5, 56]} />
          <meshStandardMaterial color="#d2dae4" roughness={0.9} />
        </mesh>
        {/* Main Blue Command Building + Parapet + Window Strips */}
        <mesh position={[0, 10, 0]} castShadow={shadows} receiveShadow>
          <boxGeometry args={[44, 20, 26]} />
          <meshStandardMaterial color="#1d4ed8" roughness={0.45} />
        </mesh>
        <mesh position={[0, 20.4, 0]}>
          <boxGeometry args={[45.2, 1.0, 27.2]} />
          <meshStandardMaterial color="#1e293b" roughness={0.6} />
        </mesh>
        {[5.5, 11.5, 16.5].map((wy) => (
          <mesh key={wy} position={[0, wy, 0]}>
            <boxGeometry args={[44.4, 2.2, 26.4]} />
            <meshStandardMaterial color="#93c5fd" roughness={0.25} />
          </mesh>
        ))}
        {/* Front Precinct Lobby + Awning + Door */}
        <mesh position={[0, 5, 16]} castShadow={shadows}>
          <boxGeometry args={[24, 10, 10]} />
          <meshStandardMaterial color="#e2e8f0" roughness={0.5} />
        </mesh>
        <mesh position={[0, 10.2, 16]}>
          <boxGeometry args={[24.8, 0.8, 10.8]} />
          <meshStandardMaterial color="#1e40af" roughness={0.5} />
        </mesh>
        <mesh position={[0, 3.2, 21.1]}>
          <boxGeometry args={[8, 5.5, 0.4]} />
          <meshStandardMaterial color="#0f172a" roughness={0.35} />
        </mesh>
        {/* Beacon Mast & Glowing Police Dome */}
        <mesh position={[0, 21.8, 0]}>
          <cylinderGeometry args={[0.8, 1.2, 2.0, 8]} />
          <meshStandardMaterial color="#cbd5e1" roughness={0.5} />
        </mesh>
        <mesh position={[0, 23.6, 0]}>
          <sphereGeometry args={[2.6, 12, 12]} />
          <meshStandardMaterial color="#38bdf8" emissive="#38bdf8" emissiveIntensity={1.5} />
        </mesh>
      </group>

      {/* Landmark 3: Commercial Fuel & Service Plaza (x=130, y=-120 -> z=120) */}
      <group position={[130, 0, 120]}>
        <mesh position={[0, 0.25, 0]} receiveShadow>
          <boxGeometry args={[46, 0.5, 34]} />
          <meshStandardMaterial color="#d2dae4" roughness={0.9} />
        </mesh>
        <mesh position={[-7, 6.2, 0]} castShadow={shadows}>
          <boxGeometry args={[22, 1.4, 15]} />
          <meshStandardMaterial color="#ef4444" roughness={0.4} />
        </mesh>
        {[-14, 0].map((px) =>
          [-5, 5].map((pz) => (
            <mesh key={`${px}_${pz}`} position={[px, 3, pz]} castShadow={shadows}>
              <boxGeometry args={[1.4, 5.5, 1.4]} />
              <meshStandardMaterial color="#f8fafc" />
            </mesh>
          ))
        )}
        <mesh position={[14, 4, 0]} castShadow={shadows}>
          <boxGeometry args={[10, 8, 18]} />
          <meshStandardMaterial color="#e2e8f0" />
        </mesh>
        <mesh position={[14, 8.4, 0]}>
          <boxGeometry args={[10.5, 0.9, 18.5]} />
          <meshStandardMaterial color="#ef4444" />
        </mesh>
      </group>

      {/* Paved Building Plots */}
      <instancedMesh
        ref={plotsRef}
        args={[undefined, undefined, Math.max(1, allFlatBuildings.length)]}
        receiveShadow
      >
        <boxGeometry args={[1, 1, 1]} />
        <meshStandardMaterial color="#94a3b8" roughness={0.92} />
      </instancedMesh>

      {/* 7 Varied Stylized Low-Poly Building Archetypes (7 draw calls total!) */}
      {ARCHETYPES.map((arch) => {
        const count = Math.max(1, byArchetype[arch].length);
        return (
          <instancedMesh
            key={arch}
            ref={(el) => {
              meshRefs.current[arch] = el;
            }}
            geometry={buildingGeos[arch]}
            args={[buildingGeos[arch], undefined, count]}
            castShadow={shadows}
            receiveShadow
          >
            <meshStandardMaterial vertexColors roughness={0.62} metalness={0.08} />
          </instancedMesh>
        );
      })}

      {/* Vegetation, Rocks & Streetlights */}
      <instancedMesh ref={trunksRef} args={[undefined, undefined, trees.length]} castShadow={shadows}>
        <cylinderGeometry args={[0.45, 0.65, 3.6, 6]} />
        <meshStandardMaterial color="#78350f" roughness={0.95} />
      </instancedMesh>
      <instancedMesh ref={canopiesRef} args={[undefined, undefined, trees.length]} castShadow={shadows}>
        <icosahedronGeometry args={[3.1, 0]} />
        <meshStandardMaterial color="#22c55e" roughness={0.85} />
      </instancedMesh>
      <instancedMesh ref={pinesRef} args={[undefined, undefined, pines.length]} castShadow={shadows}>
        <coneGeometry args={[2.8, 7.0, 6]} />
        <meshStandardMaterial color="#15803d" roughness={0.88} />
      </instancedMesh>
      <instancedMesh ref={rocksRef} args={[undefined, undefined, Math.max(1, rocks.length)]} receiveShadow>
        <dodecahedronGeometry args={[1.6, 0]} />
        <meshStandardMaterial color="#94a3b8" roughness={0.95} />
      </instancedMesh>
      <instancedMesh ref={lampsRef} args={[undefined, undefined, Math.max(1, lamps.length)]}>
        <cylinderGeometry args={[0.25, 0.35, 8, 6]} />
        <meshStandardMaterial color="#475569" />
      </instancedMesh>
    </group>
  );
});
