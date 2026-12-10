"""Import the hand-modelled landmarks (Blender FBX, Data/Source/landmarks) and place them on their real footprints.

Run through Game/Scripts/landmarks.ps1 (after import.ps1, since an import rebuilds the map). Idempotent: previous Landmark_* actors are
removed first. These are DESIGNED models standing on real footprints; each actor carries the tag ProjectA.DesignedModel.

Env: PROJECTA_LANDMARKS (landmark_models.json), PROJECTA_MODELS (folder with the FBX files), PROJECTA_TEX (Poly Haven folder), PROJECTA_REPORT
"""
import json
import os
import time

import unreal

PLACEMENTS = os.environ["PROJECTA_LANDMARKS"]
MODELS = os.environ["PROJECTA_MODELS"]
TEX = os.environ["PROJECTA_TEX"]
REPORT = os.environ.get("PROJECTA_REPORT", "")
GAME_DIR = "/Game/Landmarks"
state = {"stage": "start", "t0": time.time()}
report = {"ok": False, "steps": []}
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary


def log(m):
    unreal.log("[ProjectALandmarks] " + m)
    report["steps"].append(m)


def finish(ok):
    state["done"] = True
    report["ok"] = ok
    if REPORT:
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
    unreal.unregister_slate_post_tick_callback(handle)
    unreal.SystemLibrary.quit_editor()


def import_file(path, dest, name, factory_opts=None):
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", path)
    t.set_editor_property("destination_path", dest)
    t.set_editor_property("destination_name", name)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("automated", True)
    t.set_editor_property("save", True)
    if factory_opts is not None:
        t.set_editor_property("options", factory_opts)
    AT.import_asset_tasks([t])
    return unreal.EditorAssetLibrary.load_asset(dest + "/" + name)


def import_texture(slug, kind, normal=False):
    tex = import_file(os.path.join(TEX, slug, f"{slug}_{kind}_2k.jpg"), GAME_DIR, f"T_{slug}_{kind}")
    if normal:
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", True)   # Poly Haven normals are GL; Unreal wants DirectX
    elif kind == "rough":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        tex.set_editor_property("srgb", False)
    unreal.EditorAssetLibrary.save_loaded_asset(tex)
    return tex


def build_material(name, color, rough, detail_tex=True):
    """Material from a constant colour; with detail_tex the Poly Haven rock photo adds luminance detail and a normal map."""
    path = GAME_DIR + "/" + name
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    m = AT.create_asset(name, GAME_DIR, unreal.Material, unreal.MaterialFactoryNew())

    def node(cls, x, y):
        return MEL.create_material_expression(m, cls, x, y)
    base = node(unreal.MaterialExpressionConstant3Vector, -400, -450)
    base.set_editor_property("constant", unreal.LinearColor(color[0], color[1], color[2], 1.0))
    if not detail_tex:
        r = node(unreal.MaterialExpressionConstant, -400, 0)
        r.set_editor_property("r", rough)
        MEL.connect_material_property(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
        MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
        MEL.recompile_material(m)
        unreal.EditorAssetLibrary.save_loaded_asset(m)
        return m
    d = import_texture("rock_boulder_cracked", "diff")
    n = import_texture("rock_boulder_cracked", "nor_gl", normal=True)
    r = import_texture("rock_boulder_cracked", "rough")
    uv = node(unreal.MaterialExpressionTextureCoordinate, -900, 0)
    uv.set_editor_property("u_tiling", 0.5)
    uv.set_editor_property("v_tiling", 0.5)
    td = node(unreal.MaterialExpressionTextureSample, -600, -200)
    td.set_editor_property("texture", d)
    tn = node(unreal.MaterialExpressionTextureSample, -600, 100)
    tn.set_editor_property("texture", n)
    tn.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    tr = node(unreal.MaterialExpressionTextureSample, -600, 400)
    tr.set_editor_property("texture", r)
    tr.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    for t in (td, tn, tr):
        MEL.connect_material_expressions(uv, "", t, "UVs")
    # photo detail = the texture's luminance relative to its own mean (0.34), so the constant sets hue and overall tone
    desat = node(unreal.MaterialExpressionDesaturation, -400, -300)
    MEL.connect_material_expressions(td, "RGB", desat, "")
    gain = node(unreal.MaterialExpressionConstant, -250, -150)
    gain.set_editor_property("r", 1.0 / 0.34)
    detail = node(unreal.MaterialExpressionMultiply, -100, -300)
    MEL.connect_material_expressions(desat, "", detail, "A")
    MEL.connect_material_expressions(gain, "", detail, "B")
    tint = node(unreal.MaterialExpressionMultiply, 80, -300)
    MEL.connect_material_expressions(base, "", tint, "A")
    MEL.connect_material_expressions(detail, "", tint, "B")
    MEL.connect_material_property(tint, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(tn, "RGB", unreal.MaterialProperty.MP_NORMAL)
    MEL.connect_material_property(tr, "R", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.recompile_material(m)
    unreal.EditorAssetLibrary.save_loaded_asset(m)
    return m


def make_materials():
    """Material per slot name used by the models (landmark_models.py)."""
    return {
        "granite": build_material("M_LandmarkGranite", (0.34, 0.29, 0.23), 0.8),
        "whitewash": build_material("M_LandmarkWhitewash", (0.55, 0.53, 0.49), 0.85),
        "dark": build_material("M_LandmarkDark", (0.04, 0.04, 0.045), 0.35, detail_tex=False),
        "ochre": build_material("M_LandmarkOchre", (0.40, 0.14, 0.06), 0.8),
    }


def import_mesh(asset, mats):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", True)
    ui.set_editor_property("import_as_skeletal", False)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.static_mesh_import_data.set_editor_property("vertex_color_import_option", unreal.VertexColorImportOption.IGNORE)
    ui.static_mesh_import_data.set_editor_property("combine_meshes", True)
    ui.static_mesh_import_data.set_editor_property("auto_generate_collision", True)
    ui.static_mesh_import_data.set_editor_property("generate_lightmap_u_vs", False)
    sm = import_file(os.path.join(MODELS, asset + ".fbx"), GAME_DIR, asset, ui)
    for i, m in enumerate(mats):
        sm.set_material(i, m)
    unreal.EditorAssetLibrary.save_loaded_asset(sm)
    b = sm.get_bounds()
    log(f"imported {asset}: extent {b.box_extent.x*2:.0f} x {b.box_extent.y*2:.0f} x {b.box_extent.z*2:.0f} cm, origin offset z {b.origin.z:.0f}")
    return sm


def tick(dt):
    if state.get("busy") or state.get("done"):
        return
    state["busy"] = True
    try:
        _tick()
    except Exception as ex:
        import traceback
        log("exception: " + repr(ex) + traceback.format_exc().replace("\n", " | "))
        finish(False)
    finally:
        state["busy"] = False


def _tick():
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    if world is None:
        return
    if time.time() - state["t0"] > 1200:
        log("timeout")
        finish(False)
        return
    # remove earlier Landmark_* actors (load only the matching actor descriptors, not the whole world).
    # Right after the map opens World Partition may not be ready yet (None): wait for a later tick.
    descs = unreal.WorldPartitionBlueprintLibrary.get_actor_descs()
    if descs is None:
        return
    plan = json.load(open(PLACEMENTS, encoding="utf-8"))["models"]
    library = make_materials()
    old = [d.guid for d in descs if str(d.label).startswith("Landmark_")]
    if old:
        unreal.WorldPartitionBlueprintLibrary.load_actors(old)
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.StaticMeshActor):
        if a.get_actor_label().startswith("Landmark_"):
            a.destroy_actor()
    placed = 0
    for p in plan:
        sm = import_mesh(p["asset"], [library[k] for k in p["materials"]])
        loc = unreal.Vector(p["location_cm"][0], p["location_cm"][1], p["base_z_cm"])
        actor = unreal.EditorLevelLibrary.spawn_actor_from_object(sm, loc, unreal.Rotator(0.0, 0.0, p["yaw_deg"]))   # Python ctor order is (roll, pitch, yaw)
        actor.set_actor_label("Landmark_" + p["id"])
        actor.tags = [unreal.Name("ProjectA.DesignedModel"), unreal.Name("ProjectA.Landmark")]
        actor.static_mesh_component.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        placed += 1
        log(f"placed {p['id']} at {loc.x:.0f},{loc.y:.0f},{loc.z:.0f} yaw {p['yaw_deg']}")
    ok = unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    log(f"saved: {ok}")
    report["placed"] = placed
    finish(bool(ok) and placed == len(plan))


handle = unreal.register_slate_post_tick_callback(tick)
