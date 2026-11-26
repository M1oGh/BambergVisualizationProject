"""
GIS engine for Monument Sweeper.

Loads buildings + monuments GeoJSON, flags monument / heritage footprints
in the Lange Straße · Grüner Markt historic core, then samples a balanced
per-round building cluster (Minesweeper-style density).
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point, box

# Project paths: this file lives in backend/, templates live with Monument Sweeper.
BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
BUILDINGS_PATH = DATA_DIR / "buildings.geojson"
MONUMENTS_PATH = DATA_DIR / "monuments.geojson"
CACHE_PATH = DATA_DIR / "buildings_prepared.geojson"

# Metric CRS for Bamberg (UTM zone 32N)
METRIC_CRS = "EPSG:25832"
GEOGRAPHIC_CRS = "EPSG:4326"

# Dense historic core: Lange Straße / Grüner Markt (Inselstadt)
HISTORIC_CORE_BBOX = {
    "minx": 10.8855,
    "miny": 49.8905,
    "maxx": 10.8905,
    "maxy": 49.8940,
}

NEARBY_BUFFER_METERS = 15.0
SIMPLIFY_TOLERANCE_METERS = 1.0
# Drop sheds, slivers and overlay crumbs so roofs stay clickable.
MIN_BUILDING_AREA_M2 = 40.0

# Per-round cluster balancing
CLUSTER_SIZE_RANGE = (40, 60)
MONUMENT_RATE_RANGE = (0.20, 0.25)
# Touch + narrow alleys, not across streets (~6–12 m in the historic core).
BLOCK_BUFFER_METERS = 4.0

TEMPLATE_FOLDERS = {"Easy": "Easy", "Medium": "medium", "Hard": "hard"}
TEMPLATES_DIR = PROJECT_DIR / "mingame_ai" / "Templates"


def _ensure_crs(gdf: gpd.GeoDataFrame, crs: str = GEOGRAPHIC_CRS) -> gpd.GeoDataFrame:
    if gdf.crs is None:
        return gdf.set_crs(crs)
    if str(gdf.crs) != crs:
        return gdf.to_crs(crs)
    return gdf


def _clip_to_historic_core(buildings: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Keep complete footprints in the Lange Straße / Grüner Markt box.

    Buildings that straddle the box stay whole. Never slice polygons.
    """
    buildings = _ensure_crs(buildings, GEOGRAPHIC_CRS)
    clip_poly = box(
        HISTORIC_CORE_BBOX["minx"],
        HISTORIC_CORE_BBOX["miny"],
        HISTORIC_CORE_BBOX["maxx"],
        HISTORIC_CORE_BBOX["maxy"],
    )
    clip_m = gpd.GeoSeries([clip_poly], crs=GEOGRAPHIC_CRS).to_crs(METRIC_CRS).iloc[0]
    metric = buildings.to_crs(METRIC_CRS)
    geom = metric.geometry
    orig_area = geom.area.replace(0, np.nan)
    frac_inside = geom.intersection(clip_m).area / orig_area
    centroid_in = geom.centroid.within(clip_m)
    keep = centroid_in.fillna(False) | (frac_inside.fillna(0) >= 0.5)
    out = buildings.loc[keep].copy()
    return out[out.geometry.notna() & ~out.geometry.is_empty]


def _heritage_mask(gdf: gpd.GeoDataFrame) -> pd.Series:
    """True where OSM attributes mark protected / BLfD heritage buildings."""
    mask = pd.Series(False, index=gdf.index)
    if "ref:BLfD" in gdf.columns:
        vals = gdf["ref:BLfD"].astype(str).str.strip()
        mask |= gdf["ref:BLfD"].notna() & ~vals.isin(["", "nan", "None"])
    if "heritage" in gdf.columns:
        vals = gdf["heritage"].astype(str).str.strip()
        mask |= gdf["heritage"].notna() & ~vals.isin(["", "nan", "None"])
    if "heritage:operator" in gdf.columns:
        op = gdf["heritage:operator"].astype(str).str.lower()
        mask |= op.str.contains("blfd", na=False)
    return mask.fillna(False)


def _count_nearby_monument_buildings(
    buildings_m: gpd.GeoDataFrame, buffer_m: float
) -> pd.Series:
    """For each safe building, count monument buildings within buffer_m."""
    counts = pd.Series(0, index=buildings_m.index, dtype=int)
    safe_mask = ~buildings_m["is_monument"].astype(bool)
    mon = buildings_m.loc[~safe_mask, ["building_id", "geometry"]].rename(
        columns={"building_id": "mon_building_id"}
    )
    if not safe_mask.any() or mon.empty:
        return counts

    safe = buildings_m.loc[safe_mask, ["building_id", "geometry"]].copy()
    buffered = safe.copy()
    buffered["geometry"] = buffered.geometry.buffer(buffer_m)

    joined = gpd.sjoin(buffered, mon, how="inner", predicate="intersects")
    if joined.empty:
        return counts

    joined = joined[joined["building_id"] != joined["mon_building_id"]]
    by_id = joined.groupby("building_id")["mon_building_id"].nunique()
    mapped = buildings_m.loc[safe_mask, "building_id"].map(by_id).fillna(0).astype(int)
    counts.loc[safe_mask] = mapped.values
    return counts


def prepare_buildings(
    buildings_path: Path = BUILDINGS_PATH,
    monuments_path: Path = MONUMENTS_PATH,
    force: bool = False,
) -> gpd.GeoDataFrame:
    """
    Build the historic-core pool:
      1. Keep complete footprints in Lange Straße / Grüner Markt (no slicing)
      2. Flag is_monument via monuments.geojson intersection OR BLfD/heritage attrs
      3. Count nearby monument buildings (15 m buffer)
      4. Cache for fast reloads
    """
    if CACHE_PATH.exists() and not force:
        return _ensure_crs(gpd.read_file(CACHE_PATH), GEOGRAPHIC_CRS)

    if not buildings_path.exists():
        raise FileNotFoundError(f"Missing buildings file: {buildings_path}")
    if not monuments_path.exists():
        raise FileNotFoundError(f"Missing monuments file: {monuments_path}")

    buildings = gpd.read_file(buildings_path)
    monuments = gpd.read_file(monuments_path)

    buildings = _ensure_crs(buildings, GEOGRAPHIC_CRS)
    monuments = _ensure_crs(monuments, GEOGRAPHIC_CRS)

    buildings = buildings[buildings.geometry.notna() & ~buildings.geometry.is_empty].copy()
    monuments = monuments[monuments.geometry.notna() & ~monuments.geometry.is_empty].copy()
    buildings["geometry"] = buildings.geometry.buffer(0)
    monuments["geometry"] = monuments.geometry.buffer(0)

    buildings = _clip_to_historic_core(buildings)
    if buildings.empty:
        raise RuntimeError("No buildings found inside the historic-core play area.")

    buildings = buildings.reset_index(drop=True)
    buildings["building_id"] = buildings.index.astype(int)

    buildings_m = buildings.to_crs(METRIC_CRS)
    monuments_m = monuments.to_crs(METRIC_CRS)

    monument_hits = gpd.sjoin(
        buildings_m[["building_id", "geometry"]],
        monuments_m[["geometry"]],
        how="inner",
        predicate="intersects",
    )
    intersect_ids = set(monument_hits["building_id"].unique())
    heritage_ids = set(buildings.loc[_heritage_mask(buildings), "building_id"].astype(int))
    buildings_m["is_monument"] = buildings_m["building_id"].isin(intersect_ids | heritage_ids)

    buildings_m["nearby_monuments_count"] = _count_nearby_monument_buildings(
        buildings_m, NEARBY_BUFFER_METERS
    )

    buildings_m["geometry"] = buildings_m.geometry.simplify(
        SIMPLIFY_TOLERANCE_METERS, preserve_topology=True
    )
    result = buildings_m.to_crs(GEOGRAPHIC_CRS)

    keep_cols = ["building_id", "is_monument", "nearby_monuments_count", "geometry"]
    if "name" in result.columns:
        keep_cols.insert(1, "name")
    result = result[keep_cols].copy()

    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    result.to_file(CACHE_PATH, driver="GeoJSON")
    return result


def sample_block_cluster(
    pool: gpd.GeoDataFrame,
    *,
    rng: np.random.Generator | None = None,
    size_range: tuple[int, int] = CLUSTER_SIZE_RANGE,
    rate_range: tuple[float, float] = MONUMENT_RATE_RANGE,
) -> gpd.GeoDataFrame:
    """Grow a compact block via touching roofs. Does not jump across streets."""
    if rng is None:
        rng = np.random.default_rng()

    pool = playable_pool(_ensure_crs(pool, GEOGRAPHIC_CRS)).reset_index(drop=True)
    adj = building_adjacency(pool, buffer_m=BLOCK_BUFFER_METERS)
    ids = pool["building_id"].astype(int).to_numpy()
    is_mon = pool["is_monument"].astype(bool).to_numpy()
    by_id = {int(i): n for n, i in enumerate(ids)}
    mon_ids = [int(i) for i, flag in zip(ids, is_mon) if flag]
    if not mon_ids:
        raise RuntimeError("No monument seeds for a block cluster.")

    min_n, max_n = int(size_range[0]), int(size_range[1])
    lo_rate, hi_rate = float(rate_range[0]), float(rate_range[1])

    for _ in range(120):
        seed = int(rng.choice(mon_ids))
        prefer = set(mon_ids) if hi_rate >= 0.28 else set()
        order = _bfs_block(seed, adj, max_n, prefer=prefer)
        if len(order) < min_n:
            continue
        target_n = int(rng.integers(min_n, min(max_n, len(order)) + 1))
        chosen = order[:target_n]
        n_mon = sum(1 for bid in chosen if is_mon[by_id[bid]])
        rate = n_mon / max(len(chosen), 1)
        if rate < lo_rate or rate > hi_rate:
            continue
        cluster = pool[pool["building_id"].isin(chosen)].copy()
        return _finalize_cluster(cluster)

    raise RuntimeError("Could not grow a street-block cluster in range.")


def _bfs_block(
    seed: int,
    adj: dict[int, list[int]],
    limit: int,
    prefer: set[int] | None = None,
) -> list[int]:
    prefer = prefer or set()
    seen = {int(seed)}
    order = [int(seed)]
    hot: list[int] = []
    cold: list[int] = [int(seed)]
    while (hot or cold) and len(order) < limit:
        cur = hot.pop(0) if hot else cold.pop(0)
        for nb in adj.get(cur, []):
            nb = int(nb)
            if nb in seen:
                continue
            seen.add(nb)
            order.append(nb)
            (hot if nb in prefer else cold).append(nb)
            if len(order) >= limit:
                break
    return order


def sample_round_cluster(
    pool: gpd.GeoDataFrame,
    *,
    rng: np.random.Generator | None = None,
    size_range: tuple[int, int] = CLUSTER_SIZE_RANGE,
    rate_range: tuple[float, float] = MONUMENT_RATE_RANGE,
) -> gpd.GeoDataFrame:
    """
    Sample a cohesive 40–60 building cluster with ~20–25% monuments.

    Seeded on a random monument building, then takes the spatially nearest
    monuments and safe buildings so the active zone stays compact.
    """
    if rng is None:
        rng = np.random.default_rng()

    pool = playable_pool(_ensure_crs(pool, GEOGRAPHIC_CRS))
    metric = pool.to_crs(METRIC_CRS)

    mon_idx = np.flatnonzero(metric["is_monument"].to_numpy())
    safe_idx = np.flatnonzero(~metric["is_monument"].to_numpy())
    if len(mon_idx) == 0 or len(safe_idx) == 0:
        raise RuntimeError("Historic core pool lacks monuments or safe buildings.")

    target_n = int(rng.integers(size_range[0], size_range[1] + 1))
    target_rate = float(rng.uniform(rate_range[0], rate_range[1]))
    n_mon = int(round(target_n * target_rate))
    n_mon = min(max(n_mon, 1), len(mon_idx))
    n_safe = target_n - n_mon
    if n_safe > len(safe_idx):
        n_safe = len(safe_idx)
        n_mon = min(target_n - n_safe, len(mon_idx))
    if n_safe < 1:
        raise RuntimeError("Not enough safe buildings to build a playable cluster.")

    coords = np.array([[geom.centroid.x, geom.centroid.y] for geom in metric.geometry])
    seed = int(rng.choice(mon_idx))
    dist = np.linalg.norm(coords - coords[seed], axis=1)

    mon_order = mon_idx[np.argsort(dist[mon_idx])]
    safe_order = safe_idx[np.argsort(dist[safe_idx])]
    pick = np.concatenate([mon_order[:n_mon], safe_order[:n_safe]])

    cluster = pool.iloc[pick].copy()
    return _finalize_cluster(cluster)


def playable_pool(
    pool: gpd.GeoDataFrame, min_area_m2: float = MIN_BUILDING_AREA_M2
) -> gpd.GeoDataFrame:
    """Keep footprints large enough to click on the play map."""
    pool = _ensure_crs(pool, GEOGRAPHIC_CRS)
    metric = pool.to_crs(METRIC_CRS)
    areas = metric.geometry.area.to_numpy()
    keep = areas >= float(min_area_m2)
    out = pool.loc[keep].copy()
    if out.empty:
        raise RuntimeError("No playable buildings left after the area filter.")
    return out


def templates_root() -> Path:
    """Grid templates live in mingame_ai/Templates."""
    return TEMPLATES_DIR


def load_random_template(
    difficulty: str,
    *,
    rng: np.random.Generator | None = None,
    exclude: str | None = None,
) -> tuple[gpd.GeoDataFrame, str]:
    """Load one predefined grid. Returns (cluster, template_id like easy-01)."""
    if rng is None:
        rng = np.random.default_rng()
    folder_name = TEMPLATE_FOLDERS.get(difficulty, "medium")
    folder = templates_root() / folder_name
    files = sorted(folder.glob("*.geojson"))
    if not files:
        raise FileNotFoundError(f"No templates in {folder}")
    slug = difficulty.lower()
    choices = [p for p in files if f"{slug}-{p.stem}" != exclude] or files
    path = choices[int(rng.integers(0, len(choices)))]
    cluster = _ensure_crs(gpd.read_file(path), GEOGRAPHIC_CRS)
    cluster = playable_pool(cluster)
    template_id = f"{slug}-{path.stem}"
    return _finalize_cluster(cluster), template_id


def load_template_by_id(template_id: str) -> gpd.GeoDataFrame:
    """Load easy-01 / medium-02 / hard-03 from the Templates folder."""
    difficulty, stem = template_id.split("-", 1)
    key = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}.get(difficulty, "Medium")
    folder = templates_root() / TEMPLATE_FOLDERS[key]
    path = folder / f"{stem}.geojson"
    cluster = _ensure_crs(gpd.read_file(path), GEOGRAPHIC_CRS)
    cluster = playable_pool(cluster)
    return _finalize_cluster(cluster)


def nearby_neighbors(
    gdf: gpd.GeoDataFrame, buffer_m: float = NEARBY_BUFFER_METERS
) -> dict[int, list[int]]:
    """Buildings within the minesweeper number radius (default 15 m)."""
    return building_adjacency(gdf, buffer_m=buffer_m)


def building_adjacency(
    gdf: gpd.GeoDataFrame, buffer_m: float = 1.25
) -> dict[int, list[int]]:
    """Undirected neighbors: footprints that actually touch (tiny buffer for GIS gaps)."""
    metric = _ensure_crs(gdf, GEOGRAPHIC_CRS).to_crs(METRIC_CRS)
    work = metric[["building_id", "geometry"]].copy()
    work["building_id"] = work["building_id"].astype(int)
    buffered = work.copy()
    buffered["geometry"] = buffered.geometry.buffer(buffer_m)
    left = buffered.rename(columns={"building_id": "src"})
    right = work.rename(columns={"building_id": "dst"})
    joined = gpd.sjoin(left, right, how="inner", predicate="intersects")
    joined = joined[joined["src"] != joined["dst"]]
    adj: dict[int, list[int]] = {int(i): [] for i in work["building_id"]}
    if joined.empty:
        return adj
    for src, dst in zip(joined["src"].astype(int), joined["dst"].astype(int)):
        adj[src].append(dst)
    for src, nbs in adj.items():
        adj[src] = list(dict.fromkeys(nbs))
    return adj


def map_center(gdf: gpd.GeoDataFrame) -> tuple[float, float]:
    """Return (lat, lon) center for Folium."""
    minx, miny, maxx, maxy = gdf.total_bounds
    return (float((miny + maxy) / 2), float((minx + maxx) / 2))


def _finalize_cluster(cluster: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Stable ids, boolean mines, and nearby counts for the active grid."""
    cluster = cluster.copy()
    cluster["building_id"] = cluster["building_id"].astype(int)
    cluster["is_monument"] = cluster["is_monument"].astype(bool)
    if cluster["building_id"].duplicated().any():
        cluster = cluster.drop_duplicates(subset="building_id", keep="first")
    cluster_m = cluster.to_crs(METRIC_CRS)
    cluster_m["nearby_monuments_count"] = _count_nearby_monument_buildings(
        cluster_m, NEARBY_BUFFER_METERS
    )
    cluster = cluster_m.to_crs(GEOGRAPHIC_CRS)
    cluster["building_id"] = cluster["building_id"].astype(int)
    cluster["nearby_monuments_count"] = cluster["nearby_monuments_count"].astype(int)
    return cluster.reset_index(drop=True)


def _smallest_building_id(gdf: gpd.GeoDataFrame, candidate_ids) -> int:
    """Prefer the smallest footprint when roofs overlap at a click."""
    subset = gdf[gdf["building_id"].isin(list(candidate_ids))].copy()
    if subset.empty:
        return int(next(iter(candidate_ids)))
    if len(subset) == 1:
        return int(subset.iloc[0]["building_id"])
    areas = subset.to_crs(METRIC_CRS).geometry.area
    return int(subset.loc[areas.idxmin(), "building_id"])


def find_building_at_point(
    gdf: gpd.GeoDataFrame, lat: float, lon: float
) -> gpd.GeoDataFrame:
    """Point-in-polygon lookup for a map click (lon, lat in WGS84)."""
    pt = gpd.GeoDataFrame(geometry=[Point(lon, lat)], crs=GEOGRAPHIC_CRS)
    hits = gpd.sjoin(pt, gdf, how="inner", predicate="within")
    if hits.empty:
        gdf_m = gdf.to_crs(METRIC_CRS)
        pt_m = pt.to_crs(METRIC_CRS)
        joined = gpd.sjoin_nearest(pt_m, gdf_m, how="left", max_distance=3.0)
        if joined.empty or pd.isna(joined.iloc[0].get("building_id", float("nan"))):
            return gdf.iloc[0:0]
        bid = int(joined.iloc[0]["building_id"])
        return gdf[gdf["building_id"] == bid]
    ids = hits["building_id"].astype(int).unique().tolist()
    bid = _smallest_building_id(gdf, ids)
    return gdf[gdf["building_id"] == bid]
