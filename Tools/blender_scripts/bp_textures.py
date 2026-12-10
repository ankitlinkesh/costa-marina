"""Procedural textures for Project A's Chennai building-parts kit (numpy, seeded; glyph masks via Blender's bundled fonts).

Nothing is downloaded. PNG writing, blur, normal and AO helpers come from cw_textures (the compound-wall kit), unchanged.
Array convention as in cw_textures: row 0 = bottom (V = 0). Unlike the compound walls, the tiling families here are
periodic in BOTH directions (parts sit at any height on a facade, so V cannot encode height above ground).

Families (metres per tile, pixels):
  plaster  2.56 x 2.56 m, 1024 x 1024  - facade paint in 9 colours + raw cement, shared normal and ORM
  metal    1.00 x 1.00 m,  512 x 512   - painted mild steel (black, green, maroon, slate blue, aluminium paint)
  shutter  1.00 x 1.00 m,  512 x 512   - rolling-shutter laths (galvanised, slate blue, green, grey paint)
  signs    atlas 2048 x 2048            - 8 shop boards (4 flex banners, 4 painted tin boards), invented text
  props    atlas 2048 x 2048            - shop interior, doors, glass, AC unit, meter, tank, clothes, dish ...
  palette  8 x 8 flat cells, 64 x 64    - small parts
ORM: R = ambient occlusion, G = roughness, B = metallic. Normals OpenGL (+Y), like Poly Haven and the compound walls.
"""
import math
import os

import numpy as np

from cw_textures import ao_from_height, draw_polyline, lerp, normal_from_height, smoothstep, write_png

PLASTER_S = 2.56
METAL_S = 1.0
SHUTTER_S = 1.0
ATLAS = 2048

PLASTER_COLOURS = {
    "cream": (0.78, 0.72, 0.58),
    "paleyellow": (0.82, 0.73, 0.49),
    "lightgreen": (0.60, 0.68, 0.55),
    "skyblue": (0.58, 0.68, 0.74),
    "terracotta": (0.74, 0.54, 0.46),
    "peach": (0.82, 0.64, 0.55),
    "lilac": (0.66, 0.62, 0.68),
    "limewash": (0.80, 0.79, 0.74),
    "white": (0.84, 0.83, 0.79),
    "cement": (0.55, 0.54, 0.51),
}
METAL_COLOURS = {
    "black": (0.07, 0.07, 0.07),
    "green": (0.15, 0.28, 0.19),
    "maroon": (0.29, 0.10, 0.08),
    "slate": (0.20, 0.27, 0.33),
    "aluminium": (0.56, 0.57, 0.57),
}
SHUTTER_COLOURS = {
    "galvanised": None,
    "slate": (0.30, 0.38, 0.45),
    "green": (0.26, 0.38, 0.30),
    "grey": (0.50, 0.50, 0.48),
}


# ------------------------------------------------------------------ periodic noise (wraps in x and y)
def _smooth(t):
    return t * t * (3.0 - 2.0 * t)


def vnoise_p(h, w, cy, cx, rng):
    cx, cy = max(1, int(round(cx))), max(1, int(round(cy)))
    lat = rng.random((cy, cx)).astype(np.float32)
    xs = (np.arange(w) + 0.5) / w * cx
    ys = (np.arange(h) + 0.5) / h * cy
    ix, iy = np.floor(xs).astype(np.int64), np.floor(ys).astype(np.int64)
    fx = _smooth(xs - ix).astype(np.float32)
    fy = _smooth(ys - iy).astype(np.float32)[:, None]
    x0, x1, y0, y1 = ix % cx, (ix + 1) % cx, iy % cy, (iy + 1) % cy
    a, b = lat[np.ix_(y0, x0)], lat[np.ix_(y0, x1)]
    c, d = lat[np.ix_(y1, x0)], lat[np.ix_(y1, x1)]
    top = a + (b - a) * fx
    bot = c + (d - c) * fx
    return top + (bot - top) * fy


def fbm_p(h, w, cy, cx, rng, octaves=4, gain=0.5):
    tot = np.zeros((h, w), np.float32)
    amp, norm = 1.0, 0.0
    for o in range(octaves):
        tot += amp * vnoise_p(h, w, max(1, round(cy * 2 ** o)), max(1, round(cx * 2 ** o)), rng)
        norm += amp
        amp *= gain
    t = tot / norm
    lo, hi = np.percentile(t, 1), np.percentile(t, 99)
    return np.clip((t - lo) / (hi - lo + 1e-6), 0.0, 1.0)


def blur_p(a, r, passes=3):
    """Box blur repeated, wrapping in both axes."""
    r = int(max(1, r))
    out = a.astype(np.float32)
    for _ in range(passes):
        for ax in (0, 1):
            acc = out.copy()
            for k in range(1, r + 1):
                acc += np.roll(out, k, ax) + np.roll(out, -k, ax)
            out = acc / (2 * r + 1)
    return out


def normal_p(hgt, ppm, strength=1.0):
    dx = (np.roll(hgt, -1, 1) - np.roll(hgt, 1, 1)) * 0.5 * ppm
    dy = (np.roll(hgt, -1, 0) - np.roll(hgt, 1, 0)) * 0.5 * ppm
    nx, ny = -dx * strength, -dy * strength
    ln = np.sqrt(nx * nx + ny * ny + 1.0)
    return np.stack([nx / ln, ny / ln, 1.0 / ln], -1) * 0.5 + 0.5


def ao_p(hgt, ppm, depth, radius_m):
    b = blur_p(hgt, max(1, radius_m * ppm), 2)
    return np.clip(1.0 - np.maximum(b - hgt, 0.0) / depth, 0.35, 1.0)


def grid_m(n_h, n_w, H, W):
    xs = ((np.arange(n_w) + 0.5) / n_w * W).astype(np.float32)[None, :]
    zs = ((np.arange(n_h) + 0.5) / n_h * H).astype(np.float32)[:, None]
    return np.broadcast_to(xs, (n_h, n_w)), np.broadcast_to(zs, (n_h, n_w))


def walk(rng, x, z, steps, step, ang, turn=0.35):
    pts = [(x, z)]
    for _ in range(steps):
        ang += rng.normal(0, turn)
        x += math.cos(ang) * step
        z += math.sin(ang) * step
        pts.append((x, z))
    return pts


# ------------------------------------------------------------------ plaster (facade paint)
def plaster_set(seed=611):
    rng = np.random.default_rng(seed)
    S, n = PLASTER_S, 1024
    pp = n / S
    X, Z = grid_m(n, n, S, S)
    sand = fbm_p(n, n, 220, 220, rng, 3)
    trowel = fbm_p(n, n, 5, 5, rng, 4)
    tone = fbm_p(n, n, 3, 3, rng, 5)
    chalk = smoothstep(0.55, 0.85, fbm_p(n, n, 2, 2, rng, 5)) * 0.30
    roller = fbm_p(n, n, 40, 3, rng, 3)                    # faint horizontal roller bands
    # fungal / rain streaks: vertical, broken, periodic
    col = fbm_p(n, n, 2, 70, rng, 3)
    runs = fbm_p(n, n, 3, 9, rng, 4)
    streak = smoothstep(0.55, 0.9, col) * smoothstep(0.45, 0.85, runs) * (0.5 + 0.5 * fbm_p(n, n, 12, 60, rng, 2))
    mould = smoothstep(0.80, 0.97, fbm_p(n, n, 4, 4, rng, 5)) * (0.6 + 0.4 * sand)
    # repainted patches: soft-edged rectangles a touch off the main tone (somebody touched up the wall)
    patch = np.zeros((n, n), np.float32)
    pn = fbm_p(n, n, 18, 18, rng, 3)
    for _ in range(4):
        x0, z0 = rng.uniform(0, S), rng.uniform(0, S)
        pw, ph = rng.uniform(0.3, 0.9), rng.uniform(0.25, 0.7)
        dx = np.abs(((X - x0 + S / 2) % S) - S / 2) - pw / 2
        dz = np.abs(((Z - z0 + S / 2) % S) - S / 2) - ph / 2
        d = np.maximum(dx, dz) + 0.05 * (pn - 0.5)
        patch = np.maximum(patch, (1.0 - smoothstep(-0.02, 0.01, d)) * rng.uniform(0.5, 1.0))
    # hairline cracks (wrapping random walks) and small chips to the grey scratch coat
    crack = np.zeros((n, n), np.float32)
    for _ in range(6):
        pts = walk(rng, rng.uniform(0, S), rng.uniform(0.3, S - 0.6), int(rng.integers(6, 14)), 0.04, rng.uniform(0.5, 2.6))
        pts = [(x % S, min(max(z, 0.02), S - 0.02)) for x, z in pts]
        segs = [pts[0]]
        for p in pts[1:]:
            if abs(p[0] - segs[-1][0]) > S / 2:      # wrapped: draw separately
                draw_polyline(crack, segs, pp, pp, 0.7, 0.6)
                segs = [p]
            else:
                segs.append(p)
        draw_polyline(crack, segs, pp, pp, 0.7, 0.6)
    chipn = fbm_p(n, n, 10, 10, rng, 5)
    chip = smoothstep(0.972, 0.98, chipn)
    ring = smoothstep(0.955, 0.962, chipn) * (1.0 - chip)
    hgt = 0.0005 * (sand - 0.5) + 0.002 * (trowel - 0.5) - 0.0012 * crack - 0.004 * chip - 0.001 * ring + 0.0003 * patch
    nrm = normal_p(hgt, pp, 1.0)
    ao = ao_p(hgt, pp, 0.006, 0.012) * (1.0 - 0.4 * blur_p(crack, 2, 2))
    rough = np.clip(0.86 + 0.06 * sand - 0.05 * chalk + 0.04 * streak, 0, 1)
    orm = np.stack([ao, rough, np.zeros_like(ao)], -1)
    fungus = np.array([0.17, 0.17, 0.15], np.float32)
    mould_c = np.array([0.22, 0.24, 0.20], np.float32)
    scratch = np.array([0.60, 0.58, 0.54], np.float32)
    out = {}
    for name, c0 in PLASTER_COLOURS.items():
        c = np.empty((n, n, 3), np.float32)
        c[:] = c0
        c = c * (0.92 + 0.13 * tone[..., None]) * (0.985 + 0.03 * roller[..., None]) * (0.97 + 0.05 * sand[..., None])
        if name == "cement":
            c = c * (0.85 + 0.25 * trowel[..., None])
        c = lerp(c, c * 0.55 + 0.45 * np.array([0.86, 0.85, 0.82]), chalk)
        c = lerp(c, c * np.array([1.05, 1.03, 1.0]) * 1.05, patch * 0.5)
        c = lerp(c, fungus, streak * 0.32)
        c = lerp(c, mould_c, mould * 0.3)
        c = lerp(c, np.array([0.70, 0.68, 0.64]), ring * 0.7)
        c = lerp(c, scratch, chip)
        c = c * (1.0 - 0.4 * crack)[..., None]
        out[name] = c * (0.6 + 0.4 * ao)[..., None]
    return {"bc": out, "n": nrm, "orm": orm, "size_m": [S, S], "px": [n, n]}


# ------------------------------------------------------------------ painted mild steel
def metal_set(seed=622):
    rng = np.random.default_rng(seed)
    n = 512
    pp = n / METAL_S
    peel = fbm_p(n, n, 120, 120, rng, 2)
    brush = fbm_p(n, n, 6, 80, rng, 3)
    tone = fbm_p(n, n, 2, 2, rng, 4)
    chipn = fbm_p(n, n, 16, 16, rng, 5)
    chip = smoothstep(0.925, 0.94, chipn)
    halo = np.clip(blur_p(chip, 5, 2) * 2.5, 0, 1) * (1 - chip)
    runs = np.zeros_like(chip)
    acc = np.zeros(n, np.float32)
    src = blur_p(chip, 1, 1)
    for _ in range(2):                      # two passes so runs wrap through the top edge
        for r in range(n - 1, -1, -1):
            acc = np.maximum(src[r], acc * 0.99)
            runs[r] = np.maximum(runs[r], acc)
    runs = np.clip(runs - chip, 0, 1) * smoothstep(0.45, 0.85, fbm_p(n, n, 3, 50, rng, 3)) * 0.7
    dust = 0.15 + 0.25 * fbm_p(n, n, 3, 3, rng, 4)
    rustn = fbm_p(n, n, 50, 50, rng, 3)
    rust = lerp(np.broadcast_to(np.array([0.33, 0.18, 0.10], np.float32), (n, n, 3)), np.array([0.50, 0.28, 0.13]), rustn)
    hgt = 0.00006 * (peel - 0.5) - 0.00025 * chip + 0.0002 * chip * rustn
    nrm = normal_p(hgt, pp, 3.0)
    ao = np.clip(1.0 - 0.3 * blur_p(chip, 2, 1) * (1 - chip), 0.5, 1)
    rough = np.clip(0.5 + 0.25 * dust + 0.05 * brush, 0, 1)
    rough = rough * (1 - chip) + 0.88 * chip
    orm = np.stack([ao, rough, np.zeros_like(ao)], -1)
    out = {}
    for name, c0 in METAL_COLOURS.items():
        c = np.empty((n, n, 3), np.float32)
        c[:] = c0
        c = c * (0.9 + 0.14 * tone[..., None]) * (0.96 + 0.08 * brush[..., None])
        c = lerp(c, np.array([0.30, 0.17, 0.10]), halo * 0.35 + runs * 0.55)
        c = lerp(c, np.array([0.55, 0.52, 0.47]), np.clip(dust, 0, 0.6) * 0.8)
        c = lerp(c, rust, chip)
        out[name] = c * (0.75 + 0.25 * ao)[..., None]
    return {"bc": out, "n": nrm, "orm": orm, "size_m": [METAL_S, METAL_S], "px": [n, n]}


# ------------------------------------------------------------------ rolling shutter laths
LATH = 1.0 / 13.0      # 77 mm lath pitch


def shutter_set(seed=633):
    rng = np.random.default_rng(seed)
    n = 512
    pp = n / SHUTTER_S
    X, Z = grid_m(n, n, SHUTTER_S, SHUTTER_S)
    ph = (Z / LATH) % 1.0
    # lath profile: shallow convex face, a curled interlock (dark groove) at the bottom of each lath
    face = np.sin(np.pi * np.clip((ph - 0.12) / 0.80, 0, 1)) * 0.0045
    curl = np.exp(-((ph - 0.06) / 0.035) ** 2) * 0.004
    groove = np.exp(-((ph - 0.0) / 0.018) ** 2) + np.exp(-((ph - 1.0) / 0.018) ** 2)
    dents = fbm_p(n, n, 4, 6, rng, 4)
    hgt = face + curl - 0.004 * groove + 0.0015 * (dents - 0.5)
    nrm = normal_p(hgt, pp, 1.0)
    # dust on the upward-facing curl of each lath, rubbing scratches along the laths, rust runs from the interlocks
    up = np.clip(-(np.roll(hgt, -1, 0) - np.roll(hgt, 1, 0)) * pp * 60, 0, 1)
    dust = up * (0.4 + 0.6 * fbm_p(n, n, 6, 12, rng, 3))
    scr = smoothstep(0.7, 0.85, fbm_p(n, n, 60, 6, rng, 3)) * 0.2
    rustspots = smoothstep(0.92, 0.96, fbm_p(n, n, 20, 20, rng, 5))
    src = np.maximum(rustspots, groove * smoothstep(0.6, 0.85, fbm_p(n, n, 13, 30, rng, 3)))
    runs = np.zeros_like(src)
    acc = np.zeros(n, np.float32)
    for _ in range(2):
        for r in range(n - 1, -1, -1):
            acc = np.maximum(src[r], acc * 0.985)
            runs[r] = np.maximum(runs[r], acc)
    runs = runs * smoothstep(0.5, 0.85, fbm_p(n, n, 2, 45, rng, 3)) * 0.4
    tone = fbm_p(n, n, 2, 3, rng, 4)
    spangle = fbm_p(n, n, 80, 80, rng, 2)
    whiterust = smoothstep(0.65, 0.9, fbm_p(n, n, 5, 5, rng, 5))
    fade = smoothstep(0.4, 0.9, fbm_p(n, n, 2, 2, rng, 5))
    ao = ao_p(hgt, pp, 0.005, 0.01) * (1.0 - 0.5 * groove)
    rough = np.clip(0.55 + 0.25 * dust + 0.1 * tone, 0, 1)
    rust = np.array([0.36, 0.20, 0.11], np.float32)
    out = {}
    for name, c0 in SHUTTER_COLOURS.items():
        c = np.empty((n, n, 3), np.float32)
        if c0 is None:     # galvanised: zinc spangle, white rust, darker oxidised patches
            c[:] = (0.50, 0.51, 0.50)
            c = c * (0.85 + 0.2 * spangle[..., None]) * (0.85 + 0.25 * tone[..., None])
            c = lerp(c, np.array([0.70, 0.70, 0.67]), whiterust * 0.45)
        else:
            c[:] = c0
            c = c * (0.9 + 0.15 * tone[..., None])
            c = lerp(c, c * 0.6 + 0.4 * np.array([0.78, 0.78, 0.76]), fade * 0.5)     # chalky sun fade
        c = lerp(c, np.array([0.58, 0.55, 0.50]), dust * 0.6)
        c = lerp(c, c * 1.15 + 0.05, scr)
        c = lerp(c, rust, np.clip(runs + rustspots * 0.8, 0, 1) * 0.8)
        lit = 0.78 + 0.22 * np.clip(face / 0.0045, 0, 1) + 0.15 * np.clip(curl / 0.004, 0, 1)   # baked lath relief
        out[name] = c * lit[..., None] * (0.55 + 0.45 * ao)[..., None]
    met = np.zeros_like(ao)
    orm = np.stack([ao, rough, met], -1)
    return {"bc": out, "n": nrm, "orm": orm, "size_m": [SHUTTER_S, SHUTTER_S], "px": [n, n]}


# ------------------------------------------------------------------ glyph masks (Blender fonts -> numpy)
FONT_DIR = [""]


def _font(name):
    import bpy
    path = (FONT_DIR[0] + "/" + name).replace("\\", "/")
    for f in bpy.data.fonts:
        if f.filepath.replace("\\", "/") == path:
            return f
    return bpy.data.fonts.load(path)


def glyph_mask(body, font, w, h, squeeze_max=0.62, ss=2):
    """Rasterise `body` into a (h, w) mask that fills the box (aspect kept, condensed down to squeeze_max to fit)."""
    import bpy
    cu = bpy.data.curves.new("bp_glyph", "FONT")
    cu.font = _font(font)
    cu.body = body
    cu.size = 1.0
    cu.resolution_u = 4
    ob = bpy.data.objects.new("bp_glyph", cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    me.calc_loop_triangles()
    co = np.array([v.co[:2] for v in me.vertices], np.float64)
    tris = np.array([t.vertices[:] for t in me.loop_triangles], np.int64)
    ob.evaluated_get(dg).to_mesh_clear()
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    W, H = w * ss, h * ss
    if len(tris) == 0:
        return np.zeros((h, w), np.float32)
    mn, mx = co.min(0), co.max(0)
    tw, th = mx - mn
    sy = H / th
    sx = sy
    if tw * sx > W:
        sx = W / tw
        if sx < sy * squeeze_max:
            sy = sx / squeeze_max
    p = (co - mn) * np.array([sx, sy])
    p[:, 0] += (W - tw * sx) / 2
    p[:, 1] += (H - th * sy) / 2
    m = np.zeros((H, W), np.float32)
    for a, b, c in tris:
        P = p[[a, b, c]]
        x0, y0 = np.floor(P.min(0)).astype(int)
        x1, y1 = np.ceil(P.max(0)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W - 1), min(y1, H - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = P
        d = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(d) < 1e-9:
            continue
        e0 = ((bx - ax) * (ys - ay) - (by - ay) * (xs - ax)) / d
        e1 = ((cx - bx) * (ys - by) - (cy - by) * (xs - bx)) / d
        e2 = ((ax - cx) * (ys - cy) - (ay - cy) * (xs - cx)) / d
        inside = (e0 >= 0) & (e1 >= 0) & (e2 >= 0)
        sub = m[y0:y1 + 1, x0:x1 + 1]
        np.maximum(sub, inside.astype(np.float32), out=sub)
    return m.reshape(h, ss, w, ss).mean((1, 3))


def dilate(m, r):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                out = np.maximum(out, np.roll(np.roll(m, dy, 0), dx, 1))
    return out


TAMIL_C = "கஙசஞடணதநபமயரலவழளறன"
TAMIL_V = ["", "", "", "ா", "ா", "ி", "ீ", "ு", "ூ", "்", "PRE_ெ", "PRE_ே", "PRE_ை"]


def tamil_word(rng, n):
    """Invented Tamil-script syllables (no meaning intended), written in visual order so no shaping is needed."""
    s = ""
    for _ in range(n):
        c = TAMIL_C[int(rng.integers(len(TAMIL_C)))]
        v = TAMIL_V[int(rng.integers(len(TAMIL_V)))]
        s += (v[4:] + c) if v.startswith("PRE_") else (c + v)
    return s


def tamil_line(rng, words):
    return " ".join(tamil_word(rng, int(rng.integers(2, 5))) for _ in range(words))


# ------------------------------------------------------------------ sign atlas
SIGN_CELL = (1024, 320)          # one board: 3.0 x 0.9375 m
SIGNS = [
    # key, style, background, accent, english, small line
    ("flex_a", "flex", (0.86, 0.72, 0.20), (0.62, 0.12, 0.10), "SRI VELAN STORES", "GROCERY  .  VEGETABLES  .  FRUITS"),
    ("flex_b", "flex", (0.12, 0.27, 0.50), (0.93, 0.85, 0.40), "ANBU MOBILES", "RECHARGE  .  SERVICE  .  ACCESSORIES"),
    ("flex_c", "flex", (0.88, 0.87, 0.82), (0.12, 0.38, 0.22), "MALAR TAILORS", "LADIES  &  GENTS  .  BLOUSE  STITCHING"),
    ("flex_d", "flex", (0.62, 0.14, 0.12), (0.95, 0.90, 0.78), "SELVI TEA STALL", "TEA  .  COFFEE  .  SNACKS"),
    ("paint_a", "paint", (0.86, 0.84, 0.76), (0.58, 0.12, 0.10), "MANI HARDWARES", "PAINTS  .  PIPES  .  TOOLS"),
    ("paint_b", "paint", (0.82, 0.70, 0.24), (0.10, 0.10, 0.10), "ARUL MEDICALS", "CHEMIST  &  DRUGGIST"),
    ("paint_c", "paint", (0.14, 0.30, 0.22), (0.92, 0.86, 0.62), "NEW KAVERI TRADERS", "RICE  .  DHAL  .  OIL"),
    ("paint_d", "paint", (0.55, 0.66, 0.72), (0.42, 0.10, 0.12), "THAMBI ELECTRICALS", "WIRING  .  MOTOR  REWINDING"),
]


def sign_cell_rect(i):
    cw, ch = SIGN_CELL
    return (i % 2) * cw, (i // 2) * ch, cw, ch


def _sign(i, key, style, bg, acc, eng, small, rng):
    cw, ch = SIGN_CELL
    S = (3.0, 3.0 * ch / cw)
    X, Z = grid_m(ch, cw, S[1], S[0])
    u, v = X / S[0], Z / S[1]
    c = np.empty((ch, cw, 3), np.float32)
    c[:] = bg
    if style == "flex":
        # printed gradient, a coloured band behind the English line, thin border, two abstract "product photo" blobs
        c = c * (0.85 + 0.25 * v[..., None])
        band = (v > 0.07) & (v < 0.33)
        c = np.where(band[..., None], np.asarray(acc) * 0.9, c)
        txt_e = np.asarray(bg) * 1.05
        border = (u < 0.012) | (u > 0.988) | (v < 0.035) | (v > 0.965)
        c = np.where(border[..., None], np.asarray(acc) * 0.8, c)
        if key in ("flex_a", "flex_b"):
            # two printed "product photo" panels: soft abstract colour fields in a thin white keyline
            for cx in (0.085, 0.915):
                du, dv = np.abs(u - cx) * S[0], np.abs(v - 0.62) * S[1]
                d = np.maximum(du - 0.15, dv - 0.17)
                panel = 1.0 - smoothstep(-0.004, 0.0, d)
                key_l = (1.0 - smoothstep(0.008, 0.012, d)) - panel
                pic = fbm_p(ch, cw, 5, 16, rng, 4)
                pcol = lerp(np.broadcast_to(np.array([0.58, 0.40, 0.25], np.float32), (ch, cw, 3)), np.array([0.32, 0.42, 0.22]), pic)
                pcol = pcol * (0.7 + 0.4 * v[..., None])
                c = lerp(c, pcol, panel)
                c = lerp(c, np.array([0.92, 0.92, 0.88]), np.clip(key_l, 0, 1))
        tam = glyph_mask(tamil_line(rng, 2), "NotoSansTamil-VariableFont_wdth,wght.woff2", int(cw * 0.66), int(ch * 0.46))
        tam = dilate(tam, 2)
        _paste(c, tam, int(cw * 0.17), int(ch * 0.40), acc, shadow=(0.08, 0.08, 0.08))
        en = dilate(glyph_mask(eng, "Inter.woff2", int(cw * 0.62), int(ch * 0.13)), 1)
        _paste(c, en, int(cw * 0.19), int(ch * 0.175), txt_e)
        sm = glyph_mask(small, "Inter.woff2", int(cw * 0.5), int(ch * 0.055))
        _paste(c, sm, int(cw * 0.25), int(ch * 0.09), txt_e * 0.95)
    else:
        # hand-painted tin: border stripe, letters with painted drop shadow, slightly wavering strokes
        border = ((u < 0.02) | (u > 0.98) | (v < 0.06) | (v > 0.94)) & ~((u < 0.008) | (u > 0.992) | (v < 0.025) | (v > 0.975))
        c = np.where(border[..., None], np.asarray(acc), c)
        en = glyph_mask(eng, "Inter.woff2", int(cw * 0.86), int(ch * 0.34))
        en = dilate(en, 3)
        en = _waver(en, rng)
        _paste(c, en, int(cw * 0.07), int(ch * 0.44), acc, shadow=(0.12, 0.12, 0.12), sh_off=(5, -4))
        tam = dilate(glyph_mask(tamil_line(rng, 2), "NotoSansTamil-VariableFont_wdth,wght.woff2", int(cw * 0.6), int(ch * 0.2)), 1)
        _paste(c, _waver(tam, rng), int(cw * 0.2), int(ch * 0.17), np.asarray(acc) * 0.8 + 0.2 * np.asarray([0.1, 0.1, 0.1]))
        sm = glyph_mask(small, "Inter.woff2", int(cw * 0.42), int(ch * 0.05))
        _paste(c, sm, int(cw * 0.29), int(ch * 0.085), np.asarray(acc) * 0.9)
    return c, u, v, S


def _paste(c, mask, x, y, col, shadow=None, sh_off=(3, -3)):
    h, w = mask.shape
    if shadow is not None:
        sx, sy = x + sh_off[0], y + sh_off[1]
        sub = c[sy:sy + h, sx:sx + w]
        sub[:] = lerp(sub, np.asarray(shadow), mask[:sub.shape[0], :sub.shape[1]] * 0.85)
    sub = c[y:y + h, x:x + w]
    sub[:] = lerp(sub, np.asarray(col), mask[:sub.shape[0], :sub.shape[1]])


def _waver(m, rng):
    h, w = m.shape
    off = (np.sin(np.arange(w) / w * 9 + rng.uniform(0, 6)) * 1.2).astype(int)
    out = np.empty_like(m)
    for x in range(w):
        out[:, x] = np.roll(m[:, x], off[x])
    return out


def signs_set(seed=644):
    rng = np.random.default_rng(seed)
    N = ATLAS
    bc = np.zeros((N, N, 3), np.float32) + 0.3
    hg = np.zeros((N, N), np.float32)
    rough = np.full((N, N), 0.8, np.float32)
    cells = {}
    for i, (key, style, bg, acc, eng, small) in enumerate(SIGNS):
        x0, y0, cw, ch = sign_cell_rect(i)
        c, u, v, S = _sign(i, key, style, bg, acc, eng, small, rng)
        grime = fbm_p(ch, cw, 3, 9, rng, 5)
        streaks = smoothstep(0.6, 0.9, fbm_p(ch, cw, 3, 45, rng, 3)) * smoothstep(0.5, 1.0, v) * 0.3
        lum = c.mean(-1, keepdims=True)
        if style == "flex":
            # sun fade (desaturate, lift toward cyan-white), a dusty lower edge, wrinkles from the lacing
            fade = 0.25 + 0.3 * smoothstep(0.3, 0.9, fbm_p(ch, cw, 2, 4, rng, 4))
            c = lerp(c, lum * np.array([0.95, 1.0, 1.04]) + 0.06, fade)
            wr = np.zeros((ch, cw), np.float32)
            for cx, cz in ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0), (0.5, 1.0), (0.5, 0.0)):
                ang = np.arctan2(v - cz, (u - cx) * 3.2)
                rr = np.sqrt(((u - cx) * 3.2) ** 2 + (v - cz) ** 2)
                wr += np.sin(ang * 40) * np.exp(-rr / 0.25) * 0.6
            hgt = 0.002 * wr + 0.0008 * (grime - 0.5)
            r = 0.45 + 0.2 * grime
        else:
            flake = smoothstep(0.935, 0.95, fbm_p(ch, cw, 20, 60, rng, 5))
            fade = 0.2 + 0.35 * smoothstep(0.3, 0.9, fbm_p(ch, cw, 2, 4, rng, 4))
            c = lerp(c, lum * 0.7 + 0.25, fade)
            c = lerp(c, c * (0.9 + 0.15 * fbm_p(ch, cw, 30, 3, rng, 3))[..., None], 1.0)    # brush marks
            rustc = np.array([0.36, 0.21, 0.12], np.float32)
            c = lerp(c, rustc, flake)
            bolt = np.zeros((ch, cw), np.float32)
            for bx in (0.04, 0.5, 0.96):
                bolt = np.maximum(bolt, np.exp(-((u - bx) * S[0] / 0.025) ** 2) * smoothstep(0.4, 0.95, v))
            c = lerp(c, rustc * 0.9, np.clip(bolt * 0.7, 0, 1))
            hgt = -0.0004 * flake + 0.0003 * (grime - 0.5)
            r = 0.7 + 0.2 * flake
        c = lerp(c, np.array([0.22, 0.20, 0.17]), streaks * (0.6 if style == "flex" else 0.8))
        c = lerp(c, c * 0.8, (1 - grime) * 0.3)
        bc[y0:y0 + ch, x0:x0 + cw] = c
        hg[y0:y0 + ch, x0:x0 + cw] = hgt
        rough[y0:y0 + ch, x0:x0 + cw] = r
        cells[key] = [x0, y0, cw, ch]
    nrm = normal_from_height(hg, ch / 0.9375, ch / 0.9375, 1.0)
    ao = np.ones_like(rough)
    return {"bc": {"signs": bc}, "n": nrm, "orm": np.stack([ao, rough, np.zeros_like(rough)], -1), "size_m": [0, 0], "px": [N, N],
            "regions": cells}


# ------------------------------------------------------------------ props atlas
PROPS_REGIONS = {
    # name: (x, y, w, h) pixels in the 2048 atlas, row 0 at the bottom
    "shelves": (0, 0, 1024, 768),
    "packets": (1024, 0, 256, 768),
    "door_wood": (1280, 0, 256, 512),
    "door_steel": (1536, 0, 256, 512),
    "glass": (1792, 0, 256, 256),
    "curtain": (1792, 256, 256, 256),
    "ac_front": (0, 768, 512, 352),
    "ac_side": (512, 768, 192, 352),
    "meter": (704, 768, 320, 352),
    "tank": (1024, 768, 512, 512),
    "cloth_saree": (1536, 512, 256, 512),
    "cloth_lungi": (1792, 512, 256, 512),
    "cloth_shirt": (1536, 1024, 256, 256),
    "cloth_towel": (1792, 1024, 256, 256),
    "dish": (1024, 1280, 256, 256),
    "dark_interior": (0, 1120, 512, 256),
    "jali": (512, 1120, 256, 256),
}


def _uvgrid(w, h):
    u = (np.arange(w) + 0.5) / w
    v = (np.arange(h) + 0.5) / h
    return np.broadcast_to(u[None, :], (h, w)), np.broadcast_to(v[:, None], (h, w))


def _rect(u, v, a, b, c, d, soft=0.004):
    return smoothstep(-soft, soft, np.minimum(np.minimum(u - a, b - u), np.minimum(v - c, d - v)))


def _fbm(h, w, cy, cx, rng, o=4):
    return fbm_p(h, w, cy, cx, rng, o)


def r_shelves(w, h, rng):
    """Shop back wall, 3.0 x 2.25 m: steel racks with shelves of goods, sacks on the floor, dim toward the ceiling."""
    u, v = _uvgrid(w, h)
    Wm, Hm = 3.0, 2.25
    x, z = u * Wm, v * Hm
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.36, 0.34, 0.30)
    c = c * (0.8 + 0.3 * _fbm(h, w, 4, 6, rng)[..., None])
    rgh = np.full((h, w), 0.8, np.float32)
    shelves = [0.32, 0.72, 1.10, 1.48, 1.86]
    posts = [0.05, 1.0, 2.0, 2.95]
    tones = np.array([(0.62, 0.20, 0.14), (0.75, 0.62, 0.25), (0.20, 0.32, 0.50), (0.85, 0.83, 0.76), (0.25, 0.45, 0.25),
                      (0.70, 0.40, 0.15), (0.50, 0.15, 0.30), (0.88, 0.70, 0.40), (0.30, 0.30, 0.32), (0.80, 0.30, 0.12)], np.float32)
    for si, zs in enumerate(shelves):
        top = shelves[si + 1] - 0.03 if si + 1 < len(shelves) else 2.2
        xx = 0.08
        while xx < 2.92:
            kind = rng.random()
            if kind < 0.6:
                bw, bh = rng.uniform(0.06, 0.22), rng.uniform(0.12, min(0.34, top - zs - 0.02))
            else:
                bw, bh = rng.uniform(0.04, 0.07), rng.uniform(0.15, min(0.28, top - zs - 0.02))
            n_same = int(rng.integers(2, 7))
            col = tones[int(rng.integers(len(tones)))] * rng.uniform(0.6, 1.0)
            for _ in range(n_same):
                if xx + bw > 2.92:
                    break
                m = _rect(x, z, xx, xx + bw - 0.006, zs + 0.025, zs + 0.025 + bh, 0.003)
                shade = 0.75 + 0.35 * (z - zs) / max(bh, 0.05)
                cc = col[None, None, :] * shade[..., None]
                if kind >= 0.6:   # bottles: lighter shoulder, cap
                    cc = np.where((z > zs + 0.025 + bh * 0.82)[..., None], cc * 1.3, cc)
                else:             # label band
                    cc = np.where(((z > zs + 0.025 + bh * 0.35) & (z < zs + 0.025 + bh * 0.6))[..., None], cc * 0.6 + 0.35, cc)
                c = lerp(c, cc, m)
                xx += bw
            xx += rng.uniform(0.0, 0.05)
        sh = _rect(x, z, 0.0, 3.0, zs, zs + 0.025, 0.002)
        c = lerp(c, np.array([0.42, 0.42, 0.40]), sh)
        c = c * (1.0 - 0.35 * np.exp(-np.clip(zs - z, 0, None) / 0.04) * (z < zs))[..., None]   # shadow under shelf
    for px in posts:
        c = lerp(c, np.array([0.30, 0.31, 0.30]), _rect(x, z, px - 0.02, px + 0.02, 0.0, 2.25, 0.002))
    weave = _fbm(h, w, 60, 80, rng, 2)
    for k in range(4):     # slumped jute sacks on the floor, partly hidden by each other
        cx = 0.35 + k * 0.72 + rng.uniform(-0.08, 0.08)
        top = rng.uniform(0.20, 0.27)
        r = np.sqrt(((x - cx) / rng.uniform(0.30, 0.36)) ** 2 + (np.clip(z - 0.06, 0, None) / top) ** 2)
        m = (1.0 - smoothstep(0.92, 1.0, r)) * (z < top + 0.07)
        shade = (0.55 + 0.35 * np.clip(z / top, 0, 1)) * (0.8 + 0.25 * weave)
        c = lerp(c, np.array([0.52, 0.45, 0.33]) * shade[..., None] * rng.uniform(0.75, 0.95), m)
    c = c * (0.45 + 0.55 * (1.0 - smoothstep(1.4, 2.25, z)))[..., None]          # dim toward the ceiling
    c = c * (0.85 + 0.15 * _fbm(h, w, 8, 12, rng)[..., None]) * 0.68     # interiors read darker than the street
    return c, rgh, None


def r_packets(w, h, rng):
    """Strings of small snack / shampoo sachets hanging at a petty shop front (0.25 x 0.75 m strip, alpha-free: dark gaps)."""
    u, v = _uvgrid(w, h)
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.08, 0.08, 0.08)
    rgh = np.full((h, w), 0.35, np.float32)
    cols = [(0.75, 0.20, 0.15), (0.85, 0.65, 0.15), (0.15, 0.35, 0.65), (0.25, 0.55, 0.30), (0.80, 0.80, 0.78), (0.55, 0.15, 0.45)]
    for strip in range(2):
        col = np.array(cols[int(rng.integers(len(cols)))])
        for k in range(9):
            a, b = strip * 0.5 + 0.03, strip * 0.5 + 0.47
            c0, c1 = 1.0 - (k + 1) / 9.0 + 0.006, 1.0 - k / 9.0 - 0.006
            m = _rect(u, v, a, b, c0, c1, 0.004)
            hl = 0.75 + 0.4 * np.sin((u - a) / (b - a) * np.pi) * (0.8 + 0.2 * rng.random())
            cc = col * hl[..., None]
            cc = np.where((((v - c0) / (c1 - c0)) > 0.55)[..., None] & (((v - c0) / (c1 - c0)) < 0.75)[..., None], cc * 0.5 + 0.4, cc)
            c = lerp(c, cc, m)
    return c, rgh, None


def r_door(w, h, rng, kind):
    u, v = _uvgrid(w, h)
    x, z = u * 1.0, v * 2.1
    hg = np.zeros((h, w), np.float32)
    if kind == "wood":
        base = np.array([0.30, 0.20, 0.13])
        grain = _fbm(h, w, 60, 3, rng, 3)
        c = base * (0.75 + 0.4 * grain[..., None])
        c = lerp(c, c * 0.8 + np.array([0.08, 0.06, 0.04]), smoothstep(0.5, 0.9, _fbm(h, w, 3, 3, rng)))
        panels = [(0.12, 0.88, 1.15, 1.95), (0.12, 0.88, 0.15, 1.0)]
    else:
        base = np.array([0.30, 0.36, 0.33])
        c = np.empty((h, w, 3), np.float32)
        c[:] = base
        c = c * (0.85 + 0.25 * _fbm(h, w, 3, 3, rng)[..., None])
        panels = [(0.08, 0.92, 0.10, 2.0)]
    for a, b, cc, d in panels:
        m = _rect(x, z, a, b, cc, d, 0.003)
        rim = _rect(x, z, a - 0.02, b + 0.02, cc - 0.02, d + 0.02, 0.003) - m
        hg += 0.004 * m + 0.002 * rim
        c = c * (1.0 - 0.25 * rim[..., None])
    chips = smoothstep(0.88, 0.9, _fbm(h, w, 20, 10, rng, 5)) * (0.5 + 0.5 * (z < 0.4))
    c = lerp(c, np.array([0.36, 0.22, 0.13]) if kind == "steel" else np.array([0.55, 0.48, 0.38]), chips)
    grime = (1.0 - smoothstep(0.0, 0.5, z)) * 0.4 + np.exp(-((x - 0.85) ** 2 / 0.01 + (z - 1.05) ** 2 / 0.06)) * 0.4
    c = lerp(c, np.array([0.12, 0.10, 0.08]), grime)
    rgh = np.full((h, w), 0.6, np.float32) + 0.2 * chips
    return c, rgh, hg


def r_glass(w, h, rng, curtain=False):
    u, v = _uvgrid(w, h)
    if not curtain:
        c = np.empty((h, w, 3), np.float32)
        c[:] = (0.05, 0.06, 0.065)
        c = c + (0.06 * v)[..., None] * np.array([0.8, 0.9, 1.0])               # sky reflection toward the top
        dark = _fbm(h, w, 2, 2, rng)
        c = c * (0.7 + 0.5 * dark[..., None])
        smudge = smoothstep(0.6, 0.9, _fbm(h, w, 5, 5, rng)) * 0.5
        c = lerp(c, np.array([0.30, 0.29, 0.27]), smudge * 0.3)
        rgh = 0.06 + 0.35 * smudge
    else:
        folds = 0.5 + 0.5 * np.sin(u * np.pi * 14 + 2.0 * _fbm(h, w, 2, 4, rng))
        base = np.array([0.50, 0.38, 0.30])
        flor = smoothstep(0.62, 0.7, _fbm(h, w, 10, 10, rng, 3))
        c = lerp(np.broadcast_to(base, (h, w, 3)).astype(np.float32), np.array([0.62, 0.55, 0.40]), flor * 0.6)
        c = c * (0.45 + 0.55 * folds[..., None])
        c = lerp(c, c * 0.35 + np.array([0.03, 0.035, 0.04]), 0.55)              # seen through dusty glass
        rgh = np.full((h, w), 0.12, np.float32)
    return c, rgh, None


def r_ac_front(w, h, rng):
    u, v = _uvgrid(w, h)
    x, z = u * 0.80, v * 0.55
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.78, 0.77, 0.72)
    c = c * (0.9 + 0.12 * _fbm(h, w, 3, 4, rng)[..., None])
    hg = np.zeros((h, w), np.float32)
    cx, cz = 0.29, 0.275
    r = np.sqrt((x - cx) ** 2 + (z - cz) ** 2)
    hole = 1.0 - smoothstep(0.205, 0.21, r)
    ang = np.arctan2(z - cz, x - cx)
    rings = (np.abs(((r / 0.022) % 1.0) - 0.5) < 0.12) * hole
    spokes = (np.abs(((ang / (2 * np.pi) * 4) % 1.0) - 0.5) > 0.47) * hole
    blades = (0.5 + 0.5 * np.sin(ang * 3 + r * 25)) * hole
    inside = np.array([0.05, 0.05, 0.05]) + np.array([0.12, 0.12, 0.11]) * blades[..., None] * (r < 0.19)[..., None]
    c = lerp(c, inside, hole)
    grill = np.clip(rings + spokes, 0, 1)
    c = lerp(c, np.array([0.35, 0.35, 0.34]), grill)
    bezel = smoothstep(0.205, 0.21, r) * (1.0 - smoothstep(0.225, 0.23, r))
    hg += 0.003 * bezel - 0.01 * hole + 0.004 * grill
    lou = (x > 0.56) & (x < 0.77) & (z > 0.06) & (z < 0.5)
    slats = lou & ((((z - 0.06) / 0.018) % 1.0) < 0.35)
    c = np.where(slats[..., None], c * 0.45, c)
    hg -= 0.002 * slats
    dust = smoothstep(0.4, 1.0, v) * 0.15 + (1 - smoothstep(0.0, 0.2, v)) * 0.25
    streak = smoothstep(0.55, 0.85, _fbm(h, w, 2, 30, rng, 3)) * 0.4
    c = lerp(c, np.array([0.45, 0.41, 0.34]), np.clip(dust + streak * (1 - hole), 0, 0.7))
    rust = smoothstep(0.93, 0.95, _fbm(h, w, 14, 14, rng, 5)) * (1 - hole)
    c = lerp(c, np.array([0.40, 0.24, 0.13]), rust)
    rgh = np.full((h, w), 0.55, np.float32) + 0.2 * hole
    return c, rgh, hg


def r_ac_side(w, h, rng):
    u, v = _uvgrid(w, h)
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.74, 0.73, 0.68)
    fins = ((v * 0.55 / 0.01) % 1.0 < 0.4) & (u > 0.08) & (u < 0.92) & (v > 0.08) & (v < 0.92)
    c = np.where(fins[..., None], np.array([0.30, 0.30, 0.28]), c)
    c = lerp(c, np.array([0.42, 0.38, 0.32]), _fbm(h, w, 3, 3, rng) * 0.4)
    hg = -0.002 * fins
    return c, np.full((h, w), 0.6, np.float32), hg.astype(np.float32)


def r_meter(w, h, rng):
    u, v = _uvgrid(w, h)
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.52, 0.53, 0.52)
    c = c * (0.85 + 0.2 * _fbm(h, w, 3, 3, rng)[..., None])
    win = _rect(u, v, 0.3, 0.7, 0.55, 0.78, 0.003)
    c = lerp(c, np.array([0.06, 0.07, 0.07]), win)
    dial = _rect(u, v, 0.36, 0.64, 0.6, 0.72, 0.003)
    c = lerp(c, np.array([0.70, 0.70, 0.66]), dial * 0.6)
    seal = np.exp(-((u - 0.85) ** 2 + (v - 0.4) ** 2) / 0.0006)
    c = lerp(c, np.array([0.60, 0.15, 0.12]), seal)
    rust = smoothstep(0.93, 0.95, _fbm(h, w, 12, 12, rng, 5)) + (1 - smoothstep(0.0, 0.08, v)) * 0.4
    c = lerp(c, np.array([0.38, 0.22, 0.12]), np.clip(rust, 0, 1) * 0.8)
    rgh = 0.6 - 0.45 * win
    return c, rgh, (0.002 * (1 - win)).astype(np.float32)


def r_tank(w, h, rng):
    """Black HDPE loft tank, unwrapped: U around (periodic), V from base (0) to the top of the lid (1)."""
    u, v = _uvgrid(w, h)
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.045, 0.045, 0.047)
    ribs = 0.5 + 0.5 * np.cos(v * np.pi * 2 * 7)
    c = c * (0.85 + 0.3 * ribs[..., None])
    fadeuv = smoothstep(0.35, 0.85, fbm_p(h, w, 2, 4, rng, 4))
    c = lerp(c, np.array([0.17, 0.17, 0.165]), fadeuv * 0.45)                    # sun-chalked HDPE
    dust = smoothstep(0.55, 1.0, v) * 0.5 + 0.2 * fbm_p(h, w, 4, 8, rng, 3)
    c = lerp(c, np.array([0.40, 0.36, 0.30]), np.clip(dust, 0, 0.6) * 0.55)
    scale = smoothstep(0.55, 0.85, fbm_p(h, w, 2, 22, rng, 3)) * smoothstep(0.2, 0.9, v) * 0.5    # white overflow scale streaks
    c = lerp(c, np.array([0.62, 0.61, 0.57]), scale)
    rgh = 0.55 + 0.3 * np.clip(dust, 0, 1)
    return c, rgh, (0.0015 * ribs).astype(np.float32)


def r_cloth(w, h, rng, kind):
    u, v = _uvgrid(w, h)
    folds = 0.62 + 0.38 * np.sin(u * np.pi * (10 if kind in ("saree", "lungi") else 6) + 1.5 * _fbm(h, w, 2, 3, rng))
    if kind == "saree":
        c = np.empty((h, w, 3), np.float32)
        c[:] = (0.46, 0.12, 0.14)
        bord = (v < 0.1) | ((v > 0.13) & (v < 0.16))
        c = np.where(bord[..., None], np.array([0.62, 0.48, 0.20]), c)
        motif = (np.abs(((u * 12) % 1) - 0.5) < 0.12) & (np.abs(((v * 20) % 1) - 0.5) < 0.12) & (v > 0.2)
        c = np.where(motif[..., None], np.array([0.58, 0.42, 0.22]), c)
    elif kind == "lungi":
        g1 = (np.abs(((u * 9) % 1) - 0.5) < 0.18)
        g2 = (np.abs(((v * 14) % 1) - 0.5) < 0.18)
        c = np.empty((h, w, 3), np.float32)
        c[:] = (0.78, 0.78, 0.74)
        c = np.where(g1[..., None], np.array([0.15, 0.25, 0.45]), c)
        c = np.where(g2[..., None], c * 0.6 + np.array([0.05, 0.15, 0.08]), c)
    elif kind == "shirt":
        c = np.empty((h, w, 3), np.float32)
        c[:] = (0.55, 0.64, 0.72)
        c = np.where((np.abs(((u * 30) % 1) - 0.5) < 0.1)[..., None], c * 0.85, c)
    else:
        c = np.empty((h, w, 3), np.float32)
        c[:] = (0.82, 0.80, 0.74)
        c = np.where(((v > 0.08) & (v < 0.14) | (v > 0.86) & (v < 0.92))[..., None], np.array([0.60, 0.16, 0.14]), c)
    c = c * folds[..., None] * (0.9 + 0.15 * _fbm(h, w, 6, 6, rng)[..., None])
    return c, np.full((h, w), 0.9, np.float32), None


def r_dish(w, h, rng):
    u, v = _uvgrid(w, h)
    r = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2) * 2
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.74, 0.74, 0.71)
    c = c * (0.85 + 0.15 * (1 - r))[..., None]
    c = lerp(c, np.array([0.42, 0.38, 0.31]), smoothstep(0.3, 0.9, _fbm(h, w, 4, 4, rng)) * 0.5 * smoothstep(0.0, 0.6, 1 - v))
    c = lerp(c, np.array([0.38, 0.22, 0.12]), smoothstep(0.94, 0.96, _fbm(h, w, 16, 16, rng, 5)))
    return c, np.full((h, w), 0.5, np.float32), None


def r_dark_interior(w, h, rng):
    u, v = _uvgrid(w, h)
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.05, 0.045, 0.04)
    c = c * (0.6 + 0.8 * _fbm(h, w, 3, 6, rng)[..., None])
    c = c + (np.array([0.10, 0.09, 0.08]) * (1 - v)[..., None] * 0.6)         # floor bounce near the bottom
    return c, np.full((h, w), 0.9, np.float32), None


def r_jali(w, h, rng):
    u, v = _uvgrid(w, h)
    c = np.empty((h, w, 3), np.float32)
    c[:] = (0.04, 0.04, 0.04)
    return c, np.full((h, w), 0.9, np.float32), None


def props_set(seed=655):
    rng = np.random.default_rng(seed)
    N = ATLAS
    bc = np.zeros((N, N, 3), np.float32) + 0.4
    rough = np.full((N, N), 0.8, np.float32)
    hg = np.zeros((N, N), np.float32)
    fns = {
        "shelves": r_shelves, "packets": r_packets,
        "door_wood": lambda w, h, r: r_door(w, h, r, "wood"), "door_steel": lambda w, h, r: r_door(w, h, r, "steel"),
        "glass": lambda w, h, r: r_glass(w, h, r), "curtain": lambda w, h, r: r_glass(w, h, r, True),
        "ac_front": r_ac_front, "ac_side": r_ac_side, "meter": r_meter, "tank": r_tank,
        "cloth_saree": lambda w, h, r: r_cloth(w, h, r, "saree"), "cloth_lungi": lambda w, h, r: r_cloth(w, h, r, "lungi"),
        "cloth_shirt": lambda w, h, r: r_cloth(w, h, r, "shirt"), "cloth_towel": lambda w, h, r: r_cloth(w, h, r, "towel"),
        "dish": r_dish, "dark_interior": r_dark_interior, "jali": r_jali,
    }
    for name, (x0, y0, w, h) in PROPS_REGIONS.items():
        c, rg, hh = fns[name](w, h, rng)
        bc[y0:y0 + h, x0:x0 + w] = np.clip(c, 0, 1)
        rough[y0:y0 + h, x0:x0 + w] = np.clip(rg, 0, 1)
        if hh is not None:
            hg[y0:y0 + h, x0:x0 + w] = hh
    nrm = normal_from_height(hg, 400.0, 400.0, 1.0)
    return {"bc": {"props": bc}, "n": nrm, "orm": np.stack([np.ones_like(rough), rough, np.zeros_like(rough)], -1), "size_m": [0, 0],
            "px": [N, N], "regions": {k: list(v) for k, v in PROPS_REGIONS.items()}}


# ------------------------------------------------------------------ palette
PALETTE = [
    # name, sRGB, roughness, metallic
    ("concrete", (0.50, 0.49, 0.46), 0.92, 0.0),
    ("galvanised", (0.45, 0.45, 0.44), 0.55, 1.0),
    ("galv_rusty", (0.33, 0.25, 0.19), 0.8, 0.3),
    ("rust", (0.32, 0.18, 0.10), 0.9, 0.0),
    ("steel_dark", (0.11, 0.11, 0.11), 0.5, 0.6),
    ("rubber", (0.05, 0.05, 0.05), 0.85, 0.0),
    ("pvc_grey", (0.46, 0.47, 0.46), 0.5, 0.0),
    ("pvc_black", (0.06, 0.06, 0.06), 0.55, 0.0),
    ("pvc_white", (0.72, 0.72, 0.68), 0.5, 0.0),
    ("tape_white", (0.70, 0.69, 0.64), 0.65, 0.0),
    ("copper", (0.50, 0.30, 0.20), 0.45, 1.0),
    ("cable_black", (0.04, 0.04, 0.04), 0.6, 0.0),
    ("brass", (0.50, 0.40, 0.20), 0.4, 1.0),
    ("ac_white", (0.74, 0.73, 0.68), 0.55, 0.0),
    ("ac_dark", (0.12, 0.12, 0.12), 0.6, 0.0),
    ("granite_black", (0.06, 0.06, 0.065), 0.25, 0.0),
    ("granite_grey", (0.36, 0.34, 0.33), 0.35, 0.0),
    ("wood_dark", (0.22, 0.14, 0.09), 0.7, 0.0),
    ("crate_blue", (0.10, 0.20, 0.33), 0.6, 0.0),
    ("crate_red", (0.40, 0.11, 0.09), 0.6, 0.0),
    ("jar_clear", (0.45, 0.48, 0.46), 0.1, 0.0),
    ("sack", (0.66, 0.60, 0.47), 0.95, 0.0),
    ("rope", (0.55, 0.50, 0.40), 0.9, 0.0),
    ("terracotta", (0.50, 0.27, 0.18), 0.9, 0.0),
    ("leaf", (0.15, 0.25, 0.11), 0.7, 0.0),
    ("soil", (0.22, 0.15, 0.11), 0.95, 0.0),
    ("glass_dark", (0.04, 0.05, 0.05), 0.08, 0.0),
    ("paint_white", (0.78, 0.77, 0.73), 0.6, 0.0),
    ("tube_white", (0.92, 0.93, 0.92), 0.3, 0.0),
    ("mcb_white", (0.80, 0.79, 0.74), 0.5, 0.0),
    ("wire_red", (0.45, 0.08, 0.06), 0.5, 0.0),
    ("tile_red", (0.45, 0.22, 0.17), 0.5, 0.0),
    ("dish_white", (0.70, 0.70, 0.67), 0.5, 0.0),
    ("mud", (0.30, 0.22, 0.17), 0.95, 0.0),
    ("kota", (0.42, 0.44, 0.40), 0.45, 0.0),
    ("plastic_yellow", (0.70, 0.55, 0.15), 0.5, 0.0),
]
PAL_N = 8


def palette_uv(name):
    i = [p[0] for p in PALETTE].index(name)
    return ((i % PAL_N + 0.5) / PAL_N, (i // PAL_N + 0.5) / PAL_N)


def palette_set():
    cell = 8
    res = PAL_N * cell
    bc = np.zeros((res, res, 3), np.float32) + 0.5
    orm = np.zeros((res, res, 3), np.float32)
    orm[..., 0], orm[..., 1] = 1.0, 0.8
    for i, (_n, col, r, m) in enumerate(PALETTE):
        cx, cy = i % PAL_N, i // PAL_N
        bc[cy * cell:(cy + 1) * cell, cx * cell:(cx + 1) * cell] = col
        orm[cy * cell:(cy + 1) * cell, cx * cell:(cx + 1) * cell] = (1.0, r, m)
    return {"bc": {"palette": bc}, "orm": orm, "size_m": [1, 1], "px": [res, res]}


FAMILIES = {"plaster": plaster_set, "metal": metal_set, "shutter": shutter_set, "signs": signs_set, "props": props_set, "palette": palette_set}


def build_all(out_dir, font_dir, log=print, only=None):
    """Generate and write every texture. Returns {family: {"bc": {variant: file}, "n": file, "orm": file, ...}}."""
    FONT_DIR[0] = font_dir.replace("\\", "/")
    os.makedirs(out_dir, exist_ok=True)
    info = {}
    for fam, fn in FAMILIES.items():
        if only and fam not in only:
            continue
        d = fn()
        rec = {"size_m": list(d["size_m"]), "px": list(d["px"]), "bc": {}}
        if "regions" in d:
            rec["regions_px"] = d["regions"]
        for var, arr in d["bc"].items():
            name = "T_BP_%s_%s_BC.png" % (fam.capitalize(), var.capitalize()) if var != fam else "T_BP_%s_BC.png" % fam.capitalize()
            write_png(os.path.join(out_dir, name), arr)
            rec["bc"][var] = name
        if "n" in d:
            rec["n"] = "T_BP_%s_N.png" % fam.capitalize()
            write_png(os.path.join(out_dir, rec["n"]), d["n"])
        if "orm" in d:
            rec["orm"] = "T_BP_%s_ORM.png" % fam.capitalize()
            write_png(os.path.join(out_dir, rec["orm"]), d["orm"])
        info[fam] = rec
        log("TEX %s %s" % (fam, ", ".join(rec["bc"].values())))
    return info
