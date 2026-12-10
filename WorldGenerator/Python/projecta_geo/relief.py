"""Designed relief: rolling hills (up to ~40 m, scaled up from the first gentle version) added to the terrain inside designed areas only (zones raster value 0, see zones.py).

The real skeleton (coast, water, rail, airport, highways, landmarks) keeps its exact DEM heights. In designed areas the DEM gets a smooth
procedural height field on top (broad hills plus lower swells), faded in over about 150 m so there are no cliffs at zone borders, and
faded out towards the coast and sea level. Roads and buildings sample the resulting terrain afterwards, so everything stays consistent;
the road bed (roadbed.py) then flattens the ground under drivable roads as before. Deterministic (seeded), and labelled designed.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

SEED = 7756
COARSE = 8                # noise is generated on a grid 8x coarser than the terrain lattice, then upsampled (cubic)
HILL_SIGMA_C = 7.0        # ~ 560 m at 10 m posts
HILL_AMP_M = 15.0
SWELL_SIGMA_C = 2.0       # ~ 160 m
SWELL_AMP_M = 3.0
EDGE_FADE_PX = 30.0       # relief fades in over this distance from the nearest real-zone pixel (exactly zero inside real zones)
CLIP_SIGMA = 2.4          # noise is clipped to +-2.4 sigma, so the tallest hills are ~43 m
COAST_FADE_M = (2.0, 9.0)  # no relief below 2 m elevation, full above 9 m
MIN_LAND_M = 3.0           # relief never lowers land below this (or below its real height, if that is already lower)


def _field(rng, shape, sigma_c: float) -> np.ndarray:
    ch, cw = shape[0] // COARSE + 4, shape[1] // COARSE + 4
    f = ndimage.gaussian_filter(rng.standard_normal((ch, cw)).astype(np.float32), sigma_c, mode="wrap")
    f /= max(float(f.std()), 1e-6)
    up = ndimage.zoom(f, COARSE, order=3)
    return np.clip(up[: shape[0], : shape[1]], -CLIP_SIGMA, CLIP_SIGMA)


def apply_relief(dem: np.ndarray, sea: np.ndarray, zones: np.ndarray) -> tuple[np.ndarray, dict]:
    rng = np.random.default_rng(SEED)
    height = HILL_AMP_M * _field(rng, dem.shape, HILL_SIGMA_C) + SWELL_AMP_M * _field(rng, dem.shape, SWELL_SIGMA_C)
    dist = ndimage.distance_transform_edt(zones == 0).astype(np.float32)   # px to the nearest real-zone pixel; 0 inside real zones
    t0 = np.clip(dist / EDGE_FADE_PX, 0.0, 1.0)
    designed = t0 * t0 * (3.0 - 2.0 * t0)
    lo, hi = COAST_FADE_M
    t = np.clip((dem - lo) / (hi - lo), 0.0, 1.0)
    land = (t * t * (3.0 - 2.0 * t)).astype(np.float32)
    land[sea] = 0.0
    delta = (height * designed * land).astype(np.float32)
    # Valleys must not cut below sea level: the sea plane would show through inland as flat white sheets.
    floor = np.minimum(dem, MIN_LAND_M)
    delta = np.maximum(delta, floor - dem)
    out = dem + delta
    touched = np.abs(delta) > 0.05
    return out.astype(np.float32), {
        "enabled": True,
        "touched_fraction": round(float(touched.mean()), 4),
        "max_raise_m": round(float(delta.max()), 2),
        "max_lower_m": round(float((-delta).max()), 2),
        "real_zone_max_change_m": round(float(np.abs(delta[zones == 2]).max()) if (zones == 2).any() else 0.0, 3),
    }
