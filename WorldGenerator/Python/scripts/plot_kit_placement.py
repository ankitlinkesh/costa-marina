"""Top-down check of kit placements (compound walls, gates, building parts) for a square area of one tile.

    python scripts/plot_kit_placement.py <tile.json> <out.png> [centre_e centre_n] [size_m] [--kits <tile_kits.bin>]

Centre in master EPSG:7755 metres (default: Napier Bridge, E 4030750 N 2806500). Without --kits the placements are computed here.
"""
from __future__ import annotations

import json
import math
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection, PolyCollection

from projecta_geo import kit_placement as kp


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    tile, out = args[0], args[1]
    ce, cn = (float(args[2]), float(args[3])) if len(args) >= 4 else (4030750.0, 2806500.0)
    size = float(args[4]) if len(args) >= 5 else 300.0
    doc = json.load(open(tile, encoding="utf-8"))
    world = json.load(open(doc.get("_world_json", "") or _world_json(tile), encoding="utf-8"))["origin"]
    cx, cy = ce - world["easting_m"], -(cn - world["northing_m"])        # Unreal metres
    h = size / 2
    inb = lambda x, y, m=0.0: abs(x - cx) < h + m and abs(y - cy) < h + m
    if "--kits" in argv:
        rec = np.fromfile(argv[argv.index("--kits") + 1], kp.KIT_DTYPE)
    else:
        rec, _ = kp.place_tile(doc)
    fig, ax = plt.subplots(figsize=(13, 13), dpi=110)
    # roads (surface width), junction discs
    for r in doc["roads"]:
        p = np.asarray(r["points_cm"], float)[:, :2] / 100.0
        if not any(inb(x, y, 40) for x, y in p):
            continue
        w = float(r.get("width_m") or 3.0)
        col = "#bdbdbd" if r.get("road_class") not in ("path", "track") else "#dedede"
        from shapely.geometry import LineString
        poly = LineString(p).buffer(w / 2, cap_style="flat")
        for g in getattr(poly, "geoms", [poly]):
            xs, ys = g.exterior.xy
            ax.fill(xs, ys, color=col, lw=0, zorder=1)
    for j in doc["junctions"]:
        x, y = np.asarray(j["node_cm"][:2]) / 100.0
        if inb(x, y, 20):
            ax.add_patch(plt.Circle((x, y), j.get("radius_m", 4) + 1.0, color="#cfcfcf", lw=0, zorder=1))
    # buildings
    polys = []
    for b in doc["buildings"]:
        for f in b["footprints_cm"]:
            r = np.asarray(f["outer"], float)[:, :2] / 100.0
            if any(inb(x, y, 30) for x, y in r):
                polys.append(r)
    ax.add_collection(PolyCollection(polys, facecolor="#f1ebe0", edgecolor="#6b6257", lw=0.6, zorder=2))
    # pieces
    names = np.array(kp.PIECES)
    x, y = rec["x"] / 100.0, rec["y"] / 100.0
    m = (np.abs(x - cx) < h) & (np.abs(y - cy) < h)
    rec, x, y = rec[m], x[m], y[m]
    nm = names[rec["piece"]]
    yaw = np.radians(rec["yaw"])
    d = np.column_stack([np.cos(yaw), np.sin(yaw)])
    nrm = np.column_stack([-np.sin(yaw), np.cos(yaw)]) * kp.STREET_FACE_SIGN
    length = np.array([_len(n) for n in nm]) * rec["sx"]
    seg = lambda sel: np.stack([np.column_stack([x[sel], y[sel]]), np.column_stack([x[sel], y[sel]]) + d[sel] * length[sel, None]], 1)
    is_wall = np.char.startswith(nm.astype(str), "SM_CW_") & ~np.isin(nm, ["SM_CW_Kolam", "SM_CW_MeterBox", "SM_CW_NumberPlaque"])
    is_gate = np.char.find(nm.astype(str), "Gate_") >= 0
    is_pgate = np.char.find(nm.astype(str), "PedGate") >= 0
    is_pillar = np.char.find(nm.astype(str), "Pillar") >= 0
    ax.add_collection(LineCollection(seg(is_wall & ~is_gate & ~is_pgate), colors="#1f1f1f", lw=1.6, zorder=4))
    ax.add_collection(LineCollection(seg(is_gate & ~is_pillar), colors="#d0312d", lw=3.5, zorder=5))
    ax.add_collection(LineCollection(seg(is_pgate), colors="#e88b1a", lw=3.0, zorder=5))
    # gate facing arrows
    g = is_gate & ~is_pillar & ~is_pgate
    mid = np.column_stack([x[g], y[g]]) + d[g] * (length[g, None] / 2)
    ax.quiver(mid[:, 0], mid[:, 1], nrm[g, 0], nrm[g, 1], color="#d0312d", angles="xy", scale_units="xy", scale=0.15, width=0.003, zorder=6)
    cats = [("shop", "SM_BP_Shop", "#2e6fd8", 3.0), ("window", "SM_BP_Window", "#3aa655", 1.0), ("balcony", "SM_BP_Balcony", "#7b3fbf", 2.0),
            ("roof parapet", "SM_BP_Roof_Parapet", "#9a9a9a", 0.8), ("entrance", "SM_BP_Entrance", "#e0b000", 3.0),
            ("AC / pipe / vent", "SM_BP_Wall", "#00a0a0", 1.0)]
    for label, pre, col, lw in cats:
        sel = np.char.startswith(nm.astype(str), pre)
        if pre == "SM_BP_Window":
            sel |= np.char.startswith(nm.astype(str), "SM_BP_Ventilator")
        if sel.any():
            # facade parts drawn 0.6 m out from the wall so they show beside the outline
            s = seg(sel) + (nrm[sel] * (-0.5 if "parapet" in label else 0.6))[:, None, :]
            ax.add_collection(LineCollection(s, colors=col, lw=lw, zorder=7, label=label))
    rf = np.isin(nm, list(kp.ROOF_FREE))
    ax.scatter(x[rf], y[rf], s=10, c="#444", marker="s", zorder=8, label="roof tank / mumty / dish / line")
    ax.plot([], [], color="#1f1f1f", lw=1.6, label="compound wall")
    ax.plot([], [], color="#d0312d", lw=3.5, label="vehicle gate (arrow: street side)")
    ax.plot([], [], color="#e88b1a", lw=3, label="pedestrian gate")
    ax.set_xlim(cx - h, cx + h)
    ax.set_ylim(cy + h, cy - h)          # Unreal y is south: flip so north is up
    ax.set_aspect("equal")
    ax.set_title(f"Kit placement, {size:.0f} m around E {ce:.0f} N {cn:.0f} (north up)  -  {len(rec)} pieces", fontsize=11)
    ax.legend(loc="lower left", fontsize=8, framealpha=0.9)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(out)
    print(out, len(rec), "pieces in view")


_LEN = {}


def _len(name):
    if not _LEN:
        import pathlib
        root = pathlib.Path(kp.__file__).resolve().parents[3] / "Game" / "Art"
        for f in ("CompoundWalls/compound_walls_manifest.json", "BuildingParts/building_parts_manifest.json"):
            for p in json.load(open(root / f, encoding="utf-8"))["pieces"]:
                _LEN[p["name"]] = p.get("snap_length_m") or p["size_m"][0]
    return float(_LEN.get(name, 0.5)) or 0.5


def _world_json(tile):
    import pathlib
    p = pathlib.Path(tile).resolve()
    for c in (p.parent.parent / "world.json", pathlib.Path(kp.__file__).resolve().parents[3] / "Data/Generated/unreal/chn_mah_proto/world.json"):
        if c.exists():
            return str(c)
    raise FileNotFoundError("world.json")


if __name__ == "__main__":
    main(sys.argv[1:])
