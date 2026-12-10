"""Step 3 road decal pass: spawn the DBuffer decals planned in Art/NapierMarina/data/road_decals.json (scripts/road_decals_plan.py) into
/Game/NapierMarina/L_NapierMarina. Idempotent: actors tagged NM_ROADDECALS are deleted and re-placed.
One master M_NM_RoadDecal (deferred decal, translucent: base colour, normal, roughness, opacity = BC alpha * Opacity) and one instance per decal
type, textures from Art/NapierMarina/textures/cc0/_decals (1k). Run through nm_surfaces.ps1."""
import json
import os
import sys

import unreal

os.environ["PROJECTA_NM_LIB"] = "1"
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
except NameError:
    sys.path.insert(0, os.path.join(unreal.Paths.project_dir(), "Scripts"))
import import_napier_slice as imp

TAG = "NM_ROADDECALS"
DEST = imp.SHARED + "/Decals"
SRC = os.path.join(imp.CC0_DIR, "_decals")
# tint (linear multiplier on the texture colour), opacity, sort order (later draws on top)
LOOK = {"Patch": (0.3, 0.95, 0), "TyreWear": (1.0, 0.45, 1), "Crack": (1.0, 0.9, 2), "OilStain": (1.0, 0.75, 3)}


def decal_master():
    path = imp.SHARED + "/Materials/M_NM_RoadDecal"
    if imp.EAL.does_asset_exist(path):
        return imp.EAL.load_asset(path)
    m = imp.AT.create_asset("M_NM_RoadDecal", imp.SHARED + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    dflt = {"BC": imp.EAL.load_asset("/Engine/EngineResources/DefaultTexture"), "N": imp.EAL.load_asset("/Engine/EngineMaterials/DefaultNormal"),
            "R": imp.texture(imp.SHARED_SRC, "T_NM_White_R.png", imp.SHARED + "/Textures")}
    bc = imp.tex_param(m, "BC", -600, -300, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, dflt["BC"])
    n = imp.tex_param(m, "N", -600, 0, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, dflt["N"])
    r = imp.tex_param(m, "R", -600, 300, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, dflt["R"])
    tint = imp.node(m, unreal.MaterialExpressionVectorParameter, -300, -450)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(1, 1, 1, 1))
    col = imp.node(m, unreal.MaterialExpressionMultiply, -100, -300)
    imp.MEL.connect_material_expressions(bc, "RGB", col, "A")
    imp.MEL.connect_material_expressions(tint, "", col, "B")
    op = imp.node(m, unreal.MaterialExpressionScalarParameter, -300, 500)
    op.set_editor_property("parameter_name", "Opacity")
    op.set_editor_property("default_value", 1.0)
    a = imp.node(m, unreal.MaterialExpressionMultiply, -100, 450)
    imp.MEL.connect_material_expressions(bc, "A", a, "A")
    imp.MEL.connect_material_expressions(op, "", a, "B")
    imp.MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    imp.MEL.connect_material_property(n, "RGB", unreal.MaterialProperty.MP_NORMAL)
    imp.MEL.connect_material_property(r, "R", unreal.MaterialProperty.MP_ROUGHNESS)
    imp.MEL.connect_material_property(a, "", unreal.MaterialProperty.MP_OPACITY)
    imp.MEL.recompile_material(m)
    imp.EAL.save_loaded_asset(m)
    imp.log("master M_NM_RoadDecal")
    return m


def main():
    plan = json.load(open(os.path.join(imp.ART, "data", "road_decals.json"), encoding="utf-8"))["decals"]
    master = decal_master()
    mis = {}
    for kind, (tint, opacity, _) in LOOK.items():
        mis[kind] = imp.make_mi(DEST, "MI_NM_Decal_" + kind, master, {
            "BC": imp.texture(SRC, f"T_NMD_{kind}_BC.png", DEST), "N": imp.texture(SRC, f"T_NMD_{kind}_N.png", DEST),
            "R": imp.texture(SRC, f"T_NMD_{kind}_R.png", DEST), "Tint": unreal.LinearColor(tint, tint, tint, 1), "Opacity": opacity})
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not les.load_level(imp.LEVEL):
        raise RuntimeError("could not open " + imp.LEVEL)
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    gone = 0
    for a in imp.all_actors():
        if imp.tagged(a, TAG):
            sub.destroy_actor(a)
            gone += 1
    for i, d in enumerate(plan):
        a = imp.spawn(unreal.DecalActor, imp.ue_loc(d["xyz_m"]), unreal.Rotator(roll=0.0, pitch=-90.0, yaw=d["yaw_deg"]),
                      f"NM_Decal_{d['type']}_{i:03d}", TAG, "RoadDecals")
        c = a.decal
        c.set_decal_material(mis[d["type"]])
        # extents (half sizes): X = projection depth, Y = width, Z = length (local Z runs along yaw after pitch -90)
        c.set_editor_property("decal_size", unreal.Vector(d["depth_m"] * 100.0, d["width_m"] * 50.0, d["length_m"] * 50.0))
        c.set_editor_property("sort_order", LOOK[d["type"]][2])
    ok = les.save_current_level() and unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    n = sum(1 for a in imp.all_actors() if imp.tagged(a, TAG))
    unreal.log(f"[ProjectANM] road decals: removed {gone}, placed {n} of {len(plan)} (tag {TAG}), saved={ok}")


def tick(dt):                                       # as import_napier_slice.py: run from the first editor tick, then quit
    unreal.unregister_slate_post_tick_callback(handle)
    try:
        main()
    except Exception as ex:
        import traceback
        unreal.log_error("[ProjectANM] road decals failed: " + repr(ex) + " | " + traceback.format_exc().replace("\n", " | "))
    unreal.SystemLibrary.quit_editor()


handle = unreal.register_slate_post_tick_callback(tick)
