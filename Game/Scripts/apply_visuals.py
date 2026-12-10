"""Apply the current shader code and post-process grade to an already imported world, without a re-import.

  * M_Road, M_Building and M_Foliage: the Custom node feeding Base Color gets Helpers + body, read from ProjectAMaterialCode.h (the same
    strings the importer uses), then the material is recompiled and saved.
  * The level's unbound PostProcess actor gets the grade, local exposure and Lumen quality the importer now sets
    (CreateEnvironment in ProjectAImportWorldCommandlet.cpp).
Env: PROJECTA_MATCODE (path to ProjectAMaterialCode.h), PROJECTA_REPORT. Run through apply_visuals.ps1.
"""
import json
import os
import re
import time

import unreal

HEADER = os.environ["PROJECTA_MATCODE"]
REPORT = os.environ.get("PROJECTA_REPORT", "")
MEL = unreal.MaterialEditingLibrary
state = {"t0": time.time(), "busy": False, "done": False}
report = {"ok": False, "steps": []}


def log(m):
    unreal.log("[ProjectAVisuals] " + m)
    report["steps"].append(m)


def finish(ok):
    state["done"] = True
    report["ok"] = ok
    if REPORT:
        json.dump(report, open(REPORT, "w"), indent=1)
    unreal.unregister_slate_post_tick_callback(handle)
    unreal.SystemLibrary.quit_editor()


def shader_strings():
    text = open(HEADER, encoding="utf-8-sig").read()
    return {m.group(1): m.group(2) for m in re.finditer(r'static const TCHAR\* (\w+) = TEXT\(R"HLSL\((.*?)\)HLSL"\);', text, re.S)}


def patch_material(path, code):
    m = unreal.EditorAssetLibrary.load_asset(path)
    node = MEL.get_material_property_input_node(m, unreal.MaterialProperty.MP_BASE_COLOR) if m else None
    if not isinstance(node, unreal.MaterialExpressionCustom):
        log(f"{path}: no Custom node on Base Color")
        return False
    node.set_editor_property("code", code)
    MEL.recompile_material(m)
    ok = unreal.EditorAssetLibrary.save_loaded_asset(m)
    log(f"{path}: shader code replaced ({len(code)} chars), saved {ok}")
    return bool(ok)


def grade_post_process(world):
    descs = unreal.WorldPartitionBlueprintLibrary.get_actor_descs() or []
    want = [d.guid for d in descs if str(d.label) == "PostProcess"]
    if want:
        unreal.WorldPartitionBlueprintLibrary.load_actors(want)
    pps = [a for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.PostProcessVolume) if a.get_actor_label() == "PostProcess"]
    if not pps:
        log("no PostProcess actor found")
        return False
    for pp in pps:
        s = pp.get_editor_property("settings")
        for name, value in (("white_temp", 6800.0),
                            ("color_gain_highlights", unreal.Vector4(1.01, 1.0, 0.98, 1.0)),
                            ("color_gain_shadows", unreal.Vector4(0.97, 0.99, 1.03, 1.0)),
                            ("color_contrast_shadows", unreal.Vector4(1.04, 1.04, 1.04, 1.0)),
                            ("local_exposure_highlight_contrast_scale", 0.75),
                            ("local_exposure_shadow_contrast_scale", 0.8),
                            ("lumen_final_gather_quality", 1.5),
                            ("lumen_reflection_quality", 1.5),
                            ("lumen_scene_lighting_quality", 1.5)):
            s.set_editor_property("override_" + name, True)
            s.set_editor_property(name, value)
        pp.set_editor_property("settings", s)
        pp.modify()
    log(f"graded {len(pps)} post-process volume(s)")
    return True


def tick(dt):
    if state["busy"] or state["done"]:
        return
    state["busy"] = True
    try:
        world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        if world is None or unreal.WorldPartitionBlueprintLibrary.get_actor_descs() is None:
            if time.time() - state["t0"] > 1800:
                log("timeout waiting for the world")
                finish(False)
            return
        code = shader_strings()
        ok = all(k in code for k in ("Helpers", "Road", "Building"))
        if not ok:
            log(f"shader strings missing; found {sorted(code)}")
            finish(False)
            return
        ok &= patch_material("/Game/Generated/Materials/M_Road", code["Helpers"] + code["Road"])
        ok &= patch_material("/Game/Generated/Materials/M_Building", code["Helpers"] + code["Building"])
        ok &= patch_material("/Game/Generated/Materials/M_Foliage", code["Helpers"] + code["Foliage"])
        ok &= grade_post_process(world)
        saved = unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        log(f"saved: {saved}")
        finish(bool(ok and saved))
    except Exception as ex:
        import traceback
        log("exception: " + repr(ex) + traceback.format_exc().replace("\n", " | "))
        finish(False)
    finally:
        state["busy"] = False


handle = unreal.register_slate_post_tick_callback(tick)
