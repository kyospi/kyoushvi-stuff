# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Pose & Motion Library: save a pose or a short motion once, use it on any character.

What is stored is how far each bone is turned away from its rest pose, in rig space and
relative to the root control, together with the bone's rest direction. On another rig the
rest direction is matched first, so bones point the same way in the world even when bone
rolls, A-pose angles and proportions differ. Arms and legs are read from the final (ORG)
bones, so IK poses are captured too, and are written to the FK controls.
Spec: docs/kyoushvi/specs/F2.6.md.

Since S1-50 (docs/kyoushvi/specs/S1-50.md; audit MOTION-15, PERF-05, MOTION-V1) a motion is pasted in parts that
copy_motion.apply_steps() runs as a job: plan_motion() (what will be written), queue_switches() (the IK/FK
switches go to FK before the bones are solved: CONSTANT holds that give back the earlier value outside the
frames), solve_steps() (one frame per yield; one evaluation per frame when the rig object and its root stand
still) and queue_motion() (all body keys in one keyops.Writer pass instead of a keyframe_insert per control and
frame). A keyed library pose switches the limbs to FK from its frame on and leaves the frames before it alone.
Controls are posed and keyed in their own rotation mode (rotation_channels; RELIABILITY-08): an Euler chest or
shoulder is no longer switched to quaternions.

Q-05 (docs/kyoushvi/specs/Q-05.md; audit MOTION-06, PRODUCT-10, MOTION-15):
- Toes are copied with the legs (toe_fk; WuWa rigs name their ORG toe after toe_ik).
- Contacts (MOTION-06, "contact pass" below): with IK limbs (copy_motion's Limbs, IK by default) the FK retarget
  is followed by IK goals placed through _Solver: a planted heel or ball stays where it touched down, on the floor
  (the source's contacts, measured in shares of its own size, or the target's own result for older items), a toe
  tip below the floor is turned up about the ball, a palm on the source's hip lands on this character's hip; the
  limbs end in IK (CONSTANT switch holds). FK limbs write what S1-50 wrote.
- Solve rig (MOTION-15): SolveRig solves on a stripped copy of the target that holds only the bones the solved
  controls depend on (bone_closure), while the target itself is held still; the values are the ones the whole rig
  gives (tests compare them).
- The keys are written on every frame and thinned afterwards by keyops (D-5, Q-06) unless the scene keeps every
  frame.
- Back to IK (keep pose) (PRODUCT-10): KYOUSHVI_OT_BackToIK runs Rigify's own IK->FK snap (the operator and the
  bones of the rig's own panel button) for each limb in FK, then switches it to IK and keys the switch and the IK
  controls on the current frame.
"""
import ast
import json
import math
import operator
import os
import re

import bpy
import bpy.utils.previews
import numpy as np
from bpy.app.handlers import persistent
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Matrix, Quaternion, Vector

from setup_wizard.kyoushvi import activity, character, jobs, keyops, results
from setup_wizard.kyoushvi import library_store as store
from setup_wizard.kyoushvi import performance_mode as pm

CONSTRAINT_NAME = "KY Library"
MAX_MOTION_FRAMES = 3600   # two minutes at 30 fps: a whole short video (R5, Copy Motion)
SWITCH_PROP = "IK_FK"
_Y = Vector((0.0, 1.0, 0.0))
_FINGER = re.compile(r"^(thumb|f_index|f_middle|f_ring|f_pinky)\.\d\d\.[LR]$")
_LIMBS = {"arm": ("upper_arm", "forearm", "hand"), "leg": ("thigh", "shin", "foot", "toe")}   # toes since Q-05
_ORG_NAMES = {"toe": ("ORG-toe", "ORG-toe_ik")}   # WuWa rigs name the toe's ORG bone after its toe_ik control
_SWITCH = {"arm": "upper_arm_parent", "leg": "thigh_parent"}
_BODY = ("torso", "hips", "spine_fk", "spine_fk.001", "spine_fk.002", "spine_fk.003")
_UPPER = ("chest", "neck", "head", "shoulder.L", "shoulder.R")
_PART_GROUPS = {"WHOLE": {"body", "upper", "arm", "hand", "leg"}, "UPPER": {"upper", "arm", "hand"},
                "ARMS": {"arm"}, "HANDS": {"hand"}, "LEGS": {"leg"}}
_PART_ITEMS = (
    ("WHOLE", "Whole Body", "Use everything the item holds"),
    ("UPPER", "Upper Body", "Chest, neck, head, shoulders, arms and fingers"),
    ("ARMS", "Arms", "Upper arms, forearms and hands"),
    ("HANDS", "Fingers", "Only the fingers"),
    ("LEGS", "Legs", "Thighs, shins and feet"),
    ("SELECTED", "Selected Bones", "Only the controls selected in Pose Mode"),
)


class _Control:
    def __init__(self, control, source, group, switch=None):
        self.control = control      # pose bone that gets the values
        self.source = source        # pose bone whose final pose is read (the ORG bone for limbs and fingers)
        self.group = group
        self.switch = switch        # name of the bone that holds this limb's IK/FK switch


def config_root():
    return os.environ.get("ANIMATE_CONFIG_DIR") or os.path.join(bpy.utils.user_resource("CONFIG"), "animate")


def find_rig(context):
    return pm.current_rig(context)  # one resolver for every feature (spec R2)


def find_save_rig(context):
    """The rig Save Pose / Save Motion reads from: the current Animate character, or a marked motion source (W-07).
    When the user actively selects a marked motion source in the viewport, read from it even when the scene also
    holds an Animate character."""
    view_layer = getattr(context, "view_layer", None)
    active = view_layer.objects.active if view_layer is not None else None
    if character.is_motion_source(active) and not character.problem(active, view_layer):
        return active
    return find_rig(context) or character.current_motion_source(context)


def controls(rig):
    """The controls a library item can hold on this rig: {name: _Control}."""
    bones = rig.pose.bones
    found = {}
    for name in _BODY:
        if name in bones:
            found[name] = _Control(bones[name], bones[name], "body")
    for name in _UPPER:
        if name in bones:
            found[name] = _Control(bones[name], bones[name], "upper")
    for group, bases in _LIMBS.items():
        for side in (".L", ".R"):
            for base in bases:
                control = bones.get(base + "_fk" + side)
                source = next((bones[org + side] for org in _ORG_NAMES.get(base, ("ORG-" + base,))
                               if org + side in bones), None)
                if control is not None:
                    found[control.name] = _Control(control, source or control, group, _SWITCH[group] + side)
    for bone in bones:
        if _FINGER.match(bone.name):
            found[bone.name] = _Control(bone, bones.get("ORG-" + bone.name) or bone, "hand")
    return found


def _is_selected(bone):
    return bool(bone.select) if hasattr(bone, "select") else bool(bone.bone.select)


def _in_part(entry, part):
    if part == "SELECTED":
        return _is_selected(entry.control)
    return entry.group in _PART_GROUPS[part]


def _root_delta(rig):
    """How far the root control has moved the whole character away from rest, in rig space."""
    root = rig.pose.bones.get("root")
    if root is None:
        return Matrix.Identity(4)
    return root.matrix @ root.bone.matrix_local.inverted()


def _hip_height(rig):
    torso = rig.pose.bones.get("torso")
    height = torso.bone.matrix_local.translation.z if torso else 1.0
    return height if height > 1e-3 else 1.0


def leg_length(rig):
    """Hip to ankle along the leg at rest (the ORG thigh and shin, both sides' mean), or None."""
    bones = rig.pose.bones
    legs = [bones["ORG-thigh" + side].bone.length + bones["ORG-shin" + side].bone.length for side in (".L", ".R")
            if "ORG-thigh" + side in bones and "ORG-shin" + side in bones]
    return sum(legs) / len(legs) if legs else None


def body_measures(rig):
    """What a library item keeps of its source's size (field "body", Q-05): the hip height that scales its hip
    offsets and moves, and the leg length."""
    leg = leg_length(rig)
    return {"hip_height": round(_hip_height(rig), 5), "leg": round(leg, 5) if leg else None}


def travel_height(rig, item, limbs):
    """The height an item's hip offsets and moves are scaled by on `rig`. Its own hip height (as always), except
    with IK limbs when the item knows its source's legs: then the source's hip height times the leg ratio, so a
    stride fits this character's legs (Yvonne's hips stand 6 % higher than Changli's on legs of the same length:
    heels), and planted feet stay in reach."""
    source = item.get("body") or {}
    legs = leg_length(rig)
    if limbs == "IK" and source.get("leg") and source.get("hip_height") and legs:
        return source["hip_height"] * legs / source["leg"]
    return _hip_height(rig)


def _rounded(values):
    return [round(float(value), 5) for value in values]


def capture_reader(rig, known=None):
    """A function that returns capture(rig) for the rig as it is when called, with what its rest pose gives worked
    out once (a motion reads every frame; S1-50). The rest directions it returns are the same dict every time."""
    known = known if known is not None else controls(rig)
    parts = [(name, entry.source, entry.source.bone.matrix_local.to_quaternion().inverted())
             for name, entry in known.items()]
    rest = {name: _rounded((entry.source.bone.matrix_local.to_3x3() @ _Y).normalized())
            for name, entry in known.items()}
    torso = rig.pose.bones.get("torso")
    torso_rest = torso.bone.matrix_local.translation if torso is not None else None
    height = _hip_height(rig)

    def read():
        inverse = _root_delta(rig).inverted()
        turns = {name: _rounded((inverse @ source.matrix).to_3x3().normalized().to_quaternion() @ undo)
                 for name, source, undo in parts}
        offset = [0.0, 0.0, 0.0]
        if torso is not None:
            offset = _rounded(((inverse @ torso.matrix).translation - torso_rest) / height)
        return rest, turns, offset

    return read


def capture(rig, known=None):
    """The rig's current pose as (rest directions, turns, hip offset). See the module docstring. `known`: the
    rig's controls() when the caller has them."""
    return capture_reader(rig, known)()


def _placement(rig):
    """Where the whole character stands now: the rig object's world matrix times the root control's move."""
    return rig.matrix_world @ _root_delta(rig)


def placement_parts(rig):
    """(the rig object's world matrix, the root control's move) now: _placement() is their product."""
    return rig.matrix_world.copy(), _root_delta(rig)


def _same_matrix(first, second):
    """Bit for bit (mathutils' == allows a rounding step)."""
    return all(a == b for row_a, row_b in zip(first, second) for a, b in zip(row_a, row_b))


class _Desire:
    """World matrices the named controls must reach to show given turns on this rig, with what the rig's rest pose
    and the item's rest directions give worked out once (S1-50: the same operations in the same order as before,
    so the same numbers). Call it with (turns, hip offset, _placement)."""

    def __init__(self, rig, known, item, names, height=None):
        self.parts = []
        for name in names:
            entry = known[name]
            local = entry.source.bone.matrix_local
            rest = local.to_quaternion()
            # Match this rig's rest direction to the source's first, then give the bone the stored turn.
            swing = (local.to_3x3() @ _Y).normalized().rotation_difference(Vector(item["rest"][name]))
            tail = rest.inverted() @ entry.control.bone.matrix_local.to_quaternion()
            base = entry.control.bone.matrix_local.translation if name == "torso" else None
            self.parts.append((name, swing, rest, tail, base))
        self.height = height if height else _hip_height(rig)

    def __call__(self, turns, offset, delta):
        wanted = {}
        for name, swing, rest, tail, base in self.parts:
            source = Quaternion(turns[name]) @ swing @ rest
            control = source @ tail
            matrix = control.to_matrix().to_4x4()
            if base is not None:
                matrix.translation = base + Vector(offset) * self.height
            wanted[name] = delta @ matrix
        return wanted


def _desired(rig, known, item, turns, offset, names, delta=None):
    """World matrices the named controls must reach to show the given turns on this rig. `delta`: _placement(rig)
    when the caller already has it (else read now)."""
    return _Desire(rig, known, item, names)(turns, offset, _placement(rig) if delta is None else delta)


class _Solver:
    """Temporary goal empties and constraints that turn wanted world matrices into control values."""

    def __init__(self, scene, rig, names, located=("torso",)):
        self.rig = rig
        self.goals, self.constraints, self.controls = {}, [], {}
        self.weight = None   # the influence the constraints have now (setting it costs a pose rebuild: ~7 ms)
        self.placed = {}     # name -> (location, rotation) the goal holds now
        for name in names:
            goal = bpy.data.objects.new("KY Library Goal", None)
            scene.collection.objects.link(goal)
            goal.rotation_mode = "QUATERNION"
            self.goals[name] = goal
            control = rig.pose.bones[name]
            self.controls[name] = control
            for kind in (("COPY_LOCATION", "COPY_ROTATION") if name in located else ("COPY_ROTATION",)):
                constraint = control.constraints.new(kind)
                constraint.name = CONSTRAINT_NAME
                constraint.target = goal
                constraint.owner_space = constraint.target_space = "WORLD"
                self.constraints.append((control, constraint))

    def aim(self, wanted, weight):
        for name, goal in self.goals.items():
            location, rotation = wanted[name].translation, wanted[name].to_quaternion()
            # A goal that stays where it is is not set again (S1-50): fingers that hold still cost nothing.
            place = (tuple(location), tuple(rotation))
            if self.placed.get(name) != place:
                goal.location = location
                goal.rotation_quaternion = rotation
                self.placed[name] = place
        # Only when it changes: the same value set again rebuilt the pose all the same (S1-50, 12 -> 5 ms a frame
        # on Yvonne). Copy Motion keeps 1.0 throughout; a library motion's Ease changes it near both ends.
        if weight != self.weight:
            for _control, constraint in self.constraints:
                constraint.influence = weight
            self.weight = weight

    def read(self):
        values = {}
        for name, control in self.controls.items():
            basis = self.rig.convert_space(pose_bone=control, matrix=control.matrix,
                                           from_space="POSE", to_space="LOCAL")
            values[name] = (basis.translation.copy(), basis.to_quaternion())
        return values

    def close(self):
        for control, constraint in self.constraints:
            control.constraints.remove(constraint)
        goals = list(self.goals.values())
        if goals:
            bpy.data.batch_remove(goals)   # one call: removing 60 objects one by one took ~0.3 s
        self.goals, self.constraints, self.controls, self.placed = {}, [], {}, {}


# ---------------------------------------------------------------- solve rig (MOTION-15)
_BONE_PATH = re.compile(r'pose\.bones\["((?:[^"\\]|\\.)*)"\]')
_DATA_BONE_PATH = re.compile(r'bones\["((?:[^"\\]|\\.)*)"\]')
_TARGET_PAIRS = (("target", "subtarget"), ("pole_target", "pole_subtarget"))


def _bone_name(text):
    return keyops.unescape_identifier(text)


def _bone_drivers(rig):
    """{bone name or None: [driver F-curves]} of the rig object's drivers, by the bone their path writes."""
    found = {}
    for driver in (rig.animation_data.drivers if rig.animation_data is not None else ()):
        match = _BONE_PATH.match(driver.data_path)
        found.setdefault(_bone_name(match.group(1)) if match else None, []).append(driver)
    return found


_IK_LEG_SUBS = ("MCH-thigh_ik", "MCH-shin_ik", "MCH-foot_ik", "toe_ik", "ORG-toe_ik")
_IK_ARM_SUBS = ("MCH-upper_arm_ik", "MCH-forearm_ik", "MCH-hand_ik", "hand_ik")


def _dead_ik_constraint(rig, bone_name, constraint, static, frame=None):
    """True when `static` is set and `constraint` is an IK-branch Copy Transforms on an ORG limb bone whose limb
    switch (`thigh_parent` / `upper_arm_parent`) is frozen in FK (IK_FK == 1.0)."""
    if not static or not bone_name.startswith("ORG-") or constraint.type != "COPY_TRANSFORMS":
        return False
    sub = getattr(constraint, "subtarget", "") or ""
    if not sub.endswith((".L", ".R")):
        return False
    side = sub[-2:]
    bones = rig.pose.bones
    if sub.startswith(_IK_LEG_SUBS):
        sw = bones.get("thigh_parent" + side)
    elif sub.startswith(_IK_ARM_SUBS):
        sw = bones.get("upper_arm_parent" + side)
    else:
        return False
    if sw is None or SWITCH_PROP not in sw:
        return False
    val = _value_at(rig, _switch_path(sw), frame) if frame is not None else float(sw.get(SWITCH_PROP, 0.0))
    return val >= 1.0 - 1e-6


def bone_closure(rig, names, *, static=False, frame=None):
    """(bones, outside): the names of every bone of `rig` whose pose the pose of `names` depends on (the bones
    themselves, their parents, the bones their constraints and drivers read, and the same again for each bone found),
    and the other IDs those constraints and drivers read (objects, meshes, ...). No bpy.ops."""
    bones = rig.pose.bones
    drivers = _bone_drivers(rig)
    need, outside, todo = set(), set(), [name for name in names if name in bones]
    while todo:
        name = todo.pop()
        if name in need or name not in bones:
            continue
        need.add(name)
        bone = bones[name]
        if bone.parent is not None:
            todo.append(bone.parent.name)
        own = [driver.data_path for driver in drivers.get(name, ()) if not driver.mute]
        dead_prefixes = []
        for constraint in bone.constraints:
            prefix = 'pose.bones["%s"].constraints["%s"]' % (keyops.escape_identifier(name),
                                                              keyops.escape_identifier(constraint.name))
            if _dead_ik_constraint(rig, name, constraint, static, frame):
                dead_prefixes.append(prefix)
                continue
            if (constraint.mute or not constraint.enabled or constraint.influence == 0.0) and not any(
                    path.startswith(prefix) for path in own):
                continue   # does nothing, and no driver can make it do something
            for target_attr, sub_attr in _TARGET_PAIRS:
                target = getattr(constraint, target_attr, None)
                if target is None:
                    continue
                if target == rig:
                    sub = getattr(constraint, sub_attr, "")
                    if sub:
                        todo.append(sub)
                elif constraint.enabled and constraint.influence > 0.0:
                    outside.add(target)
            for target in getattr(constraint, "targets", None) or ():
                if target.target == rig:
                    if target.subtarget:
                        todo.append(target.subtarget)
                elif target.target is not None:
                    outside.add(target.target)
        for driver in drivers.get(name, ()):
            if driver.mute or any(driver.data_path.startswith(p) for p in dead_prefixes):
                continue
            for variable in driver.driver.variables:
                for target in variable.targets:
                    if target.id is None:
                        continue
                    if target.id != rig:
                        outside.add(target.id)
                        continue
                    if target.bone_target:
                        todo.append(target.bone_target)
                    todo.extend(_bone_name(m.group(1)) for m in _BONE_PATH.finditer(target.data_path or ""))
    return need, outside


def _resolve_path(obj, path):
    """Resolve an RNA path on `obj`, or None when the target (e.g. a stripped bone) is absent."""
    if not path:
        return obj
    try:
        return obj.path_resolve(path)
    except ValueError:
        return None


def _still(obj):
    """Take the animation off `obj` (action and NLA) so it stops being worked out on every frame; returns what
    put_still() needs to give it back exactly (like copy_motion.stepped does for hidden rigs)."""
    animation = obj.animation_data
    if animation is None or animation.use_tweak_mode:
        return None
    nla = animation.use_nla and len(animation.nla_tracks) > 0
    if animation.action is None and not nla:
        return None
    held = (animation.action, animation.action_slot, animation.use_nla)
    if animation.action is not None:
        animation.action = None
    if nla:
        animation.use_nla = False
    return held


def _put_still(obj, held):
    if held is None:
        return
    action, slot, use_nla = held
    animation = obj.animation_data
    if action is not None and animation.action != action:
        animation.action = action
    if slot is not None and animation.action_slot != slot:
        animation.action_slot = slot
    if animation.use_nla != use_nla:
        animation.use_nla = use_nla


class SolveRig:
    """A stripped copy of a rig that the solver works on (Q-05, audit MOTION-15).

    Blender works out every bone of an armature whenever one goal moves: Yvonne's 848 bones cost about 10 ms a
    frame, although the 60 controls depend on fewer than 250 of them. The copy holds only bone_closure(names) (the
    rest is deleted in Edit Mode on the copy's own armature data), its constraints and drivers point at itself, and
    it carries no Animate marks (it is no character). While it exists the real rig is held still (its action and NLA
    are taken off, put back exactly by close()), so it costs nothing per frame. The copy's pose matches the rig's
    bit for bit (tests compare solved values on both).

    static=True: the copy's own animation is taken off too, its pose frozen as it is now (for a rig that holds
    still over the frames solved, copy_motion._holds_still); otherwise it shares the rig's action and NLA.
    count (static only): that many copies in `objs` (the first is `obj`), the others duplicated from the stripped
    first one: a _Batch solves one frame on each in the same evaluation, and Blender works independent rigs out
    side by side (four copies cost about 1.2 times one on Yvonne).
    When the copy cannot be made safely (a needed bone reads another object, or the active object is in a mode
    other than Object or Pose), `obj` is the rig itself (and `objs` only it) and nothing is changed. Use as a
    context manager or call close() (always)."""

    def __init__(self, context, rig, names, *, static=False, count=1):
        self.rig, self.obj, self.copy, self.held = rig, rig, None, None
        self.objs, self.twins = [rig], []
        self.reason = ""
        need, outside = bone_closure(rig, names, static=static, frame=context.scene.frame_current)
        view_layer = context.view_layer
        active = view_layer.objects.active
        mode = active.mode if active is not None else "OBJECT"
        if outside:
            self.reason = "its controls read %s" % ", ".join(sorted(o.name for o in outside)[:3])
            return
        if mode not in ("OBJECT", "POSE") or rig.library is not None and rig.override_library is None:
            self.reason = "%s is in %s mode" % (active.name, mode.title()) if active else "linked rig"
            return
        if len(need) >= len(rig.pose.bones):
            self.reason = "every bone is needed"
            return
        data = rig.data.copy()
        copy = rig.copy()
        copy.data = data
        copy.name = data.name = "KY Solve %s" % rig.name
        for key in [key for key in copy.keys() if key in (character.GAME_KEY, "gacha_character", pm.ID_PROP)]:
            del copy[key]   # not a character (no picker, no Fast preview snapshot of its own)
        context.scene.collection.objects.link(copy)
        self.copy = copy
        try:
            self._point_at_self(copy, rig)
            self._strip(context, copy, rig, need, active, mode)
            if static:
                self._freeze(copy, rig, context.scene.frame_current)
                animation = copy.animation_data
                if animation is not None:
                    animation.action = None
                    for track in list(animation.nla_tracks):
                        animation.nla_tracks.remove(track)
            for number in range(1, count if static else 1):
                twin = copy.copy()
                twin.data = copy.data.copy()
                twin.name = twin.data.name = "%s %d" % (copy.name, number)
                context.scene.collection.objects.link(twin)
                self.twins.append(twin)
                self._point_at_self(twin, copy)
            self.held = _still(rig)
            context.view_layer.update()
        except BaseException:
            self.close()
            raise
        self.obj = copy
        self.objs = [copy] + self.twins

    @staticmethod
    def _freeze(copy, rig, frame):
        """Give the copy, as plain values, what the rig's action gives on `frame` (its keys may be newer than the
        values Blender last wrote back to the rig: the IK/FK holds a paste has just keyed)."""
        pose_bones = copy.pose.bones
        for curve in keyops.fcurves(rig):
            if curve.mute or not len(curve.keyframe_points):
                continue
            path, index = curve.data_path, curve.array_index
            match = _BONE_PATH.match(path)
            if match and _bone_name(match.group(1)) not in pose_bones:
                continue
            value = curve.evaluate(frame)
            if path.endswith('"]') and '["' in path:
                head, _sep, key = path.rpartition('["')
                owner = _resolve_path(copy, head)
                name = keyops.unescape_identifier(key[:-2])
                if owner is not None and name in owner:
                    old = owner[name]
                    owner[name] = int(round(value)) if isinstance(old, (bool, int)) else float(value)
                continue
            head, _sep, prop = path.rpartition(".")
            owner = _resolve_path(copy, head)
            if owner is None or not hasattr(owner, prop):
                continue
            current = getattr(owner, prop)
            if hasattr(current, "__len__"):
                values = list(current)
                values[index] = value
                setattr(owner, prop, values)
            else:
                setattr(owner, prop, type(current)(value) if isinstance(current, (bool, int)) else value)

    @staticmethod
    def _point_at_self(copy, rig):
        """What on `copy` reads `rig` (bone constraints, object constraints, object and armature drivers) reads
        `copy` instead."""
        data_animation = copy.data.animation_data
        for driver in (data_animation.drivers if data_animation is not None else ()):
            for variable in driver.driver.variables:
                for target in variable.targets:
                    if target.id == rig:
                        target.id = copy
        for bone in copy.pose.bones:
            for constraint in bone.constraints:
                for target_attr, _sub in _TARGET_PAIRS:
                    if getattr(constraint, target_attr, None) == rig:
                        setattr(constraint, target_attr, copy)
                for target in getattr(constraint, "targets", None) or ():
                    if target.target == rig:
                        target.target = copy
        for constraint in copy.constraints:
            if getattr(constraint, "target", None) == rig:
                constraint.target = copy
        for driver in (copy.animation_data.drivers if copy.animation_data is not None else ()):
            for variable in driver.driver.variables:
                for target in variable.targets:
                    if target.id == rig:
                        target.id = copy

    @staticmethod
    def _strip(context, copy, rig, need, active, mode):
        """Delete the bones not in `need` on the copy (Edit Mode on its own armature data), and the drivers of
        the deleted bones; selection, the active object and its mode come back as they were."""
        view_layer = context.view_layer
        # Drivers of the bones that go are taken out first: evaluated without their bone, Blender marks them
        # invalid (and warns about each one).
        animation = copy.animation_data
        for driver in list(animation.drivers if animation is not None else ()):
            match = _BONE_PATH.match(driver.data_path)
            drop = bool(match and _bone_name(match.group(1)) not in need)
            if not drop:
                for var in driver.driver.variables:
                    for tgt in var.targets:
                        if tgt.id == copy and tgt.bone_target and tgt.bone_target not in need:
                            drop = True
                        for m in _BONE_PATH.finditer(tgt.data_path or ""):
                            if tgt.id == copy and _bone_name(m.group(1)) not in need:
                                drop = True
            if drop:
                animation.drivers.remove(driver)
        data_animation = copy.data.animation_data
        for driver in list(data_animation.drivers if data_animation is not None else ()):
            match = _DATA_BONE_PATH.match(driver.data_path)
            if match and _bone_name(match.group(1)) not in need:
                data_animation.drivers.remove(driver)
        for bone in copy.pose.bones:
            if bone.name not in need:
                continue
            for constraint in list(bone.constraints):
                drop_con = False
                for target_attr, sub_attr in _TARGET_PAIRS:
                    sub = getattr(constraint, sub_attr, "") or ""
                    if getattr(constraint, target_attr, None) == copy and (not sub or sub not in need):
                        drop_con = True
                for tgt in getattr(constraint, "targets", None) or ():
                    if tgt.target == copy and (not tgt.subtarget or tgt.subtarget not in need):
                        drop_con = True
                if drop_con:
                    bone.constraints.remove(constraint)
        selected = [obj for obj in view_layer.objects if obj.select_get(view_layer=view_layer)]
        try:
            if active is not None and mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            for obj in selected:
                obj.select_set(False, view_layer=view_layer)
            view_layer.objects.active = copy
            copy.select_set(True, view_layer=view_layer)
            bpy.ops.object.mode_set(mode="EDIT")
            edit = copy.data.edit_bones
            for bone in [bone for bone in edit if bone.name not in need]:
                edit.remove(bone)
            bpy.ops.object.mode_set(mode="OBJECT")
        finally:
            copy.select_set(False, view_layer=view_layer)
            for obj in selected:
                obj.select_set(True, view_layer=view_layer)
            view_layer.objects.active = active
            if active is not None and mode != "OBJECT" and active.mode != mode:
                bpy.ops.object.mode_set(mode=mode)

    def close(self):
        for obj in self.twins + ([self.copy] if self.copy is not None else []):
            data = obj.data
            bpy.data.objects.remove(obj)
            if data is not None and data.users == 0:
                bpy.data.armatures.remove(data)
        self.copy, self.twins = None, []
        if self.held is not None:
            _put_still(self.rig, self.held)
            self.held = None
        self.obj, self.objs = self.rig, [self.rig]

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
        return False


def curve_lookup(rig):
    """{(data path, index): F-curve} of the rig's own channelbag."""
    return {(curve.data_path, curve.array_index): curve for curve in keyops.fcurves(rig)}


def _names_for(rig, known, item, part):
    first = item["frames"][0]
    names = [name for name in first if name in known and name in item["rest"] and _in_part(known[name], part)]
    if not names:
        raise store.LibraryError("This item holds nothing for that part of this character")
    return names


_ROTATION_PROPS = {"QUATERNION": ("rotation_quaternion", 4), "AXIS_ANGLE": ("rotation_axis_angle", 4)}


def rotation_prop(mode):
    """(property, array length) a rotation mode keys: rotation_quaternion, rotation_axis_angle or rotation_euler."""
    return _ROTATION_PROPS.get(mode, ("rotation_euler", 3))


def rotation_channels(owner_path, mode, rotations):
    """{(data path, index): [values per frame]} for rotations (Quaternions, kept on one side frame to frame) in an
    owner's own rotation mode, so it keeps the mode its other keys use (RELIABILITY-08: Copy Motion turned the
    Euler chest and shoulders into quaternions, and their own Euler keys outside the copy stopped working).
    `owner_path`: 'pose.bones["chest"]', or "" for the rig object itself."""
    prop, _width = rotation_prop(mode)
    path = owner_path + "." + prop if owner_path else prop
    if mode == "QUATERNION":
        return {(path, i): [q[i] for q in rotations] for i in range(4)}
    if mode == "AXIS_ANGLE":
        pairs = [q.to_axis_angle() for q in rotations]
        values = [[angle, axis.x, axis.y, axis.z] for axis, angle in pairs]
        return {(path, i): [v[i] for v in values] for i in range(4)}
    eulers, last = [], None
    for q in rotations:
        last = q.to_euler(mode, last) if last is not None else q.to_euler(mode)
        eulers.append(last)
    return {(path, i): [e[i] for e in eulers] for i in range(3)}


def _put_rotation(control, rotation):
    """Pose a control with a Quaternion in its own rotation mode (the closest Euler to the one it has)."""
    mode = control.rotation_mode
    if mode == "QUATERNION":
        control.rotation_quaternion = rotation
    elif mode == "AXIS_ANGLE":
        axis, angle = rotation.to_axis_angle()
        control.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
    else:
        control.rotation_euler = rotation.to_euler(mode, control.rotation_euler)
    return rotation_prop(mode)[0]


def _switch_bones(rig, known, names):
    bones = rig.pose.bones
    wanted = {known[name].switch for name in names if known[name].switch}
    return [bones[name] for name in sorted(wanted) if name in bones and SWITCH_PROP in bones[name]]


def _switch_path(bone):
    return bone.path_from_id('["%s"]' % SWITCH_PROP)


def _value_at(rig, path, frame):
    """A number property's value at `frame` as the rig's action gives it (its fixed value when not keyed)."""
    curve = keyops.find_fcurve(rig, path)
    if curve is not None and len(curve.keyframe_points) and not curve.mute:
        return float(curve.evaluate(frame))
    return float(rig.path_resolve(path))


def _key_switches_from(rig, switches, frame, earlier):
    """A keyed pose switches its limbs to FK from `frame` on (MOTION-V1): CONSTANT keys, the earlier value one frame
    before and FK on the frame, so the frames before keep what they had (one IK_FK = 1 key made every frame FK).
    `earlier`: {bone name: value at frame - 1} read before the pose changed anything. Written like keyframe_insert
    (no owner): posing is the user's own keying."""
    for bone in switches:
        path = _switch_path(bone)
        before = earlier[bone.name]
        frames, values = ([frame - 1, frame], [before, 1.0]) if abs(before - 1.0) > 1e-6 else ([frame], [1.0])
        keyops.write(rig, None, path, 0, frames, values, interpolation="CONSTANT")


def apply_pose(context, rig, item, part="WHOLE", blend=1.0, key=False):
    """Put a library pose on the rig at the current frame. Returns the names of the controls it set."""
    scene = context.scene
    known = controls(rig)
    names = _names_for(rig, known, item, part)
    frame = scene.frame_current
    switches = _switch_bones(rig, known, names)
    # FK before solving, as for a motion (S1-50): the fingers hang below the hand this switch picks.
    if key:
        _key_switches_from(rig, switches, frame,
                           {bone.name: _value_at(rig, _switch_path(bone), frame - 1) for bone in switches})
    for bone in switches:
        bone[SWITCH_PROP] = 1.0
    if switches:
        rig.update_tag()   # a property set from Python reaches the evaluated rig only once the rig is tagged
    solver = _Solver(scene, rig, names)
    try:
        solver.aim(_desired(rig, known, item, item["frames"][0], item["root"][0], names), blend)
        context.view_layer.update()
        values = solver.read()
    finally:
        solver.close()
    for name, (location, rotation) in values.items():
        control = known[name].control
        prop = _put_rotation(control, rotation)   # in its own rotation mode (RELIABILITY-08)
        if name == "torso":
            control.location = location
        if key:
            control.keyframe_insert(prop, frame=frame)
            if name == "torso":
                control.keyframe_insert("location", frame=frame)
    context.view_layer.update()
    return names


# ---------------------------------------------------------------- pasting a motion (copy_motion.apply_steps)
class MotionPlan:
    """What pasting `item` from frame `start` writes on a rig: made by plan_motion(), used by the parts below."""

    def __init__(self, rig, known, names, positions, start, ease, switches):
        self.rig, self.known, self.names = rig, known, names
        self.positions, self.start = positions, start
        self.count = len(positions)
        self.end = start + self.count - 1
        self.ease = ease
        self.ramp = min(max(ease, 0), (self.count - 1) // 2)
        self.switches = switches
        self.height = None      # what hip offsets are scaled by (travel_height; None: the rig's hip height)
        self.seen = []          # solve_steps(reads=...): per frame, {bone: world matrix} of the FK result
        self.stood = []         # per solved frame, (rig world matrix, root move) the goals were placed from
        self.switch_ends = {}   # switch bone -> (value at start, value at end) before the paste (Ease only)

    def paths(self, skip=()):
        """{data path: array length} of the body channels the paste keys."""
        found = {}
        skip = set(skip)
        for name in self.names:
            if name in skip:
                continue
            control = self.known[name].control
            prop, width = rotation_prop(control.rotation_mode)
            found[control.path_from_id(prop)] = width
            if name == "torso":
                found[control.path_from_id("location")] = 3
        return found


def plan_motion(context, rig, item, start, part="WHOLE", ease=6):
    """A MotionPlan for pasting `item` from frame `start`. Raises library_store.LibraryError when the item holds
    nothing for that part of this rig."""
    scene = context.scene
    known = controls(rig)
    names = _names_for(rig, known, item, part)
    fps = scene.render.fps / scene.render.fps_base
    positions = store.resample(len(item["frames"]), item.get("fps", fps), fps)
    return MotionPlan(rig, known, names, positions, start, ease, _switch_bones(rig, known, names))


def queue_switches(writer, scene, plan):
    """Queue the IK/FK switches of the used limbs to FK over the pasted frames, on `writer` (an owned
    keyops.Writer, committed before solving).

    Arms and legs go to FK before the bones are solved, not after: Rigify's ORG hand follows the IK or the FK hand by
    this switch, and the fingers hang below it. Solved under an IK hand that then switches, the fingers land elsewhere
    (Kyoushvi's NTE character was in IK: fingers off by up to 170 deg, 19 Nov 2026).
    Without Ease: a CONSTANT hold (FK from start to end, the earlier values at start-1 and end+1, MOTION-V1), so the
    other frames keep what they had and the keys it covers come back if the paste is cleared. With Ease the switch
    fades over the ramp frames from and back to the values it had at both ends (BEZIER, as before S1-50)."""
    if not plan.switches:
        return
    start, end, ramp = plan.start, plan.end, plan.ramp
    if ramp <= 0:
        for bone in plan.switches:
            writer.hold(_switch_path(bone), 1.0, start, end)
        return
    scene.frame_set(start)
    before = {bone.name: float(bone[SWITCH_PROP]) for bone in plan.switches}
    scene.frame_set(end)
    after = {bone.name: float(bone[SWITCH_PROP]) for bone in plan.switches}
    plan.switch_ends = {bone.name: (before[bone.name], after[bone.name]) for bone in plan.switches}
    for bone in plan.switches:
        points = {start: before[bone.name], start + ramp: 1.0, end - ramp: 1.0, end: after[bone.name]}
        frames = sorted(points)
        writer.keys(_switch_path(bone), 0, frames, [points[frame] for frame in frames], displace=(start, end))


def solve_steps(context, plan, item, progress=None, reads=()):
    """Solve the body on every pasted frame (a generator: one frame per yield). Returns the solved values per frame,
    [{control: (location, rotation)}]. Writes no key; the caller keys them with queue_motion().

    The goals sit where the item's pose puts each control in the world, seen from where the character stands on
    that frame (_placement: the rig object and its root). The constraint strength is how much of the motion shows
    (Ease), the rest is the animation underneath.
    Before S1-50 every frame was evaluated twice: frame_set, then the goals, then a view-layer update. Now the goals
    go up first, placed as on the frame before, and the frame is evaluated once; when the character stands exactly
    where it stood (bit for bit: nothing moved it), the goals were right and the values are the same as the two
    evaluations give. When it moved (a keyed root, an animated object, a Child Of root on a moving target), the
    goals are placed again and evaluated a second time, as before.
    Since Q-05 the solve runs on a SolveRig (the target's needed bones only; the same values). `reads`: more bones
    whose world matrix is recorded on every frame in plan.seen (the FK result the contact pass starts from)."""
    scene, rig, known, names = context.scene, plan.rig, plan.known, plan.names
    records, seen, stands = [], [], []
    desire = _Desire(rig, known, item, names, height=plan.height)
    with SolveRig(context, rig, list(names) + list(reads)) as solve:
        on = solve.obj
        solver = _Solver(scene, on, names)
        try:
            scene.frame_set(plan.start)
            stood = _placement(on)
            for index, position in enumerate(plan.positions):
                turns, offset = store.frame_at(item, position)
                frame = plan.start + index
                weight = store.blend_weight(index, plan.count, plan.ease)
                solver.aim(desire(turns, offset, stood), weight)
                scene.frame_set(frame)
                now = _placement(on)
                if not _same_matrix(now, stood):
                    solver.aim(desire(turns, offset, now), weight)
                    context.view_layer.update()
                    stood = now
                records.append(solver.read())
                stands.append(placement_parts(on))
                if reads:
                    seen.append(world_matrices(on, reads))
                yield progress.step("copying frame %d" % frame) if progress is not None else None
        finally:
            solver.close()
    plan.seen, plan.stood = seen, stands
    return records


def world_matrices(rig, names):
    """{bone name: world matrix} of pose bones as evaluated now."""
    world, bones = rig.matrix_world, rig.pose.bones
    return {name: world @ bones[name].matrix for name in names if name in bones}


# ---------------------------------------------------------------- contact pass (MOTION-06)
# When a sole point or a palm counts as touching, measured on the motion's source in shares of its own size, so the
# same motion gives the same contacts on any body: a sole point this low over the floor and this slow is planted
# (fading out by the second value); a palm this near the hip joint, in half hip widths, rests on the hip.
FOOT_LOW, FOOT_HIGH = 0.008, 0.025     # height over the floor, in hip heights
FOOT_SLOW, FOOT_FAST = 0.25, 0.8       # horizontal speed, in hip heights per second
HAND_NEAR, HAND_FAR = 1.9, 2.9         # palm to hip joint, in half hip widths (fallback when a rig has no body mesh)
HAND_SURF_NEAR, HAND_SURF_FAR = 0.05, 0.12   # palm to outer hip surface (metres): <= 5 cm rests on hip, >= 12 cm free
HAND_SLOW, HAND_FAST = 1.0, 3.0        # palm against the hips, in half hip widths per second (a swing passes by)
PLANTED = 0.5                          # a heel or ball weighing this much (or more) is held where it touched down
SETTLE_SECONDS = 0.12                  # a foot eases into and out of its hold over this long, in the air
SIDES = (".L", ".R")
_MECHANISM = ("MCH-", "ORG-", "DEF-", "VIS")
_ARM_GROUP = re.compile(r"(hand|arm|thumb|f_index|f_middle|f_ring|f_pinky|palm|elbow|shoulder|clavicle)", re.I)
_ANALYTICAL_RAD = 1e-3                 # ~0.06 deg: analytical IK must match SolveRig within this on check frames
_ANALYTICAL_M = 1e-4                   # 0.1 mm: analytical IK location must match SolveRig within this
_BATCH_COUNT = 8                       # twin stripped SolveRigs evaluated side-by-side when batching


def _hip_shell_of(rig, hip_rest, height, half_width):
    """Rest-pose outer hip surface per side ({'.L': dict, '.R': dict}) in armature space, built once from
    Armature-modified meshes of `rig` (ignoring arm/hand vertex groups and distant rear coats/tails). Keeps the
    outermost |x| vertex in each 1 cm (y, z) bin together with its bone weights so posed squats deform the shell."""
    if half_width <= 1e-4 or len(hip_rest) < 2:
        return {}
    pose_bones = rig.pose.bones
    hip_z = sum(v.z for v in hip_rest.values()) / len(hip_rest)
    hip_y = sum(v.y for v in hip_rest.values()) / len(hip_rest)
    z_min, z_max = hip_z - 0.05 * height, hip_z + 0.22 * height
    x_min, x_max = 0.6 * half_width, 3.0 * half_width
    y_max = 2.0 * half_width
    to_rig = rig.matrix_world.inverted()
    bins = {".L": {}, ".R": {}}
    cell = max(0.01, height * 0.01)
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not any(m.type == "ARMATURE" and m.object is rig for m in obj.modifiers):
            continue
        avoid = {g.index for g in obj.vertex_groups if _ARM_GROUP.search(g.name)}
        vgroups = {g.index: g.name for g in obj.vertex_groups if g.name in pose_bones}
        matrix = to_rig @ obj.matrix_world
        mesh = obj.data
        n_verts = len(mesh.vertices)
        if not n_verts:
            continue
        coords = np.empty(n_verts * 3, dtype=np.float64)
        mesh.vertices.foreach_get("co", coords)
        pts = coords.reshape(-1, 3)
        mat_np = np.array(matrix, dtype=np.float64)
        pts = pts @ mat_np[:3, :3].T + mat_np[:3, 3]
        mask = ((pts[:, 2] >= z_min) & (pts[:, 2] <= z_max)
                & (np.abs(pts[:, 0]) >= x_min) & (np.abs(pts[:, 0]) <= x_max)
                & (np.abs(pts[:, 1] - hip_y) <= y_max))
        indices = np.flatnonzero(mask)
        if not len(indices):
            continue
        verts = mesh.vertices
        for idx in indices:
            groups = verts[int(idx)].groups
            if avoid and any(g.group in avoid and g.weight > 0.0 for g in groups):
                continue
            x, y, z = float(pts[idx, 0]), float(pts[idx, 1]), float(pts[idx, 2])
            side = ".L" if x > 0.0 else ".R"
            key = (int(math.floor(y / cell)), int(math.floor(z / cell)))
            prev = bins[side].get(key)
            if prev is None or abs(x) > abs(prev[0]):
                mine = [(vgroups[g.group], float(g.weight)) for g in groups if g.group in vgroups and g.weight > 0.0]
                bins[side][key] = (x, y, z, mine)
    out = {}
    for side, cells in bins.items():
        if not cells:
            continue
        entries = list(cells.values())
        rest = np.array([(x, y, z) for x, y, z, _w in entries], dtype=np.float64).reshape(-1, 3)
        bones = sorted({n for _x, _y, _z, w in entries for n, _wt in w})
        bidx = {n: i for i, n in enumerate(bones)}
        weights = np.zeros((len(rest), len(bones)), dtype=np.float64)
        for row, (_x, _y, _z, w_list) in enumerate(entries):
            total = sum(wt for _n, wt in w_list)
            if total > 0.0:
                for bname, wt in w_list:
                    weights[row, bidx[bname]] += wt / total
        out[side] = {
            "rest": rest,
            "homo": np.c_[rest, np.ones(len(rest))],
            "bones": bones,
            "weights": weights,
            "unweighted": np.maximum(0.0, 1.0 - weights.sum(axis=1, keepdims=True)),
        }
    return out


def _ramp(value, full, none):
    """1 at or below `full`, 0 at or above `none`, smoothstep between (numpy arrays)."""
    t = np.clip((none - np.asarray(value, dtype=np.float64)) / (none - full), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _toe_org(bones, side):
    return next((bones[name + side] for name in _ORG_NAMES["toe"] if name + side in bones), None)


class Body:
    """What the contact pass measures on a rig's rest pose: per side the sole points (heel, ball, toe tip) in their
    bone's frame, the palm in the hand's frame and the hip joint; the floor (rig space height of the lowest rest
    sole point), the hip height and half the hip width. A side whose bones are missing is left out."""

    def __init__(self, rig):
        bones = rig.pose.bones
        self.height = _hip_height(rig)
        self.feet, self.hands, self.hip = {}, {}, {}
        rest, lows = {}, []
        for side in SIDES:
            foot, thigh, toe = bones.get("ORG-foot" + side), bones.get("ORG-thigh" + side), _toe_org(bones, side)
            heel = bones.get("ORG-heel.02" + side)
            if thigh is not None:
                self.hip[side] = thigh.name
            if foot is None or toe is None:
                continue
            ball, tip = toe.bone.head_local.copy(), toe.bone.tail_local.copy()
            if heel is not None:
                heel_point = (heel.bone.head_local + heel.bone.tail_local) / 2.0
                lows.append(heel_point.z)
            else:
                heel_point = foot.bone.head_local.copy()
            lows += [ball.z, tip.z]
            rest[side] = (foot, toe, heel_point, ball, tip)
        self.floor = min(lows) if lows else 0.0
        for side, (foot, toe, heel_point, ball, tip) in rest.items():
            heel_point.z = ball.z = self.floor
            tip.z = max(tip.z, self.floor)
            self.feet[side] = {"foot": foot.name, "toe": toe.name,
                               "heel": foot.bone.matrix_local.inverted() @ heel_point,
                               "ball": toe.bone.matrix_local.inverted() @ ball,
                               "tip": toe.bone.matrix_local.inverted() @ tip}
        for side in SIDES:
            hand = bones.get("ORG-hand" + side)
            if hand is not None and side in self.hip:
                self.hands[side] = {"hand": hand.name, "palm": Vector((0.0, hand.bone.length * 0.5, 0.0))}
        hips = next((bones[name] for name in ("ORG-spine", "hips", "torso") if name in bones), None)
        self.hips = hips.name if hips is not None else None
        self.hips_rest = hips.bone.matrix_local.inverted() if hips is not None else Matrix.Identity(4)
        both = [bones[self.hip[side]].bone.head_local for side in SIDES if side in self.hip]
        self.half_width = (both[0] - both[1]).length / 2.0 if len(both) == 2 else 0.0
        self.hip_rest = {side: bones[self.hip[side]].bone.head_local.copy() for side in SIDES if side in self.hip}
        self.hip_shell = _hip_shell_of(rig, self.hip_rest, self.height, self.half_width)
        self.shell_bones = sorted({n for sh in self.hip_shell.values() for n in sh["bones"]})
        self._bone_rest_inv = {n: bones[n].bone.matrix_local.inverted() for n in self.shell_bones if n in bones}
        for name in (self.hips, "ORG-spine.001") + tuple(self.hip.values()):
            if name and name in bones:
                self._bone_rest_inv[name] = bones[name].bone.matrix_local.inverted()
        self._shell_proxies = {}
        for name in self.shell_bones:
            proxy = None
            if name.startswith("DEF-"):
                stem = name[4:]
                for cand in ("ORG-" + stem, "ORG-" + re.sub(r"\.\d+$", "", stem)):
                    if cand in bones:
                        proxy = cand
                        break
            if proxy is None:
                cur = bones[name].bone.parent if name in bones else None
                while cur is not None:
                    if cur.name in self._bone_rest_inv:
                        proxy = cur.name
                        break
                    if cur.name.startswith("DEF-") and ("ORG-" + cur.name[4:]) in bones:
                        proxy = "ORG-" + cur.name[4:]
                        break
                    cur = cur.parent
            if proxy and proxy in bones:
                self._bone_rest_inv.setdefault(proxy, bones[proxy].bone.matrix_local.inverted())
                self._shell_proxies[name] = proxy
        self._extra_hip_bones = [n for n in ("ORG-spine.001",) if n in bones]

    def deformed_shell(self, side, hips_frame, matrices=None):
        """Outer hip surface points on `side` in rest-aligned hips space, linear-blend skinned by `matrices`
        ({bone_name: world_matrix}) when available (falls back to rest shell if static or unposed)."""
        info = self.hip_shell.get(side)
        if info is None:
            return None
        rest = info["rest"]
        if not matrices or not info["bones"] or hips_frame is None:
            return rest
        hips_inv = hips_frame.inverted()
        deforms = []
        moved = False
        ident = Matrix.Identity(4)
        for bname in info["bones"]:
            src = bname if bname in matrices else self._shell_proxies.get(bname)
            if src is None or src not in matrices or src not in self._bone_rest_inv:
                deforms.append(None)
                continue
            mat = hips_inv @ matrices[src] @ self._bone_rest_inv[src]
            if not moved and any(abs(mat[r][c] - ident[r][c]) > 1e-4 for r in range(3) for c in range(4)):
                moved = True
            deforms.append(np.array(mat, dtype=np.float64))
        if not moved:
            return rest
        homo = info["homo"]
        weights = info["weights"]
        out = info["unweighted"] * rest
        for col, deform in enumerate(deforms):
            w_col = weights[:, col:col + 1]
            if deform is None:
                out = out + w_col * rest
            else:
                out = out + w_col * (homo @ deform.T)[:, :3]
        return out

    def hip_surface_hit(self, side, p_rest, scale, hips_frame=None, matrices=None):
        """Given palm position `p_rest` in rest-aligned hip space, return (signed_gap_m, y_share, z_share, out_dir)
        against this character's posed outer hip shell on `side` (or None when no shell exists)."""
        shell = self.deformed_shell(side, hips_frame, matrices)
        hip = self.hip_rest.get(side)
        if shell is None or not len(shell) or hip is None or self.half_width <= 1e-4:
            return None
        sign = 1.0 if side == ".L" else -1.0
        pt = np.array((p_rest.x, p_rest.y, p_rest.z), dtype=np.float64)
        deltas = pt - shell
        dists = np.linalg.norm(deltas, axis=1)
        idx = int(np.argmin(dists))
        q = shell[idx]
        dist = float(dists[idx])
        dist_m = dist * scale
        # Check if palm sits inside the outer shell at the nearest shell point
        inside = (pt[0] * sign) < abs(float(q[0])) - 1e-3 and abs(pt[2] - hip.z) < 0.22 * self.height
        if inside:
            signed_m = -dist_m
            out_dir = (sign, 0.0, 0.0)
        else:
            signed_m = dist_m
            if dist > 1e-4:
                vec = deltas[idx] / dist
                out_dir = (float(vec[0]), float(vec[1]), float(vec[2]))
            else:
                out_dir = (sign, 0.0, 0.0)
        y_share = float((q[1] - hip.y) / self.half_width)
        z_share = float((q[2] - hip.z) / self.height)
        return signed_m, y_share, z_share, out_dir

    def hip_surface_target(self, side, gap_m, y_share, z_share, out_dir, scale, hips_frame=None, matrices=None):
        """Desired palm position in rest-aligned hip space on `side` at relative `(y_share, z_share)` and
        clearance `gap_m` (metres) outside this character's posed outer hip shell."""
        shell = self.deformed_shell(side, hips_frame, matrices)
        hip = self.hip_rest.get(side)
        if shell is None or not len(shell) or hip is None or self.half_width <= 1e-4:
            return None
        sign = 1.0 if side == ".L" else -1.0
        y_tgt = hip.y + y_share * self.half_width
        z_tgt = hip.z + z_share * self.height
        # Pick the outermost shell point in a small (y, z) window around (y_tgt, z_tgt)
        win = shell[(np.abs(shell[:, 2] - z_tgt) <= 0.025 / scale)
                    & (np.abs(shell[:, 1] - y_tgt) <= 0.035 / scale)]
        if len(win):
            q = win[int(np.argmax(win[:, 0] * sign))]
        else:
            d2 = (shell[:, 2] - z_tgt) ** 2 + 0.5 * (shell[:, 1] - y_tgt) ** 2
            q = shell[int(np.argmin(d2))]
        normal = np.array(out_dir, dtype=np.float64)
        n_len = float(np.linalg.norm(normal))
        normal = normal / n_len if n_len > 1e-6 else np.array((sign, 0.0, 0.0))
        if normal[0] * sign < 0.2:   # keep clearance pointing outward from the hip
            normal = np.array((sign, 0.0, 0.0))
        target = q + normal * (gap_m / scale)
        # One-step clearance check against the whole side shell so a sloped skirt bulge never intrudes
        if gap_m >= 0.0:
            deltas = target - shell
            dists = np.linalg.norm(deltas, axis=1)
            nearest = int(np.argmin(dists))
            have_m = float(dists[nearest]) * scale
            if have_m < gap_m - 0.0015:
                push = deltas[nearest]
                p_len = float(np.linalg.norm(push))
                push_dir = push / p_len if p_len > 1e-6 else np.array((sign, 0.0, 0.0))
                target = shell[nearest] + push_dir * (gap_m / scale)
        return Vector((float(target[0]), float(target[1]), float(target[2])))

    def reads(self):
        names = {self.hips} if self.hips else set()
        for entry in self.feet.values():
            names |= {entry["foot"], entry["toe"]}
        for entry in self.hands.values():
            names.add(entry["hand"])
        return sorted(names | set(self.hip.values()) | set(self._extra_hip_bones))

    def source_reads(self):
        """Like reads() plus every bone weighting the outer hip shell (for Capture on the full source rig)."""
        return sorted(set(self.reads()) | set(self.shell_bones))

    def points(self, matrices):
        """World points of one frame from {bone: world matrix}: "heel.L", "ball.L", "tip.L", "palm.L", "hip.L"
        (and .R) as Vectors, and "hips": the hips' world matrix."""
        out = {}
        for side, entry in self.feet.items():
            foot, toe = matrices.get(entry["foot"]), matrices.get(entry["toe"])
            if foot is not None and toe is not None:
                out["heel" + side] = foot @ entry["heel"]
                out["ball" + side] = toe @ entry["ball"]
                out["tip" + side] = toe @ entry["tip"]
        for side, entry in self.hands.items():
            if entry["hand"] in matrices:
                out["palm" + side] = matrices[entry["hand"]] @ entry["palm"]
        for side, name in self.hip.items():
            if name in matrices:
                out["hip" + side] = matrices[name].translation.copy()
        if self.hips in matrices:   # the hips' turn away from rest, in the world: rig axes as at rest
            out["hips"] = matrices[self.hips] @ self.hips_rest
        if self.shell_bones:
            bones = {name: matrices[name] for name in self.shell_bones if name in matrices}
            if bones:
                out["_bones"] = bones
        return out

    def scales(self, scale):
        """(sideways, other) metres per offset unit of a palm on the hip: half the hip width across, the hip
        height up and front to back."""
        return self.half_width * scale, self.height * scale


def _speeds(points, fps):
    """Horizontal speed of a point per frame (the mean of the steps into and out of it), in units per second."""
    points = np.asarray(points, dtype=np.float64)
    if len(points) < 2:
        return np.zeros(len(points))
    steps = np.linalg.norm(np.diff(points[:, :2], axis=0), axis=1) * fps
    return np.r_[steps[0], (steps[:-1] + steps[1:]) / 2.0, steps[-1]]


def contact_signals(body, frames, fps, floor, scale):
    """The contacts of a motion read off its source (library item field "contacts", schema 1): per foot side the
    weight (0..1) of the heel and of the ball being planted on every frame, per hand side the weight of the palm
    resting on that side's hip and its offset from the hip joint in the hips' frame, in half hip widths.
    `frames`: [Body.points()] per frame; `floor`: the floor's world height; `scale`: metres per rig unit."""
    height = body.height * scale
    half, tall = body.scales(scale)
    feet, hands = {}, {}
    for side in body.feet:
        if not all("heel" + side in points for points in frames):
            continue
        entry = {}
        for part in ("heel", "ball"):
            spots = np.array([tuple(points[part + side]) for points in frames])
            weight = (_ramp((spots[:, 2] - floor) / height, FOOT_LOW, FOOT_HIGH)
                      * _ramp(_speeds(spots, fps) / height, FOOT_SLOW, FOOT_FAST))
            entry[part] = [round(float(value), 3) for value in weight]
        feet[side] = entry
    for side in body.hands:
        if half <= 0.0 or not all("palm" + side in p and "hip" + side in p and "hips" in p for p in frames):
            continue
        offsets, rel_tall, distances, surfaces, surf_dists = [], [], [], [], []
        has_shell = side in body.hip_shell and len(body.hip_shell[side]["rest"]) > 0
        hip_rest = body.hip_rest.get(side)
        for points in frames:
            turn = points["hips"].to_3x3().normalized()
            gap = turn.inverted() @ (points["palm" + side] - points["hip" + side])
            offset = Vector((gap.x / half, gap.y / tall, gap.z / tall))
            offsets.append([round(offset.x, 4), round(offset.y, 4), round(offset.z, 4)])
            rel_tall.append((gap.x / tall, gap.y / tall, gap.z / tall))
            distances.append(gap.length / half)
            if has_shell and hip_rest is not None:
                p_rest = points["hips"].inverted() @ points["palm" + side]
                # Outside vertical/depth band around the hips: skip deformed skinning (fast path for walks/dances)
                in_band = (hip_rest.z - 0.08 * body.height <= p_rest.z <= hip_rest.z + 0.25 * body.height
                           and abs(p_rest.y - hip_rest.y) <= 2.5 * body.half_width)
                near_x = abs(p_rest.x) <= 4.5 * body.half_width
                hit = body.hip_surface_hit(side, p_rest, scale, points["hips"],
                                           points.get("_bones") if (in_band and near_x) else None)
                signed_m, y_s, z_s, (nx, ny, nz) = hit
                surfaces.append([round(signed_m, 4), round(y_s, 4), round(z_s, 4),
                                 round(nx, 4), round(ny, 4), round(nz, 4)])
                surf_dists.append(max(0.0, signed_m) if in_band else HAND_SURF_FAR + 1.0)
        moving = np.array(rel_tall if has_shell else offsets, dtype=np.float64)
        speed = np.zeros(len(moving))
        if len(moving) > 1:   # how fast the palm moves against the hips (the mean of the steps in and out)
            steps = np.linalg.norm(np.diff(moving, axis=0), axis=1) * fps
            speed = np.r_[steps[0], (steps[:-1] + steps[1:]) / 2.0, steps[-1]]
        near_w = (_ramp(surf_dists, HAND_SURF_NEAR, HAND_SURF_FAR) if has_shell
                  else _ramp(distances, HAND_NEAR, HAND_FAR))
        weight = near_w * _ramp(speed, HAND_SLOW, HAND_FAST)
        entry = {"weight": [round(float(value), 3) for value in weight], "offset": offsets}
        if surfaces:
            entry["surface"] = surfaces
        hands[side] = entry
    return {"schema": 1, "feet": feet, "hands": hands}


class _IKLimb:
    """One arm or leg's Rigify IK set: the controls the contact pass keys and what they are posed from."""

    def __init__(self, rig, kind, side):
        bones = rig.pose.bones
        self.kind, self.side = kind, side
        if kind == "leg":
            self.base, self.end, self.tail = "thigh_ik" + side, "foot_ik" + side, "toe_ik" + side
            toe = _toe_org(bones, side)
            self.orgs = ["ORG-thigh" + side, "ORG-shin" + side, "ORG-foot" + side, toe.name if toe else ""]
            self.extras = ["foot_heel_ik" + side, "foot_spin_ik" + side]
            self.pole, self.switch, self.fk = "thigh_ik_target" + side, "thigh_parent" + side, "thigh_fk" + side
            self.chain_end = "MCH-shin_ik" + side
        else:
            self.base, self.end, self.tail = "upper_arm_ik" + side, "hand_ik" + side, ""
            self.orgs = ["ORG-upper_arm" + side, "ORG-forearm" + side, "ORG-hand" + side, ""]
            self.extras = []
            self.pole, self.switch, self.fk = ("upper_arm_ik_target" + side, "upper_arm_parent" + side,
                                               "upper_arm_fk" + side)
            self.chain_end = "MCH-forearm_ik" + side
        self.tail = self.tail if self.tail in bones and self.orgs[3] in bones else ""
        self.extras = [name for name in self.extras if name in bones]
        switch = bones.get(self.switch)
        self.ok = (all(name in bones for name in (self.base, self.end, self.chain_end) + tuple(self.orgs[:3]))
                   and switch is not None and SWITCH_PROP in switch)
        self.use_pole = bool(self.ok and switch.get("pole_vector", False) and self.pole in bones)

    def controls(self):
        found = [self.base, self.end] + ([self.tail] if self.tail else []) + ([self.pole] if self.use_pole else [])
        return found

    def located(self):
        return [self.end] + ([self.pole] if self.use_pole else [])


class ContactPlan:
    """Which limbs a paste writes in IK and what the FK solve must record for them (plan.seen): made before the
    solve by contact_plan()."""

    def __init__(self, rig, names, kinds=("leg", "arm")):
        self.body = Body(rig)
        bones = rig.pose.bones
        self.limbs = []
        for kind, base in (("leg", "thigh_fk"), ("arm", "upper_arm_fk")):
            if kind not in kinds:   # a limb kind left out stays in FK (the VMD import keeps MMD's FK arms)
                continue
            for side in SIDES:
                limb = _IKLimb(rig, kind, side)
                if limb.ok and base + side in names:
                    self.limbs.append(limb)
        controls = [name for limb in self.limbs for name in limb.controls()]
        need, _outside = bone_closure(rig, controls)
        ik = set(controls) | {name for limb in self.limbs for name in limb.extras}
        # Everything the IK controls hang on that is posed by hand (not a mechanism bone): posed on the IK solve
        # rig as the FK solve left it, so the IK parents sit exactly where they will be.
        # A bone that itself follows an IK control (Endfield's shoulder_driver tracks hand_ik for Auto Shoulder) is
        # left to the rig: held where the FK solve had it, it would sit where the IK control was before the paste.
        self.posed = sorted(name for name in need if name not in ik and not name.startswith(_MECHANISM)
                            and not ik & bone_closure(rig, [name])[0])
        # Exclude FK controls of limbs switched to IK and fingers (fingers hang under ORG-hand, whose orientation
        # hand_ik preserves directly). Only true IK-dependent body controls (e.g. Auto Shoulder's shoulder.L/R) stay.
        ik_limb_fk = {base + "_fk" + limb.side for limb in self.limbs for base in _LIMBS[limb.kind]}
        self.followers = sorted(name for name in names
                                if name not in ik and name not in ik_limb_fk and not _FINGER.match(name)
                                and ik & bone_closure(rig, [name])[0])
        self.posed = [name for name in self.posed if name not in self.followers]
        # Include IK parent-switch targets (e.g. root.002) and limb parent anchors so the analytical IK solver has
        # every parent's world matrix from Pass 1.
        extra_reads = set()
        for limb in self.limbs:
            for cname in (limb.end, limb.base):
                pb = bones.get(cname)
                par = pb.parent if pb is not None else None
                if par is None:
                    continue
                if par.parent is not None:
                    extra_reads.add(par.parent.name)
                    if par.parent.parent is not None:
                        extra_reads.add(par.parent.parent.name)
                for con in par.constraints:
                    for tgt in getattr(con, "targets", ()) or ():
                        if tgt.target == rig and tgt.subtarget:
                            extra_reads.add(tgt.subtarget)
                    if getattr(con, "target", None) == rig and getattr(con, "subtarget", ""):
                        extra_reads.add(con.subtarget)
                if par.parent is not None:
                    for con in par.parent.constraints:
                        if getattr(con, "target", None) == rig and getattr(con, "subtarget", ""):
                            extra_reads.add(con.subtarget)
        for fname in self.followers:
            pb = bones.get(fname)
            par = pb.parent if pb is not None else None
            if par is not None and par.parent is not None:
                extra_reads.add(par.parent.name)
        orgs = {name for limb in self.limbs for name in limb.orgs if name}
        self.reads = sorted((set(self.body.reads()) | orgs | set(self.posed) | set(self.followers) | extra_reads)
                            & set(bones.keys()))

    def __bool__(self):
        return bool(self.limbs)


def contact_plan(rig, names, kinds=("leg", "arm")):
    """A ContactPlan for the controls `names` a paste solves (empty when no limb can be written in IK). `kinds`:
    the limbs that end in IK ("leg", "arm"); the others stay in FK."""
    return ContactPlan(rig, names, kinds)


def _series_at(values, positions):
    values = np.asarray(values, dtype=np.float64)
    index = np.arange(len(values))
    if values.ndim == 1:
        return np.interp(positions, index, values)
    return np.stack([np.interp(positions, index, values[:, c]) for c in range(values.shape[1])], axis=1)


def _detected_feet(body, points, fps, floor, scale):
    """Foot weights read off the target's own FK result, for items saved before Q-05 (no "contacts"): the same
    rule as contact_signals with a wider speed band (an FK retarget on different leg lengths already drifts slightly
    during stance) and each foot's lowest point in the clip as its floor."""
    out = {}
    for side in body.feet:
        lowest = min(min(p["heel" + side].z, p["ball" + side].z) for p in points)
        out[side] = {}
        height = body.height * scale
        for part in ("heel", "ball"):
            spots = np.array([tuple(p[part + side]) for p in points])
            out[side][part] = (_ramp((spots[:, 2] - lowest) / height, FOOT_LOW, FOOT_HIGH)
                               * _ramp(_speeds(spots, fps) / height, FOOT_SLOW * 2.0, FOOT_FAST * 2.0))
    return out


def _runs(mask):
    """[(first, last)] index stretches where `mask` is true."""
    found, first = [], None
    for index, on in enumerate(mask):
        if on and first is None:
            first = index
        if first is not None and (not on or index == len(mask) - 1):
            found.append((first, index if on else index - 1))
            first = None
    return found


def _stance_shift(heel, ball, heel_weight, ball_weight, floor, settle):
    """Per frame, how far to move a foot (n, 3) so that its planted point stays where it touched down, on the floor.
    A stretch of frames where the heel or the ball weighs PLANTED or more is planted: the heel is held while it
    weighs at least as much as the ball, then the ball, each from the frame it takes over, where the moved foot has
    it then (so the hand-over does not jump). Inside the stretch the foot is held fully; it eases into and out of
    the hold over `settle` frames before touch-down and after lift-off, while it is in the air (never over more than
    half the frames between two holds), so a planted foot does not slide."""
    count = len(heel)
    shift = np.zeros((count, 3))
    runs = _runs(np.maximum(heel_weight, ball_weight) >= PLANTED)
    for first, last in runs:
        pin, held = None, np.zeros(3)
        for index in range(first, last + 1):
            now = "heel" if heel_weight[index] >= ball_weight[index] else "ball"
            spot = heel[index] if now == "heel" else ball[index]
            if now != pin:
                prev = (heel[index - 1] if now == "heel" else ball[index - 1]) if pin is not None else spot
                anchor = prev + held   # where the moved foot already had this point at hand-over (no one-frame slip)
                anchor[2] = floor
                pin = now
            shift[index] = anchor - spot
            held = shift[index]
    eased = shift.copy()
    for number, (first, last) in enumerate(runs):
        before = first - (runs[number - 1][1] + 1 if number else 0)   # air frames before this hold
        after = (runs[number + 1][0] if number + 1 < len(runs) else count) - last - 1
        into = min(settle, before // 2 if number else before)
        out = min(settle, after // 2 if number + 1 < len(runs) else after)
        lift = max(0.0, float(np.max(shift[first:last + 1, 2])))
        air_first = shift[first].copy()
        air_first[2] = lift
        air_last = shift[last].copy()
        air_last[2] = lift
        for step in range(1, into + 1):
            eased[first - step] += air_first * _smoothstep(1.0 - step / (into + 1.0))
        for step in range(1, out + 1):
            eased[last + step] += air_last * _smoothstep(1.0 - step / (out + 1.0))
    return eased


def _smoothstep(t):
    return t * t * (3.0 - 2.0 * t)


def _toe_lift(ball, tip, axis, floor):
    """The turn (radians) about `axis` through `ball` that puts `tip` back on the floor, smallest first; 0 when the
    tip is not below it."""
    if tip.z >= floor:
        return 0.0
    v = tip - ball
    a = axis.normalized()
    along = a.dot(v)
    cos_part = v.z - a.z * along
    sin_part = a.cross(v).z
    constant = ball.z + a.z * along - floor
    reach = math.hypot(cos_part, sin_part)
    if reach < 1e-9 or abs(constant) > reach:
        return 0.0
    phase = math.atan2(sin_part, cos_part)
    spread = math.acos(max(-1.0, min(1.0, -constant / reach)))
    options = [phase + spread, phase - spread]
    options = [(angle + math.pi) % (2.0 * math.pi) - math.pi for angle in options]
    return min(options, key=abs)


def _level_feet(rig, limbs, seen, item, positions, final):
    """Turn each IK foot and toe of `seen` (world matrices per frame) by the source's turn away from its own rest
    pose, on this rig's rest pose, keeping the ankle where the FK result has it. The FK retarget points a bone
    along the source's rest direction (pose_library's rest matching), which tips a foot whose rest pitch differs
    (Yvonne's foot is 18 degrees steeper than Changli's): a flat foot of the source then digs its toes in. Turned
    from its own rest, a sole flat on the source's floor is flat on this one."""
    bones = rig.pose.bones
    legs = [limb for limb in limbs if limb.kind == "leg"]
    if not legs or not item.get("frames"):
        return
    for index, position in enumerate(positions):
        turns, _offset = store.frame_at(item, position)
        place = final[index].to_quaternion()
        frame = seen[index]
        for limb in legs:
            foot_name, toe_name = limb.orgs[2], limb.orgs[3]
            foot_turn = turns.get("foot_fk" + limb.side)
            if foot_turn is None or foot_name not in frame:
                continue
            old = frame[foot_name]
            size = old.to_scale()
            foot = Matrix.LocRotScale(old.translation, place @ Quaternion(foot_turn)
                                      @ bones[foot_name].bone.matrix_local.to_quaternion(), size)
            frame[foot_name] = foot
            toe_turn = turns.get("toe_fk" + limb.side)
            if toe_name and toe_name in frame:
                head = foot @ Vector((0.0, bones[foot_name].bone.length, 0.0))
                rotation = (place @ Quaternion(toe_turn) @ bones[toe_name].bone.matrix_local.to_quaternion()
                            if toe_turn is not None else foot.to_quaternion() @ (
                                bones[foot_name].bone.matrix_local.to_quaternion().inverted()
                                @ bones[toe_name].bone.matrix_local.to_quaternion()))
                frame[toe_name] = Matrix.LocRotScale(head, rotation, frame[toe_name].to_scale())


def _reach_lift(hip, ankle, length):
    """How far straight up `ankle` must rise to be within `length` of `hip` (0 when it already is, or when no rise
    can bring it there)."""
    across = math.hypot(ankle.x - hip.x, ankle.y - hip.y)
    if across >= length:
        return 0.0
    lowest = hip.z - math.sqrt(length * length - across * across)
    return max(0.0, lowest - ankle.z)


def _reach_turn(hip, ankle, pivot, axis, length):
    """The smallest turn (1 degree steps, up to 60 either way) about `axis` through `pivot` that brings `ankle`
    within `length` of `hip`, as a 4x4 matrix; the turn that brings it closest when none does; None when no turn
    brings it closer."""
    axis = axis.normalized()
    best, best_distance = None, (ankle - hip).length
    for step in range(1, 61):
        for sign in (1.0, -1.0):
            turn = (Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(step * sign), 4, axis)
                    @ Matrix.Translation(-pivot))
            distance = ((turn @ ankle) - hip).length
            if distance <= length:
                return turn
            if distance < best_distance:
                best, best_distance = turn, distance
    return best


def _relative(world, rest_from, rest_to):
    """The world matrix of a bone that sits on another as their rest matrices do: world @ rest_from^-1 @ rest_to."""
    return world @ rest_from.inverted() @ rest_to


class ContactResult:
    """What contact_steps() worked out: per IK control its (location, rotation) per frame, the limbs, and per limb
    how far its IK chain ends from its goal on the worst frame ({"leg.L": (metres, frame)}: a goal out of reach)."""

    def __init__(self, limbs, values, extras, misses):
        self.limbs, self.values, self.extras, self.misses = limbs, values, extras, misses

    @property
    def worst(self):
        return max((miss for miss, _frame in self.misses.values()), default=0.0)


def _has_active_constraints(bone):
    """True when `bone` carries any constraint (other than _Solver's own) that actually acts (an empty Child Of
    with target=None does not)."""
    for con in bone.constraints:
        if con.name.startswith(CONSTRAINT_NAME) or con.mute or not con.enabled or con.influence <= 1e-6:
            continue
        if con.type == "ARMATURE":
            if any(t.target is not None and t.weight > 1e-6 for t in con.targets):
                return True
            continue
        if hasattr(con, "target") and con.target is None:
            continue
        return True
    return False


def _damped_track_y(pre_mat, target_pos, influence=1.0):
    """Pose matrix after Blender's DAMPED_TRACK (TRACK_Y) constraint toward `target_pos` (pose space)."""
    head = pre_mat.translation
    vec = target_pos - head
    if vec.length < 1e-9 or influence <= 1e-6:
        return pre_mat.copy()
    cur_y = pre_mat.to_3x3().col[1].normalized()
    delta = cur_y.rotation_difference(vec.normalized())
    if influence < 1.0 - 1e-6:
        delta = Quaternion().slerp(delta, influence)
    return Matrix.LocRotScale(head, delta @ pre_mat.to_quaternion(), pre_mat.to_scale())


def _quat_angle(first, second):
    return 2.0 * math.acos(min(1.0, abs(first.dot(second))))


_LOC_INDEX = {"LOC_X": 0, "LOC_Y": 1, "LOC_Z": 2}
_ARITHMETIC = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
_SIGNS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


class _NotArithmetic(ValueError):
    pass


def _arithmetic(expression, names):
    """The value of a driver expression made only of numbers, the variables in `names`, + - * / and brackets, or
    None for anything else. The file's Python is never run (a driver expression comes from the .blend file, and
    Blender itself runs one only with Auto Run Python Scripts allowed)."""
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        return None

    def value(node):
        if isinstance(node, ast.Expression):
            return value(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in names:
            return float(names[node.id])
        if isinstance(node, ast.BinOp) and type(node.op) in _ARITHMETIC:
            return _ARITHMETIC[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SIGNS:
            return _SIGNS[type(node.op)](value(node.operand))
        raise _NotArithmetic(ast.dump(node)[:60])
    try:
        return value(tree)
    except (_NotArithmetic, ZeroDivisionError, OverflowError):
        return None


def _linear_loc_driver(on, target_bone_name, ik_end_names):
    """Extract (ik_name, 3x3 matrix, 3-vector offset) when `target_bone_name.location[0..2]` is driven linearly by
    one IK end control's local location (e.g. Endfield's MCH-shoulder_hand driven by hand_ik), or None."""
    if on.animation_data is None:
        return None
    prefix = 'pose.bones["%s"].location' % keyops.escape_identifier(target_bone_name)
    by_idx = {d.array_index: d for d in on.animation_data.drivers if not d.mute and d.data_path == prefix}
    if len(by_idx) != 3 or set(by_idx) != {0, 1, 2}:
        return None
    ik_source = None
    rows = []
    offsets = []
    for axis in (0, 1, 2):
        drv = by_idx[axis].driver
        if drv.type != "SCRIPTED":
            return None
        var_axis = {}
        for var in drv.variables:
            if var.type != "TRANSFORMS" or not len(var.targets):
                return None
            tgt = var.targets[0]
            if (tgt.id != on or tgt.bone_target not in ik_end_names or tgt.transform_space != "LOCAL_SPACE"
                    or tgt.transform_type not in _LOC_INDEX):
                return None
            if ik_source is None:
                ik_source = tgt.bone_target
            elif ik_source != tgt.bone_target:
                return None
            var_axis[var.name] = _LOC_INDEX[tgt.transform_type]
        b_val = _arithmetic(drv.expression, dict.fromkeys(var_axis, 0.0))
        if b_val is None:
            return None
        coeffs = [0.0, 0.0, 0.0]
        for vname, c_idx in var_axis.items():
            unit, double = dict.fromkeys(var_axis, 0.0), dict.fromkeys(var_axis, 0.0)
            unit[vname], double[vname] = 1.0, 2.0
            at_one, at_two = _arithmetic(drv.expression, unit), _arithmetic(drv.expression, double)
            if at_one is None or at_two is None or abs((at_two - b_val) - 2.0 * (at_one - b_val)) > 1e-9:
                return None   # not linear in this variable: the batched SolveRig solves it instead
            coeffs[c_idx] += at_one - b_val
        rows.append(coeffs)
        offsets.append(b_val)
    if ik_source is None:
        return None
    return ik_source, Matrix(rows), Vector(offsets)


def _build_analytical_spec(on, limbs, frame0_eval, followers=()):
    """Inspect `on` (a frozen static SolveRig with limb.extras at rest, already evaluated on verification frame 0)
    and return an analytical spec dict for every IK control (and any analytical followers such as Auto Shoulder's
    shoulder.L/R), or None when the rig uses pole vectors or custom constraints that require the full Blender solver."""
    bones = on.pose.bones
    rest = {b.name: b.bone.matrix_local for b in bones}
    rest_inv = {name: mat.inverted() for name, mat in rest.items()}
    spec = {"limbs": [], "followers": [], "rest": rest, "rest_inv": rest_inv}
    for limb in limbs:
        if limb.use_pole:
            return None
        end_pb = bones[limb.end]
        base_pb = bones[limb.base]
        if (_has_active_constraints(end_pb) or _has_active_constraints(base_pb)
                or not end_pb.bone.use_inherit_rotation or end_pb.bone.inherit_scale not in ("FULL", "AVERAGE")
                or not base_pb.bone.use_inherit_rotation or base_pb.bone.inherit_scale not in ("FULL", "AVERAGE")):
            return None
        # 1. End control parent (foot_ik / hand_ik): usually MCH-*_ik.parent with ARMATURE constraint
        end_par = end_pb.parent
        end_spec = {"name": limb.end, "parent": end_par.name if end_par else None, "mode": "none", "targets": []}
        if end_par is not None:
            active_cons = [c for c in end_par.constraints if not c.mute and c.enabled and c.influence > 1e-6]
            if end_par.parent is None and len(active_cons) == 1 and active_cons[0].type == "ARMATURE":
                targets = [(t.subtarget, float(t.weight)) for t in active_cons[0].targets
                           if t.target == on and t.subtarget and t.weight > 1e-6]
                if not targets:
                    return None
                end_spec["mode"] = "armature"
                end_spec["targets"] = targets
            elif not active_cons:
                end_spec["mode"] = "bone"
            else:
                return None
        # 2. Tail control (toe_ik): parent rigidly follows limb.end while foot_heel_ik / foot_spin_ik are at rest
        tail_spec = None
        if limb.tail:
            tail_pb = bones[limb.tail]
            if (_has_active_constraints(tail_pb) or tail_pb.parent is None
                    or not tail_pb.bone.use_inherit_rotation or tail_pb.bone.inherit_scale not in ("FULL", "AVERAGE")):
                return None
            m_end0 = frame0_eval[limb.end]
            m_tpar0 = frame0_eval[tail_pb.parent.name]
            tail_spec = {
                "name": limb.tail,
                "parent": tail_pb.parent.name,
                "loc": tail_pb.location.copy(),
                "end_to_parent": m_end0.inverted() @ m_tpar0,
                "par_to_ctrl_q": (rest_inv[tail_pb.parent.name] @ rest[limb.tail]).to_quaternion(),
            }
        # 3. Base control (thigh_ik / upper_arm_ik): parent MCH-*_ik_swing has DAMPED_TRACK toward MCH-*_ik_target
        base_par = base_pb.parent
        if base_par is None or base_par.parent is None:
            return None
        bp_cons = [c for c in base_par.constraints if not c.mute and c.enabled and c.influence > 1e-6]
        if len(bp_cons) != 1 or bp_cons[0].type != "DAMPED_TRACK" or bp_cons[0].track_axis != "TRACK_Y":
            return None
        dt_con = bp_cons[0]
        if dt_con.target != on or not dt_con.subtarget:
            return None
        gp = base_par.parent
        ggp = gp.parent
        if ggp is None:
            return None
        rot_tgt, rot_inf = None, 0.0
        for con in gp.constraints:
            if con.mute or not con.enabled or con.influence <= 1e-6:
                continue
            if con.type == "COPY_ROTATION" and con.target == on and con.subtarget and con.mix_mode == "REPLACE":
                rot_tgt, rot_inf = con.subtarget, float(con.influence)
            elif con.type == "COPY_SCALE":
                continue
            else:
                return None
        m_end0 = frame0_eval[limb.end]
        m_dt_tgt0 = frame0_eval[dt_con.subtarget]
        base_spec = {
            "name": limb.base,
            "parent": base_par.name,
            "gp": gp.name,
            "ggp": ggp.name,
            "loc": base_pb.location.copy(),
            "dt_inf": float(dt_con.influence),
            "rot_tgt": rot_tgt,
            "rot_inf": rot_inf,
            "end_to_dt_head": m_end0.inverted() @ m_dt_tgt0.translation,
            "ggp_to_gp": rest_inv[ggp.name] @ rest[gp.name],
            "gp_to_par": rest_inv[gp.name] @ rest[base_par.name],
            "par_to_ctrl_q": (rest_inv[base_par.name] @ rest[limb.base]).to_quaternion(),
        }
        spec["limbs"].append((limb, end_spec, tail_spec, base_spec))
    ik_end_names = {limb.end for limb in limbs}
    for fname in followers:
        f_pb = bones.get(fname)
        f_par = f_pb.parent if f_pb is not None else None
        ggp = f_par.parent if f_par is not None else None
        if (f_pb is None or f_par is None or ggp is None or _has_active_constraints(f_pb)
                or not f_pb.bone.use_inherit_rotation or f_pb.bone.inherit_scale not in ("FULL", "AVERAGE")):
            continue
        p_cons = [c for c in f_par.constraints if not c.mute and c.enabled and c.influence > 1e-6]
        if not p_cons:
            spec["followers"].append({
                "name": fname, "mode": "static", "ggp": ggp.name, "loc": f_pb.location.copy(),
                "ggp_to_par": rest_inv[ggp.name] @ rest[f_par.name],
                "par_to_ctrl_q": (rest_inv[f_par.name] @ rest[fname]).to_quaternion(),
            })
            continue
        if len(p_cons) != 1 or p_cons[0].type != "DAMPED_TRACK" or p_cons[0].track_axis != "TRACK_Y":
            continue
        dt_con = p_cons[0]
        drv_pb = bones.get(dt_con.subtarget) if dt_con.target == on else None
        if drv_pb is None or drv_pb.parent != ggp:
            continue
        d_cons = [c for c in drv_pb.constraints if not c.mute and c.enabled and c.influence > 1e-6]
        if len(d_cons) != 1 or d_cons[0].type != "COPY_LOCATION" or d_cons[0].target != on or not d_cons[0].subtarget:
            continue
        sh_hand_pb = bones.get(d_cons[0].subtarget)
        if sh_hand_pb is None or sh_hand_pb.parent != ggp or _has_active_constraints(sh_hand_pb):
            continue
        lin = _linear_loc_driver(on, sh_hand_pb.name, ik_end_names)
        if lin is None:
            continue
        ik_src, mat_3x3, offset_3 = lin
        spec["followers"].append({
            "name": fname, "mode": "auto_shoulder", "ggp": ggp.name, "loc": f_pb.location.copy(),
            "ik_end": ik_src, "lin_mat": mat_3x3, "lin_off": offset_3,
            "dt_inf": float(dt_con.influence), "cl_inf": float(d_cons[0].influence),
            "ggp_to_par": rest_inv[ggp.name] @ rest[f_par.name],
            "ggp_to_sh_hand": rest_inv[ggp.name] @ rest[sh_hand_pb.name],
            "ggp_to_drv": rest_inv[ggp.name] @ rest[drv_pb.name],
            "par_to_ctrl_q": (rest_inv[f_par.name] @ rest[fname]).to_quaternion(),
        })
    return spec


def _eval_analytical_frame(spec, world_inv, goal, frame_seen):
    """Compute {ik_control_or_follower: (location, rotation)} for one frame from an analytical spec, or None if a
    parent bone is missing from `frame_seen` / `goal`."""
    rest, rest_inv = spec["rest"], spec["rest_inv"]

    def pose(name):
        mat = goal.get(name)
        if mat is None:
            mat = frame_seen.get(name)
        if mat is None:
            return None
        return world_inv @ mat

    out = {}
    for limb, end_spec, tail_spec, base_spec in spec["limbs"]:
        m_end = pose(limb.end)
        if m_end is None:
            return None
        # 1. End control
        if end_spec["mode"] == "none":
            basis = rest_inv[limb.end] @ m_end
        elif end_spec["mode"] == "armature":
            w_sum = sum(w for _n, w in end_spec["targets"])
            if len(end_spec["targets"]) == 1:
                t_name = end_spec["targets"][0][0]
                m_t = pose(t_name)
                if m_t is None:
                    return None
                delta = m_t @ rest_inv[t_name]
            else:
                accum = Matrix(((0.0,) * 4,) * 4)
                for t_name, weight in end_spec["targets"]:
                    m_t = pose(t_name)
                    if m_t is None:
                        return None
                    accum += (weight / w_sum) * (m_t @ rest_inv[t_name])
                delta = accum
            basis = (delta @ rest[limb.end]).inverted() @ m_end
        else:
            m_par = pose(end_spec["parent"])
            if m_par is None:
                return None
            basis = (m_par @ rest_inv[end_spec["parent"]] @ rest[limb.end]).inverted() @ m_end
        out[limb.end] = (basis.translation.copy(), basis.to_quaternion())

        # 2. Tail control (toe_ik)
        if tail_spec is not None:
            m_toe = pose(tail_spec["name"])
            if m_toe is None:
                return None
            m_tpar = m_end @ tail_spec["end_to_parent"]
            q_basis = (m_tpar.to_quaternion() @ tail_spec["par_to_ctrl_q"]).inverted() @ m_toe.to_quaternion()
            out[tail_spec["name"]] = (tail_spec["loc"].copy(), q_basis)

        # 3. Base control (thigh_ik / upper_arm_ik)
        m_base = pose(base_spec["name"])
        m_ggp = pose(base_spec["ggp"])
        if m_base is None or m_ggp is None:
            return None
        m_gp = m_ggp @ base_spec["ggp_to_gp"]
        if base_spec["rot_tgt"] is not None and base_spec["rot_inf"] > 1e-6:
            m_rt = pose(base_spec["rot_tgt"])
            if m_rt is None:
                return None
            q_gp = m_gp.to_quaternion().slerp(m_rt.to_quaternion(), base_spec["rot_inf"])
            m_gp = Matrix.LocRotScale(m_gp.translation, q_gp, m_gp.to_scale())
        m_pre_par = m_gp @ base_spec["gp_to_par"]
        dt_head = m_end @ base_spec["end_to_dt_head"]
        m_par = _damped_track_y(m_pre_par, dt_head, base_spec["dt_inf"])
        q_basis = (m_par.to_quaternion() @ base_spec["par_to_ctrl_q"]).inverted() @ m_base.to_quaternion()
        out[base_spec["name"]] = (base_spec["loc"].copy(), q_basis)

    for f_spec in spec.get("followers", ()):
        fname = f_spec["name"]
        m_f = pose(fname)
        m_ggp = pose(f_spec["ggp"])
        if m_f is None or m_ggp is None:
            continue
        m_pre_par = m_ggp @ f_spec["ggp_to_par"]
        if f_spec["mode"] == "static":
            m_par = m_pre_par
        else:
            ik_loc = out[f_spec["ik_end"]][0]
            sh_loc = f_spec["lin_mat"] @ ik_loc + f_spec["lin_off"]
            sh_head = (m_ggp @ f_spec["ggp_to_sh_hand"] @ Matrix.Translation(sh_loc)).translation
            if f_spec["cl_inf"] < 1.0 - 1e-6:
                drv_rest = (m_ggp @ f_spec["ggp_to_drv"]).translation
                sh_head = drv_rest.lerp(sh_head, f_spec["cl_inf"])
            m_par = _damped_track_y(m_pre_par, sh_head, f_spec["dt_inf"])
        q_basis = (m_par.to_quaternion() @ f_spec["par_to_ctrl_q"]).inverted() @ m_f.to_quaternion()
        out[fname] = (f_spec["loc"].copy(), q_basis)
    return out


def _solve_followers_batched(context, rig, limbs, ik, followers, goals, values, start, progress):
    """Re-solve IK-dependent body followers (e.g. shoulder.L/R for Auto Shoulder) on a tiny stripped SolveRig
    batch after IK control values are known. Returns {follower: [(loc, rot) per frame]}."""
    scene = context.scene
    count = len(goals)
    posed = sorted({name for g in goals for name in g if name not in ik and name not in followers})
    need_bones = list(followers) + list(ik) + posed
    body_values = {name: [] for name in followers}
    with SolveRig(context, rig, need_bones, static=True, count=min(_BATCH_COUNT, max(1, count))) as solve:
        objs = solve.objs
        for obj in objs:
            for limb in limbs:
                for name in limb.extras:
                    if name in obj.pose.bones:
                        bone = obj.pose.bones[name]
                        bone.location = (0.0, 0.0, 0.0)
                        bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                        bone.rotation_euler = (0.0, 0.0, 0.0)
                        bone.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
        batch_names = posed + list(followers)
        located = [name for name in posed if name == "torso" or name not in followers]
        solvers = [_Solver(scene, obj, batch_names, located=located) for obj in objs]
        try:
            step = len(objs)
            for base in range(0, count, step):
                chunk = min(step, count - base)
                for slot in range(chunk):
                    idx = base + slot
                    obj = objs[slot]
                    for name in ik:
                        loc, rot = values[name][idx]
                        bone = obj.pose.bones[name]
                        bone.location = loc
                        _put_rotation(bone, rot)
                    solvers[slot].aim(goals[idx], 1.0)
                context.view_layer.update()
                for slot in range(chunk):
                    read = solvers[slot].read()
                    for name in followers:
                        body_values[name].append(read[name])
                if base % (step * 4) == 0:
                    done = min(progress.done, progress.total) if progress is not None else 0
                    total = progress.total if progress is not None else 1
                    yield jobs.Progress(done, total, "placing feet and hands, frame %d" % (start + base))
        finally:
            for solver in solvers:
                solver.close()
    return body_values


def _solve_contacts_batched(context, rig, limbs, ik, followers, goals, names, located, start, progress):
    """Fallback batched SolveRig path when the rig uses pole vectors or custom constraints that differ from the
    analytical IK model."""
    scene = context.scene
    count = len(goals)
    values = {name: [] for name in ik}
    body_values = {name: [] for name in followers}
    misses = {}
    with SolveRig(context, rig, names + [limb.chain_end for limb in limbs], static=True,
                  count=min(_BATCH_COUNT, max(1, count))) as solve:
        objs = solve.objs
        for obj in objs:
            for limb in limbs:
                for name in limb.extras:
                    if name in obj.pose.bones:
                        bone = obj.pose.bones[name]
                        bone.location = (0.0, 0.0, 0.0)
                        bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                        bone.rotation_euler = (0.0, 0.0, 0.0)
                        bone.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
        solvers = [_Solver(scene, obj, names, located=located) for obj in objs]
        try:
            step = len(objs)
            for base in range(0, count, step):
                chunk = min(step, count - base)
                for slot in range(chunk):
                    solvers[slot].aim(goals[base + slot], 1.0)
                context.view_layer.update()
                reads = [solvers[slot].read() for slot in range(chunk)]
                for slot in range(chunk):
                    idx = base + slot
                    read = reads[slot]
                    for name in ik:
                        values[name].append(read[name])
                    obj = objs[slot]
                    for limb in limbs:
                        end = obj.matrix_world @ obj.pose.bones[limb.chain_end].tail
                        miss = (end - goals[idx][limb.end].translation).length
                        key = limb.kind + limb.side
                        if miss > misses.get(key, (0.0, 0))[0]:
                            misses[key] = (miss, start + idx)
                if followers:
                    for slot in range(chunk):
                        obj = objs[slot]
                        for name in ik:
                            loc, rot = reads[slot][name]
                            bone = obj.pose.bones[name]
                            bone.location = loc
                            _put_rotation(bone, rot)
                    context.view_layer.update()
                    for slot in range(chunk):
                        again = solvers[slot].read()
                        for name in followers:
                            body_values[name].append(again[name])
                if base % (step * 2) == 0:
                    done = min(progress.done, progress.total) if progress is not None else 0
                    total = progress.total if progress is not None else 1
                    yield jobs.Progress(done, total, "placing feet and hands, frame %d" % (start + base))
        finally:
            for solver in solvers:
                solver.close()
    return values, body_values, misses


def contact_steps(context, rig, plan, contacts_plan, item, positions, stood, final, contacts=None, progress=None):
    """After the FK solve (a generator, one frame per yield): IK goals for every pasted frame and the IK control
    values that reach them. Uses an exact closed-form analytical solve verified on three frames against a static
    SolveRig, falling back to batched SolveRigs when a rig carries pole vectors or non-standard constraints.
    Returns a ContactResult."""
    scene = context.scene
    body = contacts_plan.body
    limbs = contacts_plan.limbs
    count = len(positions)
    fps = scene.render.fps / scene.render.fps_base
    scale = world_scale(rig)
    moves = [final[i] @ stood[i].inverted() for i in range(count)]
    seen = [{name: move @ matrix for name, matrix in frame.items()} for move, frame in zip(moves, plan.seen)]
    _level_feet(rig, limbs, seen, item, positions, final)
    points = [body.points(frame) for frame in seen]
    floor = (final[0] @ Vector((0.0, 0.0, body.floor))).z
    rest = {bone.name: bone.bone.matrix_local for bone in rig.pose.bones}
    feet = {}
    if contacts and contacts.get("feet"):
        for side, parts in contacts["feet"].items():
            if side in body.feet and all("heel" + side in p for p in points):
                feet[side] = {part: np.clip(_series_at(values, positions), 0.0, 1.0) for part, values in parts.items()}
    elif body.feet:
        feet = _detected_feet(body, points, fps, floor, scale)
    hands = {}
    for side, entry in ((contacts or {}).get("hands") or {}).items():
        if side in body.hands and body.half_width > 0.0:
            surface = _series_at(entry["surface"], positions) if entry.get("surface") else None
            hands[side] = (np.clip(_series_at(entry["weight"], positions), 0.0, 1.0),
                           _series_at(entry["offset"], positions), surface)
    corrections = {}
    for side, parts in feet.items():
        heel = np.array([tuple(p["heel" + side]) for p in points])
        ball = np.array([tuple(p["ball" + side]) for p in points])
        shift = _stance_shift(heel, ball, parts.get("heel", np.zeros(count)), parts.get("ball", np.zeros(count)),
                              floor, max(1, int(round(SETTLE_SECONDS * fps))))
        lowest = np.minimum(heel[:, 2], ball[:, 2]) + shift[:, 2]
        shift[:, 2] += np.maximum(0.0, floor - lowest)
        corrections[side] = shift
    # The leg's reach at rest: PoseBone.length is the posed length, which IK stretch changes with whatever pose
    # the rig had before the paste (the same copy then lifted different frames).
    bones_at_rest = rig.data.bones
    reach = {limb.side: 0.995 * scale * (bones_at_rest[limb.base].length + bones_at_rest[limb.chain_end].length)
             for limb in limbs if limb.kind == "leg"}
    limb_reach = {
        limb.kind + limb.side: scale * (bones_at_rest[limb.base].length + bones_at_rest[limb.chain_end].length)
        for limb in limbs
    }
    goals = []
    for index in range(count):
        frame, spots = seen[index], points[index]
        wanted = {name: frame[name] for name in contacts_plan.posed if name in frame}
        for limb in limbs:
            org_world = [frame.get(name) for name in limb.orgs]
            shift = Vector((0.0, 0.0, 0.0))
            if limb.kind == "leg" and limb.side in corrections:
                shift = Vector(corrections[limb.side][index])
            elif limb.kind == "arm" and limb.side in hands and "palm" + limb.side in spots:
                weight, offset, surface = hands[limb.side]
                if weight[index] > 0.0 and "hips" in spots and "hip" + limb.side in spots:
                    spot = None
                    if surface is not None and limb.side in body.hip_shell:
                        gap_m, y_s, z_s, nx, ny, nz = surface[index]
                        p_tgt = body.hip_surface_target(limb.side, float(gap_m), float(y_s), float(z_s),
                                                        (float(nx), float(ny), float(nz)), scale,
                                                        spots["hips"], frame)
                        if p_tgt is not None:
                            spot = spots["hips"] @ p_tgt
                    if spot is None:
                        turn = spots["hips"].to_3x3().normalized()
                        half, tall = body.scales(scale)
                        across, up, front = offset[index]
                        spot = spots["hip" + limb.side] + turn @ Vector((across * half, up * tall, front * tall))
                    shift = (spot - spots["palm" + limb.side]) * float(weight[index])
            moved_end = Matrix.Translation(shift) @ org_world[2]
            toe = Matrix.Translation(shift) @ org_world[3] if limb.tail else None
            if limb.kind == "leg" and limb.side in body.feet:
                hip = org_world[0].translation
                if (moved_end.translation - hip).length > reach[limb.side]:
                    weights = feet.get(limb.side, {})
                    on_ball = (weights.get("ball", np.zeros(count))[index]
                               > weights.get("heel", np.zeros(count))[index])
                    if on_ball and toe is not None:
                        pivot = toe @ body.feet[limb.side]["ball"]
                        axis = moved_end.to_3x3() @ Vector((1.0, 0.0, 0.0))
                        turn = _reach_turn(hip, moved_end.translation, pivot, axis, reach[limb.side])
                        if turn is not None:
                            moved_end = turn @ moved_end
                    else:
                        lift = _reach_lift(hip, moved_end.translation, reach[limb.side])
                        moved_end = Matrix.Translation((0.0, 0.0, lift)) @ moved_end
                        if toe is not None:
                            toe = Matrix.Translation((0.0, 0.0, lift)) @ toe
            wanted[limb.end] = _relative(moved_end, rest[limb.orgs[2]], rest[limb.end])
            wanted[limb.base] = _relative(org_world[0], rest[limb.orgs[0]], rest[limb.base])
            if limb.tail:
                tip = toe @ body.feet[limb.side]["tip"] if limb.side in body.feet else None
                if tip is not None and tip.z < floor:
                    ball = toe @ body.feet[limb.side]["ball"]
                    axis = moved_end.to_3x3() @ Vector((1.0, 0.0, 0.0))
                    angle = _toe_lift(ball, tip, axis, floor)
                    toe = (Matrix.Translation(ball) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-ball)
                           @ toe)
                wanted[limb.tail] = _relative(toe, rest[limb.orgs[3]], rest[limb.tail])
            if limb.use_pole:
                hip, knee = org_world[0].translation, org_world[1].translation + shift * 0.5
                ankle = moved_end.translation
                out = knee - (hip + ankle) / 2.0
                length = (org_world[1].translation - hip).length + (ankle - knee).length
                if out.length > 1e-6:
                    wanted[limb.pole] = Matrix.Translation(knee + out.normalized() * length)
        goals.append(wanted)
    aims = {limb.kind + limb.side: [goal[limb.end].translation.copy() for goal in goals] for limb in limbs}
    ik = [name for limb in limbs for name in limb.controls()]
    followers = contacts_plan.followers
    for index, wanted in enumerate(goals):
        for name in followers:
            if name in seen[index]:
                wanted[name] = seen[index][name]
    names = sorted(set().union(*[set(g) for g in goals])) if goals else []
    located = [name for name in names if name not in {limb.base for limb in limbs} | {limb.tail for limb in limbs}
               and name not in followers or name == "torso"]
    # Yield once so Esc can cancel before solving begins
    done = min(progress.done, progress.total) if progress is not None else 0
    total = progress.total if progress is not None else 1
    yield jobs.Progress(done, total, "placing feet and hands, frame %d" % plan.start)

    # Try closed-form analytical IK verified on 3 sample frames against a single SolveRig
    analytical_ok = False
    followers_moved = False
    analytical_followers_ok = False
    values, body_values, misses = {name: [] for name in ik}, {}, {}
    sample_indices = sorted({0, count // 2, count - 1}) if count else []
    if count:
        with SolveRig(context, rig, names + [limb.chain_end for limb in limbs], static=True) as solve:
            on = solve.obj
            for limb in limbs:
                for name in limb.extras:
                    if name in on.pose.bones:
                        bone = on.pose.bones[name]
                        bone.location = (0.0, 0.0, 0.0)
                        bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                        bone.rotation_euler = (0.0, 0.0, 0.0)
                        bone.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
            solver = _Solver(scene, on, names, located=located)
            try:
                world_inv = on.matrix_world.inverted()
                # Evaluate verification frames on SolveRig
                solver.aim(goals[0], 1.0)
                context.view_layer.update()
                frame0_eval = {b.name: b.matrix.copy() for b in on.pose.bones}
                spec = _build_analytical_spec(on, limbs, frame0_eval, followers=followers)
                if spec is not None:
                    analytical_ok = True
                    analytical_followers_ok = bool(followers) and len(spec.get("followers", ())) == len(followers)
                    for idx in sample_indices:
                        if idx != 0:
                            solver.aim(goals[idx], 1.0)
                            context.view_layer.update()
                        ref = solver.read()
                        calc = _eval_analytical_frame(spec, world_inv, goals[idx], seen[idx])
                        if calc is None:
                            analytical_ok = False
                            break
                        for name in ik:
                            loc_r, rot_r = ref[name]
                            loc_c, rot_c = calc[name]
                            if (loc_r - loc_c).length > _ANALYTICAL_M or _quat_angle(rot_r, rot_c) > _ANALYTICAL_RAD:
                                analytical_ok = False
                                break
                        if not analytical_ok:
                            break
                        for limb in limbs:
                            end = on.matrix_world @ on.pose.bones[limb.chain_end].tail
                            miss = (end - goals[idx][limb.end].translation).length
                            key = limb.kind + limb.side
                            if miss > misses.get(key, (0.0, 0))[0]:
                                misses[key] = (miss, plan.start + idx)
                        if followers:
                            for name in ik:
                                loc, rot = ref[name]
                                bone = on.pose.bones[name]
                                bone.location = loc
                                _put_rotation(bone, rot)
                            context.view_layer.update()
                            again = solver.read()
                            for name in followers:
                                if _quat_angle(ref[name][1], again[name][1]) > 1e-4:
                                    followers_moved = True
                                if analytical_followers_ok and (
                                        name not in calc
                                        or _quat_angle(again[name][1], calc[name][1]) > _ANALYTICAL_RAD):
                                    analytical_followers_ok = False
            finally:
                solver.close()
        if analytical_ok:
            if followers and followers_moved and analytical_followers_ok:
                body_values = {name: [] for name in followers}
            for index in range(count):
                calc = _eval_analytical_frame(spec, world_inv, goals[index], seen[index])
                if calc is None:
                    analytical_ok = False
                    break
                for name in ik:
                    values[name].append(calc[name])
                if followers and followers_moved and analytical_followers_ok:
                    for name in followers:
                        body_values[name].append(calc[name])
                for limb in limbs:
                    hip = seen[index].get(limb.orgs[0])
                    if hip is not None:
                        dist = (goals[index][limb.end].translation - hip.translation).length
                        over = max(0.0, dist - limb_reach[limb.kind + limb.side])
                        key = limb.kind + limb.side
                        if over > misses.get(key, (0.0, 0))[0]:
                            misses[key] = (over, plan.start + index)
                if index % 400 == 399:
                    yield jobs.Progress(done, total, "placing feet and hands, frame %d" % (plan.start + index))
            if analytical_ok and followers and followers_moved and not analytical_followers_ok:
                body_values = yield from _solve_followers_batched(
                    context, rig, limbs, ik, followers, goals, values, plan.start, progress)
        if not analytical_ok:
            values, body_values, misses = yield from _solve_contacts_batched(
                context, rig, limbs, ik, followers, goals, names, located, plan.start, progress)
    if progress is not None:
        yield progress.step("feet and hands placed")
    extras = [name for limb in limbs for name in limb.extras]
    result = ContactResult(limbs, values, extras, misses)
    result.aims = aims                 # per limb, where its IK end control was placed on every frame (world)
    result.body_values = body_values   # solved controls whose values change with the IK controls (followers)
    return result


def _turn_rows(rows):
    """The rotations of (location, rotation) rows, kept on one side from frame to frame (the curves never flip)."""
    rotations, last = [], None
    for _location, rotation in rows:
        rotation = rotation.copy()
        if last is not None:
            rotation.make_compatible(last)
        rotations.append(rotation)
        last = rotation
    return rotations


def queue_contacts(writer, rig, result, start, weights=None):
    """Queue the IK controls of a ContactResult on `writer` from frame `start`, one key per pasted frame (thinned
    afterwards with the rest of the paste, D-5): rotations in their own mode, the end controls' (and poles')
    locations, the heel roll and spin held at rest. The keys those channels had on the pasted frames are displaced
    (they come back when the paste is cleared). `weights` (the library's Ease): per frame how much of the paste
    shows over the curves already there."""
    bones = rig.pose.bones
    count = len(next(iter(result.values.values()), ()))
    if not count:
        return
    frames = np.arange(start, start + count, dtype=np.float64)
    window = (float(start), float(start + count - 1))
    curves = curve_lookup(rig) if weights is not None else {}

    def put(path, index, values):
        values = np.asarray(values, dtype=np.float64)
        if weights is not None:
            curve = curves.get((path, index))
            now = (np.array([curve.evaluate(frame) for frame in frames]) if curve is not None
                   else np.full(count, float(rig.path_resolve(path)[index])))
            values = now * (1.0 - weights) + values * weights
        writer.keys(path, index, frames, values, displace=window)

    located = {name for limb in result.limbs for name in limb.located()}
    for name, rows in result.values.items():
        bone = bones[name]
        for (path, index), values in rotation_channels(bone.path_from_id(), bone.rotation_mode,
                                                       _turn_rows(rows)).items():
            put(path, index, values)
        if name in located:
            places = np.array([tuple(location) for location, _rotation in rows])
            for index in range(3):
                put(bone.path_from_id("location"), index, places[:, index])
    for name in result.extras:
        bone = bones[name]
        for (path, index), values in rotation_channels(bone.path_from_id(), bone.rotation_mode,
                                                       [Quaternion()] * count).items():
            put(path, index, values)
        for index in range(3):
            put(bone.path_from_id("location"), index, np.zeros(count))


def contact_paths(rig, result):
    """The data paths queue_contacts() keys (to clear the paste's own earlier keys on them first)."""
    bones = rig.pose.bones
    paths = []
    for name in list(result.values) + list(result.extras):
        bone = bones[name]
        paths += [bone.path_from_id(rotation_prop(bone.rotation_mode)[0]), bone.path_from_id("location")]
    return paths


def queue_ik_switches(writer, plan, limbs):
    """Switch the limbs the contact pass wrote to IK over the pasted frames (the FK hold of queue_switches()
    replaced): a CONSTANT hold at 0 that gives back the earlier values outside (MOTION-V1); with Ease, the switch
    fades from and back to the values it had at both ends."""
    start, end, ramp = plan.start, plan.end, plan.ramp
    for limb in limbs:
        path = plan.rig.pose.bones[limb.switch].path_from_id('["%s"]' % SWITCH_PROP)
        if ramp <= 0:
            writer.hold(path, 0.0, start, end)
            continue
        before, after = plan.switch_ends.get(limb.switch, (1.0, 1.0))
        points = {start: before, start + ramp: 0.0, end - ramp: 0.0, end: after}
        frames = sorted(points)
        writer.keys(path, 0, frames, [points[frame] for frame in frames], displace=(start, end))


def world_scale(obj):
    """Metres per unit of a bone's local location on `obj` (its largest object scale)."""
    return max(abs(value) for value in obj.matrix_world.to_scale()) or 1.0


def queue_motion(writer, plan, records, skip=()):
    """Queue the solved body keys on `writer`: one bulk write per channel, every pasted frame, replacing the keys
    those channels had in [start, end] (keyops displace: they come back if the paste is cleared). The quaternions
    are kept on the same side from frame to frame, so the curves never flip; each control is keyed in its own
    rotation mode (a quaternion control exactly as before S1-50, an Euler one with the closest Euler each frame).
    The keys are thinned afterwards with the rest of the paste (D-5, copy_motion)."""
    skip = set(skip)
    active = [name for name in plan.names if name not in skip]
    frames = np.arange(plan.start, plan.start + len(records), dtype=np.float64)
    turns = {name: [] for name in active}
    places = np.empty((len(records), 3))
    last = {}
    for row, values in enumerate(records):
        for name, (location, rotation) in values.items():
            if name not in turns:
                continue
            if name in last:
                rotation.make_compatible(last[name])
            last[name] = rotation
            turns[name].append(rotation)
            if name == "torso":
                places[row] = tuple(location)
    window = (float(plan.start), float(plan.end))
    for name in active:
        control = plan.known[name].control
        for (path, index), values in rotation_channels(control.path_from_id(), control.rotation_mode,
                                                       turns[name]).items():
            writer.keys(path, index, frames, values, displace=window)
        if name == "torso":
            path = control.path_from_id("location")
            for index in range(3):
                writer.keys(path, index, frames, places[:, index], displace=window)


# ---------------------------------------------------------------- Back to IK (PRODUCT-10)
_SNAP_OPERATOR = "rigify_limb_ik2fk_"        # Rigify's own "IK->FK" snap of each arm and leg, + the rig's id
_RIG_ID = re.compile(r'^rig_id\s*=\s*"([^"]+)"', re.M)
_SNAP_CALL = re.compile(r"operator\('pose\.%s([A-Za-z0-9_]+)'[^\n]*\n((?:[ \t]*props\.\w+ = '[^\n]*'\n)+)"
                        % _SNAP_OPERATOR)
_SNAP_PROP = re.compile(r"props\.(\w+) = '([^\n]*)'")
_SNAP_FIELDS = ("prop_bone", "fk_bones", "ik_bones", "ctrl_bones", "tail_bones", "extra_ctrls")
_KEEP_DEGREES = 1.0       # PRODUCT-10: Back to IK keeps the pose within this (a worse result is reported)


class Snap:
    """One limb's IK->FK snap as the rig's own panel calls it: the operator and its properties."""

    def __init__(self, rig_id, values):
        self.operator = _SNAP_OPERATOR + rig_id
        self.values = {name: values.get(name, "[]") for name in _SNAP_FIELDS}
        self.switch = values["prop_bone"]

    def bones(self, field):
        return json.loads(self.values[field] or "[]")

    def controls(self):
        """The IK controls the snap poses (keyed on the current frame afterwards)."""
        return self.bones("ctrl_bones") + self.bones("tail_bones") + self.bones("extra_ctrls")


def rig_script(rig):
    """(rig id, text) of the rig's own panel script (Rigify writes one per rig, naming its rig_id); text None when
    the file has none."""
    rig_id = str(rig.data.get("rig_id", "") or "")
    if not rig_id:
        return "", None
    for text in bpy.data.texts:
        body = text.as_string()
        if rig_id in _RIG_ID.findall(body):
            return rig_id, body
    return rig_id, None


def ik_snaps(rig):
    """{switch bone name: Snap} for the rig's arms and legs, read from the IK->FK buttons of its own panel script
    (so the bones are exactly the ones Rigify's button uses). Empty when the file has no such script."""
    rig_id, body = rig_script(rig)
    found = {}
    for operator_id, block in _SNAP_CALL.findall(body or ""):
        if operator_id != rig_id:
            continue
        values = dict(_SNAP_PROP.findall(block))
        if values.get("prop_bone") and values.get("ik_bones") and values["prop_bone"] in rig.pose.bones:
            found.setdefault(values["prop_bone"], Snap(rig_id, values))
    return found


def snap_available(snap):
    """Whether Rigify's snap operator of this rig is registered (the rig's panel script runs in this file)."""
    try:
        getattr(bpy.ops.pose, snap.operator).get_rna_type()
    except (AttributeError, KeyError, RuntimeError):
        return False
    return True


def _limb_bones(rig, snap):
    """The ORG bones of a limb (what the viewer sees of it), from the snap's FK chain."""
    bones = rig.pose.bones
    found = []
    for name in snap.bones("fk_bones"):
        base = name.replace("_fk", "")
        org = next((candidate for candidate in ("ORG-" + base, "ORG-" + base.replace("toe", "toe_ik"))
                    if candidate in bones), None)
        if org is not None:
            found.append(org)
    return found


def _pose_of(rig, names):
    world = rig.matrix_world
    return {name: (world @ rig.pose.bones[name].matrix).copy() for name in names}


def _pose_change(before, after):
    """(largest turn in degrees, largest move of a bone end in metres) between two _pose_of() results."""
    turn = move = 0.0
    for name, old in before.items():
        new = after[name]
        q1, q2 = old.to_quaternion(), new.to_quaternion()
        angle = 2.0 * math.acos(min(1.0, abs(q1.dot(q2))))
        turn = max(turn, math.degrees(angle))
        move = max(move, (old.translation - new.translation).length)
    return turn, move


def _key_transforms(bone, frame):
    """Key a control's location (unless connected) and rotation in its own mode on `frame`, its locked channels
    left out, as Rigify's own snap keys with auto-key on. Posing is the user's own keying (no owner)."""
    def key(prop, locks):
        if all(locks):
            return
        if not any(locks):
            bone.keyframe_insert(prop, frame=frame, group=bone.name)
            return
        for index, lock in enumerate(locks):
            if not lock:
                bone.keyframe_insert(prop, index=index, frame=frame, group=bone.name)
    if not bone.bone.use_connect:
        key("location", tuple(bone.lock_location))
    prop = rotation_prop(bone.rotation_mode)[0]
    if prop == "rotation_euler":
        key(prop, tuple(bone.lock_rotation))
    elif bone.lock_rotations_4d:
        key(prop, (bone.lock_rotation_w,) + tuple(bone.lock_rotation))
    else:
        key(prop, (all(bone.lock_rotation),) * 4)


class BackToIK:
    """What back_to_ik() did: the limbs switched (switch bone names), the largest turn (degrees) and move
    (metres) of their bones, the limbs whose later frames stay FK (held), and why limbs were left as they were."""

    def __init__(self):
        self.switched, self.turn, self.move, self.problems, self.held = [], 0.0, 0.0, [], []


def _keyed_after(rig, paths, names, frame):
    """Whether the rig's action keys any of `paths` or a channel of the pose bones `names` after `frame`."""
    prefixes = tuple('pose.bones["%s"]' % name for name in names)
    return any((curve.data_path in paths or curve.data_path.startswith(prefixes))
               and any(point.co.x > frame + 1e-6 for point in curve.keyframe_points)
               for curve in keyops.fcurves(rig))


def back_to_ik(context, rig, key=True):
    """Switch every arm and leg of `rig` that is in FK (its IK_FK switch above 0) to IK without changing the
    pose (PRODUCT-10): Rigify's own IK->FK snap (pose.rigify_limb_ik2fk_<rig id>, called with the properties of
    the rig's own panel button) puts the IK controls where the FK chain has the limb, then the switch goes to 0.
    key: the switch is keyed on the current frame (CONSTANT, with its earlier value on the frame before, so the
    frames before keep FK) and so are the IK controls. When the limb is still FK on the next frame and its switch or
    FK controls are keyed after this frame (an FK motion goes on), the switch also gets its FK value back on the next
    frame, so the later frames keep their FK motion (merged review 26 Nov 2026: they used to take the IK controls'
    held pose while the report said the pose was kept). Returns a BackToIK. Raises RuntimeError when the rig's
    panel script does not run in this file (its snap is missing)."""
    scene = context.scene
    frame = scene.frame_current
    result = BackToIK()
    snaps = ik_snaps(rig)
    if not snaps:
        result.problems.append("this rig has no IK/FK snap buttons of its own")
        return result
    bones = rig.pose.bones
    todo = [snap for switch, snap in sorted(snaps.items())
            if SWITCH_PROP in bones[switch] and float(bones[switch][SWITCH_PROP]) > 1e-6]
    if not todo:
        return result
    if not snap_available(todo[0]):
        raise RuntimeError("The rig's own panel script is not running in this file, so its IK/FK snap is "
                           "missing. Allow Auto Run Python Scripts (Preferences > Save & Load) and open the "
                           "file again")
    earlier = {snap.switch: _value_at(rig, _switch_path(bones[snap.switch]), frame - 1) for snap in todo}
    later = {}   # switch -> its FK value on the next frame, for the limbs whose FK motion goes on after this frame
    for snap in todo:
        path = _switch_path(bones[snap.switch])
        value = _value_at(rig, path, frame + 1)
        if abs(value) > 1e-6 and _keyed_after(rig, {path}, snap.bones("fk_bones"), frame):
            later[snap.switch] = value
    watched =[name for snap in todo for name in _limb_bones(rig, snap)]
    before = _pose_of(rig, watched)
    with context.temp_override(active_object=rig, object=rig, selected_objects=[rig]):
        for snap in todo:
            done = getattr(bpy.ops.pose, snap.operator)(**snap.values)
            if "FINISHED" not in done:
                result.problems.append("%s: Rigify's snap did not run (%s)" % (snap.switch, ", ".join(done)))
                continue
            bones[snap.switch][SWITCH_PROP] = 0.0
            result.switched.append(snap.switch)
    rig.update_tag()
    context.view_layer.update()
    result.turn, result.move = _pose_change(before, _pose_of(rig, watched))
    if key and result.switched:
        switches = [bones[name] for name in result.switched]
        for bone in switches:
            path = _switch_path(bone)
            value = earlier[bone.name]
            frames, values = ([frame - 1, frame], [value, 0.0]) if abs(value) > 1e-6 else ([frame], [0.0])
            if bone.name in later:
                frames, values = frames + [frame + 1], values + [later[bone.name]]
                result.held.append(bone.name)
            keyops.write(rig, None, path, 0, frames, values, interpolation="CONSTANT")
        for snap in todo:
            if snap.switch in result.switched:
                for name in snap.controls():
                    if name in bones:
                        _key_transforms(bones[name], frame)
        rig.update_tag()
        context.view_layer.update()
    return result


class KYOUSHVI_OT_BackToIK(character.RigOperator, Operator):
    bl_idname = "kyoushvi.back_to_ik"
    bl_label = "Back to IK"
    bl_description = (
        "Switch the arms and legs that are in FK (after a library pose, Copy Motion with FK limbs or Ragdoll) back "
        "to IK without changing the pose, so you can drag the hand and foot controls again. Uses the rig's own "
        "IK->FK snap and keys the switch and the IK controls on the current frame. Earlier frames in FK stay FK, "
        "and when an FK motion goes on after this frame, the next frames stay FK too. Ctrl+Z undoes it")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        rig = character.current(context)
        try:
            done = back_to_ik(context, rig)
        except RuntimeError as error:
            activity.report(self, activity.ERROR, str(error))
            return {"CANCELLED"}
        for problem in done.problems:
            activity.report(self, activity.WARNING, "Back to IK: %s" % problem)
        if not done.switched:
            if not done.problems:
                activity.report(self, activity.INFO, "Arms and legs are already in IK")
            return {"CANCELLED"} if done.problems else {"FINISHED"}
        names = ", ".join(name.replace("_parent", "").replace("upper_arm", "arm").replace("thigh", "leg")
                          for name in done.switched)
        frame = context.scene.frame_current
        held = (", IK on this frame only: the FK motion after it stays FK from frame %d" % (frame + 1)
                if done.held else "")
        if done.turn > _KEEP_DEGREES:
            activity.report(self, activity.WARNING, "Back to IK: %s, but the pose moved by up to %.1f deg (frame %d "
                                                    "keyed%s; Ctrl+Z undoes it)" % (names, done.turn, frame, held))
        else:
            activity.report(self, activity.SUCCESS, "Back to IK: %s, pose kept (frame %d keyed%s)"
                            % (names, frame, held))
        return {"FINISHED"}


def draw_back_to_ik(layout, _context):
    """The Back to IK button (PRODUCT-10), for any section that poses the body."""
    layout.operator(KYOUSHVI_OT_BackToIK.bl_idname, icon="CON_KINEMATIC")


# ---------------------------------------------------------------- listing and thumbnails
_previews = None
_listing = None
_enum_items = []


def refresh():
    """Forget the cached listing and thumbnails (call after anything in the library folder changes)."""
    global _listing, _previews
    _listing = None
    if _previews is not None:
        bpy.utils.previews.remove(_previews)
        _previews = bpy.utils.previews.new()


def listing():
    global _listing
    if _listing is None:
        _listing = store.list_items(config_root())
    return _listing


def selected_entry(scene):
    identifier = scene.ky_library_item
    return next((entry for entry in listing()[0] if entry["id"] == identifier), None)


def _icon_value(name):
    return bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items[name].value


def _item_choices(_self, context):
    search = context.scene.ky_library_search if context and context.scene else ""
    choices = []
    for index, entry in enumerate(listing()[0]):
        if not store.matches(entry, search):
            continue
        icon = _icon_value("ARMATURE_DATA" if entry["kind"] == "pose" else "ANIM")
        if entry["thumbnail"] and _previews is not None:
            if entry["id"] not in _previews:
                _previews.load(entry["id"], entry["thumbnail"], "IMAGE")
            icon = _previews[entry["id"]].icon_id
        detail = "Pose" if entry["kind"] == "pose" else "Motion, %d frames at %g fps" % (entry["frames"], entry["fps"])
        choices.append((entry["id"], "%s  (%s)" % (entry["name"], entry["category"]), detail, icon, index))
    if not choices:
        choices.append(("NONE", "Nothing here yet", "Save a pose or a motion first, or clear the search",
                        _icon_value("INFO"), 100000))
    # Blender keeps no reference to these strings; the module must hold on to them.
    _enum_items[:] = choices
    return _enum_items


def _save_thumbnail(context, path, rig):
    """Save a small picture of the character, seen from the 3D viewport's angle, next to the item.

    Returns False when there is no viewport to take it from (for example in background mode).
    """
    if bpy.app.background or context.screen is None:
        return False
    area = next((area for area in context.screen.areas if area.type == "VIEW_3D"), None)
    region = next((region for region in area.regions if region.type == "WINDOW"), None) if area else None
    if region is None:
        return False
    space = area.spaces.active
    view = space.region_3d
    render = context.scene.render
    saved_render = (render.resolution_x, render.resolution_y, render.resolution_percentage, render.filepath)
    saved_view = (view.view_location.copy(), view.view_distance, space.overlay.show_overlays, space.show_gizmo)
    try:
        render.resolution_x = render.resolution_y = 256
        render.resolution_percentage = 100
        render.filepath = path
        space.overlay.show_overlays = False
        space.show_gizmo = False
        if view.view_perspective != "CAMERA":
            # Frame the character without turning the view: the picture keeps the angle the user chose.
            points = [rig.matrix_world @ bone.head for bone in rig.pose.bones]
            low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
            high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
            view.view_location = (low + high) / 2.0
            view.view_distance = max((high - low).length, 0.2) * 0.6
            view.update()
        with context.temp_override(area=area, region=region):
            bpy.ops.render.opengl(view_context=True)
        image = bpy.data.images.get("Render Result")
        if image is None:
            return False
        image.save_render(path)
    finally:
        render.resolution_x, render.resolution_y, render.resolution_percentage, render.filepath = saved_render
        view.view_location, view.view_distance, space.overlay.show_overlays, space.show_gizmo = saved_view
        view.update()
    return os.path.exists(path)


# ---------------------------------------------------------------- Blender glue
def _rig_or_report(operator, context):
    rig = find_rig(context)
    if rig is None:
        operator.report({"WARNING"}, "No character set up by Animate was found in this scene")
    return rig


def _save_rig_or_report(operator, context):
    rig = find_save_rig(context)
    if rig is None:
        operator.report({"WARNING"}, "No character set up by Animate or marked Motion Source was found in this scene")
    return rig


def store_item(context, rig, item):
    """Save `item` in the library, with a thumbnail when a viewport is there, and choose it in the list. Returns the
    Activity text. Raises library_store.LibraryError or OSError when it cannot be saved."""
    try:
        path = store.save_item(config_root(), item)
    except (store.LibraryError, OSError) as error:
        raise store.LibraryError("Could not save: %s" % error) from error
    pictured = _save_thumbnail(context, store.thumbnail_path(path), rig)
    refresh()
    context.scene.ky_library_search = ""
    context.scene.ky_library_item = "%s/%s" % (item["kind"], item["name"])
    has_face = bool((item.get("face") or {}).get("values")) or bool(item.get("gaze"))
    body_only = " (body only, no face animation)" if character.is_motion_source(rig) and not has_face else ""
    return "Saved %s '%s'%s%s" % (item["kind"], item["name"], body_only, "" if pictured else " (no thumbnail)")


class _SaveOperator:
    bl_options = {"REGISTER", "UNDO"}
    kind = "pose"

    def invoke(self, context, event):
        try:
            path = store.item_path(config_root(), self.kind, context.scene.ky_library_name)
        except store.LibraryError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.from_window = True   # Save Motion then runs as a job (also after the overwrite question)
        if os.path.exists(path):
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)


class KYOUSHVI_OT_SavePose(_SaveOperator, Operator):
    bl_idname = "kyoushvi.save_pose"
    bl_label = "Save Pose"
    bl_description = (
        "Save the character's current pose to your library under the name above, so it can be used "
        "on any character in any project. An item with the same name is replaced (a .bak copy is kept)"
    )
    kind = "pose"
    from_window: bpy.props.BoolProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        rig = _save_rig_or_report(self, context)
        if rig is None:
            return {"CANCELLED"}
        scene = context.scene
        if not store.slug(scene.ky_library_name):
            self.report({"ERROR"}, "Type a name for the pose first")
            return {"CANCELLED"}
        from setup_wizard.kyoushvi import copy_motion   # it builds on this module
        frame = scene.frame_current
        item = copy_motion.capture(context, rig, frame, frame, "pose", scene.ky_library_name,
                                   scene.ky_library_category)   # the face comes along since R5
        try:
            text = store_item(context, rig, item)
        except store.LibraryError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, text)
        return {"FINISHED"}


class KYOUSHVI_OT_SaveMotion(_SaveOperator, Operator):
    bl_idname = "kyoushvi.save_motion"
    bl_label = "Save Motion"
    bl_description = (
        "Save the character's animation over the scene's frame range (or the preview range when "
        "that is on) to your library as a short motion that can be pasted onto any character. Reads a frame "
        "at a time with progress below; Esc stops it and saves nothing"
    )
    bl_options = {"REGISTER"}   # a job: it pushes its own undo step when it is done (jobs.py)
    kind = "motion"
    from_window: bpy.props.BoolProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        rig = _save_rig_or_report(self, context)
        if rig is None:
            return {"CANCELLED"}
        scene = context.scene
        if not store.slug(scene.ky_library_name):
            self.report({"ERROR"}, "Type a name for the motion first")
            return {"CANCELLED"}
        first, last = ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range
                       else (scene.frame_start, scene.frame_end))
        if last - first < 1 or last - first + 1 > MAX_MOTION_FRAMES:
            self.report({"ERROR"}, "Set the frame range to the motion first (2 to %d frames; it is %d now)" % (
                MAX_MOTION_FRAMES, last - first + 1))
            return {"CANCELLED"}
        from setup_wizard.kyoushvi import copy_motion
        # Body, face, movement and the hair/chest it had (R5); Body / Face / Move / Hair choose what Apply uses.
        progress = copy_motion.Progress(last - first + 1)
        steps = copy_motion.capture_steps(bpy.context, rig, first, last, "motion", scene.ky_library_name,
                                          scene.ky_library_category, progress=progress)
        job = jobs.Job("Save Motion", steps, commit=lambda ctx, item: store_item(ctx, rig, item),
                       summary=lambda text: text, total=progress.total, text="starting")
        try:
            return jobs.start(context, job, operator=self, modal=None if self.from_window else False)
        except store.LibraryError as error:   # a synchronous run raises; a job in a window says it in Activity
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}


def _pose_text(entry, names, faces, eyes):
    return "Pose '%s' applied to %d controls%s%s" % (
        entry["name"], len(names), ", %s" % activity.count_text(faces, "face slider") if faces else "",
        ", eyes" if eyes else "")


def pose_job(context, rig, entry, item, *, part="WHOLE", blend=1.0, key=False, body=True, face=True):
    """A job (no frame loop: it all happens in its commit) that puts a library pose on the rig at the current frame,
    held by a character.Transaction so a failure changes nothing. Its result is (names, faces, unmatched, eyes)."""
    from setup_wizard.kyoushvi import copy_motion   # it builds on this module

    def commit(ctx, _value):
        with character.Transaction(ctx, [rig], "Apply Pose"):
            names = apply_pose(ctx, rig, item, part, blend, key) if body else []
            faces, unmatched, eyes = 0, [], ""
            if face:
                eyes = copy_motion.apply_pose_gaze(ctx, rig, item, key)
            if face and item.get("face"):
                faces, unmatched = copy_motion.apply_pose_face(ctx, rig, item["face"], key, eyes)
        if unmatched:
            activity.log(ctx, "WARNING", "%s of the pose's face has no match here: %s" % (
                activity.count_text(len(unmatched), "shape key"), ", ".join(unmatched[:4])))
        return names, faces, unmatched, eyes

    return jobs.Job("Apply Pose", iter(()), commit=commit,
                    summary=lambda result: _pose_text(entry, result[0], result[1], result[3]))


class KYOUSHVI_OT_ApplyLibraryItem(Operator):
    bl_idname = "kyoushvi.apply_library_item"
    bl_label = "Apply"
    bl_description = (
        "Put the chosen pose on the character at the current frame, or paste the chosen motion "
        "starting at the current frame (Body, Face, Move and Hair above choose what comes along). Works "
        "across characters from different games. Arms and legs that are used switch to FK. A motion is "
        "pasted a frame at a time with progress below; Esc stops it and changes nothing"
    )
    bl_options = {"REGISTER"}   # it runs as a job, which pushes its own undo step (jobs.py)

    def invoke(self, context, _event):
        return self._start(context, None)

    def execute(self, context):
        return self._start(context, False)

    def _start(self, context, modal):
        rig = _rig_or_report(self, context)
        if rig is None:
            return {"CANCELLED"}
        scene = context.scene
        entry = selected_entry(scene)
        if entry is None:
            self.report({"WARNING"}, "Choose a pose or a motion from the library first")
            return {"CANCELLED"}
        from setup_wizard.kyoushvi import copy_motion
        try:
            item = store.load_item(entry["path"])
            if scene.ky_library_flip:
                item = store.mirror_item(item)
            if entry["kind"] == "pose":
                if scene.ky_copy_body:
                    _names_for(rig, controls(rig), item, scene.ky_library_part)   # refused now, not in the job
                job = pose_job(bpy.context, rig, entry, item, part=scene.ky_library_part,
                               blend=scene.ky_library_blend, key=scene.ky_library_key, body=scene.ky_copy_body,
                               face=scene.ky_copy_face)
                return jobs.start(context, job, operator=self, modal=False)   # one frame: no need to wait
            job = copy_motion.apply_job(bpy.context, rig, item, scene.frame_current, part=scene.ky_library_part,
                                        ease=scene.ky_library_ease, body=scene.ky_copy_body,
                                        face=scene.ky_copy_face, move=scene.ky_copy_move, hair=scene.ky_copy_hair,
                                        label="Motion '%s'" % entry["name"], name="Apply Motion",
                                        target_name=rig.name, limbs=scene.ky_copy_limbs)
            return jobs.start(context, job, operator=self, modal=modal)
        except store.LibraryError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}


class KYOUSHVI_OT_DeleteLibraryItem(Operator):
    bl_idname = "kyoushvi.delete_library_item"
    bl_label = "Delete"
    bl_description = "Remove the chosen item from your library. The file is kept next to it as .bak"
    bl_options = {"REGISTER"}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        entry = selected_entry(context.scene)
        if entry is None:
            self.report({"WARNING"}, "Choose a pose or a motion from the library first")
            return {"CANCELLED"}
        try:
            store.delete_item(entry["path"])
        except (store.LibraryError, OSError) as error:
            self.report({"ERROR"}, "Could not delete: %s" % error)
            return {"CANCELLED"}
        refresh()
        self.report({"INFO"}, "'%s' removed from the library (kept as .bak)" % entry["name"])
        return {"FINISHED"}


class KYOUSHVI_OT_OpenLibraryFolder(Operator):
    bl_idname = "kyoushvi.open_library_folder"
    bl_label = "Open Library Folder"
    bl_description = "Show the folder on your computer where poses and motions are saved"

    def execute(self, context):
        folder = os.path.join(config_root(), "library")
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as error:
            self.report({"ERROR"}, "Could not create %s: %s" % (folder, error))
            return {"CANCELLED"}
        bpy.ops.wm.path_open(filepath=folder)
        return {"FINISHED"}


_DRAW_CACHE_MAX = 64
_WRAP_CACHE_MAX = 32
_draw_cache = {}
_wrap_cache = {}
_draw_epoch = 0
_draw_cache_enabled = True
_draw_stats = {"hits": 0, "misses": 0}
_last_draw_obj_count = -1
_DRAW_HARD_HANDLERS = ("load_pre", "load_post", "undo_pre", "undo_post", "redo_pre", "redo_post")


def invalidate_draw_cache(*_args):
    """Forget cached library draw queries and wrapped labels (X-03)."""
    global _draw_epoch
    _draw_epoch += 1
    _draw_cache.clear()
    _wrap_cache.clear()


@persistent
def _on_draw_invalidate(*_args):
    global _last_draw_obj_count
    _last_draw_obj_count = -1
    invalidate_draw_cache()


@persistent
def _on_draw_depsgraph(_scene, depsgraph=None):
    """Invalidate on structural/geometry updates; keep draw memo warm on transform-only posing/scrubbing."""
    global _last_draw_obj_count
    obj_count = len(bpy.data.objects)
    if obj_count != _last_draw_obj_count or depsgraph is None:
        _last_draw_obj_count = obj_count
        invalidate_draw_cache()
        return
    updates = depsgraph.updates
    if not updates:
        return
    for update in updates:
        if update.is_updated_geometry or not isinstance(update.id, bpy.types.Object) or not update.is_updated_transform:
            invalidate_draw_cache()
            return


def set_draw_cache(enabled):
    """Turn the Pose & Motion Library draw cache on or off (for tests)."""
    global _draw_cache_enabled
    _draw_cache_enabled = bool(enabled)
    invalidate_draw_cache()


def draw_cache_stats():
    """{"hits", "misses"} since the last reset_draw_cache_stats()."""
    return dict(_draw_stats)


def reset_draw_cache_stats():
    _draw_stats.update(hits=0, misses=0)


def _rig_signature(rig):
    """X-03 core rig key: (rig pointer, ky_made, action pointer, F-curve count)."""
    if rig is None:
        return (0, "", 0, 0)
    anim = rig.animation_data
    action = anim.action if anim is not None else None
    bag = keyops.channelbag(rig)
    return (
        rig.as_pointer(),
        str(rig.get(results.RECORD, "")),
        action.as_pointer() if action is not None else 0,
        len(bag.fcurves) if bag is not None else 0,
    )


def _draw_wrapped(layout, context, icon, text):
    """Memoized wrapped text for the library draw path (matches activity.draw_wrapped)."""
    if not _draw_cache_enabled:
        return activity.draw_wrapped(layout, context, icon, text)
    region = getattr(context, "region", None)
    width = region.width if region is not None else 0
    scale = round(float(activity.ui_scale(context)), 4)
    key = (text, width, scale, activity.MAX_LINES)
    lines = _wrap_cache.get(key)
    if lines is None:
        lines = activity.wrap(text, context, activity.MAX_LINES)
        if len(_wrap_cache) >= _WRAP_CACHE_MAX:
            _wrap_cache.clear()
        _wrap_cache[key] = lines
    column = layout.column(align=True)
    column.alert = False
    follow = "BLANK1" if icon != "NONE" else "NONE"
    for number, line in enumerate(lines):
        column.label(text=line, icon=icon if number == 0 else follow)
    return column


_DEFAULT_SELECTED_ENTRY = selected_entry


def draw(layout, context, main_scale=1.0):
    """The library: pick an item and apply it (the main button, `main_scale` tall), or save a new one."""
    scene = context.scene
    entries, problems = listing()
    if _draw_cache_enabled:
        rig = pm.current_rig(context)
        entries_key = (
            _draw_epoch,
            id(entries),
            len(entries),
            entries[0].get("id", "") if entries else "",
            _rig_signature(rig),
        )
        meta = _draw_cache.get(entries_key)
        if meta is not None:
            _draw_stats["hits"] += 1
            has_thumbs, by_id = meta
        else:
            _draw_stats["misses"] += 1
            has_thumbs = any(entry.get("thumbnail") for entry in entries)
            by_id = {entry["id"]: entry for entry in entries if "id" in entry}
            if len(_draw_cache) >= _DRAW_CACHE_MAX:
                _draw_cache.clear()
            _draw_cache[entries_key] = (has_thumbs, by_id)
        # Honor caller/test overrides of selected_entry; otherwise skip scene.ky_library_item when empty.
        if selected_entry is not _DEFAULT_SELECTED_ENTRY:
            entry = selected_entry(scene)
        else:
            entry = by_id.get(scene.ky_library_item) if by_id else None
    else:
        has_thumbs = any(entry.get("thumbnail") for entry in entries)
        if selected_entry is not _DEFAULT_SELECTED_ENTRY:
            entry = selected_entry(scene)
        else:
            entry = selected_entry(scene) if entries else None
    column = layout.column(align=True)
    column.prop(scene, "ky_library_search", text="", icon="VIEWZOOM")
    if has_thumbs:
        column.template_icon_view(scene, "ky_library_item", show_labels=True, scale=5.0, scale_popup=5.0)
    row = column.row(align=True)
    row.prop(scene, "ky_library_item", text="")
    row.operator(KYOUSHVI_OT_DeleteLibraryItem.bl_idname, text="", icon="TRASH")
    if problems:
        _draw_wrapped(layout, context, "ERROR", "%d unreadable file(s) in the library folder" % len(problems))
    from setup_wizard.kyoushvi import copy_motion
    column = layout.column(align=True)
    row = column.row(align=True)
    row.prop(scene, "ky_library_part", text="")
    row.prop(scene, "ky_library_flip", toggle=True)
    copy_motion.draw_includes(column, context)   # Body / Face / Move / Hair, also for Copy Motion below
    if entry is not None and entry["kind"] == "motion":
        column.prop(scene, "ky_library_ease")
        copy_motion.draw_limbs(column, context)   # only a motion uses it: a Pose leaves the limbs in FK
    else:
        row = column.row(align=True)
        row.prop(scene, "ky_library_blend", slider=True)
        row.prop(scene, "ky_library_key", text="", icon="KEYINGSET", toggle=True)
    row = layout.row(align=True)
    row.scale_y = main_scale
    row.operator(KYOUSHVI_OT_ApplyLibraryItem.bl_idname, icon="PASTEDOWN")
    draw_back_to_ik(layout, context)
    copy_motion.draw_copy(layout, context)
    box = layout.box()
    column = box.column(align=True)
    column.prop(scene, "ky_library_name")
    column.prop(scene, "ky_library_category")
    row = box.row(align=True)
    row.operator(KYOUSHVI_OT_SavePose.bl_idname, icon="OUTLINER_OB_ARMATURE")
    row.operator(KYOUSHVI_OT_SaveMotion.bl_idname, icon="ACTION")
    row.operator(KYOUSHVI_OT_OpenLibraryFolder.bl_idname, text="", icon="FILE_FOLDER")


_CLASSES = (KYOUSHVI_OT_SavePose, KYOUSHVI_OT_SaveMotion, KYOUSHVI_OT_ApplyLibraryItem,
            KYOUSHVI_OT_DeleteLibraryItem, KYOUSHVI_OT_OpenLibraryFolder, KYOUSHVI_OT_BackToIK)
_SCENE_PROPERTIES = {
    "ky_library_item": bpy.props.EnumProperty(
        name="Library Item", items=_item_choices, description="The saved pose or motion to use"),
    "ky_library_search": bpy.props.StringProperty(
        name="Search", description="Show only items whose name, category or type contains these words",
        options={"TEXTEDIT_UPDATE"}),
    "ky_library_part": bpy.props.EnumProperty(
        name="Part", items=_PART_ITEMS, default="WHOLE", description="Which part of the body the item is applied to"),
    "ky_library_flip": bpy.props.BoolProperty(
        name="Flip", default=False, description="Swap left and right, like a mirror image"),
    "ky_library_blend": bpy.props.FloatProperty(
        name="Blend", default=1.0, min=0.0, max=1.0,
        description="1 uses the library pose fully, lower values mix it with the current pose"),
    "ky_library_key": bpy.props.BoolProperty(
        name="Insert Keyframe", default=True,
        description="Also save the applied pose as keyframes on the current frame, so it stays when you change frame"),
    "ky_library_ease": bpy.props.IntProperty(
        name="Ease", default=6, min=0, max=60,
        description="Frames the motion takes to fade in from, and back out to, the animation already there"),
    "ky_library_name": bpy.props.StringProperty(name="Name", description="Name for the pose or motion you save"),
    "ky_library_category": bpy.props.StringProperty(
        name="Category", default="General", description="Group shown next to the name; the search looks at it too"),
}


def register():
    global _previews
    if _previews is None:
        _previews = bpy.utils.previews.new()
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name in _DRAW_HARD_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_draw_invalidate not in handlers:
            handlers.append(_on_draw_invalidate)
    if _on_draw_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_draw_depsgraph)
    invalidate_draw_cache()


def unregister():
    global _previews, _listing
    if _on_draw_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_draw_depsgraph)
    for name in _DRAW_HARD_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_draw_invalidate in handlers:
            handlers.remove(_on_draw_invalidate)
    invalidate_draw_cache()
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    if _previews is not None:
        bpy.utils.previews.remove(_previews)
        _previews = None
    _listing = None
