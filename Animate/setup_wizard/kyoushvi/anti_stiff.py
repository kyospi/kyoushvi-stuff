# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Anti-stiff tools: an idle with life and one-click overlap for bone chains.

Idle makes a standing character look alive (Q-03, audit MOTION-10, PRODUCT-08). It stands in contrapposto: the
hips tilt 4-6 degrees up on the standing leg and the shoulders tilt the other way, and every 4-8 s (seeded) the
weight moves over to the other leg, the pelvis travelling sideways about 2.6 % of the hip height (2.6 cm on a 1 m
hip). The breath is asymmetric (in 40 %, out 60 %) and no two breaths are quite the same length or depth. The head
picks a new look target every 2-5 s, starting at a blink (the character's own blink keys when it has them, else the
blink times Magic uses, so Magic's blinks line up), and the fingers curl a little, slowly (at most 6 degrees). The
same character with the same settings always gets the same idle; nothing repeats within 8 s. Spec:
docs/kyoushvi/specs/Q-03.md.

Idle is a layer (S1-30, audit MOTION-01, -03, -07, RELIABILITY-02, -04, UX-02): its keys live in their own action
on the NLA track "Animate Idle" (blend Combine), on top of which the rig's own animation plays, the way Dance is
layered. Make and Update never touch the rig's own keys (a walk, a head turn, lipsync and the slider keys stay), and
Clear removes the track. A control the user posed without keying it is keyed once in the rig's action (owned by
"idle" in the key ledger), so the layer does not override it; Clear takes those keys out and gives every control its
value back. Breath Length and Overlap Delay are seconds, the same at any frame rate. Spec: docs/kyoushvi/specs/S1-30.md.

One breathing per character (D-4): Magic's "Breathing & Micro-motion" is this same layer, made with the "micro"
style (breath, small looks and finger noise, no weight transfers: the animation moves the body) and owned by Magic
(the record's "owner" is "magic", the track is Magic's own "Animate Magic", its pose keys belong to the ledger
feature "magic.breathing"). Make Idle on a character with Magic's breathing takes over (magic.breathing_absorbed:
Magic's layer comes out, Magic's record says the Idle breathes now, and Undo Magic leaves the Idle alone); Magic on
a character with an Idle keeps the Idle's breath. Clear Idle never removes Magic's layer.

A finger posed by hand without keys keeps its pose: the layer leaves it out (keying it in the rig's action would
be a key on a finger, which the Idle does not own; layering over it would snap it to rest).
"""
import json
import math
import random
import re

import bpy
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Quaternion, Vector

from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import character, keyops, registry, timebase
from setup_wizard.kyoushvi import walk_generator as walk
from setup_wizard.kyoushvi.anim_utils import action_fcurves

FEATURE = "idle"                 # the idle's name in the key ledger (keyops)
TRACK = "Animate Idle"           # its NLA track; "Animate" tracks are Animate's own layers
_STRIP = "Idle"
_RECORD = "ky_idle_layer"        # on the rig (JSON): blend before, frames, owner, what Clear gives back
_SIDE_AXIS = Vector((1.0, 0.0, 0.0))
_FRONT_AXIS = Vector((0.0, 1.0, 0.0))
_UP_AXIS = Vector((0.0, 0.0, 1.0))
OWNERS = ("idle", "magic")       # who made the layer: Make Idle, or Magic's Breathing (D-4)
STYLES = ("stand", "micro")      # a standing idle with weight transfers, or breath and micro-motion only
KEY_SECONDS = 0.1                # one key every 0.1 s inside the layer (dense inside the layer, D-5)
STEP_FRAMES = 40                 # layer frames worked out per step of Magic's job (layer_steps)
STEP_CURVES = 30                 # layer curves written per step
# Degrees / shares of the hip height at intensity 1.
_CHEST_PITCH = 1.6
_SHOULDER_LIFT = 1.2
_HEAD_COUNTER = 0.7     # share of the chest's pitch the head turns back
_BOB = 0.004
INHALE_SHARE = 0.4      # of each breath (MOTION-10: in 40 %, out 60 %)
_BREATH_JITTER = 0.07   # each breath is up to 7 % longer or shorter than Breath Length (seeded)
_DEPTH_JITTER = 0.15    # and up to 15 % deeper or shallower
HIP_TILT = (4.0, 6.0)   # degrees, the standing leg's hip up (MOTION-10)
_SHOULDER_SHARE = 0.6   # the chest tilts the other way by this share of the hip tilt
_HEAD_LEVEL = 0.8       # share of the chest's tilt the head takes back (the eyes stay level)
WEIGHT_SHIFT = 0.013    # the torso over the standing leg: +-1.3 % of the hip height
FIRST_TRANSFER = (2.0, 4.5)   # seconds after the start
TRANSFER_GAP = (4.0, 8.0)     # seconds between weight transfers (MOTION-10)
TRANSFER_SECONDS = 1.2
LOOK_GAP = (2.0, 5.0)         # seconds between look targets (MOTION-10)
LOOK_SECONDS = 0.35           # a look turn takes this long, starting at a blink
LOOK_YAW = 10.0               # degrees: targets stay within +-10, and move 6-12 each time
LOOK_STEP = (6.0, 12.0)
LOOK_PITCH = 2.0
_NECK_SHARE = 0.35            # share of a look the neck takes, when the rig has one
FINGER_CURL = 2.5             # degrees: slow curl noise, within +-2 x this (6 degrees range at most, intensity 1)
_FINGER_HZ = (0.11, 0.2)
_MICRO_LOOK = 0.3             # Magic's micro style: looks this share of the standing idle's
_FINGERS = re.compile(r"^(f_(index|middle|ring|pinky)|thumb)\.0[123]\.[LR]$")
_IDLE_TAG = "ky_idle"   # on the controls the idle moves (results.has_result reads it)
BREATH_SECONDS = (0.5, 14.0)
DEFAULT_BREATH = 4.0             # 15 breaths a minute, at rest (MOTION-03: 12-18)
DELAY_SECONDS = (0.01, 0.5)
DEFAULT_DELAY = 2 / 30.0
# Their defaults in frames before S1-30: an older file holding one gets today's default, any other old value is read
# as frames at 30 fps.
LEGACY_BREATH_FRAMES, LEGACY_DELAY_FRAMES = 90, 2


def find_rig(context):
    return pm.current_rig(context)  # one resolver for every feature (spec R2)


def idle_controls(rig):
    """The body controls an idle is recognised by (results.py, the Idle row): they carry _IDLE_TAG."""
    return {name: rig.pose.bones[name] for name in ("torso", "chest", "head", "shoulder.L", "shoulder.R")
            if name in rig.pose.bones}


def layer_bones(rig, style="stand"):
    """{name: pose bone} of every control the layer keys: the idle controls, hips and neck when there, and the
    finger controls (Rigify's f_index.01.L ... thumb.03.R). The micro style leaves the torso and hips alone."""
    names = ["torso", "hips", "chest", "neck", "head", "shoulder.L", "shoulder.R"]
    if style == "micro":
        names = [name for name in names if name not in ("torso", "hips")]
    bones = {name: rig.pose.bones[name] for name in names if name in rig.pose.bones}
    bones.update((bone.name, bone) for bone in rig.pose.bones if _FINGERS.match(bone.name))
    return bones


def _in_bone_space(bone, rig_quaternion):
    rest = bone.bone.matrix_local.to_quaternion()
    return rest.inverted() @ rig_quaternion @ rest


def _local_offset(bone, rig_vector):
    return bone.bone.matrix_local.to_3x3().inverted() @ rig_vector


# ---------------------------------------------------------------- the layer
def idle_strip(rig):
    animation = rig.animation_data
    track = animation.nla_tracks.get(TRACK) if animation else None
    return track.strips[0] if track and len(track.strips) else None


def _record(rig):
    text = rig.get(_RECORD)
    return json.loads(text) if text else {}


def owner_of(rig):
    """Who made the rig's idle layer: "idle", "magic", or "" when there is none (a record before Q-03 is "idle")."""
    record = _record(rig)
    return record.get("owner", "idle") if record else ""


def has_idle(rig):
    """Whether the rig has an Idle the user made (Make Idle). Magic's breathing layer is Magic's, not an Idle."""
    if _RECORD in rig:
        return owner_of(rig) == "idle"
    return any(bone.get(_IDLE_TAG) for bone in idle_controls(rig).values())


def other_layers(rig, mine):
    """Animate's other NLA layers on the rig (Dance, Magic): while one is there the rig's action stays Combine."""
    animation = rig.animation_data
    if animation is None:
        return []
    return [track.name for track in animation.nla_tracks if track.name.startswith("Animate") and track.name != mine]


# ---------------------------------------------------------------- what the idle does, in seconds
def _smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3.0 - 2.0 * u)


def blink_times(rig, start, end, fps):
    """Seconds after `start` of the blinks the looks start at: the rig's own blink keys (a closed eye is the slider
    above 0.5), or else the blinks Magic makes (seeded by the rig's name), so the two line up."""
    from setup_wizard.kyoushvi import magic
    curve = magic.blink_curve(rig)
    if curve is not None and any(start <= point.co.x <= end for point in curve.keyframe_points):
        found, shut = [], False
        frame = float(start)
        while frame <= end:
            closed = curve.evaluate(frame) > 0.5
            if closed and not shut:
                found.append((frame - start) / fps)
            shut = closed
            frame += 1.0
        return found
    return [(frame - start) / fps for frame in magic.blink_schedule(rig, start, end, fps)]


def _fill(times, until):
    """Looks of their own between the last look and `until` when that gap is longer than 5 s (2.5-5 s apart)."""
    last = times[-1] if times else 0.0
    gap = until - last
    if gap > LOOK_GAP[1]:
        parts = int(math.ceil(gap / LOOK_GAP[1]))
        times.extend(last + gap * index / parts for index in range(1, parts))


def look_times(blinks, duration):
    """Seconds of the look changes: at blinks, 2-5 s apart. A blink sooner than 2 s after the last look keeps the
    look; a gap longer than 5 s gets looks of its own."""
    times = []
    for at in sorted(b for b in blinks if 0.0 < b <= duration):
        if times and at - times[-1] < LOOK_GAP[0]:
            continue
        _fill(times, at)
        times.append(at)
    _fill(times, duration)
    return times


class Plan:
    """The seeded events of one idle: breaths, weight transfers, looks and finger phases, all in seconds."""

    def __init__(self, rig, duration, breath, style, blinks, fingers):
        chance = random.Random("idle:" + rig.name)
        self.breaths = []                       # (start, length, depth)
        at = 0.0
        while at <= duration + breath:
            length = breath * (1.0 + chance.uniform(-_BREATH_JITTER, _BREATH_JITTER))
            self.breaths.append((at, length, 1.0 + chance.uniform(-_DEPTH_JITTER, _DEPTH_JITTER)))
            at += length
        self.stances = []                       # (time the stance is reached, side +1 = weight on the left leg, tilt)
        self.transfers = []                     # seconds a transfer starts
        side = chance.choice((-1.0, 1.0))
        self.stances.append((0.0, side, chance.uniform(*HIP_TILT)))
        if style == "stand":
            at = chance.uniform(*FIRST_TRANSFER)
            while at < duration:
                side = -side
                self.transfers.append(at)
                self.stances.append((at + TRANSFER_SECONDS, side, chance.uniform(*HIP_TILT)))
                at += chance.uniform(*TRANSFER_GAP)
        share = 1.0 if style == "stand" else _MICRO_LOOK
        self.looks = [(0.0, 0.0, 0.0)]          # (time a look starts, yaw, pitch), degrees
        yaw = 0.0
        for at in look_times(blinks, duration):
            step = chance.uniform(*LOOK_STEP)
            sign = chance.choice((-1.0, 1.0))
            if abs(yaw + sign * step) > LOOK_YAW:
                sign = -sign
            yaw = max(-LOOK_YAW, min(LOOK_YAW, yaw + sign * step))
            self.looks.append((at, yaw * share, chance.uniform(-LOOK_PITCH, LOOK_PITCH) * share))
        self.fingers = {name: (chance.uniform(*_FINGER_HZ), chance.uniform(0.0, 2.0 * math.pi),
                               chance.uniform(0.0, 2.0 * math.pi)) for name in sorted(fingers)}

    def inhale(self, t):
        """0 breathed out, 1 (times the breath's depth) breathed in: in over 40 % of the breath, out over 60 %."""
        for begin, length, depth in self.breaths:
            if begin <= t < begin + length:
                phase = (t - begin) / length
                if phase < INHALE_SHARE:
                    return depth * (0.5 - 0.5 * math.cos(math.pi * phase / INHALE_SHARE))
                return depth * (0.5 + 0.5 * math.cos(math.pi * (phase - INHALE_SHARE) / (1.0 - INHALE_SHARE)))
        return 0.0

    def stance(self, t):
        """(weight side -1..1, hip tilt in degrees) at `t`: a transfer moves from one stance to the next."""
        side, tilt = self.stances[0][1], self.stances[0][2]
        for (_reached, before_side, before_tilt), at, (_r, after_side, after_tilt) in zip(
                self.stances, self.transfers, self.stances[1:]):
            if t < at:
                break
            u = _smooth((t - at) / TRANSFER_SECONDS)
            side = before_side + (after_side - before_side) * u
            tilt = before_tilt + (after_tilt - before_tilt) * u
        return side, tilt

    def look(self, t):
        """(yaw, pitch) in degrees at `t`."""
        yaw, pitch = 0.0, 0.0
        for (_at, before_yaw, before_pitch), (at, after_yaw, after_pitch) in zip(self.looks, self.looks[1:]):
            if t < at:
                break
            u = _smooth((t - at) / LOOK_SECONDS)
            yaw = before_yaw + (after_yaw - before_yaw) * u
            pitch = before_pitch + (after_pitch - before_pitch) * u
        return yaw, pitch

    def curl(self, name, t):
        """A finger's curl in degrees at `t` (at intensity 1): two slow waves, at most 2 x FINGER_CURL."""
        hz, first, second = self.fingers[name]
        return FINGER_CURL * (1.0 + 0.6 * math.sin(2.0 * math.pi * hz * t + first)
                              + 0.4 * math.sin(2.0 * math.pi * hz * 1.73 * t + second))


def _frames(start, end, fps):
    step = KEY_SECONDS * fps
    frames = [start + index * step for index in range(int(math.floor((end - start) / step + 1e-9)) + 1)]
    if end - frames[-1] > 2.5 * keyops.FRAME_EPS:
        frames.append(float(end))
    return frames


def _drain(steps):
    """Run a generator of steps to its end right here and return its value (make_idle, scripts)."""
    while True:
        try:
            next(steps)
        except StopIteration as stop:
            return stop.value


def _samples(bones, plan, frames, start, fps, intensity, height):
    """{(bone name, property): [(frame, values)]} of the layer: offsets from rest, each rotation in the bone's own
    mode. A generator: one yield every STEP_FRAMES frames (Magic's job runs it a little at a time)."""
    out = {}

    def add(bone, prop, frame, values):
        out.setdefault((bone.name, prop), []).append((frame, values))

    def rotate(name, frame, quaternion, local=False):
        bone = bones.get(name)
        if bone is None:
            return
        prop = walk.rotation_prop(bone)
        previous = out.get((bone.name, prop), [(None, None)])[-1][1] if prop == "rotation_euler" else None
        rotation = quaternion if local else _in_bone_space(bone, quaternion)
        add(bone, prop, frame, walk.rotation_values(bone, rotation, previous))

    for count, frame in enumerate(frames, 1):
        if count % STEP_FRAMES == 0:
            yield
        t = (frame - start) / fps
        inhale = plan.inhale(t)
        side, tilt = plan.stance(t)
        yaw, look_pitch = plan.look(t)
        pitch = math.radians(_CHEST_PITCH) * intensity * inhale
        hip_roll = -math.radians(tilt) * side * intensity if "hips" in bones else 0.0
        chest_roll = math.radians(tilt) * side * intensity * _SHOULDER_SHARE if "torso" in bones else 0.0
        if "hips" in bones:
            rotate("hips", frame, Quaternion(_FRONT_AXIS, hip_roll))
        rotate("chest", frame, Quaternion(_FRONT_AXIS, chest_roll) @ Quaternion(_SIDE_AXIS, pitch))
        head_share = 1.0 - _NECK_SHARE if "neck" in bones else 1.0
        look = (Quaternion(_UP_AXIS, math.radians(yaw) * intensity)
                @ Quaternion(_SIDE_AXIS, math.radians(look_pitch) * intensity))
        if "neck" in bones:
            rotate("neck", frame, Quaternion((1.0, 0.0, 0.0, 0.0)).slerp(look, _NECK_SHARE))
        rotate("head", frame, Quaternion((1.0, 0.0, 0.0, 0.0)).slerp(look, head_share)
               @ Quaternion(_SIDE_AXIS, -pitch * _HEAD_COUNTER) @ Quaternion(_FRONT_AXIS, -chest_roll * _HEAD_LEVEL))
        for name, sign in (("shoulder.L", -1.0), ("shoulder.R", 1.0)):
            lift = math.radians(_SHOULDER_LIFT) * intensity * inhale * sign
            rotate(name, frame, Quaternion(_FRONT_AXIS, lift))
        torso = bones.get("torso")
        if torso is not None:
            offset = Vector((WEIGHT_SHIFT * height * intensity * side, 0.0, _BOB * height * intensity * inhale))
            add(torso, "location", frame, tuple(_local_offset(torso, offset)))
        for name in plan.fingers:
            rotate(name, frame, Quaternion((1.0, 0.0, 0.0), math.radians(plan.curl(name, t)) * intensity), local=True)
    return out


def _posed_by_hand(rig, bone):
    """True when a control is away from its rest pose and no key of the rig's action animates it."""
    for prop, rest in (("location", (0.0, 0.0, 0.0)),
                       (walk.rotation_prop(bone), walk.rotation_values(bone, Quaternion()))):
        path = bone.path_from_id(prop)
        if any(abs(value - resting) > 1e-6 and not walk.keyed(rig, path, index)
               for index, (value, resting) in enumerate(zip(getattr(bone, prop), rest))):
            return True
    return False


def _layer_action(rig, samples, track=TRACK):
    """A new action holding `samples` for the rig, in a slot of its own. A generator: one yield every STEP_CURVES
    curves (stopped there, the new action has no user yet and Magic's job removes it). Returns (action, slot, keys)."""
    action = bpy.data.actions.new(track + " " + rig.name)
    slot = action.slots.new(id_type="OBJECT", name=rig.name)
    bag = action.layers.new("Idle").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    keys = written = 0
    for (name, prop), rows in samples.items():
        path = rig.pose.bones[name].path_from_id(prop)
        frames = [frame for frame, _values in rows]
        for index in range(len(rows[0][1])):
            curve = bag.fcurves.new(path, index=index, group_name=name)
            keys += keyops.write_curve(curve, frames, [values[index] for _frame, values in rows])
            written += 1
            if written % STEP_CURVES == 0:
                yield
    return action, slot, keys


def _keep_posed(rig, controls, start, feature=FEATURE):
    """A control posed by hand but not keyed would be replaced by the layered result: key that pose once in the rig's
    own action, owned by `feature` (Clear takes it out again). Returns the keys written."""
    writer = keyops.Writer(rig, feature)
    count = 0
    for bone in controls:
        for prop, rest in (("location", (0.0, 0.0, 0.0)),
                           (walk.rotation_prop(bone), walk.rotation_values(bone, Quaternion()))):
            path = bone.path_from_id(prop)
            values = tuple(getattr(bone, prop))
            for index, (value, resting) in enumerate(zip(values, rest)):
                if abs(value - resting) > 1e-6 and not walk.keyed(rig, path, index):
                    writer.keys(path, index, [start], [value], group=bone.name)
                    count += 1
    if count:
        writer.commit()
    return count


def make_layer(rig, start, end, *, fps, intensity, breath, owner="idle", feature=FEATURE, style="stand",
               blend=None, track=TRACK):
    """Write the layer over [start, end] on the NLA track `track` (nothing of it may be on the rig: see make_idle).
    Returns facts."""
    return _drain(layer_steps(rig, start, end, fps=fps, intensity=intensity, breath=breath, owner=owner,
                              feature=feature, style=style, blend=blend, track=track))


def layer_steps(rig, start, end, *, fps, intensity, breath, owner="idle", feature=FEATURE, style="stand",
                blend=None, track=TRACK):
    """make_layer() as job steps (`yield from` it; plain yields): the layer is worked out a few frames at a time and
    its action filled a few curves at a time; the rig changes only after the last yield (pose keys, NLA track, blend,
    record), so stopping at a yield leaves the rig as it was (the new action has no user). Returns facts."""
    breath = min(max(float(breath), BREATH_SECONDS[0]), BREATH_SECONDS[1])
    bones = layer_bones(rig, style)
    left_alone = sorted(name for name, bone in bones.items() if _FINGERS.match(name) and _posed_by_hand(rig, bone))
    for name in left_alone:
        del bones[name]
    torso = bones.get("torso")
    height = torso.bone.head_local.z if torso else 1.0
    duration = (end - start) / fps
    plan = Plan(rig, duration, breath, style, blink_times(rig, start, end, fps),
                [name for name in bones if _FINGERS.match(name)])
    samples = yield from _samples(bones, plan, _frames(start, end, fps), start, fps, intensity, height)
    action, slot, keys = yield from _layer_action(rig, samples, track)
    channels = [(rig.pose.bones[name].path_from_id(prop), index)
                for (name, prop), rows in samples.items() for index in range(len(rows[0][1]))]
    rest = walk.unkeyed_values(rig, channels)
    if rig.animation_data is None:
        rig.animation_data_create()
    animation = rig.animation_data
    blend = blend if blend is not None else walk.user_blend(rig)
    kept = _keep_posed(rig, bones.values(), start, feature)
    name = track
    track = animation.nla_tracks.new()
    track.name = name
    strip = track.strips.new(_STRIP, int(math.floor(start)), action)
    strip.action_slot = slot
    strip.action_frame_start = strip.frame_start    # play the action's own frame numbers, 1:1
    strip.blend_type = "COMBINE"
    strip.extrapolation = "NOTHING"
    animation.action_blend_type = "COMBINE"   # the rig's own action is added on top of the idle layer
    if owner == "idle":
        for bone in idle_controls(rig).values():
            bone[_IDLE_TAG] = True
    rig[_RECORD] = json.dumps({"blend": blend, "start": start, "end": end, "breath": breath, "fps": fps,
                               "intensity": intensity, "rest": rest, "kept": kept, "owner": owner,
                               "feature": feature, "style": style, "layer": action.name, "track": name,
                               "version": 2})
    return {"breaths": (end - start) / fps / breath, "breath_length": breath, "breath_frames": breath * fps,
            "controls": sorted(bones), "keys": keys, "kept_keys": kept, "layer": action.name, "track": name,
            "transfers": list(plan.transfers), "looks": [at for at, _yaw, _pitch in plan.looks[1:]],
            "style": style, "left_alone": left_alone}


def make_idle(rig, start, end, intensity=1.0, breath=DEFAULT_BREATH, rate=None):
    """Write the idle over [start, end] as its own layer. `breath` is seconds for one breath in and out; `rate` the
    frame rate (a Scene or a number; default: the context's scene). A layer Magic's Breathing made is taken over
    (Magic is told, so Undo Magic leaves this Idle alone). Returns facts about what was written."""
    scene = rate if hasattr(rate, "render") else bpy.context.scene
    fps = timebase.fps(rate if rate is not None else scene)
    if end <= start:
        raise ValueError("An idle needs a frame range of at least 2 frames (got %s-%s)" % (start, end))
    from setup_wizard.kyoushvi import magic
    blend = walk.user_blend(rig)       # before Magic's layer comes out: with it the record names the blend before
    if not magic.breathing_absorbed(rig):   # Magic's breathing out, Magic told: one breathing per character
        blend = None
    clear_idle(rig, scene)
    return make_layer(rig, start, end, fps=fps, intensity=intensity, breath=breath, blend=blend)


def make_breathing(rig, start, end, *, fps, intensity, breath, track):
    """Magic's Breathing & Micro-motion (D-4): the idle layer in the micro style, owned by Magic, on the NLA track
    `track`. Raises ValueError when the rig already has an Idle (one breathing per character). Returns facts."""
    return _drain(breathing_steps(rig, start, end, fps=fps, intensity=intensity, breath=breath, track=track))


def breathing_steps(rig, start, end, *, fps, intensity, breath, track, retire=None):
    """make_breathing() as job steps (`yield from` it, inside Magic's job). Raises ValueError before any step when
    the rig already has an Idle. retire: Magic's job passes its _Retired, so a breathing layer of Magic's that its
    record lost (an orphan) is only muted until the job's last step and Esc brings it back (LOW 3, 26 Nov review)."""
    if has_idle(rig):
        raise ValueError("the character's Idle already breathes")
    if owner_of(rig) == "magic":
        remove_magic_layer(rig, retire=retire)
    facts = yield from layer_steps(rig, start, end, fps=fps, intensity=intensity, breath=breath, owner="magic",
                                   feature="magic.breathing", style="micro", track=track)
    return facts


def remove_magic_layer(rig, layer=None, retire=None):
    """Take Magic's breathing layer out (only when the layer is Magic's, and is `layer` when given): the track, the
    pose keys it kept, the unkeyed values from before it. The blend type is Magic's to settle. retire: Magic's job
    passes a callable(track, layer names) that mutes the track until the job's last step instead of deleting it.
    Returns True when something was taken out."""
    record = _record(rig)
    if not record or record.get("owner") != "magic" or (layer and record.get("layer") not in (None, layer)):
        return False
    _remove_layer(rig, record.get("track", TRACK), retire, {record["layer"]} if record.get("layer") else None)
    keyops.clear_owned(rig, record.get("feature", "magic.breathing"))
    walk.restore_unkeyed(rig, record.get("rest"))
    del rig[_RECORD]
    return True


def _remove_layer(rig, name=TRACK, retire=None, layers=None):
    """Remove the layer's NLA track(s) called `name` and their actions when nothing else uses them (only the actions
    named in `layers`, when given). retire(track, layers): called instead of removing (Magic's job). Returns keys
    removed."""
    animation = rig.animation_data
    if animation is None:
        return 0
    removed = 0
    for track in [t for t in animation.nla_tracks if t.name == name]:
        actions = [strip.action for strip in track.strips if strip.action is not None]
        for action in actions:
            removed += sum(len(curve.keyframe_points) for layer in action.layers for action_strip in layer.strips
                           for bag in action_strip.channelbags for curve in bag.fcurves)
        if retire is not None:
            retire(track, layers)
            continue
        animation.nla_tracks.remove(track)
        for action in actions:
            if action.users == 0 and (layers is None or action.name in layers):
                bpy.data.actions.remove(action)
    return removed


def _legacy_range(rig, scene):
    from setup_wizard.kyoushvi import results
    span = results.frame_range(rig, results.IDLE)
    if span is None and scene is not None:
        span = (scene.frame_start, scene.frame_end)
    return span


def _clear_legacy(rig, scene):
    """An idle made before S1-30 wrote into the rig's own action. Its keys on the idle controls' transform channels
    in its frames go (only those: slider and other keys stay), and the controls rest as the old Clear left them."""
    controls = [bone for bone in idle_controls(rig).values() if bone.get(_IDLE_TAG)]
    span = _legacy_range(rig, scene)
    test = keyops.transform_matcher(controls)
    removed = 0
    for curve in action_fcurves(rig):
        if test(curve.data_path) and span is not None:
            removed += keyops.remove_keys(curve, frame_range=(span[0] - 1e-3, span[1] + 1e-3))
    for bone in controls:
        channels = [(prop, index) for prop in ("location", walk.rotation_prop(bone))
                    for index in range(len(getattr(bone, prop)))]
        if not any(walk.keyed(rig, bone.path_from_id(prop), index) for prop, index in channels):
            bone.location = (0.0, 0.0, 0.0)
            walk.set_rotation(bone, Quaternion())
        del bone[_IDLE_TAG]
    return removed


def clear_idle(rig, scene=None):
    """Remove the Idle: its layer, the keys it kept the pose with, and give the controls their values back. Magic's
    breathing layer is not an Idle and stays (Undo Magic takes it out). Returns the number of keys removed."""
    record = _record(rig)
    if not record:
        return _clear_legacy(rig, scene) if has_idle(rig) else 0
    if record.get("owner", "idle") != "idle":
        return 0
    removed = _remove_layer(rig, record.get("track", TRACK))
    removed += keyops.clear_owned(rig, record.get("feature", FEATURE)).removed
    walk.restore_unkeyed(rig, record.get("rest"))
    animation = rig.animation_data
    if animation is not None and not other_layers(rig, TRACK):
        animation.action_blend_type = record.get("blend", "REPLACE")
    for bone in idle_controls(rig).values():
        if _IDLE_TAG in bone:
            del bone[_IDLE_TAG]
    del rig[_RECORD]
    return removed


def idle_range(rig, scene=None):
    """(start, end) of the Idle on the rig, or None (also for Magic's breathing layer)."""
    record = _record(rig)
    if record:
        if record.get("owner", "idle") != "idle":
            return None
        return int(math.floor(record["start"])), int(math.ceil(record["end"]))
    return _legacy_range(rig, scene) if has_idle(rig) else None


def overlap_selected(rig, bones, delay):
    """Shift each selected bone's keyframes later by `delay` frames per level of depth. Returns a count."""
    selected = {bone.name for bone in bones}
    shifted = 0
    for bone in bones:
        depth, parent = 0, bone.parent
        while parent is not None:
            if parent.name in selected:
                depth += 1
            parent = parent.parent
        if depth == 0:
            continue
        prefix = bone.path_from_id()
        for curve in action_fcurves(rig):
            if not (curve.data_path == prefix or curve.data_path.startswith(prefix + ".")):
                continue
            for point in curve.keyframe_points:
                point.co.x += delay * depth
                point.handle_left.x += delay * depth
                point.handle_right.x += delay * depth
            curve.update()
            shifted += 1
    return shifted


def delay_frames(scene):
    """Overlap Delay (seconds) in whole frames at the scene's frame rate, at least 1: keys stay on frames."""
    return timebase.frame_count(scene.ky_overlap_delay, scene, minimum=1)


# ---------------------------------------------------------------- settings saved by older Animate versions
def legacy_breath(value, _style=None):
    """A Breath Length an older Animate saved in frames (20-400), in seconds; None when it is seconds already."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= BREATH_SECONDS[1]:
        return None
    if abs(value - LEGACY_BREATH_FRAMES) < 1e-6:
        return DEFAULT_BREATH
    return min(max(timebase.legacy_seconds(value), BREATH_SECONDS[0]), BREATH_SECONDS[1])


def legacy_delay(value, _style=None):
    """An Overlap Delay an older Animate saved in frames (1-20), in seconds; None when it is seconds already."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= DELAY_SECONDS[1]:
        return None
    if abs(value - LEGACY_DELAY_FRAMES) < 1e-6:
        return DEFAULT_DELAY
    return min(max(timebase.legacy_seconds(value), DELAY_SECONDS[0]), DELAY_SECONDS[1])


_TIMINGS = [("ky_idle_breath", None, legacy_breath), ("ky_overlap_delay", None, legacy_delay)]
_STEPS = []


def breath_note(scene):
    """'4 s · 120 frames · 15 breaths/min' at the scene's frame rate."""
    return "%s · %d breaths/min" % (timebase.describe(scene.ky_idle_breath, scene), round(60.0 / scene.ky_idle_breath))


def draw_breath(layout, context):
    """Breath Length with what it means at this frame rate under it (for the Idle row of Motion)."""
    scene = context.scene
    column = layout.column(align=True)
    column.prop(scene, "ky_idle_breath")
    column.label(text=breath_note(scene), icon="TIME")


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_OT_MakeIdle(character.RigOperator, Operator):
    bl_idname = "kyoushvi.make_idle"
    bl_label = "Make Idle"
    bl_description = (
        "Make a standing character breathe and shift its weight a little over the scene's frame range. It is a "
        "layer on top of your animation: your own keys stay as they are. Click again to replace it"
    )
    bl_options = {"REGISTER", "UNDO"}

    @registry.after_make(registry.IDLE)
    @character.transaction
    def execute(self, context):
        rig = find_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        if len(idle_controls(rig)) < 2:
            self.report({"ERROR"}, "This rig lacks the body controls an idle needs (chest, torso, head)")
            return {"CANCELLED"}
        scene = context.scene
        if scene.frame_end <= scene.frame_start:
            self.report({"WARNING"}, "The scene's frame range is a single frame: give it a few seconds first")
            return {"CANCELLED"}
        facts = make_idle(rig, scene.frame_start, scene.frame_end, scene.ky_idle_intensity, scene.ky_idle_breath,
                          rate=scene)
        from setup_wizard.kyoushvi import chest_bounce
        note = chest_bounce.after(context, rig, scene.frame_start, scene.frame_end)
        scene.frame_set(scene.frame_current)
        self.report({"INFO"}, "Idle written: one breath every %s over frames %d-%d%s" % (
            timebase.describe(facts["breath_length"], scene), scene.frame_start, scene.frame_end, note))
        return {"FINISHED"}


class KYOUSHVI_OT_ClearIdle(character.RigOperator, Operator):
    bl_idname = "kyoushvi.clear_idle"
    bl_label = "Clear Idle"
    bl_description = ("Remove the idle layer. Your own animation is left as it was, and the body controls go back "
                      "to where they were before the idle")
    bl_options = {"REGISTER", "UNDO"}

    @registry.after_clear(registry.IDLE)
    @character.transaction
    def execute(self, context):
        rig = find_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        if not has_idle(rig):
            self.report({"WARNING"}, "This character has no idle to clear")
            return {"CANCELLED"}
        span = idle_range(rig, context.scene)
        if span is not None:
            from setup_wizard.kyoushvi import chest_bounce
            chest_bounce.clear_range(rig, span[0], span[1])
        removed = clear_idle(rig, context.scene)
        context.scene.frame_set(context.scene.frame_current)
        self.report({"INFO"}, "Idle removed (%d keyframes)" % removed)
        return {"FINISHED"}


class KYOUSHVI_OT_OverlapSelected(Operator):
    bl_idname = "kyoushvi.overlap_selected"
    bl_label = "Overlap Selected"
    bl_description = (
        "Delay the keyframes of the selected bones the further down the chain they are, so the "
        "end follows the start instead of everything moving at once. Select a parent bone and "
        "its children in Pose Mode first"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        rig = context.view_layer.objects.active
        bones = list(context.selected_pose_bones or []) if rig and rig.type == "ARMATURE" else []
        if len(bones) < 2:
            self.report({"WARNING"}, "In Pose Mode, select a bone and at least one of its children")
            return {"CANCELLED"}
        frames = delay_frames(context.scene)
        shifted = overlap_selected(rig, bones, frames)
        if not shifted:
            self.report({"WARNING"}, "Nothing to delay: the selected child bones have no keyframes")
            return {"CANCELLED"}
        self.report({"INFO"}, "Keyframes delayed by %d frame%s per bone on %d channel(s)" % (
            frames, "" if frames == 1 else "s", shifted))
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_MakeIdle, KYOUSHVI_OT_ClearIdle, KYOUSHVI_OT_OverlapSelected)
_SCENE_PROPERTIES = {
    "ky_idle_intensity": bpy.props.FloatProperty(
        name="Intensity", default=1.0, min=0.0, max=4.0, description="How strongly the character breathes and shifts"),
    "ky_idle_breath": bpy.props.FloatProperty(
        name="Breath Length", default=DEFAULT_BREATH, min=BREATH_SECONDS[0], max=BREATH_SECONDS[1],
        unit="TIME_ABSOLUTE", precision=2, step=10,
        description="Seconds for one breath in and out, the same at any frame rate (4 s is 15 breaths a minute)"),
    "ky_overlap_delay": bpy.props.FloatProperty(
        name="Delay", default=DEFAULT_DELAY, min=DELAY_SECONDS[0], max=DELAY_SECONDS[1], unit="TIME_ABSOLUTE",
        precision=3, step=1,
        description="Seconds each bone lags behind its parent, rounded to whole frames (at least one)"),
}


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    _STEPS[:] = walk.add_timing_steps("Idle Breath Length and Overlap Delay", _TIMINGS,
                                      "the Idle's Breath Length and the Overlap Delay",
                                      records=[("idle", "breath", legacy_breath, walk.single)])


def unregister():
    walk.remove_timing_steps(_STEPS)
    _STEPS.clear()
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
