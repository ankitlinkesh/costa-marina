"""Element 5 landmark: the Victory War Memorial (Kamarajar Salai / Flag Staff Road rotary), 1936, extended after 1947.

Designed from the reference photos (reference/05_landmarks/warmem_*), placed on the real OSM footprint (way 15256242:
7.0 m square, rotated -15.85 deg) in the middle of element 3's rotary island (traced in 05_landmarks_prep.py).

Form (monument local frame: origin = platform top at the shaft axis, front (dedication) faces -y = SSW, towards the
Kamarajar Salai approach):
    circular platform of polished black granite, r 9.0 m, four 170 mm steps down to the lawn
    pedestal: base course, die with the dedication, moulded cornice
    tapered ashlar shaft 4.84 -> 3.64 m, 15.2 m tall; on every face two stepped-head panels in raised double frames
    (1914 VICTORY 1918 above, 1939 VICTORY 1945 below; English front, Tamil left, Telugu right, Kannada back),
    a dentil course under the upper panel, carved palmettes at the foot of the lower panel, "WAR MEMORIAL" on the base
    capital: string course, dentils, a thin projecting eave (chajja) with a sloped top, a two-tier attic, a fluted dome
    and a ball finial (top ~ 21.8 m above the platform)
    wing walls (angled back 12 deg) carrying the unit rolls, end piers with 1971 / 1947-48, dark granite lamp columns with
    white globes, small cup-lamp posts by the pedestal
Island: lawn over the traced island, terracotta paver ring + front / back walks, X-pattern precast balustrade with
posts along the island edge (gaps at the walks), two granite-pillar pergolas behind the memorial, flag staff, hedges and
trees (ready-made sources linked read-only from element 7), potted plants in red pots on the platform.
"""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt

NAME = "War Memorial"
P_R = 9.0            # platform radius
N_ST, RISE, TREAD = 4, 0.17, 0.42
SH_Z0, SH_Z1, SH_HW0, SH_HW1 = 2.80, 18.0, 2.42, 1.82


def build(X):
    """X: context from 05_landmarks_build (lib E, collections, materials, linked sources, site data, helpers)"""
    E, site = X.E, X.sites["War Memorial"]
    rnd = random.Random(1936)
    C = X.coll("LM_WarMemorial", X.C_LM)
    Cv = X.coll("LM_WarMemorial_planting", C)
    ring = np.asarray(site["island_ring"])
    rz = np.asarray(site["road_z"])
    cx, cy = site["memorial_centre"]
    rot = math.radians(site["memorial_rot_deg"])

    # ------------------------------------------------------------------ materials
    M = {
        "gran": E.granite("M5_WM_Granite", (0.585, 0.565, 0.525), block=(1.05, 0.52), streaks=0.62, var=0.14,
                          ground_grime=0.85, joint_dark=0.7),
        "gran_s": E.granite("M5_WM_GraniteSmooth", (0.60, 0.58, 0.54), block=(1.6, 0.36), streaks=0.50, var=0.08,
                            ground_grime=0.8),
        "black": E.polished_black("M5_WM_BlackGranite"),
        "dark": E.polished_black("M5_WM_DarkColumn", base=(0.06, 0.06, 0.065), rough=0.32, worn=0.2),
        "globe": E.frosted_globe("M5_WM_Globe"),
        "lawn": E.lawn("M5_WM_Lawn"),
        "paver": E.textured("M5_WM_Pavers", "square_concrete_pavers", 2.0, (1.0, 0.78, 0.70), ao_grime=0.5),
        "cream": E.L.plaster_material("M5_WM_Balustrade", "paint", peel_amt=0.02, mould=0.9),
        "white": E.flat("M5_WM_FlagStaff", (0.86, 0.86, 0.84), 0.35, noise_dirt=0.3),
        "pergola": E.granite("M5_WM_PergolaStone", (0.38, 0.37, 0.35), block=(0.9, 0.45), streaks=0.3, rough=0.7),
        "soil": E.textured("M5_WM_Soil", "brown_mud_02", 1.5, (0.75, 0.68, 0.62)),
        "brass": E.flat("M5_WM_Brass", (0.55, 0.42, 0.20), 0.35, 1.0),
    }

    # ------------------------------------------------------------------ island ground (lawn), heights
    zring = rz + 0.0
    isl = E.PolyTest(ring)

    def ring_z(px, py):
        d = np.hypot(ring[:, 0] - px, ring[:, 1] - py)
        w = 1.0 / (d + 0.5) ** 3
        return float((zring * w).sum() / w.sum()), float(d.min())

    zt_mem = float(E.L.zat(cx, cy))
    zr_mem, _ = ring_z(cx, cy)
    Zb = max(zr_mem + 0.18, zt_mem + 0.06)                  # lawn level around the platform
    Z0 = Zb + N_ST * RISE                                   # platform top = monument origin

    def lawn_z(px, py):
        zr, dmin = ring_z(px, py)
        crown = 0.18 * min(dmin / 10.0, 1.0) ** 0.7         # gentle crown towards the middle, meets the verge at 0
        z = zr + crown
        r = math.hypot(px - cx, py - cy)
        k = min(max((r - (P_R + N_ST * TREAD)) / 9.0, 0.0), 1.0)
        k = k * k * (3 - 2 * k)
        z = Zb * (1 - k) + z * k                            # flat apron round the platform
        return max(z, float(E.L.zat(px, py)) + 0.04)

    inset = 0.05
    cen = ring.mean(0)
    # lawn mesh: constrained Delaunay of the island ring + a 1.2 m jittered grid
    pts = [tuple(p) for p in ring]
    xs = np.arange(ring[:, 0].min() + 0.6, ring[:, 0].max(), 1.2)
    ys = np.arange(ring[:, 1].min() + 0.6, ring[:, 1].max(), 1.2)
    G = np.array([(x + rnd.uniform(-0.3, 0.3), y + rnd.uniform(-0.3, 0.3)) for x in xs for y in ys])
    inside = isl.contains_points(G)
    ok = inside & (np.min(np.hypot(*(G[:, None, :] - ring[None, ::4, :]).transpose(2, 0, 1)), axis=1) > 0.5)
    pts += [tuple(p) for p in G[ok]]
    nring = len(ring)
    edges = [(k, (k + 1) % nring) for k in range(nring)]
    vs, es, fs, _, _, _ = delaunay_2d_cdt([Vector(p) for p in pts], edges, [list(range(nring))], 2, 1e-6)
    me = bpy.data.meshes.new("LM_WM_lawn")
    v3 = []
    for v in vs:
        if v.x is None:
            continue
        v3.append((v.x, v.y, lawn_z(v.x, v.y)))
    me.from_pydata(v3, [], [list(f) for f in fs])
    uvl = me.uv_layers.new(name="UVMap")
    for lp in me.loops:
        x, y, _ = v3[lp.vertex_index]
        uvl.data[lp.index].uv = (x, y)
    me.materials.append(M["lawn"])
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    lawn_ob = E.new_obj("LM_WM_Lawn", me, C)
    X.ground_objects.append(lawn_ob)

    # ------------------------------------------------------------------ monument (local frame)
    g = E.G()
    # platform + steps (lathe), polished black granite
    prof = [(P_R + (N_ST - 1) * TREAD, -N_ST * RISE - 0.25)]
    for k in range(N_ST - 1, -1, -1):
        r = P_R + k * TREAD
        prof += [(r, -(k + 1) * RISE), (r, -k * RISE)]
        if k > 0:
            prof.append((P_R + (k - 1) * TREAD, -k * RISE))
    prof = [p for i, p in enumerate(prof) if i == 0 or abs(p[0] - prof[i - 1][0]) + abs(p[1] - prof[i - 1][1]) > 1e-6]
    g.lathe(prof, "black", n=128, cap_top=True)

    # pedestal (die + cornice)
    ped = [(2.98, -0.02), (2.98, 0.30), (2.88, 0.30), (2.88, 0.40), (2.74, 0.40), (2.74, 2.18), (2.80, 2.18), (2.80, 2.24),
           (2.88, 2.30), (2.95, 2.38), (2.98, 2.38), (2.98, 2.50), (2.66, 2.52)]
    g.sq_stack(ped, "gran", cap0=False, cap1=True)
    # shaft base mouldings
    g.sq_stack([(2.62, 2.52), (2.62, 2.70), (2.54, 2.74), (2.50, 2.80), (SH_HW0, 2.80)], "gran", cap0=False, cap1=False)
    # tapered shaft
    g.loft([g.sq_ring(SH_HW0, SH_Z0), g.sq_ring(SH_HW1, SH_Z1)], "gran", cap0=True, cap1=True)
    faces = [E.Face(s, SH_HW0, SH_HW1, SH_Z0, SH_Z1) for s in range(4)]
    for f in faces:
        # panels: stepped heads, double raised frames
        lo = E.stepped_panel(1.02, 4.45, 11.05, steps_top=[(0.52, 0.30), (0.24, 0.22)])
        up = E.stepped_panel(1.02, 12.55, 16.35, steps_top=[(0.52, 0.26), (0.24, 0.18)])
        for pn in (lo, up):
            f.frame(g, pn, 0.20, 0.0, 0.065, "gran_s")
            # (no outer fillet: offsetting the stepped head twice folds its inner corners)
        # dentil course under the upper panel and under the capital band
        for uu in np.arange(-1.18, 1.19, 0.236):
            f.poly(g, [(uu - 0.075, 12.02), (uu + 0.075, 12.02), (uu + 0.075, 12.22), (uu - 0.075, 12.22)], 0.0, 0.07, "gran_s")
        for uu in np.arange(-1.62, 1.63, 0.27):
            f.poly(g, [(uu - 0.08, 17.42), (uu + 0.08, 17.42), (uu + 0.08, 17.66), (uu - 0.08, 17.66)], 0.0, 0.09, "gran_s")
        # palmettes either side of the lower panel foot
        for su in (-1, 1):
            u0, z0 = su * 1.70, 4.02
            n_p = 7
            for k in range(n_p):
                a0 = math.pi * (0.06 + 0.88 * k / n_p)
                a1 = math.pi * (0.06 + 0.88 * (k + 0.82) / n_p)
                am = (a0 + a1) / 2
                r = 0.64 * (0.84 + 0.16 * math.sin(math.pi * (k + 0.5) / n_p))
                pts = [(u0 + 0.05 * math.cos(am), z0 + 0.05 * math.sin(am))]
                for t in np.linspace(0, 1, 5):
                    a = a0 + (a1 - a0) * t
                    rr = r * (1 - 0.15 * (2 * t - 1) ** 2)
                    pts.append((u0 + rr * math.cos(a), z0 + rr * math.sin(a)))
                f.poly(g, pts, 0.0, 0.05 + 0.04 * math.sin(math.pi * (k + 0.5) / n_p), "gran_s")
            ring_pts = [(u0 + 0.78 * math.cos(math.pi * t), z0 + 0.62 * math.sin(math.pi * t)) for t in np.linspace(0, 1, 15)]
            inner = [(u0 + 0.69 * math.cos(math.pi * t), z0 + 0.54 * math.sin(math.pi * t)) for t in np.linspace(1, 0, 15)]
            f.poly(g, ring_pts + inner, 0.0, 0.04, "gran_s")
        # base band of the shaft (projecting plinth course on the shaft face, above "WAR MEMORIAL")
        f.poly(g, [(-SH_HW0 + 0.02, 3.86), (SH_HW0 - 0.02, 3.86), (SH_HW0 - 0.02, 3.96), (-SH_HW0 + 0.02, 3.96)], 0.0, 0.05, "gran_s")
        # string course under the capital
        hw = f.hw(17.30)
        f.poly(g, [(-hw, 17.22), (hw, 17.22), (hw, 17.36), (-hw, 17.36)], 0.0, 0.08, "gran_s")
    # capital, eave (chajja) with a sloped top, attic, drum
    cap = [(SH_HW1, SH_Z1 - 0.01), (1.94, SH_Z1), (1.94, 18.18), (2.04, 18.28), (2.44, 18.40), (2.48, 18.40), (2.48, 18.50),
           (1.82, 18.78), (1.70, 18.78), (1.70, 19.28), (1.78, 19.28), (1.78, 19.40), (1.66, 19.44), (1.58, 19.44),
           (1.58, 19.72)]
    g.sq_stack(cap, "gran_s", cap0=False, cap1=True)
    # corner blocks on the attic
    for sx in (-1, 1):
        for sy in (-1, 1):
            g.box(sx * 1.58 - 0.17, sx * 1.58 + 0.17, sy * 1.58 - 0.17, sy * 1.58 + 0.17, 19.44, 19.94, "gran_s")
            g.dome(sx * 1.58, sy * 1.58, 19.94, 0.12, 0.16, "gran_s", n=12, rings=4)
    # drum, fluted dome, finial
    g.lathe([(1.40, 19.71), (1.40, 19.84), (1.34, 19.90), (1.32, 20.02)], "gran_s", n=96, cap_top=False)
    dome = [(1.32 * math.cos(t * math.pi / 2) ** 0.85, 20.02 + 1.42 * math.sin(t * math.pi / 2)) for t in np.linspace(0, 1, 18)]
    dome[-1] = (0.0, dome[-1][1])
    g.lathe(dome[:-1] + [(0.10, dome[-1][1] - 0.002)], "gran_s", n=96, lobes=24, lobe_amp=0.07, cap_top=True)
    fin = [(0.28, 21.40), (0.28, 21.46), (0.15, 21.50), (0.12, 21.56), (0.18, 21.60), (0.18, 21.64), (0.10, 21.67)]
    fin += [(0.22 * math.sin(math.pi * t), 21.67 + 0.22 - 0.22 * math.cos(math.pi * t)) for t in np.linspace(0.12, 1.0, 10)]
    fin[-1] = (0.0, fin[-1][1])
    g.lathe(fin[:-1] + [(0.03, fin[-1][1] - 0.003)], "gran_s", n=32, cap_top=True)

    # wing walls, piers, lamp columns (built for the right wing, mirrored for the left)
    def wing(side):
        gw = E.G()
        ax = (side * math.cos(math.radians(12)), math.sin(math.radians(12)))       # along the wall, outwards
        ay = (-math.sin(math.radians(12)) * side, math.cos(math.radians(12)))      # through the wall, front -> back
        x0, y0 = side * 2.90, -0.55
        Lw, T = 4.30, 0.70

        def at(s, t):
            return (x0 + ax[0] * s + ay[0] * t, y0 + ax[1] * s + ay[1] * t)
        gw.oriented_box(at(Lw / 2, 0), ax, ay, Lw / 2, T / 2, -0.02, 0.32, "gran")
        gw.oriented_box(at(Lw / 2, 0.02), ax, ay, Lw / 2, T / 2 - 0.05, 0.32, 1.72, "gran")
        gw.oriented_box(at(Lw / 2, 0.0), ax, ay, Lw / 2, T / 2 + 0.06, 1.72, 1.86, "gran_s")
        # pier
        pc = at(Lw + 0.70, 0.0)
        gw.oriented_box(pc, ax, ay, 0.72, 0.72, -0.02, 0.40, "gran")
        gw.oriented_box(pc, ax, ay, 0.66, 0.66, 0.40, 2.34, "gran")
        gw.oriented_box(pc, ax, ay, 0.74, 0.74, 2.34, 2.48, "gran_s")
        gw.oriented_box(pc, ax, ay, 0.66, 0.66, 2.48, 2.56, "gran_s")
        # big lamp column on the pier
        gc = E.G()
        gc.sq_stack([(0.34, 2.56), (0.34, 2.74), (0.27, 2.80), (0.23, 2.86), (0.21, 5.70), (0.25, 5.76), (0.25, 5.84),
                     (0.18, 5.92)], "dark", cap0=False)
        gc.lathe([(0.0, 5.92), (0.12, 5.93), (0.16, 6.00), (0.13, 6.06)], "dark", n=24, cap_top=False)
        gc.lathe([(0.29 * math.sin(math.pi * t), 6.04 + 0.29 - 0.29 * math.cos(math.pi * t)) for t in np.linspace(0.18, 0.999, 14)],
                 "globe", n=32, cap_top=True)
        gw.extend(_xf(gc, pc, math.atan2(ax[1], ax[0])))
        # small cup-lamp post on the wing, by the pedestal
        sp = at(0.95, 0.0)
        gs = E.G()
        gs.sq_stack([(0.20, 1.86), (0.20, 2.00), (0.15, 2.06), (0.14, 3.30), (0.18, 3.36), (0.18, 3.42)], "dark", cap0=False)
        gs.lathe([(0.05, 3.42), (0.10, 3.44), (0.20, 3.56), (0.24, 3.66), (0.25, 3.70)], "dark", n=24, cap_top=False)
        gs.lathe([(0.0, 3.52), (0.19, 3.62), (0.20, 3.74), (0.12, 3.80), (0.0, 3.81)], "globe", n=24, cap_top=False)
        gw.extend(_xf(gs, sp, math.atan2(ax[1], ax[0])))
        return gw, ax, ay, at, pc, Lw, T

    walls = []
    for side in (-1, 1):
        gw, ax, ay, at, pc, Lw, T = wing(side)
        g.extend(gw)
        walls.append((side, ax, ay, at, pc, Lw, T))

    mon_me = g.build("LM_WM_monument", {k: M[k] for k in set(g.m)})
    mon = E.new_obj("LM_WM_Monument", mon_me, C, (cx, cy, Z0), rot)
    for p in mon_me.polygons:
        p.use_smooth = False
    # smooth the domes / globes: autosmooth by angle
    _smooth_by_angle(mon_me, 35.0)

    # ------------------------------------------------------------------ inscriptions (text planes, parented to the monument)
    tmats = {}

    def tmat(mask, base=(0.69, 0.67, 0.63)):
        if mask not in tmats:
            tmats[mask] = E.inscription("M5_WM_txt_" + mask, mask, base)
        return tmats[mask]
    eps = 0.004
    # dedication on the die
    w, h = 4.6, 4.6 * 900 / 2400
    zc = 1.30
    tp = E.text_plane("LM_WM_txt_dedication", tmat("wm_dedication"),
                      [(-w / 2, -2.74 - eps, zc - h / 2), (w / 2, -2.74 - eps, zc - h / 2), (w / 2, -2.74 - eps, zc + h / 2),
                       (-w / 2, -2.74 - eps, zc + h / 2)], C, mon)
    # back of the die: Tamil dedication
    w2, h2 = 4.6, 4.6 * 600 / 2400
    E.text_plane("LM_WM_txt_tamil_back", tmat("wm_tam_plinth"),
                 [(w2 / 2, 2.74 + eps, zc - h2 / 2), (-w2 / 2, 2.74 + eps, zc - h2 / 2), (-w2 / 2, 2.74 + eps, zc + h2 / 2),
                  (w2 / 2, 2.74 + eps, zc + h2 / 2)], C, mon)
    # panels + WAR MEMORIAL on each face
    langs = ["eng", "tel", "kan", "tam"]          # front, right, back, left
    for f, lang in zip(faces, langs):
        for key, (z0, z1) in (("lower", (4.45, 11.05)), ("upper", (12.55, 16.35))):
            u = 1.02
            E.text_plane(f"LM_WM_txt_{lang}_{key}_{f.side}", tmat(f"wm_{lang}_{key}"),
                         [f.p(-u, z0, eps), f.p(u, z0, eps), f.p(u, z1, eps), f.p(-u, z1, eps)], C, mon)
        if f.side == 0:
            E.text_plane("LM_WM_txt_war_memorial", tmat("wm_war_memorial"),
                         [f.p(-1.30, 3.30, eps), f.p(1.30, 3.30, eps), f.p(1.30, 3.62, eps), f.p(-1.30, 3.62, eps)], C, mon)
    # unit rolls on the wing fronts, dates on the piers
    for side, ax, ay, at, pc, Lw, T in walls:
        nrm = (-ay[0], -ay[1])
        a = at(0.25, -T / 2 + 0.07 - eps)
        b = at(Lw - 0.25, -T / 2 + 0.07 - eps)
        if side < 0:
            a, b = b, a
        z0, z1 = 0.42, 0.42 + (Lw - 0.5) * 750 / 2400
        E.text_plane(f"LM_WM_txt_units_{side}", tmat("wm_units_w" if side < 0 else "wm_units_e"),
                     [(a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1)], C, mon)
        pa, pb = (pc[0] - ax[0] * 0.58 - ay[0] * (0.66 + eps), pc[1] - ax[1] * 0.58 - ay[1] * (0.66 + eps)), \
                 (pc[0] + ax[0] * 0.58 - ay[0] * (0.66 + eps), pc[1] + ax[1] * 0.58 - ay[1] * (0.66 + eps))
        if ax[0] < 0:
            pa, pb = pb, pa
        E.text_plane(f"LM_WM_txt_pier_{side}", tmat("wm_pier_1971" if side < 0 else "wm_pier_1947"),
                     [(pa[0], pa[1], 0.62), (pb[0], pb[1], 0.62), (pb[0], pb[1], 0.62 + 1.16 * 1100 / 800),
                      (pa[0], pa[1], 0.62 + 1.16 * 1100 / 800)], C, mon)

    # ------------------------------------------------------------------ island works (world frame)
    Rm = Matrix.Rotation(rot, 4, "Z")

    def W(lx, ly):
        v = Rm @ Vector((lx, ly, 0))
        return cx + v.x, cy + v.y

    gi = E.G()
    # paver apron ring + front / back walks
    r0, r1 = P_R + N_ST * TREAD - 0.05, P_R + N_ST * TREAD + 2.2
    nseg = 128
    ring_in = [W(r0 * math.cos(2 * math.pi * k / nseg), r0 * math.sin(2 * math.pi * k / nseg)) for k in range(nseg)]
    ring_out = [W(r1 * math.cos(2 * math.pi * k / nseg), r1 * math.sin(2 * math.pi * k / nseg)) for k in range(nseg)]
    for k in range(nseg):
        j = (k + 1) % nseg
        q = [ring_in[k], ring_in[j], ring_out[j], ring_out[k]]
        q = [ring_out[k], ring_out[j], ring_in[j], ring_in[k]]
        gi.face([(x, y, lawn_z(x, y) + 0.03) for x, y in q], "paver")
    # walks to the island edge: front (-y local) and back (+y local)
    walks = []
    for dirn in (-1, 1):
        d = Vector(W(0, dirn) ) - Vector((cx, cy))
        d.normalize()
        # march outwards to the island edge
        t = r1 - 0.5
        while isl.contains_point((cx + d.x * t, cy + d.y * t)) and t < 200:
            t += 0.25
        t_end = t - 0.35
        walks.append((dirn, d, r1 - 0.4, t_end))
        nrm = Vector((-d.y, d.x))
        steps = np.arange(r1 - 0.4, t_end, 1.0).tolist() + [t_end]
        for s0, s1 in zip(steps[:-1], steps[1:]):
            q = [(cx + d.x * s0 - nrm.x * 1.4, cy + d.y * s0 - nrm.y * 1.4), (cx + d.x * s1 - nrm.x * 1.4, cy + d.y * s1 - nrm.y * 1.4),
                 (cx + d.x * s1 + nrm.x * 1.4, cy + d.y * s1 + nrm.y * 1.4), (cx + d.x * s0 + nrm.x * 1.4, cy + d.y * s0 + nrm.y * 1.4)]
            q = q if _ccw(q) else list(reversed(q))
            gi.face([(x, y, lawn_z(x, y) + 0.035) for x, y in q], "paver")

    # balustrade along the island edge (posts + X panels), gaps at the walks
    edge = _offset_ring(ring, -0.45)
    seglen = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.r_[edge, edge[:1]], axis=0), axis=1))]
    total = seglen[-1]
    n_bays = int(total / 2.6)
    bay = total / n_bays

    def at_s(s):
        s = s % total
        k = np.searchsorted(seglen, s) - 1
        k = max(min(k, len(edge) - 1), 0)
        t = (s - seglen[k]) / max(seglen[k + 1] - seglen[k], 1e-9)
        a, b = edge[k], edge[(k + 1) % len(edge)]
        return a + (b - a) * t

    gates = []
    for dirn, d, s0, s1 in walks:
        gp = np.array([cx + d.x * (s1 + 0.35), cy + d.y * (s1 + 0.35)])
        gates.append(gp)

    def near_gate(p):
        return any(np.linalg.norm(p - gp) < 2.4 for gp in gates)

    for k in range(n_bays):
        pa, pb = at_s(k * bay), at_s((k + 1) * bay)
        za, zb = lawn_z(*pa), lawn_z(*pb)
        mid = (pa + pb) / 2
        if not near_gate(pa):
            _post(gi, pa, za, "cream")
        if near_gate(mid) or near_gate(pa) or near_gate(pb):
            continue
        _x_panel(gi, pa, pb, za, zb, "cream")

    # pergolas behind the memorial (two arcs), granite pillars + beams + rafters
    for a0, a1 in ((math.radians(18), math.radians(62)), (math.radians(118), math.radians(162))):
        rr_in, rr_out = 16.0, 18.6
        n_p = 6
        for k in range(n_p):
            a = a0 + (a1 - a0) * k / (n_p - 1)
            for rr in (rr_in, rr_out):
                p = W(rr * math.cos(a), rr * math.sin(a))
                z = lawn_z(*p)
                gi.box(p[0] - 0.24, p[0] + 0.24, p[1] - 0.24, p[1] + 0.24, z - 0.1, z + 0.35, "pergola")
                _oriented_pillar(gi, p, a + rot, z + 0.35, z + 3.05, 0.19, "pergola")
        zt = lawn_z(*W(17.3 * math.cos((a0 + a1) / 2), 17.3 * math.sin((a0 + a1) / 2))) + 3.05
        for rr in (rr_in, rr_out):
            arc = [W(rr * math.cos(a0 - 0.03 + (a1 - a0 + 0.06) * t), rr * math.sin(a0 - 0.03 + (a1 - a0 + 0.06) * t))
                   for t in np.linspace(0, 1, 24)]
            _beam_along(gi, arc, zt, zt + 0.42, 0.17, "pergola")
        for t in np.linspace(0, 1, int((a1 - a0) * 17.3 / 0.55)):
            a = a0 + (a1 - a0) * t
            p0, p1 = W((rr_in - 0.6) * math.cos(a), (rr_in - 0.6) * math.sin(a)), W((rr_out + 0.6) * math.cos(a), (rr_out + 0.6) * math.sin(a))
            _beam_along(gi, [p0, p1], zt + 0.42, zt + 0.64, 0.07, "pergola")
        # paved floor under the pergola
        for t0, t1 in zip(np.linspace(0, 1, 16)[:-1], np.linspace(0, 1, 16)[1:]):
            aa, bb = a0 - 0.02 + (a1 - a0 + 0.04) * t0, a0 - 0.02 + (a1 - a0 + 0.04) * t1
            q = [W((rr_in - 0.8) * math.cos(aa), (rr_in - 0.8) * math.sin(aa)), W((rr_out + 0.8) * math.cos(aa), (rr_out + 0.8) * math.sin(aa)),
                 W((rr_out + 0.8) * math.cos(bb), (rr_out + 0.8) * math.sin(bb)), W((rr_in - 0.8) * math.cos(bb), (rr_in - 0.8) * math.sin(bb))]
            q = q if _ccw(q) else list(reversed(q))
            gi.face([(x, y, lawn_z(x, y) + 0.04) for x, y in q], "paver")

    # flag staff (front right, on the lawn)
    fp = W(13.5, -15.0)
    if isl.contains_point(fp):
        zf = lawn_z(*fp)
        gi.box(fp[0] - 0.9, fp[0] + 0.9, fp[1] - 0.9, fp[1] + 0.9, zf - 0.1, zf + 0.30, "gran")
        gi.box(fp[0] - 0.6, fp[0] + 0.6, fp[1] - 0.6, fp[1] + 0.6, zf + 0.30, zf + 0.55, "gran_s")
        gi.cyl(fp[0], fp[1], zf + 0.55, zf + 24.0, 0.16, "white", n=20, r1=0.07)
        gi.cyl(fp[0], fp[1], zf + 24.0, zf + 24.12, 0.11, "brass", n=16)
        gi.dome(fp[0], fp[1], zf + 24.12, 0.11, 0.14, "brass", n=16, rings=5)

    isl_me = gi.build("LM_WM_island_works", {k: M[k] for k in set(gi.m)})
    iw = E.new_obj("LM_WM_IslandWorks", isl_me, C)
    iw["paint"] = E.srgb((0.90, 0.88, 0.80))
    iw["hroof"] = 1.2

    # ------------------------------------------------------------------ planting (instances of linked element-7 sources)
    def place(src_names, p, z, s=1.0, rz=None, coll=Cv):
        nm = rnd.choice(src_names)
        src = X.src.get(nm)
        if src is None:
            return None
        e = bpy.data.objects.new(f"LM_WM_{nm}", None)
        e.instance_type = "COLLECTION"
        e.instance_collection = src
        e.location = (p[0], p[1], z)
        e.rotation_euler = (0, 0, rnd.uniform(0, 2 * math.pi) if rz is None else rz)
        e.scale = (s, s, s)
        coll.objects.link(e)
        return e

    shrubs = [k for k in X.src if k.startswith("shrub_0")]
    boug = [k for k in X.src if k.startswith("bougainvillea")]
    trees = [k for k in X.src if k in ("rain_tree_forest_tree", "neem_tree", "jacaranda_as_gulmohar")]
    grass = [k for k in X.src if k.startswith("grass_bermuda")]
    # clipped hedge arcs outside the paver apron (gaps at the walks and behind the wings)
    hm = E.hedge_material("M5_WM_Hedge")
    rh = r1 + 1.1
    for a0d, a1d in ((-82, -8), (8, 62), (118, 172), (188, 262)):
        arc = [W(rh * math.cos(math.radians(a)), rh * math.sin(math.radians(a))) for a in np.linspace(a0d, a1d, 60)]
        E.hedge(f"LM_WM_hedge_{a0d}", arc, lambda x, y: lawn_z(x, y), Cv, hm, w=0.75, h=0.72)
    # low hedge lining the front walk
    for dirn, d, s0, s1 in walks:
        nrm = Vector((-d.y, d.x))
        for sd in (-1, 1):
            line = [(cx + d.x * t + nrm.x * 2.1 * sd, cy + d.y * t + nrm.y * 2.1 * sd) for t in np.linspace(s0 + 1.2, s1 - 1.2, 30)]
            E.hedge(f"LM_WM_hedge_walk_{dirn}_{sd}", line, lambda x, y: lawn_z(x, y), Cv, hm, w=0.55, h=0.55)
    # potted plants (terracotta pots) along the platform's front edge
    C_S5 = X.coll("LM_WM_sources", C, hide=True)
    pots = [E.ph_source("potted_plant_01", C_S5), E.ph_source("potted_plant_02", C_S5)]
    for k, a in enumerate(np.linspace(-150, -30, 9)):
        if abs(a + 90) < 14:
            continue
        p = W((P_R - 0.45) * math.cos(math.radians(a)), (P_R - 0.45) * math.sin(math.radians(a)))
        e = bpy.data.objects.new("LM_WM_pot", None)
        e.instance_type = "COLLECTION"
        pc_ = pots[k % 2]
        e.instance_collection = pc_
        sc_ = 0.95 / pc_["dims"][2]
        e.scale = (sc_, sc_, sc_)
        e.location = (p[0], p[1], Z0)
        e.rotation_euler = (0, 0, rnd.uniform(0, 6.28))
        Cv.objects.link(e)
    # trees: inner ring 4-7 m inside the island edge, clear of the front sight line
    edge_t = _offset_ring(ring, -5.5)
    seg_t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.r_[edge_t, edge_t[:1]], axis=0), axis=1))]
    s = 0.0
    while s < seg_t[-1]:
        k = max(min(np.searchsorted(seg_t, s) - 1, len(edge_t) - 1), 0)
        p = edge_t[k] + (edge_t[(k + 1) % len(edge_t)] - edge_t[k]) * ((s - seg_t[k]) / max(seg_t[k + 1] - seg_t[k], 1e-9))
        v = Rm.inverted() @ Vector((p[0] - cx, p[1] - cy, 0))
        front = v.y < 0 and abs(math.atan2(v.x, -v.y)) < math.radians(28)
        r = v.length
        if not front and r > P_R + 9 and not any(np.linalg.norm(p - gp) < 4 for gp in gates):
            place(trees, p, lawn_z(*p) - 0.1, s=rnd.uniform(0.75, 1.0))
        s += rnd.uniform(9.0, 13.0)
    # potted plants in red pots along the platform front edge
    X.report["War Memorial"] = {"platform_top_z": round(Z0, 3), "lawn_z": round(Zb, 3), "island_area": site["island_area"],
                                "monument_tris": sum(len(p.vertices) - 2 for p in mon_me.polygons),
                                "island_tris": sum(len(p.vertices) - 2 for p in isl_me.polygons)}

    # ------------------------------------------------------------------ cameras (world)
    def cam(name, loc, target, lens=35.0, exp=0.0):
        X.camera(name, loc, target, lens, exp)
    top = Vector((cx, cy, Z0))
    fwd = Rm @ Vector((0, -1, 0))
    rgt = Rm @ Vector((1, 0, 0))
    cam("CAM_wm_a_overview", top + fwd * 55 + rgt * 22 + Vector((0, 0, 32)), top + Vector((0, 0, 6)), 32)
    road_p = Vector((686.0, 1125.0, 0))
    road_p.z = X.surf_z(road_p.x, road_p.y) or Zb
    cam("CAM_wm_b_road_approach", road_p + Vector((0, 0, 1.25)), top + Vector((0, 0, 9)), 35)
    cam("CAM_wm_c_front_eye", top + fwd * 21 + rgt * 3 + Vector((0, 0, -N_ST * RISE + 1.6)), top + Vector((0, 0, 8.5)), 24)
    cam("CAM_wm_d_pedestal", top + fwd * 8.5 + rgt * 1.5 + Vector((0, 0, 1.0)), top + fwd * 2.7 + Vector((0, 0, 2.6)), 32)
    cam("CAM_wm_e_capital", top + fwd * 30 - rgt * 9 + Vector((0, 0, 1.2)), top + Vector((0, 0, 19.5)), 110)
    cam("CAM_wm_f_wing_pier", top + fwd * 9 + rgt * 10 + Vector((0, 0, 0.6)), top + rgt * 7.5 + Vector((0, 0, 2.2)), 30)
    cam("CAM_wm_g_side_tamil", top - rgt * 26 - fwd * 2 + Vector((0, 0, 1.0)), top + Vector((0, 0, 9.0)), 30)
    return C


# ============================================================================ helpers
def _xf(gsrc, at, ang):
    """copy of a G rotated by ang about z and moved to at (x, y)"""
    import importlib
    out = type(gsrc)()
    ca, sa = math.cos(ang), math.sin(ang)
    out.v = [(at[0] + x * ca - y * sa, at[1] + x * sa + y * ca, z) for x, y, z in gsrc.v]
    out.f = list(gsrc.f)
    out.m = list(gsrc.m)
    return out


def _smooth_by_angle(me, deg):
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(deg)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0) > lim:
            e.smooth = False
    bm.to_mesh(me)
    bm.free()


def _offset_ring(ring, d):
    """offset a closed ccw ring by d (negative = inward) along vertex normals"""
    n = len(ring)
    out = np.zeros_like(ring)
    for k in range(n):
        a, b = ring[k - 1], ring[(k + 1) % n]
        t = b - a
        t = t / (np.linalg.norm(t) + 1e-12)
        nrm = np.array([t[1], -t[0]])
        out[k] = ring[k] + nrm * d
    return out


def _ccw(q):
    return sum(q[k - 1][0] * q[k][1] - q[k][0] * q[k - 1][1] for k in range(len(q))) > 0


def _post(g, p, z, mat):
    x, y = p
    g.box(x - 0.19, x + 0.19, y - 0.19, y + 0.19, z - 0.05, z + 0.98, mat)
    g.box(x - 0.24, x + 0.24, y - 0.24, y + 0.24, z + 0.98, z + 1.06, mat)
    g.box(x - 0.15, x + 0.15, y - 0.15, y + 0.15, z + 1.06, z + 1.14, mat)


def _x_panel(g, pa, pb, za, zb, mat):
    """precast panel between two posts: plinth, bottom + top rails and an X of two diagonal bars"""
    a = np.asarray(pa, float)
    b = np.asarray(pb, float)
    d = b - a
    Lh = np.linalg.norm(d)
    if Lh < 0.6:
        return
    t = d / Lh
    n = np.array([-t[1], t[0]])
    a2, b2 = a + t * 0.19, b - t * 0.19
    z0 = min(za, zb)

    def slab(p0, p1, zlo, zhi, th):
        q = [p0 - n * th, p1 - n * th, p1 + n * th, p0 + n * th]
        lo = [(x, y, zlo) for x, y in q]
        hi = [(x, y, zhi) for x, y in q]
        for k in range(4):
            j = (k + 1) % 4
            g.face([lo[k], lo[j], hi[j], hi[k]], mat)
        g.face(hi, mat)
    slab(a2, b2, z0 - 0.05, z0 + 0.30, 0.13)
    slab(a2, b2, z0 + 0.30, z0 + 0.38, 0.09)
    slab(a2, b2, z0 + 0.84, z0 + 0.94, 0.10)
    # X bars as thin quads boxes (rotated in the panel plane)
    for (u0, v0), (u1, v1) in (((0.0, 0.38), (1.0, 0.84)), ((0.0, 0.84), (1.0, 0.38))):
        p0 = a2 + (b2 - a2) * u0
        p1 = a2 + (b2 - a2) * u1
        w = 0.05
        za0, za1 = z0 + v0, z0 + v1
        dz = np.array([0, 0, 1.0])
        P0 = np.array([p0[0], p0[1], za0])
        P1 = np.array([p1[0], p1[1], za1])
        ax = P1 - P0
        ax = ax / np.linalg.norm(ax)
        up = np.cross(np.array([n[0], n[1], 0.0]), ax)
        up = up / np.linalg.norm(up)
        nn = np.array([n[0], n[1], 0.0])
        corners = []
        for P in (P0, P1):
            corners.append([P - up * w - nn * 0.05, P + up * w - nn * 0.05, P + up * w + nn * 0.05, P - up * w + nn * 0.05])
        c0, c1 = corners
        for k in range(4):
            j = (k + 1) % 4
            g.face([tuple(c0[k]), tuple(c0[j]), tuple(c1[j]), tuple(c1[k])], mat)


def _oriented_pillar(g, p, ang, z0, z1, hw, mat):
    ax = (math.cos(ang), math.sin(ang))
    ay = (-ax[1], ax[0])
    g.oriented_box(p, ax, ay, hw, hw, z0, z1, mat)
    g.oriented_box(p, ax, ay, hw + 0.05, hw + 0.05, z1 - 0.12, z1, mat)


def _beam_along(g, pts, z0, z1, hw, mat):
    pts = [np.asarray(p, float) for p in pts]
    for a, b in zip(pts[:-1], pts[1:]):
        d = b - a
        Lh = np.linalg.norm(d)
        if Lh < 1e-6:
            continue
        t = d / Lh
        c = (a + b) / 2
        g.oriented_box((c[0], c[1]), (t[0], t[1]), (-t[1], t[0]), Lh / 2 + 0.01, hw, z0, z1, mat)
