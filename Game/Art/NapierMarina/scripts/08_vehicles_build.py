"""Project A - Napier-Marina slice, element 8 (vehicles): vehicle library -> blend/08_vehicles.blend

    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python scripts/08_vehicles_build.py [-- key ...]

Sources: free BlendKit models (scripts/08_blendkit_fetch.py -> blendkit/models/), Poly Haven (scripts/08_polyhaven_fetch.py),
plates (scripts/08_plates.py).  Licences / ids: textures/SOURCES.md, data/08_vehicles/vehicles.json.
Per vehicle (collection VH_<key> under VEHICLES):
  - only the objects of the source scene that render; rigs, empties, lights, cameras, studio props removed (parents baked)
  - modifiers baked into real meshes (subdivision capped, see SUBSURF_CAP), all transforms applied: metres, origin at ground
    centre (bbox centre in plan, lowest point z = 0), front facing +X
  - brand logos / badges / liveries / police and taxi roof gear deleted (by object or material, see CFG), source plates
    replaced by invented Tamil Nadu plates (atlas, cell chosen per instance by the instancer property "plate_idx")
  - materials cleaned to Principled BSDF; the body paint is a designed clear-coat paint whose colour, metallic and dirt
    come from the instancer's custom properties ("paint" RGB, "metal", "dirt", "paint_on" = 1 when set), with dust and
    grime (low on the body, noise broken, plus a light film on top surfaces)
  - textures unpacked into assets/vehicles/<key>/ (relative paths), anything above 4096 px downscaled to 4096
Writes data/08_vehicles/library_report.json (tris, texture sizes, wheels as separate objects, size).
"""
import json
import math
import os
import re
import shutil
import sys
import time

import bmesh
import bpy
from mathutils import Matrix, Vector

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BK = os.path.join(ART, "blendkit", "models")
PH = os.path.join(ART, "assets", "polyhaven")
OUTB = os.path.join(ART, "blend", "08_vehicles.blend")
AV = os.path.join(ART, "assets", "vehicles")
D8 = os.path.join(ART, "data", "08_vehicles")
T0 = time.time()
SUBSURF_CAP = 1
DENSE_BASE = 4000          # source polygons above which subdivision is dropped
MAX_OBJ_TRIS = 120000      # decimate any single part above this (collapse)
MAXTEX = 4096
PLATE_RE = r"(?i)^(plate|license plate|plaques|plate\.\d+|0cce7a494683c8edaf96047080b02782.*)$"

# key, source folder prefix, class, target length (m, None = keep), paint material regex, objects to delete (regex),
# materials whose faces are deleted (regex), plate colour, default lookdev paint (rgb, metallic), brand likeness
CFG = [
    dict(key="nexon", src="tata-nexon_", cls="compact SUV", L=3.995, paint=r"^Car Paint$", del_mat=r"^Logo$",
         del_zone=[("Brake disk", None, (1.8, -0.1, 0.8), (2.2, 0.1, 0.95)),
                   ("Brake disk", None, (-2.2, -0.1, 0.98), (-1.85, 0.1, 1.16)),
                   ("Tail light chrome", None, (1.9, -0.3, 0.5), (2.2, 0.3, 0.68))],
         plate="white", col=(0.80, 0.81, 0.82), metal=0.0, brand="Tata Nexon"),
    dict(key="veloster", src="hyundai-veloster", cls="hatchback", L=4.22, paint=r"^(Body 01|Car Paint\s*)$",
         del_mat=r"^BMW LOGO$", plate="white", col=(0.52, 0.53, 0.55), metal=0.7, brand="Hyundai Veloster"),
    dict(key="camry", src="nypd-toyota", cls="sedan", L=4.85, paint=r"^Carpaint$",
         del_obj=r"^(roof_lights|toyota|toyota_2|lightsholher)$",
         del_zone=[("bamper", None, (2.15, -0.1, 0.6), (2.5, 0.1, 0.8))], plate="white", col=(0.62, 0.63, 0.64), metal=0.75, brand="Toyota Camry"),
    dict(key="taxi_escape", src="taxi_", cls="taxi (compact SUV cab)", L=4.44, paint=r"^(Body|Carpaint)$",
         del_mat=r"^(Plastic_taxi|Plastic_taxi2|add)$", del_obj=r"^Plane\.050$", del_above=1.74,
         del_zone=[(None, None, (-1.7, -0.6, 1.76), (0.3, 0.6, 2.4)), (None, None, (-1.6, -0.35, 1.66), (0.2, 0.35, 2.4))],
         trim_zone=[((1.95, -0.5, 0.63), (2.4, 0.5, 0.86)), ((-1.75, -1.2, -0.1), (1.6, 1.2, 0.36))], plate="yellow",
         col=(0.86, 0.86, 0.85), metal=0.0, brand="Ford Escape"),
    dict(key="landcruiser", src="toyota-land", cls="SUV", L=4.95, paint=r"^Car Paint$", plate="white",
         del_obj=r"^Text", plate_auto=(0.62, 0.575),
         del_zone=[(None, r"^Circle", (2.3, -0.13, 0.85), (2.6, 0.13, 1.08)),
                   (None, r"^Circle", (-2.6, -0.13, 1.02), (-2.3, 0.13, 1.23))],
         col=(0.04, 0.04, 0.045), metal=0.3, brand="Toyota Land Cruiser 200"),
    dict(key="volvo_s90", src="volvo-s90", cls="sedan", L=4.96, paint=r"^Car Paint$", plate="white",
         del_obj=r"^(Emblem Front|Emblem Grille|Lettering Rear|Lettering Rear 2)$", plate_auto=(0.45, 0.74),
         col=(0.10, 0.16, 0.30), metal=0.7, brand="Volvo S90"),
    dict(key="sedan_generic", src="generic-sport", cls="sedan", L=4.75, paint=r"(?i)^(1 )?car paint", plate="white",
         col=(0.45, 0.03, 0.03), metal=0.6, brand=None),
    dict(key="q3", src="2020-audi", cls="SUV", L=4.50, paint=r"^carPaint_color$", plate="white",
         del_zone=[(None, r"^Circle", (2.1, -0.18, 0.65), (2.3, 0.18, 0.81)),
                   (None, r"^Circle", (-2.25, -0.12, 1.0), (-2.1, 0.12, 1.13))], col=(0.30, 0.31, 0.33),
         metal=0.75, brand="Audi Q3 Sportback"),
    dict(key="pickup", src="jotun", cls="pickup / goods carrier", L=5.30, paint=r"^Car Paint$", del_mat=r"^emblems$", del_obj=r"^Retopo_Text",
         plate="yellow", col=(0.85, 0.85, 0.84), metal=0.0, brand=None),
    dict(key="jeep", src="military-jeep", cls="classic jeep", L=3.85, paint=r"^Edge Wear Dull Green",
         del_mat=r"(?i)(gun|military belt)", plate="white", plate_auto=(0.55, 0.66),
         del_zone=[("Dark iron", None, (-1.6, -1.0, 1.0), (-0.3, 1.0, 2.3))], col=(0.86, 0.86, 0.84), metal=0.0, brand="Willys MB likeness"),
    dict(key="hatch_old", src="renault-5", cls="old hatchback", L=3.52, paint=r"^Car Paint$", del_mat=r"^renault-5$", del_obj=r"^Object_169$",
         plate="white", col=(0.55, 0.06, 0.05), metal=0.0, brand="Renault 5"),
    dict(key="covered_car", src="ph:covered_car", cls="parked car under cover", L=None, paint=None, plate=None, zmax=2.0,
         brand=None),
    dict(key="moto_gd110", src="suzuki-gd", cls="motorcycle (commuter)", L=1.98, paint=None, plate=None, zmax=1.6,
         brand="Suzuki GD 110 (photoscan, tank lettering in the texture)"),
    dict(key="moto_classic", src="motor-bike", cls="motorcycle (classic commuter)", L=2.0, paint=None, plate=None,
         zmax=1.6, brand=None),
    dict(key="scooter_vespa", src="piaggio", cls="scooter (classic)", L=1.77, paint=None, del_mat=r"^piagio_logo$",
         plate=None, zmax=1.5, brand="Vespa 125 GTR"),
]

ONLY = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


def find_src(c):
    if c["src"].startswith("ph:"):
        a = c["src"][3:]
        d = os.path.join(PH, a)
        return [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".blend")][0]
    for d in sorted(os.listdir(BK)):
        if d.startswith(c["src"]):
            fs = [f for f in os.listdir(os.path.join(BK, d)) if f.endswith(".blend")]
            if fs:
                return os.path.join(BK, d, fs[0])
    raise FileNotFoundError(c["src"])


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
ROOT = bpy.data.collections.new("VEHICLES")
scene.collection.children.link(ROOT)
REPORT = {}
if ONLY and os.path.exists(os.path.join(D8, "library_report.json")):
    REPORT = json.load(open(os.path.join(D8, "library_report.json")))


# ------------------------------------------------------------------------------------------------ materials
def principled_from(nt, n):
    """Replace a non-Principled BSDF node by an equivalent Principled BSDF (same links)."""
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.location = n.location
    t = n.type

    def mv(src, dst):
        if src in n.inputs and dst in p.inputs:
            s = n.inputs[src]
            if s.is_linked:
                nt.links.new(s.links[0].from_socket, p.inputs[dst])
            elif hasattr(s, "default_value"):
                try:
                    p.inputs[dst].default_value = s.default_value
                except Exception:  # noqa
                    pass
    if t == "BSDF_GLASS":
        mv("Color", "Base Color"), mv("Roughness", "Roughness"), mv("IOR", "IOR"), mv("Normal", "Normal")
        p.inputs["Transmission Weight"].default_value = 1.0
    elif t == "BSDF_DIFFUSE":
        mv("Color", "Base Color"), mv("Normal", "Normal")
        p.inputs["Roughness"].default_value = 0.85
    elif t in ("BSDF_GLOSSY", "BSDF_ANISOTROPIC"):
        mv("Color", "Base Color"), mv("Roughness", "Roughness"), mv("Normal", "Normal")
        p.inputs["Metallic"].default_value = 1.0
    elif t == "EMISSION":
        p.inputs["Base Color"].default_value = (0, 0, 0, 1)
        mv("Color", "Emission Color"), mv("Strength", "Emission Strength")
    elif t == "BSDF_REFRACTION":
        mv("Color", "Base Color"), mv("Roughness", "Roughness"), mv("IOR", "IOR")
        p.inputs["Transmission Weight"].default_value = 1.0
    elif t == "BSDF_TRANSLUCENT":
        mv("Color", "Base Color")
        p.inputs["Roughness"].default_value = 0.5
        p.inputs["Transmission Weight"].default_value = 0.6
    for o in n.outputs:
        for lk in list(o.links):
            nt.links.new(p.outputs[0], lk.to_socket)
    nt.nodes.remove(n)


def clean_material(m):
    if not m.node_tree:
        return
    for n in list(m.node_tree.nodes):
        if n.type in ("BSDF_GLASS", "BSDF_DIFFUSE", "BSDF_GLOSSY", "BSDF_ANISOTROPIC", "EMISSION", "BSDF_REFRACTION",
                      "BSDF_TRANSLUCENT"):
            principled_from(m.node_tree, n)


def attr(nt, name, x, y):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_type = "INSTANCER"
    a.attribute_name = name
    a.location = (x, y)
    return a


def math_node(nt, op, a, b=None, x=0, y=0, clamp=False):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    n.use_clamp = clamp
    n.location = (x, y)
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def mix_rgb(nt, fac, a, b, x=0, y=0):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.location = (x, y)
    for sock, v in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(v, (tuple, list)):
            sock.default_value = tuple(v) + ((1.0,) if len(v) == 3 else ())
        elif isinstance(v, (int, float)):
            sock.default_value = v
        else:
            nt.links.new(v, sock)
    return n.outputs[2]


def paint_material(key, col, metal):
    """Designed clear-coat car paint, colour / metallic / dirt per instance, dust + grime layers."""
    m = bpy.data.materials.new(f"VH_Paint_{key}")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1400, 0)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.location = (1100, 0)
    nt.links.new(p.outputs[0], out.inputs[0])
    on = attr(nt, "paint_on", -900, 400).outputs["Fac"]
    a_col = attr(nt, "paint", -900, 250).outputs["Color"]
    a_met = attr(nt, "metal", -900, 100).outputs["Fac"]
    a_dirt = attr(nt, "dirt", -900, -50).outputs["Fac"]
    base = mix_rgb(nt, on, col, a_col, -600, 300)
    met = nt.nodes.new("ShaderNodeMix")
    met.location = (-600, 100)
    met.inputs[2].default_value = metal
    nt.links.new(on, met.inputs[0])
    nt.links.new(a_met, met.inputs[3])
    dirt = nt.nodes.new("ShaderNodeMix")
    dirt.location = (-600, -50)
    dirt.inputs[2].default_value = 0.35
    nt.links.new(on, dirt.inputs[0])
    nt.links.new(a_dirt, dirt.inputs[3])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1200, -300)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1000, -300)
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    # low-body grime: strongest at the sills / arches, fading out by ~0.8 m
    low = nt.nodes.new("ShaderNodeMapRange")
    low.location = (-800, -300)
    low.inputs["From Min"].default_value = 0.12
    low.inputs["From Max"].default_value = 0.62
    low.inputs["To Min"].default_value = 1.0
    low.inputs["To Max"].default_value = 0.0
    nt.links.new(sep.outputs["Z"], low.inputs["Value"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.location = (-800, -550)
    nz.inputs["Scale"].default_value = 3.5
    nz.inputs["Detail"].default_value = 10.0
    nz.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nzr = nt.nodes.new("ShaderNodeMapRange")
    nzr.location = (-600, -550)
    nzr.inputs["From Min"].default_value = 0.45
    nzr.inputs["From Max"].default_value = 0.75
    nt.links.new(nz.outputs["Fac"], nzr.inputs["Value"])
    lowg = math_node(nt, "MULTIPLY", low.outputs[0], nzr.outputs[0], -400, -350)
    # dust film on upward faces (bonnet, roof), very light
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    geo.location = (-1200, -800)
    sepn = nt.nodes.new("ShaderNodeSeparateXYZ")
    sepn.location = (-1000, -800)
    nt.links.new(geo.outputs["Normal"], sepn.inputs[0])
    up = math_node(nt, "MAXIMUM", sepn.outputs["Z"], 0.0, -800, -800)
    up = math_node(nt, "POWER", up, 6.0, -600, -800, clamp=True)
    upg = math_node(nt, "MULTIPLY", up, 0.18, -400, -800)
    upg = math_node(nt, "MULTIPLY", upg, nz.outputs["Fac"], -300, -800)
    mask = math_node(nt, "ADD", lowg, upg, -200, -500)
    mask = math_node(nt, "MULTIPLY", mask, dirt.outputs[0], -50, -500)
    mask = math_node(nt, "MULTIPLY", mask, 1.1, 100, -500, clamp=True)
    mask = math_node(nt, "MULTIPLY", mask, 0.75, 180, -500)
    dustc = mix_rgb(nt, nz.outputs["Fac"], (0.26, 0.22, 0.17), (0.38, 0.33, 0.26), -200, -150)
    bc = mix_rgb(nt, mask, base, dustc, 300, 250)
    nt.links.new(bc, p.inputs["Base Color"])
    inv = math_node(nt, "SUBTRACT", 1.0, mask, 300, -400)
    nt.links.new(math_node(nt, "MULTIPLY", met.outputs[0], inv, 500, 100), p.inputs["Metallic"])
    rough = math_node(nt, "MULTIPLY", met.outputs[0], 0.12, 400, 0)
    rough = math_node(nt, "ADD", rough, 0.22, 550, 0)
    rmix = nt.nodes.new("ShaderNodeMix")
    rmix.location = (700, 0)
    nt.links.new(mask, rmix.inputs[0])
    nt.links.new(rough, rmix.inputs[2])
    rmix.inputs[3].default_value = 0.9
    nt.links.new(rmix.outputs[0], p.inputs["Roughness"])
    cw = math_node(nt, "MULTIPLY", mask, 0.9, 600, -300)
    nt.links.new(math_node(nt, "SUBTRACT", 1.0, cw, 750, -300), p.inputs["Coat Weight"])
    p.inputs["Coat Roughness"].default_value = 0.035
    p.inputs["Coat IOR"].default_value = 1.5
    # metallic flakes (base normal) and orange peel (coat normal), object space so they do not swim
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (300, -700)
    vor.inputs["Scale"].default_value = 2600.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    fb = nt.nodes.new("ShaderNodeBump")
    fb.location = (700, -700)
    nt.links.new(math_node(nt, "MULTIPLY", met.outputs[0], 0.25, 500, -800), fb.inputs["Strength"])
    nt.links.new(vor.outputs["Distance"], fb.inputs["Height"])
    nt.links.new(fb.outputs[0], p.inputs["Normal"])
    op = nt.nodes.new("ShaderNodeTexNoise")
    op.location = (300, -1000)
    op.inputs["Scale"].default_value = 180.0
    op.inputs["Detail"].default_value = 2.0
    nt.links.new(tc.outputs["Object"], op.inputs["Vector"])
    ob = nt.nodes.new("ShaderNodeBump")
    ob.location = (700, -1000)
    ob.inputs["Strength"].default_value = 0.025
    nt.links.new(op.outputs["Fac"], ob.inputs["Height"])
    nt.links.new(ob.outputs[0], p.inputs["Coat Normal"])
    return m


def simple_mat(name, col, metal, rough):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = tuple(col) + (1.0,)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    nz = m.node_tree.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 400.0
    bp = m.node_tree.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.08
    m.node_tree.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    m.node_tree.links.new(bp.outputs[0], p.inputs["Normal"])
    return m


PLATE_MATS = {}


def plate_material(colour, lines):
    k = (colour, lines)
    if k in PLATE_MATS:
        return PLATE_MATS[k]
    m = bpy.data.materials.new(f"VH_Plate_{colour}_{lines}line")
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Roughness"].default_value = 0.35
    p.inputs["Coat Weight"].default_value = 0.4
    img = bpy.data.images.load(os.path.join(AV, "_plates", f"plates_{colour}_{lines}line.png"))
    img.filepath = f"//../assets/vehicles/_plates/plates_{colour}_{lines}line.png"
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.location = (-300, 200)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.location = (-1200, 200)
    idx = attr(nt, "plate_idx", -1400, -100).outputs["Fac"]
    col = math_node(nt, "FLOORED_MODULO", idx, 4.0, -1200, -100)
    row = math_node(nt, "FLOOR", math_node(nt, "DIVIDE", idx, 4.0, -1200, -250), None, -1050, -250)
    ox = math_node(nt, "DIVIDE", col, 4.0, -900, -100)
    oy = math_node(nt, "DIVIDE", math_node(nt, "SUBTRACT", 7.0, row, -900, -250), 8.0, -750, -250)
    cmb = nt.nodes.new("ShaderNodeCombineXYZ")
    cmb.location = (-600, -150)
    nt.links.new(ox, cmb.inputs[0])
    nt.links.new(oy, cmb.inputs[1])
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "MULTIPLY_ADD"
    vm.location = (-500, 150)
    nt.links.new(uv.outputs[0], vm.inputs[0])
    vm.inputs[1].default_value = (0.25, 0.125, 1.0)
    nt.links.new(cmb.outputs[0], vm.inputs[2])
    nt.links.new(vm.outputs[0], tex.inputs[0])
    # road film on the plate
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 18.0
    nz.location = (-300, -150)
    dm = mix_rgb(nt, math_node(nt, "MULTIPLY", nz.outputs["Fac"], 0.35, -100, -150), tex.outputs[0], (0.35, 0.3, 0.24), 0, 100)
    nt.links.new(dm, p.inputs["Base Color"])
    PLATE_MATS[k] = m
    return m


# ------------------------------------------------------------------------------------------------ per vehicle
def visible_objects(sc):
    def coll_hidden(o):
        return any(c.hide_render for c in o.users_collection)
    return [o for o in sc.objects if not o.hide_render and not coll_hidden(o)]


def bake_objects(objs, R, dg):
    """Evaluated geometry -> new single-user mesh objects with R @ matrix_world applied; old objects removed."""
    for o in objs:
        base = len(o.data.polygons) if o.type == "MESH" else 0
        lev = 0
        for md in o.modifiers:
            if md.type == "SUBSURF":
                # dense source meshes need no subdivision at street distance; light ones keep one level
                md.levels = 0 if base > DENSE_BASE else min(md.render_levels, SUBSURF_CAP)
                lev += md.levels
            if md.type == "ARMATURE":
                md.show_viewport = False
        est = base * 2 * 4 ** lev
        if o.type == "MESH" and est > MAX_OBJ_TRIS:       # cap every part (tyres were up to 700k tris each)
            dm = o.modifiers.new("VH_cap", "DECIMATE")
            dm.ratio = max(0.05, MAX_OBJ_TRIS / est)
    dg.update()
    new = []
    for o in objs:
        if o.type not in ("MESH", "CURVE", "SURFACE", "FONT", "META"):
            continue
        ev = o.evaluated_get(dg)
        try:
            me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
        except Exception as e:  # noqa
            log("  skip (no mesh)", o.name, e)
            continue
        if not len(me.polygons):
            bpy.data.meshes.remove(me)
            continue
        for i, s in enumerate(o.material_slots):
            if i < len(me.materials):
                me.materials[i] = s.material
            else:
                me.materials.append(s.material)
        mw = ev.matrix_world.copy()
        me.transform(R @ mw)
        if (R @ mw).determinant() < 0:
            me.flip_normals()
        me.update()
        n = bpy.data.objects.new(o.name, me)
        n["src_name"] = o.name
        new.append(n)
    return new


def bare(name):
    return re.sub(r"\.\d{3}$", "", name)


def delete_faces(objs, mat_re=None, img_re=None):
    gone = 0
    for o in objs:
        me = o.data
        bad = set()
        for i, m in enumerate(me.materials):
            if not m:
                continue
            if mat_re and re.search(mat_re, bare(m.name)):
                bad.add(i)
            elif img_re and m.node_tree and any(n.type == "TEX_IMAGE" and n.image and re.search(img_re, n.image.name)
                                                for n in m.node_tree.nodes):
                bad.add(i)
        if not bad:
            continue
        bm = bmesh.new()
        bm.from_mesh(me)
        fs = [f for f in bm.faces if f.material_index in bad]
        gone += len(fs)
        bmesh.ops.delete(bm, geom=fs, context="FACES")
        bm.to_mesh(me)
        bm.free()
    return gone


def delete_zone(objs, zones):
    gone = 0
    for o in objs:
        me = o.data
        bad = []
        for f in me.polygons:
            m = me.materials[f.material_index] if me.materials else None
            for mre, ore, lo, hi in zones:
                if mre and not (m and re.search(mre, bare(m.name))):
                    continue
                if ore and not re.search(ore, bare(o.name)):
                    continue
                if all(lo[i] <= f.center[i] <= hi[i] for i in range(3)):
                    bad.append(f.index)
                    break
        if bad:
            bm = bmesh.new()
            bm.from_mesh(me)
            bm.faces.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.faces[i] for i in bad], context="FACES")
            bm.to_mesh(me)
            bm.free()
            gone += len(bad)
    return gone


def plate_quad(c, coll, side, x, cy, cz, w, h, lines):
    me = bpy.data.meshes.new(f"VH_{c['key']}_plate_{'front' if side > 0 else 'rear'}")
    if side < 0:   # seen from -X (rear): screen-right = -Y; from +X (front): screen-right = +Y
        vs = [(x, cy + w / 2, cz - h / 2), (x, cy - w / 2, cz - h / 2), (x, cy - w / 2, cz + h / 2), (x, cy + w / 2, cz + h / 2)]
    else:
        vs = [(x, cy - w / 2, cz - h / 2), (x, cy + w / 2, cz - h / 2), (x, cy + w / 2, cz + h / 2), (x, cy - w / 2, cz + h / 2)]
    me.from_pydata(vs, [], [(0, 1, 2, 3)])
    uvl = me.uv_layers.new(name="UVMap")
    for li, uvv in zip(me.polygons[0].loop_indices, ((0, 0), (1, 0), (1, 1), (0, 1))):
        uvl.data[li].uv = uvv
    me.materials.append(plate_material(c["plate"], lines))
    ob = bpy.data.objects.new(me.name, me)
    coll.objects.link(ob)


def auto_plates(c, objs, coll):
    """No plate in the source: raycast the bumper at the given heights on the centreline and mount a 1-line plate."""
    from mathutils.bvhtree import BVHTree
    trees = [BVHTree.FromPolygons([v.co for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons])
             for o in objs if len(o.data.polygons)]
    made = []
    for side, z in ((1, c["plate_auto"][0]), (-1, c["plate_auto"][1])):
        best = None
        for dy in (-0.2, 0.0, 0.2):
            for t in trees:
                h = t.ray_cast(Vector((side * 10.0, dy, z)), Vector((-side, 0, 0)), 20.0)
                if h[0] is not None:
                    xx = h[0].x
                    best = xx if best is None else (max(best, xx) if side > 0 else min(best, xx))
        if best is None:
            continue
        w, h = 0.50, 0.50 / (1040 / 240)
        plate_quad(c, coll, side, best + side * 0.006, 0.0, z, w, h, 1)
        made.append((side, 1, w, round(h, 3), "auto"))
    return made


def make_plates(c, objs, coll):
    """Replace the source plate faces by invented TN plates (front / rear), fitted into the plate holder bbox."""
    pts = {1: [], -1: []}
    for o in objs:
        me = o.data
        idx = {i for i, m in enumerate(me.materials) if m and re.search(PLATE_RE, bare(m.name))}
        if not idx:
            continue
        for f in me.polygons:
            if f.material_index in idx:
                side = 1 if f.center.x > 0 else -1
                pts[side] += [me.vertices[v].co.copy() for v in f.vertices]
    n = delete_faces(objs, mat_re=PLATE_RE)
    made = []
    for side, P in pts.items():
        if not P:
            continue
        lo = Vector([min(p[i] for p in P) for i in range(3)])
        hi = Vector([max(p[i] for p in P) for i in range(3)])
        dy, dz = hi.y - lo.y, hi.z - lo.z
        if dy > 0.8 or dz > 0.45 or dy < 0.1:
            log("  plate bbox implausible, skipped", side, tuple(round(v, 3) for v in (dy, dz)))
            continue
        lines = 1 if dy / max(dz, 1e-3) >= 3.0 else 2
        asp = 1040 / 240 if lines == 1 else 2.0
        w = min(dy, 0.52 if lines == 1 else 0.34)
        h = w / asp
        if h > dz * 1.05 and dz > 0.06:
            h = dz
            w = h * asp
        cy, cz = (lo.y + hi.y) / 2, (lo.z + hi.z) / 2
        x = (hi.x + 0.003) if side > 0 else (lo.x - 0.003)
        plate_quad(c, coll, side, x, cy, cz, w, h, lines)
        made.append((side, lines, round(w, 3), round(h, 3)))
    return n, made


def image_files(key, mats):
    d = os.path.join(AV, key)
    os.makedirs(d, exist_ok=True)
    imgs = set()

    def walk(nt):
        for n in nt.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                imgs.add(n.image)
            if n.type == "TEX_ENVIRONMENT" and n.image:
                imgs.add(n.image)
            if n.type == "GROUP" and n.node_tree:
                walk(n.node_tree)
    for m in mats:
        if m and m.node_tree:
            walk(m.node_tree)
    sizes = []
    for im in imgs:
        if im.source not in ("FILE", "SEQUENCE", "TILED") or im.filepath.startswith("//../assets/vehicles/_plates"):
            continue
        if im.get("vh_done"):
            sizes.append(tuple(im.get("vh_size", im.size)))
            continue
        ext = {"JPEG": ".jpg", "PNG": ".png", "TARGA": ".tga", "OPEN_EXR": ".exr", "TIFF": ".tif", "HDR": ".hdr",
               "BMP": ".bmp", "WEBP": ".webp"}.get(im.file_format, ".png")
        base = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.splitext(bpy.path.basename(im.filepath) or im.name)[0])[:60] or "img"
        dst = os.path.join(d, base + ext)
        k = 1
        while os.path.exists(dst) and not im.get("vh_done"):
            dst = os.path.join(d, f"{base}_{k}{ext}")
            k += 1
        sz0 = tuple(im.size)
        big = max(im.size) > MAXTEX
        try:
            if big:
                f = MAXTEX / max(im.size)
                im.scale(max(1, int(im.size[0] * f)), max(1, int(im.size[1] * f)))
                if ext not in (".png", ".jpg", ".exr"):
                    dst = os.path.splitext(dst)[0] + ".png"
                    im.file_format = "PNG"
                im.filepath_raw = dst
                im.save()
                if im.packed_file:
                    im.unpack(method="REMOVE")
            elif im.packed_file:
                open(dst, "wb").write(im.packed_file.data)
                im.unpack(method="REMOVE")
            else:
                src = bpy.path.abspath(im.filepath, library=im.library)
                shutil.copyfile(src, dst)
        except Exception as e:  # noqa
            log("  image failed", im.name, e)
            continue
        im.filepath = "//../assets/vehicles/" + key + "/" + os.path.basename(dst)
        im.reload()
        im["vh_done"] = 1
        im["vh_size"] = [min(v, MAXTEX) for v in sz0]
        sizes.append(tuple(im["vh_size"]))
    return sizes


def build(c):
    path = find_src(c)
    log("==", c["key"], os.path.basename(path))
    before = set(bpy.data.scenes)
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.scenes = [src.scenes[0]]
    sc = [s for s in bpy.data.scenes if s not in before][0]
    objs = visible_objects(sc)
    for o in sc.objects:
        o.animation_data_clear()
        for con in list(o.constraints):
            o.constraints.remove(con)
    # transforms evaluated with the rig in rest state: read world matrices from a depsgraph of the appended scene
    tmp = bpy.data.collections.new("_tmp_src")
    scene.collection.children.link(tmp)
    for o in sc.objects:
        tmp.objects.link(o)
    dg = bpy.context.evaluated_depsgraph_get()
    zmax = c.get("zmax", 2.3)
    R = Matrix.Rotation(math.radians(90.0), 4, "Z")      # all sources face -Y -> +X
    new = bake_objects(objs, R, dg)
    # drop studio / extra objects by position (floors, signs, stands)
    kept = []
    for o in new:
        cs = [Vector(v.co) for v in o.data.vertices]
        zlo, zhi = min(v.z for v in cs), max(v.z for v in cs)
        ext = max(max(v[i] for v in cs) - min(v[i] for v in cs) for i in range(2))
        if zlo < -0.08 or zhi > zmax or ext > 7.5:
            log("  drop (outside vehicle volume)", o.name, round(zlo, 2), round(zhi, 2), round(ext, 2))
            bpy.data.meshes.remove(o.data)
            continue
        kept.append(o)
    new = kept
    if c.get("del_obj"):
        for o in list(new):
            if re.search(c["del_obj"], o["src_name"]) or re.search(c["del_obj"], bare(o["src_name"])):
                log("  delete object", o.name)
                new.remove(o)
                bpy.data.meshes.remove(o.data)
    nf = delete_faces(new, c.get("del_mat"), c.get("del_img"))
    log("  deleted faces (logos / liveries / roof gear):", nf)
    # scale + recentre (ground centre, lowest point z = 0)
    allv = [v.co for o in new for v in o.data.vertices]
    lo = Vector([min(v[i] for v in allv) for i in range(3)])
    hi = Vector([max(v[i] for v in allv) for i in range(3)])
    s = c["L"] / (hi.x - lo.x) if c.get("L") else 1.0
    T = Matrix.Scale(s, 4) @ Matrix.Translation(Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z)))
    for o in new:
        o.data.transform(T)
        o.data.update()
    for o in list(new):
        if not len(o.data.polygons):
            new.remove(o)
            bpy.data.meshes.remove(o.data)
    if c.get("del_zone"):
        log("  zone-deleted faces (badges):", delete_zone(new, c["del_zone"]))
    if c.get("del_above"):
        for o in list(new):
            if len(o.data.vertices) and min(v.co.z for v in o.data.vertices) > c["del_above"]:
                log("  delete roof object", o.name)
                new.remove(o)
                bpy.data.meshes.remove(o.data)
    coll = bpy.data.collections.new("VH_" + c["key"])
    ROOT.children.link(coll)
    for o in new:
        coll.objects.link(o)
    # remove the appended scene and its objects
    bpy.data.collections.remove(tmp)
    for o in list(sc.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for ch in list(sc.collection.children_recursive):
        bpy.data.collections.remove(ch)
    bpy.data.scenes.remove(sc)
    for o in new:
        o.name = o["src_name"]
    # materials
    mats = {m for o in new for m in o.data.materials if m}
    for m in mats:
        clean_material(m)
    if c.get("paint"):
        pm = paint_material(c["key"], c["col"], c["metal"])
        np_ = 0
        for o in new:
            vs = [v.co for v in o.data.vertices]
            if not vs:
                continue
            dims = [max(v[k] for v in vs) - min(v[k] for v in vs) for k in range(3)]
            if max(dims) < 0.9 and max(v.z for v in vs) < 0.85 and dims[1] < 0.45:
                for i, m in enumerate(o.data.materials):   # wheel-like: painted parts become alloy, tyres stay
                    if m and re.search(c["paint"], bare(m.name)):
                        o.data.materials[i] = simple_mat("VH_Alloy", (0.55, 0.56, 0.57), 1.0, 0.32)
                continue
            for i, m in enumerate(o.data.materials):
                if m and re.search(c["paint"], bare(m.name)):
                    o.data.materials[i] = pm
                    np_ += 1
        log("  paint slots replaced:", np_)
        if c.get("trim_zone"):
            trim = simple_mat("VH_TrimPlastic", (0.025, 0.025, 0.026), 0.0, 0.6)
            nt_ = 0
            for o in new:
                me = o.data
                if pm.name not in [m.name for m in me.materials if m]:
                    continue
                pi = [i for i, m in enumerate(me.materials) if m == pm][0]
                if trim.name not in [m.name for m in me.materials if m]:
                    me.materials.append(trim)
                ti = [i for i, m in enumerate(me.materials) if m == trim][0]
                for f in me.polygons:
                    if f.material_index == pi and any(all(lo[k] <= f.center[k] <= hi[k] for k in range(3))
                                                      for lo, hi in c["trim_zone"]):
                        f.material_index = ti
                        nt_ += 1
            log("  trim faces:", nt_)
        if not np_:
            log("  WARNING: no paint material matched", c["paint"])
    plates = []
    if c.get("plate"):
        nfp, plates = make_plates(c, new, coll)
        if not plates and c.get("plate_auto"):
            plates = auto_plates(c, new, coll)
        log("  plates:", nfp, "source faces removed, made", plates)
    mats = {m for o in coll.objects for m in o.data.materials if m}
    sizes = image_files(c["key"], mats)
    tris = 0
    for o in coll.objects:
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
    allv = [v.co for o in coll.objects for v in o.data.vertices]
    lo = Vector([min(v[i] for v in allv) for i in range(3)])
    hi = Vector([max(v[i] for v in allv) for i in range(3)])
    wheels = [o.name for o in coll.objects if re.search(r"(?i)wheel|tire|tyre|rim|^circle", o.name)
              and max(o.dimensions) < 1.0]
    nonp = sorted({m.name for m in mats if m.node_tree and any(n.type in ("BSDF_GLASS", "BSDF_DIFFUSE", "BSDF_GLOSSY",
                                                                           "EMISSION") for n in m.node_tree.nodes)})
    for o in coll.objects:   # vehicle-prefixed names: the next appended source keeps its own object names
        o.name = (c["key"] + ":" + o.get("src_name", o.name))[:63]
        o.data.name = o.name
    coll["cls"] = c["cls"]
    coll["length"] = round(hi.x - lo.x, 3)
    coll["width"] = round(hi.y - lo.y, 3)
    coll["height"] = round(hi.z, 3)
    REPORT[c["key"]] = {"source": os.path.relpath(path, ART), "class": c["cls"], "scale_applied": round(s, 4),
                        "size_m": [round(hi.x - lo.x, 3), round(hi.y - lo.y, 3), round(hi.z - lo.z, 3)],
                        "tris": tris, "objects": len(coll.objects), "textures": len(sizes),
                        "texture_max": max([max(z) for z in sizes], default=0),
                        "wheel_objects": len(wheels), "wheel_names": wheels[:8], "plates": plates,
                        "faces_deleted_brand_livery": nf, "brand_likeness": c.get("brand"),
                        "non_principled_left": nonp}
    log("  ->", REPORT[c["key"]])


for c in CFG:
    if ONLY and c["key"] not in ONLY:
        continue
    build(c)

if ONLY and os.path.exists(OUTB):
    # partial rebuild: merge the other vehicles from the existing library
    with bpy.data.libraries.load(OUTB, link=False) as (src, dst):
        dst.collections = [n for n in src.collections if n.startswith("VH_") and n[3:] not in ONLY]
    for cl in dst.collections:
        ROOT.children.link(cl)
bpy.data.orphans_purge(do_recursive=True)
os.makedirs(D8, exist_ok=True)
json.dump(REPORT, open(os.path.join(D8, "library_report.json"), "w"), indent=1)
for lib in list(bpy.data.libraries):       # partial rebuild: the merged collections are local copies
    if os.path.normcase(bpy.path.abspath(lib.filepath)) == os.path.normcase(OUTB):
        bpy.data.libraries.remove(lib)
TMP = OUTB + ".tmp.blend"
bpy.ops.wm.save_as_mainfile(filepath=TMP, relative_remap=False, compress=True)
os.replace(TMP, OUTB)
log("saved", OUTB)
