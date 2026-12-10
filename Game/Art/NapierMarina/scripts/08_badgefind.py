"""Debug aid: list objects / materials with faces in the front and rear badge zones (and optional extra box) of library
vehicles.  blender -b --factory-startup blend/08_vehicles.blend --python scripts/08_badgefind.py -- key [key ...]"""
import sys
import bpy
keys = sys.argv[sys.argv.index("--") + 1:]
for key in keys:
    c = bpy.data.collections["VH_" + key]
    L = c["length"]
    zones = {"front": lambda p: p.x > L / 2 - 0.45 and abs(p.y) < 0.3 and 0.25 < p.z < 1.2,
             "rear": lambda p: p.x < -L / 2 + 0.4 and abs(p.y) < 0.45 and 0.3 < p.z < 1.4,
             "roof": lambda p: p.z > c["height"] - 0.35 and abs(p.x) < 1.5}
    print("#####", key, "L", L, "H", c["height"])
    for zn, f in zones.items():
        agg = {}
        for o in c.objects:
            me = o.data
            for poly in me.polygons:
                if f(poly.center):
                    m = me.materials[poly.material_index].name if me.materials and me.materials[poly.material_index] else None
                    k = (o.name, m)
                    a = agg.setdefault(k, [0, [9, 9, 9], [-9, -9, -9]])
                    a[0] += 1
                    for i in range(3):
                        a[1][i] = min(a[1][i], poly.center[i]); a[2][i] = max(a[2][i], poly.center[i])
        for (on, m), (n, lo, hi) in sorted(agg.items(), key=lambda kv: -kv[1][0])[:25]:
            print(f"  {zn:5} {on[:30]:30} {str(m)[:32]:32} n={n:6} lo={[round(v, 2) for v in lo]} hi={[round(v, 2) for v in hi]}")
