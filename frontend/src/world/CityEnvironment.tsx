import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { NetworkDefinition } from "../types/contracts";

interface CityEnvironmentProps {
  network: NetworkDefinition;
  shadows: boolean;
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

export function CityEnvironment({ network, shadows }: CityEnvironmentProps) {
  const buildingsRef = useRef<THREE.InstancedMesh>(null);
  const trunksRef = useRef<THREE.InstancedMesh>(null);
  const canopiesRef = useRef<THREE.InstancedMesh>(null);

  const { buildings, trees } = useMemo(() => {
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
      // Keep clear of central park roundabout interior & SW park
      if (Math.hypot(x - -60, y - 240) < 75) return false;
      if (Math.hypot(x - -500, y - -220) < 65) return false;
      if (Math.hypot(x - 440, y - 460) < 45) return false;
      if (Math.hypot(x - -450, y - 150) < 40) return false;
      return true;
    };

    const bList: { x: number; z: number; w: number; d: number; h: number; color: string }[] = [];
    for (let gx = -640; gx <= 640; gx += 46) {
      for (let gy = -640; gy <= 640; gy += 46) {
        const x = gx + (rng() - 0.5) * 18;
        const y = gy + (rng() - 0.5) * 18;
        if (!isClearOfRoads(x, y, 26)) continue;
        if (rng() < 0.22) continue;

        let h = 10 + rng() * 18;
        let w = 16 + rng() * 14;
        let d = 16 + rng() * 14;
        let color = "#334155";

        // District zoning
        if (Math.hypot(x, y) < 280 || (x > 150 && Math.abs(y) < 180)) {
          // Commercial core
          h = 24 + rng() * 48;
          color = rng() > 0.5 ? "#1e3a5f" : "#2b4162";
        } else if (x > 180 && y < -180) {
          // Industrial SE
          h = 8 + rng() * 10;
          w = 24 + rng() * 16;
          d = 22 + rng() * 14;
          color = rng() > 0.5 ? "#4b5563" : "#57534e";
        } else {
          // Residential NW / SW
          h = 9 + rng() * 16;
          color = rng() > 0.5 ? "#475569" : "#3b495e";
        }

        bList.push({ x, z: -y, w, d, h, color });
      }
    }

    const tList: { x: number; z: number; scale: number }[] = [];
    // Central park trees
    for (let i = 0; i < 45; i++) {
      const ang = rng() * Math.PI * 2;
      const rad = 8 + rng() * 40;
      tList.push({
        x: -60 + Math.cos(ang) * rad,
        z: -(240 + Math.sin(ang) * rad),
        scale: 0.8 + rng() * 0.7,
      });
    }
    // SW Parkside Green trees
    for (let i = 0; i < 40; i++) {
      const ang = rng() * Math.PI * 2;
      const rad = rng() * 55;
      tList.push({
        x: -500 + Math.cos(ang) * rad,
        z: -(-220 + Math.sin(ang) * rad),
        scale: 0.9 + rng() * 0.7,
      });
    }
    // Scattered street/park trees
    for (let i = 0; i < 90; i++) {
      const x = (rng() - 0.5) * 1300;
      const y = (rng() - 0.5) * 1300;
      if (isClearOfRoads(x, y, 16)) {
        tList.push({ x, z: -y, scale: 0.7 + rng() * 0.6 });
      }
    }

    return { buildings: bList, trees: tList };
  }, [network]);

  useEffect(() => {
    const mesh = buildingsRef.current;
    if (!mesh) return;
    const dummy = new THREE.Object3D();
    const col = new THREE.Color();
    buildings.forEach((b, i) => {
      dummy.position.set(b.x, b.h * 0.5, b.z);
      dummy.scale.set(b.w, b.h, b.d);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
      col.set(b.color);
      mesh.setColorAt(i, col);
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  }, [buildings]);

  useEffect(() => {
    const trunks = trunksRef.current;
    const canopies = canopiesRef.current;
    if (!trunks || !canopies) return;
    const dummy = new THREE.Object3D();
    trees.forEach((t, i) => {
      dummy.position.set(t.x, 2.0 * t.scale, t.z);
      dummy.scale.set(t.scale, t.scale, t.scale);
      dummy.updateMatrix();
      trunks.setMatrixAt(i, dummy.matrix);

      dummy.position.set(t.x, 5.5 * t.scale, t.z);
      dummy.scale.set(t.scale, t.scale * 1.15, t.scale);
      dummy.updateMatrix();
      canopies.setMatrixAt(i, dummy.matrix);
    });
    trunks.instanceMatrix.needsUpdate = true;
    canopies.instanceMatrix.needsUpdate = true;
  }, [trees]);

  return (
    <group>
      {/* Lighting */}
      <ambientLight intensity={0.65} color="#dbeafe" />
      <hemisphereLight args={["#bae6fd", "#1e293b", 0.55]} />
      <directionalLight
        position={[420, 620, 320]}
        intensity={1.55}
        color="#fffbeb"
        castShadow={shadows}
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-left={-850}
        shadow-camera-right={850}
        shadow-camera-top={850}
        shadow-camera-bottom={-850}
        shadow-camera-near={50}
        shadow-camera-far={1800}
      />

      {/* Base Ground Terrain */}
      <mesh position={[0, -0.05, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[2200, 2200]} />
        <meshStandardMaterial color="#151b26" roughness={0.98} />
      </mesh>

      {/* SW Parkside Green Pad */}
      <mesh position={[-500, 0.01, 220]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <circleGeometry args={[62, 32]} />
        <meshStandardMaterial color="#1e3f2b" roughness={0.95} />
      </mesh>

      {/* Landmark 1: City General Hospital (NE: x=440, y=460 -> z=-460) */}
      <group position={[440, 0, -460]}>
        <mesh position={[0, 12, 0]} castShadow receiveShadow>
          <boxGeometry args={[46, 24, 34]} />
          <meshStandardMaterial color="#e2e8f0" roughness={0.5} />
        </mesh>
        <mesh position={[0, 24.2, 0]}>
          <boxGeometry args={[18, 0.5, 5]} />
          <meshStandardMaterial color="#ef4444" emissive="#ef4444" emissiveIntensity={0.7} />
        </mesh>
        <mesh position={[0, 24.2, 0]}>
          <boxGeometry args={[5, 0.5, 18]} />
          <meshStandardMaterial color="#ef4444" emissive="#ef4444" emissiveIntensity={0.7} />
        </mesh>
      </group>

      {/* Landmark 2: Central Police HQ (West: x=-450, y=150 -> z=-150) */}
      <group position={[-450, 0, -150]}>
        <mesh position={[0, 10, 0]} castShadow receiveShadow>
          <boxGeometry args={[38, 20, 28]} />
          <meshStandardMaterial color="#1d4ed8" roughness={0.55} />
        </mesh>
        <mesh position={[0, 21.5, 0]}>
          <sphereGeometry args={[2.2, 12, 12]} />
          <meshStandardMaterial color="#38bdf8" emissive="#38bdf8" emissiveIntensity={1.6} />
        </mesh>
      </group>

      {/* Instanced City Buildings */}
      <instancedMesh
        ref={buildingsRef}
        args={[undefined, undefined, buildings.length]}
        castShadow={shadows}
        receiveShadow
      >
        <boxGeometry args={[1, 1, 1]} />
        <meshStandardMaterial roughness={0.75} metalness={0.15} />
      </instancedMesh>

      {/* Instanced Trees */}
      <instancedMesh ref={trunksRef} args={[undefined, undefined, trees.length]} castShadow={shadows}>
        <cylinderGeometry args={[0.45, 0.65, 4, 6]} />
        <meshStandardMaterial color="#5c4033" roughness={0.95} />
      </instancedMesh>
      <instancedMesh ref={canopiesRef} args={[undefined, undefined, trees.length]} castShadow={shadows}>
        <dodecahedronGeometry args={[3.1, 0]} />
        <meshStandardMaterial color="#2d6a4f" roughness={0.9} />
      </instancedMesh>
    </group>
  );
}
