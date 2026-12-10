"""Project A - Napier-Marina: small shared textures the Unreal importer (Game/Scripts/import_napier_slice.py) needs, written to export/_shared/textures.
    python scripts/nm_shared_textures.py        (system Python with numpy + Pillow; deterministic, seed fixed)
T_NM_MacroNoise_R.png  512x512 seamless low-frequency noise, three independent channels (R, G: macro colour at two scales, B: anti-tiling blend mask).
                       Periodic by construction (filtered in the frequency domain), mean 0.5. '_R' suffix: the importer imports it linear / masks.
T_NM_White_R.png       8x8 linear white: default roughness of the tiled masters (an sRGB default fails the Masks sampler)
T_NM_Glass_R.png       8x8 roughness 0.06 for flat-colour glass slots of props (prop slots carry no roughness of their own).
"""
import os

import numpy as np
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "export", "_shared", "textures")
N = 512


def periodic_noise(rng, fmin, fmax):
    """band-limited 1/f noise, wraps seamlessly; mean 0.5, std ~0.17"""
    f = np.fft.fftfreq(N) * N
    fr = np.maximum(np.hypot(f[:, None], f[None, :]), 1e-6)
    amp = fr ** -1.0 * np.exp(-(fr / fmax) ** 2) * (1 - np.exp(-(fr / fmin) ** 2))
    a = np.fft.ifft2(np.fft.fft2(rng.standard_normal((N, N))) * amp).real
    return np.clip(0.5 + (a - a.mean()) / a.std() * 0.17, 0, 1)


rng = np.random.default_rng(20261208)
rgb = np.stack([periodic_noise(rng, 1.5, 10), periodic_noise(rng, 1.5, 10), periodic_noise(rng, 2, 8)], -1)
assert np.abs(rgb[0] - rgb[-1]).max() < 0.05 and np.abs(rgb[:, 0] - rgb[:, -1]).max() < 0.05, "noise does not wrap"
os.makedirs(OUT, exist_ok=True)
Image.fromarray((rgb * 255 + 0.5).astype(np.uint8), "RGB").save(os.path.join(OUT, "T_NM_MacroNoise_R.png"))
Image.fromarray(np.full((8, 8, 3), 255, np.uint8), "RGB").save(os.path.join(OUT, "T_NM_White_R.png"))
Image.fromarray(np.full((8, 8, 3), round(0.06 * 255), np.uint8), "RGB").save(os.path.join(OUT, "T_NM_Glass_R.png"))
print("wrote", OUT, "noise mean", rgb.mean((0, 1)).round(3), "std", rgb.std((0, 1)).round(3))
