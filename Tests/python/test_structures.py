"""Bridge / viaduct deck profiles and the rail classification."""
import numpy as np
import shapely
from rasterio.transform import Affine

from projecta_geo import roads, structures
from projecta_geo.terrain import sample_bilinear


def _flat_dem(level=5.0, size=400):
    return np.full((size, size), level, np.float32), Affine(1, 0, -0.5, 0, -1, size - 0.5)


def test_touching_viaduct_ways_form_one_smooth_deck():
    dem, tf = _flat_dem()
    a = shapely.LineString([(10, 200), (110, 200)])
    b = shapely.LineString([(110, 200), (210, 200)])
    c = shapely.LineString([(210, 200), (310, 200)])
    bc = structures.BridgeChains([a, b, c], [9.0, 9.0, 9.0], dem, tf, sample_bilinear)
    assert len(set(bc.chain_idx.tolist())) == 1                     # one chain, not three separate bridges
    z_joint = bc.z(bc.chain_idx[:1], np.array([[110.0, 200.0]]))[0]
    z_mid = bc.z(bc.chain_idx[:1], np.array([[160.0, 200.0]]))[0]
    z_start = bc.z(bc.chain_idx[:1], np.array([[11.0, 200.0]]))[0]
    assert z_start < 5.5                                             # rises from the ground at the start of the structure
    assert z_joint > 5.0 + 8.0                                       # a joint inside the chain is NOT dropped to the ground
    assert abs(z_mid - (5.0 + 9.0)) < 0.5


def test_short_bridge_over_a_river_barely_lifts():
    dem, tf = _flat_dem()
    bc = structures.BridgeChains([shapely.LineString([(50, 100), (80, 100)])], [structures.road_clearance_m(0)], dem, tf, sample_bilinear)
    z = bc.z(np.array([0]), np.array([[65.0, 100.0]]))[0]
    assert 5.0 <= z <= 5.0 + structures.WATER_BRIDGE_M + 0.01


def test_flyover_layers_stack():
    assert structures.road_clearance_m(2) > structures.road_clearance_m(1) > structures.road_clearance_m(0)


def test_rail_classes():
    assert structures.rail_class("subway", "", "") == "metro"
    assert structures.rail_class("light_rail", "", "") == "metro"
    assert structures.rail_class("rail", "yard", "") == "yard"
    assert structures.rail_class("rail", "", "main") == "main"


def test_roads_are_wider_in_game_scale():
    t = roads.attributes({"highway": "tertiary"})
    assert t["width_m"] >= 8.5                                       # was 6 m, too narrow to drive on
    n = roads.attributes({"highway": "trunk", "lanes": "4", "oneway": "no", "ref": "NH 48"})
    assert n["width_m"] >= 4 * 3.5 * 1.4
    p = roads.attributes({"highway": "footway"}) if "footway" in roads.KEPT_HIGHWAYS else None


def test_station_gets_platforms_and_a_train_on_its_track(tmp_path):
    import geopandas as gpd

    from projecta_geo import railprops

    dem, tf = _flat_dem(size=2400)
    track = shapely.LineString([(100, 1200), (2300, 1200)])
    gpkg = tmp_path / "w.gpkg"
    gpd.GeoDataFrame({"osm_type": ["way"], "osm_id": [1], "railway": ["rail"], "name": [""], "bridge": [False], "tunnel": [False]},
                     geometry=[track], crs="EPSG:7755").to_file(gpkg, layer="railways", driver="GPKG")
    gpd.GeoDataFrame({"osm_type": ["node", "node"], "osm_id": [2, 3], "kind": ["railway:station", "railway:station"], "name": ["Test Halt", "Far Away"]},
                     geometry=[shapely.Point(1200, 1215), shapely.Point(1200, 2200)], crs="EPSG:7755").to_file(gpkg, layer="pois", driver="GPKG")
    r = railprops.rail_placements(gpkg, dem, tf)
    assert r["stations_main"] == 1 and r["stations_unplaced"] == 1     # the far one has no track within reach: nothing is invented there
    plat = r["species"] == railprops.PLATFORM
    assert plat.sum() == 2 * railprops.PLATFORM_SEGS                     # both sides of a single track
    assert np.allclose(np.abs(r["n"][plat] - 1200), railprops.PLATFORM_OFFSET_M, atol=0.01)
    cars = np.isin(r["species"], (railprops.EMU, railprops.LOCO, railprops.EXPRESS))
    assert cars.sum() >= 6 and np.allclose(r["n"][cars], 1200, atol=0.01)   # trains stand on the track
    assert np.allclose(r["z"], 5.0 + railprops.TRACK_Z_M, atol=0.01)
