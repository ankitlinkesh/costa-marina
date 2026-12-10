"""Build the 20 designed trees in Blender, write one OBJ per species and a contact-sheet preview.

blender -b --factory-startup --python make_trees.py -- <out_dir> [<preview.png>]
OBJ files: <out_dir>/tree_00.obj ... tree_19.obj  (centimetres, Z up), plus trees.json (name, height, collision radius).
"""
import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tree_lib  # noqa: E402
import trees  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
out_dir = args[0]
preview = args[1] if len(args) > 1 else None
os.makedirs(out_dir, exist_ok=True)

meta = []
built = []
for i, P in enumerate(trees.SPECIES):
    mesh, centre = trees.build(i)
    path = os.path.join(out_dir, "tree_%02d.obj" % i)
    tree_lib.write_obj(mesh, path)
    mn, mx = mesh.bounds()
    meta.append({"index": i, "engine_species": 14 + i, "name": P["name"], "height_cm": round(mx[2] * 100), "reach_cm": round(max(abs(mn[0]), abs(mx[0]), abs(mn[1]), abs(mx[1])) * 100),
                 "collision_radius_cm": P.get("collide", 0), "triangles": mesh.count()})
    built.append(mesh)
    print("TREE_OK %02d %-14s tris=%5d height=%.1fm reach=%.1fm" % (i, P["name"], mesh.count(), mx[2], max(abs(mn[0]), abs(mx[0]), abs(mn[1]), abs(mx[1]))))
json.dump({"note": "Designed tree species (stylised), Tools/blender_scripts/trees", "trees": meta}, open(os.path.join(out_dir, "trees.json"), "w"), indent=1)

def render_group(indices, path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    mats = {}
    for slot, i in enumerate(indices):
        mesh = built[i]
        ox = slot * 26.0
        bm = bpy.data.meshes.new("t%d" % i)
        verts, faces, slots = [], [], []
        matnames = list(mesh.groups.keys())
        for mi, mat in enumerate(matnames):
            for p, n, uv in mesh.groups[mat]:
                base = len(verts)
                for k in range(3):
                    verts.append((p[k][0] + ox, p[k][1], p[k][2]))
                faces.append((base, base + 1, base + 2))
                slots.append(mi)
        bm.from_pydata(verts, [], faces)
        for mat in matnames:
            if mat not in mats:
                hexs = mat.split("_")[1]
                m = bpy.data.materials.new(mat)
                m.diffuse_color = (int(hexs[0:2], 16) / 255, int(hexs[2:4], 16) / 255, int(hexs[4:6], 16) / 255, 1.0)
                mats[mat] = m
            bm.materials.append(mats[mat])
        for poly, s2 in zip(bm.polygons, slots):
            poly.material_index = s2
        bm.update()
        scene.collection.objects.link(bpy.data.objects.new("t%d" % i, bm))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 140.0
    cam.location = (52.0, -80.0, 8.0)
    cam.rotation_euler = (1.5708, 0, 0)
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x, scene.render.resolution_y = 2000, 560
    scene.render.filepath = path
    scene.world = bpy.data.worlds.new("w")
    bpy.ops.render.render(write_still=True)


if preview:
    stem = os.path.splitext(preview)[0]
    for g in range(4):
        render_group(list(range(g * 5, g * 5 + 5)), "%s_%d.png" % (stem, g))
    print("PREVIEW_OK", stem)
