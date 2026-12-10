"""Overture Maps buildings as a gap filler for OSM.

OSM has mapped only part of the buildings in Indian cities (central Mylapore: wide gaps between mapped buildings).
Overture's buildings theme merges OSM with machine-traced footprints (Microsoft ML Buildings, Google Open Buildings and
others). Here only the footprints OSM does not have are taken:

  1. fetch_buildings: Overture's buildings inside the world's extract box, read straight from its public GeoParquet
     release (anonymous S3, bbox filter on the row groups), written once to Data/Source/overture/ and registered like
     any other source (datasets.json; its sha256 then pins it).
  2. fill_buildings (at `parse`): drop Overture's own copies of OSM buildings (sources dataset OpenStreetMap), drop
     every footprint that overlaps an OSM building by more than OVERLAP_SHARE of either area, drop slivers and
     underground parts; the rest become buildings with osm_type "overture", a stable 63-bit id from the Overture id and
     the usual attributes (height and floors from Overture when present, else our procedural height; tagged
     height_source accordingly).

Licence: Overture buildings theme, ODbL-1.0 (see DATA_SOURCES_AND_LICENSING.md for the attribution).
"""
from __future__ import annotations

import hashlib

import numpy as np
import shapely

from . import buildings as bld

BUCKET = "overturemaps-us-west-2"
REGION = "us-west-2"
COLUMNS = ["id", "geometry", "bbox", "sources", "height", "num_floors", "min_height", "roof_shape", "class", "subtype",
           "is_underground"]
OVERLAP_SHARE = 0.2          # an Overture footprint overlapping an OSM building by more than this share is the same one
MIN_AREA_M2 = 12.0           # smaller footprints are tracing noise (sheds, cars, shadows)
# Overture building class -> the OSM building value our rules know (TYPE_RULES in buildings.py)
CLASS_TO_OSM = {"house": "house", "residential": "residential", "apartments": "apartments", "detached": "detached",
                "semidetached_house": "semidetached_house", "terrace": "terrace", "commercial": "commercial",
                "retail": "retail", "office": "office", "industrial": "industrial", "warehouse": "warehouse",
                "school": "school", "university": "university", "college": "college", "hospital": "hospital",
                "church": "church", "temple": "temple", "mosque": "mosque", "religious": "religious", "garage": "garage",
                "garages": "garages", "shed": "shed", "hut": "hut", "roof": "roof", "hotel": "hotel", "civic": "civic",
                "public": "public", "government": "government", "train_station": "train_station"}


def fetch_buildings(bbox_lonlat, release: str, out_path) -> int:
    """Overture buildings intersecting bbox (lon0, lat0, lon1, lat1) of a release -> GeoParquet at out_path."""
    import pyarrow as pa
    import pyarrow.dataset as ds
    import pyarrow.fs as pfs
    import pyarrow.parquet as pq
    x0, y0, x1, y1 = bbox_lonlat
    s3 = pfs.S3FileSystem(anonymous=True, region=REGION)
    d = ds.dataset(f"{BUCKET}/release/{release}/theme=buildings/type=building", filesystem=s3, format="parquet")
    filt = ((ds.field("bbox", "xmax") >= x0) & (ds.field("bbox", "xmin") <= x1) &
            (ds.field("bbox", "ymax") >= y0) & (ds.field("bbox", "ymin") <= y1))
    cols = [c for c in COLUMNS if c in d.schema.names]
    table = d.to_table(columns=cols, filter=filt)
    meta = dict(d.schema.metadata or {})
    table = table.replace_schema_metadata({k: v for k, v in meta.items() if k == b"geo"} or None)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table.combine_chunks() if table.num_rows else pa.Table.from_pylist([], schema=table.schema), out_path,
                   compression="zstd")
    return table.num_rows


def stable_id(overture_id: str) -> int:
    return int.from_bytes(hashlib.sha256(overture_id.encode()).digest()[:8], "big") >> 1


def _from_osm(sources) -> bool:
    try:
        return any((s or {}).get("dataset") == "OpenStreetMap" for s in (sources or []))
    except TypeError:
        return False


def fill_buildings(osm_rows: list[dict], parquet_path, crs_metric: str, clip=None) -> tuple[list[dict], dict]:
    """Overture footprints that OSM lacks, as building rows (lon/lat geometry, like osm_parse's). Returns (rows, stats)."""
    import geopandas as gpd
    ov = gpd.read_parquet(parquet_path)
    stats = {"overture_in": int(len(ov))}
    if not len(ov):
        return [], stats
    if clip is not None:
        ov = ov[ov.intersects(clip)]
    keep = ~ov["sources"].map(_from_osm).astype(bool)
    if "is_underground" in ov:
        keep &= ~ov["is_underground"].fillna(False).astype(bool)
    stats["overture_from_osm"] = int((~keep).sum())
    ov = ov[keep & ov.geometry.notna()].copy()
    ov["geometry"] = shapely.make_valid(ov.geometry.values)
    ov = ov[ov.geom_type.isin(["Polygon", "MultiPolygon"])]
    ovm = ov.to_crs(crs_metric)
    ovm = ovm[ovm.area >= MIN_AREA_M2]
    osm = gpd.GeoDataFrame(geometry=[r["geometry"] for r in osm_rows], crs="EPSG:4326").to_crs(crs_metric)
    osm = osm[osm.geometry.notna() & ~osm.geometry.is_empty]
    osm["geometry"] = shapely.make_valid(osm.geometry.values)
    tree = shapely.STRtree(osm.geometry.values)
    oi, si = tree.query(ovm.geometry.values, predicate="intersects")
    dup = np.zeros(len(ovm), bool)
    if len(oi):
        a = ovm.geometry.values[oi]
        b = osm.geometry.values[si]
        inter = shapely.area(shapely.intersection(a, b))
        share = np.maximum(inter / np.maximum(shapely.area(a), 1e-9), inter / np.maximum(shapely.area(b), 1e-9))
        dup[np.unique(oi[share > OVERLAP_SHARE])] = True
    stats["overlapping_osm"] = int(dup.sum())
    ovm = ovm[~dup]
    stats["small_dropped"] = int(len(ov) - len(ovm) - stats["overlapping_osm"])
    lonlat = ovm.to_crs("EPSG:4326")
    rows = []
    for (_, r), g in zip(ovm.iterrows(), lonlat.geometry.values):
        oid = stable_id(str(r["id"]))
        tags = {"building": CLASS_TO_OSM.get(r.get("class") or "", "yes")}
        h = r.get("height")
        if h is not None and np.isfinite(h):
            tags["height"] = str(float(h))
        nf = r.get("num_floors")
        if nf is not None and np.isfinite(nf):
            tags["building:levels"] = str(int(nf))
        if r.get("roof_shape"):
            tags["roof:shape"] = str(r["roof_shape"])
        mh = r.get("min_height")
        if mh is not None and np.isfinite(mh):
            tags["min_height"] = str(float(mh))
        attrs = bld.attributes("overture", oid, tags)
        if attrs["height_source"] in ("tag", "levels_tag"):
            attrs["height_source"] = "overture_" + attrs["height_source"]
        rows.append({"osm_type": "overture", "osm_id": oid, **attrs, "geometry": g})
    stats["filled"] = len(rows)
    return rows, stats
