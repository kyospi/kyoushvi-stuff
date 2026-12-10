# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.4 Walk Generator on a minimal Rigify-like rig (no game assets).

Spec: docs/kyoushvi/specs/F2.4.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f2_4_walk_generator_blender.py
"""
import math
import sys
import time
from pathlib import Path

import addon_utils
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import walk_generator as walk  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)


def make_rig(name, with_feet=True):
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    layout = {"root": ((0, 0, 0), (0, 0.3, 0), None), "torso": ((0, 0, 1.0), (0, 0.2, 1.0), "root"),
              "upper_arm_parent.L": ((0.2, 0, 1.4), (0.2, 0, 1.5), "torso"),
              "upper_arm_parent.R": ((-0.2, 0, 1.4), (-0.2, 0, 1.5), "torso"),
              "upper_arm_fk.L": ((0.2, 0, 1.4), (0.5, 0.05, 1.1), "torso"),   # rolled, pointing down and out
              "upper_arm_fk.R": ((-0.2, 0, 1.4), (-0.5, 0.05, 1.1), "torso")}
    if with_feet:
        layout["foot_ik.L"] = ((0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root")
        layout["foot_ik.R"] = ((-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root")
    for bone_name, (head, tail, parent) in layout.items():
        bone = bones.new(bone_name)
        bone.head, bone.tail = head, tail
        bone.parent = bones[parent] if parent else None
    bones["upper_arm_fk.L"].roll = 0.7
    bpy.ops.object.mode_set(mode="OBJECT")
    for side in ("L", "R"):
        rig.pose.bones["upper_arm_parent." + side]["IK_FK"] = 0.0
    return rig


rig = make_rig("HeroRig")
bones = rig.pose.bones
HEIGHT = 1.0
params = dict(walk.STYLES["CASUAL"])


def world(bone_name, frame):
    scene.frame_set(int(frame), subframe=frame - int(frame))
    bone = bones[bone_name]
    return rig.matrix_world @ bone.matrix @ Vector((0, 0, 0))


def key_count():
    return sum(len(curve.keyframe_points) for curve in action_fcurves(rig))


# ---- K1 / K2: in place ----
started = time.perf_counter()
facts = walk.make_walk(rig, 1, params, forward=False, cycles=3)
elapsed = time.perf_counter() - started
cycle = facts["cycle"]
check("K1 the walk is written in under a second", elapsed < 1.0, "%.3f s" % elapsed)
paths = {curve.data_path for curve in action_fcurves(rig)}
check("K1 keys land on torso, both feet and both arms",
      all(any(name in path for path in paths) for name in ("torso", "foot_ik.L", "foot_ik.R", "upper_arm_fk.L", "upper_arm_fk.R")),
      sorted(paths))
check("K2 in place: the root gets no keyframes", not any('"root"' in path for path in paths))
gaps = [(world(name, 1) - world(name, 1 + cycle)).length for name in ("torso", "foot_ik.L", "foot_ik.R")]
check("K2 in place: the pose repeats after one cycle (within 1 mm)", max(gaps) < 0.001, gaps)
scene.frame_set(1)
start_rot = bones["upper_arm_fk.L"].rotation_quaternion.copy()
scene.frame_set(1 + cycle)
# Q-01 (MOTION-09): every cycle varies a little (seeded), so the arm comes back near, not exactly to, its pose.
arm_gap = math.degrees(start_rot.rotation_difference(bones["upper_arm_fk.L"].rotation_quaternion).angle)
check("K2 in place: the arm comes back to its pose after one cycle, give or take a little variation (under 3 degrees)",
      arm_gap < 3.0, "%.2f degrees" % arm_gap)
check("the arms are switched to FK for the swing", bones["upper_arm_parent.L"]["IK_FK"] == 1.0)

# ---- K4: sliders ----
lift = max(world("foot_ik.L", 1 + cycle * step / 100.0).z for step in range(101)) - 0.1
check("K4 the highest lift of a foot equals Step Height", abs(lift - params["step_height"] * HEIGHT) < 0.003,
      "%.4f vs %.4f" % (lift, params["step_height"] * HEIGHT))
front, back = world("foot_ik.L", 1).y, world("foot_ik.L", 1 + cycle / 2).y
check("K4 a planted foot travels one Stride from front to back", abs(abs(front - back) - params["stride"] * HEIGHT) < 0.001,
      abs(front - back))
check("K4 the left foot starts in front (the character faces -Y)", front < back)
arm_start = world("upper_arm_fk.L", 1)
scene.frame_set(1)
left_tail = (rig.matrix_world @ bones["upper_arm_fk.L"].tail).y
right_tail = (rig.matrix_world @ bones["upper_arm_fk.R"].tail).y
check("K4 arms swing opposite to the legs (left foot forward, left arm back)", left_tail > right_tail,
      (left_tail, right_tail))

rest_tail_z = rig.data.bones["upper_arm_fk.L"].tail_local.z
check("the arms hang lower than the A-pose they rest in",
      (rig.matrix_world @ bones["upper_arm_fk.L"].tail).z < rest_tail_z - 0.05
      and (rig.matrix_world @ bones["upper_arm_fk.R"].tail).z < rest_tail_z - 0.05)

# ---- K6: re-running replaces the old walk ----
count = key_count()
walk.make_walk(rig, 1, params, forward=False, cycles=3)
check("K6 running again does not pile up keyframes", key_count() == count, (count, key_count()))
taller = dict(params, step_height=0.3)
walk.make_walk(rig, 1, taller, forward=False, cycles=3)
lift = max(world("foot_ik.L", 1 + cycle * step / 100.0).z for step in range(101)) - 0.1
check("K6 a changed slider replaces the old motion", abs(lift - 0.3) < 0.005, lift)

# ---- K3: forward, no foot sliding ----
facts = walk.make_walk(rig, 1, params, forward=True, cycles=3)
stride = params["stride"] * HEIGHT
travel = (world("root", facts["end"]) - world("root", 1)).length
# Q-01 (MOTION-09): a Forward walk starts from rest and ends in a contact pose, so the first and last steps are
# shorter than the two strides of every cycle in between.
check("K3 forward: the root travels what the walk reports: more than 2 strides per cycle for all but one cycle, "
      "less than for all of them",
      abs(travel - facts["travelled"]) < 0.001 and 2 * stride * 2 < travel < 2 * stride * 3,
      (round(travel, 4), facts["travelled"]))
speeds = [(world("root", f + 1) - world("root", f)).length for f in (1, facts["end"] - 1)]
middle = int((1 + facts["end"]) / 2)
full = (world("root", middle + 1) - world("root", middle)).length
check("K3 forward: the root starts and ends at rest (its first and last frame move under a tenth of a full-speed one)",
      max(speeds) < 0.1 * full, (speeds, full))
check("K3 forward: the character moves toward -Y", world("root", facts["end"]).y < world("root", 1).y)
worst = 0.0
for index in range(3):
    for side, offset in (("L", 0.0), ("R", 0.5)):
        begin = 1 + (index + offset) * cycle
        if begin + cycle / 2 > facts["end"]:
            continue
        planted = [world("foot_ik." + side, begin + cycle / 2 * step / 20.0) for step in range(21)]
        worst = max(worst, max((point - planted[0]).length for point in planted))
check("K3 forward: a planted foot stays put in the world (under 1 mm)", worst < 0.001, "%.5f m" % worst)

# ---- K5: styles ----
check("K5 the four styles differ", len({tuple(sorted(style.items())) for style in walk.STYLES.values()}) == 4)
scene.ky_walk_style = "TIRED"
check("K5 choosing a style fills the sliders",
      abs(scene.ky_walk_stride - walk.STYLES["TIRED"]["stride"]) < 1e-6 and scene.ky_walk_cycle == walk.STYLES["TIRED"]["cycle"])

# ---- operator, K6 undo flag, K7 refusals ----
scene.frame_set(1)
bpy.context.view_layer.objects.active = rig
check("the operator writes a walk", bpy.ops.kyoushvi.make_walk_cycle() == {"FINISHED"})
check("K6 the operator can be undone", "UNDO" in walk.KYOUSHVI_OT_MakeWalkCycle.bl_options)
bad = make_rig("NoFeetRig", with_feet=False)
bpy.context.view_layer.objects.active = bad
try:
    result = bpy.ops.kyoushvi.make_walk_cycle()
except RuntimeError:
    result = {"CANCELLED"}
check("K7 a rig without foot controls is refused", result == {"CANCELLED"} and bad.animation_data is None)
for obj in (rig, bad):
    del obj["gacha_game"]
try:
    result = bpy.ops.kyoushvi.make_walk_cycle()
except RuntimeError:
    result = {"CANCELLED"}
check("K7 with no character the operator does nothing", result == {"CANCELLED"})

failed = [name for name, ok in RESULTS if not ok]
print("F2.4 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
