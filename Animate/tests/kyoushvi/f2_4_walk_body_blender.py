# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Walk Generator, Female and Male bodies (Kyoushvi, 16 Nov 2026).

Spec: docs/kyoushvi/specs/F2.4.md (section "Body"). Synthetic rig only.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/f2_4_walk_body_blender.py
"""
import math
import sys
from pathlib import Path

import addon_utils
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import walk_generator as walk  # noqa: E402

scene = bpy.context.scene
rig = bpy.data.objects.new("WalkRig", bpy.data.armatures.new("WalkRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
          ("hips", (0, 0, 1.05), (0, 0, 0.85), "torso"),   # hips pivot at the waist, like Rigify
          ("chest", (0, 0, 1.1), (0, 0, 1.3), "torso"),
          ("head", (0, 0, 1.42), (0, 0, 1.55), "chest")]
for side, sign in ((".L", 1.0), (".R", -1.0)):
    layout += [("foot_ik" + side, (0.09 * sign, 0.05, 0.1), (0.09 * sign, -0.08, 0.02), "root"),
               ("shoulder" + side, (0.02 * sign, 0, 1.32), (0.1 * sign, 0, 1.32), "chest"),
               ("upper_arm_fk" + side, (0.1 * sign, 0, 1.32), (0.2 * sign, 0, 1.1), "shoulder" + side),
               ("forearm_fk" + side, (0.2 * sign, 0, 1.1), (0.26 * sign, 0, 0.88), "upper_arm_fk" + side),
               ("hand_fk" + side, (0.26 * sign, 0, 0.88), (0.28 * sign, 0, 0.8), "forearm_fk" + side)]
for name, head, tail, parent in layout:
    bone = edit.new(name)
    bone.head, bone.tail = head, tail
    bone.parent = edit[parent] if parent else None
bpy.ops.object.mode_set(mode="POSE")
bones = rig.pose.bones
REST_WIDTH = 0.09


def roll_of(bone):
    """Tilt of the bone's sideways axis in the front view, degrees (+ = left side down)."""
    side = bone.matrix.to_3x3() @ bone.bone.matrix_local.to_3x3().inverted() @ Vector((1.0, 0.0, 0.0))
    return math.degrees(math.atan2(-side.z, side.x))


def yaw_of(bone):
    side = bone.matrix.to_3x3() @ bone.bone.matrix_local.to_3x3().inverted() @ Vector((1.0, 0.0, 0.0))
    return math.degrees(math.atan2(side.y, side.x))


def measure(body, forward=False):
    params = dict(walk.STYLES["CASUAL"], body=body)
    facts = walk.make_walk(rig, 1, params, forward=forward, cycles=2)
    cycle = facts["cycle"]
    data = {"facts": facts, "stance_x": [], "swing_x": [], "hip_roll": [], "chest_roll": [], "chest_yaw": [],
            "side": [], "arm_out": [], "slide": 0.0, "pelvis": [], "shoulders": [], "head": []}
    last = None
    for frame in range(1, 1 + int(round(2 * cycle))):   # S1-30: a cycle is seconds, so its frames need not be whole
        scene.frame_set(frame)
        phase = ((frame - 1) / cycle) % 1.0
        foot = rig.matrix_world @ bones["foot_ik.L"].head
        (data["stance_x"] if phase < 0.45 else data["swing_x"] if 0.6 < phase < 0.9 else []).append(abs(foot.x))
        if phase < 0.45 and last is not None and last[0] == frame - 1:
            data["slide"] = max(data["slide"], (Vector((foot.x, foot.y)) - last[1]).length)
        last = (frame, Vector((foot.x, foot.y))) if phase < 0.45 else None
        data["hip_roll"].append(roll_of(bones["hips"]))
        data["chest_roll"].append(roll_of(bones["chest"]))
        data["chest_yaw"].append(yaw_of(bones["chest"]))
        data["side"].append(bones["torso"].head.x)
        data["pelvis"].append(bones["hips"].tail.x)
        data["shoulders"].append((bones["shoulder.L"].head.x + bones["shoulder.R"].head.x) / 2.0)
        data["head"].append(bones["head"].tail.x)
        arm = bones["upper_arm_fk.L"]
        direction = arm.tail - arm.head
        data["arm_out"].append(math.degrees(math.atan2(direction.x, -direction.z)))   # + = away from the body
    walk.clear_walk(rig)
    return data


def spread(values):
    return max(values) - min(values)


female, male, plain = measure("FEMALE"), measure("MALE"), measure(None)
check("Female: the planted foot lands toward the middle line, Male: wider than at rest",
      max(female["stance_x"]) <= 0.6 * REST_WIDTH and min(male["stance_x"]) >= 1.05 * REST_WIDTH,   # 45 % inward
      (round(max(female["stance_x"]), 4), round(min(male["stance_x"]), 4)))
check("Female: the swinging foot passes the other ankle a little outside, without a wide detour",
      max(female["stance_x"]) + 0.005 < max(female["swing_x"]) <= REST_WIDTH,
      (round(max(female["swing_x"]), 4), round(max(female["stance_x"]), 4)))
check("Female: the hips tilt clearly while the shoulders stay almost level",
      spread(female["hip_roll"]) >= 10.0 and spread(female["chest_roll"]) <= 3.0
      and all(h * c <= 1e-6 for h, c in zip(female["hip_roll"], female["chest_roll"])),
      (round(spread(female["hip_roll"]), 1), round(spread(female["chest_roll"]), 1)))
check("Female: the hips lead, swaying further than the shoulders",
      spread(female["pelvis"]) >= 1.3 * spread(female["shoulders"]),
      (round(spread(female["pelvis"]), 4), round(spread(female["shoulders"]), 4)))
check("Female: the head does not swing more than in the plain walk (no waddle)",
      spread(female["head"]) <= 1.15 * spread(plain["head"]),
      (round(spread(female["head"]), 4), round(spread(plain["head"]), 4)))
check("Male: the hips barely tilt", spread(male["hip_roll"]) <= 3.5, round(spread(male["hip_roll"]), 1))
check("Male: the chest and shoulders turn more than Female",
      spread(male["chest_yaw"]) > 1.6 * spread(female["chest_yaw"]),
      (round(spread(male["chest_yaw"]), 1), round(spread(female["chest_yaw"]), 1)))
check("Female: the arms stay closer to the body than Male",
      sum(female["arm_out"]) / len(female["arm_out"]) + 3.0 < sum(male["arm_out"]) / len(male["arm_out"]),
      (round(sum(female["arm_out"]) / len(female["arm_out"]), 1), round(sum(male["arm_out"]) / len(male["arm_out"]), 1)))
check("Female: shorter steps than Male, at an ordinary pace (not mincing)",
      female["facts"]["stride"] < male["facts"]["stride"] and female["facts"]["cycle"] == plain["facts"]["cycle"],
      (female["facts"]["cycle"], plain["facts"]["cycle"], male["facts"]["cycle"]))
for body in ("FEMALE", "MALE"):
    result = measure(body, forward=True)
    check("%s Forward: the planted foot does not slide (< 1 mm per frame)" % body.title(), result["slide"] < 0.001,
          "%.2f mm" % (result["slide"] * 1000))
neutral = walk.make_walk(rig, 1, dict(walk.STYLES["CASUAL"]), cycles=1)
check("Without a body the walk is the old one",
      neutral["body"] is None and abs(neutral["cycle_seconds"] - walk.STYLES["CASUAL"]["cycle"]) < 1e-9)
walk.clear_walk(rig)
scene.ky_walk_body = "MALE"
check("The operator uses the Body chosen in the panel", walk.params_from_scene(scene)["body"] == "MALE")

failed = [name for name, ok in RESULTS if not ok]
print("F2.4-body %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
