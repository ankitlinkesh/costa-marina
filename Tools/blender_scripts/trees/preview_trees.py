"""Masked previews of the v2 trees (leaf cards and fronds cut as in the game).

python preview_trees.py <out_dir> [--legacy] [--module trees_v2] [--suffix _x] [family ...]
  sheet_<family>.png    the 12 variants side by side (orthographic side view)
  close_<family>.png    one tree's crown from 3 m (perspective, 70 deg), to judge leaf shapes up close
  far_<family>.png      variants 3-6 from 50 m (perspective), to judge silhouettes
--legacy renders with the old style-4 and frond masks (pair it with an old copy of the generator for before/after).
"""
import importlib
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import foliage_mask as FM  # noqa: E402
import preview_render as PR  # noqa: E402


def leaf_points(mesh):
    pts = [p[0] for mat, tris in mesh.groups.items() if mat.startswith(("leaf", "bloom", "frond")) for p, _, _ in tris]
    return np.asarray(pts) if pts else np.zeros((0, 3))


def sheet(T, fam, out, suffix):
    items, x = [], 0.0
    built = [T.build(fam, v)[0] for v in range(T.VARIANTS)]
    hmax = 0.0
    for v, m in enumerate(built):
        mn, mx = m.bounds()
        items.append((m, (x - mn[0], 0.0, 0.0), ((v * 0.618) % 1.0)))
        x += (mx[0] - mn[0]) + 1.5
        hmax = max(hmax, mx[2])
    W = 2600
    width = x
    H = int(W * (hmax + 1.0) / width) + 10
    img = PR.render(items, dict(kind="ortho", centre=(width / 2 - 0.75, (hmax + 1.0) / 2 - 0.3), width=width), (W, H))
    PR.save(img, os.path.join(out, "sheet_%s%s.png" % (fam, suffix)))
    return built


def close(T, fam, out, suffix, v=5, dist=3.0):
    m = T.build(fam, v)[0]
    lp = leaf_points(m)
    c = lp.mean(0)
    # the crown surface facing the camera (-y side), a bit below the crown centre: what a player standing near the tree sees
    zsel = lp[np.abs(lp[:, 2] - (c[2] - 0.15 * (lp[:, 2].max() - lp[:, 2].min()))) < 0.6]
    tgt = zsel[np.argmin(zsel[:, 1])] if len(zsel) else c
    eye = (tgt[0] + 0.4, tgt[1] - dist, tgt[2] - 1.2)
    img = PR.render([(m, (0, 0, 0), 0.4)], dict(kind="persp", eye=eye, target=tuple(tgt), fov=70), (1600, 1000), occlusion=True)
    PR.save(img, os.path.join(out, "close_%s%s.png" % (fam, suffix)))


def far(T, fam, out, suffix, dist=50.0):
    items, x = [], 0.0
    for k, v in enumerate((3, 4, 5, 6)):
        m = T.build(fam, v)[0]
        mn, mx = m.bounds()
        items.append((m, (x - mn[0], 0.0, 0.0), 0.2 + 0.2 * k))
        x += (mx[0] - mn[0]) + 3.0
    eye = (x / 2, -dist, 1.7)
    img = PR.render(items, dict(kind="persp", eye=eye, target=(x / 2, 0.0, 8.0), fov=40), (1400, 800))
    PR.save(img, os.path.join(out, "far_%s%s.png" % (fam, suffix)))


def main():
    a = sys.argv[1:]
    out = a.pop(0)
    mod, suffix = "trees_v2", ""
    if "--legacy" in a:
        a.remove("--legacy")
        FM.LEGACY = True
    if "--module" in a:
        i = a.index("--module")
        mod = a[i + 1]
        del a[i:i + 2]
    if "--suffix" in a:
        i = a.index("--suffix")
        suffix = a[i + 1]
        del a[i:i + 2]
    T = importlib.import_module(mod)
    os.makedirs(out, exist_ok=True)
    kinds = {"sheet", "close", "far"}
    for k in list(a):
        if k.startswith("only="):
            kinds = set(k[5:].split(","))
            a.remove(k)
    for fam in (a or T.FAMILIES):
        t0 = time.time()
        if "sheet" in kinds:
            sheet(T, fam, out, suffix)
        if "close" in kinds:
            close(T, fam, out, suffix)
        if "far" in kinds:
            far(T, fam, out, suffix)
        print("PREVIEW %s %.0fs" % (fam, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
