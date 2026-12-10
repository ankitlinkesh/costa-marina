"""Napier-Marina slice: import element exports (terrain tiles, roads, bridge, ... made by Art/NapierMarina/scripts/slice_export.py)
into /Game/NapierMarina/<Element>/{Textures,Materials,Meshes} and place them in /Game/NapierMarina/L_NapierMarina.

Run through Game/Scripts/import_napier_slice.ps1 (editor -nullrhi, quits when done). Idempotent: assets are replaced in place, actors tagged
NM_<ELEMENT> are deleted and re-placed. The landmarks (tag NM_LM) and environment (NM_ENV) are left alone, except:
  * the flat NM_Ground slab is removed once an NM_TERRAIN actor exists
  * NM_PlayerStart is moved onto the road surface at the Napier bridge (height from the exporters' ray probes, + 1 m)
Props (manifest "props": one FBX + many instance transforms): one actor per prop with an instanced static mesh component, never one actor per instance.
Nanite: on for elements in NANITE_ELEMENTS (buildings, dressing, beach/sea) and everything when PROJECTA_NANITE=1; otherwise off as before.
Material kinds: tiled / unique (baked textures), water (M_NM_Water, flat dark blue-green), masked props (M_NM_Masked, two-sided cutout).
Env: PROJECTA_NM_EXPORTS (';' separated export folders), PROJECTA_REPORT (json report path), PROJECTA_NANITE,
  PROJECTA_NM_LIB=1: only define the functions (nm_cc0_apply.py / nm_road_decals.py import this file), do not run the import.
CC0 surfaces: material instances named in Art/NapierMarina/data/cc0_surfaces.json get a real CC0 photo-scanned set instead of the baked swatch (cc0()).
Wind: foliage props (FOLIAGE: trees, palms, shrubs, weeds, grass) get the WPO sway of M_NM_Masked / M_NM_Unique switched on in all their
material instances (wind_ready / wind_prop) and a WPO disable distance on their instanced component. Grass on the lawns: nm_foliage.py (after import).
Coordinates as import_napier_landmarks.py: UE X = (10200 + x) * 100, UE Y = -(25850 + y) * 100, UE Z = z * 100, mesh pivots from the manifest.
Shared swatches (materials baked once, used by several elements) go to /Game/NapierMarina/Shared.
"""
import fnmatch
import json
import math
import os
import re
import sys
import time

import unreal

try:
    _here = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _here = os.path.join(unreal.Paths.project_dir(), "Scripts")
sys.path.insert(0, _here)
import nm_rot

SRCS = [p for p in os.environ.get("PROJECTA_NM_EXPORTS", "").split(";") if p]
REPORT = os.environ.get("PROJECTA_REPORT", "")
ROOT = "/Game/NapierMarina"
LEVEL = ROOT + "/L_NapierMarina"
SHARED = ROOT + "/Shared"
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
X0, Y0 = 10200.0, 25850.0
START_XY = (10815.68 - X0, 26628.21 - Y0)      # drive.ps1 place "napier": UE X 1081568, Y -2662821 (slice-local m)
START_YAW = 103.3
LAMP_CD = 3000.0                                 # street lamp head (Blender 2500 W spot), ~35 lux on the road from 9 m
NANITE_ELEMENTS = {"Buildings", "Dressing", "BeachSea"}   # BeachSea: ~25M tris of hyacinth instances
ART = os.path.normpath(os.path.join(_here, "..", "Art", "NapierMarina"))
SHARED_SRC = os.path.join(ART, "export", "_shared", "textures")   # export/_shared/textures (Art/NapierMarina/scripts/nm_shared_textures.py)
CC0_DIR = os.path.join(ART, "textures", "cc0")                    # Art/NapierMarina/scripts/cc0_fetch.py
CC0 = json.load(open(os.path.join(ART, "data", "cc0_surfaces.json"), encoding="utf-8"))
GLASS = re.compile(r"glass|vidro|windscreen", re.I)     # flat-colour glass slots of props: dark blue-grey, smooth (estimated socket colours read as grey)
FOLIAGE = re.compile(r"^SM_(?!tree_guard|B4_wrack|W4_).*(tree|palm|shrub|bougainvillea|grass|nettle|weed)", re.I)   # props that sway in the wind (all their slots)
WIND_DIR = (-0.93, -0.36)                                # sway axis: sea breeze from the east-south-east (UE X east, Y south)
state = {"busy": False, "done": False}
report = {"ok": False, "steps": [], "warnings": [], "counts": {}, "elements": {}}


def log(m):
    unreal.log("[ProjectANM] " + m)
    report["steps"].append(m)


def warn(m):
    unreal.log_warning("[ProjectANM] " + m)
    report["warnings"].append(m)


def finish(ok):
    state["done"] = True
    report["ok"] = bool(ok)
    if REPORT:
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
    unreal.unregister_slate_post_tick_callback(handle)
    unreal.SystemLibrary.quit_editor()


def ue_loc(p):
    return unreal.Vector((X0 + p[0]) * 100.0, -(Y0 + p[1]) * 100.0, p[2] * 100.0)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def element_name(man):
    """'02_napier_bridge' -> 'NapierBridge'"""
    return "".join(w.capitalize() for w in re.sub(r"^\d+_", "", man["element"]).split("_"))


# ------------------------------------------------------------------------------------------------------------ textures
TEX = {}


def import_file(path, dest, name, options=None):
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", path)
    t.set_editor_property("destination_path", dest)
    t.set_editor_property("destination_name", name)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("automated", True)
    t.set_editor_property("save", False)
    if options is not None:
        t.set_editor_property("options", options)
    AT.import_asset_tasks([t])
    return EAL.load_asset(dest + "/" + name)


def texture(src, rel, dest):
    full = os.path.normpath(os.path.join(src, rel))
    if full in TEX:
        return TEX[full]
    base = os.path.splitext(os.path.basename(full))[0]
    tex = import_file(full, dest, base if base.startswith("T_") else "T_" + base)
    if tex is None:
        raise RuntimeError("texture import failed: " + full)
    if base.endswith("_N"):
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", True)        # Blender bakes OpenGL normals
        tex.set_editor_property("srgb", False)
    elif base.endswith("_R"):
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        tex.set_editor_property("srgb", False)
    else:
        tex.set_editor_property("srgb", True)
    if "/Terrain/" in dest:
        tex.set_editor_property("max_texture_size", 1024)   # 243 unique 2K terrain bakes were ~1 GB of an 8 GB GPU
    EAL.save_loaded_asset(tex)
    TEX[full] = tex
    return tex


# ------------------------------------------------------------------------------------------------- master materials
def node(m, cls, x, y):
    return MEL.create_material_expression(m, cls, x, y)


def tex_param(m, name, x, y, sampler, default):
    n = node(m, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("sampler_type", sampler)
    n.set_editor_property("texture", default)
    return n


def nanite_ready(m):
    """masters made before Nanite elements existed have used_with_nanite off"""
    if not m.get_editor_property("used_with_nanite"):
        m.set_editor_property("used_with_nanite", True)
        MEL.recompile_material(m)
        EAL.save_loaded_asset(m)
    return m


def two_sided_ready(m):
    """tiled masters made before the road-skirt fix are one-sided"""
    if not m.get_editor_property("two_sided"):
        m.set_editor_property("two_sided", True)
        MEL.recompile_material(m)
        EAL.save_loaded_asset(m)
    return m


def ism_ready(m):
    """props are instanced: without this usage flag the game draws them with the default grid material"""
    if not m.get_editor_property("used_with_instanced_static_meshes"):
        m.set_editor_property("used_with_instanced_static_meshes", True)
        MEL.recompile_material(m)
        EAL.save_loaded_asset(m)
    return m


def vc_ready(m):
    """M_NM_TiledPaint made before 2026-12-07 has the VertexColor node unconnected (white walls): connect it to the last multiply's B"""
    e = MEL.get_material_property_input_node(m, unreal.MaterialProperty.MP_BASE_COLOR)
    ins = MEL.get_inputs_for_material_expression(m, e)
    if len(ins) > 1 and ins[1] is None:
        vc = node(m, unreal.MaterialExpressionVertexColor, -500, -600)
        if not MEL.connect_material_expressions(vc, "", e, "B"):
            raise RuntimeError("could not connect VertexColor in " + m.get_name())
        MEL.recompile_material(m)
        EAL.save_loaded_asset(m)
        log("fixed vertex colour input of " + m.get_name())
    return m


def wind_ready(m):
    """step 4 wind (2026-12-09): World Position Offset sway behind the static switch 'Wind' (off by default: buildings and other props keep
    their WPO-free shaders). offset = WIND_DIR * WindAmp (cm) * h^2 * (0.7 sin(f t + r) + 0.3 sin(2.7 f t + 1.7 r)) * slow gust,
    h = saturate(local z / WindH): the trunk base stays put, the crown moves most; r = per-instance random phase. A pure function of the
    vertex's local height, so trunk (M_NM_Unique) and leaves (M_NM_Masked) of one tree move together and nothing detaches."""
    if "Wind2" in [str(x) for x in MEL.get_scalar_parameter_names(m)]:
        return m

    def link1(a, b):                                        # single-input nodes: the input pin name differs between node classes
        if not any(MEL.connect_material_expressions(a, "", b, pin) for pin in ("", "Input", "VectorInput")):
            raise RuntimeError(m.get_name() + ": could not connect " + b.get_class().get_name())

    def scalar(name, v, y):
        p = node(m, unreal.MaterialExpressionScalarParameter, -1600, y)
        p.set_editor_property("parameter_name", name)
        p.set_editor_property("default_value", v)
        return p

    def op(cls, a, b, y, x=-1300):                         # a / b: expression or float constant
        e = node(m, cls, x, y)
        for pin, v in (("A", a), ("B", b)):
            if isinstance(v, float):
                e.set_editor_property("const_" + pin.lower(), v)
            else:
                MEL.connect_material_expressions(v, "", e, pin)
        return e

    def sine(x, y):
        s = node(m, unreal.MaterialExpressionSine, -1000, y)          # period 1: x in cycles
        link1(x, s)
        return s

    y0 = 1800
    lp = node(m, unreal.MaterialExpressionLocalPosition, -1800, y0)
    lz = node(m, unreal.MaterialExpressionComponentMask, -1600, y0)
    lz.set_editor_property("b", True)
    link1(lp, lz)
    h = node(m, unreal.MaterialExpressionSaturate, -1300, y0)
    link1(op(unreal.MaterialExpressionDivide, lz, scalar("WindH", 800.0, y0 + 100), y0, -1450), h)
    h2 = op(unreal.MaterialExpressionMultiply, h, h, y0, -1150)
    ft = op(unreal.MaterialExpressionMultiply, node(m, unreal.MaterialExpressionTime, -1600, y0 + 250), scalar("WindFreq", 0.3, y0 + 350), y0 + 250)
    rnd = node(m, unreal.MaterialExpressionPerInstanceRandom, -1600, y0 + 450)
    s1 = sine(op(unreal.MaterialExpressionAdd, ft, rnd, y0 + 300), y0 + 300)
    s2 = sine(op(unreal.MaterialExpressionAdd, op(unreal.MaterialExpressionMultiply, ft, 2.7, y0 + 400, -1450),
                 op(unreal.MaterialExpressionMultiply, rnd, 1.7, y0 + 500, -1450), y0 + 450), y0 + 450)
    s = op(unreal.MaterialExpressionAdd, op(unreal.MaterialExpressionMultiply, s1, 0.7, y0 + 300, -850),
           op(unreal.MaterialExpressionMultiply, s2, 0.3, y0 + 450, -850), y0 + 350, -700)
    gust = op(unreal.MaterialExpressionAdd, op(unreal.MaterialExpressionMultiply, sine(op(unreal.MaterialExpressionMultiply, ft, 0.15, y0 + 600), y0 + 600),
                                                0.25, y0 + 600, -850), 0.75, y0 + 600, -700)
    amp = op(unreal.MaterialExpressionMultiply, op(unreal.MaterialExpressionMultiply, s, gust, y0 + 400, -550),
             op(unreal.MaterialExpressionMultiply, h2, scalar("WindAmp", 10.0, y0 - 100), y0, -850), y0 + 200, -400)
    d = node(m, unreal.MaterialExpressionConstant3Vector, -550, y0 + 700)
    d.set_editor_property("constant", unreal.LinearColor(WIND_DIR[0], WIND_DIR[1], 0.0, 1.0))
    off = op(unreal.MaterialExpressionMultiply, d, amp, y0 + 300, -250)
    zero = node(m, unreal.MaterialExpressionConstant3Vector, -250, y0 + 500)
    sw = node(m, unreal.MaterialExpressionStaticSwitchParameter, -50, y0 + 300)
    sw.set_editor_property("parameter_name", "Wind")
    sw.set_editor_property("default_value", False)
    MEL.connect_material_expressions(off, "", sw, "True")
    MEL.connect_material_expressions(zero, "", sw, "False")
    if not MEL.connect_material_property(sw, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET):
        raise RuntimeError("could not connect wind WPO in " + m.get_name())
    scalar("Wind2", 2.0, y0 + 900)                          # version marker: unique / masked masters without it are rebuilt by master()
    m.set_editor_property("max_world_position_offset_displacement", 40.0)   # culling bounds (Nanite and VSM): the sway never exceeds WindAmp <= 18 cm
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    log("wind (WPO, static switch Wind) added to " + m.get_name())
    return m


def foliage_height_m(sm, pr):
    """world height of a foliage prop (mesh top * median instance scale)"""
    b = sm.get_bounds()
    sc = sorted(i["scale"][2] for i in pr["instances"]) or [1.0]
    return max(0.05, (b.origin.z + b.box_extent.z) / 100.0) * sc[len(sc) // 2]


def wind_mi(mi, top_cm, amp_cm):
    """turn the sway on for one foliage material instance: WindH = the prop's local top (so h runs 0..1 trunk base -> crown), WindAmp in cm"""
    MEL.set_material_instance_static_switch_parameter_value(mi, "Wind", True)
    MEL.set_material_instance_scalar_parameter_value(mi, "WindH", float(max(top_cm, 5.0)))
    MEL.set_material_instance_scalar_parameter_value(mi, "WindAmp", float(amp_cm))
    MEL.update_material_instance(mi)
    EAL.save_loaded_asset(mi)


def wind_prop(sm, pr):
    """all slots of a foliage prop sway: gentle coastal breeze, ~1.5 % of the height at the top plus up to 3 cm for small plants
    (0.1 m grass ~1 cm, 1 m shrub 4.5 cm, 10 m tree 18 cm max)"""
    b = sm.get_bounds()
    hm = foliage_height_m(sm, pr)
    amp = min(18.0, 1.5 * hm + min(3.0, 8.0 * hm))
    for i in range(len(sm.get_editor_property("static_materials"))):
        mi = sm.get_material(i)
        if isinstance(mi, unreal.MaterialInstanceConstant):
            wind_mi(mi, b.origin.z + b.box_extent.z, amp)
    return amp


def wind_component(c, height_m):
    """foliage instances: evaluate WPO only within a distance (beyond it the sway is invisible and only costs: VSM page invalidation)"""
    c.set_editor_property("evaluate_world_position_offset", True)
    c.set_editor_property("world_position_offset_disable_distance", 15000 if height_m > 3.0 else 5000)


def water_master():
    """simple opaque water: dark blue-green, roughness 0.05, metallic 0 (a real water shader replaces it later)"""
    path = SHARED + "/Materials/M_NM_Water"
    if EAL.does_asset_exist(path):
        return EAL.load_asset(path)
    m = AT.create_asset("M_NM_Water", SHARED + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("two_sided", True)
    c = node(m, unreal.MaterialExpressionVectorParameter, -500, 0)
    c.set_editor_property("parameter_name", "WaterColor")
    c.set_editor_property("default_value", unreal.LinearColor(0.012, 0.075, 0.085, 1))
    r = node(m, unreal.MaterialExpressionConstant, -500, 200)
    r.set_editor_property("r", 0.05)
    mt = node(m, unreal.MaterialExpressionConstant, -500, 300)
    mt.set_editor_property("r", 0.0)
    MEL.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(mt, "", unreal.MaterialProperty.MP_METALLIC)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    log("master M_NM_Water")
    return m


def master(name, tiled, masked=False, vcolor=False):
    """M_NM_Tiled (UV in metres / TileM), M_NM_Unique (UV 0..1) or M_NM_Masked (unique + alpha cutout, two-sided, Nanite) in /Game/NapierMarina/Shared/Materials.
    Reused when present. Tiled masters without the AntiTile4 marker and unique / masked masters without the Wind2 marker (step 4 wind) are
    rebuilt in place, so their instances keep parent and parameters."""
    path = SHARED + "/Materials/" + name
    if EAL.does_asset_exist(path):
        m = EAL.load_asset(path)
        if ("AntiTile4" if tiled else "Wind2") in [str(x) for x in MEL.get_scalar_parameter_names(m)]:
            if vcolor:
                vc_ready(m)
            if tiled:
                two_sided_ready(m)
            return ism_ready(m)
        MEL.delete_all_material_expressions(m)
    else:
        m = AT.create_asset(name, SHARED + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    if masked:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("two_sided", True)
    if tiled:
        m.set_editor_property("two_sided", True)    # road skirts / kerb sides are built with mixed winding; one-sided showed gaps under them
    dflt = {"BC": EAL.load_asset("/Engine/EngineResources/DefaultTexture"), "N": EAL.load_asset("/Engine/EngineMaterials/DefaultNormal"),
            "R": texture(SHARED_SRC, "T_NM_White_R.png", SHARED + "/Textures")}   # linear: the engine's WhiteSquareTexture is sRGB and fails the Masks sampler
    kinds = (("BC", -300, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, "RGB"), ("N", 0, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, "RGB"),
             ("R", 300, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, "R"))

    def sample(uv, x):
        out = []
        for k, y, smp, pin in kinds:
            t = tex_param(m, k, x, y, smp, dflt[k])
            MEL.connect_material_expressions(uv, "", t, "UVs")
            out.append((t, pin))
        return out

    tc = node(m, unreal.MaterialExpressionTextureCoordinate, -1600, 0)
    if not tiled:
        (bc, bcp), (n, np_), (r, rp) = sample(tc, -500)
    else:
        tm = node(m, unreal.MaterialExpressionScalarParameter, -1600, 150)
        tm.set_editor_property("parameter_name", "TileM")
        tm.set_editor_property("default_value", 4.0)
        uv = node(m, unreal.MaterialExpressionDivide, -1400, 50)
        MEL.connect_material_expressions(tc, "", uv, "A")
        MEL.connect_material_expressions(tm, "", uv, "B")
        # anti-tiling: a second sample, rotated 37 deg and scaled 0.83 so its repeat never lines up with the first, blended in over ~half the surface
        rows = []
        for k, (cx, cy) in enumerate(((math.cos(0.65), -math.sin(0.65)), (math.sin(0.65), math.cos(0.65)))):
            v = node(m, unreal.MaterialExpressionConstant2Vector, -1400, 300 + 120 * k)
            v.set_editor_property("r", cx * 0.83)
            v.set_editor_property("g", cy * 0.83)
            d = node(m, unreal.MaterialExpressionDotProduct, -1200, 300 + 120 * k)
            MEL.connect_material_expressions(uv, "", d, "A")
            MEL.connect_material_expressions(v, "", d, "B")
            rows.append(d)
        uv2 = node(m, unreal.MaterialExpressionAppendVector, -1000, 350)
        MEL.connect_material_expressions(rows[0], "", uv2, "A")
        MEL.connect_material_expressions(rows[1], "", uv2, "B")
        first, second = sample(uv, -500), sample(uv2, -750)
        # world-scale noise (UVs are metres): B channel at 60 m drives the blend, R/G at 90 m and 350 m drive brightness
        noise_tex = texture(SHARED_SRC, "T_NM_MacroNoise_R.png", SHARED + "/Textures")
        nz = []
        for i, metres in enumerate((60.0, 90.0, 350.0)):
            sc = node(m, unreal.MaterialExpressionMultiply, -1400, 700 + 200 * i)
            sc.set_editor_property("const_b", 1.0 / metres)
            MEL.connect_material_expressions(tc, "", sc, "A")
            t = node(m, unreal.MaterialExpressionTextureSample, -1200, 700 + 200 * i)
            t.set_editor_property("texture", noise_tex)
            t.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
            MEL.connect_material_expressions(sc, "", t, "UVs")
            nz.append(t)
        mask = node(m, unreal.MaterialExpressionSmoothStep, -1000, 700)
        mask.set_editor_property("const_min", 0.35)
        mask.set_editor_property("const_max", 0.65)
        MEL.connect_material_expressions(nz[0], "B", mask, "Value")
        at = node(m, unreal.MaterialExpressionScalarParameter, -1000, 550)   # 0 for patterned pavers: the rotated sample would draw a second grid
        at.set_editor_property("parameter_name", "AntiTile")
        at.set_editor_property("default_value", 1.0)
        mask_at = node(m, unreal.MaterialExpressionMultiply, -850, 650)
        MEL.connect_material_expressions(mask, "", mask_at, "A")
        MEL.connect_material_expressions(at, "", mask_at, "B")
        mask = mask_at
        mixed = []
        for i, ((t1, pin), (t2, _)) in enumerate(zip(first, second)):
            l = node(m, unreal.MaterialExpressionLinearInterpolate, -250, -300 + 300 * i)
            MEL.connect_material_expressions(t1, pin, l, "A")
            MEL.connect_material_expressions(t2, pin, l, "B")
            MEL.connect_material_expressions(mask, "", l, "Alpha")
            mixed.append((l, ""))
        (bc, bcp), (n, np_), (r, rp) = mixed
        macro_a = node(m, unreal.MaterialExpressionLinearInterpolate, -1000, 950)
        macro_a.set_editor_property("const_alpha", 0.5)
        MEL.connect_material_expressions(nz[1], "R", macro_a, "A")
        MEL.connect_material_expressions(nz[2], "G", macro_a, "B")
        macro = node(m, unreal.MaterialExpressionLinearInterpolate, -800, 950)
        for k, (pn, v) in enumerate((("MacroMin", 0.78), ("MacroMax", 1.12))):
            p = node(m, unreal.MaterialExpressionScalarParameter, -1000, 1100 + 100 * k)
            p.set_editor_property("parameter_name", pn)
            p.set_editor_property("default_value", v)
            MEL.connect_material_expressions(p, "", macro, "AB"[k])
        MEL.connect_material_expressions(macro_a, "", macro, "Alpha")
        mk = node(m, unreal.MaterialExpressionScalarParameter, -800, 1300)   # version marker: masters without it are rebuilt
        mk.set_editor_property("parameter_name", "AntiTile4")
        mk.set_editor_property("default_value", 2.0)
        bm = node(m, unreal.MaterialExpressionMultiply, -100, -500)
        MEL.connect_material_expressions(bc, bcp, bm, "A")
        MEL.connect_material_expressions(macro, "", bm, "B")
        bc, bcp = bm, ""
    tint = node(m, unreal.MaterialExpressionVectorParameter, 0, -650)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(1, 1, 1, 1))
    col = node(m, unreal.MaterialExpressionMultiply, 150, -500)
    MEL.connect_material_expressions(bc, bcp, col, "A")
    MEL.connect_material_expressions(tint, "", col, "B")
    if vcolor:                                              # M_NM_TiledPaint: per-building paint arrives as (linear) vertex colour
        vc = node(m, unreal.MaterialExpressionVertexColor, 150, -750)
        col2 = node(m, unreal.MaterialExpressionMultiply, 300, -550)
        MEL.connect_material_expressions(col, "", col2, "A")
        MEL.connect_material_expressions(vc, "", col2, "B")      # VertexColor's RGB output is unnamed ("RGB" silently fails)
        col = col2
    MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(n, np_, unreal.MaterialProperty.MP_NORMAL)
    MEL.connect_material_property(r, rp, unreal.MaterialProperty.MP_ROUGHNESS)
    mt = node(m, unreal.MaterialExpressionScalarParameter, 0, 500)
    mt.set_editor_property("parameter_name", "Metallic")
    mt.set_editor_property("default_value", 0.0)
    MEL.connect_material_property(mt, "", unreal.MaterialProperty.MP_METALLIC)
    if masked:
        MEL.connect_material_property(bc, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    assert MEL.get_material_property_input_node(m, unreal.MaterialProperty.MP_BASE_COLOR) is not None, name + ": base colour unconnected"
    log("master " + name + (" (anti-tiling v2)" if tiled else ""))
    return m if tiled else wind_ready(m)

def ground_master():
    """M_NM_Ground: unique terrain bake (BC/N/R, UV 0..1) plus a world-space CC0 detail set (DBC/DN/DR, DetailM metres per repeat):
    detail luminance * DetailGain modulates the bake colour, its normal adds to the bake normal, both scaled by DetailAmt"""
    path = SHARED + "/Materials/M_NM_Ground"
    if EAL.does_asset_exist(path):
        return EAL.load_asset(path)
    m = AT.create_asset("M_NM_Ground", SHARED + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_nanite", True)
    dflt = {"BC": EAL.load_asset("/Engine/EngineResources/DefaultTexture"), "N": EAL.load_asset("/Engine/EngineMaterials/DefaultNormal"),
            "R": texture(SHARED_SRC, "T_NM_White_R.png", SHARED + "/Textures")}
    smp = {"BC": unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, "N": unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL,
           "R": unreal.MaterialSamplerType.SAMPLERTYPE_MASKS}

    def scalar(name, v, x, y):
        p = node(m, unreal.MaterialExpressionScalarParameter, x, y)
        p.set_editor_property("parameter_name", name)
        p.set_editor_property("default_value", v)
        return p

    def link1(a, b):                                        # single-input nodes: the input pin name differs between node classes
        if not any(MEL.connect_material_expressions(a, "", b, pin) for pin in ("", "Input", "VectorInput")):
            raise RuntimeError("M_NM_Ground: could not connect " + b.get_class().get_name())

    tc = node(m, unreal.MaterialExpressionTextureCoordinate, -1600, 0)
    wp = node(m, unreal.MaterialExpressionWorldPosition, -1600, 600)
    xy = node(m, unreal.MaterialExpressionComponentMask, -1450, 600)
    xy.set_editor_property("r", True)
    xy.set_editor_property("g", True)
    link1(wp, xy)
    cm = node(m, unreal.MaterialExpressionMultiply, -1450, 750)
    cm.set_editor_property("const_b", 100.0)                    # metres -> cm
    MEL.connect_material_expressions(scalar("DetailM", 2.0, -1600, 750), "", cm, "A")
    duv = node(m, unreal.MaterialExpressionDivide, -1300, 650)
    MEL.connect_material_expressions(xy, "", duv, "A")
    MEL.connect_material_expressions(cm, "", duv, "B")
    bake, det = {}, {}
    for i, k in enumerate(("BC", "N", "R")):
        bake[k] = tex_param(m, k, -900, -300 + 300 * i, smp[k], dflt[k])
        MEL.connect_material_expressions(tc, "", bake[k], "UVs")
        det[k] = tex_param(m, "D" + k, -1100, 500 + 300 * i, smp[k], dflt[k])
        MEL.connect_material_expressions(duv, "", det[k], "UVs")
    amt = scalar("DetailAmt", 0.5, -900, 1400)
    lum = node(m, unreal.MaterialExpressionDotProduct, -800, 500)
    w = node(m, unreal.MaterialExpressionConstant3Vector, -950, 450)
    w.set_editor_property("constant", unreal.LinearColor(0.2126, 0.7152, 0.0722, 1))
    MEL.connect_material_expressions(det["BC"], "RGB", lum, "A")
    MEL.connect_material_expressions(w, "", lum, "B")
    g = node(m, unreal.MaterialExpressionMultiply, -650, 500)
    MEL.connect_material_expressions(lum, "", g, "A")
    MEL.connect_material_expressions(scalar("DetailGain", 4.0, -800, 650), "", g, "B")
    mod = node(m, unreal.MaterialExpressionLinearInterpolate, -500, 500)
    mod.set_editor_property("const_a", 1.0)
    MEL.connect_material_expressions(g, "", mod, "B")
    MEL.connect_material_expressions(amt, "", mod, "Alpha")
    col = node(m, unreal.MaterialExpressionMultiply, -300, -300)
    MEL.connect_material_expressions(bake["BC"], "RGB", col, "A")
    MEL.connect_material_expressions(mod, "", col, "B")
    dxy = node(m, unreal.MaterialExpressionComponentMask, -800, 800)
    dxy.set_editor_property("r", True)
    dxy.set_editor_property("g", True)
    link1(det["N"], dxy)
    dxa = node(m, unreal.MaterialExpressionMultiply, -650, 800)
    MEL.connect_material_expressions(dxy, "", dxa, "A")
    MEL.connect_material_expressions(amt, "", dxa, "B")
    zero = node(m, unreal.MaterialExpressionConstant, -650, 900)
    d3 = node(m, unreal.MaterialExpressionAppendVector, -500, 800)
    MEL.connect_material_expressions(dxa, "", d3, "A")
    MEL.connect_material_expressions(zero, "", d3, "B")
    nadd = node(m, unreal.MaterialExpressionAdd, -350, 0)
    MEL.connect_material_expressions(bake["N"], "RGB", nadd, "A")
    MEL.connect_material_expressions(d3, "", nadd, "B")
    nn = node(m, unreal.MaterialExpressionNormalize, -200, 0)
    link1(nadd, nn)
    rl = node(m, unreal.MaterialExpressionLinearInterpolate, -300, 300)
    MEL.connect_material_expressions(bake["R"], "R", rl, "A")
    MEL.connect_material_expressions(det["R"], "R", rl, "B")
    MEL.connect_material_expressions(amt, "", rl, "Alpha")
    MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(nn, "", unreal.MaterialProperty.MP_NORMAL)
    MEL.connect_material_property(rl, "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(scalar("Metallic", 0.0, -300, 500), "", unreal.MaterialProperty.MP_METALLIC)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    assert MEL.get_material_property_input_node(m, unreal.MaterialProperty.MP_NORMAL) is not None, "M_NM_Ground: normal unconnected"
    log("master M_NM_Ground")
    return m


def cc0(name, parent, p):
    """main surfaces: a real CC0 photo-scanned set (data/cc0_surfaces.json) instead of the baked 4 m swatch; tint keeps the designed albedo.
    'detail' entries (terrain) keep their unique bake and get the set as world-space detail through M_NM_Ground. Returns (parent, params)."""
    e = next((v for k, v in CC0["surfaces"].items() if fnmatch.fnmatchcase(name, k)), None)
    if e is None:
        return parent, p
    s = CC0["sets"][e["set"]]
    tex = {k: texture(os.path.join(CC0_DIR, e["set"]), f"{e['set']}_{k}.jpg", SHARED + "/CC0") for k in ("BC", "N", "R")}
    if e.get("detail"):
        return ground_master(), dict(p, DBC=tex["BC"], DN=tex["N"], DR=tex["R"], DetailM=e["detail_m"], DetailAmt=e["amount"], DetailGain=e["gain"])
    return parent, dict(p, TileM=s["tile_m"], AntiTile=s.get("anti_tile", 1.0), Tint=unreal.LinearColor(*e.get("tint", (1, 1, 1)), 1.0), **tex)


def make_mi(dest, name, parent, params):
    path = dest + "/" + name
    mi = EAL.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset(
        name, dest, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, parent)
    for k, v in params.items():
        if isinstance(v, unreal.Texture):
            MEL.set_material_instance_texture_parameter_value(mi, k, v)
        elif isinstance(v, unreal.LinearColor):
            MEL.set_material_instance_vector_parameter_value(mi, k, v)
        else:
            MEL.set_material_instance_scalar_parameter_value(mi, k, float(v))
    EAL.save_loaded_asset(mi)
    return mi


# ------------------------------------------------------------------------------------------------------------ meshes
def import_mesh(src, rel, dest, name, vcolor=False):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", True)
    ui.set_editor_property("import_as_skeletal", False)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    sd = ui.static_mesh_import_data
    sd.set_editor_property("vertex_color_import_option",
                           unreal.VertexColorImportOption.REPLACE if vcolor else unreal.VertexColorImportOption.IGNORE)
    sd.set_editor_property("combine_meshes", True)
    sd.set_editor_property("auto_generate_collision", False)
    sd.set_editor_property("generate_lightmap_u_vs", False)
    sm = import_file(os.path.join(src, rel), dest, name, ui)
    if sm is None:
        raise RuntimeError("mesh import failed: " + rel)
    return sm


def assign_slots(sm, slots, mis, what):
    mats = list(sm.get_editor_property("static_materials"))
    want = {norm(s["slot"]): s["mi"] for s in slots}
    for i, sl in enumerate(mats):
        sname = norm(str(sl.get_editor_property("material_slot_name")))
        mi = want.get(sname)
        if mi is None and i < len(slots):
            warn(f"{what}: slot '{sname}' not matched by name, using order -> {slots[i]['mi']}")
            mi = slots[i]["mi"]
        if mi is None or mi not in mis:
            warn(f"{what}: no material instance for slot {i} '{sname}'")
            continue
        sm.set_material(i, mis[mi])


def nanite(sm):
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", True)
    sm.set_editor_property("nanite_settings", ns)


def complex_as_simple(sm):
    bs = sm.get_editor_property("body_setup")
    if bs is not None:
        bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)


# --------------------------------------------------------------------------------------------------------------- level
def all_actors():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()


def tagged(a, tag):
    return tag in [str(t) for t in a.tags]


def spawn(obj, loc, rot, label, tag, folder):
    a = unreal.EditorLevelLibrary.spawn_actor_from_object(obj, loc, rot) if not isinstance(obj, type) else \
        unreal.EditorLevelLibrary.spawn_actor_from_class(obj, loc, rot)
    a.set_actor_label(label)
    a.set_editor_property("tags", [unreal.Name(tag)])
    a.set_folder_path("NapierMarina/" + folder)
    return a


def import_element(src, man, el):
    """assets for one element; returns {mesh name: StaticMesh}"""
    base = f"{ROOT}/{el}"
    use_nanite = True    # all elements: non-Nanite terrain/roads/bridge filled the 8 GB GPU through ray-tracing geometry
    tiled, unique = master("M_NM_Tiled", True), master("M_NM_Unique", False)
    if use_nanite:
        nanite_ready(tiled)
        nanite_ready(unique)
    paint = master("M_NM_TiledPaint", True, vcolor=True) if any(m.get("vc_paint") for m in man["materials"]) or \
        EAL.does_asset_exist(SHARED + "/Materials/M_NM_TiledPaint") else None      # existing: so master upgrades reach it from any element
    if paint and use_nanite:
        nanite_ready(paint)
    masked = master("M_NM_Masked", False, True) if any(s["masked"] for pr in man.get("props", []) for s in pr["slots"]) or \
        any(m.get("masked") for m in man["materials"]) else None
    mis = {}
    for m in man["materials"]:
        d = SHARED if m.get("shared") else base
        if m["kind"] == "water":
            mis[m["mi"]] = make_mi(d + "/Materials", m["mi"], water_master(), {})
            continue
        parent = paint if m.get("vc_paint") else masked if m.get("masked") else tiled if m["kind"] == "tiled" else unique   # masked: alpha-baked decals
        p = {"BC": texture(src, m["bc"], d + "/Textures"), "R": texture(src, m["r"], d + "/Textures"),
             "N": texture(src, m["n"], d + "/Textures"), "Metallic": m["metallic"]}
        if m["kind"] == "tiled":
            p["TileM"] = m["tile_m"]
        parent, p = cc0(m["mi"], parent, p)
        mis[m["mi"]] = make_mi(d + "/Materials", m["mi"], parent, p)
    white = EAL.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    for pr in man.get("props", []):                                 # prop materials: textures per material, flat colour via Tint
        for s in pr["slots"]:
            if s["mi"] in mis:
                continue
            p = {"Metallic": s["metallic"], "BC": texture(src, s["bc"], base + "/Textures") if s["bc"] else white}
            if not s["bc"]:
                p["Tint"] = unreal.LinearColor(s["color"][0], s["color"][1], s["color"][2], 1.0)
                if GLASS.search(s["slot"]):
                    p.update(Tint=unreal.LinearColor(0.03, 0.04, 0.05, 1.0), R=texture(SHARED_SRC, "T_NM_Glass_R.png", SHARED + "/Textures"), Metallic=0.0)
            if s["r"]:
                p["R"] = texture(src, s["r"], base + "/Textures")
            if s["n"]:
                p["N"] = texture(src, s["n"], base + "/Textures")
            mis[s["mi"]] = make_mi(base + "/Materials", s["mi"], masked if s["masked"] else unique, p)
    meshes = {}
    for i, m in enumerate(man["meshes"]):
        vcp = {x["mi"] for x in man["materials"] if x.get("vc_paint")}
        sm = import_mesh(src, m["fbx"], base + "/Meshes", m["name"], any(s["mi"] in vcp for s in m["slots"]))
        assign_slots(sm, m["slots"], mis, m["name"])
        if m.get("collision", "complex") == "complex":
            complex_as_simple(sm)
        if use_nanite:                                      # off for terrain / roads / bridge (GPU device reset during import in the first landmark run)
            nanite(sm)
        EAL.save_loaded_asset(sm)
        ext = sm.get_bounds().box_extent
        got = [ext.x * 2 / 100, ext.y * 2 / 100, ext.z * 2 / 100]
        if any(abs(g - w) > 0.05 + 0.02 * w for g, w in zip(got, m["bounds_m"])):
            warn(f"{m['name']}: bounds {got} differ from manifest {m['bounds_m']}")
        meshes[m["name"]] = sm
        if i % 40 == 39:
            unreal.SystemLibrary.collect_garbage()
    props = {}
    for i, pr in enumerate(man.get("props", [])):
        sm = import_mesh(src, pr["fbx"], base + "/Props", pr["name"])
        assign_slots(sm, pr["slots"], mis, pr["name"])
        if use_nanite:
            nanite(sm)
        EAL.save_loaded_asset(sm)
        if FOLIAGE.search(pr["name"]):
            wind_prop(sm, pr)
        props[pr["name"]] = sm
        unreal.SystemLibrary.collect_garbage()
    report["elements"][el] = {"materials": len(mis), "meshes": len(meshes), "props": len(props),
                              "instances": sum(len(pr["instances"]) for pr in man.get("props", [])),
                              "triangles": sum(m["triangles"] for m in man["meshes"]), "nanite": use_nanite}
    log(f"{el}: {len(mis)} material instances, {len(meshes)} meshes, {len(props)} props")
    return mis, meshes, props


def surface_z(mans):
    """road surface height at START_XY: top-most ray hit on an asphalt material of the roads / bridge deck, else top-most road-class hit"""
    best, any_hit = None, None
    for man in mans:
        for pr in man.get("probes", []):
            if abs(pr["xy"][0] - START_XY[0]) > 0.5 or abs(pr["xy"][1] - START_XY[1]) > 0.5:
                continue
            for cn, hits in pr["hits"].items():
                if not (cn.startswith("RD_") or cn.startswith("BR_")):
                    continue
                for h in hits:
                    if "asphalt" in (h["material"] or "").lower() and (best is None or h["z"] > best[0]):
                        best = (h["z"], cn, h["material"])
                    if any_hit is None or h["z"] > any_hit[0]:
                        any_hit = (h["z"], cn, h["material"])
    return best or any_hit


def tick(dt):
    if state["busy"] or state["done"]:
        return
    state["busy"] = True
    try:
        run()
    except Exception as ex:
        import traceback
        log("exception: " + repr(ex) + " | " + traceback.format_exc().replace("\n", " | "))
        finish(False)
    finally:
        state["busy"] = False


def run():
    t0 = time.time()
    mans = [json.load(open(os.path.join(s, "manifest.json"), encoding="utf-8")) for s in SRCS]
    done = []
    for src, man in zip(SRCS, mans):
        el = element_name(man)
        mis, meshes, props = import_element(src, man, el)
        done.append((el, man, meshes, props))
    # ---- level
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(LEVEL):
        if not les.load_level(LEVEL):
            raise RuntimeError("could not open " + LEVEL)
    else:
        raise RuntimeError(LEVEL + " does not exist: run import_napier_landmarks.ps1 first")
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    zero = unreal.Rotator(roll=0.0, pitch=0.0, yaw=0.0)
    expect = {}
    for el, man, meshes, props in done:
        tag = "NM_" + el.upper()
        gone = 0
        for a in all_actors():
            if tagged(a, tag):
                sub.destroy_actor(a)
                gone += 1
        n = 0
        for m in man["meshes"]:
            a = spawn(meshes[m["name"]], ue_loc(m["location_m"]), zero, m["name"], tag, el)
            c = a.static_mesh_component
            c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
            if m.get("collision", "complex") == "none":
                c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            n += 1
        n_inst = 0
        for pr in man.get("props", []):                             # ONE actor per prop, all instances in one instanced component
            a = spawn(unreal.Actor, unreal.Vector(0, 0, 0), zero, pr["name"] + "_Instances", tag, el)
            cls = unreal.InstancedStaticMeshComponent if report["elements"][el]["nanite"] else unreal.HierarchicalInstancedStaticMeshComponent
            # UE 5.8 Python has no Actor.add_component_by_class: add the component through the subobject system
            sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
            root = sds.k2_gather_subobject_data_for_instance(a)[0]
            h, why = sds.add_new_subobject(unreal.AddNewSubobjectParams(parent_handle=root, new_class=cls, blueprint_context=None))
            c = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h))
            if c is None:
                raise RuntimeError(f"{pr['name']}: could not add {cls.__name__}: {why}")
            c.set_static_mesh(props[pr["name"]])
            c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
            if pr.get("collision", "none") == "none":
                c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            if FOLIAGE.search(pr["name"]):
                wind_component(c, foliage_height_m(props[pr["name"]], pr))
            tf = []
            for ins in pr["instances"]:
                roll, pitch, yaw = nm_rot.to_ue(ins["rotation_deg"])
                tf.append(unreal.Transform(ue_loc(ins["location_m"]), unreal.Rotator(roll=roll, pitch=pitch, yaw=yaw), unreal.Vector(*ins["scale"])))
            for k in range(0, len(tf), 5000):
                c.add_instances(tf[k:k + 5000], False, False)
            got = c.get_instance_count()
            if got != len(tf):
                warn(f"{pr['name']}: {got} instances placed, manifest has {len(tf)}")
            n_inst += got
            n += 1
        for lt in man.get("lights", []):                            # manifest SPOT lights -> cheap unshadowed movable SpotLights (ProjectATimeOfDay switches NM_* lights by night)
            if any(lt["rotation_deg"]):                             # Blender spot at zero rotation points -Z = UE pitch -90; all 368 are zero
                warn(lt["name"] + ": rotated light, rotation ignored")
            a = spawn(unreal.SpotLight, ue_loc(lt["location_m"]), unreal.Rotator(roll=0.0, pitch=-90.0, yaw=0.0), lt["name"], tag, el)
            c = a.get_component_by_class(unreal.SpotLightComponent)
            c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
            # candelas, not lumens: Unreal spreads spot 'lumens' over a full sphere, 6000 lm gave ~6 lux on the road (lamps looked off)
            c.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
            c.set_editor_property("intensity", LAMP_CD * lt["energy_w"] / 2500.0)
            c.set_editor_property("light_color", unreal.Color(*(int(round(255 * v)) for v in lt["color"]), 255))
            c.set_editor_property("outer_cone_angle", (lt.get("spot_deg") or 120.0) / 2)
            c.set_editor_property("attenuation_radius", 2500.0)
            c.set_editor_property("cast_shadows", False)
            n += 1
        report["counts"][tag + "_instances"] = n_inst
        expect[tag] = n
        report["counts"][tag + "_actors"] = n
        log(f"{el}: removed {gone} old, placed {n} actors (tag {tag}), {n_inst} prop instances")
    # ---- flat ground slab out once real terrain is in
    terrain = sum(1 for a in all_actors() if tagged(a, "NM_TERRAIN"))
    if terrain:
        gone = [a for a in all_actors() if a.get_actor_label() == "NM_Ground" and tagged(a, "NM_ENV")]
        for a in gone:
            sub.destroy_actor(a)
        log(f"removed {len(gone)} NM_Ground slab(s)")
        report["counts"]["ground_removed"] = len(gone)
    # ---- PlayerStart on the road at the Napier bridge
    br = os.path.join(os.path.dirname(SRCS[0]), "02_napier_bridge", "manifest.json")   # the start is on the bridge deck: its probe is in the 02 export
    sz = surface_z(mans + ([json.load(open(br, encoding="utf-8"))] if os.path.isfile(br) and all(m["element"] != "02_napier_bridge" for m in mans) else []))
    ps_ok = False
    if sz is None:
        warn("no road surface probe at the Napier bridge; PlayerStart left where it was")
    else:
        for a in all_actors():
            if a.get_class().get_name() == "PlayerStart" and (tagged(a, "NM_ENV") or tagged(a, "NM_PLAYERSTART")):
                sub.destroy_actor(a)
        z = sz[0] + 1.0
        a = spawn(unreal.PlayerStart, ue_loc((START_XY[0], START_XY[1], z)), unreal.Rotator(roll=0.0, pitch=0.0, yaw=START_YAW),
                  "NM_PlayerStart", "NM_PLAYERSTART", "Environment")
        loc = a.get_actor_location()
        report["player_start"] = {"ue_cm": [loc.x, loc.y, loc.z], "yaw": START_YAW, "road_surface_z_m": sz[0], "from": sz[1], "material": sz[2]}
        log(f"PlayerStart UE ({loc.x:.0f}, {loc.y:.0f}, {loc.z:.1f}) yaw {START_YAW}; road surface z {sz[0]} m ({sz[1]}, {sz[2]}) + 1 m")
        ps_ok = abs(loc.z - (sz[0] + 1.0) * 100.0) < 1.0
        try:                                                # independent check with a complex line trace against the placed meshes
            world = unreal.EditorLevelLibrary.get_editor_world()
            res = unreal.SystemLibrary.line_trace_single(
                world, unreal.Vector(loc.x, loc.y, loc.z + 2000.0), unreal.Vector(loc.x, loc.y, loc.z - 2000.0),
                unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
            report["player_start"]["ue_trace"] = repr(res)[:400]
            log("UE line trace under PlayerStart: " + repr(res)[:300])
        except Exception as ex:
            warn("UE line trace not available: " + repr(ex))
    # ---- save and verify
    ok = les.save_current_level()
    ok = unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True) and ok
    counts_ok = all(sum(1 for a in all_actors() if tagged(a, t)) == n for t, n in expect.items())
    lm = sum(1 for a in all_actors() if tagged(a, "NM_LM"))
    report["counts"]["lm_actors_in_level"] = lm
    report["seconds"] = round(time.time() - t0, 1)
    log(f"saved={ok} actor counts match={counts_ok} NM_LM actors={lm} playerstart_ok={ps_ok} in {report['seconds']} s")
    finish(ok and counts_ok and (ps_ok or sz is None))


if not os.environ.get("PROJECTA_NM_LIB"):
    handle = unreal.register_slate_post_tick_callback(tick)
