"""Terrain: DEM mosaic -> master-CRS grid -> per-tile Unreal heightmaps.

Grid: pixel centres sit exactly on a lattice aligned with the L2 tile grid, with
spacing = L2_SIZE / (pixels_per_tile - 1). Adjacent tiles therefore share their
edge row/column of samples, which makes terrain seams identical by construction.

Sea: the Copernicus DEM is a surface model with no bathymetry. Pixels outside the
land polygon (built from OSM coastline) are set to a flat synthetic sea floor
(worlds.json heightmap.sea_floor_m). This is a placeholder, not real bathymetry.

Known limitation: Copernicus GLO-30 is a DSM, so dense buildings and tree canopy
raise the surface. Roads are flattened onto their own profile in Unreal; the raw
DSM is kept here unmodified so the source stays traceable.

Unreal 16-bit encoding (Landscape Z scale in percent, 100 = 1:1):
    height_cm = (value - 32768) * z_scale / 128
"""
from __future__ import annotations

import json
import warnings

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.errors import NotGeoreferencedWarning
from rasterio.features import geometry_mask
from rasterio.merge import merge
from rasterio.transform import Affine
from rasterio.warp import reproject
from shapely import box, polygonize, unary_union
from shapely.geometry import Point, Polygon

from .config import GENERATED_DIR, L2_SIZE_M, MASTER_CRS, PROCESSED_DIR, ensure_dir
from .regions import world_origin, world_tiles
from .sources import dataset_path


def grid_spec(cfg: dict):
    tiles = world_tiles(cfg)
    ppt = cfg["heightmap"]["pixels_per_tile"]
    res = L2_SIZE_M / (ppt - 1)
    min_e = min(t.bounds[0] for t in tiles)
    max_e = max(t.bounds[2] for t in tiles)
    min_n = min(t.bounds[1] for t in tiles)
    max_n = max(t.bounds[3] for t in tiles)
    width = round((max_e - min_e) / res) + 1
    height = round((max_n - min_n) / res) + 1
    # pixel centre (0,0) at (min_e, max_n)
    transform = Affine(res, 0, min_e - res / 2, 0, -res, max_n + res / 2)
    return {"tiles": tiles, "ppt": ppt, "res": res, "bounds": (min_e, min_n, max_e, max_n),
            "width": width, "height": height, "transform": transform}


def _coast_side_samples(coast_lines, frame, offset_m: float = 2.0, step: int = 25):
    """Points just left (land) and right (sea) of coastline segments inside the frame.

    OSM convention: natural=coastline ways run with land on the LEFT."""
    left, right = [], []
    for line in coast_lines:
        cs = np.asarray(line.coords)
        for i in range(0, len(cs) - 1, step):
            (x0, y0), (x1, y1) = cs[i][:2], cs[i + 1][:2]
            dx, dy = x1 - x0, y1 - y0
            length = float(np.hypot(dx, dy))
            if length < 1e-6:
                continue
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            if not (frame.bounds[0] < mx < frame.bounds[2] and frame.bounds[1] < my < frame.bounds[3]):
                continue
            nx, ny = -dy / length, dx / length  # left normal
            left.append(Point(mx + nx * offset_m, my + ny * offset_m))
            right.append(Point(mx - nx * offset_m, my - ny * offset_m))
    return left, right


def land_polygon(osm_gpkg, bounds):
    """Polygonise coastline + frame boundary and classify each face with the left-is-land rule.

    Faces that touch no coastline (possible when the coast does not cross the frame) fall back
    to: land if they contain road nodes."""
    frame = box(*bounds)
    coast = gpd.read_file(osm_gpkg, layer="coastline", engine="pyogrio")
    if coast.empty:
        return frame, {"faces": 1, "land_faces": 1, "method": "no_coastline"}
    merged = unary_union(list(coast.geometry) + [frame.boundary])
    faces = [f for f in polygonize([merged]).geoms if frame.contains(f.representative_point())]
    left, right = _coast_side_samples(coast.geometry, frame)
    left_s = gpd.GeoSeries(left, crs=MASTER_CRS)
    right_s = gpd.GeoSeries(right, crs=MASTER_CRS)
    nodes = None
    land, votes = [], []
    for f in faces:
        lv = int(left_s.sindex.query(f, predicate="contains").size) if len(left_s) else 0
        rv = int(right_s.sindex.query(f, predicate="contains").size) if len(right_s) else 0
        if lv or rv:
            is_land = lv > rv
        else:
            if nodes is None:
                nodes = gpd.read_file(osm_gpkg, layer="road_nodes", engine="pyogrio").geometry
            is_land = nodes.sindex.query(f, predicate="contains").size > 0
        votes.append({"area_km2": round(f.area / 1e6, 1), "left_votes": lv, "right_votes": rv, "land": is_land})
        if is_land:
            land.append(f)
    return unary_union(land) if land else Polygon(), {
        "faces": len(faces), "land_faces": len(land), "method": "coastline_left_is_land", "face_votes": votes}


def sample_bilinear(dem: np.ndarray, transform: Affine, e, n):
    """Bilinear sample of a pixel-centre grid at master coordinates (arrays)."""
    # north-up grid without rotation: invert the affine directly (pixel-centre convention)
    col = (np.asarray(e, float) - transform.c) / transform.a - 0.5
    row = (np.asarray(n, float) - transform.f) / transform.e - 0.5
    c0 = np.clip(np.floor(col).astype(int), 0, dem.shape[1] - 2)
    r0 = np.clip(np.floor(row).astype(int), 0, dem.shape[0] - 2)
    fc = np.clip(col - c0, 0, 1)
    fr = np.clip(row - r0, 0, 1)
    z00 = dem[r0, c0]
    z01 = dem[r0, c0 + 1]
    z10 = dem[r0 + 1, c0]
    z11 = dem[r0 + 1, c0 + 1]
    return (z00 * (1 - fc) * (1 - fr) + z01 * fc * (1 - fr) + z10 * (1 - fc) * fr + z11 * fc * fr)


def encode_u16(height_m: np.ndarray, z_scale_percent: float):
    v = np.round(32768 + height_m * 100.0 * 128.0 / z_scale_percent)
    clipped = int(((v < 0) | (v > 65535)).sum())
    return np.clip(v, 0, 65535).astype(np.uint16), clipped


def decode_u16(v: np.ndarray, z_scale_percent: float) -> np.ndarray:
    return (v.astype(np.float64) - 32768) * z_scale_percent / 128.0 / 100.0


def dem_path(cfg: dict):
    return PROCESSED_DIR / "terrain" / f"{cfg['id']}_dem.tif"


def load_dem(cfg: dict):
    with rasterio.open(dem_path(cfg)) as src:
        return src.read(1), src.transform


def build_terrain(cfg: dict) -> dict:
    spec = grid_spec(cfg)
    hm = cfg["heightmap"]
    if "compose" in cfg:
        # composed world: heights already moved onto this grid by compose.py
        with rasterio.open(PROCESSED_DIR / "terrain" / f"{cfg['id']}_composed.tif") as src:
            dem = src.read(1).astype(np.float32)
        if dem.shape != (spec["height"], spec["width"]):
            raise RuntimeError("composed DEM does not match the terrain grid; rerun `compose`")
    else:
        srcs = [rasterio.open(dataset_path(d)) for d in cfg["dem_tiles"]]
        try:
            mosaic, mosaic_tf = merge(srcs)
            src_crs = srcs[0].crs
        finally:
            for s in srcs:
                s.close()
        dem = np.full((spec["height"], spec["width"]), np.nan, dtype=np.float32)
        reproject(mosaic[0], dem, src_transform=mosaic_tf, src_crs=src_crs,
                  dst_transform=spec["transform"], dst_crs=MASTER_CRS,
                  resampling=Resampling.bilinear, src_nodata=None, dst_nodata=np.nan)
    nan_px = int(np.isnan(dem).sum())

    osm = PROCESSED_DIR / "osm" / f"{cfg['id']}.gpkg"
    land, land_info = land_polygon(osm, spec["bounds"])
    sea = geometry_mask([land], out_shape=dem.shape, transform=spec["transform"], invert=False)
    raw_sea_stats = {"min": float(np.nanmin(dem[sea])) if sea.any() else None,
                     "max": float(np.nanmax(dem[sea])) if sea.any() else None}
    dem[sea] = hm["sea_floor_m"]
    dem = np.where(np.isnan(dem), hm["sea_floor_m"], dem).astype(np.float32)

    out_tif = ensure_dir(dem_path(cfg).parent) / dem_path(cfg).name

    def _write(path, arr, **tags):
        with rasterio.open(path, "w", driver="GTiff", width=spec["width"], height=spec["height"], count=1,
                           dtype="float32", crs=MASTER_CRS, transform=spec["transform"], compress="deflate") as dst:
            dst.write(arr, 1)
            dst.update_tags(AREA_OR_POINT="Point", sea_floor_m=str(hm["sea_floor_m"]), **tags)

    # Keep the untouched source surface, then flatten the terrain under drivable roads (see roadbed.py).
    _write(out_tif.with_name(out_tif.stem + "_raw.tif"), dem, KIND="raw_dsm")
    relief_stats = {"enabled": False}
    zfile = GENERATED_DIR / "unreal" / cfg["id"] / "zones" / "keep_real.png"
    if hm.get("relief", True) and zfile.exists():
        from PIL import Image
        from .relief import apply_relief
        zones = np.asarray(Image.open(zfile))
        if zones.shape == dem.shape:
            dem, relief_stats = apply_relief(dem, sea, zones)
    lake_stats = {"enabled": False}
    if hm.get("lake_beds", True):
        from .lakes import carve_lakes
        levels_path = ensure_dir(GENERATED_DIR / "unreal" / cfg["id"]) / "water_levels.json"
        dem, lake_stats = carve_lakes(dem, sea, spec["transform"], spec["res"], osm, levels_path)
        lake_stats["enabled"] = True
    roadbed_stats = {"enabled": False}
    if hm.get("roadbed", True):
        from .roadbed import carve_roads
        dem, roadbed_stats = carve_roads(dem, sea, spec["transform"], spec["res"], osm)
        roadbed_stats["enabled"] = True
    _write(out_tif, dem, KIND="dsm_with_road_bed" if roadbed_stats["enabled"] else "raw_dsm")

    # Per-tile heightmaps, named by position in the world (x east, y south) like Unreal tiled imports.
    origin = world_origin(cfg)
    hm_dir = ensure_dir(GENERATED_DIR / "unreal" / cfg["id"] / "heightmaps")
    min_e, _, _, max_n = spec["bounds"]
    ppt = spec["ppt"]
    entries, clipped_total = [], 0
    for t in spec["tiles"]:
        tx = round((t.bounds[0] - min_e) / L2_SIZE_M)
        ty = round((max_n - t.bounds[3]) / L2_SIZE_M)
        r0, c0 = ty * (ppt - 1), tx * (ppt - 1)
        block = dem[r0:r0 + ppt, c0:c0 + ppt]
        u16, clipped = encode_u16(block, hm["z_scale_percent"])
        clipped_total += clipped
        name = f"{cfg['id']}_x{tx}_y{ty}.png"
        with warnings.catch_warnings():
            # PNG heightmaps carry no georeferencing by design; placement is in heightmaps.json.
            warnings.simplefilter("ignore", NotGeoreferencedWarning)
            with rasterio.open(hm_dir / name, "w", driver="PNG", width=ppt, height=ppt, count=1,
                               dtype="uint16") as dst:
                dst.write(u16, 1)
        entries.append({
            "tile_id": t.id, "file": name, "x": tx, "y": ty,
            "unreal_location_cm": [(t.bounds[0] - origin.easting) * 100, -(t.bounds[3] - origin.northing) * 100, 0.0],
            "min_m": float(block.min()), "max_m": float(block.max()),
        })
    meta = {
        "world": cfg["id"], "pixels_per_tile": ppt, "sample_spacing_m": spec["res"],
        "z_scale_percent": hm["z_scale_percent"],
        "unreal_scale_xy_cm_per_quad": spec["res"] * 100,
        "encoding": "height_cm = (value - 32768) * z_scale_percent / 128",
        "edge_sharing": "adjacent tiles share their border row/column",
        "origin": origin.to_dict(), "tiles": entries,
    }
    with open(hm_dir / "heightmaps.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    land_px = ~sea
    return {
        "dem": str(out_tif), "size_px": [spec["width"], spec["height"]], "spacing_m": round(spec["res"], 3),
        "tiles": len(entries), "nan_pixels_filled": nan_px, "land_polygon": land_info,
        "sea_fraction": round(float(sea.mean()), 3), "raw_dem_over_sea_m": raw_sea_stats,
        "land_height_m": {"min": float(dem[land_px].min()), "p50": float(np.percentile(dem[land_px], 50)),
                          "p99": float(np.percentile(dem[land_px], 99)), "max": float(dem[land_px].max())},
        "u16_clipped_pixels": clipped_total, "heightmaps": str(hm_dir), "roadbed": roadbed_stats, "relief": relief_stats, "lake_beds": lake_stats,
    }
