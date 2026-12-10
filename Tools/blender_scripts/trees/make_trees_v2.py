"""Build the second-generation trees (trees_v2.py): 14 species x 12 variants, OBJ files plus preview sheets.

python make_trees_v2.py <out_dir> [<preview_dir>] [family ...]
  <out_dir>/treev_00.obj .. treev_167.obj (engine species 52 + index), treesv.json (name, size, collision radius)
  <preview_dir>/preview_<family>.png      side views of the 12 variants (flat shaded cards, for checking shapes)
For previews with the leaf cards cut as in the game (alpha masks), use preview_trees.py.
Plain Python 3 (the projecta-geo environment has matplotlib for the previews); no Blender needed.
"""
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tree_lib  # noqa: E402
import trees_v2 as T  # noqa: E402


def preview(meshes, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    light = tree_lib.norm((0.45, -0.55, 0.7))
    fig, ax = plt.subplots(figsize=(24, 7), dpi=90)
    ax.set_facecolor("#cfd8dc")
    polys, cols, depth = [], [], []
    x_off = 0.0
    for mesh, P in meshes:
        mn, mx = mesh.bounds()
        w = max(mx[0] - mn[0], 4.0)
        ox = x_off - mn[0]
        for mat, tris in mesh.groups.items():
            hexs = mat.split("_")[-1]
            base = tuple(int(hexs[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
            shrink = 0.62 if mat.startswith(("leaf", "bloom")) else 1.0
            for p, n, _ in tris:
                c = [sum(v[k] for v in p) / 3 for k in range(3)]
                q = [[c[0] + (v[0] - c[0]) * shrink + ox, c[2] + (v[2] - c[2]) * shrink] for v in p]
                nn = tree_lib.norm(tuple(sum(v[k] for v in n) for k in range(3)))
                lam = 0.45 + 0.55 * abs(tree_lib.dot(nn, light))
                polys.append(q)
                cols.append(tuple(min(1.0, x * lam * 1.15) for x in base))
                depth.append(-c[1])
        x_off += w + 2.0
    order = sorted(range(len(polys)), key=lambda i: depth[i])
    ax.add_collection(PolyCollection([polys[i] for i in order], facecolors=[cols[i] for i in order], edgecolors="none"))
    ax.set_xlim(-1, x_off)
    ax.set_ylim(-0.5, max(max(q[1] for q in p) for p in polys) + 0.5)
    ax.set_aspect("equal")
    ax.set_title(title)
    ax.axis("off")
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def main():
    args = sys.argv[1:]
    out_dir = args[0]
    prev_dir = args[1] if len(args) > 1 else None
    only = set(args[2:])
    os.makedirs(out_dir, exist_ok=True)
    meta_path = os.path.join(out_dir, "treesv.json")
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {"trees": []}
    by_index = {t["index"]: t for t in meta["trees"]}
    for f, fam in enumerate(T.FAMILIES):
        if only and fam not in only:
            continue
        built = []
        t0 = time.time()
        for v in range(T.VARIANTS):
            idx = f * T.VARIANTS + v
            mesh, P = T.build(fam, v)
            tree_lib.write_obj(mesh, os.path.join(out_dir, "treev_%02d.obj" % idx))
            mn, mx = mesh.bounds()
            reach = max(abs(mn[0]), abs(mx[0]), abs(mn[1]), abs(mx[1]))
            by_index[idx] = {"index": idx, "engine_species": 52 + idx, "family": fam, "variant": v, "height_cm": round(mx[2] * 100),
                             "reach_cm": round(reach * 100), "collision_radius_cm": T.COLLIDE_CM[fam], "triangles": mesh.count()}
            built.append((mesh, P))
            print("TREE_OK %02d %-9s v%02d tris=%6d height=%5.1fm reach=%4.1fm" % (idx, fam, v, mesh.count(), mx[2], reach), flush=True)
        print("   %s: %.1fs" % (fam, time.time() - t0), flush=True)
        if prev_dir:
            os.makedirs(prev_dir, exist_ok=True)
            preview(built, os.path.join(prev_dir, "preview_%s.png" % fam), "%s: 12 variants (side view, flat shaded)" % fam)
    meta = {"note": "Project A designed trees v2 (Tools/blender_scripts/trees/trees_v2.py): engine species 52 + index",
            "families": T.FAMILIES, "trees": [by_index[k] for k in sorted(by_index)]}
    json.dump(meta, open(meta_path, "w"), indent=1)


if __name__ == "__main__":
    main()
