"""Step 3 road decal pass: place crack / patch / oil-stain / tyre-wear decals on the carriageway with a fixed seed -> data/road_decals.json
(read by Game/Scripts/nm_road_decals.py, which spawns DBuffer DecalActors tagged NM_ROADDECALS).

Run: python -I road_decals_plan.py
Input: data/06_buildings/surfaces.npz "carriageway" (slice-local metres) + surfaces_log.txt (object order, to find the RD_asp_J_* junctions).
Every footprint (corners + edge midpoints) must lie on carriageway (0.5 m occupancy grid); decals sit on a plane fitted to the road around them,
projection depth = 0.25 m + the plane's rise over the half diagonal. Tyre wear only on approaches 8-40 m from a junction, along the road.
"""
import json
import math
import os

import numpy as np

D = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
SEED = 20261209
COUNTS = {"Crack": 110, "Patch": 50, "OilStain": 80, "TyreWear": 80}
CELL = 0.5

tri = np.load(os.path.join(D, "06_buildings", "surfaces.npz"))["carriageway"].astype(np.float64)
names, counts, sec = [], [], None
for line in open(os.path.join(D, "06_buildings", "surfaces_log.txt"), encoding="utf-8"):
    if line.startswith("## "):
        sec = line.split()[1].rstrip(":")
    elif sec == "carriageway":
        n, c = line.rsplit(" (", 1)
        names.append(n)
        counts.append(int(c.split()[0]))
assert sum(counts) == len(tri), "surfaces_log.txt does not match surfaces.npz"
obj = np.repeat(np.arange(len(names)), counts)
junction = np.array([n.startswith("RD_asp_J_") for n in names])[obj]
nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
area = np.linalg.norm(nrm, axis=1) / 2
keep = np.abs(nrm[:, 2]) > 0.9 * np.maximum(2 * area, 1e-9)          # top faces only (no skirts)
tri, obj, junction, area = tri[keep], obj[keep], junction[keep], area[keep]
cen = tri.mean(1)

lo = tri[:, :, :2].reshape(-1, 2).min(0) - 2
occ = np.zeros(tuple(((tri[:, :, :2].reshape(-1, 2).max(0) - lo) / CELL).astype(int) + 3), bool)
for pts in (cen[:, :2], tri[:, 0, :2], tri[:, 1, :2], tri[:, 2, :2], (tri[:, 0, :2] + tri[:, 1, :2]) / 2,
            (tri[:, 1, :2] + tri[:, 2, :2]) / 2, (tri[:, 2, :2] + tri[:, 0, :2]) / 2):
    ij = ((pts - lo) / CELL).astype(int)
    occ[ij[:, 0], ij[:, 1]] = True


def on_road(p):
    ij = ((np.asarray(p) - lo) / CELL).astype(int)
    if (ij < 0).any() or (ij >= occ.shape).any():
        return False
    return bool(occ[ij[:, 0], ij[:, 1]].all())


rng = np.random.default_rng(SEED)
jc = cen[junction][::max(1, junction.sum() // 3000)]
ok_wear = ~junction
if len(jc):
    dj = np.full(len(cen), 1e9)
    for k in range(0, len(cen), 20000):                             # nearest junction triangle, chunked
        dj[k:k + 20000] = np.sqrt(((cen[k:k + 20000, None, :2] - jc[None, :, :2]) ** 2).sum(-1)).min(1)
    ok_wear &= (dj > 8) & (dj < 40)


def local(p, o):
    """road axis (unit xy) and plane z = a x + b y + c from this object's triangles within 12 m"""
    sel = (obj == o) & (np.abs(cen[:, 0] - p[0]) < 12) & (np.abs(cen[:, 1] - p[1]) < 12)
    q = cen[sel]
    q = q[np.hypot(q[:, 0] - p[0], q[:, 1] - p[1]) < 12]
    w, v = np.linalg.eigh(np.cov((q[:, :2] - q[:, :2].mean(0)).T))
    A = np.c_[q[:, 0] - p[0], q[:, 1] - p[1], np.ones(len(q))]
    coef = np.linalg.lstsq(A, q[:, 2], rcond=None)[0]
    return v[:, 1], coef, w[1] / max(w[0], 1e-6)


SIZE = {"Crack": lambda: (rng.uniform(2.5, 4.0),) * 2, "Patch": lambda: (rng.uniform(1.2, 2.4), rng.uniform(1.5, 3.0)),
        "OilStain": lambda: (rng.uniform(0.6, 1.4),) * 2, "TyreWear": lambda: (rng.uniform(0.9, 1.2), rng.uniform(6.0, 10.0))}
out, placed = [], []
for kind, want in COUNTS.items():
    pool = np.flatnonzero(ok_wear) if kind == "TyreWear" else np.arange(len(tri))
    prob = area[pool] / area[pool].sum()
    got, tries = 0, 0
    while got < want and tries < want * 60:
        tries += 1
        t = pool[rng.choice(len(pool), p=prob)]
        r1, r2 = rng.random(2)
        if r1 + r2 > 1:
            r1, r2 = 1 - r1, 1 - r2
        p = tri[t, 0] + r1 * (tri[t, 1] - tri[t, 0]) + r2 * (tri[t, 2] - tri[t, 0])
        if any(math.hypot(p[0] - q[0], p[1] - q[1]) < (6.0 if k == kind else 1.5) for q, k in placed):
            continue
        axis, coef, aniso = local(p, obj[t])
        w, l = SIZE[kind]()
        if kind == "TyreWear":
            if aniso < 4:                                           # not clearly along a road
                continue
            ang = math.atan2(axis[1], axis[0])
        else:
            ang = rng.uniform(0, 2 * math.pi)
        u, v = np.array([math.cos(ang), math.sin(ang)]), np.array([-math.sin(ang), math.cos(ang)])
        fp = [p[:2] + su * l / 2 * u + sv * w / 2 * v for su in (-1, 0, 1) for sv in (-1, 0, 1)]
        if not on_road(fp):
            continue
        z = coef[2]
        depth = 0.25 + math.hypot(coef[0], coef[1]) * math.hypot(w, l) / 2
        # UE: X = x, Y = -y, so the slice angle maps to yaw = -ang; the decal's long side is its local Z (yaw applied after pitch -90)
        out.append({"type": kind, "xyz_m": [round(float(p[0]), 3), round(float(p[1]), 3), round(float(z), 3)],
                    "yaw_deg": round(-math.degrees(ang), 2), "width_m": round(w, 2), "length_m": round(l, 2), "depth_m": round(depth, 3)})
        placed.append((p, kind))
        got += 1
    print(kind, got, "placed of", want, "in", tries, "tries", flush=True)

json.dump({"seed": SEED, "source": "data/06_buildings/surfaces.npz carriageway", "decals": out}, open(os.path.join(D, "road_decals.json"), "w"), indent=0)
assert all(abs(d["xyz_m"][2]) < 60 for d in out) and len(out) >= 0.9 * sum(COUNTS.values()), "decal placement check failed"
print("decals", len(out), "->", os.path.join(D, "road_decals.json"))
