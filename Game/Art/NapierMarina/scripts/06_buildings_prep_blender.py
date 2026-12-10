"""Element 6 prep (Blender, read-only): dump the 2D triangles of every drivable / walkable surface of elements 2 and 3.

    blender -b --factory-startup blend/03_roads.blend --python scripts/06_buildings_prep_blender.py

The .blend is opened read-only (never saved).  The bridge deck (element 2) comes through element 3's own library link.
Writes data/06_buildings/surfaces.npz: for each class (carriageway, footpath, median, kerb, minor, bridge) an (n, 3, 3)
float32 array of world-space triangles; data/06_buildings/surfaces_log.txt lists the objects per class.
"""
import os

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
D6 = os.path.join(ART, "data", "06_buildings")
os.makedirs(D6, exist_ok=True)

if "BR_Deck" not in bpy.data.collections:  # element 3 already links element 2's deck; load it only if missing
    with bpy.data.libraries.load(os.path.join(ART, "blend", "02_napier_bridge.blend"), link=True) as (src, dst):
        dst.collections = [c for c in src.collections if c in ("BR_Deck",)]
    for c in dst.collections:
        bpy.context.scene.collection.children.link(c)


def klass(o, coll):
    n = o.name
    if coll == "BR_Deck":
        return "bridge"
    if "minor" in n:
        return "minor"
    if coll == "RD_Footpaths":
        return "footpath"
    if coll == "RD_Medians":
        return "median"
    if coll == "RD_Kerbs":
        return "kerb"
    if coll in ("RD_Asphalt", "RD_Bridges"):
        return "carriageway"
    return None


out = {k: [] for k in ("carriageway", "footpath", "median", "kerb", "minor", "bridge")}
names = {k: [] for k in out}
dg = bpy.context.evaluated_depsgraph_get()
seen = set()
for c in bpy.data.collections:
    for o in c.all_objects:
        if o.type != "MESH" or o.name in seen:
            continue
        k = klass(o, c.name)
        if k is None:
            continue
        seen.add(o.name)
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        nv = len(me.vertices)
        co = np.empty(nv * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        mw = np.array(o.matrix_world, np.float64)
        co = (co @ mw[:3, :3].T + mw[:3, 3]).astype(np.float32)
        tri = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", tri)
        out[k].append(co[tri.reshape(-1, 3)])
        names[k].append(f"{o.name} ({len(me.loop_triangles)} tris)")
        ev.to_mesh_clear()
# instanced kerb modules: collection instances under RD_Kerbs are empties; their footprint is the kerb line, which the
# carriageway / footpath triangles already bracket, so they are not needed for the occupancy mask.
np.savez_compressed(os.path.join(D6, "surfaces.npz"),
                    **{k: (np.concatenate(v) if v else np.zeros((0, 3, 3), np.float32)) for k, v in out.items()})
with open(os.path.join(D6, "surfaces_log.txt"), "w") as f:
    for k, v in names.items():
        f.write(f"## {k}: {len(v)} objects\n")
        for n in v:
            f.write(n + "\n")
print("SURFACES", {k: sum(len(a) for a in v) for k, v in out.items()})
