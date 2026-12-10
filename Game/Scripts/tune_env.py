"""Live lighting/atmosphere tuning for an imported Project A world (runs with real rendering, no re-import).

Run through Game/Scripts/tune.ps1. Loads the whole map, then for every variant applies property overrides to the
environment actors (Sun, SkyAtmosphere, SkyLight, HeightFog, PostProcess) and shoots every camera, so one editor session
compares many looks. Nothing is saved; the importer (ProjectAImportWorldCommandlet.cpp) stays the source of the real values.

PROJECTA_TUNE  path of a JSON file:
  {"prefix": "sky1", "wait": 25,
   "cams": [{"name", "loc": [x,y,z], "rot": [pitch, yaw, roll]}],
   "variants": [{"name": "base", "set": {"atmo.mie_scattering_scale": 0.006, "sun.temperature": 5200,
                                          "sun.rot": [-6, 192, 0], "pp.white_temp": 6800, "pp.color_gain": [1, 0.95, 0.9, 1]}}]}
Targets: sun, atmo, cloud, fog, skylight (component properties) and pp (post-process settings, override flag is set for you).
A list of 3 or 4 numbers becomes a LinearColor (Vector4 for pp). "probe": true logs the available property names.
"""
import json
import os
import time

import unreal

TUNE = json.load(open(os.environ["PROJECTA_TUNE"], encoding="utf-8"))
PREFIX = TUNE.get("prefix", "tune")
WAIT = float(TUNE.get("wait", 25))
CAMS = TUNE["cams"]
VARIANTS = TUNE["variants"]


def log(msg):
    unreal.log("[ProjectATune] " + msg)


def editor_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def find_env():
    env = {}
    for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
        env_key = {"Sun": "sun", "SkyAtmosphere": "sky", "SkyLight": "skylight", "HeightFog": "fog", "PostProcess": "pp"}.get(a.get_actor_label())
        if env_key:
            env[env_key] = a
    comp = {}
    if "sun" in env:
        comp["sun"] = env["sun"].get_component_by_class(unreal.DirectionalLightComponent)
    if "sky" in env:
        comp["atmo"] = env["sky"].get_component_by_class(unreal.SkyAtmosphereComponent)
        comp["cloud"] = env["sky"].get_component_by_class(unreal.VolumetricCloudComponent)
    if "fog" in env:
        comp["fog"] = env["fog"].get_component_by_class(unreal.ExponentialHeightFogComponent)
    if "skylight" in env:
        comp["skylight"] = env["skylight"].get_component_by_class(unreal.SkyLightComponent)
    return env, comp


def to_value(v, vec4=False):
    if isinstance(v, list) and len(v) in (3, 4) and all(isinstance(x, (int, float)) for x in v):
        if vec4:
            return unreal.Vector4(v[0], v[1], v[2], v[3] if len(v) == 4 else 1.0)
        return unreal.LinearColor(v[0], v[1], v[2], v[3] if len(v) == 4 else 1.0)
    return v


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


class Tuner:
    def __init__(self):
        self.env, self.comp = find_env()
        self.orig = {}

    def probe(self):
        for k, c in self.comp.items():
            names = [n for n in dir(c) if not n.startswith("_") and not callable(getattr(c, n, None))]
            log(f"props {k} ({type(c).__name__}): " + ", ".join(names))
        cloud = self.comp.get("cloud")
        if cloud:
            mat = cloud.get_editor_property("material")
            log(f"cloud material {mat.get_path_name() if mat else None}")
            try:
                log("cloud scalars: " + ", ".join(str(n) for n in unreal.MaterialEditingLibrary.get_scalar_parameter_names(mat)))
                for n in unreal.MaterialEditingLibrary.get_scalar_parameter_names(mat):
                    log(f"  cloud default {n} = {unreal.MaterialEditingLibrary.get_material_instance_scalar_parameter_value(mat, n)}")
            except Exception as ex:  # not an instance, or not exposed
                log(f"cloud scalars unavailable: {ex!r}")
        sun = self.comp.get("sun")
        if sun:
            log(f"sun: intensity={sun.get_editor_property('intensity')} temp={sun.get_editor_property('temperature')} "
                f"use_temp={sun.get_editor_property('use_temperature')} disk_scale={sun.get_editor_property('atmosphere_sun_disk_color_scale')} "
                f"rot={self.env['sun'].get_actor_rotation()}")
        pp = self.env.get("pp")
        if pp:
            s = pp.get_editor_property("settings")
            names = [n for n in dir(s) if not n.startswith("_") and not callable(getattr(s, n, None))]
            log("pp settings: " + ", ".join(names))

    def _remember(self, key, getter):
        if key not in self.orig:
            self.orig[key] = getter()

    def reset(self):
        for key, (setter, val) in list(self.orig.items()):
            setter(val)

    def apply(self, settings):
        self.reset()
        for key, val in settings.items():
            try:
                self._apply_one(key, val)
            except Exception as ex:  # report and keep going: one bad property name must not kill the sweep
                log(f"cannot set {key}: {ex!r}")
        # make sure the renderer sees the change
        for c in self.comp.values():
            try:
                c.mark_render_state_dirty()
            except Exception:
                pass

    CLOUD_PARAMS = {"coverage": "Cloud_GlobalCoverage", "density": "Cloud_GlobalDensity", "scale": "Layout_CloudGlobalScale"}

    def _apply_one(self, key, val):
        if True:
            target, prop = key.split(".", 1)
            if target == "cloud" and prop in self.CLOUD_PARAMS:
                cloud = self.comp["cloud"]
                if "cloud.material" not in self.orig:
                    self.orig["cloud.material"] = ((lambda v, c=cloud: c.set_editor_property("material", v)), cloud.get_editor_property("material"))
                    self.cloud_mid = unreal.MaterialLibrary.create_dynamic_material_instance(editor_world(), self.orig["cloud.material"][1])
                    cloud.set_editor_property("material", self.cloud_mid)
                self.cloud_mid.set_scalar_parameter_value(self.CLOUD_PARAMS[prop], float(val))
                return
            if target == "sun" and prop == "rot":
                a = self.env["sun"]
                self.orig.setdefault(key, (lambda r, a=a: a.set_actor_rotation(r, False), a.get_actor_rotation()))
                a.set_actor_rotation(unreal.Rotator(val[2], val[0], val[1]), False)  # roll, pitch, yaw
            elif target == "pp":
                a = self.env["pp"]
                s = a.get_editor_property("settings")
                if key not in self.orig:
                    old_val, old_ov = s.get_editor_property(prop), s.get_editor_property("override_" + prop)
                    def setter(v, a=a, prop=prop):
                        s2 = a.get_editor_property("settings")
                        s2.set_editor_property(prop, v[0])
                        s2.set_editor_property("override_" + prop, v[1])
                        a.set_editor_property("settings", s2)
                    self.orig[key] = (setter, (old_val, old_ov))
                s.set_editor_property("override_" + prop, True)
                s.set_editor_property(prop, to_value(val, vec4=True))
                a.set_editor_property("settings", s)
            else:
                c = self.comp[target]
                if key not in self.orig:
                    self.orig[key] = ((lambda v, c=c, prop=prop: c.set_editor_property(prop, v)), c.get_editor_property(prop))
                c.set_editor_property(prop, to_value(val))


class Runner:
    def __init__(self):
        self.t0 = time.time()
        self.stage = "load"
        self.vi = 0
        self.ci = 0
        self.until = 0.0
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def finish(self):
        unreal.unregister_slate_post_tick_callback(self.handle)
        unreal.SystemLibrary.quit_editor()

    def tick(self, dt):
        if getattr(self, "busy", False):
            return
        self.busy = True
        try:
            self._tick()
        except Exception as ex:
            log(f"exception: {ex!r}")
            self.finish()
        finally:
            self.busy = False

    def _tick(self):
        world = editor_world()
        if time.time() - self.t0 > 3600:
            log("timeout")
            self.finish()
            return
        if self.stage == "load":
            if world is None:
                return
            guids = [d.guid for d in unreal.WorldPartitionBlueprintLibrary.get_actor_descs()]
            unreal.WorldPartitionBlueprintLibrary.load_actors(guids)
            log(f"loaded {len(guids)} actors")
            self.stage, self.until = "settle", time.time() + 20
            return
        if self.stage == "settle":
            if time.time() < self.until:
                return
            self.tuner = Tuner()
            if TUNE.get("probe"):
                self.tuner.probe()
            unreal.AutomationLibrary.finish_loading_before_screenshot()
            self.stage = "variant"
            return
        if self.stage == "variant":
            if self.vi >= len(VARIANTS):
                self.stage, self.until = "wait_files", time.time() + 20
                return
            v = VARIANTS[self.vi]
            self.tuner.apply(v.get("set", {}))
            for cmd in v.get("console", []):
                unreal.SystemLibrary.execute_console_command(world, cmd)
                log(f"console: {cmd}")
            log(f"variant {v['name']}: {v.get('set', {})}")
            self.ci = 0
            self.stage = "cam"
            return
        if self.stage == "cam":
            if self.ci >= len(CAMS):
                self.vi += 1
                self.stage = "variant"
                return
            c = CAMS[self.ci]
            self.flight = CameraFlight(c["loc"], c["rot"])
            self.stage = "fly"
            return
        if self.stage == "fly":
            if self.flight.step():
                self.until = time.time() + WAIT
                self.stage = "aim"
            return
        if self.stage == "aim":
            if time.time() < self.until:
                return
            name = f"{PREFIX}_{VARIANTS[self.vi]['name']}_{CAMS[self.ci]['name']}"
            unreal.AutomationLibrary.finish_loading_before_screenshot()
            if VARIANTS[self.vi].get("profile"):
                log(f"ProfileGPU for {name}")
                unreal.SystemLibrary.execute_console_command(world, "ProfileGPU")
            unreal.AutomationLibrary.take_high_res_screenshot(1920, 1080, name, delay=1.0, force_game_view=True)
            log(f"requested screenshot {name}")
            self.ci += 1
            self.until = time.time() + 8
            self.stage = "between"
            return
        if self.stage == "between":
            if time.time() >= self.until:
                self.stage = "cam"
            return
        if self.stage == "wait_files":
            if time.time() >= self.until:
                self.finish()


runner = Runner()
