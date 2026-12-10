# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R7: the skirt follows the legs (Kyoushvi, 21 Nov 2026, Elyms sitting: the skirt cut through her raised thighs).

A synthetic rig: hips, two thighs (ORG + DEF, skin rings for their radius), skirt chains in front of and behind the
left thigh, a sleeve far from the legs. Checks the shares, that nothing moves until a thigh does (rest, hips, the rig
object, a user key), the follow on a raised thigh, and that turning it off gives the old skirt back exactly.
Spec: docs/kyoushvi/specs/R7-skirt-follow.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r7_skirt_follow_blender.py
"""
import json
import math
import sys
from pathlib import Path

import addon_utils
import bmesh
import bpy
from mathutils import Matrix, Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import activity, skirt_follow  # noqa: E402

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

rig = bpy.data.objects.new("Sitter", bpy.data.armatures.new("Sitter"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "NEVERNESS_TO_EVERNESS"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
hips = edit.new("DEF-spine")
hips.head, hips.tail = (0, 0, 0.95), (0, 0, 1.10)
for side, x in (("L", 0.1), ("R", -0.1)):
    for prefix in ("ORG", "DEF"):
        thigh = edit.new("%s-thigh.%s" % (prefix, side))
        thigh.head, thigh.tail, thigh.parent = (x, 0, 0.95), (x, 0, 0.53), hips
CHAINS = {"Bn_qunbai_fl": ((0.1, -0.10), (0.1, -0.11), (0.1, -0.12)),     # in front of the left thigh
          "Bn_qunbai_bl": ((0.1, 0.10), (0.1, 0.11), (0.1, 0.12))}        # behind it
for chain, points in CHAINS.items():
    previous = hips
    for index in range(2):
        bone = edit.new("%s_a%02d" % (chain, index + 1))
        bone.head = (points[index][0], points[index][1], 0.95 - 0.15 * index)
        bone.tail = (points[index + 1][0], points[index + 1][1], 0.80 - 0.15 * index)
        bone.parent, bone.use_connect = previous, index > 0
        previous = bone
sleeve = edit.new("Bn_xiuzi_l_a01")
sleeve.head, sleeve.tail, sleeve.parent = (0.5, 0, 1.30), (0.62, 0, 1.30), hips
bpy.ops.object.mode_set(mode="OBJECT")
clothes = rig.data.collections.new("Clothes")
for bone in rig.data.bones:
    if bone.name.startswith("Bn_"):
        clothes.assign(bone)
for bone in rig.pose.bones:
    bone.rotation_mode = "QUATERNION"

mesh = bpy.data.meshes.new("Legs")
shape = bmesh.new()
for x in (0.1, -0.1):
    for ring in range(17):
        bmesh.ops.create_circle(shape, cap_ends=False, segments=16, radius=0.06,
                                matrix=Matrix.Translation((x, 0, 0.15 + 0.05 * ring)))
shape.to_mesh(mesh)
shape.free()
legs = bpy.data.objects.new("Legs", mesh)
scene.collection.objects.link(legs)
legs.parent = rig
legs.modifiers.new("Armature", "ARMATURE").object = rig
bpy.context.view_layer.update()

SKIRT = ["Bn_qunbai_fl_a01", "Bn_qunbai_fl_a02", "Bn_qunbai_bl_a01", "Bn_qunbai_bl_a02", "Bn_xiuzi_l_a01"]


def skirt_pose():
    bpy.context.view_layer.update()
    return {name: rig.pose.bones[name].matrix.copy() for name in SKIRT}


def gap(a, b):
    """Largest difference between two pose dicts: (mm, degrees)."""
    mm = max((a[n].translation - b[n].translation).length for n in a) * 1000
    deg = max(math.degrees(a[n].to_quaternion().rotation_difference(b[n].to_quaternion()).angle) for n in a)
    return mm, deg


def raise_thigh(degrees):
    thigh = rig.pose.bones["ORG-thigh.L"]
    thigh.rotation_quaternion = Quaternion()
    bpy.context.view_layer.update()
    head = thigh.head.copy()
    thigh.matrix = (Matrix.Translation(head) @ Matrix.Rotation(math.radians(-degrees), 4, "X")
                    @ Matrix.Translation(-head) @ thigh.matrix)
    bpy.context.view_layer.update()


def move_hips(on):
    hips_bone = rig.pose.bones["DEF-spine"]
    hips_bone.location = (0.0, 0.03, -0.05) if on else (0.0, 0.0, 0.0)
    hips_bone.rotation_quaternion = Quaternion((0, 0, 1), math.radians(20)) if on else Quaternion()
    rig.location = (1.0, 0.5, 0.0) if on else (0.0, 0.0, 0.0)
    rig.rotation_euler = (0.0, 0.0, math.radians(30)) if on else (0.0, 0.0, 0.0)


# ---------------------------------------------------------------- the shares
found = skirt_follow.shares(scene, rig)
front, back = found.get("Bn_qunbai_fl_a01", {}), found.get("Bn_qunbai_bl_a01", {})
check("R7-1 the skirt in front of the left thigh follows it most (share 0.6 or more)",
      front.get("ORG-thigh.L", 0) >= 0.6, found)
check("R7-2 ... the one behind it a little (0.2 or less), the far sleeve not at all",
      0.0 < back.get("ORG-thigh.L", 0) <= 0.2 and "Bn_xiuzi_l_a01" not in found, found)

# ---------------------------------------------------------------- references with the old parenting
user = rig.pose.bones["Bn_qunbai_fl_a01"]
user.rotation_quaternion = Quaternion((1, 0, 0), math.radians(20))     # a user's key on the skirt's first bone
user.keyframe_insert("rotation_quaternion", frame=1)
rest = skirt_pose()
move_hips(True)
moved = skirt_pose()
move_hips(False)
raise_thigh(80)
raised = skirt_pose()
raise_thigh(0)

# A second, untouched copy of the character for the failure checks at the end (merged review #4)
spare = rig.copy()
spare.data = rig.data.copy()
spare.name = spare.data.name = "Spare"
spare.animation_data_clear()   # a synthetic rig without drivers: only its copy of the user's key goes
scene.collection.objects.link(spare)
spare_legs = legs.copy()
spare_legs.parent = spare
spare_legs.modifiers["Armature"].object = spare
scene.collection.objects.link(spare_legs)
bpy.context.view_layer.update()

count = skirt_follow.apply(scene, rig, True)
check("R7-3 Skirt Follows Legs builds the helpers for the chains next to a thigh", count == len(found)
      and set(skirt_follow.helpers(rig)) == set(found) and skirt_follow.is_on(rig), (count, sorted(skirt_follow.helpers(rig))))
mm, deg = gap(skirt_pose(), rest)
check("R7-4 at rest (with the user's key) nothing moved (0.01 mm, 0.01 deg)", mm < 0.01 and deg < 0.01, (mm, deg))
move_hips(True)
mm, deg = gap(skirt_pose(), moved)
check("R7-5 the hips and the rig object moving: the skirt as before (0.01 mm, 0.01 deg)", mm < 0.01 and deg < 0.01,
      (mm, deg))
move_hips(False)
raise_thigh(80)
now = skirt_pose()
turn_front = math.degrees(now["Bn_qunbai_fl_a01"].to_quaternion().rotation_difference(
    raised["Bn_qunbai_fl_a01"].to_quaternion()).angle)
turn_back = math.degrees(now["Bn_qunbai_bl_a01"].to_quaternion().rotation_difference(
    raised["Bn_qunbai_bl_a01"].to_quaternion()).angle)
check("R7-6 the thigh raised 80 degrees: the front skirt turns with it (share x 80 within 3 degrees)",
      abs(turn_front - front["ORG-thigh.L"] * 80) < 3.0, (round(turn_front, 1), front))
check("R7-7 ... the skirt behind it turns a little (20 % or less), the sleeve not at all",
      turn_back <= 0.2 * 80 + 1.0 and gap({"Bn_xiuzi_l_a01": now["Bn_xiuzi_l_a01"]},
                                         {"Bn_xiuzi_l_a01": raised["Bn_xiuzi_l_a01"]})[1] < 0.01, round(turn_back, 1))
skirt_follow.apply(scene, rig, False)
mm, deg = gap(skirt_pose(), raised)
check("R7-8 turned off: the skirt hangs from the hips exactly as before (0.01 mm, 0.01 deg)",
      mm < 0.01 and deg < 0.01 and not skirt_follow.is_on(rig) and rig[skirt_follow.PROP] is False, (mm, deg))
scene.ky_character = rig
ok = bpy.ops.kyoushvi.skirt_follow() == {"FINISHED"}
check("R7-9 the Skirt Follows Legs button turns it on again (the helpers are kept)", ok and skirt_follow.is_on(rig)
      and rig[skirt_follow.PROP] is True)
mm, deg = gap(skirt_pose(), now)
check("R7-10 ... with the same follow as before (0.01 mm, 0.01 deg)", mm < 0.01 and deg < 0.01, (mm, deg))
ok = bpy.ops.kyoushvi.skirt_follow() == {"FINISHED"}
mm, deg = gap(skirt_pose(), raised)
check("R7-11 the button again: off, the old skirt back", ok and not skirt_follow.is_on(rig) and mm < 0.01 and deg < 0.01,
      (mm, deg))
bpy.ops.ed.undo_push(message="test")


class Recorder:
    def __init__(self):
        self.calls = []

    def operator(self, idname, **kwargs):
        self.calls.append((idname, kwargs))


panel = Recorder()
skirt_follow.draw(panel, rig)
check("R7-12 Hair & cloth shows the Skirt Follows Legs toggle (not pressed while off)",
      panel.calls == [("kyoushvi.skirt_follow", {"icon": "MOD_CLOTH", "depress": False})], panel.calls)

# ---------------------------------------------------------------- a failure while setting up (merged review #4)
def hanging(armature):
    """{bone: (parent, connected)} of the skirt and sleeve bones."""
    return {name: (armature.data.bones[name].parent.name if armature.data.bones[name].parent else "",
                   armature.data.bones[name].use_connect) for name in SKIRT}


def helper_bones(armature):
    return sorted(bone.name for bone in armature.data.bones if bone.name.startswith(skirt_follow.PREFIX))


def spare_pose():
    bpy.context.view_layer.update()
    return {name: spare.pose.bones[name].matrix.copy() for name in SKIRT}


before, rest_spare = hanging(spare), spare_pose()
scene.ky_character = spare
real_set_shares = skirt_follow._set_shares


def broken_set_shares(*_args, **_kwargs):
    raise RuntimeError("test: the Armature constraint could not be made")


activity.clear()
skirt_follow._set_shares = broken_set_shares
try:
    result = bpy.ops.kyoushvi.skirt_follow()
except RuntimeError as error:   # a background run turns the operator's ERROR report into this
    result = str(error)
finally:
    skirt_follow._set_shares = real_set_shares
check("R7-13 an error part way (after the helpers are made): the button stops and Skirt Follows Legs stays off",
      "stopped with an error" in str(result) and "Nothing was changed" in str(result)
      and not skirt_follow.is_on(spare) and not spare.get(skirt_follow.PROP, False),
      (result, spare.get(skirt_follow.PROP)))
check("R7-14 ... no helper bone is left and every skirt chain hangs from its old parent as before",
      not helper_bones(spare) and hanging(spare) == before, (helper_bones(spare), hanging(spare)))
check("R7-15 ... Activity says it stopped with the error (one red line)",
      any(entry["level"] == activity.ERROR and "Skirt Follows Legs" in entry["text"] and "RuntimeError" in entry["text"]
          for entry in activity.entries()), [entry["text"][:120] for entry in activity.entries()])
ok = bpy.ops.kyoushvi.skirt_follow() == {"FINISHED"}
records = {name: json.loads(bone[skirt_follow.SHARES])["parent"]
           for name, bone in skirt_follow.helpers(spare).items()}
check("R7-16 the next click sets it up, and each helper remembers the chain's old parent (the hips)",
      ok and skirt_follow.is_on(spare) and records and all(parent == "DEF-spine" for parent in records.values()),
      records)
# A helper left without its record (a run that stopped after building it, before this fix): the old parent is
# kept on the helper bone itself, so turning it on again does not cut the chain off the hips.
skirt_follow.apply(scene, spare, False)
for bone in skirt_follow.helpers(spare).values():
    del bone[skirt_follow.SHARES]
skirt_follow.apply(scene, spare, True)
records = {name: json.loads(bone[skirt_follow.SHARES])["parent"]
           for name, bone in skirt_follow.helpers(spare).items()}
check("R7-17 a helper without its record gets the chain's old parent back from the helper bone (not none)",
      records and all(parent == "DEF-spine" for parent in records.values()), records)
skirt_follow.apply(scene, spare, False)
mm, deg = gap(spare_pose(), rest_spare)
check("R7-18 ... and off again, the skirt hangs from the hips exactly as before (0.01 mm, 0.01 deg)",
      not skirt_follow.is_on(spare) and mm < 0.01 and deg < 0.01, (mm, deg))

failed = [name for name, ok in RESULTS if not ok]
print("R7 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: %s" % failed[0])
