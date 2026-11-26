import { FASTAPI_LINK } from "./config.js";
const fastapi_link = FASTAPI_LINK;
// Saves one finished attempt (and its per-unit levels) to the backend; resolves to the new submission id.
export async function postG3Submission(submission) {
    const res = await fetch(fastapi_link + "/g3_submissions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(submission),
    });
    if (!res.ok)
        throw new Error(`postG3Submission failed: ${res.status}`);
    return (await res.json()).submission_id;
}
// Distribution (mean, trimmed mean, median, quartiles, robust SD, raw values) of the centered level per unit over all
// comparable submissions of one category and difficulty mode (every user, every attempt).
export async function getG3Average(viewType, step, datasetSha256, category, tags, mode, levelsPerClick) {
    const query = new URLSearchParams({ view_type: viewType, step: String(step), category, tags: tags.join(","), mode, levels_per_click: String(levelsPerClick) });
    if (datasetSha256)
        query.set("dataset_sha256", datasetSha256);
    const res = await fetch(fastapi_link + "/g3_average?" + query.toString());
    if (!res.ok)
        throw new Error(`getG3Average failed: ${res.status}`);
    return res.json();
}
export async function getUserBySid(sid) {
    const res = await fetch(fastapi_link + "/users/by-sid/" + sid);
    if (!res.ok)
        throw new Error(`getUserBySid failed: ${res.status}`);
    return res.json();
}
