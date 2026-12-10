"""Dravidian temple gateway (gopuram) and walled temple complex. Stylised DESIGNED models fitted to the real OSM footprint.
Slots: 0 granite, 1 whitewash, 2 ochre (painted stripes and cornices), 3 dark openings."""
import math

from lm_common import box, frustum, mini_shrine, set_slot, tone, rng, tower, GRANITE, PALE

WHITE = (0.62, 0.60, 0.56)
OCHRE = (0.50, 0.22, 0.10)
DARKC = (0.08, 0.07, 0.07)


def kalasa(cx, cy, z0, r):
    set_slot(2)
    z = frustum(cx, cy, z0, r, r, r * 0.55, r * 0.55, r * 1.2, OCHRE, n=8)
    z = frustum(cx, cy, z, r * 0.8, r * 0.8, r * 0.3, r * 0.3, r * 1.1, OCHRE, n=8)
    frustum(cx, cy, z, r * 0.2, r * 0.2, 0.02, 0.02, r * 1.0, OCHRE, n=6)


def gopuram(cx, cy, z0, wx, wy, H, axis="x", tiers=5):
    """Pyramidal gateway tower. The passage runs along `axis` (the doors are on the faces perpendicular to it)."""
    pod = min(3.2, H * 0.18)
    set_slot(0)
    z = box(cx, cy, z0, wx, wy, pod, tone(GRANITE[0], 0.03))                          # granite podium
    z = box(cx, cy, z, wx * 0.92, wy * 0.92, 0.35, tone(PALE, 0.04))                  # moulding
    dw, dh = (wy * 0.34, pod * 0.8)
    set_slot(3)
    if axis == "x":
        for s in (-1, 1):
            box(cx + s * (wx / 2 + 0.02), cy, z0, 0.16, dw, dh, DARKC)
    else:
        for s in (-1, 1):
            box(cx, cy + s * (wy / 2 + 0.02), z0, dw, 0.16, dh, DARKC)
    roof_h = H * 0.17
    stack_h = H - pod - 0.35 - roof_h
    hw, hd = wx * 0.46, wy * 0.46
    weights = [1.0 - 0.07 * k for k in range(tiers)]
    tot = sum(weights)
    for k in range(tiers):
        th = stack_h * weights[k] / tot
        set_slot(1 if k % 2 == 0 else 2)
        band = box(cx, cy, z, hw * 2, hd * 2, th * 0.68, tone(WHITE if k % 2 == 0 else OCHRE, 0.03))
        set_slot(0)
        box(cx, cy, band, hw * 2 + 0.3, hd * 2 + 0.3, th * 0.1, tone(PALE, 0.04))     # cornice
        set_slot(1)
        sh = max(0.5, th * 0.3)
        n = max(2, min(7, int(hw * 2 / (sh * 1.9))))
        for i in range(n):                                                           # row of little shrines (stucco figure niches)
            ox = -hw + (i + 0.5) * hw * 2 / n
            for sy in (-1, 1):
                mini_shrine(cx + ox, cy + sy * (hd - sh * 0.3), band + th * 0.1, sh, sh * 1.3, tone(WHITE, 0.04))
        set_slot(3)
        for sy in (-1, 1):
            box(cx, cy + sy * (hd + 0.03), z + th * 0.12, hw * 0.7, 0.08, th * 0.4, DARKC)        # window niches
        z = band + th * 0.1 + 0.0
        z = z + th * 0.22
        hw *= 0.86
        hd *= 0.89
    # barrel-vaulted crown (shalai) with kalasas
    set_slot(2)
    z = box(cx, cy, z, hw * 2 + 0.4, hd * 2 + 0.4, roof_h * 0.35, tone(OCHRE, 0.03))
    set_slot(1)
    z = frustum(cx, cy, z, hw, hd * 0.8, hw * 0.92, hd * 0.25, roof_h * 0.65, tone(WHITE, 0.03))
    m = max(3, min(7, int(hw * 2 / 1.5)))
    for i in range(m):
        kalasa(cx - hw * 0.9 + (i + 0.5) * hw * 1.8 / m, cy, z - 0.05, max(0.22, hd * 0.12))
    return z


def build(L, W, H=None, tiers=5, height=None):
    """Free-standing gopuram on the footprint; the passage runs across the short side."""
    h = height or max(10.0, min(24.0, min(L, W) * 1.5))
    set_slot(0)
    box(0, 0, -0.8, L, W, 0.9, tone(GRANITE[0], 0.04))
    gopuram(0, 0, 0.0, L * 0.82, W * 0.82, h, axis="y", tiers=tiers)


def complex_build(L, W, H=None, gates=2, vimana=True):
    """Walled temple: prakara wall ring, east gopuram (and a smaller west one), central vimana and mandapa. Passage along X."""
    t = 0.8
    wh = 3.0
    set_slot(0)
    box(0, 0, -0.7, L, W, 0.8, tone(GRANITE[0], 0.03))                                # courtyard paving
    set_slot(1)
    gw = min(W * 0.5, 16.0)
    for sy in (-1, 1):                                                                # long walls
        box(0, sy * (W / 2 - t / 2), 0.0, L, t, wh, tone(WHITE, 0.03))
        set_slot(2)
        box(0, sy * (W / 2 - t / 2), wh, L + 0.1, t + 0.25, 0.4, OCHRE)
        set_slot(1)
    for sx in (-1, 1):                                                                # end walls (gateways cut by the gopurams)
        box(sx * (L / 2 - t / 2), 0, 0.0, t, W, wh, tone(WHITE, 0.03))
        set_slot(2)
        box(sx * (L / 2 - t / 2), 0, wh, t + 0.25, W + 0.1, 0.4, OCHRE)
        set_slot(1)
    gdepth = min(L * 0.22, gw * 0.75)
    gh = max(11.0, min(26.0, gw * 1.6))
    gopuram(L / 2 - gdepth / 2, 0, 0.0, gdepth, gw, gh, axis="x", tiers=5)
    if gates > 1:
        gopuram(-L / 2 + gdepth * 0.4, 0, 0.0, gdepth * 0.8, gw * 0.75, gh * 0.62, axis="x", tiers=4)
    if vimana:
        set_slot(0)
        base = min(L - 2 * gdepth, W) * 0.34
        if base > 4.0:
            tower(-L * 0.05, 0, 0.0, base, tiers=3, tier_h=base * 0.17 + 0.25, wall_h=base * 0.38, door_side=1, u=min(1.0, base / 8.8))
            set_slot(0)
            box(L * 0.1, 0, 0.0, base * 0.9, base * 1.2, 3.0, tone(GRANITE[1], 0.03))      # mandapa porch
