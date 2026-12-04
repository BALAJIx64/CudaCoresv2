import { describe, expect, it } from 'vitest';
import {
  computeDirectedEdgeGeometry,
  EDGE_ENDPOINTS,
  JUNCTION_COORDINATES,
  metreToSvg,
  TOPOLOGY_EDGES,
  TOPOLOGY_JUNCTIONS,
} from '../constants/topology';

describe('topology & coordinate projection', () => {
  it('defines 4 junctions and 24 directed logical edges', () => {
    expect(TOPOLOGY_JUNCTIONS).toHaveLength(4);
    expect(TOPOLOGY_EDGES).toHaveLength(24);
    expect(Object.keys(EDGE_ENDPOINTS)).toHaveLength(24);
    expect(EDGE_ENDPOINTS.A_B).toEqual(['A', 'B']);
    expect(EDGE_ENDPOINTS.B_B_N).toEqual(['B', 'B_N']);
  });

  it('maps metre coordinates to SVG with y-inversion', () => {
    const a = metreToSvg(JUNCTION_COORDINATES.A.x, JUNCTION_COORDINATES.A.y);
    const b = metreToSvg(JUNCTION_COORDINATES.B.x, JUNCTION_COORDINATES.B.y);
    const c = metreToSvg(JUNCTION_COORDINATES.C.x, JUNCTION_COORDINATES.C.y);
    const d = metreToSvg(JUNCTION_COORDINATES.D.x, JUNCTION_COORDINATES.D.y);

    // North junctions (y=200) must sit higher on SVG screen (smaller y) than South junctions (y=0)
    expect(a.y).toBeLessThan(c.y);
    expect(b.y).toBeLessThan(d.y);
    expect(a.y).toBeCloseTo(b.y);
    expect(c.y).toBeCloseTo(d.y);

    // West junctions (x=0) must sit left (smaller x) of East junctions (x=200)
    expect(a.x).toBeLessThan(b.x);
    expect(c.x).toBeLessThan(d.x);
  });

  it('separates opposing directed edges A_B and B_A via lane offset', () => {
    const ab = computeDirectedEdgeGeometry('A', 'B');
    const ba = computeDirectedEdgeGeometry('B', 'A');
    expect(ab).not.toBeNull();
    expect(ba).not.toBeNull();
    expect(ab!.midY).not.toBeCloseTo(ba!.midY);
  });
});
