// The city-areas game view: clickable areas that the user enlarges or shrinks until
// their sizes feel right for the metric. Every change re-runs a diffusion cartogram
// (diffusionCartogram.ts) over the whole map, so a grown area pushes its surroundings
// aside smoothly, can spill over its original borders, and the basemap warps with it.
//
// State is just one integer "level" per area; the warp is a pure function of the levels
// (target density multiplier = STEP^level), so it never depends on click order.
declare const L: typeof import("leaflet");
import { CellBoundary } from "./gridTypes.js";
import { diffusionFlow, DIFFUSION } from "./diffusionCartogram.js";
import { Point, snapshotTilesFresh, drawTexturedTriangle } from "./warpCanvas.js";

// One area's saved result: its level, the density multiplier that level stands for, and the level relative to the
// map-wide reference (see getUnits).
export interface AreaUnit {
  unit_id: string;
  level: number;
  scale: number;
  level_centered: number;
}

export type EditMode = "enlarge" | "shrink" | "keep"; // "keep" (leave the size as is) only counts in quiz rounds

const RASTER = 96; // density raster resolution (cells per side); cost grows with its cube
export const STEP = 1.4; // density multiplier per click level (level 7 → ~10x)
export const MAX_LEVEL = 7; // levels per area, in either direction (level 7 → ~10x)
const DENSIFY = 1.5; // max edge segment length in raster cells, so borders can bend smoothly
const LATTICE_PX = 36; // basemap warp lattice spacing in screen pixels
const ANIM_MS = 220;

export const NEUTRAL_COLOR = "rgb(85, 85, 85)"; // outline of every area (and the fill unless a colour is set)
// Look of the area under the mouse, in the main map and the overview map alike (brushing and linking).
export const HIGHLIGHT_STYLE: L.PathOptions = { color: "#1d4a8c", weight: 3.5, fillColor: "#1d4a8c", fillOpacity: 0.28 };
// Agreement classes by robust SD (IQR / 1.349) of the users' levels; one click level is a size factor of 1.4. The limits
// sit where the IQR (about 1.35 x the SD) spans 1, 2 and 3.4 levels: the middle half of the guesses within a click or
// so of each other, within two clicks, within about three, or wider than that.
// The classes only name the agreement in text; the colour is the continuous scale below.
export const SPREAD_CLASSES = [
  { max: 0.75, label: "Unanimous" },
  { max: 1.5, label: "Mostly agree" },
  { max: 2.5, label: "Mixed" },
  { max: Infinity, label: "Split" },
] as const;

// Continuous colour scale of the robust SD (in levels): green where users agree, through yellow-green and orange, to red
// where they are split. Stops sit in the middle of the classes above; beyond the last stop the colour stays red.
const SPREAD_STOPS: [number, [number, number, number]][] = [
  [0, [46, 139, 87]],
  [1.1, [150, 190, 80]],
  [2, [232, 119, 34]],
  [3, [196, 28, 44]],
];
export const SPREAD_SCALE_MAX = SPREAD_STOPS[SPREAD_STOPS.length - 1][0];

// The agreement class of a robust SD, or null when there are too few guesses to tell.
export function spreadClass(sd: number | null): (typeof SPREAD_CLASSES)[number] | null {
  return sd === null ? null : SPREAD_CLASSES.find((c) => sd < c.max)!;
}

// Fill colour for how much users disagree about an area, interpolated between the stops; neutral when there are too
// few guesses.
export function spreadColor(sd: number | null): string {
  if (sd === null) return NEUTRAL_COLOR;
  const x = Math.min(Math.max(sd, 0), SPREAD_SCALE_MAX);
  const i = Math.max(SPREAD_STOPS.findIndex(([at]) => at >= x), 1);
  const [a, ca] = SPREAD_STOPS[i - 1];
  const [b, cb] = SPREAD_STOPS[i];
  const t = (x - a) / (b - a);
  const [r, g, bl] = ca.map((v, k) => Math.round(v + (cb[k] - v) * t));
  return `rgb(${r}, ${g}, ${bl})`;
}

// CSS gradient of the same scale, left (agree) to right (split), for the legend.
export function spreadGradientCss(): string {
  return `linear-gradient(to right, ${SPREAD_STOPS.map(([at, c]) => `rgb(${c.join(", ")}) ${((at / SPREAD_SCALE_MAX) * 100).toFixed(1)}%`).join(", ")})`;
}

// Standard ray-casting point-in-polygon test on [x, y] points.
function inside(px: number, py: number, ring: [number, number][]): boolean {
  let hit = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if (yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) hit = !hit;
  }
  return hit;
}

// Subdivides a closed ring's edges into short segments (flat [x, y, ...]). Each edge is
// subdivided from its lexicographically smaller end, so two areas sharing an edge get
// bit-identical points and stay glued together after warping.
function densifyRing(ring: [number, number][]): number[] {
  const out: number[] = [];
  for (let i = 0; i < ring.length; i++) {
    const a = ring[i];
    const b = ring[(i + 1) % ring.length];
    const swap = a[0] > b[0] || (a[0] === b[0] && a[1] > b[1]);
    const [p, q] = swap ? [b, a] : [a, b];
    const k = Math.max(1, Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / DENSIFY));
    const seq: [number, number][] = [];
    for (let j = 0; j <= k; j++) seq.push([p[0] + ((q[0] - p[0]) * j) / k, p[1] + ((q[1] - p[1]) * j) / k]);
    if (swap) seq.reverse();
    for (const pt of seq.slice(0, -1)) out.push(pt[0], pt[1]);
  }
  return out;
}

// Number of non-transparent pixels of a canvas, or null when the browser won't let the canvas be read.
function painted(canvas: HTMLCanvasElement): number | null {
  try {
    const data = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data;
    let count = 0;
    for (let i = 3; i < data.length; i += 4) if (data[i]) count++;
    return count;
  } catch {
    return null;
  }
}

export class AreaCartogramView {
  readonly layer = L.layerGroup();
  private mode: EditMode = "enlarge";
  private minLevel = -MAX_LEVEL; // reachable level range and levels per click, set by the difficulty (see setLimits)
  private maxLevel = MAX_LEVEL;
  private levelsPerClick = 1;
  private levels = new Map<string, number>(); // what the user has set
  private displayLevels = this.levels; // what the map currently shows (the user's levels, or e.g. the real data after Finish)
  // Quiz rounds: every area takes exactly one final choice (kept in `levels`), after which the map shows its correct
  // level instead (`quizShown`), whether the choice was right or not.
  private quizTargets: Map<string, number> | null = null; // the right answer per area (a level the player can choose)
  private quizReveal = new Map<string, number>(); // the size an area jumps to once decided (the real warp)
  private quizShown = new Map<string, number>();
  private decided = new Set<string>();
  private quizCb: ((decided: number, total: number) => void) | null = null;
  private locked = false; // set on Finish: clicks no longer change the answer
  private animMs = ANIM_MS;
  private flowCache = new Map<string, Float64Array>(); // computed warps by level vector, so switching views back and forth is instant
  private polygons = new Map<string, L.Polygon>();
  private referenceId: string | null = null; // area marked as the typical one (see setReference)
  private referenceCount = 0; // POI count of the reference area, shown in its tooltip
  private areaColors: Map<string, string> | null = null; // per-area colour override, e.g. the spread of users' guesses
  private areaOpacity: Map<string, number> | null = null; // fill opacity per area for those colours (default 0.4)
  private highlightId: string | null = null; // area drawn highlighted (hovered here or in the overview map)
  private hoverCb: ((id: string | null) => void) | null = null; // told which area the mouse is over here
  private settledCb: (() => void) | null = null; // told when a morph has finished

  // Planar frame: a square domain covering the visible map, split into RASTER x RASTER cells.
  private cosLat: number;
  private minX: number;
  private minY: number;
  private side: number;

  private ringRange = new Map<string, [number, number]>(); // [first point, point count] of each area's outline in the point arrays
  private regionCounts: number[] = []; // raster cells inside each area (same order as cells)
  private areaSizes: number[] = []; // polygon area of each area in raster cell units (same order as cells), used as weights
  private regionOfCell: Int16Array; // area index per raster cell, -1 outside every area
  private basePts: Float64Array; // all tracked points (outlines, then lattice) before any warp, in raster cell units
  private curPts: Float64Array; // points as currently displayed
  private fromPts: Float64Array;
  private targetPts: Float64Array;
  private animStart = 0;
  private raf = 0;
  private pending = 0; // timer of the debounced recompute
  startedAt = performance.now(); // start of the current attempt (see beginAttempt)
  clickCount = 0; // accepted clicks (clicks at the level limit don't count)

  // Basemap warp (set up by attachBasemap once the tiles for this view are loaded).
  private pane: HTMLElement;
  private canvas: HTMLCanvasElement;
  private snapshot: HTMLCanvasElement | null = null;
  private latticeCols = 0;
  private latticeRows = 0;
  private latticeBasePx: Point[] = [];
  private latticeStart = 0; // index of the first lattice point in the point arrays
  private extraCount = 0; // extra points (e.g. places) carried through the warp, stored after the lattice

  constructor(private map: L.Map, private cells: CellBoundary[]) {
    // domain
    const size = map.getSize();
    const tl = map.containerPointToLatLng([0, 0]);
    const br = map.containerPointToLatLng([size.x, size.y]);
    this.cosLat = Math.cos(((tl.lat + br.lat) / 2) * (Math.PI / 180));
    const spanX = (br.lng - tl.lng) * this.cosLat;
    const spanY = tl.lat - br.lat;
    this.side = Math.max(spanX, spanY);
    this.minX = (tl.lng * this.cosLat + br.lng * this.cosLat) / 2 - this.side / 2;
    this.minY = (tl.lat + br.lat) / 2 - this.side / 2;

    // rasterize the areas
    const rings = cells.map((c) => c.corners.map(([lat, lng]) => this.toCellUnits(lat, lng)));
    this.areaSizes = rings.map((ring) => Math.abs(ring.reduce((sum, [x1, y1], i) => {
      const [x2, y2] = ring[(i + 1) % ring.length];
      return sum + x1 * y2 - x2 * y1;
    }, 0)) / 2);
    this.regionOfCell = new Int16Array(RASTER * RASTER).fill(-1);
    this.regionCounts = new Array(cells.length).fill(0);
    rings.forEach((ring, i) => {
      const xs = ring.map((p) => p[0]);
      const ys = ring.map((p) => p[1]);
      const x0 = Math.max(0, Math.floor(Math.min(...xs)));
      const x1 = Math.min(RASTER - 1, Math.ceil(Math.max(...xs)));
      const y0 = Math.max(0, Math.floor(Math.min(...ys)));
      const y1 = Math.min(RASTER - 1, Math.ceil(Math.max(...ys)));
      for (let x = x0; x <= x1; x++) {
        for (let y = y0; y <= y1; y++) {
          if (this.regionOfCell[x * RASTER + y] < 0 && inside(x + 0.5, y + 0.5, ring)) {
            this.regionOfCell[x * RASTER + y] = i;
            this.regionCounts[i]++;
          }
        }
      }
    });

    // tracked points: densified outlines first
    const flat: number[] = [];
    cells.forEach((cell, i) => {
      const pts = densifyRing(rings[i]);
      this.ringRange.set(cell.id, [flat.length / 2, pts.length / 2]);
      flat.push(...pts);
    });
    this.latticeStart = flat.length / 2;
    this.basePts = Float64Array.from(flat);
    this.curPts = Float64Array.from(this.basePts);
    this.fromPts = this.curPts;
    this.targetPts = this.curPts;

    // layers
    const pane = map.createPane("warpAreaPane");
    pane.style.zIndex = "200"; // same stacking position as tiles — visually replaces them
    pane.style.pointerEvents = "none";
    this.pane = pane;
    this.canvas = L.DomUtil.create("canvas", "", pane) as HTMLCanvasElement;
    this.canvas.width = size.x;
    this.canvas.height = size.y;

    cells.forEach((cell) => {
      this.levels.set(cell.id, 0);
      const polygon = L.polygon(cell.corners, this.styleFor(cell.id)).addTo(this.layer);
      polygon.bindTooltip(() => this.tooltipHtml(cell.id), { sticky: true });
      polygon.on("click", () => this.click(cell.id));
      polygon.on("mouseover", () => this.hover(cell.id));
      polygon.on("mouseout", () => this.hover(null));
      this.polygons.set(cell.id, polygon);
    });
  }

  // Chooses whether clicks enlarge or shrink an area.
  setMode(mode: EditMode) {
    this.mode = mode;
  }

  // Sets how far (levels) and how much per click (levels) an area can be moved; call before the round starts.
  setLimits(minLevel: number, maxLevel: number, levelsPerClick: number) {
    this.minLevel = minLevel;
    this.maxLevel = maxLevel;
    this.levelsPerClick = levelsPerClick;
  }

  // Turns the quiz on (null turns it off); call before beginAttempt. `targets` is the right choice per area, judged
  // when the player picks; `reveal` is the level the area is drawn at afterwards (the real warp, not the rounded answer).
  setQuiz(targets: Map<string, number> | null, reveal: Map<string, number> = new Map()) {
    this.quizTargets = targets;
    this.quizReveal = reveal;
  }

  // Registers the callback that hears how many areas are decided so far in a quiz round.
  onQuizProgress(callback: (decided: number, total: number) => void) {
    this.quizCb = callback;
  }

  // TEMPORARY debugging aid: answers every undecided quiz area with a random choice, as if the player had clicked them.
  debugRandomQuiz() {
    if (!this.quizTargets || this.locked) return;
    const options = [-this.levelsPerClick, 0, this.levelsPerClick].map((v) => Math.max(this.minLevel, Math.min(this.maxLevel, v)));
    for (const cell of this.cells) {
      if (this.decided.has(cell.id)) continue;
      this.levels.set(cell.id, options[Math.floor(Math.random() * options.length)]);
      this.quizShown.set(cell.id, this.quizReveal.get(cell.id) ?? this.quizTargets.get(cell.id) ?? 0);
      this.decided.add(cell.id);
      this.clickCount++;
      this.polygons.get(cell.id)!.setStyle(this.styleFor(cell.id));
    }
    window.clearTimeout(this.pending);
    this.recompute();
    this.quizCb?.(this.decided.size, this.cells.length);
  }

  // Quiz click: the area takes the chosen level for good, flashes green or red, and the map moves it to the correct
  // level; once every area is decided the progress callback reports the full count.
  private quizClick(id: string) {
    if (this.decided.has(id)) return;
    const step = this.mode === "keep" ? 0 : (this.mode === "enlarge" ? 1 : -1) * this.levelsPerClick;
    const pick = Math.max(this.minLevel, Math.min(this.maxLevel, step));
    const target = this.quizTargets!.get(id) ?? 0;
    this.levels.set(id, pick);
    this.quizShown.set(id, this.quizReveal.get(id) ?? target);
    this.decided.add(id);
    this.clickCount++;
    const right = pick === target;
    const polygon = this.polygons.get(id)!;
    polygon.setStyle({ color: right ? "rgb(46, 139, 87)" : "#c41c2c", fillColor: right ? "rgb(46, 139, 87)" : "#c41c2c", fillOpacity: 0.55, weight: 3.5 });
    window.setTimeout(() => polygon.setStyle(this.styleFor(id)), 800);
    this.refreshOpenTooltips();
    window.clearTimeout(this.pending);
    this.pending = window.setTimeout(() => this.recompute(), 60);
    this.quizCb?.(this.decided.size, this.cells.length);
  }

  // Quiz rounds: whether each decided area got the right choice (null outside a quiz).
  quizCorrectness(): Map<string, boolean> | null {
    if (!this.quizTargets) return null;
    const targets = this.quizTargets;
    return new Map([...this.decided].map((id) => [id, (this.levels.get(id) ?? 0) === (targets.get(id) ?? 0)]));
  }

  // Shows or hides the warped basemap canvas (the overlay layer is shown/hidden by the caller).
  setActive(active: boolean) {
    this.pane.style.display = active ? "" : "none";
  }

  // True once the basemap snapshot exists, i.e. the live tiles can be hidden.
  get hasBasemap(): boolean {
    return this.snapshot !== null;
  }

  // Snapshots the loaded tiles and builds the warp lattice. Call once, after the map has
  // reached this view's final zoom and its tiles have loaded.
  // Resolves to false when the warped basemap came out empty, so the caller can keep the live tiles instead.
  async attachBasemap(): Promise<boolean> {
    this.snapshot = await snapshotTilesFresh(this.map);
    const size = this.map.getSize();
    this.latticeCols = Math.ceil(size.x / LATTICE_PX);
    this.latticeRows = Math.ceil(size.y / LATTICE_PX);
    const pts: number[] = [];
    for (let j = 0; j <= this.latticeRows; j++) {
      for (let i = 0; i <= this.latticeCols; i++) {
        const px = { x: (i * size.x) / this.latticeCols, y: (j * size.y) / this.latticeRows };
        this.latticeBasePx.push(px);
        const ll = this.map.containerPointToLatLng([px.x, px.y]);
        pts.push(...this.toCellUnits(ll.lat, ll.lng));
      }
    }
    // append the lattice to the tracked points, carrying over the current warp state (any extra points are dropped)
    this.extraCount = 0;
    const grow = (old: Float64Array) => {
      const merged = new Float64Array(this.latticeStart * 2 + pts.length);
      merged.set(old.subarray(0, this.latticeStart * 2));
      merged.set(pts, this.latticeStart * 2);
      return merged;
    };
    this.basePts = grow(this.basePts);
    this.curPts = grow(this.curPts);
    this.fromPts = this.curPts;
    this.targetPts = this.curPts;
    this.flowCache.clear(); // cached warps cover the old point set
    this.recompute(); // the lattice has to catch up with any clicks made while tiles were loading
    this.draw();
    const fromSnapshot = painted(this.snapshot);
    const onCanvas = painted(this.canvas);
    console.info("[game3] painted pixels: snapshot", fromSnapshot, "warped canvas", onCanvas, "canvas", this.canvas.width, "x", this.canvas.height, "snapshot", this.snapshot.width, "x", this.snapshot.height);
    return onCanvas !== 0;
  }

  // Current level and scale of every area (including untouched ones at level 0). `level_centered` subtracts the
  // area-weighted mean level, i.e. it is relative to the "average density" reference the map itself is drawn against;
  // all-equal levels (which look untouched) therefore centre to 0 for everyone.
  getUnits(): AreaUnit[] {
    const levels = this.cells.map((c) => this.levels.get(c.id)!);
    const totalSize = this.areaSizes.reduce((a, b) => a + b, 0);
    const mean = levels.reduce((sum, level, i) => sum + level * this.areaSizes[i], 0) / totalSize;
    return this.cells.map((c, i) => ({
      unit_id: c.id,
      level: levels[i],
      scale: Math.pow(STEP, levels[i]),
      level_centered: levels[i] - mean,
    }));
  }

  // Everything besides the levels that the warp depends on, so a saved submission can be re-rendered exactly.
  getParams(): Record<string, unknown> {
    const center = this.map.getCenter();
    const size = this.map.getSize();
    return {
      step: STEP,
      max_level: MAX_LEVEL,
      raster: RASTER,
      densify: DENSIFY,
      integration: { t0: DIFFUSION.t0, t_end_factor: DIFFUSION.tEndFactor, steps: DIFFUSION.steps },
      view: { zoom: this.map.getZoom(), center: [center.lat, center.lng], container_px: [size.x, size.y] },
      domain: { min_x: this.minX, min_y: this.minY, side: this.side, cos_lat: this.cosLat },
    };
  }

  // Sets the extra points (e.g. places, as [lat, lng]) that are carried through every warp, replacing earlier ones.
  // Their warped positions are available from getExtraPoints once the next morph has settled.
  setExtraPoints(latlngs: [number, number][]) {
    const keep = this.basePts.length - this.extraCount * 2;
    const pts = latlngs.flatMap(([lat, lng]) => this.toCellUnits(lat, lng));
    const grow = (old: Float64Array) => {
      const merged = new Float64Array(keep + pts.length);
      merged.set(old.subarray(0, keep));
      merged.set(pts, keep);
      return merged;
    };
    this.basePts = grow(this.basePts);
    this.curPts = grow(this.curPts); // new points start unwarped; the recompute below moves them into place
    this.fromPts = this.curPts;
    this.targetPts = this.curPts;
    this.extraCount = latlngs.length;
    this.flowCache.clear(); // cached warps cover the old point set
    this.recompute(1);
  }

  // Current (warped) positions of the extra points as [lat, lng], in the order they were set.
  getExtraPoints(): [number, number][] {
    const first = this.basePts.length / 2 - this.extraCount;
    const out: [number, number][] = [];
    for (let k = first; k < first + this.extraCount; k++) out.push(this.toLatLng(this.curPts[2 * k], this.curPts[2 * k + 1]));
    return out;
  }

  // Registers the callback that hears when a morph has finished, i.e. the map shows its target warp.
  onSettled(callback: () => void) {
    this.settledCb = callback;
  }

  // Back to the unwarped, all-equal state.
  reset() {
    this.decided.clear();
    this.quizShown.clear();
    for (const id of this.levels.keys()) {
      this.levels.set(id, 0);
      this.polygons.get(id)!.setStyle(this.styleFor(id));
    }
    this.refreshOpenTooltips();
    this.recompute();
    if (this.quizTargets) this.quizCb?.(0, this.cells.length);
  }

  // Hover tooltip of an area: its name, the reference mark with the POI count, and, while resizing, the size the
  // player has given it: the factor relative to the map-wide average size change (the same centred level that gets
  // saved, so ×1.00 means "as much as the average area changed") and the clicks it took.
  private tooltipHtml(id: string): string {
    const label = this.cells.find((c) => c.id === id)?.label ?? "";
    const lines = [`<strong>${label}</strong>`];
    if (id === this.referenceId) lines.push(`Reference area &middot; <strong>${this.referenceCount}</strong> POIs`);
    if (!this.locked && this.quizTargets) {
      // the sizes drawn now are the correct ones, so only the player's own choice is shown
      const level = this.levels.get(id)!;
      lines.push(this.decided.has(id) ? `Your choice: ${level > 0 ? "enlarged" : level < 0 ? "shrunk" : "kept"}` : "Not decided yet");
    } else if (!this.locked) {
      const level = this.levels.get(id)!;
      const totalSize = this.areaSizes.reduce((a, b) => a + b, 0);
      const mean = this.cells.reduce((sum, c, i) => sum + this.levels.get(c.id)! * this.areaSizes[i], 0) / totalSize;
      const n = level / this.levelsPerClick;
      const clicks = `${n > 0 ? "+" : ""}${n} click${Math.abs(n) === 1 ? "" : "s"}`;
      lines.push(`Size: &times;${Math.pow(STEP, level - mean).toFixed(2)} (${clicks})`);
    }
    return lines.join("<br>");
  }

  // Re-renders the tooltip that is open right now (if any), e.g. after a click changed the hovered area's size.
  private refreshOpenTooltips() {
    for (const [id, polygon] of this.polygons) {
      if (polygon.isTooltipOpen()) polygon.setTooltipContent(this.tooltipHtml(id));
    }
  }

  // Applies one click: moves the area's level one step in the current mode, then re-warps.
  private click(id: string) {
    if (this.locked) return;
    if (this.quizTargets) return this.quizClick(id);
    const level = this.levels.get(id)!;
    const next = Math.max(this.minLevel, Math.min(this.maxLevel, level + (this.mode === "enlarge" ? 1 : -1) * this.levelsPerClick));
    if (next === level) return;
    this.levels.set(id, next);
    this.clickCount++;
    this.refreshOpenTooltips();
    // instant feedback (a brief thicker outline); the warp itself follows once clicking pauses
    const polygon = this.polygons.get(id)!;
    polygon.setStyle({ weight: 3 });
    window.setTimeout(() => polygon.setStyle(this.styleFor(id)), 150);
    window.clearTimeout(this.pending);
    this.pending = window.setTimeout(() => this.recompute(), 60);
  }

  // Marks one area as the reference ("typical") area: tinted orange and given a hover tooltip with its POI count.
  // The stroke keeps following the level colour; only the fill is overridden, so the mark survives resizing.
  setReference(id: string, poiCount: number) {
    const previous = this.referenceId;
    this.referenceId = id;
    this.referenceCount = poiCount;
    for (const areaId of [previous, id]) {
      if (areaId) this.polygons.get(areaId)!.setStyle(this.styleFor(areaId));
    }
  }

  // Highlights one area (null clears it), e.g. because the mouse is over it in the overview map.
  setHighlight(id: string | null) {
    const previous = this.highlightId;
    this.highlightId = id;
    for (const areaId of [previous, id]) {
      if (areaId) this.polygons.get(areaId)?.setStyle(this.styleFor(areaId));
    }
  }

  // Registers the callback that hears which area the mouse is over in this map (null when it leaves).
  onHover(callback: (id: string | null) => void) {
    this.hoverCb = callback;
  }

  // Mouse entered or left an area here: highlight it in this map and tell the listener (the overview map).
  private hover(id: string | null) {
    this.setHighlight(id);
    this.hoverCb?.(id);
  }

  // Leaflet path style for an area: the outline is always neutral; a colour override (e.g. agreement) tints only the
  // fill; the reference area gets an orange fill; the highlighted area is drawn in the highlight style.
  private styleFor(id: string): L.PathOptions {
    if (id === this.highlightId) return { ...HIGHLIGHT_STYLE };
    const quizOpen = this.quizTargets !== null && !this.locked;
    const done = quizOpen && this.decided.has(id); // decided quiz areas read as filled in
    // quiz areas still waiting for their answer get a bold orange outline, so none gets overlooked
    const outline = quizOpen && !done ? { color: "#e87722", weight: 3.5 } : { color: NEUTRAL_COLOR, weight: 1.5 };
    const tint = this.areaColors?.get(id);
    if (tint) return { ...outline, fillColor: tint, fillOpacity: this.areaOpacity?.get(id) ?? 0.4 }; // a colour override wins over the reference tint
    if (id === this.referenceId) return { ...outline, fillColor: "#e87722", fillOpacity: 0.3 };
    return { ...outline, fillColor: NEUTRAL_COLOR, fillOpacity: done ? 0.3 : 0.12 };
  }

  // Colours the areas by a per-area colour (e.g. the spread of users' guesses), optionally with a fill opacity per area;
  // null returns them to neutral.
  setAreaColors(colors: Map<string, string> | null, opacity: Map<string, number> | null = null) {
    this.areaColors = colors;
    this.areaOpacity = opacity;
    for (const cell of this.cells) this.polygons.get(cell.id)!.setStyle(this.styleFor(cell.id));
  }

  // Converts lat/lng to raster cell units of the square domain.
  private toCellUnits(lat: number, lng: number): [number, number] {
    return [(((lng * this.cosLat) - this.minX) / this.side) * RASTER, ((lat - this.minY) / this.side) * RASTER];
  }

  // Converts raster cell units back to [lat, lng].
  private toLatLng(u: number, v: number): [number, number] {
    return [this.minY + (v / RASTER) * this.side, (this.minX + (u / RASTER) * this.side) / this.cosLat];
  }

  // Freezes the user's answer: further clicks do nothing.
  lock() {
    this.locked = true;
    for (const cell of this.cells) this.polygons.get(cell.id)?.setStyle(this.styleFor(cell.id)); // drops the quiz's "decided" tint
  }

  // Starts a fresh attempt: clicks work again and the click count and timer restart.
  beginAttempt() {
    this.decided.clear();
    this.quizShown.clear();
    this.displayLevels = this.quizTargets ? this.quizShown : this.levels;
    this.locked = false;
    for (const cell of this.cells) this.polygons.get(cell.id)!.setStyle(this.styleFor(cell.id)); // quiz: every area starts out waiting for its answer
    this.clickCount = 0;
    this.startedAt = performance.now();
  }

  // Back to the neutral, locked state between rounds (e.g. while choosing a category): all sizes reset, the
  // reference mark and the count tooltips removed.
  resetRound() {
    window.clearTimeout(this.pending);
    this.locked = true;
    this.referenceId = null;
    this.areaColors = null;
    this.quizTargets = null;
    this.decided.clear();
    this.quizShown.clear();
    this.displayLevels = this.levels;
    for (const cell of this.cells) {
      this.levels.set(cell.id, 0);
      const polygon = this.polygons.get(cell.id)!;
      polygon.setStyle(this.styleFor(cell.id));
      polygon.unbindTooltip().bindTooltip(() => this.tooltipHtml(cell.id), { sticky: true });
    }
    this.recompute(ANIM_MS * 3);
  }

  // Morphs the map to show another set of levels (e.g. the real data) over `ms`. Null shows the user's own map: their
  // levels, or in a quiz round the map as the quiz left it (every area at its revealed size). Levels may be fractional.
  showLevels(levels: Map<string, number> | null, ms: number) {
    window.clearTimeout(this.pending);
    this.displayLevels = levels ?? (this.quizTargets ? this.quizShown : this.levels);
    this.recompute(ms);
  }

  // Replaces every hover tooltip with the given HTML per area id; a function is evaluated on every hover, so it can
  // show live values (e.g. the currently rendered size). Meant for after Finish, when real numbers can no longer
  // bias the guess.
  setTooltips(html: Map<string, string | (() => string)>) {
    for (const cell of this.cells) {
      const content = html.get(cell.id);
      if (content) this.polygons.get(cell.id)!.unbindTooltip().bindTooltip(content, { sticky: true });
    }
  }

  // How much bigger (or smaller) each area is drawn right now than on the plain map: current outline area divided by
  // original outline area. Meant for debugging the warp.
  getRenderedAreaFactors(): Map<string, number> {
    const area = (pts: Float64Array, start: number, count: number) => {
      let sum = 0;
      for (let k = 0; k < count; k++) {
        const i = 2 * (start + k);
        const j = 2 * (start + ((k + 1) % count));
        sum += pts[i] * pts[j + 1] - pts[j] * pts[i + 1];
      }
      return Math.abs(sum) / 2;
    };
    const factors = new Map<string, number>();
    for (const cell of this.cells) {
      const [start, count] = this.ringRange.get(cell.id)!;
      factors.set(cell.id, area(this.curPts, start, count) / area(this.basePts, start, count));
    }
    return factors;
  }

  // Runs the diffusion for the shown levels and animates every tracked point to its new position over `ms`.
  private recompute(ms = ANIM_MS) {
    const levels = this.cells.map((c) => this.displayLevels.get(c.id) ?? 0);
    const mult = levels.map((level) => Math.pow(STEP, level));
    let mass = 0;
    let covered = 0;
    this.regionCounts.forEach((count, i) => {
      mass += count * mult[i];
      covered += count;
    });
    const outside = mass / covered; // the space around the areas starts at the areas' average density, so it neither pulls nor pushes
    const density = new Float64Array(RASTER * RASTER);
    for (let k = 0; k < density.length; k++) {
      const region = this.regionOfCell[k];
      density[k] = region < 0 ? outside : mult[region];
    }
    const key = levels.map((l) => l.toFixed(3)).join(",");
    let flow = this.flowCache.get(key);
    if (!flow) {
      const untouched = levels.every((l) => Math.abs(l) < 1e-9);
      flow = untouched ? Float64Array.from(this.basePts) : diffusionFlow(density, RASTER, this.basePts);
      if (this.flowCache.size >= 60) this.flowCache.clear();
      this.flowCache.set(key, flow);
    }
    this.fromPts = Float64Array.from(this.curPts);
    this.targetPts = flow;
    this.animMs = ms;
    this.animStart = performance.now();
    if (!this.raf) this.raf = requestAnimationFrame(this.tick);
  }

  // One animation frame: eases the displayed points toward the target and redraws.
  private tick = (now: number) => {
    const t = Math.min(1, (now - this.animStart) / this.animMs);
    const e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
    for (let i = 0; i < this.curPts.length; i++) this.curPts[i] = this.fromPts[i] + (this.targetPts[i] - this.fromPts[i]) * e;
    this.draw();
    this.raf = t < 1 ? requestAnimationFrame(this.tick) : 0;
    if (t >= 1) this.settledCb?.();
  };

  // Redraws the area outlines and the warped basemap from the current point positions.
  private draw() {
    for (const cell of this.cells) {
      const [start, count] = this.ringRange.get(cell.id)!;
      const latlngs: [number, number][] = [];
      for (let k = start; k < start + count; k++) latlngs.push(this.toLatLng(this.curPts[2 * k], this.curPts[2 * k + 1]));
      this.polygons.get(cell.id)!.setLatLngs(latlngs);
    }
    if (!this.snapshot) return;

    // the canvas lives in the map pane, which Leaflet may have nudged; keep it on the container's top-left corner
    L.DomUtil.setPosition(this.canvas, this.map.containerPointToLayerPoint([0, 0]));
    const ctx = this.canvas.getContext("2d")!;
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    ctx.drawImage(this.snapshot, 0, 0); // backdrop, so hairline seams between triangles never show empty canvas
    const cols = this.latticeCols + 1;
    const warped: Point[] = [];
    for (let k = 0; k < this.latticeBasePx.length; k++) {
      const i = this.latticeStart + k;
      const [lat, lng] = this.toLatLng(this.curPts[2 * i], this.curPts[2 * i + 1]);
      const p = this.map.latLngToContainerPoint([lat, lng]);
      warped.push({ x: p.x, y: p.y });
    }
    const src = this.latticeBasePx;
    for (let j = 0; j < this.latticeRows; j++) {
      for (let i = 0; i < this.latticeCols; i++) {
        const a = j * cols + i;
        const b = a + 1;
        const c = a + cols;
        const d = c + 1;
        drawTexturedTriangle(ctx, this.snapshot, [src[a], src[b], src[c]], [warped[a], warped[b], warped[c]]);
        drawTexturedTriangle(ctx, this.snapshot, [src[b], src[d], src[c]], [warped[b], warped[d], warped[c]]);
      }
    }
  }
}
