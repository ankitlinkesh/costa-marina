"""Wall-mounted services and entrance pieces: split-AC outdoor unit (plain and caged), drainpipe segments, meter cluster,
wall DTH dish, entrance canopy with door, entrance steps with a two-wheeler ramp.

Convention: origin on the wall face (y = 0) at the bottom-left of the piece; +X along the wall; depth toward -Y (street).
"""
import math

from mathutils import Matrix

from bp_geom import BGeo


def ac_unit(caged=False):
    """Split-AC condenser (0.80 x 0.55 x 0.28 m) on welded L-brackets; insulated pipe pair to the wall, drain hose down."""
    g = BGeo(wave=0.0)
    x0, x1 = 0.05, 0.85
    y0, y1 = -0.36, -0.08
    zb, zt = 0.42, 0.97
    g.aquad((x0, y0, zb), (x1, y0, zb), (x1, y0, zt), (x0, y0, zt), "Props", "ac_front")
    g.aquad((x1, y0, zb), (x1, y1, zb), (x1, y1, zt), (x1, y0, zt), "Props", "ac_side")
    g.aquad((x0, y1, zb), (x0, y0, zb), (x0, y0, zt), (x0, y1, zt), "Props", "ac_side")
    g.poly([(x0, y0, zt), (x1, y0, zt), (x1, y1, zt), (x0, y1, zt)], "Palette", "ac_white")
    g.poly([(x0, y1, zb), (x1, y1, zb), (x1, y0, zb), (x0, y0, zb)], "Palette", "ac_white")
    g.poly([(x1, y1, zb), (x0, y1, zb), (x0, y1, zt), (x1, y1, zt)], "Palette", "ac_dark")
    for x in (0.12, 0.70):                                                  # feet
        g.box(x, x + 0.08, y0 + 0.02, y1 - 0.02, zb - 0.025, zb, "Palette", "ac_dark")
    for x in (0.10, 0.76):                                                  # L brackets: arm, upright on the wall, strut
        g.box(x, x + 0.04, -0.44, 0.0, zb - 0.065, zb - 0.025, "Metal", skip=("+y",))
        g.box(x, x + 0.04, -0.005, 0.0, 0.05, zb - 0.025, "Metal", skip=("+y",))
        g.tube((x + 0.02, -0.01, 0.08), (x + 0.02, -0.40, zb - 0.07), 0.012, "Metal", n=4)
    # service valves on the right side, insulated pipe pair running to the wall and in
    g.box(x1, x1 + 0.03, -0.20, -0.12, zb + 0.06, zb + 0.16, "Palette", "steel_dark")
    pts = [(x1 + 0.03, -0.16, zb + 0.11), (x1 + 0.10, -0.16, zb + 0.11), (x1 + 0.12, -0.10, zb + 0.18), (x1 + 0.12, -0.06, zb + 0.70),
           (x1 + 0.12, -0.03, zb + 0.78), (x1 + 0.12, 0.0, zb + 0.80)]
    g.polyline_tube(pts, 0.022, "Palette", n=6, pal="tape_white")
    for z in (zb + 0.35, zb + 0.6):
        g.box(x1 + 0.09, x1 + 0.15, -0.09, 0.0, z - 0.01, z + 0.01, "Palette", "pvc_white", skip=("+y",))
    g.polyline_tube([(0.75, -0.2, zb - 0.02), (0.76, -0.2, zb - 0.2), (0.8, -0.18, 0.12), (0.83, -0.2, 0.0)], 0.007, "Palette", n=4,
                    pal="pvc_black")
    if caged:                                                               # anti-theft MS cage around the condenser
        cx0, cx1, cy0, zc0, zc1 = x0 - 0.04, x1 + 0.04, y0 - 0.05, zb - 0.025, zt + 0.06
        t = 0.02
        for xa in (cx0, cx1 - t):
            g.box(xa, xa + t, cy0, cy0 + t, zc0, zc1, "Metal")
            g.box(xa, xa + t, -0.03, -0.01, zc0, zc1, "Metal")
            g.box(xa, xa + t, cy0 + t, -0.03, zc1 - t, zc1, "Metal")
        g.box(cx0, cx1, cy0, cy0 + t, zc1 - t, zc1, "Metal")
        g.box(cx0, cx1, cy0, cy0 + t, zc0, zc0 + t, "Metal")
        g.box(cx0, cx1, -0.03, -0.01, zc1 - t, zc1, "Metal")
        n = 9
        for i in range(1, n):
            x = cx0 + (cx1 - cx0) * i / n
            g.box(x - 0.006, x + 0.006, cy0 + 0.004, cy0 + 0.016, zc0 + t, zc1 - t, "Metal")
            g.box(x - 0.006, x + 0.006, cy0 + t, -0.03, zc1 - 0.016, zc1 - 0.004, "Metal")
        for xa in (cx0 + 0.004, cx1 - 0.016):
            for k in range(1, 4):
                y = cy0 + k * (-0.03 - cy0) / 4
                g.box(xa, xa + 0.012, y - 0.006, y + 0.006, zc0 + t, zc1 - t, "Metal")
    return g


R_PIPE = 0.055
Y_PIPE = -0.085


def _clamp(g, z):
    g.box(-R_PIPE - 0.012, R_PIPE + 0.012, Y_PIPE - R_PIPE - 0.006, Y_PIPE - R_PIPE + 0.004, z - 0.012, z + 0.012, "Palette", "galvanised")
    for s in (-1, 1):
        x = s * (R_PIPE + 0.006)
        g.box(x - 0.006, x + 0.006, Y_PIPE - R_PIPE, 0.0, z - 0.012, z + 0.012, "Palette", "galvanised", skip=("+y",))


def drainpipe(kind="straight", L=3.2):
    """110 mm PVC rainwater pipe 85 mm off the wall. The pipe axis is at x = 0.07 (origin at the left of the clamp plates).
    straight: one storey (3.2 m), socket at the top; top: roof outlet through the parapet with a 45 degree offset (0.9 m);
    shoe: bottom bend that throws water onto the street, with a stained splash pad (0.6 m)."""
    g = BGeo(wave=0.0)
    cx = R_PIPE + 0.018
    with g.xform(Matrix.Translation((cx, 0, 0))):
        if kind == "straight":
            g.tube((0, Y_PIPE, 0), (0, Y_PIPE, L - 0.12), R_PIPE, "Palette", n=10, pal="pvc_grey", caps=False)
            g.tube((0, Y_PIPE, L - 0.12), (0, Y_PIPE, L), R_PIPE + 0.008, "Palette", n=10, pal="pvc_grey", caps=False)
            for z in (0.5, L - 0.45):
                _clamp(g, z)
        elif kind == "top":
            pts = [(0, Y_PIPE, 0.0), (0, Y_PIPE, 0.35), (0, Y_PIPE - 0.10, 0.48), (0, Y_PIPE - 0.10, 0.62), (0, -0.04, 0.72), (0, 0.0, 0.74)]
            for a, b in zip(pts[:-1], pts[1:]):
                g.tube(a, b, R_PIPE, "Palette", n=10, pal="pvc_grey", caps=False)
            g.tube((0, 0.0, 0.74), (0, -0.012, 0.74), R_PIPE + 0.03, "Palette", n=10, pal="pvc_grey")
            _clamp(g, 0.2)
        else:
            pts = [(0, Y_PIPE, 0.6), (0, Y_PIPE, 0.18), (0, Y_PIPE - 0.06, 0.10), (0, Y_PIPE - 0.25, 0.07)]
            for a, b in zip(pts[:-1], pts[1:]):
                g.tube(a, b, R_PIPE, "Palette", n=10, pal="pvc_grey", caps=False)
            g.poly([(-0.18, -0.15, 0.004), (0.18, -0.15, 0.004), (0.18, -0.55, 0.004), (-0.18, -0.55, 0.004)], "Palette", "mud")
            g.poly([(-0.25, -0.0, 0.002), (0.25, -0.0, 0.002), (0.25, -0.15, 0.002), (-0.25, -0.15, 0.002)], "Palette", "mud")
    return g


def meter_cluster():
    """Meter board: three meter boxes, MCB boxes and a main switch on a plywood board, with service cables climbing to the
    overhead line. z = 0 is the bottom of the board (mount at about 1.3 m)."""
    g = BGeo(wave=0.0)
    g.box(0, 1.0, -0.02, 0, 0, 0.75, "Palette", "wood_dark", skip=("+y",))
    for i in range(3):
        x = 0.06 + i * 0.30
        g.box(x, x + 0.24, -0.15, -0.02, 0.30, 0.68, "Palette", "galvanised", skip=("+y", "-y"))
        g.aquad((x, -0.15, 0.30), (x + 0.24, -0.15, 0.30), (x + 0.24, -0.15, 0.68), (x, -0.15, 0.68), "Props", "meter")
        g.box(x - 0.01, x + 0.25, -0.17, -0.02, 0.68, 0.70, "Palette", "galvanised")       # little rain lip
    g.box(0.06, 0.36, -0.10, -0.02, 0.05, 0.24, "Metal", skip=("+y",))                     # main switch (painted steel)
    g.box(0.33, 0.37, -0.12, -0.10, 0.12, 0.20, "Palette", "steel_dark")
    for i in range(2):
        x = 0.45 + i * 0.25
        g.box(x, x + 0.2, -0.09, -0.02, 0.06, 0.24, "Palette", "mcb_white", skip=("+y",))
        g.box(x + 0.03, x + 0.17, -0.095, -0.09, 0.13, 0.17, "Palette", "ac_dark")
    for k, xx in enumerate((0.12, 0.18, 0.42, 0.48, 0.72)):                              # cables up out of the boxes
        jit = 0.02 * math.sin(k * 2.1)
        pts = [(xx, -0.08, 0.70), (xx + jit, -0.06, 0.85), (0.45 + k * 0.03 + jit, -0.05, 1.3), (0.48 + k * 0.025, -0.04, 1.9)]
        g.polyline_tube(pts, 0.007, "Palette", n=4, pal="cable_black")
    g.polyline_tube([(0.95, -0.05, 0.4), (1.05, -0.08, 0.3), (1.08, -0.05, 0.1), (1.02, -0.03, 0.0)], 0.008, "Palette", n=4, pal="cable_black")
    g.polyline_tube([(0.2, -0.06, 0.05), (0.25, -0.06, -0.0)], 0.01, "Palette", n=4, pal="pvc_grey")
    return g


def _dish(g, D, depth, slot_back="dish_white"):
    """Offset-fed DTH dish in a local frame: rim in the XZ plane, concave side toward -Y."""
    R = D / 2
    prof = [(R * k / 4, -depth * (1 - (k / 4) ** 2)) for k in range(5)]
    n = 12
    for i in range(4):
        (ra, ya), (rb, yb) = prof[i], prof[i + 1]
        for k in range(n):
            a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            P = lambda r, y, a: (r * math.cos(a), y, r * math.sin(a))
            q = [P(ra, ya, a0), P(ra, ya, a1), P(rb, yb, a1), P(rb, yb, a0)]
            uv = [(0.5 + ra / D * math.cos(a0), 0.5 + ra / D * math.sin(a0)), (0.5 + ra / D * math.cos(a1), 0.5 + ra / D * math.sin(a1)),
                  (0.5 + rb / D * math.cos(a1), 0.5 + rb / D * math.sin(a1)), (0.5 + rb / D * math.cos(a0), 0.5 + rb / D * math.sin(a0))]
            if ra < 1e-6:
                q, uv = [q[0], q[2], q[3]], [uv[0], uv[2], uv[3]]
            g.poly(list(reversed(q)), "Props", "dish", uvs=list(reversed(uv)))
            qb = [(x, y + 0.006, z) for x, y, z in q]
            g.poly(qb, "Palette", slot_back)
    # feed arm and LNB
    g.tube((0, 0.0, -R * 0.85), (0, -R * 1.1, -R * 0.15), 0.012, "Palette", n=4, pal="dish_white")
    g.box(-0.03, 0.03, -R * 1.2, -R * 1.05, -R * 0.2, -R * 0.05, "Palette", "ac_dark")


def wall_dish():
    """0.6 m DTH dish on a wall bracket (no logo), cable down the wall."""
    g = BGeo(wave=0.0)
    g.box(0.05, 0.25, -0.01, 0, 0.0, 0.25, "Metal", skip=("+y",))
    g.tube((0.15, -0.01, 0.12), (0.15, -0.30, 0.20), 0.02, "Metal", n=6)
    g.tube((0.15, -0.30, 0.10), (0.15, -0.30, 0.40), 0.02, "Metal", n=6)
    m = Matrix.Translation((0.15, -0.36, 0.55)) @ Matrix.Rotation(math.radians(-35), 4, "X")
    with g.xform(m):
        _dish(g, 0.6, 0.06)
    g.polyline_tube([(0.15, -0.3, 0.12), (0.2, -0.05, 0.05), (0.22, -0.02, 0.0)], 0.004, "Palette", n=3, pal="cable_black")
    return g


def entrance_canopy(region="door_steel"):
    """Door (1.0 x 2.1 m) with frame, and a 1.6 x 0.8 m RCC canopy on two corbels above it. z = 0 is the door threshold."""
    g = BGeo(uoff=0.9, seed=7)
    x0, x1 = 0.30, 1.30
    g.box(x0 - 0.1, x0, -0.05, 0, 0, 2.18, "Trim", skip=("+y",))
    g.box(x1, x1 + 0.1, -0.05, 0, 0, 2.18, "Trim", skip=("+y",))
    g.box(x0 - 0.1, x1 + 0.1, -0.05, 0, 2.1, 2.18, "Trim", skip=("+y", "+z"))
    g.apanel(x0, x1, 0.0, 2.1, -0.015, "Props", region)
    g.box(x1 - 0.13, x1 - 0.09, -0.04, -0.015, 1.0, 1.06, "Palette", "steel_dark")
    g.box(x0, x1, -0.05, -0.015, 0.0, 0.02, "Palette", "granite_grey")
    zc = 2.30
    g.extrude([(0.0, zc), (-0.80, zc + 0.04), (-0.80, zc + 0.10), (0.0, zc + 0.14)], 0.0, 1.6, "Concrete")
    for x in (0.02, 1.43):
        g.extrude([(0.0, zc - 0.35), (0.0, zc), (-0.35, zc)], x, x + 0.15, "Paint")
    g.box(0.75, 0.85, -0.82, -0.72, zc + 0.04, zc + 0.08, "Palette", "pvc_grey")            # spout
    return g


def entrance_steps():
    """Three 150 mm steps (1.4 m wide) up to a 0.45 m plinth landing, and a 0.9 m concrete ramp for two-wheelers beside them."""
    g = BGeo(uoff=1.7, seed=8)
    sw, rise, tread = 1.4, 0.15, 0.30
    g.box(0, 2.4, -0.30, 0, -0.1, 0.45, "Concrete", skip=("+y", "-z"))                     # landing
    for k in range(2):
        y1 = -0.30 - k * tread
        g.box(0, sw, y1 - tread, y1, -0.1, 0.45 - (k + 1) * rise, "Concrete", skip=("+y", "-z"))
    for k in range(3):
        z, y = 0.45 - k * rise, -0.30 - k * tread
        g.box(0.0, sw, y, y + 0.03, z - 0.02, z + 0.002, "Palette", "granite_grey")           # worn nosings
    # ramp: a wedge from the landing down to the road
    rx0, rx1, L = 1.5, 2.4, 1.5
    g.poly([(rx0, -0.30, 0.45), (rx0, -0.30 - L, 0.0), (rx1, -0.30 - L, 0.0), (rx1, -0.30, 0.45)][::-1], "Concrete")
    g.poly([(rx0, -0.30, -0.1), (rx0, -0.30 - L, -0.1), (rx0, -0.30 - L, 0.0), (rx0, -0.30, 0.45)], "Concrete")
    g.poly([(rx1, -0.30, -0.1), (rx1, -0.30, 0.45), (rx1, -0.30 - L, 0.0), (rx1, -0.30 - L, -0.1)], "Concrete")
    g.poly([(rx0, -0.30 - L, -0.1), (rx1, -0.30 - L, -0.1), (rx1, -0.30 - L, 0.0), (rx0, -0.30 - L, 0.0)], "Concrete")
    g.box(1.4, 1.5, -1.2, 0.0, -0.1, 0.45, "Concrete", skip=("+y", "-z"))
    # MS hand rail on the open side of the steps
    g.box(-0.05, -0.01, -0.17, -0.13, 0.45, 1.35, "Metal")
    g.box(-0.05, -0.01, -0.87, -0.83, 0.15, 1.05, "Metal")
    g.tube((-0.03, -0.12, 1.37), (-0.03, -0.88, 1.07), 0.02, "Metal", n=6)
    return g
