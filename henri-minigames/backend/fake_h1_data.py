"""Mock data for game 1: location guesses by the fake users (fakeuser001 ...), so every key location has ~15 guesses.

Only locations with fewer guesses get new ones, and every fake user guesses a location at most once. The fake users
are shared with fake_g3_data.py; missing ones are created with the same name / sid scheme.

    python fake_h1_data.py            # top every location up to ~15 guesses (can be run again after new locations)
    python fake_h1_data.py --target 20
    python fake_h1_data.py --delete   # remove all h1 guesses of fake users (the users themselves stay)

The guesses scatter around the true location in a random direction. The typical error grows with the distance from
the Altes Rathaus (people know the centre better), every location gets a shared bias (the crowd misplaces it in the
same direction), and a few answers are wild outliers.
"""
import argparse
import math
import os
import random
import sqlite3
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "test.db")
PREFIX = "fakeuser"
SEED = 20261014
CENTRE = (49.89171302611717, 10.887004318679825)  # Altes Rathaus
M_PER_DEG_LAT = 111_200
M_PER_DEG_LNG = 111_200 * math.cos(math.radians(CENTRE[0]))


def dist_m(lat: float, lng: float, lat2: float, lng2: float) -> float:
    """Flat-earth distance in metres (fine at city scale)."""
    return math.hypot((lat - lat2) * M_PER_DEG_LAT, (lng - lng2) * M_PER_DEG_LNG)


def offset(lat: float, lng: float, metres: float, angle: float) -> tuple[float, float]:
    """Moves a point `metres` in direction `angle` (radians, 0 = east)."""
    return lat + metres * math.sin(angle) / M_PER_DEG_LAT, lng + metres * math.cos(angle) / M_PER_DEG_LNG


def fake_guess(rng: random.Random, lat: float, lng: float, bias: tuple[float, float]) -> tuple[float, float]:
    """One plausible guess for a location: shared crowd bias plus a personal, log-normal sized error."""
    lat, lng = offset(lat, lng, *bias)
    median = 120 + 0.3 * dist_m(lat, lng, *CENTRE)  # ~120 m in the centre, more for outer locations
    error = rng.lognormvariate(math.log(median), 0.6)
    if rng.random() < 0.06:  # wild outlier: confused it with somewhere else
        error = rng.uniform(1000, 2500)
    return offset(lat, lng, error, rng.uniform(0, 2 * math.pi))


def fake_user_ids(con: sqlite3.Connection, needed: int) -> list[int]:
    """Ids of at least `needed` fake users, creating fakeuserNNN (as in fake_g3_data.py) when there are too few."""
    rows = con.execute("SELECT user_id, username FROM users WHERE username LIKE ? ORDER BY username", (PREFIX + "%",)).fetchall()
    ids = [r[0] for r in rows]
    taken = {r[1] for r in rows}
    i = 0
    while len(ids) < needed:
        i += 1
        name = f"{PREFIX}{i:03d}"
        if name not in taken:
            cur = con.execute(
                "INSERT INTO users (sid, username, created_at) VALUES (?,?,?)",
                (f"fake-sid-{i:03d}", name, datetime.now().isoformat()),
            )
            ids.append(cur.lastrowid)
    return ids


def create(target: int) -> None:
    """Adds fake guesses to every location with fewer than ~`target` guesses."""
    rng = random.Random(SEED)
    con = sqlite3.connect(DB_PATH)
    now = datetime.now()
    added = 0
    with con:
        user_ids = fake_user_ids(con, target + 1)
        locations = con.execute(
            """
            SELECT kl.loc_id, kl.name, kl.lat, kl.lng, COUNT(hg.guess_id)
            FROM key_locations kl
            LEFT JOIN h1_guesses hg ON hg.location_id = kl.loc_id
            GROUP BY kl.loc_id
            """
        ).fetchall()
        for loc_id, name, lat, lng, count in locations:
            missing = target + rng.randint(-1, 1) - count
            if missing <= 0:
                continue
            already = {r[0] for r in con.execute("SELECT user_id FROM h1_guesses WHERE location_id = ?", (loc_id,))}
            guessers = rng.sample([u for u in user_ids if u not in already], missing)
            bias = (rng.uniform(0, 150), rng.uniform(0, 2 * math.pi))
            for user_id in guessers:
                g_lat, g_lng = fake_guess(rng, lat, lng, bias)
                created = now - timedelta(minutes=rng.randint(0, 6 * 24 * 60))
                con.execute(
                    "INSERT INTO h1_guesses (user_id,location_id,lat,lng,created_at) VALUES (?,?,?,?,?)",
                    (user_id, loc_id, g_lat, g_lng, created.isoformat()),
                )
            added += missing
            print(f"{name}: {count} -> {count + missing}")
    print(f"added {added} guesses")


def delete() -> None:
    """Removes every h1 guess made by a fake user; real guesses and the users stay."""
    con = sqlite3.connect(DB_PATH)
    with con:
        n = con.execute(
            "DELETE FROM h1_guesses WHERE user_id IN (SELECT user_id FROM users WHERE username LIKE ?)", (PREFIX + "%",)
        ).rowcount
    print(f"deleted {n} guesses")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", type=int, default=15, help="guesses per location to aim for (default 15)")
    parser.add_argument("--delete", action="store_true", help="remove all fake h1 guesses instead of creating them")
    args = parser.parse_args()
    delete() if args.delete else create(args.target)
