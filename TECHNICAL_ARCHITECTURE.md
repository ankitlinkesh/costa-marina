# Technical architecture

Last updated 2026-11-03. Decisions marked **(decided)** are implemented; **(proposed)** are not built yet.

## 1. Principles
- Source geographic data is authoritative. Procedural or AI content may decorate, never relocate, roads, coastlines or footprints.
- Every inferred value carries a `*_source` field (`tag`, `ref`, `levels_tag`, `default`, `procedural`).
- Deterministic: the same inputs give byte-identical outputs (verified: 43/43 output files identical across a rebuild).
- Regenerate by tile: each L2 tile records an input fingerprint; only stale tiles need rebuilding.
- The geographic system knows nothing about gameplay. Unreal consumes its exports.

## 2. Coordinate systems (decided)

| Space | Definition | Used for |
|---|---|---|
| Geodetic | WGS 84 lon/lat (EPSG:4326) | Source data |
| Master | **EPSG:7755 WGS 84 / India NSF LCC** (lat_0 24°, lon_0 80°, std parallels 12.473° / 35.173°, false origin 4,000 km / 4,000 km), metres | All tiling and processing |
| Unreal | cm relative to a per-world origin; **+X East, +Y South, +Z Up** (Cesium convention) | Engine |
| Height | EGM2008 orthometric metres (Copernicus) minus world height datum | Z |

Why EPSG:7755: one continuous conformal plane for the whole country, so tiles from any two regions line up by translation alone. It is India's official national-framework projection.

Trade-off measured on this machine (scale factor k = grid distance / true distance):

| Place | Distance error |
|---|---|
| Chennai Marina | −0.19 % |
| Mahabalipuram | −0.05 % |
| Leh | −0.35 % |
| Delhi | −1.63 % |
| Mumbai | −1.57 % |
| Guwahati | −1.88 % |
| Kanyakumari | +1.78 % |
| Indira Point | +2.44 % |

Shapes and angles are exact (conformal). Distances are uniformly off by k within a region; across the prototype that is under 100 m over 50 km. If a region later needs true local distances, a per-world scale correction can be added to `WorldOrigin`. The cost is that worlds would then join by a similarity transform instead of a pure translation.

**Precision / rebasing.** Raw lat/lon is never an engine coordinate. Each Unreal world has an origin on the master plane snapped to an L2 tile corner, which keeps in-world coordinates within roughly ±60 km. UE5 Large World Coordinates (double precision) cover the rest. World Partition does not support classic world-origin rebasing, so "rebasing" here means **one origin per world**: the country is split into worlds of a few hundred km, each with its own origin.

Prototype origin: E 4,020,000 / N 2,780,000 (80.1845 E, 12.8285 N).

## 3. Tile hierarchy (decided)

Grids are anchored at master (0, 0), so a tile index is `floor(coord / size)`.

| Level | Size | Canonical ID | Purpose |
|---|---|---|---|
| L0 | India | — | `india_master.json` extent, CRS, 36 states/UTs |
| L1 | 50 km | `IN-L1-E0080-N0055` | processing sector |
| L2 | 10 km | `IN-L2-E0402-N0280` | geographic tile, unit of regeneration |
| L3 | 500 m | `IN-L3-E08040-N05600` | runtime streaming cell candidate |

Readable aliases such as `IN-TN-CHN-008` are assigned per region: the owning region is the first one whose planning box contains the tile centre, and tiles are numbered north→south, west→east. The canonical ID is the permanent key. An alias stays stable only while the region's extent is unchanged.

## 4. Pipeline (decided, `WorldGenerator/Python/projecta_geo`)

```
datasets.json ──register-sources──► registry (sha256 per dataset; mismatch = hard stop)
Geofabrik PBF ──clip (osmium, tile frame + 2 km)──► Data/Interim/osm/<world>.osm.pbf
              ──parse (pyosmium)──► Data/Processed/osm/<world>.gpkg  (EPSG:7755, 10 layers)
Copernicus DEM ──terrain──► Data/Processed/terrain/<world>_dem.tif  + Generated/.../heightmaps/*.png
gpkg + DEM ──tile──► Generated/unreal/<world>/tiles/<tile>.json, world.json; registry rows
everything ──qa──► Processed/qa/<world>_qa.json, Documentation/QA/<world>.md; registry qa_status
```

- **Roads:** OSM ways split at junctions into segments `RS-<wayid>-<seq>` carrying from/to node, connected segments, class, ref, lanes, width, surface, oneway, bridge/tunnel/layer, max speed, access, drivable and gameplay tags. Classes: expressway, national_highway, state_highway, district_road, major_local_road, village_road, city_street, service_road, track, path. A `ref` (NH/SH/MDR/NE) overrides the highway-tag guess.
- **Road heights:** densified to ≤10 m and draped on the DEM. Bridges and tunnels are interpolated between their end heights along the unclipped segment, so seams agree.
- **Buildings:** the footprint is kept intact and owned by the tile containing its representative point. Height comes from `height`, then `building:levels`, then a deterministic procedural default.
- **Terrain:** the DEM is reprojected to a pixel-centre lattice aligned with the L2 grid (9.92 m for 1009 px/tile), so neighbouring tiles share edge samples. Sea is found by polygonising the OSM coastline with the frame (land is on the left of coastline ways) and set to a flat −5 m placeholder.
- **Seams:** lines are clipped exactly at tile borders, and ends within 1 mm are snapped onto the border. QA confirms every crossing has a partner (1,584/1,584 roads).

## 5. Registry (decided, SQLite; PostGIS proposed)
`Data/Processed/registry/tile_registry.sqlite` holds `tiles` (id, level, indices, alias, region, state, world, CRS, master and lon/lat bounds, data availability, processing/asset/QA status, version, input fingerprint, pipeline version, dependencies, feature counts) and `datasets` (id, path, sha256, snapshot, licence).

A tile is outdated when its stored fingerprint differs from the current one (dataset hashes + pipeline version + world config). Its version increments only when the inputs change.

SQLite needs no server for one developer. Move to PostgreSQL/PostGIS when more than one machine writes, or when India-wide spatial queries are needed (proposed: Phase 2). The schema maps one to one.

## 6. Unreal integration (partly built)
- **Built:** project `Game/ProjectA.uproject` (UE 5.8.4; project names cannot contain spaces), with modules `ProjectA` (game) and `ProjectAGeo` (runtime).
  - Plugins enabled: Chaos Vehicles, PCG, Water, Geometry Scripting, Procedural Mesh, Python Editor Script, Editor Scripting Utilities, Modeling Tools.
  - Nanite, Lumen and virtual shadow maps are on; world origin rebasing is off.
- **Built:** `ProjectAGeo` contains `FProjectAMasterProjection` (EPSG:7755 LCC in pure C++, no PROJ), `FProjectAWorldOrigin` and `FProjectATileKey`. These are ports of `crs.py` and `tiles.py`.
  - The `ProjectA.Geo.*` automation tests check them against pyproj vectors (within 1 mm forward, 1e-8° inverse) and against values from `world.json`.
  - Build with `Game/Scripts/build.ps1`; test with `Game/Scripts/test.ps1`.
- Proposed: character and vehicle content from the UE 5.8 Third Person and Vehicle templates. These packs only install through the editor (Add → Add Feature or Content Pack).
- Proposed: `UProjectAGeoSubsystem` loads `world.json` at runtime.
- Editor importer (Python Editor Script Plugin + Geometry Script, ported to C++ later):
  - landscape from the tiled heightmaps (scale XY 992.1 cm/quad, Z 100 %)
  - road meshes from `points_cm` (spline mesh or Geometry Script sweep, flattened corridor, lane markings by class)
  - buildings extruded from footprints plus base height
  - water, land-cover masks for PCG
  - one Data Layer per content type, one World Partition actor per L3 cell where it helps
- Streaming: World Partition runtime grid starting at 512 m cells (about L3) with a 2–3 km loading range, raised with speed. HLOD layers for buildings and roads beyond the loading range. Predictive loading sources follow vehicle velocity. To be tuned by profiling.
- Sea: the UE Water plugin ocean, with the coastline from `coastline` lines.

## 7. Multiplayer (proposed)
Server-authoritative Unreal dedicated servers, one session per region world (not per country). Single-player runs without any backend. Accounts, persistence and matchmaking are decided later between PlayFab and a custom backend on PostgreSQL. Nothing is built yet.

## 8. Scale reality check
- Chennai–Mahabalipuram alone has 255 k road segments, 382 k buildings and 15,648 km of drivable road. India is roughly 1,000× this area.
- India-wide work therefore has to be batch per region, with distant regions as HLOD/impostor representations. Hand-authored quality goes to the 17 focus regions.
- "One continuous India" is honoured at the data level (one plane, seamless tiles). In-engine it is a chain of region worlds with seamless handover. A single World Partition map of the whole country is not a realistic target for UE5.
