# Element 4 (beach and sea, all water): checkpoint 2026-11-25 ~13:20

Stopped on request mid-iteration. Nothing of elements 1-3 was modified. No Unreal, no imports.

## State of the files
- `blend/04_beach_sea.blend`: saved by the last complete build (13:09). It is consistent and renders. It does NOT yet contain
  the source edits made afterwards (listed under "Not yet built" below); the next build picks them up.
- Scripts (all in `scripts/`): `04_beach_sea_refs.py` (Commons fetch; re-running overwrites the curated
  `reference/04_beach_sea/SOURCES.md`, so do not re-run), `04_beach_sea_prep.py` (geo env: fields, masks, generated
  textures, scatter, waves.json), `04_beach_sea_lib.py`, `04_beach_sea_models.py`, `04_beach_sea_build.py` (Blender),
  `04_beach_sea_render.py` (Cycles, OptiX on the RTX card, logs the device).
- Data: `data/04_beach_sea/` (sea_sdf.png, shore_d1.png, beach_masks.png, bank_masks.png, sea_surface_mask.png, tex/*.png,
  scatter.json, waves.json, build_report.json, build_log.txt, prep_log.txt, design.md, water_shader_notes.md).
- References: `reference/04_beach_sea/` (26 curated Commons photos + SOURCES.md). Textures: no new downloads;
  `textures/SOURCES.md` has an element-4 section.

## Done
- Sea: shader-displaced near-shore mesh (3 designed breaker lines over the bar, swell, wind waves, whitewater chop), lace
  foam from a generated texture, residual foam, shoreline foam, turbid volume colour by distance, distance-based roughness
  (no glassy far sea), flat far sea, far-land plane (fixes the element-1 sea ring that covered the Cooum).
- Swash sheet with lace foam front, backwash sheen, saturated sand, puddles in footprints.
- Beach shader on the element-1 terrain (render-only E4R_* objects with the linked meshes): footprints, wind ripples,
  scuffs, heavy-mineral streaks, shell flecks, wrack darkening; sand right up to the promenade south of Wallajah Road.
- Wrack items (2.6k instances), tyre-track decals (4 paths), promenade steps (2), 1:8 ramp, sand drift wedge, sand spill decal.
- Cooum/ponds murky volume water with wind lanes, scum, froth; ~31k hyacinth plants in mats, 650 floating debris items;
  revetment stain band.
- Boats: 2 FRP boats (raked stem, tyre fender, weathered paint) + 2 kattumarams near the mouth (south beach).
- Cameras a-f in the blend. `water_shader_notes.md` (Unreal targets) and `design.md` written.
- Napier verge check: no fault found near the south end (see design.md); no patch made.

## Not done
- Final renders (1920x1080) into `renders/04_beach_sea/` (only test renders exist, in `_tests/`).
- At least one more look-check round after the pending edits (Cooum colour, hyacinth shape, bank stain).
- Notes/design.md need the final numbers re-checked after the last edits (Cooum sigma, hyacinth sizes).

## Latest renders (tests)
`renders/04_beach_sea/_tests/`: t6_* (all six cameras, 1280x720, 64 spp; the t6 CAM_e/CAM_d still show the bug fixed since:
sea ring over the Cooum), t7_CAM_e_bank_waterline.png and t7_CAM_d_bridge_to_mouth.png (Cooum after the fix), t7_CAM_a /
t7_CAM_b if the last job finished. Render log: `renders/04_beach_sea/render_log.txt`, per-run logs `t*_log.txt`.

## Not yet built (edited in the scripts after the last build)
- Hyacinth model: more, larger, steeper leaves, thicker petioles; litter patches smaller and darker (`04_beach_sea_models.py`).
- Cooum / pond volume: more scattering so the water reads dark olive instead of black
  (`M4_Cooum` sigma_a (2.3, 1.95, 2.7), sigma_s (0.36, 0.42, 0.22)).
- Revetment band: glossier wet stain, greener algae, dimmer and more broken scum line.

## Known problems
- Cooum in t7 is too black; scum line on the revetment reads as a thin painted line (edits above address both, unverified).
- Hyacinth plants look stylised ("lollipop" leaves) in t7_CAM_e; litter discs too visible (edit above, unverified).
- CAM_c: the steps are not clearly visible from the camera; check them with a close view and adjust the camera.
- Breakers still a little regular at mid distance; inner surf foam carpet could be stronger.
- An element-3 minor asphalt lane (`RD_minor_10`, OSM service way) crosses the sand 150-250 m east of the promenade and
  shows as a dark strip in CAM_c; `RD_minor_31` lies on the beach near the mouth. Element 3's call (report to user).
- Context only: element-1 context terrain has a coastline jog ~150 m south of the slice (visible in CAM_f).
- Cycles warns "Maximum number of closures exceeded: 101 > 64" (compile-time estimate; no visible artefact found).
- Render cost: ~2-3 min per camera at 1280x720/64 spp on the RTX 5070 laptop; expect ~6-10 min per camera at 1920x1080/160.

## Resume (in this order, from `Game/Art/NapierMarina`)
1. Prep (only if prep inputs changed; it is cheap):
   `C:/AI/Miniforge3/envs/projecta-geo/python.exe scripts/04_beach_sea_prep.py > data/04_beach_sea/prep_log.txt 2>&1`
   (do not pipe through `head`: it kills the run early)
2. Build (≈10 s):
   `Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python scripts/04_beach_sea_build.py > data/04_beach_sea/build_log.txt 2>&1`
   (Blender path is `../../../Tools/blender/...` relative to this folder, i.e. `Project A/Tools/blender/`)
3. Test render (tags starting with "t" go to `_tests/`), in the background:
   `blender.exe -b blend/04_beach_sea.blend --python scripts/04_beach_sea_render.py -- t8 CAM_e_bank_waterline CAM_d_bridge_to_mouth CAM_c_promenade_to_sea --res 1280x720 --samples 64 > renders/04_beach_sea/t8_log.txt 2>&1`
4. Fix what the renders show (Known problems), rebuild, re-test; then the final set:
   `blender.exe -b blend/04_beach_sea.blend --python scripts/04_beach_sea_render.py -- r1 --res 1920x1080 --samples 160 > renders/04_beach_sea/r1_log.txt 2>&1`
   (all six cameras -> `renders/04_beach_sea/r1_CAM_*.png`)
5. Update `water_shader_notes.md` / `design.md` numbers, then write the final report.

## Rounds log (resumed 2026-11-26, "quality first")
- r8 (t8): built the 3 pending fixes (hyacinth shape, olive Cooum, revetment band). Cooum in t7_CAM_d was a perfect
  mirror -> wind ripples elongated across the breeze, 25 m cat's-paw gust patches, roughness rising with view distance.
  New close-up cameras: CAM_g_swash_closeup, CAM_h_hyacinth_closeup, CAM_i_wrack_closeup.
- r8 result: hyacinth mats now read as mats but CG-looking; Cooum still a mirror (bump too weak); revetment band
  invisible against dark stone; wrack close-up showed no wrack; swash foam flat white "paint".
- r9: Cooum bump distance 0.08 (ripples now visible); revetment band taller (to 0.7 m), darker wet stain, glossy;
  hyacinth materials darker; wrack items clustered (7.3k), bigger seaweed, detritus speckle in the shader, wrack camera
  aimed from the scatter; swash foam soft edges, thin/thick foam colours, bubble bump.
- r10: new CC0 textures bark_willow_02 (driftwood) and weathered_planks (kattumaram) via scripts/04_beach_sea_textures.py;
  per-instance leaf colour (Object Info random), waxy coat, yellowing; seaweed flattened blades; litter patches 7 %;
  swash lace broken by 0.8 m blobs; Cooum wind lanes wider, roughness 0.05-0.12; drift wedge brighter.
  Steps checked with a close debug view: present and correct (2 granite steps down to the sand).
- r11 (t11, all cameras 1280x720): Cooum now rippled with wind lanes (d good); hyacinth plausible; wrack line reads well;
  swash close-up good. Fixed after: driftwood too white -> darker bark; flowers ~2 %; seaweed shorter flat blades;
  dry-sand footprints softer (blur 24 mm); crest-height and breaking variation at 9-14 m alongshore; CAM_c re-aimed at the
  sea (40 mm), new CAM_j_promenade_steps; drift wedge without the UV normal map (dark band); CAM_e lower and closer;
  120 litter items stranded below Napier Bridge; brighter dried scum band; surf foam masked outside the shore-distance
  field (stray lines in the far north of CAM_f); non-breaking spill foam halved (CAM_f looked like contour lines).
- r12 (t12): CAM_c is dominated by element-3 lane RD_minor_10 (asphalt across the sand) -> element-4 blown-sand decals
  over RD_minor_10 / RD_minor_31 (lane untouched). Revetment band was a smooth plastic strip -> now keeps the
  rock_wall_08 texture, darkened / greened / glossy; scum line only on stone faces. Debris less clean; husk reshaped;
  wrack density -40 %; footprint pits slightly darker; dry sand more golden (refs sand_16/20); hummocks 0.9 m / 5 cm.
  Far sea: shore distance outside the field = 700 m (stray lines / seam in CAM_f).
- r13 (t13): full set of 10 cameras at 1280x720 running.
- r13 (t13, all 10 cameras): e, d, g, h now good; CAM_f showed element 1's 9 km haze box edge as a clear band ->
  own 40 km haze box (CTX4_haze); outer/inner breaking shares 0.25 / 0.45 (fewer contour-like surf lines from above);
  lane sand decal was invisible -> M4_Sand_blown_over_lane with more cover; CAM_i re-aimed at the densest wrack patch;
  drift wedge used a lighter sand colour than the beach -> same colour pipeline as the beach; sand override starts
  3 m inside the promenade line (no soil/grass seam at the wedge foot).
- r14-r16: seaweed rebuilt as matted Sargassum-like clumps (thin stipes + leaflets), husks with a fibrous bark texture
  tinted brown, drift wedge foot sunk into the displaced beach (no black seam), lane sand cover 0.6, -12 m plane
  extended under the open sea (no hard edge where the context seabed ends), render: adaptive threshold 0.01, indirect
  clamp 10.
- FINAL r1 started 2026-11-26 ~22:20: all 10 cameras, 1920x1080, 192 spp, OIDN ->
  renders/04_beach_sea/r1_CAM_*.png (log renders/04_beach_sea/r1_log.txt). If interrupted, rerun:
  `blender.exe -b blend/04_beach_sea.blend --python scripts/04_beach_sea_render.py -- r1 <missing cameras> --res 1920x1080 --samples 192`
- r1 FINAL finished 23:41 (all 10 cameras, 1920x1080, 192 spp) -> renders/04_beach_sea/r1_CAM_*.png. Review at 100 %:
  a, b, c, d, e, f, g good; h (hyacinth) read as smooth "plastic cabbage", i (seaweed leaflets = flat polygon chips,
  driftwood too pale), j (step risers streaked by xy-projected granite).
- r17 fixes: hyacinth blades 22-segment wavy margins, bent midrib, drooping tips, curled dead leaves, base-to-tip colour,
  ring venation bump, litter discs off; Sargassum leaflets narrow and toothed, browner; driftwood darker; granite steps
  box-mapped with sand in the treads. Test t17 (h, i, j) running; then r2 finals of h, i, j (+ crops).
- t18 / r2 FINAL (1920x1080, 192 spp): h, i, j, e re-rendered with the r17 fixes + fewer decaying hyacinths (~10 %),
  brighter healthy leaves.
- 100 % crops (scripts/04_beach_sea_crops.py r3,r2,r1 -> renders/04_beach_sea/final_crop100_*.png) showed white
  "polka-dot" bubbles in the swash foam and a garish blue bag -> bubbles now only a faint brightness variation, bag
  dull navy. r3 FINAL (g, e, b) running; after it: crops again, then the element is final.
- Final set = newest of r3 / r2 / r1 per camera (see the report / README of the renders below).

## CHECKPOINT 2026-11-27 00:25 (stopped on request; element 4 is complete apart from the review below)
- blend/04_beach_sea.blend: last build 00:0x, consistent; it is exactly what r3 rendered. No Blender process running.
- FINAL renders (1920x1080, 192 spp, OptiX RTX 5070, OIDN; newest tag per camera wins):
  r1: CAM_a_beach_eye_waves, CAM_c_promenade_to_sea, CAM_d_bridge_to_mouth, CAM_f_high_oblique
  r2: CAM_h_hyacinth_closeup, CAM_i_wrack_closeup, CAM_j_promenade_steps (r2 CAM_e superseded by r3)
  r3: CAM_b_swash_low, CAM_e_bank_waterline, CAM_g_swash_closeup
  100 % crops: renders/04_beach_sea/final_crop100_{swash_front,swash_shorebreak,hyacinth_mat,wrack_line,
  cooum_bank_litter,promenade_steps}.png (scripts/04_beach_sea_crops.py r3,r2,r1). Tests in renders/04_beach_sea/_tests/.
- Not yet done: a last 100 % look at r3_CAM_b and the refreshed crops; r1 a/c/d/f predate the last material tweaks
  (hyacinth, seaweed, granite, swash bubbles, bag colour) - visually unaffected except tiny distant hyacinth/foam.
- Known weaknesses: hyacinth leaves smooth/CG at 100 % (no leaf texture); driftwood poles too regular; surf lines still
  slightly contour-like from the high oblique; context only: element-1 coast jog south of the slice, stepped CTX coast
  north, far-sea wedge at the top-right horizon of CAM_f; element-3 lanes RD_minor_10 / RD_minor_31 on the sand (sand
  decals added, lanes not touched; user decision); Cycles "closures 101 > 64" warning (no artefact seen).
- Resume: (1) optional prep only if prep inputs change: `C:/AI/Miniforge3/envs/projecta-geo/python.exe scripts/04_beach_sea_prep.py`
  (2) build: `Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python scripts/04_beach_sea_build.py`
  (3) re-render any camera: `blender.exe -b blend/04_beach_sea.blend --python scripts/04_beach_sea_render.py -- r4 <CAM_...> --res 1920x1080 --samples 192`
  (4) crops: `python -I scripts/04_beach_sea_crops.py r4,r3,r2,r1`  (5) then write the final report (no element 5).
