# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-10 (Kyoushvi, 4 Dec 2026: "untuk physics, damped tracking dan hal serupa sudah mulai oke, aku ingin dibuat lebih
sempurna lagi hasilnya"): Animate Spring results, on a minimal rig (no game assets).

S1 no first-frame jerk. Make Walk keys the pose it started from on the frame before the walk (a lead-in key), so the
   body jumps into the walk's first pose within one frame (here the hips 1.9 m/s at 30 fps, under the solver's
   CARRY_SPEED of 5 m/s: no cut; Yvonne at 30 fps and Kay at 60 fps step faster than that from their rest pose, which
   counted as a cut already). The second before the bake was simulated over that jump and the hair and tail whipped in
   the first frames. When the animation holds one pose before the first baked frame, the solver now starts settled on
   the first frame's pose (damped_track._held's rule), as if the walk had no lead-in key: the bake with the lead-in
   equals the bake without it, at 30 and 60 fps, and the tip turns in the first 0.3 s no more than the walk's p99.
   An animation that moves before the first frame still has its second simulated (q_10 A2).
S5 no whip out of the soft limit. A head shaking a 25 cm lock into its soft limit: the lock's tip turns at p99 no more
   than SHAKE_SHARE times as fast as the head, at 30 and 60 fps.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/w_10_spring_blender.py
"""
import math
import sys
from pathlib import Path

import addon_utils
import bpy
import numpy as np
from mathutils import Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import jobs  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402
from setup_wizard.kyoushvi import sway_spring as motion  # noqa: E402

HAIR_BONES, HAIR_LENGTH = 5, 0.05
TAIL_BONES, TAIL_LENGTH = 8, 0.04
SECONDS = 3.0
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)


def make_rig(name):
    """Hips, a head, a 25 cm lock behind the head and a 32 cm tail straight back from the hips."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    hips = edit.new("DEF-spine")
    hips.head, hips.tail = (0, 0, 1.0), (0, 0, 1.2)
    head = edit.new("head")
    head.head, head.tail = (0, 0, 1.5), (0, 0, 1.7)
    head.parent = hips
    previous = head
    for index in range(HAIR_BONES):
        bone = edit.new("hair_%02d" % index)
        bone.head = (0.03, 0.09, 1.6 - HAIR_LENGTH * index)
        bone.tail = (0.03, 0.09, 1.6 - HAIR_LENGTH * (index + 1))
        bone.parent, bone.use_connect = previous, index > 0
        previous = bone
    previous = hips
    for index in range(TAIL_BONES):
        bone = edit.new("tail_jnt%d" % (index + 1))
        bone.head = (0, 0.12 + TAIL_LENGTH * index, 1.0)
        bone.tail = (0, 0.12 + TAIL_LENGTH * (index + 1), 1.0)
        bone.parent, bone.use_connect = previous, index > 0
        previous = bone
    bpy.ops.object.mode_set(mode="OBJECT")
    hair = rig.data.collections.new("Hair")
    clothes = rig.data.collections.new("Clothes")
    for index in range(HAIR_BONES):
        hair.assign(rig.data.bones["hair_%02d" % index])
    for index in range(TAIL_BONES):
        clothes.assign(rig.data.bones["tail_jnt%d" % (index + 1)])
    rig.pose.bones["DEF-spine"].rotation_mode = "QUATERNION"
    return rig


def walk_pose(fps, frame, offset=0):
    """The walk on `frame` (frame 1 its first): forward 1.2 m/s, the hips swaying 2 cm and turning 6 degrees at 0.9 Hz,
    bobbing twice a cycle; 6 cm ahead of where it stood (Make Walk's first pose is mid-stride). offset: frames the walk
    started before frame 1."""
    t = (frame - 1 + offset) / fps
    phase = 2.0 * math.pi * 0.9 * t
    # pose space of a bone pointing up: x is world x, y is world z, z is world -y (forward)
    location = (0.02 * math.sin(phase), 0.015 * math.cos(2.0 * phase), 0.06 + 1.2 * t)
    return location, Quaternion((0.0, 1.0, 0.0), math.radians(6.0) * math.sin(phase))


def key_walk(rig, fps, last, lead_in=False, offset=0):
    """Key the walk on frames 1..last (LINEAR, so every rig has the same path between frames). lead_in: Make Walk's
    key on frame 0 holding the pose it started from (standing 6 cm behind the walk's first pose)."""
    hips = rig.pose.bones["DEF-spine"]
    frames = ([0] if lead_in else []) + list(range(1 - offset, last + 1))
    for frame in frames:
        if lead_in and frame == 0:
            hips.location, hips.rotation_quaternion = (0.0, 0.0, 0.0), Quaternion()
        else:
            hips.location, hips.rotation_quaternion = walk_pose(fps, frame, offset)
        hips.keyframe_insert("location", frame=frame)
        hips.keyframe_insert("rotation_quaternion", frame=frame)
    for curve in action_fcurves(rig):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"


def bake(rig, fps, last):
    """Simulate hair and tail over frames 1..last (Floaty, as Kyoushvi walks); nothing is written."""
    parts = [motion.Part(part, motion.PRESETS["SOFT"], 1, last, False) for part in motion.PARTS]
    return jobs.run_sync(motion.spring_steps(scene, rig, parts))


def chain_turns(rig, fps, last, names, whole=()):
    """World direction turns of each named bone between frames (degrees per 1/60 s), as the rig shows them. The bones
    in `whole` count their whole rotation (a head turning about its own axis keeps its direction)."""
    out = {name: [] for name in names}
    previous = {}
    for frame in range(1, last + 1):
        scene.frame_set(frame)
        for name in names:
            bone = rig.pose.bones[name]
            if name in whole:
                now = (rig.matrix_world @ bone.matrix).to_quaternion()
                if name in previous:
                    out[name].append(math.degrees(now.rotation_difference(previous[name]).angle) * fps / 60.0)
                previous[name] = now
                continue
            direction = ((rig.matrix_world @ bone.tail) - (rig.matrix_world @ bone.head)).normalized()
            if name in previous:
                out[name].append(math.degrees(direction.angle(previous[name], 0.0)) * fps / 60.0)
            previous[name] = direction
    return out


def largest_gap(a, b):
    """The largest rotation (degrees) between the two bakes' samples of any bone on any frame."""
    gap = 0.0
    for name, (frames, quats) in a.sample_arrays.items():
        other_frames, other = b.sample_arrays[name]
        if not np.array_equal(frames, other_frames):
            return float("inf")
        for qa, qb in zip(quats, other):
            gap = max(gap, math.degrees(Quaternion(qa).rotation_difference(Quaternion(qb)).angle))
    return gap


TIPS = ("hair_%02d" % (HAIR_BONES - 1), "tail_jnt%d" % TAIL_BONES)
for fps in (30, 60):
    scene.render.fps, scene.render.fps_base = fps, 1.0
    last = int(SECONDS * fps)
    scene.frame_start, scene.frame_end = 1, last
    plain = make_rig("Plain%d" % fps)          # the walk with nothing keyed before it (frames before hold frame 1)
    key_walk(plain, fps, last)
    lead = make_rig("LeadIn%d" % fps)          # the same walk after Make Walk's lead-in key on frame 0
    key_walk(lead, fps, last, lead_in=True)
    moving = make_rig("Moving%d" % fps)        # the walk going on for a second before frame 1
    key_walk(moving, fps, last, offset=fps)
    jump = math.dist(walk_pose(fps, 1)[0], (0.0, 0.0, 0.0)) * fps
    check("S0 %d fps: the lead-in jump is no cut (%.1f m/s, under CARRY_SPEED)" % (fps, jump),
          jump < motion.spring_solver.CARRY_SPEED)
    sims = {rig.name: bake(rig, fps, last) for rig in (plain, lead, moving)}
    sim_plain, sim_lead, sim_moving = sims[plain.name], sims[lead.name], sims[moving.name]
    check("S1 %d fps: a lead-in pose held before the first frame starts the solver settled on the first frame"
          % fps, sim_lead._preroll[0] is True, sim_lead._preroll[0])
    gap = largest_gap(sim_lead, sim_plain)
    check("S2 %d fps: the bake after a lead-in key equals the bake of the walk alone (within 0.01 degrees)" % fps,
          gap <= 0.01, "%.3f degrees" % gap)
    motion.write_layer(lead, sim_lead, scene, thin=False)   # the bake as keys: the tips as Blender shows them
    turns = chain_turns(lead, fps, last, TIPS)
    reach = int(round(0.3 * fps))
    for name in TIPS:
        values = sorted(turns[name])
        p99 = values[int(0.99 * (len(values) - 1))]
        first = max(turns[name][:reach])
        check("S3 %d fps: %s turns no more in the first 0.3 s than the walk's p99" % (fps, name), first <= p99 + 1e-6,
              "%.2f vs p99 %.2f degrees per 1/60 s" % (first, p99))
    check("S4 %d fps: a walk going on before the first frame still has its second simulated" % fps,
          sim_moving._preroll[0] is False, sim_moving._preroll[0])



def key_shake(rig, fps, last):
    """The head turning left and right (SHAKE_DEG at SHAKE_HZ) on a still body, a key on every frame (LINEAR)."""
    head = rig.pose.bones["head"]
    head.rotation_mode = "QUATERNION"
    for frame in range(1, last + 1):
        t = (frame - 1) / fps
        # pose space of a bone pointing up: y is world z (a turn about it turns the head left and right)
        head.rotation_quaternion = Quaternion((0.0, 1.0, 0.0), math.radians(SHAKE_DEG) * math.sin(
            2.0 * math.pi * SHAKE_HZ * t))
        head.keyframe_insert("rotation_quaternion", frame=frame)
    for curve in action_fcurves(rig):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"


# S5 (W-10 goal 2): past SOFT_LIMIT of its angle limit a bone's spring stiffens. The stiffening gave back all it took,
# so a lock the head flung deep into its limit was flung back just as hard and whipped from limit to limit (Kay's long
# locks 16 degrees per 1/60 s at p99 on a walk, p90 under 6). Now a bone coming back out of the soft limit is damped by
# spring_solver.SOFT_RETURN_ZETA of the stiffening (spring_solver._soft_return).
SHAKE_DEG, SHAKE_HZ = 15.0, 1.2
# the lock's tip turns no faster at p99 than this times the head's own p99. Measured (30 / 60 fps): 4.80 / 4.89 before
# W-10 (SOFT_RETURN_ZETA 0), 2.05 / 2.09 with it (a 35 degree shake: 2.37 / 3.28 before, 1.92 / 2.01 with it)
SHAKE_SHARE = 3.0
for fps in (30, 60):
    scene.render.fps, scene.render.fps_base = fps, 1.0
    last = int(SECONDS * fps)
    scene.frame_start, scene.frame_end = 1, last
    shake = make_rig("Shake%d" % fps)
    key_shake(shake, fps, last)
    sim_shake = bake(shake, fps, last)
    motion.write_layer(shake, sim_shake, scene, thin=False)
    turns = chain_turns(shake, fps, last, ("head", TIPS[0]), whole=("head",))
    head_p99 = sorted(turns["head"])[int(0.99 * (len(turns["head"]) - 1))]
    tip_p99 = sorted(turns[TIPS[0]])[int(0.99 * (len(turns[TIPS[0]]) - 1))]
    check("S5 %d fps: a lock the head shakes into its soft limit turns at p99 no faster than %.1f x the head" % (
        fps, SHAKE_SHARE), tip_p99 <= SHAKE_SHARE * head_p99,
        "tip %.2f, head %.2f degrees per 1/60 s" % (tip_p99, head_p99))

failed = [name for name, ok in RESULTS if not ok]
print("RESULT %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    sys.exit(1)
