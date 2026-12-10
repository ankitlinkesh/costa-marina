"""Coordinate reference systems and conversions.

Three coordinate spaces are used:

1. Geodetic  - WGS 84 longitude/latitude in degrees (EPSG:4326). Source data lives here.
2. Master    - EPSG:7755 "WGS 84 / India NSF LCC", metres. One continuous conformal
               plane over all of India. All tiling and processing happens here.
3. Unreal    - centimetres relative to a per-world origin (see WorldOrigin).
               Unreal is left-handed with Z up, so we use:
                   +X = East, +Y = South, +Z = Up
               (the same convention as Cesium for Unreal).

Raw latitude/longitude is never used as an Unreal coordinate. Each Unreal world
(e.g. the Chennai-Mahabalipuram prototype) has its own origin on the master
plane so in-world coordinates stay small and precise. Because the origin is
a point on the shared master plane, two worlds with different origins still
line up exactly: converting between them is a pure translation.

Heights: Z is orthometric height (metres above the EGM2008 geoid, which is what
Copernicus DEM provides) minus the world's height datum, in centimetres.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from pyproj import CRS, Proj, Transformer

from .config import GEODETIC_CRS, L2_SIZE_M, MASTER_CRS, UNREAL_UNITS_PER_METRE


@lru_cache(maxsize=None)
def master_crs() -> CRS:
    return CRS.from_user_input(MASTER_CRS)


@lru_cache(maxsize=None)
def _to_master() -> Transformer:
    return Transformer.from_crs(GEODETIC_CRS, MASTER_CRS, always_xy=True)


@lru_cache(maxsize=None)
def _to_geodetic() -> Transformer:
    return Transformer.from_crs(MASTER_CRS, GEODETIC_CRS, always_xy=True)


def geodetic_to_master(lon, lat):
    """lon/lat degrees -> (easting, northing) metres in EPSG:7755. Accepts scalars or arrays."""
    return _to_master().transform(lon, lat, errcheck=True)


def master_to_geodetic(easting, northing):
    """EPSG:7755 metres -> (lon, lat) degrees."""
    return _to_geodetic().transform(easting, northing, errcheck=True)


def scale_factor(lon: float, lat: float) -> float:
    """Point scale factor k of the master projection (grid distance / true distance).

    LCC is conformal, so meridian and parallel scale are equal; we return the meridional one.
    """
    factors = Proj(master_crs()).get_factors(lon, lat)
    return float(factors.meridional_scale)


@dataclass(frozen=True)
class WorldOrigin:
    """Origin of one Unreal world on the master plane.

    easting/northing are EPSG:7755 metres. height_datum_m is subtracted from
    orthometric heights before conversion (0 = sea level).
    """

    name: str
    easting: float
    northing: float
    height_datum_m: float = 0.0

    @classmethod
    def snapped_to_l2(cls, name: str, lon: float, lat: float, height_datum_m: float = 0.0) -> "WorldOrigin":
        """Origin at the L2 tile corner nearest the given point, so tile corners get round Unreal coordinates."""
        e, n = geodetic_to_master(lon, lat)
        e0 = round(e / L2_SIZE_M) * L2_SIZE_M
        n0 = round(n / L2_SIZE_M) * L2_SIZE_M
        return cls(name=name, easting=float(e0), northing=float(n0), height_datum_m=height_datum_m)

    def to_dict(self) -> dict:
        lon, lat = master_to_geodetic(self.easting, self.northing)
        return {
            "name": self.name,
            "crs": MASTER_CRS,
            "easting_m": self.easting,
            "northing_m": self.northing,
            "height_datum_m": self.height_datum_m,
            "lon": lon,
            "lat": lat,
            "unreal_axes": {"X": "East", "Y": "South", "Z": "Up"},
            "unreal_units_per_metre": UNREAL_UNITS_PER_METRE,
        }


def master_to_unreal(easting, northing, height_m, origin: WorldOrigin):
    """EPSG:7755 metres + orthometric height -> Unreal centimetres (X east, Y south, Z up)."""
    e = np.asarray(easting, dtype=np.float64)
    n = np.asarray(northing, dtype=np.float64)
    h = np.asarray(height_m, dtype=np.float64)
    x = (e - origin.easting) * UNREAL_UNITS_PER_METRE
    y = -(n - origin.northing) * UNREAL_UNITS_PER_METRE
    z = (h - origin.height_datum_m) * UNREAL_UNITS_PER_METRE
    return x, y, z


def unreal_to_master(x, y, z, origin: WorldOrigin):
    """Inverse of master_to_unreal."""
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    z = np.asarray(z, dtype=np.float64)
    e = x / UNREAL_UNITS_PER_METRE + origin.easting
    n = -y / UNREAL_UNITS_PER_METRE + origin.northing
    h = z / UNREAL_UNITS_PER_METRE + origin.height_datum_m
    return e, n, h


def geodetic_to_unreal(lon, lat, height_m, origin: WorldOrigin):
    e, n = geodetic_to_master(lon, lat)
    return master_to_unreal(e, n, height_m, origin)


def unreal_to_geodetic(x, y, z, origin: WorldOrigin):
    e, n, h = unreal_to_master(x, y, z, origin)
    lon, lat = master_to_geodetic(e, n)
    return lon, lat, h
