"""Keep-real zones: which parts of the world stay faithful to the real map (see India_Master/GeographicDatabase/keep_real.json).

Project direction (2026-11-10): real skeleton, designed look. The skeleton (coast, main roads, rail, water, airport, famous places)
stays at its real OSM position and extent; everything else is free to be designed. This stage turns the rules into

  * ``zones/keep_real.png``  uint8 raster on the terrain lattice: 0 = designed area, 1 = tier 2 (real position, free look), 2 = tier 1 (real)
  * ``zones/zones.json``     matched landmarks (OSM id, kind, tier, Unreal location, radius), rules that matched nothing, area shares
  * ``zones/preview.png``    small map for a human check

Positions and extents always come from the OSM data. The rules file only selects features by kind and name, so nothing is invented.
"""
from __future__ import annotations

import json

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from rasterio.features import rasterize
from shapely.geometry import Point

from .config import GENERATED_DIR, INDIA_MASTER, PROCESSED_DIR, ensure_dir
from .crs import master_to_unreal
from .regions import world_origin
from .terrain import dem_path, grid_spec

RULES_PATH = INDIA_MASTER / "GeographicDatabase" / "keep_real.json"


def load_rules() -> dict:
    with open(RULES_PATH, encoding="utf-8") as f:
        return json.load(f)


def _radius(spec, buffers: dict) -> float:
    return float(buffers[spec]) if isinstance(spec, str) else float(spec)


def _kind_matches(kind: str, rule: dict) -> bool:
    if "kind" in rule:
        return kind == rule["kind"]
    return kind.startswith(rule["kind_prefix"])


def _containing_polygon(point: Point, polys: gpd.GeoDataFrame, max_area_m2: float):
    """Smallest polygon of `polys` that contains the point and is not enormous, or None."""
    if len(polys) == 0:
        return None
    idx = polys.sindex.query(point, predicate="within")
    best = None
    for i in idx:
        g = polys.geometry.iloc[i]
        if g.area <= max_area_m2 and (best is None or g.area < best.area):
            best = g
    return best


def zone_shape(point: Point, rule: dict, polys: gpd.GeoDataFrame, buffers: dict, max_area_m2: float):
    """Zone geometry for one POI under one rule: the containing footprint (buffered) if the rule asks and one exists, else a disc."""
    r = _radius(rule["radius_m"], buffers)
    if rule.get("polygon") == "containing":
        poly = _containing_polygon(point, polys, max_area_m2)
        if poly is not None:
            return poly.buffer(buffers["containing_polygon"]), "footprint"
    return point.buffer(r), "disc"


def name_matches(name: str, patterns) -> list[str]:
    """All patterns contained in the name (case-insensitive)."""
    n = name.lower()
    return [p for p in patterns if p.lower() in n]


def build_shapes(layers: dict, rules: dict):
    """Returns (shapes, landmarks, unmatched): shapes = [(geometry, tier, label)], landmarks = matched named features."""
    buf = rules["buffers_m"]
    max_area = rules["max_containing_polygon_km2"] * 1e6
    pois, lc, water = layers["pois"], layers["landcover"], layers["water_areas"]
    polys = gpd.GeoDataFrame(geometry=list(lc.geometry) + list(water.geometry), crs=lc.crs)
    shapes, landmarks = [], []
    kinds = pois["kind"].astype(str).to_numpy()
    names = pois["name"].fillna("").astype(str).to_numpy()
    used_patterns = {1: set(), 2: set()}

    for tier_key, tier in (("tier2", 1), ("tier1", 2)):  # raster value: tier 2 -> 1, tier 1 -> 2 (tier 1 wins)
        t = rules[tier_key]
        for rule in t.get("poi_kinds", []):
            for i in np.flatnonzero([_kind_matches(k, rule) for k in kinds]):
                geom, how = zone_shape(pois.geometry.iloc[i], rule, polys, buf, max_area)
                shapes.append((geom, tier, f"kind:{kinds[i]}"))
                if names[i]:
                    landmarks.append({"name": names[i], "kind": kinds[i], "osm_type": pois["osm_type"].iloc[i], "osm_id": int(pois["osm_id"].iloc[i]),
                                      "tier": 1 if tier == 2 else 2, "zone": how, "approximate": bool(rule.get("approximate", False)),
                                      "x": float(pois.geometry.iloc[i].x), "y": float(pois.geometry.iloc[i].y)})
        for i in np.flatnonzero([bool(n) for n in names]):
            hits = name_matches(names[i], t.get("named_pois", []))
            if hits:
                hit = hits[0]
                used_patterns[tier].update(hits)
                geom, how = zone_shape(pois.geometry.iloc[i], {"radius_m": 250, "polygon": "containing"}, polys, buf, max_area)
                shapes.append((geom, tier, f"name:{hit}"))
                landmarks.append({"name": names[i], "kind": kinds[i], "osm_type": pois["osm_type"].iloc[i], "osm_id": int(pois["osm_id"].iloc[i]),
                                  "tier": 1 if tier == 2 else 2, "zone": how, "approximate": False,
                                  "x": float(pois.geometry.iloc[i].x), "y": float(pois.geometry.iloc[i].y)})
        lcn = lc["name"].fillna("").astype(str).to_numpy()
        for i in np.flatnonzero([bool(n) for n in lcn]):
            hits = name_matches(lcn[i], t.get("named_landcover", []))
            if hits and lc.geometry.iloc[i].area <= max_area * 40:
                hit = hits[0]
                used_patterns[tier].update(hits)
                shapes.append((lc.geometry.iloc[i].buffer(buf["containing_polygon"]), tier, f"area:{hit}"))
                c = lc.geometry.iloc[i].representative_point()
                landmarks.append({"name": lcn[i], "kind": f"landcover:{lc['kind'].iloc[i]}", "osm_type": lc["osm_type"].iloc[i],
                                  "osm_id": int(lc["osm_id"].iloc[i]), "tier": 1 if tier == 2 else 2, "zone": "footprint", "approximate": False,
                                  "x": float(c.x), "y": float(c.y)})

    unmatched = {}
    for tier_key, tier in (("tier1", 2), ("tier2", 1)):
        pats = list(rules[tier_key].get("named_pois", [])) + list(rules[tier_key].get("named_landcover", []))
        unmatched[tier_key] = sorted(p for p in set(pats) if p not in used_patterns[tier])
    return shapes, landmarks, unmatched


def skeleton_shapes(layers: dict, rules: dict):
    """Linear and areal skeleton: main roads, rail, water, coast strip. All tier 1."""
    buf = rules["buffers_m"]
    shapes = []
    roads = layers["road_segments"]
    main = roads[roads["road_class"].isin(rules["road_classes"])]
    half = main["width_m"].astype(float).clip(3.0, 40.0).to_numpy() * 0.5 + buf["main_road_extra"]
    shapes += [(g, 2, "road") for g in shapely.buffer(main.geometry.values, half)]
    rail = layers["railways"]
    shapes += [(g, 2, "rail") for g in shapely.buffer(rail.geometry.values, buf["rail"])]
    wa = layers["water_areas"]
    wa = wa[~wa["kind"].isin(["wastewater", "drain", "ditch"])]
    shapes += [(g, 2, "water") for g in shapely.buffer(wa.geometry.values, buf["water"])]
    ww = layers["waterways"]
    ww = ww[ww["waterway"].isin(["river", "canal"])]
    shapes += [(g, 2, "waterway") for g in shapely.buffer(ww.geometry.values, buf["waterway"])]
    shapes += [(g, 2, "coast") for g in shapely.buffer(layers["coastline"].geometry.values, buf["coast_strip"])]
    return shapes


def rasterize_zones(shapes, spec: dict) -> np.ndarray:
    """uint8 raster on the terrain lattice. Painted in ascending tier so tier 1 (value 2) overwrites tier 2 (value 1)."""
    out = np.zeros((spec["height"], spec["width"]), np.uint8)
    for value in (1, 2):
        sel = [(g, value) for g, t, _ in shapes if t == value and g is not None and not g.is_empty]
        if sel:
            m = rasterize(sel, out_shape=out.shape, transform=spec["transform"], fill=0, all_touched=True, dtype="uint8")
            out[m > 0] = value
    return out


PADDY_CLASS = 7
PADDY_SOURCE_CLASSES = (0, 5, 6)     # unmapped, grass, scrub
PADDY_SHARE = 0.30                   # of eligible designed open land
PADDY_BLOB_PX = 28                   # ~ 280 m blobs


def designed_landcover(cls_map: np.ndarray, zones: np.ndarray) -> tuple[np.ndarray, dict]:
    """Land-cover raster with rice paddies (class 7, agriculture) painted into open designed land. Real zones are untouched."""
    from scipy import ndimage
    rng = np.random.default_rng(7757)
    ch, cw = cls_map.shape[0] // PADDY_BLOB_PX + 3, cls_map.shape[1] // PADDY_BLOB_PX + 3
    coarse = ndimage.gaussian_filter(rng.random((ch, cw)).astype(np.float32), 1.2, mode="wrap")
    noise = ndimage.zoom(coarse, PADDY_BLOB_PX, order=1)[: cls_map.shape[0], : cls_map.shape[1]]
    eligible = (zones == 0) & np.isin(cls_map, PADDY_SOURCE_CLASSES)
    out = cls_map.copy()
    if eligible.any():
        thr = np.quantile(noise[eligible], 1.0 - PADDY_SHARE)
        out[eligible & (noise >= thr)] = PADDY_CLASS
    return out, {"eligible_px": int(eligible.sum()), "paddy_px": int((out != cls_map).sum())}


def build_zones(cfg: dict) -> dict:
    rules = load_rules()
    gpkg = PROCESSED_DIR / "osm" / f"{cfg['id']}.gpkg"
    layers = {n: gpd.read_file(gpkg, layer=n, engine="pyogrio") for n in
              ("pois", "landcover", "water_areas", "waterways", "railways", "coastline")}
    layers["road_segments"] = gpd.read_file(gpkg, layer="road_segments", engine="pyogrio", columns=["road_class", "width_m"])
    spec = grid_spec(cfg)

    shapes, landmarks, unmatched = build_shapes(layers, rules)
    shapes += skeleton_shapes(layers, rules)
    zones = rasterize_zones(shapes, spec)

    with rasterio.open(dem_path(cfg)) as src:
        dem = src.read(1)
    land = dem > cfg["heightmap"]["sea_floor_m"] + 0.01
    land_px = max(int(land.sum()), 1)
    share = {"tier1_real": round(float(((zones == 2) & land).sum()) / land_px, 4),
             "tier2_real_position": round(float(((zones == 1) & land).sum()) / land_px, 4),
             "designed": round(float(((zones == 0) & land).sum()) / land_px, 4)}

    out_dir = ensure_dir(GENERATED_DIR / "unreal" / cfg["id"] / "zones")
    with rasterio.open(out_dir / "keep_real.png", "w", driver="PNG", width=zones.shape[1], height=zones.shape[0], count=1, dtype="uint8") as dst:
        dst.write(zones, 1)

    origin = world_origin(cfg)
    best = {}
    for lm in landmarks:  # a feature matched by several rules keeps its strongest (lowest-number) tier
        k = (lm["osm_type"], lm["osm_id"])
        if k not in best or lm["tier"] < best[k]["tier"]:
            best[k] = lm
    uniq = []
    for lm in best.values():
        x, y, _ = master_to_unreal(lm["x"], lm["y"], 0.0, origin)
        lm["location_cm"] = [round(float(x), 1), round(float(y), 1)]
        del lm["x"], lm["y"]
        uniq.append(lm)
    uniq.sort(key=lambda m: (m["tier"], m["name"]))
    doc = {"version": rules["version"], "world": cfg["id"], "provenance": "positions and extents from OSM (see DATA_SOURCES_AND_LICENSING.md); "
           "zones select what stays real, everything outside is designed",
           "raster": {"file": "keep_real.png", "values": {"0": "designed", "1": "tier 2: real position, free look", "2": "tier 1: real"},
                      "size_px": [int(zones.shape[1]), int(zones.shape[0])], "spacing_m": round(spec["res"], 3),
                      "origin_master_m": [spec["transform"].c, spec["transform"].f]},
           "land_share": share, "landmarks": uniq, "rules_without_match": unmatched}
    with open(out_dir / "zones.json", "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    _write_preview(out_dir / "preview.png", zones, land)

    lc_dir = GENERATED_DIR / "unreal" / cfg["id"] / "landcover"
    designed_info = {"enabled": False}
    if (lc_dir / "landcover.png").exists():
        from PIL import Image
        cls_map = np.asarray(Image.open(lc_dir / "landcover.png"))
        if cls_map.shape == zones.shape:
            dl, designed_info = designed_landcover(cls_map, zones)
            Image.fromarray(dl).save(lc_dir / "landcover_designed.png")
            designed_info["enabled"] = True
    return {"designed_landcover": designed_info, "land_share": share, "landmarks": len(uniq), "tier1_landmarks": sum(1 for m in uniq if m["tier"] == 1),
            "rules_without_match": unmatched, "out": str(out_dir)}


def _write_preview(path, zones: np.ndarray, land: np.ndarray, step: int = 4):
    from PIL import Image
    z, l = zones[::step, ::step], land[::step, ::step]
    img = np.zeros(z.shape + (3,), np.uint8)
    img[~l] = (20, 40, 70)
    img[l] = (35, 40, 35)
    img[(z == 1) & l] = (230, 150, 40)
    img[(z == 2) & l] = (220, 50, 50)
    Image.fromarray(img).save(path)
