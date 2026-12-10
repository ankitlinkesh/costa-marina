"""Element 5 (landmarks): dump the real OSM footprints / plots around the four landmarks (slice-local metres).

Run: C:/AI/Miniforge3/envs/projecta-geo/python.exe scripts/05_landmarks_footprints.py
Writes data/05_landmarks/osm_dump.json (every named / big building, landcover and POI near each landmark).
"""
import json
import os

import geopandas as gpd
from shapely import affinity

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
GPKG = os.path.normpath(os.path.join(ART, "..", "..", "..", "Data", "Processed", "osm", "chn_mah_proto.gpkg"))
E0, N0 = 4030200.0, 2805850.0
SITES = {"War Memorial": (718, 1226, 140), "Senate House": (425, 298, 140), "Chepauk Palace": (345, 130, 180),
         "Presidency College": (260, -372, 200)}
out = {}
for site, (cx, cy, r) in SITES.items():
    bb = (E0 + cx - r, N0 + cy - r, E0 + cx + r, N0 + cy + r)
    rec = []
    for layer in ("buildings", "landcover", "pois"):
        try:
            df = gpd.read_file(GPKG, layer=layer, bbox=bb)
        except Exception as e:
            print(layer, e)
            continue
        for _, row in df.iterrows():
            g = affinity.translate(row.geometry, -E0, -N0)
            nm = row.get("name")
            if layer == "buildings" and not nm and g.area < 150:
                continue
            props = {k: (v if isinstance(v, (int, float, str)) else str(v)) for k, v in row.items()
                     if k != "geometry" and v is not None and str(v) not in ("nan", "None", "")}
            rec.append({"layer": layer, "props": props, "area": round(g.area, 1), "centroid": [round(g.centroid.x, 1), round(g.centroid.y, 1)],
                        "wkt": g.simplify(0.05).wkt})
    out[site] = rec
    print("==", site, len(rec))
    for x in rec:
        if x["props"].get("name") or x["area"] > 800:
            print(f'  {x["layer"]:9s} {str(x["props"].get("name")):40s} area={x["area"]:8.0f} c={x["centroid"]} '
                  f'{ {k: v for k, v in x["props"].items() if k not in ("name",)} }'[:260])
json.dump(out, open(os.path.join(ART, "data", "05_landmarks", "osm_dump.json"), "w"), indent=1)
