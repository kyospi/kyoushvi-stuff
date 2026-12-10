# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R5 Copy Motion: body, face, movement and hair from one character onto another, every frame keyed.

Face keys matched between games (name lists from the test characters), two synthetic rigs that differ in size,
bone roll, A-pose angle, place and facing (as in the F2.6 test), the library round trip (Save Motion / Save Pose
now carry the face and movement), the panel, and, when the harness results exist (E:\\Keshii\\Dev\\test-runs, not
in the repo), a real copy from Changli (WuWa) onto Yvonne (Endfield) with hair spring, opened read-only.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r5_copy_motion_blender.py
"""
import math
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
FOLDER = tempfile.mkdtemp(prefix="animate_copy_")
os.environ["ANIMATE_CONFIG_DIR"] = FOLDER
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import activity, copy_motion, face_sliders, results  # noqa: E402
from setup_wizard.kyoushvi import library_store as store  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from setup_wizard.kyoushvi import pose_library  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

# ---------------------------------------------------------------- face keys between games (no Blender data)
WUWA = ["A", "E", "I", "O", "U", "M_Smile_R", "M_Smile_L", "M_Laugh", "M_Anger", "E_Close", "E_Close.L",
        "E_Close.R", "TD_Scale_x", "Pupil_L"]
NANALLY = ["jawOpen", "jawOpen_a", "jawOpen_yi", "jawOpen_wu", "jawOpen_ei", "jawOpen_o", "LPSmouthSmile",
           "daxiao", "biyan", "biyan_L", "biyan_R", "TD_Scale"]
MINT = ["jawOpen_a", "jawOpen_yi", "jawOpen_wu", "jawOpen_ei", "jawOpen_o", "biyan", "biyan_l", "biyan_r"]
ENDFIELD = ["Blink", "Blink_L", "Blink_R", "A", "I", "U", "E", "O", "mouth_happy_m", "mouth_laugh_a",
            "mouth_angry_m", "mouth_a_normal"]
PMX = ["Mouth_A01", "にっこり", "ワ", "∧"]
mapping, unmatched = copy_motion.face_map(WUWA, ENDFIELD)
check("R5 face WuWa -> Endfield: same names, the two smile halves onto one smile (half each), eyes",
      mapping["A"] == [("A", 1.0)] and mapping["M_Smile_L"] == [("mouth_happy_m", 0.5)]
      and mapping["M_Smile_R"] == [("mouth_happy_m", 0.5)] and mapping["E_Close"] == [("Blink", 1.0)]
      and mapping["E_Close.L"] == [("Blink_L", 1.0)] and mapping["M_Laugh"] == [("mouth_laugh_a", 1.0)]
      and "TD_Scale_x" in unmatched and "Pupil_L" in unmatched, (mapping, unmatched))
mapping, unmatched = copy_motion.face_map(NANALLY, WUWA)
check("R5 face NTE -> WuWa: vowels by meaning, one smile onto both halves, biyan = E_Close",
      mapping["jawOpen_a"] == [("A", 1.0)] and mapping["jawOpen_yi"] == [("I", 1.0)]
      and mapping["jawOpen_o"] == [("O", 1.0)] and mapping["LPSmouthSmile"] == [("M_Smile_L", 1.0), ("M_Smile_R", 1.0)]
      and mapping["biyan"] == [("E_Close", 1.0)] and mapping["biyan_L"] == [("E_Close.L", 1.0)]
      and "TD_Scale" in unmatched, (mapping, unmatched))
mapping, _unmatched = copy_motion.face_map(MINT, WUWA)
check("R5 face: NTE's lower-case biyan_l is found too", mapping.get("biyan_l") == [("E_Close.L", 1.0)], mapping)
mapping, _unmatched = copy_motion.face_map(ENDFIELD, PMX)
check("R5 face onto a character with only an open key: the vowels share it, less open (as lipsync)",
      mapping["A"] == [("Mouth_A01", 1.0)] and mapping["I"] == [("Mouth_A01", 0.45)]
      and mapping["mouth_happy_m"] == [("にっこり", 1.0)] and mapping["mouth_laugh_a"] == [("ワ", 1.0)], mapping)
mapping, unmatched = copy_motion.face_map(WUWA, ENDFIELD, ["A", "TD_Scale_x"])
check("R5 face: only the keys that move are matched and reported",
      list(mapping) == ["A"] and unmatched == ["TD_Scale_x"], (mapping, unmatched))
check("R5 Flip swaps the sides of face keys",
      [store.mirror_face_name(n) for n in ("M_Smile_L", "E_Close.R", "biyan_l", "eyeBlinkLeft", "Blink")]
      == ["M_Smile_R", "E_Close.L", "biyan_r", "eyeBlinkRight", "Blink"])

# ---------------------------------------------------------------- two synthetic characters
scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 24, 1.0
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
LIMBS = ("upper_arm", "forearm", "hand", "thigh", "shin", "foot")
WATCH = ["chest", "head"] + ["ORG-%s%s" % (base, side) for base in LIMBS for side in (".L", ".R")]


def build_rig(name, size, roll, arm_out, keys, game):
    """A small Rigify-like rig (as tests/kyoushvi/f2_6_pose_library_blender.py) with a face mesh."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = game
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
            ("hand_ik" + side, (elbow + 0.06 * sign, -0.04, 0.88), (elbow + 0.08 * sign, -0.05, 0.8), "root"),
        ]
    # A finger as Rigify builds it: palm under the (IK/FK switched) ORG hand, a driven MCH "drv" bone, then the
    # control; the ORG finger follows the control.
    tip = (0.1 + arm_out + 0.08, -0.05, 0.8)
    layout += [("ORG-palm.01.L", tip, (tip[0] + 0.01, tip[1] - 0.005, tip[2] - 0.03), None),
               ("MCH-f_index.01_drv.L", (tip[0] + 0.01, tip[1] - 0.005, tip[2] - 0.03),
                (tip[0] + 0.015, tip[1] - 0.01, tip[2] - 0.07), "ORG-palm.01.L"),
               ("f_index.01.L", (tip[0] + 0.01, tip[1] - 0.005, tip[2] - 0.03),
                (tip[0] + 0.015, tip[1] - 0.01, tip[2] - 0.07), "MCH-f_index.01_drv.L")]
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
    edit["ORG-palm.01.L"].parent = edit["ORG-hand.L"]
    bpy.ops.object.mode_set(mode="POSE")
    for side in (".L", ".R"):
        for base in ("upper_arm_parent", "thigh_parent"):
            rig.pose.bones[base + side]["IK_FK"] = 0.0
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
    for side in (".L", ".R"):   # IK_FK 0 = the ORG hand follows the IK hand, 1 = the FK hand (as Rigify)
        follow = rig.pose.bones["ORG-hand" + side].constraints.new("COPY_TRANSFORMS")
        follow.target, follow.subtarget = rig, "hand_ik" + side
        switch = follow.driver_add("influence").driver
        switch.type, switch.expression = "SCRIPTED", "1-v"
        variable = switch.variables.new()
        variable.name, variable.type = "v", "SINGLE_PROP"
        variable.targets[0].id = rig
        variable.targets[0].data_path = 'pose.bones["upper_arm_parent%s"]["IK_FK"]' % side
    rig.pose.bones["hand_fk.L"]["kyh_fist_L"] = 0.0     # a hand slider bends the finger's drv bone
    drv = rig.pose.bones["MCH-f_index.01_drv.L"]
    drv.rotation_mode = "XYZ"
    bend = drv.driver_add("rotation_euler", 0).driver
    bend.type, bend.expression = "SCRIPTED", "v*1.2"
    variable = bend.variables.new()
    variable.name, variable.type = "v", "SINGLE_PROP"
    variable.targets[0].id = rig
    variable.targets[0].data_path = 'pose.bones["hand_fk.L"]["kyh_fist_L"]'
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh = bpy.data.meshes.new(name + "Face")
    z = 1.48 * size
    mesh.from_pydata([(x * 0.02, -0.08, z + y * 0.02) for y in range(3) for x in range(3)], [],
                     [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7)])
    face = bpy.data.objects.new(name + "Face", mesh)
    scene.collection.objects.link(face)
    face.parent = rig
    face.modifiers.new("Armature", "ARMATURE").object = rig
    face.vertex_groups.new(name="head").add(list(range(9)), 1.0, "REPLACE")
    face.shape_key_add(name="Basis")
    for number, key in enumerate(keys):
        block = face.shape_key_add(name=key, from_mix=False)
        block.data[number % 9].co.y -= 0.01
        block.value = 0.0   # a new shape key starts at 1 in Blender 5.2; a character's start at 0
    face_sliders.set_up(scene, rig)
    return rig


def directions(rig, names=WATCH):
    """Where bones point in the rig's own space, the root bone's turn taken out (the body is copied under it)."""
    bpy.context.view_layer.update()
    root = pose_library._root_delta(rig).inverted().to_3x3()
    return {name: (root @ (rig.pose.bones[name].tail - rig.pose.bones[name].head)).normalized() for name in names}


def worst(first, second, names=WATCH):
    return max(math.degrees(first[name].angle(second[name])) for name in names)


FINGER = ["ORG-f_index.01.L"]


def finger_error(first=1, last=20):
    """Worst angle of the copied finger against the source's over the frames."""
    error = 0.0
    for frame in range(first, last + 1, 3):
        scene.frame_set(frame)
        error = max(error, worst(directions(source, FINGER), directions(target, FINGER), FINGER))
    return round(error, 2)


def slider(rig, key):
    return float(face_sliders.owner(rig)[face_sliders.prop_name(key)])


def key_slider(rig, key, frame, value):
    owner = face_sliders.owner(rig)
    owner[face_sliders.prop_name(key)] = value
    owner.keyframe_insert('["%s"]' % face_sliders.prop_name(key), frame=frame, group="Face")


def keys_on(rig, needle, first, last):
    return max((sum(1 for p in c.keyframe_points if first - 1e-4 <= p.co.x <= last + 1e-4)
                for c in action_fcurves(rig) if needle in c.data_path), default=0)


source = build_rig("Hero", 1.0, 0.0, 0.10, ["A", "I", "U", "E", "O", "M_Smile_L", "M_Smile_R", "E_Close",
                                           "TD_Scale_x", "Pupil_L", "M_Laugh"], "WUTHERING_WAVES")
target = build_rig("Other", 1.25, 0.8, 0.22, ["A", "I", "U", "E", "O", "mouth_happy_m", "Blink", "eye_happy_m_R",
                                             "mouth_laugh_a"], "ARKNIGHTS_ENDFIELD")
target.location = (2.0, 1.0, 0.0)
target.rotation_euler = (0.0, 0.0, math.radians(90.0))
scene.frame_start, scene.frame_end = 1, 20
bones = source.pose.bones
for frame, angle in ((1, 0.0), (10, 50.0), (20, 20.0)):
    bones["upper_arm_fk.L"].rotation_quaternion = Quaternion((0, 1, 0), math.radians(angle))
    bones["upper_arm_fk.L"].keyframe_insert("rotation_quaternion", frame=frame)
    bones["forearm_fk.R"].rotation_quaternion = Quaternion((1, 0, 0), math.radians(angle * 0.8))
    bones["forearm_fk.R"].keyframe_insert("rotation_quaternion", frame=frame)
    bones["torso"].location = (0.0, 0.0, -0.05 if frame == 10 else 0.0)
    bones["torso"].keyframe_insert("location", frame=frame)
    source.location = (0.0, 0.0, 0.3 if frame == 10 else 0.0)            # a jump in Object Mode
    source.keyframe_insert("location", frame=frame)
    # the root is turned 19 deg (where the character was placed, Kyoushvi's Endfield file) and walks forward,
    # the way it faces
    facing = Quaternion((0, 0, 1), math.radians(19.0))
    bones["root"].rotation_quaternion = facing
    bones["root"].location = facing @ Vector((0.0, 0.5 * (frame - 1) / 19.0, 0.0))
    bones["root"].keyframe_insert("location", frame=frame)
    bones["root"].keyframe_insert("rotation_quaternion", frame=frame)
    bones["f_index.01.L"].rotation_quaternion = Quaternion((1, 0, 0), math.radians(angle * 1.2))
    bones["f_index.01.L"].keyframe_insert("rotation_quaternion", frame=frame)
for side in (".L", ".R"):   # the source's arms are in FK (as Kyoushvi's), the target's in IK at another pose
    bones["upper_arm_parent" + side]["IK_FK"] = 1.0
target.pose.bones["hand_ik.L"].rotation_quaternion = Quaternion((0, 1, 0), math.radians(70.0))
target.pose.bones["hand_ik.L"].location = (0.0, 0.1, 0.0)
for frame, value in ((1, 0.0), (10, 1.0), (20, 0.0)):
    key_slider(source, "A", frame, value)
for frame, value in ((1, 0.0), (5, 1.0), (8, 0.0)):
    key_slider(source, "E_Close", frame, value)
key_slider(source, "M_Smile_L", 1, 1.0)
key_slider(source, "M_Smile_R", 1, 1.0)
key_slider(source, "TD_Scale_x", 1, 0.5)
# a face rig drives M_Laugh too (a scripted driver on a control, as Endfield's face rig): read from the mesh
source["laugh_ctrl"] = 0.0
for frame, value in ((1, 0.0), (10, 0.25), (20, 0.0)):
    source["laugh_ctrl"] = value
    source.keyframe_insert('["laugh_ctrl"]', frame=frame)
laugh = source.children[0].data.shape_keys.animation_data.drivers.find('key_blocks["M_Laugh"].value').driver
laugh.type = "SCRIPTED"
control = laugh.variables.new()
control.name, control.type = "ctrl", "SINGLE_PROP"
control.targets[0].id, control.targets[0].data_path = source, '["laugh_ctrl"]'
laugh.expression = "ctrl*2+kyf"
source.update_tag()
# the target had its own motion there: it is replaced
target.pose.bones["upper_arm_fk.L"].rotation_quaternion = Quaternion((0, 0, 1), 1.0)
target.pose.bones["upper_arm_fk.L"].keyframe_insert("rotation_quaternion", frame=5)
key_slider(target, "A", 12, 0.7)

scene.ky_character = target
scene.ky_copy_source = None
check("R5 From defaults to the other character, and the dropdown names it",
      copy_motion.source_of(bpy.context) == source and scene.ky_copy_from == source.name, scene.ky_copy_from)
check("R5 From lists characters but not the one being animated",
      copy_motion._is_source(scene, source) and not copy_motion._is_source(scene, target))
check("R5 the four choices are on by default",
      all(getattr(scene, "ky_copy_" + n) for n in ("body", "face", "move", "hair")))
bpy.context.view_layer.update()   # matrix_world follows location only after an update
before_place = target.matrix_world.copy()
activity.clear()
started = time.time()
result = bpy.ops.kyoushvi.copy_motion()
print("copy took %.2f s for 20 frames" % (time.time() - started))
check("R5 Copy Motion runs", result == {"FINISHED"}, result)
worst_angle = 0.0
for frame in (1, 5, 10, 15, 20):
    scene.frame_set(frame)
    worst_angle = max(worst_angle, worst(directions(source), directions(target)))
check("R5 body: every bone points the same way in its own rig on every frame (other size, roll, A-pose)",
      worst_angle < 2.0, round(worst_angle, 3))
# D-5 (Q-06): Every-frame keys is off by default, so the copy keeps only the keys the motion needs (frames 1 and 20
# stay keyed); the bone directions above, frame 5 included, show the target's own key there is replaced.
arm_frames = sorted(p.co.x for c in action_fcurves(target)
                    if c.data_path == 'pose.bones["upper_arm_fk.L"].rotation_quaternion' for p in c.keyframe_points)
check("R5 body: keyed from frame 1 to 20 on whole frames (only the keys it needs), the target's own key at frame 5 "
      "replaced", arm_frames and arm_frames[0] == 1.0 and arm_frames[-1] == 20.0
      and all(frame == round(frame) for frame in arm_frames)
      and keys_on(target, 'pose.bones["upper_arm_fk.L"].rotation_quaternion', 1, 20) <= 20,
      (arm_frames[:3], arm_frames[-1:], keys_on(target, 'pose.bones["upper_arm_fk.L"].rotation_quaternion', 1, 20)))
values = []
for frame in range(1, 21):
    scene.frame_set(frame)
    values.append((slider(source, "A"), slider(target, "A"), slider(target, "mouth_happy_m"),
                   slider(source, "E_Close"), slider(target, "Blink")))
check("R5 face: A follows frame for frame (the target's own A key replaced)",
      max(abs(a - b) for a, b, *_rest in values) < 0.01, [round(v[1], 2) for v in values])
check("R5 face: the two WuWa smile halves make Endfield's whole smile",
      all(abs(v[2] - 1.0) < 0.01 for v in values), [round(v[2], 2) for v in values][:3])
check("R5 face: the blink comes across (E_Close -> Blink)",
      max(abs(v[3] - v[4]) for v in values) < 0.01 and max(v[4] for v in values) > 0.99)
check("R5 face: keyed on every frame", keys_on(target, '["kyf_A"]', 1, 20) == 20)
scene.frame_set(10)
check("R5 face: a key a face rig drives comes across as it shows (control 0.25 x 2 -> Grin 0.5)",
      abs(slider(target, "mouth_laugh_a") - 0.5) < 0.01, round(slider(target, "mouth_laugh_a"), 3))
for rig in (source, target):   # the source's M_Laugh has a face-rig-like driver, the target's only sliders
    blocks = copy_motion._face_blocks(scene, rig)
    reader = copy_motion._FaceReader(scene, blocks)
    try:
        scene.frame_set(7)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        quick, real = reader.read(depsgraph, 7), copy_motion._read_face(blocks, depsgraph)
    finally:
        reader.close()
    check("R5 %s: the one-vertex stand-in reads what the real face shows (drivers copied)" % rig.name,
          not reader.needs_meshes and all(abs(quick[k] - real[k]) < 1e-4 for k in blocks)
          and real.get("M_Laugh", real.get("mouth_laugh_a", 0)) is not None,
          {k: (round(quick[k], 3), round(real[k], 3)) for k in blocks if abs(quick[k] - real[k]) >= 1e-4})
check("R5 the stand-in is gone afterwards", not any(o.name.startswith("KY Copy Motion") for o in bpy.data.objects)
      and not any(m.name.startswith("KY Copy Motion") for m in bpy.data.meshes))
lines = [entry["text"] for entry in activity.entries()]
check("R5 report: what was copied, and the face key with no match",
      any("Hero copied onto Other, frames 1-20" in t and "body" in t and "movement" in t for t in lines)
      and any("TD_Scale_x" in t and "no match" in t for t in lines) and not any("Pupil_L" in t for t in lines), lines)
scene.frame_set(1)
place_1 = target.matrix_world.copy()
scene.frame_set(10)
place_10 = target.matrix_world.copy()
scene.frame_set(20)
root_20 = target.pose.bones["root"].location.copy()
check("R5 move: the target stays where it stood and keeps its facing on the first frame",
      max(abs(a - b) for row_a, row_b in zip(place_1, before_place) for a, b in zip(row_a, row_b)) < 1e-4,
      (tuple(round(v, 4) for v in place_1.translation), tuple(round(v, 3) for v in place_1.to_euler()),
       tuple(round(v, 4) for v in before_place.translation), tuple(round(v, 3) for v in before_place.to_euler())))
check("R5 move: the jump comes across, scaled to the taller character (0.3 m x 1.25)",
      abs((place_10.translation - place_1.translation).z - 0.375) < 0.005,
      round((place_10.translation - place_1.translation).z, 4))
check("R5 move: the root bone travels as the source's, scaled (0.5 x 1.25)",
      abs(root_20.y - 0.625) < 0.005, tuple(round(v, 4) for v in root_20))
turns = []
for frame in (1, 10, 20):
    scene.frame_set(frame)
    turns.append(round(math.degrees(target.pose.bones["root"].rotation_quaternion.angle), 3))
check("R5 move: the root keeps the target's own turn (the source's 19 deg is where it stood, not motion)",
      max(turns) < 0.01, turns)
check("R5 fingers: the copied finger points as the source's, though the target's arm was in IK (the switch is "
      "set to FK before the bones are solved)", finger_error() < 2.0, finger_error())
for frame in (1, 20):   # the target's own hand slider bends the finger: it goes to 0 before the bones are solved
    target.pose.bones["hand_fk.L"]["kyh_fist_L"] = 1.0
    target.pose.bones["hand_fk.L"].keyframe_insert('["kyh_fist_L"]', frame=frame)
bpy.ops.kyoushvi.copy_motion()
scene.frame_set(10)
check("R5 fingers: the target's own hand slider is off in the copied frames and the finger still matches",
      abs(float(target.pose.bones["hand_fk.L"]["kyh_fist_L"])) < 1e-6 and finger_error() < 2.0,
      (float(target.pose.bones["hand_fk.L"]["kyh_fist_L"]), finger_error()))

# Face only, onto the motion just made
scene.ky_copy_body = scene.ky_copy_move = False
key_slider(source, "A", 10, 0.5)
arm_before = [p.co.y for c in action_fcurves(target) if c.data_path.endswith('"upper_arm_fk.L"].rotation_quaternion')
              for p in c.keyframe_points]
bpy.ops.kyoushvi.copy_motion()
scene.frame_set(10)
arm_after = [p.co.y for c in action_fcurves(target) if c.data_path.endswith('"upper_arm_fk.L"].rotation_quaternion')
             for p in c.keyframe_points]
check("R5 Face only: the face is copied again, the body is left alone",
      abs(slider(target, "A") - 0.5) < 0.01 and arm_before == arm_after, round(slider(target, "A"), 3))
scene.ky_copy_body = scene.ky_copy_move = True

# ---------------------------------------------------------------- library: other files
scene.ky_character = source
scene.ky_library_name, scene.ky_library_category = "Jump smile", "Test"
check("R5 Save Motion keeps body, face and movement", bpy.ops.kyoushvi.save_motion() == {"FINISHED"})
saved = store.load_item(os.path.join(FOLDER, "library", "motions", "Jump smile.json"))
check("R5 the saved motion holds the face keys that move, all face names, and the movement",
      set(saved["face"]["values"]) == {"A", "M_Smile_L", "M_Smile_R", "E_Close", "TD_Scale_x", "M_Laugh"}
      and "Pupil_L" in saved["face"]["names"] and saved["move"]["object"] and saved["move"]["root"]
      and len(saved["frames"]) == 20, (sorted(saved["face"]["values"]), bool(saved["move"])))
scene.frame_end = 80
scene.ky_character = target
pose_library.refresh()
scene.ky_library_item = "motion/Jump smile"
scene.ky_library_ease = 0
scene.frame_set(40)
result = bpy.ops.kyoushvi.apply_library_item()
scene.frame_set(49)
smile_49 = slider(target, "mouth_happy_m")
z_49 = target.matrix_world.translation.z
scene.frame_set(40)
check("R5 Apply a saved motion: the face and the jump come along from the current frame",
      result == {"FINISHED"} and abs(smile_49 - 1.0) < 0.01
      and abs((z_49 - target.matrix_world.translation.z) - 0.375) < 0.005
      and keys_on(target, '["kyf_mouth_happy_m"]', 40, 59) == 20, (result, smile_49, z_49))
scene.ky_character = source
scene.frame_set(10)
scene.ky_library_name = "Smile pose"
bpy.ops.kyoushvi.save_pose()
pose = store.load_item(os.path.join(FOLDER, "library", "poses", "Smile pose.json"))
check("R5 Save Pose keeps the face too (closing F2.6's open point)",
      pose["face"]["values"].get("M_Smile_L") == [1.0] and "move" not in pose, pose.get("face", {}).get("values"))
scene.ky_character = target
scene.frame_set(70)
pose_library.refresh()
scene.ky_library_item = "pose/Smile pose"
scene.ky_library_key = True
key_slider(target, "mouth_happy_m", 70, 0.0)
bpy.ops.kyoushvi.apply_library_item()
scene.frame_set(69)
scene.frame_set(70)
check("R5 Apply a saved pose puts its face on and keys it", abs(slider(target, "mouth_happy_m") - 1.0) < 0.01,
      slider(target, "mouth_happy_m"))


# ---------------------------------------------------------------- panel
class FakeLayout:
    def __init__(self, log=None):
        self.log = log if log is not None else {"operators": [], "props": [], "labels": []}

    def operator(self, idname, **_kwargs):
        self.log["operators"].append(idname)
        return SimpleNamespace()

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


layout = FakeLayout()
pose_library.draw(layout, bpy.context)
check("R5 panel: Body/Face/Move/Hair, From and Copy Motion in Poses & library",
      {"ky_copy_body", "ky_copy_face", "ky_copy_move", "ky_copy_hair", "ky_copy_from"} <= set(layout.log["props"])
      and "kyoushvi.copy_motion" in layout.log["operators"], layout.log)
check("R5 panel: the line under Copy Motion says from whom, onto whom, which frames",
      any("Hero onto Other, frames 1-80" in text for text in layout.log["labels"]), layout.log["labels"])
bpy.data.objects.remove(source, do_unlink=True)
layout = FakeLayout()
pose_library.draw(layout, bpy.context)
check("R5 panel: with one character there is no Copy Motion button, a hint instead",
      "kyoushvi.copy_motion" not in layout.log["operators"] and not bpy.ops.kyoushvi.copy_motion.poll())

# ---------------------------------------------------------------- real characters (if present)
HARNESS = Path(r"E:\Keshii\Dev\test-runs")
CHANGLI = HARNESS / "WUTHERING_WAVES" / "Changli_result.blend"
YVONNE = HARNESS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"
if os.environ.get("R5_SKIP_HARNESS") or not (CHANGLI.is_file() and YVONNE.is_file()):
    print("SKIP harness characters (no %s)" % HARNESS)
else:
    bpy.ops.wm.open_mainfile(filepath=str(CHANGLI), load_ui=False)
    scene = bpy.context.scene
    changli = pm.find_characters(scene)[0]
    with bpy.data.libraries.load(str(YVONNE)) as (found, wanted):
        wanted.objects = list(found.objects)
    yvonne = next(o for o in wanted.objects if o is not None and o.type == "ARMATURE" and o.get("gacha_game"))
    for obj in wanted.objects:
        if obj is not None and (obj is yvonne or obj.parent is yvonne or any(
                m.type == "ARMATURE" and m.object is yvonne for m in getattr(obj, "modifiers", []))):
            scene.collection.objects.link(obj)
    yvonne.location.x += 1.5
    scene.render.fps, scene.render.fps_base = 24, 1.0
    scene.frame_start, scene.frame_end = 1, 24
    scene.ky_character = changli
    face_sliders.set_up(scene, changli)
    for frame, value in ((1, 0.0), (12, 1.0), (24, 0.0)):
        key_slider(changli, "A", frame, value)
        key_slider(changli, "M_Smile_L", frame, 1.0 - value)
        key_slider(changli, "M_Smile_R", frame, 1.0 - value)
        arm = changli.pose.bones["upper_arm_fk.L"]
        arm.rotation_mode = "QUATERNION"
        arm.rotation_quaternion = Quaternion((0, 1, 0), math.radians(40.0 * value))
        arm.keyframe_insert("rotation_quaternion", frame=frame)
    blocks = copy_motion._face_blocks(scene, changli)
    reader = copy_motion._FaceReader(scene, blocks)
    try:
        scene.frame_set(12)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        quick, real = reader.read(depsgraph, 12), copy_motion._read_face(blocks, depsgraph)
    finally:
        reader.close()
    off = {k: (round(quick[k], 3), round(real[k], 3)) for k in blocks if abs(quick[k] - real[k]) >= 1e-4}
    check("R5 Changli: the one-vertex stand-in reads every face key as the real face shows it (WuWa face drivers)",
          not reader.needs_meshes and not off and len(blocks) > 100, (len(blocks), off))
    scene.ky_motion_target, scene.ky_spring_preset = "HAIR", "HAIR"
    spring = bpy.ops.kyoushvi.bake_spring()
    check("R5 Changli: hair spring made (to be made again on Yvonne)",
          spring == {"FINISHED"} and "HAIR" in results.spring_parts(changli), results.spring_parts(changli))
    scene.ky_character = yvonne
    scene.ky_copy_source = changli
    started = time.time()
    activity.clear()
    result = bpy.ops.kyoushvi.copy_motion()
    took = time.time() - started
    print("Changli -> Yvonne, 24 frames: %.1f s" % took)
    print("\n".join(entry["text"] for entry in activity.entries()))
    scene.frame_set(12)
    a_12, happy_12 = slider(yvonne, "A"), slider(yvonne, "mouth_happy_m")
    scene.frame_set(1)
    happy_1 = slider(yvonne, "mouth_happy_m")
    from setup_wizard.kyoushvi import sway_spring
    chains = sway_spring.chains(yvonne, "HAIR")
    hair_bones = [bone for chain in chains for bone in chain]
    check("R5 Changli (WuWa) -> Yvonne (Endfield): copied with mouth A and smile matched",
          result == {"FINISHED"} and abs(a_12 - 1.0) < 0.02 and happy_12 < 0.02 and abs(happy_1 - 1.0) < 0.02,
          (result, round(a_12, 3), round(happy_12, 3), round(happy_1, 3)))
    # Q-12: the spring is a layer over the rig's own keys (NLA track "Animate Spring", record ky_spring_layer), not
    # keys in the rig's action or rows in the key ledger. D-5 (Q-06): Every-frame keys is off by default, so each
    # strand keeps only the keys its swing needs, but every strand tip still has keys from the first copied frame to
    # the last (the layer adds one edge key outside each end).
    _action, _slot, bag = sway_spring._layer_bag(yvonne)
    tip_spans = {}
    for chain in chains:
        prefix = 'pose.bones["%s"].rotation' % chain[-1].name
        frames = [point.co.x for curve in (bag.fcurves if bag is not None else ())
                  if curve.data_path.startswith(prefix) for point in curve.keyframe_points]
        tip_spans[chain[-1].name] = (min(frames), max(frames)) if frames else None
    short = {name: span for name, span in tip_spans.items() if span is None or span[0] > 1 or span[1] < 24}
    check("R5 Yvonne gets her own hair spring baked over the copied frames (the spring layer, every strand tip "
          "keyed from frame 1 to 24)",
          "HAIR" in results.spring_parts(yvonne) and sway_spring.layer_parts(yvonne).get("HAIR") == (1, 24)
          and len(tip_spans) == len(chains) > 0 and not short,
          (results.spring_parts(yvonne), sway_spring.layer_parts(yvonne), len(chains), short))
    own_hair = sum(keys_on(yvonne, 'pose.bones["%s"]' % bone.name, 1, 24) for bone in hair_bones)
    check("R5 the spring keys are not written into Yvonne's own action (its hair has none; the layer holds them)",
          own_hair == 0, own_hair)
    # What the layer does to the hair: each frame with the layer on, then muted with the hair at rest (a muted layer
    # writes nothing, so the rest pose has to be put back by hand to see the hair without it)
    track = sway_spring.layer_track(yvonne)
    turn = {}
    for frame in range(1, 25):
        scene.frame_set(frame)
        shown = {bone.name: bone.matrix_basis.to_quaternion() for bone in hair_bones}
        track.mute = True
        for bone in hair_bones:
            bone.rotation_quaternion, bone.rotation_euler = (1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            bone.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
        scene.frame_set(frame)
        for bone in hair_bones:
            angle = math.degrees(shown[bone.name].rotation_difference(bone.matrix_basis.to_quaternion()).angle)
            turn[bone.name] = max(turn.get(bone.name, 0.0), angle)
        track.mute = False
    scene.frame_set(1)
    largest = max(turn.items(), key=lambda item: item[1], default=("", 0.0))
    check("R5 the copied spring layer moves Yvonne's hair (a strand bone turns 1 degree or more against no layer)",
          largest[1] >= 1.0, (largest[0], round(largest[1], 2)))
    check("R5 a short copy stays quick (24 frames under 60 s, hair bake included)", took < 60.0, round(took, 1))

failed = [name for name, ok in RESULTS if not ok]
print("R5 copy motion: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
