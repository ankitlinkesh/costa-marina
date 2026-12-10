"""Polygon builder for the building-parts kit. Extends cw_geom.Geo (compound walls) with this kit's slots and UV rules.

Slots and texture families:
  Paint, Trim, Concrete -> plaster (2.56 m tile, periodic in U and V; metric box-projected UVs)
  Metal   -> painted mild steel (1.0 m tile)      Shutter -> rolling-shutter laths (1.0 m tile, laths run along U)
  Sign    -> sign atlas (explicit UVs into one board cell)
  Props   -> props atlas (explicit UVs into a named region, e.g. "ac_front", "tank")
  Glass   -> props atlas, glossy regions ("glass", "curtain"), its own material so Unreal can make it reflective
  Palette -> 8x8 flat cells for small parts       Light -> palette cell "tube_white", emissive material
Concrete-like slots get a gentle, smooth position-based waviness (a few mm) so long edges are not ruler-straight.
"""
import math

from mathutils import Vector

import bp_textures as T
from cw_geom import Geo

TILE = {"Paint": T.PLASTER_S, "Trim": T.PLASTER_S, "Concrete": T.PLASTER_S, "Metal": T.METAL_S, "Shutter": T.SHUTTER_S}
ATLAS_SLOTS = {"Sign", "Props", "Glass"}
WAVY = {"Paint", "Trim", "Concrete"}
REGIONS = {"Props": T.PROPS_REGIONS, "Glass": T.PROPS_REGIONS}


def sign_regions():
    return {k[0]: T.sign_cell_rect(i) for i, k in enumerate(T.SIGNS)}


class BGeo(Geo):
    def __init__(self, uoff=0.0, wave=0.003, seed=0.0):
        super().__init__(uoff=uoff, wobble=None)
        self.wave = wave
        self.seed = seed

    def _wave(self, p):
        if self.wave <= 0:
            return p
        s = self.seed
        dx = math.sin(p.y * 4.1 + p.z * 2.3 + s) * math.sin(p.x * 1.7 + s * 1.3)
        dy = math.sin(p.x * 3.3 + p.z * 1.9 + s * 2.1) * math.sin(p.y * 2.9 + 0.7)
        dz = math.sin(p.x * 2.7 + p.y * 3.7 + s * 0.7) * math.sin(p.z * 1.1 + 1.3)
        return Vector((p.x + dx * self.wave * 0.5, p.y + dy * self.wave, p.z + dz * self.wave * 0.6))

    def poly(self, pts, slot, pal=None, uvs=None):
        pts = [Vector(p) for p in pts]
        n = self._newell(pts)
        if n.length < 1e-12:
            return
        n.normalize()
        if uvs is not None and slot in ATLAS_SLOTS:
            uvs = [self._atlas_uv(slot, pal, u, v) for u, v in uvs]
        elif slot in ATLAS_SLOTS:
            uvs = [self._atlas_uv(slot, pal, 0.5, 0.5)] * len(pts)
        elif slot in ("Palette", "Light"):
            uvs = [T.palette_uv(pal or ("tube_white" if slot == "Light" else "concrete"))] * len(pts)
        else:
            W = TILE[slot]
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            uvs = []
            for p in pts:
                if az > 0.75:
                    u, v = p.x, p.y
                elif ax >= ay:
                    u, v = (p.y if n.x > 0 else -p.y) + 0.37, p.z
                else:
                    u, v = (p.x if n.y < 0 else -p.x), p.z
                uvs.append(((u + self.uoff) / W, v / W))
        M = self.M
        wp = [M @ p for p in pts]
        if slot in WAVY:
            wp = [self._wave(p) for p in wp]
        if M.determinant() < 0:
            wp.reverse()
            uvs = list(reversed(uvs))
        self.polys.append((wp, uvs, slot))

    def _atlas_uv(self, slot, region, u, v):
        if slot == "Sign":
            x, y, w, h = sign_regions()[region]
        else:
            x, y, w, h = REGIONS[slot][region]
        N = float(T.ATLAS)
        return ((x + 1.0 + u * (w - 2.0)) / N, (y + 1.0 + v * (h - 2.0)) / N)

    # ---------------------------------------------------------------- atlas helpers
    def aquad(self, a, b, c, d, slot, region, uv=((0, 0), (1, 0), (1, 1), (0, 1))):
        """Quad a-b-c-d (CCW seen from the front) textured with an atlas region."""
        self.poly([a, b, c, d], slot, region, uvs=list(uv))

    def apanel(self, x0, x1, z0, z1, y, slot, region, back=False, u0=0.0, u1=1.0, v0=0.0, v1=1.0):
        """Vertical panel in the XZ plane at depth y, facing -Y (and +Y as well if back)."""
        self.aquad((x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1), slot, region, ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
        if back:
            self.aquad((x1, y, z0), (x0, y, z0), (x0, y, z1), (x1, y, z1), slot, region, ((u1, v0), (u0, v0), (u0, v1), (u1, v1)))

    def lathe(self, cx, cy, prof, n, slot, region=None, pal=None, v_range=None, cap_top=True, cap_bottom=False):
        """Surface of revolution about the vertical axis at (cx, cy); prof = [(r, z), ...] bottom to top.
        Atlas slots get cylindrical UVs (U around, V by height over v_range)."""
        zs = [z for _, z in prof]
        z0, z1 = v_range or (min(zs), max(zs))
        ring = lambda r, z, k: (cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n), z)
        for i in range(len(prof) - 1):
            (ra, za), (rb, zb) = prof[i], prof[i + 1]
            for k in range(n):
                q = [ring(ra, za, k), ring(ra, za, k + 1), ring(rb, zb, k + 1), ring(rb, zb, k)]
                if ra < 1e-6:
                    q = [q[0], q[2], q[3]]
                elif rb < 1e-6:
                    q = q[:3]
                if region is not None:
                    va, vb = (za - z0) / (z1 - z0), (zb - z0) / (z1 - z0)
                    uv = [(k / n, va), ((k + 1) / n, va), ((k + 1) / n, vb), (k / n, vb)]
                    if ra < 1e-6:
                        uv = [uv[0], uv[2], uv[3]]
                    elif rb < 1e-6:
                        uv = uv[:3]
                    self.poly(q, slot, region, uvs=uv)
                else:
                    self.poly(q, slot, pal)
        if cap_top and prof[-1][0] > 1e-6:
            r, z = prof[-1]
            self.poly([ring(r, z, k) for k in range(n)], slot, region if region else pal)
        if cap_bottom and prof[0][0] > 1e-6:
            r, z = prof[0]
            self.poly([ring(r, z, k) for k in reversed(range(n))], slot, region if region else pal)

    def polyline_tube(self, pts, r, slot, n=6, pal=None):
        for a, b in zip(pts[:-1], pts[1:]):
            self.tube(a, b, r, slot, n=n, pal=pal, caps=False)


def catenary(p0, p1, sag, segs):
    """Points of a sagging wire / cloth line from p0 to p1."""
    p0, p1 = Vector(p0), Vector(p1)
    out = []
    for i in range(segs + 1):
        t = i / segs
        q = p0.lerp(p1, t)
        q.z -= sag * 4 * t * (1 - t)
        out.append(tuple(q))
    return out
