// Scores a guess against the real data. Both sides are centred levels (level minus the area-weighted mean level), so
// only relative sizes count. Every area counts equally.
//
//   error    = mean |guess - real| over the areas, in levels, where the first `tolerance` levels of each miss are forgiven
//   baseline = the same error for an untouched map (all levels 0)
//   score    = 100 * (1 - error / baseline), floored at 0
//
// So leaving the map untouched scores 0 and a perfect guess 100, whatever the category: a category whose places are
// spread evenly (where doing nothing is already close) is not easier to score well in.

export interface GuessScore {
  score: number; // 0..100, rounded
  clicksOff: number; // mean absolute error in click levels
  rankCorrelation: number; // Spearman: did the guess order the areas like the real data (1 = same order)
  slope: number; // least-squares slope of guess on real: <1 flatter than reality, >1 more extreme
  worst: { id: string; diff: number } | null; // area with the largest error; diff = guess - real (in clicks)
}

// Ranks of the values (1 = smallest); ties get the mean of their ranks.
function ranks(values: number[]): number[] {
  const order = values.map((v, i) => [v, i] as const).sort((a, b) => a[0] - b[0]);
  const out = new Array<number>(values.length);
  for (let i = 0; i < order.length; ) {
    let j = i;
    while (j + 1 < order.length && order[j + 1][0] === order[i][0]) j++;
    for (let k = i; k <= j; k++) out[order[k][1]] = (i + j) / 2 + 1;
    i = j + 1;
  }
  return out;
}

// Pearson correlation; 0 when either side has no variation.
function correlation(xs: number[], ys: number[]): number {
  const mx = xs.reduce((a, b) => a + b, 0) / xs.length;
  const my = ys.reduce((a, b) => a + b, 0) / ys.length;
  let sxy = 0;
  let sxx = 0;
  let syy = 0;
  xs.forEach((x, i) => {
    sxy += (x - mx) * (ys[i] - my);
    sxx += (x - mx) ** 2;
    syy += (ys[i] - my) ** 2;
  });
  return sxx === 0 || syy === 0 ? 0 : sxy / Math.sqrt(sxx * syy);
}

// Scores the guess's centred levels against the real centred levels (same area ids). Null without data.
// `tolerance` (levels, default none) is the part of each area's miss that is forgiven: with coarse clicks even the
// nearest click is off by up to half a click, and that should not cost points.
export function scoreGuess(guess: Map<string, number>, real: Map<string, number>, tolerance = 0): GuessScore | null {
  const ids = [...real.keys()].filter((id) => guess.has(id));
  if (ids.length === 0) return null;
  const g = ids.map((id) => guess.get(id)!);
  const r = ids.map((id) => real.get(id)!);

  const clicksOff = g.reduce((sum, v, i) => sum + Math.abs(v - r[i]), 0) / ids.length;
  const slack = (miss: number) => Math.max(0, Math.abs(miss) - tolerance);
  const error = g.reduce((sum, v, i) => sum + slack(v - r[i]), 0) / ids.length;
  const baseline = r.reduce((sum, v) => sum + slack(v), 0) / ids.length;
  const score = baseline === 0 ? 0 : Math.max(0, Math.round(100 * (1 - error / baseline)));

  const mr = r.reduce((a, b) => a + b, 0) / r.length;
  const mg = g.reduce((a, b) => a + b, 0) / g.length;
  const srr = r.reduce((sum, v) => sum + (v - mr) ** 2, 0);
  const slope = srr === 0 ? 0 : r.reduce((sum, v, i) => sum + (v - mr) * (g[i] - mg), 0) / srr;

  let worst: GuessScore["worst"] = null;
  ids.forEach((id, i) => {
    const diff = g[i] - r[i];
    if (!worst || Math.abs(diff) > Math.abs(worst.diff)) worst = { id, diff };
  });

  return { score, clicksOff, rankCorrelation: correlation(ranks(g), ranks(r)), slope, worst };
}
