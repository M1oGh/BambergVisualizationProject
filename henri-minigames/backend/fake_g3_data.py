"""Mock data for game 3: fake users (fakeuser001 ...) and their area guesses for every category and difficulty mode.

Everything created here is tied to the user name prefix `fakeuser`, so it can be removed again with one command:

    python fake_g3_data.py            # 25 fake users, one guess per user, category and mode (refuses if fake game 3
                                      # guesses exist)
    python fake_g3_data.py --users 40 # a different number of users
    python fake_g3_data.py --delete   # remove the fake users' game 3 submissions (users and game 1 guesses stay)

The settings (modes, click size, category signatures) come from g3_modes.py and the game's categories.ts, so the
guesses are comparable with what the game saves now. Regenerate (--delete, then create) after changing them.

The guesses are not uniform noise: every area gets a latent "true" size level that falls with the distance from the
Innenstadt (differently steep per category), plus land-use and category specific bonuses (e.g. the castle hill for
tourism, the industrial estate for shopping, airfield / cemetery / canal / harbour / forest low everywhere). Each user
then distorts it with a personal exaggeration, a bias and noise; a few users are low effort, two per category are
contrarian or random, and a few single answers are wild outliers. Every mode gets its own draw, snapped onto that
mode's click grid.
"""
import argparse
import hashlib
import json
import math
import os
import random
import sqlite3
from datetime import datetime, timedelta

from shapely.geometry import shape

from fake_h1_data import fake_user_ids
from g3_modes import GEOJSON_PATH, MAX_LEVEL, MODES, STEP, centred, clicks_for, load_category_signatures, mode_params, snap_to_mode

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "test.db")
PREFIX = "fakeuser"
SEED = 20261010
INNENSTADT_ID = "2"

# Per category: how steeply the POI count falls with the distance from the Innenstadt (km), and ln-unit bonuses per
# area id (ids as in city_areas.geojson).
CATEGORY_MODEL = {
    "going_out": {"decay_km": 0.9, "bonus": {"4": 0.4, "17": 0.3, "18": 0.3, "8": 0.2}},
    "eating_out": {"decay_km": 1.4, "bonus": {"18": 0.3, "6": 0.2, "17": 0.2}},
    "arts_culture": {"decay_km": 0.7, "bonus": {"12": 0.8, "13": 0.6, "9": 0.2}},
    "tourism": {"decay_km": 1.0, "bonus": {"12": 1.2, "13": 1.4, "6": 0.8, "9": 0.3}},
    "shopping": {"decay_km": 2.0, "bonus": {"25": 1.5, "24": 0.4, "14": 0.4, "4": 0.3}},
}
# Areas with little to no venues whatever the category: Bruderwald, Kanal, Friedhof, Hafen, Volkspark, Flugplatz.
DEAD_ZONES = {"10": -1.5, "15": -1.8, "19": -1.8, "20": -1.2, "23": -1.2, "28": -2.0}
COMPRESSION = 0.55  # people squeeze the true differences: a factor-of-e count difference shows up as this many e-folds


def load_areas() -> list[dict]:
    """Reads the areas: id, name, polygon area (km2, flat frame) and distance (km) from the Innenstadt centroid."""
    data = json.load(open(GEOJSON_PATH, encoding="utf-8"))
    cos_lat = math.cos(math.radians(49.89))
    areas = []
    for feature in data["features"]:
        poly = shape(feature["geometry"])
        areas.append({
            "id": str(feature["properties"]["id"]),
            "name": feature["properties"]["name"],
            "area_km2": poly.area * (111.2 * cos_lat) * 111.2,
            "centroid": (poly.centroid.x * 111.2 * cos_lat, poly.centroid.y * 111.2),
        })
    inn = next(a for a in areas if a["id"] == INNENSTADT_ID)["centroid"]
    for a in areas:
        a["dist_km"] = math.hypot(a["centroid"][0] - inn[0], a["centroid"][1] - inn[1])
    return areas


def true_levels(areas: list[dict], category: str) -> dict[str, float]:
    """The latent 'true' level of every area for one category, centred on the area-weighted mean level.
    ln(count) ~ -distance / decay + 0.3 ln(area) + bonuses, then converted to click levels and compressed."""
    model = CATEGORY_MODEL[category]
    ln_count = {
        a["id"]: -a["dist_km"] / model["decay_km"] + 0.3 * math.log(a["area_km2"])
        + model["bonus"].get(a["id"], 0.0) + DEAD_ZONES.get(a["id"], 0.0)
        for a in areas
    }
    total_area = sum(a["area_km2"] for a in areas)
    mean = sum(ln_count[a["id"]] * a["area_km2"] for a in areas) / total_area
    return {i: (v - mean) / math.log(STEP) * COMPRESSION for i, v in ln_count.items()}


def clamp_level(x: float) -> float:
    """Keeps a free level within the game's limits (snap_to_mode rounds it to the mode's clicks afterwards)."""
    return max(-MAX_LEVEL, min(MAX_LEVEL, x))


def make_user_traits(rng: random.Random, n: int) -> list[dict]:
    """Personal style of every fake user: exaggeration, bias, noise level, and whether they put in little effort."""
    low_effort = set(rng.sample(range(n), max(1, round(n * 0.12))))
    return [{
        "exaggeration": rng.lognormvariate(0, 0.25),
        "bias": rng.gauss(0, 0.25),
        "noise": rng.uniform(0.7, 1.5),
        "low_effort": i in low_effort,
    } for i in range(n)]


def guess_levels(rng: random.Random, truth: dict[str, float], traits: dict, role: str) -> dict[str, float]:
    """One user's free (not yet snapped) levels for all areas. role: 'normal', 'contrarian' (roughly inverted) or
    'random' (uniform)."""
    levels = {}
    for area_id, true in truth.items():
        if role == "random":
            levels[area_id] = float(rng.randint(-5, 5))
        elif role == "contrarian":
            levels[area_id] = clamp_level(-0.7 * true + rng.gauss(0, 1.5))
        elif traits["low_effort"]:
            levels[area_id] = clamp_level(0.35 * true + rng.gauss(0, 0.6))
        else:
            value = traits["exaggeration"] * true + traits["bias"] + rng.gauss(0, traits["noise"])
            if rng.random() < 0.04:  # a single wild answer
                value += rng.choice([-1, 1]) * rng.uniform(3, 5)
            levels[area_id] = clamp_level(value)
    return levels


def create(n_users: int) -> None:
    """Creates one submission per fake user, category and mode directly in the database (fake users are reused, or
    created as in fake_h1_data.py)."""
    rng = random.Random(SEED)
    areas = load_areas()
    sizes = {a["id"]: a["area_km2"] for a in areas}
    categories = load_category_signatures()
    assert set(categories) == set(CATEGORY_MODEL), (sorted(categories), sorted(CATEGORY_MODEL))
    dataset_hash = hashlib.sha256(open(GEOJSON_PATH, "rb").read()).hexdigest()  # the browser hashes the same bytes
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    existing = con.execute(
        "SELECT COUNT(*) FROM g3_submissions WHERE user_id IN (SELECT user_id FROM users WHERE username LIKE ?)",
        (PREFIX + "%",),
    ).fetchone()[0]
    if existing:
        raise SystemExit("fake game 3 guesses already exist; run with --delete first")
    traits = make_user_traits(rng, n_users)
    now = datetime.now()
    created_n = 0
    with con:
        user_ids = fake_user_ids(con, n_users)[:n_users]
        for category, signature in categories.items():
            truth = true_levels(areas, category)
            odd = rng.sample(range(n_users), 2)  # one contrarian and one random guesser per category
            for mode in MODES:
                for i, user_id in enumerate(user_ids):
                    role = "contrarian" if i == odd[0] else "random" if i == odd[1] else "normal"
                    levels = snap_to_mode(guess_levels(rng, truth, traits[i], role), mode)
                    if len(set(levels.values())) == 1:
                        continue  # the game does not save an attempt where every area ends on the same level
                    level_centered = centred(levels, sizes)
                    created = now - timedelta(minutes=rng.randint(0, 6 * 24 * 60))
                    params = {
                        "dataset": "city_areas.geojson", "dataset_sha256": dataset_hash, "category": category,
                        "tags": signature, **mode_params(mode), "step": STEP, "max_level": MAX_LEVEL, "mock": True,
                    }
                    cur = con.execute(
                        "INSERT INTO g3_submissions (user_id,view_type,category,params,n_clicks,duration_ms,created_at) VALUES (?,?,?,?,?,?,?)",
                        (user_id, "areas", category, json.dumps(params), clicks_for(levels, mode) + rng.randint(0, 6),
                         rng.randint(60_000, 300_000), created.isoformat()),
                    )
                    con.executemany(
                        "INSERT INTO g3_submission_units (submission_id,unit_id,level,scale,level_centered) VALUES (?,?,?,?,?)",
                        [(cur.lastrowid, u, levels[u], STEP ** levels[u], level_centered[u]) for u in levels],
                    )
                    created_n += 1
    print(f"created {created_n} submissions for {n_users} users ({len(categories)} categories x {len(MODES)} modes)")


def delete() -> None:
    """Removes the fake users' game 3 submissions and units; the users, their game 1 guesses and real data stay."""
    con = sqlite3.connect(DB_PATH)
    like = PREFIX + "%"
    with con:
        subs = "SELECT submission_id FROM g3_submissions WHERE user_id IN (SELECT user_id FROM users WHERE username LIKE ?)"
        units = con.execute(f"DELETE FROM g3_submission_units WHERE submission_id IN ({subs})", (like,)).rowcount
        subs_n = con.execute(
            "DELETE FROM g3_submissions WHERE user_id IN (SELECT user_id FROM users WHERE username LIKE ?)", (like,)
        ).rowcount
    print(f"deleted {subs_n} submissions, {units} unit rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--users", type=int, default=25, help="number of fake users (default 25)")
    parser.add_argument("--delete", action="store_true", help="remove the fake game 3 submissions instead of creating them")
    args = parser.parse_args()
    delete() if args.delete else create(args.users)
