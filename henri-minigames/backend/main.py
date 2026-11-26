import json
import statistics
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from fastapi import HTTPException
import os
import shutil

import g3_modes  # game 3 dataset id (line-ending independent hash of city_areas.geojson)
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test.db")
# Bundled guesses of earlier players (tracked in git). test.db is the local, untracked working copy.
SEED_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed.db")


def ensure_database():
    """Puts the bundled guesses in place, however the backend is started: copies seed.db to test.db when there is
    none, and replaces a test.db that holds nothing (no locations, no guesses of either game, e.g. one the backend
    created before the seed existed). The replaced file is kept as test-empty-<time>.db; a test.db with any guesses
    is never touched."""
    if not os.path.exists(SEED_PATH):
        return
    if os.path.exists(DB_PATH):
        conn = sqlite3.connect(DB_PATH)
        try:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            has_data = any(
                t in tables and conn.execute(f"SELECT EXISTS (SELECT 1 FROM {t})").fetchone()[0]
                for t in ("key_locations", "h1_guesses", "g3_submissions")
            )
        finally:
            conn.close()
        if has_data:
            return
        backup = os.path.join(os.path.dirname(DB_PATH), f"test-empty-{datetime.now():%Y%m%d-%H%M%S-%f}.db")
        os.replace(DB_PATH, backup)
        print(f"test.db held no locations or guesses; moved it to {os.path.basename(backup)} and loaded seed.db")
    else:
        print("No test.db yet; loaded the bundled guesses from seed.db")
    shutil.copyfile(SEED_PATH, DB_PATH)

# Deployment-specific origins — edit before shipping (must match game_origin
# in simple_hub.py and the hub's own address).
GAME_ORIGIN = "http://127.0.0.1:5500"
GAME3_ORIGIN = "http://127.0.0.1:8124"
HUB_ORIGIN = "http://localhost:8501"

@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_database()
    conn = get_conn()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS poc (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sid TEXT NOT NULL,
            source TEXT NOT NULL,
            ts TEXT NOT NULL
        )
        """
    )
    # created_at as text but use format: datetime YYYY-MM-DD HH:MM:SS, local time BER
    conn.execute( 
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            sid TEXT NOT NULL UNIQUE,
            username TEXT UNIQUE,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS key_locations (
            loc_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            category TEXT,
            lat REAL NOT NULL,
            lng REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS h1_guesses (
            guess_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            location_id INTEGER NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id),
            FOREIGN KEY(location_id) REFERENCES key_locations(loc_id)
        )
        """
    )
    # game 3: one row per finished attempt, plus one row per area/cell with the level the user set.
    # params is JSON with everything needed to recreate the warp (cartogram constants, view/domain, dataset hash).
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS g3_submissions (
            submission_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            view_type TEXT NOT NULL,
            category TEXT,
            params TEXT NOT NULL,
            n_clicks INTEGER,
            duration_ms INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS g3_submission_units (
            submission_id INTEGER NOT NULL,
            unit_id TEXT NOT NULL,
            level INTEGER NOT NULL,
            scale REAL NOT NULL,
            level_centered REAL,
            PRIMARY KEY (submission_id, unit_id),
            FOREIGN KEY(submission_id) REFERENCES g3_submissions(submission_id)
        )
        """
    )
    # category was added after the table first shipped; older rows keep NULL (they were bar/pub/restaurant guesses
    # made before categories existed, so they are not counted for any category)
    submission_columns = [row["name"] for row in conn.execute("PRAGMA table_info(g3_submissions)")]
    if "category" not in submission_columns:
        conn.execute("ALTER TABLE g3_submissions ADD COLUMN category TEXT")
    # level_centered was added after the table first shipped; add it to databases created before that
    unit_columns = [row["name"] for row in conn.execute("PRAGMA table_info(g3_submission_units)")]
    if "level_centered" not in unit_columns:
        conn.execute("ALTER TABLE g3_submission_units ADD COLUMN level_centered REAL")
    # Submissions saved before categories existed have no tag set in their params. They were guesses about
    # bars, pubs and restaurants, so say exactly that (their category stays NULL: it matches no category menu entry).
    legacy = conn.execute("SELECT submission_id, params FROM g3_submissions WHERE category IS NULL").fetchall()
    for row in legacy:
        params = json.loads(row["params"])
        if "tags" not in params:
            params["tags"] = LEGACY_TAGS
            conn.execute("UPDATE g3_submissions SET params = ? WHERE submission_id = ?", (json.dumps(params), row["submission_id"]))
    # Guesses saved from a CRLF checkout carry the hash of that CRLF file as dataset id; the game now hashes the file
    # with Unix line endings, so move them to that id (otherwise /g3_average finds none of them on other machines).
    if os.path.exists(g3_modes.GEOJSON_PATH):
        conn.execute(
            "UPDATE g3_submissions SET params = json_set(params, '$.dataset_sha256', ?) "
            "WHERE json_extract(params, '$.dataset_sha256') = ?",
            (g3_modes.dataset_sha256(), g3_modes.dataset_sha256_crlf()),
        )
    conn.commit()
    conn.close()
    yield


app = FastAPI(lifespan=lifespan)

# dev origins: game (Live Server) and hub (Streamlit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[GAME_ORIGIN, GAME3_ORIGIN, HUB_ORIGIN],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


class PingBody(BaseModel):
    sid: str
    source: str


@app.post("/ping")
def ping(body: PingBody):
    ts = datetime.now(timezone.utc).isoformat()
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO poc (sid, source, ts) VALUES (?, ?, ?)",
        (body.sid, body.source, ts),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM poc WHERE id = ?", (cur.lastrowid,)).fetchone()
    conn.close()
    return dict(row)


@app.get("/visits/{sid}")
def get_visits(sid: str):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM poc WHERE sid = ? ORDER BY ts", (sid,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


class UserBody(BaseModel):
    sid: str
    username: str

@app.post("/users")
def postUser(user : UserBody):
    now = datetime.now().isoformat()
    con = get_conn()
    try:
        con.execute(
            "INSERT INTO users (sid,username,created_at) VALUES (?,?,?)",
            (user.sid,user.username, now)
        )
        con.commit()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="sid or username already exists")
    finally:
        con.close()
   
    return {"inserted" : 1}

@app.get("/users")
def getUsers():
    con = get_conn()
    try:
        rows = con.execute(
            "SELECT * FROM users"
        ).fetchall()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error getting users")
    finally:
        con.close()
    return [dict(row) for row in rows]

@app.get("/users/by-sid/{sid}")
def getUserBySid(sid: str):
    con = get_conn()
    try:
        row = con.execute(
            "SELECT * FROM users WHERE sid = ?", (sid,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="user not found")
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error getting user ")
    finally:
        con.close()
    return dict(row)

@app.get("/users/by-name/{username}")
def getUserByName(username: str):
    con = get_conn()
    try:
        row = con.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="user not found")
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error getting user ")
    finally:
        con.close()
    return dict(row)

class LocationBody(BaseModel):
    name: str
    category: str
    lat: float
    lng: float 

@app.post("/key_locations")
def postKeyLocation(loc : LocationBody):
    con = get_conn()
    try:
        con.execute(
            "INSERT INTO key_locations (name,category,lat,lng) VALUES (?,?,?,?)",
            (loc.name, loc.category, loc.lat, loc.lng)
        )
        con.commit()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error inserting new Location")
    finally:
        con.close()
    return {"inserted" : 1}

@app.get("/key_locations")
def getKeyLocations():
    con = get_conn()
    try:
        rows = con.execute(
            "SELECT * FROM key_locations"
        ).fetchall()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error getting Locations")
    finally:
        con.close()
    return [dict(row) for row in rows]


@app.get("/key_locations/count")
def getKeyLocationsCount(n : int):
    con = get_conn()
    try:
        rows = con.execute(
            """
            SELECT kl.*, COUNT(hg.guess_id) as guess_count
            FROM key_locations kl
            LEFT JOIN h1_guesses hg ON hg.location_id = kl.loc_id
            GROUP BY kl.loc_id
            ORDER BY guess_count ASC, RANDOM()
            LIMIT ?
            """, (n,)
        ).fetchall()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error getting Locations")
    finally:
        con.close()
    return [dict(row) for row in rows]

class UserGuessBody(BaseModel):
    user_id: int
    location_id: int
    lat: float
    lng: float

@app.post("/h1_guesses")
def postUserGuesses(guess_list : list[UserGuessBody]):
    now = datetime.now().isoformat()
    con = get_conn()
    try:
        con.executemany(
            "INSERT INTO h1_guesses (user_id,location_id,lat,lng,created_at) VALUES (?,?,?,?,?)",
            [(gs.user_id,gs.location_id,gs.lat,gs.lng,now) for gs in guess_list]
        )
        con.commit()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error inserting User Guess")
    finally:
        con.close()
    return {"inserted" : len(guess_list)}

@app.get("/h1_guesses")
def getH1Guesses():
    con = get_conn()
    try:
        rows = con.execute(
            "SELECT * FROM h1_guesses"
        ).fetchall()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error getting h1_guesses")
    finally:
        con.close()
    return [dict(row) for row in rows]

@app.get("/h1_guesses/by-location/{location_id}")
def getH1GuessesByLocation(location_id: int):
    """All guesses for one key location, from every user."""
    con = get_conn()
    try:
        rows = con.execute(
            "SELECT * FROM h1_guesses WHERE location_id = ?", (location_id,)
        ).fetchall()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error getting h1_guesses for location")
    finally:
        con.close()
    return [dict(row) for row in rows]



class G3UnitBody(BaseModel):
    unit_id: str
    level: float  # a whole number of clicks times the mode's levels per click, so not always an integer
    scale: float
    level_centered: float  # level minus the area-weighted mean level, computed by the client

class G3SubmissionBody(BaseModel):
    user_id: int
    view_type: str
    category: str | None = None
    params: dict
    n_clicks: int | None = None
    duration_ms: int | None = None
    units: list[G3UnitBody]

G3_VIEW_TYPES = ("areas", "hex")
G3_MODES = ("hard", "basic", "easier")  # difficulty modes; guesses of different modes are never averaged together
LEGACY_TAGS = ["bar", "pub", "restaurant"]  # what the game counted before categories existed

@app.post("/g3_submissions")
def postG3Submission(sub: G3SubmissionBody):
    if sub.view_type not in G3_VIEW_TYPES:
        raise HTTPException(status_code=422, detail="unknown view_type")
    if not sub.units:
        raise HTTPException(status_code=422, detail="no units")
    now = datetime.now().isoformat()
    con = get_conn()
    con.execute("PRAGMA foreign_keys = ON")  # SQLite ignores FKs by default; reject unknown user_ids here
    try:
        # both inserts commit together, so a submission never exists without its units
        cursor = con.execute(
            "INSERT INTO g3_submissions (user_id,view_type,category,params,n_clicks,duration_ms,created_at) VALUES (?,?,?,?,?,?,?)",
            (sub.user_id, sub.view_type, sub.category, json.dumps(sub.params), sub.n_clicks, sub.duration_ms, now)
        )
        submission_id = cursor.lastrowid
        con.executemany(
            "INSERT INTO g3_submission_units (submission_id,unit_id,level,scale,level_centered) VALUES (?,?,?,?,?)",
            [(submission_id, u.unit_id, u.level, u.scale, u.level_centered) for u in sub.units]
        )
        con.commit()
    except sqlite3.Error:
        con.rollback()
        raise HTTPException(status_code=409, detail="error inserting submission")
    finally:
        con.close()
    return {"submission_id": submission_id, "inserted": len(sub.units)}

G3_MIN_FOR_QUARTILES = 4  # fewer guesses than this give no meaningful quartiles / IQR
G3_TRIM = 0.10  # share of the guesses dropped at each end for the trimmed mean
IQR_TO_SD = 1.349  # IQR of a normal distribution in standard deviations, so IQR / 1.349 is a robust SD

def g3_unit_stats(values: list[float]) -> dict:
    """Summary of one unit's centered levels over all guesses: mean, 10% trimmed mean, median, quartiles (linear
    interpolation between ranks) and robust SD = IQR / 1.349. Quartiles and robust SD need 4+ guesses (else None).
    The sorted raw values are included so the client can draw a full box plot."""
    data = sorted(values)
    n = len(data)
    cut = int(n * G3_TRIM)  # 0 below 10 guesses, i.e. then the trimmed mean is the plain mean
    trimmed = data[cut:n - cut]
    quartiles = statistics.quantiles(data, n=4, method="inclusive") if n >= G3_MIN_FOR_QUARTILES else None
    return {
        "n": n,
        "mean_level_centered": statistics.fmean(data),
        "trimmed_mean_level_centered": statistics.fmean(trimmed),
        "median_level_centered": statistics.median(data),
        "q1_level_centered": quartiles[0] if quartiles else None,
        "q3_level_centered": quartiles[2] if quartiles else None,
        "robust_sd_level_centered": (quartiles[2] - quartiles[0]) / IQR_TO_SD if quartiles else None,
        "values": data,
    }

@app.get("/g3_average")
def getG3Average(view_type: str, step: float, dataset_sha256: str | None = None, category: str | None = None, tags: str | None = None, mode: str = "hard", levels_per_click: float = 1.0):
    """Distribution of the centered level per unit over ALL comparable submissions (every user, every attempt): mean,
    10% trimmed mean, median, quartiles, robust SD (IQR / 1.349) and the sorted raw values (see g3_unit_stats).
    Comparable = same view_type, same level step and, when given, same dataset hash, category and tag set
    (`tags` is comma separated; a category whose tags were edited later is a different question) and same difficulty
    mode (guesses saved before modes existed were all made in "hard") and same click size in levels (guesses saved
    before `levels_per_click` was stored all used 1), since coarser clicks make a different task."""
    if view_type not in G3_VIEW_TYPES:
        raise HTTPException(status_code=422, detail="unknown view_type")
    if mode not in G3_MODES:
        raise HTTPException(status_code=422, detail="unknown mode")
    wanted_tags = sorted(t for t in tags.split(",") if t) if tags else None
    con = get_conn()
    try:
        candidates = con.execute(
            """
            SELECT DISTINCT s.submission_id AS submission_id, s.params AS params
            FROM g3_submissions s JOIN g3_submission_units u ON u.submission_id = s.submission_id
            WHERE s.view_type = ?
              AND json_extract(s.params, '$.step') = ?
              AND (? IS NULL OR json_extract(s.params, '$.dataset_sha256') = ?)
              AND (? IS NULL OR s.category = ?)
              AND COALESCE(json_extract(s.params, '$.mode'), 'hard') = ?
              AND COALESCE(json_extract(s.params, '$.levels_per_click'), 1) = ?
              AND u.level_centered IS NOT NULL
            """,
            (view_type, step, dataset_sha256, dataset_sha256, category, category, mode, levels_per_click)
        ).fetchall()
        ids = [
            c["submission_id"] for c in candidates
            if wanted_tags is None or sorted(json.loads(c["params"]).get("tags", [])) == wanted_tags
        ]
        rows = []
        if ids:
            marks = ",".join("?" * len(ids))
            rows = con.execute(
                f"""
                SELECT unit_id, level, level_centered
                FROM g3_submission_units
                WHERE submission_id IN ({marks}) AND level_centered IS NOT NULL
                """,
                ids
            ).fetchall()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error computing average")
    finally:
        con.close()
    by_unit: dict[str, list[float]] = {}
    counts: dict[str, dict[str, int]] = {}  # per unit: how many guesses chose each raw level (the votes of a quiz round)
    for r in rows:
        by_unit.setdefault(r["unit_id"], []).append(r["level_centered"])
        unit_counts = counts.setdefault(r["unit_id"], {})
        unit_counts[str(r["level"])] = unit_counts.get(str(r["level"]), 0) + 1
    units = [{"unit_id": unit_id, **g3_unit_stats(values), "level_counts": counts[unit_id]} for unit_id, values in by_unit.items()]
    return {"n_submissions": len(ids), "units": units}

@app.get("/g3_submissions/{submission_id}")
def getG3Submission(submission_id: int):
    con = get_conn()
    try:
        sub = con.execute(
            "SELECT * FROM g3_submissions WHERE submission_id = ?", (submission_id,)
        ).fetchone()
        if sub is None:
            raise HTTPException(status_code=404, detail="submission not found")
        units = con.execute(
            "SELECT unit_id, level, scale, level_centered FROM g3_submission_units WHERE submission_id = ?", (submission_id,)
        ).fetchall()
    except sqlite3.Error:
        raise HTTPException(status_code=409, detail="error getting submission")
    finally:
        con.close()
    result = dict(sub)
    result["params"] = json.loads(result["params"])
    result["units"] = [dict(u) for u in units]
    return result


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    return JSONResponse(status_code=500, content={"detail": "internal error not specified!"})
