"""Tree geometry for Project A, built in Blender (bpy) and written as OBJ for the Unreal importer.

Everything is metres in Blender, Z up; the OBJ is written in centimetres. Material names carry the meaning (parsed by ProjectAVegetation.cpp):
  bark_<hex>        trunk and branches (UV.y runs along the tube)
  leafN_<hex>       canopy cards, N = leaf style (0 spray, 2 long narrow, 3 single large leaf, 4 feathery compound)
  bloomN_<hex>      blossom cards, N = 1 round clusters, 5 drooping racemes
  frond_<hex>       palm frond strips (UV.x in [-1, 1] across, UV.y 0..1 along)
  solid_<hex>       plain colour (fruit, roots)
These are DESIGNED stylised trees (not surveyed); the species list follows common Chennai / East Coast Road vegetation.
"""
import math
import os
import random

V3 = tuple


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    l = math.sqrt(dot(a, a))
    return (a[0] / l, a[1] / l, a[2] / l) if l > 1e-9 else (0.0, 0.0, 1.0)


def lerp(a, b, t):
    return add(mul(a, 1 - t), mul(b, t))


def rot_about(v, axis, ang):
    """Rodrigues rotation of v about a unit axis."""
    c, s = math.cos(ang), math.sin(ang)
    return add(add(mul(v, c), mul(cross(axis, v), s)), mul(axis, dot(axis, v) * (1 - c)))


class Mesh:
    """Triangle lists per material: positions, normals, uvs."""

    def __init__(self):
        self.groups = {}

    def tri_list(self, mat):
        return self.groups.setdefault(mat, [])

    def tri(self, mat, p, n, uv):
        self.tri_list(mat).append((p, n, uv))

    def quad(self, mat, p, n, uv):
        """p, n, uv: 4 corners in order; two triangles."""
        self.tri(mat, (p[0], p[1], p[2]), (n[0], n[1], n[2]), (uv[0], uv[1], uv[2]))
        self.tri(mat, (p[0], p[2], p[3]), (n[0], n[2], n[3]), (uv[0], uv[2], uv[3]))

    def count(self):
        return sum(len(v) for v in self.groups.values())

    def bounds(self):
        mn = [1e9] * 3
        mx = [-1e9] * 3
        for g in self.groups.values():
            for p, _, _ in g:
                for t in p:
                    for k in range(3):
                        mn[k] = min(mn[k], t[k])
                        mx[k] = max(mx[k], t[k])
        return mn, mx


def tube(mesh, mat, pts, radii, sides=7, uv_scale=1.0):
    """Tapered tube along a polyline; smooth radial normals; UV.x around, UV.y along (0..1)."""
    n = len(pts)
    if n < 2:
        return
    tans = []
    for i in range(n):
        a = pts[max(i - 1, 0)]
        b = pts[min(i + 1, n - 1)]
        tans.append(norm(sub(b, a)))
    rings, norms = [], []
    ref = (0.0, 0.0, 1.0)
    frame = None
    for i in range(n):
        t = tans[i]
        if frame is None:
            r0 = ref if abs(t[2]) < 0.9 else (1.0, 0.0, 0.0)
            a = norm(cross(r0, t))
        else:
            a = norm(sub(frame, mul(t, dot(frame, t))))      # parallel transport keeps the rings from twisting
        frame = a
        b = cross(t, a)
        ring, nr = [], []
        for s in range(sides + 1):
            ang = 2 * math.pi * s / sides
            d = add(mul(a, math.cos(ang)), mul(b, math.sin(ang)))
            ring.append(add(pts[i], mul(d, radii[i])))
            nr.append(d)
        rings.append(ring)
        norms.append(nr)
    total = sum(math.dist(pts[i], pts[i + 1]) for i in range(n - 1)) or 1.0
    acc = [0.0]
    for i in range(1, n):
        acc.append(acc[-1] + math.dist(pts[i - 1], pts[i]))
    for i in range(n - 1):
        v0, v1 = acc[i] / total * uv_scale, acc[i + 1] / total * uv_scale
        for s in range(sides):
            u0, u1 = s / sides, (s + 1) / sides
            mesh.quad(mat, (rings[i][s], rings[i][s + 1], rings[i + 1][s + 1], rings[i + 1][s]),
                      (norms[i][s], norms[i][s + 1], norms[i + 1][s + 1], norms[i + 1][s]),
                      ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))


def card(mesh, mat, centre, vdir, normal_hint, w, h, shape_normal):
    """Square-ish leaf card: v axis = vdir (leaf direction), facing normal_hint; smooth shape normal on all corners."""
    v = norm(vdir)
    nh = sub(normal_hint, mul(v, dot(normal_hint, v)))
    nh = norm(nh)
    u = cross(v, nh)
    c = centre
    p = (add(add(c, mul(u, -w / 2)), mul(v, 0)), add(add(c, mul(u, w / 2)), mul(v, 0)),
         add(add(c, mul(u, w / 2)), mul(v, h)), add(add(c, mul(u, -w / 2)), mul(v, h)))
    mesh.quad(mat, p, (shape_normal,) * 4, ((0, 0), (1, 0), (1, 1), (0, 1)))


def frond(mesh, mat, base, dirh, length, elev_deg, droop_deg, width, fold_deg=28.0, seg=9):
    """Palm frond: V-folded strip that arches out and droops (same construction as the in-engine procedural palm)."""
    side = norm(cross((0.0, 0.0, 1.0), dirh))
    fold = math.radians(fold_deg)
    spine, ups = [], []
    cur = base
    for i in range(seg + 1):
        t = i / seg
        a = math.radians(elev_deg - droop_deg * t * t)
        tan = norm(add(mul(dirh, math.cos(a)), mul((0.0, 0.0, 1.0), math.sin(a))))
        spine.append(cur)
        ups.append(norm(cross(tan, side)))
        cur = add(cur, mul(tan, length / seg))

    def wid(t):
        return width * (max(math.sin(math.pi * min(0.12 + t * 0.88, 0.98)), 0.0) ** 0.6) * (0.2 if t < 0.06 else 1.0)
    for i in range(seg):
        t0, t1 = i / seg, (i + 1) / seg
        for s in (-1.0, 1.0):
            o0 = mul(add(mul(side, s * math.cos(fold)), mul(ups[i], math.sin(fold))), wid(t0))
            o1 = mul(add(mul(side, s * math.cos(fold)), mul(ups[i + 1], math.sin(fold))), wid(t1))
            n0 = norm(sub(mul(ups[i], math.cos(fold)), mul(side, s * math.sin(fold))))
            n1 = norm(sub(mul(ups[i + 1], math.cos(fold)), mul(side, s * math.sin(fold))))
            mesh.quad(mat, (spine[i], add(spine[i], o0), add(spine[i + 1], o1), spine[i + 1]), (n0, n0, n1, n1),
                      ((0.0, t0), (s, t0), (s, t1), (0.0, t1)))


def write_obj(mesh, path, scale=100.0):
    """Wavefront OBJ in centimetres, with per-vertex normals and UVs, one group per material."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = ["# Project A designed tree (see Tools/blender_scripts/trees)"]
    vi = ti = ni = 0
    out_f = []
    for mat, tris in mesh.groups.items():
        out_f.append("usemtl " + mat)
        for p, n, uv in tris:
            idx = []
            for k in range(3):
                lines.append("v %.3f %.3f %.3f" % (p[k][0] * scale, p[k][1] * scale, p[k][2] * scale))
                lines.append("vt %.5f %.5f" % (uv[k][0], uv[k][1]))
                lines.append("vn %.4f %.4f %.4f" % n[k])
                vi += 1
                idx.append(vi)
            out_f.append("f %d/%d/%d %d/%d/%d %d/%d/%d" % (idx[0], idx[0], idx[0], idx[1], idx[1], idx[1], idx[2], idx[2], idx[2]))
    with open(path, "w", encoding="ascii") as f:
        f.write("\n".join(lines + out_f) + "\n")


def jitter_hex(hexs, rng, k=0.1):
    r, g, b = (int(hexs[i:i + 2], 16) for i in (0, 2, 4))
    f = 1.0 + rng.uniform(-k, k)
    return "%02x%02x%02x" % tuple(max(0, min(255, int(c * f * (1 + rng.uniform(-0.03, 0.03))))) for c in (r, g, b))
