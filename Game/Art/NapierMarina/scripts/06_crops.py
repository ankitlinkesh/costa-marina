"""100 % crops (no scaling) from the final element-6 / element-7 renders, for checking detail at full resolution.

Run (system Python with Pillow): python -I scripts/06_crops.py 06_buildings r2,r1
                                 python -I scripts/06_crops.py 07_dressing r2,r1
Takes each camera from the first tag that has it; writes renders/<element>/final_crop100_<name>.png (960 x 540 windows).
"""
import os
import sys

from PIL import Image

elem = sys.argv[1]
tags = (sys.argv[2] if len(sys.argv) > 2 else "r1").split(",")
R = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "renders", elem))
CROPS = {
    "06_buildings": {
        "shopfront_signs": ("CAM_e_shopfront_closeup", 480, 0),
        "shopfront_interior": ("CAM_e_shopfront_closeup", 300, 400),
        "facade_grilles_chajjas": ("CAM_f_facade_detail", 480, 270),
        "wallajah_row": ("CAM_b_wallajah_junction", 960, 200),
        "side_street": ("CAM_c_side_street", 700, 250),
        "rooftops_tanks": ("CAM_g_rooftops", 480, 400),
        "colonial_arcade": ("CAM_h_colonial", 480, 400),
    },
    "07_dressing": {
        "scooter_clutter": ("CAM_l_shop_clutter", 480, 300),
        "pole_cables": ("CAM_m_pole_cables", 480, 100),
        "street_tree_guard": ("CAM_n_street_tree", 480, 400),
        "bus_shelter": ("CAM_o_bus_shelter", 300, 300),
        "median_planting": ("CAM_q_median_planting", 480, 400),
        "promenade_bench": ("CAM_k_promenade_furniture", 480, 400),
        "wallajah_trees_lamps": ("CAM_b_wallajah_junction", 960, 150),
        "night_lamps": ("CAM_p_night_wallajah", 960, 200),
    },
}[elem]
for name, (cam, x, y) in CROPS.items():
    srcs = [os.path.join(R, f"{t}_{cam}.png") for t in tags if os.path.exists(os.path.join(R, f"{t}_{cam}.png"))]
    if not srcs:
        print("missing", cam)
        continue
    im = Image.open(srcs[0])
    im.crop((x, y, x + 960, y + 540)).save(os.path.join(R, f"final_crop100_{name}.png"))
    print("wrote", name, "from", os.path.basename(srcs[0]))
