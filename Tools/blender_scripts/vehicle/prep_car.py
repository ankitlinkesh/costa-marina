"""Turn the Khronos "Car Concept" glTF (CC BY 4.0, Eric Chadwick / Darmstadt Graphics Group, 2024) into Project A's first drivable car.

    blender -b --factory-startup --python prep_car.py -- <CarConcept.glb> <out_dir>

What it does:
  * removes the Khronos and 3D Commerce logos (trademarks, not covered by the model's licence): the logo texture becomes black,
    the tyre sidewall logos are painted over and the sidewall lettering is flattened out of the normal map;
  * keeps the "Carmine" paint, straightens the front wheels (the source is posed with them steered);
  * moves the car so its origin is on the ground under the middle of the wheelbase, front towards +X (Blender), root bone along +Y
    (that combination imports into Unreal with an identity root, which Chaos needs);
  * writes SK_Car01.fbx: every non-wheel part joined into one mesh skinned to a `root` bone, plus four wheel bones
    (wheel_fl, wheel_fr, wheel_rl, wheel_rr) at the wheel centres for Unreal's Chaos vehicle;
  * writes SM_Car01_Wheel_FL/FR/RL/RR.fbx: tyre, rim and brake disc of each wheel, centred on the wheel's axle;
  * prints CAR_OK with the measured wheel radius, width, wheelbase and track (the game code uses them).
"""
import sys, os, math
import bpy
import bmesh
from mathutils import Vector, Matrix

args = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = args[0], args[1]
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
scene = bpy.context.scene

# ---- logos out
def fill_image(name, rgba):
    im = bpy.data.images.get(name)
    if im is None or im.size[0] == 0:
        return False
    n = im.size[0] * im.size[1]
    im.pixels.foreach_set(list(rgba) * n)
    im.update()
    im.pack()
    return True

def sample_corner(name):
    im = bpy.data.images[name]
    px = im.pixels[:4]
    return tuple(px)

assert fill_image("Image_3", (0.0, 0.0, 0.0, 1.0)), "logo texture missing"          # Khronos logo (plate, emissive overlays)
fill_image("Image_10", sample_corner("Image_10"))                                    # tyre sidewall with logos -> plain rubber colour
fill_image("Image_11", (0.5, 0.5, 1.0, 1.0))                                         # sidewall normal map with logo lettering -> flat
lic = bpy.data.materials.get("License")
if lic and lic.node_tree:                                                            # a plain light plate instead of the logo
    bsdf = next(n for n in lic.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for l in list(bsdf.inputs["Base Color"].links):
        lic.node_tree.links.remove(l)
    bsdf.inputs["Base Color"].default_value = (0.85, 0.85, 0.8, 1.0)

# ---- wheels straight
for w in ("WheelFrontL", "WheelFrontR", "WheelRearL", "WheelRearR"):
    o = bpy.data.objects[w]
    o.rotation_mode = "XYZ"
    o.rotation_quaternion = (1, 0, 0, 0)
    o.rotation_euler = (0, 0, 0)
bpy.context.view_layer.update()

# ---- bake everything into world space, unparented
meshes = [o for o in scene.objects if o.type == "MESH"]
for o in meshes:
    mw = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = mw
bpy.context.view_layer.update()
for o in meshes:
    o.data = o.data.copy()          # make single-user before applying
    o.data.transform(o.matrix_world)
    o.matrix_world = Matrix.Identity(4)

# which wheel each mesh belongs to (tyre meshes are called Mesh_NN, so use the nearest wheel empty)
W = {"fl": "WheelFrontL", "fr": "WheelFrontR", "rl": "WheelRearL", "rr": "WheelRearR"}
centres = {}
for k, name in W.items():
    tyre = [o for o in meshes if any(s.material and s.material.name == "Tiretread" for s in o.material_slots)]
    centres[k] = bpy.data.objects[name].matrix_world.translation.copy()

def bbox(objs):
    pts = [v.co for o in objs for v in o.data.vertices]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))

wheel_parts = {k: [] for k in W}
body = []
for o in meshes:
    mats = {s.material.name for s in o.material_slots if s.material}
    is_wheel = bool(mats & {"Tiretread", "Tireside", "Rim1", "Rim2", "Disc"})
    if is_wheel:
        c = sum((v.co for v in o.data.vertices), Vector()) / max(1, len(o.data.vertices))
        k = min(W, key=lambda kk: (Vector((c.x, c.y)) - centres[kk].xy).length)
        wheel_parts[k].append(o)
    else:
        body.append(o)

# tyre geometry -> wheel centre (axle) and size
dims = {}
for k, parts in wheel_parts.items():
    tyre = [o for o in parts if any(s.material and s.material.name == "Tiretread" for s in o.material_slots)]
    mn, mx = bbox(tyre)
    centres[k] = (mn + mx) / 2
    dims[k] = (mx - mn)
radius = sum(d.z for d in dims.values()) / 8.0
width = sum(d.x for d in dims.values()) / 4.0
ground = min(c.z for c in centres.values()) - radius
mid_y = (centres["fl"].y + centres["rl"].y) / 2
shift = Vector((0.0, -mid_y, -ground))
# ... and turn it to face +X (left +Y). With that and a root bone pointing +Y (default FBX bone axes), Unreal imports the skeleton with an
# identity root: Chaos takes the vehicle's forward/up/suspension axes from the root body, so a rotated root bone breaks the physics.
turn = Matrix.Rotation(math.radians(90.0), 4, "Z")          # (0,-1) front -> (1,0)
# Work in centimetres with a 0.01 scene unit scale: that is the only export that gives the root bone scale 1 in Unreal (probed). With a
# x100 root scale Chaos places the wheels 100x too close to the centre and the car balances on a point.
CM = 100.0
scene.unit_settings.scale_length = 0.01
turn = Matrix.Scale(CM, 4) @ turn
for o in meshes:
    o.data.transform(turn @ Matrix.Translation(shift))
for k in centres:
    centres[k] = turn @ (centres[k] + shift)
radius_m, width_m = radius, width

# ---- wheels: one static mesh each, origin on the axle
def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.data.name = name
    return ob

def export(objs, path, types):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types=types, global_scale=1.0, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_NONE", axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE",
                             add_leaf_bones=False, use_armature_deform_only=True, bake_anim=False, path_mode="COPY", embed_textures=True)

wheel_objs = {}
for k, parts in wheel_parts.items():
    ob = join(parts, "SM_Car01_Wheel_" + k.upper())
    ob.data.transform(Matrix.Translation(-centres[k]))
    ob.location = (0, 0, 0)
    wheel_objs[k] = ob
for k, ob in wheel_objs.items():
    export([ob], os.path.join(OUT, ob.name + ".fbx"), {"MESH"})
    ob.hide_set(True)

# ---- body + armature
body_ob = join(body, "Car01Body")
# tiny anchor triangles so the importer keeps every wheel bone (bones with no weighted vertices can be dropped)
bm = bmesh.new()
bm.from_mesh(body_ob.data)
anchor_verts = {}
for k, c in centres.items():
    vs = [bm.verts.new(c + Vector(d)) for d in ((0, 0, 0), (0.2, 0, 0), (0, 0.2, 0))]
    bm.faces.new(vs)
    anchor_verts[k] = vs
bm.verts.index_update()
idx = {k: [v.index for v in vs] for k, vs in anchor_verts.items()}
bm.to_mesh(body_ob.data)
bm.free()

arm_data = bpy.data.armatures.new("Armature")
arm = bpy.data.objects.new("Armature", arm_data)
scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.select_all(action="DESELECT")
arm.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
root = arm_data.edit_bones.new("root")
root.head, root.tail = (0, 0, 0), (0, 50.0, 0)      # +Y: imports as identity (probed)
for k, c in centres.items():
    b = arm_data.edit_bones.new("wheel_" + k)
    b.head = c
    b.tail = c + Vector((0, 25.0, 0))
    b.parent = root
bpy.ops.object.mode_set(mode="OBJECT")

anchored = {i for vs in idx.values() for i in vs}
g_root = body_ob.vertex_groups.new(name="root")
g_root.add([v.index for v in body_ob.data.vertices if v.index not in anchored], 1.0, "REPLACE")
for k, vs in idx.items():
    body_ob.vertex_groups.new(name="wheel_" + k).add(vs, 1.0, "REPLACE")
body_ob.parent = arm
mod = body_ob.modifiers.new("Armature", "ARMATURE")
mod.object = arm
body_ob.name = "SK_Car01"
export([arm, body_ob], os.path.join(OUT, "SK_Car01.fbx"), {"ARMATURE", "MESH"})

mn, mx = bbox([body_ob])
print("CAR_OK radius_m %.3f width_m %.3f wheelbase_m %.3f track_m %.3f length_m %.2f width_body_m %.2f height_m %.2f verts %d" % (
    radius_m, width_m, abs(centres["fl"].x - centres["rl"].x) / CM, abs(centres["fl"].y - centres["fr"].y) / CM, (mx.x - mn.x) / CM,
    (mx.y - mn.y) / CM, (mx.z - mn.z) / CM, len(body_ob.data.vertices)))
for k, c in centres.items():
    print("WHEEL", k, "centre_m (%.3f, %.3f, %.3f)" % tuple(v / CM for v in c), "parts", [o.name for o in wheel_parts[k]] if False else "")
