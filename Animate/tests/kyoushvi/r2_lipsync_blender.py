# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R2 lipsync: the lower jaw / teeth follow the mouth, and the vowels (O included) are recognised.

Synthetic rigs cover each way the jaw can follow (face rig control, jaw bone, teeth shape key, mouth keys that
already move the teeth, nothing). When the harness results exist (E:\\Keshii\\Dev\\test-runs, not in the repo)
the seven test characters are checked too; they are opened read-only and never saved.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r2_lipsync_blender.py
"""
import math
import os
import sys
import tempfile
import wave
from pathlib import Path

import addon_utils
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "kyoushvi"))
RESULTS = []
work = Path(tempfile.mkdtemp(prefix="r2_lipsync_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import anim_utils, face_sliders, lipsync, mouth_follow  # noqa: E402
import vowel_synth  # noqa: E402

scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 24, 1.0

# ---------------------------------------------------------------- a sung song with known vowels
signal, truth = vowel_synth.song("female", seed=2, repeats=1)
song = work / "vocal.wav"
with wave.open(str(song), "wb") as handle:
    handle.setnchannels(2)
    handle.setsampwidth(2)
    handle.setframerate(vowel_synth.RATE)
    handle.writeframes(np.repeat((signal * 32767).astype("<i2")[:, None], 2, axis=1).tobytes())
opening, weights, heard = lipsync.analyse(str(song), 24)
labels = vowel_synth.frame_truth(truth, 24, len(weights))
accuracy = vowel_synth.accuracy(weights, labels)
check("R2 every sung vowel is recognised in at least 80 % of its frames (read from a wav file)",
      min(accuracy.values()) >= 0.8, {v: round(a, 2) for v, a in accuracy.items()})
check("R2 O is recognised (>= 80 %)", accuracy["O"] >= 0.8, accuracy["O"])
middle = {name: int((start + end) / 2 * 24) for name, start, end in truth}   # frame (from 0) of each vowel
silent = int(truth[0][1] * 24 / 2)

# ---------------------------------------------------------------- synthetic mouths
MOUTH = (0.0, -0.07, 1.45)


def mouth_mesh(name, rig, groups, key_moves, extra_keys=()):
    """Lips (upper row, lower row, chin row) and a separate lower-teeth piece behind them.
    `groups`: {vertex group: [part, ...]} with parts "upper", "lower", "chin", "teeth".
    `key_moves`: {part: dz} for the A key; `extra_keys`: [(key name, {part: dz})]."""
    x0, y0, z0 = MOUTH
    parts, verts = {}, []
    for part, z, y in (("upper", z0 + 0.002, y0), ("lower", z0 - 0.002, y0), ("chin", z0 - 0.012, y0 + 0.002)):
        parts[part] = list(range(len(verts), len(verts) + 5))
        verts += [(x0 + dx, y, z) for dx in (-0.02, -0.01, 0.0, 0.01, 0.02)]
    parts["teeth"] = list(range(len(verts), len(verts) + 4))
    verts += [(-0.01, y0 + 0.005, z0 - 0.001), (0.01, y0 + 0.005, z0 - 0.001),
              (0.01, y0 + 0.005, z0 - 0.005), (-0.01, y0 + 0.005, z0 - 0.005)]
    faces = []
    for top, bottom in (("upper", "lower"), ("lower", "chin")):
        a, b = parts[top], parts[bottom]
        faces += [(a[i], a[i + 1], b[i + 1], b[i]) for i in range(4)]
    faces.append(tuple(parts["teeth"]))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.parent = rig
    modifier = obj.modifiers.new("Armature", "ARMATURE")
    modifier.object = rig
    for group, members in groups.items():
        vertex_group = obj.vertex_groups.new(name=group)
        for part in members:
            vertex_group.add(parts[part], 1.0, "REPLACE")
    obj.shape_key_add(name="Basis")
    for key_name, moves in [("A", key_moves)] + list(extra_keys):
        block = obj.shape_key_add(name=key_name, from_mix=False)
        for part, dz in moves.items():
            for index in parts[part]:
                block.data[index].co.z += dz
    return obj


def armature(name, bones):
    """bones: [(name, head, tail, parent or None, deform)]."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for bone_name, head, tail, parent, deform in bones:
        bone = rig.data.edit_bones.new(bone_name)
        bone.head, bone.tail, bone.use_deform = head, tail, deform
        if parent:
            bone.parent = rig.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


HEAD = ("head", (0.0, 0.0, 1.40), (0.0, 0.0, 1.60), None, True)
LIPS_ONLY = {"lower": -0.004, "chin": -0.002, "upper": 0.001}


def evaluated_z(rig, bone):
    bpy.context.view_layer.update()
    return rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones[bone].tail.z


def curves_of(rig, prefix):
    """Bone or object curves under `prefix`, without the face slider keys (they live on the head bone)."""
    return [c for c in anim_utils.action_fcurves(rig) if c.data_path.startswith(prefix) and '["kyf_' not in c.data_path]


# 1. face rig control (Endfield / AKE): an Action constraint moves the lower teeth with Mouth-Shape-Control
rig = armature("ControlRig", [HEAD, ("Mouth-Shape-Control", (0.0, -0.10, 1.45), (0.0, -0.10, 1.46), "head", False),
                              ("faceMdToothDnJoint", (0.0, -0.065, 1.447), (0.0, -0.055, 1.447), "head", True)])
updown = bpy.data.actions.new("Mouth updown")
rig.animation_data_create()
rig.animation_data.action = updown
teeth_bone = rig.pose.bones["faceMdToothDnJoint"]
for frame, z in ((1, -0.008), (21, 0.008)):
    teeth_bone.location = (0.0, 0.0, z)
    teeth_bone.keyframe_insert("location", index=2, frame=frame)
rig.animation_data.action = None
teeth_bone.location = (0.0, 0.0, 0.0)
constraint = teeth_bone.constraints.new("ACTION")
constraint.target, constraint.subtarget = rig, "Mouth-Shape-Control"
constraint.transform_channel, constraint.target_space = "LOCATION_Z", "LOCAL"
constraint.min, constraint.max = -0.01, 0.01
constraint.action, constraint.frame_start, constraint.frame_end = updown, 1, 21
if hasattr(constraint, "action_slot") and updown.slots:
    constraint.action_slot = updown.slots[0]
mouth_mesh("ControlFace", rig, {"head": ["upper"], "faceMdToothDnJoint": ["lower", "chin", "teeth"]}, LIPS_ONLY)
plan = mouth_follow.plan(bpy.context, rig, "A")
check("R2 jaw: a face rig mouth control is found and opened downwards",
      plan["kind"] == "control" and plan["bone"] == "Mouth-Shape-Control" and plan["full"][0] < 0, plan)
closed_z = evaluated_z(rig, "faceMdToothDnJoint")
mouth_follow.set_pose(rig, plan, 1.0)
check("R2 jaw: opening the control lowers the lower teeth bone",
      closed_z - evaluated_z(rig, "faceMdToothDnJoint") > 0.002, closed_z - evaluated_z(rig, "faceMdToothDnJoint"))
mouth_follow.set_pose(rig, plan, 0.0)
scene.frame_set(1)
facts = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False)
check("R2 jaw: the lipsync report names what moves the teeth", facts["follow"] == "control"
      and "Mouth-Shape-Control" in facts["follow_note"] and set(facts["vowels"]) == set(lipsync.VOWELS), facts)
control_curves = curves_of(rig, 'pose.bones["Mouth-Shape-Control"].location')
check("R2 jaw: the control is keyed (one curve, thinned keys)",
      len(control_curves) == 1 and control_curves[0].array_index == 2
      and 2 < len(control_curves[0].keyframe_points) < len(opening) * 0.7,
      [(c.array_index, len(c.keyframe_points)) for c in control_curves])
scene.frame_set(1 + middle["A"])
open_value, open_z = rig.pose.bones["Mouth-Shape-Control"].location[2], evaluated_z(rig, "faceMdToothDnJoint")
scene.frame_set(1 + middle["I"])
i_value = rig.pose.bones["Mouth-Shape-Control"].location[2]
scene.frame_set(1 + silent)
quiet_value, quiet_z = rig.pose.bones["Mouth-Shape-Control"].location[2], evaluated_z(rig, "faceMdToothDnJoint")
check("R2 jaw: the teeth drop on a sung A, less on I, and close in silence (same timing as the lips)",
      open_value < i_value < 0.0 and abs(quiet_value) < 0.0005 and quiet_z - open_z > 0.001,
      (round(open_value, 4), round(i_value, 4), round(quiet_value, 5), round(quiet_z - open_z, 4)))
scene.frame_set(1 + middle["A"])
lips_a = face_sliders.owner(rig)["kyf_A"]
check("R2 jaw: the lips still take the vowel shape", lips_a > 0.4, lips_a)
keys_before = len(control_curves[0].keyframe_points)
again = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False)
check("R2 jaw: doing it again finds the (now keyed) control and replaces its keys",
      again["follow"] == "control" and len(control_curves[0].keyframe_points) == keys_before,
      (again["follow_note"], keys_before, len(control_curves[0].keyframe_points)))
bpy.ops.kyoushvi.clear_lipsync()
scene.frame_set(1 + middle["A"])
check("R2 jaw: Clear removes the jaw keys and closes the jaw",
      sum(len(c.keyframe_points) for c in curves_of(rig, 'pose.bones["Mouth-Shape-Control"]')) == 0
      and abs(rig.pose.bones["Mouth-Shape-Control"].location[2]) < 1e-6,
      ([len(c.keyframe_points) for c in curves_of(rig, 'pose.bones["Mouth-Shape-Control"]')],
       rig.pose.bones["Mouth-Shape-Control"].location[2], "ky_lipsync" in rig))
facts = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False, jaw=0.0)
check("R2 jaw: Jaw Follow 0 keys only the lips",
      facts["follow"] == "off"
      and sum(len(c.keyframe_points) for c in curves_of(rig, 'pose.bones["Mouth-Shape-Control"]')) == 0, facts)
check("R2 jaw: the Jaw Follow setting exists (0..1.5, default 1)",
      abs(scene.ky_lipsync_jaw - 1.0) < 1e-6 and bpy.types.Scene.bl_rna.properties["ky_lipsync_jaw"].hard_max == 1.5)

# 2. a plain jaw bone (hinge behind the mouth, tail at the chin)
rig = armature("JawRig", [HEAD, ("jaw", (0.0, -0.035, 1.462), (0.0, -0.072, 1.438), "head", True)])
rig.pose.bones["jaw"].rotation_mode = "XYZ"
mouth_mesh("JawFace", rig, {"head": ["upper"], "jaw": ["lower", "chin", "teeth"]}, LIPS_ONLY)
plan = mouth_follow.plan(bpy.context, rig, "A")
closed_z = evaluated_z(rig, "jaw")
mouth_follow.set_pose(rig, plan, 1.0)
dropped = closed_z - evaluated_z(rig, "jaw")
mouth_follow.set_pose(rig, plan, 0.0)
check("R2 jaw: a jaw bone is turned the way that opens the mouth (natural amount)",
      plan["kind"] == "jaw" and plan["bone"] == "jaw" and 0.002 < dropped < 0.02, (plan, round(dropped, 4)))
facts = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False)
rotation = curves_of(rig, 'pose.bones["jaw"].rotation_euler')
check("R2 jaw: the jaw bone rotation is keyed", facts["follow"] == "jaw" and len(rotation) == 1
      and 2 < len(rotation[0].keyframe_points) < len(opening) * 0.7,
      [(c.array_index, len(c.keyframe_points)) for c in rotation])
again = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False)
check("R2 jaw: doing it again still finds the (now keyed) jaw bone", again["follow"] == "jaw", again["follow_note"])

# 3. teeth shape key meant for opening
rig = armature("ShapeRig", [HEAD])
mouth_mesh("ShapeFace", rig, {"head": ["upper", "lower", "chin", "teeth"]}, LIPS_ONLY,
           [("TeethLowerOpen", {"teeth": -0.004})])
facts = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False)
scene.frame_set(1 + middle["A"])
teeth_a = face_sliders.owner(rig)["kyf_TeethLowerOpen"]
scene.frame_set(1 + silent)
check("R2 jaw: a lower-teeth shape key opens with the mouth",
      facts["follow"] == "shape" and teeth_a > 0.3 and face_sliders.owner(rig)["kyf_TeethLowerOpen"] < 0.05,
      (facts["follow_note"], round(teeth_a, 2)))

# 4. mouth keys that already move the teeth (WuWa, NTE): nothing added
rig = armature("KeysRig", [HEAD])
mouth_mesh("KeysFace", rig, {"head": ["upper", "lower", "chin", "teeth"]}, dict(LIPS_ONLY, teeth=-0.0035))
facts = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False)
check("R2 jaw: mouth keys that move the teeth already are left alone (and said so)",
      facts["follow"] == "keys" and "already" in facts["follow_note"]
      and not curves_of(rig, "pose.bones"), facts["follow_note"])

# 5. lips only, teeth that never move
rig = armature("LipsRig", [HEAD])
mouth_mesh("LipsFace", rig, {"head": ["upper", "lower", "chin", "teeth"]}, LIPS_ONLY)
facts = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False)
check("R2 jaw: when nothing moves the teeth the report says so", facts["follow"] == "none"
      and "teeth" in facts["follow_note"], facts["follow_note"])

# ---------------------------------------------------------------- the seven test characters (if present)
HARNESS = Path(r"E:\Keshii\Dev\test-runs")
CHARACTERS = {"Changli": ("WUTHERING_WAVES/Changli_result.blend", "keys"),
              "Jinhsi": ("runs2/WUWA_JINHSI/Jinhsi_result.blend", "keys"),
              "Carlotta": ("runs2/WUWA_CARLOTTA/Carlotta_result.blend", "keys"),
              "Yvonne": ("ARKNIGHTS_ENDFIELD/Yvonne_result.blend", "control"),
              "Laevatain": ("runs2/AKE_LAEVATAIN_PMX/Laevatain_result.blend", "control"),
              "Nanally": ("NEVERNESS_TO_EVERNESS/Nanally_result.blend", "keys"),
              "Mint": ("runs2/NTE_MINT_SWIMSUIT/Mint_result.blend", "keys")}
if os.environ.get("R2_SKIP_HARNESS") or not HARNESS.is_dir():
    print("SKIP harness characters (no %s)" % HARNESS)
else:
    from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
    for name, (relative, expected) in CHARACTERS.items():
        path = HARNESS / relative
        if not path.is_file():
            print("SKIP %s (no %s)" % (name, path))
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        scene = bpy.context.scene
        rig = pm.find_characters(scene)[0]
        face_sliders.set_up(scene, rig)
        plan = mouth_follow.plan(bpy.context, rig, lipsync.mouth_keys(rig)["OPEN"])
        detail = (plan["kind"], plan["note"])
        if plan["kind"] == "control":
            lower = [b for b in ("faceMdToothDnJoint", "faceMdJawDnJoint", "jawJoint") if b in rig.pose.bones]
            before = [evaluated_z(rig, b) for b in lower]
            mouth_follow.set_pose(rig, plan, 1.0)
            drop = max(b - evaluated_z(rig, n) for b, n in zip(before, lower))
            mouth_follow.set_pose(rig, plan, 0.0)
            detail += (round(drop * 1000, 1),)
            ok = drop > 0.002
        else:
            ok = True
        check("R2 jaw on %s: %s" % (name, expected), plan["kind"] == expected and ok, detail)

failed = [name for name, ok in RESULTS if not ok]
print("R2 lipsync: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
