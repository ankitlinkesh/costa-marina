"""100 % crops (no scaling) from the final element-4 renders, for checking detail at full resolution.

Run (system Python with Pillow): python 04_beach_sea_crops.py r2,r1
Takes each camera from the first tag that has it; writes renders/04_beach_sea/final_crop100_<name>.png
"""
import os
import sys

from PIL import Image

tags = (sys.argv[1] if len(sys.argv) > 1 else "r2,r1").split(",")
R = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "renders", "04_beach_sea"))
# name: (camera, left, top) of a 960 x 540 window in the 1920 x 1080 frame
CROPS = {
    "swash_front": ("CAM_g_swash_closeup", 0, 540),
    "swash_shorebreak": ("CAM_b_swash_low", 960, 300),
    "hyacinth_mat": ("CAM_h_hyacinth_closeup", 640, 540),
    "wrack_line": ("CAM_i_wrack_closeup", 480, 540),
    "cooum_bank_litter": ("CAM_e_bank_waterline", 0, 450),
    "promenade_steps": ("CAM_j_promenade_steps", 480, 300),
}
for name, (cam, x, y) in CROPS.items():
    srcs = [os.path.join(R, f"{t}_{cam}.png") for t in tags if os.path.exists(os.path.join(R, f"{t}_{cam}.png"))]
    if not srcs:
        print("missing", cam)
        continue
    im = Image.open(srcs[0])
    im.crop((x, y, x + 960, y + 540)).save(os.path.join(R, f"final_crop100_{name}.png"))
    print("wrote", name, "from", os.path.basename(srcs[0]))
