"""Scanned trees for Project A: Poly Haven CC0 models (Rob Tuytel, Rico Cilliers et al.) prepared as replacement species meshes.

    blender -b --factory-startup --python scan_trees.py -- <polyhaven_models dir> <trees obj dir> <out dir>

Each species listed in MAP gets SM_Scan_<species>.fbx: the source model's parts (or one plant variant of a multi-plant sheet), joined,
stood on its base (trunk centred on the origin, lowest point at z=0), scaled to the height of the Blender tree it replaces
(tree_NN.obj, NN = species - 14) or to a fixed height, optionally widened (spreading crowns such as rain tree and banyan).
Material slots keep their source names; Game/Scripts/setup_foliage.py gives them Unreal materials by name (leaves vs bark).
Units: centimetres with a 0.01 scene unit scale (same convention as the car, see prep_car.py).
"""
import math, os, sys
import bpy
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]
SRC, OBJ_DIR, OUT = args[0], args[1], args[2]
os.makedirs(OUT, exist_ok=True)

# species name: (source asset, variant suffix or None, height: "obj" or metres, crown widening factor)
MAP = {
    "mango": ("island_tree_01", None, "obj", 1.15),
    "neem": ("island_tree_02", None, "obj", 1.0),
    "tamarind": ("island_tree_03", None, "obj", 1.2),
    "peepal": ("island_tree_01", None, "obj", 1.3),
    "rain_tree": ("island_tree_02", None, "obj", 1.9),
    "banyan": ("island_tree_03", None, "obj", 2.0),
    "jamun": ("island_tree_02", None, "obj", 1.1),
    "pongamia": ("island_tree_01", None, "obj", 1.05),
    "jacaranda": ("jacaranda_tree", None, "obj", 1.0),
    "shrub": ("pachira_aquatica_01", "_d", 1.9, 1.0),
    # flowering trees: the scanned shapes, with a blossom share of the leaves recoloured in the engine (leaf slot renamed <slot>__<species>)
    "flame_tree": ("island_tree_02", None, 9.0, 1.6),
    "gulmohar": ("island_tree_02", None, "obj", 1.6),
    "golden_shower": ("island_tree_01", None, "obj", 1.0),
    "copperpod": ("island_tree_03", None, "obj", 1.3),
    "frangipani": ("island_tree_03", None, "obj", 0.95),
    "bougainvillea": ("pachira_aquatica_01", "_d", 2.2, 1.3),
    # casuarina: a scanned crown pulled in narrow (a designed stand-in; no free scan of a casuarina exists)
    "casuarina": ("island_tree_03", None, 14.0, 0.33),
    "casuarina_b": ("island_tree_03", None, "obj", 0.32),
    "ashoka": ("island_tree_01", None, "obj", 0.6),            # tall and narrow
    "broadleaf_a": ("island_tree_02", None, 9.0, 1.1),
    "broadleaf_b": ("island_tree_03", None, 8.0, 1.2),
}
BLOSSOM = {"flame_tree", "gulmohar", "golden_shower", "copperpod", "frangipani", "bougainvillea"}
SPECIES_ID = {"mango": 14, "neem": 15, "tamarind": 16, "peepal": 17, "rain_tree": 18, "banyan": 19, "jamun": 20, "pongamia": 21,
              "ashoka": 22, "jacaranda": 29, "shrub": 5, "gulmohar": 28, "golden_shower": 30, "copperpod": 31, "frangipani": 32,
              "coconut_c": 23, "coconut_d": 24, "palmyra": 25, "areca": 26, "casuarina_b": 27, "banana": 33}
# palms: a tapered, slightly bending bark trunk (the island tree's bark) and a crown made from the scanned bird's-nest fern (fern_02),
# scaled up and drooped. species: (fern part, height "obj" or metres, crown diameter m, trunk radius cm at the foot, lean degrees, droop)
PALMS = {
    "coconut_a": ("_b", 12.0, 9.5, 17.0, 7.0, 0.55),
    "coconut_b": ("_b", 10.0, 9.0, 16.0, 4.0, 0.6),
    "coconut_c": ("_b", "obj", 8.0, 17.0, 9.0, 0.55),
    "coconut_d": ("_b", "obj", 9.0, 16.0, 3.0, 0.6),
    "palmyra": ("_b", "obj", 6.0, 26.0, 0.0, 0.2),
    "areca": ("_b", "obj", 4.5, 9.0, 1.5, 0.45),
    "banana": ("_b", "obj", 4.2, 11.0, 3.0, 0.3),
}



LEAF_KEEP = 0.45        # share of leaf cards kept (whole cards); the rest are deleted and the kept ones enlarged a little
LEAF_GROW = 1.22
TWIG_KEEP = 0.55        # share of twig cards (the branches material) kept


def thin_mesh(ob, seed=1, word="leaves", keep=None, grow=None):
    """Cut a scanned tree to about a third of its triangles: whole leaf cards are dropped (cards are found as vertex-connected
    islands of the leaf material), the survivors grow a little about their centre, and the wood is decimated. Keeps the import
    within memory (30 species of 1-4 M triangles ran the editor past 100 GB while saving) and helps the frame rate."""
    import numpy as np
    import bmesh
    me = ob.data
    slots = [sl.material.name if sl.material else "" for sl in ob.material_slots]
    leaf_slots = {i for i, n in enumerate(slots) if word in n}
    keep = LEAF_KEEP if keep is None else keep
    grow = LEAF_GROW if grow is None else grow
    if not leaf_slots:
        return
    nf = len(me.polygons)
    mat = np.zeros(nf, np.int32); me.polygons.foreach_get("material_index", mat)
    tot = np.zeros(nf, np.int32); me.polygons.foreach_get("loop_total", tot)
    start = np.zeros(nf, np.int32); me.polygons.foreach_get("loop_start", start)
    lv = np.zeros(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", lv)
    leaf = np.isin(mat, list(leaf_slots))
    # vertex-connected islands over leaf faces: label propagation (cards are tiny, so a few rounds settle)
    lab = np.arange(len(me.vertices), dtype=np.int64)
    face_of_loop = np.repeat(np.arange(nf), tot)
    leaf_loop = leaf[face_of_loop]
    fl, vl = face_of_loop[leaf_loop], lv[leaf_loop]
    for _ in range(40):
        fmin = np.full(nf, np.iinfo(np.int64).max, np.int64)
        np.minimum.at(fmin, fl, lab[vl])
        new = lab.copy()
        np.minimum.at(new, vl, fmin[fl])
        if np.array_equal(new, lab):
            break
        lab = new
    card = np.full(nf, -1, np.int64)
    first = start[leaf]
    card[leaf] = lab[lv[first]]
    rng = np.random.default_rng(seed)
    uniq = np.unique(card[leaf])
    keep_card = dict(zip(uniq.tolist(), (rng.random(len(uniq)) < keep).tolist()))
    drop = np.zeros(nf, bool)
    drop[leaf] = [not keep_card[c] for c in card[leaf].tolist()]
    # grow the kept cards about their centre
    co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    kept_leaf_v = np.unique(vl[~drop[fl]])
    vlab = lab[kept_leaf_v]
    order = np.argsort(vlab)
    vlab_s, v_s = vlab[order], kept_leaf_v[order]
    cuts = np.flatnonzero(np.r_[True, vlab_s[1:] != vlab_s[:-1]])
    sums = np.add.reduceat(co[v_s], cuts, axis=0)
    counts = np.diff(np.r_[cuts, len(v_s)])
    centres = np.repeat(sums / counts[:, None], counts, axis=0)
    co[v_s] = centres + (co[v_s] - centres) * grow
    me.vertices.foreach_set("co", co.ravel())
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.flatnonzero(drop).tolist()], context="FACES")
    bm.to_mesh(me)
    bm.free()


def obj_height_cm(species):
    path = os.path.join(OBJ_DIR, "tree_%02d.obj" % (SPECIES_ID[species] - 14))
    zmax = -1e9
    with open(path) as f:
        for line in f:
            if line.startswith("v "):
                zmax = max(zmax, float(line.split()[3]))
    return zmax


for species, (asset, variant, height, widen) in MAP.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.scale_length = 0.01
    d = os.path.join(SRC, asset)
    gltf = [f for f in os.listdir(d) if f.endswith(".gltf")][0]
    bpy.ops.import_scene.gltf(filepath=os.path.join(d, gltf))
    meshes = [o for o in scene.objects if o.type == "MESH"]
    if variant:
        meshes = [o for o in meshes if o.name.endswith(variant)]
    for o in [o for o in scene.objects if o.type == "MESH" and o not in meshes]:
        bpy.data.objects.remove(o)
    # bake transforms (glTF imports in metres; we work in centimetres)
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.data = o.data.copy()
        o.data.transform(Matrix.Scale(100.0, 4) @ mw)
        o.matrix_world = Matrix.Identity(4)
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = "SM_Scan_" + species
    vs = [v.co.copy() for v in ob.data.vertices]
    zmin = min(v.z for v in vs)
    zmax = max(v.z for v in vs)
    # The scans stand on a patch of ground (flat faces of the trunk material within 30 cm of the base). In the game the terrain is the
    # ground: scaled up, the patch became a sand-coloured disc many metres wide. Remove it.
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    trunk_slots = {i for i, sl in enumerate(ob.material_slots) if sl.material and "leaves" not in sl.material.name and "branches" not in sl.material.name}
    drop = [f for f in bm.faces if f.material_index in trunk_slots and f.calc_center_median().z < zmin + 30.0 and f.normal.z > 0.6]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bm.to_mesh(ob.data)
    bm.free()
    if variant is None:              # whole scanned trees; the small shrub keeps its full detail
        thin_mesh(ob, 1, "leaves")
        thin_mesh(ob, 2, "branches", TWIG_KEEP, 1.0)
    vs = [v.co.copy() for v in ob.data.vertices]
    zmin = min(v.z for v in vs)
    zmax = max(v.z for v in vs)
    base = [v for v in vs if v.z < zmin + 0.04 * (zmax - zmin)]        # trunk foot
    cx = sum(v.x for v in base) / len(base)
    cy = sum(v.y for v in base) / len(base)
    target = obj_height_cm(species) if height == "obj" else height * 100.0
    s = target / (zmax - zmin)
    ob.data.transform(Matrix.Diagonal((s, s, s, 1.0)) @ Matrix.Translation((-cx, -cy, -zmin)))
    if widen < 1.0:
        # narrow species (casuarina, ashoka): the whole tree is pulled in, low branches included
        ob.data.transform(Matrix.Diagonal((widen, widen, 1.0, 1.0)))
    elif widen != 1.0:
        # widen the crown only: no stretch below 25 % of the height (trunk and roots keep their shape), full stretch above 60 %
        for v in ob.data.vertices:
            t = min(max((v.co.z / target - 0.25) / 0.35, 0.0), 1.0)
            k = 1.0 + (widen - 1.0) * t * t * (3.0 - 2.0 * t)
            v.co.x *= k
            v.co.y *= k
    # sink 12 cm so the root flare sits in the terrain on gentle slopes
    ob.data.transform(Matrix.Translation((0.0, 0.0, -12.0)))
    if species in BLOSSOM:
        for sl in ob.material_slots:
            if sl.material and "leaves" in sl.material.name:
                m2 = sl.material.copy()
                m2.name = sl.material.name + "__" + species
                sl.material = m2
    # glTF "front" is -Y in Blender; the trees are round, so no turn is needed. Materials keep their names.
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    out = os.path.join(OUT, ob.name + ".fbx")
    bpy.ops.export_scene.fbx(filepath=out, use_selection=True, object_types={"MESH"}, global_scale=1.0, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE",
                             path_mode="STRIP", embed_textures=False)
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    vs = [v.co for v in ob.data.vertices]
    print("SCAN_OK %s from %s%s: %d tris, %.1f x %.1f x %.1f m, mats %s" % (
        species, asset, variant or "", tris, (max(v.x for v in vs) - min(v.x for v in vs)) / 100, (max(v.y for v in vs) - min(v.y for v in vs)) / 100,
        (max(v.z for v in vs) - min(v.z for v in vs)) / 100, [s.material.name for s in ob.material_slots if s.material]), flush=True)


# ---------------------------------------------------------------- palms
import bmesh as _bm
for species, (part, height, crown_m, trunk_r, lean_deg, droop) in PALMS.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.scale_length = 0.01
    H = (obj_height_cm(species) if height == "obj" else height * 100.0)
    # bark material: borrow the island tree's trunk material by name (the engine maps it to the scanned bark instance)
    d = os.path.join(SRC, "island_tree_01")
    bpy.ops.import_scene.gltf(filepath=os.path.join(d, [f for f in os.listdir(d) if f.endswith(".gltf")][0]))
    bark = bpy.data.materials["island_tree_01"]
    for o in [o for o in scene.objects]:
        bpy.data.objects.remove(o)
    d = os.path.join(SRC, "fern_02")
    bpy.ops.import_scene.gltf(filepath=os.path.join(d, [f for f in os.listdir(d) if f.endswith(".gltf")][0]))
    fern = [o for o in scene.objects if o.type == "MESH" and o.name.endswith(part)][0]
    for o in [o for o in scene.objects if o is not fern]:
        bpy.data.objects.remove(o)
    mw = fern.matrix_world.copy()
    fern.parent = None
    fern.data = fern.data.copy()
    fern.data.transform(Matrix.Scale(100.0, 4) @ mw)
    fern.matrix_world = Matrix.Identity(4)
    vs = [v.co for v in fern.data.vertices]
    low = min(vs, key=lambda v: v.z)
    span = max(max(v.x for v in vs) - min(v.x for v in vs), max(v.y for v in vs) - min(v.y for v in vs))
    k = crown_m * 100.0 / span
    lean = math.radians(lean_deg)
    top = Vector((math.sin(lean) * H * 0.5, 0.0, H))                 # trunk bends towards +X, top displaced by half the lean
    for v in fern.data.vertices:
        r = Vector((v.co.x - low.x, v.co.y - low.y)).length * k
        z = (v.co.z - low.z) * k * 0.7 - droop * (r * r) / (crown_m * 50.0)   # fronds rise a little, then droop
        v.co = Vector(((v.co.x - low.x) * k, (v.co.y - low.y) * k, z)) + top - Vector((0, 0, 40.0))
    # trunk: 14 sides, 24 rings, tapering, quadratic bend, bark UVs in metres
    bm = _bm.new()
    sides, rings = 14, 24
    rows = []
    for j in range(rings + 1):
        t = j / rings
        zc = t * H
        cx = math.sin(lean) * H * 0.5 * t * t
        r = trunk_r * (1.25 - 0.45 * t) * (1.0 + 0.6 * max(0.0, 0.08 - t) / 0.08)   # flared foot
        row = []
        for i in range(sides):
            a = 2 * math.pi * i / sides
            row.append(bm.verts.new((cx + math.cos(a) * r, math.sin(a) * r, zc)))
        rows.append(row)
    uv = bm.loops.layers.uv.new("UVMap")
    for j in range(rings):
        for i in range(sides):
            f = bm.faces.new((rows[j][i], rows[j][(i + 1) % sides], rows[j + 1][(i + 1) % sides], rows[j + 1][i]))
            for lp, (uu, vv) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                lp[uv].uv = (uu * 2 * math.pi * trunk_r / sides / 100.0, vv * H / rings / 100.0)
    me = bpy.data.meshes.new("trunk")
    bm.to_mesh(me)
    bm.free()
    trunk = bpy.data.objects.new("trunk", me)
    scene.collection.objects.link(trunk)
    trunk.data.materials.append(bark)
    bpy.ops.object.select_all(action="DESELECT")
    trunk.select_set(True)
    fern.select_set(True)
    bpy.context.view_layer.objects.active = fern
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = "SM_Scan_" + species
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, ob.name + ".fbx"), use_selection=True, object_types={"MESH"}, global_scale=1.0,
                             apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE",
                             path_mode="STRIP", embed_textures=False)
    vs = [v.co for v in ob.data.vertices]
    print("SCAN_OK %s (palm, fern%s crown): %d verts, %.1f x %.1f x %.1f m, mats %s" % (species, part, len(vs),
        (max(v.x for v in vs) - min(v.x for v in vs)) / 100, (max(v.y for v in vs) - min(v.y for v in vs)) / 100,
        (max(v.z for v in vs) - min(v.z for v in vs)) / 100, [sl.material.name for sl in ob.material_slots if sl.material]), flush=True)
