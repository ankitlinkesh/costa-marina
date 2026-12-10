# Element 1 (ground) textures

All from Poly Haven (https://polyhaven.com), licence CC0 1.0 (public domain). Downloaded 2026-11-24 via api.polyhaven.com. `_info.json` in each folder is the Poly Haven metadata (authors, real-world size).

| Folder | Asset | URL | Authors | Licence | Files | Used for |
|---|---|---|---|---|---|---|
| `brown_mud_02/` | Brown Mud 02 | https://polyhaven.com/a/brown_mud_02 | Rob Tuytel | CC0 | 2k JPG: diff, nor_gl, rough, disp | river mud, river bed, pond banks |
| `coast_sand_01/` | Coast Sand 01 | https://polyhaven.com/a/coast_sand_01 | Rob Tuytel | CC0 | 2k JPG: diff, nor_gl, rough, disp | dry beach sand variant (trampled, coarse) |
| `damp_beach_sand/` | Damp Beach Sand | https://polyhaven.com/a/damp_beach_sand | Dimitrios Savva | CC0 | 2k JPG: diff, nor_gl, rough, disp | wet sand variant |
| `damp_beach_sand_02/` | Damp Beach Sand 02 | https://polyhaven.com/a/damp_beach_sand_02 | Dimitrios Savva | CC0 | 2k JPG: diff, nor_gl, rough, disp | wet sand / swash / sea bed |
| `dense_sand/` | Dense Sand | https://polyhaven.com/a/dense_sand | Dimitrios Savva | CC0 | 2k JPG: diff, nor_gl, rough, disp | dry beach sand (smooth, wind-swept) |
| `gray_rocks/` | Gray Rocks | https://polyhaven.com/a/gray_rocks | Dimitrios Savva | CC0 | 2k JPG: diff, nor_gl, rough, disp | rubble-mound training walls at the Cooum mouth |
| `japanese_stone_wall/` | Japanese Stone Wall | https://polyhaven.com/a/japanese_stone_wall | Rico Cilliers, Charlotte Baglioni, Dario Barresi | CC0 | 2k JPG: diff, nor_gl, rough, disp | downloaded, tried for the revetment, replaced by rock_wall_08 (not used) |
| `leafy_grass/` | Leafy Grass | https://polyhaven.com/a/leafy_grass | Charlotte Baglioni | CC0 | 2k JPG: diff, nor_gl, rough, disp | lawn / grass |
| `park_dirt/` | Park Dirt | https://polyhaven.com/a/park_dirt | Christopher Melani | CC0 | 2k JPG: diff, nor_gl, rough, disp | dry soil; graded road corridors |
| `rock_wall_08/` | Rock Wall 08 | https://polyhaven.com/a/rock_wall_08 | Amal Kumar | CC0 | 2k JPG: diff, nor_gl, rough, disp | Cooum stone revetment (masonry pitching) |
| `sparse_grass/` | Sparse Grass | https://polyhaven.com/a/sparse_grass | Amal Kumar | CC0 | 2k JPG: diff, nor_gl, rough, disp | lawn variant (dry patches) |
| `hdri/` | Kloofendal 48d Partly Cloudy (Pure Sky) | https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky | Greg Zaal, Jarod Guest | CC0 | 4k HDR | render sky only (sun clamped, replaced by a sun lamp); not for the game |

Generated masks (not textures from outside): `data/01_ground/masks_*.png` are computed by `scripts/01_ground_design.py` from OSM + the designed height field.

# Element 2 (Napier Bridge) textures

All from Poly Haven (https://polyhaven.com), licence CC0 1.0 (public domain). Downloaded 2026-11-25 by
`scripts/02_bridge_textures.py` (2k JPG: diff, nor_gl, rough, disp; `_info.json` = Poly Haven metadata with authors and size).
`concrete_pavement/` was copied from `Data/Source/polyhaven/concrete_pavement` (same Poly Haven asset, CC0; no disp map; `_info.json` re-fetched from the API).
Element 1 folders reused by element 2: `park_dirt/`, `sparse_grass/` (approach median), `hdri/` (render sky only).

| Folder | Asset | URL | Authors | Licence | Real size | Used for |
|---|---|---|---|---|---|---|
| `asphalt_02/` | Asphalt 02 | https://polyhaven.com/a/asphalt_02 | Rob Tuytel | CC0 | 3.0 m | deck/ramp asphalt (contrast reduced, anti-tiled) |
| `painted_concrete/` | Painted Concrete | https://polyhaven.com/a/painted_concrete | Dimitrios Savva, Dario Barresi | CC0 | 2.0 m | paint-chip mask and paint relief (its colour is not used) |
| `painted_concrete_02/` | Painted Concrete 02 | https://polyhaven.com/a/painted_concrete_02 | Rob Tuytel | CC0 | 4.0 m | value variation of the white paint |
| `concrete/` | Concrete | https://polyhaven.com/a/concrete | Rob Tuytel | CC0 | 4.0 m | piers, abutments, soffit; pores in the painted-concrete bump |
| `concrete_wall_008/` | Concrete Wall 008 | https://polyhaven.com/a/concrete_wall_008 | Charlotte Baglioni, Dario Barresi | CC0 | 2.71 m | raw concrete base colour, footpath mix |
| `rust_coarse_01/` | Rust Coarse 01 | https://polyhaven.com/a/rust_coarse_01 | Dimitrios Savva, Rico Cilliers | CC0 | 2.2 m | rust on joints, gratings, spouts, poles |
| `rusty_painted_metal/` | Rusty Painted Metal | https://polyhaven.com/a/rusty_painted_metal | Amal Kumar | CC0 | 2.2 m | downloaded for the poles, not used in the final materials |
| `concrete_pavement/` | Concrete Pavement | https://polyhaven.com/a/concrete_pavement | Charlotte Baglioni | CC0 | 1.8 m (used at 5.4 m) | footpath cover slabs |

All weathering masks (rain streaks, grime, edge wear, tide/algae bands, efflorescence, rust runs, wheel paths, kerb dust) are
procedural in the Blender materials of `scripts/02_bridge_build.py`; no photo is used as a texture.

# Element 3 (roads) textures

From Poly Haven (https://polyhaven.com), licence CC0 1.0. Downloaded 2026-11-25 by `scripts/03_roads_textures.py` (2k JPG: diff,
nor_gl, rough, disp; `_info.json` = Poly Haven metadata). Element 1/2 folders reused: `asphalt_02` (asphalt base, same world
mapping as the bridge so the seams are invisible), `concrete_wall_008`, `concrete`, `painted_concrete` (kerb / parapet paint
chips), `rust_coarse_01` (gratings, covers), `park_dirt` + `sparse_grass` (medians, islands), `hdri/` (render sky only).

| Folder | Asset | URL | Authors | Licence | Real size | Used for |
|---|---|---|---|---|---|---|
| `square_concrete_pavers/` | Square Concrete Pavers | https://polyhaven.com/a/square_concrete_pavers | Amal Kumar | CC0 | 1.8 m (6 x 6 tiles of 0.3 m) | footpath cement tiles (desaturated, per-tile variation) |
| `granite_tile_04/` | Granite Tile 04 | https://polyhaven.com/a/granite_tile_04 | Amal Kumar | CC0 | 2.0 m (0.4 m slabs) | Marina promenade slabs, granite kerbs |

All weathering (wheel paths, oil, patches, trench reinstatements, cracks, sand drifts, kerb paint chips / splash / scuffs,
tile stains) is procedural in the materials of `scripts/03_roads_build.py`; no photo is used as a texture.

# Element 4 (beach and sea, all water) textures

New (Poly Haven, CC0 1.0, downloaded 2026-11-26 by `scripts/04_beach_sea_textures.py`, 2k JPG diff / nor_gl / rough /
disp + `_info.json`):

| Folder | Asset | URL | Authors | Licence | Real size | Used for |
|---|---|---|---|---|---|---|
| `bark_willow_02/` | Bark Willow 02 | https://polyhaven.com/a/bark_willow_02 | Charlotte Baglioni | CC0 | 2.15 m | driftwood / sticks on the wrack line and in the Cooum (bleached, desaturated) |
| `weathered_planks/` | Weathered Planks | https://polyhaven.com/a/weathered_planks | Dimitrios Savva, Dario Barresi | CC0 | 2.0 m | kattumaram logs, boat thwarts (sun-bleached grey grain) |

Element 4 also reuses these CC0 Poly Haven folders (see the tables above): `dense_sand/` (dry beach sand,
sand drift wedge, sand spill on the promenade, tyre-track decals), `damp_beach_sand/` (dry-sand colour variant),
`damp_beach_sand_02/` (damp / wet sand, swash zone), `granite_tile_04/` (promenade steps and cheek walls), `hdri/` (render
sky only). Element-1 layers (all its folders) still shade the non-sand ground through the linked `NG_GroundLayers` group.

Generated by `scripts/04_beach_sea_prep.py` (procedural, no photos, no third-party data), in `data/04_beach_sea/tex/`:
`foam.png` (tileable foam lace, 8 m), `footprints.png` (tileable footprint height layers, 6 m), `ripples.png` (tileable
wind-ripple height, 3 m), `tread.png` (ATV / tractor tread patterns). Shore-distance fields and masks (`sea_sdf.png`,
`shore_d1.png`, `beach_masks.png`, `bank_masks.png`, `sea_surface_mask.png`) are computed from the element-1 data.

# Element 6 (ordinary buildings) textures and models

New textures (Poly Haven, CC0 1.0, downloaded 2026-11-27 by `scripts/06_assets_fetch.py`, 2k JPG diff / nor_gl / rough / disp + `_info.json`):

| Folder | Asset | URL | Authors | Licence | Real size | Used for |
|---|---|---|---|---|---|---|
| `painted_plaster_wall/` | Painted Plaster Wall | https://polyhaven.com/a/painted_plaster_wall | Amal Kumar | CC0 | 2.0 m | see design.md |
| `peeling_painted_wall/` | Peeling Painted Wall | https://polyhaven.com/a/peeling_painted_wall | Dimitrios Savva | CC0 | 1.8 m | see design.md |
| `blue_plaster_weathered/` | Blue Plaster Weathered | https://polyhaven.com/a/blue_plaster_weathered | Amal Kumar | CC0 | 2.0 m | see design.md |
| `plaster_grey_04/` | Plaster Grey 04 | https://polyhaven.com/a/plaster_grey_04 | Rob Tuytel | CC0 | 1.5 m | see design.md |
| `painted_metal_shutter/` | Painted Metal Shutter | https://polyhaven.com/a/painted_metal_shutter | Dario Barresi, Rico Cilliers, Charlotte Baglioni | CC0 | 2.0 m | see design.md |
| `rusted_shutter/` | Rusted Shutter | https://polyhaven.com/a/rusted_shutter | Dimitrios Savva | CC0 | 1.8 m | see design.md |
| `large_red_bricks/` | Large Red Bricks | https://polyhaven.com/a/large_red_bricks | Rob Tuytel | CC0 | 2.0 m | see design.md |
| `rusty_corrugated_iron/` | Rusty Corrugated Iron | https://polyhaven.com/a/rusty_corrugated_iron | Charlotte Baglioni | CC0 | 2.0 m | see design.md |
| `beige_wall_001/` | Beige Wall 001 | https://polyhaven.com/a/beige_wall_001 | Dimitrios Savva, Rico Cilliers | CC0 | 3.0 m | see design.md |
| `red_plaster_weathered/` | Red Plaster Weathered | https://polyhaven.com/a/red_plaster_weathered | Amal Kumar | CC0 | 2.0 m | see design.md |
| `concrete_floor_worn_001/` | Concrete Floor Worn 001 | https://polyhaven.com/a/concrete_floor_worn_001 | Dimitrios Savva, Rico Cilliers | CC0 | 3.0 m | see design.md |
| `rough_plaster_broken/` | Rough Plaster Broken | https://polyhaven.com/a/rough_plaster_broken | Rob Tuytel | CC0 | 1.5 m | see design.md |

Ready-made models used by element 6 (Poly Haven, CC0 1.0, Poly Haven's own .blend + 2k textures in `assets/polyhaven/<asset>/`):

| Folder | Asset | URL | Authors | Licence | Tris | Textures | Used for |
|---|---|---|---|---|---|---|---|
| `assets/polyhaven/exterior_aircon_unit/` | Exterior Aircon Unit | https://polyhaven.com/a/exterior_aircon_unit | Monsta3D | CC0 | 18986 | 2k | AC outdoor units on facades (two looks: clean, rusted) |

Element 6 also uses the diffuse map of the Poly Haven model `cardboard_box_01` (CC0, `assets/polyhaven/cardboard_box_01/`) as printed-packaging detail on shop goods, and reuses: `concrete_floor_worn_001` (forecourts, terraces, paving), `park_dirt` (beaten earth in the paving), `granite_tile_04` (shop steps, colonial plinths), `weathered_planks` (doors, louvres). Shop signboards are generated (`scripts/06_buildings_signs.py`, invented names, headless Edge) - no third-party artwork. All weathering is procedural.

# Element 7 (dressing) models

Poly Haven (CC0 1.0, `assets/polyhaven/<asset>/`, fetched by `scripts/06_assets_fetch.py 7`). Assets downloaded but not used in the final scene are marked.

| Folder | Asset | URL | Authors | Licence | Tris | Textures | Used for |
|---|---|---|---|---|---|---|---|
| `assets/polyhaven/bananas/` | Bananas | https://polyhaven.com/a/bananas | Alexander Shulha | CC0 | 46868 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/barrel_01/` | Barrel_01 | https://polyhaven.com/a/barrel_01 | Jorge Camacho | CC0 | 2682 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/barrel_03/` | Barrel 03 | https://polyhaven.com/a/barrel_03 | Serhii Khromov | CC0 | 1473 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/cardboard_box_01/` | Cardboard Box 01 | https://polyhaven.com/a/cardboard_box_01 | Rahul Chaudhary | CC0 | 16952 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/cement_bag/` | Cement Bag | https://polyhaven.com/a/cement_bag | PierreB3D | CC0 | 844 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/concrete_road_barrier/` | Concrete Road Barrier | https://polyhaven.com/a/concrete_road_barrier | Amal Kumar | CC0 | 80776 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/grass_bermuda_01/` | Grass Bermuda 01 | https://polyhaven.com/a/grass_bermuda_01 | Rico Cilliers | CC0 | 223596 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/island_tree_02/` | Island Tree 02 | https://polyhaven.com/a/island_tree_02 | Rob Tuytel, Rico Cilliers | CC0 | 1762064 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/jacaranda_tree/` | Jacaranda Tree | https://polyhaven.com/a/jacaranda_tree | Rob Tuytel, Rico Cilliers | CC0 | 312356 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/large_iron_gate/` | Large Iron Gate | https://polyhaven.com/a/large_iron_gate | Josh Dean | CC0 | 38140 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/metal_trash_can/` | Metal Trash Can | https://polyhaven.com/a/metal_trash_can | GurJas Studios | CC0 | 13960 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/modular_electric_cables/` | Modular Electric Cables | https://polyhaven.com/a/modular_electric_cables | Kuutti Siitonen | CC0 | 42078 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/modular_electricity_poles/` | Modular Electricity Poles | https://polyhaven.com/a/modular_electricity_poles | James Ray Cock | CC0 | 200610 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/modular_metal_gutter/` | Modular Metal Gutter | https://polyhaven.com/a/modular_metal_gutter | Maxim Domnin | CC0 | 16490 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/nettle_plant/` | Nettle Plant | https://polyhaven.com/a/nettle_plant | Rob Tuytel, Rico Cilliers | CC0 | 46195 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/pachira_aquatica_01/` | Pachira Aquatica 01 | https://polyhaven.com/a/pachira_aquatica_01 | Rob Tuytel, Rico Cilliers | CC0 | 76914 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/painted_wooden_bench/` | Painted Wooden Bench | https://polyhaven.com/a/painted_wooden_bench | Kirill Sannikov | CC0 | 630 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/planter_pot_clay/` | Planter Pot Clay | https://polyhaven.com/a/planter_pot_clay | Amal Kumar | CC0 | 3080 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/plastic_crate_01/` | Plastic Crate 01 | https://polyhaven.com/a/plastic_crate_01 | PierreB3D | CC0 | 18320 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/plastic_crate_02/` | Plastic Crate 02 | https://polyhaven.com/a/plastic_crate_02 | Fabi_G | CC0 | 5840 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/plastic_crate_03/` | Plastic Crate 03 | https://polyhaven.com/a/plastic_crate_03 | Pacific Penguin | CC0 | 21740 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/plastic_monobloc_chair_01/` | Plastic Monobloc Chair 01 | https://polyhaven.com/a/plastic_monobloc_chair_01 | Kuutti Siitonen | CC0 | 3356 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/potted_plant_01/` | Potted Plant 01 | https://polyhaven.com/a/potted_plant_01 | Rico Cilliers | CC0 | 96030 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/potted_plant_02/` | Potted Plant 02 | https://polyhaven.com/a/potted_plant_02 | Rico Cilliers | CC0 | 69806 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/shrub_01/` | Shrub 01 | https://polyhaven.com/a/shrub_01 | Rico Cilliers | CC0 | 282224 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/shrub_02/` | Shrub 02 | https://polyhaven.com/a/shrub_02 | Rico Cilliers | CC0 | 52317 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/shrub_03/` | Shrub 03 | https://polyhaven.com/a/shrub_03 | Rico Cilliers | CC0 | 16955 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/shrub_04/` | Shrub 04 | https://polyhaven.com/a/shrub_04 | Rico Cilliers | CC0 | 47813 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/street_lamp_01/` | Street Lamp 01 | https://polyhaven.com/a/street_lamp_01 | Josh Dean | CC0 | 30610 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/trashbag/` | Trashbag | https://polyhaven.com/a/trashbag | Benny Weimer | CC0 | 4482 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/tree_small_02/` | Tree Small 02 | https://polyhaven.com/a/tree_small_02 | Rico Cilliers | CC0 | 4652585 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/utility_box_01/` | Utility Box 01 | https://polyhaven.com/a/utility_box_01 | James Ray Cock | CC0 | 4404 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/utility_box_02/` | Utility Box 02 | https://polyhaven.com/a/utility_box_02 | James Ray Cock | CC0 | 6268 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/weed_plant_02/` | Weed Plant 02 | https://polyhaven.com/a/weed_plant_02 | Rob Tuytel, Rico Cilliers | CC0 | 17062 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/wooden_crate_01/` | Wooden Crate 01 | https://polyhaven.com/a/wooden_crate_01 | James Ray Cock | CC0 | 6576 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/wooden_crate_02/` | Wooden Crate 02 | https://polyhaven.com/a/wooden_crate_02 | James Ray Cock, Jurita Burger | CC0 | 5176 | 2k | see data/07_dressing/design.md |
| `assets/polyhaven/wooden_stool_01/` | Wooden Stool 01 | https://polyhaven.com/a/wooden_stool_01 | Kuutti Siitonen | CC0 | 10946 | 2k | see data/07_dressing/design.md |

BlendKit (free; licences as listed; downloaded headless through the BlendKit add-on's own mechanism by `scripts/07_blendkit_fetch.py` into `blendkit/models/`; metadata in `data/07_dressing/blendkit_assets.json`):

| Asset | Author | Licence | URL | Ids | Faces | Max texture |
|---|---|---|---|---|---|---|
| Palm Tree Medium Dense | Amanpreet Bajwa | cc_zero | https://www.blendkit.com/asset-gallery-detail/a0afd1bf-1b58-4123-b197-b5f90d239097/ | base f9c65ca8-8ad7-4b2b-80c1-b3634862da1d / asset a0afd1bf-1b58-4123-b197-b5f90d239097 | 15851 | 2048 |
| Bent Coconut Palm Tree | Haseeb Ahmed | royalty_free | https://www.blendkit.com/asset-gallery-detail/29ae795b-7dd3-41f2-9bc8-49f67234e805/ | base 4a6c48f7-bad1-4093-ac8a-1d3e6c4abf7e / asset 29ae795b-7dd3-41f2-9bc8-49f67234e805 | 4390 | 2048 |
| Scooter | Russo 3D | royalty_free | https://www.blendkit.com/asset-gallery-detail/75b5cfa5-b8af-49da-a973-12697bfe74ba/ | base 79f39744-16e0-4957-9f7f-247f15089c67 / asset 75b5cfa5-b8af-49da-a973-12697bfe74ba | 12080 | 2048 |
| Vintage Bicycle | Theo Müller | royalty_free | https://www.blendkit.com/asset-gallery-detail/ad1542d4-2e1d-4876-8443-e2e98965f60a/ | base 32783d96-735c-4365-9bf4-818b9fc39727 / asset ad1542d4-2e1d-4876-8443-e2e98965f60a | 137203 | 2881 |
| Bus Shelter | vova12zx  | royalty_free | https://www.blendkit.com/asset-gallery-detail/2d861f27-13fa-4450-b8b0-cf7545551c58/ | base 7f8a772f-7aed-4004-85e4-5400956eedef / asset 2d861f27-13fa-4450-b8b0-cf7545551c58 | None | None |
| Concrete Bollard (Photoscanned) | Nik Kottmann | cc_zero | https://www.blendkit.com/asset-gallery-detail/b440263b-1969-4cec-8da4-e15e1bd76e98/ | base 5cae4453-b316-4675-a498-cea9bc33fc2d / asset b440263b-1969-4cec-8da4-e15e1bd76e98 | 8312 | None |
| Concrete Bench | Flareworks Studio | royalty_free | https://www.blendkit.com/asset-gallery-detail/e7820ce4-6d35-4cbd-9723-48b5204429eb/ | base ea8e7a27-6b9f-47eb-9be1-8ed2b5bdb4d2 / asset e7820ce4-6d35-4cbd-9723-48b5204429eb | 602 | 2048 |
| Forest Tree | Bipro Fx | royalty_free | https://www.blendkit.com/asset-gallery-detail/61c8dbea-66e4-4d3c-bddc-e0593f4b3266/ | base 1734b815-4aa9-4341-9496-aa60a60f6bfb / asset 61c8dbea-66e4-4d3c-bddc-e0593f4b3266 | 98116 | 1024 |
| Tree | Toby Noby | royalty_free | https://www.blendkit.com/asset-gallery-detail/001e3ecc-e418-4db1-984b-6ed92c88a741/ | base 30c622b5-b9a8-473f-8fd1-6f616ce517de / asset 001e3ecc-e418-4db1-984b-6ed92c88a741 | 581293 | 2048 |

Designed in `scripts/07_dressing_build.py` (no third-party data): Chennai road lamps (single / median double arm, LED heads), PSC distribution poles + cables, road-name posts (boards from `scripts/07_dressing_signs.py`: real public road names, generated), brick tree guards, wheelie bins, push cart, bus-stop poster (invented shop).

# Element 8 (vehicles) models

Free BlendKit models, downloaded headless through the BlendKit add-on's own downloader by `scripts/08_blendkit_fetch.py`
into `blendkit/models/` (public metadata in `data/08_vehicles/blendkit_assets.json`); adapted by
`scripts/08_vehicles_build.py` into `blend/08_vehicles.blend` (badges / liveries removed, invented Tamil Nadu plates, paint
replaced); their textures unpacked into `assets/vehicles/<key>/`. Poly Haven model via `scripts/08_polyhaven_fetch.py`.
"Brand likeness" = recognisable real car: needs review before release (see `data/08_vehicles/design.md`).

| Library key | Asset | Author | Licence | URL | Ids (base / asset) | Used | Brand likeness |
|---|---|---|---|---|---|---|---|
| nexon | Tata Nexon | Nicky Reigns | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/9cb4ab76-c25c-44d1-be88-ad8f3cd56c20/ | 266af5fb-dbd5-40e7-94c6-f780c6158231 / 9cb4ab76-c25c-44d1-be88-ad8f3cd56c20 | yes | Tata Nexon |
| veloster | Hyundai veloster sport car | AmJViZ | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/1191ea28-f659-4766-aa80-0b454d8dc382/ | 1dcca4af-6e33-4225-8103-aee2ddf21cb1 / 1191ea28-f659-4766-aa80-0b454d8dc382 | yes | Hyundai Veloster |
| camry | NYPD Toyota Camry | Suzanne studio | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/ada83a4f-e0dd-4442-a35e-fc813c5a2feb/ | 113a1553-9cbc-4d8a-a90c-3555a5da0e73 / ada83a4f-e0dd-4442-a35e-fc813c5a2feb | yes (police livery + lightbar removed) | Toyota Camry |
| taxi_escape | Taxi | Suzanne studio | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/df0873dc-915c-4558-b222-11ee02f3ae3a/ | 222f3511-34c3-4dee-bf5d-298cc0091434 / df0873dc-915c-4558-b222-11ee02f3ae3a | yes (NYC taxi livery, topper, ads removed) | Ford Escape |
| landcruiser | Toyota Land Cruiser 200 | Kentik khudosovtsev | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/d0acb569-d94c-480e-bf53-e254fa786d2b/ | d3613434-6921-4062-b469-441363eba17d / d0acb569-d94c-480e-bf53-e254fa786d2b | yes | Toyota Land Cruiser |
| volvo_s90 | Volvo S90 | Adam Wiese | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/088b3f09-9fd8-46a6-8cb3-de0828248e9e/ | b501e06a-f9fa-47b3-a164-de6300c64ac9 / 088b3f09-9fd8-46a6-8cb3-de0828248e9e | yes | Volvo S90 |
| sedan_generic | Generic Sport Sedan 2022 PL | Pierre-Louis Baril | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/174f4548-4b18-43b3-adf3-367cd146d913/ | d3d94329-838b-46c3-9cc1-1e07c4c7b705 / 174f4548-4b18-43b3-adf3-367cd146d913 | yes | no (generic design) |
| q3 | 2020 Audi Q3 Sportback | cgi Moon | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/84e85e41-a719-4830-93fc-00e5e8d0262d/ | b6b859bd-dc4b-4700-990e-0a95115cffca / 84e85e41-a719-4830-93fc-00e5e8d0262d | yes | Audi Q3 Sportback |
| pickup | Jotun Midsize Pickup Truck PL | Pierre-Louis Baril | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/0d40b8ff-5c74-4b1f-9723-2d680b8d0341/ | 29d62e78-8db8-4d19-bb24-074fae2879c7 / 0d40b8ff-5c74-4b1f-9723-2d680b8d0341 | yes (JOTUN lettering removed) | no (author's concept) |
| jeep | Military Jeep | Adeel afzal | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/ed105ef9-1225-4f24-bd71-9947197e2a8d/ | 64f4b558-8ee7-4084-88e8-daeef765774e / ed105ef9-1225-4f24-bd71-9947197e2a8d | yes (gun, mount, belts removed) | Willys MB shape (generic) |
| hatch_old | Renault 5 | diaverx miky | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/47828c79-8a32-4a65-871a-d982e1c427fd/ | c92c4d1a-02b6-49c2-85f2-00c43497e6fa / 47828c79-8a32-4a65-871a-d982e1c427fd | yes | Renault 5 |
| moto_gd110 | Suzuki GD 110 (photoscan) | REAL SCANS | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/6b631bd7-459d-466e-afc2-537607af2917/ | 138473a4-c09a-437f-969f-2a0d471e5334 / 6b631bd7-459d-466e-afc2-537607af2917 | yes | Suzuki GD 110 (tank lettering in the scan texture) |
| moto_classic | Motor Bike | Adeel afzal | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/e1bddb9f-78d4-4c3e-b427-3c04ba47dcf2/ | b2ae0375-fa27-4a27-a87a-a41b068404e0 / e1bddb9f-78d4-4c3e-b427-3c04ba47dcf2 | yes | no |
| scooter_vespa | Piaggio VESPA 125 GTR (1974) scooter | Mesk911 | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/73ac8bf6-c4bf-4314-acd5-dc448b769c79/ | 0281b953-76d9-4b75-a239-957492987f29 / 73ac8bf6-c4bf-4314-acd5-dc448b769c79 | yes (Piaggio logo removed) | Vespa shape |
| covered_car | Covered Car | (Poly Haven) | CC0 | https://polyhaven.com/a/covered_car | polyhaven covered_car (4k) | yes | no |
| - | Suzuki Alto - Realistic 3D Car Model | Adeel afzal | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/9a08c3db-52c3-4ff5-93ff-2b0c6a08b567/ | 81a4efb3-80cc-429b-8d7d-12433d235ccd / 9a08c3db-... | downloaded, REJECTED (amateur, blobby) | - |
| - | Bike | Adeel afzal | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/f75ace18-fa31-430b-b0d7-55903b3e8f91/ | da5df680-9847-4ab4-b13a-d6a14f467cac / f75ace18-... | downloaded, not used (near-duplicate of Motor Bike) | - |
| - | Neoplan Skyliner bus | Hamid Bairouk | BlendKit Royalty Free | https://www.blendkit.com/asset-gallery-detail/a45fd4c9-909e-4aa8-a7f2-6e51f94eaa32/ | a30c8001-3e0b-4410-8056-245943ac4df6 / a45fd4c9-... | downloaded, REJECTED (low detail, European double-deck coach) | - |

Generated (no third-party data): invented Tamil Nadu number plates `assets/vehicles/_plates/` (`scripts/08_plates.py`,
Windows Arial Bold), the clear-coat paint with dust / grime, trim plastic and alloy materials (procedural).
