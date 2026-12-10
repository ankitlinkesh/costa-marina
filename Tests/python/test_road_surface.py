import geopandas as gpd
import numpy as np
import shapely
from rasterio.transform import Affine
from shapely.geometry import LineString, box

from projecta_geo import road_surface as RS


def _roads():
    rows = [
        {"road_class": "state_highway", "width_m": 10.0, "lanes": 4, "paved": True, "bridge": False, "tunnel": False, "oneway": False,
         "geometry": LineString([(0, 100), (200, 100)])},
        {"road_class": "city_street", "width_m": 6.0, "lanes": 2, "paved": True, "bridge": False, "tunnel": False, "oneway": False,
         "geometry": LineString([(100, 0), (100, 200)])},
        {"road_class": "track", "width_m": 3.0, "lanes": 1, "paved": False, "bridge": False, "tunnel": False, "oneway": False,
         "geometry": LineString([(20, 20), (20, 180)])},
        {"road_class": "state_highway", "width_m": 10.0, "lanes": 4, "paved": True, "bridge": True, "tunnel": False, "oneway": False,
         "geometry": LineString([(150, 20), (190, 20)])},
    ]
    return gpd.GeoDataFrame(rows, crs="EPSG:7755")


TF = Affine(10.0, 0, -5.0, 0, -10.0, 205.0)   # 10 m lattice, sample points at multiples of 10 m
BOUNDS = (0.0, 0.0, 200.0, 200.0)


def _area(tris):
    t = np.asarray(tris)
    return float(np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])).sum() / 2)


def test_surface_covers_union_once_and_skips_bridges():
    tp, tu, outline = RS.surfaces(_roads(), [], BOUNDS, TF)
    # paved: highway 200 x 10 + street 200 x 6 - overlap 10 x 6 (bridge excluded)
    assert abs(_area(tp) - (2000 + 1200 - 60)) < 25
    assert abs(_area(tu) - (160 * 3 - 10 * 3)) < 10      # the track gives way to the highway it crosses
    assert outline


def test_triangles_stay_inside_one_lattice_cell():
    tp, _, _ = RS.surfaces(_roads(), [], BOUNDS, TF)
    span_x = tp[:, :, 0].max(axis=1) - tp[:, :, 0].min(axis=1)
    span_y = tp[:, :, 1].max(axis=1) - tp[:, :, 1].min(axis=1)
    assert span_x.max() <= 10.0 + 1e-6 and span_y.max() <= 10.0 + 1e-6


def test_paint_never_crosses_the_other_road():
    paint = RS.paint_lines(_roads(), [], box(*BOUNDS))
    assert paint
    street = shapely.buffer(LineString([(100, 0), (100, 200)]), 3.0, cap_style="flat")
    for xy, w in paint:
        if abs(xy[0, 1] - xy[-1, 1]) < 1e-6 and abs(xy[0, 1] - 100) < 6:     # highway lines run along y = 100 +- 5
            assert not LineString(xy).crosses(street.buffer(-0.01))
