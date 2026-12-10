"""Step 3 surface upgrade: download the CC0 PBR sets used in Unreal (data/cc0_surfaces.json) into textures/cc0/<asset>/ and derive
the road decal textures into textures/cc0/_decals/.

Run: python -I cc0_fetch.py      (needs numpy + Pillow; idempotent, files already present are kept)
Surface sets: Poly Haven 2k JPG, saved as <asset>_BC/_N/_R.jpg (OpenGL normal) so the UE importer's texture() picks compression from the suffix.
Decal textures (1k): crack = Poly Haven cracked_concrete's crack lines (from its displacement) in dark asphalt tone; patch = ambientCG AsphaltDamage001 (colour +
opacity); oil stain and tyre-wear = blobs whose edges and grain come from asphalt_02. Sources: DATA_SOURCES_AND_LICENSING.md.
"""
import hashlib
import io
import json
import os
import urllib.request
import zipfile

import numpy as np
from PIL import Image, ImageFilter

CC0 = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "textures", "cc0"))
UA = {"User-Agent": "texture-fetch/1.0"}
PH_SETS = {"asphalt_02": "2k", "patterned_concrete_pavers": "2k", "concrete_pavers_02": "2k", "concrete": "2k", "park_dirt": "2k",
           "dense_sand": "2k", "painted_plaster_wall": "2k", "cracked_concrete": "1k"}
MAPS = {"BC": "Diffuse", "N": "nor_gl", "R": "Rough"}
ACG = {"AsphaltDamage001": "1K-JPG"}
CRACK_T, CRACK_W = 0.02, 0.03            # displacement high-pass above which a pixel is crack


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
        return r.read()


def polyhaven(a, res):
    d = os.path.join(CC0, a)
    os.makedirs(d, exist_ok=True)
    files = json.loads(get(f"https://api.polyhaven.com/files/{a}"))
    maps = dict(MAPS, D="Displacement") if a == "cracked_concrete" else MAPS
    for k, key in maps.items():
        out = os.path.join(d, f"{a}_{k}.jpg")
        if os.path.exists(out):
            continue
        f = files[key][res]["jpg"]
        data = get(f["url"])
        if hashlib.md5(data).hexdigest() != f["md5"]:
            raise RuntimeError("md5 mismatch " + f["url"])
        open(out, "wb").write(data)
    if not os.path.exists(os.path.join(d, "_info.json")):
        json.dump({"source": f"https://polyhaven.com/a/{a}", "licence": "CC0", "info": json.loads(get(f"https://api.polyhaven.com/info/{a}"))},
                  open(os.path.join(d, "_info.json"), "w"), indent=1)
    print(a, "ok", flush=True)


def ambientcg(a, attr):
    d = os.path.join(CC0, a)
    os.makedirs(d, exist_ok=True)
    if any(f.lower().endswith(".jpg") for f in os.listdir(d)):
        return
    z = zipfile.ZipFile(io.BytesIO(get(f"https://ambientcg.com/get?file={a}_{attr}.zip")))
    for n in z.namelist():                                  # images only, flat names
        if n.lower().endswith((".jpg", ".png")) and "/" not in n and "\\" not in n:
            open(os.path.join(d, n), "wb").write(z.read(n))
    json.dump({"source": f"https://ambientcg.com/view?id={a}", "licence": "CC0", "file": f"{a}_{attr}.zip"},
              open(os.path.join(d, "_info.json"), "w"), indent=1)
    print(a, "ok", sorted(os.listdir(d)), flush=True)


def img(p, size=1024, mode="RGB"):
    return np.asarray(Image.open(p).convert(mode).resize((size, size), Image.LANCZOS), np.float32) / 255.0


def blur(a, r):
    return np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255.0


def save(name, bc, alpha, n=None, r=None):
    d = os.path.join(CC0, "_decals")
    os.makedirs(d, exist_ok=True)
    s = bc.shape[0]
    rgba = np.dstack([bc, alpha]) if bc.ndim == 3 else np.dstack([bc, bc, bc, alpha])
    Image.fromarray((np.clip(rgba, 0, 1) * 255).astype(np.uint8), "RGBA").save(os.path.join(d, f"T_NMD_{name}_BC.png"))
    n = np.dstack([np.full((s, s), .5), np.full((s, s), .5), np.ones((s, s))]) if n is None else n
    Image.fromarray((np.clip(n, 0, 1) * 255).astype(np.uint8), "RGB").save(os.path.join(d, f"T_NMD_{name}_N.png"))
    r = np.full((s, s), .8) if r is None else r
    Image.fromarray((np.clip(r, 0, 1) * 255).astype(np.uint8), "L").save(os.path.join(d, f"T_NMD_{name}_R.png"))
    print("decal", name, "alpha mean %.3f" % alpha.mean(), flush=True)


def radial(s, power=2.0):
    y, x = np.mgrid[-1:1:s * 1j, -1:1:s * 1j]
    return np.clip(1 - np.hypot(x, y), 0, 1) ** (1 / power), np.hypot(x, y)


def decals():
    s = 1024
    fade, rr = radial(s)
    # crack network: the narrow lows of cracked_concrete's displacement, coloured as dirty dark asphalt
    cc = os.path.join(CC0, "cracked_concrete")
    disp = img(os.path.join(cc, "cracked_concrete_D.jpg"), s, "L")
    hp = blur(disp, 4) - disp
    crack = np.clip((hp - CRACK_T) / CRACK_W, 0, 1) * np.clip((1 - rr) * 2.5, 0, 1)
    bc = np.dstack([0.06 + 0.1 * img(os.path.join(cc, "cracked_concrete_BC.jpg"), s, "L")] * 3)
    save("Crack", bc, crack, img(os.path.join(cc, "cracked_concrete_N.jpg"), s), np.full((s, s), 0.9))
    # patch repair: AsphaltDamage001 as is (its opacity map is the patch outline)
    ad = os.path.join(CC0, "AsphaltDamage001")
    pick = lambda key: os.path.join(ad, next(f for f in os.listdir(ad) if key in f))
    save("Patch", img(pick("_Color"), s), img(pick("_Opacity"), s, "L"), img(pick("_NormalGL"), s), img(pick("_Roughness"), s, "L"))
    # oil stain / tyre wear: soft blobs, edges broken up by asphalt_02's low-frequency tone, grain from its fine detail
    asp = img(os.path.join(CC0, "asphalt_02", "asphalt_02_BC.jpg"), s, "L")
    low = np.asarray(Image.fromarray(asp, "F").resize((12, 12), Image.BOX).resize((s, s), Image.BICUBIC), np.float32)   # float: 8-bit blur banded
    low = (low - low.mean()) / (low.std() + 1e-6)
    grain = np.clip(asp / asp.mean(), 0, 2)
    stain = np.clip((1 - rr + 0.1 * low - 0.3) * 3, 0, 1) * np.clip(0.55 + 0.45 * grain, 0, 1)
    save("OilStain", np.full((s, s, 3), [0.12, 0.115, 0.105]), stain, r=np.full((s, s), 0.3))
    wear = np.clip((1 - rr + 0.1 * low - 0.1) * 2, 0, 1) * np.clip(0.4 + 0.6 * grain, 0, 1) * 0.8
    save("TyreWear", np.full((s, s, 3), [0.2, 0.195, 0.19]), wear, r=np.full((s, s), 0.5))


if __name__ == "__main__":
    for a, res in PH_SETS.items():
        polyhaven(a, res)
    for a, attr in ACG.items():
        ambientcg(a, attr)
    decals()
