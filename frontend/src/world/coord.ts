import type { Point3D } from "../types/contracts";

/** Convert Brain V2 z-up meters (x_m, y_m, z_m) to Three.js y-up [x, y, z]. */
export function toThreePos(p: Point3D, yOffset = 0): [number, number, number] {
  return [p.x_m, p.z_m + yOffset, -p.y_m];
}

/** Convert SUMO heading_deg (0 = +Y North, 90 = +X East) to Three.js rotation.y (rad). */
export function headingDegToThreeYaw(headingDeg: number): number {
  return -((headingDeg * Math.PI) / 180);
}
