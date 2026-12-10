"""Road bed: terrain under a road is cut/filled onto the ground estimate; sea and far terrain are untouched."""
import geopandas as gpd
import numpy as np
from rasterio.transform import Affine
from shapely.geometry import LineString

from projecta_geo.roadbed import MAX_CHANGE_M, carve_roads, ground_estimate

RES = 10.0


def _setup(tmp_path):
    n = 120
    dem = np.full((n, n), 5.0, np.float32)
    dem[:, 60:] += np.linspace(0, 0.0, n - 60)           # flat ground
    dem[58:62, 20:100] += 9.0                              # a 40 m wide, 9 m high "building row" ON the road line
    sea = np.zeros((n, n), bool)
    sea[:, :10] = True
    dem[sea] = -5.0
    tf = Affine(RES, 0, 0, 0, -RES, n * RES)
    road_y = n * RES - 60 * RES
    roads = gpd.GeoDataFrame(
        {"road_class": ["city_street", "city_street"], "width_m": [6.0, 6.0], "bridge": [False, True], "tunnel": [False, False],
         "geometry": [LineString([(150, road_y), (1050, road_y)]), LineString([(150, 900), (1050, 900)])]},
        crs="EPSG:7755")
    gpkg = tmp_path / "r.gpkg"
    roads.to_file(gpkg, layer="road_segments", driver="GPKG")
    return dem, sea, tf, gpkg


def test_ground_estimate_removes_narrow_bumps_but_not_slopes(tmp_path):
    dem, sea, tf, _ = _setup(tmp_path)
    g = ground_estimate(dem, sea)
    assert g[60, 60] < 5.5            # 9 m bump on 40 m window removed
    assert np.all(g <= dem + 1e-6)    # never above the surface
    slope = np.tile(np.linspace(0, 30, 120, dtype=np.float32), (120, 1))
    assert np.abs(ground_estimate(slope, np.zeros_like(sea, bool))[50:70, 50:70] - slope[50:70, 50:70]).max() < 1.0


def test_carve_flattens_road_and_leaves_sea_and_far_terrain(tmp_path):
    dem, sea, tf, gpkg = _setup(tmp_path)
    out, stats = carve_roads(dem, sea, tf, RES, gpkg)
    assert stats["carved_px"] > 0
    assert out[60, 60] < 5.6                      # the bump under the road is gone
    assert np.array_equal(out[sea], dem[sea])     # sea untouched
    assert np.array_equal(out[5], dem[5])         # far from the road: unchanged
    assert np.abs(out - dem)[~sea].max() <= 9.0 + MAX_CHANGE_M + 1e-6
    assert stats["roads_used"] == 1               # the bridge is skipped
