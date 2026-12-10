# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Copy Motion: the eyes' gaze comes along (Kyoushvi, 20 Nov 2026: "motion mata tidak tercopy sama sekali").

Endfield turns the eyeballs towards a target bone; NTE moves a face rig control (CTRL-Eye-Aim) whose X axis points
along the rig's -X and drives look_* shape keys. A synthetic pair like that, then (when the harness results exist)
Yvonne (Endfield, eyeballs) onto Nanally (NTE, CTRL-Eye-Aim + look keys).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r5_eyes_blender.py
"""
import math
import os
import sys
from pathlib import Path

import addon_utils
import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import copy_motion, eye_gaze, face_sliders  # noqa: E402
from setup_wizard.kyoushvi import library_store as store  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)


def armature(name, bones):
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "ARKNIGHTS_ENDFIELD"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for bone_name, head, tail, parent in bones:
        bone = rig.data.edit_bones.new(bone_name)
        bone.head, bone.tail = head, tail
        bone.parent = rig.data.edit_bones[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
    return rig


# ---------------------------------------------------------------- source: eyeballs (Endfield style)
source = armature("Seer", [("ORG-spine.006", (0, 0, 1.40), (0, 0, 1.60), None),
                           ("ORG-eye.L", (0.03, -0.07, 1.51), (0.03, -0.09, 1.51), "ORG-spine.006"),
                           ("ORG-eye.R", (-0.03, -0.07, 1.51), (-0.03, -0.09, 1.51), "ORG-spine.006")])
# frame 1 straight, 10: looking towards the rig's +X (the character's left) 25 degrees, 20: up 12.5 degrees
for frame, turn in ((1, Quaternion()), (10, Quaternion((0, 0, 1), math.radians(25.0))),
                    (20, Quaternion((1, 0, 0), math.radians(-12.5)))):   # the eye looks along -Y: -X turn = up
    for side in ("L", "R"):
        eye = source.pose.bones["ORG-eye." + side]
        # a turn about the rig's Z (sideways) / X (up) seen from the eye's own rest frame
        rest = eye.bone.matrix_local.to_quaternion()
        eye.rotation_quaternion = rest.inverted() @ turn @ rest
        eye.keyframe_insert("rotation_quaternion", frame=frame)
scene.frame_start, scene.frame_end = 1, 20
scene.frame_set(10)
seen = eye_gaze.eyeball_gaze(eye_gaze.eyeballs(source))
check("reading eyeballs: 25 degrees towards +X is a full look sideways", abs(seen[0] - 1.0) < 0.02 and abs(seen[1]) < 0.02,
      tuple(round(v, 3) for v in seen))
scene.frame_set(20)
seen = eye_gaze.eyeball_gaze(eye_gaze.eyeballs(source))
check("reading eyeballs: a turn up reads as up (half a look)", abs(seen[1] - 0.5) < 0.03 and abs(seen[0]) < 0.02,
      tuple(round(v, 3) for v in seen))

# ---------------------------------------------------------------- target: NTE style face rig control + look keys
target = armature("Looker", [("head", (0, 0, 1.40), (0, 0, 1.60), None),
                             ("CTRL-Eye-Aim", (0, -0.093, 1.555), (0, -0.093, 1.565), "head")])
target["gacha_game"] = "NEVERNESS_TO_EVERNESS"
bpy.context.view_layer.objects.active = target
bpy.ops.object.mode_set(mode="EDIT")
aim = target.data.edit_bones["CTRL-Eye-Aim"]
aim.align_roll(Vector((0.0, 1.0, 0.0)))   # Y up, Z to the back: its local X points along the rig's -X (as on NTE)
bpy.ops.object.mode_set(mode="OBJECT")
local_x = target.data.bones["CTRL-Eye-Aim"].matrix_local.to_3x3().col[0]
limit = target.pose.bones["CTRL-Eye-Aim"].constraints.new("LIMIT_LOCATION")
limit.owner_space = "LOCAL"
for axis in "xz":
    setattr(limit, "use_min_" + axis, True); setattr(limit, "use_max_" + axis, True)
    setattr(limit, "min_" + axis, -0.0101); setattr(limit, "max_" + axis, 0.0101)
mesh = bpy.data.meshes.new("LookerFace")
shape = bmesh.new()
for x in (0.03, -0.03):   # two irises
    bmesh.ops.create_circle(shape, cap_ends=True, radius=0.006, segments=8,
                            matrix=Matrix.Translation((x, -0.08, 1.51)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
shape.to_mesh(mesh)
shape.free()
face = bpy.data.objects.new("LookerFace", mesh)
scene.collection.objects.link(face)
face.parent = target
face.modifiers.new("Armature", "ARMATURE").object = target
face.vertex_groups.new(name="head").add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
face.shape_key_add(name="Basis")
moves = {"look_R": Vector((-0.004, 0, 0)), "look_L": Vector((0.004, 0, 0)), "look_U": Vector((0, 0, 0.003)),
         "look_D": Vector((0, 0, -0.003)), "look_RU": Vector((-0.003, 0, 0.002)),
         "look_LU": Vector((0.0037, 0, 0.0016))}   # 23 degrees off the side, like Elyms' diagonal keys
for name, move in moves.items():
    block = face.shape_key_add(name=name, from_mix=False)
    block.value = 0.0
    for vertex in block.data:
        vertex.co += move
expressions = {"look_R": "max(0.0, v0 / 0.0101)", "look_L": "max(0.0, -v0 / 0.0101)",
               "look_U": "max(0.0, v1 / 0.0101)", "look_D": "max(0.0, -v1 / 0.0101)",
               "look_RU": "max(0.0, min(v0 / 0.0101, v1 / 0.0101))",
               "look_LU": "max(0.0, min(-v0 / 0.0101, v1 / 0.0101))"}
for name, expression in expressions.items():
    driver = face.data.shape_keys.key_blocks[name].driver_add("value").driver
    driver.type = "SCRIPTED"
    for var_name, channel in (("v0", "LOC_X"), ("v1", "LOC_Z")):
        var = driver.variables.new()
        var.name, var.type = var_name, "TRANSFORMS"
        var.targets[0].id, var.targets[0].bone_target = target, "CTRL-Eye-Aim"
        var.targets[0].transform_type, var.targets[0].transform_space = channel, "LOCAL_SPACE"
    driver.expression = expression
face_sliders.set_up(scene, target)
bpy.context.view_layer.update()
check("the NTE-style control's X axis points along the rig's -X (as measured on Elyms)", local_x.x < -0.99,
      tuple(round(v, 2) for v in local_x))

writer = eye_gaze.writer(bpy.context, target)
check("the target's eyes are moved by its face rig control (probed, not guessed)",
      writer is not None and writer.mode == "control" and writer.control == "CTRL-Eye-Aim", writer and writer.mode)

# ---------------------------------------------------------------- copy
scene.ky_character = target
scene.ky_copy_source = source
scene.ky_copy_body = scene.ky_copy_move = scene.ky_copy_hair = False
scene.ky_copy_face = True
item = copy_motion.capture(bpy.context, source, 1, 20)
check("the source's gaze is kept in the motion (frame 10: full look to +X)",
      item.get("gaze") and abs(item["gaze"][9][0] - 1.0) < 0.03, item.get("gaze") and item["gaze"][9])
facts = copy_motion.apply(bpy.context, target, item, 1, "WHOLE", 0, False, True, False, False)


def looks(frame):
    scene.frame_set(frame)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    key = face.data.shape_keys.evaluated_get(depsgraph)
    return {name: round(key.key_blocks[name].value, 2) for name in moves}


at_10, at_20 = looks(10), looks(20)
check("frame 10: the target looks to the same side of the rig (+X: its look_L), fully",
      at_10["look_L"] > 0.95 and at_10["look_R"] < 0.01 and at_10["look_U"] < 0.05, at_10)
check("frame 20: the target looks up half way", 0.4 < at_20["look_U"] < 0.6 and at_20["look_L"] < 0.05, at_20)
check("Activity says the eyes came along", facts.get("eyes") == "CTRL-Eye-Aim" and any(
    "eyes" in text for _level, text in copy_motion.report_lines(facts, "Seer", "Looker")), facts.get("eyes"))
check("Flip mirrors the gaze", store.mirror_item(item)["gaze"][9][0] < -0.95)

pose = copy_motion.capture(bpy.context, source, 10, 10, kind="pose")
scene.frame_set(1)
eyes_put = copy_motion.apply_pose_gaze(bpy.context, target, pose, key=True)
check("a library pose carries the gaze too (Apply, Insert Keyframe on)",
      eyes_put == "CTRL-Eye-Aim" and looks(1)["look_L"] > 0.95, (eyes_put, looks(1)))

# NTE as the source: the gaze is read from the look keys; a diagonal key adds to the two axis keys (Elyms, frame 110
# of Kyoushvi's copy: look_L 0.558, look_U 0.103, look_LU 0.103 is a gaze of (0.558, 0.103))
directions = eye_gaze.look_directions(scene, target, list(moves))
check("only the keys along an axis count (a diagonal 23 degrees off the side does not)",
      set(eye_gaze.axis_keys(directions)) == {"look_R", "look_L", "look_U", "look_D"}, sorted(eye_gaze.axis_keys(directions)))
seen = eye_gaze.keys_gaze(directions, {"look_L": 0.558, "look_U": 0.103, "look_LU": 0.103})
check("reading look keys: Elyms' frame 110 reads as the gaze written", abs(seen[0] - 0.558) < 0.01 and abs(seen[1] - 0.103) < 0.01,
      tuple(round(v, 3) for v in seen))
back = copy_motion.capture(bpy.context, target, 1, 20)
check("an NTE-style character as the source: its gaze comes from the look keys",
      back.get("gaze") and abs(back["gaze"][9][0] - 1.0) < 0.05 and abs(back["gaze"][19][1] - 0.5) < 0.05,
      back.get("gaze") and (back["gaze"][9], back["gaze"][19]))
check("its look keys are marked, so they are not copied again as face keys",
      "look_L" in ((back.get("face") or {}).get("look") or []), (back.get("face") or {}).get("look"))

# ---------------------------------------------------------------- real characters (if present)
HARNESS = Path(r"E:\Keshii\Dev\test-runs")
YVONNE = HARNESS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"
NANALLY = HARNESS / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend"
if os.environ.get("R5_SKIP_HARNESS") or not (YVONNE.is_file() and NANALLY.is_file()):
    print("SKIP harness characters (no %s)" % HARNESS)
else:
    bpy.ops.wm.open_mainfile(filepath=str(YVONNE), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0   # same as Nanally's file: no resampling between them
    yvonne = pm.find_characters(scene)[0]
    master = yvonne.pose.bones.get("Eye-Track-Master")
    check("Yvonne has Endfield's eye target bone", master is not None)
    scene.frame_start, scene.frame_end = 1, 20
    rest_x = master.location.x
    for frame, dx in ((1, 0.0), (10, 0.024), (20, -0.024)):   # her target moves towards the rig's +X, then -X
        master.location.x = rest_x + dx * (1 if master.bone.matrix_local.col[0].x > 0 else -1)
        master.keyframe_insert("location", index=0, frame=frame)
    item = copy_motion.capture(bpy.context, yvonne, 1, 20)
    gaze = item.get("gaze") or []
    check("Yvonne's eyes are read: towards +X at frame 10, -X at frame 20",
          len(gaze) == 20 and gaze[9][0] > 0.5 and gaze[19][0] < -0.5, gaze[9:10] + gaze[19:20])
    bpy.ops.wm.open_mainfile(filepath=str(NANALLY), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    nanally = pm.find_characters(scene)[0]
    facts = copy_motion.apply(bpy.context, nanally, item, 1, "WHOLE", 0, False, True, False, False)
    meshes = [o for o in pm.character_meshes(scene, [nanally]) if o.data.shape_keys and "look_L" in o.data.shape_keys.key_blocks]
    sides = {}
    for frame in (10, 20):
        scene.frame_set(frame)
        key = meshes[0].data.shape_keys.evaluated_get(bpy.context.evaluated_depsgraph_get())
        sides[frame] = {n: round(key.key_blocks[n].value, 2) for n in ("look_L", "look_R")}
    direction = eye_gaze.look_directions(scene, nanally, ["look_L", "look_R"])
    towards = {frame: (direction["look_L"][0][0] * v["look_L"] + direction["look_R"][0][0] * v["look_R"]) for frame, v in sides.items()}
    check("Yvonne (Endfield) onto Nanally (NTE): Nanally's eyes go the same way (+X at 10, -X at 20)",
          facts.get("eyes") and towards[10] > 0.5 and towards[20] < -0.5, (facts.get("eyes"), sides))

failed = [name for name, ok in RESULTS if not ok]
print("R5 eyes: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
