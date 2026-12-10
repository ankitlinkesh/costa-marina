"""Verify an imported Project A world inside the editor (runs with real rendering).

Run through Game/Scripts/verify.ps1. Steps:
  1. load every World Partition actor of the startup map
  2. line-trace the terrain at sample points and compare with heights computed from the source heightmaps
  3. optionally take a screenshot from the spawn point (after shaders finish compiling), then quit

Inputs come from environment variables (paths are absolute):
  PROJECTA_EXPECT  JSON {name: {"xy_cm": [x, y], "z_cm": z}}
  PROJECTA_REPORT  output JSON report
  PROJECTA_SHOT    screenshot base name ("" to skip)
  PROJECTA_CAM     JSON camera list [{"name", "loc": [x,y,z], "rot": [pitch, yaw, roll]}]
"""
import json
import os
import time

import unreal

EXPECT = os.environ.get("PROJECTA_EXPECT", "")
REPORT = os.environ.get("PROJECTA_REPORT", "")
SHOT = os.environ.get("PROJECTA_SHOT", "")
CAMS = json.loads(os.environ.get("PROJECTA_CAM", "[]"))
TIMEOUT_S = float(os.environ.get("PROJECTA_TIMEOUT", "3600"))
PROBES = json.loads(os.environ.get("PROJECTA_PROBES", "[]"))  # [{"name", "xy_cm", "z_cm"}]: horizontal traces through tree trunks

report = {"ok": False, "steps": []}


def log(msg):
    unreal.log("[ProjectAVerify] " + msg)
    report["steps"].append(msg)


def save_report():
    if REPORT:
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)


def editor_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def load_all_actors(world):
    descs = unreal.WorldPartitionBlueprintLibrary.get_actor_descs() or []     # (none in a level without World Partition)
    guids = [d.guid for d in descs]
    unreal.WorldPartitionBlueprintLibrary.load_actors(guids)
    log(f"loaded {len(guids)} world partition actors")
    return len(guids)


def trace_terrain(world, xy):
    """All surfaces under a point, top-down: re-trace ignoring each blocking non-landscape actor (roads, buildings)."""
    start = unreal.Vector(xy[0], xy[1], 500000.0)
    end = unreal.Vector(xy[0], xy[1], -100000.0)
    ignore, out = [], []
    for _ in range(4):
        hits = unreal.SystemLibrary.line_trace_multi(world, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, ignore,
                                                     unreal.DrawDebugTrace.NONE, True)
        if not hits:
            break
        t = hits[-1].to_tuple()  # the blocking hit is last
        loc, actor = t[4], t[9]
        cls = actor.get_class().get_name() if actor else "None"
        out.append((cls, actor.get_actor_label() if actor else "", loc.z))
        if "Landscape" in cls or actor is None:
            break
        ignore.append(actor)
    return out


def check_heights(world):
    expect = json.load(open(EXPECT, encoding="utf-8"))
    worst = 0.0
    results = {}
    for name, e in expect.items():
        hits = trace_terrain(world, e["xy_cm"])
        land = [z for cls, _, z in hits if "Landscape" in cls]
        other = [(cls, lbl, round(z, 1)) for cls, lbl, z in hits if "Landscape" not in cls]
        if not land:
            results[name] = {"expected_cm": e["z_cm"], "landscape_cm": None, "other_hits": other}
            worst = float("inf")
            continue
        err = abs(land[0] - e["z_cm"])
        worst = max(worst, err)
        results[name] = {"expected_cm": e["z_cm"], "landscape_cm": round(land[0], 1), "error_cm": round(err, 1), "other_hits": other}
    report["heights"] = results
    report["worst_height_error_cm"] = worst
    log(f"terrain height check: worst error {worst:.1f} cm over {len(results)} points")
    return worst


def check_probes(world):
    """Horizontal line trace 1 m above the ground through each probe point; report what blocks it."""
    out = {}
    for p in PROBES:
        x, y = p["xy_cm"]
        z = p["z_cm"] + 100.0
        hit = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(x - 500, y, z), unreal.Vector(x + 500, y, z),
                                                     unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
        if hit is None:
            out[p["name"]] = None
            continue
        t = hit.to_tuple()
        comp = t[10]
        out[p["name"]] = {"blocked_at_x": round(t[4].x - x, 1), "component": comp.get_name() if comp else None,
                          "actor": t[9].get_actor_label() if t[9] else None}
    report["probes"] = out
    log(f"probes: {out}")


def _ease(t):
    return t * t * (3.0 - 2.0 * t)


def _ang(a, b, t):
    return a + (((b - a + 180.0) % 360.0) - 180.0) * t


class CameraFlight:
    """Fly the editor viewport camera to a pose over a few seconds instead of teleporting it.
    A teleport makes the renderer rebuild shadow pages, Lumen surfaces and geometry streaming for the whole new view in one frame,
    which can exceed the 2 s Windows GPU timeout (seen as 'D3D device removed')."""

    def __init__(self, loc, rot, seconds=8.0):
        ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        info = ues.get_level_viewport_camera_info()
        self.loc1, self.rot1, self.seconds = loc, rot, seconds
        self.t0 = time.time()
        if info and len(info) == 3 and info[0]:      # (ok, location, rotation)
            self.loc0, self.rot0 = info[1], info[2]
        elif info and len(info) == 2:                 # (location, rotation)
            self.loc0, self.rot0 = info[0], info[1]
        else:
            self.loc0, self.rot0 = unreal.Vector(*loc), unreal.Rotator(rot[2], rot[0], rot[1])

    def step(self):
        """Returns True when the flight is finished."""
        t = min(1.0, (time.time() - self.t0) / self.seconds)
        e = _ease(t)
        loc = unreal.Vector(self.loc0.x + (self.loc1[0] - self.loc0.x) * e, self.loc0.y + (self.loc1[1] - self.loc0.y) * e,
                            self.loc0.z + (self.loc1[2] - self.loc0.z) * e)
        rot = unreal.Rotator(_ang(self.rot0.roll, self.rot1[2], e), _ang(self.rot0.pitch, self.rot1[0], e), _ang(self.rot0.yaw, self.rot1[1], e))
        unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).set_level_viewport_camera_info(loc, rot)
        return t >= 1.0


class Runner:
    def __init__(self):
        self.t0 = time.time()
        self.stage = "load"
        self.cam_index = 0
        self.shot_time = 0.0
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def finish(self, ok):
        report["ok"] = ok
        report["seconds"] = round(time.time() - self.t0, 1)
        save_report()
        unreal.unregister_slate_post_tick_callback(self.handle)
        unreal.SystemLibrary.quit_editor()

    def tick(self, dt):
        if getattr(self, "busy", False):  # blocking engine calls can tick Slate again; don't re-enter
            return
        self.busy = True
        try:
            self._tick()
        except Exception as ex:  # report and quit instead of hanging the editor
            log(f"exception: {ex!r}")
            self.finish(False)
        finally:
            self.busy = False

    def _tick(self):
        world = editor_world()
        if time.time() - self.t0 > TIMEOUT_S:
            log("timeout")
            self.finish(False)
            return
        if self.stage == "load":
            if world is None:
                return
            log(f"world {world.get_path_name()}")
            load_all_actors(world)
            self.stage = "settle"
            self.settle_until = time.time() + 20
            return
        if self.stage == "settle":  # let collision and proxies register
            if time.time() < self.settle_until:
                return
            if PROBES:
                check_probes(world)
            worst = check_heights(world)
            report["height_ok"] = worst <= 50.0  # within 0.5 m (landscape triangulation vs bilinear)
            if not SHOT or not CAMS:
                self.finish(report["height_ok"])
                return
            self.stage = "shaders"
            return
        if self.stage == "shaders":
            # Blocks until shader compilation, async loading and texture streaming are done.
            t = time.time()
            unreal.AutomationLibrary.finish_loading_before_screenshot()
            log(f"shaders and streaming finished in {time.time() - t:.0f}s")
            self.stage = "shoot"
            return
        if self.stage == "shoot":
            if self.cam_index >= len(CAMS):
                self.stage = "wait_files"
                self.shot_time = time.time()
                return
            c = CAMS[self.cam_index]
            # Move the editor viewport itself, let it render a while (Lumen, streaming), then shoot that viewport.
            self.flight = CameraFlight(c["loc"], c["rot"])
            self.shot_name = f"{SHOT}_{c['name']}"
            self.stage = "fly"
            return
        if self.stage == "fly":
            if self.flight.step():
                self.next_shot = time.time() + float(os.environ.get("PROJECTA_AIM_WAIT", "40"))
                self.stage = "aim"
            return
        if self.stage == "aim":
            if time.time() < self.next_shot:
                return
            unreal.AutomationLibrary.finish_loading_before_screenshot()
            unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, self.shot_name, delay=1.0, force_game_view=True)
            log(f"requested screenshot {self.shot_name}")
            self.cam_index += 1
            self.next_shot = time.time() + 10
            self.stage = "between"
            return
        if self.stage == "between":
            if time.time() >= self.next_shot:
                self.stage = "shoot"
            return
        if self.stage == "wait_files":
            if time.time() - self.shot_time > 20:
                self.finish(report.get("height_ok", False))


runner = Runner()
