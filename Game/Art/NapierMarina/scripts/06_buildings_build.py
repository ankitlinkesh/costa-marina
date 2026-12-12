"""Project A - Napier-Marina slice, element 6 (ordinary buildings) -> blend/06_buildings.blend

Run headless (after 06_buildings_prep_blender.py and 06_buildings_plan.py; signs from 06_buildings_signs.py):
    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python scripts/06_buildings_build.py

Elements 1-4 are LINKED read-only for context (element-4 render terrain, sea, beach; element-3 roads; element-2 bridge;
the element-4 world + sun).  Never edited.

Collections
    B6_Buildings/<style>   one mesh per building (shell, chajjas, balconies, parapets, shutters, signs, plinth / forecourt)
                           + collection-instance empties for windows, doors, tanks, AC units, shop interiors
    B6_Modules (hidden)    instanced module sources (windows W_*, doors D_*, tanks T_*, shop interiors S_*, AC units)
    LANDMARK_PLOTS (hidden) element-5 plots kept empty: War Memorial, Chepauk Palace, Senate House, Presidency College
    CAMERAS                element-6 cameras
"""
import importlib.util
import json
import math
import os
import random
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("e6lib", os.path.join(HERE, "06_buildings_lib.py"))
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
MB, ART, D6 = L.MB, L.ART, L.D6
T0 = time.time()
BLEND6 = os.path.join(ART, "blend", "06_buildings.blend")
PLAN = json.load(open(os.path.join(D6, "plan.json")))
ONLY = None                                  # debug: restrict to lots within a box (x0, y0, x1, y1)
if "--only" in sys.argv:
    ONLY = [float(v) for v in sys.argv[sys.argv.index("--only") + 1].split(",")]
MODERN = []                                  # --modern WALL,... or all: lots on these roads get the redesigned styles (06_buildings_modern.py)
if "--modern" in sys.argv:
    MODERN = sys.argv[sys.argv.index("--modern") + 1].split(",")
if "--out" in sys.argv:                    # save to another file (look tests) instead of blend/06_buildings.blend
    BLEND6 = os.path.join(ART, "blend", sys.argv[sys.argv.index("--out") + 1])
REPORT = {"styles": {}, "tris": {}, "modules": {}}


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"


def coll(name, parent=None, hide=False):
    c = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(c)
    if hide:
        c.hide_render = True
        c.hide_viewport = True
    return c


# ============================================================================ context: elements 1-4 (linked, read-only)
B2 = os.path.join(ART, "blend", "02_napier_bridge.blend")
B3 = os.path.join(ART, "blend", "03_roads.blend")
B4 = os.path.join(ART, "blend", "04_beach_sea.blend")
with bpy.data.libraries.load(B4, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("E4R_Terrain", "E4_Sea", "E4_Beach", "E4_InlandWater",
                                                           "E4_Boats", "E1_Context_linked")]
    dst.worlds = ["W_Chennai_sky"]
    dst.objects = ["Sun_Chennai_1100"]
C_CTX = coll("CONTEXT_linked_elements_1_4")
for c in dst.collections:
    C_CTX.children.link(c)
scene.world = dst.worlds[0]
C_LIT = coll("LIGHTS")
C_LIT.objects.link(dst.objects[0])
with bpy.data.libraries.load(B2, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("BR_Deck", "BR_Structure", "BR_Arches", "BR_Railings", "BR_Lights")]
for c in dst.collections:
    C_CTX.children.link(c)
with bpy.data.libraries.load(B3, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("RD_Asphalt", "RD_Markings", "RD_Kerbs", "RD_Footpaths",
                                                           "RD_Medians", "RD_Drainage", "RD_Bridges")]
for c in dst.collections:
    C_CTX.children.link(c)
log("linked elements 1-4")

C_B = coll("B6_Buildings")
C_MOD = coll("B6_Modules", hide=True)
C_LM = coll("LANDMARK_PLOTS", hide=True)
C_CAM = coll("CAMERAS")
STYLE_C = {s: coll("B6_" + s, C_B) for s in ("shop", "res", "inst", "colonial", "heritage")}

# surface BVH (element 2/3 triangles) for footpath heights
S = np.load(os.path.join(D6, "surfaces.npz"))
TRI = np.concatenate([S[k] for k in ("carriageway", "footpath", "median", "minor", "bridge")]).astype(np.float64)
BVH = BVHTree.FromPolygons([tuple(p) for p in TRI.reshape(-1, 3)], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(TRI))])
del TRI
log("surface BVH ready")


def surf_z(x, y):
    hit = BVH.ray_cast(Vector((x, y, 80.0)), Vector((0, 0, -1)), 200.0)
    return None if hit[0] is None else hit[0].z


# ============================================================================ materials
PAINTS0 = [(0.88, 0.80, 0.52), (0.64, 0.79, 0.66), (0.60, 0.74, 0.84), (0.88, 0.62, 0.56), (0.72, 0.67, 0.82),
          (0.90, 0.86, 0.74), (0.92, 0.70, 0.46), (0.74, 0.82, 0.52), (0.48, 0.74, 0.74), (0.88, 0.88, 0.84),
          (0.70, 0.70, 0.67), (0.94, 0.76, 0.62), (0.80, 0.86, 0.90), (0.95, 0.90, 0.60), (0.86, 0.72, 0.80),
          (0.62, 0.70, 0.58), (0.90, 0.89, 0.85), (0.86, 0.84, 0.78), (0.80, 0.80, 0.77), (0.92, 0.88, 0.76),
          (0.84, 0.80, 0.70), (0.93, 0.92, 0.89), (0.74, 0.74, 0.72), (0.88, 0.84, 0.66)]
INST_PAINTS = [(0.90, 0.87, 0.76), (0.92, 0.90, 0.84), (0.90, 0.84, 0.62), (0.86, 0.86, 0.82)]
COL_PAINTS = [(0.86, 0.66, 0.36), (0.90, 0.80, 0.58), (0.80, 0.52, 0.40)]


def _fade(c, k=0.18):
    g = sum(c) / 3
    return tuple(min(1.0, (v * (1 - k) + g * k) * 0.96) for v in c)


PAINTS = [_fade(c) for c in PAINTS0]
TRIMS = [(0.93, 0.92, 0.88), (0.95, 0.94, 0.90), (0.80, 0.80, 0.78)]

MAT = {
    "wall": L.plaster_material("M6_Plaster", "paint"),
    "trim": L.plaster_material("M6_Trim", "trim", peel_amt=0.03, mould=0.8),
    "raw": L.textured("M6_RawConcrete", "plaster_grey_04", 1.5, (0.85, 0.85, 0.83), ao_grime=0.8),
    "roof": L.textured("M6_RoofDeck", "concrete_floor_worn_001", 3.0, (0.78, 0.76, 0.72), rough_add=0.1),
    "floor": L.textured("M6_Forecourt", "concrete_floor_worn_001", 3.0, (0.82, 0.80, 0.76), ao_grime=0.6),
    "brick": L.textured("M6_RedBrick", "large_red_bricks", 2.0, (0.92, 0.80, 0.74), ao_grime=0.7),
    "shutter": L.textured("M6_Shutter", "painted_metal_shutter", 2.0, metal=0.0, rough_add=0.05,
                          rnd_tints=[(0.62, 0.63, 0.62), (0.45, 0.52, 0.62), (0.40, 0.55, 0.45), (0.55, 0.30, 0.25),
                                     (0.70, 0.70, 0.66), (0.30, 0.38, 0.55), (0.66, 0.60, 0.40)],
                          rust="rusted_shutter", ao_grime=0.6),
    "sheet": L.textured("M6_SheetRoof", "rusty_corrugated_iron", 2.0, (0.9, 0.9, 0.9)),
    "glass": L.glass_material(),
    "frame": L.flat("M6_WindowFrame", (0.3, 0.3, 0.3), 0.45, noise_dirt=0.5,
                    rnd_tints=[(0.16, 0.36, 0.26), (0.20, 0.30, 0.50), (0.45, 0.30, 0.18), (0.30, 0.30, 0.30),
                               (0.80, 0.80, 0.76), (0.12, 0.12, 0.12), (0.55, 0.15, 0.12)]),
    "grille": L.flat("M6_Grille", (0.1, 0.1, 0.1), 0.5, metal=0.3, noise_dirt=0.7,
                     rnd_tints=[(0.10, 0.10, 0.10), (0.18, 0.30, 0.22), (0.16, 0.22, 0.40), (0.55, 0.55, 0.52),
                                (0.30, 0.18, 0.10), (0.12, 0.12, 0.12)]),
    "alu": L.flat("M6_Aluminium", (0.72, 0.72, 0.70), 0.35, metal=0.8, noise_dirt=0.4),
    "wood": L.textured("M6_WoodDoor", "weathered_planks", 2.0, (0.75, 0.48, 0.30), rough_add=0.05,
                       rnd_tints=[(0.50, 0.30, 0.16), (0.35, 0.22, 0.12), (0.25, 0.40, 0.30), (0.40, 0.28, 0.18),
                                  (0.55, 0.38, 0.22)]),
    "louvre": L.textured("M6_Louvre", "weathered_planks", 1.5, (0.40, 0.62, 0.42), rough_add=0.05),
    "tank": L.flat("M6_TankBlack", (0.035, 0.035, 0.035), 0.55, noise_dirt=1.0, spec=0.45),
    "tank_w": L.flat("M6_TankFaded", (0.62, 0.64, 0.62), 0.6, noise_dirt=1.0),
    "pvc": L.flat("M6_PVC", (0.55, 0.56, 0.55), 0.45, noise_dirt=0.8),
    "metal": L.flat("M6_MetalGrey", (0.40, 0.41, 0.41), 0.5, metal=0.6, noise_dirt=0.6),
    "dark": L.flat("M6_InteriorDark", (0.06, 0.055, 0.05), 0.8),
    "shelf": None,     # packaged goods: built below (printed-cardboard detail x per-box colour)
    "intwall": L.flat("M6_InteriorWall", (0.78, 0.80, 0.76), 0.8, noise_dirt=0.6),
    "cable": L.flat("M6_Cable", (0.02, 0.02, 0.02), 0.45),
    "railblack": L.flat("M6_RailingBlack", (0.03, 0.03, 0.03), 0.45, metal=0.4, noise_dirt=0.5),
    "cloth": L.flat("M6_Cloth", (0.5, 0.5, 0.5), 0.85, per_island=True,
                    rnd_tints=[(0.75, 0.10, 0.15), (0.95, 0.75, 0.15), (0.15, 0.35, 0.70), (0.92, 0.92, 0.90),
                               (0.20, 0.55, 0.35), (0.85, 0.40, 0.60), (0.55, 0.20, 0.55), (0.95, 0.55, 0.20),
                               (0.10, 0.10, 0.12), (0.60, 0.75, 0.90)]),
    "tube": L.flat("M6_TubeLight", (0.9, 0.95, 1.0), 0.3, emit=(0.92, 0.97, 1.0), emit_str=60.0),
    "granite": L.textured("M6_Granite", "granite_tile_04", 2.0, (0.9, 0.9, 0.9)),
    "dish": L.flat("M6_DishWhite", (0.82, 0.82, 0.80), 0.4, noise_dirt=0.7),
}
def goods_material():
    """shop goods: Poly Haven cardboard_box_01 print detail (CC0) at 0.35 m, multiplied by a per-box colour
    (Random Per Island), slight gloss variation (plastic-wrapped packs)"""
    mat = bpy.data.materials.new("M6_ShelfGoods")
    b = L.NB(mat)
    tc = b.node("ShaderNodeTexCoord")
    isl = b.node("ShaderNodeNewGeometry").outputs["Random Per Island"]
    uv = b.vadd(b.vscale(tc.outputs["UV"], 1 / 0.35), (0.0, 0.0, 0.0))
    off = b.node("ShaderNodeCombineXYZ")
    b.link(b.math("MULTIPLY", isl, 7.31), off.inputs[0])
    b.link(b.math("MULTIPLY", isl, 3.17), off.inputs[1])
    vm = b.node("ShaderNodeVectorMath", operation="ADD")
    b.link(uv, vm.inputs[0])
    b.link(off.outputs[0], vm.inputs[1])
    d = b.tex(os.path.join(L.PHM, "cardboard_box_01", "textures", "cardboard_box_01_diff_2k.jpg"), vm.outputs[0])
    ramp = b.node("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    cols = [(0.85, 0.25, 0.18), (0.95, 0.80, 0.35), (0.25, 0.45, 0.80), (0.95, 0.95, 0.92), (0.35, 0.65, 0.35),
            (0.90, 0.50, 0.25), (0.95, 0.65, 0.75), (0.75, 0.62, 0.45), (0.25, 0.25, 0.30), (1.0, 0.92, 0.75)]
    els = ramp.color_ramp.elements
    while len(els) < len(cols):
        els.new(0.5)
    for i, c in enumerate(cols):
        els[i].position = i / len(cols)
        els[i].color = L.srgb(c) + (1,)
    b.link(isl, ramp.inputs[0])
    col = b.mix(0.65, d.outputs["Color"], b.mix(1.0, d.outputs["Color"], ramp.outputs[0], "MULTIPLY"))
    col = b.mix(0.5, col, ramp.outputs[0], "OVERLAY")
    sh = b.bsdf(col, b.mixf(isl, 0.35, 0.8), spec=0.5)
    b.out(sh.outputs[0])
    return mat


MAT["shelf"] = goods_material()
SIGN_DIR = os.path.join(D6, "signs")
SIGNS = [L.sign_material(os.path.join(SIGN_DIR, f)) for f in sorted(os.listdir(SIGN_DIR)) if f.endswith(".png")]
for i, sm in enumerate(SIGNS):
    MAT[f"sign{i}"] = sm
log("materials", len(MAT))


# ============================================================================ modules (instanced)
def module(name, mb, mats=None, uv_scale=1.0):
    me = mb.build(name, MAT if mats is None else mats, uv_scale)
    ob = bpy.data.objects.new(name, me)
    c = bpy.data.collections.new("MOD_" + name)
    C_MOD.children.link(c)
    c.objects.link(ob)
    REPORT["modules"][name] = len(me.polygons)
    return c


def window_mb(w, h, kind):
    """window module, local: x in [-w/2, w/2], z in [0, h] (sill to head), wall face y = 0 (outside is -y)"""
    m = MB()
    fy0, fy1, fw = 0.07, 0.13, 0.05
    fr = "alu" if kind == "alu" else "frame"
    m.box(-w / 2, w / 2, fy0, fy1, 0, fw, fr)
    m.box(-w / 2, w / 2, fy0, fy1, h - fw, h, fr)
    m.box(-w / 2, -w / 2 + fw, fy0, fy1, 0, h, fr)
    m.box(w / 2 - fw, w / 2, fy0, fy1, 0, h, fr)
    npan = 2 if w < 1.4 else 3
    if kind == "alu":
        npan = 2
    xs = np.linspace(-w / 2, w / 2, npan + 1)
    for x in xs[1:-1]:
        m.box(x - 0.025, x + 0.025, fy0, fy1, 0, h, fr)
    zt = h * 0.74 if kind in ("box", "vert", "boxout") else h
    if zt < h:
        m.box(-w / 2, w / 2, fy0, fy1, zt - 0.025, zt + 0.025, fr)
    # glass, with the open casement on some windows (one pane swung out 70 deg)
    m.face([(-w / 2 + fw, 0.10, fw), (w / 2 - fw, 0.10, fw), (w / 2 - fw, 0.10, h - fw), (-w / 2 + fw, 0.10, h - fw)], "glass")
    if kind == "box" or kind == "vert":
        # MS grille flush with the wall face: vertical square bars + 3 flat bands (reference bldg_*, street_01)
        gy0, gy1 = 0.005, 0.02
        n = max(3, int(w / 0.11))
        for x in np.linspace(-w / 2 + 0.06, w / 2 - 0.06, n):
            m.box(x - 0.007, x + 0.007, gy0, gy1, 0.02, h - 0.02, "grille")
        for z in ([0.03, h * 0.5, h - 0.05] if kind == "vert" else list(np.arange(0.03, h - 0.02, 0.22))):
            m.box(-w / 2 + 0.02, w / 2 - 0.02, gy0 - 0.004, gy1, z, z + 0.035, "grille")
        if kind == "box":   # decorative diamond in the middle band
            cx, cz, s = 0.0, h * 0.5, min(w, h) * 0.18
            for (xa, za, xb, zb) in ((-s, 0, 0, s), (0, s, s, 0), (s, 0, 0, -s), (0, -s, -s, 0)):
                ln = math.hypot(xb - xa, zb - za)
                ang = math.atan2(zb - za, xb - xa)
                q = MB()
                q.box(0, ln, gy0 - 0.003, gy1, -0.007, 0.007, "grille")
                ca, sa = math.cos(ang), math.sin(ang)
                for (x_, y_, z_) in q.v:
                    pass
                q.v = [(cx + xa + x_ * ca - z_ * sa, y_, cz + za + x_ * sa + z_ * ca) for (x_, y_, z_) in q.v]
                m.extend(q)
    elif kind == "boxout":
        # projecting box grille (0.28 m) with a sloped sheet hood
        dpt = 0.28
        n = max(3, int(w / 0.12))
        for x in np.linspace(-w / 2, w / 2, n):
            m.box(x - 0.008, x + 0.008, -dpt, -dpt + 0.016, 0, h, "grille")
        for yy in np.linspace(-dpt, 0, 4):
            for xx in (-w / 2, w / 2):
                m.box(xx - 0.008, xx + 0.008, yy - 0.008, yy + 0.008, 0, h, "grille")
        for z in (0.0, h * 0.5, h):
            m.box(-w / 2, w / 2, -dpt, -dpt + 0.02, z - 0.012, z + 0.012, "grille")
            m.box(-w / 2 - 0.01, -w / 2 + 0.01, -dpt, 0, z - 0.012, z + 0.012, "grille")
            m.box(w / 2 - 0.01, w / 2 + 0.01, -dpt, 0, z - 0.012, z + 0.012, "grille")
        m.box(-w / 2 - 0.02, w / 2 + 0.02, -dpt - 0.02, 0, -0.03, 0.0, "grille")
        m.face([(-w / 2 - 0.05, -dpt - 0.08, h + 0.04), (w / 2 + 0.05, -dpt - 0.08, h + 0.04), (w / 2 + 0.05, 0.0, h + 0.2),
                (-w / 2 - 0.05, 0.0, h + 0.2)], "sheet")
    elif kind == "louvre":
        # colonial: tall frame with two louvred leaves, half open (reference colonial_*, street_15)
        lw = w / 2 - fw
        for side in (-1, 1):
            ang = math.radians(25 if side < 0 else 60)
            hinge = side * (w / 2 - fw)
            leaf = MB()
            leaf.box(0, lw, -0.02, 0.02, 0.05, h - 0.05, "louvre", skip="")
            for z in np.arange(0.12, h - 0.1, 0.09):
                leaf.box(0.04, lw - 0.04, -0.04, -0.02, z, z + 0.05, "louvre")
            ca, sa = math.cos(ang), math.sin(ang)
            leaf.v = [(hinge - side * (x_ * ca), 0.06 - x_ * sa + y_, z_) for (x_, y_, z_) in leaf.v]
            m.extend(leaf)
    return m


WIN_SIZES = [(0.9, 1.2), (1.2, 1.35), (1.5, 1.35), (1.8, 1.35)]
WIN_KINDS = ["box", "vert", "alu", "boxout"]
WMOD = {}
for (w, h) in WIN_SIZES:
    for k in WIN_KINDS:
        WMOD[(w, h, k)] = module(f"W_{k}_{int(w * 100)}x{int(h * 100)}", window_mb(w, h, k))
WMOD[(1.2, 2.4, "louvre")] = module("W_louvre_120x240", window_mb(1.2, 2.4, "louvre"))
WMOD[(0.9, 0.9, "vert")] = module("W_vert_90x90", window_mb(0.9, 0.9, "vert"))
WMOD[(0.6, 0.6, "vert")] = module("W_vert_60x60", window_mb(0.6, 0.6, "vert"))


def door_mb(w, h, kind):
    m = MB()
    m.box(-w / 2, w / 2, 0.06, 0.12, h - 0.06, h, "frame")
    m.box(-w / 2, -w / 2 + 0.06, 0.06, 0.12, 0, h, "frame")
    m.box(w / 2 - 0.06, w / 2, 0.06, 0.12, 0, h, "frame")
    if kind == "wood":
        m.box(-w / 2 + 0.06, w / 2 - 0.06, 0.08, 0.12, 0, h - 0.06, "wood")
        for z in (0.35, 1.05, 1.7):
            m.box(-w / 2 + 0.15, w / 2 - 0.15, 0.065, 0.08, z, z + 0.45, "wood")
    elif kind == "glass":
        m.box(-w / 2 + 0.06, w / 2 - 0.06, 0.08, 0.12, 0, 0.9, "frame")
        m.face([(-w / 2 + 0.06, 0.10, 0.9), (w / 2 - 0.06, 0.10, 0.9), (w / 2 - 0.06, 0.10, h - 0.06),
                (-w / 2 + 0.06, 0.10, h - 0.06)], "glass")
        for x in np.linspace(-w / 2 + 0.1, w / 2 - 0.1, max(3, int(w / 0.12))):
            m.box(x - 0.007, x + 0.007, 0.0, 0.015, 0.0, h - 0.06, "grille")
    elif kind == "gate":   # collapsible steel gate in front of a dark passage
        m.box(-w / 2, w / 2, 1.2, 1.25, 0, h, "dark")
        for x in np.linspace(-w / 2 + 0.05, w / 2 - 0.05, max(4, int(w / 0.09))):
            m.box(x - 0.01, x + 0.01, 0.02, 0.05, 0.0, h - 0.06, "metal")
        for z in np.arange(0.2, h, 0.45):
            m.box(-w / 2, w / 2, 0.03, 0.04, z, z + 0.02, "metal")
    return m


DMOD = {k: module(f"D_{k}", door_mb(1.0, 2.2, k)) for k in ("wood", "glass", "gate")}


def tank_mb(kind):
    """roof water tanks: black 1000 l moulded tank (d 1.1 m, h 1.25 m) with ribs and lid; faded 500 l; on a stand"""
    m = MB()
    if kind in ("black", "faded"):
        mat = "tank" if kind == "black" else "tank_w"
        r, hh = (0.56, 1.25) if kind == "black" else (0.42, 0.95)
        m.box(-r - 0.05, r + 0.05, -r - 0.05, r + 0.05, 0.0, 0.08, "raw")           # concrete pad
        m.cyl(0, 0, 0.08, 0.10, r * 0.97, mat, 24)
        z = 0.10
        nb = 6
        for i in range(nb):
            z1 = 0.10 + hh * (i + 1) / nb
            m.cyl(0, 0, z, z1 - 0.03, r, mat, 24, caps=(False, False))
            m.cyl(0, 0, z1 - 0.03, z1, r * 1.02, mat, 24, caps=(False, False))
            z = z1
        m.cyl(0, 0, z, z + 0.16, r * 1.0, mat, 24, caps=(False, False), r1=r * 0.45)
        m.cyl(0, 0, z + 0.16, z + 0.22, r * 0.25, mat, 16)
        m.cyl(r * 0.7, 0, 0.4, 0.45, 0.03, "pvc", 8)
        m.cyl(r * 0.9, 0.0, 0.0, 0.43, 0.03, "pvc", 8)
    else:  # old RCC overhead tank on 4 legs
        m.box(-1.0, 1.0, -0.75, 0.75, 1.0, 2.2, "raw")
        for sx in (-0.85, 0.85):
            for sy in (-0.6, 0.6):
                m.box(sx - 0.12, sx + 0.12, sy - 0.12, sy + 0.12, 0, 1.0, "raw")
        m.box(-0.3, 0.3, -0.3, 0.3, 2.2, 2.3, "metal")
    return m


TMOD = {k: module(f"T_{k}", tank_mb(k)) for k in ("black", "faded", "rcc")}


def shop_int_mb(var):
    """shop interior behind an open shutter (3 m wide, 4 m deep, 2.9 m high, opening at y = 0)"""
    rr = random.Random(100 + var)
    m = MB()
    m.box(0, 3.0, 0, 4.0, -0.05, 0.0, "floor")
    m.box(0, 3.0, 4.0, 4.1, 0, 2.9, "intwall")
    m.box(-0.1, 0.0, 0, 4.0, 0, 2.9, "intwall")
    m.box(3.0, 3.1, 0, 4.0, 0, 2.9, "intwall")
    m.box(0, 3.0, 0, 4.0, 2.9, 3.0, "intwall")
    m.box(0.5, 2.5, 1.6, 1.65, 2.82, 2.86, "tube")
    m.box(0.5, 2.5, 3.0, 3.05, 2.82, 2.86, "tube")
    # shelves with goods on the back and side walls
    for (x0, x1, y0, y1) in ((0.1, 2.9, 3.55, 3.95), (0.05, 0.45, 0.6, 3.5), (2.55, 2.95, 0.6, 3.5)):
        for z in (0.3, 0.8, 1.3, 1.8, 2.3):
            m.box(x0, x1, y0, y1, z - 0.03, z, "wood")
            x = x0 + 0.02
            while x < x1 - 0.1:
                wx = rr.uniform(0.08, 0.3)
                hz = rr.uniform(0.15, 0.42)
                if (y1 - y0) < 0.5:
                    m.box(x, min(x + wx, x1), y0 + 0.03, y1 - 0.03, z, z + hz, "shelf")
                    x += wx + rr.uniform(0.0, 0.05)
                else:
                    break
        if (y1 - y0) >= 0.5:
            y = y0
            while y < y1 - 0.1:
                wy = rr.uniform(0.1, 0.35)
                for z in (0.3, 0.8, 1.3, 1.8):
                    m.box(x0 + 0.03, x1 - 0.03, y, min(y + wy, y1), z, z + rr.uniform(0.15, 0.4), "shelf")
                y += wy + 0.04
    # counter near the front
    if var % 3 != 2:
        m.box(0.6, 2.4, 0.5, 1.0, 0, 0.95, "wood")
        m.box(0.55, 2.45, 0.45, 1.05, 0.95, 1.0, "granite")
    return m


SMOD = [module(f"S_shop_interior_{v}", shop_int_mb(v)) for v in range(4)]

# Poly Haven air-conditioner outdoor units (CC0), two looks (clean / rusted)
acs = L.append_ph("exterior_aircon_unit")
ACMOD = []
for o in acs:
    o.location = (0, 0, 0)
    o.rotation_euler = (0, 0, 0)
    c = bpy.data.collections.new("MOD_AC_" + o.name)
    C_MOD.children.link(c)
    c.objects.link(o)
    ACMOD.append(c)
    REPORT["modules"]["AC_" + o.name] = len(o.data.polygons)
AC_BB = [Vector(v) for v in acs[0].bound_box]
AC_MIN = Vector((min(v.x for v in AC_BB), min(v.y for v in AC_BB), min(v.z for v in AC_BB)))
AC_MAX = Vector((max(v.x for v in AC_BB), max(v.y for v in AC_BB), max(v.z for v in AC_BB)))
log("modules built", len(REPORT["modules"]), "AC bbox", tuple(round(v, 2) for v in AC_MIN), tuple(round(v, 2) for v in AC_MAX))


# ============================================================================ buildings
def inst(c, mw, parent_coll, name):
    e = bpy.data.objects.new(name, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = c
    e.matrix_world = mw
    e.empty_display_size = 0.3
    parent_coll.objects.link(e)
    return e


def local_frame(lot):
    q = np.array(lot["quad"], float)
    p0, p1, p3 = q[0], q[1], q[3]
    t = p1 - p0
    W = float(np.linalg.norm(t))
    t /= W
    nv = p3 - p0
    D = float(np.linalg.norm(nv))
    nv /= D
    if t[0] * nv[1] - t[1] * nv[0] < 0:     # keep x (along the front) x y (into the lot) = +z
        p0 = q[1]
        t = -t
    return p0, t, nv, W, D


def pick(rng, items, weights=None):
    return rng.choices(items, weights=weights, k=1)[0]


def openings_for_floor(rng, bays, kind, floor, h_floor, style):
    """list of (x0, x1, z0, z1, type, extra) openings in the front wall for one floor (z relative to the floor)"""
    ops = []
    for (bx, bw, bkind) in bays:
        if floor == 0 and style == "shop":
            ops.append((bx + 0.25, bx + bw - 0.25, 0.0, min(2.9, h_floor - 0.6), "shop", None))
            continue
        if floor == 0 and bkind == "door":
            ops.append((bx + bw / 2 - 0.5, bx + bw / 2 + 0.5, 0.0, 2.2, "door", pick(rng, ["wood", "gate", "glass"], [5, 2, 2])))
            continue
        if bkind == "balcony" and floor > 0:
            ops.append((bx + 0.35, bx + 1.35, 0.0, 2.2, "bdoor", pick(rng, ["glass", "wood"], [3, 2])))
            if bw > 2.6:
                ww = 0.9 if bw < 3.2 else 1.2
                ops.append((bx + 1.6, bx + 1.6 + ww, 0.9, 0.9 + 1.2 if ww < 1 else 0.9 + 1.35, "win", (ww, 1.2 if ww < 1 else 1.35)))
            continue
        avail = bw - 0.9
        sizes = [s for s in WIN_SIZES if s[0] <= avail]
        if not sizes:
            continue
        w, h = sizes[-1] if rng.random() < 0.6 else rng.choice(sizes)
        x0 = bx + (bw - w) / 2
        ops.append((x0, x0 + w, 0.9, 0.9 + h, "win", (w, h)))
    return ops


def wall_with_openings(m, x0, x1, z0, z1, ops, t0, t1, mat):
    """front wall band z0..z1 between y = t0 and t1, x0..x1, with rectangular holes ops (absolute z)"""
    cuts = sorted(tuple(o[:4]) for o in ops if o[1] > x0 and o[0] < x1)
    edges = sorted({x0, x1, *(min(max(e, x0), x1) for c in cuts for e in c[:2])})
    x = x0                                      # solid wall gathered so far, not yet built
    for a, b in zip(edges[:-1], edges[1:]):     # vertical strips: openings of several floors can share one
        holes = sorted((za, zb) for (oa, ob, za, zb) in cuts if oa <= a and ob >= b)
        if not holes:
            continue
        if a > x:
            m.box(x, a, t0, t1, z0, z1, mat)
        z = z0
        for za, zb in holes:
            if za > z:
                m.box(a, b, t0, t1, z, za, mat)
            z = max(z, zb)
        if z < z1:
            m.box(a, b, t0, t1, z, z1, mat)
        x = b
    if x < x1:
        m.box(x, x1, t0, t1, z0, z1, mat)


def build_vernacular(lot, rng, mw, out_coll):
    """shop / residential / institutional RCC building (2-5 storeys)"""
    style = lot["style"]
    p0, t, nv, W, D = local_frame(lot)
    m = MB()
    insts = []
    if style == "shop":
        F = pick(rng, [2, 3, 4, 5], [25, 35, 28, 12])
        h0, h = rng.uniform(3.7, 4.2), rng.uniform(3.0, 3.25)
    elif style == "inst":
        F = pick(rng, [2, 3, 4], [25, 45, 30])
        h0, h = 3.4, 3.3
    else:
        F = pick(rng, [1, 2, 3, 4], [10, 35, 35, 20])
        h0, h = rng.uniform(3.1, 3.4), rng.uniform(3.0, 3.15)
    if lot["kind"] == "back" and F > 1 and rng.random() < 0.3:
        F -= 1
    if lot["kind"] == "far":           # background ring outside the slice: taller blocks to close the horizon
        F = pick(rng, [3, 4, 5, 6, 7], [20, 30, 25, 15, 10])
    levels = [0.0] + [h0 + h * k for k in range(F)]
    roof = levels[-1]
    T = 0.23
    stilt = style == "res" and F >= 3 and rng.random() < 0.3        # stilt parking under 3-4 storey flats
    cantil = rng.uniform(0.3, 0.55) if (style in ("shop", "res") and F >= 2 and rng.random() < 0.3) else 0.0
    # bays
    nb = max(1, int(round(W / rng.uniform(2.7, 3.6))))
    bw = W / nb
    bays = []
    door_bay = rng.randrange(nb)
    bal_bays = set(b for b in range(nb) if rng.random() < (0.35 if style != "inst" else 0.0))
    for b in range(nb):
        k = "door" if (b == door_bay and style != "shop") else ("balcony" if b in bal_bays else "win")
        bays.append((b * bw, bw, k))
    wkind = pick(rng, WIN_KINDS, [40, 25, 20, 15] if style != "inst" else [20, 40, 40, 0])
    chajja_cont = rng.random() < 0.55
    chp = rng.uniform(0.45, 0.65)
    base = lot["_base"]
    # ---- plinth / forecourt / steps
    zf = lot["_zf"]
    m.box(-0.02, W + 0.02, -0.02, D + 0.02, base, 0.0, "raw" if rng.random() < 0.5 else "wall")
    if lot["kind"] == "front" and zf is not None:
        top = zf + 0.03
        m.box(0, W, -0.62, 0.0, base, top, "floor")
        if -top > 0.12:
            nst = max(1, int(round(-top / 0.16)))
            for k in range(nst):
                zz = top + (-top) * (k + 1) / (nst + 1)
                m.box(0.0, W, -0.6 + 0.6 * (k + 1) / (nst + 1), 0.0, top, zz, "granite" if style == "shop" else "floor")
    # ---- front wall per floor
    for fl in range(F):
        z0, z1 = levels[fl], levels[fl + 1] if fl + 1 < len(levels) else roof
        if fl + 1 >= len(levels):
            break
        hf = z1 - z0
        yoff = -cantil if fl >= 1 else 0.0
        if fl == 0 and stilt:
            for b in range(nb + 1):
                xx = min(max(b * bw, 0.15), W - 0.15)
                m.box(xx - 0.15, xx + 0.15, 0.1, 0.4, z0, z1, "wall")
            m.box(0, W, 5.0, 5.0 + T, z0, z1, "wall")
            m.box(0, W, 0.0, 5.0, z1 - 0.15, z1, "raw")
            insts.append((DMOD["wood"], Matrix.Translation((W / 2, 5.0, z0))))
            continue
        ops = openings_for_floor(rng, bays, wkind, fl, hf, style)
        ops_abs = [(a, b, z0 + za, z0 + zb, ty, ex) for (a, b, za, zb, ty, ex) in ops]
        wall_with_openings(m, 0, W, z0, z1, ops_abs, yoff, yoff + T, "wall")
        if cantil and fl == 1:
            m.box(0, W, -cantil, 0.0, z0 - 0.2, z0, "raw", skip="Z")
        for (a, b, za, zb, ty, ex) in ops_abs:
            cx = (a + b) / 2
            if ty == "win":
                w, hw = ex
                k = wkind
                insts.append((WMOD[(w, hw, k)], Matrix.Translation((cx, yoff, za))))
                m.box(a - 0.06, b + 0.06, yoff - 0.05, yoff + 0.02, za - 0.06, za, "trim")       # sill
                if not chajja_cont:
                    m.prism_x([(yoff + 0.02, zb + 0.05), (yoff + 0.02, zb + 0.17), (yoff - chp, zb + 0.10),
                               (yoff - chp, zb + 0.05)], a - 0.15, b + 0.15, "trim")
                # AC unit on the pier beside some windows (Poly Haven exterior_aircon_unit)
                if fl > 0 and rng.random() < (0.22 if style != "inst" else 0.1):
                    side = 1 if rng.random() < 0.5 else -1
                    ax = (b + 0.55) if side > 0 else (a - 0.55)
                    if 0.5 < ax < W - 0.5:
                        width = AC_MAX.x - AC_MIN.x
                        s = 0.8 / max(width, 1e-3)
                        mtx = (Matrix.Translation((ax, yoff - 0.02, za + 0.15)) @ Matrix.Rotation(math.pi, 4, "Z")
                               @ Matrix.Scale(s, 4) @ Matrix.Translation((-(AC_MIN.x + AC_MAX.x) / 2, -AC_MAX.y, -AC_MIN.z)))
                        insts.append((ACMOD[rng.randrange(len(ACMOD))], mtx))
            elif ty in ("door", "bdoor"):
                insts.append((DMOD[ex], Matrix.Translation((cx, yoff, za))))
                if ty == "bdoor":
                    # balcony slab + parapet or MS railing
                    bx0 = max(0.05, a - 0.3)
                    bx1 = min(W - 0.05, a + bw - 0.3 - 0.05)
                    dep = rng.uniform(0.9, 1.15)
                    m.box(bx0, bx1, yoff - dep, yoff, z0 - 0.15, z0 + 0.02, "trim")
                    if rng.random() < 0.55:
                        m.box(bx0, bx1, yoff - dep, yoff - dep + 0.1, z0 + 0.02, z0 + 1.0, "wall")
                        m.box(bx0, bx0 + 0.1, yoff - dep, yoff, z0 + 0.02, z0 + 1.0, "wall")
                        m.box(bx1 - 0.1, bx1, yoff - dep, yoff, z0 + 0.02, z0 + 1.0, "wall")
                        m.box(bx0 - 0.02, bx1 + 0.02, yoff - dep - 0.02, yoff - dep + 0.12, z0 + 1.0, z0 + 1.05, "trim")
                    else:
                        m.box(bx0, bx1, yoff - dep, yoff - dep + 0.05, z0 + 0.95, z0 + 1.0, "grille")
                        for xx in np.arange(bx0 + 0.05, bx1 - 0.02, 0.12):
                            m.box(xx - 0.008, xx + 0.008, yoff - dep + 0.017, yoff - dep + 0.033, z0 + 0.02, z0 + 0.95, "grille")
                        for yy in np.arange(yoff - dep, yoff, 0.12):
                            for xx in (bx0 + 0.02, bx1 - 0.02):
                                m.box(xx - 0.008, xx + 0.008, yy, yy + 0.016, z0 + 0.02, z0 + 0.95, "grille")
                        if rng.random() < 0.5:   # washing hung over the railing
                            for k in range(rng.randint(1, 4)):
                                cx0 = rng.uniform(bx0 + 0.1, max(bx0 + 0.2, bx1 - 0.7))
                                cw = rng.uniform(0.35, 0.7)
                                ch = rng.uniform(0.4, 0.8)
                                yy = yoff - dep - 0.03 - 0.004 * k
                                m.face([(cx0, yy, z0 + 1.0 - ch), (cx0 + cw, yy, z0 + 1.0 - ch), (cx0 + cw, yy, z0 + 1.0),
                                        (cx0, yy, z0 + 1.0)], "cloth")
                        m.box(bx0, bx0 + 0.04, yoff - dep, yoff, z0 + 0.95, z0 + 1.0, "grille")
                        m.box(bx1 - 0.04, bx1, yoff - dep, yoff, z0 + 0.95, z0 + 1.0, "grille")
            elif ty == "shop":
                # rolling shutter: closed / half / open (interior module behind)
                st = pick(rng, ["open", "closed", "half"], [55, 30, 15])
                zt = zb
                zbot = {"open": zt - 0.02, "closed": za, "half": za + (zt - za) * rng.uniform(0.45, 0.7)}[st]
                if zbot < zt - 0.05:
                    m.box(a, b, yoff + 0.05, yoff + 0.07, zbot, zt, "shutter", skip="Yzx X")
                    m.box(a, b, yoff + 0.03, yoff + 0.08, zbot - 0.04, zbot, "metal")
                m.box(a - 0.04, a + 0.02, yoff + 0.02, yoff + 0.1, za, zt, "metal")
                m.box(b - 0.02, b + 0.04, yoff + 0.02, yoff + 0.1, za, zt, "metal")
                m.box(a - 0.05, b + 0.05, yoff - 0.16, yoff + 0.08, zt, zt + 0.32, "shutter")
                if st != "closed":
                    s_ = (b - a) / 3.0
                    insts.append((SMOD[rng.randrange(4)], Matrix.Translation((a, yoff + T, za)) @ Matrix.Diagonal((s_, 1.0, 1.0, 1.0))))
                    m.box(a, b, yoff, yoff + T, za - 0.02, za, "granite")
        # floor band / continuous chajja
        if fl >= 1:
            m.box(-0.03, W + 0.03, yoff - 0.05, yoff + T, z0 - 0.18, z0 + 0.0, "trim")
        if chajja_cont and fl >= 1 and style != "shop" or (chajja_cont and fl >= 1):
            zc = z0 + 0.9 + 1.35 + 0.08
            if zc < z1 - 0.2:
                m.prism_x([(yoff + 0.02, zc), (yoff + 0.02, zc + 0.12), (yoff - chp, zc + 0.06), (yoff - chp, zc)],
                          -0.1, W + 0.1, "trim")
        if fl == 0 and style == "shop":
            # sunshade over the shopfronts + signboards (invented names)
            zc = 2.9 + 0.36
            m.prism_x([(0.02, zc), (0.02, zc + 0.12), (-0.8, zc + 0.05), (-0.8, zc)], -0.05, W + 0.05, "trim")
            single = rng.random() < 0.35
            spans = [(0.1, W - 0.1)] if single else [(bx + 0.08, bx + bw_ - 0.08) for (bx, bw_, _) in bays]
            zs0 = zc + 0.18
            zs1 = min(h0 - 0.22, zs0 + 0.95)
            if zs1 - zs0 > 0.35:
                for (sa, sb) in spans:
                    if sb - sa < 1.0:
                        continue
                    si = rng.randrange(len(SIGNS))
                    m.box(sa, sb, -0.14, -0.02, zs0, zs1, "metal", skip="y")
                    # sign face with explicit 0-1 UVs
                    i0 = len(m.v)
                    m.face([(sa, -0.141, zs0), (sb, -0.141, zs0), (sb, -0.141, zs1), (sa, -0.141, zs1)], f"sign{si}")
                    lot.setdefault("_signuv", []).append(len(m.f) - 1)
    # ---- flex boards on the first floor of shop buildings (invented names)
    if style == "shop" and F >= 2 and rng.random() < 0.45:
        z0 = levels[1] + 0.95 + 1.35 + 0.25
        z0 = levels[1] + 0.15
        zb1 = min(levels[1] + 0.85, levels[2] - 0.3 if F > 2 else roof - 0.2)
        if zb1 - z0 > 0.5 and W > 3:
            si = rng.randrange(len(SIGNS))
            yy = -cantil - 0.06
            m.box(0.15, W - 0.15, yy - 0.04, yy, z0, zb1, "metal", skip="y")
            m.face([(0.15, yy - 0.041, z0), (W - 0.15, yy - 0.041, z0), (W - 0.15, yy - 0.041, zb1), (0.15, yy - 0.041, zb1)],
                   f"sign{si}")
            lot.setdefault("_signuv", []).append(1)
    # vertical board on a pier
    if style == "shop" and F >= 3 and rng.random() < 0.3:
        si = rng.randrange(len(SIGNS))
        xx = rng.choice([0.25, W - 0.85])
        za, zb2 = levels[1] + 0.4, levels[min(3, F - 1)] - 0.3 if F > 3 else roof - 0.3
        yy = -cantil - 0.6
        m.box(xx + 0.27, xx + 0.33, yy, -cantil, za, zb2, "metal")
        m.box(xx, xx + 0.6, yy - 0.04, yy, za, zb2, "metal", skip="y")
        m.face([(xx, yy - 0.041, za), (xx + 0.6, yy - 0.041, za), (xx + 0.6, yy - 0.041, zb2), (xx, yy - 0.041, zb2)], f"sign{si}")
        lot.setdefault("_signuv", []).append(1)
        lot["_vsign"] = True
    # service cables along the front (EB / cable TV), sagging between the building edges, and a meter box
    if lot["kind"] == "front" and rng.random() < 0.8:
        nw = rng.randint(2, 5)
        for k in range(nw):
            zc = rng.uniform(3.4, 4.6) if style == "shop" else rng.uniform(2.9, 3.8)
            yc = -rng.uniform(0.08, 0.5)
            sag = rng.uniform(0.08, 0.3)
            pts = [(W * j / 10, yc, zc - sag * 4 * (j / 10) * (1 - j / 10)) for j in range(11)]
            r = rng.uniform(0.005, 0.009)
            for j in range(10):
                (xa, ya, za_), (xb, yb, zb_) = pts[j], pts[j + 1]
                m.face([(xa, ya - r, za_ - r), (xb, yb - r, zb_ - r), (xb, yb + r, zb_ + r), (xa, ya + r, za_ + r)], "cable")
                m.face([(xa, ya - r, za_ + r), (xb, yb - r, zb_ + r), (xb, yb + r, zb_ - r), (xa, ya + r, za_ - r)], "cable")
        if rng.random() < 0.6:
            mx = rng.uniform(0.4, max(0.5, W - 0.8))
            m.box(mx, mx + 0.35, -0.12, 0.0, 1.5, 2.0, "metal")
            m.box(mx + 0.15, mx + 0.2, -0.08, -0.04, 2.0, 3.6, "cable")
    # ---- side and back walls, roof, parapet
    # side walls: party walls are blank; exposed sides (no neighbour) get real window openings with sills and chajjas,
    # built in a facade frame (x' along the wall seen from outside, wall face y' = 0, outside -y') and mapped onto the side
    for side in ("L", "R", "B"):
        if side == "B":
            Ms = Matrix(((-1, 0, 0, W), (0, -1, 0, D), (0, 0, 1, 0), (0, 0, 0, 1)))
            xr = (0.0, W)
        elif side == "L":
            Ms = Matrix(((0, 1, 0, 0), (-1, 0, 0, D), (0, 0, 1, 0), (0, 0, 0, 1)))
            xr = (0.0, D - T)
        else:
            Ms = Matrix(((0, -1, 0, W), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
            xr = (T, D)
        f = MB()
        exposed = not lot["_nb"][side]
        ops_all = []
        if exposed:
            Ls = xr[1] - xr[0]
            nbs = max(1, int(Ls / 3.3))
            for fl in range(F):
                if fl == 0 and (style == "shop" or stilt):
                    continue
                z0 = levels[fl]
                for k in range(nbs):
                    if rng.random() < 0.72:
                        cx = xr[0] + Ls * (k + 0.5) / nbs
                        w, hw = (0.9, 1.2) if rng.random() < 0.6 else (1.2, 1.35)
                        if cx - w / 2 < xr[0] + 0.5 or cx + w / 2 > xr[1] - 0.5:
                            continue
                        ops_all.append((cx - w / 2, cx + w / 2, z0 + 0.9, z0 + 0.9 + hw, "win", (w, hw)))
        wall_with_openings(f, xr[0], xr[1], 0.0, roof + 1.0, ops_all, 0.0, T, "wall")
        for (a_, b_, za, zb, ty, ex) in ops_all:
            cx = (a_ + b_) / 2
            insts.append((WMOD[(ex[0], ex[1], wkind if wkind != "boxout" or rng.random() < 0.5 else "box")],
                          Ms @ Matrix.Translation((cx, 0.0, za))))
            f.box(a_ - 0.06, b_ + 0.06, -0.05, 0.02, za - 0.06, za, "trim")
            f.prism_x([(0.02, zb + 0.05), (0.02, zb + 0.17), (-chp, zb + 0.10), (-chp, zb + 0.05)], a_ - 0.15, b_ + 0.15, "trim")
            if rng.random() < 0.18:
                width = AC_MAX.x - AC_MIN.x
                sc = 0.8 / max(width, 1e-3)
                ax = b_ + 0.55
                if ax < xr[1] - 0.5:
                    insts.append((ACMOD[rng.randrange(len(ACMOD))], Ms @ Matrix.Translation((ax, -0.02, za + 0.15))
                                  @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Scale(sc, 4)
                                  @ Matrix.Translation((-(AC_MIN.x + AC_MAX.x) / 2, -AC_MAX.y, -AC_MIN.z))))
        if exposed:
            for fl in range(1, F):
                f.box(xr[0], xr[1], -0.05, 0.0, levels[fl] - 0.18, levels[fl], "trim")
            if rng.random() < 0.5:
                f.cyl(xr[1] - 0.3, -0.08, base, roof + 0.9, 0.055, "pvc", 10)
        for fc, mm in zip(f.f, f.m):
            m.face([tuple(Ms @ Vector(f.v[i])) for i in fc], mm)
    m.box(0.0, W, 0.0, D, roof - 0.15, roof, "roof", skip="z")
    yo = -cantil if F >= 2 else 0.0
    m.box(0, W, yo, yo + 0.15, roof, roof + 1.0, "wall")
    if cantil and F >= 2:
        for xa, xb in ((0, T), (W - T, W)):
            m.box(xa, xb, yo, T, levels[1] - 0.2, roof + 1.0, "wall")
    m.box(-0.04, W + 0.04, yo - 0.04, yo + 0.2, roof + 1.0, roof + 1.06, "trim")
    m.box(-0.04, 0.27, yo, D + 0.04, roof + 1.0, roof + 1.06, "trim")
    m.box(W - 0.27, W + 0.04, yo, D + 0.04, roof + 1.0, roof + 1.06, "trim")
    m.box(-0.04, W + 0.04, D - 0.27, D + 0.04, roof + 1.0, roof + 1.06, "trim")
    # downpipes (PVC) at a front corner
    if rng.random() < 0.7:
        xp = 0.18 if rng.random() < 0.5 else W - 0.18
        m.cyl(xp, -0.08 + yo, base, roof + 0.9, 0.055, "pvc", 10)
    # ---- roof: stair headroom, tanks, sheet shelter, dish
    if F >= 2 or style != "shop":
        sw, sd = min(3.0, W - 0.6), min(3.6, D - 0.6)
        if sw > 1.8 and sd > 2.0:
            sx = W - sw - 0.3 if rng.random() < 0.5 else 0.3
            sy = D - sd - 0.3
            hz = roof + 2.6
            m.box(sx, sx + sw, sy, sy + sd, roof, hz, "wall")
            m.box(sx - 0.15, sx + sw + 0.15, sy - 0.15, sy + sd + 0.15, hz, hz + 0.12, "trim")
            insts.append((DMOD["wood"], Matrix.Translation((sx + sw / 2, sy, roof)) @ Matrix.Rotation(0, 4, "Z")))
            ntank = pick(rng, [1, 2, 3], [50, 35, 15])
            for k in range(ntank):
                tk = pick(rng, ["black", "black", "faded"])
                tx = sx + 0.65 + k * 1.2
                if tx > sx + sw - 0.5:
                    break
                insts.append((TMOD[tk], Matrix.Translation((tx, sy + sd / 2, hz + 0.12))))
        elif W > 2.5 and D > 2.5:
            insts.append((TMOD["black"], Matrix.Translation((W / 2, D - 1.0, roof))))
        if rng.random() < 0.15 and W > 5:
            insts.append((TMOD["rcc"], Matrix.Translation((min(W - 1.3, 1.4), max(1.2, D / 2 - 1.0), roof))))
        if rng.random() < 0.25 and W > 4 and D > 6:
            # sheet shelter on the terrace
            x0, x1 = 0.3, min(W - 0.3, 0.3 + rng.uniform(3, 6))
            y0, y1 = 0.6, min(D - 4.2, 0.6 + rng.uniform(2.5, 4.5))
            if y1 - y0 > 1.5:
                for xx in (x0, x1):
                    for yy in (y0, y1):
                        m.box(xx - 0.04, xx + 0.04, yy - 0.04, yy + 0.04, roof, roof + 2.3, "metal")
                m.face([(x0 - 0.1, y0 - 0.2, roof + 2.2), (x1 + 0.1, y0 - 0.2, roof + 2.2), (x1 + 0.1, y1 + 0.2, roof + 2.45),
                        (x0 - 0.1, y1 + 0.2, roof + 2.45)], "sheet")
        if rng.random() < 0.4 and W > 4 and D > 5:     # clothes line on the terrace
            y_ = rng.uniform(1.0, max(1.1, D - 4.5))
            x0_, x1_ = 0.5, W - 0.5
            for xx in (x0_, x1_):
                m.box(xx - 0.025, xx + 0.025, y_ - 0.025, y_ + 0.025, roof, roof + 1.9, "metal")
            m.face([(x0_, y_, roof + 1.86), (x1_, y_, roof + 1.86), (x1_, y_, roof + 1.875), (x0_, y_, roof + 1.875)], "cable")
            xx = x0_ + 0.3
            k = 0
            while xx < x1_ - 0.6 and k < 9:
                cw, ch = rng.uniform(0.4, 1.2), rng.uniform(0.5, 1.1)
                if rng.random() < 0.75:
                    m.face([(xx, y_ - 0.01 * (k % 2), roof + 1.86 - ch), (xx + cw, y_ - 0.01 * (k % 2), roof + 1.86 - ch),
                            (xx + cw, y_ - 0.01 * (k % 2), roof + 1.86), (xx, y_ - 0.01 * (k % 2), roof + 1.86)], "cloth")
                xx += cw + rng.uniform(0.05, 0.4)
                k += 1
        if rng.random() < 0.18 and W > 6 and D > 8 and style != "inst":   # set-back rooftop room (later addition)
            rw, rd = rng.uniform(3.0, min(6.0, W - 1.0)), rng.uniform(3.0, min(5.0, D - 4.5))
            rx, ry = rng.uniform(0.4, W - rw - 0.4), D - rd - 0.4
            m.box(rx, rx + rw, ry, ry + rd, roof, roof + 2.8, "wall")
            m.box(rx - 0.3, rx + rw + 0.3, ry - 0.5, ry + rd + 0.2, roof + 2.8, roof + 2.92, "trim")
            insts.append((WMOD[(0.9, 1.2, "vert")], Matrix.Translation((rx + rw / 2, ry, roof + 0.9))))
        if rng.random() < 0.3:
            dx, dy = rng.uniform(0.6, W - 0.6), rng.uniform(0.6, D - 0.6)
            m.cyl(dx, dy, roof, roof + 1.1, 0.025, "metal", 6)
            dm = MB()
            dm.dome(0, 0, 0, 0.32, 0.12, "dish", 12, 3)
            ang = rng.uniform(0, 6.28)
            for fc, mm in zip(dm.f, dm.m):
                pts = [Matrix.Translation((dx, dy, roof + 1.1)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(1.1, 4, "X")
                       @ Vector(dm.v[i]) for i in fc]
                m.face([tuple(p) for p in pts], mm)
    return m, insts, F, roof


def arch_profile(x0, x1, zs, ztop, n=10):
    """wall piece above an arched opening: rectangle x0..x1, zs..ztop minus a semicircle on x0..x1 springing at zs"""
    r = (x1 - x0) / 2
    cx = x0 + r
    pts = [(x1, zs), (x1, ztop), (x0, ztop), (x0, zs)]
    arc = [(cx - r * math.cos(math.pi * k / n), zs + r * math.sin(math.pi * k / n)) for k in range(1, n)]
    return pts + arc


def build_colonial(lot, rng, mw, out_coll):
    """Indo-Saracenic / colonial institutional block: raised plinth, arcaded verandah, pilasters, louvred arched windows,
    cornices, balustraded parapet, corner chhatris (reference colonial_*, street_15)"""
    p0, t, nv, W, D = local_frame(lot)
    m = MB()
    insts = []
    F = lot.get("floors", rng.choice([2, 3]))
    brick = rng.random() < 0.5
    wm = "brick" if brick else "wall"
    h0, h = 4.6, 4.3
    levels = [h0 + h * k for k in range(F)]
    levels = [0.0] + levels
    roof = levels[-1]
    T = 0.45
    base = lot["_base"]
    plinth_h = 0.9
    m.box(-0.3, W + 0.3, -0.3, D + 0.3, base, 0.0, "granite")
    # entrance steps in the middle
    for k in range(5):
        zz = -plinth_h + plinth_h * (k + 1) / 5
        m.box(W / 2 - 3.0, W / 2 + 3.0, -1.8 + 0.3 * k, -0.3, base, zz, "granite")
    nb = max(3, int(round(W / 3.6)))
    if nb % 2 == 0:
        nb += 1
    bw = W / nb
    pier = 0.75
    ver = 2.8
    # ground floor arcade (front wall at y = 0) + back wall of the verandah with doors
    zs = 2.9
    for b in range(nb):
        bx = b * bw
        m.box(bx, bx + pier / 2, 0, T, 0, h0, wm)
        m.box(bx + bw - pier / 2, bx + bw, 0, T, 0, h0, wm)
        x0, x1 = bx + pier / 2, bx + bw - pier / 2
        r = (x1 - x0) / 2
        m.prism_y(arch_profile(x0, x1, zs, h0), 0.0, T, wm)
        # arch archivolt (white trim) and impost bands
        m.box(x0 - 0.06, x0 + 0.04, -0.04, T, zs - 0.12, zs, "trim")
        m.box(x1 - 0.04, x1 + 0.06, -0.04, T, zs - 0.12, zs, "trim")
    # back wall of the verandah: a tall door (with fanlight) behind every arch
    vops = []
    for b in range(nb):
        cx = b * bw + bw / 2
        vops.append((cx - 0.55, cx + 0.55, 0.0, 2.6, "door", None))
        insts.append((DMOD["wood" if b % 2 == 0 else "glass"], Matrix.Translation((cx, ver, 0.0)) @ Matrix.Diagonal((1.1, 1.0, 2.6 / 2.2, 1.0))))
    wall_with_openings(m, 0, W, 0.0, h0, vops, ver, ver + 0.3, wm)
    m.box(0, W, 0, ver + 0.3, h0 - 0.25, h0, "trim")                    # verandah ceiling
    m.box(0, W, 0, ver, -0.02, 0.0, "floor")
    # pilasters + cornices per floor
    for fl in range(1, F):
        z0, z1 = levels[fl], levels[fl + 1]
        ops = []
        for b in range(nb):
            cx = b * bw + bw / 2
            ops.append((cx - 0.6, cx + 0.6, z0 + 0.6, z0 + 0.6 + 2.4 + 0.6, "win", None))
        # wall pieces around rectangular openings of height 2.4 + arched head 0.6
        wall_with_openings(m, 0, W, z0, z1, [(a, b_, za, za + 2.4, ty, ex) for (a, b_, za, zb, ty, ex) in ops], 0, T, wm)
        for (a, b_, za, zb, ty, ex) in ops:
            # arched fanlight: glass half-disc + archivolt
            r = 0.6
            cx = (a + b_) / 2
            zsp = za + 2.4
            arcpts = [(cx + r * math.cos(math.pi * k / 12), zsp + r * math.sin(math.pi * k / 12)) for k in range(13)]
            m.face([(x, 0.10, z) for x, z in arcpts], "glass")
            for k in range(12):
                (xa, za_), (xb, zb_) = arcpts[k], arcpts[k + 1]
                m.face([(xa, -0.05, za_), (xb, -0.05, zb_), (xb + (xb - cx) * 0.25, -0.05, zb_ + (zb_ - zsp) * 0.25),
                        (xa + (xa - cx) * 0.25, -0.05, za_ + (za_ - zsp) * 0.25)], "trim")
            insts.append((WMOD[(1.2, 2.4, "louvre")], Matrix.Translation((cx, 0.0, za))))
            m.box(a - 0.1, b_ + 0.1, -0.08, 0.05, za - 0.1, za, "trim")
            # small balconette on the middle floors
        for b in range(nb + 1):
            xx = min(max(b * bw, 0.2), W - 0.2)
            m.box(xx - 0.25, xx + 0.25, -0.1, 0.0, z0, z1, "trim")
        # cornice band at the floor
        m.prism_x([(0.0, z0 - 0.3), (0.0, z0 + 0.05), (-0.25, z0 + 0.05), (-0.25, z0 - 0.05), (-0.12, z0 - 0.12),
                   (-0.12, z0 - 0.3)], -0.25, W + 0.25, "trim")
    for b in range(nb + 1):
        xx = min(max(b * bw, 0.2), W - 0.2)
        m.box(xx - 0.3, xx + 0.3, -0.12, 0.0, 0, h0, "trim")
    # sides, back, roof
    m.box(0, T, ver + 0.3, D, 0, roof + 1.1, wm)
    m.box(W - T, W, ver + 0.3, D, 0, roof + 1.1, wm)
    m.box(0, T, 0, ver + 0.3, 0, h0, wm)
    m.box(W - T, W, 0, ver + 0.3, 0, h0, wm)
    if F > 1:
        m.box(0, T, 0, ver + 0.3, h0, roof + 1.1, wm)
        m.box(W - T, W, 0, ver + 0.3, h0, roof + 1.1, wm)
    m.box(0, W, D - T, D, 0, roof + 1.1, wm)
    if F == 1:
        m.box(0, W, 0.0, D, h0 - 0.1, h0, "roof")
    m.box(0, W, 0, D, roof - 0.2, roof, "roof", skip="z")
    # main cornice + balustrade parapet
    m.prism_x([(0.0, roof - 0.45), (0.0, roof + 0.1), (-0.45, roof + 0.1), (-0.45, roof - 0.05), (-0.25, roof - 0.2),
               (-0.25, roof - 0.45)], -0.45, W + 0.45, "trim")
    m.box(0, W, -0.1, 0.25, roof + 0.1, roof + 0.3, "trim")
    m.box(-0.05, W + 0.05, -0.15, 0.3, roof + 1.0, roof + 1.15, "trim")
    for xx in np.arange(0.25, W - 0.2, 0.28):
        m.cyl(xx, 0.07, roof + 0.3, roof + 1.0, 0.07, "trim", 8, r1=0.05)
    for b in range(nb + 1):
        xx = min(max(b * bw, 0.25), W - 0.25)
        m.box(xx - 0.22, xx + 0.22, -0.15, 0.3, roof + 0.1, roof + 1.25, "trim")
    # corner chhatris (domed kiosks) + a larger central one
    for (cx, cy, s) in ((0.9, 0.9, 1.0), (W - 0.9, 0.9, 1.0), (W / 2, 1.2, 1.45)):
        zb_ = roof + 1.15
        for (dx, dy) in ((-0.55, -0.55), (0.55, -0.55), (0.55, 0.55), (-0.55, 0.55)):
            m.cyl(cx + dx * s, cy + dy * s, zb_, zb_ + 1.7 * s, 0.09 * s, "trim", 8)
        m.box(cx - 0.75 * s, cx + 0.75 * s, cy - 0.75 * s, cy + 0.75 * s, zb_ + 1.7 * s, zb_ + 1.85 * s, "trim")
        m.dome(cx, cy, zb_ + 1.85 * s, 0.62 * s, 1.0 * s, "trim", 16, 7, onion=True)
        m.cyl(cx, cy, zb_ + 2.8 * s, zb_ + 3.3 * s, 0.04 * s, "metal", 6)
    return m, insts, F, roof


# ---------------------------------------------------------------- neighbour test (party walls)
lots = PLAN["lots"]
if ONLY:
    lots = [l_ for l_ in lots if ONLY[0] <= np.mean([p[0] for p in l_["quad"]]) <= ONLY[2]
            and ONLY[1] <= np.mean([p[1] for p in l_["quad"]]) <= ONLY[3]]
QS = [np.array(l_["quad"], float) for l_ in lots]
CEN = np.array([q.mean(0) for q in QS]) if QS else np.zeros((0, 2))


def side_has_neighbour(i, p_a, p_b):
    mid = (p_a + p_b) / 2
    near = np.where(np.hypot(CEN[:, 0] - mid[0], CEN[:, 1] - mid[1]) < 40)[0]
    for j in near:
        if j == i:
            continue
        q = QS[j]
        # distance from the side midpoint to quad j's edges
        for k in range(4):
            a, b = q[k], q[(k + 1) % 4]
            ab = b - a
            tt = np.clip(np.dot(mid - a, ab) / max(np.dot(ab, ab), 1e-9), 0, 1)
            if np.linalg.norm(a + ab * tt - mid) < 0.6:
                return True
    return False


MOD = None
if MODERN:
    spec = importlib.util.spec_from_file_location("e6modern", os.path.join(HERE, "06_buildings_modern.py"))
    mm_ = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mm_)
    MOD = mm_.Modern(L, MAT, C_MOD, DMOD, wall_with_openings)
    if MODERN == ["all"]:                    # restored colonial / heritage blocks and campus walls: the clean materials
        MAT.update({"wall": MAT["m_wall"], "trim": MAT["m_trim"], "brick": MAT["m_brick"], "floor": MAT["m_paver"], "roof": MAT["m_paver"],
                    "granite": MAT["m_granite"]})
rng_g = random.Random(6060)
tris_total = 0
n_inst = 0
for i, lot in enumerate(lots):
    rng = random.Random(lot["seed"])
    p0, t, nv, W, D = local_frame(lot)
    if W < 3.0 or D < 4.0:
        continue
    q = QS[i]
    corners = [p0, p0 + t * W, p0 + t * W + nv * D, p0 + nv * D]
    lot["_nb"] = {"L": side_has_neighbour(i, corners[0] + nv * 1.0, corners[3]),
                  "R": side_has_neighbour(i, corners[1] + nv * 1.0, corners[2]),
                  "B": side_has_neighbour(i, corners[2], corners[3])}
    # heights: footpath / road surface just in front, element-1 ground under the footprint
    zf = None
    if lot["kind"] == "front":
        zs_ = [surf_z(*(p0 + t * (W * f_) - nv * 1.0)) for f_ in (0.2, 0.5, 0.8)]
        zs_ = [z for z in zs_ if z is not None]
        zf = max(zs_) if zs_ else None
    gz = [float(L.zat(*c)) for c in corners] + [float(L.zat(*(p0 + t * W / 2 + nv * D / 2)))]
    plinth = {"shop": rng.uniform(0.15, 0.3), "res": rng.uniform(0.3, 0.6), "inst": 0.45, "colonial": 0.9,
              "heritage": 0.9}[lot["style"]]
    ref = zf if zf is not None else float(np.median(gz))
    zb = max(ref + plinth, max(gz) + 0.12)
    lot["_zf"] = (zf - zb) if zf is not None else None
    lot["_base"] = min(min(gz), ref) - zb - 0.5
    mw = Matrix(((t[0], nv[0], 0, p0[0]), (t[1], nv[1], 0, p0[1]), (0, 0, 1, zb), (0, 0, 0, 1)))
    style = lot["style"]
    if style not in ("colonial", "heritage") and (lot["road"] in MODERN or MODERN == ["all"]):
        mb, insts, F, roof = MOD.build(lot, rng, W, D)
    elif style in ("colonial", "heritage"):
        mb, insts, F, roof = build_colonial(lot, rng, mw, STYLE_C[style])
    else:
        mb, insts, F, roof = build_vernacular(lot, rng, mw, STYLE_C[style])
    name = f"B6_{style}_{lot['id']:04d}"
    me = mb.build(name, MAT)
    # sign faces: 0-1 UVs over each board
    if lot.get("_signuv"):
        uvl = me.uv_layers[0].data
        for poly in me.polygons:
            mn = me.materials[poly.material_index].name
            if mn.startswith("M6_Sign_"):
                xs = [me.vertices[v].co.x for v in poly.vertices]
                zs2 = [me.vertices[v].co.z for v in poly.vertices]
                vert = (max(zs2) - min(zs2)) > 1.5 * (max(xs) - min(xs))      # vertical board: text runs bottom to top
                for li, vi in zip(poly.loop_indices, poly.vertices):
                    co = me.vertices[vi].co
                    u = (co.x - min(xs)) / max(max(xs) - min(xs), 1e-6)
                    v = (co.z - min(zs2)) / max(max(zs2) - min(zs2), 1e-6)
                    uvl[li].uv = (v, 1.0 - u) if vert else (u, v)
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = mw
    pal = INST_PAINTS if style == "inst" else (COL_PAINTS if style in ("colonial", "heritage") else PAINTS)
    c = rng.choice(pal)
    jit = [min(1.0, max(0.0, v + rng.uniform(-0.04, 0.04))) for v in c]
    ob.color = L.srgb(jit) + (1.0,)
    ob["paint"] = L.srgb(jit)
    tr = rng.choice(TRIMS) if rng.random() < 0.6 else [v * 0.85 for v in jit]
    ob["trim"] = L.srgb(tr)
    if "_paint" in lot:
        ob["paint"], ob["trim"] = L.srgb(lot["_paint"]), L.srgb(lot["_trim"])
        ob.color = L.srgb(lot["_paint"]) + (1.0,)
    ob["hroof"] = float(roof + 1.0)
    ob["floors"] = F
    ob["lot"] = lot["id"]
    STYLE_C[style].objects.link(ob)
    tris_total += sum(len(p.vertices) - 2 for p in me.polygons)
    for k, (mc, lm) in enumerate(insts):
        inst(mc, mw @ lm, STYLE_C[style], f"{name}_i{k:02d}")
        n_inst += 1
    REPORT["styles"][style] = REPORT["styles"].get(style, 0) + 1
    if i % 100 == 0:
        log("buildings", i, "/", len(lots), "tris", tris_total, "instances", n_inst)
REPORT["tris"]["building_shells"] = tris_total
REPORT["instances"] = n_inst
log("buildings done", len(lots), tris_total, n_inst, MOD.count if MOD else "")

# ============================================================================ paved ground around the buildings
# 1 m cells (plan: within 4 m of a building, off every road surface and water): cement paving and beaten earth, laid
# 5 cm over the element-1 terrain (which stays untouched underneath)
cells = np.load(os.path.join(D6, "pave_cells.npy")).astype(np.int64)        # (row = y, col = x) in metres
if ONLY:
    sel = (cells[:, 1] >= ONLY[0]) & (cells[:, 1] <= ONLY[2]) & (cells[:, 0] >= ONLY[1]) & (cells[:, 0] <= ONLY[3])
    cells = cells[sel]
if len(cells):
    corners = np.unique(np.concatenate([cells, cells + [0, 1], cells + [1, 0], cells + [1, 1]]), axis=0)
    key = {(int(r), int(c)): i for i, (r, c) in enumerate(corners)}
    zc = L.zat(corners[:, 1].astype(float), corners[:, 0].astype(float)) + 0.05
    verts = np.c_[corners[:, 1], corners[:, 0], zc].astype(np.float32)
    faces = [(key[(r, c)], key[(r, c + 1)], key[(r + 1, c + 1)], key[(r + 1, c)]) for r, c in cells]
    me = bpy.data.meshes.new("B6_ground_paving")
    me.from_pydata(verts.tolist(), [], faces)
    uv = me.uv_layers.new(name="UVMap")
    co = np.array([v.co[:] for v in me.vertices])
    lv = np.empty(len(me.loops), np.int64)
    me.loops.foreach_get("vertex_index", lv)
    uv.data.foreach_set("uv", co[lv][:, :2].ravel().astype(np.float32))
    gm = bpy.data.materials.new("M6_GroundPaving")
    b = L.NB(gm)
    tc = b.node("ShaderNodeTexCoord")
    v3 = b.vscale(tc.outputs["UV"], 1 / 3.0)
    v2 = b.vscale(tc.outputs["UV"], 1 / 3.0)
    cA = b.tex(L.ph("concrete_floor_worn_001", "diff"), v3)
    rA = b.tex(L.ph("concrete_floor_worn_001", "rough"), v3, False)
    cB = b.tex(L.ph("park_dirt", "diff"), v2)
    nz = b.noise(b.vscale(tc.outputs["Object"], 0.12), 1.0, 5, 0.6)
    fac = b.ss(0.42, 0.58, nz.outputs[0])
    col = b.mix(fac, b.mix(1.0, cA.outputs["Color"], (0.85, 0.83, 0.79, 1), "MULTIPLY"), cB.outputs["Color"])
    ao = b.node("ShaderNodeAmbientOcclusion", samples=6)
    ao.inputs["Distance"].default_value = 1.0
    col = b.mix(b.math("MULTIPLY", b.math("SUBTRACT", 1.0, ao.outputs["AO"]), 0.8), col, (0.25, 0.23, 0.2, 1), "MULTIPLY")
    sh = b.bsdf(col, b.math("ADD", rA.outputs["Color"], 0.05, clamp=True))
    b.out(sh.outputs[0])
    me.materials.append(gm)
    ob = bpy.data.objects.new("B6_ground_paving", me)
    C_B.objects.link(ob)
    REPORT["tris"]["ground_paving"] = 2 * len(faces)
    log("paving", len(faces))

# ============================================================================ campus compound walls (University of Madras)
# white plastered plinth wall + black MS railing + pillars every 3 m, along Kamarajar Salai and Wallajah Road only
LAY = json.load(open(os.path.join(ART, "data", "03_roads", "layout.json")))
ALP = np.concatenate([np.c_[np.asarray(LAY["alignments"][k]["P"])[::4], np.full(len(LAY["alignments"][k]["P"][::4]), i)]
                      for i, k in enumerate(("K", "WALL"))])
wm = MB()
nwall = 0
for run in PLAN.get("walls", []):
    P = np.asarray(run, float)
    keep = []
    for pnt in P:
        d = np.hypot(ALP[:, 0] - pnt[0], ALP[:, 1] - pnt[1])
        keep.append(d.min() < 26.0)
    keep = np.array(keep)
    # split into kept sub-runs
    idx = np.where(keep)[0]
    if len(idx) < 6:
        continue
    groups = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
    for g in groups:
        if len(g) < 6:
            continue
        Q = P[g]
        if len(Q) > 9:      # the contour is stair-stepped by the 0.5 m raster: smooth it (moving average, 9 points)
            ker = np.ones(9) / 9.0
            Qs = np.c_[np.convolve(np.pad(Q[:, 0], 4, mode="edge"), ker, "valid"),
                       np.convolve(np.pad(Q[:, 1], 4, mode="edge"), ker, "valid")]
            Q = Qs
        # base heights: the footpath beside the wall (either side) or the ground, smoothed along the run, so the
        # coping does not jump where one point hits the footpath and the next one the soil
        ZQ = []
        for j in range(len(Q)):
            d_ = Q[min(j + 1, len(Q) - 1)] - Q[max(j - 1, 0)]
            d_ = d_ / max(np.linalg.norm(d_), 1e-6)
            nn = np.array([-d_[1], d_[0]])
            cands = [surf_z(*(Q[j] + nn * 0.9)), surf_z(*(Q[j] - nn * 0.9)), float(L.zat(*Q[j]))]
            ZQ.append(max(c for c in cands if c is not None))
        ZQ = np.convolve(np.pad(np.array(ZQ), 6, mode="edge"), np.ones(13) / 13.0, "valid")
        for k in range(len(Q) - 1):
            a, b_ = Q[k], Q[k + 1]
            # gate gaps every ~70 m (5 m wide)
            if (nwall + k) % 70 in range(0, 5):
                continue
            za, zb2 = float(ZQ[k]), float(ZQ[k + 1])
            z0 = min(za, zb2) - 0.3
            tdir = (b_ - a) / max(np.linalg.norm(b_ - a), 1e-6)
            nrm = np.array([-tdir[1], tdir[0]]) * 0.11
            ta, tb = za + 0.75, zb2 + 0.75            # sloped coping follows the footpath: no steps between segments
            pts = [a - nrm, b_ - nrm, b_ + nrm, a + nrm]
            wm.face([(pts[0][0], pts[0][1], ta), (pts[1][0], pts[1][1], tb), (pts[2][0], pts[2][1], tb), (pts[3][0], pts[3][1], ta)], "trim")
            for (p_, q_) in ((pts[0], pts[1]), (pts[2], pts[3])):
                zp, zq = (ta, tb) if p_ is pts[0] else (tb, ta)
                wm.face([(p_[0], p_[1], z0), (q_[0], q_[1], z0), (q_[0], q_[1], zq), (p_[0], p_[1], zp)], "wall")
            for s_ in np.arange(0.0, 1.0, 0.13):
                c = a + (b_ - a) * s_
                zc = ta + (tb - ta) * s_
                wm.box(c[0] - 0.009, c[0] + 0.009, c[1] - 0.009, c[1] + 0.009, zc, zc + 1.2, "railblack")
            for dz in (0.05, 1.17):
                wm.face([(a[0], a[1], ta + dz), (b_[0], b_[1], tb + dz), (b_[0], b_[1], tb + dz + 0.04), (a[0], a[1], ta + dz + 0.04)], "railblack")
                wm.face([(a[0], a[1], ta + dz + 0.04), (b_[0], b_[1], tb + dz + 0.04), (b_[0], b_[1], tb + dz), (a[0], a[1], ta + dz)], "railblack")
            if (nwall + k) % 3 == 0:
                wm.box(a[0] - 0.2, a[0] + 0.2, a[1] - 0.2, a[1] + 0.2, z0, ta + 1.35, "trim")
                wm.box(a[0] - 0.25, a[0] + 0.25, a[1] - 0.25, a[1] + 0.25, ta + 1.35, ta + 1.45, "trim")
        nwall += len(Q)
if wm.f:
    me = wm.build("B6_campus_wall", MAT)
    ob = bpy.data.objects.new("B6_campus_wall", me)
    ob["paint"] = L.srgb((0.92, 0.91, 0.88))
    ob["trim"] = L.srgb((0.95, 0.94, 0.91))
    ob["hroof"] = 0.0
    STYLE_C["colonial"].objects.link(ob)
    REPORT["tris"]["campus_wall"] = sum(len(p.vertices) - 2 for p in me.polygons)
    log("campus wall points", nwall)

# ============================================================================ landmark plots (element 5, kept empty)
for nm, v in PLAN["landmark_plots"].items():
    cu = bpy.data.curves.new("PLOT_" + nm, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    ring = v["ring"]
    sp.points.add(len(ring) - 1)
    for k, (x, y) in enumerate(ring):
        sp.points[k].co = (x, y, float(L.zat(x, y)) + 0.5, 1)
    sp.use_cyclic_u = True
    ob = bpy.data.objects.new("PLOT_" + nm.replace(" ", "_"), cu)
    ob["note"] = v["note"]
    ob["element"] = 5
    C_LM.objects.link(ob)
    e = bpy.data.objects.new("PLOT_" + nm.replace(" ", "_") + "_centre", None)
    e.location = (v["centre"][0], v["centre"][1], float(L.zat(*v["centre"])))
    e["note"] = v["note"]
    C_LM.objects.link(e)
for nm, ring in PLAN["other_empty"].items():
    cu = bpy.data.curves.new("EMPTY_PLOT", "CURVE")
    sp = cu.splines.new("POLY")
    sp.points.add(len(ring) - 1)
    for k, (x, y) in enumerate(ring):
        sp.points[k].co = (x, y, float(L.zat(x, y)) + 0.5, 1)
    ob = bpy.data.objects.new("EMPTY_stadium_plot", cu)
    ob["note"] = nm
    C_LM.objects.link(ob)


# ============================================================================ cameras
def cam(name, eye_xy, target, lens, eye_h=1.5, z_abs=None, exposure=0.0, target_dz=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 20000
    ob = bpy.data.objects.new(name, cd)
    x, y = eye_xy
    if z_abs is None:
        zs_ = surf_z(x, y)
        z = (zs_ if zs_ is not None else float(L.zat(x, y))) + eye_h
    else:
        z = z_abs
    ob.location = (x, y, z)
    tz = target[2] if (len(target) > 2 and target[2] is not None) else z + target_dz
    d = Vector((target[0], target[1], tz)) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    ob["exposure_offset"] = exposure
    C_CAM.objects.link(ob)
    return ob


CAMS = json.load(open(os.path.join(D6, "cameras.json")))
for c in CAMS:
    cam(c["name"], c["eye"], c["target"], c["lens"], c.get("eye_h", 1.5), c.get("z_abs"), c.get("exposure", 0.0),
        c.get("target_dz", 0.0))
scene.camera = C_CAM.objects[0] if len(C_CAM.objects) else None

# ============================================================================ render settings (as element 4)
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
cy.glossy_bounces = 3
cy.transmission_bounces = 8
cy.volume_bounces = 1
cy.transparent_max_bounces = 12
cy.caustics_reflective = False
cy.caustics_refractive = False
cy.dicing_rate = 1.0
cy.offscreen_dicing_scale = 6.0
cy.max_subdivisions = 10
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Base Contrast"
scene.view_settings.exposure = -0.8

json.dump(REPORT, open(os.path.join(D6, "build_report_modern.json" if MODERN else "build_report.json"), "w"), indent=1)
bpy.ops.wm.save_as_mainfile(filepath=BLEND6, relative_remap=True)
log("saved", BLEND6)
