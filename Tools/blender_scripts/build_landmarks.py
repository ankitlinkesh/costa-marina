"""Build every hand-modelled landmark listed in landmark_models.json (written by the tiler) into FBX files.

Run headless:  blender -b --factory-startup --python build_landmarks.py -- <landmark_models.json> <out_dir>
Each placement carries builder (module lm_<builder>), asset, materials, length_m, width_m, height_m (the real footprint and OSM height).
"""
import importlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lm_common  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
plan = json.load(open(args[0], encoding="utf-8"))["models"]
out_dir = args[1]
os.makedirs(out_dir, exist_ok=True)
for p in plan:
    lm_common.reset(seed=p["osm_id"] % 100000)
    mod = importlib.import_module("lm_" + p["builder"])
    mod.build(p["length_m"], p["width_m"], p.get("height_m"), **p.get("opts", {}))
    nv, nf = lm_common.export(p["asset"], os.path.join(out_dir, p["asset"] + ".fbx"), n_slots=len(p["materials"]))
    print("LANDMARK_OK %s verts=%d faces=%d L=%.1f W=%.1f" % (p["asset"], nv, nf, p["length_m"], p["width_m"]))
