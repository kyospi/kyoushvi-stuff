# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-90 in a real Blender window on a real character: F12 with Fast preview and Limit Textures to 1K.

Spec: docs/kyoushvi/specs/S1-90.md (section 3). Findings SETUP-13 and RELIABILITY-10. Not part of run_all (it needs a
window, opens one for a few minutes and reads a real character). By hand, from the checkout:

    $env:BLENDER_USER_CONFIG = "$env:TEMP\\animate-windowed"
    & "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --factory-startup --enable-event-simulate `
        --window-geometry 0 0 1280 720 --python tests/kyoushvi/s1_90_render_windowed.py -- [result.blend] [--out r.json]

Without a file it uses Changli from the harness (KYOUSHVI_TEST_RUNS, default E:/Keshii/Dev/test-runs). The file is
opened and never saved; Blender quits with os._exit at the end. Renders go to %TEMP%/animate-s1-90-render.

A camera is added in memory in front of the head. The renders are real F12 renders (render.render INVOKE, a job in its
own thread, the result kept in Blender instead of a render window) while the 3D view shows Rendered:
W1  the 1K limit blurs this character's face when nothing puts it back (the check is sensitive)
W2  F12 with Fast preview and the limit on matches the Full look render pixel for pixel
W3  RENDERS more F12 renders in a row with Fast preview on and the viewport in Rendered: Blender keeps running, each
    render runs with the user's texture size, ray tracing and shadows, and the light viewport is back after each
It prints PASS/FAIL lines, writes them with the numbers to --out (when given), and exits 0 when everything passed.
"""
import glob
import json
import math
import os
import sys
import time
import traceback
from pathlib import Path

import addon_utils
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGS[ARGS.index("--out") + 1] if "--out" in ARGS else None
FILES = [a for i, a in enumerate(ARGS) if a != "--out" and (i == 0 or ARGS[i - 1] != "--out")]
RENDERS = 20
OWN = "CLAMP_OFF"
WORK = os.path.join(os.environ.get("TEMP", "."), "animate-s1-90-render")
os.makedirs(WORK, exist_ok=True)
RESULTS = []
FACTS = {}


def check(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:500] if detail != "" else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui as pm_ui  # noqa: E402

check("the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
      setup_wizard.__file__)
system = bpy.context.preferences.system
system.gl_texture_limit = OWN
bpy.context.preferences.view.render_display_type = "NONE"  # keep the 3D view on screen while F12 runs


def character_file():
    if FILES:
        return FILES[0]
    root = os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs")
    return (glob.glob(os.path.join(root, "**", "Changli_result.blend"), recursive=True) or [""])[0]


STATE = {"done": 0, "cancelled": 0, "during": []}


@bpy.app.handlers.persistent
def during(*_args):
    scene = bpy.context.scene
    STATE["during"].append((system.gl_texture_limit, scene.eevee.use_raytracing, scene.eevee.use_shadows))


@bpy.app.handlers.persistent
def done(*_args):
    STATE["done"] += 1


@bpy.app.handlers.persistent
def cancelled(*_args):
    STATE["cancelled"] += 1


bpy.app.handlers.render_pre.append(during)
bpy.app.handlers.render_complete.append(done)
bpy.app.handlers.render_cancel.append(cancelled)


def view3d():
    window = bpy.context.window_manager.windows[0]
    area = max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == "WINDOW")
    return window, area, region


def override():
    window, area, region = view3d()
    return bpy.context.temp_override(window=window, area=area, region=region, screen=window.screen)


def pixels(path):
    image = bpy.data.images.load(path)
    values = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    return values


def light_viewport():
    scene = bpy.context.scene
    return (system.gl_texture_limit, scene.eevee.use_raytracing, scene.eevee.use_shadows)


def finish():
    failed = [r["name"] for r in RESULTS if not r["ok"]]
    print("S1-90 render windowed: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
    if OUT:
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump({"results": RESULTS, "facts": FACTS}, handle, indent=1)
    sys.stdout.flush()
    os._exit(1 if failed or not RESULTS else 0)  # no quit dialog for the unsaved scene


class Script:
    """One step per timer call; a render step waits until its F12 job reports back."""

    def __init__(self):
        self.step = self.open
        self.started = time.perf_counter()
        self.waiting = None

    def __call__(self):
        if time.perf_counter() - self.started > 400:
            check("W0 the windowed run finished in time", False, "stopped after 400 s at %s" % self.step.__name__)
            finish()
        try:
            if self.waiting is not None:
                finished = STATE["done"] + STATE["cancelled"] >= self.waiting
                if not finished or bpy.app.is_job_running("RENDER"):  # the job also writes the file after it
                    if time.perf_counter() - self.f12_started > 120:
                        check("W0 every F12 render reports back", False, "no render_complete after 120 s")
                        finish()
                    return 0.2
                self.waiting = None
            return self.step()
        except Exception as error:  # noqa: BLE001 - recorded as a failure, then Blender quits
            check("W0 no error in the windowed run", False, "%s: %s\n%s" % (type(error).__name__, error,
                                                                          traceback.format_exc()))
            finish()

    def f12(self, name):
        """Start one real F12 render to WORK/<name>.png; the next step runs once it has finished."""
        scene = bpy.context.scene
        scene.render.filepath = os.path.join(WORK, name + ".png")
        with override():
            outcome = bpy.ops.render.render("INVOKE_DEFAULT", write_still=True)
        if outcome != {"RUNNING_MODAL"}:
            raise RuntimeError("F12 %s did not start: %s" % (name, outcome))
        self.waiting = STATE["done"] + STATE["cancelled"] + 1
        self.f12_started = time.perf_counter()

    def open(self):
        path = character_file()
        FACTS["file"] = path
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        self.step = self.prepare
        return 2.0

    def prepare(self):
        window, area, _region = view3d()
        for kind in ("PRESS", "RELEASE"):  # closes the "scripts in this file were not run" popup over the view
            window.event_simulate(type="ESC", value=kind)
        scene = bpy.context.scene
        rig = pm.find_characters(scene)[0]
        bones = [b for b in rig.pose.bones if b.name.lower() in ("head", "org-head", "def-head")]
        head = rig.matrix_world @ (bones[0].head if bones else max((b.tail for b in rig.pose.bones), key=lambda v: v.z))
        camera = bpy.data.objects.new("S1-90 face", bpy.data.cameras.new("S1-90 face"))
        camera.data.lens = 85
        camera.location = (head.x, head.y - 0.9, head.z + 0.08)
        camera.rotation_euler = (math.radians(90), 0.0, 0.0)
        scene.collection.objects.link(camera)
        scene.camera = camera
        scene.render.resolution_x = scene.render.resolution_y = 512
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.use_compositing = False  # the comparison is about the render, not the post effects
        scene.eevee.taa_render_samples = 8
        FACTS.update({"rig": rig.name, "head": list(head), "raytracing": scene.eevee.use_raytracing,
                      "shadows": scene.eevee.use_shadows,
                      "largest_texture": max((max(i.size) for i in bpy.data.images if i.size[0]), default=0)})
        area.spaces.active.shading.type = "RENDERED"
        self.step = self.base
        return 1.0

    def base(self):
        self.f12("base")
        self.step = self.base_again
        return 0.5

    def base_again(self):
        self.f12("base_again")
        self.step = self.blurred
        return 0.5

    def blurred(self):
        system.gl_texture_limit = pm.TEXTURE_LIMIT  # mode off: nothing puts it back
        self.f12("blurred")
        self.step = self.fast_on
        return 0.5

    def fast_on(self):
        system.gl_texture_limit = OWN
        base, again, blurred = (pixels(os.path.join(WORK, n + ".png")) for n in ("base", "base_again", "blurred"))
        noise, blur = float(np.abs(base - again).max()), float(np.abs(base - blurred).mean())
        FACTS.update({"noise_max": noise, "blur_mean": blur, "blur_max": float(np.abs(base - blurred).max())})
        check("W1 two Full look renders match exactly", noise == 0.0, "max difference %.5f" % noise)
        check("W1 the 1K limit left on blurs this face (the check is sensitive)", blur > 0.0,
              "mean difference %.5f, max %.4f" % (blur, FACTS["blur_max"]))
        scene = bpy.context.scene
        scene.ky_perf_limit_textures = True
        changed, messages = pm_ui.switch(scene, True)
        FACTS["switch"] = [text for _kind, text in messages]
        check("W2 Fast preview with the limit is on, the viewport light",
              changed and light_viewport() == (pm.TEXTURE_LIMIT, False, False), (light_viewport(), messages))
        STATE["during"].clear()
        self.count = 0
        self.after = []
        self.step = self.next_render
        return 1.0

    def next_render(self):
        if self.count:
            self.after.append(light_viewport())
        if self.count == 1:
            on = pixels(os.path.join(WORK, "fast_1.png"))
            base = pixels(os.path.join(WORK, "base.png"))
            worst = float(np.abs(base - on).max())
            FACTS["fast_vs_full_max"] = worst
            check("W2 F12 with Fast preview and the limit matches the Full look render pixel for pixel",
                  worst == 0.0, "max difference %.5f (limit left on: mean %.5f)" % (worst, FACTS["blur_mean"]))
        if self.count == RENDERS:
            return self.report()
        self.count += 1
        self.f12("fast_%d" % self.count)
        return 0.5

    def report(self):
        user = (OWN, FACTS["raytracing"], FACTS["shadows"])
        FACTS.update({"renders": self.count, "done": STATE["done"], "cancelled": STATE["cancelled"]})
        check("W3 %d F12 renders in a row with Fast preview and a Rendered viewport: Blender keeps running" % RENDERS,
              self.count == RENDERS and STATE["cancelled"] == 0, (self.count, STATE["done"], STATE["cancelled"]))
        check("W3 every render ran with the user's texture size, ray tracing and shadows",
              len(STATE["during"]) == RENDERS and set(STATE["during"]) == {user}, sorted(set(STATE["during"])))
        check("W3 after every render the viewport is light again (1K, no ray tracing, no shadows)",
              set(self.after) == {(pm.TEXTURE_LIMIT, False, False)}, sorted(set(self.after)))
        pm_ui.switch(bpy.context.scene, False)
        check("W4 Full look afterwards: the user's own texture size", system.gl_texture_limit == OWN,
              system.gl_texture_limit)
        finish()


bpy.app.timers.register(Script(), first_interval=1.0, persistent=True)
