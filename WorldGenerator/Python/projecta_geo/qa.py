"""Quality assurance for a processed world.

Checks
  coords       geodetic -> Unreal -> geodetic round trip on tile corners (< 1 mm)
  road_seams   every road end on a shared tile edge has a partner in the neighbour tile
               at the same position and height (< 1 cm)
  line_seams   same for waterways, railways and coastline
  terrain      neighbouring heightmaps share identical edge rows/columns
  network      connected components of the drivable road graph
  route        a drivable path exists from the spawn landmark to the destination,
               respecting one-way streets
  provenance   share of inferred (non-tag) attributes, reported, not failed

Writes Data/Processed/qa/<world>_qa.json and Documentation/QA/<world>.md and
updates qa_status for every tile in the registry.
"""
from __future__ import annotations

import json
import warnings
from collections import defaultdict

import geopandas as gpd
import networkx as nx
import numpy as np
import rasterio
from rasterio.errors import NotGeoreferencedWarning

from .config import GENERATED_DIR, PROCESSED_DIR, PROJECT_ROOT, ensure_dir
from .crs import geodetic_to_unreal, master_to_geodetic, unreal_to_geodetic
from .regions import world_origin, world_tiles
from .registry import Registry
from .tiles import TileKey

SEAM_TOL_CM = 1.0


def _load_tile(world: str, tile_id: str) -> dict | None:
    p = GENERATED_DIR / "unreal" / world / "tiles" / f"{tile_id}.json"
    if not p.exists():
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def check_coords(cfg) -> dict:
    origin = world_origin(cfg)
    worst = 0.0
    n = 0
    for t in world_tiles(cfg):
        for e, nn in ((t.bounds[0], t.bounds[1]), (t.bounds[2], t.bounds[3]), t.center):
            lon, lat = master_to_geodetic(e, nn)
            x, y, z = geodetic_to_unreal(lon, lat, 12.34, origin)
            lon2, lat2, h2 = unreal_to_geodetic(x, y, z, origin)
            # convert angular error to metres (approx; 1 deg lat = 111 km)
            err_m = max(abs(lon2 - lon) * 111_320 * np.cos(np.radians(lat)), abs(lat2 - lat) * 110_574,
                        abs(h2 - 12.34))
            worst = max(worst, float(err_m))
            n += 1
    return {"status": "passed" if worst < 1e-3 else "failed", "points": n, "max_error_m": worst}


def _edge_ends(doc: dict, layer: str, edge: str, key_field: str):
    """Endpoints of clipped lines lying exactly on the given tile edge (Unreal cm)."""
    x0, y0, x1, y1 = doc["bounds_unreal_cm"]  # x0 west, y0 north, x1 east, y1 south
    axis, value = {"E": (0, x1), "W": (0, x0), "N": (1, y0), "S": (1, y1)}[edge]
    out = []
    for item in doc.get(layer, []):
        pts = item["points_cm"]
        for p in (pts[0], pts[-1]):
            if abs(p[axis] - value) <= 0.05:  # coordinates are rounded to 0.1 cm
                out.append((str(item[key_field]), p))
    return out


def check_seams(cfg, layer: str, key_field: str) -> dict:
    world = cfg["id"]
    tiles = {t.id: t for t in world_tiles(cfg)}
    docs = {tid: _load_tile(world, tid) for tid in tiles}
    pairs = 0
    matched = 0
    unmatched = []
    worst = 0.0
    per_tile_fail = defaultdict(int)
    for tid, t in tiles.items():
        for direction, other in (("E", TileKey(2, t.col + 1, t.row)), ("N", TileKey(2, t.col, t.row + 1))):
            if other.id not in tiles or docs[tid] is None or docs[other.id] is None:
                continue
            opposite = {"E": "W", "N": "S"}[direction]
            a = _edge_ends(docs[tid], layer, direction, key_field)
            b = _edge_ends(docs[other.id], layer, opposite, key_field)
            pool = defaultdict(list)
            for k, p in b:
                pool[k].append(p)
            for k, p in a:
                pairs += 1
                cands = pool.get(k, [])
                if not cands:
                    unmatched.append({"tile": tid, "neighbour": other.id, "id": k, "point_cm": p})
                    per_tile_fail[tid] += 1
                    continue
                d = [float(np.linalg.norm(np.subtract(p, q))) for q in cands]
                i = int(np.argmin(d))
                if d[i] <= SEAM_TOL_CM:
                    matched += 1
                    worst = max(worst, d[i])
                    cands.pop(i)
                else:
                    unmatched.append({"tile": tid, "neighbour": other.id, "id": k, "point_cm": p, "gap_cm": d[i]})
                    per_tile_fail[tid] += 1
            leftover = sum(len(v) for v in pool.values())
            if leftover:
                per_tile_fail[other.id] += leftover
                unmatched.extend({"tile": other.id, "neighbour": tid, "id": k, "point_cm": p, "side": "b_only"}
                                 for k, ps in pool.items() for p in ps)
    return {"status": "passed" if not unmatched else "failed", "seam_crossings": pairs, "matched": matched,
            "unmatched": len(unmatched), "max_gap_cm": worst, "examples": unmatched[:10],
            "per_tile_fail": dict(per_tile_fail)}


def check_terrain(cfg) -> dict:
    hm_dir = GENERATED_DIR / "unreal" / cfg["id"] / "heightmaps"
    meta = json.loads((hm_dir / "heightmaps.json").read_text(encoding="utf-8"))
    grid = {}
    for e in meta["tiles"]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NotGeoreferencedWarning)
            with rasterio.open(hm_dir / e["file"]) as src:
                grid[(e["x"], e["y"])] = src.read(1)
    bad = []
    edges = 0
    for (x, y), a in grid.items():
        if (x + 1, y) in grid:
            edges += 1
            if not np.array_equal(a[:, -1], grid[(x + 1, y)][:, 0]):
                bad.append(f"x{x}_y{y} | x{x + 1}_y{y}")
        if (x, y + 1) in grid:
            edges += 1
            if not np.array_equal(a[-1, :], grid[(x, y + 1)][0, :]):
                bad.append(f"x{x}_y{y} / x{x}_y{y + 1}")
    return {"status": "passed" if not bad else "failed", "shared_edges": edges, "mismatched": bad}


def road_graph(gpkg) -> tuple[nx.DiGraph, gpd.GeoDataFrame]:
    roads = gpd.read_file(gpkg, layer="road_segments", engine="pyogrio",
                          columns=["segment_id", "from_node", "to_node", "oneway", "drivable", "road_class",
                                   "name", "ref"],
                          where="drivable = 1")
    g = nx.DiGraph()
    lengths = roads.geometry.length.to_numpy()
    for (a, b, ow, sid), length in zip(roads[["from_node", "to_node", "oneway", "segment_id"]].itertuples(
            index=False), lengths):
        edges = [(a, b)] if ow == 1 else ([(b, a)] if ow == -1 else [(a, b), (b, a)])
        for u, v in edges:
            if not g.has_edge(u, v) or g[u][v]["length"] > length:
                g.add_edge(u, v, length=float(length), segment_id=sid)
    return g, roads


def check_network_and_route(cfg) -> tuple[dict, dict]:
    gpkg = PROCESSED_DIR / "osm" / f"{cfg['id']}.gpkg"
    g, roads = road_graph(gpkg)
    und = g.to_undirected(as_view=True)
    comps = sorted(nx.connected_components(und), key=len, reverse=True)
    seg_len = dict(zip(roads.segment_id, roads.geometry.length))
    total_len = float(sum(seg_len.values()))
    main = comps[0]
    main_len = sum(d["length"] for u, v, d in g.edges(data=True) if u in main) / 2  # two-way counted twice approx
    network = {"drivable_segments": len(roads), "drivable_km": round(total_len / 1000, 1),
               "nodes": g.number_of_nodes(), "components": len(comps),
               "largest_component_node_share": round(len(main) / max(g.number_of_nodes(), 1), 4),
               "status": "passed" if len(main) / max(g.number_of_nodes(), 1) > 0.9 else "warnings"}
    del main_len

    world = json.loads((GENERATED_DIR / "unreal" / cfg["id"] / "world.json").read_text(encoding="utf-8"))
    lms = world["landmarks"]
    route = {"status": "failed"}
    if lms.get("spawn", {}).get("found") and lms.get("destination", {}).get("found"):
        by_id = roads.set_index("segment_id")
        s_seg = by_id.loc[lms["spawn"]["nearest_drivable_road"]["segment_id"]]
        d_seg = by_id.loc[lms["destination"]["nearest_drivable_road"]["segment_id"]]
        best = None
        for s in (s_seg.from_node, s_seg.to_node):
            for d in (d_seg.from_node, d_seg.to_node):
                try:
                    length, path = nx.single_source_dijkstra(g, s, d, weight="length")
                except nx.NetworkXNoPath:
                    continue
                if best is None or length < best[0]:
                    best = (length, path)
        if best:
            length, path = best
            segs = [g[u][v]["segment_id"] for u, v in zip(path[:-1], path[1:])]
            info = by_id.loc[segs]
            seg_lengths = info.geometry.length
            by_class = (seg_lengths.groupby(info.road_class).sum() / 1000).round(2).sort_values(ascending=False)
            named = info.assign(L=seg_lengths).groupby(info["name"].where(info["name"] != "", info["ref"]))["L"].sum()
            named = (named[named.index != ""] / 1000).round(2).sort_values(ascending=False).head(8)
            route = {"status": "passed", "from": lms["spawn"]["osm_name"], "to": lms["destination"]["osm_name"],
                     "length_km": round(length / 1000, 2), "segments": len(segs),
                     "km_by_class": by_class.to_dict(), "main_roads_km": named.to_dict(),
                     "respects_oneway": True}
            out = ensure_dir(PROCESSED_DIR / "qa") / f"{cfg['id']}_route.geojson"
            gpd.GeoDataFrame(info[["road_class", "name", "ref", "geometry"]].reset_index(), geometry="geometry",
                             crs=roads.crs).to_crs(4326).to_file(out, driver="GeoJSON", engine="pyogrio")
            route["geojson"] = str(out)
        else:
            route = {"status": "failed", "reason": "no directed path between spawn and destination roads"}
    else:
        route = {"status": "failed", "reason": "landmark not found in OSM data",
                 "spawn_found": lms.get("spawn", {}).get("found"),
                 "destination_found": lms.get("destination", {}).get("found")}
    return network, route


def check_provenance(cfg) -> dict:
    gpkg = PROCESSED_DIR / "osm" / f"{cfg['id']}.gpkg"
    r = gpd.read_file(gpkg, layer="road_segments", engine="pyogrio", ignore_geometry=True,
                      columns=["lanes_source", "surface_source", "class_source", "drivable"])
    b = gpd.read_file(gpkg, layer="buildings", engine="pyogrio", ignore_geometry=True, columns=["height_source"])
    share = lambda s: {k: round(v, 4) for k, v in s.value_counts(normalize=True).items()}  # noqa: E731
    return {"status": "info", "road_lanes_source": share(r.lanes_source), "road_surface_source": share(r.surface_source),
            "road_class_source": share(r.class_source), "building_height_source": share(b.height_source)}


def run_qa(cfg, reg: Registry) -> dict:
    checks = {"coords": check_coords(cfg),
              "road_seams": check_seams(cfg, "roads", "segment_id"),
              "waterway_seams": check_seams(cfg, "waterways", "osm_id"),
              "railway_seams": check_seams(cfg, "railways", "osm_id"),
              "coastline_seams": check_seams(cfg, "coastline", "osm_id"),
              "terrain": check_terrain(cfg)}
    network, route = check_network_and_route(cfg)
    checks["network"] = network
    checks["route"] = route
    checks["provenance"] = check_provenance(cfg)
    statuses = [c["status"] for c in checks.values()]
    overall = "failed" if "failed" in statuses else ("warnings" if "warnings" in statuses else "passed")
    summary = {"overall": overall, **{k: v["status"] for k, v in checks.items()},
               "route_km": route.get("length_km"), "road_seam_crossings": checks["road_seams"]["seam_crossings"],
               "road_seam_unmatched": checks["road_seams"]["unmatched"]}
    report = {"world": cfg["id"], "summary": summary, "checks": checks}

    seam_fail = defaultdict(int)
    for k in ("road_seams", "waterway_seams", "railway_seams", "coastline_seams"):
        for tid, n in checks[k]["per_tile_fail"].items():
            seam_fail[tid] += n
    for t in world_tiles(cfg):
        status = "failed" if seam_fail.get(t.id) or _load_tile(cfg["id"], t.id) is None else "passed"
        reg.set_qa(t.id, status, {"seam_failures": seam_fail.get(t.id, 0), "terrain": checks["terrain"]["status"]})

    out = ensure_dir(PROCESSED_DIR / "qa") / f"{cfg['id']}_qa.json"
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    _write_markdown(cfg, report)
    return report


def _write_markdown(cfg, report):
    c = report["checks"]
    lines = [f"# QA report: {cfg['name']} (`{cfg['id']}`)", "",
             "Generated by `python -m projecta_geo qa`. Do not edit by hand.", "",
             f"**Overall: {report['summary']['overall']}**", "", "| Check | Status | Detail |", "|---|---|---|",
             f"| Coordinate round trip | {c['coords']['status']} | {c['coords']['points']} points, max error "
             f"{c['coords']['max_error_m']:.2e} m |"]
    for k, label in (("road_seams", "Road seams"), ("waterway_seams", "Waterway seams"),
                     ("railway_seams", "Railway seams"), ("coastline_seams", "Coastline seams")):
        s = c[k]
        lines.append(f"| {label} | {s['status']} | {s['matched']}/{s['seam_crossings']} matched, "
                     f"max gap {s['max_gap_cm']:.2f} cm, {s['unmatched']} unmatched |")
    t = c["terrain"]
    lines.append(f"| Terrain seams | {t['status']} | {t['shared_edges']} shared edges, "
                 f"{len(t['mismatched'])} mismatched |")
    n = c["network"]
    lines.append(f"| Road network | {n['status']} | {n['drivable_km']} km drivable, {n['components']} components, "
                 f"largest holds {n['largest_component_node_share']:.1%} of nodes |")
    r = c["route"]
    if r["status"] == "passed":
        lines.append(f"| Spawn to destination route | passed | {r['from']} to {r['to']}: {r['length_km']} km, "
                     f"one-way rules respected |")
    else:
        lines.append(f"| Spawn to destination route | {r['status']} | {r.get('reason', '')} |")
    lines += ["", "## Route by road class (km)", ""]
    for k, v in (r.get("km_by_class") or {}).items():
        lines.append(f"- {k}: {v}")
    lines += ["", "## Main roads on the route (km)", ""]
    for k, v in (r.get("main_roads_km") or {}).items():
        lines.append(f"- {k}: {v}")
    p = c["provenance"]
    lines += ["", "## How much is inferred rather than tagged in OSM", "",
              f"- Building height source: {p['building_height_source']}",
              f"- Road lanes source: {p['road_lanes_source']}",
              f"- Road surface source: {p['road_surface_source']}",
              f"- Road class source: {p['road_class_source']}", ""]
    out = ensure_dir(PROJECT_ROOT / "Documentation" / "QA") / f"{cfg['id']}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
