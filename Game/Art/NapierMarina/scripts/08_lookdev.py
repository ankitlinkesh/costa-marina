"""Lookdev stills of the element-8 vehicle library: neutral studio (grey cyclorama) + Poly Haven HDRI + area key,
Cycles OptiX, denoised.
    blender -b blend/08_vehicles.blend --python scripts/08_lookdev.py -- <tag> [key ...] [--res 1920x1080] [--samples N]
           [--view front34|rear34|front|rear|side|close]
Builds a temporary scene (not saved) with one collection instance per vehicle; instance properties set the lookdev paint
(paint / metal / dirt / plate_idx).  Writes renders/08_vehicles/lookdev/<tag>_<key>[_<view>].png
"""
import glob
import math
import os
import sys
import time

import bmesh
import bpy
from mathutils import Vector

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ART, "renders", "08_vehicles", "lookdev")
os.makedirs(OUT, exist_ok=True)
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
tag = argv[0] if argv else "ld"
res, spp, keys, view = (1920, 1080), 192, [], "front34"
i = 1
while i < len(argv):
    if argv[i] == "--res":
        res = tuple(int(v) for v in argv[i + 1].split("x"))
        i += 2
    elif argv[i] == "--samples":
        spp = int(argv[i + 1])
        i += 2
    elif argv[i] == "--view":
        view = argv[i + 1]
        i += 2
    else:
        keys.append(argv[i])
        i += 1
# Chennai-realistic lookdev colours (linear rgb, metallic)
LOOK = {"nexon": ((0.78, 0.79, 0.80), 0.0), "veloster": ((0.50, 0.51, 0.53), 0.75), "camry": ((0.60, 0.61, 0.62), 0.75),
        "taxi_escape": ((0.82, 0.82, 0.80), 0.0), "landcruiser": ((0.025, 0.025, 0.028), 0.4),
        "volvo_s90": ((0.08, 0.13, 0.26), 0.7), "sedan_generic": ((0.28, 0.012, 0.01), 0.55),
        "q3": ((0.27, 0.28, 0.30), 0.75), "pickup": ((0.80, 0.80, 0.79), 0.0), "jeep": ((0.80, 0.80, 0.78), 0.0),
        "hatch_old": ((0.30, 0.014, 0.01), 0.0)}

sc = bpy.data.scenes.new("LOOKDEV")
w = bpy.data.worlds.new("LD_world")
w.use_nodes = True
nt = w.node_tree
env = nt.nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(glob.glob(os.path.join(ART, "textures", "hdri", "*.hdr"))[0])
mp = nt.nodes.new("ShaderNodeMapping")
tc = nt.nodes.new("ShaderNodeTexCoord")
nt.links.new(tc.outputs["Generated"], mp.inputs[0])
nt.links.new(mp.outputs[0], env.inputs[0])
mp.inputs["Rotation"].default_value[2] = math.radians(140)
nt.links.new(env.outputs[0], nt.nodes["Background"].inputs[0])
nt.nodes["Background"].inputs[1].default_value = 0.8
sc.world = w
# cyclorama: floor curving up into a back wall behind the car (-X side and +Y side seen by the cameras)
me = bpy.data.meshes.new("LD_cyc")
bm = bmesh.new()
Rr, Wd2 = 6.0, 40.0
prof = [(14.0, 0.0)] + [(-Rr * math.sin(a), Rr - Rr * math.cos(a)) for a in [k * math.pi / 2 / 16 for k in range(17)]] \
    + [(-Rr, 14.0)]
rows = []
for y in (-Wd2 / 2, Wd2 / 2):
    rows.append([bm.verts.new((x - 7.0, y, z)) for x, z in prof])
for k in range(len(prof) - 1):
    bm.faces.new((rows[0][k], rows[0][k + 1], rows[1][k + 1], rows[1][k]))
bm.to_mesh(me)
bm.free()
for p in me.polygons:
    p.use_smooth = True
cyc = bpy.data.objects.new("LD_cyc", me)
sc.collection.objects.link(cyc)
fm = bpy.data.materials.new("LD_floor")
fm.use_nodes = True
pb = fm.node_tree.nodes["Principled BSDF"]
pb.inputs["Base Color"].default_value = (0.10, 0.10, 0.10, 1)
pb.inputs["Roughness"].default_value = 0.55
me.materials.append(fm)
key_l = bpy.data.objects.new("LD_key", bpy.data.lights.new("LD_key", "AREA"))
key_l.data.energy = 2500
key_l.data.size = 5.0
key_l.location = (4.0, 5.0, 5.5)
key_l.rotation_euler = (Vector((0, 0, 0.6)) - key_l.location).to_track_quat("-Z", "Y").to_euler()
sc.collection.objects.link(key_l)
for k, (y, e) in enumerate(((4.0, 900), (-4.5, 500))):   # long strip softboxes: readable highlight lines on the paint
    st = bpy.data.objects.new(f"LD_strip{k}", bpy.data.lights.new(f"LD_strip{k}", "AREA"))
    st.data.shape = "RECTANGLE"
    st.data.size, st.data.size_y = 9.0, 0.5
    st.data.energy = e
    st.location = (0.5, y, 4.2)
    st.rotation_euler = (Vector((0.5, 0, 0.8)) - st.location).to_track_quat("-Z", "X").to_euler()
    sc.collection.objects.link(st)
cd = bpy.data.cameras.new("LD_cam")
cam = bpy.data.objects.new("LD_cam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
sc.render.engine = "CYCLES"
cy = sc.cycles
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.refresh_devices()
nv = [d for d in prefs.devices if d.type == "OPTIX"]
for d in prefs.devices:
    d.use = d in nv
cy.device = "GPU" if nv else "CPU"
print("DEVICE", cy.device, [d.name for d in nv], flush=True)
cy.samples = spp
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.denoising_use_gpu = True
cy.max_bounces = 12
cy.transmission_bounces = 12
cy.glossy_bounces = 6
cy.transparent_max_bounces = 24
cy.sample_clamp_indirect = 8.0
sc.render.resolution_x, sc.render.resolution_y = res
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Base Contrast"
sc.render.image_settings.file_format = "PNG"
colls = [c for c in bpy.data.collections if c.name.startswith("VH_") and (not keys or c.name[3:] in keys)]
log = open(os.path.join(OUT, "lookdev_log.txt"), "a")
DIRS = {"front34": Vector((1.0, 0.72, 0.0)), "rear34": Vector((-1.0, 0.72, 0)), "front": Vector((1, 0, 0)),
        "rear": Vector((-1, 0, 0)), "side": Vector((0, 1, 0)), "close": Vector((1.0, 0.55, 0))}
for k, c in enumerate(sorted(colls, key=lambda c: c.name)):
    key = c.name[3:]
    inst = bpy.data.objects.new("LD_" + key, None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = c
    col, met = LOOK.get(key, ((0.7, 0.7, 0.7), 0.0))
    inst["paint"] = col
    inst["metal"] = met
    inst["dirt"] = 0.3
    inst["paint_on"] = 1.0
    inst["plate_idx"] = float(k % 32)
    sc.collection.objects.link(inst)
    L, Wd, H = c.get("length", 4.5), c.get("width", 1.9), c.get("height", 1.5)
    tgt = Vector((0, 0, H * 0.42))
    d = DIRS[view].normalized()
    cd.lens = 55 if view != "close" else 85
    fov = 2 * math.atan(36 / 2 / cd.lens)
    span = max(L, Wd) * (1.2 if view != "close" else 0.5)
    dist = span / 2 / math.tan(fov / 2) * 1.05
    cam.location = tgt + d * dist + Vector((0, 0, 0.55 if L > 3 else 0.3))
    if view == "close":
        tgt = Vector((L * 0.36, Wd * 0.28, H * 0.42))
        cam.location = tgt + d * dist * 0.9 + Vector((0, 0, 0.2))
    cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.clip_start = 0.05
    sc.render.filepath = os.path.join(OUT, f"{tag}_{key}" + ("" if view == "front34" else "_" + view) + ".png")
    t0 = time.time()
    with bpy.context.temp_override(scene=sc):
        bpy.ops.render.render(write_still=True, scene=sc.name)
    msg = f"{time.strftime('%Y-%m-%d %H:%M')} {tag} {key} {view} {res[0]}x{res[1]} spp={spp} {time.time() - t0:.0f}s"
    print(msg, flush=True)
    log.write(msg + "\n")
    bpy.data.objects.remove(inst)
log.close()
print("done")
