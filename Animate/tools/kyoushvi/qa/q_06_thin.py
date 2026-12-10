# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-06 measurements: how many keys a generated motion leaves and how far a thinned curve strays (ROADMAP-10 Q-06).

Spec: docs/kyoushvi/specs/Q-06.md. Findings PERF-12 and MOTION-08 (AUDIT-10.json), decision D-5.

    blender --background --factory-startup --python tools/kyoushvi/qa/q_06_thin.py [-- options]
        --root <checkout>     measure that checkout's add-on (also: env Q_06_ROOT); default: this checkout.
                              A checkout of kyoushvi/main gives the numbers before Q-06
        --only spring,dance,ledger,kinds     the scenarios to run (default: all four)
        --strands full|hero   spring scenario: 146 hair and cloth bones (default), or only the Hero's own 7
        --frames 900          spring scenario: frames baked
        --smoothing CONT_ACCEL|NONE   spring scenario: the "Auto Smoothing" new F-curves get (Preferences > Animation
                              > F-Curves; Blender's default is CONT_ACCEL), so Make Spring's curves are born that way
        --repeat 3            spring scenario: time the thinning this many times (the median is reported)
        --fps 30              build every scene at 24, 30 or 60 frames per second (the invariants harness's rates;
                              the frame counts stay the same, so the motions last longer or shorter)
        --baked <file.blend>  instead of the scenarios: measure a file of your own whose rig has Make Spring keys
                              (PERF-12 names Changli), the spring numbers below; --rig <name> when several rigs have
                              them. The file is only read: copies go to --work
        --work <folder>       keep the built .blend files there (default: a temporary folder)

One printed line starts with "METRICS " and carries every number as JSON. Everything is measured from outside the
thinner: key counts from the F-curves, deviations from FCurve.evaluate before and after (whole frames and between
them) and from the evaluated pose, ownership from keyops.fingerprint. When the loaded add-on has no
keyops.thin_owned / thin_fcurves (kyoushvi/main today) the same scenes are measured as they are: one key per frame,
ratio 1.0. That is the "before".

Scenarios (synthetic characters of qa/invariants.py; no game assets)
    spring   PERF-12 / ROADMAP Q-06. The Hero with 146 hair and cloth bones (15 hair strands of 3 to 11 bones on
             the head, 11 cloth strands on the hips and the chest) walks for 900 frames (Make Walk; 30 fps) while
             the user's own keys turn the neck (head turns) and the torso; the spring bakes hair and clothes with
             the panel's default Feels into the rig's action (bake_spring_in_action: ledger keys as Magic and files
             before Q-12 have them; since Q-12 the Make Spring button writes the spring layer, whose thinning
             q_06_wiring_blender.py measures); then keyops.thin_owned(rig, "spring"). Numbers: keys before and
             after, the ratio, the largest angle between the rotation before and after at every frame and at every
             eighth of a frame between frames ("between": also at points a thinner that checks quarter frames
             never looks at), the same from the evaluated pose, how far the strand tips moved, seconds, the size
             of the saved file.
             "linear_rule": what the straight-line rule of lipsync._thin keeps at the same tolerance (the four
             quaternion channels together, as the MOTION-08 fix words it) and how far Blender's real curve through
             those keys strays (PERF-12: "only measures linear error"). "walk": how many of the walk's own keys
             sit between frames (MOTION-08 verify; the walk is not thinned here).
    dance    MOTION-08. The Twin dances for 240 frames (Make Dance at 120 BPM plus the user's own pose-to-pose
             keys on arms, hands, fingers, shoulders, head and chest); Copy Motion pastes it onto the Hero: one key
             on every frame of about 55 controls. Then thin_owned(rig, "copy", tol_deg=0.5). Numbers: keys per
             frame per control (all controls, and only those that move), the largest deviation in degrees
             (quaternion and Euler controls) and millimetres (the torso), whether the channels of one control share
             their key frames, keys off whole frames. Measured a second time with the default 0.3 degrees.
    ledger   The file seeded like a user's (keys of the user on every control, also on the hair bones, before,
             inside and after the bake). Make Walk, the spring into the action (as above), thin_owned, then: the
             keys the spring does not own are bit-identical (keyops.fingerprint), the curves outside the bake
             evaluate the same, another feature writes over thinned frames and is cleared in both orders, Make
             Spring again (since Q-12 the button moves those keys into the spring layer), Clear Spring gives back
             exactly what was there before the bake. "partial": only a frame range of only the hair.
    baked    (--baked) a file of Kyoushvi's: the same numbers as "spring" for the rig's Make Spring keys, other
             objects' keys hashed before and after, Clear after thinning against Clear of the file as it was.
    kinds    keyops.thin_fcurves on plain curves without a ledger, 240 frames with a key on each: quaternion, Euler,
             axis-angle, location, scale, a custom property, a shape key value, and a quaternion whose keys are
             partly not automatic Bezier keys (CONSTANT, LINEAR, VECTOR, FREE, ALIGNED). Once with the defaults,
             once with tolerances for scale and for other values. Numbers per kind: keys before and after, the
             largest deviation in that kind's unit at every eighth of a frame, whether the curves were left untouched,
             and for the mixed curve: its special keys bit-identical and the curve around them unchanged.
"""
import argparse
import json
import math
import os
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Quaternion, Vector

HERE = Path(__file__).resolve().parents[1]            # tools/kyoushvi
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from qa import invariants, metrics  # noqa: E402

SPRING = "spring"     # ledger names of the features measured here (inputs, not thresholds)
COPY = "copy"
WALK = "walk"
PROBE = "q06probe"    # a feature name of this script: another feature writing over thinned frames
EVERY_FRAME = "ky_keys_every_frame"   # the D-5 Scene option (keyops.EVERY_FRAME_PROP)
FPS = 30              # frames per second of every scene; --fps changes it (use_rate)
BPM = 120.0

# More hair and clothes for the Hero, so the scene has as many spring bones as the audit's character (PERF-12:
# 146 bones x 4 channels): name, bone collection, parent, strands, bones per strand, bone length in metres, where
# around the parent each strand starts (degrees from the front, counter-clockwise from above), radius, drop.
STRANDS = (
    ("bang", "Hair", "DEF-spine.006", 4, 3, 0.05, (-40.0, -15.0, 15.0, 40.0), 0.09, 0.02),
    ("side", "Hair", "DEF-spine.006", 4, 6, 0.07, (-100.0, -70.0, 70.0, 100.0), 0.10, 0.04),
    ("back", "Hair", "DEF-spine.006", 5, 8, 0.09, (140.0, 160.0, 180.0, 200.0, 220.0), 0.10, 0.05),
    ("tail", "Hair", "DEF-spine.006", 1, 11, 0.08, (180.0,), 0.13, 0.0),
    ("hem", "Clothes", "DEF-spine", 8, 5, 0.11, (0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0), 0.17, 0.0),
    ("ribbon", "Clothes", "DEF-spine.003", 2, 6, 0.08, (150.0, 210.0), 0.14, 0.0),
)
# The user's own turns in the spring scenario: control, seed, largest yaw / pitch / roll in degrees, seconds held
# between two turns (range), seconds a turn takes (range).
TURNS = (
    ("neck", 11, 45.0, 18.0, 10.0, (1.2, 3.5), (0.35, 0.9)),
    ("torso", 12, 25.0, 8.0, 6.0, (2.5, 5.0), (0.7, 1.4)),
)
# The user's pose-to-pose keys in the dance: largest angle in degrees per kind of control.
GESTURES = (
    (("upper_arm_fk.L", "upper_arm_fk.R"), 40.0), (("forearm_fk.L", "forearm_fk.R"), 45.0),
    (("hand_fk.L", "hand_fk.R"), 25.0), (("head", "neck", "chest"), 12.0), (("shoulder.L", "shoulder.R"), 12.0),
)
FINGERS = ("f_index", "f_middle", "f_ring", "f_pinky", "thumb")
FINGER_JOINTS = tuple(".%02d.%s" % (joint, side) for joint in (1, 2, 3) for side in "LR")
FINGER_ANGLE = 20.0
MOVING = 1.0          # degrees: a control that turns less than this over the whole dance counts as standing still

# The kinds scenario: objects with plain keys (no ledger) on every frame of 1..KIND_FRAMES.
KINDS = "Q06 Kinds"   # an Empty: one group of curves per kind of channel
MIXED = "Q06 Mixed"   # an Empty whose quaternion keys are partly not automatic Bezier keys
FACE = "Q06 Face"     # a mesh with one shape key
KIND_FRAMES = 240
SLIDER = '["q06_slider"]'
SMILE = 'key_blocks["Smile"].value'
# name, object, data path, channels, unit of the deviation, auto_smoothing of the curves
KIND_GROUPS = (
    ("quaternion", KINDS, "rotation_quaternion", 4, "deg", "CONT_ACCEL"),
    ("euler", KINDS, "rotation_euler", 3, "deg", "CONT_ACCEL"),
    ("axis_angle", KINDS, "rotation_axis_angle", 4, "deg", "NONE"),
    ("location", KINDS, "location", 3, "mm", "CONT_ACCEL"),
    ("scale", KINDS, "scale", 3, "scale", "CONT_ACCEL"),
    ("custom", KINDS, SLIDER, 1, "value", "CONT_ACCEL"),
    ("shape_key", FACE, SMILE, 1, "value", "NONE"),
    ("mixed", MIXED, "rotation_quaternion", 4, "deg", "CONT_ACCEL"),
)
# MIXED: first frame, last frame, what the keys of all four channels are there
BLOCKS = ((40, 60, "CONSTANT"), (100, 120, "LINEAR"), (150, 155, "VECTOR"), (180, 185, "FREE"), (200, 202, "ALIGNED"))
LONE = (220, 2)       # MIXED: one hand-made (FREE) key on one channel only: frame, array index


# ---------------------------------------------------------------- the add-on under measurement
def use_checkout(root):
    """Put `root` first on the module path, so its setup_wizard is the add-on that gets enabled."""
    root = str(Path(root).resolve())
    loaded = sys.modules.get("setup_wizard")
    if loaded is not None and Path(loaded.__file__).resolve().parents[1] != Path(root):
        raise RuntimeError("setup_wizard is already loaded from %s" % Path(loaded.__file__).resolve().parents[1])
    if root in sys.path:
        sys.path.remove(root)
    sys.path.insert(0, root)


def addon_folder():
    import setup_wizard
    return os.path.dirname(os.path.realpath(setup_wizard.__file__))


def keyops_module():
    from setup_wizard.kyoushvi import keyops
    return keyops


def thinner():
    """keyops.thin_owned of the loaded add-on, or None when it has none (the state before Q-06)."""
    return getattr(keyops_module(), "thin_owned", None)


def _plain(value):
    """What a thinner returned, as something json can hold."""
    if hasattr(value, "_asdict"):
        return {key: _plain(item) for key, item in value._asdict().items()}
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value[:50]]
    if isinstance(value, (bool, int, str)) or value is None:
        return value
    if isinstance(value, float):
        return round(value, 6)
    return repr(value)


def _load():
    """The machine's load average (1, 5, 15 minutes), or [] where the system has none (Windows)."""
    loadavg = getattr(os, "getloadavg", None)
    if loadavg is None:
        return []
    try:
        return [round(value, 2) for value in loadavg()]
    except OSError:
        return []


# ---------------------------------------------------------------- measuring (nothing here asks the thinner)
def owned_groups(rig, feature, suffixes=None):
    """{data_path: [FCurve by array index]} of the curves `feature` owns keys on (per the key ledger)."""
    keyops = keyops_module()
    found = {}
    for row in keyops.owned(rig, feature):
        if suffixes is not None and not row.data_path.endswith(suffixes):
            continue
        curve = keyops.find_fcurve(rig, row.data_path, row.index)
        if curve is not None:
            found.setdefault(row.data_path, {})[row.index] = curve
    return {path: [by_index[index] for index in sorted(by_index)] for path, by_index in found.items()}


def refresh(rig, groups):
    """The same groups with their F-curves looked up again (a Clear or an Update may have replaced them)."""
    keyops = keyops_module()
    fresh = {}
    for path, curves in groups.items():
        found = [keyops.find_fcurve(rig, path, curve_index) for curve_index in range(8)]
        fresh[path] = [curve for curve in found if curve is not None][:len(curves)]
    return fresh


def positions(start, end):
    """(every whole frame, every eighth of a frame between them) of [start, end]."""
    whole = [float(frame) for frame in range(int(start), int(end) + 1)]
    return whole, [frame + part / 8.0 for frame in whole[:-1] for part in range(1, 8)]


def sample(curves, frames):
    """FCurve.evaluate of each curve at each frame: array (curves, frames)."""
    values = np.empty((len(curves), len(frames)))
    for number, curve in enumerate(curves):
        evaluate = curve.evaluate
        values[number] = [evaluate(frame) for frame in frames]
    return values


def capture(groups, start, end):
    """{data_path: (values at whole frames, values between them)} as Blender evaluates the curves now."""
    whole, between = positions(start, end)
    return {path: (sample(curves, whole), sample(curves, between)) for path, curves in groups.items()}


def angle_deg(first, second):
    """Degrees between two rotations given as quaternion columns (4, n); normalized as Blender's pose does."""
    first_length = np.linalg.norm(first, axis=0)
    second_length = np.linalg.norm(second, axis=0)
    first_length[first_length == 0.0] = 1.0
    second_length[second_length == 0.0] = 1.0
    dot = np.abs((first * second).sum(axis=0)) / (first_length * second_length)
    return np.degrees(2.0 * np.arccos(np.minimum(dot, 1.0)))


def euler_angle_deg(first, second, mode):
    """Degrees between two Euler rotations given as columns (3, n) in rotation mode `mode` (exact, per sample)."""
    worst = np.empty(first.shape[1])
    for column in range(first.shape[1]):
        one = Euler(first[:, column], mode).to_quaternion()
        other = Euler(second[:, column], mode).to_quaternion()
        worst[column] = math.degrees(one.rotation_difference(other).angle)
    return worst


def rotation_deviation(before, after):
    """How far quaternion groups moved: the largest angle at whole frames and between them (every eighth frame),
    the mean over whole frames, the worst bones."""
    worst_whole = worst_between = total = 0.0
    count = 0
    per_path = {}
    for path, (whole_before, between_before) in before.items():
        whole_after, between_after = after[path]
        whole = angle_deg(whole_before, whole_after)
        between = angle_deg(between_before, between_after)
        per_path[path] = max(float(whole.max()), float(between.max()))
        worst_whole = max(worst_whole, float(whole.max()))
        worst_between = max(worst_between, float(between.max()))
        total += float(whole.sum())
        count += len(whole)
    keyops = keyops_module()
    ranked = sorted(per_path.items(), key=lambda item: -item[1])[:5]
    return {"max_deg": worst_whole, "max_deg_between": worst_between, "mean_deg": total / max(count, 1),
            "worst_bones": [[keyops.split_bone_path(path)[0], round(angle, 4)] for path, angle in ranked]}


def action_names():
    """Names of every action in the file: a thinner must not leave a scratch action behind."""
    return {action.name for action in bpy.data.actions}


def key_count(groups):
    return sum(len(curve.keyframe_points) for curves in groups.values() for curve in curves)


def key_frames(curve):
    co = np.empty(len(curve.keyframe_points) * 2, dtype=np.float32)
    curve.keyframe_points.foreach_get("co", co)
    return co[0::2]


def frame_facts(groups, start, end):
    """(groups whose channels do not share their key frames inside [start, end], keys there off whole frames)."""
    split = off = 0
    for curves in groups.values():
        rows = []
        for curve in curves:
            frames = key_frames(curve)
            rows.append(frames[(frames >= start - 0.01) & (frames <= end + 0.01)])
        if any(len(row) != len(rows[0]) or not np.array_equal(row, rows[0]) for row in rows[1:]):
            split += 1
        off += sum(int((np.abs(row - np.round(row)) > 1e-4).sum()) for row in rows)
    return split, off


def frames_of(groups):
    """{data_path: [the key frames of each curve]} as they are now (copies)."""
    return {path: [key_frames(curve).copy() for curve in curves] for path, curves in groups.items()}


def keys_on_new_frames(frames_before, groups):
    """Keys that now sit on a frame where their curve had no key before: a thinner only takes keys away."""
    return sum(int((~np.isin(key_frames(curve), old)).sum())
               for path, curves in groups.items() for old, curve in zip(frames_before[path], curves))


STORED = (("co", 2, np.float32), ("handle_left", 2, np.float32), ("handle_right", 2, np.float32),
          ("interpolation", 1, np.intc), ("handle_left_type", 1, np.intc), ("handle_right_type", 1, np.intc),
          ("easing", 1, np.intc))


def key_values(rig):
    """{(data_path, index): the stored keys of that curve} for a comparison by value. keyops.fingerprint compares
    bytes, so there 0.0 and -0.0 are two different values; here they are the same one."""
    out = {}
    for curve in keyops_module().fcurves(rig):
        points = curve.keyframe_points
        columns = []
        for name, width, kind in STORED:
            data = np.empty(len(points) * width, dtype=kind)
            if len(points):
                points.foreach_get(name, data)
            columns.append(data)
        out[(curve.data_path, curve.array_index)] = columns
    return out


def same_values(first, second):
    return first.keys() == second.keys() and all(
        np.array_equal(one, other) for key in first for one, other in zip(first[key], second[key]))


def feature_key_frames(rig, feature):
    """(keys on the curves `feature` owns, how many of them sit off a whole frame, the first such frames)."""
    keyops = keyops_module()
    total, off, examples = 0, 0, []
    for row in keyops.owned(rig, feature):
        curve = keyops.find_fcurve(rig, row.data_path, row.index)
        if curve is None:
            continue
        frames = key_frames(curve)
        frames = frames[(frames >= row.first - 0.01) & (frames <= row.last + 0.01)]
        apart = frames[np.abs(frames - np.round(frames)) > 1e-4]
        total += len(frames)
        off += len(apart)
        examples += [round(float(frame), 3) for frame in apart[:4] if len(examples) < 4]
    return total, off, examples[:4]


def axis_angle_turns(columns):
    """Quaternion columns (4, n) of axis-angle columns (angle, x, y, z): the rotation Blender makes of them."""
    return np.array([tuple(Quaternion(Vector(columns[1:4, number]), float(columns[0, number])))
                     for number in range(columns.shape[1])]).T


def kind_deviation(name, before, after):
    """The largest difference between two samplings (channels, positions) of one kinds group, in its own unit:
    degrees between the two rotations, millimetres between the two places, else the largest change of a value."""
    if name in ("quaternion", "mixed"):
        return float(angle_deg(before, after).max())
    if name == "euler":
        return float(euler_angle_deg(before, after, "XYZ").max())
    if name == "axis_angle":
        return float(angle_deg(axis_angle_turns(before), axis_angle_turns(after)).max())
    if name == "location":
        return float(np.linalg.norm(before - after, axis=0).max()) * 1000.0
    return float(np.abs(before - after).max())


def pose_capture(scene, rig, bones, tips, frames):
    """The evaluated pose on every frame: each bone's own rotation (4, frames) and each tip's place (3, frames)."""
    pose = rig.pose.bones

    def read(_frame):
        turns = [tuple(pose[name].matrix_basis.to_quaternion()) for name in bones]
        places = [tuple(rig.matrix_world @ pose[name].tail) for name in tips]
        return turns, places
    rows = metrics.sample(scene, frames, read)
    turns = {name: np.array([row[0][index] for row in rows]).T for index, name in enumerate(bones)}
    places = {name: np.array([row[1][index] for row in rows]).T for index, name in enumerate(tips)}
    return turns, places


def pose_deviation(before, after):
    turns_before, places_before = before
    turns_after, places_after = after
    degrees = max(float(angle_deg(turns_before[name], turns_after[name]).max()) for name in turns_before)
    moved = max((float(np.linalg.norm(places_before[name] - places_after[name], axis=0).max())
                 for name in places_before), default=0.0)
    return {"pose_max_deg": degrees, "tip_max_mm": moved * 1000.0}


def linear_rule(values, tolerance_deg):
    """Indices the straight-line rule keeps: lipsync._thin's test (the line between two kept keys passes within the
    tolerance of every dropped one), on the four quaternion channels of one bone together, error as an angle."""
    count = values.shape[1]
    keep = np.zeros(count, dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, count - 1)]
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue
        share = (np.arange(first + 1, last) - first) / (last - first)
        line = values[:, first, None] + (values[:, last, None] - values[:, first, None]) * share
        errors = angle_deg(line, values[:, first + 1:last])
        worst = int(errors.argmax())
        if errors[worst] > tolerance_deg:
            middle = first + 1 + worst
            keep[middle] = True
            stack += [(first, middle), (middle, last)]
    return np.flatnonzero(keep)


# ---------------------------------------------------------------- building the scenes
def add_strands(rig, strands=STRANDS):
    """More hair and cloth chains on the Hero. Returns the number of bones added."""
    view_layer = bpy.context.view_layer
    for obj in bpy.context.scene.objects:
        obj.select_set(False)
    view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    made = {}
    for name, collection, parent_name, count, bones, length, around, radius, drop in strands:
        parent = edit[parent_name]
        centre = Vector(parent.tail if collection == "Hair" else parent.head)
        for number in range(count):
            angle = math.radians(around[number])
            out = Vector((math.sin(angle), -math.cos(angle), 0.0))     # -Y is the character's front
            head = centre + out * radius - Vector((0.0, 0.0, drop))
            step = (out * 0.25 + Vector((0.0, 0.0, -1.0))).normalized() * length
            previous = parent
            for index in range(bones):
                bone = edit.new("%s%d.%03d" % (name, number + 1, index + 1))
                bone.head = head if index == 0 else previous.tail
                bone.tail = bone.head + step
                bone.parent = previous
                bone.use_connect = index > 0
                previous = bone
                made.setdefault(collection, []).append(bone.name)
    bpy.ops.object.mode_set(mode="OBJECT")
    for collection_name, names in made.items():
        collection = rig.data.collections_all[collection_name]
        for bone_name in names:
            collection.assign(rig.data.bones[bone_name])
    view_layer.update()
    return sum(len(names) for names in made.values())


def _turn(yaw, pitch, roll):
    """A control's own rotation: yaw about its length (Y), pitch about X, roll about Z."""
    return (Quaternion((0.0, 1.0, 0.0), math.radians(yaw)) @ Quaternion((1.0, 0.0, 0.0), math.radians(pitch))
            @ Quaternion((0.0, 0.0, 1.0), math.radians(roll)))


def _write_turns(rig, bone, keys):
    """The user's own keys (no feature) on one control, in the control's rotation mode. keys: [(frame, Quaternion)]."""
    keyops = keyops_module()
    frames = [frame for frame, _turn_ in keys]
    if bone.rotation_mode == "QUATERNION":
        rows, previous = [], None
        for _frame, turn in keys:
            turn = turn.copy()
            if previous is not None:
                turn.make_compatible(previous)
            previous = turn
            rows.append(tuple(turn))
        path = bone.path_from_id("rotation_quaternion")
    elif bone.rotation_mode == "AXIS_ANGLE":
        raise RuntimeError("%s is in axis-angle mode: this scene keys quaternion and Euler controls" % bone.name)
    else:
        rows, previous = [], None
        for _frame, turn in keys:
            euler = turn.to_euler(bone.rotation_mode, previous) if previous is not None else \
                turn.to_euler(bone.rotation_mode)
            previous = euler
            rows.append(tuple(euler))
        path = bone.path_from_id("rotation_euler")
    for index in range(len(rows[0])):
        keyops.write(rig, None, path, index, frames, [row[index] for row in rows], group=bone.name)
    return len(frames)


def key_turns(rig, bone_name, fps, seconds, seed, yaw, pitch, roll, gap, length):
    """The user's head or body turns: the control goes to a new direction, taking `length` seconds, and holds it
    for `gap` seconds (both drawn from a range with a fixed seed). Two keys per turn. Returns the number of keys."""
    chance = random.Random(seed)
    now, time_now = Quaternion(), 0.0
    keys = [(1, now)]
    while True:
        hold = chance.uniform(*gap)
        took = chance.uniform(*length)
        if time_now + hold + took > seconds - 0.5:
            break
        target = _turn(chance.uniform(-yaw, yaw), chance.uniform(-pitch, pitch), chance.uniform(-roll, roll))
        keys.append((1 + round((time_now + hold) * fps), now))
        keys.append((1 + round((time_now + hold + took) * fps), target))
        now, time_now = target, time_now + hold + took
    if len({frame for frame, _turn_ in keys}) != len(keys):
        raise RuntimeError("two turn keys of %s fall on one frame" % bone_name)
    return _write_turns(rig, rig.pose.bones[bone_name], keys)


def key_gestures(rig, frames, beat, seed):
    """The user's dance keys: a new pose on the beat (about every second beat is held instead) on the arms, hands,
    shoulders, head, chest and fingers. Returns the number of controls keyed."""
    chance = random.Random(seed)
    plan = [(name, angle) for names, angle in GESTURES for name in names]
    plan += [(bone.name, FINGER_ANGLE) for bone in rig.pose.bones
             if bone.name.startswith(FINGERS) and bone.name.endswith(FINGER_JOINTS)]
    keyed = 0
    for name, angle in plan:
        bone = rig.pose.bones.get(name)
        if bone is None or bone.rotation_mode == "AXIS_ANGLE":
            continue
        keys = []
        for index in range(0, int((frames - 1) // beat) + 1):
            if index % 2 == 1 and chance.random() < 0.5:
                continue
            axis = Vector((chance.uniform(-1, 1), chance.uniform(-1, 1), chance.uniform(-1, 1)))
            if axis.length < 1e-3:
                axis = Vector((1.0, 0.0, 0.0))
            keys.append((1 + index * beat, Quaternion(axis.normalized(), math.radians(chance.uniform(0.0, angle)))))
        _write_turns(rig, bone, keys)
        keyed += 1
    return keyed


def use_rate(fps):
    """Build every scene at `fps` frames per second from now on."""
    global FPS
    FPS = fps


def _file(work, stem):
    """<work>/<stem>.blend at 30 fps, <work>/<stem>_<fps>fps.blend at the other rates."""
    return Path(work) / ("%s%s.blend" % (stem, "" if FPS == 30 else "_%dfps" % FPS))


def _open_base(work, seeded):
    ctx = invariants.open_file(invariants.base_file(work, FPS, seeded=seeded))
    ctx.scene.frame_current = 1
    keep_every_frame(ctx.scene)
    return ctx


def keep_every_frame(scene):
    """Since the Q-06 wiring Make Spring, Copy Motion and Make Ragdoll thin their own keys unless the D-5 option
    Every-frame keys is on. The scenarios are built dense (as made) and thinned by the measurement, so it is switched
    on; an add-on without the option (kyoushvi/main before Q-06) makes every-frame keys anyway."""
    if hasattr(scene, EVERY_FRAME):
        setattr(scene, EVERY_FRAME, True)


def _press(idname, **props):
    ok, text = invariants.press(idname, **props)
    if not ok:
        raise RuntimeError(text)
    return text


def _save(path):
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)


def _hide_meshes(scene):
    for obj in scene.objects:
        if obj.type == "MESH":
            obj.hide_viewport = True


def bake_spring_in_action(scene, rig):
    """The rig's hair and clothes baked into its own action with a key on every frame, owned by the key ledger's
    "spring" feature: the panel's Bones, Feels and Collide over sway_spring.bake_range(scene). That is what Magic's
    hair part (sway_spring.bake_spring) and every file baked before Q-12 hold, and the keys keyops.thin_owned works
    on. Since Q-12 the Make Spring button writes the spring layer instead, thinned through write_layer_steps
    (measured in tests/kyoushvi/q_06_wiring_blender.py). Returns the bake's line for the scenario's facts."""
    from setup_wizard.kyoushvi import jobs, physics_bones, sway_spring
    physics_bones.file_unfiled(rig)
    start, end = sway_spring.bake_range(scene)
    parts = [sway_spring.Part(part, sway_spring.PRESETS[sway_spring.preset_for(scene, part)], start, end,
                              scene.ky_spring_collide)
             for part in sway_spring.target_parts(scene.ky_motion_target) if sway_spring.chains(rig, part)]
    sim = jobs.run_sync(sway_spring.spring_steps(scene, rig, parts))
    count = sway_spring.write_spring(rig, sim, thin=False)
    scene.frame_set(scene.frame_current)
    return "Spring baked into the action on %d bones, frames %d-%d" % (count, start, end)


def spring_scene(work, strands="full", frames=900, smoothing="CONT_ACCEL"):
    """Build <work>/q06_spring_<strands>_<frames>[_none].blend: the walking Hero with its hair and clothes baked by
    Make Spring, one key per frame, on curves born with `smoothing`. Returns (path, facts)."""
    work = Path(work)
    path = _file(work, "q06_spring_%s_%d%s" % (strands, frames, "" if smoothing == "CONT_ACCEL" else "_none"))
    edit = bpy.context.preferences.edit
    kept_smoothing, edit.fcurve_new_auto_smoothing = edit.fcurve_new_auto_smoothing, smoothing
    try:
        return _spring_scene(work, path, strands, frames)
    finally:
        edit.fcurve_new_auto_smoothing = kept_smoothing     # in memory only: nothing saves the preferences


def _spring_scene(work, path, strands, frames):
    ctx = _open_base(work, seeded=False)
    scene, hero = ctx.scene, ctx.hero
    added = add_strands(hero) if strands == "full" else 0
    scene.frame_start, scene.frame_end = 1, frames
    scene.ky_walk_cycles = min(64, int(math.ceil(frames / (scene.ky_walk_cycle * FPS))))
    walk = _press("kyoushvi.make_walk_cycle")
    walk_keys, walk_off, walk_examples = feature_key_frames(hero, WALK)
    scene.frame_start, scene.frame_end = 1, frames          # Make Walk moved the end to its last frame
    turn_keys = {name: key_turns(hero, name, FPS, frames / FPS, *rest) for name, *rest in TURNS}
    scene.ky_motion_target = "BOTH"
    scene.frame_current = 1
    started = time.perf_counter()
    spring = bake_spring_in_action(scene, hero)   # Q-12: the button writes the spring layer, not ledger keys
    seconds = time.perf_counter() - started
    _save(path)
    from setup_wizard.kyoushvi import sway_spring
    chains = sway_spring.chains(hero, "BOTH")
    facts = {"file": path.name, "strands_added": added, "chains": len(chains), "bones": sum(len(c) for c in chains),
             "smoothing": sorted({curve.auto_smoothing for curves in owned_groups(hero, SPRING).values()
                                  for curve in curves}),
             "frames": frames, "fps": FPS, "turn_keys": turn_keys, "walk": walk.split(": ", 1)[-1][:90],
             "feel_hair": scene.ky_spring_preset_hair, "feel_clothes": scene.ky_spring_preset,
             "collide": bool(scene.ky_spring_collide), "bake_seconds": round(seconds, 2),
             "bake": spring.split(": ", 1)[-1][:90],
             "walk_keys": walk_keys, "walk_keys_off_whole_frames": walk_off, "walk_frames_like": walk_examples}
    return path, facts


def dance_scene(work, frames=240):
    """Build <work>/q06_dance_<frames>.blend: the Twin dances, Copy Motion has pasted it onto the Hero with one key
    per frame. Returns (path, facts)."""
    from setup_wizard.kyoushvi import character
    work = Path(work)
    path = _file(work, "q06_dance_%d" % frames)
    ctx = _open_base(work, seeded=False)
    scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
    scene.frame_start, scene.frame_end = 1, frames
    reason = character.pick(bpy.context, twin)
    if reason:
        raise RuntimeError("cannot pick the Twin: %s" % reason)
    scene.ky_bounce_follow = False
    scene.ky_bounce_bpm = BPM
    dance = _press("kyoushvi.make_bounce")
    beat = int(round(FPS * 60.0 / BPM))
    keyed = key_gestures(twin, frames, beat, seed=21)
    scene.frame_start, scene.frame_end = 1, frames
    reason = character.pick(bpy.context, hero)
    if reason:
        raise RuntimeError("cannot pick the Hero: %s" % reason)
    scene.ky_copy_source = twin
    started = time.perf_counter()
    copy = _press("kyoushvi.copy_motion")
    seconds = time.perf_counter() - started
    _save(path)
    facts = {"file": path.name, "frames": frames, "fps": FPS, "bpm": BPM, "gesture_controls": keyed,
             "dance": dance.split(": ", 1)[-1][:90], "copy": copy.split(": ", 1)[-1][:90],
             "copy_seconds": round(seconds, 2)}
    return path, facts


# ---------------------------------------------------------------- scenario: the 900-frame spring
def _spring_names(rig):
    from setup_wizard.kyoushvi import sway_spring
    chains = sway_spring.chains(rig, "BOTH")
    return [bone.name for chain in chains for bone in chain], [chain[-1].name for chain in chains]


def _linear_reference(path, before, start, end, tolerance_deg, open_rig=None):
    """Keep only what the straight-line rule keeps (on a fresh copy of the dense file) and measure what Blender
    then evaluates. open_rig(path) -> the rig (default: the Hero of a scenario file)."""
    keyops = keyops_module()
    rig = open_rig(path) if open_rig is not None else invariants.open_file(path).hero
    groups = owned_groups(rig, SPRING)
    whole, _between = positions(start, end)
    kept_total = total = 0
    worst_line = 0.0
    for data_path, curves in groups.items():
        values = before[data_path][0]
        kept = linear_rule(values, tolerance_deg)
        total += values.shape[1] * len(curves)
        kept_total += len(kept) * len(curves)
        dropped = np.ones(values.shape[1], dtype=bool)
        dropped[kept] = False
        frames = [whole[index] for index in np.flatnonzero(dropped)]
        for curve in curves:
            if frames:
                keyops.remove_keys(curve, frames=frames)
        # the rule's own error: the straight lines between the kept keys
        line = np.stack([np.interp(np.arange(values.shape[1]), kept, row[kept]) for row in values])
        worst_line = max(worst_line, float(angle_deg(line, values).max()))
    after = capture(groups, start, end)
    deviation = rotation_deviation(before, after)
    return {"tolerance_deg": tolerance_deg, "keys": kept_total, "ratio": round(total / max(kept_total, 1), 3),
            "max_deg_straight_lines": round(worst_line, 4), "max_deg_blender": round(deviation["max_deg"], 4),
            "max_deg_blender_between": round(deviation["max_deg_between"], 4)}


def measure_spring(work, strands="full", frames=900, tol_deg=0.3, tol_mm=0.5, repeat=3, pose=True,
                   smoothing="CONT_ACCEL", job=True, linear=True):
    """The spring scenario. Returns the numbers (see the module docstring). job / linear: also measure the thinning
    as job steps and the straight-line reference (the test leaves both out at 24 and 60 fps, for time)."""
    keyops = keyops_module()
    work = Path(work)
    path, facts = spring_scene(work, strands, frames, smoothing)
    start, end = 1, frames
    thin = thinner()
    out = {"scene": facts, "tolerance_deg": tol_deg, "thinned": thin is not None,
           "blend_bytes_dense": path.stat().st_size}
    seconds = []
    for run in range(max(1, repeat if thin is not None else 1)):
        ctx = invariants.open_file(path)
        scene, hero = ctx.scene, ctx.hero
        groups = owned_groups(hero, SPRING)
        if run == 0:
            _hide_meshes(scene)
            bones, tips = _spring_names(hero)
            before = capture(groups, start, end)
            frames_before = frames_of(groups)
            whole, _between = positions(start, end)
            pose_before = pose_capture(scene, hero, bones, tips, whole) if pose else None
            keys_before = key_count(groups)
            others = keyops.fingerprint(hero, paths=lambda data_path: data_path not in groups)
            twin = keyops.fingerprint(ctx.twin)
        returned, load = None, _load()
        actions = action_names()
        if thin is not None:
            started = time.perf_counter()
            returned = thin(hero, SPRING, tol_deg=tol_deg, tol_mm=tol_mm)
            seconds.append(time.perf_counter() - started)
        if run == 0:
            out["actions_left_behind"] = sorted(action_names() - actions)
            after = capture(groups, start, end)
            deviation = rotation_deviation(before, after)
            keys_after = key_count(groups)
            split, off = frame_facts(groups, start, end)
            per_curve = sorted(len(curves[0].keyframe_points) for curves in groups.values())
            out.update({
                "curves": sum(len(curves) for curves in groups.values()), "keys_before": keys_before,
                "keys_after": keys_after, "ratio": round(keys_before / max(keys_after, 1), 3),
                "max_deg": round(deviation["max_deg"], 5), "max_deg_between": round(deviation["max_deg_between"], 5),
                "mean_deg": round(deviation["mean_deg"], 5), "worst_bones": deviation["worst_bones"],
                "keys_per_bone": {"min": per_curve[0], "median": per_curve[len(per_curve) // 2],
                                  "max": per_curve[-1]},
                "groups_not_sharing_frames": split, "keys_off_whole_frames": off,
                "keys_on_new_frames": keys_on_new_frames(frames_before, groups),
                "other_curves_identical": keyops.fingerprint(
                    hero, paths=lambda data_path: data_path not in groups) == others,
                "other_character_identical": keyops.fingerprint(ctx.twin) == twin,
                "returned": _plain(returned), "load_average": load})
            if pose:
                out.update({key: round(value, 5) for key, value in pose_deviation(
                    pose_before, pose_capture(scene, hero, bones, tips, whole)).items()})
            saved = path.with_name(path.stem + "_after.blend")
            _save(saved)
            out["blend_bytes_after"] = saved.stat().st_size
            if thin is not None:
                # a second call on keys already thinned: what it takes away, and how far the curve is then from the
                # dense bake (the thinner measures against the curve as it is when called)
                again = thin(hero, SPRING, tol_deg=tol_deg, tol_mm=tol_mm)
                twice = rotation_deviation(before, capture(groups, start, end))
                out["again"] = {"keys_removed": keys_after - key_count(groups),
                                "max_deg": round(twice["max_deg"], 5),
                                "max_deg_between": round(twice["max_deg_between"], 5), "returned": _plain(again)}
            # Clear after thinning against Clear of the dense bake
            _press("kyoushvi.clear_spring")
            cleared = keyops.fingerprint(hero)
    out["seconds"] = round(statistics.median(seconds), 3) if seconds else None
    out["seconds_runs"] = [round(value, 3) for value in seconds]
    ctx = invariants.open_file(path)
    _press("kyoushvi.clear_spring")
    out["clear_equals_dense_clear"] = keyops.fingerprint(ctx.hero) == cleared
    if linear:
        out["linear_rule"] = _linear_reference(path, before, start, end, tol_deg)
    steps = getattr(keyops, "thin_owned_steps", None)
    if steps is not None and job:
        out["job"] = measure_steps(path, steps, tol_deg, tol_mm)
    return out


def measure_steps(path, steps, tol_deg, tol_mm):
    """The thinning as a job's steps (keyops.thin_owned_steps): how long the longest step takes, that stopping
    halfway (what Esc does: the generator is closed at a yield) changes nothing, and that the steps run to the end
    leave the same keys as thin_owned."""
    keyops = keyops_module()
    ctx = invariants.open_file(path)
    hero = ctx.hero
    dense, actions = keyops.fingerprint(hero), action_names()
    count = sum(1 for _step in steps(hero, SPRING, tol_deg=tol_deg, tol_mm=tol_mm))
    thinned = keyops.fingerprint(hero)
    ctx = invariants.open_file(path)
    hero = ctx.hero
    generator = steps(hero, SPRING, tol_deg=tol_deg, tol_mm=tol_mm)
    durations, clock = [], time.perf_counter
    for _number in range(max(1, count // 2)):
        started = clock()
        next(generator)
        durations.append(clock() - started)
    generator.close()
    stopped = {"fingerprint_unchanged": keyops.fingerprint(hero) == dense,
               "actions_left_behind": sorted(action_names() - actions)}
    ctx = invariants.open_file(path)
    hero = ctx.hero
    durations = []
    generator = steps(hero, SPRING, tol_deg=tol_deg, tol_mm=tol_mm)
    while True:
        started = clock()
        try:
            next(generator)
        except StopIteration:
            durations.append(clock() - started)      # the last step: it removes the keys
            break
        durations.append(clock() - started)
    ordered = sorted(durations)
    return {"steps": len(durations), "longest_step_s": round(ordered[-1], 4),
            "longest_planning_step_s": round(max(durations[:-1], default=0.0), 4),
            "write_step_s": round(durations[-1], 4), "median_step_s": round(ordered[len(ordered) // 2], 4),
            "same_keys_as_thin_owned": keyops.fingerprint(hero) == thinned, "stopped_halfway": stopped,
            "load_average": _load()}


# ---------------------------------------------------------------- scenario: Copy Motion of a dance
def _dance_numbers(hero, groups, before, start, end):
    keyops = keyops_module()
    after = capture(groups, start, end)
    frames = end - start + 1
    scale = max(abs(value) for value in hero.matrix_world.to_scale())
    density, moving, worst_quat, worst_euler, worst_mm = [], [], 0.0, 0.0, 0.0
    busiest = ("", 0.0)
    for path, curves in groups.items():
        name = keyops.split_bone_path(path)[0]
        whole_before, between_before = before[path]
        whole_after, between_after = after[path]
        key_frames_now = key_frames(curves[0])
        keys = int(((key_frames_now >= start - 0.01) & (key_frames_now <= end + 0.01)).sum())
        if path.endswith("rotation_quaternion"):
            worst_quat = max(worst_quat, float(angle_deg(whole_before, whole_after).max()),
                             float(angle_deg(between_before, between_after).max()))
            unit = whole_before / np.linalg.norm(whole_before, axis=0)
            turned = math.degrees(2.0 * math.acos(min(1.0, float(np.abs(unit.T @ unit).min()))))
        elif path.endswith("rotation_euler"):
            mode = hero.pose.bones[name].rotation_mode
            worst_euler = max(worst_euler, float(euler_angle_deg(whole_before, whole_after, mode).max()),
                              float(euler_angle_deg(between_before, between_after, mode).max()))
            turned = float(euler_angle_deg(whole_before, np.repeat(whole_before[:, :1], whole_before.shape[1], 1),
                                           mode).max())
        elif path.endswith("location"):
            worst_mm = max(worst_mm, float(np.linalg.norm(whole_before - whole_after, axis=0).max()),
                           float(np.linalg.norm(between_before - between_after, axis=0).max()))
            continue
        else:
            continue
        density.append(keys / frames)
        if turned > MOVING:
            moving.append(keys / frames)
        if keys / frames > busiest[1]:
            busiest = (name, keys / frames)
    rotation = {path: curves for path, curves in groups.items()
                if path.endswith(("rotation_quaternion", "rotation_euler", "location"))}
    split, off = frame_facts(rotation, start, end)
    return {"rotation_controls": len(density), "moving_controls": len(moving),
            "keys_per_frame": round(float(np.mean(density)), 4),
            "keys_per_frame_moving": round(float(np.mean(moving)), 4) if moving else None,
            "busiest_control": [busiest[0], round(busiest[1], 4)],
            "max_deg_quaternion": round(worst_quat, 5), "max_deg_euler": round(worst_euler, 5),
            "max_mm_location": round(worst_mm * scale * 1000.0, 5),
            "groups_not_sharing_frames": split, "keys_off_whole_frames": off}


def measure_dance(work, frames=240, tolerances=(0.5, 0.3), tol_mm=0.5):
    """The Copy Motion scenario, once per tolerance (the first one is MOTION-08's 0.5 degrees)."""
    keyops = keyops_module()
    path, facts = dance_scene(work, frames)
    start, end = 1, frames
    thin = thinner()
    out = {"scene": facts, "thinned": thin is not None, "runs": []}
    for tol_deg in tolerances if thin is not None else tolerances[:1]:
        ctx = invariants.open_file(path)
        hero = ctx.hero
        groups = owned_groups(hero, COPY)
        before = capture(groups, start, end)
        frames_before = frames_of(groups)
        keys_before = key_count(groups)
        others = keyops.fingerprint(hero, paths=lambda data_path: data_path not in groups)
        # custom properties (the IK/FK switches Copy Motion holds with CONSTANT keys, sliders): paths ending in "]
        held = {curve_path: [len(curve.keyframe_points) for curve in curves]
                for curve_path, curves in groups.items() if curve_path.endswith('"]')}
        returned, seconds = None, None
        if thin is not None:
            started = time.perf_counter()
            returned = thin(hero, COPY, tol_deg=tol_deg, tol_mm=tol_mm)
            seconds = round(time.perf_counter() - started, 3)
        numbers = _dance_numbers(hero, groups, before, start, end)
        keys_after = key_count(groups)
        numbers.update({
            "tolerance_deg": tol_deg, "tolerance_mm": tol_mm, "curves": sum(len(c) for c in groups.values()),
            "keys_before": keys_before, "keys_after": keys_after,
            "ratio": round(keys_before / max(keys_after, 1), 3), "seconds": seconds,
            "keys_on_new_frames": keys_on_new_frames(frames_before, groups),
            "switch_keys_kept": held == {curve_path: [len(curve.keyframe_points) for curve in curves]
                                         for curve_path, curves in groups.items() if curve_path in held},
            "other_curves_identical": keyops.fingerprint(
                hero, paths=lambda data_path: data_path not in groups) == others,
            "returned": _plain(returned)})
        keyops.clear_owned(hero, COPY)
        cleared = keyops.fingerprint(hero)
        ctx = invariants.open_file(path)
        keyops.clear_owned(ctx.hero, COPY)
        numbers["clear_equals_dense_clear"] = keyops.fingerprint(ctx.hero) == cleared
        out["runs"].append(numbers)
    return out


# ---------------------------------------------------------------- scenario: ownership stays exact
def _outside_frames(start, end):
    return [start - 20 + index * 0.25 for index in range(81)] + [end + index * 0.25 for index in range(161)]


def measure_ledger(work, tol_deg=0.3, tol_mm=0.5):
    """The ownership scenario on the seeded file. Returns booleans and counts (see the module docstring)."""
    keyops = keyops_module()
    work = Path(work)
    ctx = _open_base(work, seeded=True)
    scene, hero = ctx.scene, ctx.hero
    _press("kyoushvi.make_walk_cycle")
    start, end = 1, int(round(invariants.SECONDS * FPS))
    scene.frame_start, scene.frame_end = start, end
    scene.ky_motion_target = "BOTH"
    scene.frame_current = 1
    before_make = keyops.fingerprint(hero)
    bake_spring_in_action(scene, hero)   # Q-12: ledger keys in the action, as Magic and files before Q-12 have them
    dense_file = _file(work, "q06_ledger_dense")
    _save(dense_file)
    groups = owned_groups(hero, SPRING)
    paths = set(groups)
    displaced = sum(row.displaced for row in keyops.owned(hero, SPRING))
    foreign_keys = sum(int(((key_frames(curve) < start - 0.5) | (key_frames(curve) > end + 0.5)).sum())
                       for curves in groups.values() for curve in curves)
    keys_dense = key_count(groups)

    def outside(rig, chosen, low, high):
        return (keyops.fingerprint(rig, paths=chosen, frame_range=(-1e6, low - 0.5)),
                keyops.fingerprint(rig, paths=chosen, frame_range=(high + 0.5, 1e6)))

    def others(rig, twin, chosen):
        return keyops.fingerprint(rig, paths=lambda data_path: data_path not in chosen), keyops.fingerprint(twin)

    outside_before, others_before = outside(hero, paths, start, end), others(hero, ctx.twin, paths)
    probe_frames = _outside_frames(start, end)
    curve_before = {path: sample(curves, probe_frames) for path, curves in groups.items()}
    inside_before = capture(groups, start, end)
    thin = thinner()
    returned = None
    if thin is not None:
        returned = thin(hero, SPRING, tol_deg=tol_deg, tol_mm=tol_mm)
    deviation = rotation_deviation(inside_before, capture(groups, start, end))
    out = {"thinned": thin is not None, "frames": [start, end], "keys_dense": keys_dense,
           "keys_after": key_count(groups), "user_keys_on_spring_curves_outside_bake": foreign_keys,
           "user_keys_set_aside_by_the_bake": displaced,
           "max_deg": round(deviation["max_deg"], 5), "max_deg_between": round(deviation["max_deg_between"], 5),
           "foreign_keys_identical": outside(hero, paths, start, end) == outside_before,
           "other_curves_identical": others(hero, ctx.twin, paths) == others_before,
           "curve_outside_bake_max_change": max(
               float(np.abs(curve_before[path] - sample(curves, probe_frames)).max())
               for path, curves in groups.items()),
           "returned": _plain(returned)}
    thinned_file = _file(work, "q06_ledger_thinned")
    _save(thinned_file)
    thinned_print, thinned_values = keyops.fingerprint(hero), key_values(hero)

    # another feature writes over frames the thinning emptied, then both are cleared, in both orders
    def probe(rig):
        low, high = start + 59, start + 89
        frames = [float(frame) for frame in range(low, high + 1)]
        with keyops.Writer(rig, PROBE) as writer:
            for path in sorted(paths):
                for index in range(4):
                    writer.keys(path, index, frames, [0.01 * index + 0.001 * (frame - low) for frame in frames],
                                displace=(low, high))

    ctx = invariants.open_file(thinned_file)
    probe(ctx.hero)
    keyops.clear_owned(ctx.hero, PROBE)
    # by value: the same keys with the same numbers; by hash: also every bit (the sign of a zero)
    out["probe_cleared_gives_thinned_back_values"] = same_values(key_values(ctx.hero), thinned_values)
    out["probe_cleared_gives_thinned_back"] = keyops.fingerprint(ctx.hero) == thinned_print
    keyops.clear_owned(ctx.hero, SPRING)
    out["clear_probe_then_spring_exact"] = keyops.fingerprint(ctx.hero) == before_make
    ctx = invariants.open_file(thinned_file)
    probe(ctx.hero)
    keyops.clear_owned(ctx.hero, SPRING)
    keyops.clear_owned(ctx.hero, PROBE)
    out["clear_spring_then_probe_exact"] = keyops.fingerprint(ctx.hero) == before_make
    # Clear straight after thinning
    ctx = invariants.open_file(thinned_file)
    cleared = keyops.clear_owned(ctx.hero, SPRING)
    out["clear_restored_keys"] = cleared.restored
    out["clear_exact"] = keyops.fingerprint(ctx.hero) == before_make
    out["ledger_empty_after_clear"] = SPRING not in keyops.features(ctx.hero)
    # Update (Make Spring again on the thinned file), then the button's Clear
    ctx = invariants.open_file(thinned_file)
    ctx.scene.frame_current = 1
    _press("kyoushvi.bake_spring")
    again = refresh(ctx.hero, groups)
    out["update_keys"] = key_count(again)
    split, _off = frame_facts(again, start, end)
    out["update_groups_not_sharing_frames"] = split
    _press("kyoushvi.clear_spring")
    out["update_then_clear_exact"] = keyops.fingerprint(ctx.hero) == before_make
    # only a part: a frame range of the hair bones (on the dense bake again)
    if thin is not None:
        ctx = invariants.open_file(dense_file)
        hero = ctx.hero
        part = {path: curves for path, curves in owned_groups(hero, SPRING).items() if '"hair' in path}
        chosen, low, high = set(part), start + 60, start + 119
        outside_before, others_before = outside(hero, chosen, low, high), others(hero, ctx.twin, chosen)
        inside_before, keys_before = capture(part, low, high), key_count(part)
        returned = thin(hero, SPRING, tol_deg=tol_deg, tol_mm=tol_mm, frame_range=(low, high), paths=chosen)
        deviation = rotation_deviation(inside_before, capture(part, low, high))
        out["partial"] = {"frames": [low, high], "paths": len(chosen), "keys_before": keys_before,
                          "keys_after": key_count(part), "max_deg": round(deviation["max_deg"], 5),
                          "max_deg_between": round(deviation["max_deg_between"], 5),
                          "keys_outside_range_identical": outside(hero, chosen, low, high) == outside_before,
                          "other_paths_identical": others(hero, ctx.twin, chosen) == others_before,
                          "returned": _plain(returned)}
        keyops.clear_owned(hero, SPRING)
        out["partial"]["clear_exact"] = keyops.fingerprint(hero) == before_make
    return out


# ---------------------------------------------------------------- scenario: plain curves of every kind
def _motion(count, seed, size):
    """A smooth value per frame that is neither one sine nor noise: eased moves from pose to pose with holds in
    between, on a slow sway. Values stay within about +-1.2 * size."""
    chance = random.Random(seed)
    frames = np.arange(count, dtype=np.float64)
    values = 0.15 * size * np.sin(frames * 2.0 * math.pi / chance.uniform(70.0, 130.0) + chance.uniform(0.0, 6.0))
    now, frame = chance.uniform(-size, size), 0
    while frame < count:
        hold, move = chance.randint(3, 24), chance.randint(8, 27)
        target = chance.uniform(-size, size)
        share = np.clip((frames - frame - hold) / move, 0.0, 1.0)
        here = (frames >= frame) & (frames < frame + hold + move)
        values[here] += (now + (target - now) * share * share * (3.0 - 2.0 * share))[here]
        now, frame = target, frame + hold + move
    return values


def _turn_rows(count, seed, size=0.6):
    """Quaternion rows (4, count) of a smooth turning motion, without sign flips from one frame to the next."""
    angles = [_motion(count, seed + index, size) for index in range(3)]
    rows, previous = [], None
    for frame in range(count):
        turn = Euler((angles[0][frame], angles[1][frame], angles[2][frame]), "XYZ").to_quaternion()
        if previous is not None:
            turn.make_compatible(previous)
        previous = turn
        rows.append(tuple(turn))
    return np.array(rows).T


def _plain_curve(datablock, data_path, index, frames, values, smoothing):
    """One key per frame the way Blender's own tools leave them (automatic Bezier keys), without any ledger."""
    animation = datablock.animation_data or datablock.animation_data_create()
    if animation.action is None:
        animation.action = bpy.data.actions.new(datablock.name + " Action")
    curve = animation.action.fcurve_ensure_for_datablock(datablock, data_path, index=index)
    co = np.empty(len(frames) * 2, dtype=np.float32)
    co[0::2], co[1::2] = frames, values
    curve.keyframe_points.add(len(frames))
    curve.keyframe_points.foreach_set("co", co)
    curve.auto_smoothing = smoothing
    curve.update()
    return curve


def _kind_owner(name):
    """The data-block that carries the curves of the object `name` (the shape keys of the mesh for FACE)."""
    obj = bpy.data.objects[name]
    return obj.data.shape_keys if name == FACE else obj


def kinds_scene(work):
    """Build <work>/q06_kinds.blend: KINDS, MIXED and FACE with plain keys on every frame of 1..KIND_FRAMES.
    Returns (path, facts)."""
    work = Path(work)
    path = _file(work, "q06_kinds")
    ctx = _open_base(work, seeded=False)
    scene = ctx.scene
    frames = np.arange(1, KIND_FRAMES + 1, dtype=np.float64)
    count = len(frames)
    mesh = bpy.data.meshes.new(FACE)
    mesh.from_pydata([(0.0, 0.0, 0.0), (0.1, 0.0, 0.0), (0.0, 0.0, 0.1)], [], [(0, 1, 2)])
    for obj in (bpy.data.objects.new(KINDS, None), bpy.data.objects.new(MIXED, None),
                bpy.data.objects.new(FACE, mesh)):
        scene.collection.objects.link(obj)
    kinds = bpy.data.objects[KINDS]
    kinds.rotation_mode = "XYZ"
    kinds[SLIDER[2:-2]] = 0.5
    face = bpy.data.objects[FACE]
    face.shape_key_add(name="Basis")
    face.shape_key_add(name="Smile").value = 0.0
    axis = np.stack([0.3 + _motion(count, 41, 0.4), 1.0 + _motion(count, 42, 0.3), 0.2 + _motion(count, 43, 0.4)])
    rows = {
        "quaternion": _turn_rows(count, 31),
        "euler": np.stack([_motion(count, 34 + index, 0.6) for index in range(3)]),
        # the axis is not kept at length 1 (Blender normalizes it when it builds the rotation)
        "axis_angle": np.concatenate([[1.2 + _motion(count, 40, 0.8)], axis]),
        "location": np.stack([_motion(count, 44 + index, 0.25) for index in range(3)]),
        "scale": np.stack([1.0 + _motion(count, 47 + index, 0.12) for index in range(3)]),
        "custom": np.stack([0.5 + _motion(count, 50, 0.4)]),
        "shape_key": np.stack([np.clip(0.5 + _motion(count, 51, 0.4), 0.0, 1.0)]),
        "mixed": _turn_rows(count, 52),
    }
    for name, owner, data_path, channels, _unit, smoothing in KIND_GROUPS:
        for index in range(channels):
            _plain_curve(_kind_owner(owner), data_path, index, frames, rows[name][index], smoothing)
    # MIXED: stretches of keys that are not automatic Bezier keys
    mixed = bpy.data.objects[MIXED]
    curves = [mixed.animation_data.action.fcurve_ensure_for_datablock(mixed, "rotation_quaternion", index=index)
              for index in range(4)]
    special = 0
    for index, curve in enumerate(curves):
        points = curve.keyframe_points
        for first, last, what in BLOCKS:
            for frame in range(first, last + 1):
                point = points[frame - 1]                       # keys sit on frames 1.., in order
                if what in ("CONSTANT", "LINEAR"):
                    point.interpolation = what
                else:
                    point.handle_left_type = point.handle_right_type = what
                if what == "FREE":                              # hand-made handles, not where "auto" puts them
                    point.handle_left = (frame - 0.5, point.co[1] + 0.02 * (index + 1))
                    point.handle_right = (frame + 0.25, point.co[1] - 0.015 * (index + 1))
                elif what == "ALIGNED":
                    point.handle_left = (frame - 0.4, point.co[1] - 0.01 * (index + 1))
                    point.handle_right = (frame + 0.4, point.co[1] + 0.01 * (index + 1))
                special += 1
        if index == LONE[1]:
            point = points[LONE[0] - 1]
            point.handle_left_type = point.handle_right_type = "FREE"
            point.handle_left = (LONE[0] - 0.45, point.co[1] + 0.03)
            point.handle_right = (LONE[0] + 0.3, point.co[1] - 0.02)
            special += 1
        curve.update()
    _save(path)
    facts = {"file": path.name, "frames": KIND_FRAMES, "groups": len(KIND_GROUPS),
             "curves": sum(group[3] for group in KIND_GROUPS), "special_keys_on_mixed": special}
    return path, facts


def _kind_curves():
    """{name: [FCurve by array index]} of the kinds file that is open now."""
    keyops = keyops_module()
    return {name: [keyops.find_fcurve(_kind_owner(owner), data_path, index) for index in range(channels)]
            for name, owner, data_path, channels, _unit, _smoothing in KIND_GROUPS}


def _protected(curves):
    """What must come back bit for bit on MIXED: the keys of the special stretches and the lone hand-made key."""
    keyops = keyops_module()
    prints = [keyops.curve_fingerprint(curve, frame_range=(first, last))
              for curve in curves for first, last, _what in BLOCKS]
    return prints + [keyops.curve_fingerprint(curves[LONE[1]], frame_range=(LONE[0], LONE[0]))]


def _protected_spans():
    """Positions around the special stretches of MIXED (one frame before to one frame after, every eighth)."""
    spans = [metrics.subframes(first - 1, last + 1, 0.125) for first, last, _what in BLOCKS]
    return [frame for span in spans for frame in span] + metrics.subframes(LONE[0] - 1, LONE[0] + 1, 0.125)


def measure_kinds(work, tol_deg=0.3, tol_mm=0.5, tol_scale=0.001, tol_value=0.01):
    """The plain-curves scenario: keyops.thin_fcurves with its defaults, then with tolerances for scale and for
    other values. Returns the numbers per kind of channel (see the module docstring)."""
    keyops = keyops_module()
    path, facts = kinds_scene(work)
    thin = getattr(keyops, "thin_fcurves", None)
    grid = metrics.subframes(1, KIND_FRAMES, 0.125)
    out = {"scene": facts, "thinned": thin is not None, "runs": []}
    calls = (("defaults", {}), ("tol_scale and tol_value", {"tol_scale": tol_scale, "tol_value": tol_value}))
    for label, extra in calls if thin is not None else calls[:1]:
        invariants.open_file(path)
        groups = _kind_curves()
        before = {name: sample(curves, grid) for name, curves in groups.items()}
        frames_before = frames_of(groups)
        prints = {name: [keyops.curve_fingerprint(curve) for curve in curves] for name, curves in groups.items()}
        protected, spans = _protected(groups["mixed"]), _protected_spans()
        span_before = sample(groups["mixed"], spans)
        returned, seconds = None, None
        if thin is not None:
            started = time.perf_counter()
            returned = thin([curve for curves in groups.values() for curve in curves],
                            tol_deg=tol_deg, tol_mm=tol_mm, **extra)
            seconds = round(time.perf_counter() - started, 3)
        numbers = {"call": label, "tolerance_deg": tol_deg, "tolerance_mm": tol_mm, "seconds": seconds,
                   "tolerance_scale": extra.get("tol_scale"), "tolerance_value": extra.get("tol_value"),
                   "kinds": {}, "returned": _plain(returned)}
        for name, _owner, _data_path, _channels, unit, smoothing in KIND_GROUPS:
            curves = groups[name]
            split, off = frame_facts({name: curves}, 1, KIND_FRAMES)
            numbers["kinds"][name] = {
                "unit": unit, "smoothing": smoothing, "keys_before": sum(len(row) for row in frames_before[name]),
                "keys_after": key_count({name: curves}),
                "max": round(kind_deviation(name, before[name], sample(curves, grid)), 6),
                "untouched": [keyops.curve_fingerprint(curve) for curve in curves] == prints[name],
                "channels_not_sharing_frames": split, "keys_off_whole_frames": off,
                "keys_on_new_frames": keys_on_new_frames(frames_before, {name: curves})}
        numbers["mixed_special_keys_identical"] = _protected(groups["mixed"]) == protected
        numbers["mixed_curve_around_special_keys_max_change"] = float(
            np.abs(span_before - sample(groups["mixed"], spans)).max())
        out["runs"].append(numbers)
    return out


# ---------------------------------------------------------------- a file of Kyoushvi's (--baked)
def open_baked(path, rig_name=None):
    """Open `path` and return the rig with Make Spring keys (the one named `rig_name`, or the only one)."""
    keyops = keyops_module()
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    rigs = [obj for obj in bpy.data.objects if obj.type == "ARMATURE" and keyops.owned(obj, SPRING)
            and (rig_name is None or obj.name == rig_name)]
    if len(rigs) != 1:
        raise RuntimeError("%s: %d rigs with Make Spring keys%s; name one with --rig"
                           % (path, len(rigs), "" if rig_name is None else " named %r" % rig_name))
    return rigs[0]


def _other_prints(rig, paths):
    """keyops.fingerprint of the rig's other curves and of every other animated data-block (objects, shape keys)."""
    keyops = keyops_module()
    owners = [obj for obj in bpy.data.objects if obj is not rig] + [key for key in bpy.data.shape_keys]
    prints = sorted((owner.name, keyops.fingerprint(owner)) for owner in owners
                    if getattr(owner, "animation_data", None) is not None and owner.animation_data.action)
    return keyops.fingerprint(rig, paths=lambda data_path: data_path not in paths), prints


def measure_baked(path, work, rig_name=None, tol_deg=0.3, tol_mm=0.5, repeat=3, pose=True):
    """The spring numbers on a file of Kyoushvi's (read only; copies are saved in `work`)."""
    keyops = keyops_module()
    path, work = Path(path), Path(work)
    dense = work / ("q06_baked_%s.blend" % path.stem)
    open_baked(path, rig_name)
    _save(dense)
    thin = thinner()
    out = {"file": path.name, "thinned": thin is not None, "tolerance_deg": tol_deg,
           "blend_bytes_dense": dense.stat().st_size}
    seconds = []
    for run in range(max(1, repeat if thin is not None else 1)):
        rig = open_baked(dense, rig_name)
        scene = bpy.context.scene
        groups = owned_groups(rig, SPRING)
        if run == 0:
            rows = keyops.owned(rig, SPRING)
            start = int(math.floor(min(row.first for row in rows)))
            end = int(math.ceil(max(row.last for row in rows)))
            _hide_meshes(scene)
            bones, tips = _spring_names(rig)
            before = capture(groups, start, end)
            frames_before = frames_of(groups)
            whole, _between = positions(start, end)
            pose_before = pose_capture(scene, rig, bones, tips, whole) if pose else None
            keys_before = key_count(groups)
            others = _other_prints(rig, groups)
            out.update({"rig": rig.name, "fps": scene.render.fps, "frames": [start, end], "bones": len(bones),
                        "smoothing": sorted({curve.auto_smoothing for curves in groups.values() for curve in curves})})
        returned, load = None, _load()
        actions = action_names()
        if thin is not None:
            started = time.perf_counter()
            returned = thin(rig, SPRING, tol_deg=tol_deg, tol_mm=tol_mm)
            seconds.append(time.perf_counter() - started)
        if run == 0:
            out["actions_left_behind"] = sorted(action_names() - actions)
            deviation = rotation_deviation(before, capture(groups, start, end))
            keys_after = key_count(groups)
            split, off = frame_facts(groups, start, end)
            out.update({
                "curves": sum(len(curves) for curves in groups.values()), "keys_before": keys_before,
                "keys_after": keys_after, "ratio": round(keys_before / max(keys_after, 1), 3),
                "max_deg": round(deviation["max_deg"], 5), "max_deg_between": round(deviation["max_deg_between"], 5),
                "mean_deg": round(deviation["mean_deg"], 5), "worst_bones": deviation["worst_bones"],
                "groups_not_sharing_frames": split, "keys_off_whole_frames": off,
                "keys_on_new_frames": keys_on_new_frames(frames_before, groups),
                "others_identical": _other_prints(rig, groups) == others,
                "returned": _plain(returned), "load_average": load})
            if pose:
                out.update({key: round(value, 5) for key, value in pose_deviation(
                    pose_before, pose_capture(scene, rig, bones, tips, whole)).items()})
            saved = work / ("q06_baked_%s_after.blend" % path.stem)
            _save(saved)
            out["blend_bytes_after"] = saved.stat().st_size
            keyops.clear_owned(rig, SPRING)
            cleared = keyops.fingerprint(rig)
    out["seconds"] = round(statistics.median(seconds), 3) if seconds else None
    out["seconds_runs"] = [round(value, 3) for value in seconds]
    rig = open_baked(dense, rig_name)
    keyops.clear_owned(rig, SPRING)
    out["clear_equals_dense_clear"] = keyops.fingerprint(rig) == cleared
    out["linear_rule"] = _linear_reference(dense, before, start, end, tol_deg,
                                           open_rig=lambda opened: open_baked(opened, rig_name))
    return out


# ---------------------------------------------------------------- command line
def run(only=("spring", "dance", "ledger", "kinds"), work=None, strands="full", frames=900, repeat=3,
        smoothing="CONT_ACCEL", baked=None, rig=None):
    """Run the scenarios and return everything as one dict (the METRICS line)."""
    made = None
    if work is None:
        made = tempfile.TemporaryDirectory(prefix="q06_")
        work = made.name
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))   # never the user's own log files
    try:
        invariants.enable_addon()
        out = {"row": "Q-06", "fps": FPS, "addon": addon_folder(), "has_thin_owned": thinner() is not None,
               "has_thin_fcurves": hasattr(keyops_module(), "thin_fcurves"),
               "blender": bpy.app.version_string, "load_average_start": _load()}
        if baked is not None:
            out["baked"] = measure_baked(baked, work, rig, repeat=repeat)
            out["load_average_end"] = _load()
            return out
        if "spring" in only:
            out["spring"] = measure_spring(work, strands, frames, repeat=repeat, smoothing=smoothing)
        if "dance" in only:
            out["dance"] = measure_dance(work)
        if "ledger" in only:
            out["ledger"] = measure_ledger(work)
        if "kinds" in only:
            out["kinds"] = measure_kinds(work)
        out["load_average_end"] = _load()
        return out
    finally:
        if made is not None:
            bpy.ops.wm.read_factory_settings(use_empty=True)     # let go of the files before the folder goes
            made.cleanup()


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="q_06_thin.py")
    parser.add_argument("--root", default=os.environ.get("Q_06_ROOT") or str(HERE.parents[1]))
    parser.add_argument("--only", default="spring,dance,ledger,kinds")
    parser.add_argument("--strands", default="full", choices=("full", "hero"))
    parser.add_argument("--smoothing", default="CONT_ACCEL", choices=("CONT_ACCEL", "NONE"))
    parser.add_argument("--frames", type=int, default=900)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--fps", type=int, default=30, choices=(24, 30, 60))
    parser.add_argument("--baked", default=None)
    parser.add_argument("--rig", default=None)
    parser.add_argument("--work", default=None)
    args = parser.parse_args(argv)
    use_checkout(args.root)
    use_rate(args.fps)
    only = tuple(part.strip() for part in args.only.split(",") if part.strip())
    unknown = sorted(set(only) - {"spring", "dance", "ledger", "kinds"})
    if unknown:
        parser.error("unknown scenario %s" % ", ".join(unknown))
    numbers = run(only, args.work, args.strands, args.frames, args.repeat, args.smoothing, args.baked, args.rig)
    print("METRICS " + json.dumps(numbers, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
