"""Import the scanned tree species (Tools/blender_scripts/trees/scan_trees.py output) into /Game/Foliage/Scanned (run via setup_foliage.ps1).

Sources: Poly Haven CC0 models (island_tree_01/02/03, jacaranda_tree, pachira_aquatica_01), textures at 1k. Two master materials:
M_ScanBark (colour, normal, AO/roughness) and M_ScanLeaves (alpha-masked, two-sided foliage shading with subsurface colour from the
leaf colour). Each source texture set gets a material instance; slots are matched by the material names Blender exported.
Meshes are Nanite (foliage shape preservation). The world importer uses SM_Scan_<species> instead of the procedural mesh when it exists.
Env: PROJECTA_SCAN_FBX (folder of SM_Scan_*.fbx), PROJECTA_SCAN_TEX (Data/Source/polyhaven_models), PROJECTA_REPORT.
"""
import glob, json, os, time
import unreal

FBX_DIR = os.environ["PROJECTA_SCAN_FBX"]
TEX_ROOT = os.environ["PROJECTA_SCAN_TEX"]
REPORT = os.environ.get("PROJECTA_REPORT", "")
DEST = "/Game/Foliage/Scanned"
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
report = {"ok": False, "steps": []}
state = {"done": False, "busy": False, "t0": time.time()}
textures = {}


def log(m):
    unreal.log("[ProjectAFoliage] " + m)
    report["steps"].append(m)


def finish(ok):
    state["done"] = True
    report["ok"] = ok
    if REPORT:
        json.dump(report, open(REPORT, "w"), indent=1)
    unreal.unregister_slate_post_tick_callback(handle)
    unreal.SystemLibrary.quit_editor()


def import_task(path, name, options=None):
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", path)
    t.set_editor_property("destination_path", DEST + "/Textures" if options is None else DEST)
    t.set_editor_property("destination_name", name)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("automated", True)
    t.set_editor_property("save", False)
    if options is not None:
        t.set_editor_property("options", options)
    AT.import_asset_tasks([t])
    return EAL.load_asset((DEST + "/Textures/" if options is None else DEST + "/") + name)


def texture(path, kind):
    if path in textures:
        return textures[path]
    name = "T_" + os.path.splitext(os.path.basename(path))[0]
    t = import_task(path, name)
    if kind == "normal":
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        t.set_editor_property("flip_green_channel", True)          # Poly Haven nor_gl -> DirectX
        t.set_editor_property("srgb", False)
    elif kind in ("arm", "alpha"):
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        t.set_editor_property("srgb", False)
    textures[path] = t
    return t


def master(name, leaves):
    path = DEST + "/" + name
    if EAL.does_asset_exist(path):
        m = EAL.load_asset(path)
        MEL.delete_all_material_expressions(m)      # rebuilt in place: instances and meshes keep pointing at it
    else:
        m = AT.create_asset(name, DEST, unreal.Material, unreal.MaterialFactoryNew())
    for flag in ("used_with_instanced_static_meshes", "used_with_nanite"):
        try:
            m.set_editor_property(flag, True)
        except Exception as ex:
            log(f"{name}: no {flag} ({ex})")

    def param(pname, sampler, x, y, default):
        n = MEL.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
        n.set_editor_property("parameter_name", pname)
        n.set_editor_property("texture", default)
        n.set_editor_property("sampler_type", sampler)
        return n
    color_tex = next(t for p, t in textures.items() if "_diff_" in os.path.basename(p))
    diff = param("Diff", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, -700, -300, color_tex)
    nor = param("Nor", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, -700, 0, NORMAL_DEFAULT)
    arm = param("ARM", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -700, 300, MASK_DEFAULT)
    MEL.connect_material_property(diff, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(nor, "RGB", unreal.MaterialProperty.MP_NORMAL)
    MEL.connect_material_property(arm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    MEL.connect_material_property(arm, "G", unreal.MaterialProperty.MP_ROUGHNESS)
    if leaves:
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("two_sided", True)
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
        m.set_editor_property("opacity_mask_clip_value", 0.45)
        alpha = param("Alpha", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, -700, 600, MASK_DEFAULT)
        MEL.connect_material_property(alpha, "R", unreal.MaterialProperty.MP_OPACITY_MASK)
        # blossom: a share of the leaves (by 40 cm world cells, so whole clusters) take the blossom colour, keeping the photo's light and shade
        wp = MEL.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -900, -500)
        bc = MEL.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -900, -650)
        bc.set_editor_property("parameter_name", "Blossom")
        bc.set_editor_property("default_value", unreal.LinearColor(1, 1, 1, 1))
        ba = MEL.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -900, -750)
        ba.set_editor_property("parameter_name", "BlossomAmount")
        ba.set_editor_property("default_value", 0.0)
        cu = MEL.create_material_expression(m, unreal.MaterialExpressionCustom, -400, -500)
        cu.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
        cu.set_editor_property("code", "float3 c = floor(WP / 40.0); float h = frac(sin(dot(c, float3(12.9898, 78.233, 37.719))) * 43758.5453); "
                                       "float l = dot(Col, float3(0.3, 0.59, 0.11)); float3 b = Bl * saturate(0.35 + l * 2.4); float3 g = lerp(l.xxx, Col, 1.25) * Tint; return h < Amt ? b : max(g, 0.0);")
        ins = []
        for nm in ("Col", "WP", "Bl", "Amt", "Tint"):
            ci = unreal.CustomInput()
            ci.set_editor_property("input_name", nm)
            ins.append(ci)
        cu.set_editor_property("inputs", ins)
        MEL.connect_material_expressions(diff, "RGB", cu, "Col")
        MEL.connect_material_expressions(wp, "", cu, "WP")
        MEL.connect_material_expressions(bc, "", cu, "Bl")
        MEL.connect_material_expressions(ba, "", cu, "Amt")
        # the scanned leaves photograph yellow-olive; under the warm sun whole canopies read brown. A fresher green, more saturated.
        tn = MEL.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -900, -850)
        tn.set_editor_property("parameter_name", "LeafTint")
        tn.set_editor_property("default_value", unreal.LinearColor(0.78, 1.0, 0.62, 1))
        MEL.connect_material_expressions(tn, "", cu, "Tint")
        MEL.connect_material_property(cu, "", unreal.MaterialProperty.MP_BASE_COLOR)
        k = MEL.create_material_expression(m, unreal.MaterialExpressionConstant, -450, -100)
        k.set_editor_property("r", 0.55)
        sss = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -300, -150)
        MEL.connect_material_expressions(diff, "RGB", sss, "A")
        MEL.connect_material_expressions(k, "", sss, "B")
        MEL.connect_material_property(sss, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    return m


BLOSSOM = {   # colour (linear), share of leaves in flower; designed, not botanical survey data. Kept low: at distance the blossom
    # blends with the green, and above ~40 % whole canopies read brown instead of red or yellow.
    "flame_tree": ((1.0, 0.10, 0.02), 0.34), "gulmohar": ((1.0, 0.14, 0.02), 0.36), "golden_shower": ((1.0, 0.80, 0.05), 0.32),
    "copperpod": ((1.0, 0.70, 0.04), 0.28), "frangipani": ((1.0, 0.98, 0.92), 0.22),
    "bougainvillea": ((0.85, 0.04, 0.42), 0.45),
}


def find_tex(matname, suffix):
    base = matname.split("__")[0]
    for cand in (base, base.replace("_leaves", "")):
        hits = glob.glob(os.path.join(TEX_ROOT, "*", "textures", f"{cand}_{suffix}_1k.jpg"))
        if hits:
            return hits[0]
    return None


def instance(matname, bark, leaves):
    is_leaf = "leaves" in matname or matname.startswith("fern")
    name = "MI_" + matname
    path = DEST + "/" + name
    if EAL.does_asset_exist(path):
        mi = EAL.load_asset(path)
    else:
        mi = AT.create_asset(name, DEST, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, leaves if is_leaf else bark)
    for pname, suffix, kind in (("Diff", "diff", "color"), ("Nor", "nor_gl", "normal"), ("ARM", "arm", "arm"), ("Alpha", "alpha", "alpha")):
        p = find_tex(matname, suffix)
        if p:
            MEL.set_material_instance_texture_parameter_value(mi, pname, texture(p, kind))
        elif pname != "Alpha" or is_leaf:
            log(f"{matname}: no {suffix} texture")
    sp = matname.split("__")[1] if "__" in matname else ""
    if is_leaf and sp in BLOSSOM:
        col, amt = BLOSSOM[sp]
        MEL.set_material_instance_vector_parameter_value(mi, "Blossom", unreal.LinearColor(col[0], col[1], col[2], 1.0))
        MEL.set_material_instance_scalar_parameter_value(mi, "BlossomAmount", amt)
    EAL.save_loaded_asset(mi)
    return mi


def run():
    if unreal.EditorLevelLibrary.get_editor_world() is None:
        return
    global NORMAL_DEFAULT, MASK_DEFAULT
    NORMAL_DEFAULT = EAL.load_asset("/Engine/EngineMaterials/DefaultNormal")
    # import every texture set first (the masters need a default colour texture)
    for p in sorted(glob.glob(os.path.join(TEX_ROOT, "*", "textures", "*_1k.jpg"))):
        b = os.path.basename(p)
        kind = "normal" if "_nor_gl_" in b else "arm" if "_arm_" in b else "alpha" if "_alpha_" in b else "color" if "_diff_" in b else None
        if kind and "nor_dx" not in b:
            texture(p, kind)
    log(f"{len(textures)} textures imported")
    MASK_DEFAULT = next(t for p, t in textures.items() if "_arm_" in os.path.basename(p))     # a linear mask texture for mask samplers
    bark = master("M_ScanBark", False)
    leaves = master("M_ScanLeaves", True)
    mis = {}
    meshes = 0
    for fbx in sorted(glob.glob(os.path.join(FBX_DIR, "SM_Scan_*.fbx"))):
        name = os.path.splitext(os.path.basename(fbx))[0]
        if EAL.does_asset_exist(DEST + "/" + name) and os.environ.get("PROJECTA_SCAN_REIMPORT") != "1":
            sm = EAL.load_asset(DEST + "/" + name)
            slots = sm.get_editor_property("static_materials")
            for i, s_ in enumerate(slots):
                slot = str(s_.get_editor_property("material_slot_name"))
                if slot not in mis:
                    mis[slot] = instance(slot, bark, leaves)
                sm.set_material(i, mis[slot])
            EAL.save_loaded_asset(sm)
            log(f"{name}: kept, materials reassigned")
            meshes += 1
            continue
        ui = unreal.FbxImportUI()
        ui.set_editor_property("import_mesh", True)
        ui.set_editor_property("import_as_skeletal", False)
        ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
        ui.set_editor_property("import_materials", False)
        ui.set_editor_property("import_textures", False)
        ui.set_editor_property("automated_import_should_detect_type", False)
        sd = ui.get_editor_property("static_mesh_import_data")
        sd.set_editor_property("combine_meshes", True)
        sd.set_editor_property("auto_generate_collision", False)
        sd.set_editor_property("generate_lightmap_u_vs", False)
        try:
            sd.set_editor_property("build_nanite", True)
        except Exception as ex:
            log(f"build_nanite not settable: {ex}")
        sm = import_task(fbx, name, ui)
        if sm is None:
            log(f"{name}: import failed")
            continue
        try:
            ns = sm.get_editor_property("nanite_settings")
            ns.set_editor_property("enabled", True)
            try:
                ns.set_editor_property("shape_preservation", unreal.NaniteShapePreservation.PRESERVE_AREA)
            except Exception:
                pass
            sm.set_editor_property("nanite_settings", ns)
        except Exception as ex:
            log(f"{name}: nanite settings: {ex}")
        if not unreal.ProjectAVehicleTools.apply_scanned_tree_collision(sm):
            log(f"{name}: no trunk collision (species not found)")
        slots = sm.get_editor_property("static_materials")
        names = []
        for i, s in enumerate(slots):
            slot = str(s.get_editor_property("material_slot_name"))
            names.append(slot)
            if slot not in mis:
                mis[slot] = instance(slot, bark, leaves)
            sm.set_material(i, mis[slot])
        EAL.save_loaded_asset(sm)
        b = sm.get_bounds().box_extent
        log(f"{name}: slots {names}, {b.x * 2 / 100:.1f} x {b.y * 2 / 100:.1f} x {b.z * 2 / 100:.1f} m")
        meshes += 1
    ok = EAL.save_directory(DEST, only_if_is_dirty=False, recursive=True)
    report["meshes"] = meshes
    log(f"saved {DEST}: {ok}")
    finish(bool(ok) and meshes > 0)


def tick(dt):
    if state["done"] or state["busy"]:
        return
    if time.time() - state["t0"] > 3000:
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
