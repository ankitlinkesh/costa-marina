"""Patch the HLSL of an imported generated material in place (no world re-import), recompile and save.
The Custom node is the one feeding Base Color; each (old, new) pair must occur in its code exactly once.
Env: PROJECTA_MATERIAL (asset path, e.g. /Game/Generated/Materials/M_Building), PROJECTA_PATCH (JSON [[old, new], ...]),
PROJECTA_REPORT. Run through UnrealEditor-Cmd -ExecCmds="py <this script>" (see patch_material.ps1)."""
import json
import os

import unreal

PATH = os.environ["PROJECTA_MATERIAL"]
PAIRS = json.load(open(os.environ["PROJECTA_PATCH"], encoding="utf-8"))
REPORT = os.environ.get("PROJECTA_REPORT", "")
MEL = unreal.MaterialEditingLibrary
res = {"ok": False, "material": PATH, "applied": 0, "missing": []}
m = unreal.EditorAssetLibrary.load_asset(PATH)
node = MEL.get_material_property_input_node(m, unreal.MaterialProperty.MP_BASE_COLOR) if m else None
if isinstance(node, unreal.MaterialExpressionCustom):
    code = node.get_editor_property("code")
    for old, new in PAIRS:
        if code.count(old) == 1:
            code = code.replace(old, new)
            res["applied"] += 1
        elif new in code:
            res["applied"] += 1          # already patched
        else:
            res["missing"].append(old[:60])
    if not res["missing"]:
        node.set_editor_property("code", code)
        MEL.recompile_material(m)
        res["ok"] = bool(unreal.EditorAssetLibrary.save_loaded_asset(m))
else:
    res["missing"].append("no Custom node on Base Color")
unreal.log("[ProjectAPatch] " + json.dumps(res))
if REPORT:
    json.dump(res, open(REPORT, "w"))
unreal.SystemLibrary.quit_editor()
