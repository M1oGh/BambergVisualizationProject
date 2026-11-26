// Canvas helpers shared by the basemap warp renderers (hex-grid mesh and city-area cartogram).
declare const L: typeof import("leaflet");

export interface Point {
  x: number;
  y: number;
}

export type Triangle = [Point, Point, Point];

// Rasterizes the currently loaded tiles into an offscreen canvas the size of the map.
// Reading actual rendered tile positions off the DOM (rather than reconstructing
// Leaflet's internal pane transforms) keeps this correct regardless of how many
// tile layers/panes are involved.
export function snapshotTiles(map: L.Map): HTMLCanvasElement {
  const size = map.getSize();
  const snapshot = document.createElement("canvas");
  snapshot.width = size.x;
  snapshot.height = size.y;
  const ctx = snapshot.getContext("2d")!;
  const containerRect = map.getContainer().getBoundingClientRect();
  map.getContainer().querySelectorAll<HTMLImageElement>(".leaflet-tile-loaded").forEach((img) => {
    const r = img.getBoundingClientRect();
    ctx.drawImage(img, r.left - containerRect.left, r.top - containerRect.top, r.width, r.height);
  });
  return snapshot;
}

// Loads an image from a URL with CORS enabled, so it can be painted into a canvas without tainting it.
function loadCorsImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.crossOrigin = "anonymous";
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("tile failed to load"));
    image.src = src;
    setTimeout(() => reject(new Error("tile timed out")), 10000);
  });
}

// Like snapshotTiles, but paints freshly loaded copies of the tile images instead of the ones on the page: some browsers
// (Firefox) paint the on-page <img> elements as nothing. Tiles whose copy fails to load fall back to the on-page element.
export async function snapshotTilesFresh(map: L.Map): Promise<HTMLCanvasElement> {
  const size = map.getSize();
  const snapshot = document.createElement("canvas");
  snapshot.width = size.x;
  snapshot.height = size.y;
  const ctx = snapshot.getContext("2d")!;
  const containerRect = map.getContainer().getBoundingClientRect();
  // positions are read before anything is awaited, while the view cannot have moved
  const tiles = [...map.getContainer().querySelectorAll<HTMLImageElement>(".leaflet-tile-loaded")].map((img) => ({ img, rect: img.getBoundingClientRect() }));
  const copies = await Promise.all(tiles.map(({ img }) => loadCorsImage(img.src).catch(() => null)));
  tiles.forEach(({ img, rect }, i) => ctx.drawImage(copies[i] ?? img, rect.left - containerRect.left, rect.top - containerRect.top, rect.width, rect.height)); // in DOM order, like the page
  console.info("[game3] tile copies:", copies.filter(Boolean).length, "of", tiles.length);
  return snapshot;
}

// Classic canvas triangle-texture-mapping trick: clip to the destination triangle,
// apply the one affine transform that maps the source triangle onto it, then draw
// the source image through that transform — only the clipped region shows. Only the
// source triangle's bounding box is drawn, which keeps many small triangles cheap.
export function drawTexturedTriangle(ctx: CanvasRenderingContext2D, image: HTMLCanvasElement, src: Triangle, dst: Triangle) {
  const [s0, s1, s2] = src;
  const [d0, d1, d2] = dst;

  const denom = s0.x * (s2.y - s1.y) + s1.x * (s0.y - s2.y) + s2.x * (s1.y - s0.y);
  if (denom === 0) return; // degenerate source triangle

  const a = (s0.y * (d1.x - d2.x) + s1.y * (d2.x - d0.x) + s2.y * (d0.x - d1.x)) / denom;
  const b = (s0.y * (d1.y - d2.y) + s1.y * (d2.y - d0.y) + s2.y * (d0.y - d1.y)) / denom;
  const c = (s0.x * (d2.x - d1.x) + s1.x * (d0.x - d2.x) + s2.x * (d1.x - d0.x)) / denom;
  const d = (s0.x * (d2.y - d1.y) + s1.x * (d0.y - d2.y) + s2.x * (d1.y - d0.y)) / denom;
  const e = (s0.x * (s2.y * d1.x - s1.y * d2.x) + s1.x * (s0.y * d2.x - s2.y * d0.x) + s2.x * (s1.y * d0.x - s0.y * d1.x)) / denom;
  const f = (s0.x * (s2.y * d1.y - s1.y * d2.y) + s1.x * (s0.y * d2.y - s2.y * d0.y) + s2.x * (s1.y * d0.y - s0.y * d1.y)) / denom;

  const x0 = Math.max(0, Math.floor(Math.min(s0.x, s1.x, s2.x)) - 1);
  const y0 = Math.max(0, Math.floor(Math.min(s0.y, s1.y, s2.y)) - 1);
  const x1 = Math.min(image.width, Math.ceil(Math.max(s0.x, s1.x, s2.x)) + 1);
  const y1 = Math.min(image.height, Math.ceil(Math.max(s0.y, s1.y, s2.y)) + 1);
  if (x1 <= x0 || y1 <= y0) return;

  ctx.save();
  ctx.beginPath();
  ctx.moveTo(d0.x, d0.y);
  ctx.lineTo(d1.x, d1.y);
  ctx.lineTo(d2.x, d2.y);
  ctx.closePath();
  ctx.clip();
  ctx.transform(a, b, c, d, e, f);
  ctx.drawImage(image, x0, y0, x1 - x0, y1 - y0, x0, y0, x1 - x0, y1 - y0);
  ctx.restore();
}
