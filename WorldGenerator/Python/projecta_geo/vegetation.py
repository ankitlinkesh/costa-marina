"""Vegetation scatter: tree and shrub instances per L2 tile, for Unreal instanced meshes.

Where vegetation goes comes from real data: the land-cover raster (OSM forest, parks, farmland, urban land use, the
derived coastal sand belt) decides the density, and OSM buildings and roads are kept clear. WHICH trees grow there is
not mapped by any open dataset at this scale, so species, exact positions, sizes and orientation are procedural
(seeded, deterministic) and labelled as such in the output. Species mix follows common Chennai/ECR vegetation:
coconut palms around homes and fields, broadleaf shade trees (neem, rain tree, banyan type), casuarina belts on the
coastal sand, shrubs in scrub and wetland.

Heights are bilinear samples of the same DEM as the terrain. The DEM is a surface model (Copernicus GLO-30), so in
dense forest the "ground" already includes canopy height; trees there stand on that surface.

Output: Data/Generated/unreal/<world>/vegetation/<tile_id>.bin, a flat array of VEG_DTYPE records
(little-endian, Unreal cm relative to the world origin), plus vegetation.json describing the layout.
"""
from __future__ import annotations

import json

import numpy as np
import pyogrio
import shapely
from PIL import Image
from rasterio.features import rasterize
from rasterio.transform import Affine

from .config import GENERATED_DIR, PROCESSED_DIR, ensure_dir
from .crs import master_to_unreal
from .regions import world_origin
from .terrain import grid_spec, load_dem, sample_bilinear

VEG_DTYPE = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("yaw", "<f4"), ("scale", "<f4"),
                      ("species", "u1"), ("pad", "u1", 3)])

# Mesh variants built by the Unreal importer (ProjectAVegetation.cpp); ids must match.
SPECIES = {0: "coconut_a", 1: "coconut_b", 2: "broadleaf_a", 3: "broadleaf_b", 4: "casuarina", 5: "shrub",
           6: "flame_tree", 7: "jacaranda", 8: "golden_shower", 9: "bougainvillea",
           10: "lamp_post", 11: "festival_bunting", 12: "rock_a", 13: "rock_b"}   # 10-11 are street props that share the instancing path
# 20 hand-built (Blender, Tools/blender_scripts/trees) designed tree species, ids 14-33, replace the first procedural trees (ids 0-4, 6-8).
SPECIES.update({14: "mango", 15: "neem", 16: "tamarind", 17: "peepal", 18: "rain_tree", 19: "banyan", 20: "jamun", 21: "pongamia", 22: "ashoka",
                23: "coconut_c", 24: "coconut_d", 25: "palmyra", 26: "areca", 27: "casuarina_b", 28: "gulmohar", 29: "jacaranda_b",
                30: "golden_shower_b", 31: "copperpod", 32: "frangipani", 33: "banana"})
# Street life (Tools/blender_scripts/trees/props.py), ids 34-45: parked vehicles, utility poles with wires, bus shelter, hoarding. Designed, not surveyed.
SPECIES.update({34: "hatch_white", 35: "hatch_red", 36: "sedan_silver", 37: "sedan_blue", 38: "suv_grey", 39: "autorickshaw", 40: "motorcycle", 41: "city_bus",
                42: "utility_span", 43: "utility_span_transformer", 44: "bus_shelter", 45: "hoarding"})
# Rail scenery (railprops.py), ids 46-51: train cars standing on the real tracks, platforms and metro station halls at the real stations.
SPECIES.update({46: "emu_coach", 47: "express_loco", 48: "express_coach", 49: "metro_car", 50: "station_platform", 51: "metro_station"})
# Trees v2 (Tools/blender_scripts/trees/trees_v2.py), ids 52-219: 14 Chennai species x 12 variants (young .. old, leaning, windswept,
# sparse, lush, in bloom). Designed trees: species and proportions follow the real plants, individual trees are procedural.
# Order = trees_v2.FAMILIES = ProjectAVegetation TreeV2Families (ids 148-219 added 2026-11-24 to retire the scanned stand-ins).
V2_FAMILIES = ["coconut", "palmyra", "neem", "rain_tree", "banyan", "mango", "gulmohar", "ashoka",
               "tamarind", "peepal", "jamun", "pongamia", "copperpod", "casuarina"]
V2 = {f: tuple(52 + 12 * k + v for v in range(12)) for k, f in enumerate(V2_FAMILIES)}
SPECIES.update({i: "%s_v%02d" % (f, v) for f, ids in V2.items() for v, i in enumerate(ids)})
VEHICLE_IDS = np.array([34, 35, 36, 37, 38, 39, 40], np.uint8)
VEHICLE_WEIGHTS = np.array([0.22, 0.10, 0.16, 0.10, 0.10, 0.20, 0.12])
PARKED_SPACING_M = 11.0
PARKED_OFFSET_M = 1.5                                     # from the road edge to the vehicle's centre line
PARKED_KEEP = 0.30
PARKED_CLASSES = {"district_road": "street", "city_street": "street", "village_road": "street", "major_local_road": "street"}
SPAN_SPACING_M = 34.0
SPAN_OFFSET_M = 3.4
SPAN_KEEP = 0.9
SPAN_CLASSES = {"national_highway": "highway", "state_highway": "highway", "major_local_road": "highway", "district_road": "street", "city_street": "street"}
SHELTER_SPACING_M = 240.0
SHELTER_KEEP = 0.5
HOARDING_SPACING_M = 310.0
HOARDING_KEEP = 0.35
HOARDING_CLASSES = {"national_highway": "highway", "state_highway": "highway", "major_local_road": "highway"}
# a species repeated in a tuple is drawn proportionally more often
# weights by repetition: coconuts dominate the palms (palmyra on open and coastal land); neem and mango are the commonest
# shade trees, then tamarind and pongamia, ashoka columns, rain trees, peepal, jamun and the odd banyan. The old ids that the
# importer swaps for Poly Haven "island tree" scans (16 tamarind, 17 peepal, 20 jamun, 21 pongamia, 27 casuarina_b, 30 golden
# shower, 31 copperpod, 32 frangipani) are no longer planted; v2 generators replace them. 29 (jacaranda scan) and the palm/shrub
# scans 26 areca, 5 shrub, 33 banana are not island trees and stay.
FAMILY_VARIANTS = {"coconut": V2["coconut"] * 3 + V2["palmyra"] + (26,),
                   "broadleaf": V2["neem"] * 3 + V2["mango"] * 2 + V2["ashoka"] + V2["rain_tree"] + V2["banyan"][:6]
                   + V2["tamarind"] + V2["pongamia"] + V2["peepal"][::2] + V2["jamun"][::2],
                   "casuarina": V2["casuarina"], "shrub": (5, 5, 5, 5, 33),
                   "flowering": V2["gulmohar"] * 2 + V2["copperpod"] * 2 + (29,) * 4}
SHADE_TREES = np.array(FAMILY_VARIANTS["broadleaf"], np.uint8)
COCONUTS = np.array(FAMILY_VARIANTS["coconut"], np.uint8)
FLOWERING = np.array(FAMILY_VARIANTS["flowering"], np.uint8)
CASUARINAS = np.array(FAMILY_VARIANTS["casuarina"], np.uint8)
NONFLOWERING_TREES = (0, 1, 2, 3, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26) + tuple(
    i for f in V2_FAMILIES if f not in ("gulmohar", "copperpod") for i in V2[f])

# Designed areas (zones raster value 0, see zones.py) are planted for beauty, not copied from anywhere: lusher, with flowering trees
# (flame tree, jacaranda, golden shower), flowering shrubs, and tree-lined roads. All of this is procedural and labelled as designed.
DESIGNED_DENSITY_MULT = 1.12
DESIGNED_MIN_TREES_HA = {0: 30, 5: 40, 9: 34, 10: 22}     # towns and gardens get at least this many trees per hectare
DESIGNED_FLOWER_SHARE = 0.32                              # share of trees that are flowering species (not in forest or on the sand belt)
DESIGNED_SHRUB_BLOOM_SHARE = 0.30                         # share of shrubs that are bougainvillea
NO_FLOWER_CLASSES = (4, 12)
AVENUE_SPACING_M = 14.0
AVENUE_OFFSET_M = 4.0                                     # from the road edge
ROCK_CELL_M = 60.0
ROCK_P = 0.035                                            # outcrop clusters per cell in designed areas (x2.6 on scrub and bare ground)
ROCK_NO = (1, 2, 3, 8, 10, 12)                            # not on water, sand, wetland, dense urban
LAMP_SPACING_M = 42.0
LAMP_OFFSET_M = 0.2                                       # from the road edge: on the kerb line
LAMP_KEEP = 0.75
LAMP_CLASSES = {"national_highway": "highway", "state_highway": "highway", "expressway": "highway", "major_local_road": "highway",
                "district_road": "street", "city_street": "street"}
BUNTING_SPACING_M = 95.0
BUNTING_KEEP = 0.55                                       # designed streets only
BUNTING_CLASSES = {"district_road": "street", "city_street": "street", "village_road": "street"}
BUNTING_POLE_MARGIN_M = 2.2                               # poles stand this far beyond the road edge
AVENUE_CLASSES = {"national_highway": "highway", "state_highway": "highway", "expressway": "highway", "major_local_road": "highway",
                  "district_road": "street", "city_street": "street", "village_road": "street"}

# Per land-cover class (ids from landcover.py): trees/ha, shrubs/ha, tree family weights. Procedural densities.
RULES = {
    0: (16, 12, {"coconut": 0.5, "broadleaf": 0.5}),                      # unmapped
    4: (110, 30, {"broadleaf": 0.8, "coconut": 0.08, "casuarina": 0.12}),  # forest
    5: (35, 15, {"broadleaf": 0.6, "coconut": 0.3, "casuarina": 0.1}),     # grass, parks
    6: (18, 120, {"broadleaf": 0.8, "coconut": 0.2}),                      # scrub
    7: (4, 4, {"coconut": 0.75, "broadleaf": 0.25}),                       # agriculture (field bunds)
    8: (3, 40, {"coconut": 0.3, "broadleaf": 0.7}),                        # wetland
    9: (40, 14, {"coconut": 0.55, "broadleaf": 0.45}),                     # residential
    10: (12, 6, {"coconut": 0.4, "broadleaf": 0.6}),                       # dense urban
    11: (2, 10, {"broadleaf": 1.0}),                                       # bare
    12: (45, 10, {"casuarina": 0.75, "coconut": 0.25}),                    # coastal sand belt
}
CANDIDATE_SPACING_M = 4.0  # one candidate per 16 m^2
MASK_RES_M = 2.0
BUILDING_CLEARANCE_M = 2.0
ROAD_CLEARANCE_M = 1.5
RAIL_CLEARANCE_M = 5.0     # half-width kept clear around a railway centre line
SCALE_RANGE = (0.75, 1.25)
SEED = 7755


def _value_noise(rng, shape_px, cell_px):
    """Smooth noise in [0,1] for grouping trees into groves (bilinear upsampled random lattice)."""
    gh, gw = shape_px[0] // cell_px + 2, shape_px[1] // cell_px + 2
    g = rng.random((gh, gw)).astype(np.float32)
    ys = np.arange(shape_px[0], dtype=np.float32) / cell_px
    xs = np.arange(shape_px[1], dtype=np.float32) / cell_px
    y0, x0 = ys.astype(int), xs.astype(int)
    fy, fx = (ys - y0)[:, None], (xs - x0)[None, :]
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a, b = g[y0][:, x0], g[y0][:, x0 + 1]
    c, d = g[y0 + 1][:, x0], g[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def _clear_mask(bounds, gpkg):
    """True where vegetation must not grow: building footprints and road corridors (+ clearance)."""
    min_e, min_n, max_e, max_n = bounds
    w, h = int(round((max_e - min_e) / MASK_RES_M)), int(round((max_n - min_n) / MASK_RES_M))
    tf = Affine(MASK_RES_M, 0, min_e, 0, -MASK_RES_M, max_n)
    pad = 30.0
    bb = (min_e - pad, min_n - pad, max_e + pad, max_n + pad)
    shapes = []
    b = pyogrio.read_dataframe(gpkg, layer="buildings", columns=[], bbox=bb)
    if len(b):
        shapes.extend(shapely.buffer(b.geometry.values, BUILDING_CLEARANCE_M, quad_segs=2))
    r = pyogrio.read_dataframe(gpkg, layer="road_segments", columns=["width_m", "tunnel"], bbox=bb)
    if len(r):
        r = r[~r["tunnel"].fillna(False).astype(bool)]
        half = r["width_m"].fillna(3.0).to_numpy(float) / 2 + ROAD_CLEARANCE_M
        shapes.extend(shapely.buffer(r.geometry.values, half, quad_segs=2, cap_style="flat"))
    # railway corridors: track bed plus the cess either side (trees and shrubs grew on the tracks)
    try:
        rl = pyogrio.read_dataframe(gpkg, layer="railways", columns=[], bbox=bb)
    except Exception:
        rl = []
    if len(rl):
        shapes.extend(shapely.buffer(rl.geometry.values, RAIL_CLEARANCE_M, quad_segs=2, cap_style="flat"))
    if not shapes:
        return np.zeros((h, w), bool), tf
    m = rasterize(((g, 1) for g in shapes if g is not None and not g.is_empty), out_shape=(h, w), transform=tf,
                  fill=0, dtype=np.uint8, all_touched=True)
    return m > 0, tf


def _on_road_surface(tile, gpkg, e, n):
    """True for points that lie on any (non-tunnel) road surface of the tile."""
    if len(e) == 0:
        return np.zeros(0, bool)
    min_e, min_n, max_e, max_n = tile.bounds
    bb = (min_e - 30.0, min_n - 30.0, max_e + 30.0, max_n + 30.0)
    r = pyogrio.read_dataframe(gpkg, layer="road_segments", columns=["width_m", "tunnel"], bbox=bb)
    r = r[~r["tunnel"].fillna(False).astype(bool)]
    if not len(r):
        return np.zeros(len(e), bool)
    surf = shapely.buffer(r.geometry.values, r["width_m"].fillna(3.0).to_numpy(float) / 2, quad_segs=2, cap_style="flat")
    pi, _ = shapely.STRtree(surf).query(shapely.points(e, n), predicate="intersects")
    hit = np.zeros(len(e), bool)
    hit[pi] = True
    return hit


def avenue_candidates(tile, gpkg, rng, spacing=None, offset=None, classes=None, centre=False, jitter_along=0.25):
    """Positions for roadside trees along (non-bridge, non-tunnel) roads, both sides, with a per-segment species draw.
    Returns e, n, is_highway (bool), roll (0..1 per segment), variant (0..2 per segment), tangent east, tangent north, road width (m),
    side (+1/-1). centre=True puts the points on the road centre line instead of beside it."""
    spacing = AVENUE_SPACING_M if spacing is None else spacing
    offset = AVENUE_OFFSET_M if offset is None else offset
    classes = AVENUE_CLASSES if classes is None else classes
    min_e, min_n, max_e, max_n = tile.bounds
    bb = (min_e - 20, min_n - 20, max_e + 20, max_n + 20)
    r = pyogrio.read_dataframe(gpkg, layer="road_segments", columns=["road_class", "width_m", "bridge", "tunnel"], bbox=bb)
    empty = (np.zeros(0),) * 9
    if len(r) == 0:
        return empty
    r = r[r["road_class"].isin(classes) & ~r["bridge"].fillna(False).astype(bool) & ~r["tunnel"].fillna(False).astype(bool)]
    if len(r) == 0:
        return empty
    geoms = r.geometry.values
    length = shapely.length(geoms)
    cnt = np.floor(length / spacing).astype(int)
    total = int(cnt.sum())
    if total == 0:
        return empty
    rep = np.repeat(np.arange(len(r)), cnt)
    k = np.arange(total) - np.repeat(np.cumsum(cnt) - cnt, cnt)
    width = r["width_m"].fillna(5.0).to_numpy(float)[rep]
    half = np.zeros(total) if centre else width / 2.0 + offset
    seg_hw = np.array([classes[c] == "highway" for c in r["road_class"]])
    seg_roll, seg_var = rng.random(len(r)), rng.integers(0, 3, len(r))
    outs = []
    for side in ((1.0,) if centre else (1.0, -1.0)):
        d = (k + 0.5 + rng.uniform(-jitter_along, jitter_along, total)) * spacing
        p0 = shapely.line_interpolate_point(geoms[rep], d)
        p1 = shapely.line_interpolate_point(geoms[rep], np.minimum(d + 1.0, length[rep]))
        x0, y0 = shapely.get_x(p0), shapely.get_y(p0)
        dx, dy = shapely.get_x(p1) - x0, shapely.get_y(p1) - y0
        norm = np.maximum(np.hypot(dx, dy), 1e-6)
        jit = 0.0 if centre else 0.8
        e = x0 - dy / norm * side * half + rng.uniform(-jit, jit, total)
        n = y0 + dx / norm * side * half + rng.uniform(-jit, jit, total)
        outs.append((e, n, dx / norm, dy / norm, np.full(total, side)))
    e = np.concatenate([o[0] for o in outs])
    n = np.concatenate([o[1] for o in outs])
    tx = np.concatenate([o[2] for o in outs])
    ty = np.concatenate([o[3] for o in outs])
    sd = np.concatenate([o[4] for o in outs])
    rr = np.concatenate([rep] * len(outs))
    return e, n, seg_hw[rr], seg_roll[rr], seg_var[rr], tx, ty, np.concatenate([width] * len(outs)), sd


def avenue_species(is_highway, roll, var, rng):
    """Roadside species: flowering trees on streets and some highways, coconut palms, shade trees, casuarina on highways."""
    sp = np.empty(len(roll), np.uint8)
    flower = np.where(is_highway, roll < 0.30, roll < 0.55)
    coconut = ~flower & np.where(is_highway, roll < 0.55, roll < 0.75)
    casuarina = ~flower & ~coconut & is_highway & (roll < 0.75)
    sp[:] = SHADE_TREES[rng.integers(0, len(SHADE_TREES), len(roll))]   # shade trees by default
    # one casuarina variant per road segment (a planted row), picked from the segment roll so no extra draw is taken from rng
    sp[casuarina] = CASUARINAS[((roll[casuarina] - 0.55) / 0.2 * len(CASUARINAS)).astype(int).clip(0, len(CASUARINAS) - 1)]
    sp[coconut] = COCONUTS[rng.integers(0, len(COCONUTS), int(coconut.sum()))]
    sp[flower] = FLOWERING[(var[flower] + rng.integers(0, 3, int(flower.sum()))) % len(FLOWERING)]
    return sp


def scatter_tile(tile, cls_map, spec, dem, dem_tf, origin, gpkg, sea_floor_m, zones=None):
    min_e, min_n, max_e, max_n = tile.bounds
    rng = np.random.default_rng([SEED, tile.col, tile.row])
    n = int(round((max_e - min_e) / CANDIDATE_SPACING_M))
    # jittered grid of candidates, half-open on the tile so neighbours never duplicate
    gx, gy = np.meshgrid(np.arange(n), np.arange(n))
    e = min_e + (gx.ravel() + rng.random(n * n)) * CANDIDATE_SPACING_M
    nn = min_n + (gy.ravel() + rng.random(n * n)) * CANDIDATE_SPACING_M

    res = spec["res"]
    gmin_e, _, _, gmax_n = spec["bounds"]
    col = np.clip(np.rint((e - gmin_e) / res).astype(int), 0, cls_map.shape[1] - 1)
    row = np.clip(np.rint((gmax_n - nn) / res).astype(int), 0, cls_map.shape[0] - 1)
    cls = cls_map[row, col]

    trees_ha = np.zeros(256, np.float32)
    shrubs_ha = np.zeros(256, np.float32)
    for c, (t, s, _) in RULES.items():
        trees_ha[c], shrubs_ha[c] = t, s
    area_ha = CANDIDATE_SPACING_M ** 2 / 10_000
    # groves: density modulated by smooth noise (mean ~1) at ~120 m and ~30 m
    gnoise = _value_noise(rng, (n, n), 30) * 0.7 + _value_noise(rng, (n, n), 8) * 0.6
    group = np.clip(gnoise.ravel() * 1.6 - 0.45, 0.0, 2.5)
    designed = np.zeros(n * n, bool) if zones is None else (zones[row, col] == 0)
    trees_d = trees_ha.copy()
    for c, minimum in DESIGNED_MIN_TREES_HA.items():
        trees_d[c] = max(trees_d[c], minimum)
    boost = np.where(designed, DESIGNED_DENSITY_MULT, 1.0)
    p_tree = np.where(designed, trees_d[cls], trees_ha[cls]) * area_ha * group * boost
    p_shrub = shrubs_ha[cls] * area_ha * group * boost
    u = rng.random(n * n)
    is_tree = u < p_tree
    is_shrub = ~is_tree & (u < p_tree + p_shrub)
    keep = is_tree | is_shrub

    clear, mtf = _clear_mask(tile.bounds, gpkg)
    mc = np.clip(((e - mtf.c) / MASK_RES_M).astype(int), 0, clear.shape[1] - 1)
    mr = np.clip(((mtf.f - nn) / MASK_RES_M).astype(int), 0, clear.shape[0] - 1)
    keep &= ~clear[mr, mc]

    idx = np.nonzero(keep)[0]
    z = sample_bilinear(dem, dem_tf, e[idx], nn[idx])
    ok = z > sea_floor_m + 0.5
    idx, z = idx[ok], z[ok]

    species = np.full(len(idx), 5, np.uint8)
    pick = rng.random(len(idx))
    variant = rng.random(len(idx))
    for c, (_, _, fam) in RULES.items():
        sel = (cls[idx] == c) & is_tree[idx]
        if not sel.any():
            continue
        names = list(fam)
        cum = np.cumsum([fam[k] for k in names])
        cum /= cum[-1]
        which = np.searchsorted(cum, pick[sel], side="right").clip(0, len(names) - 1)
        out = np.empty(sel.sum(), np.uint8)
        for i, name in enumerate(names):
            vs = FAMILY_VARIANTS[name]
            m = which == i
            out[m] = np.array(vs, np.uint8)[(variant[sel][m] * len(vs)).astype(int).clip(0, len(vs) - 1)]
        species[sel] = out

    # designed areas: swap a share of the trees for flowering species and a share of the shrubs for bougainvillea
    if designed.any():
        d_idx = designed[idx]
        roll = rng.random(len(idx))
        can_flower = d_idx & np.isin(species, NONFLOWERING_TREES) & ~np.isin(cls[idx], NO_FLOWER_CLASSES) & (roll < DESIGNED_FLOWER_SHARE)
        species[can_flower] = FLOWERING[rng.integers(0, len(FLOWERING), int(can_flower.sum()))]
        species[d_idx & (species == 5) & (roll < DESIGNED_SHRUB_BLOOM_SHARE)] = 9
    e_all, n_all, z_all, sp_all = e[idx], nn[idx], z, species

    # tree-lined roads (designed streets and all highways)
    ae, an, ahw, aroll, avar = avenue_candidates(tile, gpkg, rng)[:5]
    if len(ae):
        inside = (ae >= min_e) & (ae < max_e) & (an >= min_n) & (an < max_n)
        ae, an, ahw, aroll, avar = ae[inside], an[inside], ahw[inside], aroll[inside], avar[inside]
        mc2 = np.clip(((ae - mtf.c) / MASK_RES_M).astype(int), 0, clear.shape[1] - 1)
        mr2 = np.clip(((mtf.f - an) / MASK_RES_M).astype(int), 0, clear.shape[0] - 1)
        col2 = np.clip(np.rint((ae - gmin_e) / res).astype(int), 0, cls_map.shape[1] - 1)
        row2 = np.clip(np.rint((gmax_n - an) / res).astype(int), 0, cls_map.shape[0] - 1)
        ok2 = ~clear[mr2, mc2]
        if zones is not None:
            ok2 &= ahw | (zones[row2, col2] == 0)          # streets only in designed areas; highways everywhere
        ae, an, ahw, aroll, avar = ae[ok2], an[ok2], ahw[ok2], aroll[ok2], avar[ok2]
        az = sample_bilinear(dem, dem_tf, ae, an)
        okz = az > sea_floor_m + 0.5
        ae, an, az, ahw, aroll, avar = ae[okz], an[okz], az[okz], ahw[okz], aroll[okz], avar[okz]
        e_all = np.concatenate([e_all, ae])
        n_all = np.concatenate([n_all, an])
        z_all = np.concatenate([z_all, az])
        sp_all = np.concatenate([species, avenue_species(ahw, aroll, avar, rng)])

    # street props: lamp posts along roads (designed streets and all highways), festival bunting across designed streets
    yaw_all = rng.random(len(e_all)) * 360.0
    scale_all = SCALE_RANGE[0] + rng.random(len(e_all)) * (SCALE_RANGE[1] - SCALE_RANGE[0])

    def prop_points(species_id, spacing, offset, classes, keep, centre, designed_only, mode="lamp", jitter_along=0.25):
        pe, pn, phw, _, _, ptx, pty, pw, psd = avenue_candidates(tile, gpkg, rng, spacing, offset, classes, centre, jitter_along)
        if len(pe) == 0:
            return None
        ok = (pe >= min_e) & (pe < max_e) & (pn >= min_n) & (pn < max_n) & (rng.random(len(pe)) < keep)
        pe, pn, phw, ptx, pty, pw, psd = pe[ok], pn[ok], phw[ok], ptx[ok], pty[ok], pw[ok], psd[ok]
        if len(pe) == 0:
            return None
        pc = np.clip(np.rint((pe - gmin_e) / res).astype(int), 0, cls_map.shape[1] - 1)
        pr = np.clip(np.rint((gmax_n - pn) / res).astype(int), 0, cls_map.shape[0] - 1)
        # (`~designed_only` on a Python bool is -1, which made `ok` an int array of 0/1: indexing with it stacked every
        #  street prop of a tile onto its first two candidates)
        ok = np.ones(len(pe), bool) if zones is None else ((zones[pr, pc] == 0) | (phw.astype(bool) & (not designed_only)))
        if mode == "lamp" and not centre:
            # lamps stand on the kerb line: they only have to keep off road surfaces. The building clearance (2 m) used for
            # trees removed almost every lamp in dense Chennai, where buildings are trimmed to 0.3 m from the road edge.
            ok &= ~_on_road_surface(tile, gpkg, pe, pn)
        elif not centre:
            mc3 = np.clip(((pe - mtf.c) / MASK_RES_M).astype(int), 0, clear.shape[1] - 1)
            mr3 = np.clip(((mtf.f - pn) / MASK_RES_M).astype(int), 0, clear.shape[0] - 1)
            ok &= ~clear[mr3, mc3]
        pe, pn, ptx, pty, pw, psd = pe[ok], pn[ok], ptx[ok], pty[ok], pw[ok], psd[ok]
        pz = sample_bilinear(dem, dem_tf, pe, pn)
        okz = pz > sea_floor_m + 0.5
        pe, pn, pz, ptx, pty, pw, psd = pe[okz], pn[okz], pz[okz], ptx[okz], pty[okz], pw[okz], psd[okz]
        nx_e, nx_n = -pty, ptx                                    # road normal (master axes)
        if centre:                                                # local +X across the road: poles at the ends
            yaw = -np.degrees(np.arctan2(nx_n, nx_e))
            sc = np.clip((pw + 2.0 * BUNTING_POLE_MARGIN_M) / 10.0, 0.55, 1.7)
        elif mode == "along":                                      # local +X along the road (vehicles, wire spans)
            yaw = -np.degrees(np.arctan2(pty, ptx))
            sc = np.ones(len(pe))
        else:                                                     # arm / open side reaches over the road
            yaw = -np.degrees(np.arctan2(-nx_n * psd, -nx_e * psd))
            sc = np.ones(len(pe))
        return pe, pn, pz, yaw, sc, np.full(len(pe), species_id, np.uint8)

    extra = []
    lamps = prop_points(10, LAMP_SPACING_M, LAMP_OFFSET_M, LAMP_CLASSES, LAMP_KEEP, False, False)
    if lamps is not None:
        extra.append(lamps)
    bunting = prop_points(11, BUNTING_SPACING_M, 0.0, BUNTING_CLASSES, BUNTING_KEEP, True, True)
    if bunting is not None:
        extra.append(bunting)
    # street life: parked vehicles (designed streets), utility pole spans, bus shelters, hoardings
    veh = prop_points(34, PARKED_SPACING_M, PARKED_OFFSET_M, PARKED_CLASSES, PARKED_KEEP, False, True, "along")
    if veh is not None:
        pe, pn, pz, pyaw, psc, _ = veh
        pick_v = VEHICLE_IDS[np.searchsorted(np.cumsum(VEHICLE_WEIGHTS) / VEHICLE_WEIGHTS.sum(), rng.random(len(pe))).clip(0, len(VEHICLE_IDS) - 1)]
        pyaw = pyaw + np.where(rng.random(len(pe)) < 0.5, 180.0, 0.0) + rng.uniform(-4.0, 4.0, len(pe))
        extra.append((pe, pn, pz, pyaw, psc, pick_v))
    span = prop_points(42, SPAN_SPACING_M, SPAN_OFFSET_M, SPAN_CLASSES, SPAN_KEEP, False, False, "along", 0.0)
    if span is not None:
        pe, pn, pz, pyaw, psc, _ = span
        tx_sp = np.where(rng.random(len(pe)) < 0.12, 43, 42).astype(np.uint8)
        extra.append((pe, pn, pz, pyaw, psc, tx_sp))
    shelter = prop_points(44, SHELTER_SPACING_M, 2.2, {"district_road": "street", "major_local_road": "highway", "city_street": "street"}, SHELTER_KEEP, False, True, "toward")
    if shelter is not None:
        extra.append(shelter)
    board = prop_points(45, HOARDING_SPACING_M, 6.0, HOARDING_CLASSES, HOARDING_KEEP, False, False, "toward")
    if board is not None:
        extra.append(board)
    for pe, pn, pz, pyaw, psc, psp in extra:
        e_all = np.concatenate([e_all, pe])
        n_all = np.concatenate([n_all, pn])
        z_all = np.concatenate([z_all, pz])
        sp_all = np.concatenate([sp_all, psp])
        yaw_all = np.concatenate([yaw_all, pyaw])
        scale_all = np.concatenate([scale_all, psc])

    # rock outcrops: small clusters of boulders in designed areas (more on scrub and bare ground)
    if zones is not None:
        nc = int((max_e - min_e) / ROCK_CELL_M)
        cgx, cgy = np.meshgrid(np.arange(nc), np.arange(nc))
        ce = min_e + (cgx.ravel() + rng.random(nc * nc)) * ROCK_CELL_M
        cn = min_n + (cgy.ravel() + rng.random(nc * nc)) * ROCK_CELL_M
        ccol = np.clip(np.rint((ce - gmin_e) / res).astype(int), 0, cls_map.shape[1] - 1)
        crow = np.clip(np.rint((gmax_n - cn) / res).astype(int), 0, cls_map.shape[0] - 1)
        ccls = cls_map[crow, ccol]
        prob = np.where(np.isin(ccls, (6, 11)), ROCK_P * 2.6, ROCK_P) * (zones[crow, ccol] == 0) * ~np.isin(ccls, ROCK_NO)
        pick = rng.random(nc * nc) < prob
        ce, cn = ce[pick], cn[pick]
        if len(ce):
            per = rng.integers(3, 8, len(ce))
            rep = np.repeat(np.arange(len(ce)), per)
            re_ = ce[rep] + rng.normal(0, 6.0, len(rep))
            rn_ = cn[rep] + rng.normal(0, 6.0, len(rep))
            ok = (re_ >= min_e) & (re_ < max_e) & (rn_ >= min_n) & (rn_ < max_n)
            re_, rn_ = re_[ok], rn_[ok]
            rmc = np.clip(((re_ - mtf.c) / MASK_RES_M).astype(int), 0, clear.shape[1] - 1)
            rmr = np.clip(((mtf.f - rn_) / MASK_RES_M).astype(int), 0, clear.shape[0] - 1)
            ok = ~clear[rmr, rmc]
            re_, rn_ = re_[ok], rn_[ok]
            rz = sample_bilinear(dem, dem_tf, re_, rn_)
            ok = rz > sea_floor_m + 0.5
            re_, rn_, rz = re_[ok], rn_[ok], rz[ok]
            n_r = len(re_)
            e_all = np.concatenate([e_all, re_])
            n_all = np.concatenate([n_all, rn_])
            z_all = np.concatenate([z_all, rz])
            sp_all = np.concatenate([sp_all, (12 + rng.integers(0, 2, n_r)).astype(np.uint8)])
            yaw_all = np.concatenate([yaw_all, rng.random(n_r) * 360.0])
            scale_all = np.concatenate([scale_all, 0.55 + rng.random(n_r) ** 2 * 1.7])

    x, y, zc = master_to_unreal(e_all, n_all, z_all, origin)
    idx = np.arange(len(e_all))
    rec = np.zeros(len(idx), VEG_DTYPE)
    rec["x"], rec["y"], rec["z"] = x, y, zc
    rec["yaw"] = yaw_all
    rec["scale"] = scale_all
    rec["species"] = sp_all
    return rec


def build_vegetation(cfg: dict) -> dict:
    spec = grid_spec(cfg)
    dem, dem_tf = load_dem(cfg)
    origin = world_origin(cfg)
    lc_dir = GENERATED_DIR / "unreal" / cfg["id"] / "landcover"
    designed_lc = lc_dir / "landcover_designed.png"      # rice paddies painted into designed open land (zones.py)
    cls_map = np.asarray(Image.open(designed_lc if designed_lc.exists() else lc_dir / "landcover.png"))
    if cls_map.shape != dem.shape:
        raise RuntimeError("land-cover raster does not match the terrain lattice; rerun `landcover`")
    zfile = GENERATED_DIR / "unreal" / cfg["id"] / "zones" / "keep_real.png"
    if not zfile.exists():
        raise RuntimeError("zones raster missing; run `pa.ps1 zones` first")
    zones = np.asarray(Image.open(zfile))
    if zones.shape != dem.shape:
        raise RuntimeError("zones raster does not match the terrain lattice; rerun `zones`")
    gpkg = PROCESSED_DIR / "osm" / f"{cfg['id']}.gpkg"
    out_dir = ensure_dir(GENERATED_DIR / "unreal" / cfg["id"] / "vegetation")
    tiles_out, totals = [], np.zeros(len(SPECIES), np.int64)
    from .railprops import rail_placements
    rail = rail_placements(gpkg, dem, dem_tf, bounds=spec["bounds"])
    print(f"   rail: {rail['stations_main']} main-line and {rail['stations_metro']} metro stations placed, "
          f"{rail['stations_unplaced']} without a surface track nearby, {rail['trains']} trains", flush=True)
    from .tiler import _only_tiles
    only = _only_tiles()
    for tile in spec["tiles"]:
        if only and tile.id not in only:
            continue                 # PROJECTA_ONLY_TILES: rewrite just these tiles' files
        rec = scatter_tile(tile, cls_map, spec, dem, dem_tf, origin, gpkg, cfg["heightmap"]["sea_floor_m"], zones)
        min_e, min_n, max_e, max_n = tile.bounds
        rin = (rail["e"] >= min_e) & (rail["e"] < max_e) & (rail["n"] >= min_n) & (rail["n"] < max_n)
        if rin.any():
            rx, ry, rz = master_to_unreal(rail["e"][rin], rail["n"][rin], rail["z"][rin], origin)
            extra = np.zeros(int(rin.sum()), VEG_DTYPE)
            extra["x"], extra["y"], extra["z"] = rx, ry, rz
            extra["yaw"], extra["scale"], extra["species"] = rail["yaw"][rin], 1.0, rail["species"][rin]
            rec = np.concatenate([rec, extra])
        rec.tofile(out_dir / f"{tile.id}.bin")
        counts = np.bincount(rec["species"], minlength=len(SPECIES))
        totals += counts
        tiles_out.append({"tile_id": tile.id, "file": f"{tile.id}.bin", "count": int(len(rec))})
        print(f"   {tile.id}: {len(rec):7d} instances", flush=True)
    meta = {
        "world": cfg["id"],
        "record": {"size_bytes": VEG_DTYPE.itemsize, "fields": [[n, VEG_DTYPE[n].str] for n in VEG_DTYPE.names]},
        "units": "Unreal cm relative to the world origin; yaw degrees; scale multiplier",
        "species": {str(k): v for k, v in SPECIES.items()},
        "species_counts": {SPECIES[i]: int(v) for i, v in enumerate(totals)},
        "rules_trees_shrubs_per_ha": {str(k): [v[0], v[1], v[2]] for k, v in RULES.items()},
        "tiles": tiles_out,
        "provenance": ("density from the land-cover raster (OSM ODbL); buildings and roads (OSM) kept clear; "
                       "species, positions, sizes and orientation procedural (seed %d), not observed. "
                       "Designed areas (zones raster 0) are planted lusher with flowering trees and roadside avenues: designed, not real" % SEED),
    }
    if only:
        return {"dir": str(out_dir), "instances": int(totals.sum()), "partial": sorted(only)}   # keep the world-wide manifest
    with open(out_dir / "vegetation.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return {"dir": str(out_dir), "instances": int(totals.sum()), "species_counts": meta["species_counts"]}
