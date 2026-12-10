# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-24 in a real Blender window: does the Full look camera view look like the F12 render (SETUP-12)?

Spec: docs/kyoushvi/specs/Q-24.md. Not part of run_all (it needs a window and the GPU lock). By hand, from the
checkout, holding E:/Keshii/Dev/wt/.gpu.lock:

    $env:BLENDER_USER_CONFIG = "$env:TEMP\\animate-windowed"
    & "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --factory-startup --enable-event-simulate `
        --window-geometry 0 0 1280 900 --python tests/kyoushvi/q24_viewport_windowed.py -- [result.blend] [--out r.json]

Without a file it uses Changli from the harness (KYOUSHVI_TEST_RUNS, default E:/Keshii/Dev/test-runs). The file is
opened and never saved; Blender quits with os._exit at the end. Pictures go to %TEMP%/animate-q24-viewport.

A camera is added in memory in front of the character. The 3D view shows that camera in Rendered shading with
overlays off, and the camera frame is cut out of a screenshot of the view. One F12 render at that size is laid on
it (within 2 pixels, by RGB difference: the frame's edges fall between pixels) and compared with it
(tools/kyoushvi/qa/q24_look.py, CIEDE2000):
V0  the frame on screen has the render's size, and the screenshots cover it
V1  before: the viewport compositor as the file left it (Blender's default is off) - measured, printed, not judged
V2  Full look (look.sync_viewport_compositor) turns the viewport compositor on for the camera view
V3  after: viewport vs F12 mean ΔE under 2 (SETUP-12 verify)
V4  Fast preview turns the viewport compositor off again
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
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi" / "qa"))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGS[ARGS.index("--out") + 1] if "--out" in ARGS else None
FILES = [a for i, a in enumerate(ARGS) if a != "--out" and (i == 0 or ARGS[i - 1] != "--out")]
WORK = os.path.join(os.environ.get("TEMP", "."), "animate-q24-viewport")
os.makedirs(WORK, exist_ok=True)
MATCH_LIMIT = 2.0   # SETUP-12 verify: "differ by mean ΔE <2"
SETTLE = 4.0        # seconds the Rendered view gets to finish its samples before a screenshot
PAD = 2             # pixels of screenshot kept around the camera frame, to lay the render on it (register_shift)
RESULTS = []
FACTS = {}


def check(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:500] if detail != "" else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
import q24_look  # noqa: E402
from setup_wizard.kyoushvi import look  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from setup_wizard.kyoushvi import performance_mode_ui as pm_ui  # noqa: E402

check("the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
      setup_wizard.__file__)
bpy.context.preferences.view.render_display_type = "NONE"  # keep the 3D view on screen while F12 runs
STATE = {"done": 0, "cancelled": 0}


@bpy.app.handlers.persistent
def done(*_args):
    STATE["done"] += 1


@bpy.app.handlers.persistent
def cancelled(*_args):
    STATE["cancelled"] += 1


bpy.app.handlers.render_complete.append(done)
bpy.app.handlers.render_cancel.append(cancelled)


def character_file():
    if FILES:
        return FILES[0]
    root = os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs")
    return (glob.glob(os.path.join(root, "**", "Changli_result.blend"), recursive=True) or [""])[0]


def view3d():
    window = bpy.context.window_manager.windows[0]
    area = max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == "WINDOW")
    return window, area, region


def override():
    window, area, region = view3d()
    return bpy.context.temp_override(window=window, area=area, region=region, screen=window.screen)


def load(path):
    """(h, w, 4) float pixels of a PNG, top row first."""
    image = bpy.data.images.load(path, check_existing=False)
    width, height = image.size
    values = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(values)
    bpy.data.images.remove(image)
    return values.reshape(height, width, 4)[::-1]


def camera_frame():
    """(x0, y0, x1, y1) of the camera frame in the 3D view's window region, in region pixels (origin bottom left),
    unrounded: the frame's edges usually fall between pixels."""
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    _window, _area, region = view3d()
    scene = bpy.context.scene
    camera = scene.camera
    corners = [camera.matrix_world @ corner for corner in camera.data.view_frame(scene=scene)]
    points = [location_3d_to_region_2d(region, region.data, corner) for corner in corners]
    xs, ys = [p.x for p in points], [p.y for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def register_shift(picture, render, pad):
    """(dx, dy) in 0..2*pad that lays `render` best on `picture` (a crop `pad` pixels larger on every side), by mean
    RGB difference away from the border. The frame's edges are known to a fraction of a pixel only, and a picture one
    pixel off would count every edge as a colour difference: that is the crop, not what the user sees."""
    height, width = render.shape[:2]
    inner = (slice(4, height - 4), slice(4, width - 4))
    scores = []
    for dy in range(2 * pad + 1):
        for dx in range(2 * pad + 1):
            crop = picture[dy:dy + height, dx:dx + width]
            if crop.shape[:2] == (height, width):
                scores.append((float(np.abs(crop[inner] - render[inner]).mean()), dx, dy))
    _score, dx, dy = min(scores)
    return dx, dy


def finish():
    failed = [r["name"] for r in RESULTS if not r["ok"]]
    print("Q-24 viewport windowed: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
    if OUT:
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump({"results": RESULTS, "facts": FACTS}, handle, indent=1)
    sys.stdout.flush()
    os._exit(1 if failed or not RESULTS else 0)  # no quit dialog for the unsaved scene


class Script:
    """One step per timer call; the F12 step waits until its render job reports back."""

    def __init__(self):
        self.step = self.open
        self.started = time.perf_counter()
        self.waiting = None
        self.f12_started = 0.0

    def __call__(self):
        if time.perf_counter() - self.started > 400:
            check("V0 the windowed run finished in time", False, "stopped after 400 s at %s" % self.step.__name__)
            finish()
        try:
            if self.waiting is not None:
                finished = STATE["done"] + STATE["cancelled"] >= self.waiting
                if not finished or bpy.app.is_job_running("RENDER"):
                    if time.perf_counter() - self.f12_started > 180:
                        check("V0 the F12 render reports back", False, "no render_complete after 180 s")
                        finish()
                    return 0.2
                self.waiting = None
            return self.step()
        except Exception as error:  # noqa: BLE001 - recorded as a failure, then Blender quits
            check("V0 no error in the windowed run", False, "%s: %s\n%s" % (type(error).__name__, error,
                                                                          traceback.format_exc()))
            finish()

    def open(self):
        path = character_file()
        FACTS["file"] = path
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False)
        self.step = self.prepare
        return 2.0

    def prepare(self):
        window, area, region = view3d()
        for kind in ("PRESS", "RELEASE"):  # closes the "scripts in this file were not run" popup over the view
            window.event_simulate(type="ESC", value=kind)
        scene = bpy.context.scene
        rig = pm.find_characters(scene)[0]
        bones = [b for b in rig.pose.bones if b.name.lower() in ("head", "org-head", "def-head")]
        head = rig.matrix_world @ (bones[0].head if bones else max((b.tail for b in rig.pose.bones), key=lambda v: v.z))
        camera = bpy.data.objects.new("Q-24 view", bpy.data.cameras.new("Q-24 view"))
        camera.data.lens = 50
        camera.location = (head.x, head.y - 2.6, head.z * 0.55)
        camera.rotation_euler = (math.radians(90), 0.0, 0.0)
        scene.collection.objects.link(camera)
        scene.camera = camera
        scene.render.resolution_x, scene.render.resolution_y = 540, 960
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.eevee.taa_render_samples = 16
        scene.eevee.taa_samples = 16
        space = area.spaces.active
        space.shading.type = "RENDERED"
        space.overlay.show_overlays = False
        space.show_gizmo = False
        space.region_3d.view_perspective = "CAMERA"
        with override():
            bpy.ops.view3d.view_center_camera()
        space.region_3d.view_camera_zoom -= 4    # about 11 % smaller: screen around the frame for the crop margin
        opened = space.shading.use_compositor
        check("V2 a file opened in Full look shows the game's post-process in the camera view",
              opened == "CAMERA", opened)
        space.shading.use_compositor = "DISABLED"   # the view as Animate left it before Q-24 (Blender's default)
        for window in bpy.context.window_manager.windows:   # ...and a screen Animate has not met (merged review #2:
            if look._VIEW_RECORD in window.screen:          # since then a Disabled the user set stays Disabled)
                del window.screen[look._VIEW_RECORD]
        FACTS.update({"rig": rig.name, "compositor_on_open": opened, "compositor_before": "DISABLED",
                      "game_compositor": look.game_compositor(scene),
                      "compositor_nodes": [n.type for n in scene.compositing_node_group.nodes]
                      if scene.compositing_node_group else []})
        self.step = self.size_render
        return 1.0

    def size_render(self):
        """Render exactly the size the camera frame has on screen, so no picture is resampled. The frame changes a
        little with the new aspect, so it is measured again on the next step."""
        x0, y0, x1, y1 = camera_frame()
        scene = bpy.context.scene
        scene.render.resolution_x, scene.render.resolution_y = round(x1 - x0), round(y1 - y0)
        self.step = self.check_frame
        return 1.0

    def check_frame(self):
        x0, y0, x1, y1 = camera_frame()
        scene = bpy.context.scene
        FACTS["frame"] = [round(v, 2) for v in (x0, y0, x1, y1)]
        FACTS["render_size"] = [scene.render.resolution_x, scene.render.resolution_y]
        off = max(abs((x1 - x0) - scene.render.resolution_x), abs((y1 - y0) - scene.render.resolution_y))
        check("V0 the camera frame on screen has the render's size (one render pixel per screen pixel)", off < 1.5,
              "%.2f px off" % off)
        self.step = self.shot_before
        return SETTLE

    def screenshot(self, name):
        """The camera frame cut out of a screenshot of the view, PAD pixels larger on every side."""
        _window, area, region = view3d()
        path = os.path.join(WORK, name + "_area.png")
        with override():
            bpy.ops.screen.screenshot_area(filepath=path)
        picture = load(path)
        x0, _y0, _x1, y1 = camera_frame()
        width, height = bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y
        # The area screenshot starts at the area's corner (top row first); the frame is in the window region.
        left, bottom = region.x - area.x, region.y - area.y
        top, start = round(picture.shape[0] - (bottom + y1)), round(left + x0)
        return picture[top - PAD:top + height + PAD, start - PAD:start + width + PAD, :3]

    def shot_before(self):
        self.before = self.screenshot("viewport_before")
        look.sync_viewport_compositor(bpy.context.scene)
        _window, area, _region = view3d()
        FACTS["compositor_after"] = area.spaces.active.shading.use_compositor
        check("V2 Full look (sync) turns the viewport compositor on for the camera view",
              FACTS["compositor_after"] == "CAMERA" and FACTS["game_compositor"], FACTS["compositor_after"])
        self.step = self.shot_after
        return SETTLE

    def shot_after(self):
        self.after = self.screenshot("viewport_after")
        scene = bpy.context.scene
        scene.render.filepath = os.path.join(WORK, "f12.png")
        with override():
            outcome = bpy.ops.render.render("INVOKE_DEFAULT", write_still=True)
        if outcome != {"RUNNING_MODAL"}:
            raise RuntimeError("F12 did not start: %s" % outcome)
        self.waiting = STATE["done"] + STATE["cancelled"] + 1
        self.f12_started = time.perf_counter()
        self.step = self.compare
        return 0.5

    def compare(self):
        render = load(os.path.join(WORK, "f12.png"))[..., :3]
        height, width = render.shape[:2]
        # One shift for both screenshots: the view did not move between them. Found on the Full look one.
        dx, dy = register_shift(self.after, render, PAD)
        FACTS["shift"] = [dx - PAD, dy - PAD]
        before = self.before[dy:dy + height, dx:dx + width]
        after = self.after[dy:dy + height, dx:dx + width]
        check("V0 the screenshots cover the whole camera frame", before.shape == after.shape == render.shape,
              (before.shape, after.shape, render.shape))
        mean_before = q24_look.mean_delta_e(before, render)
        mean_after = q24_look.mean_delta_e(after, render)
        FACTS.update({"mean_delta_e_before": round(mean_before, 3), "mean_delta_e_after": round(mean_after, 3),
                      "changed_share_before": round(q24_look.changed_share(before, render), 4),
                      "changed_share_after": round(q24_look.changed_share(after, render), 4),
                      "size": [width, height]})
        print("METRIC q24.viewport_vs_f12.mean_delta_e before=%.3f after=%.3f" % (mean_before, mean_after),
              flush=True)
        check("V1 before: viewport vs F12 measured (compositor %s)" % FACTS["compositor_before"], True,
              "mean ΔE %.2f" % mean_before)
        check("V3 after: viewport vs F12 mean ΔE under %.0f" % MATCH_LIMIT, mean_after < MATCH_LIMIT,
              "mean ΔE %.2f (before %.2f)" % (mean_after, mean_before))
        FACTS["bus"] = 0

        def heard(*_args):
            FACTS["bus"] += 1
        bpy.msgbus.subscribe_rna(key=(bpy.types.Scene, "ky_perf_enabled"), owner=FACTS, args=(), notify=heard)
        FACTS["fast_switch"] = repr(pm_ui.switch(bpy.context.scene, True))  # what the Full look | Fast preview runs
        FACTS["fast_on"] = pm.is_enabled(bpy.context.scene)
        self.step = self.fast_checked
        return 1.0                                   # the message bus answers on the next event loop turn

    def fast_checked(self):
        _window, area, _region = view3d()
        check("V4 Fast preview turns the viewport compositor off",
              area.spaces.active.shading.use_compositor == "DISABLED",
              (area.spaces.active.shading.use_compositor, FACTS["fast_on"], "bus", FACTS["bus"],
               FACTS["fast_switch"][:200]))
        bpy.msgbus.clear_by_owner(FACTS)
        finish()


bpy.app.timers.register(Script(), first_interval=1.0, persistent=True)
