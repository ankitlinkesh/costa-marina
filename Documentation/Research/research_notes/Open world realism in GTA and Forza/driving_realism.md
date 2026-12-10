# Driving realism: how Forza Horizon and GTA make driving feel good, and how to reproduce it in UE 5.8 Chaos Vehicles

Research date: 2026-11-23. Public sources only (no decompiling or extracted assets). "Dev" = developer or publisher statement; "Community" = player, modder or journalist inference. Several primary pages (PC Gamer handling feature, Forza support wheel pages, Epic API reference pages) returned empty or 403 to the fetch tool. Claims that depended on them are listed under Gaps rather than stated as fact.

## Q1. What have Turn 10 / Playground said about Forza's tyre model, physics rate, and how Horizon makes the shared simulation accessible?

### Takeaway
The only hard, developer-sourced numbers are from Turn 10, for Forza Motorsport (2023): 8 contact points per tyre and physics running at 360 Hz, up from a single contact point. Playground has not said publicly how Horizon's handling differs from Motorsport's. The accessibility they have described comes from layered assists (Normal steering is a stack of assist systems, including yaw-inertia help), not from a separate physics model.

### Cited Findings
- Dev (Chris Esaki, Turn 10 creative director, Forza Monthly stream, May 2021): earlier Forza games used one contact point per tyre. The new Forza Motorsport tyre model uses 8 contact points and updates physics at 360 Hz, which Turn 10 called a "48x fidelity jump". The stated benefits are that players feel the track surface more, the car communicates more, and kerbs were reworked. — [Traxion.gg](https://traxion.gg/forza-motorsport-is-definitely-called-forza-motorsport-includes-new-tyre-physics/); [RaceSimCentral](https://racesimcentral.net/new-forza-motorsports-title-will-include-tire-model-compounds/)
- Community comparison (2022 preview): Assetto Corsa Competizione runs a 5-point tyre model at 400 Hz, so FM's 360 Hz and 8 points are in the same range as PC sims "on paper". — [TheSixthAxis, 2022-06-18](https://www.thesixthaxis.com/2022/06/18/forza-motorsport-8-preview-physics-race-weekend-multiplayer-ray-tracing/)
- Community assessment: FM (2023) is an "elevated simcade". Tyre load, temperature and grip are more believable than before, but it sits well below rFactor 2 and iRacing. — [SimRacingManual](https://simracingmanual.com/sims/forza-motorsport/)
- Community, also critical: Jalopnik questioned how much of FM (2023) was really "built from the ground up". — [Jalopnik](https://www.jalopnik.com/how-much-of-forza-motorsport-is-actually-built-from-the-1850035229/)
- Dev (Forza support): Normal steering is "multiple systems layered together", and Simulation steering turns those systems off. The FH4 wheel guide says Normal's assist "influences the yaw inertia of the car to help maintain control during rapid lock-to-lock steering situations". This text is quoted in search snippets because the support page returned 403 to the fetch. — [FH4 Wheel Setup and Tuning (support.forza.net)](https://support.forza.net/hc/en-us/articles/360002007867-FH4-Wheel-Setup-and-Tuning); [FH5 Wheel Setup and Tuning](https://support.forza.net/hc/en-us/articles/4409761195923-FH5-Wheel-Setup-and-Tuning); FH6 has its own page: [FH6 Advanced Wheel Tuning](https://support.forza.net/hc/en-us/articles/51642814113427-Forza-Horizon-6-on-Wheel-Advanced-Wheel-Tuning)
- Community: on controller, counter-steer under Normal is "very automatic", "like playing with a co-pilot". Some users say Simulation steering on a pad still has hidden assists, while a wheel has none. One user reports that in Simulation the car turns only about 40% at full stick input, which is evidence of speed-sensitive steering limits on pad. — [Forza forums: Normal vs Simulation](https://forums.forza.net/t/steering-normal-or-simulation/98148); [Simulation steering isn't really simulating](https://forums.forza.net/t/simulation-steering-isnt-really-simulating-anything/8647); [Simulation steering speed sensitive?](https://forums.forza.net/t/simulation-steering-speed-sensitive/448)
- Community: Horizon is said to use the same engine as Motorsport, "a different version of the engine with a different configuration", with higher tyre grip off-road. Some posters say Horizon has been reported as "more forgiving". I could not verify any official statement behind that. — [GTPlanet: Horizon 4 physics](https://www.gtplanet.net/forum/threads/how-is-the-physics-of-horizon-4.379020/); [Forza forums: why call Horizon arcade?](https://forums.forza.net/t/why-somebody-calls-horizon-arcade-racer/98300); [GTPlanet Horizon physics research thread](https://www.gtplanet.net/forum/threads/horizon-physics-research-thread.397729)
- Dev (Forza support): car class letters and PI values for the same car differ between Horizon and Motorsport, so the two games are tuned on different baselines. — [FM7 Car Specs and Attributes](https://support.forza.net/hc/en-us/articles/360005421953-FM7-Car-Specs-and-Attributes)
- Community, FH6 (2026): some players feel FH6 steering is "way too arcade" compared with FH5. This is anecdotal. — [Forza forums thread](https://forums.forza.net/t/is-it-just-me-or-does-fh6-steering-feel-way-too-arcade-compared-to-fh5/827339)

### Inferences
- The Forza approach is a fairly physical tyre and suspension sim with assists layered on top for pad players: stability or yaw damping, steering-angle limiting by speed, and counter-steer help. That split fits Project A well. Keep Chaos as the physical base, and add assists as separate, switchable layers (ABS, TC, yaw-rate stability, steering limiting) rather than baking forgiveness into the friction numbers.
- 360 Hz is a useful benchmark. Chaos's async physics or sub-stepping should run well above the 60 Hz frame rate at 250 km/h (about 69 m/s, so roughly 1.16 m of travel per 60 Hz frame). That frame-length travel is what makes tyre and suspension behaviour unstable on kerbs and bumps.
- Pad steering: the "40% lock at full stick" report points to Forza-style speed-scaled maximum steer on controllers. Project A already has speed-sensitive Ackermann. Add a separate input-side limit on maximum steer as speed rises, plus stick smoothing, so the front tyres stay near their peak slip angle instead of being saturated.

### Gaps
- No Playground statement found on Horizon's physics rate, its tyre model, or how it differs from Motorsport.
- The PC Gamer feature "The secrets behind the exquisite handling of Forza Motorsport" would not load, so I have no developer quotes from it on steering filtering or force feedback.
- No public GDC talk by Turn 10 or Playground on the tyre model was found in this pass.

## Q2. What is publicly known about GTA V's (and GTA VI's) handling model and design goals?

### Takeaway
GTA V's handling is data-driven through the per-vehicle handling file (community-documented as `handling.meta`). The most important parameters are a simple traction curve (max and min grip plus a peak lateral slip angle), terrain grip loss, centre of mass offset and inertia multipliers, suspension force and damping, anti-roll and roll centre, and drive bias. I found no Rockstar statement on GTA V's handling design goals. Journalists describe GTA V as grippier, less roll, and more predictable than GTA IV. GTA VI (released 19 Nov 2026) reportedly sits in between: more weight transfer and body movement, but still accessible.

### Cited Findings
- Community (5mods tutorial wiki, last modified 2024-01-08), parameter descriptions:
  - `fTractionCurveMax` / `fTractionCurveMin` are the best and worst grip. Grip falls from max toward min as the tyre skids. The author uses about 1.7 / 1.5 for most cars, and the stock Phoenix example is 2.15 / 1.75.
  - `fTractionCurveLateral` is the sideways slip angle (in degrees) where side grip peaks. The example uses 22.5°.
  - `fLowSpeedTractionLossMult` is "fake griploss" at low speed for launch wheelspin. The author sets it to 0.
  - `fTractionLossMult` is the grip penalty on dirt and other terrain. Use 1.0 for normal cars, higher for race cars, lower for off-road or heavy vehicles, and never below 0.5.
  - `vecCentreOfMassOffset` and `vecInertiaMultiplier`: Z (yaw) inertia is the largest and is "closely tied to grip". Higher Z inertia "will push through fTractionCurveLateral's optimal angle more easily".
  - Suspension force, compression and rebound damping (damping above 3.0 can overpower compression; it also affects landings), suspension raise, and suspension bias front (0.5 is "almost always the best").
  - Anti-roll bar force and its front bias. Roll centre height should sit at or below the CoM height.
  - Drive bias front (0 = RWD, 1 = FWD), gear count, initial drive force (0.1 to 0.2 for normal cars, never above 0.5), max flat velocity in mph, brake force and brake bias.
  - The author calls the traction curve "a very natural system" and says GTA V cars "accelerate properly, via the engine powering the wheels".
  - Source: [5mods tutorials wiki: Understanding and editing GTAV's Handling](https://github-wiki-see.page/m/5mods/tutorials/wiki/Handling-%E2%80%90-Understanding-and-editing-GTAV's-Handling)
- Community (eddlm Handling Tools guide): `fTractionCurveMax` and `fBrakeForce` are "closely related", because too much brake force for the available grip locks the wheels. — [eddlm Handling-Tools guide](https://eddlm.github.io/Handling-Tools/guide)
- Community (The Drive, Adam Ismail, 2026-08-21): in GTA V, cars grip more readily and the rear is less likely to fishtail. Suspension travel is muted, and cars don't "buckle like jelly" when changing direction. GTA IV is "more lumbering and slippery" with roll and heave, but the author calls the real difficulty gap modest. A leaked GTA VI clip shows front-to-back pitch under hard braking, and the article says Rockstar "may have aimed" closer to GTA IV. That is speculation with no Rockstar statement. — [The Drive](https://www.thedrive.com/news/gta-6-driving-physics-hint-at-return-to-the-realism-of-gta-4)
- Community: a widely held view is that GTA V made driving easier with extra grip and less weight transfer and suspension travel. The secondary article behind this cites Reddit. — [positioniseverything.net](https://www.positioniseverything.net/gta-4-vs-gta-5-which-game-has-better-driving-physics-and-immersion/)
- Review of GTA VI (Damien O'Carroll, Driven Car Guide, 2026-11-19):
  - The reviewer says developers stated weight transfer would be more noticeable, with "cars pitching under braking and leaning through corners". That is second-hand; I found no primary Rockstar source.
  - The game is "easily the most fun handling in any GTA game", but still accessibility-first. There is less control when airborne, and tyre damage affects predictability.
  - Changing road conditions make driving less predictable. Developers reportedly said supercars should "be at home on tarmac but struggle off-road".
  - Brake discs glow and cool with airflow. Damage is convincing, but even a "battered car generally remains drivable". There is no first-person in-car view.
  - Traffic drivers "hesitate, make questionable decisions and sometimes get aggressive", and are "less like obedient moving scenery".
  - Engine sounds are close to GTA Online's, with "room for more variety".
  - Source: [Driven Car Guide](https://www.drivencarguide.co.nz/reviews/grand-theft-auto-vi-first-drive-a-new-chassis-but-familiar-fun/)
- Community: the GTA V modding scene has many "realistic" and "GTA IV style" handling overhauls. That shows the shipped tuning is deliberately grippier and arcade-leaning. — [Arcade Realism Handling](https://www.gta5-mods.com/vehicles/arcade-realism-handling); [GTA IV style handling for GTA V](https://hi.gta5-mods.com/vehicles/gta-iv-style-handling-mod-for-gta-v)

### Inferences
- GTA's model is a useful template for an "arcade-sim" in Chaos. It amounts to a peak-and-falloff grip curve, a per-terrain grip multiplier, yaw inertia as the main tuning knob for how easily the car rotates, and visible suspension movement.
- Project A's off-road 70% grip maps directly onto GTA's `fTractionLossMult` idea. The GTA guidance (heavier and off-road vehicles lose less grip; never go below 0.5) suggests making the off-road multiplier per vehicle, not global.
- Raising yaw inertia, or adding a yaw-rate damping assist, reproduces GTA V's planted, hard-to-fishtail behaviour. Lowering spring and damper stiffness (more pitch and roll) moves the feel toward GTA IV / VI.
- GTA VI's "drivable even when battered" rule is worth copying: degrade handling with damage, but never to the point where the car can't be driven.

### Gaps
- No primary Rockstar interview from 2013 on GTA V's handling goals was found.
- No Rockstar technical talk on GTA vehicle physics was found.
- The GTA VI developer quotes come only via the review and have not been verified against a primary source.
- Rockstar has not publicly documented GTA traffic AI.

## Q3. How do they create speed sensation and camera feel, and what audio techniques do they use for engines?

### Takeaway
Playground's engine audio is a proprietary granular engine (in development since FH3, used on every car from FH5), fed by on-road airstrip recordings rather than dyno captures, with separate acceleration and deceleration sweeps. Speed sensation in racing games comes mostly from camera height and FOV, roadside parallax, and coarse ground texture. Blur is not reliably helpful: one academic study found it reduced perceived speed.

### Cited Findings
- Dev (Fraser Strachan, Playground lead audio designer, A Sound Effect interview, 2021-12-22):
  - The granular engine is proprietary and has been in development since FH3. Each car needs a full acceleration sweep and a deceleration sweep, with gear cracks, limiter samples and idles cut out separately.
  - Recording is done on airstrips rather than dynos, because dynos lose deceleration pops and bangs and "always sound like a garage".
  - Mics are mostly DPA 4062 omnidirectional capsules at engine and exhaust (small, low wind pickup, flat response). 32-bit recorders are used so backfires don't clip. Interior audio uses a stereo pair placed centrally, because ambisonics phased on downmix.
  - Sessions also include donuts, skids, hard stops, quick shifts, and suspension and interior rattles (recorded by bouncing on the car with the engine off).
  - About 320 unique engines were captured across more than 500 cars.
  - The mix uses less compression and limiting, relying on EQ and volume riding. FMOD Studio snapshots switch per context: speed zones filter the music and bring tyre sounds forward, and blend snapshots respond to air time.
  - Source: [A Sound Effect](https://www.asoundeffect.com/forza-5-game-audio/)
- Dev via press (2021): FH4 used a hybrid of looping and granular synthesis on only about 10% of cars, and FH5 uses it on all of them. Recordings are chopped into "thousands of small sound samples" across the rev range. — [GTPlanet, 2021-07-13](https://gtplanet.net/fh5-new-audio-20210713); [Jalopnik interview with an FH5 audio designer](https://jalopnik.com/heres-why-forza-horizon-5-sounds-so-good-straight-from-1847343451); [Forza.net Discord AMA on car audio](https://forza.net/news/in-the-garage-audio-discord-ama)
- Dev (Shawn Hargreaves, former MotoGP developer at Climax, blog, 2007-09-05):
  - Perceived speed depends on camera height: lower feels faster.
  - Roadside clutter at varying distances gives contrasting parallax, and low overhead objects (cables, bridges) help too.
  - Coarse, varied ground texture is "the most important factor". In MotoGP, adding stains and skidmarks made the bikes feel faster even though they had been slowed down.
  - Source: [Vrrroom! Whoosh!](https://www.shawnhargreaves.com/blog/vrrroom-whoosh.html)
- Academic (Springer, 2017): in a study of 3D racing games, blur decreased perceived velocity, and a higher camera altitude at high velocity increased it. — [Springer chapter](https://rd.springer.com/chapter/10.1007/978-3-319-55834-9_14)
- Dev (Unreal Engine developer interview, 2017-04-05, Formula Fusion): uses camera behaviour, blur and real-time FOV changes to sell speed. — [Unreal Engine: How Formula Fusion nailed the feeling of fast](https://www.unrealengine.com/developer-interviews/how-formula-fusion-nailed-the-feeling-of-fast)
- Community: a chase camera that widens FOV with speed and adds light vibration near top speed is cited as Forza-like. Too much FOV distorts depth, which is why racing games keep a modest base FOV. — [BeamNG forum](https://beamng.com/posts/339746/); [Operation Sports: why speed is hard to capture](https://www.operationsports.com/why-is-speed-so-hard-to-capture-in-racing-games/)
- Community: a small change in camera angle "completely transforms" the feel of Art of Rally. — [Jalopnik](https://jalopnik.com/how-a-small-change-in-camera-angle-completely-transform-1849152549)

### Inferences (for Project A)
- **Chase camera:**
  - Interpolate FOV with speed (for example base about 70° to about 80–85° near 250 km/h).
  - Add a small, speed-scaled, high-frequency shake only above about 150 km/h.
  - Lag camera position slightly with a spring arm, and lag rotation more on yaw than on pitch.
  - Lower the camera and pull it in slightly as speed rises.
  - Keep motion blur modest. The Springer result suggests heavy blur hurts perceived speed.
- **Cockpit camera:** give it its own FOV range, a small head-bob driven by suspension and g-forces (lean against lateral g, pitch with braking), and interior audio.
- **World dressing:** dense roadside props and varied road decals (patches, skidmarks, manholes) on Project A's Chennai roads will add more perceived speed than camera tricks alone.
- **Engine audio, given no audio yet:**
  - Use MetaSounds with a granular or wavetable approach driven by RPM and throttle or load. Record or license separate on-load and off-load ramps, plus separate limiter, gear-shift and idle one-shots, mirroring Playground's sweep structure.
  - Epic ships an experimental, unsupported "MotoSynth" granular engine plugin. Fab packs (Granular Toolkit's MSS_GranularVehicle, Simple Engine Sound) implement granular RPM playback in MetaSounds.
  - Sources: [Epic MotoSynth API](https://dev.epicgames.com/documentation/unreal-engine/API/PluginIndex/MotoSynth); [MetaSounds intro](https://dev.epicgames.com/documentation/unreal-engine/metasounds-the-next-generation-sound-sources-in-unreal-engine?lang=en-US); [Simple Engine Sound on Fab](https://forums.unrealengine.com/t/simple-engine-sound-now-on-fab/2728463); [UE forum: granular synthesis for vehicles](https://forums.unrealengine.com/t/how-to-do-granular-synthesis-for-vehicles/1284047)
  - Copy Playground's mix idea: at high speed, duck the music and bring tyres and wind forward.

### Gaps
- No public GDC talk on Forza or GTA camera design was found.
- No developer source covers Forza's tyre-squeal or wind synthesis. The A Sound Effect interview does not describe tyre or surface audio systems.
- The ray-traced audio claims for FH5 (PC Gamer headline) were not verified in the fetched content.
- GTA's engine audio technique is not publicly documented.

## Q4. What does Epic recommend for Chaos Vehicles, and what do UE developers report as best practice?

### Takeaway
Epic's official setup guide (now labelled UE 5.9) covers only basics. It does not cover friction curves, sub-stepping, Ackermann or per-surface friction. Per-surface grip in Chaos comes from physical-material friction combined with the wheel's friction multipliers, which is unreliable according to many forum reports. Developers therefore commonly read the contact surface (`GetContactSurfaceMaterial`) and set wheel friction themselves, which is what Project A already does with line traces.

### Cited Findings
- Dev (Epic, "How to set up vehicles"):
  - Wheel radius must match the render model in cm (the buggy example uses 58).
  - Set the Affected by Engine, Brake, Handbrake and Steering flags per wheel. Rear wheels may use a negative steer angle for counter-steer.
  - Keep wheel order consistent (FL, FR, BL, BR).
  - The torque curve is a Curve Float: RPM to N·m, an inverted U peaking mid-range.
  - Build the physics asset as a single convex hull, with wheel bodies as spheres. Remove collision from suspension bones and use Look At nodes for struts.
  - "Remaining properties should be tuned during testing."
  - The page has no guidance on friction graphs, sub-stepping, Ackermann or physical materials.
  - Source: [Epic docs: How to set up vehicles in Unreal Engine](https://dev.epicgames.com/documentation/unreal-engine/how-to-set-up-vehicles-in-unreal-engine)
- Dev (Epic release notes via forum): `bLegacyWheelFrictionPosition` keeps old friction behaviour. It is enabled automatically on existing vehicles and off by default on new ones. Check this flag when comparing tuning between versions. — [UE forum: legacy wheel friction position](https://forums.unrealengine.com/t/chaos-vehicle-legacy-wheel-friction-position/1394921)
- Dev (Epic, UE4 Physical Materials reference): a material's Tire Friction Scale is multiplied against the wheel's own friction scales. This is PhysX-era, so its Chaos equivalence is unconfirmed. — [Physical materials reference](https://dev.epicgames.com/documentation/unreal-engine/physical-materials-reference-for-unreal-engine); Chaos core exposes `FSimpleTireConfig` (with `KineticFrictionCoefficient`): [API](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/ChaosVehiclesCore/FSimpleTireConfig)
- Community (UE forums):
  - Tyre friction depends on the physical materials of both surfaces.
  - Asphalt StaticFriction is about 0.7 (one user's value).
  - Raise the Friction Force Multiplier and tune front and rear side-slip to fix excessive sliding.
  - Adding a high point to the Lateral Slip Graph increases grip.
  - `WheelLoadRatio` controls how much load affects friction.
  - Enabling ABS or raising the friction multiplier fixed wheelspin.
  - Read `GetContactSurfaceMaterial` and set friction per surface yourself.
  - Sources: [Why is my Chaos Vehicle sliding](https://forums.unrealengine.com/t/why-is-my-chaos-vehicle-sliding-that-much-despite-high-friction-values/262571); [Change Chaos parameters by surface](https://forums.unrealengine.com/t/change-chaos-vehicle-parameters-based-on-driving-surface-ue5/1185113); [Chaos vehicle traction](https://forums.unrealengine.com/t/chaos-vehicle-traction/626672/2); [Chaos vehicle tire model thread](https://forums.unrealengine.com/t/chaos-vehicle-dynamics-tire-model/2653655); [GetContactSurfaceMaterial (4.27 API)](https://docs.unrealengine.com/4.27/en-US/API/Plugins/ChaosVehicles/UChaosVehicleWheel/GetContactSurfaceMaterial/index.html)
- Community (UE 5.0 era, may be outdated): without sub-stepping, Chaos logs ensure failures. Custom gravity has been needed to stop vehicles freezing mid-air. Physics under TickPhysicsAsync has been reported as inaccurate. — [FGear thread](https://forums.unrealengine.com/t/fgear-vehicle-physics-v1-4/128793?page=34); [TickPhysicsAsync accuracy thread](https://forums.unrealengine.com/t/physics-when-tickphysicsasync-is-enabled-is-not-accurate/779310)
- Community: forum users report Chaos controllability problems in turning and skidding. — [Chaos vehicles controllability](https://forums.unrealengine.com/t/chaos-vehicles-controllability-turning-and-skidding/249491)
- Community debugging tip: `p.chaos.debugdraw.enabled 1` and `p.chaos.solver.debugdrawshapes 1`. — [Motorbike physics tutorial](https://forums.unrealengine.com/t/community-tutorial-motorbike-motorcycle-physics-with-chaos-vehicles-ue5/1210329)

### Inferences: concrete transferable recommendations for Project A (UE 5.8)
1. **Physics rate.** Enable async physics or sub-stepping so the vehicle sim runs at 120 Hz or more (Forza runs 360 Hz). Validate the 250 km/h autodrive test at the higher rate before tuning anything else. This needs checking in 5.8; see the 5.0-era forum caveats.
2. **Grip layering.** Keep the line-trace surface system, but express it GTA-style as a per-vehicle "terrain traction loss" multiplier (0.7 default, never below about 0.5), applied to the wheel friction multipliers. Physical-material friction alone has proven unreliable. Add separate values for wet and grass, plus rolling drag per surface.
3. **Tyre curve.** Shape the Lateral Slip Graph and the slip and skid thresholds like GTA's traction curve: a clear peak, then a moderate falloff to roughly 80–85% of peak (GTA's min/max is about 1.5/1.7). A gentle falloff keeps slides catchable on a pad.
4. **Stability assists as layers (Forza Normal steering).** Add a yaw-rate damping assist that scales with speed and is switchable, alongside ABS and TC. This works like raising GTA's Z inertia and gives the "planted" feel without killing grip.
5. **Input filtering.** Apply a speed-dependent maximum steer at the input, separate from Ackermann (Forza players report about 40% at full stick at speed). Add rate-limited steering return and slight stick smoothing. Use a counter-steer assist for the pad only.
6. **Weight transfer visibility.** Use softer springs and damping, or a cosmetic body-roll and pitch offset on the mesh, so braking dive and cornering lean are visible (the GTA VI direction). Keep the centre of mass low and keep the roll centre at or below it, per the GTA modding guidance.
7. **Camera and audio.** See Q3: speed-scaled FOV and shake, low camera, dense roadside parallax, a granular MetaSounds engine driven by RPM and throttle, and a high-speed mix snapshot that brings tyres and wind forward.
8. **Damage.** Degrade handling with damage, but keep the car drivable (GTA VI).

### Gaps
- I could not retrieve the Epic API or Python reference pages for `UChaosVehicleWheel` and `UChaosWheeledVehicleMovementComponent` (empty page or 403). Exact property semantics for CorneringStiffness, SideSlipModifier, SlipThreshold, SkidThreshold, SuspensionSmoothing and the steering or Ackermann settings need checking in the UE 5.8 headers (`ChaosVehicleWheel.h`, `ChaosWheeledVehicleMovementComponent.h`).
- No Epic statement recommending a specific sub-stepping rate for vehicles was found.
- No Unreal Fest talk on arcade-sim Chaos tuning was found in this pass.
- Traffic AI interaction: there is no public developer detail for Forza Horizon's Drivatar or traffic interplay, or for GTA's traffic. The only source is the GTA VI review's qualitative note on more human-like, sometimes aggressive drivers.
