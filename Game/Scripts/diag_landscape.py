"""Diagnostic: report landscape render bounds and available update methods, then quit."""
import time

import unreal

out = []
state = {"t0": time.time(), "stage": 0}


def tick(dt):
    if state["stage"] == 0:
        descs = unreal.WorldPartitionBlueprintLibrary.get_actor_descs()
        unreal.WorldPartitionBlueprintLibrary.load_actors([d.guid for d in descs])
        state["stage"] = 1
        state["t1"] = time.time()
        return
    if state["stage"] == 1 and time.time() - state["t1"] > 30:
        world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.LandscapeProxy)
        out.append(f"{len(actors)} landscape actors")
        for a in actors[:6]:
            origin, extent = a.get_actor_bounds(False)
            out.append(f"{a.get_class().get_name()} {a.get_actor_label()} z {origin.z - extent.z:.0f}..{origin.z + extent.z:.0f} cm")
        land = [a for a in actors if a.get_class().get_name() == "Landscape"]
        if land:
            names = [n for n in dir(land[0]) if any(k in n.lower() for k in ("layer", "update", "merge", "heightmap", "edit"))]
            out.append("methods: " + ", ".join(names))
        for line in out:
            unreal.log("[ProjectADiag] " + line)
        unreal.unregister_slate_post_tick_callback(handle)
        unreal.SystemLibrary.quit_editor()


handle = unreal.register_slate_post_tick_callback(tick)
