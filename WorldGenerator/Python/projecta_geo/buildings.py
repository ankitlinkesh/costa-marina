"""Building attribute normalisation and height derivation.

Height priority:
  1. `height` tag                      -> height_source = "tag"
  2. `building:levels` (+ roof levels)  -> height_source = "levels_tag"
  3. deterministic procedural default  -> height_source = "procedural"

Procedural heights are NOT real-world data. They are chosen from a per-type range
using a hash of the OSM id, so they are identical every time the tile is rebuilt.
Footprints are never altered.
"""
from __future__ import annotations

import hashlib

from .roads import parse_number

FLOOR_HEIGHT_M = 3.2

# building tag -> (category, min_levels, max_levels) for procedural defaults
TYPE_RULES = {
    "house": ("residential", 1, 3), "detached": ("residential", 1, 3), "semidetached_house": ("residential", 1, 3),
    "terrace": ("residential", 2, 3), "residential": ("residential", 2, 4), "apartments": ("residential", 4, 10),
    "hut": ("residential", 1, 1), "shed": ("utility", 1, 1), "garage": ("utility", 1, 1), "garages": ("utility", 1, 1),
    "commercial": ("commercial", 2, 5), "retail": ("commercial", 1, 3), "office": ("commercial", 3, 8),
    "hotel": ("commercial", 3, 8), "supermarket": ("commercial", 1, 2), "kiosk": ("commercial", 1, 1),
    "industrial": ("industrial", 1, 2), "warehouse": ("industrial", 1, 2), "factory": ("industrial", 1, 3),
    "temple": ("religious", 1, 2), "church": ("religious", 1, 2), "mosque": ("religious", 1, 2),
    "religious": ("religious", 1, 2), "shrine": ("religious", 1, 1),
    "school": ("civic", 2, 3), "college": ("civic", 2, 4), "university": ("civic", 2, 4), "hospital": ("civic", 3, 6),
    "public": ("civic", 2, 3), "government": ("civic", 2, 4), "train_station": ("transport", 1, 2),
    "transportation": ("transport", 1, 2), "roof": ("utility", 1, 1), "construction": ("construction", 1, 3),
}
DEFAULT_RULE = ("unknown", 1, 3)


def stable_unit(key: str) -> float:
    """Deterministic value in [0, 1) from a string key."""
    return int.from_bytes(hashlib.sha1(key.encode()).digest()[:8], "big") / 2**64


def attributes(osm_type: str, osm_id: int, tags: dict) -> dict:
    btype = tags.get("building", "yes")
    category, lo, hi = TYPE_RULES.get(btype, DEFAULT_RULE)
    if tags.get("amenity") == "place_of_worship":
        category = "religious"
    height = parse_number(tags.get("height"))
    levels = parse_number(tags.get("building:levels"))
    roof_levels = parse_number(tags.get("roof:levels")) or 0
    min_height = parse_number(tags.get("min_height")) or 0.0
    if height and 2.0 <= height <= 400.0:
        h, src = height, "tag"
        lv = levels if levels else max(1, round(height / FLOOR_HEIGHT_M))
    elif levels and 1 <= levels <= 120:
        h, src, lv = (levels + roof_levels) * FLOOR_HEIGHT_M, "levels_tag", levels
    else:
        lv = lo + int(stable_unit(f"{osm_type}{osm_id}") * (hi - lo + 1))
        h, src = lv * FLOOR_HEIGHT_M, "procedural"
    return {
        "building": btype,
        "category": category,
        "name": tags.get("name:en") or tags.get("name", ""),
        "levels": int(lv),
        "height_m": round(float(h), 2),
        "min_height_m": float(min_height),
        "height_source": src,
        "roof_shape": tags.get("roof:shape", ""),
        "material": tags.get("building:material", ""),
        "colour": tags.get("building:colour", ""),
    }
