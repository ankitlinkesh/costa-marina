"""Project A - Napier-Marina slice, element 6 (ordinary buildings): shared Blender helpers.

Mesh builder (boxes / prisms / cylinders with box-projected UVs in metres, so every mesh is Unreal-ready), the shared
materials (CC0 Poly Haven textures + procedural weathering), and the instanced modules (windows, doors, water tanks, shop
interiors, Poly Haven air-conditioner units).

Axis convention (every element): Blender metres, X east, Y north, Z up, origin = SW corner of the slice.
Building local frame: x along the street front (left to right seen from the road), y into the lot, z up; the front face
is the plane y = 0 and faces -y.
"""
import math
import os

import bmesh
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
TEX = os.path.join(ART, "textures")
PHM = os.path.join(ART, "assets", "polyhaven")
D1 = os.path.join(ART, "data", "01_ground")
D6 = os.path.join(ART, "data", "06_buildings")

M = 150
Z = np.load(os.path.join(D1, "height.npy")).astype(np.float64)
N = Z.shape[0]


def zat(x, y):
    """bilinear element-1 ground height (same as 04_beach_sea_lib.zat)"""
    c = np.clip(np.asarray(x, float) + M, 0, N - 1.001)
    r = np.clip(np.asarray(y, float) + M, 0, N - 1.001)
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    fc, fr = c - c0, r - r0
    return (Z[r0, c0] * (1 - fc) * (1 - fr) + Z[r0, c0 + 1] * fc * (1 - fr) + Z[r0 + 1, c0] * (1 - fc) * fr
            + Z[r0 + 1, c0 + 1] * fc * fr)


def srgb(c):
    return tuple(float(v) ** 2.2 for v in c[:3])


# ============================================================================ mesh builder
class MB:
    """accumulates quads / n-gons with a material name per face; UVs are box-projected (metres) in the local frame"""

    def __init__(self):
        self.v = []
        self.f = []
        self.m = []

    def face(self, pts, mat):
        i0 = len(self.v)
        self.v += [tuple(map(float, p)) for p in pts]
        self.f.append(tuple(range(i0, i0 + len(pts))))
        self.m.append(mat)

    def box(self, x0, x1, y0, y1, z0, z1, mat, skip=(), mat_faces=None):
        """axis-aligned box; skip: subset of 'xX yY zZ' (-x, +x, -y, +y, bottom, top) faces to omit"""
        if x1 - x0 < 1e-5 or y1 - y0 < 1e-5 or z1 - z0 < 1e-5:
            return
        P = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        F = {"y": (0, 1, 5, 4), "X": (1, 2, 6, 5), "Y": (2, 3, 7, 6), "x": (3, 0, 4, 7), "z": (3, 2, 1, 0), "Z": (4, 5, 6, 7)}
        for k, idx in F.items():
            if k in skip:
                continue
            mm = mat_faces.get(k, mat) if mat_faces else mat
            self.face([P[i] for i in idx], mm)

    def prism_y(self, prof, y0, y1, mat, side_mat=None, caps=True):
        """profile in the (x, z) plane (counter-clockwise seen from -y), extruded from y0 (front) to y1 (back)"""
        n = len(prof)
        if caps:
            self.face([(x, y0, z) for x, z in prof], mat)                        # front (faces -y)
            self.face([(x, y1, z) for x, z in reversed(prof)], mat)              # back
        for i in range(n):
            (xa, za), (xb, zb) = prof[i], prof[(i + 1) % n]
            self.face([(xa, y0, za), (xa, y1, za), (xb, y1, zb), (xb, y0, zb)], side_mat or mat)

    def prism_x(self, prof, x0, x1, mat):
        """profile in the (y, z) plane (ccw seen from +x), extruded along x (mouldings, cornices, chajjas)"""
        n = len(prof)
        self.face([(x1, y, z) for y, z in prof], mat)
        self.face([(x0, y, z) for y, z in reversed(prof)], mat)
        for i in range(n):
            (ya, za), (yb, zb) = prof[i], prof[(i + 1) % n]
            self.face([(x0, ya, za), (x0, yb, zb), (x1, yb, zb), (x1, ya, za)], mat)

    def cyl(self, cx, cy, z0, z1, r, mat, n=16, caps=(True, True), r1=None):
        r1 = r if r1 is None else r1
        a = [2 * math.pi * k / n for k in range(n)]
        lo = [(cx + r * math.cos(t), cy + r * math.sin(t), z0) for t in a]
        hi = [(cx + r1 * math.cos(t), cy + r1 * math.sin(t), z1) for t in a]
        for k in range(n):
            j = (k + 1) % n
            self.face([lo[k], lo[j], hi[j], hi[k]], mat)
        if caps[0]:
            self.face(list(reversed(lo)), mat)
        if caps[1]:
            self.face(hi, mat)

    def dome(self, cx, cy, z0, r, h, mat, n=16, rings=6, onion=False):
        prev = None
        for i in range(rings + 1):
            t = i / rings
            if onion:
                rr = r * (math.sin(math.pi * (0.15 + 0.85 * t)) * (1.15 - 0.6 * t) + 0.0)
                zz = z0 + h * t
            else:
                rr = r * math.cos(t * math.pi / 2)
                zz = z0 + h * math.sin(t * math.pi / 2)
            ring = [(cx + rr * math.cos(2 * math.pi * k / n), cy + rr * math.sin(2 * math.pi * k / n), zz) for k in range(n)]
            if prev is not None:
                for k in range(n):
                    j = (k + 1) % n
                    self.face([prev[k], prev[j], ring[j], ring[k]], mat)
            prev = ring

    def extend(self, other, dx=0.0, dy=0.0, dz=0.0):
        i0 = len(self.v)
        self.v += [(x + dx, y + dy, z + dz) for x, y, z in other.v]
        self.f += [tuple(i + i0 for i in fc) for fc in other.f]
        self.m += other.m

    def build(self, name, mats, uv_scale=1.0):
        """mats: dict name -> bpy material.  Returns a mesh with per-face materials and box-projected UVs (metres)."""
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        vs = [bm.verts.new(p) for p in self.v]
        order = []
        for fc, mm in zip(self.f, self.m):
            try:
                bf = bm.faces.new([vs[i] for i in fc])
            except ValueError:
                continue
            order.append((bf, mm))
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        names = sorted(set(m for _, m in order))
        idx = {n: i for i, n in enumerate(names)}
        uvl = bm.loops.layers.uv.new("UVMap")
        bm.normal_update()
        for bf, mm in order:
            if not bf.is_valid:
                continue
            bf.material_index = idx[mm]
            nx, ny, nz = (abs(c) for c in bf.normal)
            for lp in bf.loops:
                x, y, z = lp.vert.co
                if nz >= nx and nz >= ny:
                    uv = (x, y)
                elif nx >= ny:
                    uv = (y if bf.normal.x > 0 else -y, z)
                else:
                    uv = (-x if bf.normal.y > 0 else x, z)
                lp[uvl].uv = (uv[0] * uv_scale, uv[1] * uv_scale)
        bm.to_mesh(me)
        bm.free()
        for n in names:
            me.materials.append(mats[n])
        return me


# ============================================================================ materials
class NB:
    def __init__(self, mat):
        mat.use_nodes = True
        self.t = mat.node_tree
        self.t.nodes.clear()
        self.n = self.t.nodes
        self.l = self.t.links

    def node(self, typ, **kw):
        nd = self.n.new(typ)
        for k, v in kw.items():
            if k.startswith("in_"):
                nd.inputs[k[3:].replace("_", " ")].default_value = v
            else:
                setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.l.new(a, b)

    def _s(self, sock, v):
        if isinstance(v, (int, float, tuple, list)):
            sock.default_value = v
        else:
            self.l.new(v, sock)

    def math(self, op, a, b=None, clamp=False):
        nd = self.n.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        self._s(nd.inputs[0], a)
        if b is not None:
            self._s(nd.inputs[1], b)
        return nd.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        nd = self.n.new("ShaderNodeMix")
        nd.data_type = "RGBA"
        nd.blend_type = blend
        self._s(nd.inputs[0], fac)
        self._s(nd.inputs[6], a)
        self._s(nd.inputs[7], b)
        return nd.outputs[2]

    def mixf(self, fac, a, b):
        nd = self.n.new("ShaderNodeMix")
        nd.data_type = "FLOAT"
        self._s(nd.inputs[0], fac)
        self._s(nd.inputs[2], a)
        self._s(nd.inputs[3], b)
        return nd.outputs[0]

    def ss(self, e0, e1, x):
        nd = self.n.new("ShaderNodeMapRange")
        nd.interpolation_type = "SMOOTHSTEP"
        nd.inputs["From Min"].default_value = e0
        nd.inputs["From Max"].default_value = e1
        self._s(nd.inputs["Value"], x)
        return nd.outputs[0]

    def noise(self, vec, scale, detail=4.0, rough=0.55, dim="3D"):
        nd = self.n.new("ShaderNodeTexNoise")
        nd.noise_dimensions = dim
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Detail"].default_value = detail
        nd.inputs["Roughness"].default_value = rough
        self._s(nd.inputs["Vector"], vec)
        return nd

    def tex(self, path, vec, colour=True):
        nd = self.n.new("ShaderNodeTexImage")
        nd.image = bpy.data.images.load(path, check_existing=True)
        if not colour:
            nd.image.colorspace_settings.name = "Non-Color"
        self._s(nd.inputs["Vector"], vec)
        return nd

    def vscale(self, v, s):
        nd = self.n.new("ShaderNodeVectorMath")
        nd.operation = "MULTIPLY"
        self._s(nd.inputs[0], v)
        nd.inputs[1].default_value = s if isinstance(s, (tuple, list)) else (s, s, s)
        return nd.outputs[0]

    def vadd(self, v, s):
        nd = self.n.new("ShaderNodeVectorMath")
        nd.operation = "ADD"
        self._s(nd.inputs[0], v)
        nd.inputs[1].default_value = s
        return nd.outputs[0]

    def bsdf(self, col, rough, nrm=None, metal=0.0, spec=0.5):
        b = self.node("ShaderNodeBsdfPrincipled")
        self._s(b.inputs["Base Color"], col)
        self._s(b.inputs["Roughness"], rough)
        self._s(b.inputs["Metallic"], metal)
        b.inputs["Specular IOR Level"].default_value = spec
        if nrm is not None:
            self.link(nrm, b.inputs["Normal"])
        return b

    def out(self, shader, disp=None):
        o = self.node("ShaderNodeOutputMaterial")
        self.link(shader, o.inputs["Surface"])
        if disp is not None:
            self.link(disp, o.inputs["Displacement"])
        return o

    def objattr(self, name):
        a = self.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=name)
        return a

    def normal_map(self, tex_col, strength=1.0, bump=None):
        nm = self.node("ShaderNodeNormalMap", in_Strength=strength)
        self.link(tex_col, nm.inputs["Color"])
        return nm.outputs[0]


def ph(name, kind):
    return os.path.join(TEX, name, f"{name}_{kind}_2k.jpg")


def plaster_material(name, colour_attr, size=2.0, peel_amt=0.06, mould=1.0, fade=0.35):
    """painted cement plaster: Poly Haven painted_plaster_wall (grey detail x paint colour from an object attribute),
    weathered: AO grime, monsoon black streaks, ground splash, sun fade, peeled patches to raw plaster, mould near the
    parapet and the ground. Object attributes: <colour_attr> (paint, linear RGB), 'hroof' (roof height, m)."""
    mat = bpy.data.materials.new(name)
    b = NB(mat)
    tc = b.node("ShaderNodeTexCoord")
    uv = b.vscale(tc.outputs["UV"], 1.0 / size)
    oc = tc.outputs["Object"]
    sep = b.node("ShaderNodeSeparateXYZ")
    b.link(oc, sep.inputs[0])
    zl = sep.outputs["Z"]
    rnd = b.node("ShaderNodeObjectInfo").outputs["Random"]
    uv2 = b.vadd(uv, (0.0, 0.0, 0.0))
    d = b.tex(ph("painted_plaster_wall", "diff"), uv2)
    nrm_t = b.tex(ph("painted_plaster_wall", "nor_gl"), uv2, False)
    rgh = b.tex(ph("painted_plaster_wall", "rough"), uv2, False)
    raw = b.tex(ph("plaster_grey_04", "diff"), b.vscale(tc.outputs["UV"], 1 / 1.5))
    # grey detail of the plaster photo, normalised around 1
    bw = b.node("ShaderNodeRGBToBW")
    b.link(d.outputs["Color"], bw.inputs[0])
    det = b.math("MULTIPLY", bw.outputs[0], 2.1)
    paint = b.objattr(colour_attr).outputs["Color"]
    cc = b.node("ShaderNodeCombineColor")
    b.link(det, cc.inputs[0])
    b.link(det, cc.inputs[1])
    b.link(det, cc.inputs[2])
    col = b.mix(1.0, paint, cc.outputs[0], "MULTIPLY")
    # sun fade (large blotches lighter / chalky)
    nf = b.noise(b.vscale(oc, 0.35), 1.0, 3, 0.5)
    fade = b.math("MULTIPLY", b.ss(0.45, 0.75, nf.outputs[0]), fade)
    col = b.mix(fade, col, (0.80, 0.79, 0.74, 1))
    # peeled patches -> raw grey plaster
    npl = b.noise(b.vscale(oc, (1.2, 1.2, 0.9)), 1.6, 6, 0.62)
    peel = b.ss(0.74 - peel_amt, 0.76 - peel_amt, npl.outputs[0])
    col = b.mix(peel, col, raw.outputs["Color"])
    # monsoon streaks: vertically stretched noise, stronger under the parapet and window sills (AO helps there)
    st = b.noise(b.vscale(oc, (9.0, 9.0, 0.45)), 1.0, 5, 0.6)
    st2 = b.noise(b.vscale(oc, (0.6, 0.6, 0.6)), 1.0, 2, 0.5)
    streak = b.math("MULTIPLY", b.ss(0.52, 0.78, st.outputs[0]), b.ss(0.35, 0.7, st2.outputs[0]))
    hroof = b.objattr("hroof").outputs["Fac"]
    top = b.ss(2.6, 0.2, b.math("SUBTRACT", hroof, zl))           # 1 near the roof edge, fading 2.6 m down
    streak = b.math("MULTIPLY", streak, b.math("ADD", 0.35, b.math("MULTIPLY", top, 0.9)), clamp=True)
    col = b.mix(b.math("MULTIPLY", streak, 0.8 * mould), col, (0.10, 0.10, 0.09, 1), "MULTIPLY")
    col = b.mix(b.math("MULTIPLY", streak, 0.5 * mould), col, (0.16, 0.16, 0.14, 1))
    # broad monsoon stains: wide vertical runs (0.3-1 m), readable from across the street
    sb = b.noise(b.vscale(oc, (1.6, 1.6, 0.16)), 1.0, 6, 0.65)
    sb.inputs["Distortion"].default_value = 0.6
    sb2 = b.noise(b.vscale(oc, (0.25, 0.25, 0.25)), 1.0, 2, 0.5)
    broad = b.math("MULTIPLY", b.ss(0.56, 0.72, sb.outputs[0]), b.ss(0.4, 0.65, sb2.outputs[0]))
    broad = b.math("MULTIPLY", broad, b.math("ADD", 0.45, b.math("MULTIPLY", top, 0.6)), clamp=True)
    col = b.mix(b.math("MULTIPLY", broad, 0.38 * mould), col, (0.36, 0.35, 0.32, 1), "MULTIPLY")
    # broad dirt / smog film (city dust, uneven repainting)
    nd = b.noise(b.vscale(oc, 0.18), 1.0, 4, 0.6)
    col = b.mix(b.math("MULTIPLY", b.ss(0.3, 0.75, nd.outputs[0]), 0.55), col, (0.62, 0.58, 0.50, 1), "MULTIPLY")
    # AO grime in corners, under chajjas and balconies
    ao = b.node("ShaderNodeAmbientOcclusion", samples=8, inside=False)
    ao.inputs["Distance"].default_value = 0.6
    grime = b.math("POWER", b.math("SUBTRACT", 1.0, ao.outputs["AO"]), 1.4)
    col = b.mix(b.math("MULTIPLY", grime, 0.95), col, (0.18, 0.17, 0.14, 1), "MULTIPLY")
    # ground splash zone (red-brown soil + black algae), 0-1.1 m above the building base
    nz = b.noise(b.vscale(oc, 2.0), 1.0, 5, 0.6)
    splash = b.math("MULTIPLY", b.ss(1.1, 0.05, b.math("ADD", zl, b.math("MULTIPLY", nz.outputs[0], 0.5))), 0.85)
    col = b.mix(splash, col, (0.26, 0.21, 0.16, 1), "MULTIPLY")
    # per-building brightness jitter
    col = b.mix(b.math("MULTIPLY", rnd, 0.25), col, (0.75, 0.75, 0.75, 1), "MULTIPLY")
    rough = b.math("ADD", b.math("MULTIPLY", rgh.outputs["Color"], 0.25), 0.72, clamp=True)
    nm = b.node("ShaderNodeNormalMap", in_Strength=0.8)
    b.link(nrm_t.outputs["Color"], nm.inputs["Color"])
    bp = b.node("ShaderNodeBump", in_Strength=0.35, in_Distance=0.004)
    b.link(peel, bp.inputs["Height"])
    b.link(nm.outputs[0], bp.inputs["Normal"])
    sh = b.bsdf(col, rough, bp.outputs[0], spec=0.35)
    b.out(sh.outputs[0])
    return mat


def textured(name, tex, size, tint=(1, 1, 1), rough_add=0.0, metal=0.0, nrm_str=1.0, rnd_tints=None, ao_grime=0.0,
             attr_tint=None, rust=None):
    """generic Poly Haven texture material (box-UV in metres); rnd_tints: list of colours picked per object (Object Info
    random) - used for shutters, frames, doors; attr_tint: object attribute name multiplying the colour"""
    mat = bpy.data.materials.new(name)
    b = NB(mat)
    tc = b.node("ShaderNodeTexCoord")
    uv = b.vscale(tc.outputs["UV"], 1.0 / size)
    d = b.tex(ph(tex, "diff"), uv)
    r = b.tex(ph(tex, "rough"), uv, False)
    n = b.tex(ph(tex, "nor_gl"), uv, False)
    col = b.mix(1.0, d.outputs["Color"], tint + (1,) if len(tint) == 3 else tint, "MULTIPLY")
    if rnd_tints:
        rnd = b.node("ShaderNodeObjectInfo").outputs["Random"]
        ramp = b.node("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        els = ramp.color_ramp.elements
        k = len(rnd_tints)
        while len(els) < k:
            els.new(0.5)
        for i, c in enumerate(rnd_tints):
            els[i].position = i / k
            els[i].color = srgb(c) + (1,)
        b.link(rnd, ramp.inputs[0])
        bw = b.node("ShaderNodeRGBToBW")
        b.link(d.outputs["Color"], bw.inputs[0])
        det = b.math("MULTIPLY", bw.outputs[0], 2.0)
        cc = b.node("ShaderNodeCombineColor")
        for i in range(3):
            b.link(det, cc.inputs[i])
        col = b.mix(1.0, ramp.outputs[0], cc.outputs[0], "MULTIPLY")
    if attr_tint:
        col = b.mix(1.0, col, b.objattr(attr_tint).outputs["Color"], "MULTIPLY")
    if rust:
        rt = b.tex(ph(rust, "diff"), b.vscale(tc.outputs["UV"], 1.0 / size))
        oc = tc.outputs["Object"]
        rn = b.noise(b.vscale(oc, (2.0, 2.0, 0.8)), 1.0, 6, 0.6)
        rm = b.ss(0.55, 0.68, rn.outputs[0])
        col = b.mix(rm, col, rt.outputs["Color"])
    if ao_grime:
        ao = b.node("ShaderNodeAmbientOcclusion", samples=6)
        ao.inputs["Distance"].default_value = 0.4
        g = b.math("MULTIPLY", b.math("SUBTRACT", 1.0, ao.outputs["AO"]), ao_grime)
        col = b.mix(g, col, (0.15, 0.14, 0.12, 1), "MULTIPLY")
    nm = b.node("ShaderNodeNormalMap", in_Strength=nrm_str)
    b.link(n.outputs["Color"], nm.inputs["Color"])
    rough = b.math("ADD", r.outputs["Color"], rough_add, clamp=True)
    sh = b.bsdf(col, rough, nm.outputs[0], metal=metal)
    b.out(sh.outputs[0])
    return mat


def flat(name, col, rough=0.5, metal=0.0, emit=None, emit_str=0.0, rnd_tints=None, trans=0.0, spec=0.5, noise_dirt=0.0,
         per_island=False):
    mat = bpy.data.materials.new(name)
    b = NB(mat)
    c = srgb(col) + (1,)
    cs = c
    if rnd_tints:
        rnd = (b.node("ShaderNodeNewGeometry").outputs["Random Per Island"] if per_island
               else b.node("ShaderNodeObjectInfo").outputs["Random"])
        ramp = b.node("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        els = ramp.color_ramp.elements
        k = len(rnd_tints)
        while len(els) < k:
            els.new(0.5)
        for i, cc in enumerate(rnd_tints):
            els[i].position = i / k
            els[i].color = srgb(cc) + (1,)
        b.link(rnd, ramp.inputs[0])
        cs = ramp.outputs[0]
    if noise_dirt:
        tc = b.node("ShaderNodeTexCoord")
        nn = b.noise(b.vscale(tc.outputs["Object"], 3.0), 1.0, 5, 0.6)
        cs = b.mix(b.math("MULTIPLY", b.ss(0.4, 0.7, nn.outputs[0]), noise_dirt), cs, (0.3, 0.28, 0.24, 1), "MULTIPLY")
    sh = b.bsdf(cs, rough, metal=metal, spec=spec)
    if emit is not None:
        sh.inputs["Emission Color"].default_value = srgb(emit) + (1,)
        sh.inputs["Emission Strength"].default_value = emit_str
    if trans:
        sh.inputs["Transmission Weight"].default_value = trans
    b.out(sh.outputs[0])
    return mat


def glass_material():
    """window glass: dark, reflective (no transmission, so empty building shells never show through); behind it a
    per-instance curtain / interior tone"""
    mat = bpy.data.materials.new("M6_Glass")
    b = NB(mat)
    rnd = b.node("ShaderNodeObjectInfo").outputs["Random"]
    ramp = b.node("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    cols = [(0.03, 0.035, 0.04), (0.05, 0.045, 0.04), (0.20, 0.10, 0.08), (0.08, 0.10, 0.16), (0.03, 0.03, 0.03),
            (0.22, 0.20, 0.14), (0.04, 0.05, 0.05), (0.12, 0.05, 0.06)]
    els = ramp.color_ramp.elements
    while len(els) < len(cols):
        els.new(0.5)
    for i, c in enumerate(cols):
        els[i].position = i / len(cols)
        els[i].color = c + (1,)
    b.link(rnd, ramp.inputs[0])
    tc = b.node("ShaderNodeTexCoord")
    dn = b.noise(b.vscale(tc.outputs["Object"], 6.0), 1.0, 4, 0.6)
    rough = b.math("ADD", 0.03, b.math("MULTIPLY", b.ss(0.45, 0.8, dn.outputs[0]), 0.25))
    sh = b.bsdf(ramp.outputs[0], rough, spec=1.0)
    sh.inputs["IOR"].default_value = 1.52
    b.out(sh.outputs[0])
    return mat


def sign_material(path):
    mat = bpy.data.materials.new("M6_Sign_" + os.path.splitext(os.path.basename(path))[0])
    b = NB(mat)
    tc = b.node("ShaderNodeTexCoord")
    t = b.tex(path, tc.outputs["UV"])
    t.extension = "EXTEND"
    oc = tc.outputs["Object"]
    nn = b.noise(b.vscale(oc, 4.0), 1.0, 6, 0.6)
    dirt = b.math("MULTIPLY", b.ss(0.45, 0.8, nn.outputs[0]), 0.45)
    fade = b.mix(0.18, t.outputs["Color"], (0.85, 0.85, 0.82, 1))
    col = b.mix(dirt, fade, (0.35, 0.32, 0.27, 1), "MULTIPLY")
    sh = b.bsdf(col, 0.55, spec=0.4)
    b.out(sh.outputs[0])
    return mat


# ============================================================================ Poly Haven model import
def append_ph(asset, names=None):
    """append objects of a Poly Haven .blend (its own 2k textures beside it); returns the appended objects"""
    path = os.path.join(PHM, asset, f"{asset}_2k.blend")
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if names is None or n in names]
    return [o for o in dst.objects if o is not None]
