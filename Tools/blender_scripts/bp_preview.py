"""Preview renders for the building-parts kit: a labelled contact sheet and street renders of a Chennai shop-house row built
from plain boxes dressed with the parts. Cycles on the CPU only (helpers from cw_preview, unchanged).

Ground, road and pavement use Poly Haven CC0 textures already in Data/Source/polyhaven (preview only, not part of the kit).
"""
import math
import os
import random

import bpy
from mathutils import Euler, Matrix, Vector

import cw_preview as CP
from bp_geom import BGeo, catenary

_VM = [None]
_TEX = [None]


def mat(slot, variant):
    return _VM[0](slot, variant, _TEX[0])


def inst(objs, name, loc, yaw=0.0, ov=None, scale=None):
    src = objs[name]
    ob = bpy.data.objects.new("PV_" + name, src.data)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = Euler((0, 0, yaw))
    if scale:
        ob.scale = scale
    if ov:
        for i, m in enumerate(src.data.materials):
            slot = m.name.split("_")[2]
            if slot in ov:
                ob.material_slots[i].link = "OBJECT"
                ob.material_slots[i].material = mat(slot, ov[slot])
    return ob


def geo_object(name, g, slot_vars, loc=(0, 0, 0), yaw=0.0):
    order = []
    for _p, _u, s in g.polys:
        if s not in order:
            order.append(s)
    me = g.to_mesh(name, order)
    for s in order:
        me.materials.append(mat(s, slot_vars.get(s)))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = Euler((0, 0, yaw))
    return ob


def label(text, loc, size=0.14):
    cu = bpy.data.curves.new("PV_lbl", "FONT")
    cu.body = text
    cu.size = size
    cu.align_x = "CENTER"
    ob = bpy.data.objects.new("PV_lbl", cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = Euler((math.pi / 2, 0, 0))
    m = bpy.data.materials.get("PV_Label") or bpy.data.materials.new("PV_Label")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.03, 0.03, 0.03, 1)
    cu.materials.append(m)


def width(objs, name, label_min=0.0):
    xs = [v.co.x for v in objs[name].data.vertices]
    return min(xs), max(min(xs) + label_min, max(xs))


def clear():
    for ob in list(bpy.context.scene.objects):
        bpy.data.objects.remove(ob)


# ------------------------------------------------------------------ contact sheet
ROWS = [
    # (row title, ledge depth, row height, wall backdrop?, [(piece, overrides, label)])
    ("rooftop", 4.6, 4.6, True, ["SM_BP_Roof_Mumty", "SM_BP_Roof_Mumty_Tank", "SM_BP_Roof_Tank_1000L", "SM_BP_Roof_Tank_500L_Stand",
                                  "SM_BP_Roof_DishCluster", "SM_BP_Roof_Clothesline", "SM_BP_Roof_Parapet_3m", "SM_BP_Roof_Parapet_Jali_3m",
                                  "SM_BP_Roof_Parapet_1m"]),
    ("ground floor", 1.9, 4.9, True, ["SM_BP_Shop_Shutter_Closed", "SM_BP_Shop_Shutter_Half", "SM_BP_Shop_Shutter_Open",
                                      "SM_BP_Wall_MeterCluster", "SM_BP_Entrance_Canopy", "SM_BP_Entrance_Steps_Ramp"]),
    ("signs", 0.6, 2.3, True, ["SM_BP_Sign_Flex_A", "SM_BP_Sign_Flex_B", "SM_BP_Sign_Flex_C", "SM_BP_Sign_Flex_D", "SM_BP_TubeLight_Bracket"]),
    ("signs2", 0.6, 1.6, True, ["SM_BP_Sign_Paint_A", "SM_BP_Sign_Paint_B", "SM_BP_Sign_Paint_C", "SM_BP_Sign_Paint_D"]),
    ("windows", 1.0, 2.2, True, ["SM_BP_Window_1p2_Bars", "SM_BP_Window_1p2_Diamond", "SM_BP_Window_1p5_Scroll", "SM_BP_Window_1p5_Box",
                                 "SM_BP_Window_1p8_Bars", "SM_BP_Window_0p6_Louvre", "SM_BP_Ventilator_Jali", "SM_BP_Chajja_3m"]),
    ("balconies and services", 1.3, 3.0, True, ["SM_BP_Balcony_Grille_3m", "SM_BP_Balcony_Parapet_3m", "SM_BP_Wall_AC_Outdoor",
                                                "SM_BP_Wall_AC_Caged", "SM_BP_Wall_Dish", "SM_BP_Wall_Drainpipe_Shoe", "SM_BP_Wall_Drainpipe_3p2m",
                                                "SM_BP_Wall_Drainpipe_Top"]),
]
GAP = 0.7


def contact_sheet(objs, out, root, samples, log):
    clear()
    CP._world(40, 195)
    z = 0.0
    total_w = 0.0
    layout = []
    for title, ledge, rh, wall, names in ROWS:
        w = sum(width(objs, n, 1.3)[1] - width(objs, n, 1.3)[0] for n in names) + GAP * (len(names) + 1)
        total_w = max(total_w, w)
        layout.append((title, ledge, rh, wall, names, w))
    for title, ledge, rh, wall, names, w in layout:
        x = (total_w - w) / 2 + GAP
        if wall:
            g = BGeo(wave=0.0)
            g.box(-0.5, total_w + 0.5, 0.0, 0.3, z - 0.25, z + rh - 0.05, "Paint", skip=("+y",))
            g.box(-0.5, total_w + 0.5, -ledge, 0.0, z - 0.25, z, "Concrete", skip=("+y",))
            geo_object("PV_wall", g, {"Paint": "limewash", "Concrete": "cement"})
        for n in names:
            x0, x1 = width(objs, n, 1.3)
            zz = z
            if n == "SM_BP_Entrance_Canopy":
                zz = z + 0.45
            if n == "SM_BP_Wall_MeterCluster":
                zz = z + 1.3
            if n in ("SM_BP_Window_0p6_Louvre", "SM_BP_Ventilator_Jali"):
                zz = z + 0.6
            if n == "SM_BP_Wall_Dish":
                zz = z + 1.2
            if n.startswith("SM_BP_Wall_AC"):
                zz = z + 0.6
            if n == "SM_BP_Chajja_3m":
                zz = z + 1.4
            if n == "SM_BP_TubeLight_Bracket":
                zz = z + 0.5
            if n == "SM_BP_Wall_Drainpipe_3p2m":
                inst(objs, n, (x - x0, 0, z - 0.2), scale=(1, 1, 0.75))
            elif n == "SM_BP_Wall_Drainpipe_Top":
                inst(objs, n, (x - x0, 0, z + 1.5))
            elif n.startswith("SM_BP_Roof_Parapet"):
                g = BGeo(wave=0.0)
                g.box(x - 0.2, x + x1 - x0 + 0.2, -2.2, -1.0, z, z + 0.25, "Concrete")
                geo_object("PV_slab", g, {"Concrete": "cement"})
                inst(objs, n, (x - x0, -2.2, z + 0.25), ov={"Paint": "terracotta"})
            elif n.startswith("SM_BP_Roof_"):
                inst(objs, n, (x - x0, -0.5, z))
            else:
                inst(objs, n, (x - x0, 0, zz))
            if n == "SM_BP_Entrance_Canopy":
                g = BGeo(wave=0.0)
                g.box(x - 0.6, x + 1.6, -0.3, 0, z, z + 0.45, "Concrete", skip=("+y",))
                geo_object("PV_plinth", g, {"Concrete": "cement"})
            label(n.replace("SM_BP_", ""), (x + (x1 - x0) / 2, -ledge - 0.01, z - 0.2), 0.12 if title != "rooftop" else 0.15)
            x += x1 - x0 + GAP
        z += rh
    soil = CP._ph_material(root, "concrete_pavement", 3.0, tint=(0.6, 0.6, 0.6))
    CP._plane("PV_ground", -30, total_w + 30, -40, 30, -0.25, soil)
    H = z
    CP._camera((total_w / 2, -60.0, H / 2 + 7.0), (total_w / 2, 0.0, H / 2 - 0.3), lens=50, ortho=max(total_w * 1.04, H * 1.45))
    CP._setup_render(samples, (3200, 2300), out)
    bpy.ops.render.render(write_still=True)
    log("RENDER " + out)


# ------------------------------------------------------------------ street: Chennai shop-house row
PAINTS = ["peach", "skyblue", "lightgreen", "cream", "terracotta", "paleyellow", "lilac", "white"]


def building(objs, spec, ox, oy, yaw, rng):
    """spec: dict(bays, storeys, paint, gf=[...], floors=[[...], ...], roof=[...], ac=[...], pipe=bool, plinth=0.0)."""
    M = Matrix.Translation((ox, oy, 0)) @ Matrix.Rotation(yaw, 4, "Z")
    W = spec["bays"] * 3.0
    H = spec["storeys"] * 3.2
    Dd = 11.0
    g = BGeo(uoff=rng.uniform(0, 2), wave=0.0)
    g.box(0, W, 0, Dd, -0.3, H, "Paint", skip=("-z", "+z"))
    g.poly([(0, 0, H), (W, 0, H), (W, Dd, H), (0, Dd, H)], "Concrete")
    geo = geo_object("PV_bldg", g, {"Paint": spec["paint"], "Concrete": "cement"})
    geo.matrix_world = M
    paint = {"Paint": spec["paint"]}

    def put(name, x, y, z, local_yaw=0.0, ov=None, scale=None):
        o = dict(paint)
        o.update(ov or {})
        p = M @ Vector((x, y, z))
        inst(objs, name, tuple(p), yaw + local_yaw, o, scale)

    for b, item in enumerate(spec.get("gf", [])):
        if item is None:
            continue
        name, ov = item[0], (item[1] if len(item) > 1 else {})
        x0, x1 = width(objs, name)
        if name.startswith("SM_BP_Shop"):
            put(name, b * 3.0, 0, 0, ov=ov)
            if len(item) > 2 and item[2]:
                put(item[2], b * 3.0, -0.0, 3.10)
                put("SM_BP_TubeLight_Bracket", b * 3.0 + 0.85, 0, 4.07)
        elif name == "SM_BP_Entrance_Canopy":
            put("SM_BP_Entrance_Steps_Ramp", b * 3.0 + 0.2, 0, 0)
            put(name, b * 3.0 + 0.2 - 0.0, 0, 0.45, ov=ov)
        else:
            put(name, b * 3.0 + 1.5 - (x1 - x0) / 2, 0, item[3] if len(item) > 3 else 1.25, ov=ov)
    for f, row in enumerate(spec.get("floors", [])):
        zf = (f + 1) * 3.2
        for b, item in enumerate(row):
            if item is None:
                continue
            name, ov = item[0], (item[1] if len(item) > 1 else {})
            x0, x1 = width(objs, name)
            if name.startswith("SM_BP_Balcony"):
                put(name, b * 3.0, 0, zf - 0.125, ov=ov)
            elif name == "SM_BP_Chajja_3m":
                put(name, b * 3.0, 0, zf + 2.25, ov=ov)
            else:
                put(name, b * 3.0 + 1.5 - (x1 - x0) / 2, 0, zf + (1.55 if "Louvre" in name else 0.8), ov=ov)
    for (name, bx, fl, dx) in spec.get("wall", []):
        put(name, bx * 3.0 + dx, 0, fl * 3.2 + (0.05 if "AC" in name else 1.6))
    if spec.get("pipe", True):
        px = W - 0.25
        put("SM_BP_Wall_Drainpipe_Shoe", px, 0, 0)
        z = 0.6
        top = H - 0.74
        while z < top - 0.05:
            seg = min(3.2, top - z)
            put("SM_BP_Wall_Drainpipe_3p2m", px, 0, z, scale=(1, 1, seg / 3.2))
            z += seg
        put("SM_BP_Wall_Drainpipe_Top", px, 0, top)
    # roof parapets all round, then roof furniture
    pv = {"Paint": spec["paint"]}
    for k in range(int(W // 3)):
        put("SM_BP_Roof_Parapet_Jali_3m" if spec.get("jali") else "SM_BP_Roof_Parapet_3m", k * 3.0, 0, H, ov=pv)
    rem = W - int(W // 3) * 3
    if rem > 0.05:
        put("SM_BP_Roof_Parapet_1m", W - rem, 0, H, ov=pv, scale=(rem, 1, 1))
    for side_x, sy, n in ((0.0, Dd, -math.pi / 2), (W, 0.0, math.pi / 2)):
        for k in range(int(math.ceil(Dd / 3))):
            ln = min(3.0, Dd - k * 3)
            yy = sy - k * 3 if n < 0 else sy + k * 3
            put("SM_BP_Roof_Parapet_3m", side_x, yy, H, local_yaw=n, ov=pv, scale=(ln / 3.0, 1, 1))
    for (name, x, y, ov) in spec.get("roof", []):
        put(name, x, y, H, ov=ov)
    return W


ROW_A = [
    dict(bays=3, storeys=3, paint="peach",
         gf=[("SM_BP_Shop_Shutter_Closed", {"Shutter": "galvanised"}, "SM_BP_Sign_Flex_A"),
             ("SM_BP_Shop_Shutter_Open", {"Shutter": "green", "Paint": "peach"}, "SM_BP_Sign_Paint_B"),
             ("SM_BP_Shop_Shutter_Half", {"Shutter": "slate", "Paint": "peach"}, "SM_BP_Sign_Flex_D")],
         floors=[[("SM_BP_Window_1p2_Bars",), ("SM_BP_Window_1p8_Bars", {"Metal": "green"}), ("SM_BP_Window_1p2_Bars",)],
                 [("SM_BP_Window_1p2_Diamond",), ("SM_BP_Window_1p5_Box",), ("SM_BP_Window_1p2_Diamond",)]],
         wall=[("SM_BP_Wall_AC_Outdoor", 0, 2, 2.0), ("SM_BP_Wall_Dish", 2, 1, 2.35)],
         roof=[("SM_BP_Roof_Mumty_Tank", 5.6, 8.5, {}), ("SM_BP_Roof_DishCluster", 1.0, 6.0, {}), ("SM_BP_Roof_Clothesline", 1.0, 9.6, {})]),
    dict(bays=2, storeys=2, paint="skyblue", jali=True,
         gf=[("SM_BP_Shop_Shutter_Open", {"Shutter": "galvanised", "Paint": "skyblue"}, "SM_BP_Sign_Flex_B"),
             ("SM_BP_Shop_Shutter_Closed", {"Shutter": "grey", "Paint": "skyblue"}, "SM_BP_Sign_Paint_A")],
         floors=[[("SM_BP_Window_1p8_Bars",), ("SM_BP_Window_1p5_Scroll",)]],
         wall=[("SM_BP_Wall_AC_Caged", 1, 1, 2.1)],
         roof=[("SM_BP_Roof_Tank_1000L", 2.0, 4.5, {}), ("SM_BP_Roof_Tank_500L_Stand", 3.6, 4.2, {})]),
    dict(bays=2, storeys=2, paint="lightgreen", pipe=True,
         gf=[("SM_BP_Entrance_Canopy", {"Trim": "white"}), ("SM_BP_Window_1p2_Bars", {"Metal": "black"}, None, 1.25)],
         floors=[[("SM_BP_Balcony_Parapet_3m", {"Paint": "lightgreen"}), ("SM_BP_Window_1p5_Scroll", {"Metal": "maroon"})]],
         wall=[("SM_BP_Wall_MeterCluster", 1, 0, 1.9), ("SM_BP_Wall_AC_Outdoor", 1, 1, 0.1)],
         roof=[("SM_BP_Roof_Tank_500L_Stand", 3.8, 6.5, {}), ("SM_BP_Roof_Clothesline", 0.8, 9.5, {})]),
    dict(bays=3, storeys=3, paint="cream",
         gf=[("SM_BP_Shop_Shutter_Half", {"Shutter": "galvanised", "Paint": "cream"}, "SM_BP_Sign_Paint_C"),
             ("SM_BP_Shop_Shutter_Closed", {"Shutter": "slate", "Paint": "cream"}, "SM_BP_Sign_Flex_C"),
             ("SM_BP_Shop_Shutter_Open", {"Shutter": "galvanised", "Paint": "cream"}, "SM_BP_Sign_Paint_D")],
         floors=[[("SM_BP_Window_1p5_Scroll", {"Metal": "black"}), ("SM_BP_Window_1p5_Scroll", {"Metal": "black"}), ("SM_BP_Window_1p5_Box",)],
                 [("SM_BP_Window_1p2_Bars",), ("SM_BP_Window_0p6_Louvre",), ("SM_BP_Window_1p2_Bars",)]],
         wall=[("SM_BP_Wall_AC_Caged", 0, 1, 2.1), ("SM_BP_Wall_AC_Outdoor", 2, 2, 2.1), ("SM_BP_Ventilator_Jali", 1, 1, 1.1)],
         roof=[("SM_BP_Roof_Mumty", 2.0, 9.0, {}), ("SM_BP_Roof_Tank_1000L", 6.0, 3.2, {})]),
    dict(bays=2, storeys=2, paint="terracotta",
         gf=[("SM_BP_Shop_Shutter_Closed", {"Shutter": "green", "Paint": "terracotta"}, "SM_BP_Sign_Flex_D"),
             ("SM_BP_Shop_Shutter_Closed", {"Shutter": "galvanised", "Paint": "terracotta"}, "SM_BP_Sign_Flex_B")],
         floors=[[("SM_BP_Window_1p2_Diamond", {"Metal": "slate"}), ("SM_BP_Window_1p2_Diamond", {"Metal": "slate"})]],
         roof=[("SM_BP_Roof_Tank_1000L", 3.0, 5.0, {})]),
]
ROW_B = [
    dict(bays=3, storeys=2, paint="paleyellow",
         gf=[("SM_BP_Shop_Shutter_Closed", {"Paint": "paleyellow"}, "SM_BP_Sign_Paint_C"), ("SM_BP_Shop_Shutter_Closed", {"Paint": "paleyellow", "Shutter": "slate"}, "SM_BP_Sign_Flex_A"),
             ("SM_BP_Shop_Shutter_Half", {"Paint": "paleyellow"}, "SM_BP_Sign_Paint_A")],
         floors=[[("SM_BP_Window_1p2_Bars",), ("SM_BP_Window_1p2_Bars",), ("SM_BP_Window_1p2_Bars",)]],
         roof=[("SM_BP_Roof_Tank_1000L", 4.0, 5.0, {})]),
    dict(bays=3, storeys=4, paint="white",
         gf=[("SM_BP_Shop_Shutter_Open", {"Paint": "white"}, "SM_BP_Sign_Flex_C"), ("SM_BP_Shop_Shutter_Closed", {"Paint": "white"}, "SM_BP_Sign_Paint_D"),
             ("SM_BP_Shop_Shutter_Closed", {"Paint": "white", "Shutter": "green"}, "SM_BP_Sign_Flex_B")],
         floors=[[("SM_BP_Window_1p5_Box",), ("SM_BP_Window_1p2_Bars",), ("SM_BP_Window_1p5_Box",)]] + [[("SM_BP_Window_1p5_Box",), ("SM_BP_Balcony_Grille_3m",), ("SM_BP_Window_1p5_Box",)]] * 2,
         wall=[("SM_BP_Wall_AC_Outdoor", 0, 2, 2.1), ("SM_BP_Wall_AC_Outdoor", 2, 3, 2.1)],
         roof=[("SM_BP_Roof_Mumty_Tank", 3.0, 8.0, {})]),
    dict(bays=2, storeys=2, paint="lilac",
         gf=[("SM_BP_Shop_Shutter_Half", {"Paint": "lilac", "Shutter": "grey"}, "SM_BP_Sign_Paint_B"), ("SM_BP_Shop_Shutter_Closed", {"Paint": "lilac"}, "SM_BP_Sign_Flex_A")],
         floors=[[("SM_BP_Window_1p8_Bars",), ("SM_BP_Window_1p2_Diamond",)]],
         roof=[("SM_BP_Roof_DishCluster", 2.0, 4.0, {}), ("SM_BP_Roof_Tank_500L_Stand", 4.0, 6.0, {})]),
]


def street_scene(objs, root, log):
    clear()
    rng = random.Random(42)
    x = 0.0
    for spec in ROW_A + ROW_A[::-1] + ROW_A:
        x += building(objs, spec, x, 0.0, 0.0, rng)
    LA = x
    # far side of the road (faces +Y): rotate 180 degrees, so each building runs toward -X from its origin
    road_w = 9.0
    yB = -2.6 - road_w - 2.6
    x = LA + 2.0
    for spec in ROW_B * 5:
        w = building(objs, spec, x, yB, math.pi, rng)
        x -= w
    # overhead service cables sagging along the facades (preview dressing)
    g = BGeo(wave=0.0)
    for k, (z, y) in enumerate(((5.6, -0.35), (5.9, -0.5), (6.1, -0.3))):
        for xa in range(0, int(LA), 9):
            g.polyline_tube(catenary((xa, y, z), (min(xa + 9, LA), y, z), 0.25 + 0.05 * k, 6), 0.006, "Palette", n=3, pal="cable_black")
    geo_object("PV_cables", g, {})
    asph = CP._ph_material(root, "asphalt_04", 3.0, tint=(0.40, 0.40, 0.41))
    pave = CP._ph_material(root, "concrete_pavement", 2.0, tint=(0.62, 0.58, 0.54))
    soil = CP._ph_material(root, "red_laterite_soil_stones", 2.0, tint=(0.5, 0.46, 0.44))
    CP._plane("PV_soil", -60, LA + 60, -80, 60, -0.02, soil)
    CP._plane("PV_paveA", -60, LA + 60, -2.6, 0.0, 0.0, pave)
    CP._plane("PV_paveB", -60, LA + 60, yB, yB + 2.6, 0.0, pave)
    CP._plane("PV_road", -60, LA + 60, yB + 2.6, -2.6, 0.01, asph)
    return LA, yB


def render_all(objs, tex_info, vm, prev_dir, root, samples, only, log):
    _VM[0], _TEX[0] = vm, tex_info
    os.makedirs(prev_dir, exist_ok=True)
    sc = bpy.context.scene
    for c in list(sc.collection.children):
        sc.collection.children.unlink(c)
    if only in (None, "contact"):
        contact_sheet(objs, prev_dir + "/contact_sheet.png", root, max(16, samples // 2), log)
    if only in (None, "street", "shops", "roofs"):
        LA, yB = street_scene(objs, root, log)
        CP._world(38, 235)
        shots = {
            "street": ((-4.0, -7.2, 1.6), (16.0, -1.0, 3.6), 24),
            "shops": ((10.5, -6.8, 1.7), (5.0, 0.0, 2.6), 26),
            "roofs": ((-7.0, -8.0, 17.0), (16.0, 6.0, 7.0), 26),
        }
        for k, (loc, at, lens) in shots.items():
            if only not in (None, "street", k):
                continue
            for ob in [o for o in sc.objects if o.type == "CAMERA"]:
                bpy.data.objects.remove(ob)
            CP._camera(loc, at, lens)
            CP._setup_render(samples, (1920, 1080), prev_dir + "/street_%s.png" % k)
            bpy.ops.render.render(write_still=True)
            log("RENDER street_%s" % k)
