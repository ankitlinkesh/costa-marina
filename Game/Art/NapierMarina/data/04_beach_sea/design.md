# Element 4: beach and sea, all water: design decisions

Built by `scripts/04_beach_sea_prep.py` (geo env: fields, masks, generated textures, scatter, the surf design) ->
`scripts/04_beach_sea_build.py` (Blender) -> `blend/04_beach_sea.blend`; renders by `scripts/04_beach_sea_render.py`
(Cycles, OptiX on the RTX GPU). Shared helpers: `04_beach_sea_lib.py`; models: `04_beach_sea_models.py`; references:
`04_beach_sea_refs.py` -> `reference/04_beach_sea/`. Unreal shader targets: `water_shader_notes.md`.

Elements 1-3 are linked, never edited. The element-1 terrain meshes are shown through local render-only objects
(`E4R_*`, collection `E4R_Terrain`) that use the linked meshes with an object-level material `M4_Ground_*`: the linked
element-1 `NG_GroundLayers` group shades everything that is not sand; on the sand the new beach shader replaces it.
In Unreal this is one more layer set of the terrain material (section 8 of the notes), not new geometry.

## Sea
- Surf designed from the bathymetry of element 1 (bar crest -1.1 m at 75 m offshore): an outer line breaking in sections
  over the bar (82 m, 1.05 m), an inner reformed bore (44 m, 0.35 m), and the Marina shore break (13 m, 0.75 m, the
  dominant line in the references waves_01/02/10 and cooum_24), each with alongshore variation of position, height and
  breaking, lace foam trails, residual lace in the inner surf zone and a shoreline foam band.
- One shader-displaced 2 m mesh (`W4_sea_near`, Cycles adaptive subdivision) over every 24 m block within 600 m of the
  shore; flat coarse blocks and a 16 km ring beyond (`W4_sea_far`). Displacement fades to zero at the waterline and beyond
  560 m, so the two never crack.
- Colour from a volume (turbid sediment near the shore, clearer offshore); no painted colour. Roughness grows with view
  distance so the far sea is not a mirror. Shadow rays pass the surface so the bed is lit.
- Shore distance field: element-1 terrain inside the domain, the element-1 context terrain formula outside it (so the
  waterline is continuous), smoothed offshore so breaker lines refract smoothly round the training walls.
- Swash: a thin water sheet on the beach face (`W4_swash`) with a lace foam front, plus a backwash sheen, saturated sand
  and water in footprint pits in the ground shader.

## Cooum, canals, ponds
- Element-1 water polygons, now with murky volume water (dark olive-grey, visibility ~0.3 m), wind lanes and slicks,
  scum near the banks, rare dirty froth; ponds greener with algae film.
- Water hyacinth: ~31k plants in ~90 mats elongated along the banks (more upstream, sheltered; 8 designed mats in the
  camera views), a few drifting rafts, 7 % dead-leaf patches; per-plant colour variation, waxy leaves, ~2 % in flower.
  770 floating debris items (PET bottles, thermocol, bags, coconut husks, sticks, wrappers), 120 of them stranded along
  the revetment foot below Napier Bridge (cooum_42). Instanced (geometry nodes), transforms in `scatter.json`.
- Revetment band in the ground shader: the masonry texture darkened and wet-glossy from the waterline to ~0.7 m, greener
  at the waterline, a broken dried scum / salt line above it.

## Beach
- Sand up to the granite promenade south of Wallajah Road (element 1 had sandy soil and grass between the promenade and
  OSM's beach polygon; the Marina has sand right to the edge). Override mask in `beach_masks.png` A.
- Generated footprint fields (soft craters on dry sand, crisp prints on damp sand), wind ripples on untrodden dry sand,
  scuffs and hummocks, heavy-mineral streaks along the berm, shell / grit flecks, the wrack line (element-1 band with fine
  detritus + 4.6k instanced items in clusters: matted seaweed, coconut husks, driftwood, small litter).
- Tyre tracks as mesh decals: two ATV patrol passes along the beach, the cleaning tractor and an ATV from the ramp.
- Blown sand over element 3's two minor lanes on the sand (RD_minor_10 near the promenade, RD_minor_31 near the mouth):
  decals only; the lanes are element 3's (see the report: they may not belong on the beach at all).
- Promenade edge (element 3 `RD_fp_001_*`, 0.3-0.6 m above the sand): two granite step flights (y 40, 150), a 1:8
  concrete ramp (y 95), a sand drift wedge against the edge (repose-angle profile, gaps at the steps / ramp) and a sand
  spill decal on the granite.
- Boats near the mouth on the south beach above the berm: two fibre boats (raked stem with a tyre fender, white hull, red
  bottom, blue / green stripe, outboard tilted up) and two kattumarams (five lashed logs, yellow nylon lashings). The
  references show both types on the Marina (waves_08, boats_26, boats_34) and a boat in the Cooum delta (cooum_43); the
  exact spot is a design choice.

## Render-only context added by element 4
- CTX4_far_land_plane: a -12 m plane under everything beyond element 1's 4 km context terrain (land horizon and the bed of
  the open sea); CTX4_haze: element 1's haze in a 40 km box (element 1's 9 km box edge was visible from the high oblique).

## Cameras
(a) beach eye level at the waves, (b) low over the swash, (c) promenade to the sea, (d) Napier Bridge east footpath to
the mouth (spot chosen automatically so no hanger or post blocks the view), (e) Cooum bank waterline, (f) high oblique;
close-ups (g) swash front, (h) hyacinth mat, (i) wrack line, (j) promenade steps and drift seen from the sand.

## Not done / checked
- Napier Bridge south verge (element 3 note): checked against the linked road, kerb, footpath and deck surfaces in
  x 480-680, y 520-800. No ground within 1.2 m of a road or footpath edge is more than 8 cm above it, and no ground pokes
  through a surface by more than 4 mm. The only 0.3-0.4 m rise is natural ground ~14 m south of Sivananda Salai
  (x 480-519, y 581-588), which is not a seam fault, so no correction patch was made.
- Buildings, trees, lamps, street furniture: later elements.
