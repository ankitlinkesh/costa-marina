"""Long barrel-roofed ratha (Bhima Ratha, Ganesh Ratha): rectangular hall with a stepped vaulted roof and a row of miniature shrines.
Stylised DESIGNED model fitted to the real footprint."""
from lm_common import box, frustum, mini_shrine, tone, rng, GRANITE, PALE


def build(L, W, H=None):
    box(0, 0, -0.9, L, W, 0.9, tone(rng.choice(GRANITE), 0.05))
    bl, bw = L * 0.84, W * 0.72
    z = frustum(0, 0, 0.0, bl / 2 + 0.3, bw / 2 + 0.3, bl / 2 + 0.2, bw / 2 + 0.2, 0.6, tone(PALE, 0.04))
    wall_h = W * 0.55
    z = box(0, 0, z, bl, bw, wall_h, tone(rng.choice(GRANITE), 0.04))
    # pillared front: short square pilasters along the long sides and a dark doorway at the front
    n = max(3, int(bl / 2.2))
    for k in range(n):
        x = -bl / 2 + 0.6 + k * (bl - 1.2) / (n - 1)
        for sy in (-1, 1):
            box(x, sy * (bw / 2 + 0.05), z - wall_h + 0.2, 0.4, 0.22, wall_h - 0.5, tone(rng.choice(GRANITE), 0.05))
    box(bl / 2 + 0.06, 0, z - wall_h, 0.2, bw * 0.3, wall_h * 0.6, (0.10, 0.08, 0.07))
    z = box(0, 0, z, bl + 0.5, bw + 0.5, 0.3, tone(PALE, 0.05))
    # stepped barrel roof
    for w_f, h_f in ((0.86, 0.45), (0.62, 0.40), (0.36, 0.35)):
        z = box(0, 0, z, bl * 0.94, bw * w_f, bw * h_f * 0.6, tone(rng.choice(GRANITE), 0.04))
    s = max(0.45, bw * 0.12)
    for k in range(n):
        x = -bl * 0.42 + k * bl * 0.84 / (n - 1)
        for sy in (-1, 1):
            mini_shrine(x, sy * bw * 0.34, z - bw * 0.55 * 0.6, s, s * 1.2)
