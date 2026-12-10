# Chennai building parts: integration note (proposal, not implemented)

Kit: `Game/Art/BuildingParts/` (40 FBX, `building_parts_manifest.json`, `BuildingParts_Kit.blend`, `Textures/`).
Builder: `Tools/blender_scripts/build_building_parts.py`, with `bp_textures.py`, `bp_geom.py`, `bp_pieces.py`, `bp_pieces_shop.py`, `bp_pieces_facade.py`, `bp_pieces_wall.py`, `bp_pieces_roof.py` and `bp_preview.py`. It reuses `cw_geom.py`, `cw_textures.py` (helpers), `cw_pieces.clip_line` and `cw_preview.py` from the compound-wall kit, all unchanged.
Previews: `contact_sheet.png`, `street_street.png`, `street_shops.png` and `street_roofs.png` in this folder.
All pieces are **designed** (generic Chennai types). Shop names and Tamil-script lines are invented, and there are no brands or logos.

## Piece convention
- **Units and export:** 1 Blender unit = 1 m. FBX is exported the same way as the compound walls and landmarks: global_scale 1, forward -Y, up Z, face winding reversed.
- **Origin:** on the wall face (y = 0) at the bottom-left of the piece. The piece runs along +X, and its depth sticks out toward -Y (the street) in Blender, which is +Y in Unreal after the FBX mirror. This is the same rule as the compound walls.
- **Exceptions** (also listed in the manifest `convention`):
  - Roof parapets: the outer face sits on the wall line and the 115 mm body extends into the building (+Y).
  - Free-standing roof pieces (tanks, mumty, dish cluster, clothesline): the footprint is x in [0, W], y in [-D, 0], and the front (door, dish face) looks toward -Y.
- **Vertical placement:** each manifest entry has `attach = {surface, z_ref, z_offset_m, x_align, depth_m | footprint_m, bay_m}`, and `z_world = level(z_ref) + z_offset_m`.
  - `z_ref` is `ground`, `storey` (floor level of storey k = k x 3.2 m) or `roof`.
  - Example: windows use storey + 0.80 m (sill underside). The 3 m sign band uses ground + 3.10, which sits on the shop sunshade.
- **Bays:** 3.0 m, matching `AddBuildingDetail`, which already lays out 3 m bays: `Bays = floor(Len/3 - 0.83) + 1`, with windows at (K+0.17)..(K+0.83) x 3 m.
  - `x_align = bay` means centred in a bay.
  - `bay_start` means the piece spans the bay (shopfronts, signs, balconies).
  - `chain` means pieces are placed end to end (parapets, the 3 m chajja).

## Placement rules (importer, per building, deterministic from the OSM id hash as now)
1. **Street faces.** For each footprint edge longer than 4.2 m (the current `AddFacadeDepth` threshold), measure the distance from the edge midpoint to the nearest road centre line in the tile. Use the outward normal against the road direction to classify the edge:
   - *front*: within about 12 m of a road and roughly facing it;
   - *side*: visible from the road but not facing it;
   - *back*: hidden.
   Only front edges get shopfronts, signs and balconies. Side edges get drainpipes, AC units, ventilators and the odd window. Back edges get nothing (saves instances).
2. **Ground floor (front edges).**
   - Commercial or retail buildings, and residential ones within about 25 m of a primary or secondary road, have an 80 % chance of shops; elsewhere it is 20 %.
   - Each bay gets a shopfront: 55 % closed, 15 % half and 30 % open by day, and mostly closed at night when the time of day says so.
   - Each shop bay gets one of the 8 signs, plus one tube-light bracket. Do not reuse the same sign on adjacent bays.
   - Non-shop buildings get `Entrance_Steps_Ramp` + `Entrance_Canopy` in the bay closest to the edge centre, ground-floor windows at z = 0.45 + 0.80 in the other bays, and one `Wall_MeterCluster` beside the entrance.
3. **Upper floors.**
   - Each bay of each storey gets one window from the five window variants, picked by hash. Wide bays (≥ 3.0 m clear) may take the 1.8 m window.
   - Balconies replace the window with a probability of about 14 % (the current rate), only on storeys ≥ 1 and **never above a shop bay**. The sign band would collide with the slab, as found in the first street render.
   - One `Window_0p6_Louvre` or `Ventilator_Jali` per storey goes on a side edge, or in a narrow leftover strip of a front edge.
   - When an edge's length does not fit whole bays, the remainder stays plain wall, centred, as the material layout does today.
4. **Roof** (flat roofs only, i.e. `RoofKind ≥ 0.62` in `AddBuildingDetail`).
   - Replace the generated parapet with `Roof_Parapet_3m` / `_Jali_3m` chains along every edge, and close each run with `Roof_Parapet_1m` scaled in X (0.15–1.0).
   - Then place free pieces with a simple rejection test in the footprint's oriented rectangle (inset 0.5 m from the edges, no overlaps):
     - one `Roof_Mumty` or `Roof_Mumty_Tank` for buildings with ≥ 2 storeys, toward the back half;
     - one or two tanks (`Tank_1000L`, `Tank_500L_Stand`) when the mumty has no tank;
     - `Roof_DishCluster` 35 %, `Roof_Clothesline` 40 %.
5. **Wall-mounted services.**
   - AC units: on each storey ≥ 1, about 25 % of bays get an AC under or beside the window (`storey + 0.05`, x = bay end - 1.0 m); 30 % of those use the caged variant.
   - Drainpipes: one stack per front edge at the edge end nearer the road corner. `Drainpipe_Shoe` goes at the ground, then `Drainpipe_3p2m` per storey, with the last one scaled in Z to fit, then `Drainpipe_Top` at roof - 0.74 m.
   - `Wall_Dish`: 10 % of buildings, upper storeys.
6. **Painted windows.** The building material paints windows procedurally (`frac(UV0.x)` bays, `fy` 0.30–0.85). Where a window or balcony part is placed, that painted window must be switched off, or the frame shows a second window behind it.
   - Proposal: write a per-bay mask into the vertex data the importer already uses (e.g. a "parts" bit in `P2.z` of the facade quads), and have the material skip `outer` / `inner` / `sill` where it is set.
   - Simpler alternative: once a building gets parts, emit its walls with a flag that disables painted windows entirely.
7. **Shop depth.** Shopfronts stand 0.6 m proud of the footprint (sunshade to 1.15 m), and the interior is a printed back wall in that 0.6 m.
   - This works without touching the building mesh. A deeper interior needs the ground-floor wall to be cut at shop bays in `AddWalls`. A later option is an interior-cubemap (parallax) material on the back panel.
   - `clearance.py` already trims footprints to the road edge + 30 cm. With the 1.15 m sunshade, keep shopfronts only where the trimmed edge is ≥ 1.2 m from the road surface, or drop the sunshade on tight streets (a variant without it is trivial to add).

## Instancing and draw counts
- **One HISM per (mesh, material-variant set) per chunk**, using the existing chunk grid that `SM_Buildings_<chunk>` and vegetation already use: `ISM_<species>` per chunk in `ProjectAImportWorldCommandlet.cpp`. Each component is one draw per material slot per LOD/view, so the cost is about components x slots, not instances.
  - Typical numbers: a dense chunk might hold 300 buildings, giving 900 windows, 200 shopfronts, 200 signs, 250 AC units, 150 tanks and 900 parapet segments. That is still about 40 HISM components (one per piece type present). At about 3 material slots on average, that is about 120 draws before culling, against tens of thousands without instancing.
- **Material variants without more components.** Paint colour, metal colour and shutter finish are material-instance choices in this kit, so they would multiply components. Instead, use one material per slot family and pass the variant through **per-instance custom data**:
  - `PerInstanceCustomData[0]` = paint colour index (lerp across a small palette texture or array);
  - `[1]` = metal colour index;
  - `[2]` = shutter variant;
  - `[3]` = sign cell (the Sign UVs could then be remapped in the material, which would collapse the 8 sign meshes to 1);
  - `[4]` = random U offset for the tiling textures.
  The textures already ship each variant as its own BC map. For the custom-data route, pack the plaster colours as a greyscale "dirt and detail" map multiplied by a tint, which is the approach `M_Building` already uses with the stucco photo.
- **Slot count.** The worst pieces use 6–7 slots (shopfronts: Paint, Concrete, Metal, Shutter, Props, Glass, Palette, Light).
  - A future pass can merge Palette, Props, Glass and Light into one atlas material with emissive driven by a mask channel. That would cut the shopfront to 4 slots.
  - Small parts (pipes, tanks, dishes) are already mostly 1–2 slots.
- **Culling and LOD.**
  - Set the HISM cull distance by size class: about 60 m for pipes, meters, tube brackets and dishes; about 120 m for windows, AC units and signs; about 250 m for shopfronts, parapets, tanks and the mumty.
  - The building mesh plus the painted-window material already reads well beyond those distances, so far LODs can simply be dropped.
  - Enable Nanite for the shopfront, window and balcony meshes; the grilles are the triangle-heavy part. Leave tiny props as regular HISM.
  - With World Partition, putting the components on the chunk actors means they stream with the buildings.
- **Collision.** Only shopfront plinth and step, balcony slabs and the mumty need simple box collision for gameplay. Everything else gets `NoCollision`. The building hull already blocks the car.
- **Shadows.** Disable dynamic shadow casting on grilles beyond about 40 m (`bCastDynamicShadow` per HISM, or a shadow cull distance); Lumen and VSM cost scales with thin-bar overdraw.

## Triangle counts
These are measured from the built meshes and are also in the manifest. Budgets: < 5 000 for a shopfront bay, < 2 000 for everything else. All pieces are within budget.

| piece | tris | piece | tris |
|---|---|---|---|
| Shop_Shutter_Closed | 252 | Window_1p2_Bars | 346 |
| Shop_Shutter_Half | 238 | Window_1p2_Diamond | 454 |
| Shop_Shutter_Open | 996 | Window_1p5_Scroll | 1 426 |
| Sign_Flex_A–D | 158 each | Window_1p5_Box | 640 |
| Sign_Paint_A–D | 32 each | Window_1p8_Bars | 418 |
| TubeLight_Bracket | 142 | Window_0p6_Louvre | 284 |
| Balcony_Grille_3m | 1 767 | Ventilator_Jali | 166 |
| Balcony_Parapet_3m | 299 | Chajja_3m | 16 |
| Roof_Parapet_3m / _1m | 24 | Roof_Parapet_Jali_3m | 140 |
| Roof_Tank_1000L | 1 076 | Roof_Tank_500L_Stand | 1 268 |
| Roof_Mumty | 196 | Roof_Mumty_Tank | 1 456 |
| Roof_DishCluster | 632 | Roof_Clothesline | 280 |
| Wall_AC_Outdoor | 216 | Wall_AC_Caged | 588 |
| Wall_Drainpipe_3p2m / Top / Shoe | 104 / 168 / 64 | Wall_MeterCluster | 294 |
| Wall_Dish | 254 | Entrance_Canopy / Steps_Ramp | 94 / 120 |

The manifest holds the exact current numbers.
