// npm run watch

// Bamberg grid game: OSM map + a click-to-grow cartogram-style grid.
// Grid shape (hex today) lives in gridSourceHex.ts; warp math lives in gridMesh.ts
// (grid-shape agnostic); this file just wires the pieces together for this game.
declare const L: typeof import("leaflet");
import { createMap } from "./map.js";
import { getUserBySid, postG3Submission, getG3Average, G3AreaStats } from "./api.js";
import { HUB_LINK } from "./config.js";
import { createHexGridSource } from "./gridSourceHex.js";
import { createAreaGridSource } from "./gridSourceAreas.js";
import { GridMesh, WarpConfig } from "./gridMesh.js";
import { AreaCartogramView, EditMode, STEP, MAX_LEVEL, spreadColor, spreadClass, spreadGradientCss, NEUTRAL_COLOR } from "./areaCartogramView.js";
import { renderGrid, GridRenderHandle } from "./gridRender.js";
import { GridSource } from "./gridTypes.js";
import { topCellStats, medianDensityCell, realDataLevels, realDataDetails, densityStats, DensityStats, RealScaling, areaContrasts, AreaShare } from "./poiCounts.js";
import { CATEGORIES, Category, categorySignature } from "./categories.js";
import { MapWarpRenderer } from "./mapWarpRenderer.js";
import { MiniMap } from "./miniMap.js";
import { BoxPlot } from "./boxPlot.js";
import { scoreGuess } from "./score.js";
import { GameMode, ModeRules, MODES, MODE_ORDER, perfectLevels } from "./modes.js";
import { Vote, tallyVotes, voteClass, MIN_VOTES } from "./quizAverage.js";

// fallback sid is identifiable as not having gone through login.py, same as the hub's fallback
const sid = new URLSearchParams(window.location.search).get("sid") ?? `fall-back-${crypto.randomUUID()}`;

let userId: number | null = null; // set once the backend knows this sid; needed to save results

// Loads the username/id tied to this sid from the backend and shows it in the HUD.
async function loadUser() {
  const label = document.getElementById("user-name-txt")!;
  if (sid.startsWith("fall-back-")) {
    label.innerHTML = "User: (no session — opened directly)";
    return;
  }
  try {
    const user = await getUserBySid(sid);
    userId = user.user_id;
    label.innerHTML = "User: " + user.username + " . ID: " + user.user_id;
  } catch (err) {
    label.innerHTML = "User: unknown";
    console.error("Failed to load user for sid:", (err as Error).message);
  }
}
loadUser();

document.getElementById("home-btn")!.addEventListener("click", () => {
  window.location.href = HUB_LINK + "?sid=" + sid;
});

const BAMBERG_BOUNDS = L.latLngBounds(
  [49.87872591226669, 10.866393497324488], // south-west
  [49.90828404972518, 10.930665755429688] // north-east
);
const H3_RESOLUTION = 9;

const WARP_CONFIG: WarpConfig = {
  clickCap: 5, // clicks per cell after which it stops growing
  growthPerClick: 0.3, // fraction of a cell's own radius each click adds
  falloffRings: 2.5, // warp fades to zero this many ring-spacings from the clicked cell
};

// The hex-grid view: its cells, drawn layer and warped-basemap renderer.
interface GameView {
  source: GridSource;
  mesh: GridMesh;
  handle: GridRenderHandle;
  warp: MapWarpRenderer;
}

const overlayToggle = document.getElementById("overlay-toggle") as HTMLButtonElement; // map button: area outlines on/off
let overlayOn = true;
// The grid view's switch is hidden for now (see index.html); the areas view is always the one shown.
const areasToggle = document.getElementById("areas-toggle") as HTMLInputElement;
const viewLabel = document.getElementById("view-label")!;
// Browsers restore form state on refresh; always start with the city areas view.
areasToggle.checked = true;
const categoryPanel = document.getElementById("category-panel")!;
const categoryMenu = document.getElementById("category-menu")!;
const difficultyPanel = document.getElementById("difficulty-panel")!;
const difficultyMenu = document.getElementById("difficulty-menu")!;
const areaPanel = document.getElementById("area-panel")!;
const infoPanel = document.getElementById("info-panel")!; // fold-out info, shown while resizing
const areaTitle = document.getElementById("area-title")!;
const areaHint = document.getElementById("area-hint")!;
const lede = document.getElementById("lede")!;
const resultsPanel = document.getElementById("results-panel")!;
const summaryPanel = document.getElementById("summary-panel")!;
const scorePanel = document.getElementById("score-panel")!;
const sidebarActions = document.getElementById("sidebar-actions")!; // sticky footer with the Play/Finish button
const summaryText = document.getElementById("summary-text")!;
const resultButtons = document.querySelectorAll<HTMLButtonElement>("[data-result-view]");
const saveStatus = document.getElementById("save-status")!;
const realModeRow = document.getElementById("real-mode-row")!;
const realModeButtons = document.querySelectorAll<HTMLButtonElement>("[data-real-mode]");
const viewBadge = document.getElementById("view-badge")!;
const crowdNote = document.getElementById("crowd-note")!; // quiz rounds: how many areas the majority vote got right
let resultViewName = "Your guess"; // label of the result view currently shown
type ResultChoice = "guess" | "unwarped" | "real" | "perfect" | "average";
let resultChoice: ResultChoice = "guess"; // which result view is shown
let densities: DensityStats | null = null; // real counts, areas and densities of the playing category, set on Finish
let averageLevels: Map<string, number> | null = null; // 10% trimmed mean of the centered level per area over all submissions, once loaded
let quizVotes: Map<string, Vote | null> | null = null; // quiz rounds: the votes per area behind the average map
let quizAnswers: Map<string, number> | null = null; // quiz rounds: the right level per area
let averageStats: Map<string, G3AreaStats> | null = null; // full distribution (median, quartiles, robust SD, raw values) per area
const spreadLegend = document.getElementById("spread-legend")!;
const VOTE_COLORS = ["rgb(60, 120, 190)", "rgb(110, 110, 110)", "rgb(232, 119, 34)"]; // quiz average: majority chose shrink, keep, enlarge
const FEW_VOTES_COLOR = "rgb(200, 40, 40)"; // quiz average: areas with too few guesses for a majority
const QUIZ_RIGHT_COLOR = "rgb(46, 139, 87)"; // quiz guess view: right choice (same green as the answer flash)
const QUIZ_WRONG_COLOR = "#c41c2c"; // quiz guess view: wrong choice (same red as the answer flash)
// Fills the legend of the average view: the continuous agreement scale (see spreadColor) as a gradient bar or, in a
// quiz, the majority choices and red for areas with too few guesses, then the tint explanation behind a separator.
function renderSpreadLegend() {
  const swatch = (label: string, color: string) => `<span class="spread-item"><span class="spread-swatch" style="background:${color}"></span>${label}</span>`;
  const sep = `<span class="spread-sep" aria-hidden="true"></span>`;
  spreadLegend.innerHTML = playingMode.quiz
    ? `<span class="spread-item">Majority:</span>` +
      swatch("shrink", VOTE_COLORS[0]) +
      swatch("keep", VOTE_COLORS[1]) +
      swatch("enlarge", VOTE_COLORS[2]) +
      swatch("Under 4 guesses", FEW_VOTES_COLOR) +
      sep +
      `<span class="spread-item">stronger tint = more agreement</span>`
    : `<span class="spread-item">Agree<span class="spread-ramp" style="background:${spreadGradientCss()}"></span>Split</span>` +
      sep +
      swatch("Under 4 guesses", NEUTRAL_COLOR);
}
const boxPlot = new BoxPlot(document.getElementById("boxplot")!, STEP); // distribution of the hovered area, average view only
let clickMode: EditMode = "enlarge"; // current enlarge/shrink choice, applied when the areas view is created
let quizDecided = 0; // quiz rounds: areas decided so far
const QUIZ_REVEAL_MS = 1800; // pause after the last quiz answer, so the final warp can be seen before the results
// A round has four stages: choosing a category, choosing a difficulty, resizing the areas, and comparing results after Finish.
type Stage = "select" | "difficulty" | "playing" | "results";
let stage: Stage = "select";
let selectedCategory: Category | null = null; // highlighted in the menu
let playingCategory: Category | null = null; // category of the current round
let selectedMode: GameMode | null = null; // difficulty highlighted in the menu
let playingMode: ModeRules = MODES.hard; // difficulty of the current round
// One place of a category: position, name and readable kind (e.g. "Fast food").
interface Place {
  lat: number;
  lng: number;
  name: string;
  kind: string;
}
let categoryPOIs: [number, number][] = []; // POIs of the playing category (lat, lng)
let categoryPlaces: Place[] = []; // the same POIs with name and kind, for the places layer
const RESULT_TRANSITION_MS = 2000;
const AREA_WEST_MARGIN_PX = 78; // gap between the westernmost area edge and the sidebar in the areas view (growing areas may spill a bit)
// Scalings of the real-data warp. "smooth" mixes each area's share of the POIs with its original area share (see
// realDataLevels in poiCounts.ts): target share = 0.5 * POI share + 0.5 * area share, so no area shrinks below half.
// "log" and "sqrt" are classic cartograms of the plain POI count on a log or square-root scale, ignoring the original
// area sizes. Empty areas count as 0.5 (log) or 0.25 (sqrt) POIs and no area shrinks below 20% of its size.
const REAL_DATA_SCALINGS = {
  smooth: { kind: "blend", areaWeight: 0.5 },
  log: { kind: "count", transform: "log", emptyCount: 0.5, minFactor: 0.2 },
  sqrt: { kind: "count", transform: "sqrt", emptyCount: 0.25, minFactor: 0.2 },
} as const satisfies Record<string, RealScaling>;
type RealMode = keyof typeof REAL_DATA_SCALINGS;
let realMode: RealMode = "sqrt";
const modeButtons = document.querySelectorAll<HTMLButtonElement>("[data-mode]");

let gridView: GameView | null = null;
let areaView: AreaCartogramView | null = null;
let miniMap: MiniMap | null = null; // unwarped overview map, linked to the areas view by hover
let areaSource: GridSource | null = null; // city-area polygons, loaded on first switch
let areaBounds: L.LatLngBounds | null = null;
let areaDatasetHash: string | null = null; // identifies the exact city_areas.geojson a submission was made on
let gridStartView: { center: L.LatLng; zoom: number } | null = null; // restored when switching back from the areas view
let baseTiles: L.TileLayer | null = null;
let viewRequest = 0; // bumped on every view switch so a slow, superseded switch can abort itself

// Hides or shows the live Leaflet tiles; they're hidden whenever a warped snapshot is drawn in their place.
function setLiveTilesVisible(visible: boolean) {
  map.getPane("tilePane")!.style.visibility = visible ? "visible" : "hidden";
}

// The views wait for the map's real starting view AND its base tiles to finish loading (see map.ts), so they are
// set up in here rather than right after createMap() returns.
const map = createMap(BAMBERG_BOUNDS, (map, tiles) => {
  const start_zoom = map.getZoom();
  baseTiles = tiles;
  gridStartView = { center: map.getCenter(), zoom: start_zoom };
  areasToggle.disabled = false; // the view switch needs the grid's starting view, so it unlocks only now
  document.getElementById("reset_bt")?.addEventListener("click", () => map.setZoom(start_zoom));
  void applyViewMode(); // the areas view is the default; the parked hex grid is only built if someone switches to it
});

// Builds the (parked) hex-grid view: grid, warp mesh and warped basemap. Lazy, because it is slow (it rasterizes the
// basemap) and the game starts in the areas view; until it exists the live tiles stay visible.
function buildGridView() {
  // Swap createHexGridSource(...) for a different GridSource implementation to
  // change the grid shape — mesh/render/warp code below doesn't need to change.
  const gridSource = createHexGridSource(BAMBERG_BOUNDS, H3_RESOLUTION);
  const mesh = new GridMesh(gridSource, WARP_CONFIG, BAMBERG_BOUNDS.getCenter().lat);

  // Rasterizes the loaded basemap and warps it in step with the grid — see
  // mapWarpRenderer.ts for how (and why Leaflet tiles alone can't do this).
  const warp = new MapWarpRenderer(map, gridSource, mesh, "warpGridPane");
  warp.start();

  const handle = renderGrid(map, gridSource, mesh, WARP_CONFIG.clickCap, undefined, () => warp.redraw());
  gridView = { source: gridSource, mesh, handle, warp };
  updateCellStats();
}

const POI_COLORS: Record<string, string> = { bar: "#e63946", pub: "#f4a261", restaurant: "#888888" };
const poiLayer = L.layerGroup(); // hex-grid view only: added to the map by applyOverlayVisibility

// Views only exist once the map is ready (see createMap callback above); POIs arrive
// separately from the POI snapshot. Cell stats need both, so whichever finishes last triggers them.
const loadedPOIs: [number, number][] = [];
const TOP_CELLS = 10; // only the N most populated cells get stats

// Puts a "count / percent" hover tooltip on the top-N most populated hex cells (once grid and POIs are both loaded).
// Deliberately not done for the city areas: showing real counts there would bias the user's size estimates.
function updateCellStats() {
  if (!gridView || loadedPOIs.length === 0) return;
  for (const [id, stat] of topCellStats(loadedPOIs, gridView.source, TOP_CELLS)) {
    gridView.handle.setCellTooltip(id, `<strong>${stat.count}</strong> POIs &middot; ${stat.percent}%`);
  }
}

// Marks the median-density area as the reference ("typical") area and shows its POI count on hover — the one
// number users get as an anchor for judging the other areas. Needs both the areas view and the POIs.
function updateAreaReference() {
  if (!areaView || !areaSource || stage === "select" || stage === "difficulty" || categoryPOIs.length === 0) return;
  const reference = medianDensityCell(categoryPOIs, areaSource);
  if (reference) areaView.setReference(reference.id, reference.count);
}

// Shows or hides the active view's overlay (grid + POI markers, or the area cells) following the map button.
function applyOverlayVisibility() {
  const layers = areasToggle.checked ? [areaView?.layer] : [gridView?.handle.layer, poiLayer];
  for (const layer of [gridView?.handle.layer, areaView?.layer, poiLayer]) layer?.remove();
  if (!overlayOn) return;
  for (const layer of layers) layer?.addTo(map);
}

// Hex-encoded SHA-256 of a string, or null where the browser has no crypto.subtle (non-secure context).
async function sha256Hex(text: string): Promise<string | null> {
  try {
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
    return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  } catch {
    return null;
  }
}

// Loads city_areas.geojson once and keeps the parsed areas and their overall bounds.
async function loadAreaSource(): Promise<void> {
  if (areaSource) return;
  const res = await fetch("city_areas.geojson");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const text = await res.text();
  // Hashed with Unix line endings: git checks the file out with CRLF on some Windows setups, and the dataset id must
  // be the same on every machine, or the averages find no comparable guesses (see backend g3_modes.dataset_sha256).
  areaDatasetHash = await sha256Hex(text.replace(/\r\n/g, "\n"));
  areaSource = createAreaGridSource(JSON.parse(text));
  areaBounds = L.latLngBounds(areaSource.cells.flatMap((c) => c.corners));
}

// Moves the (otherwise locked, see map.ts) map to a new view: unlocks, jumps, then re-locks to the new zoom/bounds.
// A null zoom means "fit `bounds` snugly" — computed after unlocking, since getBoundsZoom is clamped to the current
// zoom limits, and with fractional zoom allowed so the areas fit exactly rather than to the next whole zoom level.
// With `westMarginPx`, the view is shifted so the bounds' west edge sits that far from the map's left edge (if the
// fit leaves more room than that); the lock bounds are widened to the east so Leaflet doesn't re-center the view.
function moveLockedView(center: L.LatLngExpression, zoom: number | null, bounds: L.LatLngBounds, westMarginPx?: number) {
  map.setMaxBounds(null as unknown as L.LatLngBounds);
  map.setMinZoom(0);
  map.setMaxZoom(19);
  if (zoom === null) {
    map.options.zoomSnap = 0;
    zoom = map.getBoundsZoom(bounds, false, L.point(16, 16));
  }
  let lockBounds = bounds;
  if (westMarginPx !== undefined) {
    const nw = map.project(bounds.getNorthWest(), zoom);
    const se = map.project(bounds.getSouthEast(), zoom);
    const shift = Math.max(0, (map.getSize().x - (se.x - nw.x)) / 2 - westMarginPx); // px to move the content left
    if (shift > 0) {
      center = map.unproject(map.project(center, zoom).add([shift, 0]), zoom);
      const east = map.unproject(se.add([2 * shift, 0]), zoom);
      lockBounds = L.latLngBounds(bounds.getSouthWest(), L.latLng(bounds.getNorth(), east.lng));
    }
  }
  map.setView(center, zoom);
  map.setMinZoom(zoom);
  map.setMaxZoom(zoom);
  map.setMaxBounds(lockBounds);
}

// Resolves once every tile in the map has finished loading (or failed). Checked on the tiles themselves as well as on
// Leaflet's "load" event, so tiles that were already cached are not waited for in vain. The long timeout is only a
// safety net: giving up early would snapshot a half-empty basemap (a slow tile server takes seconds per tile).
function whenTilesLoaded(): Promise<void> {
  return new Promise((resolve) => {
    const settled = () => {
      const tiles = [...map.getContainer().querySelectorAll<HTMLImageElement>(".leaflet-tile")];
      return tiles.length > 0 && tiles.every((img) => img.complete);
    };
    const finish = () => {
      clearInterval(poll);
      clearTimeout(timer);
      baseTiles?.off("load", finish);
      resolve();
    };
    const poll = setInterval(() => settled() && finish(), 250);
    const timer = setTimeout(finish, 30000);
    baseTiles?.on("load", finish);
  });
}

// Centered levels of the real-data warp (sqrt count method) for the box plot, cached per round: the real levels minus
// their area-weighted mean, the same centering as the saved guesses. Null until the results are known.
let realSqrtCentered: Map<string, number> | null = null;
let perfectCentered: Map<string, number> | null = null; // same for the perfect map of the playing difficulty
function realCenteredLevels(): Map<string, number> | null {
  if (realSqrtCentered) return realSqrtCentered;
  if (!areaSource || !densities) return null;
  realSqrtCentered = centerLevels(realDataLevels(categoryPOIs, areaSource, STEP, MAX_LEVEL, REAL_DATA_SCALINGS.sqrt));
  return realSqrtCentered;
}

// Levels minus their area-weighted mean (needs `densities`), the centring used for the saved guesses.
function centerLevels(levels: Map<string, number>): Map<string, number> {
  let weighted = 0;
  let total = 0;
  for (const [id, level] of levels) {
    const area = densities?.cells.get(id)?.areaKm2 ?? 0;
    weighted += area * level;
    total += area;
  }
  return new Map([...levels].map(([id, level]) => [id, level - weighted / total]));
}

// Levels shown by the Perfect score view. A quiz round ends on the real warp (every area jumps to its real size), so
// there Perfect looks like the real data; the score itself is still measured against perfectCenteredLevels.
function perfectViewLevels(): Map<string, number> | null {
  return playingMode.quiz ? realCenteredLevels() : perfectCenteredLevels();
}

// The perfect map of the playing difficulty (see perfectLevels), centred; what the score is measured against. In hard
// it is the real data itself. Null until the results are known.
function perfectCenteredLevels(): Map<string, number> | null {
  if (perfectCentered) return perfectCentered;
  const real = realCenteredLevels();
  if (!real) return null;
  perfectCentered = centerLevels(perfectLevels(real, playingMode));
  return perfectCentered;
}

// An area is hovered (or left, id null) in the main or the overview map: highlights it in both and, in the average
// view, shows the box plot of all users' guesses for it with the player's own result and the real warp marked.
function onAreaHover(id: string | null) {
  areaView?.setHighlight(id);
  miniMap?.setHighlight(id);
  if (!id || resultChoice !== "average" || !areaView || !areaSource) {
    boxPlot.clear();
    return;
  }
  const label = areaSource.cells.find((c) => c.id === id)?.label ?? "";
  if (playingMode.quiz) {
    const pick = areaView.getUnits().find((u) => u.unit_id === id)?.level ?? null;
    boxPlot.showVotes(label, quizVotes?.get(id) ?? null, pick, quizAnswers?.get(id) ?? null);
    return;
  }
  const mine = areaView.getUnits().find((u) => u.unit_id === id)?.level_centered ?? null;
  boxPlot.show(label, averageStats?.get(id), mine, realCenteredLevels()?.get(id) ?? null);
}

// Moves to the areas view: fits the map to the areas, then (first time only) builds the cartogram view
// and snapshots the basemap at this zoom so it can warp with the areas.
async function showAreaView(request: number) {
  gridView?.warp.setActive(false);
  setLiveTilesVisible(true);
  moveLockedView(areaBounds!.getCenter(), null, areaBounds!, AREA_WEST_MARGIN_PX);
  if (!areaView) {
    areaView = new AreaCartogramView(map, areaSource!.cells);
    areaView.setMode(clickMode);
    areaView.lock(); // clicks only count once a category has been chosen and Play pressed
    miniMap = new MiniMap(document.getElementById("minimap")!, areaSource!.cells);
    miniMap.onHover(onAreaHover); // brushing and linking: hovering an area in either map highlights it in both
    areaView.onHover(onAreaHover);
    areaView.onSettled(drawPlaces); // places appear once a result morph has finished
    areaView.onQuizProgress(onQuizProgress);
    applyOverlayVisibility();
  }
  areaView.setActive(true);
  if (!areaView.hasBasemap) {
    await whenTilesLoaded();
    if (request !== viewRequest) return;
    // Leaflet drops the previous zoom level's tiles shortly after "load"; snapshot only once they are gone
    await new Promise((resolve) => setTimeout(resolve, 400));
    if (request !== viewRequest) return;
    const loaded = map.getContainer().querySelectorAll(".leaflet-tile-loaded").length;
    const total = map.getContainer().querySelectorAll(".leaflet-tile").length;
    console.info("[game3] basemap snapshot:", { loaded, total, zoom: map.getZoom(), size: map.getSize(), mapPane: (map.getPane("mapPane") as any)?._leaflet_pos });
    // never swap the live tiles for an empty snapshot: if nothing loaded, keep them (the map just won't warp)
    if (loaded === 0 || !(await areaView.attachBasemap())) return; // an empty warped map must not replace the live tiles
  }
  setLiveTilesVisible(false);
}

// Switches between the hex grid (original zoom) and the city areas (fit to the whole city), each with its own warped basemap.
async function applyViewMode() {
  if (!gridStartView) return;
  const request = ++viewRequest;
  if (areasToggle.checked) {
    try {
      await loadAreaSource();
    } catch (err) {
      console.error("Failed to load city_areas.geojson:", (err as Error).message);
      areasToggle.checked = false;
      viewLabel.textContent = "View: grid cells";
      syncAreaSidebar();
      return;
    }
    if (request !== viewRequest) return;
    viewLabel.textContent = "View: city areas";
    syncAreaSidebar();
    await showAreaView(request);
  } else {
    areaView?.setActive(false);
    syncAreaSidebar();
    moveLockedView(gridStartView.center, gridStartView.zoom, BAMBERG_BOUNDS);
    if (!gridView) buildGridView();
    gridView?.warp.setActive(true);
    setLiveTilesVisible(false);
    viewLabel.textContent = "View: grid cells";
  }
  applyOverlayVisibility();
  syncAreaSidebar();
}
areasToggle.addEventListener("change", applyViewMode);

// Text of the map badge: the playing category and the result view shown.
function badgeText(): string {
  const mode = resultChoice === "real" ? ` (${realMode})` : "";
  return `${playingCategory?.label ?? ""} \u00B7 ${playingMode.label} \u00B7 ${resultViewName}${mode}`;
}

// Shows the sidebar card for the current stage (areas view only): category menu, resize card, or result views.
// The big button reads Play while choosing and Finish while resizing, and only works in the areas view.
function syncAreaSidebar() {
  const inAreas = areasToggle.checked;
  categoryPanel.hidden = !inAreas || stage !== "select";
  difficultyPanel.hidden = !inAreas || stage !== "difficulty";
  areaPanel.hidden = !inAreas || stage !== "playing";
  infoPanel.hidden = areaPanel.hidden;
  resultsPanel.hidden = !inAreas || stage !== "results";
  summaryPanel.hidden = resultsPanel.hidden;
  scorePanel.hidden = resultsPanel.hidden;
  sidebarActions.hidden = stage === "results"; // its button is gone then, and the empty sticky footer would cover the cards
  viewBadge.hidden = resultsPanel.hidden;
  miniMap?.setVisible(inAreas && (stage === "playing" || stage === "results"));
  viewBadge.textContent = badgeText();
  spreadLegend.hidden = resultsPanel.hidden || resultChoice !== "average";
  boxPlot.setVisible(!spreadLegend.hidden);
  boxPlot.clear();
  realModeRow.hidden = resultChoice !== "real";
  crowdNote.hidden = resultChoice !== "average" || !playingMode.quiz || !quizVotes;
  boxPlot.setVotes(playingMode.quiz);
  renderSpreadLegend();
  spreadLegend.title = playingMode.quiz
    ? "What most players chose for each area, on the plain map. The stronger the tint, the larger the share that chose it"
    : "Agreement between users: robust SD (IQR / 1.349) of the sizes they gave";
  placesToggle.hidden = resultsPanel.hidden;
  primaryBtn.hidden = stage === "results";
  primaryBtn.textContent = stage === "select" ? "Next" : stage === "difficulty" ? "Play" : "Finish";
  const quizOpen = stage === "playing" && playingMode.quiz && quizDecided < (areaSource?.cells.length ?? 0); // a quiz finishes by itself
  primaryBtn.disabled = !inAreas || (stage === "select" && !selectedCategory) || (stage === "difficulty" && !selectedMode) || quizOpen;
  primaryBtn.title = !inAreas
    ? "Switch to the city areas view to play"
    : stage === "select" && !selectedCategory
      ? "Choose a category first"
      : stage === "difficulty" && !selectedMode
        ? "Choose a difficulty first"
        : quizOpen
          ? "Decide every area first"
          : "";
  lede.textContent =
    stage === "select" || stage === "difficulty"
      ? "Choose a category of places and a difficulty, then resize the areas to make them reflect the number of places each one holds."
      : `Resize the areas to make them reflect the number of ${playingCategory?.label} places in each.`;
  if (playingCategory) {
    areaTitle.textContent = `Resize areas \u00B7 ${playingCategory.label} \u00B7 ${playingMode.label}`;
    areaHint.textContent = `${playingMode.hint} Judge them by the number of ${playingCategory.examples}. The orange-tinted area is a typical one; hover it to see its count.`;
  }
}

// Click-mode buttons: choose whether clicking an area enlarges or shrinks it.
const keepButton = document.getElementById("keep-btn") as HTMLButtonElement; // quiz rounds only
function setClickMode(mode: EditMode) {
  clickMode = mode;
  areaView?.setMode(mode);
  for (const other of modeButtons) other.classList.toggle("is-active", other.dataset.mode === mode);
}
for (const button of modeButtons) button.addEventListener("click", () => setClickMode(button.dataset.mode as EditMode));

// TEMPORARY debugging aid: fills the quiz with random answers and skips to the results; such a round is never saved.
// Only offered when the page is opened with ?debug in the URL, so players never see it.
const DEBUG_MODE = new URLSearchParams(window.location.search).has("debug");
let debugRound = false;
const debugRandomBtn = document.getElementById("debug-random-btn") as HTMLButtonElement;
debugRandomBtn.addEventListener("click", () => {
  debugRound = true;
  areaView?.debugRandomQuiz();
});

// Quiz rounds: shows the progress and, once the last area is decided, moves on to the results by itself.
function onQuizProgress(decided: number, total: number) {
  quizDecided = decided;
  finishStatus.textContent = `${decided} / ${total} areas decided`;
  syncAreaSidebar();
  if (decided === total) {
    setTimeout(() => {
      if (stage === "playing" && quizDecided === total) void finishRound();
    }, QUIZ_REVEAL_MS);
  }
}
const resetButton = document.getElementById("area-reset-btn") as HTMLButtonElement; // not in quiz rounds: answers are final
resetButton.addEventListener("click", () => areaView?.reset());
overlayToggle.addEventListener("click", () => {
  overlayOn = !overlayOn;
  overlayToggle.classList.toggle("is-active", overlayOn);
  overlayToggle.setAttribute("aria-pressed", String(overlayOn));
  applyOverlayVisibility();
});

// Places layer: the playing category's POIs as dots on the result maps, moved along with the warp. They are only drawn
// once a morph has settled (no animation yet) and hidden while the map is moving.
const placesToggle = document.getElementById("places-toggle") as HTMLButtonElement;
let placesOn = false;
map.createPane("placesPane").style.zIndex = "450"; // above the area outlines (overlayPane, 400), so the dots get the hover
const placesLayer = L.layerGroup().addTo(map);

// Removes the place dots (e.g. while the map morphs to another view).
function hidePlaces() {
  placesLayer.clearLayers();
}

// Draws the place dots at their warped positions, if the toggle is on and the results are shown.
function drawPlaces() {
  placesLayer.clearLayers();
  if (!placesOn || stage !== "results" || !areaView) return;
  const warped = areaView.getExtraPoints();
  if (warped.length !== categoryPlaces.length) return;
  categoryPlaces.forEach((place, i) => {
    const name = place.name ? escapeHtml(place.name) : "<em>Unnamed</em>";
    L.circleMarker(warped[i], {
      pane: "placesPane",
      radius: 3.5,
      color: "#fff",
      weight: 1,
      fillColor: "#c41c2c",
      fillOpacity: 0.9,
      bubblingMouseEvents: false,
    })
      .bindTooltip(`<strong>${name}</strong><br>${escapeHtml(place.kind)}`, { direction: "top", offset: [0, -4] })
      .addTo(placesLayer);
  });
}

placesToggle.addEventListener("click", () => {
  placesOn = !placesOn;
  placesToggle.classList.toggle("is-active", placesOn);
  placesToggle.setAttribute("aria-pressed", String(placesOn));
  drawPlaces();
});

// One dot of the hex grid view, as stored in the POI snapshot.
interface GridPOI {
  lat: number;
  lng: number;
  name: string;
  amenity: string;
}

// The POI snapshot written by tools/fetch-pois.mjs: every category's places plus the grid dots.
interface POISnapshot {
  fetchedAt: string;
  categories: Record<string, { signature: string[]; places: Place[] }>;
  grid: GridPOI[];
}

// Escapes text pulled from OSM tags before it goes into popup HTML.
function escapeHtml(text: string): string {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

// Adds a colored dot marker for one POI, with a click popup showing its name and amenity type.
// Markers sit at their real (unwarped) position for now, by choice — gridMesh.warpPoint()
// already computes the same warp field used for the map/grid, so making markers drift
// along with a click is a matter of running their lat/lng through it before placing them.
function addPOIMarker(poi: GridPOI) {
  loadedPOIs.push([poi.lat, poi.lng]);
  const name = poi.name || "Unnamed";
  L.circleMarker([poi.lat, poi.lng], {
    radius: 6,
    color: "#1a1a1a",
    weight: 1,
    fillColor: POI_COLORS[poi.amenity] || "#888888",
    fillOpacity: 0.9,
    bubblingMouseEvents: false, // don't let the click also grow the hex cell underneath
  })
    .bindPopup(`<strong>${escapeHtml(name)}</strong><br>${escapeHtml(poi.amenity)}`)
    .addTo(poiLayer);
}

let snapshotLoad: Promise<POISnapshot> | null = null;

// The bundled POI snapshot (data/pois.json), fetched once per page load; a failed fetch can be retried.
function loadSnapshot(): Promise<POISnapshot> {
  snapshotLoad ??= fetch("data/pois.json")
    .then((res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json() as Promise<POISnapshot>;
    })
    .catch((err) => {
      snapshotLoad = null;
      throw err;
    });
  return snapshotLoad;
}

// Puts the grid view's dots on the map from the snapshot.
async function loadPOIs(): Promise<void> {
  try {
    (await loadSnapshot()).grid.forEach(addPOIMarker);
    updateCellStats();
  } catch (err) {
    console.error("Failed to load the POI snapshot:", (err as Error).message);
  }
}

loadPOIs();

// The big button: Play (after choosing a category) starts a round, Finish saves it and shows the results.
const primaryBtn = document.getElementById("primary-btn") as HTMLButtonElement;
const finishStatus = document.getElementById("finish-status")!;
primaryBtn.addEventListener("click", () => {
  if (!areasToggle.checked) return; // belt and braces: the button is disabled outside the areas view
  if (stage === "select") {
    stage = "difficulty";
    syncAreaSidebar();
  } else if (stage === "difficulty") void startRound();
  else if (stage === "playing") void finishRound();
});

// Difficulty menu: one option per mode, same look as the category menu.
for (const rules of MODE_ORDER.map((id) => MODES[id])) {
  const option = document.createElement("button");
  option.type = "button";
  option.className = "category-option";
  option.setAttribute("role", "radio");
  option.setAttribute("aria-checked", "false");
  option.innerHTML =
    `<span class="category-text"><span class="category-name">${rules.label}:</span> ` +
    `<span class="category-examples">${rules.blurb}</span></span>`;
  option.addEventListener("click", () => {
    selectedMode = rules.id;
    for (const other of difficultyMenu.querySelectorAll<HTMLButtonElement>(".category-option")) {
      const active = other === option;
      other.classList.toggle("is-active", active);
      other.setAttribute("aria-checked", String(active));
    }
    syncAreaSidebar();
  });
  difficultyMenu.appendChild(option);
}
document.getElementById("difficulty-back-btn")!.addEventListener("click", () => {
  stage = "select";
  syncAreaSidebar();
});

// Category menu: one rectangular, icon-led option per category; picking one also starts fetching its places.
for (const category of CATEGORIES) {
  const option = document.createElement("button");
  option.type = "button";
  option.className = "category-option";
  option.setAttribute("role", "radio");
  option.setAttribute("aria-checked", "false");
  option.dataset.category = category.id;
  option.innerHTML =
    `<span class="category-icon">${category.icon}</span>` +
    `<span class="category-text"><span class="category-name">${category.label}:</span> ` +
    `<span class="category-examples">${category.examples}</span></span>`;
  option.addEventListener("click", () => {
    selectedCategory = category;
    for (const other of categoryMenu.querySelectorAll<HTMLButtonElement>(".category-option")) {
      const active = other === option;
      other.classList.toggle("is-active", active);
      other.setAttribute("aria-checked", String(active));
    }
    void loadCategoryPOIs(category).catch(() => {}); // prefetch; Play reports a failure
    syncAreaSidebar();
  });
  categoryMenu.appendChild(option);
}

// Places of a category, from the POI snapshot. Warns when the snapshot was fetched with other tags or filters
// than the category has now, since its counts would then not match what the player is asked about.
async function loadCategoryPOIs(category: Category): Promise<Place[]> {
  const entry = (await loadSnapshot()).categories[category.id];
  if (!entry) throw new Error(`Category "${category.id}" is missing from data/pois.json — run npm run fetch-pois`);
  if (entry.signature.join(",") !== categorySignature(category).join(",")) {
    console.warn(`data/pois.json is stale for "${category.id}" (its tags or filters changed) — run npm run fetch-pois`);
  }
  return entry.places;
}

// Play: loads the chosen category's places, then unlocks the areas for resizing and marks the reference area.
async function startRound() {
  if (!selectedCategory || !selectedMode || !areaView || !areaSource) {
    finishStatus.textContent = "The city areas are still loading — try again in a moment.";
    return;
  }
  primaryBtn.disabled = true;
  finishStatus.textContent = "Loading places…";
  try {
    categoryPlaces = await loadCategoryPOIs(selectedCategory);
    categoryPOIs = categoryPlaces.map((p): [number, number] => [p.lat, p.lng]);
  } catch (err) {
    console.error(err);
    finishStatus.textContent = "Couldn't load these places — please try again.";
    syncAreaSidebar();
    return;
  }
  finishStatus.textContent = "";
  playingCategory = selectedCategory;
  playingMode = MODES[selectedMode];
  densities = densityStats(categoryPOIs, areaSource);
  realSqrtCentered = null;
  perfectCentered = null;
  areaView.setLimits(playingMode.minLevel, playingMode.maxLevel, playingMode.levelsPerClick);
  const real = realCenteredLevels();
  // the answers (judged per click) and the real sqrt warp an area jumps to once decided, both kept inside the view
  areaView.setQuiz(playingMode.quiz && real ? perfectLevels(real, playingMode) : null, real ?? undefined);
  quizDecided = 0;
  keepButton.hidden = !playingMode.quiz;
  resetButton.hidden = playingMode.quiz; // a reset would let players redo answers whose real size they have already seen
  debugRandomBtn.hidden = !playingMode.quiz || !DEBUG_MODE;
  debugRound = false;
  if (!playingMode.quiz && clickMode === "keep") setClickMode("enlarge");
  stage = "playing";
  areaView.beginAttempt();
  updateAreaReference();
  syncAreaSidebar();
}

// Finish: saves the current area sizes as one submission (when logged in), locks the answer and switches the
// sidebar to the result views.
async function finishRound() {
  if (!areaView || !areaSource || !playingCategory) return;
  primaryBtn.disabled = true;
  let saved: string | null = null; // submission id text once the guess is stored
  // An attempt without any change (no clicks, or every area back at the same level) carries no information, so it is
  // not saved and stays out of the analytics.
  const units = areaView.getUnits();
  const untouched = areaView.clickCount === 0 || new Set(units.map((u) => u.level)).size === 1;
  if (userId !== null && !untouched && !debugRound) {
    finishStatus.textContent = "Saving…";
    try {
      const id = await postG3Submission({
        user_id: userId,
        view_type: "areas",
        category: playingCategory.id,
        params: {
          dataset: "city_areas.geojson",
          dataset_sha256: areaDatasetHash,
          category: playingCategory.id,
          tags: categorySignature(playingCategory),
          mode: playingMode.id, // guesses of different difficulties are never compared (see /g3_average)
          level_range: [playingMode.minLevel, playingMode.maxLevel],
          levels_per_click: playingMode.levelsPerClick,
          quiz: playingMode.quiz, // the map showed the correct size after each choice
          ...areaView.getParams(),
        },
        n_clicks: areaView.clickCount,
        duration_ms: Math.round(performance.now() - areaView.startedAt),
        units,
      });
      saved = `#${id}`;
    } catch (err) {
      console.error(err);
      finishStatus.textContent = "Saving failed — please try again.";
      syncAreaSidebar();
      return;
    }
  }
  showResults(areaView, areaSource);
  finishStatus.textContent = "";
  saveStatus.textContent = saved
    ? `\u2713 Guess saved (submission ${saved}).`
    : debugRound
      ? "\u26A0 Debug round: random guesses, NOT saved."
      : untouched
      ? "\u26A0 Guess NOT saved: no sizes were changed."
      : "\u26A0 Guess NOT saved: not logged in.";
  saveStatus.className = "save-status " + (saved ? "is-ok" : "is-warn");
}

// Locks the answer and swaps the sidebar to the result views; real POI counts are revealed in the hover tooltips now.
function showResults(view: AreaCartogramView, source: GridSource) {
  stage = "results";
  view.lock();
  densities = densityStats(categoryPOIs, source);
  view.setExtraPoints(categoryPOIs); // places ride along with every result warp (see drawPlaces)
  renderSummary();
  renderScore(view);
  resultChoice = "guess";
  refreshResultTooltips();
  syncSpreadColors(); // quiz rounds open on the right/wrong tint
  syncAreaSidebar();
  void loadAverageView();
}

// Formats a share as a whole percentage; tiny non-zero shares read "under 1%" rather than "0%".
function formatShare(share: number): string {
  return share > 0 && share < 0.005 ? "under 1%" : `${Math.round(share * 100)}%`;
}

// Formats a "times what its size suggests" multiple the same way everywhere: one decimal below 10, none above.
function formatTimes(times: number): string {
  return `${times.toFixed(times < 10 ? 1 : 0)}&times;`;
}

// Fills the results summary card: the total, then one sentence each for the hotspot (the area with the most places),
// a small area with unusually many places and a large one with unusually few (see areaContrasts).
function renderSummary() {
  summaryText.innerHTML = "";
  if (!densities || !areaSource || !playingCategory) return;
  const facts = areaContrasts(densities);
  const name = (s: AreaShare) => {
    const label = escapeHtml(areaSource!.cells.find((c) => c.id === s.id)?.label ?? s.id);
    return `<span class="summary-area" data-area="${s.id}">${label}</span>`;
  };
  const noun = playingCategory.noun;
  const paragraphs = [`<p class="summary-lead">Bamberg has <strong>${facts.total}</strong> ${noun} across its ${densities.cells.size} city areas.</p>`];
  const h = facts.hotspot;
  if (h) {
    const covers = h.areaShare < h.poiShare ? "covers only" : "covers";
    const text = `${formatShare(h.poiShare)} of them are in ${name(h)}, which ${covers} ${formatShare(h.areaShare)} of the city.`;
    paragraphs.push(`<p><span class="summary-tag">Hotspot</span>${text}</p>`);
  }
  const b = facts.smallBusy;
  if (b) {
    const times = b.poiShare / b.areaShare;
    paragraphs.push(
      `<p><span class="summary-tag">Small but busy</span>${name(b)} is only ${formatShare(b.areaShare)} of the city, yet has ` +
        `${formatShare(b.poiShare)} of the ${noun}: ${formatTimes(times)} what its size suggests.</p>`
    );
  }
  const q = facts.largeQuiet;
  if (q) {
    const few = q.poiShare === 0 ? `none of the ${noun}` : `just ${formatShare(q.poiShare)} of the ${noun}`;
    paragraphs.push(`<p><span class="summary-tag">Large but quiet</span>${name(q)} takes up ${formatShare(q.areaShare)} of the city but has ${few}.</p>`);
  }
  summaryText.innerHTML = paragraphs.join("");
}

// Score card of a quiz round: how many areas got the right answer, plus which way the wrong ones went.
function renderQuizScore(view: AreaCartogramView, value: HTMLElement, fill: HTMLElement, list: HTMLElement) {
  const real = realCenteredLevels();
  const units = view.getUnits();
  if (!real) {
    value.textContent = "--";
    return;
  }
  const answers = perfectLevels(real, playingMode);
  let right = 0;
  let tooBig = 0; // picked enlarge where the answer was smaller
  let tooSmall = 0; // picked shrink where the answer was bigger
  let keptWrong = 0; // kept an area that had to change
  for (const u of units) {
    const answer = answers.get(u.unit_id) ?? 0;
    if (u.level === answer) right++;
    else if (u.level === 0) keptWrong++;
    else if (u.level > answer) tooBig++;
    else tooSmall++;
  }
  value.textContent = String(right);
  fill.style.width = "0";
  requestAnimationFrame(() => (fill.style.width = `${(100 * right) / units.length}%`)); // next frame, so the meter animates in
  const areas = (n: number) => `<strong>${n}</strong> too many area${n === 1 ? "" : "s"}`;
  const facts: string[] = [];
  if (right === units.length) facts.push("Every area was right.");
  if (tooBig > 0) facts.push(`You enlarged ${areas(tooBig)}.`);
  if (tooSmall > 0) facts.push(`You shrank ${areas(tooSmall)}.`);
  if (keptWrong > 0) facts.push(`You kept <strong>${keptWrong}</strong> area${keptWrong === 1 ? "" : "s"} that needed to change.`);
  list.innerHTML = facts.map((f) => `<li>${f}</li>`).join("");
}

// Fills the score card: the guess against the real data as shown by default (sqrt warp, centred), plus how many clicks
// off it was on average, whether the order of the areas was right, whether it was too flat or too extreme, and the
// biggest miss.
function renderScore(view: AreaCartogramView) {
  const value = document.getElementById("score-value")!;
  const fill = document.getElementById("score-fill")!;
  const list = document.getElementById("score-facts")!;
  const real = perfectCenteredLevels(); // the perfect map of this difficulty; in hard that is the real data
  const guess = new Map(view.getUnits().map((u) => [u.unit_id, u.level_centered]));
  const result = real ? scoreGuess(guess, real, playingMode.scoreTolerance) : null;
  const perClick = playingMode.levelsPerClick; // errors are reported in clicks of this difficulty
  const total = areaSource?.cells.length ?? 0;
  document.getElementById("score-max")!.textContent = playingMode.quiz ? `/ ${total}` : "/ 100";
  document.getElementById("score-scale-min")!.textContent = playingMode.quiz ? "0 = every answer wrong" : "0 = no better than leaving the map as it was";
  document.getElementById("score-scale-max")!.textContent = playingMode.quiz
    ? `${total} = every area answered right`
    : playingMode.id === "hard"
      ? "100 = matches the real data (within half a click counts as exact)"
      : `100 = the perfect map for ${playingMode.label}`;
  if (playingMode.quiz) {
    renderQuizScore(view, value, fill, list);
    return;
  }
  list.innerHTML = "";
  fill.style.width = "0";
  if (!result || !areaSource) {
    value.textContent = "--";
    return;
  }
  value.textContent = String(result.score);
  requestAnimationFrame(() => (fill.style.width = `${result.score}%`)); // next frame, so the meter animates in

  const untouched = [...guess.values()].every((level) => Math.abs(level) < 1e-9);
  const facts: string[] = [];
  if (untouched) {
    facts.push("You left every area at its real size, so there is nothing to compare yet.");
  } else {
    const off = result.clicksOff / perClick;
    facts.push(`On average you were <strong>${off.toFixed(1)} click${off.toFixed(1) === "1.0" ? "" : "s"}</strong> off per area.`);
    const rho = result.rankCorrelation;
    // ranks compare how much each area was resized (centred level), not its final size
    const match = rho >= 0.8 ? "closely" : rho >= 0.6 ? "mostly" : rho >= 0.3 ? "partly" : "hardly";
    facts.push(`Which areas you grew and shrank the most <strong>${match}</strong> matched the real data.`);
    // the slope only means something when the order is at least roughly right
    if (rho >= 0.3) {
      const s = result.slope;
      facts.push(
        s < 0.75
          ? "Your map is <strong>flatter</strong> than reality: the real differences between the areas are bigger."
          : s > 1.33
            ? "Your map is <strong>more extreme</strong> than reality: the differences are smaller than you made them."
            : "The <strong>strength</strong> of your differences was about right."
      );
    }
    const w = result.worst;
    if (w && Math.abs(w.diff) / perClick >= 0.5) {
      const label = escapeHtml(areaSource.cells.find((c) => c.id === w.id)?.label ?? w.id);
      const clicks = Math.round(Math.abs(w.diff) / perClick);
      facts.push(
        `Biggest miss: <span class="summary-area" data-area="${w.id}">${label}</span>, ` +
          `${clicks} click${clicks === 1 ? "" : "s"} too ${w.diff > 0 ? "big" : "small"}.`
      );
    }
  }
  list.innerHTML = facts.map((f) => `<li>${f}</li>`).join("");
}

// Hovering an area name in the summary or score card highlights that area on both maps, like hovering the area itself.
for (const container of [summaryText, document.getElementById("score-facts")!]) {
  container.addEventListener("mouseover", (e) => {
    const id = (e.target as HTMLElement).closest<HTMLElement>("[data-area]")?.dataset.area;
    if (id) onAreaHover(id);
  });
  container.addEventListener("mouseout", (e) => {
    if ((e.target as HTMLElement).closest("[data-area]")) onAreaHover(null);
  });
}

// Colours the areas by how much users disagree in the average view, and back to neutral in every other view.
function syncSpreadColors() {
  if (!areaView) return;
  if (resultChoice === "average" && playingMode.quiz && quizVotes) {
    // hue = what most players chose, strength = how many of them agreed; too few guesses are marked red
    const voted = [...quizVotes].filter(([, v]) => v && v.n >= MIN_VOTES) as [string, Vote][];
    areaView.setAreaColors(
      new Map([...quizVotes].map(([id, v]) => [id, v && v.n >= MIN_VOTES ? VOTE_COLORS[Math.sign(v.winner.level) + 1] : FEW_VOTES_COLOR])),
      new Map(voted.map(([id, v]) => [id, 0.15 + 0.6 * ((v.agreement - 1 / 3) / (2 / 3))]))
    );
  } else if (resultChoice === "average" && averageStats) {
    areaView.setAreaColors(new Map([...averageStats].map(([id, s]) => [id, spreadColor(s.robust_sd_level_centered)])));
  } else if (resultChoice === "guess" && playingMode.quiz && areaView.quizCorrectness()) {
    // quiz guess view: a light green tint for right choices, a light red one for wrong ones
    const correct = areaView.quizCorrectness()!;
    areaView.setAreaColors(
      new Map([...correct].map(([id, right]) => [id, right ? QUIZ_RIGHT_COLOR : QUIZ_WRONG_COLOR])),
      new Map([...correct].map(([id]) => [id, 0.3]))
    );
  } else {
    areaView.setAreaColors(null);
  }
}

// Rebuilds the area tooltips for the result views: POI counts and size factors per area, laid out per view (guess,
// real data, average).
function refreshResultTooltips() {
  if (!areaView || !areaSource || !densities) return;
  const view = areaView;
  const info = densities;
  const realWarp = realDataDetails(categoryPOIs, areaSource, REAL_DATA_SCALINGS[realMode]);
  const sqrtWarp = realDataDetails(categoryPOIs, areaSource, REAL_DATA_SCALINGS.sqrt); // the average view compares with the sqrt warp
  const maxFactor = Math.pow(STEP, MAX_LEVEL);
  // Size factors in the average view use the same scale as the box plot: STEP^(centred level), where a centred level is
  // the level minus the area-weighted mean level (as saved with every guess). The real warp is centred the same way.
  const guessCentered = new Map(view.getUnits().map((u) => [u.unit_id, u.level_centered]));
  const realCentered = realCenteredLevels();
  const sizeFactor = (level: number) => Math.pow(STEP, level);

  const html = new Map<string, () => string>();
  for (const cell of areaSource.cells) {
    html.set(cell.id, () => {
      const real = info.cells.get(cell.id)!;
      const lines = [`<strong>${cell.label ?? ""}</strong>${cell.id === info.referenceId ? " &middot; reference area" : ""}`];
      const detail = realWarp.get(cell.id)!;

      // what is drawn right now, as a size change relative to the average drawn size change
      const rendered = view.getRenderedAreaFactors();
      let weighted = 0;
      let totalArea = 0;
      for (const [id, factor] of rendered) {
        const area = info.cells.get(id)!.areaKm2;
        weighted += area * factor;
        totalArea += area;
      }
      const renderedFactor = rendered.get(cell.id)! / (weighted / totalArea);

      // average view: POI counts and size factors of the three warps side by side, then the spread of the guesses
      if (resultChoice === "average" && averageLevels && playingMode.quiz) {
        const vote = quizVotes?.get(cell.id);
        const answer = quizAnswers?.get(cell.id) ?? 0;
        const rows = (vote?.options ?? []).map((o) => `${o === vote!.winner ? "<strong>" : ""}${o.label}: ${Math.round(o.share * 100)}% (${o.count})${o === vote!.winner ? "</strong>" : ""}`);
        const lines = [`<strong>${cell.label ?? ""}</strong>${cell.id === info.referenceId ? " &middot; reference area" : ""}`, ...rows];
        if (vote) {
          const agreement = vote.n >= MIN_VOTES ? voteClass(vote.agreement).label.toLowerCase() : `n/a (needs ${MIN_VOTES}+ guesses, n = ${vote.n})`;
          lines.push(`Agreement: ${agreement}`, `Majority ${vote.winner.level === answer ? "<strong>right</strong>" : "wrong"} (answer: ${answer > 0 ? "enlarge" : answer < 0 ? "shrink" : "keep"})`);
        } else lines.push("No guesses yet");
        return lines.join("<br>");
      }
      if (resultChoice === "average" && averageLevels) {
        const sq = sqrtWarp.get(cell.id)!;
        const realSize = sizeFactor(realCentered?.get(cell.id) ?? 0);
        const realFactor = `&times;${realSize.toFixed(2)}${sq.factor > maxFactor ? ` (capped at &times;${maxFactor.toFixed(1)})` : ""}`;
        const row = (label: string, pois: string, size: string) =>
          `<tr><td>${label}</td><td class="num">${pois}</td><td class="num">${size}</td></tr>`;
        // POIs a warp implies, roughly: its size factor times the expected count
        const implied = (factor: number) => `&asymp; ${Math.round(sq.expected * factor)}`;
        const mineSize = sizeFactor(guessCentered.get(cell.id) ?? 0);
        const averageSize = sizeFactor(averageLevels.get(cell.id) ?? 0);
        const table =
          `<table class="tip-table"><tr><th></th><th>POIs</th><th>Size</th></tr>` +
          row("Expected from size", sq.expected.toFixed(1), "&times;1.00") +
          row("Your guess", implied(mineSize), `&times;${mineSize.toFixed(2)}`) +
          row("Average guess", implied(averageSize), `&times;${averageSize.toFixed(2)}`) +
          row("Real (&radic; warp)", String(real.count), realFactor) +
          `</table>`;
        const spread: string[] = [];
        const stats = averageStats?.get(cell.id);
        if (stats && stats.q1_level_centered !== null && stats.q3_level_centered !== null) {
          spread.push(`Middle half of guesses: &times;${sizeFactor(stats.q1_level_centered).toFixed(2)} to &times;${sizeFactor(stats.q3_level_centered).toFixed(2)} (n = ${stats.n})`);
          const agreement = spreadClass(stats.robust_sd_level_centered)!;
          spread.push(`Agreement: ${agreement.label.toLowerCase()} (robust SD ${stats.robust_sd_level_centered!.toFixed(1)} levels)`);
        } else if (stats) {
          spread.push(`Spread: n/a (needs 4+ guesses, n = ${stats.n})`);
        }
        const check = [
          `Drawn now: &times;${renderedFactor.toFixed(2)} &rarr; R = ${(sq.ratio / renderedFactor).toFixed(2)}`,
          `<span class="tip-note">Size: relative to the average size change (same scale as the box plot).<br>R = actual &divide; expected POIs (1 = as many as its size suggests)</span>`,
        ];
        return [lines[0], table, ...spread].join("<br>") + "<hr>" + check.join("<br>");
      }

      // real-data view: the actual multiple (same number as the summary card), then the size the warp draws it at,
      // which is smaller for busy areas because the warp scales the counts down; then the quantities behind it
      if (resultChoice === "real") {
        const places =
          real.count === 0
            ? `Places: none (its size suggests &asymp; ${detail.expected.toFixed(1)})`
            : `Places: ${real.count}, <strong>${formatTimes(detail.ratio)}</strong> what its size suggests`;
        const limit = detail.floored ? " (minimum)" : detail.factor > maxFactor ? " (maximum)" : "";
        const drawn = `Drawn at: <strong>&times;${Math.min(detail.factor, maxFactor).toFixed(2)}</strong> its real size${limit}`;
        const why = {
          sqrt: "Sizes follow the square root of the count, so the busiest areas don't take over the map.",
          log: "Sizes follow the log of the count, which evens out the areas even more than the square root.",
          smooth: "Sizes are half the real multiple and half the original size, a gentler version of the real data.",
        }[realMode];
        const details: string[] = [];
        if (realMode !== "smooth") {
          const empty = REAL_DATA_SCALINGS[realMode].emptyCount;
          const shown = real.count === 0 ? String(empty) : String(real.count);
          details.push(
            realMode === "log"
              ? `Log value: log&#8322;(${shown}+1) = ${detail.value.toFixed(2)}`
              : `Sqrt value: &radic;${shown} = ${detail.value.toFixed(2)}`,
            ...(real.count === 0 ? [`(an empty area counts as ${empty} POIs)`] : []),
            `Share of ${realMode} total: ${(detail.valueShare * 100).toFixed(1)}% (original map share ${(detail.areaShare * 100).toFixed(1)}%)`
          );
        }
        details.push(`Area: ${real.areaKm2.toFixed(1)} km&sup2; &rarr; ${(real.areaKm2 * Math.min(detail.factor, maxFactor)).toFixed(1)} km&sup2; (drawn now: ${(real.areaKm2 * renderedFactor).toFixed(1)} km&sup2;)`);
        return [lines[0], places, drawn, `<span class="tip-note">${why}</span>`].join("<br>") + "<hr>" + details.join("<br>");
      }
      lines.push(`Real POI count: ${real.count}`);

      // observed vs expected POIs, the size factor the real-data warp calculates, and what is drawn right now
      const debug = [
        `Expected by size: ${detail.expected.toFixed(1)} POIs &middot; R = ${detail.ratio.toFixed(2)}`,
        `Calculated warp (${realMode}):&times;${detail.factor.toFixed(2)}${detail.factor > maxFactor ? ` (capped at &times;${maxFactor.toFixed(1)})` : ""} &rarr; R would be ${(detail.ratio / Math.min(detail.factor, maxFactor)).toFixed(2)}`,
        `Drawn now: &times;${renderedFactor.toFixed(2)} &rarr; R = ${(detail.ratio / renderedFactor).toFixed(2)}`,
      ];
      return lines.join("<br>") + "<hr>" + debug.join("<br>");
    });
  }
  view.setTooltips(html);
}

// Fetches the distribution of the centered level of every area over all saved submissions of this category (every
// user, every attempt); the map's average is the 10% trimmed mean of it and enables the average view when there is any data. Runs after the guess was saved, so it includes it.
async function loadAverageView() {
  const button = document.querySelector<HTMLButtonElement>('[data-result-view="average"]')!;
  if (!playingCategory) return;
  try {
    const average = await getG3Average("areas", STEP, areaDatasetHash, playingCategory.id, categorySignature(playingCategory), playingMode.id, playingMode.levelsPerClick);
    if (average.n_submissions === 0 || average.units.length === 0) {
      button.textContent = "Average of all guesses (no data yet)";
      return;
    }
    averageStats = new Map(average.units.map((u) => [u.unit_id, u]));
    const real = realCenteredLevels();
    if (playingMode.quiz && real) {
      // the average map is the majority vote per area, drawn at the level of the winning option
      quizAnswers = perfectLevels(real, playingMode);
      quizVotes = new Map([...quizAnswers].map(([id, answer]) => [id, tallyVotes(averageStats!.get(id), playingMode.levelsPerClick, answer)]));
      averageLevels = new Map([...quizVotes].map(([id, v]) => [id, v?.winner.level ?? 0]));
      const voted = [...quizVotes].filter(([, v]) => v);
      const right = voted.filter(([id, v]) => v!.winner.level === quizAnswers!.get(id)).length;
      crowdNote.textContent = `The majority vote got ${right} of ${voted.length} areas right.`;
    } else {
      averageLevels = new Map(average.units.map((u) => [u.unit_id, Math.max(-MAX_LEVEL, Math.min(MAX_LEVEL, u.trimmed_mean_level_centered))]));
    }
    button.textContent = `Average of all guesses (${average.n_submissions})`;
    button.disabled = false;
  } catch (err) {
    console.error(err);
    button.textContent = "Average of all guesses (unavailable)";
  }
}

// Back to the category menu: wipes the round (sizes, reference mark, counts, average) and unlocks the choice.
function returnToCategorySelect() {
  stage = "select";
  playingCategory = null;
  categoryPOIs = [];
  categoryPlaces = [];
  hidePlaces();
  areaView?.setExtraPoints([]);
  averageLevels = null;
  averageStats = null;
  quizVotes = null;
  quizAnswers = null;
  realSqrtCentered = null;
  perfectCentered = null;
  areaView?.resetRound();
  resultViewName = "Your guess";
  resultChoice = "guess";
  densities = null;
  for (const button of resultButtons) {
    const isGuess = button.dataset.resultView === "guess";
    button.classList.toggle("is-active", isGuess);
    button.setAttribute("aria-pressed", String(isGuess));
  }
  const average = document.querySelector<HTMLButtonElement>('[data-result-view="average"]')!;
  average.textContent = "Average of all guesses";
  average.disabled = true;
  saveStatus.textContent = "";
  saveStatus.className = "save-status";
  finishStatus.textContent = "";
  syncAreaSidebar();
}
document.getElementById("change-category-btn")!.addEventListener("click", returnToCategorySelect);

// Target levels of the real-data warp for the current scaling mode.
function currentRealLevels(source: GridSource): Map<string, number> {
  return realDataLevels(categoryPOIs, source, STEP, MAX_LEVEL, REAL_DATA_SCALINGS[realMode]);
}

// Smooth / Log / Sqrt toggle under the real-data view: re-morphs the map when switched.
for (const button of realModeButtons) {
  button.addEventListener("click", () => {
    realMode = button.dataset.realMode as RealMode;
    for (const other of realModeButtons) {
      other.classList.toggle("is-active", other === button);
      other.setAttribute("aria-pressed", String(other === button));
    }
    viewBadge.textContent = badgeText();
    refreshResultTooltips(); // the debug lines show the factors of the chosen mode
    if (areaView && areaSource && resultChoice === "real") {
      hidePlaces();
      areaView.showLevels(currentRealLevels(areaSource), RESULT_TRANSITION_MS);
    }
  });
}

// Result-view buttons: morph the map between the user's guess, the plain map, the real-data warp and the average.
for (const button of resultButtons) {
  button.addEventListener("click", () => {
    if (!areaView || !areaSource || button.disabled) return;
    const choice = button.dataset.resultView;
    hidePlaces(); // they reappear at their new spots once the morph has settled
    if (choice === "guess") areaView.showLevels(null, RESULT_TRANSITION_MS);
    else if (choice === "unwarped") areaView.showLevels(new Map(), RESULT_TRANSITION_MS);
    else if (choice === "real") areaView.showLevels(currentRealLevels(areaSource), RESULT_TRANSITION_MS);
    else if (choice === "perfect" && perfectViewLevels()) areaView.showLevels(perfectViewLevels(), RESULT_TRANSITION_MS);
    else if (choice === "average" && averageLevels) areaView.showLevels(playingMode.quiz ? new Map() : averageLevels, RESULT_TRANSITION_MS); // a quiz average only knows directions, so it is shown on the plain map
    else return;
    resultViewName = button.textContent!.trim().replace(/ \(\d+\)$/, "");
    resultChoice = choice as ResultChoice;
    refreshResultTooltips();
    syncSpreadColors();
    syncAreaSidebar();
    viewBadge.textContent = badgeText();
    for (const other of resultButtons) {
      other.classList.toggle("is-active", other === button);
      other.setAttribute("aria-pressed", String(other === button));
    }
  });
}
