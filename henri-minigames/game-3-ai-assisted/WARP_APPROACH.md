# Grid warp & map warp — approach notes

## Goal
A hex grid over Bamberg where clicking a cell grows it (cartogram-style), and the
map underneath warps along with it — Leaflet can't distort tiles natively, so the
basemap is handled separately from the grid.

## Module layout (built for a future grid-shape swap)
- **`gridTypes.ts`** — the `GridSource` contract: `cells` (id + lat/lng corners),
  `neighborhood(id, rings)`, `cellContaining(lat, lng)`. Everything else only
  depends on this interface.
- **`gridSourceHex.ts`** — the *only* file that knows about H3 hexagons. Swapping
  the grid for hand-drawn custom areas later means writing one new file that
  implements `GridSource`; nothing else changes.
- **`gridMesh.ts`** (`GridMesh` class) — the warp engine. Grid-shape agnostic.
- **`gridRender.ts`** — draws `L.polygon`s from `GridMesh`, wires click → grow.
- **`mapWarpRenderer.ts`** (`MapWarpRenderer` class) — warps the basemap in sync.
- **`map.ts`** — base Leaflet map: fixed view, tile layers, pan/zoom lock.
- **`main.ts`** — wires it all together for this specific game.

## Grid warp (`GridMesh`)
- Builds a **shared-vertex mesh**: adjacent cells reuse the exact same corner
  point (deduped by rounded lat/lng), so growing one cell pulls its neighbors'
  shared corners with it instead of just overlapping them.
- Each vertex has a `base` (original) and `cur` (current, possibly displaced)
  position, stored in a local planar projection (equirectangular around one
  reference latitude) so displacement math is plain Euclidean, not geodesic.
- Outer-boundary vertices (touched by fewer cells than an interior vertex would
  be) are **pinned** — never move — so the warp fades to nothing at the edge of
  the playable area.
- On a click: recompute *every* vertex from scratch based on total click counts
  (state-driven, not path-dependent), pushing nearby vertices outward from the
  clicked cell's centroid with a falloff that fades over N "rings" of neighbors,
  capped so no vertex can drift more than 1.5× a cell's own radius.
- `warpPoint(lat, lng)` warps an arbitrary point (e.g. a POI marker) by finding
  its containing cell and inverse-distance-weighting that cell's corner
  displacements — approximate, not exact barycentric interpolation, but cheap
  and smooth enough for markers. Not wired into POI rendering yet by choice.

## Map warp (`MapWarpRenderer`)
Leaflet renders tiles as plain `<img>`s — no way to distort them directly. Instead:

1. **Rasterize once**: after the base tile layer finishes loading, read every
   loaded tile `<img>`'s actual on-screen position (`getBoundingClientRect()`)
   and draw it into an offscreen canvas. This produces a frozen snapshot of the
   basemap exactly as rendered — no need to reverse-engineer Leaflet's internal
   pane transform math.
2. **Triangulate**: fan-triangulate each grid cell (centroid + each edge) in its
   **base** (unwarped) container-pixel position — computed once, since the base
   geometry never changes.
3. **Redraw warped**: on every grid change, compute each cell's **current**
   (possibly warped) triangle positions the same way, then for each
   source/destination triangle pair, solve the unique affine transform mapping
   one onto the other, clip the canvas to the destination triangle, apply the
   transform, and draw the whole snapshot through it (only the clipped region
   ends up visible). This is the standard "canvas triangle texture warp" trick —
   affine transforms are exact within a triangle, so doing this per-triangle
   approximates the smooth cartogram warp closely enough that it isn't visible
   at hex-cell granularity.
4. The live tile pane is hidden once the canvas takes over — the canvas *is* the
   basemap from that point on.

### Redraw order, and why triangles don't overdraw each other
Per click, the sequence is: **warp the numbers, then re-solve the same fixed
triangles with those numbers** — not "warp, then re-triangulate":
1. `GridMesh.click()` recomputes every vertex's `cur` position first — pure math,
   no drawing yet.
2. `gridRender.ts` and `MapWarpRenderer.redraw()` then both re-read those updated
   positions. The *triangulation topology* (which points form which triangle) was
   fixed once in `buildBaseTriangles()` and never changes — only the coordinates
   plugged into that fixed structure move.

`redraw()` is also a **full repaint every time**, not an accumulating/cascading
edit: it clears the whole canvas first, then redraws every cell's triangles from
scratch. So there's no stale state carried between frames. Within one repaint,
neighboring triangles (both inside one hex's own 6-triangle fan, and across
adjacent cells, since they share the exact same mesh vertices at their common
edge) tile the canvas edge-to-edge without overlapping — as long as the mesh
stays well-formed. Push a vertex far enough to fold a triangle over itself (well
past what `gridMesh.ts`'s 1.5×-radius drift cap allows) and that guarantee
breaks — you'd get visible overdraw or gaps. The [interactive demo](https://claude.ai/code/artifact/7d495d28-6115-4fdc-9d34-3e7d8eaeb7ad)'s free-drag
lets you trigger this on purpose; the real game never can, because of that cap.

### What kind of transform is this?
A full **general affine transform** — not a restricted similarity/rigid transform.
Six unknowns (`a, b, c, d, e, f` in `ctx.transform(a,b,c,d,e,f)`) are solved from
three point correspondences (source triangle corners → destination triangle
corners), which is exactly enough degrees of freedom to represent any combination
of translation, rotation, non-uniform scale, and shear simultaneously — there's no
constraint forcing it to preserve angles or aspect ratio. That's what makes it
flexible enough to stretch a triangle unevenly in one direction (which is exactly
what a cell growing asymmetrically toward a click needs) rather than just
scaling/rotating it uniformly. What it can't do is anything non-linear *within*
a single triangle (no bending, no curvature) — that's why the map only looks
smoothly warped once cells are numerous enough that each triangle's individual
straight-line distortion is imperceptible.

## Why panning/zooming had to be locked
The canvas snapshot is a bitmap painted for one fixed view — it isn't reprojected
on pan/zoom the way Leaflet's own SVG grid overlay is. `zoom` is pinned to a single
level (`setMinZoom`/`setMaxZoom` to the same value). `dragging` is turned off
entirely, not just bounded: a `maxBounds` constraint alone still lets Leaflet
translate the whole map pane (canvas included) via a CSS transform while dragging,
which would immediately desync the painted pixels from the live-reprojected grid,
even within the bounds. `maxBounds`/viscosity are kept as a belt-and-suspenders
guard in case dragging is ever re-enabled.

## Bugs hit & fixed along the way (worth knowing if this breaks again)
- **Container measured `0×0` at script start** — a layout race between the
  module script running and the page's flex layout settling. Fixed with a
  `ResizeObserver` on `#map` (not `requestAnimationFrame`, which browsers pause
  in background tabs and would silently never fire).
- **Double zoom transition corrupted the snapshot** — `fitBounds()` followed by
  a separate `setZoom()` call is two view changes; tiles from the first zoom
  could still be in the DOM when the second kicked in. Fixed by computing the
  target zoom once (`map.getBoundsZoom(bounds) + 1`) and calling `setView` a
  single time.
- Zoom/fade animations were disabled (`zoomAnimation: false`, `fadeAnimation:
  false`) since the view only ever changes once — no reason to animate it, and
  it removes a class of "snapshot taken mid-transition" risk entirely.

## Known limitations
- The map snapshot is frozen — if `BAMBERG_BOUNDS` ever changes, only a full
  page reload re-rasterizes it (there's no live re-fetch of tiles).
- POI markers don't warp yet (`GridMesh.warpPoint()` is ready; just not called
  from marker placement).
- `warpPoint`'s IDW interpolation is an approximation, not exact — fine for
  markers, not intended as a source of truth for anything measured precisely.
