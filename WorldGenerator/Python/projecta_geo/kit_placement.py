"""Kit placement: compound walls and gates (Game/Art/CompoundWalls) and Chennai building parts (Game/Art/BuildingParts) per L2 tile.

Reads the tile JSON the `tile` stage wrote (roads, junctions, buildings, landcover) and writes, per tile,

  Data/Generated/unreal/<world>/kits/<tile_id>.bin   flat array of KIT_DTYPE records (little-endian, Unreal cm)
  Data/Generated/unreal/<world>/kits/<tile_id>.json  piece table, colour variant tables, and per building the facade edges whose
                                                    painted windows the importer switches off (parts cover them)

Everything here is DESIGNED: plots, wall styles, gates, shopfronts and windows are procedural (seeded from the OSM id), placed on the
real footprints and road lines. Rules follow Documentation/Research/{compound_walls,building_parts}/INTEGRATION_NOTE.md.

Frames. Geometry is computed in Unreal metres (x east, y south; Unreal cm / 100). A piece's local +X is its run direction and the
street face looks along local +Y in Unreal (FBX Y mirror). With yaw t a local axis +X maps to (cos t, sin t) and +Y to (-sin t, cos t),
so a piece whose street face must look along outward normal n runs along d = (n.y, -n.x). STREET_FACE_SIGN flips that in one place if
the editor check (INTEGRATION_NOTE "Orientation check") shows the face lands at -Y.

Bays. The building material (ProjectAMaterialCode.h `Building`) paints one window per 3 m bay counted from the first vertex of each
footprint edge, in the ring order of the tile JSON (after dropping the closing vertex and repeated points, as OpenRing does), with
storeys of 3.2 m from base_z_cm. Parts use the same bays, so a window part sits exactly where the painted window was.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.strtree import STRtree

SEED = 7041
STREET_FACE_SIGN = 1.0          # +1: street face at local +Y in Unreal (manifest convention); -1 if the editor check says otherwise
STOREY_M = 3.2
BAY_M = 3.0
MIN_FACADE_EDGE_M = 4.2         # AddFacadeDepth threshold
FRONT_DIST_M = 12.0             # edge midpoint to road edge
SIDE_DIST_M = 30.0
FRONT_FACING = 0.55             # cos of the angle between the outward normal and the direction to the road
SHOP_CLEAR_M = 1.2              # shopfront (1.15 m sunshade) needs this much from the road surface
ROAD_MARGIN_M = 0.4             # compound walls stand this far off the road surface
FRONTAGE_SKIP = {"path", "track"}
MAIN_ROADS = {"national_highway", "state_highway", "expressway", "major_local_road", "district_road"}

KIT_DTYPE = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("yaw", "<f4"), ("sx", "<f4"), ("sz", "<f4"),
                      ("piece", "<u2"), ("variant", "u1"), ("flags", "u1")])
FLAG_SOLID = 1                  # importer gives the HISM blocking collision

# Colour variants. variant byte = paint index (low nibble) | metal index << 4. The importer swaps the default material instance
# MI_<kit>_<Slot>_<name> of the Paint and Metal slots (and Shutter, by the metal nibble) for the indexed one; other slots keep theirs.
VARIANTS = {
    "CW": {"Paint": ["cream", "paleyellow", "lightgreen", "skyblue", "terracotta", "limewash"],
           "Metal": ["green", "black", "maroon", "silver"]},
    "BP": {"Paint": ["cream", "paleyellow", "lightgreen", "skyblue", "terracotta", "peach", "lilac", "limewash", "white", "cement"],
           "Metal": ["black", "green", "maroon", "slate", "aluminium"],
           "Shutter": ["galvanised", "slate", "green", "grey"]},
}

# Piece table: index = piece id in the .bin. Names are the FBX / static mesh names. Lengths in metres along +X.
PIECES = [
    # compound walls
    "SM_CW_Plaster_2m", "SM_CW_Plaster_1m", "SM_CW_Plaster_0p5m",
    "SM_CW_LowGrille_Bars_2m", "SM_CW_LowGrille_Diamond_2m", "SM_CW_LowGrille_Bars_1m", "SM_CW_LowGrille_Bars_0p5m",
    "SM_CW_Brick_2m", "SM_CW_Brick_Stepped_2m", "SM_CW_Brick_1m", "SM_CW_Block_2m", "SM_CW_Block_1m",
    "SM_CW_Tall_2m", "SM_CW_Tall_Glass_2m", "SM_CW_Tall_Barbed_2m", "SM_CW_Tall_1m",
    "SM_CW_Pillar_Flat", "SM_CW_Pillar_Pyramid", "SM_CW_Pillar_Tall", "SM_CW_Pillar_Gate",
    "SM_CW_Gate_A_Closed", "SM_CW_Gate_A_HalfOpen", "SM_CW_Gate_B_Closed", "SM_CW_Gate_B_HalfOpen",
    "SM_CW_Gate_C_Closed", "SM_CW_Gate_C_HalfOpen", "SM_CW_PedGate_A", "SM_CW_PedGate_A_HalfOpen", "SM_CW_PedGate_C",
    "SM_CW_Kolam", "SM_CW_MeterBox", "SM_CW_NumberPlaque",
    # building parts
    "SM_BP_Shop_Shutter_Closed", "SM_BP_Shop_Shutter_Half", "SM_BP_Shop_Shutter_Open",
    "SM_BP_Sign_Flex_A", "SM_BP_Sign_Flex_B", "SM_BP_Sign_Flex_C", "SM_BP_Sign_Flex_D",
    "SM_BP_Sign_Paint_A", "SM_BP_Sign_Paint_B", "SM_BP_Sign_Paint_C", "SM_BP_Sign_Paint_D", "SM_BP_TubeLight_Bracket",
    "SM_BP_Window_1p2_Bars", "SM_BP_Window_1p2_Diamond", "SM_BP_Window_1p5_Scroll", "SM_BP_Window_1p5_Box", "SM_BP_Window_1p8_Bars",
    "SM_BP_Window_0p6_Louvre", "SM_BP_Ventilator_Jali", "SM_BP_Chajja_3m",
    "SM_BP_Balcony_Grille_3m", "SM_BP_Balcony_Parapet_3m",
    "SM_BP_Roof_Parapet_3m", "SM_BP_Roof_Parapet_Jali_3m", "SM_BP_Roof_Parapet_1m",
    "SM_BP_Roof_Tank_1000L", "SM_BP_Roof_Tank_500L_Stand", "SM_BP_Roof_Mumty", "SM_BP_Roof_Mumty_Tank",
    "SM_BP_Roof_DishCluster", "SM_BP_Roof_Clothesline",
    "SM_BP_Wall_AC_Outdoor", "SM_BP_Wall_AC_Caged", "SM_BP_Wall_Drainpipe_3p2m", "SM_BP_Wall_Drainpipe_Top", "SM_BP_Wall_Drainpipe_Shoe",
    "SM_BP_Wall_MeterCluster", "SM_BP_Wall_Dish", "SM_BP_Entrance_Canopy", "SM_BP_Entrance_Steps_Ramp",
]
PID = {n: i for i, n in enumerate(PIECES)}

# Compound wall styles: (2 m piece(s), 1 m filler, 0.5 m filler or None, pillar or None, side/rear style)
WALL_STYLES = {
    "plaster": (["SM_CW_Plaster_2m"], "SM_CW_Plaster_1m", "SM_CW_Plaster_0p5m", ["SM_CW_Pillar_Flat", "SM_CW_Pillar_Pyramid"], "plaster"),
    "grille_bars": (["SM_CW_LowGrille_Bars_2m"], "SM_CW_LowGrille_Bars_1m", "SM_CW_LowGrille_Bars_0p5m", ["SM_CW_Pillar_Pyramid"], "plaster"),
    "grille_diamond": (["SM_CW_LowGrille_Diamond_2m"], "SM_CW_LowGrille_Bars_1m", "SM_CW_LowGrille_Bars_0p5m", ["SM_CW_Pillar_Pyramid"], "plaster"),
    "brick": (["SM_CW_Brick_2m"], "SM_CW_Brick_1m", None, None, "brick"),
    "brick_stepped": (["SM_CW_Brick_Stepped_2m", "SM_CW_Brick_2m"], "SM_CW_Brick_1m", None, None, "brick_stepped"),
    "block": (["SM_CW_Block_2m"], "SM_CW_Block_1m", None, None, "block"),
    "tall": (["SM_CW_Tall_2m"], "SM_CW_Tall_1m", None, ["SM_CW_Pillar_Tall"], "tall"),
    "tall_glass": (["SM_CW_Tall_Glass_2m"], "SM_CW_Tall_1m", None, ["SM_CW_Pillar_Tall"], "tall_glass"),
    "tall_barbed": (["SM_CW_Tall_Barbed_2m"], "SM_CW_Tall_1m", None, ["SM_CW_Pillar_Tall"], "tall_barbed"),
}
PILLAR_LEN = {"SM_CW_Pillar_Flat": 0.38, "SM_CW_Pillar_Pyramid": 0.38, "SM_CW_Pillar_Tall": 0.42, "SM_CW_Pillar_Gate": 0.45}
GATE_PILLAR = 0.45
GATE_W = 3.5
PED_W = 1.0
WALL_HALF_THICK = 0.165

WINDOWS = [("SM_BP_Window_1p2_Bars", 1.64), ("SM_BP_Window_1p2_Diamond", 1.64), ("SM_BP_Window_1p5_Scroll", 1.943),
           ("SM_BP_Window_1p5_Box", 1.941), ("SM_BP_Window_1p8_Bars", 2.242)]
SIGNS = ["SM_BP_Sign_Flex_A", "SM_BP_Sign_Flex_B", "SM_BP_Sign_Flex_C", "SM_BP_Sign_Flex_D",
         "SM_BP_Sign_Paint_A", "SM_BP_Sign_Paint_B", "SM_BP_Sign_Paint_C", "SM_BP_Sign_Paint_D"]
ROOF_FREE = {"SM_BP_Roof_Mumty": (2.6, 3.2), "SM_BP_Roof_Mumty_Tank": (2.6, 3.2), "SM_BP_Roof_Tank_1000L": (1.3, 1.3),
             "SM_BP_Roof_Tank_500L_Stand": (1.08, 1.08), "SM_BP_Roof_DishCluster": (1.4, 2.0), "SM_BP_Roof_Clothesline": (3.5, 0.5)}

NO_WALL_BUILDINGS = {"commercial", "retail", "kiosk", "supermarket", "temple", "church", "mosque", "shrine", "palace", "ruins", "roof",
                     "train_station", "transportation", "garage", "garages", "shed", "hut", "bridge", "service"}
NO_PARTS_BUILDINGS = {"temple", "church", "mosque", "shrine", "palace", "ruins", "roof", "train_station", "transportation", "bridge",
                      "cathedral", "chapel", "monument", "stadium", "hangar"}
INSTITUTIONAL = {"school", "college", "university", "hospital", "government", "public", "civic", "office", "courthouse", "police"}
INDUSTRIAL = {"industrial", "warehouse", "factory", "manufacture"}
VACANT = {"construction", "ruins"}


# ----------------------------------------------------------------------------------------------------------------------------- utils

def _rng(osm_id: int, salt: int) -> np.random.Generator:
    i = int(osm_id) & 0xFFFFFFFFFFFFFFFF
    return np.random.default_rng([SEED, salt, i & 0xFFFFFFFF, i >> 32])


def _cpp_rnd(seed_u32: int, salt: int) -> float:
    """ProjectAMesh::AddBuildingDetail's Rnd(Salt) for Seed = (uint32)osm_id, bit for bit."""
    m = 0xFFFFFFFF
    x = (seed_u32 * 2654435761 + salt * 40503) & m
    x ^= x >> 15
    x = (x * 2246822519) & m
    x ^= x >> 13
    x = (x * 3266489917) & m
    x ^= x >> 16
    return (x & 0xFFFFFF) / float(0x1000000)


def open_ring(ring_cm) -> np.ndarray:
    """OpenRing (ProjectAMeshBuilder.cpp): drop the closing vertex and consecutive duplicates (0.01 cm per axis)."""
    r = [tuple(p[:2]) for p in ring_cm]
    if len(r) > 1 and abs(r[0][0] - r[-1][0]) <= 0.01 and abs(r[0][1] - r[-1][1]) <= 0.01:
        r.pop()
    i = len(r) - 1
    while i > 0:
        if abs(r[i][0] - r[i - 1][0]) <= 0.01 and abs(r[i][1] - r[i - 1][1]) <= 0.01:
            r.pop(i)
        i -= 1
    return np.asarray(r, float).reshape(-1, 2)


def signed_area(r: np.ndarray) -> float:
    x, y = r[:, 0], r[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def cpp_pitched_roof(ring_cm: np.ndarray, osm_id: int) -> bool:
    """True when AddBuildingDetail gives this (designed-area, hole-free) footprint a pitched clay-tile roof (same tests as the C++)."""
    r = ring_cm
    if len(r) < 3:
        return False
    area = abs(signed_area(r))
    if area < 1.0e4:
        return False
    best, lu, lv = math.inf, 0.0, 0.0
    n = len(r)
    for i in range(n):
        e = r[(i + 1) % n] - r[i]
        le = math.hypot(*e)
        if le < 1e-8:
            continue
        e = e / le
        v = np.array([-e[1], e[0]])
        pu, pv = r @ e, r @ v
        a = (pu.max() - pu.min()) * (pv.max() - pv.min())
        if a < best:
            best, lu, lv = a, pu.max() - pu.min(), pv.max() - pv.min()
    if lv > lu:
        lu, lv = lv, lu
    fill = area / best
    rect = fill > 0.9 and best < 6.0e6 and 350.0 < lv < 1400.0 and lu < 4000.0
    return rect and _cpp_rnd(int(osm_id) & 0xFFFFFFFF, 1) < 0.62


def _yaw_for_normal(n) -> tuple[float, np.ndarray]:
    """(yaw degrees, run direction) for a piece whose street face looks along n."""
    d = np.array([n[1], -n[0]]) * STREET_FACE_SIGN
    return math.degrees(math.atan2(d[1], d[0])), d


class _Out:
    """Collects records (Unreal metres internally, written as cm)."""

    def __init__(self):
        self.rows = []

    def add(self, piece, x, y, z_m, yaw, sx=1.0, sz=1.0, variant=0, flags=0):
        self.rows.append((x * 100.0, y * 100.0, z_m * 100.0, yaw, sx, sz, PID[piece], variant, flags))

    def along(self, piece, p0, t, n, s0, s1, z_m, sx=1.0, sz=1.0, variant=0, flags=0, off=0.0):
        """A piece spanning [s0, s1] metres along an edge (p0, unit dir t), street face along n, `off` metres out along n."""
        yaw, d = _yaw_for_normal(n)
        start = p0 + t * (s0 if float(d @ t) > 0 else s1) + n * off
        self.add(piece, start[0], start[1], z_m, yaw, sx, sz, variant, flags)

    def array(self) -> np.ndarray:
        a = np.zeros(len(self.rows), KIT_DTYPE)
        if self.rows:
            cols = list(zip(*self.rows))
            for k, name in enumerate(KIT_DTYPE.names):
                a[name] = cols[k]
        return a


# ------------------------------------------------------------------------------------------------------------------- tile context

class TileContext:
    """Roads, junctions, buildings and land use of one tile in Unreal metres, with spatial indexes."""

    def __init__(self, doc: dict):
        lines, widths, classes, ob_polys = [], [], [], []
        for r in doc.get("roads", []):
            pts = np.asarray(r["points_cm"], float)[:, :2] / 100.0
            if len(pts) < 2 or r.get("tunnel"):
                continue
            w = float(r.get("width_m") or 3.0)
            ln = LineString(pts)
            ob_polys.append(ln.buffer(w / 2.0, cap_style="flat", join_style="round", quad_segs=3))
            cls = str(r.get("road_class") or "")
            if cls in FRONTAGE_SKIP or r.get("bridge"):
                continue
            lines.append(ln)
            widths.append(w)
            classes.append(cls)
        for j in doc.get("junctions", []):
            c = np.asarray(j["node_cm"], float)[:2] / 100.0
            ob_polys.append(Point(c).buffer(float(j.get("radius_m") or 4.0) + 1.0, quad_segs=4))
        self.lines = np.array(lines, dtype=object)
        self.widths = np.asarray(widths, float)
        self.classes = np.asarray(classes, dtype=object)
        self.line_tree = STRtree(self.lines) if len(lines) else None
        self.obstacles = np.array(ob_polys, dtype=object)
        self.ob_tree = STRtree(self.obstacles) if ob_polys else None
        self.junction_xy = np.array([np.asarray(j["node_cm"], float)[:2] / 100.0 for j in doc.get("junctions", [])]).reshape(-1, 2)
        com = [Polygon(np.asarray(lc["outer"], float) / 100.0) for lc in doc.get("landcover", [])
               if lc.get("kind") == "urban_commercial" and len(lc["outer"]) >= 3]
        com = [p if p.is_valid else p.buffer(0) for p in com]
        self.com_tree = STRtree(com) if com else None
        self.com = com

    def nearest_road(self, p):
        """(distance from p to the road EDGE, nearest point on the centre line, road class) or None."""
        if self.line_tree is None:
            return None
        pt = Point(p)
        idx = self.line_tree.query_nearest(pt, max_distance=SIDE_DIST_M + 30.0)
        if len(idx) == 0:
            return None
        best = None
        for i in np.atleast_1d(idx):
            ln = self.lines[i]
            d = ln.distance(pt) - self.widths[i] / 2.0
            if best is None or d < best[0]:
                q = ln.interpolate(ln.project(pt))
                best = (d, np.array([q.x, q.y]), self.classes[i])
        return best

    def obstacle_near(self, geom, pad=0.0):
        if self.ob_tree is None:
            return None
        idx = self.ob_tree.query(geom.buffer(pad) if pad else geom)
        if len(idx) == 0:
            return None
        return shapely.union_all(self.obstacles[idx])

    def obstacle_distance(self, p) -> float:
        if self.ob_tree is None:
            return math.inf
        pt = Point(p)
        idx = self.ob_tree.query_nearest(pt, max_distance=20.0)
        if len(idx) == 0:
            return math.inf
        return min(self.obstacles[i].distance(pt) for i in np.atleast_1d(idx))

    def commercial(self, p) -> bool:
        if self.com_tree is None:
            return False
        pt = Point(p)
        return any(self.com[i].contains(pt) for i in self.com_tree.query(pt))


# ---------------------------------------------------------------------------------------------------------------- building edges

def classify_edges(ring_m: np.ndarray, ctx: TileContext, poly_others) -> list:
    """Per edge of an open ring (Unreal metres): dict(i, p0, t, n, len, cls in front/side/back, dist, road_class, clear)."""
    n_pts = len(ring_m)
    side = 1.0 if signed_area(ring_m) > 0 else -1.0
    out = []
    for i in range(n_pts):
        p0, p1 = ring_m[i], ring_m[(i + 1) % n_pts]
        d = p1 - p0
        ln = float(math.hypot(*d))
        if ln < 0.01:
            out.append(None)
            continue
        t = d / ln
        nrm = np.array([d[1], -d[0]]) * side / ln            # outward (AddWalls)
        e = {"i": i, "p0": p0, "t": t, "n": nrm, "len": ln, "cls": "back", "dist": math.inf, "road_class": "", "clear": 0.0}
        out.append(e)
        if ln < MIN_FACADE_EDGE_M:
            continue
        mid = p0 + t * ln / 2.0
        nr = ctx.nearest_road(mid)
        if nr is None:
            continue
        dist, q, rcls = nr
        to = q - mid
        tl = float(math.hypot(*to))
        facing = float(nrm @ to) / tl if tl > 1e-6 else 1.0
        # something standing right in front of the edge (a neighbour wall) hides it
        probe = Point(mid + nrm * 1.0)
        blocked = poly_others is not None and poly_others(probe)
        e["dist"], e["road_class"] = dist, rcls
        if blocked:
            continue
        if dist <= FRONT_DIST_M and facing >= FRONT_FACING:
            e["cls"] = "front"
            e["clear"] = ctx.obstacle_distance(mid)
        elif dist <= SIDE_DIST_M and facing > -0.2:
            e["cls"] = "side"
    return out


def building_kind(b: dict) -> str:
    bt = str(b.get("building") or "").lower()
    cat = str(b.get("category") or "").lower()
    if bt in VACANT or cat == "construction":
        return "vacant"
    if bt in INDUSTRIAL or cat == "industrial":
        return "industrial"
    if cat == "utility":
        return "utility"
    if bt in INSTITUTIONAL or cat == "civic":
        return "institutional"
    if bt in {"commercial", "retail", "kiosk", "supermarket", "shop"} or cat == "commercial":
        return "commercial"
    if cat == "religious" or bt in NO_PARTS_BUILDINGS:
        return "landmark"
    return "residential"


# ------------------------------------------------------------------------------------------------------------- building parts

def _storeys(b: dict) -> int:
    h = float(b.get("height_m") or 3.0)
    return max(1, int(math.floor(h / STOREY_M + 0.25)))


def place_building_parts(b: dict, rings: list, edges_all: list, ctx: TileContext, out: _Out, rng, stats: dict) -> dict:
    """Facade, wall-service and roof parts for one building. Returns {'masked': {fp: [edge idx]}, 'shops': bool}."""
    base = float(b["base_z_cm"]) / 100.0
    height = float(b.get("height_m") or 3.0)
    roof = base + height
    storeys = _storeys(b)
    kind = building_kind(b)
    masked, has_shop_any = {}, False
    paint = int(rng.integers(len(VARIANTS["BP"]["Paint"])))
    metal = int(rng.integers(len(VARIANTS["BP"]["Metal"])))
    var = paint | (metal << 4)
    win_main = int(rng.choice(4, p=[0.35, 0.25, 0.2, 0.2]))
    near_main = any(e is not None and e["cls"] == "front" and e["road_class"] in MAIN_ROADS and e["dist"] <= 25.0
                    for edges in edges_all for e in edges)
    commercial = kind == "commercial" or ctx.commercial(np.mean(rings[0], axis=0))
    p_shop = 0.8 if (commercial or (kind == "residential" and near_main)) else 0.2
    if kind in ("institutional", "industrial", "utility", "vacant"):
        p_shop = 0.0
    wants_shop = rng.random() < p_shop
    vent_done = set()
    for fp, (ring, edges) in enumerate(zip(rings, edges_all)):
        fronts = [e for e in edges if e is not None and e["cls"] == "front"]
        sides = [e for e in edges if e is not None and e["cls"] == "side"]
        # the main front: the closest front edge gets the shops/entrance; other fronts get windows
        fronts.sort(key=lambda e: (e["dist"], -e["len"]))
        for k_front, e in enumerate(fronts):
            nb = int(math.floor(e["len"] / BAY_M))
            if nb < 1:
                continue
            masked.setdefault(fp, []).append(e["i"])
            p0, t, n = e["p0"], e["t"], e["n"]
            shop_edge = wants_shop and k_front == 0 and e["clear"] >= SHOP_CLEAR_M
            has_shop_any |= shop_edge
            shop_bays = set(range(nb)) if shop_edge else set()
            # ground floor
            if shop_edge:
                prev_sign = -1
                for k in range(nb):
                    r = rng.random()
                    sh = "SM_BP_Shop_Shutter_Closed" if r < 0.55 else ("SM_BP_Shop_Shutter_Half" if r < 0.70 else "SM_BP_Shop_Shutter_Open")
                    sv = int(rng.integers(len(VARIANTS["BP"]["Paint"]))) | (int(rng.integers(4)) << 4)
                    out.along(sh, p0, t, n, k * BAY_M, (k + 1) * BAY_M, base, variant=sv)
                    s = int(rng.integers(len(SIGNS)))
                    if s == prev_sign:
                        s = (s + 1 + int(rng.integers(len(SIGNS) - 1))) % len(SIGNS)
                    prev_sign = s
                    out.along(SIGNS[s], p0, t, n, k * BAY_M, (k + 1) * BAY_M, base + 3.10, variant=sv)
                    c = (k + 0.5) * BAY_M
                    out.along("SM_BP_TubeLight_Bracket", p0, t, n, c - 0.65, c + 0.65, base + 4.05)
                    stats["shop_bays"] = stats.get("shop_bays", 0) + 1
            elif k_front == 0:
                ent = int(min(nb - 1, max(0, round(e["len"] / 2.0 / BAY_M - 0.5))))
                c = (ent + 0.5) * BAY_M
                g = max(float(b.get("ground_min_z_cm", b["base_z_cm"])) / 100.0, base - 0.45)   # 0.45 m landing at the floor
                out.along("SM_BP_Entrance_Steps_Ramp", p0, t, n, c - 1.225, c + 1.225, g, variant=var)
                out.along("SM_BP_Entrance_Canopy", p0, t, n, c - 0.8, c + 0.8, g, variant=var)
                mx = c + 1.35 if c + 1.35 + 1.09 <= e["len"] else c - 1.35 - 1.09
                if mx >= 0:
                    out.along("SM_BP_Wall_MeterCluster", p0, t, n, mx, mx + 1.086, base + 1.3, variant=var)
                stats["entrances"] = stats.get("entrances", 0) + 1
                for k in range(nb):
                    if k == ent:
                        continue
                    w, ww = WINDOWS[win_main]
                    cc = (k + 0.5) * BAY_M
                    out.along(w, p0, t, n, cc - ww / 2, cc + ww / 2, base + 0.45 + 0.80, variant=var)
            # upper storeys
            bal_ok = not shop_edge
            for s in range(1, storeys):
                zs = base + s * STOREY_M
                if zs + 2.5 > roof:
                    break
                for k in range(nb):
                    cc = (k + 0.5) * BAY_M
                    if bal_ok and k not in shop_bays and rng.random() < 0.14:
                        bal = "SM_BP_Balcony_Grille_3m" if rng.random() < 0.6 else "SM_BP_Balcony_Parapet_3m"
                        out.along(bal, p0, t, n, k * BAY_M, (k + 1) * BAY_M, zs - 0.125, variant=var)
                        stats["balconies"] = stats.get("balconies", 0) + 1
                        continue
                    wi = win_main if rng.random() < 0.8 else int(rng.integers(len(WINDOWS)))
                    w, ww = WINDOWS[wi]
                    out.along(w, p0, t, n, cc - ww / 2, cc + ww / 2, zs + 0.80, variant=var)
                    stats["windows"] = stats.get("windows", 0) + 1
                    # split AC beside the window, in the gap at the bay end (clear of this and the next bay's window)
                    x0 = k * BAY_M + 2.52
                    if ww < 2.0 and x0 + 0.95 <= e["len"] and rng.random() < 0.25:
                        ac = "SM_BP_Wall_AC_Caged" if rng.random() < 0.3 else "SM_BP_Wall_AC_Outdoor"
                        out.along(ac, p0, t, n, x0, x0 + 0.95, zs + 0.05, variant=var)
                        stats["ac_units"] = stats.get("ac_units", 0) + 1
                # leftover strip of the edge: a toilet louvre when there is no side edge for it
                rest = e["len"] - nb * BAY_M
                if not sides and rest >= 1.3 and s not in vent_done:
                    out.along("SM_BP_Window_0p6_Louvre", p0, t, n, nb * BAY_M + (rest - 1.122) / 2, nb * BAY_M + (rest + 1.122) / 2,
                              zs + 1.55, variant=var)
                    vent_done.add(s)
            # drainpipe stack at the edge end nearer a junction, in the plain strip clear of the bays
            rest = e["len"] - nb * BAY_M
            if storeys >= 2 and (rest >= 0.35 or not shop_edge):
                p1 = p0 + t * e["len"]
                end_far = len(ctx.junction_xy) and (np.min(np.hypot(*(ctx.junction_xy - p1).T)) < np.min(np.hypot(*(ctx.junction_xy - p0).T)))
                xs = (e["len"] - 0.25) if (end_far and rest >= 0.35) or (rest >= 0.35 and not shop_edge and rng.random() < 0.5) else 0.08
                if xs < 0.2 and shop_edge:
                    xs = e["len"] - 0.25
                out.along("SM_BP_Wall_Drainpipe_Shoe", p0, t, n, xs, xs + 0.134, base)
                top = roof - 0.74
                z = base + 0.55
                while z < top - 0.05:
                    seg = min(3.2, top - z)
                    out.along("SM_BP_Wall_Drainpipe_3p2m", p0, t, n, xs, xs + 0.134, z, sz=seg / 3.2)
                    z += seg
                out.along("SM_BP_Wall_Drainpipe_Top", p0, t, n, xs, xs + 0.134, top)
                stats["drainpipes"] = stats.get("drainpipes", 0) + 1
        # side edges: one ventilator or louvre per storey (on a bay boundary, clear of the painted windows), ACs and the odd dish
        for e in sides:
            nb = int(math.floor(e["len"] / BAY_M))
            if nb < 1:
                continue
            for s in range(0, storeys):
                zs = base + s * STOREY_M
                if zs + 2.9 > roof:
                    break
                xb = BAY_M * int(rng.integers(1, nb + 1)) if nb >= 1 else e["len"] / 2
                xb = min(xb, e["len"] - 0.5)
                if s not in vent_done:
                    if rng.random() < 0.5:
                        out.along("SM_BP_Ventilator_Jali", e["p0"], e["t"], e["n"], xb - 0.4, xb + 0.4, zs + 2.15, variant=var)
                    else:
                        out.along("SM_BP_Window_0p6_Louvre", e["p0"], e["t"], e["n"], xb - 0.561, xb + 0.561, zs + 1.55, variant=var)
                    vent_done.add(s)
                elif s >= 1 and rng.random() < 0.2:
                    out.along("SM_BP_Wall_AC_Outdoor", e["p0"], e["t"], e["n"], xb - 0.475, xb + 0.475, zs + 0.05, variant=var)
                    stats["ac_units"] = stats.get("ac_units", 0) + 1
        if storeys >= 2 and sides and rng.random() < 0.10:
            e = sides[0]
            xb = min(BAY_M, e["len"] - 0.5)
            out.along("SM_BP_Wall_Dish", e["p0"], e["t"], e["n"], xb - 0.3, xb + 0.3, base + STOREY_M * (storeys - 1) + 1.6)
    return {"masked": masked, "shops": has_shop_any, "var": var}


def place_roof(b: dict, rings: list, holes: list, out: _Out, rng, front_n, var: int, stats: dict):
    """Parapet chains along every edge and free roof pieces (flat roofs only)."""
    roof = float(b["base_z_cm"]) / 100.0 + float(b.get("height_m") or 3.0)
    storeys = _storeys(b)
    jali = rng.random() < 0.3
    p3 = "SM_BP_Roof_Parapet_Jali_3m" if jali else "SM_BP_Roof_Parapet_3m"
    for ring in rings:
        side = 1.0 if signed_area(ring) > 0 else -1.0
        m = len(ring)
        for i in range(m):
            p0, p1 = ring[i], ring[(i + 1) % m]
            d = p1 - p0
            ln = float(math.hypot(*d))
            if ln < 0.15:
                continue
            t = d / ln
            n = np.array([d[1], -d[0]]) * side / ln
            k3 = int(math.floor(ln / 3.0))
            for k in range(k3):
                out.along(p3, p0, t, n, 3.0 * k, 3.0 * (k + 1), roof, variant=var)
            rest = ln - 3.0 * k3
            if rest >= 0.15:
                nf = max(1, int(math.ceil(rest - 1e-6)))
                w = rest / nf
                for j in range(nf):
                    a = 3.0 * k3 + j * w
                    out.along("SM_BP_Roof_Parapet_1m", p0, t, n, a, a + w, roof, sx=w, variant=var)
            stats["parapets"] = stats.get("parapets", 0) + k3 + (1 if rest >= 0.15 else 0)
    # free pieces: rejection sampling inside the largest footprint, inset 0.65 m (parapet + 0.5 m)
    big = max(range(len(rings)), key=lambda k: abs(signed_area(rings[k])))
    poly = Polygon(rings[big], holes[big]).buffer(0)
    inner = poly.buffer(-0.65, join_style="mitre")
    if inner.is_empty or inner.area < 4.0:
        return
    mrr = poly.minimum_rotated_rectangle
    c = np.asarray(mrr.exterior.coords)[:4]
    e0, e1 = c[1] - c[0], c[2] - c[1]
    ax = e0 / max(np.hypot(*e0), 1e-6) if np.hypot(*e0) >= np.hypot(*e1) else e1 / max(np.hypot(*e1), 1e-6)
    yaw_base = math.degrees(math.atan2(ax[1], ax[0]))
    centre = np.array(poly.centroid.coords[0])
    span = max(np.hypot(*e0), np.hypot(*e1))
    placed = []

    def try_place(piece, prefer_back=False, tries=14):
        w, dpt = ROOF_FREE[piece]
        for _ in range(tries):
            yaw = yaw_base + 90.0 * int(rng.integers(4))
            th = math.radians(yaw)
            ux, uy = np.array([math.cos(th), math.sin(th)]), np.array([-math.sin(th), math.cos(th)])
            pc = inner.representative_point() if inner.area < 1 else None
            minx, miny, maxx, maxy = inner.bounds
            cc = np.array([rng.uniform(minx, maxx), rng.uniform(miny, maxy)]) if pc is None else np.array(pc.coords[0])
            if prefer_back and front_n is not None and float((cc - centre) @ front_n) > -0.1 * span:
                continue
            o = cc - ux * w / 2 - uy * dpt / 2
            rect = Polygon([o, o + ux * w, o + ux * w + uy * dpt, o + uy * dpt])
            if not inner.contains(rect) or any(rect.intersects(q) for q in placed):
                continue
            placed.append(rect.buffer(0.3))
            # footprint in Unreal: x in [0, W], y in [0, D] from the origin (Blender y in [-D, 0] mirrored)
            org = o if STREET_FACE_SIGN > 0 else o + uy * dpt
            out.add(piece, org[0], org[1], roof, yaw, variant=var, flags=FLAG_SOLID if piece.startswith("SM_BP_Roof_Mumty") else 0)
            stats["roof_free"] = stats.get("roof_free", 0) + 1
            return True
        return False

    mumty_tank = False
    if storeys >= 2:
        mumty_tank = rng.random() < 0.45
        ok = try_place("SM_BP_Roof_Mumty_Tank" if mumty_tank else "SM_BP_Roof_Mumty", prefer_back=True) or \
            try_place("SM_BP_Roof_Mumty_Tank" if mumty_tank else "SM_BP_Roof_Mumty")
        mumty_tank = mumty_tank and ok
    if not mumty_tank:
        for _ in range(1 + int(rng.random() < 0.35)):
            try_place("SM_BP_Roof_Tank_1000L" if rng.random() < 0.6 else "SM_BP_Roof_Tank_500L_Stand")
    if rng.random() < 0.35:
        try_place("SM_BP_Roof_DishCluster")
    if rng.random() < 0.40:
        try_place("SM_BP_Roof_Clothesline")


# ----------------------------------------------------------------------------------------------------------- compound walls

def wall_style(kind: str, rng) -> str | None:
    if kind in ("commercial", "landmark"):
        return None
    if kind == "vacant":
        return "brick_stepped" if rng.random() < 0.3 else ("brick" if rng.random() < 0.6 else "block")
    if kind == "institutional":
        return "tall_glass" if rng.random() < 0.35 else "tall"
    if kind == "industrial":
        return "tall_glass"
    if kind == "utility":
        return "tall_barbed"
    r = rng.random()
    if r < 0.60:
        return "plaster"
    if r < 0.90:
        return "grille_bars" if rng.random() < 0.6 else "grille_diamond"
    return "brick"


def make_plot(fp: Polygon, front: dict, ctx: TileContext, others_near, cell, rng):
    """Synthetic plot: the footprint buffered 1.5-3 m, extended toward the road to ROAD_MARGIN_M off its surface, clipped by the
    road surfaces, the neighbours' footprints (plus 0.5 m) and the building's Voronoi cell. None if no front yard fits."""
    buf = float(rng.uniform(1.5, 3.0))
    depth = min(front["dist"] - ROAD_MARGIN_M, 15.0)
    plot = fp.buffer(buf, join_style="mitre", mitre_limit=2.0)
    if depth > buf:
        p0, t, n = front["p0"], front["t"], front["n"]
        a, bb = p0 - t * buf, p0 + t * (front["len"] + buf)
        yard = Polygon([a, bb, bb + n * (depth + 0.5), a + n * (depth + 0.5)])
        plot = plot.union(yard)
    ob = ctx.obstacle_near(plot, pad=1.0)
    if ob is not None:
        plot = plot.difference(ob.buffer(ROAD_MARGIN_M, quad_segs=3))
    if others_near is not None and not others_near.is_empty:
        plot = plot.difference(others_near.buffer(0.5, join_style="mitre"))
    if cell is not None:
        plot = plot.intersection(cell)
    parts = [g for g in getattr(plot, "geoms", [plot]) if g.geom_type == "Polygon" and not g.is_empty]
    if not parts:
        return None
    plot = max(parts, key=lambda g: g.intersection(fp).area)
    if plot.intersection(fp).area < 0.5 * fp.area:
        return None
    plot = Polygon(plot.exterior.coords).simplify(0.25)
    # yard depth actually left in front of the building
    mid = front["p0"] + front["t"] * front["len"] / 2
    ray = LineString([mid + front["n"] * 0.05, mid + front["n"] * (depth + 1.0)])
    inside = ray.intersection(plot)
    if inside.is_empty or inside.length < 1.2:
        return None
    return plot


def _fill_run(out: _Out, style: str, p0, t, n, s0, s1, z_fn, rng, var, start_pillar=True, end_pillar=True):
    """Chain wall pieces (and pillars) over [s0, s1] along (p0, t), street face along n."""
    walls, f1, f05, pillars, _ = WALL_STYLES[style]
    pil = pillars[0] if pillars else None
    if pillars and len(pillars) > 1:
        pil = pillars[int(rng.integers(len(pillars)))]
    pl = PILLAR_LEN.get(pil, 0.0) if pil else 0.0
    s = s0
    L = s1 - s0
    if L < 0.3:
        return
    if pil and start_pillar:
        out.along(pil, p0, t, n, s, s + pl, z_fn(p0 + t * s), variant=var, flags=FLAG_SOLID)
        s += pl
    end = s1 - (pl if (pil and end_pillar) else 0.0)
    unit = 2.0 + pl
    rem = end - s
    nfull = int(math.floor((rem + (pl if pil else 0.0)) / unit)) if pil else int(math.floor(rem / 2.0))
    # leftover after the full 2 m units
    used = nfull * 2.0 + max(nfull - 1, 0) * pl if pil else nfull * 2.0
    left = rem - used
    wscale = 1.0
    fillers = []
    if left > 1e-3:
        if left < 0.45 and nfull > 0:
            wscale = (2.0 * nfull + left) / (2.0 * nfull)
            left = 0.0
        else:
            if pil and nfull > 0:
                left -= pl                      # a pillar between the last unit and the filler
            opts = [(1.0, [f1])] + ([(0.5, [f05]), (1.5, [f1, f05])] if f05 else [(2.0, [f1, f1])]) + [(2.0, [walls[0]])]
            if left > 0.05:
                tot, fl = min(opts, key=lambda o: abs(left / o[0] - 1.0))
                fillers = [(p, left * (1.0 if p == f1 else (0.5 if p == f05 else 2.0)) / tot) for p in fl]
    for k in range(nfull):
        if k > 0 and pil:
            out.along(pil, p0, t, n, s, s + pl, z_fn(p0 + t * s), variant=var, flags=FLAG_SOLID)
            s += pl
        piece = walls[int(rng.integers(len(walls)))]
        ln = 2.0 * wscale
        out.along(piece, p0, t, n, s, s + ln, z_fn(p0 + t * s), sx=wscale, variant=var, flags=FLAG_SOLID)
        s += ln
    if fillers:
        if pil and nfull > 0:
            out.along(pil, p0, t, n, s, s + pl, z_fn(p0 + t * s), variant=var, flags=FLAG_SOLID)
            s += pl
        for piece, ln in fillers:
            nominal = 1.0 if piece == f1 else (0.5 if piece == f05 else 2.0)
            out.along(piece, p0, t, n, s, s + ln, z_fn(p0 + t * s), sx=ln / nominal, variant=var, flags=FLAG_SOLID)
            s += ln
    if pil and end_pillar:
        out.along(pil, p0, t, n, s1 - pl, s1, z_fn(p0 + t * (s1 - pl)), variant=var, flags=FLAG_SOLID)


def place_compound(b: dict, plot: Polygon, fp: Polygon, style: str, ctx: TileContext, keep_segment, z_fn, out: _Out, rng, stats: dict):
    """Walls along the plot outline, gate on the edge that faces the nearest road."""
    ring = np.asarray(plot.exterior.coords)[:-1]
    if len(ring) < 3:
        return
    side = 1.0 if signed_area(ring) > 0 else -1.0
    paint = int(rng.integers(len(VARIANTS["CW"]["Paint"]) - 1))
    metal = int(rng.integers(len(VARIANTS["CW"]["Metal"])))
    var = paint | (metal << 4)
    side_style = WALL_STYLES[style][4]
    c = np.array(fp.centroid.coords[0])
    nr = ctx.nearest_road(c)
    edges = []
    for i in range(len(ring)):
        p0, p1 = ring[i], ring[(i + 1) % len(ring)]
        d = p1 - p0
        ln = float(math.hypot(*d))
        if ln < 0.3:
            continue
        t = d / ln
        n = np.array([d[1], -d[0]]) * side / ln
        mid = p0 + t * ln / 2
        road_d = ctx.obstacle_distance(mid)
        face = 0.0
        if nr is not None:
            to = nr[1] - mid
            face = float(n @ to) / max(float(math.hypot(*to)), 1e-6)
        edges.append({"p0": p0, "t": t, "n": n, "len": ln, "road_d": road_d, "face": face})
    if not edges:
        return
    # front edge: on the road setback and facing the nearest road
    cand = [e for e in edges if e["road_d"] <= ROAD_MARGIN_M + 0.6 and e["face"] > 0.3]
    if not cand:                         # yard ends short of the road (deep setback): the edge nearest the road that faces it
        cand = [e for e in edges if e["face"] > 0.5]
        cand = [min(cand, key=lambda e: e["road_d"])] if cand else []
    front = max(cand, key=lambda e: (e["len"] >= 6.4, e["face"] * min(e["len"], 12.0))) if cand else None
    gate_span = None
    if front is not None:
        ped = rng.random() < 0.4 and front["len"] >= 5.85 + 2.0
        need = 3 * GATE_PILLAR + GATE_W + PED_W if ped else 2 * GATE_PILLAR + GATE_W
        if front["len"] >= need + 2.0:
            sc = float((c - front["p0"]) @ front["t"])
            g0 = min(max(sc - (2 * GATE_PILLAR + GATE_W) / 2, 1.0), front["len"] - 1.0 - need)
            gate_span = (g0, g0 + need, ped)
        elif front["len"] >= 2 * GATE_PILLAR + PED_W + 1.2:
            g0 = (front["len"] - (2 * GATE_PILLAR + PED_W)) / 2
            gate_span = (g0, g0 + 2 * GATE_PILLAR + PED_W, "only")
    gate_letter = "ABC"[int(rng.integers(3))]
    for e in edges:
        st = style if e is front else side_style
        p0, t, n = e["p0"], e["t"], e["n"]
        runs = [(0.0, e["len"], True, True)]
        if e is front and gate_span is not None:
            g0, g1, ped = gate_span
            z = z_fn(p0 + t * (g0 + g1) / 2)
            s = g0
            out.along("SM_CW_Pillar_Gate", p0, t, n, s, s + GATE_PILLAR, z, variant=var, flags=FLAG_SOLID)
            s += GATE_PILLAR
            if ped != "only":
                half = rng.random() < 0.2
                out.along(f"SM_CW_Gate_{gate_letter}_{'HalfOpen' if half else 'Closed'}", p0, t, n, s, s + GATE_W, z, variant=var,
                          flags=0 if half else FLAG_SOLID)
                s += GATE_W
                out.along("SM_CW_Pillar_Gate", p0, t, n, s, s + GATE_PILLAR, z, variant=var, flags=FLAG_SOLID)
                s += GATE_PILLAR
                stats["gates"] = stats.get("gates", 0) + 1
                gc = p0 + t * (g0 + GATE_PILLAR + GATE_W / 2)
            if ped:
                pg = "SM_CW_PedGate_C" if gate_letter == "C" else ("SM_CW_PedGate_A_HalfOpen" if rng.random() < 0.2 else "SM_CW_PedGate_A")
                out.along(pg, p0, t, n, s, s + PED_W, z, variant=var)
                s += PED_W
                out.along("SM_CW_Pillar_Gate", p0, t, n, s, s + GATE_PILLAR, z, variant=var, flags=FLAG_SOLID)
                stats["ped_gates"] = stats.get("ped_gates", 0) + 1
                if ped == "only":
                    gc = p0 + t * (g0 + GATE_PILLAR + PED_W / 2)
            kind = building_kind(b)
            if kind == "residential" and rng.random() < 0.3:
                kc = gc + n * 1.0
                out.add("SM_CW_Kolam", kc[0], kc[1], z_fn(kc) + 0.01, _yaw_for_normal(n)[0])
                stats["kolams"] = stats.get("kolams", 0) + 1
            if rng.random() < 0.6 and g0 >= 0.8:
                mc = p0 + t * (g0 - 0.35) + n * WALL_HALF_THICK
                out.add("SM_CW_MeterBox", mc[0], mc[1], z_fn(mc), _yaw_for_normal(n)[0], variant=var)
            if rng.random() < 0.5:
                pc = p0 + t * (g0 + GATE_PILLAR / 2) + n * 0.28
                out.add("SM_CW_NumberPlaque", pc[0], pc[1], z, _yaw_for_normal(n)[0])
            runs = [(0.0, g0, True, False), (g1, e["len"], False, True)]
        for s0, s1, sp, ep in runs:
            # skip the parts of the outline that run along a building wall or that a neighbour's plot already walls
            for a, bnd in keep_segment(p0, t, n, s0, s1):
                _fill_run(out, st, p0, t, n, a, bnd, z_fn, rng, var, start_pillar=sp or a > s0 + 1e-6, end_pillar=ep or bnd < s1 - 1e-6)
                stats["wall_m"] = stats.get("wall_m", 0.0) + (bnd - a)


# ------------------------------------------------------------------------------------------------------------------- tile driver

def place_tile(doc: dict, ground_z_m=None) -> tuple[np.ndarray, dict]:
    """Placements for one tile document. ground_z_m(x_m, y_m) -> terrain height in metres (Unreal frame); default: building floor."""
    ctx = TileContext(doc)
    out = _Out()
    stats = {}
    blds = doc.get("buildings", [])
    polys, owners, rings_of, holes_of = [], [], [], []
    for bi, b in enumerate(blds):
        rs, hs = [], []
        for f in b["footprints_cm"]:
            r = open_ring(f["outer"]) / 100.0
            rs.append(r)
            hs.append([np.asarray(h, float)[:, :2] / 100.0 for h in f["holes"]])
            if len(r) >= 3:
                p = Polygon(r)
                polys.append(p if p.is_valid else p.buffer(0))
                owners.append(bi)
        rings_of.append(rs)
        holes_of.append(hs)
    polys_a = np.array(polys, dtype=object)
    owners_a = np.asarray(owners, int)
    btree = STRtree(polys_a) if len(polys) else None
    cents = np.array([np.mean(np.vstack(rs), axis=0) if rs else (0.0, 0.0) for rs in rings_of]).reshape(-1, 2)

    def others_at(bi):
        def f(pt):
            for k in btree.query(pt):
                if owners_a[k] != bi and polys_a[k].contains(pt):
                    return True
            return False
        return f

    # Voronoi cells of the building centres: neighbouring plots meet on one line
    cells = {}
    if len(blds) >= 2:
        mp = shapely.MultiPoint(cents)
        vor = shapely.voronoi_polygons(mp, extend_to=shapely.box(*mp.bounds).buffer(200.0))
        vtree = STRtree(np.array(list(vor.geoms), dtype=object))
        vg = np.array(list(vor.geoms), dtype=object)
        for bi in range(len(blds)):
            pt = Point(cents[bi])
            for k in vtree.query(pt):
                if vg[k].contains(pt) or vg[k].touches(pt):
                    cells[bi] = vg[k]
                    break

    meta_b = []
    plots = {}
    pending_walls = []
    for bi, b in enumerate(blds):
        rings = rings_of[bi]
        if not rings or any(len(r) < 3 for r in rings):
            continue
        kind = building_kind(b)
        oid = int(b["osm_id"])
        rng = _rng(oid, 1)
        named_landmark = int(b.get("zone", 0)) == 2 and bool(b.get("name")) and kind != "residential"
        if kind == "landmark" or named_landmark:
            continue
        if int(b.get("zone", 0)) == 0 and any(len(hs) == 0 and cpp_pitched_roof(r * 100.0, oid) for r, hs in zip(rings, holes_of[bi])):
            stats["pitched_skipped"] = stats.get("pitched_skipped", 0) + 1
            continue                     # pitched clay-tile roof from AddBuildingDetail stays procedural
        edges_all = [classify_edges(r, ctx, others_at(bi)) for r in rings]
        fronts = [e for edges in edges_all for e in edges if e is not None and e["cls"] == "front"]
        if not fronts:
            continue
        res = place_building_parts(b, rings, edges_all, ctx, out, rng, stats)
        main = min(fronts, key=lambda e: (e["dist"], -e["len"]))
        place_roof(b, rings, holes_of[bi], out, _rng(oid, 2), main["n"], res["var"], stats)
        stats["kit_buildings"] = stats.get("kit_buildings", 0) + 1
        meta_b.append({"osm_id": oid, "masked": {str(k): v for k, v in res["masked"].items()}})
        # compound wall: not in front of shops
        if res["shops"]:
            continue
        rngw = _rng(oid, 3)
        style = wall_style(kind, rngw)
        if style is None or int(b.get("zone", 0)) == 2 and kind != "residential":
            continue
        fp = max((Polygon(r) for r in rings), key=lambda p: p.area).buffer(0)
        near = btree.query(fp.buffer(12.0))
        others = [polys_a[k] for k in near if owners_a[k] != bi]
        others_u = shapely.union_all(others) if others else None
        main_fp_edges = [e for e in edges_all[0] if e is not None and e["cls"] == "front"] or [main]
        front = min(main_fp_edges, key=lambda e: (e["dist"], -e["len"]))
        plot = make_plot(fp, front, ctx, others_u, cells.get(bi), rngw)
        if plot is None:
            continue
        plots[bi] = plot
        pending_walls.append((bi, b, fp, style, others_u, rngw))

    # walls: second pass, so a boundary shared by two plots is walled once (by the plot with the smaller building index)
    ptree_keys = list(plots.keys())
    ptree = STRtree(np.array([plots[k].exterior for k in ptree_keys], dtype=object)) if plots else None
    for bi, b, fp, style, others_u, rngw in pending_walls:
        own_and_others = fp if others_u is None else shapely.union(fp, others_u)

        def keep_segment(p0, t, n, s0, s1, bi=bi, own_and_others=own_and_others):
            if s1 - s0 < 0.3:
                return []
            steps = max(2, int(math.ceil((s1 - s0) / 0.5)))
            ss = np.linspace(s0, s1, steps + 1)
            mids = [(ss[k] + ss[k + 1]) / 2 for k in range(steps)]
            ok = []
            for s in mids:
                p = p0 + t * s
                pt = Point(p)
                good = own_and_others.distance(pt) > 0.45
                if good and ptree is not None:
                    for k in ptree.query(pt.buffer(0.35)):
                        ob = ptree_keys[k]
                        if ob < bi and plots[ob].exterior.distance(pt) < 0.35:
                            good = False
                            break
                ok.append(good)
            spans, cur = [], None
            for k, g in enumerate(ok):
                if g and cur is None:
                    cur = ss[k]
                if not g and cur is not None:
                    spans.append((cur, ss[k]))
                    cur = None
            if cur is not None:
                spans.append((cur, ss[-1]))
            return [(a, c) for a, c in spans if c - a >= 0.5]

        base_m = float(b.get("ground_min_z_cm", b["base_z_cm"])) / 100.0
        z_fn = (lambda p: float(ground_z_m(p[0], p[1]))) if ground_z_m is not None else (lambda p, z=base_m: z)
        place_compound(b, plots[bi], fp, style, ctx, keep_segment, z_fn, out, rngw, stats)
        stats["walled_plots"] = stats.get("walled_plots", 0) + 1

    rec = out.array()
    counts = np.bincount(rec["piece"], minlength=len(PIECES)) if len(rec) else np.zeros(len(PIECES), int)
    meta = {"tile_id": doc.get("tile_id"), "record": {"size_bytes": KIT_DTYPE.itemsize, "fields": [[n, KIT_DTYPE[n].str] for n in KIT_DTYPE.names]},
            "pieces": PIECES, "variants": VARIANTS, "flags": {"solid": FLAG_SOLID}, "street_face_sign": STREET_FACE_SIGN,
            "buildings": meta_b, "stats": {k: (round(v, 1) if isinstance(v, float) else v) for k, v in stats.items()},
            "piece_counts": {PIECES[i]: int(c) for i, c in enumerate(counts) if c},
            "provenance": "designed: plots, styles, gates and building parts are procedural (seed %d) on OSM/Overture footprints and OSM roads" % SEED}
    return rec, meta


def build_kits(cfg: dict) -> dict:
    """CLI stage `kits`: placements for every tile (or PROJECTA_ONLY_TILES) from the tile JSON already on disk."""
    from .config import GENERATED_DIR, ensure_dir
    from .crs import unreal_to_master
    from .regions import world_origin
    from .terrain import load_dem, sample_bilinear
    from .tiler import _only_tiles
    wdir = GENERATED_DIR / "unreal" / cfg["id"]
    out_dir = ensure_dir(wdir / "kits")
    origin = world_origin(cfg)
    dem, tf = load_dem(cfg)

    def ground(x_m, y_m):
        e, n, _ = unreal_to_master(x_m * 100.0, y_m * 100.0, 0.0, origin)
        return float(sample_bilinear(dem, tf, np.array([e]), np.array([n]))[0]) - origin.height_datum_m

    only = _only_tiles()
    totals, done = {}, []
    for f in sorted((wdir / "tiles").glob("*.json")):
        tid = f.stem
        if only and tid not in only:
            continue
        with open(f, encoding="utf-8") as fh:
            doc = json.load(fh)
        if not doc.get("buildings"):
            continue
        rec, meta = place_tile(doc, ground)
        rec.tofile(out_dir / f"{tid}.bin")
        with open(out_dir / f"{tid}.json", "w", encoding="utf-8") as fh:
            json.dump(meta, fh, separators=(",", ":"))
        for k, v in meta["piece_counts"].items():
            totals[k] = totals.get(k, 0) + v
        done.append(tid)
        print(f"   {tid}: {len(rec):7d} pieces, {meta['stats'].get('kit_buildings', 0)} buildings with parts, "
              f"{meta['stats'].get('walled_plots', 0)} walled plots", flush=True)
    return {"dir": str(out_dir), "tiles": done, "pieces": int(sum(totals.values()))}
