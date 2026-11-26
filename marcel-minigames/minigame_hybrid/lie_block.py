"""Block Lie: four sentences about one Bamberg block. One of them is false."""

from __future__ import annotations

import json
import random
from pathlib import Path

import folium
import pandas as pd
import streamlit as st
from pyproj import Transformer
from streamlit_folium import st_folium

from backend.scores import fetch_events, fetch_results, save_result

DATA = Path(__file__).resolve().parent.parent / "backend" / "Datasets"
# Bamberg, EPSG:3035. Same box as Rank It, plus a small margin.
BOX = (4_381_000, 4_389_000, 2_971_000, 2_982_000)
TO_WGS = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)
_PAD_M = 1_500
_WEST, _SOUTH = TO_WGS.transform(BOX[0] - _PAD_M, BOX[2] - _PAD_M)
_EAST, _NORTH = TO_WGS.transform(BOX[1] + _PAD_M, BOX[3] + _PAD_M)
GREEN, RED, ORANGE = "#1B8F4A", "#D7263D", "#E87722"
MUTED, NEUTRAL = "#5C6B80", "#D9D0C2"
TEXT, OUTLINE = "#1A1F2B", "#FAF6EF"
ESRI_SAT = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Imagery/MapServer/tile/{z}/{y}/{x}"
)
ESRI_ATTR = "Tiles &copy; Esri, Maxar, Earthstar Geographics, and the GIS User Community"

# Ten readable Bamberg quarters.
AREAS = (
    {"id": "CRS3035RES100mN2975800E4384800", "name": "Inselstadt"},
    {"id": "CRS3035RES100mN2976300E4384500", "name": "Theuerstadt"},
    {"id": "CRS3035RES100mN2975400E4386200", "name": "Gärtnerstadt"},
    {"id": "CRS3035RES100mN2976200E4387400", "name": "Bamberg-Ost"},
    {"id": "CRS3035RES100mN2977400E4385600", "name": "Bug"},
    {"id": "CRS3035RES100mN2973300E4384800", "name": "Bruckertshof"},
    {"id": "CRS3035RES100mN2973900E4384100", "name": "Gartenstadt"},
    {"id": "CRS3035RES100mN2976600E4386900", "name": "Gereuth"},
    {"id": "CRS3035RES100mN2976600E4383900", "name": "Hain"},
    {"id": "CRS3035RES100mN2976800E4382200", "name": "Gaustadt"},
)

HOUSE_COLS = ["FreiEFH", "EFH_DHH", "EFH_Reihenhaus", "Freist_ZFH", "ZFH_DHH", "ZFH_Reihenhaus"]
FLAT_COLS = ["MFH_3bis6Wohnungen", "MFH_7bis12Wohnungen", "MFH_13undmehrWohnungen"]
SMALL_COLS = ["1Raum", "2Raeume", "3Raeume"]
MID_COLS = ["4Raeume"]
BIG_COLS = ["5Raeume", "6Raeume", "7undmehrRaeume"]

SENTENCES = {
    "form": {
        "houses": "Most homes are detached or semi-detached houses.",
        "flats": "Most homes are in apartment buildings.",
    },
    "tenure": {
        "owners": "Most households own their home.",
        "renters": "Most households rent.",
    },
    "rooms": {
        "big": "Most homes have five rooms or more.",
        "small": "Most homes have three rooms or fewer.",
    },
    "space": {
        "wide": "People have at least 60 m² each.",
        "tight": "People have under 60 m² each.",
    },
}
OPPOSITE = {
    "houses": "flats",
    "flats": "houses",
    "owners": "renters",
    "renters": "owners",
    "big": "small",
    "small": "big",
    "wide": "tight",
    "tight": "wide",
}
CLUE_ROWS = {
    "form": (("Houses", "house_pct"), ("Apartment buildings", "flat_pct")),
    "tenure": (("Owners", "own_pct"),),
    "rooms": (("Homes with 1–3 rooms", "small_pct"), ("Homes with 5 or more rooms", "big_pct")),
}


def _num(series: pd.Series) -> pd.Series:
    cleaned = series.astype(str).str.replace(",", ".", regex=False).replace({"–": None, "-": None, "": None})
    return pd.to_numeric(cleaned, errors="coerce")


def _in_box(df: pd.DataFrame) -> pd.DataFrame:
    x0, x1, y0, y1 = BOX
    df = df.copy()
    df["x"] = pd.to_numeric(df["x_mp_100m"], errors="coerce")
    df["y"] = pd.to_numeric(df["y_mp_100m"], errors="coerce")
    return df[df["x"].between(x0, x1) & df["y"].between(y0, y1)]


def _read(folder: str, filename: str, usecols: list[str]) -> pd.DataFrame:
    return _in_box(pd.read_csv(DATA / folder / filename, sep=";", usecols=usecols, dtype=str))


@st.cache_data(show_spinner="Loading Bamberg blocks…")
def load_cells():
    form = _read(
        "Wohnungen_nach_Gebaeudetyp_Groesse",
        "Zensus2022_Wohnung_Gebaeudetyp_Groesse_100m-Gitter.csv",
        ["GITTER_ID_100m", "x_mp_100m", "y_mp_100m", *HOUSE_COLS, *FLAT_COLS],
    )
    for col in HOUSE_COLS + FLAT_COLS:
        form[col] = _num(form[col])
    form["houses"] = form[HOUSE_COLS].sum(axis=1, min_count=1)
    form["flats"] = form[FLAT_COLS].sum(axis=1, min_count=1)
    covered = form["houses"] + form["flats"]
    clear_form = form["houses"].notna() & form["flats"].notna() & (covered >= 8)
    form = form[clear_form & ((form["houses"] / covered >= 0.65) | (form["flats"] / covered >= 0.65))].copy()
    form["form"] = "flats"
    form.loc[form["houses"] / covered.loc[form.index] >= 0.65, "form"] = "houses"

    own = _read(
        "Eigentuemerquote_in_Gitterzellen",
        "Zensus2022_Eigentuemerquote_100m-Gitter.csv",
        ["GITTER_ID_100m", "x_mp_100m", "y_mp_100m", "Eigentuemerquote"],
    )
    own["own"] = _num(own["Eigentuemerquote"])
    own = own[(own["own"] <= 40) | (own["own"] >= 60)].copy()
    own["tenure"] = "renters"
    own.loc[own["own"] >= 60, "tenure"] = "owners"

    rooms = _read(
        "Wohnungen_nach_Zahl_der_Raeume",
        "Zensus2022_Wohnungen_nach_Zahl_der_Raeume_100m-Gitter.csv",
        ["GITTER_ID_100m", "x_mp_100m", "y_mp_100m", *SMALL_COLS, *MID_COLS, *BIG_COLS],
    )
    for col in SMALL_COLS + MID_COLS + BIG_COLS:
        rooms[col] = _num(rooms[col])
    rooms["small"] = rooms[SMALL_COLS].sum(axis=1, min_count=1)
    rooms["mid"] = rooms[MID_COLS].sum(axis=1, min_count=1).fillna(0)
    rooms["big"] = rooms[BIG_COLS].sum(axis=1, min_count=1)
    total = rooms["small"] + rooms["mid"] + rooms["big"]
    clear_rooms = rooms["small"].notna() & rooms["big"].notna() & (total >= 8)
    rooms = rooms[clear_rooms & ((rooms["small"] / total >= 0.60) | (rooms["big"] / total >= 0.60))].copy()
    rooms["rooms"] = "small"
    rooms.loc[rooms["big"] / total.loc[rooms.index] >= 0.60, "rooms"] = "big"

    merged = form.merge(own[["GITTER_ID_100m", "tenure", "own"]], on="GITTER_ID_100m")
    merged = merged.merge(rooms[["GITTER_ID_100m", "rooms", "small", "mid", "big"]], on="GITTER_ID_100m")
    wanted = {area["id"]: area for area in AREAS}
    rent = _read(
        "Durchschnittliche_Nettokaltmiete_und_Anzahl_der_Wohnungen",
        "Zensus2022_Durchschn_Nettokaltmiete_Anzahl_der_Wohnungen_100m-Gitter.csv",
        ["GITTER_ID_100m", "x_mp_100m", "y_mp_100m", "durchschnMieteQM", "AnzahlWohnungen"],
    )
    rent["rent"] = _num(rent["durchschnMieteQM"])
    rent["rent_n"] = _num(rent["AnzahlWohnungen"])
    merged = merged.merge(rent[["GITTER_ID_100m", "rent", "rent_n"]], on="GITTER_ID_100m", how="left")
    space = _read(
        "Durchschnittliche_Wohnflaeche_je_Bewohner_in_Gitterzellen",
        "Zensus2022_Durchschn_Flaeche_je_Bewohner_100m-Gitter.csv",
        ["GITTER_ID_100m", "x_mp_100m", "y_mp_100m", "durchschnFlaechejeBew"],
    )
    space["space"] = _num(space["durchschnFlaechejeBew"])
    merged = merged.merge(space[["GITTER_ID_100m", "space"]], on="GITTER_ID_100m", how="left")
    merged = merged[merged["GITTER_ID_100m"].isin(wanted)]

    out = []
    for row in merged.itertuples(index=False):
        lon, lat = TO_WGS.transform(row.x, row.y)
        west, south = TO_WGS.transform(row.x - 50, row.y - 50)
        east, north = TO_WGS.transform(row.x + 50, row.y + 50)
        covered = row.houses + row.flats
        mid = 0 if pd.isna(row.mid) else row.mid
        all_rooms = row.small + mid + row.big
        out.append(
            {
                "id": row.GITTER_ID_100m,
                "name": wanted[row.GITTER_ID_100m]["name"],
                "rent_label": _rent_label(row.rent, row.rent_n),
                "space_label": _space_label(row.space),
                "x": int(row.x),
                "form": row.form,
                "tenure": row.tenure,
                "rooms": row.rooms,
                "space": "wide" if pd.notna(row.space) and row.space >= 60 else "tight",
                "house_pct": round(100 * row.houses / covered),
                "flat_pct": round(100 * row.flats / covered),
                "own_pct": round(row.own),
                "small_pct": round(100 * row.small / all_rooms),
                "big_pct": round(100 * row.big / all_rooms),
                "lat": lat,
                "lon": lon,
                "bounds": [[south, west], [north, east]],
            }
        )
    return out


def _rent_label(rent, n) -> str | None:
    """Euro amount only when enough homes were counted to trust it."""
    if pd.isna(rent) or pd.isna(n) or n < 20:
        return None
    return f"{rent:.2f} €/m²".replace(".", ",")


def _space_label(space) -> str | None:
    if pd.isna(space):
        return None
    return f"{space:.1f} m²".replace(".", ",")


def new_round(pool):
    templates = json.loads((Path(__file__).resolve().parent / "templates.json").read_text())
    previous = (st.session_state.get("lie_cell") or {}).get("id")
    choices = [item for item in templates if item["area_id"] != previous] or templates
    template = random.choice(choices)
    cell = dict(next(item for item in pool if item["id"] == template["area_id"]))
    for fact in template["facts"]:
        if fact["label"] == "Average rent":
            cell["rent_label"] = fact["value"]
        if fact["label"] == "Living space per person":
            cell["space_label"] = fact["value"]
    st.session_state.lie_clues = template["clues"]
    st.session_state.lie_cell = cell
    st.session_state.lie_claims = [dict(claim) for claim in template["claims"]]
    st.session_state.lie_pick = None
    st.session_state.lie_hidden = []
    st.session_state.lie_local = None
    st.session_state.lie_census = False
    st.session_state.lie_census_shown = False
    st.session_state.lie_cards_shown = False
    st.session_state.lie_local_shown = False
    st.session_state.lie_checked = False
    st.session_state.lie_saved = False
    st.session_state.lie_round = st.session_state.get("lie_round", 0) + 1


def build_map(cell, checked, solved):
    color = GREEN if solved else RED if checked else OUTLINE
    game_map = folium.Map(
        location=[cell["lat"], cell["lon"]],
        zoom_start=16,
        min_zoom=12,
        max_zoom=18,
        tiles=None,
        min_lat=_SOUTH,
        max_lat=_NORTH,
        min_lon=_WEST,
        max_lon=_EAST,
        max_bounds=True,
        max_bounds_viscosity=1.0,
    )
    # min_zoom on Map() only applies to the default tile layer, which we replace.
    game_map.options["min_zoom"] = 12
    game_map.options["max_zoom"] = 18
    folium.TileLayer(tiles=ESRI_SAT, attr=ESRI_ATTR, name="Satellite", control=False).add_to(game_map)
    folium.Rectangle(
        cell["bounds"],
        color=color,
        weight=3,
        fill=True,
        fill_color=color,
        fill_opacity=0.28 if checked else 0.08,
    ).add_to(game_map)
    return game_map


def save_once(cell, claims, pick):
    if st.session_state.get("lie_saved"):
        return
    lie_index = next(i for i, claim in enumerate(claims) if claim["is_lie"])
    events = [{"building_id": cell["x"], "action": claims[lie_index]["key"], "click_index": pick}]
    for i in st.session_state.get("lie_hidden") or []:
        events.append({"building_id": cell["x"], "action": "joker_5050", "click_index": i})
    if st.session_state.get("lie_census"):
        events.append({"building_id": cell["x"], "action": "joker_census", "click_index": None})
    if st.session_state.get("lie_local") is not None:
        events.append({"building_id": cell["x"], "action": "joker_local", "click_index": st.session_state.lie_local})
    save_result(
        game_id="block_lie",
        won=pick == lie_index,
        cleared=1 if pick == lie_index else 0,
        safe_total=4,
        joker_used=len(events) > 1,
        events=events,
    )
    st.session_state.lie_saved = True


def _card(text, color, label, note=""):
    ink = TEXT if color == NEUTRAL else color
    detail = f"<div style='color:{MUTED};font-size:0.85rem;margin-top:0.3rem'>{note}</div>" if note else ""
    st.markdown(
        f"<div class='lie-in' style='border:2px solid {color};border-radius:8px;padding:0.7rem 1rem;margin-bottom:0.45rem;background:#FAF6EF'>"
        f"<div class='mini-kicker' style='color:{ink}'>{label}</div>"
        f"<b style='color:{ink}'>{text}</b>{detail}</div>",
        unsafe_allow_html=True,
    )


def _result_card(claim, picked):
    if claim["is_lie"] and picked:
        _card(claim["text"], GREEN, "Your guess · correct", f"This was the lie. In truth: {claim['truth']}")
    elif claim["is_lie"]:
        _card(claim["text"], GREEN, "The lie", f"In truth: {claim['truth']}")
    elif picked:
        _card(claim["text"], RED, "Your guess · wrong", "This sentence is true.")
    else:
        _card(claim["text"], NEUTRAL, "True")


def _stat_rows(pairs, cell):
    return "".join(f"<div class='roof-stat'><span>{label}</span><b>{cell[key]}%</b></div>" for label, key in pairs)


def _facts(cell, revealed, clues, census=False, fresh=False):
    census_fresh = census and not revealed and not st.session_state.get("lie_census_shown")
    if census_fresh:
        st.session_state.lie_census_shown = True
    lines = ""
    if cell.get("rent_label"):
        lines += f"<div class='roof-stat'><span>Average rent</span><b>{cell['rent_label']}</b></div>"
    if cell.get("space_label"):
        lines += f"<div class='roof-stat'><span>Living space per person</span><b>{cell['space_label']}</b></div>"
    if revealed:
        rows = [pair for pairs in CLUE_ROWS.values() for pair in pairs]
        lines += "<div class='mini-kicker' style='margin-top:0.8rem'>Census</div>"
        lines += _stat_rows(rows, cell)
    else:
        lines += "<div class='mini-kicker' style='margin-top:0.8rem'>From the census</div>"
        for key in clues:
            lines += _stat_rows(CLUE_ROWS[key], cell)
        if census:
            missing = next(key for key in ("form", "tenure", "rooms") if key not in clues)
            lines += f"<div class='lie-fresh'>{_stat_rows(CLUE_ROWS[missing], cell)}</div>"
    st.markdown(
        """
        <style>
        @keyframes lie-fresh {
          0% { opacity: 0; transform: translateY(-8px); background: rgba(232,119,34,0.45); }
          35% { opacity: 1; transform: none; background: rgba(232,119,34,0.28); }
          100% { background: transparent; }
        }
        .lie-fresh {
          animation: lie-fresh 1.4s ease;
          border-radius: 6px;
          margin-top: 0.2rem;
          padding: 0.1rem 0.35rem;
        }
        </style>
        """
        f"<div class='zone-card{' lie-in' if fresh else ''}'><div class='mini-kicker'>This block</div>"
        f"<div class='zone-street'>{cell['name']}</div>{lines}</div>",
        unsafe_allow_html=True,
    )


def _toast(ok):
    if ok:
        style = "border:1px solid rgba(27,143,74,0.45);background:rgba(27,143,74,0.1);color:#1A1F2B"
        text = "Correct. You found the lie."
    else:
        style = "border:1px solid rgba(215,38,61,0.4);background:rgba(215,38,61,0.08);color:#1A1F2B"
        text = "Wrong. The green card is the lie."
    st.markdown(
        f"<div class='toast end-banner lie-in' style='{style}'>{text}</div>",
        unsafe_allow_html=True,
    )


def _pct(part, whole):
    return f"{round(100 * part / whole)}%" if whole else "–"


def _rounds():
    results = {row["id"]: row for row in fetch_results("block_lie")}
    rounds = {}
    for ev in fetch_events(list(results)):
        item = rounds.setdefault(ev["result_id"], {"won": bool(results[ev["result_id"]]["won"]), "jokers": {}})
        if ev["action"].startswith("joker_"):
            item["jokers"].setdefault(ev["action"], []).append(ev["click_index"])
        else:
            item["x"] = ev["building_id"]
            item["pick"] = ev["click_index"]
    return [item for item in rounds.values() if "x" in item]


def _grid(rows, columns):
    html = ""
    for n, row in enumerate(rows):
        cells = "".join(f"<span>{value}</span>" if i == 0 else f"<b>{value}</b>" for i, value in enumerate(row))
        cls = "lie-an-row lie-an-head" if n == 0 else "lie-an-row"
        html += f"<div class='{cls}' style='grid-template-columns:{columns}'>{cells}</div>"
    return html


@st.dialog("Block Lie", width="medium")
def _analytics(cell, claims, pick, pool):
    lie_index = next(i for i, claim in enumerate(claims) if claim["is_lie"])
    rounds = _rounds()
    here = [r for r in rounds if r["x"] == cell["x"]]
    other = [r for r in rounds if r["x"] != cell["x"]]
    won = pick == lie_index

    compare = _grid(
        [
            ("", "This question", "Other questions"),
            ("Found the lie", _pct(sum(r["won"] for r in here), len(here)), _pct(sum(r["won"] for r in other), len(other))),
            ("Rounds", len(here), len(other)),
        ],
        "1.4fr 1fr 1fr",
    )

    bars = ""
    for i, claim in enumerate(claims):
        chosen = sum(r["pick"] == i for r in here)
        removed = sum(i in r["jokers"].get("joker_5050", []) for r in here)
        ruled = sum(i in r["jokers"].get("joker_local", []) for r in here)
        notes = []
        if i == pick:
            notes.append("your pick")
        if removed:
            notes.append(f"removed by 50:50 in {removed} round{'s' if removed != 1 else ''}")
        if ruled:
            notes.append(f"ruled out by Local in {ruled} round{'s' if ruled != 1 else ''}")
        width = round(100 * chosen / len(here)) if here else 0
        color = ORANGE if claim["is_lie"] else NEUTRAL
        note = f"<div class='lie-an-note'>{' · '.join(notes)}</div>" if notes else ""
        bars += (
            f"<div class='lie-an-bar'><div class='lie-an-text'><span>{claim['text']}</span><b>{_pct(chosen, len(here))}</b></div>"
            f"<div class='lie-an-track'><div style='width:{width}%;background:{color}'></div></div>{note}</div>"
        )

    joker_rows = [("Joker", "Used", "Correct when used", "Other questions")]
    for key, label in (("joker_5050", "50:50"), ("joker_census", "Census"), ("joker_local", "Local")):
        used = [r for r in here if key in r["jokers"]]
        joker_rows.append(
            (
                label,
                f"{len(used)} of {len(here)}",
                _pct(sum(r["won"] for r in used), len(used)),
                _pct(sum(key in r["jokers"] for r in other), len(other)),
            )
        )

    st.markdown(
        f"""
        <style>
        .lie-an-row {{ display: grid; gap: 0.6rem; align-items: center; padding: 0.35rem 0; border-bottom: 1px solid #E7E1D6; font-size: 0.9rem; }}
        .lie-an-row b {{ font-family: 'IBM Plex Mono', monospace; text-align: right; }}
        .lie-an-head span, .lie-an-head b {{ font-family: 'IBM Plex Mono', monospace; font-size: 0.66rem; font-weight: 600; letter-spacing: 0.12em; text-transform: uppercase; color: {MUTED}; }}
        .lie-an-bar {{ margin: 0.6rem 0; }}
        .lie-an-text {{ display: flex; justify-content: space-between; gap: 0.8rem; font-size: 0.9rem; }}
        .lie-an-text b {{ font-family: 'IBM Plex Mono', monospace; }}
        .lie-an-track {{ height: 8px; margin-top: 0.3rem; border-radius: 4px; background: #EFE8DC; overflow: hidden; }}
        .lie-an-track div {{ height: 100%; border-radius: 4px; }}
        .lie-an-note {{ margin-top: 0.2rem; font-size: 0.75rem; color: {MUTED}; }}
        .lie-an-section {{ margin-top: 1.2rem; }}
        </style>
        <div class='mini-kicker'>{cell['name']}</div>
        <div class='zone-street' style='color:{GREEN if won else RED}'>{"Correct." if won else "Wrong."}</div>
        <div style='color:{MUTED};font-size:0.9rem'>{"You found the lie." if won else "The green card is the lie."}</div>
        <div class='lie-an-section'>{compare}</div>
        <div class='mini-kicker lie-an-section'>How players answered</div>
        {bars}
        <div class='mini-kicker lie-an-section'>Jokers used on this question</div>
        {_grid(joker_rows, "1fr 1fr 1.3fr 1fr")}
        """,
        unsafe_allow_html=True,
    )
    close_col, next_col = st.columns(2)
    if close_col.button("Close", key="lie_an_close", use_container_width=True):
        st.rerun()
    if next_col.button("New round", key="lie_an_next", type="primary", use_container_width=True):
        new_round(pool)
        st.rerun()


def _use_5050(claims):
    skip = set(st.session_state.get("lie_hidden") or [])
    if st.session_state.get("lie_local") is not None:
        skip.add(st.session_state.lie_local)
    true_idx = [i for i, claim in enumerate(claims) if not claim["is_lie"] and i not in skip]
    st.session_state.lie_hidden = list(st.session_state.get("lie_hidden") or []) + random.sample(true_idx, min(2, len(true_idx)))
    if st.session_state.get("lie_pick") in st.session_state.lie_hidden:
        st.session_state.lie_pick = None


def _use_local(claims):
    skip = set(st.session_state.get("lie_hidden") or [])
    true_idx = [i for i, claim in enumerate(claims) if not claim["is_lie"] and i not in skip]
    st.session_state.lie_local = random.choice(true_idx)
    if st.session_state.get("lie_pick") == st.session_state.lie_local:
        st.session_state.lie_pick = None


def _answers(claims, pick, round_n, hidden, local):
    st.markdown(
        """
        <style>
        div[class*="st-key-lie_claim_"] button {
          border: 2px solid #1A4B8C !important;
          border-radius: 8px !important;
          background: #FAF6EF !important;
          color: #1A4B8C !important;
          font-weight: 600;
          min-height: 5.5rem;
          white-space: normal;
          transition: background 0.2s ease, color 0.2s ease;
        }
        div[class*="st-key-lie_claim_"] button p { color: #1A4B8C !important; }
        div[class*="st-key-lie_claim_"] button:hover { background: #E4EAF3 !important; }
        div[class*="st-key-lie_claim_on_"] button,
        div[class*="st-key-lie_claim_on_"] button:hover { background: #1A4B8C !important; }
        div[class*="st-key-lie_claim_on_"] button p { color: #FAF6EF !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    for start in (0, 2):
        cols = st.columns(2)
        for offset, col in enumerate(cols):
            i = start + offset
            if i in hidden:
                col.markdown("<div style='min-height:5.5rem'></div>", unsafe_allow_html=True)
                continue
            if i == local:
                local_class = ""
                if not st.session_state.get("lie_local_shown"):
                    st.session_state.lie_local_shown = True
                    local_class = "lie-in"
                col.markdown(
                    f"<div class='{local_class}' style='border:2px solid #1A4B8C;border-radius:8px;padding:0.7rem 1rem;min-height:5.5rem;background:#FAF6EF'>"
                    f"<div style='color:#1A4B8C;text-decoration:line-through'>{claims[i]['text']}</div>"
                    f"<div style='color:#5C6B80;font-size:0.85rem;margin-top:0.3rem'>A local would rule this one out.</div></div>",
                    unsafe_allow_html=True,
                )
                continue
            selected = pick == i
            if col.button(
                claims[i]["text"],
                key=f"lie_claim_{'on' if selected else 'off'}_{round_n}_{i}",
                use_container_width=True,
            ):
                st.session_state.lie_pick = i
                st.rerun()


def _jokers(claims, checked):
    st.markdown(
        """
        <style>
        div[class*="st-key-lie_joker_"] button {
          border: 2px solid #E87722 !important;
          border-radius: 8px !important;
          background: #E87722 !important;
          color: #FAF6EF !important;
          font-weight: 700;
          min-height: 2.8rem;
          transition: background 0.2s ease, border-color 0.2s ease;
        }
        div[class*="st-key-lie_joker_"] button p { color: #FAF6EF !important; }
        div[class*="st-key-lie_joker_"] button:hover:not(:disabled),
        div[class*="st-key-lie_joker_"] button:hover:not(:disabled) p {
          background: #CF6818 !important;
          border-color: #CF6818 !important;
          color: #FAF6EF !important;
        }
        div[class*="st-key-lie_joker_"] button:disabled,
        div[class*="st-key-lie_joker_"] button:disabled p {
          border-color: #C8C0B4 !important;
          background: #E7E1D6 !important;
          color: #9A9288 !important;
        }
        </style>
        <div class="mini-kicker">Jokers</div>
        """,
        unsafe_allow_html=True,
    )
    used = bool(st.session_state.get("lie_hidden"))
    local_used = st.session_state.get("lie_local") is not None
    census_used = bool(st.session_state.get("lie_census"))
    cols = st.columns(3)
    if cols[0].button("50:50", key="lie_joker_5050", help="Drops two true answers.", use_container_width=True, disabled=checked or used):
        _use_5050(claims)
        st.rerun()
    if cols[1].button("Census", key="lie_joker_census", help="Shows the missing census figure.", use_container_width=True, disabled=checked or census_used):
        st.session_state.lie_census = True
        st.rerun()
    if cols[2].button("Local", key="lie_joker_local", help="Rules out one true answer.", use_container_width=True, disabled=checked or local_used):
        _use_local(claims)
        st.rerun()


def render():
    # plain link instead of st.link_button, which always opens a new tab; keeps the hub session (sid)
    st.markdown(
        f'<a href="http://127.0.0.1:8501/?sid={st.query_params.get("sid", "")}" target="_self" style="display:inline-block;'
        'padding:0.25rem 0.75rem;border:1px solid rgba(49,51,63,0.2);border-radius:0.5rem;color:inherit;'
        'text-decoration:none;margin-bottom:1rem">Back to hub</a>',
        unsafe_allow_html=True,
    )
    pool = load_cells()
    if not pool:
        st.markdown('<div class="toast toast-bad">No Bamberg blocks matched the census filters.</div>', unsafe_allow_html=True)
        return
    if "lie_cell" not in st.session_state:
        new_round(pool)

    cell = st.session_state.lie_cell
    claims = st.session_state.lie_claims
    checked = st.session_state.lie_checked
    pick = st.session_state.lie_pick
    lie_index = next(i for i, claim in enumerate(claims) if claim["is_lie"])
    solved = checked and pick == lie_index
    fresh = not st.session_state.get("lie_cards_shown")
    if fresh:
        st.session_state.lie_cards_shown = True
    arrive = ""
    if fresh:
        arrive = "div[class*='st-key-lie_claim_'], div[class*='st-key-lie_joker_'] { animation: lie-in 0.4s ease; }"
    st.markdown(
        "<style>"
        "@keyframes lie-in { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }"
        ".lie-in { animation: lie-in 0.4s ease; }"
        f"{arrive}</style>"
        f"<div class='panel-title{' lie-in' if fresh else ''}'>Block Lie</div>"
        f"<div class='panel-sub{' lie-in' if fresh else ''}'>Three sentences fit. One does not.</div>",
        unsafe_allow_html=True,
    )
    st_folium(
        build_map(cell, checked, solved),
        width=None,
        height=380,
        returned_objects=[],
        key=f"lie_map_{st.session_state.lie_round}_{int(checked)}_{int(solved)}",
    )
    clues = st.session_state.get("lie_clues") or ["form", "tenure"]
    _facts(cell, checked, clues, bool(st.session_state.get("lie_census")), fresh)
    hidden = st.session_state.get("lie_hidden") or []
    _jokers(claims, checked)

    if checked:
        _toast(solved)
        for start in (0, 2):
            cols = st.columns(2)
            for offset, col in enumerate(cols):
                i = start + offset
                with col:
                    _result_card(claims[i], i == pick)
    else:
        _answers(claims, pick, st.session_state.lie_round, hidden, st.session_state.get("lie_local"))

    st.markdown(
        """
        <style>
        div[class*="st-key-lie_submit"] button {
          min-height: 3rem;
          border: none !important;
          border-radius: 8px !important;
          font-weight: 700;
          color: #FAF6EF !important;
          background: #1A1F2B !important;
        }
        div[class*="st-key-lie_submit"] button p {
          border: none !important;
          background: transparent !important;
          color: #FAF6EF !important;
        }
        div[class*="st-key-lie_submit"] button:hover:not(:disabled) { background: #2E3544 !important; }
        div[class*="st-key-lie_submit"] button:disabled { background: #E7E1D6 !important; color: #9A9288 !important; }
        div[class*="st-key-lie_submit"] button:disabled p { color: #9A9288 !important; }
        div[class*="st-key-lie_new"] { margin-top: 0.65rem; }
        div[class*="st-key-lie_new"] button {
          min-height: 2.2rem;
          border: 1px solid #C9C2B6 !important;
          border-radius: 8px !important;
          font-weight: 600;
          background: transparent !important;
          color: #5C6B80 !important;
        }
        div[class*="st-key-lie_new"] button p {
          border: none !important;
          background: transparent !important;
          color: #5C6B80 !important;
        }
        div[class*="st-key-lie_new"] button:hover { background: #F3EFE6 !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    submit = False
    if not checked:
        submit = st.button("Submit", key="lie_submit", use_container_width=True, disabled=pick is None)
    side, redo_col, _side = st.columns([1.3, 1, 1.3])
    redo = redo_col.button("New round", key="lie_new", use_container_width=True)

    if redo:
        new_round(pool)
        st.rerun()
    if submit:
        save_once(cell, claims, pick)
        st.session_state.lie_checked = True
        st.session_state.lie_popup = True
        st.rerun()
    if st.session_state.pop("lie_popup", False):
        _analytics(cell, claims, pick, pool)
