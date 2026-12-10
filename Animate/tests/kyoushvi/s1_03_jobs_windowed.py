# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-03 in a real Blender window: the modal job keeps the window drawing, eats input, stops on Esc, and Ctrl+Z
takes a finished job back in one step.

Spec: docs/kyoushvi/specs/S1-03.md. Not part of run_all (it needs a window and opens one for ~20 s; real mouse and
keyboard input is ignored while it runs). By hand, from the checkout:

    $env:BLENDER_USER_CONFIG = "$env:TEMP\\animate-windowed"
    & "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --factory-startup --enable-event-simulate `
        --python tests/kyoushvi/s1_03_jobs_windowed.py -- <result.json>

It prints PASS/FAIL lines, writes them with the measured numbers to <result.json> (when given), and exits with code
0 when everything passed, 1 otherwise. Same synthetic scene as s1_03_jobs_blender.py (tests/kyoushvi/s1_03_scene.py).

W1  jobs.start() from a click returns at once (well under 1 s) while the 1800-frame dummy bake runs as kyoushvi.run_job
W2  the viewport keeps drawing while it runs: 5 draws a second or more, no gap over 0.4 s
W3  input during the job is eaten: Delete, a click and Ctrl+Z over the viewport change nothing; a second job is refused
W4  Esc stops it within 1 s; every hash of the scene is as before; the meshes are visible; timer and status are gone
W5  a job that finishes pushes one undo step: Ctrl+Z (ed.undo) gives back the scene from before it, redo the keys
W6  a file opened by a script mid-job: the job stops first (meshes visible again before the load), the operator's
    timer and status go with it, and Blender carries on
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
RESULTS = []
FACTS = {}
OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv[:-1] else None


def check(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:500] if detail != "" else ""), flush=True)


def finish():
    failed = [r["name"] for r in RESULTS if not r["ok"]]
    print("S1-03 windowed: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
    if OUT:
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump({"results": RESULTS, "facts": FACTS}, handle, indent=1)
    sys.stdout.flush()
    os._exit(1 if failed or not RESULTS else 0)   # no quit dialog for the unsaved scene


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import jobs, keyops  # noqa: E402
from s1_03_scene import REST_FRAME, Dummy, build, scene_state, visibility  # noqa: E402

TMP = os.path.join(os.environ.get("TEMP", "."), "animate-s1-03-windowed")
os.makedirs(TMP, exist_ok=True)
DRAWS = []


def on_draw():
    DRAWS.append(time.perf_counter())


def view3d():
    window = bpy.context.window_manager.windows[0]
    area = max((a for a in window.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == "WINDOW")
    return window, area, region


def override():
    window, area, region = view3d()
    return bpy.context.temp_override(window=window, area=area, region=region)


def tail_keys():
    hero = bpy.data.objects["Hero"]
    return sorted(len(c.keyframe_points) for c in keyops.fcurves(hero) if c.data_path.startswith('pose.bones["tail"]'))


class Script:
    """The steps, one per timer call, so Blender's event loop runs in between."""

    def __init__(self):
        self.step = self.prepare
        self.started = time.perf_counter()

    def __call__(self):
        if time.perf_counter() - self.started > 180:
            check("W0 the windowed run finished in time", False, "stopped after 180 s at %s" % self.step.__name__)
            finish()
        try:
            return self.step()
        except Exception as error:  # noqa: BLE001 - recorded as a failure, then Blender quits
            check("W0 no error in the windowed run", False, "%s: %s\n%s" % (type(error).__name__, error,
                                                                          traceback.format_exc()))
            finish()

    def prepare(self):
        with override():
            build(TMP)
            bpy.context.scene.frame_set(REST_FRAME[0], subframe=REST_FRAME[1])
            bpy.data.objects["Prop"].select_set(True)   # what Delete would remove if it got through
            bpy.ops.ed.undo_push(message="S1-03 test scene")
            self.saved = os.path.join(TMP, "scene.blend")
            bpy.ops.wm.save_as_mainfile(filepath=self.saved, copy=True)
        self.base = scene_state()
        self.base_visibility = visibility()
        self.objects = len(bpy.data.objects)
        self.selected = sorted(o.name for o in bpy.context.view_layer.objects if o.select_get())
        bpy.types.SpaceView3D.draw_handler_add(on_draw, (), "WINDOW", "POST_PIXEL")
        self.step = self.start_long
        return 0.5

    def start_long(self):
        self.dummy = Dummy(cost=0.003)
        with override():
            began = time.perf_counter()
            outcome = jobs.start(bpy.context, self.dummy.job)
            returned = time.perf_counter() - began
        self.runner = jobs.active()
        self.t_start = time.perf_counter()
        DRAWS.clear()
        FACTS["start_returned_s"] = returned
        check("W1 start() returns in %.0f ms while the job runs as kyoushvi.run_job" % (returned * 1000),
              outcome == {"FINISHED"} and returned < 1.0 and self.runner is not None and self.runner.running
              and bool(jobs._ui), (outcome, returned))
        self.step = self.poke
        return 0.6

    def poke(self):
        window, area, _region = view3d()
        x, y = area.x + area.width // 2, area.y + area.height // 2
        window.event_simulate(type="MOUSEMOVE", value="NOTHING", x=x, y=y)
        for kind, value, ctrl in (("DEL", "PRESS", False), ("DEL", "RELEASE", False), ("LEFTMOUSE", "PRESS", False),
                                  ("LEFTMOUSE", "RELEASE", False), ("Z", "PRESS", True), ("Z", "RELEASE", True),
                                  ("A", "PRESS", False), ("A", "RELEASE", False)):
            window.event_simulate(type=kind, value=value, ctrl=ctrl, x=x, y=y)
        second = Dummy(frames=range(1, 11))
        with override():
            self.refused = jobs.start(bpy.context, second.job)
        self.second = second
        FACTS["status_mid"] = jobs.status_line(self.runner)
        self.step = self.press_esc
        return 1.4

    def press_esc(self):
        self.done_at_esc = self.runner.done
        window, area, _region = view3d()
        self.t_esc = time.perf_counter()
        window.event_simulate(type="ESC", value="PRESS", x=area.x + 10, y=area.y + 10)
        window.event_simulate(type="ESC", value="RELEASE", x=area.x + 10, y=area.y + 10)
        self.step = self.after_esc
        return 0.05

    def after_esc(self):
        if self.runner.running and time.perf_counter() - self.t_esc < 5.0:
            return 0.05
        latency = (self.runner.ended or time.perf_counter()) - self.t_esc
        span = [t for t in DRAWS if self.t_start <= t <= self.t_esc]
        rate = len(span) / (self.t_esc - self.t_start)
        gaps = [b - a for a, b in zip(span, span[1:])]
        FACTS.update(esc_latency_s=latency, draws=len(span), draws_per_s=rate, longest_gap_s=max(gaps or [0]),
                     done_at_esc=self.done_at_esc, ticks=self.runner.ticks, longest_tick_s=self.runner.longest_tick)
        check("W2 the viewport kept drawing: %.1f draws a second, longest gap %.0f ms (%d frames baked by then)"
              % (rate, max(gaps or [0]) * 1000, self.done_at_esc), rate >= 5.0 and max(gaps or [9]) <= 0.4
              and 0 < self.done_at_esc < self.runner.total, FACTS)
        check("W3 Delete, a click, Ctrl+Z and A over the viewport were eaten; the second job was refused",
              len(bpy.data.objects) == self.objects and sorted(
                  o.name for o in bpy.context.view_layer.objects if o.select_get()) == self.selected
              and self.refused == {"CANCELLED"} and self.second.commits == 0, (self.refused, FACTS["status_mid"]))
        check("W4 Esc stopped it in %.0f ms; every hash as before, meshes visible, timer and status gone"
              % (latency * 1000), latency < 1.0 and self.runner.state == jobs.CANCELLED
              and self.dummy.commits == 0 and scene_state() == self.base and visibility() == self.base_visibility
              and not jobs._ui and not jobs.busy(), self.runner)
        self.final = Dummy(frames=range(1, 301), cost=0.003)
        with override():
            jobs.start(bpy.context, self.final.job)
        self.final_runner = jobs.active()
        self.step = self.wait_final
        return 0.1

    def wait_final(self):
        if self.final_runner.running:
            return 0.1
        self.keys_made = tail_keys()
        with override():
            bpy.ops.ed.undo()
        self.step = self.after_undo
        return 0.3

    def after_undo(self):
        bpy.context.scene.frame_set(REST_FRAME[0], subframe=REST_FRAME[1])
        undone = scene_state() == self.base and tail_keys() == []
        with override():
            bpy.ops.ed.redo()
        self.undone = undone
        self.step = self.after_redo
        return 0.3

    def after_redo(self):
        redone = tail_keys()
        FACTS.update(final_seconds=self.final_runner.seconds, keys_made=self.keys_made, keys_redone=redone)
        check("W5 the finished job pushed one undo step: undo gives back the scene from before it, redo the keys",
              self.final_runner.state == jobs.FINISHED and self.final_runner.undo_pushed
              and self.keys_made == [300] * 4 and self.undone and redone == [300] * 4,
              (self.final_runner.state, self.keys_made, self.undone, redone))
        self.loading = Dummy(cost=0.003)
        with override():
            jobs.start(bpy.context, self.loading.job)
        self.loading_runner = jobs.active()
        self.step = self.open_file
        return 0.4

    def open_file(self):
        self.at_load = {}

        def probe(*_args):
            self.at_load.update(body_hidden=bpy.data.objects["HeroBody"].hide_viewport, busy=jobs.busy())
        bpy.app.handlers.load_pre.append(probe)
        self.hidden_before = bpy.data.objects["HeroBody"].hide_viewport
        with override():
            bpy.ops.wm.open_mainfile(filepath=self.saved)
        self.step = self.after_load
        return 0.5

    def after_load(self):
        check("W6 a file opened mid-job: the job stopped first, meshes visible before the load, operator gone",
              self.hidden_before and self.at_load == {"body_hidden": False, "busy": False}
              and self.loading_runner.state == jobs.CANCELLED and not jobs._ui and not jobs.busy()
              and "Hero" in bpy.data.objects, (self.at_load, self.loading_runner))
        finish()


bpy.app.timers.register(Script(), first_interval=1.0, persistent=True)   # it lives on when W6 opens a file
