"""Rooftop pieces: parapet segments, black HDPE water tanks, staircase headroom (mumty), cable-TV dish cluster, clothesline.

Conventions (z = 0 is the roof slab top):
  parapets: outer face flush with the wall face (y = 0); the wall body extends INTO the building (+Y), coping overhangs 30 mm
            on both sides; runs along +X like every other piece.
  free-standing roof pieces: footprint x in [0, W], y in [-D, 0]; their "front" (door, dish face) looks toward -Y.
"""
import math
import random

from mathutils import Matrix

from bp_geom import BGeo, catenary
from bp_pieces_wall import _dish


def parapet(L=3.0, jali=False, seed=1):
    g = BGeo(uoff=seed * 0.71, seed=seed)
    t, H = 0.115, 0.90
    if not jali:
        g.box(0, L, 0, t, -0.05, H, "Paint", skip=("+z", "-z"))
    else:
        g.box(0, L, 0, t, -0.05, 0.40, "Paint", skip=("-z",))
        g.box(0, L, 0, t, 0.62, H, "Paint", skip=("+z",))
        n = int(round(L / 0.25))
        ow = 0.12
        step = L / n
        for i in range(n + 1):
            xa, xb = max(0.0, i * step - (step - ow) / 2), min(L, i * step + (step - ow) / 2)
            if xb > xa:
                g.box(xa, xb, 0, t, 0.40, 0.62, "Paint", skip=("-z", "+z"))
    g.extrude([(-0.03, H), (t + 0.03, H), (t + 0.03, H + 0.05), (t / 2, H + 0.07), (-0.03, H + 0.05)], 0.0, L, "Trim", caps=(True, True))
    return g


def tank(size=1000, stand="platform", seed=1):
    """Black rotomoulded HDPE loft tank (no logo). size 1000 L: 1.10 m dia x 1.20 m; 500 L: 0.88 m x 1.0 m.
    stand: "platform" = two brick piers and a slab (0.35 m); "steel" = MS angle stand 1.2 m high with cross bracing."""
    g = BGeo(uoff=seed * 0.3, seed=seed)
    R, H = (0.55, 1.20) if size == 1000 else (0.44, 1.0)
    Wf = 2 * R + 0.2
    cx, cy = Wf / 2, -Wf / 2
    if stand == "platform":
        zb = 0.35
        for x in (0.1, Wf - 0.33):
            g.box(x, x + 0.23, -Wf + 0.1, -0.1, 0, zb - 0.08, "Paint")
        g.box(0.05, Wf - 0.05, -Wf + 0.05, -0.05, zb - 0.08, zb, "Concrete")
    else:
        zb = 1.2
        a = R * 0.78
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = cx + sx * a, cy + sy * a
                g.box(x - 0.025, x + 0.025, y - 0.025, y + 0.025, 0.0, zb, "Metal")
                g.box(x - 0.06, x + 0.06, y - 0.06, y + 0.06, 0.0, 0.01, "Metal")
        for z in (0.25, zb - 0.04):
            g.box(cx - a, cx + a, cy - a - 0.02, cy - a + 0.02, z, z + 0.04, "Metal")
            g.box(cx - a, cx + a, cy + a - 0.02, cy + a + 0.02, z, z + 0.04, "Metal")
            g.box(cx - a - 0.02, cx - a + 0.02, cy - a, cy + a, z, z + 0.04, "Metal")
            g.box(cx + a - 0.02, cx + a + 0.02, cy - a, cy + a, z, z + 0.04, "Metal")
        for sy in (-1, 1):
            g.tube((cx - a, cy + sy * a, 0.3), (cx + a, cy + sy * a, zb - 0.05), 0.012, "Metal", n=4)
        g.box(cx - a, cx + a, cy - a, cy + a, zb, zb + 0.01, "Metal")
    # tank body: ribbed wall, shoulder, dome, screw lid
    prof = [(R * 0.97, zb), (R, zb + 0.04)]
    nr = 6
    for k in range(nr):
        z0 = zb + 0.04 + (H - 0.30) * k / nr
        prof += [(R, z0 + 0.02), (R - 0.018, z0 + (H - 0.30) / nr * 0.5), (R, z0 + (H - 0.30) / nr - 0.02)]
    top = zb + H
    prof += [(R, top - 0.26), (R * 0.93, top - 0.14), (R * 0.72, top - 0.05), (0.24, top), (0.22, top + 0.01)]
    g.lathe(cx, cy, prof, 18, "Props", region="tank", v_range=(zb, top + 0.01), cap_top=False, cap_bottom=False)
    g.lathe(cx, cy, [(0.22, top + 0.01), (0.20, top + 0.06), (0.19, top + 0.075), (0.0, top + 0.08)], 12, "Props", region="tank",
            v_range=(zb - 0.5, top + 0.1), cap_top=False)
    # plumbing: outlet with a gate valve to the down-pipe, inlet from below, overflow
    py = cy - R * 0.70
    g.tube((cx + R * 0.70, py, zb + 0.08), (cx + R * 0.70, py - 0.25, zb + 0.08), 0.02, "Palette", n=6, pal="pvc_grey")
    g.box(cx + R * 0.70 - 0.035, cx + R * 0.70 + 0.035, py - 0.3, py - 0.22, zb + 0.045, zb + 0.115, "Palette", "brass")
    g.polyline_tube([(cx + R * 0.70, py - 0.3, zb + 0.08), (cx + R * 0.70, py - 0.35, zb + 0.08), (cx + R * 0.70, py - 0.35, 0.02),
                     (Wf - 0.02, py - 0.35, 0.02)], 0.02, "Palette", n=6, pal="pvc_grey")
    g.polyline_tube([(cx - R * 0.55, cy - R * 0.85 + 0.02, top - 0.12), (cx - R * 0.55, cy - R - 0.15, top - 0.12),
                     (cx - R * 0.55, cy - R - 0.18, 0.03)], 0.016, "Palette", n=6, pal="pvc_grey")
    g.polyline_tube([(0.05, -0.02, 0.03), (cx - 0.2, cy + R * 0.5, 0.03), (cx - 0.2, cy + R * 0.5, zb + 0.05)][::-1], 0.016, "Palette",
                    n=6, pal="pvc_black")
    return g


def mumty(with_tank=False, seed=3):
    """Staircase headroom block on the roof: 2.6 m wide x 3.2 m deep x 2.5 m, steel door on the -Y face, jali ventilator on the side.
    with_tank: a 1000 L tank on its roof slab and a welded MS ladder up the side (a very common arrangement)."""
    g = BGeo(uoff=seed * 0.9, seed=seed)
    W, Dm, H = 2.6, 3.2, 2.5
    g.box(0, W, -Dm, 0, -0.05, H, "Paint", skip=("-z", "+z"))
    g.box(-0.12, W + 0.12, -Dm - 0.12, 0.12, H, H + 0.12, "Concrete")
    # door
    x0, x1 = 0.9, 1.85
    yD = -Dm
    with g.xform(Matrix.Translation((0, yD, 0))):
        g.box(x0 - 0.08, x0, -0.04, 0, 0.15, 2.25, "Trim", skip=("+y",))
        g.box(x1, x1 + 0.08, -0.04, 0, 0.15, 2.25, "Trim", skip=("+y",))
        g.box(x0 - 0.08, x1 + 0.08, -0.04, 0, 2.17, 2.25, "Trim", skip=("+y",))
        g.apanel(x0, x1, 0.15, 2.17, -0.012, "Props", "door_steel")
        g.box(x0 - 0.1, x1 + 0.1, -0.35, 0, -0.05, 0.15, "Concrete", skip=("+y", "-z"))
        g.extrude([(0.0, 2.33), (-0.55, 2.36), (-0.55, 2.41), (0.0, 2.45)], x0 - 0.2, x1 + 0.2, "Concrete")
        g.box(x1 - 0.12, x1 - 0.08, -0.04, -0.012, 1.05, 1.11, "Palette", "steel_dark")
    # jali ventilator on the +X side wall
    m = Matrix.Translation((W, -Dm + 0.9, 1.7)) @ Matrix.Rotation(math.pi / 2, 4, "Z")
    with g.xform(m):
        g.apanel(0, 0.6, 0, 0.45, -0.004, "Props", "jali")
        for i in range(6):
            x = i * 0.57 / 5
            g.box(x, x + 0.03, -0.04, -0.004, 0, 0.45, "Concrete", skip=("+y",))
        for j in range(5):
            z = j * 0.42 / 4
            g.box(0, 0.6, -0.04, -0.004, z, z + 0.03, "Concrete", skip=("+y",))
    if with_tank:
        tg = tank(1000, "platform", seed + 10)
        off = Matrix.Translation((W / 2 - 0.65, -Dm / 2 + 0.65, H + 0.12))
        for pts, uvs, slot in tg.polys:
            g.polys.append(([off @ p for p in pts], uvs, slot))
        # MS ladder on the -X side wall
        for y in (-Dm + 0.45, -Dm + 0.85):
            g.box(-0.10, -0.06, y - 0.02, y + 0.02, 0.0, H + 0.9, "Metal")
        for k in range(1, 11):
            z = k * 0.28
            g.box(-0.095, -0.065, -Dm + 0.45, -Dm + 0.85, z - 0.012, z + 0.012, "Metal")
        for y in (-Dm + 0.45, -Dm + 0.85):
            for z in (0.6, 1.9):
                g.box(-0.06, 0.0, y - 0.015, y + 0.015, z, z + 0.03, "Metal", skip=("+x",))
    return g


def dish_cluster(seed=4):
    """Cable-TV / DTH cluster: GI mast on a base plate with two dishes and an old Yagi antenna, cables trailing across the roof."""
    rng = random.Random(seed)
    g = BGeo(wave=0.0)
    mx, my = 0.6, -0.6
    g.box(mx - 0.2, mx + 0.2, my - 0.2, my + 0.2, 0, 0.012, "Palette", "galv_rusty")
    g.tube((mx, my, 0.0), (mx, my, 3.0), 0.025, "Palette", n=8, pal="galvanised")
    for a in (0.3, 2.4, 4.4):
        g.tube((mx, my, 2.2), (mx + 1.1 * math.cos(a), my + 1.1 * math.sin(a), 0.0), 0.0025, "Palette", n=3, pal="galvanised", caps=False)
    for (z, D, yaw) in ((1.1, 0.9, 0.2), (1.9, 0.6, -0.5)):
        g.tube((mx, my, z), (mx + 0.25 * math.sin(yaw), my - 0.25 * math.cos(yaw), z), 0.018, "Palette", n=6, pal="galvanised")
        m = Matrix.Translation((mx + 0.3 * math.sin(yaw), my - 0.3 * math.cos(yaw), z + 0.05)) @ Matrix.Rotation(yaw, 4, "Z") @ \
            Matrix.Rotation(math.radians(-40), 4, "X")
        with g.xform(m):
            _dish(g, D, D * 0.1)
    # Yagi: boom with elements (rusty aluminium)
    m = Matrix.Translation((mx, my, 2.95)) @ Matrix.Rotation(0.7, 4, "Z")
    with g.xform(m):
        g.tube((0, -0.9, 0), (0, 0.6, 0), 0.012, "Palette", n=4, pal="galv_rusty")
        for k in range(9):
            y = -0.85 + k * 0.17
            half = 0.38 - k * 0.025
            g.tube((-half, y, 0), (half, y, 0), 0.005, "Palette", n=3, pal="galv_rusty")
        g.box(-0.05, 0.05, -0.05, 0.05, -0.04, 0.04, "Palette", "pvc_black")
    for k in range(3):
        y_end = -rng.uniform(1.6, 2.0)
        pts = [(mx + 0.02 * k, my - 0.03, 1.0 + 0.4 * k), (mx + 0.02 * k, my - 0.03, 0.02), (mx + 0.4 + 0.1 * k, y_end * 0.5, 0.01),
               (0.05 + 0.08 * k, y_end, 0.01)]
        g.polyline_tube(pts, 0.004, "Palette", n=3, pal="cable_black")
    return g


def clothesline(seed=5):
    """Two GI posts 3.4 m apart with two lines; a saree, a lungi, a shirt and towels drying, folded over the line."""
    rng = random.Random(seed)
    g = BGeo(wave=0.0)
    L = 3.5
    xs = (0.05, L - 0.05)
    for x in xs:
        g.box(x - 0.1, x + 0.1, -0.35, -0.15, 0, 0.12, "Concrete")
        g.tube((x, -0.25, 0.1), (x, -0.25, 1.85), 0.02, "Palette", n=6, pal="galvanised")
        g.tube((x, -0.45, 1.8), (x, -0.05, 1.8), 0.012, "Palette", n=4, pal="galvanised")
    lines = []
    for y in (-0.42, -0.08):
        pts = catenary((xs[0], y, 1.80), (xs[1], y, 1.80), 0.10, 8)
        g.polyline_tube(pts, 0.003, "Palette", n=3, pal="rope")
        lines.append((y, pts))
    items = [(0.25, 1.30, 1.0, "cloth_saree", 0), (1.65, 0.75, 0.85, "cloth_lungi", 0), (2.55, 0.55, 0.6, "cloth_shirt", 0),
             (0.35, 0.6, 0.55, "cloth_towel", 1), (1.2, 0.5, 0.5, "cloth_towel", 1), (2.1, 1.0, 0.8, "cloth_lungi", 1)]
    for x0, w, drop, reg, li in items:
        y = lines[li][0]
        sag_at = lambda x: 1.80 - 0.10 * 4 * ((x - xs[0]) / (xs[1] - xs[0])) * (1 - (x - xs[0]) / (xs[1] - xs[0]))
        nu = 4
        ph = rng.uniform(0, 6)
        for side in (-1, 1):                                   # both halves of the folded cloth, each double sided
            for i in range(nu):
                xa, xb = x0 + w * i / nu, x0 + w * (i + 1) / nu
                wa = 0.012 * math.sin(ph + i * 1.7)
                wb = 0.012 * math.sin(ph + (i + 1) * 1.7)
                za, zb = sag_at(xa), sag_at(xb)
                dz = drop * (1.0 if side < 0 else 0.8)
                ya, yb = y + side * (0.012 + abs(wa)), y + side * (0.012 + abs(wb))
                yla, ylb = y + side * (0.03 + wa * 2), y + side * (0.03 + wb * 2)
                q = [(xa, yla, za - dz), (xb, ylb, zb - dz), (xb, yb, zb), (xa, ya, za)]
                uv = [(i / nu, 0.0), ((i + 1) / nu, 0.0), ((i + 1) / nu, dz / 1.0), (i / nu, dz / 1.0)]
                if side > 0:
                    q, uv = q[::-1], uv[::-1]
                g.poly(q, "Props", reg, uvs=uv)
                g.poly(q[::-1], "Props", reg, uvs=uv[::-1])
    return g
