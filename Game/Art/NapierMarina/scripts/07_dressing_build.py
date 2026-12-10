"""Project A - Napier-Marina slice, element 7 (trees, street furniture, clutter, lighting) -> blend/07_dressing.blend

Run headless (after 07_dressing_plan.py, 07_dressing_signs.py, 07_blendkit_fetch.py, 06_assets_fetch.py):
    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python scripts/07_dressing_build.py

Context (linked, read-only): elements 1-4 as in element 6, plus element 6's B6_Buildings (blend/06_buildings.blend).
Collections
    D7_Trees, D7_Vegetation, D7_Furniture, D7_Poles_Cables, D7_Clutter   collection-instance empties + cable meshes
    D7_Sources (hidden)     one collection per asset (ready-made: BlendKit / Poly Haven; designed: lamps, PSC poles,
                            road-name posts, tree guards, wheelie bins, push cart)
    D7_NightLights (hidden by default)  spot lights under every lamp head; 06_buildings_render.py --night shows them
"""
import importlib.util
import glob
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
MB, ART = L.MB, L.ART
D6 = os.path.join(ART, "data", "06_buildings")
D7 = os.path.join(ART, "data", "07_dressing")
BK = os.path.join(ART, "blendkit", "models")
T0 = time.time()
BLEND7 = os.path.join(ART, "blend", "07_dressing.blend")
PL = json.load(open(os.path.join(D7, "placements.json")))
REPORT = {"assets": {}, "counts": {}}
ONLY = None
if "--only" in sys.argv:
    ONLY = [float(v) for v in sys.argv[sys.argv.index("--only") + 1].split(",")]


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def coll(name, parent=None, hide=False):
    c = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(c)
    if hide:
        c.hide_render = True
        c.hide_viewport = True
    return c


# ============================================================================ context (linked, read-only)
B2, B3, B4, B6 = (os.path.join(ART, "blend", n) for n in ("02_napier_bridge.blend", "03_roads.blend", "04_beach_sea.blend",
                                                         "06_buildings.blend"))
C_CTX = coll("CONTEXT_linked_elements_1_6")
with bpy.data.libraries.load(B4, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("E4R_Terrain", "E4_Sea", "E4_Beach", "E4_InlandWater",
                                                           "E4_Boats", "E1_Context_linked")]
    dst.worlds = ["W_Chennai_sky"]
    dst.objects = ["Sun_Chennai_1100"]
for c in dst.collections:
    C_CTX.children.link(c)
scene.world = dst.worlds[0]
WORLD_DAY = dst.worlds[0]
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
with bpy.data.libraries.load(B6, link=True, relative=True) as (src, dst):
    dst.collections = ["B6_Buildings"]
for c in dst.collections:
    C_CTX.children.link(c)
log("linked elements 1-6")

C_SRC = coll("D7_Sources", hide=True)
C_TREE = coll("D7_Trees")
C_VEG = coll("D7_Vegetation")
C_FUR = coll("D7_Furniture")
C_POL = coll("D7_Poles_Cables")
C_CLU = coll("D7_Clutter")
C_NIGHT = coll("D7_NightLights", hide=True)
C_CAM = coll("CAMERAS")

S = np.load(os.path.join(D6, "surfaces.npz"))
TRI = np.concatenate([S[k] for k in ("carriageway", "footpath", "median", "minor", "bridge")]).astype(np.float64)
BVH = BVHTree.FromPolygons([tuple(p) for p in TRI.reshape(-1, 3)], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(TRI))])
del TRI
# element 6 paving + building plinths are not in the BVH: resolve z on the paving with the element-1 ground + 5 cm
log("surface BVH ready")


def surf_z(x, y):
    hit = BVH.ray_cast(Vector((x, y, 80.0)), Vector((0, 0, -1)), 200.0)
    return None if hit[0] is None else hit[0].z


def zof(x, y, ground_off=0.0):
    z = surf_z(x, y)
    g = float(L.zat(x, y)) + ground_off
    return z if z is not None else g


# ============================================================================ asset sources
def source_from_blend(name, path, keep=None, drop_lod=True, scale=1.0, mat_fix=None):
    """append every object of a ready-made .blend into one hidden collection; instance offset = bottom centre"""
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        names = [n for n in src.objects if (keep is None or keep(n))]
        if drop_lod:
            names = [n for n in names if not any(t in n for t in ("LOD1", "LOD2", "LOD3", "LOD4", "LOD5"))]
        dst.objects = names
    c = bpy.data.collections.new("SRC_" + name)
    C_SRC.children.link(c)
    obs = [o for o in dst.objects if o is not None]
    for o in obs:
        c.objects.link(o)
    roots = [o for o in obs if o.parent is None or o.parent not in obs]
    if scale != 1.0:
        for o in roots:
            o.matrix_basis = Matrix.Scale(scale, 4) @ o.matrix_basis

    def wmat(o):
        # world matrix from the parent chain (objects in a hidden collection are not evaluated by the depsgraph)
        return wmat(o.parent) @ o.matrix_parent_inverse @ o.matrix_basis if o.parent else o.matrix_basis.copy()

    pts = []
    tris = 0
    for o in obs:
        if o.type == "MESH" and not o.hide_render:
            mw = wmat(o)
            pts += [mw @ Vector(v) for v in o.bound_box]
            tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c.instance_offset = ((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z)
    if mat_fix:
        mat_fix(obs)
    imgs = sorted(set(max(i.size[:]) for o in obs if o.type == "MESH" for m in o.data.materials if m and m.node_tree
                      for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image for i in [n.image]))
    REPORT["assets"][name] = {"tris": tris, "dims_m": [round(v, 2) for v in (mx - mn)], "tex_max": imgs[-1] if imgs else None,
                              "file": os.path.relpath(path, ART)}
    return c


def source_variants(name, path, mat_fix=None, max_n=8):
    """Poly Haven plant sets lay several variants side by side in one file: one hidden source collection per variant
    (LOD0 only), each with its own bottom-centre instance offset"""
    import re
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        allnames = list(src.objects)
    groups = {}
    for n in allnames:
        if re.search(r"_LOD[1-9]$", n):
            continue
        groups.setdefault(re.sub(r"_LOD0$", "", n), []).append(n)
    out = []
    for k, (g, names) in enumerate(sorted(groups.items())[:max_n]):
        out.append(source_from_blend(f"{name}_{k}", path, keep=lambda n, names=names: n in names, mat_fix=mat_fix))
    return out


def bk(name_part):
    f = glob.glob(os.path.join(BK, name_part + "*", "*.blend"))
    return f[0]


def ph(asset):
    return os.path.join(L.PHM, asset, f"{asset}_2k.blend")


def leaf_tint(obs, mult, sat=1.0):
    """darken / green-shift leaf materials of a ready-made tree (Chennai foliage is dark, dusty green)"""
    for o in obs:
        if o.type != "MESH":
            continue
        for m in o.data.materials:
            if not m or not m.node_tree or "_e7tint" in m:
                continue
            nt = m.node_tree
            for n in nt.nodes:
                if n.type == "BSDF_PRINCIPLED" and n.inputs["Base Color"].is_linked:
                    lk = n.inputs["Base Color"].links[0]
                    hsv = nt.nodes.new("ShaderNodeHueSaturation")
                    hsv.inputs["Saturation"].default_value = sat
                    hsv.inputs["Value"].default_value = 1.0
                    mul = nt.nodes.new("ShaderNodeMix")
                    mul.data_type = "RGBA"
                    mul.blend_type = "MULTIPLY"
                    mul.inputs[0].default_value = 1.0
                    mul.inputs[7].default_value = mult + (1,)
                    nt.links.new(lk.from_socket, hsv.inputs["Color"])
                    nt.links.new(hsv.outputs[0], mul.inputs[6])
                    nt.links.new(mul.outputs[2], n.inputs["Base Color"])
            m["_e7tint"] = 1


SRC = {}
SRC["palm_a"] = source_from_blend("palm_medium_dense", bk("palm-tree-medium"))
SRC["palm_b"] = source_from_blend("bent_coconut_palm", bk("bent-coconut-pal"))
SRC["tree_rain"] = source_from_blend("rain_tree_forest_tree", bk("forest-tree"),
                                     mat_fix=lambda obs: leaf_tint(obs, (0.55, 0.75, 0.45), 0.85))
SRC["tree_neem"] = source_from_blend("neem_tree", bk("tree_"), mat_fix=lambda obs: leaf_tint(obs, (0.80, 0.90, 0.70), 0.9))
SRC["tree_gulmohar"] = source_from_blend("jacaranda_as_gulmohar", ph("jacaranda_tree"), keep=lambda n: n == "jacaranda_tree_LOD0",
                                         mat_fix=lambda obs: leaf_tint(obs, (0.75, 0.85, 0.65), 0.9))
SRC["shrub"] = sum([source_variants(f"shrub_0{v}", ph(f"shrub_0{v}")) for v in (2, 3, 4)], [])
SRC["bougainvillea"] = source_variants("bougainvillea_from_shrub_01", ph("shrub_01"),
                                       mat_fix=lambda obs: leaf_tint(obs, (1.0, 0.55, 0.85), 1.4), max_n=5)
SRC["weed"] = source_variants("weed_plant_02", ph("weed_plant_02"))
SRC["nettle"] = source_variants("nettle_plant", ph("nettle_plant"))
SRC["grass"] = source_variants("grass_bermuda_01", ph("grass_bermuda_01"), max_n=12)
SRC["bench"] = source_from_blend("concrete_bench", bk("concrete-bench"))
SRC["bollard"] = source_from_blend("concrete_bollard", bk("concrete-bollard"))
SRC["bus_shelter"] = source_from_blend("bus_shelter", bk("bus-shelter"))
def paint_variety(obs, matname_part, cols):
    """per-instance paint colour (Object Info random) on one material of a ready-made vehicle"""
    for o in obs:
        if o.type != "MESH":
            continue
        for m in o.data.materials:
            if not m or matname_part not in m.name or "_e7paint" in m:
                continue
            nt = m.node_tree
            for n in nt.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    ramp = nt.nodes.new("ShaderNodeValToRGB")
                    ramp.color_ramp.interpolation = "CONSTANT"
                    els = ramp.color_ramp.elements
                    while len(els) < len(cols):
                        els.new(0.5)
                    for i, c in enumerate(cols):
                        els[i].position = i / len(cols)
                        els[i].color = L.srgb(c) + (1,)
                    oi = nt.nodes.new("ShaderNodeObjectInfo")
                    nt.links.new(oi.outputs["Random"], ramp.inputs[0])
                    nt.links.new(ramp.outputs[0], n.inputs["Base Color"])
            m["_e7paint"] = 1


SRC["scooter"] = source_from_blend("scooter", bk("scooter"), scale=1.22,
                                   mat_fix=lambda obs: paint_variety(obs, "car paint", [
                                       (0.75, 0.75, 0.74), (0.05, 0.05, 0.05), (0.55, 0.08, 0.08), (0.20, 0.30, 0.55),
                                       (0.40, 0.40, 0.42), (0.85, 0.85, 0.82), (0.30, 0.05, 0.08), (0.15, 0.35, 0.60)]))


def no_brand(obs):
    """plain rubber on the bicycle tyres (the asset's tyre-wall lettering shows a real tyre brand)"""
    rub = bpy.data.materials.get("M7_TyreRubber") or L.flat("M7_TyreRubber", (0.03, 0.03, 0.03), 0.7)
    for o in obs:
        if o.type == "MESH":
            for i, m in enumerate(o.data.materials):
                if m and ("Aufschrift" in m.name or "Streifen" in m.name):
                    o.data.materials[i] = rub


SRC["bicycle"] = source_from_blend("vintage_bicycle", bk("vintage-bicycle"),
                                   mat_fix=lambda obs: (no_brand(obs), paint_variety(obs, "rahmen", [
                                       (0.03, 0.03, 0.03), (0.03, 0.03, 0.03), (0.10, 0.12, 0.25), (0.35, 0.05, 0.05)])))
SRC["plastic_crate"] = [source_from_blend(f"plastic_crate_0{v}", ph(f"plastic_crate_0{v}")) for v in (1, 2, 3)]
SRC["crate"] = source_from_blend("wooden_crate_02", ph("wooden_crate_02"))
SRC["barrel"] = [source_from_blend("barrel_01", ph("Barrel_01")), source_from_blend("barrel_03", ph("barrel_03"))]
SRC["cardboard"] = source_from_blend("cardboard_box_01", ph("cardboard_box_01"))
SRC["chair"] = source_from_blend("plastic_monobloc_chair_01", ph("plastic_monobloc_chair_01"))
SRC["trashbag"] = source_from_blend("trashbag", ph("trashbag"))
SRC["cement_bag"] = source_from_blend("cement_bag", ph("cement_bag"))
SRC["bananas_crate"] = source_from_blend("bananas", ph("bananas"))
log("ready-made sources", len(REPORT["assets"]))

# designed models --------------------------------------------------------------
MAT = {
    "galv": L.flat("M7_Galvanised", (0.62, 0.63, 0.62), 0.38, metal=0.85, noise_dirt=0.8),
    "paint_g": L.flat("M7_PaintGreen", (0.10, 0.32, 0.20), 0.5, noise_dirt=0.7),
    "black": L.flat("M7_BlackPaint", (0.03, 0.03, 0.03), 0.5, noise_dirt=0.6),
    "led": L.flat("M7_LEDLens", (0.95, 0.93, 0.85), 0.2, emit=(1.0, 0.92, 0.78), emit_str=6.0),
    "raw": L.textured("M7_PSCConcrete", "plaster_grey_04", 1.2, (0.82, 0.82, 0.80), ao_grime=0.5),
    "porc": L.flat("M7_Porcelain", (0.85, 0.82, 0.75), 0.25),
    "cable": L.flat("M7_Cable", (0.02, 0.02, 0.02), 0.45),
    "brick": L.textured("M7_TreeGuardBrick", "large_red_bricks", 1.0, (0.95, 0.85, 0.80), ao_grime=0.6),
    "wood": L.textured("M7_CartWood", "weathered_planks", 1.5, (0.80, 0.62, 0.45)),
    "tarp": L.flat("M7_TarpBlue", (0.10, 0.30, 0.65), 0.7, noise_dirt=0.6),
    "bin": L.flat("M7_BinGreen", (0.08, 0.35, 0.18), 0.45, noise_dirt=0.8),
    "rubber": L.flat("M7_Rubber", (0.03, 0.03, 0.03), 0.8),
    "sheet": L.textured("M7_Sheet", "rusty_corrugated_iron", 2.0, (0.9, 0.9, 0.9)),
}
for f in sorted(os.listdir(os.path.join(D7, "signs"))):
    MAT["sign_" + os.path.splitext(f)[0]] = L.sign_material(os.path.join(D7, "signs", f))


def designed(name, mb):
    me = mb.build(name, MAT)
    ob = bpy.data.objects.new(name, me)
    c = bpy.data.collections.new("SRC_" + name)
    C_SRC.children.link(c)
    c.objects.link(ob)
    REPORT["assets"][name] = {"tris": sum(len(p.vertices) - 2 for p in me.polygons), "designed": True}
    return c


def uv01(me, matname, vertical=False):
    uvl = me.uv_layers[0].data
    for poly in me.polygons:
        if me.materials[poly.material_index].name != matname:
            continue
        cs = [me.vertices[v].co for v in poly.vertices]
        n = poly.normal
        ax = 0 if abs(n.y) > abs(n.x) else 1
        us = [c[ax] for c in cs]
        zs = [c.z for c in cs]
        for li, vi in zip(poly.loop_indices, poly.vertices):
            c = me.vertices[vi].co
            u = (c[ax] - min(us)) / max(max(us) - min(us), 1e-6)
            if (n.y < 0 and ax == 0) or (n.x > 0 and ax == 1):
                pass
            else:
                u = 1 - u
            uvl[li].uv = (u, (c.z - min(zs)) / max(max(zs) - min(zs), 1e-6))


def lamp_mb(double=False):
    """Chennai road lamp: galvanised octagonal pole 9 m on a concrete pedestal, 1.8 m upswept arm(s), flat LED head.
    Local: pole at origin, arm along +x (towards the road)."""
    m = MB()
    m.box(-0.3, 0.3, -0.3, 0.3, -0.4, 0.35, "raw")
    m.box(-0.2, 0.2, -0.2, 0.2, 0.35, 0.37, "galv")
    m.cyl(0, 0, 0.37, 9.0, 0.09, "galv", 8, r1=0.055)
    m.box(-0.07, 0.07, -0.1, -0.08, 1.2, 1.55, "galv")       # door
    for side in ([1, -1] if double else [1]):
        pts = [(0.0, 8.6), (0.5, 8.85), (1.1, 9.05), (1.8, 9.15)]
        for (xa, za), (xb, zb) in zip(pts[:-1], pts[1:]):
            m.face([(side * xa, -0.035, za), (side * xb, -0.035, zb), (side * xb, -0.035, zb + 0.07), (side * xa, -0.035, za + 0.07)], "galv")
            m.face([(side * xa, 0.035, za), (side * xb, 0.035, zb), (side * xb, 0.035, zb + 0.07), (side * xa, 0.035, za + 0.07)], "galv")
            m.face([(side * xa, -0.035, za + 0.07), (side * xb, -0.035, zb + 0.07), (side * xb, 0.035, zb + 0.07), (side * xa, 0.035, za + 0.07)], "galv")
        hx0, hx1 = (1.6, 2.35) if side > 0 else (-2.35, -1.6)
        m.box(hx0, hx1, -0.16, 0.16, 9.08, 9.2, "galv")
        m.box(hx0 + 0.05, hx1 - 0.05, -0.12, 0.12, 9.06, 9.08, "led")
    return m


SRC["lamp_main"] = designed("lamp_main_chennai", lamp_mb(False))
SRC["lamp_median"] = designed("lamp_median_chennai", lamp_mb(True))


def epole_mb():
    """PSC (prestressed concrete) distribution pole 8 m, tapered rectangular section, steel cross-arm with 4 pin
    insulators, a small street-light bracket. Local: cross-arm along x (across the road), pole axis z."""
    m = MB()
    n = 6
    for k in range(n):
        z0, z1 = -0.8 + 8.8 * k / n, -0.8 + 8.8 * (k + 1) / n
        a0, a1 = 0.20 - 0.08 * k / n, 0.20 - 0.08 * (k + 1) / n
        b0, b1 = 0.075, 0.07
        m.face([(-a0, -b0, z0), (a0, -b0, z0), (a1, -b1, z1), (-a1, -b1, z1)], "raw")
        m.face([(a0, b0, z0), (-a0, b0, z0), (-a1, b1, z1), (a1, b1, z1)], "raw")
        m.face([(a0, -b0, z0), (a0, b0, z0), (a1, b1, z1), (a1, -b1, z1)], "raw")
        m.face([(-a0, b0, z0), (-a0, -b0, z0), (-a1, -b1, z1), (-a1, b1, z1)], "raw")
    m.face([(-0.12, -0.07, 8.0), (0.12, -0.07, 8.0), (0.12, 0.07, 8.0), (-0.12, 0.07, 8.0)], "raw")
    m.box(-0.75, 0.75, 0.08, 0.13, 7.55, 7.62, "galv")
    m.box(-0.03, 0.03, 0.08, 0.13, 7.0, 7.55, "galv")
    for x in (-0.65, -0.25, 0.25, 0.65):
        m.cyl(x, 0.105, 7.62, 7.72, 0.02, "galv", 6)
        m.cyl(x, 0.105, 7.72, 7.84, 0.045, "porc", 10, r1=0.03)
    m.box(0.12, 0.2, -0.06, 0.06, 6.0, 6.05, "galv")          # light bracket towards the road (+x)
    m.box(0.2, 0.9, -0.03, 0.03, 6.05, 6.1, "galv")
    m.box(0.85, 1.15, -0.12, 0.12, 5.98, 6.06, "galv")
    m.box(0.88, 1.12, -0.09, 0.09, 5.965, 5.98, "led")
    return m


SRC["epole"] = designed("psc_pole", epole_mb())


def roadsign_mb(sign):
    m = MB()
    m.cyl(0, 0, -0.3, 2.9, 0.035, "galv", 8)
    m.box(-0.62, 0.62, -0.03, 0.0, 2.3, 2.75, "galv")
    m.face([(-0.6, -0.031, 2.32), (0.6, -0.031, 2.32), (0.6, -0.031, 2.73), (-0.6, -0.031, 2.73)], "sign_" + sign)
    m.face([(0.6, 0.001, 2.32), (-0.6, 0.001, 2.32), (-0.6, 0.001, 2.73), (0.6, 0.001, 2.73)], "sign_" + sign)
    return m


def tree_guard_mb():
    """round brick tree guard with a perforated top course (Chennai footpath trees)"""
    m = MB()
    r, h = 0.55, 0.9
    for k in range(12):
        a0, a1 = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
        for (rr, mm) in ((r, "brick"), (r - 0.11, "brick")):
            pass
        p0o, p1o = (r * math.cos(a0), r * math.sin(a0)), (r * math.cos(a1), r * math.sin(a1))
        p0i, p1i = ((r - 0.11) * math.cos(a0), (r - 0.11) * math.sin(a0)), ((r - 0.11) * math.cos(a1), (r - 0.11) * math.sin(a1))
        top = h if k % 2 == 0 else h - 0.12
        m.face([(p0o[0], p0o[1], -0.1), (p1o[0], p1o[1], -0.1), (p1o[0], p1o[1], top), (p0o[0], p0o[1], top)], "brick")
        m.face([(p1i[0], p1i[1], -0.1), (p0i[0], p0i[1], -0.1), (p0i[0], p0i[1], top), (p1i[0], p1i[1], top)], "brick")
        m.face([(p0o[0], p0o[1], top), (p1o[0], p1o[1], top), (p1i[0], p1i[1], top), (p0i[0], p0i[1], top)], "brick")
    return m


SRC["tree_guard"] = designed("tree_guard_brick", tree_guard_mb())


def bin_mb():
    """240 l wheelie bin (municipal green)"""
    m = MB()
    m.box(-0.29, 0.29, -0.36, 0.36, 0.06, 1.0, "bin")
    m.box(-0.31, 0.31, -0.39, 0.39, 1.0, 1.05, "bin")
    m.box(-0.31, 0.31, 0.36, 0.42, 0.95, 1.0, "bin")
    for x in (-0.25, 0.25):
        m.cyl(x, 0.33, 0.0, 0.0001, 0.1, "rubber", 10)
        m.box(x - 0.03, x + 0.03, 0.27, 0.39, 0.0, 0.18, "rubber")
    return m


SRC["bin"] = designed("wheelie_bin", bin_mb())


def cart_mb():
    """push cart (thallu vandi): plank deck on two cycle wheels, tarp canopy on poles, bananas / produce on top"""
    m = MB()
    m.box(-0.75, 0.75, -0.45, 0.45, 0.62, 0.7, "wood")
    m.box(-0.75, 0.75, -0.47, -0.45, 0.7, 0.85, "wood")
    m.box(-0.75, 0.75, 0.45, 0.47, 0.7, 0.85, "wood")
    for x in (-0.75, 0.75):
        m.box(x - 0.02, x + 0.02, -0.45, 0.45, 0.7, 0.85, "wood")
    for y in (-0.5, 0.5):
        m.cyl(0.1, y, 0.35, 0.35 + 0.0001, 0.34, "rubber", 16)
        rim = MB()
        rim.cyl(0, 0, -0.02, 0.02, 0.34, "rubber", 18)
        for fc, mm in zip(rim.f, rim.m):
            m.face([(0.1 + rim.v[i][0], y + rim.v[i][2], 0.35 + rim.v[i][1]) for i in fc], mm)
    m.box(-1.25, -0.75, -0.03, 0.03, 0.66, 0.7, "wood")
    for (x, y) in ((-0.72, -0.42), (0.72, -0.42), (-0.72, 0.42), (0.72, 0.42)):
        m.cyl(x, y, 0.7, 1.9, 0.015, "black", 6)
    m.face([(-0.85, -0.6, 1.95), (0.85, -0.6, 1.95), (0.85, 0.6, 1.85), (-0.85, 0.6, 1.85)], "tarp")
    m.face([(-0.85, 0.6, 1.85), (0.85, 0.6, 1.85), (0.85, -0.6, 1.95), (-0.85, -0.6, 1.95)], "tarp")
    return m


SRC["cart"] = designed("push_cart", cart_mb())
RSIGN = {}
for f in os.listdir(os.path.join(D7, "signs")):
    if f.startswith("road_"):
        k = os.path.splitext(f)[0]
        c = designed("roadsign_" + k, roadsign_mb(k))
        ob = c.objects[0]
        uv01(ob.data, "M6_Sign_" + k)
        RSIGN[k] = c
# bus shelter ad panels -> invented poster; shelter name board
pmat = MAT["sign_poster_kaveri_tea"]
for o in SRC["bus_shelter"].objects:
    if o.type == "MESH":
        for i, mm in enumerate(o.data.materials):
            if mm and "Advertising" in mm.name:
                o.data.materials[i] = pmat
log("designed sources ready")


# ============================================================================ placement
def inst(src, xy, z, yaw, scale, target, name):
    e = bpy.data.objects.new(name, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = src
    e.location = (xy[0], xy[1], z)
    e.rotation_euler = (0, 0, math.radians(yaw))
    e.scale = (scale, scale, scale)
    target.objects.link(e)
    return e


rng = random.Random(7070)
cnt = {}
TARGET = {"tree_rain": C_TREE, "tree_neem": C_TREE, "tree_gulmohar": C_TREE, "palm_a": C_TREE, "palm_b": C_TREE,
          "shrub": C_VEG, "bougainvillea": C_VEG, "weed": C_VEG, "nettle": C_VEG, "grass": C_VEG,
          "lamp_main": C_FUR, "lamp_median": C_FUR, "bench": C_FUR, "bin": C_FUR, "bollard": C_FUR, "bus_shelter": C_FUR,
          "roadsign": C_FUR, "epole": C_POL}
LAMP_HEADS = []
TARGET_H = {"weed": 0.45, "nettle": 0.5, "grass": 0.25, "bougainvillea": 1.6, "shrub": 1.2}
for k, p in enumerate(PL["placements"]):
    x, y = p["xy"]
    if ONLY and not (ONLY[0] <= x <= ONLY[2] and ONLY[1] <= y <= ONLY[3]):
        continue
    ty = p["type"]
    tgt = TARGET.get(ty, C_CLU)
    z = zof(x, y, 0.05)
    if ty == "roadsign":
        src = RSIGN.get(p["sign"])
        if src is None:
            continue
    elif ty in ("plastic_crate", "barrel", "shrub", "weed", "nettle", "grass", "bougainvillea"):
        src = rng.choice(SRC[ty])
    else:
        src = SRC.get(ty)
    if src is None:
        continue
    sc = p.get("scale", 1.0)
    yaw = p.get("yaw", 0.0)
    if ty in TARGET_H:
        hgt = REPORT["assets"][src.name[4:]]["dims_m"][2] if src.name[4:] in REPORT["assets"] else 0.0
        if hgt > 1e-3:
            sc *= min(TARGET_H[ty] / hgt, 6.0 if ty in ("shrub", "bougainvillea") else 2.5)        # e.g. weed variants are 4-30 cm: Parthenium-type weeds 0.3-0.6 m
    if ty in ("tree_rain", "tree_neem", "tree_gulmohar", "palm_a", "palm_b"):
        z -= 0.08                     # trunk flare a little into the ground / tree pit
        if p.get("guard"):
            inst(SRC["tree_guard"], (x, y), z + 0.05, rng.uniform(0, 360), 1.0, C_FUR, f"D7_treeguard_{k}")
    if ty == "bus_shelter":
        sc = 1.0
        e = inst(src, (x, y), z, yaw + 180.0, 1.0, tgt, f"D7_{ty}_{k}")
        e.scale = (0.62, 1.0, 1.0)          # one 9 m shelter instead of the asset's 15 m double
    elif ty in ("plastic_crate", "crate", "cardboard") and p.get("stack", 1) > 1:
        for j in range(p["stack"]):
            inst(src, (x, y), z + j * 0.30 * sc, yaw + rng.uniform(-8, 8), sc, tgt, f"D7_{ty}_{k}_{j}")
    elif ty == "epole":
        inst(src, (x, y), z, yaw + 90.0, sc, tgt, f"D7_{ty}_{k}")      # cross-arm across the road
    else:
        inst(src, (x, y), z, yaw, sc, tgt, f"D7_{ty}_{k}")
    cnt[ty] = cnt.get(ty, 0) + 1
    if ty in ("lamp_main", "lamp_median"):
        a = math.radians(yaw)
        for side in ([1, -1] if ty == "lamp_median" else [1]):
            hx = (x + side * 1.98 * math.cos(a), y + side * 1.98 * math.sin(a), z + 9.05)
            LAMP_HEADS.append(hx)
    if ty == "epole":
        a = math.radians(yaw)
        LAMP_HEADS.append((x - 1.0 * math.sin(a), y + 1.0 * math.cos(a), z + 5.95))
log("instances", sum(cnt.values()), cnt)

# overhead cables between consecutive PSC poles (catenary, 4 conductors on the cross-arm insulators)
cm = MB()
ncab = 0
PP = PL["placements"]
for chain in PL["pole_chains"]:
    for a, b in zip(chain[:-1], chain[1:]):
        pa, pb = PP[a], PP[b]
        if ONLY and not (ONLY[0] <= pa["xy"][0] <= ONLY[2] and ONLY[1] <= pa["xy"][1] <= ONLY[3]):
            continue
        A = np.array(pa["xy"])
        Bp = np.array(pb["xy"])
        if np.linalg.norm(Bp - A) > 45:
            continue
        za, zb = zof(*A, 0.05), zof(*Bp, 0.05)
        ya, yb = math.radians(pa["yaw"]), math.radians(pb["yaw"])
        for xo in (-0.65, -0.25, 0.25, 0.65):
            # cross-arm runs across the road (local x); the yaw is along the road, so the arm offset is perpendicular
            oa = np.array([math.cos(ya + math.pi / 2), math.sin(ya + math.pi / 2)]) * xo
            ob_ = np.array([math.cos(yb + math.pi / 2), math.sin(yb + math.pi / 2)]) * xo
            P0 = np.r_[A + oa, za + 7.84]
            P1 = np.r_[Bp + ob_, zb + 7.84]
            L_ = np.linalg.norm(P1 - P0)
            sag = 0.012 * L_ + 0.15
            pts = [P0 + (P1 - P0) * (j / 12) - np.array([0, 0, sag * 4 * (j / 12) * (1 - j / 12)]) for j in range(13)]
            r = 0.007
            for j in range(12):
                q0, q1 = pts[j], pts[j + 1]
                cm.face([(q0[0], q0[1], q0[2] - r), (q1[0], q1[1], q1[2] - r), (q1[0], q1[1], q1[2] + r), (q0[0], q0[1], q0[2] + r)], "cable")
                d = (q1 - q0)[:2]
                d = d / max(np.linalg.norm(d), 1e-9)
                nn = np.array([-d[1], d[0]]) * r
                cm.face([(q0[0] - nn[0], q0[1] - nn[1], q0[2]), (q1[0] - nn[0], q1[1] - nn[1], q1[2]), (q1[0] + nn[0], q1[1] + nn[1], q1[2]),
                         (q0[0] + nn[0], q0[1] + nn[1], q0[2])], "cable")
            ncab += 1
if cm.f:
    me = cm.build("D7_overhead_cables", MAT)
    C_POL.objects.link(bpy.data.objects.new("D7_overhead_cables", me))
log("cable spans", ncab)

# night lights (hidden by default; the render script's --night shows them)
for k, h in enumerate(LAMP_HEADS):
    ld = bpy.data.lights.new(f"D7_lamp_{k}", "SPOT")
    ld.energy = 2500.0
    ld.spot_size = math.radians(120)
    ld.spot_blend = 0.6
    ld.color = (1.0, 0.88, 0.72)
    ld.shadow_soft_size = 0.25
    lo = bpy.data.objects.new(f"D7_lamp_{k}", ld)
    lo.location = h
    C_NIGHT.objects.link(lo)
REPORT["lamp_heads"] = len(LAMP_HEADS)
# night world (local; the day world is linked read-only)
wn = bpy.data.worlds.new("W7_Chennai_night")
wn.use_nodes = True
bg = wn.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (0.004, 0.006, 0.012, 1)
bg.inputs["Strength"].default_value = 1.0
wn["night"] = 1
wn.use_fake_user = True          # no user otherwise -> dropped on save


# ============================================================================ cameras: element-6 set + element-7 close-ups
def cam(name, eye_xy, target, lens, eye_h=1.5, z_abs=None, target_dz=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 20000
    ob = bpy.data.objects.new(name, cd)
    x, y = eye_xy
    z = z_abs if z_abs is not None else zof(x, y) + eye_h
    ob.location = (x, y, z)
    tz = target[2] if (len(target) > 2 and target[2] is not None) else z + target_dz
    ob.rotation_euler = (Vector((target[0], target[1], tz)) - ob.location).to_track_quat("-Z", "Y").to_euler()
    C_CAM.objects.link(ob)
    return ob


for c in json.load(open(os.path.join(D6, "cameras.json"))):
    cam(c["name"], c["eye"], c["target"], c["lens"], c.get("eye_h", 1.5), c.get("z_abs"), c.get("target_dz", 0.0))
for c in json.load(open(os.path.join(D7, "cameras.json"))):
    cam(c["name"], c["eye"], c["target"], c["lens"], c.get("eye_h", 1.5), c.get("z_abs"), c.get("target_dz", 0.0))
scene.camera = C_CAM.objects[0]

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
cy.transparent_max_bounces = 24
cy.caustics_reflective = False
cy.caustics_refractive = False
cy.dicing_rate = 1.0
cy.offscreen_dicing_scale = 6.0
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Base Contrast"
scene.view_settings.exposure = -0.8
REPORT["counts"] = cnt
json.dump(REPORT, open(os.path.join(D7, "build_report.json"), "w"), indent=1)
bpy.ops.wm.save_as_mainfile(filepath=BLEND7, relative_remap=True)
log("saved", BLEND7)
