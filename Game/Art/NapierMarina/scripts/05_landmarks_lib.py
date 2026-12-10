"""Project A - Napier-Marina slice, element 5 (landmarks): shared Blender helpers.

Builds on element 6's helpers (06_buildings_lib.py: MB mesh builder with box-projected metre UVs, NB node builder,
Poly Haven texture paths, element-1 ground height zat).  Adds:
    G            a richer mesh builder (lofts, lathes, extruded polygons, rectilinear frames) on top of MB
    materials    dressed granite ashlar (procedural joints, speckle, monsoon streaks, ground splash), polished black granite,
                 incised-inscription stone (mask from data/05_landmarks/text), lime plaster, lawn, pavers, metals, glass
    text_plane   a quad with 0..1 UVs carrying an inscription material
Axis convention (every element): Blender metres, X east, Y north, Z up, origin = SW corner of the slice.
Landmark local frame: origin at the monument / building centre on its base level, front faces -Y.
"""
import importlib.util
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("e6lib", os.path.join(HERE, "06_buildings_lib.py"))
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)
ART, TEX = L.ART, L.TEX
D5 = os.path.join(ART, "data", "05_landmarks")
TXT = os.path.join(D5, "text")
NB, srgb, ph = L.NB, L.srgb, L.ph


# ============================================================================ geometry
class G(L.MB):
    def quad(self, a, b, c, d, mat):
        self.face([a, b, c, d], mat)

    def ring_strip(self, r0, r1, mat, closed=True):
        """connect two rings (same point count) with quads"""
        n = len(r0)
        for k in range(n if closed else n - 1):
            j = (k + 1) % n
            self.face([r0[k], r0[j], r1[j], r1[k]], mat)

    def loft(self, rings, mat, cap0=True, cap1=True, closed=True):
        for a, b in zip(rings[:-1], rings[1:]):
            self.ring_strip(a, b, mat, closed)
        if cap0:
            self.face(list(reversed(rings[0])), mat)
        if cap1:
            self.face(list(rings[-1]), mat)

    def lathe(self, prof, mat, n=32, cx=0.0, cy=0.0, a0=0.0, cap_top=True, cap_bot=False, lobes=0, lobe_amp=0.0):
        """revolve a (r, z) profile (bottom to top) around the z axis; lobes > 0 scallops the radius (fluted domes)"""
        rings = []
        for r, z in prof:
            ring = []
            for k in range(n):
                t = a0 + 2 * math.pi * k / n
                rr = r * (1.0 - lobe_amp * (0.5 - 0.5 * math.cos(lobes * t))) if lobes else r
                ring.append((cx + rr * math.cos(t), cy + rr * math.sin(t), z))
            rings.append(ring)
        for a, b in zip(rings[:-1], rings[1:]):
            self.ring_strip(a, b, mat)
        if cap_bot and prof[0][0] > 1e-4:
            self.face(list(reversed(rings[0])), mat)
        if cap_top and prof[-1][0] > 1e-4:
            self.face(rings[-1], mat)

    def sq_ring(self, hw, z, cx=0.0, cy=0.0, hy=None):
        hy = hw if hy is None else hy
        return [(cx - hw, cy - hy, z), (cx + hw, cy - hy, z), (cx + hw, cy + hy, z), (cx - hw, cy + hy, z)]

    def sq_stack(self, prof, mat, cx=0.0, cy=0.0, cap0=True, cap1=True, aspect=1.0):
        """square (or rectangular, aspect = hy / hx) mouldings: profile of (half width, z) bottom to top"""
        rings = [self.sq_ring(hw, z, cx, cy, hw * aspect) for hw, z in prof]
        self.loft(rings, mat, cap0, cap1)

    def poly_prism(self, pts, z0, z1, mat, top_mat=None, bot=False, side_mat=None):
        """2D polygon (ccw) extruded from z0 to z1"""
        n = len(pts)
        lo = [(x, y, z0) for x, y in pts]
        hi = [(x, y, z1) for x, y in pts]
        for k in range(n):
            j = (k + 1) % n
            self.face([lo[k], lo[j], hi[j], hi[k]], side_mat or mat)
        self.face(hi, top_mat or mat)
        if bot:
            self.face(list(reversed(lo)), mat)

    def oriented_box(self, c, ax, ay, hx, hy, z0, z1, mat, skip=()):
        """box centred at c (x, y) with unit axes ax, ay (2D) and half sizes"""
        cx, cy = c
        if ax[0] * ay[1] - ax[1] * ay[0] < 0:                    # left-handed axes: flip ay so faces stay outward
            ay = (-ay[0], -ay[1])
        P = []
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            P.append((cx + sx * hx * ax[0] + sy * hy * ay[0], cy + sx * hx * ax[1] + sy * hy * ay[1]))
        lo = [(x, y, z0) for x, y in P]
        hi = [(x, y, z1) for x, y in P]
        names = "yXYx"
        for k in range(4):
            if names[k] in skip:
                continue
            j = (k + 1) % 4
            self.face([lo[k], lo[j], hi[j], hi[k]], mat)
        if "Z" not in skip:
            self.face(hi, mat)
        if "z" not in skip:
            self.face(list(reversed(lo)), mat)


def offset_rect_poly(pts, d):
    """offset a rectilinear (90-degree corners) ccw polygon outward by d (negative = inward)"""
    n = len(pts)
    out = []
    for k in range(n):
        p0, p1, p2 = Vector(pts[k - 1]), Vector(pts[k]), Vector(pts[(k + 1) % n])
        e0 = (p1 - p0).normalized()
        e1 = (p2 - p1).normalized()
        n0 = Vector((e0.y, -e0.x))
        n1 = Vector((e1.y, -e1.x))
        m = n0 + n1
        # 90-degree corner: offset along both normals
        out.append((p1.x + d * m.x, p1.y + d * m.y))
    return out


def poly_area(pts):
    return 0.5 * sum(pts[k - 1][0] * pts[k][1] - pts[k][0] * pts[k - 1][1] for k in range(len(pts)))


class PolyTest:
    """point-in-polygon (even-odd ray casting, numpy); Blender's Python has no matplotlib / shapely"""

    def __init__(self, ring):
        import numpy as np
        self.np = np
        r = np.asarray(ring, float)
        self.a = r
        self.b = np.roll(r, -1, axis=0)

    def contains_points(self, P):
        np = self.np
        P = np.asarray(P, float)
        x, y = P[:, 0:1], P[:, 1:2]
        ax, ay, bx, by = self.a[:, 0], self.a[:, 1], self.b[:, 0], self.b[:, 1]
        cond = (ay > y) != (by > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = ax + (y - ay) * (bx - ax) / (by - ay)
        return ((cond & (x < xi)).sum(1) % 2) == 1

    def contains_point(self, p):
        return bool(self.contains_points([p])[0])


class Face:
    """an (optionally tapered) planar face of a square shaft: maps face coords (u across, v up the slope, w out) to 3D.
    side: 0 front (-y), 1 right (+x), 2 back (+y), 3 left (-x); half widths hw0 at z0 and hw1 at z1."""

    def __init__(self, side, hw0, hw1, z0, z1):
        self.side, self.hw0, self.hw1, self.z0, self.z1 = side, hw0, hw1, z0, z1
        a = -math.pi / 2 + side * math.pi / 2           # outward normal angle in plan
        self.n2 = Vector((math.cos(a), math.sin(a)))
        self.t2 = Vector((-self.n2.y, self.n2.x))      # u direction (left to right seen from outside)
        self.h = z1 - z0
        self.k = (hw1 - hw0) / self.h                  # inward run per metre of height (negative = taper)

    def hw(self, z):
        return self.hw0 + self.k * (z - self.z0)

    def p(self, u, z, w=0.0):
        """point on the face plane at across-position u, height z, offset w along the (tilted) outward normal"""
        d = self.hw(z)
        base = self.n2 * d + self.t2 * u
        slope = math.atan(-self.k)                     # face leans inward by this angle
        nx = self.n2 * math.cos(slope)
        nz = math.sin(slope)
        return (base.x + nx.x * w, base.y + nx.y * w, z + nz * w)

    def poly(self, g, pts, w0, w1, mat, side_mat=None, cap=True):
        """extrude a face-plane polygon (u, z) ccw seen from outside, from offset w0 to w1"""
        lo = [self.p(u, z, w0) for u, z in pts]
        hi = [self.p(u, z, w1) for u, z in pts]
        n = len(pts)
        for k in range(n):
            j = (k + 1) % n
            g.face([lo[k], lo[j], hi[j], hi[k]], side_mat or mat)
        if cap:
            g.face(hi, mat)

    def frame(self, g, pts, width, w0, w1, mat):
        """raised rectilinear frame around a panel outline: outer = pts offset by width, inner = pts"""
        outer = offset_rect_poly(pts, width)
        inner = pts
        n = len(pts)
        O = [self.p(u, z, w1) for u, z in outer]
        I = [self.p(u, z, w1) for u, z in inner]
        Ob = [self.p(u, z, w0) for u, z in outer]
        Ib = [self.p(u, z, w0) for u, z in inner]
        for k in range(n):
            j = (k + 1) % n
            g.face([O[k], O[j], I[j], I[k]], mat)           # top surface of the frame
            g.face([Ob[k], Ob[j], O[j], O[k]], mat)         # outer side
            g.face([I[k], I[j], Ib[j], Ib[k]], mat)         # inner side (reveal)


def stepped_panel(hw, z0, z1, steps_top=(), steps_bot=()):
    """rectilinear panel outline (u, z) ccw: rectangle [-hw, hw] x [z0, z1] with a stepped central head on top
    (steps_top: list of (half width, rise), widest first) and optional stepped foot (steps_bot)"""
    pts = [(-hw, z0)]
    zb = z0
    for sw, rise in steps_bot:
        pass
    # bottom edge (left to right), with stepped foot going down
    bot = [(-hw, z0)]
    zz = z0
    for sw, drop in steps_bot:
        bot += [(-sw, zz), (-sw, zz - drop)]
        zz -= drop
    for sw, drop in reversed(steps_bot):
        bot += [(sw, zz), (sw, zz + drop)]
        zz += drop
    bot.append((hw, z0))
    top = [(hw, z1)]
    zz = z1
    for sw, rise in steps_top:
        top += [(sw, zz), (sw, zz + rise)]
        zz += rise
    for sw, rise in reversed(steps_top):
        top += [(-sw, zz), (-sw, zz - rise)]
        zz -= rise
    top.append((-hw, z1))
    pts = bot + top
    clean = []
    for p in pts:
        if not clean or (abs(p[0] - clean[-1][0]) > 1e-6 or abs(p[1] - clean[-1][1]) > 1e-6):
            clean.append(p)
    if abs(clean[0][0] - clean[-1][0]) < 1e-6 and abs(clean[0][1] - clean[-1][1]) < 1e-6:
        clean.pop()
    return clean


# ============================================================================ objects
def new_obj(name, me, coll, loc=(0, 0, 0), rot_z=0.0):
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.rotation_euler = (0, 0, rot_z)
    coll.objects.link(ob)
    return ob


def text_plane(name, mat, corners, coll, parent=None):
    """quad with UV (0,0) (1,0) (1,1) (0,1) on corners bl, br, tr, tl"""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [bm.verts.new(c) for c in corners]
    f = bm.faces.new(vs)
    uv = bm.loops.layers.uv.new("UVMap")
    for lp, t in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        lp[uv].uv = t
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


# ============================================================================ materials
def _stone_core(b, base_rgb, speck=0.12, block=(1.10, 0.55), mortar=0.004, joint_dark=0.55, var=0.10,
                streaks=0.35, ground_grime=0.6, rough=0.62, coord="UV", joints=True, z_ground=0.0, scale_uv=1.0):
    """returns (colour socket, roughness socket, height socket) of weathered dressed stone.
    coord 'UV' = MB box-projected metre UVs; 'OBJ' = object coordinates (text planes)."""
    tc = b.node("ShaderNodeTexCoord")
    uvv = b.vscale(tc.outputs["UV"], scale_uv) if coord == "UV" else tc.outputs["Object"]
    obj = tc.outputs["Object"]
    base = srgb(base_rgb)
    # per-block tone (brick texture: random shade per block between colour 1 and 2)
    if joints:
        br = b.node("ShaderNodeTexBrick", offset=0.5, offset_frequency=2, squash=1.0, squash_frequency=2)
        br.inputs["Color1"].default_value = (*[c * (1 + var) for c in base], 1)
        br.inputs["Color2"].default_value = (*[c * (1 - var) for c in base], 1)
        br.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1)
        br.inputs["Scale"].default_value = 1.0
        br.inputs["Mortar Size"].default_value = mortar
        br.inputs["Mortar Smooth"].default_value = 0.3
        br.inputs["Bias"].default_value = 0.0
        br.inputs["Brick Width"].default_value = block[0]
        br.inputs["Row Height"].default_value = block[1]
        b.link(uvv, br.inputs["Vector"])
        tone = br.outputs["Color"]
        jmask = b.math("SUBTRACT", 1.0, br.outputs["Fac"])                     # 1 on stone, 0 in joints
    else:
        tone = (*base, 1)
        jmask = 1.0
    # granite speckle: fine voronoi + noise
    vor = b.node("ShaderNodeTexVoronoi", feature="F1")
    vor.inputs["Scale"].default_value = 260.0
    b.link(obj, vor.inputs["Vector"])
    sp = b.ss(0.0, 0.35, vor.outputs["Distance"])
    n1 = b.noise(obj, 38.0, 3.0, 0.6)
    spk = b.math("MULTIPLY", b.math("ADD", b.math("MULTIPLY", sp, 0.6), b.math("MULTIPLY", n1.outputs["Fac"], 0.8)), 1.0)
    col = b.mix(speck, tone, b.mix(spk, (0.12, 0.12, 0.12, 1), (1.0, 1.0, 1.0, 1), "MIX"), "OVERLAY")
    # large-scale mottling
    n2 = b.noise(obj, 0.7, 4.0, 0.6)
    col = b.mix(0.18, col, b.mix(n2.outputs["Fac"], (0.55, 0.55, 0.55, 1), (1.0, 1.0, 1.0, 1)), "MULTIPLY")
    # monsoon streaks: noise stretched along z
    sv = b.node("ShaderNodeMapping")
    sv.inputs["Scale"].default_value = (5.0, 5.0, 0.18)
    b.link(obj, sv.inputs["Vector"])
    n3 = b.noise(sv.outputs[0], 3.0, 5.0, 0.65)
    st = b.math("MULTIPLY", b.ss(0.52, 0.78, n3.outputs["Fac"]), streaks)
    col = b.mix(st, col, (0.20, 0.20, 0.19, 1), "MULTIPLY")
    # ground splash / grime near the base
    sep = b.node("ShaderNodeSeparateXYZ")
    b.link(obj, sep.inputs[0])
    gz = b.math("MULTIPLY", b.ss(z_ground + 0.9, z_ground, sep.outputs["Z"]), ground_grime)
    n4 = b.noise(obj, 6.0, 4.0, 0.7)
    gz = b.math("MULTIPLY", gz, b.ss(0.3, 0.7, n4.outputs["Fac"]))
    col = b.mix(gz, col, (0.33, 0.31, 0.27, 1), "MULTIPLY")
    # joints darker
    col = b.mix(b.math("SUBTRACT", 1.0, jmask) if joints else 0.0, col, b.mix(joint_dark, col, (0.05, 0.05, 0.05, 1)))
    rgh = b.math("ADD", rough, b.math("MULTIPLY", n1.outputs["Fac"], 0.12))
    rgh = b.math("ADD", rgh, b.math("MULTIPLY", st, -0.15))
    height = b.math("ADD", b.math("MULTIPLY", jmask, 1.0) if joints else 1.0, b.math("MULTIPLY", n1.outputs["Fac"], 0.06))
    return col, rgh, height


def granite(name, base_rgb=(0.66, 0.64, 0.60), **kw):
    m = bpy.data.materials.new(name)
    b = NB(m)
    col, rgh, h = _stone_core(b, base_rgb, **kw)
    bump = b.node("ShaderNodeBump", in_Strength=0.55, in_Distance=0.004)
    b.link(h, bump.inputs["Height"])
    b.out(b.bsdf(col, rgh, bump.outputs["Normal"]).outputs[0])
    return m


def inscription(name, mask, base_rgb=(0.66, 0.64, 0.60), fill=(0.10, 0.10, 0.10), **kw):
    """stone with incised letters: mask (white letters) on UV 0..1; stone pattern on object coords (no joints)"""
    m = bpy.data.materials.new(name)
    b = NB(m)
    col, rgh, h = _stone_core(b, base_rgb, coord="OBJ", joints=False, **kw)
    tc = b.node("ShaderNodeTexCoord")
    t = b.tex(os.path.join(TXT, mask + ".png"), tc.outputs["UV"], colour=False)
    t.interpolation = "Cubic"
    t.extension = "CLIP"
    sep = b.node("ShaderNodeSeparateColor")
    b.link(t.outputs["Color"], sep.inputs[0])
    mk = sep.outputs[0]
    col = b.mix(b.math("MULTIPLY", mk, 0.92), col, (*srgb(fill), 1))
    bump = b.node("ShaderNodeBump", in_Strength=0.9, in_Distance=0.006)
    b.link(b.math("SUBTRACT", h, b.math("MULTIPLY", mk, 1.0)), bump.inputs["Height"])
    b.out(b.bsdf(col, b.math("ADD", rgh, b.math("MULTIPLY", mk, 0.15)), bump.outputs["Normal"]).outputs[0])
    m.blend_method = "OPAQUE" if hasattr(m, "blend_method") else None
    return m


def polished_black(name, base=(0.035, 0.035, 0.038), rough=0.16, worn=0.35):
    """polished black granite (steps, columns): mirror-ish with feldspar flecks and foot-worn dull patches"""
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.node("ShaderNodeTexCoord")
    obj = tc.outputs["Object"]
    vor = b.node("ShaderNodeTexVoronoi", feature="F1")
    vor.inputs["Scale"].default_value = 140.0
    b.link(obj, vor.inputs["Vector"])
    fl = b.math("MULTIPLY", b.ss(0.0, 0.2, vor.outputs["Distance"]), -1.0)
    fl = b.math("ADD", fl, 1.0)
    col = b.mix(b.math("MULTIPLY", fl, 0.35), (*base, 1), (0.28, 0.28, 0.30, 1))
    n = b.noise(obj, 1.2, 5.0, 0.6)
    wr = b.math("MULTIPLY", b.ss(0.45, 0.75, n.outputs["Fac"]), worn)
    col = b.mix(wr, col, (0.09, 0.09, 0.09, 1))
    rg = b.math("ADD", rough, b.math("MULTIPLY", wr, 0.45))
    bump = b.node("ShaderNodeBump", in_Strength=0.05, in_Distance=0.002)
    b.link(n.outputs["Fac"], bump.inputs["Height"])
    b.out(b.bsdf(col, rg, bump.outputs["Normal"], spec=0.6).outputs[0])
    return m


def textured(name, tex, size, tint=(1, 1, 1), **kw):
    return L.textured(name, tex, size, tint, **kw)


def flat(name, col, rough=0.5, metal=0.0, **kw):
    return L.flat(name, col, rough, metal, **kw)


def frosted_globe(name, emit=0.0):
    m = bpy.data.materials.new(name)
    b = NB(m)
    bs = b.bsdf((0.93, 0.93, 0.92, 1), 0.35, spec=0.5)
    bs.inputs["Subsurface Weight"].default_value = 0.6
    bs.inputs["Subsurface Radius"].default_value = (0.2, 0.2, 0.2)
    if emit:
        bs.inputs["Emission Color"].default_value = (1.0, 0.92, 0.8, 1)
        bs.inputs["Emission Strength"].default_value = emit
    b.out(bs.outputs[0])
    return m


def lawn(name):
    """mown lawn: Poly Haven leafy_grass shifted green, darker in clump noise"""
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.node("ShaderNodeTexCoord")
    uv = b.vscale(tc.outputs["UV"], 1 / 2.2)
    d = b.tex(ph("leafy_grass", "diff"), uv)
    nr = b.tex(ph("leafy_grass", "nor_gl"), uv, colour=False)
    hs = b.node("ShaderNodeHueSaturation")
    hs.inputs["Hue"].default_value = 0.585
    hs.inputs["Saturation"].default_value = 1.25
    hs.inputs["Value"].default_value = 0.62
    b.link(d.outputs["Color"], hs.inputs["Color"])
    n = b.noise(tc.outputs["Object"], 0.35, 4.0, 0.6)
    col = b.mix(b.math("MULTIPLY", b.ss(0.4, 0.7, n.outputs["Fac"]), 0.35), hs.outputs[0], (0.28, 0.30, 0.12, 1), "MULTIPLY")
    b.out(b.bsdf(col, 0.85, b.normal_map(nr.outputs["Color"], 0.8)).outputs[0])
    return m


def ph_source(asset, parent_coll, scale=1.0, keep=None):
    """append a Poly Haven model (LOD0 only) into a hidden collection; instance offset = bottom centre"""
    path = os.path.join(L.PHM, asset, f"{asset}_2k.blend")
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if not any(t in n for t in ("LOD1", "LOD2", "LOD3", "LOD4"))
                       and (keep is None or keep(n))]
    c = bpy.data.collections.new("SRC5_" + asset)
    parent_coll.children.link(c)
    obs = [o for o in dst.objects if o is not None]
    for o in obs:
        c.objects.link(o)
        if o.parent is None and scale != 1.0:
            o.matrix_basis = Matrix.Scale(scale, 4) @ o.matrix_basis
    pts = []
    for o in obs:
        if o.type == "MESH":
            mw = o.matrix_basis if o.parent is None else o.parent.matrix_basis @ o.matrix_parent_inverse @ o.matrix_basis
            pts += [mw @ Vector(v) for v in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c.instance_offset = ((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z)
    c["dims"] = list(mx - mn)
    return c


def hedge_material(name):
    """clipped hedge (Duranta / Ixora): small-leaf clusters from voronoi cells, dark interior gaps, sun-bleached tips"""
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.node("ShaderNodeTexCoord")
    obj = tc.outputs["Object"]
    v1 = b.node("ShaderNodeTexVoronoi", feature="F1")
    v1.inputs["Scale"].default_value = 34.0
    v1.inputs["Randomness"].default_value = 1.0
    b.link(obj, v1.inputs["Vector"])
    v2 = b.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
    v2.inputs["Scale"].default_value = 34.0
    b.link(obj, v2.inputs["Vector"])
    leaf = b.ss(0.0, 0.10, v2.outputs["Distance"])                 # 0 at leaf edges (gaps), 1 inside a leaf
    n = b.noise(obj, 2.5, 4.0, 0.6)
    tone = b.mix(v1.outputs["Distance"], (0.035, 0.085, 0.020, 1), (0.10, 0.20, 0.045, 1))
    tone = b.mix(b.math("MULTIPLY", n.outputs["Fac"], 0.6), tone, (0.16, 0.24, 0.06, 1))
    col = b.mix(leaf, (0.008, 0.015, 0.006, 1), tone)
    bump = b.node("ShaderNodeBump", in_Strength=0.8, in_Distance=0.02)
    b.link(b.math("ADD", leaf, b.math("MULTIPLY", n.outputs["Fac"], 0.5)), bump.inputs["Height"])
    bs = b.bsdf(col, 0.55, bump.outputs["Normal"], spec=0.35)
    bs.inputs["Subsurface Weight"].default_value = 0.0
    bs.inputs["Transmission Weight"].default_value = 0.0
    b.out(bs.outputs[0])
    return m


def hedge(name, pts2d, zfun, coll, mat, w=0.70, h=0.78, closed=False, seed=0):
    """clipped hedge along a 2D polyline: rounded section swept every ~0.2 m, displaced (cloud noise) and kept as
    geometry so it exports to Unreal as is"""
    import numpy as np
    P = [np.asarray(p, float) for p in pts2d]
    # resample to 0.2 m
    seg = [0.0]
    for a, b_ in zip(P[:-1], P[1:]):
        seg.append(seg[-1] + float(np.linalg.norm(b_ - a)))
    tot = seg[-1]
    if tot < 0.3:
        return None
    ss = np.linspace(0, tot, max(int(tot / 0.2), 2))
    xs = np.interp(ss, seg, [p[0] for p in P])
    ys = np.interp(ss, seg, [p[1] for p in P])
    sec = []
    nsec = 12
    for k in range(nsec + 1):
        t = k / nsec                                   # 0..1 over the top, from left foot to right foot
        a = math.pi * t
        sx = -math.cos(a) * w / 2
        sz = (h - 0.18) * min(1.0, 1.6 * math.sin(a)) + 0.18 * math.sin(a) ** 6 if 0 < k < nsec else 0.0
        sz = max(sz, 0.0)
        if k in (0, nsec):
            sz = -0.05
        sec.append((sx, sz))
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rows = []
    for i in range(len(ss)):
        i0, i1 = max(i - 1, 0), min(i + 1, len(ss) - 1)
        tx, ty = xs[i1] - xs[i0], ys[i1] - ys[i0]
        ln = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / ln, tx / ln
        z0 = zfun(xs[i], ys[i])
        taper = min(1.0, ss[i] / 0.35, (tot - ss[i]) / 0.35) if not closed else 1.0
        taper = 0.55 + 0.45 * taper
        rows.append([bm.verts.new((xs[i] + nx * sx * taper, ys[i] + ny * sx * taper, z0 + sz * taper)) for sx, sz in sec])
    for a, b_ in zip(rows[:-1], rows[1:]):
        for k in range(nsec):
            bm.faces.new((a[k], a[k + 1], b_[k + 1], b_[k]))
    if not closed:
        for r_ in (rows[0], rows[-1]):
            try:
                f = bm.faces.new(r_ if r_ is rows[-1] else list(reversed(r_)))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    tx = bpy.data.textures.new(name + "_disp", "CLOUDS")
    tx.noise_scale = 0.18
    tx.noise_depth = 3
    md = ob.modifiers.new("disp", "DISPLACE")
    md.texture = tx
    md.texture_coords = "GLOBAL"
    md.strength = 0.07
    md.mid_level = 0.5
    for p in me.polygons:
        p.use_smooth = True
    return ob


# ============================================================================ facades with arched openings (Senate House, Chepauk)
class Fa:
    """vertical facade plane: origin o (x, y), u = unit 2D direction to the viewer's right seen from outside,
    outward normal n = (u.y, -u.x); p(u, z, w) maps facade coords to 3D (w > 0 = in front of the wall face)"""

    def __init__(self, o, u):
        self.o = Vector((o[0], o[1]))
        self.u = Vector(u).normalized()
        self.n = Vector((self.u.y, -self.u.x))

    def p(self, u, z, w=0.0):
        q = self.o + self.u * u + self.n * w
        return (q.x, q.y, z)


def horseshoe(cu, w, zb, zs, alpha=0.30, point=0.10, n=22):
    """ccw opening loop (facade coords): jambs from zb to the springing zs, horseshoe arc (radius w/2 / cos(alpha), bulging
    past the jambs) with a slight point at the crown"""
    R = (w / 2) / math.cos(alpha)
    zc = zs + R * math.sin(alpha)
    loop = [(cu - w / 2, zb), (cu + w / 2, zb), (cu + w / 2, zs)]
    for k in range(1, n):
        t = -alpha + (math.pi + 2 * alpha) * k / n
        s = math.sin(t)
        loop.append((cu + R * math.cos(t), zc + R * s + point * R * max(s, 0.0) ** 10))
    loop.append((cu - w / 2, zs))
    return loop


def arch_top(w, zs, alpha=0.30, point=0.10):
    R = (w / 2) / math.cos(alpha)
    return zs + R * math.sin(alpha) + R * (1 + point)


def _ray_rect(c, p, r):
    """intersection of the ray c->p with the rectangle r = (ua, ub, za, zb); returns (point, perimeter param)"""
    ua, ub, za, zb = r
    dx, dz = p[0] - c[0], p[1] - c[1]
    ts = []
    if dx > 1e-9:
        ts.append(((ub - c[0]) / dx, 1))
    if dx < -1e-9:
        ts.append(((ua - c[0]) / dx, 3))
    if dz > 1e-9:
        ts.append(((zb - c[1]) / dz, 2))
    if dz < -1e-9:
        ts.append(((za - c[1]) / dz, 0))
    t, edge = min(ts)
    q = (min(max(c[0] + dx * t, ua), ub), min(max(c[1] + dz * t, za), zb))
    W, H = ub - ua, zb - za
    s = [q[0] - ua, W + q[1] - za, W + H + ub - q[0], 2 * W + H + zb - q[1]][edge]
    return q, s


def bay(g, fa, ua, ub, za, zb, t, mat, loop=None, kind="through", depth=None, back_mat=None, rev_mat=None, cen=None,
        top=True):
    """one wall bay (front face at w=0, back face at w=-t) with an optional opening.
    kind: 'through' (reveal through the wall), 'recess' (reveal to -depth, back panel = the loop, back_mat),
    'window' (reveal to -depth, glazed back panel)"""
    rev_mat = rev_mat or mat
    if loop is None:
        g.face([fa.p(ua, za), fa.p(ub, za), fa.p(ub, zb), fa.p(ua, zb)], mat)
        g.face([fa.p(ua, za, -t), fa.p(ua, zb, -t), fa.p(ub, zb, -t), fa.p(ub, za, -t)], mat)
        if top:
            g.face([fa.p(ua, zb), fa.p(ub, zb), fa.p(ub, zb, -t), fa.p(ua, zb, -t)], mat)
        return
    W, H = ub - ua, zb - za
    corners = [(0.0, (ua, za)), (W, (ub, za)), (W + H, (ub, zb)), (2 * W + H, (ua, zb))]
    xs = [p[0] for p in loop]
    c = cen or ((min(xs) + max(xs)) / 2, (min(p[1] for p in loop) + max(p[1] for p in loop)) / 2)
    B = [_ray_rect(c, p, (ua, ub, za, zb)) for p in loop]
    P = 2 * W + 2 * H
    n = len(loop)
    for ww, sgn in ((0.0, 1), (-t if kind == "through" else -t, -1)):
        if kind != "through" and ww != 0.0 and (depth or 0.3) < t:
            # back face of a recessed bay: plain (the recess does not reach the back); deeper recesses get a framed hole
            g.face([fa.p(ua, za, -t), fa.p(ua, zb, -t), fa.p(ub, zb, -t), fa.p(ub, za, -t)], mat)
            continue
        for i in range(n):
            j = (i + 1) % n
            (bi, si), (bj, sj) = B[i], B[j]
            extra = []
            s_end = sj if sj >= si - 1e-9 else sj + P
            for sc, cp in corners + [(cc + P, cp) for cc, cp in corners]:
                if si + 1e-9 < sc < s_end - 1e-9:
                    extra.append(cp)
            poly = [bi] + extra + [bj, loop[j], loop[i]]
            clean = []
            for q in poly:
                if not clean or abs(q[0] - clean[-1][0]) + abs(q[1] - clean[-1][1]) > 1e-7:
                    clean.append(q)
            if len(clean) > 2 and abs(clean[0][0] - clean[-1][0]) + abs(clean[0][1] - clean[-1][1]) < 1e-7:
                clean.pop()
            if len(clean) < 3:
                continue
            pts = [fa.p(u, z, ww) for u, z in clean]
            g.face(pts if sgn > 0 else list(reversed(pts)), mat)
    d = t if kind == "through" else (depth or 0.3)
    for i in range(n):
        j = (i + 1) % n
        if abs(loop[i][1] - za) < 1e-6 and abs(loop[j][1] - za) < 1e-6:
            continue                                     # threshold of a door / arch reaching the bay bottom
        a, b_ = loop[i], loop[j]
        g.face([fa.p(a[0], a[1], 0.0), fa.p(a[0], a[1], -d), fa.p(b_[0], b_[1], -d), fa.p(b_[0], b_[1], 0.0)], rev_mat)
    if kind != "through":
        g.face([fa.p(u, z, -d) for u, z in loop], back_mat or mat)
    if top:
        g.face([fa.p(ua, zb), fa.p(ub, zb), fa.p(ub, zb, -t), fa.p(ua, zb, -t)], mat)


def voussoirs(g, fa, cu, w, zs, mats, alpha=0.30, point=0.10, width=0.55, n=17, proud=0.05, w0=0.0):
    """polychrome voussoir ring outside a horseshoe arch, alternating materials, standing proud of the wall"""
    R = (w / 2) / math.cos(alpha)
    zc = zs + R * math.sin(alpha)

    def pt(r, t):
        s = math.sin(t)
        return (cu + r * math.cos(t), zc + r * s + point * r * max(s, 0.0) ** 10)
    for k in range(n):
        t0 = -alpha + (math.pi + 2 * alpha) * k / n
        t1 = -alpha + (math.pi + 2 * alpha) * (k + 1) / n
        quad = [pt(R + width, t0), pt(R + width, t1), pt(R, t1), pt(R, t0)]
        quad = list(reversed(quad))
        lo = [fa.p(u, z, w0) for u, z in quad]
        hi = [fa.p(u, z, w0 + proud) for u, z in quad]
        m = mats[k % len(mats)]
        for i in range(4):
            j = (i + 1) % 4
            g.face([lo[i], lo[j], hi[j], hi[i]], m)
        g.face(hi, m)


def band(g, fa, ua, ub, z0, z1, proud, mat, w0=0.0):
    """projecting horizontal band / cornice course on a facade"""
    q = [(ua, z0), (ub, z0), (ub, z1), (ua, z1)]
    lo = [fa.p(u, z, w0) for u, z in q]
    hi = [fa.p(u, z, w0 + proud) for u, z in q]
    for i in range(4):
        j = (i + 1) % 4
        g.face([lo[i], lo[j], hi[j], hi[i]], mat)
    g.face(hi, mat)


def merlons(g, fa, ua, ub, z, mat, pitch=0.62, h=0.78, depth=0.22, w0=-0.11):
    """Mughal stepped merlons (kanguras) along a parapet top"""
    n = max(int((ub - ua) / pitch), 1)
    pw = (ub - ua) / n
    for k in range(n):
        c = ua + pw * (k + 0.5)
        a = pw * 0.42
        prof = [(c - a, z), (c + a, z), (c + a, z + h * 0.38), (c + a * 0.62, z + h * 0.38), (c + a * 0.62, z + h * 0.68),
                (c + a * 0.25, z + h * 0.68), (c, z + h), (c - a * 0.25, z + h * 0.68), (c - a * 0.62, z + h * 0.68),
                (c - a * 0.62, z + h * 0.38), (c - a, z + h * 0.38)]
        lo = [fa.p(u, zz, w0) for u, zz in prof]
        hi = [fa.p(u, zz, w0 + depth) for u, zz in prof]
        for i in range(len(prof)):
            j = (i + 1) % len(prof)
            g.face([lo[i], lo[j], hi[j], hi[i]], mat)
        g.face(hi, mat)
        g.face(list(reversed(lo)), mat)


def onion(r, z0, h, neck=0.92, bulge=1.10, n=22):
    """onion-dome (r, z) profile, bottom to top (open at the tip)"""
    prof = []
    for k in range(n + 1):
        t = k / n
        if t < 0.45:
            rr = r * (neck + (bulge - neck) * math.sin(t / 0.45 * math.pi / 2))
        else:
            tt = (t - 0.45) / 0.55
            rr = r * bulge * math.cos(tt * math.pi / 2) ** 0.9
        prof.append((max(rr, 0.02), z0 + h * t))
    return prof


def stripes_material(name, c1, c2, period=0.36, axis="Z"):
    """alternating horizontal bands (striped arch recesses): object-space z, slightly rough lime wash"""
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.node("ShaderNodeTexCoord")
    sep = b.node("ShaderNodeSeparateXYZ")
    b.link(tc.outputs["Object"], sep.inputs[0])
    s = b.math("FRACT", b.math("DIVIDE", sep.outputs[axis], period))
    band_ = b.ss(0.47, 0.53, s)
    n = b.noise(tc.outputs["Object"], 3.0, 4.0, 0.6)
    col = b.mix(band_, (*srgb(c1), 1), (*srgb(c2), 1))
    col = b.mix(b.math("MULTIPLY", n.outputs["Fac"], 0.35), col, (0.45, 0.40, 0.35, 1), "MULTIPLY")
    b.out(b.bsdf(col, 0.8).outputs[0])
    return m


def chevron_tiles(name, cols, n_around=48, rows=0.42):
    """glazed dome tiles in chevron bands (Senate House domes): cylindrical object coords; cols = 3 sRGB colours"""
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.node("ShaderNodeTexCoord")
    sep = b.node("ShaderNodeSeparateXYZ")
    b.link(tc.outputs["Object"], sep.inputs[0])
    ang = b.node("ShaderNodeMath")
    ang.operation = "ARCTAN2"
    b.link(sep.outputs["Y"], ang.inputs[0])
    b.link(sep.outputs["X"], ang.inputs[1])
    a = b.math("MULTIPLY", ang.outputs[0], n_around / (2 * math.pi))
    tri = b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", a), 0.5))          # 0..0.5 zigzag
    v = b.math("ADD", b.math("DIVIDE", sep.outputs["Z"], rows), b.math("MULTIPLY", tri, 1.2))
    k = b.math("FRACT", b.math("DIVIDE", v, 3.0))
    c = b.mix(b.ss(0.32, 0.34, k), (*srgb(cols[0]), 1), (*srgb(cols[1]), 1))
    c = b.mix(b.ss(0.65, 0.67, k), c, (*srgb(cols[2]), 1))
    grout = b.ss(0.0, 0.06, b.math("ABSOLUTE", b.math("SUBTRACT", b.math("FRACT", v), 0.5)))
    n = b.noise(tc.outputs["Object"], 4.0, 4.0, 0.6)
    c = b.mix(b.math("MULTIPLY", n.outputs["Fac"], 0.3), c, (0.35, 0.33, 0.30, 1), "MULTIPLY")
    bump = b.node("ShaderNodeBump", in_Strength=0.3, in_Distance=0.01)
    b.link(grout, bump.inputs["Height"])
    b.out(b.bsdf(c, 0.38, bump.outputs["Normal"], spec=0.6).outputs[0])
    return m


def roof_tiles(name, col=(0.52, 0.22, 0.13)):
    """Mangalore clay tiles: courses along the slope (UV z) with overlap shading, sun-faded and lichen-dark patches"""
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.node("ShaderNodeTexCoord")
    br = b.node("ShaderNodeTexBrick", offset=0.5, offset_frequency=2)
    br.inputs["Color1"].default_value = (*srgb(col), 1)
    br.inputs["Color2"].default_value = (*[c * 0.8 for c in srgb(col)], 1)
    br.inputs["Mortar"].default_value = (0.05, 0.03, 0.02, 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.012
    br.inputs["Brick Width"].default_value = 0.26
    br.inputs["Row Height"].default_value = 0.36
    b.link(tc.outputs["UV"], br.inputs["Vector"])
    n = b.noise(tc.outputs["Object"], 0.4, 5.0, 0.65)
    c = b.mix(b.math("MULTIPLY", b.ss(0.5, 0.8, n.outputs["Fac"]), 0.6), br.outputs["Color"], (0.12, 0.10, 0.08, 1), "MULTIPLY")
    bump = b.node("ShaderNodeBump", in_Strength=0.6, in_Distance=0.03)
    b.link(br.outputs["Fac"], bump.inputs["Height"])
    b.out(b.bsdf(c, 0.75, bump.outputs["Normal"]).outputs[0])
    return m


def window_material(name, frame=(0.12, 0.22, 0.16)):
    """glazed timber window seen from outside: dark reflective glass behind a painted mullion / transom grid (UV metres)"""
    m = bpy.data.materials.new(name)
    b = NB(m)
    tc = b.node("ShaderNodeTexCoord")
    br = b.node("ShaderNodeTexBrick", offset=0.0)
    br.inputs["Color1"].default_value = (0.02, 0.025, 0.03, 1)
    br.inputs["Color2"].default_value = (0.03, 0.035, 0.04, 1)
    br.inputs["Mortar"].default_value = (*srgb(frame), 1)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.035
    br.inputs["Brick Width"].default_value = 0.42
    br.inputs["Row Height"].default_value = 0.55
    b.link(tc.outputs["UV"], br.inputs["Vector"])
    glass = b.math("SUBTRACT", 1.0, br.outputs["Fac"])
    rough = b.mixf(glass, 0.6, 0.06)
    b.out(b.bsdf(br.outputs["Color"], rough, spec=0.6).outputs[0])
    return m


def brick(name, tint=(1.0, 0.70, 0.56), size=1.6):
    """Flemish-bond red brick (Poly Haven large_red_bricks), warm-tinted, with AO grime and monsoon streaks"""
    return L.textured(name, "large_red_bricks", size, tint, ao_grime=0.8)


def smooth_by_angle(me, deg):
    """smooth shading with sharp edges above deg (domes and drums smooth, walls flat)"""
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(deg)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) != 2 or e.calc_face_angle(0) > lim:
            e.smooth = False
    bm.to_mesh(me)
    bm.free()
