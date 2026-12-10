import numpy as np
import pytest
from rasterio.transform import Affine
from shapely.geometry import LineString, box

from projecta_geo.registry import Registry, fingerprint
from projecta_geo.terrain import decode_u16, encode_u16, sample_bilinear
from projecta_geo.tiler import _clip_lines
from projecta_geo.tiles import TileKey


def test_u16_encoding_round_trip():
    h = np.array([-5.0, 0.0, 12.34, 170.97, 255.0])
    v, clipped = encode_u16(h, 100.0)
    assert clipped == 0
    assert np.max(np.abs(decode_u16(v, 100.0) - h)) <= 0.5 / 128 + 1e-9
    _, clipped = encode_u16(np.array([300.0]), 100.0)
    assert clipped == 1


def test_bilinear_exact_on_plane():
    tf = Affine(10, 0, -5, 0, -10, 105)  # pixel centres on a 10 m lattice, (0,0) at (0,100)
    rows, cols = np.mgrid[0:11, 0:11]
    e, n = cols * 10.0, 100 - rows * 10.0
    dem = (0.3 * e + 0.7 * n + 5).astype(np.float64)
    pe, pn = np.array([3.3, 47.1, 99.9]), np.array([12.2, 50.0, 0.1])
    assert sample_bilinear(dem, tf, pe, pn) == pytest.approx(0.3 * pe + 0.7 * pn + 5)


def test_clip_lines_seam_points_identical():
    line = LineString([(4_019_013.7, 2_790_100.2), (4_021_007.3, 2_790_955.9), (4_021_500.0, 2_789_000.1)])
    left, right = TileKey(2, 401, 279), TileKey(2, 402, 279)  # line crosses x = 4,020,000 at y ~ 2,790,523
    a = _clip_lines(np.array([line]), box(*left.bounds), left.bounds)
    b = _clip_lines(np.array([line]), box(*right.bounds), right.bounds)
    a_ends = {tuple(a["xy"][s]) for _, _, s, _, _ in a["parts"]} | {tuple(a["xy"][e - 1]) for *_, e, _ in a["parts"]}
    b_ends = {tuple(b["xy"][s]) for _, _, s, _, _ in b["parts"]} | {tuple(b["xy"][e - 1]) for *_, e, _ in b["parts"]}
    seam = {p for p in a_ends if p[0] == 4_020_000.0}
    assert seam and seam <= b_ends


def test_registry_versions_and_staleness(tmp_path):
    reg = Registry(tmp_path / "r.sqlite")
    t = TileKey(2, 402, 280)
    reg.ensure_tile(t, world="w", alias="IN-TN-CHN-008", region="CHN", state="TN")
    assert reg.stale_or_missing("w", "fp1") == [t.id]
    reg.mark_processed(t.id, input_fingerprint="fp1", availability={}, counts={}, asset_status="x", extra_deps=["d"])
    assert reg.get(t.id)["version"] == 1
    assert reg.stale_or_missing("w", "fp1") == []
    reg.mark_processed(t.id, input_fingerprint="fp1", availability={}, counts={}, asset_status="x", extra_deps=[])
    assert reg.get(t.id)["version"] == 1          # same inputs -> same version
    assert reg.stale_or_missing("w", "fp2") == [t.id]
    reg.mark_processed(t.id, input_fingerprint="fp2", availability={}, counts={}, asset_status="x", extra_deps=[])
    assert reg.get(t.id)["version"] == 2
    reg.close()


def test_fingerprint_changes_with_inputs():
    assert fingerprint({"a": "1"}) != fingerprint({"a": "2"})
    assert fingerprint({"a": "1", "b": "2"}) == fingerprint({"b": "2", "a": "1"})
