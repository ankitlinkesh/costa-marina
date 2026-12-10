"""Project A - Napier-Marina slice, element 4: shared helpers for the 04_beach_sea_* Blender scripts.

Axis convention: Blender metres, X east, Y NORTH, Z up, origin = SW corner of the slice (see 01_ground_build.py).
"""
import json
import math
import os

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
D1 = os.path.join(ART, "data", "01_ground")
D4 = os.path.join(ART, "data", "04_beach_sea")
TEX = os.path.join(ART, "textures")
TEX4 = os.path.join(D4, "tex")

SIZE, M = 1400.0, 150
Z = np.load(os.path.join(D1, "height.npy")).astype(np.float64)
N = Z.shape[0]
WATER = json.load(open(os.path.join(D1, "water.json")))
SDF_EXTENT = (-650.0, -650.0, 2550.0, 2050.0)


def zat(x, y):
    """bilinear element-1 ground height at local metres (same samples as the T_ground tiles)"""
    c = np.clip(np.asarray(x, float) + M, 0, N - 1.001)
    r = np.clip(np.asarray(y, float) + M, 0, N - 1.001)
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    fc, fr = c - c0, r - r0
    return (Z[r0, c0] * (1 - fc) * (1 - fr) + Z[r0, c0 + 1] * fc * (1 - fr) + Z[r0 + 1, c0] * (1 - fc) * fr
            + Z[r0 + 1, c0 + 1] * fc * fr)


def ztri(x, y):
    """ground height exactly as the 1 m tile mesh renders it (quad split along the (0,0)-(1,1) diagonal)"""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    c = np.clip(x + M, 0, N - 1.001)
    r = np.clip(y + M, 0, N - 1.001)
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    fc, fr = c - c0, r - r0
    z00, z10, z01, z11 = Z[r0, c0], Z[r0, c0 + 1], Z[r0 + 1, c0], Z[r0 + 1, c0 + 1]
    lower = fc >= fr
    za = z00 + fc * (z10 - z00) + fr * (z11 - z10)
    zb = z00 + fr * (z01 - z00) + fc * (z11 - z01)
    return np.where(lower, za, zb)


_sdf = None


def sea_sdf(x, y):
    """signed distance to the sea waterline (+ offshore), bilinear from data/04_beach_sea/sea_sdf.png"""
    global _sdf
    if _sdf is None:
        im = bpy.data.images.load(os.path.join(D4, "sea_sdf.png"), check_existing=True)
        w, h = im.size
        px = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(px)
        _sdf = (px.reshape(h, w, 4)[..., 0].astype(np.float64) * 800.0 - 100.0)  # row 0 = south (Blender)
    h, w = _sdf.shape
    x0, y0, x1, y1 = SDF_EXTENT
    c = np.clip((np.asarray(x, float) - x0) / 2.0 - 0.5, 0, w - 1.001)
    r = np.clip((np.asarray(y, float) - y0) / 2.0 - 0.5, 0, h - 1.001)
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    fc, fr = c - c0, r - r0
    S = _sdf
    return (S[r0, c0] * (1 - fc) * (1 - fr) + S[r0, c0 + 1] * fc * (1 - fr) + S[r0 + 1, c0] * (1 - fc) * fr
            + S[r0 + 1, c0 + 1] * fc * fr)


def uv_of(x, y):
    return (x + M + 0.5) / N, (y + M + 0.5) / N


def img(path, colour=True):
    im = bpy.data.images.load(path, check_existing=True)
    if not colour:
        im.colorspace_settings.name = "Non-Color"
    return im


def ph(name, kind):
    """Poly Haven / ambientCG 2k texture path in textures/<name>/"""
    return os.path.join(TEX, name, f"{name}_{kind}_2k.jpg")


class NB:
    """small node-building helper (same API as the element-1 helper)"""

    def __init__(self, tree):
        self.t = tree
        self.n = tree.nodes
        self.l = tree.links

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

    # shorthands
    def add(self, a, b):
        return self.math("ADD", a, b)

    def sub(self, a, b):
        return self.math("SUBTRACT", a, b)

    def mul(self, a, b):
        return self.math("MULTIPLY", a, b)

    def mad(self, a, b, c):
        return self.math("MULTIPLY_ADD", a, b, c)

    def c01(self, v):
        return self.math("MAXIMUM", self.math("MINIMUM", v, 1.0), 0.0)

    def sstep(self, e0, e1, x):
        """smoothstep(e0, e1, x) via Map Range"""
        nd = self.n.new("ShaderNodeMapRange")
        nd.interpolation_type = "SMOOTHSTEP"
        self._set(nd.inputs["Value"], x)
        self._set(nd.inputs["From Min"], e0)
        self._set(nd.inputs["From Max"], e1)
        nd.inputs["To Min"].default_value = 0.0
        nd.inputs["To Max"].default_value = 1.0
        return nd.outputs["Result"]

    def lin(self, x, a, b, c=0.0, d=1.0, clamp=True):
        nd = self.n.new("ShaderNodeMapRange")
        nd.clamp = clamp
        self._set(nd.inputs["Value"], x)
        self._set(nd.inputs["From Min"], a)
        self._set(nd.inputs["From Max"], b)
        self._set(nd.inputs["To Min"], c)
        self._set(nd.inputs["To Max"], d)
        return nd.outputs["Result"]

    def vmath(self, op, a, b=None, scale=None):
        nd = self.n.new("ShaderNodeVectorMath")
        nd.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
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
        for sock, v in ((nd.inputs[0], fac), (nd.inputs[idx[0]], a), (nd.inputs[idx[1]], b)):
            self._set(sock, v)
        return nd.outputs[out]

    def mixf(self, fac, a, b):
        return self.mix(fac, a, b, "FLOAT")

    def sep(self, v):
        nd = self.n.new("ShaderNodeSeparateXYZ")
        self._set(nd.inputs[0], v)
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

    def combc(self, r, g, b):
        nd = self.n.new("ShaderNodeCombineColor")
        for i, v in enumerate((r, g, b)):
            self._set(nd.inputs[i], v)
        return nd.outputs[0]

    def noise(self, vec, scale, detail=4.0, rough=0.55, dims="3D", w=None, distortion=0.0):
        nd = self.n.new("ShaderNodeTexNoise")
        nd.noise_dimensions = dims
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Detail"].default_value = detail
        nd.inputs["Roughness"].default_value = rough
        nd.inputs["Distortion"].default_value = distortion
        if vec is not None:
            self.l.new(vec, nd.inputs["Vector"])
        if w is not None:
            self._set(nd.inputs["W"], w)
        return nd.outputs["Fac"], nd.outputs["Color"]

    def voronoi(self, vec, scale, feature="F1", rand=1.0, metric="EUCLIDEAN"):
        nd = self.n.new("ShaderNodeTexVoronoi")
        nd.feature = feature
        nd.distance = metric
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Randomness"].default_value = rand
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs

    def image(self, image, vec, proj="FLAT", interp="Linear", ext="REPEAT"):
        nd = self.n.new("ShaderNodeTexImage")
        nd.image = image
        nd.interpolation = interp
        nd.projection = proj
        nd.extension = ext
        if proj == "BOX":
            nd.projection_blend = 0.25
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs["Color"]

    def hsv(self, col, h=0.5, s=1.0, v=1.0):
        nd = self.n.new("ShaderNodeHueSaturation")
        self._set(nd.inputs["Hue"], h)
        self._set(nd.inputs["Saturation"], s)
        self._set(nd.inputs["Value"], v)
        self.l.new(col, nd.inputs["Color"])
        return nd.outputs["Color"]

    def bump(self, height, strength=1.0, distance=1.0, normal=None):
        nd = self.n.new("ShaderNodeBump")
        self._set(nd.inputs["Strength"], strength)
        nd.inputs["Distance"].default_value = distance
        self.l.new(height, nd.inputs["Height"])
        if normal is not None:
            self.l.new(normal, nd.inputs["Normal"])
        return nd.outputs["Normal"]

    def world_uv(self, pos, x0, y0, x1, y1):
        """world xy -> 0..1 uv over a rectangle"""
        p = self.sep(pos)
        return self.comb(self.lin(p[0], x0, x1, 0, 1, False), self.lin(p[1], y0, y1, 0, 1, False), 0.0)


def sun_position(lat, lon, y, mo, d, hh, mm, tz):
    """NOAA solar position: (azimuth from north clockwise, elevation) in degrees"""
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


def mesh_from_grid(name, X, Y, Zg, keep=None, uv=None):
    """quad grid mesh from 2D arrays; keep = bool mask of quads (rows-1 x cols-1); uv = (U, V) arrays or None"""
    ny, nx = X.shape
    vid = np.arange(ny * nx).reshape(ny, nx)
    a, b, c, d = vid[:-1, :-1], vid[:-1, 1:], vid[1:, 1:], vid[1:, :-1]
    quads = np.stack([a, b, c, d], -1).reshape(-1, 4)
    if keep is not None:
        quads = quads[keep.ravel()]
    used = np.unique(quads)
    remap = -np.ones(ny * nx, int)
    remap[used] = np.arange(len(used))
    quads = remap[quads]
    co = np.stack([X.ravel(), Y.ravel(), Zg.ravel()], -1)[used]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", co.astype(np.float32).ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.astype(np.int32).ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", (np.arange(len(quads)) * 4).astype(np.int32))
    me.update(calc_edges=True)
    if uv is not None:
        U, V = uv
        uvl = me.uv_layers.new(name="UVMap")
        li = quads.ravel()
        uvs = np.stack([U.ravel()[used][li], V.ravel()[used][li]], -1)
        uvl.data.foreach_set("uv", uvs.astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.ones(len(quads), bool))
    return me, used


def add_point_attr(me, name, values, typ="FLOAT"):
    at = me.attributes.new(name, typ, "POINT")
    at.data.foreach_set("value" if typ == "FLOAT" else "value", np.asarray(values).astype(
        np.float32 if typ == "FLOAT" else np.int32).ravel())
    return at


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
