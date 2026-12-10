# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Walk Generator: one click writes an editable walk cycle onto a Rigify rig.

Every character set up by Animate has the same Rigify controls, so one generator serves
every game. Sizes scale with the character. In Forward mode the planted foot moves back
relative to the body at exactly the speed the root moves forward, so it does not slide.

Besides legs, hips and arm swing it moves the parts that make a walk look alive (revision
R1.4): the foot rolls heel-to-toe, the hips and chest turn against each other, the head keeps
steady, the shoulders follow the arms, the elbows stay bent and bend more in front, and the
wrists trail behind. These secondary motions lag their driver a little (overlap).

Body (Kyoushvi, 16 Nov 2026): a Female and a Male version on top of every style. Female: the pelvis
leads (it tilts and turns about the waist, which swings the hips out over the standing leg) while the
upper body stays calm: shoulders almost level, head level, little side-to-side of the whole body; the
feet land a little toward one line, the arms stay close. (A first version moved the whole upper body
from side to side, which Kyoushvi found comical.) Male: a wider stance, little hip tilt, more chest and
shoulder turn, longer steps, arms a little out, a heavier bob. Without a body the walk is as before.

What the walk owns (S1-30, audit MOTION-01, -03, -07, -V1, -V3, RELIABILITY-02, -04, -08, -V3):
- Every key goes through keyops as the feature "walk". Keys already in the walk's frames on the channels it
  moves are put aside while the walk is there and come back on Clear; slider, lipsync, finger and other
  controls' keys are never touched, and Clear takes out exactly what the walk wrote.
- Time is in seconds: Cycle Length is the time for two steps, the same at 24, 30 or 60 fps.
- Rotation modes stay as they are: each control is keyed in its own mode (Euler shoulders, chest and heels).
- IK/FK: the arms swing in FK only inside the walk (switch holds keep the frames before and after as they
  were); legs that are FK somewhere in the walk are held in IK there, because the walk moves the foot IK controls.
- The root: In Place leaves it alone; Forward travels the way the posed root faces, from where it stands; Clear
  puts back what was there (keys, or the unkeyed value).

The gait (Q-01, audit MOTION-04, -08, -09): the walk is a function of time in seconds (_Gait), built from the key
poses of a walk animator: contact (heel strike), down (0.1 cycle later, the foot flat, the body lowest), passing and
up. Each foot is down 0.6 of the cycle, so both feet are down for two stretches of about 0.1 cycle (double support).
The swinging foot speeds up and brakes smoothly, so its speed in world space has no jump at toe-off or heel strike;
the foot rolls about its heel after contact and peels about its toe tip before toe-off, so the sole never slides.
A step is 0.7 hip heights (Casual) and the body bobs 0.04 hip heights; the hips sink so the knees stay soft at the
longest reach (a step too long for the legs is shortened, and the report says so). The pelvis turns with the step
length, whatever the arms do. A Forward walk starts from rest on both feet, ends on a shorter step in a contact pose
and comes to rest. Style = posture (lean, head pitch, shoulder droop, knee bend, toe-in) plus timing (heel-off,
push, heel drag, spring) plus a small seeded variation that differs from cycle to cycle (the same settings make the
same keys). The motion is sampled every quarter frame and keyed sparsely on whole frames: the pose frames first,
then a whole frame wherever the keys would miss the motion; every key's handles take the motion's slope there
(FREE handles on one line: the ledger puts them back bit for bit). A frame where the user has a key of their own on
that channel gets no walk key (the next free frame does), so the user's key is set aside, never buried under one.
The walk stays ledger keys in the character's own action (no NLA layer in this phase).

Spec: docs/kyoushvi/specs/F2.4.md, docs/kyoushvi/specs/S1-30.md, docs/kyoushvi/specs/Q-01.md.
"""
import functools
import json
import math
import random
import zlib

import bpy
import numpy as np
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Euler, Quaternion, Vector

from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import arm_clearance, character, keyops, registry, rig_settings, timebase

FEATURE = "walk"                 # the walk's name in the key ledger (keyops)
FORWARD = Vector((0.0, -1.0, 0.0))  # set-up characters face -Y
_SIDE_AXIS = Vector((1.0, 0.0, 0.0))
_FRONT_AXIS = Vector((0.0, 1.0, 0.0))
_ARM_DROP = math.radians(32.0)  # set-up characters rest in an A-pose; a walk needs the arms lower
_REQUIRED = ("root", "torso", "foot_ik.L", "foot_ik.R")
_UP_AXIS = Vector((0.0, 0.0, 1.0))
# Secondary motion at Looseness 1, in degrees, and how late each part follows (share of a cycle).
_ARM_LAG = 0.04
_ELBOW_BASE, _ELBOW_SWING, _ELBOW_LAG = 14.0, 0.75, 0.10
_WRIST_DRAG, _WRIST_LAG = 0.8, 0.17
_SHOULDER_TURN, _SHOULDER_LIFT = 0.18, 0.08
_HIP_TURN, _CHEST_TURN, _HEAD_KEEP = 0.22, 0.30, 0.65
_TAG_START, _TAG_END, _TAG_SWITCH = "ky_walk_start", "ky_walk_end", "ky_walk_ik_fk"
_LEGACY_TAG = "ky_walk"          # on the bones a walk made before S1-30 moved
_RECORD = "ky_walk_record"       # on the rig (JSON): what the walk wrote over, for Update and Clear
_SCHEMA = 3                      # 3: the key-pose gait (Q-01); 2: the S1-30 walk; both clear the same way
SWITCH_PROP = "IK_FK"            # Rigify's limb switch: 0 = IK, 1 = FK
IK, FK = 0.0, 1.0
ARM_SWITCHES = ("upper_arm_parent.L", "upper_arm_parent.R")
LEG_SWITCHES = ("thigh_parent.L", "thigh_parent.R")
CYCLE_SECONDS = (0.25, 4.0)      # Cycle Length range, seconds for two steps
_FK_EPS = 1e-3

# Body: multipliers (x) on the style, or additions in degrees / shares (see make_walk).
NEUTRAL_BODY = {"stride": 1.0, "cycle": 1.0, "step_height": 1.0, "bounce": 1.0, "hip_sway": 1.0, "hip_turn": 1.0,
                "chest_turn": 1.0, "shoulder": 1.0, "elbow": 1.0, "hip_drop": 0.0, "chest_counter": 0.0,
                "foot_line": 0.0, "clearance": 0.0, "arm_out": None, "arm_in": 0.0, "wrist_flick": 0.0}
BODIES = {
    # chest_counter: the swing-side shoulder rises a little as that hip drops (the chest is not a child of the hips)
    "FEMALE": dict(NEUTRAL_BODY, stride=0.97, step_height=0.85, bounce=0.7, hip_sway=0.75, hip_turn=1.35,
                   chest_turn=0.75, shoulder=0.6, elbow=1.2, hip_drop=6.0, chest_counter=0.2, foot_line=0.45,
                   clearance=0.25, arm_out=8.0, arm_in=4.0, wrist_flick=4.0),
    "MALE": dict(NEUTRAL_BODY, stride=1.06, cycle=1.04, bounce=1.15, hip_sway=0.7, hip_turn=0.7, chest_turn=1.35,
                 shoulder=1.4, elbow=0.85, hip_drop=1.5, chest_counter=0.3, foot_line=-0.12, arm_out=13.0),
}
_DROP_LAG = 0.04          # the hip drops a little after the foot lands

# Sizes are shares of the character's hip height; angles are degrees; cycle is seconds for two steps.
# The cycles are the frame counts these styles always had, read at 24 fps, Blender's default (MOTION-03): Casual is
# 111 steps a minute, Happy 144, Tired 80, Cute 160, at any frame rate.
# Q-01 (ROADMAP-10): a Casual step is 0.7 hip heights and the body bobs 0.04 hip heights; the other styles keep their
# size relative to Casual. Foot Roll is the toes-up angle at the heel strike.
STYLES = {
    "CASUAL": {"stride": 0.70, "step_height": 0.10, "bounce": 0.040, "hip_sway": 0.020, "arm_swing": 22.0,
               "cycle": 26 / 24.0, "looseness": 0.6, "foot_roll": 12.0},
    "HAPPY": {"stride": 0.62, "step_height": 0.14, "bounce": 0.050, "hip_sway": 0.030, "arm_swing": 38.0,
              "cycle": 20 / 24.0, "looseness": 0.8, "foot_roll": 14.0},
    "TIRED": {"stride": 0.50, "step_height": 0.06, "bounce": 0.020, "hip_sway": 0.035, "arm_swing": 10.0,
              "cycle": 36 / 24.0, "looseness": 0.9, "foot_roll": 8.0},
    "CUTE": {"stride": 0.47, "step_height": 0.12, "bounce": 0.050, "hip_sway": 0.045, "arm_swing": 28.0,
             "cycle": 18 / 24.0, "looseness": 0.7, "foot_roll": 10.0},
}
# The Casual values of Animate 0.9.0 and before: a file that never moved a slider read these, and its walk was made
# with them (migrate step "walk sliders kept": the walk made then lights no false Update).
OLD_DEFAULTS = {"ky_walk_stride": 0.42, "ky_walk_bounce": 0.025, "ky_walk_foot_roll": 20.0}
# Cycle Length of each style before S1-30, in frames: an older file still holding one of these gets the style's
# time in seconds; any other old value is read as frames at 30 fps (timebase.legacy_seconds).
LEGACY_STYLE_FRAMES = {"CASUAL": 26, "HAPPY": 20, "TIRED": 36, "CUTE": 18}


def find_rig(context):
    return pm.current_rig(context)  # one resolver for every feature (spec R2)


def missing_controls(rig):
    return [name for name in _REQUIRED if name not in rig.pose.bones]


# ---------------------------------------------------------------- rotations in the bone's own mode
def rotation_prop(bone):
    """The rotation property a pose bone uses in its rotation mode."""
    return {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(
        bone.rotation_mode, "rotation_euler")


def rotation_values(bone, quaternion, previous=None):
    """`quaternion` as the values of the bone's own rotation property. An Euler follows `previous` (the key
    before it), so a curve never jumps by a full turn between keys."""
    return _mode_values(bone.rotation_mode, quaternion, previous)


def _mode_values(mode, quaternion, previous=None):
    """rotation_values for a rotation mode read beforehand."""
    if mode == "QUATERNION":
        return tuple(quaternion)
    if mode == "AXIS_ANGLE":
        axis, angle = quaternion.to_axis_angle()
        return (angle, axis.x, axis.y, axis.z)
    euler = quaternion.to_euler(mode, Euler(previous, mode)) if previous is not None else quaternion.to_euler(mode)
    return tuple(euler)


def set_rotation(bone, quaternion):
    """Pose the bone's rotation in its own mode (the mode itself never changes)."""
    setattr(bone, rotation_prop(bone), rotation_values(bone, quaternion))


def _roll_signs(rig, heels):
    """{side: +1 if turning the heel control about its own X raises the toes (heel strike), -1 if it raises the heel,
    0 when the rig cannot tell}. `heels` = {side: heel control or None}.

    Measured on the rig itself, both feet in one evaluation: the direction differs between rigs.
    """
    bones = rig.pose.bones
    probes = {}
    for side, heel in heels.items():
        toe = next((bones[name + side] for name in ("ORG-toe.", "DEF-toe.", "ORG-toe_ik.", "DEF-toe_ik.")  # WuWa
                    if name + side in bones), None)
        ankle = bones.get("ORG-foot." + side) or bones.get("DEF-foot." + side)
        if heel is not None and toe is not None and ankle is not None:
            probes[side] = (heel, toe, ankle, rotation_prop(heel))
    out = {side: 0 for side in heels}
    if not probes:
        return out
    bpy.context.view_layer.update()
    before = {}
    for side, (heel, toe, ankle, prop) in probes.items():
        before[side] = (tuple(getattr(heel, prop)), (rig.matrix_world @ toe.tail).z, (rig.matrix_world @ ankle.head).z)
        set_rotation(heel, Quaternion((1.0, 0.0, 0.0), 0.3))
    bpy.context.view_layer.update()
    for side, (heel, toe, ankle, prop) in probes.items():
        values, toe_z, ankle_z = before[side]
        toe_up = (rig.matrix_world @ toe.tail).z - toe_z
        ankle_up = (rig.matrix_world @ ankle.head).z - ankle_z
        if abs(toe_up - ankle_up) >= 1e-5:
            out[side] = 1 if toe_up > ankle_up else -1
    for side, (heel, _toe, _ankle, prop) in probes.items():
        setattr(heel, prop, before[side][0])
    bpy.context.view_layer.update()
    return out


class _Rest:
    """Rig-space offsets and turns as the bones' own local values (independent of bone roll), with each bone's rest
    matrix and rotation mode read from Blender once per Make Walk instead of at every sample (each read goes through
    Blender's RNA). Neither changes while a walk is made."""

    def __init__(self):
        self._bones = {}

    def _of(self, bone):
        entry = self._bones.get(bone.name)
        if entry is None:
            data = bone.bone
            rest = data.matrix_local.to_quaternion()
            entry = (rest, rest.inverted(), data.matrix_local.to_3x3().inverted(),
                     (data.tail_local - data.head_local).normalized(), bone.rotation_mode)
            self._bones[bone.name] = entry
        return entry

    def mode(self, bone):
        """The bone's rotation mode."""
        return self._of(bone)[4]

    def local(self, bone, rig_vector):
        """A rig-space offset in the bone's own rest axes (what PoseBone.location uses)."""
        return self._of(bone)[2] @ rig_vector

    def in_bone(self, bone, rig_rotation):
        """A rig-space rotation as the bone's local quaternion."""
        rest, inverse = self._of(bone)[:2]
        return inverse @ rig_rotation @ rest

    def turn(self, bone, axis, angle):
        """A rotation about a rig-space axis, as the bone's local quaternion."""
        return self.in_bone(bone, Quaternion(axis, angle))

    def bend(self, bone, direction, angle):
        """The local rotation turning the bone's rest direction toward a rig-space direction by `angle`."""
        axis = self._of(bone)[3].cross(direction)
        if axis.length < 1e-6:
            return Quaternion()
        return self.turn(bone, axis.normalized(), angle)


# ---------------------------------------------------------------- channel values (shared with Idle and Dance)
def _scene_of(rate):
    return rate if hasattr(rate, "render") else bpy.context.scene


def whole(frames):
    """A frame count, as an int when it is a whole number (26 at 24 fps), else the exact float."""
    rounded = round(frames)
    return int(rounded) if abs(frames - rounded) < 1e-4 else frames


def last_frame(end):
    """The whole frame a motion ending at `end` reaches (a slider's 32-bit seconds put it a hair past a frame)."""
    return int(math.ceil(end - 1e-4))


def value_of(owner, data_path, index=0):
    """The current value of one channel (an array item or a single number)."""
    current = owner.path_resolve(data_path)
    return float(current[index]) if hasattr(current, "__len__") else float(current)


def value_at(owner, data_path, index, frame):
    """The value the owner's own action gives a channel at `frame`, or its current value when nothing keys it."""
    curve = keyops.find_fcurve(owner, data_path, index)
    if curve is not None and len(curve.keyframe_points):
        return float(curve.evaluate(frame))
    return value_of(owner, data_path, index)


def keyed(owner, data_path, index=0):
    curve = keyops.find_fcurve(owner, data_path, index)
    return curve is not None and len(curve.keyframe_points) > 0


def unkeyed_values(owner, channels):
    """{data path: [value or None per index]}: the current value of every channel in `channels` ((path, index))
    that no key animates. A Clear gives these back once its keys are gone (the value would stay where the
    feature's last frame left it)."""
    out = {}
    for path, index in channels:
        if keyed(owner, path, index):
            continue
        values = out.setdefault(path, [])
        values.extend([None] * (index + 1 - len(values)))
        values[index] = value_of(owner, path, index)
    return out


def _path_ok(rig, data_path):
    """Whether `data_path` still resolves on the rig (a bone can be renamed or removed since)."""
    name, rest = keyops.split_bone_path(data_path)
    if name is None:
        return True
    bone = rig.pose.bones.get(name)
    if bone is None:
        return False
    if rest.startswith('["') and rest.endswith('"]'):
        return keyops.unescape_identifier(rest[2:-2]) in bone
    return hasattr(bone, rest.lstrip("."))


def set_value(rig, data_path, index, value):
    name, rest = keyops.split_bone_path(data_path)
    holder = rig.pose.bones[name] if name is not None else rig
    if rest.startswith('["') and rest.endswith('"]'):
        holder[keyops.unescape_identifier(rest[2:-2])] = value
        return
    attr = rest.lstrip(".")
    current = getattr(holder, attr)
    if hasattr(current, "__len__"):
        current[index] = value
    else:
        setattr(holder, attr, value)


def restore_unkeyed(rig, values):
    """Put back the values unkeyed_values() saved, on the channels no key animates now. Returns (put back,
    channels whose bone or property is gone)."""
    done, gone = 0, 0
    for path, items in (values or {}).items():
        if not _path_ok(rig, path):
            gone += 1
            continue
        for index, value in enumerate(items):
            if value is None or keyed(rig, path, index):
                continue
            set_value(rig, path, index, value)
            done += 1
    return done, gone


# Animate layers that note the rig's blend before them: Dance, Idle, Magic (its breathing layer makes the action
# Combine; an Idle or Dance made over Magic must remember the blend from before Magic, not Magic's Combine) and the
# spring layer (Q-12, sway_spring.LAYER_RECORD)
_LAYER_RECORDS = ("ky_bounce", "ky_idle_layer", "ky_magic", "ky_spring_layer")


def user_blend(rig):
    """How the rig's own action blended before any Animate layer made it Combine (a layer notes it when made)."""
    animation = rig.animation_data
    if animation is None:
        return "REPLACE"
    if any(track.name.startswith("Animate") for track in animation.nla_tracks):
        for key in _LAYER_RECORDS:
            text = rig.get(key)
            blend = json.loads(text).get("blend") if text else None
            if blend:
                return blend
    return animation.action_blend_type


# ---------------------------------------------------------------- IK/FK
def switch_path(rig, name):
    """The data path of a limb's IK/FK switch, or None when the rig has none."""
    bone = rig.pose.bones.get(name)
    if bone is None or SWITCH_PROP not in bone:
        return None
    return bone.path_from_id('["%s"]' % SWITCH_PROP)


def highest_fk(rig, data_path, start, end):
    """The largest FK share (0 = IK, 1 = FK) a switch has in [start, end], from its keys or its value."""
    curve = keyops.find_fcurve(rig, data_path)
    if curve is None or not len(curve.keyframe_points):
        return value_of(rig, data_path)
    frames = [start, end] + [point.co.x for point in curve.keyframe_points if start < point.co.x < end]
    return max(float(curve.evaluate(frame)) for frame in frames)


def legs_in_fk(rig, start, end):
    """[(switch bone, data path, FK share)] of the legs that are not fully IK somewhere in [start, end]."""
    found = []
    for name in LEG_SWITCHES:
        path = switch_path(rig, name)
        if path is None:
            continue
        share = highest_fk(rig, path, start, end)
        if share > _FK_EPS:
            found.append((name, path, share))
    return found


# ---------------------------------------------------------------- the walk's record
def _record(rig):
    text = rig.get(_RECORD)
    return json.loads(text) if text else {}


def has_walk(rig):
    return _TAG_START in rig or _RECORD in rig


def _adopt_legacy(rig):
    """A walk made before S1-30 (bones tagged "ky_walk", no record): its keys become the walk's own in the key
    ledger, so Update and Clear take them out like any other walk's. Returns the keys adopted."""
    if _TAG_START not in rig or _RECORD in rig:
        return 0
    start, end = float(rig[_TAG_START]), float(rig[_TAG_END])
    bones = [bone for bone in rig.pose.bones if bone.get(_LEGACY_TAG)]
    test = keyops.transform_matcher(bones)
    adopted, rest = 0, {}
    for curve in keyops.fcurves(rig):
        if not test(curve.data_path):
            continue
        frames = [point.co.x for point in curve.keyframe_points if start - 1e-4 <= point.co.x <= end + 1e-4]
        if frames:
            adopted += keyops.claim(rig, FEATURE, curve.data_path, curve.array_index, frames)
    for bone in bones:   # the old Clear put these controls back at rest
        rest[bone.path_from_id("location")] = [0.0, 0.0, 0.0]
        identity = rotation_values(bone, Quaternion())
        rest[bone.path_from_id(rotation_prop(bone))] = list(identity)
    for name, value in json.loads(rig.get(_TAG_SWITCH, "{}")).items():
        path = switch_path(rig, name)
        if path is None:
            continue
        curve = keyops.find_fcurve(rig, path)
        frames = [point.co.x for point in curve.keyframe_points if abs(point.co.x - start) < 1e-3] if curve else []
        if frames:
            adopted += keyops.claim(rig, FEATURE, path, 0, frames)
        rest[path] = [float(value)]
    for bone in bones:
        del bone[_LEGACY_TAG]
    if _TAG_SWITCH in rig:
        del rig[_TAG_SWITCH]
    rig[_RECORD] = json.dumps({"schema": _SCHEMA, "start": start, "end": end, "rest": rest, "legacy": True})
    return adopted


def _clear_range(rig):
    """Take the walk made before out (Update and Clear): its keys go, the keys they covered come back, unkeyed
    channels get their values back. Returns the keys removed."""
    _adopt_legacy(rig)
    record = _record(rig)
    cleared = keyops.clear_owned(rig, FEATURE)
    restore_unkeyed(rig, record.get("rest"))
    return cleared.removed


def _restore_frame_end(scene, record):
    """The scene's frame range as it was before the walk lengthened it (when nobody changed it since)."""
    span = record.get("frame_end")
    if scene is not None and span and scene.frame_end == span[1]:
        scene.frame_end = int(span[0])


# ---------------------------------------------------------------- the gait (Q-01): a walk from key poses
# Shares of Cycle Length in one foot's own cycle, its heel strike (contact) at 0. The other foot runs half a cycle
# later. Spec: docs/kyoushvi/specs/Q-01.md (audit MOTION-04, -08, -09).
_DOWN = 0.10          # contact -> down: the body is lowest
_ROCKER_SHARE = 0.19  # share of Cycle Length spent rolling flat after heel strike (W-02: smooth landing)
_ROCKER_MIN = 0.18    # seconds: minimum roll-flat duration after heel strike (avoids toe slap at 60 fps)
_ROCKER_PRE = 0.055   # seconds before heel strike: toes reach max angle and start easing down (no freeze)
_HEEL_RISE = 0.28     # seconds: the heel takes at least this long to roll up onto the toes before toe-off (no pop)
_PASSING, _UP = 0.25, 0.35   # passing: the other foot swings past; up: the body is highest
_TIP = 0.48           # the foot starts to peel about its toe tip (the ball lifts, the tip stays)
_TIP_OFF = 0.58       # toe-off of a walk whose sole touches and leaves the floor at once; the shares below that
                      # follow toe-off are counted from it (a walk's own toe-off: _Gait.tip_off)
_DOUBLE = 0.10        # both soles on the floor for this share of the cycle, twice a cycle (stance 0.6, MOTION-04)
_TOUCH = 0.002        # m: a sole this close to the floor shows as standing on it (the double support counts it)
_LIFT_JERK = 1500.0   # m/s^3: the foot leaves the floor no more sharply than this (a Casual walk's lift), so a
                      # quick walk's foot does not pop up at toe-off
_PUSH_PEAK = 0.64     # the heel is highest just after toe-off
_TIP_PEAK, _TIP_END = 0.65, 0.78
_NEUTRAL = 0.76       # a pose key in the air while the foot turns from heel-up to toes-up
_APEX = 0.72          # the swinging foot is highest near its own passing pose
_PEEL = math.radians(22.0)   # how far the foot turns about its toe tip after toe-off
_VIRTUAL_TOE = 0.4    # a rig without a toe bone along the floor: its toe tip, ahead of the ball (share of the foot)
_RAMP = 0.35          # share of the swing's travel spent speeding up, and again slowing down
_LIFT_LEAD = 0.02     # seconds the toe lifts before the swing travels forward (it does not scuff the floor)
# The last moment before a heel touches: the foot brakes gently (seconds, metres, metres per second), so its speed
# is continuous at the contact instead of stopping dead (MOTION-04).
_SLOW, _V_SLOW, _Z_SLOW = 0.10, 0.30, 0.025
_SOFT_KNEE = math.radians(8.0)    # a standing leg keeps this knee bend at its longest reach (IK legs stretch otherwise)
_SWING_KNEE = math.radians(5.0)   # a swinging leg may reach nearly straight just before its heel strike
_REACH_MARGIN = 0.997   # the reach above is worked out from rest bones; the IK rig is kept 0.3 % inside it
_DROP_MAX = 0.15      # the hips never go lower than this share of the hip height for the reach
_DROP_LIMIT = 0.09    # a step that needs the hips lower than this (share of the hip height) is shortened to fit
_HIP_YAW = 6.0        # degrees the pelvis turns to each side for a step one hip height long (MOTION-09)
_FRONT = 0.40         # where the foot lands, ahead of the hips, as a share of the step
_STOP_STEP = 0.75     # the last step of a Forward walk, as a share of a step: it ends in a contact pose
_SETTLE = 0.2         # share of a cycle a Forward walk takes to come to rest after its last contact
# Tolerances of the keys against the motion they stand for (keys are added where a pose needs one).
_TOL_LOCATION, _TOL_QUATERNION, _TOL_EULER = 0.0004, 0.0015, 0.003
_TOL_SPEED = 0.02     # m/s: the feet, the body and the root also follow the motion's speed this closely (no pops)
_TOL_TURN_SPEED = 0.1  # per second, on a foot's rotation channels: its roll and peel move the ball and the heel
_TICK = 1e-3          # frames: the step for the slopes the key handles take
_SAMPLE = 0.25        # frames between the samples the keys are fitted to (as fine as Q-01's test reads them)

# Style = posture plus timing plus seeded variation, on top of the sliders (MOTION-09). Angles in degrees,
# knee a share of the hip height, heel_off a share of the cycle, push a multiple of Foot Roll.
STYLE_FEEL = {
    "CASUAL": {"lean": 3.0, "head": 0.0, "droop": 0.0, "knee": 0.0, "toe_in": 0.0, "heel_off": 0.36,
               "push": 2.5, "drag": 0.0, "spring": 0.0, "variation": 0.08},
    "HAPPY": {"lean": -4.0, "head": -7.0, "droop": -3.0, "knee": 0.0, "toe_in": 0.0, "heel_off": 0.30,
              "push": 2.8, "drag": 0.0, "spring": 1.0, "variation": 0.10},
    "TIRED": {"lean": 13.0, "head": 16.0, "droop": 8.0, "knee": 0.03, "toe_in": 0.0, "heel_off": 0.42,
              "push": 1.8, "drag": 1.0, "spring": 0.0, "variation": 0.14},
    "CUTE": {"lean": -2.0, "head": -5.0, "droop": -2.0, "knee": 0.02, "toe_in": 12.0, "heel_off": 0.34,
             "push": 2.4, "drag": 0.0, "spring": 0.6, "variation": 0.10},
}


def _smooth(x):
    """0..1 with zero slope at both ends (smoothstep)."""
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def _smoother(x):
    """0..1 with zero slope and zero curvature at both ends (quintic)."""
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (x * (6.0 * x - 15.0) + 10.0)


def _hermite(t, t0, t1, p0, p1, v0=0.0, v1=0.0):
    """Cubic Hermite from (t0, p0, slope v0) to (t1, p1, slope v1); slopes per unit of t."""
    span = t1 - t0
    if span <= 0.0:
        return p1
    s = min(max((t - t0) / span, 0.0), 1.0)
    s2, s3 = s * s, s * s * s
    return ((2 * s3 - 3 * s2 + 1) * p0 + (s3 - 2 * s2 + s) * span * v0 + (3 * s2 - 2 * s3) * p1
            + (s3 - s2) * span * v1)


def _hermite5(t, t0, t1, start, end):
    """Quintic Hermite from `start` to `end`, each (value, slope, curvature) per unit of t: the value, its speed and its
    acceleration all carry on through both ends."""
    span = t1 - t0
    if span <= 0.0:
        return end[0]
    s = min(max((t - t0) / span, 0.0), 1.0)
    (p0, v0, a0), (p1, v1, a1) = start, end
    v0, v1, a0, a1 = v0 * span, v1 * span, a0 * span * span, a1 * span * span
    s2, s3, s4, s5 = s * s, s ** 3, s ** 4, s ** 5
    return (p0 * (1 - 10 * s3 + 15 * s4 - 6 * s5) + v0 * (s - 6 * s3 + 8 * s4 - 3 * s5)
            + a0 * (s2 - 3 * s3 + 3 * s4 - s5) / 2.0 + p1 * (10 * s3 - 15 * s4 + 6 * s5)
            + v1 * (-4 * s3 + 7 * s4 - 3 * s5) + a1 * (s3 - 2 * s4 + s5) / 2.0)


def _chain(t, points):
    """A smooth curve through [(time, value, slope)] (rising times), constant before the first and after the last."""
    if t <= points[0][0]:
        return points[0][1]
    for (t0, p0, v0), (t1, p1, v1) in zip(points, points[1:]):
        if t <= t1:
            return _hermite(t, t0, t1, p0, p1, v0, v1)
    return points[-1][1]


def _travel(t, start, end, distance, slow, v_slow):
    """How far a swinging foot has travelled at `t`: 0 at `start`, `distance` at `end`. It speeds up smoothly,
    cruises, slows down, then brakes over the last `slow` seconds from `v_slow` to a stop: its speed eases out of
    v_slow (no jolt where the brake begins) and falls as the square of the time left near the end (the heel is nearly
    still before it is low enough to touch)."""
    span = end - start
    if span <= 0.0 or distance == 0.0:
        return distance if t >= end else 0.0
    slow = min(slow, 0.4 * span)
    fast = span - slow
    ramp = _RAMP * fast
    cruise = fast - 2.0 * ramp
    v_slow = min(v_slow, 0.25 * abs(distance) / span) * (1.0 if distance > 0 else -1.0)
    peak = (distance - v_slow * (ramp / 2.0 + slow / 2.0)) / (ramp + cruise)
    tau = t - start
    if tau <= 0.0:
        return 0.0
    if tau < ramp:
        x = tau / ramp
        return peak * ramp * (x ** 3 - x ** 4 / 2.0)
    if tau < ramp + cruise:
        return peak * ramp / 2.0 + peak * (tau - ramp)
    if tau < fast:
        x = (tau - ramp - cruise) / ramp
        return peak * (ramp / 2.0 + cruise) + ramp * (v_slow * x + (peak - v_slow) * (x - (x ** 3 - x ** 4 / 2.0)))
    if tau < span:
        left = 1.0 - (tau - fast) / slow
        return distance - v_slow * slow * (left ** 3 - left ** 4 / 2.0)   # speed v_slow (3 left^2 - 2 left^3)
    return distance


def _smoother_inverse(y):
    """x in 0..1 with _smoother(x) = y (y in 0..1)."""
    low, high = 0.0, 1.0
    for _step in range(40):
        middle = (low + high) / 2.0
        if _smoother(middle) < y:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


@functools.lru_cache(maxsize=256)
def _waves(seed):
    """The two (rate per cycle, phase) waves of a seed (drawn once: the walk asks for them at every sample)."""
    rng = random.Random(seed)
    return ((rng.uniform(0.29, 0.43), rng.uniform(0.0, 2.0 * math.pi)),
            (rng.uniform(0.61, 0.79), rng.uniform(0.0, 2.0 * math.pi)))


def _wobble(seed, t, period):
    """Seeded, smooth variation in -1..1 that does not repeat with the cycle (MOTION-09: no two cycles alike)."""
    return sum(math.sin(2.0 * math.pi * rate * t / period + phase) for rate, phase in _waves(seed)) / 2.0


@functools.lru_cache(maxsize=256)
def _style_seed(style, name, seed=0):
    return zlib.crc32(("%s/%s" % (style, name)).encode("utf-8")) + int(seed)


def _placed(step):
    """1 on a footprint of the walk, 0 on the place a foot stood before a Forward walk began."""
    return 0.0 if step["contact"] is None and step.get("rest") else 1.0


class _Foot:
    """Where one foot is planted and when, from its footprints (forward distances along the walk)."""

    def __init__(self, steps):
        # [{"contact": seconds or None (stands there from the start), "at": metres, "off": seconds or None}]
        self.steps = steps
        self.roll_points = None   # _Gait._roll's schedule for these steps, made on first use

    def interval(self, t):
        """(index of the footprint the foot is on or swinging to, swinging?)."""
        for index, step in enumerate(self.steps):
            off = step["off"]
            if off is None or t < off:
                return index, False
            following = self.steps[index + 1] if index + 1 < len(self.steps) else None
            if following is not None and t < following["contact"]:
                return index + 1, True
        return len(self.steps) - 1, False


class _Gait:
    """The walk as functions of time: t in seconds from the walk's first frame."""

    def __init__(self, rig, params, forward, cycles, fps):
        bones = rig.pose.bones
        self.rig, self.forward, self.cycles, self.fps = rig, bool(forward), int(cycles), fps
        torso = bones["torso"]
        self.height = height = torso.bone.head_local.z
        self.body = body = BODIES.get(params.get("body"), NEUTRAL_BODY)
        style = params.get("style") if params.get("style") in STYLE_FEEL else "CASUAL"
        self.style, self.feel = style, STYLE_FEEL[style]
        self.seed = int(params.get("seed", 0))
        self.step = params["stride"] * height * body["stride"]           # one step: heel to the other heel
        self.lift = params["step_height"] * height * body["step_height"]
        self.bob = params["bounce"] * height * body["bounce"] * (1.0 + 0.15 * self.feel["spring"])
        self.sway = params["hip_sway"] * height * body["hip_sway"]
        self.swing = math.radians(params["arm_swing"])
        self.loose = max(params.get("looseness", 0.6), 0.0)
        self.strike = math.radians(params.get("foot_roll", 20.0))
        self.push = self.strike * self.feel["push"]
        self.cycle = max(CYCLE_SECONDS[0], float(params["cycle"]) * body["cycle"])
        self.speed = 2.0 * self.step / self.cycle
        self.front = _FRONT * self.step
        self.hip_drop = math.radians(body["hip_drop"])
        self.hip_yaw = math.radians(_HIP_YAW) * self.step / height * (0.5 + 0.5 * body["hip_turn"])
        heel_off = self.feel["heel_off"]
        self.heel_off = min(max(heel_off, _DOWN + 0.05), _TIP - 0.02)
        self._time_swing()
        # W-02: roll the foot flat smoothly without squeezing heel-off on fast styles (Cute/Happy).
        # The toes peak `rocker_pre` before contact (no rigid freeze) and ease out C2-smoothly to flat.
        max_rocker = max(0.16, self.tip_off * self.cycle - _HEEL_RISE - 0.02)
        rocker = min(max(_ROCKER_SHARE * self.cycle, _ROCKER_MIN), max_rocker)
        self.rocker = max(rocker, min(0.21 * self.cycle, self.tip_off * self.cycle - 0.23))
        self.rocker_pre = min(_ROCKER_PRE, 0.20 * (1.0 - self.tip_off) * self.cycle)
        # Heel-off to toe-off: the style's timing, but never quicker than _HEEL_RISE (a quick walk lifts its heel
        # earlier in the cycle), and never before the foot is flat. The foot peels about its toes over the same time.
        self.heel_rise = min(max((self.tip_off - self.heel_off) * self.cycle, _HEEL_RISE),
                             self.tip_off * self.cycle - self.rocker - 0.01)
        self.peel_time = self.heel_rise
        self.settle = _SETTLE * self.cycle if self.forward else 0.0
        self.duration = self.cycle * self.cycles + self.settle
        if self.forward:   # the body's speed changes on whole frames (see body_at)
            self.duration = math.ceil(self.duration * fps - 1e-4) / fps
        self.feet = {side: bones["foot_ik." + side] for side in ("L", "R")}
        self.width = {side: self.feet[side].bone.head_local.x - torso.bone.head_local.x for side in self.feet}
        self.geometry = {side: _foot_geometry(rig, side) for side in self.feet}
        hips = rig.data.bones.get("hips")
        self.pelvis_pivot = hips.head_local.copy() if hips is not None else None
        self.asked_step = self.step
        attempts = 24
        for attempt in range(attempts):   # a step too long for the legs is shortened until the knees stay soft
            self._plan_path()
            drop = self._drop_for_reach(rig)
            if drop <= _DROP_LIMIT * height or attempt == attempts - 1:
                break
            self.step *= 0.97
            self.speed = 2.0 * self.step / self.cycle
            self.front = _FRONT * self.step
            self.hip_yaw = math.radians(_HIP_YAW) * self.step / height * (0.5 + 0.5 * body["hip_turn"])
        self.drop = drop + self.feel["knee"] * height

    # ---------------------------------------------------------------- when the toe leaves and how the swing goes
    def _swing_timing(self, tip_off):
        """(swing, brake, rise, heel lead, tip lag) in seconds for a toe-off at `tip_off` (share of the cycle after
        the heel strike): the swing's length, the brake before the heel strike, the rise from toe-off to the swing's
        highest point, how long before its strike the heel is within _TOUCH of the floor, and how long after toe-off
        the tip is still that close."""
        lift = self.lift
        swing = (1.0 - tip_off) * self.cycle
        brake = min(_SLOW, 0.4 * (swing - _LIFT_LEAD))
        rise = (_APEX - _TIP_OFF) / (1.0 - _TIP_OFF) * swing
        if lift > 0.0:   # the foot leaves the floor no more sharply than _LIFT_JERK (smoother: jerk 60 lift / rise^3)
            rise = max(rise, (60.0 * lift / _LIFT_JERK) ** (1.0 / 3.0))
        rise = min(rise, 0.6 * (swing - brake))
        rise += self.feel["drag"] * 0.25 * (swing - brake - rise)   # Tired: the foot stays low longer (heel drag)
        z_slow = min(_Z_SLOW, 0.3 * lift)
        lead = brake * math.sqrt(min(_TOUCH / z_slow, 1.0)) if z_slow > 0.0 else 0.0   # z = z_slow (1 - s)^2
        lag = rise * _smoother_inverse(min(_TOUCH / lift, 1.0)) if lift > 0.0 else 0.0
        return swing, brake, rise, lead, lag

    def _time_swing(self):
        """Place toe-off so both soles are on the floor for _DOUBLE of the cycle at each step, counting the last
        millimetres of the heel coming down and the first of the toe going up (both last a time in seconds, so a
        quick walk's toe leaves a little earlier in its cycle than a slow walk's). Sets tip_off (share), swing_time,
        brake_lead and rise (seconds)."""
        tip_off = _TIP_OFF
        for _round in range(4):   # the swing's timing depends on toe-off a little: settle it
            _swing, _brake, _rise, lead, lag = self._swing_timing(tip_off)
            tip_off = min(max(0.5 + _DOUBLE - (lead + lag) / self.cycle, 0.53), 0.6)
        self.tip_off = tip_off
        self.swing_time, self.brake_lead, self.rise, _lead, _lag = self._swing_timing(tip_off)

    # ---------------------------------------------------------------- where the body and the feet go
    def _plan_path(self):
        cycle, step, front = self.cycle, self.step, self.front
        if not self.forward:
            first, last = -2, self.cycles + 2
            self.walk_feet = {
                "L": _Foot([{"contact": k * cycle, "at": 2.0 * step * k + front, "off": (k + self.tip_off) * cycle}
                            for k in range(first, last)]),
                "R": _Foot([{"contact": (k + 0.5) * cycle, "at": step * (2 * k + 1) + front,
                             "off": (k + 0.5 + self.tip_off) * cycle} for k in range(first, last)])}
            self.travelled = 0.0
            return
        # Forward: both feet start side by side; the right foot takes the first (half) step while the body speeds
        # up, the left stays planted; the last step is a shorter one that ends in a contact pose and the body comes
        # to rest between the feet (MOTION-09).
        cycles = self.cycles
        fps = self.fps

        def on_frame(t):
            return round(t * fps) / fps

        self._steady = (0.5 * cycle, step - front)             # the body passes here at full speed
        start = on_frame(0.5 * cycle)
        self._start = (start, self._line(start))
        right = [{"contact": None, "at": 0.0, "off": (self.tip_off - 0.5) * cycle, "rest": True}]
        for k in range(cycles):
            last = k == cycles - 1
            right.append({"contact": (k + 0.5) * cycle, "at": step * (2 * k + 1),
                          "off": None if last else (k + 0.5 + self.tip_off) * cycle})
        left = [{"contact": None, "at": 0.0, "off": self.tip_off * cycle, "rest": True}]
        for k in range(1, cycles):
            left.append({"contact": k * cycle, "at": 2.0 * step * k, "off": (k + self.tip_off) * cycle})
        final = step * (2 * cycles - 1) + _STOP_STEP * step
        left.append({"contact": cycles * cycle, "at": final, "off": None})
        self.walk_feet = {"L": _Foot(left), "R": _Foot(right)}
        brake = on_frame((cycles - 0.5) * cycle)
        self._brake = (brake, self._line(brake))
        self._rest = (self.duration, step * (2 * cycles - 1) + _STOP_STEP * step / 2.0)
        self.travelled = self._rest[1]

    def _line(self, t):
        """Where the body is at full speed: through the first right contact's place, half a step behind it."""
        return self._steady[1] + self.speed * (t - self._steady[0])

    def breaks(self):
        """Seconds where the body's speed profile changes (whole frames): keys there keep a planted foot exact."""
        if not self.forward:
            return []
        return [0.0, self._start[0], self._brake[0], self._rest[0]]

    def body_at(self, t):
        """The body's distance along the walk (the root's in Forward mode; a treadmill's In Place)."""
        if not self.forward:
            return self.speed * t
        (t1, x1), (t2, x2), (t3, x3) = self._start, self._brake, self._rest
        if t <= 0.0:
            return 0.0
        if t < t1:
            return _hermite(t, 0.0, t1, 0.0, x1, 0.0, self.speed)
        if t < t2:
            return self._line(t)
        if t < t3:
            return _hermite(t, t2, t3, x2, x3, self.speed, 0.0)
        return x3

    def envelope(self, t):
        """1 while walking; Forward fades the swaying in over the first step and out over the stop."""
        if not self.forward:
            return 1.0
        t1, t2, t3 = self._start[0], self._brake[0], self._rest[0]
        if t < t1:
            return _smoother(t / t1)
        if t < t2:
            return 1.0
        return 1.0 - _smoother((t - t2) / (t3 - t2))

    def lowered(self, t):
        """Share of the hip lowering in use: Forward starts standing and sinks into the walk over the first step, as
        the body gets going (so the leg left behind is never stretched while the hips are still high)."""
        if not self.forward:
            return 1.0
        t1, x1 = self._start
        if t >= t1:
            return 1.0
        if x1 <= 0.0:
            return 1.0
        u = min(max(self.body_at(t) / x1, 0.0), 1.0)
        return u * (2.0 - u)   # quick at first, level when the body is at full speed

    # ---------------------------------------------------------------- one foot
    def foot_at(self, side, t):
        """(forward distance on the walk, up, share of the swing done (None when planted), heel-up roll, toe-tip
        peel, placed) at `t`. placed is 0 on the place the foot stood before a Forward walk, 1 on a footprint of the
        walk (the feet come in to their line and turn in only while in the air)."""
        foot = self.walk_feet[side]
        index, swinging = foot.interval(t)
        step = foot.steps[index]
        before = foot.steps[index - 1] if index > 0 else None
        if swinging:
            start, end = before["off"], step["contact"]
            along = before["at"] + _travel(t, start + _LIFT_LEAD, end, step["at"] - before["at"], self.brake_lead,
                                           _V_SLOW)
            brake = end - self.brake_lead
            apex = start + self.rise   # every swing of a walk lasts swing_time (the first and last steps too)
            z_slow = min(_Z_SLOW, 0.3 * self.lift)
            lead = max(end - brake, 1e-6)
            if t < apex:   # the toe leaves the floor without a jolt: no acceleration at toe-off
                up = self.lift * _smoother((t - start) / (apex - start))
            elif t < brake:   # down to the brake, its speed and acceleration carrying on into it (no jolt there)
                up = _hermite5(t, apex, brake, (self.lift, 0.0, 0.0),
                               (z_slow, -2.0 * z_slow / lead, 2.0 * z_slow / (lead * lead)))
            else:             # the heel comes down braking evenly: z_slow (1 - s)^2
                up = _hermite(t, brake, end, z_slow, 0.0, -2.0 * z_slow / lead, 0.0)
            share = (t - start) / (end - start)
            placed = _hermite(_smooth(share), 0.0, 1.0, _placed(before), _placed(step))
        else:
            along, up, share, placed = step["at"], 0.0, None, _placed(step)
        return (along, up, share, self._roll(foot, index, swinging, t), self._peel(foot, index, swinging, t),
                placed)

    def _roll(self, foot, index, swinging, t):
        """Heel-up roll of the foot (radians; negative = toes up for the heel strike)."""
        points = foot.roll_points
        if points is None:   # the foot's roll times, worked out once (the walk asks for them at every sample)
            cycle, steps = self.cycle, foot.steps
            points = []
            for number, step in enumerate(steps):
                contact, off = step["contact"], step["off"]
                if contact is not None:
                    points.append(("rocker", contact - self.rocker_pre, contact + self.rocker))
                if off is not None:
                    heel_off = max(off - self.heel_rise,
                                   (contact + self.rocker) if contact is not None else 0.0)
                    following = steps[number + 1]["contact"] if number + 1 < len(steps) else off + cycle
                    peak = off + (_PUSH_PEAK - _TIP_OFF) * cycle
                    toe_peak = following - self.rocker_pre
                    points.append(("lift", heel_off, peak, toe_peak))
            foot.roll_points = points
        for kind, *times in points:
            if kind == "rocker":
                start, flat = times
                if start <= t <= flat:
                    return -self.strike * (1.0 - _smoother((t - start) / (flat - start)))
            else:
                heel_off, peak, toe_peak = times
                if heel_off <= t <= peak:   # the heel starts to rise without a jolt (no angular acceleration)
                    return self.push * _smoother((t - heel_off) / (peak - heel_off))
                if peak < t <= toe_peak:   # in the air the foot turns smoothly to toes-up, arriving at toe_peak
                    return self.push + (-self.strike - self.push) * _smoother((t - peak) / (toe_peak - peak))
        return 0.0

    def _peel(self, foot, index, swinging, t):
        """How far the foot has turned about its toe tip (radians): it peels off the ground at toe-off."""
        cycle = self.cycle
        peel = _PEEL * (1.0 - 0.4 * self.feel["drag"])
        for step in foot.steps:
            off = step["off"]
            if off is None:
                continue
            start = off - self.peel_time
            peak, end = off + (_TIP_PEAK - _TIP_OFF) * cycle, off + (_TIP_END - _TIP_OFF) * cycle
            if start <= t <= peak:   # starts without a jolt (no angular acceleration while the foot is down)
                return peel * _smoother((t - start) / (peak - start))
            if peak < t <= end:
                return _chain(t, [(peak, peel, 0.0), (end, 0.0, 0.0)])
        return 0.0

    def foot_offset(self, side, t):
        """(rig-space offset of the foot control from its rest place, its rig-space rotation, heel-up roll)."""
        along, up, share, roll, peel, placed = self.foot_at(side, t)
        inward = -self.body["foot_line"] * self.width[side] * placed
        if share is not None and self.body["clearance"]:   # in the air: pass the other ankle a little outside
            inward -= inward * self.body["clearance"] * math.sin(math.pi * min(max(share, 0.0), 1.0)) ** 2
        offset = FORWARD * (along - self.body_at(t)) + Vector((inward, 0.0, up))
        sign = 1.0 if side == "L" else -1.0
        yaw = Quaternion(_UP_AXIS, -sign * math.radians(self.feel["toe_in"]) * placed)
        turn = yaw @ Quaternion(_SIDE_AXIS, peel)
        tip = self.geometry[side]["tip"]
        if tip is not None and peel:
            offset = offset + yaw @ tip - turn @ tip   # turn about the toe tip: the tip stays where it is
        return offset, turn, roll

    # ---------------------------------------------------------------- the hips sink so the knees stay soft
    def _drop_for_reach(self, rig):
        """How far the hips go down so no leg is stretched at the walk's longest reach (MOTION-04). In Place every
        cycle is alike, so one in the middle is checked; Forward checks the whole walk, where the hips sink into the
        walk over its first step (lowered), so the start step needs its share of the drop then."""
        worst = 0.0
        samples = 48
        if self.forward:
            times = [self.duration * k / (samples * (self.cycles + 1)) for k in range(samples * (self.cycles + 1) + 1)]
        else:
            times = [(self.cycles // 2 + k / samples) * self.cycle for k in range(samples + 1)]
        for side in ("L", "R"):
            leg = self.geometry[side]
            if leg["hip"] is None:
                continue
            # Some rigs stand with nearly straight legs: the rest pose itself may need a little of the drop. While
            # the hips are still high (the start of a Forward walk) the leg may be that long, not longer.
            flat = Vector((leg["hip"].x - leg["ankle"].x, leg["hip"].y - leg["ankle"].y, 0.0)).length
            rest_need = max((leg["hip"].z - leg["ankle"].z) - math.sqrt(max(leg["reach"] ** 2 - flat ** 2, 0.0)), 0.0)
            for t in times:
                # The knee is nearly straight while the foot swings and while it rolls flat after the heel strike;
                # it stays soft from foot-flat on (the hips are lowest at the down pose).
                index, swinging = self.walk_feet[side].interval(t)
                contact = self.walk_feet[side].steps[index]["contact"]
                rolling = not swinging and contact is not None and t - contact < self.rocker
                reach = leg["swing_reach"] if swinging or rolling else leg["reach"]
                offset, turn, roll = self.foot_offset(side, t)
                ankle = leg["ankle"] + offset + turn @ (_rolled(leg, roll) - leg["ankle"])
                pelvis, pivot = self.pelvis_turn(t), self.pelvis_pivot
                hip = (pivot + pelvis @ (leg["hip"] - pivot) if pivot is not None else leg["hip"])
                hip = hip + self.torso_offset(t, lowered=False)
                flat = (Vector((hip.x - ankle.x, hip.y - ankle.y, 0.0))).length
                need = (hip.z - ankle.z) - math.sqrt(reach * reach - flat * flat) if flat < reach else math.inf
                share = self.lowered(t)   # the share of the drop the hips have at t
                excess = need - (1.0 - share) * rest_need
                if excess <= 0.0 or share < 0.05:   # (the body has barely moved yet)
                    continue
                worst = max(worst, excess / share)
        return min(max(worst, 0.0), _DROP_MAX * self.height)

    # ---------------------------------------------------------------- the body
    def phase(self, t):
        return t / self.cycle   # the left heel strikes at whole numbers

    def pelvis_turn(self, t):
        """The hips control's turn (rig space): with the leg in front by an amount set by the step, whatever the arms
        do (MOTION-09); the hip over the swinging leg drops."""
        u, wave = self.phase(t), self.envelope(t)
        yaw = -self.hip_yaw * math.cos(2.0 * math.pi * u) * wave
        drop = -self.hip_drop * math.sin(2.0 * math.pi * (u - _DROP_LAG)) * wave
        return Quaternion(_UP_AXIS, yaw) @ Quaternion(_FRONT_AXIS, drop)

    def torso_offset(self, t, lowered=True):
        u = self.phase(t)
        wave = self.envelope(t)
        lift = self.bob * (0.5 - 0.5 * math.cos(4.0 * math.pi * (u - _DOWN))) * wave
        side_shift = self.sway * math.sin(2.0 * math.pi * u + math.pi / 2.0 - math.pi / 4.0) * wave
        down = (self.drop * self.lowered(t)) if lowered else 0.0
        return Vector((side_shift, 0.0, lift - down))

    def wobble(self, name, t):
        """The style's seeded variation of one part at `t`: within +-variation, different in every cycle, the same
        for the same seed and settings."""
        return self.feel["variation"] * _wobble(_style_seed(self.style, name, self.seed), t, self.cycle)

    def vary(self, name, t):
        return 1.0 + self.wobble(name, t)


def _foot_geometry(rig, side):
    """Rest places (rig space) a foot rolls about: heel, ball, toe tip; the hip and the leg's soft reach."""
    data = rig.data.bones
    ankle = data.get("ORG-foot." + side) or data.get("DEF-foot." + side)
    toe = next((data[name + side] for name in ("ORG-toe.", "DEF-toe.", "ORG-toe_ik.", "DEF-toe_ik.")
                if name + side in data), None)
    heel = data.get("ORG-heel.02." + side)
    control = rig.pose.bones["foot_ik." + side].bone
    head = control.head_local
    out = {"ankle": (ankle.head_local.copy() if ankle else head.copy()), "tip": None, "ball": None, "heel": None,
           "hip": None, "reach": 0.0, "swing_reach": 0.0}
    if ankle is not None:
        out["ball"] = ankle.tail_local.copy()
        out["tip"] = toe_tip(toe, out["ball"], out["ankle"]) - head
    if heel is not None:
        middle = (heel.head_local + heel.tail_local) / 2.0
        out["heel"] = Vector((out["ankle"].x, middle.y, middle.z))
    thigh, shin = data.get("ORG-thigh." + side), data.get("ORG-shin." + side)
    if thigh is not None and shin is not None:
        a, b = thigh.length, shin.length
        out["hip"] = thigh.head_local.copy()
        out["reach"] = _REACH_MARGIN * math.sqrt(a * a + b * b + 2.0 * a * b * math.cos(_SOFT_KNEE))
        out["swing_reach"] = _REACH_MARGIN * math.sqrt(a * a + b * b + 2.0 * a * b * math.cos(_SWING_KNEE))
    return out


def toe_tip(toe, ball, ankle=None):
    """Rest place (rig space) of the toe tip the foot peels about: the toe bone's tail when the bone lies forward
    along the floor (Rigify). A game rig's toe bone may point up or sideways (WuWa's toe_ik), and peeling about a
    point above the floor would slide the ball; there the tip is a point on the ball's level, ahead of the ball by
    _VIRTUAL_TOE of the foot's length, where the mesh's toes are: the foot still rolls over its toes before toe-off
    (peeling about the ball itself would lift the ball and push it forward at the same instant, a pop at toe-off).
    The ball itself when no ankle gives the foot's direction."""
    if toe is not None:
        direction = toe.tail_local - toe.head_local
        if (direction.length > 1e-6 and FORWARD.dot(direction) >= 0.7 * direction.length
                and toe.tail_local.z <= ball.z + 0.01):
            return toe.tail_local.copy()
    if ankle is None:
        return ball.copy()
    flat = Vector((ball.x - ankle.x, ball.y - ankle.y, 0.0))
    if flat.length < 1e-6:
        return ball.copy()
    return ball + flat.normalized() * (_VIRTUAL_TOE * (ball - ankle).length)


def _rolled(leg, roll):
    """The ankle after a heel-up roll (about the ball) or a toes-up roll (about the heel), rig space."""
    ankle = leg["ankle"]
    if roll > 0.0 and leg["ball"] is not None:
        return leg["ball"] + Quaternion(_SIDE_AXIS, roll) @ (ankle - leg["ball"])
    if roll < 0.0 and leg["heel"] is not None:
        return leg["heel"] + Quaternion(_SIDE_AXIS, roll) @ (ankle - leg["heel"])
    return ankle.copy()


# ---------------------------------------------------------------- the pose at a time
def _pose(gait, parts, t):
    """{(bone name, "location" | "rotation"): value} at `t` seconds: locations as the bone's own values (Vector),
    rotations as local quaternions."""
    out = {}
    bones, base, rest = parts["bones"], parts["base"], parts["rest"]
    torso, root = bones["torso"], bones["root"]
    body, loose, swing = gait.body, gait.loose, gait.swing
    u = gait.phase(t)
    wave = gait.envelope(t)
    feel = gait.feel
    for side in ("L", "R"):
        foot = gait.feet[side]
        offset, turn, roll = gait.foot_offset(side, t)
        out[(foot.name, "location")] = base[foot] + rest.local(foot, offset)
        if parts["foot_turns"]:
            out[(foot.name, "rotation")] = rest.in_bone(foot, turn)
        heel = parts["heels"][side]
        if heel is not None:
            out[(heel.name, "rotation")] = Quaternion((1.0, 0.0, 0.0), -parts["roll_signs"][side] * roll)
    out[(torso.name, "location")] = base[torso] + rest.local(torso, gait.torso_offset(t))
    if gait.forward:
        out[(root.name, "location")] = base[root] + parts["facing"] @ rest.local(root, FORWARD * gait.body_at(t))
    extra = parts["extra"]
    turn = math.cos(2.0 * math.pi * u)   # +1: the left leg is in front
    # The pelvis turns with the leg in front by an amount set by the step length, whatever the arms do (MOTION-09);
    # the hip over the swinging leg drops, the chest turns against the pelvis and follows the arms.
    drop = -gait.hip_drop * math.sin(2.0 * math.pi * (u - _DROP_LAG)) * wave
    counter = -body["chest_counter"] * drop
    lean = math.radians(feel["lean"]) * gait.lowered(t)
    hips = extra["hips"]
    if hips is not None:
        out[(hips.name, "rotation")] = rest.in_bone(hips, gait.pelvis_turn(t))
    chest_turn = _CHEST_TURN * body["chest_turn"] * loose * swing * turn * wave * gait.vary("chest", t)
    chest = extra["chest"]
    if chest is not None:
        out[(chest.name, "rotation")] = (rest.turn(chest, _SIDE_AXIS, lean)
                                         @ rest.turn(chest, _UP_AXIS, chest_turn)
                                         @ rest.turn(chest, _FRONT_AXIS, counter))
    head = extra["head"]
    if head is not None:
        # The head undoes the chest's turn and tilt (the eyes stay level) and takes the style's own pitch; Rigify's
        # head does not follow the chest's lean (measured on the human metarig), so the lean is not undone.
        nod = math.radians(feel["head"]) * gait.lowered(t) + math.radians(10.0) * gait.wobble("nod", t)
        out[(head.name, "rotation")] = (rest.turn(head, _UP_AXIS, -_HEAD_KEEP * chest_turn)
                                        @ rest.turn(head, _FRONT_AXIS, -counter)
                                        @ rest.turn(head, _SIDE_AXIS, nod))
    droop = math.radians(feel["droop"]) * gait.lowered(t)
    for side, sign in (("L", 1.0), ("R", -1.0)):
        arm = parts["arms"][side]
        if arm is None:
            continue
        amount = swing * wave * gait.vary("arm" + side, t)
        back = sign * math.cos(2.0 * math.pi * (u - _ARM_LAG))   # +1 fully back, -1 fully forward
        inward = Quaternion(_UP_AXIS, -sign * math.radians(body["arm_in"]) * max(-back, 0.0) * wave)
        in_rig_space = (inward @ Quaternion(_SIDE_AXIS, amount * back)
                        @ Quaternion(_FRONT_AXIS, sign * parts["arm_drop"][side]))
        out[(arm.name, "rotation")] = rest.in_bone(arm, in_rig_space)
        forearm = extra["forearm_fk." + side]
        if forearm is not None:   # always a little bent, more when the arm is in front, a little after the arm
            late = sign * math.cos(2.0 * math.pi * (u - _ARM_LAG - _ELBOW_LAG))
            bend = (math.radians(_ELBOW_BASE) * body["elbow"] * (0.5 + loose)
                    + _ELBOW_SWING * loose * amount * (0.5 - 0.5 * late))
            out[(forearm.name, "rotation")] = rest.bend(forearm, FORWARD, bend)
        hand = extra["hand_fk." + side]
        if hand is not None:      # the wrist trails behind the forearm, then catches up
            trail = sign * math.cos(2.0 * math.pi * (u - _ARM_LAG - _WRIST_LAG))
            wrist = rest.bend(hand, FORWARD, -_WRIST_DRAG * loose * amount * trail)
            if body["wrist_flick"]:
                wrist = wrist @ rest.bend(hand, Vector((sign, 0.0, 0.0)), math.radians(body["wrist_flick"]))
            out[(hand.name, "rotation")] = wrist
        shoulder = extra["shoulder." + side]
        if shoulder is not None:  # rolls forward and lifts as the arm comes forward; the style's droop on top
            forward_amount = -back
            turn_shoulder = Quaternion(_UP_AXIS, -sign * _SHOULDER_TURN * body["shoulder"] * loose * amount
                                       * forward_amount)
            lift = Quaternion(_FRONT_AXIS, -sign * (_SHOULDER_LIFT * body["shoulder"] * loose * amount
                                                    * max(forward_amount, 0.0) - droop))
            out[(shoulder.name, "rotation")] = rest.in_bone(shoulder, turn_shoulder @ lift)
    return out


# ---------------------------------------------------------------- keys from the motion
class _Batch:
    """The walk's keys, written in one go (keyops.Writer) once they are all made."""

    def __init__(self):
        self.channels = {}   # (bone name, property) -> {"bone", "prop", "samples": [(frame, values, slopes)]}
        self.holds = []      # (data path, value, group)

    def entry(self, bone, prop):
        return self.channels.setdefault((bone.name, prop), {"bone": bone, "prop": prop, "samples": []})


def _key(batch, bone, path, frame, interpolation, value, slope=None):
    """Add one key: `path` is "location" or a rotation property, `value` the channel values (a sequence), `slope`
    their change per frame (the key's handles take it, so the motion's speed is continuous through the key).
    `interpolation` is BEZIER for every walk key."""
    entry = batch.entry(bone, path)
    entry["samples"].append((frame, tuple(value), tuple(slope) if slope is not None else None, interpolation))


def _channels(batch):
    found = []
    for entry in batch.channels.values():
        path = entry["bone"].path_from_id(entry["prop"])
        found.extend((path, index) for index in range(len(entry["samples"][0][1])))
    found.extend((path, 0) for path, _value, _group in batch.holds)
    return found


def _values_of(mode, kind, value, previous):
    """The channel values of a pose part, in the bone's rotation `mode` (continuous with `previous`)."""
    if kind == "location":
        return tuple(value)
    if mode == "QUATERNION" and previous is not None and Quaternion(previous).dot(value) < 0.0:
        value = -value   # the same turn, on the side of the key before it: no flip between keys
    return _mode_values(mode, value, previous)


def _tolerance(kind, bone):
    if kind == "location":
        return _TOL_LOCATION
    return _TOL_QUATERNION if bone.rotation_mode in ("QUATERNION", "AXIS_ANGLE") else _TOL_EULER


def _sample_motion(gait, parts, start, last):
    """The motion on a _SAMPLE-frame grid from `start` to `last` (both whole frames), as channel values per part,
    and the slopes (per frame) at every whole frame."""
    fps = gait.fps
    step = _SAMPLE
    count = int(round((last - start) / step))
    grid = [start + step * index for index in range(count + 1)]
    names, modes = {}, {}
    series, slopes, previous = {}, {}, {}
    for frame in grid:
        pose = _pose(gait, parts, (frame - start) / fps)
        for key, value in pose.items():
            mode = modes.get(key)
            if mode is None:
                bone = names[key] = parts["by_name"][key[0]]
                mode = modes[key] = parts["rest"].mode(bone)
            values = _values_of(mode, key[1], value, previous.get(key))
            previous[key] = values
            series.setdefault(key, []).append(values)
        if abs(frame - round(frame)) < 1e-9:
            around = [_pose(gait, parts, (frame - start + delta) / fps) for delta in (-_TICK, _TICK)]
            for key in pose:
                mode = modes[key]
                now = series[key][-1]
                low = _values_of(mode, key[1], around[0][key], now)
                high = _values_of(mode, key[1], around[1][key], now)
                slope = tuple((b - a) / (2.0 * _TICK) for a, b in zip(low, high))
                slopes.setdefault(key, {})[int(round(frame))] = slope
    return grid, series, slopes, names


def _free_frame(frame, low, high, taken):
    """The whole frame nearest `frame` inside (low, high) that is not in `taken` (the nearer earlier one on a tie),
    or None."""
    for gap in range(0, high - low):
        for candidate in (frame - gap, frame + gap):
            if low < candidate < high and candidate not in taken:
                return candidate
    return None


def _pick_frames(grid, columns, slopes, seeds, tolerance, first, last, speed=None, fixed=(), taken=()):
    """Whole frames to key: the pose frames `seeds`, then, in every stretch between two keys that misses the
    motion by more than `tolerance` on any channel (or its speed by more than `speed` per frame), the whole frame
    nearest the worst miss (MOTION-08: sparse keys on whole frames that follow the motion).

    `taken`: frames where the channel already has a key of its own (the user's). The walk keys a frame next to
    them instead, so a user key the walk sets aside is never buried under a walk key on its own frame (a feature
    reading the key it sees on that frame, such as Undo Magic, would take the walk's key for the user's). `fixed`
    seeds stay where they are (frames where the root's speed changes)."""
    taken = set(taken) - {first, last}
    seeds = {f for f in seeds if first <= f <= last}
    moved = {f if f in fixed or f not in taken else _free_frame(f, first, last, taken) for f in seeds}
    frames = sorted({first, last} | {f for f in moved if f is not None})
    origin = grid[0]

    def at(frame):
        return int(round((frame - origin) / _SAMPLE))

    table = np.asarray(columns, dtype=np.float64).reshape(len(columns), -1)   # channel x sample
    times = np.asarray(grid, dtype=np.float64)

    def worst_in(a, b):
        """The sample time where the keys at a and b miss the motion most, if by more than the tolerance."""
        first, end = at(a), at(b)
        span = float(b - a)
        x = (times[first:end + 1] - a) / span
        x2, x3 = x * x, x * x * x
        h00, h10, h01, h11 = 2 * x3 - 3 * x2 + 1, x3 - 2 * x2 + x, 3 * x2 - 2 * x3, x3 - x2
        values = table[:, first:end + 1]
        sa = np.asarray(slopes[a], dtype=np.float64)[:, None]
        sb = np.asarray(slopes[b], dtype=np.float64)[:, None]
        fitted = (h00 * values[:, :1] + h10 * span * sa + h01 * values[:, -1:] + h11 * span * sb)
        miss = np.abs(fitted - values)[:, 1:] / tolerance
        if speed is not None:   # change from one sample to the next, fitted against the motion's own
            miss = np.maximum(miss, np.abs(np.diff(fitted, axis=1) - np.diff(values, axis=1)) / (_SAMPLE * speed))
        if miss.size == 0:
            return None
        flat = int(np.argmax(miss))
        if float(miss.flat[flat]) <= 1.0:
            return None
        return float(times[first + 1 + flat % miss.shape[1]])

    todo = list(zip(frames, frames[1:]))
    chosen = set(frames)
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        where = worst_in(a, b)
        if where is None:
            continue
        split = _free_frame(min(max(int(round(where)), a + 1), b - 1), a, b, taken)
        if split is None:
            continue
        chosen.add(split)
        todo.extend(((a, split), (split, b)))
    return sorted(chosen)


def _event_frames(gait, start):
    """Whole frames of the key poses: each foot's contact, down, heel-off, toe-off, passing and up, and the swing's
    highest point and braking (the frames a walk animator keys)."""
    fps, cycle = gait.fps, gait.cycle
    feet, body = {"L": set(), "R": set()}, set()

    def frame(t):
        return int(round(start + t * fps))

    for side, foot in gait.walk_feet.items():
        for index, step in enumerate(foot.steps):
            contact, off = step["contact"], step["off"]
            if contact is not None:
                feet[side].update((
                    frame(contact - gait.rocker_pre),
                    frame(contact),
                    frame(contact + 0.5 * (gait.rocker - gait.rocker_pre)),
                    frame(contact + gait.rocker),
                ))
                body.update(frame(contact + share * cycle) for share in (0.0, _DOWN, _PASSING, _UP))
            if off is not None:
                feet[side].update(frame(off + (share - _TIP_OFF) * cycle) for share in (
                    _TIP_OFF, _PUSH_PEAK, _NEUTRAL, _TIP_END))
                feet[side].update((frame(off - gait.heel_rise), frame(off + gait.rise)))
                following = foot.steps[index + 1]["contact"] if index + 1 < len(foot.steps) else None
                if following is not None:
                    feet[side].add(frame(following - gait.brake_lead))
    return feet, body


def _plan_keys(gait, parts, start, last, batch):
    """Sample the motion, choose each part's key frames and add the keys to `batch`."""
    grid, series, slopes, names = _sample_motion(gait, parts, start, last)
    feet, body = _event_frames(gait, start)
    breaks = {int(round(start + t * gait.fps)) for t in gait.breaks()}
    picked = {}
    for key, values in series.items():
        bone = names[key]
        columns = list(zip(*values))
        side = next((s for s in ("L", "R") if bone.name.endswith("." + s) and ("foot" in bone.name)), None)
        seeds = feet[side] if side else body
        if key[0] == parts["bones"]["root"].name:
            seeds = breaks    # the root's speed changes on these frames only: between them it is one cubic or line
        elif side and key[1] == "location":
            seeds = set(seeds) | breaks   # so a planted foot's offset cancels the root's motion exactly
        speed = _TOL_SPEED if key[1] == "location" else (_TOL_TURN_SPEED if side else None)
        prop = "location" if key[1] == "location" else rotation_prop(bone)
        picked[key] = _pick_frames(grid, columns, slopes[key], seeds, _tolerance(key[1], bone), start, last,
                                   speed=speed / gait.fps if speed else None, fixed=breaks,
                                   taken=_keyed_frames(gait.rig, bone.path_from_id(prop), start, last))
    for key, frames in picked.items():
        bone = names[key]
        prop = "location" if key[1] == "location" else rotation_prop(bone)
        values = series[key]
        for frame in frames:
            position = int(round((frame - start) / _SAMPLE))
            _key(batch, bone, prop, frame, "BEZIER", values[position], slopes[key][frame])


def _keyed_frames(rig, path, start, last):
    """Whole frames in [start, last] where any curve of `path` (every index) has a key."""
    found = set()
    for curve in keyops.fcurves(rig):
        if curve.data_path != path:
            continue
        for point in curve.keyframe_points:
            frame = point.co.x
            inside = start - keyops.FRAME_EPS <= frame <= last + keyops.FRAME_EPS
            if inside and abs(frame - round(frame)) <= keyops.FRAME_EPS:
                found.add(int(round(frame)))
    return found


def _lead_in(rig, batch, frame):
    """A key on the frame before the walk holding what each channel showed there, so the frames before the walk
    keep their pose (a channel nothing keyed would otherwise take the walk's first pose on every earlier frame)."""
    for entry in batch.channels.values():
        bone, prop, samples = entry["bone"], entry["prop"], entry["samples"]
        path = bone.path_from_id(prop)
        width = len(samples[0][1])
        curves = [keyops.find_fcurve(rig, path, index) for index in range(width)]
        if any(curve is not None and any(abs(point.co.x - frame) <= keyops.FRAME_EPS for point in curve.keyframe_points)
               for curve in curves):
            continue    # the user keyed that frame: it stays theirs
        values = tuple(value_at(rig, path, index, frame) for index in range(width))
        samples.insert(0, (frame, values, (0.0,) * width, "BEZIER"))


# Key fields _write reads and sets with one foreach call per curve and field, not one Python call per key.
_HANDLE_FIELDS = (("co", 2, np.float32), ("handle_left", 2, np.float32), ("handle_right", 2, np.float32),
                  ("interpolation", 1, np.int32), ("handle_left_type", 1, np.int32),
                  ("handle_right_type", 1, np.int32))
_KEYFRAME_CODES = {}


def _keyframe_code(field, name):
    """The number Blender stores for a Keyframe enum value (what foreach_get / foreach_set read and take)."""
    code = _KEYFRAME_CODES.get((field, name))
    if code is None:
        code = _KEYFRAME_CODES[(field, name)] = bpy.types.Keyframe.bl_rna.properties[field].enum_items[name].value
    return code


def _write(rig, batch, start, end):
    """Write the batch as the walk's keys, then give each key its handles: a third of the way to its neighbours,
    along the motion's slope there, so the speed is continuous through every key. The handles are FREE: Blender
    never recomputes those, so a key the ledger sets aside or puts back (Clear, Undo, a later feature's Clear) comes
    back bit for bit (ALIGNED handles are realigned on every curve update and drift in their last bits). They lie
    on one line, so the curve is as smooth as with ALIGNED ones; V > Aligned in the Graph Editor pairs them for
    editing. Returns keyops.Written."""
    with keyops.Writer(rig, FEATURE) as writer:
        for entry in batch.channels.values():
            bone, prop, samples = entry["bone"], entry["prop"], entry["samples"]
            path = bone.path_from_id(prop)
            frames = [frame for frame, _values, _slopes, _how in samples]
            for index in range(len(samples[0][1])):
                writer.keys(path, index, frames, [values[index] for _frame, values, _slopes, _how in samples],
                            group=bone.name, displace=(start, end))
        for path, value, group in batch.holds:
            writer.hold(path, value, start, end, group=group)
    bezier, free = _keyframe_code("interpolation", "BEZIER"), _keyframe_code("handle_left_type", "FREE")
    for entry in batch.channels.values():
        samples = entry["samples"]
        path = entry["bone"].path_from_id(entry["prop"])
        frames = [frame for frame, _values, _slopes, _how in samples]
        lefts = [frames[1] - frames[0]] + [b - a for a, b in zip(frames, frames[1:])]
        rights = lefts[1:] + lefts[-1:]
        for index in range(len(samples[0][1])):
            curve = keyops.find_fcurve(rig, path, index)
            points = curve.keyframe_points
            fields = {name: np.empty(len(points) * width, dtype=kind).reshape(len(points), width)
                      for name, width, kind in _HANDLE_FIELDS}
            for name, array in fields.items():
                points.foreach_get(name, array.reshape(-1))
            at = {round(x): number for number, x in enumerate(fields["co"][:, 0].tolist())
                  if start - keyops.FRAME_EPS <= x <= end + keyops.FRAME_EPS}
            for number, (frame, _values, slope, _how) in enumerate(samples):
                row = at.get(frame)
                if row is None or slope is None:
                    continue
                left, right = lefts[number], rights[number]
                y, s = float(fields["co"][row, 1]), slope[index]
                fields["interpolation"][row] = bezier
                fields["handle_left_type"][row] = fields["handle_right_type"][row] = free
                fields["handle_left"][row] = (frame - left / 3.0, y - s * left / 3.0)
                fields["handle_right"][row] = (frame + right / 3.0, y + s * right / 3.0)
            for name, array in fields.items():
                if name != "co":
                    points.foreach_set(name, array.reshape(-1))
            curve.update()
    return writer.result


def make_walk(rig, start, params, forward=False, cycles=4, rate=None):
    """Write the walk onto `rig` from frame `start` (a whole frame). `params["cycle"]` is seconds for two steps;
    `rate` is the frame rate (a Scene or a number; default: the context's scene). Every key sits on a whole frame.
    Returns facts about what was written: "cycle" is frames per cycle (an int when whole), "cycle_seconds" seconds,
    "end" the walk's last frame, "planted" the frames each foot control stands still on."""
    scene = _scene_of(rate)
    fps = timebase.fps(rate if rate is not None else scene)
    start = int(round(start))
    bones = rig.pose.bones
    root, torso = bones["root"], bones["torso"]
    feet = {"L": bones["foot_ik.L"], "R": bones["foot_ik.R"]}
    arms = {side: bones.get("upper_arm_fk." + side) for side in ("L", "R")}
    extra = {name: bones.get(name) for name in (
        "hips", "chest", "head", "shoulder.L", "shoulder.R", "forearm_fk.L", "forearm_fk.R",
        "hand_fk.L", "hand_fk.R", "foot_heel_ik.L", "foot_heel_ik.R")}
    _clear_range(rig)     # Update: the walk made before goes first, with what it covered back in place
    gait = _Gait(rig, params, forward, cycles, fps)
    cycle = whole(timebase.frames(gait.cycle, fps))
    end = start + gait.duration * fps
    last = last_frame(end)
    roll_signs = _roll_signs(rig, {side: extra["foot_heel_ik." + side] for side in ("L", "R")})
    batch = _Batch()

    # Arms swing in FK. The switch is held inside the walk, so the frames before and after keep their IK/FK.
    for side, arm in arms.items():
        path = switch_path(rig, "upper_arm_parent." + side)
        if arm and path is not None:
            batch.holds.append((path, FK, "upper_arm_parent." + side))
    # The walk moves the foot IK controls: FK legs would stand still while the body walks (MOTION-V1).
    legs = legs_in_fk(rig, start, last)
    for name, path, _share in legs:
        batch.holds.append((path, IK, name))

    # The pose the walk starts from: the user's own keys at the first frame (the old walk is gone already).
    base = {bone: Vector([value_at(rig, bone.path_from_id("location"), i, start) for i in range(3)])
            for bone in (torso, feet["L"], feet["R"], root)}
    # Each rig rests in its own A-pose: a body brings the upper arm to the same angle from vertical on every rig
    # (degrees outward), so the arms neither stick out nor cut into the hips.
    arm_drop, arm_extra = {}, {}
    for side, sign in (("L", 1.0), ("R", -1.0)):
        arm = arms[side]
        if arm is None:
            continue
        direction = arm.bone.tail_local - arm.bone.head_local
        rest_out = math.atan2(sign * direction.x, -direction.z)
        out = rest_out - _ARM_DROP if gait.body["arm_out"] is None else math.radians(gait.body["arm_out"])
        if params.get("arm_clear", True):   # keep the hands off this character's hips and sleeves (W-01)
            forearm = extra["forearm_fk." + side]
            elbow_base = math.radians(_ELBOW_BASE) * gait.body["elbow"] * (0.5 + gait.loose) if forearm else 0.0
            elbow_swing = _ELBOW_SWING * gait.loose * gait.swing if forearm else 0.0
            pushed = arm_clearance.extra_out(
                rig, arm, sign, rest_out, out, gait.swing, math.radians(gait.body["arm_in"]),
                forearm=forearm, elbow_base=elbow_base, elbow_swing=elbow_swing, sway=gait.sway)
            out += math.radians(pushed)
            arm_extra[side] = pushed
        out += math.radians(params.get("arm_spread", 0.0))   # Arm Spread (W-01): on top of auto clearance
        arm_drop[side] = rest_out - out
    heels = {side: extra["foot_heel_ik." + side] if roll_signs[side] else None for side in ("L", "R")}
    parts = {"bones": {"root": root, "torso": torso}, "base": base, "extra": extra, "arms": arms,
             "arm_drop": arm_drop, "heels": heels, "roll_signs": roll_signs,
             "foot_turns": any(gait.geometry[side]["tip"] is not None for side in feet) or gait.feel["toe_in"] != 0.0,
             "facing": _posed_rotation(rig, root, start), "rest": _Rest(),
             "by_name": {bone.name: bone for bone in rig.pose.bones}}
    _plan_keys(gait, parts, start, last, batch)
    _lead_in(rig, batch, start - 1)
    rest_values = unkeyed_values(rig, _channels(batch))
    written = _write(rig, batch, start, last)
    rig[_TAG_START], rig[_TAG_END] = int(start), last
    rig[_RECORD] = json.dumps({"schema": _SCHEMA, "start": start, "end": last, "cycle_seconds": gait.cycle,
                               "fps": fps, "forward": bool(forward), "rest": rest_values, "gait": "key poses",
                               "style": gait.style, "legs": [name for name, _path, _share in legs]})
    planted = {}
    for side, foot in gait.walk_feet.items():
        spans = []
        for step in foot.steps:
            begin = step["contact"] if step["contact"] is not None else 0.0
            finish = step["off"] - gait.peel_time if step["off"] is not None else gait.duration
            begin, finish = max(begin, 0.0), min(finish, gait.duration)
            if finish > begin:
                spans.append((start + begin * fps, start + finish * fps))
        planted[side] = spans
    keys_per_frame = written.keys / max(1, len(batch.channels)) / max(1, last - start)
    return {"start": start, "end": last, "cycle": cycle, "cycle_seconds": gait.cycle, "stride": gait.step,
            "step_height": gait.lift, "body": params.get("body") if params.get("body") in BODIES else None,
            "style": gait.style, "travelled": gait.travelled, "arms": sorted(side for side, arm in arms.items() if arm),
            "foot_roll": roll_signs, "secondary": sorted(name for name, bone in extra.items() if bone),
            "legs_to_ik": [name for name, _path, _share in legs], "keys": written.keys,
            "set_aside": written.displaced, "planted": planted, "drop": gait.drop, "pelvis_yaw": gait.hip_yaw,
            "shortened": gait.step < gait.asked_step - 1e-9, "toe_off": gait.tip_off,
            "duration": gait.duration, "keys_per_frame": keys_per_frame, "arm_extra": arm_extra}


def _posed_rotation(rig, bone, frame):
    """The bone's own rotation at `frame` (its keys, or its pose), as a quaternion, whatever its rotation mode."""
    prop = rotation_prop(bone)
    path = bone.path_from_id(prop)
    width = 4 if prop != "rotation_euler" else 3
    values = [value_at(rig, path, index, frame) for index in range(width)]
    if prop == "rotation_euler":
        return Euler(values, bone.rotation_mode).to_quaternion()
    if prop == "rotation_quaternion":
        return Quaternion(values).normalized()
    angle, x, y, z = values
    return Quaternion(Vector((x, y, z)), angle)


def clear_walk(rig, scene=None):
    """Remove the walk's keys: what they covered comes back, unkeyed channels get their values back, the frame
    range is put back when the walk lengthened it. Returns the number of keys removed."""
    if not has_walk(rig):
        return 0
    _adopt_legacy(rig)
    record = _record(rig)
    removed = _clear_range(rig)
    _restore_frame_end(scene, record)
    for key in (_TAG_START, _TAG_END, _TAG_SWITCH, _RECORD):
        if key in rig:
            del rig[key]
    return removed


# ---------------------------------------------------------------- settings saved by older Animate versions
def legacy_cycle(value, style=None):
    """A Cycle Length an older Animate saved in frames (8-120), in seconds; None when `value` is seconds already.
    A style's own old value becomes that style's time; any other is read as frames at 30 fps."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= CYCLE_SECONDS[1]:
        return None
    if style in LEGACY_STYLE_FRAMES and abs(value - LEGACY_STYLE_FRAMES[style]) < 1e-6:
        return STYLES[style]["cycle"]
    return min(max(timebase.legacy_seconds(value), CYCLE_SECONDS[0]), CYCLE_SECONDS[1])


def _editable(rig):
    return rig.library is None and getattr(rig, "is_editable", True)


def upgrade_panel(scene, timings):
    """Panel values an older Animate saved in frames (Blender keeps them aside: the property is a number of seconds
    now), as seconds. `timings` = [(scene property, style property or None, convert(value, style))]. Returns the
    values changed."""
    props = scene.bl_system_properties_get()
    if props is None:
        return 0
    changed = 0
    for name, style_name, convert in timings:
        style = getattr(scene, style_name, None) if style_name else None
        seconds = convert(props.get(name), style)
        if seconds is None:
            continue
        del props[name]
        with rig_settings.paused():   # the characters' own values are upgraded by upgrade_stored()
            setattr(scene, name, seconds)
        changed += 1
    return changed


def upgrade_stored(scene, timings):
    """The same for the values each character of `scene` keeps (rig_settings). Returns the values changed."""
    changed = 0
    for rig in character.all_rigs(scene):
        if not _editable(rig):
            continue
        stored = rig_settings.values(rig)
        for name, style_name, convert in timings:
            key = rig_settings.key_of(name)
            style = stored.get(rig_settings.key_of(style_name)) if style_name else None
            seconds = convert(stored.get(key), style)
            if seconds is not None:
                rig_settings.set(rig, key, seconds, scene=scene)
                changed += 1
    return changed


def single(value):
    """`value` as a single-precision float property gives it back (what the panel holds)."""
    import array
    return float(array.array("f", [value])[0])


def upgrade_records(scene, records):
    """Settings an older Animate recorded with a result (results.RECORD) in frames, as seconds: results.changed()
    compares them with the panel's seconds, so a walk made before S1-30 lit a false red Update Walk as soon as the
    file opened (review fix; a press then re-made the walk at the playhead). records = [(feature, settings key,
    convert(value, style), shape(seconds))]: the style is the one the result was made with, shape() gives the number
    as results.settings() records it (rounded, or as the panel's single-precision float). Returns the values
    changed."""
    from setup_wizard.kyoushvi import results
    changed = 0
    for rig in character.all_rigs(scene):
        if not _editable(rig):
            continue
        for feature, key, convert, shape in records:
            entry = results.record(rig, feature)
            made = entry.get("settings") if isinstance(entry, dict) else None
            if not isinstance(made, dict) or key not in made:
                continue
            seconds = convert(made[key], made.get("style"))
            if seconds is None:
                continue
            made = dict(made, **{key: shape(float(seconds))})
            results.remember(rig, feature, dict(entry, settings=made))
            changed += 1
    return changed


def add_timing_steps(prefix, timings, what, records=()):
    """Upgrade steps for settings that are seconds now (migrate.py): the panel's own values before the characters
    adopt them ("settings" step), the characters' values after it (it may seed them from old records), and the
    same settings recorded with each result (`records`, see upgrade_records)."""
    from setup_wizard.kyoushvi import migrate

    def counted(count):
        return "%d value%s" % (count, "" if count == 1 else "s")

    panel = migrate.add_step(prefix + " in seconds (panel)", lambda scene, _fresh: upgrade_panel(scene, timings),
                             lambda count: "%s in seconds (%s)" % (what, counted(count)), scene=True)
    names = [step.name for step in migrate.STEPS]
    if "settings" in names and names.index(panel.name) > names.index("settings"):
        migrate.STEPS.remove(panel)
        migrate.STEPS.insert(names.index("settings"), panel)
    # Each step says what it changed in its own words: the one Activity line no longer repeats itself (review fix).
    migrate.add_step(prefix + " in seconds", lambda scene, _fresh: upgrade_stored(scene, timings),
                     lambda count: "%s each character keeps, in seconds (%s)" % (what, counted(count)), scene=True)
    names = [panel.name, prefix + " in seconds"]
    if records:
        migrate.add_step(prefix + " in seconds (made)", lambda scene, _fresh: upgrade_records(scene, records),
                         lambda count: "%s recorded with %s, in seconds" % (
                             what, "a result" if count == 1 else "%d results" % count), scene=True)
        names.append(prefix + " in seconds (made)")
    return tuple(names)


def remove_timing_steps(names):
    from setup_wizard.kyoushvi import migrate
    for name in names:
        migrate.remove_step(name)


# migrate registers after every part and upgrades a file that is already open then, so these steps run for it too.
_TIMINGS = [("ky_walk_cycle", "ky_walk_style", legacy_cycle)]
_STEPS = []
_KEEP_STEP = "walk sliders of Animate 0.9"


def keep_old_sliders(scene, _fresh=None):
    """migrate step (Q-01, review item C3): Stride, Bounce and Foot Roll have new defaults. A file whose panel never
    stored them reads the new values, so the walk it made with the old ones would light a false red Update Walk.
    For the character the panel shows (or the only one with a walk), each such slider is set back to the value its
    walk was made with when that was the old default. Idempotent: the slider is stored afterwards. Returns the
    sliders set."""
    from setup_wizard.kyoushvi import results
    props = scene.bl_system_properties_get()
    if props is None:
        return 0
    rig = rig_settings.shown(scene)
    if rig is None:
        walkers = [r for r in character.all_rigs(scene) if results.record(r, "walk")]
        rig = walkers[0] if len(walkers) == 1 else None
    if rig is None or not _editable(rig):
        return 0
    entry = results.record(rig, "walk")
    made = entry.get("settings") if isinstance(entry, dict) else None
    if not isinstance(made, dict):
        return 0
    changed = 0
    for name, old in OLD_DEFAULTS.items():
        key = name[len("ky_walk_"):]
        if props.get(name) is not None or key not in made or abs(float(made[key]) - old) > 1e-4:
            continue
        setattr(scene, name, old)   # a proxy: the shown character stores it too
        changed += 1
    return changed


# ---------------------------------------------------------------- Blender glue
def params_from_scene(scene):
    return {"stride": scene.ky_walk_stride, "step_height": scene.ky_walk_step_height,
            "bounce": scene.ky_walk_bounce, "hip_sway": scene.ky_walk_hip_sway,
            "arm_swing": scene.ky_walk_arm_swing, "cycle": scene.ky_walk_cycle,
            "looseness": scene.ky_walk_looseness, "foot_roll": scene.ky_walk_foot_roll, "body": scene.ky_walk_body,
            "style": scene.ky_walk_style, "arm_spread": scene.ky_walk_arm_spread, "arm_clear": scene.ky_walk_arm_clear}


def _apply_style(scene, _context=None):
    style = STYLES[scene.ky_walk_style]
    scene.ky_walk_stride = style["stride"]
    scene.ky_walk_step_height = style["step_height"]
    scene.ky_walk_bounce = style["bounce"]
    scene.ky_walk_hip_sway = style["hip_sway"]
    scene.ky_walk_arm_swing = style["arm_swing"]
    scene.ky_walk_cycle = style["cycle"]
    scene.ky_walk_looseness = style["looseness"]
    scene.ky_walk_foot_roll = style["foot_roll"]


def cycle_note(scene):
    """'1.08 s · 33 frames · 111 steps/min': what Cycle Length means at the scene's frame rate."""
    seconds = scene.ky_walk_cycle * BODIES.get(scene.ky_walk_body, NEUTRAL_BODY)["cycle"]
    return "%s · %d steps/min" % (timebase.describe(seconds, scene), round(120.0 / seconds))


def draw_cycle(layout, context):
    """Cycle Length with what it means at this frame rate under it (for the Walk's More box)."""
    scene = context.scene
    column = layout.column(align=True)
    column.prop(scene, "ky_walk_cycle", slider=True)
    column.label(text=cycle_note(scene), icon="TIME")


class KYOUSHVI_OT_MakeWalkCycle(character.RigOperator, Operator):
    bl_idname = "kyoushvi.make_walk_cycle"
    bl_label = "Make Walk"
    bl_description = (
        "Write a walk onto the character's rig as ordinary keyframes, starting at the current frame. Change the "
        "sliders and click again to replace it. Your own keys in those frames are set aside and come back with "
        "Clear. The arms swing in FK and the legs walk in IK during the walk only"
    )
    bl_options = {"REGISTER", "UNDO"}

    @registry.after_make(registry.WALK)
    @character.transaction
    def execute(self, context):
        rig = find_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        missing = missing_controls(rig)
        if missing:
            self.report({"ERROR"}, "This rig lacks the controls a walk needs: " + ", ".join(missing))
            return {"CANCELLED"}
        scene = context.scene
        params = params_from_scene(scene)
        _restore_frame_end(scene, _record(rig))   # an Update measures the frame range from what it was
        facts = make_walk(rig, scene.frame_current, params, forward=scene.ky_walk_mode == "FORWARD",
                          cycles=scene.ky_walk_cycles, rate=scene)
        last = last_frame(facts["end"])
        if scene.frame_end < last:
            record = _record(rig)
            record["frame_end"] = [scene.frame_end, last]
            rig[_RECORD] = json.dumps(record)
            scene.frame_end = last
        from setup_wizard.kyoushvi import chest_bounce
        note = chest_bounce.after(context, rig, facts["start"], facts["end"], male=params["body"] == "MALE")
        legs = " Legs held in IK for the walk (they were FK)." if facts["legs_to_ik"] else ""
        short = (" Steps shortened to %.2f of the hip height so the legs keep a soft knee."
                 % (facts["stride"] / max(rig.pose.bones["torso"].bone.head_local.z, 1e-6))
                 if facts["shortened"] else "")
        self.report({"INFO"}, "Walk written on frames %d-%d (%s per cycle)%s%s%s" % (
            facts["start"], last, timebase.describe(facts["cycle_seconds"], scene), note, legs, short))
        return {"FINISHED"}


class KYOUSHVI_OT_ClearWalk(character.RigOperator, Operator):
    bl_idname = "kyoushvi.clear_walk"
    bl_label = "Clear Walk"
    bl_description = ("Delete the walk's keyframes. Keys of your own it covered come back, and the controls it "
                      "moved go back to where they were before the walk")
    bl_options = {"REGISTER", "UNDO"}

    @registry.after_clear(registry.WALK)
    @character.transaction
    def execute(self, context):
        rig = find_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        if not has_walk(rig):
            self.report({"WARNING"}, "This character has no walk to clear")
            return {"CANCELLED"}
        if _TAG_START in rig:
            from setup_wizard.kyoushvi import chest_bounce
            chest_bounce.clear_range(rig, rig[_TAG_START], rig[_TAG_END])
        removed = clear_walk(rig, context.scene)
        context.scene.frame_set(context.scene.frame_current)
        self.report({"INFO"}, "Walk cleared (%d keyframes)" % removed)
        return {"FINISHED"}


_SCENE_PROPERTIES = {
    "ky_walk_body": bpy.props.EnumProperty(
        name="Body", default="FEMALE", description="Walk like a woman or like a man (on top of the style)",
        items=[("FEMALE", "Female", "Feet near one line, swaying hips, level shoulders, arms close with relaxed "
                                    "wrists, lighter quicker steps"),
               ("MALE", "Male", "Wider stance, steadier hips, more shoulder turn, longer heavier steps")]),
    "ky_walk_style": bpy.props.EnumProperty(
        name="Style", default="CASUAL", update=_apply_style,
        description="Starting point for the sliders",
        items=[("CASUAL", "Casual", "Relaxed everyday walk"), ("HAPPY", "Happy", "Bouncy, wide arm swing"),
               ("TIRED", "Tired", "Slow, short steps, little arm movement"),
               ("CUTE", "Cute", "Small quick steps with a lot of hip sway")]),
    "ky_walk_mode": bpy.props.EnumProperty(
        name="Mode", default="IN_PLACE",
        description="Walk on the spot, or travel forward",
        items=[("IN_PLACE", "In Place", "The character walks on the spot (for a moving camera or background)"),
               ("FORWARD", "Forward", "The character travels the way it faces; the feet do not slide")]),
    "ky_walk_cycles": bpy.props.IntProperty(
        name="Cycles", default=4, min=1, max=64, description="How many times the two-step cycle repeats"),
    "ky_walk_stride": bpy.props.FloatProperty(
        name="Stride", default=STYLES["CASUAL"]["stride"], min=0.05, max=1.2,
        description="Step length, as a share of the hip height"),
    "ky_walk_step_height": bpy.props.FloatProperty(
        name="Step Height", default=0.10, min=0.0, max=0.5,
        description="How high the foot lifts, as a share of the hip height"),
    "ky_walk_bounce": bpy.props.FloatProperty(
        name="Bounce", default=STYLES["CASUAL"]["bounce"], min=0.0, max=0.15,
        description="How much the body moves up and down, as a share of the hip height"),
    "ky_walk_hip_sway": bpy.props.FloatProperty(
        name="Hip Sway", default=0.02, min=0.0, max=0.15, description="How much the body shifts from side to side"),
    "ky_walk_arm_swing": bpy.props.FloatProperty(
        name="Arm Swing", default=22.0, min=0.0, max=80.0, description="How far the arms swing, in degrees"),
    "ky_walk_arm_spread": bpy.props.FloatProperty(
        name="Arm Spread", default=0.0, min=-10.0, max=30.0,
        description="Holds the arms further from the body (degrees). Keep Hands off Hips already adds what this "
                    "character needs; use this for a wider look"),
    "ky_walk_arm_clear": bpy.props.BoolProperty(
        name="Keep Hands off Hips", default=True,
        description="Measures this character's hips, sleeves and hands and holds the arms just far enough out that "
                    "the swinging hands do not cut into the hips"),
    "ky_walk_looseness": bpy.props.FloatProperty(
        name="Looseness", default=0.6, min=0.0, max=1.5,
        description="How much the shoulders, elbows, wrists, chest and head move along. 0 is stiff, 1 is relaxed"),
    "ky_walk_foot_roll": bpy.props.FloatProperty(
        name="Foot Roll", default=STYLES["CASUAL"]["foot_roll"], min=0.0, max=45.0,
        description="How far the toes point up when the heel touches down, in degrees (the foot then rolls flat "
                    "and later peels off its toes)"),
    "ky_walk_cycle": bpy.props.FloatProperty(
        name="Cycle Length", default=STYLES["CASUAL"]["cycle"], min=CYCLE_SECONDS[0], max=CYCLE_SECONDS[1],
        unit="TIME_ABSOLUTE", precision=2, step=1,
        description="Seconds for two steps, the same at any frame rate. Less time = faster walk"),
}


_CLASSES = (KYOUSHVI_OT_MakeWalkCycle, KYOUSHVI_OT_ClearWalk)


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    _STEPS[:] = add_timing_steps("walk Cycle Length", _TIMINGS, "the walk's Cycle Length",
                                 records=[("walk", "cycle", legacy_cycle, lambda seconds: round(seconds, 4))])
    from setup_wizard.kyoushvi import migrate
    migrate.add_step(_KEEP_STEP, keep_old_sliders,
                     lambda count: "walk slider%s kept as the walk was made (%d)" % ("" if count == 1 else "s", count),
                     scene=True)
    _STEPS.append(_KEEP_STEP)


def unregister():
    remove_timing_steps(_STEPS)
    _STEPS.clear()
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
