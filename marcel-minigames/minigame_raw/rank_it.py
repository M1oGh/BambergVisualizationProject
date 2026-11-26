"""Rank It: drag five Bamberg zones from cheapest to most expensive rent."""

from __future__ import annotations

import random
from pathlib import Path

import folium
import pandas as pd
import streamlit as st
from pyproj import Transformer
from streamlit_folium import st_folium
from streamlit_sortables import sort_items

from backend.scores import save_result
import rank_it_analytics as analytics

CSV = (
    Path(__file__).resolve().parent.parent
    / "backend/Datasets/Durchschnittliche_Nettokaltmiete_und_Anzahl_der_Wohnungen"
    / "Zensus2022_Durchschn_Nettokaltmiete_Anzahl_der_Wohnungen_100m-Gitter.csv"
)
# Bamberg, EPSG:3035
BOX = (4_381_000, 4_389_000, 2_971_000, 2_982_000)
TO_WGS = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)
ORANGE, BLUE = "#E87722", "#1A4B8C"


@st.cache_data(show_spinner="Loading Bamberg rent grid…")
def load_cells():
    df = pd.read_csv(
        CSV,
        sep=";",
        usecols=[
            "GITTER_ID_100m",
            "x_mp_100m",
            "y_mp_100m",
            "durchschnMieteQM",
            "AnzahlWohnungen",
            "werterlaeuternde_Zeichen",
        ],
        dtype=str,
    )
    x0, x1, y0, y1 = BOX
    df["x"] = pd.to_numeric(df["x_mp_100m"], errors="coerce")
    df["y"] = pd.to_numeric(df["y_mp_100m"], errors="coerce")
    df["rent"] = pd.to_numeric(df["durchschnMieteQM"].str.replace(",", ".", regex=False), errors="coerce")
    df["n"] = pd.to_numeric(df["AnzahlWohnungen"], errors="coerce")
    note = df["werterlaeuternde_Zeichen"].fillna("")
    df = df[
        df["x"].between(x0, x1)
        & df["y"].between(y0, y1)
        & df["rent"].notna()
        & (df["n"] >= 10)
        & ~note.str.contains("KLAMMERN")
    ]
    out = []
    for r in df.itertuples(index=False):
        lon, lat = TO_WGS.transform(r.x, r.y)
        w, s = TO_WGS.transform(r.x - 50, r.y - 50)
        e, n = TO_WGS.transform(r.x + 50, r.y + 50)
        out.append(
            {"id": r.GITTER_ID_100m, "rent": float(r.rent), "lat": lat, "lon": lon, "bounds": [[s, w], [n, e]]}
        )
    return out


def new_round(pool):
    ranked = sorted(pool, key=lambda c: c["rent"])
    n = len(ranked)
    picks = [dict(random.choice(ranked[int(i * n / 5) : int((i + 1) * n / 5)])) for i in range(5)]
    random.shuffle(picks)
    for i, c in enumerate(picks, 1):
        c["label"] = f"Zone {i}"
    st.session_state.rank_cells = picks
    st.session_state.rank_checked = False
    st.session_state.rank_saved = False
    st.session_state.rank_round = st.session_state.get("rank_round", 0) + 1


def build_map(cells):
    m = folium.Map(location=[49.8919, 10.8915], zoom_start=13, tiles="CartoDB positron")
    for c in cells:
        num = c["label"].split()[-1]
        folium.Rectangle(c["bounds"], color=ORANGE, weight=3, fill=True, fill_opacity=0.35).add_to(m)
        folium.Marker(
            [c["lat"], c["lon"]],
            icon=folium.DivIcon(
                html=f'<div style="font-weight:700;color:{BLUE};background:#FAF6EF;border:2px solid {ORANGE};width:24px;text-align:center;border-radius:4px">{num}</div>',
                icon_size=(24, 24),
                icon_anchor=(12, 12),
            ),
        ).add_to(m)
    return m


def save_once(guess, correct, cells):
    if st.session_state.get("rank_saved"):
        return
    n_ok = sum(a == b for a, b in zip(guess, correct))
    by_label = {c["label"]: c for c in cells}
    events = []
    for true_rank, label in enumerate(correct, start=1):
        guess_rank = guess.index(label) + 1
        rent_cents = round(by_label[label]["rent"] * 100)
        events.append(
            {
                "building_id": rent_cents,
                "action": str(true_rank),
                "click_index": guess_rank,
            }
        )
    save_result(
        game_id="rank_it",
        won=guess == correct,
        cleared=n_ok,
        safe_total=5,
        events=events,
    )
    st.session_state.rank_saved = True


def render():
    if st.session_state.get("rank_analytics_open"):
        analytics.render()
        return

    pool = load_cells()
    if "rank_cells" not in st.session_state:
        new_round(pool)

    cells = st.session_state.rank_cells
    checked = st.session_state.rank_checked
    by_label = {c["label"]: c for c in cells}
    correct = [c["label"] for c in sorted(cells, key=lambda c: c["rent"])]

    st.markdown(
        """
        <div class="panel-title">Rank It</div>
        <div class="panel-sub">
          Drag the five Bamberg spots from cheapest to most expensive rent (€/m²).
        </div>
        """,
        unsafe_allow_html=True,
    )
    st_folium(build_map(cells), width=None, height=380, returned_objects=[], key=f"rank_map_{st.session_state.rank_round}")
    st.markdown('<div class="rank-pole">▲ &nbsp; CHEAPEST</div>', unsafe_allow_html=True)

    if checked:
        for i, label in enumerate(st.session_state.rank_guess):
            ok = label == correct[i]
            color = BLUE if ok else ORANGE
            rent = f"{by_label[label]['rent']:.2f} €/m²".replace(".", ",")
            extra = rent if ok else f"wrong position · {rent}"
            st.markdown(
                f"<div style='border:2px solid {color};border-radius:8px;padding:0.7rem 1rem;margin-bottom:0.4rem'>"
                f"<b style='color:{color}'>{label}</b><div style='color:{color};font-size:0.85rem'>{extra}</div></div>",
                unsafe_allow_html=True,
            )
    else:
        labels = [c["label"] for c in cells]
        guess = sort_items(labels, direction="vertical", key=f"rank_sort_{st.session_state.rank_round}")
        st.session_state.rank_guess = guess or labels

    st.markdown('<div class="rank-pole">▼ &nbsp; MOST EXPENSIVE</div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    submit = c1.button("Submit", type="primary", use_container_width=True, disabled=checked)
    redo = c2.button("New round", use_container_width=True)
    results = c3.button("Results", use_container_width=True)

    if redo:
        new_round(pool)
        st.rerun()
    if submit:
        save_once(st.session_state.rank_guess, correct, cells)
        st.session_state.rank_checked = True
        st.rerun()
    if results:
        st.session_state.rank_analytics_open = True
        st.rerun()

    if checked:
        if st.session_state.rank_guess == correct:
            st.markdown('<div class="toast toast-ok end-banner">Perfect order</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="toast toast-bad">Not quite, some zones are in the wrong place</div>', unsafe_allow_html=True)
