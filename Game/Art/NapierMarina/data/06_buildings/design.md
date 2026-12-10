# Element 6: ordinary buildings, design decisions

Pipeline: `06_buildings_prep_blender.py` (read-only dump of the element-2/3 surfaces) -> `06_buildings_plan.py` (lots,
landmark plots, campus walls, paving cells) -> `06_buildings_signs.py` (invented shop boards) -> `06_buildings_cameras.py`
-> `06_buildings_build.py` (Blender, `blend/06_buildings.blend`) -> `06_buildings_render.py`. Shared Blender helpers:
`06_buildings_lib.py`. Elements 1-4 are linked read-only. Interpretation: README "Interpretation (2026-11-27)" (FH4 Britain
approach): main roads, coastline and landmark positions are real; ordinary footprints, heights and styles are designed.

## Why designed buildings with ready-made parts (and not ready-made buildings)
Free BlendKit / Poly Haven buildings were reviewed (searches: indian house, apartment, old building, colonial, facade):
every whole building is Western (Venetian, Brutalist, Mediterranean, US apartments) or a photogrammetry scan that is not
accurate at street level (e.g. BlendKit "Scan Building complex" ef5d538e..., rejected per the brief). None reads as
Chennai. So the shells are generated (RCC frame vocabulary: 2-5 storeys, chajjas, balconies, MS grilles, rolling
shutters, parapets, stair headrooms, black moulded water tanks) and dressed with ready-made CC0 parts and CC0 textures:
Poly Haven `exterior_aircon_unit` (AC units), `painted_metal_shutter` + `rusted_shutter` (shutters),
`painted_plaster_wall` / `plaster_grey_04` (paint + raw plaster), `large_red_bricks` (Indo-Saracenic walls),
`concrete_floor_worn_001` (forecourts, terraces, paving), `rusty_corrugated_iron` (terrace sheds, box-grille hoods),
`weathered_planks` (doors, louvres), `granite_tile_04` (shop steps, plinths). Full list with authors: `textures/SOURCES.md`.

## Layout (06_buildings_plan.py)
- Road mask: every element-2/3 surface (carriageway, footpath, median, minor lane, bridge) rasterised at 0.5 m.
- Excluded: water + 4 m, sea, beach (+3 m), parks / grass / scrub / bare landcover, Palmgrove, Fort St George, the port,
  Naval Park, the sea side of Kamarajar Salai south of the Cooum (open sight lines to the sea; RD_minor_10/31 there),
  the landmark plots and the MA Chidambaram Stadium (left empty: not in the element-5 list, user decision).
- Frontage rows: lots walk along the 0.6 m road-distance contour (fronts parallel to the road, abutting like Chennai
  shop rows, occasional 1-3.5 m gaps); widths shop 5.5-11 m, residential 7-13 m, institutional 14-26 m, depth 9-17 m.
- Back rows: up to two rows behind each frontage lot, same alignment, 1.5-3.5 m service lane between rows, to 45 m.
- Styles: `shop` on Wallajah Rd, Adams St, VHR, the residential links, Sivananda Salai, Rajaji / Varuna Salai;
  `res` elsewhere; `inst` north of the Cooum (Coast Guard / CISF / naval compounds); `colonial` University of Madras
  campus (designed Indo-Saracenic / colonial blocks behind a compound wall); `heritage` on Kamarajar Salai frontage.
- Far ring: 590 background blocks 8-150 m outside the slice (3-7 storeys), so street views do not end in a void.
- Paving: 1 m cells within 4 m of a building (off roads / water): cement + beaten earth, 5 cm over the terrain.
- Counts (current build): 2306 lots (338 shop, 1142 residential, 227 institutional, 5 campus, 4 heritage, 590 far).

## Landmark plots (collection LANDMARK_PLOTS, hidden; element 5)
Chepauk Palace (OSM Chepauk Palace N / S / main + Ezhilagam, hull + 12 m), Senate House (+18 m lawn), War Memorial (Victory
Park island), Presidency College (POI at (260, -372): SOUTH of the slice, placeholder only). Each a curve + centre empty
with a `note`. Stadium plot marked `EMPTY_stadium_plot`.

## Building kit (06_buildings_build.py)
- Vernacular RCC: ground floor 3.7-4.2 m (shops) / 3.1-3.4 m, upper 3.0-3.25 m, plinth 0.15-0.6 m; 230 mm walls with real
  openings (reveals); bays 2.7-3.6 m; windows 0.9-1.8 x 1.2-1.35 m in four kinds (MS box grille with a diamond band,
  vertical-bar grille, aluminium sliding, projecting box grille with a sheet hood); sills; chajjas per window or as a
  continuous band (0.45-0.65 m); floor bands; balconies (solid parapet or MS railing, washing hung over some); 30 %
  cantilevered upper floors; 30 % stilt parking under 3-4 storey flats; exposed side and back walls get openings,
  party walls stay blank; parapet with coping; stair headroom with door; 1-3 black / faded moulded tanks, old RCC
  overhead tanks, terrace sheds, clothes lines, dish antennas, set-back rooftop rooms; PVC downpipes; AC units;
  meter boxes and service cables along the fronts.
- Shops: 1-3 bays with rolling shutters (open / closed / half), shutter boxes and guides, granite threshold, lit
  interiors behind open shutters (four instanced interiors: shelves with goods, counter, tube lights), sunshade slab,
  signboards with invented names (36 boards, Tamil + English), flex boards on floor 1, vertical boards on piers.
- Forecourt slab from the footpath back to the facade (3 cm step up from the footpath) + steps to the plinth: buildings
  meet element 3's footpath backs cleanly; nothing is placed on any element-3 surface.
- Colonial / Indo-Saracenic: raised granite plinth with steps, arcaded verandah (arches 3.4-3.6 m bays) with doors behind,
  pilasters, arched louvred windows with fanlights, stepped cornices, balustraded parapet, corner chhatris and a larger
  central chhatri (onion domes), red brick or ochre lime plaster with white trim.
- Campus compound wall along Kamarajar Salai and Wallajah Road: white plinth wall, black MS railing, pillars every 3 m,
  gate gaps.

## Materials (weathering is procedural; no photo of a real building is used)
Paint colour per building (faded pastels, whites, creams, greys) x the grey detail of the plaster photo; sun-faded
blotches; peeled patches to raw plaster; fine and broad monsoon streaks (stronger under the parapet); AO grime under
chajjas / balconies / in corners; red-brown splash zone at the base; a dust film. Trim colour separate.

## Polycount / textures (for Unreal)
Shells: ~4.2 M tris for 2306 buildings (~1.8k per building average; shop rows 3-6k). Instanced modules (tris each): windows
300-2600 (box grille ~2.6k), doors 60-500, tanks 400-700, shop interiors 1.5-3k, Poly Haven AC unit ~9.5k (2k textures).
Paving 535k tris. Textures: Poly Haven 2k JPG; signboards 1536x320 PNG. Nanite-friendly static meshes; one material set
shared by all buildings (paint / trim colour per object = per-instance custom data in Unreal).
