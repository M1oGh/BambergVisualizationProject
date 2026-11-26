// Difficulty modes of a round: how far and how coarsely the player may resize the areas, and the best possible
// answer within those limits (the "perfect" map, which also is what the score is measured against).
//
// All levels are in the same unit as the rest of the game (density multiplier STEP^level), so maps of different
// modes are drawn on the same scale; only the set of levels the player can reach differs.

export type GameMode = "hard" | "basic" | "easier";

export interface ModeRules {
  id: GameMode;
  label: string;
  blurb: string; // one line in the difficulty menu
  hint: string; // instructions while resizing
  minLevel: number; // lowest level an area can reach
  maxLevel: number; // highest level an area can reach
  levelsPerClick: number; // levels one click moves an area by
  scoreTolerance: number; // levels of error per area that the score forgives (the click grid is coarse, see scoreGuess)
  quiz: boolean; // one final choice per area; the area then jumps to its real size and flashes red when the choice was wrong
}

import { MAX_LEVEL } from "./areaCartogramView.js";

export const MODES: Record<GameMode, ModeRules> = {
  easier: {
    id: "easier",
    label: "Easier",
    blurb: "A quiz: for each area choose enlarge, shrink or keep. Wrong answers flash red, and every decided area jumps to its real size.",
    hint: "Pick Enlarge, Shrink or Keep, then click an area: one final choice per area. If it was wrong the area flashes red, and either way it jumps to its real size. Keep is right when an area holds roughly as many places as you would expect from its size.",
    minLevel: -2,
    maxLevel: 2,
    levelsPerClick: 2,
    scoreTolerance: 0,
    quiz: true,
  },
  basic: {
    id: "basic",
    label: "Basic",
    blurb: "Only grow the busy areas, up to 4 clicks: the more places the more clicks. Quiet ones stay as they are.",
    hint: "Click an area to grow it, the more places it holds the more clicks. Areas with few places can stay as they are. Shrink only takes a click back.",
    minLevel: 0,
    maxLevel: MAX_LEVEL,
    levelsPerClick: MAX_LEVEL / 4, // 4 clicks reach the same 7 levels as before, in bigger steps
    scoreTolerance: 0,
    quiz: false,
  },
  hard: {
    id: "hard",
    label: "Hard",
    blurb: "Enlarge and shrink the areas freely, up to 4 clicks either way.",
    hint: "Click an area to change its size until the proportions feel right.",
    minLevel: -MAX_LEVEL,
    maxLevel: MAX_LEVEL,
    levelsPerClick: MAX_LEVEL / 4, // 4 clicks reach the same +-7 levels as before, in bigger steps
    scoreTolerance: MAX_LEVEL / 8, // half a click: nearest click to the real size counts as exact
    quiz: false,
  },
};

export const MODE_ORDER: GameMode[] = ["easier", "basic", "hard"]; // easiest first, as shown in the menu

// The best map a player can draw in a mode, from the centred levels of the real data (see realCenteredLevels in
// main.ts). Hard allows any size, so its perfect map is the real data itself. Easier snaps each area to the nearest
// of "shrunk once", "untouched" and "enlarged once", so an area within half a click of the average is left alone.
// Basic can only grow, so the quietest areas sit at level 0 and the others are rounded to whole clicks above them; when
// the real range is wider than the levels allow, the busiest areas keep their lead and the quietest ones are flattened.
export function perfectLevels(real: Map<string, number>, rules: ModeRules): Map<string, number> {
  const clamp = (v: number) => Math.max(rules.minLevel, Math.min(rules.maxLevel, v));
  if (rules.id === "hard") return new Map(real);
  const values = [...real.values()];
  const shift = rules.id === "basic" ? Math.max(Math.min(...values), Math.max(...values) - rules.maxLevel) : 0;
  return new Map([...real].map(([id, level]) => [id, clamp(Math.round((level - shift) / rules.levelsPerClick) * rules.levelsPerClick)]));
}
