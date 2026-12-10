"""Dump objects of one library vehicle (name, materials, bbox) - debugging aid.
    blender -b blend/08_vehicles.blend --python scripts/08_dump.py -- <key>"""
import sys
import bpy
key = sys.argv[sys.argv.index("--") + 1]
for o in sorted(bpy.data.collections["VH_" + key].objects, key=lambda o: o.name):
    vs = [v.co for v in o.data.vertices] or [(0, 0, 0)]
    lo = [round(min(v[i] for v in vs), 2) for i in range(3)]
    hi = [round(max(v[i] for v in vs), 2) for i in range(3)]
    print("OBJ", o.name, len(o.data.polygons), [m.name if m else None for m in o.data.materials], lo, hi)
