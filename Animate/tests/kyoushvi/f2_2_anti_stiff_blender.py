# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.2: idle/breathing generator and chain overlap, on a minimal rig (no game assets).

Spec: docs/kyoushvi/specs/F2.2.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f2_2_anti_stiff_blender.py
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
from setup_wizard.kyoushvi import anti_stiff  # noqa: E402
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
layout = {"root": ((0, 0, 0), (0, 0.3, 0), None), "torso": ((0, 0, 1.0), (0, 0.2, 1.0), "root"),
          "chest": ((0, 0, 1.2), (0, 0.02, 1.45), "torso"), "head": ((0, 0, 1.5), (0, 0, 1.7), "chest"),
          "shoulder.L": ((0.05, 0, 1.4), (0.2, 0, 1.42), "chest"), "shoulder.R": ((-0.05, 0, 1.4), (-0.2, 0, 1.42), "chest"),
          "arm": ((0.2, 0, 1.4), (0.45, 0, 1.4), "chest"), "forearm": ((0.45, 0, 1.4), (0.7, 0, 1.4), "arm"),
          "hand": ((0.7, 0, 1.4), (0.8, 0, 1.4), "forearm"), "other": ((0, 0.3, 1.0), (0, 0.5, 1.0), "root")}
for name, (head, tail, parent) in layout.items():
    bone = edit.new(name)
    bone.head, bone.tail = head, tail
    bone.parent = edit[parent] if parent else None
edit["chest"].roll = 0.5
bpy.ops.object.mode_set(mode="POSE")
bones = rig.pose.bones
scene.frame_start, scene.frame_end = 1, 181


def chest_angle(frame):
    scene.frame_set(frame)
    return bones["chest"].rotation_quaternion.angle


def layer_curves():
    """The idle's own curves: since S1-30 the idle is a layer (NLA track "Animate Idle"), not keys in the rig's
    action."""
    strip = anti_stiff.idle_strip(rig)
    if strip is None or strip.action is None:
        return []
    return [curve for layer in strip.action.layers for action_strip in layer.strips
            for bag in action_strip.channelbags for curve in bag.fcurves]


def key_count():
    return sum(len(curve.keyframe_points) for curve in list(action_fcurves(rig)) + layer_curves())


# ---- K1 / K2 ----
BREATH = 90 / 24.0   # seconds (S1-30): two breaths over frames 1-181 at this scene's 24 fps, as before
started = time.perf_counter()
facts = anti_stiff.make_idle(rig, 1, 181, intensity=1.0, breath=BREATH)
elapsed = time.perf_counter() - started
paths = {curve.data_path for curve in layer_curves()}
check("K1 idle keys land on chest, head, torso and both shoulders, in under a second",
      elapsed < 1.0 and all(any('"%s"' % name in path for path in paths)
                            for name in ("chest", "head", "torso", "shoulder.L", "shoulder.R")), "%.3f s" % elapsed)
check("K1 other controls are left alone", not any('"arm"' in path or '"root"' in path for path in paths))
check("K1 the rig's own action gets no idle keys (the idle is a layer)", not action_fcurves(rig),
      [curve.data_path for curve in action_fcurves(rig)])
scene.frame_set(1)
first = {name: (bones[name].matrix.copy()) for name in ("chest", "head", "torso")}
scene.frame_set(181)
gap = max((first[name].translation - bones[name].matrix.translation).length for name in first)
turn = max(first[name].to_quaternion().rotation_difference(bones[name].matrix.to_quaternion()).angle for name in first)
# Q-03 (MOTION-10): contrapposto weight transfer (>= 2 cm), seeded head looks (>= 5 deg), no exact repeat within 8 s
torso_xs = []
head_yaws = []
rest_head = bones["head"].bone.matrix_local.to_quaternion()
for frame in range(1, 182, 2):
    scene.frame_set(frame)
    torso_xs.append(bones["torso"].matrix.translation.x)
    dq = bones["head"].matrix.to_quaternion() @ rest_head.inverted()
    if dq.w < 0.0:
        dq = -dq
    head_yaws.append(math.degrees(2.0 * math.atan2(dq.z, dq.w)))
check("K2 Q-03 idle has life: hips shift >= 2 cm, head turns >= 5 deg, does not repeat at 7.5 s",
      (max(torso_xs) - min(torso_xs)) >= 0.02 and (max(head_yaws) - min(head_yaws)) >= 5.0
      and (gap > 0.005 or turn > math.radians(2.0)),
      (round((max(torso_xs) - min(torso_xs)) * 100, 2), round(max(head_yaws) - min(head_yaws), 2), gap, turn))
check("K2 two breaths of 3.75 s fill frames 1-181 at 24 fps",
      abs(facts["breaths"] - 2) < 1e-9 and abs(facts["breath_length"] - BREATH) < 1e-6, facts)

# ---- K3 / K4 ----
peak_one = max(chest_angle(frame) for frame in range(1, 92, 3))
# Q-03: before the first look target, the head still counters the chest's breath pitch; over the clip it also looks
before_look = max(2, int(facts["looks"][0] * 24) - 2) if facts.get("looks") else 20
scene.frame_set(before_look)
chest_turn = first["chest"].to_quaternion().rotation_difference(bones["chest"].matrix.to_quaternion()).angle
head_turn = first["head"].to_quaternion().rotation_difference(bones["head"].matrix.to_quaternion()).angle
check("K4 the head counters the breath before a look and makes a look turn >= 5 deg (Q-03)",
      head_turn < chest_turn * 0.6 and (max(head_yaws) - min(head_yaws)) >= 5.0,
      (math.degrees(head_turn), math.degrees(chest_turn), round(max(head_yaws) - min(head_yaws), 2)))
scene.frame_set(46)
shoulder_rise = (rig.matrix_world @ bones["shoulder.L"].tail).z
scene.frame_set(1)
check("the shoulders rise on the in-breath", shoulder_rise > (rig.matrix_world @ bones["shoulder.L"].tail).z + 0.0005)
count = key_count()
anti_stiff.make_idle(rig, 1, 181, intensity=2.0, breath=BREATH)
peak_two = max(chest_angle(frame) for frame in range(1, 92, 3))
check("K3 double Intensity doubles the chest's swing", 1.8 < peak_two / peak_one < 2.2, peak_two / peak_one)
check("K5 making the idle again replaces the old keys", key_count() == count, (count, key_count()))

# ---- K5: clear ----
removed = anti_stiff.clear_idle(rig)
scene.frame_set(46)
check("K5 Clear removes the idle keys and rests the controls",
      removed == count and key_count() == 0 and bones["chest"].rotation_quaternion.angle < 1e-6, (removed, key_count()))

# ---- K6: overlap ----
for name in ("arm", "forearm", "hand", "other"):
    bone = bones[name]
    bone.rotation_mode = "XYZ"
    for frame, angle in ((1, 0.0), (10, 0.8)):
        bone.rotation_euler.z = angle
        bone.keyframe_insert("rotation_euler", index=2, frame=frame)


def frames(name):
    return [round(point.co.x, 3) for curve in action_fcurves(rig) if '"%s"' % name in curve.data_path
            for point in curve.keyframe_points]


def values(name):
    return [round(point.co.y, 4) for curve in action_fcurves(rig) if '"%s"' % name in curve.data_path
            for point in curve.keyframe_points]


chain = [bones[name] for name in ("arm", "forearm", "hand")]
shifted = anti_stiff.overlap_selected(rig, chain, delay=2)
check("K6 each bone is delayed by its depth in the selected chain",
      frames("arm") == [1, 10] and frames("forearm") == [3, 12] and frames("hand") == [5, 14],
      (frames("arm"), frames("forearm"), frames("hand")))
check("K6 key values and unselected bones are unchanged",
      values("hand") == [0.0, 0.8] and frames("other") == [1, 10] and shifted == 2, (values("hand"), frames("other"), shifted))

# ---- operators and K7 ----
def select_bones(names):
    # Blender 5: selection lives on the pose bone, not on the armature bone.
    for bone in bones:
        bone.select = bone.name in names


select_bones(("arm", "forearm"))
bpy.context.view_layer.objects.active = rig
check("the Overlap Selected button works", bpy.ops.kyoushvi.overlap_selected() == {"FINISHED"} and frames("forearm") == [5, 14],
      frames("forearm"))
select_bones(("other",))
try:
    result = bpy.ops.kyoushvi.overlap_selected()
except RuntimeError:
    result = {"CANCELLED"}
check("K7 one selected bone is not a chain: nothing happens", result == {"CANCELLED"} and frames("other") == [1, 10])
check("the Make Idle and Clear buttons work",
      bpy.ops.kyoushvi.make_idle() == {"FINISHED"} and bpy.ops.kyoushvi.clear_idle() == {"FINISHED"})
check("the operators can be undone", all("UNDO" in cls.bl_options for cls in (
    anti_stiff.KYOUSHVI_OT_MakeIdle, anti_stiff.KYOUSHVI_OT_ClearIdle, anti_stiff.KYOUSHVI_OT_OverlapSelected)))
del rig["gacha_game"]
try:
    result = bpy.ops.kyoushvi.make_idle()
except RuntimeError:
    result = {"CANCELLED"}
check("K7 with no character Make Idle does nothing", result == {"CANCELLED"})

failed = [name for name, ok in RESULTS if not ok]
print("F2.2 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
