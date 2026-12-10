"""Build Project A's Chennai building-parts kit: procedural textures, one FBX per piece, a manifest, a .blend and previews.

Run headless (CPU only; previews use Cycles on the CPU):
  Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python Tools/blender_scripts/build_building_parts.py -- [options]
Options:
  --out DIR        output folder (default Game/Art/BuildingParts)
  --preview DIR    preview folder (default Documentation/Research/building_parts)
  --skip-tex       reuse existing textures in DIR/Textures
  --no-preview     skip renders
  --samples N      Cycles samples for previews (default 48)
  --only NAME      render one preview only (contact | street | shops | roofs)
Deterministic: textures and geometry are seeded; re-running gives the same meshes and texture bytes.

Convention (every piece): 1 Blender unit = 1 m. Origin on the wall face (y = 0) at the bottom-left of the piece; the piece runs
along +X and its depth sticks out toward -Y (the street), as for the compound walls. Exceptions, documented in the manifest:
roof parapets extend into the building (+Y) from the wall line; free-standing roof pieces occupy x in [0, W], y in [-D, 0].
Export follows the landmark / compound-wall pipeline: global_scale 1, forward -Y, up Z, face winding reversed (the FBX axis
conversion mirrors Y), so in Unreal the street side is +Y, X stays along the wall, units are cm.
"""
import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
sys.path.insert(0, HERE)
import bp_pieces  # noqa: E402
import bp_textures  # noqa: E402
import cw_geom  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FONTS = ROOT + "/Tools/blender/blender-5.3.0-windows-x64/5.3/datafiles/fonts"


def opt(name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


OUT = opt("--out", ROOT + "/Game/Art/BuildingParts").replace("\\", "/")
PREV = opt("--preview", ROOT + "/Documentation/Research/building_parts").replace("\\", "/")
TEX = OUT + "/Textures"
SLOT_ORDER = ["Paint", "Trim", "Concrete", "Metal", "Shutter", "Sign", "Props", "Glass", "Palette", "Light"]
SLOT_FAMILY = {"Paint": "plaster", "Trim": "plaster", "Concrete": "plaster", "Metal": "metal", "Shutter": "shutter", "Sign": "signs",
               "Props": "props", "Glass": "props", "Palette": "palette", "Light": "palette"}
SLOT_DEFAULT = {"Paint": "cream", "Trim": "white", "Concrete": "cement", "Metal": "black", "Shutter": "galvanised", "Sign": "signs",
                "Props": "props", "Glass": "props", "Palette": "palette", "Light": "palette"}


def log(m):
    print("[building_parts] " + m, flush=True)


# ------------------------------------------------------------------ materials (Blender side; Unreal rebuilds them from the PNGs)
_img_cache = {}


def image(fn, non_color):
    path = TEX + "/" + fn
    if path not in _img_cache:
        img = bpy.data.images.load(path, check_existing=True)
        img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
        _img_cache[path] = img
    return _img_cache[path]


def make_material(name, slot, variant, tex_info):
    m = bpy.data.materials.get(name)
    if m:
        return m
    fam = SLOT_FAMILY[slot]
    rec = tex_info[fam]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    bc = nt.nodes.new("ShaderNodeTexImage")
    bc.image = image(rec["bc"][variant], False)
    bc.interpolation = "Closest" if fam == "palette" else "Linear"
    nt.links.new(uv.outputs["UV"], bc.inputs["Vector"])
    nt.links.new(bc.outputs["Color"], bsdf.inputs["Base Color"])
    if "orm" in rec:
        orm = nt.nodes.new("ShaderNodeTexImage")
        orm.image = image(rec["orm"], True)
        orm.interpolation = bc.interpolation
        nt.links.new(uv.outputs["UV"], orm.inputs["Vector"])
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    if "n" in rec:
        nimg = nt.nodes.new("ShaderNodeTexImage")
        nimg.image = image(rec["n"], True)
        nt.links.new(uv.outputs["UV"], nimg.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.uv_map = "UVMap"
        nt.links.new(nimg.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if slot == "Light":
        nt.links.new(bc.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 6.0
    if slot == "Glass":
        bsdf.inputs["Specular IOR Level"].default_value = 0.7
    return m


def variant_material(slot, variant, tex_info):
    variant = variant or SLOT_DEFAULT[slot]
    return make_material("MI_BP_%s_%s" % (slot, variant.capitalize()), slot, variant, tex_info)


# ------------------------------------------------------------------ build
def build_pieces(tex_info):
    os.makedirs(OUT, exist_ok=True)
    coll = bpy.data.collections.new("BP_Kit")
    bpy.context.scene.collection.children.link(coll)
    generic, manifest, objs = {}, [], {}
    x_cursor = 0.0
    for p in bp_pieces.PIECES:
        g = p["fn"]()
        used = [s for s in SLOT_ORDER if any(poly[2] == s for poly in g.polys)]
        me = g.to_mesh(p["name"], used)
        me.calc_loop_triangles()
        tris = len(me.loop_triangles)
        ex = cw_geom.reversed_copy(me)
        ex.materials.clear()
        for s in used:
            if s not in generic:
                generic[s] = make_material("M_BP_" + s, s, SLOT_DEFAULT[s], tex_info)
            ex.materials.append(generic[s])
        eo = bpy.data.objects.new(p["name"], ex)
        bpy.context.scene.collection.objects.link(eo)
        bpy.ops.object.select_all(action="DESELECT")
        eo.select_set(True)
        bpy.context.view_layer.objects.active = eo
        bpy.ops.export_scene.fbx(filepath=OUT + "/" + p["name"] + ".fbx", use_selection=True, object_types={"MESH"}, global_scale=1.0,
                                 apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z",
                                 mesh_smooth_type="FACE", add_leaf_bones=False, path_mode="STRIP", use_mesh_modifiers=False)
        bpy.data.objects.remove(eo)
        bpy.data.meshes.remove(ex)
        for s in used:
            me.materials.append(variant_material(s, p["slots"].get(s), tex_info))
        ob = bpy.data.objects.new(p["name"], me)
        coll.objects.link(ob)
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        zs = [v.co.z for v in me.vertices]
        ob.location = (x_cursor - min(xs), 0.0, 0.0)
        x_cursor += max(xs) - min(xs) + 1.0
        objs[p["name"]] = ob
        budget = 5000 if p["category"] == "shopfront" else 2000
        manifest.append({
            "name": p["name"], "fbx": p["name"] + ".fbx", "category": p["category"], "triangles": tris, "triangle_budget": budget,
            "bounds_m": {"min": [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)], "max": [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)]},
            "size_m": [round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3), round(max(zs) - min(zs), 3)],
            "attach": p["attach"],
            "material_slots": [{"slot": s, "material": "M_BP_" + s, "family": SLOT_FAMILY[s], "default_variant": p["slots"].get(s, SLOT_DEFAULT[s])}
                               for s in used],
            "note": p["note"],
        })
        log("PIECE %-30s tris=%5d size=%s%s" % (p["name"], tris, manifest[-1]["size_m"], "  OVER BUDGET" if tris > budget else ""))
    return objs, manifest


def write_manifest(manifest, tex_info):
    doc = {
        "kit": "Project A Chennai building parts (designed, generic)",
        "generator": "Tools/blender_scripts/build_building_parts.py",
        "units": "metres in Blender/FBX (1 unit = 1 m, global_scale 1); Unreal imports as cm",
        "storey_height_m": 3.2,
        "bay_m": 3.0,
        "convention": {
            "origin": "on the wall face (y = 0) at the bottom-left of the piece",
            "run_axis": "+X along the wall",
            "depth": "toward -Y in Blender (the street). After FBX import into Unreal the street side is +Y (FBX Y mirror).",
            "roof_parapets": "outer face on the wall line y = 0, body extends INTO the building (+Y), coping overhangs 30 mm both sides",
            "roof_free_pieces": "footprint x in [0, W], y in [-D, 0]; front (door, dish face) toward -Y; z = 0 on the roof slab",
            "z_placement": "z_world = reference level (attach.z_ref) + attach.z_offset_m",
            "winding": "reversed in the FBX, as for the landmark and compound-wall pipelines",
        },
        "textures": tex_info,
        "texture_notes": {
            "uv": "Paint/Trim/Concrete/Metal/Shutter use metric box-projected UVs (U, V = metres / tile size), periodic in both directions",
            "atlases": "Sign, Props and Glass use explicit UVs into the atlas regions listed under textures.*.regions_px (row 0 at the bottom)",
            "normal": "OpenGL (+Y) tangent normals; set flip_green_channel in Unreal",
            "orm": "R = ambient occlusion, G = roughness, B = metallic (linear)",
            "light_slot": "M_BP_Light: palette colour as emissive (tube lights); switch on at night",
            "plaster_variants": list(bp_textures.PLASTER_COLOURS), "metal_variants": list(bp_textures.METAL_COLOURS),
            "shutter_variants": list(bp_textures.SHUTTER_COLOURS),
        },
        "pieces": manifest,
    }
    with open(OUT + "/building_parts_manifest.json", "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(TEX, exist_ok=True)
    info_path = TEX + "/textures.json"
    if "--skip-tex" in argv and os.path.exists(info_path):
        tex_info = json.load(open(info_path, encoding="utf-8"))
    else:
        tex_info = bp_textures.build_all(TEX, FONTS, log)
        json.dump(tex_info, open(info_path, "w", encoding="utf-8"), indent=1)
    bp_textures.FONT_DIR[0] = FONTS
    objs, manifest = build_pieces(tex_info)
    write_manifest(manifest, tex_info)
    for f in list(bpy.data.fonts):
        bpy.data.fonts.remove(f)
    bpy.ops.wm.save_as_mainfile(filepath=OUT + "/BuildingParts_Kit.blend", compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    log("saved %d pieces, manifest and .blend in %s" % (len(manifest), OUT))
    if "--no-preview" not in argv:
        import bp_preview
        bp_preview.render_all(objs, tex_info, variant_material, PREV, ROOT, int(opt("--samples", "48")), opt("--only"), log)


main()
