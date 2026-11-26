// Generic shared-vertex mesh + click-driven cartogram warp. Works over any
// GridSource — hex cells today, hand-drawn custom areas later — since it only
// uses the GridSource interface (corners + neighborhood), never hex specifics.
//
// The grid is built once and never recomputed on pan/zoom, so "the area we're
// looking at" stays the whole (and only) playable area. Adjacent cells share
// exact corner points (a mesh, not independent polygons), so growing one cell
// pulls its neighbors' shared corners with it instead of just overlapping them.
import { GridSource } from "./gridTypes.js";

export interface PlanarPoint {
  x: number;
  y: number;
}

interface Vertex {
  base: PlanarPoint;
  cur: PlanarPoint;
  pinned: boolean; // outer-boundary vertices don't move, so the warp fades to zero at the edge
}

export interface WarpConfig {
  clickCap: number; // clicks per cell after which it stops growing
  growthPerClick: number; // fraction of a cell's own radius each click adds
  falloffRings: number; // warp fades to zero this many ring-spacings from the clicked cell
}

export class GridMesh {
  private vertices: Vertex[] = [];
  private vertexIndexByKey = new Map<string, number>();
  private cellVertexIds = new Map<string, number[]>();
  private cellCentroids = new Map<string, PlanarPoint>();
  private clickCounts = new Map<string, number>();
  // Per-cell size measures used to scale growth/falloff, so differently sized cells
  // (e.g. city areas) each grow by a fraction of their own size.
  private cellRadii = new Map<string, number>(); // mean centroid-to-corner distance
  private cellSpacings = new Map<string, number>(); // mean centroid-to-centroid distance to neighbors
  private maxRadius = 0;

  constructor(private source: GridSource, private config: WarpConfig, private refLat: number) {
    this.build();
    this.measureGeometry();
  }

  // Projects lat/lng to a local planar frame (equirectangular around a fixed reference
  // latitude), so the warp math below can use plain Euclidean distance/direction.
  private toPlanar(lat: number, lng: number): PlanarPoint {
    return { x: lng * Math.cos((this.refLat * Math.PI) / 180), y: lat };
  }

  private toLatLng(p: PlanarPoint): [number, number] {
    return [p.y, p.x / Math.cos((this.refLat * Math.PI) / 180)];
  }

  private dist(a: PlanarPoint, b: PlanarPoint): number {
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  // Finds (or creates) the shared vertex at a corner, deduped by rounded coordinates
  // so adjacent cells reuse the exact same point instead of drifting apart.
  private vertexIndex(lat: number, lng: number): number {
    const key = `${lat.toFixed(7)},${lng.toFixed(7)}`;
    let idx = this.vertexIndexByKey.get(key);
    if (idx === undefined) {
      const p = this.toPlanar(lat, lng);
      idx = this.vertices.length;
      this.vertices.push({ base: p, cur: { ...p }, pinned: false });
      this.vertexIndexByKey.set(key, idx);
    }
    return idx;
  }

  private build() {
    const edgeUse = new Map<string, number>(); // how many cells use each edge — an edge used once is on the outer boundary
    for (const cell of this.source.cells) {
      const centroidLat = cell.corners.reduce((s, c) => s + c[0], 0) / cell.corners.length;
      const centroidLng = cell.corners.reduce((s, c) => s + c[1], 0) / cell.corners.length;
      this.cellCentroids.set(cell.id, this.toPlanar(centroidLat, centroidLng));
      const ids = cell.corners.map(([lat, lng]) => this.vertexIndex(lat, lng));
      this.cellVertexIds.set(cell.id, ids);
      ids.forEach((a, i) => {
        const b = ids[(i + 1) % ids.length];
        const key = a < b ? `${a}-${b}` : `${b}-${a}`;
        edgeUse.set(key, (edgeUse.get(key) || 0) + 1);
      });
    }
    for (const [key, uses] of edgeUse) {
      if (uses > 1) continue;
      for (const idx of key.split("-")) this.vertices[Number(idx)].pinned = true;
    }
  }

  // Measures every cell's own radius and neighbor spacing (see cellRadii/cellSpacings).
  private measureGeometry() {
    for (const cell of this.source.cells) {
      const centroid = this.cellCentroids.get(cell.id)!;
      const radii = this.cellVertexIds.get(cell.id)!.map((vi) => this.dist(centroid, this.vertices[vi].base));
      const radius = radii.reduce((a, b) => a + b, 0) / radii.length;
      this.cellRadii.set(cell.id, radius);
      this.maxRadius = Math.max(this.maxRadius, radius);
    }
    for (const cell of this.source.cells) {
      const centroid = this.cellCentroids.get(cell.id)!;
      const neighbors = this.source.neighborhood(cell.id, 1).filter((id) => id !== cell.id);
      const spacing = neighbors.length
        ? neighbors.reduce((s, id) => s + this.dist(centroid, this.cellCentroids.get(id)!), 0) / neighbors.length
        : this.cellRadii.get(cell.id)! * 1.7;
      this.cellSpacings.set(cell.id, spacing);
    }
  }

  // Registers one click on a cell (capped) and recomputes the warp. Returns false if
  // the cell was already at the cap, so the caller knows a redraw isn't needed.
  click(cellId: string): boolean {
    const current = this.clickCounts.get(cellId) || 0;
    if (current >= this.config.clickCap) return false;
    this.clickCounts.set(cellId, current + 1);
    this.recompute();
    return true;
  }

  clickCountFor(cellId: string): number {
    return this.clickCounts.get(cellId) || 0;
  }

  // Rebuilds every vertex's displaced position from scratch based on current click
  // counts, so the warp is state-driven (a function of click counts) rather than
  // path-dependent (order clicks happened in).
  private recompute() {
    for (const v of this.vertices) v.cur = { ...v.base };

    const ringLimit = Math.ceil(this.config.falloffRings);
    for (const [cellId, count] of this.clickCounts) {
      if (count <= 0) continue;
      const growth = Math.min(count, this.config.clickCap) * this.config.growthPerClick;
      const centroid = this.cellCentroids.get(cellId)!;
      const radius = this.cellRadii.get(cellId)!;
      const spacing = this.cellSpacings.get(cellId)!;

      const touched = new Set<number>();
      for (const affectedId of this.source.neighborhood(cellId, ringLimit)) {
        const ids = this.cellVertexIds.get(affectedId);
        if (ids) for (const vi of ids) touched.add(vi);
      }

      for (const vi of touched) {
        const v = this.vertices[vi];
        if (v.pinned) continue;
        const d = this.dist(v.base, centroid);
        const falloff = Math.max(0, Math.min(1, 1 - (d - radius) / (this.config.falloffRings * spacing)));
        if (falloff <= 0) continue;
        const len = d || 1;
        const magnitude = radius * growth * falloff;
        v.cur.x += ((v.base.x - centroid.x) / len) * magnitude;
        v.cur.y += ((v.base.y - centroid.y) / len) * magnitude;
      }
    }

    // Safety clamp: caps how far any single vertex can drift, in case several
    // fully-grown neighbors stack their pushes.
    const maxDrift = this.maxRadius * 1.5;
    for (const v of this.vertices) {
      const drift = this.dist(v.cur, v.base);
      if (drift > maxDrift) {
        const scale = maxDrift / drift;
        v.cur.x = v.base.x + (v.cur.x - v.base.x) * scale;
        v.cur.y = v.base.y + (v.cur.y - v.base.y) * scale;
      }
    }
  }

  // Current (possibly warped) lat/lng corners for one cell, ready to feed into
  // L.polygon.setLatLngs().
  cellLatLngs(cellId: string): [number, number][] {
    return this.cellVertexIds.get(cellId)!.map((vi) => this.toLatLng(this.vertices[vi].cur));
  }

  // Warps an arbitrary point (e.g. a POI marker) by averaging the current
  // displacement of its containing cell's corner vertices, weighted by inverse
  // distance to each corner. Approximate (not exact barycentric interpolation)
  // but cheap and visually smooth enough for markers riding along with the warp.
  warpPoint(lat: number, lng: number): [number, number] {
    const cellId = this.source.cellContaining(lat, lng);
    if (!cellId) return [lat, lng];
    const vertexIds = this.cellVertexIds.get(cellId);
    if (!vertexIds) return [lat, lng];

    const p = this.toPlanar(lat, lng);
    let weightSum = 0;
    let dx = 0;
    let dy = 0;
    for (const vi of vertexIds) {
      const v = this.vertices[vi];
      const d = this.dist(p, v.base) || 1e-6;
      const w = 1 / d;
      weightSum += w;
      dx += w * (v.cur.x - v.base.x);
      dy += w * (v.cur.y - v.base.y);
    }
    if (weightSum === 0) return [lat, lng];
    return this.toLatLng({ x: p.x + dx / weightSum, y: p.y + dy / weightSum });
  }
}
