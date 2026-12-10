"""Chennai churches (San Thome Basilica, St. George's Cathedral): gabled nave, west tower with a tall spire, porch. DESIGNED model on the real footprint.
Slots: 0 wall, 1 dark openings, 2 trim. Styles: gothic (pointed spire, buttresses) | classical (columned portico, round steeple)."""
from lm_common import box, column, dome, frustum, gable, set_slot, tone, GRANITE

DARKC = (0.08, 0.07, 0.07)
TRIM = (0.66, 0.64, 0.60)
WALL = (0.60, 0.58, 0.53)


def build(L, W, H=None, style="gothic", spire=None, wall=WALL):
    wall_h = max(7.0, min(11.0, W * 0.55))
    nl = L * 0.78
    nx = L / 2 - nl / 2
    set_slot(0)
    box(0, 0, -0.9, L, W, 1.0, tone(GRANITE[0], 0.03))
    box(nx, 0, 0.0, nl, W * 0.86, wall_h, tone(wall, 0.02))
    set_slot(2)
    box(nx, 0, wall_h - 0.2, nl + 0.4, W * 0.86 + 0.4, 0.4, tone(TRIM, 0.02))
    set_slot(0)
    gable(nx, 0, wall_h + 0.2, nl + 0.4, W * 0.86 + 0.6, W * 0.3, tone((0.45, 0.28, 0.20), 0.03))
    set_slot(1)
    n = max(3, int(nl / 3.2))
    for sy in (-1, 1):
        for i in range(n):
            box(nx - nl / 2 + (i + 0.5) * nl / n, sy * (W * 0.43 + 0.03), 2.2, 1.0, 0.1, wall_h * 0.5, DARKC)
    set_slot(2)
    if style == "gothic":
        for sy in (-1, 1):
            for i in range(n + 1):
                box(nx - nl / 2 + i * nl / n, sy * (W * 0.43 + 0.3), 0.0, 0.6, 0.6, wall_h * 0.8, tone(TRIM, 0.02))
    tx = -L / 2 + min(L * 0.12, W * 0.35)
    tw = min(W * 0.5, 7.0)
    set_slot(0)
    th = wall_h * 1.9
    z = box(tx, 0, 0.0, tw, tw, th, tone(wall, 0.02))
    set_slot(1)
    box(tx - tw / 2 - 0.03, 0, th * 0.6, 0.1, tw * 0.3, th * 0.28, DARKC)
    box(tx - tw / 2 - 0.03, 0, 1.0, 0.1, tw * 0.5, 4.0, DARKC)
    set_slot(2)
    z = box(tx, 0, z, tw + 0.6, tw + 0.6, 0.5, tone(TRIM, 0.02))
    sh = spire or (th * 1.5 if style == "gothic" else th * 0.9)
    set_slot(0)
    if style == "gothic":
        z2 = frustum(tx, 0, z, tw * 0.5, tw * 0.5, tw * 0.28, tw * 0.28, sh * 0.62, tone(wall, 0.02), n=8)
        frustum(tx, 0, z2, tw * 0.28, tw * 0.28, 0.04, 0.04, sh * 0.38, tone(wall, 0.02), n=8)
    else:
        z2 = frustum(tx, 0, z, tw * 0.5, tw * 0.5, tw * 0.45, tw * 0.45, sh * 0.35, tone(wall, 0.02), n=8)
        z3 = dome(tx, 0, z2, tw * 0.45, tone(wall, 0.02), rings=4, n=8)
        frustum(tx, 0, z3, tw * 0.1, tw * 0.1, 0.03, 0.03, sh * 0.35, tone(TRIM, 0.02), n=6)
        set_slot(2)
        for sy in (-1, 1):
            for i in range(2):
                column(tx + tw / 2 + 1.0, sy * (tw * 0.5 - i * tw * 0.33), 0.0, 0.3, wall_h * 0.8, tone(TRIM, 0.02))
        box(tx + tw / 2 + 1.0, 0, wall_h * 0.8, 2.2, tw * 1.1, 0.5, tone(TRIM, 0.02))
