"""Condensed Tamil Nadu, stage 2: detail for the Kolli Hills, laid over the stage 1 world.

Run: python tn_kolli.py              (projecta-geo environment, after tn_terrain.py)
In:  Data/Generated/condensed_tn/
Out: Data/Generated/condensed_tn_kolli/  same files with the detail in them, plus paddy.npy
     (0 = no field, 1 bund, 2 flooded, 3 young, 4 full green, 5 ripe), farms.json and paddy_overview.png

So far: terraced paddy on the natural valley floors of the plateau (every field is level, stands on an earth step and has a low bund),
and in every valley a stream, a hamlet on firm ground beside the fields, and a path from the road past the houses into the fields.
"""
import json
import os
import shutil

import numpy as np
from scipy.ndimage import binary_erosion, binary_opening, distance_transform_edt, gaussian_filter, gaussian_filter1d, label
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

GEN = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "Data", "Generated"))
SRC, OUT = os.path.join(GEN, "condensed_tn"), os.path.join(GEN, "condensed_tn_kolli")
VALLEYS = {"Crest south": (650, 4790), "Crest middle": (687, 5975), "Crest north": (657, 7473), "Ridge": (889, 9010)}     # a point near each centre
RISE, BUND = 1.2, 0.3                                # metres: step between terraces, height of the bund
rng = np.random.default_rng(70)


def sm(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


Z = np.load(os.path.join(SRC, "height.npy"))
COV = np.load(os.path.join(SRC, "landcover.npy"))
D = json.load(open(os.path.join(SRC, "roads.json")))
STEP, N = D["step_m"], Z.shape[0]
old = Z.copy()

# ---------------------------------------------------------------- valley floors: gentle ground below its 300 m surroundings
k = 5
c = gaussian_filter(Z[::k, ::k], 2)
d = STEP * k
slope = np.hypot(*np.gradient(c, d))
floor = (Z[::k, ::k] > 250) & (slope < 0.20) & (c - gaussian_filter(Z[::k, ::k], 30) < -4)
lab, _ = label(gaussian_filter(floor.astype(float), 2) > 0.5)
cells = np.argwhere(lab > 0)
which = {n: lab[tuple(cells[np.hypot(*(cells[:, ::-1] * d - p).T).argmin()])] for n, p in VALLEYS.items()}

P = np.vstack([np.c_[np.array(r["p"])[:, :2], np.full(len(r["p"]), r["half_width"])] for r in D["roads"]])
roads = cKDTree(P[:, :2])
paddy = np.zeros((N, N), np.uint8)
report = {}


def cheapest(cost, height, climb, s, e, cell):
    """cheapest way over a grid from cell s to cell e: cost per metre, plus `climb` per metre gained"""
    h, w_ = cost.shape
    ids, I, J, V = np.arange(h * w_).reshape(h, w_), [], [], []
    for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1)):
        p = (slice(0, h - di), slice(max(0, -dj), w_ - max(0, dj)))
        q = (slice(di, h), slice(max(0, dj), w_ - max(0, -dj)))
        L, up = np.hypot(di, dj) * cell * (cost[p] + cost[q]) / 2, height[q] - height[p]
        I += [ids[p].ravel(), ids[q].ravel()]
        J += [ids[q].ravel(), ids[p].ravel()]
        V += [(L + climb * np.maximum(up, 0)).ravel(), (L + climb * np.maximum(-up, 0)).ravel()]
    g_ = coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), shape=(h * w_,) * 2).tocsr()
    a0, b0 = s[0] * w_ + s[1], e[0] * w_ + e[1]
    pre = dijkstra(g_, indices=a0, return_predecessors=True)[1]
    way = [b0]
    while way[-1] != a0:
        way.append(pre[way[-1]])
    way = np.array(way[::-1])
    return np.c_[way // w_, way % w_]


def line(rc, cell, smooth, ds):
    """grid cells -> smooth line of x, y points every ds metres"""
    q = rc[:, ::-1] * float(cell)
    s_ = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
    u_ = np.linspace(0, s_[-1], max(4, int(s_[-1] / ds)))
    q = np.c_[np.interp(u_, s_, q[:, 0]), np.interp(u_, s_, q[:, 1])]
    ends = q[[0, -1]].copy()
    q = gaussian_filter1d(q, smooth / ds, axis=0, mode="nearest")
    q[[0, -1]] = ends
    return q


def ground(q):
    return Z[(q[:, 1] / STEP).round().astype(int).clip(0, N - 1), (q[:, 0] / STEP).round().astype(int).clip(0, N - 1)]


def stream(i):
    """from the highest to the lowest point of the valley floor along its lowest ground, never across a road"""
    ii, jj = np.nonzero(lab == i)
    a, e = max(0, ii.min() - 3), max(0, jj.min() - 3)
    box = (slice(a, ii.max() + 4), slice(e, jj.max() + 4))
    m, h = lab[box] == i, c[box]
    y, x = np.mgrid[box] * float(d)
    road = roads.query(np.c_[x.ravel(), y.ravel()])[0].reshape(x.shape)
    part, _ = label(m & (road > 22))
    part = part == np.bincount(part[part > 0]).argmax()
    low = h - gaussian_filter(h, 5)
    cost = np.exp(np.clip(low * 0.8, -3, 4)) * np.where(part, 1, 60) + 0.15
    s = np.unravel_index(np.where(part, h, -1e9).argmax(), h.shape)
    g_ = np.unravel_index(np.where(part, h, 1e9).argmin(), h.shape)
    q = line(cheapest(cost, h, 60, s, g_, d) + [a, e], d, 16, 2.0)
    bend = gaussian_filter1d(rng.normal(size=len(q)), 7)             # small bends every 40 m or so
    along = np.gradient(q, axis=0)
    across = np.c_[-along[:, 1], along[:, 0]] / np.linalg.norm(along, axis=1)[:, None]
    return q + across * (bend / bend.std() * 3.0).clip(-5, 5)[:, None]


farms = dict(streams=[], paths=[], huts=[], palms=[], bananas=[])
for name, i in which.items():
    bed = stream(i)
    ii, jj = np.nonzero(lab == i)
    a, b, e, f = max(0, ii.min() * k - 30), min(N, ii.max() * k + 30), max(0, jj.min() * k - 30), min(N, jj.max() * k + 30)
    box = (slice(a, b), slice(e, f))
    y, x = np.mgrid[a:b, e:f] * float(STEP)
    z = Z[box]
    m = np.repeat(np.repeat(lab == i, k, 0), k, 1)[:N, :N][box].astype(float)
    dist, j = roads.query(np.c_[x.ravel(), y.ravel()], distance_upper_bound=60, workers=-1)
    gap = np.where(np.isfinite(dist), dist - P[np.minimum(j, len(P) - 1), 2], 99).reshape(x.shape)
    wet, jw = cKDTree(bed).query(np.c_[x.ravel(), y.ravel()], workers=-1)
    wet, jw = wet.reshape(x.shape), jw.reshape(x.shape)
    s = gaussian_filter(z, 7)
    g = np.maximum(np.hypot(*np.gradient(s, STEP)), 0.004)
    gentle = gaussian_filter((gaussian_filter(g, 6) < 0.135).astype(float), 6)
    w = sm(0.35, 0.65, gaussian_filter(m, 5) * gentle) * sm(7, 13, gap) * sm(5, 9, wet)      # 1 inside the fields, 0 on steeper ground and beside roads
    t = s / RISE + 0.5
    n, u = np.floor(t), t - np.floor(t)
    run = RISE / g                                                   # metres across one terrace
    riser = sm(1 - np.minimum(2.2 / run, 0.6), 1, u)
    seeds = np.c_[rng.uniform(x.min(), x.max(), x.size // 260), rng.uniform(y.min(), y.max(), x.size // 260)]
    plot = cKDTree(seeds).query(np.c_[x.ravel(), y.ravel()], workers=-1)[1].reshape(x.shape)
    cross = (plot != np.roll(plot, 1, 0)) | (plot != np.roll(plot, 1, 1))
    lip = u * run < 2.2                                              # the low edge of each terrace
    inside = w > 0.97
    rim = inside & ~binary_erosion(inside, np.ones((5, 5)))          # a bank all round, so water never meets open ground
    bund = (lip | cross | rim) & (riser < 0.05)
    Z[box] = z * (1 - w) + ((n + riser) * RISE + BUND * bund) * w
    season = gaussian_filter(rng.normal(size=x.shape), 45)            # neighbours plant at about the same time
    season = season[np.clip(((seeds[:, 1] - y.min()) / STEP).astype(int), 0, x.shape[0] - 1), np.clip(((seeds[:, 0] - x.min()) / STEP).astype(int), 0, x.shape[1] - 1)]
    season = season / season.std() + rng.normal(0, 0.35, len(seeds))
    field = (2 + np.searchsorted([-0.8, 0.0, 1.05], season))[plot]
    flat = binary_opening(inside & ~bund & (riser < 0.01), np.ones((2, 2)))
    paddy[box] = np.where(flat, field, np.where(inside, 1, paddy[box]))
    zz = Z[box]
    lev = np.abs(zz - n * RISE)[flat]
    report[name] = dict(ha=round(float(inside.sum()) * STEP ** 2 / 1e4, 1), field_ha=round(float(flat.sum()) * STEP ** 2 / 1e4, 1), terraces=int(np.ptp(n[inside])) + 1,
                        low=round(float(zz[inside].min())), high=round(float(zz[inside].max())), median_width_m=round(float(np.median(run[flat])), 1),
                        max_tilt_m=round(float(lev.max()), 3), road_m=int((roads.query(np.c_[x[inside], y[inside]])[0] < 40).sum() * STEP ** 2 / 60))
    print(name, report[name])
    # the stream bed: always downhill, banks at about 1 : 1.5
    g0 = ground(bed)
    lvl = np.minimum.accumulate(gaussian_filter1d(g0, 4)) - 0.7
    lvl = np.minimum.accumulate(gaussian_filter1d(lvl, 4))
    wide = np.linspace(0.9, 2.0, len(bed))
    top = wide[jw] + 1.2 + np.maximum(Z[box] - lvl[jw], 0) * 1.5
    bank = sm(wide[jw], top, wet)
    Z[box] = np.where(wet < 30, np.minimum(Z[box], (lvl[jw] - 0.35) * (1 - bank) + Z[box] * bank), Z[box])
    farms["streams"].append(dict(valley=name, p=np.c_[bed, lvl].round(2).tolist(), half_width=wide.round(2).tolist()))
    report[name].update(stream_m=int(len(bed) * 2), stream_dig_max=round(float((g0 - lvl).max()), 1))

    # the hamlet: firm, gentle ground 12 to 45 m from the fields, near the road
    fields = distance_transform_edt(paddy[box] == 0) * STEP
    steep = np.hypot(*np.gradient(gaussian_filter(Z[box], 3), STEP))
    far = np.where(np.isfinite(dist), dist, 999).reshape(x.shape)
    far = roads.query(np.c_[x.ravel(), y.ravel()], workers=-1)[0].reshape(x.shape)
    good = (fields > 12) & (fields < 45) & (steep < 0.17) & (far > 24) & (wet > 16) & (x > 60) & (y > 60)
    room = gaussian_filter(good.astype(float), 8)
    score = np.where(good, room - far / 500, -9)
    cy, cx = np.unravel_index(score.argmax(), score.shape)
    home = np.array([x[cy, cx], y[cy, cx]])
    cand = np.argwhere(good & (np.hypot(x - home[0], y - home[1]) < 55))
    huts = [home]
    for q in cand[rng.permutation(len(cand))]:
        q = np.array([x[tuple(q)], y[tuple(q)]])
        if len(huts) < 6 and min(np.hypot(*(q - v)) for v in huts) > 17:
            huts.append(q)
    gy, gx = np.gradient(gaussian_filter(Z[box], 10), STEP)
    pads = []
    for q in huts:
        r_ = np.hypot(x - q[0], y - q[1])
        lev = float(Z[box][r_ < 6].mean())
        Z[box] = lev + (Z[box] - lev) * sm(6.5, 11, r_)
        at = (int((q[1] - y.min()) / STEP), int((q[0] - x.min()) / STEP))
        pads.append(r_ < 8)
        farms["huts"].append(dict(valley=name, x=float(q[0]), y=float(q[1]), z=round(lev, 2), face_deg=round(float(np.degrees(np.arctan2(-gy[at], -gx[at]))), 1),
                                  style=len(farms["huts"]) % 4))      # the verandah looks downhill, over the fields

    # the path: road, hamlet, then along the bunds to the middle of the fields
    u2 = 2
    P2 = paddy[box][::u2, ::u2]
    cost = 1 + (steep[::u2, ::u2] * 9) ** 2 + np.where(P2 > 1, 25, 0) + np.where(wet[::u2, ::u2] < 6, 400, 0) + np.where(np.any(pads, 0)[::u2, ::u2], 30, 0)
    cell = STEP * u2
    grid = lambda q: tuple(np.clip(((np.array(q)[::-1] - [y.min(), x.min()]) / cell).round().astype(int), 0, np.array(cost.shape) - 1))
    gate = home + (8.5 * np.array([np.cos(v := np.radians(farms["huts"][-len(huts)]["face_deg"])), np.sin(v)]))
    entry = P[roads.query(gate)[1], :2]
    cover = gaussian_filter((paddy[box] > 0).astype(float), 12)
    side, _ = label((wet > 6) & (far > 8))                           # stay on the hamlet's side of stream and road
    mine = side == side[grid(gate)[0] * u2, grid(gate)[1] * u2]
    goal = np.unravel_index(np.where(mine & (paddy[box] == 1), cover + np.hypot(x - home[0], y - home[1]).clip(0, 260) / 400, -1).argmax(), cover.shape)
    way = np.vstack([cheapest(cost, Z[box][::u2, ::u2], 4, grid(entry), grid(gate), cell),
                     cheapest(cost, Z[box][::u2, ::u2], 4, grid(gate), (goal[0] // u2, goal[1] // u2), cell)[1:]])
    way = line(way + [a / u2, e / u2], cell, 2.5, 1.0)
    farms["paths"].append(dict(valley=name, p=way.round(2).tolist(), half_width=0.8))
    report[name].update(huts=len(huts), path_m=len(way), path_meets_stream=bool(cKDTree(bed).query(way)[0].min() < 3))

    # palms and bananas round the houses, a few palms along the stream
    walk = cKDTree(way)
    free = lambda q, r_: min(np.hypot(*(q - v)) for v in huts) > r_ and walk.query(q)[0] > 2.5 and roads.query(q)[0] > 9 and cKDTree(bed).query(q)[0] > 3
    dry = lambda q: paddy[int(q[1] / STEP), int(q[0] / STEP)] < 2
    for kind, count, near_, gap_ in (("palms", 16, 42, 8.5), ("bananas", 22, 30, 7.5)):
        made = 0
        for _ in range(4000):
            q = huts[rng.integers(len(huts))] + rng.uniform(-near_, near_, 2)
            if made < count and free(q, gap_) and dry(q) and (paddy[int(q[1] / STEP), int(q[0] / STEP)] == 0):
                farms[kind].append([round(float(v), 2) for v in (*q, ground(q[None])[0])])
                made += 1
    for q in bed[rng.integers(0, len(bed), 14)] + rng.uniform(-9, 9, (14, 2)):
        if free(q, 12) and dry(q):
            farms["palms"].append([round(float(v), 2) for v in (*q, ground(q[None])[0])])
    yard = np.min([np.hypot(x - q[0], y - q[1]) for q in huts], axis=0)
    COV[box] = np.where((yard < 20 + 5 * np.sin(x / 7) * np.cos(y / 6)) & (far > 6), D["cover"].index("plain"), COV[box])
    print(name, {k_: report[name][k_] for k_ in ("stream_m", "stream_dig_max", "huts", "path_m", "path_meets_stream")})
COV[(paddy > 0)] = D["cover"].index("paddy")

# ---------------------------------------------------------------- checks
moved = np.abs(Z - old)
print("earth moved: p99 %.2f m, max %.2f m" % (np.percentile(moved[moved > 0], 99), moved.max()))
dist, j = roads.query(np.argwhere(moved > 0.01)[:, ::-1] * float(STEP), workers=-1)
assert (dist - P[j, 2]).min() > 6, "earthwork touches a road"
assert max(r["max_tilt_m"] for r in report.values()) < 0.05, "a field is not level"
out = (paddy == 2) & ~binary_erosion(paddy > 0, np.ones((3, 3)))
assert not out.any(), "a flooded field has no bank"
assert moved.max() < 5, "too much earth moved"
for q in farms["streams"]:
    assert (np.diff(np.array(q["p"])[:, 2]) <= 0.011).all(), "a stream runs uphill"
for q in farms["huts"]:
    assert paddy[int(q["y"] / STEP), int(q["x"] / STEP)] == 0, "a house stands in a field"
assert not any(q["path_meets_stream"] for q in report.values()), "a path crosses a stream without a bridge"

os.makedirs(OUT, exist_ok=True)
np.save(os.path.join(OUT, "height.npy"), Z)
np.save(os.path.join(OUT, "landcover.npy"), COV)
np.save(os.path.join(OUT, "paddy.npy"), paddy)
json.dump(farms, open(os.path.join(OUT, "farms.json"), "w"))
shutil.copy(os.path.join(SRC, "roads.json"), OUT)

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LightSource  # noqa: E402

fig, ax = plt.subplots(2, 2, figsize=(15, 15), dpi=100)
pal = np.array([[.28, .40, .22], [.42, .36, .22], [.50, .66, .70], [.62, .80, .35], [.36, .62, .20], [.88, .74, .30]])
for a, (name, (cx, cy)) in zip(ax.ravel(), VALLEYS.items()):
    h = 520
    i0, i1, j0, j1 = [int(max(0, v) / STEP) for v in (cy - h, cy + h, cx - h, cx + h)]
    q = (slice(i0, i1), slice(j0, j1))
    a.imshow(LightSource(315, 40).shade_rgb(pal[paddy[q]], Z[q], vert_exag=2, dx=STEP, dy=STEP, blend_mode="soft"), origin="lower",
             extent=[j0 * STEP, j1 * STEP, i0 * STEP, i1 * STEP])
    for r in D["roads"]:
        p = np.array(r["p"])
        a.plot(p[:, 0], p[:, 1], color="white", lw=3)
        a.plot(p[:, 0], p[:, 1], color="#ffb300" if r["kind"] == "trail" else "#c62828", lw=1.6)
    for q, col in [(q, "#1565c0") for q in farms["streams"]] + [(q, "#6d4c2f") for q in farms["paths"]]:
        a.plot(*np.array(q["p"])[:, :2].T, color=col, lw=2)
    a.plot([q["x"] for q in farms["huts"]], [q["y"] for q in farms["huts"]], "s", color="#b71c1c", mec="white", ms=7)
    a.plot(*np.array(farms["palms"])[:, :2].T, ".", color="#0b3d0b", ms=5)
    a.set(xlim=(j0 * STEP, j1 * STEP), ylim=(i0 * STEP, i1 * STEP), title=f"{name}: {report[name]['field_ha']} ha of fields")
fig.tight_layout()
fig.savefig(os.path.join(OUT, "paddy_overview.png"))
