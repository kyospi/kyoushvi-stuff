# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.5 v2: powered ragdoll. The body keeps its animation with spring muscles, is shoved by an
animated hit object, and comes back. Minimal Rigify-like rig, no game assets.

Spec: docs/kyoushvi/specs/F2.5.md (section "v2").

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f2_5_powered_ragdoll_blender.py
"""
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
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import ragdoll  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
scene.render.fps = 24
LIMBS = ("upper_arm", "forearm", "hand", "thigh", "shin", "foot")
START, LENGTH = 10, 60
END = START + LENGTH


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
    # One key so the rig has an action, as a real animated character would.
    rig.pose.bones["torso"].keyframe_insert("location", frame=1)
    return rig


def make_hammer(height=1.25, sweep=(18, 26)):
    """A 30 cm block that sweeps through the character along -X, at chest height."""
    mesh = bpy.data.meshes.new("Hammer")
    corners = [(x * 0.15, y * 0.15, z * 0.15) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    hammer = bpy.data.objects.new("Hammer", mesh)
    scene.collection.objects.link(hammer)
    for frame, x in ((1, 1.6), (sweep[0], 1.6), (sweep[1], -1.6), (90, -1.6)):
        hammer.location = (x, 0.0, height)
        hammer.keyframe_insert("location", frame=frame)
    for curve in action_fcurves(hammer):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
    return hammer


def chest_track(rig):
    track = {}
    for frame in range(START, END + 1):
        scene.frame_set(frame)
        track[frame] = rig.matrix_world @ rig.pose.bones["chest"].head
    return track


def run(muscle=0.5, root=1.0, hit=True, height=1.25):
    rig = build_rig()
    hammer = make_hammer(height) if hit else None
    rest = rig.matrix_world @ rig.pose.bones["chest"].head
    hips_rest = (rig.matrix_world @ rig.pose.bones["torso"].head).z
    started = time.perf_counter()
    facts = ragdoll.make_ragdoll(bpy.context, rig, START, LENGTH, mode="POWERED", muscle=muscle,
                                 root_support=root, hit_objects=[hammer] if hammer else [])
    elapsed = time.perf_counter() - started
    track = chest_track(rig)
    offsets = {frame: (point - rest).length for frame, point in track.items()}
    scene.frame_set(END)
    hips_end = (rig.matrix_world @ rig.pose.bones["torso"].head).z
    return rig, hammer, facts, offsets, elapsed, hips_rest, hips_end


# ---- P1: standing, no hit ----
rig, _hammer, facts, still, elapsed, _a, _b = run(hit=False)
check("P1 with nothing hitting it, the body keeps its pose (chest within 5 cm)", max(still.values()) < 0.05,
      "max %.1f cm, %.1f s" % (max(still.values()) * 100, elapsed))

# ---- P2 / P3 / P6 / P7: a hit and the recovery ----
rig, hammer, facts, hit, elapsed, _a, _b = run()
peak_frame = max(hit, key=hit.get)
check("P2 the hit object shoves the chest away (> 10 cm)", hit[peak_frame] > 0.10,
      "peak %.1f cm at frame %d" % (hit[peak_frame] * 100, peak_frame))
check("P3 the body comes back to its animation before the end (< 5 cm)", hit[END] < 0.05,
      "end %.1f cm" % (hit[END] * 100))
scene.frame_set(END)
last = {b.name: (b.tail - b.head) for b in rig.pose.bones if b.name.startswith("ORG-")}
scene.frame_set(END + 1)
handover = max((b.tail - b.head - last[b.name]).length for b in rig.pose.bones if b.name.startswith("ORG-"))
check("P7 handing the limbs back to IK after the ragdoll makes no jump (< 1 cm)", handover < 0.01,
      "%.2f cm" % (handover * 100))
steps = [(hit[f + 1] - hit[f]) for f in range(START, END)]
check("the body is never thrown faster than the hammer moves (40 cm per frame)", max(abs(s) for s in steps) < 0.42,
      "%.1f cm per frame" % (max(abs(s) for s in steps) * 100))
check("a hit the hips can take does not knock the character out", facts["knockout"] is None, facts["knockout"])
check("P6 the hit object itself is untouched", hammer.rigid_body is None
      and len(action_fcurves(hammer)) == 3 and all(len(c.keyframe_points) == 4 for c in action_fcurves(hammer)))
scene.frame_set(22)
check("P6 the hit object still moves exactly as keyed", abs(hammer.matrix_world.translation.x - 0.0) < 1e-6,
      hammer.matrix_world.translation.x)
leftovers = [o.name for o in bpy.data.objects if o.name.startswith("KY Ragdoll")] + \
    [s.name for s in bpy.data.scenes if s != scene] + [m.name for m in bpy.data.meshes if m.name.startswith("KY Ragdoll")]
check("P6 nothing is left behind", not leftovers and scene.rigidbody_world is None, leftovers)
switch = [c for c in action_fcurves(rig) if c.data_path == 'pose.bones["thigh_parent.L"]["IK_FK"]'][0]
check("P7 the limbs are FK during the ragdoll and switch back afterwards",
      switch.evaluate(START) == 1.0 and switch.evaluate(END) == 1.0 and switch.evaluate(END + 1) == 0.0
      and switch.evaluate(START - 1) == 0.0, [(p.co.x, p.co.y) for p in switch.keyframe_points])
check("the result is quick to make", elapsed < 20.0, "%.1f s" % elapsed)

# ---- P4: muscle ----
def after_hit(offsets):
    """Mean distance from the animation once the hammer has gone by."""
    return sum(offsets[f] for f in range(28, END + 1)) / (END - 27)


def tilt_after_hit(rig):
    """Mean angle (degrees) the chest leans away from its animated direction, frames 24-40."""
    import math
    rest = (rig.pose.bones["chest"].bone.tail_local - rig.pose.bones["chest"].bone.head_local).normalized()
    angles = []
    for frame in range(24, 41):
        scene.frame_set(frame)
        bone = rig.pose.bones["chest"]
        angles.append(math.degrees(rest.angle((bone.tail - bone.head).normalized())))
    return sum(angles) / len(angles)


strong_rig, _h, _f, strong, _e, _a, _b = run(muscle=1.5)
strong_tilt = tilt_after_hit(strong_rig)
weak_rig, _h, _f, weak, _e, _a, _b = run(muscle=0.2)
weak_tilt = tilt_after_hit(weak_rig)
check("P4 stronger muscles keep the body straighter after the hit", strong_tilt < weak_tilt * 0.8,
      "strong %.1f deg, weak %.1f deg" % (strong_tilt, weak_tilt))

# ---- P5: knocked down ----
_rig, _h, facts, _o, _e, hips_rest, hips_end = run(muscle=0.5, root=0.0)
check("P5 without root support the hit knocks the character down",
      facts["knockout"] is not None and hips_end < 0.6 * hips_rest,
      "knockout at %s, hips %.2f -> %.2f m" % (facts["knockout"], hips_rest, hips_end))
switch = [c for c in action_fcurves(_rig) if c.data_path == 'pose.bones["thigh_parent.L"]["IK_FK"]'][0]
check("P5 after a knockout the limbs stay FK, so the character stays down", switch.evaluate(END + 1) == 1.0,
      switch.evaluate(END + 1))

# ---- operator and settings ----
rig = build_rig()
hammer = make_hammer()
scene.frame_set(START)
bpy.context.view_layer.objects.active = hammer
for obj in scene.objects:
    obj.select_set(obj == hammer)
added = bpy.ops.kyoushvi.add_hit_objects()
collection = bpy.data.collections.get(ragdoll.HIT_COLLECTION)
check("Add Selected puts the chosen objects in the hit collection",
      added == {"FINISHED"} and collection is not None and hammer.name in collection.objects)
bpy.context.view_layer.objects.active = rig
scene.ky_ragdoll_mode, scene.ky_ragdoll_length = "POWERED", 40
made = bpy.ops.kyoushvi.make_ragdoll()
track = chest_track(rig) if made == {"FINISHED"} else {}
moved = max(((p - (rig.matrix_world @ rig.pose.bones["chest"].bone.head_local)).length for p in track.values()),
            default=0.0)
check("the Make Ragdoll button in Powered mode uses the hit collection", made == {"FINISHED"} and moved > 0.1,
      "%.1f cm" % (moved * 100))
check("the new operator explains itself", len(ragdoll.KYOUSHVI_OT_AddHitObjects.bl_description) > 40)

failed = [name for name, ok in RESULTS if not ok]
print("F2.5-powered %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)),
      flush=True)
sys.exit(1 if failed else 0)
