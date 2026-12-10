"""Static preview map of a processed world, for visual QA of alignment and coverage.

Draws the terrain (hillshade + height), coastline, water, roads by class, tile grid with
aliases, and the spawn/destination landmarks. Output: Data/Generated/previews/<world>.png
"""
from __future__ import annotations

import json

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LightSource  # noqa: E402

from .config import GENERATED_DIR, PROCESSED_DIR, ensure_dir  # noqa: E402
from .regions import alias_for, world_tiles  # noqa: E402
from .terrain import load_dem  # noqa: E402

ROAD_STYLE = {
    "expressway": ("#d62728", 2.2), "national_highway": ("#ff7f0e", 1.8), "state_highway": ("#e6c229", 1.4),
    "district_road": ("#ffffff", 1.0), "major_local_road": ("#dddddd", 0.7),
}


def render_preview(cfg: dict, dpi: int = 160) -> str:
    gpkg = PROCESSED_DIR / "osm" / f"{cfg['id']}.gpkg"
    dem, tf = load_dem(cfg)
    h, w = dem.shape
    extent = (tf.c, tf.c + tf.a * w, tf.f + tf.e * h, tf.f)
    fig, ax = plt.subplots(figsize=(9, 18))
    ls = LightSource(azdeg=315, altdeg=45)
    shade = ls.shade(np.clip(dem, -5, 60), cmap=plt.cm.gist_earth, vert_exag=3, blend_mode="soft",
                     vmin=-20, vmax=60)
    ax.imshow(shade, extent=extent, origin="upper", interpolation="bilinear")

    water = gpd.read_file(gpkg, layer="water_areas", engine="pyogrio")
    if len(water):
        water.plot(ax=ax, color="#3b7dd8", linewidth=0)
    coast = gpd.read_file(gpkg, layer="coastline", engine="pyogrio")
    coast.plot(ax=ax, color="#00e5ff", linewidth=1.0)

    roads = gpd.read_file(gpkg, layer="road_segments", engine="pyogrio",
                          columns=["road_class", "drivable"],
                          where="road_class IN ('expressway','national_highway','state_highway',"
                                "'district_road','major_local_road')")
    for cls, (color, lw) in reversed(list(ROAD_STYLE.items())):
        sub = roads[roads.road_class == cls]
        if len(sub):
            sub.plot(ax=ax, color=color, linewidth=lw, label=f"{cls} ({len(sub)})")

    for t in world_tiles(cfg):
        x0, y0, x1, y1 = t.bounds
        ax.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], color="black", linewidth=0.4, alpha=0.6)
        ax.text((x0 + x1) / 2, (y0 + y1) / 2, f"{alias_for(t) or ''}\n{t.id}", ha="center", va="center",
                fontsize=5, color="black", alpha=0.75)

    lm_path = GENERATED_DIR / "unreal" / cfg["id"] / "world.json"
    if lm_path.exists():
        lms = json.loads(lm_path.read_text(encoding="utf-8")).get("landmarks", {})
        for key, lm in lms.items():
            if lm.get("found"):
                e, n = lm["master_e"], lm["master_n"]
                ax.plot(e, n, marker="*", markersize=16, color="#ff00aa", markeredgecolor="black")
                ax.annotate(f"{key}: {lm['osm_name']}", (e, n), xytext=(8, 8), textcoords="offset points",
                            fontsize=8, color="black", backgroundcolor="#ffffffcc")
    ax.set_xlim(extent[0], extent[1])
    ax.set_ylim(extent[2], extent[3])
    ax.set_aspect("equal")
    ax.set_title(f"Project A - {cfg['name']}\nEPSG:7755, L2 tiles 10 km. Roads: OpenStreetMap contributors (ODbL). "
                 "Terrain: Copernicus DEM GLO-30", fontsize=8)
    ax.legend(loc="lower left", fontsize=6, framealpha=0.9)
    ax.tick_params(labelsize=6)
    out = ensure_dir(GENERATED_DIR / "previews") / f"{cfg['id']}.png"
    fig.savefig(out, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return str(out)
