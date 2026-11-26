import { FASTAPI_LINK } from "./config.js";

const fastapi_link: string = FASTAPI_LINK;

export interface UserDB {
  user_id: number;
  sid: string;
  username: string;
  created_at: string;
}

export interface G3Unit {
  unit_id: string;
  level: number;
  scale: number;
  level_centered: number;
}

export interface G3Submission {
  user_id: number;
  view_type: "areas" | "hex";
  category: string | null;
  params: Record<string, unknown>;
  n_clicks: number;
  duration_ms: number;
  units: G3Unit[];
}

// Saves one finished attempt (and its per-unit levels) to the backend; resolves to the new submission id.
export async function postG3Submission(submission: G3Submission): Promise<number> {
  const res = await fetch(fastapi_link + "/g3_submissions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(submission),
  });
  if (!res.ok) throw new Error(`postG3Submission failed: ${res.status}`);
  return (await res.json()).submission_id;
}

// How the users' centered levels of one area are distributed. Quartiles and the robust SD (IQR / 1.349) are null with
// fewer than 4 guesses; `values` are all guesses, sorted.
export interface G3AreaStats {
  unit_id: string;
  n: number;
  mean_level_centered: number;
  trimmed_mean_level_centered: number; // 10% trimmed mean
  median_level_centered: number;
  q1_level_centered: number | null;
  q3_level_centered: number | null;
  robust_sd_level_centered: number | null;
  values: number[];
  level_counts: Record<string, number>; // guesses per raw level, e.g. {"-2": 3, "0": 5, "2": 9}; the votes of a quiz round
}

export interface G3Average {
  n_submissions: number;
  units: G3AreaStats[];
}

// Distribution (mean, trimmed mean, median, quartiles, robust SD, raw values) of the centered level per unit over all
// comparable submissions of one category and difficulty mode (every user, every attempt).
export async function getG3Average(
  viewType: string,
  step: number,
  datasetSha256: string | null,
  category: string,
  tags: string[],
  mode: string,
  levelsPerClick: number
): Promise<G3Average> {
  const query = new URLSearchParams({ view_type: viewType, step: String(step), category, tags: tags.join(","), mode, levels_per_click: String(levelsPerClick) });
  if (datasetSha256) query.set("dataset_sha256", datasetSha256);
  const res = await fetch(fastapi_link + "/g3_average?" + query.toString());
  if (!res.ok) throw new Error(`getG3Average failed: ${res.status}`);
  return res.json();
}

export async function getUserBySid(sid: string): Promise<UserDB> {
  const res = await fetch(fastapi_link + "/users/by-sid/" + sid);
  if (!res.ok) throw new Error(`getUserBySid failed: ${res.status}`);
  return res.json();
}
