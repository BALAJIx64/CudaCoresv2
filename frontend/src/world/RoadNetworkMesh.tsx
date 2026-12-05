import { memo, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { NetworkDefinition, RoadState } from "../types/contracts";
import type { WorldMetadata } from "../simulation/simClient";
import { toThreePos } from "./coord";

interface RoadNetworkMeshProps {
  network: NetworkDefinition;
  metadata: WorldMetadata | null;
  roadStates: RoadState[];
  blockedRoadIds: Set<string>;
  selectedRoadId: string | null;
  highlightedRoute: string[];
  showCongestion: boolean;
  showBlockages: boolean;
  onSelectRoad: (roadId: string) => void;
}

const NOOP_RAYCAST = () => {};

function createAsphaltTexture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "#2b313c";
    ctx.fillRect(0, 0, 128, 128);
    // Very subtle aggregate speckle
    for (let i = 0; i < 400; i++) {
      const x = (i * 73) % 128;
      const y = (i * 137) % 128;
      ctx.fillStyle = i % 2 === 0 ? "rgba(255,255,255,0.025)" : "rgba(0,0,0,0.04)";
      ctx.fillRect(x, y, 2, 2);
    }
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(4, 4);
  return tex;
}

function createArrowTexture(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 64;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.clearRect(0, 0, 64, 128);
    ctx.fillStyle = "rgba(248, 250, 252, 0.88)";
    // Shaft
    ctx.fillRect(26, 44, 12, 72);
    // Arrowhead pointing +Y (forward in plane rotated -PI/2)
    ctx.beginPath();
    ctx.moveTo(32, 8);
    ctx.lineTo(56, 48);
    ctx.lineTo(8, 48);
    ctx.closePath();
    ctx.fill();
  }
  const tex = new THREE.CanvasTexture(canvas);
  return tex;
}

/** Build a flat extruded ribbon along a 3D polyline with perpendicular left/right offsets. */
function buildOffsetRibbon(
  points: [number, number, number][],
  offsetLeft: number,
  offsetRight: number,
  y: number
): THREE.BufferGeometry {
  const positions: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];
  if (points.length < 2) return new THREE.BufferGeometry();

  let accumDist = 0;
  for (let i = 0; i < points.length; i++) {
    const p = points[i];
    if (i > 0) {
      accumDist += Math.hypot(p[0] - points[i - 1][0], p[2] - points[i - 1][2]);
    }
    const prev = points[Math.max(0, i - 1)];
    const next = points[Math.min(points.length - 1, i + 1)];
    let dx = next[0] - prev[0];
    let dz = next[2] - prev[2];
    const len = Math.hypot(dx, dz) || 1;
    dx /= len;
    dz /= len;
    // Left perpendicular on XZ plane when traveling along (dx, dz)
    const lx = dz;
    const lz = -dx;

    positions.push(p[0] + lx * offsetLeft, y, p[2] + lz * offsetLeft);
    positions.push(p[0] - lx * offsetRight, y, p[2] - lz * offsetRight);
    uvs.push(0, accumDist * 0.1, 1, accumDist * 0.1);

    if (i < points.length - 1) {
      const base = i * 2;
      indices.push(base, base + 2, base + 1, base + 1, base + 2, base + 3);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

/** Build a 3D raised kerb + sidewalk slab along the outer edge of a polyline. */
function buildRaisedSidewalk(
  points: [number, number, number][],
  innerOffset: number,
  outerOffset: number,
  height: number
): THREE.BufferGeometry {
  const parts: THREE.BufferGeometry[] = [];
  // Top walk surface
  parts.push(buildOffsetRibbon(points, outerOffset, -innerOffset, height));
  // Vertical kerb face on the road-facing edge
  const positions: number[] = [];
  const indices: number[] = [];
  for (let i = 0; i < points.length; i++) {
    const p = points[i];
    const prev = points[Math.max(0, i - 1)];
    const next = points[Math.min(points.length - 1, i + 1)];
    let dx = next[0] - prev[0];
    let dz = next[2] - prev[2];
    const len = Math.hypot(dx, dz) || 1;
    dx /= len;
    dz /= len;
    const lx = dz;
    const lz = -dx;
    const kx = p[0] + lx * innerOffset;
    const kz = p[2] + lz * innerOffset;
    positions.push(kx, 0.04, kz);
    positions.push(kx, height, kz);
    if (i < points.length - 1) {
      const base = i * 2;
      indices.push(base, base + 1, base + 2, base + 1, base + 3, base + 2);
    }
  }
  const kerb = new THREE.BufferGeometry();
  kerb.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  kerb.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array((positions.length / 3) * 2), 2));
  kerb.setIndex(indices);
  kerb.computeVertexNormals();
  parts.push(kerb);

  const merged = mergeGeometries(parts, false);
  return merged ?? parts[0];
}

interface MarkingTransform {
  x: number;
  y: number;
  z: number;
  yaw: number;
  w: number;
  l: number;
}

export const RoadNetworkMesh = memo(function RoadNetworkMesh({
  network,
  metadata,
  roadStates,
  blockedRoadIds,
  selectedRoadId,
  highlightedRoute,
  showCongestion,
  showBlockages,
  onSelectRoad,
}: RoadNetworkMeshProps) {
  const dashMeshRef = useRef<THREE.InstancedMesh>(null);
  const medianMeshRef = useRef<THREE.InstancedMesh>(null);
  const crosswalkMeshRef = useRef<THREE.InstancedMesh>(null);
  const stopBarMeshRef = useRef<THREE.InstancedMesh>(null);
  const arrowMeshRef = useRef<THREE.InstancedMesh>(null);

  const asphaltTex = useMemo(() => createAsphaltTexture(), []);
  const arrowTex = useMemo(() => createArrowTexture(), []);

  const roadStateMap = useMemo(() => {
    const m = new Map<string, RoadState>();
    for (const rs of roadStates) m.set(rs.road_id, rs);
    return m;
  }, [roadStates]);

  const routeSet = useMemo(() => new Set(highlightedRoute), [highlightedRoute]);

  const {
    roadGeos,
    sidewalkGeos,
    junctionGeos,
    dashes,
    medians,
    crosswalks,
    stopBars,
    arrows,
  } = useMemo(() => {
    const rGeos: { roadId: string; geo: THREE.BufferGeometry }[] = [];
    const swGeos: THREE.BufferGeometry[] = [];
    const dashList: MarkingTransform[] = [];
    const medianList: MarkingTransform[] = [];
    const cwList: MarkingTransform[] = [];
    const sbList: MarkingTransform[] = [];
    const arrList: MarkingTransform[] = [];

    for (const road of network.roads) {
      const laneParts: THREE.BufferGeometry[] = [];
      const isRoundabout = road.road_id.startsWith("R_RB_");

      for (let lIdx = 0; lIdx < road.lanes.length; lIdx++) {
        const lane = road.lanes[lIdx];
        const pts = lane.geometry.map((p) => toThreePos(p));
        const halfW = lane.width_m * 0.5;
        // Slight +0.12 overlap between adjacent lanes guarantees zero gaps on curves
        laneParts.push(buildOffsetRibbon(pts, halfW + 0.12, halfW + 0.12, 0.1));

        // Leftmost outer lane (index 0 in LHT) gets raised concrete sidewalk + kerb
        if (lIdx === 0) {
          swGeos.push(buildRaisedSidewalk(pts, halfW + 0.1, halfW + 2.5, 0.24));
        }
        // One-way roads (except roundabout ring inner side which meets central island) also get right sidewalk
        if (road.is_one_way && !isRoundabout && lIdx === road.lanes.length - 1) {
          swGeos.push(buildRaisedSidewalk(pts, -(halfW + 2.5), -(halfW + 0.1), 0.24));
        }

        // Dashed white lane divider along inner boundary of lane[lIdx] if another lane exists inside it
        if (lIdx < road.lanes.length - 1) {
          for (let i = 0; i < pts.length - 1; i++) {
            const a = pts[i];
            const b = pts[i + 1];
            const dx = b[0] - a[0];
            const dz = b[2] - a[2];
            const segLen = Math.hypot(dx, dz);
            if (segLen < 1.0) continue;
            const nx = dz / segLen;
            const nz = -dx / segLen;
            const yaw = Math.atan2(dx, dz);
            let d = 5.0;
            while (d < segLen - 5.0) {
              const t = (d + 1.4) / segLen;
              if (t >= 0 && t <= 1) {
                const mx = a[0] + dx * t - nx * halfW;
                const mz = a[2] + dz * t - nz * halfW;
                dashList.push({ x: mx, y: 0.125, z: mz, yaw, w: 0.18, l: 2.6 });
              }
              d += 6.2;
            }
          }
        }

        // Yellow centerline/edge stripe along inner edge of two-way roads
        if (!road.is_one_way && lIdx === road.lanes.length - 1) {
          for (let i = 0; i < pts.length - 1; i++) {
            const a = pts[i];
            const b = pts[i + 1];
            const dx = b[0] - a[0];
            const dz = b[2] - a[2];
            const segLen = Math.hypot(dx, dz);
            if (segLen < 1.0) continue;
            const nx = dz / segLen;
            const nz = -dx / segLen;
            const yaw = Math.atan2(dx, dz);
            const mx = (a[0] + b[0]) * 0.5 - nx * (halfW + 0.05);
            const mz = (a[2] + b[2]) * 0.5 - nz * (halfW + 0.05);
            medianList.push({ x: mx, y: 0.125, z: mz, yaw, w: 0.18, l: segLen });
          }
        }

        // Approach stop bar, zebra crosswalk & lane arrow near junction end
        if (pts.length >= 2 && !isRoundabout) {
          const pLast = pts[pts.length - 1];
          const pPrev = pts[pts.length - 2];
          const dx = pLast[0] - pPrev[0];
          const dz = pLast[2] - pPrev[2];
          const segLen = Math.hypot(dx, dz) || 1;
          const ux = dx / segLen;
          const uz = dz / segLen;
          const yaw = Math.atan2(dx, dz);
          const lx = uz;
          const lz = -ux;

          // Zebra crosswalk 2.8m before junction entry
          const cwx = pLast[0] - ux * 2.8;
          const cwz = pLast[2] - uz * 2.8;
          for (const ox of [-1.05, -0.35, 0.35, 1.05]) {
            cwList.push({ x: cwx + lx * ox, y: 0.13, z: cwz + lz * ox, yaw, w: 0.42, l: 2.5 });
          }
          // Stop bar 5.2m before junction entry
          sbList.push({
            x: pLast[0] - ux * 5.2,
            y: 0.13,
            z: pLast[2] - uz * 5.2,
            yaw,
            w: lane.width_m * 0.86,
            l: 0.42,
          });
          // Direction arrow 12m before junction entry
          if (segLen > 14) {
            arrList.push({
              x: pLast[0] - ux * 11.5,
              y: 0.13,
              z: pLast[2] - uz * 11.5,
              yaw,
              w: 1.5,
              l: 3.2,
            });
          }
        }
      }

      const mergedRoad = mergeGeometries(laneParts, false);
      if (mergedRoad) rGeos.push({ roadId: road.road_id, geo: mergedRoad });
    }

    // Build exact SUMO junction polygons from metadata.junction_shapes
    const jGeos: { id: string; geo: THREE.BufferGeometry }[] = [];
    const shapes = metadata?.junction_shapes ?? {};
    for (const j of network.junctions) {
      if (j.junction_type === "gateway") continue;
      const poly = shapes[j.junction_id];
      if (poly && poly.length >= 3) {
        const s = new THREE.Shape();
        s.moveTo(poly[0][0], poly[0][1]);
        for (let i = 1; i < poly.length; i++) s.lineTo(poly[i][0], poly[i][1]);
        s.closePath();
        const sg = new THREE.ShapeGeometry(s);
        sg.rotateX(-Math.PI / 2);
        sg.translate(0, 0.105, 0);
        jGeos.push({ id: j.junction_id, geo: sg });
      }
    }

    const mergedSidewalks = swGeos.length > 0 ? mergeGeometries(swGeos, false) : null;
    return {
      roadGeos: rGeos,
      sidewalkGeos: mergedSidewalks,
      junctionGeos: jGeos,
      dashes: dashList,
      medians: medianList,
      crosswalks: cwList,
      stopBars: sbList,
      arrows: arrList,
    };
  }, [network, metadata]);

  useEffect(() => {
    const populate = (mesh: THREE.InstancedMesh | null, list: MarkingTransform[], yawOffset = 0) => {
      if (!mesh || list.length === 0) return;
      const dummy = new THREE.Object3D();
      for (let i = 0; i < list.length; i++) {
        const m = list[i];
        dummy.position.set(m.x, m.y, m.z);
        dummy.rotation.set(-Math.PI / 2, 0, m.yaw + yawOffset);
        dummy.scale.set(m.w, m.l, 1);
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);
      }
      mesh.instanceMatrix.needsUpdate = true;
    };
    populate(dashMeshRef.current, dashes, 0);
    populate(medianMeshRef.current, medians, 0);
    populate(crosswalkMeshRef.current, crosswalks, 0);
    populate(stopBarMeshRef.current, stopBars, 0);
    populate(arrowMeshRef.current, arrows, Math.PI);
  }, [dashes, medians, crosswalks, stopBars, arrows]);

  return (
    <group>
      {/* Merged Raised Concrete Sidewalks & Kerbs (1 draw call!) */}
      {sidewalkGeos && (
        <mesh geometry={sidewalkGeos} receiveShadow raycast={NOOP_RAYCAST}>
          <meshStandardMaterial color="#d2dae4" roughness={0.88} side={THREE.DoubleSide} />
        </mesh>
      )}

      {/* Exact SUMO Intersection Polygons */}
      {junctionGeos.map((jg) => (
        <mesh key={jg.id} geometry={jg.geo} receiveShadow>
          <meshStandardMaterial color="#2b313c" roughness={0.86} />
        </mesh>
      ))}

      {/* Central Roundabout Landscaped Island (strictly inside 65m circulating ring at (-60, 240)) */}
      <group position={[-60, 0, -240]}>
        <mesh position={[0, 0.16, 0]} receiveShadow>
          <cylinderGeometry args={[48, 49.5, 0.32, 48]} />
          <meshStandardMaterial color="#d2dae4" roughness={0.88} />
        </mesh>
        <mesh position={[0, 0.34, 0]} receiveShadow>
          <cylinderGeometry args={[45.5, 45.5, 0.1, 48]} />
          <meshStandardMaterial color="#4ade80" roughness={0.95} />
        </mesh>
        <mesh position={[0, 0.4, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[12, 16, 36]} />
          <meshStandardMaterial color="#e2e8f0" roughness={0.9} />
        </mesh>
        <mesh position={[0, 2.4, 0]} castShadow>
          <cylinderGeometry args={[4.5, 6.2, 4.0, 16]} />
          <meshStandardMaterial color="#e2e8f0" roughness={0.6} />
        </mesh>
        <mesh position={[0, 5.8, 0]} castShadow>
          <octahedronGeometry args={[3.4, 0]} />
          <meshStandardMaterial color="#38bdf8" metalness={0.35} roughness={0.25} />
        </mesh>
      </group>

      {/* Unified Road Carriageways — consistent dark asphalt; only highlight selection, route, or real blockages */}
      {roadGeos.map(({ roadId, geo }) => {
        const rs = roadStateMap.get(roadId);
        const isClosed = rs ? !rs.observable : false;
        const isPartialBlocked = !isClosed && blockedRoadIds.has(roadId);
        const isSelected = selectedRoadId === roadId;
        const isRoute = routeSet.has(roadId);
        const occ = rs?.occupancy_ratio ?? 0;

        let tint = "#ffffff";
        if (showBlockages && isClosed) tint = "#ef4444";
        else if (showBlockages && isPartialBlocked) tint = "#f59e0b";
        else if (isSelected) tint = "#38bdf8";
        else if (isRoute) tint = "#2dd4bf";
        else if (showCongestion && occ > 0.65) tint = "#fca5a5";

        return (
          <mesh
            key={roadId}
            geometry={geo}
            receiveShadow
            onClick={(e) => {
              e.stopPropagation();
              onSelectRoad(roadId);
            }}
          >
            <meshStandardMaterial
              map={asphaltTex}
              color={tint}
              roughness={0.86}
              side={THREE.DoubleSide}
            />
          </mesh>
        );
      })}

      {/* Instanced Lane Dividers, Yellow Medians, Zebra Crosswalks, Stop Bars & Turn Arrows (5 draw calls total!) */}
      {dashes.length > 0 && (
        <instancedMesh ref={dashMeshRef} args={[undefined, undefined, dashes.length]} frustumCulled={false} raycast={NOOP_RAYCAST}>
          <planeGeometry args={[1, 1]} />
          <meshBasicMaterial color="#f8fafc" transparent opacity={0.85} />
        </instancedMesh>
      )}
      {medians.length > 0 && (
        <instancedMesh ref={medianMeshRef} args={[undefined, undefined, medians.length]} frustumCulled={false} raycast={NOOP_RAYCAST}>
          <planeGeometry args={[1, 1]} />
          <meshBasicMaterial color="#f59e0b" transparent opacity={0.9} />
        </instancedMesh>
      )}
      {crosswalks.length > 0 && (
        <instancedMesh ref={crosswalkMeshRef} args={[undefined, undefined, crosswalks.length]} frustumCulled={false} raycast={NOOP_RAYCAST}>
          <planeGeometry args={[1, 1]} />
          <meshBasicMaterial color="#f8fafc" transparent opacity={0.88} />
        </instancedMesh>
      )}
      {stopBars.length > 0 && (
        <instancedMesh ref={stopBarMeshRef} args={[undefined, undefined, stopBars.length]} frustumCulled={false} raycast={NOOP_RAYCAST}>
          <planeGeometry args={[1, 1]} />
          <meshBasicMaterial color="#f8fafc" transparent opacity={0.92} />
        </instancedMesh>
      )}
      {arrows.length > 0 && (
        <instancedMesh ref={arrowMeshRef} args={[undefined, undefined, arrows.length]} frustumCulled={false} raycast={NOOP_RAYCAST}>
          <planeGeometry args={[1, 1]} />
          <meshBasicMaterial map={arrowTex} transparent opacity={0.82} />
        </instancedMesh>
      )}
    </group>
  );
});
