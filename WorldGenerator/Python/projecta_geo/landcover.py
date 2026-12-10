"""Land-cover class raster on the terrain lattice, for terrain materials in Unreal.

One 8-bit class id per terrain vertex (same grid as the heightmaps: pixel (0,0) = north-west corner
of the world, 9.92 m spacing). Classes come from OSM landcover and water polygons plus the DEM sea mask.
Unmapped land stays class 0 ("unmapped"); the material shows it as generic dry ground. Nothing is invented
here: the beach band is the only derived class, and it is labelled as such.
"""
from __future__ import annotations

import json

import numpy as np
import pyogrio
from PIL import Image
from rasterio.features import rasterize

from .config import GENERATED_DIR, PROCESSED_DIR, ensure_dir
from .terrain import grid_spec, load_dem

# id: (name, source). Order of painting is PRIORITY below (later wins).
CLASSES = {
    0: "unmapped",
    1: "water",            # OSM water areas
    2: "sea",              # DEM sea mask (coastline polygonised)
    3: "beach",            # OSM natural=beach/sand
    4: "forest",
    5: "grass_park",       # grass, parks, sports pitches, cemeteries
    6: "scrub",
    7: "agriculture",
    8: "wetland",
    9: "urban_residential",
    10: "urban_dense",     # commercial, industrial, military, water-use works
    11: "bare",
    12: "coastal_sand",    # derived: low land (< 3 m) within ~150 m of the sea, unmapped by OSM
}

LANDCOVER_TO_CLASS = {
    "urban_residential": 9, "urban_commercial": 10, "urban_industrial": 10, "military": 10, "water_use": 10,
    "agriculture": 7, "wetland": 8, "vegetation_scrub": 6, "vegetation_grass": 5, "park": 5, "sports": 5,
    "cemetery": 5, "vegetation_forest": 4, "bare": 11, "beach_sand": 3,
}
PRIORITY = [9, 10, 7, 8, 6, 5, 4, 11, 3]  # landcover paint order; water and sea are painted last
SKIP_WATER = {"intermittent", "wastewater", "ditch", "drain"}
COASTAL_SAND_MAX_M = 3.0
COASTAL_SAND_PX = 15  # ~150 m


def _dilate(mask: np.ndarray, steps: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(steps):
        grown = out.copy()
        grown[1:, :] |= out[:-1, :]
        grown[:-1, :] |= out[1:, :]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def classify(shape, transform, landcover, water, dem, sea_floor_m) -> np.ndarray:
    """landcover/water: GeoDataFrames in the master CRS with a 'kind' column."""
    cls = np.zeros(shape, np.uint8)
    for cid in PRIORITY:
        kinds = [k for k, v in LANDCOVER_TO_CLASS.items() if v == cid]
        geoms = landcover.geometry[landcover["kind"].isin(kinds)].values
        if len(geoms):
            m = rasterize(((g, 1) for g in geoms), out_shape=shape, transform=transform, fill=0, dtype=np.uint8) > 0
            cls[m] = cid
    sea = dem <= sea_floor_m + 1e-6
    coastal = _dilate(sea, COASTAL_SAND_PX) & ~sea & (dem < COASTAL_SAND_MAX_M) & (cls == 0)
    cls[coastal] = 12
    wg = water.geometry[~water["kind"].isin(SKIP_WATER)].values
    if len(wg):
        wm = rasterize(((g, 1) for g in wg), out_shape=shape, transform=transform, fill=0, dtype=np.uint8) > 0
        cls[wm & ~sea] = 1
    cls[sea] = 2
    return cls


def build_landcover(cfg: dict) -> dict:
    spec = grid_spec(cfg)
    dem, dem_tf = load_dem(cfg)
    shape = (spec["height"], spec["width"])
    if dem.shape != shape or not np.allclose(tuple(dem_tf)[:6], tuple(spec["transform"])[:6]):
        raise RuntimeError("DEM grid does not match the terrain lattice; rerun `terrain`")
    gpkg = PROCESSED_DIR / "osm" / f"{cfg['id']}.gpkg"
    lc = pyogrio.read_dataframe(gpkg, layer="landcover", columns=["kind"])
    wa = pyogrio.read_dataframe(gpkg, layer="water_areas", columns=["kind"])
    cls = classify(shape, spec["transform"], lc, wa, dem, cfg["heightmap"]["sea_floor_m"])

    out_dir = ensure_dir(GENERATED_DIR / "unreal" / cfg["id"] / "landcover")
    Image.fromarray(cls, mode="L").save(out_dir / "landcover.png", optimize=False)
    counts = {CLASSES[int(k)]: int(v) for k, v in zip(*np.unique(cls, return_counts=True))}
    meta = {
        "world": cfg["id"],
        "file": "landcover.png",
        "width": spec["width"],
        "height": spec["height"],
        "sample_spacing_m": spec["res"],
        "lattice": "same as heightmaps: pixel (0,0) is the north-west terrain vertex",
        "classes": {str(k): v for k, v in CLASSES.items()},
        "pixel_counts": counts,
        "sources": "OSM landcover + water_areas (ODbL); sea from the DEM sea mask; coastal_sand derived",
    }
    with open(out_dir / "landcover.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return {"file": str(out_dir / "landcover.png"), "size": [spec["width"], spec["height"]], "pixel_counts": counts}
