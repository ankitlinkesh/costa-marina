from projecta_geo import buildings, roads


def test_ref_overrides_highway_tag():
    assert roads.classify({"highway": "primary", "ref": "NH 32"}) == ("national_highway", "ref")
    assert roads.classify({"highway": "trunk", "ref": "SH49"}) == ("state_highway", "ref")
    assert roads.classify({"highway": "trunk"}) == ("national_highway", "highway_tag")
    assert roads.classify({"highway": "footway", "ref": "NH 1"}) == ("path", "highway_tag")


def test_lane_defaults_are_marked():
    a = roads.attributes({"highway": "primary"})
    assert a["lanes"] == 2 and a["lanes_source"] == "default"
    b = roads.attributes({"highway": "primary", "lanes": "6"})
    assert b["lanes"] == 6 and b["lanes_source"] == "tag"
    assert b["width_m"] == round(6 * 3.5 * roads.GAME_WIDTH_SCALE, 2) and b["width_source"] == "default"


def test_oneway_rules():
    assert roads.parse_oneway({"oneway": "yes"}) == 1
    assert roads.parse_oneway({"oneway": "-1"}) == -1
    assert roads.parse_oneway({"highway": "motorway"}) == 1
    assert roads.parse_oneway({"junction": "roundabout"}) == 1
    assert roads.parse_oneway({"highway": "residential"}) == 0


def test_private_and_footways_not_drivable():
    assert not roads.attributes({"highway": "service", "access": "private"})["drivable"]
    assert not roads.attributes({"highway": "footway"})["drivable"]
    assert roads.attributes({"highway": "residential"})["drivable"]


def test_split_at_junctions():
    ways = [[1, 2, 3, 4, 5], [3, 10, 11], [5, 20]]
    j = roads.junction_nodes(ways)
    assert {1, 3, 5, 11, 20} <= j and 2 not in j and 4 not in j
    coords = [(i, 0) for i in range(5)]
    pieces = list(roads.split_at_junctions(ways[0], coords, j))
    assert [p[1] for p in pieces] == [[1, 2, 3], [3, 4, 5]]


def test_building_height_priority():
    assert buildings.attributes("way", 1, {"building": "yes", "height": "21 m", "building:levels": "3"})[
        "height_source"] == "tag"
    lv = buildings.attributes("way", 1, {"building": "yes", "building:levels": "4"})
    assert lv["height_source"] == "levels_tag" and lv["height_m"] == 12.8
    p = buildings.attributes("way", 99, {"building": "apartments"})
    assert p["height_source"] == "procedural" and 4 <= p["levels"] <= 10


def test_procedural_heights_are_deterministic():
    a = [buildings.attributes("way", i, {"building": "house"})["levels"] for i in range(200)]
    b = [buildings.attributes("way", i, {"building": "house"})["levels"] for i in range(200)]
    assert a == b
    assert set(a) <= {1, 2, 3} and len(set(a)) > 1
