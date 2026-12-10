"""Render the element-1 cameras from blend/01_ground.blend (Cycles, CPU only, OpenImageDenoise on CPU).

    blender -b blend/01_ground.blend --python 01_ground_render.py -- <tag> [camera names...] [--res 1600x900] [--samples N] [--gpu]

CPU by default.  --gpu switches Cycles to the NVIDIA card (OptiX, else CUDA; CPU device disabled) and logs the device.
Use --gpu only when the user has approved GPU use for that run (Project A rule).

Writes renders/01_ground/<tag>_<camera>.png.  Close-up cameras (CAM_d, CAM_e) get true micro-displacement through
adaptive subdivision on the terrain tiles near the camera; the others use bump only.
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
tag = argv[0] if argv else "test"
res = None
samples = None
use_gpu = False
cams = []
i = 1
while i < len(argv):
    if argv[i] == "--res":
        res = [int(v) for v in argv[i + 1].split("x")]
        i += 2
    elif argv[i] == "--gpu":
        use_gpu = True
        i += 1
    elif argv[i] == "--samples":
        samples = int(argv[i + 1])
        i += 2
    else:
        cams.append(argv[i])
        i += 1
scene = bpy.context.scene
if not cams:
    cams = sorted(o.name for o in scene.objects if o.type == "CAMERA")
OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "renders", "01_ground"))
os.makedirs(OUT, exist_ok=True)

cy = scene.cycles
cy.device = "CPU"
cy.denoising_use_gpu = False
used = "CPU"
if use_gpu:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
        except Exception:  # noqa
            continue
        nv = [d for d in prefs.devices if d.type == backend and "NVIDIA" in d.name.upper() or (d.type == backend and "RTX" in d.name.upper())]
        if nv:
            for d in prefs.devices:
                d.use = d in nv
            cy.device = "GPU"
            cy.denoising_use_gpu = True
            used = backend + ": " + ", ".join(d.name for d in nv)
            break
print("CYCLES DEVICE:", used, flush=True)
if res:
    scene.render.resolution_x, scene.render.resolution_y = res
if samples:
    cy.samples = samples

tiles = [o for o in scene.objects if o.name.startswith("T_ground_")]
mat = bpy.data.materials["M_Ground"]
for cname in cams:
    camo = scene.objects[cname]
    scene.camera = camo
    close = cname.startswith(("CAM_b", "CAM_c", "CAM_d", "CAM_e"))
    for t in tiles:
        for m in list(t.modifiers):
            t.modifiers.remove(m)
        cx, cy_ = t.location.x + 175, t.location.y + 175
        if close and abs(cx - camo.location.x) < 260 and abs(cy_ - camo.location.y) < 260:
            md = t.modifiers.new("adaptive", "SUBSURF")
            md.subdivision_type = "SIMPLE"
            md.use_adaptive_subdivision = True
            md.adaptive_pixel_size = 1.5 if cname.startswith("CAM_c") else 1.0
    mat.displacement_method = "BOTH" if close else "BUMP"
    scene.render.filepath = os.path.join(OUT, f"{tag}_{cname}.png")
    print("rendering", cname, "->", scene.render.filepath, flush=True)
    bpy.ops.render.render(write_still=True)
print("done")
