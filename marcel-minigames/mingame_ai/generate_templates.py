"""Build 3 street-block grid templates per difficulty. Run from the project root:

    python mingame_ai/generate_templates.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT = Path(__file__).resolve().parent.parent
if str(_PROJECT) not in sys.path:
    sys.path.insert(0, str(_PROJECT))

import numpy as np

from backend.gis_engine import (
    MIN_BUILDING_AREA_M2,
    TEMPLATE_FOLDERS,
    TEMPLATES_DIR,
    playable_pool,
    prepare_buildings,
    sample_block_cluster,
)

DIFFICULTY_GRIDS = {
    "Easy": {"size_range": (16, 22), "rate_range": (0.10, 0.14)},
    "Medium": {"size_range": (24, 32), "rate_range": (0.16, 0.22)},
    "Hard": {"size_range": (34, 44), "rate_range": (0.22, 0.30)},
}

N_TEMPLATES = 3
MAX_OVERLAP = 0.68
MIN_CENTER_M = 40.0
KEEP_COLS = ["building_id", "is_monument", "nearby_monuments_count", "geometry"]


def _ids(gdf) -> set[int]:
    return set(gdf["building_id"].astype(int).tolist())


def _jaccard(a: set[int], b: set[int]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def _min_area(gdf) -> float:
    metric = gdf.to_crs("EPSG:25832")
    return float(metric.geometry.area.min())


def _center_xy(gdf) -> np.ndarray:
    c = gdf.to_crs("EPSG:25832").geometry.union_all().centroid
    return np.array([float(c.x), float(c.y)])


def build_templates() -> None:
    pool = playable_pool(prepare_buildings(force=True))
    rng = np.random.default_rng(20260921)
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

    for difficulty, folder_name in TEMPLATE_FOLDERS.items():
        cfg = DIFFICULTY_GRIDS[difficulty]
        out_dir = TEMPLATES_DIR / folder_name
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.glob("*.geojson"):
            old.unlink()
        kept_ids: list[set[int]] = []
        kept_xy: list[np.ndarray] = []
        attempts = 0
        n = 0
        while n < N_TEMPLATES and attempts < 400:
            attempts += 1
            try:
                cluster = sample_block_cluster(
                    pool,
                    rng=rng,
                    size_range=cfg["size_range"],
                    rate_range=cfg["rate_range"],
                )
            except RuntimeError:
                continue
            if _min_area(cluster) < MIN_BUILDING_AREA_M2:
                continue
            ids = _ids(cluster)
            overlap_lim = MAX_OVERLAP if n < 2 else 0.88
            if any(_jaccard(ids, prev) > overlap_lim for prev in kept_ids):
                continue
            xy = _center_xy(cluster)
            if n < 2 and any(float(np.linalg.norm(xy - prev)) < MIN_CENTER_M for prev in kept_xy):
                continue
            cols = [c for c in KEEP_COLS if c in cluster.columns]
            path = out_dir / f"{n + 1:02d}.geojson"
            cluster[cols].to_file(path, driver="GeoJSON")
            kept_ids.append(ids)
            kept_xy.append(xy)
            n += 1
            print(
                f"{difficulty:6} {path.name}  buildings={len(cluster)}  "
                f"monuments={int(cluster['is_monument'].sum())}  "
                f"min_m2={_min_area(cluster):.1f}"
            )
        if n < N_TEMPLATES:
            raise RuntimeError(
                f"Only built {n} of {N_TEMPLATES} templates for {difficulty} "
                f"after {attempts} attempts."
            )


if __name__ == "__main__":
    build_templates()
