# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-03: bake.stepping and the job runner in Blender 5.2: fast frames, exact restore, Esc writes nothing.

Spec: docs/kyoushvi/specs/S1-03.md. Synthetic scene only (no harness characters): rig Hero with a vertex-group
constraint on a Geometry Nodes mesh, an IK goal parented to a mesh, a driver reading another mesh's shape key; heavy
meshes (Hero's and a second character's body, a prop), hair curves, text, a collection instance, a mesh hidden with
H, one already disabled in viewports and one linked from a library.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_03_jobs_blender.py

J1  needs(): exactly the objects Hero's evaluation depends on (parents, constraint targets, driver targets, the
    modifiers and node tree of a kept mesh)
J2  stepping hides every other geometry object; Hero's bones are bit-identical with and without it, and move
J3  stepping puts everything back exactly (visibility, H, modifiers, shape keys, frame, evaluated meshes), also on an
    exception, nested, with bare objects, with an object in Edit Mode and with an object removed inside the block
J4  frame stepping is much cheaper inside stepping (ms per frame, measured)
J5  run_sync of an 1800-frame dummy bake: keys equal the samples, foreign data unchanged, timing per frame
J6  cancel through the cancel hook (from a step, and between ticks as Esc does): every hash unchanged, commit never
    ran, meshes visible, ticks short enough for 5 repaints a second
J7  an error inside a step: raised (sync) or logged with its traceback (ticks); every hash unchanged
J8  the guard restores keys a job wrote too early; one job at a time; events: only Esc stops, only motion passes
J9  start() in background runs synchronously; another file opened or the add-on turned off mid-job stops the job
    before the data goes, with the meshes visible again
"""
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:500]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import activity, bake, jobs, keyops  # noqa: E402
from s1_03_scene import (FRAMES, HIDDEN, KEPT, NEEDED, REST_FRAME, Dummy, build, clear_dummy, link,  # noqa: E402
                         scene_state, tail_curves, visibility)

REPO = Path(__file__).resolve().parents[2]
check("J0a add-on loaded from this checkout",
      os.path.realpath(setup_wizard.__file__).startswith(os.path.realpath(str(REPO))), setup_wizard.__file__)
check("J0b kyoushvi.run_job is registered and idle", hasattr(bpy.types, "KYOUSHVI_OT_run_job")
      and not bpy.ops.kyoushvi.run_job.poll() and not jobs.busy())

TMP = tempfile.mkdtemp(prefix="s1_03_")
hero = build(TMP)
scene = bpy.context.scene
OBJ = bpy.data.objects

# ------------------------------------------------------------------------------------------------ J1
found = bake.needs([hero], scene)
expected = {OBJ[name] for name in NEEDED}
check("J1a needs(Hero) = Hero + Handle (vertex group target) + Feeder (node input) + Feeder2 (node tree) + Goal "
      "(IK) + Anchor (Goal's parent) + Dial (driver on its shape key)", found == expected,
      sorted(o.name for o in found ^ expected))
check("J1b needs() of a mesh follows its Armature modifier to the rig",
      OBJ["Hero"] in bake.needs([OBJ["HeroBody"]], scene))

# ------------------------------------------------------------------------------------------------ J2
before_visibility = visibility()
probe_frames = list(range(1, FRAMES + 1, 97)) + [FRAMES]
WATCH = ("grab", "reach", "spine", "head")


def read_bones(frame):
    return tuple(tuple(v for column in hero.pose.bones[name].matrix for v in column) for name in WATCH)


outside = []
for frame in probe_frames:
    scene.frame_set(frame)
    outside.append(read_bones(frame))
with bake.stepping(scene, [hero]) as stepping:
    hidden_inside = {obj.name for obj in stepping.hidden}
    really_hidden = {obj.name for obj in OBJ if obj.hide_viewport} - {"AlreadyHidden"}
    selected_during = sorted(o.name for o in bpy.context.view_layer.objects if o.select_get())
    inside = []
    for frame in probe_frames:
        scene.frame_set(frame)
        inside.append(read_bones(frame))
want_hidden = HIDDEN
check("J2a stepping hid every other geometry object (both characters' bodies, prop, hair curves, text, collection "
      "instance, the H-hidden mesh)", hidden_inside == want_hidden and really_hidden == want_hidden,
      sorted(hidden_inside ^ want_hidden))
check("J2b kept: the needed meshes; locked: the linked mesh; never touched: the one already disabled",
      {o.name for o in stepping.kept} == KEPT
      and [o.name for o in stepping.locked] == ["LinkedThing"]
      and before_visibility["AlreadyHidden"] == visibility()["AlreadyHidden"], stepping)
check("J2e hidden meshes lose their selection while hidden (Blender's rule) and get it back after",
      "HeroBody" not in selected_during and "Prop" not in selected_during
      and sorted(o.name for o in bpy.context.view_layer.objects if o.select_get()) == ["Handle", "HeroBody", "Prop"]
      and bpy.context.view_layer.objects.active == OBJ["HeroBody"], selected_during)
check("J2c Hero's bones are bit-identical with and without stepping (%d frames x %d bones)"
      % (len(probe_frames), len(WATCH)), inside == outside)
moved = {name: max(max(abs(a - b) for a, b in zip(first, last)) for first, last in [(outside[0][i], outside[k][i])
                                                                                for k in range(1, len(outside))])
         for i, name in enumerate(WATCH)}
check("J2d the needed bones really move over the shot (vertex group, IK, driver and keyed bone)",
      all(value > 0.05 for value in moved.values()), {k: round(v, 3) for k, v in moved.items()})

# ------------------------------------------------------------------------------------------------ J3
scene.frame_set(REST_FRAME[0], subframe=REST_FRAME[1])
base = scene_state()
base_visibility = visibility()
with bake.stepping(scene, [hero]):
    for frame in range(100, 130):
        scene.frame_set(frame)
check("J3a every hash back after a stepping block (visibility, H, frame 37.25, evaluated meshes, pose, curves)",
      scene_state() == base and visibility() == base_visibility and scene.frame_current_final == 37.25)

marker = RuntimeError("bake broke")
caught = None
try:
    with bake.stepping(scene, [hero]):
        scene.frame_set(500)
        raise marker
except RuntimeError as error:
    caught = error
check("J3b an exception inside the block: same exception raised, everything put back", caught is marker
      and scene_state() == base)

with bake.stepping(scene, [hero]) as outer:
    with bake.stepping(scene, [OBJ["Buddy"]]) as inner:
        inner_hidden = {o.name for o in inner.hidden}
    between = {name for name, (hidden, _h) in visibility().items() if hidden} - {"AlreadyHidden"}
check("J3c nested: the inner level hides only what is still visible and puts back only that",
      inner_hidden == KEPT and between == want_hidden
      and scene_state() == base, (sorted(inner_hidden), sorted(between)))

body = OBJ["HeroBody"]
with bake.stepping(scene, [hero], bare=[body]) as state:
    bare_during = (body.hide_viewport, [m.show_viewport for m in body.modifiers],
                   [b.mute for b in body.data.shape_keys.key_blocks])
    doomed = OBJ["Title"]
    bpy.data.objects.remove(doomed, do_unlink=True)
check("J3d bare: kept visible with modifiers off and shape keys muted while stepping",
      bare_during == (False, [False] * 3, [True, True]), bare_during)
check("J3e an object removed inside the block counts as gone; the rest is put back", state.gone == 1
      and [m.show_viewport for m in body.modifiers] == [True] * 3
      and [b.mute for b in body.data.shape_keys.key_blocks] == [False, False]
      and all(not OBJ[name].hide_viewport for name in want_hidden - {"Title"}))
link(bpy.data.objects.new("Title", bpy.data.curves.new("TitleData2", type="FONT")))
scene.frame_set(REST_FRAME[0], subframe=REST_FRAME[1])
base = scene_state()

prop = OBJ["Prop"]
prop.select_set(True)
bpy.context.view_layer.objects.active = prop
bpy.ops.object.mode_set(mode="EDIT")
with bake.stepping(scene, [hero]) as state:
    edit_kept = prop in state.kept and not prop.hide_viewport
bpy.ops.object.mode_set(mode="OBJECT")
bpy.context.view_layer.objects.active = OBJ["HeroBody"]
check("J3f an object in Edit Mode stays visible (kept), and is put back unchanged", edit_kept
      and scene_state() == base)

# ------------------------------------------------------------------------------------------------ J4
def per_frame(frames, inside_stepping):
    def run():
        started = time.perf_counter()
        for frame in frames:
            scene.frame_set(frame)
            hero.pose.bones["grab"].matrix.copy()
        return (time.perf_counter() - started) / len(frames) * 1000.0
    if inside_stepping:
        with bake.stepping(scene, [hero]):
            return run()
    return run()


per_frame(range(1, 5), False)   # warm caches
without = per_frame(range(200, 260), False)
with_stepping = per_frame(range(300, 360), True)
check("J4 stepping makes a frame at least 3x cheaper with heavy meshes: %.1f -> %.1f ms per frame"
      % (without, with_stepping), with_stepping * 3.0 <= without, (round(without, 2), round(with_stepping, 2)))
scene.frame_set(REST_FRAME[0], subframe=REST_FRAME[1])


# ------------------------------------------------------------------------------------------------ J5
foreign = scene_state(skip_curves=tail_curves, skip_bones=("tail",))
dummy = Dummy()
started = time.perf_counter()
result = jobs.run_sync(dummy.job)
took = time.perf_counter() - started
curves = {c.array_index: c for c in keyops.fcurves(hero) if c.data_path == 'pose.bones["tail"].rotation_quaternion'}
spots = dummy.frames[::37] + [dummy.frames[-1]]
scene.frame_set(1)
worst = 0.0
for frame in spots:
    scene.frame_set(frame)
    head = hero.pose.bones["head"].matrix.to_quaternion()
    worst = max(worst, max(abs(curves[i].evaluate(frame) - head[i]) for i in range(4)))
scene.frame_set(REST_FRAME[0], subframe=REST_FRAME[1])
check("J5a run_sync baked %d frames in %.2f s (%.2f ms per frame, 1 ms of it the dummy solver) with the heavy "
      "meshes hidden" % (result, took, took / FRAMES * 1000.0), result == FRAMES and dummy.commits == 1 and took < 60
      and set(dummy.hidden_seen) == want_hidden)
check("J5b the tail keys equal the head as it was sampled (max error %.2e over %d frames)" % (worst, len(spots)),
      len(curves) == 4 and all(len(c.keyframe_points) == FRAMES for c in curves.values()) and worst < 1e-5)
check("J5c everything but the tail's own curves is unchanged (hash of all foreign data, meshes visible again)",
      scene_state(skip_curves=tail_curves, skip_bones=("tail",)) == foreign and visibility() == base_visibility)
clear_dummy()
check("J5d Clear of the dummy bake gives back the scene from before it, hash for hash", scene_state() == base)

# ------------------------------------------------------------------------------------------------ J6
dummy = Dummy(cancel_at=900)
outcome = jobs.start(bpy.context, dummy.job)
last = activity.history()[-1]
check("J6a cancel hook from frame 900 (sync start): CANCELLED, commit never ran, every hash unchanged",
      outcome == {"CANCELLED"} and dummy.commits == 0 and scene_state() == base and not jobs.busy(), outcome)
check("J6b Activity says it stopped and that nothing changed", last["level"] == "INFO"
      and last["text"] == "Dummy Bake stopped at 50 % (test). Nothing was changed", last)

dummy = Dummy()
runner = jobs.begin(dummy.job)
tick_seconds = []
mid_hidden = None
while runner.running and runner.done < 600:
    started = time.perf_counter()
    runner.tick(jobs.TICK_SECONDS)
    tick_seconds.append(time.perf_counter() - started)
    mid_hidden = body.hide_viewport
esc_at = time.perf_counter()
stopped = jobs.cancel("Esc")
esc_took = time.perf_counter() - esc_at
check("J6c between ticks the meshes stay hidden and the job is partly done (%d/%d frames after %d ticks)"
      % (runner.done, runner.total, len(tick_seconds)), mid_hidden is True and 600 <= runner.done < FRAMES)
median_tick = statistics.median(tick_seconds)
check("J6d every tick is short enough for 5 repaints a second: longest %.0f ms, median %.0f ms (budget %.0f ms, "
      "%.1f frames per tick)" % (max(tick_seconds) * 1000, median_tick * 1000, jobs.TICK_SECONDS * 1000,
                                 runner.done / len(tick_seconds)),
      max(tick_seconds) <= 0.2 and median_tick <= jobs.TICK_SECONDS + 0.02)
check("J6e Esc between ticks: stopped in %.0f ms (under 1 s), commit never ran, every hash unchanged"
      % (esc_took * 1000), stopped and esc_took < 1.0 and runner.state == jobs.CANCELLED and dummy.commits == 0
      and scene_state() == base and not jobs.busy() and not body.hide_viewport)

# ------------------------------------------------------------------------------------------------ J7
dummy = Dummy(fail_at=500)
caught = None
try:
    jobs.run_sync(dummy.job)
except ValueError as error:
    caught = error
check("J7a a step's error is raised by run_sync; meshes visible, every hash unchanged, no job left",
      caught is not None and "frame 500" in str(caught) and scene_state() == base and not jobs.busy())
dummy = Dummy(fail_at=300)
runner = jobs.begin(dummy.job)
while runner.tick():
    pass
last = activity.history()[-1]
check("J7b in ticks (the operator's way) the error is logged with its traceback, nothing changed",
      runner.state == jobs.FAILED and last["level"] == "ERROR"   # S1-04: a red ERROR line, not a warning
      and "Dummy Bake stopped with an error: ValueError: dummy bake broke at frame 300" in last["text"]
      and "Traceback" in last.get("details", "") and scene_state() == base, last)

# ------------------------------------------------------------------------------------------------ J8
unguarded = Dummy(early_key_at=100, cancel_at=200)
jobs.start(bpy.context, unguarded.job)
leaked = scene_state() != base
keyops.remove_fcurves(hero, lambda curve: curve.data_path == 'pose.bones["tail"].location')
left_behind = tuple(hero.pose.bones["tail"].location)   # a removed curve leaves its last value on the bone
hero.pose.bones["tail"].location = (0.0, 0.0, 0.0)
scene.frame_set(REST_FRAME[0], subframe=REST_FRAME[1])
guarded = Dummy(early_key_at=100, cancel_at=200, guard=True)
jobs.start(bpy.context, guarded.job)
check("J8a guard: a key written too early is taken back on Esc with the value it left on the bone; without the "
      "guard both stay", leaked and left_behind == (0.0, 0.0, 0.75) and scene_state() == base, (leaked, left_behind))

first = jobs.begin(Dummy().job)
second = Dummy()
refused = jobs.start(bpy.context, second.job)
warning = activity.history()[-1]
busy_errors = []
for attempt in (lambda: jobs.begin(Dummy().job), lambda: jobs.run_sync(Dummy().job)):
    try:
        attempt()
        busy_errors.append("ran")
    except jobs.Busy:
        busy_errors.append("busy")
jobs.cancel()
check("J8b a second job is refused while one runs (start, begin, run_sync), and said so",
      refused == {"CANCELLED"} and busy_errors == ["busy", "busy"] and second.commits == 0
      and warning["level"] == "WARNING" and "still busy with Dummy Bake" in warning["text"], (refused, busy_errors))
check("J8c after it stops, the next job runs", jobs.run_sync(Dummy(frames=range(1, 11)).job) == 10)
clear_dummy()

all_types = [item.identifier for item in bpy.types.Event.bl_rna.properties["type"].enum_items]
values = [item.identifier for item in bpy.types.Event.bl_rna.properties["value"].enum_items]
wrong = [(kind, value) for kind in all_types for value in values
         if jobs.event_action(kind, value) != {("ESC", "PRESS"): jobs.CANCEL}.get(
             (kind, value), jobs.TICK if kind == "TIMER" else jobs.PASS if kind in ("MOUSEMOVE", "INBETWEEN_MOUSEMOVE")
             else jobs.SWALLOW)]
check("J8d of %d event types x %d values only Esc pressed stops, the timer ticks, motion passes; all else is eaten"
      % (len(all_types), len(values)), not wrong and len(all_types) > 100, wrong[:5])

# ------------------------------------------------------------------------------------------------ J9
dummy = Dummy(frames=range(1, 301))
outcome = jobs.start(bpy.context, dummy.job)
check("J9a background mode has a window, yet start() runs the job right away (no modal operator)",
      bpy.context.window is not None and outcome == {"FINISHED"} and dummy.commits == 1 and not jobs._ui
      and not jobs.busy())
clear_dummy()
check("J9a2 and the scene is as before once its keys are cleared", scene_state() == base)

saved = os.path.join(TMP, "scene.blend")
bpy.ops.wm.save_as_mainfile(filepath=saved, copy=True)
at_load = {}


def probe(*_args):
    at_load.update(body_hidden=bpy.data.objects["HeroBody"].hide_viewport, busy=jobs.busy())


bpy.app.handlers.load_pre.append(probe)
runner = jobs.begin(Dummy().job)
runner.tick()
runner.tick()
hidden_before_load = bpy.data.objects["HeroBody"].hide_viewport
bpy.ops.wm.open_mainfile(filepath=saved)
stop_line = next((r for r in reversed(activity.history()) if r["text"].startswith("Dummy Bake stopped")), {})
check("J9b another file opened mid-job: the job stopped first, meshes visible again before the load",
      hidden_before_load and at_load == {"body_hidden": False, "busy": False} and runner.state == jobs.CANCELLED
      and "another file was opened" in stop_line.get("text", ""), (at_load, stop_line.get("text")))

hero = bpy.data.objects["Hero"]
scene = bpy.context.scene
runner = jobs.begin(Dummy().job)
runner.tick()
hidden_mid = bpy.data.objects["HeroBody"].hide_viewport
addon_utils.disable("setup_wizard")
turned_off = (runner.state, jobs.busy(), bpy.data.objects["HeroBody"].hide_viewport, hasattr(bpy.types,
                                                                                               "KYOUSHVI_OT_run_job"))
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
check("J9c the add-on turned off mid-job: the job stops, meshes visible, operator gone; back after enabling",
      hidden_mid and turned_off == (jobs.CANCELLED, False, False, False) and hasattr(bpy.types, "KYOUSHVI_OT_run_job"),
      turned_off)

failed = [name for name, ok in RESULTS if not ok]
print("S1-03 jobs: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: " + ", ".join(failed))
