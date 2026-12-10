"""Project A - Napier-Marina slice, element 4 (beach and sea, all water) -> blend/04_beach_sea.blend

Run headless (after 04_beach_sea_prep.py):
    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python 04_beach_sea_build.py

AXIS CONVENTION (same as every element): Blender metres, X east, Y NORTH, Z up, origin = SW corner of the slice.
    blender_x = UnrealX_m - 10200        blender_y = -UnrealY_m - 25850        sea / Cooum level z = 0.0
Elements 1-3 are LINKED (never modified).  The element-1 terrain meshes are shown through local render-only objects
(E4R_*) that carry the element-4 ground material (M4_Ground*: the linked element-1 layer group for everything that is not
sand, the new beach shader on the sand, a stained band on the river banks); element 1's flat preview water is replaced.

Collections
    E4_Sea            W4_sea_near (2 m grid, shader-displaced surf, adaptive subdivision), W4_sea_far (flat, bump only),
                      W4_swash (thin water sheet following the beach face).  Export copy: W4_sea_slice (flat, UVs).
    E4_InlandWater    W4_cooum, W4_pond_* (murky water on the element-1 water polygons), hyacinth mats, floating debris
    E4_Beach          promenade edge (steps, ramp, sand drift wedge, sand spill on the granite), tyre-track decals,
                      wrack-line items, shell scatter (near the cameras)
    E4_Boats          kattumarams and fibre boats pulled up near the mouth (separate exportable objects)
    E4_Sources        (hidden) model sources for the instancers
    E4R_Terrain       render-only terrain objects (linked element-1 meshes + element-4 material)
    CAMERAS / LIGHTS  cameras (a)-(f), sun for Chennai 11:00 IST
"""
import importlib.util
import json
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace("04_", "e4_"), os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


L = _load("04_beach_sea_lib")
MD = _load("04_beach_sea_models")
NB, img, ph, zat = L.NB, L.img, L.ph, L.zat
T0 = time.time()
ART, D4, TEX4 = L.ART, L.D4, L.TEX4
BLEND1 = os.path.join(ART, "blend", "01_ground.blend")
BLEND2 = os.path.join(ART, "blend", "02_napier_bridge.blend")
BLEND3 = os.path.join(ART, "blend", "03_roads.blend")
BLEND4 = os.path.join(ART, "blend", "04_beach_sea.blend")
WAVES = json.load(open(os.path.join(D4, "waves.json")))
SCAT = json.load(open(os.path.join(D4, "scatter.json")))
REPORT = {}
RNG = np.random.default_rng(404)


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


# ======================================================================= link elements 1-3
T_NAMES = [f"T_ground_{i}_{j}" for i in range(4) for j in range(4)] + [f"CTX_margin_{s}" for s in "WESN"]
with bpy.data.libraries.load(BLEND1, link=True, relative=True) as (src, dst):
    dst.objects = [n for n in src.objects if n in T_NAMES or n.startswith("CTX_far_") and n != "CTX_far_sea"
                   or n == "CTX_haze" or n == "W_cooum" or n.startswith("W_pond_")]
    dst.node_groups = ["NG_GroundLayers"]
L1 = {o.name: o for o in dst.objects}
NG1 = dst.node_groups[0]
C_CTX = coll("E1_Context_linked")
for n, o in L1.items():
    if n.startswith("CTX_far_"):
        C_CTX.objects.link(o)
with bpy.data.libraries.load(BLEND2, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("BR_Deck", "BR_Structure", "BR_Arches", "BR_Railings", "BR_Lights")]
for c in dst.collections:
    scene.collection.children.link(c)
with bpy.data.libraries.load(BLEND3, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("RD_Asphalt", "RD_Markings", "RD_Kerbs", "RD_Footpaths",
                                                           "RD_Medians", "RD_Drainage", "RD_Bridges")]
for c in dst.collections:
    scene.collection.children.link(c)
log("linked elements 1-3")

# aerial perspective (render only): element 1's haze box is 9 km wide, so its edge showed as a hard, clear band on the
# far sea in the high oblique; element 4 uses the same haze in a 40 km box instead (element 1's box is not linked)
_hz = bpy.data.materials.new("M4_Haze_render_only")
_hz.use_nodes = True
_hz.node_tree.nodes.clear()
_vs = _hz.node_tree.nodes.new("ShaderNodeVolumePrincipled")
_vs.inputs["Density"].default_value = 0.00003
_vs.inputs["Color"].default_value = (0.80, 0.85, 0.92, 1)
_vs.inputs["Anisotropy"].default_value = 0.5
_hz.node_tree.links.new(_vs.outputs[0], _hz.node_tree.nodes.new("ShaderNodeOutputMaterial").inputs["Volume"])
_bm = bmesh.new()
bmesh.ops.create_cube(_bm, size=1.0)
_me = bpy.data.meshes.new("CTX4_haze")
_bm.to_mesh(_me)
_bm.free()
_me.materials.append(_hz)
_ob = bpy.data.objects.new("CTX4_haze", _me)
_ob.location = (700, 700, 140)
_ob.scale = (40000, 40000, 300)
C_CTX.objects.link(_ob)
C_SEA = coll("E4_Sea")
C_INW = coll("E4_InlandWater")
C_BCH = coll("E4_Beach")
C_BOAT = coll("E4_Boats")
C_EXP = coll("E4_Export_flat_water", hide=True)
C_SRC = coll("E4_Sources", hide=True)
C_TER = coll("E4R_Terrain")
C_CAM = coll("CAMERAS")
C_LIT = coll("LIGHTS")


# ======================================================================= shared texture helpers
def tex_sample(b, name, size, pos, rot_deg=47.0, alt=None, want_normal=True):
    """two world-aligned samples (A, B rotated/scaled/offset) blended by noise: colour, roughness, height, normal colour"""
    ims = {k: img(ph(name, k), k == "diff") for k in ("diff", "rough", "nor_gl", "disp")}
    vA = b.vmath("SCALE", pos, scale=1.0 / size)
    rot = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    rot.inputs["Angle"].default_value = math.radians(rot_deg)
    b.link(pos, rot.inputs["Vector"])
    vB = b.vmath("ADD", b.vmath("SCALE", rot.outputs[0], scale=1.0 / (size * 1.37)), (0.371, 0.913, 0.0))
    nf, _ = b.noise(pos, 1.0 / (size * 3.0), 3, 0.6)
    tf = b.c01(b.mad(b.sub(nf, 0.5), 4.0, 0.5))
    col = b.mix(tf, b.image(ims["diff"], vA), b.image(ims["diff"], vB))
    rough = b.mixf(tf, b.sepc(b.image(ims["rough"], vA))[0], b.sepc(b.image(ims["rough"], vB))[0])
    disp = b.mixf(tf, b.sepc(b.image(ims["disp"], vA))[0], b.sepc(b.image(ims["disp"], vB))[0])
    ncol = None
    if want_normal:
        nA = b.image(ims["nor_gl"], vA)
        nB = b.image(ims["nor_gl"], vB)
        nBv = b.vmath("SUBTRACT", b.vmath("SCALE", nB, scale=2.0), (1.0, 1.0, 1.0))
        rr = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
        rr.inputs["Angle"].default_value = -math.radians(rot_deg)
        b.link(nBv, rr.inputs["Vector"])
        nBc = b.vmath("ADD", b.vmath("SCALE", rr.outputs[0], scale=0.5), (0.5, 0.5, 0.5))
        ncol = b.mix(tf, nA, nBc, "VECTOR")
    return col, rough, disp, ncol


def shadow_pass(b, shader):
    """water surfaces let shadow rays through (the volume still attenuates them), so the bed is sun-lit"""
    lp = b.node("ShaderNodeLightPath")
    tr = b.node("ShaderNodeBsdfTransparent")
    mx = b.node("ShaderNodeMixShader")
    b.link(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    b.link(shader, mx.inputs[1])
    b.link(tr.outputs[0], mx.inputs[2])
    return mx.outputs[0]


def mix_shader(b, fac, a, c):
    mx = b.node("ShaderNodeMixShader")
    b._set(mx.inputs[0], fac)
    b.link(a, mx.inputs[1])
    b.link(c, mx.inputs[2])
    return mx.outputs[0]


def water_volume(b, sig_a, sig_s, aniso):
    """homogeneous-per-point volume from absorption / scattering coefficient vectors (1/m)"""
    def split(sig):
        sx = b.sep(sig)
        dens = b.math("MAXIMUM", b.math("MAXIMUM", sx[0], sx[1]), b.math("MAXIMUM", sx[2], 1e-4))
        return dens, b.vmath("DIVIDE", sig, b.comb(dens, dens, dens))
    da, ca = split(sig_a)
    va = b.node("ShaderNodeVolumeAbsorption")
    b.link(b.vmath("SUBTRACT", (1.0, 1.0, 1.0), ca), va.inputs["Color"])
    b.link(da, va.inputs["Density"])
    ds, cs = split(sig_s)
    vs = b.node("ShaderNodeVolumeScatter")
    b.link(cs, vs.inputs["Color"])
    b.link(ds, vs.inputs["Density"])
    vs.inputs["Anisotropy"].default_value = aniso
    ad = b.node("ShaderNodeAddShader")
    b.link(va.outputs[0], ad.inputs[0])
    b.link(vs.outputs[0], ad.inputs[1])
    return ad.outputs[0]


def along(b, pos):
    """alongshore coordinate s = 0.94 y - 0.34 x"""
    p = b.sep(pos)
    return b.mad(p[1], 0.94, b.mul(p[0], -0.34))


def n1d(b, w, seed):
    f, _ = b.noise(None, 1.0, 2.0, 0.5, dims="1D", w=b.add(w, seed * 17.31))
    return f


def sdf_sea(b, pos, interp="Cubic"):
    """shore distance from sea_sdf.png; outside the texture extent the open sea is treated as far offshore (700 m)
    instead of repeating the edge pixels (which drew stray foam lines and a colour seam on the far sea)"""
    x0, y0, x1, y1 = L.SDF_EXTENT
    uv = b.world_uv(pos, x0, y0, x1, y1)
    t = b.sepc(b.image(img(os.path.join(D4, "sea_sdf.png"), False), uv, interp=interp, ext="EXTEND"))[0]
    d = b.mad(t, 800.0, -100.0)
    u_, v_ = b.sep(uv)[0], b.sep(uv)[1]
    ok = b.mul(b.mul(b.sstep(0.0, 0.04, u_), b.sstep(0.0, 0.04, b.sub(1.0, u_))),
               b.mul(b.sstep(0.0, 0.04, v_), b.sstep(0.0, 0.04, b.sub(1.0, v_))))
    return b.mixf(ok, b.math("MAXIMUM", d, 700.0), d)


def shore_d1(b, uv):
    """signed distance (m, + offshore) on the ground grid; uv = ground UVs"""
    t = b.sepc(b.image(img(os.path.join(D4, "shore_d1.png"), False), uv, interp="Cubic", ext="EXTEND"))[0]
    return b.mad(t, 800.0, -100.0)


def runup(b, s):
    """designed swash: present sheet front and the wet high-swash line (m landward of the still waterline)"""
    r = b.add(b.mad(n1d(b, b.mul(s, 1 / 38.0), 3), 7.0, 1.2), b.mul(b.sub(n1d(b, b.mul(s, 1 / 7.0), 4), 0.5), 2.0))
    now = b.mul(r, 0.72)
    hi = b.add(r, 1.4)
    return now, hi


# ======================================================================= sea material
def sea_material(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    geo = b.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    P = b.sep(pos)
    d = sdf_sea(b, pos)
    s = along(b, pos)
    disp = None
    cov = None
    crest_glow = None
    for i, ln in enumerate(WAVES["lines"]):
        na = n1d(b, b.mul(s, 1 / 140.0), 10 + i)
        nh = n1d(b, b.mul(s, 1 / 55.0), 20 + i)
        nbk = n1d(b, b.mul(s, 1 / 33.0), 30 + i)
        di = b.add(ln["d"], b.mul(b.sub(na, 0.5), ln["d_wobble"] * 3.0))
        hi = b.mul(ln["height"], b.math("MAXIMUM", b.math("MINIMUM", b.mad(b.sub(nh, 0.25), 1.6, 0.35), 1.2), 0.2))
        hi = b.mul(hi, b.mad(n1d(b, b.mul(s, 1 / 14.0), 60 + i), 0.8, 0.6))     # short-scale crest variation
        bf = ln["break_fraction"]
        nbk = b.add(nbk, b.mul(b.sub(n1d(b, b.mul(s, 1 / 9.0), 70 + i), 0.5), 0.35))
        brk = b.sstep(0.62 - 0.42 * bf, 0.70 - 0.42 * bf, nbk)
        dl = b.sub(d, di)
        fw = b.mul(ln["front_w"], b.sub(1.0, b.mul(brk, 0.4)))
        front = b.math("EXPONENT", b.mul(-1.0, b.math("POWER", b.math("DIVIDE", dl, fw), 2.0)))
        back = b.math("EXPONENT", b.mul(-1.0, b.math("POWER", b.math("DIVIDE", dl, ln["back_w"]), 2.0)))
        crest = b.mixf(b.math("GREATER_THAN", dl, 0.0), front, back)
        trough = b.mul(-0.16, b.math("EXPONENT", b.mul(-1.0, b.math("POWER", b.math("DIVIDE", b.add(dl, b.mul(fw, 2.3)),
                                                                                         b.mul(fw, 1.6)), 2.0))))
        h = b.mul(hi, b.add(crest, trough))
        disp = h if disp is None else b.add(disp, h)
        # foam: whitewater on the face and crest of breaking sections, trail left behind (seaward), thin spill elsewhere
        face = b.math("EXPONENT", b.mul(-1.0, b.math("POWER", b.math("DIVIDE", b.add(dl, b.mul(fw, 0.1)),
                                                                          b.mul(fw, 0.75)), 2.0)))
        tl = b.mul(ln["foam_trail_m"], b.mad(n1d(b, b.mul(s, 1 / 47.0), 50 + i), 1.4, 0.2))
        trail = b.mul(b.math("GREATER_THAN", dl, 0.0), b.math("EXPONENT", b.math("DIVIDE", b.mul(b.math("MAXIMUM", dl, 0.0), -1.0), tl)))
        c_i = b.mul(brk, b.math("MAXIMUM", face, b.mul(trail, 0.92)))
        spill = b.mul(b.mul(b.sub(1.0, brk), 0.10), b.math("EXPONENT", b.mul(-1.0, b.math("POWER", b.math("DIVIDE", dl, 0.9), 2.0))))
        c_i = b.math("MAXIMUM", c_i, spill)
        cov = c_i if cov is None else b.math("MAXIMUM", cov, c_i)
        g = b.mul(b.mul(b.sub(1.0, brk), hi), b.math("EXPONENT", b.mul(-1.0, b.math("POWER", b.math("DIVIDE", b.add(dl, b.mul(fw, 0.6)), fw), 2.0))))
        crest_glow = g if crest_glow is None else b.math("MAXIMUM", crest_glow, g)
    # swell (refracted, nearly shore-parallel) and wind waves
    sw = WAVES["swell"]
    fade_sw = b.sstep(sw["fade_in_d_m"][0], sw["fade_in_d_m"][1], d)
    ph1 = b.add(b.mul(d, 2 * math.pi / sw["wavelengths_m"][0]), b.mul(n1d(b, b.mul(s, 1 / 300.0), 40), 6.0))
    ph2 = b.mul(b.add(b.mul(d, 0.95), b.mul(s, 0.31)), 2 * math.pi / sw["wavelengths_m"][1])
    swell = b.mul(fade_sw, b.add(b.mul(b.math("SINE", ph1), sw["amplitudes_m"][0]), b.mul(b.math("SINE", ph2), sw["amplitudes_m"][1])))
    wsc = b.node("ShaderNodeMapping")
    wsc.inputs["Scale"].default_value = (1.0, 0.45, 1.0)
    wsc.inputs["Rotation"].default_value = (0, 0, math.radians(-20))
    b.link(pos, wsc.inputs["Vector"])
    wn, _ = b.noise(wsc.outputs[0], 1 / WAVES["wind_waves"]["scale_m"], 5, 0.55)
    wn2, _ = b.noise(wsc.outputs[0], 1 / 1.6, 3, 0.5)
    wind = b.mul(b.sstep(3.0, 25.0, d), b.add(b.mul(b.sub(wn, 0.5), 2 * WAVES["wind_waves"]["amplitude_m"]),
                                                b.mul(b.sub(wn2, 0.5), 0.05)))
    # residual foam in the surf zone (lace from earlier waves), shore foam at the waterline
    rn, _ = b.noise(pos, 1 / 30.0, 3, 0.6)
    res = b.mul(b.mul(b.mul(b.sstep(0.35, 0.65, rn), b.sub(1.0, b.sstep(60.0, 115.0, d))), 0.5), b.sstep(-1.0, 1.0, d))
    rn2, _ = b.noise(pos, 1 / 9.0, 3, 0.6)
    res = b.math("MAXIMUM", res, b.mul(b.mul(b.sub(1.0, b.sstep(15.0, 50.0, d)), b.mad(rn2, 0.35, 0.35)), b.sstep(-1.0, 1.0, d)))
    shore = b.mul(b.mul(0.85, b.math("EXPONENT", b.math("DIVIDE", b.mul(b.math("MAXIMUM", d, 0.0), -1.0), 1.6))),
                  b.sstep(-1.5, 0.3, d))
    cov = b.c01(cov)
    pp = b.sep(pos)
    in_sdf = b.mul(b.mul(b.sstep(-640.0, -480.0, pp[1]), b.sub(1.0, b.sstep(1880.0, 2030.0, pp[1]))),
                   b.sub(1.0, b.sstep(2350.0, 2530.0, pp[0])))       # no surf foam outside the shore-distance field
    cov = b.mul(cov, in_sdf)
    cov_all = b.mul(b.c01(b.math("MAXIMUM", b.math("MAXIMUM", cov, res), shore)), in_sdf)
    # chop on whitewater
    ch, _ = b.noise(pos, 1 / 1.3, 5, 0.62)
    chop = b.mul(b.mul(cov, b.sub(ch, 0.5)), 0.5)
    p = b.sep(pos)
    amp = b.mul(b.mul(b.sstep(1.2, 6.0, d), b.sub(1.0, b.sstep(380.0, 560.0, d))),
                b.mul(b.sstep(-900.0, -600.0, p[1]), b.sub(1.0, b.sstep(2000.0, 2300.0, p[1]))))
    height = b.mul(amp, b.add(b.add(b.add(disp, swell), wind), chop))
    height = b.add(height, b.mul(b.mul(cov_all, 0.03), b.sstep(0.5, 3.0, d)))
    dn = b.node("ShaderNodeDisplacement")
    dn.inputs["Midlevel"].default_value = 0.0
    dn.inputs["Scale"].default_value = 1.0
    b.link(height, dn.inputs["Height"])
    # foam pattern: two samples of the generated lace texture
    ftex = img(os.path.join(TEX4, "foam.png"), False)
    fA = b.sepc(b.image(ftex, b.vmath("MULTIPLY", pos, (1 / 8.0, 1 / 8.0, 0))))
    rot = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    rot.inputs["Angle"].default_value = math.radians(71)
    b.link(pos, rot.inputs["Vector"])
    fB = b.sepc(b.image(ftex, b.vmath("ADD", b.vmath("MULTIPLY", rot.outputs[0], (1 / 19.0, 1 / 13.0, 0)), (0.3, 0.7, 0))))
    pat = b.add(b.add(b.mul(fA[0], 0.5), b.mul(fB[1], 0.55)), b.mul(fA[2], 0.2))
    foam = b.sstep(0.0, 0.22, b.sub(pat, b.mul(b.sub(1.0, cov_all), 1.05)))
    foam = b.math("MAXIMUM", foam, b.sstep(0.82, 0.97, cov))
    # water surface
    cam = b.node("ShaderNodeCameraData")
    rough = b.add(b.mixf(b.sstep(120.0, 2500.0, cam.outputs["View Distance"]), 0.018, 0.10), b.mul(cov_all, 0.08))
    rp, _ = b.noise(pos, 1 / 0.35, 4, 0.55)
    nrm = b.bump(rp, 0.06, 0.05)
    wat = b.node("ShaderNodeBsdfPrincipled")
    wat.inputs["Base Color"].default_value = (1, 1, 1, 1)
    wat.inputs["Transmission Weight"].default_value = 1.0
    wat.inputs["IOR"].default_value = 1.333
    b.link(rough, wat.inputs["Roughness"])
    b.link(nrm, wat.inputs["Normal"])
    # aerated water around whitewater: milky green
    aer = b.node("ShaderNodeBsdfPrincipled")
    aer.inputs["Base Color"].default_value = (0.36, 0.46, 0.40, 1)
    aer.inputs["Roughness"].default_value = 0.25
    b.link(nrm, aer.inputs["Normal"])
    sh = mix_shader(b, b.mul(b.c01(b.add(b.mul(cov_all, 0.55), b.mul(crest_glow, 0.35))), 0.6), wat.outputs[0], aer.outputs[0])
    fb = b.node("ShaderNodeBsdfPrincipled")
    b.link(b.mix(fA[2], (0.70, 0.72, 0.70, 1), (0.86, 0.87, 0.86, 1)), fb.inputs["Base Color"])
    fb.inputs["Roughness"].default_value = 0.6
    fb.inputs["Subsurface Weight"].default_value = 0.2
    fb.inputs["Subsurface Radius"].default_value = (0.04, 0.05, 0.05)
    sh = mix_shader(b, foam, sh, fb.outputs[0])
    sh = shadow_pass(b, sh)
    # volume: turbid, sediment-laden green-brown near the shore, clearer blue-green offshore
    vgeo = b.node("ShaderNodeNewGeometry")
    vpos = vgeo.outputs["Position"]
    vd = sdf_sea(b, vpos, interp="Linear")
    tn, _ = b.noise(vpos, 1 / 70.0, 3, 0.5)
    turb = b.mul(b.mixf(b.sstep(25.0, 480.0, vd), 1.25, 0.07), b.mad(tn, 0.9, 0.55))
    turb = b.add(turb, b.mul(b.sub(1.0, b.sstep(5.0, 100.0, vd)), 0.6))
    sig_a = b.vmath("ADD", (0.34, 0.065, 0.03), b.vmath("SCALE", (0.07, 0.17, 0.42), scale=turb))
    sig_s = b.vmath("ADD", (0.002, 0.004, 0.009), b.vmath("SCALE", (0.85, 0.92, 0.70), scale=turb))
    vol = water_volume(b, sig_a, sig_s, 0.55)
    out = b.node("ShaderNodeOutputMaterial")
    b.link(sh, out.inputs["Surface"])
    b.link(vol, out.inputs["Volume"])
    b.link(dn.outputs[0], out.inputs["Displacement"])
    mat.displacement_method = "BOTH"
    mat.cycles.volume_step_rate = 4.0
    return mat


M_SEA = sea_material("M4_Sea")
log("sea material")


# ======================================================================= swash sheet material
def swash_material():
    mat = bpy.data.materials.new("M4_Swash")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    geo = b.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    uvn = b.node("ShaderNodeUVMap", uv_map="UVMap")
    ld = b.mul(shore_d1(b, uvn.outputs[0]), -1.0)       # landward distance
    s = along(b, pos)
    now, hi = runup(b, s)
    edge_n, _ = b.noise(pos, 1 / 0.6, 4, 0.6)
    front = b.add(now, b.mul(b.sub(edge_n, 0.5), 0.5))
    alpha = b.sub(1.0, b.sstep(b.sub(front, 0.05), front, ld))
    band = b.mul(b.sstep(b.sub(front, 1.1), b.sub(front, 0.15), ld), alpha)
    ftex = img(os.path.join(TEX4, "foam.png"), False)
    fl = b.sepc(b.image(ftex, b.vmath("MULTIPLY", pos, (1 / 5.0, 1 / 5.0, 0))))
    bn_, _ = b.noise(pos, 1 / 2.5, 3, 0.5)
    cov = b.math("MAXIMUM", b.mul(band, b.mad(bn_, 0.5, 0.45)), b.mul(b.sstep(-3.0, 3.0, ld), 0.22))
    fl2 = b.sepc(b.image(ftex, b.vmath("MULTIPLY", pos, (1 / 2.2, 1 / 2.2, 0))))
    blob, _ = b.noise(pos, 1 / 0.8, 4, 0.6)
    pat = b.add(b.add(b.mul(fl[0], 0.32), b.mul(fl2[0], 0.22)), b.add(b.mul(fl[1], 0.45), b.mul(fl2[2], 0.06)))
    pat = b.add(pat, b.mul(b.sub(blob, 0.5), 0.6))
    dens = b.sub(pat, b.mul(b.sub(1.0, cov), 1.05))
    foam = b.sstep(-0.06, 0.32, dens)                      # soft edges: thin foam fades into the water
    thick = b.sstep(0.12, 0.45, dens)                      # dense, bright core only where the lace is thick
    # flow streaks (cross-shore backwash lines) in the sheet normal
    mp = b.node("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.5, 0.35, 1.0)
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(-20))
    b.link(pos, mp.inputs["Vector"])
    st, _ = b.noise(mp.outputs[0], 1 / 0.25, 3, 0.5)
    rp, _ = b.noise(pos, 1 / 0.12, 3, 0.5)
    nrm = b.bump(b.add(b.mul(st, 1.0), b.mul(rp, 0.4)), 0.12, 0.02)
    wat = b.node("ShaderNodeBsdfPrincipled")
    wat.inputs["Base Color"].default_value = (0.93, 0.96, 0.92, 1)
    wat.inputs["Transmission Weight"].default_value = 1.0
    wat.inputs["IOR"].default_value = 1.333
    wat.inputs["Roughness"].default_value = 0.025
    b.link(nrm, wat.inputs["Normal"])
    fb = b.node("ShaderNodeBsdfPrincipled")
    # thin foam is a greyish, sand-tinted bubble film; thick foam bright; bubbles give it a fine bumpy sparkle
    bv = b.mul(fl2[2], 0.35)                                 # bubbles only a faint brightness variation (no polka dots)
    b.link(b.mix(thick, b.mix(bv, (0.46, 0.45, 0.40, 1), (0.58, 0.57, 0.52, 1)),
                 b.mix(bv, (0.70, 0.70, 0.67, 1), (0.82, 0.82, 0.80, 1))), fb.inputs["Base Color"])
    fb.inputs["Roughness"].default_value = 0.45
    fb.inputs["Subsurface Weight"].default_value = 0.15
    bt = b.sepc(b.image(ftex, b.vmath("MULTIPLY", pos, (1 / 0.9, 1 / 0.9, 0))))
    b.link(b.bump(b.add(b.mul(bt[2], 0.4), b.mul(fl[1], 0.6)), 0.3, 0.004), fb.inputs["Normal"])
    sh = mix_shader(b, b.mul(foam, b.mad(thick, 0.35, 0.65)), wat.outputs[0], fb.outputs[0])
    sh = shadow_pass(b, sh)
    tr = b.node("ShaderNodeBsdfTransparent")
    sh = mix_shader(b, alpha, tr.outputs[0], sh)
    out = b.node("ShaderNodeOutputMaterial")
    b.link(sh, out.inputs["Surface"])
    return mat


M_SWASH = swash_material()


# ======================================================================= inland water (Cooum, canals, ponds)
def murky_material(name, sig_a, sig_s, scum_col, algae=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    geo = b.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    uv = b.node("ShaderNodeUVMap", uv_map="UVMap").outputs[0]
    BK = b.sepc(b.image(img(os.path.join(D4, "bank_masks.png"), False), uv))
    # wind streaks: elongated lanes of rougher water (sea breeze from the east) and glassy slicks near the banks
    mp = b.node("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.12, 1.0, 1.0)
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(8))
    b.link(pos, mp.inputs["Vector"])
    lane, _ = b.noise(mp.outputs[0], 1 / 9.0, 3, 0.55)
    lane = b.mul(b.sstep(0.40, 0.54, lane), b.sub(1.0, b.mul(BK[0], 0.8)))
    # wind ripples: crests across the (easterly) breeze, i.e. elongated north-south; larger cat's-paw patches on top
    r1, _ = b.noise(b.vmath("MULTIPLY", pos, (1.0, 0.35, 1.0)), 1 / 0.45, 3, 0.5)
    r2, _ = b.noise(b.vmath("MULTIPLY", pos, (1.0, 0.5, 1.0)), 1 / 2.2, 2, 0.5)
    cat, _ = b.noise(pos, 1 / 25.0, 2, 0.5)
    gust = b.c01(b.add(lane, b.mul(b.sstep(0.5, 0.65, cat), 0.6)))
    hgt = b.add(b.mul(r1, b.mad(gust, 0.7, 0.3)), b.mul(r2, 0.6))
    nrm = b.bump(hgt, b.mad(gust, 0.45, 0.12), 0.08)
    wat = b.node("ShaderNodeBsdfPrincipled")
    wat.inputs["Base Color"].default_value = (1, 1, 1, 1)
    wat.inputs["Transmission Weight"].default_value = 1.0
    wat.inputs["IOR"].default_value = 1.333
    camd = b.node("ShaderNodeCameraData")
    b.link(b.add(b.mixf(gust, 0.05, 0.12), b.mul(b.sstep(40.0, 900.0, camd.outputs["View Distance"]), 0.07)),
           wat.inputs["Roughness"])
    b.link(nrm, wat.inputs["Normal"])
    # scum film and dirty froth near the banks (patchy), green algae film for still ponds
    sn, _ = b.noise(pos, 1 / 3.0, 4, 0.6)
    sn2, _ = b.noise(pos, 1 / 0.7, 3, 0.6)
    scum = b.mul(b.mul(b.sstep(0.55, 0.95, BK[0]), b.sstep(0.58, 0.66, b.add(b.mul(sn, 0.8), b.mul(sn2, 0.25)))), 0.75)
    if algae:
        scum = b.math("MAXIMUM", scum, b.mul(b.sstep(0.45, 0.6, sn), algae))
    fb = b.node("ShaderNodeBsdfPrincipled")
    b.link(b.mix(sn2, scum_col, (scum_col[0] * 1.6, scum_col[1] * 1.5, scum_col[2] * 1.3, 1)), fb.inputs["Base Color"])
    fb.inputs["Roughness"].default_value = 0.45
    b.link(nrm, fb.inputs["Normal"])
    sh = mix_shader(b, scum, wat.outputs[0], fb.outputs[0])
    froth_n, _ = b.noise(b.vmath("MULTIPLY", pos, (0.4, 1.0, 1.0)), 1 / 1.2, 5, 0.65)
    fpatch, _ = b.noise(pos, 1 / 18.0, 2, 0.5)
    froth = b.mul(b.mul(b.sstep(0.8, 0.97, BK[0]), b.sstep(0.74, 0.78, froth_n)), b.mul(b.sstep(0.55, 0.65, fpatch), 0.7))
    fr = b.node("ShaderNodeBsdfPrincipled")
    fr.inputs["Base Color"].default_value = (0.40, 0.37, 0.30, 1)
    fr.inputs["Roughness"].default_value = 0.6
    sh = mix_shader(b, froth, sh, fr.outputs[0])
    sh = shadow_pass(b, sh)
    vol = water_volume(b, sig_a, sig_s, 0.3)
    out = b.node("ShaderNodeOutputMaterial")
    b.link(sh, out.inputs["Surface"])
    b.link(vol, out.inputs["Volume"])
    return mat


M_COOUM = murky_material("M4_Cooum", (2.3, 1.95, 2.7), (0.36, 0.42, 0.22), (0.06, 0.065, 0.035, 1))
M_POND = murky_material("M4_Pond", (1.9, 1.3, 2.5), (0.24, 0.42, 0.16), (0.05, 0.08, 0.025, 1), algae=0.5)

# ======================================================================= ground material (element-1 layers + new beach)
SAND_SCALE = {"dense_sand": 1.8, "damp_beach_sand_02": 1.87, "damp_beach_sand": 2.0}


def ground_material(name, method):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    D1 = L.D1
    uv = b.node("ShaderNodeUVMap", uv_map="UVMap").outputs[0]
    geo = b.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    P = b.sep(pos)
    n1, nc = b.noise(pos, 1 / 3.5, 3, 0.6)
    uvd = b.vmath("ADD", uv, b.vmath("SCALE", b.vmath("SUBTRACT", nc, (0.5, 0.5, 0.5)), scale=1.8 / L.N))
    A = b.sepc(b.image(img(os.path.join(D1, "masks_a.png"), False), uvd))
    B = b.sepc(b.image(img(os.path.join(D1, "masks_b.png"), False), uvd))
    Cc = b.sepc(b.image(img(os.path.join(D1, "masks_c.png"), False), uv))
    Dd = b.sepc(b.image(img(os.path.join(D1, "masks_d.png"), False), uvd))
    grp = b.node("ShaderNodeGroup", node_tree=NG1)
    for sock, key in ((A[0], "dry"), (A[1], "wet"), (A[2], "grass"), (B[0], "soil"), (B[1], "mud"), (B[2], "stone"),
                      (Cc[0], "graded"), (Cc[1], "wetness"), (Cc[2], "depth"), (Dd[0], "trample"), (Dd[1], "wrack"),
                      (Dd[2], "groyne")):
        b.link(sock, grp.inputs[key])
    bm_im = img(os.path.join(D4, "beach_masks.png"), False)
    bm_im.alpha_mode = "CHANNEL_PACKED"
    bmn = b.node("ShaderNodeTexImage", image=bm_im)
    b.link(uvd, bmn.inputs["Vector"])
    BM = b.sepc(bmn.outputs["Color"])
    OVR = bmn.outputs["Alpha"]
    BK = b.sepc(b.image(img(os.path.join(D4, "bank_masks.png"), False), uv))
    ld = b.mul(shore_d1(b, uv), -1.0)
    s = along(b, pos)
    now, hi = runup(b, s)
    sandW = b.math("MAXIMUM", b.c01(b.add(A[0], A[1])), OVR)
    trmp = b.math("MAXIMUM", Dd[0], b.mul(OVR, BM[1]))
    # ---- sand colour: dry (dense_sand + brightened damp variant), damp, wet / saturated
    dC, dR, dH, dN = tex_sample(b, "dense_sand", 1.8, pos)
    aC, _, aH, _ = tex_sample(b, "damp_beach_sand", 2.0, b.vmath("ADD", pos, (13.1, 5.7, 0)), rot_deg=23, want_normal=False)
    vf, _ = b.noise(pos, 1 / 11.0, 4, 0.6)
    vfac = b.mul(b.c01(b.mad(b.sub(vf, 0.5), 3.5, 0.5)), 0.3)
    dryC = b.mix(vfac, b.hsv(dC, 0.5, 1.18, 1.02), b.hsv(aC, 0.5, 0.9 * 1.18, 1.45 * 1.02))
    wC, wR, wH, wN = tex_sample(b, "damp_beach_sand_02", 1.87, pos)
    wetC = b.hsv(wC, 0.503, 1.45, 1.0)
    # moisture: element-1 wetness, the high-swash line, mottled
    mot, _ = b.noise(pos, 1 / 2.5, 4, 0.6)
    damp = b.c01(b.add(b.mul(Cc[1], 1.0), b.mul(b.sub(mot, 0.5), 0.35)))
    damp = b.math("MAXIMUM", damp, b.sub(1.0, b.sstep(hi, b.add(hi, 4.0), ld)))
    dry_p, _ = b.noise(pos, 1 / 1.6, 4, 0.6)
    sheen = b.mul(b.sstep(b.sub(now, 0.3), now, ld), b.sub(1.0, b.sstep(b.sub(hi, 1.8), hi, ld)))
    sheen = b.mul(sheen, b.sstep(0.42, 0.58, b.add(dry_p, b.mul(b.sub(1.0, b.lin(ld, now, hi)), 0.25))))
    under = b.sub(1.0, b.sstep(b.sub(now, 0.2), b.add(now, 0.2), ld))
    col = b.mix(b.sstep(0.25, 0.75, damp), dryC, b.mix(1.0, wetC, (0.86, 0.84, 0.82, 1), blend="MULTIPLY"))
    col = b.mix(b.math("MAXIMUM", sheen, under), col, b.mix(1.0, col, (0.72, 0.70, 0.68, 1), blend="MULTIPLY"))
    # heavy-mineral (dark) streaks along the berm and swash zone
    hmm = b.node("ShaderNodeMapping")
    hmm.inputs["Scale"].default_value = (1.0, 0.12, 1.0)
    hmm.inputs["Rotation"].default_value = (0, 0, math.radians(-20.5))
    b.link(pos, hmm.inputs["Vector"])
    hn, _ = b.noise(hmm.outputs[0], 1 / 1.1, 5, 0.62)
    hmin = b.mul(b.sstep(0.60, 0.70, hn), b.mul(b.sstep(1.0, 4.0, ld), b.sub(1.0, b.sstep(20.0, 32.0, ld))))
    col = b.mix(b.mul(hmin, 0.55), col, b.mix(1.0, col, (0.50, 0.44, 0.46, 1), blend="MULTIPLY"))
    # wrack line darkening (element-1 mask), trampled sand slightly darker / dustier
    wn, _ = b.noise(pos, 1 / 0.6, 4, 0.7)
    wk = b.c01(b.mul(Dd[1], b.mad(wn, 2.2, -0.6)))
    det, _ = b.noise(pos, 1 / 0.07, 3, 0.6)                  # fine organic detritus / sand-flecked weed bits
    wk = b.c01(b.add(wk, b.mul(b.mul(Dd[1], b.sstep(0.58, 0.68, det)), 0.8)))
    col = b.mix(b.mul(wk, 0.8), col, (0.075, 0.062, 0.042, 1))
    col = b.mix(b.mul(trmp, 0.35), col, b.mix(1.0, col, (0.88, 0.86, 0.84, 1), blend="MULTIPLY"))
    # macro brightness variation (as element 1) so the sand is not flat at mid distance
    mac1, _ = b.noise(pos, 1 / 90.0, 3, 0.5)
    mac2, _ = b.noise(pos, 1 / 17.0, 4, 0.55)
    mac3, _ = b.noise(pos, 1 / 3.2, 4, 0.55)
    m = b.add(b.add(b.mul(b.sub(mac1, 0.5), 0.40), b.mul(b.sub(mac2, 0.5), 0.26)), b.mul(b.sub(mac3, 0.5), 0.12))
    col = b.hsv(col, 0.5, b.add(1.0, b.mul(m, 0.5)), b.add(1.0, m))
    # shell / grit flecks
    vo = b.voronoi(b.vmath("MULTIPLY", pos, (1.0, 1.6, 1.0)), 1 / 0.022)
    rc = b.sepc(vo[1])
    fleck = b.mul(b.math("LESS_THAN", rc[0], b.add(0.004, b.mul(BM[2], 0.05))), b.math("LESS_THAN", vo[0], 0.3))
    fleck = b.mul(b.mul(fleck, b.sub(1.0, b.sstep(0.3, 0.7, damp))), b.mad(rc[2], 0.5, 0.35))
    fcol = b.mix(rc[1], (0.66, 0.62, 0.55, 1), (0.55, 0.46, 0.42, 1))
    fcol = b.mix(b.math("GREATER_THAN", rc[2], 0.8), fcol, (0.16, 0.15, 0.15, 1))
    col = b.mix(fleck, col, fcol)
    # ---- micro relief (metres): wind ripples, footprints, scuffs, backwash rills
    rp = b.sepc(b.image(img(os.path.join(TEX4, "ripples.png"), False), b.vmath("MULTIPLY", pos, (1 / 3.0, 1 / 3.0, 0))))
    wetish = b.sstep(0.35, 0.75, b.math("MAXIMUM", damp, sheen))
    fpdens = BM[1]
    fp_im = img(os.path.join(TEX4, "footprints.png"), False)
    fpA = b.sepc(b.image(fp_im, b.vmath("MULTIPLY", pos, (1 / 6.0, 1 / 6.0, 0))))
    rot = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    rot.inputs["Angle"].default_value = math.radians(63)
    b.link(pos, rot.inputs["Vector"])
    fpB = b.sepc(b.image(fp_im, b.vmath("ADD", b.vmath("MULTIPLY", rot.outputs[0], (1 / 6.0, 1 / 6.0, 0)), (0.41, 0.17, 0))))
    sel, _ = b.noise(pos, 1 / 9.0, 2, 0.5)
    sel = b.sstep(0.45, 0.55, sel)
    fR, fG, fB_ = (b.mixf(sel, fpA[k], fpB[k]) for k in range(3))
    a_sp = b.sstep(0.04, 0.32, fpdens)
    a_dn = b.sstep(0.30, 0.80, fpdens)
    h_soft = b.add(b.mul(a_sp, b.mul(b.sub(fG, 0.5), 0.08)), b.mul(a_dn, b.mul(b.sub(fR, 0.5), 0.08)))
    h_crisp = b.mul(a_sp, b.mul(b.sub(fB_, 0.5), 0.08))
    h_fp = b.mul(b.mixf(wetish, h_soft, h_crisp), b.sstep(b.add(now, 0.4), hi, ld))
    pitdark = b.mul(b.c01(b.mul(h_fp, -40.0)), b.sub(1.0, wetish))
    col = b.mix(b.mul(pitdark, 0.22), col, b.mix(1.0, col, (0.80, 0.77, 0.72, 1), blend="MULTIPLY"))
    h_rip = b.mul(b.mul(b.sub(rp[0], 0.65), 0.010), b.mul(b.mul(BM[0], b.sub(1.0, wetish)), b.sub(1.0, b.mul(a_dn, 0.85))))
    hum, _ = b.noise(pos, 1 / 0.9, 4, 0.6)
    scf, _ = b.noise(pos, 1 / 0.22, 3, 0.55)
    h_hum = b.add(b.mul(b.mul(b.sub(hum, 0.6), 0.05), b.sub(1.0, wetish)),
                  b.mul(b.mul(b.sub(scf, 0.5), 0.008), b.add(Dd[0], 0.15)))
    rl = b.node("ShaderNodeMapping")
    rl.inputs["Scale"].default_value = (3.0, 0.25, 1.0)
    rl.inputs["Rotation"].default_value = (0, 0, math.radians(-20.5))
    b.link(pos, rl.inputs["Vector"])
    rill, _ = b.noise(rl.outputs[0], 1 / 0.3, 3, 0.5)
    h_rill = b.mul(b.mul(b.sub(rill, 0.5), 0.004), b.math("MAXIMUM", sheen, under))
    h_tex = b.mul(b.sub(dH, 0.5), 0.012)
    h = b.add(b.add(b.add(h_fp, h_rip), b.add(h_hum, h_rill)), b.mul(h_tex, b.sub(1.0, wetish)))
    h = b.math("MINIMUM", h, 0.004)
    h = b.mul(h, b.mul(sandW, b.sub(1.0, Cc[0])))
    # puddles: water standing in footprint pits on the damp / sheen sand
    pud = b.mul(b.mul(wetish, b.math("LESS_THAN", h_fp, -0.009)), b.sstep(0.3, 0.9, damp))
    rough = b.mixf(b.sstep(0.25, 0.75, damp), b.mad(dR, 0.25, 0.72), b.mad(wR, 0.4, 0.28))
    sn, _ = b.noise(pos, 1 / 0.8, 3, 0.5)
    rough = b.mixf(sheen, rough, b.mad(sn, 0.22, 0.08))
    rough = b.mixf(under, rough, 0.08)
    rough = b.mixf(pud, rough, 0.03)
    col = b.mix(pud, col, b.mix(1.0, col, (0.8, 0.8, 0.8, 1), blend="MULTIPLY"))
    nmix = b.mix(b.sstep(0.25, 0.75, damp), dN, wN, "VECTOR")
    nm = b.node("ShaderNodeNormalMap", uv_map="UVMap")
    nm.inputs["Strength"].default_value = 0.8
    b.link(b.mix(b.mul(b.math("MAXIMUM", sheen, pud), 0.55), nmix, (0.5, 0.5, 1.0), "VECTOR"), nm.inputs["Color"])
    sb = b.node("ShaderNodeBsdfPrincipled")
    b.link(col, sb.inputs["Base Color"])
    b.link(b.c01(rough), sb.inputs["Roughness"])
    b.link(nm.outputs[0], sb.inputs["Normal"])
    b.link(b.mixf(damp, 0.4, 0.55), sb.inputs["Specular IOR Level"])
    shader = mix_shader(b, b.sstep(0.3, 0.7, sandW), grp.outputs["BSDF"], sb.outputs[0])
    # ---- stained band on the river revetments / banks: algae at the waterline, dark wet stain, dried scum line
    zz = P[2]
    bn, _ = b.noise(pos, 1 / 0.5, 4, 0.6)
    zb = b.add(zz, b.mul(b.sub(bn, 0.5), 0.12))
    bank = b.mul(b.sstep(0.0, 0.25, BK[2]), b.c01(b.add(B[2], B[1])))
    stain = b.mul(bank, b.mul(b.sstep(-0.6, -0.1, zz), b.sub(1.0, b.sstep(0.55, 0.80, zb))))
    scum_line = b.mul(bank, b.mul(b.sstep(0.62, 0.70, zb), b.sub(1.0, b.sstep(0.74, 0.86, zb))))
    # the band keeps the masonry texture (rock_wall_08, as element 1): darkened, greener at the waterline, wet-glossy
    rC, rR, rH, rN = tex_sample(b, "rock_wall_08", 1.8, pos)
    tint = b.mix(b.sstep(0.0, 0.12, zb), (0.42, 0.55, 0.22, 1), (0.40, 0.38, 0.34, 1))
    scol = b.mix(1.0, rC, tint, blend="MULTIPLY")
    st = b.node("ShaderNodeBsdfPrincipled")
    b.link(scol, st.inputs["Base Color"])
    b.link(b.mixf(b.sstep(0.05, 0.5, zb), b.mad(rR, 0.2, 0.08), b.mad(rR, 0.4, 0.3)), st.inputs["Roughness"])
    st.inputs["Specular IOR Level"].default_value = 0.6
    nm_r = b.node("ShaderNodeNormalMap", uv_map="UVMap")
    b.link(rN, nm_r.inputs["Color"])
    b.link(nm_r.outputs[0], st.inputs["Normal"])
    shader = mix_shader(b, b.mul(stain, 0.85), shader, st.outputs[0])
    # dried scum / salt line: thin, broken, only on the stone faces (not in the joints)
    bn2, _ = b.noise(pos, 1 / 0.9, 4, 0.65)
    scum_col = b.mix(1.0, rC, (1.35, 1.32, 1.22, 1), blend="MULTIPLY")
    sl = b.node("ShaderNodeBsdfPrincipled")
    b.link(scum_col, sl.inputs["Base Color"])
    sl.inputs["Roughness"].default_value = 0.9
    b.link(nm_r.outputs[0], sl.inputs["Normal"])
    shader = mix_shader(b, b.mul(b.mul(scum_line, b.sstep(0.5, 0.62, bn2)), b.sstep(0.35, 0.6, rH)), shader, sl.outputs[0])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(shader, out.inputs["Surface"])
    dn = b.node("ShaderNodeDisplacement")
    dn.inputs["Midlevel"].default_value = 0.0
    dn.inputs["Scale"].default_value = 1.0
    b.link(h, dn.inputs["Height"])
    b.link(dn.outputs[0], out.inputs["Displacement"])
    mat.displacement_method = method
    return mat


M_GROUND_D = ground_material("M4_Ground_displaced", "BOTH")
M_GROUND_B = ground_material("M4_Ground_bump", "BUMP")
log("ground materials")

# ======================================================================= render terrain (linked element-1 meshes)
DISP_TILES = {"T_ground_3_0", "T_ground_3_1", "T_ground_2_0", "T_ground_2_1", "T_ground_1_0"}
for n in T_NAMES:
    src = L1[n]
    ob = bpy.data.objects.new("E4R_" + n, src.data)
    ob.matrix_basis = src.matrix_basis.copy()     # linked objects outside the scene have no evaluated matrix_world
    disp = n in DISP_TILES
    ob.material_slots[0].link = "OBJECT"
    ob.material_slots[0].material = M_GROUND_D if disp else M_GROUND_B
    if disp:
        md = ob.modifiers.new("adaptive", "SUBSURF")
        md.subdivision_type = "SIMPLE"
        md.levels = 0
        md.render_levels = 4
        md.use_adaptive_subdivision = True
        md.adaptive_space = "PIXEL"
        md.adaptive_pixel_size = 1.5
    ob["render_only"] = "element-1 mesh (linked) shown with the element-4 ground material"
    C_TER.objects.link(ob)
for n, o in L1.items():
    if n == "W_cooum" or n.startswith("W_pond_"):
        ob = bpy.data.objects.new(n.replace("W_", "W4_"), o.data)
        ob.matrix_basis = o.matrix_basis.copy()
        ob.location.z -= 0.003            # the sea surface wins where the two overlap in the mouth opening
        ob.material_slots[0].link = "OBJECT"
        ob.material_slots[0].material = M_COOUM if n == "W_cooum" else M_POND
        ob["water_level_m"] = 0.0 if n == "W_cooum" else float(o.matrix_basis.translation.z + o.data.vertices[0].co.z)
        C_INW.objects.link(ob)
log("terrain + inland water objects")

# ======================================================================= sea meshes
def load_mask(path):
    im = bpy.data.images.load(path, check_existing=True)
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    return px.reshape(h, w, 4)[..., 0]


SEA_SURF = load_mask(os.path.join(D4, "sea_surface_mask.png")) > 0.5   # row 0 = south, ground grid
RX0, RX1, RY0, RY1, BLK = 840.0, 2616.0, -1020.0, 2436.0, 24.0       # near-sea rectangle, 24 m blocks
bx = np.arange(RX0, RX1, BLK)
by = np.arange(RY0, RY1, BLK)
BXc, BYc = np.meshgrid(bx + BLK / 2, by + BLK / 2)
# block minimum sdf (sampled on a 6 m lattice inside each block)
mins = np.full(BXc.shape, 1e9)
for ox in np.linspace(-BLK / 2, BLK / 2, 5):
    for oy in np.linspace(-BLK / 2, BLK / 2, 5):
        mins = np.minimum(mins, L.sea_sdf(BXc + ox, BYc + oy))
near_blk = mins < 600.0
# fine 2 m grid over the near blocks
xs = np.arange(RX0, RX1 + 0.001, 2.0)
ys = np.arange(RY0, RY1 + 0.001, 2.0)
X, Y = np.meshgrid(xs, ys)
cx, cy = X[:-1, :-1] + 1.0, Y[:-1, :-1] + 1.0
blk_i = np.clip(((cy - RY0) // BLK).astype(int), 0, len(by) - 1)
blk_j = np.clip(((cx - RX0) // BLK).astype(int), 0, len(bx) - 1)
keep = near_blk[blk_i, blk_j]
inside = (cx > -149) & (cx < 1549) & (cy > -149) & (cy < 1549)
gi = np.clip(np.round(cy + L.M).astype(int), 0, L.N - 1)
gj = np.clip(np.round(cx + L.M).astype(int), 0, L.N - 1)
from_mask = np.zeros_like(keep)
# dilate the element-1 sea polygon by one cell so the sea meets the Cooum surface without gaps
sm = SEA_SURF.copy()
for dy_ in (-2, -1, 0, 1, 2):
    for dx_ in (-2, -1, 0, 1, 2):
        sm |= np.roll(np.roll(SEA_SURF, dy_, 0), dx_, 1)
from_mask = sm[gi, gj]
coastal_land = zat(cx, cy) > 0.6
far_ok = L.sea_sdf(cx, cy) > -30.0
keep &= np.where(inside, from_mask & ~coastal_land, far_ok)
me, used = L.mesh_from_grid("W4_sea_near", X, Y, np.zeros_like(X), keep=keep)
me.materials.append(M_SEA)
ob = bpy.data.objects.new("W4_sea_near", me)
md = ob.modifiers.new("adaptive", "SUBSURF")
md.subdivision_type = "SIMPLE"
md.levels = 0
md.render_levels = 6
md.use_adaptive_subdivision = True
md.adaptive_space = "PIXEL"
md.adaptive_pixel_size = 2.0
M_SEA.max_vertex_displacement = 1.6
C_SEA.objects.link(ob)
REPORT["sea_near_quads"] = int(keep.sum())
log("sea near quads", int(keep.sum()))
# far sea: coarse blocks of the rectangle not covered by the near grid + an outer ring (all flat, no displacement there)
bm = bmesh.new()
for i in range(len(by)):
    for j in range(len(bx)):
        if near_blk[i, j]:
            continue
        x0, y0 = bx[j], by[i]
        vs = [bm.verts.new(v) for v in ((x0, y0, 0), (x0 + BLK, y0, 0), (x0 + BLK, y0 + BLK, 0), (x0, y0 + BLK, 0))]
        bm.faces.new(vs)
O = 16000.0
for (ax0, ay0, ax1, ay1) in ((RX1, -O, O, O), (RX0, -O, RX1, RY0), (RX0, RY1, RX1, O)):
    vs = [bm.verts.new(v) for v in ((ax0, ay0, 0), (ax1, ay0, 0), (ax1, ay1, 0), (ax0, ay1, 0))]
    bm.faces.new(vs)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.01)
me = bpy.data.meshes.new("W4_sea_far")
bm.to_mesh(me)
bm.free()
me.materials.append(M_SEA)
ob = bpy.data.objects.new("W4_sea_far", me)
C_SEA.objects.link(ob)
# beyond the 4 km element-1 context terrain on the land side: a plain far-land plane well below every bed (render only;
# element 1 used one sea ring everywhere, which put sea water over the Cooum when its own water is replaced)
bm = bmesh.new()
vs = [bm.verts.new(v) for v in ((-O, -O, -12.0), (O, -O, -12.0), (O, O, -12.0), (-O, O, -12.0))]   # also the
# bed of the open sea beyond the 4 km context terrain (otherwise the far sea had no bottom and showed a hard edge)
bm.faces.new(vs)
me = bpy.data.meshes.new("CTX4_far_land_plane")
bm.to_mesh(me)
bm.free()
M_FARLAND = bpy.data.materials.new("M4_far_land_render_only")
M_FARLAND.use_nodes = True
M_FARLAND.node_tree.nodes.clear()
_bs = M_FARLAND.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
_bs.inputs["Base Color"].default_value = (0.16, 0.145, 0.12, 1)
_bs.inputs["Roughness"].default_value = 1.0
M_FARLAND.node_tree.links.new(_bs.outputs[0], M_FARLAND.node_tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
me.materials.append(M_FARLAND)
ob = bpy.data.objects.new("CTX4_far_land_plane", me)
C_SEA.objects.link(ob)

# export copy: the flat sea surface inside the slice (Unreal: water body / WPO shader, see water_shader_notes.md)
xs_e = np.arange(0, 1400.001, 4.0)
Xe, Ye = np.meshgrid(xs_e, xs_e)
cxe, cye = Xe[:-1, :-1] + 2, Ye[:-1, :-1] + 2
ke = sm[np.round(cye + L.M).astype(int), np.round(cxe + L.M).astype(int)] & (zat(cxe, cye) < 0.6)
me, used = L.mesh_from_grid("W4_sea_slice", Xe, Ye, np.zeros_like(Xe), keep=ke, uv=L.uv_of(Xe, Ye))
me.materials.append(M_SEA)
ob = bpy.data.objects.new("W4_sea_slice", me)
ob["unreal_location_cm"] = [1020000, -2585000, 0]
ob["note"] = "flat export surface; waves, foam and colour come from the water material (water_shader_notes.md)"
C_EXP.objects.link(ob)
log("sea far + export")

# ======================================================================= swash sheet (thin water on the beach face)
SH1 = load_mask(os.path.join(D4, "shore_d1.png")) * 800.0 - 100.0      # ground grid, + offshore
xs_s = np.arange(800.0, 1560.001, 0.4)
ys_s = np.arange(-150.0, 1550.001, 0.4)
Xs, Ys = np.meshgrid(xs_s, ys_s)


def grid1(A_, x, y):
    c = np.clip(x + L.M, 0, L.N - 1.001)
    r = np.clip(y + L.M, 0, L.N - 1.001)
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    fc, fr = c - c0, r - r0
    return (A_[r0, c0] * (1 - fc) * (1 - fr) + A_[r0, c0 + 1] * fc * (1 - fr) + A_[r0 + 1, c0] * (1 - fc) * fr
            + A_[r0 + 1, c0 + 1] * fc * fr)


sd = grid1(SH1, Xs, Ys)
zg = zat(Xs, Ys)
thick = 0.012 + 0.03 * np.clip((sd + 4.0) / 6.0, 0, 1)
Zs = zg + thick
sdc = grid1(SH1, Xs[:-1, :-1] + 0.2, Ys[:-1, :-1] + 0.2)
zc = zat(Xs[:-1, :-1] + 0.2, Ys[:-1, :-1] + 0.2)
ks = (sdc > -13.5) & (sdc < 3.0) & (zc > -0.45) & (zc < 1.2)
me, used = L.mesh_from_grid("W4_swash", Xs, Ys, Zs, keep=ks, uv=L.uv_of(Xs, Ys))
me.materials.append(M_SWASH)
ob = bpy.data.objects.new("W4_swash", me)
C_SEA.objects.link(ob)
REPORT["swash_quads"] = int(ks.sum())
log("swash quads", int(ks.sum()))


# ======================================================================= simple set-dressing materials
def pmat(name, col, rough=0.6, spec=0.5, trans=0.0, sss=0.0, noise_scale=None, noise_amt=0.0, bump=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    bs = b.node("ShaderNodeBsdfPrincipled")
    c = col
    if noise_scale:
        geo = b.node("ShaderNodeTexCoord")
        nf, _ = b.noise(geo.outputs["Object"], noise_scale, 5, 0.6)
        c = b.mix(b.mul(b.sub(nf, 0.5), noise_amt * 2), col, (col[0] * 0.45, col[1] * 0.45, col[2] * 0.45, 1))
        if bump:
            b.link(b.bump(nf, bump, 0.01), bs.inputs["Normal"])
    b._set(bs.inputs["Base Color"], c)
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Specular IOR Level"].default_value = spec
    bs.inputs["Transmission Weight"].default_value = trans
    bs.inputs["Subsurface Weight"].default_value = sss
    bs.inputs["Alpha"].default_value = alpha
    out = b.node("ShaderNodeOutputMaterial")
    b.link(bs.outputs[0], out.inputs["Surface"])
    return mat


def wood_material(name, texname, size, sat=0.4, val=1.0, rough_add=0.0, tint=None):
    """box-projected CC0 wood texture in object space (instances keep their own grain), bleached by sat / val"""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    tc = b.node("ShaderNodeTexCoord")
    v = b.vmath("SCALE", tc.outputs["Object"], scale=1.0 / size)
    c = b.image(img(ph(texname, "diff")), v, proj="BOX")
    r = b.sepc(b.image(img(ph(texname, "rough"), False), v, proj="BOX"))[0]
    h = b.sepc(b.image(img(ph(texname, "disp"), False), v, proj="BOX"))[0]
    oi = b.node("ShaderNodeObjectInfo")
    bs = b.node("ShaderNodeBsdfPrincipled")
    cc = b.hsv(c, 0.5, sat, b.mad(oi.outputs["Random"], 0.35, val - 0.17))
    if tint:
        cc = b.mix(1.0, cc, tint, blend="MULTIPLY")
    b.link(cc, bs.inputs["Base Color"])
    b.link(b.c01(b.add(r, rough_add)), bs.inputs["Roughness"])
    b.link(b.bump(h, 0.6, 0.01), bs.inputs["Normal"])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(bs.outputs[0], out.inputs["Surface"])
    return mat


def leaf_material(name, dark, light, rough, dead=False):
    """per-instance colour (Object Info random) + per-leaf mottling, waxy coat, thin-leaf translucency"""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    tc = b.node("ShaderNodeTexCoord")
    oi = b.node("ShaderNodeObjectInfo")
    n1, _ = b.noise(tc.outputs["Object"], 7.0, 4, 0.6)
    n2, _ = b.noise(tc.outputs["Object"], 40.0, 3, 0.6)
    c = b.mix(b.c01(b.add(b.mul(oi.outputs["Random"], 0.7), b.mul(b.sub(n1, 0.5), 0.8))), dark, light)
    # lighter, yellower towards the base of the plant (object z), fine curved venation (rings round the plant axis)
    zc = b.sep(tc.outputs["Object"])[2]
    c = b.mix(b.mul(b.sub(1.0, b.sstep(0.03, 0.22, zc)), 0.45), c, b.mix(1.0, light, (1.6, 1.5, 1.1, 1), blend="MULTIPLY"))
    wv = b.node("ShaderNodeTexWave", wave_type="RINGS")
    wv.inputs["Scale"].default_value = 90.0
    wv.inputs["Distortion"].default_value = 3.0
    wv.inputs["Detail"].default_value = 2.0
    b.link(tc.outputs["Object"], wv.inputs["Vector"])
    veins = b.sstep(0.8, 0.98, wv.outputs["Fac"])
    if not dead:
        yel = b.mul(b.sstep(0.82, 0.95, oi.outputs["Random"]), b.sstep(0.55, 0.7, n1))
        c = b.mix(yel, c, (0.16, 0.14, 0.03, 1))
    bs = b.node("ShaderNodeBsdfPrincipled")
    b.link(c, bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Coat Weight"].default_value = 0.0 if dead else 0.25
    bs.inputs["Coat Roughness"].default_value = 0.2
    bs.inputs["Subsurface Weight"].default_value = 0.0 if dead else 0.06
    b.link(b.bump(b.add(b.mul(n2, 0.4), b.mul(veins, 0.6)), 0.25, 0.0015), bs.inputs["Normal"])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(bs.outputs[0], out.inputs["Surface"])
    return mat


MH = [leaf_material("M4_Hyacinth_leaf", (0.026, 0.065, 0.014, 1), (0.08, 0.16, 0.03, 1), 0.42),
      leaf_material("M4_Hyacinth_bulb", (0.05, 0.10, 0.025, 1), (0.10, 0.17, 0.05, 1), 0.5),
      leaf_material("M4_Hyacinth_dead", (0.045, 0.03, 0.014, 1), (0.11, 0.075, 0.035, 1), 0.8, dead=True),
      pmat("M4_Hyacinth_flower", (0.30, 0.20, 0.55, 1), 0.5, 0.4, sss=0.05),
      pmat("M4_Floating_litter", (0.04, 0.032, 0.02, 1), 0.7, 0.3, noise_scale=4, noise_amt=0.5, bump=0.3)]
M_PET = pmat("M4_PET_clear", (0.85, 0.92, 0.95, 1), 0.12, 0.5, trans=0.9)
M_CAP = pmat("M4_Plastic_cap", (0.05, 0.18, 0.45, 1), 0.35)
M_LABEL = pmat("M4_Label_faded", (0.55, 0.15, 0.10, 1), 0.5)
M_THERMO = pmat("M4_Thermocol_dirty", (0.42, 0.40, 0.35, 1), 0.85, noise_scale=20, noise_amt=0.55, bump=0.3)
M_BAGS = [pmat("M4_Bag_white", (0.42, 0.42, 0.40, 1), 0.45, sss=0.2, noise_scale=6, noise_amt=0.4), pmat("M4_Bag_blue", (0.045, 0.085, 0.18, 1), 0.5, noise_scale=6, noise_amt=0.4),
          pmat("M4_Bag_black", (0.025, 0.025, 0.028, 1), 0.35)]
M_HUSK = wood_material("M4_Coconut_husk", "bark_willow_02", 0.12, sat=0.6, val=0.9, rough_add=0.15,
                       tint=(0.55, 0.36, 0.18, 1))
M_STICK = wood_material("M4_Driftwood", "bark_willow_02", 0.5, sat=0.3, val=0.55, rough_add=0.1, tint=(0.92, 0.86, 0.78, 1))
M_WEED = leaf_material("M4_Seaweed", (0.038, 0.030, 0.010, 1), (0.20, 0.150, 0.055, 1), 0.42, dead=True)
M_LIT = [pmat("M4_Litter_red", (0.45, 0.06, 0.05, 1), 0.45), pmat("M4_Litter_white", (0.65, 0.64, 0.6, 1), 0.5),
         pmat("M4_Litter_green", (0.07, 0.25, 0.10, 1), 0.45)]

# ======================================================================= hyacinth mats + floating debris (instanced)
HY_SRC = []
for v in range(5):
    for k in range(3 if v < 4 else 2):
        me = MD.hyacinth(f"SRC_hyacinth_v{v}_{k}", v, MH, seed=100 + v * 10 + k)
        o = bpy.data.objects.new(me.name, me)
        C_SRC.objects.link(o)
        HY_SRC.append((v, o))


def instancer(name, pts, rots, scales, idx, sources, coll_, zfix=None):
    """point cloud + geometry nodes 'instance on points' picking from a collection of sources"""
    sc_ = bpy.data.collections.new(name + "_sources")
    C_SRC.children.link(sc_)
    for o in sources:
        sc_.objects.link(o)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", np.asarray(pts, np.float32).ravel())
    L.add_point_attr(me, "rot_z", rots)
    L.add_point_attr(me, "scl", scales)
    L.add_point_attr(me, "pick", idx, "INT")
    ob = bpy.data.objects.new(name, me)
    coll_.objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = ng.nodes
    lk = ng.links
    gi = n.new("NodeGroupInput")
    go = n.new("NodeGroupOutput")
    ci = n.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = sc_
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = n.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True
    ar = n.new("GeometryNodeInputNamedAttribute")
    ar.data_type = "FLOAT"
    ar.inputs["Name"].default_value = "rot_z"
    asc = n.new("GeometryNodeInputNamedAttribute")
    asc.data_type = "FLOAT"
    asc.inputs["Name"].default_value = "scl"
    ap = n.new("GeometryNodeInputNamedAttribute")
    ap.data_type = "INT"
    ap.inputs["Name"].default_value = "pick"
    cr = n.new("ShaderNodeCombineXYZ")
    lk.new(ar.outputs["Attribute"], cr.inputs["Z"])
    lk.new(gi.outputs[0], iop.inputs["Points"])
    lk.new(ci.outputs[0], iop.inputs["Instance"])
    lk.new(ap.outputs["Attribute"], iop.inputs["Instance Index"])
    lk.new(cr.outputs[0], iop.inputs["Rotation"])
    lk.new(asc.outputs["Attribute"], iop.inputs["Scale"])
    lk.new(iop.outputs[0], go.inputs[0])
    md = ob.modifiers.new("instances", "NODES")
    md.node_group = ng
    return ob


# sorted source order inside a collection is by name -> keep a name-sorted list for the pick index
HY_SRC_sorted = sorted([o for _, o in HY_SRC], key=lambda o: o.name)
var_of = {o.name: v for v, o in HY_SRC}
by_var = {v: [i for i, o in enumerate(HY_SRC_sorted) if var_of[o.name] == v] for v in range(5)}
pts, rots, scl, idx = [], [], [], []
for x, y, sc_, rz, var in SCAT["hyacinth"]:
    vv = var
    if vv == 3 and RNG.random() < 0.6:
        vv = 1                                        # decaying plants ~10 %
    if vv == 2 and RNG.random() > 0.08:
        vv = 1                                        # few flower spikes (~2 %)
    pts.append((x, y, -0.012))
    rots.append(rz)
    scl.append(sc_ * (1.15 if vv != 0 else 1.0))
    idx.append(int(RNG.choice(by_var[vv])))
    if RNG.random() < 0.0:                            # dead-leaf / litter patches: off (read as flat discs at 100 %)
        pts.append((x + RNG.normal(0, 0.3), y + RNG.normal(0, 0.3), -0.02))
        rots.append(RNG.uniform(0, 6.28))
        scl.append(RNG.uniform(0.8, 1.6))
        idx.append(int(RNG.choice(by_var[4])))
instancer("W4_hyacinth_mats", pts, rots, scl, idx, HY_SRC_sorted, C_INW)
REPORT["hyacinth_instances"] = len(pts)

DEB_SRC = []
for k in range(3):
    DEB_SRC.append(("0", MD.bottle(f"SRC_deb0_bottle_{k}", [M_PET, M_CAP, M_LABEL], 200 + k)))
    DEB_SRC.append(("1", MD.foam_piece(f"SRC_deb1_thermocol_{k}", [M_THERMO], 210 + k)))
    DEB_SRC.append(("2", MD.bag(f"SRC_deb2_bag_{k}", [M_BAGS[k]], 220 + k)))
    DEB_SRC.append(("3", MD.husk(f"SRC_deb3_husk_{k}", [M_HUSK], 230 + k)))
    DEB_SRC.append(("4", MD.stick(f"SRC_deb4_stick_{k}", [M_STICK], 240 + k)))
    DEB_SRC.append(("5", MD.litter_small(f"SRC_deb5_wrapper_{k}", [M_LIT[k]], 250 + k * 3 + 2)))
deb_objs = []
for kind, me in DEB_SRC:
    o = bpy.data.objects.new(me.name, me)
    C_SRC.objects.link(o)
    deb_objs.append(o)
deb_sorted = sorted(deb_objs, key=lambda o: o.name)
by_kind = {str(k): [i for i, o in enumerate(deb_sorted) if o.name.startswith(f"SRC_deb{k}_")] for k in range(6)}
pts, rots, scl, idx = [], [], [], []
ZK = {0: 0.004, 1: 0.012, 2: 0.0, 3: 0.02, 4: 0.0, 5: 0.001}
for x, y, kind, rz in SCAT["debris_water"]:
    pts.append((x, y, ZK[kind] - 0.01))
    rots.append(rz)
    scl.append(float(RNG.uniform(0.85, 1.15)))
    idx.append(int(RNG.choice(by_kind[str(kind)])))
instancer("W4_floating_debris", pts, rots, scl, idx, deb_sorted, C_INW)
log("hyacinth + debris instancers")

# ======================================================================= wrack line items on the beach
WR_SRC = []
for k in range(4):
    WR_SRC.append(MD.seaweed(f"SRC_wr0_weed_{k}", [M_WEED], 300 + k))
for k in range(2):
    WR_SRC.append(MD.husk(f"SRC_wr1_husk_{k}", [M_HUSK], 310 + k))
    WR_SRC.append(MD.stick(f"SRC_wr2_drift_{k}", [M_STICK], 320 + k, length=RNG.uniform(0.8, 1.8), radius=0.035))
for k in range(3):
    WR_SRC.append(MD.litter_small(f"SRC_wr3_litter_{k}", [M_LIT[k]], 330 + k))
WR_SRC.append(MD.stick(f"SRC_wr4_twig_0", [M_STICK], 340))
wr_objs = []
for me in WR_SRC:
    o = bpy.data.objects.new(me.name, me)
    C_SRC.objects.link(o)
    wr_objs.append(o)
wr_sorted = sorted(wr_objs, key=lambda o: o.name)
by_wk = {k: [i for i, o in enumerate(wr_sorted) if o.name.startswith(f"SRC_wr{k}_")] for k in range(5)}
pts, rots, scl, idx = [], [], [], []
for x, y, kind, rz, sc_ in SCAT["wrack"]:
    pts.append((x, y, float(zat(x, y)) - 0.004))
    rots.append(rz)
    scl.append(sc_)
    idx.append(int(RNG.choice(by_wk[kind])))
instancer("B4_wrack_items", pts, rots, scl, idx, wr_sorted, C_BCH)
log("wrack items")

# ======================================================================= promenade edge (steps, ramp, sand drift, spill)
from mathutils.bvhtree import BVHTree  # noqa: E402

dg = bpy.context.evaluated_depsgraph_get()


def bvh_of(objs):
    verts, polys = [], []
    for o in objs:
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        mw = o.matrix_world
        base = len(verts)
        verts.extend([mw @ v.co for v in me.vertices])
        polys.extend([[base + i for i in p.vertices] for p in me.polygons])
        oe.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys)


PROM = [o for o in scene.objects if o.name.startswith("RD_fp_001_")]
DECK = [o for o in scene.objects if o.name.startswith("BR_deck_")]
BVH_P = bvh_of(PROM)
BVH_D = bvh_of(DECK)


def ray_down(x, y, z0=20.0, tree=None):
    loc, nrm, idx, dist = (tree or BVH_P).ray_cast(Vector((x, y, z0)), Vector((0, 0, -1)))
    return (loc.z, "RD_fp_001_") if loc is not None else (None, None)


# east edge of the promenade (element 3, RD_fp_001_*): for each y the east-most point on the promenade top
edge = []
for yv in np.arange(1.0, 212.0, 0.5):
    xe = None
    for xv in np.arange(445.0, 515.0, 0.05):
        z, on = ray_down(xv, yv)
        if on and z is not None and z > float(zat(xv, yv)) + 0.15:
            xe = (xv, z)
    if xe:
        edge.append((xe[0], yv, xe[1]))
edge = np.array(edge)
REPORT["promenade_edge_pts"] = len(edge)
log("promenade edge points", len(edge), edge[:2].tolist(), edge[-2:].tolist())
M_GRANITE = None


def granite_material():
    mat = bpy.data.materials.new("M4_Granite_steps")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    tc = b.node("ShaderNodeTexCoord")
    v = b.vmath("SCALE", b.node("ShaderNodeNewGeometry").outputs["Position"], scale=1.0 / 1.4)   # box-mapped: risers
    c = b.image(img(ph("granite_tile_04", "diff")), v, proj="BOX")                         # are not streaked
    r = b.sepc(b.image(img(ph("granite_tile_04", "rough"), False), v, proj="BOX"))[0]
    h = b.sepc(b.image(img(ph("granite_tile_04", "disp"), False), v, proj="BOX"))[0]
    sd, _ = b.noise(tc.outputs["Object"], 3.0, 4, 0.6)
    bs = b.node("ShaderNodeBsdfPrincipled")
    c = b.hsv(c, 0.5, 0.8, 0.95)
    c = b.mix(b.mul(b.sstep(0.55, 0.75, sd), 0.5), c, (0.45, 0.38, 0.28, 1))   # sand ground into the treads
    b.link(c, bs.inputs["Base Color"])
    b.link(b.mad(r, 0.5, 0.35), bs.inputs["Roughness"])
    b.link(b.bump(h, 0.3, 0.01), bs.inputs["Normal"])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(bs.outputs[0], out.inputs["Surface"])
    return mat


def sand_drift_material(name, alpha_from_uv=False, cover=0.0):
    """dry blown sand for the drift wedge and the spill on the promenade (same textures as the beach)"""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    geo = b.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    # same colour pipeline as the beach sand (M4_Ground_*) so the drift does not read as a separate object
    dC, dR, dH, dN = tex_sample(b, "dense_sand", 1.8, pos)
    aC, _, _, _ = tex_sample(b, "damp_beach_sand", 2.0, b.vmath("ADD", pos, (13.1, 5.7, 0)), rot_deg=23, want_normal=False)
    vf, _ = b.noise(pos, 1 / 11.0, 4, 0.6)
    vfac = b.mul(b.c01(b.mad(b.sub(vf, 0.5), 3.5, 0.5)), 0.3)
    col = b.mix(vfac, b.hsv(dC, 0.5, 1.18, 1.02), b.hsv(aC, 0.5, 0.9 * 1.18, 1.45 * 1.02))
    mac1, _ = b.noise(pos, 1 / 90.0, 3, 0.5)
    mac2, _ = b.noise(pos, 1 / 17.0, 4, 0.55)
    m = b.add(b.mul(b.sub(mac1, 0.5), 0.40), b.mul(b.sub(mac2, 0.5), 0.26))
    col = b.hsv(col, 0.5, b.add(1.0, b.mul(m, 0.5)), b.add(1.0, m))
    rp = b.sepc(b.image(img(os.path.join(TEX4, "ripples.png"), False), b.vmath("MULTIPLY", pos, (1 / 3.0, 1 / 3.0, 0))))
    nm = b.node("ShaderNodeNormalMap", uv_map="UVMap")
    b.link(dN, nm.inputs["Color"])
    bs = b.node("ShaderNodeBsdfPrincipled")
    b.link(col, bs.inputs["Base Color"])
    b.link(b.mad(dR, 0.2, 0.75), bs.inputs["Roughness"])
    b.link(b.bump(b.add(b.mul(rp[0], 0.5), b.mul(dH, 2.0)), 0.25, 0.006), bs.inputs["Normal"])
    sh = bs.outputs[0]
    if alpha_from_uv:
        uv = b.node("ShaderNodeUVMap", uv_map="UVMap")
        u = b.sep(uv.outputs[0])[0]                       # 0 at the promenade edge -> 1 at 2 m inward
        mp = b.node("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (0.35, 1.0, 1.0)
        b.link(pos, mp.inputs["Vector"])
        n1, _ = b.noise(mp.outputs[0], 1 / 0.6, 5, 0.65)
        n2, _ = b.noise(pos, 1 / 0.07, 3, 0.6)
        a = b.mul(b.sstep(-0.05, 0.3, b.sub(b.add(b.mul(n1, 0.9), b.mul(n2, 0.2)),
                                             b.add(0.3 - cover, b.mul(u, 0.8 * (1.0 - 0.5 * cover))))), 0.92)
        tr = b.node("ShaderNodeBsdfTransparent")
        sh = mix_shader(b, a, tr.outputs[0], sh)
    out = b.node("ShaderNodeOutputMaterial")
    b.link(sh, out.inputs["Surface"])
    return mat


M_GRANITE = granite_material()
M_DRIFT = sand_drift_material("M4_Sand_drift")
M_SPILL = sand_drift_material("M4_Sand_spill_on_promenade", alpha_from_uv=True)
M_LANESAND = sand_drift_material("M4_Sand_blown_over_lane", alpha_from_uv=True, cover=0.6)
M_CONC = pmat("M4_Concrete_ramp", (0.42, 0.40, 0.37, 1), 0.8, noise_scale=3, noise_amt=0.3, bump=0.2)
STEP_YS = [40.0, 150.0]
RAMP_Y = 95.0
gaps = [(y - 2.2, y + 2.2) for y in STEP_YS] + [(RAMP_Y - 2.6, RAMP_Y + 2.6)]


def in_gap(y):
    return any(a <= y <= b_ for a, b_ in gaps)


def edge_at(y):
    i = int(np.clip(np.searchsorted(edge[:, 1], y), 1, len(edge) - 1))
    p0, p1 = edge[i - 1], edge[i]
    f = (y - p0[1]) / max(p1[1] - p0[1], 1e-6)
    p = p0 + (p1 - p0) * f
    tvec = (p1 - p0)[:2]
    tvec /= np.linalg.norm(tvec)
    nvec = np.array([tvec[1], -tvec[0]])                 # outward (east)
    if nvec[0] < 0:
        nvec = -nvec
    return p, tvec, nvec


# drift wedge: per station, height h above the ground at the edge, falling to the ground over w
bm = bmesh.new()
uvl = bm.loops.layers.uv.new("UVMap")
rows = []
dn_ = np.random.default_rng(7)
phase = dn_.uniform(0, 6.28, 4)
for yv in np.arange(edge[0, 1], edge[-1, 1], 0.4):
    p, tv, nv = edge_at(yv)
    z_top = p[2]
    gx = p[0] + nv[0] * 0.6
    gy = p[1] + nv[1] * 0.6
    drop = z_top - float(zat(gx, gy))
    var = 0.5 + 0.25 * math.sin(yv / 7.3 + phase[0]) + 0.15 * math.sin(yv / 2.1 + phase[1]) + 0.1 * math.sin(yv / 0.9 + phase[2])
    var += 0.10 * (dn_.random() - 0.5)
    hgt = max(0.03, min(drop - 0.08, drop * (0.12 + 0.62 * var)))      # the edging face stays visible above the drift
    if in_gap(yv):
        hgt = 0.02
    w = hgt / 0.30 + 0.6
    ring = []
    for k in range(9):
        f = k / 8
        r = 0.02 + w * f
        x = p[0] + nv[0] * r
        y = p[1] + nv[1] * r
        zg_ = float(zat(x, y))
        z = zg_ + hgt * (1 - f) ** 1.6 + 0.004 - 0.07 * f ** 2      # foot sinks into the (displaced) beach: no seam
        ring.append(bm.verts.new((x, y, z)))
    rows.append(ring)
for i in range(len(rows) - 1):
    for k in range(8):
        f = bm.faces.new((rows[i][k], rows[i][k + 1], rows[i + 1][k + 1], rows[i + 1][k]))
        for lp in f.loops:
            lp[uvl].uv = (lp.vert.co.x / 2.0, lp.vert.co.y / 2.0)
bm.normal_update()
for f in bm.faces:
    if f.normal.z < 0:
        f.normal_flip()
me = bpy.data.meshes.new("B4_promenade_sand_drift")
bm.to_mesh(me)
bm.free()
me.materials.append(M_DRIFT)
for pl in me.polygons:
    pl.use_smooth = True
ob = bpy.data.objects.new(me.name, me)
C_BCH.objects.link(ob)

# sand spill on the promenade granite: a 2 m decal strip on the walking surface, alpha from noise
bm = bmesh.new()
uvl = bm.loops.layers.uv.new("UVMap")
rows = []
for yv in np.arange(edge[0, 1], edge[-1, 1], 0.4):
    p, tv, nv = edge_at(yv)
    ring = []
    for k in range(6):
        r = -0.03 - 2.2 * k / 5
        x, y = p[0] + nv[0] * r, p[1] + nv[1] * r
        z, on = ray_down(x, y)
        ring.append((bm.verts.new((x, y, (z if z is not None else p[2]) + 0.004)), k / 5))
    rows.append(ring)
for i in range(len(rows) - 1):
    for k in range(5):
        f = bm.faces.new((rows[i][k][0], rows[i + 1][k][0], rows[i + 1][k + 1][0], rows[i][k + 1][0]))
        for lp in f.loops:
            kk = [rows[i][k][0], rows[i + 1][k][0], rows[i + 1][k + 1][0], rows[i][k + 1][0]].index(lp.vert)
            u = (rows[i][k][1], rows[i + 1][k][1], rows[i + 1][k + 1][1], rows[i][k + 1][1])[kk]
            lp[uvl].uv = (u, lp.vert.co.y / 2.0)
bm.normal_update()
for f in bm.faces:
    if f.normal.z < 0:
        f.normal_flip()
me = bpy.data.meshes.new("B4_promenade_sand_spill")
bm.to_mesh(me)
bm.free()
me.materials.append(M_SPILL)
ob = bpy.data.objects.new(me.name, me)
ob.visible_shadow = False
C_BCH.objects.link(ob)


def lane_sand(name, objname, x0, x1, y0, y1, step=0.5):
    """blown-sand decal over an element-3 minor lane lying on the beach (the lane itself is not touched): a grid over
    the lane, 4 mm above its surface, u = distance to the lane edge (0 at the edge = most sand)"""
    obj = scene.objects.get(objname)
    if obj is None:
        return None
    tree = bvh_of([obj])
    xs_ = np.arange(x0, x1, step)
    ys_ = np.arange(y0, y1, step)
    hitz = np.full((len(ys_), len(xs_)), np.nan)
    for j, yv in enumerate(ys_):
        for i, xv in enumerate(xs_):
            loc = tree.ray_cast(Vector((xv, yv, 30.0)), Vector((0, 0, -1)))[0]
            if loc is not None:
                hitz[j, i] = loc.z
    inside = ~np.isnan(hitz)
    dist = np.zeros(inside.shape)
    cur = inside.copy()
    for k in range(8):                                   # erosion count = distance to the edge in 0.5 m steps
        dist += cur
        nb = cur.copy()
        for dy_, dx_ in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nb &= np.roll(np.roll(cur, dy_, 0), dx_, 1)
        cur = nb
    X_, Y_ = np.meshgrid(xs_, ys_)
    Zg_ = np.where(inside, hitz, 0.0) + 0.004
    keep = inside[:-1, :-1] & inside[1:, :-1] & inside[:-1, 1:] & inside[1:, 1:]
    U_ = np.clip(dist * step / 2.5, 0, 1)
    me, _ = L.mesh_from_grid(name, X_, Y_, Zg_, keep=keep, uv=(U_, Y_ / 2.0))
    me.materials.append(M_LANESAND)
    ob = bpy.data.objects.new(name, me)
    ob.visible_shadow = False
    C_BCH.objects.link(ob)
    return ob


lane_sand("B4_sand_on_lane_minor_10", "RD_minor_10", 480.0, 700.0, -3.0, 352.0)
lane_sand("B4_sand_on_lane_minor_31", "RD_minor_31", 1040.0, 1330.0, 360.0, 705.0)
log("sand on the element-3 beach lanes")


def step_flight(name, yc, width=3.0, tread=0.36):
    p, tv, nv = edge_at(yc)
    z_top = p[2]
    land = np.array([p[0], p[1]]) + nv * 1.6
    z_bot = float(zat(*land)) - 0.05
    drop = z_top - z_bot
    nst = max(2, int(math.ceil(drop / 0.17)))
    rise = drop / nst
    bm = bmesh.new()
    frame = Matrix(((nv[0], tv[0], 0, p[0]), (nv[1], tv[1], 0, p[1]), (0, 0, 1, 0), (0, 0, 0, 1)))
    for k in range(nst):
        top = z_top - rise * (k + 1)
        x0 = -0.02 + tread * k
        x1 = x0 + tread + 0.05
        h = top - (z_bot - 0.25)
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=frame @ Matrix.Translation(((x0 + x1) / 2, 0, top - h / 2))
                                    @ Matrix.Diagonal((x1 - x0, width, h, 1)))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M_GRANITE)
    ob = bpy.data.objects.new(name, me)
    C_BCH.objects.link(ob)
    return ob


for i, yc in enumerate(STEP_YS):
    step_flight(f"B4_promenade_steps_{i}", yc)
# ramp (beach access for the patrol ATV / cleaning tractor): concrete, 3.6 m wide, 1:8, a solid wedge from the
# promenade top down to where the slope meets the sand, with side faces running 0.3 m into the ground
p, tv, nv = edge_at(RAMP_Y)
z_top = p[2]
Lr = 0.5
while Lr < 12.0 and z_top - Lr / 8.0 > float(zat(p[0] + nv[0] * Lr, p[1] + nv[1] * Lr)) + 0.02:
    Lr += 0.1
bm = bmesh.new()
NSEG = 12
top, bot = [], []
for k in range(NSEG + 1):
    f = k / NSEG
    r = Lr * f
    row_t, row_b = [], []
    for sgn in (-1, 1):
        x = p[0] + nv[0] * r + tv[0] * sgn * 1.8
        y = p[1] + nv[1] * r + tv[1] * sgn * 1.8
        zt = max(z_top - 0.004 - r / 8.0, float(zat(x, y)) - 0.01)
        row_t.append(bm.verts.new((x, y, zt)))
        row_b.append(bm.verts.new((x, y, float(zat(x, y)) - 0.3)))
    top.append(row_t)
    bot.append(row_b)
for k in range(NSEG):
    bm.faces.new((top[k][0], top[k + 1][0], top[k + 1][1], top[k][1]))
    for side in (0, 1):
        bm.faces.new((top[k][side], bot[k][side], bot[k + 1][side], top[k + 1][side]))
bm.faces.new((top[NSEG][0], bot[NSEG][0], bot[NSEG][1], top[NSEG][1]))
bm.normal_update()
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new("B4_promenade_ramp")
bm.to_mesh(me)
bm.free()
me.materials.append(M_CONC)
ob = bpy.data.objects.new(me.name, me)
C_BCH.objects.link(ob)
REPORT["ramp_length_m"] = round(Lr, 2)
log("promenade edge built")


# ======================================================================= tyre-track decals
def track_material():
    mat = bpy.data.materials.new("M4_Tyre_track")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    geo = b.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    uv = b.sep(b.node("ShaderNodeUVMap", uv_map="UVMap").outputs[0])
    at = b.node("ShaderNodeAttribute", attribute_name="tread")    # 0 ATV, 1 tractor
    ag = b.node("ShaderNodeAttribute", attribute_name="age")      # 0 fresh .. 1 weathered
    u = uv[0]
    v = uv[1]
    tre = b.sepc(b.image(img(os.path.join(TEX4, "tread.png"), False), b.comb(u, v, 0.0)))
    tread = b.mixf(at.outputs["Fac"], tre[0], tre[1])
    trough = b.sub(1.0, b.math("POWER", b.math("ABSOLUTE", b.mul(b.sub(u, 0.5), 2.0)), 3.0))
    berm = b.mul(b.sstep(0.82, 0.97, b.math("ABSOLUTE", b.mul(b.sub(u, 0.5), 2.0))), 1.0)
    wear = b.sub(1.0, b.mul(ag.outputs["Fac"], 0.75))
    h = b.add(b.mul(b.sub(b.mul(tread, wear), trough), 0.6), b.mul(berm, 0.5))
    dC, dR, dH, dN = tex_sample(b, "dense_sand", 1.8, pos, want_normal=False)
    col = b.hsv(dC, 0.5, 1.12, b.mixf(ag.outputs["Fac"], 0.86, 0.97))
    bs = b.node("ShaderNodeBsdfPrincipled")
    b.link(col, bs.inputs["Base Color"])
    b.link(b.mad(dR, 0.2, 0.72), bs.inputs["Roughness"])
    camd = b.node("ShaderNodeCameraData")
    near = b.sub(1.0, b.sstep(6.0, 45.0, camd.outputs["View Distance"]))
    b.link(b.bump(b.add(h, b.mul(dH, 0.6)), b.mul(b.mixf(ag.outputs["Fac"], 0.5, 0.2), near), 0.01), bs.inputs["Normal"])
    en, _ = b.noise(pos, 1 / 0.35, 4, 0.6)
    edge_a = b.sub(1.0, b.sstep(0.6, 1.0, b.add(b.math("ABSOLUTE", b.mul(b.sub(u, 0.5), 2.0)), b.mul(b.sub(en, 0.5), 0.5))))
    gn, _ = b.noise(pos, 1 / 6.0, 3, 0.5)
    alpha = b.mul(edge_a, b.c01(b.sub(1.15, b.mul(ag.outputs["Fac"], b.mad(gn, 0.9, 0.3)))))
    tr = b.node("ShaderNodeBsdfTransparent")
    sh = mix_shader(b, alpha, tr.outputs[0], bs.outputs[0])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(sh, out.inputs["Surface"])
    return mat


M_TRACK = track_material()


def shore_point(y, offset):
    """point at 'offset' m landward of the waterline at alongshore position near y (search along x)"""
    xs_ = np.arange(700.0, 1700.0, 0.5)
    d = L.sea_sdf(xs_, np.full_like(xs_, y))
    i = int(np.argmax(d > 0))
    x0 = xs_[i]
    nrm = np.array([0.94, -0.35])
    return np.array([x0, y]) - nrm * offset


def track_path(ctrl, step=0.25):
    ctrl = np.asarray(ctrl, float)
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(ctrl, axis=0).T))]
    from numpy import interp
    ss = np.arange(0, seg[-1], 2.0)
    # Catmull-Rom-ish smoothing via cubic interpolation on a dense resample
    px = np.interp(ss, seg, ctrl[:, 0])
    py = np.interp(ss, seg, ctrl[:, 1])
    k = np.ones(9) / 9
    px = np.convolve(np.pad(px, 4, mode="edge"), k, "valid")
    py = np.convolve(np.pad(py, 4, mode="edge"), k, "valid")
    seg2 = np.r_[0, np.cumsum(np.hypot(np.diff(px), np.diff(py)))]
    s2 = np.arange(0, seg2[-1], step)
    return np.stack([np.interp(s2, seg2, px), np.interp(s2, seg2, py)], -1), s2


def track_mesh(name, path, s, gauge, tyre_w, kind, age):
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    tang = np.gradient(path, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    nrm = np.stack([-tang[:, 1], tang[:, 0]], -1)
    wob = 0.03 * np.sin(s / 3.1)
    faces_all = []
    for side in (-1, 1):
        rows = []
        for i in range(len(path)):
            c = path[i] + nrm[i] * (side * gauge / 2 + wob[i])
            ring = []
            for k in range(3):
                off = (k / 2 - 0.5) * (tyre_w + 0.1)
                x, y = c + nrm[i] * off
                ring.append(bm.verts.new((x, y, float(zat(x, y)) + 0.012)))
            rows.append(ring)
        for i in range(len(rows) - 1):
            for k in range(2):
                f = bm.faces.new((rows[i][k], rows[i][k + 1], rows[i + 1][k + 1], rows[i + 1][k]))
                for lp, (uu, vv) in zip(f.loops, ((k / 2, s[i]), ((k + 1) / 2, s[i]), ((k + 1) / 2, s[i + 1]), (k / 2, s[i + 1]))):
                    lp[uvl].uv = (uu, vv / 0.5)
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    nv = len(me.vertices)
    L.add_point_attr(me, "tread", np.full(nv, float(kind)))
    L.add_point_attr(me, "age", np.clip(age + 0.15 * np.sin(np.arange(nv) / 400.0), 0, 1))
    me.materials.append(M_TRACK)
    ob = bpy.data.objects.new(name, me)
    ob.visible_shadow = False
    C_BCH.objects.link(ob)
    return ob


# designed paths: ATV patrol runs along the beach; the cleaning tractor comes down the ramp and loops toward the mouth
atv1 = [shore_point(y, 36 + 8 * math.sin(y / 70) + 4 * math.sin(y / 23)) for y in np.arange(-150, 340, 12)]
atv2 = [shore_point(y, 55 + 10 * math.sin(y / 90 + 1.0)) for y in np.arange(-150, 300, 12)]
p_r, tv_r, nv_r = edge_at(RAMP_Y)
ramp_foot = np.array(p_r[:2]) + nv_r * (Lr + 1.5)
tractor = [ramp_foot, ramp_foot + nv_r * 30 + np.array([0, 15]), (760, 180), (900, 230)] + \
          [shore_point(y, 70 + 6 * math.sin(y / 40)) for y in np.arange(260, 345, 12)]
atv3 = [ramp_foot, ramp_foot + nv_r * 20 - np.array([0, 10]), (700, 40), (850, 20)] + \
       [shore_point(y, 45) for y in (-40.0, -80.0, -140.0)]
for nm_, ctrl, gauge, tw, kind, age in (("B4_tracks_atv_patrol_a", atv1, 1.22, 0.25, 0, 0.1),
                                        ("B4_tracks_atv_patrol_b", atv2, 1.22, 0.25, 0, 0.6),
                                        ("B4_tracks_tractor", tractor, 1.80, 0.42, 1, 0.35),
                                        ("B4_tracks_atv_ramp", atv3, 1.22, 0.25, 0, 0.8)):
    path, s = track_path(ctrl)
    track_mesh(nm_, path, s, gauge, tw, kind, age)
log("tyre tracks")

# ======================================================================= boats near the mouth (south side, above the berm)
# references: boats_31 / boats_34 (sun-bleached grey logs, yellow nylon lashings), boats_26 (white FRP hull, red bottom,
# blue / green sheer stripe, old tyre on the stem head)
M_WOOD = wood_material("M4_Kattumaram_wood", "weathered_planks", 1.2, sat=0.45, val=1.0)
M_ROPE = pmat("M4_Nylon_rope_yellow", (0.62, 0.48, 0.06, 1), 0.7, 0.3, noise_scale=40, noise_amt=0.3, bump=0.6)
def boat_paint(name, col):
    """weathered FRP paint: grime rising from the keel, chips showing grey fibreglass, rust / tar runs"""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    tc = b.node("ShaderNodeTexCoord")
    op = tc.outputs["Object"]
    zc = b.sep(op)[2]
    n1, _ = b.noise(op, 1.2, 5, 0.6)
    n2, _ = b.noise(op, 9.0, 4, 0.7)
    mp = b.node("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (6.0, 6.0, 0.6)
    b.link(op, mp.inputs["Vector"])
    runs, _ = b.noise(mp.outputs[0], 3.0, 3, 0.5)
    chips = b.sstep(0.70, 0.74, b.add(b.mul(n2, 0.8), b.mul(n1, 0.3)))
    grime = b.c01(b.add(b.mul(b.sub(1.0, b.sstep(0.05, 0.6, zc)), 0.6), b.mul(b.sstep(0.55, 0.75, runs), 0.35)))
    c = b.mix(b.mul(b.sub(n1, 0.5), 0.5), col, (col[0] * 0.75, col[1] * 0.75, col[2] * 0.72, 1))
    c = b.mix(grime, c, b.mix(1.0, c, (0.55, 0.48, 0.40, 1), blend="MULTIPLY"))
    c = b.mix(chips, c, (0.38, 0.37, 0.33, 1))
    bs = b.node("ShaderNodeBsdfPrincipled")
    b.link(c, bs.inputs["Base Color"])
    b.link(b.mixf(chips, b.mad(grime, 0.3, 0.42), 0.8), bs.inputs["Roughness"])
    b.link(b.bump(b.add(n2, b.mul(chips, -0.6)), 0.15, 0.005), bs.inputs["Normal"])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(bs.outputs[0], out.inputs["Surface"])
    return mat


M_FRP_W = boat_paint("M4_FRP_hull_white", (0.60, 0.58, 0.52, 1))
BOAT_M = [M_FRP_W, boat_paint("M4_FRP_stripe_blue", (0.05, 0.14, 0.34, 1)),
          pmat("M4_FRP_inside", (0.40, 0.39, 0.36, 1), 0.65, noise_scale=2, noise_amt=0.4),
          boat_paint("M4_FRP_bottom_red", (0.30, 0.06, 0.035, 1)),
          M_WOOD, pmat("M4_Rubber_black", (0.025, 0.025, 0.025, 1), 0.6)]
BOAT_M2 = [M_FRP_W, boat_paint("M4_FRP_stripe_green", (0.04, 0.20, 0.12, 1))] + BOAT_M[2:]
BOATS = [("B4_boat_frp_0", "frp", BOAT_M, (1188.0, 318.0), 61.0), ("B4_boat_frp_1", "frp", BOAT_M2, (1180.0, 328.0), 55.0),
         ("B4_kattumaram_0", "kat", None, (1199.0, 306.0), 67.0), ("B4_kattumaram_1", "kat", None, (1172.0, 338.0), 52.0)]
for bi, (nm_, kind, mats, (x, y), hd) in enumerate(BOATS):
    if kind == "frp":
        me = MD.frp_boat(nm_, mats, seed=500 + bi)
    else:
        me = MD.kattumaram(nm_, [M_WOOD, M_ROPE], seed=500 + bi)
    ob = bpy.data.objects.new(nm_, me)
    zz = [float(zat(x + dx, y + dy)) for dx in (-2, 0, 2) for dy in (-2, 0, 2)]
    ob.location = (x, y, min(zz) + (0.02 if kind == "kat" else 0.06))
    ob.rotation_euler = (0, math.radians(-1.5), math.radians(hd))
    ob["export"] = "separate exportable set-dressing object"
    C_BOAT.objects.link(ob)
log("boats")

# ======================================================================= sun + sky (Chennai, 11:00 IST, 25 Nov)
AZ, EL = L.sun_position(13.068, 80.284, 2026, 11, 25, 11, 0, 5.5)
REPORT["sun"] = {"azimuth": round(AZ, 1), "elevation": round(EL, 1)}
sdir = Vector((math.sin(math.radians(AZ)) * math.cos(math.radians(EL)),
               math.cos(math.radians(AZ)) * math.cos(math.radians(EL)), math.sin(math.radians(EL))))
sun = bpy.data.lights.new("Sun_Chennai_1100", "SUN")
sun.angle = math.radians(0.53)
so = bpy.data.objects.new("Sun_Chennai_1100", sun)
so.rotation_euler = (-sdir).to_track_quat("-Z", "Y").to_euler()
C_LIT.objects.link(so)
world = bpy.data.worlds.new("W_Chennai_sky")
scene.world = world
world.use_nodes = True
wt = world.node_tree
wt.nodes.clear()
HDR = os.path.join(L.TEX, "hdri", "kloofendal_48d_partly_cloudy_puresky_4k.hdr")
him = bpy.data.images.load(HDR, check_existing=True)
hw, hh = him.size
hp = np.empty(hw * hh * 4, np.float32)
him.pixels.foreach_get(hp)
hp = hp.reshape(hh, hw, 4)[..., :3]
lum = hp @ np.array([0.2126, 0.7152, 0.0722], np.float32)
CLAMP = 30.0
vv, uu = np.unravel_index(np.argmax(lum), lum.shape)
u_s = (uu + 0.5) / hw
hdri_alpha = (0.5 - u_s) * 2 * math.pi
rows_el = ((np.arange(hh) + 0.5) / hh - 0.5) * math.pi
d_omega = (2 * math.pi / hw) * (math.pi / hh) * np.cos(rows_el)[:, None]
sun_rgb = (np.clip(hp - CLAMP, 0, None) * d_omega[..., None]).sum(axis=(0, 1))
del hp, lum
rot_z = hdri_alpha - math.radians(90.0 - AZ)
tc = wt.nodes.new("ShaderNodeTexCoord")
mp = wt.nodes.new("ShaderNodeMapping")
mp.inputs["Rotation"].default_value = (0, 0, rot_z)
wt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
env = wt.nodes.new("ShaderNodeTexEnvironment")
env.image = him
wt.links.new(mp.outputs[0], env.inputs["Vector"])
cl = wt.nodes.new("ShaderNodeVectorMath")
cl.operation = "MINIMUM"
cl.inputs[1].default_value = (CLAMP, CLAMP, CLAMP)
wt.links.new(env.outputs["Color"], cl.inputs[0])
bg = wt.nodes.new("ShaderNodeBackground")
wt.links.new(cl.outputs[0], bg.inputs["Color"])
wout = wt.nodes.new("ShaderNodeOutputWorld")
wt.links.new(bg.outputs[0], wout.inputs["Surface"])
sun_e = float(max(sun_rgb))
sun.energy = sun_e
sun.color = tuple(float(c / sun_e) for c in sun_rgb)
log("sun", REPORT["sun"], "energy", round(sun_e, 2))


# ======================================================================= cameras
def cam(name, loc, target, lens, z_above=None, exposure=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.03
    cd.clip_end = 20000
    ob = bpy.data.objects.new(name, cd)
    x, y, z = loc
    if z_above is not None:
        z = float(zat(x, y)) + z_above
    ob.location = (x, y, z)
    L.look_at(ob, target)
    ob["exposure_offset"] = exposure
    C_CAM.objects.link(ob)
    return ob


ON = np.array([0.94, -0.35])           # offshore normal
TA = np.array([0.35, 0.94])            # alongshore (north)
w_a = shore_point(240.0, 0.0)
pa = w_a - ON * 30
cam("CAM_a_beach_eye_waves", (pa[0], pa[1], 0), tuple(np.r_[w_a + ON * 60 - TA * 25, 0.6]), 30, z_above=1.65)
w_b = shore_point(205.0, 0.0)
pb = w_b - ON * 4.5
tb = w_b + ON * 3 + TA * 14
cam("CAM_b_swash_low", (pb[0], pb[1], 0), (tb[0], tb[1], float(zat(*w_b)) - 0.15), 24, z_above=0.55)
pc, tvc, nvc = edge_at(118.0)
cpos_c = np.array(pc[:2]) - nvc * 1.2
sea_c = shore_point(150.0, -2.0)
cam("CAM_c_promenade_to_sea", (cpos_c[0], cpos_c[1], pc[2] + 1.65), (sea_c[0], sea_c[1], 0.3), 40)
# (j) the promenade edge from the sand: granite steps, drift wedge, sand spill
pj, tvj, nvj = edge_at(150.0)
cj = np.array(pj[:2]) + nvj * 7.0 - tvj * 6.5
cam("CAM_j_promenade_steps", (cj[0], cj[1], 0), (pj[0] + nvj[0] * 0.5, pj[1] + nvj[1] * 0.5, pj[2] - 0.5), 28, z_above=1.6)
# (d) on the east footpath of Napier Bridge, against the balustrade, looking down the Cooum to the mouth; the spot along
# the deck is chosen so that no arch hanger, lamp post or baluster post blocks the view
NEARB = []
for o in scene.objects:
    if o.type == "MESH" and o.name.startswith("BR_"):
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        if max(v.y for v in bb) > 670 and min(v.y for v in bb) < 775 and max(v.x for v in bb) > 585:
            NEARB.append(o)
BVH_B = bvh_of(NEARB)
dirE = Vector((0.97, -0.23, 0.0)).normalized()
tgt_d = Vector((1250.0, 560.0, 0.0))
best = None
for yc in np.arange(684.0, 766.0, 1.0):
    xc = 598.0 + 0.236 * (yc - 712.0)
    zd, _ = ray_down(xc, yc, tree=BVH_D)
    if zd is None:
        continue
    start = Vector((xc, yc, zd + 0.6)) + dirE * 25.0
    hit, _, _, _ = BVH_B.ray_cast(start, -dirE, 30.0)
    if hit is None:
        continue
    cp = hit - dirE * 0.5
    zf, _ = ray_down(cp.x, cp.y, tree=BVH_D)
    if zf is None:
        continue
    eye = Vector((cp.x, cp.y, zf + 1.62))
    blocked = 0
    n = 0
    fwd = (tgt_d - eye).normalized()
    for ang in np.linspace(-22, 22, 12):
        for pit in (-0.06, 0.0, 0.05):
            dv = (Matrix.Rotation(math.radians(ang), 3, "Z") @ fwd + Vector((0, 0, pit))).normalized()
            h2 = BVH_B.ray_cast(eye + dv * 0.05, dv, 8.0)
            n += 1
            blocked += h2[0] is not None
    score = blocked / n
    if best is None or score < best[0]:
        best = (score, eye)
REPORT["cam_d_block_fraction"] = round(best[0], 3)
cam("CAM_d_bridge_to_mouth", tuple(best[1]), tuple(tgt_d), 32)
cam("CAM_e_bank_waterline", (672.0, 607.3, 0), (670.5, 613.0, -0.1), 30, z_above=1.1)
cam("CAM_f_high_oblique", (1560.0, -330.0, 300.0), (1080.0, 560.0, 0.0), 28)
# close-ups (100 % detail views): swash front, hyacinth mat at the bank, high-tide (wrack) line
pg1 = shore_point(214.0, 3.2)
pg2 = shore_point(217.0, 0.3)
cam("CAM_g_swash_closeup", (pg1[0], pg1[1], 0), (pg2[0], pg2[1], float(zat(*pg2)) - 0.05), 30, z_above=0.45)
hy = np.array([p_[:2] for p_ in SCAT["hyacinth"]])
hsel = hy[np.hypot(hy[:, 0] - 720.0, hy[:, 1] - 607.0) < 8.0]
hc = hsel.mean(axis=0) if len(hsel) else np.array([720.0, 607.0])
# stand on the nearest bank crest south of the mat (first point going south whose ground is above +1.2 m)
cy_ = hc[1]
while cy_ > hc[1] - 25 and float(zat(hc[0], cy_)) < 1.2:
    cy_ -= 0.25
REPORT["cam_h_mat_centre"] = [round(float(hc[0]), 1), round(float(hc[1]), 1)]
cam("CAM_h_hyacinth_closeup", (hc[0] - 1.5, cy_ - 0.8, 0), (hc[0], hc[1], 0.05), 35, z_above=1.55)
wr = np.array([w_[:2] for w_ in SCAT["wrack"]])
wsel = wr[np.hypot(wr[:, 0] - shore_point(236.0, 24.0)[0], wr[:, 1] - 236.0) < 25.0]
# densest 4 m patch of the wrack line near y 236: the camera stands 2.6 m landward of it, a little to the south
if len(wsel):
    cnt = [(np.hypot(wsel[:, 0] - q[0], wsel[:, 1] - q[1]) < 2.0).sum() for q in wsel]
    pw2 = wsel[int(np.argmax(cnt))]
else:
    pw2 = shore_point(236.0, 24.0)
pw1 = pw2 - ON * 2.6 - TA * 1.8
cam("CAM_i_wrack_closeup", (pw1[0], pw1[1], 0), (pw2[0] + ON[0] * 0.6, pw2[1] + ON[1] * 0.6, float(zat(*pw2))), 30,
    z_above=1.05)
scene.camera = bpy.data.objects["CAM_a_beach_eye_waves"]

# ======================================================================= render settings
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "GPU"
cy.samples = 160
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.01
cy.sample_clamp_indirect = 10.0      # no fireflies from sun glints on ripples / foam (direct light unclamped)
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.max_bounces = 12
cy.diffuse_bounces = 3
cy.glossy_bounces = 4
cy.transmission_bounces = 10
cy.volume_bounces = 2
cy.transparent_max_bounces = 12
cy.caustics_reflective = False
cy.caustics_refractive = False
cy.dicing_rate = 1.0
cy.offscreen_dicing_scale = 6.0
cy.max_subdivisions = 10
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.image_settings.file_format = "PNG"
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Base Contrast"
except Exception as e:  # noqa
    print("view transform:", e)
scene.view_settings.exposure = -0.8

json.dump(REPORT, open(os.path.join(D4, "build_report.json"), "w"), indent=1)
os.makedirs(os.path.dirname(BLEND4), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=BLEND4, relative_remap=True)
log("saved", BLEND4)
