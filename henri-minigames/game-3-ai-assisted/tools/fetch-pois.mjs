// Downloads a snapshot of all POIs the game uses from Overpass and writes it to data/pois.json, so the game never
// has to query Overpass at play time. Run with `npm run fetch-pois` (builds first, since it reuses dist/categories.js).

import { writeFile, mkdir } from "node:fs/promises";
import { CATEGORIES, GRID_AMENITIES, POI_BBOX, overpassQuery, keepPlace, placeKind, categorySignature } from "../dist/categories.js";

// Public Overpass instances, tried in turn: the main one is often overloaded.
const OVERPASS_URLS = [
  "https://overpass-api.de/api/interpreter",
  "https://overpass.kumi.systems/api/interpreter",
  "https://overpass.private.coffee/api/interpreter",
];
const OUT_DIR = new URL("../data/", import.meta.url);
const [south, west, north, east] = POI_BBOX;

// Runs one Overpass query, moving on to the next instance after each failure (two rounds over all of them).
// Returns the raw elements.
async function overpass(query, attempt = 0) {
  const url = OVERPASS_URLS[attempt % OVERPASS_URLS.length];
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "User-Agent": "bamberg-minigames-game3/1.0 (student project; POI snapshot)" }, // Overpass rejects anonymous clients with 406
      body: new URLSearchParams({ data: query }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return (await res.json()).elements;
  } catch (err) {
    if (attempt + 1 >= 2 * OVERPASS_URLS.length) throw err;
    console.warn(`  ${new URL(url).host} failed (${err.message}), trying the next instance in 5s…`);
    await new Promise((resolve) => setTimeout(resolve, 5000));
    return overpass(query, attempt + 1);
  }
}

// Reduces a raw element to [lat, lng, tags]: a node's own position or the centre of a way/relation. Null if neither.
function toPoint(el) {
  const lat = el.lat ?? el.center?.lat;
  const lng = el.lon ?? el.center?.lon;
  return lat === undefined || lng === undefined ? null : { lat: round(lat), lng: round(lng), tags: el.tags ?? {} };
}

// Rounds a coordinate to 6 decimals (~10 cm), plenty for the game and keeps the file small.
function round(x) {
  return Math.round(x * 1e6) / 1e6;
}

// Fetches one category's places, filtered and reduced to what the game shows (position, name, kind).
async function fetchCategory(category) {
  const elements = await overpass(overpassQuery(category, south, west, north, east));
  return elements
    .map(toPoint)
    .filter((p) => p && keepPlace(category, p.tags))
    .map((p) => ({ lat: p.lat, lng: p.lng, name: p.tags.name ?? "", kind: placeKind(category, p.tags) }));
}

// Fetches the dots of the hex grid view: the grid amenities with their amenity value.
async function fetchGrid() {
  const query = `[out:json][timeout:25];(nwr["amenity"~"^(${GRID_AMENITIES.join("|")})$"](${south},${west},${north},${east}););out center;`;
  const elements = await overpass(query);
  return elements
    .map(toPoint)
    .filter((p) => p)
    .map((p) => ({ lat: p.lat, lng: p.lng, name: p.tags.name ?? "", amenity: p.tags.amenity }));
}

// Serialises a list with one entry per line, so a refreshed snapshot shows up as a readable diff.
function lines(items, indent) {
  return items.length === 0 ? "[]" : `[\n${items.map((item) => indent + JSON.stringify(item)).join(",\n")}\n${indent.slice(2)}]`;
}

const categories = [];
for (const category of CATEGORIES) {
  console.log(`Fetching ${category.label}…`);
  const places = await fetchCategory(category);
  console.log(`  ${places.length} places`);
  categories.push(
    `    ${JSON.stringify(category.id)}: {\n` +
      `      "signature": ${JSON.stringify(categorySignature(category))},\n` +
      `      "places": ${lines(places, "        ")}\n    }`
  );
}
console.log("Fetching grid amenities…");
const grid = await fetchGrid();
console.log(`  ${grid.length} places`);

const json =
  "{\n" +
  `  "fetchedAt": ${JSON.stringify(new Date().toISOString())},\n` +
  `  "source": "© OpenStreetMap contributors, ODbL (https://www.openstreetmap.org/copyright), via Overpass API",\n` +
  `  "bbox": ${JSON.stringify(POI_BBOX)},\n` +
  `  "categories": {\n${categories.join(",\n")}\n  },\n` +
  `  "grid": ${lines(grid, "    ")}\n` +
  "}\n";

await mkdir(OUT_DIR, { recursive: true });
await writeFile(new URL("pois.json", OUT_DIR), json);
console.log(`Wrote data/pois.json (${(json.length / 1024).toFixed(0)} KB)`);
