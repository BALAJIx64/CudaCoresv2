import type { EdgeId, JunctionId, TopologyEdge, TopologyJunction } from '../types/contract';

/**
 * Shared logical topology matching backend/contracts/topology.py and data/samples/topology.json.
 * Coordinates are in metres with +y pointing North (up).
 */
export const JUNCTION_COORDINATES: Record<JunctionId, { x: number; y: number }> = {
  A: { x: 0, y: 200 },
  B: { x: 200, y: 200 },
  C: { x: 0, y: 0 },
  D: { x: 200, y: 0 },
};

/**
 * External boundary node coordinates (metres) used solely for laying out external arm edges in SVG.
 */
export const EXTERNAL_NODE_COORDINATES: Record<string, { x: number; y: number; label: string }> = {
  A_N: { x: 0, y: 295, label: 'A North' },
  A_W: { x: -95, y: 200, label: 'A West' },
  B_N: { x: 200, y: 295, label: 'B North' },
  B_E: { x: 295, y: 200, label: 'B East' },
  C_S: { x: 0, y: -95, label: 'C South' },
  C_W: { x: -95, y: 0, label: 'C West' },
  D_S: { x: 200, y: -95, label: 'D South' },
  D_E: { x: 295, y: 0, label: 'D East' },
};

export const ALL_NODE_COORDINATES: Record<string, { x: number; y: number }> = {
  ...JUNCTION_COORDINATES,
  A_N: EXTERNAL_NODE_COORDINATES.A_N,
  A_W: EXTERNAL_NODE_COORDINATES.A_W,
  B_N: EXTERNAL_NODE_COORDINATES.B_N,
  B_E: EXTERNAL_NODE_COORDINATES.B_E,
  C_S: EXTERNAL_NODE_COORDINATES.C_S,
  C_W: EXTERNAL_NODE_COORDINATES.C_W,
  D_S: EXTERNAL_NODE_COORDINATES.D_S,
  D_E: EXTERNAL_NODE_COORDINATES.D_E,
};

export const TOPOLOGY_JUNCTIONS: TopologyJunction[] = [
  { junction_id: 'A', ...JUNCTION_COORDINATES.A },
  { junction_id: 'B', ...JUNCTION_COORDINATES.B },
  { junction_id: 'C', ...JUNCTION_COORDINATES.C },
  { junction_id: 'D', ...JUNCTION_COORDINATES.D },
];

export const TOPOLOGY_EDGES: TopologyEdge[] = [
  { edge_id: 'A_B', from_node: 'A', to_node: 'B' },
  { edge_id: 'B_A', from_node: 'B', to_node: 'A' },
  { edge_id: 'A_C', from_node: 'A', to_node: 'C' },
  { edge_id: 'C_A', from_node: 'C', to_node: 'A' },
  { edge_id: 'B_D', from_node: 'B', to_node: 'D' },
  { edge_id: 'D_B', from_node: 'D', to_node: 'B' },
  { edge_id: 'C_D', from_node: 'C', to_node: 'D' },
  { edge_id: 'D_C', from_node: 'D', to_node: 'C' },
  { edge_id: 'A_N_A', from_node: 'A_N', to_node: 'A' },
  { edge_id: 'A_A_N', from_node: 'A', to_node: 'A_N' },
  { edge_id: 'A_W_A', from_node: 'A_W', to_node: 'A' },
  { edge_id: 'A_A_W', from_node: 'A', to_node: 'A_W' },
  { edge_id: 'B_N_B', from_node: 'B_N', to_node: 'B' },
  { edge_id: 'B_B_N', from_node: 'B', to_node: 'B_N' },
  { edge_id: 'B_E_B', from_node: 'B_E', to_node: 'B' },
  { edge_id: 'B_B_E', from_node: 'B', to_node: 'B_E' },
  { edge_id: 'C_S_C', from_node: 'C_S', to_node: 'C' },
  { edge_id: 'C_C_S', from_node: 'C', to_node: 'C_S' },
  { edge_id: 'C_W_C', from_node: 'C_W', to_node: 'C' },
  { edge_id: 'C_C_W', from_node: 'C', to_node: 'C_W' },
  { edge_id: 'D_S_D', from_node: 'D_S', to_node: 'D' },
  { edge_id: 'D_D_S', from_node: 'D', to_node: 'D_S' },
  { edge_id: 'D_E_D', from_node: 'D_E', to_node: 'D' },
  { edge_id: 'D_D_E', from_node: 'D', to_node: 'D_E' },
];

export const EDGE_ENDPOINTS: Record<EdgeId, [string, string]> = TOPOLOGY_EDGES.reduce(
  (acc, edge) => {
    acc[edge.edge_id] = [edge.from_node, edge.to_node];
    return acc;
  },
  {} as Record<EdgeId, [string, string]>
);

export const SVG_VIEWBOX = {
  width: 560,
  height: 520,
  worldCenterX: 100,
  worldCenterY: 100,
  scale: 1.05,
};

/**
 * Converts metre coordinates (x east, y north/up) to SVG pixel coordinates (x right, y down).
 * Explicitly inverts the y axis so A=(0,200) and B=(200,200) sit at the top of the network.
 */
export function metreToSvg(x: number, y: number): { x: number; y: number } {
  return {
    x: SVG_VIEWBOX.width / 2 + (x - SVG_VIEWBOX.worldCenterX) * SVG_VIEWBOX.scale,
    y: SVG_VIEWBOX.height / 2 - (y - SVG_VIEWBOX.worldCenterY) * SVG_VIEWBOX.scale,
  };
}

export interface DirectedSegmentGeometry {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  midX: number;
  midY: number;
  angleDeg: number;
}

/**
 * Computes an offset directed line segment in SVG coordinates between two topology nodes,
 * separating opposing bidirectional links (e.g. A_B vs B_A) and trimming at junction circles.
 */
export function computeDirectedEdgeGeometry(
  fromNode: string,
  toNode: string,
  laneOffsetPx = 8,
  trimFromPx = 22,
  trimToPx = 22
): DirectedSegmentGeometry | null {
  const fromMetres = ALL_NODE_COORDINATES[fromNode];
  const toMetres = ALL_NODE_COORDINATES[toNode];
  if (!fromMetres || !toMetres) {
    return null;
  }

  const p1 = metreToSvg(fromMetres.x, fromMetres.y);
  const p2 = metreToSvg(toMetres.x, toMetres.y);
  const dx = p2.x - p1.x;
  const dy = p2.y - p1.y;
  const len = Math.hypot(dx, dy);
  if (len === 0) {
    return null;
  }

  const ux = dx / len;
  const uy = dy / len;
  // Perpendicular right-hand normal in SVG space (y-down)
  const nx = -uy;
  const ny = ux;

  const isFromJunction = fromNode in JUNCTION_COORDINATES;
  const isToJunction = toNode in JUNCTION_COORDINATES;
  const startTrim = isFromJunction ? trimFromPx : 6;
  const endTrim = isToJunction ? trimToPx : 6;

  const x1 = p1.x + ux * startTrim + nx * laneOffsetPx;
  const y1 = p1.y + uy * startTrim + ny * laneOffsetPx;
  const x2 = p2.x - ux * endTrim + nx * laneOffsetPx;
  const y2 = p2.y - uy * endTrim + ny * laneOffsetPx;

  return {
    x1,
    y1,
    x2,
    y2,
    midX: (x1 + x2) / 2,
    midY: (y1 + y2) / 2,
    angleDeg: (Math.atan2(dy, dx) * 180) / Math.PI,
  };
}
