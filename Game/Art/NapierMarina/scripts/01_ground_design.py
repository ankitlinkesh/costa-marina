"""Project A - Napier-Marina slice, element 1 (ground): designed height field, material masks and water bodies.

Run with the geo env after 01_ground_prep.py:
    C:/AI/Miniforge3/envs/projecta-geo/python.exe 01_ground_design.py

Axis convention: see 01_ground_prep.py (Blender local metres, X east, Y north, origin = SW corner of the slice,
Unreal (1020000 cm, -2585000 cm)).  All rasters here are indexed [row = y, col = x] with row 0 at the SOUTH edge of the
extended domain (y = -MARGIN), 1 m per pixel.

Design rules (the real layout comes from OSM, the shape is designed):
  * every water body has ONE flat surface level (sea and Cooum: 0.0 m; ponds: their own level); the terrain crosses that
    level exactly once along each shore and continues below it as river/sea bed, so water can never float or cut slopes.
  * Marina beach: OSM coastline = waterline; swash slope, berm (~2.1 m) with a runnel behind it, then a wide back beach
    rising slowly to ~3 m at the promenade; seabed shelves to -6 m with a longshore bar.
  * Cooum west of ~x 760 (Napier Bridge and upstream, canals): stone-pitched revetment (1:1.5) from the bank crest at the
    OSM edge down to the bed.  East of it (estuary): natural sand/mud banks.  The mouth is closed by a designed sand bar
    with the opening at the north end.
  * land: the DEM is a surface model (buildings included), so it is opened (building removal), smoothed and clamped to
    the real 3-5.5 m coastal plain, then given designed micro relief.  Main roads are graded flat strips.
Outputs in data/01_ground/: height.npy (float32), masks_a.png (R sand_dry, G sand_wet, B grass), masks_d.png (R trampled
sand, G wrack line, B training-wall rubble),
masks_b.png (R soil, G mud, B stone), masks_c.png (R graded road, G wetness, B underwater depth 0..8 m),
water.json (water surface polygons + levels), roads_ref.json, design_preview.png.
"""
import json
import os

import numpy as np
import rasterio.features
from affine import Affine
from PIL import Image
from scipy import ndimage as ndi
from shapely.geometry import LineString, Point, Polygon, box, mapping, shape
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data", "01_ground")
feat = json.load(open(os.path.join(DATA, "features.json"), encoding="utf-8"))
SIZE, M = feat["size_m"], feat["margin_m"]
N = int(SIZE + 2 * M) + 1  # 1701 samples, 1 m
xs = np.arange(N) - M
XX, YY = np.meshgrid(xs, xs)  # XX[row, col] = x, YY = y
RNG = np.random.default_rng(7755)
# raster transform: pixel centre (col, row) -> (x, y) = (col - M, row - M); rasterio uses corner-based transforms
TR = Affine(1, 0, -M - 0.5, 0, 1, -M - 0.5)


def rast(geoms, value=1):
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return np.zeros((N, N), bool)
    return rasterio.features.rasterize([(mapping(g), value) for g in geoms], out_shape=(N, N), transform=TR,
                                       all_touched=False, dtype="uint8").astype(bool)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def fbm(octaves, seed):
    """sum of bicubic-interpolated value noise; octaves = [(wavelength_m, amplitude), ...]"""
    r = np.random.default_rng(seed)
    out = np.zeros((N, N))
    for wl, amp in octaves:
        g = int(np.ceil(N / wl)) + 4
        z = r.standard_normal((g, g))
        out += amp * ndi.zoom(z, N / (g - 3), order=3)[:N, :N]
    return out


def edt(mask):
    return ndi.distance_transform_edt(mask)


# ---------------------------------------------------------------- geometry from OSM
sea = shape(feat["sea"]).buffer(0)
water_geoms = [(w, shape(w["geom"]).buffer(0)) for w in feat["water"]]
river = unary_union([g for w, g in water_geoms if w["kind"] in ("river", "canal")])
ponds = [(w, g) for w, g in water_geoms if w["kind"] == "water"]
lc = [(l, shape(l["geom"]).buffer(0)) for l in feat["landcover"]]
beach_poly = unary_union([g for l, g in lc if l["kind"] == "beach_sand"])
GRASS_KINDS = ("park", "vegetation_grass", "sports", "vegetation_scrub", "vegetation_forest", "wetland")
grass_poly = unary_union([g for l, g in lc if l["kind"] in GRASS_KINDS or "Palmgrove" in l["name"]])

SEA = rast([sea])
RIV = rast([river]) & ~SEA
POND_LABEL = np.zeros((N, N), np.int16)
for i, (w, g) in enumerate(ponds, 1):
    POND_LABEL[rast([g])] = i
POND = POND_LABEL > 0
BEACH = rast([beach_poly])
GRASS = rast([grass_poly])

# --- Cooum mouth (2025 state, see reference/01_ground/cooum_20.jpg, cooum_24.jpg): two rubble-mound training walls
# along the OSM coastline that closes the river polygon, with the opening between their tips (designed position).
d_sea_all = edt(~SEA)
bar = np.zeros((N, N), bool)
mouth_line = sea.boundary.intersection(river.buffer(16.0)).intersection(box(1150, 380, 1400, 720))
OPEN_C, OPEN_R = (1343.0, 588.0), 21.0
groyne_line = mouth_line.difference(Point(OPEN_C).buffer(OPEN_R))
GL = np.zeros((N, N), bool)
for ln in getattr(groyne_line, "geoms", [groyne_line]):
    if ln.length < 1:
        continue
    n_ = int(ln.length / 0.4) + 2
    for t_ in np.linspace(0, 1, n_):
        px, py = ln.interpolate(t_, normalized=True).coords[0]
        GL[int(round(py + M)), int(round(px + M))] = True
d_gl = edt(~GL)
RIV_W = RIV.copy()
WATER = SEA | RIV_W | POND
LAND = ~WATER

# embanked (stone revetment) vs natural river banks: west of x~760 embanked
w_emb = 1.0 - smoothstep(700, 830, XX)

# ---------------------------------------------------------------- land base from the DEM (building removal)
dem = np.load(os.path.join(DATA, "base_dem.npy")).astype(np.float64)  # 10 m grid, rows = y from -M
dem_open = ndi.grey_opening(dem, size=(9, 9))
dem_open = ndi.gaussian_filter(dem_open, 4)
L = ndi.zoom(dem_open, (N - 1) / (dem.shape[0] - 1), order=3)[:N, :N]
L = 3.0 + 0.55 * (np.clip(L, 1.0, 9.0) - 3.0)       # compress: real coastal plain ~3-5.5 m
L = np.clip(L, 3.0, 5.6)
L += fbm([(220, 0.35), (90, 0.18), (35, 0.07)], 1)  # designed long undulation
L = ndi.gaussian_filter(L, 3)

# ---------------------------------------------------------------- beach profile (distance from the sea)
d_sea = d_sea_all
bp_d = [0, 10, 28, 38, 50, 66, 120, 220, 400, 700]
bp_z = [0, 0.70, 1.85, 2.12, 2.08, 1.92, 2.25, 2.65, 3.0, 3.2]
z_beach = np.interp(d_sea, bp_d, bp_z)
# alongshore variation of berm/cusps: beach cusps ~35 m spacing near the swash, plus gentle dune hummocks behind
along = YY * 0.94 - XX * 0.34
cusp = 0.10 * np.sin(along / 35.0 * 2 * np.pi) * np.exp(-((d_sea - 14) / 10.0) ** 2)
hummock = fbm([(60, 0.12), (22, 0.06)], 2) * smoothstep(60, 110, d_sea)
z_beach = z_beach + cusp + hummock
beach_region = BEACH | (LAND & (d_sea < 90))
beach_region_soft = ndi.gaussian_filter((beach_region | SEA).astype(float), 10)
Z = L * (1 - beach_region_soft) + z_beach * beach_region_soft

# ---------------------------------------------------------------- road grading
GRADE_HW = {"primary": 1, "secondary": 1, "tertiary": 1, "primary_link": 1, "secondary_link": 1, "tertiary_link": 1,
            "residential": 1, "unclassified": 1, "trunk": 1}
road_z = np.zeros((N, N))
road_hw = np.zeros((N, N))
road_px = np.zeros((N, N), bool)
roads_ref = []
for r in feat["roads"]:
    roads_ref.append(r)
    if r["highway"] not in GRADE_HW or r["bridge"]:
        continue
    ln = LineString(r["pts"])
    if ln.length < 2:
        continue
    n = max(2, int(ln.length / 0.5))
    pts = np.array([ln.interpolate(t, normalized=True).coords[0] for t in np.linspace(0, 1, n)])
    c = np.clip(np.round(pts[:, 0] + M).astype(int), 0, N - 1)
    rw = np.clip(np.round(pts[:, 1] + M).astype(int), 0, N - 1)
    zs = Z[rw, c]
    zs = ndi.gaussian_filter1d(zs, sigma=max(1.0, min(60.0, n / 6)), mode="nearest")
    ok = LAND[rw, c]
    road_z[rw[ok], c[ok]] = zs[ok]
    road_hw[rw[ok], c[ok]] = np.maximum(road_hw[rw[ok], c[ok]], r["width_m"] / 2 + 1.5)
    road_px[rw[ok], c[ok]] = True

d_road, idx = ndi.distance_transform_edt(~road_px, return_indices=True)
rz = road_z[idx[0], idx[1]]
rhw = road_hw[idx[0], idx[1]]
w_road = 1 - smoothstep(rhw, rhw + 9.0, d_road)
w_road *= LAND
GRADED = (d_road <= rhw) & LAND
Z = Z * (1 - w_road) + rz * w_road

# ---------------------------------------------------------------- micro relief on land (not on graded strips)
micro = fbm([(14, 0.05), (6, 0.025), (2.5, 0.01)], 3)
Z += micro * (1 - w_road)

# ---------------------------------------------------------------- shore profiles on land (min with the land surface)
d_riv = edt(~RIV_W)
z_riv_nat = 0.065 * d_riv + 0.004 * d_riv ** 1.5   # ~1:15 sandy/muddy bank
w_nat_land = (1 - w_emb)
# blend (not switch) between the embanked crest and the natural sloping bank, so the transition zone has no cliff
Z = np.where(LAND, Z * (1 - w_nat_land) + np.minimum(Z, z_riv_nat) * w_nat_land, Z)
# embanked: 1.2 m wide flat coping at the crest so the revetment starts from a level edge
d_pond, pidx = ndi.distance_transform_edt(~POND, return_indices=True)
pond_levels = {}
for i, (w, g) in enumerate(ponds, 1):
    m = POND_LABEL == i
    ring = (~POND) & (POND_LABEL[pidx[0], pidx[1]] == i) & (d_pond < 6)
    lvl = float(np.median(Z[ring])) - 0.9
    pond_levels[i] = round(lvl, 3)
pl_map = np.zeros((N, N))
for i, l in pond_levels.items():
    pl_map[POND_LABEL == i] = l
pond_level_near = pl_map[pidx[0], pidx[1]]
z_pond_land = pond_level_near + 0.10 * d_pond + 0.006 * d_pond ** 1.5
Z = np.where(LAND, np.minimum(Z, z_pond_land), Z)
# keep land above its water: never below 0 (sea/Cooum level)
Z = np.where(LAND, np.maximum(Z, 0.0), Z)

# ---------------------------------------------------------------- beds under water
dw, widx = ndi.distance_transform_edt(WATER, return_indices=True)  # distance to nearest land
top = Z[widx[0], widx[1]]  # surface of the nearest land pixel (bank crest)
# sea bed: shelf with a longshore bar ~75 m offshore
sb_d = [0, 12, 40, 60, 75, 95, 160, 300, 600]
sb_z = [0, -0.45, -1.3, -1.5, -1.1, -1.7, -3.2, -5.0, -7.0]
z_sea = np.interp(dw, sb_d, sb_z) + fbm([(40, 0.12), (12, 0.04)], 4) * smoothstep(5, 30, dw)
# river: embanked revetment 1:1.5 from the crest, then a flat muddy bed; natural banks slope gently
bed = -2.2 + fbm([(50, 0.25), (15, 0.06)], 5)
# channel half-width: narrow canals get near-vertical masonry walls (1:0.4), the wide Cooum stone pitching (1:1.5)
half_w = ndi.grey_dilation(np.where(RIV_W, dw, 0), size=(41, 41))
slope = 0.67 + (2.5 - 0.67) * (1 - smoothstep(14, 24, half_w))
z_emb = np.maximum(top - slope * np.maximum(dw - 0.6, 0), bed)
z_nat = np.maximum(-0.085 * dw - 0.0015 * dw ** 2, bed - 0.3)
z_rw = z_emb * w_emb + z_nat * (1 - w_emb)
# blend river bed into the sea bed through the opening
w_sea_soft = ndi.gaussian_filter(SEA.astype(float), 12)
z_water = np.where(SEA, z_sea, z_rw * (1 - w_sea_soft) + z_sea * w_sea_soft)
z_water = np.where(SEA, z_sea, np.minimum(z_water, z_rw))
z_pond = pl_map - np.minimum(0.10 * dw + 0.006 * dw ** 1.5, 1.3)
z_water = np.where(POND, z_pond, z_water)
Z = np.where(WATER, z_water, Z)
# bank crest of revetments: keep the coping flat
Z = ndi.gaussian_filter(Z, 0.8)
# re-impose the waterline exactly: water pixels strictly below their level, land pixels at/above it
lvl = np.where(POND, pl_map, 0.0)
# (embanked reaches keep their revetment above the waterline: the polygon edge is the bank crest there)
clampw = WATER & ~(RIV_W & (z_rw > 0))
Z = np.where(clampw, np.minimum(Z, lvl - 0.02 * smoothstep(0, 3, dw)), Z)

# ---------------------------------------------------------------- training walls (rubble mound, crest +2.8 m, 1:1.3 sides)
rubble = fbm([(3.0, 0.18), (1.2, 0.08)], 21)
z_gr = 2.8 + rubble - np.maximum(d_gl - 2.6, 0) / 1.3
GROYNE = z_gr > Z
Z = np.where(GROYNE, z_gr, Z)
LAND_G = LAND | (GROYNE & (Z > 0))

# ---------------------------------------------------------------- material masks
noise_a = fbm([(140, 1.0), (45, 0.55), (12, 0.2), (4, 0.08)], 11)
noise_b = fbm([(25, 1.0), (8, 0.5)], 12)
land_lvl = np.where(LAND, Z, -9)
# sand edge against the land: soft and irregular (wind-blown sand), not a ruler line along the OSM polygon
edge_n = fbm([(30, 1.0), (9, 0.5)], 13)
br_soft = ndi.gaussian_filter(beach_region.astype(float), 3.0)
sand_area = (br_soft + 0.22 * edge_n * (br_soft > 0.05) > 0.5) & LAND
wet_line = 0.85 + 0.2 * noise_b
sand_wet = sand_area & (Z < wet_line)
sand_wet_f = ndi.gaussian_filter((sand_wet | SEA).astype(float), 1.5)
sand_dry_f = ndi.gaussian_filter((sand_area & ~sand_wet).astype(float), 2.5)
# riverbanks
near_riv = d_riv < 30
mud_f = ((RIV_W | (LAND & near_riv & (Z < 1.3 + 0.3 * noise_b) & (w_emb < 0.6))) & ~SEA).astype(float)
mud_f = np.maximum(mud_f, POND.astype(float))
mud_f = np.maximum(mud_f, (LAND & (d_pond < 3.5 + 1.5 * noise_b)).astype(float))
# sand dominates the estuary banks near the sea, mud upstream
sea_near = 1 - smoothstep(60, 220, d_sea)
mud_f *= np.where(RIV_W | POND, 1.0, 1 - sea_near)
stone_f = ((RIV_W & (w_emb > 0.5) & (Z > bed + 0.35) & (z_rw > -1.2)) | (LAND & (d_riv < 1.6) & (w_emb > 0.5)) | (d_gl < 2.6 + 3.6 + 0.6 * noise_b)).astype(float)
# designed lawns: OSM parks/grass + patchy grass on open land; dry soil elsewhere
grass_f = GRASS.astype(float) * smoothstep(-0.6, 0.2, noise_a + 0.5)
open_land = LAND & ~sand_area & ~GRASS
grass_f = np.maximum(grass_f, open_land * 0.85 * smoothstep(0.55, 1.1, noise_a + 0.35 * noise_b))
graded_f = (GRADED | (w_road > 0.75)).astype(float)
for a in ("mud_f", "stone_f", "grass_f", "graded_f"):
    globals()[a] = ndi.gaussian_filter(globals()[a], 1.2)
# priorities: stone > mud > sand > graded > grass > soil
w_stone = stone_f
rem = 1 - w_stone
w_mud = np.minimum(mud_f, rem); rem -= w_mud
w_wet = np.minimum(sand_wet_f, rem); rem -= w_wet
# sandy ground behind the beach: within ~250 m of the sea the open land fades into old sand (no polygon edge)
coastal = smoothstep(270, 110, d_sea) * smoothstep(-0.6, 0.6, noise_a + 0.4) * LAND * (1 - graded_f) * (1 - ndi.gaussian_filter(GRASS.astype(float), 2.0))
sand_dry_f = np.maximum(sand_dry_f, 0.85 * coastal)
w_dry = np.minimum(sand_dry_f, rem); rem -= w_dry
w_grd = np.minimum(graded_f, rem); rem -= w_grd
w_grass = np.minimum(grass_f * (1 - smoothstep(0.0, 0.4, w_wet + w_dry)), rem); rem -= w_grass
w_soil = np.clip(rem, 0, 1)
wet = np.where(Z > lvl, 1 - smoothstep(0.0, 0.8 + 0.2 * noise_b, Z - lvl), 1.0)
depth = np.clip(lvl - Z, 0, 8) / 8.0


def save_rgb(name, r, g, b):
    a = np.stack([r, g, b], -1)
    a = np.flipud(np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8))  # image row 0 = north
    Image.fromarray(a, "RGB").save(os.path.join(DATA, name))


# beach detail: trampled sand (people zone, landward) vs smooth wind-swept sand near the berm; wrack line at the
# high-tide berm; sparse grass tufts on the old sand behind the beach near the river (see cooum_20.jpg)
trample = smoothstep(55, 160, d_sea) * smoothstep(-0.4, 0.5, fbm([(70, 1.0), (20, 0.5)], 31) + 0.3)
wrack = np.exp(-((d_sea - (24 + 4 * noise_b)) / 2.2) ** 2) * smoothstep(-0.2, 0.6, fbm([(18, 1.0), (5, 0.6)], 32))
tufts = (sand_area & (d_riv < 160) & (d_sea > 70)) * smoothstep(0.35, 0.9, fbm([(30, 1.0), (9, 0.6), (3, 0.3)], 33))
w_grass = np.maximum(w_grass, tufts * w_dry * 0.9)
w_dry = w_dry * (1 - tufts * 0.9)
groyne_f = 1 - smoothstep(5.5, 7.5, d_gl + 0.6 * noise_b)
save_rgb("masks_d.png", trample * (w_dry > 0.01), wrack * (w_dry + w_wet), groyne_f)
save_rgb("masks_a.png", w_dry, w_wet, w_grass)
# sea surface helpers: R surf foam (swash 0-7 m, broken breaker bands ~16 m and ~34 m from the waterline), G shallow
along_n = fbm([(45, 1.0), (14, 0.6)], 41)
d_sh = np.where(SEA, dw, 0.0)
swash = 1 - smoothstep(1.0, 5.5, d_sh + 1.5 * noise_b)
brk1 = np.exp(-((d_sh - 17 - 3 * noise_b) / 6.5) ** 2) * smoothstep(-0.5, 0.4, along_n)
brk2 = 0.75 * np.exp(-((d_sh - 36 - 4 * noise_b) / 5.0) ** 2) * smoothstep(-0.1, 0.7, along_n)
surf = np.clip(np.maximum(swash, np.maximum(brk1, brk2)), 0, 1) * SEA
shallow = np.where(SEA, 1 - smoothstep(0, 120, d_sh), 0.0)
save_rgb("masks_e.png", ndi.gaussian_filter(surf, 1.0), shallow, np.zeros_like(surf))
save_rgb("masks_b.png", w_soil, w_mud, w_stone)
save_rgb("masks_c.png", w_grd, wet, depth)
np.save(os.path.join(DATA, "height.npy"), Z.astype(np.float32))

# ---------------------------------------------------------------- water surfaces (polygons, disjoint)
river_buf = river.buffer(3.0)
riv_surface = river_buf.difference(sea)
sea_surface = sea.buffer(12.0).difference(riv_surface).intersection(box(-M, -M, SIZE + M, SIZE + M))
pond_surfaces = []
for i, (w, g) in enumerate(ponds, 1):
    pond_surfaces.append({"id": w["id"], "level": pond_levels[i], "geom": mapping(g.buffer(2.0))})
# far context (render only): straight-line extension of the coastline beyond the extended domain
cpts = np.array([p for line in feat["coastline"] for p in line])
fs = np.polyfit(cpts[cpts[:, 1] < 380][:, 1], cpts[cpts[:, 1] < 380][:, 0], 1)
fn = np.polyfit(cpts[cpts[:, 1] > 760][:, 1], cpts[cpts[:, 1] > 760][:, 0], 1)
water = {"coast_fit_south_x_of_y": [float(fs[1]), float(fs[0])], "coast_fit_north_x_of_y": [float(fn[1]), float(fn[0])],
         "beach_profile": [bp_d, bp_z], "seabed_profile": [sb_d, sb_z],
         "sea_level": 0.0, "river_level": 0.0, "sea": mapping(sea_surface), "river": mapping(riv_surface),
         "ponds": pond_surfaces, "pond_levels": pond_levels}
json.dump(water, open(os.path.join(DATA, "water.json"), "w"))
json.dump({"note": "OSM road centrelines, Blender local metres (x east, y north); z sampled on the designed ground",
           "roads": [dict(r, z=[float(Z[int(np.clip(round(p[1] + M), 0, N - 1)), int(np.clip(round(p[0] + M), 0, N - 1))])
                                 for p in r["pts"]]) for r in roads_ref]},
          open(os.path.join(DATA, "roads_ref.json"), "w"))

# ---------------------------------------------------------------- preview (hillshade + masks)
np.save(os.path.join(DATA, "water_mask.npy"), WATER)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
gy, gx = np.gradient(Z)
hs = np.clip(0.6 + (-gx * 0.6 + gy * 0.6) * 3, 0, 1)
fig, axs = plt.subplots(1, 2, figsize=(22, 11))
axs[0].imshow(Z, origin="lower", extent=(-M, SIZE + M, -M, SIZE + M), cmap="terrain", vmin=-6, vmax=6)
axs[0].imshow(hs, origin="lower", extent=(-M, SIZE + M, -M, SIZE + M), cmap="gray", alpha=0.45)
cs = axs[0].contour(XX, YY, Z, levels=[-3, -1, 0, 1, 2, 3, 4], colors="k", linewidths=0.4)
axs[0].clabel(cs, fontsize=6)
axs[0].set_title("designed height")
rgb = np.stack([w_dry + w_soil * 0.6 + w_stone * 0.5, w_grass + w_soil * 0.4 + w_stone * 0.5, w_wet + w_mud * 0.5 + w_stone * 0.5], -1)
axs[1].imshow(np.clip(rgb, 0, 1), origin="lower", extent=(-M, SIZE + M, -M, SIZE + M))
axs[1].set_title("masks (dry sand R, grass G, wet sand B, soil orange, mud, stone grey)")
for a in axs:
    a.plot([0, SIZE, SIZE, 0, 0], [0, 0, SIZE, SIZE, 0], "m-", lw=1)
fig.tight_layout()
fig.savefig(os.path.join(DATA, "design_preview.png"), dpi=70)
print("Z range", Z.min(), Z.max(), "ponds", pond_levels)
