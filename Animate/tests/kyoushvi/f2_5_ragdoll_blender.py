# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.5: passive ragdoll baked to keyframes, on a minimal Rigify-like rig (no game assets).

Spec: docs/kyoushvi/specs/F2.5.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f2_5_ragdoll_blender.py
"""
import math
import sys
import time
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import keyops, ragdoll  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
LIMBS = ("upper_arm", "forearm", "hand", "thigh", "shin", "foot")
START, LENGTH = 10, 48


def build_rig():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
              ("chest", (0, 0, 1.1), (0, 0.15, 1.1), "torso"), ("neck", (0, 0, 1.35), (0, 0, 1.42), "chest"),
              ("head", (0, 0, 1.42), (0, 0, 1.55), "neck"), ("hips", (0, 0, 0.95), (0, 0.1, 0.95), "torso")]
    for side, sign in ((".L", 1.0), (".R", -1.0)):
        layout += [
            ("upper_arm_fk" + side, (0.1 * sign, 0, 1.32), (0.2 * sign, 0, 1.1), "chest"),
            ("forearm_fk" + side, (0.2 * sign, 0, 1.1), (0.26 * sign, -0.04, 0.88), "upper_arm_fk" + side),
            ("hand_fk" + side, (0.26 * sign, -0.04, 0.88), (0.28 * sign, -0.05, 0.8), "forearm_fk" + side),
            ("thigh_fk" + side, (0.08 * sign, 0, 0.9), (0.08 * sign, 0.01, 0.5), "torso"),
            ("shin_fk" + side, (0.08 * sign, 0.01, 0.5), (0.08 * sign, 0.05, 0.1), "thigh_fk" + side),
            ("foot_fk" + side, (0.08 * sign, 0.05, 0.1), (0.08 * sign, -0.08, 0.02), "shin_fk" + side),
            ("upper_arm_parent" + side, (0.4 * sign, 0, 1.3), (0.4 * sign, 0, 1.4), "root"),
            ("thigh_parent" + side, (0.4 * sign, 0, 0.9), (0.4 * sign, 0, 1.0), "root"),
        ]
    for name, head, tail, parent in layout:
        bone = edit.new(name)
        bone.head, bone.tail = head, tail
        bone.parent = edit[parent] if parent else None
    for side in (".L", ".R"):
        for base in LIMBS:
            control = edit[base + "_fk" + side]
            bone = edit.new("ORG-" + base + side)
            bone.head, bone.tail, bone.roll = control.head, control.tail, control.roll
            bone.parent = control
    bpy.ops.object.mode_set(mode="POSE")
    for side in (".L", ".R"):
        for base in ("upper_arm_parent", "thigh_parent"):
            rig.pose.bones[base + side]["IK_FK"] = 0.0
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
    return rig


def walk_forward(rig):
    """The whole body slides toward -Y (the way characters face) before the ragdoll starts."""
    torso = rig.pose.bones["torso"]
    for frame, offset in ((1, 0.0), (START, -0.6)):
        torso.location = (0.0, offset, 0.0)
        torso.keyframe_insert("location", frame=frame)
    for curve in action_fcurves(rig):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"


def points(rig):
    bones = rig.pose.bones
    names = ["torso", "chest", "head"] + ["ORG-%s%s" % (base, side) for base in LIMBS for side in (".L", ".R")]
    return {name: rig.matrix_world @ bones[name].head for name in names}


def bend(rig, lower_base, upper_base, side):
    bones = rig.pose.bones
    upper, lower = bones["ORG-" + upper_base + side], bones["ORG-" + lower_base + side]
    rest = (upper.bone.tail_local - upper.bone.head_local).cross(lower.bone.tail_local - lower.bone.head_local)
    axis = lower.matrix.to_3x3() @ (lower.bone.matrix_local.to_3x3().inverted() @ rest.normalized())
    first, second = (upper.tail - upper.head).normalized(), (lower.tail - lower.head).normalized()
    return math.degrees(math.atan2(first.cross(second).dot(axis.normalized()), first.dot(second)))


def play(rig, first, last):
    """Positions and joint bends for every frame in a range."""
    track = []
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        track.append((points(rig), [bend(rig, low, up, side) for low, up in (("shin", "thigh"), ("forearm", "upper_arm"))
                                    for side in (".L", ".R")]))
    return track


def leftovers():
    return ([obj.name for obj in bpy.data.objects if obj.name.startswith("KY Ragdoll")]
            + [coll.name for coll in bpy.data.collections if coll.name.startswith("Animate Ragdoll")]
            + [item.name for item in bpy.data.scenes if item != scene]
            + [mesh.name for mesh in bpy.data.meshes if mesh.name.startswith("KY Ragdoll")])


BEFORE = {}   # the last fall's rig before Make Ragdoll: its keys (fingerprint) and its pose at the end frame


def fall(stiffness=0.3, push=0.0, moving=True):
    rig = build_rig()
    if moving:
        walk_forward(rig)
    BEFORE["keys"] = keyops.fingerprint(rig)
    scene.frame_set(START + LENGTH)
    BEFORE["end"] = points(rig)
    scene.frame_set(START)
    before_start = points(rig)
    scene.frame_set(START - 4)
    before_early = points(rig)
    started = time.perf_counter()
    facts = ragdoll.make_ragdoll(bpy.context, rig, START, LENGTH, stiffness, push)
    elapsed = time.perf_counter() - started
    return rig, facts, elapsed, before_start, before_early


def furthest(first, second):
    return max((first[name] - second[name]).length for name in first)


# ---- K1 / K2 / K6 ----
rig, facts, elapsed, before_start, before_early = fall()
END = START + LENGTH
paths = {curve.data_path for curve in action_fcurves(rig)}
wanted = ['pose.bones["torso"].location', 'pose.bones["torso"].rotation_quaternion',
          'pose.bones["chest"].rotation_quaternion', 'pose.bones["head"].rotation_quaternion',
          'pose.bones["shin_fk.L"].rotation_quaternion', 'pose.bones["forearm_fk.R"].rotation_quaternion']
check("K1 the fall is keyed on the torso, chest, head and FK controls", all(path in paths for path in wanted),
      [path for path in wanted if path not in paths])
torso_keys = sorted({point.co.x for curve in action_fcurves(rig)
                     if curve.data_path == 'pose.bones["torso"].rotation_quaternion' for point in curve.keyframe_points})
torso_frames = [round(frame) for frame in torso_keys]
# D-5 (Q-06): Every-frame keys is off by default, so the fall keeps only the keys it needs (q_06_wiring_blender.py
# measures how far they stray); it still runs on whole frames from the frame before the start to the end.
check("K1 the fall is keyed on whole frames from the frame before the start to the end of the fall",
      torso_frames[0] == START - 1 and torso_frames[-1] == END and torso_keys == [float(f) for f in torso_frames]
      and facts["end"] == END, (torso_frames[:3], torso_frames[-1], len(torso_frames)))
track = play(rig, START, END)
check("K2 no jump on the start frame", furthest(track[0][0], before_start) < 0.005, furthest(track[0][0], before_start))
scene.frame_set(START - 4)
check("K6 the motion before the start is untouched", furthest(points(rig), before_early) < 1e-5,
      furthest(points(rig), before_early))

# ---- K3 / K4 / K5 ----
start_height, end_height = track[0][0]["torso"].z, track[-1][0]["torso"].z
lowest = min((point.z, name, index) for index, (positions, _bends) in enumerate(track)
             for name, point in positions.items())
check("K3 the character falls: the hips end far lower", end_height < 0.6 * start_height, (start_height, end_height))
check("K3 nothing sinks through the floor", lowest[0] > -0.05, (lowest, facts["stretch"]))
speed = max(furthest(track[index][0], track[index + 1][0]) for index in range(len(track) - 1)) * scene.render.fps
check("K4 the simulation stays stable (no part flies off)", speed < 12.0, "%.2f m/s" % speed)
bends = [value for _positions, values in track for value in values]
check("K5 knees and elbows never fold the wrong way", min(bends) > -15.0 and max(bends) < 165.0, (min(bends), max(bends)))
check("K5 the joints do bend during the fall", max(bends) - min(bends) > 20.0, (min(bends), max(bends)))

# ---- K7 ----
check("K7 no physics objects, collections or rigid body world are left", not leftovers() and scene.rigidbody_world is None,
      (leftovers(), scene.rigidbody_world))
check("K7 no ragdoll constraint stays on the rig",
      not any(con.name.startswith(ragdoll.CONSTRAINT_NAME) for bone in rig.pose.bones for con in bone.constraints))
check("K11 the fall is made quickly on a bare rig", elapsed < 10.0, "%.2f s" % elapsed)

# ---- K9: momentum ----
travel = track[0][0]["torso"].y - track[12][0]["torso"].y
check("K9 a body moving forward keeps moving forward once limp", travel > 0.2, travel)

# ---- K10: FK switch, clear ----
switch = [curve for curve in action_fcurves(rig) if curve.data_path == 'pose.bones["thigh_parent.L"]["IK_FK"]']
check("K10 the limbs switch to FK exactly on the start frame",
      len(switch) == 1 and switch[0].evaluate(START - 1) == 0.0 and switch[0].evaluate(START) == 1.0
      and switch[0].evaluate(START - 0.5) == 0.0,
      [(point.co.x, point.co.y) for point in switch[0].keyframe_points] if switch else None)
removed = ragdoll.clear_ragdoll(rig)
scene.frame_set(END)
# S1-60: Clear gives the animation back (the walk's key on the start frame was moved aside, not deleted)
check("K10 Clear removes the fall and brings back every key and the pose from before Make",
      removed > 0 and keyops.fingerprint(rig) == BEFORE["keys"] and furthest(points(rig), BEFORE["end"]) < 1e-5
      and rig.pose.bones["thigh_parent.L"]["IK_FK"] == 0.0 and ragdoll.clear_ragdoll(rig) == 0,
      (removed, furthest(points(rig), BEFORE["end"]), rig.pose.bones["thigh_parent.L"]["IK_FK"]))

# ---- K8: stiffness ----
def most_bent(stiffness):
    rig, _facts, _elapsed, _a, _b = fall(stiffness=stiffness, moving=False)
    values = [value for _positions, bends in play(rig, START, START + LENGTH) for value in bends]
    return max(values) - min(values)


limp, stiff = most_bent(0.0), most_bent(1.0)
check("K8 a stiff ragdoll bends its knees and elbows less than a limp one", stiff < limp * 0.8, (limp, stiff))

# ---- K9: push ----
rig, _facts, _elapsed, _a, _b = fall(push=2.5, moving=False)
ahead = play(rig, START + LENGTH, START + LENGTH)[0][0]
rig, _facts, _elapsed, _a, _b = fall(push=-2.5, moving=False)
behind = play(rig, START + LENGTH, START + LENGTH)[0][0]
check("K9 Push tips the body forward when positive and backward when negative",
      ahead["head"].y < -0.25 and behind["head"].y > 0.25, (ahead["head"].y, behind["head"].y))

# ---- K7: an existing rigid body world is kept ----
rig = build_rig()
bpy.ops.rigidbody.world_add()
world = scene.rigidbody_world
world.collection = bpy.data.collections.new("UserBodies")
crate = bpy.data.objects.new("UserCrate", bpy.data.meshes.new("UserCrate"))
crate.data.from_pydata([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [], [(0, 1, 3, 2), (4, 6, 7, 5)])
crate.location = (5.0, 5.0, 3.0)
scene.collection.objects.link(crate)
world.collection.objects.link(crate)
world.substeps_per_frame, world.point_cache.frame_start, world.point_cache.frame_end = 7, 3, 77
ragdoll.make_ragdoll(bpy.context, rig, START, 20)
world = scene.rigidbody_world
check("K7 a rigid body world the user already had is kept as it was",
      world is not None and world.substeps_per_frame == 7 and world.point_cache.frame_start == 3
      and world.point_cache.frame_end == 77 and crate.rigid_body is not None
      and [obj.name for obj in world.collection.objects] == ["UserCrate"] and not leftovers(),
      (world and world.substeps_per_frame, leftovers()))

# ---- operators ----
scene.frame_set(START)
scene.ky_ragdoll_length = 20
check("the Make Ragdoll and Clear buttons work",
      bpy.ops.kyoushvi.make_ragdoll() == {"FINISHED"} and rig["ky_ragdoll_end"] == START + 20
      and bpy.ops.kyoushvi.clear_ragdoll() == {"FINISHED"})
check("the operators can be undone", all("UNDO" in cls.bl_options for cls in (
    ragdoll.KYOUSHVI_OT_MakeRagdoll, ragdoll.KYOUSHVI_OT_ClearRagdoll)))
rig.pose.bones["chest"].name = "ribcage"
try:
    result = bpy.ops.kyoushvi.make_ragdoll()
except RuntimeError:
    result = {"CANCELLED"}
check("K10 a rig without the body controls is refused and nothing is left behind",
      result == {"CANCELLED"} and not leftovers())
del rig["gacha_game"]
try:
    result = bpy.ops.kyoushvi.make_ragdoll()
except RuntimeError:
    result = {"CANCELLED"}
check("K10 with no character Make Ragdoll does nothing", result == {"CANCELLED"})

failed = [name for name, ok in RESULTS if not ok]
print("F2.5 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
