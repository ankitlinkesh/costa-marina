"""Element 5 landmark: Senate House, University of Madras (R. F. Chisholm, 1874-79), Indo-Saracenic / Byzantine.

Designed from the reference photos (reference/05_landmarks/senate_*), sized to the real OSM footprint (way 23894473:
93.5 x 31.5 m, long axis at 79.4 deg, i.e. roughly north-south) on the campus plot (element 6's landmark plot).

Building local frame: X along the long axis (towards the north end), Y across, front (Kamarajar Salai side, east) = -Y,
z = 0 at ground level (plinth top at +0.75).
    hall           X -32.75..32.75, Y +-8.75: brick walls to 17.5 m, clerestory arched windows, white cornice, merlon
                   parapet, Mangalore-tile pitched roof (ridge 23 m), gable ends above the pavilions
    loggias        both long sides, X +-25.75, Y 8.75..15.75: ground arcade of 10 horseshoe arches with attached granite
                   colonettes, white cornice and merlons at 9.2 m, flat roof
    towers         four, at the hall corners (7 x 7 m): brick shafts to 27 m with white string courses, a jharokha
                   balcony on the outer face, belfry stage with a polychrome horseshoe arch and triple lancets on each
                   face, white drum and an onion dome in chevron-glazed tiles (top ~ 41 m)
    end pavilions  X 32.75..43.55 (both ends), two storeys: three giant horseshoe arches above with striped recesses and
                   voussoirs, a single-storey arcaded porch in front, octagonal corner turrets with open belvederes and
                   small onion domes
Site: lawn over element 6's Senate House plot, a cement walk round the plinth, clipped hedges, a white precast fence,
trees from element 7's sources.
"""
import math
import random
import re

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt

NAME = "Senate House"
HX, HY = 46.75, 15.75          # footprint half sizes (long, across)
PL = 0.75                      # plinth height


def _footprint(X):
    rec = [w for w in X.osm["Senate House"] if w["layer"] == "buildings" and w["props"].get("osm_id") == 23894473][0]
    nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", rec["wkt"])]
    pts = np.array(nums).reshape(-1, 2)[:-1]
    c = pts.mean(0)
    e = pts[2] - pts[1]                      # long edge (93.5 m)
    ang = math.atan2(e[1], e[0])
    return c, ang


def build(X):
    E = X.E
    rnd = random.Random(1879)
    C = X.coll("LM_SenateHouse", X.C_LM)
    Cv = X.coll("LM_SenateHouse_planting", C)
    (cx, cy), ang = _footprint(X)
    Rm = Matrix.Rotation(ang, 4, "Z")

    def W(lx, ly):
        v = Rm @ Vector((lx, ly, 0))
        return cx + v.x, cy + v.y
    zg = min(float(E.L.zat(*W(sx * HX, sy * HY))) for sx in (-1, 1) for sy in (-1, 1)) - 0.05

    M = {
        "brick": E.brick("M5_SH_Brick", (1.0, 0.66, 0.52), 1.5),
        "stucco": E.L.plaster_material("M5_SH_Stucco", "paint", peel_amt=0.03, mould=1.0),
        "vred": E.flat("M5_SH_VoussoirRed", (0.62, 0.24, 0.15), 0.7, noise_dirt=0.5),
        "vwhite": E.flat("M5_SH_VoussoirWhite", (0.86, 0.84, 0.78), 0.7, noise_dirt=0.5),
        "stripe": E.stripes_material("M5_SH_Stripes", (0.80, 0.36, 0.17), (0.88, 0.74, 0.52)),
        "dome": E.chevron_tiles("M5_SH_DomeTiles", [(0.85, 0.47, 0.26), (0.92, 0.90, 0.84), (0.62, 0.22, 0.14)]),
        "roof": E.roof_tiles("M5_SH_RoofTiles"),
        "win": E.window_material("M5_SH_Window"),
        "dark": E.flat("M5_SH_Interior", (0.05, 0.045, 0.04), 0.9),
        "gran": E.granite("M5_SH_Granite", (0.55, 0.54, 0.51), block=(1.2, 0.6), streaks=0.4),
        "brass": E.flat("M5_SH_Finial", (0.60, 0.46, 0.22), 0.35, 1.0),
        "lawn": E.lawn("M5_SH_Lawn"),
        "walk": E.textured("M5_SH_Walk", "concrete_floor_worn_001", 3.0, (0.86, 0.84, 0.80), ao_grime=0.5),
        "fence": E.flat("M5_SH_Fence", (0.90, 0.90, 0.88), 0.5, noise_dirt=0.4),
        "fblue": E.flat("M5_SH_FenceKerb", (0.20, 0.36, 0.62), 0.6, noise_dirt=0.4),
    }
    g = E.G()
    T = 0.9                                   # wall thickness

    # ------------------------------------------------------------------ plinth
    g.box(-HX - 0.3, HX + 0.3, -HY - 0.3, HY + 0.3, -0.6, PL, "gran")

    def facade(o, u):
        return E.Fa(o, u)

    def wall(fa, ua, ub, z0, z1, bays, t=T):
        """bays: list of (ua, ub, loop or None, kind, depth, back_mat, rev_mat)"""
        u = ua
        for b_ in bays:
            if b_[0] > u + 1e-6:
                E.bay(g, fa, u, b_[0], z0, z1, t, "brick")
            E.bay(g, fa, b_[0], b_[1], z0, z1, t, "brick", loop=b_[2], kind=b_[3], depth=b_[4], back_mat=b_[5],
                  rev_mat=b_[6])
            u = b_[1]
        if ub > u + 1e-6:
            E.bay(g, fa, u, ub, z0, z1, t, "brick")

    def arched_windows(fa, ua, ub, z0, z1, n, w, zb, zs, kind="window", depth=0.35, back="win", rev="stucco",
                       vous=False, hood=True):
        pitch = (ub - ua) / n
        bays = []
        for k in range(n):
            cu = ua + pitch * (k + 0.5)
            lp = E.horseshoe(cu, w, zb, zs, alpha=0.22, point=0.12)
            bays.append((cu - pitch / 2, cu + pitch / 2, lp, kind, depth, back, rev))
        wall(fa, ua, ub, z0, z1, bays)
        for k in range(n):
            cu = ua + pitch * (k + 0.5)
            if vous:
                E.voussoirs(g, fa, cu, w, zs, ["vred", "vwhite"], alpha=0.22, point=0.12, width=0.42, n=15)
            elif hood:
                E.voussoirs(g, fa, cu, w + 0.06, zs, ["stucco"], alpha=0.22, point=0.12, width=0.16, n=15, proud=0.07)
            E.band(g, fa, cu - w / 2 - 0.15, cu + w / 2 + 0.15, zb - 0.16, zb, 0.10, "stucco")   # sill

    def cornice(fa, ua, ub, z, mer=True):
        E.band(g, fa, ua - 0.25, ub + 0.25, z, z + 0.22, 0.32, "stucco")
        E.band(g, fa, ua - 0.15, ub + 0.15, z + 0.22, z + 0.55, 0.20, "stucco")
        E.band(g, fa, ua - 0.25, ub + 0.25, z + 0.55, z + 0.68, 0.30, "stucco")
        if mer:
            E.merlons(g, fa, ua - 0.2, ub + 0.2, z + 0.68, "stucco")

    def string(fa, ua, ub, z, h=0.22, proud=0.10):
        E.band(g, fa, ua, ub, z, z + h, proud, "stucco")

    # ------------------------------------------------------------------ hall (X -32.75..32.75, Y +-8.75)
    HXh, HYh, Hz = 32.75, 8.75, 17.5
    for sy in (-1, 1):
        fa = facade((0, sy * HYh), (1, 0) if sy < 0 else (-1, 0))
        # facade frame: front (-Y) u = +X ; back (+Y) u = -X
        u0, u1 = -HXh, HXh
        # below the loggia roof: doors behind the arcade (dark recesses)
        doors = []
        for k in range(10):
            cu = -25.75 + 5.15 * (k + 0.5)
            doors.append((cu - 1.2, cu + 1.2, E.horseshoe(cu, 1.9, PL, 4.6, alpha=0.2, point=0.1), "recess", 0.5,
                          "dark", "stucco"))
        wall(fa, u0, u1, PL, 9.2, doors)
        arched_windows(fa, -25.75, 25.75, 9.2, Hz, 8, 2.0, 10.6, 13.6)
        wall(fa, u0, -25.75, 9.2, Hz, [])
        wall(fa, 25.75, u1, 9.2, Hz, [])
        cornice(fa, u0, u1, Hz)
    # hall gable ends (above the pavilion roofs) with a rose window
    for sx in (-1, 1):
        fa = facade((sx * HXh, 0), (0, sx))
        ridge = 23.0
        prof = [(-HYh - 0.6, 18.0), (HYh + 0.6, 18.0), (0, ridge)]
        lo = [fa.p(u, z, 0.0) for u, z in prof]
        hi = [fa.p(u, z, -T) for u, z in prof]
        g.face(lo, "brick")
        g.face(list(reversed(hi)), "brick")
        wall(fa, -HYh, HYh, 15.4, 18.0, [])
        rose = [(1.1 * math.cos(2 * math.pi * k / 24), 20.0 + 1.1 * math.sin(2 * math.pi * k / 24)) for k in range(24)]
        g.face([fa.p(u, z, 0.03) for u, z in rose], "win")
        ring_o = [(1.45 * math.cos(2 * math.pi * k / 24), 20.0 + 1.45 * math.sin(2 * math.pi * k / 24)) for k in range(24)]
        for k in range(24):
            j = (k + 1) % 24
            g.face([fa.p(*ring_o[k], 0.08), fa.p(*ring_o[j], 0.08), fa.p(*rose[j], 0.08), fa.p(*rose[k], 0.08)], "stucco")
    # roof (Mangalore tiles), eaves overhanging the cornice line inside the merlons
    for sy in (-1, 1):
        a = (-HXh - 0.4, sy * (HYh + 0.3), 18.05)
        b_ = (HXh + 0.4, sy * (HYh + 0.3), 18.05)
        c_ = (HXh + 0.4, 0.0, 23.1)
        d_ = (-HXh - 0.4, 0.0, 23.1)
        q = [a, b_, c_, d_] if sy < 0 else [b_, a, d_, c_]
        g.face(q, "roof")
    g.box(-HXh - 0.4, HXh + 0.4, -0.18, 0.18, 22.95, 23.3, "roof")      # ridge capping
    g.box(-HXh, HXh, -HYh, HYh, PL, PL + 0.05, "gran")                   # (hall floor, hidden)

    # ------------------------------------------------------------------ loggias (arcades) both long sides
    for sy in (-1, 1):
        fa = facade((0, sy * HY), (1, 0) if sy < 0 else (-1, 0))
        bays = []
        for k in range(10):
            cu = -25.75 + 5.15 * (k + 0.5)
            bays.append((cu - 2.575, cu + 2.575, E.horseshoe(cu, 4.0, PL, 5.6, alpha=0.28, point=0.12), "through", None,
                         None, "brick"))
        wall(fa, -25.75, 25.75, PL, 9.2, bays)
        for k in range(10):
            cu = -25.75 + 5.15 * (k + 0.5)
            E.voussoirs(g, fa, cu, 4.0, 5.6, ["vred", "vwhite"], alpha=0.28, point=0.12, width=0.38, n=17)
        for k in range(11):
            cu = -25.75 + 5.15 * k
            if k in (0, 10):
                continue
            for du in (-0.36, 0.36):
                p = fa.p(cu + du, 0, 0.18)
                g.cyl(p[0], p[1], PL, PL + 0.35, 0.22, "gran", n=12)
                g.cyl(p[0], p[1], PL + 0.35, 5.25, 0.15, "gran", n=12)
                g.cyl(p[0], p[1], 5.25, 5.6, 0.15, "stucco", n=12, r1=0.24)
        string(fa, -25.75, 25.75, PL, 0.3, 0.12)
        cornice(fa, -25.75, 25.75, 9.2)
        # roof slab of the loggia
        y0, y1 = sorted((sy * HY, sy * HYh))
        g.box(-25.75, 25.75, y0, y1, 9.1, 9.25, "gran")
        g.box(-25.75, 25.75, y0, y1, PL, PL + 0.04, "gran")

    # ------------------------------------------------------------------ towers (four)
    def tower(tx, ty, outward):
        s = 3.5
        x0, x1, y0, y1 = tx - s, tx + s, ty - s, ty + s
        faces = [((tx, y0), (1, 0)), ((x1, ty), (0, 1)), ((tx, y1), (-1, 0)), ((x0, ty), (0, -1))]
        for (o, u) in faces:
            fa = facade(o, u)
            # shaft with slit windows
            bays = [(-0.55, 0.55, E.horseshoe(0.0, 0.7, 10.0, 12.0, alpha=0.2, point=0.15), "window", 0.3, "win",
                     "stucco")]
            wall(fa, -s, s, PL, 15.4, bays)
            bays = [(-0.9, 0.9, E.horseshoe(0.0, 1.1, 21.0, 23.4, alpha=0.2, point=0.15), "window", 0.3, "win",
                     "stucco")]
            wall(fa, -s, s, 15.4, 27.0, bays)
            for z in (7.6, 15.4, 27.0):
                string(fa, -s - 0.1, s + 0.1, z, 0.28, 0.14)
            # belfry stage: giant horseshoe arch with voussoirs + triple lancets
            lp = E.horseshoe(0.0, 4.2, 27.4, 30.0, alpha=0.30, point=0.10)
            wall(fa, -s, s, 27.0, 34.0, [(-2.6, 2.6, lp, "recess", 0.6, "brick", "stucco")])
            E.voussoirs(g, fa, 0.0, 4.2, 30.0, ["vred", "vwhite", "vred", "vwhite", "vred"], alpha=0.30, point=0.10,
                        width=0.55, n=21, proud=0.06)
            for du in (-1.2, 0.0, 1.2):
                lan = E.horseshoe(du, 0.78, 27.7, 31.0, alpha=0.15, point=0.25, n=12)
                g.face([fa.p(u, z, -0.55) for u, z in lan], "win")
            # clock / roundel either side (as in the photos)
            for du in (-2.85, 2.85):
                rr = [(du + 0.32 * math.cos(2 * math.pi * k / 16), 32.4 + 0.32 * math.sin(2 * math.pi * k / 16)) for k in range(16)]
                g.face([fa.p(u, z, 0.02) for u, z in rr], "stucco")
            cornice(fa, -s, s, 34.0, mer=True)
            # jharokha balcony on the outward face
            if (u[0], u[1]) == outward:
                E.band(g, fa, -1.5, 1.5, 15.8, 16.0, 1.1, "stucco")            # balcony floor slab
                for du in np.linspace(-1.4, 1.4, 5):
                    p0 = fa.p(du, 0, 0.95)
                    g.cyl(p0[0], p0[1], 16.0, 19.0, 0.08, "stucco", n=8)
                for k, du in enumerate(np.linspace(-1.2, 1.2, 4)):
                    p0 = fa.p(du, 0, 0.3)
                    g.box(p0[0] - 0.18, p0[0] + 0.18, p0[1] - 0.18, p0[1] + 0.18, 15.2, 16.0, "stucco")
                E.band(g, fa, -1.6, 1.6, 16.0, 16.85, 1.1, "stucco")           # balustrade
                E.band(g, fa, -1.75, 1.75, 19.0, 19.35, 1.35, "stucco")        # hood
                E.band(g, fa, -1.5, 1.5, 16.85, 19.0, 0.02, "dark")
        # pinnacles at the corners above the cornice
        for sx in (-1, 1):
            for sy in (-1, 1):
                px, py = tx + sx * (s - 0.15), ty + sy * (s - 0.15)
                g.cyl(px, py, 34.68, 35.6, 0.28, "stucco", n=8)
                g.dome(px, py, 35.6, 0.3, 0.55, "dome", n=12, rings=5, onion=True)
        g.box(x0, x1, y0, y1, 34.0, 34.68, "gran")                        # roof slab under the drum
        # drum + onion dome + finial
        g.cyl(tx, ty, 34.68, 35.9, 3.05, "stucco", n=48)
        g.lathe([(3.15, 35.9), (3.15, 36.1)], "stucco", n=48, cx=tx, cy=ty, cap_top=False)
        g.lathe(E.onion(3.0, 36.1, 5.0, neck=1.0, bulge=1.06), "dome", n=64, cx=tx, cy=ty, cap_top=True)
        g.lathe([(0.25, 41.0), (0.18, 41.3), (0.3, 41.5), (0.12, 41.8), (0.05, 43.0)], "brass", n=16, cx=tx, cy=ty)

    for sx in (-1, 1):
        for sy in (-1, 1):
            tower(sx * 29.25, sy * 12.25, (1, 0) if sy < 0 else (-1, 0))

    # ------------------------------------------------------------------ end pavilions + porches + turrets
    for sx in (-1, 1):
        X0, X1 = 32.75, 43.55
        # end facade (facing +-X)
        fa = facade((sx * X1, 0), (0, sx))
        bays_lo = [(-8.0 + 5.33 * k, -8.0 + 5.33 * (k + 1), E.horseshoe(-8.0 + 5.33 * (k + 0.5), 2.0, PL, 4.6, 0.2, 0.1),
                    "recess", 0.4, "dark", "stucco") for k in range(3)]
        wall(fa, -HY, HY, PL, 7.6, bays_lo)
        up = [(-HY + 1.6, -4.0, E.horseshoe(-7.6, 3.8, 8.4, 11.6, 0.30, 0.10), "recess", 2.0, "stripe", "stripe"),
              (-4.0, 4.0, E.horseshoe(0.0, 5.4, 8.4, 11.9, 0.30, 0.10), "recess", 2.2, "stripe", "stripe"),
              (4.0, HY - 1.6, E.horseshoe(7.6, 3.8, 8.4, 11.6, 0.30, 0.10), "recess", 2.0, "stripe", "stripe")]
        wall(fa, -HY, HY, 7.6, 15.4, up)
        for cu, w_, zs in ((-7.6, 3.8, 11.6), (0.0, 5.4, 11.9), (7.6, 3.8, 11.6)):
            E.voussoirs(g, fa, cu, w_, zs, ["stucco"], alpha=0.30, point=0.10, width=0.45, n=19, proud=0.08)
            # window screen at the back of the recess
            d = 2.2 if cu == 0 else 2.0
            lp = E.horseshoe(cu, w_ * 0.55, 8.6, zs - 0.2, 0.2, 0.15, n=14)
            g.face([fa.p(u, z, -d + 0.02) for u, z in lp], "win")
            # iron balcony rail across the recess
            E.band(g, fa, cu - w_ / 2, cu + w_ / 2, 8.4, 9.35, 0.03, "dark", w0=-0.1)
        string(fa, -HY, HY, 7.6, 0.3, 0.14)
        cornice(fa, -HY, HY, 15.4)
        # pavilion long sides (facing +-Y)
        for sy in (-1, 1):
            o = (sx * (X0 + X1) / 2, sy * HY)
            fa2 = facade(o, (1, 0) if sy < 0 else (-1, 0))
            hw = (X1 - X0) / 2
            arched_windows(fa2, -hw, hw, PL, 7.6, 2, 1.7, 2.0, 4.8)
            arched_windows(fa2, -hw, hw, 7.6, 15.4, 2, 2.0, 9.0, 12.4, vous=True)
            string(fa2, -hw, hw, 7.6, 0.3, 0.14)
            cornice(fa2, -hw, hw, 15.4)
        xa, xb = sorted((sx * X0, sx * X1))
        g.box(xa, xb, -HY, HY, 15.25, 15.45, "gran")                       # pavilion roof slab
        # porch (single storey, X1..HX, Y +-9)
        P0, P1 = X1, HX
        fp = facade((sx * P1, 0), (0, sx))
        bays_p = [(-9.0 + 6.0 * k, -9.0 + 6.0 * (k + 1), E.horseshoe(-9.0 + 6.0 * (k + 0.5), 3.9, PL, 4.3, 0.28, 0.12),
                   "through", None, None, "brick") for k in range(3)]
        wall(fp, -9.0, 9.0, PL, 7.0, bays_p, t=0.8)
        for k in range(3):
            E.voussoirs(g, fp, -9.0 + 6.0 * (k + 0.5), 3.9, 4.3, ["vred", "vwhite"], alpha=0.28, point=0.12, width=0.34, n=15)
        cornice(fp, -9.0, 9.0, 7.0)
        for sy in (-1, 1):
            fs = facade((sx * (P0 + P1) / 2, sy * 9.0), (1, 0) if sy < 0 else (-1, 0))
            hw = (P1 - P0) / 2
            wall(fs, -hw, hw, PL, 7.0, [(-hw + 0.5, hw - 0.5, E.horseshoe(0.0, 2.0, PL, 4.0, 0.25, 0.1), "through", None,
                                         None, "brick")], t=0.8)
            cornice(fs, -hw, hw, 7.0)
        xa, xb = sorted((sx * P0, sx * P1))
        g.box(xa, xb, -9.0, 9.0, 6.9, 7.05, "gran")
        g.box(xa - 0.4, xb + 0.4, -9.4, 9.4, PL - 0.02, PL + 0.03, "gran")
        # turrets (octagonal) at the pavilion's outer corners
        for sy in (-1, 1):
            tx, ty = sx * X1, sy * HY
            r = 1.65
            g.cyl(tx, ty, PL, 18.0, r, "brick", n=8)
            for z in (7.6, 15.4, 18.0):
                g.cyl(tx, ty, z, z + 0.3, r + 0.14, "stucco", n=8)
            for k in range(8):
                a = 2 * math.pi * (k + 0.5) / 8
                px, py = tx + (r - 0.2) * math.cos(a), ty + (r - 0.2) * math.sin(a)
                g.cyl(px, py, 18.3, 20.6, 0.13, "stucco", n=8)
            g.cyl(tx, ty, 18.3, 20.4, 0.9, "dark", n=8)
            g.cyl(tx, ty, 20.6, 21.1, r + 0.25, "stucco", n=8)
            g.lathe(E.onion(1.35, 21.1, 2.4, neck=1.0, bulge=1.08), "dome", n=32, cx=tx, cy=ty, cap_top=True)
            g.lathe([(0.12, 23.4), (0.18, 23.6), (0.04, 24.4)], "brass", n=12, cx=tx, cy=ty)

    me = g.build("LM_SH_building", {k: M[k] for k in set(g.m)})
    ob = E.new_obj("LM_SH_Building", me, C, (cx, cy, zg), ang)
    ob["paint"] = E.srgb((0.92, 0.90, 0.84))
    ob["hroof"] = 18.0
    E.smooth_by_angle(me, 40.0)

    # ------------------------------------------------------------------ site: lawn, walk, hedges, fence, trees
    plan = X.plan
    ring = np.asarray(plan["landmark_plots"]["Senate House"]["ring"])
    isl = E.PolyTest(ring)

    def gz(x, y):
        return float(E.L.zat(x, y)) + 0.04
    pts = [tuple(p) for p in ring[:-1]] if np.allclose(ring[0], ring[-1]) else [tuple(p) for p in ring]
    nr = len(pts)
    xs = np.arange(ring[:, 0].min() + 0.8, ring[:, 0].max(), 1.6)
    ys = np.arange(ring[:, 1].min() + 0.8, ring[:, 1].max(), 1.6)
    G = np.array([(x, y) for x in xs for y in ys])
    G = G[isl.contains_points(G)]
    pts += [tuple(p) for p in G]
    vs, es, fs, _, _, _ = delaunay_2d_cdt([Vector(p) for p in pts], [(k, (k + 1) % nr) for k in range(nr)],
                                          [list(range(nr))], 2, 1e-6)
    lm = bpy.data.meshes.new("LM_SH_lawn")
    v3 = [(v.x, v.y, gz(v.x, v.y)) for v in vs]
    lm.from_pydata(v3, [], [list(f) for f in fs])
    uvl = lm.uv_layers.new(name="UVMap")
    for lp in lm.loops:
        uvl.data[lp.index].uv = v3[lp.vertex_index][:2]
    lm.materials.append(M["lawn"])
    E.new_obj("LM_SH_Lawn", lm, C)
    # cement walk round the plinth
    gw = E.G()
    for (a0, a1, b0, b1) in ((-HX - 3.2, HX + 3.2, -HY - 3.2, -HY - 0.3), (-HX - 3.2, HX + 3.2, HY + 0.3, HY + 3.2),
                             (-HX - 3.2, -HX - 0.3, -HY - 0.3, HY + 0.3), (HX + 0.3, HX + 3.2, -HY - 0.3, HY + 0.3)):
        gw.box(a0, a1, b0, b1, -0.3, 0.10, "walk")
    wme = gw.build("LM_SH_walk", {"walk": M["walk"]})
    E.new_obj("LM_SH_Walk", wme, C, (cx, cy, zg), ang)
    # hedges along the front, fence along the lawn edge
    hm = E.hedge_material("M5_SH_Hedge")
    for sy in (-1, 1):
        line = [W(x, sy * (HY + 4.4)) for x in np.linspace(-HX + 2, HX - 2, 80)]
        E.hedge(f"LM_SH_hedge_{sy}", line, lambda x, y: gz(x, y) - 0.02, Cv, hm, w=0.8, h=0.9)
    gf = E.G()
    fr = np.array([W(x, y) for x, y in ((-HX - 8, -HY - 7), (HX + 8, -HY - 7), (HX + 8, HY + 7), (-HX - 8, HY + 7))])
    for k in range(4):
        a, b_ = fr[k], fr[(k + 1) % 4]
        L_ = np.linalg.norm(b_ - a)
        n_p = int(L_ / 2.0)
        for i in range(n_p):
            p0 = a + (b_ - a) * (i / n_p)
            p1 = a + (b_ - a) * ((i + 1) / n_p)
            if k == 0 and abs(i - n_p // 2) <= 1:
                continue                                   # gate opposite the front porch
            z0 = gz(*p0) - 0.04
            t_ = (p1 - p0) / np.linalg.norm(p1 - p0)
            nn = np.array([-t_[1], t_[0]])
            gf.oriented_box(((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2), tuple(t_), tuple(nn), np.linalg.norm(p1 - p0) / 2,
                            0.14, z0 - 0.1, z0 + 0.22, "fblue")
            gf.oriented_box(tuple(p0), tuple(t_), tuple(nn), 0.09, 0.09, z0 + 0.22, z0 + 1.0, "fence")
            for j in range(1, 8):
                pj = p0 + (p1 - p0) * (j / 8)
                hgt = 0.80 + 0.12 * math.sin(math.pi * j / 8)
                gf.oriented_box(tuple(pj), tuple(t_), tuple(nn), 0.035, 0.03, z0 + 0.22, z0 + 0.22 + hgt, "fence")
            gf.oriented_box(((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2), tuple(t_), tuple(nn), np.linalg.norm(p1 - p0) / 2,
                            0.03, z0 + 0.55, z0 + 0.6, "fence")
    fme = gf.build("LM_SH_fence", {k: M[k] for k in set(gf.m)})
    E.new_obj("LM_SH_Fence", fme, C)
    # trees (element-7 sources) on the lawn, kept off the front view of the towers
    trees = [k for k in X.src if k in ("rain_tree_forest_tree", "neem_tree", "jacaranda_as_gulmohar")]
    palms = [k for k in X.src if k in ("palm_medium_dense",)]
    for _ in range(40):
        lx, ly = rnd.uniform(-HX - 16, HX + 16), rnd.choice((-1, 1)) * rnd.uniform(HY + 9, HY + 17)
        if ly < 0 and abs(lx) < 36 and rnd.random() < 0.75:
            continue
        p = W(lx, ly)
        if not isl.contains_point(p):
            continue
        src = X.src.get(rnd.choice(trees if rnd.random() < 0.8 else palms or trees))
        e = bpy.data.objects.new("LM_SH_tree", None)
        e.instance_type = "COLLECTION"
        e.instance_collection = src
        e.location = (p[0], p[1], gz(*p) - 0.1)
        e.rotation_euler = (0, 0, rnd.uniform(0, 6.28))
        s_ = rnd.uniform(0.7, 0.95)
        e.scale = (s_, s_, s_)
        Cv.objects.link(e)

    X.report["Senate House"] = {"ground_z": round(zg, 3), "rot_deg": round(math.degrees(ang), 2),
                                "building_tris": sum(len(p.vertices) - 2 for p in me.polygons)}

    # ------------------------------------------------------------------ cameras
    c0 = Vector((cx, cy, zg))
    fwd = Rm @ Vector((0, -1, 0))
    ax = Rm @ Vector((1, 0, 0))
    road = c0 + fwd * 62 - ax * 30
    road.z = (X.surf_z(road.x, road.y) or zg) + 1.3
    X.camera("CAM_sh_a_overview", c0 + fwd * 95 - ax * 70 + Vector((0, 0, 55)), c0 + Vector((0, 0, 12)), 32)
    X.camera("CAM_sh_b_road_eye", road, c0 + Vector((0, 0, 16)), 28)
    X.camera("CAM_sh_c_south_end", c0 - ax * 82 + fwd * 18 + Vector((0, 0, 1.7)), c0 - ax * 40 + Vector((0, 0, 11)), 30)
    X.camera("CAM_sh_d_arcade", c0 + fwd * (HY + 9) + ax * 6 + Vector((0, 0, 1.7)), c0 + fwd * HY - ax * 8 + Vector((0, 0, 5)), 26)
    X.camera("CAM_sh_e_tower_top", c0 + fwd * 60 - ax * 12 + Vector((0, 0, 8)), c0 + fwd * 12.25 - ax * 29.25 + Vector((0, 0, 35)), 85)
    return C
