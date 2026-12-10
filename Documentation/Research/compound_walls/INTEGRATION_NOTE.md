# Compound walls and gates: integration note (proposal, not implemented)

Kit: `Game/Art/CompoundWalls/` (32 FBX, `compound_walls_manifest.json`, `CompoundWalls_Kit.blend`, `Textures/`).
Builder: `Tools/blender_scripts/build_compound_walls.py` (+ `cw_textures.py`, `cw_geom.py`, `cw_pieces.py`, `cw_preview.py`).
Previews: `contact_sheet.png`, `street_street.png`, `street_gate.png`, `street_institutional.png` in this folder.
All pieces are **designed** (generic Chennai types), not surveyed from real walls.

## Piece convention
- 1 Blender unit = 1 m. FBX exported like the landmarks: global_scale 1, forward -Y, up Z, winding reversed.
- Origin at ground level at the **start** of the piece. The piece runs along +X from 0 to `snap_length_m`. The boundary line is y = 0 (the wall's centre line).
- The street face looks toward **-Y in Blender**. The FBX Y mirror puts it at **+Y in Unreal**.
- Chain rule: `next_origin = origin + snap_length_m * dir`. Typical run: Pillar (0.38) + Wall 2 m + Pillar + ... Fillers (1 m and 0.5 m) absorb the remainder.
- Gate pieces span the clear opening (3.5 m vehicle, 1.0 m pedestrian) between two `SM_CW_Pillar_Gate` (0.45 m). Leaves swing inward (into the compound).
- Masonry goes 0.15 m below ground, so small terrain slopes do not show gaps.
- Extras:
  - Kolam: origin at its centre; place about 1 m in front of the gate centre.
  - Meter box and number plaque: back face at y = 0; offset them by half the wall or pillar thickness (0.115 m / 0.19-0.225 m) toward the street.

## Placement along plot boundaries
1. **Source outlines**, in this order of preference:
   - (a) OSM `landuse=residential` / plot polygons where they exist (rare in Chennai);
   - (b) otherwise a synthetic plot per building: take the OSM / Overture building footprint, find the nearest road edge (after `clearance.py` trimming), and build the plot as the footprint buffered by 1.5-3 m, extended toward the road to a setback line 0.3-0.5 m inside the road edge;
   - (c) clip neighbouring plots against each other with a Voronoi split, so adjacent compounds share one wall line.
2. **Front edge**: the plot edge whose outward normal points most directly at the nearest road. This edge gets the gate and the best-finished wall. Side and rear edges get cheaper styles (brick or block, no grille), or nothing where they are not visible from a road.
3. **Segmenting**:
   - Walk each edge polyline. Put a pillar at every corner, then fill each straight run with 2 m segments plus pillars. Close the remainder with a 1 m and/or 0.5 m filler, and scale the last filler by up to ±10 % in X rather than leave a gap.
   - Corners turn on a pillar, so no mitring is needed.
   - On slopes, keep pieces vertical and drop each one to the terrain height at its start. The 0.15 m buried skirt hides steps under about 12 cm per segment; for steeper runs, step the wall.
4. **Gate**:
   - On the front edge, put the vehicle gate at the point closest to the building's main entrance. The building centroid projected onto the edge is enough. Keep it at least 1 m from a corner.
   - Add a pedestrian gate next to it on about 40 % of houses.
   - The gate faces the nearest road segment. Choose closed or half-open per instance (seeded); about 20 % half-open.
   - Add a kolam in front of about 30 % of residential gates, and a meter box on the gate pillar's wall side on about 60 %.
5. **Style by zone** (seeded per plot, from `zones.json` / landuse):
   - residential: plastered (about 60 %, colour picked from the 5 paints) or low wall with grille (about 30 %); gate A/B/C
   - vacant or under-construction plot (no building in the footprint): exposed brick (stepped variant about 30 %) or concrete block, usually no gate
   - institutional, industrial, school, government: tall 2.4 m wall with tall pillars; glass top for industrial and older institutions, barbed wire for utilities
   - commercial frontage: usually no compound wall (shops open onto the road), so skip it
   - keep-real zones and landmarks: none unless OSM has `barrier=wall`; then follow that way exactly.
   - OSM `barrier=wall|fence|gate` ways, where present, override the synthetic boundary.
6. Output a per-tile JSON like `landmark_models.json`, with entries `{piece, x, y, yaw, slot_variants, u_offset}`.

## Importer changes needed (Unreal side)
- New script `Game/Scripts/place_compound_walls.py` (run like `landmarks.ps1`, after `import.ps1`). It imports the FBX once into `/Game/CompoundWalls` with the landmark options (no materials, no vertex colours, generate collision). Simple box collision is enough for walls; gates should get a custom convex hull or plain box.
- Textures:
  - Import the PNGs from `Textures/`.
  - BC as sRGB; N with `TC_NORMALMAP` and `flip_green_channel=True` (OpenGL normals, same as the Poly Haven handling); ORM as `TC_MASKS`, not sRGB.
  - The non-power-of-two warning does not apply: all wall textures are 2048×1024, metal 512×1024.
- Materials: one master material per family (plaster, brick, block, metal, palette) with BC/N/ORM parameters, plus material instances per colour variant (`MI_CW_Paint_Cream` etc.). Two extra master features are recommended:
  - a `PerInstanceRandom`-driven U offset, in multiples of 0.25. Textures repeat seamlessly in U, so this breaks the repetition between identical segments;
  - a metallic scalar for the silver gate paint.
- Kolam: translucent (or masked with dither) unlit-ish ground material using the BC alpha. Set its Z bias or a small offset to avoid z-fighting.
- Use HISM / ISM per (mesh, material-variant) combination. One street of a few hundred pieces collapses to a few dozen draw calls. Per-instance colour could later replace the per-variant MIs, via a custom primitive data index into the 5 paint BCs or a texture array.
- Orientation check: verify once in the editor that the street face lands at +Y and that faces are not inverted (winding follows the landmark convention, but this kit has not been imported yet). If the face is wrong, rotate yaw by 180° in the placer rather than re-exporting.
- LOD: walls are 120-1,500 triangles and gates 760-3,770, so auto-LOD with 2 levels is enough. Grilles and gate bars should drop to a masked card at about 60 m. That card is not yet made.
