"""Procedural textures for the Chennai compound-wall kit (pure numpy, seeded, no external images).

Every texture is generated here; nothing is downloaded. PNGs are written with zlib directly so the bytes are deterministic.
Array convention: row 0 = bottom of the texture (V = 0 = ground level), column 0 = U = 0. The PNG writer flips rows on save.
All wall/metal textures are periodic in U (horizontal) so any U offset tiles seamlessly; V is not periodic (it encodes height).

Texture families (metres covered by one texture tile, pixels):
  plaster  3.84 x 2.56 m, 2048 x 1024  - 5 paint colours + limewash trim, shared normal and ORM
  brick    3.84 x 2.56 m, 2048 x 1024  - exposed English-bond country brick, unfinished joints
  block    4.00 x 2.56 m, 2048 x 1024  - solid concrete block, running bond
  metal    1.00 x 2.00 m,  512 x 1024  - painted mild steel (green, black, maroon, silver), rust, dust
  kolam    1.80 x 1.80 m, 1024 x 1024  - rice-flour kolam on a damp swept patch, RGBA
  palette  8 x 8 flat cells,  64 x 64  - small parts (glass, wire, brass, granite, enamel, rubber)
ORM packing: R = ambient occlusion, G = roughness, B = metallic. Normals are OpenGL convention (+Y up), like Poly Haven.
"""
import math
import struct
import zlib

import numpy as np

PLASTER_W, PLASTER_H = 3.84, 2.56
BRICK_W, BRICK_H = 3.84, 2.56
BLOCK_W, BLOCK_H = 4.00, 2.56
METAL_W, METAL_H = 1.00, 2.00
KOLAM_S = 1.80

# paint colours, sRGB 0..1, deliberately chalky and desaturated (old distemper / exterior emulsion after a few monsoons)
PLASTER_COLOURS = {
    "cream": (0.79, 0.73, 0.59),
    "paleyellow": (0.83, 0.75, 0.50),
    "lightgreen": (0.60, 0.69, 0.55),
    "skyblue": (0.59, 0.70, 0.77),
    "terracotta": (0.76, 0.55, 0.48),
    "limewash": (0.81, 0.80, 0.75),
}
METAL_COLOURS = {
    "green": (0.16, 0.30, 0.20),
    "black": (0.075, 0.075, 0.075),
    "maroon": (0.30, 0.09, 0.08),
    "silver": (0.58, 0.59, 0.60),
}


# ------------------------------------------------------------------ PNG
def write_png(path, arr):
    """arr: float (h, w, c) in 0..1, row 0 = bottom. c = 1, 3 or 4."""
    a = np.clip(np.asarray(arr, dtype=np.float64), 0.0, 1.0)
    if a.ndim == 2:
        a = a[:, :, None]
    h, w, c = a.shape
    data = (a[::-1] * 255.0 + 0.5).astype(np.uint8)
    ctype = {1: 0, 3: 2, 4: 6}[c]
    raw = b"".join(b"\x00" + data[r].tobytes() for r in range(h))

    def chunk(tag, payload):
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# ------------------------------------------------------------------ noise
def smooth(t):
    return t * t * (3.0 - 2.0 * t)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def vnoise(h, w, cy, cx, rng):
    """Value noise, periodic across the width (cx cells), cy cells over the height. Returns (h, w) in 0..1."""
    cx = max(1, int(round(cx)))
    cy = max(1, int(round(cy)))
    lat = rng.random((cy + 2, cx)).astype(np.float32)
    xs = (np.arange(w) + 0.5) / w * cx
    ys = (np.arange(h) + 0.5) / h * cy
    ix = np.floor(xs).astype(np.int64)
    iy = np.floor(ys).astype(np.int64)
    fx = smooth(xs - ix).astype(np.float32)
    fy = smooth(ys - iy).astype(np.float32)[:, None]
    ix0, ix1 = ix % cx, (ix + 1) % cx
    a = lat[np.ix_(iy, ix0)]
    b = lat[np.ix_(iy, ix1)]
    c = lat[np.ix_(iy + 1, ix0)]
    d = lat[np.ix_(iy + 1, ix1)]
    top = a + (b - a) * fx
    bot = c + (d - c) * fx
    return top + (bot - top) * fy


def fbm(h, w, cy, cx, rng, octaves=4, gain=0.5, lac=2.0):
    tot = np.zeros((h, w), np.float32)
    amp, norm = 1.0, 0.0
    for o in range(octaves):
        tot += amp * vnoise(h, w, cy * lac ** o, cx * lac ** o, rng)
        norm += amp
        amp *= gain
    t = tot / norm
    # stretch back toward 0..1 (fbm piles up around 0.5)
    lo, hi = np.percentile(t, 1), np.percentile(t, 99)
    return np.clip((t - lo) / (hi - lo + 1e-6), 0.0, 1.0)


def fbm1d(w, cx, rng, octaves=4):
    return fbm(1, w, 1, cx, rng, octaves)[0]


def blur(a, r, passes=3):
    """Approximate gaussian: repeated box blur, wrapping in x, clamped in y. r in pixels."""
    r = int(max(1, r))
    out = a.astype(np.float32)
    for _ in range(passes):
        p = np.concatenate([out[:, -r:], out, out[:, :r]], axis=1)
        c = np.cumsum(np.pad(p, ((0, 0), (1, 0))), axis=1)
        out = (c[:, 2 * r + 1:] - c[:, :-2 * r - 1]) / (2 * r + 1)
        p = np.concatenate([np.repeat(out[:1], r, 0), out, np.repeat(out[-1:], r, 0)], axis=0)
        c = np.cumsum(np.pad(p, ((1, 0), (0, 0))), axis=0)
        out = (c[2 * r + 1:] - c[:-2 * r - 1]) / (2 * r + 1)
    return out


def lerp(a, b, t):
    if np.ndim(t) == 2:
        t = t[:, :, None]
    return a + (np.asarray(b) - a) * t


def normal_from_height(hgt, ppm_x, ppm_y, strength=1.0):
    """hgt in metres -> OpenGL tangent normal (h, w, 3) in 0..1."""
    dx = (np.roll(hgt, -1, axis=1) - np.roll(hgt, 1, axis=1)) * 0.5 * ppm_x
    up = np.concatenate([hgt[1:], hgt[-1:]], 0)
    dn = np.concatenate([hgt[:1], hgt[:-1]], 0)
    dy = (up - dn) * 0.5 * ppm_y
    nx, ny = -dx * strength, -dy * strength
    nz = np.ones_like(nx)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / ln, ny / ln, nz / ln], -1) * 0.5 + 0.5


def ao_from_height(hgt, ppm, depth=0.006, radius_m=0.02):
    """Cheap cavity AO: how far a pixel sits below its blurred neighbourhood."""
    b = blur(hgt, radius_m * ppm, 2)
    return np.clip(1.0 - np.maximum(b - hgt, 0.0) / depth, 0.35, 1.0)


def grid(h, w, W, H):
    xs = (np.arange(w) + 0.5) / w * W
    zs = (np.arange(h) + 0.5) / h * H
    return xs[None, :].astype(np.float32), zs[:, None].astype(np.float32)


def draw_polyline(mask, pts, ppm_x, ppm_y, width_px=1.0, val=1.0):
    """Rasterise a polyline (metres) into mask (max-combine), wrapping in x."""
    h, w = mask.shape
    for (x0, z0), (x1, z1) in zip(pts[:-1], pts[1:]):
        n = int(max(abs(x1 - x0) * ppm_x, abs(z1 - z0) * ppm_y) * 2) + 2
        for t in np.linspace(0, 1, n):
            px = (x0 + (x1 - x0) * t) * ppm_x
            py = (z0 + (z1 - z0) * t) * ppm_y
            r = int(math.ceil(width_px))
            for oy in range(-r, r + 1):
                yy = int(py) + oy
                if yy < 0 or yy >= h:
                    continue
                for ox in range(-r, r + 1):
                    d = math.hypot(ox, oy)
                    if d <= width_px:
                        xx = (int(px) + ox) % w
                        mask[yy, xx] = max(mask[yy, xx], val * (1.0 - 0.5 * d / max(width_px, 1e-3)))


# ------------------------------------------------------------------ masonry generators
BRICK_TONES = np.array([(0.52, 0.30, 0.22), (0.47, 0.27, 0.20), (0.56, 0.35, 0.26), (0.42, 0.24, 0.19),
                        (0.58, 0.41, 0.31), (0.50, 0.32, 0.24), (0.36, 0.22, 0.18), (0.54, 0.33, 0.25)], np.float32)


def masonry(h, w, W, H, rng, unit_h, lens, mortar, bond, unit_noise=1.0):
    """Unit pattern. Returns dict: unit id-based tone index, edge distance (m), mortar mask, per-unit random (0..1),
    unit-local coordinates. lens: (stretcher, header) lengths for english bond, or (len,) for running bond."""
    X, Z = grid(h, w, W, H)
    X = np.broadcast_to(X, (h, w))
    Z = np.broadcast_to(Z, (h, w))
    k = np.floor(Z / unit_h).astype(np.int64)
    zc = Z - k * unit_h
    if bond == "english":
        L = np.where(k % 2 == 0, lens[0], lens[1])
        off = np.where(k % 4 == 1, lens[1] * 0.5, np.where(k % 4 == 3, -lens[1] * 0.5, 0.0))
        off = np.where(k % 4 == 2, lens[0] * 0.5, off)   # stretcher courses alternate half-bond for a slightly irregular look
    else:
        L = np.full_like(X, lens[0])
        off = np.where(k % 2 == 1, lens[0] * 0.5, 0.0)
    xo = (X + off) % W
    j = np.floor(xo / L).astype(np.int64)
    xc = xo - j * L
    n_per = np.round(W / L).astype(np.int64)
    j = j % n_per
    ex = np.minimum(xc - mortar, L - xc)
    ez = np.minimum(zc - mortar, unit_h - zc)
    e = np.minimum(ex, ez)
    tbl = rng.random((512, 64, 4)).astype(np.float32)
    rnd = tbl[k % 512, j % 64]
    return {"e": e, "mortar": (e < 0).astype(np.float32), "rnd": rnd, "xc": xc, "zc": zc, "L": L, "X": X, "Z": Z, "k": k}


def brick_field(h, w, W, H, rng, ppm):
    """Country brick (230 x 110 x 75 mm, 10 mm joints), English bond. Returns albedo, height (m), mortar mask."""
    m = masonry(h, w, W, H, rng, 0.085, (0.24, 0.12), 0.010, "english")
    e, rnd = m["e"], m["rnd"]
    idx = (rnd[..., 0] * len(BRICK_TONES)).astype(np.int64) % len(BRICK_TONES)
    base = BRICK_TONES[idx]
    # fire flashing: one end of each brick darker, plus surface mottling and pits
    flash = m["xc"] / m["L"]
    flash = np.where(rnd[..., 1] > 0.5, flash, 1.0 - flash)
    base = base * (0.86 + 0.14 * flash[..., None]) * (0.92 + 0.16 * rnd[..., 2:3])
    mott = fbm(h, w, H * 22, W * 22, rng, 4)
    pits = fbm(h, w, H * 160, W * 160, rng, 2)
    base = base * (0.88 + 0.22 * mott[..., None])
    base = base * np.where(pits[..., None] > 0.82, 0.7, 1.0)
    # mortar: grey-brown cement sand, uneven, squeezed out at the joints (unfinished work)
    mn = fbm(h, w, H * 60, W * 60, rng, 3)
    squeeze = (e < 0.004 + 0.007 * mn) & (mn > 0.45)
    mortar = ((e < 0) | squeeze).astype(np.float32)
    mcol = np.array([0.47, 0.45, 0.41], np.float32) * (0.8 + 0.3 * mn[..., None])
    alb = lerp(base, mcol, mortar)
    # height: rounded brick arrises, recessed raked joints, proud squeeze-out, per-brick unevenness
    edge = smoothstep(0.0, 0.007, e)
    hb = 0.004 * edge + 0.0015 * (rnd[..., 3] - 0.5) + 0.0006 * (mott - 0.5) - 0.0012 * (pits > 0.82)
    hm = -0.004 + 0.0025 * mn
    hgt = np.where(e < 0, hm, hb)
    hgt = np.where(squeeze, 0.0045 + 0.001 * mn, hgt)
    return alb.astype(np.float32), hgt.astype(np.float32), mortar


# ------------------------------------------------------------------ plaster family
def plaster_set(seed=101):
    rng = np.random.default_rng(seed)
    W, H = PLASTER_W, PLASTER_H
    w, h = 2048, 1024
    ppx, ppy = w / W, h / H
    X, Z = grid(h, w, W, H)

    # sand-faced plaster micro relief + trowel undulation
    sand = fbm(h, w, H * 140, W * 140, rng, 3)
    trowel = fbm(h, w, H * 2.5, W * 2.5, rng, 4)
    hgt = 0.0005 * (sand - 0.5) + 0.0025 * (trowel - 0.5)

    tone = fbm(h, w, H * 1.6, W * 1.6, rng, 5)
    chalk = smoothstep(0.55, 0.85, fbm(h, w, H * 1.2, W * 1.2, rng, 5)) * 0.35
    brushn = fbm(h, w, H * 3, W * 30, rng, 3)              # faint horizontal-ish roller marks

    # black fungal / rain streaks below the coping: per column start height and length
    zstart = 1.30 + 1.20 * fbm1d(w, W * 1.6, rng, 4)[None, :]
    slen = 0.20 + 0.70 * fbm1d(w, W * 3.0, rng, 3)[None, :]
    colden = smoothstep(0.40, 0.90, fbm1d(w, W * 45, rng, 3))[None, :] * smoothstep(0.15, 0.7, fbm1d(w, W * 5, rng, 2)[None, :])
    fine = fbm(h, w, H * 2.0, W * 90, rng, 3)
    t = np.clip((zstart - Z) / slen, 0.0, None)
    streak = np.exp(-t * 1.7) * colden * (0.35 + 0.65 * fine)
    zc = 1.45 + 0.6 * fbm1d(w, W * 2.2, rng, 3)[None, :]
    curtain = np.exp(-np.clip(zc - Z, 0, None) / 0.18) * 0.22 * smoothstep(0.2, 0.8, fbm(h, w, H * 1.0, W * 25, rng, 3))
    streak = np.clip(streak + curtain, 0.0, 0.8)

    # mud splash band at the bottom (red laterite soil thrown up by rain and traffic)
    hb = 0.16 + 0.16 * fbm1d(w, W * 2.5, rng, 4)[None, :]
    edge_n = fbm(h, w, H * 12, W * 12, rng, 3)
    dirt = 1.0 - smoothstep(hb - 0.07, hb + 0.05, Z + 0.07 * (edge_n - 0.5))
    dirt = dirt * (0.55 + 0.35 * fbm(h, w, H * 6, W * 6, rng, 3))
    speck = fbm(h, w, H * 90, W * 90, rng, 2)
    sp_thr = 0.80 + 0.35 * smoothstep(0.0, 0.75, Z)
    specks = (speck > sp_thr).astype(np.float32) * 0.8
    dirt = np.clip(np.maximum(dirt, specks), 0.0, 1.0)
    wet = 1.0 - smoothstep(0.0, 0.07, Z)                  # ground-line damp darkening

    # chipped plaster exposing brick, mostly near the bottom, a few higher up
    chipn = fbm(h, w, H * 4.5, W * 4.5, rng, 5)
    thr = 0.99 - 0.16 * np.exp(-Z / 0.22)
    chip = smoothstep(thr, thr + 0.006, chipn)
    ring = smoothstep(thr - 0.018, thr - 0.010, chipn) * (1.0 - chip)
    inner = smoothstep(thr + 0.012, thr + 0.03, chipn)     # deepest part shows brick, rim shows grey scratch coat
    balb, bhgt, _ = brick_field(h, w, W, H, rng, ppx)

    # hairline cracks (random walks), mostly rising from the bottom or from chips
    crack = np.zeros((h, w), np.float32)
    for _ in range(5):
        x, z = rng.uniform(0, W), rng.uniform(0.0, 0.7)
        pts = [(x, z)]
        ang = math.pi / 2 + rng.uniform(-0.6, 0.6)
        for _s in range(int(rng.integers(6, 16))):
            ang += rng.normal(0, 0.35)
            ang = min(max(ang, 0.3), math.pi - 0.3)
            x += math.cos(ang) * 0.035
            z += math.sin(ang) * 0.035
            pts.append((x, z))
        draw_polyline(crack, pts, ppx, ppy, width_px=0.7, val=0.6)
    crack_halo = blur(crack, 3, 2)

    # torn poster scraps (paper residue), two or three, faint
    paper = np.zeros((h, w), np.float32)
    pn = fbm(h, w, H * 25, W * 25, rng, 3)
    for _ in range(3):
        x0, z0 = rng.uniform(0, W - 0.6), rng.uniform(0.75, 1.25)
        pw, ph = rng.uniform(0.25, 0.5), rng.uniform(0.2, 0.4)
        dx = np.minimum(X - x0, x0 + pw - X)
        dz = np.minimum(Z - z0, z0 + ph - Z)
        dd = np.minimum(dx, dz) + 0.08 * (pn - 0.5)
        paper = np.maximum(paper, smoothstep(0.0, 0.01, dd) * (pn > 0.35) * 0.7)

    # height composite
    hgt = hgt - 0.0012 * crack
    hgt = np.where(chip > 0.5, -0.010 + 0.6 * bhgt * inner + 0.002 * (sand - 0.5), hgt)
    hgt = hgt - 0.002 * ring
    hgt = hgt + 0.0003 * paper
    ao = ao_from_height(hgt, ppx, 0.008, 0.015)
    ao = ao * (1.0 - 0.5 * crack_halo)
    nrm = normal_from_height(hgt, ppx, ppy, 1.0)

    rough = 0.86 + 0.06 * sand + 0.04 * dirt - 0.05 * chalk
    rough = np.where(chip > 0.5, 0.92, rough)
    orm = np.stack([ao, np.clip(rough, 0, 1), np.zeros_like(ao)], -1)

    scratch_coat = np.array([0.60, 0.58, 0.54], np.float32) * (0.9 + 0.2 * sand[..., None])
    mud = np.array([0.46, 0.33, 0.25], np.float32)
    mud_dark = np.array([0.30, 0.22, 0.17], np.float32)
    fungus = np.array([0.16, 0.16, 0.14], np.float32)
    out = {}
    for name, col in PLASTER_COLOURS.items():
        c = np.empty((h, w, 3), np.float32)
        c[:] = col
        c = c * (0.93 + 0.12 * tone[..., None]) * (0.985 + 0.03 * brushn[..., None])
        c = lerp(c, c * 0.55 + 0.45 * np.array([0.86, 0.85, 0.82]), chalk)
        c = lerp(c, np.array([0.72, 0.70, 0.64]), paper * 0.35)
        c = lerp(c, fungus, streak * 0.7)
        c = lerp(c, mud, dirt * 0.85)
        c = lerp(c, mud_dark, wet * 0.6)
        c = lerp(c, np.array([0.70, 0.68, 0.64]), ring * 0.8)
        chipcol = lerp(scratch_coat, balb, inner)
        chipcol = lerp(chipcol, mud, dirt * 0.5)
        c = lerp(c, chipcol, chip)
        c = c * (1.0 - 0.45 * crack)[..., None]
        c = c * (0.55 + 0.45 * ao)[..., None]
        out[name] = c
    return {"bc": out, "n": nrm, "orm": orm, "size_m": (W, H), "px": (w, h)}


# ------------------------------------------------------------------ exposed brick
def brick_set(seed=202):
    rng = np.random.default_rng(seed)
    W, H = BRICK_W, BRICK_H
    w, h = 2048, 1024
    ppx, ppy = w / W, h / H
    X, Z = grid(h, w, W, H)
    alb, hgt, mortar = brick_field(h, w, W, H, rng, ppx)
    # efflorescence (white salt bloom) low on the wall, moss/dark damp at the foot, dirt splash, mortar smears
    eff = smoothstep(0.65, 0.9, fbm(h, w, H * 5, W * 5, rng, 5)) * (1.0 - smoothstep(0.2, 0.9, Z))
    damp = (1.0 - smoothstep(0.05, 0.45 + 0.2 * fbm(h, w, H * 4, W * 4, rng, 3), Z)) * 0.7
    smear = smoothstep(0.80, 0.86, fbm(h, w, H * 9, W * 9, rng, 4)) * 0.45
    zstart = 1.2 + 1.3 * fbm1d(w, W * 2, rng, 3)[None, :]
    t = np.clip((zstart - Z) / 0.7, 0, None)
    streak = np.where(Z < zstart, np.exp(-t * 2), 0) * smoothstep(0.4, 0.9, fbm(h, w, H * 1.5, W * 60, rng, 3)) * 0.55
    dirt = (1.0 - smoothstep(0.08, 0.28, Z + 0.06 * fbm(h, w, H * 10, W * 10, rng, 3))) * 0.75
    grime = fbm(h, w, H * 2, W * 2, rng, 5)
    c = alb * (0.80 + 0.22 * grime[..., None])
    c = lerp(c, np.array([0.33, 0.30, 0.27]), 0.18)
    c = lerp(c, np.array([0.52, 0.50, 0.46]), smear)
    c = lerp(c, np.array([0.74, 0.72, 0.67]), eff * 0.4)
    c = lerp(c, np.array([0.17, 0.16, 0.13]), streak)
    c = lerp(c, np.array([0.22, 0.20, 0.15]), damp * 0.6)
    c = lerp(c, np.array([0.43, 0.31, 0.23]), dirt)
    hgt = hgt + 0.0015 * smear
    ao = ao_from_height(hgt, ppx, 0.006, 0.01)
    c = c * (0.5 + 0.5 * ao)[..., None]
    rough = np.clip(0.88 + 0.06 * mortar - 0.08 * damp, 0, 1)
    return {"bc": {"brick": c}, "n": normal_from_height(hgt, ppx, ppy, 1.0), "orm": np.stack([ao, rough, np.zeros_like(ao)], -1),
            "size_m": (W, H), "px": (w, h)}


# ------------------------------------------------------------------ concrete block
def block_set(seed=303):
    rng = np.random.default_rng(seed)
    W, H = BLOCK_W, BLOCK_H
    w, h = 2048, 1024
    ppx, ppy = w / W, h / H
    X, Z = grid(h, w, W, H)
    m = masonry(h, w, W, H, rng, 0.20, (0.40,), 0.012, "running")
    e, rnd = m["e"], m["rnd"]
    base = np.array([0.53, 0.52, 0.49], np.float32) * (0.86 + 0.2 * rnd[..., 0:1])
    base = base + np.array([0.02, 0.01, -0.01]) * (rnd[..., 1:2] - 0.5) * 2
    agg = fbm(h, w, H * 220, W * 220, rng, 2)
    mott = fbm(h, w, H * 14, W * 14, rng, 4)
    base = base * (0.9 + 0.18 * mott[..., None])
    base = base * np.where(agg[..., None] > 0.80, 0.72, np.where(agg[..., None] < 0.12, 1.12, 1.0))
    # chipped arrises: random noise eats into the block edge
    cn = fbm(h, w, H * 40, W * 40, rng, 3)
    chipped = (e >= 0) & (e < 0.012 * cn * cn * 2.2) & (cn > 0.55)
    mn = fbm(h, w, H * 50, W * 50, rng, 3)
    mortar = (e < 0)
    ooze = (e >= 0) & (e < 0.006 * mn) & (mn > 0.55)
    mcol = np.array([0.60, 0.58, 0.54], np.float32) * (0.85 + 0.2 * mn[..., None])
    c = np.where((mortar | ooze)[..., None], mcol, base)
    c = np.where(chipped[..., None], base * 0.82, c)
    # rust-brown water stains from the top, grime, splash band, damp foot
    zstart = 1.5 + 1.0 * fbm1d(w, W * 1.5, rng, 3)[None, :]
    t = np.clip((zstart - Z) / 0.9, 0, None)
    streak = np.where(Z < zstart, np.exp(-t * 1.6), 0) * smoothstep(0.35, 0.9, fbm(h, w, H * 1.5, W * 55, rng, 3)) * 0.6
    patches = smoothstep(0.6, 0.85, fbm(h, w, H * 3, W * 3, rng, 5)) * 0.35
    dirt = (1.0 - smoothstep(0.10, 0.32, Z + 0.08 * fbm(h, w, H * 10, W * 10, rng, 3))) * 0.8
    c = lerp(c, np.array([0.20, 0.19, 0.17]), streak)
    c = lerp(c, c * 0.78, patches)
    c = lerp(c, np.array([0.44, 0.33, 0.25]), dirt)
    hgt = np.where(mortar, -0.006 + 0.002 * mn, 0.0006 * (mott - 0.5) - 0.0012 * (agg > 0.8))
    hgt = np.where(ooze, 0.003, hgt)
    hgt = np.where(chipped, -0.004, hgt)
    edge = smoothstep(0.0, 0.004, e)
    hgt = np.where(mortar | ooze | chipped, hgt, hgt * edge + 0.003 * edge)
    ao = ao_from_height(hgt, ppx, 0.007, 0.012)
    c = c * (0.5 + 0.5 * ao)[..., None]
    rough = np.clip(0.9 + 0.05 * agg, 0, 1)
    return {"bc": {"block": c}, "n": normal_from_height(hgt, ppx, ppy, 1.0), "orm": np.stack([ao, rough, np.zeros_like(ao)], -1),
            "size_m": (W, H), "px": (w, h)}


# ------------------------------------------------------------------ painted mild steel
def metal_set(seed=404):
    rng = np.random.default_rng(seed)
    W, H = METAL_W, METAL_H
    w, h = 512, 1024
    ppx, ppy = w / W, h / H
    X, Z = grid(h, w, W, H)
    peel = fbm(h, w, H * 120, W * 120, rng, 2)                       # orange peel
    brush = fbm(h, w, H * 6, W * 90, rng, 3)                         # vertical brush marks (hand-painted with a brush)
    tone = fbm(h, w, H * 2, W * 2, rng, 4)
    chipn = fbm(h, w, H * 22, W * 22, rng, 5)
    thr = 0.95 - 0.20 * np.exp(-Z / 0.22)
    chip = smoothstep(thr, thr + 0.01, chipn)
    halo = np.clip(blur(chip, 6, 2) * 2.5, 0, 1) * (1 - chip)
    bottom = 1.0 - smoothstep(0.015, 0.08, Z + 0.05 * (fbm(h, w, H * 15, W * 15, rng, 3) - 0.5))
    chip = np.maximum(chip, bottom * 0.95)
    # rust runs: smear chips downward
    src = blur(chip, 1, 1)
    runs = np.zeros_like(src)
    acc = np.zeros(w, np.float32)
    for r in range(h - 1, -1, -1):
        acc = np.maximum(src[r], acc * 0.992)
        runs[r] = acc
    runs = np.clip(runs - chip, 0, 1) * smoothstep(0.45, 0.85, fbm(h, w, H * 3, W * 70, rng, 3)) * 0.8
    # scratches through to primer / bright steel
    scr = np.zeros((h, w), np.float32)
    for _ in range(8):
        x, z = rng.uniform(0, W), rng.uniform(0.2, 1.7)
        a = rng.uniform(-0.6, 0.6) + (math.pi if rng.random() < 0.5 else 0)
        L = rng.uniform(0.04, 0.18)
        draw_polyline(scr, [(x, z), (x + math.cos(a) * L, z + math.sin(a) * L)], ppx, ppy, 0.7)
    dust = 0.12 + 0.30 * (1.0 - smoothstep(0.0, 0.6, Z)) + 0.15 * fbm(h, w, H * 3, W * 3, rng, 4)
    rustn = fbm(h, w, H * 60, W * 60, rng, 3)
    rust = lerp(np.broadcast_to(np.array([0.34, 0.19, 0.11], np.float32), (h, w, 3)), np.array([0.52, 0.29, 0.14]), rustn)
    rust = lerp(rust, np.array([0.20, 0.12, 0.08]), smoothstep(0.6, 0.9, peel) * 0.6)
    hgt = 0.00006 * (peel - 0.5) - 0.00025 * chip + 0.0002 * chip * rustn - 0.00008 * scr
    nrm = normal_from_height(hgt, ppx, ppy, 3.0)
    ao = np.clip(1.0 - 0.3 * blur(chip, 2, 1) * (1 - chip), 0.5, 1)
    rough = np.clip(0.48 + 0.25 * dust + 0.05 * brush, 0, 1)
    rough = lerp(rough[..., None], np.array([0.88]), chip)[..., 0]
    rough = np.where(scr > 0.4, 0.4, rough)
    metal = np.where(scr > 0.4, 0.3, 0.0) * (1 - chip)
    orm = np.stack([ao, rough, metal], -1)
    out = {}
    for name, col in METAL_COLOURS.items():
        c = np.empty((h, w, 3), np.float32)
        c[:] = col
        c = c * (0.92 + 0.12 * tone[..., None]) * (0.96 + 0.08 * brush[..., None])
        c = lerp(c, np.array([0.30, 0.17, 0.10]), halo * 0.35 + runs * 0.6)
        c = lerp(c, np.array([0.58, 0.55, 0.50]), np.clip(dust, 0, 0.6))
        c = lerp(c, rust, chip)
        c = lerp(c, np.array([0.36, 0.33, 0.30]), (scr > 0.4) * (1 - chip) * 0.6)
        out[name] = c * (0.75 + 0.25 * ao)[..., None]
    return {"bc": out, "n": nrm, "orm": orm, "size_m": (W, H), "px": (w, h)}


# ------------------------------------------------------------------ kolam decal
def kolam_set(seed=505, n=5):
    """Sikku-style kolam: lines at 45 degrees weave between an n x n dot grid and bounce off the border,
    smoothed into loops (Chaikin). Drawn in rice-flour white on a damp swept patch. RGBA, alpha = coverage."""
    rng = np.random.default_rng(seed)
    S = KOLAM_S
    res = 1024
    pp = res / S
    X, Y = grid(res, res, S, S)
    X = X - S / 2
    Y = Y - S / 2
    # trace billiard paths in a box [-1, n] with dots at 0..n-1
    lo, hi = -1.0, float(n)
    starts = [(lo, j + 0.5, 1, 1) for j in range(-1, n)] + [(lo, j + 0.5, 1, -1) for j in range(-1, n)]
    seen = set()
    loops = []
    for sx, sy, dx, dy in starts:
        key = (round(sx * 2), round(sy * 2), dx, dy)
        if key in seen:
            continue
        x, y = sx, sy
        pts = [(x, y)]
        for _ in range(4000):
            # step to the next boundary
            tx = ((hi - x) if dx > 0 else (x - lo))
            ty = ((hi - y) if dy > 0 else (y - lo))
            t = min(tx, ty)
            x, y = x + dx * t, y + dy * t
            if abs(t - tx) < 1e-9:
                dx = -dx
            if abs(t - ty) < 1e-9:
                dy = -dy
            pts.append((x, y))
            seen.add((round(x * 2), round(y * 2), dx, dy))
            seen.add((round(x * 2), round(y * 2), -dx, -dy))
            if abs(x - sx) < 1e-6 and abs(y - sy) < 1e-6:
                break
        loops.append(pts)
    # map grid units to metres, rotate 45 degrees for the diamond look, smooth corners
    sp = 0.23
    c = (n - 1) / 2.0

    def chaikin(p, it=4):
        p = np.array(p, float)
        dense = []
        for a, b in zip(p[:-1], p[1:]):
            k = max(1, int(np.ceil(np.hypot(*(b - a)) / 0.5)))
            for t in range(k):
                dense.append(a + (b - a) * t / k)
        p = np.array(dense)
        for _ in range(it):
            q = 0.75 * p + 0.25 * np.roll(p, -1, 0)
            r = 0.25 * p + 0.75 * np.roll(p, -1, 0)
            p = np.empty((len(q) * 2, 2))
            p[0::2], p[1::2] = q, r
        return np.vstack([p, p[:1]])
    ca, sa = 1.0, 0.0
    line = np.zeros((res, res), np.float32)
    for lp in loops:
        p = chaikin(lp)
        p = (p - c) * sp
        p = p * 0.92
        jit = rng.normal(0, 0.002, p.shape)
        p = p + jit
        pts = [(float(a) + S / 2, float(b) + S / 2) for a, b in p]
        draw_polyline(line, pts, pp, pp, width_px=0.011 * pp / 2)
    dots = np.zeros_like(line)
    for i in range(n):
        for j in range(n):
            gx, gy = (i - c) * sp, (j - c) * sp
            rx, ry = (gx * ca - gy * sa) * 0.92, (gx * sa + gy * ca) * 0.92
            d = np.sqrt((X - rx) ** 2 + (Y - ry) ** 2)
            dots = np.maximum(dots, 1.0 - smoothstep(0.008, 0.013, d))
    lines = np.clip(np.maximum(line * 1.4, dots), 0, 1)
    grain = fbm(res, res, S * 120, S * 120, rng, 2)
    breakup = smoothstep(0.15, 0.4, fbm(res, res, S * 25, S * 25, rng, 3))
    flour = lines * (0.55 + 0.45 * grain) * (0.55 + 0.45 * breakup)
    halo = blur(lines, 3, 2) * 0.25 * grain                 # loose powder around the strokes
    rr = np.sqrt(X ** 2 + Y ** 2) + 0.08 * (fbm(res, res, S * 4, S * 4, rng, 4) - 0.5)
    damp = (1.0 - smoothstep(0.72, 0.86, rr)) * (0.30 + 0.12 * fbm(res, res, S * 8, S * 8, rng, 3))
    a = np.clip(np.maximum(flour, halo) + damp * (1 - np.clip(flour + halo, 0, 1)), 0, 1)
    wf = np.clip(flour + halo, 0, 1)
    col = lerp(np.broadcast_to(np.array([0.20, 0.15, 0.12], np.float32), (res, res, 3)), np.array([0.86, 0.85, 0.80]),
               wf / np.maximum(a, 1e-4))
    return {"bc": {"kolam": np.concatenate([col, a[..., None]], -1)}, "size_m": (S, S), "px": (res, res)}


# ------------------------------------------------------------------ palette
PALETTE = [
    # name, sRGB, roughness, metallic
    ("glass_green", (0.10, 0.20, 0.12), 0.12, 0.0),
    ("glass_brown", (0.20, 0.10, 0.05), 0.12, 0.0),
    ("glass_clear", (0.36, 0.40, 0.38), 0.08, 0.0),
    ("galvanised", (0.42, 0.42, 0.42), 0.55, 1.0),
    ("galv_rusty", (0.33, 0.24, 0.18), 0.8, 0.3),
    ("brass", (0.55, 0.42, 0.20), 0.38, 1.0),
    ("granite_black", (0.04, 0.04, 0.045), 0.18, 0.0),
    ("enamel_blue", (0.06, 0.16, 0.36), 0.3, 0.0),
    ("enamel_white", (0.82, 0.82, 0.80), 0.3, 0.0),
    ("rubber", (0.05, 0.05, 0.05), 0.85, 0.0),
    ("concrete", (0.50, 0.49, 0.46), 0.92, 0.0),
    ("mortar_ridge", (0.47, 0.45, 0.41), 0.95, 0.0),
    ("box_grey", (0.42, 0.43, 0.42), 0.6, 0.0),
    ("dark_window", (0.05, 0.06, 0.06), 0.1, 0.0),
    ("rust", (0.32, 0.18, 0.10), 0.9, 0.0),
    ("steel_dark", (0.12, 0.12, 0.12), 0.5, 0.6),
]
PAL_N = 8


def palette_uv(name):
    i = [p[0] for p in PALETTE].index(name)
    cx, cy = i % PAL_N, i // PAL_N
    return ((cx + 0.5) / PAL_N, (cy + 0.5) / PAL_N)


def palette_set():
    cell = 8
    res = PAL_N * cell
    bc = np.zeros((res, res, 3), np.float32) + 0.5
    orm = np.zeros((res, res, 3), np.float32)
    orm[..., 0] = 1.0
    orm[..., 1] = 0.8
    for i, (_n, col, r, m) in enumerate(PALETTE):
        cx, cy = i % PAL_N, i // PAL_N
        bc[cy * cell:(cy + 1) * cell, cx * cell:(cx + 1) * cell] = col
        orm[cy * cell:(cy + 1) * cell, cx * cell:(cx + 1) * cell] = (1.0, r, m)
    return {"bc": {"palette": bc}, "orm": orm, "size_m": (1, 1), "px": (res, res)}


FAMILIES = {"plaster": plaster_set, "brick": brick_set, "block": block_set, "metal": metal_set, "kolam": kolam_set, "palette": palette_set}


def build_all(out_dir, log=print):
    """Generate and write every texture. Returns {family: {"bc": {variant: filename}, "n": filename, "orm": filename, size_m}}."""
    import os
    os.makedirs(out_dir, exist_ok=True)
    info = {}
    for fam, fn in FAMILIES.items():
        d = fn()
        rec = {"size_m": list(d["size_m"]), "px": list(d["px"]), "bc": {}}
        for var, arr in d["bc"].items():
            name = "T_CW_%s_%s_BC.png" % (fam.capitalize(), var.capitalize()) if var != fam else "T_CW_%s_BC.png" % fam.capitalize()
            write_png(os.path.join(out_dir, name), arr)
            rec["bc"][var] = name
        if "n" in d:
            rec["n"] = "T_CW_%s_N.png" % fam.capitalize()
            write_png(os.path.join(out_dir, rec["n"]), d["n"])
        if "orm" in d:
            rec["orm"] = "T_CW_%s_ORM.png" % fam.capitalize()
            write_png(os.path.join(out_dir, rec["orm"]), d["orm"])
        info[fam] = rec
        log("TEX %s %s" % (fam, ", ".join(rec["bc"].values())))
    return info
