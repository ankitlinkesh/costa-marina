"""Designed relief: exact zero in real zones, smooth fade, no change at sea, bounded; designed paddies only in designed open land."""
import numpy as np

from projecta_geo.relief import apply_relief
from projecta_geo.zones import PADDY_CLASS, designed_landcover


def _scene():
    n = 160
    dem = np.full((n, n), 30.0, np.float32)
    zones = np.zeros((n, n), np.uint8)
    zones[:, :40] = 2          # a real strip
    zones[70:90, :] = 1        # a tier-2 strip
    sea = np.zeros((n, n), bool)
    sea[:, -20:] = True
    dem[sea] = -5.0
    return dem, sea, zones


def test_relief_is_exactly_zero_in_real_zones_and_at_sea():
    dem, sea, zones = _scene()
    out, stats = apply_relief(dem, sea, zones)
    assert np.array_equal(out[zones != 0], dem[zones != 0])
    assert np.array_equal(out[sea], dem[sea])
    assert stats["real_zone_max_change_m"] == 0.0
    assert 1.0 < np.abs(out - dem).max() < 45.0


def test_relief_fades_in_smoothly_from_the_zone_border():
    dem, sea, zones = _scene()
    out, _ = apply_relief(dem, sea, zones)
    d = np.abs(out - dem)
    row = d[30, :]
    assert row[39] == 0.0 and row[40] < 0.3 and row[41] < 0.8    # real pixel unchanged, first designed pixels almost nothing
    assert np.abs(np.diff(out[30, 38:120])).max() < 3.0          # no cliffs (10 m posts)


def test_relief_never_cuts_low_land_below_sea_level():
    dem, sea, zones = _scene()
    dem[~sea] = np.linspace(4.0, 20.0, dem.shape[1], dtype=np.float32)[None, :].repeat(dem.shape[0], 0)[~sea]
    out, _ = apply_relief(dem, sea, zones)
    land = ~sea
    assert out[land].min() >= 3.0 - 1e-4                            # designed valleys stop at 3 m
    assert np.abs(out - dem).max() > 1.0                            # relief is still there


def test_relief_is_deterministic():
    dem, sea, zones = _scene()
    assert np.array_equal(apply_relief(dem, sea, zones)[0], apply_relief(dem, sea, zones)[0])


def test_paddies_only_in_open_designed_land():
    n = 200
    zones = np.zeros((n, n), np.uint8)
    zones[:, :60] = 2
    cls = np.full((n, n), 9, np.uint8)             # residential
    cls[:, 100:] = 5                               # grass
    cls[:, :60] = 5                                # grass inside the real strip
    out, info = designed_landcover(cls, zones)
    assert (out[:, :60] == 5).all()                # real zone untouched
    assert (out[:, :100][zones[:, :100] == 0] == 9).all()   # residential never becomes paddy
    share = (out[:, 100:] == PADDY_CLASS).mean()
    assert 0.2 < share < 0.4 and info["paddy_px"] > 0
