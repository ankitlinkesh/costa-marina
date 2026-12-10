"""Road junctions: one rounded carriageway surface per junction, kerbs on its corners, zebra crossings and stop lines.

The importer draws every road segment as its own flat ribbon, so at a junction the ribbons overlap with square ends:
notched corners, wedge gaps and lane lines running through the junction box. This module computes, per junction:

  * pad: the junction surface. The branches' ribbons near the node are merged and "closed" (grown by the corner
    radius r, shrunk by r): every concave corner between two roads becomes a circular arc of radius r tangent to both
    road edges (a kerb return), wedge gaps fill, convex corners and the branches' far ends stay as they were.
    The pad is the fill (closed minus the ribbons) plus the junction core (closed within the widest half width of the
    node), so the lane lines of the roads stop at the junction box and the corner pokes of square ends are covered.
  * kerbs: polylines along the corner arcs (plus KERB_RUN_M along each road edge), on corners between two main or
    town roads with at least one main road; just outside the pad edge.
  * crossings: a zebra across each main or wide town arm of a main-road junction, CROSSING_GAP_M past where the
    corner arcs end (the tangent point), and a stop line STOP_GAP_M behind it on the incoming half (traffic keeps
    left: the incoming half is the right of the arm looking out of the junction; a one-way arm only where its
    traffic comes in, across its whole width).

Rules ported from BeamNG.Earth's junctions.py (MIT; radii by road class, acute-corner shrink, connector merging,
crosswalk past the tangent point, stop line on the incoming half), re-implemented with shapely and re-tuned for our
classes and our 1.45x road widths. Coordinates are master CRS metres (x east, y north); heights are added by the tiler.
Deterministic: inputs are processed in sorted node order.
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import linemerge, unary_union

MAIN = ("expressway", "national_highway", "state_highway", "major_local_road", "district_road")
TOWN = ("city_street", "village_road")
SKIP = ("path",)                     # not drivable surfaces
RANK = {"track": 0, "service_road": 1, "village_road": 2, "city_street": 2, "district_road": 3, "major_local_road": 4,
        "state_highway": 5, "national_highway": 6, "expressway": 7}
# corner radius by class, metres (BNE: residential 3, tertiary 4.5, primary 6, trunk 8; x ~1.3 for our wider roads)
RADII = {"track": 3.0, "service_road": 3.0, "village_road": 4.0, "city_street": 4.0, "district_road": 6.0,
         "major_local_road": 7.0, "state_highway": 8.0, "national_highway": 10.0, "expressway": 12.0}
MINOR_CAP_M = 4.5                    # a minor road joining a main one: the corner radius is at most this ...
ACUTE_DEG = 50.0                     # ... and under this angle between neighbouring branches the radius shrinks so the
ACUTE_T_M = 9.0                      # return starts within ACUTE_T_M of the corner (r = T tan(theta/2)), at least
ACUTE_R_MIN = 0.8                    # ACUTE_R_MIN
REACH_M = 10.0                       # a branch is used out to (widest half width + r + REACH_M) from the node
MERGE_M = 3.0                        # nodes this close are one junction ...
CONNECTOR_WIDTHS = 1.0               # ... and nodes joined by a segment no longer than this many times the wider road
MAX_CLUSTER = 8                      # nodes; a bigger merged blob (a dense grid of short links) is left as it is
KERB_RUN_M = 3.0                     # kerb carries on along the road edges past each arc
KERB_OFFSET_M = 0.12                 # kerb centreline outside the pad edge (kerb is 0.24 m wide)
TOWN_CROSSING_MIN_W = 7.0            # a town arm of a main-road junction gets a zebra if at least this wide
CROSSING_GAP_M = 0.5                 # tangent point -> zebra
CROSSING_W_M = 3.0                   # zebra depth along the road
STOP_GAP_M = 1.0                     # zebra -> stop line
STOP_W_M = 0.45
SAMPLE_M = 0.5
HOLE_FILL_M2 = 25.0


def _cls(c) -> str:
    return c if c in RANK else "city_street"


def _outward(geom: LineString, at_start: bool) -> np.ndarray:
    xy = np.asarray(geom.coords)[:, :2]
    return xy if at_start else xy[::-1]


def _truncate(xy: np.ndarray, length: float) -> np.ndarray:
    seg = np.hypot(*np.diff(xy, axis=0).T)
    s = np.concatenate(([0.0], np.cumsum(seg)))
    if s[-1] <= length:
        return xy
    k = int(np.searchsorted(s, length))
    f = (length - s[k - 1]) / max(s[k] - s[k - 1], 1e-9)
    return np.vstack([xy[:k], xy[k - 1] + f * (xy[k] - xy[k - 1])])


def _dir(xy: np.ndarray, d: float = 8.0) -> np.ndarray:
    p = _truncate(xy, d)[-1] - xy[0]
    n = np.hypot(*p)
    return p / n if n > 1e-6 else np.array([1.0, 0.0])


def _clusters(nodes, node_xy, segs):
    """Union-find of junction nodes closer than MERGE_M or joined by a short connector. Returns {root: [nodes]}."""
    parent = {n: n for n in nodes}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    widest = defaultdict(float)
    for s in segs:
        for n in (s["a"], s["b"]):
            widest[n] = max(widest[n], s["w"])
    for s in segs:
        a, b = s["a"], s["b"]
        if a in parent and b in parent and a != b and s["len"] <= CONNECTOR_WIDTHS * max(widest[a], widest[b]):
            union(a, b)
    arr = np.array([node_xy[n] for n in nodes])
    if len(arr):
        tree = shapely.STRtree(shapely.points(arr))
        pairs = tree.query(shapely.points(arr), predicate="dwithin", distance=MERGE_M)
        for i, j in zip(*pairs):
            if i < j:
                union(nodes[i], nodes[j])
    out = defaultdict(list)
    for n in nodes:
        out[find(n)].append(n)
    return out


def _arc_branches(arc_mid: Point, branches):
    d = sorted((shapely.distance(arc_mid, b["line"]), k) for k, b in enumerate(branches))
    return [branches[k] for _, k in d[:2]]


def _cross_width(closed, p: np.ndarray, u: np.ndarray, reach: float) -> float:
    n = np.array([-u[1], u[0]])
    cut = LineString([p - n * reach, p + n * reach]).intersection(closed)
    c = Point(p)
    for g in getattr(cut, "geoms", [cut]):
        if g.geom_type == "LineString" and g.distance(c) < 1e-6:
            return g.length
    return 0.0


def _strip(xy: np.ndarray, s0: float, s1: float, offset: float, width: float) -> dict | None:
    line = LineString(xy)
    if s1 > line.length:
        return None
    a = np.asarray(line.interpolate(s0).coords[0])
    b = np.asarray(line.interpolate(s1).coords[0])
    u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
    n = np.array([-u[1], u[0]])
    return {"a": (a + n * offset).tolist(), "b": (b + n * offset).tolist(), "width_m": round(width, 3)}


def build_junction(branches, internal, node_xy) -> dict | None:
    """One junction. branches: [{xy (k,2) outward from the node, w, cls, oneway_in (None|True|False), seg}]."""
    if len(branches) < 3:
        return None
    # one radius per junction, set by its smallest road: a corner is sized by the larger road meeting there (BNE), but
    # a lane or a side street joining a main road keeps a small return (at most MINOR_CAP_M unless its own is larger)
    top = max(branches, key=lambda b: RANK[b["cls"]])["cls"]
    low = min(branches, key=lambda b: RANK[b["cls"]])["cls"]
    r = RADII[top] if RANK[low] == RANK[top] else max(RADII[low], min(RADII[top], MINOR_CAP_M))
    ang = sorted(math.atan2(*_dir(b["xy"])[::-1]) for b in branches)
    gaps = [(ang[(i + 1) % len(ang)] - ang[i]) % (2 * math.pi) for i in range(len(ang))]
    min_gap = math.degrees(min(gaps))
    if min_gap < ACUTE_DEG:
        r = min(r, max(ACUTE_R_MIN, ACUTE_T_M * math.tan(math.radians(min_gap) / 2)))
    half = max(b["w"] for b in branches) / 2.0
    reach = half + r + REACH_M
    pieces = []
    for b in branches:
        b["xy_use"] = _truncate(b["xy"], reach)
        b["line"] = LineString(b["xy_use"])
        # square cap: reaches back over the node by w/2, so the ribbons cover the node itself
        pieces.append(LineString(np.vstack([b["xy_use"][0] - _dir(b["xy"]) * (b["w"] / 2), b["xy_use"][1:]]))
                      .buffer(b["w"] / 2, cap_style="flat", join_style="mitre", mitre_limit=2.0))
    for xy, w in internal:
        pieces.append(LineString(xy).buffer(w / 2, cap_style="square", join_style="mitre", mitre_limit=2.0))
    ribbons = unary_union(pieces)
    # grow with mitre joins (convex corners and square ends stay sharp), shrink with round joins (concave corners -> arcs of r)
    closed = ribbons.buffer(r, join_style="mitre", mitre_limit=10.0).buffer(-r, quad_segs=8, join_style="round")
    if closed.is_empty:
        return None
    # cracks and slivers between merged nodes' ribbons: fill holes smaller than HOLE_FILL_M2
    closed = unary_union([Polygon(g.exterior, [h for h in g.interiors if Polygon(h).area > HOLE_FILL_M2])
                          for g in getattr(closed, "geoms", [closed]) if g.geom_type == "Polygon"])
    core = closed.intersection(Point(node_xy).buffer(half * 1.05, quad_segs=8))
    pad = unary_union([closed.difference(ribbons), core]).buffer(0.01).buffer(-0.01)
    pad = shapely.make_valid(pad.simplify(0.05))
    polys = [g for g in getattr(pad, "geoms", [pad]) if g.geom_type == "Polygon" and g.area > 0.5]
    if not polys:
        return None

    # kerbs: boundary pieces of the closed surface that are new (the arcs), widened by KERB_RUN_M along the edges
    rib_edge = ribbons.boundary.buffer(0.05)
    carriageway = closed.buffer(-0.05)
    out_kerbs = []
    closed_o = shapely.make_valid(shapely.geometry.MultiPolygon([orient(g, 1.0) for g in getattr(closed, "geoms", [closed])
                                                               if g.geom_type == "Polygon"]))
    edges = closed_o.boundary
    arcs = edges.difference(rib_edge)
    for arc in getattr(arcs, "geoms", [arcs]):
        if arc.is_empty or arc.length < 0.5:
            continue
        pair = _arc_branches(arc.interpolate(0.5, normalized=True), branches)
        cl = [p["cls"] for p in pair]
        if not (all(c in MAIN or c in TOWN for c in cl) and any(c in MAIN for c in cl)):
            continue
        run = edges.intersection(arc.buffer(KERB_RUN_M, cap_style="round"))
        run = linemerge(run) if run.geom_type == "MultiLineString" else run
        for g in getattr(run, "geoms", [run]):
            if g.geom_type != "LineString" or g.length < 1.0:
                continue
            k = g.offset_curve(-KERB_OFFSET_M, join_style="round")   # rings run with the surface on their left
            k = k.difference(carriageway)                             # never a kerb on a driving surface
            for kk in getattr(k, "geoms", [k]):
                if kk.geom_type == "LineString" and kk.length > 1.0:
                    out_kerbs.append(np.round(np.asarray(kk.coords)[:, :2], 3).tolist())

    # crossings and stop lines
    zebras, stops = [], []
    n_main = sum(b["cls"] in MAIN for b in branches)
    if n_main >= 2 and top != "expressway":
        for b in branches:
            if not (b["cls"] in MAIN and b["cls"] != "expressway" or (b["cls"] in TOWN and b["w"] >= TOWN_CROSSING_MIN_W)):
                continue
            xy = b["xy_use"]
            line = b["line"]
            s_t = None
            s = 0.0
            while s < line.length - 1.0:
                p = np.asarray(line.interpolate(s).coords[0])
                d = np.asarray(line.interpolate(s + 0.5).coords[0]) - np.asarray(line.interpolate(max(s - 0.5, 0.0)).coords[0])
                u = d / max(np.hypot(*d), 1e-9)
                if s > half * 0.5 and _cross_width(closed, p, u, b["w"] + 2 * r + 4) <= b["w"] + 0.15:
                    s_t = s
                    break
                s += SAMPLE_M
            if s_t is None:
                continue
            z0 = s_t + CROSSING_GAP_M
            z = _strip(xy, z0, z0 + CROSSING_W_M, 0.0, b["w"])
            st0 = z0 + CROSSING_W_M + STOP_GAP_M
            if z is None or st0 + STOP_W_M > min(line.length, b["seg_len"]) - 0.5:
                continue
            zebras.append(z)
            if b["oneway_in"] is None:      # two-way: the incoming half is the right of the arm, looking out
                st = _strip(xy, st0, st0 + STOP_W_M, -b["w"] / 4, b["w"] / 2)
            elif b["oneway_in"]:
                st = _strip(xy, st0, st0 + STOP_W_M, 0.0, b["w"])
            else:
                st = None
            if st is not None:
                stops.append(st)

    pads = []
    for g in polys:
        g = orient(g, 1.0)
        tris = shapely.constrained_delaunay_triangles(g)
        verts, index, tri_idx = [], {}, []
        for t in getattr(tris, "geoms", []):
            c = list(t.exterior.coords)[:3]
            for v in c:
                key = (round(v[0], 3), round(v[1], 3))
                if key not in index:
                    index[key] = len(verts)
                    verts.append(key)
                tri_idx.append(index[key])
        if tri_idx:
            pads.append({"verts": [list(v) for v in verts], "tris": tri_idx})
    return {"node": [round(node_xy[0], 3), round(node_xy[1], 3)], "radius_m": round(r, 2), "top_class": top,
            "pads": pads, "kerbs": out_kerbs, "zebras": zebras, "stop_lines": stops,
            "pad_polys": [orient(g, 1.0) for g in polys]}   # (in memory only: road_surface.py merges them into the road surface)


def find_junctions(roads, limit_bounds=None) -> list[dict]:
    """All junctions of the drivable, at-grade road network. roads: GeoDataFrame of road_segments (master CRS) with
    from_node, to_node, road_class, width_m, oneway, drivable, bridge, tunnel. limit_bounds: (x0, y0, x1, y1) to
    build only the junctions whose node lies inside (tests and previews)."""
    keep = roads["drivable"].astype(bool) & ~roads["road_class"].isin(SKIP)
    r = roads[keep]
    graded = ~(r["bridge"].astype(bool) | r["tunnel"].astype(bool)).to_numpy()
    segs, node_xy = [], {}
    degree = defaultdict(int)
    elevated_nodes = set()
    for i, (g, a, b, w, c, ow, gr) in enumerate(zip(r.geometry.values, r["from_node"].to_numpy(), r["to_node"].to_numpy(),
                                                    r["width_m"].astype(float).to_numpy(), r["road_class"].to_numpy(),
                                                    r["oneway"].fillna(0).astype(int).to_numpy(), graded)):
        if g is None or g.is_empty or g.geom_type != "LineString" or a == b:
            continue
        xy = np.asarray(g.coords)[:, :2]
        node_xy.setdefault(a, tuple(xy[0]))
        node_xy.setdefault(b, tuple(xy[-1]))
        degree[a] += 1
        degree[b] += 1
        if not gr:
            elevated_nodes.update((a, b))
            continue
        segs.append({"i": i, "a": a, "b": b, "xy": xy, "w": float(np.clip(w, 2.0, 40.0)), "cls": _cls(c),
                     "oneway": int(ow), "len": float(g.length)})
    jn = sorted(n for n, d in degree.items() if d >= 3 and n not in elevated_nodes)
    if limit_bounds is not None:
        x0, y0, x1, y1 = limit_bounds
        jn = [n for n in jn if x0 <= node_xy[n][0] < x1 and y0 <= node_xy[n][1] < y1]
    clusters = _clusters(jn, node_xy, segs)
    by_node = defaultdict(list)
    for s in segs:
        by_node[s["a"]].append((s, True))
        by_node[s["b"]].append((s, False))
    out = []
    for root in sorted(clusters):
        members = set(clusters[root])
        if len(members) > MAX_CLUSTER:
            continue
        centre = np.mean([node_xy[n] for n in members], axis=0)
        branches, internal, seen = [], [], set()
        for n in sorted(members):
            for s, at_start in by_node[n]:
                other = s["b"] if at_start else s["a"]
                if other in members:
                    if s["i"] not in seen:
                        internal.append((s["xy"], s["w"]))
                        seen.add(s["i"])
                    continue
                xy = _outward(LineString(s["xy"]), at_start)
                if len(members) > 1:
                    xy = np.vstack([centre, xy]) if np.hypot(*(xy[0] - centre)) > 0.05 else xy
                oneway_in = None
                if s["oneway"]:
                    along = s["oneway"] > 0          # traffic runs from_node -> to_node
                    oneway_in = (not along) if at_start else along
                branches.append({"xy": xy, "w": s["w"], "cls": s["cls"], "oneway_in": oneway_in, "seg_len": s["len"]})
        try:
            j = build_junction(branches, internal, tuple(centre))
        except (shapely.errors.GEOSException, ValueError, IndexError):
            j = None
        if j is not None:
            j["nodes"] = [int(n) if isinstance(n, (int, np.integer)) else n for n in sorted(members)]
            out.append(j)
    _clip_kerbs_to_roads(out, segs)
    return out


def _clip_kerbs_to_roads(junctions, segs):
    """A kerb of one junction can run onto a neighbouring junction's road (two nodes a few metres apart, not merged):
    cut every kerb off every at-grade ribbon (shrunk by a few cm, so kerbs along their own road's edge stay)."""
    if not segs:
        return
    rib = shapely.buffer(np.array([LineString(s["xy"]) for s in segs], dtype=object), np.array([s["w"] / 2 - 0.05 for s in segs]),
                         cap_style="flat", join_style="mitre", mitre_limit=2.0)
    tree = shapely.STRtree(rib)
    for j in junctions:
        kept = []
        for k in j["kerbs"]:
            line = LineString(k)
            hit = tree.query(line, predicate="intersects")
            if len(hit):
                line = line.difference(unary_union(rib[hit]))
            for g in getattr(line, "geoms", [line]):
                if g.geom_type == "LineString" and g.length > 1.0:
                    kept.append(np.round(np.asarray(g.coords)[:, :2], 3).tolist())
        j["kerbs"] = kept


def junction_discs(roads) -> list[tuple[tuple[float, float], float]]:
    """(node xy, radius m) of every at-grade junction: the area that should share one ground height (roadbed.py)."""
    keep = roads["drivable"].astype(bool) & ~roads["road_class"].isin(SKIP) & ~roads["bridge"].astype(bool) & ~roads["tunnel"].astype(bool)
    r = roads[keep]
    deg, wmax, xy = defaultdict(int), defaultdict(float), {}
    for g, a, b, w in zip(r.geometry.values, r["from_node"].to_numpy(), r["to_node"].to_numpy(), r["width_m"].astype(float).to_numpy()):
        if g is None or g.is_empty or g.geom_type != "LineString":
            continue
        c = np.asarray(g.coords)
        for n, p in ((a, c[0]), (b, c[-1])):
            deg[n] += 1
            wmax[n] = max(wmax[n], w)
            xy.setdefault(n, (float(p[0]), float(p[1])))
    return [(xy[n], wmax[n] / 2.0 + 3.0) for n in sorted(deg) if deg[n] >= 3]
