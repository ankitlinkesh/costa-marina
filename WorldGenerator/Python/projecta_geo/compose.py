"""Compose a compact world from pieces of a processed one (Forza Horizon style compression, by cutting, never stretching).

A world with a "compose" block in worlds.json is built from another world's processed data (its GeoPackage and raw DEM):
each piece is a lon/lat box of the source kept at real 1:1 scale; the first piece stays where it is, every following
piece is moved (translated only) so that its top edge meets the previous piece's bottom edge and the alignment road
(the ECR) crosses the seam at the same x. Everything between the pieces is cut out. Shapes are never scaled or bent.

Outputs (the rest of the pipeline then runs on the new world id as usual):
  Data/Processed/osm/<id>.gpkg            every layer, clipped to the pieces and moved
  Data/Processed/terrain/<id>_composed.tif the source's raw DEM resampled through the same moves onto the new world's
                                           grid, blended across each seam over blend_m
  Data/Processed/compose/<id>.json         the moves, the new clip box and the moved landmark search points
                                           (regions.world_config merges this into the world's config)

Roads cut at a seam get new end nodes; ends of the two sides that meet within SNAP_M of each other (the alignment road,
by construction) are snapped together and share one node, so the road network stays connected through the seam.
The coastline is joined across each seam with a straight segment, so land and sea stay closed polygons.
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import pyogrio
import rasterio
import shapely
from shapely.affinity import translate
from shapely.geometry import LineString, box
from shapely.ops import linemerge

from .config import MASTER_CRS, PROCESSED_DIR, ensure_dir
from .regions import _to_geodetic, _to_master

LINE_LAYERS = ("road_segments", "railways", "waterways", "coastline")
AREA_LAYERS = ("water_areas", "landcover")
POINT_LAYERS = ("pois", "places", "road_nodes")
SNAP_M = 25.0
EXTEND_M = 15000.0           # the coast beyond the first and last piece, so it crosses the world frame's edges
NEW_NODE_BASE = 9_000_000_000_000_000


def sidecar_path(world_id: str):
    return PROCESSED_DIR / "compose" / f"{world_id}.json"


def piece_boxes(spec: dict) -> list:
    """Master-CRS rectangles of the pieces (bounds of each lon/lat box)."""
    return [box(*_to_master(box(*p["bbox_lonlat"]).segmentize(0.002)).bounds) for p in spec["pieces"]]


def _align_x(roads: gpd.GeoDataFrame, y: float, x0: float, x1: float, names, refs) -> float | None:
    """Mean x where the alignment road crosses the horizontal line y within [x0, x1]."""
    sel = roads["name"].fillna("").str.contains("|".join(names), regex=True) | roads["ref"].fillna("").isin(refs)
    line = LineString([(x0, y), (x1, y)])
    xs = []
    for g in roads.geometry[sel & roads.intersects(line)]:
        hit = g.intersection(line)
        for p in getattr(hit, "geoms", [hit]):
            if p.geom_type == "Point":
                xs.append(p.x)
    return float(np.mean(xs)) if xs else None


def compute_moves(spec: dict, roads: gpd.GeoDataFrame) -> list[tuple[float, float]]:
    boxes = piece_boxes(spec)
    names, refs = spec.get("align_road_names", []), spec.get("align_refs", [])
    moves = [(0.0, 0.0)]
    for i in range(1, len(boxes)):
        pb, b = boxes[i - 1], boxes[i]
        pdx, pdy = moves[-1]
        seam_y = pb.bounds[1] + pdy                      # previous piece's bottom, where it now is
        dy = seam_y - b.bounds[3]
        xa = _align_x(roads, pb.bounds[1] + 1.0, pb.bounds[0], pb.bounds[2], names, refs)
        xb = _align_x(roads, b.bounds[3] - 1.0, b.bounds[0], b.bounds[2], names, refs)
        if xa is None or xb is None:
            raise RuntimeError(f"alignment road not found at seam {i} ({spec['pieces'][i]['name']})")
        dx = (xa + pdx) - xb
        moves.append((float(dx), float(dy)))
    return moves


def _clip_move(gdf: gpd.GeoDataFrame, b, dx: float, dy: float, whole: bool = False) -> gpd.GeoDataFrame:
    sub = gdf.iloc[gdf.sindex.query(b, predicate="intersects")].copy()
    if not len(sub):
        return sub
    if whole:                                            # whole features owned by their representative point
        sub = sub[sub.geometry.representative_point().within(b)].copy()
    else:
        sub["geometry"] = sub.geometry.intersection(b)
        sub = sub[~sub.geometry.is_empty]
    sub["geometry"] = [translate(g, dx, dy) for g in sub.geometry]
    return sub


def _explode_lines(sub: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    sub = sub.copy()
    sub["geometry"] = [linemerge(g) if g.geom_type == "MultiLineString" else g for g in sub.geometry]
    sub = sub.explode(index_parts=True)
    sub = sub[sub.geom_type == "LineString"]
    return sub


def compose_layers(spec: dict, src_gpkg, out_gpkg, moves) -> dict:
    boxes = piece_boxes(spec)
    stats = {}
    if out_gpkg.exists():
        out_gpkg.unlink()
    new_node = [NEW_NODE_BASE]
    for layer in pyogrio.list_layers(src_gpkg)[:, 0]:
        gdf = gpd.read_file(src_gpkg, layer=layer, engine="pyogrio")
        parts = []
        for pi, (b, (dx, dy)) in enumerate(zip(boxes, moves)):
            if layer == "buildings":
                sub = _clip_move(gdf, b, dx, dy, whole=True)
            elif layer in POINT_LAYERS:
                sub = gdf.iloc[gdf.sindex.query(b, predicate="contains")].copy()   # (the box contains the point)
                sub["geometry"] = [translate(g, dx, dy) for g in sub.geometry]
            else:
                cb = b
                if layer == "coastline":
                    # the land/sea split (terrain.land_polygon) needs the coast to run off the frame: the first piece's
                    # coast continues north and the last piece's south past the frame (EXTEND_M), not cut at the piece
                    x0, y0, x1, y1 = b.bounds
                    cb = box(x0, y0 - (EXTEND_M if pi == len(boxes) - 1 else 0.0), x1, y1 + (EXTEND_M if pi == 0 else 0.0))
                sub = _clip_move(gdf, cb, dx, dy)
                if layer in LINE_LAYERS:
                    sub = _explode_lines(sub)
                elif len(sub):
                    sub = sub[sub.geom_type.isin(["Polygon", "MultiPolygon"])]
            if layer == "road_segments" and len(sub):
                # parts of a cut segment: unique ids; an end that is not one of the original ends gets a new node
                orig = gdf.set_index("segment_id").geometry
                a, z = [], []
                for sid, g, fa, ta in zip(sub["segment_id"], sub.geometry, sub["from_node"], sub["to_node"]):
                    o = translate(orig[sid], dx, dy)
                    p0, p1 = shapely.Point(g.coords[0]), shapely.Point(g.coords[-1])
                    o0, o1 = shapely.Point(o.coords[0]), shapely.Point(o.coords[-1])
                    if p0.distance(o0) > 0.01:
                        new_node[0] += 1
                        fa = new_node[0]
                    if p1.distance(o1) > 0.01:
                        new_node[0] += 1
                        ta = new_node[0]
                    a.append(fa)
                    z.append(ta)
                sub["from_node"], sub["to_node"] = a, z         # (duplicate segment ids are made unique below)
                sub["_piece"] = pi
            parts.append(sub)
        out = gpd.GeoDataFrame(gpd.pd.concat(parts, ignore_index=True), crs=gdf.crs) if parts else gdf.iloc[:0]
        if layer == "road_segments":
            out = _snap_seams(out, boxes, moves)
            out = out.drop(columns=["_piece"])
            out["segment_id"] = _unique(out["segment_id"].astype(str).tolist())
        if layer == "coastline":
            out = _join_coast(out, boxes, moves)
        out = out.set_crs(MASTER_CRS, allow_override=True)
        out.to_file(out_gpkg, layer=layer, driver="GPKG", engine="pyogrio")
        stats[layer] = int(len(out))
    return stats


def _unique(ids):
    seen, out = {}, []
    for s in ids:
        n = seen.get(s, 0)
        out.append(s if n == 0 else f"{s}_{n}")
        seen[s] = n + 1
    return out


def _seam_ys(boxes, moves):
    return [boxes[i - 1].bounds[1] + moves[i - 1][1] for i in range(1, len(boxes))]


def _snap_seams(roads: gpd.GeoDataFrame, boxes, moves) -> gpd.GeoDataFrame:
    """Join cut road ends that meet at a seam: snap both ends to their midpoint and give them one node id."""
    roads = roads.reset_index(drop=True)
    geoms = list(roads.geometry)
    fr, to = roads["from_node"].to_numpy().copy(), roads["to_node"].to_numpy().copy()
    for si, y in enumerate(_seam_ys(boxes, moves), start=1):
        ends = []        # (row, which end, x, piece)
        for r, (g, pc) in enumerate(zip(geoms, roads["_piece"])):
            if pc not in (si - 1, si):
                continue
            for which, (x, yy) in ((0, g.coords[0][:2]), (1, g.coords[-1][:2])):
                node = fr[r] if which == 0 else to[r]
                if node > NEW_NODE_BASE and abs(yy - y) < 2.0:
                    ends.append((r, which, x, pc))
        upper = [e for e in ends if e[3] == si - 1]
        lower = [e for e in ends if e[3] == si]
        used = set()
        for ru, wu, xu, _ in upper:
            best = min(((abs(xl - xu), j) for j, (_, _, xl, _) in enumerate(lower) if j not in used), default=None)
            if best is None or best[0] > SNAP_M:
                continue
            used.add(best[1])
            rl, wl, xl, _ = lower[best[1]]
            mid = ((xu + xl) / 2.0, y)
            node = NEW_NODE_BASE // 2 + si * 100000 + len(used)
            for r, w in ((ru, wu), (rl, wl)):
                c = list(geoms[r].coords)
                c[0 if w == 0 else -1] = mid + tuple(c[0 if w == 0 else -1][2:])
                geoms[r] = LineString(c)
                if w == 0:
                    fr[r] = node
                else:
                    to[r] = node
    roads["geometry"], roads["from_node"], roads["to_node"] = geoms, fr, to
    return roads


def _join_coast(coast: gpd.GeoDataFrame, boxes, moves) -> gpd.GeoDataFrame:
    """Close the coastline across each seam: join the coast end on the seam in one piece to the one in the other."""
    extra = []
    for si, y in enumerate(_seam_ys(boxes, moves), start=1):
        starts, ends = [], []
        for g in coast.geometry:
            for pt, lst in ((g.coords[0], starts), (g.coords[-1], ends)):
                if abs(pt[1] - y) < 2.0:
                    lst.append(pt[:2])
        for e in ends:                                   # a coast line ending on the seam continues at the nearest start
            if starts:
                s = min(starts, key=lambda p: abs(p[0] - e[0]))
                if abs(s[0] - e[0]) > 0.01:
                    extra.append(LineString([e, s]))
                starts.remove(s)
    if extra:
        add = gpd.GeoDataFrame({"osm_type": ["compose"] * len(extra), "osm_id": list(range(-1, -len(extra) - 1, -1)),
                                "geometry": extra}, crs=coast.crs)
        coast = gpd.GeoDataFrame(gpd.pd.concat([coast, add], ignore_index=True), crs=coast.crs)
    return coast


def compose_dem(spec: dict, src_tif, out_tif, grid: dict, moves) -> dict:
    """Heights for the new grid: each piece's source heights under its move, weights feathered over blend_m at seams."""
    boxes = piece_boxes(spec)
    blend = float(spec.get("blend_m", 300.0))
    with rasterio.open(src_tif) as s:
        src, stf = s.read(1).astype(np.float32), s.transform
    h, w = grid["height"], grid["width"]
    tf = grid["transform"]
    cols, rows = np.meshgrid(np.arange(w), np.arange(h))
    xs, ys = rasterio.transform.xy(tf, rows.ravel(), cols.ravel())
    xs, ys = np.asarray(xs), np.asarray(ys)
    num = np.zeros(xs.shape, np.float64)
    den = np.zeros(xs.shape, np.float64)
    inv = ~stf
    for b, (dx, dy) in zip(boxes, moves):
        y0, y1 = b.bounds[1] + dy, b.bounds[3] + dy
        t = np.minimum((ys - y0) / blend + 0.5, (y1 - ys) / blend + 0.5)
        wgt = np.clip(t, 0.0, 1.0)
        wgt = wgt * wgt * (3 - 2 * wgt)
        if not (wgt > 0).any():
            continue
        c, r = inv * (xs - dx, ys - dy)
        r = np.clip(np.round(r).astype(int), 0, src.shape[0] - 1)
        c = np.clip(np.round(c).astype(int), 0, src.shape[1] - 1)
        num += wgt * src[r, c]
        den += wgt
    # beyond the first and last piece: that piece's own source heights continue
    outside = den == 0
    if outside.any():
        y_first, y_last = boxes[0].bounds[3] + moves[0][1], boxes[-1].bounds[1] + moves[-1][1]
        for sel, (dx, dy) in ((outside & (ys >= y_first), moves[0]), (outside & (ys <= y_last), moves[-1])):
            c, r = inv * (xs[sel] - dx, ys[sel] - dy)
            r = np.clip(np.round(r).astype(int), 0, src.shape[0] - 1)
            c = np.clip(np.round(c).astype(int), 0, src.shape[1] - 1)
            num[sel] = src[r, c]
            den[sel] = 1.0
    dem = np.where(den > 0, num / np.maximum(den, 1e-9), np.nan).reshape(h, w).astype(np.float32)
    ensure_dir(out_tif.parent)
    with rasterio.open(out_tif, "w", driver="GTiff", width=w, height=h, count=1, dtype="float32", crs=MASTER_CRS,
                       transform=tf, compress="deflate", nodata=np.nan) as dst:
        dst.write(dem, 1)
    return {"nan_px": int(np.isnan(dem).sum()), "min_m": float(np.nanmin(dem)), "max_m": float(np.nanmax(dem))}


def plan(cfg: dict) -> dict:
    """Moves, new clip box (lon/lat) and moved landmark search points; written to the sidecar."""
    from .regions import world_config
    spec = cfg["compose"]
    src = world_config(spec["from_world"])
    roads = gpd.read_file(PROCESSED_DIR / "osm" / f"{src['id']}.gpkg", layer="road_segments", engine="pyogrio",
                          columns=["name", "ref"])
    moves = compute_moves(spec, roads)
    boxes = piece_boxes(spec)
    moved = shapely.unary_union([translate(b, dx, dy) for b, (dx, dy) in zip(boxes, moves)])
    clip = _to_geodetic(box(*moved.bounds).segmentize(500.0)).bounds
    landmarks = {}
    for key, lm in src.get("landmarks", {}).items():
        lm = dict(lm)
        p = _to_master(shapely.Point(*lm["search_lonlat"]))
        for b, (dx, dy) in zip(boxes, moves):
            if b.contains(p):
                q = _to_geodetic(translate(p, dx, dy))
                lm["search_lonlat"] = [round(q.x, 6), round(q.y, 6)]
                break
        landmarks[key] = lm
    side = {"from_world": src["id"], "moves_m": [[round(dx, 2), round(dy, 2)] for dx, dy in moves],
            "pieces": [p["name"] for p in spec["pieces"]], "clip_bbox_lonlat": [round(v, 5) for v in clip],
            "landmarks": landmarks, "seams_master_y": [round(y, 2) for y in _seam_ys(boxes, moves)],
            "area_km2": round(moved.area / 1e6, 1)}
    path = sidecar_path(cfg["id"])
    ensure_dir(path.parent)
    json.dump(side, open(path, "w", encoding="utf-8"), indent=1)
    return side


def compose_world(cfg_id: str) -> dict:
    """Run the whole compose stage for world cfg_id."""
    from .regions import world_config
    from .terrain import grid_spec
    cfg = world_config(cfg_id)
    side = plan(cfg)
    cfg = world_config(cfg_id)                           # now with the sidecar's clip box
    src_id = cfg["compose"]["from_world"]
    moves = [tuple(m) for m in side["moves_m"]]
    stats = compose_layers(cfg["compose"], PROCESSED_DIR / "osm" / f"{src_id}.gpkg",
                           ensure_dir(PROCESSED_DIR / "osm") / f"{cfg_id}.gpkg", moves)
    dem = compose_dem(cfg["compose"], PROCESSED_DIR / "terrain" / f"{src_id}_dem_raw.tif",
                      PROCESSED_DIR / "terrain" / f"{cfg_id}_composed.tif", grid_spec(cfg), moves)
    return {"plan": side, "layers": stats, "dem": dem}
