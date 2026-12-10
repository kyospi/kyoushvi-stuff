# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Review fixes: follow-up bakes as steps, time settings that follow the frame rate (docs/kyoushvi/specs/FIX.md).

Synthetic Hero/Twin from tools/kyoushvi/qa/invariants.py.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/fix_jobs_blender.py

J1  Esc during the Hair & cloth job after Make Walk: hair keys as they were, the spring marked out of date (Update)
J2  the chest re-bake after Make Ragdoll runs inside that job, a frame per step, with the other character hidden;
    Make Ragdoll itself steps with the other character hidden too
J3  Copy Motion with hair=True: no tick of the job longer than a few frames' work (the spring re-bake yields)
J4  a walk made at 30 fps lights Update at 60 fps (fps is one of its settings) and Activity says so
J5  a walk and an idle recorded before S1-30 (cycle and breath in frames) do not light Update after the file opens
"""
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="fix_jobs_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:500]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import (activity, anti_stiff, character, copy_motion, jobs, keyops, results,  # noqa: E402
                                   rig_settings, shorts_ready, sway_spring, walk_generator)

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)


def press(idname, **props):
    return invariants.press(idname, **props)


def hair_print(ctx):
    test = lambda path: ctx.roles.get(keyops.split_bone_path(path)[0]) in ("HAIR", "CLOTHES")  # noqa: E731
    return keyops.fingerprint(ctx.hero, test)


def chest_print(ctx):
    test = lambda path: ctx.roles.get(keyops.split_bone_path(path)[0]) == "CHEST"  # noqa: E731
    return keyops.fingerprint(ctx.hero, test)


class Captured:
    """jobs.start stand-in: keeps the follow-up job instead of running it."""

    def __init__(self):
        self.jobs, self.real = [], jobs.start

    def __enter__(self):
        def capture(_context, job, operator=None, modal=None):
            self.jobs.append(job)
            return {"FINISHED"}
        jobs.start = capture
        return self

    def __exit__(self, *_error):
        jobs.start = self.real


class Watch:
    """frame_change_post handler: was any mesh of `rig` visible while a frame was set?"""

    def __init__(self, rig):
        self.meshes = invariants.meshes_of(rig)
        self.frames = self.shown = 0

    def __call__(self, *_args):
        self.frames += 1
        self.shown += any(not mesh.hide_viewport for mesh in self.meshes)

    def __enter__(self):
        bpy.app.handlers.frame_change_post.append(self)
        return self

    def __exit__(self, *_error):
        bpy.app.handlers.frame_change_post.remove(self)


invariants.build_characters(WORK)
PATH30 = invariants.base_file(WORK, 30)
CLEAN30 = invariants.base_file(WORK, 30, seeded=False)
PATH60 = invariants.base_file(WORK, 60)

# ================================================================ J1: Esc in the Hair & cloth job
ctx = invariants.open_file(CLEAN30)
scene, hero = ctx.scene, ctx.hero
scene.ky_chest_bounce = False
scene.ky_motion_target = "BOTH"
jobs.run_sync(sway_spring.make_spring_job(bpy.context, hero, "BOTH", record=True))
before = hair_print(ctx)
fresh = not results.changed(scene, hero, results.SPRING)
with Captured() as captured:
    scene.frame_current = 1
    ok, text = press("kyoushvi.make_walk_cycle")
names = [job.name for job in captured.jobs]
check("J1 Make Walk starts one follow-up job named after the walk", ok and names == ["Walk: hair & cloth"],
      (text, names))
runner = jobs.begin(captured.jobs[0], undo=False, log=True)
for _ in range(3):
    runner.tick(jobs.TICK_SECONDS)
runner.cancel("Esc")
check("J1 Esc: the hair keys are as before and Hair & cloth now offers Update Spring",
      fresh and runner.state == "CANCELLED" and hair_print(ctx) == before
      and results.changed(scene, hero, results.SPRING), (runner.state, results.changed(scene, hero, results.SPRING)))
ok, text = press("kyoushvi.bake_spring")
check("J1 ... and Update Spring brings it in step again", ok and not results.changed(scene, hero, results.SPRING),
      text)

# ================================================================ J2: chest re-bake as steps, others hidden
ctx = invariants.open_file(PATH30)
scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
ok_c, text_c = press("kyoushvi.bake_chest")
span = results.chest_span(hero)
scene.ky_ragdoll_length = 24
scene.frame_current = 60
with Captured() as captured, Watch(twin) as during_ragdoll:
    ok_r, text_r = press("kyoushvi.make_ragdoll")
check("J2 Make Ragdoll steps its frames with the other character's meshes hidden",
      ok_r and during_ragdoll.frames > 24 and during_ragdoll.shown <= 3,   # the frame put back at the end

      (text_r, during_ragdoll.frames, during_ragdoll.shown))
chest_before = chest_print(ctx)
check("J2 the chest re-bake is part of the follow-up job, not done inside Make Ragdoll",
      ok_c and span and [job.name for job in captured.jobs] == ["Ragdoll: hair & cloth"]
      and chest_print(ctx) == chest_before, (text_c, [job.name for job in captured.jobs]))
runner = jobs.begin(captured.jobs[0], undo=False, log=True)
with Watch(twin) as during_chest:
    ticks = 0
    while runner.running:
        runner.tick(0.0)     # one step per tick
        ticks += 1
# Since X-01 (D-11, 27 Nov 2026) the follow-up re-bakes only the frames the ragdoll changed plus a decay tail, not
# the whole chest: one step per re-baked frame means at least the ragdoll's 24 frames, at most the full chest span.
check("J2 ... one frame per step (%d steps, ragdoll 24 frames, chest %d frames), the other character hidden while "
      "stepping" % (ticks, span[1] - span[0] + 1),
      runner.state == "FINISHED" and 24 <= ticks <= span[1] - span[0] + 1 + 2 and during_chest.shown <= 3
      and chest_print(ctx) != chest_before, (runner.state, ticks, during_chest.shown))

# ================================================================ J3: Copy Motion with hair, tick budget
ctx = invariants.open_file(PATH60)
scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
scene.ky_motion_target = "BOTH"
jobs.run_sync(sway_spring.make_spring_job(bpy.context, hero, "BOTH", record=True))
job = copy_motion.copy_job(bpy.context, twin, hero, scene.frame_start, scene.frame_end, hair=True)
runner = jobs.begin(job, undo=False, log=True)
started = time.perf_counter()
longest, steps = 0.0, 0
while runner.running:
    before = runner.text
    tick = time.perf_counter()
    runner.tick(0.0)          # one step per tick: the step's own length
    if "hair & cloth" in before or "chest frame" in before or "hair & cloth" in runner.text:
        longest = max(longest, time.perf_counter() - tick)
        steps += 1
facts = runner.result or {}
check("J3 Copy Motion with hair & cloth over %d frames: %d steps for hair, cloth and chest, the longest %.3f s"
      % (scene.frame_end - scene.frame_start + 1, steps, longest),
      runner.state == "FINISHED" and "hair & cloth" in (facts.get("hair") or []) and steps > 300 and longest < 0.3,
      (runner.state, facts.get("hair"), facts.get("problem"), round(time.perf_counter() - started, 2)))

# ================================================================ J4: the frame rate is a walk setting
ctx = invariants.open_file(PATH30)
scene, hero = ctx.scene, ctx.hero
scene.frame_current = 1
ok, text = press("kyoushvi.make_walk_cycle")
made_fps = (results.record(hero, results.WALK) or {}).get("settings", {}).get("fps")
seen = len(activity.history())
shorts_ready.set_frame_rate(scene, 60)
said = " / ".join(record["text"] for record in activity.history()[seen:])
check("J4 a walk made at 30 fps records the rate, and at 60 fps the Motion header offers Update Walk",
      ok and made_fps == 30.0 and results.changed(scene, hero, results.WALK), (made_fps, text))
check("J4 ... Activity names the walk that now plays at another speed", "Walk on Hero" in said, said)
shorts_ready.set_frame_rate(scene, 30)
check("J4 ... back at 30 fps nothing is out of date", not results.changed(scene, hero, results.WALK))
entry = results.record(hero, results.WALK)
entry["settings"].pop("fps")
results.remember(hero, results.WALK, entry)
shorts_ready.set_frame_rate(scene, 60)
check("J4 ... a walk recorded before the rate was recorded does not light a false Update",
      not results.changed(scene, hero, results.WALK))

# ================================================================ J5: records from before S1-30
ctx = invariants.open_file(PATH30)
scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
scene.frame_current = 1
ok_w, _text = press("kyoushvi.make_walk_cycle")
character.pick(bpy.context, twin)
ok_i, _text = press("kyoushvi.make_idle")
character.pick(bpy.context, hero)
walk = results.record(hero, results.WALK)
style = walk["settings"]["style"]
walk["settings"]["cycle"] = 20                    # frames, as an older Animate recorded it
walk["settings"].pop("fps", None)
results.remember(hero, results.WALK, walk)
rig_settings.set(hero, rig_settings.key_of("ky_walk_cycle"), walk_generator.legacy_cycle(20, style), scene=scene)
idle = results.record(twin, results.IDLE)
idle["settings"]["breath"] = 60
idle["settings"].pop("fps", None)
results.remember(twin, results.IDLE, idle)
rig_settings.set(twin, rig_settings.key_of("ky_idle_breath"), anti_stiff.legacy_breath(60), scene=scene)
old = WORK / "old_records.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(old), copy=True, check_existing=False)
seen = len(activity.history())
ctx = invariants.open_file(old)
scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
lines = [record["text"] for record in activity.history()[seen:] if "in seconds" in record["text"]]
walk_now = results.changed(scene, hero, results.WALK)
character.pick(bpy.context, twin)
idle_now = results.changed(scene, twin, results.IDLE)
character.pick(bpy.context, hero)
check("J5 an old walk (cycle 20 frames) and idle (breath 60 frames): no false Update after the file opens",
      ok_w and ok_i and not walk_now and not idle_now,
      (walk_now, idle_now, results.record(hero, results.WALK)["settings"].get("cycle"),
       results.record(twin, results.IDLE)["settings"].get("breath")))
check("J5 ... the records hold seconds now",
      abs(results.record(hero, results.WALK)["settings"]["cycle"] - walk_generator.legacy_cycle(20, style)) < 1e-3
      and abs(results.record(twin, results.IDLE)["settings"]["breath"] - 2.0) < 1e-6)
pieces = [piece.strip() for line in lines for piece in line.split(";")]
check("J5 ... the upgrade line says each change once", lines and len(pieces) == len(set(pieces)), lines)

failed = [name for name, ok in RESULTS if not ok]
print("SUMMARY %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
if failed:
    sys.exit(1)
