# Data sources and licensing

Machine-readable manifest with hashes: `India_Master/GeographicDatabase/datasets.json`.
This is an engineering summary, not legal advice. Get a lawyer's review before any public release.

## Datasets in use

| ID | What | Snapshot | Licence | Attribution required |
|---|---|---|---|---|
| `geofabrik_southern_zone` | OpenStreetMap, Geofabrik "India – Southern Zone" extract (533 MB PBF) | 2026-11-01T21:21:36Z, replication seq 1846; MD5 verified against Geofabrik | ODbL 1.0 | "© OpenStreetMap contributors" |
| `Copernicus_DSM_COG_10_N12_00_E080_00_DEM` | Copernicus DEM GLO-30, 1°×1° tile | public release, object dated 2022-05-09 | Copernicus DEM GLO-30 licence: free, including commercial use | Yes (text in manifest) |
| `Copernicus_DSM_COG_10_N13_00_E080_00_DEM` | same, tile N13 | same | same | same |
| `overture_buildings_chn_mah` | Overture Maps buildings theme, cut to the world's extract box; used only to fill gaps where OSM has no building (`projecta_geo/overture.py`) | release 2026-11-18.0 | ODbL 1.0 | "© OpenStreetMap contributors, Overture Maps Foundation" (the theme also carries Microsoft ML Buildings, Google Open Buildings and Esri Community Maps footprints) |

Downloads: `https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf` (stored renamed with its date) and `https://copernicus-dem-30m.s3.amazonaws.com/<tile>/<tile>.tif`. No account was needed and nothing was paid for.

## Obligations
- **ODbL (OSM).**
  - The game is a "Produced Work", so the game itself can use any licence, but the credits must show "© OpenStreetMap contributors" and mention the ODbL.
  - If we publicly distribute a *derivative database* (e.g. our processed GeoPackage or tile JSONs as data), it must be offered under ODbL.
  - Shipping it baked into game assets is generally treated as a Produced Work. Confirm this with counsel.
  - Every tile JSON and `world.json` carries an `attribution` field.
- **Copernicus DEM.** Free use with the attribution text in the manifest. GLO-30 is a *surface* model (includes buildings and canopy) and has no bathymetry.

## Not used, and why
- **Satellite imagery:** none downloaded. Google/Bing/Mapbox imagery may not be used to make game content. Free sources (Sentinel-2, 10 m) are allowed with attribution, but they are too coarse for textures.
- **FABDEM** (bare-earth DEM): it would remove building bumps, but its licence is CC BY-NC-SA, which forbids commercial use.
- **Real vehicle brands and models** (e.g. the cars in the art references): need manufacturer licences. Use original designs.
- **Forza, GTA, or any other game's assets, audio, or code:** never.

## Boundary depiction (high risk, unresolved)
India regulates how its national boundary is shown on maps. OSM in some disputed areas (J&K, Ladakh, Arunachal Pradesh) follows on-the-ground lines that differ from the Survey of India official map.

Before any state or national boundary appears in the game, the external boundary must follow the Survey of India's official depiction. This needs legal review. No boundary data is in the project yet.

## Art references
`Documentation/ArtReference/` holds five images the project owner supplied as mood references. Their copyright status is unknown, and at least one looks like a screenshot from a commercial game.

They are git-ignored, must not be shipped, and must not be traced or copied. Use them for lighting and mood targets only.

## Inferred vs verified data (prototype world)
From `Documentation/QA/chn_mah_proto.md`:
- **Building heights:** 97.8 % procedural, 2.2 % from `building:levels`, 0.02 % from `height`.
- **Road lanes:** 95.8 % default. **Road surface:** 90.7 % default.

Every record states its source, so these defaults can be replaced as better data arrives (OSM edits, field survey, licensed datasets).

## Poly Haven textures and sky (downloaded 2026-11-08)
CC0 (public domain), from https://polyhaven.com via its public API; no attribution required, credited here anyway. Stored in `Data/Source/polyhaven/` (git-ignored), 2K JPG maps (diffuse, GL normal, roughness, AO, displacement).
- `red_laterite_soil_stones` (Amal Kumar), `coast_sand_01` (Rob Tuytel), `leafy_grass` (Charlotte Baglioni), `asphalt_04` (Jenelle van Heerden, Sergej Majboroda), `white_stucco` (Amal Kumar), `rock_boulder_cracked` (Dario Barresi, Dimitrios Savva), `bark_brown_01` (Rob Tuytel), `sparse_grass` (Amal Kumar).
- Added 2026-11-23 for the BeamNG.Earth pilot level (`Game/Scripts/import_bne_pilot.py`): `concrete_pavement` (Charlotte Baglioni), `brushed_concrete` (Dario Barresi, Dimitrios Savva), `clay_roof_tiles` (Amal Kumar), `grey_roof_01` (Rob Tuytel), `painted_plaster_wall` (Amal Kumar), `corrugated_iron` (Jenelle van Heerden, Dimitrios Savva), `gravel` (Dimitrios Savva), `cobblestone_01` (Rob Tuytel), `metal_plate` (Rob Tuytel); 2K diffuse, GL normal and roughness only.
- HDRI `syferfontein_6d_clear_puresky` (Greg Zaal, sky edit Jarod Guest), 2K .hdr: low-sun clear sky, used as the golden-hour reference.

## Real vs designed content (from 2026-11-10)
Project A is a *real skeleton, designed look* world. Content inside the keep-real zones (`India_Master/GeographicDatabase/keep_real.json`) comes from OSM and the DEM and is verifiable. Content outside them (designed towns, blocks, scenery, props) is invented for visual quality and must never be described as real data. Landmarks in `zones.json` carry their OSM type and id; rules that select nothing are listed under `rules_without_match`.

## Blender and hand-made models (2026-11-12)
Blender 5.3.0 (GPL, downloaded from download.blender.org, SHA-256 checked against the published value) is used as a **build tool only**, portable in `Tools/blender/` (git-ignored). Models it produces (`Tools/blender_scripts/*.py`, FBX in `Data/Source/landmarks/`) are our own work and carry no Blender licence obligations. The Shore Temple model is **designed and stylised**; only its position, footprint size and orientation are real (OSM way 370135158, DEM height). Textures on it: Poly Haven `rock_boulder_cracked` (CC0).

## Trees, street props, stations and trains (2026-11-12)
The 20 tree species, the street props (cars, autorickshaw, motorcycle, bus, utility poles, bus shelter, hoarding) and the rail models (suburban EMU, express locomotive and coach, metro car, platform segment, metro station hall) are built from our own scripts in `Tools/blender_scripts/trees/` with the portable Blender; the OBJ outputs (`Data/Source/trees/`, git-ignored) are our own work. All of them are **designed**: generic shapes, no real vehicle brands or liveries copied. Station **positions and names** are real (OSM); what stands there, which train stands where, and all tree and prop positions are procedural (seeded) and must not be presented as observed. Bridge, flyover and viaduct deck heights are design choices (game-scale clearances), not measurements. Road widths are scaled up 1.45x from OSM-derived widths for driving (design choice).

## Car model: "Car Concept" (downloaded 2026-11-12)
- **Source:** Khronos glTF Sample Assets, `Models/CarConcept/glTF-Binary/CarConcept.glb` (https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/CarConcept), SHA-256 `c272098089d78c5cd9fd9f24ff50ee8acf8d932c55f2d55fc10adb6c8998966b`. Stored in `Data/Source/vehicles/carconcept/` (git-ignored) with its LICENSE.md and README.md.
- **Licence:** model and textures **CC BY 4.0**, "Car Concept" by Eric Chadwick, (c) 2024 Darmstadt Graphics Group GmbH (https://creativecommons.org/licenses/by/4.0/). Attribution is required wherever the game is shown or distributed (credits screen, store page).
- **Trademarks removed:** the file carries the Khronos and 3D Commerce logos, which are trademarks and not covered by CC BY. `Tools/blender_scripts/vehicle/prep_car.py` blanks the logo texture (licence plate and emissive overlays), paints over the tyre-sidewall logos and flattens the sidewall lettering out of the normal map. No real car brand is involved: it is a designed concept car.
- **Changes made (CC BY asks for these to be indicated):** logos removed as above, front wheels straightened, re-centred on the ground, rigged with a root and four wheel bones, split into a body and four wheel meshes, paint/glass/lamp materials replaced in Unreal.

## Scanned trees and shrubs: Poly Haven models (downloaded 2026-11-13)
- **Assets:** `island_tree_01`, `island_tree_02`, `island_tree_03`, `jacaranda_tree`, `pachira_aquatica_01`, `shrub_01`, `fern_02` (https://polyhaven.com/a/<id>), glTF with 1k JPG textures plus the separate 1k alpha maps; MD5 checked against the Poly Haven API. Stored in `Data/Source/polyhaven_models/` (git-ignored) with `provenance.json` (names and authors, e.g. Rob Tuytel and Rico Cilliers for the island trees).
- **Licence:** CC0 (public domain); no attribution required, credited anyway.
- **Use:** `Tools/blender_scripts/trees/scan_trees.py` stands each model on its base and scales it to the height of the species it stands in for (mango, neem, tamarind, peepal, rain tree, banyan, jamun and pongamia use the three island trees, with wider crowns for rain tree and banyan; jacaranda uses the jacaranda; the generic shrub uses one pachira plant). These are **not** botanically those species: the shapes are generic tropical trees, used for looks (designed). Palms, casuarina, the flowering trees and banana are still our Blender models.

## Building footprints near roads (2026-11-13)
Because roads are widened for driving (design choice), building footprints that reach into the widened road surface are trimmed back to the road edge plus 30 cm, and buildings crossed by a road centre line are removed (`projecta_geo/clearance.py`). This changes real OSM outlines; it is a designed adjustment. Footprints with hand-made landmark models are not changed.

## Compound walls and gates kit (2026-11-24)
`Tools/blender_scripts/build_compound_walls.py` (with `cw_textures.py`, `cw_geom.py`, `cw_pieces.py`, `cw_preview.py`) builds 32 wall, pillar, gate and extra pieces into `Game/Art/CompoundWalls/`. Geometry and **all kit textures are procedural**: generated by our numpy code from fixed seeds, with no downloaded images. They are our own work. The pieces are **designed**, generic Chennai types: no real wall, house or brand is copied. The kolam is a generated sikku-style dot-grid pattern, and the house numbers ("No. 7", "14") are made up. The meter box carries no utility logo.

Text on the name plate and the number plaque is geometry made from Blender's bundled UI font (Inter, SIL Open Font License; converted to mesh, no font file shipped).

The preview renders in `Documentation/Research/compound_walls/` use the Poly Haven CC0 textures `red_laterite_soil_stones` and `asphalt_04` (already listed above) for the ground only; those are not part of the kit.

## Chennai building-parts kit (2026-11-24)
`Tools/blender_scripts/build_building_parts.py` (with the `bp_*.py` modules) builds 40 shopfront, sign, window, balcony, rooftop, wall-service and entrance pieces into `Game/Art/BuildingParts/`. Geometry and **all kit textures are procedural**: generated by our numpy code from fixed seeds, with no downloaded images (plaster, painted steel, rolling shutter, sign and props atlases, palette). They are our own work. The pieces are **designed**, generic Chennai types; no real building, shop or brand is copied. The water tanks, AC units, meters and dishes carry no logo.

Sign text is invented: the English shop names ("Sri Velan Stores", "Anbu Mobiles", "Malar Tailors", "Selvi Tea Stall", "Mani Hardwares", "Arul Medicals", "New Kaveri Traders", "Thambi Electricals") are made-up generic names, and the Tamil-script lines are random syllables with no intended meaning. Glyph shapes are rasterised at build time from fonts bundled with Blender 5.3: **Noto Sans Tamil** and **Inter** (both SIL Open Font License 1.1). Only rasterised pixels go into the texture; no font file is shipped.

The preview renders in `Documentation/Research/building_parts/` use the Poly Haven CC0 textures `asphalt_04`, `concrete_pavement` and `red_laterite_soil_stones` (already listed above) for the ground only; those are not part of the kit.

## Napier-Marina CC0 surface sets and road decals (downloaded 2026-12-09)
Step 3 of the visual upgrade: the main surfaces of the Napier-Marina slice use real photo-scanned PBR sets instead of the baked 4 m Blender swatches,
and the carriageways get decals. Downloaded by `Game/Art/NapierMarina/scripts/cc0_fetch.py` into `Game/Art/NapierMarina/textures/cc0/<asset>/`
(images only, plus `_info.json` with the source metadata; Poly Haven files MD5-checked against the API). Mapping to materials:
`Game/Art/NapierMarina/data/cc0_surfaces.json`. All **CC0 1.0 (public domain)**; no attribution required, credited anyway.

| Asset | Source URL | Authors | Licence | Files | Used for |
|---|---|---|---|---|---|
| `asphalt_02` | https://polyhaven.com/a/asphalt_02 | Rob Tuytel | CC0 | 2k JPG diff, nor_gl, rough | road and Napier bridge asphalt |
| `patterned_concrete_pavers` | https://polyhaven.com/a/patterned_concrete_pavers | Amal Kumar | CC0 | 2k JPG diff, nor_gl, rough | footpath interlocking pavers (roads, bridge) |
| `concrete_pavers_02` | https://polyhaven.com/a/concrete_pavers_02 | Amal Kumar | CC0 | 2k JPG diff, nor_gl, rough | Marina promenade, building ground paving |
| `concrete` | https://polyhaven.com/a/concrete | Rob Tuytel | CC0 | 2k JPG diff, nor_gl, rough | kerbs, edging, bridge concrete, raw concrete, forecourts |
| `park_dirt` | https://polyhaven.com/a/park_dirt | Christopher Melani | CC0 | 2k JPG diff, nor_gl, rough | median soil |
| `dense_sand` | https://polyhaven.com/a/dense_sand | Dimitrios Savva | CC0 | 2k JPG diff, nor_gl, rough | beach sand drifts; world-space detail on the terrain bakes |
| `painted_plaster_wall` | https://polyhaven.com/a/painted_plaster_wall | Amal Kumar | CC0 | 2k JPG diff, nor_gl, rough | building wall plaster (tinted neutral, paint from vertex colour) |
| `cracked_concrete` | https://polyhaven.com/a/cracked_concrete | Dimitrios Savva | CC0 | 1k JPG diff, nor_gl, rough, disp | crack-network decal (mask derived from its displacement) |
| `AsphaltDamage001` | https://ambientcg.com/view?id=AsphaltDamage001 | ambientCG (Lennart Demes) | CC0 | 1K-JPG zip: Color, NormalGL, Roughness, Opacity, ... | patch-repair decal |

Derived decal textures in `textures/cc0/_decals/` (`T_NMD_*`, made by `cc0_fetch.py`): crack (from `cracked_concrete`), patch (from
`AsphaltDamage001`), oil stain and tyre wear (procedural blobs whose edges and grain come from `asphalt_02`). Decal positions:
`data/road_decals.json` (`scripts/road_decals_plan.py`, fixed seed, on the carriageway triangles of `data/06_buildings/surfaces.npz`).

Step 4 grass (2026-12-09): no external asset. The clump meshes (`export/_shared/grass/SM_NM_GrassClump_*.fbx`) and the blade gradient
(`export/_shared/textures/T_NM_GrassBlade.png`) are designed procedurally by `scripts/grass_clump.py`; positions in `data/grass_points.json`
(`scripts/grass_plan.py`, fixed seed, on the designed grass mask `data/01_ground/masks_a.png`, OSM road centrelines for the density falloff).
