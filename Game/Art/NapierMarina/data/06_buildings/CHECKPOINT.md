# Element 6 (ordinary buildings): checkpoint

Live log of the work, newest last. Nothing of elements 1-4 is modified (linked read-only). No Unreal, no imports, no git.

## Pipeline (run from `Game/Art/NapierMarina`; Blender = `../../../Tools/blender/blender-5.3.0-windows-x64/blender.exe`)
1. Assets (CC0 Poly Haven textures + models, once): `python -I scripts/06_assets_fetch.py all`
2. Road surfaces (read-only dump of elements 2/3): `blender -b --factory-startup blend/03_roads.blend --python scripts/06_buildings_prep_blender.py > data/06_buildings/prep_blender_log.txt 2>&1`
3. Lot plan (geo env, ~1 min with the cached road mask): `C:/AI/Miniforge3/envs/projecta-geo/python.exe scripts/06_buildings_plan.py`
   -> `data/06_buildings/plan.json`, `plan.png` (add `--remask` if element 3 changes)
4. Signboards (headless Edge): `python -I scripts/06_buildings_signs.py` -> `data/06_buildings/signs/`
5. Cameras: `python -I scripts/06_buildings_cameras.py` -> `data/06_buildings/cameras.json`
6. Build (~1 min): `blender -b --factory-startup --python scripts/06_buildings_build.py > data/06_buildings/build_log.txt 2>&1`
   (debug subset: `-- --only x0,y0,x1,y1`; NEVER save a subset build as the final blend)
7. Render: `blender -b blend/06_buildings.blend --python scripts/06_buildings_render.py -- <tag> [CAM_...] --res 960x540 --samples 48`
   (tags starting with t -> `renders/06_buildings/_tests/`; finals: `-- r1 --res 1920x1080 --samples 192`)

## Rounds
- t0 (subset): shells, shutters, interiors, windows work. Goods all one colour, interiors dark, no signs visible.
- t1: per-island goods colours, light interior walls + bright tubes, flex boards on floor 1, vertical boards, facade
  cables + meter boxes, desaturated paints, stronger grime / dirt film.
- t2: vertical boards had squashed text -> rotated UVs; blank exposed side walls -> real openings with sills / chajjas /
  AC units on exposed sides; far ring of background blocks outside the slice (590 lots) so street views do not end
  in an empty horizon.
- t3: full build (2306 lots, 4.19 M shell tris, 56k instances), all 8 cameras at 960x540 running.
- t4: paving cells (267k m2) around buildings, University compound wall along Kamarajar Salai / Wallajah Road,
  broad monsoon stains; CAM_a re-aimed (was looking at the empty Chepauk plot), CAM_g over the Adams St blocks.
- t5: back walls get openings when exposed; more whites / creams in the palette; washing on balcony railings and terrace
  clothes lines; set-back rooftop rooms; black campus railing. Colonial arcade showed a blank wall behind the arches ->
  verandah back wall with tall doors. CAM_c moved onto the RES2 lane (real side street).
- Broad stains read as stripes on blank walls (seen in element-7 t0) -> softer + distorted. Full rebuild with element 7 t1.
- FINAL r1 launched (see element 7 checkpoint for the chain): 8 cameras 1920x1080, 160 spp, OIDN ->
  renders/06_buildings/r1_CAM_*.png; then `python -I scripts/06_crops.py 06_buildings r1`.
- r1 FINAL done (8 cameras, 1920x1080, 160 spp, OptiX RTX 5070, OIDN, ~2 min each) + 100 % crops
  (`renders/06_buildings/final_crop100_*.png`). Review: campus wall plinth zig-zagged (0.5 m raster contour) -> smoothed
  (9-point moving average); shop goods read as flat coloured blocks at 100 % -> printed-cardboard goods material
  (Poly Haven cardboard_box_01 detail x per-box colour). 06 rebuilt with both (before element 7's final render loaded it).
- NEXT: r2 of CAM_a, CAM_e (+ crops) once the element-7 final chain frees the GPU:
  `blender -b blend/06_buildings.blend --python scripts/06_buildings_render.py -- r2 CAM_a_kamarajar_eye CAM_e_shopfront_closeup CAM_h_colonial --res 1920x1080 --samples 160`
  then `python -I scripts/06_crops.py 06_buildings r2,r1`.
- r2 FINAL done: CAM_a (campus wall smooth, continuous coping), CAM_e (cardboard goods), CAM_h. Crops refreshed
  (`python -I scripts/06_crops.py 06_buildings r2,r1`). FINAL SET = r2 for a / e / h, r1 for b / c / d / f / g.

## State at hand-off
- blend/06_buildings.blend: consistent with the scripts (last build 13:0x). No Blender process left running by this element.
- Known weaknesses: shop goods still read as boxes at 100 %; facades are clean compared with real Chennai (few
  posters, little paint patching, no hand-painted wall ads); sign density lower than real shop streets; the far ring
  ends ~150 m outside the slice, beyond it element 1's flat context plain shows in high views; heritage frontage on
  Kamarajar Salai is only 4 lots (most of the frontage is campus wall / landmark plots); colonial blocks share one
  design; Chepauk / Senate House plots are empty by design (element 5).
