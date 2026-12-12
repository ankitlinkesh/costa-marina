"""Condensed Tamil Nadu -> FBX tiles for Unreal (run tn_terrain.py first).  CPU only, saves no blend file.

    blender -b --factory-startup --python-exit-code 3 --python tn_export.py -- <output folder>

Ground: 8 m cells, split into 2 m cells along roads and wherever the 8 m surface would be more than 0.5 m off.  The borders of split cells
follow their coarse neighbours and normals come from the full grid, so there are no cracks or shading seams, also between tiles.
Mesh names matter: ProjectACar.cpp treats SM_Roads_* and SM_Structures_* as paved, everything else as off-road.
Vertex colours hold the square root of the linear colour (8 bits are too coarse for dark greens); M_TN_Colour squares them.
"""
import json
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "Data", "Generated", "condensed_tn"))
OUT = sys.argv[sys.argv.index("--") + 1]
os.makedirs(OUT, exist_ok=True)
TILE, K = 1000, 4                                    # metres; fine cells per coarse cell side
Z = np.load(os.path.join(GEN, "height.npy")).astype(np.float64)
COV = np.load(os.path.join(GEN, "landcover.npy"))
D = json.load(open(os.path.join(GEN, "roads.json")))
STEP, SIZE, COVER = D["step_m"], D["size_m"], D["cover"]
PAL = np.array([[.30, .27, .12], [.35, .30, .18], [.55, .45, .28], [.055, .085, .025], [.17, .15, .125], [.085, .17, .03], [.16, .24, .05],
                [.42, .12, .045], [.05, .10, .04], [.26, .24, .22], [.12, .11, .08]])      # same order as COVER
assert len(PAL) == len(COVER)
COL = dict(asphalt=(.045, .045, .047), dirt=(.26, .15, .075), white=(.7, .7, .68), yellow=(.75, .42, .05), steel=(.45, .47, .49), concrete=(.36, .34, .31))
N = Z.shape[0]
pieces = {}                                          # (kind, tile x, tile y) -> list of (vertices, quads, colours)


def frame(p):
    t = np.gradient(p[:, :2], axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    return np.c_[-t[:, 1], t[:, 0]]


def add(kind, v, f, colour):
    """put every quad in the tile that holds its centre"""
    if not len(f):
        return
    t = np.clip(v[f].mean(1)[:, :2] // TILE, 0, SIZE // TILE - 1).astype(int)
    for k in np.unique(t, axis=0):
        q = f[(t == k).all(1)]
        used, inv = np.unique(q, return_inverse=True)
        pieces.setdefault((kind, *map(int, k)), []).append((v[used], inv.reshape(-1, 4), np.tile(colour, (len(used), 1))))


def ribbon(p, n, a, za, b, zb, keep=None):
    """surface between offset a (height za above the road) and offset b; positive = left; faces up when a < b"""
    v = np.empty((len(p) * 2, 3))
    v[0::2], v[1::2] = np.c_[p[:, :2] + n * a, p[:, 2] + za], np.c_[p[:, :2] + n * b, p[:, 2] + zb]
    i = np.arange(len(p) - 1) if keep is None else np.flatnonzero(keep[:-1] & keep[1:])
    return v, np.c_[i * 2, i * 2 + 2, i * 2 + 3, i * 2 + 1]


def posts(centre, half, z0, z1):
    c = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * half
    v = np.stack([np.c_[centre + d, z] for z in (z0, z1) for d in c], 1).reshape(-1, 3)
    F = np.array([[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7]])
    return v, (np.arange(len(centre))[:, None, None] * 8 + F).reshape(-1, 4)


# ---------------------------------------------------------------- ground stays under every carriageway
near = np.zeros((N // K, N // K), bool)
for k, r in enumerate(D["roads"]):
    r["p"], r["bridge"] = np.array(r["p"]), np.array(r["bridge"], bool)
    p = r["p"]
    r["own"] = np.ones(len(p), bool)                 # False where an earlier road's carriageway carries this one: a second surface there is a step
    along = np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
    for q in D["roads"][:k]:
        near_q = [((q["p"][:, :2] - a) ** 2).sum(1) for a in p[:, :2]]
        j = np.array([int(a.argmin()) for a in near_q])
        d = np.sqrt([a.min() for a in near_q])
        for run in np.split(np.arange(len(p)), np.flatnonzero(np.diff(d < 6)) + 1):
            if d[run[0]] < 6:                        # a junction: level with the earlier road at its edge, own height again 30 m further
                w = np.clip((q["half_width"] + 34 - d) / 30, 0, 1) * (abs(along - along[run[d[run].argmin()]]) < 90)
                w = w * w * (3 - 2 * w)
                p[:, 2] += (q["p"][j, 2] - p[:, 2]) * w
                r["own"] &= ~((d < q["half_width"] - .3) & (w > 0))
    p, h = r["p"], r["half_width"]
    n = frame(p)
    for o in np.arange(-h - 20, h + 21, 4):
        j, i = ((p[:, :2] + n * o) / (STEP * K)).astype(int).clip(0, N // K - 1).T
        near[i, j] = True
    u = np.linspace(0, len(p) - 1, len(p) * 4)
    q, m = np.stack([np.interp(u, np.arange(len(p)), p[:, k]) for k in range(3)], 1), n[np.round(u).astype(int)]
    land = ~r["bridge"][np.round(u).astype(int)]
    for o in np.linspace(-h - 2.2, h + 2.2, 18):
        j, i = np.round((q[land, :2] + m[land] * o) / STEP).astype(int).clip(0, N - 1).T
        np.minimum.at(Z, (i, j), q[land, 2] - 0.12)

# ---------------------------------------------------------------- roads
for r in D["roads"]:
    p, h, kind, bridge, own = r["p"], r["half_width"], r["kind"], r["bridge"], r["own"]
    n, s = frame(p), np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
    trail = kind == "trail"
    body, colour = ("Trail", COL["dirt"]) if trail else ("Roads", COL["asphalt"])
    add(body, *ribbon(p, n, -h, .10, h, .10, own), colour)
    for e in (-1, 1):                                # shoulder down to the ground
        a = ((h, .10), (h + 1.2, -.45)) if e > 0 else ((-h - 1.2, -.45), (-h, .10))
        add(body, *ribbon(p, n, *a[0], *a[1], ~bridge & own), COL["dirt"])
    if trail:
        continue
    for e in (-1, 1):
        add("Marks", *ribbon(p, n, e * (h - .35) - .06, .125, e * (h - .35) + .06, .125, own), COL["white"])
    add("Marks", *ribbon(p, n, -.06, .125, .06, .125, own & ((s % 9) < 5)), COL["yellow" if kind in ("ghat", "hill") else "white"])
    for e in (-1, 1):                                # crash barrier where the ground falls away, and along bridges
        o = (p[:, :2] + n * e * (h + 5)) / STEP
        g = Z[np.round(o[:, 1]).astype(int).clip(0, N - 1), np.round(o[:, 0]).astype(int).clip(0, N - 1)]
        fall = np.convolve((p[:, 2] - g > 1.2) | bridge, np.ones(9), "same") > 4
        for q in D["roads"]:                         # leave junctions open
            if q is not r:
                for c in q["p"][:: 4, :2]:
                    if (abs(p[:, 0] - c[0]) < 14).any():
                        fall &= np.hypot(*(p[:, :2] - c).T) > 14
        side = p.copy()
        side[:, :2] += n * e * (h + .55)
        v = np.empty((len(p) * 2, 3))
        v[0::2], v[1::2] = side + (0, 0, .45), side + (0, 0, .76)
        i = np.flatnonzero(fall[:-1] & fall[1:])
        add("Barrier", v, np.c_[i * 2, i * 2 + 2, i * 2 + 3, i * 2 + 1], COL["steel"])
        i = np.searchsorted(s, np.arange(0, s[-1], 4.0)).clip(0, len(p) - 1)
        i = i[fall[i]]
        add("Barrier", *posts(p[i, :2] + n[i] * e * (h + .65), .06, p[i, 2] - .6, p[i, 2] + .8), COL["steel"])
    if bridge.any():
        w = h + .8
        add("Structures", *ribbon(p, n, -w, .07, w, .07, bridge), COL["concrete"])
        add("Structures", *ribbon(p, n, w, -1.3, -w, -1.3, bridge), COL["concrete"])
        for e in (-1, 1):
            add("Structures", *ribbon(p, n, e * w, -1.3, e * w, .35, bridge), COL["concrete"])
            i = np.flatnonzero(bridge)[::10]
            add("Structures", *posts(p[i, :2] + n[i] * e * h * .55, .7, np.full(len(i), -12.0), p[i, 2] - 1.3), COL["concrete"])
rv = D["river"]
p = np.c_[np.array(rv["p"]), np.array(rv["level"]) - .3]
hw = np.array(rv["half_width"])[:, None] + 3
n = frame(p)
add("Water", *ribbon(p, n * hw, -1, 0, 1, 0), (0, 0, 0))

# ---------------------------------------------------------------- ground
M = N // K
c = Z[::K, ::K]
t = np.arange(K + 1) / K
err = np.zeros((M, M))
for a in range(K + 1):
    for b in range(K + 1):
        plane = (c[:-1, :-1] * (1 - t[b]) + c[:-1, 1:] * t[b]) * (1 - t[a]) + (c[1:, :-1] * (1 - t[b]) + c[1:, 1:] * t[b]) * t[a]
        err = np.maximum(err, np.abs(plane - Z[a:N - K + a:K, b:N - K + b:K]))
fine = near | (err > 0.5)
Zs = Z.copy()                                        # surface actually built
both = np.ones((M + 1, M), bool)
both[1:-1] = fine[1:] & fine[:-1]
for b in range(1, K):                                # horizontal cell borders, then vertical ones
    Zs[::K, b::K] = np.where(both, Z[::K, b::K], c[:, :-1] * (1 - t[b]) + c[:, 1:] * t[b])
both = np.ones((M, M + 1), bool)
both[:, 1:-1] = fine[:, 1:] & fine[:, :-1]
for a in range(1, K):
    Zs[a::K, ::K] = np.where(both, Z[a::K, ::K], c[:-1] * (1 - t[a]) + c[1:] * t[a])
gy, gx = np.gradient(Z, STEP)
pad = np.pad(PAL[COV].astype(np.float32), ((2, 2), (2, 2), (0, 0)), "edge")
rgb = sum(pad[2 + a:N + 2 + a, 2 + b:N + 2 + b] for a in (-2, 0, 2) for b in (-2, 0, 2)) / 9      # soft borders between covers
del pad
per = TILE // (STEP * K)
for ty in range(SIZE // TILE):
    for tx in range(SIZE // TILE):
        f = fine[ty * per:(ty + 1) * per, tx * per:(tx + 1) * per]
        if Z[ty * per * K:(ty + 1) * per * K + 1, tx * per * K:(tx + 1) * per * K + 1].max() < -8:
            continue                                 # open sea
        i, j = np.nonzero(~f)
        i, j = (i + ty * per) * K, (j + tx * per) * K
        at = lambda a, b: a * N + b
        quads = [np.c_[at(i, j), at(i, j + K), at(i + K, j + K), at(i + K, j)]]
        i, j = np.nonzero(f)
        i, j = (i + ty * per) * K, (j + tx * per) * K
        for a in range(K):
            for b in range(K):
                quads.append(np.c_[at(i + a, j + b), at(i + a, j + b + 1), at(i + a + 1, j + b + 1), at(i + a + 1, j + b)])
        used, inv = np.unique(np.vstack(quads), return_inverse=True)
        i, j = used // N, used % N
        nrm = np.c_[-gx[i, j], -gy[i, j], np.ones(len(i))]
        pieces[("Terrain", tx, ty)] = [(np.c_[j * STEP, i * STEP, Zs[i, j]].astype(float), inv.reshape(-1, 4), rgb[i, j], nrm / np.linalg.norm(nrm, axis=1)[:, None])]

# ---------------------------------------------------------------- check: no ground above the carriageway
worst = -1
for r in D["roads"]:
    p, n = r["p"], frame(r["p"])
    for o in np.linspace(-r["half_width"], r["half_width"], 7):
        x, y = ((p[:, :2] + n * o) / STEP).clip(0, N - 1.001).T
        i, j, a, b = y.astype(int), x.astype(int), y % 1, x % 1
        g = (Zs[i, j] * (1 - b) + Zs[i, j + 1] * b) * (1 - a) + (Zs[i + 1, j] * (1 - b) + Zs[i + 1, j + 1] * b) * a
        over = np.where(r["bridge"], -1, g - p[:, 2] - .10)
        if over.max() > 0:
            print("ground above road:", r["name"], "%d points, worst %.2f m at" % ((over > 0).sum(), over.max()), p[over.argmax()].round(), "offset", o)
        worst = max(worst, float(over.max()))

# ---------------------------------------------------------------- FBX
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
man, sc = [], bpy.context.scene
for (kind, tx, ty), parts in sorted(pieces.items()):
    v, f, col, k = [], [], [], 0
    for q in parts:
        v.append(q[0]); f.append(q[1] + k); col.append(q[2]); k += len(q[0])
    v, f, col = np.vstack(v), np.vstack(f), np.vstack(col)
    centre = np.array([(tx + .5) * TILE, (ty + .5) * TILE, 0.0])
    name = f"SM_{kind}_{tx:02d}_{ty:02d}"
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", (v - centre).astype(np.float32).ravel())
    me.loops.add(f.size)
    me.loops.foreach_set("vertex_index", f.astype(np.int32).ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start", np.arange(len(f), dtype=np.int32) * 4)
    me.polygons.foreach_set("use_smooth", np.full(len(f), kind == "Terrain"))
    me.color_attributes.new("Col", "FLOAT_COLOR", "POINT").data.foreach_set("color", np.c_[np.sqrt(col), np.ones(len(col))].astype(np.float32).ravel())
    me.update(calc_edges=True)
    me.uv_layers.new(name="UV").data.foreach_set("uv", (v[f.ravel(), :2] / 4).astype(np.float32).ravel())
    if kind == "Terrain":
        me.normals_split_custom_set_from_vertices(parts[0][3].tolist())
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + ".fbx"), use_selection=True, global_scale=1.0, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE", add_leaf_bones=False,
                             colors_type="LINEAR", object_types={"MESH"}, bake_anim=False, use_mesh_modifiers=False)
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    man.append(dict(name=name, kind=kind, centre=centre.tolist(), tris=len(f) * 2))
ecr = next(r for r in D["roads"] if r["name"] == "East Coast Road")["p"]
i = int(np.argmin(abs(ecr[:, 1] - 10900)))
d = ecr[i + 3, :2] - ecr[i, :2]
left = np.array([-d[1], d[0]]) / np.linalg.norm(d)   # India drives on the left
json.dump(dict(pieces=man, spawn=dict(x=ecr[i, 0] + left[0] * 2.6, y=ecr[i, 1] + left[1] * 2.6, z=ecr[i, 2], heading_deg=float(np.degrees(np.arctan2(d[1], d[0]))))),
          open(os.path.join(OUT, "pieces.json"), "w"), indent=1)
sums = {}
for m in man:
    s = sums.setdefault(m["kind"], [0, 0])
    s[0] += 1; s[1] += m["tris"]
print("pieces {kind: [files, triangles]}", sums, "| fine cells %.0f%%" % (fine.mean() * 100))
assert worst < 0, "ground pokes through a road"
step = 0                                             # the edge a wheel meets when it crosses from an earlier road onto a joining one
for k, r in enumerate(D["roads"]):
    for i in np.flatnonzero(np.diff(r["own"].astype(int))):
        d = min((((q["p"][:, :2] - r["p"][i, :2]) ** 2).sum(1).min(), q["name"], q) for q in D["roads"][:k])[2]["p"]
        s = abs(r["p"][i, 2] - d[((d[:, :2] - r["p"][i, :2]) ** 2).sum(1).argmin(), 2])
        if s > .03:
            print("junction step %.3f m:" % s, r["name"], r["p"][i].round(1))
        step = max(step, s / (3 if r["kind"] == "trail" else 1))       # a dirt trail may have a 9 cm lip
assert step < .03, "step at a junction"
