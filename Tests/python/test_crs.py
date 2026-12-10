import numpy as np
import pytest

from projecta_geo.crs import (WorldOrigin, geodetic_to_master, geodetic_to_unreal, master_to_geodetic,
                              master_to_unreal, scale_factor, unreal_to_geodetic, unreal_to_master)

ORIGIN = WorldOrigin("test", 4_020_000.0, 2_780_000.0, 0.0)


def test_master_crs_parameters():
    # EPSG:7755 false origin is (4,000,000 m, 4,000,000 m) at lat 24 N, lon 80 E
    e, n = geodetic_to_master(80.0, 24.0)
    assert e == pytest.approx(4_000_000, abs=1e-3)
    assert n == pytest.approx(4_000_000, abs=1e-3)


@pytest.mark.parametrize("lon,lat", [(80.283, 13.05), (80.1992, 12.6165), (77.58, 34.16), (93.84, 6.75),
                                     (68.2, 23.5), (97.3, 28.1)])
def test_geodetic_master_round_trip(lon, lat):
    e, n = geodetic_to_master(lon, lat)
    lon2, lat2 = master_to_geodetic(e, n)
    assert lon2 == pytest.approx(lon, abs=1e-10)
    assert lat2 == pytest.approx(lat, abs=1e-10)


def test_unreal_round_trip_is_sub_millimetre():
    lon = np.linspace(80.1, 80.33, 50)
    lat = np.linspace(12.58, 13.16, 50)
    h = np.linspace(-5, 170, 50)
    x, y, z = geodetic_to_unreal(lon, lat, h, ORIGIN)
    lon2, lat2, h2 = unreal_to_geodetic(x, y, z, ORIGIN)
    assert np.max(np.abs(lon2 - lon)) * 111_000 < 1e-3
    assert np.max(np.abs(lat2 - lat)) * 111_000 < 1e-3
    assert np.max(np.abs(h2 - h)) < 1e-9


def test_unreal_axes_east_south_up():
    x, y, z = master_to_unreal(ORIGIN.easting + 10, ORIGIN.northing + 20, 3.0, ORIGIN)
    assert float(x) == pytest.approx(1000)    # 10 m east  -> +X 1000 cm
    assert float(y) == pytest.approx(-2000)   # 20 m north -> -Y 2000 cm
    assert float(z) == pytest.approx(300)


def test_unreal_inverse():
    e, n, h = unreal_to_master(123456.7, -98765.4, 1234.5, ORIGIN)
    x, y, z = master_to_unreal(e, n, h, ORIGIN)
    assert (float(x), float(y), float(z)) == pytest.approx((123456.7, -98765.4, 1234.5))


def test_origin_snaps_to_l2_corner():
    o = WorldOrigin.snapped_to_l2("w", 80.215, 12.87)
    assert o.easting % 10_000 == 0 and o.northing % 10_000 == 0


def test_scale_error_small_in_prototype_area():
    for lon, lat in [(80.283, 13.05), (80.1992, 12.6165)]:
        assert abs(scale_factor(lon, lat) - 1) < 0.003


def test_grid_distance_matches_geodesic_times_scale():
    from pyproj import Geod
    a, b = (80.283, 13.05), (80.1992, 12.6165)
    _, _, true_m = Geod(ellps="WGS84").inv(*a, *b)
    ea, na = geodetic_to_master(*a)
    eb, nb = geodetic_to_master(*b)
    grid_m = np.hypot(eb - ea, nb - na)
    k = (scale_factor(*a) + scale_factor(*b)) / 2
    assert grid_m / true_m == pytest.approx(k, rel=5e-4)
