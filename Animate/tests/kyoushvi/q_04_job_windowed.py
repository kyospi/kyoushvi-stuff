# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-04 (FIX.md): Make Magic clicked in a real Blender window runs as a job: the window keeps drawing, Esc stops it and
changes nothing, and Ctrl+Z takes a finished Magic back.

Spec: docs/kyoushvi/specs/Q-04.md. Not part of run_all (it needs a window and takes the GPU lock). By hand:

    mkdir E:/Keshii/Dev/wt/.gpu.lock   (and remove it afterwards)
    $env:BLENDER_USER_CONFIG = "$env:TEMP\\animate-windowed"
    & "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --factory-startup --enable-event-simulate `
        --python tests/kyoushvi/q_04_job_windowed.py -- <result.json>

M1  a click (INVOKE_DEFAULT) returns at once (CANCELLED: no undo step of its own) while Magic runs as
    kyoushvi.run_job on 900 frames
M2  the viewport keeps drawing while it runs: 5 draws a second or more, no gap over 0.4 s
M3  Esc stops it within 1 s; every hash of the scene is as before (keys, layers, records, copies, collections)
M4  a click run to the end, then Ctrl+Z (ed.undo): the scene is as before the click; redo brings Magic back
M5  the undo steps the two clicks left (one stopped by Esc, one finished): 1 is the goal (jobs.py)
"""
import json
import os
import sys
import time
import traceback
from pathlib import Path

import bpy

THIS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(THIS))
sys.path.insert(0, str(THIS / "tools" / "kyoushvi"))
RESULTS = []
FACTS = {}
OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv[:-1] else None
WORK = Path(os.environ.get("TEMP", ".")) / "animate-q04-windowed"
WORK.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants, q_04_magic  # noqa: E402

invariants.enable_addon()
from setup_wizard.kyoushvi import jobs, keyops, magic  # noqa: E402

DRAWS = []
FRAMES = 900


def check(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:500] if detail != "" else ""), flush=True)


def finish():
    failed = [r["name"] for r in RESULTS if not r["ok"]]
    print("Q-04 windowed: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
    if OUT:
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump({"results": RESULTS, "facts": FACTS}, handle, indent=1)
    sys.stdout.flush()
    os._exit(1 if failed or not RESULTS else 0)   # no quit dialog for the unsaved scene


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


def ik_keys():
    hero = bpy.data.objects.get("Hero")
    return 0 if hero is None else sum(len(c.keyframe_points) for c in keyops.fcurves(hero)
                                      if c.data_path.startswith('pose.bones["hand_ik.L"]'))


class Script:
    """The steps, one per timer call, so Blender's event loop runs in between."""

    def __init__(self):
        self.step = self.prepare
        self.started = time.perf_counter()

    def __call__(self):
        if time.perf_counter() - self.started > 420:
            check("M0 the windowed run finished in time", False, "stopped after 420 s at %s" % self.step.__name__)
            finish()
        try:
            return self.step()
        except Exception as error:  # noqa: BLE001 - recorded as a failure, then Blender quits
            check("M0 no error in the windowed run", False, "%s: %s\n%s" % (type(error).__name__, error,
                                                                          traceback.format_exc()))
            finish()

    def prepare(self):
        with override():
            invariants.build_characters(WORK)
            path = invariants.base_file(WORK, 30, seeded=False)
            self.ctx = invariants.open_file(path)
        # the file just opened has a window and areas of its own: the override above no longer points at them, so
        # the scene is staged on the next timer call, in a fresh override
        self.step = self.stage
        return 0.5

    def stage(self):
        with override():
            scene = self.ctx.refresh().scene
            scene.frame_start, scene.frame_end = 1, FRAMES
            for part in magic.PARTS:
                setattr(scene, "ky_magic_" + part, True)
            bpy.ops.ed.undo_push(message="Q-04 scene without arm keys")
            q_04_magic._key_ik_arm_move(self.ctx.hero, 30, start=1, interp="LINEAR")
            bpy.ops.ed.undo_push(message="Q-04 test scene")
        self.base = q_04_magic._full_state(self.ctx)
        self.base_keys = ik_keys()
        bpy.types.SpaceView3D.draw_handler_add(on_draw, (), "WINDOW", "POST_PIXEL")
        self.step = self.click
        return 0.5

    def click(self):
        with override():
            began = time.perf_counter()
            result = bpy.ops.kyoushvi.magic("INVOKE_DEFAULT")
            returned = time.perf_counter() - began
        self.runner = jobs.active()
        self.t_start = time.perf_counter()
        DRAWS.clear()
        FACTS["click_returned_s"] = returned
        # CANCELLED: the click itself pushes no undo step (the job pushes "Make Magic" when it is done)
        check("M1 the click returns in %.0f ms while Magic runs as kyoushvi.run_job" % (returned * 1000),
              result == {"CANCELLED"} and returned < 1.0 and self.runner is not None and self.runner.running
              and self.runner.job.name == "Make Magic", (result, returned))
        self.step = self.press_esc
        return 2.5

    def press_esc(self):
        self.text_at_esc = self.runner.text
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
        rate = len(span) / max(1e-6, self.t_esc - self.t_start)
        gaps = [b - a for a, b in zip(span, span[1:])]
        FACTS.update(esc_latency_s=latency, draws=len(span), draws_per_s=rate, longest_gap_s=max(gaps or [0]),
                     text_at_esc=self.text_at_esc, longest_tick_s=self.runner.longest_tick)
        check("M2 the viewport kept drawing: %.1f draws a second, longest gap %.0f ms (at '%s')"
              % (rate, max(gaps or [0]) * 1000, self.text_at_esc), rate >= 5.0 and max(gaps or [9]) <= 0.4, FACTS)
        self.ctx.refresh()
        diffs = q_04_magic._diff_state(self.ctx, self.base, q_04_magic._full_state(self.ctx))
        check("M3 Esc stopped Magic in %.0f ms and every hash is as before" % (latency * 1000),
              latency < 1.0 and self.runner.state == jobs.CANCELLED and not diffs and not jobs.busy(), diffs)
        with override():
            bpy.ops.kyoushvi.magic("INVOKE_DEFAULT")
        self.final = jobs.active()
        self.step = self.wait_final
        return 0.2

    def wait_final(self):
        if self.final is not None and self.final.running:
            return 0.2
        FACTS["final_seconds"] = self.final.seconds if self.final is not None else None
        hero = bpy.data.objects["Hero"]
        self.made = magic._RECORD in hero and hero.animation_data.nla_tracks.get(magic.MOTION_TRACK) is not None
        with override():
            bpy.ops.ed.undo()
        self.presses = 1
        self.step = self.after_undo
        return 0.4

    def after_undo(self):
        self.ctx.refresh()
        hero = bpy.data.objects["Hero"]
        if self.presses == 1:
            self.undone = (not q_04_magic._diff_state(self.ctx, self.base, q_04_magic._full_state(self.ctx))
                           and magic._RECORD not in hero)
        # count the presses until the arm keys of the step before the test scene are gone
        if ik_keys() == self.base_keys and self.presses < 4:
            with override():
                bpy.ops.ed.undo()
            self.presses += 1
            return 0.4
        FACTS["undo_presses_to_scene_before"] = self.presses
        steps = self.presses - 1      # presses that only took Magic's own steps back
        check("M4 a finished Magic, then Ctrl+Z: the scene is as before the click",
              self.final is not None and self.final.state == jobs.FINISHED and self.made and self.undone,
              (self.final, self.made, self.undone))
        check("M5 a click stopped by Esc and a finished click left %d undo step%s together (the goal is 1: none "
              "for the stopped one, one for the finished one)" % (steps, "" if steps == 1 else "s"), steps == 1, FACTS)
        finish()


bpy.app.timers.register(Script(), first_interval=1.0, persistent=True)
