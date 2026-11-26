// Draws the grid as Leaflet polygons and wires up click-to-grow. Knows nothing
// about hex vs. custom cells — just draws whatever corners GridMesh hands it.
declare const L: typeof import("leaflet");
import { GridSource } from "./gridTypes.js";
import { GridMesh } from "./gridMesh.js";

export interface CellColorScale {
  (count: number, cap: number): string;
}

// Interpolates a color from grey (untouched) through orange to red (at the click cap).
export const defaultCellColorScale: CellColorScale = (count, cap) => {
  const t = Math.min(count / cap, 1);
  const grey: [number, number, number] = [136, 136, 136];
  const orange: [number, number, number] = [244, 162, 97];
  const red: [number, number, number] = [230, 57, 70];
  const [a, b, mixT] = t < 0.5 ? [grey, orange, t / 0.5] : [orange, red, (t - 0.5) / 0.5];
  const mix = a.map((v, i) => Math.round(v + (b[i] - v) * mixT));
  return `rgb(${mix[0]}, ${mix[1]}, ${mix[2]})`;
};

export interface GridRenderHandle {
  layer: L.LayerGroup; // holds every cell polygon, for show/hide
  setCellTooltip(id: string, html: string | null): void;
}

// Draws all cells into one layer group (returned, so callers can show/hide the whole grid)
// and wires up click-to-grow on each cell.
export function renderGrid(
  map: L.Map,
  source: GridSource,
  mesh: GridMesh,
  clickCap: number,
  colorScale = defaultCellColorScale,
  onChange?: () => void // fired after a click actually grows a cell — e.g. to redraw the warped basemap in sync
): GridRenderHandle {
  const layer = L.layerGroup().addTo(map);
  const polygons = new Map<string, L.Polygon>();

  // Creates or updates one cell's polygon from its current (warped) corners and click count.
  function redrawCell(id: string) {
    const latlngs = mesh.cellLatLngs(id);
    const style = { color: colorScale(mesh.clickCountFor(id), clickCap), weight: 2, fillOpacity: 0 };
    const existing = polygons.get(id);
    if (existing) {
      existing.setLatLngs(latlngs);
      existing.setStyle(style);
    } else {
      const polygon = L.polygon(latlngs, style).addTo(layer);
      polygon.on("click", () => {
        if (mesh.click(id)) {
          redrawAll();
          onChange?.();
        }
      });
      polygons.set(id, polygon);
    }
  }

  // Redraws every cell, since one click's warp also moves the neighbouring cells.
  function redrawAll() {
    for (const cell of source.cells) redrawCell(cell.id);
  }

  // Sets (or clears, with null) the hover tooltip of one cell; it follows the cursor.
  function setCellTooltip(id: string, html: string | null) {
    const polygon = polygons.get(id);
    if (!polygon) return;
    polygon.unbindTooltip();
    if (html) polygon.bindTooltip(html, { sticky: true });
  }

  redrawAll();
  return { layer, setCellTooltip };
}
