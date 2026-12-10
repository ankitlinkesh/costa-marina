"""Hierarchical tile grid on the master plane (EPSG:7755).

Levels (initial processing sizes; Unreal streaming cells are tuned separately):
  L1  50 km  regional sectors
  L2  10 km  geographic tiles  (5 x 5 per L1)
  L3  500 m  runtime-cell candidates (20 x 20 per L2)

Every grid is anchored at master (0, 0), so a tile's index is simply
floor(coordinate / size). That makes IDs deterministic and independent of
which regions exist or the order they are processed in.

Canonical IDs:  IN-L1-E0083-N0080, IN-L2-E0415-N0402, IN-L3-E08300-N08040
Readable aliases (e.g. IN-TN-CHN-001) are assigned per region in regions.py.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Iterator

from .config import L1_SIZE_M, L2_SIZE_M, L3_SIZE_M

LEVEL_SIZES = {1: L1_SIZE_M, 2: L2_SIZE_M, 3: L3_SIZE_M}
_DIGITS = {1: 4, 2: 4, 3: 5}
_ID_RE = re.compile(r"^IN-L(?P<level>[123])-E(?P<col>\d+)-N(?P<row>\d+)$")


@dataclass(frozen=True, order=True)
class TileKey:
    level: int
    col: int  # easting index
    row: int  # northing index

    def __post_init__(self):
        if self.level not in LEVEL_SIZES:
            raise ValueError(f"unknown tile level {self.level}")
        if self.col < 0 or self.row < 0:
            raise ValueError("tile indices must be non-negative (EPSG:7755 has 4,000 km false origin)")

    @property
    def size(self) -> int:
        return LEVEL_SIZES[self.level]

    @property
    def id(self) -> str:
        d = _DIGITS[self.level]
        return f"IN-L{self.level}-E{self.col:0{d}d}-N{self.row:0{d}d}"

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """(min_e, min_n, max_e, max_n) in master metres."""
        s = self.size
        return (self.col * s, self.row * s, (self.col + 1) * s, (self.row + 1) * s)

    @property
    def center(self) -> tuple[float, float]:
        s = self.size
        return ((self.col + 0.5) * s, (self.row + 0.5) * s)

    def parent(self) -> "TileKey":
        if self.level == 1:
            raise ValueError("L1 tiles have no parent")
        ratio = LEVEL_SIZES[self.level - 1] // self.size
        return TileKey(self.level - 1, self.col // ratio, self.row // ratio)

    def children(self) -> list["TileKey"]:
        if self.level == 3:
            return []
        ratio = self.size // LEVEL_SIZES[self.level + 1]
        return [
            TileKey(self.level + 1, self.col * ratio + i, self.row * ratio + j)
            for j in range(ratio)
            for i in range(ratio)
        ]

    def neighbours(self) -> dict[str, "TileKey"]:
        """Edge neighbours keyed by direction (only those with non-negative indices)."""
        out = {}
        for name, dc, dr in (("E", 1, 0), ("W", -1, 0), ("N", 0, 1), ("S", 0, -1)):
            c, r = self.col + dc, self.row + dr
            if c >= 0 and r >= 0:
                out[name] = TileKey(self.level, c, r)
        return out

    @classmethod
    def from_id(cls, tile_id: str) -> "TileKey":
        m = _ID_RE.match(tile_id)
        if not m:
            raise ValueError(f"not a canonical tile id: {tile_id!r}")
        return cls(int(m["level"]), int(m["col"]), int(m["row"]))


def tile_at(easting: float, northing: float, level: int) -> TileKey:
    """Tile containing a master-CRS point. Points on a boundary belong to the tile to the east/north."""
    s = LEVEL_SIZES[level]
    return TileKey(level, math.floor(easting / s), math.floor(northing / s))


def tiles_covering(bounds: tuple[float, float, float, float], level: int) -> Iterator[TileKey]:
    """All tiles at `level` that intersect the master-CRS bounds (min_e, min_n, max_e, max_n)."""
    min_e, min_n, max_e, max_n = bounds
    s = LEVEL_SIZES[level]
    c0, c1 = math.floor(min_e / s), math.ceil(max_e / s) - 1
    r0, r1 = math.floor(min_n / s), math.ceil(max_n / s) - 1
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            yield TileKey(level, c, r)
