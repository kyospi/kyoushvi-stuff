# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-04: long chains of short bones on a walk (Kay: hair strands of 30 bones of 1.3 cm, a tail of 25 bones of
2.5 cm), on a minimal rig (no game assets).

Before W-04 such a chain flickered (its tip turned 30-80 degrees between two frames at 60 fps: follow-the-leader put
energy into it every step, and every short bone sprang on its own like a rope), and a tail modelled sticking out kept
its rest shape like a rod (gravity is a change from rest for every chain).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/w_04_long_chains_blender.py
"""
import math
import sys
from pathlib import Path

import addon_utils
import bpy
from mathutils import Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import spring_solver  # noqa: E402
from setup_wizard.kyoushvi import sway_spring as motion  # noqa: E402

FPS, START, END = 60, 1, 240
HAIR_BONES, HAIR_LENGTH = 30, 0.013
TAIL_BONES, TAIL_LENGTH = 25, 0.025

scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = FPS, 1.0
scene.frame_start, scene.frame_end = START, END
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

rig = bpy.data.objects.new("WalkRig", bpy.data.armatures.new("WalkRig"))
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
hips = edit.new("DEF-spine")
hips.head, hips.tail = (0, 0, 1.0), (0, 0, 1.2)
head = edit.new("head")
head.head, head.tail = (0, 0, 1.5), (0, 0, 1.7)
head.parent = hips
previous = head
for index in range(HAIR_BONES):   # a long lock behind the head, many short bones
    bone = edit.new("hair_%02d" % index)
    bone.head = (0.03, 0.09, 1.6 - HAIR_LENGTH * index)
    bone.tail = (0.03, 0.09, 1.6 - HAIR_LENGTH * (index + 1))
    bone.parent, bone.use_connect = previous, index > 0
    previous = bone
previous = hips
for index in range(TAIL_BONES):   # a tail modelled straight back from the hips
    bone = edit.new("tail_jnt%d" % (index + 1))
    bone.head = (0, 0.12 + TAIL_LENGTH * index, 1.0)
    bone.tail = (0, 0.12 + TAIL_LENGTH * (index + 1), 1.0)
    bone.parent, bone.use_connect = previous, index > 0
    previous = bone
bpy.ops.object.mode_set(mode="OBJECT")
hair_collection = rig.data.collections.new("Hair")
clothes_collection = rig.data.collections.new("Clothes")
for index in range(HAIR_BONES):
    hair_collection.assign(rig.data.bones["hair_%02d" % index])
for index in range(TAIL_BONES):
    clothes_collection.assign(rig.data.bones["tail_jnt%d" % (index + 1)])
bones = rig.pose.bones

# a walk: forward at 1.2 m/s, the hips swaying 2 cm and turning 6 degrees each way at 0.9 Hz, bobbing twice a cycle
pelvis = bones["DEF-spine"]
pelvis.rotation_mode = "QUATERNION"
for frame in range(START, END + 1):
    t = (frame - START) / FPS
    phase = 2.0 * math.pi * 0.9 * t
    # pose space of a bone pointing up: x is world x, y is world z, z is world -y (forward)
    pelvis.location = (0.02 * math.sin(phase), 0.015 * math.cos(2.0 * phase), 1.2 * t)
    pelvis.rotation_quaternion = Quaternion((0.0, 1.0, 0.0), math.radians(6.0) * math.sin(phase))
    pelvis.keyframe_insert("location", frame=frame)
    pelvis.keyframe_insert("rotation_quaternion", frame=frame)

# ---- the tail is told apart ----
rest_tail = [tuple(rig.data.bones["tail_jnt%d" % (i + 1)].head_local) for i in range(TAIL_BONES)]
rest_tail.append(tuple(rig.data.bones["tail_jnt%d" % TAIL_BONES].tail_local))
head_ref = ((0.0, 0.0, 1.6), 0.1)
check("a chain named tail is a TAIL", spring_solver.classify("CLOTHES", rest_tail, head_ref, "tail_jnt1") == "TAIL")
check("an unnamed long chain sticking out level from below the head is a TAIL",
      spring_solver.classify("HAIR", rest_tail, head_ref, "bone_a") == "TAIL")
hanging = [(0.0, 0.1, 1.6 - 0.05 * i) for i in range(9)]
check("a ponytail hanging down stays hair", spring_solver.classify("HAIR", hanging, head_ref, "ponytail_01") == "BACK",
      spring_solver.classify("HAIR", hanging, head_ref, "ponytail_01"))

# ---- bake on Floaty, the feel Kyoushvi walks with ----
count = motion.bake_spring(rig, scene, "BOTH", START, END, *motion.PRESETS["SOFT"])
check("both chains are baked", count == HAIR_BONES + TAIL_BONES, count)


def directions(name):
    out = []
    for frame in range(START, END + 1):
        scene.frame_set(frame)
        bone = bones[name]
        out.append(((rig.matrix_world @ bone.tail) - (rig.matrix_world @ bone.head)).normalized())
    return out


def tip_heights(name):
    out = []
    for frame in range(START, END + 1):
        scene.frame_set(frame)
        out.append((rig.matrix_world @ bones[name].tail).z)
    return out


def flicker(name):
    """The largest turn of the bone between two frames (degrees), after the first half second."""
    dirs = directions(name)[FPS // 2:]
    return max(math.degrees(a.angle(b, 0.0)) for a, b in zip(dirs, dirs[1:]))


# before W-04 both tips turned 95-98 degrees between two frames here; after it 8 (hair) and 15 (tail, at the end of
# each swing of a hanging 62 cm tail)
hair_tip, tail_tip = "hair_%02d" % (HAIR_BONES - 1), "tail_jnt%d" % TAIL_BONES
for name, limit in ((hair_tip, 12.0), (tail_tip, 20.0)):
    value = flicker(name)
    check("%s turns at most %.0f degrees a frame on a walk (no whip)" % (name, limit), value <= limit,
          "%.1f degrees" % value)

heights = tip_heights(tail_tip)[FPS:]
drop = 1.0 - sum(heights) / len(heights)
check("the tail hangs: its tip at least 15 cm below where it was modelled", drop >= 0.15, "%.3f m" % drop)
swing = max(heights) - min(heights)
check("the tail swings with the walk, without flailing (its tip moves 1-20 cm up and down; 57 cm before W-04)",
      0.01 <= swing <= 0.2, "%.3f m" % swing)

failed = [name for name, ok in RESULTS if not ok]
print("RESULT %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    sys.exit(1)
