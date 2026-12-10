"""Pallava ratha-style monolithic shrine (Mahabalipuram Pancha Rathas, Old Lighthouse temple): a stepped pyramidal vimana carved from one rock.
Stylised DESIGNED model fitted to the real footprint."""
from lm_common import box, tower, tone, rng, GRANITE


def build(L, W, H=None):
    base = min(L, W) * 0.78
    u = min(1.0, base / 8.8)
    box(0, 0, -0.9, L, W, 0.9, tone(rng.choice(GRANITE), 0.05))          # the rock the shrine is cut from
    tiers = 3 if base > 5.5 else 2
    tower(0, 0, 0.0, base, tiers=tiers, tier_h=base * 0.17 + 0.25, wall_h=base * 0.38, door_side=1, u=u)
