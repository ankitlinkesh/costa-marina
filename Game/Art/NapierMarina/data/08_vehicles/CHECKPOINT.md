# Element 8 (vehicles): checkpoint

Stopped on request 2026-11-27 ~23:50. No Blender running. No Unreal, no git. Elements 1-7 untouched.

## State
- `blend/08_vehicles.blend` (23:05, intact; partial builds save to a .tmp then replace): 15 vehicles, collections `VH_<key>`.
  Built BEFORE the polycount cap (17.8M tris total; nexon 3.0M, sedan_generic 2.8M, pickup 2.7M). `.blend1` = previous good.
- `blend/00_slice_master.blend` (23:08, intact): links 2/3/4(+1 via 4)/6/7 + library; 456 moving cars, 298 parked
  (incl. 180 two-wheelers), 6 cameras. Built from the 23:05 library.
- Lookdev tests only (960x540, 64 spp): `renders/08_vehicles/lookdev/t1..t4_*.png`. NO final lookdev, NO in-context renders yet.
- Docs done: `design.md`, `wishlist.md`, `vehicles.json`, `textures/SOURCES.md` (element 8 section).
- Downloaded (BlendKit, `blendkit/models/`): Tata Nexon, Hyundai Veloster, NYPD Camry, Taxi (Ford Escape), Land Cruiser 200,
  Volvo S90, Generic Sport Sedan PL, Audi Q3 Sportback, Jotun pickup PL, Military Jeep, Renault 5, Suzuki GD 110, Motor Bike,
  Bike (unused), Vespa 125 GTR, Suzuki Alto (rejected), Neoplan bus (rejected). Poly Haven: covered_car (4k).
  Plates: `assets/vehicles/_plates/`.

## Known problem found
- Master scene load is ~10 min (single-threaded) and the no-vehicle baseline already peaks ~32 GB committed memory on a
  31 GB machine; with vehicles the first test render swapped and was killed. Fix in progress: `08_vehicles_build.py` now
  drops subdivision on dense parts (DENSE_BASE) and decimates any part > 120k tris (MAX_OBJ_TRIS) - written, NOT yet built.

## Resume (from `Game/Art/NapierMarina`, BL = `../../../Tools/blender/blender-5.3.0-windows-x64/blender.exe`)
1. `BL -b --factory-startup --python scripts/08_vehicles_build.py > data/08_vehicles/build_log.txt 2>&1` (~3 min); check
   total tris in `data/08_vehicles/library_report.json` (target < ~8M).
2. Lookdev check: `BL -b --factory-startup blend/08_vehicles.blend --python scripts/08_lookdev.py -- t5 --res 960x540 --samples 64`
   (watch nexon wheels, decimation artefacts). Final: `-- ld --res 1920x1080 --samples 192` (+ `--view close` for 2-3 cars).
3. `BL -b --factory-startup --python scripts/08_master_build.py > data/08_vehicles/master_log.txt 2>&1` (~2 min).
4. Test renders (all cameras in ONE session, load ~10 min): `BL -b --factory-startup blend/00_slice_master.blend --python
   scripts/08_render.py -- t1 --res 960x540 --samples 48`; monitor memory; critique (scale, floating, lanes left-hand,
   paint, repetition), then final `-- r1 --res 1920x1080 --samples 160`.
5. `python -I scripts/08_vehicles_json.py`; update this file.
Open fixes: taxi grille/sill trim is approximate; LC logo leaves a blank disc; two-wheelers have no plates; moving cars have
no drivers/riders; no bus / lorry / tempo / auto-rickshaw (wishlist).
