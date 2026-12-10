"""Napier-Marina element 5: import the Blender landmark export (FBX + baked textures + manifest.json) into /Game/NapierMarina/Landmarks
and place everything in /Game/NapierMarina/L_NapierMarina.

Run through Game/Scripts/import_napier_landmarks.ps1 (editor with -ExecCmds, offscreen, quits when done). Idempotent: assets are replaced
in place, actors tagged NM_LM are deleted and re-placed, environment actors (tag NM_ENV) are only added when absent.

Coordinates (Game/Art/NapierMarina/README.md): slice-local metres, X east, Y north, origin = SW corner E 4030200 N 2805850 (EPSG:7755);
Unreal origin = E 4020000 N 2780000, X east, Y south, centimetres:
    UE X = (10200 + x) * 100      UE Y = -(25850 + y) * 100      UE Z = z * 100      UE yaw = -blender yaw
The FBX import (axis -Y forward, Z up) mirrors Y for meshes, so mesh vertices need no extra handling.
Env: PROJECTA_NM_EXPORT (export/05_landmarks folder), PROJECTA_REPORT (json report path)
"""
import json
import math
import os
import re
import time

import unreal

SRC = os.environ["PROJECTA_NM_EXPORT"]
REPORT = os.environ.get("PROJECTA_REPORT", "")
ROOT = "/Game/NapierMarina"
LEVEL = ROOT + "/L_NapierMarina"
TEX_DIR, MAT_DIR, MESH_DIR, PROP_DIR = (ROOT + "/Landmarks/" + d for d in ("Textures", "Materials", "Meshes", "Props"))
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
X0, Y0 = 10200.0, 25850.0            # slice SW corner in UE metres (X east, Y = -south)
SLICE = (1400.0, 1400.0)
state = {"busy": False, "done": False}
report = {"ok": False, "steps": [], "warnings": [], "counts": {}}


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
    """slice-local metres (x east, y north, z up) -> UE centimetres"""
    return unreal.Vector((X0 + p[0]) * 100.0, -(Y0 + p[1]) * 100.0, p[2] * 100.0)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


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


def texture(rel, dest, prefix=""):
    """rel = path relative to the export folder, ..._BC / _R / _N.png"""
    if rel in TEX:
        return TEX[rel]
    base = os.path.splitext(os.path.basename(rel))[0]
    name = prefix + (base if base.startswith("T_") else "T_" + base)
    tex = import_file(os.path.join(SRC, rel), dest, name)
    if tex is None:
        raise RuntimeError("texture import failed: " + rel)
    if base.endswith("_N"):
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", True)        # Blender bakes OpenGL normals
        tex.set_editor_property("srgb", False)
    elif base.endswith("_R"):
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        tex.set_editor_property("srgb", False)
    else:
        tex.set_editor_property("srgb", True)
    EAL.save_loaded_asset(tex)
    TEX[rel] = tex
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


def master(name, tiled, masked):
    path = MAT_DIR + "/" + name
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    m = AT.create_asset(name, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_nanite", not masked)
    if masked:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("two_sided", True)
    dflt = {"BC": EAL.load_asset("/Engine/EngineResources/DefaultTexture"), "N": EAL.load_asset("/Engine/EngineMaterials/DefaultNormal"),
            "R": EAL.load_asset("/Engine/EngineResources/WhiteSquareTexture")}
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -1000, 0)
    if tiled:                                           # UVs are metres: one texture repeat = TileM
        tm = node(m, unreal.MaterialExpressionScalarParameter, -1000, 150)
        tm.set_editor_property("parameter_name", "TileM")
        tm.set_editor_property("default_value", 4.0)
        dv = node(m, unreal.MaterialExpressionDivide, -800, 50)
        MEL.connect_material_expressions(uv, "", dv, "A")
        MEL.connect_material_expressions(tm, "", dv, "B")
        uv = dv
    bc = tex_param(m, "BC", -500, -300, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, dflt["BC"])
    n = tex_param(m, "N", -500, 0, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, dflt["N"])
    r = tex_param(m, "R", -500, 300, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, dflt["R"])
    for s in (bc, n, r):
        MEL.connect_material_expressions(uv, "", s, "UVs")
    tint = node(m, unreal.MaterialExpressionVectorParameter, -500, -450)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(1, 1, 1, 1))
    col = node(m, unreal.MaterialExpressionMultiply, -250, -350)
    MEL.connect_material_expressions(bc, "RGB", col, "A")
    MEL.connect_material_expressions(tint, "", col, "B")
    MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(n, "RGB", unreal.MaterialProperty.MP_NORMAL)
    MEL.connect_material_property(r, "R", unreal.MaterialProperty.MP_ROUGHNESS)
    mt = node(m, unreal.MaterialExpressionScalarParameter, -500, 500)
    mt.set_editor_property("parameter_name", "Metallic")
    mt.set_editor_property("default_value", 0.0)
    MEL.connect_material_property(mt, "", unreal.MaterialProperty.MP_METALLIC)
    if masked:
        MEL.connect_material_property(bc, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    log("master " + name)
    return m


def make_mi(name, parent, params):
    path = MAT_DIR + "/" + name
    mi = EAL.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset(
        name, MAT_DIR, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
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
def import_mesh(rel, dest, name):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", True)
    ui.set_editor_property("import_as_skeletal", False)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    sd = ui.static_mesh_import_data
    sd.set_editor_property("vertex_color_import_option", unreal.VertexColorImportOption.IGNORE)
    sd.set_editor_property("combine_meshes", True)
    sd.set_editor_property("auto_generate_collision", False)
    sd.set_editor_property("generate_lightmap_u_vs", False)
    sm = import_file(os.path.join(SRC, rel), dest, name, ui)
    if sm is None:
        raise RuntimeError("mesh import failed: " + rel)
    return sm


def assign_slots(sm, slots, mis, what):
    """slots: [{slot, mi}] ; FBX slot names = Blender material names (compared without punctuation), fallback by order"""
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


def complex_as_simple(sm):
    bs = sm.get_editor_property("body_setup")
    if bs is not None:
        bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)


def nanite(sm):
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", True)
    sm.set_editor_property("nanite_settings", ns)


# --------------------------------------------------------------------------------------------------------------- level
def all_actors():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()


def tagged(a, tag):
    return tag in [str(t) for t in a.tags]


def spawn(cls_or_obj, loc, rot, label, tag):
    if isinstance(cls_or_obj, type):
        a = unreal.EditorLevelLibrary.spawn_actor_from_class(cls_or_obj, loc, rot)
    else:
        a = unreal.EditorLevelLibrary.spawn_actor_from_object(cls_or_obj, loc, rot)
    a.set_actor_label(label)
    a.set_editor_property("tags", [unreal.Name(tag)])
    a.set_folder_path("NapierMarina/" + ("Environment" if tag == "NM_ENV" else "Landmarks"))
    return a


def dir_to_rot(d):
    """Blender world direction (x east, y north, z up) -> UE rotator whose forward (X) axis points that way"""
    dx, dy, dz = d[0], -d[1], d[2]
    yaw = math.degrees(math.atan2(dy, dx))
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, dz / math.sqrt(dx * dx + dy * dy + dz * dz)))))
    return unreal.Rotator(roll=0.0, pitch=pitch, yaw=yaw)


def ground_material():
    path = MAT_DIR + "/M_NM_Ground"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    m = AT.create_asset("M_NM_Ground", MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    c = node(m, unreal.MaterialExpressionConstant3Vector, -400, -100)
    c.set_editor_property("constant", unreal.LinearColor(0.11, 0.17, 0.045, 1.0))
    r = node(m, unreal.MaterialExpressionConstant, -400, 100)
    r.set_editor_property("r", 0.95)
    MEL.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    return m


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
    man = json.load(open(os.path.join(SRC, "manifest.json"), encoding="utf-8"))
    # ---- masters, textures, material instances
    dflt = EAL.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    M = {"tiled": master("M_NM_Tiled", True, False), "unique": master("M_NM_Unique", False, False),
         "masked": master("M_NM_Masked", False, True)}
    mis = {}
    for m in man["materials"]:
        parent = M["tiled"] if m["kind"] == "tiled" else M["unique"]
        p = {"BC": texture(m["bc"], TEX_DIR), "R": texture(m["r"], TEX_DIR), "N": texture(m["n"], TEX_DIR), "Metallic": m["metallic"]}
        if m["kind"] == "tiled":
            p["TileM"] = m["tile_m"]
        mis[m["mi"]] = make_mi(m["mi"], parent, p)
    n_tiled = sum(1 for m in man["materials"] if m["kind"] == "tiled")
    log(f"{len(man['materials'])} baked material instances ({n_tiled} tiled)")
    for pr in man["props"]:
        for s in pr["slots"]:
            if s["mi"] in mis:
                continue
            p = {"Metallic": s["metallic"]}
            if s["bc"]:
                p["BC"] = texture(s["bc"], TEX_DIR, "")
            else:
                p["Tint"] = unreal.LinearColor(s["color"][0], s["color"][1], s["color"][2], 1.0)
            if s["r"]:
                p["R"] = texture(s["r"], TEX_DIR)
            if s["n"]:
                p["N"] = texture(s["n"], TEX_DIR)
            mis[s["mi"]] = make_mi(s["mi"], M["masked"] if s["masked"] else M["unique"], p)
    report["counts"]["textures"] = len(TEX)
    report["counts"]["material_instances"] = len(mis)
    # ---- meshes
    meshes = {}
    for m in man["meshes"]:
        sm = import_mesh(m["fbx"], MESH_DIR, m["name"])
        assign_slots(sm, m["slots"], mis, m["name"])
        complex_as_simple(sm)
        if os.environ.get("PROJECTA_NANITE", "1") == "1":   # on by default (8 GB VRAM); the old GPU reset was a -RenderOffscreen run, imports now use -nullrhi
            nanite(sm)
        EAL.save_loaded_asset(sm)
        ext = sm.get_bounds().box_extent
        got = [ext.x * 2 / 100, ext.y * 2 / 100, ext.z * 2 / 100]
        if any(abs(g - w) > 0.05 + 0.02 * w for g, w in zip(got, m["bounds_m"])):
            warn(f"{m['name']}: bounds {got} differ from manifest {m['bounds_m']}")
        meshes[m["name"]] = sm
    props = {}
    for pr in man["props"]:
        sm = import_mesh(pr["fbx"], PROP_DIR, pr["name"])
        assign_slots(sm, pr["slots"], mis, pr["name"])
        EAL.save_loaded_asset(sm)                       # foliage: no Nanite, default collision
        props[pr["name"]] = sm
    report["counts"]["meshes"] = len(meshes)
    report["counts"]["props"] = len(props)
    log(f"imported {len(meshes)} meshes, {len(props)} props")
    # ---- level
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(LEVEL):
        if not les.load_level(LEVEL):
            raise RuntimeError("could not open " + LEVEL)
    elif not les.new_level(LEVEL):
        raise RuntimeError("could not create " + LEVEL)
    gone = 0
    for a in all_actors():
        if tagged(a, "NM_LM"):
            a.destroy_actor()
            gone += 1
    log(f"removed {gone} previous NM_LM actors")
    # ---- landmark actors
    n_mesh = n_prop = 0
    for m in man["meshes"]:
        a = spawn(meshes[m["name"]], ue_loc(m["location_m"]), unreal.Rotator(roll=0.0, pitch=0.0, yaw=0.0), "LM_" + m["name"][3:], "NM_LM")
        a.static_mesh_component.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        n_mesh += 1
    for pr in man["props"]:
        for i, ins in enumerate(pr["instances"]):
            rx, ry, rz = ins["rotation_deg"]
            if abs(rx) > 0.5 or abs(ry) > 0.5:
                warn(f"{pr['name']} instance {ins['name']}: tilt {rx:.1f},{ry:.1f} deg ignored (yaw only)")
            a = spawn(props[pr["name"]], ue_loc(ins["location_m"]), unreal.Rotator(roll=0.0, pitch=0.0, yaw=-rz), "LM_" + ins["name"], "NM_LM")
            a.set_actor_scale3d(unreal.Vector(*ins["scale"]))
            a.static_mesh_component.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
            n_prop += 1
    report["counts"]["mesh_actors"] = n_mesh
    report["counts"]["prop_actors"] = n_prop
    log(f"placed {n_mesh} mesh actors, {n_prop} prop actors")
    # ---- environment (only what is missing)
    env_have = {a.get_class().get_name() for a in all_actors() if tagged(a, "NM_ENV")}
    for a in all_actors():                       # ground + PlayerStart are always rebuilt so placement fixes apply on rerun
        if tagged(a, "NM_ENV") and a.get_class().get_name() in ("StaticMeshActor", "PlayerStart"):
            unreal.get_editor_subsystem(unreal.EditorActorSubsystem).destroy_actor(a)
    env_have -= {"StaticMeshActor", "PlayerStart"}
    gz = man["ground_z_m"] or {"min": 0.0, "max": 0.0}
    cx, cy = X0 + SLICE[0] / 2, -(Y0 + SLICE[1] / 2)
    added = []

    def env(cls, loc, rot, label):
        if cls.__name__ in env_have:
            return None
        added.append(label)
        return spawn(cls, loc, rot, label, "NM_ENV")
    zero = unreal.Rotator(roll=0.0, pitch=0.0, yaw=0.0)
    c = (cx * 100, cy * 100)
    s = man.get("sun")
    sun = env(unreal.DirectionalLight, unreal.Vector(c[0], c[1], (gz["max"] + 200) * 100),
              dir_to_rot(s["direction_blender"]) if s else unreal.Rotator(roll=0.0, pitch=-50.0, yaw=30.0), "NM_Sun")
    if sun:
        lc = sun.light_component
        lc.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
        lc.set_editor_property("atmosphere_sun_light", True)
        lc.set_editor_property("intensity", 10.0)
    env(unreal.SkyAtmosphere, unreal.Vector(c[0], c[1], 0), zero, "NM_SkyAtmosphere")
    sky = env(unreal.SkyLight, unreal.Vector(c[0], c[1], 20000), zero, "NM_SkyLight")
    if sky:
        sky.light_component.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
        sky.light_component.set_editor_property("real_time_capture", True)
    env(unreal.ExponentialHeightFog, unreal.Vector(c[0], c[1], gz["min"] * 100), zero, "NM_Fog")
    cloud = env(unreal.VolumetricCloud, unreal.Vector(c[0], c[1], 0), zero, "NM_Clouds")
    if cloud:
        cm = EAL.load_asset("/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst")
        if cm is not None:
            cloud.get_component_by_class(unreal.VolumetricCloudComponent).set_editor_property("material", cm)
        else:
            warn("default volumetric cloud material not found")
    cube = EAL.load_asset("/Engine/BasicShapes/Cube")
    slice_in = any(tagged(a, "NM_TERRAIN") for a in all_actors())      # import_napier_slice.py placed real terrain + a road PlayerStart
    if "StaticMeshActor" not in env_have and not slice_in:
        added.append("NM_Ground")
        top = (gz["min"] - 0.05) * 100.0                                 # 100 cm thick slab, top just under the lowest lawn (small kerb step)
        g = spawn(cube, unreal.Vector(c[0], c[1], top - 50.0), zero, "NM_Ground", "NM_ENV")
        g.set_actor_scale3d(unreal.Vector(SLICE[0] * 1.1, SLICE[1] * 1.1, 1.0))      # cube is 100 cm: scale = metres
        g.static_mesh_component.set_material(0, ground_material())
        g.static_mesh_component.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
    # PlayerStart + cameras near each landmark
    centres = {}
    for m in man["meshes"]:
        k = m["source"].split("_")[1] if m["source"].startswith("LM_") else None
        if k:
            centres.setdefault(k, []).append(m["location_m"])
    wm = centres.get("WM") or next(iter(centres.values()))
    px = sum(p[0] for p in wm) / len(wm)
    py = sum(p[1] for p in wm) / len(wm)
    if "PlayerStart" not in env_have and not any(a.get_class().get_name() == "PlayerStart" for a in all_actors()):
        added.append("NM_PlayerStart")
        sx, sy = 500.0, 298.0                                      # open ground ~75 m east of the Senate House (the War Memorial island is fenced in)
        spawn(unreal.PlayerStart, ue_loc((sx, sy, gz["min"] - 0.05 + 1.0)), unreal.Rotator(roll=0.0, pitch=0.0, yaw=-90.0),
              "NM_PlayerStart", "NM_ENV")                        # facing north (UE -Y)
    if "CameraActor" not in env_have:
        for cam in man["cameras"]:
            a = spawn(unreal.CameraActor, ue_loc(cam["location_m"]), dir_to_rot(cam["forward"]), "NM_" + cam["name"], "NM_ENV")
            a.camera_component.set_editor_property("field_of_view", math.degrees(2 * math.atan(cam["sensor_mm"] / (2 * cam["lens_mm"]))))
            added.append(cam["name"])
    log("environment added: " + ", ".join(added) if added else "environment already present")
    report["counts"]["env_added"] = len(added)
    # ---- save and verify
    ok = les.save_current_level()
    ok = unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True) and ok
    lm_actors = sum(1 for a in all_actors() if tagged(a, "NM_LM"))
    expect = n_mesh + n_prop
    assets_ok = all(EAL.does_asset_exist(f"{MESH_DIR}/{m['name']}") for m in man["meshes"]) and \
        all(EAL.does_asset_exist(f"{PROP_DIR}/{p['name']}") for p in man["props"]) and \
        all(EAL.does_asset_exist(f"{MAT_DIR}/{k}") for k in mis)
    report["counts"]["lm_actors_in_level"] = lm_actors
    report["seconds"] = round(time.time() - t0, 1)
    log(f"saved={ok} NM_LM actors={lm_actors}/{expect} assets_ok={assets_ok} in {report['seconds']} s")
    finish(ok and lm_actors == expect and assets_ok)


handle = unreal.register_slate_post_tick_callback(tick)

