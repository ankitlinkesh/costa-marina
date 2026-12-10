"""Element 5 landmark: Chepauk Palace (Paul Benfield, 1768): Kalas Mahal (south) and Humayun Mahal (north), as restored
(red lime plaster, white trim).

Designed from the reference photos (reference/05_landmarks/chepauk_*: street views of the restored ranges, the c.1905
postcard for the central gateway tower). Each range follows its real OSM outline (ways 31897161, 31897159); the annexes
in the plot (ways 31897166, 364109488, 31897160) are plainer two-storey blocks in the same red.
Every outline edge longer than 6 m becomes an arcaded facade:
    ground floor  pointed-horseshoe arches with white outlines into a dark verandah, white plinth band
    upper floor   open verandah of cusped arches on slender columns, white lattice balustrade, white back wall with
                  arched doors
    top           ochre-and-white frieze band, white cornice, stepped merlons; pinnacle turrets with little onion caps
                  at the corners and every ~16 m; white onion domes on the end corners
Gateway tower on the link between the two Mahals: three storeys, a tall pointed arch, flanking minarets, a domed top.
"""
import math
import re

import bpy
import numpy as np
from mathutils import Vector

IDS = {31897161: "kalas", 31897159: "humayun", 31897166: "annex_w", 364109488: "annex_e", 31897160: "annex_ne"}


def _rings(X):
    out = {}
    for w in X.osm["Chepauk Palace"]:
        i = w["props"].get("osm_id")
        if w["layer"] == "buildings" and i in IDS and IDS[i] not in out:
            nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", w["wkt"])]
            pts = np.array(nums).reshape(-1, 2)
            if np.allclose(pts[0], pts[-1]):
                pts = pts[:-1]
            if sum(pts[k - 1][0] * pts[k][1] - pts[k][0] * pts[k - 1][1] for k in range(len(pts))) < 0:
                pts = pts[::-1]                                  # ccw: outward normal on the right of travel
            out[IDS[i]] = pts
    return out


def build(X):
    E = X.E
    C = X.coll("LM_ChepaukPalace", X.C_LM)
    M = {
        "red": E.L.plaster_material("M5_CP_RedLime", "paint", peel_amt=0.01, mould=0.12, fade=0.04),
        "white": E.textured("M5_CP_WhiteTrim", "painted_plaster_wall", 2.0, (1.0, 1.0, 0.98), ao_grime=0.5),
        "ochre": E.flat("M5_CP_OchreFrieze", (0.72, 0.56, 0.34), 0.7, noise_dirt=0.4),
        "dark": E.flat("M5_CP_Verandah", (0.06, 0.05, 0.045), 0.9),
        "win": E.window_material("M5_CP_Window", frame=(0.45, 0.16, 0.12)),
        "dome": E.flat("M5_CP_Dome", (0.92, 0.91, 0.88), 0.45, noise_dirt=0.5),
        "brass": E.flat("M5_CP_Finial", (0.60, 0.46, 0.22), 0.35, 1.0),
        "gran": E.granite("M5_CP_Plinth", (0.70, 0.69, 0.66), block=(1.2, 0.5), streaks=0.3),
        "lawn": E.lawn("M5_CP_Lawn"),
    }
    PL, G1, G2 = 0.6, 6.2, 11.8                  # plinth top, first floor, roof
    rings = _rings(X)

    def block(key, pts, arcaded=True):
        zg = min(float(E.L.zat(*p)) for p in pts) - 0.05
        g = E.G()
        n = len(pts)
        g.poly_prism([tuple(p) for p in pts], -0.6, PL, "gran")
        cornerz = []
        for k in range(n):
            a, b_ = pts[k], pts[(k + 1) % n]
            Le = float(np.linalg.norm(b_ - a))
            u = (b_ - a) / Le
            fa = E.Fa(((a + b_) / 2).tolist(), u.tolist())
            ua, ub = -Le / 2, Le / 2
            nb = int(Le / 3.7) if (arcaded and Le > 6.0) else 0
            if nb:
                pitch = Le / nb
                lo, up = [], []
                for i in range(nb):
                    cu = ua + pitch * (i + 0.5)
                    lo.append((cu - pitch / 2, cu + pitch / 2, E.horseshoe(cu, pitch * 0.58, PL, 3.6, 0.18, 0.22, 16),
                               "recess", 2.4, "dark", "white"))
                    up.append((cu - pitch / 2, cu + pitch / 2, E.horseshoe(cu, pitch * 0.72, G1 + 0.25, 9.3, 0.22, 0.26, 18),
                               "recess", 2.8, "white", "white"))
                for bays, z0, z1 in ((lo, PL, G1), (up, G1, G2)):
                    u_ = ua
                    for bb in bays:
                        E.bay(g, fa, bb[0], bb[1], z0, z1, 0.6, "red", loop=bb[2], kind=bb[3], depth=bb[4],
                              back_mat=bb[5], rev_mat=bb[6])
                for i in range(nb):
                    cu = ua + pitch * (i + 0.5)
                    E.voussoirs(g, fa, cu, pitch * 0.58, 3.6, ["white"], 0.18, 0.22, width=0.14, n=14, proud=0.04)
                    E.voussoirs(g, fa, cu, pitch * 0.72, 9.3, ["white"], 0.22, 0.26, width=0.12, n=14, proud=0.04)
                    # lattice balustrade + door at the back of the upper verandah
                    E.band(g, fa, cu - pitch * 0.36, cu + pitch * 0.36, G1 + 0.25, G1 + 1.25, 0.06, "white", w0=-0.35)
                    dl = E.horseshoe(cu, 1.1, G1 + 0.25, G1 + 2.6, 0.15, 0.2, 12)
                    g.face([fa.p(uu, zz, -2.78) for uu, zz in dl], "win")
                    # slender column between upper arches
                    if i > 0:
                        p = fa.p(cu - pitch / 2, 0, -0.05)
                        g.cyl(p[0], p[1], G1 + 0.25, 8.9, 0.13, "white", n=10)
                        g.cyl(p[0], p[1], 8.9, 9.25, 0.13, "white", n=10, r1=0.24)
            else:
                # plain wall with arched windows on both floors
                nw = max(int(Le / 3.4), 1) if Le > 2.5 else 0
                for z0, z1, zb, zs in ((PL, G1, 1.6, 3.9), (G1, G2, 7.2, 9.4)):
                    if nw == 0:
                        E.bay(g, fa, ua, ub, z0, z1, 0.6, "red")
                        continue
                    pitch = Le / nw
                    for i in range(nw):
                        cu = ua + pitch * (i + 0.5)
                        E.bay(g, fa, cu - pitch / 2, cu + pitch / 2, z0, z1, 0.6, "red",
                              loop=E.horseshoe(cu, 1.2, zb, zs, 0.18, 0.2, 12), kind="window", depth=0.3,
                              back_mat="win", rev_mat="white")
                        E.voussoirs(g, fa, cu, 1.2, zs, ["white"], 0.18, 0.2, width=0.12, n=12, proud=0.04)
            if Le > 0.5:
                E.band(g, fa, ua, ub, PL, PL + 0.35, 0.08, "white")
                E.band(g, fa, ua, ub, G1 - 0.1, G1 + 0.25, 0.14, "white")
                E.band(g, fa, ua, ub, G2 - 0.7, G2 - 0.25, 0.06, "ochre")
                E.band(g, fa, ua - 0.1, ub + 0.1, G2 - 0.25, G2 + 0.25, 0.30, "white")
                E.merlons(g, fa, ua, ub, G2 + 0.25, "white", pitch=0.7, h=0.75)
            cornerz.append(a)
        g.poly_prism([tuple(p) for p in pts], G2 - 0.3, G2 - 0.1, "gran")   # roof deck
        # pinnacles: every corner and every ~16 m along long edges; onion domes on the convex corners of the palaces
        for k in range(n):
            a, b_ = pts[k], pts[(k + 1) % n]
            Le = float(np.linalg.norm(b_ - a))
            spots = [a] + [a + (b_ - a) * t for t in np.linspace(0, 1, int(Le / 16) + 2)[1:-1]]
            for s_ in spots:
                g.box(s_[0] - 0.45, s_[0] + 0.45, s_[1] - 0.45, s_[1] + 0.45, G2 - 0.3, G2 + 1.9, "red")
                g.box(s_[0] - 0.55, s_[0] + 0.55, s_[1] - 0.55, s_[1] + 0.55, G2 + 1.9, G2 + 2.1, "white")
                g.lathe(E.onion(0.42, G2 + 2.1, 0.9, 1.0, 1.1, 10), "dome", n=12, cx=float(s_[0]), cy=float(s_[1]))
                g.lathe([(0.05, G2 + 3.0), (0.02, G2 + 3.5)], "brass", n=6, cx=float(s_[0]), cy=float(s_[1]))
        if arcaded:
            prev = pts[-1]
            for k in range(n):
                a, nxt = pts[k], pts[(k + 1) % n]
                e0, e1 = a - prev, nxt - a
                convex = (e0[0] * e1[1] - e0[1] * e1[0]) > 0
                if convex and min(np.linalg.norm(e0), np.linalg.norm(e1)) > 8:
                    g.cyl(float(a[0]), float(a[1]), G2 - 0.3, G2 + 2.6, 2.0, "red", n=8)
                    g.cyl(float(a[0]), float(a[1]), G2 + 2.6, G2 + 3.0, 2.25, "white", n=8)
                    g.lathe(E.onion(1.9, G2 + 3.0, 3.4, 0.95, 1.08), "dome", n=32, cx=float(a[0]), cy=float(a[1]))
                    g.lathe([(0.15, G2 + 6.35), (0.22, G2 + 6.6), (0.04, G2 + 7.6)], "brass", n=10, cx=float(a[0]),
                            cy=float(a[1]))
                prev = a
        me = g.build(f"LM_CP_{key}", {k: M[k] for k in set(g.m)})
        ob = E.new_obj(f"LM_CP_{key}", me, C, (0, 0, zg))
        ob["paint"] = E.srgb((0.58, 0.19, 0.16))
        ob["hroof"] = G2
        E.smooth_by_angle(me, 40.0)
        return ob, me, zg

    report = {}
    for key, pts in rings.items():
        ob, me, zg = block(key, pts, arcaded=key in ("kalas", "humayun"))
        report[key] = sum(len(p.vertices) - 2 for p in me.polygons)

    # gateway tower on the link between the Mahals (the south outline's northern spur)
    k_ = rings["kalas"]
    spur = k_[np.argsort(-k_[:, 1])[:4]]
    c = spur.mean(0)
    e = rings["humayun"][1] - rings["humayun"][0]
    ang = math.atan2(e[1], e[0])
    zg = float(E.L.zat(*c)) - 0.05
    g = E.G()
    hx, hy = 7.0, 5.0
    g.box(-hx - 0.3, hx + 0.3, -hy - 0.3, hy + 0.3, -0.6, PL, "gran")
    for sgn in (-1, 1):
        fa = E.Fa((0, sgn * hy), (1, 0) if sgn < 0 else (-1, 0))
        E.bay(g, fa, -hx, hx, PL, 14.0, 0.8, "red", loop=E.horseshoe(0, 5.0, PL, 9.0, 0.12, 0.35, 20), kind="recess",
              depth=3.0, back_mat="dark", rev_mat="white")
        E.voussoirs(g, fa, 0, 5.0, 9.0, ["white"], 0.12, 0.35, width=0.35, n=18, proud=0.06)
        E.bay(g, fa, -hx, hx, 14.0, 22.0, 0.8, "red", loop=E.horseshoe(0, 2.2, 16.0, 19.4, 0.15, 0.25, 14),
              kind="window", depth=0.4, back_mat="win", rev_mat="white")
        for z in (14.0, 22.0):
            E.band(g, fa, -hx - 0.1, hx + 0.1, z, z + 0.35, 0.25, "white")
        E.merlons(g, fa, -hx, hx, 22.35, "white", pitch=0.7, h=0.8)
    for sgn in (-1, 1):
        fa = E.Fa((sgn * hx, 0), (0, sgn))
        E.bay(g, fa, -hy, hy, PL, 22.0, 0.8, "red")
        E.merlons(g, fa, -hy, hy, 22.35, "white", pitch=0.7, h=0.8)
    g.box(-hx, hx, -hy, hy, 21.8, 22.0, "gran")
    for sx in (-1, 1):
        for sy in (-1, 1):
            px, py = sx * (hx + 0.2), sy * (hy + 0.2)
            g.cyl(px, py, PL, 27.0, 0.95, "red", n=8)
            for z in (14.0, 22.0, 27.0):
                g.cyl(px, py, z, z + 0.3, 1.1, "white", n=8)
            g.lathe(E.onion(0.9, 27.3, 1.8, 1.0, 1.1, 14), "dome", n=16, cx=px, cy=py)
            g.lathe([(0.06, 29.1), (0.03, 29.9)], "brass", n=6, cx=px, cy=py)
    g.cyl(0, 0, 22.0, 24.0, 3.0, "red", n=16)
    g.cyl(0, 0, 24.0, 24.4, 3.3, "white", n=16)
    g.lathe(E.onion(3.0, 24.4, 4.6, 0.95, 1.08), "dome", n=48)
    g.lathe([(0.2, 29.0), (0.3, 29.3), (0.05, 31.0)], "brass", n=10)
    me = g.build("LM_CP_gateway", {k: M[k] for k in set(g.m)})
    ob = E.new_obj("LM_CP_Gateway", me, C, (float(c[0]), float(c[1]), zg), ang)
    ob["paint"] = E.srgb((0.58, 0.19, 0.16))
    ob["hroof"] = 22.0
    E.smooth_by_angle(me, 40.0)
    report["gateway"] = sum(len(p.vertices) - 2 for p in me.polygons)

    # plot ground: lawn over element 6's Chepauk plot (the buildings stand on it)
    ring = np.asarray(X.plan["landmark_plots"]["Chepauk Palace"]["ring"])
    if np.allclose(ring[0], ring[-1]):
        ring = ring[:-1]
    from mathutils.geometry import delaunay_2d_cdt
    isl = E.PolyTest(ring)
    xs = np.arange(ring[:, 0].min() + 1, ring[:, 0].max(), 2.0)
    ys = np.arange(ring[:, 1].min() + 1, ring[:, 1].max(), 2.0)
    Gp = np.array([(x, y) for x in xs for y in ys])
    Gp = Gp[isl.contains_points(Gp)]
    pts = [tuple(p) for p in ring] + [tuple(p) for p in Gp]
    nr = len(ring)
    vs, _, fs, _, _, _ = delaunay_2d_cdt([Vector(p) for p in pts], [(k, (k + 1) % nr) for k in range(nr)],
                                         [list(range(nr))], 2, 1e-6)
    v3 = [(v.x, v.y, float(E.L.zat(v.x, v.y)) + 0.04) for v in vs]
    lm = bpy.data.meshes.new("LM_CP_lawn")
    lm.from_pydata(v3, [], [list(f) for f in fs])
    uvl = lm.uv_layers.new(name="UVMap")
    for lp in lm.loops:
        uvl.data[lp.index].uv = v3[lp.vertex_index][:2]
    lm.materials.append(M["lawn"])
    E.new_obj("LM_CP_Lawn", lm, C)
    X.report["Chepauk Palace"] = {"tris": report}

    # cameras: Wallajah Road / Kamarajar Salai side views like the reference photos
    kc = rings["kalas"].mean(0)
    hc = rings["humayun"].mean(0)
    mid = Vector(((kc[0] + hc[0]) / 2, (kc[1] + hc[1]) / 2, zg))
    for name, off, tgt, lens in (("CAM_cp_a_overview", (150, -90, 70), (0, 0, 8), 30),
                                 ("CAM_cp_b_kalas_street", (95, -60, 0), (-15, -40, 9), 28),
                                 ("CAM_cp_c_gateway", (-45, 8, 0), (0, 0, 14), 30),
                                 ("CAM_cp_d_verandah_close", None, None, 32)):
        if off is None:
            e_ = rings["kalas"]
            i = int(np.argmax([np.linalg.norm(e_[(k + 1) % len(e_)] - e_[k]) for k in range(len(e_))]))
            a, b_ = e_[i], e_[(i + 1) % len(e_)]
            u = (b_ - a) / np.linalg.norm(b_ - a)
            nrm = np.array([u[1], -u[0]])
            m_ = (a + b_) / 2
            eye = m_ + nrm * 14 + u * 10
            ez = (X.surf_z(*eye) or float(E.L.zat(*eye))) + 1.6
            X.camera(name, (eye[0], eye[1], ez), (m_[0] - u[0] * 4, m_[1] - u[1] * 4, zg + 7.5), lens)
            continue
        base = Vector((float(c[0]), float(c[1]), zg)) if name == "CAM_cp_c_gateway" else mid
        eye = base + Vector(off)
        if off[2] == 0:
            eye.z = (X.surf_z(eye.x, eye.y) or float(E.L.zat(eye.x, eye.y))) + 1.6
        X.camera(name, eye, base + Vector(tgt), lens)
    return C
