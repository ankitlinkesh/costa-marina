"""Landmark lawns vs terrain: for every local LANDMARKS mesh whose name or material says lawn, drop each vertex onto the (linked) E4R_Terrain
and report dz = lawn z - terrain z. Run: blender.exe -b --factory-startup blend/05_landmarks.blend --python scripts/slice_align_check.py"""
import json, os, sys
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ART = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
vl = bpy.context.view_layer
def unex(lc):
    lc.exclude = False
    for c in lc.children: unex(c)
unex(vl.layer_collection)
for c in bpy.data.collections: c.hide_viewport = False
for o in bpy.data.objects:
    try: o.hide_set(False)
    except Exception: pass
vl.update()
dg = bpy.context.evaluated_depsgraph_get()
V, F = [], []
for o in bpy.data.collections["E4R_Terrain"].all_objects:
    if o.type != "MESH": continue
    me = o.data
    M = np.array(o.matrix_world)
    co = np.array([v.co[:] for v in me.vertices]) @ M[:3, :3].T + M[:3, 3]
    base = len(V)
    V += co.tolist()
    F += [tuple(base + i for i in p.vertices) for p in me.polygons]
bvh = BVHTree.FromPolygons([tuple(v) for v in V], F)
rows = []
for o in bpy.data.collections["LANDMARKS"].all_objects:
    if o.type != "MESH" or o.library is not None or not len(o.data.polygons): continue
    if not ("lawn" in o.name.lower() or any(s.material and "lawn" in s.material.name.lower() for s in o.material_slots)): continue
    M = o.matrix_world
    dz = []
    for v in o.data.vertices:
        w = M @ v.co
        h = bvh.ray_cast(Vector((w.x, w.y, w.z + 30.0)), Vector((0, 0, -1)), 80.0)
        if h[0] is not None: dz.append(w.z - h[0].z)
    if dz:
        d = np.array(dz)
        rows.append({"object": o.name, "verts": len(d), "mean": round(float(d.mean()), 3), "min": round(float(d.min()), 3),
                     "max": round(float(d.max()), 3), "p95_abs": round(float(np.percentile(np.abs(d), 95)), 3)})
out = {"lawns": len(rows), "worst_mean_abs": max((abs(r["mean"]) for r in rows), default=None),
       "over_0.3_mean": [r for r in rows if abs(r["mean"]) > 0.3], "rows": rows}
json.dump(out, open(os.path.join(ART, "export", "align_check.json"), "w"), indent=1)
print("ALIGN lawns", len(rows), "mean-abs worst", out["worst_mean_abs"], "over 0.3 m (mean):", len(out["over_0.3_mean"]))
for r in rows: print("ALIGN", r)
