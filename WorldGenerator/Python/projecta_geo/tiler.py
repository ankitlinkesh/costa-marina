"""Split processed layers into L2 tiles and export Unreal-ready tile JSON.

Seams: lines are clipped at exact tile borders, and any clipped endpoint within
1 mm of a border is snapped onto it, so both neighbours hold the same seam point.
Heights at a seam come from the same DEM sample, so they match too.

Road heights:
  * normal roads: densified to <= ROAD_SAMPLE_M and draped on the DEM (bilinear)
  * bridges/tunnels: linear between the heights at the original segment's ends,
    computed from distance along the *unclipped* segment so seams still agree

Output (all coordinates Unreal cm, X east, Y south, Z up, relative to the world origin):
  Data/Generated/unreal/<world>/world.json
  Data/Generated/unreal/<world>/tiles/<tile_id>.json
"""
from __future__ import annotations

import hashlib
import json
import re

import geopandas as gpd
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box

from . import PIPELINE_VERSION
from .config import GENERATED_DIR, PROCESSED_DIR, ensure_dir
from .crs import master_to_unreal
from .landmark_models import MODELS as LANDMARK_MODELS, oriented_box, write_placements as write_model_placements
from .regions import alias_for, owning_region, world_origin, world_tiles
from .registry import Registry, fingerprint
from . import structures
from .terrain import load_dem, sample_bilinear

ROAD_SAMPLE_M = 10.0
SNAP_EPS_M = 1e-3
ATTRIBUTION = [
    "Map data © OpenStreetMap contributors, available under the Open Database License (ODbL).",
    "Terrain produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
    "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.",
    "Additional building footprints © OpenStreetMap contributors, Overture Maps Foundation (ODbL), including "
    "Microsoft ML Buildings, Google Open Buildings and Esri Community Maps data.",
]
ROAD_FIELDS = ["segment_id", "osm_id", "from_node", "to_node", "highway", "road_class", "class_source", "ref",
               "name", "name_local", "lanes", "lanes_source", "width_m", "width_source", "surface", "surface_source",
               "paved", "oneway", "bridge", "tunnel", "layer", "maxspeed_kmh", "access", "drivable",
               "gameplay_tags", "connected_segments"]
BUILDING_FIELDS = ["osm_type", "osm_id", "building", "category", "name", "levels", "height_m", "min_height_m",
                   "height_source", "roof_shape", "material", "colour"]


def _read(gpkg, layer, **kw):
    return gpd.read_file(gpkg, layer=layer, engine="pyogrio", **kw)


def _snap_to_box(coords: np.ndarray, b) -> np.ndarray:
    for i in (0, -1):
        for axis, lo, hi in ((0, b[0], b[2]), (1, b[1], b[3])):
            v = coords[i, axis]
            if abs(v - lo) < SNAP_EPS_M:
                coords[i, axis] = lo
            elif abs(v - hi) < SNAP_EPS_M:
                coords[i, axis] = hi
    return coords


def _ue_points(xy: np.ndarray, z_m: np.ndarray, origin) -> list:
    x, y, z = master_to_unreal(xy[:, 0], xy[:, 1], z_m, origin)
    return np.round(np.column_stack([x, y, z]), 1).tolist()


LINEAR_WATER = {"river", "riverbank", "canal", "drain", "ditch", "stream", "lock"}   # sloping water: per-vertex level from the banks


def _standing_level_m(geom, dem, tf) -> float:
    """Level of a lake/pond/reservoir: the DEM at the deepest interior point (pole of inaccessibility), where Copernicus
    shows the flattened water surface. One value per OSM object, so every tile that clips it agrees."""
    from shapely.ops import polylabel
    parts = _polys(geom)
    if not parts:
        return float("nan")
    big = max(parts, key=lambda q: q.area)
    c = polylabel(big, tolerance=5.0)
    r = 10.0
    from .lakes import standing_level_m
    return standing_level_m(geom, dem, tf)


def _river_profile_m(coords, dem, tf, r: float = 30.0) -> np.ndarray:
    """Per-vertex water height along a river/canal outline: lowest DEM within r metres, then a running median along the ring."""
    a = np.asarray(coords)[:, :2]
    zs = np.min([sample_bilinear(dem, tf, a[:, 0] + dx, a[:, 1] + dy) for dx in (-r, 0.0, r) for dy in (-r, 0.0, r)], axis=0)
    k = 3
    pad = np.concatenate([zs[-k:], zs, zs[:k]])
    return np.array([np.median(pad[i:i + 2 * k + 1]) for i in range(len(zs))])


def _water_ring_z(kind, level_m, coords, dem, tf, origin) -> list:
    """Water surface height (Unreal cm) for each vertex of a water polygon's outer ring."""
    a = np.asarray(coords)[:, :2]
    if kind in LINEAR_WATER or not np.isfinite(level_m):
        zs = _river_profile_m(coords, dem, tf)
    else:
        zs = np.full(len(a), level_m)
    _, _, z = master_to_unreal(a[:, 0], a[:, 1], zs, origin)
    return np.round(z, 1).tolist()


def _ue_ring(coords, origin) -> list:
    a = np.asarray(coords)[:, :2]
    x, y, _ = master_to_unreal(a[:, 0], a[:, 1], 0.0, origin)
    return np.round(np.column_stack([x, y]), 1).tolist()


def _polys(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    if hasattr(geom, "geoms"):
        return [p for g in geom.geoms for p in _polys(g)]
    return []


def _lines(geom):
    if geom.is_empty:
        return []
    if geom.geom_type == "LineString":
        return [geom]
    if hasattr(geom, "geoms"):
        return [p for g in geom.geoms for p in _lines(g)]
    return []


def _ue_array(xy: np.ndarray, z_m: np.ndarray, origin) -> np.ndarray:
    if len(xy) == 0:
        return np.zeros((0, 3))
    x, y, z = master_to_unreal(xy[:, 0], xy[:, 1], z_m, origin)
    return np.round(np.column_stack([x, y, z]), 1)


def _clip_lines(geoms: np.ndarray, tb, b) -> dict:
    """Clip line geometries to a tile box in one vectorised pass.

    Returns xy (all coordinates, snapped to the box edge where within 1 mm),
    row_of_coord (source row for every coordinate) and parts:
    a list of (source_row, part_number, coord_start, coord_end, length_m)."""
    empty = {"xy": np.zeros((0, 2)), "row_of_coord": np.zeros(0, int), "parts": []}
    if len(geoms) == 0:
        return empty
    inter = shapely.intersection(geoms, tb)
    parts, src = shapely.get_parts(inter, return_index=True)
    # nested collections (GeometryCollection of lines) -> flatten once more
    parts, sub = shapely.get_parts(parts, return_index=True)
    src = src[sub]
    keep = (shapely.get_type_id(parts) == 1) & ~shapely.is_empty(parts)
    parts, src = parts[keep], src[keep]
    if len(parts) == 0:
        return empty
    xy, cidx = shapely.get_coordinates(parts, return_index=True)
    for axis, lo, hi in ((0, b[0], b[2]), (1, b[1], b[3])):
        v = xy[:, axis]
        v[np.abs(v - lo) < SNAP_EPS_M] = lo
        v[np.abs(v - hi) < SNAP_EPS_M] = hi
    starts = np.searchsorted(cidx, np.arange(len(parts)))
    ends = np.append(starts[1:], len(cidx))
    lengths = shapely.length(parts)
    part_no = np.zeros(len(parts), int)
    for i in range(1, len(parts)):
        part_no[i] = part_no[i - 1] + 1 if src[i] == src[i - 1] else 0
    return {"xy": xy, "row_of_coord": src[cidx],
            "parts": list(zip(src.tolist(), part_no.tolist(), starts.tolist(), ends.tolist(), lengths.tolist()))}


MAX_PLINTH_M = 6.0        # a building floor is at most this far above the lowest ground under it
INTERIOR_STEP_M = 2.5     # spacing of terrain samples inside a footprint


def _interior_terrain_max(polys, pidx, dem, tf, top) -> np.ndarray:
    """Raise `top` (per building) to the highest terrain sample found inside each footprint, on a coarse grid. Corners alone miss a hill under the middle."""
    b = shapely.bounds(polys)
    for i in range(len(polys)):
        x0, y0, x1, y1 = b[i]
        if x1 - x0 < 2 * INTERIOR_STEP_M and y1 - y0 < 2 * INTERIOR_STEP_M:
            continue
        nx = min(60, max(2, int((x1 - x0) / INTERIOR_STEP_M)))
        ny = min(60, max(2, int((y1 - y0) / INTERIOR_STEP_M)))
        gx, gy = np.meshgrid(np.linspace(x0, x1, nx + 2)[1:-1], np.linspace(y0, y1, ny + 2)[1:-1])
        gx, gy = gx.ravel(), gy.ravel()
        inside = shapely.contains_xy(polys[i], gx, gy)
        if inside.any():
            zz = sample_bilinear(dem, tf, gx[inside], gy[inside])
            k = int(pidx[i])
            top[k] = max(top[k], float(zz.max()))
    return top


def _export_buildings(bsub: gpd.GeoDataFrame, dem, tf, origin, zones=None, zspec=None) -> list:
    if len(bsub) == 0:
        return []
    polys, pidx = shapely.get_parts(bsub.geometry.values, return_index=True)
    keep = shapely.get_type_id(polys) == 3
    polys, pidx = polys[keep], pidx[keep]
    rings, ridx = shapely.get_rings(polys, return_index=True)
    xy, cidx = shapely.get_coordinates(rings, return_index=True)
    z = sample_bilinear(dem, tf, xy[:, 0], xy[:, 1])
    bld_of_coord = pidx[ridx[cidx]]
    base = np.full(len(bsub), np.inf)       # lowest terrain under the footprint
    np.minimum.at(base, bld_of_coord, z)
    top = np.full(len(bsub), -np.inf)       # highest terrain under the footprint (corners and interior)
    np.maximum.at(top, bld_of_coord, z)
    top = _interior_terrain_max(polys, pidx, dem, tf, top)
    xs, ys, _ = master_to_unreal(xy[:, 0], xy[:, 1], 0.0, origin)
    ring_xy = np.round(np.column_stack([xs, ys]), 1)
    rstart = np.searchsorted(cidx, np.arange(len(rings)))
    rend = np.append(rstart[1:], len(cidx))
    attrs = _nan_to_none(bsub[BUILDING_FIELDS].to_dict("records"))
    for a in attrs:
        a["footprints_cm"] = []
    prev_poly = -1
    for r in range(len(rings)):
        poly = int(ridx[r])
        pts = ring_xy[rstart[r]:rend[r]].tolist()
        fp = attrs[int(pidx[poly])]["footprints_cm"]
        if poly != prev_poly:
            fp.append({"outer": pts, "holes": []})
            prev_poly = poly
        else:
            fp[-1]["holes"].append(pts)
    zone = _zone_at(bsub.geometry.representative_point(), zones, zspec)
    for i, a in enumerate(attrs):
        # Floor level = the highest ground under the footprint (plus a little), so no wall is ever buried on a slope; the walls
        # run down to ground_min_z_cm, so the downhill side shows as a plinth. A cap keeps extreme cliffs from making tall bunkers.
        floor_m = min(float(top[i]) + 0.12, float(base[i]) + MAX_PLINTH_M)
        a["base_z_cm"] = round(floor_m * 100 - origin.height_datum_m * 100, 1)
        a["ground_min_z_cm"] = round(float(base[i]) * 100 - origin.height_datum_m * 100, 1)
        a["zone"] = int(zone[i])   # 0 designed, 1 tier 2 (real position, free look), 2 tier 1 (real); see zones.py
    attrs.sort(key=lambda r: (r["osm_type"], r["osm_id"]))
    return attrs


def split_replaced_models(attrs: list) -> tuple[list, list]:
    """Pull buildings that a hand-made model replaces (landmark_models.py) out of the plain building list.

    Returns (remaining buildings, placement records). A placement keeps the real footprint centre, yaw of its long axis and base height.
    A relation (several outer pieces) models its largest piece, or every piece when the spec says all_pieces; unmodelled pieces stay as buildings.
    """
    keep, placed = [], []
    for a in attrs:
        spec = LANDMARK_MODELS.get(int(a["osm_id"]))
        if spec is None or (a["osm_type"] != "way" and not spec.get("relation")):
            keep.append(a)
            continue
        order = sorted(range(len(a["footprints_cm"])), key=lambda i: -Polygon(a["footprints_cm"][i]["outer"]).area)
        take = order if spec.get("all_pieces") else order[:1]
        for rank, fi in enumerate(take):
            outer = a["footprints_cm"][fi]["outer"]
            ob = oriented_box(outer)
            suffix = f"_{rank + 1}" if spec.get("all_pieces") else ""
            placed.append({
                "id": spec["id"] + suffix, "name": spec["name"], "asset": spec["asset"] + suffix, "builder": spec["builder"],
                "materials": spec["materials"], "opts": spec.get("opts", {}),
                "osm_id": int(a["osm_id"]), "designed_model": True,
                "location_cm": ob["centre_cm"], "base_z_cm": a["base_z_cm"], "yaw_deg": ob["yaw_deg"],
                "length_m": ob["length_m"], "width_m": ob["width_m"], "height_m": a.get("height_m"), "footprint_cm": outer,
            })
        rest = [fp for i, fp in enumerate(a["footprints_cm"]) if i not in take]
        if rest:
            keep.append({**a, "footprints_cm": rest})
    return keep, placed


def _zone_at(points, zones, zspec) -> np.ndarray:
    """Keep-real zone value (0 designed, 1 tier 2, 2 tier 1) at each point. Everything counts as tier 1 if no zones raster exists."""
    if zones is None:
        return np.full(len(points), 2, np.uint8)
    e, n = shapely.get_x(points.values), shapely.get_y(points.values)
    gmin_e, _, _, gmax_n = zspec["bounds"]
    col = np.clip(np.rint((e - gmin_e) / zspec["res"]).astype(int), 0, zones.shape[1] - 1)
    row = np.clip(np.rint((gmax_n - n) / zspec["res"]).astype(int), 0, zones.shape[0] - 1)
    return zones[row, col]


def _nan_to_none(records: list[dict]) -> list[dict]:
    """Missing numeric attributes come out of pandas as NaN, which is not valid JSON. Emit null instead."""
    for r in records:
        for k, v in r.items():
            if isinstance(v, float) and v != v:
                r[k] = None
    return records


def find_landmark(spec: dict, layers: dict, origin) -> dict:
    """Find a named feature in OSM data near a search hint. The hint is only a search area;
    the returned position always comes from the OSM feature."""
    from .crs import geodetic_to_master
    he, hn = geodetic_to_master(*spec["search_lonlat"])
    area = Point(he, hn).buffer(spec["search_radius_m"])
    pats = [re.compile(p, re.I) for p in spec["osm_name_patterns"]]
    best = None
    for layer_name, gdf in layers.items():
        if "name" not in gdf.columns:
            continue
        cand = gdf.iloc[gdf.sindex.query(area, predicate="intersects")]
        for _, row in cand.iterrows():
            name = row["name"] or ""
            if any(p.search(name) for p in pats):
                pt = row.geometry.representative_point() if row.geometry.geom_type != "Point" else row.geometry
                dist = pt.distance(Point(he, hn))
                key = (dist, layer_name, int(row["osm_id"]))
                if best is None or key < best[0]:
                    best = (key, {"found": True, "osm_name": name, "osm_layer": layer_name,
                                  "osm_type": row.get("osm_type", "node"), "osm_id": int(row["osm_id"]),
                                  "master_e": pt.x, "master_n": pt.y})
    if best is None:
        return {"found": False, "label": spec["label"]}
    out = best[1]
    out["label"] = spec["label"]
    return out


def nearest_drivable(roads: gpd.GeoDataFrame, e: float, n: float) -> dict:
    drv = roads[roads.drivable]
    idx = drv.sindex.nearest(Point(e, n), return_all=False)[1][0]
    row = drv.iloc[idx]
    d = row.geometry.project(Point(e, n))
    p = row.geometry.interpolate(d)
    p2 = row.geometry.interpolate(min(d + 5.0, row.geometry.length))
    p1 = row.geometry.interpolate(max(d - 5.0, 0.0))
    heading_deg = float(np.degrees(np.arctan2(-(p2.y - p1.y), p2.x - p1.x)))  # Unreal yaw: X east, Y south
    return {"segment_id": row.segment_id, "road_name": row["name"], "road_class": row.road_class,
            "master_e": p.x, "master_n": p.y, "distance_m": float(Point(e, n).distance(p)),
            "unreal_yaw_deg": round(heading_deg, 2)}


def _only_tiles() -> set:
    """Tile ids from PROJECTA_ONLY_TILES (comma separated) for a partial rerun; empty = all tiles."""
    import os
    return {x.strip() for x in os.environ.get("PROJECTA_ONLY_TILES", "").split(",") if x.strip()}


def tile_world(cfg: dict, reg: Registry) -> dict:
    gpkg = PROCESSED_DIR / "osm" / f"{cfg['id']}.gpkg"
    origin = world_origin(cfg)
    dem, tf = load_dem(cfg)
    zfile = GENERATED_DIR / "unreal" / cfg["id"] / "zones" / "keep_real.png"
    zones, zspec = None, None
    if zfile.exists():
        from PIL import Image
        from .terrain import grid_spec
        zones, zspec = np.asarray(Image.open(zfile)), grid_spec(cfg)
        if zones.shape != dem.shape:
            raise RuntimeError("zones raster does not match the terrain lattice; rerun `zones`")
    tiles = world_tiles(cfg)
    layers = {name: _read(gpkg, name) for name in
              ("road_segments", "buildings", "water_areas", "waterways", "railways", "landcover", "pois", "places",
               "coastline")}
    roads = layers["road_segments"]
    # buildings off the widened roads (designed adjustment; landmarks with hand-made models are never touched), see clearance.py
    from .clearance import clear_buildings
    layers["buildings"], clearance_stats = clear_buildings(layers["buildings"], roads, protect_ids=LANDMARK_MODELS.keys())
    print(f"   buildings: {clearance_stats['trimmed']} trimmed and {clearance_stats['dropped']} dropped "
          f"({clearance_stats['dropped_crossed_by_road']} crossed by a road) of {clearance_stats['buildings_in']}", flush=True)
    # junctions: rounded surfaces, kerbs, zebras and stop lines, from the unsegmentized centrelines (see junctions.py)
    from .junctions import find_junctions
    junctions_all = find_junctions(roads)
    j_xy = np.array([j["node"] for j in junctions_all]).reshape(-1, 2)
    print(f"   junctions: {len(junctions_all)} built", flush=True)
    roads["geometry"] = shapely.segmentize(roads.geometry.values, ROAD_SAMPLE_M)
    # bridges and flyovers: chains of touching bridge segments get one smooth deck profile (see structures.py)
    bc_roads, road_chain = None, np.full(len(roads), -1, int)
    rb = roads["bridge"].to_numpy(bool) & ~roads["tunnel"].to_numpy(bool)
    if rb.any():
        idx_b = np.nonzero(rb)[0]
        clear_b = [structures.road_clearance_m(int(v)) for v in roads["layer"].to_numpy()[idx_b]]
        bc_roads = structures.BridgeChains(roads.geometry.values[idx_b], clear_b, dem, tf, sample_bilinear)
        road_chain[idx_b] = bc_roads.chain_idx
    roads["_bchain"] = road_chain
    rails = layers["railways"]
    for col, default in (("bridge", False), ("tunnel", False), ("layer", 0), ("usage", ""), ("service", ""), ("operator", ""), ("ref", "")):
        if col not in rails.columns:
            rails[col] = default
    bc_rails, rail_chain = None, np.full(len(rails), -1, int)
    if len(rails):
        rbm = rails["bridge"].to_numpy(bool) & ~rails["tunnel"].to_numpy(bool)
        if rbm.any():
            idx_r = np.nonzero(rbm)[0]
            clear_r = [structures.rail_clearance_m(k, int(l)) for k, l in zip(rails["railway"].to_numpy()[idx_r], rails["layer"].to_numpy()[idx_r])]
            bc_rails = structures.BridgeChains(rails.geometry.values[idx_r], clear_r, dem, tf, sample_bilinear)
            rail_chain[idx_r] = bc_rails.chain_idx
    rails["_bchain"] = rail_chain

    ds_ids = [cfg["osm_source"], *cfg["dem_tiles"], *([cfg["building_fill_source"]] if cfg.get("building_fill_source") else [])]
    ds_hashes = reg.dataset_hashes(ds_ids)
    if len(ds_hashes) != len(ds_ids):
        raise RuntimeError("run `register-sources` first; dataset hashes missing from registry")
    cfg_hash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]
    fp = fingerprint(ds_hashes, {"world_cfg": cfg_hash})

    water_levels = {}  # (osm_type, osm_id) -> standing water level in metres, shared by all tiles
    lv_file = GENERATED_DIR / "unreal" / cfg["id"] / "water_levels.json"
    carved_levels = json.load(open(lv_file, encoding="utf-8"))["levels"] if lv_file.exists() else {}
    out_dir = ensure_dir(GENERATED_DIR / "unreal" / cfg["id"] / "tiles")
    bld_pts = layers["buildings"].geometry.representative_point()
    totals = {}
    tile_entries = []
    model_placements = []
    only = _only_tiles()
    for t in tiles:
        if only and t.id not in only:
            continue                 # PROJECTA_ONLY_TILES: rewrite just these tiles' files
        b = t.bounds
        tb = box(*b)
        doc = {"tile_id": t.id, "alias": alias_for(t), "world": cfg["id"], "pipeline_version": PIPELINE_VERSION,
               "input_fingerprint": fp, "bounds_master_m": list(b),
               "bounds_unreal_cm": [(b[0] - origin.easting) * 100, -(b[3] - origin.northing) * 100,
                                    (b[2] - origin.easting) * 100, -(b[1] - origin.northing) * 100]}

        # roads (vectorised: clip all, sample all heights in one call)
        rr = roads.iloc[np.sort(roads.sindex.query(tb, predicate="intersects"))]
        parts = _clip_lines(rr.geometry.values, tb, b)
        z_all = sample_bilinear(dem, tf, parts["xy"][:, 0], parts["xy"][:, 1])
        ground_z = z_all.copy()
        structure = rr["tunnel"].to_numpy(bool)[parts["row_of_coord"]]
        chain_row = rr["_bchain"].to_numpy()[parts["row_of_coord"]]
        on_bridge = chain_row >= 0
        if on_bridge.any():
            z_all[on_bridge] = bc_roads.z(chain_row[on_bridge], parts["xy"][on_bridge])
        if structure.any():
            src = rr.geometry.values[parts["row_of_coord"][structure]]
            ends_s = shapely.get_point(src, 0)
            ends_e = shapely.get_point(src, -1)
            z0 = sample_bilinear(dem, tf, shapely.get_x(ends_s), shapely.get_y(ends_s))
            z1 = sample_bilinear(dem, tf, shapely.get_x(ends_e), shapely.get_y(ends_e))
            frac = shapely.line_locate_point(src, shapely.points(parts["xy"][structure]), normalized=True)
            z_all[structure] = z0 + (z1 - z0) * frac
        pts_cm = _ue_array(parts["xy"], z_all, origin)
        ground_cm = _ue_array(parts["xy"], ground_z, origin)[:, 2]
        bridge_coord = on_bridge
        attrs = _nan_to_none(rr[ROAD_FIELDS].to_dict("records"))
        within = shapely.within(rr.geometry.values, tb)
        road_out = []
        for k, (row, part_no, s0, s1, length) in enumerate(parts["parts"]):
            rec = dict(attrs[row])
            rec["part"] = part_no
            rec["clipped"] = not bool(within[row])
            rec["length_m"] = round(length, 2)
            rec["points_cm"] = pts_cm[s0:s1].tolist()
            if bridge_coord[s0:s1].any():
                rec["ground_z_cm"] = np.round(ground_cm[s0:s1], 1).tolist()   # terrain under the deck, for the piers
            rec["mesh_ref"] = None
            road_out.append(rec)
        road_out.sort(key=lambda r: (r["segment_id"], r["part"]))
        doc["roads"] = road_out

        # junctions: owned by the tile containing the junction's node
        own = np.nonzero((j_xy[:, 0] >= b[0]) & (j_xy[:, 0] < b[2]) & (j_xy[:, 1] >= b[1]) & (j_xy[:, 1] < b[3]))[0]
        doc["junctions"] = [_export_junction(junctions_all[k], dem, tf, origin) for k in own]

        # merged road surfaces, paint and skirts (road_surface.py); the importer draws these instead of per-segment ribbons
        from .road_surface import build_tile as build_road_surface
        tb_pad = tb.buffer(60.0)
        rnear = roads.iloc[np.sort(roads.sindex.query(tb_pad, predicate="intersects"))]
        jnear = np.nonzero((j_xy[:, 0] >= b[0] - 80) & (j_xy[:, 0] < b[2] + 80) & (j_xy[:, 1] >= b[1] - 80) & (j_xy[:, 1] < b[3] + 80))[0]
        pad_polys = [p for k in jnear for p in junctions_all[k].get("pad_polys", [])]
        drape = lambda xy: _ue_points(np.asarray(xy, float).reshape(-1, 2), sample_bilinear(dem, tf, np.asarray(xy, float).reshape(-1, 2)[:, 0], np.asarray(xy, float).reshape(-1, 2)[:, 1]), origin)
        doc.update(build_road_surface(rnear, pad_polys, b, tf, drape))

        # buildings: whole footprint, owned by the tile containing its representative point
        bsub = layers["buildings"].iloc[np.sort(bld_pts.sindex.query(tb, predicate="contains"))]
        doc["buildings"], doc["replaced_models"] = split_replaced_models(_export_buildings(bsub, dem, tf, origin, zones, zspec))

        # areas and lines clipped to the tile
        for name, kind_col in (("water_areas", "kind"), ("landcover", "kind")):
            g = layers[name]
            sub = g.iloc[g.sindex.query(tb, predicate="intersects")]
            items = []
            for _, row in sub.iterrows():
                clipped = row.geometry.intersection(tb).simplify(0.5)
                for p in _polys(clipped):
                    item = {"osm_type": row.osm_type, "osm_id": int(row.osm_id), "kind": row[kind_col],
                            "name": row["name"], "outer": _ue_ring(p.exterior.coords, origin),
                            "holes": [_ue_ring(h.coords, origin) for h in p.interiors]}
                    if name == "water_areas":
                        key = (row.osm_type, int(row.osm_id))
                        if key not in water_levels:
                            measured = carved_levels.get(f"{key[0]}/{key[1]}")      # level from before the lake bed was carved (lakes.py)
                            water_levels[key] = measured if measured is not None else _standing_level_m(row.geometry, dem, tf)
                        item["outer_z_cm"] = _water_ring_z(row[kind_col], water_levels[key], p.exterior.coords, dem, tf, origin)
                    items.append(item)
            items.sort(key=lambda r: (r["osm_type"], r["osm_id"]))
            doc[name] = items
        for name, kind_col in (("waterways", "waterway"), ("railways", "railway"), ("coastline", None)):
            g = layers[name]
            sub = g.iloc[np.sort(g.sindex.query(tb, predicate="intersects"))]
            parts = _clip_lines(sub.geometry.values, tb, b)
            z = sample_bilinear(dem, tf, parts["xy"][:, 0], parts["xy"][:, 1])
            pts_cm = _ue_array(parts["xy"], z, origin)
            osm_ids = sub["osm_id"].to_numpy()
            kinds = sub[kind_col].to_numpy() if kind_col else None
            names = sub["name"].to_numpy() if "name" in sub.columns else None
            items = [{"osm_id": int(osm_ids[row]), "part": part_no,
                      "kind": kinds[row] if kinds is not None else "coastline",
                      "name": names[row] if names is not None else "",
                      "points_cm": pts_cm[s0:s1].tolist()}
                     for row, part_no, s0, s1, _ in parts["parts"]]
            if name == "railways" and len(sub):
                chain_c = sub["_bchain"].to_numpy()[parts["row_of_coord"]]
                onb = chain_c >= 0
                if onb.any():
                    z_deck = z.copy()
                    z_deck[onb] = bc_rails.z(chain_c[onb], parts["xy"][onb])
                    deck_cm = _ue_array(parts["xy"], z_deck, origin)
                    ground_cm_r = pts_cm[:, 2]
                else:
                    deck_cm = pts_cm
                for item, (row, part_no, s0, s1, _) in zip(items, parts["parts"]):
                    kd = str(kinds[row])
                    item["rail_class"] = structures.rail_class(kd, str(sub["service"].iloc[row] or ""), str(sub["usage"].iloc[row] or ""))
                    item["bridge"] = bool(sub["bridge"].iloc[row])
                    item["tunnel"] = bool(sub["tunnel"].iloc[row])
                    item["layer"] = int(sub["layer"].iloc[row] or 0)
                    item["ref"] = str(sub["ref"].iloc[row] or "")
                    item["operator"] = str(sub["operator"].iloc[row] or "")
                    if onb[s0:s1].any():
                        item["points_cm"] = deck_cm[s0:s1].tolist()
                        item["ground_z_cm"] = np.round(ground_cm_r[s0:s1], 1).tolist()
            items.sort(key=lambda r: (r["osm_id"], r["part"]))
            doc[name] = items
        for name, kind_col in (("pois", "kind"), ("places", "place")):
            g = layers[name]
            sub = g.iloc[np.sort(g.sindex.query(tb, predicate="contains"))]
            xy = shapely.get_coordinates(sub.geometry.values)
            z = sample_bilinear(dem, tf, xy[:, 0], xy[:, 1]) if len(xy) else np.zeros(0)
            loc = _ue_array(xy, z, origin)
            items = [{"osm_type": ot, "osm_id": int(oid), "kind": kd, "name": nm, "location_cm": loc[i].tolist()}
                     for i, (ot, oid, kd, nm) in enumerate(zip(sub["osm_type"], sub["osm_id"], sub[kind_col],
                                                               sub["name"]))]
            items.sort(key=lambda r: (r["osm_type"], r["osm_id"]))
            doc[name] = items

        counts = {"road_segments": len(doc["roads"]), "junctions": len(doc["junctions"]), "buildings": len(doc["buildings"]),
                  "water_areas": len(doc["water_areas"]), "landcover": len(doc["landcover"]),
                  "waterways": len(doc["waterways"]), "railways": len(doc["railways"]),
                  "pois": len(doc["pois"]), "places": len(doc["places"])}
        land_frac = float(np.mean(dem[_tile_window(t, tf, dem.shape)] != cfg["heightmap"]["sea_floor_m"]))
        doc["land_fraction"] = round(land_frac, 4)
        doc["counts"] = counts
        doc["attribution"] = ATTRIBUTION
        model_placements += doc["replaced_models"]
        with open(out_dir / f"{t.id}.json", "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        for k, v in counts.items():
            totals[k] = totals.get(k, 0) + v
        print(f"   {t.id} {str(alias_for(t)):16s} roads={counts['road_segments']:6d} "
              f"buildings={counts['buildings']:6d} land={land_frac:.2f}", flush=True)

        r = owning_region(t)
        reg.ensure_tile(t, world=cfg["id"], alias=alias_for(t), region=r.code if r else None,
                        state=r.state if r else None)
        reg.mark_processed(t.id, input_fingerprint=fp,
                           availability={"osm": True, "dem": True, "sea_only": land_frac == 0.0,
                                         "land_fraction": round(land_frac, 4)},
                           counts=counts, asset_status="exported_json", extra_deps=ds_ids)
        tile_entries.append({"tile_id": t.id, "alias": alias_for(t), "file": f"tiles/{t.id}.json",
                             "bounds_unreal_cm": doc["bounds_unreal_cm"], "land_fraction": doc["land_fraction"]})

    if only:
        # partial run: the world-wide files (world.json, landmark placements) would list only these tiles, so keep the old ones
        return {"tiles": len(tile_entries), "fingerprint": fp, "totals": totals, "partial": sorted(only)}
    write_model_placements(out_dir.parent / "landmarks" / "landmark_models.json", model_placements)

    # landmarks, spawn, destination
    lm_layers = {k: layers[k] for k in ("pois", "places", "landcover", "buildings", "water_areas")}
    landmarks = {}
    for key, spec in cfg["landmarks"].items():
        lm = find_landmark(spec, lm_layers, origin)
        if lm["found"]:
            z = float(sample_bilinear(dem, tf, [lm["master_e"]], [lm["master_n"]])[0])
            lm["location_cm"] = _ue_points(np.array([[lm["master_e"], lm["master_n"]]]), np.array([z]), origin)[0]
            road = nearest_drivable(roads, lm["master_e"], lm["master_n"])
            rz = float(sample_bilinear(dem, tf, [road["master_e"]], [road["master_n"]])[0])
            road["location_cm"] = _ue_points(np.array([[road["master_e"], road["master_n"]]]),
                                             np.array([rz]), origin)[0]
            lm["nearest_drivable_road"] = road
        landmarks[key] = lm

    world_doc = {
        "world": cfg["id"], "name": cfg["name"], "pipeline_version": PIPELINE_VERSION, "input_fingerprint": fp,
        "origin": origin.to_dict(), "tiles": tile_entries, "landmarks": landmarks,
        "heightmaps": "heightmaps/heightmaps.json", "attribution": ATTRIBUTION,
    }
    with open(GENERATED_DIR / "unreal" / cfg["id"] / "world.json", "w", encoding="utf-8") as f:
        json.dump(world_doc, f, ensure_ascii=False, indent=2, allow_nan=False)
    return {"tiles": len(tiles), "fingerprint": fp, "totals": totals,
            "landmarks": {k: {kk: v.get(kk) for kk in ("found", "osm_name", "osm_layer", "osm_id")}
                          for k, v in landmarks.items()}}


def _export_junction(j: dict, dem, tf, origin) -> dict:
    """A junction from junctions.py in Unreal cm, every point draped on the terrain (the road bed under it)."""
    def drape(xy) -> list:
        xy = np.asarray(xy, float).reshape(-1, 2)
        return _ue_points(xy, sample_bilinear(dem, tf, xy[:, 0], xy[:, 1]), origin)

    def strip(s):
        a, b = drape([s["a"], s["b"]])
        return {"a_cm": a, "b_cm": b, "width_m": s["width_m"]}
    return {"node_cm": drape([j["node"]])[0], "radius_m": j["radius_m"], "top_class": j["top_class"],
            "pads": [{"verts_cm": drape(p["verts"]), "tris": p["tris"]} for p in j["pads"]],
            "kerbs": [drape(k) for k in j["kerbs"]],
            "zebras": [strip(z) for z in j["zebras"]], "stop_lines": [strip(z) for z in j["stop_lines"]]}


def _tile_window(t, tf, shape):
    c0, r0 = (t.bounds[0] - tf.c) / tf.a, (t.bounds[3] - tf.f) / tf.e
    c1, r1 = (t.bounds[2] - tf.c) / tf.a, (t.bounds[1] - tf.f) / tf.e
    r0, r1 = max(int(round(r0)), 0), min(int(round(r1)), shape[0])
    c0, c1 = max(int(round(c0)), 0), min(int(round(c1)), shape[1])
    return (slice(r0, r1), slice(c0, c1))
