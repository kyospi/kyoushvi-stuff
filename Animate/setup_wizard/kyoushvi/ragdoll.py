# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Ragdoll, baked to plain keyframes: limp (the character falls) or powered (it holds its animation).

Each body part gets a temporary rigid body capsule and limited joints. In powered mode every
capsule is also pulled by an angular spring (its muscle) toward a kinematic copy of itself that
follows the animation, and the pelvis by a linear spring (root support); objects in the hit
collection are copied into the simulation and shove the body. The simulation runs inside the
operator, its result is written as keyframes on the Rigify controls (torso, chest, head and the
FK limb controls), and every physics object is removed again. Spec: docs/kyoushvi/specs/F2.5.md.

Clear gives everything back (ROADMAP-10 S1-60, audit MOTION-V2, spec docs/kyoushvi/specs/S1-60.md). Every key
the ragdoll writes goes through the key ledger (keyops) as the feature "ragdoll":
- the keys of the user's walk, dance or own animation inside the ragdoll's frames are moved out of the way, not
  deleted, and come back on Clear;
- in a limp fall (and after a knockout) the controls the ragdoll does not drive (hips, neck, shoulders, spine)
  are held still the same way, so Clear brings their motion back;
- the IK/FK switches are held with CONSTANT keys;
- a channel that had no curve before gets its old value back on Clear;
- rotations are keyed in each control's own rotation mode (an Euler control stays Euler).

The physics does not depend on the frame rate (audit MOTION-03): one physics step is 1/STEP_RATE s at every fps
(substeps_per_frame = round(720 / fps)), the muscles are the same springs at every fps (MUSCLE_RATE), and the
blend back into the animation at the end of a powered ragdoll lasts BLEND_OUT_SECONDS. Length stays in frames.

API
    make_ragdoll(context, rig, start, length=72, ...) -> facts       length in frames
    clear(rig) -> Cleared(removed, restored, legacy); clear_ragdoll(rig) -> keys removed
    has_ragdoll(rig), substeps(rate), blend_frames(rate), hit_objects(scene, rig)
"""
import collections
import json
import math

import bpy
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Euler, Matrix, Quaternion, Vector

from setup_wizard.kyoushvi import character, keyops, registry, timebase
from setup_wizard.kyoushvi import performance_mode as pm

FEATURE = "ragdoll"            # the ragdoll's name in the key ledger (keyops)
CONSTRAINT_NAME = "KY Ragdoll"
HIT_COLLECTION = "Animate Hit Objects"
MODES = ("LIMP", "POWERED")
# Physics steps per second. 12 substeps a frame gave 1/720 s at 60 fps (WuWa and Endfield scenes); at 24 or 30
# fps the same 12 meant a 2.5x or 2x longer step, so the muscles, the hip support and the joints behaved
# differently per game. timebase.substeps_per_frame keeps one step 1/720 s long at any fps.
STEP_RATE = 720.0
# Powered mode springs (Bullet "spring 2"). Bullet quietly caps a spring at about a quarter of
# inertia / timestep^2 to stay stable (measured: Muscle 0.1, 0.3 and 1 gave identical results with a
# per-kg stiffness), so stiffness is set as a share of that cap: Muscle 1 uses _MUSCLE_SHARE of it.
# The cap is taken at MUSCLE_RATE steps a second, the step the muscles were tuned with (12 substeps a frame at
# 24 fps, tests/kyoushvi/f2_5_powered_ragdoll_blender.py), not at the step the physics runs: the muscles are then
# the same physical springs at every frame rate, and the finer STEP_RATE keeps them well below Bullet's cap.
_MUSCLE_SHARE = 0.11
MUSCLE_RATE = 288.0
_ROOT_LIN = 500.0            # linear stiffness per kg of the whole body at Root Support 1
_DAMPING_RATIO = 0.5         # share of critical damping
# Knockout: when the hips are pushed further than this from where the animation has them, every
# muscle lets go and the body falls limp. (Tilt is no measure: hips hit at chest height tip 65-94
# degrees for a few frames and then recover on their own.)
_KNOCKOUT_BASE, _KNOCKOUT_PER_SUPPORT = 0.15, 0.35   # metres
# Without a knockout, the last moments ease from the simulation back into the animation, so handing
# the limbs back to IK after the ragdoll does not make the body jump (measured: 6-8 cm without it).
# Seconds: 8 frames at 24 fps, where it was measured.
BLEND_OUT_SECONDS = 8.0 / 24.0
_TARGET_GROUP = 19     # collision group nothing else uses: the muscle targets collide with nothing
_HIT_TYPES = {"MESH", "CURVE", "SURFACE", "META", "FONT"}
_TAG_START, _TAG_END = "ky_ragdoll_start", "ky_ragdoll_end"   # frames of the result (results.py reads them)
_RECORD = "ky_ragdoll"         # JSON on the rig: what Clear needs besides the key ledger
_SCHEMA = 1
_BEND_LIMIT = 150.0                 # degrees a knee or elbow can fold
# Frames the capsules follow the animation before they are let go. Bullet only hands a body the
# speed of its animation when it has been moving for a few steps (measured: 1 frame is not enough).
_LEAD = 3
_ITERATIONS = 40
_HINGE_SLACK = 2.0             # degrees a knee or elbow may twist or wobble sideways
# name -> (ORG/FK base name, parent part, share of the length used as radius, mass in kg).
# The masses are closer together than in a real body: rigid body solvers hold joints better that way,
# and only the rotations are kept in the end.
_LIMB_PARTS = (
    ("upper_arm", "chest", 0.13, 2.0), ("forearm", "upper_arm", 0.11, 1.5), ("hand", "forearm", 0.30, 1.0),
    ("thigh", "pelvis", 0.14, 5.0), ("shin", "thigh", 0.11, 4.0), ("foot", "shin", 0.26, 3.0),
)
_TORSO_MASS = {"pelvis": 8.0, "chest": 8.0, "head": 3.0}
_FRICTION = 0.7
_HINGES = {"forearm", "shin"}
# Ball joints: degrees of freedom about the joint's side, twist and front axes.
_BALL_LIMITS = {"chest": (25.0, 20.0, 25.0), "head": (35.0, 30.0, 35.0), "upper_arm": (90.0, 50.0, 90.0),
                "hand": (40.0, 20.0, 40.0), "thigh": (70.0, 25.0, 45.0), "foot": (45.0, 20.0, 30.0)}
_SWITCH_BONES = ("upper_arm_parent", "thigh_parent")
_SWITCH = '["IK_FK"]'
# Body controls the ragdoll does not drive. In a limp fall (and after a knockout) they are held still over the
# ragdoll's frames, so old motion does not play on top of the fall.
_HELD_CONTROLS = ("hips", "neck", "shoulder.L", "shoulder.R", "spine_fk", "spine_fk.001", "spine_fk.002",
                  "spine_fk.003")
_ROTATIONS = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}

Cleared = collections.namedtuple("Cleared", "removed restored legacy")


class RagdollError(Exception):
    """A ragdoll could not be made; the message is safe to show to the user."""


class _Part:
    def __init__(self, name, control, follows, world, half, mass, group, keys_location=False, target=None):
        self.name = name
        self.control = control          # pose bone that receives the keyframes
        self.follows = follows          # pose bone whose motion the capsule copies before the start
        self.world = world              # capsule matrix at the start frame
        self.half = half                # half sizes along the capsule's x, y (length), z
        self.mass = mass
        self.group = group              # collision group index
        self.keys_location = keys_location
        self.target = target if target is not None else control  # bone whose pose the control must reach
        self.body = None


def find_rig(context):
    return pm.current_rig(context)  # one resolver for every feature (spec R2)


def substeps(rate):
    """Physics substeps per frame at `rate` (a scene or a number): one step is about 1/STEP_RATE s long."""
    return timebase.substeps_per_frame(rate, STEP_RATE)


def blend_frames(rate):
    """Frames of the blend back into the animation at the end of a powered ragdoll, at `rate`."""
    return timebase.frame_count(BLEND_OUT_SECONDS, rate, minimum=1)


def _frame(side, up, origin):
    """Matrix with x = side, y = up (the long axis), made orthonormal."""
    up = up.normalized()
    side = (side - side.dot(up) * up)
    side = side.normalized() if side.length > 1e-6 else up.orthogonal().normalized()
    front = side.cross(up)
    matrix = Matrix((side, up, front)).transposed().to_4x4()
    matrix.translation = origin
    return matrix


def _limb_bone(bones, base, side):
    for prefix in ("ORG-", "DEF-"):
        if prefix + base + side in bones:
            return bones[prefix + base + side]
    return None


def _parts(rig):
    """Body parts at the current frame. Raises RagdollError when the rig lacks the body controls."""
    bones = rig.pose.bones
    world = rig.matrix_world
    missing = [name for name in ("torso", "chest", "head") if name not in bones]
    hips = [_limb_bone(bones, "thigh", side) for side in (".L", ".R")]
    arms = [_limb_bone(bones, "upper_arm", side) for side in (".L", ".R")]
    if missing or None in hips or None in arms:
        raise RagdollError("This rig lacks the body controls a ragdoll needs (torso, chest, head, arms, legs)")

    def point(vector):
        return world @ vector

    hip_left, hip_right = point(hips[0].head), point(hips[1].head)
    arm_left, arm_right = point(arms[0].head), point(arms[1].head)
    hip = (hip_left + hip_right) / 2.0
    waist = point(bones["chest"].head)
    neck = point(bones["neck"].head) if "neck" in bones else point(bones["head"].head)
    head_pivot = point(bones["head"].head)
    parts = {}

    spine = waist - hip
    if spine.length < 1e-4:
        spine = Vector((0.0, 0.0, 0.1))
    bottom, top = hip - 0.30 * spine, waist - 0.04 * spine
    half_width = max((hip_left - hip_right).length * 0.75, 0.04)
    parts["pelvis"] = _Part("pelvis", bones["torso"], bones["torso"],
                            _frame(hip_left - hip_right, top - bottom, (bottom + top) / 2.0),
                            Vector((half_width, (top - bottom).length / 2.0, half_width * 0.6)),
                            _TORSO_MASS["pelvis"], 0, keys_location=True)
    ribs = neck - waist
    if ribs.length < 1e-4:
        ribs = Vector((0.0, 0.0, 0.1))
    bottom, top = waist + 0.04 * ribs, neck
    half_width = max((arm_left - arm_right).length * 0.42, 0.04)
    parts["chest"] = _Part("chest", bones["chest"], bones["chest"],
                           _frame(arm_left - arm_right, top - bottom, (bottom + top) / 2.0),
                           Vector((half_width, (top - bottom).length / 2.0, half_width * 0.6)), _TORSO_MASS["chest"], 0)
    head = bones["head"]
    head_up = (world.to_3x3() @ head.matrix.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
    size = max((arm_left - arm_right).length * 0.36, 0.04)
    parts["head"] = _Part("head", head, head, _frame(arm_left - arm_right, head_up, head_pivot + head_up * size * 1.1),
                          Vector((size, size, size)), _TORSO_MASS["head"], 0)

    for index, side in enumerate((".L", ".R")):
        for base, _parent, radius, mass in _LIMB_PARTS:
            follows = _limb_bone(bones, base, side)
            control = bones.get(base + "_fk" + side)
            if follows is None or control is None:
                continue
            matrix = (world @ follows.matrix).normalized()
            start, end = point(follows.head), point(follows.tail)
            length = (end - start).length
            matrix.translation = (start + end) / 2.0
            thickness = max(length * radius, 0.012)
            group = 0 if base in ("upper_arm", "forearm", "hand") else 1 + index
            parts[base + side] = _Part(base + side, control, follows, matrix,
                                       Vector((thickness, length * 0.43, thickness)), mass, group, target=follows)
    return parts


def _capsule_mesh(name, half):
    """A closed eight-sided capsule-like hull with its long axis on y."""
    rings = ((-1.0, 0.55), (-0.72, 1.0), (0.72, 1.0), (1.0, 0.55))
    sides = 8
    vertices = [(half.x * scale * math.cos(2.0 * math.pi * step / sides), half.y * along,
                 half.z * scale * math.sin(2.0 * math.pi * step / sides))
                for along, scale in rings for step in range(sides)]
    faces = [(ring * sides + step, ring * sides + (step + 1) % sides,
              (ring + 1) * sides + (step + 1) % sides, (ring + 1) * sides + step)
             for ring in range(len(rings) - 1) for step in range(sides)]
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple(range((len(rings) - 1) * sides, len(rings) * sides)))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    return mesh


def _set_transform(obj, matrix, frame=None):
    obj.rotation_mode = "QUATERNION"
    obj.location = matrix.translation
    obj.rotation_quaternion = matrix.to_quaternion()
    if frame is not None:
        obj.keyframe_insert("location", frame=frame)
        obj.keyframe_insert("rotation_quaternion", frame=frame)


def _key_matrices(obj, frames, matrices, scale=True):
    """Key a helper object to one world matrix per frame in one bulk write (keyops, unowned: it is temporary)."""
    obj.rotation_mode = "QUATERNION"
    locations, rotations, scales = [], [], []
    last = None
    for matrix in matrices:
        location, rotation, size = matrix.decompose()
        if last is not None:
            rotation.make_compatible(last)
        last = rotation
        locations.append(location)
        rotations.append(rotation)
        scales.append(size)
    channels = [("location", locations, 3), ("rotation_quaternion", rotations, 4)]
    if scale:
        channels.append(("scale", scales, 3))
    writer = keyops.Writer(obj, None)
    for prop, values, width in channels:
        for index in range(width):
            writer.keys(prop, index, frames, [value[index] for value in values])
    writer.commit()


def _groups(*indices):
    return [index in indices for index in range(20)]


def _limit(joint, axis, lower, upper):
    setattr(joint, "use_limit_ang_" + axis, True)
    setattr(joint, "limit_ang_%s_lower" % axis, math.radians(lower))
    setattr(joint, "limit_ang_%s_upper" % axis, math.radians(upper))


def _bend_axis(part, parent, world, parent_world):
    """Hinge axis and bend in degrees of a knee or an elbow, for the given capsule matrices."""
    upper = (parent_world.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
    lower = (world.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
    # The rest pose always carries a slight bend (Rigify needs it for IK): it tells the hinge's direction.
    rest_upper = (parent.follows.bone.tail_local - parent.follows.bone.head_local).normalized()
    rest_lower = (part.follows.bone.tail_local - part.follows.bone.head_local).normalized()
    rest_axis = rest_upper.cross(rest_lower)
    if rest_axis.length > 0.01:
        local = part.follows.bone.matrix_local.to_3x3().inverted() @ rest_axis.normalized()
    else:
        local = Vector((1.0, 0.0, 0.0))
    axis = (world.to_3x3() @ local)
    axis = (axis - axis.dot(lower) * lower).normalized()
    bend = math.degrees(math.atan2(upper.cross(lower).dot(axis), upper.dot(lower)))
    return axis, bend


class _Session:
    """Everything a ragdoll run creates or changes, so it can all be put back.

    The physics runs in a scene of its own. The user's scene never gets a rigid body world,
    so one they already have is left alone, and deleting the temporary scene frees the
    physics engine's data in one go.
    """

    def __init__(self, context, scene, rig):
        self.context, self.scene, self.rig = context, scene, rig
        self.objects, self.meshes, self.collections = [], [], []
        self.lab = None
        self.hidden = []
        self.constraints = []
        self.stepping = None

    def open_lab(self, start, end):
        scene = self.scene
        lab = bpy.data.scenes.new("Animate Ragdoll Lab")
        self.lab = lab
        lab.render.fps, lab.render.fps_base = scene.render.fps, scene.render.fps_base
        lab.gravity, lab.use_gravity = scene.gravity, scene.use_gravity
        lab.frame_start, lab.frame_end = start, end
        with self.context.temp_override(scene=lab):
            bpy.ops.rigidbody.world_add()
        world = lab.rigidbody_world
        if world is None:
            raise RuntimeError("Blender did not make the physics world for the ragdoll")
        for attribute in ("collection", "constraints"):
            collection = bpy.data.collections.new("Animate Ragdoll World")
            self.collections.append(collection)
            setattr(world, attribute, collection)
        world.substeps_per_frame = substeps(scene)
        world.solver_iterations = _ITERATIONS
        world.point_cache.frame_start = start
        world.point_cache.frame_end = end
        return world

    def add_object(self, name, mesh=None, to_scene=None):
        obj = bpy.data.objects.new(name, mesh)
        if mesh is not None and mesh not in self.meshes:
            self.meshes.append(mesh)
        (to_scene or self.lab).collection.objects.link(obj)
        self.objects.append(obj)
        obj.hide_render = True
        return obj

    def hide_meshes(self, keep=()):
        """Only the bones (and the hit objects' motion) matter while the frames are stepped: every geometry object
        the rig does not need is hidden, other characters' meshes too (bake.stepping; review fix PERF-V1/ENG-08:
        only this character's meshes were hidden, a second WuWa body cost ~45 ms a frame). `keep`: the hit
        objects, whose motion and shape are read. Put back by close()."""
        from setup_wizard.kyoushvi import bake
        if self.stepping is None:
            self.stepping = bake.stepping(self.scene, [self.rig], keep=list(keep), restore_frame=False)
            self.stepping.__enter__()

    def close_lab(self):
        if self.lab is not None:
            bpy.data.scenes.remove(self.lab)
            self.lab = None

    def close(self):
        for bone, constraint in self.constraints:
            bone.constraints.remove(constraint)
        self.constraints = []
        for obj in self.hidden:
            obj.hide_viewport = False
        self.hidden = []
        if self.stepping is not None:
            stepping, self.stepping = self.stepping, None
            stepping.__exit__(None, None, None)
        self.close_lab()
        actions = []   # made for the helper objects' keys: nothing else uses them
        for obj in self.objects:
            data = obj.animation_data
            if data is not None and data.action is not None and data.action not in actions:
                actions.append(data.action)
            bpy.data.objects.remove(obj, do_unlink=True)
        for mesh in self.meshes:
            bpy.data.meshes.remove(mesh)
        for collection in self.collections:
            bpy.data.collections.remove(collection)
        for action in actions:
            if action.users == 0:
                bpy.data.actions.remove(action)
        self.objects, self.meshes, self.collections = [], [], []


def _switch_bones(rig):
    return [rig.pose.bones[base + side] for base in _SWITCH_BONES for side in (".L", ".R")
            if base + side in rig.pose.bones and "IK_FK" in rig.pose.bones[base + side]]


def _rotation_attr(bone):
    return _ROTATIONS.get(bone.rotation_mode, "rotation_euler")


def _spring(session, world, name, matrix, follower, leader, angular, linear, damping, knockout=None):
    """A spring 2 constraint pulling `follower` toward `leader` (rotation, and position when linear).

    `damping` is (angular, linear). With `knockout` the spring switches off from that frame on.
    """
    empty = session.add_object("KY Ragdoll Muscle " + name)
    _set_transform(empty, matrix)
    world.constraints.objects.link(empty)
    spring = empty.rigid_body_constraint
    spring.type = "GENERIC_SPRING"
    spring.spring_type = "SPRING2"
    spring.object1, spring.object2 = leader, follower
    spring.disable_collisions = True
    for axis in "xyz":
        setattr(spring, "use_spring_ang_" + axis, angular > 0.0)
        setattr(spring, "spring_stiffness_ang_" + axis, angular)
        setattr(spring, "spring_damping_ang_" + axis, damping[0])
        setattr(spring, "use_spring_" + axis, linear > 0.0)
        setattr(spring, "spring_stiffness_" + axis, linear)
        setattr(spring, "spring_damping_" + axis, damping[1])
    if knockout is not None:
        spring.enabled = True
        empty.keyframe_insert("rigid_body_constraint.enabled", frame=knockout - 1)
        spring.enabled = False
        empty.keyframe_insert("rigid_body_constraint.enabled", frame=knockout)
    return spring


def _simulate(session, rig, parts, before, start, end, stiffness, push, powered=None):
    """Run the physics. Returns ({part name: {frame: capsule world matrix}}, stretch, knockout frame or None).

    `powered` is None for a limp fall, or {"muscle", "root", "animated": {part: {frame: matrix}},
    "hits": [(mesh, {frame: matrix})]} for a powered ragdoll. A powered run is made twice when the
    body gets knocked out: the second run switches the muscles off from that frame on.
    """
    tracks, stretch = _run_lab(session, rig, parts, before, start, end, stiffness, push, powered)
    if not powered:
        return tracks, stretch, None
    knockout = _knockout_frame(tracks, powered, start, end)
    if knockout is not None:
        tracks, stretch = _run_lab(session, rig, parts, before, start, end, stiffness, push, powered, knockout)
    return tracks, stretch, knockout


def _knockout_frame(tracks, powered, start, end):
    reach = _KNOCKOUT_BASE + _KNOCKOUT_PER_SUPPORT * powered["root"]
    animated = powered["animated"]["pelvis"]
    for frame in range(start + 1, end + 1):
        if (tracks["pelvis"][frame].translation - animated[frame].translation).length > reach:
            return frame
    return None


def _run_lab(session, rig, parts, before, start, end, stiffness, push, powered, knockout=None):
    """One physics run in a fresh lab scene."""
    scene = session.scene
    looseness = 1.0 if powered else 1.0 - 0.8 * stiffness
    world = session.open_lab(start - _LEAD, end)
    lab = session.lab
    fps = timebase.fps(scene)
    torso = parts["pelvis"].control
    turned = torso.matrix.to_3x3() @ torso.bone.matrix_local.to_3x3().inverted()
    forward = rig.matrix_world.to_3x3() @ turned @ Vector((0.0, -1.0, 0.0))
    forward.z = 0.0
    forward = forward.normalized() if forward.length > 1e-6 else Vector((0.0, -1.0, 0.0))
    lowest = min((part.world @ Vector((x * part.half.x, y * part.half.y, z * part.half.z))).z
                 for part in parts.values() for x in (-1, 1) for y in (-1, 1) for z in (-1, 1))
    highest = max(part.world.translation.z for part in parts.values())
    floor_height = min(rig.matrix_world.translation.z, lowest - 0.002)
    # Push: the whole body arrives already tipping about the point under its hips. Turning it as one
    # piece keeps every joint in place, which shifting the parts separately would not.
    hips = parts["pelvis"].world.translation
    pivot = Vector((hips.x, hips.y, floor_height))
    tip_axis = Vector((0.0, 0.0, 1.0)).cross(forward)
    spin = push / max(highest - floor_height, 0.1)

    def tipped(lead):
        return (Matrix.Translation(pivot) @ Matrix.Rotation(-spin * lead / fps, 4, tip_axis)
                @ Matrix.Translation(-pivot))

    # The physics engine builds the joints on the first cached frame, so they are laid out for the
    # pose the capsules have then, not for the start frame (doing the latter pulled knees 18 cm apart).
    built = {}
    for name, part in parts.items():
        body = session.add_object("KY Ragdoll " + name, _capsule_mesh("KY Ragdoll " + name, part.half))
        world.collection.objects.link(body)
        part.body = body
        offset = (rig.matrix_world @ part.follows.matrix).inverted() @ part.world
        for lead in range(_LEAD, 0, -1):
            previous = tipped(lead) @ before[lead][name] @ offset
            built.setdefault(name, previous)
            _set_transform(body, previous, frame=start - lead)
        _set_transform(body, part.world, frame=start)
        settings = body.rigid_body
        settings.type = "ACTIVE"
        settings.collision_shape = "CONVEX_HULL"
        settings.mass = part.mass
        settings.friction = _FRICTION
        settings.restitution = 0.0
        settings.use_margin = True
        settings.collision_margin = 0.002
        settings.linear_damping = 0.04
        settings.angular_damping = 0.1 if powered else 0.1 + 0.6 * stiffness
        settings.collision_collections = _groups(part.group)
        settings.kinematic = True
        body.keyframe_insert("rigid_body.kinematic", frame=start)
        settings.kinematic = False
        body.keyframe_insert("rigid_body.kinematic", frame=start + 1)

    floor_mesh = bpy.data.meshes.new("KY Ragdoll Floor")
    size = 30.0
    floor_mesh.from_pydata([(x * size, y * size, z * 0.5) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [],
                           [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    floor_mesh.update()
    floor = session.add_object("KY Ragdoll Floor", floor_mesh)
    floor.location = (rig.matrix_world.translation.x, rig.matrix_world.translation.y, floor_height - 0.5)
    world.collection.objects.link(floor)
    floor.rigid_body.type = "PASSIVE"
    floor.rigid_body.collision_shape = "BOX"
    floor.rigid_body.friction = _FRICTION
    floor.rigid_body.collision_collections = _groups(0, 1, 2)

    anchors = []

    def joint_between(part, parent, matrix):
        anchors.append((part.name, part.body, built[part.name].inverted() @ matrix.translation,
                        parent.body, built[parent.name].inverted() @ matrix.translation))
        empty = session.add_object("KY Ragdoll Joint " + part.name)
        _set_transform(empty, matrix)
        world.constraints.objects.link(empty)
        joint = empty.rigid_body_constraint
        joint.type = "GENERIC"
        joint.object1, joint.object2 = parent.body, part.body
        joint.disable_collisions = True
        joint.use_override_solver_iterations = True
        joint.solver_iterations = _ITERATIONS
        for axis in "xyz":
            setattr(joint, "use_limit_lin_" + axis, True)
            setattr(joint, "limit_lin_%s_lower" % axis, 0.0)
            setattr(joint, "limit_lin_%s_upper" % axis, 0.0)
        return joint

    def at_build(part, point):
        """A point given for the start frame, moved to where the part's capsule is when joints are built."""
        return built[part.name] @ (part.world.inverted() @ point)

    for anchor_name, parent_name in (("chest", "pelvis"), ("head", "chest")):
        frame = built[anchor_name].copy()
        frame.translation = at_build(parts[anchor_name], rig.matrix_world @ parts[anchor_name].control.head)
        joint = joint_between(parts[anchor_name], parts[parent_name], frame)
        for axis, degrees in zip("xyz", _BALL_LIMITS[anchor_name]):
            _limit(joint, axis, -degrees * looseness, degrees * looseness)
    for side in (".L", ".R"):
        for base, parent_base, _radius, _mass in _LIMB_PARTS:
            part = parts.get(base + side)
            parent = parts.get(parent_base + side) or parts.get(parent_base)
            if part is None or parent is None:
                continue
            anchor = at_build(part, rig.matrix_world @ part.follows.head)
            if base in _HINGES:
                axis, bend = _bend_axis(part, parent, built[part.name], built[parent.name])
                lower = (built[part.name].to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
                joint = joint_between(part, parent, _frame(axis, lower, anchor))
                # Bullet measures the angle the other way round: folding further is negative.
                _limit(joint, "x", -max(_BEND_LIMIT * looseness - bend, 4.0), bend + 4.0)
                _limit(joint, "y", -_HINGE_SLACK, _HINGE_SLACK)
                _limit(joint, "z", -_HINGE_SLACK, _HINGE_SLACK)
            else:
                frame = built[part.name].copy()
                frame.translation = anchor
                joint = joint_between(part, parent, frame)
                for axis, degrees in zip("xyz", _BALL_LIMITS[base]):
                    _limit(joint, axis, -degrees * looseness, degrees * looseness)

    if powered:
        _add_muscles(session, world, parts, built, start, end, tipped, powered, knockout)

    tracks = {name: {} for name in parts}
    stretch = {"gap": 0.0, "joint": "", "frame": start}
    lab.frame_set(start - _LEAD)
    for frame in range(start - _LEAD + 1, end + 1):
        lab.frame_set(frame)
        if frame < start:
            continue
        depsgraph = lab.view_layers[0].depsgraph
        for name, part in parts.items():
            tracks[name][frame] = part.body.evaluated_get(depsgraph).matrix_world.copy()
        for name, body, local, parent_body, parent_local in anchors:
            gap = (body.evaluated_get(depsgraph).matrix_world @ local
                   - parent_body.evaluated_get(depsgraph).matrix_world @ parent_local).length
            if gap > stretch["gap"]:
                stretch.update(gap=gap, joint=name, frame=frame)
    session.close_lab()
    return tracks, stretch


def _add_muscles(session, world, parts, built, start, end, tipped, powered, knockout=None):
    """Powered mode: kinematic copies that follow the animation, springs to them, and the hit objects."""
    target_mesh = bpy.data.meshes.new("KY Ragdoll Target")
    target_mesh.from_pydata([(x * 0.01, y * 0.01, z * 0.01) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)],
                            [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    session.meshes.append(target_mesh)
    total_mass = sum(part.mass for part in parts.values())
    step = 1.0 / MUSCLE_RATE   # the springs are tuned at this step, whatever step the physics runs
    animated = powered["animated"]
    frames = list(range(start - _LEAD, end + 1))
    for name, part in parts.items():
        target = session.add_object("KY Ragdoll Target " + name, target_mesh)
        world.collection.objects.link(target)
        # Before the start the bodies arrive tipped by Push; their targets too, so the springs
        # are built at rest and only start pulling once the ragdoll begins.
        _key_matrices(target, frames, [tipped(start - frame) @ animated[name][frame] if frame < start
                                       else animated[name][frame] for frame in frames])
        settings = target.rigid_body
        settings.type = "PASSIVE"
        settings.kinematic = True
        settings.collision_shape = "BOX"
        settings.collision_collections = _groups(_TARGET_GROUP)
        # Inertia of the capsule across its length: what an angular spring has to turn.
        inertia = part.mass * ((2.0 * part.half.y) ** 2 + 3.0 * max(part.half.x, part.half.z) ** 2) / 12.0
        strength = powered["muscle"] + (powered["root"] if name == "pelvis" else 0.0)
        angular = strength * _MUSCLE_SHARE * inertia / step ** 2
        angular_damping = min(2.0 * _DAMPING_RATIO * math.sqrt(angular * inertia), 0.8 * inertia / step)
        linear = _ROOT_LIN * powered["root"] * total_mass if name == "pelvis" else 0.0
        linear_damping = min(2.0 * _DAMPING_RATIO * math.sqrt(linear * total_mass), 0.8 * part.mass / step)
        _spring(session, world, name, built[name], part.body, target, angular, linear,
                (angular_damping, linear_damping), knockout)
    for index, (mesh, matrices) in enumerate(powered["hits"]):
        hit = session.add_object("KY Ragdoll Hit %d" % index, mesh)
        world.collection.objects.link(hit)
        _key_matrices(hit, frames, [matrices[frame] for frame in frames])
        settings = hit.rigid_body
        settings.type = "PASSIVE"
        settings.kinematic = True
        settings.collision_shape = "MESH"
        settings.friction = _FRICTION
        settings.collision_collections = _groups(0, 1, 2)


def hit_objects(scene, rig):
    """Objects of the hit collection that can collide (the character itself never counts)."""
    collection = bpy.data.collections.get(HIT_COLLECTION)
    if collection is None:
        return []
    own = set(pm.character_meshes(scene, [rig])) | {rig}
    return [obj for obj in collection.all_objects
            if obj.type in _HIT_TYPES and obj not in own and obj.name in scene.objects]


# ---------------------------------------------------------------- reading and writing the rig's channels
def _set_value(rig, path, index, value):
    """Give a channel its value back. False when its bone or property is gone."""
    bone_name, rest = keyops.split_bone_path(path)
    holder = rig.pose.bones.get(bone_name) if bone_name is not None else rig
    if holder is None:
        return False
    if rest.startswith('["') and rest.endswith('"]'):
        key = keyops.unescape_identifier(rest[2:-2])
        if key not in holder:
            return False
        holder[key] = value
        return True
    attr = rest.lstrip(".")
    if not hasattr(holder, attr):
        return False
    values = getattr(holder, attr)
    values[index] = value
    return True


def _pose_of(control):
    """A control's own channels now: {"mode", "rotation" (in its own rotation mode), "location"}."""
    return {"mode": control.rotation_mode, "rotation": tuple(getattr(control, _rotation_attr(control))),
            "location": tuple(control.location)}


def _rotation_samples(mode, first, bases):
    """Values of a control's rotation channel in its own mode, one per basis matrix, continuous from `first`."""
    values = []
    if mode in ("QUATERNION", "AXIS_ANGLE"):
        if mode == "QUATERNION":
            last = Quaternion(first)
        else:
            axis = Vector(first[1:])
            last = Quaternion(axis.normalized(), first[0]) if axis.length > 1e-9 else Quaternion()
        for basis in bases:
            rotation = basis.to_quaternion()
            rotation.make_compatible(last)
            last = rotation
            if mode == "QUATERNION":
                values.append(tuple(rotation))
            else:
                axis, angle = rotation.to_axis_angle()
                values.append((angle, axis.x, axis.y, axis.z))
        return values
    last = Euler(first, mode)
    for basis in bases:
        rotation = basis.to_3x3().normalized().to_euler(mode, last)
        last = rotation
        values.append(tuple(rotation))
    return values


def _held_curves(rig):
    """F-curves of the transform channels of the controls a limp fall holds still."""
    names = [name for name in _HELD_CONTROLS if name in rig.pose.bones]
    if not names:
        return []
    matches = keyops.transform_matcher(names)
    return [curve for curve in keyops.fcurves(rig) if matches(curve.data_path)]


def _hold_still(rig, start, end):
    """Limp, or knocked out: the held controls keep their value at `start` until `end`, so no old motion plays
    on top of the fall. Their own keys in these frames are moved aside by the ledger and come back on Clear.
    Returns how many curves are held."""
    curves = _held_curves(rig)
    if not curves:
        return 0
    writer = keyops.Writer(rig, FEATURE)
    for curve in curves:
        value = curve.evaluate(start)
        writer.keys(curve.data_path, curve.array_index, [start, end], [value, value], interpolation="CONSTANT",
                    displace=(start, end))
    writer.commit()
    return len(curves)


def _write(rig, parts, first, records, switches, start, end, powered, knockout):
    """Write the ragdoll's keys in one batch, owned by FEATURE. Returns (Written, statics).

    `first` is each control's pose on the frame before the start and `switches` [(bone, IK/FK value there)]:
    a channel without a curve has that value on every frame, so it is the value Clear gives back."""
    frames = [float(start - 1)] + [float(frame) for frame, _location, _basis in records["pelvis"]]
    statics = []   # channels that had no curve: Clear gives them this value back

    def note_static(path, index, value):
        if keyops.find_fcurve(rig, path, index) is None:
            statics.append([path, index, float(value)])

    writer = keyops.Writer(rig, FEATURE)
    for name, part in parts.items():
        control, pose = part.control, first[name]
        if control.rotation_mode != pose["mode"]:
            raise RuntimeError("The rotation mode of %s changed while the ragdoll was made" % control.name)
        bases = [basis for _frame, _location, basis in records[name]]
        path = control.path_from_id(_rotation_attr(control))
        values = [pose["rotation"]] + _rotation_samples(pose["mode"], pose["rotation"], bases)
        for index in range(len(values[0])):
            note_static(path, index, pose["rotation"][index])
            writer.keys(path, index, frames, [value[index] for value in values], displace=(start - 1, end))
        if part.keys_location:
            path = control.path_from_id("location")
            values = [pose["location"]] + [tuple(location) for _frame, location, _basis in records[name]]
            for index in range(3):
                note_static(path, index, pose["location"][index])
                writer.keys(path, index, frames, [value[index] for value in values], displace=(start - 1, end))
    for bone, earlier in switches:
        path = bone.path_from_id() + _SWITCH
        note_static(path, 0, earlier)
        if powered and knockout is None:
            # The animation goes on after the ragdoll: FK for it, then the setting from before again.
            writer.hold(path, 1.0, start, end)
        else:
            # After a limp fall or a knockout the character stays down: the limbs stay FK until the user's own
            # next switch key after the ragdoll.
            writer.keys(path, 0, [start - 1, start], [earlier, 1.0], interpolation="CONSTANT",
                        displace=(start - 1, end + 1))
    return writer.commit(), statics


def _lone_keys(rig):
    """{(path, index): [frame, value, handle_left, handle_right, left type, right type]} of curves with one key.

    Blender does not recompute the handles of a curve's only key: once the ragdoll's keys were its neighbours
    they keep the length Blender gave them then (measured: a walk's IK/FK key went from 1 to 9.7 frames), so
    Clear gives these back."""
    lone = {}
    for curve in keyops.fcurves(rig):
        if len(curve.keyframe_points) == 1:
            point = curve.keyframe_points[0]
            lone[(curve.data_path, curve.array_index)] = [
                float(point.co.x), float(point.co.y), list(point.handle_left), list(point.handle_right),
                point.handle_left_type, point.handle_right_type]
    return lone


def _give_back_handles(rig, lone):
    """Put back the handles of keys that are alone on their curve again, as they were before Make. Returns how
    many keys got them back."""
    count = 0
    for path, index, frame, value, left, right, left_type, right_type in lone:
        curve = keyops.find_fcurve(rig, path, index)
        if curve is None or len(curve.keyframe_points) != 1:
            continue
        point = curve.keyframe_points[0]
        if (abs(point.co.x - frame) > 1e-6 or abs(point.co.y - value) > 1e-9
                or (point.handle_left_type, point.handle_right_type) != (left_type, right_type)):
            continue   # the user changed this key since: it is theirs now
        if list(point.handle_left) != left or list(point.handle_right) != right:
            point.handle_left, point.handle_right = left, right
            count += 1
    return count


def _load_record(rig):
    text = rig.get(_RECORD)
    if text is None:
        return None
    try:
        data = json.loads(text)
    except ValueError as error:
        raise RagdollError("The ragdoll record on %s is damaged (%s). Press Ctrl+Z, or delete the ragdoll's "
                           "keys by hand" % (rig.name, error)) from error
    if not isinstance(data, dict) or int(data.get("schema", 0)) > _SCHEMA:
        raise RagdollError("The ragdoll on %s was made by a newer Animate: clear it there" % rig.name)
    return data


def has_ragdoll(rig):
    """Whether the rig carries a ragdoll (made by this Animate or an older one)."""
    return rig is not None and (_TAG_START in rig or _RECORD in rig or FEATURE in keyops.features(rig))


def clear(rig):
    """Take the ragdoll out: its keys go, the keys it covered come back, and channels it keyed for the first time
    get their old value back. Returns Cleared(removed, restored, legacy)."""
    record = _load_record(rig)
    owned = FEATURE in keyops.features(rig)
    if record is None and not owned:
        if _TAG_START in rig:
            return _clear_legacy(rig)
        return Cleared(0, 0, False)
    done = keyops.clear_owned(rig, FEATURE) if owned else None
    restored = done.restored if done is not None else 0
    for path, index, value in (record or {}).get("statics", ()):
        if keyops.find_fcurve(rig, path, index) is None and _set_value(rig, path, index, value):
            restored += 1
    _give_back_handles(rig, (record or {}).get("lone", ()))
    for key in (_RECORD, _TAG_START, _TAG_END):
        if key in rig:
            del rig[key]
    return Cleared(done.removed if done is not None else 0, restored, False)


def clear_ragdoll(rig):
    """Remove the ragdoll and give back what it covered. Returns how many of its keys were removed."""
    return clear(rig).removed


def _clear_legacy(rig):
    """A ragdoll made before the key ledger (Animate 0.9.0 and older): its keys are removed as they always were.
    The keys it replaced in its frames were deleted back then, so they cannot come back; the two CONSTANT holds it
    left on the hips, neck, shoulders and spine are removed, so those controls move again."""
    start, end = int(rig[_TAG_START]), int(rig[_TAG_END])
    paths = set()
    for bone in rig.pose.bones:
        if bone.get(_TAG_START):
            prefix = bone.path_from_id()
            paths.update((prefix + ".rotation_quaternion", prefix + ".location"))
            del bone[_TAG_START]
    switches = {bone.path_from_id() + _SWITCH for bone in _switch_bones(rig)}
    held = {(curve.data_path, curve.array_index) for curve in _held_curves(rig)}
    removed = 0
    for curve in keyops.fcurves(rig):
        if curve.data_path in paths:
            # The keys on the frame before the start hold the pose from before the ragdoll: they stay.
            removed += keyops.remove_keys(curve, frame_range=(start, end))
        elif curve.data_path in switches:
            removed += keyops.remove_keys(curve, frame_range=(start, end + 1))
        elif (curve.data_path, curve.array_index) in held:
            points = {round(point.co.x): point for point in curve.keyframe_points
                      if abs(point.co.x - start) < 1e-3 or abs(point.co.x - end) < 1e-3}
            pair = [points.get(start), points.get(end)]
            if all(pair) and all(point.interpolation == "CONSTANT" for point in pair) \
                    and abs(pair[0].co.y - pair[1].co.y) < 1e-6:
                removed += keyops.remove_keys(curve, frames=[start, end])
    del rig[_TAG_START]
    del rig[_TAG_END]
    return Cleared(removed, 0, True)


# ---------------------------------------------------------------- making it
def make_ragdoll(context, rig, start, length=72, stiffness=0.3, push=0.0, mode="LIMP", muscle=0.5,
                 root_support=1.0, hit_objects=None):
    """Simulate from `start` for `length` frames and key it on the rig's controls.

    LIMP: the character goes limp and falls. POWERED: it keeps playing its animation with spring
    muscles and root support, and is shoved by `hit_objects` (objects with keyframed motion).
    Every key goes through the key ledger as FEATURE, so clear() gives back what the ragdoll covered.
    """
    scene = context.scene
    start, end = int(start), int(start) + max(2, int(length))
    stiffness = min(max(stiffness, 0.0), 1.0)
    if mode not in MODES:
        raise RagdollError("Unknown ragdoll mode: %s" % mode)
    clear(rig)   # Make again replaces the ragdoll: the simulation must see the animation without it
    try:
        return _make(context, scene, rig, start, end, stiffness, push, mode, muscle, root_support, hit_objects)
    except Exception as error:
        # Holds may already be written (they go in before the pose is read back): nothing of a failed ragdoll
        # stays. The error itself goes on to the caller (the operator's transaction logs it). A damaged key
        # record (KeyOpsError) stopped keyops before it changed a key, so there is nothing to take out.
        if not isinstance(error, keyops.KeyOpsError) and FEATURE in keyops.features(rig):
            keyops.clear_owned(rig, FEATURE)
        raise


def _make(context, scene, rig, start, end, stiffness, push, mode, muscle, root_support, hit_objects):
    """make_ragdoll after its checks and the Clear of an older ragdoll. Returns the facts."""
    powered = mode == "POWERED"
    session = _Session(context, scene, rig)
    records = {}
    held = 0
    lone = _lone_keys(rig)
    try:
        session.hide_meshes(keep=hit_objects or ())
        # ---- the frames before: where every part comes from (its speed carries over) ----
        before = {}
        for lead in range(_LEAD, 0, -1):
            scene.frame_set(start - lead)
            parts = _parts(rig)
            before[lead] = {name: (rig.matrix_world @ part.follows.matrix).copy() for name, part in parts.items()}
        # The frame before the start: the pose the result starts from, and the IK/FK setting there.
        first = {name: _pose_of(part.control) for name, part in parts.items()}
        switches = []
        for bone in _switch_bones(rig):
            curve = keyops.find_fcurve(rig, bone.path_from_id() + _SWITCH)
            switches.append((bone, float(curve.evaluate(start - 1)) if curve is not None else float(bone["IK_FK"])))

        # ---- the start frame: measure the body, then let it fall in the lab ----
        scene.frame_set(start)
        parts = _parts(rig)
        powered_data = None
        if powered:
            powered_data = _sample_animation(scene, rig, parts, start, end, hit_objects or [], session)
            powered_data.update(muscle=max(muscle, 0.0), root=max(root_support, 0.0))
            scene.frame_set(start)
        goals = {}
        for name, part in parts.items():
            # Where the control must be for its bone to sit inside the capsule, seen from the capsule.
            wanted = rig.matrix_world @ part.target.matrix
            if part.target is not part.control:
                wanted = wanted @ (part.target.bone.matrix_local.inverted() @ part.control.bone.matrix_local)
            goals[name] = part.world.inverted() @ wanted
        tracks, stretch, knockout = _simulate(session, rig, parts, before, start, end, stiffness, push,
                                              powered_data)
        if powered and knockout is None:
            _blend_out(tracks, powered_data["animated"], end, min(blend_frames(scene), end - start))
        if not powered or knockout is not None:
            # Held first, so the controls the parts hang from (neck, shoulders) are where they stay while the
            # parts' own pose is read back below.
            held = _hold_still(rig, start, end)

        # ---- each control follows an empty that replays its capsule; read its own pose back ----
        frames = list(range(start, end + 1))
        for name, part in parts.items():
            goal = session.add_object("KY Ragdoll Goal " + name, to_scene=scene)
            _key_matrices(goal, frames, [tracks[name][frame] @ goals[name] for frame in frames], scale=False)
            kinds = ("COPY_LOCATION", "COPY_ROTATION") if part.keys_location else ("COPY_ROTATION",)
            for kind in kinds:
                constraint = part.control.constraints.new(kind)
                constraint.name = CONSTRAINT_NAME
                constraint.target = goal
                constraint.owner_space = constraint.target_space = "WORLD"
                session.constraints.append((part.control, constraint))
        for frame in frames:
            scene.frame_set(frame)
            for name, part in parts.items():
                basis = rig.convert_space(pose_bone=part.control, matrix=part.control.matrix,
                                          from_space="POSE", to_space="LOCAL")
                records.setdefault(name, []).append((frame, basis.translation.copy(), basis.copy()))
    finally:
        session.close()

    # ---- write the keyframes (one batch) ----
    written, statics = _write(rig, parts, first, records, switches, start, end, powered, knockout)
    if not keyops.keeps_every_frame(scene):   # D-5: only the keys the fall needs (Q-06); the ledger stays
        keyops.thin_owned(rig, FEATURE, frame_range=(start - 1, end))
    touched = {(item.data_path, item.index) for item in keyops.owned(rig, FEATURE)}
    lone = [[path, index] + saved for (path, index), saved in sorted(lone.items()) if (path, index) in touched]
    rig[_RECORD] = json.dumps({"schema": _SCHEMA, "start": start, "end": end, "mode": mode, "knockout": knockout,
                               "statics": statics, "lone": lone}, sort_keys=True)
    rig[_TAG_START], rig[_TAG_END] = start, end
    scene.frame_set(start)
    return {"start": start, "end": end, "parts": sorted(parts), "switched": [bone.name for bone, _value in switches],
            "stretch": stretch, "mode": mode, "knockout": knockout, "keys": written.keys,
            "moved": written.displaced, "held": held, "substeps": substeps(scene),
            "step": timebase.physics_step(scene, substeps(scene)),
            "blend_frames": min(blend_frames(scene), end - start) if powered and knockout is None else 0}


def _blend_out(tracks, animated, end, frames):
    """Ease the last `frames` frames of the simulation into the animation (smoothstep)."""
    for frame in range(end - frames + 1, end + 1):
        share = (frame - (end - frames)) / frames
        weight = share * share * (3.0 - 2.0 * share)
        for name, track in tracks.items():
            simulated, wanted = track[frame], animated[name][frame]
            rotation = simulated.to_quaternion().slerp(wanted.to_quaternion(), weight)
            matrix = rotation.to_matrix().to_4x4()
            matrix.translation = simulated.translation.lerp(wanted.translation, weight)
            track[frame] = matrix


def _sample_animation(scene, rig, parts, start, end, objects, session):
    """Where each capsule and each hit object is on every frame, from the animation as it is."""
    offsets = {name: (rig.matrix_world @ part.follows.matrix).inverted() @ part.world for name, part in parts.items()}
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hits = []
    for obj in objects:
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph))
        mesh.name = "KY Ragdoll Hit Shape"
        session.meshes.append(mesh)
        hits.append((obj, mesh, {}))
    animated = {name: {} for name in parts}
    for frame in range(start - _LEAD, end + 1):
        scene.frame_set(frame)
        for name, part in parts.items():
            animated[name][frame] = rig.matrix_world @ part.follows.matrix @ offsets[name]
        for obj, _mesh, matrices in hits:
            matrices[frame] = obj.matrix_world.copy()
    return {"animated": animated, "hits": [(mesh, matrices) for _obj, mesh, matrices in hits]}


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_OT_MakeRagdoll(character.RigOperator, Operator):
    bl_idname = "kyoushvi.make_ragdoll"
    bl_label = "Make Ragdoll"
    bl_description = (
        "From the current frame on, run physics on the character and save it as normal keyframes. "
        "Limp: the character falls like a rag doll. Powered: it keeps playing its animation with "
        "muscles, gets shoved by the hit objects and recovers. Click again to replace it. "
        "Clear brings your own animation back"
    )
    bl_options = {"REGISTER", "UNDO"}

    @registry.after_make(registry.RAGDOLL)
    @character.transaction
    def execute(self, context):
        rig = find_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        scene = context.scene
        try:
            facts = make_ragdoll(context, rig, scene.frame_current, scene.ky_ragdoll_length,
                                 scene.ky_ragdoll_stiffness, scene.ky_ragdoll_push, mode=scene.ky_ragdoll_mode,
                                 muscle=scene.ky_ragdoll_muscle, root_support=scene.ky_ragdoll_root_support,
                                 hit_objects=hit_objects(scene, rig))
        except RagdollError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        if scene.frame_end < facts["end"]:
            scene.frame_end = facts["end"]
        if facts.get("knockout") is not None:
            self.report({"WARNING"}, "Knocked down at frame %d. The character stays down until frame %d; after "
                        "that your animation plays again, so set Length to reach the end of the shot"
                        % (facts["knockout"], facts["end"]))
        else:
            self.report({"INFO"}, "Ragdoll (%s) written on frames %d-%d" % (
                facts["mode"].title(), facts["start"], facts["end"]))
        return {"FINISHED"}


class KYOUSHVI_OT_AddHitObjects(Operator):
    bl_idname = "kyoushvi.add_hit_objects"
    bl_label = "Add Selected"
    bl_description = (
        "Use the selected objects (for example a hammer you animated, a wall or a box) as things that "
        "push the character in a Powered ragdoll. The objects themselves are not changed"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        rig = find_rig(context)
        own = set(pm.character_meshes(context.scene, [rig])) | {rig} if rig else set()
        chosen = [obj for obj in context.selected_objects if obj.type in _HIT_TYPES and obj not in own]
        if not chosen:
            self.report({"WARNING"}, "Select one or more objects (not the character) first")
            return {"CANCELLED"}
        collection = bpy.data.collections.get(HIT_COLLECTION) or bpy.data.collections.new(HIT_COLLECTION)
        for obj in chosen:
            if obj.name not in collection.objects:
                collection.objects.link(obj)
        self.report({"INFO"}, "%d hit object(s): %s" % (len(collection.objects), ", ".join(o.name for o in chosen)))
        return {"FINISHED"}


class KYOUSHVI_OT_ClearHitObjects(Operator):
    bl_idname = "kyoushvi.clear_hit_objects"
    bl_label = "Clear Hit Objects"
    bl_description = "Stop using any object as a hit object. The objects themselves stay in the scene"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        collection = bpy.data.collections.get(HIT_COLLECTION)
        if collection is None or not collection.objects:
            self.report({"WARNING"}, "There are no hit objects")
            return {"CANCELLED"}
        for obj in list(collection.objects):
            collection.objects.unlink(obj)
        self.report({"INFO"}, "Hit objects cleared")
        return {"FINISHED"}


class KYOUSHVI_OT_ClearRagdoll(character.RigOperator, Operator):
    bl_idname = "kyoushvi.clear_ragdoll"
    bl_label = "Clear Ragdoll"
    bl_description = ("Delete the keyframes the ragdoll wrote and bring back the animation it covered "
                      "(your walk, dance or own keys in those frames, and the IK/FK switches)")
    bl_options = {"REGISTER", "UNDO"}

    @registry.after_clear(registry.RAGDOLL)
    @character.transaction
    def execute(self, context):
        rig = find_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        try:
            done = clear(rig)
        except RagdollError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        if not done.removed and not done.restored:
            self.report({"WARNING"}, "This character has no ragdoll to clear")
            return {"CANCELLED"}
        context.scene.frame_set(context.scene.frame_current)
        if done.legacy:
            self.report({"INFO"}, "%d ragdoll keyframes removed. This ragdoll was made by an older Animate, so the "
                        "keys it replaced cannot come back (Ctrl+Z can)" % done.removed)
        else:
            self.report({"INFO"}, "%d ragdoll keyframes removed, %d of your keys and settings back"
                        % (done.removed, done.restored))
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_MakeRagdoll, KYOUSHVI_OT_ClearRagdoll, KYOUSHVI_OT_AddHitObjects,
            KYOUSHVI_OT_ClearHitObjects)
_SCENE_PROPERTIES = {
    "ky_ragdoll_mode": bpy.props.EnumProperty(
        name="Mode", default="LIMP", description="How the body behaves under physics",
        items=[("LIMP", "Limp", "The character goes limp and falls, like a rag doll"),
               ("POWERED", "Powered", "The character keeps its animation with muscles, gets shoved by the "
                                      "hit objects and recovers")]),
    "ky_ragdoll_muscle": bpy.props.FloatProperty(
        name="Muscle", default=0.5, min=0.0, max=2.0,
        description="How strongly each body part holds its animated pose. Low is floppy, high is firm"),
    "ky_ragdoll_root_support": bpy.props.FloatProperty(
        name="Root Support", default=1.0, min=0.0, max=2.0,
        description="How strongly the hips are held where the animation puts them. "
                    "0 lets a hard hit knock the character down, 1 keeps it standing, 2 is very firm"),
    "ky_ragdoll_length": bpy.props.IntProperty(
        name="Length", default=72, min=10, max=600, description="How many frames of physics to make"),
    "ky_ragdoll_stiffness": bpy.props.FloatProperty(
        name="Stiffness", default=0.3, min=0.0, max=1.0,
        description="0 is limp like a rag doll, 1 keeps the body almost rigid"),
    "ky_ragdoll_push": bpy.props.FloatProperty(
        name="Push", default=0.0, min=-5.0, max=5.0,
        description="Shove on the upper body as physics starts, in metres per second. "
                    "Positive pushes the character forward, negative backward"),
}


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
