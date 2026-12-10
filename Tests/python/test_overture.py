"""Overture gap fill: only footprints OSM lacks are added; OSM copies, overlaps, slivers and underground parts are dropped."""
import geopandas as gpd
from shapely.geometry import box

from projecta_geo.overture import MIN_AREA_M2, fill_buildings, stable_id

D = 1e-5    # ~1.1 m in degrees at Chennai


def _sq(x, y, size_m):
    s = size_m * D / 1.1
    return box(80.25 + x * D, 13.03 + y * D, 80.25 + x * D + s, 13.03 + y * D + s)


def test_fill_keeps_only_new_footprints(tmp_path):
    osm_rows = [{"osm_type": "way", "osm_id": 1, "geometry": _sq(0, 0, 10)}]
    ov = gpd.GeoDataFrame({
        "id": ["osm-copy", "overlap", "new", "sliver", "under", "tall"],
        "sources": [[{"dataset": "OpenStreetMap"}], [{"dataset": "Microsoft ML Buildings"}], [{"dataset": "Google Open Buildings"}],
                    [{"dataset": "Google Open Buildings"}], [{"dataset": "Google Open Buildings"}], [{"dataset": "Esri"}]],
        "height": [None, None, None, None, None, 21.0], "num_floors": [None, None, None, None, None, 7],
        "min_height": [None] * 6, "roof_shape": [None, None, "gabled", None, None, None],
        "class": [None, "residential", "house", None, None, "apartments"], "subtype": [None] * 6,
        "is_underground": [False, False, False, False, True, False],
        "geometry": [_sq(0, 0, 10), _sq(3, 3, 10), _sq(100, 0, 9), _sq(200, 0, 2), _sq(300, 0, 10), _sq(400, 0, 15)]},
        crs="EPSG:4326")
    p = tmp_path / "ov.parquet"
    ov.to_parquet(p)
    rows, stats = fill_buildings(osm_rows, p, "EPSG:7755")
    ids = {r["osm_id"] for r in rows}
    assert ids == {stable_id("new"), stable_id("tall")}
    assert stats["overture_from_osm"] == 2          # the OSM copy and the underground part
    assert stats["overlapping_osm"] == 1 and stats["filled"] == 2
    by = {r["osm_id"]: r for r in rows}
    new, tall = by[stable_id("new")], by[stable_id("tall")]
    assert new["osm_type"] == "overture" and new["building"] == "house" and new["roof_shape"] == "gabled"
    assert new["height_source"] == "procedural"
    assert tall["height_source"] == "overture_tag" and tall["height_m"] == 21.0 and tall["levels"] == 7
    assert MIN_AREA_M2 > 4.0                          # the 2 m sliver (4 m^2) is under the threshold


def test_stable_id_is_deterministic_and_positive():
    assert stable_id("abc") == stable_id("abc") and 0 < stable_id("abc") < 2 ** 63
