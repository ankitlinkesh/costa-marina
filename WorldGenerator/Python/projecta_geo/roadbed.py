"""Road bed: flatten the terrain under drivable roads onto an estimate of the real ground.

Copernicus GLO-30 is a surface model (DSM): buildings and tree canopy raise it by metres. A road draped on it
rides those bumps and ends up floating above its surroundings. Here the ground under each road is estimated and the
terrain around the road is blended onto it, so the road mesh (sampled from the corrected grid) lies flush.

Method (all on the terrain lattice, spacing ~9.9 m):
  1. Ground estimate G: morphological opening of the DSM (removes bumps narrower than the window, keeps slopes),
     then a light Gaussian. Sea pixels are filled from the nearest land first so the coast does not pull G down.
  2. Distance to the nearest road pixel (and that road's half width) by Euclidean distance transform.
  3. Weight w = 1 within (half width + margin) of a road, smooth falloff to 0 over a further blend distance.
  4. DEM' = DEM * (1 - w) + T * w on land, T = G at the nearest road pixel (cut and fill: no cross slope under the road). The sea and areas far from roads keep the source values.
  5. Junctions share one height: inside each junction's disc (widest half width + 3 m round its node, junctions.py) T is
     the disc's mean, so the roads meeting there arrive at one level (BeamNG.Earth's shared junction grading, MIT).

Bridges, tunnels and footpaths are not carved. The raw DSM stays available as <id>_dem_raw.tif.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from scipy import ndimage

OPEN_WINDOW_PX = 7          # ~70 m: removes buildings/trees up to about this wide
SMOOTH_SIGMA_PX = 1.5
CORE_MARGIN_PX = 1.5        # full carve out to half width + this many posts (the burned line can be ~0.7 px off the true line)
BLEND_PX = 2.0              # smooth falloff beyond the core
MAX_CHANGE_M = 3.0          # sideways cut/fill limit: a road never carves a canyon or builds a dam
SKIP_CLASSES = ("path",)


def ground_estimate(dem: np.ndarray, sea: np.ndarray) -> np.ndarray:
    filled = dem.copy()
    if sea.any() and (~sea).any():
        _, idx = ndimage.distance_transform_edt(sea, return_indices=True)
        filled = dem[idx[0], idx[1]]
    opened = ndimage.grey_opening(filled, size=(OPEN_WINDOW_PX, OPEN_WINDOW_PX), mode="nearest")
    smooth = ndimage.gaussian_filter(opened, SMOOTH_SIGMA_PX, mode="nearest")
    return np.minimum(smooth, dem).astype(np.float32)


def carve_roads(dem: np.ndarray, sea: np.ndarray, transform, res_m: float, osm_gpkg) -> tuple[np.ndarray, dict]:
    import pyogrio
    have = {f for f in pyogrio.read_info(osm_gpkg, layer="road_segments")["fields"]}
    extra = [c for c in ("from_node", "to_node", "drivable") if c in have]
    roads = gpd.read_file(osm_gpkg, layer="road_segments", engine="pyogrio",
                          columns=["road_class", "width_m", "bridge", "tunnel", *extra])
    all_roads = roads
    keep = (~roads["bridge"].astype(bool)) & (~roads["tunnel"].astype(bool)) & (~roads["road_class"].isin(SKIP_CLASSES))
    roads = roads[keep]
    half = (roads["width_m"].astype(float).clip(2.0, 30.0) * 0.5).to_numpy(np.float32)
    shapes = list(zip(roads.geometry.values, half.tolist()))
    burn = rasterize(shapes, out_shape=dem.shape, transform=transform, fill=0.0, all_touched=True, dtype="float32")
    on_road = burn > 0
    if not on_road.any():
        return dem, {"carved_px": 0}

    dist_px, idx = ndimage.distance_transform_edt(~on_road, return_indices=True)
    half_near = burn[idx[0], idx[1]] / res_m                      # nearest road's half width, in posts
    core = half_near + CORE_MARGIN_PX
    t = np.clip((dist_px - core) / BLEND_PX, 0.0, 1.0)
    w = 1.0 - t * t * (3.0 - 2.0 * t)
    w[sea] = 0.0
    w = w.astype(np.float32)

    # Cut and fill: across the road the terrain is set to the ground height at the nearest road pixel, so there is no
    # cross slope under the ribbon and it sits flush. A light normalised blur removes steps where two roads meet.
    ground = ground_estimate(dem, sea)
    target = ground[idx[0], idx[1]]
    n_junctions = 0
    if len(extra) == 3:
        from .junctions import junction_discs
        target, n_junctions = share_junction_heights(target, w, transform, res_m, junction_discs(all_roads))
    num = ndimage.gaussian_filter(target * w, 1.0, mode="nearest")
    den = ndimage.gaussian_filter(w, 1.0, mode="nearest")
    target = np.where(den > 1e-4, num / np.maximum(den, 1e-4), target)
    # Bumps (DSM above ground: buildings, canopy) are always removed near roads; only the sideways cut/fill is capped.
    cut_fill = w * (target - ground)
    delta = np.clip(cut_fill, -MAX_CHANGE_M, MAX_CHANGE_M)
    capped = int((np.abs(cut_fill) > MAX_CHANGE_M).sum())
    out = (dem * (1.0 - w) + ground * w + delta).astype(np.float32)
    lowered = dem - out
    touched = w > 0.001
    stats = {
        "roads_used": int(len(roads)),
        "junctions_levelled": n_junctions,
        "capped_px": capped,
        "carved_px": int(touched.sum()),
        "carved_fraction": round(float(touched.mean()), 4),
        "mean_lowering_m": round(float(lowered[touched].mean()), 3),
        "p99_lowering_m": round(float(np.percentile(lowered[touched], 99)), 3),
        "max_lowering_m": round(float(lowered.max()), 3),
        "max_raising_m": round(float((-lowered).max()), 3),
    }
    return out, stats


def share_junction_heights(target: np.ndarray, w: np.ndarray, transform, res_m: float, discs) -> tuple[np.ndarray, int]:
    """Set the road-bed target inside each junction disc [(xy, radius m)] to the disc's mean over the road pixels
    (w > 0.5). Discs that overlap are levelled as one. Returns (target, discs used)."""
    if not discs:
        return target, 0
    from shapely.geometry import Point
    shapes = [(Point(xy).buffer(max(r, res_m * 0.75), quad_segs=4), 1) for xy, r in discs]
    mask = rasterize(shapes, out_shape=target.shape, transform=transform, fill=0, all_touched=True, dtype="uint8") > 0
    lab, n = ndimage.label(mask)
    if n == 0:
        return target, 0
    road = (w > 0.5) & mask
    sums = ndimage.sum(np.where(road, target, 0.0), lab, index=np.arange(1, n + 1))
    cnt = ndimage.sum(road, lab, index=np.arange(1, n + 1))
    mean = np.where(cnt > 0, sums / np.maximum(cnt, 1), np.nan)
    lut = np.concatenate(([np.nan], mean)).astype(np.float32)
    level = lut[lab]
    out = np.where(mask & np.isfinite(level), level, target).astype(np.float32)
    return out, int(np.count_nonzero(cnt))
