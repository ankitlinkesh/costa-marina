# Art direction

Built from the five mood references supplied by the project owner (`Documentation/ArtReference/`, git-ignored, reference only: see the licensing doc). We take **light, atmosphere, density and road craft** from them, never their content.

## What each reference sets

| Ref | Image | Target for Project A | Where it applies first |
|---|---|---|---|
| ref01 | Curving coastal road at golden hour: palms, rock seawall, warm haze over a high-rise skyline | **The signature shot.** Low warm sun, long shadows, glossy asphalt with crisp yellow/white markings, palms lining the road, a rock-armour seawall against a calm sea | Marina Beach / Kamarajar Salai and the East Coast Road |
| ref02 | Aerial city in golden haze: river, flyovers, mixed towers and low-rise | Aerial perspective: distance fades into warm haze, mixed-height urban fabric, elevated roads crossing a river | Chennai skyline from the Adyar / Kotturpuram bridges |
| ref03 | Car parked on a lakeshore, soft overcast light, mountain behind | Soft, low-contrast overcast lighting; leaf and petal litter on dirt; grounded car contact shadows | Monsoon and overcast weather presets; Ooty/Coonoor lakes later |
| ref04 | Chase camera at sunset, dramatic clouds, motion blur, dry grass verges | Driving camera feel: speed-scaled motion blur and FOV, volumetric backlit clouds, sun flare, dry grass shoulders | Chase-camera tuning; ECR open stretches |
| ref05 | Aerial forest hairpins with dappled shade, guardrails, painted chevrons | Dense canopy with dappled light on the road, worn asphalt with skid marks, guardrails, hairpin chevrons | Ghat roads (Nilgiris) in phase 1; tree-lined OMR/ECR stretches now |

## Lighting and atmosphere (UE 5.8)
- Sky Atmosphere + Volumetric Clouds + Exponential Height Fog with volumetric fog. Warm Mie scattering for coastal haze.
- Time of day: the hero preset sits at sun elevation 6–12°. Golden hour on the east coast is sunrise over the sea, the natural "postcard" for ECR. Sunset light comes from inland and backlights the Chennai skyline.
- Lumen GI/reflections. Physically based exposure, with manual EV ranges per preset so golden hour doesn't auto-correct to grey.
- Colour grading: warm highlights, slightly teal shadows. Keep it subtle; no orange filter.

## Roads (biggest visual payoff, matches ref01/ref05)
- Layered material: base asphalt (new / worn / patched) + runtime-virtual-texture blend into the terrain at the edges + decals (tyre marks, oil, cracks, potholes on village roads).
- Indian road markings: centre and lane lines in white, edge lines and no-overtaking lines in yellow, plus zebra crossings, rumble strips and chevrons. Dimensions to follow the IRC road-marking code; check the standard before modelling.
- Kerbs, medians with planting (as in ref01), metal-beam guardrails, reflective studs, sign gantries.

## Vegetation and coast
- PCG rules from OSM land cover:
  - coconut palms along the coast and ECR
  - neem, rain trees and gulmohar in the city
  - casuarina belts on the shore
  - paddy and scrub inland
- Nanite foliage where supported, with wind animation.
- Seawall rock armour where OSM marks `man_made=breakwater` or `groyne`. Sand beach where land cover says `beach_sand`.

## Vehicles
Original designs only, with no real brands, badges or silhouettes copied from licensed cars. Priorities: paint shader with clearcoat and flakes, proper headlight and taillight emissive at dusk, and tyre and suspension contact that reads well in the chase camera (ref04).

## Performance guardrails
The target is the RTX 5070 Laptop (8 GB) at 60 fps at 1080p High. Every visual feature gets a scalability path, and profiling decides the defaults.
