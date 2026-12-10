"""Element 7 (dressing) placement plan -> data/07_dressing/placements.json + plan.png

Run (geo env): C:/AI/Miniforge3/envs/projecta-geo/python.exe scripts/07_dressing_plan.py
Inputs: element-3 layout (kerb runs with footpath widths, medians, junctions, crossings), element-6 plan (building lots,
campus walls, landmark plots), the cached element-6 road mask, element-1 features (water, beach, landcover).
Rules (game sense): nothing in a carriageway; street furniture sits on footpaths or verges, set back from the kerb face;
poles and cables beside the roads; trees sized so canopies clear the facades; nothing on the beach sand, in water, on the
landmark plots, or on element 3's minor lanes RD_minor_10 / RD_minor_31 (they are inside the road mask).
"""
import json
import math
import os

import numpy as np
from matplotlib import path as mpath
from scipy import ndimage
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
D6 = os.path.join(ART, "data", "06_buildings")
D7 = os.path.join(ART, "data", "07_dressing")
os.makedirs(D7, exist_ok=True)
LAY = json.load(open(os.path.join(ART, "data", "03_roads", "layout.json")))
PLAN = json.load(open(os.path.join(D6, "plan.json")))
F = json.load(open(os.path.join(ART, "data", "01_ground", "features.json")))
ROAD = np.load(os.path.join(D6, "road_mask.npy"))
RES = 0.5
NPX = ROAD.shape[0]
RNG = np.random.default_rng(707)
P = []          # placements


TALL = {"tree_rain", "tree_neem", "tree_gulmohar", "palm_a", "palm_b", "lamp_main", "lamp_median", "epole", "roadsign",
        "bus_shelter", "scooter", "bicycle", "bench", "bin", "bollard"}


def put(kind, xy, yaw=0.0, scale=1.0, **kw):
    if len(CAMXY):
        dc = np.hypot(CAMXY[:, 0] - xy[0], CAMXY[:, 1] - xy[1]).min()
        if dc < (4.5 if kind in TALL else 1.2):
            return
    d = {"type": kind, "xy": [round(float(xy[0]), 3), round(float(xy[1]), 3)], "yaw": round(float(yaw), 2),
         "scale": round(float(scale), 3)}
    d.update(kw)
    P.append(d)


# ---------------------------------------------------------------- blockers
lots = [l for l in PLAN["lots"] if l["kind"] != "far"]
LQ = [np.array(l["quad"], float) for l in lots]
LC = np.array([q.mean(0) for q in LQ])
LKD = cKDTree(LC)
LPATH = [mpath.Path(np.vstack([q, q[:1]])) for q in LQ]


def dist_to_buildings(xy, rmax=25.0):
    idx = LKD.query_ball_point(xy, rmax)
    best = rmax
    for i in idx:
        q = LQ[i]
        if LPATH[i].contains_point(xy):
            return 0.0
        for k in range(4):
            a, b = q[k], q[(k + 1) % 4]
            ab = b - a
            t = np.clip(np.dot(np.asarray(xy) - a, ab) / max(ab @ ab, 1e-9), 0, 1)
            best = min(best, float(np.linalg.norm(a + ab * t - xy)))
    return best


def rings_of(g):
    return [g["coordinates"][0]] if g["type"] == "Polygon" else [p[0] for p in g["coordinates"]]


BAD = [mpath.Path(np.asarray(r)) for w in F["water"] for r in rings_of(w["geom"])] + [mpath.Path(np.asarray(rings_of(F["sea"])[0]))]
BAD += [mpath.Path(np.asarray(r)) for lc in F["landcover"] if lc["kind"] == "beach_sand" for r in rings_of(lc["geom"])]
PLOTS = [mpath.Path(np.asarray(v["ring"])) for v in PLAN["landmark_plots"].values()]
PLOTS += [mpath.Path(np.asarray(r)) for r in PLAN["other_empty"].values()]
MEMORIAL = [mpath.Path(np.asarray(r)) for lc in F["landcover"] if lc.get("name") in ("M.G.R Memorial", "Anna Memorial",
            "Muthamizh Arignar Kalaignar M. Karunanidhi Memorial", "Children's Road Safety and Traffic Park") for r in rings_of(lc["geom"])]


def on_road(xy, pad=0.0):
    c, r = int(xy[0] / RES), int(xy[1] / RES)
    k = int(math.ceil(pad / RES))
    if not (k <= c < NPX - k and k <= r < NPX - k):
        return True
    return bool(ROAD[r - k:r + k + 1, c - k:c + k + 1].any())


def bad_area(xy):
    if xy[1] < 650 and xy[0] > 452 + 120.0 * xy[1] / 620.0:
        return True              # sea side of Kamarajar Salai: beach, memorial parks, sand spit (open sight lines to the sea)
    return any(p.contains_point(xy) for p in BAD) or any(p.contains_point(xy) for p in PLOTS) or \
        any(p.contains_point(xy) for p in MEMORIAL)


placed_xy = []
# camera eyes (elements 6 and 7): keep tall items 4 m away so no trunk / pole fills a fixed view
CAMXY = [c["eye"] for c in json.load(open(os.path.join(D6, "cameras.json")))]
if os.path.exists(os.path.join(D7, "cameras.json")):
    CAMXY += [c["eye"] for c in json.load(open(os.path.join(D7, "cameras.json")))]
CAMXY = np.array(CAMXY, float)


def free_spot(xy, r):
    if not placed_xy:
        return True
    a = np.array(placed_xy)
    return bool((np.hypot(a[:, 0] - xy[0], a[:, 1] - xy[1]) > r).all())


# alignment lookup
AP, AN = [], []
for nm, al in LAY["alignments"].items():
    pts = np.asarray(al["P"], float)[::4]
    AP.append(pts)
    AN += [nm] * len(pts)
AKD = cKDTree(np.concatenate(AP))
AN = np.array(AN)
MAIN = {"K", "R", "SIVA", "WALL", "RNORTH", "MU", "MW", "ME", "RN1", "RSN", "RNB", "RNE", "L9", "RSB", "SL"}
ROADNAME = {"K": "road_kamarajar", "WALL": "road_wallajah", "SIVA": "road_sivananda", "VHR": "road_vhr", "ADAMS": "road_adams",
            "R": "road_rajaji", "RNORTH": "road_rajaji"}

# crossings (no furniture on the dropped kerbs / zebra approaches)
XP = []
for cr in LAY["crossings"]:
    al = np.asarray(LAY["alignments"][cr["al"]]["P"], float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(al, axis=0).T))]
    for sv in np.linspace(cr["s0"] - 3, cr["s1"] + 3, 8):
        XP.append([np.interp(sv, s, al[:, 0]), np.interp(sv, s, al[:, 1])])
XKD = cKDTree(np.array(XP))
JXY = np.array([j["xy"] for j in LAY["junctions"]])

# ---------------------------------------------------------------- kerb runs: lamps, trees, poles, signs, clutter
poles_by_run = []
for ri, run in enumerate(LAY["runs"]):
    if run["island"] or run["median"]:
        continue
    Pp = np.asarray(run["P"], float)
    fp = np.asarray(run["fp"], float)
    drop = np.asarray(run["drop"], float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(Pp, axis=0).T))]
    L = s[-1]
    nxt_lamp = RNG.uniform(5, 20)
    nxt_tree = RNG.uniform(3, 10)
    nxt_pole = RNG.uniform(5, 25)
    nxt_weed = 0.0
    nxt_park = RNG.uniform(2, 8)
    run_poles = []
    sv = 0.5
    while sv < L - 0.5:
        i = int(np.searchsorted(s, sv))
        i = min(max(i, 1), len(Pp) - 2)
        t = Pp[i + 1] - Pp[i - 1]
        t /= max(np.linalg.norm(t), 1e-9)
        rgt = np.array([t[1], -t[0]])          # footpath side (road on the left of the run)
        k = Pp[i]
        w = fp[i]
        al = AN[AKD.query(k)[1]]
        main = al in MAIN
        nearx = XKD.query(k)[0] < 2.5
        nearj = np.hypot(*(JXY - k).T).min() < 14.0
        promenade = al == "K" and w > 5.0
        # street lamps: main roads every ~32 m, 0.55 m behind the kerb face, arm over the road
        if sv >= nxt_lamp and main and w >= 1.4 and not nearx:
            xy = k + rgt * 0.55
            if free_spot(xy, 3.0):
                yaw = math.degrees(math.atan2(-rgt[1], -rgt[0]))
                put("lamp_main", xy, yaw, 1.0, road=str(al))
                placed_xy.append(xy.tolist())
                nxt_lamp = sv + RNG.uniform(30, 35)
        # street trees on wide footpaths, sized to the clearance from the facades
        if sv >= nxt_tree and w >= 2.6 and not nearx and not nearj and not promenade:
            xy = k + rgt * min(1.0, w * 0.35)
            db = dist_to_buildings(xy)
            if db > 2.2 and free_spot(xy, 4.0) and not bad_area(xy):
                if db > 9:
                    kind, sc = ("tree_rain", RNG.uniform(0.75, 1.0)) if RNG.random() < 0.6 else ("tree_neem", RNG.uniform(0.6, 0.85))
                elif db > 5:
                    kind, sc = "tree_neem", RNG.uniform(0.4, 0.6)
                else:
                    kind, sc = "tree_gulmohar", RNG.uniform(0.35, 0.5)
                put(kind, xy, RNG.uniform(0, 360), sc, guard=bool(RNG.random() < 0.35 and sc < 0.55))
                placed_xy.append(xy.tolist())
                nxt_tree = sv + RNG.uniform(9, 16)
            else:
                nxt_tree = sv + 2.0
        # electric poles (PSC concrete) on the side streets, at the back of the footpath
        if sv >= nxt_pole and not main and not nearx:
            off = 0.45                       # PSC poles stand just behind the kerb (clear of balconies and sunshades)
            xy = k + rgt * (off if w > 0.5 else 0.6)
            if (w > 0.5 or not on_road(xy, 0.3)) and dist_to_buildings(xy) > 0.4 and free_spot(xy, 2.0):
                yaw = math.degrees(math.atan2(t[1], t[0]))
                put("epole", xy, yaw, 1.0, road=str(al))
                run_poles.append(len(P) - 1)
                placed_xy.append(xy.tolist())
                nxt_pole = sv + RNG.uniform(30, 38)
            else:
                nxt_pole = sv + 2.0
        elif main and sv >= nxt_pole:
            if run_poles:
                poles_by_run.append(run_poles)
            run_poles = []
            nxt_pole = sv + 10
        # weeds at the back edge of the footpath (where paving meets soil / walls)
        if sv >= nxt_weed:
            xy = k + rgt * (w + RNG.uniform(0.05, 0.4))
            if not on_road(xy, 0.0) and not bad_area(xy) and dist_to_buildings(xy) > 0.05:
                put(RNG.choice(["weed", "weed", "grass", "nettle"]), xy, RNG.uniform(0, 360), RNG.uniform(0.6, 1.2))
            nxt_weed = sv + RNG.uniform(0.8, 3.0)
        # parked two-wheelers and shop clutter along the shop rows (footpath back, never the carriageway)
        if sv >= nxt_park and al in ("WALL", "ADAMS", "VHR", "RES1", "RES2", "SIVA", "R", "VARUNA") and w >= 2.0 and not nearx:
            db = dist_to_buildings(k + rgt * (w + 0.8))
            if db < 1.5:
                r_ = RNG.random()
                if r_ < 0.35:
                    xy = k + rgt * (w - 0.45)
                    yaw = math.degrees(math.atan2(t[1], t[0])) + RNG.uniform(-12, 12) + (180 if RNG.random() < 0.5 else 0)
                    if free_spot(xy, 2.2):
                        put("scooter", xy, yaw, 1.0)
                        placed_xy.append(xy.tolist())
                elif r_ < 0.45:
                    xy = k + rgt * (w - 0.35)
                    yaw = math.degrees(math.atan2(t[1], t[0])) + RNG.uniform(-8, 8)
                    if free_spot(xy, 2.0):
                        put("bicycle", xy, yaw, 1.0)
                        placed_xy.append(xy.tolist())
                elif r_ < 0.8:
                    base = k + rgt * (w + 0.25)
                    for j in range(RNG.integers(1, 5)):
                        xy = base + t * RNG.uniform(-1.2, 1.2) + rgt * RNG.uniform(-0.1, 0.25)
                        put(str(RNG.choice(["plastic_crate", "crate", "barrel", "cardboard", "chair", "trashbag", "cement_bag", "bananas_crate"])),
                            xy, RNG.uniform(0, 360), RNG.uniform(0.9, 1.1), stack=int(RNG.integers(1, 3)))
                nxt_park = sv + RNG.uniform(3, 9)
            else:
                nxt_park = sv + 2.0
        sv += 0.5
    if run_poles:
        poles_by_run.append(run_poles)

# road-name boards at the junction corners
for j in LAY["junctions"]:
    jx = np.array(j["xy"])
    done = set()
    for run in LAY["runs"]:
        if run["island"] or run["median"]:
            continue
        Pp = np.asarray(run["P"], float)
        d = np.hypot(*(Pp - jx).T)
        i = int(np.argmin(np.abs(d - 13.0)))
        if abs(d[i] - 13.0) > 2.0:
            continue
        al = AN[AKD.query(Pp[i])[1]]
        if al not in ROADNAME or al in done:
            continue
        i1 = min(i + 3, len(Pp) - 1)
        t = Pp[i1] - Pp[max(i - 3, 0)]
        t /= np.linalg.norm(t)
        rgt = np.array([t[1], -t[0]])
        w = run["fp"][i]
        if w < 1.2:
            continue
        xy = Pp[i] + rgt * min(w - 0.3, 0.7)
        if free_spot(xy, 1.5):
            put("roadsign", xy, math.degrees(math.atan2(t[1], t[0])), 1.0, sign=ROADNAME[al])
            placed_xy.append(xy.tolist())
            done.add(al)

# ---------------------------------------------------------------- medians: double-arm lamps, shrubs, small palms
for med in LAY["medians"]:
    loop = np.asarray(med["loop"], float)
    mp = mpath.Path(loop)
    al = np.asarray(LAY["alignments"][med["al"]]["P"], float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(al, axis=0).T))]
    inside = mp.contains_points(al)
    nl = RNG.uniform(5, 20)
    ns = 0.0
    for i in range(1, len(al) - 1):
        if not inside[i]:
            continue
        t = al[i + 1] - al[i - 1]
        t /= np.linalg.norm(t)
        if s[i] >= nl and med["al"] in ("K", "R", "SIVA", "WALL"):
            if XKD.query(al[i])[0] > 4 and free_spot(al[i], 3):
                put("lamp_median", al[i], math.degrees(math.atan2(t[1], t[0])), 1.0)
                placed_xy.append(al[i].tolist())
                nl = s[i] + RNG.uniform(33, 37)
        if s[i] >= ns:
            # median shrubs, 0.8 m from the lamp bases; stay inside the median polygon with a 0.5 m margin
            off = RNG.uniform(-0.4, 0.4)
            xy = al[i] + np.array([-t[1], t[0]]) * off
            nrm_ = np.array([-t[1], t[0]])
            inside_m = all(mp.contains_point(q) for q in (xy, xy + nrm_ * 0.6, xy - nrm_ * 0.6, xy + t * 0.6, xy - t * 0.6))
            if inside_m and free_spot(xy, 0.9) and XKD.query(xy)[0] > 3:
                r_ = RNG.random()
                if r_ < 0.06 and med["al"] == "K":
                    put("palm_b", xy, RNG.uniform(0, 360), RNG.uniform(0.45, 0.6))
                elif r_ < 0.2:
                    put("bougainvillea", xy, RNG.uniform(0, 360), RNG.uniform(0.7, 1.0))
                else:
                    put("shrub", xy, RNG.uniform(0, 360), RNG.uniform(0.55, 0.85))
            ns = s[i] + RNG.uniform(1.6, 3.0)

# ---------------------------------------------------------------- Marina promenade (K east, south of Wallajah Rd)
for run in LAY["runs"]:
    if run["median"] or run["island"]:
        continue
    Pp = np.asarray(run["P"], float)
    fp = np.asarray(run["fp"], float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(Pp, axis=0).T))]
    nb = 5.0
    for i in range(1, len(Pp) - 1):
        if fp[i] < 5.5 or s[i] < nb:
            continue
        t = Pp[i + 1] - Pp[i - 1]
        t /= np.linalg.norm(t)
        rgt = np.array([t[1], -t[0]])
        xy = Pp[i] + rgt * (fp[i] - 1.1)
        if XKD.query(xy)[0] < 5:
            continue
        yaw = math.degrees(math.atan2(rgt[1], rgt[0]))    # faces the sea
        put("bench", xy, yaw - 90, 1.0)
        if int(s[i] / 23) % 2 == 0:
            put("bin", xy + t * 1.5, yaw, 1.0)
        nb = s[i] + 23.0

# bollards at the promenade / crossing landings on Kamarajar Salai
for cr in LAY["crossings"]:
    if cr["al"] != "K":
        continue
    al = np.asarray(LAY["alignments"]["K"]["P"], float)
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(al, axis=0).T))]
    sm = (cr["s0"] + cr["s1"]) / 2
    c = np.array([np.interp(sm, s, al[:, 0]), np.interp(sm, s, al[:, 1])])
    i = int(np.searchsorted(s, sm))
    t = al[min(i + 2, len(al) - 1)] - al[max(i - 2, 0)]
    t /= np.linalg.norm(t)
    n = np.array([-t[1], t[0]])
    for side in (-1, 1):
        # find the kerb line: first road-mask edge beyond the carriageway on that side
        for d in np.arange(6.0, 20.0, 0.25):
            q = c + n * side * d
            if not on_road(q):
                break
        edge = c + n * side * (d - 0.9)
        for k in (-1.5, 0.0, 1.5):
            xy = edge + t * k * 1.4
            put("bollard", xy, 0.0, 0.9)

# ---------------------------------------------------------------- bus shelters (designed choice of stops)
STOP_SPOTS = [("K", np.array([505.0, 300.0]), "stop_anna_square"), ("WALL", np.array([300.0, 228.0]), "stop_chepauk"),
              ("R", np.array([640.0, 960.0]), "stop_war_memorial")]
for al_name, near, sign in STOP_SPOTS:
    best = None
    for run in LAY["runs"]:
        if run["median"] or run["island"]:
            continue
        Pp = np.asarray(run["P"], float)
        fp = np.asarray(run["fp"], float)
        d = np.hypot(*(Pp - near).T)
        i = int(np.argmin(d))
        if AN[AKD.query(Pp[i])[1]] != al_name or fp[i] < 2.8:
            continue
        if best is None or d[i] < best[0]:
            best = (d[i], Pp, fp, i)
    if best is None:
        print("no stop at", al_name)
        continue
    _, Pp, fp, i = best
    t = Pp[min(i + 4, len(Pp) - 1)] - Pp[max(i - 4, 0)]
    t /= np.linalg.norm(t)
    rgt = np.array([t[1], -t[0]])
    xy = Pp[i] + rgt * (fp[i] - 1.2)
    put("bus_shelter", xy, math.degrees(math.atan2(t[1], t[0])), 1.0, sign=sign, fp=float(fp[i]))

# ---------------------------------------------------------------- open land: trees, palms, shrubs (Poisson-ish sampling)
OCC = np.zeros_like(ROAD)
for q in LQ:
    x0, y0 = (q.min(0) / RES).astype(int)
    x1, y1 = (q.max(0) / RES).astype(int) + 1
    sub = mpath.Path(q).contains_points(np.c_[((np.mgrid[y0:y1, x0:x1][1] + 0.5) * RES).ravel(),
                                              ((np.mgrid[y0:y1, x0:x1][0] + 0.5) * RES).ravel()])
    if y1 > y0 and x1 > x0:
        OCC[max(y0, 0):y1, max(x0, 0):x1] |= sub.reshape(y1 - y0, x1 - x0)[: NPX - max(y0, 0), : NPX - max(x0, 0)]
OPEN = ~ndimage.binary_dilation(ROAD, iterations=3) & ~ndimage.binary_dilation(OCC, iterations=4)
cand = np.argwhere(OPEN)
RNG.shuffle(cand)
tree_xy = [p_ for p_, q_ in zip(placed_xy, placed_xy)]
TK = []
CAMPUS = mpath.Path(np.array([[330, 230], [548, 230], [548, 612], [330, 612]]))
for r, c in cand[:: 9]:
    xy = np.array([(c + 0.5) * RES, (r + 0.5) * RES])
    if bad_area(xy):
        continue
    campus = CAMPUS.contains_point(xy)
    dens = 0.55 if campus else 0.18
    if RNG.random() > dens:
        continue
    db = dist_to_buildings(xy)
    if db < 3.0:
        continue
    rr = 7.0 if not campus else 9.0
    if not free_spot(xy, rr):
        continue
    u = RNG.random()
    if campus:
        kind = "tree_rain" if u < 0.55 else ("palm_a" if u < 0.8 else "tree_neem")
    else:
        kind = "tree_neem" if u < 0.35 else ("palm_a" if u < 0.55 else ("palm_b" if u < 0.7 else ("tree_rain" if u < 0.85 else "tree_gulmohar")))
    sc = {"tree_rain": RNG.uniform(0.7, 1.0), "tree_neem": RNG.uniform(0.45, 0.75), "palm_a": RNG.uniform(0.75, 1.05),
          "palm_b": RNG.uniform(0.8, 1.1), "tree_gulmohar": RNG.uniform(0.45, 0.7)}[kind]
    if kind.startswith("tree") and db < 6:
        sc *= 0.7
    put(kind, xy, RNG.uniform(0, 360), sc)
    placed_xy.append(xy.tolist())
    # undergrowth around it
    for k in range(int(RNG.integers(0, 4))):
        q = xy + RNG.normal(0, 2.5, 2)
        if not on_road(q, 0.5) and dist_to_buildings(q) > 0.5:
            put(str(RNG.choice(["shrub", "weed", "grass"])), q, RNG.uniform(0, 360), RNG.uniform(0.6, 1.1))
# low scrub / grass tufts scattered on bare open ground
for r, c in cand[1:: 23]:
    xy = np.array([(c + 0.5) * RES, (r + 0.5) * RES])
    if bad_area(xy) or RNG.random() > 0.5:
        continue
    put(str(RNG.choice(["grass", "grass", "weed", "nettle"])), xy, RNG.uniform(0, 360), RNG.uniform(0.7, 1.3))

# bougainvillea over the campus wall and some compound corners
for run in PLAN.get("walls", []):
    Q = np.asarray(run, float)
    for k in range(0, len(Q), int(RNG.integers(18, 30))):
        put("bougainvillea", Q[k] + RNG.normal(0, 0.2, 2), RNG.uniform(0, 360), RNG.uniform(0.9, 1.3), behind_wall=True)

out = {"note": "element 7 placements (Blender metres). z is resolved in Blender (footpath / road surface or element-1 ground).",
       "placements": P, "pole_chains": poles_by_run}
json.dump(out, open(os.path.join(D7, "placements.json"), "w"))
from collections import Counter  # noqa: E402
cnt = Counter(p["type"] for p in P)
print(len(P), dict(cnt))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
fig, ax = plt.subplots(figsize=(14, 14), dpi=100)
ax.imshow(ROAD, origin="lower", extent=(0, 1400, 0, 1400), cmap="Greys", alpha=0.5)
for q in LQ:
    ax.fill(*np.vstack([q, q[:1]]).T, color="#c08060", alpha=0.6, lw=0)
col = {"tree_rain": "darkgreen", "tree_neem": "green", "tree_gulmohar": "olive", "palm_a": "lime", "palm_b": "lime",
       "lamp_main": "orange", "lamp_median": "red", "epole": "black", "bench": "blue", "bus_shelter": "magenta"}
for p in P:
    if p["type"] in col:
        ax.plot(*p["xy"], ".", color=col[p["type"]], ms=3)
ax.set_xlim(0, 1400)
ax.set_ylim(0, 1400)
ax.set_title("element 7 placements: trees (greens), lamps (orange / red), poles (black), benches, shelters")
fig.savefig(os.path.join(D7, "plan.png"), bbox_inches="tight")
