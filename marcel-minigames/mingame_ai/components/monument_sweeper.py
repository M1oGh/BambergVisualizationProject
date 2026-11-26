"""
Monument Sweeper — Minesweeper-style solar placement over Bamberg's historic core.
Uses real GeoPandas spatial intersections + BLfD heritage attributes (no mock mines).
"""

from __future__ import annotations

import html
import json
import os
import sys
import time
import uuid
from pathlib import Path

_PROJECT = Path(__file__).resolve().parents[2]
_GAME = Path(__file__).resolve().parents[1]
for _p in (str(_PROJECT), str(_GAME)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import folium
import numpy as np
import streamlit as st
from branca.element import MacroElement
from folium.template import Template
from pyproj import Geod
from streamlit_folium import st_folium

from components.difficulty import badge_html, bars_html, render_picker
from components import analytics
from backend.gis_engine import (
    NEARBY_BUFFER_METERS,
    find_building_at_point,
    load_random_template,
    map_center,
    nearby_neighbors,
    prepare_buildings,
    sample_block_cluster,
)
from backend.scores import save_result

GAME_ID = "monument_sweeper"

DIFFICULTIES = {
    "Easy": {
        "lives": 3,
        "size_range": (16, 22),
        "rate_range": (0.10, 0.14),
        "sat_opacity": 1.0,
        "hidden_fill": 0.16,
        "blurb": "Full satellite photo. Roofs and streets are easy to read.",
    },
    "Medium": {
        "lives": 2,
        "size_range": (24, 32),
        "rate_range": (0.16, 0.22),
        "sat_opacity": 0.48,
        "hidden_fill": 0.32,
        "blurb": "Faded satellite over a grey base. You can still roughly read the streets.",
    },
    "Hard": {
        "lives": 1,
        "size_range": (34, 44),
        "rate_range": (0.22, 0.30),
        "sat_opacity": 0.0,
        "hidden_fill": 0.55,
        "blurb": "Grey map only. No aerial photo. One life.",
    },
}
WHITE = "#FFFFFF"
ORANGE = "#E87722"
BLUE = "#1A4B8C"
BLUE_DEEP = "#0B1F3A"
BLUE_MUTED = "#2A4570"

_GEOD = Geod(ellps="WGS84")

# Orientation anchors in the historic core (lat, lon).
_STREET_ANCHORS = (
    ("Lange Straße", 49.89315, 10.88840),
    ("Grüner Markt", 49.89185, 10.88715),
    ("Obere Brücke", 49.89155, 10.88625),
    ("Untere Brücke", 49.89095, 10.88785),
    ("Schranne", 49.89245, 10.88705),
    ("Geyerswörthstraße", 49.89105, 10.88855),
    ("Habergasse", 49.89285, 10.88655),
    ("Dominikanerstraße", 49.89220, 10.88920),
)

# Known Bamberg places for straight-line distance from the active grid (lat, lon).
_KNOWN_PLACES = (
    ("Bamberg Hbf", 49.90056, 10.89944),
    ("Bamberger Dom", 49.89056, 10.88250),
    ("Altes Rathaus", 49.89140, 10.88670),
    ("Neue Residenz", 49.89180, 10.88205),
    ("Kloster St. Michael", 49.89370, 10.88080),
    ("Obere Pfarre", 49.88920, 10.88755),
    ("Altenburg", 49.88350, 10.87200),
    ("Klein Venedig", 49.89105, 10.88790),
    ("Geyerswörth", 49.89095, 10.88885),
)

_ESRI_SAT = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Imagery/MapServer/tile/{z}/{y}/{x}"
)
_ESRI_ATTR = (
    "Tiles &copy; Esri, Maxar, Earthstar Geographics, and the GIS User Community"
)


def _nearest_street(lat: float, lon: float) -> str:
    return min(
        _STREET_ANCHORS,
        key=lambda t: (t[1] - lat) ** 2 + (t[2] - lon) ** 2,
    )[0]


def _zone_context(gdf) -> dict:
    """District / street / landmark for the active cluster."""
    lat, lon = map_center(gdf)
    street = _nearest_street(lat, lon)
    landmark = None
    if "name" in gdf.columns:
        named = gdf[gdf["name"].notna() & (gdf["name"].astype(str).str.strip() != "")]
        if not named.empty:
            b = named.geometry.bounds
            mid_x = (b["minx"] + b["maxx"]) / 2
            mid_y = (b["miny"] + b["maxy"]) / 2
            dist = (mid_x - lon) ** 2 + (mid_y - lat) ** 2
            landmark = str(named.loc[dist.idxmin(), "name"])
    return {
        "district": "Inselstadt",
        "street": street,
        "landmark": landmark,
        "lat": lat,
        "lon": lon,
    }


def _format_distance(meters: float) -> str:
    if meters < 1000:
        return f"{int(round(meters))} m"
    return f"{meters / 1000:.1f} km"


def _place_distances(lat: float, lon: float, *, limit: int = 6) -> list[tuple[str, float]]:
    """Straight-line distances from the visible grid center to known places.

    Bamberg Hbf is always listed first, then the nearest other landmarks.
    """
    rows: list[tuple[str, float]] = []
    for name, plat, plon in _KNOWN_PLACES:
        _, _, dist_m = _GEOD.inv(lon, lat, plon, plat)
        rows.append((name, float(abs(dist_m))))
    hbf = next(r for r in rows if r[0] == "Bamberg Hbf")
    others = sorted((r for r in rows if r[0] != "Bamberg Hbf"), key=lambda t: t[1])
    return [hbf] + others[: max(limit - 1, 0)]


_MIN_ZOOM_FLOOR = 16
_MAX_ZOOM = 20
_BOUNDS_PAD_RATIO = 0.08
_BOUNDS_PAD_MIN_DEG = 0.00012
_BAMBERG_OVERVIEW = (49.8919, 10.8915)


def _ico(kind: str, color: str = "#8b939e", size: int = 16) -> str:
    """Inline SVG icons for the Bamberg HUD (no emoji)."""
    paths = {
        "pin": (
            '<path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z"/>'
            '<circle cx="12" cy="9" r="2.4" fill="#0B1F3A"/>'
        ),
        "home": (
            '<path d="M3.5 11.2L12 4.2l8.5 7V20a.8.8 0 0 1-.8.8h-5.2v-5.4H9.5V20.8H4.3a.8.8 0 0 1-.8-.8v-8.8z"/>'
        ),
        "landmark": (
            '<path d="M4 21h16M6.5 21V9.2L12 5.4l5.5 3.8V21"/>'
            '<path d="M9 13.5h2.2V21H9zm3.8 0H15V21h-2.2z"/>'
        ),
        "hint": (
            '<path d="M9 18h6M10 21h4"/>'
            '<path d="M12 3a6 6 0 0 0-3.6 10.8c.8.6 1.1 1.2 1.2 2.2h4.8c.1-1 .4-1.6 1.2-2.2A6 6 0 0 0 12 3z"/>'
        ),
        "heart": (
            '<path d="M12 20.4S4.8 15.5 3.1 11.7C1.7 8.7 3.2 5.4 6.2 4.6c1.8-.5 3.5.3 4.5 1.7C11.7 4.9 13.4 4.1 15.2 4.6c3 .8 4.5 4.1 3.1 7.1C19.2 15.5 12 20.4 12 20.4z"/>'
        ),
        "flag": (
            '<path d="M5 21V4"/>'
            '<path d="M5 5h11l-2.2 3.2L16 11.5H5"/>'
        ),
    }
    fill = "none" if kind in {"hint", "landmark", "flag"} else color
    stroke = color
    sw = "1.8" if kind in {"hint", "landmark", "flag"} else "0"
    return (
        f'<svg class="ui-ico" width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}" '
        f'stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">'
        f"{paths[kind]}</svg>"
    )


class _HoverNeighbors(MacroElement):
    """Grey-out 15 m neighbor roofs while the cursor sits on a building."""

    _template = Template(
        """
        {% macro script(this, kwargs) %}
            (function(m) {
                var neighbors = {{ this.neighbors_json }};
                var byId = {};
                var geoGroup = null;
                function index(layer) {
                    if (layer && layer.feature && layer.feature.properties
                        && layer.feature.properties.building_id != null) {
                        byId[String(layer.feature.properties.building_id)] = layer;
                    }
                    if (layer && typeof layer.resetStyle === "function" && layer.eachLayer) {
                        geoGroup = layer;
                    }
                    if (layer && layer.eachLayer) {
                        layer.eachLayer(index);
                    }
                }
                m.eachLayer(index);
                var nbStyle = {
                    color: "#5C6570",
                    fillColor: "#8A93A3",
                    fillOpacity: 0.52,
                    weight: 2.6,
                    opacity: 1
                };
                Object.keys(byId).forEach(function(id) {
                    var layer = byId[id];
                    layer.on("mouseover", function() {
                        (neighbors[id] || []).forEach(function(nb) {
                            var other = byId[String(nb)];
                            if (other) other.setStyle(nbStyle);
                        });
                        if (layer.bringToFront) layer.bringToFront();
                    });
                    layer.on("mouseout", function() {
                        if (geoGroup) {
                            geoGroup.resetStyle();
                        }
                    });
                });
            })({{ this._parent.get_name() }});
        {% endmacro %}
        """
    )

    def __init__(self, adj: dict[int, list[int]]) -> None:
        super().__init__()
        self.neighbors_json = json.dumps(
            {str(int(k)): [int(x) for x in v] for k, v in adj.items()}
        )


class _FitAndLockViewport(MacroElement):
    """Fit the cluster, step back on Easy and Medium, then freeze zoom."""

    _template = Template(
        """
        {% macro script(this, kwargs) %}
            (function(m) {
                m.setMinZoom({{ this.min_zoom }});
                m.fitBounds({{ this.bounds|tojson }}, {
                    padding: [8, 8],
                    animate: false,
                    maxZoom: {{ this.max_zoom }}
                });
                var z = m.getZoom() - {{ this.zoom_out }};
                if (z < {{ this.min_zoom }}) z = {{ this.min_zoom }};
                m.setView(m.getCenter(), z, {animate: false});
                m.setMinZoom(z);
                m.setMaxZoom(z);
                m.setMaxBounds(m.getBounds().pad(0.02));
                m.options.maxBoundsViscosity = 1.0;
                var key = "ms_view_{{ this.view_key }}";
                try {
                    var saved = JSON.parse(window.localStorage.getItem(key) || "null");
                    if (saved) {
                        m.setView([saved.lat, saved.lng], z, {animate: false});
                    }
                } catch (e) {}
                m.on("moveend", function() {
                    try {
                        var c = m.getCenter();
                        window.localStorage.setItem(key, JSON.stringify({lat: c.lat, lng: c.lng, z: z}));
                    } catch (e) {}
                });
            })({{ this._parent.get_name() }});
        {% endmacro %}
        """
    )

    def __init__(
        self,
        bounds: list,
        max_zoom: int = _MAX_ZOOM,
        view_key: str = "",
        zoom_out: int = 0,
    ) -> None:
        super().__init__()
        self.bounds = bounds
        self.max_zoom = max_zoom
        self.min_zoom = _MIN_ZOOM_FLOOR
        self.view_key = view_key
        self.zoom_out = zoom_out


def _padded_max_bounds(gdf) -> tuple[float, float, float, float]:
    """Return (min_lat, max_lat, min_lon, max_lon) slightly larger than the cluster."""
    minx, miny, maxx, maxy = gdf.total_bounds
    pad_lat = max((maxy - miny) * _BOUNDS_PAD_RATIO, _BOUNDS_PAD_MIN_DEG)
    pad_lon = max((maxx - minx) * _BOUNDS_PAD_RATIO, _BOUNDS_PAD_MIN_DEG)
    return (
        float(miny - pad_lat),
        float(maxy + pad_lat),
        float(minx - pad_lon),
        float(maxx + pad_lon),
    )


def _cfg() -> dict:
    key = st.session_state.get("ms_difficulty") or "Medium"
    return DIFFICULTIES.get(key, DIFFICULTIES["Medium"])


def _init_state() -> None:
    defaults = {
        "ms_lives": DIFFICULTIES["Medium"]["lives"],
        "ms_revealed": {},
        "ms_message": None,
        "ms_game_over": False,
        "ms_won": False,
        "ms_last_click": None,
        "ms_click_index": 0,
        "ms_round_id": 0,
        "ms_cluster": None,
        "ms_playing": False,
        "ms_difficulty": "Medium",
        "ms_tool": "reveal",
        "ms_joker_used": False,
        "ms_tutorial_open": False,
        "ms_tutorial_step": 0,
        "ms_life_lost_pending": False,
        "ms_end_pending": False,
        "ms_result_saved": False,
        "ms_player_alias": "",
        "ms_session_id": None,
        "ms_template_id": None,
        "ms_events": [],
        "ms_click_index": 0,
        "ms_round_started": None,
        "ms_analytics_open": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
    if not st.session_state.get("ms_session_id"):
        st.session_state.ms_session_id = st.query_params.get("player") or uuid.uuid4().hex[:10]
    if st.query_params.get("player") != st.session_state.ms_session_id:
        st.query_params["player"] = st.session_state.ms_session_id


def _deal_new_zone(pool) -> None:
    """Load a random predefined grid for the chosen difficulty and reset round state."""
    cfg = _cfg()
    difficulty = st.session_state.get("ms_difficulty") or "Medium"
    rng = np.random.default_rng()
    try:
        cluster, template_id = load_random_template(
            difficulty, rng=rng, exclude=st.session_state.get("ms_template_id")
        )
    except FileNotFoundError:
        cluster = sample_block_cluster(
            pool,
            rng=rng,
            size_range=cfg["size_range"],
            rate_range=cfg["rate_range"],
        )
        template_id = f"{difficulty.lower()}-live"
    st.session_state.ms_cluster = cluster
    st.session_state.ms_template_id = template_id
    st.session_state.ms_round_id = int(st.session_state.ms_round_id) + 1
    st.session_state.ms_lives = cfg["lives"]
    st.session_state.ms_revealed = {}
    st.session_state.ms_message = None
    st.session_state.ms_game_over = False
    st.session_state.ms_won = False
    st.session_state.ms_last_click = None
    st.session_state.ms_playing = True
    st.session_state.ms_tool = "reveal"
    st.session_state.ms_joker_used = False
    st.session_state.ms_life_lost_pending = False
    st.session_state.ms_end_pending = False
    st.session_state.ms_result_saved = False
    st.session_state.ms_events = []
    st.session_state.ms_click_index = 0
    st.session_state.ms_round_started = time.time()


def reset_game() -> None:
    """End the current session and return to the difficulty lobby."""
    st.session_state.ms_playing = False
    st.session_state.ms_cluster = None
    st.session_state.ms_last_click = None
    st.session_state.ms_message = None
    st.session_state.ms_game_over = False
    st.session_state.ms_won = False
    st.session_state.ms_life_lost_pending = False
    st.session_state.ms_end_pending = False
    st.session_state.ms_revealed = {}
    st.session_state.ms_joker_used = False
    st.session_state.ms_tool = "reveal"
    st.session_state.ms_result_saved = False


def _board_locked() -> bool:
    """True while a life-loss or end dialog must be confirmed."""
    return bool(
        st.session_state.get("ms_game_over")
        or st.session_state.get("ms_won")
        or st.session_state.get("ms_life_lost_pending")
        or st.session_state.get("ms_end_pending")
    )


def _is_monument_value(val) -> bool:
    if hasattr(val, "item"):
        try:
            val = val.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(val, str):
        return val.strip().lower() in {"true", "1", "yes"}
    return bool(val)


def _count_color(n: int) -> str:
    if n == 0:
        return WHITE
    if n <= 2:
        return ORANGE
    return "#7EB3FF"


def _n_safe(gdf) -> int:
    return int((~gdf["is_monument"].astype(bool)).sum())


def _cleared_count() -> int:
    return sum(1 for s in st.session_state.ms_revealed.values() if s == "safe")


def _flag_count() -> int:
    return sum(1 for s in st.session_state.ms_revealed.values() if s == "flag")


def _log_event(building_id: int, action: str) -> None:
    st.session_state.ms_click_index = int(st.session_state.get("ms_click_index") or 0) + 1
    events = list(st.session_state.get("ms_events") or [])
    events.append(
        {
            "building_id": int(building_id),
            "action": action,
            "click_index": st.session_state.ms_click_index,
        }
    )
    st.session_state.ms_events = events


def _save_result_once(gdf, *, won: bool) -> None:
    if st.session_state.get("ms_result_saved"):
        return
    started = st.session_state.get("ms_round_started")
    duration = int(time.time() - started) if started else None
    alias = (st.session_state.get("ms_player_alias") or "").strip() or None
    save_result(
        game_id=GAME_ID,
        won=won,
        difficulty=st.session_state.get("ms_difficulty") or "Medium",
        lives_left=int(st.session_state.get("ms_lives") or 0),
        cleared=_cleared_count(),
        safe_total=_n_safe(gdf),
        joker_used=bool(st.session_state.get("ms_joker_used")),
        template_id=st.session_state.get("ms_template_id"),
        player_alias=alias,
        session_id=st.session_state.get("ms_session_id"),
        duration_s=duration,
        events=st.session_state.get("ms_events") or [],
    )
    st.session_state.ms_result_saved = True


def _check_win(gdf) -> None:
    if st.session_state.ms_game_over:
        return
    if _cleared_count() >= _n_safe(gdf) and _n_safe(gdf) > 0:
        st.session_state.ms_won = True
        st.session_state.ms_end_pending = True
        _reveal_remaining_mines(gdf)
        _save_result_once(gdf, won=True)


def _reveal_remaining_mines(gdf) -> None:
    revealed = st.session_state.ms_revealed
    for bid, is_mon in zip(gdf["building_id"].astype(int), gdf["is_monument"].astype(bool)):
        if is_mon:
            revealed[int(bid)] = "monument"


def _reveal_safe_roof(gdf, start_bid: int) -> int:
    """Reveal exactly the clicked safe roof. Returns 1 if it was newly opened."""
    revealed = st.session_state.ms_revealed
    bid = int(start_bid)
    if revealed.get(bid) in {"safe", "monument", "flag"}:
        return 0
    by_id = gdf.set_index("building_id")
    if bid not in by_id.index:
        return 0
    row = by_id.loc[bid]
    if getattr(row, "ndim", 1) > 1:
        row = row.iloc[0]
    if _is_monument_value(row["is_monument"]):
        return 0
    revealed[bid] = "safe"
    return 1


def _style_function(feature):
    raw = feature["properties"].get("building_id")
    bid = int(raw) if raw is not None else None
    status = st.session_state.ms_revealed.get(bid)
    sat = float(_cfg().get("sat_opacity", 0.0))
    aerial = sat > 0
    if status == "safe":
        return {
            "fillColor": ORANGE,
            "color": WHITE,
            "weight": 2.4,
            "fillOpacity": 0.55,
        }
    if status == "monument":
        return {
            "fillColor": BLUE,
            "color": ORANGE,
            "weight": 2.6,
            "fillOpacity": 0.8,
        }
    if status == "flag":
        return {
            "fillColor": ORANGE,
            "color": WHITE,
            "weight": 2.6,
            "fillOpacity": 0.5,
        }
    if aerial:
        return {
            "fillColor": BLUE,
            "color": WHITE,
            "weight": 3.0,
            "fillOpacity": 0.08 if sat >= 1.0 else 0.12,
            "opacity": 1.0,
        }
    return {
        "fillColor": BLUE,
        "color": WHITE,
        "weight": 2.2,
        "fillOpacity": 0.42,
        "opacity": 1.0,
    }


def _halo_style(feature):
    """Dark-blue halo so white roof outlines stay readable on satellite."""
    raw = feature["properties"].get("building_id")
    bid = int(raw) if raw is not None else None
    status = st.session_state.ms_revealed.get(bid)
    if status in {"safe", "monument", "flag"}:
        return {"fillOpacity": 0, "opacity": 0, "weight": 0}
    sat = float(_cfg().get("sat_opacity", 0.0))
    if sat <= 0:
        return {"fillOpacity": 0, "opacity": 0, "weight": 0}
    return {
        "fillColor": BLUE_DEEP,
        "color": BLUE_DEEP,
        "weight": 6.0,
        "fillOpacity": 0,
        "opacity": 0.95,
    }


def _carto_api_key() -> str:
    """Carto raster tiles now require a key. Prefer Streamlit secrets, then env."""
    try:
        key = str(st.secrets.get("CARTO_API_KEY", "")).strip()
        if key:
            return key
    except Exception:
        pass
    return os.environ.get("CARTO_API_KEY", "").strip()


def _carto_tiles(style: str = "dark") -> str:
    key = _carto_api_key()
    if style == "voyager":
        url = "https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png"
    else:
        url = "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
    if key:
        url += f"?key={key}"
    return url


def _dark_tile_layer() -> folium.TileLayer:
    return folium.TileLayer(
        tiles=_carto_tiles("dark"),
        attr='&copy; <a href="https://www.openstreetmap.org/copyright">OSM</a> '
        '&copy; <a href="https://carto.com/attributions">CARTO</a>',
        name="CartoDB Dark Matter",
        min_zoom=_MIN_ZOOM_FLOOR,
        max_zoom=_MAX_ZOOM,
        subdomains="abcd",
    )


def _satellite_tile_layer(opacity: float, *, overlay: bool) -> folium.TileLayer:
    return folium.TileLayer(
        tiles=_ESRI_SAT,
        attr=_ESRI_ATTR,
        name="Esri World Imagery",
        overlay=overlay,
        control=False,
        opacity=float(opacity),
        min_zoom=_MIN_ZOOM_FLOOR,
        max_zoom=_MAX_ZOOM,
    )


def _add_play_basemap(m: folium.Map, difficulty: str) -> None:
    """Easy: full satellite. Medium: faded satellite over grey. Hard: grey only."""
    cfg = DIFFICULTIES.get(difficulty, DIFFICULTIES["Medium"])
    sat = float(cfg.get("sat_opacity", 0.0))
    if sat <= 0:
        _dark_tile_layer().add_to(m)
        return
    if sat < 1.0:
        _dark_tile_layer().add_to(m)
        _satellite_tile_layer(sat, overlay=True).add_to(m)
        return
    _satellite_tile_layer(1.0, overlay=False).add_to(m)


def _add_cell_labels(m: folium.Map, gdf) -> None:
    """Minesweeper numbers on every revealed safe roof. Flags on marked roofs."""
    revealed = st.session_state.ms_revealed
    by_id = gdf.set_index("building_id")
    for bid, status in revealed.items():
        bid = int(bid)
        if bid not in by_id.index:
            continue
        row = by_id.loc[bid]
        if getattr(row, "ndim", 1) > 1:
            row = row.iloc[0]
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        c = geom.representative_point()
        if status == "safe":
            n = int(row["nearby_monuments_count"])
            color = _count_color(n)
            html_label = (
                f'<div style="pointer-events:none;font-family:IBM Plex Mono,monospace;'
                f"font-weight:700;font-size:18px;color:{color};text-align:center;"
                f'line-height:24px;text-shadow:0 0 6px #000,0 1px 2px #000;">{n}</div>'
            )
        elif status == "flag":
            html_label = (
                '<div style="pointer-events:none;width:18px;height:18px;'
                f"border:2px solid {WHITE};border-radius:2px;background:{ORANGE};"
                f'box-shadow:0 0 6px rgba(232,119,34,0.55);"></div>'
            )
        else:
            continue
        folium.Marker(
            location=[float(c.y), float(c.x)],
            z_index_offset=1000,
            icon=folium.DivIcon(
                html=html_label,
                class_name="ms-count-icon",
                icon_size=(28, 28),
                icon_anchor=(14, 14),
            ),
        ).add_to(m)


def _build_map(gdf, place: dict | None = None) -> folium.Map:
    lat, lon = map_center(gdf)
    min_lat, max_lat, min_lon, max_lon = _padded_max_bounds(gdf)
    minx, miny, maxx, maxy = gdf.total_bounds
    difficulty = st.session_state.get("ms_difficulty") or "Medium"

    m = folium.Map(
        location=[lat, lon],
        zoom_start=17,
        tiles=None,
        control_scale=False,
        prefer_canvas=True,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lon=min_lon,
        max_lon=max_lon,
        max_bounds=True,
        max_bounds_viscosity=1.0,
        minZoom=_MIN_ZOOM_FLOOR,
        maxZoom=_MAX_ZOOM,
        scrollWheelZoom=True,
        doubleClickZoom=False,
    )
    _add_play_basemap(m, difficulty)

    export = gdf[["building_id", "geometry"]].copy()
    geo = export.__geo_interface__
    if float(_cfg().get("sat_opacity", 0.0)) > 0:
        folium.GeoJson(
            geo,
            name="Roof halo",
            style_function=_halo_style,
            interactive=False,
        ).add_to(m)
    folium.GeoJson(
        geo,
        name="Buildings",
        style_function=_style_function,
        highlight_function=lambda _: {
            "weight": 3.2,
            "color": ORANGE,
            "fillOpacity": 0.28,
        },
        tooltip=folium.GeoJsonTooltip(
            fields=["building_id"],
            aliases=["Roof #"],
            sticky=False,
            style=(
                "background-color: #0B1F3A; color: #fff; font-family: monospace; "
                "font-size: 11px; padding: 4px 8px; border: 1px solid #E87722;"
            ),
        ),
    ).add_to(m)
    m.add_child(_HoverNeighbors(nearby_neighbors(gdf, buffer_m=NEARBY_BUFFER_METERS)))

    _add_cell_labels(m, gdf)
    m.get_root().header.add_child(
        folium.Element(
            "<style>"
            ".ms-count-icon{background:transparent !important;border:none !important;}"
            ".ms-count-icon,.ms-count-icon *{pointer-events:none !important;}"
            "</style>"
        )
    )

    m.add_child(
        _FitAndLockViewport(
            [
                [float(miny), float(minx)],
                [float(maxy), float(maxx)],
            ],
            view_key=f"{st.session_state.ms_session_id}_{st.session_state.ms_round_id}",
            zoom_out=1 if difficulty in {"Easy", "Medium"} else 0,
        )
    )
    return m


def _build_locator_map(gdf, place: dict) -> folium.Map:
    """Light city overview on the dashboard, contrast to the dark play map."""
    minx, miny, maxx, maxy = gdf.total_bounds
    m = folium.Map(
        location=list(_BAMBERG_OVERVIEW),
        zoom_start=13,
        tiles=None,
        zoom_control=False,
        dragging=False,
        scrollWheelZoom=False,
        doubleClickZoom=False,
        boxZoom=False,
        keyboard=False,
        control_scale=False,
        attributionControl=False,
    )
    folium.TileLayer(
        tiles=_carto_tiles("voyager"),
        attr="OSM / CARTO",
        name="Carto Voyager",
        min_zoom=12,
        max_zoom=15,
        subdomains="abcd",
    ).add_to(m)
    folium.Rectangle(
        bounds=[[float(miny), float(minx)], [float(maxy), float(maxx)]],
        color=ORANGE,
        weight=3,
        fill=True,
        fill_color=ORANGE,
        fill_opacity=0.28,
    ).add_to(m)
    return m


def _handle_click(gdf, lat: float, lon: float) -> None:
    if _board_locked():
        return

    click_key = (round(lat, 6), round(lon, 6))
    if st.session_state.ms_last_click == click_key:
        return
    st.session_state.ms_last_click = click_key
    st.session_state.ms_click_index += 1

    hits = find_building_at_point(gdf, lat, lon)
    if hits.empty:
        st.session_state.ms_message = {
            "kind": "info",
            "text": "Click a roof to reveal it.",
        }
        return

    row = hits.iloc[0]
    bid = int(row["building_id"])
    tool = st.session_state.get("ms_tool") or "reveal"
    status = st.session_state.ms_revealed.get(bid)

    if tool == "flag":
        if status in {"safe", "monument"}:
            st.session_state.ms_message = {
                "kind": "info",
                "text": "Already revealed.",
            }
            return
        if status == "flag":
            del st.session_state.ms_revealed[bid]
            _log_event(bid, "unflag")
            st.session_state.ms_message = {
                "kind": "info",
                "text": "Flag removed.",
            }
        else:
            st.session_state.ms_revealed[bid] = "flag"
            _log_event(bid, "flag")
            st.session_state.ms_message = {
                "kind": "info",
                "text": "Flagged as a monument.",
            }
        return

    if status == "flag":
        st.session_state.ms_message = {
            "kind": "info",
            "text": "Flagged. Switch to Flag to remove it, or leave it marked.",
        }
        return

    if status in {"safe", "monument"}:
        st.session_state.ms_message = {
            "kind": "info",
            "text": "Already revealed.",
        }
        return

    if _is_monument_value(row["is_monument"]):
        st.session_state.ms_revealed[bid] = "monument"
        _log_event(bid, "mine")
        st.session_state.ms_lives = max(0, st.session_state.ms_lives - 1)
        st.session_state.ms_message = {
            "kind": "denied",
            "text": "Mine. Protected monument (BLfD).",
        }
        if st.session_state.ms_lives <= 0:
            st.session_state.ms_game_over = True
            st.session_state.ms_end_pending = True
            _reveal_remaining_mines(gdf)
            _save_result_once(gdf, won=False)
        else:
            st.session_state.ms_life_lost_pending = True
        return

    _reveal_safe_roof(gdf, bid)
    _log_event(bid, "reveal")
    count = int(row["nearby_monuments_count"])
    st.session_state.ms_message = {
        "kind": "safe",
        "text": "Safe roof.",
        "count": count,
    }
    _check_win(gdf)


def give_hint() -> None:
    """Reveal one unused safe roof. Once per session."""
    if _board_locked():
        return
    if st.session_state.ms_joker_used:
        st.session_state.ms_message = {
            "kind": "info",
            "text": "Joker already used this round.",
        }
        return

    gdf = st.session_state.ms_cluster
    revealed = st.session_state.ms_revealed
    safe = gdf.loc[~gdf["is_monument"].astype(bool)].copy()
    openable = [
        int(bid)
        for bid in safe["building_id"].astype(int)
        if revealed.get(int(bid)) not in {"safe", "monument"}
    ]
    safe = safe[safe["building_id"].isin(openable)]
    if safe.empty:
        st.session_state.ms_message = {
            "kind": "info",
            "text": "No unused safe roofs left.",
        }
        return

    row = safe.sort_values("nearby_monuments_count").iloc[0]
    bid = int(row["building_id"])
    count = int(row["nearby_monuments_count"])
    if revealed.get(bid) == "flag":
        del revealed[bid]
    _reveal_safe_roof(gdf, bid)
    _log_event(bid, "joker")
    st.session_state.ms_joker_used = True
    st.session_state.ms_last_click = None
    st.session_state.ms_message = {
        "kind": "hint",
        "text": "Joker used. Safe roof revealed",
        "count": count,
    }
    _check_win(gdf)


@st.dialog("Joker", width="small")
def _hint_confirm_dialog() -> None:
    st.markdown(
        f"""
        <div class="hint-confirm">
          <div class="hint-confirm-ico">{_ico("hint", color=ORANGE, size=28)}</div>
          <p>Reveals one unused safe roof.</p>
          <p class="hint-confirm-cost">Once per round</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    yes, no = st.columns(2)
    with yes:
        if st.button(
            "Confirm", type="primary", use_container_width=True, key="ms_hint_yes"
        ):
            give_hint()
            st.rerun()
    with no:
        if st.button("Cancel", use_container_width=True, key="ms_hint_no"):
            st.rerun()


def _hearts(lives: int, max_lives: int, *, animate_loss: bool = False) -> str:
    bits = []
    for i in range(max_lives):
        if i < lives:
            heart = _ico("heart", color=ORANGE, size=22)
            bits.append(f'<span class="life-heart">{heart}</span>')
        elif animate_loss and i == lives:
            heart = _ico("heart", color=ORANGE, size=22)
            bits.append(
                f'<span class="life-heart life-pop-out">{heart}'
                f'<span class="life-minus">-1</span></span>'
            )
        else:
            heart = _ico("heart", color="#C5CDD8", size=22)
            bits.append(f'<span class="life-heart">{heart}</span>')
    return "".join(bits)


@st.dialog("Life lost", width="small")
def _life_lost_dialog() -> None:
    left = int(st.session_state.ms_lives)
    max_lives = int(_cfg()["lives"])
    st.markdown(
        f"""
        <div class="hint-confirm">
          <div class="lives lives-warn" style="justify-content:center;margin:0.4rem 0 0.8rem;">
            {_hearts(left, max_lives, animate_loss=True)}
          </div>
          <p>You hit a protected monument (BLfD).</p>
          <p class="hint-confirm-cost">Minus 1 life</p>
          <p>{left} {"life" if left == 1 else "lives"} left.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Continue", type="primary", use_container_width=True, key="ms_life_ack"):
        st.session_state.ms_life_lost_pending = False
        st.rerun()


@st.dialog("You won", width="small")
def _win_dialog() -> None:
    st.markdown(
        """
        <div class="hint-confirm">
          <p class="end-banner">CLEARED</p>
          <p>All safe roofs revealed. Bamberg heritage stayed intact.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    _end_buttons("win")


@st.dialog("Game over", width="small")
def _lose_dialog() -> None:
    max_lives = int(_cfg()["lives"])
    st.markdown(
        f"""
        <div class="hint-confirm">
          <div class="lives lives-dead" style="justify-content:center;margin:0.4rem 0 0.8rem;">
            {_hearts(0, max_lives, animate_loss=True)}
          </div>
          <p class="end-banner">GAME OVER</p>
          <p>No lives left. You hit a protected monument.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    _end_buttons("lose")


def _end_buttons(kind: str) -> None:
    again, results = st.columns(2)
    with again:
        if st.button("Play again", type="primary", use_container_width=True, key=f"ms_{kind}_again"):
            st.session_state.ms_end_pending = False
            st.session_state.ms_deal_pending = True
            st.rerun()
    with results:
        if st.button("See results", use_container_width=True, key=f"ms_{kind}_ack"):
            st.session_state.ms_end_pending = False
            st.session_state.ms_playing = False
            st.session_state.ms_analytics_open = True
            if st.session_state.get("ms_template_id"):
                st.session_state.ms_an_tpl = st.session_state.ms_template_id
            st.rerun()


def _tut_svg(body: str, *, w: int = 720, h: int = 300) -> str:
    return (
        f'<svg class="tut-svg" viewBox="0 0 {w} {h}" width="100%" '
        f'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'<rect width="{w}" height="{h}" fill="#EFE8D8"/>'
        f"{body}</svg>"
    )


def _tut_label(x: int, y: int, text: str, fill: str = BLUE) -> str:
    esc = html.escape(text)
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-family="IBM Plex Mono, monospace" '
        f'font-size="13" font-weight="700">{esc}</text>'
    )


def _tut_num(x: int, y: int, n: str, fill: str = "#FFFFFF") -> str:
    return (
        f'<text x="{x}" y="{y}" text-anchor="middle" dominant-baseline="middle" '
        f'fill="{fill}" font-family="IBM Plex Mono, monospace" font-size="24" '
        f'font-weight="700" stroke="#0B1F3A" stroke-width="0.5">{html.escape(n)}</text>'
    )


def _tutorial_scenes() -> list[dict]:
    hidden = f'fill="{BLUE}" fill-opacity="0.14" stroke="{WHITE}" stroke-width="3"'
    safe = f'fill="{ORANGE}" fill-opacity="0.82" stroke="{WHITE}" stroke-width="3"'
    mine = f'fill="{BLUE}" fill-opacity="0.92" stroke="{ORANGE}" stroke-width="3.6"'
    flag = f'fill="{ORANGE}" fill-opacity="0.38" stroke="{WHITE}" stroke-width="3.4"'

    scene_goal = _tut_svg(
        f"""
        <path d="M48 78 L178 52 L208 168 L52 186 Z" {hidden}/>
        <path d="M196 58 L352 42 L372 162 L204 172 Z" {hidden}/>
        <path d="M384 54 L548 78 L532 188 L372 164 Z" {hidden}/>
        <path d="M50 198 L206 182 L218 268 L48 278 Z" {hidden}/>
        <path d="M214 186 L368 174 L378 268 L216 274 Z" {hidden}/>
        <path d="M376 178 L528 198 L518 274 L378 266 Z" {hidden}/>
        <circle cx="276" cy="118" r="18" fill="{ORANGE}"/>
        <path d="M276 104 L286 136 L266 136 Z" fill="#FAF6EF"/>
        {_tut_label(560, 88, "Click a hidden roof")}
        {_tut_label(560, 110, "to inspect it")}
        {_tut_label(560, 210, "Goal: open every")}
        {_tut_label(560, 230, "safe roof")}
        """
    )
    scene_num = _tut_svg(
        f"""
        <path d="M58 70 L188 48 L210 178 L52 192 Z" {mine}/>
        <path d="M218 58 L392 44 L410 176 L214 184 Z" {safe}/>
        <path d="M420 62 L548 80 L536 192 L408 178 Z" {mine}/>
        <path d="M56 206 L208 192 L220 272 L50 278 Z" {hidden}/>
        <path d="M216 196 L404 186 L412 272 L218 276 Z" {hidden}/>
        {_tut_num(310, 118, "2")}
        {_tut_label(78, 128, "monument")}
        {_tut_label(448, 142, "monument")}
        {_tut_label(240, 32, "2 monuments within ~15 m")}
        {_tut_label(582, 92, "The number is")}
        {_tut_label(582, 114, "a warning, not")}
        {_tut_label(582, 136, "the roof itself")}
        """
    )
    scene_zero = _tut_svg(
        f"""
        <path d="M70 78 L200 56 L218 176 L64 188 Z" {safe}/>
        <path d="M226 62 L392 48 L406 176 L220 182 Z" {safe}/>
        <path d="M416 66 L568 88 L552 196 L404 178 Z" {safe}/>
        <path d="M68 200 L218 188 L228 272 L66 278 Z" {safe}/>
        <path d="M226 192 L400 182 L410 270 L228 274 Z" {safe}/>
        {_tut_num(136, 124, "1")}
        {_tut_num(312, 116, "0")}
        {_tut_num(484, 138, "1")}
        {_tut_num(144, 232, "1")}
        {_tut_num(316, 228, "1")}
        {_tut_label(560, 88, "0 = no monument")}
        {_tut_label(560, 110, "next door")}
        {_tut_label(560, 152, "Each click opens")}
        {_tut_label(560, 174, "only that roof")}
        """
    )
    scene_flag = _tut_svg(
        f"""
        <path d="M70 62 L240 42 L262 176 L58 190 Z" {flag}/>
        <path d="M274 56 L470 74 L452 198 L260 178 Z" {safe}/>
        <path d="M70 204 L258 188 L268 274 L62 278 Z" {hidden}/>
        <rect x="128" y="96" width="26" height="26" rx="3" fill="{ORANGE}" stroke="{WHITE}" stroke-width="2"/>
        <path d="M136 102 v14 M136 102 h12 l-3 5 3 5 H136" fill="none" stroke="#FAF6EF" stroke-width="2"/>
        {_tut_num(360, 124, "1")}
        {_tut_label(108, 42, "Flagged")}
        {_tut_label(300, 36, "Safe · 1 nearby")}
        {_tut_label(560, 88, "Flag when you")}
        {_tut_label(560, 110, "think it is a")}
        {_tut_label(560, 132, "monument")}
        {_tut_label(560, 174, "Reveal skips")}
        {_tut_label(560, 196, "flagged roofs")}
        """
    )
    scene_mine = _tut_svg(
        f"""
        <path d="M78 68 L268 44 L292 188 L68 206 Z" {mine}/>
        <path d="M308 58 L548 82 L528 208 L294 188 Z" {safe}/>
        {_tut_label(140, 136, "MINE")}
        {_tut_num(418, 128, "3")}
        <circle cx="132" cy="246" r="16" fill="{ORANGE}"/>
        <circle cx="176" cy="246" r="16" fill="{ORANGE}"/>
        <circle cx="220" cy="246" r="16" fill="#C5CDD8"/>
        {_tut_label(250, 252, "Costs 1 life")}
        {_tut_label(560, 88, "Open every safe")}
        {_tut_label(560, 110, "roof to win")}
        {_tut_label(560, 152, "Easy: full photo")}
        {_tut_label(560, 174, "Medium: faded")}
        {_tut_label(560, 196, "Hard: grey map")}
        """
    )
    return [
        {
            "title": "Roofs are the tiles",
            "text": (
                "Each outline is a real Bamberg building. Hidden roofs look empty. "
                "Click one in Reveal to inspect it. Clear every safe roof to finish the block."
            ),
            "svg": scene_goal,
        },
        {
            "title": "The number is a warning",
            "text": (
                "A safe roof shows how many monuments sit within about 15 m. "
                "1 or 2 is a mild warning. 3 or more means several protected roofs are close. "
                "Navy roofs in this picture are the mines."
            ),
            "svg": scene_num,
        },
        {
            "title": "Zero means clear neighbours",
            "text": (
                "A 0 means no monument sits next to that roof. "
                "Each click opens only the roof you selected — use the number to pick the next one."
            ),
            "svg": scene_zero,
        },
        {
            "title": "Flag suspected monuments",
            "text": (
                "Switch to Flag and click a roof to mark it. Reveal will not open a flagged roof, "
                "so you can lock a guess without losing a life."
            ),
            "svg": scene_flag,
        },
        {
            "title": "Monuments are mines",
            "text": (
                "Opening a monument costs one life. No lives left is game over. "
                "Easy shows a full satellite photo, Medium a faded one, Hard only the grey map."
            ),
            "svg": scene_mine,
        },
    ]


def _render_tutorial() -> None:
    scenes = _tutorial_scenes()
    step = int(st.session_state.get("ms_tutorial_step") or 0)
    step = max(0, min(step, len(scenes) - 1))
    st.session_state.ms_tutorial_step = step
    scene = scenes[step]

    top_l, top_r = st.columns([0.22, 0.78], vertical_alignment="center")
    with top_l:
        if st.button("← Back", use_container_width=True, key="ms_tut_back"):
            st.session_state.ms_tutorial_open = False
            st.rerun()
    with top_r:
        dots = "".join(
            f'<span class="{"on" if i <= step else ""}">{i + 1}</span>' for i in range(len(scenes))
        )
        st.markdown(
            f'<div class="panel-title" style="margin-bottom:0.15rem;">How to play</div>'
            f'<div class="tut-steps">{dots}</div>',
            unsafe_allow_html=True,
        )

    st.markdown(
        f'<div class="tut-board">{scene["svg"]}</div>'
        '<div class="tut-key">'
        '<span><i class="tk hidden"></i>Hidden</span>'
        '<span><i class="tk safe"></i>Safe revealed</span>'
        '<span><i class="tk mine"></i>Monument</span>'
        '<span><i class="tk num">2</i>Nearby monuments</span>'
        "</div>"
        f'<div class="tut-title">{html.escape(scene["title"])}</div>'
        f'<div class="tut-copy">{html.escape(scene["text"])}</div>',
        unsafe_allow_html=True,
    )

    prev_col, next_col = st.columns(2)
    with prev_col:
        if st.button(
            "Previous",
            use_container_width=True,
            key="ms_tut_prev",
            disabled=step <= 0,
        ):
            st.session_state.ms_tutorial_step = step - 1
            st.rerun()
    with next_col:
        if step >= len(scenes) - 1:
            if st.button("Start playing", type="primary", use_container_width=True, key="ms_tut_close"):
                st.session_state.ms_tutorial_open = False
                if not st.session_state.get("ms_playing"):
                    st.session_state.ms_difficulty = st.session_state.get("ms_diff_widget", st.session_state.ms_difficulty)
                    st.session_state.ms_deal_pending = True
                st.rerun()
        elif st.button("Next", type="primary", use_container_width=True, key="ms_tut_next"):
            st.session_state.ms_tutorial_step = step + 1
            st.rerun()


@st.cache_resource(show_spinner=False)
def _load_core_pool():
    return prepare_buildings()


def _render_lobby(pool) -> None:
    st.markdown(
        """
        <div class="panel-title">Monument Sweeper</div>
        <div class="panel-sub">
          Reveal every safe roof. Hidden monuments are mines.<br/>
          Difficulty changes how much of the satellite photo you can see.
        </div>
        """,
        unsafe_allow_html=True,
    )

    pick = render_picker("ms_diff_widget", default=st.session_state.ms_difficulty)

    cfg = DIFFICULTIES[pick]
    lo, hi = (int(round(100 * cfg["rate_range"][0])), int(round(100 * cfg["rate_range"][1])))
    sat = float(cfg["sat_opacity"])
    if sat <= 0:
        view = "grey map only"
    elif sat >= 1:
        view = "full satellite"
    else:
        view = f"satellite at {int(round(sat * 100))}% opacity"

    st.markdown(
        f"""
        <div class="you-start">You will start on <span>{pick}</span></div>
        <div class="hint-box">
          <div class="stat-label">{pick.upper()} {bars_html(pick, mini=True)}</div>
          <div class="diff-blurb">{cfg["blurb"]}</div>
          <div class="diff-meta">
            {view} · {cfg["lives"]} {"life" if cfg["lives"] == 1 else "lives"} ·
            {cfg["size_range"][0]} to {cfg["size_range"][1]} buildings ·
            {lo} to {hi}% monuments hidden
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("Start session", type="primary", use_container_width=True, key="ms_lobby_start"):
        st.session_state.ms_difficulty = pick
        _deal_new_zone(pool)
        st.rerun()
    if st.button("Analytics", use_container_width=True, key="ms_lobby_analytics"):
        st.session_state.ms_analytics_open = True
        st.rerun()


def render() -> None:
    _init_state()
    # plain link instead of st.link_button, which always opens a new tab; keeps the hub session (sid)
    st.markdown(
        f'<a href="http://127.0.0.1:8501/?sid={st.query_params.get("sid", "")}" target="_self" style="display:inline-block;'
        'padding:0.25rem 0.75rem;border:1px solid rgba(49,51,63,0.2);border-radius:0.5rem;color:inherit;'
        'text-decoration:none;margin-bottom:1rem">Back to hub</a>',
        unsafe_allow_html=True,
    )

    if st.session_state.get("ms_tutorial_open"):
        wrap, _ = st.columns([0.88, 0.12])
        with wrap:
            _render_tutorial()
        return

    if st.session_state.get("ms_analytics_open"):
        analytics.render()
        return

    with st.spinner("Loading historic-core GIS pool…"):
        pool = _load_core_pool()

    if st.session_state.pop("ms_deal_pending", False):
        _deal_new_zone(pool)

    if not st.session_state.ms_playing or st.session_state.ms_cluster is None:
        wrap, _ = st.columns([0.92, 0.08])
        with wrap:
            _render_lobby(pool)
        return

    cfg = _cfg()
    max_lives = int(cfg["lives"])
    difficulty = st.session_state.ms_difficulty

    gdf = st.session_state.ms_cluster
    n_buildings = len(gdf)
    n_monuments = int(gdf["is_monument"].astype(bool).sum())
    n_safe = _n_safe(gdf)
    cleared = _cleared_count()
    flags = _flag_count()
    place = _zone_context(gdf)
    distances = _place_distances(place["lat"], place["lon"])

    if st.session_state.get("ms_life_lost_pending"):
        _life_lost_dialog()
    elif st.session_state.get("ms_end_pending") and st.session_state.ms_won:
        _win_dialog()
    elif st.session_state.get("ms_end_pending") and st.session_state.ms_game_over:
        _lose_dialog()

    left, right = st.columns([0.34, 0.66], gap="large")

    with left:
        if st.button("Back", use_container_width=True, key="ms_back"):
            reset_game()
            st.rerun()
        st.markdown(
            f"""
            <div class="panel-title">Monument Sweeper</div>
            <div class="panel-sub">Reveal all <b>{n_safe}</b> safe roofs. Monuments stay hidden.</div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(badge_html(difficulty), unsafe_allow_html=True)

        st.markdown(
            f"""
            <div class="stat-label">CLEARED</div>
            <div class="stat-value">{cleared} / {n_safe} <span class="muted">safe roofs</span></div>
            """,
            unsafe_allow_html=True,
        )
        st.progress(min(cleared / max(n_safe, 1), 1.0))

        hit = sum(1 for s in st.session_state.ms_revealed.values() if s == "monument")
        mines_left = max(0, n_monuments - flags - hit)
        st.markdown(
            f"""
            <div class="stat-label" style="margin-top:0.85rem;">Monuments (Mines)</div>
            <div class="stat-value">{mines_left} <span class="muted">remaining · {n_monuments} total</span></div>
            """,
            unsafe_allow_html=True,
        )

        lives = st.session_state.ms_lives
        heart_class = "lives-ok" if lives > 1 else ("lives-warn" if lives == 1 else "lives-dead")
        st.markdown(
            f"""
            <div class="stat-label" style="margin-top:1.2rem;">LIVES</div>
            <div class="lives {heart_class}">{_hearts(lives, max_lives, animate_loss=bool(st.session_state.get("ms_life_lost_pending") or st.session_state.ms_game_over))}</div>
            """,
            unsafe_allow_html=True,
        )

        tool = st.session_state.get("ms_tool") or "reveal"
        t1, t2 = st.columns(2)
        with t1:
            if st.button(
                "Reveal",
                use_container_width=True,
                type="primary" if tool == "reveal" else "secondary",
                key="ms_tool_reveal",
                disabled=_board_locked(),
            ):
                st.session_state.ms_tool = "reveal"
                st.rerun()
        with t2:
            if st.button(
                "Flag",
                use_container_width=True,
                type="primary" if tool == "flag" else "secondary",
                key="ms_tool_flag",
                disabled=_board_locked(),
            ):
                st.session_state.ms_tool = "flag"
                st.rerun()

        landmark_row = ""
        if place.get("landmark"):
            landmark_row = (
                f'<div class="zone-mark">{_ico("landmark", color="#8b939e", size=13)} '
                f'{html.escape(str(place["landmark"]))}</div>'
            )
        st.markdown(
            (
                '<div class="zone-card"><div class="zone-head">'
                f'<div class="zone-pin">{_ico("pin", color=ORANGE, size=22)}</div>'
                "<div>"
                f'<div class="zone-district">{html.escape(place["district"])}</div>'
                f'<div class="zone-street">{html.escape(place["street"])}</div>'
                f"{landmark_row}"
                "</div></div>"
                '<div class="zone-stats">'
                '<div class="zone-chip" title="Buildings in zone">'
                f'{_ico("home", color="#e8eaed", size=16)}<b>{n_buildings}</b></div>'
                '<div class="zone-chip" title="Hidden monuments">'
                f'{_ico("landmark", color=ORANGE, size=16)}<b>{n_monuments}</b></div>'
                "</div></div>"
            ),
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div class="mini-kicker">Bamberg {html.escape(place["district"])}</div>',
            unsafe_allow_html=True,
        )
        locator = _build_locator_map(gdf, place)
        st_folium(
            locator,
            width=None,
            height=180,
            returned_objects=[],
            key=f"ms_locator_{st.session_state.ms_round_id}",
        )

        dist_rows = "".join(
            f"<tr><td>{html.escape(name)}</td>"
            f"<td>{html.escape(_format_distance(meters))}</td></tr>"
            for name, meters in distances
        )
        st.markdown(
            f"""
            <div class="mini-kicker">Straight line</div>
            <table class="dist-list">{dist_rows}</table>
            """,
            unsafe_allow_html=True,
        )

        can_hint = not _board_locked() and not st.session_state.ms_joker_used
        if st.button(
            "Joker",
            key="ms_hint_open",
            use_container_width=True,
            disabled=not can_hint,
        ):
            _hint_confirm_dialog()

        msg = st.session_state.ms_message
        if msg:
            if msg["kind"] == "safe":
                n = msg.get("count", 0)
                color = _count_color(n)
                st.markdown(
                    f"""
                    <div class="toast toast-ok">
                      {html.escape(msg["text"])}<br/>
                      <span style="color:{color}; font-size:1.35rem; font-weight:700;">
                        {n} monument{"s" if n != 1 else ""} nearby
                      </span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            elif msg["kind"] == "hint":
                n = msg.get("count", 0)
                color = _count_color(n)
                st.markdown(
                    f"""
                    <div class="toast toast-ok">
                      {_ico("hint", color=ORANGE, size=16)} {html.escape(msg["text"])}<br/>
                      <span style="color:{color}; font-size:1.2rem; font-weight:700;">
                        {n} nearby
                      </span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            elif msg["kind"] == "denied":
                st.markdown(
                    f"""
                    <div class="toast toast-bad">
                      <div class="denied-stamp">MINE</div>
                      {html.escape(msg["text"])}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.info(msg["text"])

        if st.button(
            "New round",
            key="ms_new_session",
            use_container_width=True,
            type="primary",
            disabled=_board_locked(),
        ):
            _deal_new_zone(pool)
            st.rerun()

    with right:
        st.markdown(
            f'<div class="map-caption">{html.escape(place["district"])} {html.escape(place["street"])}</div>',
            unsafe_allow_html=True,
        )
        fmap = _build_map(gdf, place)
        map_key = (
            f"monument_sweeper_map_{st.session_state.ms_round_id}_"
            f"{st.session_state.ms_click_index}_{st.session_state.get('ms_tool', 'reveal')}"
        )
        if st.session_state.get("ms_map_key") != map_key:
            st.session_state.ms_map_key = map_key
            st.session_state.ms_last_click = None
        out = st_folium(
            fmap,
            width=None,
            height=680,
            returned_objects=["last_clicked"],
            key=map_key,
        )

        if out and out.get("last_clicked"):
            lat = out["last_clicked"]["lat"]
            lon = out["last_clicked"]["lng"]
            last_before = st.session_state.ms_last_click
            _handle_click(gdf, lat, lon)
            if st.session_state.ms_last_click != last_before:
                st.rerun()

        tut_col, _ = st.columns([0.32, 0.68])
        with tut_col:
            if st.button(
                "How to play",
                key="ms_map_tutorial",
                disabled=_board_locked(),
            ):
                st.session_state.ms_tutorial_open = True
                st.session_state.ms_tutorial_step = 0
                st.rerun()
