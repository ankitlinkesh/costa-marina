"""Project A - Napier-Marina slice, element 1 (ground): build blend/01_ground.blend from the designed data.

Run headless (after 01_ground_prep.py and 01_ground_design.py):
    blender -b --factory-startup --python 01_ground_build.py

AXIS CONVENTION (same in every 01_ground script)
    Blender metres, right-handed: X east, Y NORTH, Z up.  Local origin = SW corner of the slice.
        blender_x = UnrealX_m - 10200        blender_y = -UnrealY_m - 25850
        Unreal (cm) = ((bx + 10200) * 100, -(by + 25850) * 100, bz * 100)
    Unreal's Y is south-positive; Blender's FBX exporter + Unreal's importer flip Y, so models built Y-north here land
    unmirrored in Unreal.  (Putting Unreal Y directly into Blender would mirror the world.)
    Water surfaces: sea and Cooum z = 0.0; ponds at their own level (water.json).

Scene contents
    GROUND_Terrain     T_ground_<col>_<row> 4 x 4 tiles of 350 m (export).  1 m grid where the tile has shore, banks
                       or beach, 2 m elsewhere; edges between 1 m and 2 m tiles are made collinear (no cracks).
    GROUND_Water       W_sea, W_cooum, W_pond_* flat surfaces (export; the final water shader is done in Unreal).
    CONTEXT_RenderOnly far land + far sea around the slice for the renders only (never exported).
    REF_Roads          OSM road centrelines (hidden, reference for later elements).
    CAMERAS / LIGHTS   render cameras (a)-(e), sun for Chennai ~10:00 IST.
"""
import bmesh
import bpy
import json
import math
import os
import sys

import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
DATA = os.path.join(ART, "data", "01_ground")
TEX = os.path.join(ART, "textures")
BLEND = os.path.join(ART, "blend", "01_ground.blend")

SIZE, M, TILE = 1400.0, 150, 350.0
Z = np.load(os.path.join(DATA, "height.npy")).astype(np.float64)  # [row=y+M, col=x+M]
N = Z.shape[0]
WATERM = np.load(os.path.join(DATA, "water_mask.npy"))
water = json.load(open(os.path.join(DATA, "water.json")))
feat = json.load(open(os.path.join(DATA, "features.json"), encoding="utf-8"))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0


def coll(name, parent=None, hide=False):
    c = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(c)
    if hide:
        c.hide_render = True
        c.hide_viewport = True
    return c


C_TER = coll("GROUND_Terrain")
C_WAT = coll("GROUND_Water")
C_CTX = coll("CONTEXT_RenderOnly")
C_REF = coll("REF_Roads", hide=True)
C_CAM = coll("CAMERAS")
C_LIT = coll("LIGHTS")


def zat(x, y):
    """bilinear height at local metres"""
    c = np.clip(np.asarray(x) + M, 0, N - 1.001)
    r = np.clip(np.asarray(y) + M, 0, N - 1.001)
    c0, r0 = np.floor(c).astype(int), np.floor(r).astype(int)
    fc, fr = c - c0, r - r0
    return (Z[r0, c0] * (1 - fc) * (1 - fr) + Z[r0, c0 + 1] * fc * (1 - fr) + Z[r0 + 1, c0] * (1 - fc) * fr
            + Z[r0 + 1, c0 + 1] * fc * fr)


def uv_of(x, y):
    return (x + M + 0.5) / N, (y + M + 0.5) / N


def grid_mesh(name, xs, ys, zz, origin=(0.0, 0.0), uv_fn=uv_of):
    """quad grid; zz[j, i] for ys[j], xs[i]; vertices relative to origin"""
    nx, ny = len(xs), len(ys)
    X, Y = np.meshgrid(xs, ys)
    co = np.stack([X - origin[0], Y - origin[1], zz], -1).reshape(-1, 3).astype(np.float32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(nx * ny)
    me.vertices.foreach_set("co", co.ravel())
    jj, ii = np.meshgrid(np.arange(ny - 1), np.arange(nx - 1), indexing="ij")
    v0 = (jj * nx + ii).ravel()
    quads = np.stack([v0, v0 + 1, v0 + nx + 1, v0 + nx], -1)
    nq = len(quads)
    me.loops.add(nq * 4)
    me.loops.foreach_set("vertex_index", quads.ravel().astype(np.int32))
    me.polygons.add(nq)
    me.polygons.foreach_set("loop_start", (np.arange(nq) * 4).astype(np.int32))
    me.update(calc_edges=True)
    uvl = me.uv_layers.new(name="UVMap")
    vx = X.ravel()[quads.ravel()]
    vy = Y.ravel()[quads.ravel()]
    u, v = uv_fn(vx, vy)
    uvl.data.foreach_set("uv", np.stack([u, v], -1).astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.ones(nq, bool))
    me.validate()
    return me


# ======================================================================= materials
def img(path, colour=True):
    im = bpy.data.images.load(path, check_existing=True)
    if not colour:
        im.colorspace_settings.name = "Non-Color"
    return im


def tex_files(name):
    d = os.path.join(TEX, name)
    return {k: os.path.join(d, f"{name}_{k}_2k.jpg") for k in ("diff", "rough", "nor_gl", "disp")}


# layer definitions: key, texture, real size (m), second texture for variation (or None), projection, colour tweak
LAYERS = [
    ("dry", "dense_sand", 1.8, ("damp_beach_sand", 2.0), "FLAT", (1.0, 1.08, 1.02)),
    ("wet", "damp_beach_sand_02", 1.87, ("damp_beach_sand", 2.0), "FLAT", (1.03, 1.45, 1.0)),
    ("grass", "leafy_grass", 2.0, ("sparse_grass", 2.0), "FLAT", (1.55, 1.15, 0.85)),
    ("soil", "park_dirt", 3.0, None, "FLAT", (1.0, 1.0, 0.85)),
    ("mud", "brown_mud_02", 1.3, None, "BOX", (1.0, 0.9, 0.85)),
    ("stone", "rock_wall_08", 1.8, ("gray_rocks", 4.5), "BOX", (1.0, 0.85, 0.85)),
    ("graded", "park_dirt", 3.0, ("dense_sand", 1.8), "FLAT", (1.0, 0.75, 0.62)),
]
DISP_SCALE = {"dry": 0.05, "wet": 0.015, "grass": 0.03, "soil": 0.03, "mud": 0.03, "stone": 0.10, "graded": 0.015}


class NB:
    """small node-building helper"""

    def __init__(self, tree):
        self.t = tree
        self.n = tree.nodes
        self.l = tree.links
        self.x = 0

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

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.n.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                self.l.new(v, nd.inputs[i])
        return nd.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        nd = self.n.new("ShaderNodeVectorMath")
        nd.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (tuple, list)):
                nd.inputs[i].default_value = v
            else:
                self.l.new(v, nd.inputs[i])
        if scale is not None:
            if isinstance(scale, (int, float)):
                nd.inputs["Scale"].default_value = scale
            else:
                self.l.new(scale, nd.inputs["Scale"])
        return nd.outputs[0] if op not in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs[1]

    def mix(self, fac, a, b, dtype="RGBA", blend="MIX"):
        nd = self.n.new("ShaderNodeMix")
        nd.data_type = dtype
        if dtype == "RGBA":
            nd.blend_type = blend
        idx = {"FLOAT": (2, 3), "VECTOR": (4, 5), "RGBA": (6, 7)}[dtype]
        out = {"FLOAT": 0, "VECTOR": 1, "RGBA": 2}[dtype]
        for sock, v in ((nd.inputs[0], fac), (nd.inputs[idx[0]], a), (nd.inputs[idx[1]], b)):
            if isinstance(v, (int, float, tuple, list)):
                sock.default_value = v
            else:
                self.l.new(v, sock)
        return nd.outputs[out]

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
            if isinstance(v, (int, float)):
                nd.inputs[i].default_value = v
            else:
                self.l.new(v, nd.inputs[i])
        return nd.outputs[0]

    def noise(self, vec, scale, detail=4.0, rough=0.55, dims="3D"):
        nd = self.n.new("ShaderNodeTexNoise")
        nd.noise_dimensions = dims
        nd.inputs["Scale"].default_value = scale
        nd.inputs["Detail"].default_value = detail
        nd.inputs["Roughness"].default_value = rough
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs["Fac"], nd.outputs["Color"]

    def image(self, image, vec, proj="FLAT"):
        nd = self.n.new("ShaderNodeTexImage")
        nd.image = image
        nd.interpolation = "Cubic" if False else "Linear"
        nd.projection = proj
        if proj == "BOX":
            nd.projection_blend = 0.25
        self.l.new(vec, nd.inputs["Vector"])
        return nd.outputs["Color"]

    def hsv(self, col, h=0.5, s=1.0, v=1.0):
        nd = self.n.new("ShaderNodeHueSaturation")
        nd.inputs["Hue"].default_value = h
        nd.inputs["Saturation"].default_value = s
        nd.inputs["Value"].default_value = v
        self.l.new(col, nd.inputs["Color"])
        return nd.outputs["Color"]

    def clamp01(self, v):
        return self.math("MAXIMUM", self.math("MINIMUM", v, 1.0), 0.0)


def build_ground_group():
    """node group: layer weights in -> BSDF, displacement out (shared by the tiles and the context mesh)"""
    g = bpy.data.node_groups.new("NG_GroundLayers", "ShaderNodeTree")
    names = [l[0] for l in LAYERS] + ["wetness", "depth", "trample", "wrack", "groyne"]
    for nm in names:
        s = g.interface.new_socket(nm, in_out="INPUT", socket_type="NodeSocketFloat")
        s.default_value = 0.0
    g.interface.new_socket("BSDF", in_out="OUTPUT", socket_type="NodeSocketShader")
    g.interface.new_socket("Displacement", in_out="OUTPUT", socket_type="NodeSocketVector")
    b = NB(g)
    gin = b.node("NodeGroupInput")
    gout = b.node("NodeGroupOutput")
    geo = b.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    P = b.sep(pos)
    # macro variation fields
    mac1, _ = b.noise(pos, 1 / 90.0, 3, 0.5)
    mac2, _ = b.noise(pos, 1 / 17.0, 4, 0.55)
    mac3, _ = b.noise(pos, 1 / 4.0, 2, 0.5)

    samples = {}
    for key, texname, size, alt, proj, tweak in LAYERS:
        f = tex_files(texname)
        ims = {k: img(v, k == "diff") for k, v in f.items()}
        # sample A: world aligned; sample B: rotated 47 deg, scaled 1.37, offset -> anti-tiling
        vA = b.vmath("SCALE", pos, scale=1.0 / size)
        ang = math.radians(47.0)
        rot = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
        rot.inputs["Angle"].default_value = ang
        b.link(pos, rot.inputs["Vector"])
        vB = b.vmath("ADD", b.vmath("SCALE", rot.outputs[0], scale=1.0 / (size * 1.37)), (0.371, 0.913, 0.0))
        nf, _ = b.noise(pos, 1.0 / (size * 3.0), 3, 0.6)
        tf = b.clamp01(b.math("MULTIPLY_ADD", b.math("SUBTRACT", nf, 0.5), 4.0, 0.5))
        cA, cB = b.image(ims["diff"], vA, proj), b.image(ims["diff"], vB, proj)
        rA, rB = b.image(ims["rough"], vA, proj), b.image(ims["rough"], vB, proj)
        dA, dB = b.image(ims["disp"], vA, proj), b.image(ims["disp"], vB, proj)
        col = b.mix(tf, cA, cB)
        rough = b.mix(tf, b.sepc(rA)[0], b.sepc(rB)[0], "FLOAT")
        disp = b.mix(tf, b.sepc(dA)[0], b.sepc(dB)[0], "FLOAT")
        if proj == "FLAT":
            nA = b.image(ims["nor_gl"], vA, proj)
            nB = b.image(ims["nor_gl"], vB, proj)
            # rotate sample B's tangent-space normal back by -47 deg
            nBv = b.vmath("SUBTRACT", b.vmath("SCALE", nB, scale=2.0), (1.0, 1.0, 1.0))
            rr = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
            rr.inputs["Angle"].default_value = -ang
            b.link(nBv, rr.inputs["Vector"])
            nBc = b.vmath("ADD", b.vmath("SCALE", rr.outputs[0], scale=0.5), (0.5, 0.5, 0.5))
            ncol = b.mix(tf, nA, nBc, "VECTOR")
        else:
            ncol = None
        if alt:
            fa = tex_files(alt[0])
            iA = img(fa["diff"])
            vC = b.vmath("ADD", b.vmath("SCALE", pos, scale=1.0 / alt[1]), (0.13, 0.57, 0))
            cC = b.image(iA, vC, proj)
            if key == "dry":  # damp sand variant brightened to dry tone: subtle colour drift only
                cC = b.hsv(cC, 0.5, 0.9, 1.45)
            dC = b.sepc(b.image(img(fa["disp"], False), vC, proj))[0]
            # variant blend driven by medium-scale noise (patches of 5-20 m)
            vf, _ = b.noise(pos, 1 / 11.0, 4, 0.6)
            vfac = b.clamp01(b.math("MULTIPLY_ADD", b.math("SUBTRACT", vf, 0.5), 3.5, 0.5))
            if key == "dry":
                # trampled sand (people zone) shows the coarse, pitted variant; wind-swept sand near the berm is smooth
                vfac = b.math("MULTIPLY", vfac, 0.3)
            if key == "stone":
                vfac = gin.outputs["groyne"]  # rubble-mound training walls vs. masonry revetment
            col = b.mix(vfac, col, cC)
            disp = b.mix(vfac, disp, dC, "FLOAT")
        # colour tweak (hue, saturation, value) and macro variation
        col = b.hsv(col, 0.5 + (tweak[0] - 1.0) * 0.1, tweak[1], tweak[2])
        if key == "dry":
            # trampled sand: overlapping footprint pits (procedural, ~0.25-0.3 m), weighted by the trample mask
            fp = b.node("ShaderNodeMapping")
            fp.inputs["Scale"].default_value = (1.0, 0.6, 1.0)
            fp.inputs["Rotation"].default_value = (0, 0, math.radians(31))
            b.link(pos, fp.inputs["Vector"])
            pits = None
            for sc_, w_ in ((3.6, 1.0), (5.3, 0.7), (2.4, 0.5)):
                vo = b.node("ShaderNodeTexVoronoi")
                vo.inputs["Scale"].default_value = sc_
                vo.inputs["Randomness"].default_value = 1.0
                b.link(fp.outputs[0], vo.inputs["Vector"])
                pit = b.math("MULTIPLY", b.clamp01(b.math("SUBTRACT", 1.0, b.math("DIVIDE", vo.outputs["Distance"], 0.32))), w_)
                pits = pit if pits is None else b.math("MAXIMUM", pits, pit)
            tr = gin.outputs["trample"]
            disp = b.math("SUBTRACT", disp, b.math("MULTIPLY", b.math("MULTIPLY", pits, tr), 0.45))
            col = b.mix(b.math("MULTIPLY", tr, 0.5), col, b.mix(1.0, col, (0.86, 0.84, 0.82, 1), blend="MULTIPLY"))
        samples[key] = dict(col=col, rough=rough, disp=disp, ncol=ncol)

    # ---- height-based blending of the layers
    eff = {}
    for key, *_ in LAYERS:
        w = gin.outputs[key]
        gate = b.clamp01(b.math("MULTIPLY", w, 6.0))
        eff[key] = (b.math("ADD", w, b.math("MULTIPLY", samples[key]["disp"], b.math("MULTIPLY", gate, 0.55))), gate)
    mx = None
    for key in eff:
        mx = eff[key][0] if mx is None else b.math("MAXIMUM", mx, eff[key][0])
    fw = {}
    tot = None
    for key in eff:
        f = b.math("MULTIPLY", b.math("MAXIMUM", b.math("ADD", b.math("SUBTRACT", eff[key][0], mx), 0.22), 0.0), eff[key][1])
        fw[key] = f
        tot = f if tot is None else b.math("ADD", tot, f)
    tot = b.math("MAXIMUM", tot, 1e-4)
    col = rough = disp = ncol = dscale = None
    for key in fw:
        f = b.math("DIVIDE", fw[key], tot)
        s = samples[key]
        c = b.mix(f, (0, 0, 0, 1), s["col"])  # f * col
        col = c if col is None else b.mix(1.0, col, c, blend="ADD")
        r = b.math("MULTIPLY", f, s["rough"])
        rough = r if rough is None else b.math("ADD", rough, r)
        d = b.math("MULTIPLY", f, s["disp"])
        disp = d if disp is None else b.math("ADD", disp, d)
        if key == "stone":
            ds = b.math("MULTIPLY", f, b.math("MULTIPLY_ADD", gin.outputs["groyne"], 0.30, DISP_SCALE[key]))
            f_stone = f
        else:
            ds = b.math("MULTIPLY", f, DISP_SCALE[key])
        dscale = ds if dscale is None else b.math("ADD", dscale, ds)
        nc = s["ncol"] if s["ncol"] is not None else None
        nv = b.vmath("SCALE", nc, scale=f) if nc is not None else b.vmath("SCALE", (0.5, 0.5, 1.0), scale=f)
        ncol = nv if ncol is None else b.vmath("ADD", ncol, nv)
    # macro variation: brightness +-10 % (90 m), +-6 % (17 m), small hue drift
    m = b.math("ADD", b.math("MULTIPLY", b.math("SUBTRACT", mac1, 0.5), 0.40),
               b.math("MULTIPLY", b.math("SUBTRACT", mac2, 0.5), 0.22))
    col = b.hsv(col, 0.5, 1.0, 1.0)
    hv = b.node("ShaderNodeHueSaturation")
    b.link(b.math("ADD", 0.5, b.math("MULTIPLY", b.math("SUBTRACT", mac1, 0.5), 0.03)), hv.inputs["Hue"])
    b.link(b.math("ADD", 1.0, b.math("MULTIPLY", m, 0.6)), hv.inputs["Saturation"])
    b.link(b.math("ADD", 1.0, m), hv.inputs["Value"])
    b.link(col, hv.inputs["Color"])
    col = hv.outputs["Color"]
    # wrack line: dark band of dried seaweed / debris at the high-tide berm
    wn, _ = b.noise(pos, 1 / 0.6, 4, 0.7)
    wk = b.clamp01(b.math("MULTIPLY", gin.outputs["wrack"], b.math("MULTIPLY_ADD", wn, 2.2, -0.6)))
    col = b.mix(b.math("MULTIPLY", wk, 0.75), col, (0.09, 0.075, 0.055, 1))
    # tidal stain on stone near the water level: dark green-brown algae/mud band from -0.3 to +0.9 m
    zw = b.sep(pos)[2]
    sn, _ = b.noise(pos, 1 / 0.8, 4, 0.6)
    stain = b.clamp01(b.math("MULTIPLY", b.math("SUBTRACT", b.math("ADD", 0.55, b.math("MULTIPLY", sn, 0.35)), zw), 2.5))
    stain = b.math("MULTIPLY", stain, f_stone)
    col = b.mix(b.math("MULTIPLY", stain, 0.8), col, b.mix(1.0, col, (0.48, 0.52, 0.38, 1), blend="MULTIPLY"))
    # wetness: darker, glossier sand/soil near the waterline
    wet = b.clamp01(b.math("ADD", gin.outputs["wetness"], b.math("MULTIPLY", b.math("SUBTRACT", mac3, 0.5), 0.3)))
    col = b.mix(wet, col, b.mix(1.0, col, (0.66, 0.59, 0.50, 1), blend="MULTIPLY"))
    rough = b.mix(wet, rough, b.math("MULTIPLY", rough, 0.45), "FLOAT")
    # underwater: absorption tint toward murky green-grey with depth (preview of the water body)
    dep = gin.outputs["depth"]
    absorb = b.math("SUBTRACT", 1.0, b.math("EXPONENT", b.math("MULTIPLY", dep, -5.0)))
    col = b.mix(absorb, col, (0.06, 0.10, 0.085, 1))
    # normal: blended tangent normal colour + bump from blended height
    nm = b.node("ShaderNodeNormalMap", uv_map="UVMap")
    nm.inputs["Strength"].default_value = 0.9
    b.link(ncol, nm.inputs["Color"])
    bump = b.node("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    b.link(b.math("MULTIPLY", disp, dscale), bump.inputs["Height"])
    bump.inputs["Distance"].default_value = 1.0
    b.link(nm.outputs[0], bump.inputs["Normal"])
    bsdf = b.node("ShaderNodeBsdfPrincipled")
    b.link(col, bsdf.inputs["Base Color"])
    b.link(b.clamp01(rough), bsdf.inputs["Roughness"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.4
    b.link(bsdf.outputs[0], gout.inputs["BSDF"])
    dn = b.node("ShaderNodeDisplacement")
    dn.inputs["Midlevel"].default_value = 0.5
    b.link(disp, dn.inputs["Height"])
    b.link(dscale, dn.inputs["Scale"])
    b.link(dn.outputs[0], gout.inputs["Displacement"])
    return g


NG = build_ground_group()


def ground_material():
    mat = bpy.data.materials.new("M_Ground")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    uv = b.node("ShaderNodeUVMap", uv_map="UVMap")
    geo = b.node("ShaderNodeNewGeometry")
    # break up mask edges: offset the mask lookup by +-0.9 m of noise
    n1, nc = b.noise(geo.outputs["Position"], 1 / 3.5, 3, 0.6)
    off = b.vmath("SCALE", b.vmath("SUBTRACT", nc, (0.5, 0.5, 0.5)), scale=1.8 / N)
    uvd = b.vmath("ADD", uv.outputs[0], off)
    A = b.sepc(b.image(img(os.path.join(DATA, "masks_a.png"), False), uvd))
    B = b.sepc(b.image(img(os.path.join(DATA, "masks_b.png"), False), uvd))
    Cc = b.sepc(b.image(img(os.path.join(DATA, "masks_c.png"), False), uv.outputs[0]))
    Dd = b.sepc(b.image(img(os.path.join(DATA, "masks_d.png"), False), uvd))
    grp = b.node("ShaderNodeGroup", node_tree=NG)
    for sock, key in ((A[0], "dry"), (A[1], "wet"), (A[2], "grass"), (B[0], "soil"), (B[1], "mud"), (B[2], "stone"),
                      (Cc[0], "graded"), (Cc[1], "wetness"), (Cc[2], "depth"), (Dd[0], "trample"), (Dd[1], "wrack"), (Dd[2], "groyne")):
        b.link(sock, grp.inputs[key])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(grp.outputs["BSDF"], out.inputs["Surface"])
    b.link(grp.outputs["Displacement"], out.inputs["Displacement"])
    mat.displacement_method = "BUMP"
    return mat


def context_material():
    mat = bpy.data.materials.new("M_Context")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    grp = b.node("ShaderNodeGroup", node_tree=NG)
    for key in ("dry", "wet", "grass", "soil", "graded", "depth", "wetness", "trample"):
        a = b.node("ShaderNodeAttribute", attribute_name="w_" + key)
        b.link(a.outputs["Fac"], grp.inputs[key])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(grp.outputs["BSDF"], out.inputs["Surface"])
    return mat


def water_material(name, base, transmission, rough, ripple_scale, ripple_strength, foam=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    geo = b.node("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    bsdf = b.node("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = base
    bsdf.inputs["Transmission Weight"].default_value = transmission
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Roughness"].default_value = rough
    # waves: anisotropic noise (stretched along the swell crest direction) + fine ripples
    sx = b.node("ShaderNodeMapping")
    sx.inputs["Scale"].default_value = (1.0, 0.25, 1.0)
    sx.inputs["Rotation"].default_value = (0, 0, math.radians(20))
    b.link(pos, sx.inputs["Vector"])
    w1, _ = b.noise(sx.outputs[0], ripple_scale, 6, 0.6)
    w2, _ = b.noise(pos, ripple_scale * 6.0, 4, 0.5)
    w3, _ = b.noise(sx.outputs[0], ripple_scale * 25.0, 3, 0.5)
    h = b.math("ADD", b.math("ADD", w1, b.math("MULTIPLY", w2, 0.3)), b.math("MULTIPLY", w3, 0.06))
    bump = b.node("ShaderNodeBump")
    bump.inputs["Strength"].default_value = ripple_strength
    bump.inputs["Distance"].default_value = 0.08
    b.link(h, bump.inputs["Height"])
    b.link(bump.outputs[0], bsdf.inputs["Normal"])
    out = b.node("ShaderNodeOutputMaterial")
    shader = bsdf.outputs[0]
    if foam:
        # foam on the swash: from the designed depth mask (masks_c.B), broken by noise
        uv = b.node("ShaderNodeUVMap", uv_map="UVMap")
        dep = b.sepc(b.image(img(os.path.join(DATA, "masks_c.png"), False), uv.outputs[0]))[2]
        fn, _ = b.noise(sx.outputs[0], 0.35, 5, 0.65)
        E = b.sepc(b.image(img(os.path.join(DATA, "masks_e.png"), False), uv.outputs[0]))
        fn2, _ = b.noise(sx.outputs[0], 0.15, 6, 0.72)
        fl = b.clamp01(b.math("MULTIPLY", b.math("SUBTRACT", b.math("MULTIPLY", E[0], b.math("MULTIPLY_ADD", fn, 1.1, b.math("MULTIPLY", fn2, 0.9))), 0.55), 2.2))
        fl = b.math("MULTIPLY", fl, 0.85)
        # water body colour: murky green-grey Bay of Bengal, clearer and greener over the shallow shelf
        b.link(b.mix(E[1], (0.030, 0.075, 0.085, 1), (0.10, 0.17, 0.14, 1)), bsdf.inputs["Base Color"])
        b.link(b.mix(E[1], 0.55, 0.8, "FLOAT"), bsdf.inputs["Transmission Weight"])
        foam_b = b.node("ShaderNodeBsdfPrincipled")
        foam_b.inputs["Base Color"].default_value = (0.85, 0.86, 0.84, 1)
        foam_b.inputs["Roughness"].default_value = 0.7
        mx = b.node("ShaderNodeMixShader")
        b.link(fl, mx.inputs[0])
        b.link(shader, mx.inputs[1])
        b.link(foam_b.outputs[0], mx.inputs[2])
        shader = mx.outputs[0]
    b.link(shader, out.inputs["Surface"])
    return mat


M_GROUND = ground_material()
M_CTX = context_material()
M_SEA = water_material("M_Water_Sea_preview", (0.05, 0.13, 0.13, 1), 1.0, 0.06, 0.09, 1.4, foam=True)
M_SEA_FAR = water_material("M_Water_Sea_far_preview", (0.030, 0.075, 0.085, 1), 0.55, 0.03, 0.06, 0.35)
M_RIV = water_material("M_Water_Cooum_preview", (0.045, 0.055, 0.035, 1), 0.35, 0.03, 0.25, 0.22)

# ======================================================================= terrain tiles
NT = int(SIZE / TILE)
sand_or_bank = np.zeros((NT, NT), bool)
for tj in range(NT):
    for ti in range(NT):
        r0, c0 = int(tj * TILE + M), int(ti * TILE + M)
        sub = WATERM[r0:r0 + int(TILE) + 1, c0:c0 + int(TILE) + 1]
        has_edge = sub.any() and not sub.all()
        zz = Z[r0:r0 + int(TILE) + 1, c0:c0 + int(TILE) + 1]
        sand_or_bank[tj, ti] = has_edge or (zz < 3.0).mean() > 0.05
spacing = np.where(sand_or_bank, 1.0, 2.0)
print("tile spacing (rows = south->north)\n", spacing)
for tj in range(NT):
    for ti in range(NT):
        s = spacing[tj, ti]
        x0, y0 = ti * TILE, tj * TILE
        xs = np.arange(x0, x0 + TILE + 0.001, s)
        ys = np.arange(y0, y0 + TILE + 0.001, s)
        X, Y = np.meshgrid(xs, ys)
        zz = Z[(Y + M).astype(int), (X + M).astype(int)].copy()
        if s == 1.0:
            # make edges shared with 2 m neighbours collinear (odd vertices = mean of even neighbours)
            for side, (dj, di) in {"W": (0, -1), "E": (0, 1), "S": (-1, 0), "N": (1, 0)}.items():
                nj, ni = tj + dj, ti + di
                if not (0 <= nj < NT and 0 <= ni < NT) or spacing[nj, ni] == 1.0:
                    continue
                if side in ("W", "E"):
                    c = 0 if side == "W" else -1
                    e = zz[:, c]
                    e[1:-1:2] = 0.5 * (e[0:-2:2] + e[2::2])
                else:
                    r = 0 if side == "S" else -1
                    e = zz[r, :]
                    e[1:-1:2] = 0.5 * (e[0:-2:2] + e[2::2])
        name = f"T_ground_{ti}_{tj}"
        me = grid_mesh(name, xs, ys, zz, origin=(x0, y0))
        me.materials.append(M_GROUND)
        ob = bpy.data.objects.new(name, me)
        ob.location = (x0, y0, 0)
        ob["grid_spacing_m"] = s
        ob["unreal_location_cm"] = [(x0 + 10200) * 100, -(y0 + 25850) * 100, 0]
        C_TER.objects.link(ob)


# ======================================================================= water surfaces
def poly_mesh(name, geom, z, mat):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    bm = bmesh.new()
    for poly in polys:
        edges = []
        for ring in poly:
            pts = ring[:-1] if ring[0] == ring[-1] else ring
            vs = [bm.verts.new((p[0], p[1], z)) for p in pts]
            for i in range(len(vs)):
                edges.append(bm.edges.new((vs[i], vs[(i + 1) % len(vs)])))
        bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=edges)
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    uvl = me.uv_layers.new(name="UVMap")
    co = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    li = np.zeros(len(me.loops), int)
    me.loops.foreach_get("vertex_index", li)
    u, v = uv_of(co[li, 0], co[li, 1])
    uvl.data.foreach_set("uv", np.stack([u, v], -1).astype(np.float32).ravel())
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    return ob


ob = poly_mesh("W_sea", water["sea"], water["sea_level"], M_SEA)
ob["water_level_m"] = water["sea_level"]
C_WAT.objects.link(ob)
ob = poly_mesh("W_cooum", water["river"], water["river_level"], M_RIV)
ob["water_level_m"] = water["river_level"]
C_WAT.objects.link(ob)
for p in water["ponds"]:
    ob = poly_mesh("W_pond_" + p["id"].replace("/", "_"), p["geom"], p["level"], M_RIV)
    ob["water_level_m"] = p["level"]
    C_WAT.objects.link(ob)

# ======================================================================= context (render only)
# margin ring (150 m around the slice, same designed data and material; not exported)
def tile_spacing_at(x, y):
    ti, tj = int(np.clip(x // TILE, 0, NT - 1)), int(np.clip(y // TILE, 0, NT - 1))
    return spacing[tj, ti]


fine_al = np.arange(-M, SIZE + M + 0.001, 1.0)
for side in ("W", "E", "S", "N"):
    if side in ("W", "E"):
        pxs = np.arange(-M, 0.001, 2.0) if side == "W" else np.arange(SIZE, SIZE + M + 0.001, 2.0)
        pys = fine_al
    else:
        pxs = np.arange(0, SIZE + 0.001, 1.0)
        pys = np.arange(-M, 0.001, 2.0) if side == "S" else np.arange(SIZE, SIZE + M + 0.001, 2.0)
    X, Y = np.meshgrid(pxs, pys)
    zz = zat(X, Y)
    # make the shared edge match 2 m tiles (odd vertices on the line between their neighbours)
    if side in ("S", "N"):
        r = -1 if side == "S" else 0
        e = zz[r, :]
        for k in range(1, len(pxs) - 1, 2):
            if tile_spacing_at(pxs[k], pys[r]) == 2.0:
                e[k] = 0.5 * (e[k - 1] + e[k + 1])
    else:
        c = -1 if side == "W" else 0
        e = zz[:, c]
        for k in range(1, len(pys) - 1):
            if 0 < pys[k] < SIZE and int(pys[k]) % 2 == 1 and tile_spacing_at(pxs[c], pys[k]) == 2.0:
                e[k] = 0.5 * (e[k - 1] + e[k + 1])
    me = grid_mesh("CTX_margin_" + side, pxs, pys, zz)
    me.materials.append(M_GROUND)
    ob = bpy.data.objects.new("CTX_margin_" + side, me)
    C_CTX.objects.link(ob)

coast = np.array([pt for line in feat["coastline"] for pt in line])
s_pt = coast[np.argmin(coast[:, 1])]
n_pt = coast[np.argmax(coast[:, 1])]
bs = water["coast_fit_south_x_of_y"][1]
bn = water["coast_fit_north_x_of_y"][1]
bp_d, bp_z = water["beach_profile"]
sb_d, sb_z = water["seabed_profile"]


def coast_x(y):
    return np.where(y < 700, s_pt[0] + bs * (y - s_pt[1]), n_pt[0] + bn * (y - n_pt[1]))


FAR = 4000.0
lo, hi = -M, SIZE + M
coarse_lo = np.arange(-FAR, lo, 50.0)
coarse_hi = np.arange(hi + 50.0, SIZE + FAR + 0.1, 50.0)
fine = np.arange(lo, hi + 0.001, 1.0)
full = np.concatenate([coarse_lo, fine, coarse_hi])
patches = {"W": (np.append(coarse_lo, lo), fine), "E": (np.insert(coarse_hi, 0, hi), fine),
           "S": (full, np.append(coarse_lo, lo)), "N": (full, np.insert(coarse_hi, 0, hi))}
for side, (pxs, pys) in patches.items():
    X, Y = np.meshgrid(pxs, pys)
    d = coast_x(Y) - X  # + on land
    zfar = np.where(d >= 0, np.interp(d, bp_d + [2000], bp_z + [3.6]), np.interp(-d, sb_d + [3000], sb_z + [-9.0]))
    # blend to the slice heights at the border (exact match on the shared edge)
    cx, cy = np.clip(X, lo, hi), np.clip(Y, lo, hi)
    zb = zat(cx, cy)
    dist = np.hypot(X - cx, Y - cy)
    t = np.clip(dist / 250.0, 0, 1)
    t = t * t * (3 - 2 * t)
    zz = zb * (1 - t) + zfar * t
    zz = np.where(d > 0, np.maximum(zz, np.minimum(0.3, d * 0.05)), zz)
    me = grid_mesh("CTX_far_" + side, pxs, pys, zz, uv_fn=lambda x, y: (x / 1000.0, y / 1000.0))
    # weights for the shared ground shader
    dl = (coast_x(Y) - X)
    sand = ((dl > 0) & (dl < 420)).astype(float)
    wet = ((dl > -400) & (dl < 25)).astype(float)
    grass = (~(dl < 420)) * 0.35
    soil = (~(dl < 420)) * 0.65
    depth = np.clip(-zz / 8.0, 0, 1)
    wetness = (np.abs(zz) < 0.8).astype(float) * (dl > 0)
    for key, arr in (("dry", sand * (1 - wet)), ("wet", wet), ("grass", grass), ("soil", soil), ("graded", 0 * soil),
                     ("depth", depth), ("wetness", wetness), ("trample", sand * np.clip((dl - 60) / 100, 0, 1))):
        at = me.attributes.new("w_" + key, "FLOAT", "POINT")
        at.data.foreach_set("value", arr.astype(np.float32).ravel())
    me.materials.append(M_CTX)
    ob = bpy.data.objects.new("CTX_far_" + side, me)
    C_CTX.objects.link(ob)
# far sea: a ring around the slice at z = 0 (the slice has its own W_sea)
bm = bmesh.new()
o = SIZE + FAR + 10000
for (ax0, ay0, ax1, ay1) in ((-o, -o, lo, o), (hi, -o, o, o), (lo, -o, hi, lo), (lo, hi, hi, o)):
    vs = [bm.verts.new(v) for v in ((ax0, ay0, 0), (ax1, ay0, 0), (ax1, ay1, 0), (ax0, ay1, 0))]
    bm.faces.new(vs)
me = bpy.data.meshes.new("CTX_far_sea")
bm.to_mesh(me)
bm.free()
uvl = me.uv_layers.new(name="UVMap")
me.materials.append(M_SEA_FAR)
ob = bpy.data.objects.new("CTX_far_sea", me)
C_CTX.objects.link(ob)

# ======================================================================= grass preview (render only, near the eye-level cameras)
# Real grass blades for the close renders.  In Unreal the lawns get landscape grass / foliage later; this is NOT exported.
C_GRS = coll("CONTEXT_GrassPreview_clumps", parent=C_CTX)
C_GRS.hide_render = True
C_GRS.hide_viewport = True


def grass_blade_material():
    mat = bpy.data.materials.new("M_GrassBlade_preview")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    b = NB(t)
    uv = b.node("ShaderNodeUVMap", uv_map="UVMap")
    v = b.sep(uv.outputs[0])[1]  # 0 root .. 1 tip
    oi = b.node("ShaderNodeObjectInfo")
    rnd = oi.outputs["Random"]
    base = b.mix(rnd, (0.06, 0.09, 0.025, 1), (0.12, 0.13, 0.045, 1))
    tip = b.mix(b.math("POWER", rnd, 2.0), (0.22, 0.28, 0.09, 1), (0.48, 0.43, 0.22, 1))
    col = b.mix(b.math("POWER", v, 1.6), base, tip)
    bsdf = b.node("ShaderNodeBsdfPrincipled")
    b.link(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    tr = b.node("ShaderNodeBsdfTranslucent")
    b.link(col, tr.inputs["Color"])
    mx = b.node("ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.3
    b.link(bsdf.outputs[0], mx.inputs[1])
    b.link(tr.outputs[0], mx.inputs[2])
    out = b.node("ShaderNodeOutputMaterial")
    b.link(mx.outputs[0], out.inputs["Surface"])
    return mat


M_BLADE = grass_blade_material()


def make_clump(name, nblades, hmin, hmax, spread, seed):
    rng = np.random.default_rng(seed)
    verts, faces, uvs = [], [], []
    seg = 4
    for k in range(nblades):
        r = spread * math.sqrt(rng.random())
        a = rng.random() * 2 * math.pi
        bx, by = r * math.cos(a), r * math.sin(a)
        h = rng.uniform(hmin, hmax)
        w0 = rng.uniform(0.0025, 0.0045)
        lean = rng.uniform(0.15, 0.7)  # bend (fraction of height)
        la = rng.random() * 2 * math.pi
        fa = rng.random() * 2 * math.pi  # blade facing
        base_i = len(verts)
        for s_ in range(seg + 1):
            t_ = s_ / seg
            off = lean * h * t_ * t_
            cx, cy, cz = bx + off * math.cos(la), by + off * math.sin(la), h * t_ * (1 - 0.25 * lean * t_)
            w = w0 * (1 - t_) + 0.0003
            dx, dy = w * math.cos(fa), w * math.sin(fa)
            verts += [(cx - dx, cy - dy, cz), (cx + dx, cy + dy, cz)]
            uvs += [(0.0, t_), (1.0, t_)]
        for s_ in range(seg):
            i0 = base_i + 2 * s_
            faces.append((i0, i0 + 1, i0 + 3, i0 + 2))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    me.materials.append(M_BLADE)
    ob = bpy.data.objects.new(name, me)
    C_GRS.objects.link(ob)
    return ob


for i in range(4):
    make_clump(f"GRS_clump_lawn_{i}", 26, 0.025, 0.07, 0.04, 100 + i)


def mask_channel(path, ch):
    im = img(path, False)
    px = np.empty(im.size[0] * im.size[1] * 4, np.float32)
    im.pixels.foreach_get(px)
    return px.reshape(im.size[1], im.size[0], 4)[..., ch]  # row 0 = south (Blender), matches Z rows


GRASS_W = mask_channel(os.path.join(DATA, "masks_a.png"), 2)


def grass_patch(name, x0, y0, x1, y1, density, res=0.5):
    xs = np.arange(x0, x1 + 0.001, res)
    ys = np.arange(y0, y1 + 0.001, res)
    X, Y = np.meshgrid(xs, ys)
    me = grid_mesh(name, xs, ys, zat(X, Y))
    r = np.clip(np.round(Y + M).astype(int), 0, N - 1)
    c = np.clip(np.round(X + M).astype(int), 0, N - 1)
    g = GRASS_W[r, c]
    g = np.clip((g - 0.25) / 0.6, 0, 1)
    # fade the density out towards the patch edges so the blades never end in a line
    fade = np.minimum.reduce([X - x0, x1 - X, Y - y0, y1 - Y]) / 12.0
    g = g * np.clip(fade, 0, 1) ** 1.5
    at = me.attributes.new("grass", "FLOAT", "POINT")
    at.data.foreach_set("value", g.astype(np.float32).ravel())
    ob = bpy.data.objects.new(name, me)
    C_CTX.objects.link(ob)
    ng = bpy.data.node_groups.get("GN_GrassPreview")
    if ng is None:
        ng = bpy.data.node_groups.new("GN_GrassPreview", "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        s = ng.interface.new_socket("Density", in_out="INPUT", socket_type="NodeSocketFloat")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        n, l = ng.nodes, ng.links
        gi, go = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
        na = n.new("GeometryNodeInputNamedAttribute")
        na.data_type = "FLOAT"
        na.inputs["Name"].default_value = "grass"
        mul = n.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        l.new(na.outputs["Attribute"], mul.inputs[0])
        l.new(gi.outputs["Density"], mul.inputs[1])
        dist = n.new("GeometryNodeDistributePointsOnFaces")
        dist.distribute_method = "RANDOM"
        l.new(gi.outputs["Geometry"], dist.inputs["Mesh"])
        l.new(mul.outputs[0], dist.inputs["Density"])
        ci = n.new("GeometryNodeCollectionInfo")
        ci.inputs["Collection"].default_value = C_GRS
        ci.inputs["Separate Children"].default_value = True
        ci.inputs["Reset Children"].default_value = True
        iop = n.new("GeometryNodeInstanceOnPoints")
        l.new(dist.outputs["Points"], iop.inputs["Points"])
        l.new(ci.outputs[0], iop.inputs["Instance"])
        iop.inputs["Pick Instance"].default_value = True
        ri = n.new("FunctionNodeRandomValue")
        ri.data_type = "INT"
        ri.inputs["Min"].default_value = 0
        ri.inputs["Max"].default_value = 3
        l.new(ri.outputs["Value"], iop.inputs["Instance Index"])
        rr = n.new("FunctionNodeRandomValue")
        rr.data_type = "FLOAT_VECTOR"
        rr.inputs["Min"].default_value = (-0.12, -0.12, 0.0)
        rr.inputs["Max"].default_value = (0.12, 0.12, 6.283)
        rr.inputs["Seed"].default_value = 3
        l.new(rr.outputs["Value"], iop.inputs["Rotation"])
        rs = n.new("FunctionNodeRandomValue")
        rs.data_type = "FLOAT"
        rs.inputs["Min"].default_value = 0.65
        rs.inputs["Max"].default_value = 1.35
        rs.inputs["Seed"].default_value = 5
        l.new(rs.outputs["Value"], iop.inputs["Scale"])
        l.new(iop.outputs["Instances"], go.inputs["Geometry"])
    ngp = ng.copy()
    ngp.name = "GN_GrassPreview_" + name
    for it in ngp.interface.items_tree:
        if getattr(it, "name", "") == "Density" and it.in_out == "INPUT":
            it.default_value = density
    md = ob.modifiers.new("grass", "NODES")
    md.node_group = ngp
    return ob


grass_patch("CTX_grass_e", 615, 140, 690, 235, 220.0, res=0.25)
grass_patch("CTX_grass_c", 600, 560, 740, 625, 45.0)

# ======================================================================= road centrelines (hidden reference)
rr = json.load(open(os.path.join(DATA, "roads_ref.json")))
for r in rr["roads"]:
    cu = bpy.data.curves.new("REF_" + r["id"], "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(r["pts"]) - 1)
    for p, (x, y), z in zip(sp.points, r["pts"], r["z"]):
        p.co = (x, y, z, 1)
    ob = bpy.data.objects.new("REF_" + r["id"], cu)
    for k in ("name", "highway", "width_m", "lanes", "bridge"):
        ob[k] = r[k]
    C_REF.objects.link(ob)


# ======================================================================= sun + sky (Chennai, 10:00 IST)
def sun_position(lat, lon, y, mo, d, hh, mm, tz):
    """NOAA solar position: returns (azimuth from north clockwise, elevation) in degrees"""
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


AZ, EL = sun_position(13.068, 80.284, 2026, 11, 24, 10, 0, 5.5)
print(f"sun azimuth {AZ:.1f} elevation {EL:.1f}")
sdir = Vector((math.sin(math.radians(AZ)) * math.cos(math.radians(EL)),
               math.cos(math.radians(AZ)) * math.cos(math.radians(EL)), math.sin(math.radians(EL))))
sun = bpy.data.lights.new("Sun_Chennai_1000", "SUN")
sun.energy = 4.2
sun.angle = math.radians(0.53)
sun.color = (1.0, 0.97, 0.92)
so = bpy.data.objects.new("Sun_Chennai_1000", sun)
so.rotation_euler = (-sdir).to_track_quat("-Z", "Y").to_euler()
so["azimuth_deg"], so["elevation_deg"] = AZ, EL
C_LIT.objects.link(so)

world = bpy.data.worlds.new("W_Chennai_sky")
scene.world = world
world.use_nodes = True
wt = world.node_tree
wt.nodes.clear()
HDR = os.path.join(TEX, "hdri", "kloofendal_48d_partly_cloudy_puresky_4k.hdr")
him = bpy.data.images.load(HDR, check_existing=True)
hw, hh = him.size
hp = np.empty(hw * hh * 4, np.float32)
him.pixels.foreach_get(hp)
hp = hp.reshape(hh, hw, 4)[..., :3]
lum = hp @ np.array([0.2126, 0.7152, 0.0722], np.float32)
CLAMP = 30.0
vv, uu = np.unravel_index(np.argmax(lum), lum.shape)
u_s, v_s = (uu + 0.5) / hw, (vv + 0.5) / hh
hdri_alpha = (0.5 - u_s) * 2 * math.pi           # sun angle from +X, counter-clockwise (Blender equirect)
hdri_elev = (v_s - 0.5) * math.pi
rows_el = ((np.arange(hh) + 0.5) / hh - 0.5) * math.pi
d_omega = (2 * math.pi / hw) * (math.pi / hh) * np.cos(rows_el)[:, None]
excess = np.clip(hp - CLAMP, 0, None) * d_omega[..., None]
sun_rgb = excess.sum(axis=(0, 1))                 # irradiance normal to the sun removed by the clamp
del hp, lum, excess
world_alpha = math.radians(90.0 - AZ)
rot_z = hdri_alpha - world_alpha
print(f"HDRI sun elevation {math.degrees(hdri_elev):.1f} deg, removed sun irradiance {sun_rgb}, rot {math.degrees(rot_z):.1f}")
tc = wt.nodes.new("ShaderNodeTexCoord")
mp = wt.nodes.new("ShaderNodeMapping")
mp.inputs["Rotation"].default_value = (0, 0, rot_z)
wt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
env = wt.nodes.new("ShaderNodeTexEnvironment")
env.image = him
wt.links.new(mp.outputs[0], env.inputs["Vector"])
cl = wt.nodes.new("ShaderNodeVectorMath")
cl.operation = "MINIMUM"
cl.inputs[1].default_value = (CLAMP, CLAMP, CLAMP)
wt.links.new(env.outputs["Color"], cl.inputs[0])
bg = wt.nodes.new("ShaderNodeBackground")
bg.inputs["Strength"].default_value = 1.0
wt.links.new(cl.outputs[0], bg.inputs["Color"])
wout = wt.nodes.new("ShaderNodeOutputWorld")
wt.links.new(bg.outputs[0], wout.inputs["Surface"])
sun_e = float(max(sun_rgb))
sun.energy = sun_e
sun.color = tuple(float(c / sun_e) for c in sun_rgb)
so["hdri"] = "kloofendal_48d_partly_cloudy_puresky (Poly Haven, CC0), sun clamped at %.0f and replaced by this lamp" % CLAMP

# aerial perspective: a bounded haze volume (a world volume would be infinite and block the sky)
hz = bpy.data.materials.new("M_Haze_render_only")
hz.use_nodes = True
hz.node_tree.nodes.clear()
vs = hz.node_tree.nodes.new("ShaderNodeVolumePrincipled")
vs.inputs["Density"].default_value = 0.00003
vs.inputs["Color"].default_value = (0.80, 0.85, 0.92, 1)
vs.inputs["Anisotropy"].default_value = 0.5
ho = hz.node_tree.nodes.new("ShaderNodeOutputMaterial")
hz.node_tree.links.new(vs.outputs[0], ho.inputs["Volume"])
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
me = bpy.data.meshes.new("CTX_haze")
bm.to_mesh(me)
bm.free()
me.materials.append(hz)
ob = bpy.data.objects.new("CTX_haze", me)
ob.location = (700, 700, 140)
ob.scale = (9000, 9000, 300)
ob.visible_shadow = True
C_CTX.objects.link(ob)


# ======================================================================= cameras
def cam(name, loc, target, lens, height_above_ground=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 20000
    ob = bpy.data.objects.new(name, cd)
    x, y, z = loc
    if height_above_ground is not None:
        z = float(zat(x, y)) + height_above_ground
    ob.location = (x, y, z)
    tx, ty, tz = target
    if tz is None:
        tz = float(zat(tx, ty))
    d = Vector((tx, ty, tz)) - Vector((x, y, z))
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    C_CAM.objects.link(ob)
    return ob


cam("CAM_a_overview", (250, -520, 520), (820, 700, 0.0), 30)
cam("CAM_b_beach_eye", (1078, 150, 0), (1315, 438, 0.9), 28, height_above_ground=1.6)
cam("CAM_c_bank_eye", (648, 606, 0), (740, 622, -0.3), 28, height_above_ground=1.6)
cam("CAM_d_bank_closeup", (668, 603, 0), (668, 612.5, -0.4), 35, height_above_ground=2.2)
cam("CAM_e_sand_grass_closeup", (647, 152.5, 0), (652, 160.5, None), 35, height_above_ground=1.5)
scene.camera = bpy.data.objects["CAM_a_overview"]

# ======================================================================= render settings (CPU only)
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "CPU"
cy.samples = 128
cy.use_adaptive_sampling = True
cy.adaptive_threshold = 0.02
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.denoising_use_gpu = False
cy.max_bounces = 8
cy.diffuse_bounces = 3
cy.glossy_bounces = 3
cy.transmission_bounces = 6
cy.volume_bounces = 1
cy.transparent_max_bounces = 4
cy.caustics_reflective = False
cy.caustics_refractive = False
cy.dicing_rate = 1.0
cy.offscreen_dicing_scale = 8.0
scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.render.image_settings.file_format = "PNG"
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Base Contrast"
except Exception as e:  # noqa
    print("view transform:", e)
scene.view_settings.exposure = -0.8
print("view transform", scene.view_settings.view_transform, scene.view_settings.look)

os.makedirs(os.path.dirname(BLEND), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=BLEND)
try:
    bpy.ops.file.make_paths_relative()
except Exception as e:  # noqa
    print("relpaths:", e)
bpy.ops.wm.save_as_mainfile(filepath=BLEND)
print("saved", BLEND)
