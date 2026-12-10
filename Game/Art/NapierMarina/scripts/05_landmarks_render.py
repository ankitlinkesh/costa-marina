"""Element 5 (landmarks) renders: element 6's render script plus --hide <collection,...> and --prefix <camera name prefix>.
On --cpu the element-4 sea (E4_Sea) is excluded by default: Cycles 5.3 CPU crashes in its turbid volume
(EXCEPTION_ACCESS_VIOLATION in kernel_image_interp <- volume_octree_setup, 2026-12-02); the GPU path renders it.

Derived from:
Render the element-6 / element-7 cameras from blend/06_buildings.blend or blend/07_dressing.blend with Cycles on the NVIDIA GPU.

    blender -b blend/06_buildings.blend --python 06_buildings_render.py -- <tag> [camera names...] [--res 1600x900] [--samples N] [--cpu]

GPU by default (the user allowed GPU rendering for the Blender renders of elements 6 and 7): OptiX on the NVIDIA RTX card, CUDA as
fallback, only NVIDIA devices enabled (CPU device off); the device used is logged.  Writes renders/<blend name>/<tag>_<camera>.png (06_buildings or 07_dressing)
"""
import os
import sys
import time

import bpy

ELEM = os.path.splitext(os.path.basename(bpy.data.filepath))[0]   # 06_buildings or 07_dressing

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
tag = argv[0] if argv else "test"
res, samples, use_gpu, cams, hide, prefix = None, None, True, [], [], None
i = 1
while i < len(argv):
    if argv[i] == "--res":
        res = [int(v) for v in argv[i + 1].split("x")]
        i += 2
    elif argv[i] == "--samples":
        samples = int(argv[i + 1])
        i += 2
    elif argv[i] == "--hide":
        hide = argv[i + 1].split(",")
        i += 2
    elif argv[i] == "--prefix":
        prefix = argv[i + 1]
        i += 2
    elif argv[i] == "--cpu":
        use_gpu = False
        i += 1
    else:
        cams.append(argv[i])
        i += 1
scene = bpy.context.scene
if not cams:
    cams = sorted(o.name for o in scene.objects if o.type == "CAMERA" and (prefix is None or o.name.startswith(prefix)))
if not use_gpu and not hide:
    hide = ["E4_Sea"]
OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "renders", ELEM))
if tag.startswith("t"):  # test renders go to renders/<element>/_tests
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
for hn in hide:
    c = bpy.data.collections.get(hn)
    if c is not None:
        for lc in [l for l in bpy.context.view_layer.layer_collection.children]:
            pass
        def _walk(lc):
            if lc.collection == c:
                lc.exclude = True
            for ch in lc.children:
                _walk(ch)
        _walk(bpy.context.view_layer.layer_collection)
        print("excluded", hn, flush=True)
log = open(os.path.join(OUT, "render_log.txt"), "a")
EXP0 = scene.view_settings.exposure
WORLD0 = scene.world


def layer_coll(name, lc=None):
    lc = lc or bpy.context.view_layer.layer_collection
    if lc.name == name:
        return lc
    for ch in lc.children:
        r = layer_coll(name, ch)
        if r:
            return r
    return None


for cname in cams:
    scene.camera = scene.objects[cname]
    scene.view_settings.exposure = EXP0 + float(scene.camera.get("exposure_offset", 0.0))
    # night cameras (name contains "night", element 7): local night world, sun excluded, lamp spot lights on
    night = "night" in cname.lower() and "W7_Chennai_night" in bpy.data.worlds
    lit, nl = layer_coll("LIGHTS"), bpy.data.collections.get("D7_NightLights")
    scene.world = bpy.data.worlds["W7_Chennai_night"] if night else WORLD0
    if lit:
        lit.exclude = night
    if nl:
        nl.hide_render = not night
    if night:
        scene.view_settings.exposure = EXP0 + 3.0
    scene.render.filepath = os.path.join(OUT, f"{tag}_{cname}.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    msg = f"{time.strftime('%Y-%m-%d %H:%M')} {tag} {cname} {scene.render.resolution_x}x{scene.render.resolution_y} " \
          f"samples={cy.samples} device=[{used}] {time.time() - t0:.0f}s"
    print(msg, flush=True)
    log.write(msg + "\n")
log.close()
print("done")
