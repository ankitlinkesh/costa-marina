"""Import the compound-wall and building-parts kits (Game/Art/CompoundWalls, Game/Art/BuildingParts) as static meshes and PBR materials.

Run through Game/Scripts/import_kits.ps1 (an editor commandlet: -run=pythonscript). Idempotent: assets are replaced in place.
Must run before an import.ps1 that includes the `kits` part; the world importer only loads these assets.

Content made (paths are what ProjectAImportWorldCommandlet.cpp loads):
  /Game/Art/Kits/Materials/M_Kit_Opaque, M_Kit_Masked, M_Kit_Emissive   master materials (BC, N, ORM; per-instance U offset)
  /Game/Art/<Kit>/Textures/T_*                                         BC sRGB, N normal map (OpenGL: green flipped), ORM masks
  /Game/Art/<Kit>/Materials/MI_<CW|BP>_<Slot>_<variant>                one instance per slot and colour variant
  /Game/Art/<Kit>/Meshes/SM_*                                          one static mesh per FBX, default instances assigned per slot

The importer swaps a slot's instance for another variant by name (MI_<kit>_<Slot>_<variant>), so names here are the contract.
Env: PROJECTA_ART (folder with CompoundWalls/ and BuildingParts/), PROJECTA_REPORT (json report path)
"""
import json
import os
import time

import unreal

ART = os.environ["PROJECTA_ART"]
REPORT = os.environ.get("PROJECTA_REPORT", "")
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
MASTER_DIR = "/Game/Art/Kits/Materials"
KITS = [("CW", "CompoundWalls", "compound_walls_manifest.json"), ("BP", "BuildingParts", "building_parts_manifest.json")]
# slots whose colour the placer varies per instance (kit_placement.VARIANTS): every variant of the family gets an instance
VARYING = {"CW": {"Paint": "plaster", "Metal": "metal"}, "BP": {"Paint": "plaster", "Metal": "metal", "Shutter": "shutter"}}
SOLID_CATEGORIES = {"wall", "pillar", "gate"}                       # compound-wall pieces that block
SOLID_PIECES = {"SM_BP_Roof_Mumty", "SM_BP_Roof_Mumty_Tank", "SM_BP_Shop_Shutter_Closed", "SM_BP_Shop_Shutter_Half",
                "SM_BP_Shop_Shutter_Open", "SM_BP_Balcony_Grille_3m", "SM_BP_Balcony_Parapet_3m", "SM_BP_Entrance_Steps_Ramp"}
NANITE_CATEGORIES = {"shopfront", "window", "balcony"}
report = {"ok": False, "steps": [], "warnings": []}


def log(m):
    unreal.log("[ProjectAKits] " + m)
    report["steps"].append(m)


def warn(m):
    unreal.log_warning("[ProjectAKits] " + m)
    report["warnings"].append(m)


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


# ------------------------------------------------------------------------------------------------------------------- textures

TEX_CACHE = {}


def texture(kit_dir, fname):
    key = (kit_dir, fname)
    if key in TEX_CACHE:
        return TEX_CACHE[key]
    name = os.path.splitext(fname)[0]
    tex = import_file(os.path.join(ART, kit_dir, "Textures", fname), f"/Game/Art/{kit_dir}/Textures", name)
    if tex is None:
        raise RuntimeError("texture import failed: " + fname)
    if name.endswith("_N"):
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("flip_green_channel", True)        # OpenGL normals (manifest texture_notes)
        tex.set_editor_property("srgb", False)
    elif name.endswith("_ORM"):
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        tex.set_editor_property("srgb", False)
    else:
        tex.set_editor_property("srgb", True)
    EAL.save_loaded_asset(tex)
    TEX_CACHE[key] = tex
    return tex


# ------------------------------------------------------------------------------------------------------------- master materials

def _node(m, cls, x, y):
    return MEL.create_material_expression(m, cls, x, y)


def _tex_param(m, name, x, y, sampler, default):
    n = _node(m, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("sampler_type", sampler)
    if default is not None:
        n.set_editor_property("texture", default)
    return n


def _scalar(m, name, value, x, y):
    n = _node(m, unreal.MaterialExpressionScalarParameter, x, y)
    n.set_editor_property("parameter_name", name)
    n.set_editor_property("default_value", value)
    return n


def master_material(name, mode, defaults):
    """mode: opaque | masked | emissive. Inputs: BC, N, ORM texture parameters; UV0 shifted in U by PerInstanceRandom in steps of
    UOffsetStep (the kit textures repeat seamlessly in U), so identical wall segments do not repeat; RoughnessScale, MetallicAdd."""
    path = MASTER_DIR + "/" + name
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    m = AT.create_asset(name, MASTER_DIR, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("used_with_nanite", True)
    if mode == "masked":
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        m.set_editor_property("two_sided", True)
    # UV = UV0 + (floor(PerInstanceRandom * 4) * UOffsetStep, 0)
    uv = _node(m, unreal.MaterialExpressionTextureCoordinate, -1400, 0)
    rnd = _node(m, unreal.MaterialExpressionPerInstanceRandom, -1400, 200)
    four = _node(m, unreal.MaterialExpressionConstant, -1400, 300)
    four.set_editor_property("r", 4.0)
    mul = _node(m, unreal.MaterialExpressionMultiply, -1250, 220)
    MEL.connect_material_expressions(rnd, "", mul, "A")
    MEL.connect_material_expressions(four, "", mul, "B")
    flo = _node(m, unreal.MaterialExpressionFloor, -1120, 220)
    MEL.connect_material_expressions(mul, "", flo, "")
    step = _scalar(m, "UOffsetStep", 0.25, -1120, 330)
    off = _node(m, unreal.MaterialExpressionMultiply, -990, 220)
    MEL.connect_material_expressions(flo, "", off, "A")
    MEL.connect_material_expressions(step, "", off, "B")
    zero = _node(m, unreal.MaterialExpressionConstant, -990, 330)
    app = _node(m, unreal.MaterialExpressionAppendVector, -860, 220)
    MEL.connect_material_expressions(off, "", app, "A")
    MEL.connect_material_expressions(zero, "", app, "B")
    uvo = _node(m, unreal.MaterialExpressionAdd, -730, 100)
    MEL.connect_material_expressions(uv, "", uvo, "A")
    MEL.connect_material_expressions(app, "", uvo, "B")
    bc = _tex_param(m, "BC", -500, -300, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, defaults.get("BC"))
    MEL.connect_material_expressions(uvo, "", bc, "UVs")
    if mode == "emissive":
        k = _scalar(m, "EmissiveStrength", 4.0, -500, -60)
        e = _node(m, unreal.MaterialExpressionMultiply, -200, -100)
        MEL.connect_material_expressions(bc, "RGB", e, "A")
        MEL.connect_material_expressions(k, "", e, "B")
        MEL.connect_material_property(bc, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
        MEL.connect_material_property(e, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    else:
        MEL.connect_material_property(bc, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    if mode == "masked":
        MEL.connect_material_property(bc, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
    n = _tex_param(m, "N", -500, 0, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL, defaults.get("N"))
    MEL.connect_material_expressions(uvo, "", n, "UVs")
    MEL.connect_material_property(n, "RGB", unreal.MaterialProperty.MP_NORMAL)
    orm = _tex_param(m, "ORM", -500, 300, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS, defaults.get("ORM"))
    MEL.connect_material_expressions(uvo, "", orm, "UVs")
    MEL.connect_material_property(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    rs = _scalar(m, "RoughnessScale", 1.0, -300, 420)
    r = _node(m, unreal.MaterialExpressionMultiply, -150, 380)
    MEL.connect_material_expressions(orm, "G", r, "A")
    MEL.connect_material_expressions(rs, "", r, "B")
    MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    ma = _scalar(m, "MetallicAdd", 0.0, -300, 520)
    mt = _node(m, unreal.MaterialExpressionAdd, -150, 500)
    MEL.connect_material_expressions(orm, "B", mt, "A")
    MEL.connect_material_expressions(ma, "", mt, "B")
    MEL.connect_material_property(mt, "", unreal.MaterialProperty.MP_METALLIC)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    log("master " + name)
    return m


# -------------------------------------------------------------------------------------------------------- material instances

MI_CACHE = {}


def material_instance(kit, kit_dir, slot, family, variant, textures, masters):
    """MI_<kit>_<Slot>_<variant> from the family's textures (BC per variant; N and ORM shared; flat defaults if a map is absent)."""
    name = f"MI_{kit}_{slot}_{variant}"
    if name in MI_CACHE:
        return MI_CACHE[name]
    fam = textures[family]
    bc_name = fam["bc"].get(variant) or next(iter(fam["bc"].values()))
    parent = masters["emissive"] if slot == "Light" else (masters["masked"] if family == "kolam" else masters["opaque"])
    dest = f"/Game/Art/{kit_dir}/Materials"
    path = dest + "/" + name
    mi = EAL.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset(name, dest, unreal.MaterialInstanceConstant,
                                                                                    unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, parent)
    MEL.set_material_instance_texture_parameter_value(mi, "BC", texture(kit_dir, bc_name))
    if fam.get("n"):
        MEL.set_material_instance_texture_parameter_value(mi, "N", texture(kit_dir, fam["n"]))
    if fam.get("orm"):
        MEL.set_material_instance_texture_parameter_value(mi, "ORM", texture(kit_dir, fam["orm"]))
    if not fam.get("orm"):               # white default ORM: AO 1, set roughness 0.85 and metallic 0
        MEL.set_material_instance_scalar_parameter_value(mi, "RoughnessScale", 0.85)
        MEL.set_material_instance_scalar_parameter_value(mi, "MetallicAdd", -1.0)
    if family not in ("plaster", "brick", "block", "metal", "shutter"):
        MEL.set_material_instance_scalar_parameter_value(mi, "UOffsetStep", 0.0)   # atlases: never shift
    if slot == "Glass":
        MEL.set_material_instance_scalar_parameter_value(mi, "RoughnessScale", 0.35)
    if slot == "Metal" and variant in ("silver", "aluminium"):
        MEL.set_material_instance_scalar_parameter_value(mi, "MetallicAdd", 0.6)
    EAL.save_loaded_asset(mi)
    MI_CACHE[name] = mi
    return mi


# ---------------------------------------------------------------------------------------------------------------------- meshes

def import_mesh(kit_dir, piece):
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
    sm = import_file(os.path.join(ART, kit_dir, piece["fbx"]), f"/Game/Art/{kit_dir}/Meshes", piece["name"], ui)
    if sm is None:
        raise RuntimeError("mesh import failed: " + piece["fbx"])
    return sm


def assign_slots(kit, kit_dir, sm, piece, textures, masters):
    """Default instance per slot. FBX material slots are matched to manifest slots by name, falling back to the manifest order."""
    slots = piece["material_slots"]
    mats = list(sm.get_editor_property("static_materials"))
    used = set()
    for i, sm_slot in enumerate(mats):
        sname = str(sm_slot.get_editor_property("material_slot_name")).lower()
        match = None
        for k, s in enumerate(slots):
            if k not in used and (s["material"].lower() in sname or sname.endswith(s["slot"].lower()) or s["slot"].lower() == sname):
                match = k
                break
        if match is None:
            match = next((k for k in range(len(slots)) if k not in used), None)
            if match is None:
                warn(f"{piece['name']}: FBX slot {sname} has no manifest slot")
                continue
            warn(f"{piece['name']}: slot {sname} matched by order to {slots[match]['slot']}")
        used.add(match)
        s = slots[match]
        sm.set_material(i, material_instance(kit, kit_dir, s["slot"], s["family"], s["default_variant"], textures, masters))


def set_collision(sm, solid):
    # the editor subsystem is None under -run=pythonscript; the older library works in both
    sub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    if sub is not None:
        sub.remove_collisions(sm)
        if solid:
            sub.add_simple_collisions(sm, unreal.ScriptCollisionShapeType.BOX)
        return
    lib = unreal.EditorStaticMeshLibrary
    lib.remove_collisions(sm)
    if solid:
        lib.add_simple_collisions(sm, unreal.ScriptingCollisionShapeType.BOX)


def run():
    t0 = time.time()
    # texture parameters need defaults to compile; maps a family lacks (kolam: no N/ORM) keep these, fixed up per instance
    dflt = {"BC": EAL.load_asset("/Engine/EngineResources/DefaultTexture"), "N": EAL.load_asset("/Engine/EngineMaterials/DefaultNormal"),
            "ORM": EAL.load_asset("/Engine/EngineResources/WhiteSquareTexture")}
    masters = {
        "opaque": master_material("M_Kit_Opaque", "opaque", dflt),
        "masked": master_material("M_Kit_Masked", "masked", dflt),
        "emissive": master_material("M_Kit_Emissive", "emissive", dflt),
    }
    total = 0
    for kit, kit_dir, mf in KITS:
        man = json.load(open(os.path.join(ART, kit_dir, mf), encoding="utf-8"))
        textures = man["textures"]
        # every colour variant of the slots the placer varies
        slots_seen = {(s["slot"], s["family"]) for p in man["pieces"] for s in p["material_slots"]}
        for slot, family in sorted(slots_seen):
            if VARYING[kit].get(slot) == family:
                for v in textures[family]["bc"]:
                    material_instance(kit, kit_dir, slot, family, v, textures, masters)
        for p in man["pieces"]:
            sm = import_mesh(kit_dir, p)
            assign_slots(kit, kit_dir, sm, p, textures, masters)
            solid = (kit == "CW" and p.get("category") in SOLID_CATEGORIES) or p["name"] in SOLID_PIECES
            set_collision(sm, solid)
            if kit == "BP" and p.get("category") in NANITE_CATEGORIES:
                ns = sm.get_editor_property("nanite_settings")
                ns.set_editor_property("enabled", True)
                sm.set_editor_property("nanite_settings", ns)
            EAL.save_loaded_asset(sm)
            b = sm.get_bounds()
            log(f"{p['name']}: {len(p['material_slots'])} slots, extent {b.box_extent.x * 2:.0f} x {b.box_extent.y * 2:.0f} x "
                f"{b.box_extent.z * 2:.0f} cm, solid={solid}")
            total += 1
    report["meshes"] = total
    report["material_instances"] = len(MI_CACHE)
    report["seconds"] = round(time.time() - t0, 1)
    log(f"done: {total} meshes, {len(MI_CACHE)} material instances in {report['seconds']} s")
    report["ok"] = total == 72


try:
    run()
except Exception as ex:
    import traceback
    log("exception: " + repr(ex) + " | " + traceback.format_exc().replace("\n", " | "))
finally:
    if REPORT:
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
