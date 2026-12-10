"""Junctions: rounded corners of the right radius, kerbs on main-road corners only, zebras and left-hand stop lines."""
import math

import geopandas as gpd
import numpy as np
from rasterio.transform import Affine
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from projecta_geo import junctions as J
from projecta_geo.roadbed import share_junction_heights


def _roads(rows):
    """rows: (from, to, coords, class, width, oneway)."""
    return gpd.GeoDataFrame(
        {"from_node": [r[0] for r in rows], "to_node": [r[1] for r in rows], "road_class": [r[3] for r in rows],
         "width_m": [r[4] for r in rows], "oneway": [r[5] for r in rows], "drivable": True, "bridge": False,
         "tunnel": False, "geometry": [LineString(r[2]) for r in rows]}, crs="EPSG:7755")


def _cross(cls_a="major_local_road", cls_b="major_local_road", w=10.0, oneway_east=0):
    return _roads([(0, 1, [(0, 0), (100, 0)], cls_a, w, oneway_east), (2, 0, [(-100, 0), (0, 0)], cls_a, w, oneway_east),
                   (0, 3, [(0, 0), (0, 100)], cls_b, w, 0), (4, 0, [(0, -100), (0, 0)], cls_b, w, 0)])


def _pad_area(j):
    a = 0.0
    for p in j["pads"]:
        v = np.array(p["verts"])
        for t in np.array(p["tris"]).reshape(-1, 3):
            a += Polygon(v[t]).area
    return a


def test_cross_of_main_roads_gets_round_corners_kerbs_zebras_and_stop_lines():
    js = J.find_junctions(_cross())
    assert len(js) == 1
    j = js[0]
    r = J.RADII["major_local_road"]
    assert j["radius_m"] == r
    # pad = 4 corner fills r^2 (1 - pi/4) + the core disc (half width x 1.05) clipped to the cross
    corners = 4 * r * r * (1 - math.pi / 4)
    assert abs(_pad_area(j) - corners - 10 * 10) < 0.2 * (corners + 100) + 15
    assert len(j["kerbs"]) == 4
    for k in j["kerbs"]:   # every kerb lies off the carriageway and near radius r from its corner's centre
        line = LineString(k)
        assert line.length > math.pi / 2 * r
        cx = np.sign(np.mean(np.array(k)[:, 0])) * (5 + r)
        cy = np.sign(np.mean(np.array(k)[:, 1])) * (5 + r)
        mid = line.interpolate(0.5, normalized=True)
        assert abs(mid.distance(Point(cx, cy)) - (r + J.KERB_OFFSET_M)) < 0.3
    assert len(j["zebras"]) == 4 and len(j["stop_lines"]) == 4
    for z in j["zebras"]:
        a, b = np.array(z["a"]), np.array(z["b"])
        assert abs(np.hypot(*(b - a)) - J.CROSSING_W_M) < 1e-6
        assert np.hypot(*a) >= 5 + r     # beyond the corner's tangent point
    # traffic keeps left: on the east arm (looking out = +x) the incoming half is the south side (y < 0)
    east = [s for s in j["stop_lines"] if s["a"][0] > 5]
    assert len(east) == 1 and east[0]["a"][1] < 0 and abs(east[0]["width_m"] - 5.0) < 1e-6


def test_one_way_arm_stop_line_only_where_traffic_comes_in():
    # the east-west road is one way eastbound: traffic enters from the west arm, leaves by the east arm
    j = J.find_junctions(_cross(oneway_east=1))[0]
    xs = [s["a"][0] for s in j["stop_lines"]]
    assert not any(x > 5 for x in xs)                      # none on the exit
    west = [s for s in j["stop_lines"] if s["a"][0] < -5]
    assert len(west) == 1 and abs(west[0]["width_m"] - 10.0) < 1e-6 and abs(west[0]["a"][1]) < 1e-6


def test_small_streets_get_a_pad_but_no_kerbs_or_crossings():
    j = J.find_junctions(_cross("city_street", "city_street", 8.0))[0]
    assert j["pads"] and not j["kerbs"] and not j["zebras"] and not j["stop_lines"]
    assert j["radius_m"] == J.RADII["city_street"]


def test_lane_onto_highway_keeps_a_small_radius():
    rows = [(0, 1, [(0, 0), (100, 0)], "national_highway", 10.0, 0), (2, 0, [(-100, 0), (0, 0)], "national_highway", 10.0, 0),
            (0, 3, [(0, 0), (0, 100)], "service_road", 5.0, 0)]
    j = J.find_junctions(_roads(rows))[0]
    assert j["radius_m"] == J.MINOR_CAP_M


def test_acute_corner_shrinks_the_radius():
    a = math.radians(30)
    rows = [(0, 1, [(0, 0), (100, 0)], "state_highway", 10.0, 0), (2, 0, [(-100, 0), (0, 0)], "state_highway", 10.0, 0),
            (0, 3, [(0, 0), (100 * math.cos(a), 100 * math.sin(a))], "state_highway", 10.0, 0)]
    j = J.find_junctions(_roads(rows))[0]
    assert j["radius_m"] < J.RADII["state_highway"]
    assert abs(j["radius_m"] - J.ACUTE_T_M * math.tan(a / 2)) < 0.01


def test_close_nodes_merge_into_one_junction():
    # two T-junctions 6 m apart on a 10 m road: one junction, the 6 m link inside it
    rows = [(0, 1, [(0, 0), (6, 0)], "district_road", 10.0, 0), (2, 0, [(-100, 0), (0, 0)], "district_road", 10.0, 0),
            (1, 3, [(6, 0), (100, 0)], "district_road", 10.0, 0), (0, 4, [(0, 0), (0, 100)], "district_road", 10.0, 0),
            (1, 5, [(6, 0), (6, -100)], "district_road", 10.0, 0)]
    js = J.find_junctions(_roads(rows))
    assert len(js) == 1 and sorted(js[0]["nodes"]) == [0, 1]


def test_kerbs_never_lie_on_a_road():
    rows = [(0, 1, [(0, 0), (14, 0)], "district_road", 10.0, 0), (2, 0, [(-100, 0), (0, 0)], "district_road", 10.0, 0),
            (1, 3, [(14, 0), (100, 0)], "district_road", 10.0, 0), (0, 4, [(0, 0), (0, 100)], "district_road", 10.0, 0),
            (1, 5, [(14, 0), (14, -100)], "district_road", 10.0, 0)]
    gdf = _roads(rows)
    js = J.find_junctions(gdf)
    roads = unary_union([g.buffer(w / 2 - 0.1, cap_style="flat") for g, w in zip(gdf.geometry, gdf.width_m)])
    for j in js:
        for k in j["kerbs"]:
            assert LineString(k).intersection(roads).length < 0.05


def test_junction_ground_is_levelled():
    n = 40
    target = np.tile(np.linspace(0, 8, n, dtype=np.float32), (n, 1))     # 8 m rise west to east
    w = np.zeros((n, n), np.float32)
    w[18:22, :] = 1.0
    tf = Affine(10.0, 0, 0, 0, -10.0, n * 10.0)
    out, used = share_junction_heights(target, w, tf, 10.0, [((200.0, 200.0), 15.0)])
    assert used == 1
    disc = out[18:22, 18:22]
    assert np.ptp(disc) < 1e-5                                          # one level inside the disc
    assert abs(float(disc.mean()) - float(target[18:22, 18:22].mean())) < 0.5
    assert np.array_equal(out[:, :10], target[:, :10])                  # far away untouched
