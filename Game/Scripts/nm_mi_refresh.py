"""one-off: material instances of masters rebuilt in place (import_napier_slice.master) keep stale cached parameters until refreshed"""
import unreal
EAL, MEL = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
MASTERS = {"M_NM_Tiled", "M_NM_TiledPaint"}
n = 0
for p in EAL.list_assets("/Game/NapierMarina", recursive=True):
    if str(EAL.find_asset_data(p).asset_class_path.asset_name) != "MaterialInstanceConstant":
        continue
    mi = EAL.load_asset(p)
    par = mi.get_editor_property("parent")
    if par is None or par.get_name() not in MASTERS:
        continue
    if n < 3:
        bc = MEL.get_material_instance_texture_parameter_value(mi, "BC")
        unreal.log(f"[MIREFRESH] {mi.get_name()} BC={bc.get_name() if bc else None} overrides={len(mi.get_editor_property('texture_parameter_values'))}")
    MEL.set_material_instance_parent(mi, par)
    MEL.update_material_instance(mi)
    EAL.save_loaded_asset(mi)
    n += 1
    if n % 100 == 0:
        unreal.SystemLibrary.collect_garbage()
unreal.log(f"[MIREFRESH] done {n} instances")
unreal.SystemLibrary.quit_editor()
