"""Region, state and world metadata from India_Master, plus readable tile aliases.

Alias rule (deterministic):
  * A tile is owned by the first region (file order) whose planning bbox contains the tile centre.
  * Within a region, owned tiles are numbered north-to-south, then west-to-east, starting at 001.
  * Alias = IN-<state>-<region>-<nnn>, e.g. IN-TN-CHN-001.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import shapely
from shapely.geometry import Point, box

from .config import GEO_DB_DIR
from .crs import WorldOrigin, geodetic_to_master, master_to_geodetic
from .tiles import TileKey, tiles_covering


def _to_master(geom):
    return shapely.transform(geom, lambda xy: np.column_stack(geodetic_to_master(xy[:, 0], xy[:, 1])))


def _to_geodetic(geom):
    return shapely.transform(geom, lambda xy: np.column_stack(master_to_geodetic(xy[:, 0], xy[:, 1])))


@dataclass(frozen=True)
class Region:
    code: str
    state: str
    name: str
    group: str
    phase: int
    bbox_lonlat: tuple[float, float, float, float]

    def master_polygon(self):
        """Planning bbox projected to master CRS (densified so LCC curvature is respected)."""
        return _to_master(box(*self.bbox_lonlat).segmentize(0.01))

    def alias_prefix(self) -> str:
        return f"IN-{self.state}-{self.code}"


def _load(name: str) -> dict:
    with open(GEO_DB_DIR / name, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=None)
def states() -> dict[str, dict]:
    return {s["code"]: s for s in _load("india_master.json")["states"]}


@lru_cache(maxsize=None)
def regions() -> tuple[Region, ...]:
    out = []
    valid_states = states()
    for r in _load("regions.json")["regions"]:
        if r["state"] not in valid_states:
            raise ValueError(f"region {r['code']} uses unknown state code {r['state']}")
        out.append(Region(r["code"], r["state"], r["name"], r["group"], r["phase"], tuple(r["bbox_lonlat"])))
    codes = [r.code for r in out]
    if len(codes) != len(set(codes)):
        raise ValueError("duplicate region codes in regions.json")
    return tuple(out)


def region(code: str) -> Region:
    for r in regions():
        if r.code == code:
            return r
    raise KeyError(code)


def world_config(world: str) -> dict:
    worlds = _load("worlds.json")["worlds"]
    if world not in worlds:
        raise KeyError(f"unknown world {world!r}; known: {sorted(worlds)}")
    cfg = dict(worlds[world])
    cfg["id"] = world
    if "compose" in cfg:
        # a composed world (compose.py): its clip box and moved landmark search points come from the compose sidecar
        from .config import PROCESSED_DIR
        side = PROCESSED_DIR / "compose" / f"{world}.json"
        if side.exists():
            s = json.load(open(side, encoding="utf-8"))
            cfg["clip_bbox_lonlat"] = s["clip_bbox_lonlat"]
            cfg.setdefault("landmarks", s["landmarks"])
    return cfg


def world_clip_master_bounds(cfg: dict) -> tuple[float, float, float, float]:
    return _to_master(box(*cfg["clip_bbox_lonlat"]).segmentize(0.01)).bounds


def world_origin(cfg: dict) -> WorldOrigin:
    if cfg.get("origin") != "l2_corner_nearest_clip_center":
        raise ValueError(f"unsupported origin rule {cfg.get('origin')!r}")
    lo0, la0, lo1, la1 = cfg["clip_bbox_lonlat"]
    return WorldOrigin.snapped_to_l2(cfg["id"], (lo0 + lo1) / 2, (la0 + la1) / 2)


def world_tiles(cfg: dict, level: int = 2) -> list[TileKey]:
    return sorted(tiles_covering(world_clip_master_bounds(cfg), level))


def world_frame_master_bounds(cfg: dict) -> tuple[float, float, float, float]:
    """Union of the world's L2 tiles in master metres. Every tile is fully inside this frame."""
    tiles = world_tiles(cfg)
    return (min(t.bounds[0] for t in tiles), min(t.bounds[1] for t in tiles),
            max(t.bounds[2] for t in tiles), max(t.bounds[3] for t in tiles))


def world_extract_bbox_lonlat(cfg: dict, margin_m: float = 2000.0) -> tuple[float, float, float, float]:
    """Lon/lat box that contains the whole tile frame plus a margin. Used for source-data extraction
    so border tiles are complete and coastline/roads continue past the frame edge."""
    e0, n0, e1, n1 = world_frame_master_bounds(cfg)
    frame = box(e0 - margin_m, n0 - margin_m, e1 + margin_m, n1 + margin_m).segmentize(500.0)
    return _to_geodetic(frame).bounds


@lru_cache(maxsize=None)
def _region_polys():
    return [(r, r.master_polygon()) for r in regions()]


def owning_region(tile: TileKey) -> Region | None:
    c = Point(tile.center)
    for r, poly in _region_polys():
        if poly.contains(c):
            return r
    return None


def region_tiles(r: Region, level: int = 2) -> list[TileKey]:
    """Tiles owned by region r, in alias order (north to south, west to east)."""
    tiles = [t for t in tiles_covering(r.master_polygon().bounds, level) if owning_region(t) == r]
    return sorted(tiles, key=lambda t: (-t.row, t.col))


def alias_for(tile: TileKey) -> str | None:
    """Readable alias such as IN-TN-CHN-003, or None if no region owns the tile. L2 only."""
    if tile.level != 2:
        return None
    r = owning_region(tile)
    if r is None:
        return None
    idx = region_tiles(r).index(tile) + 1
    return f"{r.alias_prefix()}-{idx:03d}"
