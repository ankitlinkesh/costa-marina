"""Krishna's Butterball: a huge smooth granite boulder balanced on a sloping rock. Stylised DESIGNED model: a lumpy sphere fitted to the
real footprint and the OSM height, resting on a low rock slab."""
import math

from lm_common import box, tone, verts, add_face, GRANITE


def build(L, W, H=None):
    H = H or 6.0
    R = min(L, W) * 0.46
    box(0, 0, -0.9, L * 0.95, W * 0.95, 1.0, tone(GRANITE[1], 0.05))
    n_lat, n_lon = 14, 24
    z_c = H * 0.5 + 0.1
    base = len(verts)
    for i in range(n_lat + 1):
        th = math.pi * i / n_lat
        for j in range(n_lon):
            ph = 2 * math.pi * j / n_lon
            rr = R * (1 + 0.07 * math.sin(3 * ph + 1.0) * math.sin(2 * th) + 0.04 * math.sin(5 * ph + 3 * th))
            x, y = rr * math.sin(th) * math.cos(ph), rr * math.sin(th) * math.sin(ph)
            z = z_c + (H * 0.5) * math.cos(th) * (1 + 0.03 * math.sin(4 * ph))
            verts.append((x, y, max(z, 0.0)))
    for i in range(n_lat):
        for j in range(n_lon):
            a, b = base + i * n_lon + j, base + i * n_lon + (j + 1) % n_lon
            c, d = base + (i + 1) * n_lon + (j + 1) % n_lon, base + (i + 1) * n_lon + j
            add_face([a, d, c, b], tone(GRANITE[2], 0.03))
