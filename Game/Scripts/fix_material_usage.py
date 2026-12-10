# Sets the Nanite usage flag on the generated materials that Nanite meshes use, recompiles and saves them.
# Without it Unreal draws those meshes with the default material and recompiles the material on every launch.
import unreal

for path in ("/Game/Generated/Materials/M_Building", "/Game/Generated/Materials/M_Road", "/Game/Generated/Materials/M_Foliage"):
    m = unreal.EditorAssetLibrary.load_asset(path)
    if m is None:
        unreal.log_warning(f"[ProjectAUsage] {path}: not found")
        continue
    before = m.get_editor_property("used_with_nanite")
    if not before:
        m.set_editor_property("used_with_nanite", True)
        unreal.MaterialEditingLibrary.recompile_material(m)
    saved = unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
    unreal.log(f"[ProjectAUsage] {path}: used_with_nanite {before} -> True, saved {saved}")
unreal.SystemLibrary.quit_editor()
