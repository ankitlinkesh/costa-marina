"""Keep buildings off the (widened) roads.

Roads are drawn wider than OSM measures them (roads.py, GAME_WIDTH_SCALE) so the game is pleasant to drive, while buildings keep their OSM
footprints. In Chennai most buildings stand right at the road edge, so the wider roads ran into about 40 % of them, and a few hundred
footprints lie across a lane's centre line (lanes that end at a gate, or mapping that overlaps). Here every building footprint is trimmed
back to clear the drivable road surface plus a small margin; a building is dropped if a road centre line crosses it or too little of it
is left. Tunnels are ignored; bridge decks (with ramps) trim buildings but never drop them. Hand-modelled landmarks are never touched.

This is a designed adjustment of real outlines, labelled as such (footprint_trimmed / dropped counts in the tile stats).
"""
from __future__ import annotations

import numpy as np
import shapely

MARGIN_M = 0.3          # kerb gap between the road surface and a wall
MIN_KEEP_SHARE = 0.4    # drop a building when less than this share of its footprint survives
MIN_PART_M2 = 8.0       # drop slivers left over by the cut


def clear_buildings(buildings, roads, protect_ids=()) -> tuple:
    """Returns (buildings with trimmed geometry and dropped rows removed, stats dict). `buildings` and `roads` are GeoDataFrames."""
    drive = roads[roads["drivable"].fillna(False).astype(bool) & ~roads["bridge"].fillna(False).astype(bool)
                  & ~roads["tunnel"].fillna(False).astype(bool)]
    width = drive["width_m"].astype(float).fillna(4.0).to_numpy()
    surface = shapely.buffer(drive.geometry.values, width / 2.0 + MARGIN_M, cap_style="flat", join_style="mitre")
    # bridge decks and their ramps: the trim (never the drop) also clears them, otherwise a ramp ran straight into a building
    # (OSM maps buildings under high flyovers too, but there the cut only removes the strip under the deck)
    br = roads[roads["drivable"].fillna(False).astype(bool) & roads["bridge"].fillna(False).astype(bool)]
    if len(br):
        bw = br["width_m"].astype(float).fillna(6.0).to_numpy()
        surface = np.concatenate([surface, shapely.buffer(br.geometry.values, bw / 2.0 + 1.0, cap_style="flat", join_style="mitre")])
    lines = drive.geometry.values
    geoms = buildings.geometry.values.copy()
    # repair self-crossing outlines (about 200 in the OSM data): they fold walls and roofs in the engine
    bad = ~shapely.is_valid(geoms)
    repaired = int(bad.sum())
    for i in np.flatnonzero(bad):
        fixed = [q for q in shapely.get_parts(shapely.make_valid(geoms[i])) if q.geom_type == "Polygon" and q.area >= MIN_PART_M2]
        geoms[i] = (fixed[0] if len(fixed) == 1 else shapely.MultiPolygon(fixed)) if fixed else geoms[i].buffer(0)
    protected = np.isin(buildings["osm_id"].astype(np.int64).to_numpy(), np.asarray(list(protect_ids), np.int64))

    crossed = np.zeros(len(buildings), bool)
    bi, _ = shapely.STRtree(lines).query(geoms, predicate="crosses")
    crossed[bi] = True
    bi2, _ = shapely.STRtree(lines).query(geoms, predicate="within")   # a short lane wholly inside a footprint
    crossed[bi2] = True

    bi, ri = shapely.STRtree(surface).query(geoms, predicate="intersects")
    order = np.argsort(bi, kind="stable")
    bi, ri = bi[order], ri[order]
    starts = np.flatnonzero(np.r_[True, bi[1:] != bi[:-1]]) if len(bi) else np.zeros(0, int)
    ends = np.r_[starts[1:], len(bi)]
    drop = np.zeros(len(buildings), bool)
    trimmed = 0
    for s, e in zip(starts, ends):
        i = bi[s]
        if protected[i]:
            continue
        if crossed[i]:
            drop[i] = True
            continue
        g = geoms[i]
        cut = shapely.difference(g, shapely.union_all(surface[ri[s:e]]))
        parts = [p for p in shapely.get_parts(cut) if p.geom_type == "Polygon" and p.area >= MIN_PART_M2]
        if not parts or sum(p.area for p in parts) < MIN_KEEP_SHARE * g.area:
            drop[i] = True
            continue
        new = parts[0] if len(parts) == 1 else shapely.MultiPolygon(parts)
        if not new.equals(g):
            geoms[i] = new
            trimmed += 1
    drop |= crossed & ~protected
    out = buildings.copy()
    out["geometry"] = geoms
    out = out[~drop].reset_index(drop=True)
    return out, {"buildings_in": int(len(buildings)), "trimmed": int(trimmed), "dropped": int(drop.sum()),
                 "dropped_crossed_by_road": int((crossed & ~protected).sum()), "repaired": repaired, "margin_m": MARGIN_M}
