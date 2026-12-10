# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-10 (PMX Physics): better results from the PMX author's physics in Bullet (Kyoushvi, 4 Dec 2026: "untuk physics,
damped tracking dan hal serupa sudah mulai oke, aku ingin dibuat lebih sempurna lagi hasilnya").

1. No jerk on the first frame: Make Walk keys the pose it started from on the frame before the walk (its lead-in key).
   The pre-roll played that pose for a second and the body jumped to the walk's first pose on the first baked frame
   (Yvonne's head: 6 cm in a frame), so hair and tail swung there. When the animation holds one pose before the first
   frame, the pre-roll now holds the body at the first frame's pose (the bodies settle there); when it moves before it
   (a re-bake of part of a motion, X-01) the pre-roll plays it as before. A minimal rig and two Bullet bodies, no game
   assets. 1c: the held pre-roll glides from the pose the animation holds to the first frame's in its first half (Kay's
   skirt, put on the walk's first pose at once, started inside her legs).
2-3. The body moving before the first frame plays the pre-roll as before; Esc in the held pre-roll leaves nothing.
4. Limit Distance (_Keep) with a soft zone inside each gap (soft_gap, SOFT): no corner where a lock meets the face.
5. A round of _Keep.turn() that would turn more than STEEP degrees per mm of shortfall is not made: two points a
   hair short that want different ways are not turned 24 degrees about the axis that suits only one of them.
6. A still head pushes nothing where the face map is unsure (REST): the nearest face point's reading at rest counts.
7. A lock swept into the face is turned out smoothly: each round aims by the hard gaps' worst point (AIM_HARD) and
   turns as far as the soft gaps ask.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/w_10_pmx_blender.py
"""
import math
import sys
from pathlib import Path

import addon_utils
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import jobs, pmx_physics  # noqa: E402
from setup_wizard.kyoushvi import sway_spring as motion  # noqa: E402

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
rig = bpy.data.objects.new("HeldRig", bpy.data.armatures.new("HeldRig"))
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
body_bone = edit.new("root")
body_bone.head, body_bone.tail = (0.0, 0.0, 1.4), (0.0, 0.0, 1.6)
strand = edit.new("hair_01")   # hangs 20 cm from the body bone
strand.head, strand.tail, strand.parent = (0.0, 0.0, 1.4), (0.0, 0.0, 1.2), body_bone
bpy.ops.object.mode_set(mode="OBJECT")
rig.data.collections.new("Hair").assign(rig.data.bones["hair_01"])
root = rig.pose.bones["root"]
for bone in rig.pose.bones:
    bone.rotation_mode = "QUATERNION"


def key_root(points):
    """Keys on the body bone's X location, linear: [(frame, x)]."""
    rig.animation_data_clear()
    for frame, x in points:
        root.location = (x, 0.0, 0.0)
        root.keyframe_insert("location", frame=frame)
    for curve in _curves():
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"


def _curves():
    from bpy_extras import anim_utils
    action = rig.animation_data.action
    bag = anim_utils.action_get_channelbag_for_slot(action, rig.animation_data.action_slot)
    return list(bag.fcurves)


# Make Walk's lead-in: the pose it started from on frame 0, the walk's first pose (6 cm on) on frame 1, standing there
# until frame 10, then on 5 cm by frame 20
LEAD_IN = [(0, 0.0), (1, 0.06), (10, 0.06), (20, 0.11)]


def cube(name, size):
    mesh = bpy.data.meshes.new(name)
    h = size / 2.0
    verts = [(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh.from_pydata(verts, [], faces)
    return mesh


def fake_load(self):
    """Build.load without a PMX file: one static body on the body bone, one dynamic body on the strand, a joint."""
    scene = self.scene
    self.world.ensure()
    self.collection = bpy.data.collections.new(pmx_physics.COLLECTION)
    scene.collection.children.link(self.collection)
    view_layer = bpy.context.view_layer

    def body(name, size, where, dynamic):
        obj = bpy.data.objects.new(name, cube(name, size))
        self.collection.objects.link(obj)
        obj.matrix_world = Matrix.Translation(where)
        with bpy.context.temp_override(scene=scene, view_layer=view_layer, object=obj, active_object=obj,
                                       selected_objects=[obj]):
            bpy.ops.rigidbody.object_add(type="ACTIVE")
        obj.rigid_body.kinematic = not dynamic
        obj.rigid_body.mass = 1.0
        obj.rigid_body.linear_damping = obj.rigid_body.angular_damping = DAMPING
        obj.rigid_body.collision_margin = pmx_physics.MARGIN
        return obj

    fixed = body("Held body", 0.04, (0.0, 0.0, 1.5), False)
    hanging = body("Held strand", 0.03, (0.0, 0.0, 1.3), True)
    joint = bpy.data.objects.new("Held joint", None)
    self.collection.objects.link(joint)
    joint.matrix_world = Matrix.Translation((0.0, 0.0, 1.4))
    with bpy.context.temp_override(scene=scene, view_layer=view_layer, object=joint, active_object=joint,
                                   selected_objects=[joint]):
        bpy.ops.rigidbody.constraint_add(type="GENERIC")
    constraint = joint.rigid_body_constraint
    constraint.object1, constraint.object2 = fixed, hanging
    constraint.disable_collisions = True
    for axis in "xyz":
        setattr(constraint, "use_limit_lin_" + axis, True)
        setattr(constraint, "limit_lin_%s_lower" % axis, 0.0)
        setattr(constraint, "limit_lin_%s_upper" % axis, 0.0)
        setattr(constraint, "use_limit_ang_" + axis, True)
        setattr(constraint, "limit_ang_%s_lower" % axis, -math.radians(60.0))
        setattr(constraint, "limit_ang_%s_upper" % axis, math.radians(60.0))
    self.bodies = [(fixed, "root", False, fixed.matrix_world.copy()),
                   (hanging, "hair_01", True, hanging.matrix_world.copy())]
    self.joints = [(joint, joint.matrix_world.copy(), "hair_01")]
    self.locked = set()
    self.report.update(bodies=2, joints=1)


real = (pmx_physics.Build.load, pmx_physics.pmx_path)
DAMPING = 0.5   # the strand's own (PMX hair is often damped far more: Yvonne's bodies 0.978 on average)


def bake_strand(start=1, end=24):
    """{frame: quaternion} of hair_01 baked by bullet_steps, and the sim's report."""
    pmx_physics.Build.load = fake_load
    pmx_physics.pmx_path = lambda rig: "fake.pmx"
    try:
        sim = jobs.run_sync(pmx_physics.bullet_steps(scene, rig, [motion.Part("HAIR", motion.PRESETS["HAIR"],
                                                                             start, end)]))
    finally:
        pmx_physics.Build.load, pmx_physics.pmx_path = real
    frames, quats = sim.sample_arrays["hair_01"]
    return {int(round(f)): Quaternion(q) for f, q in zip(frames.tolist(), quats.tolist())}, sim.report


def turns(rows, first, last):
    """Degrees the strand turns from one frame to the next, frames first..last."""
    return [math.degrees(rows[f].rotation_difference(rows[f + 1]).angle) for f in range(first, last)]


# ---- 1. the lead-in key: the pre-roll holds the body at the first frame's pose ----
key_root(LEAD_IN)
before_objects = set(bpy.data.objects)
rows, report = bake_strand()
early = max(turns(rows, 1, 9))
late = max(turns(rows, 10, 23))
check("lead-in key: the strand hangs still on the first frames (no jerk where the body jumped to the walk's pose)",
      early < 0.5, "%.2f degrees a frame at most on frames 1-9 (late %.2f)" % (early, late))
check("the static body follows its bone after the first frame (the strand swings when the body moves on)",
      late > 1.0, "%.2f degrees a frame at most on frames 10-23" % late)
check("the report says the pre-roll held the first frame's pose", report.get("held") is True, report.get("held"))
check("nothing is left of the physics", set(bpy.data.objects) == before_objects and scene.rigidbody_world is None,
      sorted(obj.name for obj in set(bpy.data.objects) - before_objects))
again, _report = bake_strand()
check("two bakes are identical", all((rows[f] - again[f]).magnitude < 1e-6 for f in rows) and rows.keys() == again.keys())

DAMPING = getattr(pmx_physics, "SETTLE_DAMPING", 0.9999)   # as if the strand kept the pre-roll's damping after it
stiff, _report = bake_strand()
DAMPING = 0.5
late_stiff = max(turns(stiff, 10, 23))
check("settled in the pre-roll, the strand has its own damping back from the first frame on (it swings more than "
      "one damped as in the pre-roll)", late > 1.2 * late_stiff, "%.2f against %.2f" % (late, late_stiff))

scene.render.fps = 60
rows60, _report = bake_strand()
early60 = max(turns(rows60, 1, 9))
check("60 fps: no jerk either", early60 < 0.5, "%.2f degrees a frame" % early60)
scene.render.fps = 30

# ---- 1c. the held pre-roll glides from the pose the animation holds to the first frame's (GLIDE_SECONDS) ----
# Put on the first frame's pose at once, Kay's skirt started inside her legs (the walk's first pose has them apart) and
# stayed caught: 4.5 % of its bone-frames swung past 52 degrees, against 0.35 % before W-10.
key_root(LEAD_IN)
pmx_physics.Build.load = fake_load
pmx_physics.pmx_path = lambda rig: "fake.pmx"
steps = pmx_physics.bullet_steps(scene, rig, [motion.Part("HAIR", motion.PRESETS["HAIR"], 1, 24)])
where, rolling = {}, False
try:
    for _progress in steps:   # each frame's step is yielded on its frame (the pre-roll from -29 at 30 fps)
        rolling = rolling or scene.frame_current < 1
        if rolling and "Held body" in bpy.data.objects:
            where[scene.frame_current] = bpy.data.objects["Held body"].matrix_world.translation.x
        if rolling and scene.frame_current >= 1:
            break
    steps.close()
finally:
    pmx_physics.Build.load, pmx_physics.pmx_path = real
glide = [where.get(frame) for frame in range(-29, 1)]
moves = [abs(b - a) for a, b in zip(glide, glide[1:]) if a is not None and b is not None]
check("glide: the body starts the pre-roll where the animation holds it and is on the first frame's pose before it",
      None not in glide and abs(glide[0]) < 1e-6 and abs(glide[-1] - 0.06) < 1e-6,
      [None if x is None else round(x, 4) for x in glide[::4]])
check("glide: eased, no jump on the way (at most a fifth of the 6 cm a frame)", moves and max(moves) < 0.012,
      round(max(moves), 4) if moves else None)

# ---- 2. the body moves before the first frame (a re-bake of part of a motion): the pre-roll plays it ----
held = getattr(pmx_physics, "_held", None)
sim = pmx_physics.BulletSim(scene, rig, [motion.Part("HAIR", motion.PRESETS["HAIR"], 1, 24)])
key_root(LEAD_IN)
found = held(scene, rig, sim, -29, 1) if held else None
check("_held: a pose held before the first frame gives the first frame's pose",
      found is not None and abs(found[1]["root"].to_translation().x - 0.06) < 1e-6,
      found is not None and round(found[1]["root"].to_translation().x, 4))
key_root([(-40, 0.0), (40, 0.2)])
check("_held: a body moving before the first frame plays the pre-roll as before (None)",
      held is not None and held(scene, rig, sim, -29, 1) is None)
rows_moving, report = bake_strand()
check("moving before the first frame: the report says not held", report.get("held") is False, report.get("held"))

# ---- 3. Esc during the held pre-roll leaves the scene as it was ----
key_root(LEAD_IN)
scene.frame_set(7)
pmx_physics.Build.load = fake_load
pmx_physics.pmx_path = lambda rig: "fake.pmx"
steps = pmx_physics.bullet_steps(scene, rig, [motion.Part("HAIR", motion.PRESETS["HAIR"], 1, 24)])
try:
    for _ in range(8):
        next(steps)
    steps.close()
finally:
    pmx_physics.Build.load, pmx_physics.pmx_path = real
check("Esc in the pre-roll: no body, joint or world left, the frame as before",
      set(bpy.data.objects) == before_objects and scene.rigidbody_world is None and scene.frame_current == 7,
      (sorted(obj.name for obj in set(bpy.data.objects) - before_objects), scene.frame_current))

# ---- 4. a softer Limit Distance: the push grows gradually inside the gap (no corner where a lock meets the cheek) ----
soft_gap = getattr(pmx_physics, "soft_gap", None)
if soft_gap is None:
    check("soft_gap exists", False)
else:
    gap, zone = 0.012, 0.009
    free = [0.03, 0.012, 0.0121]
    inside = [0.0119, 0.006, 0.0, -0.05, -1.0]
    kept = [float(k) for k in soft_gap(free + inside, [gap] * 8, [zone] * 8)]
    check("soft gap: a point that keeps its gap is not pushed", all(abs(k - gap) < 1e-12 for k in kept[:3]), kept[:3])
    check("soft gap: inside its gap a point is kept between where it came and the gap, never below gap - zone",
          all(c <= k <= gap and k >= gap - zone - 1e-12 for c, k in zip(inside, kept[3:])), kept[3:])
    step = 1e-5
    slope = float((soft_gap([gap - step], [gap], [zone])[0] - (gap - step)) / step)
    check("soft gap: no corner at the gap (the kept point moves on at the speed it came)", abs(slope) < 1e-3, slope)

bpy.ops.object.mode_set(mode="OBJECT")
face_rig = bpy.data.objects.new("FaceRig", bpy.data.armatures.new("FaceRig"))
scene.collection.objects.link(face_rig)
bpy.context.view_layer.objects.active = face_rig
bpy.ops.object.mode_set(mode="EDIT")
edit = face_rig.data.edit_bones
spine = edit.new("DEF-spine.001")
spine.head, spine.tail = (0, 0, 1.0), (0, 0, 1.4)
bang = edit.new("bang_01")   # a lock in front of a face (a 10 cm sphere round (0, -0.2, 1.3)), its tip 7 cm off it
bang.head, bang.tail, bang.parent = (0, -0.33, 1.42), (0, -0.36, 1.25), spine
bpy.ops.object.mode_set(mode="OBJECT")
holder = face_rig.data.bones["DEF-spine.001"]


def sphere(centre, radius, rings=24, segments=48):
    verts = [centre + radius * Vector((math.sin(math.pi * i / rings) * math.cos(2 * math.pi * j / segments),
                                       math.sin(math.pi * i / rings) * math.sin(2 * math.pi * j / segments),
                                       math.cos(math.pi * i / rings)))
             for i in range(1, rings) for j in range(segments)]
    top, bottom, last = len(verts), len(verts) + 1, (rings - 2) * segments
    verts += [centre + Vector((0.0, 0.0, radius)), centre - Vector((0.0, 0.0, radius))]
    faces = [(i * segments + j, i * segments + (j + 1) % segments, (i + 1) * segments + (j + 1) % segments,
              (i + 1) * segments + j) for i in range(rings - 2) for j in range(segments)]
    faces += [(top, (j + 1) % segments, j) for j in range(segments)]
    faces += [(bottom, last + j, last + (j + 1) % segments) for j in range(segments)]
    return [tuple(v) for v in verts], faces


centre = holder.matrix_local.inverted() @ Vector((0.0, -0.2, 1.3))
verts, faces = sphere(centre, 0.1)
face = motion.HeadShell(holder.name, BVHTree.FromPolygons(verts, faces), centre, 0.3)
motion._depth_map(face)
keep = pmx_physics._Keep.__new__(pmx_physics._Keep)
keep.rig, keep.turned, keep.most = face_rig, 0, 0.0
keep.shells = [(face, {"bang_01": [motion._FACE_GAP, motion._FACE_GAP, []]})]
bang_bone = face_rig.data.bones["bang_01"]
rest = bang_bone.matrix_local.copy()


def about_head(matrix, rotation):
    head = matrix.to_translation()
    return Matrix.Translation(head) @ rotation.to_matrix().to_4x4() @ Matrix.Translation(-head) @ matrix


def tip_gap(matrix):
    return face.clearance(holder.matrix_local.inverted() @ (matrix @ Vector((0.0, bang_bone.length, 0.0))))


def sweep(keeper):
    """The bang swung into the face by 0..40 degrees in half degrees: (kept tip positions, kept tip gaps)."""
    tips, gaps = [], []
    for step in range(81):
        into = about_head(rest, Quaternion((1.0, 0.0, 0.0), math.radians(step * 0.5)))
        turn = keeper.turn("bang_01", into, bang_bone.length)
        out = about_head(into, turn) if turn is not None else into
        tips.append(out @ Vector((0.0, bang_bone.length, 0.0)))
        gaps.append(tip_gap(out))
    return tips, gaps


def corner(tips):
    """The largest change of the kept tip's move from one half degree to the next (metres)."""
    moves = [b - a for a, b in zip(tips, tips[1:])]
    return max((b - a).length for a, b in zip(moves, moves[1:]))


hard = pmx_physics._Keep.__new__(pmx_physics._Keep)
hard.__dict__.update(keep.__dict__)
hard.SOFT = 0.0
hard_tips, hard_gaps = sweep(hard)
soft_tips, soft_gaps = sweep(keep)
reached = min(tip_gap(about_head(rest, Quaternion((1.0, 0.0, 0.0), math.radians(40.0)))), 1.0)
check("the swept bang goes into the face (the test reaches the face)", reached < -0.01, round(reached, 4))
check("soft Limit Distance is on by default (a zone inside the gap)", getattr(pmx_physics._Keep, "SOFT", 0.0) > 0.0,
      getattr(pmx_physics._Keep, "SOFT", 0.0))
check("soft Limit Distance: the kept tip never goes into the face, and stays within the zone of its gap",
      all(g is not None and g >= motion._FACE_GAP - getattr(pmx_physics._Keep, "SOFT", 0.0) - 2e-3 and g > 0.0 for g in soft_gaps),
      round(min(g for g in soft_gaps if g is not None), 4))
check("soft Limit Distance: no corner where the lock meets the face (the kept tip slows down gradually)",
      corner(soft_tips) < 0.5 * corner(hard_tips), (round(corner(soft_tips), 5), round(corner(hard_tips), 5)))
check("soft Limit Distance: a lock that keeps its gap is not turned", keep.turn("bang_01", rest, bang_bone.length)
      is None)

# ---- 5. two points a hair short, each wanting another way: no big turn for them (STEEP) ----
# Yvonne's side lock under Damped Tracking (W-10): its middle 0.3 mm short of its gap and a mesh point 0.4 mm short
# that wanted another way; a round turned the lock until every point kept its gap, about the axis that suits the
# worst point only, and that took 24 degrees in one frame, once a step.
pose6 = about_head(rest, Quaternion((1.0, 0.0, 0.0), math.radians(20.0)))
tip_clear = tip_gap(pose6)
side_point = Vector((0.1 + 0.0036, -0.2, 1.3))   # on the face's side, 3.6 mm off it (it keeps 4 mm): it wants +X
two = pmx_physics._Keep.__new__(pmx_physics._Keep)
two.rig, two.turned, two.most, two.floors, two.SOFT = face_rig, 0, 0.0, {}, 0.0
two.shells = [(face, {"bang_01": [tip_clear + 0.0003, -1.0, [(pose6.inverted() @ side_point, 0.004)]]})]
short6 = two._check("bang_01", pose6, bang_bone.length)[0]
turn6 = two.turn("bang_01", pose6, bang_bone.length)
angle6 = None if turn6 is None else math.degrees(turn6.angle)
check("STEEP is on (a round turns at most so many degrees per mm of its point's shortfall)",
      getattr(pmx_physics._Keep, "STEEP", 0.0) > 0.0, getattr(pmx_physics._Keep, "STEEP", 0.0))
check("two points a hair short (the tip 0.3 mm, a side point 0.4 mm), each wanting another way: no big turn",
      short6 > 0.0 and (angle6 is None or angle6 < 3.0),
      (round(short6 * 1000.0, 2), None if angle6 is None else round(angle6, 2)))
deep = about_head(rest, Quaternion((1.0, 0.0, 0.0), math.radians(40.0)))
out = keep.turn("bang_01", deep, bang_bone.length)
check("... while a lock deep in the face is still turned out of it (STEEP spares the turns that pay)",
      out is not None and tip_gap(about_head(deep, out)) > 0.0, None if out is None else round(tip_gap(about_head(deep, out)), 4))

# ---- 6. a still head pushes nothing where the face map is unsure (the nearest face point is asked there) ----
bpy.ops.object.mode_set(mode="OBJECT")
plate_rig = bpy.data.objects.new("PlateRig", bpy.data.armatures.new("PlateRig"))
scene.collection.objects.link(plate_rig)
bpy.context.view_layer.objects.active = plate_rig
bpy.ops.object.mode_set(mode="EDIT")
plate_spine = plate_rig.data.edit_bones.new("DEF-spine.001")
plate_spine.head, plate_spine.tail = (0, 0, 1.0), (0, 0, 1.4)
bpy.ops.object.mode_set(mode="OBJECT")
plate_holder = plate_rig.data.bones["DEF-spine.001"]
to_plate = plate_holder.matrix_local.inverted()
plate_centre = to_plate @ Vector((0.0, 0.0, 1.3))


def plate(flip, cuts=12):
    """A face with nothing round it: a flat 12 cm square 8 cm in front of the head's centre, in the holder's space."""
    verts = [to_plate @ Vector((-0.06 + 0.12 * i / cuts, -0.08, 1.24 + 0.12 * j / cuts))
             for i in range(cuts + 1) for j in range(cuts + 1)]
    faces = []
    for i in range(cuts):
        for j in range(cuts):
            quad = (i * (cuts + 1) + j, (i + 1) * (cuts + 1) + j, (i + 1) * (cuts + 1) + j + 1, i * (cuts + 1) + j + 1)
            faces.append(quad[::-1] if flip else quad)
    return BVHTree.FromPolygons([tuple(v) for v in verts], faces)


plate_bvh = plate(False)
_location, outward, _index, _distance = plate_bvh.find_nearest(to_plate @ Vector((0.0, -0.1, 1.3)))
if outward.dot(to_plate @ Vector((0.0, -0.1, 1.3)) - plate_centre) < 0.0:
    plate_bvh = plate(True)   # its polygons face away from the head's centre (as a face that renders right)
plate_shell = motion.HeadShell(plate_holder.name, plate_bvh, plate_centre, 0.3)
motion._depth_map(plate_shell)
spot = None   # a point just past the square's side and 5 mm behind it: no face that way (the gap is measured
for step in range(201):   # there by a ray), but the map's cell is at the face's edge, so the nearest face point is asked
    point = Vector((0.055 + step * 0.0001, -0.075, 1.3))
    local = np.array([tuple(to_plate @ point)])
    _move, reading = plate_shell.depth.push(local, np.array([motion._FACE_GAP]), clearance=True)
    if plate_shell.clearance(to_plate @ point) is None and reading[0] < 0.0:
        spot = point
        break
check("a point where the ray finds no face but the nearest face point reads it in the face (the test reaches it)",
      spot is not None, spot)
if spot is not None:
    bpy.context.view_layer.objects.active = plate_rig
    bpy.ops.object.mode_set(mode="EDIT")
    lock = plate_rig.data.edit_bones.new("side_lock")
    lock.head, lock.tail, lock.parent = spot + Vector((0.0, 0.0, 0.1)), spot, plate_rig.data.edit_bones["DEF-spine.001"]
    bpy.ops.object.mode_set(mode="OBJECT")
    side = pmx_physics._Keep.__new__(pmx_physics._Keep)
    side.rig, side.turned, side.most, side.floors = plate_rig, 0, 0.0, {}
    side.shells = [(plate_shell, motion._shell_needs(plate_rig, [[plate_rig.pose.bones["side_lock"]]], plate_shell, {}))]
    if getattr(pmx_physics._Keep, "REST", False):
        side._rest_floors()   # as _Keep.__init__ does
    lock_bone = plate_rig.data.bones["side_lock"]
    check("REST is on (a point keeps no more than it had at rest where the nearest face point is asked)",
          getattr(pmx_physics._Keep, "REST", False))
    still = side.turn("side_lock", lock_bone.matrix_local, lock_bone.length)
    check("a still head pushes nothing where the map is unsure: the lock at rest is not turned", still is None,
          None if still is None else round(math.degrees(still.angle), 2))
    shifted = Matrix.Translation((-0.01, 0.0, 0.0)) @ lock_bone.matrix_local
    check("where the map is sure, the same lock 5 mm behind the face is still pushed out (the rest reading counts "
          "only where the nearest face point is asked)", side.turn("side_lock", shifted, lock_bone.length) is not None)

# ---- 7. a lock swept into the face is turned out smoothly: each round aims by the hard gaps (AIM_HARD) ----
# Aimed by the soft gaps, the worst point of Yvonne's bang went from its tip (gap 12 mm, zone 3 mm) to a mesh point
# (gap 4 mm, zone 1 mm) and back, and Physics turned the bang 5.6, 28.2, 14.8 degrees on frames 8 to 10 of Walk Forward.
# Two mesh points on either side of the lock and a sweep a little off the straight way in.
SWEEP_AXIS = Vector((0.981, -0.15, -0.126)).normalized()
TWO_SIDES = [(Vector((-0.0498, 0.1425, 0.0136)), 0.0032), (Vector((0.0426, 0.1379, 0.0161)), 0.0049)]


def swept_turns(aim_hard):
    """The kept turn (degrees) of the bang swept into the face 0..40 degrees in half degrees."""
    keeper = pmx_physics._Keep.__new__(pmx_physics._Keep)
    keeper.rig, keeper.turned, keeper.most, keeper.floors = face_rig, 0, 0.0, {}
    keeper.steep = 0.0   # as in Physics (bullet_steps)
    keeper.AIM_HARD = aim_hard
    keeper.shells = [(face, {"bang_01": [motion._FACE_GAP, motion._FACE_GAP, TWO_SIDES]})]
    out = []
    for step in range(81):
        q = keeper.turn("bang_01", about_head(rest, Quaternion(SWEEP_AXIS, math.radians(step * 0.5))),
                        bang_bone.length)
        out.append(0.0 if q is None else math.degrees(q.angle))
    return out


def biggest_jump(values):
    return max(abs(b - a) for a, b in zip(values, values[1:]))


soft_aimed = biggest_jump(swept_turns(False))
check("aimed by the soft gaps, the swept lock's turn jumps (the test reaches the case)", soft_aimed > 4.0,
      round(soft_aimed, 2))
check("AIM_HARD is on (a round aims by the hard gaps' worst point)", getattr(pmx_physics._Keep, "AIM_HARD", False))
default_turns = swept_turns(getattr(pmx_physics._Keep, "AIM_HARD", False))
check("the swept lock is turned out smoothly: at most 2.5 degrees more or less from one half degree to the next "
      "(before W-10: 2.76)", biggest_jump(default_turns) < 2.5 and max(default_turns) > 5.0,
      (round(biggest_jump(default_turns), 2), round(max(default_turns), 1)))

failed = [name for name, ok in RESULTS if not ok]
print("W-10 PMX: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit(1)
print("ALL PASS")
