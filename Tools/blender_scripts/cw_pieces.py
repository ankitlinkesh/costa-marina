"""Chennai compound walls, pillars and gates: piece definitions (designed, generic; real-world proportions in metres).

Convention for every piece (see the integration note):
  origin = ground level (z = 0) at the START of the piece; the piece runs along +X from x = 0 to x = snap_length;
  the boundary line is y = 0 (wall centre line); the OUTER face (street side) looks toward -Y, the compound is +Y.
  Masonry continues 0.15 m below ground so uneven terrain does not open a gap.
Pieces chain: next origin = this origin + snap_length along +X.  Pillar(0.38) + Wall(2.0) + Pillar(0.38) + ...
Gate pieces span the clear opening between two gate pillars; leaves swing inward (+Y).
"""
import math
import random

from mathutils import Matrix

from cw_geom import Geo

BURY = -0.15


# ------------------------------------------------------------------ walls
def plaster_profile(t, top, plinth_h=0.15):
    a, p = t / 2, t / 2 + 0.02
    return [(-p, BURY), (p, BURY), (p, plinth_h - 0.02), (a, plinth_h), (a, top), (-a, top), (-a, plinth_h), (-p, plinth_h - 0.02)]


def coping(g, L, t, z0, h=0.10, over=0.05, ridge=0.025, slot="Trim"):
    c = t / 2 + over
    prof = [(-c, z0), (c, z0), (c, z0 + h - ridge - 0.012), (c - 0.012, z0 + h - ridge), (0.0, z0 + h),
            (-c + 0.012, z0 + h - ridge), (-c, z0 + h - ridge - 0.012)]
    g.extrude(prof, 0.0, L, slot, seg=0.5)
    return z0 + h


def wall_plaster(L, H=1.70, t=0.23):
    g = Geo(uoff=0.0, wobble=(L, 0.004, 1.3 + L))
    body_top = H - 0.10
    g.extrude(plaster_profile(t, body_top), 0.0, L, "Paint", seg=0.25, maxlen=0.25)
    coping(g, L, t, body_top)
    return g


def wall_tall(L, H=2.40, t=0.23, top=None, seed=11):
    g = Geo(uoff=1.1, wobble=(L, 0.005, 2.7 + L))
    body_top = H - 0.10
    g.extrude(plaster_profile(t, body_top, 0.30), 0.0, L, "Paint", seg=0.25, maxlen=0.30)
    ztop = coping(g, L, t, body_top, ridge=0.0 if top else 0.025)
    if top == "glass":
        broken_glass(g, L, ztop, seed)
    elif top == "barbed":
        barbed_wire(g, L, ztop, seed)
    return g


def broken_glass(g, L, z, seed):
    """Broken bottle glass set in a mortar ridge along the coping (a common anti-climb top)."""
    rng = random.Random(seed)
    g.extrude([(-0.07, z), (0.07, z), (0.035, z + 0.04), (-0.035, z + 0.04)], 0.0, L, "Palette", pal="mortar_ridge")
    n = int(L * 34)
    for i in range(n):
        x = min(L - 0.03, max(0.03, (i + rng.uniform(0.1, 0.9)) * L / n))
        y = rng.uniform(-0.03, 0.03)
        h = rng.uniform(0.035, 0.09)
        w = rng.uniform(0.02, 0.06)
        yaw = rng.uniform(0, math.pi)
        tilt = rng.uniform(-0.35, 0.35)
        col = rng.choices(["glass_green", "glass_brown", "glass_clear"], [5, 3, 2])[0]
        m = Matrix.Translation((x, y, z + 0.025)) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(tilt, 4, "X")
        th = 0.0035
        a, b, c = (-w / 2, 0.0), (w / 2, 0.0), (rng.uniform(-w / 3, w / 3), h)
        with g.xform(m):
            # thin triangular slab in the XZ plane
            front = [(a[0], -th, a[1]), (b[0], -th, b[1]), (c[0], -th, c[1])]
            back = [(a[0], th, a[1]), (c[0], th, c[1]), (b[0], th, b[1])]
            g.poly(front, "Palette", col)
            g.poly(back, "Palette", col)
            for (p0, p1) in ((a, b), (b, c), (c, a)):
                g.poly([(p0[0], th, p0[1]), (p0[0], -th, p0[1]), (p1[0], -th, p1[1]), (p1[0], th, p1[1])], "Palette", col)


def barbed_wire(g, L, z, seed):
    """Angle-iron posts every metre with four strands of galvanised barbed wire."""
    rng = random.Random(seed)
    posts = [L * (k + 0.5) / max(1, round(L)) for k in range(max(1, round(L)))]
    for x in posts:
        # L-section: two thin flanges, 40 x 40 x 5 mm
        g.box(x - 0.02, x + 0.02, -0.003, 0.003, z - 0.05, z + 0.52, "Palette", "galv_rusty")
        g.box(x - 0.003, x + 0.003, 0.0, 0.04, z - 0.05, z + 0.52, "Palette", "galv_rusty")
    for k, hz in enumerate((0.12, 0.24, 0.36, 0.48)):
        pts = []
        nseg = max(4, int(L * 4))
        for i in range(nseg + 1):
            x = L * i / nseg
            d = min(abs(x - p) for p in posts + [0.0, L]) if posts else 0.0
            sag = 0.012 * math.sin(math.pi * min(1.0, d / 0.5)) if d > 0 else 0.0
            pts.append((x, -0.006, z + hz - sag))
        for p0, p1 in zip(pts[:-1], pts[1:]):
            g.tube(p0, p1, 0.0018, "Palette", n=3, pal="galvanised", caps=False)
        nb = int(L / 0.12)
        for b in range(nb):
            x = (b + 0.5 + rng.uniform(-0.15, 0.15)) * L / nb
            i = min(nseg - 1, int(x / L * nseg))
            t = x / L * nseg - i
            p = [pts[i][j] + (pts[i + 1][j] - pts[i][j]) * t for j in range(3)]
            for _ in range(2):
                a1 = rng.uniform(0, math.pi)
                a2 = rng.uniform(-0.6, 0.6)
                d = (math.cos(a2) * 0.0 + 0.004, math.cos(a1) * 0.018, math.sin(a1) * 0.018)
                g.tube((p[0] - d[0], p[1] - d[1], p[2] - d[2]), (p[0] + d[0], p[1] + d[1], p[2] + d[2]), 0.0012, "Palette", n=3,
                       pal="galvanised", caps=False)


def wall_low_grille(L, pattern="bars", H=0.90, grille_top=1.70, t=0.23):
    g = Geo(uoff=2.0, wobble=(L, 0.003, 0.7 + L))
    body_top = H - 0.08
    g.extrude(plaster_profile(t, body_top), 0.0, L, "Paint", seg=0.25, maxlen=0.25)
    z0 = coping(g, L, t, body_top, h=0.08, ridge=0.0)
    grille(g, 0.0, L, z0, grille_top, pattern)
    return g


def grille(g, x0, x1, z0, z1, pattern):
    """Mild-steel grille panel welded into the coping: 25 mm square frame, 12 mm bars or 20 x 6 mm flat-bar lattice."""
    f = 0.025
    xa, xb = x0 + 0.01, x1 - 0.01
    g.box(xa, xb, -f / 2, f / 2, z0, z0 + f, "Metal")                  # bottom rail
    g.box(xa, xb, -f / 2, f / 2, z1 - f, z1, "Metal")                  # top rail
    g.box(xa, xa + f, -f / 2, f / 2, z0 + f, z1 - f, "Metal")           # end stiles
    g.box(xb - f, xb, -f / 2, f / 2, z0 + f, z1 - f, "Metal")
    ia, ib, za, zb = xa + f, xb - f, z0 + f, z1 - f
    if pattern == "bars":
        zm = za + 0.16
        g.box(ia, ib, -0.003, 0.003, zm, zm + 0.025, "Metal")          # flat bar rail low down
        g.box(ia, ib, -0.003, 0.003, zb - 0.14, zb - 0.115, "Metal")   # and near the top
        n = max(2, int(round((ib - ia) / 0.10)))
        for i in range(1, n):
            x = ia + (ib - ia) * i / n
            g.box(x - 0.006, x + 0.006, -0.006, 0.006, za, zb, "Metal")
        # small rings between the upper rails, every other gap
        for i in range(1, n, 2):
            xc = ia + (ib - ia) * (i + 0.5) / n
            ring_xz(g, xc, zb - 0.0575, 0.036, 0.012, 0.005)
    else:  # diamond lattice of flat bars
        s = 0.22
        Wd, Hd = ib - ia, zb - za
        k0 = int(math.floor(-Hd / s)) - 1
        k1 = int(math.ceil(Wd / s)) + 1
        for k in range(k0, k1 + 1):
            for sgn in (1, -1):
                c = k * s + (s / 2 if sgn < 0 else 0)
                seg = clip_line(c, sgn, Wd, Hd)
                if seg:
                    (u0, v0), (u1, v1) = seg
                    g.bar_xz(ia + u0, za + v0, ia + u1, za + v1, 0.02, 0.006, "Metal")


def clip_line(c, sgn, W, H):
    """Line u = c + sgn * v (v from 0..H) clipped to the rectangle [0,W] x [0,H]."""
    pts = []
    for v in (0.0, H):
        u = c + sgn * v
        if 0 <= u <= W:
            pts.append((u, v))
    for u in (0.0, W):
        v = (u - c) * sgn
        if 0 <= v <= H:
            pts.append((u, v))
    pts = sorted(set((round(a, 6), round(b, 6)) for a, b in pts), key=lambda p: p[1])
    if len(pts) < 2:
        return None
    a, b = pts[0], pts[-1]
    if math.hypot(a[0] - b[0], a[1] - b[1]) < 0.02:
        return None
    return a, b


def ring_xz(g, xc, zc, r, w, d, n=8, y=0.0):
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        g.bar_xz(xc + r * math.cos(a0), zc + r * math.sin(a0), xc + r * math.cos(a1), zc + r * math.sin(a1), w, d, "Metal", y=y)


def wall_brick(L, H=1.53, t=0.23, stepped=False):
    """Unplastered country-brick wall, the usual vacant-plot boundary. Optional stepped top (work stopped half way)."""
    g = Geo(uoff=0.4, wobble=(L, 0.003, 4.1 + L))
    a = t / 2
    if not stepped:
        steps = [(0.0, L, H)]
    else:
        s1, s2 = min(1.25, L * 0.6), min(1.65, L * 0.85)
        steps = [(0.0, s1, H), (s1, s2, H - 0.17), (s2, L, H - 0.34)]
    for i, (xa, xb, top) in enumerate(steps):
        g.extrude([(-a, BURY), (a, BURY), (a, top - 0.085), (-a, top - 0.085)], xa, xb, "Brick", seg=0.25, maxlen=0.3,
                  caps=(i == 0, i == len(steps) - 1))
        # brick-on-edge top course, slightly proud and uneven
        g.extrude([(-a - 0.006, top - 0.085), (a + 0.006, top - 0.085), (a + 0.004, top), (-a - 0.004, top)], xa, xb, "Brick",
                  seg=0.5)
    # end faces between steps
    for (xa, xb, top), (_, _, top2) in zip(steps[:-1], steps[1:]):
        g.poly([(xb, -a, top2), (xb, a, top2), (xb, a, top - 0.085), (xb, -a, top - 0.085)], "Brick")
    return g


def wall_block(L, H=1.80, t=0.20):
    """Solid concrete block wall, unplastered, with a rough mortar capping."""
    g = Geo(uoff=0.7, wobble=(L, 0.003, 5.3 + L))
    a = t / 2
    g.extrude([(-a, BURY), (a, BURY), (a, H - 0.04), (-a, H - 0.04)], 0.0, L, "Block", seg=0.25, maxlen=0.3)
    g.extrude([(-a - 0.01, H - 0.04), (a + 0.01, H - 0.04), (a + 0.005, H - 0.01), (0.0, H), (-a - 0.005, H - 0.01)], 0.0, L, "Block",
              seg=0.5)
    return g


# ------------------------------------------------------------------ pillars
def pillar(w=0.38, H=1.85, cap="flat", plate=False, uoff=0.0):
    g = Geo(uoff=uoff)
    hw = w / 2
    cx = hw
    pl = 0.25
    g.cbox(cx, 0, (BURY + pl) / 2, w + 0.04, w + 0.04, pl - BURY, "Paint")
    g.frustum(cx, 0, pl, hw + 0.02, hw + 0.02, hw, hw, 0.02, "Paint")
    body_top = H - (0.22 if cap != "flat" else 0.12)
    if plate:
        pillar_body_with_plate(g, cx, hw, pl + 0.02, body_top, 1.42)
    else:
        g.box(cx - hw, cx + hw, -hw, hw, pl + 0.02, body_top, "Paint", skip=("-z", "+z"))
    if cap == "flat":
        z = g.frustum(cx, 0, body_top, hw, hw, hw + 0.04, hw + 0.04, 0.025, "Trim")
        z = g.frustum(cx, 0, z, hw + 0.04, hw + 0.04, hw + 0.04, hw + 0.04, 0.06, "Trim")
        g.frustum(cx, 0, z, hw + 0.04, hw + 0.04, hw + 0.01, hw + 0.01, 0.035, "Trim")
    elif cap == "pyramid":
        z = g.frustum(cx, 0, body_top, hw, hw, hw + 0.045, hw + 0.045, 0.03, "Trim")
        z = g.frustum(cx, 0, z, hw + 0.045, hw + 0.045, hw + 0.045, hw + 0.045, 0.06, "Trim")
        z = g.frustum(cx, 0, z, hw + 0.045, hw + 0.045, hw + 0.02, hw + 0.02, 0.01, "Trim")
        g.frustum(cx, 0, z, hw + 0.02, hw + 0.02, 0.0, 0.0, H - z, "Trim")
    else:  # gate pillar: moulded band, stepped cap, pyramid, small finial
        g.frustum(cx, 0, body_top - 0.30, hw + 0.012, hw + 0.012, hw + 0.012, hw + 0.012, 0.05, "Trim", bottom=True)
        z = g.frustum(cx, 0, body_top, hw, hw, hw + 0.05, hw + 0.05, 0.03, "Trim")
        z = g.frustum(cx, 0, z, hw + 0.05, hw + 0.05, hw + 0.05, hw + 0.05, 0.07, "Trim")
        z = g.frustum(cx, 0, z, hw + 0.05, hw + 0.05, hw + 0.02, hw + 0.02, 0.015, "Trim")
        z = g.frustum(cx, 0, z, hw + 0.02, hw + 0.02, 0.06, 0.06, H - 0.10 - z, "Trim")
        z = g.frustum(cx, 0, z, 0.06, 0.06, 0.035, 0.035, 0.03, "Trim")
        z = g.frustum(cx, 0, z, 0.035, 0.035, 0.045, 0.045, 0.035, "Trim")
        g.frustum(cx, 0, z, 0.045, 0.045, 0.0, 0.0, H - z, "Trim")
    return g


def pillar_body_with_plate(g, cx, hw, z0, z1, zc, pw=0.30, ph=0.20, depth=0.02, text="No. 7"):
    """Pillar body whose street face (-Y) has a recess holding a polished black granite name plate."""
    x0, x1 = cx - hw, cx + hw
    g.box(x0, x1, -hw, hw, z0, z1, "Paint", skip=("-z", "+z", "-y"))
    a, b = cx - pw / 2, cx + pw / 2
    c, d = zc - ph / 2, zc + ph / 2
    y = -hw
    for q in ([(x0, y, z0), (x1, y, z0), (x1, y, c), (x0, y, c)], [(x0, y, d), (x1, y, d), (x1, y, z1), (x0, y, z1)],
              [(x0, y, c), (a, y, c), (a, y, d), (x0, y, d)], [(b, y, c), (x1, y, c), (x1, y, d), (b, y, d)]):
        g.poly(q, "Paint")
    yi = y + depth
    g.poly([(a, y, c), (a, yi, c), (a, yi, d), (a, y, d)], "Trim")
    g.poly([(b, yi, c), (b, y, c), (b, y, d), (b, yi, d)], "Trim")
    g.poly([(a, yi, c), (a, y, c), (b, y, c), (b, yi, c)], "Trim")
    g.poly([(a, y, d), (a, yi, d), (b, yi, d), (b, y, d)], "Trim")
    g.box(a + 0.005, b - 0.005, yi - 0.012, yi, c + 0.005, d - 0.005, "Palette", "granite_black", skip=("+y",))
    g.text(text, 0.075, "Palette", "brass", extrude=0.0008, at=(cx, yi - 0.0125, zc - 0.005))


# ------------------------------------------------------------------ gates
F = 0.040   # frame tube
GAP = 0.015


def leaf(g, w, design, side, gate_w, h=1.70):
    """One gate leaf in its local frame: hinge stile at x = 0, leaf to x = w, outer face at -Y, bottom clearance 6 cm.
    side: 0 = left leaf, 1 = right leaf (mirrored by the caller); gate_w is the full opening (for the arched top)."""
    zb = 0.06
    hf = F / 2

    def top_at(x):
        if design != "C":
            return h
        xg = x + GAP            # distance from the hinge pillar; arch peaks at the gate centre
        return 1.50 + 0.28 * math.sin(math.pi * min(xg, gate_w - xg) / gate_w) if gate_w > 1.2 else 1.50 + 0.12 * math.sin(math.pi * xg / gate_w)

    # stiles
    g.box(0, F, -hf, hf, zb, top_at(0), "Metal")
    g.box(w - F, w, -hf, hf, zb, top_at(w), "Metal")
    g.box(F, w - F, -hf, hf, zb, zb + F, "Metal")                                 # bottom rail
    if design == "A":
        zm = 0.95
        g.box(F, w - F, -hf, hf, zm, zm + F, "Metal")
        g.box(F, w - F, -hf, hf, h - F - 0.06, h - 0.06, "Metal")                  # top rail, bars run through it
        g.box(F, w - F, -0.0015, 0.0015, zb + F, zm, "Metal")                       # sheet
        # pressed-panel look: flat-bar rectangles on the outer face
        nb = 2 if w > 1.2 else 1
        pw = (w - 2 * F) / nb
        for i in range(nb):
            xa, xb = F + i * pw + 0.07, F + (i + 1) * pw - 0.07
            za, zc = zb + F + 0.08, zm - 0.08
            for (x0, z0, x1, z1) in ((xa, za, xb, za), (xa, zc, xb, zc), (xa, za, xa, zc), (xb, za, xb, zc)):
                g.bar_xz(x0, z0, x1, z1, 0.02, 0.005, "Metal", y=-0.004)
        n = max(3, int(round((w - 2 * F) / 0.11)))
        for i in range(1, n):
            x = F + (w - 2 * F) * i / n
            g.box(x - 0.007, x + 0.007, -0.007, 0.007, zm + F, h + 0.02, "Metal")
            g.frustum(x, 0, h + 0.02, 0.012, 0.012, 0.0, 0.0, 0.05, "Metal")        # spear tip
        # a short decorative rail of rings under the top rail
        for i in range(0, n, 2):
            xc = F + (w - 2 * F) * (i + 0.5) / n
            ring_xz(g, xc, h - 0.06 - F - 0.05, 0.035, 0.012, 0.005, y=0.0)
        g.box(F, w - F, -0.003, 0.003, h - 0.06 - F - 0.11, h - 0.06 - F - 0.09, "Metal")
    elif design == "B":
        zs = 1.42
        g.box(F, w - F, -hf, hf, zs, zs + F, "Metal")
        g.box(F, w - F, -hf, hf, h - F, h, "Metal")
        g.box(F, w - F, -0.0015, 0.0015, zb + F, zs, "Metal")                        # full privacy sheet
        z = zb + F + 0.10
        while z < zs - 0.06:                                                        # horizontal stiffening ribs
            g.box(F, w - F, -0.010, -0.0015, z, z + 0.03, "Metal")
            z += 0.17
        ng = max(2, int(round((w - 2 * F) / 0.17)))
        for i in range(ng):                                                         # ring band
            xc = F + (w - 2 * F) * (i + 0.5) / ng
            ring_xz(g, xc, (zs + F + h - F) / 2, 0.065, 0.014, 0.006)
        for i in range(1, ng):
            x = F + (w - 2 * F) * i / ng
            g.box(x - 0.006, x + 0.006, -0.006, 0.006, zs + F, h - F, "Metal")
    else:  # C: arched top, lower sheet, bars, ring band
        zs = 0.55
        g.box(F, w - F, -hf, hf, zs, zs + F, "Metal")
        g.box(F, w - F, -0.0015, 0.0015, zb + F, zs, "Metal")
        nseg = 8
        for i in range(nseg):                                                       # arched top rail
            xa, xb = w * i / nseg, w * (i + 1) / nseg
            g.bar_xz(xa, top_at(xa) - F / 2, xb, top_at(xb) - F / 2, F, F, "Metal")
        zr0, zr1 = 1.02, 1.18
        g.box(F, w - F, -0.004, 0.004, zr0, zr0 + 0.02, "Metal")
        g.box(F, w - F, -0.004, 0.004, zr1, zr1 + 0.02, "Metal")
        n = max(3, int(round((w - 2 * F) / 0.12)))
        for i in range(1, n):
            x = F + (w - 2 * F) * i / n
            g.box(x - 0.007, x + 0.007, -0.007, 0.007, zs + F, top_at(x) - F + 0.005, "Metal")
        for i in range(n):
            xc = F + (w - 2 * F) * (i + 0.5) / n
            ring_xz(g, xc, (zr0 + zr1 + 0.02) / 2, 0.055, 0.012, 0.005)
    # hinges (barrel on the stile side)
    for zh in (0.28, 1.40 if design != "C" else 1.30):
        g.tube((-0.012, 0, zh - 0.05), (-0.012, 0, zh + 0.05), 0.014, "Metal", n=6)
        g.box(-0.012, 0.0, -0.006, 0.006, zh - 0.03, zh + 0.03, "Metal")


def hardware(g, w, main_leaf, gate):
    """Drop bolt, latch with padlock and a small support wheel at the free end."""
    if gate:
        g.tube((w - 0.09, -0.03, -0.04), (w - 0.09, -0.03, 0.62), 0.008, "Metal", n=6)
        g.box(w - 0.12, w - 0.06, -0.040, -0.020, 0.58, 0.60, "Metal")
        g.box(w - 0.10, w - 0.08, -0.05, -0.02, 0.60, 0.70, "Metal")
        g.cbox(w - 0.09, 0.0, 0.03, 0.035, 0.03, 0.06, "Metal")                 # wheel bracket
        g.tube((w - 0.115, 0.0, 0.05), (w - 0.065, 0.0, 0.05), 0.05, "Palette", n=10, pal="rubber")
    if main_leaf:
        g.box(w - 0.02, w + 0.03, -0.035, -0.022, 1.02, 1.08, "Metal")          # hasp
        g.box(w + 0.005, w + 0.045, -0.06, -0.035, 0.96, 1.01, "Palette", "brass")  # padlock body
        g.box(w + 0.012, w + 0.018, -0.052, -0.044, 1.01, 1.045, "Palette", "steel_dark")
        g.box(w + 0.032, w + 0.038, -0.052, -0.044, 1.01, 1.045, "Palette", "steel_dark")


def gate(opening=3.5, design="A", open_deg=0.0, double=True):
    g = Geo()
    if double:
        w = (opening - 2 * GAP - 0.012) / 2
        a = math.radians(open_deg)
        mL = Matrix.Translation((GAP, 0, 0)) @ Matrix.Rotation(a, 4, "Z")
        with g.xform(mL):
            leaf(g, w, design, 0, opening)
            hardware(g, w, True, True)
        mR = Matrix.Translation((opening - GAP, 0, 0)) @ Matrix.Rotation(-a, 4, "Z") @ Matrix.Scale(-1, 4, (1, 0, 0))
        with g.xform(mR):
            leaf(g, w, design, 1, opening)
            hardware(g, w, False, True)
    else:
        w = opening - 2 * GAP
        with g.xform(Matrix.Translation((GAP, 0, 0)) @ Matrix.Rotation(math.radians(open_deg), 4, "Z")):
            leaf(g, w, design, 0, opening, h=1.55 if design != "C" else 1.55)
            hardware(g, w - 0.03, True, False)
    # hinge pins anchored in the pillar faces
    for x in ((0.0, opening) if double else (0.0,)):
        for zh in (0.28, 1.40 if design != "C" else 1.30):
            s = 1 if x == 0 else -1
            g.box(min(x, x + s * 0.004), max(x, x + s * 0.004), -0.03, 0.03, zh - 0.06, zh + 0.06, "Metal")
    return g


# ------------------------------------------------------------------ extras
def kolam():
    g = Geo()
    s = 0.9
    g.poly([(-s, -s, 0.004), (s, -s, 0.004), (s, s, 0.004), (-s, s, 0.004)], "Kolam")
    return g


def meter_box():
    """Electricity meter box mounted on the street face of a wall: origin at ground, back of the box at y = 0, box toward -Y."""
    g = Geo()
    x0, x1, z0, z1, d = -0.16, 0.16, 1.05, 1.48, 0.13
    g.box(x0, x1, -d, 0.0, z0, z1, "Metal", skip=("+y",))
    g.poly([(x0 - 0.02, -d - 0.04, z1 + 0.01), (x1 + 0.02, -d - 0.04, z1 + 0.01), (x1 + 0.02, 0.0, z1 + 0.06), (x0 - 0.02, 0.0, z1 + 0.06)],
           "Metal")                                                                    # rain hood
    g.poly([(x0 - 0.02, 0.0, z1 + 0.06), (x1 + 0.02, 0.0, z1 + 0.06), (x1 + 0.02, -d - 0.04, z1 + 0.01), (x0 - 0.02, -d - 0.04, z1 + 0.01)],
           "Metal")
    g.box(-0.07, 0.07, -d - 0.003, -d, 1.30, 1.40, "Palette", "dark_window", skip=("+y",))  # reading window
    g.box(0.11, 0.13, -d - 0.012, -d, 1.20, 1.26, "Palette", "steel_dark", skip=("+y",))    # door catch
    g.tube((0.10, -0.03, z0), (0.10, -0.03, 0.02), 0.014, "Palette", n=6, pal="box_grey")   # conduit to ground
    g.tube((0.10, -0.03, 0.02), (0.10, -0.03, -0.10), 0.014, "Palette", n=6, pal="box_grey", caps=False)
    return g


def number_plaque(text="14"):
    """Enamel house-number plate: origin at ground, back at y = 0, facing -Y, centred on x = 0 at 1.45 m."""
    g = Geo()
    w, h, zc = 0.20, 0.13, 1.45
    g.box(-w / 2, w / 2, -0.006, 0.0, zc - h / 2, zc + h / 2, "Palette", "enamel_blue", skip=("+y",))
    b = 0.008
    for (xa, xb, za, zb) in ((-w / 2 + b, w / 2 - b, zc - h / 2 + b, zc - h / 2 + 2 * b), (-w / 2 + b, w / 2 - b, zc + h / 2 - 2 * b, zc + h / 2 - b),
                             (-w / 2 + b, -w / 2 + 2 * b, zc - h / 2 + 2 * b, zc + h / 2 - 2 * b), (w / 2 - 2 * b, w / 2 - b, zc - h / 2 + 2 * b, zc + h / 2 - 2 * b)):
        g.box(xa, xb, -0.0068, -0.006, za, zb, "Palette", "enamel_white", skip=("+y",))
    g.text(text, 0.075, "Palette", "enamel_white", extrude=0.0004, at=(0, -0.0065, zc - 0.004))
    return g


# ------------------------------------------------------------------ registry
# name, category, style, snap length (m), builder, slot defaults (variant per slot; Unreal picks a material instance per slot)
def _p(name, cat, style, snap, fn, slots, note=""):
    return {"name": name, "category": cat, "style": style, "snap_length_m": snap, "fn": fn, "slots": slots, "note": note}


PAINTED = {"Paint": "cream", "Trim": "limewash"}
PIECES = [
    _p("SM_CW_Plaster_2m", "wall", "plastered_painted", 2.0, lambda: wall_plaster(2.0), PAINTED, "1.70 m, coping band; Paint any of 5 colours"),
    _p("SM_CW_Plaster_1m", "wall", "plastered_painted", 1.0, lambda: wall_plaster(1.0), PAINTED),
    _p("SM_CW_Plaster_0p5m", "wall", "plastered_painted", 0.5, lambda: wall_plaster(0.5), PAINTED),
    _p("SM_CW_LowGrille_Bars_2m", "wall", "low_wall_grille", 2.0, lambda: wall_low_grille(2.0, "bars"), {"Paint": "lightgreen", "Trim": "limewash", "Metal": "green"},
       "0.90 m wall + MS bar grille to 1.70 m"),
    _p("SM_CW_LowGrille_Diamond_2m", "wall", "low_wall_grille", 2.0, lambda: wall_low_grille(2.0, "diamond"), {"Paint": "paleyellow", "Trim": "limewash", "Metal": "maroon"},
       "0.90 m wall + flat-bar diamond grille"),
    _p("SM_CW_LowGrille_Bars_1m", "wall", "low_wall_grille", 1.0, lambda: wall_low_grille(1.0, "bars"), {"Paint": "lightgreen", "Trim": "limewash", "Metal": "green"}),
    _p("SM_CW_LowGrille_Bars_0p5m", "wall", "low_wall_grille", 0.5, lambda: wall_low_grille(0.5, "bars"), {"Paint": "lightgreen", "Trim": "limewash", "Metal": "green"}),
    _p("SM_CW_Brick_2m", "wall", "exposed_brick", 2.0, lambda: wall_brick(2.0), {"Brick": "brick"}, "unplastered, 1.53 m"),
    _p("SM_CW_Brick_Stepped_2m", "wall", "exposed_brick", 2.0, lambda: wall_brick(2.0, stepped=True), {"Brick": "brick"}, "unfinished stepped top"),
    _p("SM_CW_Brick_1m", "wall", "exposed_brick", 1.0, lambda: wall_brick(1.0), {"Brick": "brick"}),
    _p("SM_CW_Block_2m", "wall", "concrete_block", 2.0, lambda: wall_block(2.0), {"Block": "block"}, "unplastered, 1.80 m"),
    _p("SM_CW_Block_1m", "wall", "concrete_block", 1.0, lambda: wall_block(1.0), {"Block": "block"}),
    _p("SM_CW_Tall_2m", "wall", "institutional", 2.0, lambda: wall_tall(2.0), {"Paint": "paleyellow", "Trim": "limewash"}, "2.40 m"),
    _p("SM_CW_Tall_Glass_2m", "wall", "institutional", 2.0, lambda: wall_tall(2.0, top="glass", seed=21), {"Paint": "paleyellow", "Trim": "limewash", "Palette": "palette"},
       "broken-glass top"),
    _p("SM_CW_Tall_Barbed_2m", "wall", "institutional", 2.0, lambda: wall_tall(2.0, top="barbed", seed=22), {"Paint": "cream", "Trim": "limewash", "Palette": "palette"},
       "barbed wire on angle posts"),
    _p("SM_CW_Tall_1m", "wall", "institutional", 1.0, lambda: wall_tall(1.0), {"Paint": "paleyellow", "Trim": "limewash"}),
    _p("SM_CW_Pillar_Flat", "pillar", "pillar", 0.38, lambda: pillar(0.38, 1.85, "flat", uoff=0.6), PAINTED, "0.38 m square, plain cap"),
    _p("SM_CW_Pillar_Pyramid", "pillar", "pillar", 0.38, lambda: pillar(0.38, 1.95, "pyramid", uoff=1.4), PAINTED, "pyramid cap"),
    _p("SM_CW_Pillar_Tall", "pillar", "pillar", 0.42, lambda: pillar(0.42, 2.58, "flat", uoff=2.2), {"Paint": "paleyellow", "Trim": "limewash"}, "for the 2.4 m wall"),
    _p("SM_CW_Pillar_Gate", "pillar", "gate_pillar", 0.45, lambda: pillar(0.45, 2.15, "gate", plate=True, uoff=3.0), {"Paint": "cream", "Trim": "limewash", "Palette": "palette"},
       "gate pillar, name-plate recess on the street face"),
    _p("SM_CW_Gate_A_Closed", "gate", "vehicle_gate_sheet_bar", 3.5, lambda: gate(3.5, "A"), {"Metal": "green", "Palette": "palette"}, "two-leaf, sheet below, spear bars above"),
    _p("SM_CW_Gate_A_HalfOpen", "gate", "vehicle_gate_sheet_bar", 3.5, lambda: gate(3.5, "A", 50), {"Metal": "green", "Palette": "palette"}, "leaves 50 deg inward"),
    _p("SM_CW_Gate_B_Closed", "gate", "vehicle_gate_privacy", 3.5, lambda: gate(3.5, "B"), {"Metal": "maroon", "Palette": "palette"}, "full sheet with ribs, ring band"),
    _p("SM_CW_Gate_B_HalfOpen", "gate", "vehicle_gate_privacy", 3.5, lambda: gate(3.5, "B", 50), {"Metal": "maroon", "Palette": "palette"}),
    _p("SM_CW_Gate_C_Closed", "gate", "vehicle_gate_arched", 3.5, lambda: gate(3.5, "C"), {"Metal": "black", "Palette": "palette"}, "arched bar gate"),
    _p("SM_CW_Gate_C_HalfOpen", "gate", "vehicle_gate_arched", 3.5, lambda: gate(3.5, "C", 50), {"Metal": "black", "Palette": "palette"}),
    _p("SM_CW_PedGate_A", "gate", "pedestrian_gate", 1.0, lambda: gate(1.0, "A", double=False), {"Metal": "green", "Palette": "palette"}, "1.0 m single leaf"),
    _p("SM_CW_PedGate_A_HalfOpen", "gate", "pedestrian_gate", 1.0, lambda: gate(1.0, "A", 45, double=False), {"Metal": "green", "Palette": "palette"}),
    _p("SM_CW_PedGate_C", "gate", "pedestrian_gate", 1.0, lambda: gate(1.0, "C", double=False), {"Metal": "black", "Palette": "palette"}),
    _p("SM_CW_Kolam", "extra", "decal", 0.0, kolam, {"Kolam": "kolam"}, "1.8 m ground decal, origin at its centre"),
    _p("SM_CW_MeterBox", "extra", "wall_prop", 0.0, meter_box, {"Metal": "silver", "Palette": "palette"}, "back at y=0: offset by half the wall thickness"),
    _p("SM_CW_NumberPlaque", "extra", "wall_prop", 0.0, number_plaque, {"Palette": "palette"}, "back at y=0"),
]
