// Bins POIs into grid cells and derives per-cell stats. Grid-shape agnostic: only
// uses GridSource.cellContaining, so it works for hex or custom cells alike.
import { GridSource } from "./gridTypes.js";

export interface CellStat {
  count: number; // POIs inside the cell
  percent: number; // share of the POIs in the counted (top-N) cells, rounded down
}

const KM_PER_DEGREE = 111.2; // rough, for converting the flat-frame degree areas below to km²

// Smoothed POI density of every cell, ranked from sparsest to densest. Density is (count + 0.5) / cell area in km²:
// the +0.5 keeps empty cells at a small positive value (so they can be given a finite size and ties between empty
// cells break by area) instead of collapsing to zero. Areas use a locally flat frame (lng scaled by cos lat).
function rankedDensities(
  points: [number, number][],
  source: GridSource
): { id: string; count: number; areaKm2: number; density: number }[] {
  const counts = new Map<string, number>();
  for (const [lat, lng] of points) {
    const id = source.cellContaining(lat, lng);
    if (id) counts.set(id, (counts.get(id) || 0) + 1);
  }
  const cosLat = Math.cos((source.cells[0].corners[0][0] * Math.PI) / 180);
  const areaKm2 = (corners: [number, number][]) =>
    (Math.abs(
      corners.reduce((sum, [lat1, lng1], i) => {
        const [lat2, lng2] = corners[(i + 1) % corners.length];
        return sum + lng1 * cosLat * lat2 - lng2 * cosLat * lat1;
      }, 0)
    ) /
      2) *
    KM_PER_DEGREE ** 2;
  return source.cells
    .map((cell) => {
      const count = counts.get(cell.id) || 0;
      const area = areaKm2(cell.corners);
      return { id: cell.id, count, areaKm2: area, density: (count + 0.5) / area };
    })
    .sort((a, b) => a.density - b.density);
}

// Picks the cell with the median POI density and returns it with its POI count.
// The median is used rather than the mean because a few dense cells (the old town) would drag a mean-density
// reference far above what is typical. With an even number of cells, the lower of the two middle cells is taken.
export function medianDensityCell(points: [number, number][], source: GridSource): { id: string; count: number } | null {
  if (source.cells.length === 0) return null;
  const ranked = rankedDensities(points, source);
  const { id, count } = ranked[Math.floor((ranked.length - 1) / 2)];
  return { id, count };
}

// The "real data" target level of every cell, based on each cell's SHARE of all POIs (so a category with 10 places
// and one with 300 give the same picture when the shares agree). The cell's target share of the map is a mix of its
// POI share and its original area share:
//     target share = (1 - w) * poiShare + w * areaShare
// i.e. its size changes by the factor  w + (1 - w) * (poiShare / areaShare)  relative to its starting size.
// w is the weight kept on the original area: it is also the smallest factor an empty cell can shrink to, so extreme
// shrinking is capped smoothly (the warp folds over if cells shrink much below ~20%). Returned as click levels
// (each a size factor of `step`), with growth clamped to maxLevel (the most the warp can do without folding).
export interface RealDataDetail {
  expected: number; // POIs this cell would hold if POIs were spread evenly by area
  ratio: number; // R = POI share / area share (observed / expected); 1 means exactly as many POIs as its size suggests
  factor: number; // size factor of the real-data warp (before the growth cap): w + (1 - w) * R
  areaShare: number; // the cell's original share of the map
  value: number; // count modes: the transformed count the cell is sized by (0 in blend mode)
  valueShare: number; // count modes: value / sum of all values, the target share of the map (0 in blend mode)
  floored: boolean; // count modes: the factor was lifted to the minimum factor
}

// How the real-data size factor is derived:
//  - "blend": mix of POI share and original area share, see above (areaWeight = w)
//  - "count": classic cartogram on the plain count, target area share ∝ a transform of max(count, emptyCount),
//    independent of the original area: log2(count + 1) for "log", sqrt(count) for "sqrt". Empty cells count as
//    `emptyCount` POIs so they keep a small positive size, and every factor is clamped to at least `minFactor`
//    (the warp folds if cells shrink much below ~20%).
export type RealScaling =
  | { kind: "blend"; areaWeight: number }
  | { kind: "count"; transform: "log" | "sqrt"; emptyCount: number; minFactor: number };

// Observed-versus-expected numbers behind the real-data warp, per cell (see realDataLevels for the formula).
export function realDataDetails(points: [number, number][], source: GridSource, scaling: RealScaling): Map<string, RealDataDetail> {
  const details = new Map<string, RealDataDetail>();
  if (source.cells.length === 0) return details;
  const ranked = rankedDensities(points, source);
  const totalCount = ranked.reduce((sum, r) => sum + r.count, 0);
  const totalArea = ranked.reduce((sum, r) => sum + r.areaKm2, 0);
  // count modes: the value each cell is sized by, and the sum of those over all cells
  const valueOf = (count: number) => {
    if (scaling.kind === "blend") return 0;
    const c = Math.max(count, scaling.emptyCount);
    return scaling.transform === "log" ? Math.log2(c + 1) : Math.sqrt(c);
  };
  const totalValue = ranked.reduce((sum, r) => sum + valueOf(r.count), 0);
  for (const r of ranked) {
    const areaShare = r.areaKm2 / totalArea;
    const ratio = totalCount === 0 ? 1 : r.count / totalCount / areaShare;
    const valueShare = scaling.kind === "count" ? valueOf(r.count) / totalValue : 0;
    const rawFactor = scaling.kind === "blend" ? scaling.areaWeight + (1 - scaling.areaWeight) * ratio : valueShare / areaShare;
    const factor = scaling.kind === "count" ? Math.max(scaling.minFactor, rawFactor) : rawFactor;
    details.set(r.id, {
      expected: totalCount * areaShare,
      ratio,
      factor,
      areaShare,
      value: valueOf(r.count),
      valueShare,
      floored: factor !== rawFactor,
    });
  }
  return details;
}

export function realDataLevels(
  points: [number, number][],
  source: GridSource,
  step: number,
  maxLevel: number,
  scaling: RealScaling
): Map<string, number> {
  const levels = new Map<string, number>();
  for (const [id, detail] of realDataDetails(points, source, scaling)) {
    levels.set(id, Math.min(maxLevel, Math.log(detail.factor) / Math.log(step)));
  }
  return levels;
}

export interface DensityStats {
  cells: Map<string, { count: number; areaKm2: number; density: number }>; // density = raw POIs per km²
  referenceId: string; // the median-density cell (level 0 of the real data)
  referenceDensity: number; // its smoothed density, POIs per km² — the anchor for turning relative levels into densities
}

// Real POI count, area and density of every cell, plus the reference cell used to anchor a user's relative sizes
// to an absolute density. Null when there are no cells.
export function densityStats(points: [number, number][], source: GridSource): DensityStats | null {
  if (source.cells.length === 0) return null;
  const ranked = rankedDensities(points, source);
  const reference = ranked[Math.floor((ranked.length - 1) / 2)];
  const cells = new Map(ranked.map((r) => [r.id, { count: r.count, areaKm2: r.areaKm2, density: r.count / r.areaKm2 }]));
  return { cells, referenceId: reference.id, referenceDensity: reference.density };
}

// One area as the results summary describes it: its share of all places and of the total area.
export interface AreaShare {
  id: string;
  poiShare: number;
  areaShare: number;
}

// The areas the results summary highlights: the hotspot (the area with the largest share of the POIs), the
// smaller-than-median area with the most POIs for its size, and the larger-than-median area with the
// fewest. Each is picked from the areas not already chosen; any of them can be null when no area fits.
export interface AreaContrasts {
  total: number; // places inside the areas
  hotspot: AreaShare | null;
  smallBusy: AreaShare | null;
  largeQuiet: AreaShare | null;
}

// Finds the areas for the results summary from the real counts and areas.
export function areaContrasts(stats: DensityStats): AreaContrasts {
  const entries = [...stats.cells];
  const total = entries.reduce((sum, [, c]) => sum + c.count, 0);
  const totalArea = entries.reduce((sum, [, c]) => sum + c.areaKm2, 0);
  const shares: AreaShare[] = entries.map(([id, c]) => ({ id, poiShare: total > 0 ? c.count / total : 0, areaShare: c.areaKm2 / totalArea }));
  if (total === 0) return { total, hotspot: null, smallBusy: null, largeQuiet: null };

  const sortedAreas = shares.map((s) => s.areaShare).sort((a, b) => a - b);
  const medianArea = sortedAreas[Math.floor((sortedAreas.length - 1) / 2)];
  const ratio = (s: AreaShare) => s.poiShare / s.areaShare;
  const used = new Set<string>();
  // best area by `score` among those passing `keep` and not yet used
  const pick = (keep: (s: AreaShare) => boolean, score: (s: AreaShare) => number) => {
    const best = shares.filter((s) => keep(s) && !used.has(s.id)).sort((a, b) => score(b) - score(a))[0] ?? null;
    if (best) used.add(best.id);
    return best;
  };

  const hotspot = pick(() => true, (s) => s.poiShare);
  const smallBusy = pick((s) => s.areaShare < medianArea && ratio(s) > 1, ratio);
  const largeQuiet = pick((s) => s.areaShare > medianArea && ratio(s) < 1, (s) => -ratio(s));
  return { total, hotspot, smallBusy, largeQuiet };
}

// Counts POIs per cell and keeps only the `topN` most populated cells. Percentages
// are relative to the total of those top-N cells; all other cells are ignored.
export function topCellStats(points: [number, number][], source: GridSource, topN: number): Map<string, CellStat> {
  const counts = new Map<string, number>();
  for (const [lat, lng] of points) {
    const id = source.cellContaining(lat, lng);
    if (id) counts.set(id, (counts.get(id) || 0) + 1);
  }

  const top = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, topN);
  const total = top.reduce((sum, [, count]) => sum + count, 0);

  const stats = new Map<string, CellStat>();
  for (const [id, count] of top) {
    stats.set(id, { count, percent: Math.floor((count / total) * 100) });
  }
  return stats;
}
