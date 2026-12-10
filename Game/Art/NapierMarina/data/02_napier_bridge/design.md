# Element 2: Napier Bridge, design dimensions

Built by `scripts/02_bridge_build.py`; every number below is a constant in that script. Real facts come from
Wikipedia (Napier Bridge) and the plaque photo `reference/02_napier_bridge/napier_21.jpg`; proportions and details come from the
reference photos (see `reference/02_napier_bridge/SOURCES.md`). Measurements marked "est." were judged from photos.

## Real bridge (what the design follows)
- Cast-iron lattice bridge 1869, iron girders 1909, reconstructed 1941-43 in concrete (plaque: "Reconstructed 1941-43",
  Gannon Dunkerley & Co.); a second, parallel bridge on the west side added in 1999; total length 138 m, six spans.
- Each carriageway is a separate deck with a **bowstring (tied) arch over every span on both sides**: a deep main rib, a lighter
  inner rib under it, six vertical posts per span joining the ribs to the deck, adjacent arch feet meeting in a block over each pier.
  This row of white arches is the famous "arched motif"; the low concrete balustrade (chamfered square balusters, posts every
  ~2.5 m) runs along the deck edges, outside the arches.
- Painted white until the early 2020s; LED lighting 2010 (464 fittings, "floating bridge" effect); chessboard paint in 2022 for
  the Chess Olympiad (photos napier_04..19). **This model uses the white scheme** (see decisions in the report).
- Under the deck: short pier walls with white-painted caps, the deck reads as a dark band (napier_01, napier_22, napier_23).
- Light poles with single curved arms stand along the bridge (napier_24, pre-2022); fittings hang under the arch crowns
  (napier_09) and small uplighters / junction boxes sit at the post feet (cooum_15, napier_10).

## Alignment (from OSM bridge ways in `data/01_ground/roads_ref.json`)
- Ways RS-24888589 (east, southbound) and RS-28295242 (west, northbound): straight, parallel, 154.4 m long, bearing 13.3 deg
  east of north, centrelines 14.86 m apart.
- Bridge frame: origin C = (590.687, 704.844) Blender m (centre of both ways), axis u = (0.23121, 0.97290), n = (0.97290, -0.23121)
  (east). s = along u (north +), t = along n. Carriageway centrelines t = +7.429 (E, 1943 deck) and -7.429 (W, 1999 deck).
- River (Cooum, level 0.0 m) spans s = -71.5 .. +73.5 (bank crest skewed ~8 deg to the bridge).

## Spans, piers, abutments
- Abutment bearing lines s = -66.9 and +71.9: **138.8 m, 6 spans of 23.13 m** (real: 138 m, 6 spans).
- Expansion joints at every pier and at both abutments (7 lines): s = -66.9, -43.77, -20.63, 2.50, 25.63, 48.77, 71.90.
- Piers: wall piers with semicircular cutwater ends (1.3 m thick at top, 1:30 batter), one per deck, under each joint; footing
  below the bed (-3.3 m). Pier caps 1.9 m x (carriageway + 2.9 m) x 0.8 m, chamfered, painted white.
- Bearings: elastomeric pads on concrete pedestals, 2 per girder per joint (0.20 m pedestal + pad).
- Abutments: front wall 1.5 m deep across the full 31.2 m width, front face 0.9 m beyond the bearing line, standing in the
  revetment slope; U wing walls 0.7 m thick, 7.4 m long, down to -3.3 m.

## Deck cross-section (per carriageway, from carriageway edge)
| part | E deck (1943) | W deck (1999) |
|---|---|---|
| carriageway | 9.75 m, 3 lanes x 3.25 m | 10.5 m, 3 lanes x 3.5 m |
| crossfall | 2.5 % both ways from the centre | same |
| kerb (painted black/white, 1.0 m blocks) | 0.25 m high, 0.34 m band | same |
| arch plinth band | 1.10 m wide at +0.25 m; arch rib centred 0.55 m from the kerb face | same |
| outer side | upstand 0.20 m (top +0.40), footpath 1.50 m at +0.20, balustrade base 0.30 m wide at +0.45 | same |
| inner side | strip 0.45 m, balustrade base 0.30 m; 1.03 m open gap between the two decks | same |
| balustrade | 0.75 m above its base (1.0 m above footpath), posts 0.30 m every 2.5 m (approx.), 8 balusters per bay | same |
| deck slab | 0.40 m below the kerb edge, edge girders (bowstring ties) 0.9 m wide, 1.25 m deep; cross girders 0.35 m wide under every post | same |
| outer cantilever | fascia 1.0 m deep (+0.45 to -0.55) | same |
| total width | 15.86 m | 16.73 m |

## Arches (one module, instanced 24x: 6 spans x 4 arch lines)
- Main rib: parabola springing 0.55 m in from each joint at +0.75 m, centreline rise 5.0 m (top of rib 6.2 m above the plinth),
  section 0.62 m wide x 0.85 m deep at the crown, haunched to 1.15 m at the feet, 4 cm chamfers.
- Inner rib: springing 1.0 m in, centreline rise 3.5 m, section 0.42 x 0.38 m.
- Posts: 6 per span at 0.12 / 0.272 / 0.424 / 0.576 / 0.728 / 0.88 of the span, 0.40 x 0.44 m.
- Foot blocks 1.23 m long, 0.84 m wide, 1.6 m high at every joint (two halves with the joint between).
- LED cable conduits along both upper edges of the main rib (napier_10).
- End pylons where each arch line starts (8): 1.1 m base, 0.95 m shaft with corner pilasters and recessed panels, cornice, 2.75 m tall.
  Outer corner pylons with plaque at the ends of the outer balustrades (4), s = +/-77.6.

## Vertical profile and approach ramps
- Designed centreline z(s) = linear between the ground at the ramp ends + 1.6 m * (1 - (s/86)^2)^2: zero grade at the ramp
  ends, max grade 2.9 %, crown 4.92 m (ends 3.36 S / 3.28 N; edge-girder soffit 2.05 m at the abutments to 3.54 m at mid-span, water 0.0).
- Ramp ends at s = +/-86 m (9 m past the OSM bridge-way ends, on element 1's graded road strips).
- Ramp blend: over the last 8 m the designed surface blends into the actual terrain mesh height (ray-cast on the element-1 tiles),
  kerbs, footpaths and medians taper to flush over the last 4 m, and the last 0.4 m dips 5 cm below the ground, so the road
  surface meets the graded strip with no step and no exposed edge. Wing walls and fascias run below ground.
- On land between the abutments and the ramp ends: one approach slab across both carriageways with a kerbed 4.0 m soil median (sparse grass).

## Road surface and markings
- Asphalt: separate sheet per carriageway, 0.25 m x 0.5 m grid, flush to the kerb faces; holes for expansion joints and gullies.
- Markings (thermoplastic, 3 mm proud): lane lines 0.12 m, 3.0 m dash / 5.0 m gap; edge lines 0.18 m, solid, 0.35 m from the kerbs;
  broken at the expansion joints.
- Expansion joints: strip seal, two 0.10 m steel edge beams with a 0.06 m recessed rubber gland, bolt heads every 0.3 m.

## Drainage
- Gullies with cast-iron grates (0.6 x 0.25 m) at both kerbs at 0.2 / 0.5 / 0.8 of every span (72), each with a 0.15 m cast-iron
  spout dropping 0.7 m below the slab soffit beside the edge girder.

## Lighting
- Light poles (14): 10 m octagonal steel poles with one curved arm (2.3 m reach) and LED head, on the outer footpaths at every joint
  (napier_24).
- Crown fittings (24): LED flood under each main-rib crown. Uplighters (144): small fittings at the foot of every arch post.

## Dressing and weathering (render detail)
- LED power cable along every arch plinth (clipped every 0.8 m) and up post 4 to the rib; junction box at post 2 of every arch (24).
- Weed/grass tufts in the gutters (balustrade foot, upstand foot, kerb lines): 313, clustered, render dressing (optional for export).
- Materials (procedural masks, CC0 textures): white paint over concrete with chips at edges (bevel-normal edge mask), occlusion
  grime, rain streaks and wash bands on vertical faces, soot on undersides, road splash at the foot of arches/pylons, dust on the
  plinth tops; raw concrete with tide zone (crisp high-water line ~0.9 m), algae band, wet zone, efflorescence and rust runs under
  the joints/bearings, black mould on soffits; asphalt with wheel-path polish, oil line, square patch repairs, beach sand along the
  kerbs; worn thermoplastic markings; rusty strip-seal joints with bolt heads.

## Checks (data/02_napier_bridge/build_report.json)
- Ramp ends: asphalt = ground + 0.012 m at s = +/-86 m on both carriageways, then dips 5 cm below ground in the last 0.4 m.
- Approach road surface 0.01 .. 2.95 m above the ground everywhere on land (never below it).
- Closed (manifold) meshes for all structure; open sheets only for asphalt, markings, weeds and the spout pipes.
- 1044 objects, ~0.74 M triangles rendered (instances counted).

## Cameras (renders/02_napier_bridge/)
(a) CAM_a_wide_rivermouth: south bank downstream (east), eye level. (b) CAM_b_driver_deck: W deck, northbound left lane, 1.22 m.
(c) CAM_c_ramp_joint: on the graded road 10.5 m south of the ramp end, eye level. (d) CAM_d_riverbank_arches: north bank revetment
crest east of the bridge. (e) CAM_e_railing_closeup: E deck outer footpath. (f) CAM_f_pier_waterline: from the water beside pier 2 (E),
exposure +2.6 EV for the shade under the deck. Sun: Chennai, 25 Nov, 11:00 IST (azimuth 157.5, elevation 53.7).
