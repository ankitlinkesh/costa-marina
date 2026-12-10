"""Project A - Napier-Marina slice, element 5 (landmarks) -> Unreal export (FBX + baked textures + manifest).

Run headless (GPU Cycles bakes):
    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup blend/05_landmarks.blend --python scripts/05_landmarks_export.py

Writes export/05_landmarks/
    meshes/SM_<name>.fbx          one per local mesh object under LANDMARKS (evaluated, world transform baked, pivot = bounds centre XY / min Z)
    props/SM_<src>.fbx + textures/  one per instanced source collection (trees, pots), image textures copied out
    textures/T_<mi>_{BC,R,N}.png  baked procedural materials (tiled swatches, or unique per text plane)
    manifest.json                 everything import_napier_landmarks.py needs (slice-local metres: X east, Y north, Z up)
Never exports linked context (CONTEXT_linked, LM_Sources_linked), and never saves the blend.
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
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
OUT = os.path.join(ART, "export", "05_landmarks")
TEXT_DIR = os.path.normcase(os.path.normpath(os.path.join(ART, "data", "05_landmarks", "text")))
T = 4.0                 # swatch size, metres
SW_RES, TX_RES, SAMPLES = 1024, 2048, 32
T0 = time.time()
LOG = []
SKIP = "--skip-bakes" in sys.argv          # reuse bakes + mesh FBX from the previous manifest (props redo only)
MESHES_ONLY = "--meshes-only" in sys.argv  # reuse bakes from the previous manifest, re-export the mesh FBX (props too)
SKIP_BAKES = SKIP or MESHES_ONLY


def log(*a):
    s = f"[{time.time() - T0:7.1f}s] " + " ".join(str(x) for x in a)
    print(s, flush=True)
    LOG.append(s)


def clean(n):
    return re.sub(r"[^A-Za-z0-9_]", "_", n.replace("-", "n").replace(".", "_"))


for d in ("meshes", "props/textures", "textures"):
    os.makedirs(os.path.join(OUT, d), exist_ok=True)
scene = bpy.context.scene
vl = scene.view_layers[0]

# ----------------------------------------------------------------------------------------------------------- GPU
pr = bpy.context.preferences.addons["cycles"].preferences
pr.compute_device_type = "OPTIX"
try:
    pr.refresh_devices()
except Exception:
    pr.get_devices()
for d in pr.devices:
    d.use = d.type != "CPU"
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = False
scene.cycles.use_denoising = False
scene.render.bake.margin = 16
scene.render.bake.use_clear = True
log("devices", [(d.name, d.type, d.use) for d in pr.devices])

# ------------------------------------------------------------------------------------------ scene prep and collection
LM = bpy.data.collections["LANDMARKS"]


def unexclude(lc):
    lc.exclude = False
    lc.hide_viewport = False
    for c in lc.children:
        unexclude(c)


def find_lc(lc, name):
    if lc.name == name:
        return lc
    for c in lc.children:
        r = find_lc(c, name)
        if r:
            return r


unexclude(find_lc(vl.layer_collection, "LANDMARKS"))
if "LM_Sources_linked" in bpy.data.collections:
    bpy.data.collections["LM_Sources_linked"].hide_viewport = False
    bpy.data.collections["LM_Sources_linked"].hide_render = False
    unexclude(find_lc(vl.layer_collection, "LM_Sources_linked"))
for c in LM.children_recursive:
    c.hide_viewport = False
    c.hide_render = False
sun = bpy.data.objects.get("Sun_Chennai_1100")
for o in LM.all_objects:
    o.hide_set(False)
vl.update()
dg = bpy.context.evaluated_depsgraph_get()

objs = list(LM.all_objects)
inst = [o for o in objs if o.instance_type == "COLLECTION" and o.instance_collection]
src_colls = []
for o in inst:
    if o.instance_collection not in src_colls:
        src_colls.append(o.instance_collection)
src_objs = set()
for c in src_colls:
    for o in c.all_objects:
        src_objs.add(o)
for c in src_colls:                      # source collections must be evaluated too (hidden in the build)
    lc = find_lc(vl.layer_collection, c.name)
    if lc:
        unexclude(lc)
    for o in c.all_objects:
        try:
            o.hide_set(False)
        except Exception:
            pass
vl.update()
dg = bpy.context.evaluated_depsgraph_get()
meshes = [o for o in objs if o.type == "MESH" and o.library is None and o not in src_objs and len(o.data.polygons)]
log(f"{len(meshes)} local meshes, {len(inst)} instance empties, {len(src_colls)} source collections: {[c.name for c in src_colls]}")


def eval_mesh(o):
    """new mesh datablock with modifiers applied, in world space"""
    try:
        oe = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(oe, preserve_all_data_layers=True, depsgraph=dg)
    except Exception as ex:
        log("evaluated mesh failed for", o.name, ex)
        me = o.data.copy()
    mats = [s.material for s in o.material_slots]
    if len(mats) >= len(me.materials) and mats:
        idx = np.empty(len(me.polygons), np.int32)
        me.polygons.foreach_get("material_index", idx)
        me.materials.clear()                   # Blender 5 drops the material_index attribute here: every face became slot 0
        for m in mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", idx)
    me.transform(o.matrix_world)
    if o.matrix_world.determinant() < 0:
        me.flip_normals()
    return me


def export_fbx(path, ob):
    for o in scene.objects:
        o.select_set(False)
    scene.collection.objects.link(ob)
    vl.objects.active = ob
    ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, global_scale=1.0, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE",
                             add_leaf_bones=False, object_types={"MESH"}, bake_anim=False, use_mesh_modifiers=False)
    scene.collection.objects.unlink(ob)


# ------------------------------------------------------------------------------------------------- material analysis
def mat_nodes(m):
    out, stack = [], [m.node_tree]
    while stack:
        nt = stack.pop()
        if nt is None:
            continue
        for n in nt.nodes:
            out.append(n)
            if n.type == "GROUP":
                stack.append(n.node_tree)
    return out


def is_text_mat(m):
    for n in mat_nodes(m):
        if n.type == "TEX_IMAGE" and n.image and os.path.normcase(os.path.normpath(
                bpy.path.abspath(n.image.filepath, library=n.image.library))).startswith(TEXT_DIR):
            return True
    return False


def attr_names(m):
    return {n.attribute_name for n in mat_nodes(m) if n.type == "ATTRIBUTE" and n.attribute_type == "OBJECT"}


def principled(m):
    return next((n for n in mat_nodes(m) if n.type == "BSDF_PRINCIPLED"), None)


def metallic_of(m):
    p = principled(m)
    return float(p.inputs["Metallic"].default_value) if p else 0.0


def flat_colour(m):
    p = principled(m)
    return tuple(p.inputs["Base Color"].default_value[:3]) if p else (0.5, 0.5, 0.5)


def paint_key(o, m):
    if "paint" not in attr_names(m) or "paint" not in o.keys():
        return None
    return tuple(round(float(v), 4) for v in o["paint"])


# ------------------------------------------------------------------------------------------------------------ images
def img_px(img):
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)


def write_png(path, arr, cs, alpha=False):
    h, w = arr.shape[:2]
    im = bpy.data.images.new("_w", w, h, alpha=alpha)
    im.colorspace_settings.name = cs
    a = np.ascontiguousarray(arr, np.float32)
    if a.shape[2] == 3:
        a = np.concatenate([a, np.ones((h, w, 1), np.float32)], 2)
    im.pixels.foreach_set(a.reshape(-1))
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


def tileable(a, normal=False):
    """half-offset crossfade: the original's seam is replaced by the (continuous) half-rolled copy"""
    h, w = a.shape[:2]
    s = np.roll(a, (h // 2, w // 2), axis=(0, 1))
    u = 1 - np.abs(1 - 2 * (np.arange(w) / w))
    v = 1 - np.abs(1 - 2 * (np.arange(h) / h))
    t = lambda x: (lambda c: c * c * (3 - 2 * c))(np.clip(x * 2, 0, 1))
    m = (t(v)[:, None] * t(u)[None, :])[..., None]
    r = a * m + s * (1 - m)
    if normal:
        n = r[..., :3] * 2 - 1
        n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
        r[..., :3] = n * 0.5 + 0.5
    return r


# -------------------------------------------------------------------------------------------------------------- bakes
def bake_pass(ob, kind, res, cs):
    """bake one pass of ob's materials onto its active UV map; returns float pixels"""
    img = bpy.data.images.new("_bk", res, res, alpha=False)
    img.colorspace_settings.name = cs
    added = []
    for sl in ob.material_slots:
        nt = sl.material.node_tree
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = img
        nt.nodes.active = n
        n.select = True
        added.append((nt, n))
    for o in scene.objects:
        o.select_set(False)
    vl.objects.active = ob
    ob.select_set(True)
    kw = {"pass_filter": {"COLOR"}} if kind == "DIFFUSE" else {}
    if kind == "NORMAL":
        kw["normal_space"] = "TANGENT"
    try:
        bpy.ops.object.bake(type=kind, margin=16, use_clear=True, **kw)
        px = img_px(img)
    finally:
        for nt, n in added:
            nt.nodes.remove(n)
        bpy.data.images.remove(img)
    return px


def bake_set(ob, res, stem, tile):
    """BC, R, N PNGs for ob; returns dict of relative paths"""
    files = {}
    for suffix, kind, cs in (("BC", "DIFFUSE", "sRGB"), ("R", "ROUGHNESS", "Non-Color"), ("N", "NORMAL", "Non-Color")):
        px = bake_pass(ob, kind, res, cs)
        if tile:
            px = tileable(px, normal=(suffix == "N"))
        rel = f"textures/T_{stem}_{suffix}.png"
        write_png(os.path.join(OUT, rel), px[..., :3], cs)
        files[suffix.lower()] = rel
    return files


def flat_set(m, stem):
    """fallback: 8x8 flat colour / roughness / flat normal"""
    c = np.array(flat_colour(m), np.float32)
    c = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0), 1 / 2.4) - 0.055)       # linear -> sRGB bytes
    p = principled(m)
    rg = float(p.inputs["Roughness"].default_value) if p else 0.5
    files = {}
    for suffix, val, cs in (("BC", c, "sRGB"), ("R", np.full(3, rg, np.float32), "Non-Color"),
                            ("N", np.array([0.5, 0.5, 1.0], np.float32), "Non-Color")):
        rel = f"textures/T_{stem}_{suffix}.png"
        write_png(os.path.join(OUT, rel), np.tile(val, (8, 8, 1)), cs)
        files[suffix.lower()] = rel
    return files


def swatch_plane(rep, m, key):
    """vertical T x T m plane, normal -Y, local z 3..3+T (clear of ground-splash / roof-edge effects); two UV maps:
    render-active = metres (the materials' UV), active = 0..1 (bake target)"""
    z0 = 3.0
    me = bpy.data.meshes.new("_sw")
    me.from_pydata([(0, 0, z0), (T, 0, z0), (T, 0, z0 + T), (0, 0, z0 + T)], [], [(0, 1, 2, 3)])
    um = me.uv_layers.new(name="UVMetres")
    ub = me.uv_layers.new(name="UVBake")
    for i, l in enumerate(me.loops):
        x, _, z = me.vertices[l.vertex_index].co
        um.data[i].uv = (x, z - z0)
        ub.data[i].uv = (x / T, (z - z0) / T)
    um.active_render = True
    me.uv_layers.active = ub
    me.materials.append(m)
    ob = bpy.data.objects.new("_sw", me)
    scene.collection.objects.link(ob)
    ob["hroof"] = 1000.0
    if key is not None:
        ob["paint"] = list(key)
    return ob


# ------------------------------------------------------------------------------------------------ gather mesh objects
used = {}                       # (material name, paint key or text object name) -> dict
mi_names = set()
plan = []                       # per mesh: (object, [(slot material, mikey)])


def mi_name(mat, suffix=""):
    base = "MI_NM_" + clean(mat.name[3:] if mat.name.startswith("M5_") else mat.name) + suffix
    n, i = base, 2
    while n in mi_names:
        n, i = f"{base}_{i}", i + 1
    mi_names.add(n)
    return n


for o in meshes:
    slots = []
    for s in o.material_slots:
        m = s.material
        if m is None or not m.use_nodes:
            continue
        if is_text_mat(m):
            key = (m.name, "text")
        else:
            key = (m.name, paint_key(o, m))
        if key not in used:
            used[key] = {"mat": m, "rep": o, "text": key[1] == "text", "mi": mi_name(m, "" if key[1] in (None, "text") else f"_p{sum(1 for k in used if k[0] == m.name) + 1}")}
        slots.append((m.name, key))
    plan.append((o, slots))
log(f"{len(used)} material variants to bake ({sum(1 for u in used.values() if u['text'])} text-plane)")

# --------------------------------------------------------------------------------------------------------- bake loop
for lc in vl.layer_collection.children:        # keep only the landmarks in the bake scene (BVH size, AO context)
    lc.exclude = lc.name != "LANDMARKS"
materials_out, fallbacks = [], []
n_baked = 0
OLD = json.load(open(os.path.join(OUT, "manifest.json"))) if SKIP_BAKES else None
for key, u in ({} if SKIP_BAKES else used).items():
    m, stem = u["mat"], u["mi"][3:]
    kind = "unique" if u["text"] else "tiled"
    try:
        if u["text"]:
            ob = u["rep"]
            files = bake_set(ob, TX_RES, stem, tile=False)
        else:
            ob = swatch_plane(u["rep"], m, key[1])
            try:
                files = bake_set(ob, SW_RES, stem, tile=True)
            finally:
                me = ob.data
                bpy.data.objects.remove(ob)
                bpy.data.meshes.remove(me)
        n_baked += 3
        pm = principled(m)
        if metallic_of(m) > 0.5 and pm is not None and not pm.inputs["Base Color"].is_linked:
            files["bc"] = flat_set(m, stem)["bc"]     # Cycles' diffuse-colour bake of a metal is black (gilded finials came out black chrome)
            log("metal: flat base colour", m.name)
    except Exception as ex:
        log("BAKE FAILED -> flat colour:", m.name, repr(ex))
        fallbacks.append({"material": m.name, "reason": repr(ex)})
        files = flat_set(m, stem)
    p = principled(m)
    if p is None or (float(p.inputs["Emission Strength"].default_value) > 0 and tuple(p.inputs["Emission Color"].default_value[:3]) != (0, 0, 0)):
        log("note: emissive / non-Principled material baked as diffuse only:", m.name)
        fallbacks.append({"material": m.name, "reason": "emission or no Principled; diffuse baked only"})
    materials_out.append({"mi": u["mi"], "source": m.name, "kind": kind, "tile_m": None if u["text"] else T,
                          "bc": files["bc"], "r": files["r"], "n": files["n"], "metallic": round(metallic_of(m), 3),
                          "masked": False, "paint": None if key[1] in (None, "text") else list(key[1])})
    log("baked", u["mi"], kind)
for lc in vl.layer_collection.children:
    lc.exclude = False
vl.update()
dg = bpy.context.evaluated_depsgraph_get()

# ------------------------------------------------------------------------------------------------------ export meshes
mesh_out = []
zs = []
used_names = set()
if MESHES_ONLY:
    materials_out, fallbacks = OLD["materials"], OLD["fallbacks"]
if SKIP:
    materials_out, fallbacks, mesh_out = OLD["materials"], OLD["fallbacks"], OLD["meshes"]
    zs = [OLD["ground_z_m"]["min"], OLD["ground_z_m"]["max"]]
for o, slots in ([] if SKIP else plan):
    me = eval_mesh(o)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    pivot = Vector(((co[:, 0].min() + co[:, 0].max()) / 2, (co[:, 1].min() + co[:, 1].max()) / 2, co[:, 2].min()))
    me.transform(Matrix.Translation(-pivot))
    name = "SM_" + clean(o.name)
    k = name
    i = 2
    while k in used_names:
        k, i = f"{name}_{i}", i + 1
    used_names.add(k)
    name = k
    me.name = name
    ob = bpy.data.objects.new(name, me)
    rel = f"meshes/{name}.fbx"
    export_fbx(os.path.join(OUT, rel), ob)
    smap = {s: used[key]["mi"] for s, key in slots}
    mesh_out.append({"name": name, "source": o.name, "fbx": rel, "location_m": [round(v, 4) for v in pivot],
                     "rotation_deg": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0],      # world transform is baked into the mesh
                     "slots": [{"slot": s.material.name, "mi": smap[s.material.name]} for s in o.material_slots
                               if s.material and s.material.name in smap],
                     "triangles": sum(len(p.vertices) - 2 for p in me.polygons),
                     "bounds_m": [round(float(v), 3) for v in (co.max(0) - co.min(0))]})
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    if "lawn" in o.name.lower() or any("Lawn" in (s.material.name if s.material else "") for s in o.material_slots):
        zs.append(pivot.z)
log(f"exported {len(mesh_out)} meshes")


# ------------------------------------------------------------------------------------------------------------ props
def classify_images(m):
    """image role by file-name tokens: bc / n / r (gloss is inverted) / a; AO, height, SS, OC are ignored.
    An sRGB image with no role token is the base colour (Front_01_v4.png, 1-1.png)."""
    got, inv = {}, False
    for n in mat_nodes(m):
        if n.type != "TEX_IMAGE" or n.image is None:
            continue
        f = (n.image.filepath or n.image.name).replace("\\", "/").split("/")[-1].lower()
        stem = os.path.splitext(f)[0]
        tok = set(re.split(r"[^a-z0-9]+", stem))
        if tok & {"height", "disp", "ao", "oc", "ss", "subsurfaceamount"}:
            continue
        if tok & {"alpha", "opacity", "op"}:
            got.setdefault("a", n.image)
        elif tok & {"normal", "nm", "nor", "n"}:
            got.setdefault("n", n.image)
        elif tok & {"rough", "roughness", "rh", "gloss"}:
            if "r" not in got:
                got["r"] = n.image
                inv = "gloss" in tok
        elif any(k in stem for k in ("diff", "color", "albedo")) or tok & {"bc"}:
            got.setdefault("bc", n.image)
        elif n.image.colorspace_settings.name == "sRGB":
            got.setdefault("bc_fallback", n.image)
    if "bc" not in got and "bc_fallback" in got:
        got["bc"] = got["bc_fallback"]
    got["_inv"] = inv
    return got

prop_tex = {}


def prop_material(m, stem):
    """copy / composite a material's images to props/textures; returns the slot record"""
    if m.name in prop_tex:
        return prop_tex[m.name]
    ims = classify_images(m)
    rec = {"slot": m.name, "mi": "MI_NM_P_" + clean(m.name), "bc": None, "r": None, "n": None, "masked": False,
           "metallic": round(metallic_of(m), 3), "color": [round(float(c), 4) for c in flat_colour(m)]}
    base = clean(m.name)
    bc = None
    if "bc" in ims and ims["bc"].size[0] > 0:
        bc = img_px(ims["bc"]).copy()
        if ims["bc"].is_float:                 # float images hold scene-linear pixels; the BC PNG is written as sRGB
            c = np.clip(bc[..., :3], 0, None)
            bc[..., :3] = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)
    alpha = None
    if "a" in ims and ims["a"].size[0] > 0:
        alpha = img_px(ims["a"])[..., 0]
    elif bc is not None and bc[..., 3].min() < 0.99 and ims["bc"].depth in (32, 128):
        alpha = bc[..., 3]
    if alpha is not None and alpha.min() >= 0.99:
        alpha = None
    if bc is not None:
        h, w = bc.shape[:2]
        if alpha is not None:
            if alpha.shape != (h, w):
                ys = np.arange(h) * alpha.shape[0] // h
                xs = np.arange(w) * alpha.shape[1] // w
                alpha = alpha[ys][:, xs]
            bc[..., 3] = alpha
            rec["masked"] = True
        rel = f"props/textures/{base}_BC.png"
        write_png(os.path.join(OUT, rel), bc if rec["masked"] else bc[..., :3], "sRGB", alpha=rec["masked"])
        rec["bc"] = rel
    for tag, suffix in (("r", "R"), ("n", "N")):
        if tag in ims and ims[tag].size[0] > 0:
            px = img_px(ims[tag])
            if tag == "r" and ims["_inv"]:
                px = px.copy()
                px[..., :3] = 1.0 - px[..., :3]
            rel = f"props/textures/{base}_{suffix}.png"
            write_png(os.path.join(OUT, rel), px[..., :3], "Non-Color")
            rec[tag] = rel
    prop_tex[m.name] = rec
    return rec


props_out = []
for c in src_colls:
    name = "SM_" + clean(re.sub(r"^SRC5?_", "", c.name))
    parts = []
    for o in c.all_objects:
        if o.type != "MESH" or len(o.data.polygons) == 0:
            continue
        me = eval_mesh(o)
        po = bpy.data.objects.new("_part", me)
        scene.collection.objects.link(po)
        parts.append(po)
    if not parts:
        log("prop collection has no meshes:", c.name)
        continue
    for po in parts:
        po.select_set(True)
    vl.objects.active = parts[0]
    with bpy.context.temp_override(active_object=parts[0], selected_editable_objects=parts, selected_objects=parts):
        bpy.ops.object.join()
    ob = parts[0]
    ob.name = name
    ob.data.name = name
    ob.data.transform(Matrix.Translation(-Vector(c.instance_offset)))
    scene.collection.objects.unlink(ob)
    slot_recs = [prop_material(s.material, name) for s in ob.material_slots if s.material]
    export_fbx(os.path.join(OUT, f"props/{name}.fbx"), ob)
    instances = []
    for e in inst:
        if e.instance_collection != c:
            continue
        mw = e.matrix_world
        r = mw.to_euler()
        instances.append({"name": clean(e.name), "location_m": [round(v, 4) for v in mw.translation],
                          "rotation_deg": [round(math.degrees(a), 3) for a in r], "scale": [round(v, 4) for v in mw.to_scale()]})
        zs.append(mw.translation.z)
    props_out.append({"name": name, "source": c.name, "fbx": f"props/{name}.fbx", "slots": slot_recs, "instances": instances})
    bpy.data.objects.remove(ob)
    log("prop", name, len(slot_recs), "slots", len(instances), "instances", [("masked" if s["masked"] else "opaque") for s in slot_recs])

# ------------------------------------------------------------------------------------------------- sun, cameras, misc
sun_rec = None
if sun:
    d = sun.matrix_world.to_3x3() @ Vector((0, 0, -1))
    sun_rec = {"direction_blender": [round(v, 5) for v in d], "rotation_euler_deg": [round(math.degrees(a), 3) for a in sun.rotation_euler],
               "energy": sun.data.energy, "angle_deg": round(math.degrees(sun.data.angle), 4), "color": list(sun.data.color)}
cams = []
for o in (bpy.data.collections["CAMERAS"].all_objects if "CAMERAS" in bpy.data.collections else []):
    if o.type == "CAMERA":
        f = o.matrix_world.to_3x3() @ Vector((0, 0, -1))
        cams.append({"name": clean(o.name), "location_m": [round(v, 3) for v in o.matrix_world.translation],
                     "forward": [round(v, 5) for v in f], "lens_mm": o.data.lens, "sensor_mm": o.data.sensor_width})
manifest = {"coordinates": "slice-local metres, X east, Y north, Z up; origin SW corner E 4030200 N 2805850 EPSG:7755",
            "ground_z_m": {"min": round(min(zs), 3), "max": round(max(zs), 3)} if zs else None,
            "sun": sun_rec, "cameras": cams, "materials": materials_out, "meshes": mesh_out, "props": props_out,
            "fallbacks": fallbacks}
json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)

# ------------------------------------------------------------------------------------------------------- self check
missing = []
files = [m["fbx"] for m in mesh_out] + [p["fbx"] for p in props_out]
for m in materials_out:
    files += [m["bc"], m["r"], m["n"]]
for p in props_out:
    for s in p["slots"]:
        files += [s[k] for k in ("bc", "r", "n") if s[k]]
for f in files:
    if not os.path.isfile(os.path.join(OUT, f)):
        missing.append(f)
mis_mi = {m["mi"] for m in materials_out}
for m in mesh_out:
    for s in m["slots"]:
        if s["mi"] not in mis_mi:
            missing.append("MI " + s["mi"])
log(f"SELFCHECK meshes={len(mesh_out)} props={len(props_out)} prop_instances={sum(len(p['instances']) for p in props_out)} "
    f"materials={len(materials_out)} bakes={n_baked} fallbacks={len(fallbacks)} missing={missing} ground_z={manifest['ground_z_m']}")
print("EXPORT_OK" if not missing and mesh_out else "EXPORT_FAIL")


