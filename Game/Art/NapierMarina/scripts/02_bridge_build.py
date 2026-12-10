"""Project A - Napier-Marina slice, element 2: Napier Bridge and approach ramps -> blend/02_napier_bridge.blend

Run headless:
    Tools/blender/blender-5.3.0-windows-x64/blender.exe -b --factory-startup --python 02_bridge_build.py

AXIS CONVENTION (same as the 01_ground scripts)
    Blender metres, X east, Y NORTH, Z up, origin = SW corner of the slice:
        blender_x = UnrealX_m - 10200        blender_y = -UnrealY_m - 25850
    Bridge frame (all design numbers): s along the bridge axis U (north +), t across along N (east +):
        world_xy = C + s * U + t * N        (see data/02_napier_bridge/design.md)
    Every bridge object's local frame: x = s - s0, y = -t, z = world z (yaw 76.6 deg about Z), so exported meshes have the bridge
    axis on local X.

Element 1 (ground) is LINKED from blend/01_ground.blend for context (terrain tiles, water, render-only context); nothing in it is
changed.  The bridge meets the ground by construction: the ramp ends are ray-cast onto the linked terrain tiles.

Collections
    BR_Deck        deck units per span (E/W), approach slabs, asphalt, markings, expansion joints, gullies
    BR_Structure   piers, abutments + wing walls, bearings, drainage spouts
    BR_Arches      bowstring arch modules (linked duplicates of MOD_arch_span)
    BR_Railings    balustrade bays (linked duplicates of MOD_baluster_bay), end posts, pylons
    BR_Lights      light poles, crown fittings, post uplighters (linked duplicates)
    BR_Modules     (hidden) the module source objects
    CAMERAS / LIGHTS render cameras (a)-(f), sun for Chennai 11:00 IST
"""
import bmesh
import bpy
import json
import math
import os

import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
TEX = os.path.join(ART, "textures")
DATA2 = os.path.join(ART, "data", "02_napier_bridge")
BLEND1 = os.path.join(ART, "blend", "01_ground.blend")
BLEND2 = os.path.join(ART, "blend", "02_napier_bridge.blend")
os.makedirs(DATA2, exist_ok=True)
REPORT = {}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0

# ======================================================================= link element 1 (ground)
with bpy.data.libraries.load(BLEND1, link=True, relative=True) as (src, dst):
    dst.collections = [c for c in src.collections if c in ("GROUND_Terrain", "GROUND_Water", "CONTEXT_RenderOnly")]
for c in dst.collections:
    scene.collection.children.link(c)
ground_tiles = [o for c in dst.collections for o in c.all_objects if o.name.startswith("T_ground_")]


def coll(name, hide=False):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    if hide:
        c.hide_render = True
        c.hide_viewport = True
    return c


C_DECK = coll("BR_Deck")
C_STR = coll("BR_Structure")
C_ARC = coll("BR_Arches")
C_RAIL = coll("BR_Railings")
C_LGT = coll("BR_Lights")
C_MOD = coll("BR_Modules", hide=True)
C_CAM = coll("CAMERAS")
C_LIT = coll("LIGHTS")

# ======================================================================= terrain sampling (ray cast on the linked tiles)
verts_all, tris_all = [], []
off = 0
for o in ground_tiles:
    me = o.data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(o.matrix_basis)  # matrix_world of linked objects is not evaluated yet
    co = co @ mw[:3, :3].T + mw[:3, 3]
    if co[:, 0].max() < 480 or co[:, 0].min() > 720 or co[:, 1].max() < 560 or co[:, 1].min() > 860:
        continue
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    verts_all.append(co)
    tris_all.append(tri.reshape(-1, 3) + off)
    off += len(co)
VA = np.concatenate(verts_all)
TA = np.concatenate(tris_all)
BVH = BVHTree.FromPolygons([Vector(v) for v in VA], [tuple(t) for t in TA])
del verts_all, tris_all
print("terrain BVH:", len(VA), "verts", len(TA), "tris")

C0 = Vector((590.68673529, 704.84402941, 0.0))
U = Vector((0.23121452, 0.97290279, 0.0))
N = Vector((0.97290279, -0.23121452, 0.0))
YAW = math.atan2(U.y, U.x)


def W(s, t, z=0.0):
    return Vector((C0.x + s * U.x + t * N.x, C0.y + s * U.y + t * N.y, z))


def ray_z(x, y):
    hit = BVH.ray_cast(Vector((x, y, 80.0)), Vector((0, 0, -1)))
    return hit[0].z if hit[0] is not None else float("nan")


L = 86.0                       # ramp ends at s = +/- L
SG = np.arange(-L - 3.0, L + 3.01, 0.25)
TG = np.arange(-19.0, 19.01, 0.25)
TER = np.full((len(SG), len(TG)), np.nan)
for i, s in enumerate(SG):
    for j, t in enumerate(TG):
        p = W(s, t)
        TER[i, j] = ray_z(p.x, p.y)
print("terrain lattice", TER.shape, "nan", int(np.isnan(TER).sum()))


def terr(s, t):
    fi = (s - SG[0]) / 0.25
    fj = (t - TG[0]) / 0.25
    i0 = int(min(max(math.floor(fi), 0), len(SG) - 2))
    j0 = int(min(max(math.floor(fj), 0), len(TG) - 2))
    a, b = fi - i0, fj - j0
    return float(TER[i0, j0] * (1 - a) * (1 - b) + TER[i0 + 1, j0] * a * (1 - b) + TER[i0, j0 + 1] * (1 - a) * b
                 + TER[i0 + 1, j0 + 1] * a * b)


def smoothstep(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ======================================================================= design constants
DK = {"E": dict(name="E", tc=7.4294, hw=4.875, o=1, lw=3.25), "W": dict(name="W", tc=-7.4294, hw=5.25, o=-1, lw=3.5)}
CROSS = 0.025
H_CROWN = 1.6
SA, SB = -66.9, 71.9
NSP = 6
LS = (SB - SA) / NSP
SJ = [SA + k * LS for k in range(NSP + 1)]
JG = 0.02                       # half gap of the deck joints
S_PYL = 77.6                    # outer corner pylons / end of the outer balustrades
POST_F = (0.12, 0.272, 0.424, 0.576, 0.728, 0.88)
GULLY_F = (0.2, 0.5, 0.8)
BAL_H = 0.45                    # balustrade base top above the kerb edge level
zS = 0.5 * (terr(-L, DK["E"]["tc"]) + terr(-L, DK["W"]["tc"]))
zN = 0.5 * (terr(L, DK["E"]["tc"]) + terr(L, DK["W"]["tc"]))
print(f"ramp end ground z: south {zS:.3f} north {zN:.3f}")


def zd(s):
    s = min(max(s, -L), L)
    return zS + (zN - zS) * (s + L) / (2 * L) + H_CROWN * (1 - (s / L) ** 2) ** 2


def T(dk, side, d):
    o = dk["o"] if side == "out" else -dk["o"]
    return dk["tc"] + o * (dk["hw"] + d)


def ze(s, dk):
    return zd(s) - CROSS * dk["hw"]


def road_des(s, t, dk):
    return zd(s) - CROSS * min(abs(t - dk["tc"]), dk["hw"])


def wblend(s):
    return smoothstep(L, L - 8.0, abs(s))


def ktaper(s):
    return 0.03 + 0.97 * smoothstep(L - 0.2, L - 4.0, abs(s))


def Bz(s, t, zdes):
    """designed height blended into the terrain toward the ramp ends; beyond L the surface dips 5 cm into the ground"""
    a = abs(s)
    if a > L:
        f = min((a - L) / 0.4, 1.0)
        return terr(s, t) + 0.012 - 0.062 * f
    w = wblend(s)
    z = w * zdes + (1 - w) * (terr(s, t) + 0.012)
    if a > 67.0:   # on land: never below the ground (the ground can sit a few cm above the design near the ramp ends)
        z = max(z, terr(s, t) + 0.010)
    return z


def frame(s0, z0=0.0):
    """object matrix of the bridge frame at station s0: local x = s - s0, y = -t"""
    return Matrix.Translation(W(s0, 0.0, z0)) @ Matrix.Rotation(YAW, 4, "Z")


def loc(s, t, z, s0):
    return Vector((s - s0, -t, z))


def basis_matrix(origin, xdir, zup=Vector((0, 0, 1))):
    x = xdir.normalized()
    y = zup.cross(x).normalized()
    z = x.cross(y).normalized()
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = origin
    return m


def chord_matrix(s0, s1, t, z0, z1, yflip=False):
    """module placement: origin at (s0, t, z0), x toward (s1, t, z1); y = -t (or +t with yflip)"""
    p0, p1 = W(s0, t, z0), W(s1, t, z1)
    m = basis_matrix(p0, p1 - p0)
    if yflip:
        m = m @ Matrix.Scale(-1, 4, Vector((0, 1, 0)))
    return m


# ======================================================================= shader helpers
def img(path, colour=True):
    im = bpy.data.images.load(path, check_existing=True)
    if not colour:
        im.colorspace_settings.name = "Non-Color"
    return im


def tex(name, kind, colour=None):
    p = os.path.join(TEX, name, f"{name}_{kind}_2k.jpg")
    return img(p, kind == "diff" if colour is None else colour)


class NB:
    def __init__(self, tree):
        self.t, self.n, self.l = tree, tree.nodes, tree.links

    def node(self, typ, **kw):
        nd = self.n.new(typ)
        for k, v in kw.items():
            if k.startswith("in_"):
                nd.inputs[k[3:]].default_value = v
            else:
                setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.l.new(a, b)

    def _set(self, sock, v):
        if isinstance(v, (int, float, tuple, list)):
            sock.default_value = v
        else:
            self.l.new(v, sock)

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.n.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self._set(nd.inputs[i], v)
        return nd.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        nd = self.n.new("ShaderNodeVectorMath")
        nd.operation = op
        for i, v in enumerate((a, b)):
            if v is not None:
                self._set(nd.inputs[i], v)
        if scale is not None:
            self._set(nd.inputs["Scale"], scale)
        return nd.outputs[1] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs[0]

    def mix(self, fac, a, b, dtype="RGBA", blend="MIX"):
        nd = self.n.new("ShaderNodeMix")
        nd.data_type = dtype
        if dtype == "RGBA":
            nd.blend_type = blend
        idx = {"FLOAT": (2, 3), "VECTOR": (4, 5), "RGBA": (6, 7)}[dtype]
        out = {"FLOAT": 0, "VECTOR": 1, "RGBA": 2}[dtype]
        self._set(nd.inputs[0], fac)
        self._set(nd.inputs[idx[0]], a)
        self._set(nd.inputs[idx[1]], b)
        return nd.outputs[out]

    def mul_col(self, fac, col, tint):
        """col * tint blended by fac"""
        return self.mix(fac, col, self.mix(1.0, col, tint, blend="MULTIPLY"))

    def sep(self, v):
        nd = self.n.new("ShaderNodeSeparateXYZ")
        self.l.new(v, nd.inputs[0])
        return nd.outputs

    def sepc(self, c):
        nd = self.n.new("ShaderNodeSeparateColor")
        self.l.new(c, nd.inputs[0])
        return nd.outputs

    def comb(self, x, y, z):
        nd = self.n.new("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self._set(nd.inputs[i], v)
        return nd.outputs[0]

    def noise(self, vec, scale, detail=4.0, rough=0.55):
        nd = self.n.new("ShaderNodeTexNoise")
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Detail"].default_value = detail
        nd.inputs["Roughness"].default_value = rough
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs["Fac"]

    def image(self, image, vec, proj="BOX", blend=0.3):
        nd = self.n.new("ShaderNodeTexImage")
        nd.image = image
        nd.projection = proj
        if proj == "BOX":
            nd.projection_blend = blend
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs["Color"]

    def lum(self, col):
        nd = self.n.new("ShaderNodeRGBToBW")
        self.l.new(col, nd.inputs[0])
        return nd.outputs[0]

    def mr(self, v, a, b, lo=0.0, hi=1.0, smooth=True):
        nd = self.n.new("ShaderNodeMapRange")
        nd.interpolation_type = "SMOOTHSTEP" if smooth else "LINEAR"
        nd.clamp = True
        self._set(nd.inputs["Value"], v)
        self._set(nd.inputs["From Min"], a)
        self._set(nd.inputs["From Max"], b)
        nd.inputs["To Min"].default_value = lo
        nd.inputs["To Max"].default_value = hi
        return nd.outputs["Result"]

    def c01(self, v):
        return self.math("MAXIMUM", self.math("MINIMUM", v, 1.0), 0.0)

    def hsv(self, col, h=0.5, s=1.0, v=1.0):
        nd = self.n.new("ShaderNodeHueSaturation")
        nd.inputs["Hue"].default_value = h
        self._set(nd.inputs["Saturation"], s)
        self._set(nd.inputs["Value"], v)
        self.l.new(col, nd.inputs["Color"])
        return nd.outputs["Color"]


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    b = NB(m.node_tree)
    bsdf = b.node("ShaderNodeBsdfPrincipled")
    out = b.node("ShaderNodeOutputMaterial")
    b.link(bsdf.outputs[0], out.inputs["Surface"])
    return m, b, bsdf, out


def common(b):
    """shared inputs: object coords (+ per-instance random offset), world position, bridge s/t, normals"""
    tc = b.node("ShaderNodeTexCoord")
    oi = b.node("ShaderNodeObjectInfo")
    geo = b.node("ShaderNodeNewGeometry")
    rnd = oi.outputs["Random"]
    offs = b.comb(b.math("MULTIPLY", rnd, 37.3), b.math("MULTIPLY", rnd, 19.1), 0.0)
    pobj = b.vmath("ADD", tc.outputs["Object"], offs)
    pw = geo.outputs["Position"]
    x, y, z = b.sep(pw)
    dx, dy = b.math("SUBTRACT", x, C0.x), b.math("SUBTRACT", y, C0.y)
    s = b.math("ADD", b.math("MULTIPLY", dx, U.x), b.math("MULTIPLY", dy, U.y))
    t = b.math("ADD", b.math("MULTIPLY", dx, N.x), b.math("MULTIPLY", dy, N.y))
    nz = b.sep(geo.outputs["Normal"])[2]
    return dict(pobj=pobj, pw=pw, z=z, s=s, t=t, nz=nz, geo=geo, rnd=rnd, objz=b.sep(tc.outputs["Object"])[2])


def ao_grime(b, dist=0.4):
    ao = b.node("ShaderNodeAmbientOcclusion", only_local=False, samples=8)
    ao.inputs["Distance"].default_value = dist
    return b.math("SUBTRACT", 1.0, ao.outputs["AO"])


def edge_mask(b, radius=0.025, gain=9.0):
    bev = b.node("ShaderNodeBevel", samples=6)
    bev.inputs["Radius"].default_value = radius
    geo = b.node("ShaderNodeNewGeometry")
    d = b.vmath("DOT_PRODUCT", bev.outputs["Normal"], geo.outputs["Normal"])
    return b.c01(b.math("MULTIPLY", b.math("SUBTRACT", 1.0, d), gain))


def streaks(b, pobj, sxy=7.0, sz=0.3, lo=0.5, hi=0.78, seed=0.0):
    mp = b.node("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (sxy, sxy, sz)
    mp.inputs["Location"].default_value = (seed, seed * 0.7, 0)
    b.link(pobj, mp.inputs["Vector"])
    n = b.noise(mp.outputs[0], 1.0, 6.0, 0.62)
    return b.mr(n, lo, hi)


def joint_dist(b, s):
    """distance (m) in s to the nearest deck joint"""
    q = b.math("DIVIDE", b.math("SUBTRACT", s, SA), LS)
    f = b.math("FRACT", q)
    return b.math("MULTIPLY", b.math("MINIMUM", f, b.math("SUBTRACT", 1.0, f)), LS)


def girder_tdist(b, t):
    d = None
    for dk in DK.values():
        for side in ("out", "in"):
            tg = T(dk, side, 0.55)
            v = b.math("ABSOLUTE", b.math("SUBTRACT", t, tg))
            d = v if d is None else b.math("MINIMUM", d, v)
    return d


def paint_material(name, kerb=False):
    m, b, bsdf, out = new_mat(name)
    c = common(b)
    pobj = c["pobj"]
    v2 = b.vmath("SCALE", pobj, scale=1 / 2.0)
    v4 = b.vmath("SCALE", pobj, scale=1 / 4.0)
    chip_t = b.sepc(b.image(tex("painted_concrete", "diff"), v2))[0]
    chip = b.mr(chip_t, 0.30, 0.52)
    blum = b.lum(b.image(tex("painted_concrete_02", "diff"), v4))
    dsp = b.sepc(b.image(tex("painted_concrete", "disp"), v2))[0]
    n1 = b.noise(c["pw"], 1 / 7.0, 3, 0.5)
    n2 = b.noise(c["pw"], 1 / 1.3, 4, 0.6)
    edge = edge_mask(b)
    if kerb:
        stripe = b.math("LESS_THAN", b.math("FRACT", b.math("MULTIPLY", c["s"], 0.5)), 0.5)
        white = (0.66, 0.65, 0.61, 1)
        black = (0.032, 0.032, 0.03, 1)
        base = b.mix(stripe, black, white)
    else:
        base = (0.71, 0.70, 0.66)
    val = b.math("ADD", b.math("MULTIPLY_ADD", b.math("SUBTRACT", blum, 0.33), 0.7, 0.86),
                 b.math("MULTIPLY", b.math("SUBTRACT", n1, 0.5), 0.16))
    paint = b.vmath("SCALE", base, scale=val)
    paint = b.mix(b.math("MULTIPLY", b.mr(n1, 0.45, 0.75), 0.45), paint, b.vmath("SCALE", (0.80, 0.75, 0.63), scale=val))
    # chipped / worn paint shows grey concrete: worst at edges, at the kerb and near the ground
    wear_gain = 0.55 if kerb else 0.18
    exposed = b.c01(b.math("MULTIPLY", chip, b.math("ADD", wear_gain, b.math("MULTIPLY", edge, 2.6))))
    conc = b.vmath("SCALE", (0.40, 0.385, 0.355), scale=b.math("MULTIPLY_ADD", blum, 0.6, 0.75))
    col = b.mix(exposed, paint, conc)
    # occlusion grime
    g = ao_grime(b, 0.45)
    col = b.mul_col(b.c01(b.math("MULTIPLY", g, 1.3)), col, (0.40, 0.38, 0.34, 1))
    # rain streaks on vertical faces: fine streaks + broad wash bands (stronger in patches)
    st = streaks(b, pobj, 5.0, 0.14, 0.57, 0.65)
    st_b = streaks(b, pobj, 1.4, 0.10, 0.52, 0.64, seed=5.5)
    blot = b.mr(b.noise(c["pw"], 1 / 2.6, 6, 0.62), 0.5, 0.66)
    col = b.mul_col(b.math("MULTIPLY", blot, 0.55), col, (0.74, 0.72, 0.67, 1))
    vert = b.mr(b.math("ABSOLUTE", c["nz"]), 0.8, 0.3)
    patch = b.mr(n1, 0.2, 0.7, 0.35, 1.0)
    st = b.math("MULTIPLY", b.math("MULTIPLY", st, vert), patch)
    col = b.mul_col(b.math("MULTIPLY", st, 0.85), col, (0.44, 0.42, 0.39, 1))
    col = b.mul_col(b.math("MULTIPLY", b.math("MULTIPLY", st_b, vert), 0.45), col, (0.72, 0.70, 0.65, 1))
    # dust / soot on upward faces, soot on undersides
    up = b.mr(c["nz"], 0.5, 0.95)
    dn = b.noise(c["pw"], 2.5, 5, 0.65)
    col = b.mul_col(b.math("MULTIPLY", up, b.mr(dn, 0.3, 0.7, 0.35, 0.9)), col, (0.55, 0.52, 0.47, 1))
    rdat = b.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="road_dirt")
    rd = b.math("MULTIPLY", b.math("MULTIPLY", rdat.outputs["Fac"], up), b.mr(dn, 0.25, 0.65, 0.4, 1.0))
    col = b.mul_col(b.math("MULTIPLY", rd, 0.75), col, (0.47, 0.44, 0.39, 1))
    under = b.mr(c["nz"], -0.4, -0.9)
    col = b.mul_col(b.math("MULTIPLY", under, 0.7), col, (0.55, 0.53, 0.50, 1))
    # modules get dirtier toward their foot (object z = height above the plinth)
    at0 = b.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="splash")
    low = b.math("MULTIPLY", at0.outputs["Fac"], b.mr(c["objz"], 2.2, 0.0, 0.0, 0.45))
    col = b.mul_col(low, col, (0.70, 0.67, 0.62, 1))
    # road splash near the plinth (modules carry the custom property 'splash')
    at = b.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="splash")
    spl = b.math("MULTIPLY", at.outputs["Fac"], b.mr(c["objz"], 0.9, 0.02))
    spl = b.math("MULTIPLY", spl, b.mr(n2, 0.2, 0.7, 0.45, 1.0))
    if kerb:
        spl = b.math("MAXIMUM", spl, b.math("MULTIPLY", b.mr(n2, 0.3, 0.8), 0.6))
    col = b.mul_col(b.math("MULTIPLY", spl, 0.8), col, (0.36, 0.34, 0.31, 1))
    b.link(col, bsdf.inputs["Base Color"])
    rough = b.math("ADD", b.math("MULTIPLY", exposed, 0.12), b.math("ADD", 0.74, b.math("MULTIPLY", st, 0.08)))
    b.link(rough, bsdf.inputs["Roughness"])
    pores = b.sepc(b.image(tex("concrete", "disp"), b.vmath("SCALE", pobj, scale=1 / 1.4)))[0]
    h = b.math("SUBTRACT", b.math("ADD", b.math("MULTIPLY", dsp, 0.6), b.math("MULTIPLY", pores, 0.9)),
               b.math("MULTIPLY", exposed, 0.5))
    bump = b.node("ShaderNodeBump", in_Strength=0.5, in_Distance=0.006)
    b.link(h, bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    return m


def concrete_material(name, cap_white=False):
    m, b, bsdf, out = new_mat(name)
    c = common(b)
    pobj = c["pobj"]
    v4 = b.vmath("SCALE", pobj, scale=1 / 4.0)
    v27 = b.vmath("SCALE", pobj, scale=1 / 2.71)
    cA = b.image(tex("concrete", "diff"), v4)
    cB = b.image(tex("concrete_wall_008", "diff"), v27)
    dA = b.sepc(b.image(tex("concrete", "disp"), v4))[0]
    n1 = b.noise(c["pw"], 1 / 6.0, 3, 0.5)
    n2 = b.noise(c["pw"], 1 / 1.1, 5, 0.6)
    # board-marked concrete (cA) only as a faint layer: the formwork stripes are too strong on their own
    col = b.mix(b.math("MULTIPLY", b.mr(n1, 0.35, 0.65), 0.55), cB, cA)
    col = b.hsv(col, 0.5, 0.75, b.math("MULTIPLY_ADD", n1, 0.3, 0.68))
    g = ao_grime(b, 0.6)
    col = b.mul_col(b.math("MULTIPLY", g, 0.9), col, (0.45, 0.43, 0.38, 1))
    # tropical mould / rain streaks on vertical faces, black mould on soffits
    st = streaks(b, pobj, 1.6, 0.16, 0.55, 0.66, seed=3.1)
    vert = b.mr(b.math("ABSOLUTE", c["nz"]), 0.75, 0.3)
    stp = b.math("MULTIPLY", b.math("MULTIPLY", st, vert), b.mr(n1, 0.25, 0.7, 0.2, 1.0))
    col = b.mul_col(b.math("MULTIPLY", stp, 0.55), col, (0.55, 0.55, 0.50, 1))
    down = b.mr(c["nz"], -0.5, -0.95)
    col = b.mul_col(b.math("MULTIPLY", down, b.mr(n2, 0.35, 0.75, 0.2, 0.75)), col, (0.42, 0.42, 0.38, 1))
    # efflorescence + rust under leaking joints and bearings
    dj = joint_dist(b, c["s"])
    near_j = b.mr(dj, 2.2, 0.2)
    capz = b.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name="cap_z").outputs["Fac"]
    zone = b.mr(b.math("SUBTRACT", c["z"], capz), -2.4, -0.1)     # piers/abutments: only the top 2.4 m stain
    near_j = b.math("MULTIPLY", near_j, zone)
    st2 = streaks(b, pobj, 6.0, 0.35, 0.57, 0.68, seed=7.7)
    eff = b.math("MULTIPLY", b.math("MULTIPLY", near_j, st2), b.mr(n2, 0.3, 0.7, 0.3, 1.0))
    col = b.mix(b.math("MULTIPLY", eff, 0.75), col, (0.80, 0.79, 0.74, 1))
    gt = girder_tdist(b, c["t"])
    rust = b.math("MULTIPLY", b.math("MULTIPLY", b.mr(gt, 0.9, 0.2), b.math("MULTIPLY", b.mr(dj, 1.4, 0.3), zone)),
                  streaks(b, pobj, 8.0, 0.4, 0.56, 0.68, seed=1.3))
    col = b.mix(b.math("MULTIPLY", rust, 0.7), col, (0.30, 0.15, 0.065, 1))
    # river: tide band, algae, wet zone (world z; Cooum level 0.0)
    z = c["z"]
    zn = b.math("ADD", z, b.math("MULTIPLY", b.math("SUBTRACT", n2, 0.5), 0.25))
    zl = b.math("ADD", z, b.math("MULTIPLY", b.math("SUBTRACT", b.noise(c["pw"], 1 / 0.35, 3, 0.5), 0.5), 0.10))
    # tidal zone: muddy brown from the high-water line (~0.9 m) down, with a crisp dark line at the top
    tide = b.mr(zl, 0.93, 0.86, smooth=False)
    col = b.mul_col(b.math("MULTIPLY", tide, 0.85), col, (0.60, 0.50, 0.36, 1))
    band = b.math("MULTIPLY", b.mr(zl, 0.95, 0.89), b.mr(zl, 0.70, 0.82))
    col = b.mul_col(b.math("MULTIPLY", band, 0.85), col, (0.42, 0.37, 0.28, 1))
    soak = b.mr(zn, 1.8, 0.95)                                                       # capillary damp above it
    col = b.mul_col(b.math("MULTIPLY", soak, 0.35), col, (0.80, 0.78, 0.72, 1))
    alg = b.math("MULTIPLY", b.mr(zl, 0.42, 0.28), b.mr(n1, 0.15, 0.55, 0.65, 1.0))
    col = b.mix(b.math("MULTIPLY", alg, 0.9), col, (0.045, 0.06, 0.025, 1))
    wet = b.mr(zn, 0.15, 0.0)
    col = b.mul_col(wet, col, (0.40, 0.40, 0.36, 1))
    if cap_white:
        pass
    b.link(col, bsdf.inputs["Base Color"])
    rough = b.math("SUBTRACT", b.math("ADD", 0.86, b.math("MULTIPLY", eff, 0.08)), b.math("MULTIPLY", wet, 0.5))
    b.link(rough, bsdf.inputs["Roughness"])
    bump = b.node("ShaderNodeBump", in_Strength=0.45, in_Distance=0.01)
    b.link(b.math("ADD", dA, b.math("MULTIPLY", eff, 0.3)), bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    return m


def lane_coords(b, t):
    """per carriageway: distance to the nearest kerb, position within the lane, lane width"""
    isE = b.math("GREATER_THAN", t, 0.0)
    E, Wd = DK["E"], DK["W"]
    dE = b.math("SUBTRACT", t, E["tc"] - E["hw"])
    dW = b.math("SUBTRACT", t, Wd["tc"] - Wd["hw"])
    lw = b.mix(isE, Wd["lw"], E["lw"], "FLOAT")
    d = b.mix(isE, dW, dE, "FLOAT")
    width = b.mix(isE, 2 * Wd["hw"], 2 * E["hw"], "FLOAT")
    xl = b.math("MULTIPLY", b.math("FRACT", b.math("DIVIDE", d, lw)), lw)
    dk = b.math("MINIMUM", d, b.math("SUBTRACT", width, d))
    return xl, lw, dk


def asphalt_material(name):
    m, b, bsdf, out = new_mat(name)
    c = common(b)
    pw = c["pw"]
    vA = b.vmath("SCALE", pw, scale=1 / 3.0)
    rot = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    rot.inputs["Angle"].default_value = math.radians(53)
    b.link(pw, rot.inputs["Vector"])
    vB = b.vmath("ADD", b.vmath("SCALE", rot.outputs[0], scale=1 / 3.9), (0.31, 0.77, 0))
    nf = b.noise(pw, 1 / 9.0, 3, 0.6)
    tf = b.mr(nf, 0.42, 0.58)
    col = b.mix(tf, b.image(tex("asphalt_02", "diff"), vA, "FLAT"), b.image(tex("asphalt_02", "diff"), vB, "FLAT"))
    rgh = b.mix(tf, b.sepc(b.image(tex("asphalt_02", "rough"), vA, "FLAT"))[0],
                b.sepc(b.image(tex("asphalt_02", "rough"), vB, "FLAT"))[0], "FLOAT")
    dsp = b.mix(tf, b.sepc(b.image(tex("asphalt_02", "disp"), vA, "FLAT"))[0],
                b.sepc(b.image(tex("asphalt_02", "disp"), vB, "FLAT"))[0], "FLOAT")
    n1 = b.noise(pw, 1 / 14.0, 3, 0.5)
    n2 = b.noise(pw, 1 / 0.9, 5, 0.6)
    # the texture's big cracks are too loud for a resurfaced city bridge: pull the colour toward its mean
    col = b.mix(0.45, col, (0.17, 0.165, 0.16, 1))
    col = b.hsv(col, 0.5, 0.8, b.math("MULTIPLY_ADD", n1, 0.2, 0.48))
    xl, lw, dk = lane_coords(b, c["t"])
    off = b.math("ABSOLUTE", b.math("SUBTRACT", xl, b.math("MULTIPLY", lw, 0.5)))
    wheel = b.mr(b.math("ABSOLUTE", b.math("SUBTRACT", off, 0.85)), 0.45, 0.12)
    oil = b.math("MULTIPLY", b.mr(off, 0.45, 0.1), b.mr(b.noise(pw, 1 / 0.7, 4, 0.6), 0.52, 0.68))
    col = b.mul_col(b.math("MULTIPLY", wheel, 0.55), col, (0.72, 0.72, 0.72, 1))
    col = b.mul_col(b.math("MULTIPLY", oil, 0.7), col, (0.45, 0.44, 0.42, 1))
    # patch repairs: square-ish cells of newer, darker asphalt
    vo = b.node("ShaderNodeTexVoronoi", distance="CHEBYCHEV")
    vo.inputs["Scale"].default_value = 0.16
    b.link(pw, vo.inputs["Vector"])
    patch = b.math("GREATER_THAN", b.sepc(vo.outputs["Color"])[0], 0.86)
    col = b.mul_col(b.math("MULTIPLY", patch, 0.8), col, (0.62, 0.62, 0.63, 1))
    # wind-blown beach sand and dust along the kerbs
    dust = b.math("MULTIPLY", b.mr(dk, 0.75, 0.05), b.mr(n2, 0.25, 0.7, 0.35, 1.0))
    col = b.mix(b.math("MULTIPLY", dust, 0.75), col, (0.42, 0.38, 0.31, 1))
    b.link(col, bsdf.inputs["Base Color"])
    rough = b.math("SUBTRACT", b.math("MULTIPLY_ADD", rgh, 0.25, 0.72), b.math("ADD", b.math("MULTIPLY", wheel, 0.1),
                                                                            b.math("MULTIPLY", oil, 0.2)))
    b.link(b.math("ADD", rough, b.math("MULTIPLY", dust, 0.12)), bsdf.inputs["Roughness"])
    bump = b.node("ShaderNodeBump", in_Strength=0.35, in_Distance=0.012)
    b.link(b.math("SUBTRACT", dsp, b.math("MULTIPLY", wheel, 0.15)), bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    return m


def marking_material(name):
    m, b, bsdf, out = new_mat(name)
    c = common(b)
    pw = c["pw"]
    n1 = b.noise(pw, 1 / 0.35, 6, 0.65)
    n2 = b.noise(pw, 1 / 5.0, 3, 0.5)
    n3 = b.noise(pw, 1 / 0.06, 3, 0.5)
    col = b.vmath("SCALE", (0.76, 0.75, 0.71), scale=b.math("MULTIPLY_ADD", n2, 0.25, 0.78))
    col = b.mul_col(b.mr(n1, 0.45, 0.8, 0.0, 0.5), col, (0.55, 0.53, 0.5, 1))
    keep = b.mr(b.math("ADD", b.math("MULTIPLY", n1, 0.8), b.math("MULTIPLY", n3, 0.35)),
                b.math("MULTIPLY_ADD", n2, 0.35, 0.18), b.math("MULTIPLY_ADD", n2, 0.35, 0.24))
    b.link(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.5
    bump = b.node("ShaderNodeBump", in_Strength=0.3, in_Distance=0.002)
    b.link(n3, bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    tr = b.node("ShaderNodeBsdfTransparent")
    mx = b.node("ShaderNodeMixShader")
    b.link(keep, mx.inputs[0])
    b.link(tr.outputs[0], mx.inputs[1])
    b.link(bsdf.outputs[0], mx.inputs[2])
    b.link(mx.outputs[0], out.inputs["Surface"])
    return m


def footpath_material(name):
    m, b, bsdf, out = new_mat(name)
    c = common(b)
    v = b.vmath("SCALE", c["pobj"], scale=1 / 5.4)
    vc = b.vmath("SCALE", c["pobj"], scale=1 / 2.71)
    n1 = b.noise(c["pw"], 1 / 5.0, 3, 0.5)
    col = b.mix(b.mr(n1, 0.3, 0.7, 0.35, 0.75), b.image(tex("concrete_pavement", "diff"), v),
                b.image(tex("concrete_wall_008", "diff"), vc))
    rg = b.sepc(b.image(tex("concrete_pavement", "rough", False), v))[0]
    n2 = b.noise(c["pw"], 1 / 0.8, 5, 0.6)
    col = b.hsv(col, 0.5, 0.6, b.math("MULTIPLY_ADD", n1, 0.25, 0.62))
    g = ao_grime(b, 0.3)
    col = b.mul_col(b.math("MULTIPLY", g, 0.9), col, (0.40, 0.38, 0.33, 1))
    col = b.mix(b.math("MULTIPLY", b.mr(n2, 0.45, 0.75), 0.45), col, (0.46, 0.42, 0.35, 1))
    col = b.mul_col(b.math("MULTIPLY", b.mr(n1, 0.55, 0.8), 0.6), col, (0.55, 0.53, 0.5, 1))
    b.link(col, bsdf.inputs["Base Color"])
    b.link(b.math("MULTIPLY_ADD", rg, 0.2, 0.75), bsdf.inputs["Roughness"])
    bump = b.node("ShaderNodeBump", in_Strength=0.4, in_Distance=0.006)
    b.link(b.lum(col), bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    return m


def metal_material(name, base, metallic, rough, rust_amt=0.3, rust_scale=2.2, streaky=False):
    m, b, bsdf, out = new_mat(name)
    c = common(b)
    v = b.vmath("SCALE", c["pobj"], scale=1 / rust_scale)
    rc = b.image(tex("rust_coarse_01", "diff"), v)
    n1 = b.noise(c["pobj"], 1 / 0.6, 5, 0.65)
    if streaky:
        rmask = b.math("MULTIPLY", streaks(b, c["pobj"], 9.0, 0.5, 0.55, 0.8, seed=2.2),
                       b.mr(c["objz"], 1.5, 0.0, 0.3, 1.0))
    else:
        rmask = b.mr(n1, 0.62 - rust_amt * 0.3, 0.75 - rust_amt * 0.3)
    rmask = b.math("MULTIPLY", rmask, min(1.0, rust_amt * 2.5))
    col = b.mix(rmask, base, rc)
    g = ao_grime(b, 0.2)
    col = b.mul_col(b.math("MULTIPLY", g, 0.7), col, (0.4, 0.38, 0.35, 1))
    b.link(col, bsdf.inputs["Base Color"])
    b.link(b.mix(rmask, metallic, 0.0, "FLOAT"), bsdf.inputs["Metallic"])
    b.link(b.mix(rmask, rough, 0.85, "FLOAT"), bsdf.inputs["Roughness"])
    bump = b.node("ShaderNodeBump", in_Strength=0.25, in_Distance=0.003)
    b.link(b.math("MULTIPLY", rmask, n1), bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    return m


def plain_material(name, col, rough, metallic=0.0, emit=None):
    m, b, bsdf, out = new_mat(name)
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    return m


def median_material(name):
    m, b, bsdf, out = new_mat(name)
    c = common(b)
    pw = c["pw"]
    vs = b.vmath("SCALE", pw, scale=1 / 3.0)
    vg = b.vmath("SCALE", pw, scale=1 / 2.0)
    n1 = b.noise(pw, 1 / 1.6, 5, 0.6)
    gm = b.mr(n1, 0.45, 0.6)
    col = b.mix(gm, b.image(tex("park_dirt", "diff"), vs, "FLAT"), b.image(tex("sparse_grass", "diff"), vg, "FLAT"))
    col = b.hsv(col, 0.5, 0.85, 0.85)
    b.link(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.92
    bump = b.node("ShaderNodeBump", in_Strength=0.6, in_Distance=0.02)
    b.link(b.mix(gm, b.sepc(b.image(tex("park_dirt", "disp"), vs, "FLAT"))[0],
                 b.sepc(b.image(tex("sparse_grass", "disp"), vg, "FLAT"))[0], "FLOAT"), bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    return m


MAT = dict(
    median=median_material("M_BR_MedianSoil"),
    paint=paint_material("M_BR_PaintedConcrete"),
    kerb=paint_material("M_BR_KerbPaint", kerb=True),
    conc=concrete_material("M_BR_Concrete"),
    foot=footpath_material("M_BR_Footpath"),
    asphalt=asphalt_material("M_BR_Asphalt"),
    marking=marking_material("M_BR_Marking"),
    steel=metal_material("M_BR_SteelJoint", (0.16, 0.16, 0.16, 1), 0.85, 0.4, 0.45),
    rubber=plain_material("M_BR_Rubber", (0.022, 0.022, 0.022, 1), 0.85),
    iron=metal_material("M_BR_CastIron", (0.11, 0.10, 0.095, 1), 0.55, 0.6, 0.45, 0.8),
    pit=plain_material("M_BR_GullyPit", (0.012, 0.011, 0.009, 1), 1.0),
    pole=metal_material("M_BR_PolePaint", (0.46, 0.47, 0.47, 1), 0.15, 0.45, 0.4, 2.2, streaky=True),
    lamp=plain_material("M_BR_LampHousing", (0.30, 0.31, 0.32, 1), 0.38, 0.7),
    lens=plain_material("M_BR_LampLens", (0.72, 0.72, 0.70, 1), 0.12),
    plaque=plain_material("M_BR_Plaque", (0.07, 0.07, 0.068, 1), 0.35),
)
SLOT = {}


def set_mats(me, keys):
    for k in keys:
        me.materials.append(MAT[k])
    return {k: i for i, k in enumerate(keys)}


# ======================================================================= mesh helpers
def finish(bm, name, keys, smooth_angle=None, uv_scale=1.0):
    """recalc normals, metre box-UVs, optional smoothing by angle -> mesh"""
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        sg = 1.0 if n[ax] >= 0 else -1.0
        for lp in f.loops:
            co = lp.vert.co
            if ax == 0:
                lp[uvl].uv = (co.y * sg * uv_scale, co.z * uv_scale)
            elif ax == 1:
                lp[uvl].uv = (-co.x * sg * uv_scale, co.z * uv_scale)
            else:
                lp[uvl].uv = (co.x * uv_scale, co.y * sg * uv_scale)
        if smooth_angle is not None:
            f.smooth = True
    if smooth_angle is not None:
        for e in bm.edges:
            if len(e.link_faces) == 2:
                e.smooth = e.calc_face_angle(0.0) < math.radians(smooth_angle)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    set_mats(me, keys)
    me.validate()
    return me


def obj(name, me, collection, matrix=None, props=None):
    ob = bpy.data.objects.new(name, me)
    if matrix is not None:
        ob.matrix_world = matrix
    collection.objects.link(ob)
    for k, v in (props or {}).items():
        ob[k] = v
    return ob


def loft(bm, rings, kinds, slot, cap=True, cap_slot=None):
    """rings: list of lists of Vector (same length, closed); kinds[j] = material key of segment j -> j+1"""
    vr = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(rings[0])
    for i in range(len(vr) - 1):
        a, b_ = vr[i], vr[i + 1]
        for j in range(n):
            j2 = (j + 1) % n
            f = bm.faces.new((a[j], a[j2], b_[j2], b_[j]))
            f.material_index = slot[kinds[j]]
    if cap:
        for r in (vr[0], vr[-1]):
            f = bm.faces.new(r)
            f.material_index = slot[cap_slot or kinds[0]]
    return vr


def add_box(bm, x0, x1, y0, y1, z0, z1, mi=0, bevel=0.0):
    vs = [bm.verts.new(p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                     (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
    fs = [bm.faces.new([vs[i] for i in q]) for q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
                                                     (2, 3, 7, 6), (3, 0, 4, 7))]
    for f in fs:
        f.material_index = mi
    if bevel > 0:
        es = list({e for f in fs for e in f.edges})
        bmesh.ops.bevel(bm, geom=es + vs, offset=bevel, segments=1, affect="EDGES", profile=0.5)
    return fs


def add_box_pts(bm, pts8, mi=0):
    """box from 8 points (bottom 4 ccw, top 4)"""
    vs = [bm.verts.new(p) for p in pts8]
    for q in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        f = bm.faces.new([vs[i] for i in q])
        f.material_index = mi


def add_cyl(bm, cx, cy, z0, z1, r0, r1=None, seg=12, mi=0, cap=True):
    r1 = r0 if r1 is None else r1
    ring = []
    for z, r in ((z0, r0), (z1, r1)):
        ring.append([bm.verts.new((cx + r * math.cos(2 * math.pi * i / seg), cy + r * math.sin(2 * math.pi * i / seg), z))
                     for i in range(seg)])
    for i in range(seg):
        f = bm.faces.new((ring[0][i], ring[0][(i + 1) % seg], ring[1][(i + 1) % seg], ring[1][i]))
        f.material_index = mi
    if cap:
        for r in ring:
            f = bm.faces.new(r)
            f.material_index = mi


def sweep(bm, pts, frames, prof, mi=0, cap=True):
    """pts: centre points, frames: (side, up) unit vectors per point, prof: list of (a, b) offsets -> loft"""
    rings = [[p + sd * a + up * bb for a, bb in pr] for p, (sd, up), pr in zip(pts, frames, prof)]
    kinds = ["k"] * len(rings[0])
    loft(bm, rings, kinds, {"k": mi}, cap=cap)


def chamf_rect(w, d, c):
    hw, hd = w / 2, d / 2
    return [(hw - c, hd), (-(hw - c), hd), (-hw, hd - c), (-hw, -(hd - c)), (-(hw - c), -hd), (hw - c, -hd), (hw, -(hd - c)),
            (hw, hd - c)]


# ======================================================================= deck cross-section rings
OUT_TOP = [("out", 3.10, "H", "paint"), ("out", 2.80, "H", "paint"), ("out", 2.80, 0.20, "foot"), ("out", 1.30, 0.20, "paint"),
           ("out", 1.30, 0.40, "paint"), ("out", 1.10, 0.40, "paint"), ("out", 1.10, 0.25, "paint"), ("out", 0.34, 0.25, "kerb"),
           ("out", 0.02, 0.25, "kerb"), ("out", 0.0, 0.23, "kerb"), ("out", 0.0, -0.06, "slab")]
IN_TOP = [("in", 0.0, -0.06, "kerb"), ("in", 0.0, 0.23, "kerb"), ("in", 0.02, 0.25, "kerb"), ("in", 0.34, 0.25, "paint"),
          ("in", 1.55, 0.25, "paint"), ("in", 1.55, "H", "paint"), ("in", 1.85, "H", "paint")]
BOT_IN = [("in", 1.85, -0.40, "conc"), ("in", 1.00, -0.40, "conc"), ("in", 1.00, -1.25, "conc"), ("in", 0.10, -1.25, "conc"),
          ("in", 0.10, -0.40, "conc")]
BOT_OUT = [("out", 0.10, -0.40, "conc"), ("out", 0.10, -1.25, "conc"), ("out", 1.00, -1.25, "conc"), ("out", 1.00, -0.70, "conc"),
           ("out", 3.06, -0.56, "conc"), ("out", 3.10, -0.52, "paint")]
DECK_RING = OUT_TOP + [("crown", 0, 0, "slab")] + IN_TOP + BOT_IN + BOT_OUT


def deck_ring_pts(dk, s, s0):
    pts, kinds = [], []
    e = ze(s, dk)
    for side, d, h, kind in DECK_RING:
        if side == "crown":
            t, z = dk["tc"], zd(s) - 0.06
        else:
            t = T(dk, side, d)
            z = e + (BAL_H if h == "H" else h)
        pts.append(loc(s, t, z, s0))
        kinds.append(kind)
    return pts, kinds


def build_deck_unit(dk, k):
    s0, s1 = SJ[k] + JG, SJ[k + 1] - JG
    n = int(math.ceil((s1 - s0) / 0.5))
    bm = bmesh.new()
    slot = {"paint": 0, "conc": 1, "slab": 1, "kerb": 2, "foot": 3}
    rings, kinds = [], None
    for s in np.linspace(s0, s1, n + 1):
        p, kinds = deck_ring_pts(dk, s, SJ[k])
        rings.append(p)
    loft(bm, rings, kinds, slot, cap=True, cap_slot="conc")
    # cross girders under every post + end diaphragms
    for f in list(POST_F) + [0.35 / LS, 1 - 0.35 / LS]:
        sc = SJ[k] + LS * f
        ta, tb = T(dk, "in", 0.08), T(dk, "out", 0.08)
        pts = []
        for zz in (-1.0, -0.39):
            for (ss, tt) in ((sc - 0.175, ta), (sc + 0.175, ta), (sc + 0.175, tb), (sc - 0.175, tb)):
                pts.append(loc(ss, tt, ze(ss, dk) + zz, SJ[k]))
        add_box_pts(bm, pts, 1)
    me = finish(bm, f"ME_deck_{dk['name']}_s{k + 1}", ["paint", "conc", "kerb", "foot"])
    return obj(f"BR_deck_{dk['name']}_span{k + 1}", me, C_DECK, frame(SJ[k]), {"joint_leak": 1, "road_dirt": 1})


def approach_ring(s, s0):
    """combined top ring across both carriageways (E outer -> W outer) + bottom; returns points, kinds, top flags"""
    E, Wd = DK["E"], DK["W"]
    k = ktaper(s)
    H = BAL_H if abs(s) <= S_PYL else 0.20
    seq = []
    for side, d, h, kind in OUT_TOP:
        seq.append((E, side, d, h, kind))
    seq.append((E, "crown", 0, 0, "slab"))
    seq += [(E, "in", 0.0, -0.06, "kerb"), (E, "in", 0.0, 0.23, "kerb"), (E, "in", 0.02, 0.25, "kerb"), (E, "in", 0.34, 0.25, "kerb"),
            (E, "in", 0.37, 0.17, "median")]
    seq += [(Wd, "in", 0.37, 0.17, "kerb"), (Wd, "in", 0.34, 0.25, "kerb"), (Wd, "in", 0.02, 0.25, "kerb"), (Wd, "in", 0.0, 0.23, "kerb"),
            (Wd, "in", 0.0, -0.06, "slab")]
    seq.append((Wd, "crown", 0, 0, "slab"))
    rev = [("out", 0.0, -0.06, "kerb"), ("out", 0.0, 0.23, "kerb"), ("out", 0.02, 0.25, "kerb"), ("out", 0.34, 0.25, "paint"),
           ("out", 1.10, 0.25, "paint"), ("out", 1.10, 0.40, "paint"), ("out", 1.30, 0.40, "paint"), ("out", 1.30, 0.20, "foot"),
           ("out", 2.80, 0.20, "paint"), ("out", 2.80, "H", "paint"), ("out", 3.10, "H", "paint")]
    seq += [(Wd,) + r for r in rev]
    pts, kinds, clamp_n = [], [], 0
    for dk, side, d, h, kind in seq:
        if side == "crown":
            t = dk["tc"]
            zdes, hh = zd(s), -0.06
        else:
            t = T(dk, side, d)
            hh = H if h == "H" else h
            zdes = ze(s, dk)
            if h == -0.06:
                zdes = road_des(s, t, dk)
        base = Bz(s, t, zdes)
        if abs(s) <= L:
            z = base + (hh * k if hh > 0 else hh)
            if hh >= 0:
                tz = terr(s, t) + 0.008
                if z < tz and abs(s) > abs(SA) + 1.0:
                    clamp_n += 1
                    z = tz
        else:
            z = base + (hh * k if hh > 0 else hh)
        pts.append(loc(s, t, z, s0))
        kinds.append(kind)
    # bottom: W outer -> E outer
    zb = min(ze(s, E), ze(s, Wd)) - 1.6
    if abs(s) > L - 8:
        zb = min(zb, min(terr(s, T(E, "out", 3.1)), terr(s, T(Wd, "out", 3.1))) - 1.0)
    kinds[-1] = "paint"  # W outer face
    pts.append(loc(s, T(Wd, "out", 3.10), zb, s0))
    kinds.append("conc")
    pts.append(loc(s, T(E, "out", 3.10), zb, s0))
    kinds.append("paint")  # E outer face back to the first point
    return pts, kinds, clamp_n


def build_approach(south):
    s0 = SA if south else SB
    if south:
        a, b_ = -(L + 0.4), SA - JG
    else:
        a, b_ = SB + JG, L + 0.4
    ss = set(np.round(np.arange(a, b_, 0.5), 4).tolist() + [a, b_, L * np.sign(a + b_), (L - 8) * np.sign(a + b_)])
    for sp in (S_PYL, -S_PYL):
        if a <= sp <= b_:
            ss.update([sp - 0.06, sp + 0.06])
    ss = sorted(x for x in ss if a <= x <= b_)
    bm = bmesh.new()
    slot = {"paint": 0, "conc": 1, "slab": 1, "kerb": 2, "foot": 3, "median": 4}
    rings, kinds, ncl = [], None, 0
    for s in ss:
        p, kinds, c = approach_ring(s, s0)
        rings.append(p)
        ncl += c
    loft(bm, rings, kinds, slot, cap=True, cap_slot="conc")
    me = finish(bm, f"ME_approach_{'S' if south else 'N'}", ["paint", "conc", "kerb", "foot", "median"])
    REPORT[f"approach_{'S' if south else 'N'}_terrain_clamped_points"] = ncl
    return obj(f"BR_approach_{'south' if south else 'north'}", me, C_DECK, frame(s0), {"joint_leak": 0, "road_dirt": 1})


for dk in DK.values():
    for k in range(NSP):
        build_deck_unit(dk, k)
build_approach(True)
build_approach(False)


# ======================================================================= asphalt, joints, gullies, markings
def road_z(s, t, dk):
    return Bz(s, t, road_des(s, t, dk))


GULLY_S = sorted(SJ[k] + LS * f for k in range(NSP) for f in GULLY_F)
JZ = 0.13


def build_asphalt(dk):
    a, b_ = -(L + 0.4), L + 0.4
    srows = set(np.round(np.arange(-L, L + 0.001, 0.5), 4).tolist() + [a, b_])
    for sj in SJ:
        srows.update([round(sj - JZ, 4), round(sj + JZ, 4)])
    for sg in GULLY_S:
        srows.update([round(sg - 0.3, 4), round(sg + 0.3, 4)])
    srows = sorted(srows)
    tcols = np.linspace(dk["tc"] - dk["hw"], dk["tc"] + dk["hw"], int(round(2 * dk["hw"] / 0.25)) + 1)
    bm = bmesh.new()
    grid = []
    for s in srows:
        row = []
        for t in tcols:
            row.append(bm.verts.new(loc(s, t, road_z(s, t, dk), 0.0)))
        grid.append(row)
    nt = len(tcols)
    holes = 0
    for i in range(len(srows) - 1):
        sm = 0.5 * (srows[i] + srows[i + 1])
        if any(abs(sm - sj) < JZ for sj in SJ):
            holes += 1
            continue
        gully = any(abs(sm - sg) < 0.3 for sg in GULLY_S)
        for j in range(nt - 1):
            if gully and (j == 0 or j == nt - 2):
                continue
            bm.faces.new((grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]))
    for v in [v for v in bm.verts if not v.link_faces]:
        bm.verts.remove(v)
    me = finish(bm, f"ME_asphalt_{dk['name']}", ["asphalt"], smooth_angle=30)
    return obj(f"BR_asphalt_{dk['name']}", me, C_DECK, frame(0.0))


def build_joint(dk, sj):
    bm = bmesh.new()
    prof = [(-0.13, 0.002, 0), (-0.03, 0.002, 0), (-0.03, -0.015, 1), (0.03, -0.015, 0), (0.03, 0.002, 0), (0.13, 0.002, 0),
            (0.13, -0.12, 0), (-0.13, -0.12, 0)]
    kinds = ["steel", "steel", "rubber", "steel", "steel", "steel", "steel", "steel"]
    cols = [dk["tc"] - dk["hw"], dk["tc"], dk["tc"] + dk["hw"]]
    rings = []
    for t in cols:
        rings.append([loc(sj + x, t, road_des(sj + x, t, dk) + z, sj) for x, z, _ in prof])
    loft(bm, rings, kinds, {"steel": 0, "rubber": 1}, cap=True, cap_slot="steel")
    # bolt heads on both edge beams
    nb = int(2 * dk["hw"] / 0.3)
    for i in range(nb):
        t = dk["tc"] - dk["hw"] + 0.15 + i * 0.3
        for x in (-0.085, 0.085):
            p = loc(sj + x, t, road_des(sj + x, t, dk) + 0.002, sj)
            add_cyl(bm, p.x, p.y, p.z - 0.002, p.z + 0.007, 0.022, 0.018, seg=6, mi=0)
    me = finish(bm, f"ME_joint_{dk['name']}_{sj:+.1f}", ["steel", "rubber"])
    return obj(f"BR_expjoint_{dk['name']}_{SJ.index(sj)}", me, C_DECK, frame(sj))


def gully_module():
    bm = bmesh.new()
    # frame 0.6 (x) by 0.25 (y, from the kerb face y=0 into the road y>0), top at +0.004
    add_box(bm, -0.30, 0.30, 0.0, 0.03, -0.05, 0.004, 0)
    add_box(bm, -0.30, 0.30, 0.22, 0.25, -0.05, 0.004, 0)
    add_box(bm, -0.30, -0.27, 0.031, 0.219, -0.05, 0.004, 0)   # 1 mm clear of the long sides: no shared vertices
    add_box(bm, 0.27, 0.30, 0.031, 0.219, -0.05, 0.004, 0)
    for i in range(9):
        x = -0.24 + i * 0.06
        add_box(bm, x - 0.012, x + 0.012, 0.031, 0.219, -0.03, 0.002, 0)
    # pit (dark tray)
    add_box(bm, -0.269, 0.269, 0.032, 0.218, -0.055, -0.051, 1)
    return finish(bm, "MOD_gully", ["iron", "pit"])


def spout_module():
    bm = bmesh.new()
    add_cyl(bm, 0, 0, -0.03, 0.0, 0.11, seg=16, mi=0)
    add_cyl(bm, 0, 0, -0.72, -0.03, 0.075, seg=16, mi=0, cap=False)
    add_cyl(bm, 0, 0, -0.78, -0.72, 0.085, seg=16, mi=0)
    return finish(bm, "MOD_spout", ["iron"], smooth_angle=40)


def build_markings(dk):
    bm = bmesh.new()

    def strip(sa, sb, t0, t1):
        if sb - sa < 0.05:
            return
        n = max(1, int(math.ceil((sb - sa) / 0.5)))
        ss_ = np.linspace(sa, sb, n + 1)
        rows = [[bm.verts.new(loc(s, t, road_z(s, t, dk) + 0.003, 0.0)) for t in (t0, t1)] for s in ss_]
        for i in range(n):
            bm.faces.new((rows[i][0], rows[i][1], rows[i + 1][1], rows[i + 1][0]))

    cuts = sorted([(sj - JZ - 0.05, sj + JZ + 0.05) for sj in SJ])

    def pieces(sa, sb):
        out, cur = [], sa
        for c0, c1 in cuts:
            if c1 < cur or c0 > sb:
                continue
            if c0 > cur:
                out.append((cur, min(c0, sb)))
            cur = max(cur, c1)
        if cur < sb:
            out.append((cur, sb))
        return out

    tc, hw = dk["tc"], dk["hw"]
    s_end = L - 0.5
    for sgn in (-1, 1):  # edge lines
        tcen = tc + sgn * (hw - 0.35 - 0.09)
        for a, b_ in pieces(-s_end, s_end):
            strip(a, b_, tcen - 0.09, tcen + 0.09)
    for i in (1, 2):     # dashed lane lines
        tl = tc - hw + i * dk["lw"]
        s = -s_end + (1.0 if dk["o"] > 0 else 4.0)
        while s < s_end:
            for a, b_ in pieces(s, min(s + 3.0, s_end)):
                strip(a, b_, tl - 0.06, tl + 0.06)
            s += 8.0
    me = finish(bm, f"ME_markings_{dk['name']}", ["marking"])
    return obj(f"BR_markings_{dk['name']}", me, C_DECK, frame(0.0))


ME_GULLY = gully_module()
ME_SPOUT = spout_module()
for dk in DK.values():
    build_asphalt(dk)
    build_markings(dk)
    for sj in SJ:
        build_joint(dk, sj)
    for gi, sg in enumerate(GULLY_S):
        for side in ("out", "in"):
            t_k = T(dk, side, 0.0)
            inward = -1.0 if (dk["o"] > 0) == (side == "out") else 1.0   # direction of the carriageway from this kerb (in t)
            org = W(sg, t_k, road_z(sg, t_k, dk))
            ydir = N * inward
            m = basis_matrix(org, ydir.cross(Vector((0, 0, 1))) * -1.0)
            # basis_matrix gives y = z x x; make sure local +y points into the carriageway
            if (m.col[1].to_3d().dot(ydir)) < 0:
                m = basis_matrix(org, ydir.cross(Vector((0, 0, 1))))
            obj(f"BR_gully_{dk['name']}_{side}_{gi:02d}", ME_GULLY, C_DECK, m)
            ts = T(dk, side, -0.15)
            obj(f"BR_spout_{dk['name']}_{side}_{gi:02d}", ME_SPOUT, C_STR,
                Matrix.Translation(W(sg, ts, ze(sg, dk) - 0.40)))


# ======================================================================= piers, abutments, bearings
def bearing_module():
    bm = bmesh.new()
    add_box(bm, -0.30, 0.30, -0.35, 0.35, 0.0, 0.09, 0, bevel=0.01)
    add_box(bm, -0.23, 0.23, -0.28, 0.28, 0.09, 0.11, 1)
    add_box(bm, -0.20, 0.20, -0.25, 0.25, 0.11, 0.18, 2, bevel=0.012)
    add_box(bm, -0.23, 0.23, -0.28, 0.28, 0.18, 0.205, 1)
    return finish(bm, "MOD_bearing", ["conc", "steel", "rubber"])


ME_BEAR = bearing_module()


def stadium(hl, r, seg=10):
    """closed ring in (a, b): straight sides along a in [-hl, hl], semicircle ends of radius r"""
    pts = []
    for i in range(seg + 1):
        ang = -math.pi / 2 + math.pi * i / seg
        pts.append((hl + r * math.cos(ang), r * math.sin(ang)))
    for i in range(seg + 1):
        ang = math.pi / 2 + math.pi * i / seg
        pts.append((-hl + r * math.cos(ang), r * math.sin(ang)))
    return pts


def build_pier(dk, k):
    sj = SJ[k]
    ztop = ze(sj, dk) - 1.25 - 0.205
    cap_bot = ztop - 0.8
    bm = bmesh.new()
    hl = dk["hw"] + 0.25
    rings = []
    for z, r, ext in ((-3.3, 0.75, 0.10), (cap_bot + 0.02, 0.65, 0.0)):
        ring = [loc(sj + bb, dk["tc"] + a * (1 if a >= 0 else 1), z, sj) for a, bb in stadium(hl + ext, r)]
        rings.append(ring)
    loft(bm, rings, ["conc"] * len(rings[0]), {"conc": 1, "paint": 0}, cap=True)
    # cap (painted): chamfered bottom edges, along t
    ext = dk["hw"] + 1.45
    prof = [(-0.95, ztop), (0.95, ztop), (0.95, ztop - 0.62), (0.80, ztop - 0.8), (-0.80, ztop - 0.8), (-0.95, ztop - 0.62)]
    rings = [[loc(sj + x, t, z, sj) for x, z in prof] for t in (dk["tc"] - ext, dk["tc"] + ext)]
    loft(bm, rings, ["paint"] * len(prof), {"conc": 1, "paint": 0}, cap=True)
    me = finish(bm, f"ME_pier_{dk['name']}_{k}", ["paint", "conc"], smooth_angle=40)
    ob = obj(f"BR_pier_{dk['name']}_{k}", me, C_STR, frame(sj), {"joint_leak": 1, "cap_z": ztop})
    for side in ("out", "in"):
        tg = T(dk, side, 0.55)
        for dx in (-0.45, 0.45):
            obj(f"BR_bearing_{dk['name']}_{k}_{side}_{'a' if dx < 0 else 'b'}", ME_BEAR, C_STR,
                Matrix.Translation(W(sj + dx, tg, ztop)) @ Matrix.Rotation(YAW, 4, "Z"))
    return ob


def build_abutment(south):
    E, Wd = DK["E"], DK["W"]
    sj = SA if south else SB
    sg = -1.0 if south else 1.0       # landward direction in s
    zsh = min(ze(sj, E), ze(sj, Wd)) - 1.25 - 0.205
    t0, t1 = T(Wd, "out", 3.10) - 0.35, T(E, "out", 3.10) + 0.35
    bm = bmesh.new()
    front, back = sj - sg * 0.9, sj + sg * 0.6
    sa_, sb_ = sorted((front, back))
    add_box(bm, sa_ - sj, sb_ - sj, -t1, -t0, -3.3, zsh, 0)
    # ballast wall behind the bearing shelf up to under the approach slab
    ba, bb = sorted((sj + sg * 0.04, sj + sg * 0.6))
    add_box(bm, ba - sj, bb - sj, -t1, -t0, zsh - 0.01, zd(sj) - 0.30, 0)
    # wing walls (U abutment) along both outer edges, top following the profile 0.5 m below the deck edge
    for dk in (E, Wd):
        te = T(dk, "out", 3.10)
        ta, tb = sorted((te - dk["o"] * 0.40, te + dk["o"] * 0.35))
        wa, wb = sorted((sj - sg * 0.9, sj + sg * 7.4))
        n = 8
        ss_ = np.linspace(wa, wb, n + 1)
        rings = []
        for s in ss_:
            zt = ze(s, dk) - 0.50
            rings.append([loc(s, ta, -3.3, sj), loc(s, tb, -3.3, sj), loc(s, tb, zt, sj), loc(s, ta, zt, sj)])
        loft(bm, rings, ["c"] * 4, {"c": 0}, cap=True)
    me = finish(bm, f"ME_abutment_{'S' if south else 'N'}", ["conc"])
    obj(f"BR_abutment_{'south' if south else 'north'}", me, C_STR, frame(sj), {"joint_leak": 1, "cap_z": zsh})
    for dk in (E, Wd):
        for side in ("out", "in"):
            tg = T(dk, side, 0.55)
            obj(f"BR_bearing_{dk['name']}_abut{'S' if south else 'N'}_{side}", ME_BEAR, C_STR,
                Matrix.Translation(W(sj - sg * 0.45, tg, zsh)) @ Matrix.Rotation(YAW, 4, "Z"))
    return zsh


for dk in DK.values():
    for k in range(1, NSP):
        build_pier(dk, k)
REPORT["abutment_shelf_z"] = [build_abutment(True), build_abutment(False)]


# ======================================================================= arches
def arch_module():
    bm = bmesh.new()
    xa, xb = 0.55, LS - 0.55
    R, zf = 5.0, 0.75

    def main_c(q):
        return Vector((xa + q * (xb - xa), 0.0, zf + R * 4 * q * (1 - q)))

    def frames_xz(fn, q, dx):
        d = Vector((dx, 0.0, (fn(q + 1e-4).z - fn(q - 1e-4).z) / 2e-4))
        tng = d.normalized()
        up = Vector((-tng.z, 0.0, tng.x))
        return Vector((0, 1, 0)), up

    nq = 72
    qs = np.linspace(-0.012, 1.012, nq + 1)
    pts, frs, prof = [], [], []
    for q in qs:
        pts.append(main_c(q))
        frs.append(frames_xz(main_c, q, xb - xa))
        qq = min(max(q, 0), 1)
        D = 0.85 + 0.30 * (1 - math.sin(math.pi * qq)) ** 1.5
        prof.append(chamf_rect(0.62, D, 0.04))
    sweep(bm, pts, frs, prof, 0)
    # LED conduits along both upper edges
    qs2 = np.linspace(0.03, 0.97, 60)
    for sy in (-1, 1):
        cp, cf, cpr = [], [], []
        for q in qs2:
            sd, up = frames_xz(main_c, q, xb - xa)
            D = 0.85 + 0.30 * (1 - math.sin(math.pi * q)) ** 1.5
            cp.append(main_c(q) + up * (D / 2 + 0.022) + sd * (sy * 0.24))
            cf.append((sd, up))
            cpr.append([(0.022 * math.cos(a), 0.022 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 7)[:-1]])
        sweep(bm, cp, cf, cpr, 0)
    # inner rib
    xa2, xb2, R2, zf2 = 1.0, LS - 1.0, 3.5, 0.70

    def inner_c(q):
        return Vector((xa2 + q * (xb2 - xa2), 0.0, zf2 + R2 * 4 * q * (1 - q)))

    qs = np.linspace(-0.01, 1.01, 61)
    sweep(bm, [inner_c(q) for q in qs], [frames_xz(inner_c, q, xb2 - xa2) for q in qs],
          [chamf_rect(0.42, 0.38, 0.03)] * len(qs), 0)
    # posts
    for f in POST_F:
        x = LS * f
        q = (x - xa) / (xb - xa)
        ztop = main_c(q).z
        add_box(bm, x - 0.20, x + 0.20, -0.22, 0.22, -0.15, ztop, 0, bevel=0.022)
    # foot blocks (half at each end, joint gap between spans)
    for x0, x1 in ((0.02, 1.25), (LS - 1.25, LS - 0.02)):
        add_box(bm, x0, x1, -0.42, 0.42, -0.15, 1.45, 0, bevel=0.03)
    # power cable of the 2010 LED lighting: along the plinth, up post 4 to the rib (clipped every 0.8 m)
    cab = [Vector((x, -0.34, 0.016)) for x in np.linspace(1.3, LS - 1.3, 40)]
    x4 = LS * POST_F[3]
    zr = main_c((x4 - xa) / (xb - xa)).z - 0.45
    cab2 = [Vector((x4 + 0.0, -0.232, z)) for z in np.linspace(0.05, zr, 12)]
    for path in (cab, cab2):
        frs = []
        for i, p in enumerate(path):
            tg = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
            ref = Vector((0, 0, 1)) if abs(tg.z) < 0.9 else Vector((1, 0, 0))
            sd = ref.cross(tg).normalized()
            frs.append((sd, tg.cross(sd).normalized()))
        sweep(bm, path, frs, [[(0.011 * math.cos(a), 0.011 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 7)[:-1]]] * len(path), 1)
    for x in np.arange(1.5, LS - 1.3, 0.8):
        add_box(bm, x - 0.01, x + 0.01, -0.36, -0.32, 0.0, 0.03, 1)
    me = finish(bm, "MOD_arch_span", ["paint", "rubber"], smooth_angle=35)
    return me, main_c


ME_ARCH, MAIN_C = arch_module()
CROWN_Z = MAIN_C(0.5).z - 0.85 / 2


def plinth_z(s, dk):
    return ze(s, dk) + 0.25


ARCH_LINES = []
for dk in DK.values():
    for side in ("out", "in"):
        ARCH_LINES.append((dk, side, T(dk, side, 0.55)))

for dk, side, ta in ARCH_LINES:
    for k in range(NSP):
        m = chord_matrix(SJ[k], SJ[k + 1], ta, plinth_z(SJ[k], dk), plinth_z(SJ[k + 1], dk))
        obj(f"BR_arch_{dk['name']}_{side}_span{k + 1}", ME_ARCH, C_ARC, m, {"splash": 1})


# ======================================================================= balustrades and pylons
BAY = 2.5


def baluster_bay_module(with_post=True, post_only=False):
    bm = bmesh.new()
    if with_post or post_only:
        add_box(bm, -0.15, 0.15, -0.15, 0.15, -0.02, 0.80, 0, bevel=0.015)
        add_box(bm, -0.17, 0.17, -0.17, 0.17, 0.80, 0.855, 0, bevel=0.012)
        add_box(bm, -0.135, 0.135, -0.135, 0.135, 0.855, 0.885, 0, bevel=0.01)
    if not post_only:
        # sub-base and rail
        add_box(bm, 0.15, BAY - 0.15, -0.12, 0.12, -0.01, 0.05, 0, bevel=0.01)
        rail = [(0.12, 0.0), (0.12, 0.08), (0.09, 0.115), (-0.09, 0.115), (-0.12, 0.08), (-0.12, 0.0)]
        rings = [[Vector((x, -a, 0.63 + bb)) for a, bb in rail] for x in (0.15, BAY - 0.15)]
        loft(bm, rings, ["k"] * len(rail), {"k": 0}, cap=True)
        prof = [(0.0, 0.060), (0.055, 0.060), (0.065, 0.047), (0.10, 0.043), (0.17, 0.060), (0.25, 0.066), (0.33, 0.058),
                (0.41, 0.044), (0.47, 0.037), (0.51, 0.044), (0.54, 0.055), (0.58, 0.058)]
        nbal = 8
        for i in range(nbal):
            x = 0.15 + (i + 0.5) * (BAY - 0.30) / nbal
            rings = []
            for h, r in prof:
                # square baluster section with small chamfers (faces parallel to the rail, as on the real bridge)
                c_ = 0.2 * r
                sq = [(r, -r + c_), (r, r - c_), (r - c_, r), (-r + c_, r), (-r, r - c_), (-r, -r + c_), (-r + c_, -r), (r - c_, -r)]
                rings.append([Vector((x + a_, b2, 0.05 + h)) for a_, b2 in sq])
            loft(bm, rings, ["k"] * 8, {"k": 0}, cap=True)
    return finish(bm, "MOD_post" if post_only else "MOD_baluster_bay", ["paint"])


ME_BAY = baluster_bay_module()
ME_POST = baluster_bay_module(post_only=True)


def bal_line(name, dk, side, d_center, s_a, s_b):
    t = T(dk, side, d_center)

    def zb(s):
        H = BAL_H if abs(s) <= S_PYL else 0.20
        return Bz(s, t, ze(s, dk)) + H * ktaper(s) if abs(s) > min(abs(SA), abs(SB)) else ze(s, dk) + H

    n = max(1, int(round((s_b - s_a) / BAY)))
    bay = (s_b - s_a) / n
    for i in range(n):
        s0 = s_a + i * bay
        s1 = s0 + bay
        m = chord_matrix(s0, s1, t, zb(s0), zb(s1)) @ Matrix.Scale(bay / BAY, 4, Vector((1, 0, 0)))
        obj(f"BR_bal_{name}_{i:03d}", ME_BAY, C_RAIL, m, {"splash": 0})
    m = chord_matrix(s_b, s_b + 1.0, t, zb(s_b), zb(s_b))
    obj(f"BR_bal_{name}_endpost", ME_POST, C_RAIL, m)


def pylon_module(plaque=False):
    bm = bmesh.new()
    add_box(bm, -0.55, 0.55, -0.55, 0.55, -0.20, 0.35, 0, bevel=0.02)
    add_box(bm, -0.445, 0.445, -0.445, 0.445, 0.35, 2.30, 0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_box(bm, sx * 0.475 - 0.075, sx * 0.475 + 0.075, sy * 0.475 - 0.075, sy * 0.475 + 0.075, 0.35, 2.30, 0, bevel=0.01)
    add_box(bm, -0.475, 0.475, -0.475, 0.475, 0.35, 0.50, 0, bevel=0.01)
    add_box(bm, -0.475, 0.475, -0.475, 0.475, 2.12, 2.30, 0, bevel=0.01)
    add_box(bm, -0.58, 0.58, -0.58, 0.58, 2.30, 2.42, 0, bevel=0.02)
    pts = [(-0.50, -0.50, 2.42), (0.50, -0.50, 2.42), (0.50, 0.50, 2.42), (-0.50, 0.50, 2.42),
           (-0.30, -0.30, 2.62), (0.30, -0.30, 2.62), (0.30, 0.30, 2.62), (-0.30, 0.30, 2.62)]
    add_box_pts(bm, pts, 0)
    if plaque:
        add_box(bm, -0.24, 0.24, 0.445, 0.47, 0.95, 1.70, 1, bevel=0.005)
    return finish(bm, "MOD_pylon_plaque" if plaque else "MOD_pylon", ["paint", "plaque"])


ME_PYL = pylon_module()
ME_PYLP = pylon_module(plaque=True)

for dk in DK.values():
    bal_line(f"{dk['name']}_out", dk, "out", 2.95, -S_PYL + 0.55, S_PYL - 0.55)
    bal_line(f"{dk['name']}_in", dk, "in", 1.70, SA + 0.1, SB - 0.1)
    # end pylons of the arch lines (both abutments) and outer corner pylons with plaques
    for side in ("out", "in"):
        ta = T(dk, side, 0.55)
        for sj, sg in ((SA, -1), (SB, 1)):
            sp = sj + sg * 0.55
            obj(f"BR_pylon_{dk['name']}_{side}_{'S' if sg < 0 else 'N'}", ME_PYL, C_RAIL,
                Matrix.Translation(W(sp, ta, plinth_z(sp, dk) - 0.01)) @ Matrix.Rotation(YAW, 4, "Z"), {"splash": 1})
    tb = T(dk, "out", 2.95)
    for sg in (-1, 1):
        sp = sg * S_PYL
        rot = Matrix.Rotation(YAW + (math.pi if dk["o"] > 0 else 0.0), 4, "Z")   # plaque (+y local) faces outward
        obj(f"BR_pylon_corner_{dk['name']}_{'S' if sg < 0 else 'N'}", ME_PYLP, C_RAIL,
            Matrix.Translation(W(sp, tb, Bz(sp, tb, ze(sp, dk)) + 0.20)) @ rot, {"splash": 1})


# ======================================================================= lights
def pole_module():
    bm = bmesh.new()
    add_box(bm, -0.22, 0.22, -0.22, 0.22, 0.0, 0.025, 0, bevel=0.005)
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_cyl(bm, sx * 0.16, sy * 0.16, 0.0, 0.07, 0.018, seg=6, mi=0)
            add_cyl(bm, sx * 0.16, sy * 0.16, 0.025, 0.045, 0.03, seg=6, mi=0)
    add_cyl(bm, 0, 0, 0.0, 10.0, 0.105, 0.05, seg=8, mi=0)
    add_box(bm, 0.085, 0.11, -0.05, 0.05, 0.6, 1.1, 0)    # door
    # curved arm toward +y: quarter bend then straight, 2.3 m reach, rising 0.6 m
    pts, frs, pr = [], [], []
    for i in range(25):
        a = i / 24
        y = 2.3 * a
        z = 9.6 + 0.9 * math.sin(math.pi * 0.5 * min(a * 2.2, 1.0)) - 0.25 * a
        pts.append(Vector((0, y, z)))
    for i, p in enumerate(pts):
        q = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
        tg = q.normalized()
        sd = Vector((1, 0, 0))
        up = sd.cross(tg).normalized()
        frs.append((sd, up))
        pr.append([(0.032 * math.cos(a), 0.032 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 9)[:-1]])
    sweep(bm, pts, frs, pr, 0)
    # LED head at the arm end
    e = pts[-1]
    add_box(bm, -0.16, 0.16, e.y - 0.05, e.y + 0.62, e.z - 0.10, e.z + 0.02, 1, bevel=0.02)
    add_box(bm, -0.13, 0.13, e.y + 0.02, e.y + 0.55, e.z - 0.105, e.z - 0.095, 2)
    return finish(bm, "MOD_light_pole", ["pole", "lamp", "lens"], smooth_angle=50)


def crown_lamp_module():
    bm = bmesh.new()
    add_box(bm, -0.04, 0.04, -0.04, 0.04, -0.30, 0.02, 0)
    add_box(bm, -0.30, 0.30, -0.12, 0.12, -0.40, -0.30, 0, bevel=0.015)
    add_box(bm, -0.26, 0.26, -0.10, 0.10, -0.405, -0.395, 1)
    return finish(bm, "MOD_crown_lamp", ["lamp", "lens"])


def uplighter_module():
    bm = bmesh.new()
    add_box(bm, -0.11, 0.11, -0.08, 0.08, 0.0, 0.13, 0, bevel=0.01)
    add_box(bm, -0.085, 0.085, -0.06, 0.06, 0.13, 0.135, 1)
    add_box(bm, -0.14, 0.14, -0.10, 0.10, 0.0, 0.01, 0)
    return finish(bm, "MOD_uplighter", ["lamp", "lens"])


ME_POLE = pole_module()
ME_CLAMP = crown_lamp_module()
ME_UPL = uplighter_module()
for dk in DK.values():
    tp = T(dk, "out", 2.45)
    for k, sj in enumerate(SJ):
        zf = ze(sj, dk) + 0.20
        inward = N * (-dk["o"])
        org = W(sj, tp, zf)
        m = basis_matrix(org, inward.cross(Vector((0, 0, 1))))
        if m.col[1].to_3d().dot(inward) < 0:
            m = basis_matrix(org, -inward.cross(Vector((0, 0, 1))))
        obj(f"BR_lightpole_{dk['name']}_{k}", ME_POLE, C_LGT, m)
for dk, side, ta in ARCH_LINES:
    for k in range(NSP):
        m = chord_matrix(SJ[k], SJ[k + 1], ta, plinth_z(SJ[k], dk), plinth_z(SJ[k + 1], dk))
        obj(f"BR_crownlamp_{dk['name']}_{side}_{k + 1}", ME_CLAMP, C_LGT, m @ Matrix.Translation((LS / 2, 0, CROWN_Z)))
        for i, f in enumerate(POST_F):
            obj(f"BR_uplight_{dk['name']}_{side}_{k + 1}_{i}", ME_UPL, C_LGT, m @ Matrix.Translation((LS * f, 0.34, 0.0)))



def jbox_module():
    bm = bmesh.new()
    add_box(bm, -0.16, 0.16, -0.10, 0.10, 0.05, 0.47, 0, bevel=0.01)
    add_box(bm, -0.17, 0.17, -0.11, 0.11, 0.45, 0.48, 0, bevel=0.005)
    add_box(bm, -0.13, 0.13, -0.08, 0.08, 0.0, 0.05, 0)
    add_box(bm, -0.12, 0.12, -0.104, -0.10, 0.12, 0.40, 0)
    return finish(bm, "MOD_junction_box", ["pole"])


def weed_material():
    m, b, bsdf, out = new_mat("M_BR_Weeds")
    c = common(b)
    n = b.noise(c["pw"], 3.0, 3, 0.5)
    col = b.mix(b.mr(n, 0.35, 0.65), (0.10, 0.16, 0.035, 1), (0.30, 0.27, 0.10, 1))
    b.link(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.6
    tr = b.node("ShaderNodeBsdfTranslucent")
    b.link(col, tr.inputs["Color"])
    mx = b.node("ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.3
    b.link(bsdf.outputs[0], mx.inputs[1])
    b.link(tr.outputs[0], mx.inputs[2])
    b.link(mx.outputs[0], out.inputs["Surface"])
    return m


MAT["weed"] = weed_material()


def tuft_module(seed, nbl, hmax):
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    for _ in range(nbl):
        a = rng.uniform(0, 2 * math.pi)
        lean = rng.uniform(0.15, 0.7)
        h = rng.uniform(0.35, 1.0) * hmax
        w = rng.uniform(0.004, 0.009)
        r0 = rng.uniform(0, 0.03)
        d = Vector((math.cos(a), math.sin(a), 0))
        sd = Vector((-d.y, d.x, 0))
        base = d * r0
        rows = []
        for i in range(5):
            f = i / 4
            p = base + d * (lean * h * f * f) + Vector((0, 0, h * f * (1 - 0.25 * lean * f)))
            ww = w * (1 - f) + 0.0005
            rows.append((bm.verts.new(p - sd * ww), bm.verts.new(p + sd * ww)))
        for i in range(4):
            bm.faces.new((rows[i][0], rows[i][1], rows[i + 1][1], rows[i + 1][0]))
    return finish(bm, f"MOD_weed_tuft_{seed}", ["weed"], smooth_angle=80)


ME_JBOX = jbox_module()
ME_TUFTS = [tuft_module(11, 14, 0.22), tuft_module(12, 9, 0.12), tuft_module(13, 22, 0.32)]
for dk, side, ta in ARCH_LINES:
    for k in range(NSP):
        m = chord_matrix(SJ[k], SJ[k + 1], ta, plinth_z(SJ[k], dk), plinth_z(SJ[k + 1], dk))
        obj(f"BR_jbox_{dk['name']}_{side}_{k + 1}", ME_JBOX, C_LGT, m @ Matrix.Translation((LS * POST_F[1] + 0.45, -0.38, 0.0)))
# weeds and grass in the gutters (balustrade foot, upstand foot, kerb line): dressing, clustered
rng = np.random.default_rng(2026)
nw = 0
for dk in DK.values():
    for side, d, dz in (("out", 2.77, 0.20), ("out", 1.33, 0.20), ("out", -0.04, 0.0), ("in", -0.04, 0.0), ("in", 1.52, 0.25)):
        t = T(dk, side, d)
        s = SA + rng.uniform(0, 3)
        while s < SB - 1:
            dens = 0.5 + 0.5 * math.sin(s * 0.37 + rng.uniform(0, 0.3) + d) * math.sin(s * 0.11 + d * 3)
            s += rng.uniform(0.4, 3.0) / max(dens, 0.12)
            if any(abs(s - sj) < 0.4 for sj in SJ) or s > SB - 1:
                continue
            z = (road_z(s, t, dk) if dz == 0.0 else ze(s, dk) + dz)
            sc = rng.uniform(0.6, 1.3)
            m = Matrix.Translation(W(s, t, z - 0.01)) @ Matrix.Rotation(rng.uniform(0, 6.3), 4, "Z") @ Matrix.Scale(sc, 4)
            obj(f"BR_weed_{nw:04d}", ME_TUFTS[int(rng.integers(0, 3))], C_RAIL, m)
            nw += 1
REPORT["weed_tufts"] = nw

# module source objects (hidden)
for me in (ME_ARCH, ME_BAY, ME_POST, ME_PYL, ME_PYLP, ME_POLE, ME_CLAMP, ME_UPL, ME_GULLY, ME_SPOUT, ME_BEAR, ME_JBOX, *ME_TUFTS):
    obj("SRC_" + me.name, me, C_MOD)

# ======================================================================= checks for the report
end_dev = []
for dk in DK.values():
    for sg in (-1, 1):
        for t in np.linspace(dk["tc"] - dk["hw"], dk["tc"] + dk["hw"], 9):
            end_dev.append(road_z(sg * L, t, dk) - terr(sg * L, t))
REPORT["ramp_end_asphalt_minus_ground_m"] = [round(min(end_dev), 4), round(max(end_dev), 4)]
gap = []
for dk in DK.values():
    for s in np.arange(-L + 0.5, -abs(SA), 0.5).tolist() + np.arange(SB, L - 0.4, 0.5).tolist():
        for t in np.linspace(dk["tc"] - dk["hw"], dk["tc"] + dk["hw"], 7):
            gap.append(road_z(s, t, dk) - terr(s, t))
REPORT["approach_road_minus_ground_m"] = [round(float(np.min(gap)), 3), round(float(np.max(gap)), 3)]
REPORT["profile"] = dict(zS=round(zS, 3), zN=round(zN, 3), crown=round(zd(0), 3), deck_at_abutments=[round(zd(SA), 3), round(zd(SB), 3)],
                         max_grade_pct=round(max(abs(zd(s + 0.1) - zd(s - 0.1)) / 0.2 for s in np.arange(-L + 0.2, L - 0.2, 0.5)) * 100, 2))
REPORT["joints_s"] = [round(x, 3) for x in SJ]
REPORT["span_m"] = round(LS, 3)
soff = []
for k in range(NSP):
    for f in np.linspace(0, 1, 11):
        s = SJ[k] + LS * f
        soff.append(min(ze(s, dk) for dk in DK.values()) - 1.25)
REPORT["girder_soffit_z_range"] = [round(min(soff), 3), round(max(soff), 3)]
tris = 0
for o in bpy.data.objects:
    if o.type == "MESH" and o.library is None and not o.name.startswith("SRC_"):
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
REPORT["bridge_triangles_rendered_incl_instances"] = tris
REPORT["objects"] = len([o for o in bpy.data.objects if o.library is None])

# ======================================================================= sun + sky (Chennai, 11:00 IST)


def sun_position(lat, lon, y, mo, d, hh, mm, tz):
    import datetime
    dt = datetime.datetime(y, mo, d, hh, mm) - datetime.timedelta(hours=tz)
    doy = dt.timetuple().tm_yday
    frac = dt.hour + dt.minute / 60.0
    g = 2 * math.pi / 365 * (doy - 1 + (frac - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                    - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    tst = frac * 60 + eqt + 4 * lon
    ha = math.radians(tst / 4 - 180)
    la = math.radians(lat)
    cz = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    zen = math.acos(cz)
    az = math.degrees(math.atan2(math.sin(ha), math.cos(ha) * math.sin(la) - math.tan(decl) * math.cos(la))) + 180
    return az % 360, 90 - math.degrees(zen)


AZ, EL = sun_position(13.068, 80.284, 2026, 11, 25, 11, 0, 5.5)
print(f"sun azimuth {AZ:.1f} elevation {EL:.1f}")
REPORT["sun_11h_IST"] = dict(azimuth=round(AZ, 1), elevation=round(EL, 1))
sdir = Vector((math.sin(math.radians(AZ)) * math.cos(math.radians(EL)),
               math.cos(math.radians(AZ)) * math.cos(math.radians(EL)), math.sin(math.radians(EL))))
sun = bpy.data.lights.new("Sun_Chennai_1100", "SUN")
sun.angle = math.radians(0.53)
so = bpy.data.objects.new("Sun_Chennai_1100", sun)
so.rotation_euler = (-sdir).to_track_quat("-Z", "Y").to_euler()
C_LIT.objects.link(so)

world = bpy.data.worlds.new("W_Chennai_sky_1100")
scene.world = world
world.use_nodes = True
wt = world.node_tree
wt.nodes.clear()
HDR = os.path.join(TEX, "hdri", "kloofendal_48d_partly_cloudy_puresky_4k.hdr")
him = bpy.data.images.load(HDR, check_existing=True)
hw_, hh_ = him.size
hp = np.empty(hw_ * hh_ * 4, np.float32)
him.pixels.foreach_get(hp)
hp = hp.reshape(hh_, hw_, 4)[..., :3]
lum = hp @ np.array([0.2126, 0.7152, 0.0722], np.float32)
CLAMP = 30.0
vv, uu = np.unravel_index(np.argmax(lum), lum.shape)
u_s = (uu + 0.5) / hw_
hdri_alpha = (0.5 - u_s) * 2 * math.pi
rows_el = ((np.arange(hh_) + 0.5) / hh_ - 0.5) * math.pi
d_omega = (2 * math.pi / hw_) * (math.pi / hh_) * np.cos(rows_el)[:, None]
sun_rgb = (np.clip(hp - CLAMP, 0, None) * d_omega[..., None]).sum(axis=(0, 1))
del hp, lum
rot_z = hdri_alpha - math.radians(90.0 - AZ)
tcn = wt.nodes.new("ShaderNodeTexCoord")
mp = wt.nodes.new("ShaderNodeMapping")
mp.inputs["Rotation"].default_value = (0, 0, rot_z)
wt.links.new(tcn.outputs["Generated"], mp.inputs["Vector"])
env = wt.nodes.new("ShaderNodeTexEnvironment")
env.image = him
wt.links.new(mp.outputs[0], env.inputs["Vector"])
cl = wt.nodes.new("ShaderNodeVectorMath")
cl.operation = "MINIMUM"
cl.inputs[1].default_value = (CLAMP, CLAMP, CLAMP)
wt.links.new(env.outputs["Color"], cl.inputs[0])
bg = wt.nodes.new("ShaderNodeBackground")
wt.links.new(cl.outputs[0], bg.inputs["Color"])
wout = wt.nodes.new("ShaderNodeOutputWorld")
wt.links.new(bg.outputs[0], wout.inputs["Surface"])
sun_e = float(max(sun_rgb))
sun.energy = sun_e
sun.color = tuple(float(c / sun_e) for c in sun_rgb)


# ======================================================================= cameras
def cam_st(name, s, t, z, ts, tt, tz, lens, above_ground=None, above_road=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 20000
    ob = bpy.data.objects.new(name, cd)
    if above_ground is not None:
        p = W(s, t)
        z = max(ray_z(p.x, p.y), 0.3) + above_ground
    if above_road is not None:
        dk = DK["E"] if t > 0 else DK["W"]
        z = road_z(s, t, dk) + above_road
    ob.location = W(s, t, z)
    d = W(ts, tt, tz) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    C_CAM.objects.link(ob)
    return ob


cam_st("CAM_a_wide_rivermouth", -48, 112, 0, 6, 0, 4.0, 32, above_ground=1.7)
cam_st("CAM_b_driver_deck", -58, -10.55, 0, 20, -9.2, 4.6, 24, above_road=1.22)
cam_st("CAM_c_ramp_joint", -96.5, 3.5, 0, -72, 8.0, 3.2, 30, above_ground=1.6)
cam_st("CAM_d_riverbank_arches", 79.5, 27, 0, 38, 6, 2.6, 22, above_ground=1.65)
cam_st("CAM_e_railing_closeup", -37.0, 14.75, 0, -27.0, 12.2, 5.6, 24, above_road=1.80)
cf = cam_st("CAM_f_pier_waterline", -17.6, 17.4, 0.55, -20.63, 13.2, 1.15, 28)
cf["exposure_offset"] = 2.6   # under-deck shade: the photographer would open up here
scene.camera = bpy.data.objects["CAM_a_wide_rivermouth"]

# ======================================================================= render settings
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.samples = 192
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.015
cy.use_denoising = True
cy.max_bounces = 8
cy.diffuse_bounces = 3
cy.glossy_bounces = 3
cy.transmission_bounces = 6
cy.volume_bounces = 1
cy.transparent_max_bounces = 8
cy.caustics_reflective = False
cy.caustics_refractive = False
scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception as e:  # noqa
    print("look:", e)
scene.view_settings.exposure = -0.5

json.dump(REPORT, open(os.path.join(DATA2, "build_report.json"), "w"), indent=1)
print(json.dumps(REPORT, indent=1))
bpy.ops.wm.save_as_mainfile(filepath=BLEND2, relative_remap=True)
print("saved", BLEND2)
