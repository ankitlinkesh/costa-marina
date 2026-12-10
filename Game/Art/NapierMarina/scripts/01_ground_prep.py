"""Project A - Napier-Marina slice, element 1 (ground): data preprocessing.

Run with the geo env (NOT Blender):
    C:/AI/Miniforge3/envs/projecta-geo/python.exe 01_ground_prep.py

Reads (read-only) the generated map data and writes small files that the Blender build script reads:
    data/01_ground/features.json   coastline, water polygons, beach, grass, road centrelines (area-local metres)
    data/01_ground/base_dem.npy    coarse source heights (m) on a 10 m grid covering the area + margin
    data/01_ground/layout.png      2D plot of the extracted layout (for checking)

AXIS CONVENTION (used by every 01_ground script):
    Unreal: X east, Y south, Z up, centimetres, world origin E 4020000 N 2780000 (EPSG:7755).
    Blender: metres, right-handed, X east, Y NORTH, Z up, local to the slice with the origin at the SOUTH-WEST corner:
        blender_x = UnrealX_m - 10200            (0 .. 1400, west -> east)
        blender_y = -UnrealY_m - 25850           (0 .. 1400, south -> north)
        UnrealX_cm = (blender_x + 10200) * 100,  UnrealY_cm = -(blender_y + 25850) * 100,  Z unchanged (x100).
    Why Y north and not "Y = Unreal Y": Blender is right-handed and Unreal is left-handed; putting Unreal's south-
    positive Y straight into Blender would mirror the world (east/west swapped in every render).  Blender's FBX
    exporter + Unreal's FBX importer already negate Y, so a Blender +Y (north) model lands at Unreal -Y (north),
    unmirrored.  The Blender scene origin corresponds to Unreal (1020000 cm, -2585000 cm, 0).
    Heights are metres above the DEM datum (sea level ~ 0); the sea and river water surfaces are at z = 0.
"""
import json
import os

import numpy as np
from PIL import Image
from shapely.geometry import LineString, Polygon, box, mapping
from shapely.ops import split, unary_union

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
GEN = os.path.join(ROOT, "Data", "Generated", "unreal", "chn_mah_proto")
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "01_ground")
os.makedirs(OUT, exist_ok=True)

X0, Y0 = 10200.0, -25850.0  # Unreal metres of the local origin (SW corner)
SIZE = 1400.0
MARGIN = 150.0


def loc(pt_cm):
    return (pt_cm[0] / 100.0 - X0, -(pt_cm[1] / 100.0) + Y0)


tile = json.load(open(os.path.join(GEN, "tiles", "IN-L2-E0403-N0280.json"), encoding="utf-8"))
AREA = box(-MARGIN, -MARGIN, SIZE + MARGIN, SIZE + MARGIN)
CORE = box(0, 0, SIZE, SIZE)

feat = {"origin_unreal_m": [X0, Y0], "size_m": SIZE, "margin_m": MARGIN}

# --- coastline -> sea polygon ---------------------------------------------------------------
coast = []
for c in tile["coastline"]:
    ln = LineString([loc(p) for p in c["points_cm"]])
    if ln.intersects(AREA):
        coast.append(ln)
coast_u = unary_union(coast)
from shapely.ops import linemerge
cm = linemerge(coast_u) if coast_u.geom_type != "LineString" else coast_u
big = box(-MARGIN - 50, -MARGIN - 50, SIZE + MARGIN + 50, SIZE + MARGIN + 50)
parts = split(big, cm)
sea = max((p for p in parts.geoms), key=lambda p: p.centroid.x)  # the easternmost piece is the sea
feat["coastline"] = [list(map(list, g.coords)) for g in (cm.geoms if hasattr(cm, "geoms") else [cm])]
feat["sea"] = mapping(sea.intersection(AREA))

# --- water areas (river) --------------------------------------------------------------------
rivers = []
for w in tile["water_areas"]:
    p = Polygon([loc(q) for q in w["outer"]], [[loc(q) for q in h] for h in w.get("holes", [])]).buffer(0)
    if p.intersects(AREA) and w["kind"] in ("river", "water", "canal"):
        g = p.intersection(AREA)
        if g.area > 50:
            rivers.append({"id": f'{w["osm_type"]}/{w["osm_id"]}', "kind": w["kind"], "geom": mapping(g),
                           "area_m2": round(g.area)})
feat["water"] = rivers

# --- landcover --------------------------------------------------------------------------------
lc = []
for w in tile["landcover"]:
    p = Polygon([loc(q) for q in w["outer"]]).buffer(0)
    if p.intersects(AREA):
        g = p.intersection(AREA)
        if g.area > 20:
            lc.append({"id": w["osm_id"], "kind": w["kind"], "name": w["name"], "geom": mapping(g)})
feat["landcover"] = lc

# --- roads --------------------------------------------------------------------------------------
roads = []
for r in tile["roads"]:
    ln = LineString([loc(q) for q in r["points_cm"]])
    if not ln.intersects(AREA):
        continue
    g = ln.intersection(AREA)
    lines = [g] if g.geom_type == "LineString" else [x for x in getattr(g, "geoms", []) if x.geom_type == "LineString"]
    for l in lines:
        roads.append({"id": r["segment_id"], "name": r["name"], "highway": r["highway"], "width_m": r["width_m"],
                      "lanes": r["lanes"], "bridge": r["bridge"], "pts": [list(c) for c in l.coords]})
feat["roads"] = roads

# --- waterways (centrelines) -------------------------------------------------------------------
ww = []
for w in tile["waterways"]:
    ln = LineString([loc(q) for q in w["points_cm"]])
    if ln.intersects(AREA):
        g = ln.intersection(AREA)
        for l in ([g] if g.geom_type == "LineString" else list(getattr(g, "geoms", []))):
            if l.geom_type == "LineString":
                ww.append({"id": w["osm_id"], "kind": w["kind"], "name": w["name"], "pts": [list(c) for c in l.coords]})
feat["waterways"] = ww

json.dump(feat, open(os.path.join(OUT, "features.json"), "w"), indent=0)

# --- coarse heights from the generated heightmap (tile x2_y1, 1009 px, 9.92 m) --------------
hm = json.load(open(os.path.join(GEN, "heightmaps", "heightmaps.json")))
sp = hm["sample_spacing_m"]
img = np.array(Image.open(os.path.join(GEN, "heightmaps", "chn_mah_proto_x2_y1.png"))).astype(np.float64)
hcm = (img - 32768.0) * hm["z_scale_percent"] / 128.0
h = hcm / 100.0
tx0, ty0 = 10000.0, -30000.0  # tile origin, Unreal m
# grid of 10 m local samples
xs = np.arange(-MARGIN, SIZE + MARGIN + 0.1, 10.0)
ys = np.arange(-MARGIN, SIZE + MARGIN + 0.1, 10.0)
from scipy.ndimage import map_coordinates
XX, YY = np.meshgrid(xs, ys)
col = (XX + X0 - tx0) / sp
row = ((Y0 - YY) - ty0) / sp   # Unreal Y = Y0 - blender_y
dem = map_coordinates(h, [row, col], order=1)
np.save(os.path.join(OUT, "base_dem.npy"), dem.astype(np.float32))
print("dem", dem.shape, dem.min(), dem.max(), "core mean", dem.mean())

# --- plot ---------------------------------------------------------------------------------------
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(12, 12))
ax.imshow(dem, extent=(xs[0], xs[-1], ys[0], ys[-1]), origin="lower", cmap="terrain", vmin=-6, vmax=10)
def draw(g, **kw):
    from shapely.geometry import shape
    g = shape(g) if isinstance(g, dict) else g
    for p in getattr(g, "geoms", [g]):
        if p.geom_type == "Polygon":
            x, y = p.exterior.xy
            ax.plot(x, y, **kw)
draw(feat["sea"], color="navy", lw=2)
for w in rivers:
    draw(w["geom"], color="blue", lw=1.5)
for l in lc:
    draw(l["geom"], color={"beach_sand": "orange", "park": "green"}.get(l["kind"], "grey"), lw=1)
    from shapely.geometry import shape
    c = shape(l["geom"]).representative_point()
    ax.text(c.x, c.y, f'{l["kind"]}\n{l["name"][:20]}', fontsize=6)
for r in roads:
    a = np.array(r["pts"])
    if r["highway"] in ("primary", "secondary", "tertiary", "primary_link", "residential", "trunk"):
        ax.plot(a[:, 0], a[:, 1], color="red" if r["bridge"] else "k", lw=r["width_m"] / 4)
for w in ww:
    a = np.array(w["pts"])
    ax.plot(a[:, 0], a[:, 1], "c--", lw=1)
ax.plot([0, SIZE, SIZE, 0, 0], [0, 0, SIZE, SIZE, 0], "m-", lw=2)
ax.set_xlim(-MARGIN, SIZE + MARGIN); ax.set_ylim(-MARGIN, SIZE + MARGIN)
ax.set_title("Blender local m (x east, y north)")
ax.grid(True, alpha=0.3)
fig.savefig(os.path.join(OUT, "layout.png"), dpi=90)
print("water", [(w["id"], w["kind"], w["area_m2"]) for w in rivers])
