"""Second import step, run in the editor with a real GPU (see import.ps1).

The import commandlet runs with -nullrhi (commandlet rendering crashed intermittently in the landscape path).
Without a GPU the landscape's edit layers are never merged, so its rendered heightmap stays empty (-256 m)
even though collision is correct. Here we load the map, force the edit-layer merge, wait until every
landscape proxy has real bounds, save, and quit. Writes a JSON report to PROJECTA_REPORT.
"""
import json
import os
import time

import unreal

REPORT = os.environ.get("PROJECTA_REPORT", "")
TIMEOUT_S = 900
EMPTY_TOP_CM = -20000  # an unmerged proxy's bounds top out around -25500 cm

state = {"stage": "load", "t0": time.time()}
report = {"ok": False}


def log(msg):
    unreal.log("[ProjectAFinalize] " + msg)


def proxies(world):
    return [a for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.LandscapeProxy)
            if a.get_class().get_name() != "Landscape"]


def finish(ok):
    state["done"] = True
    report["ok"] = ok
    report["seconds"] = round(time.time() - state["t0"], 1)
    if REPORT:
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
    unreal.unregister_slate_post_tick_callback(handle)
    unreal.SystemLibrary.quit_editor()


def tick(dt):
    # Saving and loading pump Slate, which calls this again: never re-enter, and stop after finishing.
    if state.get("busy") or state.get("done"):
        return
    state["busy"] = True
    try:
        _tick()
    except Exception as ex:
        log(f"exception: {ex!r}")
        report["error"] = repr(ex)
        finish(False)
    finally:
        state["busy"] = False


def _tick():
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    if world is None:
        return
    if time.time() - state["t0"] > TIMEOUT_S:
        log("timeout")
        finish(False)
        return
    if state["stage"] == "load":
        descs = unreal.WorldPartitionBlueprintLibrary.get_actor_descs()
        unreal.WorldPartitionBlueprintLibrary.load_actors([d.guid for d in descs])
        state["stage"] = "update"
        state["t"] = time.time()
        return
    if state["stage"] == "update" and time.time() - state["t"] > 10:
        lands = [a for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Landscape)]
        for land in lands:
            land.force_layers_full_update()
        log(f"forced edit-layer update on {len(lands)} landscape(s), {len(proxies(world))} proxies")
        state["stage"] = "wait"
        state["t"] = time.time()
        return
    if state["stage"] == "wait":
        if time.time() - state["t"] < 5:
            return
        ps = proxies(world)
        empty = [p for p in ps if sum(p.get_actor_bounds(False)[i].z * s for i, s in ((0, 1), (1, 1))) < EMPTY_TOP_CM]
        if empty and time.time() - state["t"] < 300:
            return
        report["proxies"] = len(ps)
        report["still_empty"] = len(empty)
        if empty:
            log(f"{len(empty)} of {len(ps)} proxies still have empty heightmaps")
            finish(False)
            return
        log(f"all {len(ps)} proxies merged in {time.time() - state['t']:.0f}s")
        # Automatic edit-layer merges don't dirty packages, so mark every landscape actor modified and save its
        # (external, one-file-per-actor) package explicitly.
        pkgs = []
        for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.LandscapeProxy):
            a.modify()
            pkgs.append(a.get_package())
        saved = unreal.EditorLoadingAndSavingUtils.save_packages(pkgs, False)
        log(f"saved {len(pkgs)} landscape packages: {saved}")
        saved = saved and unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        log(f"saved dirty packages: {saved}")
        report["saved"] = bool(saved)
        finish(bool(saved))


handle = unreal.register_slate_post_tick_callback(tick)
