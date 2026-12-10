"""Project A - Napier-Marina slice -> Unreal export for any element (terrain, roads, bridge, ...). FBX tiles + baked textures + manifest.json.

Generalises 05_landmarks_export.py (which stays as is, same manifest vocabulary: materials / meshes / location_m / slots).
    blender.exe -b --factory-startup --python scripts/slice_export.py -- --blend 03_roads --collections RD_Asphalt,RD_Markings --out export/03_roads
Options: --tile 200 (metres) --probe x,y;x,y (slice-local, records surface heights per collection) --rebake (ignore the shared swatch cache)
         --skip-objects W4_hyacinth_mats,B4_wrack_items (objects dropped by name: realised scatter far too dense for tile meshes)
         --skip-materials M_BR_Weeds (objects using only these materials are dropped)  --tex-res 2048 (unique bakes)
         --props D7_Trees,D7_Furniture (collections of instance empties: every instanced source collection is exported ONCE as props/SM_<src>.fbx,
         instances = per-empty transforms, manifest "props" as in 05_landmarks_export.py)
         --scatter W4_hyacinth_mats,B4_wrack_items (geometry-nodes scatter objects, dropped from the tile meshes: each distinct instanced mesh -> props/SM_<obj>__<mesh>.fbx once, instances = per-instance world matrices)  --lights D7_NightLights (light list into the manifest, not imported)
         --lamp-heads BR_lightpole_:M_BR_LampLens (no light objects: one SPOT light under the lens faces of every exported object with that name prefix)
         --decals-only (only the overlay-decal objects of the collections, see is_decal: unique 0..1 bake per tile with the alpha in BC.A -> masked master;
         export to its own element folder, e.g. export/04_decals)
Water materials (WATER_MATS) are not baked: kind "water" -> the importer's simple water master.

Only LOCAL objects of the named collections are exported (linked context is ignored). Everything in a collection is merged in world space,
GeometryNodes instances (kerbs, covers) are realised, then split into tile x tile m pieces by polygon centroid; one FBX per (collection, tile),
pivot = bounds centre XY / min Z, named by COLL_PREFIX (road surfaces SM_Roads_*, bridge SM_Structures_*: ProjectACar.cpp classifies by that).
Materials: no image textures -> flat colour; otherwise a tileable 4 m swatch per material (cached in export/_shared, reused by every element);
COLL_UNIQUE collections (terrain) get one 0..1-UV baked BC/R/N set per tile instead.
Coordinates: slice-local metres, X east, Y north, Z up. Never saves the blend.
"""
import json
import math
import os
import re
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.dirname(HERE)
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


BLEND = arg("--blend")
COLLS = [c for c in (arg("--collections") or "").split(",") if c]
SCATTER = {c for c in (arg("--scatter") or "").split(",") if c}      # GN scatter objects -> one prop per distinct instanced source mesh
SKIP_OBJS = set((arg("--skip-objects") or "").split(",")) | SCATTER
PROP_COLLS = [c for c in (arg("--props") or "").split(",") if c]
LIGHT_COLLS = [c for c in (arg("--lights") or "").split(",") if c]
OUT = os.path.join(ART, arg("--out", "export/slice"))
TILE = float(arg("--tile", 200))
TX_RES = int(arg("--tex-res", 2048))
SKIP_MATS = set((arg("--skip-materials") or "").split(","))
PROBES = [tuple(float(v) for v in p.split(",")) for p in (arg("--probe") or "").split(";") if p]
REBAKE = "--rebake" in argv
SKIP_DECALS = "--skip-decals" in argv        # drop objects whose materials all mix with a Transparent BSDF (tyre tracks, sand spill)
DECALS_ONLY = "--decals-only" in argv        # the opposite: keep only those objects, baked with alpha
LAMP_HEADS = arg("--lamp-heads")
SHARED = os.path.join(ART, "export", "_shared")
T, SW_RES, SAMPLES = 4.0, 1024, 32
ORIGIN = -200.0                      # tile grid origin: 200 m tiles line up with the 1400 m slice, margins fall in tile 0 / last
T0 = time.time()
LOG = []

# collection -> (mesh name prefix, collision). 'none' = no collision (decals / small covers).
COLL = {
    "RD_Asphalt": ("SM_Roads_Asphalt", "complex"), "RD_Markings": ("SM_Roads_Markings", "none"),
    "RD_Kerbs": ("SM_Roads_Kerbs", "complex"), "RD_Footpaths": ("SM_Roads_Footpaths", "complex"),
    "RD_Medians": ("SM_Roads_Medians", "complex"), "RD_Drainage": ("SM_Roads_Drainage", "none"),
    "RD_Bridges": ("SM_Structures_RoadBridges", "complex"),
    "BR_Deck": ("SM_Structures_Deck", "complex"), "BR_Structure": ("SM_Structures_Structure", "complex"),
    "BR_Arches": ("SM_Structures_Arches", "complex"), "BR_Railings": ("SM_Structures_Railings", "complex"),
    "BR_Lights": ("SM_Structures_Lights", "complex"),
    "E4R_Terrain": ("SM_Terrain", "complex"),
    # element 4: the sea comes from the flat export proxy (E4_Export_flat_water), not E4_Sea (1.58M tris of shader-displaced surf)
    "E4_Export_flat_water": ("SM_Water_Sea", "none"), "E4_InlandWater": ("SM_Water_Inland", "none"),
    "E4_Beach": ("SM_Beach", "complex"), "E4_Boats": ("SM_Boats", "none"),
    # element 6 shells (modules are props); element 7 real meshes (sources are props)
    "B6_Buildings": ("SM_Bld_Ground", "complex"), "B6_shop": ("SM_Bld_Shop", "complex"), "B6_res": ("SM_Bld_Res", "complex"),
    "B6_inst": ("SM_Bld_Inst", "complex"), "B6_colonial": ("SM_Bld_Colonial", "complex"), "B6_heritage": ("SM_Bld_Heritage", "complex"),
    "D7_Poles_Cables": ("SM_Dress_Cables", "none"),
}
COLL_DIRECT = {"B6_Buildings"}       # only the collection's own objects (its children are exported separately)
WATER_MATS = {"M4_Sea", "M4_Pond", "M4_Cooum"}
COLL_UNIQUE = {"E4R_Terrain"}        # one baked 0..1 set per tile (no tiling swatch)


def log(*a):
    s = f"[{time.time() - T0:7.1f}s] " + " ".join(str(x) for x in a)
    print(s, flush=True)
    LOG.append(s)


def clean(n):
    return re.sub(r"[^A-Za-z0-9_]", "_", n.replace("-", "n").replace(".", "_"))


if not BLEND or not (COLLS or PROP_COLLS or SCATTER):
    raise SystemExit("usage: -- --blend <name> --collections A,B [--props C,D] --out export/<element>")
path = os.path.join(ART, "blend", BLEND + ".blend")
if os.path.normcase(bpy.data.filepath) != os.path.normcase(path):
    bpy.ops.wm.open_mainfile(filepath=path)
os.makedirs(os.path.join(OUT, "meshes"), exist_ok=True)
os.makedirs(os.path.join(OUT, "textures"), exist_ok=True)
os.makedirs(os.path.join(SHARED, "textures"), exist_ok=True)
scene = bpy.context.scene
vl = scene.view_layers[0]


def find_lc(lc, name):
    if lc.name == name:
        return lc
    for c in lc.children:
        r = find_lc(c, name)
        if r:
            return r


def unexclude(lc):
    lc.exclude = False
    lc.hide_viewport = False
    for c in lc.children:
        unexclude(c)


# ------------------------------------------------------------------------------------------------------------ gather
objs_by_coll = {}
for cn in COLLS:
    c = bpy.data.collections.get(cn)
    if c is None or c.library is not None:
        raise SystemExit(f"collection {cn} is missing or linked in {BLEND}")
    unexclude(find_lc(vl.layer_collection, cn))
    c.hide_viewport = c.hide_render = False
    objs = [o for o in (c.objects if cn in COLL_DIRECT else c.all_objects) if o.type == "MESH" and o.library is None and o.name not in SKIP_OBJS]
    for o in objs:
        o.hide_set(False)
        o.hide_viewport = False
        for m in o.modifiers:
            if m.type == "SUBSURF":
                m.show_viewport = False          # adaptive (render-time) subdivision: the base mesh is the surface
    objs_by_coll[cn] = objs
prop_empties, prop_srcs, seen = [], [], set()
for cn in PROP_COLLS:
    c = bpy.data.collections.get(cn)
    if c is None or c.library is not None:
        raise SystemExit(f"props collection {cn} is missing or linked in {BLEND}")
    for o in c.all_objects:
        ic = o.instance_collection if o.instance_type == "COLLECTION" else None
        if ic is None or o.name in seen:
            continue
        seen.add(o.name)
        prop_empties.append(o)
        if ic not in prop_srcs:
            prop_srcs.append(ic)
for ic in prop_srcs:
    lc = find_lc(vl.layer_collection, ic.name)
    if lc:
        unexclude(lc)
    ic.hide_viewport = ic.hide_render = False
    for o in list(ic.all_objects):                       # a list: hide_set invalidates the live iterator
        try:
            o.hide_set(False)
        except RuntimeError:
            pass
        o.hide_viewport = False
vl.update()
dg = bpy.context.evaluated_depsgraph_get()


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


def is_decal(m):
    """surface = Mix Shader with a Transparent BSDF input (Blender-only overlay decal; the opaque Unreal masters cannot show it)"""
    out = next((n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None) if m.use_nodes else None
    src = out.inputs["Surface"].links[0].from_node if out and out.inputs["Surface"].is_linked else None
    return src is not None and src.type == "MIX_SHADER" and any(
        i.is_linked and i.links[0].from_node.type == "BSDF_TRANSPARENT" for i in src.inputs)


PAINT_ATTRS = ("paint", "trim")              # element 6 per-object colour attributes (walls, trims)


def paint_attr(m):
    """name of the per-object colour attribute a material reads ('paint' walls, 'trim' trims), else None"""
    if m is None or not m.use_nodes:
        return None
    return next((n.attribute_name for n in mat_nodes(m) if n.type == "ATTRIBUTE" and n.attribute_type == "OBJECT"
                 and n.attribute_name in PAINT_ATTRS), None)


def reads_paint(m):
    """materials tinted by a per-object colour attribute (element 6): swatch baked white, colour goes to vertex colours"""
    return paint_attr(m) is not None and any(n.type == "ATTRIBUTE" and n.attribute_type == "OBJECT" and n.attribute_name in PAINT_ATTRS
                                                 for n in mat_nodes(m))


def mesh_arrays(me):
    """local arrays of a mesh: co, loop vertex idx, loop_start, loop_total, material idx, smooth, uvs"""
    nv, nl, npoly = len(me.vertices), len(me.loops), len(me.polygons)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    lv = np.empty(nl, np.int64)
    me.loops.foreach_get("vertex_index", lv)
    ps = np.empty(npoly, np.int64)
    me.polygons.foreach_get("loop_start", ps)
    pt = np.diff(np.append(ps, nl))
    pm = np.empty(npoly, np.int64)
    me.polygons.foreach_get("material_index", pm)
    sm = np.empty(npoly, np.bool_)
    try:
        me.polygons.foreach_get("use_smooth", sm)
    except Exception:
        sm[:] = False
    uvs = {}
    for l in me.uv_layers:
        a = np.empty(nl * 2, np.float32)
        l.data.foreach_get("uv", a)
        uvs[l.name] = a.reshape(-1, 2)
    return {"co": co.reshape(-1, 3), "lv": lv, "ps": ps, "pt": pt, "pm": pm, "sm": sm, "uvs": uvs,
            "mats": [m.original if m else None for m in me.materials]}


def to_world(a, mw):
    """apply a 4x4 matrix; flips winding when mirrored"""
    M = np.array(mw, np.float64)
    co = (a["co"].astype(np.float64) @ M[:3, :3].T + M[:3, 3]).astype(np.float32)
    out = dict(a, co=co)
    if np.linalg.det(M[:3, :3]) < 0:
        idx = np.arange(len(a["lv"]))
        pid = np.repeat(np.arange(len(a["ps"])), a["pt"])
        rev = a["ps"][pid] + a["pt"][pid] - 1 - (idx - a["ps"][pid])
        out["lv"] = a["lv"][rev]
        out["uvs"] = {k: v[rev] for k, v in a["uvs"].items()}
    return out


inst_by_parent = {}
scatter = {}                                             # (scatter object, source object name) -> [name, arrays, [world matrices]]
want = {o for objs in objs_by_coll.values() for o in objs}
cache = {}
for oi in dg.object_instances:
    if not oi.is_instance or oi.parent is None or oi.object.type != "MESH":
        continue
    me = oi.object.data
    k = me.session_uid
    if oi.parent.original.name in SCATTER:
        k = oi.object.original.name                      # session_uid of instance meshes is not stable here
        if (oi.parent.original.name, k) not in scatter:
            a = mesh_arrays(me)
            lay = next((l.name for l in me.uv_layers if l.active_render), next(iter(a["uvs"]), None))
            a["uvs"] = {"UVMap": a["uvs"][lay]} if lay else {}
            scatter[(oi.parent.original.name, k)] = [oi.parent.original.name + "__" + k, a, []]
        scatter[(oi.parent.original.name, k)][2].append(oi.matrix_world.copy())
        continue
    if oi.parent.original not in want:
        continue
    if k not in cache:
        cache[k] = mesh_arrays(me)
    inst_by_parent.setdefault(oi.parent.original, []).append((cache[k], oi.matrix_world.copy()))
log("collections", {k: len(v) for k, v in objs_by_coll.items()}, "objects with GN instances:", len(inst_by_parent))

parts_by_coll = {}
for cn, objs in objs_by_coll.items():
    parts = []
    for o in objs:
        mats = {s.material.name for s in o.material_slots if s.material}
        if mats and mats <= SKIP_MATS:
            continue
        decal = bool(mats) and not mats & WATER_MATS and all(is_decal(s.material) for s in o.material_slots if s.material)
        if SKIP_DECALS and decal:
            log("skip decal", o.name, sorted(mats))           # a swatch bake of a transparent mix comes out black and mirror-smooth
            continue
        if DECALS_ONLY and not decal:
            continue
        if len(o.data.polygons):
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
            a = mesh_arrays(me)
            a["mats"] = [s.material for s in o.material_slots] if o.material_slots else a["mats"]
            if any(paint_attr(m) in o.keys() for m in a["mats"] if paint_attr(m)):   # per-polygon linear paint / trim colour (white elsewhere)
                mc = np.array([o[paint_attr(m)][:3] if paint_attr(m) and paint_attr(m) in o.keys() else (1.0, 1.0, 1.0) for m in a["mats"]]
                              or [(1.0, 1.0, 1.0)], np.float32)
                a["pc"] = mc[np.minimum(a["pm"], len(mc) - 1)]
            parts.append(to_world(a, o.matrix_world))
            bpy.data.meshes.remove(me)
        for a, mw in inst_by_parent.get(o, []):
            parts.append(to_world(a, mw))
    parts_by_coll[cn] = parts
    log(cn, len(parts), "parts", sum(len(p["ps"]) for p in parts), "polys")


prop_parts = {}                                          # evaluated now: the depsgraph goes stale once the bake scene is prepared
for ic in prop_srcs:
    parts = prop_parts[ic.name] = []
    for o in list(ic.all_objects):
        if o.type != "MESH" or o.library is not None or not len(o.data.polygons):
            continue
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
        a = mesh_arrays(me)
        a["mats"] = [s.material for s in o.material_slots] if o.material_slots else a["mats"]
        lay = next((l.name for l in me.uv_layers if l.active_render), next(iter(a["uvs"]), None))
        a["uvs"] = {"UVMap": a["uvs"][lay]} if lay else {}          # one UV set per prop, same name across parts
        parts.append(to_world(a, o.matrix_world))
        bpy.data.meshes.remove(me)


def merge(parts):
    """one set of global arrays + a material list for a collection"""
    mats, mi = [], {}
    V, LV, PS, PT, PM, SM, PC = [], [], [], [], [], [], []
    uv_names = sorted({n for p in parts for n in p["uvs"]})
    UV = {n: [] for n in uv_names}
    vo = lo = 0
    for p in parts:
        remap = []
        for m in p["mats"]:
            if m not in mi:
                mi[m] = len(mats)
                mats.append(m)
            remap.append(mi[m])
        remap = np.array(remap or [0], np.int64)
        V.append(p["co"])
        LV.append(p["lv"] + vo)
        PS.append(p["ps"] + lo)
        PT.append(p["pt"])
        PM.append(remap[np.minimum(p["pm"], len(remap) - 1)])
        SM.append(p["sm"])
        PC.append(p.get("pc", np.ones((len(p["ps"]), 3), np.float32)))
        for n in uv_names:
            UV[n].append(p["uvs"].get(n, np.zeros((len(p["lv"]), 2), np.float32)))
        vo += len(p["co"])
        lo += len(p["lv"])
    cat = np.concatenate
    return {"co": cat(V), "lv": cat(LV), "ps": cat(PS), "pt": cat(PT), "pm": cat(PM), "sm": cat(SM), "pc": cat(PC),
            "uvs": {n: cat(v) for n, v in UV.items()}, "mats": mats}


# ----------------------------------------------------------------------------------------------------------- probes
probe_out = []
for (px, py) in PROBES:
    rec = {"xy": [px, py], "hits": {}}
    for cn, parts in parts_by_coll.items():
        if not parts:
            continue
        g = merge(parts)
        tris, tri_poly = [], []
        for pi, (s, n) in enumerate(zip(g["ps"], g["pt"])):
            for k in range(1, n - 1):
                tris.append((g["lv"][s], g["lv"][s + k], g["lv"][s + k + 1]))
                tri_poly.append(pi)
        bvh = BVHTree.FromPolygons([tuple(v) for v in g["co"].tolist()], tris)
        zs, org = [], Vector((px, py, 300.0))
        for _ in range(8):
            h = bvh.ray_cast(org, Vector((0, 0, -1)), 400.0)
            if h[0] is None:
                break
            mm = g["mats"][g["pm"][tri_poly[h[2]]]]
            zs.append({"z": round(h[0].z, 3), "material": mm.name if mm else None})
            org = Vector((px, py, h[0].z - 0.005))
        if zs:
            rec["hits"][cn] = zs
    probe_out.append(rec)
    log("probe", px, py, rec["hits"])

# --------------------------------------------------------------------------------------------------------- materials
def principled(m):
    return next((n for n in mat_nodes(m) if n.type == "BSDF_PRINCIPLED"), None)


HORIZ_HINT = ("asphalt", "fp_", "median", "footpath", "promenade", "ground", "marking", "mark_")


def has_images(m):
    return any(n.type == "TEX_IMAGE" and n.image for n in mat_nodes(m))


def uv_node_names(m):
    return sorted({n.uv_map for n in mat_nodes(m) if n.type == "UVMAP" and n.uv_map})


def socket_colour(sock, depth=0):
    """approximate linear colour arriving at a colour socket: follows RGB / ramp / mix (base input) / hue-sat / group-free chains.
    shortcut: procedural textures and math are not evaluated (mid grey); bake the material instead when that matters"""
    if not sock.is_linked:
        v = sock.default_value
        return tuple(v[:3]) if hasattr(v, "__len__") else (float(v),) * 3
    n = sock.links[0].from_node
    if depth > 8:
        return (0.5, 0.5, 0.5)
    if n.type == "RGB":
        return tuple(n.outputs[0].default_value[:3])
    if n.type == "VALTORGB":
        els = n.color_ramp.elements
        return tuple(sum(e.color[k] for e in els) / len(els) for k in range(3))
    if n.type in ("MIX", "MIX_RGB"):
        cols = [i for i in n.inputs if i.type == "RGBA" and i.enabled]
        return socket_colour(cols[0], depth + 1) if cols else (0.5, 0.5, 0.5)
    if n.type in ("HUE_SAT", "BRIGHTCONTRAST", "GAMMA", "INVERT", "CURVE_RGB") and "Color" in n.inputs:
        return socket_colour(n.inputs["Color"], depth + 1)
    if n.type == "ATTRIBUTE":
        return (1.0, 1.0, 1.0)
    return (0.5, 0.5, 0.5)


def flat_colour(m):
    p = principled(m)
    return socket_colour(p.inputs["Base Color"]) if p else (0.5, 0.5, 0.5)


def metallic_of(m):
    p = principled(m)
    return float(p.inputs["Metallic"].default_value) if p else 0.0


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
    """half-offset crossfade (same as the landmark exporter)"""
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


def flat_set(m, root, stem):
    """8x8 flat colour / roughness / flat normal into root/textures"""
    c = np.array(flat_colour(m), np.float32)
    c = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0), 1 / 2.4) - 0.055)
    p = principled(m)
    rg = float(p.inputs["Roughness"].default_value) if p else 0.5
    files = {}
    for suffix, val, cs in (("BC", c, "sRGB"), ("R", np.full(3, rg, np.float32), "Non-Color"), ("N", np.array([0.5, 0.5, 1.0], np.float32), "Non-Color")):
        full = os.path.join(root, "textures", f"T_{stem}_{suffix}.png")
        write_png(full, np.tile(val, (8, 8, 1)), cs)
        files[suffix.lower()] = os.path.relpath(full, OUT).replace("\\", "/")
    return files


def bake_pass(ob, kind, res, cs):
    img = bpy.data.images.new("_bk", res, res, alpha=False)
    img.colorspace_settings.name = cs
    added = []
    for sl in ob.material_slots:
        if sl.material is None:
            continue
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


def bake_set(ob, res, folder_root, stem, tile):
    """BC, R, N PNGs into folder_root/textures; returns {'bc': path relative to OUT}"""
    files = {}
    for suffix, kind, cs in (("BC", "DIFFUSE", "sRGB"), ("R", "ROUGHNESS", "Non-Color"), ("N", "NORMAL", "Non-Color")):
        px = bake_pass(ob, kind, res, cs)
        if tile:
            px = tileable(px, normal=(suffix == "N"))
        full = os.path.join(folder_root, "textures", f"T_{stem}_{suffix}.png")
        write_png(full, px[..., :3], cs)
        files[suffix.lower()] = os.path.relpath(full, OUT).replace("\\", "/")
    return files


def decal_bake(ob, res, stem):
    """BC (+ alpha from the decal's Mix Shader factor), R, N of a unique decal tile: bakes with the Principled BSDF wired straight to the output
    (through the Transparent mix the colour pass comes out dark), then the opacity as emission. Returns files as bake_set."""
    saved = []
    for sl in ob.material_slots:
        nt = sl.material.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
        mix = out.inputs["Surface"].links[0].from_node
        pi = next(i for i in (1, 2) if mix.inputs[i].is_linked and mix.inputs[i].links[0].from_node.type != "BSDF_TRANSPARENT")
        em = nt.nodes.new("ShaderNodeEmission")
        inv = nt.nodes.new("ShaderNodeMath")                # Mix Shader: factor 0 = input 1, so opacity = 1 - fac when the BSDF is input 1
        inv.operation = "SUBTRACT" if pi == 1 else "ADD"
        inv.inputs[0].default_value = 1.0 if pi == 1 else 0.0
        if mix.inputs[0].is_linked:
            nt.links.new(mix.inputs[0].links[0].from_socket, inv.inputs[1])
        else:
            inv.inputs[1].default_value = mix.inputs[0].default_value
        nt.links.new(inv.outputs[0], em.inputs["Color"])
        saved.append((nt, out, mix, mix.inputs[pi].links[0].from_socket, em, inv))
    files = {}
    try:
        for nt, out, mix, bsdf, em, inv in saved:
            nt.links.new(bsdf, out.inputs["Surface"])
        px = {}
        for suffix, kind, cs in (("BC", "DIFFUSE", "sRGB"), ("R", "ROUGHNESS", "Non-Color"), ("N", "NORMAL", "Non-Color")):
            px[suffix] = bake_pass(ob, kind, res, cs)
        for nt, out, mix, bsdf, em, inv in saved:
            nt.links.new(em.outputs[0], out.inputs["Surface"])
        bc = px["BC"].copy()
        bc[..., 3] = np.clip(bake_pass(ob, "EMIT", res, "Non-Color")[..., 0], 0, 1)
        px["BC"] = bc
        for suffix, cs in (("BC", "sRGB"), ("R", "Non-Color"), ("N", "Non-Color")):
            full = os.path.join(OUT, "textures", f"T_{stem}_{suffix}.png")
            write_png(full, px[suffix] if suffix == "BC" else px[suffix][..., :3], cs, alpha=suffix == "BC")
            files[suffix.lower()] = os.path.relpath(full, OUT).replace("\\", "/")
    finally:
        for nt, out, mix, bsdf, em, inv in saved:
            nt.links.new(mix.outputs[0], out.inputs["Surface"])
            nt.nodes.remove(em)
            nt.nodes.remove(inv)
    log("decal alpha coverage", stem, round(float((bc[..., 3] > 0.5).mean()), 3))
    return files


def swatch_plane(m, horizontal):
    """T x T m plane facing +Z (ground-like) or -Y (walls) at z 3.. so effects near z=0 stay out; UV layers: metres under every name the material's
    UV Map nodes ask for, plus UVBake 0..1 (bake target)"""
    z0 = 3.0
    if horizontal:
        verts = [(0, 0, z0), (T, 0, z0), (T, T, z0), (0, T, z0)]
        mp = lambda v: (v[0], v[1])
    else:
        verts = [(0, 0, z0), (T, 0, z0), (T, 0, z0 + T), (0, 0, z0 + T)]
        mp = lambda v: (v[0], v[2] - z0)
    me = bpy.data.meshes.new("_sw")
    me.from_pydata(verts, [], [(0, 1, 2, 3)])
    names = uv_node_names(m) or ["UVMetres"]
    for nm in names:
        l = me.uv_layers.new(name=nm)
        for i, lp in enumerate(me.loops):
            l.data[i].uv = mp(verts[lp.vertex_index])
    ub = me.uv_layers.new(name="UVBake")
    for i, lp in enumerate(me.loops):
        u, v = mp(verts[lp.vertex_index])
        ub.data[i].uv = (u / T, v / T)
    me.uv_layers.active = ub
    me.materials.append(m)
    ob = bpy.data.objects.new("_sw", me)
    for k in PAINT_ATTRS:                                # neutral tint: the per-building colour is applied by vertex colour in Unreal
        ob[k] = (1.0, 1.0, 1.0)
    scene.collection.objects.link(ob)
    return ob


def principled_flags(m):
    p = principled(m)
    return p is not None


# ------------------------------------------------------------------------------------------------- piece construction
def build_mesh(name, g, sel_polys, carry_uv):
    """mesh from the polygons sel_polys (indices) of global arrays g, world space; returns mesh, used materials, per-poly normal-z share"""
    starts, tot = g["ps"][sel_polys], g["pt"][sel_polys]
    offs = np.cumsum(tot) - tot
    lid = np.repeat(starts - offs, tot) + np.arange(tot.sum())
    uniq, inv = np.unique(g["lv"][lid], return_inverse=True)
    V = g["co"][uniq]
    pm = g["pm"][sel_polys]
    used = sorted(set(pm.tolist()))
    remap = {u: i for i, u in enumerate(used)}
    faces = [tuple(inv[s:s + n].tolist()) for s, n in zip(offs.tolist(), tot.tolist())]
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], faces)
    me.update()
    if len(me.polygons) != len(faces):
        raise RuntimeError(f"{name}: from_pydata dropped polygons")
    for u in used:
        me.materials.append(g["mats"][u] if u < len(g["mats"]) else None)
    me.polygons.foreach_set("material_index", np.array([remap[v] for v in pm.tolist()], np.int32))
    try:
        me.polygons.foreach_set("use_smooth", g["sm"][sel_polys])
    except Exception:
        pass
    if any(reads_paint(g["mats"][u]) for u in used if u < len(g["mats"])):    # per-corner vertex colour "Col" = paint (linear)
        pcs = g["pc"][sel_polys]
        painted = np.isin(pm, [u for u in used if reads_paint(g["mats"][u])])
        assert painted.any() and (pcs[painted] < 0.999).any(), f"{name}: paint colours missing / all white"
        ca = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
        rgba = np.ones((len(me.loops), 4), np.float32)
        rgba[:, :3] = np.repeat(pcs, tot, axis=0)
        ca.data.foreach_set("color", rgba.reshape(-1))
    carried = {}
    for n in carry_uv:
        carried[n] = g["uvs"][n][lid] if n in g["uvs"] else np.zeros((len(lid), 2), np.float32)
    return me, [g["mats"][u] if u < len(g["mats"]) else None for u in used], inv, offs, tot, carried


def add_uv(me, name, arr):
    l = me.uv_layers.new(name=name)
    l.data.foreach_set("uv", np.ascontiguousarray(arr, np.float32).reshape(-1))
    return l


def metre_uv(me):
    """planar metre UVs by dominant normal: top (x, y), walls (y, z) or (x, z)"""
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lv = np.empty(len(me.loops), np.int64)
    me.loops.foreach_get("vertex_index", lv)
    ps = np.empty(len(me.polygons), np.int64)
    me.polygons.foreach_get("loop_start", ps)
    pt = np.diff(np.append(ps, len(lv)))
    p0, p1, p2 = (co[lv[ps + k]] for k in (0, 1, 2))
    nr = np.abs(np.cross(p1 - p0, p2 - p0))
    pid = np.repeat(np.arange(len(ps)), pt)
    c = co[lv]
    top = (nr[:, 2] >= nr[:, 0]) & (nr[:, 2] >= nr[:, 1])
    side_x = ~top & (nr[:, 0] >= nr[:, 1])
    uv = np.where(top[pid][:, None], c[:, [0, 1]], np.where(side_x[pid][:, None], c[:, [1, 2]], c[:, [0, 2]]))
    return uv, float(nr[:, 2].sum() / max(nr.sum(), 1e-9))


# ------------------------------------------------------------------------------------------------------------ build
scene.render.engine = "CYCLES"
pr = bpy.context.preferences.addons["cycles"].preferences
pr.compute_device_type = "OPTIX"
try:
    pr.refresh_devices()
except Exception:
    pr.get_devices()
for d in pr.devices:
    d.use = d.type != "CPU"
scene.cycles.device = "GPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = False
scene.cycles.use_denoising = False
scene.render.bake.margin = 16
log("devices", [(d.name, d.type, d.use) for d in pr.devices])
for lc in vl.layer_collection.children:       # bake scene: only the objects linked to the scene collection
    lc.exclude = True

materials_out, mesh_out, fallbacks = {}, [], []
n_bake = 0
used_names = set()


def is_sign(m):
    """element-6 shop-sign artwork: one image on per-face 0..1 UVs (06_buildings_build _signuv); a 4 m tiling swatch scrambles it.
    shortcut: matched by the M6_Sign_ name prefix, extend if other per-face artwork materials appear"""
    return m is not None and m.name.startswith("M6_Sign_") and has_images(m)


def sign_mi(m):
    """unique (0..1 UV) record for a sign: its own image with the material's 18 % fade to pale grey; flat roughness / normal"""
    stem = clean(m.name)
    key = "MI_NM_" + stem
    if key in materials_out:
        return key
    img = next(n.image for n in mat_nodes(m) if n.type == "TEX_IMAGE" and n.image)
    files = flat_set(m, SHARED, stem)
    write_png(os.path.join(SHARED, "textures", f"T_{stem}_BC.png"), img_px(img)[..., :3] * 0.82 + 0.15, "sRGB")
    materials_out[key] = {"mi": key, "source": m.name, "metallic": 0.0, "masked": False, "shared": True, "paint": None,
                          "kind": "unique", "tile_m": None, **files}
    log("sign", stem, img.size[:])
    return key


def mi_for(m, horizontal):
    """material instance record for a non-unique material (flat or swatch), cached across elements in export/_shared"""
    global n_bake
    stem = clean(m.name)
    key = ("MI_NM_" + stem)
    if key in materials_out:
        return key
    rec = {"mi": key, "source": m.name, "metallic": round(metallic_of(m), 3), "masked": False, "shared": True, "paint": None}
    if reads_paint(m):
        rec["vc_paint"] = True
    cached = all(os.path.isfile(os.path.join(SHARED, "textures", f"T_{stem}_{s}.png")) for s in ("BC", "R", "N"))
    if cached and os.path.getsize(os.path.join(SHARED, "textures", f"T_{stem}_BC.png")) < 2000:
        cached = False                                  # an 8x8 flat fallback from before procedural colours were baked
    if m.name in WATER_MATS:                            # no bake: the importer's water master ignores the textures
        rec.update(kind="water", tile_m=T, **flat_set(m, SHARED, stem))
    elif not has_images(m) and not (principled(m) and principled(m).inputs["Base Color"].is_linked):
        rec.update(kind="tiled", tile_m=T, **flat_set(m, SHARED, stem))       # plain colour (procedural base colours are baked below)
    elif cached and not REBAKE and not reads_paint(m):      # paint swatches are always re-baked (old caches were baked with black paint)
        rec.update(kind="tiled", tile_m=T, **{s.lower(): f"../_shared/textures/T_{stem}_{s}.png" for s in ("BC", "R", "N")})
        log("swatch cached", stem)
    else:
        ob = swatch_plane(m, horizontal)
        try:
            files = bake_set(ob, SW_RES, SHARED, stem, True)
            n_bake += 3
            rec.update(kind="tiled", tile_m=T)
        except Exception as ex:
            log("BAKE FAILED -> flat colour:", m.name, repr(ex))
            fallbacks.append({"material": m.name, "reason": repr(ex)})
            rec.update(kind="tiled", tile_m=T, **flat_set(m, SHARED, stem))
        finally:
            me = ob.data
            bpy.data.objects.remove(ob)
            bpy.data.meshes.remove(me)
        log("baked swatch", stem, "horizontal" if horizontal else "vertical")
    for k in ("bc", "r", "n"):                          # relative to OUT, forward slashes
        rec[k] = os.path.relpath(os.path.join(SHARED, "textures", f"T_{stem}_{k.upper()}.png"), OUT).replace("\\", "/")
    materials_out[key] = rec
    return key


def export_fbx(path, ob):
    for o in scene.objects:
        o.select_set(False)
    scene.collection.objects.link(ob)
    vl.objects.active = ob
    ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, global_scale=1.0, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE",
                             add_leaf_bones=False, colors_type="LINEAR", object_types={"MESH"}, bake_anim=False, use_mesh_modifiers=False)
    scene.collection.objects.unlink(ob)


for cn in COLLS:
    parts = parts_by_coll[cn]
    if not parts:
        log("EMPTY collection", cn)
        continue
    prefix, collision = COLL.get(cn, ("SM_" + clean(cn), "complex"))
    if DECALS_ONLY:
        prefix, collision = prefix + "_Decal", "none"
    unique = cn in COLL_UNIQUE or DECALS_ONLY
    g = merge(parts)
    # horizontal share per material (area-agnostic polygon count): picks the swatch plane orientation
    carry = sorted({n for m in g["mats"] if m for n in uv_node_names(m)}) if unique else         (["UVMap"] if "UVMap" in g["uvs"] and any(is_sign(m) for m in g["mats"]) else [])
    cent = np.add.reduceat(g["co"][g["lv"]], g["ps"], axis=0) / g["pt"][:, None]
    bad = ~np.isfinite(cent).all(1)                      # NaN instance transforms (kerb modules) -> drop those polygons
    if bad.any():
        log(cn, "dropped", int(bad.sum()), "polygons with non-finite coordinates")
        cent[bad] = 1e9
    cx = np.floor((cent[:, 0] - ORIGIN) / TILE).astype(np.int64)
    cy = np.floor((cent[:, 1] - ORIGIN) / TILE).astype(np.int64)
    keep = ~bad
    horiz = {}
    for (ix, iy) in sorted(set(zip(cx[keep].tolist(), cy[keep].tolist()))):
        sel = np.nonzero((cx == ix) & (cy == iy) & keep)[0]
        me, mats, inv, offs, tot, carried = build_mesh(f"{prefix}_{ix}_{iy}", g, sel, carry)
        name = f"{prefix}_{ix}_{iy}"
        if name in used_names:
            raise RuntimeError("duplicate mesh name " + name)
        used_names.add(name)
        me.name = name
        muv, hshare = metre_uv(me)
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        lo, hi = co.min(0), co.max(0)
        if unique:                                           # bake in world space with the material's own UV + a 0..1 bake UV
            for n_, arr in carried.items():
                add_uv(me, n_, arr)
            lvv = np.empty(len(me.loops), np.int64)
            me.loops.foreach_get("vertex_index", lvv)
            ext = np.maximum(hi[:2] - lo[:2], 1e-3)
            add_uv(me, "UVBake", (co[lvv][:, :2] - lo[:2]) / ext)
            me.uv_layers.active = me.uv_layers["UVBake"]
            ob = bpy.data.objects.new(name, me)
            scene.collection.objects.link(ob)
            stem = "MI_NM_" + name[3:]
            scene.cycles.samples = 8                          # colour/roughness/normal are deterministic: few samples are enough
            try:
                files = decal_bake(ob, TX_RES, stem[3:]) if DECALS_ONLY else bake_set(ob, TX_RES, OUT, stem[3:], False)
                n_bake += 3
            except Exception as ex:
                log("BAKE FAILED -> flat colour:", name, repr(ex))
                fallbacks.append({"material": name, "reason": repr(ex)})
                files = flat_set(mats[0], OUT, stem[3:])
            scene.cycles.samples = SAMPLES
            scene.collection.objects.unlink(ob)
            bpy.data.objects.remove(ob)
            for l in list(me.uv_layers):                     # export: only the 0..1 layer
                if l.name != "UVBake":
                    me.uv_layers.remove(l)
            materials_out[stem] = {"mi": stem, "source": name, "kind": "unique", "tile_m": None, "bc": files["bc"], "r": files["r"],
                                   "n": files["n"], "metallic": 0.0, "masked": DECALS_ONLY, "shared": False, "paint": None}
            smap = {m.name: stem for m in mats if m}
            log("baked", stem)
        else:
            if "UVMap" in carried:                          # sign faces keep their own 0..1 UVs (unique sign material)
                pmi = np.empty(len(me.polygons), np.int64)
                me.polygons.foreach_get("material_index", pmi)
                sl = np.repeat(np.array([is_sign(m) for m in mats])[pmi], tot)
                muv = np.where(sl[:, None], carried["UVMap"], muv)
            add_uv(me, "UVMetres", muv)
            smap = {m.name: sign_mi(m) if is_sign(m) else mi_for(m, any(h in m.name.lower() for h in HORIZ_HINT) or hshare > 0.5)
                    for m in mats if m and m.use_nodes}
        if cn.startswith("RD_") or cn == "BR_Deck":
            # element 3 builds many road sheets facing down (Cycles draws both sides, Unreal culls them: the terrain showed
            # through the road). Face them up; a flipped slab bottom stays hidden under its top.
            bm = bmesh.new()
            bm.from_mesh(me)
            down = [f for f in bm.faces if f.normal.z < -0.5]
            bmesh.ops.reverse_faces(bm, faces=down)
            bm.to_mesh(me)
            bm.free()
            assert not any(p.normal.z < -0.5 for p in me.polygons), "road faces still facing down"
            log(name, "flipped", len(down), "down-facing faces")
        pivot = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]))
        me.transform(Matrix.Translation(-pivot))
        ob = bpy.data.objects.new(name, me)
        rel = f"meshes/{name}.fbx"
        export_fbx(os.path.join(OUT, rel), ob)
        mesh_out.append({"name": name, "source": cn, "fbx": rel, "location_m": [round(float(v), 4) for v in pivot],
                         "rotation_deg": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "collision": collision,
                         "slots": [{"slot": m.name, "mi": smap[m.name]} for m in mats if m and m.name in smap],
                         "triangles": int(sum(max(n - 2, 0) for n in tot.tolist())),
                         "bounds_m": [round(float(v), 3) for v in (hi - lo)]})
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)
    log(cn, "->", sum(1 for m in mesh_out if m["source"] == cn), "tiles")

# ------------------------------------------------------------------------------------------------------------ props
def classify_images(m):
    """image role by file-name tokens (same rules as 05_landmarks_export.py): bc / n / r (gloss is inverted) / a"""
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


def to_srgb(a):
    """float images hold scene-linear pixels; the BC PNGs are written as sRGB (coconut palm bakes came out near black)"""
    a = a.copy()
    c = np.clip(a[..., :3], 0, None)
    a[..., :3] = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)
    return a


def prop_material(m):
    """copy / composite a material's images to props/textures; returns the slot record (keys as 05_landmarks_export.py)"""
    if m.name in prop_tex:
        return prop_tex[m.name]
    ims = classify_images(m)
    rec = {"slot": m.name, "mi": "MI_NM_P_" + clean(m.name), "bc": None, "r": None, "n": None, "masked": False,
           "metallic": round(metallic_of(m), 3), "color": [round(float(c), 4) for c in flat_colour(m)]}
    base = clean(m.name)
    bc = img_px(ims["bc"]).copy() if "bc" in ims and ims["bc"].size[0] > 0 else None
    if bc is not None and ims["bc"].is_float:
        bc = to_srgb(bc)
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
                alpha = alpha[np.arange(h) * alpha.shape[0] // h][:, np.arange(w) * alpha.shape[1] // w]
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
os.makedirs(os.path.join(OUT, "props", "textures"), exist_ok=True) if prop_srcs or scatter else None
# (source name, parts, instance_offset, instances or None = from empties)
prop_items = [(ic.name, prop_parts[ic.name], ic.instance_offset, None) for ic in prop_srcs]
prop_items += [(nm, [to_world(a, Matrix.Identity(4))], (0, 0, 0), mws) for nm, a, mws in scatter.values()]
for srcname, parts, ioff, inst_mws in prop_items:
    name = "SM_" + clean(re.sub(r"^(SRC|MOD)_", "", srcname))
    if name in used_names:
        raise RuntimeError("duplicate prop name " + name)
    used_names.add(name)
    if not parts:
        log("prop source has no meshes:", srcname)
        continue
    g = merge(parts)
    sel = np.arange(len(g["ps"]))
    me, mats, inv, offs, tot, carried = build_mesh(name, g, sel, ["UVMap"] if "UVMap" in g["uvs"] else [])
    for n_, arr in carried.items():
        add_uv(me, n_, arr)
    me.transform(Matrix.Translation(-Vector(ioff)))
    slot_recs = [prop_material(m) for m in mats if m]
    ob = bpy.data.objects.new(name, me)
    export_fbx(os.path.join(OUT, f"props/{name}.fbx"), ob)
    instances = []
    for mw in (inst_mws if inst_mws is not None else [e.matrix_world for e in prop_empties if e.instance_collection.name == srcname]):
        instances.append({"location_m": [round(v, 4) for v in mw.translation],
                          "rotation_deg": [round(math.degrees(a), 3) for a in mw.to_euler()],
                          "scale": [round(v, 4) for v in mw.to_scale()]})
    props_out.append({"name": name, "source": srcname, "fbx": f"props/{name}.fbx", "collision": "none", "slots": slot_recs,
                      "triangles": int(sum(max(n - 2, 0) for n in tot.tolist())), "instances": instances})
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    log("prop", name, int(props_out[-1]["triangles"]), "tris", len(slot_recs), "slots", len(instances), "instances",
        [("masked" if s["masked"] else "opaque") for s in slot_recs])

lights_out = []
for cn in LIGHT_COLLS:
    for o in bpy.data.collections[cn].all_objects:
        if o.type == "LIGHT":
            d = o.data
            lights_out.append({"name": clean(o.name), "type": d.type, "location_m": [round(v, 3) for v in o.location],        # no parents; matrix_world is stale (collection not evaluated)
                               "rotation_deg": [round(math.degrees(a), 3) for a in o.rotation_euler], "energy_w": d.energy,
                               "color": [round(c, 4) for c in d.color], "spot_deg": round(math.degrees(d.spot_size), 2) if d.type == "SPOT" else None})
    log("lights", cn, len(lights_out))
if LAMP_HEADS:
    pre, lens = LAMP_HEADS.split(":")
    for o in sorted((o for objs in objs_by_coll.values() for o in objs if o.name.startswith(pre)), key=lambda o: o.name):
        li = [i for i, s in enumerate(o.material_slots) if s.material and s.material.name == lens]
        pts = [o.matrix_world @ p.center for p in o.data.polygons if p.material_index in li]
        if not pts:
            raise SystemExit(f"--lamp-heads: {o.name} has no {lens} faces")
        c = sum(pts, Vector()) / len(pts)
        lights_out.append({"name": clean(o.name) + "_lamp", "type": "SPOT", "location_m": [round(c.x, 3), round(c.y, 3), round(min(p.z for p in pts) - 0.05, 3)],
                           "rotation_deg": [0.0, 0.0, 0.0], "energy_w": 2500.0, "color": [1.0, 0.88, 0.72], "spot_deg": 120.0})   # as the D7 street lamps
    log("lamp heads", pre, sum(1 for l in lights_out if l["name"].startswith(clean(pre))))

manifest = {"element": os.path.basename(OUT.rstrip("/\\")), "blend": BLEND, "collections": COLLS,
            "coordinates": "slice-local metres, X east, Y north, Z up; origin SW corner E 4030200 N 2805850 EPSG:7755",
            "tile_m": TILE, "materials": list(materials_out.values()), "meshes": mesh_out, "props": props_out, "probes": probe_out,
            "fallbacks": fallbacks, "lights": lights_out}
json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)

# ------------------------------------------------------------------------------------------------------- self check
missing = []
files = [m["fbx"] for m in mesh_out] + [p["fbx"] for p in props_out]
for m in materials_out.values():
    files += [m["bc"], m["r"], m["n"]]
for p in props_out:
    files += [s[k] for s in p["slots"] for k in ("bc", "r", "n") if s[k]]
for f in files:
    if not os.path.isfile(os.path.normpath(os.path.join(OUT, f))):
        missing.append(f)
mis = set(materials_out)
for m in mesh_out:
    for s in m["slots"]:
        if s["mi"] not in mis:
            missing.append("MI " + s["mi"])
per = {c: sum(1 for m in mesh_out if m["source"] == c) for c in COLLS}
log(f"SELFCHECK props={len(props_out)} instances={sum(len(p['instances']) for p in props_out)} lights={len(lights_out)}")
log(f"SELFCHECK meshes={len(mesh_out)} per_collection={per} materials={len(materials_out)} bakes={n_bake} "
    f"tris={sum(m['triangles'] for m in mesh_out)} fallbacks={len(fallbacks)} missing={missing}")
open(os.path.join(OUT, "export_log.txt"), "w").write("\n".join(LOG))
print("EXPORT_OK" if not missing and (mesh_out or props_out) else "EXPORT_FAIL")
