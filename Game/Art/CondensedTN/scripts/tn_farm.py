"""Models for the Kolli Hills hamlets, made from scratch: farmhouse, coconut palm, banana plant.

Every function returns {material: (vertices, quads)} in metres; z = 0 is the ground.  A farmhouse looks along +x.
"""
import numpy as np

# wall, band along the foot of the wall, doors and shutters
STYLES = [((.74, .70, .60), (.30, .07, .04), (.05, .20, .32)), ((.62, .40, .14), (.30, .07, .04), (.07, .22, .13)),
          ((.30, .48, .55), (.62, .58, .50), (.28, .12, .05)), ((.70, .60, .44), (.12, .26, .22), (.28, .12, .05))]


class Parts:
    def __init__(self):
        self.d = {}

    def add(self, mat, v, f):
        a = self.d.setdefault(mat, [[], [], 0])
        a[0].append(np.asarray(v, float)); a[1].append(np.asarray(f, int) + a[2]); a[2] += len(v)

    def box(self, mat, x0, x1, y0, y1, z0, z1):
        v = [(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        self.add(mat, v, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])

    def grid(self, mat, P):
        """surface through a (rows, columns, 3) array of points"""
        n, m = P.shape[:2]
        a = (np.arange(n - 1)[:, None] * m + np.arange(m - 1)).ravel()
        self.add(mat, P.reshape(-1, 3), np.c_[a, a + 1, a + m + 1, a + m])

    def done(self):
        return {k: (np.vstack(v), np.vstack(f)) for k, (v, f, _) in self.d.items()}


def house(seed=0):
    p = Parts()
    rng = np.random.default_rng(seed)
    L, B, ridge, pitch = 4.0 + 0.5 * (seed % 2), 2.5, 4.5, 0.42      # half length, half depth, ridge height, roof slope
    roof = lambda x: ridge - abs(x) * pitch
    p.box("plinth", -B - .25, 4.15, -L - .25, L + .25, -1.2, .42)
    p.box("plinth", 4.15, 4.5, -.8, .8, -1.2, .22)                   # step
    top = roof(B) - .12
    for mat, z0, z1, o in (("band", .42, 1.15, .015), ("wall", 1.15, top, 0)):
        p.box(mat, -B - o, B + o, -L - o, L + o, z0, z1)
    for s in (-1, 1):                                                # gables
        q = [(-B, s * L, top), (B, s * L, top), (.02, s * L, ridge - .12), (-.02, s * L, ridge - .12)]
        p.add("wall", q, [(0, 1, 2, 3) if s < 0 else (3, 2, 1, 0)])
    p.box("wood", B, B + .05, -.55, .55, .42, 2.5)                   # door with frame and planks
    for y in (-.46, 0):
        p.box("paint", B + .05, B + .09, y + .02, y + .44, .46, 2.42)
    for y in (-L * .58, L * .58):                                    # windows with open shutters and bars
        p.box("dark", B, B + .03, y - .45, y + .45, 1.3, 2.35)
        for k in np.linspace(-.36, .36, 5):
            p.box("wood", B + .03, B + .05, y + k - .012, y + k + .012, 1.3, 2.35)
        for e in (-1, 1):
            p.box("paint", B + .02, B + .06, y + e * .47 if e > 0 else y - .92, y + .92 if e > 0 else y - .47, 1.28, 2.37)
        p.box("plinth", B, B + .12, y - .95, y + .95, 1.2, 1.28)
    for y in (-L * .45, L * .45):
        p.box("dark", -B - .03, -B, y - .35, y + .35, 1.5, 2.25)
    for y in np.linspace(-L + .15, L - .15, 5 if L > 4.2 else 4):    # verandah posts on stone feet, beam
        p.box("plinth", 3.78, 4.02, y - .12, y + .12, .42, .62)
        p.box("wood", 3.83, 3.97, y - .07, y + .07, .62, roof(3.9) - .2)
    p.box("wood", 3.82, 3.98, -L - .1, L + .1, roof(3.9) - .2, roof(3.9) - .06)
    for y in (-L * .72, L * .30):                                    # thinnai: the masonry bench of the verandah
        p.box("band", B + .12, B + .75, y - .9, y + .9, .42, .85)
    for x1, n in ((4.75, 17), (-3.3, 12)):                           # tiled slopes: round ribs, stepped courses
        y = np.linspace(-L - .55, L + .55, int((2 * L + 1.1) / .23) * 4 + 1)
        t = np.repeat(np.linspace(0, 1, n + 1), 2)[1:-1]
        lift = np.tile([0, .035], n)
        rib = .035 * np.abs(np.sin(np.pi * (y - y[0]) / .23))
        sag = .02 * np.sin(y * 1.3 + seed)
        P = np.stack([np.tile((t * x1)[:, None], (1, len(y))), np.tile(y, (len(t), 1)), ridge - np.abs(t * x1)[:, None] * pitch + lift[:, None] + rib + sag], -1)
        p.grid("tile", P if x1 < 0 else P[:, ::-1])
        low = P.copy(); low[..., 2] = (ridge - np.abs(t * x1) * pitch - .05)[:, None]
        p.grid("wood", low[::2, ::8])                                # underside
    a = np.linspace(0, np.pi, 9)                                     # ridge tiles
    y = np.linspace(-L - .6, L + .6, 30)
    p.grid("tile", np.stack([np.tile(.16 * np.cos(a), (30, 1)), np.tile(y[:, None], (1, 9)), np.tile(ridge - .02 + .15 * np.sin(a), (30, 1))], -1))
    w = rng.uniform(-L * .8, L * .8)                                 # water pot by the wall, firewood stack
    for r0, z0, z1 in ((.2, .42, .62), (.26, .55, .72), (.14, .72, .82)):
        p.box("clay", 3.2 - r0, 3.2 + r0, w - r0, w + r0, z0, z1)
    for i in range(14):
        z = .42 + .13 * (i // 5)
        p.box("wood", -B - .95 + rng.uniform(0, .1), -B - .05, -L + .3 + (i % 5) * .15, -L + .42 + (i % 5) * .15, z - .4, z - .28)
    return p.done()


def blade(p, mat, root, yaw, pitch, length, width, droop, n, fold=0.0):
    """one long leaf: a strip that rises at `pitch` and bends down towards its tip"""
    t = np.linspace(0, 1, n)
    ang = pitch - droop * t
    r, z = np.r_[0, np.cumsum(np.cos(ang[:-1]))] * length / (n - 1), np.r_[0, np.cumsum(np.sin(ang[:-1]))] * length / (n - 1)
    d, s = np.array([np.cos(yaw), np.sin(yaw)]), np.array([-np.sin(yaw), np.cos(yaw)])
    w = width * np.sin(np.pi * np.clip(t * .93 + .06, 0, 1)) ** .6
    mid = np.c_[root[0] + d[0] * r, root[1] + d[1] * r, root[2] + z]
    side = np.c_[s[0] * w, s[1] * w, -fold * w]
    if mat:
        p.grid(mat, np.stack([mid - side, mid, mid + side], 1))
    return mid, s, ang


def palm(seed=0):
    p = Parts()
    rng = np.random.default_rng(100 + seed)
    H, lean = (11.5, 8.5, 13.5)[seed % 3], (.9, 1.6, .5)[seed % 3]
    t, a = np.linspace(0, 1, 26), np.linspace(0, 2 * np.pi, 9)
    cx, rad = lean * t ** 1.8, (.13 + .10 * np.exp(-t * 14)) * (1 - .25 * t) * (1 + .05 * (np.arange(26) % 2))
    p.grid("trunk", np.stack([cx[:, None] + rad[:, None] * np.cos(a), rad[:, None] * np.sin(a), np.tile((t * H - .3)[:, None], (1, 9))], -1))
    root = np.array([lean, 0, H - .35])
    for i in range(22):
        age = i / 21                                                 # young fronds stand up, old ones hang
        yaw, L = i * 2.39996 + rng.uniform(-.1, .1), rng.uniform(3.6, 4.4)
        mid, s, ang = blade(p, "stalk", root, yaw, 1.25 - 1.45 * age, L, .035, 1.15 + .3 * age, 18)
        u = np.linspace(.14, .99, 46)
        m = np.stack([np.interp(u, np.linspace(0, 1, 18), mid[:, k]) for k in range(3)], 1)
        dr = np.gradient(m, axis=0); dr /= np.linalg.norm(dr, axis=1)[:, None]
        ln = 1.0 * np.sin(np.pi * (u * .86 + .12)) ** .7 + .12
        for e in (-1, 1):
            out = np.c_[e * s[0] * np.ones(46), e * s[1] * np.ones(46), np.zeros(46)] * .75 + dr * .55
            h = rng.uniform(.28, .6, 46)[:, None] * [0, 0, 1]
            a1, a2 = m + (out - h * .3) * ln[:, None] * .5, m + (out - h * 1.5) * ln[:, None]
            w = dr * .028
            v = np.stack([m - w, m + w, a1 + w, a1 - w, a2 + w * .2, a2 - w * .2], 1).reshape(-1, 3)
            b = np.arange(46)[:, None] * 6
            p.add("frond", v, np.vstack([b + [0, 1, 2, 3], b + [3, 2, 4, 5]]))
    for i in range(9):                                               # coconuts
        y = i * 2.4
        c = root + [np.cos(y) * .24, np.sin(y) * .24, -.22 - .12 * (i % 2)]
        la, lo = np.linspace(-np.pi / 2, np.pi / 2, 6), np.linspace(0, 2 * np.pi, 8)
        p.grid("nut", np.stack([c[0] + .12 * np.cos(la)[:, None] * np.cos(lo), c[1] + .12 * np.cos(la)[:, None] * np.sin(lo), np.tile(c[2] + .15 * np.sin(la)[:, None], (1, 8))], -1))
    return p.done()


def banana(seed=0):
    p = Parts()
    rng = np.random.default_rng(200 + seed)
    for k in range(3):                                               # a clump of three stems
        x, y, H = *(rng.uniform(-.7, .7, 2)), rng.uniform(1.6, 2.6)
        t, a = np.linspace(0, 1, 6), np.linspace(0, 2 * np.pi, 8)
        r = .11 - .05 * t
        p.grid("stem", np.stack([x + r[:, None] * np.cos(a), y + r[:, None] * np.sin(a), np.tile((t * H - .2)[:, None], (1, 8))], -1))
        for i in range(8):
            blade(p, "banana", (x, y, H - .25), i * 2.39996 + rng.uniform(-.2, .2), 1.35 - .11 * i, rng.uniform(1.7, 2.3), .27, 1.2 + .12 * i, 11, .25)
    return p.done()


if __name__ == "__main__":                                           # python tn_farm.py
    for f, size in ((house, (9, 11, 6)), (palm, (9, 9, 17)), (banana, (6, 6, 5))):
        for s in range(4):
            for m, (v, q) in f(s).items():
                assert np.isfinite(v).all() and q.min() >= 0 and q.max() < len(v), (f.__name__, m)
                assert (np.ptp(v, 0) <= size).all(), (f.__name__, m, np.ptp(v, 0))
        print(f.__name__, sum(len(q) for _, q in f(0).values()), "quads")
