"""Mamallapuram Shore Temple: stylised DESIGNED model (granite, Pallava, early 8th century; a taller shrine facing the sea, a smaller one
behind it, a small shrine between them, compound wall with Nandi bulls and a sea-side gateway). Proportions follow the monument loosely."""
from lm_common import *  # noqa: F401,F403
from lm_common import box, frustum, nandi, tower, tone, rng, GRANITE, PALE, SAND, DARK


def build(L, W, H=None):
    GZ = 0.0
    # low terrace over the whole compound
    z_terrace = frustum(0, 0, GZ - 1.6, L / 2 - 0.4, W / 2 - 0.4, L / 2 - 0.9, W / 2 - 0.9, 2.2, tone(SAND, 0.03))   # sunk 1.6 m so uneven ground never shows a gap

    # compound wall with Nandi along the top (outer ring of low boxes)
    wall_h, wall_t = 1.5, 0.7
    for sy in (-1, 1):
        box(0, sy * (W / 2 - 1.0), z_terrace, L - 2.2, wall_t, wall_h, tone(rng.choice(GRANITE), 0.04))
    box(-(L / 2 - 1.0), 0, z_terrace, wall_t, W - 2.0, wall_h, tone(rng.choice(GRANITE), 0.04))          # west wall, solid
    GATE = 5.0                                                                                              # east (sea) wall has a gateway
    for sy in (-1, 1):
        seg = (W - 2.0 - GATE) / 2
        box(L / 2 - 1.0, sy * (GATE / 2 + seg / 2), z_terrace, wall_t, seg, wall_h, tone(rng.choice(GRANITE), 0.04))
        box(L / 2 - 1.0, sy * (GATE / 2 + 0.3), z_terrace, 1.1, 0.9, wall_h + 1.3, tone(PALE, 0.04))        # gate posts
    box(L / 2 - 1.0, 0, z_terrace + wall_h + 1.3, 1.1, GATE + 1.5, 0.45, tone(PALE, 0.04))                   # lintel
    for sy in (-1, 1):
        n_b = int((L - 6) / 3.2)
        for k in range(n_b):
            x = -L / 2 + 3.2 + k * (L - 6.4) / max(1, n_b - 1)
            nandi(x, sy * (W / 2 - 1.0), z_terrace + wall_h, 0.0)
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(sx * (L / 2 - 1.0), sy * (W / 2 - 1.0), z_terrace, 1.4, 1.4, wall_h + 0.5, tone(PALE, 0.04))   # corner piers

    # main (tall) shrine, east, facing the sea;  smaller shrine west;  small Vishnu shrine between
    tall_base = min(W * 0.42, 8.8)
    tower(L * 0.16, 0, z_terrace, tall_base, tiers=5, tier_h=1.9, wall_h=3.8, door_side=1)
    tower(-L * 0.18, 0, z_terrace, tall_base * 0.72, tiers=4, tier_h=1.5, wall_h=3.2, door_side=-1)
    # between them: a lower flat-roofed shrine with a small tiered roof
    mid_x = -L * 0.015
    z = box(mid_x, 0, z_terrace, 4.4, tall_base * 0.65, 2.9, tone(rng.choice(GRANITE), 0.04))
    z = box(mid_x, 0, z, 4.9, tall_base * 0.7, 0.3, tone(PALE, 0.05))
    frustum(mid_x, 0, z, 2.2, tall_base * 0.32, 1.2, tall_base * 0.2, 1.0, tone(rng.choice(GRANITE), 0.04))
    # front court: a shallow shrine-forecourt platform and a row of lamp-less stone posts toward the sea
    box(L * 0.16 + tall_base / 2 + 2.6, 0, z_terrace, 3.2, 5.5, 0.4, tone(SAND, 0.04))
    for k in range(-2, 3):
        box(L / 2 - 2.6, k * 2.2, z_terrace, 0.35, 0.35, 1.1, tone(PALE, 0.05))
    # a small stone-edged tank and a lone eroded pillar off the north side
    box(-L * 0.3, -W * 0.28, z_terrace, 2.2, 1.6, 0.35, tone(PALE, 0.05))
