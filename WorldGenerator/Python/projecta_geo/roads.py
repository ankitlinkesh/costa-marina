"""Road classification, attribute normalisation and junction segmentation.

Everything here is a pure function of OSM tags/geometry, so results are deterministic.
Any value that does not come straight from a tag is marked with a *_source field
("tag", "ref", or "default") so inferred data is never mistaken for verified data.
"""
from __future__ import annotations

import re
from collections import Counter

# OSM highway values we keep, and whether a car may use them.
DRIVABLE = {
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
    "secondary", "secondary_link", "tertiary", "tertiary_link", "unclassified",
    "residential", "living_street", "service", "road", "track",
}
WALK_ONLY = {"footway", "path", "pedestrian", "steps", "cycleway", "bridleway", "corridor"}
KEPT_HIGHWAYS = DRIVABLE | WALK_ONLY

# Indian OSM tagging guidance maps trunk -> NH, primary -> SH, secondary -> MDR.
# A `ref` tag overrides the highway-tag guess.
HIGHWAY_TO_CLASS = {
    "motorway": "expressway", "motorway_link": "expressway",
    "trunk": "national_highway", "trunk_link": "national_highway",
    "primary": "state_highway", "primary_link": "state_highway",
    "secondary": "district_road", "secondary_link": "district_road",
    "tertiary": "major_local_road", "tertiary_link": "major_local_road",
    "unclassified": "village_road", "road": "village_road",
    "residential": "city_street", "living_street": "city_street",
    "service": "service_road", "track": "track",
}
_REF_PATTERNS = [
    (re.compile(r"\bNE\s*-?\s*\d", re.I), "expressway"),
    (re.compile(r"\bNH\s*-?\s*\d", re.I), "national_highway"),
    (re.compile(r"\bSH\s*-?\s*\d", re.I), "state_highway"),
    (re.compile(r"\bMDR\s*-?\s*\d", re.I), "district_road"),
]
_CLASS_RANK = ["expressway", "national_highway", "state_highway", "district_road", "major_local_road",
               "village_road", "city_street", "service_road", "track", "path"]

# Default total lane count when `lanes` is missing (two-way, one-way).
DEFAULT_LANES = {
    "expressway": (4, 2), "national_highway": (4, 2), "state_highway": (2, 2), "district_road": (2, 1),
    "major_local_road": (2, 1), "village_road": (2, 1), "city_street": (2, 1), "service_road": (1, 1),
    "track": (1, 1), "path": (1, 1),
}
# Game scale: real Indian streets are narrow for a driving game, so drawn widths are scaled up (one place to tune). Tagged OSM widths are
# scaled less. The width is also what the road bed carve, the vegetation clearance and the importer use, so everything stays consistent.
GAME_WIDTH_SCALE = 1.45
TAGGED_WIDTH_SCALE = 1.25
MIN_WIDTH_M = {"expressway": 10.5, "national_highway": 10.5, "state_highway": 9.5, "district_road": 9.0, "major_local_road": 9.5, "village_road": 7.0,
               "city_street": 8.5, "service_road": 5.0, "track": 4.0, "path": 1.6}
LANE_WIDTH_M = {"expressway": 3.5, "national_highway": 3.5, "state_highway": 3.5, "district_road": 3.25,
                "major_local_road": 3.0, "village_road": 3.0, "city_street": 3.0, "service_road": 3.0,
                "track": 3.0, "path": 1.5}
PAVED = {"asphalt", "paved", "concrete", "concrete:plates", "concrete:lanes", "paving_stones", "sett", "cobblestone"}


def classify(tags: dict) -> tuple[str, str]:
    """Return (road_class, class_source)."""
    hw = tags.get("highway", "")
    base = "path" if hw in WALK_ONLY else HIGHWAY_TO_CLASS.get(hw, "village_road")
    ref = tags.get("ref", "")
    best = None
    for pat, cls in _REF_PATTERNS:
        if pat.search(ref):
            best = cls if best is None or _CLASS_RANK.index(cls) < _CLASS_RANK.index(best) else best
    if best and hw not in WALK_ONLY and not hw.endswith("_link"):
        return best, "ref"
    return base, "highway_tag"


def parse_number(value: str | None) -> float | None:
    if not value:
        return None
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)", value)
    return float(m.group(1).replace(",", ".")) if m else None


def parse_oneway(tags: dict) -> int:
    """1 = forward, -1 = reverse, 0 = two-way."""
    v = tags.get("oneway", "").lower()
    if v in ("yes", "true", "1"):
        return 1
    if v in ("-1", "reverse"):
        return -1
    if v in ("no", "false", "0"):
        return 0
    if tags.get("highway") in ("motorway", "motorway_link") or tags.get("junction") in ("roundabout", "circular"):
        return 1
    return 0


def attributes(tags: dict) -> dict:
    hw = tags.get("highway", "")
    road_class, class_source = classify(tags)
    oneway = parse_oneway(tags)
    lanes_tag = parse_number(tags.get("lanes"))
    if lanes_tag and lanes_tag >= 1:
        lanes, lanes_source = int(lanes_tag), "tag"
    else:
        lanes, lanes_source = DEFAULT_LANES[road_class][1 if oneway else 0], "default"
    width_tag = parse_number(tags.get("width"))
    if width_tag and 1.0 <= width_tag <= 60.0:
        width, width_source = round(width_tag * TAGGED_WIDTH_SCALE, 2), "tag"
    else:
        width, width_source = round(lanes * LANE_WIDTH_M[road_class] * GAME_WIDTH_SCALE, 2), "default"
    if road_class != "path":
        width = max(width, MIN_WIDTH_M[road_class] if oneway == 0 else MIN_WIDTH_M[road_class] * 0.62)
    surface = tags.get("surface")
    surface_source = "tag" if surface else "default"
    if not surface:
        surface = "unpaved" if hw == "track" else ("paved" if hw in DRIVABLE else "unknown")
    layer = parse_number(tags.get("layer"))
    bridge = tags.get("bridge", "no") not in ("no", "")
    tunnel = tags.get("tunnel", "no") not in ("no", "")
    access = tags.get("motor_vehicle") or tags.get("access") or ""
    drivable = hw in DRIVABLE and access not in ("no", "private")
    tags_out = []
    if drivable:
        tags_out.append("drivable")
    if hw in WALK_ONLY or hw in ("residential", "living_street", "service", "unclassified"):
        tags_out.append("walkable")
    for flag, on in (("bridge", bridge), ("tunnel", tunnel), ("oneway", oneway != 0),
                     ("toll", tags.get("toll") == "yes"), ("roundabout", tags.get("junction") == "roundabout"),
                     ("lit", tags.get("lit") == "yes")):
        if on:
            tags_out.append(flag)
    return {
        "highway": hw,
        "road_class": road_class,
        "class_source": class_source,
        "ref": tags.get("ref", ""),
        "name": tags.get("name:en") or tags.get("name", ""),
        "name_local": tags.get("name:ta") or tags.get("name", ""),
        "lanes": lanes,
        "lanes_source": lanes_source,
        "width_m": width,
        "width_source": width_source,
        "surface": surface,
        "surface_source": surface_source,
        "paved": surface in PAVED or (surface_source == "default" and surface == "paved"),
        "oneway": oneway,
        "bridge": bridge,
        "tunnel": tunnel,
        "layer": int(layer) if layer is not None else (1 if bridge else (-1 if tunnel else 0)),
        "maxspeed_kmh": parse_number(tags.get("maxspeed")),
        "access": access,
        "drivable": drivable,
        "gameplay_tags": ",".join(tags_out),
    }


def junction_nodes(ways_node_ids: list[list[int]]) -> set[int]:
    """Node ids shared by more than one road way (or repeated inside one way), plus all way endpoints."""
    counts: Counter[int] = Counter()
    ends: set[int] = set()
    for ids in ways_node_ids:
        counts.update(set(ids))
        if ids:
            ends.add(ids[0])
            ends.add(ids[-1])
        # self-intersections (loops) also split
        seen = set()
        for n in ids[1:-1]:
            if n in seen:
                counts[n] += 1
            seen.add(n)
    return {n for n, c in counts.items() if c > 1} | ends


def split_at_junctions(node_ids: list[int], coords: list[tuple[float, float]], junctions: set[int]):
    """Yield (seq, node_slice, coord_slice) pieces of one way, split at junction nodes."""
    start = 0
    seq = 0
    for i in range(1, len(node_ids)):
        if node_ids[i] in junctions or i == len(node_ids) - 1:
            if i > start:
                yield seq, node_ids[start:i + 1], coords[start:i + 1]
                seq += 1
            start = i
