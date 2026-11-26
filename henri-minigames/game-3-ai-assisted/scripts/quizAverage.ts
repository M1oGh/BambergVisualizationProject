// Average view of a quiz round (Easier): every player picked one of three options per area (shrink, keep or enlarge),
// so instead of a mean and a spread each area is a small vote: how many players chose each option, which one won, and
// how clearly it won.
import { G3AreaStats } from "./api.js";
import { SPREAD_CLASSES } from "./areaCartogramView.js";

export const MIN_VOTES = 4; // fewer guesses than this give no meaningful agreement (same limit as the box plot's quartiles)

export interface VoteOption {
  level: number;
  label: string;
  count: number;
  share: number;
}

export interface Vote {
  n: number;
  options: VoteOption[]; // shrink, keep, enlarge
  winner: VoteOption;
  agreement: number; // share of the players who chose the winner; pure guessing would give about 1/3
}

// Tallies the votes of one area. `levelsPerClick` is the level an enlarge or shrink moves by; `answer` the right level,
// which breaks ties (then the option nearest to "keep"). Null when nobody voted.
export function tallyVotes(stats: G3AreaStats | undefined, levelsPerClick: number, answer: number): Vote | null {
  if (!stats) return null;
  const choices: [number, string][] = [[-levelsPerClick, "Shrink"], [0, "Keep"], [levelsPerClick, "Enlarge"]];
  const counts = choices.map(([level]) => stats.level_counts?.[String(level)] ?? 0);
  const n = counts.reduce((a, b) => a + b, 0);
  if (n === 0) return null;
  const options = choices.map(([level, label], i): VoteOption => ({ level, label, count: counts[i], share: counts[i] / n }));
  const winner = [...options].sort((a, b) => b.count - a.count || Math.abs(a.level - answer) - Math.abs(b.level - answer) || Math.abs(a.level) - Math.abs(b.level))[0];
  return { n, options, winner, agreement: winner.share };
}

// Agreement class (the same four labels as the spread of the other modes) of a winning share. With three
// options the limits sit higher than for a spread: 80% and up, 60%, 45%, below that no option has a real majority.
export function voteClass(agreement: number): (typeof SPREAD_CLASSES)[number] {
  return agreement >= 0.8 ? SPREAD_CLASSES[0] : agreement >= 0.6 ? SPREAD_CLASSES[1] : agreement >= 0.45 ? SPREAD_CLASSES[2] : SPREAD_CLASSES[3];
}
