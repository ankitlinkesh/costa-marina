"""Upper-floor facade pieces: windows with chajja and MS grilles, ventilators, a long chajja, balconies.

Convention: origin on the wall face (y = 0) at the bottom-left of the piece; +X along the wall; depth toward -Y (street).
Windows: z = 0 is the underside of the sill; the piece is centred on a 3 m bay by the importer (see the manifest attach rule).
"""
import math
import random

from mathutils import Matrix

from bp_geom import BGeo
from cw_pieces import clip_line

B = 0.10        # plaster surround band width
SP = 0.07       # surround projection (gives the opening a visible reveal)


def _chajja(g, x0, x1, z, P=0.50, t0=0.11, t1=0.06):
    g.extrude([(0.0, z), (-P, z + t0 - t1), (-P, z + t0), (-P + 0.025, z + t0 + 0.005), (0.0, z + t0 + 0.03)], x0, x1, "Concrete")


def _ring(g, xc, zc, r, y, w=0.012, d=0.006, n=8):
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        g.bar_xz(xc + r * math.cos(a0), zc + r * math.sin(a0), xc + r * math.cos(a1), zc + r * math.sin(a1), w, d, "Metal", y=y)


def window(w=1.2, h=1.35, grille="bars", seed=1, curtain=1):
    g = BGeo(uoff=seed * 0.43, seed=seed)
    W = w + 2 * B + 0.24
    ox = 0.12 + B
    zs = 0.06                       # sill top = bottom of the opening
    zt = zs + h
    # sill, surround, lintel band
    g.box(ox - B - 0.05, ox + w + B + 0.05, -SP - 0.04, 0, 0, zs, "Concrete", skip=("+y",))
    g.box(ox - B, ox, -SP, 0, zs, zt, "Trim", skip=("+y",))
    g.box(ox + w, ox + w + B, -SP, 0, zs, zt, "Trim", skip=("+y",))
    g.box(ox - B, ox + w + B, -SP, 0, zt, zt + B, "Trim", skip=("+y", "+z"))
    _chajja(g, 0.0, W, zt + B, P=0.50 if grille != "box" else 0.62)
    # steel window: frame, transom, casements, glazing bars, panes (one casement shows a curtain)
    yf = -0.018
    f = 0.035
    g.box(ox, ox + w, yf - 0.012, 0.0, zs, zs + f, "Metal", skip=("+y",))
    g.box(ox, ox + w, yf - 0.012, 0.0, zt - f, zt, "Metal", skip=("+y",))
    g.box(ox, ox + f, yf - 0.012, 0.0, zs + f, zt - f, "Metal", skip=("+y",))
    g.box(ox + w - f, ox + w, yf - 0.012, 0.0, zs + f, zt - f, "Metal", skip=("+y",))
    ztr = zs + h * 0.74
    g.box(ox + f, ox + w - f, yf - 0.010, 0.0, ztr, ztr + 0.03, "Metal", skip=("+y",))
    nc = 3 if w >= 1.15 else 2
    cw = (w - 2 * f) / nc
    for i in range(1, nc):
        x = ox + f + i * cw
        g.box(x - 0.02, x + 0.02, yf - 0.010, 0.0, zs + f, zt - f, "Metal", skip=("+y",))
    for i in range(nc):
        xa, xb = ox + f + i * cw + (0.02 if i else 0), ox + f + (i + 1) * cw - (0.02 if i < nc - 1 else 0)
        zm = (zs + f + ztr) / 2
        g.box(xa, xb, yf - 0.006, 0.0, zm - 0.01, zm + 0.01, "Metal", skip=("+y",))
        reg = "curtain" if i == curtain else "glass"
        g.apanel(xa, xb, zs + f, ztr, yf + 0.004, "Glass", reg, u0=i / nc * 0.5, u1=(i + 1) / nc * 0.5 + 0.3)
        g.apanel(xa, xb, ztr + 0.03, zt - f, yf + 0.004, "Glass", "glass", u0=0.2, u1=0.8, v0=0.7, v1=1.0)
    # grille
    if grille == "box":
        _box_grille(g, ox - 0.04, ox + w + 0.04, zs, zt + 0.02, seed)
    else:
        _flat_grille(g, ox + 0.01, ox + w - 0.01, zs + 0.005, zt - 0.005, -SP + 0.02, grille)
    return g


def _flat_grille(g, x0, x1, z0, z1, y, pattern):
    """MS grille set in the reveal: 25 x 5 flat-bar frame, then the infill pattern."""
    fb, d = 0.025, 0.006
    g.box(x0, x1, y - d / 2, y + d / 2, z0, z0 + fb, "Metal")
    g.box(x0, x1, y - d / 2, y + d / 2, z1 - fb, z1, "Metal")
    g.box(x0, x0 + fb, y - d / 2, y + d / 2, z0 + fb, z1 - fb, "Metal")
    g.box(x1 - fb, x1, y - d / 2, y + d / 2, z0 + fb, z1 - fb, "Metal")
    ia, ib, za, zb = x0 + fb, x1 - fb, z0 + fb, z1 - fb
    if pattern == "bars":
        n = max(3, int(round((ib - ia) / 0.11)))
        for i in range(1, n):
            x = ia + (ib - ia) * i / n
            g.box(x - 0.006, x + 0.006, y - 0.006, y + 0.006, za, zb, "Metal")
        for zz in (za + (zb - za) * 0.33, za + (zb - za) * 0.66):
            g.box(ia, ib, y - 0.003 - 0.006, y - 0.006, zz - 0.0125, zz + 0.0125, "Metal")
    elif pattern == "diamond":
        s = 0.2
        Wd, Hd = ib - ia, zb - za
        for k in range(int(math.floor(-Hd / s)) - 1, int(math.ceil(Wd / s)) + 2):
            for sgn in (1, -1):
                seg = clip_line(k * s + (s / 2 if sgn < 0 else 0), sgn, Wd, Hd)
                if seg:
                    (u0, v0), (u1, v1) = seg
                    g.bar_xz(ia + u0, za + v0, ia + u1, za + v1, 0.02, 0.005, "Metal", y=y)
    else:  # "scroll": bars, a ring band two thirds up, and fanned bars in the lower corners
        n = max(3, int(round((ib - ia) / 0.15)))
        for i in range(1, n):
            x = ia + (ib - ia) * i / n
            g.box(x - 0.006, x + 0.006, y - 0.006, y + 0.006, za, zb, "Metal")
        zr = za + (zb - za) * 0.68
        g.box(ia, ib, y - 0.003, y + 0.003, zr - 0.07, zr - 0.055, "Metal")
        g.box(ia, ib, y - 0.003, y + 0.003, zr + 0.055, zr + 0.07, "Metal")
        for i in range(n):
            _ring(g, ia + (ib - ia) * (i + 0.5) / n, zr, 0.05, y)
        mid = (ia + ib) / 2
        for k in range(5):
            a = math.radians(15 + k * 15)
            L = min((ib - ia) * 0.45, 0.45)
            g.bar_xz(mid, za, mid + math.cos(a) * L, za + math.sin(a) * L * 0.8, 0.012, 0.005, "Metal", y=y - 0.007)
            g.bar_xz(mid, za, mid - math.cos(a) * L, za + math.sin(a) * L * 0.8, 0.012, 0.005, "Metal", y=y - 0.007)


def _box_grille(g, x0, x1, z0, z1, seed):
    """Projecting box grille (common on flats): 0.32 m deep cage of square bars with a sheet floor holding pots."""
    rng = random.Random(seed)
    dep = 0.32
    yf = -SP - dep
    t = 0.02
    for (xa, ya) in ((x0, yf), (x1 - t, yf), (x0, -SP - t), (x1 - t, -SP - t)):
        g.box(xa, xa + t, ya, ya + t, z0, z1, "Metal")
    for z in (z0, z1 - t):
        g.box(x0, x1, yf, yf + t, z, z + t, "Metal")
        g.box(x0, x0 + t, yf + t, -SP, z, z + t, "Metal")
        g.box(x1 - t, x1, yf + t, -SP, z, z + t, "Metal")
    g.box(x0 + t, x1 - t, yf + t, -SP, z0 + t - 0.003, z0 + t, "Metal")             # floor sheet
    g.box(x0 + t, x1 - t, yf + t, -SP, z1 - 0.002, z1, "Metal")                     # top sheet (rain cover)
    n = max(4, int(round((x1 - x0) / 0.1)))
    for i in range(1, n):
        x = x0 + (x1 - x0) * i / n
        g.box(x - 0.006, x + 0.006, yf + 0.004, yf + 0.016, z0 + t, z1 - t, "Metal")
    for side in (x0 + 0.004, x1 - 0.016):
        for k in range(1, 3):
            yy = yf + dep * k / 3
            g.box(side, side + 0.012, yy - 0.006, yy + 0.006, z0 + t, z1 - t, "Metal")
    zr = z0 + (z1 - z0) * 0.72
    g.box(x0, x1, yf - 0.004, yf + 0.002, zr, zr + 0.025, "Metal")
    for k in range(int(rng.randint(2, 3))):                                         # potted plants on the floor sheet
        cx = x0 + 0.2 + k * (x1 - x0 - 0.4) / 2 + rng.uniform(-0.05, 0.05)
        cy = yf + dep / 2 + 0.01
        zb = z0 + t
        g.lathe(cx, cy, [(0.07, zb), (0.10, zb + 0.16), (0.105, zb + 0.18)], 8, "Palette", pal="terracotta", cap_top=False)
        g.lathe(cx, cy, [(0.095, zb + 0.16), (0.0, zb + 0.165)], 8, "Palette", pal="soil", cap_top=False)
        for j in range(5):
            a = j * 2 * math.pi / 5 + rng.uniform(0, 0.5)
            m = Matrix.Translation((cx, cy, zb + 0.16)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Rotation(rng.uniform(0.3, 0.6), 4, "Y")
            with g.xform(m):
                L = rng.uniform(0.15, 0.28)
                g.poly([(0, -0.02, 0), (0, 0.02, 0), (0.0, 0.0, L)], "Palette", "leaf")
                g.poly([(0, 0.02, 0), (0, -0.02, 0), (0.0, 0.0, L)], "Palette", "leaf")


def ventilator(seed=2):
    """0.6 x 0.45 m precast concrete jali ventilator high on a toilet / stair wall, with a small hood."""
    g = BGeo(uoff=seed * 0.37, seed=seed)
    w, h = 0.6, 0.45
    ox, zs = 0.10, 0.05
    g.box(ox - 0.06, ox + w + 0.06, -0.08, 0, 0, zs, "Concrete", skip=("+y",))
    g.box(ox - 0.06, ox, -0.05, 0, zs, zs + h, "Trim", skip=("+y",))
    g.box(ox + w, ox + w + 0.06, -0.05, 0, zs, zs + h, "Trim", skip=("+y",))
    g.box(ox - 0.06, ox + w + 0.06, -0.05, 0, zs + h, zs + h + 0.06, "Trim", skip=("+y", "+z"))
    g.apanel(ox, ox + w, zs, zs + h, -0.004, "Props", "jali")
    nx, nz = 5, 4
    bw = 0.03
    for i in range(nx + 1):
        x = ox + i * (w - bw) / nx
        g.box(x, x + bw, -0.045, -0.004, zs, zs + h, "Concrete", skip=("+y",))
    for j in range(nz + 1):
        z = zs + j * (h - bw) / nz
        g.box(ox, ox + w, -0.045, -0.004, z, z + bw, "Concrete", skip=("+y",))
    _chajja(g, 0.0, w + 0.2, zs + h + 0.06, P=0.25, t0=0.07, t1=0.04)
    return g


def louvre_window(seed=3):
    """0.6 x 0.75 m toilet window with tilted frosted-glass louvres and a bar grille."""
    g = BGeo(uoff=seed * 0.29, seed=seed)
    w, h, ox, zs = 0.6, 0.75, 0.16, 0.05
    g.box(ox - B - 0.04, ox + w + B + 0.04, -SP - 0.03, 0, 0, zs, "Concrete", skip=("+y",))
    g.box(ox - B, ox, -SP, 0, zs, zs + h, "Trim", skip=("+y",))
    g.box(ox + w, ox + w + B, -SP, 0, zs, zs + h, "Trim", skip=("+y",))
    g.box(ox - B, ox + w + B, -SP, 0, zs + h, zs + h + B, "Trim", skip=("+y", "+z"))
    g.apanel(ox, ox + w, zs, zs + h, -0.004, "Props", "dark_interior")
    g.box(ox, ox + 0.03, -0.03, -0.004, zs, zs + h, "Metal")
    g.box(ox + w - 0.03, ox + w, -0.03, -0.004, zs, zs + h, "Metal")
    n = 7
    for k in range(n):
        z = zs + 0.05 + k * (h - 0.08) / n
        m = Matrix.Translation((0, -0.02, z)) @ Matrix.Rotation(math.radians(-25), 4, "X")
        with g.xform(m):
            g.box(ox + 0.03, ox + w - 0.03, -0.004, 0.0, -0.05, 0.05, "Palette", "jar_clear")
    _flat_grille(g, ox + 0.01, ox + w - 0.01, zs + 0.005, zs + h - 0.005, -SP + 0.02, "bars")
    _chajja(g, 0.0, w + 2 * B + 0.32, zs + h + B, P=0.35, t0=0.08, t1=0.05)
    return g


def chajja_long(L=3.0, seed=4):
    """Continuous 3 m sunshade (over shop bays or a run of windows); chain end to end."""
    g = BGeo(uoff=seed * 0.5, seed=seed)
    _chajja(g, 0.0, L, 0.0, P=0.60, t0=0.12, t1=0.07)
    return g


# ------------------------------------------------------------------ balconies
def _door(g, x0, x1, z0, z1, region="door_wood"):
    g.box(x0 - 0.08, x0, -0.04, 0, z0, z1 + 0.08, "Trim", skip=("+y",))
    g.box(x1, x1 + 0.08, -0.04, 0, z0, z1 + 0.08, "Trim", skip=("+y",))
    g.box(x0, x1, -0.04, 0, z1, z1 + 0.08, "Trim", skip=("+y",))
    g.apanel(x0, x1, z0, z1, -0.012, "Props", region)
    g.box(x1 - 0.12, x1 - 0.08, -0.03, -0.012, z0 + 1.0, z0 + 1.08, "Palette", "brass")


def balcony(kind="grille", W=3.0, seed=5):
    """Projecting 1.0 m balcony slab. z = 0 is the slab underside (slab top = storey floor at +0.125). A wooden door on the wall
    behind. kind: "grille" = MS railing with a ring band; "parapet" = solid 1 m parapet with a row of cut-out openings."""
    rng = random.Random(seed)
    g = BGeo(uoff=seed * 0.53, seed=seed)
    Dp, t = 1.0, 0.125
    g.box(0, W, -Dp, 0, 0, t, "Concrete", skip=("+y",))
    g.box(-0.01, W + 0.01, -Dp - 0.02, -Dp + 0.08, -0.04, t + 0.02, "Trim")          # fascia band with a drip
    zf = t
    _door(g, W / 2 - 0.45, W / 2 + 0.45, zf, zf + 2.1)
    if kind == "grille":
        T, H = 0.035, 1.0
        for x in (0.0, W - T):
            g.box(x, x + T, -Dp + 0.02, -Dp + 0.02 + T, zf, zf + H, "Metal")
        for x in (W / 3, 2 * W / 3):
            g.box(x - T / 2, x + T / 2, -Dp + 0.02, -Dp + 0.02 + T, zf, zf + H, "Metal")
        g.box(0, W, -Dp + 0.01, -Dp + 0.03 + T, zf + H, zf + H + 0.04, "Metal")          # handrail
        g.box(0, T, -Dp + 0.02, 0, zf + H, zf + H + 0.04, "Metal")
        g.box(W - T, W, -Dp + 0.02, 0, zf + H, zf + H + 0.04, "Metal")
        g.box(0, W, -Dp + 0.03, -Dp + 0.045, zf + 0.08, zf + 0.11, "Metal")
        for x in (0.0, W - T):
            g.box(x, x + T, -Dp + 0.02 + T, 0, zf + 0.08, zf + 0.11, "Metal")
        n = int(W / 0.11)
        for i in range(1, n):
            x = W * i / n
            g.box(x - 0.006, x + 0.006, -Dp + 0.031, -Dp + 0.043, zf + 0.11, zf + H, "Metal")
        for i in range(n):
            if i % 2 == 0:
                _ring(g, W * (i + 0.5) / n, zf + H - 0.12, 0.04, -Dp + 0.037, n=6)
        for x in (0.012, W - 0.024):
            for k in range(1, 9):
                y = -Dp + 0.02 + k * (Dp - 0.02) / 9
                g.box(x, x + 0.012, y - 0.006, y + 0.006, zf + 0.11, zf + H, "Metal")
    else:
        th, H = 0.10, 1.0
        y0 = -Dp
        g.box(0, W, y0, y0 + th, zf, zf + 0.40, "Paint")
        g.box(0, W, y0, y0 + th, zf + 0.72, zf + H, "Paint")
        n = int(W / 0.30)
        ow = 0.16
        step = W / n
        for i in range(n + 1):
            xa = max(0.0, i * step - (step - ow) / 2)
            xb = min(W, i * step + (step - ow) / 2)
            if xb > xa:
                g.box(xa, xb, y0, y0 + th, zf + 0.40, zf + 0.72, "Paint", skip=("-z", "+z"))
        for x in (0.0, W - th):
            g.box(x, x + th, y0 + th, 0, zf, zf + H, "Paint", skip=("+y",))
        g.extrude([(y0 - 0.03, zf + H), (y0 + th + 0.03, zf + H), (y0 + th + 0.02, zf + H + 0.06), (y0 - 0.02, zf + H + 0.06)], -0.02, W + 0.02,
                  "Trim")
        for x in (-0.02, W - th - 0.02):
            g.box(x, x + th + 0.04, y0 + th + 0.03, 0, zf + H, zf + H + 0.06, "Trim", skip=("+y",))
    # a potted plant and a plastic bucket on the slab
    cx = rng.uniform(0.35, 0.7)
    g.lathe(cx, -0.5, [(0.12, zf), (0.16, zf + 0.30), (0.17, zf + 0.33)], 8, "Palette", pal="terracotta", cap_top=False)
    g.lathe(cx, -0.5, [(0.155, zf + 0.29), (0.0, zf + 0.30)], 8, "Palette", pal="soil", cap_top=False)
    for j in range(7):
        m = Matrix.Translation((cx, -0.5, zf + 0.3)) @ Matrix.Rotation(j * 0.9, 4, "Z") @ Matrix.Rotation(rng.uniform(0.2, 0.7), 4, "Y")
        with g.xform(m):
            L = rng.uniform(0.3, 0.5)
            g.poly([(0, -0.035, 0), (0, 0.035, 0), (0.0, 0.0, L)], "Palette", "leaf")
            g.poly([(0, 0.035, 0), (0, -0.035, 0), (0.0, 0.0, L)], "Palette", "leaf")
    g.lathe(W - 0.45, -0.35, [(0.13, zf), (0.16, zf + 0.30)], 8, "Palette", pal="crate_blue")
    return g
