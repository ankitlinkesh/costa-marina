import re, unreal
# one-off (2026-12-08): flat-colour glass slots of already imported props -> dark blue-grey, roughness 0.06 (import_napier_slice.py does this on import).
EAL=unreal.EditorAssetLibrary; MEL=unreal.MaterialEditingLibrary
if not EAL.does_asset_exist("/Game/NapierMarina/Shared/Textures/T_NM_Glass_R"):   # same import as the importer's texture() for a *_R png
    t=unreal.AssetImportTask(); t.filename=unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())+"Art/NapierMarina/export/_shared/textures/T_NM_Glass_R.png"
    t.destination_path="/Game/NapierMarina/Shared/Textures"; t.destination_name="T_NM_Glass_R"; t.automated=True; t.replace_existing=True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t]); tx=EAL.load_asset("/Game/NapierMarina/Shared/Textures/T_NM_Glass_R")
    tx.set_editor_property("compression_settings",unreal.TextureCompressionSettings.TC_MASKS); tx.set_editor_property("srgb",False); EAL.save_loaded_asset(tx)
r=EAL.load_asset("/Game/NapierMarina/Shared/Textures/T_NM_Glass_R"); white=EAL.load_asset("/Engine/EngineResources/WhiteSquareTexture"); done=[]
assert r is not None, "T_NM_Glass_R import failed"
for p in EAL.list_assets("/Game/NapierMarina", recursive=True):
    n=p.split(".")[-1]
    if not n.startswith("MI_NM_P_") or not re.search(r"glass|vidro|windscreen", n, re.I): continue
    mi=EAL.load_asset(p)
    if MEL.get_material_instance_texture_parameter_value(mi,"BC")!=white: continue      # textured glass (headlights) keeps its texture
    MEL.set_material_instance_vector_parameter_value(mi,"Tint",unreal.LinearColor(0.03,0.04,0.05,1.0))
    MEL.set_material_instance_texture_parameter_value(mi,"R",r); MEL.set_material_instance_scalar_parameter_value(mi,"Metallic",0.0)
    EAL.save_loaded_asset(mi); done.append(n)
unreal.log(f"[GLASSFIX] patched {done}")
unreal.SystemLibrary.quit_editor()
