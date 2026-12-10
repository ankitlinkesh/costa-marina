"""Project A - Napier-Marina slice, element 3: roads (Kamarajar Salai, Rajaji Salai, junctions, kerbs, footpaths, medians,
markings, drainage) -> blend/03_roads.blend

Run headless (after 03_roads_layout.py):
    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python 03_roads_build.py

AXIS CONVENTION (same as the 01_ground / 02_bridge scripts)
    Blender metres, X east, Y NORTH, Z up, origin = SW corner of the slice:
        blender_x = UnrealX_m - 10200        blender_y = -UnrealY_m - 25850
    Road objects keep world coordinates in their vertices (object origin at the chunk's first point, identity rotation) except
    instanced modules (kerb units, gullies, covers), whose local frame is x = along the kerb, y = toward the road, z up.

Elements 1 (ground) and 2 (Napier Bridge) are LINKED for context and for the seams; nothing in them is changed.
Heights: every road surface is designed from the element-1 terrain (ray cast on the linked tiles): a smoothed upper envelope of
the ground across the carriageway + 1.2 cm, crowned 2 % per carriageway, flattened in junctions; within 12 m of a bridge seam it
blends into ground + 1.2 cm sampled exactly like element 2 (0.25 m lattice in the bridge frame), so the seam rows coincide.

Collections
    RD_Asphalt     carriageway ribbons (per street segment, <= ~120 m chunks) and junction patches
    RD_Markings    thermoplastic markings (lane / edge / stop lines, zebra crossings)
    RD_Kerbs       kerb-unit point clouds instanced with geometry nodes (one object per kerb run)
    RD_Footpaths   footpaths, promenade, back edging (per kerb run, <= ~100 m chunks)
    RD_Medians     median / island infill (soil + grass)
    RD_Drainage    gully gratings, manhole covers (instanced)
    RD_Modules     (hidden) module source objects
    CAMERAS / LIGHTS render cameras (a)-(f), sun for Chennai 11:00 IST
"""
import bmesh
import bpy
import importlib.util
import json
import math
import os
import sys
import time

import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
TEX = os.path.join(ART, "textures")
D3 = os.path.join(ART, "data", "03_roads")
BLEND1 = os.path.join(ART, "blend", "01_ground.blend")
BLEND2 = os.path.join(ART, "blend", "02_napier_bridge.blend")
BLEND3 = os.path.join(ART, "blend", "03_roads.blend")
REPORT = {}
LAY = json.load(open(os.path.join(D3, "layout.json")))
EXT = LAY["params"]["EXT"]
STAGE = os.environ.get("RD_STAGE", "all")


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0

# ======================================================================= link elements 1 and 2
with bpy.data.libraries.load(BLEND1, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("GROUND_Terrain", "GROUND_Water", "CONTEXT_RenderOnly")]
for c in dst.collections:
    scene.collection.children.link(c)
ground_tiles = {o.name: o for c in dst.collections for o in c.all_objects if o.name.startswith("T_ground_")}
with bpy.data.libraries.load(BLEND2, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("BR_Deck", "BR_Structure", "BR_Arches", "BR_Railings", "BR_Lights")]
for c in dst.collections:
    scene.collection.children.link(c)
bridge_asphalt = [o for c in dst.collections for o in c.all_objects if o.name.startswith("BR_asphalt_")]


def coll(name, hide=False):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    if hide:
        c.hide_render = True
        c.hide_viewport = True
    return c


C_ASP = coll("RD_Asphalt")
C_MRK = coll("RD_Markings")
C_KRB = coll("RD_Kerbs")
C_FTP = coll("RD_Footpaths")
C_MED = coll("RD_Medians")
C_DRN = coll("RD_Drainage")
C_MOD = coll("RD_Modules", hide=True)
C_CAM = coll("CAMERAS")
C_LIT = coll("LIGHTS")

# ======================================================================= terrain ray casts (per tile BVH)
dg = bpy.context.evaluated_depsgraph_get()
TILE = 350.0
TBVH = {}
for name, o in ground_tiles.items():
    _, ci, ri = name.split("_")[1:4] if name.count("_") >= 3 else (None, 0, 0)
    ci, ri = int(name.split("_")[2]), int(name.split("_")[3])
    me = o.data
    co = np.empty(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) + np.array(o.matrix_basis.translation)
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    TBVH[(ci, ri)] = BVHTree.FromPolygons(co.tolist(), tri.reshape(-1, 3).tolist())
log("terrain BVH tiles", len(TBVH))


def terrain_z(x, y):
    ci = int(min(max(x // TILE, 0), 3))
    ri = int(min(max(y // TILE, 0), 3))
    for dc, dr in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
        b = TBVH.get((ci + dc, ri + dr))
        if b is None:
            continue
        h = b.ray_cast(Vector((x, y, 100.0)), Vector((0, 0, -1)))
        if h[0] is not None:
            return h[0].z
    return float("nan")


def terrain_v(xy):
    xy = np.asarray(xy, float).reshape(-1, 2)
    return np.array([terrain_z(float(x), float(y)) for x, y in xy])


# ======================================================================= bridge seam lattice (identical to element 2's terr())
C0 = np.array([590.68673529, 704.84402941])
UB = np.array([0.23121452, 0.97290279])
NB = np.array([0.97290279, -0.23121452])
LB = 86.0
TGL = np.arange(-19.0, 19.01, 0.25)
SEAM_LAT = {}
for sg in (-1, 1):
    SL = sg * (LB + np.arange(0, 16.01, 0.25))           # rows from the seam outward, on the bridge lattice
    lat = np.empty((len(SL), len(TGL)))
    for i, s in enumerate(SL):
        for k, t in enumerate(TGL):
            p = C0 + s * UB + t * NB
            lat[i, k] = terrain_z(p[0], p[1])
    SEAM_LAT[sg] = (SL, lat)


def seam_terr(xy):
    """element-2 style bilinear terrain on the 0.25 m bridge lattice (only valid within 16 m beyond a seam)"""
    xy = np.asarray(xy, float).reshape(-1, 2)
    d = xy - C0
    s = d @ UB
    t = d @ NB
    out = np.empty(len(xy))
    for sg in (-1, 1):
        m = (np.sign(s) == sg)
        if not m.any():
            continue
        SL, lat = SEAM_LAT[sg]
        fi = np.clip((np.abs(s[m]) - LB) / 0.25, 0, len(SL) - 1.001)
        fj = np.clip((t[m] - TGL[0]) / 0.25, 0, len(TGL) - 1.001)
        i0, j0 = np.floor(fi).astype(int), np.floor(fj).astype(int)
        a, b = fi - i0, fj - j0
        out[m] = (lat[i0, j0] * (1 - a) * (1 - b) + lat[i0 + 1, j0] * a * (1 - b) + lat[i0, j0 + 1] * (1 - a) * b
                  + lat[i0 + 1, j0 + 1] * a * b)
    return out


log("seam lattices done")


# ======================================================================= alignments from the layout
def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


class ALN:
    def __init__(self, name, d):
        self.name = name
        self.P = np.array(d["P"])
        self.s = np.array(d["s"])
        self.Nl = np.array(d["Nl"])
        self.T = np.c_[self.Nl[:, 1], -self.Nl[:, 0]]
        self.L = float(self.s[-1])
        self.info = d["info"]
        self.cls = d["cls"]
        self.arr = {k: np.array(d[k]) for k in ("med", "edgeL", "edgeR", "fpl", "fpr", "camber")}
        self.seam = 0 if str(self.info.get("start", "")).startswith("seam") else None
        self.node_ends = []

    def a(self, key, s):
        return np.interp(s, self.s, self.arr[key])

    def frame(self, s):
        s = np.asarray(s, float)
        sc = np.clip(s, 0, self.L)
        x = np.interp(sc, self.s, self.P[:, 0])
        y = np.interp(sc, self.s, self.P[:, 1])
        tx = np.interp(sc, self.s, self.T[:, 0])
        ty = np.interp(sc, self.s, self.T[:, 1])
        nn = np.hypot(tx, ty)
        tx, ty = tx / nn, ty / nn
        ex = s - sc                                     # linear extrapolation beyond the ends
        return np.stack([x + ex * tx, y + ex * ty], -1), np.stack([tx, ty], -1), np.stack([-ty, tx], -1)

    def pt(self, s, t):
        p, _, n = self.frame(s)
        return p + np.asarray(t, float)[..., None] * n

    def edge(self, side, s):
        return self.a("edgeL" if side == "L" else "edgeR", s)


AL = {k: ALN(k, v) for k, v in LAY["alignments"].items()}
for sg in LAY["segments"]:
    al = AL[sg["al"]]
    if sg["start"] == "node":
        al.node_ends.append(sg["s0"])
    if sg["end"] == "node":
        al.node_ends.append(sg["s1"])

# ---- envelope height along each alignment
ZC = {}
for al in AL.values():
    ss = np.arange(0.0, al.L + 0.5, 1.0)
    ss[-1] = min(ss[-1], al.L)
    zmax = np.empty(len(ss))
    for i, s in enumerate(ss):
        tt = np.linspace(al.edge("R", s) - 0.3, al.edge("L", s) + 0.3, 9)
        zmax[i] = np.nanmax(terrain_v(al.pt(np.full(9, s), tt)))
    zmax = np.where(np.isnan(zmax), np.nanmean(zmax), zmax)

    def gauss(v, sig):
        k = int(3 * sig)
        x = np.arange(-k, k + 1)
        w = np.exp(-0.5 * (x / sig) ** 2)
        w /= w.sum()
        pad = np.r_[np.full(k, v[0]), v, np.full(k, v[-1])]
        return np.convolve(pad, w, "valid")

    rm = np.array([zmax[max(0, i - 2):i + 3].max() for i in range(len(zmax))])
    z = gauss(rm, 5.0)
    z = np.maximum(z, zmax)
    z = gauss(z, 2.0)
    ZC[al.name] = (ss, z + 0.012)
    REPORT[f"envelope_{al.name}_max_lift_m"] = round(float(np.max(z - zmax)), 3)
log("envelopes done")

CAMBER = 0.02


def camber(al, s, t):
    """crown per carriageway (dual) or on the centreline (undivided); 0 at every kerb face"""
    s = np.asarray(s, float)
    t = np.asarray(t, float)
    hm = 0.5 * al.a("med", s)
    eL, eR = al.edge("L", s), al.edge("R", s)
    cl, hl = 0.5 * (hm + eL), 0.5 * (eL - hm)
    cr, hr = 0.5 * (-hm + eR), 0.5 * (-hm - eR)
    c_d = np.where(t >= 0, hl - np.abs(t - cl), hr - np.abs(t - cr))
    c_d = np.where(np.abs(t) < hm, 0.0, c_d)
    h_u = np.minimum(eL, -eR)
    c_u = np.where(t >= 0, (1 - t / eL) * h_u, (1 - t / eR) * h_u)
    c = np.where(hm > 0.05, c_d, c_u)
    return np.clip(c, -0.5, None) * CAMBER


def fade(al, s):
    s = np.asarray(s, float)
    f = np.ones_like(s)
    for e in al.node_ends:
        f = np.minimum(f, smoothstep(0.0, 12.0, np.abs(s - e)))
    if al.seam is not None:
        f = np.minimum(f, smoothstep(2.0, 14.0, s))
    return f


def H(al, s, t, clamp=True):
    """designed road surface height of alignment al at (s, t)"""
    s = np.asarray(s, float)
    t = np.asarray(t, float)
    ss, zc = ZC[al.name]
    z = np.interp(s, ss, zc) + camber(al, s, t) * fade(al, s)
    xy = al.pt(s, t)
    if al.seam is not None:
        w = smoothstep(12.0, 0.0, s)
        if np.any(w > 0):
            zs = seam_terr(xy) + 0.012
            z = np.where(w > 0, w * zs + (1 - w) * z, z)
    if clamp:
        ter = terrain_v(xy)
        far = (al.seam is None) | (s > 12.0)
        z = np.where(far & (ter + 0.008 > z), ter + 0.010, z)
    return z


# ======================================================================= mesh helpers
def mesh_from(name, verts, faces, uvs=None, attrs=None, mats=()):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    if uvs:
        for uvname, per_vert in uvs.items():
            ul = me.uv_layers.new(name=uvname)
            lv = np.empty(len(me.loops), np.int32)
            me.loops.foreach_get("vertex_index", lv)
            ul.data.foreach_set("uv", np.asarray(per_vert, np.float32)[lv].ravel())
    for aname, (dom, typ, vals) in (attrs or {}).items():
        at = me.attributes.new(aname, typ, dom)
        key = "value" if typ in ("FLOAT", "INT") else "vector"
        at.data.foreach_set(key, np.asarray(vals, np.float32 if typ != "INT" else np.int32).ravel())
    for m in mats:
        me.materials.append(m)
    me.validate()
    me.update()
    return me


def obj(name, me, collection, matrix=None, props=None):
    ob = bpy.data.objects.new(name, me)
    if matrix is not None:
        ob.matrix_world = matrix
    collection.objects.link(ob)
    for k, v in (props or {}).items():
        ob[k] = v
    return ob


def recentre(verts):
    """object origin at the first vertex's xy rounded to 1 m, z = 0 (keeps chunks precise in Unreal)"""
    o = np.array([round(verts[0][0]), round(verts[0][1]), 0.0])
    return np.asarray(verts) - o, Matrix.Translation(Vector(o))


MATS = {}   # filled by the materials stage (placeholders first)


def M(key):
    if key not in MATS:
        m = bpy.data.materials.new("M_RD_" + key)
        MATS[key] = m
    return MATS[key]


# ======================================================================= asphalt: ribbons
CROSS = LAY["crossings"]
GULLY_SP = 24.0
GW, GL = 0.45, 0.70          # gully hole: across (from the kerb face), along
RIBBON_ROWS = {}             # (segment index, 'start'/'end') -> list of xy points of the end row (for junction stitching)
GULLIES = []                 # (x, y, z, yaw, al, side)
ASP_OBJS = []


def in_cross(al, s, pad=0.0):
    return any(c["al"] == al.name and c["s0"] - pad <= s <= c["s1"] + pad for c in CROSS)


def columns(al, s0, s1):
    """t columns per row: fixed count, positions follow the edges"""
    ss = np.linspace(s0, s1, 20)
    hm = 0.5 * al.a("med", ss)
    wl = al.edge("L", ss) - hm
    wr = -al.edge("R", ss) - hm
    dual = float(np.max(hm)) > 0.05
    nl = 2 * max(2, int(math.ceil((float(np.max(wl)) - 0.9) / 1.0)))
    nr = 2 * max(2, int(math.ceil((float(np.max(wr)) - 0.9) / 1.0)))

    def at(s):
        hm_ = 0.5 * float(al.a("med", s))
        eL, eR = float(al.edge("L", s)), float(al.edge("R", s))
        if not dual:
            hm_ = 0.0
        # right carriageway: eR-EXT, eR, eR+GW, uniform ..., -hm-GW, -hm  | median | hm, hm+GW, uniform..., eL-GW, eL, eL+EXT
        r_in = np.linspace(eR + GW, -hm_ - GW, nr - 1)
        l_in = np.linspace(hm_ + GW, eL - GW, nl - 1)
        cols = [eR - EXT, eR] + r_in.tolist() + [-hm_]
        if dual:
            cols += [hm_]
        cols += l_in.tolist() + [eL, eL + EXT]
        return np.array(cols)
    return at


def build_ribbon(idx, sg):
    al = AL[sg["al"]]
    s0, s1 = sg["s0"], sg["s1"]
    if s1 - s0 < 0.2:
        return
    rows = set(np.round(np.arange(s0, s1, 0.5), 4).tolist() + [s0, s1])
    gl = []
    # gullies: both edges of every carriageway, every GULLY_SP, clear of junction mouths and crossings
    if al.info.get("gullies", True):
        ph = (sum(map(ord, al.name)) % 7) * 1.7
        g = s0 + 9.0 + ph % GULLY_SP
        while g < s1 - 9.0:
            if not in_cross(al, g, 3.0):
                gl.append(g)
            g += GULLY_SP
    for g in gl:
        rows.update([round(g - GL / 2, 4), round(g + GL / 2, 4)])
    rows = np.array(sorted(r for r in rows if s0 - 1e-6 <= r <= s1 + 1e-6))
    colf = columns(al, s0, s1)
    C = np.array([colf(s) for s in rows])                      # (nr, nc)
    nr, nc = C.shape
    S = np.repeat(rows[:, None], nc, 1)
    XY = al.pt(S.ravel(), C.ravel())
    Z = H(al, S.ravel(), C.ravel())
    V = np.c_[XY, Z]
    # gully holes: the quad between columns 1-2 (right edge) and nc-3..nc-2 (left edge), plus the median-side ones
    hm = 0.5 * al.a("med", rows)
    dual = float(np.max(hm)) > 0.05
    jR = (1,)
    jL = (nc - 3,)
    jM = ()
    if dual:
        k = int(np.argmin(np.abs(C[0] - (-hm[0]))))
        jM = (k - 1, k + 1)        # quads [k-1, k] (right carriageway, at the median face) and [k+1, k+2] (left)
    hole = set()
    for g in gl:
        i0 = int(np.argmin(np.abs(rows - (g - GL / 2))))
        for j in jR + jL + jM:
            hole.add((i0, j))
        for j, side in ((1, "R"), (nc - 3, "L")):
            GULLIES.append(dict(al=al.name, s=g, side=side, face="outer"))
        if dual:
            GULLIES.append(dict(al=al.name, s=g, side="R", face="median"))
            GULLIES.append(dict(al=al.name, s=g, side="L", face="median"))
    faces = []
    for i in range(nr - 1):
        for j in range(nc - 1):
            if (i, j) in hole:
                continue
            a = i * nc + j
            faces.append((a, a + 1, a + nc + 1, a + nc))
    # attributes for the shader: carriageway-relative lane coordinate
    T = C.ravel()
    sL = S.ravel()
    hmv = 0.5 * al.a("med", sL)
    eL, eR = al.edge("L", sL), al.edge("R", sL)
    left = T >= 0
    ct = np.where(left, eL - T, T - eR)                  # distance from the outer kerb face, inward
    cw = np.where(left, eL - (hmv if dual else 0.0), -(hmv if dual else 0.0) - eR)
    lanes_l = al.info.get("lanes_l", 1)
    lanes_r = al.info.get("lanes_r", 1)
    lanes_l = lanes_l[-1][1] if isinstance(lanes_l, list) else lanes_l
    lanes_r = lanes_r[-1][1] if isinstance(lanes_r, list) else lanes_r
    nlv = np.where(left, lanes_l, lanes_r).astype(float)
    if not dual:
        cw = np.where(left, eL, -eR)
    if al.info.get("oneway"):
        ct = T - eR
        cw = eL - eR
        nlv = np.full_like(T, float(lanes_l))
    lanefx = fade(al, sL) * 0 + np.minimum(smoothstep(0, 6, sL - s0), smoothstep(0, 6, s1 - sL))
    seamd = sL if al.seam is not None else np.full_like(sL, 999.0)
    uv_st = np.c_[sL, T]
    # chunks of <= 120 m
    nchunk = max(1, int(round((s1 - s0) / 120.0)))
    cuts = [int(round(k * (nr - 1) / nchunk)) for k in range(nchunk + 1)]
    for ci in range(nchunk):
        r0, r1 = cuts[ci], cuts[ci + 1]
        vids = np.arange(r0 * nc, (r1 + 1) * nc)
        remap = {int(v): k for k, v in enumerate(vids)}
        fs = [tuple(remap[v] for v in f) for f in faces if r0 * nc <= f[0] < r1 * nc]
        vv, mat = recentre(V[vids])
        me = mesh_from(f"ME_asp_{al.name}_{idx:02d}_{ci}", vv, fs, uvs={"st": uv_st[vids]},
                       attrs={"ct": ("POINT", "FLOAT", ct[vids]), "cw": ("POINT", "FLOAT", cw[vids]),
                              "nl": ("POINT", "FLOAT", nlv[vids]), "lanefx": ("POINT", "FLOAT", lanefx[vids]),
                              "seamd": ("POINT", "FLOAT", seamd[vids])}, mats=[M("asphalt")])
        for p in me.polygons:
            p.use_smooth = True
        ob = obj(f"RD_asp_{al.name}_{idx:02d}_{ci}", me, C_ASP, mat)
        ASP_OBJS.append(ob)
    RIBBON_ROWS[(idx, "start")] = V[:nc]
    RIBBON_ROWS[(idx, "end")] = V[(nr - 1) * nc:]


for idx, sg in enumerate(LAY["segments"]):
    build_ribbon(idx, sg)
log("ribbons", len(ASP_OBJS), "gullies", len(GULLIES))


# ======================================================================= asphalt: junction patches
def jz(j, xy):
    """junction surface: inverse-square-distance blend of the arms' mouth rows"""
    xy = np.asarray(xy, float).reshape(-1, 2)
    num = np.zeros(len(xy))
    den = np.zeros(len(xy))
    for a in j["arms"]:
        al = AL[a["al"]]
        sm = a["sJ"] + a["d"] * a["mouth"]
        p, tng, n = al.frame(sm)
        tr = float(al.edge("R" if a["d"] > 0 else "L", sm))
        tl = float(al.edge("L" if a["d"] > 0 else "R", sm))
        t = (xy - p) @ n
        tq = np.clip(t, min(tl, tr) - EXT, max(tl, tr) + EXT)
        zt = H(al, np.full(len(xy), sm), tq, clamp=False)
        # distance to the mouth segment
        q = p + tq[:, None] * n
        d2 = np.sum((xy - q) ** 2, axis=1)
        w = 1.0 / (d2 + 1e-6) ** 1.5
        num += w * zt
        den += w
    z = num / den
    ter = terrain_v(xy)
    return np.where(ter + 0.008 > z, ter + 0.010, z)


def build_junction(j):
    poly = np.array(j["poly"])
    # stitch the arms' end rows into the mouth edges
    rows = []
    for idx, sg in enumerate(LAY["segments"]):
        if sg["j0"] == j["name"] and (idx, "start") in RIBBON_ROWS:
            rows.append(RIBBON_ROWS[(idx, "start")])
        if sg["j1"] == j["name"] and (idx, "end") in RIBBON_ROWS:
            rows.append(RIBBON_ROWS[(idx, "end")])
    pts = [tuple(p) for p in poly]
    zfix = {}
    bnd = []
    for k in range(len(pts)):
        a, b = np.array(pts[k]), np.array(pts[(k + 1) % len(pts)])
        bnd.append(a)
        for r in rows:
            ra, rb = r[0, :2], r[-1, :2]
            for rr in (r, r[::-1]):
                if np.linalg.norm(rr[0, :2] - a) < 0.02 and np.linalg.norm(rr[-1, :2] - b) < 0.02:
                    for v in rr[1:-1]:
                        bnd.append(v[:2])
                    for v in rr:
                        zfix[(round(v[0], 3), round(v[1], 3))] = v[2]
    bnd = np.array(bnd)
    nb = len(bnd)
    # interior grid points (0.8 m) clear of the boundary
    x0, y0 = bnd.min(0)
    x1, y1 = bnd.max(0)
    gx, gy = np.meshgrid(np.arange(x0 + 0.4, x1, 0.8), np.arange(y0 + 0.4, y1, 0.8))
    g = np.c_[gx.ravel(), gy.ravel()]
    from_geom = _G.point_in_poly(g, bnd)
    g = g[from_geom]
    if len(g):
        dmin = np.array([np.min(np.sum((bnd - q) ** 2, axis=1)) for q in g])
        g = g[dmin > 0.3 ** 2]
    allp = np.r_[bnd, g]
    edges = [(k, (k + 1) % nb) for k in range(nb)]
    out = delaunay_2d_cdt([Vector((float(x), float(y))) for x, y in allp], edges, [list(range(nb))], 1, 1e-5)
    vco, _, ofaces = out[0], out[1], out[2]
    xy = np.array([(v.x, v.y) for v in vco])
    z = jz(j, xy)
    for k, (x, y) in enumerate(xy):
        key = (round(x, 3), round(y, 3))
        if key in zfix:
            z[k] = zfix[key]
    V = np.c_[xy, z]
    vv, mat = recentre(V)
    n = len(V)
    me = mesh_from(f"ME_asp_{j['name']}", vv, [list(f) for f in ofaces], uvs={"st": xy},
                   attrs={"ct": ("POINT", "FLOAT", np.full(n, 5.0)), "cw": ("POINT", "FLOAT", np.full(n, 10.0)),
                          "nl": ("POINT", "FLOAT", np.full(n, 3.0)), "lanefx": ("POINT", "FLOAT", np.zeros(n)),
                          "seamd": ("POINT", "FLOAT", np.full(n, 999.0))}, mats=[M("asphalt")])
    for p in me.polygons:
        p.use_smooth = True
    ob = obj(f"RD_asp_{j['name']}", me, C_ASP, mat)
    ASP_OBJS.append(ob)
    return ob


spec = importlib.util.spec_from_file_location("geom03", os.path.join(HERE, "03_roads_geom.py"))
_G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(_G)
for j in LAY["junctions"]:
    build_junction(j)
log("junction patches", len(LAY["junctions"]))

# asphalt BVH (world) for placing kerbs, markings, gullies on the built surface
_av, _at = [], []
_off = 0
for ob in ASP_OBJS:
    me = ob.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) + np.array(ob.matrix_world.translation)
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    _av.append(co)
    _at.append(tri.reshape(-1, 3) + _off)
    _off += len(co)
ABVH = BVHTree.FromPolygons(np.concatenate(_av).tolist(), np.concatenate(_at).tolist())
# bridge asphalt too (stop lines on the bridge approaches)
for ob in bridge_asphalt:
    me = ob.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(ob.matrix_basis)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    _av.append(co)
    _at.append(tri.reshape(-1, 3) + _off)
    _off += len(co)
ABVH2 = BVHTree.FromPolygons(np.concatenate(_av).tolist(), np.concatenate(_at).tolist())
del _av, _at


def road_z(xy, bridge=False):
    xy = np.asarray(xy, float).reshape(-1, 2)
    b = ABVH2 if bridge else ABVH
    out = np.empty(len(xy))
    for k, (x, y) in enumerate(xy):
        h = b.ray_cast(Vector((x, y, 100.0)), Vector((0, 0, -1)))
        out[k] = h[0].z if h[0] is not None else float("nan")
    return out


log("asphalt BVH built")


# ======================================================================= kerb modules (precast units) and instancing
KERB_W = 0.30          # top width
KERB_DEPTH = 0.30      # below the road surface
REVEAL = {"outer": 0.18, "median": 0.20}
DROP_H = 0.022         # dropped kerb at crossings
JOINT = 0.003


def kerb_profile(h):
    """(y, z) closed profile, road face at y = 0 (road side +y), body toward -y"""
    return [(0.0, -KERB_DEPTH), (0.0, 0.0), (-0.018, max(h - 0.028, 0.004)), (-0.026, max(h - 0.010, 0.010)),
            (-0.042, h), (-KERB_W + 0.012, h), (-KERB_W, h - 0.012), (-KERB_W, -KERB_DEPTH)]


def kerb_module(name, length, h0, h1, mat):
    bm = bmesh.new()
    p0, p1 = kerb_profile(h0), kerb_profile(h1)
    n = len(p0)
    rings = []
    for x, prof in zip((JOINT, length - JOINT), (p0, p1)):
        rings.append([bm.verts.new((x, y, z)) for y, z in prof])
    for k in range(n):
        k2 = (k + 1) % n
        bm.faces.new((rings[0][k], rings[0][k2], rings[1][k2], rings[1][k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        nrm = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(nrm.x) > 0.7:
                lp[uvl].uv = (co.y, co.z)
            elif abs(nrm.z) > 0.7:
                lp[uvl].uv = (co.x, co.y)
            else:
                lp[uvl].uv = (co.x, co.z + co.y)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    return obj(name, me, C_MOD)


KERB_STYLES = {"bw": ("kerb_black", "kerb_white"), "plain": ("kerb_plain", "kerb_plain"),
               "granite": ("kerb_granite", "kerb_granite")}
KMOD = {}


def kmod(style, paint, shape, length, kind):
    key = (style, paint, shape, length, kind)
    if key not in KMOD:
        h = REVEAL[kind]
        h0, h1 = {"full": (h, h), "drop": (DROP_H, DROP_H), "ramp": (h, DROP_H)}[shape]
        mat = M(KERB_STYLES[style][paint])
        KMOD[key] = kerb_module(f"MOD_kerb_{style}{paint}_{shape}_{kind}_{int(length * 100)}", length, h0, h1, mat)
    return KMOD[key]


INST = {}    # module object name -> list of (loc, rot_euler, scale)


def add_inst(mod_ob, loc, rot, scl):
    INST.setdefault(mod_ob.name, []).append((tuple(float(v) for v in loc), tuple(float(v) for v in rot),
                                             tuple(float(v) for v in scl)))


def gn_instancer(mod_ob):
    """geometry nodes: instance mod_ob on every point, rotation / scale from the point attributes 'rot' / 'scl'"""
    ng = bpy.data.node_groups.new("GN_RD_" + mod_ob.name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N_ = ng.nodes
    gi = N_.new("NodeGroupInput")
    go = N_.new("NodeGroupOutput")
    oi = N_.new("GeometryNodeObjectInfo")
    oi.transform_space = "ORIGINAL"
    oi.inputs["As Instance"].default_value = True
    iop = N_.new("GeometryNodeInstanceOnPoints")
    rot = N_.new("GeometryNodeInputNamedAttribute")
    rot.data_type = "FLOAT_VECTOR"
    rot.inputs["Name"].default_value = "rot"
    scl = N_.new("GeometryNodeInputNamedAttribute")
    scl.data_type = "FLOAT_VECTOR"
    scl.inputs["Name"].default_value = "scl"
    oi.inputs["Object"].default_value = mod_ob
    ng.links.new(gi.outputs["Geometry"], iop.inputs["Points"])
    ng.links.new(oi.outputs["Geometry"], iop.inputs["Instance"])
    ng.links.new(rot.outputs["Attribute"], iop.inputs["Rotation"])
    ng.links.new(scl.outputs["Attribute"], iop.inputs["Scale"])
    ng.links.new(iop.outputs["Instances"], go.inputs["Geometry"])
    return ng


GN = {}
INSTANCE_JSON = {}


def emit_instances(collection, prefix):
    """one point-cloud object per module and 350 m tile, instanced by geometry nodes; transforms also kept for JSON"""
    for mname, lst in INST.items():
        mod_ob = bpy.data.objects[mname]
        if mname not in GN:
            GN[mname] = gn_instancer(mod_ob)
        groups = {}
        for loc, rot, scl in lst:
            groups.setdefault((int(loc[0] // TILE), int(loc[1] // TILE)), []).append((loc, rot, scl))
        for (ti, tj), g in groups.items():
            locs = np.array([x[0] for x in g])
            o = np.array([round(locs[0][0]), round(locs[0][1]), 0.0])
            me = bpy.data.meshes.new(f"PC_{mname}_{ti}{tj}")
            me.from_pydata((locs - o).tolist(), [], [])
            a = me.attributes.new("rot", "FLOAT_VECTOR", "POINT")
            a.data.foreach_set("vector", np.array([x[1] for x in g], np.float32).ravel())
            a = me.attributes.new("scl", "FLOAT_VECTOR", "POINT")
            a.data.foreach_set("vector", np.array([x[2] for x in g], np.float32).ravel())
            ob = obj(f"{prefix}_{mname[4:]}_{ti}{tj}", me, collection, Matrix.Translation(Vector(o)))
            md = ob.modifiers.new("instances", "NODES")
            md.node_group = GN[mname]
        INSTANCE_JSON.setdefault(mname, []).extend(
            [[[round(v, 4) for v in l], [round(v, 5) for v in r], [round(v, 4) for v in s]] for l, r, s in lst])
    INST.clear()


def run_arrays(r):
    P = np.array(r["P"])
    u = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    return P, u


def curvature_radius(P):
    if len(P) < 3:
        return np.full(len(P), 1e6)
    a, b, c = P[:-2], P[1:-1], P[2:]
    ab = np.linalg.norm(b - a, axis=1)
    bc = np.linalg.norm(c - b, axis=1)
    ca = np.linalg.norm(a - c, axis=1)
    cr = np.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0])
    with np.errstate(divide="ignore", invalid="ignore"):
        R = ab * bc * ca / (2 * cr)
    R = np.where(np.isfinite(R), R, 1e6)
    # robust: smooth the radius over ~1 m
    R = np.minimum(R, 1e6)
    return np.r_[R[0], R, R[-1]]


def interp_run(P, u, q):
    return np.c_[np.interp(q, u, P[:, 0]), np.interp(q, u, P[:, 1])]


def kerb_zones(u, drop):
    Lr = float(u[-1])
    dz = drop < 0.5
    shapes = []
    if dz.any():
        idx = np.nonzero(dz)[0]
        for gidx in np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1):
            ua, ub = float(u[gidx[0]]), float(u[gidx[-1]])
            if ua > 0.05:
                shapes.append((max(ua - 1.0, 0.0), ua, "ramp", +1))
            shapes.append((ua, ub, "drop", 0))
            if ub < Lr - 0.05:
                shapes.append((ub, min(ub + 1.0, Lr), "ramp", -1))
    cur = 0.0
    seq = []
    for a, b, sh, d in sorted(shapes):
        if a > cur + 0.05:
            seq.append((cur, a, "full", 0))
        if b > max(a, cur) + 0.05:
            seq.append((max(a, cur), b, sh, d))
        cur = max(cur, b)
    if cur < Lr - 0.05:
        seq.append((cur, Lr, "full", 0))
    return seq


def place_kerbs(r):
    P, u = run_arrays(r)
    Lr = float(u[-1])
    if Lr < 0.3:
        return
    kind = "median" if (r.get("median") or r.get("island")) else "outer"
    styles = r["kerb"]
    rng = np.random.default_rng(int(abs(P[0][0] * 1000 + P[0][1] * 7)) % (2 ** 31))
    drop = np.array(r["drop"])
    Rc = curvature_radius(P)
    blk = 0
    for a, b, sh, d in kerb_zones(u, drop):
        uu = np.linspace(a, b, max(2, int((b - a) / 0.25) + 1))
        rc = np.interp(uu, u, Rc)
        cls = np.where(rc < 30.0, 0.5, 1.0)
        bounds = [a] + [float(0.5 * (uu[k] + uu[k + 1])) for k in range(len(uu) - 1) if cls[k] != cls[k + 1]] + [b]
        merged = [bounds[0]]
        for x in bounds[1:]:
            if x - merged[-1] < 0.6 and x != bounds[-1]:
                continue
            merged.append(x)
        if merged[-1] != b:
            merged[-1] = b
        for z0, z1 in zip(merged[:-1], merged[1:]):
            L0 = 0.5 if float(np.interp(0.5 * (z0 + z1), uu, cls)) < 0.75 else 1.0
            if sh == "ramp":
                L0, n = 1.0, 1
            else:
                n = max(1, int(round((z1 - z0) / L0)))
            edges = np.linspace(z0, z1, n + 1)
            pts = interp_run(P, u, edges)
            zs = road_z(pts, bridge=True)
            zs = np.where(np.isnan(zs), terrain_v(pts) + 0.012, zs)
            for k in range(n):
                p0, p1 = pts[k], pts[k + 1]
                um = 0.5 * (edges[k] + edges[k + 1])
                st = styles[min(int(np.searchsorted(u, um)), len(styles) - 1)] or "plain"
                paint = blk % 2 if st == "bw" else 0
                blk += 1
                dxy = p1 - p0
                ln = float(np.hypot(*dxy))
                if ln < 0.05:
                    continue
                yaw = math.atan2(dxy[1], dxy[0])
                pitch = math.atan2(zs[k + 1] - zs[k], ln)
                mod = kmod(st, paint, sh, L0, kind)
                sx = math.hypot(ln, zs[k + 1] - zs[k]) / L0
                jz, jy, jr = rng.normal(0, 0.0025), rng.normal(0, 0.0025), rng.normal(0, 0.003)
                nrm = np.array([-dxy[1], dxy[0]]) / ln
                if sh == "ramp" and d < 0:      # rising ramp: the same unit mirrored, placed from the far end
                    q = p1 + nrm * jy
                    add_inst(mod, (q[0], q[1], zs[k + 1] + jz), (jr * 0.3, -pitch, yaw + jr), (-sx, 1.0, 1.0))
                else:
                    q = p0 + nrm * jy
                    add_inst(mod, (q[0], q[1], zs[k] + jz), (jr * 0.3, -pitch, yaw + jr), (sx, 1.0, 1.0))


RUNS = LAY["runs"]
for r in RUNS:
    place_kerbs(r)
emit_instances(C_KRB, "RD_kerbs")
log("kerbs placed:", sum(len(v) for v in INSTANCE_JSON.values()), "units,", len(KMOD), "modules")


# ======================================================================= covers (modules)
def cover_square():
    bm = bmesh.new()

    def box(x0, x1, y0, y1, z0, z1, mi):
        vs = [bm.verts.new(q) for q in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
        for qd in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            f = bm.faces.new([vs[i] for i in qd])
            f.material_index = mi
    box(-0.36, 0.36, -0.36, 0.36, -0.06, 0.0, 0)       # concrete frame
    box(-0.30, 0.30, -0.30, 0.30, -0.05, 0.004, 1)     # RCC cover slab
    box(-0.06, 0.06, -0.012, 0.012, 0.004, 0.012, 2)   # lifting bar
    bm.normal_update()
    me = bpy.data.meshes.new("MOD_cover_sq")
    bm.to_mesh(me)
    bm.free()
    for k in ("edging", "cover_conc", "iron"):
        me.materials.append(M(k))
    me.uv_layers.new(name="UVMap")
    return obj("MOD_cover_sq", me, C_MOD)


def cover_round():
    bm = bmesh.new()
    seg = 32
    for r0, z0, z1, mi in ((0.42, -0.08, 0.002, 0), (0.30, -0.05, 0.007, 1)):
        ring0 = [bm.verts.new((r0 * math.cos(2 * math.pi * i / seg), r0 * math.sin(2 * math.pi * i / seg), z0)) for i in range(seg)]
        ring1 = [bm.verts.new((r0 * math.cos(2 * math.pi * i / seg), r0 * math.sin(2 * math.pi * i / seg), z1)) for i in range(seg)]
        for i in range(seg):
            f = bm.faces.new((ring0[i], ring0[(i + 1) % seg], ring1[(i + 1) % seg], ring1[i]))
            f.material_index = mi
        f = bm.faces.new(ring1)
        f.material_index = mi
        f = bm.faces.new(ring0[::-1])
        f.material_index = mi
    bm.normal_update()
    me = bpy.data.meshes.new("MOD_cover_round")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M("edging"))
    me.materials.append(M("iron_cover"))
    me.uv_layers.new(name="UVMap")
    return obj("MOD_cover_round", me, C_MOD)


MOD_COVER_SQ = cover_square()
MOD_COVER_RD = cover_round()

# ======================================================================= footpaths (per kerb run)
FP_BACK = 0.10      # back edging width
FP_FALL = 0.02      # crossfall toward the kerb


def build_footpath(ri, r):
    if r.get("median"):
        return
    P, u = run_arrays(r)
    fp = np.array(r["fp"])
    if float(np.max(fp)) < KERB_W + 0.2 or len(P) < 2:
        return
    drop = np.array(r["drop"])
    T = np.gradient(P, axis=0)
    T /= np.maximum(np.linalg.norm(T, axis=1)[:, None], 1e-9)
    nb = np.c_[T[:, 1], -T[:, 0]]                                 # toward the block (right of the run)
    ze = road_z(P, bridge=True)
    ze = np.where(np.isnan(ze), terrain_v(P) + 0.012, ze)
    kind = "outer"
    h = REVEAL[kind]
    ktop = ze + DROP_H + (h - DROP_H) * drop
    full = ze + h
    wmax = float(np.max(fp))
    ncol = max(2, int(math.ceil((wmax - KERB_W) / 0.5)))
    # columns: v = distance from the kerb face; front at KERB_W (under the kerb back edge by 1 cm), back at fp - FP_BACK
    V, UVv, cols = [], [], []
    for k in range(len(P)):
        w = max(fp[k], KERB_W + 0.15)
        vs = np.r_[KERB_W - 0.01, np.linspace(KERB_W, w - FP_BACK, ncol)[1:], w - FP_BACK, w, w]
        cols.append(vs)
    cols = np.array(cols)                                        # (n, ncol+3)
    n, m = cols.shape
    XY = P[:, None, :] + nb[:, None, :] * cols[:, :, None]
    # heights: front = kerb top (follows drops), back = full kerb height + crossfall; never under the terrain
    w_ = np.maximum(fp, KERB_W + 0.15)
    zb = full + FP_FALL * (w_ - KERB_W)
    # bridge seams: element 2 tapers its footpaths flush at the ramp ends, so the whole footpath starts flush and rises
    # (over 4 m) only after the dropped crossing zone
    fseam = np.ones(len(P))
    for end in (0, -1):
        d = P[end] - C0
        sb, tb = float(d @ UB), float(d @ NB)
        if abs(abs(sb) - LB) < 0.15 and abs(tb) < 22.0:
            uu = u if end == 0 else (u[-1] - u)
            low = drop < 0.5
            ls = float(np.max(uu[low])) if low.any() and float(np.min(uu[low])) < 0.5 else 0.0
            ls = min(ls, 8.0)
            fseam = np.minimum(fseam, smoothstep(ls, ls + 4.0, uu))
    zb = ze + DROP_H + (zb - ze - DROP_H) * fseam
    ter_back = terrain_v(XY[:, -2, :])
    zb = np.maximum(zb, ter_back + 0.03)
    Z = np.empty((n, m))
    for j in range(m - 3):
        f = (cols[:, j] - KERB_W) / np.maximum(w_ - FP_BACK - KERB_W, 1e-3)
        f = np.clip(f, 0, 1)
        Z[:, j] = ktop - 0.004 + f * (zb - (ktop - 0.004))
    Z[:, 0] = ktop - 0.004
    Z[:, m - 3] = zb                     # edging front (footpath back)
    Z[:, m - 2] = zb + 0.02              # edging top (2 cm proud)
    Z[:, m - 1] = np.maximum(np.minimum(ter_back, zb) - 0.30, zb - 0.65)   # skirt into the ground (short on bridges)
    # mid ground check across the footpath
    ter_mid = terrain_v(XY[:, (m - 3) // 2, :])
    lift = np.maximum(0.0, ter_mid + 0.02 - Z[:, (m - 3) // 2])
    if float(np.max(lift)) > 0:
        Z[:, 1:m - 3] += lift[:, None]
    # front skirt (inside the kerb) : extra column under the front edge
    verts = np.c_[XY.reshape(-1, 2), Z.ravel()]
    # tile coordinates: u along the kerb face, v across
    uvv = np.c_[np.repeat(u, m), cols.ravel()]
    edging = np.zeros((n, m))
    edging[:, m - 3:] = 1.0
    faces = []
    for i in range(n - 1):
        for j in range(m - 1):
            a = i * m + j
            faces.append((a, a + m, a + m + 1, a + 1))
    # front skirt down into the kerb body
    fs_v = np.c_[XY[:, 0, :], Z[:, 0] - 0.20]
    base = len(verts)
    verts = np.r_[verts, fs_v]
    uvv = np.r_[uvv, np.c_[u, np.full(n, KERB_W - 0.2)]]
    edging = np.r_[edging.ravel(), np.zeros(n)]
    for i in range(n - 1):
        faces.append((base + i, base + i + 1, (i + 1) * m, i * m))
    fpt = r["fptype"]
    nch = max(1, int(round(u[-1] / 100.0)))
    cuts = sorted(set([int(round(k * (n - 1) / nch)) for k in range(nch + 1)] +
                      [k for k in range(1, n) if fpt[k] != fpt[k - 1]]))
    cuts = [c for i_, c in enumerate(cuts) if i_ == 0 or c - cuts[i_ - 1] > 4 or c == n - 1]
    nch = len(cuts) - 1
    # inspection covers in the footpath (storm-drain chambers), every ~27 m, clear of drops
    if r.get("closed") is not None:
        uc = 11.0 + (ri % 5) * 3.1
        while uc < u[-1] - 4.0:
            k = int(np.searchsorted(u, uc))
            if k < n and drop[k] > 0.99 and fp[k] >= 1.4:
                jm = max(1, (m - 3) // 2)
                cxy = XY[k, jm]
                tng = T[k]
                add_inst(MOD_COVER_SQ, (cxy[0], cxy[1], Z[k, jm] + 0.003), (0.0, 0.0, math.atan2(tng[1], tng[0])), (1, 1, 1))
            uc += 27.0
    for ci in range(nch):
        r0, r1 = cuts[ci], cuts[ci + 1]
        keepv = set(range(r0 * m, (r1 + 1) * m)) | set(range(base + r0, base + r1 + 1))
        fsel = [f for f in faces if all(v in keepv for v in f)]
        vids = sorted(keepv)
        remap = {v: k for k, v in enumerate(vids)}
        vv, mat = recentre(verts[vids])
        typ = max(set(fpt[r0:r1 + 1]), key=list(fpt[r0:r1 + 1]).count)
        me = mesh_from(f"ME_fp_{ri:03d}_{ci}", vv, [[remap[v] for v in f] for f in fsel], uvs={"fp": uvv[vids]},
                       attrs={"edging": ("POINT", "FLOAT", edging[vids])}, mats=[M("fp_" + typ), M("edging")])
        # material 1 on the edging faces
        ed = edging[vids]
        mi = np.array([1 if np.mean([ed[remap[v]] for v in f]) > 0.99 else 0 for f in fsel], np.int32)
        me.polygons.foreach_set("material_index", mi)
        obj(f"RD_fp_{ri:03d}_{ci}", me, C_FTP, mat)


for ri, r in enumerate(RUNS):
    build_footpath(ri, r)
log("footpaths", len(C_FTP.objects))


# ======================================================================= medians (soil + grass infill inside the median kerbs)
def build_median(mi_, m):
    """ribbon along the alignment between the median kerbs + bullnose caps; soil 3.5 cm below the kerb top, mounded"""
    al = AL[m["al"]]
    s0, s1 = m["s0"], m["s1"]
    rows = np.unique(np.r_[np.arange(s0, s1, 0.5), s1])
    hm = 0.5 * al.a("med", rows)
    win = np.maximum(hm - (KERB_W - 0.02), 0.05)
    nc = max(2, int(math.ceil(2 * float(np.max(win)) / 0.5)))
    if nc % 2:
        nc += 1
    fr = np.linspace(-1, 1, nc + 1)
    S = np.repeat(rows[:, None], nc + 1, 1)
    Tt = win[:, None] * fr[None, :]
    ze_r = H(al, rows, -hm)
    ze_l = H(al, rows, hm)
    zt = 0.5 * (ze_r + ze_l) + REVEAL["median"] - 0.035
    Z = zt[:, None] + (1 - fr[None, :] ** 2) * np.minimum(win, 1.0)[:, None] * 0.05
    XY = al.pt(S.ravel(), Tt.ravel())
    V = [tuple(v) for v in np.c_[XY, Z.ravel()]]
    nr = len(rows)
    faces = []
    for i in range(nr - 1):
        for j in range(nc):
            a = i * (nc + 1) + j
            faces.append((a, a + 1, a + nc + 2, a + nc + 1))
    for which, end in ((0, m["end0"]), (1, m["end1"])):
        if end != "nose":
            continue
        ir = 0 if which == 0 else nr - 1
        sgn = -1.0 if which == 0 else 1.0
        p, tng, nrm = al.frame(rows[ir])
        r = float(win[ir])
        rowids = [ir * (nc + 1) + j for j in range(nc + 1)]          # right (t<0) -> left (t>0)
        ang = np.linspace(0, math.pi, max(8, int(math.pi * r / 0.3)))[1:-1]
        # arc from the left end around the nose back to the right end
        arc = p[None] + r * (np.cos(ang)[:, None] * nrm[None] + sgn * np.sin(ang)[:, None] * tng[None])
        if which == 0:
            arc = p[None] + r * (np.cos(ang)[:, None] * nrm[None] - np.sin(ang)[:, None] * tng[None])
        base = len(V)
        za = zt[ir] + 0.0
        for q in arc:
            d = float(np.linalg.norm(q - p))
            V.append((q[0], q[1], za))
        ring = rowids + list(range(base, base + len(arc)))
        ring_xy = np.array([V[k][:2] for k in ring])
        out = delaunay_2d_cdt([Vector((float(x), float(y))) for x, y in ring_xy],
                              [(k, (k + 1) % len(ring)) for k in range(len(ring))], [list(range(len(ring)))], 1, 1e-7)
        if len(out[0]) != len(ring):
            continue
        # map output verts back to ring indices by position
        idx_map = []
        for v in out[0]:
            d = np.sum((ring_xy - np.array([v.x, v.y])) ** 2, axis=1)
            idx_map.append(ring[int(np.argmin(d))])
        for f in out[2]:
            faces.append(tuple(idx_map[k] for k in f))
    VV = np.array(V)
    vv, mat = recentre(VV)
    me = mesh_from(f"ME_med_{mi_:03d}", vv, faces, uvs={"w": VV[:, :2]}, mats=[M("median")])
    for p_ in me.polygons:
        p_.use_smooth = True
    obj(f"RD_median_{m['al']}_{mi_:03d}", me, C_MED, mat)


for mi_, m in enumerate(LAY["medians"]):
    build_median(mi_, m)
log("medians", len(LAY["medians"]))


# ======================================================================= traffic islands (soil + grass infill)
def build_island(ii, r):
    loop = np.array(r["P"])[:-1]
    n = len(loop)
    T = np.roll(loop, -1, 0) - np.roll(loop, 1, 0)
    T /= np.maximum(np.linalg.norm(T, axis=1)[:, None], 1e-9)
    nb = np.c_[T[:, 1], -T[:, 0]]
    inner = loop + nb * (KERB_W - 0.02)
    keep = np.r_[True, np.linalg.norm(np.diff(inner, axis=0), axis=1) > 0.05]
    inner, loop2 = inner[keep], loop[keep]
    n = len(inner)
    ze = road_z(loop2, bridge=True)
    ze = np.where(np.isnan(ze), terrain_v(loop2) + 0.012, ze)
    ztop = ze + REVEAL["median"] - 0.035
    x0, y0 = inner.min(0)
    x1, y1 = inner.max(0)
    gx, gy = np.meshgrid(np.arange(x0 + 0.4, x1, 0.8), np.arange(y0 + 0.4, y1, 0.8))
    g = np.c_[gx.ravel(), gy.ravel()]
    g = g[_G.point_in_poly(g, inner)] if len(g) else g
    if len(g):
        dmin = np.array([np.min(np.sum((inner - q) ** 2, axis=1)) for q in g])
        g = g[dmin > 0.3 ** 2]
    allp = np.r_[inner, g] if len(g) else inner
    out = delaunay_2d_cdt([Vector((float(x), float(y))) for x, y in allp],
                          [(k, (k + 1) % n) for k in range(n)], [list(range(n))], 1, 1e-6)
    xy = np.array([(v.x, v.y) for v in out[0]])
    z = np.empty(len(xy))
    for k, q in enumerate(xy):
        d2 = np.sum((loop2 - q) ** 2, axis=1)
        i = int(np.argmin(d2))
        z[k] = ztop[i] + min(math.sqrt(d2[i]) - KERB_W, 2.0) * 0.03
    vv, mat = recentre(np.c_[xy, z])
    me = mesh_from(f"ME_island_{ii:02d}", vv, [list(f) for f in out[2]], uvs={"w": xy}, mats=[M("median")])
    for p_ in me.polygons:
        p_.use_smooth = True
    obj(f"RD_island_{ii:02d}", me, C_MED, mat)


for ii, r in enumerate([r for r in RUNS if r.get("island")]):
    build_island(ii, r)


# ======================================================================= small road bridges (Buckingham Canal crossings)
C_BRG = coll("RD_Bridges")
BRIDGES = []


def find_bridges(al):
    ss = np.arange(0.0, al.L, 0.5)
    gaps = []
    zc_s, zc = ZC[al.name]
    for s_ in ss:
        tt = np.linspace(al.edge("R", s_) + 0.5, al.edge("L", s_) - 0.5, 9)
        ter = terrain_v(al.pt(np.full(len(tt), s_), tt))
        gaps.append(float(np.interp(s_, zc_s, zc) - np.nanmin(ter)))
    gaps = np.array(gaps)
    on = gaps > 1.2
    rngs = []
    k = 0
    while k < len(ss):
        if on[k]:
            k0 = k
            while k < len(ss) and on[k]:
                k += 1
            rngs.append([float(ss[k0]) - 2.5, float(ss[k - 1]) + 2.5])
        k += 1
    merged = []
    for a_, b_ in rngs:
        if merged and a_ - merged[-1][1] < 4.0:
            merged[-1][1] = b_
        else:
            merged.append([a_, b_])
    return [(max(a_, 0.0), min(b_, al.L)) for a_, b_ in merged if b_ - a_ > 6.0]


DECK_DROP = 0.30   # deck top under the road: 0.05 left the deck ends above the lower junction asphalt (white band in Unreal)


def build_bridge(al, s0, s1, idx):
    """RCC slab deck under the whole road width, painted parapets on both sides, fascia and soffit"""
    ss = np.r_[np.arange(s0, s1, 0.5), s1]
    rings = []
    for s_ in ss:
        eL, eR = float(al.edge("L", s_)), float(al.edge("R", s_))
        fL, fR = float(al.a("fpl", s_)), float(al.a("fpr", s_))
        zr = float(np.ravel(H(al, s_, 0.0, clamp=False))[0])
        zeL = float(np.ravel(H(al, s_, eL, clamp=False))[0])
        zeR = float(np.ravel(H(al, s_, eR, clamp=False))[0])
        ftL = zeL + REVEAL["outer"] + FP_FALL * fL
        ftR = zeR + REVEAL["outer"] + FP_FALL * fR
        tLi, tLo = eL + fL - 0.06, eL + fL + 0.24
        tRi, tRo = eR - fR + 0.06, eR - fR - 0.24
        prof = [(tLo, ftL - 0.95), (tLo, ftL + 0.92), (tLo - 0.03, ftL + 0.95), (tLi + 0.03, ftL + 0.95), (tLi, ftL + 0.92),
                (tLi, ftL - 0.01), (eL, zeL - DECK_DROP), (0.0, zr - DECK_DROP), (eR, zeR - DECK_DROP), (tRi, ftR - 0.01),
                (tRi, ftR + 0.92), (tRi - 0.03, ftR + 0.95), (tRo + 0.03, ftR + 0.95), (tRo, ftR + 0.92), (tRo, ftR - 0.95)]
        rings.append([(float(x), float(y), float(z)) for (x, y), z in zip(al.pt(np.full(len(prof), s_), np.array([q[0] for q in prof])),
                                                                         [q[1] for q in prof])])
    bm = bmesh.new()
    vr = [[bm.verts.new(v) for v in r] for r in rings]
    nP = len(rings[0])
    for i in range(len(vr) - 1):
        for j in range(nP):
            j2 = (j + 1) % nP
            bm.faces.new((vr[i][j], vr[i][j2], vr[i + 1][j2], vr[i + 1][j]))
    bm.faces.new(vr[0][::-1])
    bm.faces.new(vr[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        c = f.calc_center_median()
        f.material_index = 0
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        nn = f.normal
        for lp in f.loops:
            co = lp.vert.co
            lp[uvl].uv = (co.x + co.y, co.z) if abs(nn.z) < 0.7 else (co.x, co.y)
    me = bpy.data.meshes.new(f"ME_bridge_{al.name}_{idx}")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M("parapet"))
    v = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", v)
    o = Vector((round(v[0]), round(v[1]), 0.0))
    me.transform(Matrix.Translation(-o))
    ob = obj(f"RD_bridge_{al.name}_{idx}", me, C_BRG, Matrix.Translation(o))
    BRIDGES.append(dict(al=al.name, s0=round(s0, 2), s1=round(s1, 2)))
    return ob


for al in AL.values():
    for k_, (a_, b_) in enumerate(find_bridges(al)):
        build_bridge(al, a_, b_, k_)
REPORT["canal_bridges"] = BRIDGES
log("bridges", BRIDGES)


# ======================================================================= minor roads (OSM service / residential lanes inside compounds)
# Tier B: plain asphalt lanes (service 3.6 m, residential 5.0 m) without kerbs or markings, every way inside the slice that is
# not part of the designed network.  All lane pieces of a 350 m tile are merged into ONE surface (constrained Delaunay union),
# so their own junctions never overlap; they stop at the back of the designed footpaths (driveway-style connection).
USED_OSM = {"RS-994918870-000", "RS-1188579664-001", "RS-1188579664-002", "RS-1089831767-000", "RS-240340248-000",
            "RS-1319814285-000", "RS-1319814285-001"}
_osm = json.load(open(os.path.join(ART, "data", "01_ground", "roads_ref.json")))["roads"]
MW_ = {"service": 3.6, "residential": 5.0, "track": 3.0}
# footprint of the designed roads (centreline samples + half width incl. footpaths)
_fp_pts, _fp_r = [], []
for al in AL.values():
    ss = np.arange(0.0, al.L, 2.0)
    _fp_pts.append(al.pt(ss, 0.0))
    _fp_r.append(np.maximum(al.edge("L", ss) + al.a("fpl", ss), -al.edge("R", ss) + al.a("fpr", ss)) + 0.6)
_fp_pts = np.concatenate(_fp_pts)
_fp_r = np.concatenate(_fp_r)


def designed_clear(P, hw):
    d = np.sqrt(((P[:, None, :] - _fp_pts[None, :, :]) ** 2).sum(-1))
    return np.all(d > (_fp_r[None, :] + hw), axis=1)


pieces_by_tile = {}
nminor = 0
for r in _osm:
    if r["highway"] not in MW_ or r["id"] in USED_OSM or r.get("bridge"):
        continue
    P = _G.resample(np.array(r["pts"]), 1.0)
    inside = (P[:, 0] > 0.5) & (P[:, 0] < 1399.5) & (P[:, 1] > 0.5) & (P[:, 1] < 1399.5)
    hw = MW_[r["highway"]] / 2
    ok = inside.copy()
    for k0 in range(0, len(P), 400):
        ok[k0:k0 + 400] &= designed_clear(P[k0:k0 + 400], hw)
    # runs of kept points
    idx = np.nonzero(ok)[0]
    if len(idx) < 3:
        continue
    for g in np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1):
        if len(g) < 4:
            continue
        Q = P[g]
        nminor += 1
        T = np.gradient(Q, axis=0)
        T /= np.maximum(np.linalg.norm(T, axis=1)[:, None], 1e-9)
        Nn = np.c_[-T[:, 1], T[:, 0]]
        for k in range(len(Q) - 1):
            quad = [Q[k] - Nn[k] * hw, Q[k + 1] - Nn[k + 1] * hw, Q[k + 1] + Nn[k + 1] * hw, Q[k] + Nn[k] * hw]
            c = 0.5 * (Q[k] + Q[k + 1])
            pieces_by_tile.setdefault((int(c[0] // TILE), int(c[1] // TILE)), []).append(quad)
        for k in (0, len(Q) - 1):          # round ends / joints at the ends
            ang = np.linspace(0, 2 * math.pi, 13)[:-1]
            disc = [Q[k] + hw * np.array([math.cos(a), math.sin(a)]) for a in ang]
            pieces_by_tile.setdefault((int(Q[k][0] // TILE), int(Q[k][1] // TILE)), []).append(disc)


def build_minor(key, polys):
    verts, faces = [], []
    for pg in polys:
        b0 = len(verts)
        verts += [tuple(map(float, v)) for v in pg]
        faces.append(list(range(b0, b0 + len(pg))))
    V = np.array(verts)
    x0, y0 = V.min(0)
    x1, y1 = V.max(0)
    gx, gy = np.meshgrid(np.arange(x0, x1, 1.2), np.arange(y0, y1, 1.2))
    g = np.c_[gx.ravel(), gy.ravel()]
    allv = [Vector(v) for v in verts] + [Vector((float(a), float(b))) for a, b in g]
    out = delaunay_2d_cdt(allv, [], faces, 1, 1e-4)
    xy = np.array([(v.x, v.y) for v in out[0]])
    used = sorted({i for f in out[2] for i in f})
    remap = {o: n for n, o in enumerate(used)}
    xy = xy[used]
    z = terrain_v(xy) + 0.03
    z = np.where(np.isnan(z), np.nanmean(z), z)
    vv, mat = recentre(np.c_[xy, z])
    n = len(xy)
    me = mesh_from(f"ME_minor_{key[0]}{key[1]}", vv, [[remap[i] for i in f] for f in out[2]], uvs={"st": xy},
                   attrs={"ct": ("POINT", "FLOAT", np.full(n, 5.0)), "cw": ("POINT", "FLOAT", np.full(n, 10.0)),
                          "nl": ("POINT", "FLOAT", np.full(n, 3.0)), "lanefx": ("POINT", "FLOAT", np.zeros(n)),
                          "seamd": ("POINT", "FLOAT", np.full(n, 999.0))}, mats=[M("asphalt")])
    for p_ in me.polygons:
        p_.use_smooth = True
    obj(f"RD_minor_{key[0]}{key[1]}", me, C_ASP, mat)


for key, polys in pieces_by_tile.items():
    build_minor(key, polys)
REPORT["minor_lane_pieces"] = nminor
log("minor roads", nminor, "pieces in", len(pieces_by_tile), "tiles")


# ======================================================================= markings
def build_marks():
    groups = {}
    for mk in LAY["marks"]:
        groups.setdefault((mk["al"], mk["col"]), []).append(mk)
    for (aln, col), lst in groups.items():
        verts, faces, uv, kind = [], [], [], []
        for mk in lst:
            Lp, Rp = np.array(mk["L"]), np.array(mk["R"])
            n = len(Lp)
            pts = np.r_[Lp, Rp]
            zs = road_z(pts, bridge=True)
            bad = np.isnan(zs)
            if bad.all():
                continue
            if bad.any():
                idx = np.arange(len(zs))
                zs[bad] = np.interp(idx[bad], idx[~bad], zs[~bad])
            zs = zs + 0.003
            b = len(verts)
            uu = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(Lp, axis=0), axis=1))]
            w = float(np.linalg.norm(Lp[0] - Rp[0]))
            for k in range(n):
                verts.append((Lp[k][0], Lp[k][1], zs[k]))
                uv.append((uu[k], 0.0))
            for k in range(n):
                verts.append((Rp[k][0], Rp[k][1], zs[n + k]))
                uv.append((uu[k], w))
            for k in range(n - 1):
                faces.append((b + k, b + n + k, b + n + k + 1, b + k + 1))
            kind += [{"lane": 0, "edge": 1, "centre": 2, "stop": 3, "zebra": 4}.get(mk["kind"], 0)] * (2 * n)
        if not verts:
            continue
        vv, mat = recentre(np.array(verts))
        me = mesh_from(f"ME_mark_{aln}_{col}", vv, faces, uvs={"m": np.array(uv)},
                       attrs={"kind": ("POINT", "FLOAT", np.array(kind, float))}, mats=[M("mark_" + col)])
        obj(f"RD_marks_{aln}_{col}", me, C_MRK, mat)


build_marks()
log("markings", len(C_MRK.objects))


# ======================================================================= drainage: gullies (in the ribbon holes) and covers
def gully_module():
    bm = bmesh.new()
    gl, gw = GL, GW
    fr = 0.045
    # outer frame (cast iron) 2 cm over the hole edge, top 4 mm proud
    def box(x0, x1, y0, y1, z0, z1, mi):
        vs = [bm.verts.new(p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
        for q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            f = bm.faces.new([vs[i] for i in q])
            f.material_index = mi
    hx, hy = gl / 2 + 0.02, gw / 2 + 0.02
    box(-hx, hx, -hy, -hy + fr + 0.02, -0.06, 0.004, 0)
    box(-hx, hx, hy - fr - 0.02, hy, -0.06, 0.004, 0)
    box(-hx, -hx + fr + 0.02, -hy + fr + 0.021, hy - fr - 0.021, -0.06, 0.004, 0)
    box(hx - fr - 0.02, hx, -hy + fr + 0.021, hy - fr - 0.021, -0.06, 0.004, 0)
    # grate bars across the flow (along y), 30 mm wide, 30 mm gaps
    x = -gl / 2 + fr + 0.03
    while x < gl / 2 - fr - 0.02:
        box(x - 0.015, x + 0.015, -hy + fr + 0.022, hy - fr - 0.022, -0.05, 0.002, 0)
        x += 0.06
    box(-gl / 2 + fr, gl / 2 - fr, -0.012, 0.012, -0.05, 0.001, 0)   # centre rib
    # pit: walls + dark bottom
    box(-gl / 2 + 0.01, gl / 2 - 0.01, -gw / 2 + 0.01, gw / 2 - 0.01, -0.45, -0.42, 1)
    box(-gl / 2, gl / 2, -gw / 2, -gw / 2 + 0.01, -0.45, -0.005, 1)
    box(-gl / 2, gl / 2, gw / 2 - 0.01, gw / 2, -0.45, -0.005, 1)
    box(-gl / 2, -gl / 2 + 0.01, -gw / 2 + 0.01, gw / 2 - 0.01, -0.45, -0.005, 1)
    box(gl / 2 - 0.01, gl / 2, -gw / 2 + 0.01, gw / 2 - 0.01, -0.45, -0.005, 1)
    bm.normal_update()
    me = bpy.data.meshes.new("MOD_gully")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M("iron"))
    me.materials.append(M("pit"))
    uvl = me.uv_layers.new(name="UVMap")
    return obj("MOD_gully", me, C_MOD)


MOD_GULLY = gully_module()
for al in AL.values():
    if al.name not in ("K", "R", "WALL", "SIVA", "RNB", "RSB", "MU", "RNORTH", "VARUNA"):
        continue
    sg_ = [sg for sg in LAY["segments"] if sg["al"] == al.name]
    for sg in sg_:
        sm = sg["s0"] + 23.0 + (sum(map(ord, al.name)) % 5) * 7.0
        k_ = 0
        while sm < sg["s1"] - 15.0:
            if not in_cross(al, sm, 4.0):
                hm = 0.5 * float(al.a("med", sm))
                side = 1 if k_ % 2 == 0 else -1
                e_ = float(al.edge("L" if side > 0 else "R", sm))
                if al.info.get("oneway"):
                    t_ = 0.0
                else:
                    t_ = side * (hm + (abs(e_) - hm) * 0.5)
                c = al.pt(sm, t_)
                z = float(np.ravel(H(al, sm, t_))[0])
                add_inst(MOD_COVER_RD, (c[0], c[1], z), (0.0, 0.0, float(k_)), (1.0, 1.0, 1.0))
            sm += 68.0
            k_ += 1
for g in GULLIES:
    al = AL[g["al"]]
    s = g["s"]
    if g["face"] == "outer":
        tc = al.edge(g["side"], s) + (-GW / 2 if g["side"] == "L" else GW / 2)
    else:
        hm = 0.5 * al.a("med", s)
        tc = (hm + GW / 2) if g["side"] == "L" else (-hm - GW / 2)
    p, tng, nrm = al.frame(s)
    c = al.pt(s, tc)
    z = float(np.ravel(H(al, s, tc))[0])
    zl, zr = H(al, np.array([s, s]), np.array([tc + GW / 2, tc - GW / 2]))
    roll = math.atan2(float(zl - zr), GW)
    yaw = math.atan2(tng[1], tng[0])
    add_inst(MOD_GULLY, (c[0], c[1], z), (roll, 0.0, yaw), (1.0, 1.0, 1.0))
emit_instances(C_DRN, "RD_drain")
log("gullies", len(GULLIES))


# ======================================================================= materials (CC0 textures + procedural weathering masks)
def img(path, colour=True):
    im = bpy.data.images.load(path, check_existing=True)
    if not colour:
        im.colorspace_settings.name = "Non-Color"
    return im


def tex(name, kind, colour=None):
    p = os.path.join(TEX, name, f"{name}_{kind}_2k.jpg")
    return img(p, kind == "diff" if colour is None else colour)


class NodeB:
    def __init__(self, tree):
        self.t, self.n, self.l = tree, tree.nodes, tree.links

    def node(self, typ, **kw):
        nd = self.n.new(typ)
        for k, v in kw.items():
            if k.startswith("in_"):
                nd.inputs[k[3:]].default_value = v
            else:
                setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.l.new(a, b)

    def _set(self, sock, v):
        if isinstance(v, (int, float, tuple, list)):
            sock.default_value = v
        else:
            self.l.new(v, sock)

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.n.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self._set(nd.inputs[i], v)
        return nd.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        nd = self.n.new("ShaderNodeVectorMath")
        nd.operation = op
        for i, v in enumerate((a, b)):
            if v is not None:
                self._set(nd.inputs[i], v)
        if scale is not None:
            self._set(nd.inputs["Scale"], scale)
        return nd.outputs[1] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs[0]

    def mix(self, fac, a, b, dtype="RGBA", blend="MIX"):
        nd = self.n.new("ShaderNodeMix")
        nd.data_type = dtype
        if dtype == "RGBA":
            nd.blend_type = blend
        idx = {"FLOAT": (2, 3), "VECTOR": (4, 5), "RGBA": (6, 7)}[dtype]
        out = {"FLOAT": 0, "VECTOR": 1, "RGBA": 2}[dtype]
        self._set(nd.inputs[0], fac)
        self._set(nd.inputs[idx[0]], a)
        self._set(nd.inputs[idx[1]], b)
        return nd.outputs[out]

    def mul_col(self, fac, col, tint):
        return self.mix(fac, col, self.mix(1.0, col, tint, blend="MULTIPLY"))

    def sep(self, v):
        nd = self.n.new("ShaderNodeSeparateXYZ")
        self.l.new(v, nd.inputs[0])
        return nd.outputs

    def sepc(self, c):
        nd = self.n.new("ShaderNodeSeparateColor")
        self.l.new(c, nd.inputs[0])
        return nd.outputs

    def comb(self, x, y, z=0.0):
        nd = self.n.new("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self._set(nd.inputs[i], v)
        return nd.outputs[0]

    def noise(self, vec, scale, detail=4.0, rough=0.55, dims="3D"):
        nd = self.n.new("ShaderNodeTexNoise")
        nd.noise_dimensions = dims
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Detail"].default_value = detail
        nd.inputs["Roughness"].default_value = rough
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs["Fac"]

    def white(self, vec, dims="2D"):
        nd = self.n.new("ShaderNodeTexWhiteNoise")
        nd.noise_dimensions = dims
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs["Value"]

    def voronoi(self, vec, scale, feature="F1", dist="EUCLIDEAN", rand=1.0):
        nd = self.n.new("ShaderNodeTexVoronoi")
        nd.feature = feature
        nd.distance = dist
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Randomness"].default_value = rand
        self.l.new(vec, nd.inputs["Vector"])
        return nd

    def image(self, image, vec, proj="FLAT", blend=0.3):
        nd = self.n.new("ShaderNodeTexImage")
        nd.image = image
        nd.projection = proj
        if proj == "BOX":
            nd.projection_blend = blend
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs["Color"]

    def lum(self, col):
        nd = self.n.new("ShaderNodeRGBToBW")
        self.l.new(col, nd.inputs[0])
        return nd.outputs[0]

    def mr(self, v, a, b, lo=0.0, hi=1.0, smooth=True):
        nd = self.n.new("ShaderNodeMapRange")
        nd.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
        nd.clamp = True
        self._set(nd.inputs["Value"], v)
        self._set(nd.inputs["From Min"], a)
        self._set(nd.inputs["From Max"], b)
        nd.inputs["To Min"].default_value = lo
        nd.inputs["To Max"].default_value = hi
        return nd.outputs["Result"]

    def c01(self, v):
        return self.math("MAXIMUM", self.math("MINIMUM", v, 1.0), 0.0)

    def hsv(self, col, h=0.5, s=1.0, v=1.0):
        nd = self.n.new("ShaderNodeHueSaturation")
        nd.inputs["Hue"].default_value = h
        self._set(nd.inputs["Saturation"], s)
        self._set(nd.inputs["Value"], v)
        self.l.new(col, nd.inputs["Color"])
        return nd.outputs["Color"]

    def attr(self, name, kind="GEOMETRY"):
        nd = self.n.new("ShaderNodeAttribute")
        nd.attribute_type = kind
        nd.attribute_name = name
        return nd.outputs["Fac"]

    def uv(self, name):
        nd = self.n.new("ShaderNodeUVMap")
        nd.uv_map = name
        return nd.outputs["UV"]

    def rot2(self, v, deg):
        nd = self.n.new("ShaderNodeVectorRotate")
        nd.rotation_type = "Z_AXIS"
        nd.inputs["Angle"].default_value = math.radians(deg)
        self.l.new(v, nd.inputs["Vector"])
        return nd.outputs[0]


def reset_mat(key):
    m = M(key)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    b = NodeB(m.node_tree)
    bsdf = b.node("ShaderNodeBsdfPrincipled")
    out = b.node("ShaderNodeOutputMaterial")
    b.link(bsdf.outputs[0], out.inputs["Surface"])
    return m, b, bsdf, out


def geo_common(b):
    geo = b.node("ShaderNodeNewGeometry")
    tc = b.node("ShaderNodeTexCoord")
    oi = b.node("ShaderNodeObjectInfo")
    return dict(pw=geo.outputs["Position"], nrm=geo.outputs["Normal"], obj=tc.outputs["Object"], rnd=oi.outputs["Random"],
                nz=b.sep(geo.outputs["Normal"])[2])


def ao_grime(b, dist=0.4):
    ao = b.node("ShaderNodeAmbientOcclusion", only_local=False, samples=8)
    ao.inputs["Distance"].default_value = dist
    return b.math("SUBTRACT", 1.0, ao.outputs["AO"])


def edge_mask(b, radius=0.02, gain=9.0):
    bev = b.node("ShaderNodeBevel", samples=6)
    bev.inputs["Radius"].default_value = radius
    geo = b.node("ShaderNodeNewGeometry")
    d = b.vmath("DOT_PRODUCT", bev.outputs["Normal"], geo.outputs["Normal"])
    return b.c01(b.math("MULTIPLY", b.math("SUBTRACT", 1.0, d), gain))


# ---------------------------------------------------------------- asphalt
def mat_asphalt():
    m, b, bsdf, out = reset_mat("asphalt")
    g = geo_common(b)
    pw = g["pw"]
    # (1) the element-2 base, reproduced exactly so the surface continues across the bridge seams
    vA = b.vmath("SCALE", pw, scale=1 / 3.0)
    vB = b.vmath("ADD", b.vmath("SCALE", b.rot2(pw, 53), scale=1 / 3.9), (0.31, 0.77, 0))
    nf = b.noise(pw, 1 / 9.0, 3, 0.6)
    tf = b.mr(nf, 0.42, 0.58)
    col = b.mix(tf, b.image(tex("asphalt_02", "diff"), vA), b.image(tex("asphalt_02", "diff"), vB))
    rgh = b.mix(tf, b.sepc(b.image(tex("asphalt_02", "rough", False), vA))[0],
                b.sepc(b.image(tex("asphalt_02", "rough", False), vB))[0], "FLOAT")
    dsp = b.mix(tf, b.sepc(b.image(tex("asphalt_02", "disp", False), vA))[0],
                b.sepc(b.image(tex("asphalt_02", "disp", False), vB))[0], "FLOAT")
    n1 = b.noise(pw, 1 / 14.0, 3, 0.5)
    col = b.mix(0.45, col, (0.17, 0.165, 0.16, 1))
    col = b.hsv(col, 0.5, 0.8, b.math("MULTIPLY_ADD", n1, 0.2, 0.48))
    base = col
    # (2) element-3 layers fade in over 2..15 m from a bridge seam
    seamw = b.mr(b.attr("seamd"), 2.0, 15.0)
    lanefx = b.math("MULTIPLY", b.attr("lanefx"), seamw)
    st = b.sep(b.uv("st"))
    s_, t_ = st[0], st[1]
    ct = b.attr("ct")
    cw = b.attr("cw")
    nl = b.attr("nl")
    lw = b.math("DIVIDE", cw, b.math("MAXIMUM", nl, 1.0))
    xl = b.math("MULTIPLY", b.math("FRACT", b.math("DIVIDE", ct, lw)), lw)
    off = b.math("ABSOLUTE", b.math("SUBTRACT", xl, b.math("MULTIPLY", lw, 0.5)))
    # older / newer surfacing panels (resurfaced lanes, tonal drift): coarse cells along the road
    pan = b.white(b.comb(b.math("FLOOR", b.math("DIVIDE", s_, 47.0)), b.math("FLOOR", b.math("DIVIDE", ct, lw))))
    big = b.noise(pw, 1 / 38.0, 2, 0.4)
    tone = b.math("ADD", b.math("MULTIPLY", b.math("SUBTRACT", pan, 0.5), 0.10), b.math("MULTIPLY", b.math("SUBTRACT", big, 0.5), 0.22))
    col = b.hsv(col, 0.5, 1.0, b.math("ADD", 1.0, b.math("MULTIPLY", tone, seamw)))
    # wheel paths: polished, lighter binder worn off the aggregate; rubber darkening right in the track
    wheel = b.math("MULTIPLY", b.mr(b.math("ABSOLUTE", b.math("SUBTRACT", off, 0.85)), 0.42, 0.10), lanefx)
    wn = b.noise(pw, 1 / 2.2, 4, 0.6)
    wheel = b.math("MULTIPLY", wheel, b.mr(wn, 0.25, 0.65, 0.55, 1.0))
    col = b.mix(b.math("MULTIPLY", wheel, 0.22), col, b.hsv(col, 0.5, 0.9, 0.9))
    offtrack = b.math("MULTIPLY", b.math("SUBTRACT", 1.0, wheel), b.math("MULTIPLY", lanefx, b.mr(b.noise(pw, 1 / 4.5, 3, 0.5), 0.35, 0.7)))
    col = b.mix(b.math("MULTIPLY", offtrack, 0.16), col, (0.36, 0.345, 0.32, 1))
    # oil line in the lane centre + drips (dense near the junction approaches where vehicles queue)
    oil_band = b.math("MULTIPLY", b.mr(off, 0.55, 0.05), lanefx)
    vo = b.voronoi(pw, 2.3)
    drip = b.mr(vo.outputs["Distance"], 0.16, 0.05)
    drip = b.math("MULTIPLY", drip, b.mr(b.white(b.math("MULTIPLY", vo.outputs["Color"], 1.0) if False else vo.outputs["Color"], "3D"),
                                          0.55, 0.75))
    queue = b.mr(b.attr("lanefx"), 0.99, 0.6, 0.35, 1.0)
    oil = b.math("MULTIPLY", b.math("MAXIMUM", b.math("MULTIPLY", oil_band, b.mr(b.noise(pw, 1 / 0.9, 5, 0.6), 0.5, 0.75)),
                                    b.math("MULTIPLY", drip, oil_band)), queue)
    col = b.mul_col(b.math("MULTIPLY", oil, 0.85), col, (0.42, 0.41, 0.40, 1))
    # patch repairs: lane-aligned rectangles of newer (darker) asphalt with a sealed border
    cx = b.math("DIVIDE", s_, 6.5)
    cy = b.math("DIVIDE", ct, lw)
    cid = b.comb(b.math("FLOOR", cx), b.math("FLOOR", cy), 0.0)
    r1 = b.white(cid)
    r2 = b.white(b.vmath("ADD", cid, (17.3, 5.1, 0)))
    r3 = b.white(b.vmath("ADD", cid, (3.7, 41.9, 0)))
    px = b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", cx), 0.5))
    py = b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", cy), 0.5))
    hwp = b.math("MULTIPLY_ADD", r2, 0.30, 0.12)        # half extent along (cells)
    hhp = b.math("MULTIPLY_ADD", r3, 0.28, 0.16)
    dxm = b.math("MULTIPLY", b.math("SUBTRACT", hwp, px), 6.5)
    dym = b.math("MULTIPLY", b.math("SUBTRACT", hhp, py), lw)
    dinner = b.math("MINIMUM", dxm, dym)
    is_patch = b.math("MULTIPLY", b.math("GREATER_THAN", r1, 0.93), seamw)
    patch = b.math("MULTIPLY", is_patch, b.math("GREATER_THAN", dinner, 0.0))
    pborder = b.math("MULTIPLY", is_patch, b.math("MULTIPLY", b.math("GREATER_THAN", dinner, -0.03),
                                                     b.math("LESS_THAN", dinner, 0.012)))
    ptone = b.math("MULTIPLY_ADD", r2, 0.22, 0.78)
    col = b.mix(b.math("MULTIPLY", patch, 0.9), col, b.vmath("SCALE", b.hsv(base, 0.5, 0.7, 0.8), scale=ptone))
    col = b.mix(b.math("MULTIPLY", pborder, 0.85), col, (0.035, 0.034, 0.033, 1))
    # utility trench reinstatements: narrow strips across the carriageway
    tr_cell = b.math("FLOOR", b.math("DIVIDE", s_, 41.0))
    tr_r = b.white(b.comb(tr_cell, 7.7, 0))
    tr_pos = b.math("MULTIPLY", b.math("FRACT", b.math("DIVIDE", s_, 41.0)), 41.0)
    tr_at = b.math("MULTIPLY_ADD", tr_r, 30.0, 5.0)
    tr_d = b.math("ABSOLUTE", b.math("SUBTRACT", tr_pos, b.math("ADD", tr_at, b.math("MULTIPLY", t_, 0.04))))
    trench = b.math("MULTIPLY", b.math("MULTIPLY", b.math("GREATER_THAN", tr_r, 0.80), b.math("LESS_THAN", tr_d, 0.32)), seamw)
    trench_b = b.math("MULTIPLY", b.math("MULTIPLY", b.math("GREATER_THAN", tr_r, 0.80),
                                         b.math("MULTIPLY", b.math("GREATER_THAN", tr_d, 0.30), b.math("LESS_THAN", tr_d, 0.335))), seamw)
    col = b.mix(b.math("MULTIPLY", trench, 0.6), col, b.hsv(base, 0.5, 0.7, 0.86))
    col = b.mix(b.math("MULTIPLY", trench_b, 0.8), col, (0.04, 0.04, 0.038, 1))
    # cracks (real scale: 2-5 mm wide): longitudinal at the lane joints, transverse thermal cracks, alligator in wheel paths
    wob = b.math("MULTIPLY", b.math("SUBTRACT", b.noise(b.comb(b.math("DIVIDE", s_, 2.5), 0.0, 3.3), 1.0, 3, 0.6), 0.5), 0.22)
    xj = b.math("ADD", b.math("MULTIPLY", b.math("FRACT", b.math("ADD", b.math("DIVIDE", ct, lw), 0.5)), lw),
                b.math("MULTIPLY", lw, -0.5))      # signed distance to the lane joint
    lcr = b.mr(b.math("ABSOLUTE", b.math("ADD", xj, wob)), 0.0045, 0.0012)
    lmask = b.math("MULTIPLY", b.mr(b.noise(b.comb(b.math("DIVIDE", s_, 18.0), 1.7, 0), 1.0, 2, 0.5), 0.5, 0.58), lanefx)
    lcr = b.math("MULTIPLY", lcr, lmask)
    tcell = b.math("FLOOR", b.math("DIVIDE", s_, 9.0))
    tr2 = b.white(b.comb(tcell, 3.1, 0))
    tpos = b.math("SUBTRACT", b.math("MULTIPLY", b.math("FRACT", b.math("DIVIDE", s_, 9.0)), 9.0),
                  b.math("MULTIPLY_ADD", tr2, 6.0, 1.5))
    twob = b.math("MULTIPLY", b.math("SUBTRACT", b.noise(b.comb(b.math("DIVIDE", t_, 1.4), tcell, 0.0), 1.0, 4, 0.6), 0.5), 0.35)
    tcr_d = b.math("ABSOLUTE", b.math("ADD", tpos, twob))
    t_has = b.math("GREATER_THAN", tr2, 0.55)
    t_ext = b.mr(b.noise(b.comb(b.math("DIVIDE", t_, 3.0), tcell, 9.0), 1.0, 2, 0.5), 0.45, 0.55)
    tcr = b.math("MULTIPLY", b.math("MULTIPLY", b.mr(tcr_d, 0.004, 0.001), b.math("MULTIPLY", t_has, t_ext)), seamw)
    seal_d = tcr_d
    seal = b.math("MULTIPLY", b.math("MULTIPLY", b.mr(seal_d, 0.028, 0.018), b.math("MULTIPLY", b.math("GREATER_THAN", tr2, 0.82),
                                                                                         t_ext)), seamw)
    va = b.voronoi(b.vmath("SCALE", pw, scale=1.0), 7.0, "DISTANCE_TO_EDGE")
    allig = b.mr(va.outputs["Distance"], 0.012, 0.003)
    amask = b.math("MULTIPLY", b.math("MULTIPLY", wheel, b.mr(b.noise(pw, 1 / 3.0, 3, 0.5), 0.6, 0.7)), 1.0)
    allig = b.math("MULTIPLY", allig, amask)
    cracks = b.math("MAXIMUM", b.math("MAXIMUM", lcr, tcr), allig)
    col = b.mix(b.math("MULTIPLY", cracks, 0.9), col, (0.012, 0.012, 0.012, 1))
    col = b.mix(b.math("MULTIPLY", seal, 0.95), col, (0.022, 0.021, 0.02, 1))
    # kerb-side gutter: beach sand + dust + dark water stain line
    gn = b.noise(pw, 1 / 0.6, 5, 0.65)
    reach = b.math("MULTIPLY_ADD", b.noise(pw, 1 / 2.5, 3, 0.5), 0.30, 0.02)          # drift width 0.1 .. 0.6 m
    gut = b.mr(ct, reach, 0.03)
    drift = b.mr(b.noise(pw, 1 / 0.9, 8, 0.75), 0.52, 0.545)
    grain = b.mr(b.noise(pw, 1 / 0.03, 2, 0.5), 0.35, 0.6, 0.55, 1.0)
    sand = b.math("MULTIPLY", b.math("MULTIPLY", b.math("MULTIPLY", gut, drift), grain), seamw)
    col = b.mix(b.math("MULTIPLY", sand, 0.6), col, b.vmath("SCALE", (0.44, 0.40, 0.33), scale=b.math("MULTIPLY_ADD", gn, 0.3, 0.8)))
    stain = b.math("MULTIPLY", b.mr(ct, 0.22, 0.04), seamw)
    col = b.mul_col(b.math("MULTIPLY", stain, 0.5), col, (0.6, 0.58, 0.55, 1))
    # fine grit / dust over everything, lighter in the junctions
    dust = b.mr(b.noise(pw, 1 / 6.0, 3, 0.5), 0.45, 0.75, 0.0, 0.25)
    col = b.mix(dust, col, (0.30, 0.28, 0.25, 1))
    b.link(col, bsdf.inputs["Base Color"])
    rough = b.math("MULTIPLY_ADD", rgh, 0.25, 0.72)
    rough = b.math("SUBTRACT", rough, b.math("ADD", b.math("MULTIPLY", wheel, 0.04), b.math("MULTIPLY", oil, 0.30)))
    rough = b.math("SUBTRACT", rough, b.math("MULTIPLY", seal, 0.35))
    rough = b.math("ADD", rough, b.math("MULTIPLY", sand, 0.12))
    b.link(b.c01(rough), bsdf.inputs["Roughness"])
    h = b.math("SUBTRACT", dsp, b.math("MULTIPLY", wheel, 0.15))
    h = b.math("ADD", h, b.math("MULTIPLY", patch, 0.12))
    h = b.math("SUBTRACT", h, b.math("MULTIPLY", cracks, 0.5))
    h = b.math("ADD", h, b.math("MULTIPLY", seal, 0.06))
    bump = b.node("ShaderNodeBump", in_Strength=0.35, in_Distance=0.012)
    b.link(h, bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])


# ---------------------------------------------------------------- markings (worn thermoplastic)
def mat_mark(key, rgb):
    m, b, bsdf, out = reset_mat(key)
    g = geo_common(b)
    pw = g["pw"]
    uvm = b.sep(b.uv("m"))
    kind = b.attr("kind")
    n1 = b.noise(pw, 1 / 0.35, 6, 0.65)
    n2 = b.noise(pw, 1 / 5.0, 3, 0.5)
    n3 = b.noise(pw, 1 / 0.06, 3, 0.5)
    col = b.vmath("SCALE", rgb, scale=b.math("MULTIPLY_ADD", n2, 0.25, 0.80))
    col = b.mul_col(b.mr(n1, 0.45, 0.8, 0.0, 0.55), col, (0.55, 0.53, 0.5, 1))
    # tyre-worn bands on zebras / stop lines (kind >= 3): long streaks along the travel direction
    trav = b.noise(b.vmath("MULTIPLY", pw, (0.25, 0.25, 1.0)), 1.6, 3, 0.5) if False else b.noise(pw, 1 / 1.1, 3, 0.5)
    heavy = b.math("GREATER_THAN", kind, 2.5)
    thr = b.math("ADD", b.math("MULTIPLY_ADD", n2, 0.35, 0.16), b.math("MULTIPLY", heavy, b.mr(trav, 0.4, 0.7, 0.0, 0.22)))
    keep = b.mr(b.math("ADD", b.math("MULTIPLY", n1, 0.8), b.math("MULTIPLY", n3, 0.35)), thr, b.math("ADD", thr, 0.06))
    # ragged edges: a thin worn rim along both long edges
    vmin = b.math("MINIMUM", uvm[1], b.math("SUBTRACT", b.math("MAXIMUM", uvm[1], 0.0), 0.0))
    col = b.mul_col(b.mr(trav, 0.5, 0.8, 0.0, 0.35), col, (0.62, 0.60, 0.55, 1))
    b.link(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Coat Weight"].default_value = 0.0
    bump = b.node("ShaderNodeBump", in_Strength=0.35, in_Distance=0.002)
    b.link(n3, bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    tr = b.node("ShaderNodeBsdfTransparent")
    mx = b.node("ShaderNodeMixShader")
    b.link(keep, mx.inputs[0])
    b.link(tr.outputs[0], mx.inputs[1])
    b.link(bsdf.outputs[0], mx.inputs[2])
    b.link(mx.outputs[0], out.inputs["Surface"])


# ---------------------------------------------------------------- kerbs
def mat_kerb(key, paint=None, stone=False):
    m, b, bsdf, out = reset_mat(key)
    g = geo_common(b)
    po = b.vmath("ADD", g["obj"], b.comb(b.math("MULTIPLY", g["rnd"], 31.7), b.math("MULTIPLY", g["rnd"], 13.3), 0.0))
    z = b.sep(g["obj"])[2]
    v2 = b.vmath("SCALE", po, scale=1 / 2.0)
    vc = b.vmath("SCALE", po, scale=1 / 2.71)
    conc = b.image(tex("concrete_wall_008", "diff"), vc, "BOX")
    if stone:
        conc = b.image(tex("granite_tile_04", "diff"), b.vmath("SCALE", po, scale=1 / 2.0), "BOX")
        conc = b.hsv(conc, 0.5, 0.35, 0.95)
    else:
        conc = b.hsv(conc, 0.5, 0.6, 0.95)
    n1 = b.noise(g["pw"], 1 / 3.0, 3, 0.5)
    n2 = b.noise(g["pw"], 1 / 0.5, 5, 0.6)
    edge = edge_mask(b, 0.015, 8.0)
    col = conc
    rough = 0.82
    if paint is not None:
        chip_t = b.sepc(b.image(tex("painted_concrete", "diff"), v2, "BOX"))[0]
        chip = b.mr(chip_t, 0.30, 0.50)
        exposed = b.c01(b.math("MULTIPLY", chip, b.math("ADD", 0.45, b.math("MULTIPLY", edge, 2.8))))
        val = b.math("MULTIPLY_ADD", n1, 0.18, 0.91)
        pc = b.vmath("SCALE", paint, scale=val)
        col = b.mix(exposed, pc, conc)
        rough = b.math("ADD", 0.68, b.math("MULTIPLY", exposed, 0.15))
    # road splash / tyre black at the foot of the road face, dust on top, occlusion grime
    splash = b.math("MULTIPLY", b.mr(z, 0.07, 0.0), b.mr(n2, 0.25, 0.7, 0.4, 1.0))
    col = b.mul_col(b.math("MULTIPLY", splash, 0.6), col, (0.48, 0.45, 0.40, 1))
    # tyre scuffs on the road face of the kerb (black rubber smears, mid height)
    scuff = b.math("MULTIPLY", b.math("MULTIPLY", b.mr(z, 0.03, 0.08), b.mr(z, 0.16, 0.10)),
                   b.mr(b.noise(b.vmath("MULTIPLY", po, (0.6, 6.0, 6.0)), 1.0, 3, 0.5), 0.58, 0.7))
    col = b.mix(b.math("MULTIPLY", scuff, 0.55), col, (0.03, 0.03, 0.03, 1))
    top = b.mr(g["nz"], 0.6, 0.95)
    col = b.mix(b.math("MULTIPLY", top, b.mr(n2, 0.3, 0.75, 0.15, 0.55)), col, (0.47, 0.43, 0.36, 1))
    gr = ao_grime(b, 0.25)
    col = b.mul_col(b.c01(b.math("MULTIPLY", gr, 1.2)), col, (0.42, 0.40, 0.36, 1))
    film = b.mr(b.noise(g["pw"], 1 / 0.35, 6, 0.7), 0.4, 0.75, 0.0, 0.45)
    col = b.mul_col(film, col, (0.70, 0.66, 0.58, 1))
    b.link(col, bsdf.inputs["Base Color"])
    if isinstance(rough, float):
        bsdf.inputs["Roughness"].default_value = rough
    else:
        b.link(rough, bsdf.inputs["Roughness"])
    pores = b.sepc(b.image(tex("concrete", "disp", False), b.vmath("SCALE", po, scale=1 / 1.4), "BOX"))[0]
    bump = b.node("ShaderNodeBump", in_Strength=0.45, in_Distance=0.004)
    b.link(pores, bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])


# ---------------------------------------------------------------- footpaths
def mat_footpath(key, kind):
    m, b, bsdf, out = reset_mat(key)
    g = geo_common(b)
    pw = g["pw"]
    uvf = b.uv("fp")
    u, v = b.sep(uvf)[0], b.sep(uvf)[1]
    n1 = b.noise(pw, 1 / 4.0, 3, 0.5)
    n2 = b.noise(pw, 1 / 0.7, 5, 0.6)
    if kind == "promenade":
        # granite slabs 0.4 x 0.4 m (granite_tile_04 is 5 x 5 slabs per 2 m), dark granite bands along the promenade
        T = 0.4
        texv = b.vmath("SCALE", uvf, scale=1 / 2.0)
        base = b.image(tex("granite_tile_04", "diff"), texv)
        rg = b.sepc(b.image(tex("granite_tile_04", "rough", False), texv))[0]
        base = b.hsv(base, 0.5, 0.35, 1.25)
        gx = b.math("DIVIDE", u, T)
        gy = b.math("DIVIDE", v, T)
        row = b.math("FLOOR", gy)
        band = b.math("ADD", b.math("COMPARE", row, 3.0, 0.1), b.math("COMPARE", row, 11.0, 0.1))
        base = b.mix(b.c01(band), base, b.hsv(base, 0.5, 0.2, 0.40))
    else:
        # 0.3 m chequered cement tiles (square_concrete_pavers: 6 x 6 tiles per 1.8 m), stack bond from the kerb
        T = 0.3
        texv = b.vmath("SCALE", uvf, scale=1 / 1.8)
        base = b.image(tex("square_concrete_pavers", "diff"), texv)
        rg = b.sepc(b.image(tex("square_concrete_pavers", "rough", False), texv))[0]
        base = b.hsv(base, 0.5, 0.18, 1.12)
        gx = b.math("DIVIDE", u, T)
        gy = b.math("DIVIDE", v, T)
    cid = b.comb(b.math("FLOOR", gx), b.math("FLOOR", gy), 0.0)
    r1 = b.white(cid)
    r2 = b.white(b.vmath("ADD", cid, (7.1, 3.3, 0)))
    fx = b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", gx), 0.5))
    fy = b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", gy), 0.5))
    dj = b.math("MULTIPLY", b.math("SUBTRACT", 0.5, b.math("MAXIMUM", fx, fy)), T)     # distance to the joint (m)
    joint = b.mr(dj, 0.0045, 0.002)
    chamf = b.mr(dj, 0.012, 0.004)
    col = b.vmath("SCALE", base, scale=b.math("MULTIPLY_ADD", r1, 0.22, 0.88))
    if kind == "tactile":
        tact = b.math("MULTIPLY", b.math("GREATER_THAN", v, 1.5), b.math("LESS_THAN", v, 1.8))
        yel = (0.52, 0.36, 0.06, 1)
        col = b.mix(b.math("MULTIPLY", tact, 0.85), col, b.mul_col(0.6, yel, b.hsv(base, 0.5, 0.0, 1.4)))
    # stains, dirt, a few broken / sunk / replaced tiles
    broken = b.math("GREATER_THAN", r2, 0.965)
    col = b.mix(b.math("MULTIPLY", broken, 0.7), col, b.hsv(col, 0.5, 0.8, 0.72))
    col = b.mul_col(b.mr(n1, 0.5, 0.8, 0.0, 0.5), col, (0.62, 0.58, 0.52, 1))
    col = b.mix(b.math("MULTIPLY", joint, 0.92), col, (0.20, 0.18, 0.15, 1))
    col = b.mix(b.math("MULTIPLY", b.mr(n2, 0.5, 0.8), 0.35), col, (0.45, 0.40, 0.32, 1))
    near_k = b.mr(v, 0.55, 0.30)
    col = b.mul_col(b.math("MULTIPLY", near_k, 0.4), col, (0.75, 0.72, 0.66, 1))
    vs_ = b.voronoi(b.vmath("SCALE", uvf, scale=1.0), 0.9)
    spot = b.math("MULTIPLY", b.mr(vs_.outputs["Distance"], 0.22, 0.10), b.mr(b.white(vs_.outputs["Color"], "3D"), 0.7, 0.8))
    col = b.mul_col(b.math("MULTIPLY", spot, 0.55), col, (0.42, 0.38, 0.33, 1))
    worn = b.mr(b.noise(b.vmath("MULTIPLY", uvf, (0.15, 1.0, 1.0)), 1.6, 3, 0.5), 0.45, 0.7)
    col = b.mix(b.math("MULTIPLY", worn, 0.25), col, (0.50, 0.46, 0.40, 1))
    col = b.mix(b.math("MULTIPLY", joint, 0.35), col, (0.46, 0.40, 0.31, 1))
    gr = ao_grime(b, 0.2)
    col = b.mul_col(b.c01(b.math("MULTIPLY", gr, 1.2)), col, (0.45, 0.42, 0.37, 1))
    b.link(col, bsdf.inputs["Base Color"])
    b.link(b.math("ADD", b.math("MULTIPLY_ADD", rg, 0.2, 0.68), b.math("MULTIPLY", joint, 0.15)), bsdf.inputs["Roughness"])
    h = b.math("SUBTRACT", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", chamf, 0.6)), b.math("MULTIPLY", joint, 0.6))
    h = b.math("SUBTRACT", h, b.math("MULTIPLY", broken, b.math("MULTIPLY", r1, 0.6)))
    h = b.math("ADD", h, b.math("MULTIPLY", b.sepc(b.image(tex("square_concrete_pavers" if kind != "promenade" else "granite_tile_04",
                                                                    "disp", False), texv))[0], 0.8))
    bump = b.node("ShaderNodeBump", in_Strength=0.5, in_Distance=0.004)
    b.link(h, bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])


def mat_edging():
    m, b, bsdf, out = reset_mat("edging")
    g = geo_common(b)
    col = b.image(tex("concrete_wall_008", "diff"), b.vmath("SCALE", g["pw"], scale=1 / 2.71), "BOX")
    col = b.hsv(col, 0.5, 0.6, 0.85)
    gr = ao_grime(b, 0.3)
    col = b.mul_col(b.c01(b.math("MULTIPLY", gr, 1.3)), col, (0.40, 0.38, 0.33, 1))
    b.link(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.86


def mat_median():
    m, b, bsdf, out = reset_mat("median")
    g = geo_common(b)
    pw = g["pw"]
    vs = b.vmath("SCALE", pw, scale=1 / 3.0)
    vg = b.vmath("SCALE", pw, scale=1 / 2.0)
    n1 = b.noise(pw, 1 / 1.6, 5, 0.6)
    gm = b.mr(n1, 0.40, 0.58)
    col = b.mix(gm, b.image(tex("park_dirt", "diff"), vs), b.image(tex("sparse_grass", "diff"), vg))
    col = b.hsv(col, 0.5, 0.85, 0.85)
    b.link(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.93
    bump = b.node("ShaderNodeBump", in_Strength=0.6, in_Distance=0.02)
    b.link(b.mix(gm, b.sepc(b.image(tex("park_dirt", "disp", False), vs))[0],
                 b.sepc(b.image(tex("sparse_grass", "disp", False), vg))[0], "FLOAT"), bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])


def mat_iron():
    m, b, bsdf, out = reset_mat("iron")
    g = geo_common(b)
    po = b.vmath("ADD", g["obj"], b.comb(b.math("MULTIPLY", g["rnd"], 11.0), b.math("MULTIPLY", g["rnd"], 7.0), 0))
    rc = b.image(tex("rust_coarse_01", "diff"), b.vmath("SCALE", po, scale=1 / 1.1), "BOX")
    n1 = b.noise(po, 1 / 0.25, 5, 0.6)
    top = b.mr(g["nz"], 0.7, 0.95)
    worn = b.math("MULTIPLY", top, b.mr(n1, 0.35, 0.6))
    col = b.mix(b.mr(n1, 0.45, 0.75, 0.0, 0.85), (0.05, 0.048, 0.045, 1), b.hsv(rc, 0.5, 0.8, 0.6))
    col = b.mix(worn, col, (0.16, 0.155, 0.15, 1))
    b.link(col, bsdf.inputs["Base Color"])
    b.link(b.math("MULTIPLY_ADD", worn, 0.5, 0.25), bsdf.inputs["Metallic"])
    b.link(b.math("SUBTRACT", 0.75, b.math("MULTIPLY", worn, 0.35)), bsdf.inputs["Roughness"])


def mat_iron_cover():
    """cast-iron manhole cover: raised chequer pattern, polished tops, rust in the grooves"""
    m, b, bsdf, out = reset_mat("iron_cover")
    g = geo_common(b)
    po = g["obj"]
    xy = b.vmath("SCALE", po, scale=1 / 0.045)
    sx, sy = b.sep(xy)[0], b.sep(xy)[1]
    chk = b.math("MULTIPLY", b.mr(b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", b.math("ADD", sx, sy)), 0.5)), 0.32, 0.22),
                 b.mr(b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", b.math("SUBTRACT", sx, sy)), 0.5)), 0.32, 0.22))
    rc = b.image(tex("rust_coarse_01", "diff"), b.vmath("SCALE", po, scale=1 / 0.8), "BOX")
    col = b.mix(b.math("SUBTRACT", 1.0, chk), (0.20, 0.19, 0.18, 1), b.hsv(rc, 0.5, 0.7, 0.45))
    col = b.mix(b.mr(b.noise(g["pw"], 1 / 0.3, 4, 0.6), 0.5, 0.8, 0.0, 0.5), col, (0.30, 0.28, 0.24, 1))
    b.link(col, bsdf.inputs["Base Color"])
    b.link(b.math("MULTIPLY_ADD", chk, 0.5, 0.25), bsdf.inputs["Metallic"])
    b.link(b.math("SUBTRACT", 0.8, b.math("MULTIPLY", chk, 0.4)), bsdf.inputs["Roughness"])
    bump = b.node("ShaderNodeBump", in_Strength=0.8, in_Distance=0.003)
    b.link(chk, bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])


def mat_plain(key, rgb, rough):
    m, b, bsdf, out = reset_mat(key)
    bsdf.inputs["Base Color"].default_value = rgb
    bsdf.inputs["Roughness"].default_value = rough


def build_materials():
    mat_asphalt()
    mat_mark("mark_white", (0.66, 0.65, 0.61))
    mat_mark("mark_yellow", (0.72, 0.42, 0.035))
    mat_kerb("kerb_black", paint=(0.045, 0.044, 0.042))
    mat_kerb("kerb_white", paint=(0.56, 0.55, 0.51))
    mat_kerb("kerb_plain")
    mat_kerb("kerb_granite", stone=True)
    mat_footpath("fp_pavers", "pavers")
    mat_footpath("fp_pavers_tactile", "tactile")
    mat_footpath("fp_promenade", "promenade")
    mat_edging()
    mat_median()
    mat_iron()
    mat_plain("pit", (0.010, 0.009, 0.008, 1), 0.95)
    mat_kerb("parapet", paint=(0.60, 0.59, 0.55))
    mat_kerb("cover_conc")
    mat_iron_cover()


build_materials()
log("materials", len(MATS))


# ======================================================================= sun + sky (Chennai, 25 Nov, 11:00 IST: late morning)
def sun_position(lat, lon, y, mo, d, hh, mm, tz):
    import datetime
    dt = datetime.datetime(y, mo, d, hh, mm) - datetime.timedelta(hours=tz)
    doy = dt.timetuple().tm_yday
    frac = dt.hour + dt.minute / 60.0
    g = 2 * math.pi / 365 * (doy - 1 + (frac - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                    - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    tst = frac * 60 + eqt + 4 * lon
    ha = math.radians(tst / 4 - 180)
    la = math.radians(lat)
    cz = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    zen = math.acos(cz)
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(la) - math.tan(decl) * math.cos(la))) + 180
    return az % 360, 90 - math.degrees(zen)


AZ, EL = sun_position(13.068, 80.284, 2026, 11, 25, 11, 0, 5.5)
REPORT["sun_11h_IST"] = dict(azimuth=round(AZ, 1), elevation=round(EL, 1))
sdir = Vector((math.sin(math.radians(AZ)) * math.cos(math.radians(EL)),
               math.cos(math.radians(AZ)) * math.cos(math.radians(EL)), math.sin(math.radians(EL))))
sun = bpy.data.lights.new("Sun_Chennai_1100", "SUN")
sun.angle = math.radians(0.53)
so = bpy.data.objects.new("Sun_Chennai_1100", sun)
so.rotation_euler = (-sdir).to_track_quat("-Z", "Y").to_euler()
C_LIT.objects.link(so)

world = bpy.data.worlds.new("W_Chennai_sky_1100")
scene.world = world
world.use_nodes = True
wt = world.node_tree
wt.nodes.clear()
HDR = os.path.join(TEX, "hdri", "kloofendal_48d_partly_cloudy_puresky_4k.hdr")
him = bpy.data.images.load(HDR, check_existing=True)
hw_, hh_ = him.size
hp = np.empty(hw_ * hh_ * 4, np.float32)
him.pixels.foreach_get(hp)
hp = hp.reshape(hh_, hw_, 4)[..., :3]
lum = hp @ np.array([0.2126, 0.7152, 0.0722], np.float32)
CLAMP = 30.0
vv_, uu_ = np.unravel_index(np.argmax(lum), lum.shape)
u_s = (uu_ + 0.5) / hw_
hdri_alpha = (0.5 - u_s) * 2 * math.pi
rows_el = ((np.arange(hh_) + 0.5) / hh_ - 0.5) * math.pi
d_omega = (2 * math.pi / hw_) * (math.pi / hh_) * np.cos(rows_el)[:, None]
sun_rgb = (np.clip(hp - CLAMP, 0, None) * d_omega[..., None]).sum(axis=(0, 1))
del hp, lum
rot_z = hdri_alpha - math.radians(90.0 - AZ)
tcn = wt.nodes.new("ShaderNodeTexCoord")
mp = wt.nodes.new("ShaderNodeMapping")
mp.inputs["Rotation"].default_value = (0, 0, rot_z)
wt.links.new(tcn.outputs["Generated"], mp.inputs["Vector"])
env = wt.nodes.new("ShaderNodeTexEnvironment")
env.image = him
wt.links.new(mp.outputs[0], env.inputs["Vector"])
cl = wt.nodes.new("ShaderNodeVectorMath")
cl.operation = "MINIMUM"
cl.inputs[1].default_value = (CLAMP, CLAMP, CLAMP)
wt.links.new(env.outputs["Color"], cl.inputs[0])
bg = wt.nodes.new("ShaderNodeBackground")
wt.links.new(cl.outputs[0], bg.inputs["Color"])
wout = wt.nodes.new("ShaderNodeOutputWorld")
wt.links.new(bg.outputs[0], wout.inputs["Surface"])
sun_e = float(max(sun_rgb))
sun.energy = sun_e
sun.color = tuple(float(c / sun_e) for c in sun_rgb)


# ======================================================================= cameras
def cam(name, p, target, lens, exposure=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 20000
    ob = bpy.data.objects.new(name, cd)
    ob.location = Vector(p)
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob["exposure_offset"] = exposure
    C_CAM.objects.link(ob)
    return ob


def on_road(al, s, t, dz):
    xy = AL[al].pt(s, t)
    z = road_z(xy, bridge=True)[0]
    if np.isnan(z):
        z = terrain_z(float(xy[0]), float(xy[1]))
    return (float(xy[0]), float(xy[1]), float(z) + dz)


def bridge_pt(sb, tb, dz):
    p = C0 + sb * UB + tb * NB
    z = road_z(p, bridge=True)[0]
    return (float(p[0]), float(p[1]), float(z) + dz)


CAMS = {}
K_ = AL["K"]
jw = [j for j in LAY["junctions"] if j["name"] == "J_WALL"][0]
sJW = [a["sJ"] for a in jw["arms"] if a["al"] == "K"][0]
# (a) high oblique over the Marina road, the bridge and the War Memorial area beyond
CAMS["a"] = cam("CAM_a_high_oblique", (790.0, 330.0, 230.0), (610.0, 900.0, 0.0), 26)
CAMS["a2"] = cam("CAM_a2_war_memorial_oblique", (830.0, 1110.0, 85.0), (715.0, 1235.0, 0.0), 26)
# (b) driver's eye on Kamarajar Salai, southbound middle lane, looking south
CAMS["b"] = cam("CAM_b_driver_K_south", on_road("K", 150.0, 2.366 + 10.5 * 0.5, 1.22), on_road("K", 260.0, 2.366 + 10.5 * 0.45, 1.0), 24)
# (c) driver's eye coming off Napier Bridge (E deck, middle lane) onto Kamarajar Salai: the seam
CAMS["c"] = cam("CAM_c_off_bridge_seam", bridge_pt(-66.0, 7.43, 1.22), on_road("K", 40.0, 6.5, 0.6), 26)
# (d) the Wallajah Road junction (Anna Square) at eye level, from the northbound approach
CAMS["d"] = cam("CAM_d_junction_wallajah", on_road("K", sJW + 62.0, -9.0, 1.55), on_road("K", sJW - 5.0, -2.0, 0.8), 24)
# (e) pedestrian eye on the Marina promenade (east footpath), looking south
pe = AL["K"].pt(sJW + 70.0, AL["K"].edge("L", sJW + 70.0) + 2.6)
ze = road_z(AL["K"].pt(sJW + 70.0, AL["K"].edge("L", sJW + 70.0) - 0.5), bridge=True)[0] + 0.24 + 1.62
pt_ = AL["K"].pt(sJW + 110.0, AL["K"].edge("L", sJW + 110.0) + 1.2)
CAMS["e"] = cam("CAM_e_promenade_pedestrian", (pe[0], pe[1], ze), (pt_[0], pt_[1], ze - 1.0), 26)
# (f) close-up: kerb, gully and asphalt wear (west kerb of Kamarajar Salai near a gully)
gK = [g for g in GULLIES if g["al"] == "K" and g["side"] == "R" and g["face"] == "outer" and 120 < g["s"] < 400]
gs = gK[0]["s"] if gK else 200.0
eR = float(AL["K"].edge("R", gs))
CAMS["f"] = cam("CAM_f_kerb_drain_closeup", on_road("K", gs - 2.2, eR + 1.6, 1.05), on_road("K", gs + 0.2, eR + 0.25, 0.0), 30)
scene.camera = CAMS["a"]

# ======================================================================= render settings
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.samples = 160
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.015
cy.use_denoising = True
cy.max_bounces = 8
cy.diffuse_bounces = 3
cy.glossy_bounces = 3
cy.transmission_bounces = 4
cy.transparent_max_bounces = 8
cy.caustics_reflective = False
cy.caustics_refractive = False
scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception as e:  # noqa
    print("look:", e)
scene.view_settings.exposure = -0.5

# ======================================================================= checks + save
tris = 0
for o in bpy.data.objects:
    if o.type == "MESH" and o.library is None and o.name.startswith("RD_") and o.data and len(o.data.polygons):
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
REPORT["road_triangles_excl_instances"] = tris
REPORT["kerb_units"] = sum(len(v) for k, v in INSTANCE_JSON.items() if k.startswith("MOD_kerb"))
REPORT["objects"] = len([o for o in bpy.data.objects if o.library is None])
json.dump(INSTANCE_JSON, open(os.path.join(D3, "instances.json"), "w"))
json.dump(REPORT, open(os.path.join(D3, "build_report.json"), "w"), indent=1)
print(json.dumps(REPORT, indent=1))
bpy.ops.wm.save_as_mainfile(filepath=BLEND3, relative_remap=True)
log("saved", BLEND3)
