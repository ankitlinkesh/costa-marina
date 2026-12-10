"""Shared modelling primitives for Project A's hand-made landmarks (Blender, headless). All models are DESIGNED and stylised.

Model frame: +X = front, +Y = left, +Z = up, metres; exported with 1 Blender unit = 1 m = 100 Unreal cm.
Material slots: faces carry a slot index (set_slot); the engine side assigns a material to each slot (place_landmarks.py).
"""
import math
import random

import bpy

rng = random.Random(7756)
verts, faces, fcol, fslot = [], [], [], []
_slot = [0]


def reset(seed=7756):
    verts.clear()
    faces.clear()
    fcol.clear()
    fslot.clear()
    _slot[0] = 0
    rng.seed(seed)


def set_slot(i):
    _slot[0] = i

# palette: weathered granite, warm in the low sun; darker for recesses, paler for salt-bleached stone
GRANITE = [(0.47, 0.40, 0.33), (0.43, 0.37, 0.31), (0.51, 0.44, 0.36), (0.40, 0.35, 0.30)]
PALE = (0.60, 0.54, 0.45)
DARK = (0.10, 0.08, 0.07)
SAND = (0.62, 0.52, 0.38)


def tone(base, k=0.07):
    f = 1.0 + rng.uniform(-k, k)
    return (base[0] * f, base[1] * f, base[2] * f)


def add_face(idx, col):
    faces.append(idx)
    fcol.append(col)
    fslot.append(_slot[0])


def frustum(cx, cy, z0, w0, d0, w1, d1, h, col=None, n=4, rot=0.0, base_col=None, open_bottom=True):
    """Prism/frustum with n sides (4 = box-like): bottom half-extents (w0,d0) at z0, top (w1,d1) at z0+h."""
    b = len(verts)
    for k in range(n):
        a = rot + (k + 0.5) * 2 * math.pi / n if n == 4 else rot + k * 2 * math.pi / n
        if n == 4:
            a = rot + math.pi / 4 + k * math.pi / 2
            ca, sa = math.cos(a) * math.sqrt(2), math.sin(a) * math.sqrt(2)
        else:
            ca, sa = math.cos(a), math.sin(a)
        verts.append((cx + ca * w0, cy + sa * d0, z0))
    for k in range(n):
        a = rot + math.pi / 4 + k * math.pi / 2 if n == 4 else rot + k * 2 * math.pi / n
        ca, sa = (math.cos(a) * math.sqrt(2), math.sin(a) * math.sqrt(2)) if n == 4 else (math.cos(a), math.sin(a))
        verts.append((cx + ca * w1, cy + sa * d1, z0 + h))
    c = col or tone(rng.choice(GRANITE))
    for k in range(n):
        k2 = (k + 1) % n
        add_face([b + k, b + k2, b + n + k2, b + n + k], tone(c, 0.03) if col is None else c)
    if w1 > 0.001 or d1 > 0.001:
        add_face([b + n + k for k in reversed(range(n))], c)
    return z0 + h


def box(cx, cy, z0, sx, sy, h, col=None, rot=0.0):
    return frustum(cx, cy, z0, sx / 2, sy / 2, sx / 2, sy / 2, h, col, 4, rot)


def rot_box(cx, cy, z0, sx, sy, h, yaw, col=None):
    """Box turned by yaw about its own centre."""
    b = len(verts)
    c, s = math.cos(yaw), math.sin(yaw)
    for z in (z0, z0 + h):
        for dx, dy in ((-sx / 2, -sy / 2), (sx / 2, -sy / 2), (sx / 2, sy / 2), (-sx / 2, sy / 2)):
            verts.append((cx + dx * c - dy * s, cy + dx * s + dy * c, z))
    cc = col or tone(rng.choice(GRANITE))
    for k in range(4):
        k2 = (k + 1) % 4
        add_face([b + k, b + k2, b + 4 + k2, b + 4 + k], cc)
    add_face([b + 4, b + 5, b + 6, b + 7], cc)


def pyramid(cx, cy, z0, hw, hd, h, col=None):
    return frustum(cx, cy, z0, hw, hd, 0.0, 0.0, h, col)


def mini_shrine(cx, cy, z0, s, h, col=None):
    """Small barrel-roofed shrine (kuta/sala) sitting on a tier ledge."""
    c = col or tone(rng.choice(GRANITE))
    top = box(cx, cy, z0, s, s, h * 0.55, c)
    frustum(cx, cy, top, s * 0.55, s * 0.55, s * 0.30, s * 0.30, h * 0.30, c)
    frustum(cx, cy, top + h * 0.30, s * 0.30, s * 0.30, s * 0.12, s * 0.12, h * 0.25, c)
    box(cx + s * 0.5 + 0.01, cy, z0 + h * 0.08, 0.04, s * 0.45, h * 0.30, DARK)   # tiny doorway on the sea side
    return top + h * 0.55


def tower(cx, cy, z0, base, tiers, tier_h, wall_h, door_side=1, u=1.0):
    """Stepped Pallava vimana: moulded plinth, panelled cella, receding roof tiers with miniature shrines, octagonal neck, dome, finial."""
    z = z0
    # plinth: three receding courses
    for k, (grow, hh) in enumerate(((0.9 * u, 0.55 * u), (0.55 * u, 0.45 * u), (0.25 * u, 0.40 * u))):
        z = frustum(cx, cy, z, base / 2 + grow, base / 2 + grow, base / 2 + grow - 0.06, base / 2 + grow - 0.06, hh, tone(rng.choice(GRANITE), 0.04))
    # cella walls with pilasters and a recessed doorway
    z = box(cx, cy, z, base, base, wall_h, tone(rng.choice(GRANITE), 0.04))
    wz = z - wall_h
    pil = 0.45 * u
    for sgn in (-1, 1):
        for off in (-base * 0.34, 0.0, base * 0.34):
            box(cx + sgn * (base / 2 + 0.05), cy + off, wz + 0.2, 0.24, pil, wall_h - 0.45, tone(rng.choice(GRANITE), 0.05))
            box(cx + off, cy + sgn * (base / 2 + 0.05), wz + 0.2, pil, 0.24, wall_h - 0.45, tone(rng.choice(GRANITE), 0.05))
    box(cx + door_side * (base / 2 + 0.08), cy, wz, 0.2, base * 0.28, wall_h * 0.55, DARK)       # doorway to the sea
    box(cx - door_side * (base / 2 + 0.08), cy, wz, 0.2, base * 0.2, wall_h * 0.45, DARK)
    for sgn in (-1, 1):
        box(cx, cy + sgn * (base / 2 + 0.08), wz + wall_h * 0.25, base * 0.22, 0.14, wall_h * 0.4, DARK)   # blind niches
    z = box(cx, cy, z, base + 0.7 * u, base + 0.7 * u, 0.35 * u, tone(PALE, 0.05))                          # cornice
    half = base / 2 + 0.35 * u
    for t in range(tiers):
        # each tier = a vertical band with a row of miniature shrines on its ledge, then a steep receding slope
        shrink = 0.14 + 0.02 * t
        band = box(cx, cy, z, half * 2, half * 2, tier_h * 0.45, tone(rng.choice(GRANITE), 0.05))
        top_half = half * (1 - shrink * 1.7)
        slope = frustum(cx, cy, band, half, half, top_half, top_half, tier_h * 0.75, tone(rng.choice(GRANITE), 0.04))
        sh = max(0.55, tier_h * 0.5)
        ledge = half - sh * 0.45
        n_side = 3 if half > 3.2 else 2
        for k in range(n_side + 1):
            o = -ledge + k * 2 * ledge / n_side
            for dx, dy in ((1, o / ledge), (-1, o / ledge), (o / ledge, 1), (o / ledge, -1)):
                mini_shrine(cx + dx * ledge, cy + dy * ledge, band, sh, sh * 1.25)
        z = slope
        half = top_half
        z = box(cx, cy, z, half * 2, half * 2, 0.18, tone(PALE, 0.05))
    # crown: octagonal neck, ribbed dome, kalasa, finial
    z = frustum(cx, cy, z, half * 0.62, half * 0.62, half * 0.55, half * 0.55, 1.1, tone(PALE, 0.04), n=8, rot=math.pi / 8)
    z = frustum(cx, cy, z, half * 0.7, half * 0.7, half * 0.38, half * 0.38, 1.5, tone(rng.choice(GRANITE), 0.04), n=8, rot=math.pi / 8)
    z = frustum(cx, cy, z, half * 0.25, half * 0.25, half * 0.14, half * 0.14, 0.7, tone(PALE, 0.04), n=8)
    z = frustum(cx, cy, z, half * 0.14, half * 0.14, 0.05, 0.05, 0.55, tone(PALE, 0.03), n=8)
    return z


def nandi(cx, cy, z0, yaw):
    """Resting bull, blocky: body, head, hump."""
    c = tone(rng.choice(GRANITE), 0.05)
    cs, sn = math.cos(yaw), math.sin(yaw)

    def loc(dx, dy):
        return cx + dx * cs - dy * sn, cy + dx * sn + dy * cs
    x, y = loc(0, 0)
    rot_box(x, y, z0, 1.15, 0.62, 0.55, yaw, c)
    x, y = loc(0.55, 0)
    rot_box(x, y, z0 + 0.38, 0.45, 0.4, 0.45, yaw, c)
    x, y = loc(-0.18, 0)
    rot_box(x, y, z0 + 0.55, 0.4, 0.4, 0.22, yaw, c)



def gable(cx, cy, z0, sx, sy, h, col=None):
    """Gabled roof prism, ridge along X, sx by sy at the eaves, open underneath. Faces are counter-clockwise seen from outside."""
    b = len(verts)
    x0, x1, y0, y1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2
    verts.extend([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, cy, z0 + h), (x1, cy, z0 + h)])
    c = col or tone(rng.choice(GRANITE), 0.03)
    add_face([b, b + 1, b + 5, b + 4], c)
    add_face([b + 2, b + 3, b + 4, b + 5], c)
    add_face([b + 1, b + 2, b + 5], c)
    add_face([b + 3, b, b + 4], c)
    return z0 + h


def column(cx, cy, z0, r, h, col=None):
    return frustum(cx, cy, z0, r, r, r * 0.88, r * 0.88, h, col, n=8)


def dome(cx, cy, z0, r, col=None, rings=4, n=12):
    """Rounded dome from stacked tapered rings; returns the top z."""
    z = z0
    for i in range(rings):
        a0, a1 = i * (math.pi / 2) / rings, (i + 1) * (math.pi / 2) / rings
        r0, r1 = r * math.cos(a0), max(r * math.cos(a1), r * 0.06)
        z = frustum(cx, cy, z, r0, r0, r1, r1, r * (math.sin(a1) - math.sin(a0)), col, n=n)
    return z


def export(name, out, n_slots=1):
    """Build the mesh from the accumulated faces and write an FBX. Winding is reversed: the FBX axis conversion mirrors Y for Unreal."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], [f[::-1] for f in faces])
    for k in range(max(1, n_slots)):
        mesh.materials.append(bpy.data.materials.new("slot%d" % k))
    for poly, sl in zip(mesh.polygons, fslot):
        poly.material_index = sl
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    uv = mesh.uv_layers.new(name="UVMap")        # box-projected at metric scale: 1 UV unit = 2 m
    S = 0.5
    for poly in mesh.polygons:
        nx, ny, nz = (abs(c) for c in poly.normal)
        for li in poly.loop_indices:
            x, y, z = mesh.vertices[mesh.loops[li].vertex_index].co
            if nz >= nx and nz >= ny:
                uv.data[li].uv = (x * S, y * S)
            elif nx >= ny:
                uv.data[li].uv = (y * S, z * S)
            else:
                uv.data[li].uv = (x * S, z * S)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.fbx(filepath=out, use_selection=True, global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
                             axis_forward="-Y", axis_up="Z", mesh_smooth_type="FACE", add_leaf_bones=False)
    bpy.data.objects.remove(obj)
    bpy.data.meshes.remove(mesh)
    return len(verts), len(faces)
