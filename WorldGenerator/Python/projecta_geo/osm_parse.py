"""Read a clipped OSM extract into classified layers.

Output: Data/Processed/osm/<world>.gpkg in EPSG:7755 with layers
  road_segments  roads split at junctions (one row per segment between junctions)
  road_nodes     junction / end nodes with degree
  railways       rail, metro, MRTS lines
  buildings      footprints with normalised attributes and height_source
  water_areas    lakes, reservoirs, riverbanks, tanks
  waterways      rivers, streams, canals, drains (lines)
  coastline      natural=coastline ways (land is on the left of each way)
  landcover      vegetation, agriculture, urban land use, beaches, wetlands
  pois           landmarks and amenities (points; areas reduced to a representative point)
  places         settlements (city, town, suburb, village, hamlet ...)

Every row carries its OSM type and id so it can be traced back to the source.
"""
from __future__ import annotations

from collections import defaultdict

import geopandas as gpd
import osmium
import shapely
from shapely.geometry import LineString

from . import buildings as bld
from . import roads
from .config import MASTER_CRS, PROCESSED_DIR, ensure_dir
from .osm_extract import clip_world
from .regions import world_extract_bbox_lonlat

RAILWAYS = {"rail", "subway", "light_rail", "monorail", "narrow_gauge", "tram"}
WATERWAYS = {"river", "stream", "canal", "drain", "ditch", "tidal_channel"}
SKIP_HIGHWAY_STATES = {"proposed", "construction", "abandoned", "razed", "disused"}

POI_AMENITY = {"place_of_worship", "hospital", "fuel", "police", "fire_station", "school", "college",
               "university", "bus_station", "marketplace", "townhall", "courthouse", "library",
               "ferry_terminal", "parking", "charging_station", "clinic", "post_office"}
POI_LEISURE = {"park", "stadium", "sports_centre", "golf_course", "water_park", "beach_resort"}
POI_MAN_MADE = {"lighthouse", "tower", "water_tower", "pier", "breakwater"}
PLACES = {"city", "town", "suburb", "quarter", "neighbourhood", "village", "hamlet", "locality",
          "isolated_dwelling"}

LANDCOVER = {
    ("landuse", "forest"): "vegetation_forest", ("natural", "wood"): "vegetation_forest",
    ("natural", "scrub"): "vegetation_scrub", ("natural", "heath"): "vegetation_scrub",
    ("landuse", "grass"): "vegetation_grass", ("landuse", "meadow"): "vegetation_grass",
    ("landuse", "village_green"): "vegetation_grass", ("landuse", "recreation_ground"): "vegetation_grass",
    ("natural", "grassland"): "vegetation_grass", ("leisure", "golf_course"): "vegetation_grass",
    ("leisure", "park"): "park", ("leisure", "garden"): "park",
    ("landuse", "farmland"): "agriculture", ("landuse", "farmyard"): "agriculture",
    ("landuse", "orchard"): "agriculture", ("landuse", "plant_nursery"): "agriculture",
    ("landuse", "residential"): "urban_residential", ("landuse", "commercial"): "urban_commercial",
    ("landuse", "retail"): "urban_commercial", ("landuse", "industrial"): "urban_industrial",
    ("landuse", "railway"): "urban_industrial", ("landuse", "port"): "urban_industrial",
    ("landuse", "quarry"): "bare", ("landuse", "construction"): "bare", ("landuse", "brownfield"): "bare",
    ("landuse", "greenfield"): "bare", ("natural", "bare_rock"): "bare",
    ("landuse", "cemetery"): "cemetery", ("landuse", "military"): "military",
    ("natural", "sand"): "beach_sand", ("natural", "beach"): "beach_sand",
    ("natural", "wetland"): "wetland", ("natural", "mud"): "wetland",
    ("landuse", "salt_pond"): "water_use", ("landuse", "aquaculture"): "water_use",
    ("leisure", "pitch"): "sports", ("leisure", "stadium"): "sports",
}


def _tags(obj) -> dict:
    return {t.k: t.v for t in obj.tags}


def _poi_kind(t: dict) -> str | None:
    if "tourism" in t and t["tourism"] not in ("yes",):
        return f"tourism:{t['tourism']}"
    if "historic" in t:
        return f"historic:{t['historic']}"
    if t.get("amenity") in POI_AMENITY:
        return f"amenity:{t['amenity']}"
    if t.get("leisure") in POI_LEISURE:
        return f"leisure:{t['leisure']}"
    if t.get("man_made") in POI_MAN_MADE:
        return f"man_made:{t['man_made']}"
    if t.get("railway") in ("station", "halt"):
        return f"railway:{t['railway']}"
    if t.get("aeroway") in ("aerodrome", "terminal"):
        return f"aeroway:{t['aeroway']}"
    if t.get("natural") in ("beach", "peak", "cape"):
        return f"natural:{t['natural']}"
    return None


def _landcover_kind(t: dict) -> str | None:
    for key in ("landuse", "natural", "leisure"):
        if key in t:
            k = LANDCOVER.get((key, t[key]))
            if k:
                return k
    return None


def _water_kind(t: dict) -> str | None:
    if t.get("natural") == "water":
        return t.get("water", "water")
    if t.get("waterway") == "riverbank":
        return "river"
    if t.get("landuse") in ("reservoir", "basin"):
        return t["landuse"]
    if "water" in t and t.get("natural") in (None, "water"):
        return t["water"]
    return None


class _Handler(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.wkb = osmium.geom.WKBFactory()
        self.road_ways = []      # (way_id, tags, node_ids, coords)
        self.rail, self.waterways, self.coast = [], [], []
        self.buildings, self.water, self.landcover, self.pois, self.places = [], [], [], [], []
        self.bad_geometries = 0

    # ---- nodes: POIs and places only --------------------------------------
    def node(self, n):
        if not n.tags:
            return
        t = _tags(n)
        name = t.get("name:en") or t.get("name", "")
        loc = n.location
        if t.get("place") in PLACES:
            self.places.append({"osm_type": "node", "osm_id": n.id, "place": t["place"], "name": name,
                                "name_local": t.get("name:ta", t.get("name", "")),
                                "population": roads.parse_number(t.get("population")),
                                "geometry": shapely.Point(loc.lon, loc.lat)})
        kind = _poi_kind(t)
        if kind:
            self.pois.append({"osm_type": "node", "osm_id": n.id, "kind": kind, "name": name,
                              "geometry": shapely.Point(loc.lon, loc.lat)})

    # ---- ways: lines ------------------------------------------------------
    def way(self, w):
        t = _tags(w)
        hw = t.get("highway")
        try:
            coords = [(nd.lon, nd.lat) for nd in w.nodes]
        except osmium.InvalidLocationError:
            self.bad_geometries += 1
            return
        if len(coords) < 2:
            return
        if hw in roads.KEPT_HIGHWAYS and t.get("area") != "yes" and not any(k in t for k in SKIP_HIGHWAY_STATES):
            self.road_ways.append((w.id, t, [nd.ref for nd in w.nodes], coords))
        elif t.get("railway") in RAILWAYS:
            self.rail.append({"osm_type": "way", "osm_id": w.id, "railway": t["railway"], "name": t.get("name", ""),
                              "bridge": t.get("bridge", "no") != "no", "tunnel": t.get("tunnel", "no") != "no",
                              "layer": int(roads.parse_number(t.get("layer")) or 0), "usage": t.get("usage", ""), "service": t.get("service", ""),
                              "electrified": t.get("electrified", ""), "ref": t.get("ref", ""), "operator": t.get("operator", ""),
                              "geometry": LineString(coords)})
        elif t.get("waterway") in WATERWAYS:
            self.waterways.append({"osm_type": "way", "osm_id": w.id, "waterway": t["waterway"],
                                   "name": t.get("name", ""), "geometry": LineString(coords)})
        if t.get("natural") == "coastline":
            self.coast.append({"osm_type": "way", "osm_id": w.id, "geometry": LineString(coords)})

    # ---- areas: closed ways and multipolygon relations -----------------------
    def area(self, a):
        t = _tags(a)
        is_building = t.get("building", "no") != "no"
        water = _water_kind(t)
        lc = _landcover_kind(t)
        poi = _poi_kind(t)
        if not (is_building or water or lc or poi):
            return
        try:
            geom = shapely.from_wkb(self.wkb.create_multipolygon(a))
        except Exception:
            self.bad_geometries += 1
            return
        if not geom.is_valid:
            geom = shapely.make_valid(geom)
        osm_type = "way" if a.from_way() else "relation"
        osm_id = a.orig_id()
        base = {"osm_type": osm_type, "osm_id": osm_id}
        if is_building:
            self.buildings.append({**base, **bld.attributes(osm_type, osm_id, t), "geometry": geom})
        if water:
            self.water.append({**base, "kind": water, "name": t.get("name", ""), "geometry": geom})
        if lc:
            self.landcover.append({**base, "kind": lc, "name": t.get("name", ""), "geometry": geom})
        if poi:
            self.pois.append({**base, "kind": poi, "name": t.get("name:en") or t.get("name", ""),
                              "geometry": geom.representative_point()})


def _segment_roads(road_ways):
    junctions = roads.junction_nodes([ids for _, _, ids, _ in road_ways])
    segs = []
    node_segments = defaultdict(list)
    node_coords = {}
    for way_id, tags, ids, coords in road_ways:
        attrs = roads.attributes(tags)
        for seq, nids, cs in roads.split_at_junctions(ids, coords, junctions):
            seg_id = f"RS-{way_id}-{seq:03d}"
            segs.append({"segment_id": seg_id, "osm_id": way_id, "from_node": nids[0], "to_node": nids[-1],
                         **attrs, "geometry": LineString(cs)})
            node_segments[nids[0]].append(seg_id)
            node_segments[nids[-1]].append(seg_id)
            node_coords[nids[0]] = cs[0]
            node_coords[nids[-1]] = cs[-1]
    for s in segs:
        conn = set(node_segments[s["from_node"]]) | set(node_segments[s["to_node"]])
        conn.discard(s["segment_id"])
        s["connected_segments"] = ",".join(sorted(conn))
    nodes = [{"node_id": nid, "degree": len(sids), "geometry": shapely.Point(node_coords[nid])}
             for nid, sids in node_segments.items()]
    return segs, nodes


def _gdf(rows, columns=None):
    if not rows:
        return gpd.GeoDataFrame({c: [] for c in (columns or [])}, geometry=[], crs="EPSG:4326")
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def parse_world(cfg: dict):
    pbf = clip_world(cfg)
    h = _Handler()
    h.apply_file(str(pbf), locations=True, idx="flex_mem")
    segs, nodes = _segment_roads(h.road_ways)

    # Only keep features that touch the extraction box (complete_ways pulls in long ways far outside).
    clip = shapely.box(*world_extract_bbox_lonlat(cfg))

    # Buildings OSM lacks, from the world's gap-fill source (Overture, overture.py)
    fill_stats = None
    if cfg.get("building_fill_source"):
        from .overture import fill_buildings
        from .sources import dataset_path
        fill, fill_stats = fill_buildings(h.buildings, dataset_path(cfg["building_fill_source"]), MASTER_CRS, clip)
        h.buildings.extend(fill)
    layers = {
        "road_segments": segs, "road_nodes": nodes, "railways": h.rail, "buildings": h.buildings,
        "water_areas": h.water, "waterways": h.waterways, "coastline": h.coast, "landcover": h.landcover,
        "pois": h.pois, "places": h.places,
    }
    out = ensure_dir(PROCESSED_DIR / "osm") / f"{cfg['id']}.gpkg"
    if out.exists():
        out.unlink()
    counts = {}
    for name, rows in layers.items():
        gdf = _gdf(rows)
        if len(gdf):
            gdf = gdf[gdf.intersects(clip)]
            sort_col = "segment_id" if name == "road_segments" else ("node_id" if name == "road_nodes" else "osm_id")
            gdf = gdf.sort_values(sort_col).reset_index(drop=True)
        gdf = gdf.to_crs(MASTER_CRS)
        gdf.to_file(out, layer=name, driver="GPKG", engine="pyogrio")
        counts[name] = len(gdf)
    counts["bad_geometries"] = h.bad_geometries
    if fill_stats is not None:
        counts.update({"fill_" + k: v for k, v in fill_stats.items()})
    return out, counts
