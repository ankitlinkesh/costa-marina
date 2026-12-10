"""Polygon builder for the compound-wall kit (Blender headless).

Polygons are added in a local frame; UVs are computed from that local frame (so a gate leaf keeps its UVs when it is swung
open), then the current transform is applied. Slots are named; each slot maps to one texture family:
  Paint, Trim -> plaster (3.84 x 2.56 m)   Brick -> brick (3.84 x 2.56)   Block -> block (4.0 x 2.56)
  Metal -> painted steel (1.0 x 2.0)       Palette -> 8x8 flat-colour cells  Kolam -> planar 1.8 x 1.8 decal
Masonry UVs are metric box projections: U = distance along the face / tile width, V = height above ground / tile height,
so dirt bands and streaks in the textures line up with the real ground line on every piece.
"""
import math
from contextlib import contextmanager

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

import cw_textures as T

SLOT_TEX = {
    "Paint": (T.PLASTER_W, T.PLASTER_H),
    "Trim": (T.PLASTER_W, T.PLASTER_H),
    "Brick": (T.BRICK_W, T.BRICK_H),
    "Block": (T.BLOCK_W, T.BLOCK_H),
    "Metal": (T.METAL_W, T.METAL_H),
}
MASONRY = {"Paint", "Trim", "Brick", "Block"}


class Geo:
    def __init__(self, uoff=0.0, wobble=None):
        self.polys = []          # (world pts, uvs, slot)
        self.M = Matrix.Identity(4)
        self.uoff = uoff
        self.wobble = wobble     # None or (length L, amplitude, phase seed) for gently uneven masonry

    @contextmanager
    def xform(self, m):
        old = self.M
        self.M = old @ m
        try:
            yield
        finally:
            self.M = old

    # ---------------------------------------------------------------- core
    def poly(self, pts, slot, pal=None):
        pts = [Vector(p) for p in pts]
        n = Vector((0.0, 0.0, 0.0))
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            n.x += (a.y - b.y) * (a.z + b.z)
            n.y += (a.z - b.z) * (a.x + b.x)
            n.z += (a.x - b.x) * (a.y + b.y)
        if n.length < 1e-12:
            return
        n.normalize()
        uvs = []
        if slot == "Palette":
            uv = T.palette_uv(pal or "concrete")
            uvs = [uv] * len(pts)
        elif slot == "Kolam":
            uvs = [(p.x / T.KOLAM_S + 0.5, p.y / T.KOLAM_S + 0.5) for p in pts]
        else:
            W, H = SLOT_TEX[slot]
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for p in pts:
                if az > 0.75:
                    u, v = p.x + self.uoff, p.z + p.y
                elif ax >= ay:
                    u = (p.y if n.x > 0 else -p.y) + self.uoff + 0.9
                    v = p.z
                else:
                    u = (p.x if n.y < 0 else -p.x + W * 0.5) + self.uoff
                    v = p.z
                uvs.append((u / W, v / H))
        M = self.M
        wp = [M @ p for p in pts]
        if M.determinant() < 0:
            wp.reverse()
            uvs = list(reversed(uvs))
        self.polys.append((wp, uvs, slot))

    def quad_strip(self, a, b, c, d, slot, nu=1, nv=1, pal=None):
        """Quad a-b-c-d (counter-clockwise from outside) split into nu x nv sub-quads (for wobble)."""
        a, b, c, d = map(Vector, (a, b, c, d))
        for i in range(nu):
            for j in range(nv):
                u0, u1, v0, v1 = i / nu, (i + 1) / nu, j / nv, (j + 1) / nv

                def P(u, v):
                    return a.lerp(b, u).lerp(d.lerp(c, u), v)
                self.poly([P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)], slot, pal)

    def cap(self, pts, slot, pal=None):
        """Possibly concave planar polygon -> triangles (counter-clockwise from outside)."""
        pts = [Vector(p) for p in pts]
        if len(pts) <= 4 and self._convex(pts):
            self.poly(pts, slot, pal)
            return
        for tri in tessellate_polygon([pts]):
            tp = [pts[i] for i in tri]
            n = (tp[1] - tp[0]).cross(tp[2] - tp[0])
            ref = self._newell(pts)
            if n.dot(ref) < 0:
                tp.reverse()
            self.poly(tp, slot, pal)

    @staticmethod
    def _newell(pts):
        n = Vector((0.0, 0.0, 0.0))
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            n.x += (a.y - b.y) * (a.z + b.z)
            n.y += (a.z - b.z) * (a.x + b.x)
            n.z += (a.x - b.x) * (a.y + b.y)
        return n

    def _convex(self, pts):
        n = self._newell(pts)
        for i in range(len(pts)):
            a, b, c = pts[i], pts[(i + 1) % len(pts)], pts[(i + 2) % len(pts)]
            if (b - a).cross(c - b).dot(n) < -1e-9:
                return False
        return True

    # ---------------------------------------------------------------- primitives
    def extrude(self, prof, x0, x1, slot, seg=0.0, maxlen=0.0, caps=(True, True), pal=None):
        """Extrude a closed (y, z) profile along +X. prof is counter-clockwise with +y right / +z up.
        seg: target segment length along X (0 = one segment); maxlen: split long profile edges (for wobble)."""
        area = sum(prof[i][0] * prof[(i + 1) % len(prof)][1] - prof[(i + 1) % len(prof)][0] * prof[i][1] for i in range(len(prof)))
        if area < 0:
            prof = list(reversed(prof))
        nu = max(1, int(round((x1 - x0) / seg))) if seg > 0 else 1
        for i in range(len(prof)):
            (ya, za), (yb, zb) = prof[i], prof[(i + 1) % len(prof)]
            nv = max(1, int(math.ceil(math.hypot(yb - ya, zb - za) / maxlen))) if maxlen > 0 else 1
            # outward for CCW profile: (x0,a),(x0,b),(x1,b),(x1,a) -> written as strip a0,a1,b1,b0 reversed
            self._strip(x0, x1, (ya, za), (yb, zb), nu, nv, slot, pal)
        if caps[0]:
            self.cap([(x0, y, z) for y, z in prof], slot, pal)
        if caps[1]:
            self.cap([(x1, y, z) for y, z in reversed(prof)], slot, pal)

    def _strip(self, x0, x1, a, b, nu, nv, slot, pal):
        for i in range(nu):
            xa, xb = x0 + (x1 - x0) * i / nu, x0 + (x1 - x0) * (i + 1) / nu
            for j in range(nv):
                t0, t1 = j / nv, (j + 1) / nv
                pa = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
                pb = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
                self.poly([(xa, pa[0], pa[1]), (xa, pb[0], pb[1]), (xb, pb[0], pb[1]), (xb, pa[0], pa[1])], slot, pal)

    def box(self, x0, x1, y0, y1, z0, z1, slot, pal=None, skip=()):
        p = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        faces = {"-z": (0, 3, 2, 1), "+z": (4, 5, 6, 7), "-y": (0, 1, 5, 4), "+y": (2, 3, 7, 6), "-x": (3, 0, 4, 7), "+x": (1, 2, 6, 5)}
        for k, f in faces.items():
            if k not in skip:
                self.poly([p[i] for i in f], slot, pal)

    def cbox(self, cx, cy, cz, sx, sy, sz, slot, pal=None, skip=()):
        self.box(cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2, slot, pal, skip)

    def frustum(self, cx, cy, z0, w0, d0, w1, d1, h, slot, pal=None, bottom=False):
        """Rectangular frustum (half extents w,d); w1 = d1 = 0 gives a pyramid."""
        b = [(cx - w0, cy - d0, z0), (cx + w0, cy - d0, z0), (cx + w0, cy + d0, z0), (cx - w0, cy + d0, z0)]
        if w1 <= 1e-6 and d1 <= 1e-6:
            apex = (cx, cy, z0 + h)
            for i in range(4):
                self.poly([b[i], b[(i + 1) % 4], apex], slot, pal)
        else:
            t = [(cx - w1, cy - d1, z0 + h), (cx + w1, cy - d1, z0 + h), (cx + w1, cy + d1, z0 + h), (cx - w1, cy + d1, z0 + h)]
            for i in range(4):
                j = (i + 1) % 4
                self.poly([b[i], b[j], t[j], t[i]], slot, pal)
            self.poly(t, slot, pal)
        if bottom:
            self.poly(list(reversed(b)), slot, pal)
        return z0 + h

    def tube(self, p0, p1, r, slot, n=4, pal=None, caps=True, roll=0.0):
        """n-sided prism of circumradius r between two points."""
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        if d.length < 1e-9:
            return
        a = d.normalized()
        ref = Vector((0, 0, 1)) if abs(a.z) < 0.9 else Vector((1, 0, 0))
        u = a.cross(ref).normalized()
        v = a.cross(u).normalized()
        ring0, ring1 = [], []
        for k in range(n):
            ang = roll + (k + 0.5) * 2 * math.pi / n
            off = (u * math.cos(ang) + v * math.sin(ang)) * r
            ring0.append(p0 + off)
            ring1.append(p1 + off)
        for k in range(n):
            k2 = (k + 1) % n
            q = [ring0[k], ring0[k2], ring1[k2], ring1[k]]
            nn = (q[1] - q[0]).cross(q[3] - q[0])
            mid = (q[0] + q[2]) / 2
            axis_pt = p0 + a * (mid - p0).dot(a)
            if nn.dot(mid - axis_pt) < 0:
                q.reverse()
            self.poly(q, slot, pal)
        if caps:
            c0, c1 = list(reversed(ring0)), list(ring1)
            if self._newell(c0).dot(-a) < 0:
                c0.reverse()
            if self._newell(c1).dot(a) < 0:
                c1.reverse()
            self.poly(c0, slot, pal)
            self.poly(c1, slot, pal)

    def bar_xz(self, x0, z0, x1, z1, w, d, slot, y=0.0, pal=None):
        """Rectangular bar in the XZ plane between two points: w = width in-plane, d = depth along Y."""
        dx, dz = x1 - x0, z1 - z0
        L = math.hypot(dx, dz)
        if L < 1e-6:
            return
        ang = math.atan2(dz, dx)
        m = Matrix.Translation((x0, y, z0)) @ Matrix.Rotation(-ang, 4, "Y")
        with self.xform(m):
            self.box(0, L, -d / 2, d / 2, -w / 2, w / 2, slot, pal)

    def text(self, body, size, slot, pal=None, extrude=0.001, at=(0, 0, 0)):
        """Text (Blender's bundled font, OFL) as geometry in the XZ plane facing -Y, centred at `at`."""
        cu = bpy.data.curves.new("cw_txt", "FONT")
        cu.body = body
        cu.size = size
        cu.align_x = "CENTER"
        cu.align_y = "CENTER"
        cu.extrude = extrude
        cu.resolution_u = 2
        ob = bpy.data.objects.new("cw_txt", cu)
        bpy.context.scene.collection.objects.link(ob)
        dg = bpy.context.evaluated_depsgraph_get()
        me = ob.evaluated_get(dg).to_mesh()
        conv = Matrix.Translation(at) @ Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
        with self.xform(conv):
            for p in me.polygons:
                self.cap([me.vertices[i].co.copy() for i in p.vertices], slot, pal)
        ob.evaluated_get(dg).to_mesh_clear()
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(cu)

    # ---------------------------------------------------------------- finish
    def tri_count(self):
        return sum(len(p[0]) - 2 for p in self.polys)

    def to_mesh(self, name, slot_order):
        """Weld and build a Blender mesh. Winding here is the normal Blender (outward CCW) winding."""
        verts, faces, uvs, mats = [], [], [], []
        index = {}
        wob = self.wobble
        for pts, puv, slot in self.polys:
            f = []
            for p in pts:
                q = p.copy()
                if wob and slot in MASONRY:
                    q = self._wobble(q)
                key = (round(q.x, 4), round(q.y, 4), round(q.z, 4))
                if key not in index:
                    index[key] = len(verts)
                    verts.append(q)
                f.append(index[key])
            # drop degenerate (welded) corners
            g, gu = [], []
            for i, vi in enumerate(f):
                if not g or g[-1] != vi:
                    g.append(vi)
                    gu.append(puv[i])
            if len(g) > 2 and g[0] == g[-1]:
                g.pop()
                gu.pop()
            if len(set(g)) < 3:
                continue
            faces.append(g)
            uvs.append(gu)
            mats.append(slot_order.index(slot))
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in verts], [], faces)
        uvl = me.uv_layers.new(name="UVMap")
        for poly, fu in zip(me.polygons, uvs):
            for li, uv in zip(poly.loop_indices, fu):
                uvl.data[li].uv = uv
        for poly, mi in zip(me.polygons, mats):
            poly.material_index = mi
        me.validate(clean_customdata=False)
        me.update()
        if hasattr(me, "set_sharp_from_angle"):
            me.set_sharp_from_angle(angle=math.radians(35))
        else:
            for p in me.polygons:
                p.use_smooth = False
        return me

    def _wobble(self, q):
        L, A, ph = self.wobble
        if q.x <= 0.002 or q.x >= L - 0.002:
            return q
        win = min(1.0, q.x / 0.25, (L - q.x) / 0.25)
        win = win * win * (3 - 2 * win)
        s = (math.sin(q.x * 1.9 + ph) * math.sin(q.z * 1.3 + ph * 2.1) + 0.5 * math.sin(q.x * 4.7 + ph * 3.3 + q.z * 2.2)) * A * win
        side = 1.0 if q.y >= 0 else -1.0
        q.y += s * 0.6 + side * 0.4 * abs(s)
        return q


def reversed_copy(me):
    """Copy of the mesh with every face's winding reversed (Project A's Unreal export convention)."""
    m2 = me.copy()
    bm = bmesh.new()
    bm.from_mesh(m2)
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:], flip_multires=False)
    bm.to_mesh(m2)
    bm.free()
    return m2
