"""Step 4 grass: scatter grass clump positions on the designed lawns with a fixed seed -> data/grass_points.json
(read by Game/Scripts/nm_grass.py, which drops each point onto the terrain with a line trace, keeps it only where the first hit is an
NM_TERRAIN tile (so never on roads, footpaths, buildings, sand or water) and places HISM instances tagged NM_GRASS).

Run: C:/AI/Miniforge3/envs/projecta-geo/python.exe -I grass_plan.py
Inputs: data/01_ground/masks_a.png (B = designed grass weight, R + G = sand: no grass, 1 m/px, row 0 = north, x/y = col/row - 150 m margin),
data/01_ground/height.npy (terrain z, row 0 = south), data/06_buildings/surfaces.npz (road / footpath / median triangles, slice-local m), data/01_ground/features.json (OSM road centrelines).
Density: clumps per m2 * grass weight, highest along the roads the player drives (verges) and falling off away from them, so the instance
count stays near the budget. Output rows: [x, y, z_m (designed terrain, trace start reference), yaw_deg, scale, variant].
"""
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

D = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
SEED = 20261209
M = 150                       # raster margin (m), as 01_ground_design.py
NEAR, FAR = 20.0, 70.0        # metres from the nearest drivable road: full density inside NEAR, FAR_DENSITY beyond FAR
NEAR_DENSITY, FAR_DENSITY = 1.2, 0.15   # clumps per m2 at grass weight 1
DRIVABLE = {"primary", "primary_link", "secondary", "tertiary", "tertiary_link", "residential", "service"}
VARIANTS = 3                  # SM_NM_GrassClump_0..2 (scripts/grass_clump.py)

ma = np.flipud(np.asarray(Image.open(os.path.join(D, "01_ground", "masks_a.png"))).astype(np.float32) / 255.0)  # row 0 = south
g, sand = ma[..., 2], ma[..., 0] + ma[..., 1]       # grass weight; dry + wet sand (the designed tufts on the old beach sand stay bare here)
z = np.load(os.path.join(D, "01_ground", "height.npy")).astype(np.float32)
assert g.shape == z.shape, (g.shape, z.shape)
n = g.shape[0]
size = n - 1 - 2 * M          # 1400 m slice

# hard surfaces on a 1 m grid: no grass on them (+0.5 m), and the road distance for the density falloff
surf = np.load(os.path.join(D, "06_buildings", "surfaces.npz"))
hard = np.zeros((n, n), bool)
road = np.zeros((n, n), bool)
for k in surf.files:
    tri = surf[k].astype(np.float64)
    if not len(tri):
        continue
    for w in (np.array([1, 1, 1]) / 3, np.array([.6, .2, .2]), np.array([.2, .6, .2]), np.array([.2, .2, .6]), [1, 0, 0], [0, 1, 0], [0, 0, 1]):
        p = np.einsum("j,ijk->ik", np.asarray(w, float), tri[:, :, :2])
        c = np.clip(np.round(p).astype(int) + M, 0, n - 1)
        hard[c[:, 1], c[:, 0]] = True
hard = ndi.binary_dilation(hard, iterations=1)
for r in json.load(open(os.path.join(D, "01_ground", "features.json"), encoding="utf-8"))["roads"]:
    if r["highway"] in DRIVABLE:
        for (ax_, ay_), (bx_, by_) in zip(r["pts"][:-1], r["pts"][1:]):      # centreline sampled every 0.5 m
            k = max(2, int(np.hypot(bx_ - ax_, by_ - ay_) * 2))
            c = np.clip(np.round(np.stack([np.linspace(ax_, bx_, k), np.linspace(ay_, by_, k)], 1)).astype(int) + M, 0, n - 1)
            road[c[:, 1], c[:, 0]] = True
dist = ndi.distance_transform_edt(~road)
t = np.clip((dist - NEAR) / (FAR - NEAR), 0, 1)
density = NEAR_DENSITY + (FAR_DENSITY - NEAR_DENSITY) * t
w = np.clip((g - 0.3) / 0.5, 0, 1)                 # weight 0.3 -> nothing, 0.8+ -> full
w[hard] = 0
w[sand > 0.25] = 0
inside = np.zeros_like(w, bool)
inside[M + 1:M + size, M + 1:M + size] = True
w[~inside] = 0

rng = np.random.default_rng(SEED)
lam = density * w                                  # expected clumps per 1 m cell
cnt = rng.poisson(lam)
rows, cols = np.nonzero(cnt)
reps = cnt[rows, cols]
rows, cols = np.repeat(rows, reps), np.repeat(cols, reps)
x = cols - M + rng.uniform(-0.5, 0.5, len(cols))
y = rows - M + rng.uniform(-0.5, 0.5, len(rows))
# designed height, bilinear (the trace in Unreal decides the final z)
fx, fy = x + M, y + M
x0, y0 = np.floor(fx).astype(int).clip(0, n - 2), np.floor(fy).astype(int).clip(0, n - 2)
ax, ay = fx - x0, fy - y0
zz = (z[y0, x0] * (1 - ax) * (1 - ay) + z[y0, x0 + 1] * ax * (1 - ay) + z[y0 + 1, x0] * (1 - ax) * ay + z[y0 + 1, x0 + 1] * ax * ay)
yaw = rng.uniform(0, 360, len(x))
scale = rng.uniform(0.75, 1.3, len(x)) * np.where(w[rows, cols] < 0.6, 0.8, 1.0)   # thinner, shorter grass at lawn edges
var = rng.integers(0, VARIANTS, len(x))
pts = [[round(float(a), 2), round(float(b), 2), round(float(c), 2), round(float(d), 1), round(float(e), 3), int(f)]
       for a, b, c, d, e, f in zip(x, y, zz, yaw, scale, var)]
assert all(0 <= p[0] <= size and 0 <= p[1] <= size for p in pts), "point outside the slice"
out = {"_doc": __doc__.split("\n")[0], "seed": SEED, "near_far_m": [NEAR, FAR], "density_near_far": [NEAR_DENSITY, FAR_DENSITY],
       "variants": VARIANTS, "count": len(pts), "points": pts}
with open(os.path.join(D, "grass_points.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, separators=(",", ":"))
print(f"grass points: {len(pts)} (lawn cells {(w > 0).sum()} m2, near-road share {(dist[rows, cols] < NEAR).mean():.2f})")
