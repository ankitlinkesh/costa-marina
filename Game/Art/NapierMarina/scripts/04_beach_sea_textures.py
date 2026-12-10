"""Download the CC0 Poly Haven textures for element 4 (beach and sea) into textures/<asset>/ (2k JPG + _info.json).

Run: python -I 04_beach_sea_textures.py
Sources are recorded in textures/SOURCES.md (element 4 section).
"""
import json
import os
import urllib.request

TEX = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "textures"))
UA = {"User-Agent": "ProjectA-texture-fetch/1.0"}
ASSETS = ["bark_willow_02", "weathered_planks"]
          
MAPS = {"diff": "Diffuse", "nor_gl": "nor_gl", "rough": "Rough", "disp": "Displacement"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


for a in ASSETS:
    d = os.path.join(TEX, a)
    os.makedirs(d, exist_ok=True)
    info = json.loads(get(f"https://api.polyhaven.com/info/{a}"))
    files = json.loads(get(f"https://api.polyhaven.com/files/{a}"))
    json.dump({"info": info}, open(os.path.join(d, "_info.json"), "w"), indent=1)
    for short, key in MAPS.items():
        if key not in files:
            print("missing", a, key)
            continue
        f = files[key]["2k"]["jpg"]
        out = os.path.join(d, f"{a}_{short}_2k.jpg")
        if not os.path.exists(out):
            open(out, "wb").write(get(f["url"]))
    print(a, info.get("authors"), info.get("dimensions"), flush=True)
