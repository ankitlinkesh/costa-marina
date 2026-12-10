"""Render the element-8 cameras from blend/00_slice_master.blend with Cycles OptiX (NVIDIA only), OIDN denoised.
    blender -b blend/00_slice_master.blend --python scripts/08_render.py -- <tag> [CAM_...] [--res 1920x1080] [--samples N]
Cameras whose name contains "night": element 7's night world, sun excluded, lamp lights + car head / tail lights on,
exposure +3 (as element 7).  Writes renders/08_vehicles/<tag>_<camera>.png (tags starting with "t" -> _tests/).
"""
import os
import sys
import time

import bpy

ART = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
tag = argv[0] if argv else "test"
res, samples, cams = None, None, []
i = 1
while i < len(argv):
    if argv[i] == "--res":
        res = [int(v) for v in argv[i + 1].split("x")]
        i += 2
    elif argv[i] == "--samples":
        samples = int(argv[i + 1])
        i += 2
    else:
        cams.append(argv[i])
        i += 1
scene = bpy.context.scene
if not cams:
    cams = sorted(o.name for o in scene.objects if o.type == "CAMERA")
OUT = os.path.join(ART, "renders", "08_vehicles")
if tag.startswith("t"):
    OUT = os.path.join(OUT, "_tests")
os.makedirs(OUT, exist_ok=True)
cy = scene.cycles
prefs = bpy.context.preferences.addons["cycles"].preferences
used = "CPU"
cy.device = "CPU"
for backend in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
    except Exception:  # noqa
        continue
    nv = [d for d in prefs.devices if d.type == backend and ("NVIDIA" in d.name.upper() or "RTX" in d.name.upper())]
    if nv:
        for d in prefs.devices:
            d.use = d in nv
        cy.device = "GPU"
        used = backend + ": " + ", ".join(d.name for d in nv)
        break
cy.denoising_use_gpu = cy.device == "GPU"
print("CYCLES DEVICE:", used, flush=True)
if res:
    scene.render.resolution_x, scene.render.resolution_y = res
if samples:
    cy.samples = samples
EXP0 = scene.view_settings.exposure
WORLD0 = scene.world
lcs = {lc.name: lc for lc in bpy.context.view_layer.layer_collection.children}
log = open(os.path.join(OUT, "render_log.txt"), "a")
for cname in cams:
    scene.camera = scene.objects[cname]
    night = "night" in cname.lower()
    scene.world = bpy.data.worlds["W7_Chennai_night"] if night else WORLD0
    if "LIGHTS" in lcs:
        lcs["LIGHTS"].exclude = night
    if "V8_NightLights" in lcs:
        lcs["V8_NightLights"].exclude = not night
    scene.view_settings.exposure = EXP0 + (3.0 if night else 0.0) + float(scene.camera.get("exposure_offset", 0.0))
    scene.render.filepath = os.path.join(OUT, f"{tag}_{cname}.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    msg = f"{time.strftime('%Y-%m-%d %H:%M')} {tag} {cname} {scene.render.resolution_x}x{scene.render.resolution_y} " \
          f"samples={cy.samples} device=[{used}] {time.time() - t0:.0f}s"
    print(msg, flush=True)
    log.write(msg + "\n")
log.close()
print("done")
