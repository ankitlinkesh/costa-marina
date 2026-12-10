"""Import Project A's drivable car into /Game/Vehicles/Car01 (run through Game/Scripts/setup_car.ps1).

Source: Data/Source/vehicles/car01 (made by Tools/blender_scripts/vehicle/prep_car.py from the Khronos "Car Concept" glTF,
CC BY 4.0, Eric Chadwick / Darmstadt Graphics Group, 2024; logos removed). Steps:
  1. import SK_Car01.fbx as a skeletal mesh and check its orientation from the wheel bones (front must be +X, left -Y);
     if it is turned, re-import with the correcting rotation;
  2. import the four wheel meshes with the same rotation;
  3. replace the paint, glass, mirror and lamp materials with Unreal ones (clear-coat paint, translucent glass, emissive lamps);
  4. build the chassis physics asset (unreal.ProjectAVehicleTools.build_chassis_physics) and save.
Env: PROJECTA_CAR_SRC (folder with the FBX files), PROJECTA_REPORT.
"""
import json
import os
import time

import unreal

SRC = os.environ["PROJECTA_CAR_SRC"]
REPORT = os.environ.get("PROJECTA_REPORT", "")
DEST = "/Game/Vehicles/Car01"
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
report = {"ok": False, "steps": []}
state = {"done": False, "busy": False, "t0": time.time()}


def log(m):
    unreal.log("[ProjectACar] " + m)
    report["steps"].append(m)


def finish(ok):
    state["done"] = True
    report["ok"] = ok
    if REPORT:
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
    unreal.unregister_slate_post_tick_callback(handle)
    unreal.SystemLibrary.quit_editor()


def fbx_ui(skeletal, yaw):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", True)
    ui.set_editor_property("import_as_skeletal", skeletal)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH if skeletal else unreal.FBXImportType.FBXIT_STATIC_MESH)
    ui.set_editor_property("import_materials", True)
    ui.set_editor_property("import_textures", True)
    ui.set_editor_property("import_animations", False)
    ui.set_editor_property("create_physics_asset", False)
    ui.set_editor_property("automated_import_should_detect_type", False)
    data = ui.get_editor_property("skeletal_mesh_import_data" if skeletal else "static_mesh_import_data")
    data.set_editor_property("import_rotation", unreal.Rotator(0.0, 0.0, yaw))      # (roll, pitch, yaw)
    data.set_editor_property("convert_scene", True)
    if not skeletal:
        data.set_editor_property("combine_meshes", True)
        data.set_editor_property("auto_generate_collision", False)
    return ui


def import_fbx(name, skeletal, yaw):
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", os.path.join(SRC, name + ".fbx"))
    t.set_editor_property("destination_path", DEST)
    t.set_editor_property("destination_name", name)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("automated", True)
    t.set_editor_property("save", False)
    t.set_editor_property("options", fbx_ui(skeletal, yaw))
    AT.import_asset_tasks([t])
    return EAL.load_asset(DEST + "/" + name)


def wheel_positions(skm):
    actor = unreal.EditorLevelLibrary.spawn_actor_from_object(skm, unreal.Vector(0, 0, 100000))
    comp = actor.skeletal_mesh_component
    out = {}
    for b in ("wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"):
        p = comp.get_socket_location(b)
        out[b] = (p.x, p.y, p.z - 100000)
    actor.destroy_actor()
    return out


def correcting_yaw(w):
    fl, rl, fr = w["wheel_fl"], w["wheel_rl"], w["wheel_fr"]
    fwd = (fl[0] - rl[0], fl[1] - rl[1])       # rear -> front
    right = (fr[0] - fl[0], fr[1] - fl[1])     # left -> right
    import math
    yaw_now = math.degrees(math.atan2(fwd[1], fwd[0]))
    cross = fwd[0] * right[1] - fwd[1] * right[0]   # > 0: right is clockwise from forward seen from above in Unreal (left-handed), correct
    return -round(yaw_now / 90.0) * 90.0, cross


def material(name, color, rough, metallic=0.0, emissive=0.0, clearcoat=False, glass=False):
    path = DEST + "/" + name
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    m = AT.create_asset(name, DEST, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_skeletal_mesh", True)   # without it the game (not the editor) falls back to the default material

    def const(v, x, y):
        if isinstance(v, (tuple, list)):
            n = MEL.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, x, y)
            n.set_editor_property("constant", unreal.LinearColor(v[0], v[1], v[2], 1.0))
        else:
            n = MEL.create_material_expression(m, unreal.MaterialExpressionConstant, x, y)
            n.set_editor_property("r", v)
        return n
    MEL.connect_material_property(const(color, -400, -300), "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(const(rough, -400, -100), "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(const(metallic, -400, 0), "", unreal.MaterialProperty.MP_METALLIC)
    if emissive > 0:
        MEL.connect_material_property(const(tuple(c * emissive for c in color), -400, 100), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    if clearcoat:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_CLEAR_COAT)
        # clear coat / clear coat roughness are the CustomData0/1 inputs; the Python enum spelling differs between versions
        props = [getattr(unreal.MaterialProperty, n) for n in dir(unreal.MaterialProperty) if "CUSTOM" in n.upper() and "DATA" in n.upper()]
        props.sort(key=lambda p: str(p))
        if len(props) >= 2:
            MEL.connect_material_property(const(1.0, -400, 200), "", props[0])
            MEL.connect_material_property(const(0.03, -400, 300), "", props[1])
        else:
            log("clear coat inputs not found in unreal.MaterialProperty: " + ", ".join(n for n in dir(unreal.MaterialProperty) if n.startswith("MP_")))
    if glass:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
        # one-sided: from the cockpit the lit inner face caught every street lamp's specular and turned dusk into a white haze
        m.set_editor_property("two_sided", False)
        MEL.connect_material_property(const(0.42, -400, 400), "", unreal.MaterialProperty.MP_OPACITY)
        MEL.connect_material_property(const(0.12, -400, 500), "", unreal.MaterialProperty.MP_SPECULAR)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    return m


def run():
    if unreal.EditorLevelLibrary.get_editor_world() is None:
        return False
    # 1. body, orientation
    skm = import_fbx("SK_Car01", True, 0.0)
    if skm is None:
        log("skeletal import failed")
        finish(False)
        return True
    w = wheel_positions(skm)
    log("wheel bones as imported: " + json.dumps({k: [round(c) for c in v] for k, v in w.items()}))
    yaw, cross = correcting_yaw(w)
    if cross <= 0:
        log("the car is mirrored (left/right swapped); fix the export axes in prep_car.py")
        finish(False)
        return True
    if yaw != 0.0:
        log(f"re-importing with yaw {yaw} so the car faces +X")
        skm = import_fbx("SK_Car01", True, yaw)
        w = wheel_positions(skm)
        log("wheel bones after correction: " + json.dumps({k: [round(c) for c in v] for k, v in w.items()}))
        if abs(correcting_yaw(w)[0]) > 1:
            log("orientation still wrong")
            finish(False)
            return True
    b = skm.get_bounds().box_extent
    log(f"body size {b.x * 2:.0f} x {b.y * 2:.0f} x {b.z * 2:.0f} cm")
    report["wheels_cm"] = w
    # 2. wheels
    for k in ("FL", "FR", "RL", "RR"):
        sm = import_fbx("SM_Car01_Wheel_" + k, False, yaw)
        e = sm.get_bounds().box_extent
        log(f"wheel {k}: {e.x * 2:.0f} x {e.y * 2:.0f} x {e.z * 2:.0f} cm")
    # 3. materials
    lib = {
        "Paint_1": material("M_Car01_Paint", (0.42, 0.012, 0.01), 0.32, metallic=0.55, clearcoat=True),
        "Paint_2": material("M_Car01_PaintDark", (0.018, 0.018, 0.02), 0.38, metallic=0.4, clearcoat=True),
        "Glass": material("M_Car01_Glass", (0.004, 0.005, 0.006), 0.08, glass=True),
        "Mirror": material("M_Car01_Mirror", (0.9, 0.9, 0.9), 0.02, metallic=1.0),
        "Headlight": material("M_Car01_Headlight", (1.0, 0.97, 0.9), 0.1, emissive=6.0),
        "Brakelight": material("M_Car01_Brakelight", (0.8, 0.02, 0.01), 0.2, emissive=3.0),
        "Signallight": material("M_Car01_Signal", (0.9, 0.45, 0.02), 0.2, emissive=1.5),
        "Material_2": material("M_Car01_Trim", (0.025, 0.025, 0.028), 0.45, metallic=0.2),      # gaskets, roof frame, wheel spokes
        "Dashboard": material("M_Car01_Display", (0.02, 0.03, 0.04), 0.15, emissive=0.6),
    }
    mats = skm.get_editor_property("materials")
    names = [str(m.get_editor_property("material_slot_name")) for m in mats]
    log("material slots: " + ", ".join(names))
    # Point every reference to the imported FBX material at ours (consolidate), so the mesh cannot keep the old one.
    replaced = []
    for slot in names:
        for key, mat in lib.items():
            if key.lower() in slot.lower().replace(" ", "_"):
                old_path = DEST + "/" + slot
                old_mat = EAL.load_asset(old_path) if EAL.does_asset_exist(old_path) else None
                if old_mat is not None and old_mat != mat:
                    if EAL.consolidate_assets(mat, [old_mat]):
                        replaced.append(f"{slot}->{mat.get_name()}")
                break
    log("materials replaced: " + ", ".join(replaced))
    check = [f"{m.get_editor_property('material_slot_name')}={m.get_editor_property('material_interface').get_name() if m.get_editor_property('material_interface') else None}"
             for m in skm.get_editor_property("materials")]
    log("slots now: " + ", ".join(check))
    # 4. physics
    pa = unreal.ProjectAVehicleTools.build_chassis_physics(skm, DEST + "/PHYS_Car01", 22.0, 78.0, 0.84)
    if pa is None:
        log("physics asset failed")
        finish(False)
        return True
    ok = EAL.save_directory(DEST, only_if_is_dirty=False, recursive=True)
    log(f"saved {DEST}: {ok}")
    finish(bool(ok))
    return True


def tick(dt):
    if state["done"] or state["busy"]:
        return
    if time.time() - state["t0"] > 900:
        log("timeout")
        finish(False)
        return
    state["busy"] = True
    try:
        run()
    except Exception as ex:
        import traceback
        log("exception: " + repr(ex) + traceback.format_exc().replace("\n", " | "))
        finish(False)
    finally:
        state["busy"] = False


handle = unreal.register_slate_post_tick_callback(tick)
