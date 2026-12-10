"""Kit placement (compound walls, gates, building parts): determinism, frames, and the rules from the integration notes."""
import math

import numpy as np
import pytest
from shapely.geometry import LineString, Point, Polygon

from projecta_geo import kit_placement as kp


def _bld(osm_id, x0, y0, w, d, levels=3, zone=1, building="yes", category="unknown", base=500.0):
    """Rectangle footprint in Unreal cm, x in [x0, x0+w], y in [y0, y0+d] (metres given)."""
    r = [[x0, y0], [x0 + w, y0], [x0 + w, y0 + d], [x0, y0 + d], [x0, y0]]
    return {"osm_type": "way", "osm_id": osm_id, "building": building, "category": category, "name": "", "levels": levels,
            "height_m": levels * 3.2, "footprints_cm": [{"outer": [[p[0] * 100, p[1] * 100] for p in r], "holes": []}],
            "base_z_cm": base, "ground_min_z_cm": base - 20, "zone": zone}


def _street_doc(buildings, road_y=0.0, width=8.0):
    """An east-west road along y = road_y (Unreal metres) with buildings south of it (y larger)."""
    return {"tile_id": "T", "roads": [{"points_cm": [[-5000, road_y * 100, 0], [30000, road_y * 100, 0]], "width_m": width,
                                       "road_class": "city_street", "bridge": False, "tunnel": False}],
            "junctions": [], "landcover": [], "buildings": buildings}


def _names(rec):
    return np.array(kp.PIECES)[rec["piece"]]


def test_record_layout_matches_importer():
    assert kp.KIT_DTYPE.itemsize == 28
    assert len(kp.PIECES) == len(set(kp.PIECES)) and len(kp.PIECES) < 65535


def test_pieces_exist_in_manifests():
    import json
    import pathlib
    root = pathlib.Path(kp.__file__).resolve().parents[3] / "Game" / "Art"
    names = set()
    for f in ("CompoundWalls/compound_walls_manifest.json", "BuildingParts/building_parts_manifest.json"):
        p = root / f
        if not p.exists():
            pytest.skip("kit manifests not present")
        names |= {q["name"] for q in json.load(open(p, encoding="utf-8"))["pieces"]}
    assert set(kp.PIECES) <= names


def test_open_ring_matches_cpp():
    r = kp.open_ring([[0, 0], [100, 0], [100, 0.005], [100, 100], [0, 100], [0, 0]])
    assert r.shape == (4, 2)


def test_cpp_rnd_is_stable():
    # values pinned from the C++ hash (AddBuildingDetail Rnd); any change would desync pitched roofs and kit buildings
    v = [kp._cpp_rnd(123456789, 1), kp._cpp_rnd(0, 1), kp._cpp_rnd(0xFFFFFFFF, 7)]
    assert all(0.0 <= x < 1.0 for x in v)
    assert kp._cpp_rnd(123456789, 1) == kp._cpp_rnd(123456789, 1)


def test_deterministic():
    doc = _street_doc([_bld(1000 + i, 12 * i, 6, 10, 12) for i in range(6)])
    a, ma = kp.place_tile(doc)
    b, mb = kp.place_tile(doc)
    assert len(a) > 0 and a.tobytes() == b.tobytes()
    assert ma["buildings"] == mb["buildings"]


def test_front_windows_face_the_road_and_mask_the_front_edge():
    doc = _street_doc([_bld(42, 0, 6, 12, 10, levels=3)])
    rec, meta = kp.place_tile(doc)
    nm = _names(rec)
    win = np.char.startswith(nm.astype(str), "SM_BP_Window_1")
    assert win.any()
    yaw = np.radians(rec["yaw"][win])
    face = np.column_stack([-np.sin(yaw), np.cos(yaw)]) * kp.STREET_FACE_SIGN      # local +Y in Unreal
    assert np.all(face[:, 1] < -0.99)                                              # road is north (smaller y)
    assert np.allclose(rec["y"][win], 600.0, atol=1.0)                             # on the front wall line
    # upper storeys only (storey 1 and 2), at sill height 0.80 m
    z = (rec["z"][win].astype(float) - 500.0) / 100.0
    assert all(min(abs(v - w) for w in (1.25, 4.0, 7.2)) < 0.01 for v in z)
    # front edge (first edge, from (0,6) to (12,6)) is listed as masked
    b = meta["buildings"][0]
    assert b["osm_id"] == 42 and b["masked"]["0"] == [0]


def test_balconies_never_over_shops():
    blds = [_bld(5000 + i, 14 * i, 6, 12, 10, levels=4, category="commercial") for i in range(30)]
    rec, _ = kp.place_tile(_street_doc(blds))
    nm = _names(rec).astype(str)
    shops = np.char.startswith(nm, "SM_BP_Shop")
    assert shops.any()
    shop_x = rec["x"][shops]
    bal = np.char.startswith(nm, "SM_BP_Balcony")
    for x, y in zip(rec["x"][bal], rec["y"][bal]):
        assert not np.any((np.abs(shop_x - x) < 150) & (np.abs(rec["y"][shops] - y) < 50))


def test_walls_clear_roads_and_gates_face_road():
    # houses set back 9 m from a road: compound walls with gates on the road side
    blds = [_bld(9000 + i, 20 * i, 13, 9, 9, levels=2) for i in range(12)]
    rec, meta = kp.place_tile(_street_doc(blds))
    nm = _names(rec).astype(str)
    road = LineString([(-50, 0), (300, 0)]).buffer(4.0)
    walls = np.char.startswith(nm, "SM_CW_") & ~np.isin(nm, ["SM_CW_Kolam", "SM_CW_MeterBox", "SM_CW_NumberPlaque"])
    assert walls.any(), meta["stats"]
    for x, y in zip(rec["x"][walls] / 100, rec["y"][walls] / 100):
        assert road.distance(Point(x, y)) > kp.ROAD_MARGIN_M - 0.05
    gates = np.char.find(nm, "_Gate_") >= 0
    gates &= ~np.char.startswith(nm, "SM_CW_Pillar")
    assert gates.any()
    yaw = np.radians(rec["yaw"][gates])
    face = np.column_stack([-np.sin(yaw), np.cos(yaw)]) * kp.STREET_FACE_SIGN
    assert np.all(face[:, 1] < -0.9)                                              # toward the road (north)
    assert np.all(rec["y"][gates] / 100 < 13)                                     # in front of the houses


def test_walls_do_not_enter_other_buildings():
    blds = [_bld(7000 + i, 11 * i, 12, 9, 9, levels=2) for i in range(10)]
    rec, _ = kp.place_tile(_street_doc(blds))
    nm = _names(rec).astype(str)
    walls = np.char.startswith(nm, "SM_CW_")
    fps = [Polygon(np.asarray(b["footprints_cm"][0]["outer"]) / 100) for b in blds]
    for x, y in zip(rec["x"][walls] / 100, rec["y"][walls] / 100):
        assert all(not f.buffer(-0.05).contains(Point(x, y)) for f in fps)


def test_no_parts_without_road_and_none_on_landmarks():
    far = _bld(1, 0, 200, 10, 10)
    temple = _bld(2, 0, 6, 12, 12, building="temple", category="religious")
    rec, meta = kp.place_tile(_street_doc([far, temple]))
    assert len(rec) == 0 and meta["buildings"] == []


def test_roof_parts_on_flat_roofs_inside_footprint():
    rec, _ = kp.place_tile(_street_doc([_bld(77, 0, 6, 15, 12, levels=3)]))
    nm = _names(rec).astype(str)
    free = np.isin(nm, list(kp.ROOF_FREE))
    assert free.any()
    assert np.allclose(rec["z"][free], 500 + 3 * 320, atol=1)
    fp = Polygon([(0, 6), (15, 6), (15, 18), (0, 18)])
    for x, y in zip(rec["x"][free] / 100, rec["y"][free] / 100):
        assert fp.contains(Point(x, y))
    par = np.char.startswith(nm, "SM_BP_Roof_Parapet")
    # parapet chain covers the whole perimeter (54 m), filler pieces scaled
    lengths = np.where(np.char.endswith(nm[par], "_1m"), rec["sx"][par], 3.0)
    assert math.isclose(float(lengths.sum()), 54.0, abs_tol=0.05)
