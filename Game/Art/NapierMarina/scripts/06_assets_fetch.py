"""Download the CC0 Poly Haven textures and models used by elements 6 (buildings) and 7 (dressing).

Run: python -I scripts/06_assets_fetch.py [6|7|all]
Textures -> textures/<asset>/<asset>_<map>_2k.jpg (+ _info.json), the same layout as elements 1-4.
Models   -> assets/polyhaven/<asset>/<asset>_2k.blend + textures/ (Poly Haven's own .blend with its 2k texture set),
            _info.json = Poly Haven metadata (authors, licence CC0, polycount).
Every asset is logged in textures/SOURCES.md by hand (elements 6 / 7 sections).
"""
import json
import os
import sys
import time
import urllib.request

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TEX = os.path.join(ART, "textures")
ASSETS = os.path.join(ART, "assets", "polyhaven")
UA = {"User-Agent": "ProjectA-asset-fetch/1.0"}
MAPS = {"diff": "Diffuse", "nor_gl": "nor_gl", "rough": "Rough", "disp": "Displacement"}

TEX6 = ["painted_plaster_wall", "peeling_painted_wall", "blue_plaster_weathered", "plaster_grey_04", "painted_metal_shutter",
        "rusted_shutter", "large_red_bricks", "rusty_corrugated_iron", "beige_wall_001", "red_plaster_weathered",
        "concrete_floor_worn_001", "rough_plaster_broken"]
MOD6 = ["exterior_aircon_unit", "large_iron_gate", "utility_box_01", "modular_metal_gutter"]
TEX7 = []
MOD7 = ["street_lamp_01", "metal_trash_can", "plastic_crate_01", "plastic_crate_02", "plastic_crate_03", "Barrel_01",
        "barrel_03", "wooden_crate_01", "wooden_crate_02", "cardboard_box_01", "trashbag", "plastic_monobloc_chair_01",
        "cement_bag", "concrete_road_barrier", "modular_electricity_poles", "modular_electric_cables", "jacaranda_tree",
        "tree_small_02", "island_tree_02", "shrub_01", "shrub_02", "shrub_03", "shrub_04", "weed_plant_02", "nettle_plant",
        "grass_bermuda_01", "potted_plant_01", "potted_plant_02", "planter_pot_clay", "wooden_stool_01", "bananas",
        "utility_box_02", "pachira_aquatica_01", "painted_wooden_bench"]


def get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                return r.read()
        except Exception as e:  # noqa
            print("retry", i, url, e, flush=True)
            time.sleep(4 + 6 * i)
    raise RuntimeError("failed " + url)


def fetch_texture(a):
    d = os.path.join(TEX, a)
    os.makedirs(d, exist_ok=True)
    info = json.loads(get(f"https://api.polyhaven.com/info/{a}"))
    files = json.loads(get(f"https://api.polyhaven.com/files/{a}"))
    json.dump({"info": info}, open(os.path.join(d, "_info.json"), "w"), indent=1)
    for short, key in MAPS.items():
        if key not in files:
            print("  missing map", a, key)
            continue
        out = os.path.join(d, f"{a}_{short}_2k.jpg")
        if not os.path.exists(out):
            open(out, "wb").write(get(files[key]["2k"]["jpg"]["url"]))
    print("TEX", a, info.get("authors"), info.get("dimensions"), flush=True)


def fetch_model(a):
    d = os.path.join(ASSETS, a)
    os.makedirs(d, exist_ok=True)
    info = json.loads(get(f"https://api.polyhaven.com/info/{a}"))
    files = json.loads(get(f"https://api.polyhaven.com/files/{a}"))
    json.dump({"info": info}, open(os.path.join(d, "_info.json"), "w"), indent=1)
    b = files["blend"]["2k"]["blend"]
    out = os.path.join(d, os.path.basename(b["url"]))
    if not os.path.exists(out):
        open(out, "wb").write(get(b["url"]))
    for rel, f in b.get("include", {}).items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if not os.path.exists(p):
            open(p, "wb").write(get(f["url"]))
    print("MODEL", a, info.get("authors"), "polycount", info.get("polycount"), flush=True)


which = sys.argv[1] if len(sys.argv) > 1 else "all"
if which in ("6", "all"):
    for a in TEX6:
        fetch_texture(a)
    for a in MOD6:
        fetch_model(a)
if which in ("7", "all"):
    for a in TEX7:
        fetch_texture(a)
    for a in MOD7:
        fetch_model(a)
print("done")
