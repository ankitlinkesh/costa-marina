"""Condensed Tamil Nadu, stage 1: terrain, coast, river, main roads, hill roads and trails of the 12 x 12 km world.

Run: python tn_terrain.py            (projecta-geo environment; about 2 minutes)
In:  Data/Interim/kolli/dem.npy + roads.json  (Copernicus GLO-30 and OpenStreetMap around Kolli Hills)
Out: Data/Generated/condensed_tn/height.npy (metres, 2 m grid, row 0 = south), landcover.npy, roads.json, overview.png

Frame: metres, x east, y north, origin = south-west corner, z above sea level.
Real: the western hills (the Kolli Hills terrain turned 180 degrees, so the ghat road climbs west from the plains) and the shape of the
SH260 road with its 70 hairpins.  Designed: everything else, including all distances between places.
"""
import json
import math
import os

import numpy as np
from scipy.interpolate import splev, splprep
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
SRC = os.path.join(ROOT, "Data", "Interim", "kolli")
OUT = os.path.join(ROOT, "Data", "Generated", "condensed_tn")
SIZE, STEP = 12000, 2
N = SIZE // STEP + 1
GHAT = (178756220, 1523513431)                       # OSM ways of SH260, top to foot
GHAT_AT = np.array([3100.0, 6350.0])                 # where its centre goes in this world
DEM_BOX = (78.26, 11.17, 78.46, 11.40)               # west, south, east, north of dem.npy
COVER = ["plain", "sea", "sand", "forest", "rock", "tea", "paddy", "red_sand", "mangrove", "urban", "water"]
KIND = {"highway": dict(half=6.0, grade=0.06, smooth=60), "link": dict(half=4.5, grade=0.08, smooth=40),
        "ghat": dict(half=3.8, grade=0.12, smooth=12), "hill": dict(half=3.8, grade=0.11, smooth=18),
        "trail": dict(half=2.4, grade=0.28, smooth=8)}
rng = np.random.default_rng(2026)


def sm(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(wave, ridged=False):
    """smooth noise with features about `wave` metres across, unit standard deviation"""
    k = max(1, int(wave / STEP / 6))                 # made on a coarser grid, then enlarged
    n = N // k + 3
    v = gaussian_filter(rng.normal(size=(n, n)).astype(np.float32), wave / STEP / k / 4, mode="reflect")
    v /= v.std()
    if ridged:
        v = 1 - np.abs(v)
    g = np.arange(N) / k
    return map_coordinates(v, np.meshgrid(g, g, indexing="ij"), order=3).astype(np.float32)


def at(Z, p, order=1):
    p = np.asarray(p, float)
    return map_coordinates(Z, [p[:, 1] / STEP, p[:, 0] / STEP], order=order, mode="nearest")


def resample(p, ds):
    p = np.asarray(p, float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    keep = np.r_[True, np.diff(s) > 1e-6]
    p, s = p[keep], s[keep]
    u = np.linspace(0, s[-1], max(2, int(round(s[-1] / ds)) + 1))
    return np.c_[np.interp(u, s, p[:, 0]), np.interp(u, s, p[:, 1])]


def spline(km, ds=4.0):
    p = np.array(km, float) * 1000
    t, _ = splprep(p.T, s=0, k=min(3, len(p) - 1))
    return resample(np.array(splev(np.linspace(0, 1, 4000), t)).T, ds)


g = np.arange(N, dtype=np.float32) * STEP
X, Y = np.meshgrid(g, g)

# ---------------------------------------------------------------- coast and plains
yk = g / 1000
coast = 1000 * (10.2 - 1.0 * sm(5, 0, yk) + 0.15 * np.sin(yk * 1.7) - np.where(yk < 1.6, (1.6 - yk) ** 2 * 1.1, 0))
inland = (coast[:, None] - X).astype(np.float32)     # metres west of the shoreline
inland /= np.sqrt(1 + np.gradient(coast, STEP)[:, None] ** 2).astype(np.float32)
isl = np.sqrt(((X - 10900) / 620) ** 2 + ((Y - 2600) / 230) ** 2)
inland = np.maximum(inland, (1 - isl).astype(np.float32) * 230)
plain = 4 + 24 * sm(300, 6500, inland) + 1.6 * noise(900) * sm(200, 1500, inland) + 0.35 * noise(140)

# ---------------------------------------------------------------- hills: real Kolli terrain, turned 180 degrees
W, S, E, Nn = DEM_BOX
dem = np.load(os.path.join(SRC, "dem.npy"))
dem = gaussian_filter(dem, 0.7)
osm = {r["id"]: np.array(r["p"]) for r in json.load(open(os.path.join(SRC, "roads.json"), encoding="utf-8"))}
ll = np.vstack([osm[GHAT[0]], osm[GHAT[1]][1:]])
c = ll.mean(0)
KX, KY = 111320 * math.cos(math.radians(c[1])), 110600
lon, lat = c[0] - (X - GHAT_AT[0]) / KX, c[1] - (Y - GHAT_AT[1]) / KY
hill = map_coordinates(dem, [(Nn - lat) / (Nn - S) * dem.shape[0] - 0.5, (lon - W) / (E - W) * dem.shape[1] - 0.5], order=3,
                       mode="nearest").astype(np.float32) - 270
del lon, lat
away = sm(1200, 3600, np.abs(Y - 6000))              # 0 beside the ghat road, whose real foothills stay; elsewhere the plateau needs a long slope down
w = sm(5800, 4500 - 2300 * away, X + 200 * noise(1500)) * sm(100, 3000, Y - 100 * noise(800))
slope = np.hypot(*np.gradient(gaussian_filter(hill, 8), STEP))
rough = sm(0.12, 0.5, slope)                         # the 30 m data has no detail: add gullies and outcrops on the slopes
hill += rough * (5.0 * (noise(130, True) - 0.2) + 2.2 * (noise(50, True) - 0.2) + 0.7 * noise(16))
Z = plain * (1 - w) + np.maximum(hill, plain * 0.5) * w
del hill, rough, slope

# ---------------------------------------------------------------- red dunes, shore, sea bed
d = np.hypot(X - 7000, (Y - 1900) * 1.1)
Z += sm(1150, 650, d) * np.clip(7 * noise(260, True) + 3 * noise(90, True) - 1, 0, 14)
shore = sm(0, 260, inland)
Z = np.where(inland > 0, np.minimum(inland * 0.035, 3.2) * (1 - shore) + np.maximum(Z, 2.4) * shore, np.maximum(inland * 0.025, -30)).astype(np.float32)

# ---------------------------------------------------------------- river: Hogenakkal gorge to the mangrove delta
river = spline([[2.6, 10.2], [2.95, 9.65], [3.5, 9.4], [3.75, 8.8], [4.4, 8.5], [4.7, 7.9], [5.4, 7.6], [5.9, 6.9], [6.6, 6.65], [7.1, 6.0], [8.0, 5.85], [8.6, 5.3], [9.4, 5.3], [10.35, 4.95]])
lvl = np.minimum.accumulate(np.r_[gaussian_filter1d(at(gaussian_filter(Z, 10), river), 30) - 3.0])
lvl = np.maximum(gaussian_filter1d(lvl, 25), 0.0)
lvl = np.minimum.accumulate(lvl)
half = np.interp(np.arange(len(river)), [0, len(river) * 0.3, len(river)], [14, 30, 55])
tree = cKDTree(river)


def nearest(tree, reach):
    """grid cells within `reach` metres of a line: (rows, cols, distance, index of the nearest point)"""
    q = tree.data
    cells = np.zeros((N, N), bool)
    r = int(reach / STEP) + 2
    for i, j in np.unique((q[:, ::-1] / (STEP * r)).astype(int), axis=0):
        cells[max(0, (i - 1) * r):(i + 2) * r, max(0, (j - 1) * r):(j + 2) * r] = True
    rr, cc = np.nonzero(cells)
    dist, idx = tree.query(np.c_[cc, rr] * float(STEP), distance_upper_bound=reach, workers=-1)
    ok = np.isfinite(dist)
    return rr[ok], cc[ok], dist[ok], idx[ok]


rr, cc, dist, idx = nearest(tree, 160)
h_, l_ = half[idx], lvl[idx]
z0 = Z[rr, cc]
bed = l_ - 2.5 * sm(h_, h_ * 0.5, dist)
bank = sm(h_, h_ + 12 + np.clip(z0 - l_, 0, 80) * 0.9, dist)
Z[rr, cc] = np.where(inland[rr, cc] > 0, bed * (1 - bank) + np.maximum(z0, l_ + 0.8) * bank, z0)
water = np.zeros((N, N), bool)
water[rr[dist < h_], cc[dist < h_]] = True
water &= inland > 0

# ---------------------------------------------------------------- roads: plan
K = 10                                               # routing grid: 20 m cells
Zc = gaussian_filter(Z, 3)[::K, ::K]
Wc = (gaussian_filter((water | (inland < 60)).astype(np.float32), 4) > 0.2)[::K, ::K]
n = Zc.shape[0]


def graph(limit):
    I, J, V = [], [], []
    ids = np.arange(n * n).reshape(n, n)
    for di, dj in ((0, 1), (1, 0), (1, 1), (1, -1), (1, 2), (2, 1), (1, -2), (2, -1)):
        a = (slice(0, n - di), slice(max(0, -dj), n - max(0, dj)))
        b = (slice(di, n), slice(max(0, dj), n - max(0, -dj)))
        L = math.hypot(di, dj) * K * STEP
        gr = np.abs(Zc[a] - Zc[b]) / L
        cost = L * (1 + (gr / limit) ** 2 * 3 + 400 * np.clip(gr / limit - 1, 0, None)) * np.where(Wc[a] | Wc[b], 12, 1)
        I.append(ids[a].ravel()); J.append(ids[b].ravel()); V.append(cost.ravel())
    I, J, V = map(np.concatenate, (I, J, V))
    return coo_matrix((V, (I, J)), shape=(n * n, n * n)).tocsr()


GR = {}


def route(km, limit, smooth):
    """cheapest way through the waypoints that keeps to the grade limit where the ground allows"""
    if limit not in GR:
        GR[limit] = graph(limit)
    pts = (np.array(km) * 1000 / (K * STEP)).round().astype(int).clip(0, n - 1)
    path = []
    for a, b in zip(pts[:-1], pts[1:]):
        s, e = a[1] * n + a[0], b[1] * n + b[0]
        pre = dijkstra(GR[limit], directed=False, indices=s, return_predecessors=True)[1]
        leg = [e]
        while leg[-1] != s:
            leg.append(pre[leg[-1]])
        path += leg[::-1]
    p = np.array([(q % n, q // n) for q in path], float) * K * STEP
    p = resample(p, 4.0)
    ends = p[[0, -1]].copy()
    p = np.c_[gaussian_filter1d(p[:, 0], smooth, mode="nearest"), gaussian_filter1d(p[:, 1], smooth, mode="nearest")]
    p[0], p[-1] = ends
    return resample(p, 4.0)


ghat = (GHAT_AT - (ll - c) * [KX, KY])               # turned 180 degrees
t, _ = splprep(ghat.T, s=len(ghat) * 0.15, k=3)       # OSM vertices: round the corners slightly
ghat = resample(np.array(splev(np.linspace(0, 1, 60000), t)).T, 2.0)
top, foot = ghat[0] / 1000, ghat[-1] / 1000
nh = [[9.5, 10.25], [8.8, 10.1], [7.2, 9.3], [5.9, 8.6], [5.55, 7.2], [5.55, 5.4], [5.7, 3.7], [7.0, 2.95], [8.8, 3.4]]
ROADS = [                                            # name, kind, line; later roads join earlier ones
    ("East Coast Road", "highway", spline([[9.4, 11.6], [9.4, 10.9], [9.75, 9.2], [9.7, 7.6], [9.5, 6.3], [8.75, 4.9], [8.8, 3.5], [9.15, 2.85],
                                           [9.8, 2.68], [10.4, 2.62], [11.25, 2.6]])),      # ends on the Dhanushkodi sand spit
    ("Southern highway", "highway", spline(nh)),
    ("Kanyakumari road", "highway", spline([[8.83, 3.3], [8.45, 2.0], [8.1, 1.2], [7.75, 0.85]])),
    ("Delta road", "link", spline([[9.67, 7.0], [8.0, 6.95], [6.8, 7.1], [5.55, 7.2]])),
    ("Kolli Hills Ghat Road", "ghat", ghat),
    ("Ghat approach", "hill", route([foot, [5.55, 6.6]], 0.08, 12)),
    ("Hill crest road", "hill", route([top, [1.6, 3.6]], 0.08, 10)),
    ("Nilgiri descent", "hill", route([[1.6, 3.6], [5.7, 3.7]], 0.08, 5)),
    ("Northern ridge trail", "trail", route([top, [1.0, 8.4], [2.2, 9.6], [5.9, 8.6]], 0.2, 6)),
    ("Southern hill trail", "trail", route([[1.6, 3.6], [0.8, 2.8], [1.4, 1.9], [3.2, 1.7], [5.7, 3.7]], 0.15, 4)),
    ("Dune trail", "trail", spline([[7.0, 2.95], [6.7, 2.4], [6.3, 1.7], [7.1, 1.25], [7.75, 1.7], [8.4, 1.9]])),
]


# ---------------------------------------------------------------- roads: heights
def profile(p, kind, pins):
    k = KIND[kind]
    ds = float(np.hypot(*np.diff(p, axis=0).T).mean())
    ground = at(Z, p)
    wet = (at(water.astype(np.float32), p) > 0.01) | (at(inland, p) < 15)
    z = np.where(wet, np.maximum(ground, 0) + (9.0 if kind in ("highway", "link") else 5.0), ground + 0.3)
    z = gaussian_filter1d(z, k["smooth"] / ds, mode="nearest")
    u = np.arange(len(p)) * ds
    fix = sorted((int(i), zp) for i, zp in pins)
    if fix:                                          # meet the other roads: shift gently towards their heights
        z += np.interp(np.arange(len(p)), [f[0] for f in fix], [f[1] - z[f[0]] for f in fix])
    g_ = k["grade"] * 0.97
    for _ in range(3):                               # nearest profile within the grade limit (mean of its two envelopes)
        a, b = z.copy(), z.copy()
        lo = np.minimum.accumulate(a - g_ * u) + g_ * u
        lo = np.minimum.accumulate((lo + g_ * u)[::-1])[::-1] - g_ * u
        hi = np.maximum.accumulate(b + g_ * u) - g_ * u
        hi = np.maximum.accumulate((hi - g_ * u)[::-1])[::-1] + g_ * u
        z = (lo + hi) / 2
        for i, zp in fix:                            # a junction height is exact
            z = np.clip(z, zp - g_ * np.abs(u - u[i]), zp + g_ * np.abs(u - u[i]))
    return z, wet, ds


done = []
for name, kind, p in ROADS:
    pins = []
    for q in done:                                   # ends that touch an earlier road
        tr = cKDTree(q["p"])
        for i in (0, len(p) - 1):
            dd, j = tr.query(p[i])
            if dd < 45:
                u = np.arange(len(p)) if i == 0 else np.arange(len(p))[::-1]
                p += (q["p"][j] - p[i]) * sm(60, 0, u)[:, None]     # bend the last stretch onto the junction
                pins.append((i, q["z"][j]))
        dd, j = tr.query(p)                          # and places where it crosses one
        for run in np.split(np.arange(len(p)), np.flatnonzero(np.diff(dd < 6)) + 1):
            if dd[run[0]] < 6 and 0 < run[0] and run[-1] < len(p) - 1:
                i = run[dd[run].argmin()]
                pins.append((int(i), q["z"][j[i]]))
    z, wet, ds = profile(p, kind, {i: v for i, v in pins}.items())
    done.append(dict(name=name, kind=kind, p=p, z=z, wet=wet, ds=ds, dz=np.where(wet, 0, z - at(Z, p)), step=max([abs(z[i] - v) for i, v in pins], default=0)))

# ---------------------------------------------------------------- roads: cut and fill
P = np.vstack([r["p"] for r in done])
H = np.concatenate([r["z"] for r in done])
WET = np.concatenate([r["wet"] for r in done])
HALF = np.concatenate([np.full(len(r["p"]), KIND[r["kind"]]["half"]) for r in done])
rr, cc, dist, idx = nearest(cKDTree(P), 48)
z0, zr, hw = Z[rr, cc], H[idx] - 0.05, HALF[idx]
bank = sm(hw + 1.5, hw + 4 + np.minimum(np.abs(zr - z0) * 1.6, 34), dist)
new = np.where(WET[idx] | water[rr, cc], z0, zr * (1 - bank) + z0 * bank)
cutfill = np.abs(new - z0)
Z[rr, cc] = new
soft = gaussian_filter(Z, 1.2)                       # smooth the banks, keep the carriageways exact
m = (dist > hw + 1) & ~WET[idx]
Z[rr[m], cc[m]] = soft[rr[m], cc[m]]

# ---------------------------------------------------------------- land cover
slope = np.hypot(*np.gradient(gaussian_filter(Z, 2), STEP))
cov = np.zeros((N, N), np.uint8)


def paint(mask, what):
    cov[mask] = COVER.index(what)


edge = 120 * noise(400) + 50 * noise(90)
blob = lambda x, y, r: np.hypot(X - x, Y - y) + edge < r
paint(blob(6500, 6000, 1500) & (slope < 0.1), "paddy")
for x, y, r in ((9000, 10300, 1050), (5750, 3900, 700), (6100, 8700, 480), (9350, 7750, 350)):
    paint(blob(x, y, r), "urban")
paint((Z > 55) | ((w > 0.5) & (slope > 0.12)), "forest")
paint(blob(1600, 3600, 1250) & (Z > 300) & (slope < 0.55) & (noise(300) > -0.4), "tea")
paint((slope > 0.95) & (Z > 60), "rock")
paint(blob(7000, 1900, 1050), "red_sand")
paint(blob(9350, 4900, 750) & (inland > 40), "mangrove")
paint((inland < 130 + edge * 0.3) & (inland > 0) & (cov != COVER.index("mangrove")), "sand")
paint(water, "water")
paint(inland <= 0, "sea")

# ---------------------------------------------------------------- checks
report = {}
for r in done:
    gr = np.abs(np.diff(r["z"])) / r["ds"]
    s = ~r["wet"]
    err = np.abs(at(Z, r["p"]) - r["z"] + 0.05)[s]
    a = np.unwrap(np.arctan2(*np.diff(resample(r["p"], 8), axis=0).T[::-1]))
    hp, i = 0, 0
    while i + 6 < len(a):
        hit = abs(a[i + 6] - a[i]) > math.radians(130)
        hp, i = hp + hit, i + (8 if hit else 1)
    other = np.vstack([q["p"] for q in done if q is not r])
    twin = (cKDTree(other).query(r["p"])[0] < 12).sum() * r["ds"]
    worst = int(np.abs(r["dz"]).argmax())
    report[r["name"]] = dict(step=round(float(r["step"]), 2), dig_p95=round(float(np.percentile(np.abs(r["dz"]), 95)), 1), dig_max=round(float(r["dz"][worst]), 1), dig_at=r["p"][worst].round().tolist(), twin_m=int(twin), kind=r["kind"], km=round(len(r["p"]) * r["ds"] / 1000, 2), low=round(float(r["z"].min())), high=round(float(r["z"].max())),
                             max_grade=round(float(gr.max()), 3), hairpins=int(hp), bridge_m=int(r["wet"].sum() * r["ds"]),
                             off_ground_p99=round(float(np.percentile(err, 99)), 2))
    print(r["name"], report[r["name"]])
print("height", round(float(Z.min()), 1), round(float(Z.max()), 1), "| cut/fill p99", round(float(np.percentile(cutfill, 99)), 1), "max", round(float(cutfill.max()), 1))
print("cover %", {k: round(float((cov == i).mean() * 100), 1) for i, k in enumerate(COVER)})

os.makedirs(OUT, exist_ok=True)
np.save(os.path.join(OUT, "height.npy"), Z.astype(np.float32))
np.save(os.path.join(OUT, "landcover.npy"), cov)
json.dump({"frame": "metres, x east, y north, origin south-west corner", "size_m": SIZE, "step_m": STEP, "cover": COVER, "report": report,
           "river": {"p": river.round(2).tolist(), "level": lvl.round(2).tolist(), "half_width": half.round(1).tolist()},
           "roads": [dict(name=r["name"], kind=r["kind"], half_width=KIND[r["kind"]]["half"], p=np.c_[r["p"], r["z"]].round(2).tolist(),
                          bridge=r["wet"].astype(int).tolist()) for r in done]}, open(os.path.join(OUT, "roads.json"), "w"))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LightSource  # noqa: E402

PAL = np.array([[.78, .75, .55], [.16, .42, .52], [.93, .86, .66], [.20, .37, .19], [.50, .46, .41], [.45, .66, .30], [.55, .74, .36], [.76, .36, .20],
                [.18, .42, .30], [.66, .63, .62], [.25, .55, .62]])
v = 4
rgb = LightSource(315, 42).shade_rgb(PAL[cov[::v, ::v]], Z[::v, ::v], vert_exag=1.3, dx=STEP * v, dy=STEP * v, blend_mode="soft")
fig, a = plt.subplots(figsize=(14, 14), dpi=110)
a.imshow(rgb, origin="lower", extent=[0, 12, 0, 12], interpolation="bilinear")
for r in done:
    c_ = {"highway": "#1f3f8f", "link": "#1f3f8f", "ghat": "#c62828", "hill": "#c62828", "trail": "#ffb300"}[r["kind"]]
    a.plot(*(r["p"].T / 1000), color="white", lw=2.6)
    a.plot(*(r["p"].T / 1000), color=c_, lw=1.4)
a.set(xlim=(0, 12), ylim=(0, 12), xlabel="km", ylabel="km")
fig.tight_layout()
fig.savefig(os.path.join(OUT, "overview.png"))

bad = [k for k, q in report.items() if q["max_grade"] > KIND[q["kind"]]["grade"] + 0.01]
assert not bad, f"too steep: {bad}"
assert report["Kolli Hills Ghat Road"]["hairpins"] >= 60, "the ghat road lost its hairpins"
bad = [k for k, q in report.items() if q["step"] > 0.05 or abs(q["dig_max"]) > 15]
assert not bad, f"junction step or deep cutting: {bad}"
