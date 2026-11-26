"""Shared SQLite results store for Bamberg minigames."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BACKEND_DIR / "schema.sql"
DB_PATH = BACKEND_DIR / "data" / "minigames.db"

_RESULT_EXTRAS = (
    ("template_id", "TEXT"),
    ("player_alias", "TEXT"),
    ("session_id", "TEXT"),
    ("duration_s", "INTEGER"),
)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_db(db_path: Path = DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(results)")}
        for name, spec in _RESULT_EXTRAS:
            if name not in cols:
                conn.execute(f"ALTER TABLE results ADD COLUMN {name} {spec}")
        conn.commit()


def save_result(
    *,
    game_id: str,
    won: bool,
    difficulty: str | None = None,
    lives_left: int | None = None,
    cleared: int | None = None,
    safe_total: int | None = None,
    joker_used: bool = False,
    template_id: str | None = None,
    player_alias: str | None = None,
    session_id: str | None = None,
    duration_s: int | None = None,
    events: list[dict] | None = None,
    db_path: Path = DB_PATH,
) -> int:
    init_db(db_path)
    created_at = _now()
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO results (
              game_id, won, difficulty, lives_left, cleared, safe_total, joker_used,
              created_at, template_id, player_alias, session_id, duration_s
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                game_id,
                int(bool(won)),
                difficulty,
                lives_left,
                cleared,
                safe_total,
                int(bool(joker_used)),
                created_at,
                template_id,
                player_alias,
                session_id,
                duration_s,
            ),
        )
        result_id = int(cur.lastrowid)
        for ev in events or []:
            conn.execute(
                """
                INSERT INTO events (result_id, building_id, action, click_index, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    result_id,
                    int(ev["building_id"]),
                    str(ev["action"]),
                    ev.get("click_index"),
                    ev.get("created_at") or created_at,
                ),
            )
        conn.commit()
    return result_id


def fetch_results(game_id: str = "monument_sweeper", db_path: Path = DB_PATH) -> list[dict]:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM results WHERE game_id = ? ORDER BY created_at",
            (game_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_events(result_ids: list[int], db_path: Path = DB_PATH) -> list[dict]:
    if not result_ids:
        return []
    init_db(db_path)
    q = ",".join("?" * len(result_ids))
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            f"SELECT * FROM events WHERE result_id IN ({q}) ORDER BY click_index",
            result_ids,
        ).fetchall()
        return [dict(r) for r in rows]
