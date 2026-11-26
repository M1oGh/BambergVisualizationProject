"""Brings real (non-fake) game 3 submissions up to the game's current settings, so /g3_average finds them again, and
copies every one into the two other difficulty modes so each mode has the same crowd to compare against.

    python migrate_g3_modes.py            # migrate and copy (safe to run again: done work is skipped)
    python migrate_g3_modes.py --dry-run  # only report what would change
    python migrate_g3_modes.py --db seed.db  # the same for another database file in this folder

First, for every submission (fake ones too):
- Dataset id: guesses saved from a Windows checkout with CRLF line endings carry the hash of that CRLF file; it is
  replaced by the line-ending independent id the game uses now (g3_modes.dataset_sha256).

Then, per real submission (fake ones come from fake_g3_data.py instead):
- Old click size: submissions saved before Basic/Hard used 1.75 levels per click (or before modes existed at all,
  which were Hard) are snapped onto today's click grid. The original levels are kept in params["migrated"].
- Old category signature: the tag list is replaced by the current one (e.g. Tourism gained its filters); the old list
  is kept in params["tags_before"].
- Other modes (only submissions saved before COPY_BEFORE): one copy per missing mode, made from the centred levels
  exactly like the game derives a mode's perfect map (g3_modes.snap_to_mode). Copies carry params["derived_from"] = source submission id.
Submissions where every area has the same level carry no information (the game no longer saves them) and are skipped.
"""
import argparse
import json
import os
import sqlite3
from datetime import date

from g3_modes import (MODES, STEP, centred, clicks_for, dataset_sha256, dataset_sha256_crlf, load_area_sizes,
                      load_category_signatures, mode_params, snap_to_mode)
from fake_g3_data import DB_PATH, HERE, PREFIX

# Only submissions saved before this date are copied into other modes: the copies were a one-off to fill the modes
# with the early guesses, later plays should only count in the mode they were played in.
COPY_BEFORE = "2026-11-16"


def write_units(con: sqlite3.Connection, submission_id: int, levels: dict[str, float], sizes: dict[str, float]) -> None:
    """Replaces a submission's unit rows with `levels` (scale and centred level recomputed)."""
    lc = centred(levels, sizes)
    con.execute("DELETE FROM g3_submission_units WHERE submission_id = ?", (submission_id,))
    con.executemany(
        "INSERT INTO g3_submission_units (submission_id,unit_id,level,scale,level_centered) VALUES (?,?,?,?,?)",
        [(submission_id, u, levels[u], STEP ** levels[u], lc[u]) for u in levels],
    )


def migrate(dry_run: bool, db_path: str = DB_PATH) -> None:
    """Runs the migration and the copies in one transaction and prints a summary."""
    sizes = load_area_sizes()
    signatures = load_category_signatures()
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    stats = {"dataset id": 0, "click size": 0, "tags": 0, "copies": 0, "skipped (untouched)": 0}
    with con:
        # line-ending independent dataset id for every submission (also the fake ones and earlier copies)
        stats["dataset id"] = con.execute(
            "UPDATE g3_submissions SET params = json_set(params, '$.dataset_sha256', ?) "
            "WHERE json_extract(params, '$.dataset_sha256') = ?",
            (dataset_sha256(), dataset_sha256_crlf()),
        ).rowcount
        sources = con.execute(
            """
            SELECT s.* FROM g3_submissions s JOIN users u ON u.user_id = s.user_id
            WHERE (u.username IS NULL OR u.username NOT LIKE ?) AND json_extract(s.params, '$.derived_from') IS NULL
            ORDER BY s.submission_id
            """,
            (PREFIX + "%",),
        ).fetchall()
        for sub in sources:
            sid = sub["submission_id"]
            params = json.loads(sub["params"])
            units = con.execute("SELECT unit_id, level FROM g3_submission_units WHERE submission_id = ?", (sid,)).fetchall()
            raw = {r["unit_id"]: r["level"] for r in units}
            if len(set(raw.values())) <= 1:
                stats["skipped (untouched)"] += 1
                continue
            # free values to derive from: the levels as the player originally set them
            original = params.get("migrated", {}).get("original_levels", raw)
            mode = params.get("mode") or "hard"  # guesses from before modes existed were all Hard
            changed = False
            if params.get("mode") is None or params.get("levels_per_click", 1) != MODES[mode]["levels_per_click"]:
                params["migrated"] = {
                    "from_levels_per_click": params.get("levels_per_click", 1),
                    "original_levels": raw,
                    "on": date.today().isoformat(),
                }
                params.update(mode_params(mode))
                if not dry_run:
                    write_units(con, sid, snap_to_mode(raw, mode), sizes)
                stats["click size"] += 1
                changed = True
            signature = signatures.get(sub["category"])
            if signature is not None and sorted(params.get("tags", [])) != sorted(signature):
                params["tags_before"] = params.get("tags")
                params["tags"] = signature
                stats["tags"] += 1
                changed = True
            if changed and not dry_run:
                con.execute("UPDATE g3_submissions SET params = ? WHERE submission_id = ?", (json.dumps(params), sid))

            have = {
                r[0] for r in con.execute(
                    "SELECT json_extract(params, '$.mode') FROM g3_submissions WHERE json_extract(params, '$.derived_from') = ?", (sid,)
                )
            }
            if sub["created_at"] >= COPY_BEFORE:
                continue  # real plays from after the one-off copy stay in the mode they were played in
            values = centred(original, sizes)
            for target in MODES:
                if target == mode or target in have:
                    continue
                levels = snap_to_mode(values, target)
                if len(set(levels.values())) == 1:
                    continue  # too flat to show up in this mode's grid
                copy = {k: v for k, v in params.items() if k not in ("migrated", "tags_before")}
                copy.update(mode_params(target))
                copy["derived_from"] = sid
                stats["copies"] += 1
                if dry_run:
                    continue
                cur = con.execute(
                    "INSERT INTO g3_submissions (user_id,view_type,category,params,n_clicks,duration_ms,created_at) VALUES (?,?,?,?,?,?,?)",
                    (sub["user_id"], sub["view_type"], sub["category"], json.dumps(copy), clicks_for(levels, target),
                     sub["duration_ms"], sub["created_at"]),
                )
                write_units(con, cur.lastrowid, levels, sizes)
        if dry_run:
            con.rollback()
    print(("would change: " if dry_run else "changed: ") + ", ".join(f"{v} {k}" for k, v in stats.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="only report what would change")
    parser.add_argument("--db", default=DB_PATH, help="database file (default test.db; relative names are in this folder)")
    args = parser.parse_args()
    migrate(args.dry_run, os.path.join(HERE, args.db))
