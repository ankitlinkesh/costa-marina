import pytest

from projecta_geo.regions import alias_for, region_tiles, regions, states, world_config, world_tiles
from projecta_geo.tiles import TileKey, tile_at, tiles_covering


def test_tile_id_round_trip():
    for key in (TileKey(1, 80, 55), TileKey(2, 402, 280), TileKey(3, 8040, 5600)):
        assert TileKey.from_id(key.id) == key
    assert TileKey(2, 402, 280).id == "IN-L2-E0402-N0280"


def test_bad_ids_rejected():
    for bad in ("IN-TN-CHN-001", "IN-L4-E0001-N0001", "IN-L2-E04O2-N0280"):
        with pytest.raises(ValueError):
            TileKey.from_id(bad)


def test_hierarchy_nesting():
    l2 = TileKey(2, 402, 280)
    assert l2.parent() == TileKey(1, 80, 56)
    kids = l2.children()
    assert len(kids) == 400
    assert all(k.parent() == l2 for k in kids)
    assert l2 in l2.parent().children()


def test_boundary_point_belongs_east_north():
    assert tile_at(4_020_000.0, 2_800_000.0, 2) == TileKey(2, 402, 280)
    assert tile_at(4_019_999.999, 2_799_999.999, 2) == TileKey(2, 401, 279)


def test_tiles_covering_exact_edges():
    tiles = list(tiles_covering((4_010_000, 2_750_000, 4_040_000, 2_820_000), 2))
    assert len(tiles) == 3 * 7


def test_neighbours_share_edges():
    t = TileKey(2, 402, 280)
    n = t.neighbours()
    assert n["E"].bounds[0] == t.bounds[2]
    assert n["N"].bounds[1] == t.bounds[3]


def test_region_metadata_valid():
    codes = set(states())
    assert len(codes) == 36  # 28 states + 8 union territories
    for r in regions():
        assert r.state in codes
        lo0, la0, lo1, la1 = r.bbox_lonlat
        assert lo0 < lo1 and la0 < la1


def test_aliases_unique_and_deterministic():
    cfg = world_config("chn_mah_proto")
    aliases = [alias_for(t) for t in world_tiles(cfg)]
    assert all(aliases)
    assert len(set(aliases)) == len(aliases)
    assert aliases == [alias_for(t) for t in world_tiles(cfg)]
    assert alias_for(TileKey(2, 402, 280)) == "IN-TN-CHN-008"


def test_alias_numbering_north_to_south_west_to_east():
    from projecta_geo.regions import region
    tiles = region_tiles(region("CHN"))
    rows = [t.row for t in tiles]
    assert rows == sorted(rows, reverse=True)
