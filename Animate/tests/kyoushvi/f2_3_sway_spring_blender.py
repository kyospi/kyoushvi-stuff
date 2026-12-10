# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.3: light sway (drivers) and baked spring bones, on a minimal rig (no game assets).

Spec: docs/kyoushvi/specs/F2.3.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f2_3_sway_spring_blender.py
"""
import sys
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
from setup_wizard.kyoushvi import sway_spring as motion  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
head = edit.new("head")
head.head, head.tail = (0, 0, 1.5), (0, 0, 1.7)
previous = head
for index in range(4):  # a strand of hair hanging down behind the head
    bone = edit.new("hair.%d" % index)
    bone.head = (0, 0.1, 1.6 - 0.15 * index)
    bone.tail = (0, 0.1, 1.45 - 0.15 * index)
    bone.parent = previous
    previous = bone
skirt = edit.new("skirt.0")
skirt.head, skirt.tail = (0.1, 0, 1.0), (0.1, 0, 0.8)
skirt.parent = head
bpy.ops.object.mode_set(mode="OBJECT")
hair_collection = rig.data.collections.new("Hair")
clothes_collection = rig.data.collections.new("Clothes")
for index in range(4):
    hair_collection.assign(rig.data.bones["hair.%d" % index])
clothes_collection.assign(rig.data.bones["skirt.0"])
bones = rig.pose.bones
TIP = "hair.3"


def tip(frame, bone=TIP):
    scene.frame_set(frame)
    return (rig.matrix_world @ bones[bone].tail).copy()


def drivers():
    return list(rig.animation_data.drivers) if rig.animation_data else []


chains = motion.chains(rig, "BOTH")
check("the hair strand and the skirt bone are found as two chains",
      sorted(len(chain) for chain in chains) == [1, 4], [[b.name for b in chain] for chain in chains])
check("the target choice narrows it down", len(motion.chains(rig, "HAIR")) == 1 and len(motion.chains(rig, "CLOTHES")) == 1)

# ---- K1 / K2: sway ----
rest_tip = tip(1)
count = motion.add_sway(rig, "HAIR", strength=1.0, speed=1.0)
scene.frame_set(2)
check("K1 one driver per hair bone, and none on the clothes", count == 4 and len(drivers()) == 4)
check("K1 the drivers are valid", all(curve.driver.is_valid for curve in drivers()),
      [curve.driver.expression for curve in drivers() if not curve.driver.is_valid])
positions = [tip(frame) for frame in range(1, 49, 4)]
travel = max((point - rest_tip).length for point in positions)
check("K1 the tip of the strand moves while the animation plays", travel > 0.01, "%.4f m" % travel)
root_peak = max(range(1, 49), key=lambda f: (scene.frame_set(f), bones["hair.0"].matrix.to_quaternion().x)[1])
tip_peak = max(range(1, 49), key=lambda f: (scene.frame_set(f), bones["hair.3"].rotation_quaternion.x)[1])
check("K1 bones further down the strand swing later", root_peak != tip_peak, (root_peak, tip_peak))
motion.add_sway(rig, "HAIR", strength=2.0, speed=1.0)
double = max((tip(frame) - rest_tip).length for frame in range(1, 49, 4))
check("K2 doubling Strength roughly doubles the swing", 1.6 < double / travel < 2.4, double / travel)
check("K2 adding sway twice does not stack drivers", len(drivers()) == 4)
removed = motion.remove_sway(rig, "HAIR")
check("K2 Remove deletes the drivers and straightens the strand",
      removed == 4 and not drivers() and (tip(7) - rest_tip).length < 1e-5)

# ---- K3 / K4 / K5: spring ----
head_bone = bones["head"]
# The head stands still until frame 5, then moves 0.5 m by frame 14. Until L-spring2 it moved from frame 1: a bake
# starts with the body's speed there (the motion was going on, SECONDARY-12) and steady travel drags no hair since
# Q-10 (SECONDARY-01), so that lag at frame 6 only came from a 24 fps rounding of the first step (1.11 instead of
# 1.33 m/s). Five frames into a move that starts inside the bake is the hair's inertia this check means.
for frame, x in ((1, 0.0), (5, 0.0), (14, 0.5), (60, 0.5)):
    head_bone.location = (x, 0.0, 0.0)
    head_bone.keyframe_insert("location", frame=frame)
for curve in action_fcurves(rig):
    for point in curve.keyframe_points:
        point.interpolation = "LINEAR"
MOVING = 10   # five frames after the head starts moving
rigid = {frame: tip(frame) for frame in (MOVING, 60)}  # where the tip would be with no spring


def bake(preset):
    stiffness, damping, gravity = motion.PRESETS[preset]
    return motion.bake_spring(rig, scene, "HAIR", 1, 60, stiffness, damping, gravity)


baked = bake("HAIR")
hair_lag = rigid[MOVING].x - tip(MOVING).x
check("K3 while the head moves, the tip of the strand lags behind", hair_lag > 0.02, "%.4f m" % hair_lag)
# W-04: the swing is checked as it dies out, not at one frame. Lively still rings 2 s after the stop, and frame 60
# alone passed or failed on where the swing was then (1.1 cm at frame 60 but 6 cm at frame 47 before W-04)
first_swing = max(abs(rigid[60].x - tip(frame).x) for frame in range(14, 30))
late_swing = max(abs(rigid[60].x - tip(frame).x) for frame in range(45, 61))
check("K3 once the head stops, the tip comes back near its rigid place (gravity aside)",
      late_swing < 0.07 and late_swing < 0.4 * first_swing, "%.4f m late, %.4f m first" % (late_swing, first_swing))
lengths = [(bones[TIP].tail - bones[TIP].head).length for frame in (3, 6, 20) if scene.frame_set(frame) is None]
check("K3 the bones keep their length", max(lengths) - min(lengths) < 1e-4, lengths)
keyed = {curve.data_path.split('"')[1] for curve in action_fcurves(rig) if "rotation_quaternion" in curve.data_path}
check("K5 only the hair bones get rotation keys", baked == 4 and keyed == {"hair.%d" % i for i in range(4)}, sorted(keyed))
key_total = sum(len(curve.keyframe_points) for curve in action_fcurves(rig))
bake("SOFT")
soft_lag = rigid[MOVING].x - tip(MOVING).x
bake("STIFF")
stiff_lag = rigid[MOVING].x - tip(MOVING).x
check("K4 the Stiff preset lags less than Soft", 0.0 <= stiff_lag < soft_lag * 0.8, (stiff_lag, soft_lag))
# D-5 (Q-06): Every-frame keys is off by default, so each Feel keeps only the keys its swing needs (their number
# differs per Feel); baking the first Feel again gives its keys back, not more.
bake("HAIR")
check("K5 baking again replaces the old keys", sum(len(c.keyframe_points) for c in action_fcurves(rig)) == key_total,
      (sum(len(c.keyframe_points) for c in action_fcurves(rig)), key_total))
removed = motion.clear_spring(rig, "HAIR")
left = [c for c in action_fcurves(rig) if "rotation_quaternion" in c.data_path and len(c.keyframe_points)]
check("K5 Clear deletes the spring keys and straightens the strand",
      removed > 0 and not left and (tip(MOVING) - rigid[MOVING]).length < 1e-5, (removed, len(left)))
check("K5 the head's own animation is untouched", abs(tip(60).x - rigid[60].x) < 1e-5)

# A violent move: the strand may bend, but never flips over.
for frame, x in ((1, 0.0), (3, 3.0), (60, 3.0)):
    head_bone.location = (x, 0.0, 0.0)
    head_bone.keyframe_insert("location", frame=frame)
bake("SOFT")
import math  # noqa: E402
bend = 0.0
for frame in range(1, 30):
    scene.frame_set(frame)
    bend = max(bend, max(2 * math.acos(min(1.0, abs(bones["hair.%d" % i].rotation_quaternion.w))) for i in range(4)))
check("a violent move bends each bone by at most the limit", bend <= motion.MAX_SPRING_ANGLE * 2 + 0.01,
      "%.1f degrees" % math.degrees(bend))
motion.clear_spring(rig, "HAIR")

# B-14: a strand that forks. The branch hangs from a bone that springs too; it must follow the
# sprung parent, not the still one, or its bend adds to the parent's (up to 100 degrees seen on NTE/PMX).
fork = bpy.data.objects.new("ForkRig", bpy.data.armatures.new("ForkRig"))
scene.collection.objects.link(fork)
bpy.context.view_layer.objects.active = fork
bpy.ops.object.mode_set(mode="EDIT")
fork_edit = fork.data.edit_bones
fork_head = fork_edit.new("head")
fork_head.head, fork_head.tail = (0, 0, 1.5), (0, 0, 1.7)
layout = {"strand.0": ((0, 0.1, 1.6), (0, 0.1, 1.45), "head"), "strand.1": ((0, 0.1, 1.45), (0, 0.1, 1.3), "strand.0"),
          "strand.2": ((0, 0.1, 1.3), (0, 0.1, 1.15), "strand.1"),
          "branch.0": ((0, 0.1, 1.45), (0.05, 0.15, 1.3), "strand.0"),
          "branch.1": ((0.05, 0.15, 1.3), (0.1, 0.2, 1.15), "branch.0")}
for name, (start, end, parent) in layout.items():
    bone = fork_edit.new(name)
    bone.head, bone.tail = start, end
    bone.parent = fork_edit[parent]
bpy.ops.object.mode_set(mode="OBJECT")
fork_hair = fork.data.collections.new("Hair")
for name in layout:
    fork_hair.assign(fork.data.bones[name])
fork_bones = fork.pose.bones
check("B-14 the fork is split into the strand and a branch chain",
      sorted(len(chain) for chain in motion.chains(fork, "HAIR")) == [2, 3],
      [[b.name for b in chain] for chain in motion.chains(fork, "HAIR")])
for frame, x in ((1, 0.0), (3, 3.0), (60, 3.0)):
    fork_bones["head"].location = (x, 0.0, 0.0)
    fork_bones["head"].keyframe_insert("location", frame=frame)
up = Vector((0.0, 1.0, 0.0))
still = {}
for frame in range(1, 30):
    scene.frame_set(frame)
    for name in layout:
        still[frame, name] = (fork_bones[name].matrix.to_3x3() @ up).normalized()
motion.bake_spring(fork, scene, "HAIR", 1, 60, *motion.PRESETS["SOFT"])
worst = (0.0, "")
for frame in range(1, 30):
    scene.frame_set(frame)
    for name in layout:
        angle = math.degrees(still[frame, name].angle((fork_bones[name].matrix.to_3x3() @ up).normalized()))
        worst = max(worst, (angle, name))
check("B-14 no bone of a forked strand bends further than the limit from where it would be without spring",
      worst[0] <= math.degrees(motion.MAX_SPRING_ANGLE) + 0.5, "%.1f deg (%s)" % worst)
branch_root, parent_bone = fork_bones["branch.0"], fork_bones["strand.0"]
scene.frame_set(4)
joint_gap = (branch_root.head - parent_bone.tail).length
check("B-14 the branch stays attached to its sprung parent", joint_gap < 1e-4, "%.6f m" % joint_gap)
bpy.context.view_layer.objects.active = fork
bpy.ops.object.mode_set(mode="EDIT")
eye = fork.data.edit_bones.new("ORG-EyeEffectCase")
eye.head, eye.tail = (0.03, -0.08, 1.6), (0.03, -0.1, 1.6)
eye.parent = fork.data.edit_bones["head"]
bpy.ops.object.mode_set(mode="OBJECT")
fork_hair.assign(fork.data.bones["ORG-EyeEffectCase"])
check("B-15 an eye bone filed under Hair is never swung",
      all(bone.name != "ORG-EyeEffectCase" for chain in motion.chains(fork, "BOTH") for bone in chain))
bpy.data.objects.remove(fork, do_unlink=True)

# ---- operators ----
bpy.context.view_layer.objects.active = rig
scene.frame_start, scene.frame_end = 1, 20
scene.ky_motion_target = "HAIR"
check("the Add Sway and Remove buttons work",
      bpy.ops.kyoushvi.add_sway() == {"FINISHED"} and len(drivers()) == 4
      and bpy.ops.kyoushvi.remove_sway() == {"FINISHED"} and not drivers())
check("the Bake Spring and Clear buttons work",
      bpy.ops.kyoushvi.bake_spring() == {"FINISHED"} and bpy.ops.kyoushvi.clear_spring() == {"FINISHED"})
del rig["gacha_game"]
try:
    result = bpy.ops.kyoushvi.add_sway()
except RuntimeError:
    result = {"CANCELLED"}
check("with no character the buttons do nothing", result == {"CANCELLED"})

failed = [name for name, ok in RESULTS if not ok]
print("F2.3 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
