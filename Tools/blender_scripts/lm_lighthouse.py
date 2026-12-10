"""Mahabalipuram Lighthouse: a tall tapered whitewashed tower with a gallery, glazed lantern room and dome. Stylised DESIGNED model fitted to the
real footprint and the OSM height. Slots: 0 stone, 1 whitewash, 2 dark glass/ironwork."""
import math

from lm_common import box, frustum, set_slot, tone, GRANITE, PALE


def build(L, W, H=None):
    H = H or 25.0
    r = min(L, W) * 0.42
    set_slot(0)
    z = box(0, 0, -0.8, r * 2.7, r * 2.7, 1.8, tone(GRANITE[0], 0.03))                        # square stone base
    z = frustum(0, 0, z, r * 1.25, r * 1.25, r * 1.1, r * 1.1, 0.8, tone(PALE, 0.03), n=16)
    shaft_h = H - 2.0 - 3.6 - 2.2 - 0.9
    set_slot(1)
    zs = z
    for k in range(4):                                                                         # tapered shaft in four whitewashed sections
        f0, f1 = 1.0 - 0.07 * k, 1.0 - 0.07 * (k + 1)
        zs = frustum(0, 0, zs, r * f0, r * f0, r * f1, r * f1, shaft_h / 4, (0.62, 0.60, 0.56), n=16)
    set_slot(0)
    zs = frustum(0, 0, zs, r * 1.45, r * 1.45, r * 1.3, r * 1.3, 0.35, tone(PALE, 0.03), n=16)  # gallery slab
    zs = frustum(0, 0, zs, r * 1.4, r * 1.4, r * 1.4, r * 1.4, 0.9, tone(GRANITE[1], 0.03), n=16)  # gallery parapet
    set_slot(2)
    zs = frustum(0, 0, zs - 0.9 + 0.35, r * 0.78, r * 0.78, r * 0.78, r * 0.78, 3.6, (0.10, 0.10, 0.11), n=12)   # lantern room
    set_slot(0)
    zs = frustum(0, 0, zs, r * 0.95, r * 0.95, r * 0.18, r * 0.18, 2.0, tone(GRANITE[0], 0.03), n=12)           # dome
    set_slot(2)
    frustum(0, 0, zs, r * 0.12, r * 0.12, 0.03, 0.03, 1.2, (0.10, 0.10, 0.11), n=8)
