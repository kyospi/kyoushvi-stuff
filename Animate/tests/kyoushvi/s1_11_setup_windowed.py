# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-11 in a real Blender window: the setup's poll timer runs by itself, Ctrl+Z takes away only the character it
added and Ctrl+Shift+Z brings it back, and a file opened mid-setup does not block the next setup.

Spec: docs/kyoushvi/specs/S1-11.md. Findings: RELIABILITY-V5. Not part of run_all (it opens a window for ~15 s). By
hand, from the checkout:

    $env:BLENDER_USER_CONFIG = "$env:TEMP\\animate-windowed"
    & "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --factory-startup `
        --python tests/kyoushvi/s1_11_setup_windowed.py -- <result.json>

It prints PASS/FAIL lines, writes them to <result.json> (when given) and exits with code 0 when everything passed.
The finished setups are the synthetic ones of tests/kyoushvi/s1_10_scene.py; no worker Blender is started (the
job's process is a stand-in that has finished, or one that sleeps for the mid-setup case).

U1  the poll timer adds the character by itself and pushes one 'Set Up Character' undo step
U2  Ctrl+Z (ed.undo) gives back the scene from before the setup: the character's objects go, nothing else changes
U3  Ctrl+Shift+Z (ed.redo) brings the character back
U4  a file opened while a setup runs: the job is stopped, and the next setup's timer adds its character
"""
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from s1_10_scene import WORK, enable, make_job, make_result  # noqa: E402

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv[:-1] else None
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:500] if detail != "" else ""), flush=True)


def finish():
    failed = [r["name"] for r in RESULTS if not r["ok"]]
    print("S1-11 windowed: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
    if OUT:
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump({"results": RESULTS}, handle, indent=1)
    sys.stdout.flush()
    os._exit(1 if failed or not RESULTS else 0)   # no quit dialog for the unsaved scene


def override():
    window = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=window)


def objects():
    return sorted(obj.name for obj in bpy.data.objects)


class Script:
    """The steps, one per timer call, so Blender's event loop (and the setup's own poll timer) runs in between."""

    def __init__(self):
        self.step = self.prepare
        self.started = time.perf_counter()

    def __call__(self):
        if time.perf_counter() - self.started > 120:
            check("U0 the windowed run finished in time", False, "stopped after 120 s at %s" % self.step.__name__)
            finish()
        try:
            return self.step()
        except Exception as error:  # noqa: BLE001 - recorded as a failure, then Blender quits
            check("U0 no error in the windowed run", False, "%s: %s\n%s" % (type(error).__name__, error,
                                                                          traceback.format_exc()))
            finish()

    def prepare(self):
        enable()
        self.results = {name: make_result(name, "WUTHERING_WAVES") for name in ("Mike", "November", "Oscar")}
        bpy.ops.wm.read_homefile(use_empty=True)
        enable()
        with override():
            bpy.ops.ed.undo_push(message="S1-11 test scene")
        self.saved = str(WORK / "windowed_scene.blend")
        bpy.ops.wm.save_as_mainfile(filepath=self.saved, copy=True)
        self.base = objects()
        self.start_job("Mike")
        self.step = self.wait_mike
        return 0.2

    def start_job(self, name, process=None):
        from setup_wizard.services.isolation import isolation_service
        isolation_service._ACTIVE_JOB = make_job(name, "WUTHERING_WAVES", self.results[name], process=process)
        bpy.context.scene.gacha_setup_is_running = True
        isolation_service._ensure_poll_timer()

    def wait_mike(self):
        from setup_wizard.kyoushvi import hooks
        from setup_wizard.services.isolation import isolation_service
        if isolation_service._ACTIVE_JOB is not None:
            return 0.2
        self.with_mike = objects()
        check("U1 the poll timer added the character by itself and pushed the 'Set Up Character' undo step",
              "RIG-Mike" in self.with_mike and hooks.last_run().get("undo") is True, hooks.last_run().get("undo"))
        with override():
            bpy.ops.ed.undo()
        self.step = self.after_undo
        return 0.3

    def after_undo(self):
        check("U2 Ctrl+Z takes away only the character the setup added", objects() == self.base,
              sorted(set(objects()) ^ set(self.base)))
        with override():
            bpy.ops.ed.redo()
        self.step = self.after_redo
        return 0.3

    def after_redo(self):
        check("U3 Ctrl+Shift+Z brings the character back", objects() == self.with_mike,
              sorted(set(objects()) ^ set(self.with_mike)))
        self.sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.start_job("November", process=self.sleeper)
        self.step = self.open_mid_setup
        return 0.8   # the poll timer sees a running job a few times

    def open_mid_setup(self):
        with override():
            bpy.ops.wm.open_mainfile(filepath=self.saved)
        self.step = self.next_setup
        return 0.5

    def next_setup(self):
        from setup_wizard.services.isolation import isolation_service
        self.stopped = isolation_service._ACTIVE_JOB is None and self.sleeper.poll() is not None
        self.start_job("Oscar")
        self.step = self.wait_oscar
        return 0.2

    def wait_oscar(self):
        from setup_wizard.services.isolation import isolation_service
        if isolation_service._ACTIVE_JOB is not None and time.perf_counter() - self.started < 100:
            return 0.2
        check("U4 a file opened mid-setup stops that setup, and the next setup's timer adds its character",
              self.stopped and "RIG-Oscar" in objects() and "RIG-November" not in objects(),
              (self.stopped, [n for n in objects() if n.startswith("RIG-")]))
        finish()


bpy.app.timers.register(Script(), first_interval=1.0, persistent=True)   # it lives on when U4 opens a file
