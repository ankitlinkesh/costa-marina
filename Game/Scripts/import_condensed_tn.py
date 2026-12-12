"""Condensed Tamil Nadu (12 x 12 km, stage 1): import the FBX tiles of Art/CondensedTN/scripts/tn_export.py into /Game/CondensedTN and
place them in their own level, /Game/CondensedTN/L_CondensedTN.  Run through import_condensed_tn.ps1 (no GPU; the editor must be closed).
Re-running replaces the meshes and rebuilds the level; no other map is touched.  Unreal X = x * 100, Y = -y * 100, Z = z * 100.
Env: PROJECTA_TN_FBX (folder with the FBX files and pieces.json), PROJECTA_REPORT.
"""
import json
import os
import traceback

import unreal

SRC, REPORT = os.environ["PROJECTA_TN_FBX"], os.environ["PROJECTA_REPORT"]
ROOT = "/Game/CondensedTN"
LEVEL = ROOT + "/L_CondensedTN"
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
MP = unreal.MaterialProperty
report = {"ok": False, "steps": []}
state = {"started": False}


def log(m):
    unreal.log("[ProjectATN] " + m)
    report["steps"].append(m)


def material(name, build, two_sided=False):
    path = f"{ROOT}/Materials/{name}"
    if EAL.does_asset_exist(path):
        m = EAL.load_asset(path)
        MEL.delete_all_material_expressions(m)
    else:
        m = AT.create_asset(name, ROOT + "/Materials", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("two_sided", two_sided)

    def node(cls, **props):
        n = MEL.create_material_expression(m, cls, -400, 0)
        for k, v in props.items():
            n.set_editor_property(k, v)
        return n

    def link(a, b, pin):
        if not MEL.connect_material_expressions(a, "", b, pin):
            raise RuntimeError(f"{name}: cannot connect {pin}")
    build(node, link)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    return m


def colour(rough, grain):
    """vertex colour squared (see tn_export.py) x soft world-space noise"""
    def build(node, link):
        vc = node(unreal.MaterialExpressionVertexColor)
        sq, out = node(unreal.MaterialExpressionMultiply), node(unreal.MaterialExpressionMultiply)
        link(vc, sq, "A"); link(vc, sq, "B"); link(sq, out, "A")
        nz = node(unreal.MaterialExpressionNoise, scale=0.004, levels=4, output_min=1 - grain, output_max=1 + grain, quality=1)
        link(nz, out, "B")
        MEL.connect_material_property(out, "", MP.MP_BASE_COLOR)
        MEL.connect_material_property(node(unreal.MaterialExpressionConstant, r=rough), "", MP.MP_ROUGHNESS)
    return build


def water(node, link):
    MEL.connect_material_property(node(unreal.MaterialExpressionConstant3Vector, constant=unreal.LinearColor(.012, .075, .085, 1)), "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(node(unreal.MaterialExpressionConstant, r=.08), "", MP.MP_ROUGHNESS)


def import_mesh(name):
    ui = unreal.FbxImportUI()
    for k, v in dict(import_mesh=True, import_as_skeletal=False, import_materials=False, import_textures=False).items():
        ui.set_editor_property(k, v)
    for k, v in dict(vertex_color_import_option=unreal.VertexColorImportOption.REPLACE, combine_meshes=True, auto_generate_collision=False,
                     generate_lightmap_u_vs=False, normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS).items():
        ui.static_mesh_import_data.set_editor_property(k, v)
    t = unreal.AssetImportTask()
    for k, v in dict(filename=os.path.join(SRC, name + ".fbx"), destination_path=ROOT + "/Meshes", destination_name=name, replace_existing=True,
                     automated=True, save=False, options=ui).items():
        t.set_editor_property(k, v)
    AT.import_asset_tasks([t])
    sm = EAL.load_asset(f"{ROOT}/Meshes/{name}")
    if sm is None:
        raise RuntimeError("mesh import failed: " + name)
    return sm


def run():
    info = json.load(open(os.path.join(SRC, "pieces.json"), encoding="utf-8"))
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(LEVEL):                          # a level asset cannot be deleted from inside the editor: empty it
        if not les.load_level(LEVEL):
            raise RuntimeError("could not open " + LEVEL)
        world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
            if not isinstance(a, unreal.WorldSettings) and a.get_class().get_name() not in ("Brush", "DefaultPhysicsVolume"):
                a.destroy_actor()
    elif not les.new_level(LEVEL):
        raise RuntimeError("could not create " + LEVEL)
    ground, road, wet = material("M_TN_Ground", colour(.95, .3)), material("M_TN_Road", colour(.75, .12), True), material("M_TN_Water", water, True)
    mats = {"Terrain": ground, "Water": wet}
    tris = 0
    spawn_mesh, spawn = unreal.EditorLevelLibrary.spawn_actor_from_object, unreal.EditorLevelLibrary.spawn_actor_from_class
    for p in info["pieces"]:
        sm = import_mesh(p["name"])
        sm.set_material(0, mats.get(p["kind"], road))
        ns = sm.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", True)
        ns.set_editor_property("fallback_target", unreal.NaniteFallbackTarget.PERCENT_TRIANGLES)
        ns.set_editor_property("fallback_percent_triangles", 1.0)   # wheels collide with the fallback mesh: it must match the visible one
        sm.set_editor_property("nanite_settings", ns)
        sm.get_editor_property("body_setup").set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
        EAL.save_loaded_asset(sm)
        b = sm.get_bounds()
        if p["kind"] == "Terrain" and abs(b.box_extent.x - 50000) > 100:
            raise RuntimeError(f"{p['name']}: wrong scale, half width {b.box_extent.x} cm")
        c = p["centre"]
        a = spawn_mesh(sm, unreal.Vector(c[0] * 100, -c[1] * 100, c[2] * 100))
        a.set_actor_label(p["name"])
        a.set_folder_path("CondensedTN/" + p["kind"])
        if p["kind"] in ("Marks", "Water"):
            a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        if p["kind"] in ("Marks", "Barrier"):
            a.static_mesh_component.set_editor_property("visible_in_ray_tracing", False)
        tris += p["tris"]
    plane = EAL.load_asset("/Engine/BasicShapes/Plane")
    for label, x0, x1, y0, y1 in (("Sea_E", 7000, 80000, -60000, 70000), ("Sea_S", -60000, 7000, -60000, 0)):
        a = spawn_mesh(plane, unreal.Vector((x0 + x1) * 50, -(y0 + y1) * 50, 0))
        a.set_actor_scale3d(unreal.Vector(x1 - x0, y1 - y0, 1))
        a.set_actor_label(label)
        a.static_mesh_component.set_material(0, wet)
        a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        a.static_mesh_component.set_editor_property("cast_shadow", False)
    sun = spawn(unreal.DirectionalLight, unreal.Vector(0, 0, 50000), unreal.Rotator(0.0, -35.0, 60.0))
    sun.light_component.set_editor_property("atmosphere_sun_light", True)
    sun.light_component.set_editor_property("intensity", 10.0)
    spawn(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0))
    sky = spawn(unreal.SkyLight, unreal.Vector(0, 0, 20000))
    sky.light_component.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
    sky.light_component.set_editor_property("real_time_capture", True)
    spawn(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0))
    s = info["spawn"]
    spawn(unreal.PlayerStart, unreal.Vector(s["x"] * 100, -s["y"] * 100, s["z"] * 100 + 150), unreal.Rotator(0.0, 0.0, -s["heading_deg"]))
    ok = les.save_current_level() and unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    log(f"placed {len(info['pieces'])} pieces, {tris} triangles; saved: {ok}")
    report["ok"] = bool(ok)


def tick(_):
    if state["started"]:
        return
    state["started"] = True
    try:
        run()
    except Exception:
        log("failed: " + traceback.format_exc().replace("\n", " | "))
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    unreal.unregister_slate_post_tick_callback(handle)
    unreal.SystemLibrary.quit_editor()


handle = unreal.register_slate_post_tick_callback(tick)
