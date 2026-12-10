"""Lake beds: only inside standing-water outlines, full depth away from the shore, level recorded from before carving."""
import json

import geopandas as gpd
import numpy as np
from rasterio.transform import from_origin
from shapely.geometry import Polygon

from projecta_geo.lakes import BED_DEPTH_M, carve_lakes


def test_lake_bed_is_carved_inside_the_outline_only(tmp_path):
    n, res = 120, 10.0
    tf = from_origin(0.0, n * res, res, res)
    dem = np.full((n, n), 12.0, np.float32)
    sea = np.zeros((n, n), bool)
    lake = Polygon([(300, 300), (900, 300), (900, 900), (300, 900)])
    gpd.GeoDataFrame({"osm_type": ["way"], "osm_id": [7], "kind": ["lake"], "name": [""]}, geometry=[lake], crs="EPSG:7755").to_file(
        tmp_path / "w.gpkg", layer="water_areas", driver="GPKG")
    out, stats = carve_lakes(dem, sea, tf, res, tmp_path / "w.gpkg", tmp_path / "levels.json")
    assert stats["lakes_carved"] == 1
    centre = out[60, 60]
    assert abs(centre - (12.0 - 0.15 - BED_DEPTH_M)) < 1e-3   # full depth in the middle
    assert out[5, 5] == 12.0 and out[115, 115] == 12.0         # untouched outside
    assert abs(json.load(open(tmp_path / "levels.json"))["levels"]["way/7"] - (12.0 - 0.15)) < 1e-6   # capped just under the shore
