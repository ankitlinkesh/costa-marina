"""Merged road surfaces and road paint.

The importer used to draw every road segment as its own flat ribbon. Where roads meet, merge or run side by side the ribbons
overlapped at slightly different heights: steps, square ends, edge lines running across the other road, dirt slivers between the
halves of a dual carriageway, and a junction pad laid on top as a separate slab. Open-world driving games build one road surface
per area instead and draw the markings on it; this module does the same:

* surface: the union of every (non-bridge, non-tunnel) road footprint and the junction surfaces of junctions.py, with hairline
  gaps closed, clipped to the tile. Paved and unpaved roads are separate surfaces (unpaved never overlaps paved).
* the surface is cut along the terrain lattice (cell edges and one diagonal), so every triangle lies inside one terrain triangle
  and, draped on the DEM at its corners, follows the ground exactly instead of cutting through it.
* paint: lane dividers (dashed, or solid in the middle of a wide two-way road) and edge lines on main roads, generated from the
  centre lines and cut away wherever another road's surface or a junction surface lies, so no line crosses another road.
* skirts: the outline of the surface, for a short wall down into the ground (no visible lip at a low camera angle).

Designed geometry derived from OSM centre lines and widths (ODbL); labelled as such in the tile attribution.
"""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import box

PAVED_CODE, UNPAVED_CODE = 6, 3          # M_Road codes: 6 surface in plain metres, 3 unpaved laterite
CLOSE_M = 0.6                            # closes gaps narrower than 2 x this between neighbouring footprints
BLOCK_M = 1000.0                         # export blocks match the importer's 1 km chunks
HIGHWAY = {"national_highway", "state_highway", "expressway", "major_local_road"}
TOWN = {"district_road", "city_street", "village_road"}
UNPAVED_CLASSES = {"track", "path"}
DASH = {"highway": (4.5, 7.5), "town": (3.0, 4.5)}     # dash, gap (m)
LINE_W = {"highway": 0.15, "town": 0.12}
EDGE_INSET_M = 0.35
SKIRT_STEP_M = 5.0


def _bool(s):
    return s.fillna(False).astype(bool).to_numpy()


def footprints(roads):
    """(paved polygons array, unpaved polygons array, paved mask, unpaved mask) for the drawable surface roads."""
    surf = ~_bool(roads["bridge"]) & ~_bool(roads["tunnel"])
    cls = roads["road_class"].astype(str).to_numpy()
    paved = surf & _bool(roads["paved"]) & ~np.isin(cls, list(UNPAVED_CLASSES))
    unpaved = surf & ~paved
    w = roads["width_m"].astype(float).fillna(3.0).to_numpy()
    buf = shapely.buffer(roads.geometry.values, w / 2.0, cap_style="flat", join_style="round", quad_segs=4)
    return buf, paved, unpaved


def lattice_cut(geom, tf, step=None):
    """Triangles of `geom` cut along the terrain lattice (sample points at pixel centres, one diagonal per cell).
    Returns an (N, 3, 2) array of triangle corners in master metres."""
    if geom.is_empty:
        return np.zeros((0, 3, 2))
    a = tf.a if step is None else step
    e0, n0 = tf.c + 0.5 * tf.a, tf.f + 0.5 * tf.e            # first sample point (top-left); tf.e < 0
    minx, miny, maxx, maxy = geom.bounds
    i0, i1 = int(np.floor((minx - e0) / a)), int(np.ceil((maxx - e0) / a))
    j0, j1 = int(np.floor((n0 - maxy) / a)), int(np.ceil((n0 - miny) / a))
    ii, jj = np.meshgrid(np.arange(i0, i1), np.arange(j0, j1))
    ii, jj = ii.ravel(), jj.ravel()
    x0, x1 = e0 + ii * a, e0 + (ii + 1) * a
    y0, y1 = n0 - jj * a, n0 - (jj + 1) * a                   # y0 north edge, y1 south edge
    cells = shapely.box(x0, y1, x1, y0)
    shapely.prepare(geom)
    hit = shapely.intersects(geom, cells)
    x0, x1, y0, y1 = x0[hit], x1[hit], y0[hit], y1[hit]
    # two triangles per cell, split along the NW-SE diagonal
    ta = shapely.polygons(np.stack([np.c_[x0, y0], np.c_[x1, y0], np.c_[x1, y1], np.c_[x0, y0]], axis=1))
    tb = shapely.polygons(np.stack([np.c_[x0, y0], np.c_[x1, y1], np.c_[x0, y1], np.c_[x0, y0]], axis=1))
    pieces = shapely.intersection(np.concatenate([ta, tb]), geom)
    pieces = pieces[~shapely.is_empty(pieces) & (shapely.area(pieces) > 1e-4)]
    tris = shapely.constrained_delaunay_triangles(pieces)
    parts = shapely.get_parts(shapely.get_parts(tris))
    parts = parts[shapely.get_type_id(parts) == 3]
    if len(parts) == 0:
        return np.zeros((0, 3, 2))
    ring = shapely.get_coordinates(shapely.get_exterior_ring(parts)).reshape(len(parts), 4, 2)[:, :3]
    # keep counter-clockwise (seen from above in master axes; the importer flips with the Y axis)
    cross = (ring[:, 1, 0] - ring[:, 0, 0]) * (ring[:, 2, 1] - ring[:, 0, 1]) - (ring[:, 2, 0] - ring[:, 0, 0]) * (ring[:, 1, 1] - ring[:, 0, 1])
    ring[cross < 0] = ring[cross < 0][:, ::-1]
    return ring[np.abs(cross) > 1e-6]


def blocks(tris, code, drape):
    """Group triangles into 1 km blocks (by centroid) with shared vertices. drape(xy (N,2)) -> list of [x, y, z] cm."""
    out = []
    if len(tris) == 0:
        return out
    cen = tris.mean(axis=1)
    key = np.floor(cen / BLOCK_M).astype(np.int64)
    order = np.lexsort((key[:, 1], key[:, 0]))
    tris, key = tris[order], key[order]
    starts = np.flatnonzero(np.r_[True, np.any(key[1:] != key[:-1], axis=1)])
    ends = np.r_[starts[1:], len(tris)]
    for s, e in zip(starts, ends):
        pts = np.round(tris[s:e].reshape(-1, 2), 3)
        uniq, inv = np.unique(pts, axis=0, return_inverse=True)
        out.append({"code": code, "verts_cm": drape(uniq), "tris": inv.reshape(-1).astype(int).tolist()})
    return out


def _dashes(line, dash, gap):
    """2-point dash segments along a LineString (numpy interpolation on the cumulative length)."""
    xy = shapely.get_coordinates(line)
    if len(xy) < 2:
        return []
    d = np.r_[0.0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    if d[-1] < dash:
        return []
    starts = np.arange(gap * 0.5, d[-1] - dash, dash + gap)
    if len(starts) == 0:
        return []
    s, e = starts, starts + dash
    ax, ay = np.interp(s, d, xy[:, 0]), np.interp(s, d, xy[:, 1])
    bx, by = np.interp(e, d, xy[:, 0]), np.interp(e, d, xy[:, 1])
    return [np.array([[ax[k], ay[k]], [bx[k], by[k]]]) for k in range(len(s))]


def _densify(line, step=SKIRT_STEP_M):
    return shapely.get_coordinates(shapely.segmentize(line, step))


def paint_lines(roads, pad_polys, clip):
    """Road markings inside `clip`: list of (xy (N,2) master metres, width_m)."""
    buf, paved, _ = footprints(roads)
    cls = roads["road_class"].astype(str).to_numpy()
    lanes = roads["lanes"].astype(float).fillna(0).to_numpy()
    width = roads["width_m"].astype(float).fillna(3.0).to_numpy()
    oneway = _bool(roads["oneway"]) if "oneway" in roads else np.zeros(len(roads), bool)
    geoms = roads.geometry.values
    marked = paved & (np.isin(cls, list(HIGHWAY)) | np.isin(cls, list(TOWN))) & shapely.intersects(geoms, clip)
    pads = np.asarray(pad_polys, dtype=object)
    ptree = shapely.STRtree(pads) if len(pads) else None
    tree = shapely.STRtree(buf)
    out = []
    for i in np.flatnonzero(marked):
        kind = "highway" if cls[i] in HIGHWAY else "town"
        w, g = width[i], geoms[i]
        n = int(lanes[i]) if lanes[i] >= 1 else (2 if w >= 5.5 else 1)
        n = max(1, min(n, int(w // 2.6) or 1))
        # only the neighbours and junction surfaces that touch this road (a tile-wide union made this ~2 s per road)
        others = [buf[k] for k in tree.query(buf[i], predicate="intersects") if k != i]
        if ptree is not None:
            others += list(pads[ptree.query(buf[i], predicate="intersects")])
        mask = shapely.union_all(others) if others else shapely.Polygon()
        lw = LINE_W[kind]
        offsets = []
        for k in range(1, n):
            off = -w / 2 + k * w / n
            solid = (not oneway[i]) and n >= 4 and k == n // 2
            offsets.append((off, solid))
        if kind == "highway" and w >= 6.0:
            offsets += [(-w / 2 + EDGE_INSET_M, True), (w / 2 - EDGE_INSET_M, True)]
        for off, solid in offsets:
            ln = g if abs(off) < 1e-3 else shapely.offset_curve(g, off, join_style="round")
            if ln is None or ln.is_empty:
                continue
            ln = shapely.difference(ln, mask).intersection(clip)
            for part in shapely.get_parts(ln):
                if part.geom_type != "LineString" or part.length < 1.0:
                    continue
                if solid:
                    out.append((_densify(part), lw))
                else:
                    out.extend((seg, lw) for seg in _dashes(part, *DASH[kind]))
    return out


def surfaces(roads, pad_polys, bounds, tf, block_cells=10):
    """Triangles (master metres) of the paved and unpaved surfaces and the outline lines, built block by block
    (blocks of block_cells x block_cells terrain cells, aligned with the lattice) so no operation touches the whole network."""
    buf, paved, unpaved = footprints(roads)
    pads = np.asarray(pad_polys, dtype=object)
    tree_b = shapely.STRtree(buf)
    tree_p = shapely.STRtree(pads) if len(pads) else None
    a = tf.a
    e0, n0 = tf.c + 0.5 * tf.a, tf.f + 0.5 * tf.e
    bs = a * block_cells
    minx, miny, maxx, maxy = bounds
    kx0, kx1 = int(np.floor((minx - e0) / bs)), int(np.ceil((maxx - e0) / bs))
    ky0, ky1 = int(np.floor((n0 - maxy) / bs)), int(np.ceil((n0 - miny) / bs))
    tri_p, tri_u, outline = [], [], []
    for kx in range(kx0, kx1):
        bx0, bx1 = max(e0 + kx * bs, minx), min(e0 + (kx + 1) * bs, maxx)
        if bx1 <= bx0:
            continue
        for ky in range(ky0, ky1):
            by1, by0 = min(n0 - ky * bs, maxy), max(n0 - (ky + 1) * bs, miny)
            if by1 <= by0:
                continue
            q = box(bx0 - 3.0, by0 - 3.0, bx1 + 3.0, by1 + 3.0)
            idx = tree_b.query(q, predicate="intersects")
            if len(idx) == 0:
                continue
            pidx = tree_p.query(q, predicate="intersects") if tree_p is not None else []
            pav_parts = list(buf[idx[paved[idx]]]) + list(pads[pidx])
            pav = shapely.union_all(pav_parts) if pav_parts else shapely.Polygon()
            if not pav.is_empty:
                pav = pav.buffer(CLOSE_M, join_style="mitre").buffer(-CLOSE_M, join_style="round", quad_segs=4)
            up = list(buf[idx[unpaved[idx]]])
            unp = shapely.union_all(up) if up else shapely.Polygon()
            if not unp.is_empty and not pav.is_empty:
                unp = unp.difference(pav)
            rect = box(bx0, by0, bx1, by1)
            seam = rect.exterior.buffer(0.02)
            for g, dst in ((pav, tri_p), (unp, tri_u)):
                if g.is_empty:
                    continue
                g = shapely.clip_by_rect(g, bx0, by0, bx1, by1)
                if g.is_empty:
                    continue
                dst.append(lattice_cut(g, tf))
                ol = shapely.difference(g.boundary, seam)
                outline.extend(p for p in shapely.get_parts(ol) if p.geom_type == "LineString" and p.length > 0.5)
    cat = lambda L: np.concatenate(L) if L else np.zeros((0, 3, 2))
    return cat(tri_p), cat(tri_u), outline


def build_tile(roads, pad_polys, bounds, tf, drape):
    """Everything for one tile. drape(xy) -> list of [x, y, z] Unreal cm on the terrain."""
    tp, tu, outline = surfaces(roads, pad_polys, bounds, tf)
    surf = blocks(tp, PAVED_CODE, drape) + blocks(tu, UNPAVED_CODE, drape)
    paint = [{"points_cm": drape(xy), "width_m": w} for xy, w in paint_lines(roads, pad_polys, box(*bounds))]
    sk = [{"points_cm": drape(_densify(l))} for l in outline]
    return {"road_surfaces": surf, "road_paint": paint, "road_skirts": sk}
