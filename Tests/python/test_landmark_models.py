"""Hand-modelled landmark replacement: oriented box and the tiler split."""
import numpy as np

from projecta_geo.landmark_models import MODELS, oriented_box
from projecta_geo.tiler import split_replaced_models

SHORE = [[161170.2, 2344077.6], [165320.1, 2345136.5], [165514.8, 2344574.5], [165825.4, 2344597.3], [166065.2, 2343649.3],
         [165890.3, 2343606.5], [165918.3, 2343441.7], [165369.7, 2343293.2], [165409.4, 2342986.8], [161760.2, 2342001.2], [161170.2, 2344077.6]]


def test_oriented_box_of_shore_temple():
    ob = oriented_box(SHORE)
    assert 44 < ob["length_m"] < 49 and 20 < ob["width_m"] < 24
    assert -90 < ob["yaw_deg"] <= 90


def test_oriented_box_axis_aligned_rectangle():
    ob = oriented_box([[0, 0], [4000, 0], [4000, 1000], [0, 1000], [0, 0]])
    assert ob["length_m"] == 40.0 and ob["width_m"] == 10.0 and abs(ob["yaw_deg"]) < 1e-6
    assert ob["centre_cm"] == [2000.0, 500.0]


def test_split_removes_only_replaced_buildings():
    osm_id = next(iter(MODELS))
    attrs = [
        {"osm_type": "way", "osm_id": osm_id, "base_z_cm": 373.8, "footprints_cm": [{"outer": SHORE, "holes": []}]},
        {"osm_type": "way", "osm_id": 1, "base_z_cm": 0.0, "footprints_cm": [{"outer": [[0, 0], [1, 0], [1, 1], [0, 0]], "holes": []}]},
        {"osm_type": "node", "osm_id": osm_id, "base_z_cm": 0.0, "footprints_cm": []},   # same id but not a way: stays
    ]
    keep, placed = split_replaced_models(attrs)
    assert [a["osm_id"] for a in keep] == [1, osm_id] and len(placed) == 1
    p = placed[0]
    assert p["designed_model"] is True and p["asset"] == "SM_ShoreTemple" and p["base_z_cm"] == 373.8


def _piece(w, h):
    return {"outer": [[0, 0], [w * 100, 0], [w * 100, h * 100], [0, h * 100], [0, 0]], "holes": []}


def test_relation_models_largest_piece_and_keeps_the_rest():
    parthasarathy = 5492630
    attrs = [{"osm_type": "relation", "osm_id": parthasarathy, "base_z_cm": 100.0, "footprints_cm": [_piece(10, 8), _piece(27, 11), _piece(20, 10)]}]
    keep, placed = split_replaced_models(attrs)
    assert len(placed) == 1 and placed[0]["length_m"] == 27.0
    assert len(keep) == 1 and len(keep[0]["footprints_cm"]) == 2          # the two smaller pieces stay plain buildings


def test_relation_all_pieces_get_their_own_model():
    chepauk = 14377429
    attrs = [{"osm_type": "relation", "osm_id": chepauk, "base_z_cm": 0.0, "footprints_cm": [_piece(60, 50), _piece(100, 44)]}]
    keep, placed = split_replaced_models(attrs)
    assert keep == [] and [p["asset"] for p in placed] == ["SM_ChepaukPalace_1", "SM_ChepaukPalace_2"]
    assert placed[0]["length_m"] == 100.0 and placed[0]["opts"] == {"style": "indo"}


def test_relation_without_flag_is_not_replaced():
    keep, placed = split_replaced_models([{"osm_type": "relation", "osm_id": 370135158, "base_z_cm": 0.0, "footprints_cm": [_piece(10, 5)]}])
    assert len(keep) == 1 and placed == []                                # Shore Temple is a way model only


def test_every_model_has_a_builder_module_and_matching_slot_count():
    import pathlib
    folder = pathlib.Path(__file__).resolve().parents[2] / "Tools" / "blender_scripts"
    for oid, m in MODELS.items():
        assert (folder / f"lm_{m['builder']}.py").exists(), oid
        assert m["asset"].startswith("SM_") and m["materials"], oid


def test_building_floor_sees_a_hill_under_the_middle_of_the_footprint():
    import shapely
    from rasterio.transform import Affine

    from projecta_geo.tiler import MAX_PLINTH_M, _interior_terrain_max

    dem = np.zeros((41, 41), np.float32)
    dem[18:23, 18:23] = 3.0                                    # a 3 m mound in the middle; the corners of the footprint are on flat ground
    tf = Affine(1, 0, -0.5, 0, -1, 40.5)
    poly = shapely.box(5, 5, 35, 35)
    top = _interior_terrain_max(np.array([poly], dtype=object), np.array([0]), dem, tf, np.array([0.0]))
    assert top[0] >= 2.9                                       # corners alone would have said 0 and buried the mound under the floor
    assert MAX_PLINTH_M >= 3.0
