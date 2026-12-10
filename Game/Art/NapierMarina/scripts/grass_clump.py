"""Step 4 grass: build the grass clump meshes (designed, no external asset) -> export/_shared/grass/SM_NM_GrassClump_<k>.fbx and the blade
gradient texture export/_shared/textures/T_NM_GrassBlade.png (dark base -> sun-bleached tip, alpha 1). Placed by Game/Scripts/nm_grass.py.

Run: Tools/blender/blender-5.3.0-windows-x64/blender.exe --background --factory-startup --python grass_clump.py
Each clump: ~26 tapered, curved blades (3 segments, 5 triangles) in a 0.55 m patch, 0.10-0.34 m tall, pivot at the base centre.
UV: U across the blade, V 0 at the base -> 1 at the tip (the texture is a vertical gradient). One material slot (two-sided master in Unreal).
"""
import math
import os
import random

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "export", "_shared"))
SEED = 20261209
VARIANTS = 3
BLADES = 26

bpy.ops.wm.read_factory_settings(use_empty=True)
os.makedirs(os.path.join(OUT, "grass"), exist_ok=True)
os.makedirs(os.path.join(OUT, "textures"), exist_ok=True)

# gradient: 8 x 64, row 0 = bottom (Blender image convention)
img = bpy.data.images.new("T_NM_GrassBlade", 8, 64, alpha=True)
px = []
for row in range(64):
    v = row / 63.0
    base, tip = (0.30, 0.38, 0.10), (0.72, 0.76, 0.34)            # sRGB: shaded olive base -> sunlit yellow-green tip (lawn bake colour)
    t = v ** 0.8
    c = [b + (e - b) * t for b, e in zip(base, tip)]
    px += (c + [1.0]) * 8
img.pixels = px
img.filepath_raw = os.path.join(OUT, "textures", "T_NM_GrassBlade.png")
img.file_format = "PNG"
img.save()

mat = bpy.data.materials.new("M_NM_GrassBlade")
for k in range(VARIANTS):
    rnd = random.Random(SEED + k)
    verts, faces, uvs = [], [], []
    for b in range(BLADES):
        r = 0.27 * math.sqrt(rnd.random())
        a = rnd.uniform(0, 2 * math.pi)
        x0, y0 = r * math.cos(a), r * math.sin(a)
        h = rnd.uniform(0.10, 0.34) * (1.0 - 0.35 * r / 0.27)      # taller in the middle of the clump
        w = rnd.uniform(0.008, 0.014)
        face_dir = rnd.uniform(0, 2 * math.pi)                      # blade plane orientation
        lean_dir = a + rnd.uniform(-0.6, 0.6)                       # lean outwards
        lean = rnd.uniform(0.15, 0.55) * h
        fx, fy = math.cos(face_dir), math.sin(face_dir)
        lx, ly = math.cos(lean_dir), math.sin(lean_dir)
        i0 = len(verts)
        for s, (v, wf) in enumerate(((0.0, 1.0), (0.4, 0.85), (0.75, 0.55))):
            off = lean * v * v                                      # curved: lean grows with height squared
            cx, cy, cz = x0 + lx * off, y0 + ly * off, h * v
            verts += [(cx - fx * w * wf, cy - fy * w * wf, cz), (cx + fx * w * wf, cy + fy * w * wf, cz)]
            uvs += [(0.0, v), (1.0, v)]
        verts.append((x0 + lx * lean, y0 + ly * lean, h))
        uvs.append((0.5, 1.0))
        faces += [(i0, i0 + 1, i0 + 3, i0 + 2), (i0 + 2, i0 + 3, i0 + 5, i0 + 4), (i0 + 4, i0 + 5, i0 + 6)]
    me = bpy.data.meshes.new(f"SM_NM_GrassClump_{k}")
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    me.materials.append(mat)
    me.update()
    ob = bpy.data.objects.new(me.name, me)
    bpy.context.scene.collection.objects.link(ob)
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    path = os.path.join(OUT, "grass", me.name + ".fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, global_scale=1.0, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE",
                             add_leaf_bones=False, object_types={"MESH"}, bake_anim=False, use_mesh_modifiers=False)
    assert os.path.getsize(path) > 1000, path
    print(f"[grass_clump] {path}: {len(verts)} verts, {sum(len(f) - 2 for f in faces)} tris")
