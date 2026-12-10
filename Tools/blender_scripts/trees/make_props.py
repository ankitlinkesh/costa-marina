"""Build the street props (vehicles, utility poles, bus shelter, hoarding) in Blender and write prop_NN.obj + props.json.

blender -b --factory-startup --python make_props.py -- <out_dir> [<preview.png>]
"""
import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import props  # noqa: E402
import tree_lib  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
out_dir = args[0]
preview = args[1] if len(args) > 1 else None
os.makedirs(out_dir, exist_ok=True)
meta, built = [], []
for i, (name, fn) in enumerate(props.PROPS):
    mesh, length = fn()
    tree_lib.write_obj(mesh, os.path.join(out_dir, "prop_%02d.obj" % i))
    mn, mx = mesh.bounds()
    meta.append({"index": i, "engine_species": 34 + i, "name": name, "length_cm": round(length * 100), "height_cm": round(mx[2] * 100), "triangles": mesh.count()})
    built.append(mesh)
    print("PROP_OK %02d %-24s tris=%5d size=%.1f x %.1f x %.1f m" % (i, name, mesh.count(), mx[0] - mn[0], mx[1] - mn[1], mx[2]))
json.dump({"note": "Designed street props (stylised), Tools/blender_scripts/trees/props.py", "props": meta}, open(os.path.join(out_dir, "props.json"), "w"), indent=1)

if preview:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    mats = {}
    xo = 0.0
    for i, mesh in enumerate(built):
        mn, mx = mesh.bounds()
        w = max(mx[0] - mn[0], 3.0) + 1.5
        bm = bpy.data.meshes.new("p%d" % i)
        verts, faces, slots = [], [], []
        names = list(mesh.groups.keys())
        for mi, mat in enumerate(names):
            for p, n, uv in mesh.groups[mat]:
                base = len(verts)
                for k in range(3):
                    verts.append((p[k][0] - mn[0] + xo, p[k][1], p[k][2]))
                faces.append((base, base + 1, base + 2))
                slots.append(mi)
        bm.from_pydata(verts, [], faces)
        for mat in names:
            if mat not in mats:
                hexs = mat.split("_")[1]
                m = bpy.data.materials.new(mat)
                m.diffuse_color = (int(hexs[0:2], 16) / 255, int(hexs[2:4], 16) / 255, int(hexs[4:6], 16) / 255, 1.0)
                mats[mat] = m
            bm.materials.append(mats[mat])
        for poly, s2 in zip(bm.polygons, slots):
            poly.material_index = s2
        bm.update()
        scene.collection.objects.link(bpy.data.objects.new("p%d" % i, bm))
        xo += w
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = xo * 0.9
    cam.location = (xo / 2, -60.0, 4.5)
    cam.rotation_euler = (1.5708, 0, 0)
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x, scene.render.resolution_y = 2400, 600
    scene.render.filepath = preview
    scene.world = bpy.data.worlds.new("w")
    bpy.ops.render.render(write_still=True)
    print("PREVIEW_OK")
