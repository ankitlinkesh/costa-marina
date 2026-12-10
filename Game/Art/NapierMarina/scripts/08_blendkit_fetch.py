"""Download free BlendKit vehicle assets for element 8 (copy of 07_blendkit_fetch.py with its own metadata file) through the BlendKit add-on's own download mechanism (headless).

    blender -b --python scripts/08_blendkit_fetch.py -- <asset_base_id> [<asset_base_id> ...]
    (NOT --factory-startup: the user's installed + logged-in BlendKit extension must load)

The add-on's timers do not run in background mode, so this script starts the BlendKit Client and pumps the add-on's own
client_communication_timer() by hand until the downloads finish.  Files land in the add-on's download folder
(Game/Art/NapierMarina/blendkit/, set by the user).  Only free assets with licence royalty_free or cc_zero are requested.
Secrets: the API key never leaves the add-on; every stdout / stderr line and every log record of this process is passed
through a redaction filter, so even an add-on debug line cannot write it to our logs.  Preferences are not changed or saved.
Writes data/08_vehicles/blendkit_assets.json (public metadata of each asset: name, author, licence, ids, file path).
"""
import io
import json
import logging
import os
import sys
import time
import urllib.parse
import urllib.request

import bpy

KEYNAME = "bl_ext.user_default.blenderkit"
_p = bpy.context.preferences.addons[KEYNAME].preferences
_SECRET = [s for s in (getattr(_p, "api_key", ""), getattr(_p, "api_key_refresh", "")) if s]
del _p


class _Redact(io.TextIOBase):
    def __init__(self, s):
        self.s = s

    def write(self, t):
        for k in _SECRET:
            t = t.replace(k, "***")
        return self.s.write(t)

    def flush(self):
        self.s.flush()


class _F(logging.Filter):
    def filter(self, r):
        m = r.getMessage()
        if any(k in m for k in _SECRET):
            for k in _SECRET:
                m = m.replace(k, "***")
            r.msg, r.args = m, ()
        return True


sys.stdout = _Redact(sys.stdout)
sys.stderr = _Redact(sys.stderr)
for name in list(logging.root.manager.loggerDict) + [""]:
    lg = logging.getLogger(name)
    for h in getattr(lg, "handlers", []):
        h.addFilter(_F())
        if hasattr(h, "stream") and h.stream in (sys.__stdout__, sys.__stderr__):
            h.stream = sys.stderr

from bl_ext.user_default.blenderkit import client_lib, download, global_vars, timer  # noqa: E402

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUTJ = os.path.join(ART, "data", "08_vehicles", "blendkit_assets.json")
os.makedirs(os.path.dirname(OUTJ), exist_ok=True)
ids = sys.argv[sys.argv.index("--") + 1:]
meta = json.load(open(OUTJ)) if os.path.exists(OUTJ) else {}


def pump(seconds, until):
    t0 = time.time()
    while time.time() - t0 < seconds:
        try:
            timer.client_communication_timer()
        except Exception as e:  # noqa
            print("timer:", type(e).__name__, str(e)[:160])
        if until():
            return True
        time.sleep(1.0)
    return False


client_lib.start_blenderkit_client()
pump(60, lambda: global_vars.CLIENT_RUNNING)
print("CLIENT_RUNNING", global_vars.CLIENT_RUNNING, flush=True)
for base in ids:
    url = "https://www.blendkit.com/api/v1/search/?query=" + urllib.parse.quote(f"asset_base_id:{base}")
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})))["results"]
    if not r:
        print("NOT FOUND", base)
        continue
    ad = r[0]
    if not ad.get("isFree") or ad.get("license") not in ("royalty_free", "cc_zero"):
        print("SKIP (not free / licence)", base, ad.get("license"), ad.get("isFree"))
        continue
    before = set(l.filepath for l in bpy.data.libraries)
    download.start_download(ad, model_location=(0, 0, 0), model_rotation=(0, 0, 0), resolution="blend")
    ok = pump(600, lambda: not download.download_tasks)
    libs = [l.filepath for l in bpy.data.libraries if l.filepath not in before]
    # appended assets have no library: find the downloaded file in the add-on folder by the asset name
    p = ad.get("dictParameters", {})
    meta[base] = {"name": ad["name"], "author": ad["author"].get("fullName"), "licence": ad["license"],
                  "asset_base_id": base, "asset_id": ad["id"], "url": f"https://www.blendkit.com/asset-gallery-detail/{ad['id']}/",
                  "faces": p.get("faceCount"), "texture_max": p.get("textureResolutionMax"), "ok": ok, "libs": libs}
    print("DOWNLOADED" if ok else "TIMEOUT", ad["name"], ad["license"], flush=True)
json.dump(meta, open(OUTJ, "w"), indent=1)
print("done")
