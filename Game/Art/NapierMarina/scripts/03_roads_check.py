"""Element 3 checks on blend/03_roads.blend (headless):  blender -b blend/03_roads.blend --python 03_roads_check.py

- bridge seams: road surface of element 3 vs element 2 asphalt across both seams (just either side of bridge s = +/-86)
- road surface vs terrain: minimum clearance of every asphalt vertex above the element-1 ground (no z-fighting / burying)
Writes data/03_roads/check_report.json
"""
import json
import os

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
dg = bpy.context.evaluated_depsgraph_get()


def bvh(objs):
    V, F, off = [], [], 0
    for o in objs:
        me = o.data
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        mw = np.array(o.matrix_world if o.library is None else o.matrix_basis)
        co = co @ mw[:3, :3].T + mw[:3, 3]
        me.calc_loop_triangles()
        t = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", t)
        V.append(co)
        F.append(t.reshape(-1, 3) + off)
        off += len(co)
    return BVHTree.FromPolygons(np.concatenate(V).tolist(), np.concatenate(F).tolist()), np.concatenate(V)


mine = [o for o in bpy.data.objects if o.name.startswith("RD_asp_") or o.name.startswith("RD_minor_")]
bridge = [o for o in bpy.data.objects if o.name.startswith("BR_asphalt_")]
terr = [o for o in bpy.data.objects if o.name.startswith("T_ground_")]
B3, V3 = bvh(mine)
B2, _ = bvh(bridge)
BT, _ = bvh(terr)


def z(b, x, y):
    h = b.ray_cast(Vector((x, y, 100.0)), Vector((0, 0, -1)))
    return h[0].z if h[0] is not None else float("nan")


C0 = np.array([590.68673529, 704.84402941])
U = np.array([0.23121452, 0.97290279])
N = np.array([0.97290279, -0.23121452])
rep = {}
for sg, name in ((-1, "south"), (1, "north")):
    d = []
    for dk_tc, hw in ((7.4294, 4.875), (-7.4294, 5.25)):
        for t in np.linspace(dk_tc - hw + 0.05, dk_tc + hw - 0.05, 25):
            a = C0 + (sg * 85.98) * U + t * N          # bridge side
            b = C0 + (sg * 86.02) * U + t * N          # element 3 side
            d.append(z(B3, *b) - z(B2, *a))
    d = np.array(d)
    rep[f"seam_{name}_step_mm"] = [round(float(np.nanmin(d)) * 1000, 1), round(float(np.nanmax(d)) * 1000, 1)]
idx = np.random.default_rng(1).choice(len(V3), min(60000, len(V3)), replace=False)
cl = np.array([V3[i][2] - z(BT, V3[i][0], V3[i][1]) for i in idx])
cl = cl[~np.isnan(cl)]
rep["asphalt_above_ground_m"] = dict(min=round(float(cl.min()), 4), p01=round(float(np.percentile(cl, 1)), 4),
                                    median=round(float(np.median(cl)), 4))
rep["asphalt_vertices_below_ground_pct"] = round(float((cl < 0.0).mean() * 100), 3)
json.dump(rep, open(os.path.join(ART, "data", "03_roads", "check_report.json"), "w"), indent=1)
print(json.dumps(rep, indent=1))
