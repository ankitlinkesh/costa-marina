"""Project A geographic pipeline.

Turns licensed source data (OpenStreetMap, Copernicus DEM) into tiled,
validated data that the Unreal Engine importer consumes.

Modules
-------
config      Project paths and pipeline constants.
crs         Master CRS (EPSG:7755) and geodetic <-> master <-> Unreal conversion.
tiles       Hierarchical L1/L2/L3 tile grid and tile identifiers.
regions     Region / state metadata loaded from India_Master.
registry    SQLite tile registry (status, versions, dependencies, staleness).
osm_extract Clip a Geofabrik extract to a region with osmium-tool.
osm_parse   Read the clipped extract into classified layers (GeoPackage).
roads       Road classification, lane inference and junction segmentation.
buildings   Building attribute normalisation and height derivation.
terrain     DEM mosaic, reprojection and per-tile Unreal heightmaps.
tiler       Split processed layers into tiles and export Unreal tile JSON.
qa          Continuity, connectivity and coverage checks.
cli         `python -m projecta_geo ...` entry point.
"""

PIPELINE_VERSION = "0.1.1"
