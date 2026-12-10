"""Write data/08_vehicles/vehicles.json: one record per library vehicle (source, licence, ids, size, tris, textures,
wheels, plates, brand likeness, placement counts).  python -I scripts/08_vehicles_json.py
Inputs: data/08_vehicles/blendkit_assets.json, library_report.json, master_report.json (if present).
"""
import json
import os

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
D8 = os.path.join(ART, "data", "08_vehicles")
BKM = json.load(open(os.path.join(D8, "blendkit_assets.json")))
REP = json.load(open(os.path.join(D8, "library_report.json")))
MR = json.load(open(os.path.join(D8, "master_report.json"))) if os.path.exists(os.path.join(D8, "master_report.json")) else {}
BASE = {"nexon": "266af5fb-dbd5-40e7-94c6-f780c6158231", "veloster": "1dcca4af-6e33-4225-8103-aee2ddf21cb1",
        "camry": "113a1553-9cbc-4d8a-a90c-3555a5da0e73", "taxi_escape": "222f3511-34c3-4dee-bf5d-298cc0091434",
        "landcruiser": "d3613434-6921-4062-b469-441363eba17d", "volvo_s90": "b501e06a-f9fa-47b3-a164-de6300c64ac9",
        "sedan_generic": "d3d94329-838b-46c3-9cc1-1e07c4c7b705", "q3": "b6b859bd-dc4b-4700-990e-0a95115cffca",
        "pickup": "29d62e78-8db8-4d19-bb24-074fae2879c7", "jeep": "64f4b558-8ee7-4084-88e8-daeef765774e",
        "hatch_old": "c92c4d1a-02b6-49c2-85f2-00c43497e6fa", "moto_gd110": "138473a4-c09a-437f-969f-2a0d471e5334",
        "moto_classic": "b2ae0375-fa27-4a27-a87a-a41b068404e0", "scooter_vespa": "0281b953-76d9-4b75-a239-957492987f29"}
PLAYER = {"nexon": "best player-car candidate: Indian compact SUV, clean topology, 4 wheels + 4 brake parts as separate objects",
          "sedan_generic": "second candidate: unbranded design (no trademark issue), wheels separate, very heavy (2.8M tris)"}
out = []
for key, r in REP.items():
    rec = {"key": key, "collection": "VH_" + key, "class": r["class"], "size_m": r["size_m"], "tris": r["tris"],
           "objects": r["objects"], "texture_count": r["textures"], "texture_max_px": r["texture_max"],
           "wheels_separate_objects": r["wheel_objects"] >= 4, "wheel_objects": r["wheel_names"], "plates": r["plates"],
           "brand_likeness": r["brand_likeness"], "brand_review": "real-brand likeness: needs review before release"
           if r["brand_likeness"] else None, "scale_applied": r["scale_applied"], "source_file": r["source"],
           "player_car": PLAYER.get(key)}
    if key == "covered_car":
        rec.update(source="Poly Haven", name="Covered Car", licence="CC0", url="https://polyhaven.com/a/covered_car",
                   asset_id="covered_car")
    else:
        m = BKM[BASE[key]]
        rec.update(source="BlendKit", name=m["name"], author=m["author"], licence="BlendKit Royalty Free"
                   if m["licence"] == "royalty_free" else m["licence"], url=m["url"], asset_base_id=m["asset_base_id"],
                   asset_id=m["asset_id"])
    rec["placed"] = {role: c.get(key, 0) for role, c in MR.get("counts", {}).items()}
    out.append(rec)
json.dump(out, open(os.path.join(D8, "vehicles.json"), "w"), indent=1)
print(len(out), "vehicles")
