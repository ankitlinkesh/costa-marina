"""Render the element-4 cameras from blend/04_beach_sea.blend with Cycles on the NVIDIA GPU.

    blender -b blend/04_beach_sea.blend --python 04_beach_sea_render.py -- <tag> [camera names...] [--res 1600x900] [--samples N] [--cpu]

GPU by default (the user allowed GPU rendering for the Blender renders of this element): OptiX on the NVIDIA RTX card, CUDA as
fallback, only NVIDIA devices enabled (CPU device off); the device used is logged.  Writes renders/04_beach_sea/<tag>_<camera>.png
"""
import os
import sys
import time

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
tag = argv[0] if argv else "test"
res, samples, use_gpu, cams = None, None, True, []
i = 1
while i < len(argv):
    if argv[i] == "--res":
        res = [int(v) for v in argv[i + 1].split("x")]
        i += 2
    elif argv[i] == "--samples":
        samples = int(argv[i + 1])
        i += 2
    elif argv[i] == "--cpu":
        use_gpu = False
        i += 1
    else:
        cams.append(argv[i])
        i += 1
scene = bpy.context.scene
if not cams:
    cams = sorted(o.name for o in scene.objects if o.type == "CAMERA")
OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "renders", "04_beach_sea"))
if tag.startswith("t"):  # test renders go to renders/04_beach_sea/_tests
    OUT = os.path.join(OUT, "_tests")
os.makedirs(OUT, exist_ok=True)

cy = scene.cycles
cy.device = "CPU"
used = "CPU"
if use_gpu:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
        except Exception as e:  # noqa
            print("backend", backend, "unavailable:", e)
            continue
        nv = [d for d in prefs.devices if d.type == backend and ("NVIDIA" in d.name.upper() or "RTX" in d.name.upper())]
        if nv:
            for d in prefs.devices:
                d.use = d in nv
            cy.device = "GPU"
            used = backend + ": " + ", ".join(d.name for d in nv)
            break
    if cy.device != "GPU":
        print("WARNING: no NVIDIA GPU device found, rendering on CPU")
cy.denoising_use_gpu = cy.device == "GPU"
print("CYCLES DEVICE:", used, flush=True)
if res:
    scene.render.resolution_x, scene.render.resolution_y = res
if samples:
    cy.samples = samples
log = open(os.path.join(OUT, "render_log.txt"), "a")
EXP0 = scene.view_settings.exposure
for cname in cams:
    scene.camera = scene.objects[cname]
    scene.view_settings.exposure = EXP0 + float(scene.camera.get("exposure_offset", 0.0))
    scene.render.filepath = os.path.join(OUT, f"{tag}_{cname}.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    msg = f"{time.strftime('%Y-%m-%d %H:%M')} {tag} {cname} {scene.render.resolution_x}x{scene.render.resolution_y} " \
          f"samples={cy.samples} device=[{used}] {time.time() - t0:.0f}s"
    print(msg, flush=True)
    log.write(msg + "\n")
log.close()
print("done")
