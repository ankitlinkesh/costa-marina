"""Stations and trains along the real rail network.

Real: the track geometry and the station positions and names (OSM). Designed: what stands there. Each OSM station is snapped to its nearest
surface track; platform segments are laid beside the track (or an elevated station hall over a metro viaduct), and trains are stood at
stations and at intervals along the lines: suburban EMUs and loco-hauled express trains on the main lines, metro sets on the metro.
The trains are static scenery (they do not run), and their positions are procedural (seeded), not a timetable. Underground lines are skipped.

Returns instance records for the vegetation/prop instancing path (species ids in vegetation.SPECIES).
"""
from __future__ import annotations

import numpy as np
import pyogrio
import shapely

from . import structures
from .terrain import sample_bilinear

SEED = 7757
EMU, LOCO, EXPRESS, METRO_CAR, PLATFORM, METRO_STATION = 46, 47, 48, 49, 50, 51
SNAP_M = 120.0                 # a station further than this from any surface track gets nothing
PLATFORM_SEG_M = 24.0
PLATFORM_SEGS = 7              # 168 m of platform at a main-line station
METRO_SEGS = 6
PLATFORM_OFFSET_M = 5.6        # track centre to platform centre
PLATFORM_CLEAR_M = 4.4         # a platform segment is dropped if another track runs closer than this to its centre line
TRACK_Z_M = 0.2                # rail top above the sampled track height
COACH_PITCH = {EMU: 21.6, EXPRESS: 22.6, METRO_CAR: 22.3}
LOCO_PITCH = 20.6
MAIN_TRAIN_EVERY_M = 3600.0
METRO_TRAIN_EVERY_M = 2600.0
STATION_TRAIN_P = 0.6


def _merged(geoms):
    if len(geoms) == 0:
        return []
    m = shapely.line_merge(shapely.union_all(np.asarray(geoms, dtype=object)))
    parts = list(m.geoms) if hasattr(m, "geoms") else [m]
    return [p for p in parts if p.geom_type == "LineString" and p.length > 30.0]


def rail_placements(gpkg, dem, tf, bounds=None) -> dict:
    """Arrays e, n, z (metres, DEM datum), yaw (Unreal degrees), species; plus counts for the report.

    `bounds` (min_e, min_n, max_e, max_n): only stations and trains inside the world are placed and counted."""
    def inside(x, y) -> bool:
        return bounds is None or (bounds[0] <= x < bounds[2] and bounds[1] <= y < bounds[3])
    rails = pyogrio.read_dataframe(gpkg, layer="railways")
    empty = {"e": np.zeros(0), "n": np.zeros(0), "z": np.zeros(0), "yaw": np.zeros(0), "species": np.zeros(0, np.uint8),
             "stations_main": 0, "stations_metro": 0, "stations_unplaced": 0, "trains": 0}
    if len(rails) == 0:
        return empty
    for col, default in (("layer", 0), ("usage", ""), ("service", "")):
        if col not in rails.columns:
            rails[col] = default
    rails = rails[~rails["tunnel"].fillna(False).astype(bool) & (rails["railway"] != "tram")].reset_index(drop=True)
    if len(rails) == 0:
        return empty
    cls = np.array([structures.rail_class(k, str(s or ""), str(u or "")) for k, s, u in zip(rails["railway"], rails["service"], rails["usage"])])
    geoms = rails.geometry.values
    way_tree = shapely.STRtree(geoms)
    is_bridge = rails["bridge"].fillna(False).to_numpy(bool)
    chain = np.full(len(rails), -1, int)
    bc = None
    if is_bridge.any():
        ib = np.nonzero(is_bridge)[0]
        clear = [structures.rail_clearance_m(k, int(l or 0)) for k, l in zip(rails["railway"].to_numpy()[ib], rails["layer"].to_numpy()[ib])]
        bc = structures.BridgeChains(geoms[ib], clear, dem, tf, sample_bilinear)
        chain[ib] = bc.chain_idx

    def track_z(xy):
        xy = np.asarray(xy, float).reshape(-1, 2)
        z = sample_bilinear(dem, tf, xy[:, 0], xy[:, 1])
        near = np.asarray(way_tree.nearest(shapely.points(xy)), int)
        ch = chain[near]
        on = ch >= 0
        if on.any():
            z[on] = bc.z(ch[on], xy[on])
        return z

    lines = {"main": _merged(geoms[cls == "main"]), "metro": _merged(geoms[cls == "metro"])}
    trees = {k: (shapely.STRtree(v) if v else None) for k, v in lines.items()}
    rng = np.random.default_rng(SEED)
    out_e, out_n, out_yaw, out_sp = [], [], [], []
    busy = {"main": {}, "metro": {}}          # line index -> list of (s0, s1) occupied by a train

    def at(line, s):
        p = line.interpolate(float(np.clip(s, 0.0, line.length)))
        q = line.interpolate(float(np.clip(s + 1.0, 0.0, line.length)))
        if q.equals(p):
            q, p2 = p, line.interpolate(float(np.clip(s - 1.0, 0.0, line.length)))
            t = np.array([q.x - p2.x, q.y - p2.y])
        else:
            t = np.array([q.x - p.x, q.y - p.y])
        t /= max(np.hypot(*t), 1e-9)
        return np.array([p.x, p.y]), t

    def put(xy, t, species):
        out_e.append(xy[0])
        out_n.append(xy[1])
        out_yaw.append(-np.degrees(np.arctan2(t[1], t[0])))
        out_sp.append(species)

    def add_train(kind, li, s_centre) -> bool:
        line = lines[kind][li]
        if kind == "metro":
            cars = [(METRO_CAR, COACH_PITCH[METRO_CAR])] * 4
        elif rng.random() < 0.6:
            cars = [(EMU, COACH_PITCH[EMU])] * 6
        else:
            cars = [(LOCO, LOCO_PITCH)] + [(EXPRESS, COACH_PITCH[EXPRESS])] * 9
        total = sum(p for _, p in cars)
        s0, s1 = s_centre - total / 2, s_centre + total / 2
        if s0 < 5.0 or s1 > line.length - 5.0:
            return False
        ends = (line.interpolate(s0), line.interpolate(s1))
        if not all(inside(p.x, p.y) for p in ends):
            return False
        if any(a < s1 + 15.0 and s0 - 15.0 < b for a, b in busy[kind].get(li, [])):
            return False
        busy[kind].setdefault(li, []).append((s0, s1))
        s = s0
        for species, pitch in cars:
            xy, t = at(line, s + pitch / 2)
            put(xy, t, species)
            s += pitch
        return True

    # ---- stations
    pois = pyogrio.read_dataframe(gpkg, layer="pois")
    st = pois[pois["kind"].astype(str).str.startswith("railway:")]
    n_main = n_metro = n_un = n_trains = 0
    all_tree = way_tree
    for geom, name in zip(st.geometry.values, st["name"].fillna("").astype(str)):
        pt = geom if geom.geom_type == "Point" else geom.representative_point()
        if not inside(pt.x, pt.y):
            continue
        best = None
        for kind in ("metro", "main"):
            if trees[kind] is None or ("metro" in name.lower() and kind == "main"):
                continue
            li = int(trees[kind].nearest(pt))
            d = lines[kind][li].distance(pt)
            if d <= SNAP_M and (best is None or d < best[0]):
                best = (d, kind, li)
        if best is None:
            n_un += 1
            continue
        _, kind, li = best
        line = lines[kind][li]
        s0 = line.project(pt)
        if kind == "main":
            n_main += 1
            for k in range(PLATFORM_SEGS):
                s = s0 + (k - (PLATFORM_SEGS - 1) / 2) * PLATFORM_SEG_M
                if s < 0 or s > line.length:
                    continue
                xy, t = at(line, s)
                nrm = np.array([-t[1], t[0]])
                for side in (1.0, -1.0):
                    c = xy + nrm * side * PLATFORM_OFFSET_M
                    probe = shapely.LineString([c - t * PLATFORM_SEG_M / 2, c + t * PLATFORM_SEG_M / 2])
                    near = all_tree.query(probe, predicate="dwithin", distance=PLATFORM_CLEAR_M)
                    if len(near) == 0:
                        put(c, t, PLATFORM)
        else:
            n_metro += 1
            for k in range(METRO_SEGS):
                s = s0 + (k - (METRO_SEGS - 1) / 2) * PLATFORM_SEG_M
                if s < 0 or s > line.length:
                    continue
                xy, t = at(line, s)
                # a double track: centre the hall between this track and its neighbour
                p = shapely.Point(xy)
                for oi in trees["metro"].query(p, predicate="dwithin", distance=8.0):
                    if int(oi) != li:
                        q = shapely.shortest_line(p, lines["metro"][int(oi)]).coords[1]
                        if np.hypot(q[0] - xy[0], q[1] - xy[1]) > 1.5:
                            xy = (xy + np.array(q)) / 2.0
                            break
                put(xy, t, METRO_STATION)
        if rng.random() < STATION_TRAIN_P and add_train(kind, li, s0):
            n_trains += 1

    # ---- trains out on the line
    for kind, every in (("main", MAIN_TRAIN_EVERY_M), ("metro", METRO_TRAIN_EVERY_M)):
        for li, line in enumerate(lines[kind]):
            s = float(rng.uniform(250.0, every))
            while s < line.length - 250.0:
                if add_train(kind, li, s):
                    n_trains += 1
                s += every * float(rng.uniform(0.7, 1.3))

    if not out_e:
        return {**empty, "stations_unplaced": n_un}
    e, n = np.array(out_e), np.array(out_n)
    z = track_z(np.column_stack([e, n])) + TRACK_Z_M
    return {"e": e, "n": n, "z": z, "yaw": np.array(out_yaw), "species": np.array(out_sp, np.uint8),
            "stations_main": n_main, "stations_metro": n_metro, "stations_unplaced": n_un, "trains": n_trains}
