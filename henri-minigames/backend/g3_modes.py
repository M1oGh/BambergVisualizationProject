"""Game 3 helpers shared by the data scripts (fake_g3_data.py, migrate_g3_modes.py): the difficulty modes as the game
defines them, snapping guesses onto a mode's click grid, the current category signatures and the area sizes.

Keep MODES in sync with game-3-ai-assisted/scripts/modes.ts and snap_to_mode with perfectLevels there.
"""
import hashlib
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
GAME3_DIR = os.path.join(HERE, "..", "game-3-ai-assisted")
GEOJSON_PATH = os.path.join(GAME3_DIR, "city_areas.geojson")
CATEGORIES_PATH = os.path.join(GAME3_DIR, "scripts", "categories.ts")

STEP = 1.4  # density multiplier per level, as in areaCartogramView.ts
MAX_LEVEL = 7
MODES = {
    "easier": {"min_level": -2, "max_level": 2, "levels_per_click": 2, "quiz": True},
    "basic": {"min_level": 0, "max_level": MAX_LEVEL, "levels_per_click": MAX_LEVEL / 4, "quiz": False},
    "hard": {"min_level": -MAX_LEVEL, "max_level": MAX_LEVEL, "levels_per_click": MAX_LEVEL / 4, "quiz": False},
}


def dataset_sha256() -> str:
    """The dataset id the game saves with every guess: SHA-256 of city_areas.geojson with Unix line endings, as
    loadAreaSource in main.ts computes it (so a CRLF checkout on Windows gives the same id as everywhere else)."""
    return hashlib.sha256(open(GEOJSON_PATH, "rb").read().replace(b"\r\n", b"\n")).hexdigest()


def dataset_sha256_crlf() -> str:
    """The id older guesses got from a CRLF checkout, before the game normalised line endings (see migrate_g3_modes)."""
    return hashlib.sha256(open(GEOJSON_PATH, "rb").read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()


def js_round(x: float) -> float:
    """Rounds half up like JavaScript's Math.round (Python's round() rounds half to even)."""
    return math.floor(x + 0.5)


def snap_to_mode(values: dict[str, float], mode: str) -> dict[str, float]:
    """Snaps free (centred) levels onto the levels a player can reach in `mode`, exactly like perfectLevels in
    modes.ts: hard and easier round to whole clicks around 0, basic first shifts so the lowest area sits at 0 (or the
    busiest at the top when the range is too wide)."""
    rules = MODES[mode]
    step = rules["levels_per_click"]
    shift = 0.0
    if mode == "basic":
        shift = max(min(values.values()), max(values.values()) - rules["max_level"])
    return {
        unit: max(rules["min_level"], min(rules["max_level"], js_round((v - shift) / step) * step)) + 0.0
        for unit, v in values.items()
    }


def centred(levels: dict[str, float], sizes: dict[str, float]) -> dict[str, float]:
    """Levels minus their area-weighted mean, as level_centered in areaCartogramView.getUnits."""
    total = sum(sizes[u] for u in levels)
    mean = sum(levels[u] * sizes[u] for u in levels) / total
    return {u: v - mean for u, v in levels.items()}


def mode_params(mode: str) -> dict:
    """The mode fields the game stores in a submission's params."""
    rules = MODES[mode]
    return {
        "mode": mode,
        "level_range": [rules["min_level"], rules["max_level"]],
        "levels_per_click": rules["levels_per_click"],
        "quiz": rules["quiz"],
    }


def clicks_for(levels: dict[str, float], mode: str) -> int:
    """Rough click count for a set of levels: one per decided area in the quiz, else one per click step."""
    if MODES[mode]["quiz"]:
        return len(levels)
    return round(sum(abs(v) for v in levels.values()) / MODES[mode]["levels_per_click"])


def load_category_signatures() -> dict[str, list[str]]:
    """Category id -> signature as categorySignature in categories.ts (tags, "-" excludes, "named:" tags), read from
    the game's source so the scripts always match what the game sends."""
    text = open(CATEGORIES_PATH, encoding="utf-8").read()
    blocks = re.split(r'\n\s*id:\s*"', text)[1:]

    def strings(block: str, field: str) -> list[str]:
        """The quoted strings of an array field in one category block (empty when the field is missing)."""
        m = re.search(field + r":\s*\[(.*?)\]", block, re.DOTALL)
        return re.findall(r'"([^"]+)"', m.group(1)) if m else []

    signatures = {}
    for block in blocks:
        cat_id = block.split('"', 1)[0]
        signatures[cat_id] = (
            strings(block, "tags")
            + ["-" + t for t in strings(block, "exclude")]
            + ["named:" + t for t in strings(block, "needsName")]
        )
    return signatures


def load_area_sizes() -> dict[str, float]:
    """Area id -> polygon size in a flat lat/lng frame; only the ratios matter (they weight the centring mean)."""
    data = json.load(open(GEOJSON_PATH, encoding="utf-8"))
    cos_lat = math.cos(math.radians(49.89))
    sizes = {}
    for feature in data["features"]:
        geom = feature["geometry"]
        polygons = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        total = 0.0
        for poly in polygons:
            for k, ring in enumerate(poly):
                a = abs(sum(x1 * cos_lat * y2 - x2 * cos_lat * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))) / 2
                total += a if k == 0 else -a  # holes count negative
        sizes[str(feature["properties"]["id"])] = total
    return sizes
