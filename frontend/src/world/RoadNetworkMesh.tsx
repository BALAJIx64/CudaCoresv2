import { useMemo } from "react";
import * as THREE from "three";
import type { NetworkDefinition, RoadState } from "../types/contracts";
import { toThreePos } from "./coord";

interface RoadNetworkMeshProps {
  network: NetworkDefinition;
  roadStates: RoadState[];
  selectedRoadId: string | null;
  highlightedRoute: string[];
  onSelectRoad: (roadId: string) => void;
}

function buildRibbonGeometry(points: [number, number, number][], width: number, y: number): THREE.BufferGeometry {
  const positions: number[] = [];
  const indices: number[] = [];
  if (points.length < 2) return new THREE.BufferGeometry();

  const halfW = width * 0.5;
  for (let i = 0; i < points.length; i++) {
    const p = points[i];
    const prev = points[Math.max(0, i - 1)];
    const next = points[Math.min(points.length - 1, i + 1)];
    let dx = next[0] - prev[0];
    let dz = next[2] - prev[2];
    const len = Math.hypot(dx, dz) || 1;
    dx /= len;
    dz /= len;
    const nx = -dz;
    const nz = dx;
    positions.push(p[0] + nx * halfW, y, p[2] + nz * halfW);
    positions.push(p[0] - nx * halfW, y, p[2] - nz * halfW);
    if (i < points.length - 1) {
      const base = i * 2;
      indices.push(base, base + 1, base + 2, base + 1, base + 3, base + 2);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

function buildDashedLinePositions(points: [number, number, number][], y: number): Float32Array {
  const segs: number[] = [];
  const dashLen = 4.0;
  const gapLen = 4.0;
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    const dx = b[0] - a[0];
    const dz = b[2] - a[2];
    const dist = Math.hypot(dx, dz);
    if (dist < 0.5) continue;
    let d = 0;
    while (d < dist) {
      const t0 = d / dist;
      const t1 = Math.min(dist, d + dashLen) / dist;
      segs.push(
        a[0] + dx * t0, y, a[2] + dz * t0,
        a[0] + dx * t1, y, a[2] + dz * t1
      );
      d += dashLen + gapLen;
    }
  }
  return new Float32Array(segs);
}

export function RoadNetworkMesh({
  network,
  roadStates,
  selectedRoadId,
  highlightedRoute,
  onSelectRoad,
}: RoadNetworkMeshProps) {
  const roadStateMap = useMemo(() => {
    const m = new Map<string, RoadState>();
    for (const rs of roadStates) m.set(rs.road_id, rs);
    return m;
  }, [roadStates]);

  const routeSet = useMemo(() => new Set(highlightedRoute), [highlightedRoute]);

  const roadMeshes = useMemo(() => {
    return network.roads.map((road) => {
      const laneGeos = road.lanes.map((lane) => {
        const pts = lane.geometry.map((p) => toThreePos(p));
        const asphalt = buildRibbonGeometry(pts, lane.width_m + 0.35, 0.05);
        const curb = buildRibbonGeometry(pts, lane.width_m + 1.8, 0.02);
        const dashes = buildDashedLinePositions(pts, 0.08);
        return { laneId: lane.lane_id, asphalt, curb, dashes };
      });
      return { road, laneGeos };
    });
  }, [network]);

  const junctionPads = useMemo(() => {
    return network.junctions
      .filter((j) => j.junction_type !== "gateway")
      .map((j) => ({
        id: j.junction_id,
        pos: toThreePos(j.position, 0.06),
        radius: j.junction_type === "roundabout" ? 10 : j.is_managed ? 15 : 11,
      }));
  }, [network]);

  return (
    <group>
      {/* Junction asphalt pads */}
      {junctionPads.map((jp) => (
        <mesh key={jp.id} position={jp.pos} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <circleGeometry args={[jp.radius, 24]} />
          <meshStandardMaterial color="#1e2430" roughness={0.9} />
        </mesh>
      ))}

      {/* Central Roundabout Island */}
      <mesh position={[-60, 0.15, -240]} receiveShadow>
        <cylinderGeometry args={[52, 54, 0.3, 36]} />
        <meshStandardMaterial color="#254c36" roughness={0.95} />
      </mesh>

      {/* Road segments */}
      {roadMeshes.map(({ road, laneGeos }) => {
        const rs = roadStateMap.get(road.road_id);
        const isBlocked = rs ? !rs.observable : false;
        const isSelected = selectedRoadId === road.road_id;
        const isRoute = routeSet.has(road.road_id);
        const occ = rs?.occupancy_ratio ?? 0;

        let surfaceColor = "#242936";
        if (isBlocked) surfaceColor = "#7f1d1d";
        else if (isSelected) surfaceColor = "#0369a1";
        else if (isRoute) surfaceColor = "#0f766e";
        else if (occ > 0.55) surfaceColor = "#4c262b";

        return (
          <group
            key={road.road_id}
            onClick={(e) => {
              e.stopPropagation();
              onSelectRoad(road.road_id);
            }}
          >
            {laneGeos.map((lg) => (
              <group key={lg.laneId}>
                <mesh geometry={lg.curb} receiveShadow>
                  <meshStandardMaterial color="#384152" roughness={0.95} />
                </mesh>
                <mesh geometry={lg.asphalt} receiveShadow>
                  <meshStandardMaterial color={surfaceColor} roughness={0.85} />
                </mesh>
                {lg.dashes.length > 0 && (
                  <lineSegments>
                    <bufferGeometry>
                      <bufferAttribute
                        attach="attributes-position"
                        count={lg.dashes.length / 3}
                        array={lg.dashes}
                        itemSize={3}
                      />
                    </bufferGeometry>
                    <lineBasicMaterial color={isBlocked ? "#fca5a5" : "#cbd5e1"} opacity={0.45} transparent />
                  </lineSegments>
                )}
              </group>
            ))}
          </group>
        );
      })}
    </group>
  );
}
