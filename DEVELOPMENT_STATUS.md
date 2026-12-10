# Development status

Last updated 2026-11-12.

## Direction change (2026-11-10): real skeleton, designed look
The world is no longer a faithful copy of Chennai. **Real** (exact OSM position and extent): coastline, rivers/lakes/marsh, rail and metro, the airport, national/state highways, and every famous place (see `India_Master/GeographicDatabase/keep_real.json`; matched landmarks with OSM ids are written to `Data/Generated/unreal/<world>/zones/zones.json`). **Designed** (free to be reshaped for beauty and variety, and always labelled as designed, never presented as real): everything outside those zones, including residential/commercial blocks, minor streets and open land. Tier 2 features (campuses, bus termini, larger temples) keep their real position but may be restyled. Stage: `pa.ps1 zones` (raster `keep_real.png`: 0 designed, 1 tier 2, 2 tier 1). On the prototype world about 27 % of the land is tier 1, 3 % tier 2 and 69 % designed. The airport has no footprint polygon in the extract, so its zone is an approximate disc. Designed-area work so far: flowering trees, avenues, refined house colour themes, tiled gable roofs, parapets and water tanks, stucco facades with framed windows. Street furniture so far: lamp posts and festival bunting. Terrain and scenery so far: rolling relief, rice paddies, rock outcrops. Landmarks: 22 hand-modelled landmarks (Blender; designed models on their real OSM footprints). Mahabalipuram: Shore Temple, five Rathas, Old Lighthouse temple, Mahabalipuram Lighthouse, Krishna's Butterball, Rayala Gopuram, Sthalasayana Perumal Temple (walled complex with gopurams). Chennai temples: Marundeeswarar, Parthasarathy, Vedhapureeswarar. Fort St. George and colonial Chennai: Fort St. George Museum, St. George's Gate, Madras High Court Museum, Ripon Building, Chepauk Palace (two blocks), San Thome Basilica, St. George's Cathedral. Rebuild with: tile, import, then `landmarks.ps1` (the script removes earlier `Landmark_*` actors, so it can be rerun). Not done: the Chennai Lighthouse (no building footprint in the data), Kapaleeshwarar (Mylapore) and Fort St. George's walls (not in the building data as footprints), Government Museum (its footprint is an L-shaped complex, 38 % of its bounding box, so a box model would be wrong), Marina Beach approach, Krishna Mandapam. The gopuram, colonial and church models are stylised (blocky tiers, flat colonial roofs, no sculpture); the Ripon Building roof in particular is a plain slab. Next: boundary walls and gates, signs and bus stops, better tree canopies, window and shutter depth. Known: the sea edge of the terrain shows a stair-stepped cut at the map boundary in far views.

## World pass (2026-11-12): buildings, trees, roads, rail, land
- **Buildings** no longer sink into slopes (floor at the highest ground under the footprint, walls down to the lowest; 6 m plinth cap). Hip/gable roofs with soffits, sunshades, awnings, balconies, AC units; interior-mapped windows.
- **Trees:** 20 Blender-modelled species (designed shapes) replace the old procedural set in placement.
- **Roads** ×1.45 wider (game scale). **Bridges/flyovers** have smooth decks over whole chains, with slabs, parapets and piers.
- **Rail:** track, viaducts, overhead masts and wire; platforms at real main-line stations, halls at elevated metro stations, static EMU/express/metro trains (64 main-line and 38 metro stations placed in the v2 run, with a count that also included a few outside the world; now limited to the world).
- **Land:** greener classes, mostly young green paddies, designed hills up to ~40 m (never below 3 m since the v3 fix), sun at 17 degrees, matte green lake margins.
- **Not done / known:** trains and traffic do not move; underground metro stations get nothing; no people; no road signs or text; road junctions are overlapping ribbons, not modelled intersections; still far from FH6 level. Playable car and character, and PC packaging, are not built.

## Plan toward FH6-level quality (proposed 2026-11-12, not started)
Ordered so each phase improves the game on its own; full parity with a studio title is not realistic solo.
1. **Drivable:** Chaos vehicle with chase/cockpit cameras, road and surface collision, handling tune. Done when Chennai → Mahabalipuram is drivable at 60 fps. *Started 2026-11-13:* car, cameras, input, HUD and a self-driving test are in; road/off-road grip added 2026-11-13; still to do: separate sand/dirt/grass grip (needs land cover at runtime), handling feel pass, a full-route drive and a frame-time check (the scanned Nanite trees have not been profiled).
2. **Roads at road level:** modelled junctions, kerbs, medians, markings, footpaths, signals, signs, barriers, surface wear.
3. **Lighting and weather:** time-of-day with night lighting, monsoon rain and wet roads, a real ocean, grading.
4. **World density:** World Partition HLODs, Nanite, scanned CC0 materials, hand-detailed hero districts (Marina, Mylapore, ECR, Mahabalipuram), remaining landmarks, clutter and signage.
5. **Life:** traffic on lane graphs, running trains, pedestrians in hero districts, animals and boats.
6. **Cars and audio:** 5-10 designed cars (no real brands), interiors, damage; engine, tyre and ambient audio.
7. **Game:** events (races, speed traps, drift zones), map/GPS, HUD, menus, photo mode, saves, packaged PC build.

## Sprint 1 (14 days): Chennai → Mahabalipuram foundation

| Day | Task | Status | Evidence |
|---|---|---|---|
| 1 | Inspect hardware and software, set up repo, document architecture | **Done** | `Documentation/ENVIRONMENT_REPORT.md`, `TECHNICAL_ARCHITECTURE.md`; git on `main` |
| 2 | Create UE project, enable plugins, source control | **Done** | UE 5.8.4; `Game/ProjectA.uproject` compiles and opens headless; `ProjectA.Geo.*` tests pass (3/3). Git + LFS rules; no remote yet |
| 3 | Coordinate conventions, India master metadata, conversion tests | **Done** | `crs.py`, `tiles.py`, `india_master.json`; 9 CRS tests, round trip < 1 nm |
| 4 | Chennai OSM extract, provenance, licensing | **Done** | Geofabrik snapshot 2026-11-01, MD5 + SHA-256 recorded |
| 5 | Python geographic processor: roads and buildings | **Done** | 254,840 road segments, 382,111 buildings, 10 layers |
| 6 | Terrain elevation, alignment check | **Done** | Copernicus GLO-30 → 21 seamless 1009 px heightmaps; coastline matches DEM sea edge (preview) |
| 7 | Road meshes into Unreal | **Done** | `-run=ProjectAImportWorld` (`Game/Scripts/import.ps1`): ~272k road pieces as 1 km chunk meshes with collision; lane markings in `M_Road` |
| 8 | Building geometry, materials, collision | **Done** | 382k extruded buildings (Nanite, collision), procedural facade material `M_Building` |
| 9 | Playable vehicle | **Done** (car; no character yet) | `AProjectACar` (Chaos), `Game/Scripts/setup_car.ps1`, `drive.ps1 -Auto 25`: 0-100 km/h in ~4.8 s, all four wheels on the road, stable to ~250 km/h |
| 10 | Third-person character, enter/exit vehicle | Blocked on UE | |
| 11 | World Partition streaming test | Blocked on UE | |
| 12 | Environment materials and lighting | **In progress** | Land-cover terrain material (13 classes from OSM + DEM), procedural road/building/sea materials, sky atmosphere, clouds, fog, grade; procedural vegetation (see below); photo textures (Poly Haven CC0) on terrain and roads; buildings and trees still procedural; inland water has real flat reflective surfaces |
| 13 | Accuracy validation, profiling | Geographic half **done** (QA); profiling blocked on UE | `Documentation/QA/chn_mah_proto.md` |
| 14 | Package PC prototype | Blocked on UE | |

## Acceptance criteria

| Criterion | Status |
|---|---|
| Unreal project opens | **Met**: opens in the full editor on the imported map |
| Geographic coordinate system works | **Met**: tested (C++ and Python, same vectors) |
| Chennai data processed | **Met** |
| Roads in correct geographic locations | **Met** in engine; terrain is cut and filled under drivable roads (`roadbed.py`, 3 m cap) and ribbons sit 8-11 cm above it with a small shoulder |
| Terrain visible | **Met**: 21 tiles as one World Partition landscape; heights match the source within 1.5 cm (`verify.ps1`) |
| Buildings can be generated | **Met** |
| Player can walk / enter car / drive on imported roads | **Drive: met** (car spawns at Marina and drives on the imported roads); walking and entering/exiting not started |
| Packaged for PC | Not started |

## QA (prototype world)
All checks passed:
- **Coordinate round trip:** max error 4e-9 m.
- **Seams:** roads 1,584/1,584, waterways 43/43, railways 95/95, coastline 10/10, terrain 32/32 edges.
- **Road network:** 15,648 km drivable; the largest component holds 98.9 % of nodes.
- **Spawn route:** Marina Beach → Shore Temple Complex is 51.63 km (40.7 km of it on East Coast Road) and respects one-way streets.

## Needs the owner
1. ~~Install Unreal Engine 5.8~~: done 2026-11-03 (5.8.4).
2. **Disk space:** 80 GB free after installing UE. That's enough for this sprint, but not for several regions later.
3. **Git:** first commit made locally on `main`. No remote yet; GitHub with LFS or Perforce still to be chosen.

## Known problems
- The Copernicus DEM is a surface model: dense buildings and trees create bumps. Near drivable roads the terrain is cut/filled onto an estimated ground (`roadbed.py`; raw DSM kept as `*_dem_raw.tif`); away from roads the bumps remain. A −65 m pit near Pallavaram is real source data (old quarries).
- The sea floor is a flat −5 m placeholder, not bathymetry.
- Building heights (97.8 %) and lane counts (95.8 %) are mostly defaults (see the licensing doc).
- 539 small disconnected road fragments (1.1 % of nodes), mostly private compounds and mapping gaps. Not yet reviewed.
- Region planning boxes are rough. Real state and district boundaries are not loaded yet.
- Tile JSON is large (up to ~44 MB per city tile). A binary format may be needed once the importer exists.

## Look and vegetation (2026-11-03)
- `pa.ps1 landcover`: 13-class land-cover raster on the terrain lattice (OSM landcover/water + DEM sea mask; the coastal sand belt is derived and labelled).
- `pa.ps1 vegetation`: ~1.9 M tree and shrub instances. **Where** comes from data (land-cover density; OSM buildings and roads kept clear). **Which species, exact positions, sizes and orientation are procedural** (seeded), not observed: no open dataset maps individual trees here.
- Trees are procedural meshes built in C++ (`ProjectAVegetation.cpp`: two coconut palms, two broadleaf shade trees, casuarina, shrub) with one masked foliage material. Tree trunks have capsule collision (verified by line traces in `verify.ps1`); canopies and shrubs are not solid.
- The DEM is a surface model, so trees in dense forest stand on the canopy-height surface.

- **GPU timeouts (resolved for tests, watch in play):** screenshot runs crashed the GPU (D3D device removed) right after the test camera teleported tens of km. A GPU profile of the city view shows a steady-state frame of only ~10 ms, so the crash was the one-frame rebuild of shadows, Lumen and streaming after a teleport (over the 2 s Windows limit). `verify_world.py` and `tune_env.py` now fly the camera gradually; five-view runs complete with no crash. Real play should avoid long camera jumps (respawn/fast travel needs a fade and staged loading). Streaming pools are in `DefaultEngine.ini` (texture 2000 MB, Nanite 1024 MB).
- **Water islands:** polygon holes (islands in lakes) are not cut out of the water surface.
- **Low land at sea level:** about 46 k terrain posts inland are at or below 0 m in the source DEM itself (marsh, backwaters); the sea plane shows there as water. Designed relief no longer adds to this.

## Next sprint (proposed)
1. ~~Create `Game/ProjectA.uproject` and the `ProjectAGeo` module with conversion tests~~: done.
2. ~~Editor importer: landscape → roads → buildings, all 21 tiles~~: done.
3. Chaos vehicle and third-person character; spawn at `world.json` landmarks.
4. World Partition and HLOD setup; profile on this laptop.
5. First lighting pass toward the golden-hour coastal target.
