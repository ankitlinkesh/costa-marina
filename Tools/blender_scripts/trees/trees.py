"""The 20 designed tree species of Project A (Chennai / East Coast Road vegetation, stylised). See tree_lib.py for the material naming."""
import math
import random

from tree_lib import (Mesh, add, card, cross, dot, frond, jitter_hex, lerp, mul, norm, rot_about, sub, tube)

TAU = 2 * math.pi

# kind: branchy | conifer | palm | fanpalm | banana ; the first 20 entries get engine species ids 14..33 in this order.
SPECIES = [
    dict(name="mango", kind="branchy", bark="5a4a3a", trunk_h=1.7, trunk_r=0.34, crown_r=5.0, limbs=5, limb_elev=48, depth=2, cards=640, leaf_r=1.2,
         leaf_size=1.05, leaf_styles=[(0, 1.0)], leaf_cols=["2f5a24", "3b6a2a", "28501f"], droop=0.35, shell=0.35, collide=34),
    dict(name="neem", kind="branchy", bark="6b5a48", trunk_h=2.2, trunk_r=0.30, crown_r=4.4, limbs=6, limb_elev=55, depth=2, cards=720, leaf_r=1.0,
         leaf_size=1.1, leaf_styles=[(4, 1.0)], leaf_cols=["5a8a38", "4f7e30", "68964a"], droop=0.25, shell=0.3, collide=28),
    dict(name="tamarind", kind="branchy", bark="4a3d33", trunk_h=2.0, trunk_r=0.40, crown_r=5.6, limbs=6, limb_elev=52, depth=2, cards=780, leaf_r=1.2,
         leaf_size=1.1, leaf_styles=[(4, 1.0)], leaf_cols=["3c6a2c", "2f5a24", "456f30"], droop=0.3, shell=0.4, collide=38),
    dict(name="peepal", kind="branchy", bark="7a6e60", trunk_h=2.6, trunk_r=0.36, crown_r=5.6, limbs=6, limb_elev=50, depth=2, cards=560, leaf_r=1.3,
         leaf_size=0.75, leaf_styles=[(3, 1.0)], leaf_cols=["4a7a2e", "58862f", "3f6c28"], droop=0.4, shell=0.25, collide=36),
    dict(name="rain_tree", kind="branchy", bark="544538", trunk_h=3.0, trunk_r=0.50, crown_r=9.0, limbs=6, limb_elev=28, depth=2, cards=900, leaf_r=1.4,
         leaf_size=1.2, leaf_styles=[(4, 0.8), (0, 0.2)], leaf_cols=["4d7a30", "3f6a28", "5a8a38"], droop=0.2, shell=0.3, collide=46, flat=0.55),
    dict(name="banyan", kind="branchy", bark="6e6254", trunk_h=3.2, trunk_r=0.55, crown_r=9.5, limbs=7, limb_elev=30, depth=2, cards=900, leaf_r=1.4,
         leaf_size=0.9, leaf_styles=[(3, 0.6), (0, 0.4)], leaf_cols=["3a6a2a", "2f5a24", "487a30"], droop=0.3, shell=0.3, collide=60, roots=9, flat=0.6),
    dict(name="jamun", kind="branchy", bark="5e5046", trunk_h=3.2, trunk_r=0.32, crown_r=3.6, limbs=6, limb_elev=66, depth=2, cards=600, leaf_r=1.0,
         leaf_size=1.0, leaf_styles=[(0, 1.0)], leaf_cols=["26501f", "2f5a24", "1f4a1a"], droop=0.2, shell=0.35, collide=30),
    dict(name="pongamia", kind="branchy", bark="665848", trunk_h=2.2, trunk_r=0.30, crown_r=5.0, limbs=5, limb_elev=44, depth=2, cards=640, leaf_r=1.2,
         leaf_size=1.0, leaf_styles=[(0, 0.5), (4, 0.5)], leaf_cols=["4a7a30", "5a8a38", "3f6c28"], droop=0.32, shell=0.3, collide=30),
    dict(name="ashoka", kind="conifer", bark="5a4a3a", trunk_h=9.0, trunk_r=0.20, crown_r=2.0, whorls=16, branch_len=2.2, cards=520, leaf_size=1.2,
         leaf_cols=["2c5a26", "366630", "244f20"], style=2, droop=0.9, collide=22),
    dict(name="coconut_a", kind="palm", bark="7a6a58", height=12.0, trunk_r=0.20, lean=0.10, fronds=16, frond_len=4.6, frond_w=0.95, collide=20,
         frond_cols=["4e7026", "58802c", "465f20"], nuts=6),
    dict(name="coconut_b", kind="palm", bark="76675a", height=14.5, trunk_r=0.19, lean=0.30, fronds=14, frond_len=4.8, frond_w=0.95, collide=19,
         frond_cols=["4a6c24", "56802a", "40581e"], nuts=7),
    dict(name="palmyra", kind="fanpalm", bark="5a4c40", height=10.5, trunk_r=0.26, fronds=34, frond_len=1.9, frond_w=0.6, collide=26,
         frond_cols=["5b7a2e", "4e6c28", "66863a"]),
    dict(name="areca", kind="palm", bark="9a9078", height=9.0, trunk_r=0.075, lean=0.05, fronds=7, frond_len=2.6, frond_w=0.6, collide=8,
         frond_cols=["4f7a2e", "5a8a34"], nuts=0, ringed=True),
    dict(name="casuarina", kind="conifer", bark="6a5a4a", trunk_h=15.5, trunk_r=0.20, crown_r=3.2, whorls=34, branch_len=3.4, cards=900, leaf_size=1.1,
         leaf_cols=["556a46", "4a603e", "62784e"], style=2, droop=1.1, collide=18),
    dict(name="gulmohar", kind="branchy", bark="5a4a3c", trunk_h=2.5, trunk_r=0.34, crown_r=7.6, limbs=6, limb_elev=30, depth=2, cards=800, leaf_r=1.3,
         leaf_size=1.1, leaf_styles=[(4, 1.0)], leaf_cols=["4f8a30", "3f7a28", "5a9438"], droop=0.2, shell=0.3, collide=34, flat=0.5,
         bloom=(1, ["d83a1e", "e2501f", "c4301a"], 0.55)),
    dict(name="jacaranda", kind="branchy", bark="5e5042", trunk_h=3.0, trunk_r=0.26, crown_r=5.2, limbs=6, limb_elev=46, depth=2, cards=760, leaf_r=1.1,
         leaf_size=1.0, leaf_styles=[(4, 1.0)], leaf_cols=["4f8030", "5a8e38", "407028"], droop=0.3, shell=0.3, collide=26,
         bloom=(1, ["9a74d2", "8a64c8", "a884dc"], 0.6)),
    dict(name="golden_shower", kind="branchy", bark="5e4e40", trunk_h=2.8, trunk_r=0.24, crown_r=4.8, limbs=5, limb_elev=40, depth=2, cards=640, leaf_r=1.2,
         leaf_size=1.0, leaf_styles=[(0, 1.0)], leaf_cols=["4a8030", "3f7028", "56903a"], droop=0.45, shell=0.2, collide=24,
         bloom=(5, ["f0c43a", "e8b830", "f6d050"], 0.5)),
    dict(name="copperpod", kind="branchy", bark="62523f", trunk_h=3.0, trunk_r=0.30, crown_r=6.0, limbs=6, limb_elev=40, depth=2, cards=720, leaf_r=1.3,
         leaf_size=1.1, leaf_styles=[(4, 1.0)], leaf_cols=["4a7e2e", "3f6e28", "56903a"], droop=0.25, shell=0.3, collide=30,
         bloom=(1, ["e8b81e", "f0c42a", "d8a418"], 0.42)),
    dict(name="frangipani", kind="branchy", bark="8a7e70", trunk_h=1.1, trunk_r=0.28, crown_r=3.0, limbs=5, limb_elev=52, depth=1, cards=260, leaf_r=0.9,
         leaf_size=0.85, leaf_styles=[(3, 1.0)], leaf_cols=["3f7a2a", "4a8632", "356a24"], droop=0.35, shell=0.1, collide=24, thick=1.5,
         bloom=(1, ["f4eee0", "f2c8d4", "f8e8a0"], 0.4)),
    dict(name="banana", kind="banana", bark="9ab070", height=3.4, stems=3, leaves=9, leaf_len=2.5, leaf_w=0.95, collide=0,
         leaf_cols=["5a9a34", "4e8a2c", "68a640"]),
]


def pick(rng, items):
    r = rng.random() * sum(w for _, w in items)
    for v, w in items:
        r -= w
        if r <= 0:
            return v
    return items[-1][0]


def _grow(m, rng, P, start, d, length, radius, depth, tips, bark):
    """One curved branch; sub-branches at 40 / 70 / 100 % when depth > 0, otherwise a leaf tip."""
    pts, radii = [start], [radius]
    cur, dirv = start, norm(d)
    n = 4
    for i in range(1, n + 1):
        t = i / n
        dirv = norm(add(add(dirv, (rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), -P["droop"] * 0.18 * t)),
                        (0.0, 0.0, 0.0)))
        cur = add(cur, mul(dirv, length / n))
        pts.append(cur)
        radii.append(radius * (1.0 - 0.55 * t))
    tube(m, bark, pts, radii, sides=5 if depth else 4)
    end = pts[-1]
    if depth <= 0:
        tips.append((end, dirv))
        return
    for t in (0.55, 1.0):
        base = pts[min(int(round(t * n)), n)]
        for s in (-1, 1) if t < 1.0 else (0,):
            ax = (0.0, 0.0, 1.0)
            side = rot_about(norm((dirv[0], dirv[1], 0.0)) if abs(dirv[2]) < 0.95 else (1.0, 0.0, 0.0), ax, s * math.radians(rng.uniform(35, 65)))
            nd = norm(add(mul(side, 0.8), mul(dirv, 0.5)))
            nd = norm(add(nd, (0.0, 0.0, 0.25)))
            _grow(m, rng, P, base, nd, length * rng.uniform(0.45, 0.62), radius * 0.4 * (1.0 if t < 1.0 else 0.8), depth - 1, tips, bark)
        if t == 1.0:
            tips.append((end, dirv))


def branchy(rng, P):
    m = Mesh()
    bark = "bark_" + P["bark"]
    H, r0 = P["trunk_h"], P["trunk_r"] * P.get("thick", 1.0)
    az0 = rng.uniform(0, TAU)
    lean = rng.uniform(0.02, 0.09)
    pts, radii = [], []
    n = 7
    for i in range(n + 1):
        t = i / n
        off = lean * H * t * t
        pts.append((math.cos(az0) * off + rng.uniform(-0.04, 0.04) * t, math.sin(az0) * off + rng.uniform(-0.04, 0.04) * t, H * t - (0.25 if i == 0 else 0.0)))
        radii.append(r0 * (1.0 - 0.3 * t) * (1.35 if i <= 1 else 1.0))
    tube(m, bark, pts, radii, sides=9)
    fork = pts[-1]
    tips = []
    nl = P["limbs"]
    flat = P.get("flat", 0.0)
    roots = []
    for i in range(nl):
        az = i * TAU / nl + rng.uniform(-0.35, 0.35)
        elev = math.radians(P["limb_elev"] + rng.uniform(-9, 9)) * (1.0 - flat * 0.4)
        L = P["crown_r"] * 0.72 * rng.uniform(0.8, 1.05)
        d = (math.cos(az) * math.cos(elev), math.sin(az) * math.cos(elev), math.sin(elev))
        _grow(m, rng, P, fork, d, L, r0 * 0.62, P["depth"], tips, bark)
        if P.get("roots") and i < P["roots"]:
            roots.append((add(fork, mul((d[0], d[1], 0.0), L * rng.uniform(0.45, 0.85))), az))
    if flat < 0.45:                                                # a central leader gives the crown its height
        _grow(m, rng, P, fork, (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), 1.0), P["crown_r"] * 0.85, r0 * 0.5, P["depth"], tips, bark)
    # crown frame for the shell normals
    xs = [t[0][0] for t in tips]
    ys = [t[0][1] for t in tips]
    zs = [t[0][2] for t in tips]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    zlo, zhi = min(zs), max(zs) + P["leaf_r"]
    cz = 0.5 * (zlo + zhi)
    rx = max(max(abs(x - cx) for x in xs), 1.0) + P["leaf_r"]
    ry = max(max(abs(y - cy) for y in ys), 1.0) + P["leaf_r"]
    rz = max(0.5 * (zhi - zlo), 1.0)
    centre = (cx, cy, cz)

    def shape_normal(pos):
        return norm(((pos[0] - cx) / rx, (pos[1] - cy) / ry, (pos[2] - cz) / rz))
    n_cards = P["cards"]
    n_shell = int(n_cards * P.get("shell", 0.3))
    n_tip = n_cards - n_shell
    bloom = P.get("bloom")
    for k in range(n_tip):
        tp, td = tips[k % len(tips)]
        off = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.7, 1.0))
        c = add(tp, mul(off, P["leaf_r"]))
        _leaf_card(m, rng, P, c, centre, shape_normal, td, bloom)
    for k in range(n_shell):
        while True:
            v = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
            if 0.04 < dot(v, v) <= 1.0:
                break
        v = norm(v)
        f = 0.62 + 0.38 * rng.random() ** 0.5
        c = (cx + v[0] * rx * f, cy + v[1] * ry * f, cz + v[2] * rz * f)
        if c[2] < zlo - 0.3:
            c = (c[0], c[1], zlo - 0.3 + (zlo - 0.3 - c[2]) * 0.25)
        _leaf_card(m, rng, P, c, centre, shape_normal, v, bloom)
    for rp, az in roots:                                           # banyan aerial roots
        top = (rp[0], rp[1], rp[2] * 0.9)
        pts2 = [top, (top[0], top[1], top[2] * 0.55), (top[0], top[1], 0.0)]
        tube(m, bark, pts2, [0.07, 0.09, 0.14], sides=6)
    return m, (cx, cy, cz)


def _leaf_card(m, rng, P, c, centre, shape_normal, out_dir, bloom):
    outward = norm(sub(c, centre)) if dot(sub(c, centre), sub(c, centre)) > 1e-6 else (0.0, 0.0, 1.0)
    use_bloom = bloom and rng.random() < bloom[2]
    if use_bloom:
        style = bloom[0]
        hexs = jitter_hex(rng.choice(bloom[1]), rng, 0.08)
        mat = "bloom%d_%s" % (style, hexs)
        size = P["leaf_size"] * (1.0 if style == 1 else 0.9)
    else:
        style = pick(rng, P["leaf_styles"])
        hexs = jitter_hex(rng.choice(P["leaf_cols"]), rng, 0.1)
        mat = "leaf%d_%s" % (style, hexs)
        size = P["leaf_size"]
    lit = 0.55 + 0.45 * max(0.0, min(1.0, 0.5 + 0.5 * (outward[2])))
    size *= rng.uniform(0.85, 1.2)
    rnd = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
    n_hint = norm(add(add(mul(outward, 0.7), (0.0, 0.0, 0.45)), mul(rnd, 0.5)))
    if style in (3, 5):
        vd = norm(add(add(mul(outward, 0.9), (0.0, 0.0, -P.get("droop", 0.3) * 0.7 if style == 3 else -1.0)), mul(rnd, 0.3)))
        w, h = (size * 0.8, size * 1.1) if style == 3 else (size * 0.5, size * 1.4)
    else:
        vd = norm(add(mul(rnd, 1.0), (0.0, 0.0, -0.2)))
        ang = rng.uniform(0, TAU)
        vd = rot_about(vd, n_hint, ang) if False else vd
        w = h = size * 1.4
    card(m, mat, c, vd, n_hint, w, h, shape_normal(c))


def conifer(rng, P):
    """Tall stem with whorls of drooping needle branches (casuarina, ashoka)."""
    m = Mesh()
    bark = "bark_" + P["bark"]
    H = P["trunk_h"]
    pts = [(0.03 * math.sin(i * 0.9), 0.02 * i / 6, H * i / 6) for i in range(7)]
    tube(m, bark, pts, [P["trunk_r"] * (1.25 if i == 0 else 1.0 - 0.8 * i / 6) for i in range(7)], sides=7)
    W = P["whorls"]
    per = max(1, P["cards"] // (W * 3))
    cz = H * 0.6
    for w in range(W):
        t = 0.28 + 0.72 * (w / max(W - 1, 1))
        z = H * t
        reach = P["branch_len"] * (1.0 - 0.7 * ((t - 0.28) / 0.72) ** 1.2) + 0.5
        nb = 5
        for b in range(nb):
            az = b * TAU / nb + w * 0.9 + rng.uniform(-0.3, 0.3)
            d = (math.cos(az), math.sin(az), 0.0)
            start = (pts[min(int(t * 6), 6)][0], pts[min(int(t * 6), 6)][1], z)
            bp = [start, add(start, mul(d, reach * 0.5)), add(add(start, mul(d, reach)), (0.0, 0.0, -P["droop"] * 0.3))]
            tube(m, bark, bp, [0.03, 0.022, 0.012], sides=4)
            for k in range(per):
                f = 0.35 + 0.65 * k / max(per - 1, 1)
                c = add(add(start, mul(d, reach * f)), (rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), -P["droop"] * 0.25 * f))
                outward = norm((d[0], d[1], 0.0))
                hexs = jitter_hex(rng.choice(P["leaf_cols"]), rng, 0.1)
                nh = norm(add(add(mul(outward, 0.6), (0.0, 0.0, 0.5)), (rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4))))
                vd = norm(add(mul(outward, 0.6), (0.0, 0.0, -P["droop"])))
                sh = norm((c[0] / (reach + 1.0), c[1] / (reach + 1.0), (c[2] - cz) / (H * 0.5)))
                card(m, "leaf%d_%s" % (P["style"], hexs), c, vd, nh, P["leaf_size"] * rng.uniform(0.9, 1.2), P["leaf_size"] * 1.5, sh)
    return m, (0.0, 0.0, cz)


def palm(rng, P):
    m = Mesh()
    bark = "bark_" + P["bark"]
    H, r0 = P["height"], P["trunk_r"]
    az = rng.uniform(0, TAU)
    lean = P["lean"]
    n = 14
    pts, radii = [], []
    for i in range(n + 1):
        t = i / n
        off = lean * H * (0.55 * t * t - 0.15 * t ** 3)
        pts.append((math.cos(az) * off, math.sin(az) * off, H * t))
        ring = 1.0 + (0.06 if (i % 2 == 0) else 0.0) if P.get("ringed") else 1.0
        radii.append(r0 * (1.0 - 0.32 * math.sqrt(t)) * ring * (1.5 if i == 0 else 1.0))
    tube(m, bark, pts, radii, sides=8, uv_scale=1.0)
    top = pts[-1]
    for i in range(P["fronds"]):
        a = i * 137.5 + rng.uniform(-12, 12)
        d = (math.cos(math.radians(a)), math.sin(math.radians(a)), 0.0)
        age = (i % 3) / 2.0 + rng.uniform(-0.15, 0.15)
        elev = 55 * (1 - age) + (-5) * age
        L = P["frond_len"] * rng.uniform(0.9, 1.1) * (0.85 + 0.15 * age)
        mat = "frond_" + jitter_hex(rng.choice(P["frond_cols"]), rng, 0.06)
        frond(m, mat, add(top, mul(d, 0.12)), d, L, elev, 55 + 40 * age, P["frond_w"], 28.0)
    for i in range(P.get("nuts", 0)):
        a = rng.uniform(0, TAU)
        c = add(top, (math.cos(a) * 0.26, math.sin(a) * 0.26, -0.45 - rng.random() * 0.25))
        tube(m, "solid_606a22", [add(c, (0, 0, -0.1)), add(c, (0, 0, 0.12))], [0.11, 0.11], sides=6)
    return m, (top[0], top[1], top[2] - 1.0)


def fanpalm(rng, P):
    m = Mesh()
    bark = "bark_" + P["bark"]
    H, r0 = P["height"], P["trunk_r"]
    pts = [(0.05 * math.sin(i * 0.7), 0.03 * i / 8, H * i / 8) for i in range(9)]
    tube(m, bark, pts, [r0 * (1.35 if i == 0 else 1.0 - 0.25 * i / 8) for i in range(9)], sides=9)
    top = pts[-1]
    for i in range(P["fronds"]):
        a = i * 137.5 + rng.uniform(-8, 8)
        d = (math.cos(math.radians(a)), math.sin(math.radians(a)), 0.0)
        elev = rng.uniform(15, 80)
        mat = "frond_" + jitter_hex(rng.choice(P["frond_cols"]), rng, 0.06)
        frond(m, mat, add(top, mul(d, 0.1)), d, P["frond_len"] * rng.uniform(0.85, 1.1), elev, 25 + (80 - elev) * 0.3, P["frond_w"], 12.0, seg=6)
    return m, (top[0], top[1], top[2] - 0.5)


def banana(rng, P):
    m = Mesh()
    bark = "bark_" + P["bark"]
    for s in range(P["stems"]):
        a = s * TAU / P["stems"] + rng.uniform(-0.5, 0.5)
        base = (math.cos(a) * 0.55, math.sin(a) * 0.55, 0.0)
        H = P["height"] * rng.uniform(0.7, 1.0)
        tube(m, bark, [base, add(base, (0.0, 0.0, H * 0.5)), add(base, (0.0, 0.0, H))], [0.13, 0.11, 0.08], sides=7)
        top = add(base, (0.0, 0.0, H))
        for l in range(P["leaves"]):
            az = l * 137.5 + rng.uniform(-15, 15)
            d = (math.cos(math.radians(az)), math.sin(math.radians(az)), 0.0)
            elev = rng.uniform(25, 70)
            L = P["leaf_len"] * rng.uniform(0.8, 1.1)
            vd = norm(add(mul(d, math.cos(math.radians(elev))), (0.0, 0.0, math.sin(math.radians(elev)))))
            hexs = jitter_hex(rng.choice(P["leaf_cols"]), rng, 0.08)
            nh = norm(add(mul(d, -0.3), (0.0, 0.0, 1.0)))
            sh = norm(add(mul(d, 0.5), (0.0, 0.0, 0.8)))
            card(m, "leaf3_" + hexs, add(top, mul(d, 0.05)), vd, nh, P["leaf_w"], L, sh)
            # droop: a second card continuing the leaf downwards
            c2 = add(add(top, mul(vd, L * 0.95)), mul(d, 0.0))
            vd2 = norm(add(mul(d, 0.8), (0.0, 0.0, -0.6)))
            card(m, "leaf3_" + hexs, c2, vd2, nh, P["leaf_w"] * 0.8, L * 0.45, sh)
    return m, (0.0, 0.0, P["height"] * 0.7)


BUILDERS = {"branchy": branchy, "conifer": conifer, "palm": palm, "fanpalm": fanpalm, "banana": banana}


def build(index):
    P = SPECIES[index]
    rng = random.Random(9100 + index * 37)
    return BUILDERS[P["kind"]](rng, P)
