"""Step 3: apply Art/NapierMarina/data/cc0_surfaces.json to the material instances already in /Game/NapierMarina, without re-importing meshes
(import_napier_slice.py applies the same mapping on every import). Also rebuilds tiled masters older than AntiTile4 in place and refreshes their
instances (stale cached parameters otherwise, see nm_mi_refresh.py). Run through nm_surfaces.ps1."""
import os
import sys

import unreal

os.environ["PROJECTA_NM_LIB"] = "1"
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
except NameError:
    sys.path.insert(0, os.path.join(unreal.Paths.project_dir(), "Scripts"))
import import_napier_slice as imp

masters = {"M_NM_Tiled": imp.master("M_NM_Tiled", True), "M_NM_TiledPaint": imp.master("M_NM_TiledPaint", True, vcolor=True)}
n_map = n_ref = 0
for path in imp.EAL.list_assets(imp.ROOT, recursive=True, include_folder=False):
    ad = imp.EAL.find_asset_data(path)
    if str(ad.asset_class_path.asset_name) != "MaterialInstanceConstant":
        continue
    mi = imp.EAL.load_asset(path)
    par = mi.get_editor_property("parent")
    parent, p = imp.cc0(mi.get_name(), par, {})
    if p:
        imp.make_mi(str(ad.package_path), mi.get_name(), parent, p)
        n_map += 1
    elif par is not None and par.get_name() in masters:
        imp.MEL.set_material_instance_parent(mi, par)
        imp.MEL.update_material_instance(mi)
        imp.EAL.save_loaded_asset(mi)
    else:
        continue
    n_ref += 1
    if n_ref % 100 == 0:
        unreal.SystemLibrary.collect_garbage()
unreal.log(f"[ProjectANM] cc0 applied to {n_map} material instances, {n_ref} refreshed; warnings: {imp.report['warnings']}")
unreal.SystemLibrary.quit_editor()
