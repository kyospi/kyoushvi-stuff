# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Where the eyes look, from one character onto another (Kyoushvi, 20 Nov 2026: "motion mata tidak tercopy sama
sekali").

Every game moves the eyes its own way, checked on the test characters and Kyoushvi's files:
- Endfield turns the eyeballs (ORG-eye.L/R) towards a target bone 5 cm in front of the face (Eye-Track-Master);
- NTE moves a face rig control (CTRL-Eye-Aim, +-1 cm) that drives look_U/D/L/R and diagonal shape keys;
- WuWa moves a face panel control (EyeTracker) over Pupil_* shape keys.
So the gaze itself is kept: per frame (sideways, up) as a share of a full look, in the rig's own axes (+ sideways =
towards the rig's +X, the character's left; + up = +Z). Measured, never guessed from names: NTE's look_R moves the
irises towards -X and its control's X axis points along -X; Endfield's target bone has its Z axis down.
- Read on the source from the eyeballs (their turn from rest in the head's frame; FULL_TURN is a full look) or, with
  none, from the look shape keys (each key's direction from how its vertices move; only the keys along an axis, as a
  diagonal key adds to the two axis keys on NTE).
- Written on the target through its gaze control, probed: moved a little along its own two axes, the eyes are read,
  and each frame's location solves for the gaze wanted (within its limits). With no working control, the look keys'
  face sliders are set.
Spec: docs/kyoushvi/specs/R5-copy-motion.md.
"""
import math

import numpy as np
from mathutils import Matrix, Vector

from setup_wizard.kyoushvi import character_profile, face_sliders, lipsync
from setup_wizard.kyoushvi import performance_mode as pm

FULL_TURN = math.radians(25.0)   # an eyeball turned this far looks fully aside (Endfield's target range on Fluorite)
_EYEBALLS = character_profile.EYEBALL_BONES
_CONTROLS = character_profile.EYE_CONTROL_BONES
_LOOK = character_profile.LOOK_KEY
_Y = Vector((0.0, 1.0, 0.0))
_MOVES = 0.02    # a gaze below this share of a full look does not count as the eyes moving
_ALONG = 0.97    # a look key this aligned with an axis (cos 14 degrees) is an axis key


# ---------------------------------------------------------------- reading
def eyeballs(rig):
    """The two eyeball pose bones, or []."""
    for pair in _EYEBALLS:
        if all(name in rig.pose.bones for name in pair):
            return [rig.pose.bones[name] for name in pair]
    return []


def eyeball_gaze(eyes):
    """(sideways, up) of the eyeballs as posed now, as shares of a full look, in the rig's axes."""
    sideways = up = 0.0
    for eye in eyes:
        parent = eye.parent
        frame = parent.bone.matrix_local.to_3x3() if parent else Matrix.Identity(3)
        now = (parent.matrix.inverted() @ eye.matrix).to_3x3() if parent else eye.matrix.to_3x3()
        rest = (parent.bone.matrix_local.inverted() @ eye.bone.matrix_local).to_3x3() if parent else \
            eye.bone.matrix_local.to_3x3()
        d = (frame @ now @ _Y).normalized()     # where it looks, the head's own turn taken out
        r = (frame @ rest @ _Y).normalized()
        sideways += math.atan2(d.x, -d.y) - math.atan2(r.x, -r.y)
        up += math.asin(max(-1.0, min(1.0, d.z))) - math.asin(max(-1.0, min(1.0, r.z)))
    count = max(len(eyes), 1)
    return sideways / count / FULL_TURN, up / count / FULL_TURN


def look_directions(scene, rig, names):
    """{look key: ((sideways, up) unit direction, weight)} measured from the meshes: where the key moves its
    vertices most, in the rig's axes. Weight 0.5 for a key that moves one eye only (two of them make a look). Keys
    that mostly grow or shrink (a pupil's size) are left out."""
    found = {}
    to_rig = rig.matrix_world.inverted()
    for obj in pm.character_meshes(scene, [rig]):
        keys = obj.data.shape_keys
        if keys is None:
            continue
        count = len(obj.data.vertices)
        matrix = np.array(to_rig @ obj.matrix_world)
        base = None
        for block in keys.key_blocks:
            if block.name in found or block.name not in names or not _LOOK.search(block.name):
                continue
            if base is None:
                base = np.empty(count * 3)
                keys.reference_key.data.foreach_get("co", base)
                base = base.reshape(-1, 3)
            moved = np.empty(count * 3)
            block.data.foreach_get("co", moved)
            delta = (moved.reshape(-1, 3) - base) @ matrix[:3, :3].T
            size = np.linalg.norm(delta, axis=1)
            if size.max() < 1e-5:
                continue
            chosen = size > 0.3 * size.max()
            mean = delta[chosen].mean(axis=0)
            aside = math.hypot(mean[0], mean[2])
            if aside < 0.4 * size.max():
                continue
            spots = base[chosen] @ matrix[:3, :3].T + matrix[:3, 3]
            both = spots[:, 0].min() < -0.005 and spots[:, 0].max() > 0.005
            found[block.name] = ((mean[0] / aside, mean[2] / aside), 1.0 if both else 0.5)
    return found


def axis_keys(directions):
    """The look keys that move along one axis (a diagonal key adds to the two axis keys on NTE). Within 14 degrees:
    Elyms' diagonal keys are only 23 degrees off the side (the irises move less up and down)."""
    return {name: entry for name, entry in directions.items()
            if abs(entry[0][0]) > _ALONG or abs(entry[0][1]) > _ALONG}


def keys_gaze(directions, values):
    """(sideways, up) from look key values ({name: value})."""
    sideways = up = 0.0
    for name, ((x, z), weight) in axis_keys(directions).items():
        value = values.get(name, 0.0)
        sideways += weight * value * x
        up += weight * value * z
    return sideways, up


# ---------------------------------------------------------------- writing
class Writer:
    """How the gaze is put on a character: mode "control" (a face rig bone, probed) or "keys" (face sliders)."""

    def __init__(self, mode, control=None, axes=None, solve=None, directions=None, base=(0.0, 0.0)):
        self.mode, self.control, self.axes, self.solve, self.directions = mode, control, axes, solve, directions
        self.base = np.asarray(base, dtype=float)   # the gaze with the control at 0 (a target bone a little aside)

    def channels(self, rig):
        """[(data path, index)] of the channels this writer keys, in the order values_for and gaze_of use."""
        if self.mode == "control":
            path = rig.pose.bones[self.control].path_from_id("location")
            return [(path, index) for index, _low, _high in self.axes]
        owner = face_sliders.owner(rig)
        return [(face_sliders.slider_path(rig, face_sliders.prop_name(name)), 0) for name in axis_keys(self.directions)
                if face_sliders.prop_name(name) in owner]

    def values_for(self, rig, gazes):
        """{(data path, index): values} that pose the gazes (a list of (sideways, up)), within the control's limits
        (a look key between 0 and 1)."""
        gazes = np.asarray(gazes, dtype=float).reshape(-1, 2)
        out = {}
        if self.mode == "control":
            path = rig.pose.bones[self.control].path_from_id("location")
            locations = (gazes - self.base) @ self.solve.T   # [frames, 2] along the control's two axes
            for column, (index, low, high) in enumerate(self.axes):
                values = locations[:, column]
                out[(path, index)] = np.clip(values, low, high) if low is not None else values
            return out
        owner = face_sliders.owner(rig)
        for name, ((x, z), _weight) in axis_keys(self.directions).items():
            prop = face_sliders.prop_name(name)
            if prop in owner:
                out[(face_sliders.slider_path(rig, prop), 0)] = np.clip(gazes[:, 0] * x + gazes[:, 1] * z, 0.0, 1.0)
        return out

    def gaze_of(self, rig, values):
        """[(sideways, up)] the channel values pose ({(data path, index): values}, as values_for gives them): the
        inverse of values_for inside the limits. A channel left out counts as 0."""
        count = max((len(np.atleast_1d(column)) for column in values.values()), default=1)
        if self.mode == "control":
            locations = np.zeros((count, len(self.axes)))
            for column, key in enumerate(self.channels(rig)):
                if key in values:
                    locations[:, column] = np.atleast_1d(values[key])
            return locations @ np.linalg.inv(self.solve).T + self.base
        names = {(face_sliders.slider_path(rig, face_sliders.prop_name(name)), 0): name
                 for name in axis_keys(self.directions)}
        gazes = np.zeros((count, 2))
        for key, column in values.items():
            if key in names:
                (x, z), weight = self.directions[names[key]]
                column = np.atleast_1d(np.asarray(column, dtype=float))
                gazes[:, 0] += weight * column * x
                gazes[:, 1] += weight * column * z
        return gazes

    def write(self, rig, gazes, start):
        """Key the gaze (a list of (sideways, up)) from `start`, one key per frame. Returns what moved the eyes."""
        for (path, index), values in self.values_for(rig, gazes).items():
            lipsync.write_curve(rig, path, index, values, start, None)
        return self.control if self.mode == "control" else "look keys"

    def put(self, rig, gaze, frame=None):
        """Pose the gaze now (a library pose); keyed at `frame` when given. Returns what moved the eyes."""
        gaze = np.asarray(gaze, dtype=float)
        if self.mode == "control":
            bone = rig.pose.bones[self.control]
            location = self.solve @ (gaze - self.base)
            for column, (index, low, high) in enumerate(self.axes):
                value = float(location[column])
                bone.location[index] = min(max(value, low), high) if low is not None else value
                if frame is not None:
                    bone.keyframe_insert("location", index=index, frame=frame, group="Face")
            return self.control
        owner = face_sliders.owner(rig)
        for name, ((x, z), _weight) in axis_keys(self.directions).items():
            prop = face_sliders.prop_name(name)
            if prop in owner:
                owner[prop] = float(min(max(gaze[0] * x + gaze[1] * z, 0.0), 1.0))
                if frame is not None:
                    owner.keyframe_insert('["%s"]' % prop, frame=frame, group="Face")
        rig.update_tag()
        return "look keys"


def _limits(control):
    """[(axis index, low, high)] of the control's two moving axes (from its Limit Location), or X and Z unlimited."""
    for constraint in control.constraints:
        if constraint.type == "LIMIT_LOCATION" and constraint.owner_space == "LOCAL":
            axes = [(index, getattr(constraint, "min_" + axis), getattr(constraint, "max_" + axis))
                    for index, axis in enumerate("xyz")
                    if getattr(constraint, "use_min_" + axis) and getattr(constraint, "use_max_" + axis)
                    and getattr(constraint, "max_" + axis) - getattr(constraint, "min_" + axis) > 1e-6]
            if len(axes) == 2:
                return axes
    return [(0, None, None), (2, None, None)]


def _sensor(context, rig, eyes, directions, keys):
    """A function reading the gaze as posed now (eyeballs, or the look keys' evaluated values)."""
    if eyes:
        def read():
            context.view_layer.update()
            return np.array(eyeball_gaze(eyes))
        return read

    def read():
        context.view_layer.update()
        depsgraph = context.evaluated_depsgraph_get()
        values = {}
        for key in keys:
            evaluated = key.evaluated_get(depsgraph)
            for name in directions:
                if name in evaluated.key_blocks:
                    values[name] = evaluated.key_blocks[name].value
        return np.array(keys_gaze(directions, values))
    return read


def _probe(context, control, axes, sense):
    """(gaze per metre along each of the control's two axes (2x2), gaze with the control at 0), measured by moving
    it a little either way from 0. From 0, not from where it is now: an eye target bone turns the eyes less per cm
    the further aside it already is (Fluorite's, 5 cm in front of the face, read 7 % too far when probed aside)."""
    context.view_layer.update()   # flush any pending rig.update_tag() so F-curves do not overwrite zero below
    saved = control.location.copy()
    try:
        zero = saved.copy()
        for index, _low, _high in axes:
            zero[index] = 0.0
        control.location = zero
        base = sense()
        columns = []
        for index, _low, high in axes:
            step = 0.5 * high if high else 0.01
            ends = []
            for sign in (1.0, -1.0):
                moved = zero.copy()
                moved[index] = sign * step
                control.location = moved
                ends.append(sense())
            columns.append((ends[0] - ends[1]) / (2.0 * step))
    finally:
        control.location = saved
        context.view_layer.update()
    return np.array(columns).T, base


def writer(context, rig):
    """How to put a gaze on this character, or None when nothing moves its eyes. The control is probed with the
    eyeballs and with the look keys (a rig can have eyeball bones the control does not turn)."""
    scene = context.scene
    names = face_sliders.names(rig) or [b.name for obj in pm.character_meshes(scene, [rig])
                                        if obj.data.shape_keys for b in obj.data.shape_keys.key_blocks]
    directions = look_directions(scene, rig, names)
    eyes = eyeballs(rig)
    control = next((rig.pose.bones[name] for name in _CONTROLS if name in rig.pose.bones), None)
    keys = {obj.data.shape_keys for obj in pm.character_meshes(scene, [rig]) if obj.data.shape_keys}
    if control is not None:
        axes = _limits(control)
        sensors = ([eyes] if eyes else []) + ([[]] if axis_keys(directions) else [])
        for sensor_eyes in sensors:
            effect, base = _probe(context, control, axes, _sensor(context, rig, sensor_eyes, directions, keys))
            if abs(np.linalg.det(effect)) > 1e-3:
                return Writer("control", control.name, axes, np.linalg.inv(effect), base=base)
    if axis_keys(directions) and face_sliders.is_set_up(rig):
        return Writer("keys", directions=directions)
    return None


# ---------------------------------------------------------------- reading a whole motion (Copy Motion's capture)
class Reader:
    """Reads the source's gaze on every frame: from the eyeballs when they turn, else from the look keys' values
    (some rigs carry eyeball bones that never move)."""

    def __init__(self, scene, rig, names):
        self.eyes = eyeballs(rig)
        self.directions = look_directions(scene, rig, names)
        self.samples = []
        self.used_keys = False

    @property
    def works(self):
        return bool(self.eyes or axis_keys(self.directions))

    def sample(self):
        if self.eyes:
            self.samples.append(eyeball_gaze(self.eyes))

    def finish(self, face_values, count):
        """[(sideways, up)] per frame, or None when the eyes never move. `face_values`: {key: [value per frame]}."""
        gazes = self.samples if _moves(self.samples) else []
        if not gazes and axis_keys(self.directions):
            gazes = [keys_gaze(self.directions, {name: values[index] for name, values in face_values.items()})
                     for index in range(count)]
            self.used_keys = _moves(gazes)
        if not _moves(gazes):
            return None
        return [[round(float(g[0]), 4), round(float(g[1]), 4)] for g in gazes]

    def look_keys(self):
        """The look keys the gaze was read from (left out of the face copy when the gaze is written, so they are
        not put on twice)."""
        return sorted(self.directions) if self.used_keys else []


def _moves(gazes):
    return bool(gazes) and max(math.hypot(*g) for g in gazes) >= _MOVES


# ---------------------------------------------------------------- looking at a point (Q-16 Look at camera / object)
# Where the eyes are: a pair of eye bones (the eyeballs above, WuWa Eye.L/R, NTE Bon_eyeball_*, Endfield eye.L/R),
# or, on a face without them, the irises the look keys move. The gaze is worked out in the frame of the bone the eyes
# sit on (their parent: the head), as eyeball_gaze reads it: + sideways towards the rig's +X, + up towards +Z.
_EYE_POINTS = character_profile.EYE_POINT_BONES


class Anchor:
    """Where a character's eyes are: `frame` (pose bone name the eyes move with, "" = the rig object), `offset`
    (their midpoint in that bone's rest space) and `rest` ((sideways, up) of the eyes' rest direction, radians)."""

    def __init__(self, frame, offset, rest=(0.0, 0.0)):
        self.frame, self.offset, self.rest = frame, Vector(offset), tuple(rest)


def _moves_with_gaze(bone):
    """Whether the bone is an eye control or hangs under one (WuWa's Eye.L/R are children of EyeTracker): such a
    bone moves when the gaze is written, so it cannot say where the head is."""
    while bone is not None:
        if bone.name in _CONTROLS:
            return True
        bone = bone.parent
    return False


def _frame_bone(rig, bones):
    """The bone the eyes sit on: their first parent that does not move with the gaze, else the face sliders' head."""
    parent = bones[0].parent
    while parent is not None and _moves_with_gaze(parent):
        parent = parent.parent
    return parent if parent is not None else face_sliders.holder(rig)


def _rest_turn(rig, bones):
    """(sideways, up) radians of the eye bones' rest direction (their +Y), in their parent's rest frame."""
    sideways = up = 0.0
    for bone in bones:
        d = bone.bone.matrix_local.to_3x3() @ _Y
        d.normalize()
        sideways += math.atan2(d.x, -d.y)
        up += math.asin(max(-1.0, min(1.0, d.z)))
    return sideways / len(bones), up / len(bones)


def eye_anchor(scene, rig, directions=None):
    """The Anchor of the rig's eyes, or None when neither eye bones nor look keys say where they are."""
    spots = _iris_spots(scene, rig, directions)
    for pair in _EYE_POINTS:
        if all(name in rig.pose.bones for name in pair):
            bones = [rig.pose.bones[name] for name in pair]
            frame = _frame_bone(rig, bones)
            middle = (bones[0].bone.head_local + bones[1].bone.head_local) / 2.0
            if _moves_with_gaze(bones[0]) and spots is not None:
                middle = spots   # eye controls (WuWa Eye.L/R sit 3-4 cm in front of the face): the irises instead
            local = frame.bone.matrix_local.inverted() @ middle if frame is not None else middle
            rest = _rest_turn(rig, bones) if pair in _EYEBALLS else (0.0, 0.0)
            return Anchor(frame.name if frame is not None else "", local, rest)
    if spots is None:
        return None
    frame = face_sliders.holder(rig)
    local = frame.bone.matrix_local.inverted() @ spots if frame is not None else spots
    return Anchor(frame.name if frame is not None else "", local)


def _iris_spots(scene, rig, directions):
    """Midpoint (rig space, rest) of the vertices the look keys move, or None."""
    names = list(directions or ())
    if not names:
        return None
    to_rig = rig.matrix_world.inverted()
    found = []
    for obj in pm.character_meshes(scene, [rig]):
        keys = obj.data.shape_keys
        if keys is None:
            continue
        count = len(obj.data.vertices)
        base = np.empty(count * 3)
        keys.reference_key.data.foreach_get("co", base)
        base = base.reshape(-1, 3)
        matrix = np.array(to_rig @ obj.matrix_world)
        for name in names:
            block = keys.key_blocks.get(name)
            if block is None:
                continue
            moved = np.empty(count * 3)
            block.data.foreach_get("co", moved)
            size = np.linalg.norm(moved.reshape(-1, 3) - base, axis=1)
            if size.max() < 1e-6:
                continue
            spots = base[size > 0.3 * size.max()] @ matrix[:3, :3].T + matrix[:3, 3]
            found.append(spots.mean(axis=0))
        if found:
            break
    if not found:
        return None
    return Vector(np.mean(found, axis=0).tolist())


def look_gaze(rig, anchor, point, limit=1.0):
    """(sideways, up) as shares of a full look that aim the eyes at `point` (world space) with the rig as posed now
    (the head's turn taken out, as eyeball_gaze reads the eyes), each kept within -limit..limit."""
    frame = rig.pose.bones.get(anchor.frame) if anchor.frame else None
    pose = frame.matrix if frame is not None else Matrix.Identity(4)
    rest = frame.bone.matrix_local.to_3x3() if frame is not None else Matrix.Identity(3)
    eyes = pose @ anchor.offset
    target = rig.matrix_world.inverted() @ Vector(point)
    d = rest @ (pose.to_3x3().inverted() @ (target - eyes))
    if d.length < 1e-9:
        return 0.0, 0.0
    d.normalize()
    sideways = (math.atan2(d.x, -d.y) - anchor.rest[0]) / FULL_TURN
    up = (math.asin(max(-1.0, min(1.0, d.z))) - anchor.rest[1]) / FULL_TURN
    return max(-limit, min(limit, sideways)), max(-limit, min(limit, up))


# ---------------------------------------------------------------- helpers for automatic glances (W-03)
def has_gaze_animation(rig, gaze_writer, start, end):
    """True when the rig already has gaze keyframes in [start, end] on `gaze_writer`'s channels or on its eyeballs."""
    from setup_wizard.kyoushvi import keyops
    channels = set(gaze_writer.channels(rig))
    ball_paths = {eye.path_from_id(prop) for eye in eyeballs(rig)
                  for prop in ("rotation_quaternion", "rotation_euler", "rotation_axis_angle")}
    for curve in keyops.fcurves(rig):
        if (curve.data_path, curve.array_index) not in channels and curve.data_path not in ball_paths:
            continue
        if any(start <= point.co.x <= end for point in curve.keyframe_points):
            return True
    return False


def current_gaze(rig, gaze_writer):
    """The current static (sideways, up) gaze posed on `gaze_writer`'s channels (around (0, 0) at rest)."""
    columns = {}
    for path, index in gaze_writer.channels(rig):
        current = rig.path_resolve(path)
        value = float(current[index]) if hasattr(current, "__len__") else float(current)
        columns[(path, index)] = [value]
    if not columns:
        return 0.0, 0.0
    gaze = gaze_writer.gaze_of(rig, columns)
    return float(gaze[0, 0]), float(gaze[0, 1])
