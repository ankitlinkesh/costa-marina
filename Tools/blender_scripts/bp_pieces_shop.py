"""Ground-floor shop pieces: rolling-shutter shopfront bays, sign boards, tube-light bracket.

Convention: origin on the wall face (y = 0) at ground level, bottom-left of the piece; runs along +X; depth toward -Y (street).
A shopfront bay is 3.0 m wide and stands 0.60 m proud of the wall (the shop interior is faked inside that depth).
"""
import math
import random

from bp_geom import BGeo

D = 0.60          # shopfront depth in front of the wall
PIER = 0.15
ZF = 0.30         # shop floor (plinth top)
ZT = 2.65         # shutter opening top
ZL = 2.95         # sunshade underside
W = 3.0


def shopfront(state="closed", seed=1, shutter_z=1.15):
    rng = random.Random(seed)
    g = BGeo(uoff=seed * 0.61, seed=seed)
    # plinth, front step, piers, lintel beam
    g.box(0, W, -D, 0, -0.10, ZF, "Concrete", skip=("+y", "-z"))
    g.box(PIER - 0.05, W - PIER + 0.05, -D - 0.32, -D, -0.10, 0.15, "Concrete", skip=("+y", "-z"))
    g.box(PIER, W - PIER, -D - 0.33, -D - 0.30, 0.15, 0.17, "Palette", "granite_grey", skip=("-z",))     # worn nosing strip
    g.box(0, PIER, -D, 0, ZF, ZL, "Paint", skip=("+y", "-z"))
    g.box(W - PIER, W, -D, 0, ZF, ZL, "Paint", skip=("+y", "-z"))
    g.box(PIER, W - PIER, -D, 0, ZT, ZL, "Paint", skip=("+y", "+z"))
    # sunshade slab over the whole bay (thick at the wall, thinner at the edge, drip lip)
    P = D + 0.55
    g.extrude([(0.0, ZL), (-P, ZL + 0.02), (-P, ZL + 0.10), (-P + 0.03, ZL + 0.10), (0.0, ZL + 0.15)], 0.0, W, "Concrete")
    # shutter guide channels and drum hood
    yS = -D - 0.025
    for x0 in (PIER, W - PIER - 0.05):
        g.box(x0, x0 + 0.05, yS - 0.03, -D + 0.005, ZF, ZT, "Metal", skip=("+y",))
    prof = [(-D + 0.0, ZT - 0.02)]
    for i in range(7):
        a = i / 6 * math.pi / 2
        prof.append((-D - 0.22 * math.sin(a), ZT - 0.02 + 0.30 * (1 - math.cos(a)) * 0.35 + 0.30 * (a / (math.pi / 2)) * 0.65))
    prof.append((-D, ZT + 0.28))
    g.extrude(prof, PIER, W - PIER, "Shutter")
    # shutter curtain and bottom rail
    xa, xb = PIER + 0.03, W - PIER - 0.03
    zb = {"closed": ZF, "half": shutter_z, "open": ZT - 0.08}[state]
    if zb < ZT - 0.1:
        g.box(xa, xb, yS - 0.008, yS, zb + 0.05, ZT, "Shutter", skip=("+y", "+z"))
    g.box(xa, xb, yS - 0.03, yS + 0.01, zb, zb + 0.05, "Metal", skip=("+z",) if zb < ZT - 0.1 else ())
    for hx in (0.6, W - 0.6):                                         # lifting handles
        g.tube((hx - 0.07, yS - 0.03, zb + 0.025), (hx - 0.07, yS - 0.07, zb + 0.025), 0.007, "Metal", n=4)
        g.tube((hx + 0.07, yS - 0.03, zb + 0.025), (hx + 0.07, yS - 0.07, zb + 0.025), 0.007, "Metal", n=4)
        g.tube((hx - 0.075, yS - 0.07, zb + 0.025), (hx + 0.075, yS - 0.07, zb + 0.025), 0.008, "Metal", n=4)
    if state == "closed":
        for lx in (0.35, W - 0.35):                                   # padlocks at the floor hasps
            g.box(lx - 0.03, lx + 0.03, yS - 0.055, yS - 0.03, ZF + 0.005, ZF + 0.06, "Palette", "brass")
            g.box(lx - 0.02, lx + 0.02, yS - 0.05, yS - 0.035, ZF + 0.06, ZF + 0.09, "Palette", "steel_dark")
    if state != "closed":
        _interior(g, state, zb, rng)
    return g


def _interior(g, state, zb, rng):
    """Shop interior squeezed into the 0.6 m depth: printed back wall of shelves, floor, a tube light, and for an open shop a
    glass counter with sweet jars and strings of sachets hanging from the lintel."""
    x0, x1 = PIER, W - PIER
    g.apanel(x0, x1, ZF, ZT, -0.01, "Props", "shelves", v1=(ZT - ZF) / 2.25)
    g.poly([(x0, -D, ZF + 0.001), (x1, -D, ZF + 0.001), (x1, -0.01, ZF + 0.001), (x0, -0.01, ZF + 0.001)], "Palette", "kota")
    g.tube((0.6, -0.25, ZT - 0.05), (2.4, -0.25, ZT - 0.05), 0.014, "Light", n=6)
    g.box(0.55, 2.45, -0.27, -0.22, ZT - 0.03, ZT, "Palette", "pvc_white", skip=("+z",))
    if state != "open":
        return
    ca, cb = 0.25, 1.95
    yc0, yc1 = -D + 0.04, -D + 0.42
    g.box(ca, cb, yc0, yc1, ZF, ZF + 0.12, "Palette", "wood_dark", skip=("-z",))
    g.box(ca, cb, yc0, yc1, ZF + 0.86, ZF + 0.90, "Palette", "wood_dark")
    for x in (ca, cb - 0.04):
        g.box(x, x + 0.04, yc0, yc1, ZF + 0.12, ZF + 0.86, "Palette", "wood_dark")
    g.apanel(ca + 0.04, cb - 0.04, ZF + 0.12, ZF + 0.86, yc0 + 0.01, "Glass", "glass")
    g.apanel(ca + 0.04, cb - 0.04, ZF + 0.14, ZF + 0.80, yc0 + 0.2, "Props", "shelves", u0=0.1, u1=0.6, v0=0.15, v1=0.5)
    fills = ["plastic_yellow", "crate_red", "terracotta", "plastic_yellow", "leaf", "sack"]
    for i in range(6):                                     # sweet jars: contents colour, clear shoulder, red lid
        cx, cy = ca + 0.17 + i * 0.27, (yc0 + yc1) / 2
        g.lathe(cx, cy, [(0.07, ZF + 0.90), (0.072, ZF + 0.92), (0.072, ZF + 1.04)], 8, "Palette", pal=fills[i], cap_top=False)
        g.lathe(cx, cy, [(0.072, ZF + 1.04), (0.072, ZF + 1.12), (0.05, ZF + 1.16)], 8, "Glass", region="glass", cap_top=False)
        g.lathe(cx, cy, [(0.055, ZF + 1.15), (0.055, ZF + 1.19)], 8, "Palette", pal="crate_red")
    for k in range(4):                                     # sachet strings hanging from the lintel
        x = 2.05 + k * 0.2
        g.apanel(x, x + 0.18, ZT - 0.82, ZT - 0.02, -D + 0.06 + 0.02 * k, "Props", "packets", back=True,
                 u0=(k % 2) * 0.5, u1=(k % 2) * 0.5 + 0.5)
    for k in range(2):                                     # stacked plastic crates: open slatted sides read as dark bands
        z0 = ZF + k * 0.28
        col = "crate_blue" if k == 0 else "crate_red"
        g.box(2.15, 2.75, -D + 0.05, -D + 0.45, z0, z0 + 0.04, "Palette", col)
        g.box(2.15, 2.75, -D + 0.05, -D + 0.45, z0 + 0.22, z0 + 0.27, "Palette", col)
        g.box(2.17, 2.73, -D + 0.07, -D + 0.43, z0 + 0.04, z0 + 0.22, "Palette", "ac_dark", skip=("+z", "-z"))
        for x in (2.15, 2.43, 2.71):
            g.box(x, x + 0.04, -D + 0.05, -D + 0.09, z0 + 0.04, z0 + 0.22, "Palette", col)
    g.lathe(2.45, -D + 0.25, [(0.2, ZF + 0.54), (0.24, ZF + 0.66), (0.2, ZF + 0.80), (0.1, ZF + 0.86)], 8, "Palette", pal="sack")


# ------------------------------------------------------------------ sign boards
SW, SH = 3.0, 0.9375


def sign(key, style, seed=3):
    """Shop sign board for a 3 m bay. Back on the wall at y = 0. Flex banners are laced on a steel angle frame 0.14 m off the wall
    and bow a little; painted boards are tin sheet on battens 0.06 m off the wall."""
    g = BGeo(uoff=seed * 0.3, wave=0.0)
    if style == "flex":
        yf = -0.14
        nu, nv = 8, 3
        for i in range(nu):
            for j in range(nv):
                def P(a, b):
                    bow = 0.018 * math.sin(math.pi * a) * math.sin(math.pi * b) + 0.004 * math.sin(a * 17 + seed)
                    return (0.03 + a * (SW - 0.06), yf - bow, 0.03 + b * (SH - 0.06))
                a0, a1, b0, b1 = i / nu, (i + 1) / nu, j / nv, (j + 1) / nv
                g.aquad(P(a0, b0), P(a1, b0), P(a1, b1), P(a0, b1), "Sign", key, ((a0, b0), (a1, b0), (a1, b1), (a0, b1)))
        g.poly([(SW - 0.03, yf + 0.005, 0.03), (0.03, yf + 0.005, 0.03), (0.03, yf + 0.005, SH - 0.03), (SW - 0.03, yf + 0.005, SH - 0.03)],
               "Palette", "pvc_grey")
        f = 0.035
        g.box(0, SW, yf - 0.005, yf + f, 0, f, "Metal")
        g.box(0, SW, yf - 0.005, yf + f, SH - f, SH, "Metal")
        g.box(0, f, yf - 0.005, yf + f, f, SH - f, "Metal")
        g.box(SW - f, SW, yf - 0.005, yf + f, f, SH - f, "Metal")
        for x in (0.25, SW / 2, SW - 0.25):
            for z in (0.12, SH - 0.12):
                g.box(x - 0.02, x + 0.02, yf + f, 0.0, z - 0.02, z + 0.02, "Metal", skip=("+y",))
    else:
        yb = -0.06
        g.box(0, SW, yb - 0.004, yb, 0, SH, "Metal", skip=("-y",))
        g.aquad((0, yb - 0.004, 0), (SW, yb - 0.004, 0), (SW, yb - 0.004, SH), (0, yb - 0.004, SH), "Sign", key)
        for z in (0.1, SH - 0.1):
            g.box(0.05, SW - 0.05, yb, 0.0, z - 0.025, z + 0.025, "Palette", "wood_dark", skip=("+y",))
    return g


def tube_bracket():
    """Two flat-bar arms from the wall holding a 1.2 m tube-light batten, tube facing down and out (lights the sign below)."""
    g = BGeo(wave=0.0)
    for x in (0.08, 1.22):
        g.box(x - 0.04, x + 0.04, -0.005, 0.0, 0.0, 0.16, "Metal", skip=("+y",))        # wall plate
        g.box(x - 0.012, x + 0.012, -0.50, -0.005, 0.10, 0.125, "Metal")                 # arm
        g.tube((x, -0.005, 0.02), (x, -0.30, 0.11), 0.008, "Metal", n=4)                 # strut
    g.box(0.0, 1.30, -0.53, -0.47, 0.065, 0.10, "Palette", "pvc_white")                  # batten
    g.tube((0.04, -0.505, 0.05), (1.26, -0.505, 0.05), 0.013, "Light", n=6)
    for x in (0.04, 1.26):
        g.box(x - 0.015, x + 0.015, -0.525, -0.485, 0.035, 0.068, "Palette", "pvc_white")
    g.polyline_tube([(0.65, 0.0, 0.40), (0.65, -0.20, 0.30), (0.62, -0.45, 0.12), (0.62, -0.5, 0.1)], 0.004, "Palette", n=3,
                    pal="cable_black")
    return g
