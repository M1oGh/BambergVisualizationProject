"""Post-round analytics for Monument Sweeper."""

from __future__ import annotations

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from backend.gis_engine import load_template_by_id, map_center
from backend.scores import fetch_events, fetch_results

ORANGE = "#E87722"
BLUE = "#1A4B8C"
GREY = "#DCE6F2"
NAVY = "#0B1F3A"
LAYERS = ("Mine hits", "Your path")
TEMPLATE_IDS = tuple(
    f"{diff}-{idx:02d}" for diff in ("easy", "medium", "hard") for idx in (1, 2, 3)
)


def _heat_color(count: int, peak: int) -> str:
    if peak <= 0 or count <= 0:
        return GREY
    t = min(count / peak, 1.0)
    r = int(197 + t * (232 - 197))
    g = int(205 + t * (119 - 205))
    b = int(216 + t * (34 - 216))
    return f"#{r:02x}{g:02x}{b:02x}"


def _close() -> None:
    st.session_state.ms_analytics_open = False
    st.session_state.ms_playing = False
    st.session_state.ms_end_pending = False


def _ensure_template() -> str:
    tpl = st.session_state.get("ms_an_tpl")
    if tpl not in TEMPLATE_IDS:
        current = st.session_state.get("ms_template_id")
        st.session_state.ms_an_tpl = current if current in TEMPLATE_IDS else "easy-01"
    return st.session_state.ms_an_tpl


def _cycle(delta: int) -> None:
    ids = TEMPLATE_IDS
    i = ids.index(_ensure_template())
    st.session_state.ms_an_tpl = ids[(i + delta) % len(ids)]


def _mean(series: pd.Series) -> float | None:
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        return None
    return float(s.mean())


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.0f}%"


def _fmt_num(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "—"
    return f"{value:.0f}{suffix}"


def _prepare(rows: list[dict], me: str | None) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if "template_id" not in df.columns:
        df["template_id"] = None
    if "session_id" not in df.columns:
        df["session_id"] = None
    df["won"] = pd.to_numeric(df.get("won"), errors="coerce").fillna(0)
    df["cleared"] = pd.to_numeric(df.get("cleared"), errors="coerce")
    df["safe_total"] = pd.to_numeric(df.get("safe_total"), errors="coerce")
    df["duration_s"] = pd.to_numeric(df.get("duration_s"), errors="coerce")
    safe = df["safe_total"].replace(0, pd.NA)
    df["clear_rate"] = df["cleared"] / safe
    df["is_you"] = df["session_id"].astype(str) == str(me) if me else False
    return df


def _events_frame(ids: list[int]) -> pd.DataFrame:
    columns = ["result_id", "building_id", "action", "click_index"]
    ev_all = fetch_events(ids)
    if not ev_all:
        return pd.DataFrame(columns=columns)
    ev = pd.DataFrame(ev_all)
    for col in columns:
        if col not in ev.columns:
            ev[col] = pd.NA
    ev["building_id"] = pd.to_numeric(ev["building_id"], errors="coerce")
    ev["click_index"] = pd.to_numeric(ev["click_index"], errors="coerce")
    ev["result_id"] = pd.to_numeric(ev["result_id"], errors="coerce")
    return ev.dropna(subset=["building_id"])


def _mine_ids(gdf) -> set[int]:
    if gdf is None or "is_monument" not in getattr(gdf, "columns", []):
        return set()
    return set(gdf.loc[gdf["is_monument"].astype(bool), "building_id"].astype(int))


def _counts(ev: pd.DataFrame) -> dict[int, int]:
    if ev.empty:
        return {}
    grouped = ev.groupby("building_id").size()
    return {int(k): int(v) for k, v in grouped.items()}


def _build_heat_map(gdf, counts: dict[int, int], hot_rank: dict[int, int], monuments: set[int]):
    peak = max(counts.values()) if counts else 0
    lat, lon = map_center(gdf)

    def style(feature):
        bid = int(feature["properties"]["building_id"])
        n = counts.get(bid, 0)
        if bid in hot_rank and bid in monuments:
            color = ORANGE
        elif bid in hot_rank:
            color = BLUE
        else:
            color = NAVY
        return {
            "fillColor": _heat_color(n, peak),
            "color": color,
            "weight": 3 if bid in hot_rank else 1.6,
            "fillOpacity": 0.9 if n else 0.75,
        }

    export = gdf[["building_id", "geometry"]].copy()
    export["building_id"] = export["building_id"].astype(int)
    export["hits"] = export["building_id"].map(lambda i: int(counts.get(int(i), 0)))
    export["kind"] = export["building_id"].map(lambda i: "monument" if int(i) in monuments else "safe")

    game_map = folium.Map(location=[lat, lon], zoom_start=18, tiles="OpenStreetMap")
    game_map.get_root().header.add_child(
        folium.Element("<style>.leaflet-tile-pane{filter:grayscale(1) opacity(.5);}</style>")
    )
    outline = gdf.geometry.union_all().buffer(0.0001).buffer(-0.00006)
    folium.GeoJson(
        outline.__geo_interface__,
        style_function=lambda _: {
            "color": ORANGE,
            "weight": 2.5,
            "dashArray": "6 5",
            "fillColor": ORANGE,
            "fillOpacity": 0.08,
        },
        interactive=False,
    ).add_to(game_map)
    folium.GeoJson(
        export.__geo_interface__,
        style_function=style,
        highlight_function=lambda _: {"weight": 3.4, "color": ORANGE, "fillOpacity": 0.62},
        tooltip=folium.GeoJsonTooltip(
            fields=["building_id", "kind", "hits"],
            aliases=["Roof", "Type", "Hits"],
            sticky=False,
            style=(
                "background:#0B1F3A;color:#FAF6EF;font-family:IBM Plex Mono,monospace;"
                "font-size:11px;padding:6px 10px;border:1px solid #E87722;border-radius:8px;"
            ),
        ),
    ).add_to(game_map)

    if hot_rank and not gdf.empty:
        by_id = gdf.set_index(gdf["building_id"].astype(int))
        for bid, rank in sorted(hot_rank.items(), key=lambda kv: kv[1]):
            if bid not in by_id.index:
                continue
            row = by_id.loc[bid]
            geom = getattr(row, "geometry", None)
            if getattr(geom, "geom_type", None) is None:
                try:
                    geom = row.geometry.iloc[0]
                except Exception:
                    continue
            if geom is None or geom.is_empty:
                continue
            pt = geom.representative_point()
            size = 34 if rank <= 3 else 26
            bg = ORANGE if bid in monuments else BLUE
            html = (
                f'<div style="width:{size}px;height:{size}px;border-radius:50%;background:{bg};'
                f"color:#FAF6EF;font-weight:700;font-size:13px;line-height:{size}px;"
                f'text-align:center;border:2px solid #FAF6EF;">{rank}</div>'
            )
            folium.Marker(
                location=[float(pt.y), float(pt.x)],
                icon=folium.DivIcon(
                    html=html,
                    class_name="hot-pin",
                    icon_size=(size, size),
                    icon_anchor=(size / 2, size / 2),
                ),
            ).add_to(game_map)
        game_map.get_root().header.add_child(
            folium.Element("<style>.hot-pin{background:transparent!important;border:none!important;}</style>")
        )

    minx, miny, maxx, maxy = gdf.total_bounds
    game_map.fit_bounds([[float(miny), float(minx)], [float(maxy), float(maxx)]])
    return game_map


def _stat(label: str, here: str, other: str) -> str:
    return (
        "<div class='roof-stat'>"
        f"<span>{label}</span>"
        f"<span><b>{here}</b> <span style='color:#5C6B80'>/ {other}</span></span>"
        "</div>"
    )


def render() -> None:
    tpl = _ensure_template()
    slug, stem = tpl.split("-", 1)
    me = st.session_state.get("ms_session_id")
    if st.session_state.get("ms_an_layer") not in LAYERS:
        st.session_state.ms_an_layer = LAYERS[0]

    head_l, head_c = st.columns([0.18, 0.82], vertical_alignment="center")
    with head_l:
        if st.button("← Back", key="ms_an_back", use_container_width=True):
            _close()
            st.rerun()
    with head_c:
        st.markdown(
            """
            <div class="panel-title" style="margin-bottom:0;">Analytics</div>
            <div class="panel-sub" style="margin-bottom:0;">
              Where rounds die on this block, and how the block compares with the others.
            </div>
            """,
            unsafe_allow_html=True,
        )

    jump = st.columns(3)
    for col, label, key in zip(jump, ("Easy", "Medium", "Hard"), ("easy", "medium", "hard")):
        with col:
            if st.button(
                label,
                key=f"ms_an_diff_{key}",
                use_container_width=True,
                type="primary" if slug == key else "secondary",
            ):
                st.session_state.ms_an_tpl = f"{key}-{stem}"
                st.rerun()

    prev, mid, nxt = st.columns([0.12, 0.76, 0.12], vertical_alignment="center")
    with prev:
        if st.button("←", key="ms_an_prev", use_container_width=True):
            _cycle(-1)
            st.rerun()
    with mid:
        st.markdown(
            f"""
            <div class="tpl-hero">
              <div class="kicker">{slug}</div>
              <div class="num">{stem} / 03</div>
              <div class="sub">Street block</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with nxt:
        if st.button("→", key="ms_an_next", use_container_width=True):
            _cycle(1)
            st.rerun()

    rows = fetch_results("monument_sweeper")
    if not rows:
        st.info("No finished rounds yet. Play a session — this board fills tile by tile.")
        if st.button("← Back to start", key="ms_an_back_empty", use_container_width=True):
            _close()
            st.rerun()
        return

    df = _prepare(rows, me)
    tpl_df = df[df["template_id"] == tpl].copy()
    other_df = df[df["template_id"] != tpl].copy()
    tpl_ids = [int(i) for i in tpl_df["id"].tolist()] if not tpl_df.empty else []
    all_ev = _events_frame([int(i) for i in df["id"].tolist()])
    ev = all_ev[all_ev["result_id"].isin(tpl_ids)] if tpl_ids and not all_ev.empty else all_ev.iloc[0:0]

    try:
        gdf = load_template_by_id(tpl)
    except Exception:
        gdf = None
    monuments = _mine_ids(gdf)

    mode = st.segmented_control(
        "Map layer",
        LAYERS,
        default=LAYERS[0],
        key="ms_an_layer",
        required=True,
        width="stretch",
        label_visibility="collapsed",
    )
    note = "Darker roofs were hit more often." if mode == "Mine hits" else "Roofs you clicked on this block."
    st.markdown(f'<div class="an-why">{note}</div>', unsafe_allow_html=True)

    left, right = st.columns([1.45, 0.7], gap="medium")
    with left:
        if gdf is None:
            st.markdown('<div class="an-empty">Template geometry missing.</div>', unsafe_allow_html=True)
        else:
            if mode == "Your path":
                my_results = set()
                if not tpl_df.empty:
                    my_results = set(int(i) for i in tpl_df.loc[tpl_df["is_you"], "id"])
                counts = _counts(ev[ev["result_id"].isin(my_results)] if not ev.empty else ev)
                hot_rank: dict[int, int] = {}
            else:
                mine_ev = ev[ev["action"] == "mine"] if not ev.empty else ev
                counts = _counts(mine_ev)
                ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
                hot_rank = {bid: i + 1 for i, (bid, _) in enumerate(ranked)}
            st_folium(
                _build_heat_map(gdf, counts, hot_rank, monuments),
                width=None,
                height=520,
                returned_objects=[],
                key=f"ms_an_map_{tpl}_{mode}",
            )
            if mode == "Your path" and not counts:
                st.markdown(
                    '<div class="an-empty">No clicks of yours on this block.</div>',
                    unsafe_allow_html=True,
                )
            elif mode == "Mine hits" and not counts:
                st.markdown(
                    '<div class="an-empty">No mine hits on this block yet.</div>',
                    unsafe_allow_html=True,
                )

    here_win = _mean(tpl_df["won"]) if not tpl_df.empty else None
    other_win = _mean(other_df["won"]) if not other_df.empty else None
    here_open = _mean(tpl_df["clear_rate"]) if not tpl_df.empty else None
    other_open = _mean(other_df["clear_rate"]) if not other_df.empty else None
    here_time = _mean(tpl_df["duration_s"]) if not tpl_df.empty else None
    other_time = _mean(other_df["duration_s"]) if not other_df.empty else None
    with right:
        st.markdown(
            "<div class='zone-card'>"
            "<div class='mini-kicker'>This block / other rounds</div>"
            "<div class='zone-street' style='margin-bottom:0.6rem'>You vs everyone</div>"
            + _stat("Win rate", _fmt_pct(here_win), _fmt_pct(other_win))
            + _stat("Board open", _fmt_pct(here_open), _fmt_pct(other_open))
            + _stat("Time", _fmt_num(here_time, "s"), _fmt_num(other_time, "s"))
            + f"<div class='an-why' style='margin-top:0.8rem'>{len(tpl_df)} rounds here · {len(other_df)} elsewhere</div>"
            + "</div>",
            unsafe_allow_html=True,
        )
