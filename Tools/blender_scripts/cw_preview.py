"""Preview renders for the compound-wall kit: a contact sheet and street close-ups. Cycles on the CPU only.

Ground and road use Poly Haven CC0 textures already in Data/Source/polyhaven (preview only; they are not part of the kit).
"""
import math
import os
import random

import bpy
from mathutils import Euler, Vector

PH = "Data/Source/polyhaven"
STRENGTH = [0.08]
RES_SCALE = [1.0]


def _ph_material(root, slug, scale, tint=None):
    name = "PV_" + slug
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / scale, 1 / scale, 1 / scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    d = os.path.join(root, PH, slug)

    def tex(kind, nc):
        fn = [f for f in os.listdir(d) if ("_%s_" % kind) in f]
        if not fn:
            return None
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(os.path.join(d, fn[0]).replace("\\", "/"), check_existing=True)
        n.image.colorspace_settings.name = "Non-Color" if nc else "sRGB"
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n
    c = tex("diff", False)
    if tint:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(c.outputs["Color"], mix.inputs["A"])
        mix.inputs["B"].default_value = (*tint, 1)
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(c.outputs["Color"], bsdf.inputs["Base Color"])
    r = tex("rough", True)
    if r:
        nt.links.new(r.outputs["Color"], bsdf.inputs["Roughness"])
    n = tex("nor_gl", True)
    if n:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _plane(name, x0, x1, y0, y1, z, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    return ob


def _clear_scene_except(keep):
    for ob in list(bpy.context.scene.objects):
        if ob.name not in keep:
            bpy.data.objects.remove(ob)


def _world(sun_elev=48.0, sun_rot=210.0):
    w = bpy.data.worlds.get("PV_World") or bpy.data.worlds.new("PV_World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    types = [i.identifier for i in sky.bl_rna.properties["sky_type"].enum_items]
    pick = next((t for t in types if t in ("NISHITA", "MULTIPLE_SCATTERING", "SINGLE_SCATTERING")), types[0])
    sky.sky_type = pick
    for attr, val in (("sun_elevation", math.radians(sun_elev)), ("sun_rotation", math.radians(sun_rot)), ("altitude", 10.0),
                      ("air_density", 1.0), ("dust_density", 2.5), ("ozone_density", 1.0), ("sun_disc", True), ("sun_intensity", 1.0)):
        if hasattr(sky, attr):
            try:
                setattr(sky, attr, val)
            except Exception:
                pass
    bg.inputs["Strength"].default_value = STRENGTH[0]
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    print("SKY", pick)
    return pick


def _setup_render(samples, res, path):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    if hasattr(sc.cycles, "denoiser"):
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    if hasattr(sc.cycles, "denoising_use_gpu"):
        sc.cycles.denoising_use_gpu = False
    sc.cycles.max_bounces = 6
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = int(100 * RES_SCALE[0])
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = path
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    sc.view_settings.exposure = -0.2


def _camera(loc, look_at, lens=35.0, ortho=None):
    cam = bpy.data.cameras.new("PV_Cam")
    if ortho:
        cam.type = "ORTHO"
        cam.ortho_scale = ortho
    cam.lens = lens
    cam.clip_end = 500
    ob = bpy.data.objects.new("PV_Cam", cam)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(look_at) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = ob
    return ob


def _instance(src, name, loc, yaw=0.0, mats=None):
    ob = bpy.data.objects.new(name, src.data)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = Euler((0, 0, yaw))
    if mats:
        for i, m in enumerate(mats):
            if m is not None:
                ob.material_slots[i].link = "OBJECT"
                ob.material_slots[i].material = m
    return ob


def _mats_for(src, overrides, vm, tex_info):
    """Per-object material list: overrides {slot: variant}."""
    out = []
    for m in src.data.materials:
        slot = m.name.split("_")[2]
        v = overrides.get(slot)
        out.append(vm(slot, v, tex_info) if v else None)
    return out


def _ground(root, x0, x1, road_y0, road_y1, far=40.0):
    soil = _ph_material(root, "red_laterite_soil_stones", 2.0, tint=(0.52, 0.48, 0.46))
    asph = _ph_material(root, "asphalt_04", 3.0, tint=(0.42, 0.42, 0.43))
    _plane("PV_Soil", x0 - far, x1 + far, -far, far, 0.0, soil)
    _plane("PV_Road", x0 - far, x1 + far, road_y1, road_y0, 0.012, asph)


HOUSE_COLS = {"cream": (0.72, 0.67, 0.56), "terracotta": (0.66, 0.50, 0.44), "lightgreen": (0.56, 0.62, 0.52), "skyblue": (0.55, 0.63, 0.68),
              "limewash": (0.74, 0.73, 0.69), "paleyellow": (0.74, 0.68, 0.47)}


def _house(name, x0, x1, y0, depth, h, mat, win_mat, rng):
    """Very plain background house so the skyline is not empty (preview only)."""
    me = bpy.data.meshes.new(name)
    v = [(x0, y0, -0.2), (x1, y0, -0.2), (x1, y0 + depth, -0.2), (x0, y0 + depth, -0.2),
         (x0, y0, h), (x1, y0, h), (x1, y0 + depth, h), (x0, y0 + depth, h)]
    f = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
    me.from_pydata(v, [], f)
    uv = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = ((co.x + co.y) / 3.84, (co.z % 2.56) / 2.56 * 0 + co.z / 7.68 + 0.3)
    me.materials.append(_house_mat(mat))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    # windows: dark recesses on the street face
    floors = int(h // 3.0)
    for fl in range(floors):
        n = max(1, int((x1 - x0) // 2.6))
        for i in range(n):
            cx = x0 + (i + 0.5) * (x1 - x0) / n
            z = fl * 3.0 + 1.0
            wm = bpy.data.meshes.new(name + "_w")
            wm.from_pydata([(cx - 0.6, y0 - 0.01, z), (cx + 0.6, y0 - 0.01, z), (cx + 0.6, y0 - 0.01, z + 1.3), (cx - 0.6, y0 - 0.01, z + 1.3)],
                           [], [(0, 1, 2, 3)])
            wm.materials.append(win_mat)
            wo = bpy.data.objects.new(name + "_w", wm)
            bpy.context.scene.collection.objects.link(wo)
    # flat roof parapet
    return ob


def _house_mat(colour):
    """Plain filler material for background houses (preview only): flat paint colour with soft noise."""
    key = "PV_House_%.2f_%.2f_%.2f" % colour
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.6
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 0.25
    lin = tuple(c ** 2.2 for c in colour)
    mix.inputs["A"].default_value = (*lin, 1)
    nt.links.new(nz.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.9
    return m


def _win_mat():
    m = bpy.data.materials.get("PV_Window") or bpy.data.materials.new("PV_Window")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.02, 0.025, 0.03, 1)
    b.inputs["Roughness"].default_value = 0.2
    return m


def contact_sheet(objs, tex_info, vm, out, root, samples, log):
    _clear_scene_except(set())
    _world(52, 200)
    rows = [
        ["SM_CW_Plaster_2m@cream", "SM_CW_Plaster_2m@paleyellow", "SM_CW_Plaster_2m@lightgreen", "SM_CW_Plaster_2m@skyblue",
         "SM_CW_Plaster_2m@terracotta", "SM_CW_Plaster_1m", "SM_CW_Plaster_0p5m", "SM_CW_Tall_2m", "SM_CW_Tall_Glass_2m",
         "SM_CW_Tall_Barbed_2m", "SM_CW_Tall_1m"],
        ["SM_CW_LowGrille_Bars_2m", "SM_CW_LowGrille_Diamond_2m", "SM_CW_LowGrille_Bars_1m", "SM_CW_LowGrille_Bars_0p5m",
         "SM_CW_Brick_2m", "SM_CW_Brick_Stepped_2m", "SM_CW_Brick_1m", "SM_CW_Block_2m", "SM_CW_Block_1m",
         "SM_CW_Pillar_Flat", "SM_CW_Pillar_Pyramid", "SM_CW_Pillar_Tall", "SM_CW_Pillar_Gate", "SM_CW_MeterBox", "SM_CW_NumberPlaque"],
        ["SM_CW_Gate_A_Closed", "SM_CW_Gate_A_HalfOpen", "SM_CW_Gate_B_Closed", "SM_CW_Gate_B_HalfOpen", "SM_CW_Gate_C_Closed",
         "SM_CW_Gate_C_HalfOpen", "SM_CW_PedGate_A", "SM_CW_PedGate_A_HalfOpen", "SM_CW_PedGate_C", "SM_CW_Kolam"],
    ]
    gap = 0.7
    widths = []
    for r in rows:
        w = 0.0
        for key in r:
            name = key.split("@")[0]
            ob = objs[name]
            xs = [v.co.x for v in ob.data.vertices]
            w += max(xs) - min(xs) + gap
        widths.append(w)
    W = max(widths)
    for ri, r in enumerate(rows):
        x = (W - widths[ri]) / 2
        y = ri * 4.5
        for key in r:
            name, _, var = key.partition("@")
            src = objs[name]
            xs = [v.co.x for v in src.data.vertices]
            mats = _mats_for(src, {"Paint": var}, vm, tex_info) if var else None
            if name == "SM_CW_MeterBox" or name == "SM_CW_NumberPlaque":
                # show the wall props on a short stub of wall
                stub = objs["SM_CW_Plaster_0p5m"]
                _instance(stub, "PV_" + key + "_stub", (x - 0.25 - min(xs), y, 0), mats=_mats_for(stub, {"Paint": "skyblue"}, vm, tex_info))
                _instance(src, "PV_" + key, (x - min(xs), y - 0.115, 0))
            elif name == "SM_CW_Kolam":
                _instance(src, "PV_" + key, (x + 0.9, y - 1.0, 0))
            else:
                _instance(src, "PV_" + key, (x - min(xs), y, 0), mats=mats)
            x += max(xs) - min(xs) + gap
    _ground(root, 0, W, -2.2, -9.0)
    cx = W / 2
    _camera((cx - 6.0, -26.0, 10.0), (cx, 4.5, 0.9), lens=50, ortho=W * 1.02)
    _setup_render(samples, (3600, 1250), out)
    bpy.ops.render.render(write_still=True)
    log("RENDER " + out)


STREET = [
    # (piece, {slot: variant}) left to right along +X; '|' marks a plot boundary (small gap-free change of owner)
    ("SM_CW_Pillar_Flat", {"Paint": "skyblue"}), ("SM_CW_Block_2m", {}), ("SM_CW_Pillar_Flat", {"Paint": "limewash"}),
    ("SM_CW_Block_2m", {}), ("SM_CW_Pillar_Flat", {"Paint": "limewash"}), ("SM_CW_Block_1m", {}),
    ("SM_CW_Pillar_Pyramid", {"Paint": "terracotta"}), ("SM_CW_Plaster_2m", {"Paint": "terracotta"}), ("SM_CW_Pillar_Pyramid", {"Paint": "terracotta"}),
    ("SM_CW_Plaster_1m", {"Paint": "terracotta"}), ("SM_CW_Pillar_Gate", {"Paint": "terracotta"}), ("SM_CW_Gate_A_Closed", {"Metal": "green"}),
    ("SM_CW_Pillar_Gate", {"Paint": "terracotta"}), ("SM_CW_PedGate_A_HalfOpen", {"Metal": "green"}), ("SM_CW_Pillar_Pyramid", {"Paint": "terracotta"}),
    ("SM_CW_Plaster_2m", {"Paint": "terracotta"}), ("SM_CW_Pillar_Flat", {"Paint": "lightgreen"}),
    ("SM_CW_LowGrille_Bars_2m", {}), ("SM_CW_Pillar_Flat", {"Paint": "lightgreen"}), ("SM_CW_LowGrille_Bars_2m", {}),
    ("SM_CW_Pillar_Gate", {"Paint": "lightgreen"}), ("SM_CW_Gate_B_HalfOpen", {}), ("SM_CW_Pillar_Gate", {"Paint": "lightgreen"}),
    ("SM_CW_LowGrille_Bars_1m", {}), ("SM_CW_Pillar_Flat", {"Paint": "lightgreen"}),
    ("SM_CW_Brick_2m", {}), ("SM_CW_Brick_2m", {}), ("SM_CW_Brick_Stepped_2m", {}),
    ("SM_CW_Pillar_Tall", {}), ("SM_CW_Tall_Glass_2m", {}), ("SM_CW_Pillar_Tall", {}), ("SM_CW_Tall_Glass_2m", {}),
    ("SM_CW_Pillar_Tall", {}), ("SM_CW_Tall_Barbed_2m", {"Paint": "paleyellow"}), ("SM_CW_Pillar_Tall", {}), ("SM_CW_Tall_Barbed_2m", {"Paint": "paleyellow"}),
    ("SM_CW_Pillar_Tall", {}),
]


def street_scene(objs, tex_info, vm, root, log):
    _clear_scene_except(set())
    rng = random.Random(9)
    x = 0.0
    marks = {}
    for i, (name, ov) in enumerate(STREET):
        src = objs[name]
        snap = next(p["snap_length_m"] for p in __import__("cw_pieces").PIECES if p["name"] == name)
        _instance(src, "PV_%02d_%s" % (i, name), (x, 0, 0), mats=_mats_for(src, ov, vm, tex_info))
        marks.setdefault(name, []).append(x)
        x += snap
    L = x
    # extras at the first vehicle gate
    gx = marks["SM_CW_Gate_A_Closed"][0]
    _instance(objs["SM_CW_Kolam"], "PV_kolam", (gx + 1.75, -0.95, 0.0))
    pg = marks["SM_CW_Pillar_Gate"][0]
    _instance(objs["SM_CW_MeterBox"], "PV_meter", (pg - 0.6, -0.115, 0.0))
    _instance(objs["SM_CW_NumberPlaque"], "PV_plaque", (marks["SM_CW_Pillar_Gate"][1] + 0.225, -0.225, 0.0))
    # second gate gets a smaller kolam
    k2 = _instance(objs["SM_CW_Kolam"], "PV_kolam2", (marks["SM_CW_Gate_B_HalfOpen"][0] + 1.75, -1.0, 0.0), yaw=0.3)
    k2.scale = (0.7, 0.7, 1)
    # background houses behind the walls, opposite side walls across the road
    win = _win_mat()
    cols = ["cream", "terracotta", "lightgreen", "skyblue", "limewash", "paleyellow"]
    hx = -2.0
    while hx < L + 4:
        w = rng.uniform(7, 11)
        _house("PV_house", hx, hx + w - 1.5, rng.uniform(3.5, 5.5), 9, rng.choice([6.2, 6.2, 9.2]), HOUSE_COLS[rng.choice(cols)], win, rng)
        hx += w
    x2 = -4.0
    seq = [("SM_CW_Pillar_Flat", {"Paint": "cream"}), ("SM_CW_Plaster_2m", {"Paint": "cream"})] * 3 + \
          [("SM_CW_Pillar_Gate", {"Paint": "skyblue"}), ("SM_CW_Gate_C_Closed", {}), ("SM_CW_Pillar_Gate", {"Paint": "skyblue"})] + \
          [("SM_CW_Plaster_2m", {"Paint": "skyblue"}), ("SM_CW_Pillar_Flat", {"Paint": "skyblue"})] * 3 + \
          [("SM_CW_LowGrille_Diamond_2m", {}), ("SM_CW_Pillar_Flat", {"Paint": "paleyellow"})] * 4 + \
          [("SM_CW_Block_2m", {}), ("SM_CW_Pillar_Flat", {"Paint": "limewash"})] * 4
    ox = L + 4.0
    for name, ov in seq:   # far side faces the road: rotate 180 degrees, run toward -X
        snap = next(p["snap_length_m"] for p in __import__("cw_pieces").PIECES if p["name"] == name)
        _instance(objs[name], "PV_far_" + name, (ox, -10.6, 0), yaw=math.pi, mats=_mats_for(objs[name], ov, vm, tex_info))
        ox -= snap
    for i in range(int(L // 10) + 2):
        _house("PV_farhouse", L + 2 - (i + 1) * 9.5, L + 2 - i * 9.5 - 1.5, -14.5 - 9, 9, rng.choice([6.2, 9.2]),
               HOUSE_COLS[rng.choice(cols)], win, rng)
    _ground(root, 0, L, -1.7, -8.9)
    return L, marks


def render_all(objs, tex_info, vm, prev_dir, root, samples, only, log):
    os.makedirs(prev_dir, exist_ok=True)
    sc = bpy.context.scene
    for ob in list(sc.collection.children):
        sc.collection.children.unlink(ob)          # hide the kit row; previews instance its meshes
    if only in (None, "contact"):
        contact_sheet(objs, tex_info, vm, prev_dir + "/contact_sheet.png", root, max(16, samples // 2), log)
    if only in (None, "street", "gate", "institutional"):
        L, marks = street_scene(objs, tex_info, vm, root, log)
        _world(32, 228)
        gx = marks["SM_CW_Gate_A_Closed"][0]
        shots = {
            "street": ((gx - 7.0, -5.8, 1.55), (gx + 9.0, 0.6, 1.1), 28),
            "gate": ((gx + 1.2, -6.2, 1.5), (gx + 1.4, 0.0, 1.0), 32),
            "institutional": ((marks["SM_CW_Tall_Glass_2m"][0] - 2.5, -4.2, 1.6), (marks["SM_CW_Tall_Barbed_2m"][1] + 1.0, 0.0, 1.5), 30),
        }
        for k, (loc, at, lens) in shots.items():
            if only not in (None, k):
                continue
            for ob in [o for o in sc.objects if o.type == "CAMERA"]:
                bpy.data.objects.remove(ob)
            _camera(loc, at, lens)
            _setup_render(samples, (1920, 1080), prev_dir + "/street_%s.png" % k)
            bpy.ops.render.render(write_still=True)
            log("RENDER street_%s" % k)
