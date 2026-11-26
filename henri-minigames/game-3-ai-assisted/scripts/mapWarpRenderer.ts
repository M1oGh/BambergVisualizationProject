// Warps the basemap underneath the grid to match it, since Leaflet can't distort
// tiles itself. Approach: rasterize the loaded OSM tiles into an offscreen canvas
// once (a frozen snapshot), then redraw that snapshot warped through the same
// per-cell triangle mesh as the grid overlay (gridMesh.ts) every time the grid
// changes. This only works because panning/zooming are locked to the starting
// view (see map.ts) — the snapshot never needs to be retaken.
declare const L: typeof import("leaflet");
import { GridSource } from "./gridTypes.js";
import { GridMesh } from "./gridMesh.js";

import { Point, Triangle, snapshotTiles, drawTexturedTriangle } from "./warpCanvas.js";

export class MapWarpRenderer {
  private pane: HTMLElement;
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D;
  private snapshot: HTMLCanvasElement | null = null;
  // Each cell fan-triangulated (centroid + each edge) in its BASE, unwarped
  // container-pixel position. Fixed once built — only the destination triangles
  // change as the mesh warps.
  private baseTriangles = new Map<string, Triangle[]>();

  // `paneName` must be unique per renderer.
  constructor(private map: L.Map, private source: GridSource, private mesh: GridMesh, paneName = "warpCanvasPane") {
    const pane = map.createPane(paneName);
    this.pane = pane;
    pane.style.zIndex = "200"; // same stacking position as tiles — visually replaces them
    pane.style.pointerEvents = "none";
    this.canvas = L.DomUtil.create("canvas", "", pane) as HTMLCanvasElement;
    this.ctx = this.canvas.getContext("2d")!;
  }

  // Call once the tile layer has finished loading its tiles: snapshots what's on
  // screen and draws frame one (the caller then hides the live tile layer).
  start() {
    const size = this.map.getSize();
    this.canvas.width = size.x;
    this.canvas.height = size.y;
    this.snapshot = snapshotTiles(this.map);

    this.buildBaseTriangles();
    this.redraw();
  }

  // Shows or hides this renderer's canvas. The snapshot stays valid because it is only ever
  // shown again at the exact view it was taken at. Hiding the live tile layer is the caller's job.
  setActive(active: boolean) {
    this.pane.style.display = active ? "" : "none";
  }

  private toPoint(lat: number, lng: number): Point {
    const p = this.map.latLngToContainerPoint([lat, lng]);
    return { x: p.x, y: p.y };
  }

  private cellCentroidLatLng(cornersLatLng: [number, number][]): [number, number] {
    const lat = cornersLatLng.reduce((s, c) => s + c[0], 0) / cornersLatLng.length;
    const lng = cornersLatLng.reduce((s, c) => s + c[1], 0) / cornersLatLng.length;
    return [lat, lng];
  }

  private buildBaseTriangles() {
    for (const cell of this.source.cells) {
      const corners = cell.corners.map(([lat, lng]) => this.toPoint(lat, lng));
      const [cLat, cLng] = this.cellCentroidLatLng(cell.corners);
      const centroid = this.toPoint(cLat, cLng);
      const tris: Triangle[] = corners.map((c, i) => [centroid, c, corners[(i + 1) % corners.length]]);
      this.baseTriangles.set(cell.id, tris);
    }
  }

  // Redraws the whole warped basemap from the frozen snapshot. Call after any
  // change to the mesh (e.g. a grid click) to keep the map in sync with the grid.
  redraw() {
    if (!this.snapshot) return;
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);

    for (const cell of this.source.cells) {
      const baseTris = this.baseTriangles.get(cell.id)!;
      const warpedCorners = this.mesh.cellLatLngs(cell.id).map(([lat, lng]) => this.toPoint(lat, lng));
      const [baseCLat, baseCLng] = this.cellCentroidLatLng(cell.corners);
      const [warpedCLat, warpedCLng] = this.mesh.warpPoint(baseCLat, baseCLng);
      const warpedCentroid = this.toPoint(warpedCLat, warpedCLng);

      baseTris.forEach((baseTri, i) => {
        const dst: Triangle = [warpedCentroid, warpedCorners[i], warpedCorners[(i + 1) % warpedCorners.length]];
        drawTexturedTriangle(this.ctx, this.snapshot!, baseTri, dst);
      });
    }
  }
}
