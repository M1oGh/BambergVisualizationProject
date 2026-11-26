// The only file that knows about H3 hexagons. If the grid is ever swapped for
// hand-drawn custom areas, write a new file implementing GridSource (same shape)
// and point main.ts at it instead — gridMesh.ts/gridRender.ts don't change.
declare const L: typeof import("leaflet");
declare const h3: any;
import { GridSource, CellBoundary } from "./gridTypes.js";

export function createHexGridSource(bounds: L.LatLngBounds, resolution: number): GridSource {
  const cellIds: string[] = h3.polygonToCells(
    [
      [bounds.getNorth(), bounds.getWest()],
      [bounds.getNorth(), bounds.getEast()],
      [bounds.getSouth(), bounds.getEast()],
      [bounds.getSouth(), bounds.getWest()],
    ],
    resolution
  );
  const cellIdSet = new Set(cellIds);

  const cells: CellBoundary[] = cellIds.map((id) => ({
    id,
    corners: h3.cellToBoundary(id) as [number, number][],
  }));

  return {
    cells,

    neighborhood(cellId, rings) {
      return h3.gridDisk(cellId, rings).filter((id: string) => cellIdSet.has(id));
    },

    cellContaining(lat, lng) {
      const id = h3.latLngToCell(lat, lng, resolution);
      return cellIdSet.has(id) ? id : null;
    },
  };
}
