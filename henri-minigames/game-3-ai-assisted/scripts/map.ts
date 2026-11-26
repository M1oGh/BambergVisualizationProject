declare const L: typeof import("leaflet");

export const BASE_TILE_URL = "https://tile.openstreetmap.bzh/ca/{z}/{x}/{y}.png"; // default basemap, also used by the overview map

// Creates the base Leaflet map for the playable area: an OSM tile layer, fit and
// capped to bounds, with double-click zoom disabled (it conflicts with cell clicks).
// The grid is a fixed mesh built once for `bounds` (see gridMesh.ts) — panning or
// zooming past that area would show real map with no grid over it, so both are
// locked to keep the view matching the mesh.
//
// `onReady` fires once the view is set AND the base tile layer has finished loading
// its initial tiles — grid setup (which needs the final zoom) and the map-warp
// renderer (which needs loaded tile <img>s to rasterize) both wait for this rather
// than running right after this function returns, since sizing/loading are async.
export function createMap(bounds: L.LatLngBounds, onReady: (map: L.Map, baseTileLayer: L.TileLayer) => void): L.Map {
  const map = L.map("map", {
    // Dragging is off, not just bounded: the warp canvas is a bitmap painted for one
    // fixed view (see mapWarpRenderer.ts). Leaflet re-projects the grid's SVG polygons
    // live on every pan, but panning just drags the canvas's pane along with a CSS
    // transform — the pixels themselves don't move to match, so even bounded panning
    // would immediately desync the warped map from the grid.
    dragging: false,
    keyboard: false,
    maxBounds: bounds,
    maxBoundsViscosity: 1.0, // belt-and-suspenders in case dragging is ever turned back on
    // The view is only ever set once (see setView below) and then locked, so there's
    // no ongoing pan/zoom to animate — and disabling it means tiles land at their
    // final pixel position immediately instead of mid-CSS-transition, which matters
    // because the map-warp renderer snapshots tile positions off the live DOM.
    zoomAnimation: false,
    fadeAnimation: false,
  });
  map.doubleClickZoom.disable();

  var OpenStreetMap_CAT = L.tileLayer(BASE_TILE_URL, {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, Tiles courtesy of <a href="https://www.openstreetmap.cat" target="_blank">Breton OpenStreetMap Team</a>'
  }as L.TileLayerOptions).addTo(map);

  var Stadia_AlidadeSmooth = L.tileLayer('https://tiles.stadiamaps.com/tiles/alidade_smooth/{z}/{x}/{y}{r}.{ext}', {
      attribution: '&copy; <a href="https://www.stadiamaps.com/" target="_blank">Stadia Maps</a> &copy; <a href="https://openmaptiles.org/" target="_blank">OpenMapTiles</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      ext: 'png'} as L.TileLayerOptions);

  var Stadia_AlidadeSmoothDark = L.tileLayer('https://tiles.stadiamaps.com/tiles/alidade_smooth_dark/{z}/{x}/{y}{r}.{ext}', {
      attribution: '&copy; <a href="https://www.stadiamaps.com/" target="_blank">Stadia Maps</a> &copy; <a href="https://openmaptiles.org/" target="_blank">OpenMapTiles</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      ext: 'png'
  } as L.TileLayerOptions);

  var OpenStreetMap_Mapnik = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
	  maxZoom: 19,
	  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  } as L.TileLayerOptions);

  var tiles_maps = {
  "OSM": OpenStreetMap_CAT, "Smooth" : Stadia_AlidadeSmooth, "Smooth_Dark": Stadia_AlidadeSmoothDark, "Standard": OpenStreetMap_Mapnik
  };

  L.control.layers(tiles_maps).addTo(map);

  // The #map container can still measure as 0x0 right when this module runs — a
  // race between the module script executing and the page's flex layout settling —
  // so fitBounds would otherwise compute its zoom off a 0x0 box. ResizeObserver
  // fires once the container actually has a real size (and isn't paused when the
  // tab is backgrounded, unlike requestAnimationFrame, so this stays reliable even
  // if the page loads in a background tab).
  const container = document.getElementById("map")!;
  const observer = new ResizeObserver(() => {
    if (container.clientWidth === 0 || container.clientHeight === 0) return;
    observer.disconnect();
    // Computed and applied in one setView() rather than fitBounds() + a follow-up
    // setZoom() — two separate view changes leave a brief window where both the old
    // and new zoom's tiles are in the DOM at once, which corrupts the basemap
    // snapshot the map-warp renderer takes (see mapWarpRenderer.ts).
    const targetZoom = map.getBoundsZoom(bounds) + 1; // +1: a bit tighter than a bare fit
    map.setMinZoom(targetZoom);
    map.setMaxZoom(targetZoom); // zoom is locked to a single level — see the doc comment above on why
    map.setView(bounds.getCenter(), targetZoom);
    OpenStreetMap_CAT.once("load", () => onReady(map, OpenStreetMap_CAT));
  });
  observer.observe(container);

  return map;
}
