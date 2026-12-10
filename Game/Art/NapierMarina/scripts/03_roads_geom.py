"""Project A - Napier-Marina slice, element 3 (roads): 2D layout engine (pure numpy, no Blender).

Used by 03_roads_layout.py.  AXIS CONVENTION as in every NapierMarina script: Blender metres, X east, Y north, origin = SW corner
of the slice (blender_x = UnrealX_m - 10200, blender_y = -UnrealY_m - 25850).

Model
    Alignment   a smoothed centreline (dense, 0.25 m) with a cross-section that varies along s (keyframes):
                med   median width between the two median kerb faces (0 = undivided)
                wl/wr carriageway width left/right of the median (left = +t = left of the direction of travel along +s)
                fpl/fpr footpath width behind the outer kerbs (0 = soft edge, no kerb)
                India drives on the left: the left carriageway carries the +s traffic.
    Junction    a node on one or more alignments.  Arms = alignment pieces leaving the node.  Between two arms that are
                neighbours counter-clockwise, the kerb return is a circular fillet tangent to both outer road edges; each arm is cut
                back to its mouth (the furthest tangent point), the junction surface is the polygon mouths + fillets.
    Kerb run    a chained kerb line (road on the LEFT of the direction of the run): alignment edges + junction corners.
                Per point: footpath width, kerb type, drop factor (1 = full kerb, 0 = dropped at a crossing / bridge seam).
"""
import math

import numpy as np

STEP = 0.25


def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def cumlen(P):
    return np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]


def resample(P, step=STEP):
    P = np.asarray(P, float)
    keep = np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-6]
    P = P[keep]
    d = cumlen(P)
    n = max(2, int(math.ceil(d[-1] / step)) + 1)
    s = np.linspace(0, d[-1], n)
    return np.c_[np.interp(s, d, P[:, 0]), np.interp(s, d, P[:, 1])]


def gsmooth(P, sigma, fix=(True, True)):
    """Gaussian smoothing of a uniformly resampled polyline (sigma in metres); odd reflection keeps the end tangents"""
    P = np.asarray(P, float)
    n = len(P)
    k = int(3 * sigma / STEP)
    if k < 1 or n < 4:
        return P.copy()
    x = np.arange(-k, k + 1) * STEP
    w = np.exp(-0.5 * (x / sigma) ** 2)
    w /= w.sum()
    head = 2 * P[0] - P[1:k + 1][::-1]
    tail = 2 * P[-1] - P[-k - 1:-1][::-1]
    Q = np.r_[head, P, tail]
    out = np.c_[np.convolve(Q[:, 0], w, "valid"), np.convolve(Q[:, 1], w, "valid")]
    if fix[0]:
        out[0] = P[0]
    if fix[1]:
        out[-1] = P[-1]
    return out


def seg_intersections(P, Q):
    """all intersections of polylines P (n) and Q (m): list of (i, a, j, b, point) with P[i]+a*(P[i+1]-P[i])"""
    p0, p1 = P[:-1], P[1:]
    q0, q1 = Q[:-1], Q[1:]
    r = p1 - p0
    s = q1 - q0
    rxs = r[:, None, 0] * s[None, :, 1] - r[:, None, 1] * s[None, :, 0]
    qp = q0[None, :, :] - p0[:, None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        a = (qp[..., 0] * s[None, :, 1] - qp[..., 1] * s[None, :, 0]) / rxs
        b = (qp[..., 0] * r[:, None, 1] - qp[..., 1] * r[:, None, 0]) / rxs
    ok = (np.abs(rxs) > 1e-12) & (a >= 0) & (a <= 1) & (b >= 0) & (b <= 1)
    ii, jj = np.nonzero(ok)
    return [(int(i), float(a[i, j]), int(j), float(b[i, j]), p0[i] + a[i, j] * r[i]) for i, j in zip(ii, jj)]


def poly_area(P):
    P = np.asarray(P)
    return 0.5 * float(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]))


def point_in_poly(pts, poly):
    pts = np.atleast_2d(pts)
    x, y = pts[:, 0], pts[:, 1]
    inside = np.zeros(len(pts), bool)
    px, py = poly[:, 0], poly[:, 1]
    j = len(poly) - 1
    for i in range(len(poly)):
        c = ((py[i] > y) != (py[j] > y)) & (x < (px[j] - px[i]) * (y - py[i]) / (py[j] - py[i] + 1e-300) + px[i])
        inside ^= c
        j = i
    return inside


def arc_pts(c, p0, p1, step=STEP):
    """shorter circular arc from p0 to p1 around c (radius = |p0 - c|)"""
    a0 = math.atan2(p0[1] - c[1], p0[0] - c[0])
    a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    r = float(np.linalg.norm(np.asarray(p0) - c))
    n = max(2, int(math.ceil(abs(da) * r / step)) + 1)
    a = a0 + da * np.linspace(0, 1, n)
    return np.c_[c[0] + r * np.cos(a), c[1] + r * np.sin(a)]


class Align:
    """centreline + cross-section keyframes"""

    PARAMS = dict(med=0.0, wl=3.5, wr=3.5, fpl=0.0, fpr=0.0, camber=0.02)

    def __init__(self, name, P, cls="A", smooth=0.0, **kw):
        P = resample(P)
        if smooth > 0:
            P = resample(gsmooth(P, smooth))
        self.name, self.cls = name, cls
        self.P = P
        self.s = cumlen(P)
        self.L = float(self.s[-1])
        T = np.gradient(P, axis=0)
        T /= np.linalg.norm(T, axis=1)[:, None]
        self.T = T
        self.Nl = np.c_[-T[:, 1], T[:, 0]]
        self.kf = {}
        self.info = {}
        for k, dv in self.PARAMS.items():
            self.set(k, kw.pop(k, dv))
        self.info.update(kw)

    def set(self, key, v):
        if isinstance(v, (int, float)):
            v = [(0.0, float(v))]
        pts = sorted(((s if s >= 0 else self.L + s), float(x)) for s, x in v)
        self.kf[key] = pts

    def val(self, key, s):
        pts = self.kf[key]
        s = np.asarray(s, float)
        out = np.full(s.shape, pts[0][1])
        for (s0, v0), (s1, v1) in zip(pts[:-1], pts[1:]):
            w = smoothstep(s0, s1, s) if s1 > s0 else (s >= s0).astype(float)
            out = np.where(s >= s0, v0 + (v1 - v0) * w, out)
        return out if out.ndim else float(out)

    def frame(self, s):
        s0 = np.asarray(s, float)
        s = np.clip(s0, 0, self.L)
        x = np.interp(s, self.s, self.P[:, 0])
        y = np.interp(s, self.s, self.P[:, 1])
        tx = np.interp(s, self.s, self.T[:, 0])
        ty = np.interp(s, self.s, self.T[:, 1])
        nn = np.hypot(tx, ty)
        tx, ty = tx / nn, ty / nn
        ex = s0 - s                                     # linear extrapolation beyond the ends (bridge approaches)
        return np.stack([x + ex * tx, y + ex * ty], -1), np.stack([tx, ty], -1), np.stack([-ty, tx], -1)

    def pt(self, s, t):
        p, _, n = self.frame(s)
        return p + np.asarray(t, float)[..., None] * n

    def edge_t(self, side, s):
        m = self.val("med", s) * 0.5
        return m + self.val("wl", s) if side == "L" else -(m + self.val("wr", s))

    def fp(self, side, s):
        return self.val("fpl" if side == "L" else "fpr", s)

    def project(self, q):
        q = np.asarray(q, float)
        d = np.linalg.norm(self.P - q, axis=1)
        i = int(np.argmin(d))
        return float(self.s[i]), float(np.dot(q - self.P[i], self.Nl[i]))


SGN = {"L": 1.0, "R": -1.0}


class Arm:
    def __init__(self, al, sJ, d, label):
        self.al, self.sJ, self.d, self.label = al, float(sJ), int(d), label
        self.mouth = 0.0
        self.smax = None

    def side(self, lr):
        """alignment side of this arm's left / right edge (looking outward from the node)"""
        return "L" if (lr == "left") == (self.d > 0) else "R"

    def svals(self, dist):
        return self.sJ + self.d * np.asarray(dist, float)

    def edge(self, lr, extra=0.0, upto=None):
        side = self.side(lr)
        upto = self.smax if upto is None else upto
        dist = np.arange(0.0, upto - 1e-6, STEP)
        dist = np.r_[dist, upto]
        ss = self.svals(dist)
        t = self.al.edge_t(side, ss) + SGN[side] * extra
        return self.al.pt(ss, t), dist

    def direction(self, node_xy):
        dd = min(10.0, self.smax)
        p = self.al.pt(self.svals(dd), 0.0)
        v = p - node_xy
        return math.atan2(v[1], v[0])


class Junction:
    def __init__(self, name, xy, arms, radii=None, default_r=8.0, min_mouth=1.0, info=None):
        self.name, self.xy, self.arms = name, np.asarray(xy, float), arms
        self.radii = radii or {}
        self.default_r = default_r
        self.min_mouth = min_mouth
        self.info = info or {}
        self.corners = []

    def radius(self, a, b):
        for key in ((a.label, b.label), (b.label, a.label)):
            if key in self.radii:
                return self.radii[key]
        return self.default_r

    def solve(self):
        ang = [a.direction(self.xy) for a in self.arms]
        order = np.argsort(ang)
        self.arms = [self.arms[i] for i in order]
        self.ang = [ang[i] for i in order]
        n = len(self.arms)
        tang = {id(a): [self.min_mouth] for a in self.arms}
        self.corners = []
        for k in range(n):
            A, B = self.arms[k], self.arms[(k + 1) % n]
            dang = (self.ang[(k + 1) % n] - self.ang[k]) % (2 * math.pi)
            if n == 1:
                dang = 2 * math.pi
            R = self.radius(A, B)
            c = dict(A=A, B=B, R=R, straight=True, dang=dang)
            if dang < math.radians(165) and R is not None:
                PA, dA = A.edge("left", extra=R)
                PB, dB = B.edge("right", extra=R)
                hits = seg_intersections(PA, PB)
                if hits:
                    i, a, j, b, p = min(hits, key=lambda h: (h[0] + h[1]) * STEP + (h[2] + h[3]) * STEP)
                    distA = (i + a) * STEP
                    distB = (j + b) * STEP
                    c.update(straight=False, C=p, distA=distA, distB=distB)
                    tang[id(A)].append(distA)
                    tang[id(B)].append(distB)
            self.corners.append(c)
        for a in self.arms:
            a.mouth = max(tang[id(a)]) + self.info.get("mouth_extra", {}).get(a.label, 0.0)
            if a.mouth > a.smax - 0.5:
                print(f"WARNING {self.name}: arm {a.label} mouth {a.mouth:.1f} beyond its free length {a.smax:.1f}")

    def corner_line(self, c, ext=0.0):
        """kerb (ext=0) or asphalt (ext>0, pushed under the kerb) line from A's mouth to B's mouth (road on the left)"""
        A, B = c["A"], c["B"]
        PA, dA = A.edge("left", extra=ext, upto=A.mouth)
        PB, dB = B.edge("right", extra=ext, upto=B.mouth)
        if c["straight"]:
            if A.al is B.al:
                return np.r_[PA[::-1], PB[1:]]
            return np.r_[PA[::-1], PB]
        C = c["C"]
        sa = c["distA"]
        sb = c["distB"]
        ta = A.al.pt(A.svals(sa), A.al.edge_t(A.side("left"), A.svals(sa)) + SGN[A.side("left")] * ext)
        tb = B.al.pt(B.svals(sb), B.al.edge_t(B.side("right"), B.svals(sb)) + SGN[B.side("right")] * ext)
        partA = PA[dA > sa + 1e-6][::-1]
        partB = PB[dB > sb + 1e-6]
        arc = arc_pts(C, ta, tb)
        return np.r_[partA, arc, partB] if len(partA) or len(partB) else arc

    def mouth_line(self, a, ext=0.0):
        s = a.svals(a.mouth)
        tr = a.al.edge_t(a.side("right"), s) + SGN[a.side("right")] * ext
        tl = a.al.edge_t(a.side("left"), s) + SGN[a.side("left")] * ext
        return a.al.pt(s, tr), a.al.pt(s, tl)

    def polygon(self, ext=0.3):
        out = []
        for k, a in enumerate(self.arms):
            pr, pl = self.mouth_line(a, ext)
            out.append(pr[None])
            out.append(pl[None])
            line = self.corner_line(self.corners[k], ext)
            out.append(line[1:-1])
        P = np.concatenate(out)
        keep = np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-4]
        return P[keep]
