"""Inspect a downloaded vehicle .blend (read-only): objects, hierarchy, sizes, materials, images, tris.
    blender -b --factory-startup <file.blend> --python scripts/08_inspect.py -- <out.txt>
"""
import sys
import bpy
from mathutils import Vector

out = open(sys.argv[sys.argv.index("--") + 1], "w", encoding="utf-8")
P = lambda *a: out.write(" ".join(str(x) for x in a) + "\n")  # noqa
dg = bpy.context.evaluated_depsgraph_get()
P("FILE", bpy.data.filepath)
P("scenes", [s.name for s in bpy.data.scenes], "collections", [(c.name, len(c.objects)) for c in bpy.data.collections])
lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
tris_total = 0
for o in bpy.data.objects:
    line = [o.type, repr(o.name), "parent=" + (o.parent.name if o.parent else "-"), "ptype=" + o.parent_type,
            "users_scene=" + str(len(o.users_scene)), "hide_r=" + str(o.hide_render),
            "loc=" + str(tuple(round(v, 3) for v in o.matrix_world.translation)),
            "scale=" + str(tuple(round(v, 3) for v in o.matrix_world.to_scale()))]
    if o.type == "MESH" and o.users_scene and not o.hide_render:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        nt = len(me.loop_triangles)
        tris_total += nt
        cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
        a = Vector([min(c[i] for c in cs) for i in range(3)])
        b = Vector([max(c[i] for c in cs) for i in range(3)])
        lo = Vector([min(lo[i], a[i]) for i in range(3)])
        hi = Vector([max(hi[i], b[i]) for i in range(3)])
        line += ["tris=%d" % nt, "bb=" + str(tuple(round(v, 2) for v in a)) + ".." + str(tuple(round(v, 2) for v in b)),
                 "mats=" + str([s.material.name if s.material else None for s in o.material_slots]),
                 "mods=" + str([(m.type, m.name) for m in o.modifiers])]
        ev.to_mesh_clear()
    P(*line)
P("TOTAL tris (visible meshes)", tris_total, "bbox", tuple(round(v, 3) for v in lo), tuple(round(v, 3) for v in hi),
  "size", tuple(round(hi[i] - lo[i], 3) for i in range(3)))
for m in bpy.data.materials:
    if not m.users:
        continue
    nodes = [n.type + (":" + n.node_tree.name if n.type == "GROUP" and n.node_tree else "") for n in m.node_tree.nodes] if m.use_nodes and m.node_tree else []
    imgs = [n.image.name for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image] if m.node_tree else []
    P("MAT", repr(m.name), "users", m.users, "nodes", sorted(set(nodes)), "imgs", imgs)
for im in bpy.data.images:
    P("IMG", repr(im.name), im.size[0], im.size[1], "packed" if im.packed_file else "ext", repr(im.filepath), im.source)
out.close()
