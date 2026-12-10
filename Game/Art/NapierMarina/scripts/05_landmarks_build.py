"""Project A - Napier-Marina slice, element 5 (landmarks) -> blend/05_landmarks.blend

Run headless (after 05_landmarks_footprints.py, 05_landmarks_prep.py, 05_landmarks_text.py):
    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python scripts/05_landmarks_build.py [-- --lm warmem,senate]

Context, LINKED read-only (never edited): element 4 terrain / sea / beach / world / sun, element 2 bridge, element 3 roads,
element 6 buildings (--ctx6) and element 7's ready-made asset sources (SRC_* collections: trees, shrubs, grass), which the
landmark planting instances.
Collections
    LANDMARKS/LM_<name>      one collection per landmark (monument / building meshes, inscription planes, island or
                             compound works, planting instances)
    CAMERAS                  element-5 cameras (CAM_<lm>_<letter>_<what>)
Landmark modules: scripts/05_lm_<key>.py with build(X).
"""
import importlib.util
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


E = _load("e5lib", "05_landmarks_lib.py")
L = E.L
ART, D5 = E.ART, E.D5
D6 = os.path.join(ART, "data", "06_buildings")
BLEND5 = os.path.join(ART, "blend", "05_landmarks.blend")
T0 = time.time()
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
LMS = ["warmem", "senate", "chepauk"]          # Presidency College left out (south of the slice; user 2026-12-06)
if "--lm" in argv:
    LMS = argv[argv.index("--lm") + 1].split(",")
CTX6 = "--ctx6" in argv
LMS = [k for k in LMS if os.path.exists(os.path.join(HERE, f"05_lm_{k}.py"))]


def log(*a):
    print(f"[{time.time() - T0:7.1f}s]", *a, flush=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"


def coll(name, parent=None, hide=False):
    c = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(c)
    if hide:
        c.hide_render = True
        c.hide_viewport = True
    return c


# ============================================================================ context (linked, read-only)
B2 = os.path.join(ART, "blend", "02_napier_bridge.blend")
B3 = os.path.join(ART, "blend", "03_roads.blend")
B4 = os.path.join(ART, "blend", "04_beach_sea.blend")
B6 = os.path.join(ART, "blend", "06_buildings.blend")
B7 = os.path.join(ART, "blend", "07_dressing.blend")
C_CTX = coll("CONTEXT_linked")
with bpy.data.libraries.load(B4, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("E4R_Terrain", "E4_Sea", "E4_Beach", "E4_InlandWater",
                                                           "E4_Boats", "E1_Context_linked")]
    dst.worlds = ["W_Chennai_sky"]
    dst.objects = ["Sun_Chennai_1100"]
for c in dst.collections:
    C_CTX.children.link(c)
scene.world = dst.worlds[0]
C_LIT = coll("LIGHTS")
C_LIT.objects.link(dst.objects[0])
with bpy.data.libraries.load(B2, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("BR_Deck", "BR_Structure", "BR_Arches", "BR_Railings", "BR_Lights")]
for c in dst.collections:
    C_CTX.children.link(c)
with bpy.data.libraries.load(B3, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("RD_Asphalt", "RD_Markings", "RD_Kerbs", "RD_Footpaths",
                                                           "RD_Medians", "RD_Drainage", "RD_Bridges")]
for c in dst.collections:
    C_CTX.children.link(c)
if CTX6:
    with bpy.data.libraries.load(B6, link=True, relative=True) as (src, dst):
        dst.collections = [c for c in src.collections if c in ("B6_Buildings",)]
    for c in dst.collections:
        C_CTX.children.link(c)
log("linked context")

# element-7 ready-made sources (hidden): trees, shrubs, grass, pots
C_SRC = coll("LM_Sources_linked", hide=True)
WANT = ("SRC_rain_tree", "SRC_neem", "SRC_jacaranda", "SRC_shrub_0", "SRC_bougainvillea", "SRC_grass_bermuda",
        "SRC_palm", "SRC_bent_coconut")
with bpy.data.libraries.load(B7, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c.startswith(WANT)]
SRC = {}
for c in dst.collections:
    if c is None:
        continue
    C_SRC.children.link(c)
    SRC[c.name[4:]] = c
log("linked element-7 sources:", sorted(SRC))

# surfaces (element 2/3) for camera / placement heights
S = np.load(os.path.join(D6, "surfaces.npz"))
TRI = np.concatenate([S[k] for k in ("carriageway", "footpath", "median", "minor", "bridge")]).astype(np.float64)
BVH = BVHTree.FromPolygons([tuple(p) for p in TRI.reshape(-1, 3)], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(TRI))])
del TRI


def surf_z(x, y):
    hit = BVH.ray_cast(Vector((x, y, 80.0)), Vector((0, 0, -1)), 200.0)
    return None if hit[0] is None else hit[0].z


C_LM = coll("LANDMARKS")
C_CAM = coll("CAMERAS")


def camera(name, loc, target, lens=35.0, exposure=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 20000
    ob = bpy.data.objects.new(name, cd)
    ob.location = Vector(loc)
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob["exposure_offset"] = exposure
    C_CAM.objects.link(ob)
    return ob


class Ctx:
    pass


X = Ctx()
X.E, X.L, X.coll, X.C_LM, X.camera, X.surf_z, X.src = E, L, coll, C_LM, camera, surf_z, SRC
X.sites = json.load(open(os.path.join(D5, "sites.json")))
X.osm = json.load(open(os.path.join(D5, "osm_dump.json")))
X.plan = json.load(open(os.path.join(D6, "plan.json")))
X.ground_objects = []
X.report = {}
for key in LMS:
    log("building", key)
    _load("lm_" + key, f"05_lm_{key}.py").build(X)
    log("built", key)

scene.camera = C_CAM.objects[0] if len(C_CAM.objects) else None

# ============================================================================ render settings (as elements 4, 6, 7)
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "GPU"
cy.samples = 160
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.01
cy.sample_clamp_indirect = 10.0
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.max_bounces = 10
cy.diffuse_bounces = 3
cy.glossy_bounces = 3
cy.transmission_bounces = 8
cy.volume_bounces = 1
cy.transparent_max_bounces = 24
cy.caustics_reflective = False
cy.caustics_refractive = False
cy.dicing_rate = 1.0
cy.offscreen_dicing_scale = 6.0
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Base Contrast"
scene.view_settings.exposure = -0.8

json.dump(X.report, open(os.path.join(D5, "build_report.json"), "w"), indent=1)
out = BLEND5 if "--out" not in argv else os.path.join(ART, "blend", argv[argv.index("--out") + 1])
bpy.ops.wm.save_as_mainfile(filepath=out, relative_remap=True)
log("saved", out)
