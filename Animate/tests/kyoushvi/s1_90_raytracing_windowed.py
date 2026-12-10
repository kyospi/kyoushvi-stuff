# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-90 measurement in a real Blender window: what EEVEE ray tracing (and Simplify > Normals) costs Fast preview.

Spec: docs/kyoushvi/specs/S1-90.md (section 3). Finding PERF-09. Not part of run_all (it needs a window, opens one for
about two minutes and reads real characters). By hand, from the checkout:

    $env:BLENDER_USER_CONFIG = "$env:TEMP\\animate-windowed"
    & "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --factory-startup --enable-event-simulate `
        --window-geometry 0 0 1280 720 `
        --python tests/kyoushvi/s1_90_raytracing_windowed.py -- [result.blend ...] [--out result.json]

Without files it uses Changli and Nanally from the harness (KYOUSHVI_TEST_RUNS, default E:/Keshii/Dev/test-runs).
The files are opened and never saved; Blender quits with os._exit at the end.

Per character the largest 3D view is set to Rendered, framed on the character, the rig's root bone is keyed so every
frame deforms the meshes, and playback runs as fast as it can (240 fps target, no frame dropping). Frames are
counted with frame_change_post for SECONDS after a warm-up, for each setup in turn and twice in alternating order:
  full          Full look (the file as set up)
  fast_rt_on    Fast preview with EEVEE ray tracing on (Fast preview before S1-90, when the file had it on)
  fast_rt_off   Fast preview with ray tracing off (S1-90)
  fast_normals  fast_rt_off plus Simplify > Normals (a candidate, not switched on by Fast preview)
  floor_rt_on   a glossy floor added under the character (in memory), Fast preview with ray tracing on
  floor_rt_off  the same with ray tracing off: what a shot with a reflective set gains
It prints 'MEASURE {json}' per character, 'PASS measured <file>' when every setup played, and exits 0 (1 when a
character could not be measured).
"""
import glob
import json
import os
import sys
import time
import traceback
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGS[ARGS.index("--out") + 1] if "--out" in ARGS else None
SHOTS = os.path.splitext(OUT)[0] + "_shots" if OUT else None  # one viewport screenshot per setup
FILES = [a for i, a in enumerate(ARGS) if a != "--out" and (i == 0 or ARGS[i - 1] != "--out")]
WARM_UP = 1.5
SECONDS = 4.0
SETUPS = ("full", "fast_rt_on", "fast_rt_off", "fast_normals", "fast_rt_off", "fast_rt_on", "fast_normals",
          "floor_warm_rt_on", "floor_warm_rt_off", "floor_rt_on", "floor_rt_off", "floor_rt_off", "floor_rt_on")
RESULTS = []


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui as pm_ui  # noqa: E402

print("setup_wizard loaded from", setup_wizard.__file__, flush=True)


def files():
    if FILES:
        return FILES
    root = os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs")
    found = []
    for name in ("Changli", "Nanally"):
        found += glob.glob(os.path.join(root, "**", "%s_result.blend" % name), recursive=True)[:1]
    return found


FRAMES = {"count": 0}


@bpy.app.handlers.persistent
def count(*_args):
    FRAMES["count"] += 1


def view3d():
    window = bpy.context.window_manager.windows[0]
    area = max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == "WINDOW")
    return window, area, region


def override():
    window, area, region = view3d()
    return bpy.context.temp_override(window=window, area=area, region=region, screen=window.screen)


def finish():
    if OUT:
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump(RESULTS, handle, indent=1)
    failed = [r for r in RESULTS if "error" in r]
    print("S1-90 windowed: %d measured, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
    sys.stdout.flush()
    os._exit(1 if failed or not RESULTS else 0)  # no quit dialog for the unsaved scene


def add_floor(scene):
    """A 10 m glossy floor under the character, like a shot's reflective set (never saved)."""
    mesh = bpy.data.meshes.new("S1-90 floor")
    mesh.from_pydata([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)], [], [(0, 1, 2, 3)])
    material = bpy.data.materials.new("S1-90 floor")
    if material.node_tree is None:
        material.use_nodes = True
    shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Metallic"].default_value = 0.6
    shader.inputs["Roughness"].default_value = 0.15
    mesh.materials.append(material)
    floor = bpy.data.objects.new("S1-90 floor", mesh)
    scene.collection.objects.link(floor)


class Script:
    """One step per timer call, so Blender's event loop draws in between."""

    def __init__(self):
        self.queue = list(files())
        self.step = self.open_next
        self.started = time.perf_counter()

    def __call__(self):
        if time.perf_counter() - self.started > 600:
            RESULTS.append({"error": "stopped after 600 s at %s" % self.step.__name__})
            finish()
        try:
            return self.step()
        except Exception as error:  # noqa: BLE001 - recorded in the results, then the next file
            self.result["error"] = "%s: %s\n%s" % (type(error).__name__, error, traceback.format_exc())
            print("MEASURE " + json.dumps(self.result), flush=True)
            self.stop_playback()
            self.step = self.open_next
            return 0.5

    def stop_playback(self):
        screen = bpy.context.window_manager.windows[0].screen
        if screen.is_animation_playing:
            with override():
                bpy.ops.screen.animation_cancel(restore_frame=False)

    def open_next(self):
        if not self.queue:
            finish()
        path = self.queue.pop(0)
        self.result = {"file": os.path.basename(path)}
        RESULTS.append(self.result)
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        self.step = self.prepare
        return 2.0

    def prepare(self):
        scene = bpy.context.scene
        rigs = pm.find_characters(scene)
        if not rigs:
            raise RuntimeError("no character rig in the file")
        rig = rigs[0]
        root = next(bone for bone in rig.pose.bones if bone.parent is None)
        for frame, offset in ((1, (0.0, 0.0, 0.0)), (120, (0.3, 0.2, 0.1)), (240, (0.0, 0.0, 0.0))):
            root.location = offset
            root.keyframe_insert("location", frame=frame)
        scene.frame_start, scene.frame_end = 1, 240
        self.file_fps = scene.render.fps
        scene.render.fps, scene.render.fps_base = 240, 1.0
        self.result.update({"rig": rig.name, "file_fps": self.file_fps,
                            "file_raytracing": scene.eevee.use_raytracing, "file_shadows": scene.eevee.use_shadows,
                            "meshes": len(pm.character_meshes(scene, [rig])), "fps": {}})
        window, area, region = view3d()
        for kind in ("PRESS", "RELEASE"):  # closes the "scripts in this file were not run" popup over the view
            window.event_simulate(type="ESC", value=kind)
        if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
            with override():
                bpy.ops.object.mode_set(mode="OBJECT")
        space = area.spaces.active
        space.shading.type = "RENDERED"
        for obj in scene.objects:
            obj.select_set(obj in pm.character_meshes(scene, [rig]))
        with override():
            bpy.ops.view3d.view_selected()
        self.result["view"] = [region.width, region.height]
        self.setups = list(SETUPS)
        self.step = self.apply
        return 1.0

    def apply(self):
        if not self.setups:
            self.stop_playback()
            pm_ui.switch(bpy.context.scene, False)
            fps = self.result["fps"]
            self.result["mean"] = {name: round(sum(v) / len(v), 1) for name, v in fps.items()}
            print("MEASURE " + json.dumps(self.result), flush=True)
            print("PASS measured %s - %s" % (self.result["file"], self.result["mean"]), flush=True)
            self.step = self.open_next
            return 0.5
        scene = bpy.context.scene
        self.setup = self.setups.pop(0)
        fast = self.setup != "full"
        if fast != pm.is_enabled(scene):
            scene.ky_perf_limit_textures = False
            pm_ui.switch(scene, fast)
        scene.sync_mode = "NONE"  # every frame, as fast as it draws (Fast preview sets frame dropping)
        if self.setup.startswith("floor") and "S1-90 floor" not in bpy.data.objects:
            add_floor(scene)
        if fast:
            scene.eevee.use_raytracing = self.setup.endswith("rt_on")
            scene.render.use_simplify_normals = self.setup == "fast_normals"
        if not bpy.context.window_manager.windows[0].screen.is_animation_playing:
            with override():
                bpy.ops.screen.animation_play()
        if count not in bpy.app.handlers.frame_change_post:
            bpy.app.handlers.frame_change_post.append(count)
        self.step = self.begin
        return WARM_UP

    def begin(self):
        FRAMES["count"] = 0
        self.t0 = time.perf_counter()
        self.step = self.end
        return SECONDS

    def end(self):
        fps = FRAMES["count"] / (time.perf_counter() - self.t0)
        if self.setup.startswith("floor_warm"):
            return self.next_setup(fps)  # the floor's shaders compile meanwhile: not counted
        self.result["fps"].setdefault(self.setup, []).append(round(fps, 1))
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            shot = os.path.join(SHOTS, "%s_%s_%d.png" % (self.result["file"].split("_")[0], self.setup,
                                                         len(self.result["fps"][self.setup])))
            with override():
                bpy.ops.screen.screenshot_area(filepath=shot)
        return self.next_setup(fps)

    def next_setup(self, fps):
        print("setup %s: %.1f fps" % (self.setup, fps), flush=True)
        self.step = self.apply
        return 0.1


bpy.app.timers.register(Script(), first_interval=1.0, persistent=True)
