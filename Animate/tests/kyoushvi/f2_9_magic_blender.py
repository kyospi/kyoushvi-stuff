# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.9 Magic: one click makes a stiff animation alive, and Undo Magic puts it back exactly.

Spec: docs/kyoushvi/specs/F2.9.md. Synthetic rig only.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/f2_9_magic_blender.py
"""
import math
import sys
import time
from pathlib import Path

import addon_utils
import bpy
from mathutils import Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import magic  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
scene.frame_start, scene.frame_end = 1, 300
rig = bpy.data.objects.new("MagicRig", bpy.data.armatures.new("MagicRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
          ("hips", (0, 0, 1.05), (0, 0, 0.85), "torso"), ("chest", (0, 0, 1.1), (0, 0, 1.3), "torso"),
          ("neck", (0, 0, 1.36), (0, 0, 1.42), "chest"), ("head", (0, 0, 1.42), (0, 0, 1.6), "neck"),
          ("hair.0", (0.05, 0.05, 1.55), (0.05, 0.08, 1.4), "head"), ("hair.1", (0.05, 0.08, 1.4), (0.05, 0.1, 1.25), "hair.0")]
for side, sign in ((".L", 1.0), (".R", -1.0)):
    layout += [("foot_ik" + side, (0.09 * sign, 0.05, 0.1), (0.09 * sign, -0.08, 0.02), "root"),
               ("breast" + side, (0.08 * sign, -0.08, 1.22), (0.09 * sign, -0.15, 1.20), "chest"),
               ("shoulder" + side, (0.02 * sign, 0, 1.32), (0.1 * sign, 0, 1.32), "chest"),
               ("upper_arm_fk" + side, (0.1 * sign, 0, 1.32), (0.2 * sign, 0, 1.1), "shoulder" + side),
               ("forearm_fk" + side, (0.2 * sign, 0, 1.1), (0.26 * sign, 0, 0.88), "upper_arm_fk" + side),
               ("hand_fk" + side, (0.26 * sign, 0, 0.88), (0.28 * sign, 0, 0.8), "forearm_fk" + side)]
for name, head, tail, parent in layout:
    bone = edit.new(name)
    bone.head, bone.tail = head, tail
    bone.parent = edit[parent] if parent else None
bpy.ops.object.mode_set(mode="POSE")
hair = rig.data.collections.new("Hair")
for name in ("hair.0", "hair.1"):
    hair.assign(rig.data.bones[name])
mesh = bpy.data.meshes.new("Face")
mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
face = bpy.data.objects.new("Face", mesh)
scene.collection.objects.link(face)
face.modifiers.new("Armature", "ARMATURE").object = rig
face.shape_key_add(name="Basis")
face.shape_key_add(name="Blink", from_mix=False).value = 0.0
bones = rig.pose.bones
for bone in bones:
    bone.rotation_mode = "QUATERNION"


def key_rotation(name, axis, angles):
    for frame, angle in angles:
        bones[name].rotation_quaternion = Quaternion(axis, math.radians(angle))
        bones[name].keyframe_insert("rotation_quaternion", frame=frame)
    for curve in action_fcurves(rig):
        if curve.data_path == bones[name].path_from_id("rotation_quaternion"):
            for point in curve.keyframe_points:
                point.interpolation = "LINEAR"


# a stiff animation: linear arm raise and look-around, then a long still hold
key_rotation("upper_arm_fk.L", (1, 0, 0), ((1, 0), (20, 60), (40, 0)))
key_rotation("forearm_fk.L", (1, 0, 0), ((1, 0), (20, 30), (40, 0)))
key_rotation("hand_fk.L", (1, 0, 0), ((1, 0), (20, 20), (40, 0)))
key_rotation("chest", (0, 0, 1), ((1, 0), (30, 20), (60, 0)))
key_rotation("head", (0, 0, 1), ((1, 0), (30, 25), (60, 0)))
for frame, y in ((1, 0.0), (40, 0.0)):
    bones["foot_ik.L"].location = (0.0, y, 0.0)
    bones["foot_ik.L"].keyframe_insert("location", frame=frame)
for curve in action_fcurves(rig):
    if "foot_ik" in curve.data_path:
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
original_name = rig.animation_data.action.name


def snapshot(frames=(1, 12, 25, 150, 290)):
    out = []
    for frame in frames:
        scene.frame_set(frame)
        out.append([bone.matrix.copy() for bone in bones])
    return out


def same(a, b, tolerance=1e-5):
    return all(abs(x - y) < tolerance for fa, fb in zip(a, b) for ma, mb in zip(fa, fb)
               for ra, rb in zip(ma, mb) for x, y in zip(ra, rb))


def key_frames(name):
    path = bones[name].path_from_id("rotation_quaternion")
    curve = next(c for c in action_fcurves(rig) if c.data_path == path and c.array_index == 0)
    return [round(p.co.x, 3) for p in curve.keyframe_points]


def hand_trace():
    out = []
    for frame in range(1, 55):
        scene.frame_set(frame)
        out.append((bones["hand_fk.L"].matrix.translation.copy(), bones["upper_arm_fk.L"].tail.copy(),
                    bones["foot_ik.L"].matrix.translation.copy()))
    return out


def peak_frame(name, lo=1, hi=55):
    rest = bones[name].bone.matrix_local.to_quaternion()
    best_angle, best_frame = -1.0, lo
    for frame in range(lo, hi + 1):
        scene.frame_set(frame)
        angle = rest.rotation_difference(bones[name].matrix.to_quaternion()).angle
        if angle > best_angle:
            best_angle, best_frame = angle, frame
    return best_frame


before = snapshot()
trace_before = hand_trace()
started = time.perf_counter()
result = bpy.ops.kyoushvi.magic()
seconds = time.perf_counter() - started
check("Magic: one click, under 3 s for 10 s of animation", result == {"FINISHED"} and seconds < 3.0, "%.2f s" % seconds)
# Q-04 (MOTION-11, MOTION-V4): overlap & easing live in Magic's Combine layer; user's own keys never shift.
trace_after = hand_trace()
peaks = {n: peak_frame(n) for n in ("upper_arm_fk.L", "forearm_fk.L", "hand_fk.L", "chest", "head")}
has_motion = any(t.name == magic.MOTION_TRACK for t in rig.animation_data.nla_tracks)
check("Overlap: motion layer delays peaks down the chain (hand >= 2 frames late) and leaves own keys unshifted (Q-04)",
      has_motion and 20 < peaks["upper_arm_fk.L"] <= peaks["forearm_fk.L"] <= peaks["hand_fk.L"]
      and peaks["hand_fk.L"] - 20 >= 2 and peaks["head"] - peaks["chest"] >= 1
      and key_frames("upper_arm_fk.L") == [1.0, 20.0, 40.0] and key_frames("hand_fk.L") == [1.0, 20.0, 40.0]
      and key_frames("head") == [1.0, 30.0, 60.0] and key_frames("chest") == [1.0, 30.0, 60.0],
      (peaks, key_frames("hand_fk.L"), [t.name for t in rig.animation_data.nla_tracks]))
arm_curves = [c for c in action_fcurves(rig) if "upper_arm_fk.L" in c.data_path]
foot_curves = [c for c in action_fcurves(rig) if "foot_ik" in c.data_path]
spd_before = sum((trace_before[i][1] - trace_before[i - 1][1]).length for i in range(37, 40))
spd_after = sum((trace_after[i][1] - trace_after[i - 1][1]).length for i in range(37, 40))
foot_diff = max((a[2] - b[2]).length for a, b in zip(trace_before, trace_after))
check("Easing: slows arm arrival into the frame-40 stop in the motion layer, keeps own keys and foot unchanged (Q-04)",
      spd_before > 1e-4 and spd_after / spd_before <= 0.7 and foot_diff < 1e-6
      and all(p.interpolation == "LINEAR" for c in arm_curves + foot_curves for p in c.keyframe_points),
      (round(spd_after / max(spd_before, 1e-6), 3), foot_diff))
angles = []
for frame in range(120, 300, 6):
    scene.frame_set(frame)
    angles.append(math.degrees(bones["chest"].matrix.to_quaternion().angle))
check("Breathing: the chest keeps moving a little during the long hold", 0.5 <= max(angles) - min(angles) <= 3.0,
      round(max(angles) - min(angles), 2))
heads = []
for frame in range(120, 300, 10):
    scene.frame_set(frame)
    heads.append(bones["head"].matrix.to_quaternion().copy())
check("Micro-motion: the head is never quite frozen in the hold",
      max(heads[0].rotation_difference(h).angle for h in heads) > math.radians(0.5))
check("Hair & Cloth and Chest: the hair and the chest get spring keys",
      any("hair.1" in c.data_path for c in action_fcurves(rig)) and any("breast.L" in c.data_path for c in action_fcurves(rig)))
from setup_wizard.kyoushvi import face_sliders  # noqa: E402
BLINK = face_sliders.slider_path(rig, "kyf_Blink")   # on the head bone: its keys show with the head only
blink = next((c for c in action_fcurves(rig) if c.data_path == BLINK), None)
peaks = [p.co.x for p in (blink.keyframe_points if blink else []) if p.co.y > 0.99]
starts = peaks[::2]
gaps = [(b - a) / 30.0 for a, b in zip(starts, starts[1:])]
check("Blinks every 2.2-4.8 s", blink is not None and len(starts) >= 2 and all(2.2 <= g <= 4.8 for g in gaps),
      [round(g, 2) for g in gaps])
after_first = snapshot()
bpy.ops.kyoushvi.magic()
check("Magic again starts from the animation before Magic (nothing piles up)",
      key_frames("hand_fk.L") == [1.0, 20.0, 40.0] and same(after_first, snapshot())
      and len([t for t in rig.animation_data.nla_tracks if t.name == magic.TRACK]) == 1
      and len([t for t in rig.animation_data.nla_tracks if t.name == magic.MOTION_TRACK]) == 1,
      ([t.name for t in rig.animation_data.nla_tracks], key_frames("hand_fk.L")))
blink = next((c for c in action_fcurves(rig) if c.data_path == BLINK), None)
shut = next((p.co.x for p in (blink.keyframe_points if blink else []) if p.co.y > 0.99), None)
if shut is not None:
    scene.frame_set(int(shut))   # eyes shut on this frame: Undo must open them again
result = bpy.ops.kyoushvi.undo_magic()
check("Undo Magic opens the eyes again (the blink slider on the head bone goes back to 0)",
      shut is not None and face_sliders.holder(rig) is not None and face_sliders.owner(rig).get("kyf_Blink") == 0.0,
      (shut, face_sliders.owner(rig).get("kyf_Blink")))
check("Undo Magic: the animation is exactly as before (and no backup or layer is left)",
      result == {"FINISHED"} and same(before, snapshot()) and rig.animation_data.action.name == original_name
      and not rig.animation_data.nla_tracks and rig.animation_data.action_blend_type == "REPLACE"
      and not any(a.name.startswith("Animate Magic") for a in bpy.data.actions)
      and not any(c.data_path == BLINK for c in action_fcurves(rig)), rig.animation_data.action.name)
face_sliders.owner(rig)["kyf_Blink"] = 1.0
face_sliders.owner(rig).keyframe_insert('["kyf_Blink"]', frame=50)
scene.ky_magic_overlap = scene.ky_magic_easing = scene.ky_magic_breathing = False
scene.ky_magic_hair = scene.ky_magic_chest = False
done, skipped = magic.make_magic(bpy.context, rig, 1, 300, ["blinks"])
check("Blinks the user animated are left alone", done["blinks"] == 0 and "already" in skipped.get("blinks", ""), skipped)

failed = [name for name, ok in RESULTS if not ok]
print("F2.9 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
