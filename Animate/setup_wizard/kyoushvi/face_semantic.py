# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Semantic face layer: the face by meaning, the same buttons on every game (ROADMAP-10 Q-16).

Audit SECONDARY-05, PRODUCT-09: the face was a raw list of 38-235 game shape keys (TD_BeanieEye, EB_happy_01,
真面目), with no way to aim the eyes and blinks only inside Magic. This layer adds, in Face & mouth:
- Face controls: about two dozen controls by meaning (Blink, Wink left, Happy eyes, Brows up, Look left, Smile,
  ...), found on each game under its own key names (character_profile.FACE_CONTROLS for the eyes, brows and look;
  mouth_shapes.EXPRESSIONS for the mouth). The panel shows each with a plain name over the character's own slider,
  so nothing new is stored: a control is the face slider of its key (face_sliders.py).
- Face expressions: 8 whole-face presets (Happy, Laugh, Sad, Angry, Surprised, Smug, Wink, Sleepy), each a recipe
  of controls. One click sets every expression slider (the others go to 0) and, with Key on, keys them at the
  current frame as the user's own keys (keyops, no feature), like the mouth buttons. Clicking the lit one again
  takes it off. A control the character lacks is replaced by a near one (FALLBACK: half-closed eyes are a half
  blink) or left out; an expression whose first control is missing is not drawn.
- Eyes (Make Eyes / Update / Clear): standalone Auto blink (a blink every 60/rate seconds on average, seeded per
  character, timed in seconds: close 0.07 s, hold 0.03 s, open 0.13 s), Eye darts (small quick eye movements:
  1.5-5 degrees, done within 0.04 s, every 0.8-2.5 s) and Look at (the camera or an object, per frame, whatever the
  head does). The gaze goes through the character's own eye control, probed as Copy Motion does (eye_gaze.writer:
  WuWa EyeTracker over Pupil_* keys, NTE CTRL-Eye-Aim over look_* keys, Endfield and PMX-on-Endfield
  Eye-Track-Master turning the eyeballs; look keys' sliders on a face without a control). Keys are sparse (D-5): a
  blink is 4 keys, a dart 2, a look-at only where it bends (within 0.005 of a full look). Blink keys belong to
  keyops feature "face.blink", gaze keys to "face.gaze"; the gaze keys cover the user's own gaze keys in the frames
  they span (displaced, not deleted), and Clear Eyes gives every one of them back exactly. Your own blinks, or
  Magic's, are never covered: blinks are then skipped and the report says why.
Spec: docs/kyoushvi/specs/Q-16.md.
"""
import json
import math
import random

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, PointerProperty, StringProperty
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import (activity, autokey, bake, character, character_profile, eye_gaze, face_sliders, jobs,
                                   keyops, mouth_shapes, rig_settings, timebase)

BLINK_FEATURE = "face.blink"   # keyops owners of the Eyes keys: Clear and Update remove exactly these
GAZE_FEATURE = "face.gaze"
RECORD = "ky_face_eyes"        # on the rig: JSON of what Make Eyes made last, and with which settings
MAGIC_BLINKS = "magic.blinks"  # Magic's own blink keys (magic.FEATURES): Auto blink never covers them
ON = 0.02                      # a slider above this counts as used (the lit expression button)

# ---------------------------------------------------------------- controls
MOUTH = tuple((entry[0], "MOUTH_" + entry[0], entry[1], entry[2]) for entry in mouth_shapes.EXPRESSIONS)
_MOUTH_ID = {expression_id: control_id for expression_id, control_id, _text, _tip in MOUTH}


def controls_for(names, game=""):
    """{control id: (key, ...)} of every semantic control a character with these face keys has: the eye, brow and
    look controls (character_profile), the surprised mouth, and the mouth expressions as MOUTH_<id>. No bpy data."""
    found = {}
    for control_id, keys in mouth_shapes.expressions_for(names, game).items():
        found[_MOUTH_ID.get(control_id, control_id)] = tuple(keys)
    return found


def label(control_id):
    """The plain name of a control for the panel ("Brows up", "Smile")."""
    entry = character_profile.CONTROL.get(control_id)
    if entry is not None:
        return entry[1]
    return next((text for _id, cid, text, _tip in MOUTH if cid == control_id), control_id.title())


def tooltip(control_id):
    entry = character_profile.CONTROL.get(control_id)
    if entry is not None:
        return entry[3]
    return next((tip for _id, cid, _text, tip in MOUTH if cid == control_id), "")


def group_of(control_id):
    entry = character_profile.CONTROL.get(control_id)
    return entry[2] if entry is not None else "MOUTH"


_cache = {}


def controls(rig):
    """controls_for the character's face sliders (cached: the panel asks on every redraw), or {}."""
    if rig is None or not face_sliders.is_set_up(rig):
        return {}
    key = (tuple(face_sliders.names(rig)), character_profile.game_of(rig))
    if key not in _cache:
        if len(_cache) > 16:
            _cache.clear()
        _cache[key] = controls_for(*key)
    return _cache[key]


_label_cache = {}


def slider_labels(rig):
    """{shape key: plain label} of the character's face sliders (U-04): the Q-16 control names first (Blink, Look
    left, Smile: the controls this character uses, mouth expressions included), then the per-game reading of
    character_profile.face_labels; "" where no rule knows the key (the raw name stays). Cached per key list."""
    if rig is None or not face_sliders.is_set_up(rig):
        return {}
    names, game = tuple(face_sliders.names(rig)), character_profile.game_of(rig)
    key = (names, game)
    if key not in _label_cache:
        if len(_label_cache) > 16:
            _label_cache.clear()
        known = {}
        for control_id, keys in controls(rig).items():
            for index, shape in enumerate(keys):
                # a key in two controls (WuWa M_Smile_L: Smile's left half and all of Smirk) keeps the first
                known.setdefault(shape, label(control_id) if len(keys) == 1
                                 else "%s %s" % (label(control_id), "LR"[index % 2]))
        _label_cache[key] = character_profile.face_labels(names, game, known)
    return _label_cache[key]


# ---------------------------------------------------------------- expressions
# id, button text, tooltip, recipe ((control, weight at Amount 1), ...): the first control must be on the character
EXPRESSIONS = (
    ("HAPPY", "Happy", "A happy face: smile, happy brows, eyes a little narrowed",
     (("MOUTH_SMILE", 1.0), ("BROW_HAPPY", 0.8), ("EYES_HAPPY", 0.3))),
    ("LAUGH", "Laugh", "Laughing: eyes closed in a smile (^ ^), big open smile",
     (("EYES_HAPPY", 1.0), ("MOUTH_GRIN", 1.0), ("BROW_HAPPY", 1.0))),
    ("SAD", "Sad", "Worried brows, sad eyes, mouth corners down",
     (("BROW_SAD", 1.0), ("EYES_SAD", 0.8), ("MOUTH_SAD", 1.0))),
    ("ANGRY", "Angry", "Brows pulled down, glaring eyes, tense mouth",
     (("BROW_ANGRY", 1.0), ("EYES_ANGRY", 0.8), ("MOUTH_ANGRY", 1.0))),
    ("SURPRISED", "Surprised", "Eyes wide, brows up, mouth a little open",
     (("EYES_WIDE", 1.0), ("BROW_UP", 1.0), ("MOUTH_SURPRISED", 1.0))),
    ("SMUG", "Smug", "One-sided smile, half-closed eyes, brows a little down",
     (("MOUTH_SMIRK", 1.0), ("EYES_HALF", 0.5), ("BROW_DOWN", 0.3))),
    ("WINK", "Wink", "The left eye closed, a smile",
     (("WINK_L", 1.0), ("MOUTH_SMILE", 1.0), ("BROW_HAPPY", 0.6))),
    ("SLEEPY", "Sleepy", "Heavy, half-closed eyes, brows a little worried",
     (("EYES_HALF", 1.0), ("BROW_SAD", 0.3))),
)
_EXPRESSION = {entry[0]: entry for entry in EXPRESSIONS}
# A control the character lacks, made with another one at this share (half-closed eyes are a half blink)
FALLBACK = {"EYES_HALF": ("BLINK", 0.5), "EYES_SAD": ("EYES_HALF", 0.4), "MOUTH_SMIRK": ("MOUTH_SMILE", 0.5)}


def _resolve(found, control_id, weight):
    """(keys, weight) that make `control_id` on a character with controls `found`, through FALLBACK, or None."""
    seen = set()
    while control_id not in found:
        if control_id in seen or control_id not in FALLBACK:
            return None
        seen.add(control_id)
        control_id, share = FALLBACK[control_id]
        weight *= share
    return found[control_id], weight


def recipes_for(found):
    """{expression id: {key: value at Amount 1}} of the expressions a character with controls `found` can make."""
    out = {}
    for expression_id, _text, _tip, recipe in EXPRESSIONS:
        if _resolve(found, recipe[0][0], recipe[0][1]) is None:
            continue
        values = {}
        for control_id, weight in recipe:
            made = _resolve(found, control_id, weight)
            if made is None:
                continue
            keys, value = made
            for key in keys:
                values[key] = max(values.get(key, 0.0), value)
        out[expression_id] = values
    return out


def expression_keys(found):
    """Every key an expression sets on this character (all of them go to 0 when another expression goes on)."""
    return sorted({key for values in recipes_for(found).values() for key in values})


def active_expression(rig):
    """The expression on the face now (at any Amount), or ""."""
    found = controls(rig)
    if not found:
        return ""
    home = face_sliders.owner(rig)
    every = expression_keys(found)
    now = {key: float(home.get(face_sliders.prop_name(key), 0.0)) for key in every}
    for expression_id, values in recipes_for(found).items():
        biggest = max(values, key=values.get)
        scale = now[biggest] / values[biggest] if values[biggest] else 0.0
        if scale < 0.05:
            continue
        if all(abs(now[key] - values.get(key, 0.0) * scale) < ON for key in every):
            return expression_id
    return ""


def _write_sliders(rig, values, frame, key):
    """Set face sliders ({shape key: value}); with `key`, key them at `frame` as the user's own keys."""
    home = face_sliders.owner(rig)
    writer = keyops.Writer(rig, None) if key else None
    for name, value in values.items():
        prop = face_sliders.prop_name(name)
        if prop not in home:
            continue
        home[prop] = float(value)
        if writer is not None:
            writer.keys(face_sliders.slider_path(rig, prop), 0, [frame], [float(value)], group="Face")
    if writer is not None:
        writer.commit()
    rig.update_tag()


def apply_expression(context, rig, expression_id, amount=1.0, key=True):
    """Put `expression_id` on the face (keyed at the current frame when `key`), or take it off when it is on
    already at this Amount. Returns True when it is on afterwards."""
    found = controls(rig)
    recipe = recipes_for(found)[expression_id]
    home = face_sliders.owner(rig)
    every = expression_keys(found)
    off = active_expression(rig) == expression_id and all(
        abs(float(home.get(face_sliders.prop_name(k), 0.0)) - v * amount) < ON for k, v in recipe.items())
    values = {name: (0.0 if off else recipe.get(name, 0.0) * amount) for name in every}
    _write_sliders(rig, values, context.scene.frame_current, key)
    return not off


# ---------------------------------------------------------------- Eyes: blinks, darts, look at
BLINK_SHAPE = ((0.0, 0.0), (0.07, 1.0), (0.10, 1.0), (0.23, 0.0))   # (seconds, closed): close, hold, open
DART_SECONDS = 0.04          # a dart is done within this (at least one frame)
DART_GAP = (0.8, 2.5)        # seconds between darts
DART_SIZE = (0.06, 0.16)     # sideways, as shares of a full look (eye_gaze.FULL_TURN = 25 degrees)
DART_RISE = 0.06             # up or down, at most
DART_REACH = 0.2             # sideways, at most this far from where the eyes were before the dart
DART_HOME = 0.4              # chance that a dart goes back to where the eyes look without darts
LOOK_TOLERANCE = 0.005       # a look-at key is left out where the gaze passes within this of it anyway


def blink_times(rate, start_seconds, end_seconds, seed):
    """Seconds at which blinks start: on average `rate` a minute, gaps drawn from a gamma distribution (blink
    gaps are skewed: many short, a few long), never shorter than 0.8 s. Only blinks that end before end_seconds."""
    if rate <= 0:
        return []
    chance = random.Random(seed)
    mean = 60.0 / rate
    times = []
    t = start_seconds + chance.uniform(0.4, 1.2) * min(mean, 2.0)
    while t + BLINK_SHAPE[-1][0] <= end_seconds:
        times.append(t)
        t += min(max(chance.gammavariate(3.0, mean / 3.0), max(0.8, 0.35 * mean)), 2.2 * mean)
    return times


def blink_keys(times, start_frame, fps, end_frame=None):
    """(frames, values) of blinks starting at `times` (seconds from start_frame): 4 keys each, on whole frames, every
    phase at least one frame long (the hold may be 0 frames at low fps). A blink that would end after end_frame, or
    start before the last one ended, is left out whole."""
    steps = [0]
    for (t0, _v0), (t1, _v1) in zip(BLINK_SHAPE, BLINK_SHAPE[1:]):
        steps.append(steps[-1] + max(1 if t1 - t0 >= 0.05 else 0, int(round((t1 - t0) * fps))))
    frames, values = [], []
    for t in times:
        first = int(round(start_frame + t * fps))
        blink = sorted({first + step: value for step, (_seconds, value) in zip(steps, BLINK_SHAPE)}.items())
        if (frames and blink[0][0] <= frames[-1]) or (end_frame is not None and blink[-1][0] > end_frame):
            continue
        frames += [frame for frame, _value in blink]
        values += [value for _frame, value in blink]
    return frames, values


def dart_offsets(start_seconds, end_seconds, seed):
    """[(seconds, (sideways, up))]: where the darts take the eyes, relative to where they look without them, from
    the time given until the next one. Starts at (0, 0)."""
    chance = random.Random(seed)
    out = [(start_seconds, (0.0, 0.0))]
    t = start_seconds + chance.uniform(0.6, 1.4)
    while t + DART_SECONDS < end_seconds:
        last = out[-1][1]
        if last != (0.0, 0.0) and chance.random() < DART_HOME:
            offset = (0.0, 0.0)
        else:   # to the other side of where they look (a dart is never a tiny drift), within DART_REACH
            sign = -math.copysign(1.0, last[0]) if last[0] else chance.choice((-1.0, 1.0))
            size = chance.uniform(DART_SIZE[0], max(DART_SIZE[0], min(DART_SIZE[1], DART_REACH - abs(last[0]))))
            offset = (sign * size, chance.uniform(-DART_RISE, DART_RISE))
        out.append((t, offset))
        t += chance.uniform(*DART_GAP)
    return out


def dart_track(offsets, start_frame, end_frame, fps):
    """(frames, offsets per frame [n, 2]) of the darts sampled on every frame from start to end, and the key frames
    that hold them: each dart is a key where it starts (the old offset) and one where it is done."""
    frames = np.arange(start_frame, end_frame + 1)
    track = np.zeros((len(frames), 2))
    keys = set()
    dart = max(1, int(round(DART_SECONDS * fps)))
    for index, (seconds, offset) in enumerate(offsets):
        if index == 0:
            continue
        begin = int(round(start_frame + seconds * fps))
        done = begin + dart
        if done > end_frame:
            break
        before = np.asarray(offsets[index - 1][1])
        after = np.asarray(offset)
        for frame in range(begin, end_frame + 1):
            share = min(1.0, (frame - begin) / dart)
            track[frame - start_frame] = before + (after - before) * share
        keys.update((begin, done))
    return frames, track, sorted(keys)


def sparse(values, tolerance):
    """Indices of the rows of `values` [n, d] to key so that straight lines between them pass within `tolerance`
    of every row (Ramer-Douglas-Peucker on the frame index). Always the first and the last."""
    values = np.asarray(values, dtype=float).reshape(len(values), -1)
    count = len(values)
    if count <= 2:
        return list(range(count))
    keep = {0, count - 1}
    stack = [(0, count - 1)]
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue
        span = np.arange(first + 1, last)
        share = (span - first) / float(last - first)
        line = values[first] + (values[last] - values[first]) * share[:, None]
        error = np.abs(values[first + 1:last] - line).max(axis=1)
        worst = int(np.argmax(error))
        if error[worst] > tolerance:
            middle = first + 1 + worst
            keep.add(middle)
            stack += [(first, middle), (middle, last)]
    return sorted(keep)


TARGET = "ky_eyes_target"   # Object pointer on each rig: what its eyes follow with Look at Object (merged review #3)


def _made_with(rig, old):
    return old is not None and (record(rig) or {}).get("target") == old.name


def eyes_target(scene, rig):
    """The object `rig`'s eyes follow with Look at Object: the rig's own pick. Before merged review #3 the pick was
    one scene.ky_eyes_target for every character; the "eyes target" upgrade gives it to each rig whose Eyes were made
    with it, so a rig that has no pick has none (emptying Look at stays empty, merged review 26 Nov 2026). Only a
    linked rig, which cannot hold a pick of its own, still reads the scene's old one."""
    if rig is None:
        return None
    own = getattr(rig, TARGET, None)
    if own is not None or rig.library is None:
        return own
    old = getattr(scene, "ky_eyes_target", None)
    return old if _made_with(rig, old) else None


def _own_targets(scene, _fresh=None):
    """Migrate step "eyes target": a rig whose Eyes were made looking at the scene's one pick (before merged review
    #3) gets that pick as its own. The scene's pick is then emptied, unless a linked rig made with it still reads it,
    so a pick the user empties later is not given back on the next load (the step runs on every load). Returns how
    many rigs got it."""
    old = getattr(scene, "ky_eyes_target", None)
    if old is None:
        return 0
    count = 0
    for rig in character.all_rigs(scene):
        if rig.library is None and getattr(rig, TARGET, None) is None and _made_with(rig, old):
            setattr(rig, TARGET, old)
            count += 1
    if not any(rig.library is not None and _made_with(rig, old) for rig in character.all_rigs(scene)):
        scene.ky_eyes_target = None
    return count


_TARGET_STEP = "eyes target"


def settings(scene, rig=None):
    """The Eyes settings the panel shows (or `rig`'s own, via rig_settings), as recorded."""
    values = rig_settings.view(scene, rig) if rig is not None else scene
    target = eyes_target(scene, rig if rig is not None else rig_settings.shown(scene))
    return {"blink": bool(values.ky_eyes_blink), "rate": round(float(values.ky_eyes_blink_rate), 3),
            "darts": bool(values.ky_eyes_darts), "look": values.ky_eyes_look,
            "target": target.name if (values.ky_eyes_look == "OBJECT" and target is not None) else ""}


def record(rig):
    if rig is None or RECORD not in rig:
        return None
    try:
        made = json.loads(rig[RECORD])
    except (TypeError, ValueError):
        return None
    return made if isinstance(made, dict) else None


def changed(scene, rig):
    """True when Make Eyes would now make something else than what is on the character (Update lights up)."""
    made = record(rig)
    if made is None:
        return False
    now = dict(settings(scene, rig), start=scene.frame_start, end=scene.frame_end, fps=round(timebase.fps(scene), 3))
    return any(made.get(key) != value for key, value in now.items())


def _target_point(scene, rig, look):
    if look == "CAMERA":
        return scene.camera
    if look == "OBJECT":
        return eyes_target(scene, rig)
    return None


def _keys_on(rig, path, start, end):
    """Whether the channel `path` has keys inside start..end (after Make Eyes took its own out: the user's, or
    another feature's)."""
    for curve in keyops.fcurves(rig):
        if curve.data_path == path and any(start - 1e-4 <= point.co.x <= end + 1e-4
                                           for point in curve.keyframe_points):
            return True
    return False


def _blink_plan(rig, found, start, end, fps, rate):
    """({channel path: (frames, values)}, why skipped) for Auto blink, once Make Eyes' own older keys are out."""
    keys = found.get("BLINK") or (found["WINK_L"] + found["WINK_R"] if "WINK_L" in found and "WINK_R" in found
                                  else ())
    if not keys:
        return {}, "this character has no blink shape key"
    if keyops.owned(rig, MAGIC_BLINKS):
        return {}, "Magic already blinks this character (turn off Blinks in Magic, or Undo Magic)"
    home = face_sliders.owner(rig)
    props = [face_sliders.prop_name(key) for key in keys if face_sliders.prop_name(key) in home]
    paths = [face_sliders.slider_path(rig, prop) for prop in props]
    if not paths:
        return {}, "this character's blink key has no face slider"
    if any(_keys_on(rig, path, start, end) for path in paths):
        return {}, "the blink slider already has your own keys in these frames"
    times = blink_times(rate, 0.0, (end - start) / fps, "blink:" + rig.name)
    frames, closed = blink_keys(times, start, fps, end)
    if not frames:
        return {}, "the frame range is too short for a blink"
    plan = {}
    for prop, path in zip(props, paths):
        rest = float(home.get(prop, 0.0))   # a slider set by hand stays where it was between blinks
        plan[path] = (frames, [rest + (1.0 - rest) * value for value in closed])
    return plan, ""


def _channel_value(rig, path, index):
    current = rig.path_resolve(path)
    return float(current[index]) if hasattr(current, "__len__") else float(current)


def _set_channel(rig, path, index, value):
    bone_name, rest = keyops.split_bone_path(path)
    holder = rig.pose.bones.get(bone_name) if bone_name is not None else rig
    if holder is None:
        return False
    if rest.startswith('["') and rest.endswith('"]'):
        key = keyops.unescape_identifier(rest[2:-2])
        if key not in holder:
            return False
        holder[key] = float(value)
        return True
    attr = rest.lstrip(".")
    if not hasattr(holder, attr):
        return False
    getattr(holder, attr)[index] = float(value)
    return True


def _restore_statics(rig, statics):
    """Give channels that Make Eyes left without an F-curve their pre-Make static value back."""
    for path, index, value in statics or ():
        if keyops.find_fcurve(rig, path, int(index)) is None:
            _set_channel(rig, path, int(index), float(value))


def _remember_statics(rig, statics, channels):
    for path, index in channels:
        key = (path, int(index))
        if key not in statics and keyops.find_fcurve(rig, path, int(index)) is None:
            statics[key] = _channel_value(rig, path, int(index))


def eyes_job(context, rig, options=None):
    """The Make Eyes job for `rig` (scene range, panel settings)."""
    scene = context.scene
    options = dict(settings(scene, rig), **(options or {}))
    start, end = int(scene.frame_start), int(scene.frame_end)
    fps = timebase.fps(scene)
    if not face_sliders.is_set_up(rig):
        face_sliders.set_up(scene, rig)
    found = controls(rig)
    writer = eye_gaze.writer(context, rig) if (options["darts"] or options["look"] != "OFF") else None
    target = _target_point(scene, rig, options["look"]) if writer is not None else None
    anchor = None
    if target is not None:
        anchor = eye_gaze.eye_anchor(scene, rig, writer.directions if writer.mode == "keys" else
                                     eye_gaze.look_directions(scene, rig, face_sliders.names(rig)))

    def read(_frame):
        return eye_gaze.look_gaze(rig, anchor, target.matrix_world.translation)

    def steps():
        if target is None or anchor is None:
            return None
        frames = list(range(start, end + 1))
        keep = (target,) if target.type in bake.GEOMETRY_TYPES else ()
        with bake.stepping(scene, [rig], keep=keep):
            looks = yield from bake.sample(scene, frames, read, text="frame")
        return looks

    def commit(_context, looks):
        return _make(scene, rig, found, writer, options, start, end, fps, looks, target, anchor)

    return jobs.Job("Make Eyes", steps(), commit=commit, summary=_summary, total=(end - start + 1) if target else 0)


def _make(scene, rig, found, writer, options, start, end, fps, looks, target, anchor):
    """Write the Eyes keys (in the job's commit). Returns facts for the report."""
    previous = (record(rig) or {}).get("statics") or []
    statics = {(path, int(index)): float(value) for path, index, value in previous}
    keyops.clear_owned(rig, BLINK_FEATURE)
    keyops.clear_owned(rig, GAZE_FEATURE)
    _restore_statics(rig, previous)
    facts = {"blinks": 0, "darts": 0, "look": "", "skipped": [], "gaze_keys": 0, "start": start, "end": end}
    if options["blink"]:
        plan, why = _blink_plan(rig, found, start, end, fps, options["rate"])
        if why:
            facts["skipped"].append("blinks: " + why)
        _remember_statics(rig, statics, [(path, 0) for path in plan])
        with keyops.Writer(rig, BLINK_FEATURE, replace=True) as keys:
            for path, (frames, values) in plan.items():
                keys.keys(path, 0, frames, values, group="Face")
        if plan:
            closed = next(iter(plan.values()))[1]
            facts["blinks"] = sum(1 for a, b in zip(closed, closed[1:]) if b > a and a <= min(closed) + 1e-6)
    wants_gaze = options["darts"] or options["look"] != "OFF"
    if wants_gaze and writer is None:
        facts["skipped"].append("eye darts and Look at: Animate finds no control that moves this character's eyes")
    elif options["look"] != "OFF" and target is None:
        facts["skipped"].append("Look at: no %s" % ("camera in the scene" if options["look"] == "CAMERA"
                                                    else "object picked"))
    elif options["look"] != "OFF" and anchor is None:
        facts["skipped"].append("Look at: Animate cannot tell where this character's eyes are")
    if writer is not None and wants_gaze:
        _remember_statics(rig, statics, writer.channels(rig))
        facts.update(_gaze(scene, rig, writer, options, start, end, fps, looks if anchor is not None else None))
        if target is not None and anchor is not None and looks is not None:
            facts["look"] = target.name
    if rig_settings.shown(scene) == rig:
        rig_settings.flush(scene, rig)
    else:
        rig_settings.adopt(scene, rig)
    made = dict(settings(scene, rig), **{key: options[key] for key in ("blink", "rate", "darts", "look", "target")})
    made.update(start=start, end=end, fps=round(fps, 3), blinks=facts["blinks"], darts=facts["darts"],
                gaze=writer.mode if writer is not None else "",
                statics=[[path, index, value] for (path, index), value in sorted(statics.items())])
    rig[RECORD] = json.dumps(made, sort_keys=True)
    rig.update_tag()
    return facts


def _gaze(scene, rig, writer, options, start, end, fps, looks):
    """Key the gaze: where the eyes look without darts (the look-at, or the user's own gaze keys), plus the darts."""
    frames = np.arange(start, end + 1)
    channels = writer.channels(rig)
    if looks is not None:
        base = np.asarray(looks, dtype=float).reshape(-1, 2)
    else:
        columns = {}
        for path, index in channels:
            curve = next((c for c in keyops.fcurves(rig) if c.data_path == path and c.array_index == index), None)
            if curve is not None and len(curve.keyframe_points):
                columns[(path, index)] = np.array([curve.evaluate(float(f)) for f in frames])
            else:
                current = rig.path_resolve(path)
                value = float(current[index]) if hasattr(current, "__len__") else float(current)
                columns[(path, index)] = np.full(len(frames), value)
        base = writer.gaze_of(rig, columns)
    key_frames = set(frames[sparse(base, LOOK_TOLERANCE)].tolist())
    darts = 0
    gaze = base
    if options["darts"]:
        offsets = dart_offsets(0.0, (end - start) / fps, "darts:" + rig.name)
        _frames, track, dart_keys = dart_track(offsets, start, end, fps)
        gaze = base + track
        key_frames.update(dart_keys)
        darts = len(dart_keys) // 2
    chosen = sorted(key_frames)
    values = writer.values_for(rig, gaze[[f - start for f in chosen]])
    with keyops.Writer(rig, GAZE_FEATURE, replace=True) as keys:
        for (path, index), column in values.items():
            keys.keys(path, index, chosen, [float(v) for v in column], group="Face", interpolation="LINEAR",
                      displace=(start, end))
    return {"darts": darts, "gaze_keys": len(chosen)}


def _summary(facts):
    parts = []
    if facts["blinks"]:
        parts.append("%d blinks" % facts["blinks"])
    if facts["darts"]:
        parts.append("%d eye darts" % facts["darts"])
    if facts["look"]:
        parts.append("eyes on %s" % facts["look"])
    text = "Eyes made on frames %d-%d: %s" % (facts["start"], facts["end"], ", ".join(parts) or "nothing to make")
    if facts["skipped"]:
        text += " (left out: %s)" % "; ".join(facts["skipped"])
    return text


def clear(rig):
    """Take out what Make Eyes made; the keys its gaze keys covered come back. Returns keys removed."""
    statics = (record(rig) or {}).get("statics") or []
    removed = keyops.clear_owned(rig, BLINK_FEATURE).removed + keyops.clear_owned(rig, GAZE_FEATURE).removed
    _restore_statics(rig, statics)
    if RECORD in rig:
        del rig[RECORD]
    rig.update_tag()
    return removed


def has_result(rig):
    """Whether Make Eyes made something on the character (read from its record: the panel asks on every redraw)."""
    return rig is not None and RECORD in rig


def what_clear_does(rig):
    """(keys removed, keys that come back) for Clear Eyes' question (keyops.preview_clear, changes nothing)."""
    blink = keyops.preview_clear(rig, BLINK_FEATURE)
    gaze = keyops.preview_clear(rig, GAZE_FEATURE)
    return blink.removed + gaze.removed, blink.restored + gaze.restored


# ---------------------------------------------------------------- panel
def draw(layout, context, rig):
    """Face expressions, Eyes and the Face controls list of Face & mouth (animate_sections.draw_face, under the
    mouth box)."""
    found = controls(rig)
    if not found:
        return
    scene = context.scene
    recipes = recipes_for(found)
    if recipes:
        box = layout.box()
        activity.draw_wrapped(box, context, "MONKEY", "Face: one click sets the whole expression")
        row = box.row(align=True)
        row.prop(scene, "ky_face_amount", slider=True)
        toggle = row.row(align=True)
        toggle.ui_units_x = 3.2
        toggle.prop(scene, "ky_face_key", toggle=True, icon="KEY_HLT" if scene.ky_face_key else "KEY_DEHLT")
        lit = active_expression(rig)
        grid = box.grid_flow(row_major=True, columns=4, even_columns=True, even_rows=True, align=True)
        for expression_id, text, _tip, _recipe in EXPRESSIONS:
            if expression_id in recipes:
                grid.operator("kyoushvi.face_expression", text=text,
                              depress=expression_id == lit).expression = expression_id
    draw_eyes(layout, context, rig)
    draw_controls(layout, context, rig, found)


def draw_eyes(layout, context, rig):
    scene = context.scene
    box = layout.box()
    activity.draw_wrapped(box, context, "HIDE_OFF", "Eyes: blinks, eye darts, look at the camera")
    row = box.row(align=True)
    row.prop(scene, "ky_eyes_blink", toggle=True)
    sub = row.row(align=True)
    sub.active = scene.ky_eyes_blink
    sub.prop(scene, "ky_eyes_blink_rate", text="Per minute")
    box.prop(scene, "ky_eyes_darts", toggle=True)
    box.row(align=True).prop(scene, "ky_eyes_look", expand=True)
    if scene.ky_eyes_look == "OBJECT":
        box.prop(rig, TARGET, text="")   # each character's own pick (merged review #3)
    made = has_result(rig)
    lit = made and changed(scene, rig)
    row = box.row(align=True)
    row.scale_y = 1.3
    main = row.row(align=True)
    main.alert = lit
    main.operator("kyoushvi.make_eyes", text="Update Eyes" if lit else "Make Eyes", icon="HIDE_OFF")
    if made:
        row.operator("kyoushvi.clear_eyes", text="", icon="X")
    note = box.row()
    note.alignment = "CENTER"
    note.label(text="Frames %d-%d" % (scene.frame_start, scene.frame_end))


def draw_controls(layout, context, rig, found=None):
    """The Face controls: every semantic control of the character with its plain name, over its own sliders."""
    found = found or controls(rig)
    state = context.window_manager
    box = layout.box()
    header = box.row()
    header.prop(state, "ky_face_controls_open", text="Face controls (%d)" % len(found), emboss=False,
                icon="DOWNARROW_HLT" if state.ky_face_controls_open else "RIGHTARROW")
    if not state.ky_face_controls_open:
        return
    home = face_sliders.owner(rig)
    for group, title in character_profile.GROUPS:
        ids = [c for c in list(character_profile.CONTROL_IDS) + [m[1] for m in MOUTH]
               if c in found and group_of(c) == group]
        if not ids:
            continue
        column = box.column(align=True)
        column.label(text=title)
        for control_id in ids:
            keys = found[control_id]
            row = column.row(align=True)
            for index, key in enumerate(keys):
                prop = face_sliders.prop_name(key)
                if prop in home:
                    text = label(control_id) if len(keys) == 1 else "%s %s" % (label(control_id), "LR"[index % 2])
                    row.prop(home, '["%s"]' % bpy.utils.escape_identifier(prop), text=text, slider=True)


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_OT_FaceExpression(Operator):
    bl_idname = "kyoushvi.face_expression"
    bl_label = "Face Expression"
    bl_description = ("Put this expression on the whole face (eyes, brows and mouth; another one goes off, click the "
                      "lit one again to take it off). With Key on, it is keyed at the current frame")
    bl_options = {"REGISTER", "UNDO"}

    expression: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and bool(controls(rig))

    @classmethod
    def description(cls, context, properties):
        entry = _EXPRESSION.get(properties.expression)
        if entry is None:
            return cls.bl_description
        rig = character.current(context)
        recipe = recipes_for(controls(rig)).get(entry[0], {}) if rig is not None else {}
        uses = ", ".join("%s %d%%" % (k, round(v * 100)) for k, v in sorted(recipe.items())) or "no key"
        return "%s.\n%s.\nOn this character: %s" % (entry[2], cls.bl_description, uses)

    def execute(self, context):
        rig = character.current(context)
        if self.expression not in recipes_for(controls(rig)):
            self.report({"WARNING"}, "This character has no shape keys for '%s'" % self.expression.title())
            return {"CANCELLED"}
        scene = context.scene
        on = apply_expression(context, rig, self.expression, scene.ky_face_amount, autokey.is_on(context))
        self.report({"INFO"}, "%s %s at frame %d" % (_EXPRESSION[self.expression][1], "on" if on else "off",
                                                     scene.frame_current))
        return {"FINISHED"}


class KYOUSHVI_OT_MakeEyes(Operator):
    bl_idname = "kyoushvi.make_eyes"
    bl_label = "Make Eyes"
    bl_description = ("Make the eyes alive over the scene's frames: blinks every few seconds, small quick eye darts, "
                      "and (Look at) the eyes following the camera or an object. Keyframes you can edit; your own "
                      "eye keys come back with Clear. Press again after a change to update")
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        if rig is None:
            return False
        if jobs.would_refuse():
            cls.poll_message_set(jobs.busy_text())
            return False
        return True

    def invoke(self, context, _event):
        return self._start(context, None)

    def execute(self, context):
        return self._start(context, False)

    def _start(self, context, modal):
        scene = context.scene
        rig_settings.sync(scene, getattr(context, "view_layer", None))
        if scene.frame_end < scene.frame_start:
            self.report({"WARNING"}, "The frame range is empty")
            return {"CANCELLED"}
        if not (scene.ky_eyes_blink or scene.ky_eyes_darts or scene.ky_eyes_look != "OFF"):
            self.report({"WARNING"}, "Turn on Auto blink, Eye darts or Look at first")
            return {"CANCELLED"}
        rig = character.current(context)
        return jobs.start(context, eyes_job(context, rig), operator=self, modal=modal)


class KYOUSHVI_OT_ClearEyes(Operator):
    bl_idname = "kyoushvi.clear_eyes"
    bl_label = "Clear Eyes"
    bl_description = ("Remove the blinks, eye darts and look-at Make Eyes made. Your own eye keys that they covered "
                      "come back exactly")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and has_result(rig)

    def invoke(self, context, event):
        removed, back = what_clear_does(character.current(context))
        if not removed:
            return self.execute(context)
        message = "%d eye keyframes go." % removed + (" %d of your own come back." % back if back else "")
        return context.window_manager.invoke_confirm(self, event, title="Clear Eyes?", message=message,
                                                     confirm_text="Clear Eyes")

    @character.transaction
    def execute(self, context):
        removed = clear(character.current(context))
        context.scene.frame_set(context.scene.frame_current)
        self.report({"INFO"}, "Eyes cleared: %d keys removed" % removed)
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_FaceExpression, KYOUSHVI_OT_MakeEyes, KYOUSHVI_OT_ClearEyes)
_PROXIES = {   # per character (rig_settings): another character keeps its own Eyes settings
    "ky_eyes_blink": BoolProperty(
        name="Auto blink", default=True,
        description="The eyes blink every few seconds (a blink takes about a quarter of a second). Skipped when the "
                    "blink slider already has your own keys, or Magic blinks the character"),
    "ky_eyes_blink_rate": FloatProperty(
        name="Blinks per minute", default=17.0, min=4.0, max=40.0, precision=0,
        description="How often the eyes blink, on average (people blink about 17 times a minute at rest and more "
                    "while they talk); the gaps between blinks vary"),
    "ky_eyes_darts": BoolProperty(
        name="Eye darts", default=True,
        description="Small, quick eye movements every one or two seconds (a few degrees, done in one frame), so "
                    "the eyes never look frozen. Added to the eyes' own direction or to Look at"),
    "ky_eyes_look": EnumProperty(
        name="Look at", default="OFF",
        items=(("OFF", "Free", "The eyes keep their own direction (your keys)"),
               ("CAMERA", "Camera", "The eyes follow the scene camera on every frame, whatever the head does"),
               ("OBJECT", "Object", "The eyes follow an object on every frame (pick it below)")),
        description="Where the eyes look"),
}
_SCENE = {
    "ky_eyes_target": PointerProperty(   # before merged review #3: one pick for every character (read by eyes_target)
        type=bpy.types.Object, name="Look at",
        description="The object the eyes follow (an empty, another character, a prop)"),
    "ky_face_amount": FloatProperty(
        name="Amount", default=1.0, min=0.0, max=1.0, subtype="FACTOR",
        description="How strong the face expression buttons make the expression (1 = full, 0.5 = half way)"),
    "ky_face_key": autokey.mirror(),   # U-05: a view of Blender's Auto-key (one switch for face, hands, mouth)
}


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for name, prop in _PROXIES.items():
        rig_settings.scene_property(name, prop, "eyes")
    for name, prop in _SCENE.items():
        setattr(bpy.types.Scene, name, prop)
    setattr(bpy.types.Object, TARGET, PointerProperty(
        type=bpy.types.Object, name="Look at", poll=lambda rig, obj: obj != rig,
        description="The object this character's eyes follow (an empty, another character, a prop). Every "
                    "character has its own"))
    from setup_wizard.kyoushvi import migrate
    migrate.add_step(_TARGET_STEP, _own_targets, lambda n: "eyes Look at kept on %d character%s" % (
        n, "" if n == 1 else "s"), scene=True)
    bpy.types.WindowManager.ky_face_controls_open = BoolProperty(
        name="Face controls", default=False, options={"SKIP_SAVE"},
        description="Show every face control of this character by name (Blink, Brows up, Look left, ...)")


def unregister():
    if hasattr(bpy.types.WindowManager, "ky_face_controls_open"):
        del bpy.types.WindowManager.ky_face_controls_open
    for name in _SCENE:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    from setup_wizard.kyoushvi import migrate
    migrate.remove_step(_TARGET_STEP)
    if hasattr(bpy.types.Object, TARGET):
        delattr(bpy.types.Object, TARGET)
    for name in _PROXIES:
        rig_settings.drop(name)
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    _cache.clear()
