"""Download the CC0 Poly Haven models used by element 8 (vehicles): python -I scripts/08_polyhaven_fetch.py
Same layout as scripts/06_assets_fetch.py: assets/polyhaven/<asset>/<asset>_<res>.blend + textures/ + _info.json.
"""
import json
import os
import time
import urllib.request

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ASSETS = os.path.join(ART, "assets", "polyhaven")
UA = {"User-Agent": "ProjectA-asset-fetch/1.0"}
MOD8 = {"covered_car": "4k"}


def get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
                return r.read()
        except Exception as e:  # noqa
            print("retry", i, url, e, flush=True)
            time.sleep(4 + 6 * i)
    raise RuntimeError("failed " + url)


for a, res in MOD8.items():
    d = os.path.join(ASSETS, a)
    os.makedirs(d, exist_ok=True)
    info = json.loads(get(f"https://api.polyhaven.com/info/{a}"))
    files = json.loads(get(f"https://api.polyhaven.com/files/{a}"))
    json.dump({"info": info}, open(os.path.join(d, "_info.json"), "w"), indent=1)
    b = files["blend"][res]["blend"]
    out = os.path.join(d, os.path.basename(b["url"]))
    if not os.path.exists(out):
        open(out, "wb").write(get(b["url"]))
    for rel, f in b.get("include", {}).items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if not os.path.exists(p):
            open(p, "wb").write(get(f["url"]))
    print("MODEL", a, res, info.get("authors"), "polycount", info.get("polycount"), flush=True)
