"""Element 6 (ordinary buildings): 2D plan of every building lot -> data/06_buildings/plan.json + plan.png

Run (geo env):  C:/AI/Miniforge3/envs/projecta-geo/python.exe scripts/06_buildings_plan.py
Inputs: data/06_buildings/surfaces.npz (06_buildings_prep_blender.py: element 2/3 surfaces), data/01_ground/features.json,
data/03_roads/layout.json, OSM buildings / POIs (Data/Processed/osm/chn_mah_proto.gpkg) for the landmark plots only.

Interpretation (README 2026-11-27): ordinary building footprints are designed, not traced. Lots are laid out along every
road edge of element 3 (frontage rows facing the road, abutting like Chennai shop rows, with occasional gaps), then the
land behind is filled with smaller blocks up to 70 m from a road. Never on any road / footpath / median / minor lane /
bridge surface, water (+4 m), beach, parks, memorials, the stadium, the fort or a landmark plot (element 5).
"""
import json
import math
import os
import sys

import numpy as np
from matplotlib import path as mpath
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
D6 = os.path.join(ART, "data", "06_buildings")
GPKG = os.path.normpath(os.path.join(ART, "..", "..", "..", "Data", "Processed", "osm", "chn_mah_proto.gpkg"))
E0, N0 = 4030200.0, 2805850.0
RES = 0.5
NPX = int(1400 / RES)
RNG = np.random.default_rng(606)
F = json.load(open(os.path.join(ART, "data", "01_ground", "features.json")))
LAY = json.load(open(os.path.join(ART, "data", "03_roads", "layout.json")))
S = np.load(os.path.join(D6, "surfaces.npz"))


def grid_xy():
    c = (np.arange(NPX) + 0.5) * RES
    return np.meshgrid(c, c)            # X[r, c], Y[r, c]; row = y


GX, GY = grid_xy()


def raster_polys(polys, buf=0.0):
    """rasterise shapely-free: polygons as lists of (x, y) rings -> bool mask (row = y)"""
    m = np.zeros((NPX, NPX), bool)
    for ring in polys:
        ring = np.asarray(ring, float)
        if len(ring) < 3:
            continue
        x0, y0 = ring.min(0) - buf - 1
        x1, y1 = ring.max(0) + buf + 1
        c0, c1 = max(int(x0 / RES), 0), min(int(x1 / RES) + 1, NPX)
        r0, r1 = max(int(y0 / RES), 0), min(int(y1 / RES) + 1, NPX)
        if c0 >= c1 or r0 >= r1:
            continue
        pts = np.c_[GX[r0:r1, c0:c1].ravel(), GY[r0:r1, c0:c1].ravel()]
        inside = mpath.Path(ring).contains_points(pts, radius=-2 * buf if buf else 0.0).reshape(r1 - r0, c1 - c0)
        m[r0:r1, c0:c1] |= inside
    return m


def raster_tris(tris):
    """triangles (n, 3, 3) -> mask; vectorised barycentric test per triangle bbox (small triangles)"""
    m = np.zeros((NPX, NPX), bool)
    t = tris[:, :, :2].astype(np.float64)
    lo = np.floor(t.min(1) / RES - 0.5).astype(int)
    hi = np.ceil(t.max(1) / RES - 0.5).astype(int)
    for k in range(len(t)):
        c0, r0 = lo[k]
        c1, r1 = hi[k]
        c0, r0 = max(c0, 0), max(r0, 0)
        c1, r1 = min(c1, NPX - 1), min(r1, NPX - 1)
        if c0 > c1 or r0 > r1:
            continue
        a, b, c = t[k]
        xs = (np.arange(c0, c1 + 1) + 0.5) * RES
        ys = (np.arange(r0, r1 + 1) + 0.5) * RES
        X, Y = np.meshgrid(xs, ys)
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-9:
            continue
        l1 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / d
        l2 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / d
        ins = (l1 >= -0.02) & (l2 >= -0.02) & (l1 + l2 <= 1.02)
        m[r0:r1 + 1, c0:c1 + 1] |= ins
    return m


def rings_of(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    return [p[0] for p in geom["coordinates"]]


# ---------------------------------------------------------------- road surfaces (elements 2, 3)
cache = os.path.join(D6, "road_mask.npy")
if os.path.exists(cache) and "--remask" not in sys.argv:
    ROAD = np.load(cache)
else:
    ROAD = np.zeros((NPX, NPX), bool)
    for k in ("carriageway", "footpath", "median", "minor", "bridge"):
        ROAD |= raster_tris(S[k])
        print("rasterised", k, flush=True)
    ROAD = ndimage.binary_closing(ROAD, iterations=1)
    np.save(cache, ROAD)

# ---------------------------------------------------------------- exclusions
EX = np.zeros((NPX, NPX), bool)
water_rings = [r for w in F["water"] for r in rings_of(w["geom"])] + rings_of(F["sea"])
EX |= ndimage.binary_dilation(raster_polys(water_rings), iterations=int(4 / RES))
EXCL_KINDS = {"beach_sand", "park", "sports", "wetland", "vegetation_forest", "vegetation_grass", "bare", "vegetation_scrub"}
EXCL_NAMES = {"Palmgrove Sports Complex and Ecological Park", "Fort St. George", "Island Grounds Solar Farm",
              "Chennai Port", "Naval Park"}
for lc in F["landcover"]:
    if lc["kind"] in EXCL_KINDS or lc.get("name") in EXCL_NAMES:
        EX |= raster_polys(rings_of(lc["geom"]))
EX |= ndimage.binary_dilation(
    raster_polys([r for lc in F["landcover"] if lc["kind"] == "beach_sand" for r in rings_of(lc["geom"])]),
    iterations=int(3 / RES))

# landmark plots (element 5): real positions from OSM
import geopandas as gpd  # noqa: E402
from shapely.geometry import Point, box, mapping  # noqa: E402
from shapely.ops import unary_union  # noqa: E402
from shapely import affinity  # noqa: E402

bb = (E0 - 600, N0 - 800, E0 + 2000, N0 + 2000)
OB = gpd.read_file(GPKG, layer="buildings", bbox=bb)
OP = gpd.read_file(GPKG, layer="pois", bbox=bb)
OL = gpd.read_file(GPKG, layer="landcover", bbox=bb)


def loc(g):
    return affinity.translate(g, -E0, -N0)


def named(df, pat):
    return df[df["name"].fillna("").str.contains(pat, case=False, regex=True)]


plots = {}
chep = unary_union([loc(g) for g in named(OB, "Chepauk Palace|Ezhilagam").geometry])
plots["Chepauk Palace"] = {"geom": chep.convex_hull.buffer(12.0), "note": "Chepauk Palace (North, South, main block) and Ezhilagam / Humayun Mahal; OSM footprints + 12 m"}
sen = unary_union([loc(g) for g in named(OB, "^Senate House$").geometry])
plots["Senate House"] = {"geom": sen.buffer(18.0), "note": "Senate House, University of Madras; OSM footprint + 18 m lawn"}
vp = unary_union([loc(g) for g in named(OL, "^Victory Park$").geometry])
plots["War Memorial"] = {"geom": vp.buffer(2.0), "note": "Victory War Memorial on the rotary island (Victory Park polygon); island interior left to element 5"}
pc = named(OP, "Presidency College")
pcp = loc(pc.geometry.iloc[0]) if len(pc) else Point(260, -372)
plots["Presidency College"] = {"geom": box(pcp.x - 90, pcp.y - 60, pcp.x + 90, pcp.y + 60),
                               "note": f"Presidency College POI at ({pcp.x:.0f}, {pcp.y:.0f}) lies SOUTH of the slice (y < 0); placeholder only"}
stad = unary_union([loc(g) for g in named(OB, "Chidambaram Stadium").geometry])
OTHER_EMPTY = {"MA Chidambaram Stadium (not an element-5 landmark; left empty, user decision)": stad.buffer(6.0)}
for nm, g in list(plots.items()) + [(k, {"geom": v}) for k, v in OTHER_EMPTY.items()]:
    gg = g["geom"]
    for poly in getattr(gg, "geoms", [gg]):
        EX |= raster_polys([list(poly.exterior.coords)])

INSIDE = np.zeros((NPX, NPX), bool)
INSIDE[4:-4, 4:-4] = True
# the sea side of Kamarajar Salai south of the Cooum (promenade, beach, memorial parks, the sand spit at the mouth with
# element 3's lanes RD_minor_10 / RD_minor_31) stays open: sight lines to the sea, no buildings
INSIDE &= ~((GY < 650) & (GX > 452 + 120.0 * GY / 620.0))
FREE = ~ROAD & ~EX & INSIDE
DROAD = ndimage.distance_transform_edt(~ROAD) * RES
gy, gx = np.gradient(DROAD)

# alignment lookup (which road a lot faces)
AL_PTS, AL_ID = [], []
for name, al in LAY["alignments"].items():
    P = np.asarray(al["P"], float)[::8]
    AL_PTS.append(P)
    AL_ID += [name] * len(P)
AL_PTS = np.concatenate(AL_PTS)
AL_ID = np.array(AL_ID)
MINOR = [np.asarray(t, float) for t in S["minor"][:, :, :2]]
MINOR_C = S["minor"][:, :, :2].mean(1)

MAIN_SHOP = {"WALL", "ADAMS", "VHR", "RES1", "RES2", "SIVA", "VARUNA", "R", "RNORTH", "MU", "MW", "ME", "SVC_E"}


def facing(x, y):
    d = np.hypot(AL_PTS[:, 0] - x, AL_PTS[:, 1] - y)
    i = int(np.argmin(d))
    dm = np.hypot(MINOR_C[:, 0] - x, MINOR_C[:, 1] - y).min() if len(MINOR_C) else 1e9
    if dm + 4 < d[i]:
        return "minor", float(dm)
    return str(AL_ID[i]), float(d[i])


def zone_style(x, y, road):
    if 330 <= x <= 548 and 230 <= y <= 612:
        return "colonial"            # University of Madras campus along the Marina (designed Indo-Saracenic / colonial)
    if road == "K":
        return "heritage"            # Kamarajar Salai west frontage outside the campus: small colonial / Indo-Saracenic pieces            # University of Madras campus along the Marina (designed Indo-Saracenic / colonial)
    if 600 <= x <= 1060 and 680 <= y <= 1110:
        return "inst"                # Coast Guard / CISF / naval compounds north of the Cooum
    if road in MAIN_SHOP:
        return "shop"
    return "res"


# ---------------------------------------------------------------- lot placement
OCC = np.zeros((NPX, NPX), bool)


def rect_cells(c):
    """indices of cells inside a convex quad c (4, 2)"""
    x0, y0 = c.min(0)
    x1, y1 = c.max(0)
    c0, c1 = max(int(x0 / RES), 0), min(int(x1 / RES) + 1, NPX)
    r0, r1 = max(int(y0 / RES), 0), min(int(y1 / RES) + 1, NPX)
    if c0 >= c1 or r0 >= r1:
        return None
    pts = np.c_[GX[r0:r1, c0:c1].ravel(), GY[r0:r1, c0:c1].ravel()]
    ins = mpath.Path(np.vstack([c, c[:1]])).contains_points(pts).reshape(r1 - r0, c1 - c0)
    return r0, r1, c0, c1, ins


def try_rect(c, shrink=0.25):
    cc = c.mean(0)
    cs = cc + (c - cc) * (1 - shrink / max(np.linalg.norm(c[1] - c[0]), 1))
    cs = cc + (cs - cc) * (1 - shrink / max(np.linalg.norm(c[3] - c[0]), 1))
    rc = rect_cells(cs)
    if rc is None:
        return False
    r0, r1, c0, c1, ins = rc
    if not ins.any():
        return False
    ok = FREE[r0:r1, c0:c1][ins].all() and not OCC[r0:r1, c0:c1][ins].any()
    return ok


def mark(c, pad=0.0):
    cc = c.mean(0)
    u = (c[1] - c[0]) / np.linalg.norm(c[1] - c[0])
    v = (c[3] - c[0]) / np.linalg.norm(c[3] - c[0])
    cp = np.array([c[0] - u * pad - v * pad, c[1] + u * pad - v * pad, c[2] + u * pad + v * pad, c[3] - u * pad + v * pad])
    rc = rect_cells(cp)
    if rc:
        r0, r1, c0, c1, ins = rc
        OCC[r0:r1, c0:c1] |= ins


lots = []


def add_lot(c, kind, road, style, setback=0.0, front_pts=None):
    x, y = c.mean(0)
    lots.append({"id": len(lots), "quad": np.round(c, 3).tolist(), "kind": kind, "road": road, "style": style,
                 "setback": setback, "front": np.round(front_pts, 3).tolist() if front_pts is not None else None,
                 "seed": int(RNG.integers(1 << 30))})


# frontage rows: contours of the road-distance field at 0.6 m
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

cs = plt.contour(GX, GY, np.where(INSIDE, DROAD, 0), levels=[0.6])
lines = [seg for seg in cs.allsegs[0] if len(seg) > 8]
plt.close()
lines.sort(key=lambda s: -len(s))
WALLS = []
for seg in lines:
    seg = np.asarray(seg, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(seg, axis=0).T))]
    if d[-1] < 10:
        continue
    run = []
    for s_ in np.arange(0, d[-1], 1.0):
        x, y = np.interp(s_, d, seg[:, 0]), np.interp(s_, d, seg[:, 1])
        on = 330 <= x <= 548 and 230 <= y <= 612 and FREE[min(int(y / RES), NPX - 1), min(int(x / RES), NPX - 1)]
        if on:
            run.append([round(x, 3), round(y, 3)])
        elif run:
            if len(run) > 8:
                WALLS.append(run)
            run = []
    if len(run) > 8:
        WALLS.append(run)
for seg in lines:
    seg = np.asarray(seg, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(seg, axis=0).T))]
    if d[-1] < 6:
        continue
    s = 0.0
    while s < d[-1] - 4.5:
        x, y = np.interp(s, d, seg[:, 0]), np.interp(s, d, seg[:, 1])
        road, dist = facing(x, y)
        style = zone_style(x, y, road)
        if style == "colonial":
            s += 4.0
            continue
        if style == "inst":
            wr, dr = (14, 26), (10, 16)
        elif style == "heritage":
            wr, dr = (14, 24), (10, 15)
        elif style == "shop":
            wr, dr = (5.5, 11.0), (11, 17)
        else:
            wr, dr = (7.0, 13.0), (9, 14)
        placed = False
        w0 = RNG.uniform(*wr)
        for w in (w0, w0 * 0.75, w0 * 0.55):
            if s + w > d[-1]:
                continue
            p0 = np.array([x, y])
            p1 = np.array([np.interp(s + w, d, seg[:, 0]), np.interp(s + w, d, seg[:, 1])])
            # straightness: the contour between p0 and p1 must stay within 0.5 m of the chord
            k = (d >= s) & (d <= s + w)
            if k.sum() > 2:
                ch = (p1 - p0) / max(np.linalg.norm(p1 - p0), 1e-6)
                dev = np.abs((seg[k] - p0) @ np.array([-ch[1], ch[0]])).max()
                if dev > 0.5:
                    continue
            t = p1 - p0
            if np.linalg.norm(t) < 0.8 * w:
                continue
            t /= np.linalg.norm(t)
            mid = (p0 + p1) / 2
            r, c = int(mid[1] / RES), int(mid[0] / RES)
            g = np.array([gx[min(r, NPX - 1), min(c, NPX - 1)], gy[min(r, NPX - 1), min(c, NPX - 1)]])
            n = np.array([-t[1], t[0]])
            if g @ n < 0:
                n = -n
            for dep in (RNG.uniform(*dr), dr[0] * 0.8, 6.0):
                quad = np.array([p0, p1, p1 + n * dep, p0 + n * dep])
                if try_rect(quad):
                    add_lot(quad, "front", road, style, front_pts=np.array([p0, p1]))
                    mark(quad, 0.0)
                    placed = True
                    break
            if placed:
                gap = RNG.uniform(1.2, 3.5) if RNG.random() < (0.12 if style == "shop" else 0.35) else 0.0
                s += w + gap
                break
        if not placed:
            s += 1.0

# colonial campus: designed blocks set back behind a compound wall (K west / Wallajah north, University of Madras)
CAMPUS = [  # centre x, y, length, depth, yaw (deg, facing direction of the front = +local y), floors
    (452.0, 405.0, 52.0, 18.0, 166.0, 3),     # Centenary-building-like block facing Kamarajar Salai (east)
    (470.0, 500.0, 44.0, 16.0, 166.0, 2),
    (468.0, 560.0, 34.0, 14.0, 166.0, 2),
    (350.0, 300.0, 40.0, 16.0, 76.0, 2),      # auditorium wing facing Wallajah Rd (south)
    (380.0, 365.0, 30.0, 14.0, 76.0, 3),
    (345.0, 440.0, 36.0, 15.0, 166.0, 2),
    (395.0, 520.0, 30.0, 14.0, 76.0, 2),
]
for cx, cy, L, Dp, yaw, fl in CAMPUS:
    a = math.radians(yaw)
    fwd = np.array([math.cos(a), math.sin(a)])       # front normal (towards the road)
    rt = np.array([fwd[1], -fwd[0]])
    c0 = np.array([cx, cy])
    quad = np.array([c0 + rt * L / 2 + fwd * Dp / 2, c0 - rt * L / 2 + fwd * Dp / 2,
                     c0 - rt * L / 2 - fwd * Dp / 2, c0 + rt * L / 2 - fwd * Dp / 2])
    done = False
    for sc in (1.0, 0.85, 0.7, 0.55):
        for ox in (0, 6, -6, 12, -12, 18, -18):
            for oy in (0, 6, -6, 12, -12, 18, -18):
                q = (quad - c0) * np.array([1.0, 1.0]) * 1.0
                q = c0 + np.array([ox, oy]) + (quad - c0) @ np.eye(2) * 1.0
                cc_ = q.mean(0)
                q = cc_ + (q - cc_) * np.array([sc, sc]) if False else q
                # shrink along the length only
                q = np.array([q[0] - rt * L * (1 - sc) / 2, q[1] + rt * L * (1 - sc) / 2, q[2] + rt * L * (1 - sc) / 2,
                              q[3] - rt * L * (1 - sc) / 2])
                if try_rect(q, shrink=0.5):
                    add_lot(q, "campus", "K" if yaw > 120 else "WALL", "colonial", front_pts=q[:2])
                    lots[-1]["floors"] = fl
                    mark(q, 4.0)
                    done = True
                    break
            if done:
                break
        if done:
            break
    if not done:
        print("campus block rejected", cx, cy)

# back rows: blocks aligned with the frontage rows behind them (a 1.5-3.5 m service lane between rows), up to 2 rows
# and 45 m from the road, so the interior reads as Chennai street blocks rather than scattered houses
fronts = [L_ for L_ in lots if L_["kind"] == "front"]
for L_ in fronts:
    q = np.array(L_["quad"])
    t = q[1] - q[0]
    w = np.linalg.norm(t)
    t /= w
    n = q[3] - q[0]
    dep = np.linalg.norm(n)
    n /= dep
    off = dep
    style = "inst" if L_["style"] == "inst" else "res"
    for row in range(2):
        off += RNG.uniform(1.5, 3.5)
        d2 = RNG.uniform(8, 13) if style == "res" else RNG.uniform(10, 15)
        if off + d2 > 45:
            break
        ok = False
        for w2 in (w, w * 0.7):
            p0 = q[0] + n * off + t * (w - w2) / 2
            quad = np.array([p0, p0 + t * w2, p0 + t * w2 + n * d2, p0 + n * d2])
            if try_rect(quad, shrink=0.3):
                add_lot(quad, "back", L_["road"], style, front_pts=quad[:2])
                mark(quad, 0.4)
                ok = True
                break
        if not ok:
            break
        off += d2

# far ring: background blocks in the element-1 margin (outside the slice, 8-150 m beyond its edge) so that street views do
# not end in an empty horizon. Not part of the playable slice (kind "far"; simpler buildings, 3-8 storeys).
from scipy.spatial import cKDTree  # noqa: E402
rp = []
for rd in F["roads"]:
    P = np.asarray(rd["pts"], float)
    for a, b in zip(P[:-1], P[1:]):
        n_ = max(1, int(np.hypot(*(b - a)) / 3))
        for k in range(n_):
            rp.append(a + (b - a) * k / n_)
RKD = cKDTree(np.array(rp))
bad_rings = [mpath.Path(np.asarray(r)) for r in water_rings] +             [mpath.Path(np.asarray(r)) for lc in F["landcover"] if lc["kind"] in EXCL_KINDS | {"military"} or lc.get("name") in EXCL_NAMES
             for r in rings_of(lc["geom"])]
far = 0
for gx0 in np.arange(-146, 1546, 15.0):
    for gy0 in np.arange(-146, 1546, 15.0):
        if -8 < gx0 < 1408 and -8 < gy0 < 1408:
            continue
        x, y = gx0 + RNG.uniform(-1.5, 1.5), gy0 + RNG.uniform(-1.5, 1.5)
        w, dp = RNG.uniform(8, 13), RNG.uniform(8, 13)
        quad = np.array([[x, y], [x + w, y], [x + w, y + dp], [x, y + dp]])
        pts = np.vstack([quad, quad.mean(0)])
        if any(pp.contains_points(pts).any() for pp in bad_rings):
            continue
        if RKD.query(quad.mean(0))[0] < 11.0:
            continue
        if (quad[:, 0] > -6).all() and (quad[:, 0] < 1406).all() and (quad[:, 1] > -6).all() and (quad[:, 1] < 1406).all():
            continue
        add_lot(quad, "far", "far", "res")
        far += 1
print("far ring lots", far)

# paved / beaten-earth ground around and between the buildings (courtyards, service lanes, setbacks), 1 m cells
OCC2 = np.zeros((NPX, NPX), bool)
for L_ in lots:
    if L_["kind"] == "far":
        continue
    rc = rect_cells(np.array(L_["quad"], float))
    if rc:
        r0, r1, c0, c1, ins = rc
        OCC2[r0:r1, c0:c1] |= ins
pave = ndimage.binary_dilation(OCC2, iterations=int(4.0 / RES)) & ~ndimage.binary_dilation(ROAD, iterations=1) & INSIDE
for wr in water_rings:
    pass
pave &= ~ndimage.binary_dilation(raster_polys(water_rings), iterations=int(2 / RES))
pave1 = pave.reshape(NPX // 2, 2, NPX // 2, 2).mean(axis=(1, 3)) > 0.74         # 1 m cells fully inside
np.save(os.path.join(D6, "pave_cells.npy"), np.argwhere(pave1).astype(np.int16))
print("pave cells (1 m2)", int(pave1.sum()))

# ---------------------------------------------------------------- outputs
out = {"note": "Element 6 lots (Blender metres, x east, y north). quad = [front-left, front-right, back-right, back-left] "
               "seen from the road; front = the two front corners (on the 0.6 m road-distance contour for frontage lots).",
       "lots": lots,
       "walls": WALLS,
       "landmark_plots": {k: {"ring": [list(map(float, p)) for p in (v["geom"].exterior.coords if v["geom"].geom_type == "Polygon"
                                                                   else v["geom"].convex_hull.exterior.coords)],
                              "centre": [float(v["geom"].centroid.x), float(v["geom"].centroid.y)], "note": v["note"]}
                          for k, v in plots.items()},
       "other_empty": {k: [list(map(float, p)) for p in v.convex_hull.exterior.coords] for k, v in OTHER_EMPTY.items()}}
json.dump(out, open(os.path.join(D6, "plan.json"), "w"))
st = {}
for L_ in lots:
    st[L_["style"] + "/" + L_["kind"]] = st.get(L_["style"] + "/" + L_["kind"], 0) + 1
print("lots", len(lots), st)

fig, ax = plt.subplots(figsize=(14, 14), dpi=110)
ax.imshow(np.dstack([ROAD * 0.55 + EX * 0.25, ROAD * 0.55 + (EX & ~ROAD) * 0.45, ROAD * 0.55 + 0.05]).clip(0, 1) * 0 + 1
          - np.dstack([ROAD * 0.45, ROAD * 0.45, ROAD * 0.45]) - np.dstack([EX * 0.0, EX * 0.15, EX * 0.15]) * ~ROAD[..., None],
          origin="lower", extent=(0, 1400, 0, 1400))
colours = {"shop": "#c0392b", "res": "#2471a3", "inst": "#7d6608", "colonial": "#6c3483", "heritage": "#d35400"}
for L_ in lots:
    q = np.array(L_["quad"] + [L_["quad"][0]])
    ax.fill(q[:, 0], q[:, 1], color=colours[L_["style"]], alpha=0.7, lw=0.3, ec="k")
for k, v in out["landmark_plots"].items():
    q = np.array(v["ring"])
    ax.plot(q[:, 0], q[:, 1], "m--", lw=1.5)
    ax.text(*v["centre"], k, color="m", fontsize=9)
ax.set_xlim(0, 1400)
ax.set_ylim(0, 1400)
ax.set_title(f"Element 6 lots: {len(lots)}  (red shop rows, blue residential, olive institutional, purple colonial campus)")
fig.savefig(os.path.join(D6, "plan.png"), bbox_inches="tight")
