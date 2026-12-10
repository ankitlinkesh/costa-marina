"""Keep-real zones: rule selection, footprint vs disc, raster precedence, and that nothing is invented (positions come from the data)."""
import geopandas as gpd
import numpy as np
from rasterio.transform import Affine
from shapely.geometry import LineString, Point, box

from projecta_geo.zones import build_shapes, name_matches, rasterize_zones, skeleton_shapes, zone_shape

BUF = {"main_road_extra": 60, "rail": 80, "station": 250, "halt": 150, "water": 30, "waterway": 40, "coast_strip": 300, "containing_polygon": 100}


def _layers():
    pois = gpd.GeoDataFrame({"osm_type": ["node"] * 3, "osm_id": [1, 2, 3], "kind": ["railway:station", "tourism:attraction", "amenity:school"],
                             "name": ["Chennai Central", "Big Park", "Some School"],
                             "geometry": [Point(0, 0), Point(5000, 0), Point(9000, 0)]}, crs="EPSG:7755")
    lc = gpd.GeoDataFrame({"osm_type": ["way"], "osm_id": [10], "kind": ["park"], "name": ["Big Park"], "geometry": [box(4800, -200, 5300, 300)]}, crs="EPSG:7755")
    water = gpd.GeoDataFrame({"osm_type": [], "osm_id": [], "kind": [], "name": [], "geometry": []}, crs="EPSG:7755")
    return {"pois": pois, "landcover": lc, "water_areas": water}


RULES = {"buffers_m": BUF, "max_containing_polygon_km2": 6.0,
         "tier1": {"poi_kinds": [{"kind": "railway:station", "radius_m": "station"}, {"kind": "tourism:attraction", "radius_m": 250, "polygon": "containing"}],
                   "named_pois": ["Chennai Central", "No Such Place"], "named_landcover": []},
         "tier2": {"poi_kinds": [], "named_pois": ["Some School"], "named_landcover": []}}


def test_name_matching_is_case_insensitive_and_returns_all_hits():
    assert name_matches("Arulmigu Kapaleeshwarar Temple", ["kapaleeshwarar", "temple", "church"]) == ["kapaleeshwarar", "temple"]


def test_footprint_used_when_it_contains_the_point_else_disc():
    L = _layers()
    polys = gpd.GeoDataFrame(geometry=list(L["landcover"].geometry), crs="EPSG:7755")
    geom, how = zone_shape(Point(5000, 0), {"radius_m": 250, "polygon": "containing"}, polys, BUF, 6e6)
    assert how == "footprint" and geom.contains(Point(5350, 0))          # footprint buffered by 100 m
    geom, how = zone_shape(Point(0, 0), {"radius_m": 250, "polygon": "containing"}, polys, BUF, 6e6)
    assert how == "disc" and abs(geom.area - np.pi * 250 ** 2) / (np.pi * 250 ** 2) < 0.02


def test_build_shapes_tiers_positions_and_unmatched_rules():
    shapes, landmarks, unmatched = build_shapes(_layers(), RULES)
    tiers = {(lm["name"], lm["tier"]) for lm in landmarks}
    assert ("Chennai Central", 1) in tiers and ("Big Park", 1) in tiers and ("Some School", 2) in tiers
    central = [lm for lm in landmarks if lm["name"] == "Chennai Central"][0]
    assert (central["x"], central["y"]) == (0.0, 0.0)                       # position comes from the data, not the rules
    assert unmatched["tier1"] == ["No Such Place"] and unmatched["tier2"] == []


def test_raster_tier1_overrides_tier2_and_rest_is_designed():
    spec = {"width": 100, "height": 100, "transform": Affine(10, 0, 0, 0, -10, 1000)}
    shapes = [(box(0, 0, 600, 1000), 1, "t2"), (box(400, 0, 800, 1000), 2, "t1")]
    z = rasterize_zones(shapes, spec)
    assert z[50, 10] == 1 and z[50, 50] == 2 and z[50, 95] == 0


def test_skeleton_selects_only_main_roads():
    roads = gpd.GeoDataFrame({"road_class": ["state_highway", "city_street"], "width_m": [10.0, 5.0],
                              "geometry": [LineString([(0, 0), (1000, 0)]), LineString([(0, 500), (1000, 500)])]}, crs="EPSG:7755")
    empty_l = gpd.GeoDataFrame({"geometry": []}, crs="EPSG:7755")
    layers = {"road_segments": roads, "railways": empty_l, "water_areas": gpd.GeoDataFrame({"kind": [], "geometry": []}, crs="EPSG:7755"),
              "waterways": gpd.GeoDataFrame({"waterway": [], "geometry": []}, crs="EPSG:7755"), "coastline": empty_l}
    shapes = skeleton_shapes(layers, {"buffers_m": BUF, "road_classes": ["state_highway"]})
    assert len(shapes) == 1 and shapes[0][2] == "road"
    assert shapes[0][0].contains(Point(500, 50)) and not shapes[0][0].contains(Point(500, 500))
