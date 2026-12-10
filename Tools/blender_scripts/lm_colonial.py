"""Chennai colonial and Indo-Saracenic public buildings (Fort St. George, High Court, Ripon Building, museums, Chepauk Palace).
Stylised DESIGNED models fitted to the real OSM footprint. Slots: 0 wall (ochre or whitewash, set per model), 1 dark openings, 2 white trim.
Styles: georgian | indo | ripon | gate."""
from lm_common import box, frustum, column, dome, gable, set_slot, tone, GRANITE

DARKC = (0.08, 0.07, 0.07)
TRIM = (0.66, 0.64, 0.60)
WALL = (0.55, 0.40, 0.28)


def verandah(L, W, z0, floors, fh, step):
    """Column verandah along both long sides: slim columns, balcony slab, dark window bays behind."""
    n = max(2, int(L / step))
    xs = [-L / 2 + (i + 0.5) * L / n for i in range(n)]
    for f in range(floors):
        zf = z0 + f * fh
        for sy in (-1, 1):
            yo = sy * (W / 2 + 1.1)
            set_slot(2)
            for x in xs:
                column(x, yo, zf, 0.2, fh - 0.4, tone(TRIM, 0.03))
            box(0, yo, zf + fh - 0.4, L + 0.6, 0.9, 0.4, tone(TRIM, 0.03))
            set_slot(1)
            for x in xs:
                box(x, sy * (W / 2 + 0.03), zf + 0.6, step * 0.42, 0.08, fh * 0.62, DARKC)
    return z0 + floors * fh


def chhatri(cx, cy, z0, s, wall):
    set_slot(2)
    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        column(cx + dx * s * 0.4, cy + dy * s * 0.4, z0, s * 0.07, s * 0.55, tone(TRIM, 0.02))
    z = box(cx, cy, z0 + s * 0.55, s, s, s * 0.1, tone(TRIM, 0.02))
    set_slot(0)
    dome(cx, cy, z, s * 0.52, tone(wall, 0.03), rings=3, n=8)


def build(L, W, H=None, style="georgian", floors=2, wall=WALL):
    fh = 4.8 if style != "ripon" else 5.2
    set_slot(0)
    box(0, 0, -0.9, L, W, 1.5, tone(GRANITE[0], 0.03))
    z = box(0, 0, 0.6, L, W, floors * fh - 0.6, tone(wall, 0.03))
    set_slot(2)
    box(0, 0, z - 0.2, L + 0.5, W + 0.5, 0.4, tone(TRIM, 0.03))
    box(0, 0, z + 0.2, L, W, 0.9, tone(TRIM, 0.03))
    top = z + 1.1
    verandah(L - 1.0, W, 0.6, floors, fh, step=3.2 if L > 25 else 2.8)
    if style == "georgian":
        set_slot(0)
        gable(0, 0, top, L * 0.55, W * 0.7, min(W * 0.28, 3.0), tone(wall, 0.03))
        set_slot(2)
        c = box(0, 0, top + 2.0, 3.0, 3.0, 2.0, tone(TRIM, 0.03))
        set_slot(0)
        dome(0, 0, c, 1.6, tone(wall, 0.03), rings=3, n=8)
    elif style == "indo":
        for sx in (-1, 1):
            for sy in (-1, 1):
                chhatri(sx * (L / 2 - 2.0), sy * (W / 2 - 2.0), top, min(3.6, W * 0.2), wall)
        k_n = max(2, int(L // 18))
        for k in range(1, k_n):
            for sy in (-1, 1):
                chhatri(-L / 2 + k * L / k_n, sy * (W / 2 - 1.6), top, 2.6, wall)
        set_slot(2)
        dr = min(W * 0.3, 7.0)
        d = frustum(0, 0, top, dr, dr, dr * 0.9, dr * 0.9, dr * 0.7, tone(TRIM, 0.03), n=12)
        set_slot(0)
        zt = dome(0, 0, d, dr * 0.9, tone(wall, 0.03), rings=5, n=12)
        set_slot(2)
        frustum(0, 0, zt, dr * 0.12, dr * 0.12, 0.03, 0.03, dr * 0.5, tone(TRIM, 0.02), n=8)
    elif style == "ripon":
        tw = min(W * 0.42, 8.0)
        set_slot(0)
        z2 = box(0, 0, top - 1.1, tw, tw, 20.0, tone(wall, 0.02))
        set_slot(1)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            box(dx * (tw / 2 + 0.03), dy * (tw / 2 + 0.03), z2 - 6.5, 0.1 if dx else tw * 0.55, 0.1 if dy else tw * 0.55, tw * 0.55, DARKC)
        set_slot(2)
        z3 = box(0, 0, z2, tw + 0.8, tw + 0.8, 0.5, tone(TRIM, 0.02))
        z3 = box(0, 0, z3, tw * 0.8, tw * 0.8, 1.8, tone(TRIM, 0.02))
        set_slot(0)
        z4 = dome(0, 0, z3, tw * 0.42, tone(wall, 0.02), rings=4, n=12)
        set_slot(2)
        frustum(0, 0, z4, 0.12, 0.12, 0.03, 0.03, 2.0, tone(TRIM, 0.02), n=6)
        for sx in (-1, 1):
            chhatri(sx * (L / 2 - 2.2), 0, top, min(3.4, W * 0.2), wall)
    elif style == "gate":
        set_slot(1)
        for sy in (-1, 1):
            box(0, sy * (W / 2 + 0.05), 0.5, min(6.0, L * 0.18), 0.2, 6.2, DARKC)
        set_slot(2)
        n = int(L / 1.4)
        for i in range(n):
            for sy in (-1, 1):
                box(-L / 2 + (i + 0.5) * L / n, sy * (W / 2 - 0.3), top, 0.6, 0.6, 0.9, tone(TRIM, 0.03))
        for sx in (-1, 1):
            for sy in (-1, 1):
                z = frustum(sx * (L / 2 - 1.6), sy * (W / 2 - 1.6), top, 1.6, 1.6, 1.3, 1.3, 3.6, tone(TRIM, 0.03), n=8)
                set_slot(0)
                dome(sx * (L / 2 - 1.6), sy * (W / 2 - 1.6), z, 1.3, tone(wall, 0.03), rings=3, n=8)
                set_slot(2)
