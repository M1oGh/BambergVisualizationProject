// Shared contract between "what shape are the cells" (a GridSource) and "how does
// the warp/rendering work" (gridMesh.ts, gridRender.ts). Mesh/render code only ever
// talks to this interface, so swapping the hex grid for a hand-drawn custom-area
// grid later is a matter of writing a new GridSource — no changes needed elsewhere.

export interface CellBoundary {
  id: string; // stable unique id for the cell
  corners: [number, number][]; // [lat, lng] polygon corners, in winding order
  label?: string; // human-readable name, for sources whose cells have one (e.g. city areas)
}

export interface GridSource {
  cells: CellBoundary[];

  // Ids of cells within `rings` steps of `cellId` (including itself), used to spread
  // the click-warp falloff outward. Hex grids get this for free from h3 (gridDisk);
  // a custom polygon grid would derive it from shared edges/adjacency instead.
  neighborhood(cellId: string, rings: number): string[];

  // Finds which cell (if any) contains a given lat/lng — used to warp things that
  // aren't grid cells themselves, e.g. POI markers, by looking up which cell they
  // fall in and reusing that cell's vertex displacement.
  cellContaining(lat: number, lng: number): string | null;
}
