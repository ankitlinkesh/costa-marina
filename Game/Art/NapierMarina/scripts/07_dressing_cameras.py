"""Element 7 close-up cameras -> data/07_dressing/cameras.json (the element-6 set is reused as well)

Run: python -I scripts/07_dressing_cameras.py   (after 07_dressing_plan.py)
"""
import json
import math
import os

import numpy as np

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PL = json.load(open(os.path.join(ART, "data", "07_dressing", "placements.json")))["placements"]
C6 = {c["name"]: c for c in json.load(open(os.path.join(ART, "data", "06_buildings", "cameras.json")))}


def of(kind, near):
    c = [p for p in PL if p["type"] == kind]
    return min(c, key=lambda p: math.hypot(p["xy"][0] - near[0], p["xy"][1] - near[1]))


def yawv(p):
    a = math.radians(p["yaw"])
    return np.array([math.cos(a), math.sin(a)])


cams = []
b = of("bench", (480.0, 60.0))
xy = np.array(b["xy"])
f = yawv(b)                         # bench yaw: local x along the bench
cams.append({"name": "CAM_k_promenade_furniture", "eye": (xy + f * 9.0 + np.array([f[1], -f[0]]) * 2.5).tolist(),
             "target": (xy - f * 6.0).tolist() + [None], "lens": 26, "target_dz": -0.3})
s = of("scooter", (110.0, 240.0))
xy = np.array(s["xy"])
cams.append({"name": "CAM_l_shop_clutter", "eye": (xy + np.array([3.5, -4.5])).tolist(), "target": xy.tolist() + [None],
             "lens": 30, "target_dz": -0.6})
e = of("epole", (120.0, 300.0))
xy = np.array(e["xy"])
t = yawv(e)
cams.append({"name": "CAM_m_pole_cables", "eye": (xy - t * 12.0 + np.array([-t[1], t[0]]) * 2.0).tolist(),
             "target": (xy + t * 20.0).tolist() + [None], "lens": 24, "target_dz": 3.0})
tr = [p for p in PL if p["type"] in ("tree_rain", "tree_neem") and p.get("guard")]
tp = min(tr, key=lambda p: math.hypot(p["xy"][0] - 150, p["xy"][1] - 230)) if tr else of("tree_neem", (150.0, 230.0))
xy = np.array(tp["xy"])
# eye 8 m from the tree, on a road / footpath cell (element-6 road mask) and outside every building lot
ROAD = np.load(os.path.join(ART, "data", "06_buildings", "road_mask.npy"))
from matplotlib import path as mpath  # noqa: E402
LOTP = [mpath.Path(np.array(l["quad"])) for l in json.load(open(os.path.join(ART, "data", "06_buildings", "plan.json")))["lots"]]
eye_n = None
for ang in range(0, 360, 15):
    e = xy + 8.0 * np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])
    r, c = int(e[1] / 0.5), int(e[0] / 0.5)
    if 0 <= r < ROAD.shape[0] and 0 <= c < ROAD.shape[1] and ROAD[r, c] and not any(p.contains_point(e) for p in LOTP):
        eye_n = e
        break
eye_n = eye_n if eye_n is not None else xy + np.array([7.0, -5.5])
cams.append({"name": "CAM_n_street_tree", "eye": eye_n.tolist(), "target": xy.tolist() + [None], "lens": 28, "target_dz": 0.8})
bs = of("bus_shelter", (505.0, 300.0))
xy = np.array(bs["xy"])
t = yawv(bs)
n = np.array([t[1], -t[0]])
cams.append({"name": "CAM_o_bus_shelter", "eye": (xy - n * 6.5 + t * 6.0).tolist(), "target": xy.tolist() + [None], "lens": 28,
             "target_dz": 0.2})
c = C6["CAM_b_wallajah_junction"]
cams.append({"name": "CAM_p_night_wallajah", "eye": c["eye"], "target": c["target"], "lens": c["lens"], "night": True})
m = of("lamp_median", (470.0, 120.0))
xy = np.array(m["xy"])
t = yawv(m)
cams.append({"name": "CAM_q_median_planting", "eye": (xy - t * 18.0 + np.array([-t[1], t[0]]) * 5.5).tolist(),
             "target": (xy + t * 10).tolist() + [None], "lens": 28, "target_dz": 0.5})
json.dump(cams, open(os.path.join(ART, "data", "07_dressing", "cameras.json"), "w"), indent=1)
for c in cams:
    print(c["name"], [round(v, 1) for v in c["eye"]])
