# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-13 chest safety and variety (ROADMAP-10 Q-13, audit SECONDARY-14; spec docs/kyoushvi/specs/Q-13.md).

Acceptance, measured by tools/kyoushvi/qa/q_13_chest_measure.py (its own skinning, never chest_bounce's model):
  A  stretch: at Chest Strength 3 no breast-weighted edge stretches or shrinks more than 12 % (the row), in a Female
     Happy walk, a jump keyed on the rig object (Make Chest) and a Groove dance, at 24/30/60 fps; the chest still
     moves. Synthetic Rigify rig with a graded breast mesh (q_13_chest_measure.build_test_chest: radius 7.5 cm,
     weight 1 inside 2.5 cm falling linearly to 0 at the rim, the rest on DEF-spine.003).
  B  Softness: the chest rings at 4 Hz at Softness 0, 3 Hz at 0.5 (the bounce of before) and 2 Hz at 1 (+-10 %), after a
     body step, at 24/30/60 fps (qa metrics.step_response).
  C  detune: the right side does what the left side does 0.5-1 frame later (side_lag), in a walk at 24/30/60 fps,
     with and without the mesh cap.
  D  key ledger: the user's breast keys inside a walk's frames come back exactly after Clear Walk; chest keys of a
     bake made before Q-13 are taken out by Clear Chest, the user's key outside stays.
  E  order: the chest is baked before the hair in Walk, Idle, Magic, Copy Motion's re-bake and Make Chest (+ hair).
  H  harness (R113_SKIP_HARNESS=1 skips): Changli, Yvonne, Nanally, Laevatain (read-only, never saved): Female Happy
     walk at Strength 3, stretch <= 12 % and side lag 0.5-1 frame.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_13_chest_blender.py
"""
import json
import os
import sys
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi" / "qa"))
RESULTS = []
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
FILES = {"Changli": "WUTHERING_WAVES/Changli_result.blend", "Yvonne": "ARKNIGHTS_ENDFIELD/Yvonne_result.blend",
         "Nanally": "NEVERNESS_TO_EVERNESS/Nanally_result.blend",
         "Laevatain": "runs2/AKE_LAEVATAIN_PMX/Laevatain_result.blend"}
STRETCH = 0.12            # the row: 12 %
LAG = (0.5, 1.0)          # the row: peaks 0.5-1 frame apart


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import metrics  # noqa: E402
import q_13_chest_measure as measure  # noqa: E402
from setup_wizard.kyoushvi import (character, chest_bounce, copy_motion, jobs, keyops, results,  # noqa: E402
                                   sway_spring)
from setup_wizard.kyoushvi.anim_utils import action_fcurves, write_location_keys  # noqa: E402


def fresh(fps, mesh=True, hair=False):
    bpy.ops.wm.read_homefile(use_empty=True)
    chest_bounce.forget_meshes()
    rig = measure.build_test_chest(fps)
    if not mesh:
        for obj in [o for o in bpy.data.objects if o.type == "MESH"]:
            bpy.data.objects.remove(obj, do_unlink=True)
    if hair:
        add_hair(rig)
    scene = bpy.context.scene
    reason = character.pick(bpy.context, rig)
    if reason:
        raise RuntimeError(reason)
    scene.frame_start, scene.frame_end = 1, int(round(3.0 * fps))
    scene.frame_set(1)
    scene.ky_chest_bounce, scene.ky_chest_bounce_strength = True, 3.0
    scene.ky_walk_style, scene.ky_walk_body = "HAPPY", "FEMALE"
    scene.ky_spring_collide = False
    return scene, rig


def add_hair(rig):
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    previous = edit["DEF-spine.006"]
    names = []
    for index in range(4):
        bone = edit.new("hair.%03d" % (index + 1))
        bone.head = previous.tail if index else (0.0, 0.08, edit["DEF-spine.006"].tail.z - 0.02)
        bone.tail = (bone.head[0], bone.head[1] + 0.02, bone.head[2] - 0.08)
        bone.parent = previous
        bone.use_connect = index > 0
        previous = bone
        names.append(bone.name)
    bpy.ops.object.mode_set(mode="OBJECT")
    collection = rig.data.collections.new("Hair")
    for name in names:
        collection.assign(rig.data.bones[name])


def frames(scene):
    return list(range(scene.frame_start, scene.frame_end + 1))


def worst(scene, rig, span=None):
    series = measure.stretch_series(scene, rig, span or frames(scene))
    return max(s.worst for s in series)


def lag_of(scene, rig):
    times = [scene.frame_start + 0.1 * i for i in range(int(10 * (scene.frame_end - scene.frame_start)))]
    heights = measure.side_heights(scene, rig, times)
    left, right = heights["breast.L"], heights["breast.R"]
    return measure.side_lag(left, right, 0.1), max(max(abs(v) for v in left), max(abs(v) for v in right))


# ---------------------------------------------------------------- A stretch, C detune
for fps in (24, 30, 60):
    scene, rig = fresh(fps)
    ok = "FINISHED" in bpy.ops.kyoushvi.make_walk_cycle()
    walk = worst(scene, rig)
    lag, moved = lag_of(scene, rig)
    check("A%d walk at Strength 3: no breast-weighted edge stretches past 12 %%, the chest still moves" % fps,
          ok and walk <= STRETCH and moved > 0.3, "worst %.1f %%, moves %.2f cm" % (100 * walk, moved))
    check("C%d walk: the right side 0.5-1 frame after the left (mesh cap on)" % fps,
          LAG[0] <= lag <= LAG[1], "lag %.2f frames" % lag)
    bpy.ops.kyoushvi.clear_walk()
    # a jump keyed on the rig object (Object Mode), then Make Chest
    for frame, height in ((1, 0.0), (int(0.4 * fps), 0.0), (int(0.7 * fps), 0.35), (int(1.0 * fps), 0.0)):
        rig.location.z = height
        rig.keyframe_insert("location", index=2, frame=frame)
    ok = "FINISHED" in bpy.ops.kyoushvi.bake_chest()
    jump = worst(scene, rig)
    check("A%d jump keyed on the rig object, Make Chest at Strength 3: within 12 %%" % fps,
          ok and jump <= STRETCH, "worst %.1f %%" % (100 * jump))
    bpy.ops.kyoushvi.clear_chest()
    for curve in [c for c in action_fcurves(rig) if c.data_path == "location"]:
        curve.keyframe_points.clear()
    rig.location = (0.0, 0.0, 0.0)
    # a Groove dance with the chest on the beat
    scene.ky_bounce_follow, scene.ky_bounce_bpm, scene.ky_bounce_style = False, 120.0, "GROOVE"
    ok = "FINISHED" in bpy.ops.kyoushvi.make_bounce()
    dance = worst(scene, rig)
    check("A%d Groove dance, chest on the beat at Strength 3: within 12 %%" % fps,
          ok and dance <= STRETCH, "worst %.1f %%" % (100 * dance))

    scene, rig = fresh(fps, mesh=False)
    bpy.ops.kyoushvi.make_walk_cycle()
    lag, moved = lag_of(scene, rig)
    check("C%d walk without a breast mesh: the right side 0.5-1 frame after the left, the limit of before" % fps,
          LAG[0] <= lag <= LAG[1] and moved > 2.0, "lag %.2f frames, moves %.2f cm" % (lag, moved))


# ---------------------------------------------------------------- B Softness
def ring_frequency(fps, softness):
    scene, rig = fresh(fps, mesh=False)
    scene.ky_chest_bounce_strength = 1.0
    scene.ky_chest_softness = softness
    torso = rig.pose.bones["torso"]
    step = int(round(1.0 * fps))
    for frame, z in ((1, 0.0), (step, 0.0), (step + 1, -0.02)):
        torso.location = (0.0, 0.0, z)
        torso.keyframe_insert("location", frame=frame)
    for curve in action_fcurves(rig):
        for point in curve.keyframe_points:
            point.interpolation = "CONSTANT"
    scene.frame_end = int(round(3.0 * fps))
    bpy.ops.kyoushvi.bake_chest()
    bone = rig.pose.bones["breast.L"]
    times, values = [], []
    for frame in range(1, scene.frame_end + 1):
        scene.frame_set(frame)
        times.append(frame / fps)
        values.append(bone.matrix.translation.z)
    return metrics.step_response(times, values, (step + 0.5) / fps).frequency


for fps in (24, 30, 60):
    found = {softness: ring_frequency(fps, softness) for softness in (0.0, 0.5, 1.0)}
    check("B%d Softness 0 rings at 4 Hz, 0.5 at 3 Hz, 1 at 2 Hz (+-10 %%)" % fps,
          all(abs(found[s] - hz) <= 0.1 * hz for s, hz in ((0.0, 4.0), (0.5, 3.0), (1.0, 2.0))),
          {s: round(f, 2) for s, f in found.items()})


# ---------------------------------------------------------------- D key ledger
scene, rig = fresh(30)
breast = rig.pose.bones["breast.L"]
for frame, z in ((10, 0.01), (40, -0.01), (150, 0.02)):
    breast.location = (0.0, 0.0, z)
    breast.keyframe_insert("location", frame=frame)
paths = keyops.transform_matcher(chest_bounce.chest_bones(rig))
before = keyops.fingerprint(rig, paths=paths)
bpy.ops.kyoushvi.make_walk_cycle()
covered = [round(p.co.x) for c in action_fcurves(rig) if c.data_path == breast.path_from_id("location")
           for p in c.keyframe_points]
bpy.ops.kyoushvi.clear_walk()
check("D1 the user's breast keys inside the walk come back exactly after Clear Walk (key ledger)",
      len(covered) > 3 * 20 and keyops.fingerprint(rig, paths=paths) == before, len(covered))

scene, rig = fresh(30, mesh=False)
breast = rig.pose.bones["breast.L"]
breast.location = (0.0, 0.0, 0.03)
breast.keyframe_insert("location", frame=200)
breast.keyframe_insert("location", frame=210)
# a bake as Chest Bounce made it before Q-13: keys written directly, the range on the control
for bone in chest_bounce.chest_bones(rig):
    write_location_keys(bone, [(frame, (0.0, 0.0, 0.001 * frame)) for frame in range(1, 61)])
    bone[chest_bounce._TAG] = json.dumps([[1.0, 60.0]])
bpy.ops.kyoushvi.clear_chest()
left = sorted({round(p.co.x) for c in action_fcurves(rig) if c.data_path == breast.path_from_id("location")
               for p in c.keyframe_points})
check("D2 a bake made before Q-13 is taken out by Clear Chest; the user's keys outside it stay",
      left == [200, 210], left)


# ---------------------------------------------------------------- E order
calls = []
real_chest, real_spring = chest_bounce.bake_steps, sway_spring.spring_steps


def chest_steps(*args, **kwargs):
    calls.append("chest")
    return (yield from real_chest(*args, **kwargs))


def spring_steps(*args, **kwargs):
    calls.append("hair")
    return (yield from real_spring(*args, **kwargs))


def order_of(action):
    del calls[:]
    action()
    firsts = []
    for name in calls:
        if name not in firsts:
            firsts.append(name)
    return firsts


chest_bounce.bake_steps, sway_spring.spring_steps = chest_steps, spring_steps
try:
    scene, rig = fresh(30, mesh=False, hair=True)
    # Magic first: it leaves hair that already has a spring alone (Q-04), so it bakes both only on a fresh rig
    orders = {"magic": order_of(lambda: bpy.ops.kyoushvi.magic())}
    bpy.ops.kyoushvi.undo_magic()
    bpy.ops.kyoushvi.bake_spring()
    orders["walk"] = order_of(lambda: bpy.ops.kyoushvi.make_walk_cycle())
    bpy.ops.kyoushvi.clear_walk()
    orders["idle"] = order_of(lambda: bpy.ops.kyoushvi.make_idle())
    bpy.ops.kyoushvi.clear_idle()
    orders["make chest"] = order_of(lambda: bpy.ops.kyoushvi.bake_chest())
    results.remember(rig, results.CHEST, {"settings": {"strength": 3.0}})
    orders["copy motion"] = order_of(lambda: jobs.run_sync(copy_motion.remake_secondary_steps(
        bpy.context, rig, {"chest": 3.0}, 1, 60)))
finally:
    chest_bounce.bake_steps, sway_spring.spring_steps = real_chest, real_spring
check("E the chest is baked before the hair in Walk, Idle, Make Chest, Magic and Copy Motion",
      all(found[:2] == ["chest", "hair"] for found in orders.values()), orders)


# ---------------------------------------------------------------- H harness characters
if os.environ.get("R113_SKIP_HARNESS") == "1":
    print("SKIP H harness characters (R113_SKIP_HARNESS=1)")
else:
    for name, relative in FILES.items():
        path = HARNESS / relative
        if not path.exists():
            print("SKIP H %s: %s not found" % (name, path))
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)   # read-only: never saved
        chest_bounce.forget_meshes()
        scene = bpy.context.scene
        rig = next(o for o in scene.objects if o.type == "ARMATURE" and chest_bounce.chest_bones(o))
        character.pick(bpy.context, rig)
        fps = scene.render.fps / scene.render.fps_base
        scene.frame_start, scene.frame_end = 1, int(round(3.0 * fps))
        scene.ky_chest_bounce, scene.ky_chest_bounce_strength = True, 3.0
        scene.ky_walk_style, scene.ky_walk_body = "HAPPY", "FEMALE"
        ok = "FINISHED" in bpy.ops.kyoushvi.make_walk_cycle()
        found = worst(scene, rig)
        times = [1 + 0.1 * i for i in range(int(10 * (scene.frame_end - 1)))]
        heights = measure.side_heights(scene, rig, times)
        names = list(heights)
        lag = measure.side_lag(heights[names[0]], heights[names[1]], 0.1)
        moved = max(max(abs(v) for v in values) for values in heights.values())
        check("H %s (%d fps) walk at Strength 3: stretch within 12 %%, the right side 0.5-1 frame after the left"
              % (name, fps), ok and found <= STRETCH and LAG[0] <= lag <= LAG[1],
              "worst %.1f %%, lag %.2f frames, moves %.2f cm" % (100 * found, lag, moved))

failed = [name for name, ok in RESULTS if not ok]
print("Q-13: %d checks, %d failed" % (len(RESULTS), len(failed)))
sys.exit(1 if failed else 0)
