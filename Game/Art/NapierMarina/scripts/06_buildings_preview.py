"""Render the dressed scene (trees, lamps, parked bikes) with the redesigned buildings, without touching the real files.

blend_preview/ holds hard links to blend/*.blend (same folder depth, so every relative path works) in which 06_buildings.blend
is the file to look at; 06_buildings_preview.ps1 makes it.  Nothing is saved.

    blender -b blend_preview/07_dressing.blend --python 06_buildings_preview.py -- <tag> [cameras...] [--res WxH] [--samples N]
"""
import os
import runpy
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
# Wallajah Road, west of the junction (road surface about 5.1 m above sea level): eye, target, lens
for name, eye, tgt, lens in (("CAM_s1_street", (160, 217.5, 7.2), (95, 229, 11), 24), ("CAM_s2_north_side", (134, 207, 6.8), (112, 236, 12), 22),
                             ("CAM_s3_south_side", (106, 226, 6.6), (124, 199, 12), 22), ("CAM_s4_shops", (148, 221, 6.8), (132, 229, 7.0), 26),
                             ("CAM_s5_above", (172, 214, 27), (105, 222, 6), 26),
                             # family houses, campus blocks, colonial block
                             ("CAM_t1_houses", (244.6, 153.3, 7.4), (229.7, 154.2, 9.4), 22), ("CAM_t2_houses", (1058.4, 884.8, 7.2), (1068.4, 873.8, 9), 22),
                             ("CAM_t3_campus", (934.1, 806.1, 7.2), (925.1, 782.5, 10), 22), ("CAM_t4_colonial", (338, 321, 7.0), (352, 308, 10), 20)):
    cd = bpy.data.cameras.new(name)
    cd.lens, cd.clip_start, cd.clip_end = lens, 0.05, 20000
    ob = bpy.data.objects.new(name, cd)
    ob.location = eye
    ob.rotation_euler = (Vector(tgt) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(ob)
bpy.context.scene.view_settings.exposure += 0.8          # the element-6 setting is a dark late-morning grade
runpy.run_path(os.path.join(HERE, "06_buildings_render.py"), run_name="__main__")