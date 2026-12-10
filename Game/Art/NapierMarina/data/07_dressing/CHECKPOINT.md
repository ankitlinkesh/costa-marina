# Element 7 (dressing): checkpoint

Live log, newest last. Elements 1-4 and 6 are linked read-only. No Unreal, no imports, no git.

## Pipeline (from `Game/Art/NapierMarina`; Blender = `../../../Tools/blender/blender-5.3.0-windows-x64/blender.exe`)
1. Poly Haven models (CC0): `python -I scripts/06_assets_fetch.py 7`
2. BlendKit assets, headless, through the add-on's own downloader (user's logged-in extension; NO --factory-startup):
   `blender -b --python scripts/07_blendkit_fetch.py -- <asset_base_id> ...` (ids in `data/07_dressing/blendkit_assets.json`)
3. Signs (headless Edge): `python -I scripts/07_dressing_signs.py`
4. Placement plan (geo env, ~2.5 min): `C:/AI/Miniforge3/envs/projecta-geo/python.exe scripts/07_dressing_plan.py`
   (needs element 6's `data/06_buildings/plan.json` + `road_mask.npy`)
5. Cameras: `python -I scripts/07_dressing_cameras.py`
6. Build (~4 min, element 6 must be built first): `blender -b --factory-startup --python scripts/07_dressing_build.py > data/07_dressing/build_log.txt 2>&1`
7. Render: `blender -b blend/07_dressing.blend --python scripts/06_buildings_render.py -- <tag> [CAM_...] --res 960x540 --samples 48`
   (cameras whose name contains "night" switch to the night world + lamp spot lights automatically)

## Rounds
- t0 (SW quarter): trees, lamps, poles, clutter, promenade work. Scooter floated ~0.5 m (bbox from un-evaluated hidden
  objects) -> parent-chain world matrices. Night camera rendered as day (night world had no user, dropped on save) ->
  fake user. Trees had been placed on the beach east of the promenade (an exception in the sea-side rule) -> removed.
  Broad monsoon stains on element-6 walls read as painted stripes -> softer, distorted.
- t1: full rebuild of 6 and 7, 10 cameras at 960x540 running.
- t1 (full, 10 cameras): plant sets rendered as dark balls (all Poly Haven variants of a file in one instance) -> one
  source per variant; a tree trunk filled CAM_a and a tree clipped a scooter -> 4.5 m camera clearance for tall items,
  2.2 m scooter / tree clearance; PSC poles were hidden against the facades -> 0.45 m behind the kerb; lamp spots
  2500 W. Campus wall smoothed (sloped coping, lower plinth, rails every 0.13 m).
- t2 (8 cameras): poles + cables read, night works, median planting was missing (polygon radius test) -> fixed
  (211 plants on the Kamarajar median). CAM_c moved into the lane.
- FINAL r1 launched (chain): rebuild 06 -> r1 06 cameras 1920x1080 160 spp -> rebuild 07 -> r1 all 15 cameras.
  Log: renders/06_buildings/r1_log.txt, renders/07_dressing/r1_log.txt. If interrupted: rerun only the missing cameras:
  `blender -b blend/07_dressing.blend --python scripts/06_buildings_render.py -- r1 <CAM_...> --res 1920x1080 --samples 160`
  then crops: `python -I scripts/06_crops.py 07_dressing r1` (and `06_buildings r1`).
- r1 FINAL (15 cameras, 1920x1080, 160 spp, OptiX, OIDN, ~4.5 min each + 3 min scene load) -> renders/07_dressing/r1_CAM_*.png.
  Built with: Poly Haven plant variants scaled to roadside sizes (weeds 0.45 m etc., capped x2.5), jacaranda LOD0 only
  (the file's leaf-card sources had made a 49 m-wide instance), element 6 with the smoothed campus wall + cardboard goods.
- Review of r1: campus-wall coping still stepped (footpath vs soil heights alternating) -> base heights from the
  footpath beside the wall, smoothed along the run (06 rebuilt); all scooters one blue -> per-instance paint (8 colours),
  bicycles black / navy / maroon.
- r2 queued after the chain: 06 CAM_a/e/h, rebuild 07, 07 CAM_a/e/l/b (log renders/*/r2_log.txt; marker
  renders/07_dressing/r2_done.txt). Then crops: `python -I scripts/06_crops.py 07_dressing r2,r1` and `06_buildings r2,r1`.
- Also from the r1 review: CAM_n rendered black (eye inside a building lot) -> eye searched on a road / footpath cell
  outside every lot; median shrubs too small (Poly Haven shrub_03/04 variants are 0.2-0.4 m) -> shrubs and
  bougainvillea may scale up to x6 (weeds stay capped at x2.5: they are flat). Plan re-run (camera clearance).
- r3 queued after r2: CAM_n_street_tree, CAM_q_median_planting (marker renders/07_dressing/r3_done.txt).
- r2 FINAL done (CAM_a, CAM_b, CAM_e, CAM_l) and r3 FINAL (CAM_n_street_tree, CAM_q_median_planting). Crops:
  `python -I scripts/06_crops.py 07_dressing r3,r2,r1` -> renders/07_dressing/final_crop100_*.png.
  FINAL SET = newest of r3 / r2 / r1 per camera (15 cameras).

## State at hand-off (2026-11-27 ~13:50)
- blend/07_dressing.blend: last build ~13:15, consistent with the scripts EXCEPT the vehicle paint-variety code, which
  is built in but has no visible effect (all scooters still render blue: the asset's paint is not a plain Principled
  base colour; needs a look at its node tree). No Blender running.
- Known weaknesses: scooters all one colour; scooter front wheel touches a forecourt step edge in CAM_l; median
  planting reads as thin saplings (Poly Haven small shrubs scaled up), not dense hedges; weeds / grass are small and
  hardly read; cables are thin and faint at distance; bus shelter is a generic modern design (not the MTC type);
  no auto-rickshaws (no free asset); no people / traffic; open land between buildings is element 1's bare soil with
  scattered trees; high oblique shows the empty element-1 context plain beyond ~150 m.
- Resume: fix the scooter paint (inspect `Spicial car paint` nodes), denser median hedge (shrub_02 only, closer
  spacing), then rebuild (step 6) and re-render the affected cameras as r4.
