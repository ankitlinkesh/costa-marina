# Element 8: vehicles - design decisions

Pipeline (scripts in `scripts/`, Blender = `../../../Tools/blender/blender-5.3.0-windows-x64/blender.exe`):
`08_blendkit_fetch.py` (BlendKit, headless via the add-on, like element 7) + `08_polyhaven_fetch.py` -> `08_plates.py`
(invented TN plates) -> `08_vehicles_build.py` (library `blend/08_vehicles.blend`) -> `08_lookdev.py` (studio stills)
-> `08_master_build.py` (`blend/00_slice_master.blend`) -> `08_render.py` (in-context cameras). Debug aids:
`08_preview.py` (as-downloaded candidate preview), `08_inspect.py`, `08_dump.py`, `08_badgefind.py`. Records:
`08_vehicles_json.py` -> `vehicles.json`. The Khronos "Car Concept" used by `Tools/blender_scripts/vehicle/prep_car.py` is
NOT used (the user rejected it).

## Search
- BlendKit public API: every free model in the `vehicle` category (739) plus ~80 keyword queries (car, hatchback, sedan,
  SUV, taxi, bus, truck, lorry, tempo, pickup, scooter, motorcycle, auto rickshaw, Indian makes...). Licences kept:
  Royalty Free / CC0 only. Candidates rendered as downloaded (`08_preview.py`) before acceptance.
- Poly Haven: only one usable vehicle model (Covered Car, CC0). ambientCG: no vehicle models.
- Sketchfab: searched with the public API only (downloads need the user's login) -> `wishlist.md`.
- No free photoreal auto-rickshaw, MTC-type bus, lorry or tempo exists on BlendKit / Poly Haven (the free BlendKit trucks
  and buses are low-poly game-jam meshes or bare chassis). They are the top of the wishlist.

## Library (`blend/08_vehicles.blend`, one collection `VH_<key>` per vehicle under `VEHICLES`)
| key | role in Chennai traffic | source / licence | size L x W x H (m) | tris | max tex | wheels separate | brand likeness |
|---|---|---|---|---|---|---|---|
| nexon | compact SUV (most common class with hatchbacks) | BlendKit RF, Nicky Reigns | 4.00 x 1.99 x 1.63 | 3.05M | 4k | yes (4 + 4 brakes) | Tata Nexon: needs review before release |
| veloster | hatchback | BlendKit RF, AmJViZ | 4.22 x 1.98 x 1.39 | 0.32M | 2k | no (merged) | Hyundai Veloster: needs review |
| camry | sedan | BlendKit RF, Suzanne studio (NYPD livery removed) | 4.85 x 2.07 x 1.50 | 1.12M | 1k | yes | Toyota Camry: needs review |
| taxi_escape | call-taxi (white, yellow plates) | BlendKit RF, Suzanne studio (NYC livery / topper removed) | 4.44 x 2.07 x 1.75 | 0.25M | 4k | yes | Ford Escape: needs review |
| landcruiser | large SUV | BlendKit RF, Kentik khudosovtsev | 4.95 x 2.27 x 1.86 | 1.34M | 2k | yes | Toyota Land Cruiser: needs review |
| volvo_s90 | premium sedan (rare) | BlendKit RF, Adam Wiese | 4.96 x 2.00 x 1.42 | 1.55M | 4k | yes | Volvo S90: needs review |
| sedan_generic | sedan | BlendKit RF, Pierre-Louis Baril | 4.75 x 2.06 x 1.48 | 2.84M | 4k (8k source, downscaled) | yes | none (generic design) |
| q3 | crossover SUV | BlendKit RF, cgi Moon | 4.50 x 2.07 x 1.57 | 0.54M | 2k | partly | Audi Q3: needs review |
| pickup | small goods carrier (yellow plates) | BlendKit RF, Pierre-Louis Baril | 5.30 x 2.23 x 1.85 | 2.82M | 4k | yes | none (author's concept; lettering removed) |
| jeep | old open jeep (Mahindra-type) | BlendKit RF, Adeel afzal (gun / mount removed) | 3.85 x 1.95 x 2.01 | 0.98M | 4k | yes | Willys MB shape |
| hatch_old | old small hatchback (rare) | BlendKit RF, diaverx miky | 3.52 x 1.67 x 1.73 | 1.58M | 2k | yes | Renault 5: needs review |
| covered_car | parked car under a dust cover | Poly Haven CC0 | 4.38 x 1.79 x 1.41 | 13k | 4k | no | none |
| moto_gd110 | commuter motorcycle (photoscan) | BlendKit RF, REAL SCANS | 1.98 x 0.71 x 1.14 | 27k | 4k | no (one scan mesh) | Suzuki GD 110 (tank lettering in the scan texture): needs review |
| moto_classic | commuter motorcycle | BlendKit RF, Adeel afzal | 2.00 x 0.85 x 1.08 | 0.70M | 4k | partly | none |
| scooter_vespa | scooter (Bajaj Chetak / Vespa type) | BlendKit RF, Mesk911 | 1.77 x 0.82 x 1.07 | 0.93M | 2k | yes | Vespa shape (logo removed): needs review |
Exact numbers: `library_report.json`, `vehicles.json`. Every model with a real-brand likeness is marked
"real-brand likeness: needs review before release" in `vehicles.json`.

Adaptation (`08_vehicles_build.py`, per-vehicle table `CFG`):
- only objects that render in the source scene; rigs, empties, lights, cameras, studio props dropped; parents baked; all
  modifiers baked (subdivision capped at 1 level); all transforms applied. Metres, origin at ground centre (plan bbox centre,
  lowest tyre point z = 0), front = +X. Scaled to the real model's length (`scale_applied` in the report). Objects are
  named `<key>:<source name>`.
- brand removal: logo objects / faces deleted (by object name, material or position box); police lightbar, taxi topper and
  ads, NYPD / NYC liveries (body texture replaced by our paint), JOTUN lettering, military gun / mount / ammo belts.
  Remaining: grille shapes and light signatures still read as the real car (that is the likeness to review).
- plates: source plates deleted and replaced by invented Tamil Nadu plates ("TN 09 MN 2070" style, Chennai RTO codes,
  random letters / digits, IND strip), white = private, yellow = taxi / goods. 32 numbers in an atlas, cell picked per
  instance (`plate_idx`), 1-line or 2-line by holder shape; Land Cruiser, S90 and the jeep had no plate: mounted by raycast
  on the bumper. Two-wheelers keep no plate (to do).
- materials: every Glass / Diffuse / Glossy / Emission / Refraction / Translucent BSDF converted to Principled BSDF.
  Body paint = designed clear-coat paint (`VH_Paint_<key>`): base colour / metallic / dirt per instance (instancer custom
  properties `paint`, `metal`, `dirt`, `paint_on`), metallic flakes (base normal), orange peel (coat normal), dust and
  grime low on the body broken by noise, light dust film on top surfaces. Wheel-like objects never get body paint (painted
  hubcaps -> `VH_Alloy`); taxi grille and sills -> `VH_TrimPlastic`.
- textures unpacked into `assets/vehicles/<key>/` with relative paths (`//../assets/vehicles/...`); > 4096 px downscaled
  to 4096 (the generic sedan's and pickup's 8k tyre / leather sets).

Colours (master scene, `PAINTS` in `08_master_build.py`): white 24 %, pearl white 8 %, silver 18 %, grey 12 %, dark grey 5 %,
black 8 %, red 7 %, maroon 3 %, blue 6 %, steel blue 3 %, bronze 3 %, dark green 2 %, orange 1 %. Taxis white, pickups
white / silver / blue. Dirt 0.12-0.75 (traffic), 0.25-0.95 (parked).

## Player-car candidates (nothing rigged)
1. nexon - real Indian car, separate wheels and brake parts, clean body mesh; trademark issue (Tata) to solve before release.
2. sedan_generic - no trademark issue, wheels separate, very detailed (heavy: 2.8M tris, needs a LOD / decimation pass).

## Master scene (`blend/00_slice_master.blend`)
Links read-only: element 4 (terrain incl. element 1's linked meshes and far context, sea, beach, water, boats, day world +
sun), element 2 (bridge), element 3 (roads), element 6 (buildings), element 7 (trees, vegetation, furniture, poles,
clutter, night world, lamp lights), element 8 library. Element files and scripts untouched.
Placement (`08_master_build.py`, seed 8): India drives on the LEFT - lane centres from element 3's layout, the left
carriageway carries +s traffic; platoons (3-9 m gaps inside, 25-90 m between), 2-6 cars, lateral jitter 0.18 m, yaw 1.2 deg.
Parked cars on side streets (Adams St, Victoria Hostel Rd, residential links, Varuna Salai, port road, some on Wallajah Rd)
0.25-0.37 m off the kerb face, facing their side's traffic, 0.8-3.5 m apart with random empty stretches, none within
14 m of a junction or near a crossing; rows of 2-6 parked two-wheelers at 58-72 deg to the kerb. Every footprint is tested
against element 3's surfaces (15 samples on asphalt, none over footpath / median), pitch / roll from the four wheel
contacts, oriented-box overlap test, 7 m clearance around camera eyes. Head / tail lights (spots / points) for every moving
car in `V8_NightLights`, on only for night cameras.
