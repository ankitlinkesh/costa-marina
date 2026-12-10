"""Project A - Napier-Marina slice, element 4: designed set-dressing models (all procedural, no scanned or game assets).

Water hyacinth plants and litter mats, floating debris, wrack-line items, a kattumaram (log catamaran) and a fibre (FRP)
fishing boat with an outboard.  Each builder returns a mesh with material slots; materials are made in 04_beach_sea_build.py
and passed in as a dict.  Local frames: x = length / forward, y = left, z up, origin on the ground or water line.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


def _finish(bm, name, mats):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    return me


def _tube(bm, pts, radii, sides, mat_idx, cap=True, flat=1.0):
    """tube along pts (list of Vector) with radii; flat < 1 squashes the section along the local 'up' axis"""
    rings = []
    n = len(pts)
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        up = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        a = t.cross(up).normalized()
        b = a.cross(t).normalized()
        ring = []
        for k in range(sides):
            ang = 2 * math.pi * k / sides
            ring.append(bm.verts.new(p + radii[i] * (math.cos(ang) * a + flat * math.sin(ang) * b)))
        rings.append(ring)
    for i in range(n - 1):
        for k in range(sides):
            f = bm.faces.new((rings[i][k], rings[i][(k + 1) % sides], rings[i + 1][(k + 1) % sides], rings[i + 1][k]))
            f.material_index = mat_idx
    if cap:
        for ring in (rings[0], rings[-1]):
            if len(set(ring)) > 2:
                try:
                    f = bm.faces.new(ring if ring is rings[-1] else list(reversed(ring)))
                    f.material_index = mat_idx
                except ValueError:
                    pass
    return rings


def _disc(bm, centre, xaxis, yaxis, rx, ry, nr, nt, mat_idx, cup=0.0, wobble=None, rng=None):
    """filled ellipse (leaf blade / patch): nr rings, nt segments; cup lifts the rim along x cross y"""
    nrm = xaxis.cross(yaxis).normalized()
    c = bm.verts.new(centre)
    prev = None
    rings = []
    for i in range(1, nr + 1):
        f = i / nr
        ring = []
        for k in range(nt):
            ang = 2 * math.pi * k / nt
            w = 1.0 + (wobble[k] if wobble is not None else 0.0) * f
            p = centre + xaxis * (rx * f * w * math.cos(ang)) + yaxis * (ry * f * w * math.sin(ang)) + nrm * (cup * f * f)
            ring.append(bm.verts.new(p))
        rings.append(ring)
    for k in range(nt):
        fc = bm.faces.new((c, rings[0][k], rings[0][(k + 1) % nt]))
        fc.material_index = mat_idx
    for i in range(nr - 1):
        for k in range(nt):
            fc = bm.faces.new((rings[i][k], rings[i + 1][k], rings[i + 1][(k + 1) % nt], rings[i][(k + 1) % nt]))
            fc.material_index = mat_idx
    return rings


# ============================================================ water hyacinth
def hyacinth(name, variant, mats, seed):
    """variant 0 young, 1 mature, 2 mature + flower spike, 3 decaying, 4 floating litter / dead-leaf patch.
    mats = [leaf, petiole bulb, dead leaf, flower, litter]"""
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    if variant == 4:
        wob = list(rng.uniform(-0.35, 0.35, 14))
        _disc(bm, Vector((0, 0, -0.004)), Vector((1, 0, 0)), Vector((0, 1, 0)), 0.26, 0.18, 3, 14, 4, cup=0.01, wobble=wob)
        for v in bm.verts:
            v.co.z += rng.uniform(-0.006, 0.008)
        for _ in range(9):  # a few dead leaves lying on it
            a = rng.uniform(0, 2 * math.pi)
            r = rng.uniform(0, 0.25)
            ce = Vector((r * math.cos(a), r * math.sin(a), 0.012))
            xa = Vector((math.cos(a * 3), math.sin(a * 3), 0.0))
            _disc(bm, ce, xa, Vector((0, 0, 1)).cross(xa), 0.06, 0.045, 2, 8, 2, cup=0.008)
        return _finish(bm, name, mats)
    size = {0: 0.7, 1: 1.0, 2: 1.05, 3: 0.9}[variant]
    nleaf = int(rng.integers(8, 13)) if variant else int(rng.integers(5, 8))
    for i in range(nleaf):
        az = 2 * math.pi * i / nleaf + rng.normal(0, 0.25)
        tilt = math.radians(rng.uniform(12, 45))           # petiole lean from vertical (mats crowd the plants upright)
        L = size * rng.uniform(0.10, 0.20)
        dirv = Vector((math.cos(az) * math.sin(tilt), math.sin(az) * math.sin(tilt), math.cos(tilt)))
        pts, rad = [], []
        for k in range(7):
            t = k / 6
            p = dirv * (L * t) + Vector((0, 0, 0.01))
            p += Vector((math.cos(az), math.sin(az), 0)) * (0.025 * t * t * size)
            pts.append(p)
            rad.append(size * (0.008 + 0.022 * math.sin(math.pi * min(t * 1.3, 1.0)) ** 0.7) * (1 - 0.55 * t * t))
        dead = variant == 3 and rng.random() < 0.55 or rng.random() < 0.04
        _tube(bm, pts, rad, 6, 2 if dead else 1)
        tip = pts[-1]
        # blade: broad, kidney-round, tilted to face out and up, slightly cupped
        bx = (dirv + Vector((0, 0, 0.9))).normalized()       # blades held steeply, facing out
        by = Vector((0, 0, 1)).cross(bx).normalized()
        rb = size * rng.uniform(0.055, 0.105)
        nseg = 22
        wob = list(np.convolve(rng.uniform(-0.12, 0.08, nseg + 4), np.ones(3) / 3, "same")[2:-2])   # wavy margin
        wob[0] = wob[-1] = -0.28  # notch at the base
        cup = -rb * (0.55 if dead else rng.uniform(0.15, 0.4))       # dead leaves curl
        rings = _disc(bm, tip + bx * rb * 0.9, bx, by, rb, rb * 1.08, 5, nseg, 2 if dead else 0, cup=cup, wobble=wob)
        # blade bends back along its midrib and droops at the tip
        nrm_b = bx.cross(by).normalized()
        for ring in rings:
            for v in ring:
                d_ = v.co - (tip + bx * rb * 0.9)
                along = d_.dot(bx) / rb
                v.co += nrm_b * (-0.18 * rb * along * along) + Vector((0, 0, -0.12 * rb * max(0.0, along) ** 2))
    if variant == 2:
        stalk = [Vector((0, 0, 0.0)) + Vector((0.004 * k, 0.002 * k, 0.045 * k)) for k in range(8)]
        _tube(bm, stalk, [0.005] * 8, 5, 1)
        for k in range(8):
            ce = stalk[-1] + Vector((rng.normal(0, 0.012), rng.normal(0, 0.012), -0.012 * k + 0.02))
            xa = Vector((rng.normal(), rng.normal(), 0.3)).normalized()
            ya = xa.cross(Vector((0, 0, 1))).normalized()
            _disc(bm, ce, xa, ya, 0.022, 0.018, 2, 6, 3, cup=0.006)
    # a dark root-mass / dead base at the waterline
    wob = list(rng.uniform(-0.3, 0.2, 10))
    _disc(bm, Vector((0, 0, 0.004)), Vector((1, 0, 0)), Vector((0, 1, 0)), 0.09 * size, 0.08 * size, 2, 10, 4, cup=0.01,
          wobble=wob)
    return _finish(bm, name, mats)


# ============================================================ floating debris and wrack items
def bottle(name, mats, seed):
    """PET bottle lying on its side, x along the bottle; mats = [plastic, cap, label]"""
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    L = rng.uniform(0.2, 0.3)
    R = 0.034 if L < 0.25 else 0.045
    prof = [(0.0, 0.6), (0.01, 0.95), (0.03, 1.0), (0.62, 1.0), (0.72, 0.85), (0.82, 0.45), (0.88, 0.36), (0.9, 0.36)]
    pts = [Vector((L * t, 0, 0)) for t, _ in prof]
    rad = [R * r for _, r in prof]
    rings = _tube(bm, pts, rad, 12, 0, cap=True)
    # crush: dent one side
    for ring in rings[2:4]:
        for v in ring[2:5]:
            v.co.y *= 0.75
    capp = [Vector((L * 0.9, 0, 0)), Vector((L * 0.9 + 0.018, 0, 0))]
    _tube(bm, capp, [R * 0.42, R * 0.42], 10, 1)
    lab = [Vector((L * 0.25, 0, 0)), Vector((L * 0.55, 0, 0))]
    _tube(bm, lab, [R * 1.01, R * 1.01], 12, 2, cap=False)
    return _finish(bm, name, mats)


def foam_piece(name, mats, seed):
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    sx, sy, sz = rng.uniform(0.1, 0.32), rng.uniform(0.08, 0.22), rng.uniform(0.02, 0.05)
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
        v.co.x += rng.uniform(-0.02, 0.02)
        v.co.y += rng.uniform(-0.02, 0.02)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.008, segments=1, affect="EDGES")
    for f in bm.faces:
        f.material_index = 0
    return _finish(bm, name, mats)


def bag(name, mats, seed):
    """crumpled plastic bag / film floating flat"""
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    n = 7
    s = rng.uniform(0.18, 0.35)
    vs = [[bm.verts.new((s * (i / (n - 1) - 0.5) + rng.normal(0, 0.01), s * 0.8 * (j / (n - 1) - 0.5) + rng.normal(0, 0.01),
                         abs(rng.normal(0, 0.012)))) for i in range(n)] for j in range(n)]
    for j in range(n - 1):
        for i in range(n - 1):
            bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
    return _finish(bm, name, mats)


def husk(name, mats, seed):
    """coconut husk segment (fibrous wedge torn from the nut, ~25 x 12 x 8 cm), ragged edges; mats = [husk]"""
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=9, radius=0.1)
    for v in bm.verts:
        v.co.x *= 1.35
        v.co.y *= 0.65
        v.co.z = max(v.co.z * 0.55, -0.01)
        v.co.z += 0.02 * math.sin(v.co.x * 25.0)            # bent, curved husk
        v.co += Vector(rng.normal(0, 0.009, 3))
    return _finish(bm, name, mats)


def stick(name, mats, seed, length=None, radius=None, branch=True):
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    L = length or rng.uniform(0.3, 1.0)
    r0 = radius or rng.uniform(0.008, 0.02)
    pts, rad = [], []
    hd = Vector((1, 0, 0))
    p = Vector((0, 0, r0 * 0.6))
    for k in range(9):
        pts.append(p.copy())
        rad.append(r0 * (1 - 0.5 * k / 8))
        hd = (hd + Vector((0, rng.normal(0, 0.12), rng.normal(0, 0.03)))).normalized()
        p += hd * (L / 8)
    _tube(bm, pts, rad, 7, 0)
    if branch and L > 0.5:
        b0 = pts[4]
        bd = Vector((0.6, rng.choice([-0.8, 0.8]), 0.05)).normalized()
        bpts = [b0 + bd * (L * 0.35 * k / 4) for k in range(5)]
        _tube(bm, bpts, [r0 * 0.5 * (1 - 0.15 * k) for k in range(5)], 6, 0)
    return _finish(bm, name, mats)


def seaweed(name, mats, seed):
    """matted clump of stranded seaweed (Sargassum-like: thin branching stipes with small leaflets), lying flat and
    partly sanded over; ~0.3-0.6 m across; mats = [weed]"""
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    R = rng.uniform(0.12, 0.28)
    for s_ in range(int(rng.integers(45, 80))):
        a = rng.uniform(0, 2 * math.pi)
        hd = Vector((math.cos(a), math.sin(a), 0))
        r0 = R * math.sqrt(rng.random())
        p = Vector((r0 * math.cos(a + 1.3), r0 * math.sin(a + 1.3), 0.0))
        pts, rad = [], []
        L = rng.uniform(0.06, 0.22)
        n = 7
        for k in range(n):
            q = p.copy()
            q.z = 0.002 + abs(rng.normal(0, 0.004)) * (1.0 if k % 2 else 0.4)
            pts.append(q)
            rad.append(rng.uniform(0.0012, 0.0026) * (1 - 0.4 * k / n))
            hd = (hd + Vector((rng.normal(0, 0.7), rng.normal(0, 0.7), 0))).normalized()
            p += hd * (L / (n - 1))
        _tube(bm, pts, rad, 3, 0, cap=False)
        # leaflets / air bladders along the stipe
        for k in range(1, n, 2):
            if rng.random() < 0.7:
                xa = Vector((rng.normal(), rng.normal(), 0.15)).normalized()
                ya = Vector((0, 0, 1)).cross(xa).normalized()
                lr = rng.uniform(0.004, 0.010)
                wob = list(rng.uniform(-0.15, 0.1, 9))        # narrow, toothed Sargassum leaflets
                _disc(bm, pts[k] + Vector((0, 0, 0.001)) + xa * lr * 2.2, xa, ya, lr * 2.8, lr * 0.65, 2, 9, 0,
                      cup=lr * 0.3, wobble=wob)
    return _finish(bm, name, mats)


def litter_small(name, mats, seed):
    """small beach litter: bottle cap, crushed cup or wrapper; mats = [plastic colours]"""
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    k = seed % 3
    if k == 0:
        _tube(bm, [Vector((0, 0, 0)), Vector((0, 0, 0.012))], [0.015, 0.015], 10, 0)
    elif k == 1:
        rings = _tube(bm, [Vector((0, 0, 0.03)), Vector((0.09, 0, 0.03))], [0.032, 0.024], 10, 0)
        for v in rings[0] + rings[1]:
            v.co.z = 0.03 + (v.co.z - 0.03) * 0.45
    else:
        vs = [bm.verts.new(v) for v in ((-0.05, -0.03, 0.003), (0.05, -0.03, 0.006), (0.05, 0.03, 0.002), (-0.05, 0.03, 0.007))]
        bm.faces.new(vs)
    return _finish(bm, name, mats)


# ============================================================ kattumaram (log catamaran)
def kattumaram(name, mats, seed):
    """five lashed logs (centre longest), bow curving up, coir lashings, two cross bars; on the sand, x forward.
    mats = [wood, rope]"""
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    L0 = 6.6
    offs = [(-0.56, 0.86, 0.13), (-0.29, 0.95, 0.15), (0.0, 1.0, 0.16), (0.29, 0.95, 0.15), (0.56, 0.86, 0.13)]
    for yo, lf, r in offs:
        L = L0 * lf
        pts, rad = [], []
        for k in range(13):
            t = k / 12
            x = -L * 0.45 + L * t
            rise = 0.55 * max(0.0, (t - 0.72) / 0.28) ** 2 * (1.0 if abs(yo) < 0.4 else 0.75)
            yy = yo * (1 - 0.35 * max(0.0, (t - 0.7) / 0.3))   # logs converge at the bow
            pts.append(Vector((x, yy * 0.95, r + rise)))
            rr = r * (0.9 + 0.1 * math.sin(math.pi * t)) * (1 - 0.45 * max(0.0, (t - 0.8) / 0.2))
            rad.append(rr * rng.uniform(0.97, 1.03))
        rings = _tube(bm, pts, rad, 9, 0, flat=0.82)
        for ring in rings:
            for v in ring:
                v.co += Vector(rng.normal(0, 0.004, 3))
    # lashings (coir rope bands) at 4 stations and two cross bars on top
    for xs_ in (-2.4, -0.9, 0.8, 2.3):
        pts = [Vector((xs_ - 0.035, 0, 0.16)), Vector((xs_ + 0.035, 0, 0.16))]
        _tube(bm, pts, [0.80, 0.80], 16, 1, cap=False, flat=0.25)
    for xs_ in (-1.6, 1.5):
        pts = [Vector((xs_, -0.8, 0.31)), Vector((xs_, 0.8, 0.31))]
        _tube(bm, pts, [0.045, 0.045], 7, 0)
    return _finish(bm, name, mats)


def _cube(bm, matrix, mat_idx):
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=matrix)
    for f in {f for v in res["verts"] for f in v.link_faces}:
        f.material_index = mat_idx


def frp_boat(name, mats, seed, L=8.2, B=1.65, D=0.85):
    """double-ended fibre-glass fishing boat (Chennai 'fibre vallam'): open hull with thwarts, sheer stripe, outboard
    tilted up on a stern bracket.  x forward, keel on z = 0 at midships.  mats = [hull paint, stripe, inside, bottom,
    wood, outboard]"""
    rng = np.random.default_rng(seed)
    bm = bmesh.new()
    ns, nk = 33, 11  # stations, points per half-section (keel -> sheer)
    secs = []
    for i in range(ns):
        t = i / (ns - 1)                     # 0 stern -> 1 bow
        x = -L / 2 + L * t
        u = 2 * t - 1
        half = B / 2 * (1 - abs(u) ** 2.2) ** 0.55
        sheer = D + 0.95 * max(0.0, u) ** 3.0 + 0.35 * max(0.0, -u) ** 3.0
        rocker = 0.16 * abs(u) ** 2.2
        ring = []
        for k in range(-nk + 1, nk):
            s = k / (nk - 1)                 # -1 port sheer .. 0 keel .. 1 starboard sheer
            a = abs(s)
            yy = math.copysign(half * math.sin(a * math.pi / 2) ** 0.75, s)
            zz = rocker + (sheer - rocker) * (1 - math.cos(a * math.pi / 2)) ** 0.9
            hz = (zz - rocker) / max(sheer - rocker, 1e-6)
            xr = x + 0.85 * max(0.0, u) ** 5 * hz ** 1.5 - 0.3 * max(0.0, -u) ** 5 * hz ** 1.5   # raked stem / stern
            ring.append(bm.verts.new((xr, yy, zz)))
        secs.append(ring)
    m = len(secs[0])
    for i in range(ns - 1):
        for k in range(m - 1):
            f = bm.faces.new((secs[i][k], secs[i + 1][k], secs[i + 1][k + 1], secs[i][k + 1]))
            zc = sum(v.co.z for v in f.verts) / 4
            sheer_here = max(v.co.z for v in secs[i])
            keel_here = min(v.co.z for v in secs[i])
            below = sheer_here - zc
            f.material_index = 3 if zc - keel_here < 0.30 else (1 if 0.09 < below < 0.22 else 0)
    # inside skin (offset inward) so the open hull reads with thickness
    inner = []
    for i in range(1, ns - 1):
        ring = []
        for v in secs[i]:
            c = Vector((v.co.x, 0, max(0.12, v.co.z * 0.3)))
            ring.append(bm.verts.new(v.co + (c - v.co).normalized() * 0.035))
        inner.append(ring)
    for i in range(len(inner) - 1):
        for k in range(m - 1):
            f = bm.faces.new((inner[i][k + 1], inner[i + 1][k + 1], inner[i + 1][k], inner[i][k]))
            f.material_index = 2
    # gunwale caps between outer and inner sheer
    for i in range(len(inner) - 1):
        for side in (0, m - 1):
            a, b = secs[i + 1][side], secs[i + 2][side]
            c, d = inner[i + 1][side], inner[i][side]
            try:
                f = bm.faces.new((a, b, c, d) if side == 0 else (d, c, b, a))
                f.material_index = 4
            except ValueError:
                pass
    # thwarts
    for xt in (-2.2, -0.6, 1.0, 2.4):
        t = (xt + L / 2) / L
        u = 2 * t - 1
        half = B / 2 * (1 - abs(u) ** 2.2) ** 0.55 - 0.06
        zt = D - 0.16
        _cube(bm, Matrix.Translation((xt, 0, zt)) @ Matrix.Diagonal((0.22, 2 * half, 0.04, 1)), 4)
    # old tyre fender capping the stem head (as on the Marina boats, boats_26.jpg)
    bow = max(secs[-1], key=lambda v: v.co.z).co
    ring_pts = [Vector((bow.x - 0.05 + 0.2 * math.cos(2 * math.pi * k / 16), 0.2 * math.sin(2 * math.pi * k / 16), bow.z + 0.06))
                for k in range(17)]
    _tube(bm, ring_pts, [0.075] * 17, 8, 5, cap=False, flat=0.7)
    # outboard (tilted up) on a transom bracket at the stern
    ob_m = Matrix.Translation((-L / 2 + 0.55, 0.0, D + 0.05)) @ Matrix.Rotation(math.radians(-70), 4, "Y")
    _cube(bm, ob_m @ Matrix.Translation((0, 0, 0.25)) @ Matrix.Diagonal((0.38, 0.32, 0.45, 1)), 5)
    _cube(bm, ob_m @ Matrix.Translation((0, 0, -0.35)) @ Matrix.Diagonal((0.12, 0.07, 0.8, 1)), 5)
    return _finish(bm, name, mats)
