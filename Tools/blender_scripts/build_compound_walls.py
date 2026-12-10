"""Build Project A's Chennai compound-wall kit: procedural textures, one FBX per piece, a manifest, a .blend and preview renders.

Run headless (CPU only; previews use Cycles on the CPU):
  Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python Tools/blender_scripts/build_compound_walls.py -- [options]
Options:
  --out DIR        output folder (default Game/Art/CompoundWalls)
  --preview DIR    preview folder (default Documentation/Research/compound_walls)
  --skip-tex       reuse existing textures in DIR/Textures (texture generation takes about a minute)
  --no-preview     skip renders
  --samples N      Cycles samples for previews (default 64)
  --only NAME      render only one preview (contact | street | gate | institutional)
Deterministic: textures and geometry are seeded; re-running gives the same meshes and texture bytes.

Convention (all pieces): 1 Blender unit = 1 m. Origin at ground level at the start of the piece; it runs along +X for its
snap length; the boundary line is y = 0; the street (outer) face looks toward -Y. Export follows the landmark pipeline:
global_scale 1, forward -Y, up Z, face winding reversed (the FBX axis conversion mirrors Y), so in Unreal the street face
ends up toward +Y, X stays along the wall, units are cm.
"""
import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
sys.path.insert(0, HERE)
import cw_geom  # noqa: E402
import cw_pieces  # noqa: E402
import cw_textures  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


OUT = opt("--out", ROOT + "/Game/Art/CompoundWalls").replace("\\", "/")
PREV = opt("--preview", ROOT + "/Documentation/Research/compound_walls").replace("\\", "/")
TEX = OUT + "/Textures"
SLOT_ORDER = ["Paint", "Trim", "Brick", "Block", "Metal", "Palette", "Kolam"]
SLOT_FAMILY = {"Paint": "plaster", "Trim": "plaster", "Brick": "brick", "Block": "block", "Metal": "metal", "Palette": "palette", "Kolam": "kolam"}


def log(m):
    print("[compound_walls] " + m, flush=True)


# ------------------------------------------------------------------ materials (Blender side; Unreal rebuilds them from the PNGs)
_img_cache = {}


def image(fn, non_color):
    path = TEX + "/" + fn
    if path in _img_cache:
        return _img_cache[path]
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
    _img_cache[path] = img
    return img


def make_material(name, family, variant, tex_info):
    m = bpy.data.materials.get(name)
    if m:
        return m
    rec = tex_info[family]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    bc = nt.nodes.new("ShaderNodeTexImage")
    bc.image = image(rec["bc"][variant], False)
    bc.interpolation = "Closest" if family == "palette" else "Linear"
    nt.links.new(uv.outputs["UV"], bc.inputs["Vector"])
    nt.links.new(bc.outputs["Color"], bsdf.inputs["Base Color"])
    if family == "kolam":
        nt.links.new(bc.outputs["Alpha"], bsdf.inputs["Alpha"])
        bsdf.inputs["Roughness"].default_value = 0.95
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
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
    if family == "palette":
        # glass shards read better slightly see-through in the preview; Unreal uses the opaque palette
        pass
    return m


def variant_material(slot, variant, tex_info):
    fam = SLOT_FAMILY[slot]
    return make_material("MI_CW_%s_%s" % (slot, variant.capitalize()), fam, variant, tex_info)


# ------------------------------------------------------------------ build
def build_pieces(tex_info):
    os.makedirs(OUT, exist_ok=True)
    coll = bpy.data.collections.new("CW_Kit")
    bpy.context.scene.collection.children.link(coll)
    generic = {}
    manifest = []
    objs = {}
    x_cursor = 0.0
    for p in cw_pieces.PIECES:
        g = p["fn"]()
        used = [s for s in SLOT_ORDER if any(poly[2] == s for poly in g.polys)]
        me = g.to_mesh(p["name"], used)
        me.calc_loop_triangles()
        tris = len(me.loop_triangles)
        # FBX: generic slot materials, reversed winding, object at the origin
        ex = cw_geom.reversed_copy(me)
        ex.materials.clear()
        for s in used:
            if s not in generic:
                fam = SLOT_FAMILY[s]
                default = p["slots"].get(s) or next(iter(tex_info[fam]["bc"]))
                generic[s] = make_material("M_CW_" + s, fam, default, tex_info)
            ex.materials.append(generic[s])
        eo = bpy.data.objects.new(p["name"], ex)
        bpy.context.scene.collection.objects.link(eo)
        bpy.ops.object.select_all(action="DESELECT")
        eo.select_set(True)
        bpy.context.view_layer.objects.active = eo
        fbx = OUT + "/" + p["name"] + ".fbx"
        bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={"MESH"}, global_scale=1.0, apply_unit_scale=True,
                                 apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE",
                                 add_leaf_bones=False, path_mode="STRIP", use_mesh_modifiers=False)
        bpy.data.objects.remove(eo)
        bpy.data.meshes.remove(ex)
        # .blend / preview object: normal winding, default variant materials
        for s in used:
            me.materials.append(variant_material(s, p["slots"].get(s, next(iter(tex_info[SLOT_FAMILY[s]]["bc"]))), tex_info))
        ob = bpy.data.objects.new(p["name"], me)
        coll.objects.link(ob)
        ob.location = (x_cursor, 0.0, 0.0)
        xs = [v.co.x for v in me.vertices]
        ys = [v.co.y for v in me.vertices]
        zs = [v.co.z for v in me.vertices]
        x_cursor += max(xs) - min(xs) + 1.0
        objs[p["name"]] = ob
        manifest.append({
            "name": p["name"], "fbx": p["name"] + ".fbx", "category": p["category"], "style": p["style"],
            "snap_length_m": p["snap_length_m"], "triangles": tris,
            "bounds_m": {"min": [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)], "max": [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)]},
            "size_m": [round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3), round(max(zs) - min(zs), 3)],
            "material_slots": [{"slot": s, "material": "M_CW_" + s, "family": SLOT_FAMILY[s], "default_variant": p["slots"].get(s)} for s in used],
            "note": p["note"],
        })
        log("PIECE %-28s tris=%5d size=%s" % (p["name"], tris, manifest[-1]["size_m"]))
    return objs, manifest


def write_manifest(manifest, tex_info):
    doc = {
        "kit": "Project A compound walls and gates (Chennai), designed",
        "generator": "Tools/blender_scripts/build_compound_walls.py",
        "units": "metres in Blender/FBX (1 unit = 1 m, global_scale 1); Unreal imports as cm",
        "convention": {
            "origin": "ground level (z=0) at the start of the piece",
            "run_axis": "+X, from x=0 to x=snap_length_m",
            "boundary_line": "y=0 (wall centre line)",
            "outer_face": "-Y in Blender (street side). After FBX import into Unreal the street side is +Y (FBX Y mirror).",
            "chain_rule": "next_origin = origin + snap_length_m * run_direction",
            "buried_depth_m": 0.15,
            "gate_swing": "leaves hinge 15 mm off the pillar faces and swing inward (+Y in Blender)",
            "extras": "kolam origin at its centre on the ground; meter box and number plaque have their back at y=0 (offset by half the wall thickness, 0.115 m)",
            "winding": "reversed in the FBX, as for the landmark pipeline",
        },
        "textures": tex_info,
        "texture_notes": {
            "uv": "masonry UVs are metric box projections: U = metres along the face / tile width, V = metres above ground / tile height; textures repeat seamlessly in U, so a per-instance random U offset in the material breaks repetition",
            "normal": "OpenGL (+Y) tangent normals; set flip_green_channel in Unreal as for the Poly Haven textures",
            "orm": "R = ambient occlusion, G = roughness, B = metallic (linear)",
            "plaster_variants": list(cw_textures.PLASTER_COLOURS), "metal_variants": list(cw_textures.METAL_COLOURS),
        },
        "pieces": manifest,
    }
    with open(OUT + "/compound_walls_manifest.json", "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    os.makedirs(TEX, exist_ok=True)
    info_path = TEX + "/textures.json"
    if "--skip-tex" in argv and os.path.exists(info_path):
        tex_info = json.load(open(info_path))
    else:
        tex_info = cw_textures.build_all(TEX, log)
        json.dump(tex_info, open(info_path, "w"), indent=1)
    objs, manifest = build_pieces(tex_info)
    write_manifest(manifest, tex_info)
    bpy.ops.wm.save_as_mainfile(filepath=OUT + "/CompoundWalls_Kit.blend", compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    log("saved %d pieces, manifest and .blend in %s" % (len(manifest), OUT))
    if "--no-preview" not in argv:
        import cw_preview
        cw_preview.STRENGTH[0] = float(opt("--sky", "0.08"))
        cw_preview.RES_SCALE[0] = float(opt("--res", "1.0"))
        cw_preview.render_all(objs, tex_info, variant_material, PREV, ROOT, int(opt("--samples", "64")), opt("--only"), log)


main()
