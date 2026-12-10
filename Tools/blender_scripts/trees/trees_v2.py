"""Project A trees, second generation: fourteen species common in Chennai, 12 variants each (168 meshes).

2026-11-24: leaf cards shrank to 40-60 cm and use per-species leaf masks (pinnate neem, fine bipinnate rain tree / gulmohar /
copperpod / tamarind, heart-leaf peepal, broad pinnate pongamia, casuarina strands), placed mostly on the crown shell; coconut
fronds are 4.5-6 m with hanging leaflets; palmyra is an open crown of stiff fans on long stalks; tamarind, peepal, jamun,
pongamia, copperpod and casuarina were added to replace the scanned stand-ins.

Pure Python (no Blender needed); writes OBJ through tree_lib.write_obj with the material naming the importer understands:
  bark<rings>_<hex>  trunk/branches; <rings> = leaf-scar rings along the tube (palms), 0 = plain bark
  leafN_<hex>        canopy cards (N = card style in M_Foliage, see HANGING_STYLES below and foliage_mask.py)
  bloomN_<hex>       blossom clusters (1) or hanging pods / racemes (5)
  frond_<hex>        pinnate palm frond strips (leaflets cut by the material)
  solid_<hex>        plain colour (coconuts, palmyra fruit, leaf bases)

How the broadleaf trees are grown (the part that makes them read as real trees rather than lollipops):
  * a species-shaped crown envelope (dome, umbrella, egg, wide flat dome) is filled with attraction points in clumps, so the
    canopy has masses and holes like a real crown instead of a smooth ball;
  * the branch skeleton is grown towards those points (space colonisation), with a species tropism (neem reaches up, rain
    tree and banyan spread sideways), so branching is irregular and every variant is genuinely different;
  * branch radii follow the pipe model (r^2.5 of the children add up), giving thick limbs that taper into fine twigs;
  * leaves are clustered at the twig ends, oriented outwards, with the crown-shape normal for soft canopy lighting.
Palms are built from the botany: coconut (slender ringed trunk with a bole, curved lean, spiral crown of arching fronds of
different ages, hanging dead fronds, nut bunches) and palmyra (stout dark trunk, old leaf bases, a ball of stiff fan leaves on
long petioles, a skirt of dead fans). Ashoka (Polyalthia pendula) is the narrow column of drooping leaves seen along every
Chennai compound wall.

Designed trees: species, proportions and colours follow the real plants; individual trees are procedural, not surveyed.
"""
import math
import random

from tree_lib import Mesh, add, card, cross, dot, jitter_hex, lerp, mul, norm, rot_about, sub, tube

TAU = 2 * math.pi
UP = (0.0, 0.0, 1.0)
VARIANTS = 12

# family order = engine id blocks of 12 (species 52 + 12 * family + variant)
FAMILIES = ["coconut", "palmyra", "neem", "rain_tree", "banyan", "mango", "gulmohar", "ashoka",
            "tamarind", "peepal", "jamun", "pongamia", "copperpod", "casuarina"]          # 52-147 first set, 148-219 added 2026-11-24
COLLIDE_CM = {"coconut": 18, "palmyra": 30, "neem": 26, "rain_tree": 48, "banyan": 60, "mango": 32, "gulmohar": 30, "ashoka": 16,
              "tamarind": 50, "peepal": 55, "jamun": 30, "pongamia": 26, "copperpod": 32, "casuarina": 14}
# leaf-card styles of M_Foliage (see foliage_mask.py): 0 spray, 1 blossom, 2 long narrow, 3 one large leaf, 4 pinnate (neem),
# 5 raceme, 6 fine bipinnate, 7 casuarina strands, 8 peepal heart-leaf cluster, 9 broad pinnate (pongamia)
HANGING_STYLES = (7,)


# ----------------------------------------------------------------------------------------------------------------- helpers
def _hex(rng, choices, k=0.07):
    return jitter_hex(rng.choice(choices), rng, k)


def _ribbon(m, mat, pts, widths, side_hint, uv_x=(0.0, 1.0)):
    """Flat strip along pts (UV.x across uv_x, UV.y 0..1 along), facing roughly side_hint x tangent."""
    n = len(pts)
    acc = [0.0]
    for i in range(1, n):
        acc.append(acc[-1] + math.dist(pts[i - 1], pts[i]))
    tot = acc[-1] or 1.0
    for i in range(n - 1):
        t0, t1 = acc[i] / tot, acc[i + 1] / tot
        tan = norm(sub(pts[i + 1], pts[i]))
        s = norm(cross(tan, side_hint)) if abs(dot(tan, side_hint)) < 0.98 else norm(cross(tan, (1.0, 0.0, 0.0)))
        nrm = norm(cross(s, tan))
        a0, a1 = mul(s, widths[i] * 0.5), mul(s, widths[i + 1] * 0.5)
        m.quad(mat, (sub(pts[i], a0), add(pts[i], a0), add(pts[i + 1], a1), sub(pts[i + 1], a1)), (nrm,) * 4,
               ((uv_x[0], t0), (uv_x[1], t0), (uv_x[1], t1), (uv_x[0], t1)))


def _sphere(m, mat, c, r, seg=6):
    """Low-poly UV sphere (fruit)."""
    rings = []
    for i in range(seg // 2 + 1):
        th = math.pi * i / (seg // 2)
        ring = []
        for j in range(seg + 1):
            ph = TAU * j / seg
            d = (math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th))
            ring.append((add(c, mul(d, r)), d))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for j in range(seg):
            a, b, cc, d = rings[i][j], rings[i][j + 1], rings[i + 1][j + 1], rings[i + 1][j]
            m.quad(mat, (a[0], d[0], cc[0], b[0]), (a[1], d[1], cc[1], b[1]), ((0, 0), (0, 1), (1, 1), (1, 0)))


# ----------------------------------------------------------------------------------------------------- space colonisation
class Skeleton:
    def __init__(self):
        self.pos, self.parent = [], []

    def add(self, p, parent):
        self.pos.append(p)
        self.parent.append(parent)
        return len(self.pos) - 1


def _grid_key(p, c):
    return (int(math.floor(p[0] / c)), int(math.floor(p[1] / c)), int(math.floor(p[2] / c)))


def colonise(sk, pts, di, dk, step, tropism, max_iter=160):
    """Grow `sk` towards the attraction points. tropism(pos) -> bias vector added to each growth direction."""
    cell = di
    grid = {}
    for i, p in enumerate(sk.pos):
        grid.setdefault(_grid_key(p, cell), []).append(i)
    seen = set((round(p[0], 2), round(p[1], 2), round(p[2], 2)) for p in sk.pos)
    pts = list(pts)
    for _ in range(max_iter):
        infl = {}
        keep = []
        for p in pts:
            k = _grid_key(p, cell)
            best, bd = -1, di * di
            dead = False
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for i in grid.get((k[0] + dx, k[1] + dy, k[2] + dz), ()):
                            q = sk.pos[i]
                            d2 = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
                            if d2 < dk * dk:
                                dead = True
                                break
                            if d2 < bd:
                                bd, best = d2, i
                        if dead:
                            break
                    if dead:
                        break
                if dead:
                    break
            if dead:
                continue
            keep.append(p)
            if best >= 0:
                v = infl.setdefault(best, [0.0, 0.0, 0.0, 0])
                d = norm(sub(p, sk.pos[best]))
                v[0] += d[0]; v[1] += d[1]; v[2] += d[2]; v[3] += 1
        pts = keep
        if not infl:
            break
        grew = False
        for i, v in infl.items():
            q = sk.pos[i]
            d = norm(add((v[0] / v[3], v[1] / v[3], v[2] / v[3]), tropism(q)))
            np_ = add(q, mul(d, step))
            key = (round(np_[0], 2), round(np_[1], 2), round(np_[2], 2))
            if key in seen:
                continue
            seen.add(key)
            j = sk.add(np_, i)
            grid.setdefault(_grid_key(np_, cell), []).append(j)
            grew = True
        if not grew:
            break
    return sk


def _children(sk):
    ch = [[] for _ in sk.pos]
    for i, p in enumerate(sk.parent):
        if p >= 0:
            ch[p].append(i)
    return ch


def _radii(sk, ch, tip_r, root_r, exp=2.5):
    """Pipe model (children's r^exp add up to the parent's), then scaled so the trunk base is root_r and twigs stay tip_r."""
    r = [0.0] * len(sk.pos)
    for i in range(len(sk.pos) - 1, -1, -1):
        r[i] = tip_r if not ch[i] else sum(r[c] ** exp for c in ch[i]) ** (1.0 / exp)
    k = (root_r - tip_r) / max(r[0] - tip_r, 1e-6)
    return [tip_r + (x - tip_r) * k for x in r]


def _chains(sk, ch):
    """Split the skeleton into polylines (node index lists) between branch points; each starts at its branch node."""
    chains = []
    stack = [(None, 0)]
    while stack:
        parent, s0 = stack.pop()
        chain = ([parent] if parent is not None else []) + [s0]
        cur = s0
        while len(ch[cur]) == 1:
            cur = ch[cur][0]
            chain.append(cur)
        chains.append(chain)
        for c in ch[cur]:
            stack.append((cur, c))
    return chains


def _smooth(pts, passes=2):
    for _ in range(passes):
        pts = [pts[0]] + [mul(add(add(pts[i - 1], pts[i + 1]), mul(pts[i], 2.0)), 0.25) for i in range(1, len(pts) - 1)] + [pts[-1]]
    return pts


def mesh_skeleton(m, sk, r, bark_mat, min_r=0.012):
    ch = _children(sk)
    for chain in _chains(sk, ch):
        if len(chain) < 2:
            continue
        rr = [r[i] for i in chain]
        if max(rr) < min_r:
            continue
        pts = _smooth([sk.pos[i] for i in chain])
        sides = 9 if rr[0] > 0.2 else 7 if rr[0] > 0.08 else 5 if rr[0] > 0.03 else 4
        # thin the polyline on long chains (keeps triangles down without changing the silhouette)
        if len(pts) > 6:
            idx = list(range(0, len(pts), 2))
            if idx[-1] != len(pts) - 1:
                idx.append(len(pts) - 1)
            pts, rr = [pts[i] for i in idx], [rr[i] for i in idx]
        tube(m, bark_mat, pts, rr, sides=sides)


# --------------------------------------------------------------------------------------------------------- crown envelopes
def envelope_points(rng, inside, bbox, n, clumps, clump_sigma, uniform_share=0.25):
    (x0, y0, z0), (x1, y1, z1) = bbox
    pts = []
    centres = []
    tries = 0
    while len(centres) < clumps and tries < clumps * 200:
        tries += 1
        p = (rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(z0, z1))
        if inside(p):
            centres.append(p)
    n_u = int(n * uniform_share)
    tries = 0
    while len(pts) < n_u and tries < n * 100:
        tries += 1
        p = (rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(z0, z1))
        if inside(p):
            pts.append(p)
    tries = 0
    while len(pts) < n and tries < n * 100 and centres:
        tries += 1
        c = rng.choice(centres)
        p = (rng.gauss(c[0], clump_sigma), rng.gauss(c[1], clump_sigma), rng.gauss(c[2], clump_sigma * 0.8))
        if inside(p):
            pts.append(p)
    return pts


def _trunk(sk, rng, h, lean, az, step=0.35, wobble=0.05):
    n = max(2, int(h / step))
    parent = -1
    idx = 0
    for i in range(n + 1):
        t = i / n
        off = lean * h * t * t
        p = (math.cos(az) * off + rng.uniform(-wobble, wobble) * t, math.sin(az) * off + rng.uniform(-wobble, wobble) * t, h * t)
        parent = sk.add(p, parent)
        idx = parent
    return idx


# --------------------------------------------------------------------------------------------------------------- foliage
def leaves(m, rng, sk, r, P, centre, radii):
    """Leaf cards clustered at the twig ends (and along thin twigs)."""
    ch = _children(sk)
    cand = [i for i in range(len(sk.pos)) if (not ch[i] or r[i] < P["leaf_twig_r"]) and sk.pos[i][2] > P.get("leaf_min_z", 1.5)]
    if not cand:
        return
    cx, cy, cz = centre
    rx, ry, rz = radii
    n_cards = P["cards"]
    bloom = P.get("bloom")
    shell_min = P.get("shell_min", 0.25)     # acceptance of cards deep inside the crown (they are rarely seen; the budget goes to the shell)
    placed = tries = 0
    while placed < n_cards and tries < n_cards * 8:
        tries += 1
        i = cand[rng.randrange(len(cand))]
        p = sk.pos[i]
        jit = P["leaf_spread"]
        c = (p[0] + rng.uniform(-jit, jit), p[1] + rng.uniform(-jit, jit), p[2] + rng.uniform(-jit * 0.6, jit * 0.8))
        rel = ((c[0] - cx) / rx, (c[1] - cy) / ry, (c[2] - cz) / rz)
        depth = math.sqrt(dot(rel, rel))
        if rng.random() > min(1.0, max(shell_min, (depth - 0.3) / 0.45)):
            continue
        placed += 1
        shape_n = norm(rel)
        outward = norm((c[0] - cx, c[1] - cy, (c[2] - cz) * 0.6))
        use_bloom = bloom and rng.random() < bloom[1] * (0.6 + 0.8 * max(0.0, shape_n[2]))
        if use_bloom:
            style = bloom[2] if len(bloom) > 2 else 1
            mat = "bloom%d_%s" % (style, _hex(rng, bloom[0], 0.06))
            size = P["leaf_size"] * 0.9
        else:
            style = P["leaf_style"] if rng.random() > P.get("alt_share", 0.0) else P.get("alt_style", P["leaf_style"])
            mat = "leaf%d_%s" % (style, _hex(rng, P["leaf_cols"], 0.09))
            size = P["leaf_size"]
        size *= rng.uniform(0.82, 1.18)
        rnd = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
        nh = norm(add(add(mul(outward, 0.65), (0.0, 0.0, 0.5)), mul(rnd, 0.45)))
        if style in HANGING_STYLES:   # casuarina: bunches of twigs hang from the branch ends, card faces outwards
            vd = norm(add(add(mul(outward, 0.25), (0.0, 0.0, -1.0)), mul(rnd, 0.3)))
            nh = norm(add((outward[0], outward[1], 0.0), mul(rnd, 0.5)))
            w, h = size * 0.8, size * 1.1
        elif style == 8:   # peepal: leaves on long petioles, held out and hanging a little
            vd = norm(add(add(mul(outward, 0.8), (0.0, 0.0, -P.get("droop", 0.3))), mul(rnd, 0.45)))
            w = h = size
        elif style == 5:   # racemes / pod clusters hang
            vd = norm(add((0.0, 0.0, -1.0), mul(rnd, 0.25)))
            w, h = size * 0.7, size
        elif style == 3:   # single large leaves hang a little from the twig
            vd = norm(add(add(mul(outward, 0.8), (0.0, 0.0, -P.get("droop", 0.3))), mul(rnd, 0.35)))
            w, h = size * 0.75, size
        elif style == 2:
            vd = norm(add(add(mul(outward, 0.5), (0.0, 0.0, 0.6 - P.get("droop", 0.3) * 1.6)), mul(rnd, 0.3)))
            w, h = size * 0.9, size * 1.1
        else:
            vd = norm(add(add(mul(outward, 0.7), (0.0, 0.0, 0.15 - P.get("droop", 0.3))), mul(rnd, 0.6)))
            w = h = size
        card(m, mat, c, vd, nh, w, h, shape_n)


# -------------------------------------------------------------------------------------------------------------- broadleaf
def broadleaf(rng, P):
    m = Mesh()
    bark = "bark0_" + _hex(rng, P["bark"], 0.05)
    H, R, hb = P["height"], P["crown_r"], P["crown_base"]
    az = rng.uniform(0, TAU)
    sk = Skeleton()
    top = _trunk(sk, rng, hb, P["lean"], az)
    cx = sk.pos[top][0] + math.cos(az) * R * P.get("offset", 0.0)
    cy = sk.pos[top][1] + math.sin(az) * R * P.get("offset", 0.0)
    shape = P["shape"]
    sq = P.get("squash", 1.0)            # horizontal ellipse ratio (asymmetric crowns)
    zc = hb + (H - hb) * P.get("centre_t", 0.5)
    hz = (H - hb) * 0.5

    def inside(p):
        dx, dy = (p[0] - cx), (p[1] - cy) / sq
        d = math.hypot(dx, dy) / R
        if shape == "dome":          # round-oval crown (neem, mango)
            return d * d + ((p[2] - zc) / hz) ** 2 <= 1.0 and p[2] > hb + 0.4
        if shape == "umbrella":      # wide flat-topped crown, thin at the bottom (rain tree, gulmohar)
            t = (p[2] - hb) / (H - hb)
            if t < 0.15 or t > 1.0:
                return False
            prof = math.sqrt(max(0.0, 1.0 - ((t - 0.62) / 0.46) ** 2)) ** 0.6
            return d <= prof and d >= 0.18 * (1.0 - t)
        if shape == "egg":           # taller than wide, broadest low (young mango, neem)
            t = (p[2] - hb) / (H - hb)
            if t < 0.05 or t > 1.0:
                return False
            return d <= math.sin(math.pi * t ** 0.8) * 0.95
        if shape == "cone":          # casuarina: narrow, ragged cone, broadest a third of the way up
            t = (p[2] - hb) / (H - hb)
            if t < 0.0 or t > 1.0:
                return False
            return d <= min(1.0, 2.2 * t + 0.25) * (1.0 - t) ** 0.85
        return False

    pts = envelope_points(rng, inside, ((cx - R, cy - R * sq, hb), (cx + R, cy + R * sq, H)), P["points"], P["clumps"], R * 0.16)
    trop = P["tropism"]

    def tropism(q):
        out = norm((q[0] - cx, q[1] - cy, 0.0)) if math.hypot(q[0] - cx, q[1] - cy) > 0.3 else (0.0, 0.0, 0.0)
        return (out[0] * trop[0], out[1] * trop[0], trop[1])
    # low main limbs: seed a few scaffold branches so the crown is carried on real limbs, not one leader
    for k in range(P.get("scaffolds", 0)):
        a = az + k * TAU / P["scaffolds"] + rng.uniform(-0.4, 0.4)
        elev = math.radians(P.get("scaffold_elev", 40) + rng.uniform(-10, 10))
        d = (math.cos(a) * math.cos(elev), math.sin(a) * math.cos(elev), math.sin(elev))
        par = top if rng.random() < 0.7 else max(1, top - rng.randint(1, 3))
        for s in range(int(P.get("scaffold_len", 2.0) / 0.35)):
            par = sk.add(add(sk.pos[par], mul(norm(add(d, (rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1), -0.03 * s))), 0.35)), par)
    colonise(sk, pts, di=P.get("di", 2.4), dk=P.get("dk", 0.55), step=0.35, tropism=tropism)
    ch = _children(sk)
    r = _radii(sk, ch, 0.011, P["trunk_r"])
    mesh_skeleton(m, sk, r, bark)
    # root flare
    for k in range(P.get("roots", 5)):
        a = az + k * TAU / P.get("roots", 5) + rng.uniform(-0.3, 0.3)
        L = P["trunk_r"] * rng.uniform(2.5, 4.0)
        d = (math.cos(a), math.sin(a), 0.0)
        tube(m, bark, [(0.0, 0.0, 0.55), add(mul(d, L * 0.35), (0, 0, 0.12)), add(mul(d, L), (0, 0, -0.1))],
             [P["trunk_r"] * 0.55, P["trunk_r"] * 0.32, 0.03], sides=6)
    # banyan: aerial roots hanging from the limbs, a few thickened into prop roots that reach the ground
    if P.get("aerial"):
        cand = [i for i in range(len(sk.pos)) if 0.03 < r[i] < 0.22 and sk.pos[i][2] > hb + 0.5 and math.hypot(sk.pos[i][0], sk.pos[i][1]) > 1.5]
        for k in range(min(P["aerial"], len(cand))):
            i = cand[rng.randrange(len(cand))]
            p = sk.pos[i]
            prop = rng.random() < P.get("prop_share", 0.15)
            end_z = -0.2 if prop else p[2] * rng.uniform(0.35, 0.85)
            sway = (rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15))
            line = [p, (p[0] + sway[0] * 0.5, p[1] + sway[1] * 0.5, lerp(p, (0, 0, end_z), 0.5)[2]), (p[0] + sway[0], p[1] + sway[1], end_z)]
            rr = [0.05, 0.10, 0.16] if prop else [0.014, 0.012, 0.006]
            tube(m, bark if prop else "bark0_" + _hex(rng, ["6e5a44", "7a6650"], 0.05), line, rr, sides=6 if prop else 3)
    radii = (R, R * sq, max(hz, 1.0))
    scale = min(P.get("scale_cap", 2.2), max(0.55, (R / P.get("ref_r", R)) ** 1.5))
    leaves(m, rng, sk, r, dict(P, cards=int(P["cards"] * scale)), (cx, cy, zc), radii)
    return m


# ------------------------------------------------------------------------------------------------------------------ palms
def _frond_strip(m, mat, base, d, length, elev, droop, width, fold=26.0, seg=10, rachis_mat=None, twist=0.0, fold_tip=None, bare=0.12):
    """Arching pinnate frond: V-folded leaflet strip (material cuts the leaflets) plus a rachis tube along the spine.
    fold > 0 lifts the leaflets into a V, fold < 0 lets them hang below the rachis; fold_tip (default fold) is the angle at the tip."""
    side = norm(cross(UP, d))
    if twist:
        side = rot_about(side, d, twist)
    fold_tip = fold if fold_tip is None else fold_tip
    spine, ups = [], []
    cur = base
    for i in range(seg + 1):
        t = i / seg
        a = math.radians(elev - droop * t ** 1.6)
        tan = norm(add(mul(d, math.cos(a)), mul(UP, math.sin(a))))
        spine.append(cur)
        ups.append(norm(cross(tan, side)))
        cur = add(cur, mul(tan, length / seg))

    def wid(t):
        return width * (max(math.sin(math.pi * min(0.10 + t * 0.9, 0.985)), 0.0) ** 0.55) * (0.0 if t < bare else 1.0)   # bare petiole at the base

    def fl(t):
        return math.radians(fold + (fold_tip - fold) * t)
    for i in range(seg):
        t0, t1 = i / seg, (i + 1) / seg
        f0, f1 = fl(t0), fl(t1)
        for s in (-1.0, 1.0):
            o0 = mul(add(mul(side, s * math.cos(f0)), mul(ups[i], math.sin(f0))), wid(t0))
            o1 = mul(add(mul(side, s * math.cos(f1)), mul(ups[i + 1], math.sin(f1))), wid(t1))
            n0 = norm(sub(mul(ups[i], math.cos(f0)), mul(side, s * math.sin(f0))))
            n1 = norm(sub(mul(ups[i + 1], math.cos(f1)), mul(side, s * math.sin(f1))))
            m.quad(mat, (spine[i], add(spine[i], o0), add(spine[i + 1], o1), spine[i + 1]), (n0, n0, n1, n1),
                   ((0.0, t0), (s, t0), (s, t1), (0.0, t1)))
    if rachis_mat:
        sp = spine[::2] if seg % 2 == 0 else spine[::2] + [spine[-1]]
        tube(m, rachis_mat, sp, [0.038 * (1.0 - 0.8 * k / max(len(sp) - 1, 1)) + 0.006 for k in range(len(sp))], sides=4)


def coconut(rng, P):
    m = Mesh()
    H, r0, lean = P["height"], P["trunk_r"], P["lean"]
    az = rng.uniform(0, TAU)
    rings = int(H / 0.13)
    bark = "bark%d_%s" % (rings, _hex(rng, ["8a8070", "7c7264", "948a7a", "6e665a"], 0.05))
    n = 18
    pts, radii = [], []
    for i in range(n + 1):
        t = i / n
        # lean that curves back upwards near the crown (coconuts grow towards the light)
        off = lean * H * (t ** 1.3) - P.get("recurve", 0.25) * lean * H * max(0.0, t - 0.6) ** 2
        wob = P.get("wobble", 0.0) * math.sin(t * 5.0 + az) * H * 0.02
        pts.append((math.cos(az) * off + math.cos(az + 1.6) * wob, math.sin(az) * off + math.sin(az + 1.6) * wob, H * t - (0.3 if i == 0 else 0.0)))
        bole = 1.0 + 0.75 * math.exp(-t * H / 0.7)
        radii.append(r0 * bole * (1.0 - 0.18 * t))
    tube(m, bark, pts, radii, sides=10)
    top = pts[-1]
    tan = norm(sub(pts[-1], pts[-3]))
    # crown base: a rough knot of old leaf bases and fibre
    tube(m, "solid_" + _hex(rng, ["5a4a30", "6a5638"], 0.05), [sub(top, mul(tan, 0.6)), top, add(top, mul(tan, 0.35))], [r0 * 1.15, r0 * 1.45, r0 * 0.9], sides=8)
    wind = P.get("wind", 0.0)
    wdir = (math.cos(az + 2.0), math.sin(az + 2.0), 0.0)
    nf = P["fronds"]
    greens = P["frond_cols"]
    for i in range(nf):
        age = i / max(nf - 1, 1)                     # 0 youngest (top, upright) .. 1 oldest (low, drooping)
        a = math.radians(i * 137.508 + rng.uniform(-10, 10))
        d = norm(add((math.cos(a), math.sin(a), 0.0), mul(wdir, wind * (0.4 + 0.6 * age))))
        # long arching fronds (4.5-6 m): rise from the crown, arch over and droop, older ones hang lower; the leaflets hang below
        # the rachis (negative fold), more so towards the tip and on older fronds, which is what gives the coconut its fringe
        elev = (62 if i > 1 else 80) - 82 * age ** 0.75 + rng.uniform(-6, 6)    # only the newest one or two stand up as spears
        droop = 58 + 50 * age + rng.uniform(-8, 8)
        L = P["frond_len"] * (0.72 + 0.28 * min(1.0, age * 2.5)) * rng.uniform(0.92, 1.08)
        base = add(add(top, mul(tan, 0.25 - 0.45 * age)), mul(d, r0 * 0.9))
        col = _hex(rng, greens, 0.06) if age < 0.94 else _hex(rng, ["6e742a", "7a7e2e"], 0.06)   # the oldest green fronds yellow
        _frond_strip(m, "frond_" + col, base, d, L, elev, droop, P["frond_w"] * rng.uniform(0.9, 1.1), seg=12,
                     rachis_mat="solid_" + _hex(rng, ["6a7a30", "7a8638"], 0.05), twist=rng.uniform(-0.3, 0.3),
                     fold=14 - 40 * age, fold_tip=-28 - 38 * age ** 0.6, bare=0.16)
    for k in range(P.get("dead", 0)):                 # dead fronds hanging against the trunk
        a = rng.uniform(0, TAU)
        d = (math.cos(a), math.sin(a), 0.0)
        base = add(sub(top, mul(tan, 0.4)), mul(d, r0))
        _frond_strip(m, "frond_" + _hex(rng, ["7a5e3a", "8a6c40", "6a5232"], 0.06), base, d, P["frond_len"] * rng.uniform(0.6, 0.85),
                     -62 - rng.uniform(0, 20), 15, P["frond_w"] * 0.55, fold=55, seg=6, rachis_mat="solid_6a5434")
    for b in range(P.get("bunches", 0)):              # nut bunches under the crown
        a = rng.uniform(0, TAU)
        c0 = add(sub(top, mul(tan, 0.55)), (math.cos(a) * r0 * 1.6, math.sin(a) * r0 * 1.6, 0.0))
        col = rng.choice(P.get("nut_cols", ["5e6a22", "6a7426", "a07a24"]))
        for k in range(rng.randint(5, 11)):
            c = add(c0, (rng.uniform(-0.22, 0.22), rng.uniform(-0.22, 0.22), rng.uniform(-0.35, 0.05)))
            _sphere(m, "solid_" + jitter_hex(col, rng, 0.06), c, rng.uniform(0.10, 0.13))
    return m


def _fan_leaf(m, rng, hub, d, up, radius, mat, segs, spread_deg, cup, droop):
    """Palmyra fan: segments radiating from the hastula, pleated, tips drooping. Each segment is a style-3 leaf strip."""
    side = norm(cross(up, d))
    face_up = norm(cross(d, side))
    for k in range(segs):
        t = k / (segs - 1)
        ang = math.radians(-spread_deg / 2 + spread_deg * t)
        # direction in the fan plane (spanned by side and face_up, opening away from the petiole)
        dirk = norm(add(add(mul(side, math.sin(ang)), mul(face_up, math.cos(ang) * 0.85)), mul(d, cup)))
        pleat = 0.2 if k % 2 else -0.2              # stiff, deeply pleated (the fan reads as a fan, not a disc)
        dirk = norm(add(dirk, mul(d, pleat)))
        L = radius * rng.uniform(0.88, 1.06)
        p1 = add(hub, mul(dirk, L * 0.55))
        p2 = add(add(hub, mul(dirk, L)), (0.0, 0.0, -droop * L * (0.3 + 0.7 * abs(math.sin(ang)))))
        w = 2.0 * math.pi * radius / segs * (spread_deg / 360.0) * 2.0
        _ribbon(m, mat, [hub, p1, p2], [w * 0.25, w, w * 0.8], d)


def palmyra(rng, P):
    m = Mesh()
    H, r0 = P["height"], P["trunk_r"]
    rings = int(H / 0.25)
    bark = "bark%d_%s" % (rings, _hex(rng, ["3e3a34", "4a443c", "36322c"], 0.05))
    az = rng.uniform(0, TAU)
    n = 12
    pts, radii = [], []
    for i in range(n + 1):
        t = i / n
        off = P.get("lean", 0.02) * H * t * t
        pts.append((math.cos(az) * off + rng.uniform(-0.03, 0.03), math.sin(az) * off + rng.uniform(-0.03, 0.03), H * t - (0.3 if i == 0 else 0.0)))
        swell = 1.0 + P.get("swell", 0.0) * math.sin(math.pi * min(1.0, t / 0.8))
        radii.append(r0 * (1.0 + 0.5 * math.exp(-t * H / 0.8)) * swell * (1.0 - 0.15 * t))
    tube(m, bark, pts, radii, sides=11)
    top = pts[-1]
    # old leaf bases ("boots") on the upper trunk (whole trunk on young trees)
    boot_from = P.get("boots_from", 0.75)
    nb = int((1.0 - boot_from) * H / 0.22)
    for k in range(nb):
        t = boot_from + (1.0 - boot_from) * k / max(nb, 1)
        p = lerp(pts[int(t * n)], pts[min(int(t * n) + 1, n)], (t * n) % 1.0)
        a = k * 2.4 + rng.uniform(-0.3, 0.3)
        d = (math.cos(a), math.sin(a), 0.0)
        rt = r0 * (1.0 - 0.15 * t)
        b0 = add(p, mul(d, rt * 0.7))
        tube(m, "solid_" + _hex(rng, ["4a3c2c", "5a4a36", "3c3226"], 0.07), [b0, add(add(b0, mul(d, 0.22)), (0, 0, 0.35))], [0.09, 0.05], sides=5)
    nf = P["fans"]
    for i in range(nf):
        age = i / max(nf - 1, 1)
        a = math.radians(i * 137.508 + rng.uniform(-12, 12))
        d = (math.cos(a), math.sin(a), 0.0)
        # an open crown of stiff fans held out on long stalks: most fans between steep-up and level, only the oldest below level
        elev = math.radians(78 - 88 * age ** 1.15 + rng.uniform(-7, 7))
        pd = norm((d[0] * math.cos(elev), d[1] * math.cos(elev), math.sin(elev)))
        pl = P["petiole"] * rng.uniform(0.85, 1.12)
        p0 = add(top, mul(d, r0 * 0.6))
        hub = add(p0, mul(pd, pl))
        sag = add(lerp(p0, hub, 0.5), (0.0, 0.0, -0.04 * pl * (1.0 - abs(pd[2]))))
        tube(m, "solid_" + _hex(rng, ["5a5a2e", "4e5228", "62603a"], 0.06), [p0, sag, hub], [0.075, 0.05, 0.035], sides=5)
        # the blade faces outwards (tilted up a little on the upper fans), standing on its stalk like a hand fan, not lying flat on it
        fe = math.radians(max(-20.0, min(40.0, math.degrees(elev) * 0.45)) + rng.uniform(-10, 10))
        fan_n = norm((d[0] * math.cos(fe), d[1] * math.cos(fe), math.sin(fe)))
        fan_up = norm(sub(UP, mul(fan_n, dot(UP, fan_n))))
        _fan_leaf(m, rng, hub, fan_n, fan_up, P["fan_r"] * rng.uniform(0.85, 1.1), "leaf3_" + _hex(rng, P["fan_cols"], 0.07),
                  P.get("segs", 30), P.get("spread", 260), cup=0.1, droop=0.01 + 0.08 * age ** 2)
    for k in range(P.get("dead", 0)):                 # skirt of dead fans hanging below the crown
        a = rng.uniform(0, TAU)
        d = (math.cos(a), math.sin(a), 0.0)
        hub = add(add(top, mul(d, r0 + 0.25)), (0, 0, -0.9 - rng.uniform(0, 0.6)))
        pd = norm(add(mul(d, 0.25), (0.0, 0.0, -1.0)))
        _fan_leaf(m, rng, hub, pd, d, P["fan_r"] * 0.8, "leaf3_" + _hex(rng, ["6b5534", "7a6240", "5c482c"], 0.07), 20, 180, 0.1, 0.05)
    for b in range(P.get("fruit", 0)):
        a = rng.uniform(0, TAU)
        c0 = add(top, (math.cos(a) * r0 * 1.8, math.sin(a) * r0 * 1.8, -0.4))
        for k in range(rng.randint(6, 12)):
            c = add(c0, (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(-0.4, 0.05)))
            _sphere(m, "solid_" + _hex(rng, ["2a2224", "36282a", "4a3a22"], 0.05), c, rng.uniform(0.07, 0.09))
    return m


# ------------------------------------------------------------------------------------------------------------------ ashoka
def ashoka(rng, P):
    """Polyalthia longifolia 'pendula': a straight stem to the top, short drooping branches, a narrow column of hanging leaves."""
    m = Mesh()
    H = P["height"]
    bark = "bark0_" + _hex(rng, ["5a4c3e", "4e4236", "625244"], 0.05)
    az = rng.uniform(0, TAU)
    pts = []
    for i in range(13):
        t = i / 12
        off = P.get("lean", 0.0) * H * t * t
        pts.append((math.cos(az) * off + 0.04 * math.sin(t * 7), math.sin(az) * off + 0.03 * math.cos(t * 5), H * t))
    tube(m, bark, pts, [P["trunk_r"] * (1.4 if i == 0 else 1.0 - 0.85 * i / 12) for i in range(13)], sides=8)
    z0 = P.get("clear", 1.2)
    k = 0
    z = z0
    while z < H - 0.2:
        t = (z - z0) / (H - z0)
        prof = P["width"] * (math.sin(math.pi * min(1.0, 0.15 + t * 0.95)) ** P.get("taper", 0.8)) * (1.0 - 0.75 * t ** 2)
        if rng.random() > P.get("gaps", 0.1):
            a = k * 2.39996 + rng.uniform(-0.4, 0.4)
            d = (math.cos(a), math.sin(a), 0.0)
            i = min(int(z / H * 12), 11)
            s = lerp(pts[i], pts[i + 1], (z / H * 12) % 1.0)
            L = max(0.25, prof * rng.uniform(0.7, 1.1))
            e = add(add(s, mul(d, L)), (0.0, 0.0, -L * 0.35))
            tube(m, bark, [s, add(add(s, mul(d, L * 0.5)), (0, 0, 0.05)), e], [0.03, 0.02, 0.008], sides=4)
            nl = int(3 + L * P["density"])
            for q in range(nl):
                f = rng.uniform(0.15, 1.0)
                c = add(lerp(s, e, f), (rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), rng.uniform(-0.1, 0.05)))
                hang = norm(add(mul(d, 0.25 + 0.2 * rng.random()), (rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), -1.0)))
                nh = norm(add(d, (rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), 0.3)))
                sh = norm((c[0] / (P["width"] + 0.5), c[1] / (P["width"] + 0.5), (c[2] - H * 0.5) / (H * 0.55)))
                size = P["leaf_size"] * rng.uniform(0.85, 1.15)
                card(m, "leaf2_" + _hex(rng, P["leaf_cols"], 0.08), c, hang, nh, size * 0.8, size * 1.25, sh)
        k += 1
        z += P.get("spacing", 0.16)
    return m


# ------------------------------------------------------------------------------------------------------- variant tables
def variant_params(family, v):
    """Parameters of variant v (0..11) of a family: hand-picked anchors plus seeded variation, so the set covers young, mature,
    old, leaning, windswept, sparse and lush trees instead of 12 copies of one shape."""
    rng = random.Random(7919 * (FAMILIES.index(family) + 1) + 104729 * v)
    u = lambda a, b: rng.uniform(a, b)
    if family == "coconut":
        ages = [0.35, 0.55, 0.7, 0.8, 0.9, 1.0, 1.0, 1.1, 1.2, 0.75, 0.95, 1.05]
        a = ages[v]
        return dict(kind="coconut", height=2.5 + 12.5 * a * u(0.85, 1.1), trunk_r=u(0.15, 0.2) * (0.8 + 0.25 * a),
                    lean=[0.04, 0.12, 0.25, 0.08, 0.35, 0.18, 0.5, 0.1, 0.22, 0.42, 0.06, 0.3][v], recurve=u(0.15, 0.45),
                    wobble=u(0.0, 1.0), fronds=rng.randint(26, 34), frond_len=u(5.0, 6.2) * (0.78 + 0.22 * min(a, 1.0)),
                    frond_w=u(0.55, 0.68), dead=rng.choice([0, 1, 2, 3, 4]) if a > 0.5 else 0, bunches=rng.choice([0, 1, 2, 3]) if a > 0.5 else 0,
                    wind=[0, 0, 0.15, 0, 0.35, 0.1, 0.25, 0, 0.1, 0.45, 0, 0.2][v],
                    frond_cols=rng.choice([["4e7026", "58802c", "465f20"], ["5a7a2a", "668634", "50702a"], ["46661e", "4f7224", "3e5a1c"]]),
                    nut_cols=rng.choice([["5e6a22"], ["6a7426", "5e6a22"], ["a07a24", "8a6a22"]]))
    if family == "palmyra":
        a = [0.35, 0.5, 0.65, 0.8, 0.9, 1.0, 1.0, 1.1, 1.2, 0.7, 0.95, 1.3][v]
        return dict(kind="palmyra", height=1.5 + 15.0 * a * u(0.85, 1.1), trunk_r=u(0.26, 0.34) * (0.85 + 0.2 * a), lean=u(0.0, 0.05),
                    swell=u(0.0, 0.12), boots_from=0.0 if a < 0.5 else u(0.55, 0.9), fans=rng.randint(17, 24), petiole=u(1.5, 2.0),
                    fan_r=u(1.0, 1.25), segs=rng.randint(40, 50), spread=u(220, 260), dead=rng.randint(0, 10) if a > 0.5 else 0,
                    fruit=rng.choice([0, 0, 1, 2, 3]) if a > 0.6 else 0,
                    fan_cols=rng.choice([["4e6a2c", "5a7632", "44602a"], ["5b7a2e", "4e6c28", "66863a"], ["4a6230", "566e36"]]))
    if family == "neem":
        shp = ["dome", "egg", "dome", "dome", "egg", "dome", "dome", "egg", "dome", "dome", "dome", "egg"][v]
        H = [7, 9, 11, 12, 13, 14, 10, 15, 12, 9, 16, 11][v] * u(0.92, 1.08)
        return dict(kind="broadleaf", shape=shp, height=H, crown_r=H * u(0.32, 0.45), crown_base=u(1.6, 2.8), trunk_r=0.12 + H * 0.022,
                    lean=u(0.0, 0.08), offset=u(0.0, 0.12), squash=u(0.8, 1.15), centre_t=u(0.45, 0.55), points=rng.randint(700, 1000),
                    clumps=rng.randint(10, 18), tropism=(0.05, 0.28), scaffolds=rng.randint(2, 4), scaffold_elev=55, scaffold_len=u(1.0, 2.0),
                    cards=rng.randint(3600, 4600), leaf_style=4, leaf_size=u(0.40, 0.46), ref_r=4.8, leaf_spread=0.38, leaf_twig_r=0.02, droop=0.25,
                    scale_cap=1.8,
                    leaf_cols=rng.choice([["4d6e2c", "587a32", "425f26"], ["5f7f36", "6a8a3c", "52702e"], ["445f28", "4f6c2e", "3a5422"]]),
                    bark=["5a4a3c", "4e4034", "625040"], roots=4)
    if family == "rain_tree":
        H = [9, 11, 13, 14, 15, 16, 12, 17, 18, 13, 15, 19][v] * u(0.92, 1.08)
        return dict(kind="broadleaf", shape="umbrella", height=H, crown_r=H * u(0.75, 1.0), crown_base=u(2.6, 3.8), trunk_r=0.22 + H * 0.03,
                    lean=u(0.0, 0.1), offset=u(0.0, 0.15), squash=u(0.8, 1.1), points=rng.randint(1000, 1400), clumps=rng.randint(14, 24),
                    tropism=(0.35, 0.04), scaffolds=rng.randint(3, 5), scaffold_elev=u(18, 32), scaffold_len=u(3.0, 5.0), di=3.0,
                    cards=rng.randint(8000, 9600), leaf_style=6, alt_style=4, alt_share=0.25, leaf_size=u(0.52, 0.60), leaf_spread=0.55, leaf_twig_r=0.03, droop=0.15, ref_r=12.0,
                    scale_cap=1.7, shell_min=0.15,
                    leaf_cols=rng.choice([["4a6a2e", "557634", "3f5e28"], ["52742f", "5e8036", "476a2a"]]), bark=["544538", "4a3c30", "5c4c3e"], roots=6)
    if family == "banyan":
        H = [10, 12, 13, 14, 15, 16, 12, 17, 18, 14, 16, 19][v] * u(0.92, 1.08)
        return dict(kind="broadleaf", shape="umbrella" if v % 3 else "dome", height=H, crown_r=H * u(0.7, 0.9), crown_base=u(3.0, 4.2),
                    centre_t=0.55, trunk_r=0.35 + H * 0.035, lean=u(0.0, 0.05), offset=u(0.0, 0.1), squash=u(0.85, 1.1), points=rng.randint(1100, 1500),
                    clumps=rng.randint(16, 26), tropism=(0.3, 0.03), scaffolds=rng.randint(4, 6), scaffold_elev=u(10, 25), scaffold_len=u(3.5, 5.5), di=3.0,
                    cards=rng.randint(7000, 8500), leaf_style=0, alt_style=3, alt_share=0.35, leaf_size=u(0.62, 0.75), leaf_spread=0.55, leaf_twig_r=0.035, droop=0.3, ref_r=11.0,
                    leaf_cols=rng.choice([["2e4d22", "3a5a28", "26421c"], ["34542a", "40602e", "2c4a22"]]), bark=["7a6e60", "6e6254", "847868"],
                    roots=7, aerial=rng.randint(40, 90), prop_share=u(0.05, 0.12))
    if family == "mango":
        H = [6, 8, 9, 10, 11, 12, 9, 13, 14, 10, 12, 15][v] * u(0.92, 1.08)
        flush = v in (3, 8)            # new leaf flush: coppery red-bronze young leaves
        cols = [["2c4a1e", "34541f", "264218"], ["30501f", "3a5a24", "2a461c"]][v % 2]
        return dict(kind="broadleaf", shape="dome" if v % 4 else "egg", height=H, crown_r=H * u(0.42, 0.55), crown_base=u(1.4, 2.2),
                    centre_t=0.5, trunk_r=0.16 + H * 0.025, lean=u(0.0, 0.06), offset=u(0.0, 0.1), squash=u(0.85, 1.15), points=rng.randint(800, 1100),
                    clumps=rng.randint(10, 16), tropism=(0.1, 0.12), scaffolds=rng.randint(3, 5), scaffold_elev=u(30, 45), scaffold_len=u(1.5, 2.5),
                    cards=rng.randint(2800, 3600), ref_r=5.0, leaf_style=0, alt_style=2, alt_share=0.25, leaf_size=u(0.5, 0.6), leaf_spread=0.35,
                    leaf_twig_r=0.02, droop=0.35, leaf_cols=cols + (["8a4a2a", "7a5030"] if flush else []), bark=["4a3e34", "54463a", "3e342c"], roots=5)
    if family == "gulmohar":
        H = [6, 7, 8, 9, 10, 11, 8, 12, 9, 10, 11, 12][v] * u(0.92, 1.08)
        bloom = [0.0, 0.15, 0.35, 0.55, 0.75, 0.85, 0.0, 0.6, 0.45, 0.25, 0.8, 0.65][v]
        return dict(kind="broadleaf", shape="umbrella", height=H, crown_r=H * u(0.75, 0.95), crown_base=u(2.4, 3.4), trunk_r=0.16 + H * 0.025,
                    lean=u(0.0, 0.1), offset=u(0.0, 0.15), squash=u(0.8, 1.15), points=rng.randint(800, 1100), clumps=rng.randint(12, 20),
                    tropism=(0.3, 0.05), scaffolds=rng.randint(3, 5), scaffold_elev=u(22, 38), scaffold_len=u(2.0, 3.5), di=2.6,
                    cards=rng.randint(4000, 5200), ref_r=7.5, leaf_style=6, leaf_size=u(0.42, 0.50), leaf_spread=0.42, leaf_twig_r=0.02, droop=0.2,
                    scale_cap=1.8, shell_min=0.2,
                    leaf_cols=rng.choice([["4f8a30", "3f7a28", "5a9438"], ["4a7c2c", "56883a", "426e26"]]), bark=["5a4a3c", "625242", "52443a"],
                    bloom=(["d83a1e", "e2501f", "c4301a", "e8642a"], bloom), roots=5)
    if family == "ashoka":
        H = [5, 6.5, 8, 9, 10, 11, 12, 13, 9.5, 7.5, 14, 10.5][v] * u(0.92, 1.08)
        return dict(kind="ashoka", height=H, trunk_r=0.08 + H * 0.012, width=u(0.9, 1.5) * (0.7 + H * 0.04), lean=u(0.0, 0.03), clear=u(0.6, 1.6),
                    spacing=u(0.13, 0.19), density=u(9, 14), gaps=u(0.02, 0.18), taper=u(0.6, 1.1), leaf_size=u(0.45, 0.6),
                    leaf_cols=rng.choice([["2c5a26", "366630", "244f20"], ["30602a", "3a6a32", "285422"], ["2a5224", "34602c"]]))
    if family == "tamarind":
        # Tamarindus indica: big, dense, dark feathery dome on a massive, rough, often leaning trunk; old roads and temple tanks
        H = [8, 10, 12, 13, 14, 15, 11, 16, 18, 13, 17, 20][v] * u(0.92, 1.08)
        return dict(kind="broadleaf", shape="dome" if v % 3 else "umbrella", height=H, crown_r=H * u(0.5, 0.62), crown_base=u(2.2, 3.4),
                    centre_t=0.52, trunk_r=0.28 + H * 0.034, lean=u(0.02, 0.12), offset=u(0.0, 0.15), squash=u(0.8, 1.15), points=rng.randint(1000, 1400),
                    clumps=rng.randint(14, 22), tropism=(0.2, 0.08), scaffolds=rng.randint(3, 5), scaffold_elev=u(28, 42), scaffold_len=u(2.5, 4.0), di=2.8,
                    cards=rng.randint(6000, 7400), ref_r=8.0, leaf_style=6, leaf_size=u(0.44, 0.52), leaf_spread=0.48, leaf_twig_r=0.025, droop=0.2,
                    scale_cap=1.7, shell_min=0.15,
                    leaf_cols=rng.choice([["3a5a24", "44662a", "33521f"], ["405e26", "4a6a2c", "36541f"], ["3c5622", "466228"]]),
                    bark=["3e3630", "4a4038", "35302a"], roots=6,
                    bloom=(["8a6a4a", "7a5c3c", "94744e"], [0.0, 0.0, 0.05, 0.08, 0.0, 0.1, 0.0, 0.06, 0.12, 0.0, 0.08, 0.1][v], 5))   # brown pods
    if family == "peepal":
        # Ficus religiosa: broad, open, irregular crown of heart-shaped, long-tipped leaves on long stalks; smooth grey fluted trunk
        H = [8, 10, 12, 13, 14, 16, 11, 17, 18, 14, 15, 19][v] * u(0.92, 1.08)
        flush = v in (2, 7)            # new leaves are pink-bronze
        return dict(kind="broadleaf", shape="umbrella" if v % 2 else "dome", height=H, crown_r=H * u(0.55, 0.7), crown_base=u(2.4, 3.6),
                    centre_t=0.5, trunk_r=0.3 + H * 0.032, lean=u(0.0, 0.08), offset=u(0.0, 0.18), squash=u(0.8, 1.15), points=rng.randint(1000, 1400),
                    clumps=rng.randint(10, 16), tropism=(0.25, 0.08), scaffolds=rng.randint(3, 6), scaffold_elev=u(25, 45), scaffold_len=u(2.5, 4.5), di=3.0,
                    cards=rng.randint(4200, 5200), ref_r=8.5, leaf_style=8, leaf_size=u(0.50, 0.58), leaf_spread=0.5, leaf_twig_r=0.025, droop=0.45,
                    scale_cap=1.7, shell_min=0.2,
                    leaf_cols=rng.choice([["4a742a", "568030", "426a26"], ["507a2e", "5c8634", "46702a"]]) + (["8a5a40", "9a6a48"] if flush else []),
                    bark=["8a8478", "7e786c", "948e80"], roots=8)
    if family == "jamun":
        # Syzygium cumini: dense, dark glossy evergreen, taller than wide when young, pale grey-brown flaky bark
        H = [7, 9, 10, 11, 12, 13, 9, 14, 15, 11, 13, 16][v] * u(0.92, 1.08)
        return dict(kind="broadleaf", shape="egg" if v % 3 == 0 else "dome", height=H, crown_r=H * u(0.36, 0.48), crown_base=u(1.6, 2.6),
                    centre_t=0.55, trunk_r=0.16 + H * 0.024, lean=u(0.0, 0.06), offset=u(0.0, 0.1), squash=u(0.85, 1.15), points=rng.randint(800, 1100),
                    clumps=rng.randint(10, 16), tropism=(0.08, 0.18), scaffolds=rng.randint(2, 4), scaffold_elev=u(40, 55), scaffold_len=u(1.5, 2.5),
                    cards=rng.randint(3000, 3800), ref_r=5.0, leaf_style=0, alt_style=3, alt_share=0.15, leaf_size=u(0.46, 0.54), leaf_spread=0.35,
                    leaf_twig_r=0.02, droop=0.3, scale_cap=1.8,
                    leaf_cols=rng.choice([["2a4820", "325224", "24401c"], ["2e4c22", "385826", "28441e"]]),
                    bark=["7a6c5e", "6e6254", "847466"], roots=5)
    if family == "pongamia":
        # Millettia (Pongamia) pinnata: low, spreading, glossy bright-green dome, often branching low; lilac sprays in spring
        H = [5, 6, 7, 8, 9, 10, 7, 11, 12, 8, 9, 10][v] * u(0.92, 1.08)
        bloom = [0.0, 0.0, 0.08, 0.0, 0.12, 0.0, 0.15, 0.0, 0.06, 0.0, 0.1, 0.0][v]
        return dict(kind="broadleaf", shape="dome", height=H, crown_r=H * u(0.5, 0.65), crown_base=u(1.0, 1.8), centre_t=0.5,
                    trunk_r=0.12 + H * 0.025, lean=u(0.0, 0.12), offset=u(0.0, 0.15), squash=u(0.8, 1.15), points=rng.randint(800, 1100),
                    clumps=rng.randint(10, 16), tropism=(0.2, 0.08), scaffolds=rng.randint(3, 5), scaffold_elev=u(30, 45), scaffold_len=u(1.2, 2.2),
                    cards=rng.randint(3000, 3800), ref_r=4.5, leaf_style=9, leaf_size=u(0.42, 0.5), leaf_spread=0.38, leaf_twig_r=0.02, droop=0.25,
                    scale_cap=1.8, leaf_cols=rng.choice([["4a7a28", "568a30", "3f6c24"], ["50802c", "5c8e34", "467228"]]),
                    bark=["6a5e50", "5e5446", "746858"], roots=5, bloom=(["c8b4d6", "d6c4e0", "b8a0c8"], bloom))
    if family == "copperpod":
        # Peltophorum pterocarpum: umbrella crown of fine dark leaves, yellow flower spikes on top, copper-red pods after
        H = [7, 8, 9, 10, 11, 12, 9, 13, 14, 10, 12, 15][v] * u(0.92, 1.08)
        bloom = [0.0, 0.2, 0.4, 0.55, 0.7, 0.3, 0.0, 0.6, 0.45, 0.25, 0.75, 0.5][v]
        pods = v in (0, 6, 9)
        return dict(kind="broadleaf", shape="umbrella", height=H, crown_r=H * u(0.6, 0.8), crown_base=u(2.2, 3.2), trunk_r=0.16 + H * 0.026,
                    lean=u(0.0, 0.08), offset=u(0.0, 0.15), squash=u(0.8, 1.15), points=rng.randint(800, 1100), clumps=rng.randint(12, 20),
                    tropism=(0.25, 0.07), scaffolds=rng.randint(3, 5), scaffold_elev=u(25, 40), scaffold_len=u(2.0, 3.5), di=2.6,
                    cards=rng.randint(4000, 5200), ref_r=7.0, leaf_style=6, leaf_size=u(0.42, 0.50), leaf_spread=0.42, leaf_twig_r=0.02, droop=0.2,
                    scale_cap=1.8, shell_min=0.2, leaf_cols=rng.choice([["2f5222", "3a5e28", "2a4a1e"], ["34562a", "3e622e"]]),
                    bark=["5e5448", "52483e", "665a4c"], roots=5,
                    bloom=(["8a3a1e", "9a4422", "7a321a"], 0.2, 5) if pods else (["e0b020", "eac030", "d4a018"], bloom))
    if family == "casuarina":
        # Casuarina equisetifolia: tall, thin, straight stem, narrow ragged cone of drooping grey-green twigs (coastal shelterbelts)
        H = [8, 10, 12, 14, 15, 16, 13, 18, 20, 11, 17, 22][v] * u(0.92, 1.08)
        return dict(kind="broadleaf", shape="cone", height=H, crown_r=H * u(0.16, 0.24), crown_base=u(1.2, 3.0), trunk_r=0.07 + H * 0.011,
                    lean=u(0.0, 0.05), offset=u(0.0, 0.08), squash=u(0.85, 1.15), points=rng.randint(450, 650), clumps=rng.randint(7, 13),
                    tropism=(0.12, 0.3), scaffolds=0, di=1.8, dk=0.4, cards=rng.randint(1300, 1700), ref_r=2.5, leaf_style=7,
                    leaf_size=u(0.5, 0.6), leaf_spread=0.22, leaf_twig_r=0.018, droop=0.6, scale_cap=1.6, shell_min=0.3, leaf_min_z=1.0,
                    leaf_cols=rng.choice([["5a6c50", "647658", "52644a"], ["5e6e54", "68785e", "56664c"]]),
                    bark=["5a4a40", "4e4038", "64544a"], roots=3)
    raise KeyError(family)


BUILDERS = {"coconut": coconut, "palmyra": palmyra, "broadleaf": broadleaf, "ashoka": ashoka}


def build(family, v):
    P = variant_params(family, v)
    rng = random.Random(1000003 * (FAMILIES.index(family) + 1) + 7907 * v)
    return BUILDERS[P["kind"]](rng, P), P
