"""Buildings are trimmed to clear the road surface, dropped when a road runs through them, and landmarks are left alone."""
import geopandas as gpd
from shapely.geometry import LineString, box

from projecta_geo.clearance import MARGIN_M, clear_buildings


def _roads(*lines, width=8.0):
    return gpd.GeoDataFrame({"drivable": [True] * len(lines), "bridge": [False] * len(lines), "tunnel": [False] * len(lines),
                             "width_m": [width] * len(lines)}, geometry=list(lines), crs="EPSG:7755")


def test_building_at_the_road_edge_is_trimmed_back():
    roads = _roads(LineString([(0, 0), (100, 0)]))                       # surface y in [-4, 4] (+0.3 margin)
    b = gpd.GeoDataFrame({"osm_id": [1]}, geometry=[box(10, 2, 30, 20)], crs="EPSG:7755")
    out, st = clear_buildings(b, roads)
    assert st["trimmed"] == 1 and len(out) == 1
    assert abs(out.geometry.iloc[0].bounds[1] - (4.0 + MARGIN_M)) < 1e-6   # front wall now at the kerb


def test_building_across_a_lane_is_dropped_and_landmarks_are_kept():
    roads = _roads(LineString([(0, 0), (100, 0)]))
    b = gpd.GeoDataFrame({"osm_id": [2, 3]}, geometry=[box(40, -10, 50, 10), box(60, -10, 70, 10)], crs="EPSG:7755")
    out, st = clear_buildings(b, roads, protect_ids=[3])
    assert list(out["osm_id"]) == [3] and st["dropped"] == 1
    assert out.geometry.iloc[0].equals(box(60, -10, 70, 10))


def test_buildings_away_from_roads_are_untouched():
    roads = _roads(LineString([(0, 0), (100, 0)]))
    b = gpd.GeoDataFrame({"osm_id": [4]}, geometry=[box(10, 20, 30, 40)], crs="EPSG:7755")
    out, st = clear_buildings(b, roads)
    assert st["trimmed"] == 0 and st["dropped"] == 0 and out.geometry.iloc[0].equals(box(10, 20, 30, 40))
