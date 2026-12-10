"""Project A - Napier-Marina slice: master scene -> blend/00_slice_master.blend

    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python scripts/08_master_build.py

LINKS (read-only, nothing in the element files is changed):
  elements 1-4 (element 1's terrain / far context enter through element 4's E4R_Terrain + E1_Context_linked, exactly as
  elements 6 and 7 do), 2 (bridge), 3 (roads), 6 (B6_Buildings), 7 (D7_* dressing; its night lamp lights as objects),
  and the element-8 vehicle library (blend/08_vehicles.blend, collections VH_*).
Local: V8_Traffic / V8_Parked (collection-instance empties with per-instance paint, metal, dirt, plate_idx),
  V8_NightLights (car head / tail lights, excluded by day), CAMERAS (cameras from data/08_vehicles/cameras.json).
Placement (seeded, deterministic) from element 3's road layout (data/03_roads/layout.json): India drives on the LEFT -
  the left carriageway of an alignment carries the +s traffic.  Moving traffic in lane centres on the main roads; parked
  cars against the kerb (0.25 m gap) on the side streets, facing their side's traffic; parked two-wheelers in angled rows.
  Every footprint is checked against element 3's surfaces (data/06_buildings/surfaces.npz): all footprint samples must be
  on carriageway / minor asphalt and none over a footpath or median; pitch / roll from the four wheel contacts; no two
  footprints overlap (oriented-box test, 0.6 m clearance for traffic, 0.5 m for parked); nothing within 7 m of a camera.
Writes data/08_vehicles/placements.json and master_report.json.
"""
import json
import math
import os
import random
import sys
import time

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
B = lambda n: os.path.join(ART, "blend", n)  # noqa
D8 = os.path.join(ART, "data", "08_vehicles")
T0 = time.time()
SEED = 8


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def coll(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(c)
    return c


# ============================================================================ linked context (read-only)
C_CTX = coll("CONTEXT_linked_elements_1_7")
with bpy.data.libraries.load(B("04_beach_sea.blend"), link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("E4R_Terrain", "E4_Sea", "E4_Beach", "E4_InlandWater",
                                                           "E4_Boats", "E1_Context_linked")]
    dst.worlds = ["W_Chennai_sky"]
    dst.objects = ["Sun_Chennai_1100"]
for c in dst.collections:
    C_CTX.children.link(c)
scene.world = dst.worlds[0]
C_LIT = coll("LIGHTS")
C_LIT.objects.link(dst.objects[0])
with bpy.data.libraries.load(B("02_napier_bridge.blend"), link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("BR_Deck", "BR_Structure", "BR_Arches", "BR_Railings", "BR_Lights")]
for c in dst.collections:
    C_CTX.children.link(c)
with bpy.data.libraries.load(B("03_roads.blend"), link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("RD_Asphalt", "RD_Markings", "RD_Kerbs", "RD_Footpaths",
                                                           "RD_Medians", "RD_Drainage", "RD_Bridges")]
for c in dst.collections:
    C_CTX.children.link(c)
with bpy.data.libraries.load(B("06_buildings.blend"), link=True, relative=True) as (src, dst):
    dst.collections = ["B6_Buildings"]
for c in dst.collections:
    C_CTX.children.link(c)
with bpy.data.libraries.load(B("07_dressing.blend"), link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("D7_Trees", "D7_Vegetation", "D7_Furniture", "D7_Poles_Cables",
                                                           "D7_Clutter", "D7_NightLights")]
    dst.worlds = ["W7_Chennai_night"]
night_src = None
for c in dst.collections:
    if c.name == "D7_NightLights":
        night_src = c
    else:
        C_CTX.children.link(c)
WORLD_NIGHT = dst.worlds[0]
WORLD_NIGHT.use_fake_user = True
C_NIGHT = coll("V8_NightLights")
if night_src:
    for o in night_src.objects:
        C_NIGHT.objects.link(o)
with bpy.data.libraries.load(B("08_vehicles.blend"), link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c.startswith("VH_")]
VH = {c.name[3:]: c for c in dst.collections}
log("linked elements 1-4, 6, 7 and the vehicle library:", sorted(VH))
C_TRAF = coll("V8_Traffic")
C_PARK = coll("V8_Parked")
C_CAM = coll("CAMERAS")

# ============================================================================ surfaces
S = np.load(os.path.join(ART, "data", "06_buildings", "surfaces.npz"))


def bvh(keys):
    T = np.concatenate([S[k] for k in keys if S[k].size]).astype(np.float64)
    return BVHTree.FromPolygons([tuple(p) for p in T.reshape(-1, 3)], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(T))])


DRIVE = bvh(("carriageway", "minor"))
OBST = bvh(("footpath", "median"))
ALLS = bvh(("carriageway", "minor", "footpath", "median", "bridge"))
log("BVH ready")


def hit(tree, x, y):
    h = tree.ray_cast(Vector((x, y, 90.0)), Vector((0, 0, -1)), 300.0)
    return None if h[0] is None else h[0].z


# ============================================================================ vehicle data
REP = json.load(open(os.path.join(D8, "library_report.json")))
SIZE = {k: (VH[k].get("length", REP[k]["size_m"][0]), VH[k].get("width", REP[k]["size_m"][1])) for k in VH}
CARS = {"veloster": 15, "nexon": 15, "camry": 9, "sedan_generic": 9, "q3": 7, "volvo_s90": 4, "landcruiser": 5,
        "taxi_escape": 11, "pickup": 6, "jeep": 2, "hatch_old": 2}
CARS = {k: v for k, v in CARS.items() if k in VH}
TWO = [k for k in ("moto_gd110", "moto_classic", "scooter_vespa") if k in VH]
# Chennai colour mix (linear rgb, metallic, weight): white / silver / grey dominate
PAINTS = [((0.80, 0.80, 0.79), 0.0, 24), ((0.85, 0.84, 0.80), 0.25, 8), ((0.56, 0.57, 0.58), 0.8, 18),
          ((0.30, 0.31, 0.32), 0.75, 12), ((0.12, 0.12, 0.13), 0.7, 5), ((0.025, 0.025, 0.028), 0.35, 8),
          ((0.30, 0.012, 0.01), 0.5, 7), ((0.14, 0.008, 0.008), 0.6, 3), ((0.05, 0.10, 0.25), 0.7, 6),
          ((0.12, 0.20, 0.36), 0.6, 3), ((0.33, 0.27, 0.19), 0.6, 3), ((0.10, 0.12, 0.10), 0.5, 2),
          ((0.55, 0.18, 0.03), 0.4, 1)]
rng = random.Random(SEED)


def pick(d):
    ks, ws = zip(*d.items())
    return rng.choices(ks, ws)[0]


def paint_for(key):
    if key == "taxi_escape":
        return (0.82, 0.82, 0.80), 0.0
    if key == "pickup":
        return rng.choice([((0.80, 0.80, 0.79), 0.0), ((0.56, 0.57, 0.58), 0.7), ((0.05, 0.10, 0.25), 0.5)])
    c, m, _ = rng.choices(PAINTS, [p[2] for p in PAINTS])[0]
    j = rng.uniform(0.96, 1.04)
    return tuple(min(1.0, v * j) for v in c), m


# ============================================================================ cameras (eyes are kept clear of vehicles)
CAMS = json.load(open(os.path.join(D8, "cameras.json")))
EYES = []

# ============================================================================ layout
LAY = json.load(open(os.path.join(ART, "data", "03_roads", "layout.json")))
AL = LAY["alignments"]
JXY = [Vector(j["xy"]) for j in LAY["junctions"]]
CROSS = {}
for c in LAY["crossings"]:
    CROSS.setdefault(c["al"], []).append((c["s0"], c["s1"]))


def lanes_at(spec, s):
    if isinstance(spec, list):
        n = spec[0][1]
        for s0, v in spec:
            if s >= s0:
                n = v
        return n
    return spec


def frame(a, s):
    sv = a["s"]
    i = int(np.clip(np.searchsorted(sv, s), 1, len(sv) - 1))
    t = (s - sv[i - 1]) / max(sv[i] - sv[i - 1], 1e-6)
    P = Vector(a["P"][i - 1]).lerp(Vector(a["P"][i]), t)
    T = (Vector(a["P"][i]) - Vector(a["P"][i - 1])).normalized()
    N = Vector((-T.y, T.x))
    return P, T, N, a["med"][i], a["edgeL"][i], a["edgeR"][i]


for c in CAMS:      # cameras on the road median: eye on the median, looking ahead along the carriageway
    if c.get("dyn") == "road":
        P, T, N, med, eL, eR = frame(AL[c["al"]], c["s"])
        P2, T2, N2, med2, eL2, eR2 = frame(AL[c["al"]], c["s"] + c["ahead"])
        e = P + N * c.get("off", 0.0)
        t = P2 + N2 * (med2 / 2 + 3.5)
        c["eye"], c["target"] = [e.x, e.y], [t.x, t.y, None]
    if "eye" in c:
        EYES.append(Vector(c["eye"]))


def obb(cx, cy, yaw, L, W):
    c, s = math.cos(yaw), math.sin(yaw)
    ax, ay = Vector((c, s)), Vector((-s, c))
    ctr = Vector((cx, cy))
    return ctr, ax, ay, L / 2, W / 2


def overlap(A, Bx, pad):
    ca, axa, aya, la, wa = A
    cb, axb, ayb, lb, wb = Bx
    d = cb - ca
    for ax in (axa, aya, axb, ayb):
        ra = (la + pad / 2) * abs(axa.dot(ax)) + (wa + pad / 2) * abs(aya.dot(ax))
        rb = (lb + pad / 2) * abs(axb.dot(ax)) + (wb + pad / 2) * abs(ayb.dot(ax))
        if abs(d.dot(ax)) > ra + rb:
            return False
    return True


GRID = {}


def free(box, pad):
    c = box[0]
    gx, gy = int(c.x // 10), int(c.y // 10)
    for i in range(gx - 1, gx + 2):
        for j in range(gy - 1, gy + 2):
            for other in GRID.get((i, j), []):
                if overlap(box, other, pad):
                    return False
    return True


def add_box(box):
    c = box[0]
    GRID.setdefault((int(c.x // 10), int(c.y // 10)), []).append(box)


def footprint_ok(cx, cy, yaw, L, W, two_wheeler=False):
    """all samples on drivable asphalt, none over footpath / median; returns (z, pitch, roll) or None"""
    c, s = math.cos(yaw), math.sin(yaw)
    pts = []
    for fx in (-0.5, -0.25, 0.0, 0.25, 0.5):
        for fy in (-0.5, 0.0, 0.5):
            lx, ly = fx * (L - 0.06), fy * (W - 0.06)
            pts.append((cx + c * lx - s * ly, cy + s * lx + c * ly))
    for x, y in pts:
        if hit(DRIVE, x, y) is None:
            return None
        zo = hit(OBST, x, y)
        if zo is not None:
            return None
    wx, wy = 0.36 * L, (0.40 * W if not two_wheeler else 0.0)
    zs = {}
    for k, (lx, ly) in {"fl": (wx, wy), "fr": (wx, -wy), "rl": (-wx, wy), "rr": (-wx, -wy)}.items():
        zs[k] = hit(DRIVE, cx + c * lx - s * ly, cy + s * lx + c * ly)
        if zs[k] is None:
            return None
    zf, zr = (zs["fl"] + zs["fr"]) / 2, (zs["rl"] + zs["rr"]) / 2
    zl, zrt = (zs["fl"] + zs["rl"]) / 2, (zs["fr"] + zs["rr"]) / 2
    if max(zs.values()) - min(zs.values()) > 0.25:
        return None
    pitch = math.atan2(zf - zr, 2 * wx)
    roll = math.atan2(zl - zrt, 2 * wy) if wy else 0.0
    return (sum(zs.values()) / 4.0 + 0.004, pitch, roll)


def near_eye(x, y, r=7.0):
    return any((Vector((x, y)) - e).length < r for e in EYES)


def near_junction(x, y, r):
    return any((Vector((x, y)) - j).length < r for j in JXY)


PLACED = []


def place(key, x, y, yaw, role, pad, two_wheeler=False):
    L, W = SIZE[key]
    if near_eye(x, y):
        return False
    box = obb(x, y, yaw, L, W)
    if not free(box, pad):
        return False
    fp = footprint_ok(x, y, yaw, L, W, two_wheeler)
    if fp is None:
        return False
    z, pitch, roll = fp
    add_box(box)
    col, met = paint_for(key)
    PLACED.append({"key": key, "role": role, "xy": [round(x, 3), round(y, 3)], "z": round(z, 4),
                   "yaw": round(yaw, 5), "pitch": round(pitch, 5), "roll": round(roll, 5), "paint": [round(v, 4) for v in col],
                   "metal": met, "dirt": round(rng.uniform(0.12, 0.75) if role == "traffic" else rng.uniform(0.25, 0.95), 3),
                   "plate_idx": rng.randrange(32)})
    return True


def excluded(al, s, pad):
    for s0, s1 in CROSS.get(al, []):
        if s0 - pad < s < s1 + pad:
            return True
    return False


# ---------------------------------------------------------------- moving traffic, lane centres, LEFT-hand traffic
MAIN = ["K", "R", "WALL", "SIVA", "VARUNA", "ADAMS", "VHR", "MU", "RNORTH", "RNB", "RNE", "RSB", "SL", "MW", "ME", "RN1",
        "RSN", "L9", "SVC_E", "RES1", "RES2"]
DENS = {"K": 1.0, "R": 0.9, "WALL": 1.0, "SIVA": 0.8, "VARUNA": 0.5, "ADAMS": 0.45, "VHR": 0.4, "RES1": 0.25,
        "RES2": 0.3, "SVC_E": 0.3}
n_try = 0
for seg in LAY["segments"]:
    al = seg["al"]
    if al not in MAIN or al not in AL:
        continue
    a = AL[al]
    info = a["info"] if isinstance(a["info"], dict) else {}
    ow = info.get("oneway", 0)
    dens = DENS.get(al, 0.6)
    s0 = seg["s0"] + (8.0 if seg["j0"] else 2.0)
    s1 = seg["s1"] - (14.0 if seg["j1"] else 2.0)
    for direction in ((1, -1) if not ow else (ow,)):
        nl = lanes_at(info.get("lanes_l" if direction > 0 or ow else "lanes_r", 1), s0) if not ow else \
            lanes_at(info.get("lanes_l", 2), s0)
        for lane in range(max(nl, 1)):
            # queue-like clusters: gaps 3-9 m inside a platoon, 25-90 m between platoons
            s = s0 + rng.uniform(0, 20) if direction > 0 else s1 - rng.uniform(0, 20)
            platoon = rng.randint(2, 6)
            while s0 <= s <= s1:
                key = pick(CARS)
                L, W = SIZE[key]
                P, T, N, med, eL, eR = frame(a, s)
                n_here = lanes_at(info.get("lanes_l" if direction > 0 else "lanes_r", nl), s) if not ow else \
                    lanes_at(info.get("lanes_l", 2), s)
                if lane < n_here and not excluded(al, s, 3.0 + L / 2) and rng.random() < dens:
                    if ow:
                        w = (eL - eR) / n_here
                        off = eR + (lane + 0.5) * w
                        if ow < 0:
                            off = eL - (lane + 0.5) * w
                    elif direction > 0:
                        w = (eL - med / 2) / n_here
                        off = med / 2 + (lane + 0.5) * w
                    else:
                        w = (-eR - med / 2) / n_here
                        off = -(med / 2 + (lane + 0.5) * w)
                    off += rng.uniform(-0.18, 0.18)
                    pos = P + N * off
                    yaw = math.atan2(T.y, T.x) + (0.0 if direction > 0 else math.pi) + math.radians(rng.uniform(-1.2, 1.2))
                    n_try += 1
                    place(key, pos.x, pos.y, yaw, "traffic", 0.6)
                platoon -= 1
                gap = rng.uniform(3.0, 9.0) if platoon > 0 else rng.uniform(25.0, 90.0)
                if platoon <= 0:
                    platoon = rng.randint(2, 6)
                s += direction * (L + gap)
log("traffic tries", n_try, "placed", sum(1 for p in PLACED if p["role"] == "traffic"))

# ---------------------------------------------------------------- parked: side streets, both kerbs, facing their traffic
PARK = {"ADAMS": 0.75, "VHR": 0.7, "RES1": 0.8, "RES2": 0.85, "VARUNA": 0.55, "SVC_E": 0.6, "WALL": 0.25}
PARKCARS = dict(CARS)
if "covered_car" in VH:
    PARKCARS["covered_car"] = 7
for seg in LAY["segments"]:
    al = seg["al"]
    if al not in PARK or al not in AL:
        continue
    a = AL[al]
    s0 = seg["s0"] + (12.0 if seg["j0"] else 3.0)
    s1 = seg["s1"] - (12.0 if seg["j1"] else 3.0)
    for side in (1, -1):
        s = s0 + rng.uniform(0, 6)
        while s < s1:
            P, T, N, med, eL, eR = frame(a, s)
            if rng.random() < 0.22 and TWO:
                # a row of parked two-wheelers, angled ~65 deg to the kerb, rear wheel to the kerb
                n = rng.randint(2, 6)
                for k in range(n):
                    key = rng.choice(TWO)
                    L, W = SIZE[key]
                    ss = s + k * 0.95
                    if ss > s1 or excluded(al, ss, 4.0):
                        break
                    P, T, N, med, eL, eR = frame(a, ss)
                    ang = math.radians(rng.uniform(58, 72))
                    kerb = eL if side > 0 else eR
                    depth = L * math.sin(ang) / 2 + 0.25
                    pos = P + N * (kerb - side * depth)
                    base = math.atan2(T.y, T.x) + (0.0 if side > 0 else math.pi)
                    yaw = base - side * ang + math.pi if side > 0 else base + ang + math.pi
                    yaw = math.atan2(-N.y * side, -N.x * side)            # nose away from the kerb ...
                    yaw += (ang - math.pi / 2) * (1 if side > 0 else -1)  # ... swung towards the traffic direction
                    place(key, pos.x, pos.y, yaw, "parked_2w", 0.12, two_wheeler=True)
                s += n * 0.95 + rng.uniform(1.0, 3.0)
                continue
            key = pick(PARKCARS)
            L, W = SIZE[key]
            if rng.random() < PARK[al] and not excluded(al, s + L / 2, 5.0 + L / 2) \
                    and not near_junction(P.x, P.y, 14.0):
                kerb = eL if side > 0 else eR
                pos = P + T * (side * L / 2) + N * (kerb - side * (W / 2 + 0.25 + rng.uniform(0, 0.12)))
                yaw = math.atan2(T.y, T.x) + (0.0 if side > 0 else math.pi) + math.radians(rng.uniform(-1.5, 1.5))
                place(key, pos.x, pos.y, yaw, "parked", 0.5)
            s += L + rng.uniform(0.8, 3.5) + (rng.uniform(6, 25) if rng.random() < 0.18 else 0.0)
log("parked", sum(1 for p in PLACED if p["role"].startswith("parked")))

# ============================================================================ instances + night lights
for i, p in enumerate(PLACED):
    e = bpy.data.objects.new(f"V8_{p['role']}_{p['key']}_{i:03d}", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = VH[p["key"]]
    e.location = (p["xy"][0], p["xy"][1], p["z"])
    e.rotation_mode = "XYZ"
    e.rotation_euler = (p["roll"], -p["pitch"], p["yaw"])
    e["paint"] = p["paint"]
    e["metal"] = float(p["metal"])
    e["dirt"] = float(p["dirt"])
    e["paint_on"] = 1.0
    e["plate_idx"] = float(p["plate_idx"])
    (C_TRAF if p["role"] == "traffic" else C_PARK).objects.link(e)
    if p["role"] == "traffic":
        L, W = SIZE[p["key"]]
        M = e.matrix_world.copy()
        e.matrix_world = M
        for side in (-1, 1):
            hd = bpy.data.lights.new(f"V8_head_{i:03d}_{side}", "SPOT")
            hd.energy = 60.0
            hd.spot_size = math.radians(55)
            hd.spot_blend = 0.6
            hd.shadow_soft_size = 0.06
            hd.color = (1.0, 0.95, 0.86)
            ho = bpy.data.objects.new(hd.name, hd)
            ho.parent = e
            ho.location = (L / 2 - 0.15, side * (W / 2 - 0.35), 0.72)
            ho.rotation_euler = (0, math.radians(-90 - 6), 0)   # spot -Z -> +X, tipped 6 deg down
            C_NIGHT.objects.link(ho)
            tl = bpy.data.lights.new(f"V8_tail_{i:03d}_{side}", "POINT")
            tl.energy = 1.5
            tl.shadow_soft_size = 0.05
            tl.color = (1.0, 0.05, 0.02)
            to = bpy.data.objects.new(tl.name, tl)
            to.parent = e
            to.location = (-L / 2 - 0.03, side * (W / 2 - 0.25), 0.85)
            C_NIGHT.objects.link(to)


# ============================================================================ cameras
def cam(c):
    cd = bpy.data.cameras.new(c["name"])
    cd.lens = c["lens"]
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 20000
    ob = bpy.data.objects.new(c["name"], cd)
    x, y = c["eye"]
    if c.get("z_abs") is not None:
        z = c["z_abs"]
    else:
        zg = hit(ALLS, x, y)
        z = (zg if zg is not None else 1.0) + c.get("eye_h", 1.6)
    ob.location = (x, y, z)
    t = c["target"]
    if len(t) > 2 and t[2] is not None:
        tz = t[2]
    else:
        zt = hit(ALLS, t[0], t[1])
        tz = (zt if zt is not None else z - c.get("eye_h", 1.6)) + c.get("target_h", c.get("eye_h", 1.6)) + c.get("target_dz", 0.0)
    ob.rotation_euler = (Vector((t[0], t[1], tz)) - ob.location).to_track_quat("-Z", "Y").to_euler()
    if c.get("exposure_offset"):
        ob["exposure_offset"] = c["exposure_offset"]
    C_CAM.objects.link(ob)
    return ob


def closeup(c):
    """front 3/4 of a parked car from the carriageway side (car frame: +X front, kerb on +Y)"""
    for key in c["keys"]:
        for p in PLACED:
            if p["key"] != key or p["role"] != "parked":
                continue
            yaw = p["yaw"]
            cs, sn = math.cos(yaw), math.sin(yaw)
            L, W = SIZE[key]
            lx, ly = L / 2 + 2.6, -W / 2 - 2.2
            ex, ey = p["xy"][0] + cs * lx - sn * ly, p["xy"][1] + sn * lx + cs * ly
            if hit(DRIVE, ex, ey) is None:
                continue
            pt = Vector((ex, ey))
            if any(abs((pt - b[0]).dot(b[1])) < b[3] + 0.8 and abs((pt - b[0]).dot(b[2])) < b[4] + 0.8
                   for cell in GRID.values() for b in cell):
                continue
            c["eye"] = [ex, ey]
            c["target"] = [p["xy"][0] + cs * 0.3, p["xy"][1] + sn * 0.3, p["z"] + 0.75]
            c["eye_h"] = 1.15
            c["picked"] = f"{key} at {p['xy']}"
            return True
    return False


for c in CAMS:
    if c.get("dyn") == "closeup" and not closeup(c):
        log("no close-up car found for", c["name"])
        continue
    cam(c)
    log("camera", c["name"], [round(v, 1) for v in c["eye"]], c.get("picked", ""))
scene.camera = C_CAM.objects[0]

# ============================================================================ render settings (as elements 6 / 7)
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "GPU"
cy.samples = 160
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.01
cy.sample_clamp_indirect = 10.0
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.max_bounces = 10
cy.diffuse_bounces = 3
cy.glossy_bounces = 4
cy.transmission_bounces = 10
cy.volume_bounces = 1
cy.transparent_max_bounces = 24
cy.caustics_reflective = False
cy.caustics_refractive = False
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Base Contrast"
scene.view_settings.exposure = -0.8
# night lights excluded by day (08_render.py switches them for cameras named *night*)
for lc in bpy.context.view_layer.layer_collection.children:
    if lc.name == "V8_NightLights":
        lc.exclude = True
json.dump(PLACED, open(os.path.join(D8, "placements.json"), "w"))
cnt = {}
for p in PLACED:
    cnt.setdefault(p["role"], {}).setdefault(p["key"], 0)
    cnt[p["role"]][p["key"]] += 1
json.dump({"counts": cnt, "total": len(PLACED), "traffic_tries": n_try}, open(os.path.join(D8, "master_report.json"), "w"), indent=1)
log("counts", cnt)
bpy.ops.wm.save_as_mainfile(filepath=B("00_slice_master.blend"), relative_remap=True)
log("saved")
