# Element 7: trees, street furniture, clutter, lighting - design decisions

Pipeline: `07_blendkit_fetch.py` (BlendKit, headless via the add-on) + `06_assets_fetch.py 7` (Poly Haven) ->
`07_dressing_signs.py` -> `07_dressing_plan.py` (placements, geo env) -> `07_dressing_cameras.py` ->
`07_dressing_build.py` (Blender, `blend/07_dressing.blend`) -> `06_buildings_render.py` (shared render script).
Elements 1-4 and 6 are linked read-only.

## Ready-made assets (licences and ids: `textures/SOURCES.md`, `data/07_dressing/blendkit_assets.json`)
| role | asset | source / licence | tris | max texture | adaptation |
|---|---|---|---|---|---|
| coconut palm (straight) | Palm Tree Medium Dense | BlendKit, CC0 | 15.9k | 2k | scale 0.75-1.05, random yaw |
| coconut palm (bent) | Bent Coconut Palm Tree | BlendKit, Royalty Free | 4.4k | 2k | median palms 0.45-0.6 scale |
| rain tree (umbrella canopy) | Forest Tree | BlendKit, Royalty Free | 196k | 1k | leaves darkened / green-shifted |
| neem / avenue tree | Tree | BlendKit, Royalty Free | 734k | 2k | leaves darker, scale to clearance |
| gulmohar-type small tree | Jacaranda Tree | Poly Haven, CC0 | 312k | 2k | leaves green-shifted (no blossom) |
| shrubs, median planting | Shrub 02 / 03 / 04 | Poly Haven, CC0 | 17-52k | 2k | |
| bougainvillea | Shrub 01 (flowering) | Poly Haven, CC0 | 282k (LOD0) | 2k | flowers + leaves pushed to magenta |
| roadside weeds / grass | Weed Plant 02, Nettle Plant, Grass Bermuda 01 | Poly Haven, CC0 | 17k-220k | 2k | |
| two-wheeler | Scooter | BlendKit, Royalty Free | 16k | 2k | scale 1.22 (asset is undersized) |
| bicycle | Vintage Bicycle | BlendKit, Royalty Free | 278k | 2.9k | tyre-wall brand lettering replaced by plain rubber |
| bus shelter | Bus Shelter | BlendKit, Royalty Free | 6.8k | 5.8k | 9 m single shelter, ad panels = invented poster |
| bollard | Concrete Bollard (Photoscanned) | BlendKit, CC0 | 8.3k | 8k | |
| bench | Concrete Bench | BlendKit, Royalty Free | 1.1k | 2k | on the Marina promenade facing the sea |
| clutter | plastic crates 01-03, wooden crate 02, barrels 01/03, cardboard box, monobloc chair, trash bag, cement bag, bananas | Poly Haven, CC0 | 0.8-47k | 2k | stacked 1-2 high at shopfronts |

No free auto-rickshaw exists on BlendKit / Poly Haven (searched: auto rickshaw, rickshaw, tuk tuk, three wheeler):
see `blendkit_wishlist.md` (nothing to buy; a designed auto is a decision for the user).

## Designed (07_dressing_build.py)
Chennai road lamp (9 m galvanised octagonal pole on a pedestal, upswept 1.8 m arm, flat LED head; double-arm on medians),
PSC distribution pole (8 m tapered concrete, cross-arm with 4 pin insulators, street-light bracket), overhead cables
(4 conductors, catenary sag), road-name posts (real public road names, generated boards), brick tree guards, 240 l
municipal wheelie bins, push cart with tarp. Lamp LED lenses are emissive (6 W/m2-ish by day); every lamp head also has a
spot light in `D7_NightLights` (hidden by day; night cameras switch them on with the local night world).

## Placement rules (07_dressing_plan.py)
- Along every element-3 kerb run (footpath on the right of the run): lamps every 30-35 m on main roads, 0.55 m behind
  the kerb face, arm over the carriageway; median double-arm lamps every 33-37 m on Kamarajar, Rajaji, Sivananda,
  Wallajah medians; no furniture within 2.5 m of a zebra / dropped kerb.
- Street trees on footpaths >= 2.6 m, 1.0 m from the kerb, species and scale chosen from the clearance to the nearest
  facade (rain tree > 9 m, neem 5-9 m, small tree < 5 m), 35 % of the small ones with brick guards.
- PSC poles at the back of the footpath on the side streets every 30-38 m; cables between consecutive poles.
- Parked scooters / bicycles at the back of the footpath along the shop rows; crates, barrels, chairs, sacks on the
  forecourts; never on a carriageway.
- Marina promenade: concrete benches every 23 m facing the sea, bins, bollard rows at the crossing landings.
- Bus shelters: Anna Square (Kamarajar Salai), Chepauk (Wallajah Road).
- Medians: shrubs every 1.6-3 m, bougainvillea, small bent palms on Kamarajar Salai.
- Open land (off roads, 3 m from buildings): rain trees / neem / coconut palms / small trees with undergrowth; the
  University campus denser; grass and weed tufts on bare ground; bougainvillea over the campus wall.
- Never: carriageways, the beach, water, the sea side of Kamarajar Salai south of the Cooum (open sight lines to the
  sea), the landmark plots, the stadium plot, the memorial parks, element 3's RD_minor_10 / RD_minor_31 (in the road mask).

## Sizes, polycounts, scaling (from data/07_dressing/build_report.json)
Poly Haven plant sets contain several variants side by side in one file; each variant is its own source (LOD0 only).
Their sizes are normalised at placement: weeds 0.45 m, nettle 0.5 m, grass 0.25 m (max x2.5, they are flat), shrubs
1.2 m and bougainvillea 1.6 m (max x6). The Jacaranda file also holds leaf-card sources: only `jacaranda_tree_LOD0` is used.
Instances in the final build: ~79k (trees ~5.9k incl. ~1.1k palms of each kind, lamps 169 + 53 median, PSC poles 92,
cable spans ~200, scooters ~130, bicycles ~40, shop clutter ~300, shrubs ~4.2k, weeds / grass ~66k), 368 lamp spot
lights for night. Designed props are tiny (lamp 106-148 tris, PSC pole 346, guard 72, bin 132, cart 410, road sign 44).
Heavy ready-made assets to replace with Nanite / LODs in Unreal: neem tree 734k tris, bicycle 278k, rain tree 196k.
Some BlendKit files (rain tree, bicycle) reference their authors' absolute texture paths; the images are packed in the
.blend, so they render, but they should be unpacked into `blendkit/` before any export.
