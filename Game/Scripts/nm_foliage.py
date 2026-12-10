"""Step 4 foliage pass on the existing /Game/NapierMarina (import_napier_slice.py does the wind part on every import; this script brings an
existing project up to date and places the grass, which the importer does not touch). Run through nm_foliage.ps1. Idempotent.

1. Wind: M_NM_Masked / M_NM_Unique get the WPO sway (imp.wind_ready), the material instances of every foliage prop in the export manifests
   (imp.FOLIAGE: trees, palms, shrubs, weeds, grass) switch it on (imp.wind_prop), their instanced components get a WPO disable distance.
2. Grass: clumps from Art/NapierMarina/data/grass_points.json (scripts/grass_plan.py, fixed seed) dropped onto the terrain with a line trace;
   kept only where the first hit is an NM_TERRAIN tile with a gentle slope (never on roads, footpaths, buildings, landmarks or water).
   Meshes SM_NM_GrassClump_0..2 (scripts/grass_clump.py, designed blades, non-Nanite) in /Game/NapierMarina/Shared/Grass, one actor
   NM_Grass (tag NM_GRASS) with one HISM per clump variant: culled at 40-55 m, no shadows, not in ray tracing, swaying (M_NM_Masked Wind).
"""
import json
import os
import sys
import time

import unreal

os.environ["PROJECTA_NM_LIB"] = "1"
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
except NameError:
    sys.path.insert(0, os.path.join(unreal.Paths.project_dir(), "Scripts"))
import import_napier_slice as imp

TAG = "NM_GRASS"
DEST = imp.SHARED + "/Grass"
GRASS_SRC = os.path.join(imp.ART, "export", "_shared", "grass")
EXPORTS = os.path.join(imp.ART, "export")
CULL_CM = (4000.0, 5500.0)
# per variant: Tint on the blade gradient (lush / mid / dry)
TINTS = ((0.80, 1.0, 0.72), (1.0, 1.0, 0.9), (1.18, 1.08, 0.78))


def wind_existing():
    imp.master("M_NM_Masked", False, True)
    imp.master("M_NM_Unique", False)
    n_props = n_comp = 0
    heights = {}
    for d in sorted(os.listdir(EXPORTS)):
        mf = os.path.join(EXPORTS, d, "manifest.json")
        if not os.path.isfile(mf):
            continue
        man = json.load(open(mf, encoding="utf-8"))
        if "element" not in man:                         # 05_landmarks has its own manifest format and no props
            continue
        el = imp.element_name(man)
        for pr in man.get("props", []):
            if not imp.FOLIAGE.search(pr["name"]):
                continue
            path = f"{imp.ROOT}/{el}/Props/{pr['name']}"
            if not imp.EAL.does_asset_exist(path):
                imp.warn("no prop asset " + path)
                continue
            sm = imp.EAL.load_asset(path)
            amp = imp.wind_prop(sm, pr)
            heights[pr["name"] + "_Instances"] = imp.foliage_height_m(sm, pr)
            n_props += 1
            imp.log(f"wind on {pr['name']}: height {heights[pr['name'] + '_Instances']:.1f} m, amplitude {amp:.1f} cm")
    for a in imp.all_actors():
        h = heights.get(a.get_actor_label())
        if h is None:
            continue
        for c in a.get_components_by_class(unreal.InstancedStaticMeshComponent):
            imp.wind_component(c, h)
            n_comp += 1
    imp.log(f"wind: {n_props} foliage props, {n_comp} instanced components")
    return n_props, n_comp


def grass_assets():
    tex = imp.texture(os.path.join(imp.ART, "export", "_shared", "textures"), "T_NM_GrassBlade.png", imp.SHARED + "/Textures")
    masked = imp.master("M_NM_Masked", False, True)
    meshes = []
    for k, tint in enumerate(TINTS):
        mi = imp.make_mi(DEST, f"MI_NM_GrassClump_{k}", masked, {"BC": tex, "Tint": unreal.LinearColor(*tint, 1.0), "Metallic": 0.0})
        imp.wind_mi(mi, 34.0, 4.0)                       # local top of the clump ~34 cm, tips move ~4 cm
        sm = imp.import_mesh(GRASS_SRC, f"SM_NM_GrassClump_{k}.fbx", DEST, f"SM_NM_GrassClump_{k}")
        ns = sm.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", False)         # small, culled at 55 m: a plain HISM is cheaper than Nanite masked + WPO
        sm.set_editor_property("nanite_settings", ns)
        sm.set_material(0, mi)
        imp.EAL.save_loaded_asset(sm)
        ext = sm.get_bounds().box_extent
        assert 15 < ext.x < 60 and 4 < ext.z < 25, f"grass clump {k}: unexpected size {ext} (cm)"
        meshes.append(sm)
    return meshes


def add_hism(a, sm):
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    root = sds.k2_gather_subobject_data_for_instance(a)[0]
    h, why = sds.add_new_subobject(unreal.AddNewSubobjectParams(parent_handle=root, new_class=unreal.HierarchicalInstancedStaticMeshComponent,
                                                                blueprint_context=None))
    c = unreal.SubobjectDataBlueprintFunctionLibrary.get_object(unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h))
    if c is None:
        raise RuntimeError(f"could not add HISM: {why}")
    c.set_static_mesh(sm)
    c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
    c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    c.set_editor_property("instance_start_cull_distance", CULL_CM[0])
    c.set_editor_property("instance_end_cull_distance", CULL_CM[1])
    c.set_editor_property("cast_shadow", False)
    c.set_editor_property("visible_in_ray_tracing", False)
    c.set_editor_property("affect_distance_field_lighting", False)
    c.set_editor_property("evaluate_world_position_offset", True)
    c.set_editor_property("world_position_offset_disable_distance", int(CULL_CM[1]))
    return c


def place_grass(meshes):
    plan = json.load(open(os.path.join(imp.ART, "data", "grass_points.json"), encoding="utf-8"))
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    gone = 0
    for a in imp.all_actors():
        if imp.tagged(a, TAG):
            sub.destroy_actor(a)
            gone += 1
    world = unreal.EditorLevelLibrary.get_editor_world()
    terrain = {}                                          # actor name -> tagged NM_TERRAIN
    tf = [[] for _ in meshes]
    why = {"miss": 0, "not_terrain": 0, "steep": 0}
    t0 = time.time()
    for x, y, z, yaw, sc, v in plan["points"]:
        p = imp.ue_loc((x, y, z))
        hit = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(p.x, p.y, p.z + 2000.0), unreal.Vector(p.x, p.y, p.z - 1000.0),
                                                     unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
        if hit is None:
            why["miss"] += 1
            continue
        t = hit.to_tuple()
        actor, loc, nrm = t[9], t[5], t[7]
        if actor is None:
            why["not_terrain"] += 1
            continue
        key = actor.get_name()
        if key not in terrain:
            terrain[key] = imp.tagged(actor, "NM_TERRAIN")
        if not terrain[key]:
            why["not_terrain"] += 1
            continue
        if nrm.z < 0.85:
            why["steep"] += 1
            continue
        tf[v].append(unreal.Transform(unreal.Vector(loc.x, loc.y, loc.z - 1.5), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw),
                                      unreal.Vector(sc, sc, sc)))
    imp.log(f"grass traces: {len(plan['points'])} points in {time.time() - t0:.0f} s, kept {sum(map(len, tf))}, rejected {why}")
    a = imp.spawn(unreal.Actor, unreal.Vector(0, 0, 0), unreal.Rotator(roll=0.0, pitch=0.0, yaw=0.0), "NM_Grass", TAG, "Grass")
    n = 0
    for sm, inst in zip(meshes, tf):
        c = add_hism(a, sm)
        for k in range(0, len(inst), 5000):
            c.add_instances(inst[k:k + 5000], False, False)
        if c.get_instance_count() != len(inst):
            imp.warn(f"{sm.get_name()}: {c.get_instance_count()} instances placed, wanted {len(inst)}")
        n += c.get_instance_count()
    imp.log(f"grass: removed {gone} old actor(s), placed {n} clumps in {len(meshes)} HISM (tag {TAG})")
    return n


def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not les.load_level(imp.LEVEL):
        raise RuntimeError("could not open " + imp.LEVEL)
    wind_existing()
    n = place_grass(grass_assets())
    ok = les.save_current_level() and unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    left = sum(1 for a in imp.all_actors() if imp.tagged(a, TAG))
    unreal.log(f"[ProjectANM] foliage done: {n} grass clumps, {left} NM_GRASS actor(s), saved={ok}; warnings: {imp.report['warnings']}")


def tick(dt):                                       # as nm_road_decals.py: run from the first editor tick, then quit
    unreal.unregister_slate_post_tick_callback(handle)
    try:
        main()
    except Exception as ex:
        import traceback
        unreal.log_error("[ProjectANM] foliage failed: " + repr(ex) + " | " + traceback.format_exc().replace("\n", " | "))
    unreal.SystemLibrary.quit_editor()


handle = unreal.register_slate_post_tick_callback(tick)
