"""Element 6 camera set -> data/06_buildings/cameras.json (read by 06_buildings_build.py and 07_dressing_build.py)

Run: python -I scripts/06_buildings_cameras.py
Eye positions come from the element-3 alignments (footpaths) and the element-6 lots (close-ups), so they follow the data.
"""
import json
import math
import os

import numpy as np

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LAY = json.load(open(os.path.join(ART, "data", "03_roads", "layout.json")))
PLAN = json.load(open(os.path.join(ART, "data", "06_buildings", "plan.json")))
J = {j["name"]: np.array(j["xy"]) for j in LAY["junctions"]}


def al_point(name, target_xy):
    P = np.asarray(LAY["alignments"][name]["P"], float)
    i = int(np.argmin(np.hypot(*(P - target_xy).T)))
    i1 = min(i + 4, len(P) - 1)
    i0 = max(i - 4, 0)
    t = P[i1] - P[i0]
    t /= np.linalg.norm(t)
    return P[i], t, np.array([-t[1], t[0]])          # point, tangent, left normal


cams = []
# (a) Kamarajar Salai, west footpath north of Anna Square, looking south along the road: campus wall, colonial blocks,
# the junction with Wallajah Road
p, t, nl = al_point("K", np.array([545.0, 545.0]))
eye = p + nl * 14.8
if eye[0] > p[0]:
    eye = p - nl * 14.8
south = t if t[1] < 0 else -t
eye = eye - (eye - p) / np.linalg.norm(eye - p) * 1.4          # stay on the footpath, clear of the campus wall
cams.append({"name": "CAM_a_kamarajar_eye", "eye": eye.tolist(), "target": (eye + south * 60 + np.array([-10.0, 0])).tolist() + [None],
             "lens": 26})
# (b) Wallajah Road at the Victoria Hostel Rd / Adams St crossroads, south footpath, looking west along the shops
jw = J["J_WALLW"]
p, t, nl = al_point("WALL", jw + np.array([28.0, 0.0]))
side = nl if nl[1] < 0 else -nl
eye = p + side * 9.5
tgt = jw + np.array([-90.0, 10.0])
cams.append({"name": "CAM_b_wallajah_junction", "eye": eye.tolist(), "target": tgt.tolist() + [None], "lens": 24})
# (c) side street: the RES2 residential link off Wallajah Road (6-7 m lane between the blocks), looking along it
P = np.asarray(LAY["alignments"]["RES2"]["P"], float)
i = min(len(P) - 1, int(len(P) * 0.25))
t = P[min(i + 6, len(P) - 1)] - P[i]
t /= np.linalg.norm(t)
nl = np.array([-t[1], t[0]])
eye = P[i] + nl * 1.2                      # just left of the lane centre line (left-hand traffic)
cams.append({"name": "CAM_c_side_street", "eye": eye.tolist(), "target": (eye + t * 40).tolist() + [None], "lens": 24})
# (d) high oblique from over the beach (south-east) across Kamarajar Salai, Wallajah Road and the campus
cams.append({"name": "CAM_d_high_oblique", "eye": [720.0, -40.0], "z_abs": 170.0, "target": [230.0, 380.0, 0.0], "lens": 30})
# (e, f) close-ups on a Wallajah Road shop row (the frontage lot nearest to a point on the north side west of J_WALLW)
shops = [l for l in PLAN["lots"] if l["style"] == "shop" and l["kind"] == "front" and l["road"] == "WALL"]


def lot_frame(l):
    q = np.array(l["quad"], float)
    p0, p1, p3 = q[0], q[1], q[3]
    t = (p1 - p0) / np.linalg.norm(p1 - p0)
    n = (p3 - p0) / np.linalg.norm(p3 - p0)
    return (p0 + p1) / 2, t, n, np.linalg.norm(p1 - p0)


best = min(shops, key=lambda l: np.hypot(*(np.mean(l["quad"], axis=0) - (jw + np.array([-55.0, 25.0])))))
c, t, n, w = lot_frame(best)
eye = c - n * 6.8 + t * 2.0
cams.append({"name": "CAM_e_shopfront_closeup", "eye": eye.tolist(), "target": (c + n * 0.5 - t * 1.0).tolist() + [None],
             "lens": 28, "target_dz": 1.0, "lot": best["id"]})
best2 = min(shops, key=lambda l: np.hypot(*(np.mean(l["quad"], axis=0) - (jw + np.array([-95.0, -22.0])))))
c, t, n, w = lot_frame(best2)
eye = c - n * 8.0 - t * 2.0
cams.append({"name": "CAM_f_facade_detail", "eye": eye.tolist(), "target": (c + n * 0.3).tolist() + [None], "lens": 45,
             "target_dz": 6.5, "lot": best2["id"]})
# (g) rooftops: elevated view over the Adams Street blocks
cams.append({"name": "CAM_g_rooftops", "eye": [40.0, 205.0], "z_abs": 30.0, "target": [115.0, 335.0, 6.0], "lens": 32})
# (h) colonial campus block from the Wallajah Road side
col = [l for l in PLAN["lots"] if l["style"] == "colonial"]
if col:
    l = min(col, key=lambda l: np.mean(l["quad"], axis=0)[1])
    c, t, n, w = lot_frame(l)
    eye = c - n * 26.0 + t * 6.0
    cams.append({"name": "CAM_h_colonial", "eye": eye.tolist(), "target": c.tolist() + [None], "lens": 28, "target_dz": 6.0,
                 "lot": l["id"]})
json.dump(cams, open(os.path.join(ART, "data", "06_buildings", "cameras.json"), "w"), indent=1)
for c in cams:
    print(c["name"], [round(v, 1) for v in c["eye"]])
