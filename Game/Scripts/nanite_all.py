import unreal
EAL=unreal.EditorAssetLibrary; MEL=unreal.MaterialEditingLibrary
n_sm=n_tex=0; masters=set()
for p in EAL.list_assets("/Game/NapierMarina", recursive=True):
    a=EAL.find_asset_data(p); cls=str(a.asset_class_path.asset_name)
    if cls=="Material":
        m=EAL.load_asset(p); ch=False
        if not m.get_editor_property("used_with_nanite"): m.set_editor_property("used_with_nanite",True); ch=True
        if m.get_name() in ("M_NM_Tiled","M_NM_TiledPaint") and not m.get_editor_property("two_sided"): m.set_editor_property("two_sided",True); ch=True
        if ch: MEL.recompile_material(m); EAL.save_loaded_asset(m); masters.add(m.get_name())
    elif cls=="Texture2D" and "/Terrain/" in p:
        t=EAL.load_asset(p)
        if t.get_editor_property("max_texture_size")!=1024: t.set_editor_property("max_texture_size",1024); EAL.save_loaded_asset(t); n_tex+=1
for p in EAL.list_assets("/Game/NapierMarina", recursive=True):
    a=EAL.find_asset_data(p)
    if str(a.asset_class_path.asset_name)!="StaticMesh": continue
    sm=EAL.load_asset(p); ns=sm.get_editor_property("nanite_settings")
    if not ns.get_editor_property("enabled"):
        ns.set_editor_property("enabled",True); sm.set_editor_property("nanite_settings",ns); EAL.save_loaded_asset(sm); n_sm+=1
        if n_sm%25==0: unreal.log(f"[NANITE] {n_sm} meshes"); unreal.SystemLibrary.collect_garbage()
unreal.log(f"[NANITE] done meshes={n_sm} textures={n_tex} masters={sorted(masters)}")
unreal.SystemLibrary.quit_editor()
