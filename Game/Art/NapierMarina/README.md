# Napier–Marina slice

A hand-designed 2 km² piece of Project A, built element by element in Blender and finished to the highest standard before
anything else in the map is touched. The generated map (`L_chn_mah_proto`) is left as it is; this slice gets its own level,
`L_NapierMarina`, which starts empty.

## Area

1.4 km x 1.4 km, Unreal coordinates (X east, Y south, metres; world origin E 4020000, N 2780000, EPSG:7755):

| | Unreal X / Y (m) | EPSG:7755 E / N |
|---|---|---|
| west / east | X 10200 to 11600 | E 4030200 to 4031600 |
| north / south | Y -27250 to -25850 | N 2807250 to 2805850 |

Covers Napier Bridge and the Cooum mouth, the War Memorial, Kamarajar Salai (Marina) south to Presidency College, the beach and
sea, Chepauk Palace and Wallajah Road.

## Workflow (every element)

1. Gather references: open street-level photos (Mapillary, CC BY-SA), Wikimedia Commons and the user's own Street View
   screenshots, used as reference only, never traced or projected onto models. Saved in `reference/<element>/` with a
   `SOURCES.md` listing each photo's source and licence.
2. Design in Blender: the real layout (positions, footprints, heights) comes from the map data; every model, material and detail
   is designed. Scripts in `scripts/`, the `.blend` in `blend/`, textures (CC0 only: Poly Haven, ambientCG) in `textures/`.
3. Render and self-check: Cycles renders from fixed cameras (overview, eye level, close-up) into `renders/<element>/`; fix what
   looks wrong before showing anything.
4. **User approval**: nothing goes into Unreal until the user approves the renders.
5. Import into `L_NapierMarina`, screenshot in the game, compare with the renders and references.

## Elements (in order)

1. Ground: terrain, coastline, Cooum river banks
2. Napier Bridge and approach ramps
3. Kamarajar Salai (Marina road), promenade, kerbs, medians
4. Beach and sea
5. Landmarks: War Memorial, Chepauk Palace, Presidency College, Senate House
6. Ordinary buildings
7. Trees, street furniture, lighting, polish

## Interpretation (2026-11-27)

The slice is an interpretation of Chennai in the way Forza Horizon 4 interprets Britain: recognisably real where it matters,
designed for looks everywhere else.

| Kept real (map data + photos) | Free to design |
|---|---|
| Famous landmarks: Napier Bridge, War Memorial, Chepauk Palace, Presidency College, Senate House (position and design) | Ordinary buildings: footprints, heights and styles need not match the map |
| Main roads: Kamarajar Salai, Wallajah Road, the bridge approaches | Side streets and compound lanes: may be redrawn, merged or dropped |
| Coastline, beach, sea and the Cooum (elements 1 and 4) | Filler areas between landmarks: may be condensed and dressed |

Designed pieces and free BlendKit assets (Royalty Free licence) may be used for buildings, props and dressing. Each BlendKit
asset is logged in `textures/SOURCES.md` (name, author, licence, URL) and ships only cooked inside the Unreal build. Downloads go
to `blendkit/`. Everything must still read clearly as Chennai.

## Rules

- No BeamNG assets, no EOX imagery, nothing extracted from other games.
- Textures CC0 only, except free BlendKit assets (Royalty Free) as above; photo references are for looking at, not for use as
  textures.
