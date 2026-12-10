# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Magic: one click makes a finished but stiff animation look alive (F2.9), and never destroys work (S1-40).

It applies the animation principles a stiff animation usually lacks, each one switchable:
- Overlap (follow-through, Q-04, audit MOTION-11, MOTION-V4): the pose Blender evaluates (IK and FK arms alike) is
  followed by a damped spring: neck and head trail the chest, upper arm, forearm and hand trail the shoulder, about
  1/30 s per level at Strength 1 (IK hands 3 levels), capped in degrees, faded out where the body holds still and
  at the end of the frame range. A chain with detailed motion (a key on every second frame or more, or Copy
  Motion's keys) follows only about an eighth as late, so copied dances keep their hits on the beat.
- Smooth Easing (slow in / slow out, Q-04): a move that runs into a stop (or turns back) at constant speed is
  retimed between its stops, so it starts and settles softly; the stops themselves stay where they are. Detailed
  motion keeps its own timing; feet and root are left alone so contacts do not slide.
  Overlap and easing never move or change a key of the user: both are one layer of deltas on the NLA track
  "Animate Magic Motion" (Combine), limited to the frame range, made from the animation as it is when Magic runs.
- Breathing & Micro-motion (moving holds): the Idle's layer (anti_stiff, Q-03) in its "micro" style, owned by
  Magic, on the NLA track "Animate Magic": an uneven breath, small looks at the blinks, finger noise. One breathing
  per character (D-4): with an Idle the Idle breathes and Magic leaves breathing out; Make Idle after Magic takes
  the breathing over (breathing_absorbed).
- Hair & Cloth and Chest (secondary action): Chest Bounce (F2.8) and then the spring bake (F2.3, with body
  collision), so the hair sees the chest it collides with (Q-13 order).
- Blinks: a blink every 2.2-4.8 s (fixed random per character) on the blink face slider, unless blinks are
  already animated.

Make and Update Magic run as a job (jobs.Job, ROADMAP-10 S1-03 / FIX.md): the frames are read one per step with a
progress line in the status bar, Esc stops at any step and leaves the file as it was, and every key is written at
the end. An older Magic made before S1-40 is taken out first (said in Activity) and hair bones found by name are
filed under Hair / Clothes (B-23), both guarded inside the job so Esc puts them back.

Never destroying work (ROADMAP-10 S1-40, decision D-15; audit MOTION-02, RELIABILITY-01, RELIABILITY-V2, UX-01,
SECONDARY-V1). Spec: docs/kyoushvi/specs/S1-40.md.
- Every part is recorded on its own, so it can be taken out alone: overlap and easing are one layer of deltas
  (a record from before Q-04 holds per-key changes instead: which keys moved and by how much, which keys were eased;
  Update and Undo put those keys back), breathing is its own NLA layer, and hair, chest and blinks are keys owned
  through keyops ("magic.hair", ...), which also remember the keys they covered.
- Before the first change the action is copied once. The copy ("Animate Magic backup <rig>") is held by the rig's
  property ky_magic_backup, an ID pointer, so Append and Link carry it and a purge of unused data leaves it. It is
  not an NLA track: nothing evaluates it, and the timeline stays as the user made it. Undo reads the exact original
  keys from it; it is never assigned back, and no action of the user is ever removed.
- Update Magic (the same button after a setting changed) rebuilds only the parts whose settings changed, on the
  current animation (D-15). The overlap and easing layer is also made again when the animation it follows changed
  (a key of the user on the body, a walk, an Idle): it records a fingerprint of what it read. Keys, lipsync and walks
  made after Magic stay as they are. Undo Magic takes out only what Magic did.
- When the copy is gone (deleted in the Outliner) or the character's action was replaced, Update and Undo stop with
  an error and change nothing; Forget Magic keeps the animation as it is and drops Magic's record.
- Files made before S1-40 (a record without "schema") are undone curve by curve: a curve is put back from the copy
  only when it provably is Magic's output (the copy shifted or eased, or changed only inside Magic's frames on hair,
  chest and blink channels); curves changed after Magic stay as they are and are named in Activity.

The record on the rig (rig["ky_magic"], JSON): schema, token (also on the action Magic worked on), backup (the
copy's name), slot, blend (the action's blend type before Magic), created (Magic made the action), start/end,
parts {part: {inputs, ...what it needs to be taken out}}, skipped {part: why}. Schema 3 (Q-04): overlap and easing
entries name the motion layer ({inputs, done, track, layer, pose, keep}), breathing names the Idle-style layer
({inputs, done, idle: true, layer}). Schema 2 records (S1-40) keep working: their per-key overlap and easing and
their own breathing layer are taken out the way they were made. Spec: docs/kyoushvi/specs/Q-04.md.
"""
import bisect
import copy
import itertools
import json
import math
import random
import re
import types
import uuid

import bpy
from setup_wizard.kyoushvi.activity import Operator
from mathutils import Euler, Matrix, Quaternion, Vector

from setup_wizard.kyoushvi import bake, character, character_profile, jobs, keyops, registry, timebase
from setup_wizard.kyoushvi import performance_mode as pm

TRACK = "Animate Magic"                    # the breathing layer (name kept: older files and other code know it)
MOTION_TRACK = "Animate Magic Motion"      # the overlap and easing layer (Q-04)
BACKUP_PREFIX = "Animate Magic backup "
_BACKUP = "ky_magic_backup"                # rig property pointing at the copy: Append and Link bring the copy along
_RECORD = "ky_magic"
_TOKEN = "ky_magic_token"                  # on the action Magic changed: Update and Undo check they still have it
SCHEMA = 3                                 # 3: overlap and easing as a layer (Q-04); 2: S1-40, per-key changes
_LEGACY_BELOW = 2                          # a record without a schema (or below 2) was written before S1-40
FEATURES = {"breathing": "magic.breathing", "hair": "magic.hair", "chest": "magic.chest", "blinks": "magic.blinks",
            "eyes": "magic.eyes"}
MOTION_FEATURE = "magic.motion"            # the pose keys the motion layer keeps (a posed control that is not keyed)
_SIDE_AXIS = Vector((1.0, 0.0, 0.0))
_FRONT_AXIS = Vector((0.0, 1.0, 0.0))
_UP_AXIS = Vector((0.0, 0.0, 1.0))
CHAINS = (("chest", "neck", "head"),) + tuple(
    ("shoulder." + s, "upper_arm_fk." + s, "forearm_fk." + s, "hand_fk." + s) for s in ("L", "R"))
_UPPER_BODY = re.compile(r'^pose\.bones\["(chest|neck|head|hips|shoulder\.[LR]|upper_arm_fk\.[LR]|forearm_fk\.[LR]|'
                         r'hand_fk\.[LR]|[a-z_]*finger[^"]*|thumb[^"]*|tweak_spine[^"]*)"\]'
                         r'\.rotation_(quaternion|euler)$')
BLINK_KEYS = character_profile.BLINK_KEYS
PARTS = ("overlap", "easing", "breathing", "hair", "chest", "blinks", "eyes")
_MOTION = ("overlap", "easing")                       # one layer of deltas made from the evaluated pose (Q-04)
_IN_PLACE = _MOTION                                   # in a schema 2 record: keys moved or changed where they are
_REBUILT = ("breathing", "chest", "hair", "blinks", "eyes")   # a layer or owned keys: taken out and made again
_BREATHERS = ("chest", "head", "shoulder.L", "shoulder.R")
_POSE_PROPS = ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle")
_CLOTH_FEEL = "CLOTH"                                 # Magic bakes the clothes with the Cloth Feel (F2.9)
_BREATH_SECONDS = 3.6
_BREATH_CHEST, _BREATH_SHOULDER, _HEAD_COUNTER = 1.0, 0.8, 0.7          # degrees / share
_WANDER = ((_UP_AXIS, 1.2, 0.23), (_SIDE_AXIS, 0.8, 0.37), (_FRONT_AXIS, 0.6, 0.51))   # axis, degrees, Hz
_EPS = keyops.FRAME_EPS
# Overlap and easing (Q-04). Seconds and degrees at Strength 1; Strength scales the lag, the cap and the easing.
LEVEL_SECONDS = 0.06           # one level of follow-through (~1.8 frames at 30 fps): neck after chest, arm chain
IK_LEVELS = 3                  # an IK hand trails its shoulder by as many levels as the FK hand does
DENSE_SHARE = 0.12             # detailed motion follows this share as late (MOTION-V4: hits stay on the beat)
DENSE_KEYS = 0.5               # keys per frame from which a chain counts as detailed (MOTION-V4: 1 per 2 frames)
CAP_DEGREES = 12.0             # largest bend the lag gives one bone (soft limit)
POSITION_CAP = 0.14            # largest drift of an IK hand, a share of the arm's length (soft limit)
HOLD_TURN, HOLD_MOVE = 6.0, 0.03     # degrees / metres per second under which a bone holds still
HOLD_SECONDS = 0.2             # a hold that long or longer fades the lag out
FADE_SECONDS = 0.12            # how long the fade takes (also at the end of the frame range)
EASE_SHARE = 0.8               # how much a hard stop is softened: speed at the stop is (1 - this) of before
HARD_ARRIVAL = 0.6             # a move whose last 15 % runs at this share of its mean speed or more stops hard
STILL_TURN, STILL_MOVE = 4.0, 0.02   # per second: slower than this between two frames is no move
SUBSTEP_RATE = 120             # spring steps per second (exact exponential step: identical at 24, 30 and 60 fps)
SPRING_KEYS_STEP = 30000       # hair keys written (or read back) per job step: a step stays near 0.1 s
SAVE_CURVES_STEP = 40          # curves _owned_bake reads back per job step
WRITE_CURVES_STEP = 100        # curves _owned_bake writes per job step: on a real character the cost is per curve
#                                (Laevatain, 60 fps: one batch of 324 thinned curves took 0.25 s), not per key
_ARMS = {side: {"fk": ("shoulder." + side, "upper_arm_fk." + side, "forearm_fk." + side, "hand_fk." + side),
                "ik": "hand_ik." + side, "switch": "upper_arm_parent." + side} for side in ("L", "R")}
_SWITCH = "IK_FK"              # Rigify's limb switch: 0 = IK, 1 = FK
_AUTO = "AUTO_CLAMPED"
_LABELS = {"overlap": "overlap", "easing": "easing", "breathing": "breathing", "hair": "hair & cloth",
           "chest": "chest", "blinks": "blinks", "eyes": "eyes"}


class MagicError(RuntimeError):
    """Update or Undo Magic would break its promise (the copy is gone, the action was replaced). Raised before
    anything changes."""


def find_rig(context):
    return pm.current_rig(context)  # one resolver for every feature (spec R2)


def _in_bone_space(bone, rig_quaternion):
    rest = bone.bone.matrix_local.to_quaternion()
    return rest.inverted() @ rig_quaternion @ rest


def _name(rig):
    return character.display_name(rig)


# ---------------------------------------------------------------- the record
_GONE = ("Magic's safety copy of %s's animation (action '%s') is gone, so Magic cannot put the animation back "
         "exactly. Nothing was changed. Forget Magic (under the Magic button) keeps the animation as it is now and "
         "lets you make Magic again")
_REPLACED = ("%s's animation is not the one Magic worked on (its action was replaced or removed after Magic). "
             "Nothing was changed. Forget Magic (under the Magic button) keeps the animation as it is now")


def record_of(rig):
    """The rig's Magic record (a dict), or None. Raises MagicError when it cannot be read."""
    raw = rig.get(_RECORD) if rig is not None else None
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as error:
        raise MagicError("%s's Magic record is damaged (%s). Nothing was changed. Forget Magic (under the Magic "
                         "button) clears it and keeps the animation as it is" % (_name(rig), error)) from error
    if not isinstance(data, dict):
        raise MagicError("%s's Magic record is not one Animate wrote. Nothing was changed. Forget Magic clears it"
                         % _name(rig))
    return data


def _save(rig, record):
    rig[_RECORD] = json.dumps(record, separators=(",", ":"), sort_keys=True)


def is_legacy(record):
    """A record written before S1-40 (no schema): taken out curve by curve (_legacy_undo)."""
    return bool(record) and int(record.get("schema", 1)) < _LEGACY_BELOW


def backup_of(rig, record=None):
    """The copy of the action from before Magic, or None. Held by the rig property ky_magic_backup (an ID pointer:
    deleting the action empties it); an older record only names it."""
    if _BACKUP in rig.keys():
        held = rig[_BACKUP]
        return held if isinstance(held, bpy.types.Action) else None
    record = record if record is not None else (record_of(rig) or {})
    name = record.get("backup") or ""
    return bpy.data.actions.get(name) if name else None


def _check(rig, record):
    """Raise MagicError when Update or Undo cannot keep the promise to put things back exactly."""
    if int(record.get("schema", 1)) > SCHEMA:
        raise MagicError("%s's Magic was made by a newer Animate (record version %s). Nothing was changed. Update "
                         "Animate first" % (_name(rig), record.get("schema")))
    if record.get("backup") and backup_of(rig, record) is None:
        raise MagicError(_GONE % (_name(rig), record["backup"]))
    if record.get("sealed"):
        action = rig.animation_data.action if rig.animation_data is not None else None
        if action is None or action.get(_TOKEN) != record.get("token"):
            raise MagicError(_REPLACED % _name(rig))
    action = rig.animation_data.action if rig.animation_data is not None else None
    if action is not None and action.library is not None:
        raise MagicError("%s's animation comes from another file (linked), so Magic cannot change it. Nothing was "
                         "changed" % _name(rig))


def problem(rig):
    """'' when Update and Undo Magic can run on `rig`, else why not (for the panel)."""
    if rig is None:
        return ""
    try:
        record = record_of(rig)
        if record:
            _check(rig, record)
    except MagicError as error:
        return str(error)
    return ""


# ---------------------------------------------------------------- key tables
def _q(frame):
    return round(float(frame), 4)


def _xs(curve):
    points = curve.keyframe_points
    values = [0.0] * (2 * len(points))
    points.foreach_get("co", values)
    return values[0::2]


def _find(xs, frame):
    """Index of the key at `frame` (within keyops.FRAME_EPS) in a sorted list of key frames, or None."""
    index = bisect.bisect_left(xs, frame - _EPS)
    if index < len(xs) and abs(xs[index] - frame) <= _EPS:
        return index
    return None


def _codes(field):
    return {item.identifier: item.value for item in bpy.types.Keyframe.bl_rna.properties[field].enum_items}


def _names(field):
    return {value: name for name, value in _codes(field).items()}


_FLOAT2 = ("co", "handle_left", "handle_right")
_FLOAT1 = ("back", "amplitude", "period")
_ENUMS = ("interpolation", "handle_left_type", "handle_right_type", "easing", "type")


def _table(curve):
    points = curve.keyframe_points
    count = len(points)
    table = {}
    for name in _FLOAT2:
        table[name] = [0.0] * (2 * count)
        points.foreach_get(name, table[name])
    for name in _FLOAT1:
        table[name] = [0.0] * count
        points.foreach_get(name, table[name])
    for name in _ENUMS:
        table[name] = [0] * count
        points.foreach_get(name, table[name])
    return table


def _same_keys(curve, other, tolerance=1e-6):
    """Every key of both curves at the same frame with the same value, handles and settings."""
    a, b = _table(curve), _table(other)
    if len(a["co"]) != len(b["co"]):
        return False
    if any(a[name] != b[name] for name in _ENUMS):
        return False
    return all(abs(x - y) <= tolerance for name in _FLOAT2 for x, y in zip(a[name], b[name]))


def _copy_keys(curve, source):
    """Make `curve`'s keys exactly `source`'s (every field), and its extrapolation."""
    table = _table(source)
    points = curve.keyframe_points
    points.clear()
    count = len(table["interpolation"])
    if count:
        points.add(count)
        for name in _ENUMS + _FLOAT1 + _FLOAT2:
            points.foreach_set(name, table[name])
    if curve.extrapolation != source.extrapolation:
        curve.extrapolation = source.extrapolation
    curve.update()
    if count:   # update() recomputes auto handles: the copy's own values are the ones that were there
        for name in ("handle_left", "handle_right"):
            points.foreach_set(name, table[name])


def _slot_like(action, identifier):
    return next((slot for slot in action.slots if slot.identifier == identifier), None)


def _bag(action, slot):
    if action is None or slot is None:
        return None
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot)
            if bag is not None:
                return bag
    return None


def _saved_curves(rig, backup, identifier):
    """{(data path, index): F-curve} of the copy, for the rig's slot (found by its identifier)."""
    if backup is None:
        return {}
    slot = _slot_like(backup, identifier) if identifier else None
    if slot is None and len(backup.slots) == 1:
        slot = backup.slots[0]
    bag = _bag(backup, slot)
    return {(curve.data_path, curve.array_index): curve for curve in bag.fcurves} if bag is not None else {}


def _live_curves(rig):
    return {(curve.data_path, curve.array_index): curve for curve in keyops.fcurves(rig)}


def _animated_paths(rig):
    return {curve.data_path for curve in keyops.fcurves(rig) if len(curve.keyframe_points)}


# ---------------------------------------------------------------- pose, modes and tags Magic may leave behind
def _plain(value):
    return [float(v) for v in value] if hasattr(value, "__len__") else float(value)


def _pose_values(bones, props):
    return [[bone.name, prop, _plain(getattr(bone, prop))] for bone in bones for prop in props]


def _put_pose(rig, values):
    """Unkeyed values back as they were before Magic, for the channels (array items) the rig's action does not
    animate: a layer Magic took out left its last evaluated value in them. An owner name '' is the rig object; a
    prop '["x"]' is a custom property."""
    if not values:
        return
    animated = {(curve.data_path, curve.array_index) for curve in keyops.fcurves(rig) if len(curve.keyframe_points)}
    for name, prop, value in values:
        bone = rig.pose.bones.get(name) if name else None
        if name and bone is None:
            continue
        holder = bone if name else rig
        base = bone.path_from_id() if bone is not None else ""
        if prop.startswith('["'):
            key = keyops.unescape_identifier(prop[2:-2])
            if (base + prop, 0) not in animated and key in holder.keys():
                holder[key] = value
            continue
        path = base + "." + prop if base else prop
        if isinstance(value, list):
            current = getattr(holder, prop)
            for index, item in enumerate(value):
                if (path, index) not in animated and current[index] != item:
                    current[index] = item
        elif (path, 0) not in animated:
            setattr(holder, prop, value)


def _put_modes(rig, modes):
    """Rotation modes back as they were, for bones whose quaternion keys are gone."""
    animated = _animated_paths(rig)
    for name, mode in (modes or {}).items():
        bone = rig.pose.bones.get(name)
        if bone is not None and bone.rotation_mode != mode and bone.path_from_id("rotation_quaternion") not in animated:
            bone.rotation_mode = mode


def _rotation_prop(bone):
    return {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(bone.rotation_mode,
                                                                                         "rotation_euler")


# ---------------------------------------------------------------- overlap: keys moved in time, one by one
def _delay(scene, strength):
    """Frames each chain level follows later: one frame at 30 fps at Strength 1, the same time at any fps."""
    return max(1, int(round(timebase.legacy_frames(strength, scene))))


def _depths(rig):
    """{bone name: levels below the chain's root} for the chain bones that follow later (as Overlap Selected)."""
    out = {}
    for chain in CHAINS:
        bones = [rig.pose.bones[name] for name in chain if name in rig.pose.bones]
        if len(bones) < 2:
            continue
        names = {bone.name for bone in bones}
        for bone in bones:
            depth, parent = 0, bone.parent
            while parent is not None:
                if parent.name in names:
                    depth += 1
                parent = parent.parent
            if depth:
                out[bone.name] = depth
    return out


def _decode_shifts(entry):
    out = {}
    for item in (entry or {}).get("curves", ()):
        moved = {}
        for shift, runs in item["m"]:
            for frame in keyops.decode_runs(runs):
                moved[frame] = float(shift)
        out[(item["p"], int(item["i"]))] = moved
    return out


def _encode_shifts(state):
    out = []
    for (path, index), moved in sorted(state.items()):
        groups = {}
        for frame, shift in moved.items():
            groups.setdefault(shift, []).append(frame)
        out.append({"p": path, "i": index, "m": [[shift, keyops.encode_runs(frames)]
                                                 for shift, frames in sorted(groups.items())]})
    return out


def _overlap_targets(rig, saved, inputs, exclude):
    """{curve key: {original frame: shift}} for the chain bones' keys inside the frame range of `inputs`."""
    if inputs is None:
        return {}
    depths = _depths(rig)
    targets = {}
    for key, source in saved.items():
        if key in exclude:
            continue
        name, rest = keyops.split_bone_path(key[0])
        if name not in depths or not rest.startswith("."):
            continue
        shift = float(inputs["delay"] * depths[name])
        frames = [_q(x) for x in _xs(source) if inputs["start"] - _EPS <= x <= inputs["end"] + _EPS]
        if frames:
            targets[key] = {frame: shift for frame in frames}
    return targets


def _place(point, original, now, shift):
    """Put a key `shift` frames after its original place. Unedited keys take the copy's exact numbers."""
    delta = shift - now
    if original is not None and point.co.y == original.co.y:
        point.co.x = original.co.x + shift
        if point.handle_left.y == original.handle_left.y and point.handle_right.y == original.handle_right.y:
            point.handle_left.x = original.handle_left.x + shift
            point.handle_right.x = original.handle_right.x + shift
            return
    else:
        point.co.x += delta
    point.handle_left.x += delta
    point.handle_right.x += delta


def _retime(curve, source, moved, target):
    """Move the keys of `curve` that came from `source` (the copy) to the shifts in `target`.

    moved: {original frame: shift} as Magic left them; target: {original frame: shift}. A key that is not where
    Magic left it was moved or deleted by the user and is left alone. A key Magic never moved is moved only while
    it still equals the copy's key (a key made or changed after Magic is the user's). A key moves only when no
    other key sits at or between its place and the new place, so keys never swap order. Returns
    (moved after this, keys that could not move, {original frame: (shift now, shift wanted)} of the keys Magic
    moved that are not on the curve: out of sight under a later write, or deleted)."""
    points, originals = curve.keyframe_points, source.keyframe_points
    xs, saved_xs = _xs(curve), _xs(source)
    out, jobs, used = {}, [], set()
    blocked = 0
    lost = {}
    for frame in sorted(set(moved) | set(target)):
        now, want = moved.get(frame, 0.0), target.get(frame, 0.0)
        index, original = _find(xs, frame + now), _find(saved_xs, frame)
        if index is None or index in used:
            if frame in moved:
                lost[frame] = (now, want)
            continue
        if frame not in moved and (original is None or points[index].co.y != originals[original].co.y):
            continue
        used.add(index)
        if abs(want - now) < 1e-9:
            if want:
                out[frame] = now
            continue
        jobs.append((frame, now, want, index, original))
    left = sorted((job for job in jobs if job[2] < job[1]), key=lambda job: xs[job[3]])
    right = sorted((job for job in jobs if job[2] > job[1]), key=lambda job: -xs[job[3]])
    placed = False
    for frame, now, want, index, original in left + right:
        base = saved_xs[original] if original is not None else xs[index] - now
        new = base + want
        if (want < now and index > 0 and new <= xs[index - 1] + _EPS) or \
                (want > now and index + 1 < len(xs) and new >= xs[index + 1] - _EPS):
            blocked += 1
            if now:
                out[frame] = now
            continue
        _place(points[index], originals[original] if original is not None else None, now, want)
        xs[index] = new
        placed = True
        if want:
            out[frame] = want
    if placed:
        curve.update()
    return out, blocked, lost


def _mend_shifts(rig, key, source, lost):
    """Keys Magic moved that a later write (Walk, Ragdoll, Copy Motion) set aside are not on the curve: the key
    ledger holds them until that feature is cleared. Move them there to the shift wanted, so they come back right
    (review fix: they came back with Magic's shift after Undo Magic). lost: {original frame: (now, want)}.
    Returns ({original frame: shift} still Magic's, keys that stayed, keys that are gone)."""
    originals = source.keyframe_points
    saved_xs = _xs(source)
    at = {_q(frame + now): frame for frame, (now, _want) in lost.items()}

    def change(where, record):
        frame = at.get(_q(where))
        if frame is None:
            return None
        now, want = lost[frame]
        row = list(record)
        index = _find(saved_xs, frame)
        before = originals[index] if index is not None else None
        row[0] = frame + want
        if before is not None and row[1] == before.co.y and row[3] == before.handle_left.y \
                and row[5] == before.handle_right.y:
            row[2], row[4] = before.handle_left.x + want, before.handle_right.x + want
        else:
            row[2] += want - now
            row[4] += want - now
        return frame + want, tuple(row)

    moved, missing = keyops.mend_buried(rig, key[0], key[1], [frame + now for frame, (now, _w) in lost.items()],
                                        change)
    moved = {at[_q(where)] for where in moved}
    gone = {at[_q(where)] for where in missing if _q(where) in at}
    out, stayed = {}, 0
    for frame, (now, want) in lost.items():
        if frame in gone:
            continue
        if frame in moved:
            if want:
                out[frame] = want
        else:
            stayed += 1
            out[frame] = now   # still where Magic put it: Magic keeps tracking it
    return out, stayed, len(gone)


def _run_overlap(rig, saved, state, targets, tally):
    live = _live_curves(rig)
    out = {}
    for key in sorted(set(state) | set(targets)):
        curve, source = live.get(key), saved.get(key)
        if curve is None or source is None:
            tally["lost"] += len(state.get(key, ()))
            continue
        moved, blocked, lost = _retime(curve, source, state.get(key, {}), targets.get(key, {}))
        tally["blocked"] += blocked
        if lost:
            kept, stayed, gone = _mend_shifts(rig, key, source, lost)
            moved.update(kept)
            tally["blocked"] += stayed
            tally["lost"] += gone
        if moved:
            out[key] = moved
    return out


# ---------------------------------------------------------------- easing: linear keys made Bezier, one by one
def _decode_eased(entry):
    return {(item["p"], int(item["i"])): set(keyops.decode_runs(item["e"])) for item in (entry or {}).get("curves", ())}


def _encode_eased(state):
    return [{"p": path, "i": index, "e": keyops.encode_runs(frames)} for (path, index), frames in sorted(state.items())]


def _easing_targets(saved, inputs, exclude):
    if inputs is None:
        return {}
    linear = _codes("interpolation")["LINEAR"]
    targets = {}
    for key, source in saved.items():
        if key in exclude or not _UPPER_BODY.match(key[0]):
            continue
        modes = [0] * len(source.keyframe_points)
        source.keyframe_points.foreach_get("interpolation", modes)
        frames = {_q(x) for x, mode in zip(_xs(source), modes)
                  if mode == linear and inputs["start"] - _EPS <= x <= inputs["end"] + _EPS}
        if frames:
            targets[key] = frames
    return targets


def _ease(curve, source, eased, target, moved):
    """Ease the keys in `target` and put back the ones in `eased` that are not. Only keys still as Magic left them
    (or, to ease, still linear and equal to the copy's) are touched. Returns the keys eased after this."""
    points, originals = curve.keyframe_points, source.keyframe_points
    xs, saved_xs = _xs(curve), _xs(source)
    out, changed = set(), False
    hidden = {}   # {frame: shift} of eased keys not on the curve (set aside by a later write)
    for frame in sorted(eased | target):
        shift = moved.get(frame, 0.0)
        index, original = _find(xs, frame + shift), _find(saved_xs, frame)
        if index is None and original is not None and frame in eased:
            hidden[frame] = shift
            continue
        if index is None or original is None:
            continue
        point, before = points[index], originals[original]
        if frame in eased and frame in target:
            out.add(frame)
        elif frame in eased:   # put back
            if point.interpolation != "BEZIER" or point.handle_left_type != _AUTO or point.handle_right_type != _AUTO:
                continue   # changed by the user after Magic: theirs now
            point.interpolation = before.interpolation
            point.handle_left_type, point.handle_right_type = before.handle_left_type, before.handle_right_type
            if point.co.y == before.co.y:
                point.handle_left = (before.handle_left.x + shift, before.handle_left.y)
                point.handle_right = (before.handle_right.x + shift, before.handle_right.y)
            changed = True
        else:                  # ease
            if point.interpolation != "LINEAR" or (frame not in moved and point.co.y != before.co.y):
                continue
            point.interpolation = "BEZIER"
            point.handle_left_type = point.handle_right_type = _AUTO
            out.add(frame)
            changed = True
    if changed:
        curve.update()
    return out, hidden


def _mend_eased(rig, key, source, hidden, target):
    """Eased keys a later write set aside (the key ledger holds them): the ones not wanted eased any more get their
    interpolation and handles back where they lie, so they come back unchanged when that write is cleared.
    Returns (frames still eased, keys that are gone)."""
    originals = source.keyframe_points
    saved_xs = _xs(source)
    at = {_q(frame + shift): frame for frame, shift in hidden.items()}
    interpolation, handle = _codes("interpolation"), _codes("handle_left_type")
    bezier, auto = interpolation["BEZIER"], handle[_AUTO]
    put_back = {frame for frame in hidden if frame not in target}

    def change(where, record):
        frame = at.get(_q(where))
        if frame not in put_back:
            return None
        if record[9] != bezier or record[10] != auto or record[11] != auto:
            return None   # changed by the user after Magic: theirs now
        before = originals[_find(saved_xs, frame)]
        row = list(record)
        row[9] = interpolation[before.interpolation]
        row[10], row[11] = handle[before.handle_left_type], handle[before.handle_right_type]
        if row[1] == before.co.y:
            shift = hidden[frame]
            row[2], row[3] = before.handle_left.x + shift, before.handle_left.y
            row[4], row[5] = before.handle_right.x + shift, before.handle_right.y
        return where, tuple(row)

    _done, missing = keyops.mend_buried(rig, key[0], key[1], sorted(at), change)
    gone = {at[_q(where)] for where in missing if _q(where) in at}
    return {frame for frame in hidden if frame in target and frame not in gone}, len(gone)


def _run_easing(rig, saved, state, targets, shifts, tally=None):
    live = _live_curves(rig)
    out = {}
    for key in sorted(set(state) | set(targets)):
        curve, source = live.get(key), saved.get(key)
        if curve is None or source is None:
            continue
        eased, hidden = _ease(curve, source, state.get(key, set()), targets.get(key, set()), shifts.get(key, {}))
        if hidden:
            still, gone = _mend_eased(rig, key, source, hidden, targets.get(key, set()))
            eased |= still
            if tally is not None:
                tally["lost"] += gone
        if eased:
            out[key] = eased
    return out


def _polish(rig, saved, keys):
    """After Undo: a curve whose keys are all back where and as the copy had them gets the copy's exact handles
    (Blender recomputed the automatic ones)."""
    live = _live_curves(rig)
    for key in keys:
        curve, source = live.get(key), saved.get(key)
        if curve is None or source is None:
            continue
        now, then = _table(curve), _table(source)
        if now["co"] != then["co"] or any(now[name] != then[name] for name in _ENUMS):
            continue
        for name in ("handle_left", "handle_right"):
            if now[name] != then[name]:
                curve.keyframe_points.foreach_set(name, then[name])


# ---------------------------------------------------------------- layers Magic adds: what they must leave alone
def _layer_channels(rig, skip=()):
    """{(data path, index)} keyed by an NLA strip of the rig (tracks named in `skip` left out): such a channel is
    not a pose the user set by hand, whatever value it shows now."""
    animation = rig.animation_data
    out = set()
    for track in (animation.nla_tracks if animation is not None else ()):
        if track.name in skip:
            continue
        for strip in track.strips:
            bag = _bag(strip.action, strip.action_slot)
            if bag is not None:
                out.update((curve.data_path, curve.array_index) for curve in bag.fcurves)
    return out


def _keep_pose(rig, controls, start, feature=FEATURES["breathing"], skip=()):
    """A posed control that is not keyed would be replaced by the layered result: key it once at `start`, as
    Magic's own key under `feature` (bounce does the same for the dance). Channels another NLA layer animates are
    not a pose (their value is the layer's). Returns the channels keyed."""
    keyed = _animated_paths(rig)
    layered = {path for path, _index in _layer_channels(rig, skip)}
    writer = keyops.Writer(rig, feature)
    count = 0
    for bone in controls:
        rotation = _rotation_prop(bone)
        posed = {"location": bone.location.length > 1e-6, rotation: bone.matrix_basis.to_quaternion().angle > 1e-6}
        for prop, moved in posed.items():
            path = bone.path_from_id(prop)
            if moved and path not in keyed and path not in layered:
                writer.bone(bone, prop, [(float(start), tuple(getattr(bone, prop)))], group=bone.name)
                count += 1
    writer.commit()
    return count


def kept_paths(rig, controls, skip=()):
    """The rotation paths _keep_pose would key for `controls` (posed, not keyed, no layer on them)."""
    keyed = _animated_paths(rig)
    layered = {path for path, _index in _layer_channels(rig, skip)}
    out = set()
    for bone in controls:
        path = bone.path_from_id(_rotation_prop(bone))
        if bone.matrix_basis.to_quaternion().angle > 1e-6 and path not in keyed and path not in layered:
            out.add(path)
    return out


# ---------------------------------------------------------------- breathing: the Idle's layer, Magic's own (D-4)
def _breathing_steps(scene, rig, start, end, strength, entry, retire=None):
    """`yield from` it: Magic's breathing is the Idle's layer in its micro style (anti_stiff, Q-03), worked out a
    few frames per job step: one breathing per character. retire: the job's _Retired, for a breathing layer of
    Magic's that the record lost. Returns (controls, why not)."""
    from setup_wizard.kyoushvi import anti_stiff, rig_settings
    if not any(name in rig.pose.bones for name in _BREATHERS):
        return 0, "no chest, head or shoulder controls"
    if strength <= 0.0:
        return 0, "Magic Strength is 0"
    steps = anti_stiff.breathing_steps(rig, start, end, fps=timebase.fps(scene), intensity=strength,
                                       breath=rig_settings.view(scene, rig).ky_idle_breath, track=TRACK,
                                       retire=retire)
    try:
        facts = yield from jobs.relabel(steps, 0, 0, "Magic: breathing")
    except ValueError as error:   # the character's Idle breathes already: one breathing per character
        return 0, str(error)
    entry.update(idle=True, layer=facts["layer"], track=facts["track"])
    return len(facts["controls"]), ""


def _remove_tracks(rig, name, layers=None, retire=None):
    """Remove the rig's NLA tracks called `name`, and their strips' actions that nothing else uses (only those
    named in `layers` when given: Magic's own layer actions). retire: inside the Magic job, a _Retired that only
    mutes the tracks until the job's last step. Returns the tracks removed."""
    animation = rig.animation_data
    if animation is None:
        return 0
    removed = 0
    for track in [t for t in animation.nla_tracks if t.name == name]:
        if retire is not None:
            retire(track, layers)
            removed += 1
            continue
        actions = [strip.action for strip in track.strips if strip.action is not None]
        animation.nla_tracks.remove(track)
        removed += 1
        for action in actions:
            if action.users == 0 and action.library is None and (layers is None or action.name in layers):
                bpy.data.actions.remove(action)
    return removed


def _layer_names():
    """Names of the actions Magic made for its layers ("Animate Magic <rig>", "Animate Magic Motion <rig>"), never
    its copies."""
    return {action.name for action in bpy.data.actions
            if action.name.startswith(TRACK + " ") and not action.name.startswith(BACKUP_PREFIX)}


def _breathing_remove(_context, rig, entry, retire=None):
    if entry.get("idle"):        # schema 3: the Idle-style layer (its record on the rig takes it out exactly)
        from setup_wizard.kyoushvi import anti_stiff
        anti_stiff.remove_magic_layer(rig, entry.get("layer"), retire=retire)
        return
    _remove_tracks(rig, entry.get("track", TRACK), {entry.get("layer", "")}, retire)   # schema 2: Magic's own layer
    keyops.clear_owned(rig, FEATURES["breathing"])
    _put_pose(rig, entry.get("pose"))


class _Retired:
    """Magic's NLA tracks an Update takes out. Inside the job they are only muted and renamed: a Transaction cannot
    bring back a deleted track, so Esc could not either. They are deleted after the job's last step (drop), or get
    their name and mute back when the job stops (restore, after the Transaction's rollback)."""

    def __init__(self, rig):
        self.rig = rig
        self.tracks = []          # (track, its name, its mute, the names of the layer actions it may delete)

    def __call__(self, track, layers=None):
        self.tracks.append((track, track.name, track.mute, set(layers) if layers is not None else None))
        track.mute = True
        track.name = track.name + " (old)"

    def names(self):
        return {track.name for track, _name, _mute, _layers in self.tracks}

    def drop(self):
        animation = self.rig.animation_data
        for track, _name, _mute, layers in self.tracks:
            actions = [strip.action for strip in track.strips if strip.action is not None]
            animation.nla_tracks.remove(track)
            for action in actions:
                if action.users == 0 and action.library is None and (layers is None or action.name in layers):
                    bpy.data.actions.remove(action)
        self.tracks = []

    def restore(self):
        for track, name, mute, _layers in reversed(self.tracks):
            track.name = name
            track.mute = mute
        self.tracks = []


def breathing_absorbed(rig):
    """Make Idle is taking over the breathing (D-4: one breathing per character): Magic's breathing layer comes out
    and Magic's record says the Idle breathes now, so Update Magic does not add it again while the Idle is there and
    Undo Magic leaves the Idle alone. The blend type is left as it is (the Idle needs Combine). Returns True when
    Magic had a breathing layer."""
    try:
        record = record_of(rig)
    except MagicError:
        record = None   # unreadable: Update and Undo refuse anyway, and the layer is not Magic's to follow
    made = (record or {}).get("parts") if isinstance((record or {}).get("parts"), dict) else {}
    entry = made.get("breathing")
    if entry is None:
        from setup_wizard.kyoushvi import anti_stiff
        return anti_stiff.remove_magic_layer(rig)   # a micro layer whose record is gone: still Magic's, not an Idle
    _breathing_remove(None, rig, entry)
    del made["breathing"]
    record.setdefault("skipped", {})["breathing"] = "the character's Idle breathes"
    _save(rig, record)
    return True


# ---------------------------------------------------------------- overlap and easing: a layer of deltas (Q-04)
def _quaternion_of(values, mode):
    """The rotation a bone's own rotation values describe, as a Quaternion."""
    if mode == "QUATERNION":
        return Quaternion(values).normalized()
    if mode == "AXIS_ANGLE":
        return Quaternion(Vector(values[1:]), values[0]) if Vector(values[1:]).length > 1e-12 else Quaternion()
    return Euler(values, mode).to_quaternion()


def _turn_vector(q):
    """Rotation vector (axis times angle, radians) of the shortest turn `q` makes."""
    if q.w < 0.0:
        q = -q
    angle = q.angle
    return q.axis * angle if angle > 1e-12 else Vector((0.0, 0.0, 0.0))


def _turn(vector, scale=1.0):
    length = vector.length * scale
    return Quaternion(vector.normalized(), length) if length > 1e-12 else Quaternion()


def _soft(amount, cap):
    """`amount` softly limited to `cap` (tanh: unchanged while small, never above the cap)."""
    return cap * math.tanh(amount / cap) if cap > 1e-12 else 0.0


def _smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3.0 - 2.0 * u)


def _continuous(quaternions):
    """The same rotations with no sign flip from one to the next (so they interpolate the short way)."""
    out = []
    for q in quaternions:
        q = q.copy()
        if out and out[-1].dot(q) < 0.0:
            q.negate()
        out.append(q)
    return out


class _Follower:
    """A critically damped spring that follows a rotation (or a position) with a lag of `delay` seconds.

    Uses the exact closed-form exponential step for x'' + 2*w*x' + w^2*(x - u) = 0, so it is unconditionally stable
    at any delay (including tiny dense-curve delays) and never rings or diverges."""

    def __init__(self, first, delay, rotation):
        self.rotation = rotation
        self.state = first.copy()
        self.speed = Vector((0.0, 0.0, 0.0))
        self.omega = 2.0 / max(delay, 1e-6)

    def step(self, target, h):
        omega = self.omega
        if self.rotation:
            error = _turn_vector(self.state @ target.inverted())
        else:
            error = self.state - target
        v_plus = self.speed + error * omega
        decay = math.exp(-omega * h)
        new_error = (error + v_plus * h) * decay
        self.speed = (self.speed - v_plus * (omega * h)) * decay
        if self.rotation:
            self.state = (_turn(new_error) @ target).normalized()
        else:
            self.state = target + new_error


def follow(targets, delay, fps, rotation=True):
    """The spring's value on every frame of `targets` (Quaternions or Vectors, one per frame), integrated at
    SUBSTEP_RATE steps per second between the frames, so the lag is the same in seconds at any frame rate."""
    if not targets:
        return []
    if rotation:
        targets = _continuous(targets)
    substeps = max(1, int(math.ceil(SUBSTEP_RATE / float(fps))))
    h = 1.0 / (fps * substeps)
    spring = _Follower(targets[0], delay, rotation)
    out = [targets[0].copy()]
    for before, after in zip(targets, targets[1:]):
        for index in range(1, substeps + 1):
            t = index / float(substeps)
            spring.step(before.slerp(after, t) if rotation else before.lerp(after, t), h)
        out.append(spring.state.copy())
    return out


def hold_weights(speeds, threshold, fps, count):
    """How much of the lag shows on each of `count` frames: 0 inside a hold (speeds[k], frame k-1 to k, under
    `threshold` for HOLD_SECONDS or longer) after a fade of FADE_SECONDS, back to 1 by the hold's end; faded to 0
    on the last FADE_SECONDS of the range too."""
    weights = [1.0] * count
    fade = max(1.0, FADE_SECONDS * fps)
    shortest = max(2, int(round(HOLD_SECONDS * fps)))
    still = [k > 0 and speeds[k] < threshold for k in range(count)]
    k = 0
    while k < count:
        if not still[k]:
            k += 1
            continue
        first = k
        while k < count and still[k]:
            k += 1
        last = k - 1
        if last - first + 1 < shortest:
            continue
        first -= 1   # the frame the bone came to rest on
        for frame in range(first, last + 1):
            down = 1.0 - _smooth((frame - first) / fade)
            up = _smooth((frame - (last - fade)) / fade) if last < count - 1 else 0.0
            weights[frame] = min(weights[frame], max(down, up))
    for frame in range(count):
        weights[frame] *= _smooth((count - 1 - frame) / fade)
    return weights


def _warp(x, soft_start, soft_end, k):
    """Where a move between two stops is at share `x` of its time, eased: slow at a softened end, faster between."""
    if soft_start and soft_end:
        return x - k * math.sin(2.0 * math.pi * x) / (2.0 * math.pi)
    if soft_end:
        return (1.0 + k) * x - k * x * x
    return (1.0 - k) * x + k * x * x


def hard_moves(steps, still, fps):
    """[(first, last, soft start, soft end)] of the moves to ease: steps[k] is the move from frame k to k + 1 (a
    Vector); a move runs between stops (slower than `still` per second) or turns back. A move ends hard when its
    last 15 % runs at HARD_ARRIVAL of its mean speed or more (linear keys); the start and end of the frame range
    are not stops."""
    count = len(steps) + 1
    limit = still / float(fps)
    moving = [step.length > limit for step in steps]
    moves, k = [], 0
    while k < len(steps):
        if not moving[k]:
            k += 1
            continue
        first = k
        k += 1
        while k < len(steps) and moving[k] and steps[k].dot(steps[k - 1]) > 0.0:
            k += 1
        moves.append((first, k))
    out = []
    for first, last in moves:
        if last - first < 3:
            continue
        speeds = [steps[index].length for index in range(first, last)]
        mean = sum(speeds) / len(speeds)
        edge = max(1, int(round(0.15 * (last - first))))
        soft_start = first > 0 and sum(speeds[:edge]) / edge >= HARD_ARRIVAL * mean
        soft_end = last < count - 1 and sum(speeds[-edge:]) / edge >= HARD_ARRIVAL * mean
        if soft_start or soft_end:
            out.append((first, last, soft_start, soft_end))
    return out


def eased(values, moves, k, rotation=True):
    """`values` (one per frame) with each move retimed by _warp; the stops keep their values."""
    if not moves or k <= 0.0:
        return list(values)
    values = _continuous(values) if rotation else list(values)
    out = [value.copy() for value in values]
    for first, last, soft_start, soft_end in moves:
        span = float(last - first)
        for frame in range(first + 1, last):
            u = first + span * _warp((frame - first) / span, soft_start, soft_end, k)
            low = min(int(math.floor(u)), last - 1)
            t = u - low
            a, b = values[low], values[low + 1]
            out[frame] = a.slerp(b, t) if rotation else a.lerp(b, t)
    return out


class _Chain:
    """Bones that follow each other, top first: ("FK", names) arms, chest-neck-head; ("IK", [anchor, hand])."""

    def __init__(self, kind, names, side=None):
        self.kind, self.names, self.side = kind, list(names), side


def motion_chains(rig):
    """The chains Magic's overlap and easing work on, as the rig has them."""
    bones = rig.pose.bones
    out = []
    head = [name for name in CHAINS[0] if name in bones]
    if len(head) >= 2:
        out.append(_Chain("FK", head))
    for side, arm in sorted(_ARMS.items()):
        fk = [name for name in arm["fk"] if name in bones]
        if len(fk) >= 2:
            out.append(_Chain("FK", fk, side))
        anchor = arm["fk"][0] if arm["fk"][0] in bones else ("chest" if "chest" in bones else None)
        if arm["ik"] in bones and anchor is not None:
            out.append(_Chain("IK", [anchor, arm["ik"]], side))
    return out


def _switch_of(rig, side):
    bone = rig.pose.bones.get(_ARMS[side]["switch"]) if side else None
    return bone if bone is not None and _SWITCH in bone else None


def motion_bones(rig):
    """{name: PoseBone} of every bone the motion layer reads (and may key)."""
    return {name: rig.pose.bones[name] for chain in motion_chains(rig) for name in chain.names}


def _read_pose(rig, names, switches):
    """read() for bake.sample: per bone its pose matrix, matrix_basis and own rotation and location values."""
    bones = [rig.pose.bones[name] for name in names]
    holders = [(side, rig.pose.bones[holder]) for side, holder in switches]

    def read(_frame):
        out = {}
        for bone in bones:
            mode = bone.rotation_mode
            values = tuple(getattr(bone, _rotation_prop(bone)))
            out[bone.name] = (bone.matrix.copy(), bone.matrix_basis.copy(), mode, values, bone.location.copy())
        out[None] = {side: float(holder[_SWITCH]) for side, holder in holders}
        return out
    return read


def _dense(rig, names, start, end):
    """Whether a chain has detailed motion in [start, end]: a key every second frame or more on a moving bone's
    rotation (MOTION-V4), or Copy Motion's keys (made one per frame, then thinned: still detailed)."""
    span = max(1.0, float(end - start + 1))
    copied = {}
    for item in keyops.owned(rig, "copy"):
        bone, _rest = keyops.split_bone_path(item.data_path)
        lo, hi = max(start, item.first), min(end, item.last)
        if bone in names and hi >= lo:
            copied[bone] = max(copied.get(bone, 0.0), (hi - lo + 1) / span)
    if any(share >= 0.5 for share in copied.values()):
        return True
    for name in names[1:]:
        bone = rig.pose.bones[name]
        for prop in (_rotation_prop(bone), "location"):
            path = bone.path_from_id(prop)
            width = 4 if prop in ("rotation_quaternion", "rotation_axis_angle") else 3
            for index in range(width):
                curve = keyops.find_fcurve(rig, path, index)
                if curve is None:
                    continue
                inside = sum(1 for x in _xs(curve) if start - _EPS <= x <= end + _EPS)
                if inside / span >= DENSE_KEYS:
                    return True
    return False


def _action_rotation(rig, bone, frames, kept):
    """The rotation the rig's own action gives `bone` on each frame (Combine puts the layer under it), for a
    quaternion bone: identity where the action does not key it, the pose itself where Magic keys that pose."""
    path = bone.path_from_id("rotation_quaternion")
    curves = [keyops.find_fcurve(rig, path, index) for index in range(4)]
    if not any(curves):
        return None if path in kept else [Quaternion()] * len(frames)
    rest = (1.0, 0.0, 0.0, 0.0)
    return [Quaternion([curves[i].evaluate(frame) if curves[i] is not None else rest[i] for i in range(4)]).normalized()
            for frame in frames]


class Motion:
    """The overlap and easing of one Magic: per bone the layer's values on each frame (offsets that Combine adds
    under the rig's own action), and what was done (for the record and the Activity line)."""

    def __init__(self):
        self.frames = []
        self.channels = {}         # (bone name, prop) -> [values per frame]
        self.followed = 0          # bones the lag moves
        self.eased_moves = 0       # moves softened into their stops
        self.dense = []            # chains with detailed motion (lag at DENSE_SHARE, easing left out)
        self.most_lag = 0.0        # largest bend the lag gave a bone, degrees


def _layer_value(bone, mode, values, new_rotation, action):
    """The layer's rotation values that Combine turns into `new_rotation`: Euler and axis-angle add, a quaternion
    multiplies under the action's own (A R^-1 R' A^-1, measured: layer @ action, NLA tracks bottom to top)."""
    if mode == "QUATERNION":
        source = Quaternion(values).normalized()
        delta = action @ source.inverted() @ new_rotation @ action.inverted()
        return tuple(delta)
    if mode == "AXIS_ANGLE":
        return None
    now = Euler(values, mode)
    turned = new_rotation.to_euler(mode, now)
    return tuple(a - b for a, b in zip(turned, now))


def _ease_k(strength):
    return min(0.95, max(0.0, EASE_SHARE * strength))


def motion_steps(rig, chains, samples, frames, fps, strength, overlap, easing, kept, dense):
    """Work out the motion layer from the sampled pose, one yield per bone (a job step). Returns a Motion."""
    motion = Motion()
    motion.frames = list(frames)
    count = len(frames)
    k = _ease_k(strength) if easing else 0.0
    cap = math.radians(min(30.0, CAP_DEGREES * strength))
    total = sum(len(chain.names) if chain.kind == "FK" else 2 for chain in chains)
    done = 0
    text = "Magic: overlap and easing"
    for chain in chains:
        switch = [sample[None].get(chain.side) for sample in samples] if chain.side else [None]
        if switch[0] is not None:   # Rigify's IK/FK switch: only the half the arm shows is followed
            if (chain.kind == "FK" and all(value < 0.5 for value in switch)) or \
                    (chain.kind == "IK" and all(value >= 0.5 for value in switch)):
                continue
        share = DENSE_SHARE if chain.names[-1] in dense else 1.0
        if chain.names[-1] in dense:
            motion.dense.append(chain.names[-1])
        if chain.kind == "IK":
            yield from jobs.relabel(_follow_ik(rig, chain, samples, frames, fps, strength * share, overlap,
                                               k if share == 1.0 else 0.0, motion, kept), done, total, text)
            done += 2
            continue
        parent_delta = [Quaternion()] * count
        for depth, name in enumerate(chain.names):
            bone = rig.pose.bones[name]
            rows = [sample[name] for sample in samples]
            mode = rows[0][2]
            local = _continuous([_quaternion_of(row[3], mode) for row in rows])
            frame_of = [(row[0] @ row[1].inverted()).to_quaternion() for row in rows]   # the parent's frame
            moves = []
            if k > 0.0 and share == 1.0:
                steps = [_turn_vector(a.inverted() @ b) for a, b in zip(local, local[1:])]
                moves = hard_moves(steps, math.radians(STILL_TURN), fps)
                motion.eased_moves += len(moves)
            soft = eased(local, moves, k)
            targets = [delta @ frame @ rotation for delta, frame, rotation in zip(parent_delta, frame_of, soft)]
            out = targets
            if overlap and depth and strength > 0.0:
                lagged = follow(targets, LEVEL_SECONDS * strength * share, fps)
                worlds = [row[0].to_quaternion() for row in rows]
                speeds = [0.0] + [math.degrees(a.rotation_difference(b).angle) * fps
                                  for a, b in zip(worlds, worlds[1:])]
                weights = hold_weights(speeds, HOLD_TURN, fps, count)
                if share < 1.0:
                    local_speeds = [0.0] + [math.degrees(a.rotation_difference(b).angle) * fps
                                            for a, b in zip(local, local[1:])]
                    local_weights = hold_weights(local_speeds, HOLD_TURN, fps, count)
                    weights = [min(w, lw) for w, lw in zip(weights, local_weights)]
                fk_active = ([min(1.0, max(0.0, v)) for v in switch]
                             if switch[0] is not None else [1.0] * count)
                out = []
                for target, lag, weight, active in zip(targets, lagged, weights, fk_active):
                    bend = _turn_vector(target.inverted() @ lag)
                    angle = _soft(bend.length, cap) * weight * active
                    motion.most_lag = max(motion.most_lag, math.degrees(angle))
                    out.append(target @ (_turn(bend.normalized(), angle) if bend.length > 1e-12 else Quaternion()))
            new_local = [(delta @ frame).inverted() @ world for delta, frame, world in zip(parent_delta, frame_of, out)]
            parent_delta = [world @ (frame @ rotation).inverted()
                            for world, frame, rotation in zip(out, frame_of, local)]
            lag = bool(depth and overlap and strength > 0.0)
            _store_rotation(rig, bone, rows, local, new_local, frames, kept, motion, moved=lag or bool(moves),
                            lag=lag)
            done += 1
            yield jobs.Progress(done, total, text)
    return motion


def _store_rotation(rig, bone, rows, local, new_local, frames, kept, motion, moved, lag=False):
    """Keep the layer values that turn `bone` from `local` into `new_local` on every frame (lag: the overlap moved
    it, counted in Motion.followed)."""
    if not moved:
        return
    mode = rows[0][2]
    if mode == "AXIS_ANGLE":
        return
    if max(a.rotation_difference(b).angle for a, b in zip(local, new_local)) < 1e-7:
        return
    action = _action_rotation(rig, bone, frames, kept) if mode == "QUATERNION" else None
    values = []
    for index, (row, rotation) in enumerate(zip(rows, new_local)):
        base = (action[index] if action is not None else _quaternion_of(row[3], mode)) if mode == "QUATERNION" \
            else None
        values.append(_layer_value(bone, mode, row[3], rotation, base))
    if mode == "QUATERNION":
        values = [tuple(q) for q in _continuous([Quaternion(v) for v in values])]
    motion.channels[(bone.name, _rotation_prop(bone))] = values
    if lag:
        motion.followed += 1


def _follow_ik(rig, chain, samples, frames, fps, strength, overlap, k, motion, kept):
    """An IK hand: its position trails the shoulder's by IK_LEVELS levels (the offset from the shoulder lags, so a
    walking body does not leave the hand behind), its turn trails too; both eased into their stops."""
    anchor, name = chain.names
    bone = rig.pose.bones[name]
    count = len(frames)
    rows = [sample[name] for sample in samples]
    shoulders = [sample[anchor][0].translation.copy() for sample in samples]
    switches = [sample[None].get(chain.side, 0.0) for sample in samples]
    mode = rows[0][2]
    frame_of = [row[0] @ row[1].inverted() for row in rows]
    local = _continuous([_quaternion_of(row[3], mode) for row in rows])
    places = [row[4].copy() for row in rows]
    moves, rot_moves = [], []
    if k > 0.0:
        steps = [b - a for a, b in zip(places, places[1:])]
        moves = hard_moves(steps, STILL_MOVE, fps)
        motion.eased_moves += len(moves)
        if not moves:
            rot_steps = [_turn_vector(a.inverted() @ b) for a, b in zip(local, local[1:])]
            rot_moves = hard_moves(rot_steps, math.radians(STILL_TURN), fps)
            motion.eased_moves += len(rot_moves)
    soft_places = eased(places, moves, k, rotation=False)
    soft_turns = eased(local, moves or rot_moves, k)
    worlds = [(frame @ Matrix.Translation(place)).translation for frame, place in zip(frame_of, soft_places)]
    turns = [frame.to_quaternion() @ turn for frame, turn in zip(frame_of, soft_turns)]
    new_places, new_turns = soft_places, soft_turns
    lag = overlap and strength > 0.0 and any(value < 0.5 for value in switches)
    if lag:
        delay = LEVEL_SECONDS * IK_LEVELS * strength
        offsets = [world - shoulder for world, shoulder in zip(worlds, shoulders)]
        lagged = follow(offsets, delay, fps, rotation=False)
        lagged_turns = follow(turns, delay, fps)
        source = [row[0].translation for row in rows]
        speeds = [0.0] + [(b - a).length * fps for a, b in zip(source, source[1:])]
        weights = hold_weights(speeds, HOLD_MOVE, fps, count)
        cap = POSITION_CAP * _arm_length(rig, chain) * min(2.0, strength)
        turn_cap = math.radians(min(30.0, CAP_DEGREES * strength))
        new_places, new_turns = [], []
        for index in range(count):
            weight = weights[index] * (1.0 - min(1.0, max(0.0, switches[index])))   # IK only: FK hands do not move
            drift = lagged[index] - offsets[index]
            size = _soft(drift.length, cap) * weight
            place = worlds[index] + (drift.normalized() * size if drift.length > 1e-12 else Vector())
            new_places.append(frame_of[index].inverted() @ place)
            bend = _turn_vector(turns[index].inverted() @ lagged_turns[index])
            angle = _soft(bend.length, turn_cap) * weight
            motion.most_lag = max(motion.most_lag, math.degrees(angle))
            turn = turns[index] @ (_turn(bend.normalized(), angle) if bend.length > 1e-12 else Quaternion())
            new_turns.append(frame_of[index].to_quaternion().inverted() @ turn)
        yield
    if max((a - b).length for a, b in zip(places, new_places)) > 1e-7:
        motion.channels[(name, "location")] = [tuple(b - a) for a, b in zip(places, new_places)]
        if lag:
            motion.followed += 1
    _store_rotation(rig, bone, rows, local, new_turns, frames, kept, motion, moved=True)
    yield


def _arm_length(rig, chain):
    """Shoulder to hand at rest, metres (the IK hand's drift cap and hold speed are shares of it)."""
    anchor, hand = (rig.pose.bones[name].bone for name in chain.names)
    return max(1e-3, (hand.head_local - anchor.head_local).length)


def _motion_write(rig, motion, start, entry):
    """Key the motion layer: Magic's own action on the NLA track MOTION_TRACK (Combine, the frame range only), and
    the pose of posed controls that are not keyed, once, as Magic's keys (else the layer would replace that pose)."""
    names = sorted({name for name, _prop in motion.channels})
    controls = [rig.pose.bones[name] for name in names]
    if rig.animation_data is None:
        rig.animation_data_create()
    animation = rig.animation_data
    entry["pose"] = _pose_values(controls, _POSE_PROPS)
    entry["keep"] = _keep_pose(rig, controls, start, MOTION_FEATURE,
                               skip=tuple(track.name for track in _motion_tracks(rig)))
    layer = bpy.data.actions.new(MOTION_TRACK + " " + rig.name)
    slot = layer.slots.new(id_type="OBJECT", name=rig.name)
    bag = layer.layers.new("Motion").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    keys = 0
    for (name, prop), rows in sorted(motion.channels.items()):
        path = rig.pose.bones[name].path_from_id(prop)
        for index in range(len(rows[0])):
            curve = bag.fcurves.new(path, index=index, group_name=name)
            keys += keyops.write_curve(curve, motion.frames, [row[index] for row in rows])
    track = animation.nla_tracks.new()
    track.name = MOTION_TRACK
    strip = track.strips.new("Magic Motion", int(math.floor(start)), layer)
    strip.action_slot = slot
    strip.action_frame_start = strip.frame_start    # the action's own frame numbers, 1:1
    strip.blend_type = "COMBINE"
    strip.extrapolation = "NOTHING"
    animation.action_blend_type = "COMBINE"         # the rig's own action plays on top of the layer
    entry.update(track=track.name, layer=layer.name, bones=names, keys=keys)
    return keys


def _motion_remove(_context, rig, entry, retire=None):
    """Take the motion layer out: its track and action, the pose keys it kept, the unkeyed pose from before it."""
    _remove_tracks(rig, entry.get("track", MOTION_TRACK), {entry.get("layer", "")}, retire)
    keyops.clear_owned(rig, MOTION_FEATURE)
    _put_pose(rig, entry.get("pose"))


def _motion_tracks(rig):
    """The rig's NLA tracks of Magic's overlap and easing (and, inside the job, the ones retired)."""
    animation = rig.animation_data
    return [track for track in (animation.nla_tracks if animation is not None else ())
            if track.name.startswith(MOTION_TRACK) or track.name.endswith(" (old)")]


class _Muted:
    """Mute NLA tracks while the job reads the frames (with-block); their mute comes back also on Esc."""

    def __init__(self, tracks):
        self.tracks = [(track, track.mute) for track in tracks]

    def __enter__(self):
        for track, _mute in self.tracks:
            track.mute = True
        return self

    def __exit__(self, *_exc):
        for track, mute in self.tracks:
            track.mute = mute
        return False


def _motion_steps(scene, rig, start, end, strength, parts):
    """`yield from` it: read the evaluated pose of every chain bone on every frame of [start, end], then work out the
    overlap and easing layer (one bone per step). Nothing is written. The layer follows the animation as it shows
    without Magic's overlap: the rig's action and every layer under it (Dance, Idle, Magic's breathing, made
    first), so Combine gives exactly the followed pose on top of them. Returns (Motion or None, why not)."""
    chains = motion_chains(rig)
    if not chains:
        return None, "no arm, chest or head controls"
    frames = list(range(int(start), int(end) + 1))
    if len(frames) < 3:
        return None, "the frame range is too short"
    names = sorted({name for chain in chains for name in chain.names})
    switches = [(side, _ARMS[side]["switch"]) for side in sorted(_ARMS) if _switch_of(rig, side) is not None]
    controls = [rig.pose.bones[name] for name in names]
    kept = kept_paths(rig, controls, skip=tuple(track.name for track in _motion_tracks(rig)))
    dense = {chain.names[-1] for chain in chains if _dense(rig, chain.names, start, end)}
    with _Muted(_motion_tracks(rig)), bake.stepping(scene, [rig]):
        samples = yield from bake.sample(scene, frames, _read_pose(rig, names, switches), text="Magic: reading frame")
    motion = yield from motion_steps(rig, chains, samples, frames, timebase.fps(scene), strength,
                                     "overlap" in parts, "easing" in parts, kept, dense)
    return motion, ""


def _source_test(rig):
    """Which of the rig's curves the motion layer follows: every transform of the bones it reads and of their
    parents, and the arms' IK/FK switches."""
    names = set()
    for bone in motion_bones(rig).values():
        while bone is not None:
            names.add(bone.name)
            bone = bone.parent
    switches = {rig.pose.bones[_ARMS[side]["switch"]].path_from_id('["%s"]' % _SWITCH)
                for side in _ARMS if _switch_of(rig, side) is not None}

    def test(path):
        if path in switches:
            return True
        name, rest = keyops.split_bone_path(path)
        return name in names and rest.startswith(".") and keyops.is_transform_path(path)
    return test


def source_print(rig):
    """A fingerprint of the animation the motion layer is made from: the rig's own curves it follows and the NLA
    layers under it (Dance, Idle, Magic's breathing), on the channels it follows. Update Magic makes the layer again
    when this changed."""
    import hashlib
    test = _source_test(rig)
    digest = hashlib.sha1(keyops.fingerprint(rig, paths=test).encode())
    animation = rig.animation_data
    for track in (animation.nla_tracks if animation is not None else ()):
        if track.name.startswith(MOTION_TRACK):
            continue
        for strip in track.strips:
            bag = _bag(strip.action, strip.action_slot)
            curves = [curve for curve in (bag.fcurves if bag is not None else ()) if test(curve.data_path)]
            if not curves:
                continue
            digest.update(("%s|%s|%s|%s|%.3f|%.3f|%.4f|%s" % (
                track.name, track.mute, track.is_solo, strip.action.name if strip.action else "", strip.frame_start,
                strip.frame_end, strip.influence, strip.blend_type)).encode())
            for curve in curves:
                digest.update(keyops.curve_fingerprint(curve).encode())
    return digest.hexdigest()[:20]


# ---------------------------------------------------------------- hair, cloth and chest: baked, kept as Magic's keys
def _rows(curve, start, end, interpolations, handles):
    points = curve.keyframe_points
    count = len(points)
    co, modes, lefts = [0.0] * (2 * count), [0] * count, [0] * count
    points.foreach_get("co", co)
    points.foreach_get("interpolation", modes)
    points.foreach_get("handle_left_type", lefts)
    return [(co[2 * k], co[2 * k + 1], interpolations[modes[k]], handles[lefts[k]]) for k in range(count)
            if start - _EPS <= co[2 * k] <= end + _EPS]


def _owned_bake(rig, feature, start, end, steps, bones=None):
    """`yield from` it in a job: run the steps of a bake that keys the rig's action directly (spring, chest), then
    keep only its bone keys inside [start, end], as `feature`'s own, with the keys they cover saved (keyops
    displace), so taking the part out later puts back exactly what was there. Whatever else the bake changed in the
    action is put back as it was (the action is held around the bake: keyops.hold, one copy made in C). Reading the
    bake back and writing it as `feature`'s keys take a few curves per job step (SPRING_KEYS_STEP keys). Stopped at
    a yield (Esc), the copy is dropped and the job's Transaction puts the action back. Returns (the bake's result,
    keyops.Written)."""
    keyops.channelbag(rig, ensure=True)            # the hold and the bake work on the same action
    match = keyops.transform_matcher(bones) if bones is not None else keyops.is_transform_path
    before = {key: keyops.curve_fingerprint(curve) for key, curve in _live_curves(rig).items() if match(key[0])}
    held = keyops.hold(rig)
    try:
        result = yield from steps
        curves = [curve for curve in keyops.fcurves(rig) if match(curve.data_path)]
        yield jobs.Progress(0, len(curves), "Magic: saving keys")
        interpolations, handles = _names("interpolation"), _names("handle_left_type")
        baked, read = [], 0
        for done, curve in enumerate(curves, 1):   # read back a few curves per job step (many hair bones)
            key = (curve.data_path, curve.array_index)
            if before.get(key) != keyops.curve_fingerprint(curve):
                rows = _rows(curve, start, end, interpolations, handles)
                read += len(rows)
                if rows:
                    baked.append((key, curve.group.name if curve.group is not None else None, rows))
            if read >= SPRING_KEYS_STEP or done % SAVE_CURVES_STEP == 0:
                read = 0
                yield jobs.Progress(done, len(curves), "Magic: saving keys")
        keyops.put_back(held)                      # the action exactly as before the bake, ledger included
    finally:
        keyops.release(held)
    # Written as `feature`'s own keys, a few curves per step (each batch its own commit: every curve is written
    # once, so the keys and the ledger are what one commit gives). Esc between two batches: the job's Transaction
    # puts the action and the ledger back.
    batches, batch, size = [], [], 0
    for item in baked:
        batch.append(item)
        size += len(item[2])
        if size >= SPRING_KEYS_STEP or len(batch) >= WRITE_CURVES_STEP:
            batches.append(batch)
            batch, size = [], 0
    if batch or not batches:
        batches.append(batch)
    written = None
    for number, batch in enumerate(batches, 1):
        if number > 1:
            yield jobs.Progress(number - 1, len(batches), "Magic: saving keys")
        writer = keyops.Writer(rig, feature)
        for (path, index), group, rows in batch:
            first = True
            for (mode, handle), chunk in itertools.groupby(rows, key=lambda row: (row[2], row[3])):
                chunk = list(chunk)
                writer.keys(path, index, [row[0] for row in chunk], [row[1] for row in chunk], group=group,
                            interpolation=mode, handle_type=handle,
                            displace=(float(start), float(end)) if first else None)
                first = False
        stats = writer.commit()
        written = stats if written is None else _add_written(written, stats)
    return result, written


def _add_written(first, second):
    """Two keyops.Written added up (the batches of one write)."""
    return keyops.Written(*(a + b for a, b in zip(first, second)))


def _owned_count(rig, feature):
    return sum(item.count for item in keyops.owned(rig, feature))


def _owned_by_part(rig, feature, bones_of):
    """{part: frames `feature` still owns on the curves of that part's bones}. bones_of: {part: [bone names]}."""
    part_of = {name: part for part, names in bones_of.items() for name in names}
    counts = {part: 0 for part in bones_of}
    for item in keyops.owned(rig, feature):
        part = part_of.get(keyops.split_bone_path(item.data_path)[0])
        if part is not None:
            counts[part] += item.count
    return counts


def _record_spring(rig, used, start, end):
    """Magic's hair and clothes are Hair & cloth results too (SPRING), with the Feels Magic used: the Hair & cloth
    header shows them and a new motion bakes them again (SECONDARY-V2)."""
    from setup_wizard.kyoushvi import results
    parts = results.spring_parts(rig)
    before = {part: parts.get(part) for part, _feel in used}
    made = {part: {"settings": {"preset": feel, "collide": True}, "start": int(start), "end": int(end), "by": "magic"}
            for part, feel in used}
    parts.update(made)
    results.remember(rig, results.SPRING, parts)
    return {"before": before, "made": made}


def _restore_spring(rig, spring, only):
    """Put back the Hair & cloth record of the parts in `only` that Magic recorded, when it is still Magic's."""
    if not spring:
        return
    from setup_wizard.kyoushvi import results
    parts = results.spring_parts(rig)
    changed = False
    for part, made in spring.get("made", {}).items():
        if part not in only or parts.get(part) != made:
            continue   # baked again with Hair & cloth since: that record (and those keys) are Hair & cloth's
        before = spring.get("before", {}).get(part)
        if before:
            parts[part] = before
        else:
            parts.pop(part, None)
        changed = True
    if not changed:
        return
    if parts:
        results.remember(rig, results.SPRING, parts)
    else:
        results.forget(rig, results.SPRING)


def _hair_steps(scene, rig, start, end, _strength, entry):
    """`yield from` it: the spring of the hair and clothes (F2.3, with body collision), one frame per step, kept as
    Magic's keys. Hair and clothes with a spring layer of their own (Make Spring, Q-12) have their spring already and
    are left out. Bones found by name (B-23) are filed in apply_steps (_prepare, rolled back on Esc). Returns (bones,
    why not)."""
    from setup_wizard.kyoushvi import rig_settings, sway_spring
    values = rig_settings.view(scene, rig)
    layered = sway_spring.layer_bones(rig)
    used, sprung = [], []
    for target, feel in (("HAIR", values.ky_spring_preset_hair), ("CLOTHES", _CLOTH_FEEL)):
        found = sway_spring.chains(rig, target)
        # Live Sway drives the same bones and is not part of the action (Undo Magic could not bring it back).
        if not found or any(bone.get(sway_spring._SWAY_TAG) for chain in found for bone in chain):
            continue
        free = [chain for chain in found if not any(bone.name in layered for bone in chain)]
        if free:
            used.append((target, feel, free))
        else:
            sprung.append(target)
    if not used:
        if sprung:
            return 0, "the %s already %s a spring of its own (Hair & cloth)" % (
                " and ".join(part.lower() for part in sprung), "have" if len(sprung) > 1 else "has")
        return 0, "no hair or clothes bones, or Sway is on"
    bones = [bone for _target, _feel, found in used for chain in found for bone in chain]
    entry["modes"] = {bone.name: bone.rotation_mode for bone in bones}
    entry["pose"] = _pose_values(bones, _POSE_PROPS)
    parts = [sway_spring.Part(target, sway_spring.PRESETS[feel], start, end, collide=True)
             for target, feel, _found in used]

    def steps():
        total = max(1, int(end) - int(start) + 1)
        sim = yield from sway_spring.spring_steps(scene, rig, parts, text="Magic: hair frame", skip=layered)
        yield jobs.Progress(total, total, "Magic: writing hair keys")
        count = yield from _write_spring_steps(rig, sim, "Magic: writing hair keys")
        if not keyops.keeps_every_frame(scene) and sim.parts:   # D-5 (Q-06), as job steps
            yield from jobs.relabel(_thin_spring(rig, sim), total, total, "Magic: thinning hair keys")
        return count

    count, _written = yield from _owned_bake(rig, FEATURES["hair"], start, end, steps(), bones=bones)
    entry["bones"] = {target: [bone.name for chain in found for bone in chain] for target, _feel, found in used}
    entry["keys"] = _owned_by_part(rig, FEATURES["hair"], entry["bones"])
    entry["spring"] = _record_spring(rig, [(target, feel) for target, feel, _found in used], start, end)
    if sprung:
        entry["sprung"] = sprung
    return count, ""


def _write_spring_steps(rig, sim, text):
    """`yield from` it: sway_spring.write_spring() a few bones at a time, one job step each (about SPRING_KEYS_STEP
    keys), so a long bake of a character with many hair bones keeps the window drawing while its keys are written
    (Changli, 900 frames: one 2.6 s step before). Each piece is the same part with fewer bones; every bone is keyed
    once, so the keys are those one write_spring() call gives. Returns the number of bones keyed."""
    from setup_wizard.kyoushvi import sway_spring
    # about SPRING_KEYS_STEP keys, and at most WRITE_CURVES_STEP curves (4 a bone): on a real character the cost is
    # per curve (Nanally, 97 frames: 77 bones in one piece took 0.26 s)
    per = max(1, min(SPRING_KEYS_STEP // max(1, 4 * len(sim.frames)), WRITE_CURVES_STEP // 4))
    pieces = [(part, part.bones[at:at + per]) for part in sim.parts for at in range(0, len(part.bones), per)]
    count = 0
    for done, (part, bones) in enumerate(pieces, 1):
        piece = copy.copy(part)
        piece.bones = bones
        count += sway_spring.write_spring(rig, types.SimpleNamespace(parts=[piece], samples=sim.samples,
                                                                     scene=sim.scene), thin=False)
        yield jobs.Progress(done, len(pieces), text)
    return count


def _thin_spring(rig, sim):
    """The thinning write_spring does (D-5, Q-06), as job steps (one curve per step)."""
    from setup_wizard.kyoushvi import sway_spring
    yield from keyops.thin_owned_steps(rig, sway_spring.FEATURE, frame_range=sway_spring.spring_span(sim))


def _hair_remove(_context, rig, entry, retire=None):
    """Take Magic's hair and clothes keys out. A part baked again since (Hair & cloth, or the re-bake after a new
    motion) owns those keys now: they and its Hair & cloth record stay. Magic's layers stay beneath that bake in the
    key ledger, so they are always taken out of the stacks too (the bake then lies on the user's keys): Clear Hair &
    cloth later gives back the user's keys, not Magic's."""
    owned = _owned_by_part(rig, FEATURES["hair"], entry.get("bones") or {})
    on_top = sum(owned.values()) or _owned_count(rig, FEATURES["hair"])
    keyops.clear_owned(rig, FEATURES["hair"])
    if not on_top:
        return   # re-baked everywhere: the pose, modes and record are Hair & cloth's now
    _put_pose(rig, entry.get("pose"))
    _put_modes(rig, entry.get("modes"))
    written = entry.get("keys") or {}
    _restore_spring(rig, entry.get("spring"), {part for part, count in owned.items()
                                               if count and count >= written.get(part, 0)})


def _chest_steps(scene, rig, start, end, _strength, entry):
    """`yield from` it: Chest Bounce (F2.8) over the frames, one frame per step, kept as Magic's keys. Returns
    (largest shift in cm or keys, why not)."""
    from setup_wizard.kyoushvi import chest_bounce, rig_settings
    bones = chest_bounce.chest_bones(rig)
    strength = rig_settings.view(scene, rig).ky_chest_bounce_strength
    if not bones:
        return 0, "no chest controls"
    if strength <= 0.0:
        return 0, "Chest Bounce strength is 0"
    entry["modes"] = {bone.name: bone.rotation_mode for bone in bones}
    entry["pose"] = _pose_values(bones, _POSE_PROPS)
    entry["tags"] = {bone.name: [_plain_tag(bone.get(chest_bounce._TAG)),
                                 _plain_tag(bone.get(chest_bounce._TAIL_TAG))] for bone in bones}
    facts, written = yield from _owned_bake(rig, FEATURES["chest"], start, end, chest_bounce.bake_steps(
        scene, rig, start, end, strength, text="Magic: chest frame"), bones=bones)
    entry["keys"] = _owned_count(rig, FEATURES["chest"])
    if not facts:
        return 0, "no chest controls"
    return facts["peak"] or written.keys, ""


def _plain_tag(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _chest_remove(_context, rig, entry, retire=None):
    from setup_wizard.kyoushvi import chest_bounce
    owned = _owned_count(rig, FEATURES["chest"])
    keyops.clear_owned(rig, FEATURES["chest"])   # also Magic's layers buried under a re-bake (see _hair_remove)
    if not owned:
        return   # baked again since (a motion's chest re-bake): those keys, pose and tags are the chest's now
    _put_pose(rig, entry.get("pose"))
    _put_modes(rig, entry.get("modes"))
    if owned < entry.get("keys", 0):
        return
    for name, (tag, tail) in (entry.get("tags") or {}).items():
        bone = rig.pose.bones.get(name)
        if bone is None:
            continue
        for prop, value in ((chest_bounce._TAG, tag), (chest_bounce._TAIL_TAG, tail)):
            if value is None:
                if prop in bone:
                    del bone[prop]
            else:
                bone[prop] = value


# ---------------------------------------------------------------- blinks
_BLINK_SHAPE = ((0.0, 0.0), (2.0, 1.0), (3.0, 1.0), (6.0, 0.0))   # frames at 30 fps: close, hold, open


def blink_keys(rig):
    """The shape keys Magic blinks with, as a tuple: the character's semantic Blink control (face_semantic, Q-16:
    Eye_Ha on a PMX model, not the smiling Eye_WinkB; eyeBlinkLeft and eyeBlinkRight on an ARKit face), else both
    winks together (as Make Eyes does), else the first of BLINK_KEYS it has, or ()."""
    from setup_wizard.kyoushvi import face_semantic, face_sliders
    names = set(face_sliders.names(rig))
    found = face_semantic.controls(rig)
    winks = found["WINK_L"] + found["WINK_R"] if "WINK_L" in found and "WINK_R" in found else ()
    for keys in (found.get("BLINK") or (), winks):
        have = tuple(name for name in keys if name in names)
        if have:
            return have
    first = next((name for name in BLINK_KEYS if name in names), None)
    return (first,) if first is not None else ()


def blink_key(rig):
    """The first of blink_keys (the one whose curve the Idle reads its blink times from), or None."""
    keys = blink_keys(rig)
    return keys[0] if keys else None


def blink_curve(rig):
    """The F-curve of the blink slider in the rig's own action (blinks animated by hand, Make Eyes or Magic), or
    None. The Idle starts its looks at these blinks (anti_stiff.blink_times)."""
    from setup_wizard.kyoushvi import face_sliders
    if not face_sliders.is_set_up(rig):
        return None
    name = blink_key(rig)
    if name is None:
        return None
    path = face_sliders.slider_path(rig, face_sliders.prop_name(name))
    return next((curve for curve in keyops.fcurves(rig) if curve.data_path == path and len(curve.keyframe_points)),
                None)


def blink_schedule(rig, start, end, fps):
    """The frames Magic's blinks close on over [start, end]: the first 0.8-1.5 s after `start`, then every
    2.2-4.8 s, seeded by the rig's name (the same character always blinks the same way; Make Idle lines its looks
    up with them before Magic is made)."""
    chance = random.Random("blink" + rig.name)
    scale = fps / 30.0
    frame, out = start + chance.uniform(0.8, 1.5) * fps, []
    while frame + _BLINK_SHAPE[-1][0] * scale <= end:
        out.append(frame)
        frame += chance.uniform(2.2, 4.8) * fps
    return out


def _blinks_make(scene, rig, start, end, _strength, entry):
    """Key automatic blinks as Magic's own keys. Returns (blinks, reason when skipped). Face sliders are set up here
    after the last yield so Esc earlier leaves face drivers untouched."""
    from setup_wizard.kyoushvi import face_sliders
    if not face_sliders.is_set_up(rig):
        face_sliders.set_up(scene, rig)
    home = face_sliders.owner(rig)
    props = [face_sliders.prop_name(name) for name in blink_keys(rig)]
    props = [prop for prop in props if home is not None and prop in home]
    if not props:
        return 0, "no blink shape key"
    paths = [face_sliders.slider_path(rig, prop) for prop in props]
    for curve in keyops.fcurves(rig):
        if curve.data_path in paths and any(start <= p.co.x <= end for p in curve.keyframe_points):
            return 0, "blinks are already animated"
    fps = timebase.fps(scene)
    scale = fps / 30.0
    closes = blink_schedule(rig, start, end, fps)
    frames, values = [], []
    for frame in closes:
        for offset, value in _BLINK_SHAPE:
            frames.append(round(frame + offset * scale, 2))
            values.append(value)
    count = len(closes)
    if not count:
        return 0, "the frame range is too short for a blink"
    holder = face_sliders.holder(rig)
    owner = holder.name if holder is not None else ""
    entry["pose"] = [[owner, '["%s"]' % keyops.escape_identifier(prop), float(home.get(prop, 0.0))] for prop in props]
    writer = keyops.Writer(rig, FEATURES["blinks"])
    for path in paths:   # both eyes on the same frames (an ARKit face has one blink key per eye)
        writer.keys(path, 0, frames, values, group="Face")
    writer.commit()
    rig.update_tag()
    return count, ""


def _blinks_remove(_context, rig, entry, retire=None):
    keyops.clear_owned(rig, FEATURES["blinks"])
    _put_pose(rig, entry.get("pose"))
    rig.update_tag()


# ---------------------------------------------------------------- automatic eyeball glances (W-03)
_GLANCE_GAP_DEFAULT = 1.8            # seconds between glances (holds naturally vary ~0.9-2.7 s)
_GLANCE_REACH_DEFAULT = 0.18         # share of a full look (eye_gaze.FULL_TURN = 25 degrees)
_SACCADE_SECONDS = (0.08, 0.12)      # 2-4 frames @30 fps; fast snap with linear hold
_GLANCE_CENTER_CHANCE = 0.35         # chance a glance returns to center (0, 0)
_GLANCE_ELEVATION_RAD = 0.30         # +-17 degrees off horizontal: small vertical shift


def _blink_windows_from_curve(curve, start, end, fps):
    """[(t_close, t_peak_start, t_peak_end, t_open)] in seconds from `start` for every closed blink in `curve`."""
    if curve is None or not len(curve.keyframe_points):
        return []
    duration = max(0.0, (end - start) / fps)
    windows = []
    closed_lo = None
    for frame in range(int(start), int(end) + 1):
        val = curve.evaluate(float(frame))
        if val > 0.5:
            if closed_lo is None:
                closed_lo = frame
        elif closed_lo is not None:
            t_lo = (closed_lo - start) / fps
            t_hi = (frame - 1 - start) / fps
            windows.append((max(0.0, t_lo - 2.0 / 30.0), t_lo, t_hi, min(duration, t_hi + 3.0 / 30.0)))
            closed_lo = None
    if closed_lo is not None:
        t_lo = (closed_lo - start) / fps
        t_hi = (end - start) / fps
        windows.append((max(0.0, t_lo - 2.0 / 30.0), t_lo, t_hi, duration))
    return windows


def _has_foreign_blinks(rig, start, end):
    """True when the rig's blink curve has keys in [start, end] not owned by magic.blinks."""
    curve = blink_curve(rig)
    if curve is None or not any(start <= p.co.x <= end for p in curve.keyframe_points):
        return False
    owned_paths = {row.data_path for row in keyops.owned(rig, FEATURES["blinks"])}
    return curve.data_path not in owned_paths


def _expected_blink_windows(rig, start, end, fps, blinks_wanted):
    """Deterministic blink windows expected when _eyes_make runs (identical before press #1 and press #2)."""
    if _has_foreign_blinks(rig, start, end):
        return _blink_windows_from_curve(blink_curve(rig), start, end, fps)
    if not blinks_wanted:
        return []
    duration = max(0.0, (end - start) / fps)
    out = []
    for close_frame in blink_schedule(rig, start, end, fps):
        t0 = max(0.0, (close_frame - start) / fps)
        out.append((t0, min(duration, t0 + 2.0 / 30.0), min(duration, t0 + 3.0 / 30.0),
                    min(duration, t0 + 6.0 / 30.0)))
    return out


def glance_schedule(rig_name, duration, gap=_GLANCE_GAP_DEFAULT, reach=_GLANCE_REACH_DEFAULT, blink_windows=()):
    """Deterministic [(t_begin_sec, saccade_sec, (sideways, up))] in seconds from start.

    Stratified slots spaced by `gap` with bounded jitter keep hold durations natural (~0.56-1.44 * gap) while keeping
    the mean interval within +-10 % of `gap`. When `blink_windows` is non-empty, glances that overlap a blink shift
    just past the blink and the eyes return to (0, 0) while closed.
    """
    duration = float(duration)
    gap = max(0.4, float(gap))
    reach = max(0.01, float(reach))
    chance = random.Random("eyes:" + str(rig_name))
    n_slots = int(duration / gap)
    if n_slots == 0 and duration >= max(0.5, 0.5 * gap):
        n_slots = 1
    if n_slots <= 0:
        return []
    min_spacing = max(0.45 * gap, 0.25)
    slot_times = []
    for idx in range(n_slots):
        nominal = 0.45 * duration if n_slots == 1 else (idx + 0.5) * gap
        bound = 0.18 if (idx == 0 or idx == n_slots - 1) else 0.22
        t = nominal + chance.uniform(-bound, bound) * gap
        t = max(0.15, min(duration - 0.18, t))
        if slot_times and t < slot_times[-1] + min_spacing:
            t = slot_times[-1] + min_spacing
        if t <= duration - 0.18:
            slot_times.append(t)
    raw = []
    last = (0.0, 0.0)
    non_zero = 0
    had_center = False
    for idx, t in enumerate(slot_times):
        dur = chance.uniform(*_SACCADE_SECONDS)
        force_center = (last != (0.0, 0.0) and not had_center and idx >= 3 and idx < len(slot_times) - 1)
        if last != (0.0, 0.0) and (force_center or chance.random() < _GLANCE_CENTER_CHANCE):
            target = (0.0, 0.0)
            had_center = True
        else:
            sign = -math.copysign(1.0, last[0]) if abs(last[0]) > 1e-6 else chance.choice((-1.0, 1.0))
            radius = chance.uniform(0.95, 1.00) * reach if non_zero == 1 else chance.uniform(0.65, 1.00) * reach
            elev = chance.uniform(-_GLANCE_ELEVATION_RAD, _GLANCE_ELEVATION_RAD)
            target = (sign * radius * math.cos(elev), radius * math.sin(elev))
            non_zero += 1
        raw.append((t, dur, target))
        last = target
    if not blink_windows:
        return raw
    # Shift glances out of blink windows and insert centering before each closed blink
    shifted = []
    for t, dur, target in raw:
        for t_close, _tp0, _tp1, t_open in blink_windows:
            if t <= t_open + 0.04 and t + dur >= t_close - 0.08:
                t = t_open + 0.05
        if t + dur <= duration - 0.05:
            shifted.append((t, dur, target))
    tagged = [(t, 1, dur, target) for t, dur, target in shifted]
    for t_close, t_peak0, _tp1, _t_open in blink_windows:
        if t_peak0 <= duration - 0.02:
            tagged.append((t_close, 0, max(0.04, t_peak0 - t_close), (0.0, 0.0)))
    tagged.sort(key=lambda item: (item[0], item[1]))
    events = []
    cur = (0.0, 0.0)
    for t, _kind, dur, target in tagged:
        if math.hypot(target[0] - cur[0], target[1] - cur[1]) < 1e-5:
            continue
        events.append((t, dur, target))
        cur = target
    return events


def glance_keyframes(events, start, end, fps, base=(0.0, 0.0)):
    """Convert `glance_schedule` events into (frames, gazes, count) on whole frames with linear holds."""
    start, end = int(start), int(end)
    base = (float(base[0]), float(base[1]))
    points = [(start, base)]
    cur = base
    count = 0
    for t_begin, dur, offset in events:
        target = (base[0] + offset[0], base[1] + offset[1])
        if math.hypot(target[0] - cur[0], target[1] - cur[1]) < 1e-5:
            continue
        f_begin = int(round(start + t_begin * fps))
        step = max(1, int(round(dur * fps)))
        if f_begin <= points[-1][0]:
            f_begin = points[-1][0] + 1
        f_done = f_begin + step
        if f_done > end:
            break
        points.append((f_begin, cur))
        points.append((f_done, target))
        cur = target
        count += 1
    if points[-1][0] < end:
        points.append((end, cur))
    return [p[0] for p in points], [p[1] for p in points], count


def _eyes_pose_record(rig, gaze_writer):
    """Unkeyed pre-Magic pose of `gaze_writer`'s channels, in _put_pose format."""
    if gaze_writer.mode == "control":
        return _pose_values([rig.pose.bones[gaze_writer.control]], ("location",))
    from setup_wizard.kyoushvi import eye_gaze, face_sliders
    home = face_sliders.owner(rig)
    holder = face_sliders.holder(rig)
    owner = holder.name if holder is not None else ""
    out = []
    for name in eye_gaze.axis_keys(gaze_writer.directions):
        prop = face_sliders.prop_name(name)
        if home is not None and prop in home:
            out.append([owner, '["%s"]' % keyops.escape_identifier(prop), float(home.get(prop, 0.0))])
    return out


def _eyes_make(context, rig, start, end, _strength, entry):
    """Key automatic eyeball glances (W-03) via eye_gaze's per-game control. Returns (glances, reason when skipped)."""
    from setup_wizard.kyoushvi import eye_gaze, face_sliders, rig_settings
    scene = context.scene
    gaze_writer = eye_gaze.writer(context, rig)
    if gaze_writer is None and not face_sliders.is_set_up(rig):
        raw_names = [b.name for obj in pm.character_meshes(scene, [rig])
                     if obj.data.shape_keys for b in obj.data.shape_keys.key_blocks]
        if eye_gaze.axis_keys(eye_gaze.look_directions(scene, rig, raw_names)):
            face_sliders.set_up(scene, rig)
            gaze_writer = eye_gaze.writer(context, rig)
    if gaze_writer is None:
        return 0, "no eye gaze control"
    if eye_gaze.has_gaze_animation(rig, gaze_writer, start, end):
        return 0, "eyes are already animated"
    fps = timebase.fps(scene)
    duration = max(0.0, (end - start) / fps)
    values = rig_settings.view(scene, rig)
    gap = float(getattr(values, "ky_magic_eyes_gap", _GLANCE_GAP_DEFAULT))
    reach = float(getattr(values, "ky_magic_eyes_reach", _GLANCE_REACH_DEFAULT))
    center_blink = bool(getattr(values, "ky_magic_eyes_center_blink", True))
    windows = _blink_windows_from_curve(blink_curve(rig), start, end, fps) if center_blink else ()
    events = glance_schedule(rig.name, duration, gap, reach, blink_windows=windows)
    base = eye_gaze.current_gaze(rig, gaze_writer)
    frames, gazes, count = glance_keyframes(events, start, end, fps, base=base)
    if not count:
        return 0, "the frame range is too short for a glance"
    entry["pose"] = _eyes_pose_record(rig, gaze_writer)
    entry["gaze_mode"] = gaze_writer.mode
    if gaze_writer.control:
        entry["control"] = gaze_writer.control
    columns = gaze_writer.values_for(rig, gazes)
    writer = keyops.Writer(rig, FEATURES["eyes"])
    for (path, index), vals in columns.items():
        writer.keys(path, index, frames, [float(v) for v in vals], group="Face", interpolation="LINEAR")
    writer.commit()
    rig.update_tag()
    return count, ""


def _eyes_remove(_context, rig, entry, retire=None):
    keyops.clear_owned(rig, FEATURES["eyes"])
    _put_pose(rig, entry.get("pose"))
    rig.update_tag()


_MAKE = {"breathing": _breathing_steps, "hair": _hair_steps, "chest": _chest_steps, "blinks": _blinks_make,
         "eyes": _eyes_make}
_STEPPED = ("breathing", "hair", "chest")   # their makers are generators: `yield from` them (small job steps)
_REMOVE = {"breathing": _breathing_remove, "hair": _hair_remove, "chest": _chest_remove, "blinks": _blinks_remove,
           "eyes": _eyes_remove}


# ---------------------------------------------------------------- what each part is made with
def _inputs(scene, rig, part, start, end, strength, wanted=()):
    """What a part's result depends on: a part is made again only when this changes."""
    from setup_wizard.kyoushvi import rig_settings
    fps = round(timebase.fps(scene), 4)
    made = {"start": int(start), "end": int(end)}
    if part in _MOTION:
        made.update(strength=round(float(strength), 4), fps=fps)
    elif part == "breathing":
        made.update(strength=round(float(strength), 4), fps=fps,
                    breath=round(float(rig_settings.view(scene, rig).ky_idle_breath), 4))
    elif part == "hair":
        made.update(hair=rig_settings.view(scene, rig).ky_spring_preset_hair, cloth=_CLOTH_FEEL, fps=fps)
    elif part == "chest":
        made.update(strength=round(float(rig_settings.view(scene, rig).ky_chest_bounce_strength), 4), fps=fps)
    elif part == "blinks":
        made["fps"] = fps
    elif part == "eyes":
        values = rig_settings.view(scene, rig)
        center = bool(getattr(values, "ky_magic_eyes_center_blink", True))
        made.update(
            fps=fps,
            gap=round(float(getattr(values, "ky_magic_eyes_gap", _GLANCE_GAP_DEFAULT)), 4),
            reach=round(float(getattr(values, "ky_magic_eyes_reach", _GLANCE_REACH_DEFAULT)), 4),
            center_blink=center,
        )
        if center:
            windows = _expected_blink_windows(rig, start, end, timebase.fps(scene), "blinks" in wanted)
            made["blinks"] = [[round(a, 3), round(b, 3)] for a, b, _c, _d in windows]
    return made


class Outcome:
    """What one Magic, Update or Undo did, for the Activity line and for tests."""

    def __init__(self):
        self.done, self.skipped = {}, {}
        self.made, self.kept, self.removed = [], [], []
        self.fresh = True
        self.blocked = self.lost = 0
        self.legacy = None          # (curves put back, curves kept) when an older Magic was taken out first
        self.backup_kept = ""
        self.sprung = []            # HAIR / CLOTHES left out of Magic's hair part: Make Spring's layer moves them

    def __bool__(self):
        return True

    def notes(self):
        notes = []
        if self.blocked:
            notes.append("%d keys stayed where they were because one of your keys is in the way" % self.blocked)
        if self.lost:
            notes.append("%d keys Magic had moved or eased were deleted or replaced since, so Magic could not put "
                         "them back" % self.lost)
        if self.legacy is not None:
            back, kept = self.legacy
            text = "the older Magic was taken out first (%d curves back as before it" % back
            if kept:
                text += "; %d curves you changed after it stay as they are%s" % (
                    len(kept), ", the copy from before it is kept as action '%s'" % self.backup_kept
                    if self.backup_kept else "")
            notes.append(text + ")")
        if self.sprung:
            names = " and ".join(part.lower() for part in self.sprung)
            notes.append("the %s already %s a spring of its own (Make Spring), so Magic left %s out" % (
                names, "have" if len(self.sprung) > 1 else "has", "them" if len(self.sprung) > 1 else "it"))
        return notes


# ---------------------------------------------------------------- the whole thing
def _begin(rig):
    """A new record, with the copy of the action held by the rig (property ky_magic_backup)."""
    if rig.animation_data is None:
        rig.animation_data_create()
    animation = rig.animation_data
    action, slot = animation.action, animation.action_slot
    if action is not None and action.library is not None:
        raise MagicError("%s's animation comes from another file (linked), so Magic cannot change it. Nothing was "
                         "changed" % _name(rig))
    from setup_wizard.kyoushvi import walk_generator as walk
    record = {"schema": SCHEMA, "token": uuid.uuid4().hex[:12], "backup": "", "action": action.name if action else "",
              "slot": slot.identifier if slot is not None else "", "blend": walk.user_blend(rig),
              "created": action is None, "sealed": False, "parts": {}, "skipped": {}}
    if action is not None and slot is not None:
        backup = action.copy()
        backup.name = BACKUP_PREFIX + rig.name
        backup.use_fake_user = False   # the rig's pointer keeps it, so Append and Link bring it along
        if _TOKEN in backup:
            del backup[_TOKEN]
        rig[_BACKUP] = backup
        record["backup"] = backup.name
    return record


def _seal(rig, record):
    action = rig.animation_data.action if rig.animation_data is not None else None
    if action is not None:
        action[_TOKEN] = record["token"]
        record["sealed"] = True
        if not record.get("slot") and rig.animation_data.action_slot is not None:
            record["slot"] = rig.animation_data.action_slot.identifier


def _other_layers(rig):
    """Animate's layers other than Magic's breathing (Dance, Idle, ...): while one is there the action stays
    Combine, or it would override that layer on every channel it keys."""
    from setup_wizard.kyoushvi import anti_stiff
    return anti_stiff.other_layers(rig, TRACK)


def _settle_blend(rig, record, made):
    """Combine while a layer of Magic or any other Animate layer (Dance, Idle) needs it, else the blend type from
    before Magic."""
    animation = rig.animation_data
    if animation is None:
        return
    if "breathing" in made or (_motion_entry(record) or {}).get("layer") or _other_layers(rig):
        animation.action_blend_type = "COMBINE"
    else:
        animation.action_blend_type = record.get("blend", "REPLACE")


def _motion_entry(record):
    """The record's overlap and easing layer ({parts, inputs, source, skipped, and track, layer, bones, keys, pose,
    keep when a layer was written}), or None. Schema 3 (Q-04)."""
    entry = (record or {}).get("motion")
    return entry if isinstance(entry, dict) else None


_NOTHING = {"overlap": "nothing moves on the arms, chest or head",
            "easing": "no move of the upper body runs into a hard stop"}
_UNDO_ORDER = ("eyes", "blinks", "hair", "chest", "motion", "breathing")   # newest first: reverse of making order


class _FiledCollections:
    """Snapshot of a rig's bone collections before physics_bones.file_unfiled(), so Esc puts them back."""

    def __init__(self, rig):
        self.rig = rig
        data = rig.data if rig is not None else None
        if data is None or not hasattr(data, "collections"):
            self.names, self.bones = None, None
            return
        self.names = [c.name for c in data.collections]
        self.bones = {b.name: [c.name for c in b.collections] for b in data.bones}

    def restore(self):
        if self.names is None:
            return
        data = self.rig.data
        for name, wanted in self.bones.items():
            bone = data.bones.get(name)
            if bone is None:
                continue
            current = {c.name for c in bone.collections}
            target = set(wanted)
            if current == target:
                continue
            for coll in list(bone.collections):
                if coll.name not in target:
                    coll.unassign(bone)
            for cname in wanted:
                coll = data.collections.get(cname) or data.collections.new(cname)
                if cname not in current:
                    coll.assign(bone)
        kept = set(self.names)
        for coll in [c for c in data.collections if c.name not in kept]:
            data.collections.remove(coll)


def _check_legacy(rig, record):
    """Raise MagicError before changing anything when a pre-S1-40 Magic cannot be taken out."""
    name = record.get("backup") or ""
    if name and bpy.data.actions.get(name) is None:
        raise MagicError(_GONE % (_name(rig), name))
    animation = rig.animation_data
    action = animation.action if animation is not None else None
    if action is not None and action.library is not None:
        raise MagicError("%s's animation comes from another file (linked), so Magic cannot change it. Nothing was "
                         "changed" % _name(rig))


def _prepare(_scene, rig, wanted):
    """Set-up writes needed before hair stepping (rolled back on Esc via _FiledCollections): hair and clothes bones
    found by name go under Hair / Clothes (B-23). Face sliders are set up inside _blinks_make after the last yield."""
    if "hair" in wanted:
        from setup_wizard.kyoushvi import physics_bones
        physics_bones.file_unfiled(rig)


def _report_rollback(context, problems):
    from setup_wizard.kyoushvi import activity
    for problem in problems:
        activity.log(context, "WARNING", "Make Magic could not put back %s: %s" % (problem.what, problem.error),
                     problem.details)


def apply_steps(context, rig, start, end, parts=PARTS, strength=1.0):
    """Make Magic over [start, end], or update it, as job steps (`yield from` it; apply() runs it right here): only
    the parts whose settings changed are made again, on the current animation (D-15). Returns an Outcome. Raises
    MagicError before changing anything when it cannot keep its promise (see the module docstring).

    Before the first write: records are verified. From the first write on the rig is held by a character.Transaction
    plus _FiledCollections, _Retired tracks and deferred action removals: stopped at any yield (Esc) or failed,
    everything (keys, layers, records, backup copy, bone collections, blend, legacy Magic) is put back bit for bit."""
    scene = context.scene
    outcome = Outcome()
    record = record_of(rig)
    legacy = record is not None and is_legacy(record)
    if legacy:
        _check_legacy(rig, record)
    elif record is not None:
        _check(rig, record)
        outcome.fresh = False
    wanted = [part for part in PARTS if part in parts]
    inputs = {part: _inputs(scene, rig, part, start, end, strength, wanted=wanted) for part in PARTS}
    actions_before = {action.as_pointer() for action in bpy.data.actions}
    filed = _FiledCollections(rig)
    held = character.Transaction(context, [rig], "Make Magic").begin()
    retired = _Retired(rig)
    deferred_actions = []   # [(action, old_use_fake_user)] to delete only after the last yield
    try:
        if legacy:
            back, kept, outcome.backup_kept = _legacy_undo(
                context, rig, record, retire=retired, defer_remove=deferred_actions)
            outcome.legacy = (back, kept)
            record = None
        _prepare(scene, rig, wanted)
        outcome = yield from _apply_held(context, rig, start, end, wanted, inputs, strength, record, outcome,
                                         retired, deferred_actions)
    except BaseException:   # Esc (GeneratorExit at a step) or an error: the rig as it was before the press
        problems = held.rollback()
        retired.restore()
        filed.restore()
        for action_name, was_fake in deferred_actions:
            action = bpy.data.actions.get(action_name)
            if action is not None:
                action.use_fake_user = was_fake
        # Transaction._remove_new_actions ran before restore_parts dropped rig[_BACKUP]; clean up newly created copies.
        for action in [a for a in bpy.data.actions if a.as_pointer() not in actions_before]:
            if action.library is None and action.users == 0:
                bpy.data.actions.remove(action)
        _report_rollback(context, problems)
        raise
    held.close()
    return outcome


def _put_back_in_place(rig, record, in_place, outcome):
    """A Magic from before Q-04 (schema 2) moved and eased the user's keys where they are: put them back exactly
    (as Undo Magic does). Overlap and easing are a layer from now on."""
    made = record["parts"]
    saved = _saved_curves(rig, backup_of(rig, record), record.get("slot", ""))
    shifts = _decode_shifts(made.get("overlap")) if "overlap" in in_place else {}
    eased = _decode_eased(made.get("easing")) if "easing" in in_place else {}
    tally = {"blocked": 0, "lost": 0}
    _run_easing(rig, saved, eased, {}, shifts, tally)
    _run_overlap(rig, saved, shifts, {}, tally)
    _polish(rig, saved, set(shifts) | set(eased))
    outcome.blocked += tally["blocked"]
    outcome.lost += tally["lost"]
    for part in in_place:
        made.pop(part, None)


def _apply_held(context, rig, start, end, wanted, inputs, strength, record, outcome, retire, deferred_actions=()):
    scene = context.scene
    if record is None:
        record = _begin(rig)
    made = record.setdefault("parts", {})
    backup = backup_of(rig, record)
    if backup is not None:
        record["backup"] = backup.name   # renamed in the Outliner: migrate.py finds the copy by this name
    yield jobs.Progress(0, 0, "Magic: getting ready")

    # 1. keys a Magic from before Q-04 changed in place go back where they were
    in_place = [part for part in _IN_PLACE if isinstance(made.get(part), dict) and "curves" in made[part]]
    if in_place:
        _put_back_in_place(rig, record, in_place, outcome)
    motion_wanted = [part for part in _MOTION if part in wanted]
    motion = _motion_entry(record)
    if motion is None and in_place:
        motion = {"parts": in_place, "inputs": None, "old": True}   # made again as a layer below

    # 2. what changed is taken out, newest first; the motion layer too when the breathing under it changes
    changed = {part for part in _REBUILT
               if part in made and (part not in wanted or made[part]["inputs"] != inputs[part])}
    redo_motion = motion is not None and (
        "breathing" in changed or motion.get("parts") != motion_wanted or motion.get("inputs") != inputs["overlap"]
        or motion.get("old") or motion.get("source") != source_print(rig))
    for part in _UNDO_ORDER:
        if part == "motion":
            if redo_motion:
                if motion.get("layer"):
                    _motion_remove(context, rig, motion, retire)
                record.pop("motion", None)
                for name in _MOTION:
                    if name in motion.get("parts", ()) and name not in motion_wanted:
                        outcome.removed.append(name)
                    made.pop(name, None)
            continue
        if part in changed:
            _REMOVE[part](context, rig, made.pop(part), retire=retire)
            if part not in wanted:
                outcome.removed.append(part)

    # 3. made in order: breathing (under the motion layer), overlap and easing, chest, hair, blinks, eyes
    finishing_yielded = False
    for part in ("breathing", "motion", "chest", "hair", "blinks", "eyes"):
        if part == "motion":
            if motion is not None and not redo_motion:
                for name in motion.get("parts", ()):
                    if name in made:
                        outcome.kept.append(name)
                        outcome.done[name] = made[name].get("done", 0)
                    else:
                        outcome.skipped[name] = motion.get("skipped", {}).get(name, _NOTHING[name])
            elif motion_wanted:
                yield jobs.Progress(0, 0, "Magic: reading pose")
                yield from _make_motion(scene, rig, start, end, strength, motion_wanted, inputs, record, outcome)
            continue
        if part not in wanted:
            continue
        if part in made:
            outcome.kept.append(part)
            outcome.done[part] = made[part].get("done", 0)
            continue
        entry = {"inputs": inputs[part]}
        if part == "breathing":
            yield jobs.Progress(0, 0, "Magic: breathing")
        elif part == "hair":
            yield jobs.Progress(0, 0, "Magic: preparing hair")
        elif part in ("blinks", "eyes") and not finishing_yielded:
            finishing_yielded = True
            yield jobs.Progress(0, 0, "Magic: finishing")
        if part == "breathing":   # an orphan breathing layer is retired, not deleted: Esc brings it back
            done, reason = yield from _breathing_steps(scene, rig, start, end, strength, entry, retire=retire)
        elif part == "eyes":
            done, reason = _eyes_make(context, rig, start, end, strength, entry)
        elif part in _STEPPED:
            done, reason = yield from _MAKE[part](scene, rig, start, end, strength, entry)
        else:
            done, reason = _MAKE[part](scene, rig, start, end, strength, entry)
        outcome.done[part] = done
        if done:
            entry["done"] = done
            made[part] = entry
            outcome.made.append(part)
            outcome.sprung.extend(entry.get("sprung") or ())   # e.g. the clothes made, the sprung hair left out
        else:
            outcome.skipped[part] = reason

    # 4. after the last step: the layers taken out go for good, the record is written
    retire.drop()
    for action_name, _was_fake in deferred_actions:
        action = bpy.data.actions.get(action_name)
        if action is not None:
            action.use_fake_user = False
            if action.users == 0 and action.library is None:
                bpy.data.actions.remove(action)
    motion = _motion_entry(record)
    if motion is not None:
        motion["source"] = source_print(rig)
    _settle_blend(rig, record, made)
    record.update(start=int(start), end=int(end), skipped=outcome.skipped, schema=SCHEMA)
    _seal(rig, record)
    _save(rig, record)
    scene.frame_set(scene.frame_current)
    return outcome


def _make_motion(scene, rig, start, end, strength, parts, inputs, record, outcome):
    """`yield from` it: the overlap and easing layer (Q-04) for `parts`, written into the record."""
    built, reason = yield from _motion_steps(scene, rig, start, end, strength, parts)
    entry = {"parts": list(parts), "inputs": inputs["overlap"], "skipped": {}}
    if built is not None and built.channels:
        _motion_write(rig, built, start, entry)
    made = record["parts"]
    for part in parts:
        done = 0
        if built is not None and entry.get("layer"):
            done = built.followed if part == "overlap" else built.eased_moves
        outcome.done[part] = done
        if done:
            made[part] = {"inputs": inputs[part], "done": done, "layer": entry["layer"]}
            outcome.made.append(part)
        else:
            entry["skipped"][part] = outcome.skipped[part] = reason or _NOTHING[part]
    if built is not None:
        entry.update(lag=round(built.most_lag, 2), dense=sorted(built.dense))
    record["motion"] = entry


def apply(context, rig, start, end, parts=PARTS, strength=1.0):
    """apply_steps() run to the end right here (inside a running job: as part of it). Returns an Outcome. Raises
    MagicError before changing anything when it cannot keep its promise."""
    return jobs.run_sync(apply_steps(context, rig, start, end, parts, strength), context=context)


def make_magic(context, rig, start, end, parts=PARTS, strength=1.0):
    """Apply Magic over [start, end] (or update it). Returns {part: what was done} and {part: why it was skipped}."""
    outcome = apply(context, rig, start, end, parts, strength)
    return outcome.done, outcome.skipped


def undo_magic(context, rig):
    """Take out what Magic did and put back what it changed; work made after Magic stays. Returns an Outcome, or
    False when there was no Magic. Raises MagicError (nothing changed) when the copy is gone or the action was
    replaced."""
    record = record_of(rig)
    if not record:
        return False
    outcome = Outcome()
    if is_legacy(record):
        back, kept, outcome.backup_kept = _legacy_undo(context, rig, record)
        outcome.legacy = (back, kept)
        context.scene.frame_set(context.scene.frame_current)
        return outcome
    _check(rig, record)
    made = record.get("parts", {})
    backup = backup_of(rig, record)
    saved = _saved_curves(rig, backup, record.get("slot", ""))
    for part in _UNDO_ORDER:
        if part == "motion":
            motion = _motion_entry(record)
            if motion is not None and motion.get("layer"):
                _motion_remove(context, rig, motion)
            continue
        if part in made:
            _REMOVE[part](context, rig, made[part])
            outcome.removed.append(part)
    shifts = _decode_shifts(made.get("overlap"))      # schema 2: keys moved and eased in place
    eased = _decode_eased(made.get("easing"))
    tally = {"blocked": 0, "lost": 0}
    _run_easing(rig, saved, eased, {}, shifts, tally)
    _run_overlap(rig, saved, shifts, {}, tally)
    outcome.blocked, outcome.lost = tally["blocked"], tally["lost"]
    outcome.removed += [part for part in _MOTION if part in made]
    _polish(rig, saved, set(shifts) | set(eased))
    _settle_blend(rig, {"blend": record.get("blend", "REPLACE")}, {})
    _end(rig, record, keep_backup=False)
    context.scene.frame_set(context.scene.frame_current)
    return outcome


def clear_eyes(context, rig):
    """Take out only Magic's automatic eyeball glances without touching blinks or other Magic layers (W-03).
    Restores the eye control's pre-Magic unkeyed pose; cleans up Magic's record if eyes was its only part.
    Returns keys removed."""
    record = record_of(rig)
    made = record.get("parts", {}) if (record and not is_legacy(record)) else {}
    entry = made.pop("eyes", None) if isinstance(made, dict) else None
    removed = keyops.clear_owned(rig, FEATURES["eyes"]).removed
    if entry is not None:
        _put_pose(rig, entry.get("pose"))
        if isinstance(record.get("skipped"), dict):
            record["skipped"].pop("eyes", None)
        motion = _motion_entry(record)
        has_other = bool(made) or (motion is not None and bool(motion.get("layer")))
        if not has_other:
            _settle_blend(rig, {"blend": record.get("blend", "REPLACE")}, {})
            _end(rig, record, keep_backup=False)
            from setup_wizard.kyoushvi import results
            results.forget(rig, results.MAGIC)
        else:
            _seal(rig, record)
            _save(rig, record)
    rig.update_tag()
    context.scene.frame_set(context.scene.frame_current)
    return removed


def _end(rig, record, keep_backup):
    """Magic is gone from the rig: its copy (removed, or kept as a normal action), its token, its record."""
    animation = rig.animation_data
    backup = backup_of(rig, record)
    if _BACKUP in rig.keys():
        del rig[_BACKUP]
    if backup is not None:
        if keep_backup:
            backup.use_fake_user = True
        elif backup.users == 0 and backup.library is None:
            bpy.data.actions.remove(backup)
    action = animation.action if animation is not None else None
    if action is not None and _TOKEN in action:
        del action[_TOKEN]
    if (not keep_backup and record.get("created") and action is not None and action.library is None
            and not sum(len(bag.fcurves) for layer in action.layers for strip in layer.strips
                        for bag in strip.channelbags)):
        animation.action = None   # Magic made this action and nothing is left in it
        if action.users == 0:
            bpy.data.actions.remove(action)
    if _RECORD in rig:
        del rig[_RECORD]
    rig.update_tag()


def forget_magic(context, rig):
    """Keep the animation as it is and stop tracking Magic: its layers come out (breathing, overlap and easing, with
    the pose keys they kept and their unkeyed pose), its other keys become normal keys, the copy from before Magic
    stays as a normal action. Returns the copy's name."""
    from setup_wizard.kyoushvi import anti_stiff
    try:
        record = record_of(rig) or {}
    except MagicError:
        record = {}   # unreadable: there is nothing in it to follow
    made = record.get("parts", {}) if isinstance(record.get("parts"), dict) else {}
    motion = _motion_entry(record)
    if motion is not None and motion.get("layer"):
        _motion_remove(context, rig, motion)
    else:
        _remove_tracks(rig, MOTION_TRACK, _layer_names())
    breathing = made.get("breathing") or {}
    if breathing.get("idle") or (not breathing and anti_stiff.owner_of(rig) == "magic"):
        anti_stiff.remove_magic_layer(rig)
    else:
        _remove_tracks(rig, breathing.get("track", TRACK),
                       {breathing.get("layer", "")} if breathing else _layer_names())
        if breathing:
            _put_pose(rig, breathing.get("pose"))
    action = rig.animation_data.action if rig.animation_data is not None else None
    if action is not None and action.library is None:
        for feature in FEATURES.values():
            keyops.forget(rig, feature)
    backup = backup_of(rig, record)
    name = backup.name if backup is not None else ""
    if rig.animation_data is not None and not _other_layers(rig):
        rig.animation_data.action_blend_type = record.get("blend", "REPLACE")
    _end(rig, record, keep_backup=True)
    from setup_wizard.kyoushvi import results
    results.forget(rig, results.MAGIC)
    context.scene.frame_set(context.scene.frame_current)
    return name


# ---------------------------------------------------------------- Magic made before S1-40
class _LegacyChannels:
    """The channels an older Magic changed, and how it changed them."""

    def __init__(self, rig):
        from setup_wizard.kyoushvi import chest_bounce, face_sliders, sway_spring
        self.shifted = set(_depths(rig))
        baked = [bone for target in ("HAIR", "CLOTHES") for chain in sway_spring.chains(rig, target) for bone in chain]
        self.baked = keyops.transform_matcher(baked + list(chest_bounce.chest_bones(rig)))
        blink = blink_key(rig)
        self.blink = face_sliders.slider_path(rig, face_sliders.prop_name(blink)) if blink else None
        self.keep = keyops.transform_matcher([n for n in _BREATHERS if n in rig.pose.bones], props=_POSE_PROPS)
        self.linear, self.bezier = _codes("interpolation")["LINEAR"], _codes("interpolation")["BEZIER"]

    def moved(self, path):
        name, rest = keyops.split_bone_path(path)
        return name in self.shifted and rest.startswith(".")

    def touched(self, path):
        """Whether the older Magic could have changed this channel at all."""
        return (self.moved(path) or bool(_UPPER_BODY.match(path)) or self.baked(path) or path == self.blink
                or self.keep(path))

    def change(self, path, live, saved, start, end):
        """Whether the difference between the live curve and the copy is the older Magic's own doing."""
        if live is None:
            return False                      # deleted after Magic: the user's doing
        if saved is None:                     # a curve the older Magic made
            xs = _xs(live)
            if self.baked(path) or path == self.blink:
                return all(start - 1 - _EPS <= x <= end + 1 + _EPS for x in xs)
            return self.keep(path) and len(xs) == 1 and abs(xs[0] - start) <= _EPS
        eased = bool(_UPPER_BODY.match(path))
        if (self.moved(path) or eased) and self._shifted_eased(live, saved, eased):
            return True
        if self.baked(path) or path == self.blink:
            return self._same_outside(live, saved, start - 1, end + 1)
        return False

    def _shifted_eased(self, live, saved, eased):
        a, b = _table(live), _table(saved)
        count = len(b["interpolation"])
        if not count or count != len(a["interpolation"]):
            return False
        shift = a["co"][0] - b["co"][0]
        if shift < -1e-3 or abs(shift - round(shift)) > 1e-3:
            return False
        for k in range(count):
            frame, value = a["co"][2 * k] - b["co"][2 * k], a["co"][2 * k + 1] - b["co"][2 * k + 1]
            if abs(frame - shift) > 1e-3 or abs(value) > 1e-5:
                return False
            now, then = a["interpolation"][k], b["interpolation"][k]
            if now != then and not (eased and then == self.linear and now == self.bezier):
                return False
        return True

    @staticmethod
    def _same_outside(live, saved, lo, hi):
        def outside(curve):
            co = _table(curve)["co"]
            return [(co[2 * k], co[2 * k + 1]) for k in range(len(co) // 2) if not lo - _EPS <= co[2 * k] <= hi + _EPS]
        a, b = outside(live), outside(saved)
        return len(a) == len(b) and all(abs(x1 - x2) <= 1e-3 and abs(y1 - y2) <= 1e-5
                                        for (x1, y1), (x2, y2) in zip(a, b))


def _rest(rig, paths):
    """Channels nothing animates any more go back to rest (what the older Undo Magic did)."""
    animated = _animated_paths(rig)
    for path in paths:
        if path in animated:
            continue
        name, rest = keyops.split_bone_path(path)
        bone = rig.pose.bones.get(name) if name else None
        if bone is not None and rest in (".location", ".rotation_quaternion", ".rotation_euler"):
            if rest == ".location":
                bone.location = (0.0, 0.0, 0.0)
            else:
                bone.rotation_quaternion, bone.rotation_euler = (1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            continue
        match = re.match(r'^\["([^"]+)"\]$', rest or "")
        holder = bone if bone is not None else (rig if name is None else None)
        if match is not None and holder is not None:
            key = keyops.unescape_identifier(match.group(1))
            if key in holder.keys():
                holder[key] = 0.0


def _legacy_undo(context, rig, record, retire=None, defer_remove=None):
    """Take out a Magic made before S1-40 without losing work made after it. Returns (curves put back, [curve keys
    kept as they are], the name the copy is kept under or ''). Raises MagicError before any change when the copy is
    gone. retire / defer_remove: inside a job, delay destructive track/action deletion until commit so Esc restores."""
    scene = context.scene
    _check_legacy(rig, record)
    name = record.get("backup") or ""
    backup = bpy.data.actions.get(name) if name else None
    animation = rig.animation_data
    action = animation.action if animation is not None else None
    start = int(record.get("start", scene.frame_start))
    end = int(record.get("end", scene.frame_end))
    _remove_tracks(rig, TRACK, _layer_names(), retire=retire)
    slot = animation.action_slot if animation is not None else None
    live = _live_curves(rig) if action is not None else {}
    saved = _saved_curves(rig, backup, slot.identifier if slot is not None else "")
    channels = _LegacyChannels(rig)
    back, kept, later = [], [], []   # the older Magic's; on its channels but changed since; the user's own
    for key in sorted(set(live) | set(saved)):
        curve, source = live.get(key), saved.get(key)
        if curve is not None and source is not None and _same_keys(curve, source):
            continue
        if channels.change(key[0], curve, source, start, end):
            back.append(key)
        else:
            (kept if channels.touched(key[0]) else later).append(key)
    gone = [key[0] for key in back if key not in saved]
    if action is not None and slot is not None and backup is not None and not kept and not later:
        # Nothing was made after Magic: the copy as it was, key ledger included, in the same action.
        keyops.put_back(keyops.Hold(rig, action, slot.handle, backup, frozenset(item.handle for item in action.slots)))
    elif action is not None:
        doomed = {key for key in back if key not in saved}
        if doomed:
            keyops.remove_fcurves(rig, lambda curve: (curve.data_path, curve.array_index) in doomed)
        for key in back:
            if key in saved:
                _copy_keys(live[key], saved[key])
    _rest(rig, gone)
    if animation is not None:
        if not _other_layers(rig):
            animation.action_blend_type = record.get("blend", "REPLACE")
        if action is not None and backup is None and record.get("created", not record.get("action")) and \
                not keyops.fcurves(rig):
            animation.action = None   # the older Magic made this action and nothing of the user's is in it
    kept_as = ""
    if backup is not None:
        if kept:
            backup.use_fake_user = True
            kept_as = backup.name
        elif defer_remove is not None:
            defer_remove.append((backup.name, backup.use_fake_user))
        else:
            backup.use_fake_user = False
            if backup.users == 0 and backup.library is None:
                bpy.data.actions.remove(backup)
    if _RECORD in rig:
        del rig[_RECORD]
    rig.update_tag()
    return len(back), kept, kept_as


# ---------------------------------------------------------------- Blender glue
def _list(parts):
    return ", ".join(_LABELS[part] for part in parts)


def summary(outcome, start, end):
    """The Activity line of a Make or Update."""
    skipped = "; skipped: " + ", ".join("%s (%s)" % (_LABELS[p], why) for p, why in outcome.skipped.items()) \
        if outcome.skipped else ""
    notes = "".join("; " + note for note in outcome.notes())
    if outcome.fresh:
        made = [p for p in PARTS if p in outcome.made]
        return "Magic on frames %d-%d: %s%s%s" % (start, end, _list(made) or "nothing to change", skipped, notes)
    if not outcome.made and not outcome.removed:
        return "Magic is already up to date on frames %d-%d: nothing changed%s%s" % (start, end, skipped, notes)
    text = "Magic updated on frames %d-%d: made again %s" % (start, end, _list(outcome.made) or "nothing")
    if outcome.removed:
        text += "; taken out %s" % _list(outcome.removed)
    if outcome.kept:
        text += "; kept as they were %s" % _list(outcome.kept)
    return text + ". What you made after Magic stays" + skipped + notes


class KYOUSHVI_OT_Magic(Operator):
    bl_idname = "kyoushvi.magic"
    bl_label = "Make Magic"
    bl_description = ("Make your finished animation look alive in one click: arms and head follow through and "
                      "settle softly into their stops, the body breathes, hair, clothes and chest follow the "
                      "motion, and the eyes blink. Arms, head and easing go on a layer on top of your keys; hair, "
                      "clothes and chest keys inside Magic's frames are replaced until Undo Magic puts yours back. "
                      "The status bar shows how far it got; Esc stops it and changes nothing. Pressed again after a "
                      "change, it remakes only the parts whose settings changed and keeps what you animated since. "
                      "Undo Magic takes out only what Magic added")
    # "UNDO": one undo step for execute() (scripts) and the Activity hint "Undo Magic in the header" (activity.py
    # reads bl_options). A click runs as a job, which pushes its own undo step when it is done: invoke() then
    # returns CANCELLED, so Blender pushes no empty step of its own at the click (jobs.py, rules for jobs).
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return character.poll_rig(cls, context) is not None

    def invoke(self, context, _event):
        from setup_wizard.kyoushvi import activity, rig_settings
        try:   # the panel shows the character the button works on (results.py does this before an execute())
            rig_settings.sync(context.scene, getattr(context, "view_layer", None))
        except Exception as error:  # noqa: BLE001 - the button still works with the panel as it is; say so
            activity.log_exception(context, "Animate could not load the picked character's settings into the panel "
                                            "(%s); Make Magic uses the panel as it is" % error, error)
        if not jobs.can_run_modal(context):
            return self.execute(context)   # no window to run a job in: to the end now, one undo step (bl_options)
        result = self._run(context, job=True)
        if "FINISHED" in result and jobs.active() is not None:
            # The job runs on and pushes its own "Make Magic" undo step when it is done (none when Esc stops it).
            # FINISHED here would make Blender push a second, empty step now, before any work.
            return {"CANCELLED"}
        return result

    @registry.after_make(registry.MAGIC)
    @character.transaction
    def execute(self, context):
        return self._run(context, job=False)   # results.py notes the result after execute()

    def _run(self, context, job):
        scene = context.scene
        rig = find_rig(context)
        parts = [p for p in PARTS if getattr(scene, "ky_magic_" + p)]
        if not parts:
            self.report({"WARNING"}, "Every part of Magic is switched off: switch some on in Make it alive")
            return {"CANCELLED"}
        start, end, strength = scene.frame_start, scene.frame_end, scene.ky_magic_strength
        try:
            record = record_of(rig)
            if record:
                if is_legacy(record):
                    _check_legacy(rig, record)
                else:
                    _check(rig, record)
        except MagicError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        if job:
            return jobs.start(context, magic_job(context, rig, start, end, parts, strength), operator=self)
        try:
            outcome = jobs.run_sync(apply_steps(context, rig, start, end, parts, strength), context=context)
        except MagicError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        except jobs.Busy:
            self.report({"WARNING"}, jobs.busy_text())
            return {"CANCELLED"}
        self.report({"INFO"}, summary(outcome, start, end))
        return {"FINISHED"}


def magic_job(context, rig, start, end, parts=PARTS, strength=1.0, *, record=True):
    """The Make / Update Magic job (ROADMAP-10 S1-03, FIX.md): apply_steps() one small step at a time, with its
    progress in the status bar; Esc at any step leaves the file as it was. record: note the result for the panel in
    the commit (a click; an execute() is noted by results.py)."""
    def commit(commit_context, outcome):
        if record:
            from setup_wizard.kyoushvi import results
            results.made(commit_context, results.MAGIC)
        return outcome

    return jobs.Job("Make Magic", apply_steps(context, rig, start, end, parts, strength), commit=commit,
                    summary=lambda outcome: summary(outcome, start, end), total=end - start + 1,
                    text="Magic: getting ready")


class KYOUSHVI_OT_UndoMagic(Operator):
    bl_idname = "kyoushvi.undo_magic"
    bl_label = "Undo Magic"
    bl_description = ("Take out what Magic added (breathing, overlap, easing, hair, chest, blinks, eyes) and put back "
                      "what it changed. Keys, lipsync and motions you made after Magic stay")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and _RECORD in rig

    @registry.after_clear(registry.MAGIC)
    @character.transaction
    def execute(self, context):
        try:
            outcome = undo_magic(context, find_rig(context))
        except MagicError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        notes = "".join("; " + note for note in outcome.notes()) if outcome else ""
        if outcome and (outcome.blocked or outcome.lost):
            self.report({"WARNING"}, "Magic taken out, what you made after it stays%s" % notes)
        else:
            self.report({"INFO"}, "Magic taken out: the animation is back as it was before Magic, with what you "
                        "made after it%s" % notes)
        return {"FINISHED"}


class KYOUSHVI_OT_ClearMagicEyes(Operator):
    bl_idname = "kyoushvi.clear_magic_eyes"
    bl_label = "Clear Eye Glances"
    bl_description = ("Remove only Magic's automatic eyeball glances and restore the eye control pose, "
                      "without touching blinks or any other Magic layer")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        if rig is None:
            return False
        if keyops.owned(rig, FEATURES["eyes"]):
            return True
        record = record_of(rig)
        return bool(record and not is_legacy(record) and "eyes" in (record.get("parts") or {}))

    @character.transaction
    def execute(self, context):
        rig = find_rig(context)
        removed = clear_eyes(context, rig)
        self.report({"INFO"}, "Cleared %d eye glance keys (blinks and other Magic layers stay)" % removed)
        return {"FINISHED"}


class KYOUSHVI_OT_ForgetMagic(Operator):
    bl_idname = "kyoushvi.forget_magic"
    bl_label = "Forget Magic"
    bl_description = ("Keep the animation as it is and stop tracking Magic on this character: its keys stay as "
                      "normal keys, only its breathing layer comes out. Use it when Update or Undo Magic cannot run "
                      "(its safety copy is gone); you can then make Magic again")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and _RECORD in rig

    @character.transaction
    def execute(self, context):
        name = forget_magic(context, find_rig(context))
        kept = " The copy from before Magic is kept as action '%s'." % name if name else ""
        self.report({"INFO"}, "Magic forgotten: the keys stay as they are, its breathing layer is out.%s" % kept)
        return {"FINISHED"}


def draw_problem(layout, context):
    """A red box with Forget Magic when Update and Undo Magic cannot run (the copy is gone, the action replaced).
    Draws nothing otherwise. For the Make it alive section, under the Magic button. Returns True when drawn."""
    from setup_wizard.kyoushvi import activity
    rig = find_rig(context)
    text = problem(rig)
    if not text:
        return False
    box = layout.box()
    activity.draw_wrapped(box, context, "ERROR", text, alert=True)
    box.operator(KYOUSHVI_OT_ForgetMagic.bl_idname, icon="UNLINKED")
    return True


def draw_eyes_options(layout, context):
    """Settings for Magic's automatic eyeball glances (W-03), drawn inside Make it alive > More."""
    scene = context.scene
    rig = find_rig(context)
    box = layout.box()
    row = box.row(align=True)
    # The Eyes switch lives here, not next to Blinks: a fourth toggle broke the Polish tab's 12-control budget and
    # truncated the row at 280 px (u_02 U02-8, U02-11). Still its own setting, apart from Blinks (W-03).
    row.prop(scene, "ky_magic_eyes", text="Eye Glances", icon="HIDE_OFF")
    has_eyes = rig is not None and (
        bool(keyops.owned(rig, FEATURES["eyes"]))
        or "eyes" in ((record_of(rig) or {}).get("parts") or {}))
    if has_eyes:
        row.operator(KYOUSHVI_OT_ClearMagicEyes.bl_idname, text="Clear Eyes", icon="TRASH")
    col = box.column(align=True)
    col.active = bool(getattr(scene, "ky_magic_eyes", True))
    col.prop(scene, "ky_magic_eyes_gap")
    col.prop(scene, "ky_magic_eyes_reach", slider=True)
    col.prop(scene, "ky_magic_eyes_center_blink")


_CLASSES = (KYOUSHVI_OT_Magic, KYOUSHVI_OT_UndoMagic, KYOUSHVI_OT_ClearMagicEyes, KYOUSHVI_OT_ForgetMagic)
_SCENE_PROPERTIES = {
    "ky_magic_overlap": bpy.props.BoolProperty(
        name="Overlap", default=True,
        description="Chest, neck and head, and shoulder, arm and hand follow a little later"),
    "ky_magic_easing": bpy.props.BoolProperty(
        name="Smooth Easing", default=True,
        description="Linear (robotic) moves of the upper body start and stop softly. Feet and root are left alone"),
    "ky_magic_breathing": bpy.props.BoolProperty(
        name="Breathing & Micro-motion", default=True,
        description="The chest and shoulders breathe and the head moves a tiny bit, so held poses stay alive"),
    "ky_magic_hair": bpy.props.BoolProperty(
        name="Hair & Cloth", default=True,
        description="Hair and clothes follow the movement (spring, with body collision)"),
    "ky_magic_chest": bpy.props.BoolProperty(
        name="Chest", default=True, description="The chest follows the body's movement (Chest Bounce)"),
    "ky_magic_blinks": bpy.props.BoolProperty(
        name="Blinks", default=True,
        description="The eyes blink every few seconds (skipped if you already animated blinks)"),
    "ky_magic_eyes": bpy.props.BoolProperty(
        name="Eyes", default=True,
        description="Small automatic eyeball glances (saccades), separate from blinks "
                    "(skipped if you already animated the eyes)"),
    "ky_magic_eyes_gap": bpy.props.FloatProperty(
        name="Glance Every", default=_GLANCE_GAP_DEFAULT, min=0.4, max=8.0, unit="TIME_ABSOLUTE",
        precision=2, step=10,
        description="Average seconds between small eyeball glances (holds vary naturally around this)"),
    "ky_magic_eyes_reach": bpy.props.FloatProperty(
        name="Glance Reach", default=_GLANCE_REACH_DEFAULT, min=0.03, max=0.60, subtype="FACTOR",
        precision=2,
        description="How far the eyes glance, as a share of a full 25-degree look"),
    "ky_magic_eyes_center_blink": bpy.props.BoolProperty(
        name="Center on Blink", default=True,
        description="Bring the eyes back to center during each blink (off: glances ignore blinks)"),
    "ky_magic_strength": bpy.props.FloatProperty(
        name="Magic Strength", default=1.0, min=0.0, max=2.0,
        description="How strong the overlap, breathing and head motion are"),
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
