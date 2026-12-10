"""Integration checks on the generated prototype world. Skipped until the pipeline has run."""
import json

import pytest

from projecta_geo.config import GENERATED_DIR, PROCESSED_DIR

WORLD = "chn_mah_proto"
QA = PROCESSED_DIR / "qa" / f"{WORLD}_qa.json"
WORLD_JSON = GENERATED_DIR / "unreal" / WORLD / "world.json"

pytestmark = pytest.mark.skipif(not (QA.exists() and WORLD_JSON.exists()),
                                reason="run `pa.ps1 all` first to generate the prototype world")


def test_qa_passed():
    report = json.loads(QA.read_text(encoding="utf-8"))
    assert report["summary"]["overall"] == "passed", report["summary"]


def test_route_is_plausible():
    route = json.loads(QA.read_text(encoding="utf-8"))["checks"]["route"]
    # straight-line Marina Beach -> Shore Temple is ~49 km; road distance must exceed it but not absurdly
    assert 49 < route["length_km"] < 75


def test_world_manifest_complete():
    world = json.loads(WORLD_JSON.read_text(encoding="utf-8"))
    assert len(world["tiles"]) == 21
    for t in world["tiles"]:
        assert (GENERATED_DIR / "unreal" / WORLD / t["file"]).exists()
    for key in ("spawn", "destination"):
        lm = world["landmarks"][key]
        assert lm["found"] and lm["nearest_drivable_road"]["distance_m"] < 500
    assert world["attribution"]


def test_tile_schema():
    world = json.loads(WORLD_JSON.read_text(encoding="utf-8"))
    doc = json.loads((GENERATED_DIR / "unreal" / WORLD / "tiles" / "IN-L2-E0402-N0280.json").read_text(encoding="utf-8"))
    assert doc["alias"] == "IN-TN-CHN-008"
    for layer in ("roads", "buildings", "water_areas", "landcover", "waterways", "railways", "pois", "places"):
        assert layer in doc
    r = doc["roads"][0]
    for f in ("segment_id", "road_class", "lanes", "lanes_source", "surface", "connected_segments", "points_cm",
              "gameplay_tags", "mesh_ref"):
        assert f in r
    assert all(len(p) == 3 for p in r["points_cm"])
    b = doc["buildings"][0]
    assert b["height_source"] in ("tag", "levels_tag", "procedural")
    assert world["origin"]["unreal_axes"] == {"X": "East", "Y": "South", "Z": "Up"}
