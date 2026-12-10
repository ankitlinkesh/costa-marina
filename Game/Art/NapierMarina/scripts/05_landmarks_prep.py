"""Element 5 (landmarks): site prep in the geo env (slice-local metres, X east, Y north).

War Memorial: the traffic island = the connected non-road region around the memorial in element 6's cached road mask
(element 2/3 surfaces rasterised at 0.5 m), traced to a smoothed polygon; kerb-top heights sampled from element 3's
carriageway triangles along it.
Run: C:/AI/Miniforge3/envs/projecta-geo/python.exe scripts/05_landmarks_prep.py
Writes data/05_landmarks/sites.json and island_wm.png (check plot).
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import ndimage
from shapely import wkt
from shapely.geometry import Polygon, Point

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
D5 = os.path.join(ART, "data", "05_landmarks")
D6 = os.path.join(ART, "data", "06_buildings")
RES, NPX = 0.5, 2800
ROAD = np.load(os.path.join(D6, "road_mask.npy"))
S = np.load(os.path.join(D6, "surfaces.npz"))
DUMP = json.load(open(os.path.join(D5, "osm_dump.json")))
sites = {}

# ---------------------------------------------------------------- War Memorial island
lab, n = ndimage.label(~ROAD)
cx, cy = 718.75, 1227.08
L0 = lab[int(cy / RES), int(cx / RES)]
isl = lab == L0
print("island cells", isl.sum(), "area m2", isl.sum() * RES * RES)
_cs = plt.contour(np.pad(isl, 1).astype(float), levels=[0.5])
cont = max(_cs.allsegs[0], key=len)          # (x=col, y=row)
plt.close("all")
xy = (cont - 1 + 0.5) * RES
poly = Polygon(xy).buffer(0.0).simplify(0.12)
poly = poly.buffer(0.6, join_style=1).buffer(-0.6, join_style=1)        # smooth stair-steps of the raster
ring = np.asarray(poly.exterior.coords)[:-1]
# resample to ~0.5 m
seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.r_[ring, ring[:1]], axis=0), axis=1))]
ts = np.arange(0, seg[-1], 0.5)
rx = np.interp(ts, seg, np.r_[ring[:, 0], ring[0, 0]])
ry = np.interp(ts, seg, np.r_[ring[:, 1], ring[0, 1]])
ring = np.c_[rx, ry]
if Polygon(ring).exterior.is_ccw is False:
    ring = ring[::-1]
# kerb-top: nearest carriageway vertex z (road surface) per ring point; kerb height added in Blender
T = S["footpath"].reshape(-1, 3)          # the island-side 1.5 m paved verge (element 3)
sel = (np.abs(T[:, 0] - cx) < 120) & (np.abs(T[:, 1] - cy) < 120)
T = T[sel]
from scipy.spatial import cKDTree
kd = cKDTree(T[:, :2])
d, i = kd.query(ring, k=4)
print('verge vertex distance max', d[:, 0].max())
zr = (T[i, 2] * (1 / (d + 0.05))).sum(1) / (1 / (d + 0.05)).sum(1)
mem = [w for w in DUMP["War Memorial"] if w["props"].get("osm_id") == 15256242 and w["layer"] == "buildings"][0]
mp = np.asarray(Polygon(__import__("shapely").wkt.loads(mem["wkt"]).exterior.coords)[:-1]) if False else \
    np.asarray(__import__("shapely").wkt.loads(mem["wkt"]).exterior.coords)[:-1]
e = mp[1] - mp[0]
ang = float(np.degrees(np.arctan2(e[1], e[0])))
sites["War Memorial"] = {"island_ring": ring.round(3).tolist(), "road_z": zr.round(3).tolist(),
                         "memorial_footprint": mp.round(3).tolist(), "memorial_centre": mp.mean(0).round(3).tolist(),
                         "memorial_rot_deg": round(ang, 2), "island_area": round(Polygon(ring).area, 1),
                         "road_z_range": [float(zr.min()), float(zr.max())]}
print("ring pts", len(ring), "area", Polygon(ring).area, "road z", zr.min(), zr.max(), "memorial rot", ang,
      "fp side", np.linalg.norm(e))
fig, ax = plt.subplots(figsize=(8, 10))
ax.imshow(ROAD[2200:2700, 1300:1600], origin="lower", extent=(650, 800, 1100, 1350), cmap="Greys", alpha=0.4)
ax.plot(*np.r_[ring, ring[:1]].T, "r-")
ax.plot(*np.r_[mp, mp[:1]].T, "b-")
ax.set_aspect("equal")
fig.savefig(os.path.join(D5, "island_wm.png"), dpi=80)
json.dump(sites, open(os.path.join(D5, "sites.json"), "w"))
