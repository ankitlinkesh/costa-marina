"""Numpy port of the leaf-card alpha masks in the Foliage HLSL (Game/Source/ProjectAEditor/Private/ProjectAMaterialCode.h).

Used by the preview renderer so previews show the cards the way the game cuts them. Keep the two in step: every constant here has
the same value and meaning in the HLSL. Card UV: (0.5, 0) is where the twig holds the card, v runs outwards.
mask(style, uv, seed) -> (coverage 0/1, shade 0..1, vein 0..1), arrays of len(uv).
Styles: 0 leaf spray, 1 blossom, 2 long narrow, 3 one large leaf, 4 pinnate compound (neem), 5 raceme,
        6 fine bipinnate (rain tree, gulmohar, copperpod, tamarind), 7 casuarina strands, 8 peepal cluster, 9 broad pinnate (pongamia).
seed = per-instance random * 31 + card id * 7.31 (card id 0..15 from the fraction of the style parameter, see LoadTreeObj).
"""
import numpy as np

PI = np.float32(np.pi)
LEGACY = False          # True: the pre-2026-11-24 style 4 and frond masks (for before/after previews)


def h(x, y):
    """pa.h (hash without sine), elementwise on float32."""
    x = np.asarray(x, np.float32)
    y = np.asarray(y, np.float32)
    p3x = np.mod(x * np.float32(0.1031), 1.0).astype(np.float32)
    p3y = np.mod(y * np.float32(0.1031), 1.0).astype(np.float32)
    p3z = p3x.copy()
    d = p3x * (p3y + 33.33) + p3y * (p3z + 33.33) + p3z * (p3x + 33.33)
    p3x, p3y, p3z = p3x + d, p3y + d, p3z + d
    return np.mod((p3x + p3y) * p3z, 1.0).astype(np.float32)


def _leaflet(x, y, sz, wr, mode):
    """Leaflet (mode 0) or fine pinna (mode 1) in its own frame: x along from its base, y across (signed). Returns hit, shade, vein."""
    tt = x / np.maximum(sz, 1e-4)
    inside = (tt > 0.0) & (tt < 1.0)
    if mode == 0:
        yc = y - 0.10 * sz * tt * tt                                    # a little falcate
        w = 0.5 * wr * sz * np.power(np.maximum(np.sin(PI * np.power(np.clip(tt, 0, 1), 0.75)), 0.0), 0.7)
        hit = inside & (np.abs(yc) < w)
        shade = 0.82 + 0.25 * np.clip(yc / np.maximum(w, 1e-4), -1, 1)   # folded along the midrib
        vein = (np.abs(yc) < 0.0022).astype(np.float32)
        return hit, shade, vein
    # mode 1: a pinna lined with small overlapping leaflets (scalloped edge, solid inside)
    lp = np.float32(0.017)
    le = 0.030 * (1.0 - 0.55 * tt * tt)                                 # leaflet length shrinks towards the pinna tip
    ay = np.abs(y)
    xs = x - ay * 0.45                                                  # leaflets lean towards the pinna tip
    j = np.floor(xs / lp)
    dx = xs - (j + 0.5) * lp
    e = (dx / (lp * 0.52)) ** 2 + ((ay - le * 0.5) / np.maximum(le * 0.5, 1e-4)) ** 2
    hit = inside & ((e < 1.0) | (ay < 0.0018))
    shade = 0.7 + 0.3 * h(j, sz * 97.0) * np.ones_like(x)
    vein = (ay < 0.0018).astype(np.float32)
    return hit, shade, vein


def _pinnate(uv, seed, i, P):
    """One compound leaf from the twig point. P: pairs, ll (leaflet length), wr, fwd (rad), term, mode, Lmin, Lmax, spread."""
    hs = h(seed, i * 3.7 + 1.0)
    hs2 = h(seed, i * 5.3 + 2.0)
    ang = (i - (P["n"] - 1) * 0.5) * P["spread"] + (hs - 0.5) * 0.45
    L = P["Lmin"] + (P["Lmax"] - P["Lmin"]) * hs2 * (1.0 - 0.35 * np.abs(i - (P["n"] - 1) * 0.5))
    bend = (h(seed, i * 2.1 + 9.0) - 0.5) * 0.5
    bx = 0.5 + (h(seed, 4.4) - 0.5) * 0.12
    px, py = uv[:, 0] - bx, uv[:, 1] - 0.02
    sa, ca = np.sin(ang), np.cos(ang)
    s = px * sa + py * ca
    t = px * ca - py * sa
    t = t - bend * s * s / np.maximum(L, 1e-3)
    pl = P.get("pl", 0.10) * L
    pairs = P["pairs"]
    pitch = (L - pl) / pairs
    cov = np.zeros(len(uv), bool)
    shade = np.full(len(uv), 0.5, np.float32)
    vein = np.zeros(len(uv), np.float32)
    rach = (s > 0.0) & (s < L) & (np.abs(t) < 0.0045 * (1.0 - 0.5 * s / L) + 0.0015)
    cov |= rach
    vein = np.where(rach, 0.8, vein)
    side = np.where(t >= 0.0, 1.0, -1.0)
    at = np.abs(t)
    fwd = P["fwd"]
    cot = np.cos(fwd) / np.sin(fwd)
    jc = np.floor((s - at * cot - pl) / pitch - side * 0.12)
    for k in (-1.0, 0.0, 1.0):
        j = jc + k
        r1 = h(j * 1.37 + side * 11.0, seed)
        r2 = h(j * 2.71 + side * 5.0, seed + 3.3)
        ok = (j >= 0) & (j < pairs) & (r1 > P.get("miss", 0.04))
        sj = pl + (j + 0.5 + side * 0.12) * pitch
        pos = (j + 0.5) / pairs
        sz = P["ll"] * (P.get("base_sz", 0.6) + (1 - P.get("base_sz", 0.6)) * np.sqrt(np.maximum(np.sin(PI * np.clip(pos * 0.85 + 0.1, 0, 1)), 0))) * (0.86 + 0.28 * r2)
        a = fwd + (r1 - 0.5) * 0.35
        qs, qt = s - sj, at - 0.003
        x = qs * np.cos(a) + qt * np.sin(a)
        y = -qs * np.sin(a) + qt * np.cos(a)
        hit, sh, vn = _leaflet(x, y, sz, P["wr"], P["mode"])
        hit &= ok
        cov |= hit
        shade = np.where(hit, sh * (0.55 + 0.45 * r2), shade)
        vein = np.where(hit, vn, vein)
    if P["term"]:
        sz = P["ll"] * 0.95
        x, y = s - (L - 0.01), t
        hit, sh, vn = _leaflet(x, y, sz, P["wr"], P["mode"])
        cov |= hit
        shade = np.where(hit, sh * (0.55 + 0.45 * hs), shade)
        vein = np.where(hit, vn, vein)
    return cov, shade, vein


PINNATE = {
    4: dict(n=4, pairs=7, ll=0.115, wr=0.30, fwd=0.92, term=1, mode=0, Lmin=0.60, Lmax=0.84, spread=0.42, base_sz=0.6),
    6: dict(n=3, pairs=6, ll=0.17, wr=1.0, fwd=1.05, term=1, mode=1, Lmin=0.62, Lmax=0.84, spread=0.52, base_sz=0.45, miss=0.02, pl=0.2),
    9: dict(n=2, pairs=3, ll=0.22, wr=0.50, fwd=0.78, term=1, mode=0, Lmin=0.66, Lmax=0.82, spread=0.7, base_sz=0.75),
}


def _smooth(s):
    return s * s * (3.0 - 2.0 * s)


def _peepal(uv, seed):
    cov = np.zeros(len(uv), bool)
    shade = np.full(len(uv), 0.5, np.float32)
    vein = np.zeros(len(uv), np.float32)
    for i in range(5):
        f = i + seed
        ang = (i - 2.0) * 0.48 + (h(f, 1.7) - 0.5) * 0.35
        pl = 0.14 + 0.12 * h(f, 2.9)                                    # long slender petiole (why peepal leaves flutter)
        bl = 0.36 + 0.12 * h(f, 3.3)
        sa, ca = np.sin(ang), np.cos(ang)
        px, py = uv[:, 0] - 0.5, uv[:, 1] - 0.02
        s = px * sa + py * ca
        t = px * ca - py * sa
        pet = (s > 0) & (s < pl) & (np.abs(t) < 0.004)
        x = s - pl
        tt = x / bl
        W = 0.5 * bl * 0.78
        w = np.where(tt < 0.32, W * np.sqrt(np.maximum(1.0 - ((0.32 - tt) / 0.34) ** 2, 0.0)),
                     W * np.power(1.0 - _smooth(np.clip((tt - 0.32) / 0.68, 0, 1)), 1.4) + 0.0035)   # round cordate base, long drip tip
        notch = (tt < 0.06) & (np.abs(t) < 0.03 * (1.0 - tt / 0.06))
        hit = (tt > 0) & (tt < 1) & (np.abs(t) < w) & ~notch
        shf = 0.6 + 0.4 * h(f, 5.5) + 0.12 * np.clip(t / np.maximum(w, 1e-4), -1, 1)
        lat = np.mod(tt * 7.0 - np.abs(t) / bl * 3.0, 1.0)
        vn = np.maximum((np.abs(t) < 0.003).astype(np.float32), (lat < 0.06) * 0.5)
        cov |= hit | pet
        shade = np.where(hit, shf, np.where(pet, 0.5, shade))
        vein = np.where(hit, vn, np.where(pet, 1.0, vein))
    return cov, shade, vein


def _casuarina(uv, seed):
    cov = np.zeros(len(uv), bool)
    shade = np.full(len(uv), 0.5, np.float32)
    for i in range(18):
        f = i + seed
        x0 = 0.5 + (h(f, 1.1) - 0.5) * 0.75
        ln = 0.55 + 0.42 * h(f, 2.2)
        v = uv[:, 1]
        x = x0 + (h(f, 3.3) - 0.5) * 0.3 * v + 0.025 * np.sin(v * 9.0 + h(f, 4.4) * 6.28)
        w = 0.0085 * (1.0 - 0.6 * v / ln)
        hit = (v > 0.02) & (v < ln) & (np.abs(uv[:, 0] - x) < w)
        cov |= hit
        shade = np.where(hit, 0.45 + 0.55 * h(f, 5.5), shade)
    return cov, shade, np.zeros(len(uv), np.float32)


def _spray(uv, seed):
    cov = np.zeros(len(uv), bool)
    shade = np.full(len(uv), 0.5, np.float32)
    vein = np.zeros(len(uv), np.float32)
    for i in range(16):
        f = i + seed
        a = h(f, 1.3) * 6.2831853
        rr = np.sqrt(h(f, 7.7)) * 0.36
        ang = a + (h(f, 4.1) - 0.5) * 1.6
        dx, dy = uv[:, 0] - (0.5 + rr * np.cos(a)), uv[:, 1] - (0.5 + rr * np.sin(a))
        qx = dx * np.cos(ang) + dy * np.sin(ang)
        qy = -dx * np.sin(ang) + dy * np.cos(ang)
        taper = np.clip(0.5 - qx / 0.34, 0, 1)
        e = qx * qx / (0.17 * 0.17) + qy * qy / (0.062 * 0.062 * (0.35 + taper))
        hit = e < 1.0
        cov |= hit
        shade = np.where(hit, h(f, 2.2), shade)
        vein = np.where(hit, ((np.abs(qy) < 0.006) & (qx > -0.1)).astype(np.float32), vein)
    return cov, shade, vein


def _blossom(uv, seed):
    cov = np.zeros(len(uv), bool)
    shade = np.full(len(uv), 0.5, np.float32)
    for i in range(26):
        f = i + seed
        c = (0.5 + 0.8 * (h(f, 1.1) - 0.5) * 0.95, 0.5 + 0.8 * (h(f, 2.3) - 0.5) * 0.95)
        rad = 0.045 + 0.035 * h(f, 3.7)
        dd = np.hypot(uv[:, 0] - c[0], uv[:, 1] - c[1]) / rad
        hit = dd < 1.0
        cov |= hit
        shade = np.where(hit, np.interp(np.clip(1.15 - dd, 0, 1), [0, 1], [0.35, 1.0]) * (0.8 + 0.2 * h(f, 5.1)), shade)
    return cov, shade, np.zeros(len(uv), np.float32)


def _narrow(uv, seed):
    cov = np.zeros(len(uv), bool)
    shade = np.full(len(uv), 0.5, np.float32)
    vein = np.zeros(len(uv), np.float32)
    for i in range(18):
        f = i + seed
        bx = 0.1 + 0.8 * h(f, 1.9)
        ang = (h(f, 3.3) - 0.5) * 0.7
        ln = 0.5 + 0.45 * h(f, 6.1)
        dx, dy = uv[:, 0] - bx, uv[:, 1] - 0.03
        qx = dy * np.cos(ang) + dx * np.sin(ang)
        qy = dx * np.cos(ang) - dy * np.sin(ang)
        t = qx / ln
        wdt = 0.032 * (1.0 - t * 0.85)
        hit = (t > 0) & (t < 1) & (np.abs(qy) < wdt)
        cov |= hit
        shade = np.where(hit, h(f, 2.2), shade)
        vein = np.where(hit, (np.abs(qy) < 0.004).astype(np.float32), vein)
    return cov, shade, vein


def _large(uv, seed):
    t = (uv[:, 1] - 0.03) / 0.94
    halfw = 0.44 * np.power(np.maximum(np.sin(PI * np.power(np.clip(t, 0, 1), 0.8)), 0), 0.75)
    xx = uv[:, 0] - 0.5
    hit = (t > 0) & (t < 1) & (np.abs(xx) < halfw)
    shade = 0.55 + 0.45 * h(np.floor(t * 9.0) + seed, 5.0)
    side = np.mod(t * 7.0 + np.abs(xx) * 5.0, 1.0)
    vein = np.maximum((np.abs(xx) < 0.012).astype(np.float32), (side < 0.05) * 0.8)
    return hit, np.where(hit, shade, 0.5), np.where(hit, vein, 0)


def _raceme(uv, seed):
    cov = np.zeros(len(uv), bool)
    shade = np.full(len(uv), 0.5, np.float32)
    for k in range(4):
        cx = 0.2 + 0.2 * k + 0.05 * (h(k + seed, 8.1) - 0.5)
        ln = 0.65 + 0.3 * h(k + seed, 9.3)
        fy = np.mod(uv[:, 1] * 12.0, 1.0) - 0.5
        dl = np.hypot((uv[:, 0] - cx) * 12.0, fy)
        taper = 1.0 - uv[:, 1] / ln * 0.5
        hit = (uv[:, 1] > 0.02) & (uv[:, 1] < ln) & (dl < 0.75 * taper)
        cov |= hit
        shade = np.where(hit, np.interp(np.clip(1.0 - dl / (0.75 * taper), 0, 1), [0, 1], [0.45, 1.0]), shade)
    return cov, shade, np.zeros(len(uv), np.float32)


def _legacy4(uv, seed):
    """The old feathery style 4 (three straight rachises, triangular leaflets): the sawtooth seen in the game."""
    cov = np.zeros(len(uv), bool)
    shade = np.full(len(uv), 0.5, np.float32)
    vein = np.zeros(len(uv), np.float32)
    for k in range(3):
        x = uv[:, 0] - (0.2 + 0.3 * k)
        row = uv[:, 1] * 11.0
        fv = np.mod(row, 1.0) - 0.5
        ax = np.abs(x)
        leaf = (ax < 0.15) & (ax > 0.01) & (np.abs(fv) < 0.3 * (1.0 - ax / 0.16))
        stem = ax < 0.008
        hit = (uv[:, 1] > 0.04) & (uv[:, 1] < 0.97) & (leaf | stem)
        cov |= hit
        shade = np.where(hit, 0.45 + 0.5 * h(np.floor(row) + k * 7.0, seed), shade)
        vein = np.where(hit, stem * 0.6, vein)
    return cov, shade, vein


def mask(style, uv, seed):
    """Vectorised over fragments; style is a scalar (callers group by style), seed an array or scalar."""
    uv = np.asarray(uv, np.float32)
    seed = np.broadcast_to(np.asarray(seed, np.float32), (len(uv),)).astype(np.float32)
    style = int(style)
    if LEGACY and style == 4:
        return _legacy4(uv, seed)
    if style in PINNATE:
        P = PINNATE[style]
        cov = np.zeros(len(uv), bool)
        shade = np.full(len(uv), 0.5, np.float32)
        vein = np.zeros(len(uv), np.float32)
        for i in range(P["n"]):
            c, s, v = _pinnate(uv, seed, float(i), P)
            cov |= c
            shade = np.where(c, s, shade)
            vein = np.where(c, v, vein)
        return cov, shade, vein
    return {0: _spray, 1: _blossom, 2: _narrow, 3: _large, 5: _raceme, 7: _casuarina, 8: _peepal}[style](uv, seed)
