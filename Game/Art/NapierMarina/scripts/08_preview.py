"""Quick candidate preview of a downloaded vehicle .blend as-is (before any adaptation): HDRI + grey floor, two 3/4 views
along the long axis.  blender -b --factory-startup <file.blend> --python scripts/08_preview.py -- <out_prefix> [samples]
GPU OptiX (allowed for element-8 renders).
"""
import math
import os
import sys

import bpy
from mathutils import Vector

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]
spp = int(argv[1]) if len(argv) > 1 else 48
sc = bpy.context.scene
dg = bpy.context.evaluated_depsgraph_get()
lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
for o in sc.objects:
    if o.type == "MESH" and not o.hide_render and o.visible_get():
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            lo = Vector([min(lo[i], w[i]) for i in range(3)])
            hi = Vector([max(hi[i], w[i]) for i in range(3)])
    if o.type in ("LIGHT", "CAMERA"):
        o.hide_render = True
ctr = (lo + hi) / 2
size = hi - lo
print("BBOX", tuple(lo), tuple(hi))
# floor
bpy.ops.mesh.primitive_plane_add(size=60, location=(ctr.x, ctr.y, lo.z))
fl = bpy.context.object
m = bpy.data.materials.new("PV_floor")
m.use_nodes = True
m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.18, 0.18, 1)
m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
fl.data.materials.append(m)
# world: Poly Haven HDRI (CC0) from textures/hdri
w = bpy.data.worlds.new("PV_world")
w.use_nodes = True
nt = w.node_tree
env = nt.nodes.new("ShaderNodeTexEnvironment")
import glob
env.image = bpy.data.images.load(glob.glob(os.path.join(ART, "textures", "hdri", "*.hdr"))[0])
nt.links.new(env.outputs[0], nt.nodes["Background"].inputs[0])
nt.nodes["Background"].inputs[1].default_value = 1.0
sc.world = w
sun = bpy.data.objects.new("PV_sun", bpy.data.lights.new("PV_sun", "SUN"))
sun.data.energy = 4.0
sun.data.angle = math.radians(1.5)
sun.rotation_euler = (math.radians(50), 0, math.radians(35))
sc.collection.objects.link(sun)
long_axis = 0 if size.x > size.y else 1
L = max(size.x, size.y)
cd = bpy.data.cameras.new("PV_cam")
cd.lens = 50
cam = bpy.data.objects.new("PV_cam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
sc.render.engine = "CYCLES"
cy = sc.cycles
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.refresh_devices()
for d in prefs.devices:
    d.use = d.type == "OPTIX"
cy.device = "GPU"
cy.samples = spp
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
sc.render.resolution_x, sc.render.resolution_y = 960, 540
sc.view_settings.view_transform = "AgX"
sc.view_settings.exposure = -0.3
for k, sgn in (("A", 1), ("B", -1)):
    d = Vector((0, 0, 0))
    d[long_axis] = sgn * 0.8
    d[1 - long_axis] = 0.6
    d = d.normalized()
    dist = L * 1.55
    cam.location = ctr + d * dist + Vector((0, 0, size.z * 0.5))
    cam.rotation_euler = (ctr + Vector((0, 0, -size.z * 0.1)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = f"{out}_{k}.png"
    bpy.ops.render.render(write_still=True)
print("done")
