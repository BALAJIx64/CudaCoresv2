import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

/** Create a box BufferGeometry transformed and painted with uniform vertex color. */
function partBox(
  w: number,
  h: number,
  d: number,
  x: number,
  y: number,
  z: number,
  hex: string,
  rx = 0,
  ry = 0,
  rz = 0
): THREE.BufferGeometry {
  const g = new THREE.BoxGeometry(w, h, d).toNonIndexed();
  if (rx || ry || rz) {
    const euler = new THREE.Euler(rx, ry, rz);
    g.applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(euler));
  }
  g.translate(x, y, z);
  paintGeo(g, hex);
  return g;
}

function partCylinder(
  rt: number,
  rb: number,
  h: number,
  segs: number,
  x: number,
  y: number,
  z: number,
  hex: string,
  rx = 0,
  ry = 0,
  rz = 0
): THREE.BufferGeometry {
  const g = new THREE.CylinderGeometry(rt, rb, h, segs).toNonIndexed();
  if (rx || ry || rz) {
    g.applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(rx, ry, rz)));
  }
  g.translate(x, y, z);
  paintGeo(g, hex);
  return g;
}

function partCone(
  r: number,
  h: number,
  segs: number,
  x: number,
  y: number,
  z: number,
  hex: string,
  ry = 0
): THREE.BufferGeometry {
  const g = new THREE.ConeGeometry(r, h, segs).toNonIndexed();
  if (ry) g.rotateY(ry);
  g.translate(x, y, z);
  paintGeo(g, hex);
  return g;
}

function paintGeo(g: THREE.BufferGeometry, hex: string): void {
  const col = new THREE.Color(hex);
  const count = g.attributes.position.count;
  const colors = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    colors[i * 3] = col.r;
    colors[i * 3 + 1] = col.g;
    colors[i * 3 + 2] = col.b;
  }
  g.setAttribute("color", new THREE.BufferAttribute(colors, 3));
}

function addWindowGrid(
  parts: THREE.BufferGeometry[],
  w: number,
  d: number,
  yStart: number,
  floors: number,
  floorH: number,
  cols: number,
  winColor = "#bae6fd"
) {
  for (let f = 0; f < floors; f++) {
    const wy = yStart + f * floorH;
    for (let c = 0; c < cols; c++) {
      const frac = cols === 1 ? 0 : (c / (cols - 1) - 0.5) * 0.62;
      const wx = frac * w;
      const wz = frac * d;
      const wc = (f + c) % 3 === 0 ? "#fde047" : winColor;
      // Front & Back windows
      parts.push(partBox(w * 0.16, floorH * 0.48, 0.08, wx, wy, d * 0.5 + 0.02, wc));
      parts.push(partBox(w * 0.16, floorH * 0.48, 0.08, wx, wy, -d * 0.5 - 0.02, wc));
      // Left & Right windows
      parts.push(partBox(0.08, floorH * 0.48, d * 0.16, w * 0.5 + 0.02, wy, wz, wc));
      parts.push(partBox(0.08, floorH * 0.48, d * 0.16, -w * 0.5 - 0.02, wy, wz, wc));
    }
  }
}

function mergeNormalized(parts: THREE.BufferGeometry[]): THREE.BufferGeometry {
  const merged = mergeGeometries(parts, false);
  return merged ?? parts[0];
}

export type BuildingArchetype =
  | "house"
  | "townhouse"
  | "apartment"
  | "shop"
  | "mall"
  | "office"
  | "factory";

/** Build normalized unit-footprint (roughly 1m-unit scaled per instance) multi-part low-poly buildings. */
export function createBuildingGeometries(): Record<BuildingArchetype, THREE.BufferGeometry> {
  // 1. Detached House (unit width ~1, depth ~1, height ~1.2)
  const houseParts: THREE.BufferGeometry[] = [
    partBox(1.06, 0.1, 1.06, 0, 0.05, 0, "#94a3b8"), // stone plinth
    partBox(1.0, 0.65, 1.0, 0, 0.42, 0, "#ffffff"), // walls (tinted by instanceColor)
    partCone(0.84, 0.45, 4, 0, 0.96, 0, "#ea580c", Math.PI / 4), // pitched roof
    partBox(0.14, 0.35, 0.14, 0.25, 0.95, -0.2, "#9a3412"), // chimney
    partBox(0.28, 0.08, 0.22, 0, 0.06, 0.58, "#cbd5e1"), // porch step
    partBox(0.18, 0.36, 0.06, 0, 0.28, 0.5, "#78350f"), // front door
  ];
  addWindowGrid(houseParts, 1.0, 1.0, 0.45, 1, 0.5, 2);

  // 2. Townhouse (stepped dual unit)
  const townParts: THREE.BufferGeometry[] = [
    partBox(1.06, 0.1, 1.04, 0, 0.05, 0, "#64748b"),
    partBox(0.49, 0.92, 0.98, -0.25, 0.51, 0, "#ffffff"),
    partBox(0.49, 0.85, 0.94, 0.25, 0.47, 0.02, "#e2e8f0"),
    partCone(0.42, 0.34, 4, -0.25, 1.12, 0, "#0f766e", Math.PI / 4),
    partCone(0.42, 0.34, 4, 0.25, 1.05, 0.02, "#c2410c", Math.PI / 4),
    partBox(0.32, 0.06, 0.18, -0.25, 0.54, 0.54, "#cbd5e1"), // balcony
    partBox(0.32, 0.06, 0.18, 0.25, 0.5, 0.54, "#cbd5e1"),
  ];
  addWindowGrid(townParts, 0.96, 0.96, 0.32, 2, 0.32, 2);

  // 3. Apartment Block (balcony bands + rooftop tank)
  const aptParts: THREE.BufferGeometry[] = [
    partBox(1.04, 0.18, 1.04, 0, 0.09, 0, "#475569"), // lobby base
    partBox(1.0, 1.35, 0.96, 0, 0.85, 0, "#ffffff"),
    partBox(1.06, 0.06, 1.02, 0, 0.55, 0, "#cbd5e1"), // balcony band 1
    partBox(1.06, 0.06, 1.02, 0, 0.92, 0, "#cbd5e1"), // balcony band 2
    partBox(1.06, 0.06, 1.02, 0, 1.28, 0, "#cbd5e1"), // balcony band 3
    partBox(1.04, 0.1, 1.0, 0, 1.56, 0, "#334155"), // roof parapet
    partBox(0.28, 0.22, 0.28, -0.2, 1.7, -0.15, "#64748b"), // penthouse/HVAC
  ];
  addWindowGrid(aptParts, 1.0, 0.96, 0.36, 4, 0.3, 3);

  // 4. Commercial Shop (storefront + striped awning)
  const shopParts: THREE.BufferGeometry[] = [
    partBox(1.05, 0.08, 1.05, 0, 0.04, 0, "#64748b"),
    partBox(1.0, 0.92, 1.0, 0, 0.5, 0, "#ffffff"),
    partBox(0.84, 0.32, 0.08, 0, 0.24, 0.5, "#38bdf8"), // glass storefront
    partBox(0.96, 0.12, 0.24, 0, 0.45, 0.58, "#ef4444", 0.3, 0, 0), // red shop awning
    partBox(1.06, 0.12, 1.06, 0, 1.0, 0, "#1e293b"), // cornice
  ];
  addWindowGrid(shopParts, 1.0, 1.0, 0.72, 1, 0.35, 3);

  // 5. Shopping Complex (wide podium + glass atrium)
  const mallParts: THREE.BufferGeometry[] = [
    partBox(1.08, 0.48, 1.08, 0, 0.24, 0, "#ffffff"),
    partBox(0.76, 0.42, 0.76, 0, 0.69, 0, "#e2e8f0"),
    partBox(0.45, 0.55, 1.12, 0, 0.28, 0, "#38bdf8"), // glass atrium entrance
    partBox(0.56, 0.16, 0.56, 0, 0.96, 0, "#0ea5e9"), // skylight
    partBox(0.4, 0.18, 0.1, 0, 0.62, 0.55, "#f59e0b"), // marquee sign
  ];
  addWindowGrid(mallParts, 1.08, 1.08, 0.28, 1, 0.35, 4);

  // 6. Office Tower (stepped skyscraper + spire)
  const officeParts: THREE.BufferGeometry[] = [
    partBox(1.06, 0.35, 1.06, 0, 0.175, 0, "#334155"), // podium
    partBox(0.96, 1.75, 0.96, 0, 1.22, 0, "#ffffff"),
    partBox(0.74, 0.62, 0.74, 0, 2.4, 0, "#e0f2fe"), // upper setback
    partBox(0.8, 0.08, 0.8, 0, 2.74, 0, "#1e293b"), // crown
    partCylinder(0.02, 0.04, 0.48, 6, 0, 2.98, 0, "#94a3b8"), // spire
  ];
  addWindowGrid(officeParts, 0.96, 0.96, 0.55, 5, 0.32, 3, "#7dd3fc");

  // 7. Industrial Warehouse / Factory (sawtooth roof + silo + smokestack)
  const factoryParts: THREE.BufferGeometry[] = [
    partBox(1.08, 0.08, 1.08, 0, 0.04, 0, "#475569"),
    partBox(1.02, 0.56, 1.0, 0, 0.36, 0, "#ffffff"),
    // 3 sawtooth roof ridges
    partBox(0.3, 0.18, 0.98, -0.32, 0.71, 0, "#64748b", 0, 0, 0.35),
    partBox(0.3, 0.18, 0.98, 0.0, 0.71, 0, "#64748b", 0, 0, 0.35),
    partBox(0.3, 0.18, 0.98, 0.32, 0.71, 0, "#64748b", 0, 0, 0.35),
    // Loading dock doors
    partBox(0.24, 0.32, 0.06, -0.25, 0.2, 0.51, "#334155"),
    partBox(0.24, 0.32, 0.06, 0.25, 0.2, 0.51, "#334155"),
    // Storage silo & tall smokestack
    partCylinder(0.14, 0.14, 0.72, 10, -0.38, 0.4, -0.35, "#cbd5e1"),
    partCylinder(0.06, 0.09, 1.15, 8, 0.36, 0.62, -0.34, "#9a3412"),
  ];

  return {
    house: mergeNormalized(houseParts),
    townhouse: mergeNormalized(townParts),
    apartment: mergeNormalized(aptParts),
    shop: mergeNormalized(shopParts),
    mall: mergeNormalized(mallParts),
    office: mergeNormalized(officeParts),
    factory: mergeNormalized(factoryParts),
  };
}

export type VehicleGeometrySet = {
  car: THREE.BufferGeometry;
  bus: THREE.BufferGeometry;
  lorry: THREE.BufferGeometry;
  police: THREE.BufferGeometry;
  ambulance: THREE.BufferGeometry;
};

/** Build detailed, correctly scaled & oriented (+Z = forward nose when yaw=0? Wait: check SUMO heading!) */
export function createVehicleGeometries(): VehicleGeometrySet {
  // Note: In Three.js with rotation.y = -heading_deg_rad:
  // heading_deg = 0 (SUMO North = +Y -> Three.js -Z), heading_deg = 90 (East = +X -> Three.js +X).
  // When yaw = 0, forward direction is -Z! So nose is at -Z, rear/taillights at +Z!
  const addWheels = (parts: THREE.BufferGeometry[], xOff: number, zPositions: number[], r = 0.34) => {
    for (const zp of zPositions) {
      parts.push(partCylinder(r, r, 0.24, 10, -xOff, r, zp, "#0f172a", 0, 0, Math.PI / 2));
      parts.push(partCylinder(r, r, 0.24, 10, xOff, r, zp, "#0f172a", 0, 0, Math.PI / 2));
      parts.push(partCylinder(r * 0.52, r * 0.52, 0.26, 8, -xOff, r, zp, "#cbd5e1", 0, 0, Math.PI / 2));
      parts.push(partCylinder(r * 0.52, r * 0.52, 0.26, 8, xOff, r, zp, "#cbd5e1", 0, 0, Math.PI / 2));
    }
  };

  // 1. Passenger Car (4.4m long, 1.85m wide) — Nose at -Z
  const carParts: THREE.BufferGeometry[] = [
    partBox(1.85, 0.56, 4.35, 0, 0.58, 0, "#ffffff"), // main body (tinted by instanceColor)
    partBox(1.9, 0.18, 4.44, 0, 0.36, 0, "#1e293b"), // bumpers / skirt
    partBox(1.52, 0.52, 2.15, 0, 1.08, 0.15, "#ffffff"), // roof/cabin shell
    partBox(1.44, 0.42, 1.95, 0, 1.06, 0.12, "#0f172a"), // dark glass wrap
    // Headlights (-Z nose) & Taillights (+Z rear)
    partBox(0.36, 0.14, 0.08, -0.62, 0.62, -2.21, "#fef08a"),
    partBox(0.36, 0.14, 0.08, 0.62, 0.62, -2.21, "#fef08a"),
    partBox(0.4, 0.14, 0.08, -0.6, 0.64, 2.21, "#ef4444"),
    partBox(0.4, 0.14, 0.08, 0.6, 0.64, 2.21, "#ef4444"),
  ];
  addWheels(carParts, 0.88, [-1.32, 1.32], 0.34);

  // 2. Transit Bus (10.5m long, 2.45m wide, 3.0m tall)
  const busParts: THREE.BufferGeometry[] = [
    partBox(2.45, 2.35, 10.4, 0, 1.55, 0, "#ffffff"), // body (tinted amber/yellow)
    partBox(2.48, 0.25, 10.5, 0, 0.5, 0, "#334155"), // lower skirt
    partBox(2.49, 0.78, 9.2, 0, 1.95, -0.1, "#0f172a"), // panoramic window band
    partBox(2.2, 0.9, 0.1, 0, 1.95, -5.22, "#1e293b"), // front windshield
    partBox(1.4, 0.28, 1.6, 0, 2.85, -1.8, "#e2e8f0"), // roof AC pod 1
    partBox(1.4, 0.28, 1.6, 0, 2.85, 2.0, "#e2e8f0"), // roof AC pod 2
    partBox(0.42, 0.18, 0.1, -0.82, 0.78, -5.24, "#fef08a"),
    partBox(0.42, 0.18, 0.1, 0.82, 0.78, -5.24, "#fef08a"),
    partBox(0.42, 0.24, 0.1, -0.85, 0.85, 5.24, "#ef4444"),
    partBox(0.42, 0.24, 0.1, 0.85, 0.85, 5.24, "#ef4444"),
  ];
  addWheels(busParts, 1.15, [-3.3, 3.3], 0.48);

  // 3. Freight Lorry / Truck (9.2m long, 2.45m wide)
  const lorryParts: THREE.BufferGeometry[] = [
    partBox(2.35, 0.28, 9.0, 0, 0.62, 0, "#1e293b"), // chassis
    partBox(2.35, 2.0, 2.45, 0, 1.72, -3.2, "#ef4444"), // front cab (red)
    partBox(2.15, 0.75, 0.1, 0, 2.1, -4.44, "#0f172a"), // cab windshield
    partBox(2.45, 2.55, 6.2, 0, 2.02, 1.35, "#ffffff"), // cargo trailer (tinted by instanceColor)
    partBox(0.4, 0.18, 0.08, -0.82, 0.88, -4.45, "#fef08a"),
    partBox(0.4, 0.18, 0.08, 0.82, 0.88, -4.45, "#fef08a"),
    partBox(0.38, 0.18, 0.08, -0.85, 0.88, 4.5, "#ef4444"),
    partBox(0.38, 0.18, 0.08, 0.85, 0.88, 4.5, "#ef4444"),
  ];
  addWheels(lorryParts, 1.12, [-3.1, 0.8, 3.1], 0.48);

  // 4. Police Cruiser (navy & white + red/blue roof lightbar)
  const policeParts: THREE.BufferGeometry[] = [
    partBox(1.92, 0.58, 4.55, 0, 0.59, 0, "#1e3a8a"), // navy hood/trunk
    partBox(1.95, 0.56, 1.85, 0, 0.6, 0.05, "#f8fafc"), // white patrol doors
    partBox(1.56, 0.52, 2.15, 0, 1.1, 0.15, "#f8fafc"), // white roof
    partBox(1.46, 0.42, 1.95, 0, 1.07, 0.12, "#0f172a"), // windows
    partBox(0.55, 0.18, 0.28, -0.32, 1.44, 0.15, "#ef4444"), // red beacon
    partBox(0.55, 0.18, 0.28, 0.32, 1.44, 0.15, "#3b82f6"), // blue beacon
    partBox(0.36, 0.14, 0.08, -0.64, 0.62, -2.3, "#fef08a"),
    partBox(0.36, 0.14, 0.08, 0.64, 0.62, -2.3, "#fef08a"),
    partBox(0.4, 0.14, 0.08, -0.64, 0.64, 2.3, "#ef4444"),
    partBox(0.4, 0.14, 0.08, 0.64, 0.64, 2.3, "#ef4444"),
  ];
  addWheels(policeParts, 0.9, [-1.38, 1.38], 0.36);

  // 5. Ambulance (white medical box + red stripe + lightbar)
  const ambParts: THREE.BufferGeometry[] = [
    partBox(2.05, 1.15, 1.75, 0, 0.92, -1.75, "#f8fafc"), // front cab
    partBox(1.9, 0.55, 0.1, 0, 1.22, -2.63, "#0f172a"), // windshield
    partBox(2.2, 1.75, 3.55, 0, 1.24, 0.95, "#ffffff"), // patient box
    partBox(2.24, 0.26, 3.6, 0, 1.05, 0.95, "#dc2626"), // red medical stripe
    partBox(0.8, 0.16, 0.32, 0, 2.2, -1.3, "#ef4444"), // emergency roof lightbar
    partBox(0.38, 0.16, 0.08, -0.7, 0.68, -2.65, "#fef08a"),
    partBox(0.38, 0.16, 0.08, 0.7, 0.68, -2.65, "#fef08a"),
    partBox(0.4, 0.2, 0.08, -0.78, 0.75, 2.75, "#ef4444"),
    partBox(0.4, 0.2, 0.08, 0.78, 0.75, 2.75, "#ef4444"),
  ];
  addWheels(ambParts, 1.02, [-1.7, 1.65], 0.4);

  return {
    car: mergeNormalized(carParts),
    bus: mergeNormalized(busParts),
    lorry: mergeNormalized(lorryParts),
    police: mergeNormalized(policeParts),
    ambulance: mergeNormalized(ambParts),
  };
}
