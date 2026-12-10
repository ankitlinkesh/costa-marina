# Element 3: roads, design decisions

Built by `scripts/03_roads_layout.py` (2D layout, system Python) -> `data/03_roads/layout.json` + `plan_*.png`, then
`scripts/03_roads_build.py` (Blender) -> `blend/03_roads.blend`; renders by `scripts/03_roads_render.py`. Junction engine in
`scripts/03_roads_geom.py`. Real skeleton = OSM centrelines (`data/01_ground/roads_ref.json`); every width, lane, median, kerb
return, crossing and marking below is designed. References: `reference/03_roads/` (looked at only).

## Method
- Each road is an **alignment** (smoothed centreline, 0.25 m) with a cross-section that varies along s: median width between
  the median kerb faces, left/right carriageway widths, footpath widths, kerb and footpath types. India drives on the left: the
  left carriageway of an alignment carries the +s traffic.
- Each **junction** is designed as a whole: arms sorted around the node, a circular kerb return (fillet tangent to both kerb
  lines) per corner with its own radius, each arm cut back to its mouth, one junction surface (mouths + returns) meshed by
  constrained Delaunay. Kerb lines are chained into continuous runs (road on the left), so kerb units never stop at a
  chunk border and never overlap.
- Medians end in bullnoses set back behind the crossings; closed kerb runs without footpath are traffic islands (soil infill).
- Zebra crossings: 4.0 m wide, 0.5 m stripes / 0.5 m gaps, starting 1.0 m past the mouth, stripes only on carriageway; kerbs
  drop to 22 mm under them with 1 m transition units, footpaths ramp down (1.8 m). Stop lines 0.30 m, 1.2 m behind the
  crossing, only across approach lanes; lane lines solid for the last 15 m. Give-way: double dashed line.

## Roads (widths in m)
| alignment | road | section |
|---|---|---|
| K | Kamarajar Salai (Marina road), south seam -> slice edge (636 m) | 3+3 lanes; E (SB) 9.75 at the seam -> 10.5 by s=80, W (NB) 10.5; median 4.733 (bridge) -> 3.6 by s=70; footpaths 3.4 at the seam, W 3.0 cement tiles, E 3.4 tiles -> 6.0 granite promenade south of Wallajah Rd (s>432) with two dark granite bands; E kerb granite, W + median kerbs painted black/white |
| R | Rajaji Salai, north seam -> War Memorial split (308 m) | 3+3 lanes at the seam (W 10.5 NB, E 9.75 SB) -> 2+2 (7.5) by s=130; median 4.733 -> 4.0 -> 6.0 at the split; footpaths 3.4 -> 2.5 |
| VARUNA | Varuna Salai | two-way 9.5, 1+1, footpaths 2.0 |
| SIVA | Swami Sivananda Salai, west edge -> K | dual 2x6.5 (2+2), median 2.5, footpaths 2.5, yellow edge lines; canal bridge s 401-418 |
| WALL | Wallajah Road, west edge -> K (Anna Square) | dual 2x7.0 (2+2), median follows the real carriageway separation (3.5-11 m, ~9.5 at the canal), footpaths 3.0 cement tiles with a yellow tactile row, yellow edge lines (as in roads_12..17); canal bridge s 191-221 |
| VHR / ADAMS | Victoria Hostel Road / Adams Street | two-way 7.2, footpaths 1.8 (VHR canal side 1.2); VHR shifted 3.5 m west of the OSM line, which runs on the canal bank edge |
| RES1 / RES2 / SVC_E | residential links, port access road | two-way 6.0-7.0, plain kerbs, footpaths 1.5 |
| RNB, RNE, L9, RSB, SL | War Memorial rotary (clockwise one-way loop) | 7.5 (SL 7.0), 2 lanes; island side 1.5 m paved verge, outer side 2.5 m footpath |
| MU / MW / ME | Muthuswamy Road (dual 2x7.0, median 2.0) splitting into one-way legs | |
| RNORTH / RN1 / RSN | Rajaji Salai north of the memorial (dual 2x7.5, median 2.0) splitting into one-way legs | |
| minor lanes | every other OSM service / residential way in the slice (compounds) | plain asphalt 3.6 / 5.0, no kerbs or markings, merged per 350 m tile into one surface, stopping at the back of the designed footpaths |

## Junctions
| junction | design |
|---|---|
| South seam crossing (K s 0.5-4.5) | element 2 tapers its kerbs, footpaths and median flush at the ramp ends; those become the dropped kerbs of a signalised zebra right at the ramp end. SB stop line on the bridge approach (bridge s -84.9..-84.6, clear of its lane dashes), NB stop line at K s 5.7 |
| J_SIVA (Sivananda Salai, T, signals) | returns NW 6 m (limited by the seam 10 m away), SW 9 m; full median opening (right turns both ways); crossings on Sivananda and on K south; Sivananda median nose behind its crossing |
| J_WALL (Anna Square, T, signals) | returns 12 m both; median opening; crossings on Wallajah and K south (the subway serves the north side); east side kerb continuous, footpath widens into the promenade |
| North seam crossing (R s 0.5-4.5) | same as the south seam |
| J_VARUNA (T, signals) | returns 12 / 14 m; R median continuous (left in / left out only, as the OSM links imply); crossing on Varuna |
| J_WALLW (crossroads, signals) | Victoria Hostel Rd (S) and Adams St (N) aligned into one crossroads just west of the canal bridge (OSM has them 12 m apart); returns 7 m, NE 4 m (canal); crossings on both side roads; median opening |
| J_RES2, J_RES1_SIVA, J_ADAMS_RES1, J_ADAMS_SIVA | priority T-junctions, returns 5-6 m; through medians where the side road is minor |
| War Memorial rotary | clockwise one-way loop round the memorial island (island interior left to element 5; 1.5 m verge only). J_RSPLIT/J_MS/J_RNS: dual roads split into one-way legs with the median running into the gore island. J_SW / J_N / J_NE / J_E entries give way to circulating traffic (double dashed lines); crossings on the west and east approaches (RNB, RSB), on Muthuswamy (MW) and ME. Wedge island south of the south link: kerbed soil island |

## Heights
- Road surface = smoothed upper envelope of the element-1 ground across the carriageway + 12 mm, crowned 2 % per carriageway,
  camber faded to flat within 12 m of junction mouths; junction surfaces blend the arms' mouth rows (exact at the mouths).
  Never under the ground (+8-10 mm minimum).
- Within 12 m of each bridge seam the surface blends into ground + 12 mm sampled exactly like element 2 (0.25 m lattice in the
  bridge frame), so the first asphalt row coincides with the bridge's last row; edges / kerb lines / median at the seam use the
  bridge's t positions (E kerb face t = 12.304, W -12.679, median faces 2.554 / -2.179).
- Kerb reveal 0.18 (outer), 0.20 (medians, islands), dropped 22 mm; footpaths at kerb height + 2 % crossfall; footpath backs
  lifted where the ground behind is higher (never buried); 0.10 m concrete edging + skirt into the ground.
- Canal bridges (Wallajah, Sivananda): RCC deck under the full width with painted parapets (0.3 m, 0.95 m above the footpath).

## Modules (instanced; transforms also in `data/03_roads/instances.json`)
Precast kerb units 0.30 m wide, 1.0 m on straights / 0.5 m on curves (radius < 30 m), 3 mm joints, variants full / dropped /
transition (mirrored for rising), paint black / white alternating per unit, plain concrete, granite; +-2.5 mm jitter per unit.
Gully gratings (0.70 x 0.45, in holes left in the asphalt, at both edges of every carriageway every 24 m), round cast-iron
manhole covers in the lanes (~68 m), square RCC inspection covers in the footpaths (~27 m).

## Materials (CC0, procedural masks)
Asphalt: element-2 base (Poly Haven asphalt_02, same world mapping, so the seam is invisible) + layers fading in 2-15 m from
the seams: resurfacing panels, wheel-path rubber, dust off the tracks, oil line and drips (more near junction approaches),
lane-aligned patch repairs with tar borders, trench reinstatements, hairline cracks at real scale (1-5 mm: lane-joint,
transverse thermal, alligator in wheel paths), sealed cracks, kerb-side sand drifts and water stain. Markings: worn
thermoplastic (white / TN yellow) with tyre wear. Footpaths: square_concrete_pavers (0.3 m chequered cement tiles),
granite_tile_04 promenade, per-tile tint, broken tiles, stains, sand in joints. Kerbs: painted concrete with chips, splash,
tyre scuffs, road film. Median: park_dirt + sparse_grass.
