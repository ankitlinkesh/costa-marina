# Visual realism in GTA V/VI and Forza Horizon 4/5/6, and what transfers to Project A (UE 5.8)

Research date: 2026-11-23. All sources are public. Labels used below: **[DEV]** means the studio or a named developer said it. **[ANALYST]** means Digital Foundry, the press or a third-party technical analysis. **[INFERENCE]** means my own reasoning, with no source behind it. Several Digital Foundry (DF) findings reached me only through secondary write-ups, because I could not open DF's own videos or articles. Those are marked "via secondary".

## Key Question 1: What have Playground Games and Rockstar said publicly about lighting, sky capture, materials and weather?

### Takeaway
Playground has been open about one technique for a decade: real HDR time-lapse skies captured on location. These skies are projected into the game, and in FH3 they drive the lighting and weather. FH3 and FH5 also used photogrammetry for trees, rocks and terrain, and FH6 (PC, 2026) adds ray-traced GI and reflections. Rockstar has said little about rendering tech. Its public statements, mostly in November 2026 press for GTA VI, are about authorship: researching real places, giving every building an imagined owner, small "lived-in" storytelling details, more localised and persistent weather, and higher-fidelity NPCs.

### Cited Findings
**Playground Games / Forza Horizon**
- [DEV] FH3 (June 2016): Playground built a custom HDR camera rig and spent days in Australia shooting the sky from night through midday sun, with the rig adjusting exposure and lens filters for each time of day. Art director Benjamin Penrose said the sky images were fed into the dynamic weather system first built for FH2, which treats them as a new data input. Storm clouds forming on the horizon in the captured skies drive in-game rainfall. — [Game Developer, 23 Jun 2016](https://gamedeveloper.com/business/importing-real-australian-skies-into-i-forza-horizon-3-i-)
- [DEV] FH3: the art team also photographed trees, rocks and cliffs in the Australian bush and imported them into the game with a photogrammetry-like process. — [Game Developer, 23 Jun 2016](https://gamedeveloper.com/business/importing-real-australian-skies-into-i-forza-horizon-3-i-); see also [GamingBolt on FH3 photogrammetry](https://gamingbolt.com/forza-horizon-3-developer-discusses-photogrammetry-the-new-technique-they-used-to-make-the-game-look-realistic)
- [DEV] GDC 2017 talk "Shoot for the Sky: The Ambitious HDR Time-Lapse Skies of Forza Horizon 3" by lead lighting artist Jamie Wood. It covers shooting high-resolution 24-hour HDR time-lapse photography on location with a custom rig, then projecting the evolving sky captures into the game. — [GDC Vault](https://gdcvault.com/play/1024091/contactUs)
- [ANALYST, secondary summary] Coverage of the FH3 capture reports a 12K HDR rig and about 30 complete 24-hour periods shot over an Australian summer. It also reports that FH3 used voxel-based GI that relies on the HDR sky to compute light bounce, and that the time-lapse approach made in-game days longer than in FH2. Sources disagree on how long the shoot lasted. — [Windows Central](https://www.windowscentral.com/australian-sky-forza-horizon-3-real-one-created-12k-hrd-camera); [MSPowerUser](https://mspoweruser.com/playground-games-details-captured-forza-horizon-3s-sky); [Microsoft UK Stories, 13 Sep 2016](https://ukstories.microsoft.com/2016/09/13/forza-3-horizon/)
- [DEV] FH5 (Mexico, 2021), from senior lighting artist Adan Currey in a Forza video:
  - "We have three cameras that can take a third of the sky each." Each camera takes an 8K image, and the three are stitched into sky domes of up to 12K.
  - Each camera takes "a refracted shot of the sky", which preserves the full dynamic range.
  - The cameras shoot every 30 seconds, which is 2,880 frames a day. Over 400 hours of capture produced more than 48,000 images and about 75 TB of data.
  - Only the best captures are used. The drives were shipped physically from Mexico to the UK.
  - [TweakTown, 4 Jul 2021, citing the official Forza video](https://www.tweaktown.com/news/80373/forza-horizon-5s-skies-48-000-8k-image-captures-worth-75tb-of-data/index.html); [VGC article on the FH5 skies](https://videogameschronicle.com/news/forza-horizon-5s-art-team-explains-how-it-got-the-skies-to-look-so-realistic) (the page returned 403 when fetched)
- [DEV, via DF deep dive, secondary] For FH5, Playground sent a team to Mexico to capture as much data as possible, partly because the volcano summit gives a near edge-to-edge view of the map. — [PCInvasion](https://www.pcinvasion.com/?p=318822); [TweakTown, FH5 12K photogrammetry](https://www.tweaktown.com/news/79986/forza-horizon-5-ray-tracing-high-end-12k-photogrammetry-textures/index.html)
- [DEV] FH4 seasons (Xbox Wire, 10 Aug 2018):
  - Summer has a high midday sun, tall grasses and flowers.
  - Autumn has the most colour, ploughed muddy fields, hay bales and more frequent rain that makes roads slicker.
  - Winter has a low sun through bare trees and frost. Deep snow lies only on the higher northern ground, while the southern lowlands and beaches stay mostly clear. Motorways and Edinburgh streets are cleared of snow, and lakes freeze over.
  - Spring brings vivid colour back, the most variable weather, swollen rivers and leftover snow on the peaks.
  - [Xbox Wire](https://news.xbox.com/en-us/2018/08/10/fh4_seasons_change_everything/)
- [DEV] FH4 winter is "different levels of frost, ice, you'll get gritted roads, wet roads", not just snow. Snow and mud deform, with the deepest snow in the high north. — creative director quoted in [PC Gamer](https://www.pcgamer.com/how-temperature-puddles-and-seasonal-minutia-will-affect-forza-horizon-4s-450-cars) (article body not retrievable; quote taken from the search snippet)
- [DEV] FH6 PC (Japan; Playground post 25 Mar 2026; PC launch 19 May 2026):
  - Ray-traced reflections on cars and the environment.
  - RTGI that uses RT hardware to compute indirect lighting and occlusion in real time across the open world and on cars.
  - 4K HDR output, and DLSS 4, FSR 4/3 and XeSS 2.1 upscaling.
  - The post does not mention weather, seasons, materials or density.
  - [Forza.net](https://forza.net/news/forza-horizon-6-pc-experience)

**Rockstar / GTA**
- [DEV] GTA VI (Inven Global, 18 Nov 2026):
  - Adam Cochrane (VP Art: Environment) points to small details: flags swaying in the wind, "bin juice"/trash spilling around a dumpster, an overgrown garden at an abandoned house. Every home and business was given its own personality so places do not repeat.
  - Miriam Bellard (VP Art: Visual Development) designs a space by first imagining who lives there and how they shaped it, for example whether they hired an architect or decorated it themselves.
  - David Vallance (lead costume and inventory artist) curated shop merchandise by region, so each shop has a distinct aesthetic.
  - John Macpherson (lead director of world and population design) says the team made scouting trips to Florida to observe residents' clothing, gait, conversations and in-car music.
  - Valmor Garcia (lead technical art director, dynamic art): "We feel we've consistently elevated the visual fidelity across the entire cast, including every world NPC."
  - Alastair MacGregor (VP Audio): urban reverb is modelled, and "every convenience store refrigerator has its own distinct sound signature".
  - [Inven Global](https://www.invenglobal.com/articles/28826/gta-6-developers-share-insights-on-the-creation-of-vice-city)
- [DEV] Owen Shepherd (VP Art, Lighting and Rendering) described a re-engineered GTA VI weather system that makes conditions more localised and persistent. I only have this as a search snippet, not the full quote. — [Dazed Digital deep dive, Nov 2026](https://www.dazeddigital.com/life-culture/article/70859/1/gta-6-grand-theft-auto-vi-rockstar-exclusive-deep-dive)
- [DEV] Rob Nelson (Rockstar North co-studio head) said of the research trips, "We just went around to feel it out." Aaron Garbut told AP the team studied Miami's history and buildings and visited neighbourhoods. — [Designboom, 19 Nov 2026](https://www.designboom.com/?p=1217185)
- [DEV] Creative Bloq (19 Nov 2026) reports that Rockstar's art team builds Leonida's places, "from DIY homes to decadent mansions", around the people who live in them. — [Creative Bloq](https://www.creativebloq.com/news/rockstar-designed-gta-vis-buildings-by-getting-inside-the-heads-of-the-people-who-live-in-them)

### Inferences
- [INFERENCE] Both studios rely on references captured or observed on location: Playground uses the real sky and photogrammetry, Rockstar uses scouting and observation of people. For Project A, the cheapest equivalent is a reference trip along the ECR/OMR corridor and Chennai streets. Shoot photos of signage, wiring, wall stains and road patches, plus HDR bracketed sky shots at several times of day.
- [INFERENCE] Rockstar's "imagine who lives here" rule fits procedural buildings directly. Give each building a seeded "owner archetype" (family house, tea stall, mobile shop, temple, government office) that drives its paint colour, signage, awning state, clutter and decay. Uniform variation does not produce this effect.

### Gaps
- I could not read the full GDC 2017 Jamie Wood talk. Exact details on projection, how the sky drives GI and cloud shadows, and how lighting was reconstructed from the captures need the GDC Vault video.
- Rockstar has given no public rendering talk on GTA V or GTA VI materials, PBR or road shaders that I could find. The full Owen Shepherd weather quote is unverified.
- I found no developer statement on FH6 seasons or weather beyond the PC tech post.

## Key Question 2: What do Digital Foundry and similar technical analyses identify as the key contributors to realism?

### Takeaway
Analysts give the most credit to GI quality: RTGI in GTA VI as a "core" part of the look, and RTGI plus RT reflections in FH6, most visible on wet roads, city surfaces and car paint. Next come photogrammetry-quality assets, real-sky lighting (FH), and character, hair and NPC fidelity (GTA VI). The GTA V frame study shows that a convincing look was achievable without RT in 2013-15. It used deferred shading, cascaded shadows with cloud shadows, SSAO, volumetric light shafts plus depth fog, a filmic tonemap, auto-exposure, bloom, and lens distortion with chromatic aberration.

### Cited Findings
- [ANALYST] GTA VI: DF judged RTGI strongly evidenced in Trailer 1, and most obvious indoors under strong outdoor light. After Trailer 2 (May 2025), Alex Battaglia said "You can't get rid of Ray-tracing Global Illumination, it's inherent to the way the game works", and John Linneman pointed to a diffuse ray-traced system behind the direct and indirect lighting. Via secondary. — [WCCFTech](https://wccftech.com/grand-theft-auto-vi-ray-tracing-global-illumination/); [Rockstar Intel](https://rockstarintel.com/digital-foundry-reacts-to-gta-6-trailer-astonishing-detail-but-60fps-mode-unlikely); [PureXbox, May 2025](https://www.purexbox.com/news/2025/05/gta-6-tech-is-seriously-impressive-but-its-looking-like-a-30fps-game-on-console)
- [ANALYST] GTA VI (2026): DF reportedly confirmed RTGI and RT reflections on all consoles, with extra RT shadows on PS5 Pro. DF expects a 30 fps console target because "As soon as you have RTGI, a massive open world, those things tend not to run" at 60. Via secondary. — [KitGuru](https://www.kitguru.net/gaming/matthew-wilson/gta-6-includes-advanced-ray-tracing-even-on-base-consoles/); [PureXbox, Aug 2026](https://www.purexbox.com/news/2026/08/in-depth-gta-6-analysis-hints-at-potential-resolution-and-fps-targets-for-the-full-game)
- [ANALYST] GTA VI Trailer 2: DF singled out the large leap in character rendering, especially hair. Hair and clothing are animated separately, and sweat is visible on skin. Via secondary. — [LibertyCity.net](https://libertycity.net/news/gta-6/8997-digital-foundry-analyzes-gta-6s-second.html); [GamesRadar on grass and physics detail](https://gamesradar.com/games/grand-theft-auto/from-jiggle-physics-to-individually-modeled-blades-of-grass-this-game-dev-proves-how-gta-6-is-taking-red-dead-redemption-2s-visuals-to-the-next-level)
- [ANALYST] FH6: DF called RT reflections and RTGI the biggest upgrades, with reflective city surfaces, wet roads and car paint as the showcase. It compared the leap to Spider-Man on PS5. Via secondary. — [WCCFTech](https://wccftech.com/forza-horizon-6-next-gen-showcase-xbox-project-helix/); [ixbt.games, 15 May 2026](https://ixbt.games/en/news/2026/05/15/413898-forza-horizon-6-demonstriruet-vozmoznosti-xbox-project-helix-eksperty-vysoko-ocenili-kacestvo-igry.html)
- [ANALYST, dissent] PC Gamer argued that RT in FH6 is "just not worth using" even on an RTX 5090. Overclock3D found its impact ranges from "minimal" to "transformative", and largest in more enclosed locations. — [PC Gamer](https://pcgamer.com/hardware/graphics-cards/even-if-you-have-an-rtx-5090-i-dont-recommend-using-ray-tracing-in-forza-horizon-6-not-because-of-the-performance-hit-simply-because-its-just-not-worth-using/); [Overclock3D](https://overclock3d.net/reviews/software/forza-horizon-6-pc-performance-tested-13-gpus-tested/2/)
- [ANALYST] FH5: DF's John Linneman called it a technical masterpiece, and the press credits photogrammetry for the realism. — [Notebookcheck](https://www.notebookcheck.com/Forza-Horizon-5-vs-Realitaet-Ein-Vergleichs-Video-zeigt-die-eindrucksvolle-Grafik-des-Rennspiels.577781.0.html); [Tom's Guide preview](https://www.tomsguide.com/uk/news/forza-horizon-5-preview)
- [ANALYST] FH4: DF called it "the most impressive work seen so far from Playground" (Italian summary of the DF tech analysis, 2018). — [Multiplayer.it](https://multiplayer.it/notizie/forza-horizon-4-impressionante-analisi-tecnica-digital-foundry.html)
- [ANALYST] GTA V PC frame analysis (Adrian Courrèges, 2 Nov 2015):
  - Deferred G-buffer and reversed logarithmic depth for long draw distances.
  - Four-cascade shadow maps with cloud shadows blended in.
  - Half-resolution SSAO with a depth-aware blur.
  - Real-time HDR environment cubemap reflections, and planar ocean reflections.
  - Dithered LOD cross-fades, and screen-space subsurface scattering on skin.
  - Half-resolution ray-marched light shafts followed by depth-based fog, with a sky dome and a cloud ring mesh.
  - Hable/Uncharted 2 filmic tonemapping, eye adaptation (faster from dark to bright), bloom.
  - Optional FXAA, then lens distortion with chromatic aberration.
  - [Adrian Courrèges](https://www.adriancourreges.com/blog/2015/11/02/gta-v-graphics-study/)
  - Note: this is a public analyst write-up. I cite it for its conclusions only. Do not reproduce its method against commercial games, in line with the brief's constraint.

### Inferences
- [INFERENCE] Across all six games, the biggest realism lever is coherent lighting: correct sky, sun intensity and colour, bounce light and occlusion. This matters more than texture resolution. In UE5 that means Lumen, a physically based sun and sky, and exposure set to real-world values.
- [INFERENCE] Analysts single out wet surfaces with good reflections in both franchises. Wetness and reflections therefore pay off more than almost any other road feature.
- [INFERENCE] GTA V's camera stack (filmic tonemap, slow eye adaptation, bloom, mild chromatic aberration and lens distortion) is a large part of its "filmed" look, and all of it is standard in UE post-process volumes.

### Gaps
- I could not access DF's original articles or videos (Eurogamer or DF site) for GTA VI or FH6. Specific DF observations on crowd density, traffic density, road materials and water came through secondary sources only or not at all.
- I found no DF analysis that quantifies prop or traffic density.

## Key Question 3: What set-dressing and density practices do environment artists describe?

### Takeaway
The public statements stress authored, story-bearing detail and anti-repetition rather than raw counts. Rockstar gives each location a personality, a regional retail aesthetic, imagined owners and decay storytelling. Playground uses photogrammetric natural assets and seasonal state changes such as hay bales, ploughed fields, frost and snowmen. I found no published numbers on prop density, decal counts or scatter rules from either studio.

### Cited Findings
- [DEV] Rockstar GTA VI: dumpster spill, flags, overgrown gardens, a unique personality per home and business, some locations with hidden stories. Shop stock curated by region, for example vintage shops in Port Gellhorn and high-end boutiques in Vice City. — [Inven Global, 18 Nov 2026](https://www.invenglobal.com/articles/28826/gta-6-developers-share-insights-on-the-creation-of-vice-city)
- [DEV] Rockstar GTA VI: spaces are designed from the occupant outward ("hired an architect or decorated it themselves"). — [Inven Global](https://www.invenglobal.com/articles/28826/gta-6-developers-share-insights-on-the-creation-of-vice-city); [Creative Bloq](https://www.creativebloq.com/news/rockstar-designed-gta-vis-buildings-by-getting-inside-the-heads-of-the-people-who-live-in-them)
- [DEV] Rockstar GTA VI: population design came from observing real residents' clothes, gait and behaviour. Every world NPC was raised in fidelity so NPCs do not read as background. — [Inven Global](https://www.invenglobal.com/articles/28826/gta-6-developers-share-insights-on-the-creation-of-vice-city)
- [DEV] Playground FH4: seasonal set-dressing swaps include hay bales in autumn, snowmen in winter, ploughed fields, frost, swollen rivers, flowers and tall grass in summer, and bare trees in winter. — [Xbox Wire, 10 Aug 2018](https://news.xbox.com/en-us/2018/08/10/fh4_seasons_change_everything/)
- [DEV, Epic] The Electric Dreams sample (GDC 2023, UE 5.2) built a dense jungle from "just a handful of Quixel assets" by mixing traditional hand placement with PCG. The sample includes a Level-to-PCG-asset utility and custom subgraphs. — [Epic: PCG in Electric Dreams](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-in-electric-dreams); [Electric Dreams environment](https://www.unrealengine.com/electric-dreams-environment)

### Inferences
- [INFERENCE] A hybrid approach looks like the production norm, and the Electric Dreams sample demonstrates it: procedural scatter for the base layer (vegetation, litter, kerb debris), hand-authored "hero" vignettes at points of interest (junctions, temples, tea stalls, bus stops).
- [INFERENCE] India-specific set-dressing cues for Project A, prioritised. These come from general knowledge of Chennai and ECR streetscapes, not from any source, so check them on a reference trip:
  1. Overhead wires everywhere: sagging bundles of power, cable TV and fibre lines with junction boxes, transformers on poles, and wires tied across the street (cheap spline meshes).
  2. Signage density and layering: painted wall ads, flex banners (often faded or torn), shop boards in Tamil and English, political posters and painted symbols on walls, cinema hoardings.
  3. Ground clutter: plastic sachets and litter, kolam patterns at house entrances (a decal), sand and dust drifting onto the asphalt edge, broken kerbs, open drains with slab covers.
  4. Vehicles as props: parked two-wheelers in rows (very dense), autorickshaws (yellow-green in Chennai), tempos, handcarts, bicycles with loads.
  5. Wall surfaces: stained lime-washed walls, moss and water streaks below windows and AC units, exposed brick under chipped plaster, rebar left sticking out of roof slabs for a future floor.
  6. Vegetation: coconut palms, neem, banyan and gulmohar, Prosopis scrub along the ECR, shrubs grown out of wall cracks, potted plants on balconies.
  7. Shopfronts: tin and polycarbonate awnings and shutters, tea stalls with steel counters, flower sellers near temples, fruit carts.

### Gaps
- I found no public ArtStation or portfolio write-ups from GTA or Forza environment artists with concrete density figures (props per 100 m, decal budgets) in the time available. A follow-up search for named artists' ArtStation pages is warranted.
- I found no Rockstar or Playground statement on procedural scatter versus hand placement ratios.

## Key Question 4: Which of these can a small team reproduce in UE5, and what is the priority order for Project A?

### Takeaway
A small team can approximate almost every pillar with stock UE5 features and CC0 assets. Lumen stands in for RTGI. Sky Atmosphere plus Volumetric Clouds, or an HDRI backdrop, stands in for the captured skies. Decals, mesh decals and runtime virtual texture blends handle road wear. PCG handles scatter. City Sample's Mass AI provides traffic and crowds. Mass Crowd/Traffic is the weakest link: Epic and the community describe it as experimental and tied to City Sample.

### Cited Findings
- [DEV, Epic] City Sample: Mass AI handles the behaviour and visualisation of traffic and of crowds built from the MetaHuman library. World Settings expose crowd and traffic density plus night mode and sun rotation. — [Epic City Sample docs](https://dev.epicgames.com/documentation/unreal-engine/city-sample-project-unreal-engine-demonstration)
- [COMMUNITY] The MassCrowd plugin is experimental and not officially supported outside City Sample. Version compatibility problems are reported (UE 5.1 versus 5.2), and the most common approach is to strip down a copy of City Sample. A bug report says the density sliders had no effect. — [Forum: stripped-down City Sample](https://forums.unrealengine.com/t/stripped-down-city-sample-masscrowd-level-for-traffic-and-crowd/1369295); [Forum: City Sample Crowds 5.1](https://forums.unrealengine.com/t/city-sample-crowds-for-ue-5-1/882197/5); [UE-184740](https://issues.unrealengine.com/issue/UE-184740); [UE 5.5 community tutorial](https://forums.unrealengine.com/t/community-tutorial-unreal-engine-5-5-how-to-setup-city-sample-crowds-metahumans-massai-part-1/2317101)
- [DEV, Epic] The PCG framework is Epic's toolset for building procedural content in the engine, with editor mode and runtime-generation debugging. The PCG sample and Electric Dreams demonstrate it. — [PCG framework docs](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-framework-in-unreal-engine); [PCG overview](https://dev.epicgames.com/documentation/unreal-engine/procedural-content-generation-overview); [PCG sample](https://www.unrealengine.com/pcg-sample)

### Inferences
These map each technique to a UE5 tool. They are not sourced, so check them against the Epic docs for 5.8.

| Pillar | GTA/FH technique (source above) | UE5 equivalent for a small team | Priority |
|---|---|---|---|
| Sky and time of day | FH captured HDR time-lapse skies driving lighting and weather | Sky Atmosphere + Volumetric Clouds + SkyLight (real-time capture) driven by one time-of-day blueprint. Optional HDRI Backdrop with Poly Haven CC0 tropical HDRIs for fixed-time hero shots. A captured time-lapse needs custom cubemap blending, so it is not worth it at first. | 1 |
| GI | RTGI (GTA VI, FH6) | Lumen GI and reflections (hardware RT on the RTX 5070). Check that the sun is about 100k lux daylight with physically based exposure. | 1 |
| Tropical light | — | Hazy, warm high-sun noon with a strong blue-white sky. The real character is in the golden hour and the monsoon overcast. Add a humid haze with Exponential Height Fog plus volumetric fog, and dust particulates near roads. | 1 |
| Post and grade | GTA V filmic tonemap, eye adaptation, bloom, lens CA | UE post-process volume: filmic tonemapper (default), auto-exposure with tuned speeds, subtle bloom and CA, a LUT grade with slightly warm highlights and dusty desaturated mids. Avoid oversaturation. | 2 |
| Wet roads | DF highlights wet roads and reflections (FH6). FH4: wet and gritted roads. | A material-parameter-collection "wetness" value: darken albedo, lower roughness, puddle mask from an RVT/height map with noise, Lumen reflections, rain ripple normals. Monsoon is the India hook. | 2 |
| Road surface | (no studio source) | Layered asphalt: base Poly Haven asphalt plus macro variation, tar-patch and pothole mesh decals, faded thermoplastic markings (often missing in Chennai), sand and dust creep blended at the edges, oil stains, speed-breaker meshes. | 2 |
| Set dressing | Rockstar per-building personality and regional stock | PCG graphs keyed to a building "owner archetype" seed. Spline-based overhead wires. Signage atlas decals. Hand-placed hero vignettes. | 2 |
| Vegetation | FH photogrammetry trees and rocks | Scanned CC0 trees (already in place) plus Fab/Megascans tropical shrubs, PCG density rules (verge strips, compound walls, open plots) | 3 |
| Traffic and crowds | GTA VI NPC fidelity; City Sample Mass | Start with simple spline-follower parked and moving vehicles plus instanced static parked two-wheelers. Move to Mass traffic later. Use crowds sparingly near the camera, since MetaHumans are heavy. Background density matters more than close-up fidelity for a driving game. | 3 |
| Weather variation | GTA VI localised, persistent weather; FH4 seasons | Instead of seasons, use dry season dust, monsoon rain and overcast, and post-rain puddles that persist and dry out over time. | 3 |

- [INFERENCE] Lived-in cues specific to India: autorickshaws and two-wheelers dominate traffic, horn audio, people standing at tea stalls, cows and dogs on the verges, temple gopurams on skylines, laundry on balconies, water tanks (black Sintex-style) on every roof, rooftop antennas and dish arrays. Rooftop tanks and wires are cheap and appear in every skyline view, so they should come first.

### Gaps
- I did not verify which UE 5.8-specific changes apply to Mass, PCG or Lumen. Release notes need checking.
- I found no public small-team case study of building Indian-street realism in UE5.
