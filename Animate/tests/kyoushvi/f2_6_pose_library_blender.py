# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.6: pose and motion library across two different rigs (no game assets).

Rig B is taller, has other bone rolls, another A-pose angle and stands turned and moved.
Spec: docs/kyoushvi/specs/F2.6.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f2_6_pose_library_blender.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy
from mathutils import Euler, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
FOLDER = tempfile.mkdtemp(prefix="animate_library_")
os.environ["ANIMATE_CONFIG_DIR"] = FOLDER
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import library_store as store  # noqa: E402
from setup_wizard.kyoushvi import pose_library as library  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
LIMBS = ("upper_arm", "forearm", "hand", "thigh", "shin", "foot")
WATCH = ["chest", "head"] + ["ORG-%s%s" % (base, side) for base in LIMBS for side in (".L", ".R")] + ["ORG-f_index.01.L"]
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)


def build_rig(name, size, roll, arm_out):
    """A small Rigify-like rig. `arm_out` is how far the rest arms point sideways (the A-pose angle)."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
              ("hips", (0, 0, 0.95), (0, 0.1, 0.95), "torso"), ("chest", (0, 0, 1.1), (0, 0.15, 1.1), "torso"),
              ("neck", (0, 0, 1.35), (0, 0, 1.42), "chest"), ("head", (0, 0, 1.42), (0, 0, 1.55), "neck")]
    for side, sign in ((".L", 1.0), (".R", -1.0)):
        elbow = (0.1 + arm_out) * sign
        layout += [
            ("upper_arm_fk" + side, (0.1 * sign, 0, 1.32), (elbow, 0, 1.1), "chest"),
            ("forearm_fk" + side, (elbow, 0, 1.1), (elbow + 0.06 * sign, -0.04, 0.88), "upper_arm_fk" + side),
            ("hand_fk" + side, (elbow + 0.06 * sign, -0.04, 0.88), (elbow + 0.08 * sign, -0.05, 0.8), "forearm_fk" + side),
            ("thigh_fk" + side, (0.08 * sign, 0, 0.9), (0.08 * sign, 0.01, 0.5), "torso"),
            ("shin_fk" + side, (0.08 * sign, 0.01, 0.5), (0.08 * sign, 0.05, 0.1), "thigh_fk" + side),
            ("foot_fk" + side, (0.08 * sign, 0.05, 0.1), (0.08 * sign, -0.08, 0.02), "shin_fk" + side),
            ("upper_arm_parent" + side, (0.4 * sign, 0, 1.3), (0.4 * sign, 0, 1.4), "root"),
            ("thigh_parent" + side, (0.4 * sign, 0, 0.9), (0.4 * sign, 0, 1.0), "root"),
        ]
    layout.append(("f_index.01.L", (0.1 + arm_out + 0.08, -0.05, 0.8), (0.1 + arm_out + 0.09, -0.055, 0.76), "hand_fk.L"))
    for bone_name, head, tail, parent in layout:
        bone = edit.new(bone_name)
        bone.head, bone.tail = Vector(head) * size, Vector(tail) * size
        bone.parent = edit[parent] if parent else None
        if bone_name not in ("root", "torso"):
            bone.roll = roll
    for control_name in [base + "_fk" + side for base in LIMBS for side in (".L", ".R")] + ["f_index.01.L"]:
        control = edit[control_name]
        bone = edit.new("ORG-" + control_name.replace("_fk", ""))
        bone.head, bone.tail, bone.roll = control.head, control.tail, control.roll
        bone.parent = control
    bpy.ops.object.mode_set(mode="POSE")
    for side in (".L", ".R"):
        for base in ("upper_arm_parent", "thigh_parent"):
            rig.pose.bones[base + side]["IK_FK"] = 0.0
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def directions(rig):
    """Where the watched bones point, in the rig's own space."""
    return {name: (rig.pose.bones[name].tail - rig.pose.bones[name].head).normalized() for name in WATCH}


def worst(first, second, names=WATCH):
    return max(math.degrees(first[name].angle(second[name])) for name in names)


def mirrored(vector):
    return Vector((-vector.x, vector.y, vector.z))


def rest_pose(rig):
    for bone in rig.pose.bones:
        bone.rotation_quaternion = Quaternion()
        bone.location = (0.0, 0.0, 0.0)
    rig.animation_data_clear()
    for side in (".L", ".R"):
        for base in ("upper_arm_parent", "thigh_parent"):
            rig.pose.bones[base + side]["IK_FK"] = 0.0
    bpy.context.view_layer.update()


def use(rig):
    bpy.context.view_layer.objects.active = rig
    return rig


first_rig = build_rig("RigA", 1.0, 0.0, 0.10)
second_rig = build_rig("RigB", 1.25, 0.8, 0.22)
second_rig.location = (2.0, 1.0, 0.0)
second_rig.rotation_euler = (0.0, 0.0, math.radians(90.0))
bones = first_rig.pose.bones

# ---- a pose on rig A ----
bones["upper_arm_fk.L"].rotation_quaternion = Euler((0.4, 0.3, -1.3)).to_quaternion()
bones["forearm_fk.L"].rotation_quaternion = Euler((0.9, 0.0, 0.2)).to_quaternion()
bones["hand_fk.L"].rotation_quaternion = Euler((0.2, 0.5, 0.0)).to_quaternion()
bones["f_index.01.L"].rotation_quaternion = Euler((0.6, 0.0, 0.0)).to_quaternion()
bones["upper_arm_fk.R"].rotation_quaternion = Euler((0.0, 0.0, 0.3)).to_quaternion()
bones["chest"].rotation_quaternion = Euler((0.1, 0.25, 0.0)).to_quaternion()
bones["head"].rotation_quaternion = Euler((-0.3, 0.0, 0.2)).to_quaternion()
bones["thigh_fk.R"].rotation_quaternion = Euler((-0.8, 0.0, 0.1)).to_quaternion()
bones["shin_fk.R"].rotation_quaternion = Euler((0.7, 0.0, 0.0)).to_quaternion()
bones["torso"].location = (0.03, 0.0, -0.12)
bpy.context.view_layer.update()
source = directions(first_rig)
source_drop = (bones["torso"].head.z - bones["torso"].bone.head_local.z) / bones["torso"].bone.head_local.z

# ---- K1: save, list, search ----
use(first_rig)
scene.ky_library_name, scene.ky_library_category = "Wave", "Greeting"
saved = bpy.ops.kyoushvi.save_pose()
path = os.path.join(FOLDER, "library", "poses", "Wave.json")
check("K1 Save Pose writes the pose into the library folder", saved == {"FINISHED"} and os.path.exists(path), path)
entries = library.listing()[0]
check("K1 the pose is listed with its category and chosen",
      [(entry["id"], entry["category"]) for entry in entries] == [("pose/Wave", "Greeting")]
      and scene.ky_library_item == "pose/Wave", scene.ky_library_item)
scene.ky_library_search = "greet"
found = [choice[0] for choice in library._item_choices(None, bpy.context)]
scene.ky_library_search = "dance"
missed = [choice[0] for choice in library._item_choices(None, bpy.context)]
scene.ky_library_search = ""
check("K1 Search filters by name and category", found == ["pose/Wave"] and missed == ["NONE"], (found, missed))

# ---- K2: another rig ----
use(second_rig)
rest_directions = directions(second_rig)
scene.ky_library_item = "pose/Wave"
scene.ky_library_part, scene.ky_library_flip, scene.ky_library_blend, scene.ky_library_key = "WHOLE", False, 1.0, False
applied = bpy.ops.kyoushvi.apply_library_item()
target = directions(second_rig)
check("K2 on a rig with other rolls, rest angles and size every bone points the same way",
      applied == {"FINISHED"} and worst(source, target) < 2.0, "%.3f deg" % worst(source, target))
torso = second_rig.pose.bones["torso"]
drop = (torso.head.z - torso.bone.head_local.z) / torso.bone.head_local.z
check("K2 the hips move by the same share of the hip height", abs(drop - source_drop) < 0.005, (drop, source_drop))
check("K6 the limbs that were posed switch to FK",
      second_rig.pose.bones["upper_arm_parent.L"]["IK_FK"] == 1.0 and second_rig.pose.bones["thigh_parent.R"]["IK_FK"] == 1.0)
check("K6 without Insert Keyframe nothing is keyed", not action_fcurves(second_rig))
check("no helper object or constraint is left behind",
      not [obj.name for obj in bpy.data.objects if obj.name.startswith("KY Library")]
      and not any(con.name.startswith(library.CONSTRAINT_NAME) for bone in second_rig.pose.bones for con in bone.constraints))

# ---- same rig: exact round trip ----
copy_rig = build_rig("RigC", 1.0, 0.0, 0.10)
use(copy_rig)
bpy.ops.kyoushvi.apply_library_item()
same = max(bones[name].rotation_quaternion.rotation_difference(copy_rig.pose.bones[name].rotation_quaternion).angle
           for name in ("upper_arm_fk.L", "forearm_fk.L", "hand_fk.L", "chest", "head", "thigh_fk.R", "f_index.01.L"))
check("on an identical rig the controls get the very same values", math.degrees(same) < 0.05, math.degrees(same))
bpy.data.objects.remove(copy_rig, do_unlink=True)

# ---- K3: flip ----
use(second_rig)
rest_pose(second_rig)
scene.ky_library_flip = True
bpy.ops.kyoushvi.apply_library_item()
flipped = directions(second_rig)
pairs = [("ORG-upper_arm.R", "ORG-upper_arm.L"), ("ORG-forearm.R", "ORG-forearm.L"), ("ORG-thigh.L", "ORG-thigh.R"),
         ("ORG-shin.L", "ORG-shin.R"), ("head", "head"), ("chest", "chest")]
flip_error = max(math.degrees(flipped[there].angle(mirrored(source[here]))) for there, here in pairs)
check("K3 Flip puts the left arm's pose on the right arm as a mirror image", flip_error < 2.0, "%.3f deg" % flip_error)
scene.ky_library_flip = False

# ---- K4: part ----
rest_pose(second_rig)
scene.ky_library_part = "ARMS"
bpy.ops.kyoushvi.apply_library_item()
partial = directions(second_rig)
arms = [name for name in WATCH if "arm" in name or "hand" in name]
others = ["head", "chest", "ORG-thigh.R", "ORG-shin.R", "ORG-foot.L"]
check("K4 Part = Arms changes the arms only",
      worst(partial, rest_directions, others) < 0.01 and math.degrees(partial["ORG-forearm.L"].angle(rest_directions["ORG-forearm.L"])) > 20.0
      and second_rig.pose.bones["thigh_parent.R"]["IK_FK"] == 0.0,
      (worst(partial, rest_directions, others), arms[:2]))
rest_pose(second_rig)
for bone in second_rig.pose.bones:
    bone.select = bone.name == "head"
scene.ky_library_part = "SELECTED"
bpy.ops.kyoushvi.apply_library_item()
chosen = directions(second_rig)
check("K4 Part = Selected Bones changes only the selected control",
      math.degrees(chosen["head"].angle(rest_directions["head"])) > 5.0
      and worst(chosen, rest_directions, [name for name in WATCH if name != "head"]) < 0.01)

# ---- K5: blend, K6: keyframes ----
rest_pose(second_rig)
scene.ky_library_part, scene.ky_library_blend, scene.ky_library_key = "ARMS", 0.5, True
scene.frame_set(7)
bpy.ops.kyoushvi.apply_library_item()
half = directions(second_rig)
full_turn = math.degrees(rest_directions["ORG-upper_arm.L"].angle(target["ORG-upper_arm.L"]))
half_turn = math.degrees(rest_directions["ORG-upper_arm.L"].angle(half["ORG-upper_arm.L"]))
check("K5 Blend 0.5 lands halfway between the current and the library pose",
      abs(half_turn - full_turn / 2.0) < 2.0, (half_turn, full_turn))
keys = [(curve.data_path, point.co.x) for curve in action_fcurves(second_rig) for point in curve.keyframe_points]
check("K6 Insert Keyframe keys the applied controls and the FK switch on the current frame",
      ('pose.bones["upper_arm_fk.L"].rotation_quaternion', 7.0) in keys
      and ('pose.bones["upper_arm_parent.L"]["IK_FK"]', 7.0) in keys
      and not any("thigh" in path or "head" in path for path, _frame in keys), keys[:3])
scene.ky_library_blend, scene.ky_library_key = 1.0, False

# ---- K7: a two second motion pasted into existing animation ----
rest_pose(first_rig)
rest_pose(second_rig)
scene.render.fps = 24
arm = bones["upper_arm_fk.L"]
for frame in range(1, 50, 6):
    swing = 0.5 * math.sin((frame - 1) / 48.0 * 4.0 * math.pi)
    arm.rotation_quaternion = Euler((0.2, 0.0, -1.4 + swing)).to_quaternion()
    arm.keyframe_insert("rotation_quaternion", frame=frame)
    bones["forearm_fk.L"].rotation_quaternion = Euler((0.8 + swing, 0.0, 0.0)).to_quaternion()
    bones["forearm_fk.L"].keyframe_insert("rotation_quaternion", frame=frame)
scene.frame_start, scene.frame_end = 1, 49
use(first_rig)
scene.ky_library_name, scene.ky_library_category = "Waving", "Greeting"
saved = bpy.ops.kyoushvi.save_motion()
motion_path = os.path.join(FOLDER, "library", "motions", "Waving.json")
item = store.load_item(motion_path) if os.path.exists(motion_path) else {"frames": [], "fps": 0}
check("K7 Save Motion stores one pose per frame of the range",
      saved == {"FINISHED"} and len(item["frames"]) == 49 and item["fps"] == 24.0, (len(item["frames"]), item["fps"]))
source_track = {}
for frame in range(1, 50):
    scene.frame_set(frame)
    source_track[frame] = directions(first_rig)

other_arm = second_rig.pose.bones["upper_arm_fk.L"]
for frame, angle in ((1, 0.0), (140, 0.6)):
    other_arm.rotation_quaternion = Euler((angle, 0.0, 0.0)).to_quaternion()
    other_arm.keyframe_insert("rotation_quaternion", frame=frame)
underneath = {}
for frame in range(25, 96):
    scene.frame_set(frame)
    underneath[frame] = directions(second_rig)
use(second_rig)
START = 30
scene.frame_set(START)
scene.ky_library_item, scene.ky_library_part, scene.ky_library_ease = "motion/Waving", "ARMS", 6
pasted = bpy.ops.kyoushvi.apply_library_item()
track = {}
for frame in range(25, 96):
    scene.frame_set(frame)
    track[frame] = directions(second_rig)
arm_bones = ["ORG-upper_arm.L", "ORG-forearm.L"]
check("K7 the motion starts and ends on the animation that was already there",
      pasted == {"FINISHED"} and worst(track[START], underneath[START], arm_bones) < 0.5
      and worst(track[START + 48], underneath[START + 48], arm_bones) < 0.5
      and worst(track[START + 60], underneath[START + 60], arm_bones) < 3.0,
      (worst(track[START], underneath[START], arm_bones), worst(track[START + 48], underneath[START + 48], arm_bones)))
check("K7 in the middle the arm follows the library motion",
      max(worst(track[START + step], source_track[1 + step], arm_bones) for step in range(8, 41)) < 2.0,
      max(worst(track[START + step], source_track[1 + step], arm_bones) for step in range(8, 41)))
steps = [worst(track[frame], track[frame + 1], arm_bones) for frame in range(25, 95)]
source_steps = [worst(source_track[frame], source_track[frame + 1], arm_bones) for frame in range(1, 49)]
# Easing between two poses that are `gap` degrees apart over 6 frames peaks at 1.5 * gap / 6 per frame.
gap = worst(source_track[1], underneath[START], arm_bones)
check("K7 no jump between frames: never faster than the motion plus the ease itself",
      max(steps) < max(source_steps) + 1.5 * gap / 6.0 + 2.0, (max(steps), max(source_steps), gap))
switch = [curve for curve in action_fcurves(second_rig) if curve.data_path == 'pose.bones["upper_arm_parent.L"]["IK_FK"]']
check("K7 the arm fades to FK and back with the motion",
      len(switch) == 1 and switch[0].evaluate(START) == 0.0 and switch[0].evaluate(START + 6) == 1.0
      and switch[0].evaluate(START + 42) == 1.0 and switch[0].evaluate(START + 48) == 0.0,
      [(point.co.x, point.co.y) for point in switch[0].keyframe_points] if switch else None)

# ---- K8: other frame rate ----
rest_pose(second_rig)
scene.render.fps = 60
scene.frame_set(200)
bpy.ops.kyoushvi.apply_library_item()
frames = sorted({point.co.x for curve in action_fcurves(second_rig)
                 if curve.data_path == 'pose.bones["upper_arm_fk.L"].rotation_quaternion' for point in curve.keyframe_points})
# D-5 (Q-06): Every-frame keys is off by default, so the motion keeps only the keys it needs (whole frames, ends kept)
check("K8 at 60 fps the same motion still lasts two seconds", frames[0] == 200.0 and frames[-1] == 320.0
      and all(frame == round(frame) for frame in frames) and len(frames) <= 121,
      (frames[0], frames[-1], len(frames)))
scene.render.fps = 24

# ---- K9: backups and delete ----
use(first_rig)
scene.ky_library_name = "Wave"
bpy.ops.kyoushvi.save_pose()
check("K9 saving under the same name keeps the old file as .bak", os.path.exists(path + ".bak"))
scene.ky_library_item = "pose/Wave"
deleted = bpy.ops.kyoushvi.delete_library_item()
check("K9 Delete takes the item off the list and leaves a .bak",
      deleted == {"FINISHED"} and not os.path.exists(path) and os.path.exists(path + ".bak")
      and [entry["id"] for entry in library.listing()[0]] == ["motion/Waving"])

# ---- K10: refusals ----
def cancelled(call):
    try:
        return call() == {"CANCELLED"}
    except RuntimeError:
        return True


scene.ky_library_name = "  "
check("K10 an empty name is refused", cancelled(bpy.ops.kyoushvi.save_pose))
scene.ky_library_search = "nothing matches this"
check("K10 Apply without a chosen item is refused", cancelled(bpy.ops.kyoushvi.apply_library_item))
scene.ky_library_search = ""
scene.ky_library_item, scene.ky_library_part = "motion/Waving", "SELECTED"
for bone in first_rig.pose.bones:
    bone.select = False
check("K10 an item with nothing for the chosen part is refused", cancelled(bpy.ops.kyoushvi.apply_library_item))
for rig in (first_rig, second_rig):
    del rig["gacha_game"]
scene.ky_library_name = "Later"
check("K10 with no character nothing is saved or applied",
      cancelled(bpy.ops.kyoushvi.save_pose) and cancelled(bpy.ops.kyoushvi.apply_library_item)
      and not os.path.exists(os.path.join(FOLDER, "library", "poses", "Later.json")))
check("every operator explains itself", all(len(cls.bl_description) > 30 for cls in library._CLASSES))

failed = [name for name, ok in RESULTS if not ok]
print("F2.6 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
