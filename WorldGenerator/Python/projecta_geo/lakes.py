"""Lake beds: lakes, ponds and reservoirs get a bed below their water surface.

Copernicus is a surface model: over standing water it records the flat water surface, so the terrain inside a lake sits exactly at
the lake's level and the flat water mesh (tiler.py) lies flush with the ground. In the engine that shows as patchy, glaring, sand-coloured
flats instead of a lake. Here the terrain inside each standing-water polygon is lowered to BED_DEPTH_M below the lake level, blending in
over SHORE_M from the shoreline, so the whole (real) outline reads as water.

Real: the outline (OSM) and the level (the DEM's water surface at the polygon's deepest interior point, as before).
Designed: the depth (no bathymetry is available). The levels are written to water_levels.json so the tiler uses the level from before
carving.
"""
from __future__ import annotations

import json

import numpy as np
import pyogrio
from rasterio.features import rasterize
from rasterio.windows import from_bounds
from scipy import ndimage

from .terrain import sample_bilinear

BED_DEPTH_M = 1.5
SHORE_M = 15.0
SHORE_DROP_M = 0.15     # water surface this far below the low shoreline
SKIP = {"intermittent", "wastewater", "ditch", "drain", "river", "canal", "stream", "lock", "riverbank"}


def standing_level_m(geom, dem, tf) -> float:
    """The DEM at the deepest interior point (pole of inaccessibility) of the largest part: the flat water surface."""
    from shapely.ops import polylabel
    parts = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    parts = [p for p in parts if p.geom_type == "Polygon" and not p.is_empty]
    if not parts:
        return float("nan")
    big = max(parts, key=lambda q: q.area)
    c = polylabel(big, tolerance=5.0)
    r = 10.0
    zs = [sample_bilinear(dem, tf, [c.x + dx], [c.y + dy])[0] for dx in (-r, 0.0, r) for dy in (-r, 0.0, r)]
    level = float(np.median(zs))
    # The interior point can land on trees, a bund or a building in the surface model, which put the water above its own banks
    # (a floating sheet). The water is never higher than the low part of its shoreline.
    ring = big.exterior.segmentize(10.0)
    xy = np.asarray(ring.coords)[:, :2]
    shore = sample_bilinear(dem, tf, xy[:, 0], xy[:, 1])
    return min(level, float(np.percentile(shore, 15)) - SHORE_DROP_M)


def carve_lakes(dem: np.ndarray, sea: np.ndarray, transform, res_m: float, osm_gpkg, levels_path) -> tuple[np.ndarray, dict]:
    wa = pyogrio.read_dataframe(osm_gpkg, layer="water_areas")
    kinds = wa["kind"].astype(str).str.lower()
    wa = wa[~kinds.isin(SKIP)].reset_index(drop=True)
    out = dem.copy()
    levels, n_carved, px = {}, 0, 0
    H, W = dem.shape
    for row in wa.itertuples():
        g = row.geometry
        if g is None or g.is_empty:
            continue
        level = standing_level_m(g, dem, transform)
        if not np.isfinite(level):
            continue
        levels[f"{row.osm_type}/{int(row.osm_id)}"] = round(level, 3)
        win = from_bounds(*g.bounds, transform=transform).round_offsets().round_lengths()
        r0, c0 = max(int(win.row_off) - 2, 0), max(int(win.col_off) - 2, 0)
        r1, c1 = min(int(win.row_off + win.height) + 3, H), min(int(win.col_off + win.width) + 3, W)
        if r1 <= r0 or c1 <= c0:
            continue
        wtf = transform * transform.translation(c0, r0)
        mask = rasterize([g], out_shape=(r1 - r0, c1 - c0), transform=wtf, fill=0, default_value=1, dtype="uint8").astype(bool)
        mask &= ~sea[r0:r1, c0:c1]
        if not mask.any():
            continue
        inside = ndimage.distance_transform_edt(mask) * res_m
        t = np.clip(inside / SHORE_M, 0.0, 1.0)
        t = t * t * (3.0 - 2.0 * t)
        target = (level - BED_DEPTH_M * t).astype(np.float32)
        sub = out[r0:r1, c0:c1]
        sub[mask] = np.minimum(sub[mask], target[mask])
        n_carved += 1
        px += int(mask.sum())
    with open(levels_path, "w", encoding="utf-8") as f:
        json.dump({"note": "standing-water levels (m, DEM datum) measured before carving lake beds; see lakes.py", "levels": levels}, f)
    return out, {"lakes_carved": n_carved, "bed_pixels": px, "bed_depth_m": BED_DEPTH_M, "shore_m": SHORE_M}
