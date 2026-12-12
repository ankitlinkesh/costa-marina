"""Cycles preview of the condensed Tamil Nadu world (run tn_terrain.py first).  Nothing is saved except the pictures.

    blender -b --factory-startup --python tn_preview.py -- <tag> [cameras...] [--res WxH] [--samples N]

Every camera gets its own scene content: 2 m ground and undergrowth near it, 12 m ground elsewhere, trees only where it can see them.
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tn_farm  # noqa: E402
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
GEN = os.path.join(ROOT, "Data", "Generated", "condensed_tn")
if os.path.isdir(GEN + "_kolli"):                                     # stage 2, when tn_kolli.py has been run
    GEN += "_kolli"
NM = os.path.join(ROOT, "Game", "Art", "NapierMarina")
argv = sys.argv[sys.argv.index("--") + 1:]
opt = {"--res": "1280x720", "--samples": "40"}
for k in list(opt):
    if k in argv:
        i = argv.index(k)
        opt[k] = argv[i + 1]
        del argv[i:i + 2]
TAG, WANT = argv[0], argv[1:]

Z = np.load(os.path.join(GEN, "height.npy"))
COV = np.load(os.path.join(GEN, "landcover.npy"))
D = json.load(open(os.path.join(GEN, "roads.json")))
PADDY = np.load(os.path.join(GEN, "paddy.npy")) if GEN.endswith("_kolli") else np.zeros_like(COV)
STEP, SIZE, COVER = D["step_m"], D["size_m"], D["cover"]
ID = {k: i for i, k in enumerate(COVER)}
ROADS = {r["name"]: dict(r, p=np.array(r["p"]), bridge=np.array(r["bridge"], bool)) for r in D["roads"]}
PAL = np.array([[.30, .27, .12], [.10, .20, .18], [.55, .45, .28], [.07, .075, .028], [.17, .15, .125], [.11, .14, .035], [.16, .24, .05],
                [.42, .12, .045], [.05, .10, .04], [.26, .24, .22], [.10, .12, .09]])
FARM = json.load(open(os.path.join(GEN, "farms.json"))) if GEN.endswith("_kolli") else dict(streams=[], paths=[], huts=[], palms=[], bananas=[])
CROP = np.array([[0, 0, 0], [.085, .115, .03], [.07, .065, .04], [.20, .27, .05], [.10, .17, .03], [.42, .29, .07]])     # see tn_kolli.py
rng = np.random.default_rng(7)


def at(x, y):
    """ground height, bilinear"""
    fx, fy = np.clip(np.asarray(x, float) / STEP, 0, Z.shape[1] - 1.001), np.clip(np.asarray(y, float) / STEP, 0, Z.shape[0] - 1.001)
    i, j = fy.astype(int), fx.astype(int)
    a, b = fx - j, fy - i
    return (Z[i, j] * (1 - a) + Z[i, j + 1] * a) * (1 - b) + (Z[i + 1, j] * (1 - a) + Z[i + 1, j + 1] * a) * b


def cover_at(x, y):
    return COV[np.clip((np.asarray(y) / STEP).round().astype(int), 0, COV.shape[0] - 1), np.clip((np.asarray(x) / STEP).round().astype(int), 0, COV.shape[1] - 1)]


def near_road():
    """metres to the nearest road edge on a 4 m grid, up to 30 m"""
    n = SIZE // 4 + 1
    d = np.full((n, n), 99.0, np.float32)
    P = np.vstack([np.c_[r["p"][:, :2], np.full(len(r["p"]), r["half_width"])] for r in ROADS.values()])
    for q, extra in [(q, 0.3) for q in FARM["paths"]] + [(q, 1.0) for q in FARM["streams"]]:       # plants keep off these too
        P = np.vstack([P, np.c_[np.array(q["p"])[:, :2], np.ones(len(q["p"])) * q["half_width"] + extra]])
    P = np.vstack([P] + [[[q["x"], q["y"], 6.5]] for q in FARM["huts"]])
    for di in range(-9, 10):
        for dj in range(-9, 10):
            i, j = (P[:, 1] / 4).round().astype(int) + di, (P[:, 0] / 4).round().astype(int) + dj
            ok = (i >= 0) & (j >= 0) & (i < n) & (j < n)
            np.minimum.at(d, (i[ok], j[ok]), (np.hypot(i * 4 - P[:, 1], j * 4 - P[:, 0]) - P[:, 2])[ok].astype(np.float32))
    return d


ROADD = near_road()


def clear_of_road(x, y):
    return ROADD[np.clip((y / 4).round().astype(int), 0, ROADD.shape[0] - 1), np.clip((x / 4).round().astype(int), 0, ROADD.shape[1] - 1)]


# ------------------------------------------------------------------ scene and materials
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc.render.engine = "CYCLES"
cp = bpy.context.preferences.addons["cycles"].preferences
cp.compute_device_type = "OPTIX"
cp.get_devices()
for d in cp.devices:
    d.use = d.type == "OPTIX"
sc.cycles.device = "GPU"
sc.cycles.samples = int(opt["--samples"])
sc.cycles.use_denoising = True
sc.cycles.max_bounces, sc.cycles.transparent_max_bounces = 6, 16
sc.render.resolution_x, sc.render.resolution_y = map(int, opt["--res"].split("x"))
sc.view_settings.exposure = 0.9
world = bpy.data.worlds.new("sky")
sc.world = world
world.use_nodes = True
wn = world.node_tree
sky = wn.nodes.new("ShaderNodeTexSky")
bg = next(n for n in wn.nodes if n.type == "BACKGROUND")
wn.links.new(sky.outputs[0], bg.inputs[0])
sky.sun_disc = False
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.angle = math.radians(0.7)
sc.collection.objects.link(sun)
HAZE = bpy.data.node_groups.new("haze", "ShaderNodeTree")          # cheap distance haze, mixed over every surface
HAZE.interface.new_socket("Shader", in_out="INPUT", socket_type="NodeSocketShader")
HAZE.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
hn, hl = HAZE.nodes, HAZE.links
gi, go = hn.new("NodeGroupInput"), hn.new("NodeGroupOutput")
cam_n, mul, ex, inv, mix, em, lp, cm = (hn.new(t) for t in ("ShaderNodeCameraData", "ShaderNodeMath", "ShaderNodeMath", "ShaderNodeMath", "ShaderNodeMixShader",
                                                            "ShaderNodeEmission", "ShaderNodeLightPath", "ShaderNodeMath"))
mul.operation, mul.inputs[1].default_value = "MULTIPLY", -1 / 22000
ex.operation, inv.operation, inv.inputs[0].default_value, cm.operation = "EXPONENT", "SUBTRACT", 1, "MULTIPLY"
for a, b in ((cam_n.outputs["View Distance"], mul.inputs[0]), (mul.outputs[0], ex.inputs[0]), (ex.outputs[0], inv.inputs[1]), (inv.outputs[0], cm.inputs[0]),
             (lp.outputs["Is Camera Ray"], cm.inputs[1]), (cm.outputs[0], mix.inputs[0]), (gi.outputs[0], mix.inputs[1]), (em.outputs[0], mix.inputs[2]),
             (mix.outputs[0], go.inputs[0])):
    hl.new(a, b)


def hazed(m):
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    if not out.inputs[0].links:
        return m
    src = out.inputs[0].links[0].from_socket
    g = nt.nodes.new("ShaderNodeGroup")
    g.node_tree = HAZE
    nt.links.new(src, g.inputs[0])
    nt.links.new(g.outputs[0], out.inputs[0])
    return m


def plain(name, col, rough=0.8, metal=0.0, attr=None, noise=0.0, image=None, scale=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    b.inputs["Base Color"].default_value = (*col, 1)
    last = None
    if attr:
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = attr
        last = a.outputs["Color"]
    if image:
        tc, mp, im = (nt.nodes.new(t) for t in ("ShaderNodeNewGeometry", "ShaderNodeMapping", "ShaderNodeTexImage"))
        mp.inputs["Scale"].default_value = (1 / scale,) * 3
        im.image = bpy.data.images.load(image, check_existing=True)
        nt.links.new(tc.outputs["Position"], mp.inputs[0])
        nt.links.new(mp.outputs[0], im.inputs[0])
        if last:                                                     # the picture only gives light and dark, the attribute the colour
            bw, k, mx = (nt.nodes.new(t) for t in ("ShaderNodeRGBToBW", "ShaderNodeMath", "ShaderNodeVectorMath"))
            k.operation, k.inputs[1].default_value, mx.operation = "MULTIPLY", 3.6, "MULTIPLY"
            for s, e in ((im.outputs[0], bw.inputs[0]), (bw.outputs[0], k.inputs[0]), (last, mx.inputs[0]), (k.outputs[0], mx.inputs[1])):
                nt.links.new(s, e)
            last = mx.outputs[0]
        else:
            last = im.outputs[0]
    for wave, amt in ((0.9, noise), (14, noise), (120, noise * 0.7)) if noise else ():
        g, nz, mr, mx = (nt.nodes.new(t) for t in ("ShaderNodeNewGeometry", "ShaderNodeTexNoise", "ShaderNodeMapRange", "ShaderNodeVectorMath"))
        nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 1 / wave, 5
        mr.inputs[1].default_value, mr.inputs[2].default_value, mr.inputs[3].default_value, mr.inputs[4].default_value = 0.3, 0.7, 1 - amt, 1 + amt
        mx.operation = "MULTIPLY"
        nt.links.new(g.outputs["Position"], nz.inputs["Vector"])
        nt.links.new(nz.outputs[0], mr.inputs[0])
        if last:
            nt.links.new(last, mx.inputs[0])
        else:
            mx.inputs[0].default_value = col
        nt.links.new(mr.outputs[0], mx.inputs[1])
        last = mx.outputs[0]
    if last:
        nt.links.new(last, b.inputs["Base Color"])
    return hazed(m)


tex = lambda n: next(os.path.join(NM, "textures", n, f) for f in os.listdir(os.path.join(NM, "textures", n)) if "diff" in f)
M = dict(ground=plain("ground", (.2, .2, .1), 0.95, attr="Col", noise=0.3, image=tex("leafy_grass"), scale=3.0), asphalt=plain("asphalt", (.08,) * 3, 0.75, image=tex("asphalt_02"), scale=4.0, noise=0.12),
         dirt=plain("dirt", (.27, .105, .05), 0.95, noise=0.3), white=plain("white", (.7, .7, .68), 0.6, noise=0.15), yellow=plain("yellow", (.75, .42, .05), 0.6, noise=0.15),
         steel=plain("steel", (.5, .52, .54), 0.4, 0.8), concrete=plain("concrete", (.4, .38, .35), 0.85, noise=0.15), water=plain("water", (.02, .07, .075), 0.07),
         sea=plain("sea", (.012, .075, .10), 0.12))
for k in ("water", "sea"):                                          # ripples
    nt = M[k].node_tree
    g, nz, bp = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value, bp.inputs["Strength"].default_value = 0.25, 6, 0.25
    nt.links.new(g.outputs["Position"], nz.inputs["Vector"])
    nt.links.new(nz.outputs[0], bp.inputs["Height"])
    nt.links.new(bp.outputs[0], next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED").inputs["Normal"])


def mesh(name, v, f, mat, smooth=False, col=None):
    me = bpy.data.meshes.new(name)
    v, f = np.asarray(v, np.float32), np.asarray(f, np.int32)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(f.size)
    me.loops.foreach_set("vertex_index", f.ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start", np.arange(len(f), dtype=np.int32) * f.shape[1])
    me.polygons.foreach_set("use_smooth", np.full(len(f), smooth))
    if col is not None:
        a = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.c_[col, np.ones(len(col))].astype(np.float32).ravel())
    me.update(calc_edges=True)
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    sc.collection.objects.link(o)
    return o


def grid(name, x0, x1, y0, y1, k, hole=None, drop=0.0):
    """ground at every k-th height sample inside the box (metres), without the cells inside `hole`"""
    j, i = np.arange(int(x0 / STEP), int(x1 / STEP) + 1, k), np.arange(int(y0 / STEP), int(y1 / STEP) + 1, k)
    X, Y = np.meshgrid(j * STEP, i * STEP)
    c = PAL[COV[np.ix_(i, j)]]
    for _ in range(2):                                               # soften the borders between covers
        c = (c + np.roll(c, 1, 0) + np.roll(c, -1, 0) + np.roll(c, 1, 1) + np.roll(c, -1, 1)) / 5
    q = PADDY[np.ix_(i, j)]
    c = np.where((q > 0)[..., None], CROP[q], c)
    n, m = len(i), len(j)
    a = (np.arange(n - 1)[:, None] * m + np.arange(m - 1)).ravel()
    f = np.c_[a, a + 1, a + m + 1, a + m]
    if hole:
        cx, cy = (X[:-1, :-1] + k * STEP / 2).ravel(), (Y[:-1, :-1] + k * STEP / 2).ravel()
        f = f[~((cx > hole[0]) & (cx < hole[1]) & (cy > hole[2]) & (cy < hole[3]))]
    return mesh(name, np.c_[X.ravel(), Y.ravel(), Z[np.ix_(i, j)].ravel() - drop], f, M["ground"], True, c.reshape(-1, 3))


# ------------------------------------------------------------------ roads (the whole world, once)
def frame(p):
    t = np.gradient(p[:, :2], axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    return np.c_[-t[:, 1], t[:, 0]]                                  # left-hand normal


def strip(p, n, a, b, dz, keep=None):
    """ribbon between offsets a and b (positive = left)"""
    v = np.empty((len(p) * 2, 3))
    v[0::2], v[1::2] = np.c_[p[:, :2] + n * b, p[:, 2] + dz], np.c_[p[:, :2] + n * a, p[:, 2] + dz]
    i = np.arange(len(p) - 1) if keep is None else np.flatnonzero(keep[:-1] & keep[1:])
    return v, np.c_[i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2]


def join(parts):
    v, f, n = [], [], 0
    for a, b in parts:
        v.append(a); f.append(b + n); n += len(a)
    return np.vstack(v), np.vstack(f)


def build_roads():
    B = {k: [] for k in ("asphalt", "dirt", "white", "yellow", "steel", "concrete")}
    for r in ROADS.values():
        p, h, k = r["p"], r["half_width"], r["kind"]
        n, s = frame(p), np.r_[0, np.cumsum(np.hypot(*np.diff(p[:, :2], axis=0).T))]
        if k == "trail":
            B["dirt"].append(strip(p, n, -h, h, 0.08))
            continue
        B["asphalt"].append(strip(p, n, -h, h, 0.10))
        for e in (-1, 1):
            B["white"].append(strip(p, n, e * (h - 0.35) - 0.06, e * (h - 0.35) + 0.06, 0.125))
        B["yellow" if k in ("ghat", "hill") else "white"].append(strip(p, n, -0.06, 0.06, 0.125, (s % 9) < 5))
        for e in (-1, 1):                                            # barrier where the ground falls away, and along bridges
            o = p[:, :2] + n * e * (h + 5)
            fall = (p[:, 2] - at(o[:, 0], o[:, 1]) > 1.2) | r["bridge"]
            fall = np.convolve(fall, np.ones(9), "same") > 4
            for z0, z1 in ((0.45, 0.76),):
                q = p[:, :2] + n * e * (h + 0.55)
                v = np.empty((len(p) * 2, 3))
                v[0::2], v[1::2] = np.c_[q, p[:, 2] + z0], np.c_[q, p[:, 2] + z1]
                i = np.flatnonzero(fall[:-1] & fall[1:])
                B["steel"].append((v, np.c_[i * 2, i * 2 + 2, i * 2 + 3, i * 2 + 1]))
            u = np.arange(0, s[-1], 4.0)
            i = np.searchsorted(s, u).clip(0, len(p) - 1)
            i = i[fall[i]]
            q = p[i, :2] + n[i] * e * (h + 0.65)
            c = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * 0.06
            v = np.concatenate([np.c_[q + d, p[i, 2] + z] for z in (-0.6, 0.8) for d in c]).reshape(8, -1, 3).transpose(1, 0, 2).reshape(-1, 3)
            F = np.array([[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7]])
            B["steel"].append((v, (np.arange(len(i))[:, None, None] * 8 + F).reshape(-1, 4)))
        if r["bridge"].any():                                        # deck sides, underside and piers
            b = r["bridge"]
            for e in (-1, 1):
                q = p[:, :2] + n * e * (h + 0.8)
                v = np.empty((len(p) * 2, 3))
                v[0::2], v[1::2] = np.c_[q, p[:, 2] - 1.3], np.c_[q, p[:, 2] + 0.35]
                i = np.flatnonzero(b[:-1] & b[1:])
                B["concrete"].append((v, np.c_[i * 2, i * 2 + 2, i * 2 + 3, i * 2 + 1]))
            B["concrete"].append(strip(p, n, -h - 0.8, h + 0.8, -1.3, b))
            B["concrete"].append(strip(p, n, -h - 0.8, h + 0.8, 0.07, b))
            i = np.flatnonzero(b)[::10]
            q = p[i, :2]
            for e in (-0.55, 0.55):
                c = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * 0.7
                v = np.concatenate([np.c_[q + n[i] * e * h + d, np.full(len(i), -8.0) if z else p[i, 2] - 1.3] for z in (1, 0) for d in c])
                v = v.reshape(8, -1, 3).transpose(1, 0, 2).reshape(-1, 3)
                B["concrete"].append((v, (np.arange(len(i))[:, None, None] * 8 + F).reshape(-1, 4)))
    for k, parts in B.items():
        if parts:
            mesh("roads_" + k, *join(parts), M[k])


build_roads()
wet = [PADDY[a:PADDY.shape[0] - 1 + a, b:PADDY.shape[1] - 1 + b] == 2 for a in (0, 1) for b in (0, 1)]
i, j = np.nonzero(wet[0] | wet[1] | wet[2] | wet[3])                 # water in the flooded fields; its edge runs into the bund
if len(i):
    lv = np.max([np.where(PADDY[i + a, j + b] == 2, Z[i + a, j + b], -99) for a in (0, 1) for b in (0, 1)], axis=0) + 0.08
    v = np.stack([np.c_[(j + b) * STEP, (i + a) * STEP, lv] for a, b in ((0, 0), (0, 1), (1, 1), (1, 0))], 1).reshape(-1, 3)
    mesh("paddy_water", v, np.arange(len(v)).reshape(-1, 4), plain("paddy_water", (.05, .06, .045), 0.03))
rv = np.array(D["river"]["p"])
hw = np.array(D["river"]["half_width"])[:, None] + 3
rn = frame(rv)
v = np.empty((len(rv) * 2, 3))
lv = np.array(D["river"]["level"]) - 0.3
v[0::2], v[1::2] = np.c_[rv + rn * hw, lv], np.c_[rv - rn * hw, lv]
i = np.arange(len(rv) - 1)
mesh("river", v, np.c_[i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2], M["water"], True)
mesh("sea", [(-300000, -300000, 0), (300000, -300000, 0), (300000, 300000, 0), (-300000, 300000, 0)], [(0, 1, 2, 3)], M["sea"])


# ------------------------------------------------------------------ hamlets
def model(name, parts, mats):
    """one object from a tn_farm model"""
    obs = [mesh(name + "_" + k, v, f, mats[k], k in ("frond", "banana", "trunk", "stem", "nut")) for k, (v, f) in parts.items()]
    with bpy.context.temp_override(active_object=obs[0], object=obs[0], selected_objects=obs, selected_editable_objects=obs):
        bpy.ops.object.join()
    obs[0].name = name
    return obs[0]


PALMS = BANANAS = []
if FARM["huts"]:
    base = dict(plinth=plain("plinth", (.23, .20, .17), .9, noise=.2), wood=plain("hwood", (.12, .065, .035), .7, noise=.25), tile=plain("tile", (.27, .055, .02), .85, noise=.3),
                dark=plain("dark", (.012, .012, .014), .3), clay=plain("clay", (.40, .16, .07), .7), trunk=plain("trunk", (.22, .19, .15), .9, noise=.3),
                stalk=plain("stalk", (.22, .25, .06), .6), frond=plain("frond", (.045, .085, .014), .5, noise=.2), nut=plain("nut", (.16, .20, .04), .5),
                stem=plain("stem", (.20, .24, .08), .6, noise=.25), banana=plain("banana", (.085, .17, .025), .45, noise=.2))
    houses = []
    for i, (wall, band, paint) in enumerate(tn_farm.STYLES):
        houses.append(model(f"house{i}", tn_farm.house(i), dict(base, wall=plain(f"wall{i}", wall, .9, noise=.07), band=plain(f"band{i}", band, .8, noise=.1), paint=plain(f"paint{i}", paint, .5))))
    for q in FARM["huts"]:
        o = bpy.data.objects.new("hut", houses[q["style"]].data)
        o.location, o.rotation_euler = (q["x"], q["y"], q["z"]), (0, 0, math.radians(q["face_deg"]))
        sc.collection.objects.link(o)
    PALMS, BANANAS = [model(f"palm{i}", tn_farm.palm(i), base) for i in range(3)], [model(f"banana{i}", tn_farm.banana(i), base) for i in range(3)]
    for o in houses + PALMS + BANANAS:
        sc.collection.objects.unlink(o)                              # kept only to be copied
    parts = []
    for q in FARM["paths"]:
        p = np.array(q["p"])
        n, h = frame(p), q["half_width"] * (1 + .18 * np.sin(np.arange(len(p)) / 3.1) + .1 * np.sin(np.arange(len(p)) / 1.3))
        e = np.linspace(-1, 1, 5)
        xy = p[:, None] + n[:, None] * (h[:, None] * e)[..., None]
        z = at(xy[..., 0], xy[..., 1]) + np.array([-.06, .05, .03, .05, -.06])
        a = (np.arange(len(p) - 1)[:, None] * 5 + np.arange(4)).ravel()
        parts.append((np.concatenate([xy, z[..., None]], -1).reshape(-1, 3), np.c_[a, a + 1, a + 6, a + 5][:, ::-1]))
    mesh("farm_paths", *join(parts), plain("path", (.2, .1, .05), .95, noise=.2, image=tex("park_dirt"), scale=2.5), True)
    parts = []
    for q in FARM["streams"]:
        p = np.array(q["p"])
        h = np.array(q["half_width"])[:, None] + .5
        parts.append(strip(np.c_[p[:, :2], p[:, 2]], frame(p) * h, -1, 1, 0))
    mesh("streams", *join(parts), M["water"], True)


# ------------------------------------------------------------------ plants
LIB = bpy.data.collections.new("plants")                             # not linked to the scene: only instanced


def plant(asset, res, names):
    f = os.path.join(NM, "assets", "polyhaven", asset, f"{asset}_{res}.blend")
    with bpy.data.libraries.load(f) as (src, dst):
        dst.objects = [n for n in src.objects if names(n)]
    obs = [o for o in dst.objects if o and o.type == "MESH" and len(o.data.polygons)]
    for o in obs:
        for m in o.data.materials:
            if m and not m.get("done"):
                m["done"] = 1
                if any(w in m.name for w in ("leaves", "shrub", "fern", "grass")):
                    tint(m)
                hazed(m)
    return obs


def tint(m):
    """leaf colour x the instance's own colour (attribute `tint`)"""
    nt = m.node_tree
    sock = next(s for n in nt.nodes for s in n.inputs if s.links and s.name in ("Base Color", "Diffuse"))   # Poly Haven wraps the shader in a group
    src = sock.links[0].from_socket
    a, bw, mr, mx = (nt.nodes.new(t) for t in ("ShaderNodeAttribute", "ShaderNodeRGBToBW", "ShaderNodeMath", "ShaderNodeVectorMath"))
    a.attribute_type, a.attribute_name = "INSTANCER", "tint"
    mr.operation, mr.inputs[1].default_value = "MULTIPLY", 5.0
    mx.operation = "MULTIPLY"
    nt.links.new(src, bw.inputs[0])
    nt.links.new(bw.outputs[0], mr.inputs[0])
    nt.links.new(a.outputs["Color"], mx.inputs[0])
    nt.links.new(mr.outputs[0], mx.inputs[1])
    nt.links.new(mx.outputs[0], sock)


lod1 = lambda n: n.endswith("tree_LOD1") or n.endswith("02_LOD1")
TREES = plant("jacaranda_tree", "2k", lod1) + plant("tree_small_02", "2k", lod1) + plant("island_tree_02", "2k", lod1)
HEIGHT = [13, 11, 10]
big = lambda obs, n: sorted((o for o in obs if len(o.data.polygons) < 60000), key=lambda o: -o.dimensions.z)[:n]
UNDER = [o for k in ("shrub_02",) for o in big(plant(k, "2k", lambda n: "LOD1" in n), 1)] + big(plant("fern_02", "1k", lambda n: True), 2)
ROCKS = big(plant("rock_moss_set_01", "1k", lambda n: True), 6) if FARM["huts"] else []
print("rocks", [(o.name, len(o.data.polygons), [round(v, 2) for v in o.dimensions]) for o in ROCKS], flush=True)
GRASS = big(plant("grass_medium_01", "1k", lambda n: "LOD1" in n and "geonodes" not in n), 5)
print("plants", [(o.name, len(o.data.polygons), [round(x, 1) for x in o.dimensions]) for o in TREES + UNDER + GRASS], flush=True)


def scatter(name, kinds, pos, which, scale, colour):
    """one geometry-nodes instancer per plant"""
    for k, src in enumerate(kinds):
        s = which == k
        if not s.any():
            continue
        me = bpy.data.meshes.new(name)
        me.vertices.add(int(s.sum()))
        me.vertices.foreach_set("co", pos[s].astype(np.float32).ravel())
        for an, t, val in (("size", "FLOAT", scale[s]), ("turn", "FLOAT", rng.uniform(0, 6.283, s.sum()))):
            me.attributes.new(an, t, "POINT").data.foreach_set("value", val.astype(np.float32))
        me.attributes.new("tint", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", colour[s].astype(np.float32).ravel())
        o = bpy.data.objects.new(name, me)
        sc.collection.objects.link(o)
        ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        a, b, inst, info, sz, tn, cx = (ng.nodes.new(t) for t in ("NodeGroupInput", "NodeGroupOutput", "GeometryNodeInstanceOnPoints", "GeometryNodeObjectInfo",
                                                                   "GeometryNodeInputNamedAttribute", "GeometryNodeInputNamedAttribute", "ShaderNodeCombineXYZ"))
        info.inputs["Object"].default_value = src
        info.inputs["As Instance"].default_value = True
        sz.inputs[0].default_value, tn.inputs[0].default_value = "size", "turn"
        mp = ng.nodes.new("GeometryNodeMeshToPoints")
        for x, y in ((a.outputs[0], mp.inputs["Mesh"]), (mp.outputs[0], inst.inputs["Points"]), (info.outputs["Geometry"], inst.inputs["Instance"]),
                     (sz.outputs["Attribute"], inst.inputs["Scale"]), (tn.outputs["Attribute"], cx.inputs["Z"]), (cx.outputs[0], inst.inputs["Rotation"]),
                     (inst.outputs[0], b.inputs[0])):
            ng.links.new(x, y)
        o.modifiers.new("i", "NODES").node_group = ng


def jitter_grid(x0, x1, y0, y1, d):
    x, y = np.meshgrid(np.arange(x0, x1, d), np.arange(y0, y1, d))
    x, y = x.ravel() + rng.uniform(-.45, .45, x.size) * d, y.ravel() + rng.uniform(-.45, .45, y.size) * d
    ok = (x > 2) & (y > 2) & (x < SIZE - 4) & (y < SIZE - 4)
    return x[ok], y[ok]


GREEN = np.array([[.16, .25, .06], [.10, .19, .05], [.20, .27, .06], [.12, .22, .08], [.24, .24, .07]])
BLOOM = np.array([[.50, .30, .62], [.72, .36, .50], [.78, .50, .10], [.66, .13, .07]])      # jacaranda, tabebuia pink, copper pod, gulmohar


def plants(eye, tgt, lens, open_m):
    f = np.array(tgt[:2], float) - eye[:2]
    f /= np.linalg.norm(f)
    cosfov = math.cos(math.atan(18 / lens) + 0.12)
    pitch = math.atan2(eye[2] - tgt[2], math.hypot(tgt[0] - eye[0], tgt[1] - eye[1]))

    def seen(x, y, margin):
        dx, dy = x - eye[0], y - eye[1]
        r = np.hypot(dx, dy)
        return (dx * f[0] + dy * f[1] > r * cosfov) | (r < margin) | (pitch > 0.9)

    def opened(x, y):                                                 # a cleared viewpoint in front of the camera
        dx, dy = x - eye[0], y - eye[1]
        a, b = dx * f[0] + dy * f[1], -dx * f[1] + dy * f[0]
        return (open_m > 0) & (a > -15) & (a < open_m) & (np.abs(b) < 25 + np.abs(a) * 0.9)

    # shortcut: no trees beyond 6.5 km, where the green ground colour reads as forest; raise it if the far hills look bare
    x, y = jitter_grid(0, SIZE, 0, SIZE, 9.5)
    r = np.hypot(x - eye[0], y - eye[1])
    k = seen(x, y, 60) & (r < 6500) & (r > 5)
    x, y, r = x[k], y[k], r[k]
    c, u = cover_at(x, y), rng.random(len(x))
    dens = np.select([c == ID["forest"], c == ID["mangrove"], c == ID["tea"], c == ID["plain"], c == ID["urban"], c == ID["rock"]], [.95, .95, .05, .06, .05, .12], 0)
    gap = clear_of_road(x, y)
    k = (u < dens) & (gap > 3.2) & ~opened(x, y)
    x, y, gap, r, c = x[k], y[k], gap[k], r[k], c[k]
    which = rng.choice(3, len(x), p=[.35, .40, .25])
    tall = np.array(HEIGHT)[which] * rng.uniform(.75, 1.3, len(x)) * np.where(gap < 6, 0.7, 1) * np.where(c == ID["mangrove"], .5, 1)
    size = tall / np.array([o.dimensions.z for o in TREES])[which]
    col = GREEN[rng.integers(0, len(GREEN), len(x))] * rng.uniform(.75, 1.25, (len(x), 1))
    patch = np.sin(x / 130) * np.sin(y / 170 + 1) + rng.normal(0, .25, len(x))
    bl = (rng.random(len(x)) < np.where(gap < 22, .42, .03)) & (patch > -.1) & (c != ID["mangrove"])
    hue = ((np.sin(x / 310 + 2) + np.sin(y / 270)) * 1.2 + 2 + rng.normal(0, .35, len(x))).clip(0, 3).astype(int)
    col[bl] = BLOOM[hue[bl]] * rng.uniform(.85, 1.15, (bl.sum(), 1))
    which[bl] = np.where(rng.random(bl.sum()) < .7, 0, 1)
    size[bl] = tall[bl] / np.array([o.dimensions.z for o in TREES])[which[bl]]
    scatter("trees", TREES, np.c_[x, y, at(x, y) - 0.15], which, size, col)
    nt = len(x)
    R = 170                                                           # undergrowth close by
    x, y = jitter_grid(eye[0] - R, eye[0] + R, eye[1] - R, eye[1] + R, 1.5)
    k = seen(x, y, 8) & (clear_of_road(x, y) > 1.6) & np.isin(cover_at(x, y), [ID["forest"], ID["tea"], ID["plain"], ID["mangrove"]]) & (rng.random(len(x)) < .55)
    k &= ~opened(x, y) & (np.hypot(x - eye[0], y - eye[1]) > 3)
    x, y = x[k], y[k]
    which = rng.integers(0, len(UNDER), len(x))
    scatter("under", UNDER, np.c_[x, y, at(x, y) - .05], which, rng.uniform(.6, 1.3, len(x)), GREEN[rng.integers(0, 5, len(x))] * rng.uniform(.8, 1.4, (len(x), 1)))
    x, y = jitter_grid(eye[0] - 140, eye[0] + 140, eye[1] - 140, eye[1] + 140, .34)      # rice plants
    q = PADDY[np.clip((y / STEP).round().astype(int), 0, PADDY.shape[0] - 1), np.clip((x / STEP).round().astype(int), 0, PADDY.shape[1] - 1)]
    k = (q > 1) & seen(x, y, 4) & (rng.random(len(x)) < np.array([0, 0, .35, 1, 1, 1])[q])
    x, y, q = x[k], y[k], q[k]
    scatter("rice", GRASS[:2], np.c_[x, y, at(x, y) - .02], rng.integers(0, 2, len(x)), np.array([0, 0, 1.0, 1.7, 2.6, 2.6])[q] * rng.uniform(.8, 1.2, len(x)),
            np.array([[0] * 3, [0] * 3, [.22, .34, .06], [.26, .38, .06], [.15, .27, .04], [.55, .40, .10]])[q] * rng.uniform(.85, 1.15, (len(x), 1)))
    for key, kinds in (("palms", PALMS), ("bananas", BANANAS)):
        q = np.array(FARM[key])
        if len(q):
            scatter(key, kinds, q, rng.integers(0, 3, len(q)), rng.uniform(.85, 1.15, len(q)), np.ones((len(q), 3)))
    if ROCKS:                                                         # stones in and beside the streams
        for q in FARM["streams"]:
            p = np.array(q["p"])
            p = p[np.hypot(p[:, 0] - eye[0], p[:, 1] - eye[1]) < 400]
            if len(p):
                i = rng.integers(0, len(p), len(p) * 5)
                o = p[i, :2] + rng.normal(0, 1.7, (len(i), 2))
                big_ = np.array([max(k.dimensions) / k.scale.x for k in ROCKS])
                which = rng.integers(0, len(ROCKS), len(i))
                scatter("stones", ROCKS, np.c_[o, at(o[:, 0], o[:, 1]) - .05], which, rng.lognormal(-.35, .5, len(i)).clip(.3, 2.2) / big_[which], np.ones((len(i), 3)))
    ng = 0
    if GRASS:
        x, y = jitter_grid(eye[0] - 60, eye[0] + 60, eye[1] - 60, eye[1] + 60, .24)
        bank = PADDY[np.clip((y / STEP).round().astype(int), 0, PADDY.shape[0] - 1), np.clip((x / STEP).round().astype(int), 0, PADDY.shape[1] - 1)] == 1
        k = seen(x, y, 4) & (clear_of_road(x, y) > .9) & (np.isin(cover_at(x, y), [ID["forest"], ID["tea"], ID["plain"]]) | bank & (rng.random(len(x)) < .7))
        x, y = x[k], y[k]
        dry = (np.sin(x / 9) + np.sin(y / 7 + 1) + rng.normal(0, .5, len(x)) > .6)[:, None]
        scatter("grass", GRASS, np.c_[x, y, at(x, y) - .02], rng.integers(0, len(GRASS), len(x)), rng.uniform(1.2, 2.8, len(x)),
                np.where(dry, [[.42, .30, .11]], [[.17, .26, .06]]) * rng.uniform(.8, 1.2, (len(x), 1)))
        ng = len(x)
    return nt, ng


# ------------------------------------------------------------------ cameras: eye, target, lens, sun (bearing it shines from, height), cleared metres
def road_eye(name, frac, up, ahead, look_up=1.0, side=-1.6):
    p = ROADS[name]["p"]
    i = int(frac * (len(p) - 1))
    j = max(0, min(len(p) - 1, i + ahead))
    n = frame(p)[i] * side * (1 if ahead > 0 else -1)
    return (p[i, 0] + n[0], p[i, 1] + n[1], p[i, 2] + up), (p[j, 0], p[j, 1], p[j, 2] + look_up)


g = lambda x, y, up: (x, y, float(at(x, y)) + up)
CAMS = {
    "hairpins": (g(3060, 6260, 90), g(3480, 6010, 0), 26, (200, 26), 0),
    "canopy": (g(2080, 7230, 150), g(2700, 6750, 0), 28, (60, 14), 0),
    "ghat_road": (*road_eye("Kolli Hills Ghat Road", .62, 1.7, -22), 26, (110, 20), 0),
    "viewpoint": (g(1745, 7360, 3.0), (7000, 8600, -300), 26, (190, 20), 260),
    "world": ((12600, -2600, 3300), (5000, 6300, 100), 30, (200, 32), 0),
    "pamban": ((9720, 2560, 24), (10500, 2660, 2), 26, (215, 18), 0),
    "tea": (*road_eye("Hill crest road", .97, 2.2, -30), 26, (240, 22), 0),
    "paddy_above": (g(760, 4660, 62), g(430, 4890, 0), 26, (235, 24), 0),
    "paddy_road": (g(672, 4905, 3.2), g(420, 4850, -2), 24, (330, 22), 60),
    "paddy_field": (g(330, 4720, 2.0), g(480, 4900, 3), 24, (290, 14), 0),
    "hamlet": (g(671, 5165, 1.8), g(681, 5186, 1.7), 24, (205, 34), 0),
    "yard": (g(676, 5204, 1.8), g(694, 5213, 1.6), 22, (195, 32), 0),
    "hamlet_above": (g(610, 5090, 34), g(672, 5225, 0), 28, (225, 28), 0),
    "farm_path": (g(598, 5092, 2.2), g(672, 5190, 3), 26, (240, 24), 0),
    "stream": (g(394, 4462, 1.6), g(352, 4506, -.5), 24, (200, 40), 30),
    "forest_trail": (*road_eye("Northern ridge trail", .30, 2.0, 12, 1.2, 0.3), 24, (230, 34), 0),
    "dunes": (*road_eye("Dune trail", .42, 2.6, 18, 1.5), 24, (250, 18), 0),
}
out = os.path.join(HERE, "..", "renders")
os.makedirs(out, exist_ok=True)
fixed = set(bpy.data.objects)
for name in WANT or CAMS:
    t0 = time.time()
    for o in [o for o in bpy.data.objects if o not in fixed]:
        bpy.data.objects.remove(o)
    eye, tgt, lens, (sb, se), opened = CAMS[name]
    cd = bpy.data.cameras.new(name)
    cd.lens, cd.clip_start, cd.clip_end = lens, 0.1, 400000
    cam = bpy.data.objects.new(name, cd)
    cam.location = eye
    cam.rotation_euler = (Vector(tgt) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(cam)
    sc.camera = cam
    sky.sun_elevation, sky.sun_rotation = math.radians(se), math.radians(sb)
    d = Vector((math.sin(math.radians(sb)) * math.cos(math.radians(se)), math.cos(math.radians(sb)) * math.cos(math.radians(se)), math.sin(math.radians(se))))
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    low = max(0, min(1, (28 - se) / 20))
    sun.data.energy, sun.data.color = 7.0 - 1.0 * low, (1, .93 - .18 * low, .82 - .34 * low)
    bg.inputs[1].default_value = 0.10
    em.inputs[0].default_value = (.60 + .2 * low, .66 - .04 * low, .74 - .2 * low, 1)
    mul.inputs[1].default_value = -1 / (60000 if name == "world" else 22000)
    em.inputs[1].default_value = 0.5
    R = 900
    cx, cy = np.clip([(eye[0] + tgt[0]) / 2 if opened == 0 else eye[0], (eye[1] + tgt[1]) / 2 if opened == 0 else eye[1]], R, SIZE - R)
    q = 24
    box = [float(round(v / q) * q) for v in (cx - R, cx + R, cy - R, cy + R)]
    grid("far", 0, SIZE, 0, SIZE, 6, box)
    grid("near", *box, 1)
    n = plants(eye, tgt, lens, opened)
    sc.render.filepath = os.path.normpath(os.path.join(out, f"{TAG}_{name}.png"))
    bpy.ops.render.render(write_still=True)
    print("DONE", name, "trees %d grass %d" % n, "%.0fs" % (time.time() - t0), flush=True)
