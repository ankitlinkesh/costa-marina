"""Bridges, flyovers and rail viaducts: smooth deck heights along whole structures.

OSM splits a bridge or a metro viaduct into many short ways. Lifting each way on its own would drop the deck to ground level at every joint,
so touching ways are merged into chains first; the deck then rises from the ground at the chain's start, runs at the clearance height, and
comes back down at its end (a gentle ramp, about 1:14). Rivers and ordinary bridges get a small clearance only.

The clearance numbers are design choices (game scale), not measured heights.
"""
from __future__ import annotations

import numpy as np
import shapely

RAMP_PER_M_CLEARANCE = 14.0       # ramp length = clearance x this (a 1:14 approach)
FLYOVER_BASE_M = 6.2              # first level over a road (layer 1)
FLYOVER_PER_LAYER_M = 5.0
WATER_BRIDGE_M = 1.4              # layer-0 bridges (rivers, canals)
METRO_VIADUCT_M = 9.0             # elevated metro / MRTS decks
RAIL_FLYOVER_M = 7.2              # railway over a road
RAIL_BRIDGE_M = 3.0               # railway over a river


def road_clearance_m(layer: int) -> float:
    return FLYOVER_BASE_M + FLYOVER_PER_LAYER_M * (int(layer) - 1) if layer >= 1 else WATER_BRIDGE_M


def rail_class(kind: str, service: str, usage: str) -> str:
    """metro (subway, light rail, monorail), yard (sidings, spurs), main (everything else: suburban and long-distance share the lines)."""
    if kind in ("subway", "light_rail", "monorail"):
        return "metro"
    if service in ("yard", "siding", "spur", "crossover") or usage in ("industrial", "military", "tourism"):
        return "yard"
    return "main"


def rail_clearance_m(kind: str, layer: int) -> float:
    if kind in ("subway", "light_rail", "monorail"):
        return METRO_VIADUCT_M
    return RAIL_FLYOVER_M if layer >= 1 else RAIL_BRIDGE_M


class BridgeChains:
    """Chains of touching bridge lines. `chain_of(i)` gives the chain index of the i-th input line; `z(chain, xy)` the deck height there."""

    def __init__(self, geoms, clearance_m, dem, tf, sample):
        geoms = np.asarray(geoms, dtype=object)
        self.n = len(geoms)
        self.chain_idx = np.full(self.n, -1, int)
        self.chains = []
        self.z0, self.z1, self.length, self.clear = [], [], [], []
        if self.n == 0:
            return
        merged = shapely.line_merge(shapely.union_all(geoms))
        parts = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
        parts = [p for p in parts if p.geom_type == "LineString" and p.length > 0.5]
        if not parts:
            return
        self.chains = parts
        tree = shapely.STRtree(parts)
        mids = shapely.line_interpolate_point(geoms, 0.5, normalized=True)
        self.chain_idx = np.asarray(tree.nearest(mids), int)
        clear = np.zeros(len(parts))
        np.maximum.at(clear, self.chain_idx, np.asarray(clearance_m, float))
        for k, p in enumerate(parts):
            a, b = shapely.get_point(p, 0), shapely.get_point(p, -1)
            self.z0.append(float(sample(dem, tf, [a.x], [a.y])[0]))
            self.z1.append(float(sample(dem, tf, [b.x], [b.y])[0]))
            self.length.append(float(p.length))
        self.z0, self.z1 = np.array(self.z0), np.array(self.z1)
        self.length, self.clear = np.array(self.length), clear

    def z(self, chain, xy) -> np.ndarray:
        """Deck height (metres, datum of the DEM) at points xy (N x 2 master coordinates) on chain indices `chain` (N,)."""
        chain = np.asarray(chain, int)
        out = np.zeros(len(chain))
        pts = shapely.points(np.asarray(xy, float))
        for c in np.unique(chain):
            m = chain == c
            d = shapely.line_locate_point(self.chains[c], pts[m])
            L = self.length[c]
            f = np.clip(d / L, 0.0, 1.0)
            ramp_len = min(self.clear[c] * RAMP_PER_M_CLEARANCE, L / 2.0)
            t = np.clip(np.minimum(d, L - d) / max(ramp_len, 1e-6), 0.0, 1.0)
            t = t * t * (3 - 2 * t)
            out[m] = self.z0[c] + (self.z1[c] - self.z0[c]) * f + self.clear[c] * t
        return out
