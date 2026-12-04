import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

const loader = new GLTFLoader();

function toVertexColoredPart(
  srcGeo: THREE.BufferGeometry,
  worldMatrix: THREE.Matrix4,
  color: THREE.Color,
  rotateY = 0
): THREE.BufferGeometry | null {
  const g = srcGeo.index ? srcGeo.toNonIndexed() : srcGeo.clone();
  g.applyMatrix4(worldMatrix);
  if (rotateY !== 0) {
    g.rotateY(rotateY);
  }
  if (!g.getAttribute("normal")) {
    g.computeVertexNormals();
  }

  const pos = g.getAttribute("position");
  if (!pos || pos.count === 0) return null;

  const existingColor = g.getAttribute("color");
  const colors = new Float32Array(pos.count * 3);
  if (existingColor) {
    for (let i = 0; i < pos.count; i++) {
      colors[i * 3] = existingColor.getX(i) * color.r;
      colors[i * 3 + 1] = existingColor.getY(i) * color.g;
      colors[i * 3 + 2] = existingColor.getZ(i) * color.b;
    }
  } else {
    for (let i = 0; i < pos.count; i++) {
      colors[i * 3] = color.r;
      colors[i * 3 + 1] = color.g;
      colors[i * 3 + 2] = color.b;
    }
  }

  const out = new THREE.BufferGeometry();
  out.setAttribute("position", pos.clone());
  out.setAttribute("normal", g.getAttribute("normal").clone());
  out.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  return out;
}

export async function loadMergedGlb(
  url: string,
  options?: { rotateY?: number; scale?: number }
): Promise<THREE.BufferGeometry> {
  const gltf = await loader.loadAsync(url);
  gltf.scene.updateMatrixWorld(true);

  const rotateY = options?.rotateY ?? 0;
  const scale = options?.scale ?? 1;
  const parts: THREE.BufferGeometry[] = [];

  gltf.scene.traverse((obj) => {
    if (!(obj instanceof THREE.Mesh) || !obj.geometry) return;
    const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material;
    const col = new THREE.Color(1, 1, 1);
    if (mat && "color" in mat && mat.color instanceof THREE.Color) {
      col.copy(mat.color);
    }
    const part = toVertexColoredPart(obj.geometry, obj.matrixWorld, col, rotateY);
    if (part) parts.push(part);
  });

  if (parts.length === 0) {
    return new THREE.BoxGeometry(1, 1, 1);
  }

  const merged = mergeGeometries(parts, false);
  for (const p of parts) p.dispose();
  if (!merged) {
    return new THREE.BoxGeometry(1, 1, 1);
  }
  if (scale !== 1) {
    merged.scale(scale, scale, scale);
  }
  merged.computeBoundingSphere();
  return merged;
}

export type GlbBuildingId =
  | "house_small_01"
  | "house_small_02"
  | "house_small_03"
  | "medium_01"
  | "medium_02"
  | "medium_03"
  | "medium_04"
  | "large_01"
  | "large_02"
  | "large_03"
  | "large_04"
  | "large_05"
  | "skyscraper_01"
  | "skyscraper_02";

export const GLB_BUILDING_IDS: GlbBuildingId[] = [
  "house_small_01",
  "house_small_02",
  "house_small_03",
  "medium_01",
  "medium_02",
  "medium_03",
  "medium_04",
  "large_01",
  "large_02",
  "large_03",
  "large_04",
  "large_05",
  "skyscraper_01",
  "skyscraper_02",
];

let buildingCachePromise: Promise<Record<GlbBuildingId, THREE.BufferGeometry>> | null = null;

export function loadAllBuildingGlbs(): Promise<Record<GlbBuildingId, THREE.BufferGeometry>> {
  if (!buildingCachePromise) {
    buildingCachePromise = Promise.all(
      GLB_BUILDING_IDS.map(async (id) => {
        const geo = await loadMergedGlb(`/models/buildings/building_${id}.glb`);
        return [id, geo] as const;
      })
    ).then((entries) => Object.fromEntries(entries) as Record<GlbBuildingId, THREE.BufferGeometry>);
  }
  return buildingCachePromise;
}

export type GlbVehicleModelKey =
  | "sedan"
  | "hatchback"
  | "suv"
  | "taxi"
  | "sports_car"
  | "van"
  | "bus"
  | "delivery_truck";

export const GLB_VEHICLE_KEYS: GlbVehicleModelKey[] = [
  "sedan",
  "hatchback",
  "suv",
  "taxi",
  "sports_car",
  "van",
  "bus",
  "delivery_truck",
];

let vehicleCachePromise: Promise<Record<GlbVehicleModelKey, THREE.BufferGeometry>> | null = null;

export function loadAllVehicleGlbs(): Promise<Record<GlbVehicleModelKey, THREE.BufferGeometry>> {
  if (!vehicleCachePromise) {
    vehicleCachePromise = Promise.all(
      GLB_VEHICLE_KEYS.map(async (key) => {
        // Asset pack vehicles face +Z forward; rotate PI around Y so they face -Z matching SUMO yaw.
        const geo = await loadMergedGlb(`/models/vehicles/vehicle_${key}.glb`, { rotateY: Math.PI });
        return [key, geo] as const;
      })
    ).then((entries) => Object.fromEntries(entries) as Record<GlbVehicleModelKey, THREE.BufferGeometry>);
  }
  return vehicleCachePromise;
}

let grassCachePromise: Promise<THREE.BufferGeometry> | null = null;

export function loadFlatGrassFieldGlb(): Promise<THREE.BufferGeometry> {
  if (!grassCachePromise) {
    grassCachePromise = loadMergedGlb("/models/terrain/flat_grass_field.glb");
  }
  return grassCachePromise;
}
