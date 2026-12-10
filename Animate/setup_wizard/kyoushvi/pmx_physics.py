# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-08: Make Spring with the PMX modeler's own physics, simulated in Bullet (3 Dec 2026).

Kyoushvi: "aku mau pakai limit distance, assign physics dari MMR agar hasil yang digunakan bagus". MikuMikuRig's
Assign Physics simulates the rigid bodies and joints the PMX author made (capsules that cover the shoulders and back,
joint angle limits per strand) in Blender's Bullet world. This module does the same with its own code (MMR has no
licence: concept only, CLAUDE.md code rule 7) and bakes the result into the spring layer of sway_spring, so Clear
Spring, Update and Breeze work on it as on Animate's own spring:

- load: the character's PMX (rig["setup_wizard_pmx"], written by mmd_rig.import_pmx) is imported again by mmd_tools
  with only its armature and physics, into a collection of its own. Every rigid body and joint is moved from that
  armature to the rig, bone by bone (rig x rig bone rest x PMX bone rest^-1: the rig's bones carry PMX names renamed by
  mmd_tools, matched through the PMX armature's Japanese names, else by head and tail). The PMX armature goes.
- static bodies (type 0) are kinematic and parented to their bone; the body bones the setup renamed to DEF-* are
  found as the deform bone nearest to the body's centre. Dynamic bodies (types 1 and 2) are simulated.
- collisions, as MMR's Assign Physics does them (its code, and the file of Kyoushvi's friend, "kakay 5.2 babam":
  W-08 round 2, 3 Dec 2026): every body is in the same collision collection, no joint lets its two bodies collide,
  and every pair the PMX masks apart (either's group in the other's mask) that is near the other at rest gets a
  non-collision constraint (plan_apart; about 20,000 on Kay). Masked pairs far apart collide, as in MMR. The first
  round coloured the bodies into the 20 collections instead (a few hundred constraints), but two dynamic bodies of
  different colours never collided: Yvonne's long hair went through her back (35,000 point-frames more than 1 cm
  inside it during a walk; the friend's MMR file: none).
- start: every body and joint is put where its bone is at the first frame of a pre-roll (PREROLL_SECONDS before the
  bake), like MMR moving the joints to the current pose, and Bullet runs from there. W-10: when the animation holds
  one pose through the pre-roll (Make Walk's lead-in key), the body glides from it to the first frame's pose
  (GLIDE_SECONDS) and the strands settle there, damped (SETTLE_DAMPING): no jerk on the first frame (_held).
- each frame, each baked bone's rotation is worked out from its body (no constraint on the rig): the body's rotation
  times the body-to-bone offset at rest, in the bone's parent frame. sway_spring.write_layer keys it.
- then the Limit Distance the friend set by hand on three bones (hair_R_c_04..06 kept from 肩.R), on every baked bone
  near the face (_Keep): a bone whose tail, middle or mesh comes closer to the face than Animate's spring lets its own
  strands is turned about its head until it keeps that gap. The face only (the rest of the body is the PMX author's
  colliders), and the face itself: sway_spring.head_shell(face_only=True), as a PMX face hangs on helper bones under
  the head. Kyoushvi, 3 Dec 2026, Yvonne frame 52: "seperti ini masih tembus kewajah"; "kata temanku untuk mengatasi
  itu diberi limit distance". W-10: a soft zone inside each gap (SOFT, soft_gap), the rest reading where the face
  map is unsure (REST), no turn that pays too little (STEEP, Damped Tracking only), aimed by the hard gaps (AIM_HARD).
- everything made here is removed afterwards, also on Esc or an error; the scene's rigid body world is put back as it
  was (or removed again).
"""

import math
import os
import time

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

from setup_wizard.kyoushvi import bake, jobs, spring_solver

COLLECTION = "Animate PMX Physics"
PMX_SCALE = 0.08            # as mmd_rig.import_pmx
PREROLL_SECONDS = 1.0       # Bullet runs this long before the first baked frame, the body held there
STEP_RATE = 300             # Bullet steps per second (substeps per frame = this / fps)
GLIDE_SECONDS = 0.5         # W-10: a held pre-roll moves the body from the pose it holds to the first frame's this long
SETTLE_DAMPING = 0.9999     # W-10: the bodies Bullet moves are damped at least this much through a held pre-roll
SOLVER_ITERATIONS = 20
MARGIN = 1e-6               # collision margin (MMR and mmd_tools: 1e-6)
NEAR_SCALE = 1.5            # two bodies are near when their centres are closer than this x their mean size (MMR)
SLOTS = 20                  # Bullet collision collections (all bodies are in the first; W-09: with Collide with
#                             Body off the static ones, the body, are in the second)
_MATCH = 0.002              # metres: a rig bone is the PMX bone when head and tail are this close
# A joint whose angle limits are all within this (and which cannot slide) holds its body still: Kay's tail is 25 such
# bodies, a stiff stick in MMD, straight out behind her. Kyoushvi wants the tail to hang and swing (W-04), so a tail
# held that way is not simulated: it follows its bone, collides with nothing (it held the jacket up like a shelf), and
# Animate's spring moves its bone instead.
LOCKED = math.radians(1.0)


def pmx_path(rig):
    path = rig.get("setup_wizard_pmx") if rig is not None else None
    return path if isinstance(path, str) and os.path.isfile(path) else None


def mmd_tools_on():
    return "import_model" in dir(bpy.ops.mmd_tools)


def available(rig):
    return pmx_path(rig) is not None and mmd_tools_on()


def wanted(scene, rig):
    """Whether Make Spring uses PMX physics on `rig`: the panel's Physics choice, and only when it can."""
    choice = getattr(scene, "ky_spring_engine", "AUTO")
    return choice != "ANIMATE" and available(rig)


# ---------------------------------------------------------------- collisions (pure, testable without Blender)
def collides(group_a, mask_a, group_b, mask_b):
    """PMX: two bodies collide unless either's mask holds the other's group (mask: 16 booleans, True = ignore)."""
    return not mask_a[group_b] and not mask_b[group_a]


def near_pairs(centres, sizes, scale=NEAR_SCALE):
    """(i, j) with i < j whose centres are closer than scale x their mean size (MMR's and mmd_tools' rule for which
    masked pairs need a non-collision constraint; a body's size is its bounding box's largest side)."""
    centres = np.asarray(centres, dtype=float)
    sizes = np.asarray(sizes, dtype=float)
    if len(centres) < 2:
        return []
    gaps = np.linalg.norm(centres[:, None, :] - centres[None, :, :], axis=2)
    reach = scale * (sizes[:, None] + sizes[None, :]) * 0.5
    i, j = np.nonzero(np.triu(gaps < reach, k=1))
    return list(zip(i.tolist(), j.tolist()))


def plan_apart(bodies, near, joined=(), body=True):
    """MMR's rule: all bodies collide except the pairs the PMX masks apart that are near each other at rest.
    bodies: [(dynamic, group, mask)]; near: (i, j) pairs near each other at rest; joined: pairs a joint holds (no
    joint lets its bodies collide: they need nothing more). Returns the (i, j) pairs that need a non-collision
    constraint (two kinematic bodies never touch in Bullet: left out). body False (W-09, Collide with Body off): the
    static bodies are in a collection of their own and touch no dynamic body, so no pair with one is needed."""
    joined = {frozenset(pair) for pair in joined}
    return [(i, j) for i, j in near
            if frozenset((i, j)) not in joined and (bodies[i][0] or bodies[j][0])
            and (body or (bodies[i][0] and bodies[j][0]))
            and not collides(bodies[i][1], bodies[i][2], bodies[j][1], bodies[j][2])]


# ---------------------------------------------------------------- the simulation
class BulletSim:
    """What sway_spring.write_layer reads from a finished bake (the Spring interface it uses), filled by Bullet."""

    def __init__(self, scene, rig, parts, skip=()):
        from setup_wizard.kyoushvi import sway_spring
        self.scene, self.rig = scene, rig
        self.parts = []
        taken = set(skip)
        for part in parts:
            part.chains = sway_spring.chains(rig, part.name, exclude=taken)
            part.bones = [bone for chain in part.chains for bone in chain]
            if part.chains and part.end >= part.start:
                self.parts.append(part)
                taken.update(bone.name for bone in part.bones)
        self.frames = (list(range(min(p.start for p in self.parts), max(p.end for p in self.parts) + 1))
                       if self.parts else [])
        self.sample_arrays = {}
        self.rest, self.changed_modes = {}, {}
        self.skipped = []
        self.engine = "PMX"
        self.report = {}           # counts for the summary and the tests
        self.step_seconds = 0.0
        self.stepped = 0
        self._rows = {}            # bone name -> [quaternion per baked frame]
        self._samples = None

    @property
    def bones(self):
        return [bone for part in self.parts for bone in part.bones]

    @property
    def samples(self):
        if self._samples is None:
            self._samples = {name: [(float(frame), Quaternion(q)) for frame, q in zip(at.tolist(), quats.tolist())]
                             for name, (at, quats) in self.sample_arrays.items()}
        return self._samples

    @property
    def ms_per_frame(self):
        return 1000.0 * self.step_seconds / self.stepped if self.stepped else 0.0

    def finish(self, frames):
        windows = {bone.name: (part.start, part.end) for part in self.parts for bone in part.bones}
        at = np.asarray(frames, dtype=float)
        for name, rows in self._rows.items():
            first, last = windows[name]
            inside = (at >= first - 1e-6) & (at <= last + 1e-6)
            quats = spring_solver.q_continuous(np.asarray(rows, dtype=float)[inside])
            quats /= np.linalg.norm(quats, axis=1, keepdims=True)
            self.sample_arrays[name] = (at[inside], quats)
        self._samples = None


def _snapshot():
    return {kind: set(getattr(bpy.data, kind)) for kind in
            ("objects", "meshes", "materials", "armatures", "collections")}


def _layer_collection(layer, collection):
    if layer.collection == collection:
        return layer
    for child in layer.children:
        found = _layer_collection(child, collection)
        if found is not None:
            return found
    return None


def _rotation(matrix):
    return matrix.to_3x3().normalized().to_quaternion()


class _World:
    """The scene's rigid body world as it was, put back by restore()."""

    _FIELDS = ("enabled", "substeps_per_frame", "solver_iterations", "time_scale", "use_split_impulse")

    def __init__(self, scene):
        self.scene = scene
        world = scene.rigidbody_world
        self.had = world is not None
        self.values = {name: getattr(world, name) for name in self._FIELDS} if world else {}
        self.collection = world.collection if world else None
        self.constraints = world.constraints if world else None
        cache = world.point_cache if world else None
        self.cache = (cache.frame_start, cache.frame_end) if cache else None

    def ensure(self):
        if self.scene.rigidbody_world is None:
            with bpy.context.temp_override(scene=self.scene):
                bpy.ops.rigidbody.world_add()
        return self.scene.rigidbody_world

    def restore(self):
        world = self.scene.rigidbody_world
        if world is None:
            return
        if not self.had:
            with bpy.context.temp_override(scene=self.scene):
                bpy.ops.rigidbody.world_remove()
            return
        for name, value in self.values.items():
            setattr(world, name, value)
        world.collection = self.collection
        world.constraints = self.constraints
        if self.cache:
            world.point_cache.frame_end = self.cache[1]
            world.point_cache.frame_start = self.cache[0]


def _holds_still(constraint):
    """Whether a PMX joint lets its second body neither turn nor slide."""
    for axis in "xyz":
        if getattr(constraint, "use_limit_ang_" + axis) is False:
            return False
        if getattr(constraint, "limit_ang_%s_upper" % axis) - getattr(constraint, "limit_ang_%s_lower" % axis) > LOCKED:
            return False
        if getattr(constraint, "use_limit_lin_" + axis) is False:
            return False
        if getattr(constraint, "limit_lin_%s_upper" % axis) - getattr(constraint, "limit_lin_%s_lower" % axis) > 1e-4:
            return False
    return True


class Build:
    """The PMX bodies and joints on `rig` for one bake (see the module docstring). remove() takes all of it out."""

    def __init__(self, scene, rig, path, body=True):
        self.scene, self.rig, self.path = scene, rig, path
        self.body = bool(body)     # W-09: Collide with Body (the static bodies collide with the dynamic ones)
        self.world = _World(scene)
        self.before = _snapshot()
        self.created = None
        self.collection = None
        self.bodies = []           # [(object, rig bone name or None, dynamic, rest world matrix)]
        self.joints = []           # [(object, rest world matrix, bone name it moves with)]
        self._detached = []        # [(static object, bone, pose held, first frame's)] until attach() (W-10)
        self._glide = None         # (pre-roll's first frame, frames the glide takes): GLIDE_SECONDS (W-10)
        self._settle = []          # [(rigid body, its linear damping, its angular damping)]: SETTLE_DAMPING (W-10)
        self.report = {}
        view_layer = bpy.context.view_layer
        self._view_layer = view_layer
        self._active_layer = view_layer.active_layer_collection
        self._active = view_layer.objects.active
        self._selected = [obj for obj in scene.objects if obj.select_get()]

    # -- load
    def load(self):
        scene = self.scene
        world = self.world.ensure()
        self.collection = bpy.data.collections.new(COLLECTION)
        scene.collection.children.link(self.collection)
        layer = _layer_collection(self._view_layer.layer_collection, self.collection)
        self._view_layer.active_layer_collection = layer
        before = set(bpy.data.objects)
        with bpy.context.temp_override(scene=scene, view_layer=self._view_layer):
            result = bpy.ops.mmd_tools.import_model("EXEC_DEFAULT", filepath=self.path, scale=PMX_SCALE,
                                                    rename_bones=True, types={"ARMATURE", "PHYSICS"})
        if result != {"FINISHED"}:
            raise RuntimeError("MMD Tools could not read the physics of %s" % os.path.basename(self.path))
        new = [obj for obj in bpy.data.objects if obj not in before]
        for obj in new:   # everything in our collection only (mmd_tools may link into its own ones too)
            for owner in list(obj.users_collection):
                if owner not in (self.collection, world.collection, world.constraints):
                    owner.objects.unlink(obj)
            if self.collection not in obj.users_collection:
                self.collection.objects.link(obj)
        self._view_layer.update()
        pmx = next((obj for obj in new if obj.type == "ARMATURE"), None)
        bodies = [obj for obj in new if getattr(obj, "mmd_type", "") == "RIGID_BODY" and obj.rigid_body]
        joints = [obj for obj in new if getattr(obj, "mmd_type", "") == "JOINT" and obj.rigid_body_constraint]
        if pmx is None or not bodies:
            raise RuntimeError("%s has no rigid bodies" % os.path.basename(self.path))
        others = [obj for obj in new if obj not in bodies and obj not in joints]
        self._retarget(pmx, bodies, joints)
        for obj in others:
            bpy.data.objects.remove(obj, do_unlink=True)
        self._collisions([obj for obj, _rest, _name in self.joints])
        self.report.update(bodies=len(self.bodies), joints=len(self.joints))

    def _match(self, pmx):
        """PMX bone name (as mmd_rigid.bone stores it) -> (rig bone or None, PMX armature bone)."""
        rig = self.rig
        renamed = {}
        for bone in pmx.pose.bones:
            original = getattr(getattr(bone, "mmd_bone", None), "name_j", "") or bone.name
            renamed.setdefault(original, bone.name)
        rig_bones = rig.data.bones
        rig_world = rig.matrix_world
        pmx_world = pmx.matrix_world
        ends = [(bone, rig_world @ bone.head_local, rig_world @ bone.tail_local) for bone in rig_bones]
        found = {}

        def match(original):
            if original in found:
                return found[original]
            name = renamed.get(original, original)
            source = pmx.data.bones.get(name)
            target = None
            if source is not None:
                head, tail = pmx_world @ source.head_local, pmx_world @ source.tail_local
                bone = rig_bones.get(name)
                if bone is not None and ((rig_world @ bone.head_local) - head).length < _MATCH \
                        and ((rig_world @ bone.tail_local) - tail).length < _MATCH:
                    target = bone
                else:
                    best = min(ends, key=lambda end: (end[1] - head).length + (end[2] - tail).length)
                    if (best[1] - head).length + (best[2] - tail).length < _MATCH:
                        target = best[0]
            found[original] = (target, source)
            return found[original]
        return match

    def _nearest_deform(self, point, taken):
        rig = self.rig
        best, best_gap = None, None
        for bone in rig.data.bones:
            if not bone.use_deform or bone.name in taken:
                continue
            head, tail = rig.matrix_world @ bone.head_local, rig.matrix_world @ bone.tail_local
            span = tail - head
            share = 0.0 if span.length_squared == 0 else max(0.0, min(1.0, (point - head).dot(span) /
                                                                       span.length_squared))
            gap = (head + span * share - point).length
            if best_gap is None or gap < best_gap:
                best, best_gap = bone, gap
        return best

    def _retarget(self, pmx, bodies, joints):
        rig = self.rig
        match = self._match(pmx)
        whole = rig.matrix_world @ pmx.matrix_world.inverted()
        rests = {obj: obj.matrix_world.copy() for obj in bodies + joints}
        for obj in bodies + joints:
            obj.constraints.clear()
            obj.parent = None
            obj.matrix_world = rests[obj]
        driven = set()
        plans = []
        for obj in bodies:
            target, source = match(obj.mmd_rigid.bone)
            if target is not None and source is not None:
                carry = (rig.matrix_world @ target.matrix_local @ source.matrix_local.inverted() @
                         pmx.matrix_world.inverted())
            else:
                carry = whole
            dynamic = obj.mmd_rigid.type != "0"
            if dynamic and target is not None:
                driven.add(target.name)
            plans.append((obj, target, dynamic, carry @ rests[obj]))
        unmatched_static = 0
        for obj, target, dynamic, rest in plans:
            if target is None and not dynamic:
                target = self._nearest_deform(rest.to_translation(), driven)
                unmatched_static += 1
            self.bodies.append((obj, target.name if target is not None else None, dynamic, rest))
        bone_of = {obj: name for obj, name, _dynamic, _rest in self.bodies}
        carry_of = {obj: rest @ rests[obj].inverted() for obj, _name, _dynamic, rest in self.bodies}
        for obj in joints:
            constraint = obj.rigid_body_constraint
            owner = constraint.object2 if constraint.object2 in carry_of else constraint.object1
            self.joints.append((obj, carry_of.get(owner, whole) @ rests[obj], bone_of.get(owner)))
        # held still: a dynamic body whose every joint to a body above it is locked, and that body is static or held
        # still too (a locked joint to a free body only welds the two: a weight at a strand's tip still swings)
        dynamic_of = {obj: dynamic for obj, _name, dynamic, _rest in self.bodies}
        above = {}
        for obj in joints:
            constraint = obj.rigid_body_constraint
            above.setdefault(constraint.object2, []).append((constraint.object1, _holds_still(constraint)))
        self.locked = set()
        changed = True
        while changed:
            changed = False
            for obj, links in above.items():
                if obj in self.locked or not dynamic_of.get(obj):
                    continue
                if all(locked and (not dynamic_of.get(parent, False) or parent in self.locked)
                       for parent, locked in links):
                    self.locked.add(obj)
                    changed = True
        # only tails: the author also locks strands next to the head and ears on purpose (Kay: 224 hair joints), and
        # that stiffness is part of the MMD look Kyoushvi wants; a locked tail is the one he asked to hang (W-04)
        bone_of_body = {obj: name or obj.mmd_rigid.bone for obj, name, _dynamic, _rest in self.bodies}
        self.locked = {obj for obj in self.locked if spring_solver.TAIL_NAMES.search(bone_of_body[obj])}
        # out of the Bullet world altogether (a rigid body always collides with at least one collection: switched
        # "off" the stiff tail still held the jacket up)
        for obj, rest, name in list(self.joints):
            constraint = obj.rigid_body_constraint
            if constraint.object1 in self.locked or constraint.object2 in self.locked:
                self.joints.remove((obj, rest, name))
                bpy.data.objects.remove(obj, do_unlink=True)
        self.bodies = [row for row in self.bodies if row[0] not in self.locked]
        for obj in self.locked:
            bpy.data.objects.remove(obj, do_unlink=True)
        self.report.update(locked=len(self.locked))
        self.report.update(matched=sum(1 for _o, name, dynamic, _r in self.bodies if dynamic and name),
                           unmatched=sum(1 for _o, name, dynamic, _r in self.bodies if dynamic and not name),
                           static_by_place=unmatched_static)
        for obj, _name, _dynamic, rest in self.bodies:
            obj.matrix_world = rest
        for obj, rest, _name in self.joints:
            obj.matrix_world = rest

    def _collisions(self, joints):
        """MMR's collisions (module docstring): one collision collection, no joint collides, a non-collision
        constraint for each masked pair near each other at rest."""
        objects = [obj for obj, _name, _dynamic, _rest in self.bodies]
        index_of = {obj: index for index, obj in enumerate(objects)}
        rows = []
        for obj, _name, dynamic, _rest in self.bodies:
            rigid = obj.mmd_rigid
            rows.append((dynamic, int(rigid.collision_group_number), tuple(bool(v) for v in
                                                                           rigid.collision_group_mask)))
        centres = [obj.matrix_world.to_translation() for obj in objects]
        sizes = [max(high - low for low, high in zip(obj.bound_box[0], obj.bound_box[6])) *
                 max(obj.matrix_world.to_scale()) for obj in objects]
        near = near_pairs(centres, sizes)
        joined = []
        for obj in joints:
            constraint = obj.rigid_body_constraint
            constraint.disable_collisions = True
            a, b = index_of.get(constraint.object1), index_of.get(constraint.object2)
            if a is not None and b is not None:
                joined.append((a, b))
        apart = plan_apart(rows, near, joined, self.body)
        first = [index == 0 for index in range(SLOTS)]
        second = [index == 1 for index in range(SLOTS)]
        for obj, (dynamic, _group, _mask) in zip(objects, rows):
            body = obj.rigid_body
            body.kinematic = not dynamic
            body.collision_collections = first if dynamic or self.body else second
            body.use_margin = True
            body.collision_margin = MARGIN
        started = time.perf_counter()
        self._apart(objects, apart)
        self.report.update(near=len(near), apart=len(apart), apart_seconds=round(time.perf_counter() - started, 2))
        moving = [obj.rigid_body for obj, row in zip(objects, rows) if row[0]]
        if moving:   # the PMX author's damping (Kay's: 1.0, the most Bullet takes)
            self.report.update(damping=(round(sum(body.linear_damping for body in moving) / len(moving), 3),
                                        round(sum(body.angular_damping for body in moving) / len(moving), 3)))

    def _apart(self, objects, pairs):
        if not pairs:
            return
        world = self.scene.rigidbody_world
        template = bpy.data.objects.new("Animate PMX no-collide", None)
        self.collection.objects.link(template)
        with bpy.context.temp_override(scene=self.scene, view_layer=self._view_layer, object=template,
                                       active_object=template, selected_objects=[template]):
            bpy.ops.rigidbody.constraint_add(type="GENERIC")
        template.rigid_body_constraint.disable_collisions = True
        template.hide_render = True
        # No "already linked?" test per copy: a name lookup in a collection walks all of it, 44 s for Kay's 20.222.
        # A copy is never in ours; Blender 5.2 links it into the rigid body constraints itself (checked once below).
        made = [template] + [template.copy() for _pair in pairs[1:]]
        for obj in made[1:]:
            self.collection.objects.link(obj)
        linked = set(world.constraints.objects) if world.constraints is not None else set()
        for obj in made:
            if world.constraints is not None and obj not in linked:
                world.constraints.objects.link(obj)
        for obj, (i, j) in zip(made, pairs):
            constraint = obj.rigid_body_constraint
            constraint.object1, constraint.object2 = objects[i], objects[j]

    # -- start
    def start(self, first_frame, fps, held=None):
        """Put every body and joint where its bone is now (the scene is on the pre-roll's first frame), parent the
        static ones to their bones, and set the world up for the bake from first_frame on.

        held (W-10, _held: the rig's world matrix and each bone's armature-space matrix on the first baked frame, that
        frame): the static bodies are not parented; hold() moves them on each pre-roll frame from the pose the
        animation holds (where every body and joint is put now) to the first frame's in GLIDE_SECONDS, eased, and holds
        them there, so the bodies settle on the first frame's pose; attach() parents them on the first frame. Put on
        the first frame's pose at once, Kay's skirt started inside her legs (the walk's first pose has them apart) and
        stayed caught. The bodies Bullet moves are damped at least SETTLE_DAMPING until then, so they are still when
        the bake starts whatever their own damping (a test strand damped 0.5 swung 4.3 degrees a frame on the first
        frames without it, 2.0 at 0.95, 0.2 at 0.9999; Bullet's damping is the share of the speed lost in a second);
        the PMX's own, as attach() puts back, from there on."""
        rig = self.rig
        scene = self.scene
        world = self.world.ensure()
        world.enabled = True
        world.substeps_per_frame = max(1, int(math.ceil(STEP_RATE / fps)))
        world.solver_iterations = SOLVER_ITERATIONS
        world.time_scale = 1.0
        if world.collection is None:
            world.collection = bpy.data.collections.new("RigidBodyWorld")
        for obj, _name, _dynamic, _rest in self.bodies:
            if obj.name not in world.collection.objects:
                world.collection.objects.link(obj)
        cache = world.point_cache
        cache.frame_end = max(int(scene.frame_end), int(first_frame) + 1)
        cache.frame_start = int(first_frame)
        cache.frame_end = max(cache.frame_end, int(first_frame) + 1)

        outer, poses, start = held if held is not None else (None, None, None)
        glide = held is not None and GLIDE_SECONDS > 0.0
        self._glide = None
        if glide:
            self._glide = (int(first_frame), max(1, min(int(round(GLIDE_SECONDS * fps)), int(start - first_frame) - 1)))

        def moved(name, now=False):
            if not name:
                return Matrix.Identity(4)
            bone = rig.pose.bones[name]
            if poses is None or now:
                matrix, world_matrix = bone.matrix, rig.matrix_world
            else:
                matrix, world_matrix = poses[name], outer
            return world_matrix @ matrix @ bone.bone.matrix_local.inverted() @ world_matrix.inverted()

        self._detached = []
        self._settle = []
        for obj, name, dynamic, rest in self.bodies:
            if dynamic and held is not None and SETTLE_DAMPING > 0.0:
                body = obj.rigid_body
                self._settle.append((body, body.linear_damping, body.angular_damping))
                body.linear_damping = max(body.linear_damping, SETTLE_DAMPING)
                body.angular_damping = max(body.angular_damping, SETTLE_DAMPING)
            place = moved(name) @ rest
            begin = moved(name, now=True) @ rest if glide else place
            if not dynamic and name:
                if poses is None:
                    self._attach(obj, name, place)
                else:
                    self._detached.append((obj, name, begin, place))
            obj.matrix_world = begin
        for obj, rest, name in self.joints:
            obj.matrix_world = moved(name, now=glide) @ rest
        self._view_layer.update()

    def _share(self, frame):
        """How far the held body has moved on pre-roll frame `frame` from the pose the animation holds to the first
        frame's (GLIDE_SECONDS): eased in and out, from the pre-roll's second frame on; 1 without a glide."""
        if self._glide is None:
            return 1.0
        first, frames = self._glide
        share = min(max((frame - first - 1) / frames, 0.0), 1.0)
        return share * share * (3.0 - 2.0 * share)

    def hold(self, frame):
        """W-10: the static bodies held through the pre-roll (start() with `held`) where they are on pre-roll frame
        `frame` (before Bullet steps to it): on the first frame's pose, or on the way there (_share)."""
        if self._glide is None:
            return
        share = self._share(frame)
        for obj, _name, begin, place in self._detached:
            obj.matrix_world = place if share >= 1.0 else _blend(begin, place, share)

    def _attach(self, obj, name, place):
        obj.parent = self.rig
        obj.parent_type = "BONE"
        obj.parent_bone = name
        obj.matrix_world = place

    def attach(self):
        """W-10: the static bodies held through the pre-roll (start() with `held`) follow their bones from here on.
        The scene is on the first baked frame, whose pose they were put on, so they stay where they are."""
        for obj, name, _begin, place in self._detached:
            self._attach(obj, name, place)
        self._detached = []
        for body, linear, angular in self._settle:   # their own damping from here on (SETTLE_DAMPING)
            body.linear_damping, body.angular_damping = linear, angular
        self._settle = []

    def objects(self):
        return list(self.collection.objects) if self.collection is not None else []

    # -- clean up
    def remove(self):
        made = {kind: set(getattr(bpy.data, kind)) - found for kind, found in self.before.items()}
        # One batch: removing objects one by one walks every ID in the file for each (Kay's 20.222: about 210 s).
        bpy.data.batch_remove([block for kind in ("objects", "meshes", "armatures", "materials", "collections")
                               for block in made[kind]])
        self.world.restore()
        try:
            self._view_layer.active_layer_collection = self._active_layer
        except (ReferenceError, TypeError):
            self._view_layer.active_layer_collection = self._view_layer.layer_collection
        for obj in self.scene.objects:
            obj.select_set(obj in self._selected)
        if self._active is not None and self._active.name in self.scene.objects:
            self._view_layer.objects.active = self._active


def soft_gap(clearance, gap, zone):
    """W-10: the clearance a point is kept at for the clearance it came to (NaN: nothing says), its gap and the soft
    zone: the gap for a point that keeps it, else less by a cushion: gap - zone x (1 - exp(-short / zone)), short =
    how far it came inside its gap. The kept clearance goes on smoothly from the free one at the gap (the same speed,
    no corner) and never goes below gap - zone: deep in, the hard gap less the zone."""
    clearance = np.asarray(clearance, dtype=float)
    gap = np.asarray(gap, dtype=float)
    zone = np.maximum(np.asarray(zone, dtype=float), 1e-9)
    short = np.nan_to_num(gap - clearance, nan=0.0)
    return np.where(short > 0.0, gap - zone * (1.0 - np.exp(-np.maximum(short, 0.0) / zone)), gap)


class _Keep:
    """Limit Distance for the bones Bullet moves (module docstring), and for Damped Tracking (damped_track.py): the gap
    Animate's spring keeps its own strands from the face (sway_spring._shell_needs: the tip, the middle and the lock's
    own mesh nearest the face), on the face alone (sway_spring.head_shell face_only). Only on the parts with Limit
    Distance on (Part.limit, W-09; before W-09 it went with Collide with Body). Bullet's bodies are not moved: the PMX
    author's colliders still push the strand in Bullet, this stops what gets through them (bangs are masked against
    the head's sphere). The body is the PMX author's: round 2 also kept the chest and back and the body capsules (with
    LIMIT_SHARE of the rest gap), and turned Yvonne's side locks 40 to 140 degrees on every frame of a walk (the rest
    gap is the PMX's A pose)."""

    ROUNDS = 3
    HALVINGS = 10
    _EPS = 1e-5          # metres
    SOFT = 0.006         # metres: the soft zone inside a point's gap at most (W-10, soft_gap); 0: a hard gap
    SOFT_SHARE = 0.25    # the zone is at most this share of the point's gap (the rest is kept off the face for sure)
    REST = True          # W-10: a point the nearest face point reads nearer the face at rest keeps that reading there
    STEEP = 8.0          # W-10: degrees a round may turn per mm of its point's shortfall at most (0: any); a point
    #                      that needs more slides along the face as the bone turns (Yvonne's side lock: 15 degrees
    #                      for 0.8 mm, on and off from frame to frame), so the bone is left as it is
    AIM_HARD = True      # W-10: a round aims by the worst point against the hard gaps and turns as far as the soft
    #                      ones ask: aimed by the soft ones, the worst point of Yvonne's bang went from its tip (gap
    #                      12 mm, zone 3) to a mesh point (4 mm, zone 1) and back, and the bang was turned 5.6, 28.2,
    #                      14.8 degrees on frames 8 to 10 of Walk Forward

    def __init__(self, scene, rig, sim, names):
        from setup_wizard.kyoushvi import sway_spring
        self.rig = rig
        self.shells = []     # [(the face, {bone: [tip gap, middle gap, [(offset in the bone's rest space, gap)]]})]
        self.turned = 0      # bone-frames turned
        self.most = 0.0      # the largest turn, degrees
        self.floors = {}     # {(shell number, bone): gap (M,) where the nearest face point is asked} (REST, W-10)
        self.steep = self.STEEP   # bullet_steps: 0 (each frame's turn stands alone there)
        parts = [part for part in sim.parts if getattr(part, "limit", part.collide)]
        if not parts or not names:
            return
        scan = sway_spring.MeshScan(scene, rig)
        strands = {bone.name for part in sim.parts for bone in part.bones}
        face = sway_spring.head_shell(scene, rig, strands, scan, face_only=True)
        if face is None:
            return
        sway_spring._depth_map(face)
        needs = {}
        for part in parts:
            found = [chain for chain in part.chains if any(bone.name in names for bone in chain)]
            if found:
                vertices = sway_spring.strand_vertices(scene, rig, found, scan)
                needs.update(sway_spring._shell_needs(rig, found, face, vertices))
        needs = {name: need for name, need in needs.items() if name in names}
        if needs:
            self.shells.append((face, needs))
            if self.REST:
                self._rest_floors()

    def __bool__(self):
        return any(needs for _shell, needs in self.shells)

    @staticmethod
    def _place(need, matrix, length):
        """(points (armature space), gaps (M,)) of a bone posed at `matrix`: its tip, middle and mesh samples."""
        tip, middle, samples = need
        points = [matrix @ Vector((0.0, length, 0.0)), matrix @ Vector((0.0, length / 2.0, 0.0))]
        points += [matrix @ offset for offset, _gap in samples]
        return points, np.array([tip, middle] + [gap for _offset, gap in samples])

    def _points(self, name, matrix, length):
        """[(shell, holder matrix, points (armature space), the same in the holder's space (M,3), gaps (M,))] of the
        bone posed at `matrix`: its tip, its middle and its mesh samples, per shell."""
        pose = self.rig.pose.bones
        floors = getattr(self, "floors", {})
        rows = []
        for number, (shell, needs) in enumerate(self.shells):
            need = needs.get(name)
            if need is None:
                continue
            points, gaps = self._place(need, matrix, length)
            holder = pose[shell.bone_name].matrix
            to_holder = holder.inverted()
            local = np.array([tuple(to_holder @ point) for point in points])
            floor = floors.get((number, name))
            if floor is not None:
                gaps = np.where(self._asked(shell.depth, local, gaps), np.minimum(gaps, floor), gaps)
            rows.append((shell, holder, points, local, gaps))
        return rows

    @staticmethod
    def _asked(depth, local, keep):
        """(M,) bool: the points DepthMap.push asks the nearest face point about (where the map is unsure)."""
        if depth.nearest is None:
            return np.zeros(len(local), dtype=bool)
        _dirs, distance, _value, unsure, outer = depth._lookup(local)
        return unsure & (distance < depth.reach) & ~(distance > outer + keep + depth.NEAR_BAND)

    def _rest_floors(self):
        """REST: the gaps were measured at rest with the depth map alone (sway_spring._shell_needs: no gap larger
        than at rest, so a still head pushes nothing), but where the map is unsure push() asks the nearest face point
        and its plane, which can say otherwise: Yvonne's side lock (hair_jinqiko__a_03) read 8 to 13 mm in the face
        there from the first frame on, so Damped Tracking turned it and held it, on and off. Measured the same way at
        rest, such a point keeps no more than it had there, and only where the nearest point is asked."""
        bones = self.rig.data.bones
        for number, (shell, needs) in enumerate(self.shells):
            to_holder = bones[shell.bone_name].matrix_local.inverted()
            for name, need in needs.items():
                bone = bones.get(name)
                if bone is None:
                    continue
                points, gaps = self._place(need, bone.matrix_local, bone.length)
                local = np.array([tuple(to_holder @ point) for point in points])
                _move, reading = shell.depth.push(local, gaps, clearance=True)
                asked = self._asked(shell.depth, local, gaps) & ~np.isnan(reading)
                if asked.any():
                    self.floors[(number, name)] = np.where(asked, reading, np.inf)

    def _targets(self, name, matrix, length):
        """The gap each point of the bone posed at `matrix` is kept at, per shell (_points order): its gap, or with
        the soft zone (SOFT) less for a point that comes inside it, by a cushion that grows with how far: none at the
        gap, up to the zone deep in (soft_gap)."""
        targets = []
        for shell, _holder, _points, local, gaps in self._points(name, matrix, length):
            if self.SOFT <= 0.0:
                targets.append(gaps)
                continue
            _move, clearance = shell.depth.push(local, gaps, clearance=True)
            targets.append(soft_gap(clearance, gaps, np.minimum(self.SOFT, self.SOFT_SHARE * gaps)))
        return targets

    def _check(self, name, matrix, length, targets=None):
        """(how far the bone's worst point is from keeping its gap: 0 when every point keeps it, that point, where
        it must go) for the bone posed at `matrix`; targets: the gaps (_targets) instead of the points' own."""
        worst, found = 0.0, (None, None)
        for number, (shell, holder, points, local, gaps) in enumerate(self._points(name, matrix, length)):
            move = shell.depth.push(local, gaps if targets is None else targets[number])
            size = np.linalg.norm(move, axis=1)
            index = int(np.argmax(size))
            if size[index] > worst:
                worst = float(size[index])
                found = (points[index], holder @ Vector((local[index] + move[index]).tolist()))
        return (worst,) + found

    def clear(self, name, matrix, length):
        """True when the bone posed at `matrix` keeps its gaps: nothing for turn() to do (W-09: Damped Tracking lets
        go of a held turn only then; None from turn() can also mean no turn up to a right angle clears it)."""
        return self._check(name, matrix, length, self._targets(name, matrix, length))[0] <= self._EPS

    def turn(self, name, matrix, length):
        """The rotation (armature space) that turns a bone posed at `matrix` about its head until it keeps its gaps,
        or None when it does already. Each round turns towards where the worst point must go, by the smallest angle
        that clears the bone (found by halving: the goal is straight out from the surface while the point moves on a
        circle round the head, so aiming at the goal falls short). When no turn up to a right angle clears it, the bone
        stays as Bullet put it: round 2 turned it the whole right angle anyway, every frame (Yvonne's side locks, held
        by surfaces that were not her face). One way a frame for every round (straight away from the face's centre)
        flickered more on Yvonne's walk (hair p99 2.36 against 2.09). W-10: the gaps are the soft ones (_targets; the
        worst point the round aims by is the hard gaps' one, AIM_HARD), and a round that would turn more than STEEP
        degrees per mm of its point's shortfall is not made: under Damped Tracking a side lock 0.4 mm short was turned
        24 degrees in one frame, once a step. Clearing each round's own point only (the next round the next) put
        Yvonne's side locks in her face more (34 point-frames against 8). Aiming by a least-squares fit of every short
        point's move jumped more on a swept test lock (19 sweeps in 160 against 2)."""
        if not any(name in needs for _shell, needs in self.shells):
            return None
        head = matrix.to_translation()
        total = Quaternion()
        targets = self._targets(name, matrix, length)

        def turned(axis, angle):
            return Matrix.Translation(head) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-head) @ matrix

        def short(at):
            return self._check(name, at, length, targets)[0] > self._EPS

        for _round in range(self.ROUNDS):
            deficit, point, goal = self._check(name, matrix, length, targets)
            if deficit <= self._EPS:
                break
            if self.AIM_HARD and self.SOFT > 0.0:   # aimed by the hard gaps (the soft ones say how far)
                _hard, point, goal = self._check(name, matrix, length)
            reach, away = point - head, goal - head
            if reach.length < 1e-6 or away.length < 1e-6:
                break
            towards = reach.rotation_difference(away)
            if towards.angle < 1e-9:
                break
            axis = towards.axis
            high = min(math.pi / 2.0, 2.0 * towards.angle)
            if short(turned(axis, high)):
                high = math.pi / 2.0
                if short(turned(axis, high)):
                    break
            low = 0.0
            for _halving in range(self.HALVINGS):
                middle = (low + high) / 2.0
                if short(turned(axis, middle)):
                    low = middle
                else:
                    high = middle
            steep = getattr(self, "steep", self.STEEP)
            if steep > 0.0 and math.degrees(high) > steep * deficit * 1000.0:
                break   # the point slides along the face as the bone turns: not worth the turn (STEEP)
            total = Quaternion(axis, high) @ total
            matrix = turned(axis, high)
        if total.angle < 1e-6:
            return None
        self.turned += 1
        self.most = max(self.most, math.degrees(total.angle))
        return total


class _Reader:
    """Each baked bone's rotation (its quaternion channel, local) from its body, root bones first, kept off the body
    by `keep` (a _Keep, or None)."""

    def __init__(self, rig, sim, build, keep=None):
        bodies = {}
        for obj, name, dynamic, rest in build.bodies:
            if dynamic and name:
                bodies.setdefault(name, (obj, rest))
        wanted = [bone for bone in sim.bones if bone.name in bodies]
        depth = {bone.name: len(bone.parent_recursive) for bone in wanted}
        wanted.sort(key=lambda bone: depth[bone.name])
        self.rig = rig
        self.keep = keep if keep else None
        self.rows = []
        inverse = rig.matrix_world.inverted()
        for bone in wanted:
            obj, rest = bodies[bone.name]
            # body to bone at rest, in armature space
            offset = _rotation(inverse @ rest).inverted() @ _rotation(bone.bone.matrix_local)
            parent = bone.parent
            to_rest = (parent.bone.matrix_local.inverted() @ bone.bone.matrix_local if parent is not None
                       else bone.bone.matrix_local.copy())
            self.rows.append((bone, obj, offset, to_rest))

    def read(self):
        inverse = self.rig.matrix_world.inverted()
        posed = {}
        out = {}
        for bone, obj, offset, to_rest in self.rows:
            parent = bone.parent
            above = Matrix.Identity(4) if parent is None else posed.get(parent.name, parent.matrix)
            base = above @ to_rest
            want = _rotation(inverse @ obj.matrix_world) @ offset
            local = _rotation(base).inverted() @ want
            location, _rotation_now, scale = bone.matrix_basis.decompose()
            matrix = base @ Matrix.LocRotScale(location, local, scale)
            if self.keep is not None:
                turn = self.keep.turn(bone.name, matrix, bone.bone.length)
                if turn is not None:   # about its head: the head stays where its parent put it
                    local = _rotation(base).inverted() @ turn @ want
                    matrix = base @ Matrix.LocRotScale(location, local, scale)
            posed[bone.name] = matrix
            out[bone.name] = (local.w, local.x, local.y, local.z)
        return out


def _blend(a, b, share):
    """The world matrix `share` of the way from a to b (location and scale straight, rotation the shortest way)."""
    (here, turn, size), (there, turn_to, size_to) = a.decompose(), b.decompose()
    return Matrix.LocRotScale(here.lerp(there, share), turn.slerp(turn_to, share), size.lerp(size_to, share))


SAME = 1e-6     # a matrix value within this of another is the same pose (_held; as damped_track.SAME)


def _held(scene, rig, sim, first, start):
    """W-10: (the rig's world matrix and {bone name: armature-space matrix} on `start`, `start`) when the animation
    holds one pose on every frame of the pre-roll, from `first` to the frame before `start`, else None. Make Walk keys
    the pose it started from on the frame before the walk (its lead-in key): the pre-roll played that pose and the body
    jumped to the walk's first pose on the first baked frame (Yvonne's head 6 cm in a frame, 1.8 m/s), so hair and tail
    swung there (hair 7.7 degrees per 1/60 s on Walk In Place against 0.9 after it). Held, the pre-roll takes the body
    to the first frame's pose instead, early and slowly (Build.start). A body that moves before `start` (a re-bake of
    part of a motion, X-01) is played as it moves. The bones Bullet moves do not count (their own animation is not what
    Bullet shows). The rigid body world is switched off while the frames are shown: nothing may step in Bullet. Walk
    Forward sets off from standing (walk_generator body_at): the hair swings back over its first step there (3.2
    degrees per 1/60 s on Yvonne), as in the walk itself; carrying the held body along at the first frame's speed
    changed nothing there (it is nearly still)."""
    if start <= first:
        return None
    world = scene.rigidbody_world
    enabled = world.enabled if world is not None else None
    if world is not None:
        world.enabled = False
    try:
        moving = {bone.name for bone in sim.bones}
        bones = [bone for bone in rig.pose.bones if bone.name not in moving]

        def pose():
            values = [value for row in rig.matrix_world for value in row]
            for bone in bones:
                values.extend(value for row in bone.matrix for value in row)
            return values

        bake.set_frame(scene, start - 1)
        still = pose()
        for frame in range(first, start - 1):
            bake.set_frame(scene, frame)
            if any(abs(a - b) > SAME for a, b in zip(still, pose())):
                return None
        bake.set_frame(scene, start)
        return rig.matrix_world.copy(), {bone.name: bone.matrix.copy() for bone in rig.pose.bones}, start
    finally:
        if world is not None:
            world.enabled = enabled


def bullet_steps(scene, rig, parts, *, text="frame", skip=()):
    """The steps of a Make Spring job with PMX physics; returns a finished BulletSim (nothing written: the job's
    commit calls sway_spring.write_layer). The scene is left exactly as before, also on Esc."""
    from setup_wizard.kyoushvi import sway_spring
    from setup_wizard.kyoushvi import timebase
    Progress = jobs.Progress
    sim = BulletSim(scene, rig, parts, skip)
    if not sim.parts:
        return sim
    total = len(sim.frames)
    fps = timebase.fps(scene)
    preroll = int(round(PREROLL_SECONDS * fps))
    first = sim.frames[0] - preroll
    build = Build(scene, rig, pmx_path(rig), body=any(part.collide for part in sim.parts))
    try:
        yield Progress(0, total, "loading the PMX physics")
        started = time.perf_counter()
        build.load()
        sim.report.update(build.report, load_seconds=round(time.perf_counter() - started, 2))
        yield Progress(0, total, "PMX physics: %d bodies, %d joints" % (build.report["bodies"],
                                                                       build.report["joints"]))
        started = time.perf_counter()
        driven = {name for _obj, name, dynamic, _rest in build.bodies if dynamic and name}
        keep = _Keep(scene, rig, sim, driven)
        # W-10: no STEEP here. Damped Tracking holds a turn and lets it fade, so a turn not made leaves the bone where
        # it was; here each frame's turn stands alone, and one not made in the middle of others threw a bang back to
        # where Bullet put it for a frame (Yvonne's Walk Forward: 5.6, 0, 14.8 degrees on frames 8 to 10)
        keep.steep = 0.0
        sim.report.update(keep_seconds=round(time.perf_counter() - started, 2),
                          keep_face=sum(len(needs) for _shell, needs in keep.shells))
        yield Progress(0, total, "PMX physics: the face read")
        with bake.stepping(scene, [rig], keep=build.objects()), sway_spring._sampling(rig, sim):
            started = time.perf_counter()
            held = _held(scene, rig, sim, first, sim.frames[0])
            sim.report.update(held=held is not None, held_seconds=round(time.perf_counter() - started, 2))
            bake.set_frame(scene, first)
            build.start(first, fps, held)
            reader = _Reader(rig, sim, build, keep)
            sim.report["baked_bones"] = len(reader.rows)
            frames = []
            for frame in range(first, sim.frames[-1] + 1):
                clock = time.perf_counter()
                if frame <= sim.frames[0]:
                    build.hold(frame)   # held: where the body is on this frame (the glide)
                bake.set_frame(scene, frame)
                if frame == sim.frames[0]:
                    build.attach()   # held: the body follows the animation from the first baked frame on
                if frame >= sim.frames[0]:
                    for name, value in reader.read().items():
                        sim._rows.setdefault(name, []).append(value)
                    frames.append(frame)
                    sim.stepped += 1
                sim.step_seconds += time.perf_counter() - clock
                done = max(0, frame - sim.frames[0] + 1)
                yield Progress(done, total, "%s %d (PMX physics%s)" % (text, frame,
                                                                       ", the second before" if done == 0 else ""))
        sim.finish(frames)
        sim.report.update(kept=keep.turned, kept_most=round(keep.most, 1))
    finally:
        build.remove()
    return sim


def merge(sim, other):
    """Add a finished Animate Spring (`other`: the chains PMX physics did not move) to a finished BulletSim, so one
    write_layer keys both."""
    parts = {part.name: part for part in sim.parts}
    for part in other.parts:
        mine = parts.get(part.name)
        if mine is None:
            sim.parts.append(part)
            continue
        names = {bone.name for bone in mine.bones}
        mine.bones = mine.bones + [bone for bone in part.bones if bone.name not in names]
    for name, arrays in other.sample_arrays.items():
        sim.sample_arrays.setdefault(name, arrays)
    for path, value in other.rest.items():
        sim.rest.setdefault(path, value)
    for name, mode in other.changed_modes.items():
        sim.changed_modes.setdefault(name, mode)
    sim._samples = None
    sim.report["spring_bones"] = len(other.sample_arrays)
