// The amenity categories a round of the area game can be played on: their OSM tags, how they are
// described to the user, and a minimal line icon each.

export interface Category {
  id: string; // stable key, saved with every submission
  label: string;
  examples: string; // short human-readable list for the menu and hints
  noun: string; // what the places are called in running text ("Bamberg has 212 places to go out")
  tags: string[]; // OSM tags: "bar" means amenity=bar, anything else is written key=value
  exclude?: string[]; // key=value tags whose places are dropped even though they match `tags`
  needsName?: string[]; // places with one of these tags only count when they have a name
  icon: string; // inline SVG, stroked with currentColor
}

// Shared SVG wrapper: 24x24 line icons shown at exactly 24px with 2px strokes and whole-number coordinates, so the
// strokes land on whole pixels and stay sharp. They inherit the text colour of their button.
const svg = (paths: string) =>
  `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;

export const CATEGORIES: Category[] = [
  {
    id: "going_out",
    label: "Going Out",
    examples: "bars, pubs, nightclubs, music venues",
    noun: "places to go out",
    tags: ["bar", "pub", "nightclub", "music_venue"],
    // cocktail glass
    icon: svg('<path d="M4 4h16l-8 9z"/><path d="M12 13v8M8 21h8"/><path d="M16 2l-3 5"/>'),
  },
  {
    id: "eating_out",
    label: "Eating Out",
    examples: "beer gardens, restaurants, cafes, fast food",
    noun: "places to eat out",
    tags: ["biergarten", "restaurant", "cafe", "fast_food"],
    // plate with fork and knife
    icon: svg(
      '<circle cx="12" cy="12" r="3.5"/><path d="M3 3v5a2 2 0 0 0 4 0V3"/><path d="M5 10v11"/><path d="M21 21V3c-2.5 1.5-4 4-4 8h4"/>'
    ),
  },
  {
    id: "arts_culture",
    label: "Arts and Culture",
    examples: "theatres, cinemas, museums, galleries",
    noun: "arts and culture venues",
    tags: ["arts_centre", "planetarium", "theatre", "tourism=museum", "tourism=gallery", "cinema"],
    // comedy and tragedy masks
    icon: svg(
      '<path d="M3 3h9v7a4.5 4.5 0 0 1-9 0z"/><path d="M6 7h1M9 7h1"/><path d="M6 10c1 1.5 3 1.5 4 0"/>' +
        '<path d="M12 11h9v7a4.5 4.5 0 0 1-9 0z"/><path d="M15 15h1M18 15h1"/><path d="M15 20c1-1.5 3-1.5 4 0"/>'
    ),
  },
  {
    id: "tourism",
    label: "Tourism",
    examples: "attractions, viewpoints, historic buildings, monuments, memorials and artworks",
    noun: "sights",
    // Stolpersteine (144 of them) and unnamed plaques, figurines and the like would otherwise make up most of the
    // category, and they are not what players picture as sights.
    exclude: ["memorial=stolperstein"],
    needsName: ["historic=memorial", "tourism=artwork"],
    tags: [
      "tourism=attraction",
      "tourism=viewpoint",
      "tourism=artwork",
      "historic=building",
      "historic=castle",
      "historic=church",
      "historic=memorial",
      "historic=monument",
    ],
    // camera
    icon: svg('<path d="M3 8h4l2-3h6l2 3h4v12H3z"/><circle cx="12" cy="14" r="4"/>'),
  },
  {
    id: "shopping",
    label: "Shopping",
    examples: "bakeries, supermarkets, convenience and department stores",
    noun: "shops",
    tags: ["shop=bakery", "shop=convenience", "shop=supermarket", "shop=wholesale", "shop=general", "shop=department_store"],
    // shopping basket
    icon: svg('<path d="M7 10l5-7 5 7"/><path d="M3 10h18l-2 11H5z"/><path d="M9 14v4M12 14v4M15 14v4"/>'),
  },
];

// Splits a category tag into key and value: "bar" is amenity=bar, anything else is written key=value.
function splitTag(tag: string): [string, string] {
  return tag.includes("=") ? (tag.split("=") as [string, string]) : ["amenity", tag];
}

// Whether a place fetched for the category counts: not excluded, and named if its tags demand a name.
export function keepPlace(category: Category, tags: Record<string, string>): boolean {
  const has = (tag: string) => {
    const [key, value] = splitTag(tag);
    return tags[key] === value;
  };
  if (category.exclude?.some(has)) return false;
  if (!tags.name && category.needsName?.some(has)) return false;
  return true;
}

// Everything that defines which places a category counts: its tags plus its filters ("-" excluded, "named:" needs a
// name). Saved with every guess and used to match guesses for the average, so changing the filters starts a new
// set of comparable guesses, just like changing the tags does. Also keys the local cache.
export function categorySignature(category: Category): string[] {
  return [...category.tags, ...(category.exclude ?? []).map((t) => `-${t}`), ...(category.needsName ?? []).map((t) => `named:${t}`)];
}

// Readable kind of a place, from the first of the category's tags it carries ("fast_food" -> "Fast food").
export function placeKind(category: Category, tags: Record<string, string>): string {
  for (const tag of category.tags) {
    const [key, value] = splitTag(tag);
    if (tags[key] === value) return value.charAt(0).toUpperCase() + value.slice(1).replace(/_/g, " ");
  }
  return category.label;
}

// Box the POI snapshot covers, as [south, west, north, east]: the whole city_areas.geojson extent (the grid only
// uses the central part), so area counts are complete.
export const POI_BBOX: [number, number, number, number] = [49.86, 10.84, 49.935, 10.95];

// Amenities shown as dots on the hex grid view.
export const GRID_AMENITIES = ["bar", "pub", "restaurant"];

// Builds the Overpass query for a category inside a bounding box. Tags without "=" are amenity values; the rest
// are grouped per key so each key needs a single regex. nwr = nodes, ways and relations, with centre points for outlines.
export function overpassQuery(category: Category, south: number, west: number, north: number, east: number): string {
  const valuesByKey = new Map<string, string[]>();
  for (const tag of category.tags) {
    const [key, value] = splitTag(tag);
    valuesByKey.set(key, [...(valuesByKey.get(key) ?? []), value]);
  }
  const selectors = [...valuesByKey].map(([key, values]) => `nwr["${key}"~"^(${values.join("|")})$"](${south},${west},${north},${east});`);
  return `[out:json][timeout:25];(${selectors.join("")});out center;`;
}
