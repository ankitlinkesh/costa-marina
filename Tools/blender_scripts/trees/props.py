"""Street props for Project A: parked vehicles, utility poles with wires, bus shelter, hoarding. Same OBJ conventions as the trees (see tree_lib.py):
solidNN_<hex> = plain colour with roughness NN/100. Model frame: +X = front (vehicles) / along the road (spans); Z up; metres, written in cm.
DESIGNED, stylised models."""
import math
import random

from tree_lib import Mesh, add, cross, mul, norm, sub, tube

PAINT = 28   # roughness of body paint (x100)


def rotate_z(m, ang):
    """Rotate a whole mesh about Z (positions and normals)."""
    c, s = math.cos(ang), math.sin(ang)

    def r(v):
        return (v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2])
    for mat, tris in m.groups.items():
        m.groups[mat] = [(tuple(r(p) for p in ps), tuple(r(n) for n in ns), uv) for ps, ns, uv in tris]


def box(m, mat, c, size, yaw=0.0):
    """Axis box (rotated by yaw about Z) with flat face normals; c = centre, size = (x, y, z)."""
    hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
    cs, sn = math.cos(yaw), math.sin(yaw)

    def P(x, y, z):
        return (c[0] + x * cs - y * sn, c[1] + x * sn + y * cs, c[2] + z)

    def N(x, y, z):
        return (x * cs - y * sn, x * sn + y * cs, z)
    faces = [((hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz), (1, 0, 0)),
             ((-hx, hy, -hz), (-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-1, 0, 0)),
             ((hx, hy, -hz), (-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz), (0, 1, 0)),
             ((-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz), (0, -1, 0)),
             ((-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz), (0, 0, 1)),
             ((-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz), (-hx, -hy, -hz), (0, 0, -1))]
    for a, b, cc, d, n in faces:
        m.quad(mat, (P(*a), P(*b), P(*cc), P(*d)), (N(*n),) * 4, ((0, 0), (1, 0), (1, 1), (0, 1)))


def cyl(m, mat, c, axis, r, length, sides=14, caps=True):
    """Cylinder centred at c, along unit `axis`, smooth radial normals, flat caps."""
    a = norm(axis)
    ref = (0.0, 0.0, 1.0) if abs(a[2]) < 0.9 else (1.0, 0.0, 0.0)
    u = norm(cross(ref, a))
    v = cross(a, u)
    p0, p1 = sub(c, mul(a, length / 2)), add(c, mul(a, length / 2))
    for s in range(sides):
        t0, t1 = 2 * math.pi * s / sides, 2 * math.pi * (s + 1) / sides
        d0 = add(mul(u, math.cos(t0)), mul(v, math.sin(t0)))
        d1 = add(mul(u, math.cos(t1)), mul(v, math.sin(t1)))
        m.quad(mat, (add(p0, mul(d0, r)), add(p0, mul(d1, r)), add(p1, mul(d1, r)), add(p1, mul(d0, r))), (d0, d1, d1, d0),
               ((s / sides, 0), ((s + 1) / sides, 0), ((s + 1) / sides, 1), (s / sides, 1)))
        if caps:
            for pc, nn in ((p1, a), (p0, mul(a, -1))):
                m.tri(mat, (pc, add(pc, mul(d0, r)), add(pc, mul(d1, r))), (nn, nn, nn), ((0.5, 0.5), (0, 0), (1, 1)))


def extrude_profile(m, mat, prof, y0, y1, flat_top=False):
    """Side profile (list of (x, z), counter-clockwise seen from +Y... either order works) extruded between y0 and y1: both side faces
    (fan from the centroid) and the connecting strips with outward normals."""
    cx = sum(p[0] for p in prof) / len(prof)
    cz = sum(p[1] for p in prof) / len(prof)
    area = 0.0
    for i in range(len(prof)):
        x0, z0 = prof[i]
        x1, z1 = prof[(i + 1) % len(prof)]
        area += x0 * z1 - x1 * z0
    sgn = 1.0 if area > 0 else -1.0
    for side, y, ny in ((0, y1, 1.0), (1, y0, -1.0)):
        for i in range(len(prof)):
            a, b = prof[i], prof[(i + 1) % len(prof)]
            m.tri(mat, ((a[0], y, a[1]), (b[0], y, b[1]), (cx, y, cz)), ((0, ny, 0),) * 3, ((0, 0), (1, 0), (0.5, 1)))
    for i in range(len(prof)):
        a, b = prof[i], prof[(i + 1) % len(prof)]
        dx, dz = b[0] - a[0], b[1] - a[1]
        l = math.hypot(dx, dz) or 1.0
        n = (dz / l * sgn, 0.0, -dx / l * sgn)
        m.quad(mat, ((a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1])), (n,) * 4, ((0, 0), (1, 0), (1, 1), (0, 1)))


def wheel(m, c, r, w):
    cyl(m, "solid90_1a1a1c", c, (0, 1, 0), r, w, 14)
    cyl(m, "solid40_9a9ea4", (c[0], c[1] + (w / 2 + 0.005) * (1 if c[1] > 0 else -1), c[2]), (0, 1, 0), r * 0.62, 0.02, 12)


def car(kind, hexs):
    m = Mesh()
    body = "solid%d_%s" % (PAINT, hexs)
    glass = "solid6_141a22"
    if kind == "hatch":
        L, W = 3.7, 1.66
        prof = [(-1.85, 0.30), (-1.85, 0.78), (-1.55, 1.05), (-1.1, 1.50), (0.25, 1.52), (0.95, 1.05), (1.80, 0.88), (1.86, 0.55), (1.80, 0.30)]
        cab = (-1.0, 0.45, 1.06, 1.46)
    elif kind == "sedan":
        L, W = 4.4, 1.74
        prof = [(-2.2, 0.32), (-2.2, 0.90), (-1.75, 1.00), (-1.05, 1.42), (0.35, 1.44), (1.15, 1.00), (2.15, 0.86), (2.2, 0.55), (2.1, 0.32)]
        cab = (-0.95, 0.5, 1.02, 1.38)
    else:   # suv
        L, W = 4.5, 1.84
        prof = [(-2.25, 0.38), (-2.25, 1.20), (-2.0, 1.72), (0.6, 1.76), (1.25, 1.22), (2.2, 1.02), (2.25, 0.62), (2.15, 0.38)]
        cab = (-1.7, 0.85, 1.28, 1.68)
    extrude_profile(m, body, prof, -W / 2, W / 2)
    x0, x1, z0, z1 = cab
    for s in (-1, 1):                                                   # side windows
        box(m, glass, (0.5 * (x0 + x1), s * (W / 2 + 0.004), 0.5 * (z0 + z1)), (x1 - x0, 0.01, z1 - z0))
    box(m, glass, (x1 + 0.12, 0, 0.5 * (z0 + z1) - 0.04), (0.02, W - 0.22, z1 - z0 - 0.08), 0)   # windscreen (stands in for the slope)
    box(m, glass, (x0 - 0.1, 0, 0.5 * (z0 + z1) - 0.02), (0.02, W - 0.3, z1 - z0 - 0.12))
    for sx in (-1, 1):
        for sy in (-1, 1):
            wheel(m, (sx * L * 0.33, sy * (W / 2 - 0.1), 0.32), 0.32, 0.22)
    for sy in (-1, 1):
        box(m, "solid10_f6f2d8", (L / 2 - 0.02, sy * (W / 2 - 0.22), 0.74), (0.06, 0.28, 0.12))
        box(m, "solid30_b81c1c", (-L / 2 + 0.02, sy * (W / 2 - 0.22), 0.80), (0.05, 0.28, 0.12))
        box(m, body, (0.7, sy * (W / 2 + 0.07), 1.02), (0.12, 0.1, 0.08))
    box(m, "solid50_2a2d33", (L / 2 - 0.04, 0, 0.42), (0.1, W - 0.4, 0.2))     # bumper
    return m, L


def autorickshaw(hexs="e8c020"):
    m = Mesh()
    body = "solid%d_%s" % (PAINT, hexs)
    black = "solid60_1c1d20"
    extrude_profile(m, body, [(-1.0, 0.45), (-1.0, 1.25), (-0.4, 1.7), (0.55, 1.7), (0.8, 1.3), (1.2, 0.95), (1.25, 0.45)], -0.6, 0.6)
    box(m, black, (-0.3, 0, 1.73), (1.7, 1.28, 0.05))                          # canopy
    box(m, "solid6_141a22", (0.78, 0, 1.3), (0.02, 1.0, 0.45))
    for s in (-1, 1):
        box(m, black, (-0.2, s * 0.61, 1.2), (1.2, 0.02, 0.7))
    wheel(m, (1.1, 0, 0.26), 0.26, 0.12)
    for s in (-1, 1):
        wheel(m, (-0.8, s * 0.64, 0.26), 0.26, 0.13)
    box(m, "solid10_f6f2d8", (1.25, 0, 0.85), (0.04, 0.2, 0.12))
    return m, 2.5


def motorcycle(hexs):
    m = Mesh()
    body = "solid%d_%s" % (PAINT, hexs)
    wheel(m, (0.55, 0, 0.3), 0.3, 0.1)
    wheel(m, (-0.55, 0, 0.3), 0.3, 0.12)
    extrude_profile(m, body, [(-0.55, 0.45), (-0.45, 0.85), (0.05, 0.95), (0.35, 0.88), (0.45, 0.55), (0.0, 0.42)], -0.09, 0.09)
    box(m, "solid60_202226", (-0.25, 0, 0.95), (0.6, 0.2, 0.1))                 # seat
    box(m, "solid50_303338", (0.45, 0, 1.05), (0.06, 0.62, 0.05))               # handlebar
    box(m, "solid10_f6f2d8", (0.62, 0, 0.9), (0.06, 0.14, 0.14))
    cyl(m, "solid40_9a9ea4", (-0.5, 0.13, 0.32), (1, 0, 0), 0.04, 0.5, 8)     # exhaust
    return m, 1.9


def bus(hexs="1f4f9a"):
    m = Mesh()
    body = "solid%d_%s" % (PAINT, hexs)
    white = "solid30_e8e8e2"
    extrude_profile(m, body, [(-5.0, 0.55), (-5.0, 3.1), (4.6, 3.1), (5.0, 2.7), (5.0, 0.7), (4.6, 0.55)], -1.3, 1.3)
    box(m, white, (0, 0, 2.2), (10.02, 2.62, 0.5))
    for s in (-1, 1):
        box(m, "solid6_141a22", (-0.2, s * 1.305, 2.35), (8.6, 0.01, 0.8))
        box(m, "solid50_303338", (3.6, s * 1.305, 1.4), (1.2, 0.01, 1.5))     # door
    box(m, "solid6_141a22", (5.0, 0, 2.25), (0.02, 2.4, 0.9))
    for x in (-3.4, 3.2):
        for s in (-1, 1):
            wheel(m, (x, s * 1.2, 0.5), 0.5, 0.3)
    box(m, "solid10_f6f2d8", (5.0, 0.8, 1.0), (0.05, 0.3, 0.2))
    box(m, "solid10_f6f2d8", (5.0, -0.8, 1.0), (0.05, 0.3, 0.2))
    return m, 10.0


def utility_span(span=34.0, transformer=False):
    """Two concrete poles `span` m apart (x = +/- span/2), a cross-arm each and three sagging wires; a pole-mounted transformer on some."""
    m = Mesh()
    rng = random.Random(int(span * 10))
    conc = "solid90_8a8a84"
    for sx in (-span / 2, span / 2):
        tube(m, conc, [(sx, 0, 0), (sx, 0, 4.5), (sx, 0, 9.0)], [0.15, 0.12, 0.09], sides=8)
        box(m, "solid70_4a4034", (sx, 0, 8.6), (0.12, 1.7, 0.1))
        for y in (-0.7, 0.0, 0.7):
            cyl(m, "solid30_c8d4cc", (sx, y, 8.78), (0, 0, 1), 0.04, 0.16, 6)
    sag = 0.8
    for y in (-0.7, 0.0, 0.7):
        pts = [(-span / 2 + span * i / 10, y, 8.9 - sag * (1 - ((i / 5.0) - 1) ** 2)) for i in range(11)]
        tube(m, "solid80_16171a", pts, [0.012] * 11, sides=4)
    if transformer:
        cyl(m, "solid50_6a6e72", (-span / 2 + 0.38, 0, 7.2), (0, 0, 1), 0.28, 0.8, 10)
        box(m, "solid50_4a4d52", (-span / 2 + 0.32, 0, 6.65), (0.5, 0.5, 0.1))
    return m, span


def bus_shelter():
    m = Mesh()
    steel = "solid45_5a6168"
    for sx in (-1.5, 1.5):
        for sy in (-0.7, 0.7):
            cyl(m, steel, (sx, sy, 1.2), (0, 0, 1), 0.04, 2.4, 6)
    box(m, "solid40_1f6fb0", (0, 0, 2.45), (3.4, 1.7, 0.08))                 # roof
    box(m, "solid6_8aa0a8", (0, -0.69, 1.3), (3.0, 0.02, 1.9))               # glazed back
    box(m, "solid60_48392a", (0, -0.3, 0.45), (2.4, 0.4, 0.06))              # bench
    box(m, "solid40_e8e8e2", (1.75, 0.0, 1.3), (0.04, 0.5, 0.9))             # route board
    rotate_z(m, -math.pi / 2)                                                # open side faces +X (towards the road)
    return m, 3.4


def hoarding():
    m = Mesh()
    for sx in (-2.2, 2.2):
        cyl(m, "solid45_5a6168", (sx, 0, 2.5), (0, 0, 1), 0.07, 5.0, 8)
    box(m, "solid50_3a3d42", (0, 0, 4.6), (6.0, 0.12, 3.0))
    pal = ["d8452a", "2a78c8", "e8b830", "3a9a52", "b83a8a"]
    rng = random.Random(77)
    box(m, "solid40_" + rng.choice(pal), (0, 0.07, 4.6), (5.6, 0.02, 2.6))
    box(m, "solid40_f2f0e6", (-1.2, 0.08, 4.9), (2.0, 0.02, 1.0))
    box(m, "solid40_" + rng.choice(pal), (1.6, 0.08, 4.2), (1.6, 0.02, 1.2))
    rotate_z(m, -math.pi / 2)                                                # the poster faces +X (towards the road)
    return m, 6.0


VEHICLES = [("hatch_white", lambda: car("hatch", "e8e8e4")), ("hatch_red", lambda: car("hatch", "b8242a")), ("sedan_silver", lambda: car("sedan", "a8acb2")),
            ("sedan_blue", lambda: car("sedan", "2a4a8a")), ("suv_grey", lambda: car("suv", "50545a")), ("autorickshaw", lambda: autorickshaw("e8c020")),
            ("motorcycle", lambda: motorcycle("2a2d33")), ("city_bus", lambda: bus("1f4f9a"))]
PROPS = VEHICLES + [("utility_span", lambda: utility_span(34.0, False)), ("utility_span_tx", lambda: utility_span(34.0, True)),
                    ("bus_shelter", bus_shelter), ("hoarding", hoarding)]


# ---------------------------------------------------------------------------------------------------------------------------------------
# Rail: coaches, locomotive, metro car, station platform, elevated metro station. Local +X runs along the track, z = 0 at the rail top.
def _rail_car(L, body_hex, stripe_hex, roof_hex="8a8d90", window_band=True, doors=3, skirt_hex="2a2b2e", H=3.9, W=3.1, floor=1.1):
    m = Mesh()
    body = "solid%d_%s" % (PAINT + 6, body_hex)
    box(m, body, (0, 0, floor + (H - floor - 0.25) / 2), (L, W, H - floor - 0.25))
    extrude_profile(m, "solid55_" + roof_hex, [(-L / 2, H - 0.25), (-L / 2 + 0.15, H), (L / 2 - 0.15, H), (L / 2, H - 0.25)], -W / 2 + 0.25, W / 2 - 0.25)
    box(m, "solid55_" + roof_hex, (0, 0, H - 0.2), (L, W - 0.1, 0.12))
    for s in (-1, 1):
        y = s * (W / 2 + 0.006)
        box(m, "solid40_" + stripe_hex, (0, y, floor + 0.55), (L - 0.1, 0.012, 0.3))
        if window_band:
            n = int((L - 2.0) / 1.5)
            for i in range(n):
                x = -L / 2 + 1.0 + (i + 0.5) * (L - 2.0) / n
                box(m, "solid8_10161e", (x, y, floor + 1.55), (1.0, 0.014, 0.75))
        for d in range(doors):
            x = -L / 2 + (d + 0.5) * L / doors
            box(m, "solid35_" + stripe_hex, (x, y + s * 0.004, floor + 1.05), (1.25, 0.016, 2.0))
            box(m, "solid8_10161e", (x, y + s * 0.008, floor + 1.55), (0.9, 0.016, 0.7))
    box(m, "solid70_" + skirt_hex, (0, 0, floor - 0.25), (L - 0.6, W - 0.5, 0.5))                  # underframe
    for sx in (-1, 1):                                                                           # bogies
        box(m, "solid70_1c1d20", (sx * (L / 2 - 3.0), 0, 0.45), (3.0, 2.4, 0.7))
        for dx in (-0.9, 0.9):
            for sy in (-1, 1):
                cyl(m, "solid45_3a3c40", (sx * (L / 2 - 3.0) + dx, sy * 0.85, 0.46), (0, 1, 0), 0.46, 0.14, 12)
    return m


def _pantograph(m, x, H):
    box(m, "solid50_3a3c40", (x, 0, H + 0.08), (1.6, 1.2, 0.12))
    tube(m, "solid50_2a2c30", [(x - 0.6, 0, H + 0.1), (x + 0.3, 0, H + 0.9), (x - 0.2, 0, H + 1.55)], [0.04, 0.035, 0.03], sides=4)
    box(m, "solid50_2a2c30", (x - 0.2, 0, H + 1.58), (0.1, 1.5, 0.05))


def emu_coach():
    """Chennai suburban EMU coach: cream body, green stripe, wide doors."""
    m = _rail_car(21.0, "e6e0cc", "2f7a48", doors=3)
    _pantograph(m, 6.0, 3.9)
    return m, 21.0


def express_coach():
    """Long-distance coach (blue ICF look): few doors, long window band."""
    m = _rail_car(22.0, "2a4f8c", "c8d0d8", roof_hex="9a9c9e", doors=0)
    for s in (-1, 1):
        for x in (-10.2, 10.2):
            box(m, "solid35_22407a", (x, s * 1.56, 2.15), (0.9, 0.016, 2.0))
    return m, 22.0


def express_loco():
    """Electric locomotive (WAP type): red body, cream band, cabs at both ends."""
    m = Mesh()
    L, W, H = 19.0, 3.05, 4.0
    extrude_profile(m, "solid32_b4202a", [(-L / 2, 1.0), (-L / 2, 2.6), (-L / 2 + 0.7, H - 0.1), (L / 2 - 0.7, H - 0.1), (L / 2, 2.6), (L / 2, 1.0)], -W / 2, W / 2)
    for s in (-1, 1):
        box(m, "solid40_ece4c8", (0, s * (W / 2 + 0.006), 1.75), (L - 0.4, 0.012, 0.45))
        for x in (-L / 2 + 1.4, L / 2 - 1.4):
            box(m, "solid8_10161e", (x, s * (W / 2 + 0.008), 2.9), (1.0, 0.014, 0.7))
        for k in range(5):
            box(m, "solid60_7a1a20", (-3.6 + k * 1.8, s * (W / 2 + 0.008), 2.9), (1.2, 0.014, 0.8))     # louvres
    for sx in (-1, 1):
        box(m, "solid8_10161e", (sx * (L / 2 - 0.32), 0, 3.15), (0.05, 2.3, 0.75))                  # windscreens (stand in for the slope)
        box(m, "solid10_f6f2d8", (sx * (L / 2 + 0.01), 0, 3.75), (0.05, 0.3, 0.2))
        box(m, "solid70_1c1d20", (sx * (L / 2 - 3.4), 0, 0.5), (4.2, 2.5, 0.8))
        for dx in (-1.4, 0.0, 1.4):
            for sy in (-1, 1):
                cyl(m, "solid45_3a3c40", (sx * (L / 2 - 3.4) + dx, sy * 0.85, 0.52), (0, 1, 0), 0.52, 0.14, 12)
    box(m, "solid70_2a2b2e", (0, 0, 0.85), (L - 1.0, W - 0.5, 0.4))
    box(m, "solid55_8a8d90", (0, 0, H - 0.05), (L - 1.6, W - 0.5, 0.1))
    _pantograph(m, -5.0, H)
    _pantograph(m, 5.0, H)
    return m, 19.0


def metro_car():
    """Metro car: stainless body, blue band, four door pairs."""
    m = _rail_car(21.8, "c4c8cc", "1f6fb8", roof_hex="a8acb0", doors=4, H=3.8, W=2.9, floor=1.05)
    return m, 21.8


def station_platform():
    """Platform segment, 24 m along the track: raised slab with a yellow edge line, a steel canopy on columns and benches. Symmetric side to side."""
    m = Mesh()
    L, W = 24.0, 6.0
    box(m, "solid85_8c8a84", (0, 0, 0.1), (L, W, 1.5))                                       # slab (from -0.65 to +0.85)
    for s in (-1, 1):
        box(m, "solid60_e8c020", (0, s * (W / 2 - 0.35), 0.86), (L, 0.18, 0.02))
    for x in (-8.0, 0.0, 8.0):
        cyl(m, "solid45_4a5560", (x, 0, 2.6), (0, 0, 1), 0.11, 3.5, 8)
        box(m, "solid45_4a5560", (x, 0, 4.3), (0.2, 5.6, 0.16))
    extrude_profile(m, "solid50_3f6f8f", [(-L / 2, 4.42), (-L / 2, 4.5), (L / 2, 4.5), (L / 2, 4.42)], -2.9, 2.9)
    box(m, "solid50_355f7c", (0, 0, 4.62), (L, 1.2, 0.2))                                    # raised ridge
    for x in (-5.0, 5.0):
        box(m, "solid60_5a4632", (x, 0.55, 1.3), (1.8, 0.45, 0.08))
        box(m, "solid60_5a4632", (x, -0.55, 1.3), (1.8, 0.45, 0.08))
        box(m, "solid60_3a3c40", (x, 0, 1.08), (1.6, 0.12, 0.44))
    box(m, "solid40_1f4f9a", (11.0, 0, 3.4), (0.12, 2.4, 0.7))                               # name board (blank)
    box(m, "solid40_f2f0e6", (11.0, 0, 3.4), (0.14, 2.1, 0.45))
    return m, 24.0


def metro_station():
    """Elevated metro station segment, 24 m along the track: side platforms, glazed outer walls, a curved roof over both tracks, columns to the ground."""
    m = Mesh()
    L = 24.0
    conc = "solid85_9a9892"
    for s in (-1, 1):
        box(m, conc, (0, s * 6.0, 0.25), (L, 4.2, 1.5))                                      # platform slab beside the track
        box(m, "solid60_e8c020", (0, s * 4.1, 1.01), (L, 0.18, 0.02))
        box(m, "solid10_7fa0b0", (0, s * 8.05, 3.2), (L, 0.1, 4.2))                          # glazed outer wall
        box(m, "solid45_1f6fb8", (0, s * 8.1, 1.3), (L, 0.14, 0.9))                          # blue band
        for x in (-9.0, 0.0, 9.0):
            box(m, conc, (x, s * 6.8, -6.0), (1.1, 1.1, 11.5))                               # column down to the street
        box(m, "solid60_5a4632", (4.0, s * 7.2, 1.45), (2.0, 0.45, 0.08))
    roof = Mesh()                   # the roof profile is drawn across the track, extruded, then turned so it runs along local +X
    extrude_profile(roof, "solid40_b8bec4", [(-8.8, 5.3), (-6.4, 6.5), (-2.7, 7.2), (2.7, 7.2), (6.4, 6.5), (8.8, 5.3), (8.8, 5.15), (6.4, 6.35), (2.7, 7.05), (-2.7, 7.05), (-6.4, 6.35), (-8.8, 5.15)],
                    -L / 2, L / 2)
    rotate_z(roof, math.pi / 2)
    for mat, tris in roof.groups.items():
        m.tri_list(mat).extend(tris)
    return m, 24.0


RAIL = [("emu_coach", emu_coach), ("express_loco", express_loco), ("express_coach", express_coach), ("metro_car", metro_car),
        ("station_platform", station_platform), ("metro_station", metro_station)]
PROPS = PROPS + RAIL
