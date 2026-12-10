# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Lipsync from Audio: the mouth follows a vocal track (R1.8).

Kyoushvi gives a vocal-only file (an acapella). Per animation frame:
- loudness opens the mouth (below a noise gate it closes);
- the two lowest resonances of the voice (formants F1 and F2) say which vowel is sung, A / I / U / E / O,
  as a soft mix (vowels.py: read off the harmonics of the sung note, judged against the singer's own scale);
- the result is keyed on the face sliders (face_sliders.py) of the mouth shape keys, as ordinary
  keyframes that can be edited. Keys are thinned where the curve is nearly straight;
- the lower jaw, teeth and tongue follow the same opening (mouth_follow.py) when the character's mouth
  shape keys do not already move them.
Characters without a key for some vowel use their A (open) key for it, a little less open.
With the lyrics as a text file (R3), the vowels come from the words and only their timing from the voice
(lyrics.py), and the lips close on m, b and p. The vowel shapes come about a frame before their sound.
Per character (S1-70): the keys are the lipsync's own (keyops, feature "lipsync"): Make again replaces them
wherever the old one started, Update keeps the frames it was made at, Clear removes exactly them and gives back
the user's own mouth keys they covered. The vocal file, lyrics and vocal strips are kept on the rig, so Update,
Sound / Muted and Remove Vocal act on that character's vocal only, and a vocal is put on the timeline once.
Spec: docs/kyoushvi/specs/R1.md (R1.8 and its R2 update), docs/kyoushvi/specs/R3-lyrics.md,
docs/kyoushvi/specs/S1-70.md.
"""
import json
import os
import re

import bpy
import numpy as np
from bpy.props import StringProperty
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import anim_utils, face_sliders, lyrics, mouth_follow, vowels as vowel_analysis
from setup_wizard.kyoushvi import activity, character, character_profile, keyops, registry, rig_settings

AUDIO_TYPES = "*.wav;*.mp3;*.flac;*.ogg;*.m4a;*.aac;*.opus"
VOWELS = ("A", "I", "U", "E", "O")
# Candidate shape keys per vowel, in order of preference (WuWa / Endfield / NTE / MMD / VRoid / VRChat names).
VOWEL_KEYS = character_profile.VOWEL_KEYS
OPEN_KEYS = character_profile.OPEN_KEYS
# How open each vowel is, when it has to borrow the A key.
OPENNESS = {"A": 1.0, "I": 0.45, "U": 0.4, "E": 0.7, "O": 0.8}
_FORMANTS = vowel_analysis.FORMANTS   # typical (F1, F2) in Hz per vowel, for a light voice
_RATE = vowel_analysis.RATE           # analysis sample rate (bounce.py reads its audio through _load too)
_TOLERANCE = 0.03        # thinning: a key is dropped when the curve passes within this of it anyway
FEATURE = "lipsync"      # keyops owner of the mouth keys: Clear and Update remove exactly these
_RECORD = "ky_lipsync"   # on the rig: the lipsync made last (JSON, read_record), so Update and Clear know it
_VOCAL = "ky_lipsync_vocal"   # on the rig: its vocal on the timeline (JSON {"file", "strips"}, vocal_of)
_SCHEMA = 2              # records from S1-70 on: keys owned through keyops (older ones are adopted, _adopt)
_FAR = 1.0e7             # "every frame before / after" for a frame range


def mouth_keys(rig):
    """{vowel: shape key name or None}, plus "OPEN": the key used for vowels without their own."""
    return mouth_keys_for(face_sliders.names(rig))


def mouth_keys_for(names):
    """mouth_keys for a list of face slider (shape key) names; also used by the mouth buttons (mouth_shapes.py)."""
    lower = {name.lower(): name for name in names}
    found = {}
    for vowel, candidates in VOWEL_KEYS.items():
        found[vowel] = next((c for c in candidates if c in names), None) or next(
            (lower[c.lower()] for c in candidates if c.lower() in lower), None)
    found["OPEN"] = found["A"] or next((c for c in OPEN_KEYS if c in names), None)
    return found


# ---------------------------------------------------------------- audio analysis
def _load(path):
    """Mono samples of an audio file at _RATE (any format Blender can play)."""
    import aud
    sound = aud.Sound(path)
    data = np.asarray(sound.data(), dtype=np.float32)
    mono = data.mean(axis=1) if data.ndim == 2 else data
    return vowel_analysis.resample(mono, float(sound.specs[0]), _RATE)


def analyse(path, fps):
    """Per frame: (mouth open 0..1, [{vowel: share}], facts) for the whole file (vowels.analyse_signal)."""
    return vowel_analysis.analyse_signal(_load(path), _RATE, fps)


def read_lyrics(path):
    """The lyrics file's text (UTF-8, or the Windows code page as a fallback)."""
    with open(path, "rb") as handle:
        raw = handle.read()
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("the lyrics file is not plain text")


def analyse_with_lyrics(path, text, fps):
    """As analyse, with the vowels from the lyrics: (opening, vowels, facts); facts also has "syllables" and
    "skipped" (letters that could not be read)."""
    tokens, skipped = lyrics.syllables(text)
    measured = vowel_analysis.measure(_load(path), _RATE, fps)
    if not measured["opening"].any():
        return np.zeros(measured["count"]), [None] * measured["count"], dict(measured["facts"], syllables=0,
                                                                             skipped=skipped)
    states = lyrics.align(tokens, measured, fps)
    opening, vowels = lyrics.render(states, measured, fps, vowel_analysis.smooth_opening,
                                    vowel_analysis.blend_vowels)
    facts = dict(measured["facts"], syllables=sum(1 for t in tokens if t["kind"] == "V"), skipped=skipped,
                 closed=sum(1 for t in tokens if t["kind"] == "M"))
    return opening, vowels, facts


def key_values(rig, opening, vowels, strength=1.0):
    """{shape key name: per-frame values} for the character's mouth keys."""
    keys = mouth_keys(rig)
    if keys["OPEN"] is None:
        return {}
    values = {}
    for vowel in VOWELS:
        name = keys[vowel] or keys["OPEN"]
        share = np.array([w[vowel] for w in vowels]) * opening * strength
        if keys[vowel] is None:
            share = share * OPENNESS[vowel]
        values[name] = values.get(name, 0.0) + share
    return {name: np.clip(v, 0.0, 1.0) for name, v in values.items()}


def _thin(values, tolerance=_TOLERANCE):
    """Indices to key: drop points the straight line between their neighbours passes close to."""
    keep = np.zeros(len(values), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(values) - 1)]
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue
        span = np.arange(first + 1, last)
        line = values[first] + (values[last] - values[first]) * (span - first) / (last - first)
        errors = np.abs(values[first + 1:last] - line)
        worst = int(errors.argmax())
        if errors[worst] > tolerance:
            middle = first + 1 + worst
            keep[middle] = True
            stack += [(first, middle), (middle, last)]
    return np.flatnonzero(keep)


def _fcurve(rig, path, index=0, group="Face"):
    if rig.animation_data is None:
        rig.animation_data_create()
    if rig.animation_data.action is None:
        rig.animation_data.action = bpy.data.actions.new(rig.name + "Action")
    action = rig.animation_data.action
    ensure = getattr(action, "fcurve_ensure_for_datablock", None)
    if ensure is not None:
        return ensure(rig, path, index=index, group_name=group)
    return next((c for c in anim_utils.action_fcurves(rig) if c.data_path == path and c.array_index == index),
                None) or action.fcurves.new(path, index=index, action_group=group)


def write_curve(rig, path, index, values, start, tolerance=_TOLERANCE, group="Face"):
    """Key one channel from `start` (keys already in that range are replaced). Returns the key count.
    `tolerance` None keys every frame (Copy Motion). An unowned write: lipsync itself writes through keyops
    (write_owned), so its Update and Clear touch only its own keys."""
    end = start + len(values) - 1
    fcurve = _fcurve(rig, path, index, group)
    for point in reversed(list(fcurve.keyframe_points)):
        if start - 1e-4 <= point.co.x <= end + 1e-4:
            fcurve.keyframe_points.remove(point, fast=True)
    indices = np.arange(len(values)) if tolerance is None else _thin(values, tolerance)
    old = len(fcurve.keyframe_points)
    fcurve.keyframe_points.add(len(indices))
    for offset, frame in enumerate(indices):
        point = fcurve.keyframe_points[old + offset]
        point.co = (start + int(frame), float(values[frame]))
        point.interpolation = "BEZIER"
        point.handle_left_type = point.handle_right_type = "AUTO_CLAMPED"
    fcurve.update()
    return len(indices)


def _vowel_share(opening, vowels):
    """{vowel: share of the frames with the mouth open where it is the strongest}."""
    counts = dict.fromkeys(VOWELS, 0)
    for amount, weights in zip(opening, vowels):
        if amount > 0.2 and weights:
            counts[max(weights, key=weights.get)] += 1
    total = max(1, sum(counts.values()))
    return {v: counts[v] / total for v in VOWELS}


# ---------------------------------------------------------------- what a lipsync made (S1-70)
def _load_json(rig, key, what):
    """A JSON record kept on the rig, or {} (none, or unreadable: said once in Activity, never hidden)."""
    raw = rig.get(key) if rig is not None else None
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError as error:
        activity.log(None, activity.WARNING, "%s's %s is unreadable (%s); Animate ignores it" % (
            character.display_name(rig), what, error))
        return {}
    return data if isinstance(data, dict) else {}


def read_record(rig):
    """The lipsync made last on `rig`, {} when none: start and end (frames), props (the face sliders it keys),
    curves ([path, index, rest] of jaw channels), before ([path, index, value]: the values before the first Make,
    put back by Clear on channels left without keys), file and lyrics (absolute paths), strips (its vocal strips)
    and schema (2: its keys are owned through keyops; 1 or missing: plain keys of an older version)."""
    return _load_json(rig, _RECORD, "lipsync record")


def vocal_of(rig):
    """{"file": the character's vocal file, "strips": [names of its vocal strips]}, {} when it has none. It
    outlives Clear Lipsync (the vocal stays on the timeline); records from before S1-70 keep the strips in the
    lipsync record (filled in by migrate.py)."""
    vocal = _load_json(rig, _VOCAL, "vocal record")
    if vocal:
        return vocal
    record = read_record(rig)
    if record.get("strips"):   # [] after Remove Vocal: it has no vocal, and migrate.py does not guess one again
        return {"file": record.get("file", ""), "strips": list(record["strips"])}
    return {}


def _set_vocal(rig, file, strips):
    rig[_VOCAL] = json.dumps({"file": file, "strips": list(strips)})
    record = read_record(rig)
    if record:
        record["strips"] = list(strips)
        rig[_RECORD] = json.dumps(record)


def _forget_vocal(rig):
    if _VOCAL in rig:
        del rig[_VOCAL]
    record = read_record(rig)
    if record.get("strips"):
        record["strips"] = []
        rig[_RECORD] = json.dumps(record)


def _record_channels(rig, record):
    """[(data path, index)] of every channel a record keys."""
    channels = [(face_sliders.slider_path(rig, prop), 0) for prop in record.get("props", [])]
    channels += [(path, int(index)) for path, index, _rest in record.get("curves", [])]
    return channels


def _adopt(rig, record):
    """A lipsync made before S1-70 wrote plain keys: record the ones inside its frames as lipsync's (keyops.claim),
    so Update and Clear take exactly those away, as Clear did then. Returns the keys adopted."""
    if not record or int(record.get("schema", 1)) >= _SCHEMA:
        return 0
    low, high = float(record["start"]) - 1e-3, float(record["end"]) + 1e-3
    adopted = 0
    for path, index in _record_channels(rig, record):
        curve = keyops.find_fcurve(rig, path, index)
        if curve is None:
            continue
        frames = [point.co.x for point in curve.keyframe_points if low <= point.co.x <= high]
        if frames:
            adopted += keyops.claim(rig, FEATURE, path, index, frames)
    record["schema"] = _SCHEMA
    return adopted


def _read_value(rig, path, index):
    holder, prop = _split_prop(rig, path)
    if holder is not None:
        return float(holder.get(prop, 0.0))
    value = rig.path_resolve(path)
    return float(value[index]) if hasattr(value, "__len__") else float(value)


def _split_prop(rig, path):
    """(holder, property name) for a custom property path ('pose.bones["head"]["kyf_A"]'), else (None, None)."""
    if not path.endswith('"]'):
        return None, None
    cut = path.rfind('["')
    base = path[:cut]
    holder = rig.path_resolve(base) if base else rig
    return holder, keyops.unescape_identifier(path[cut + 2:-2])


def _settle(rig, path, index, fallback, frame):
    """After Clear: a channel that still has keys (the user's, back again) shows them at `frame`; one without keys
    goes back to `fallback` (its value before the first Make)."""
    curve = keyops.find_fcurve(rig, path, index)
    value = float(curve.evaluate(frame)) if curve is not None and len(curve.keyframe_points) else float(fallback)
    holder, prop = _split_prop(rig, path)
    if holder is not None:
        if prop in holder:
            holder[prop] = value
        return
    mouth_follow.set_channel(rig, path, index, value)


def _drop_empty(rig, channels):
    """Remove the curves of `channels` ((path, index)) that a Clear left without keys or modifiers: a lipsync made
    before S1-70 created them with plain keys, so keyops does not know they were its own. Returns how many."""
    channels = set(channels)
    if not channels:
        return 0
    return keyops.remove_fcurves(rig, lambda curve: (curve.data_path, curve.array_index) in channels
                                 and not len(curve.keyframe_points) and not len(curve.modifiers))


def _before_of(rig, record):
    """{(path, index): value before the first Make} of a record. A record from before S1-70 did not keep them:
    its sliders then go to 0 (closed) and its jaw channels to their rest, as Clear did then."""
    if not record:
        return {}
    if "before" in record:
        return {(path, int(index)): value for path, index, value in record["before"]}
    found = {(face_sliders.slider_path(rig, prop), 0): 0.0 for prop in record.get("props", [])}
    found.update({(path, int(index)): rest for path, index, rest in record.get("curves", [])})
    return found


def _set_panel_path(scene, rig, value):
    """The character's vocal file, stored on it (rig_settings); the panel shows it when it shows this character or
    nobody yet."""
    rig_settings.set(rig, "ky_lipsync_path", value, scene=scene)
    if rig_settings.shown(scene) in (None, rig) and scene.ky_lipsync_path != value:
        scene.ky_lipsync_path = value


def set_aside(rig):
    """How many keys of others (the user's) the lipsync covers now: Clear Lipsync brings them back."""
    return sum(owned.displaced for owned in keyops.owned(rig, FEATURE))


def write_owned(rig, start, values, jaw_values, previous=None, tolerance=_TOLERANCE):
    """Key the mouth from `start` as the lipsync's own keys (keyops): {name: per-frame values} on the face
    sliders, {(path, index): per-frame values} on the jaw. Every other key inside the frames is set aside and
    comes back with Clear; the previous lipsync's keys are replaced, also outside the new frames and on channels
    this one no longer keys, and what they covered comes back. Returns facts: start, end, keys, curves,
    displaced (keys of others set aside now), restored, before ([path, index, value] for the record)."""
    previous = previous or {}
    _adopt(rig, previous)
    count = len(next(iter(values.values()))) if values else len(next(iter(jaw_values.values())))
    end = start + count - 1
    home = face_sliders.owner(rig)
    before = _before_of(rig, previous)
    channels = {(face_sliders.slider_path(rig, face_sliders.prop_name(name)), 0) for name in values}
    channels |= set(jaw_values)
    restored = removed = 0
    # Channels the previous lipsync keyed and this one does not (another jaw, a renamed vowel key): taken out first,
    # path by path, so what they covered comes back. clear_owned works per data path, so a path whose other index
    # is still keyed is cleared too and written again below.
    stale = {(owned.data_path, owned.index) for owned in keyops.owned(rig, FEATURE)} - channels
    if stale:
        cleared = keyops.clear_owned(rig, FEATURE, paths={path for path, _index in stale})
        restored, removed = cleared.restored, cleared.removed
    # Not Writer(replace=True): that removes a curve it made and makes it again, so the Graph Editor would lose the
    # curve's own state (hidden, locked, modifiers) on every Update. displace clears its own keys inside the frames.
    writer = keyops.Writer(rig, FEATURE)
    for name, curve_values in values.items():
        prop = face_sliders.prop_name(name)
        path = face_sliders.slider_path(rig, prop)
        before.setdefault((path, 0), float(home.get(prop, 0.0)))
        picked = _thin(curve_values, tolerance)
        writer.keys(path, 0, start + picked, np.asarray(curve_values)[picked], group="Face", displace=(start, end))
    for (path, index), curve_values in jaw_values.items():
        # the same 3 % as the sliders, of this channel's own range (metres or radians, not 0..1)
        span = float(np.ptp(curve_values)) or 1.0
        picked = _thin(curve_values, tolerance * span)
        before.setdefault((path, index), _read_value(rig, path, index))
        writer.keys(path, index, start + picked, np.asarray(curve_values)[picked], group="Face",
                    displace=(start, end))
    written = writer.commit()
    restored += written.restored
    removed += written.removed
    # the previous lipsync where the new one does not reach: its keys go, what they covered comes back
    for low, high in ((-_FAR, start - 0.5), (end + 0.5, _FAR)):
        cleared = keyops.clear_owned(rig, FEATURE, frame_range=(low, high))
        restored += cleared.restored
        removed += cleared.removed
    gone = stale | {channel for channel in _record_channels(rig, previous) if channel not in channels}
    _drop_empty(rig, gone)
    frame = bpy.context.scene.frame_current
    problems = []
    for path, index in sorted(gone & set(before)):
        try:
            _settle(rig, path, index, before[(path, index)], frame)
        except (ValueError, AttributeError, KeyError, TypeError) as error:   # renamed or removed since
            problems.append("could not reset %s: %s" % (path, error))
    return {"start": start, "end": end, "keys": written.keys, "curves": written.curves, "removed": removed,
            "displaced": set_aside(rig), "restored": restored, "problems": problems,
            "before": [[path, index, value] for (path, index), value in sorted(before.items())
                       if (path, index) in channels]}


# ---------------------------------------------------------------- the vocal on the timeline
# The vocal on the timeline can be muted (Kyoushvi, 18 Nov 2026: "terkadang aku ingin pakai audio dari reference"):
# the strip stays, so the mouth keeps its timing and Sound turns it back on.
_STRIPS = "_ky_lipsync_strips"        # on the scene: JSON list of the vocal strips lipsync put on the timeline
_SOUND_WANTED = "_ky_lipsync_sound"   # on the scene: the vocal plays (True) or is muted, also for the next vocal


def _same_file(a, b):
    return os.path.normcase(os.path.abspath(bpy.path.abspath(a))) == os.path.normcase(
        os.path.abspath(bpy.path.abspath(b)))


def _tracked(scene):
    try:
        return list(json.loads(scene.get(_STRIPS, "[]")))
    except ValueError as error:
        activity.log(None, activity.WARNING, "The scene's list of lipsync vocals is unreadable (%s); vocals are "
                     "found by their file instead" % error)
        return []


def _track(scene, add=(), drop=()):
    names = [name for name in _tracked(scene) if name not in set(drop)]
    names += [name for name in add if name not in names]
    scene[_STRIPS] = json.dumps(names)


def _made_before_tracking(strip):
    """A vocal strip lipsync made before its strips were tracked: lipsync named it after its file without the
    extension ("song", "song.001"); Blender names a sound strip added by hand with it ("song.mp3")."""
    if strip.sound is None or not strip.sound.filepath:
        return False
    stem = os.path.splitext(os.path.basename(bpy.path.abspath(strip.sound.filepath)))[0]
    return re.sub(r"\.\d{3}$", "", strip.name) == stem


def _claims(scene, skip=None):
    """{strip name: [characters whose vocal it is]} for every character of the scene but `skip`."""
    claims = {}
    for rig in character.all_rigs(scene):
        if rig is skip:
            continue
        for name in vocal_of(rig).get("strips", []):
            claims.setdefault(name, []).append(rig)
    return claims


def sound_strips(scene):
    """Every lipsync vocal strip on the timeline, of any character: tracked ones, the characters' own, the vocal
    file the panel shows, and vocals made before the strips were tracked (Kyoushvi's file kept two of an older
    vocal after Remove Vocal)."""
    editor = scene.sequence_editor
    if editor is None:
        return []
    names = set(_tracked(scene)) | set(_claims(scene))
    path = scene.ky_lipsync_path
    return [strip for strip in editor.strips_all if strip.type == "SOUND" and (
        strip.name in names or (path and strip.sound is not None and _same_file(strip.sound.filepath, path))
        or _made_before_tracking(strip))]


def rig_strips(scene, rig):
    """The vocal strips of `rig`: the ones its lipsync put on the timeline, plus lipsync vocals no character
    claims (made before vocals were per character, or by a character deleted since)."""
    editor = scene.sequence_editor
    if editor is None or rig is None:
        return []
    mine = set(vocal_of(rig).get("strips", []))
    claimed = set(_claims(scene))
    orphans = {strip.name for strip in sound_strips(scene) if strip.name not in claimed}
    return [strip for strip in editor.strips_all if strip.type == "SOUND" and (strip.name in mine
                                                                                or strip.name in orphans)]


def _current(scene, rig=None):
    return rig if rig is not None else character.scene_rig(scene)


def vocal_name(scene, rig=None):
    """The picked character's vocal file name for the panel: the one chosen last, or that of its vocal (or an
    unclaimed older vocal) still on the timeline."""
    if scene.ky_lipsync_path:   # the panel shows the picked character's own value (rig_settings)
        return os.path.basename(bpy.path.abspath(scene.ky_lipsync_path))
    strips = [strip for strip in rig_strips(scene, _current(scene, rig)) if strip.sound is not None]
    return os.path.basename(bpy.path.abspath(strips[0].sound.filepath)) if strips else ""


def sound_on(scene):
    """True when the picked character's vocal plays with the timeline (its strips are not muted)."""
    strips = rig_strips(scene, _current(scene))
    if strips:
        return any(not strip.mute for strip in strips)
    return bool(scene.get(_SOUND_WANTED, True))


def set_sound_on(scene, on):
    """Mute or unmute the picked character's vocal (other characters' vocals stay as they are). The strips stay on
    the timeline either way; the choice also holds for the next vocal."""
    scene[_SOUND_WANTED] = bool(on)
    for strip in rig_strips(scene, _current(scene)):
        strip.mute = not on


def _remove_strip(editor, strip):
    sound = strip.sound
    meta = strip.parent_meta()
    (meta.strips if meta is not None else editor.strips).remove(strip)
    if sound is not None and sound.users == 0:
        bpy.data.sounds.remove(sound)


def remove_vocal(scene, rig):
    """Take `rig`'s vocal off the timeline (Kyoushvi, 18 Nov 2026) and forget its file; the mouth keys stay, and
    so do other characters' vocals (a strip two characters share stays for the other one). Returns
    (strips removed, strips left for another character)."""
    editor = scene.sequence_editor
    others = _claims(scene, skip=rig)
    names = [strip.name for strip in rig_strips(scene, rig)]
    gone = [name for name in names if name not in others]
    shared = [name for name in names if name in others]
    for name in gone:
        _remove_strip(editor, editor.strips_all[name])
    if gone:
        _track(scene, drop=gone)
    _forget_vocal(rig)
    _set_panel_path(scene, rig, "")
    return len(gone), len(shared)


def place_vocal(scene, rig, path, start):
    """Put `rig`'s vocal on the timeline at `start`, once. Its strip from before moves there, or is replaced when
    the file changed; a strip of the same file at that frame that another character (a duet with one vocal) or an
    older lipsync put there is shared instead of copied. Muted while Sound is off. Returns (strip, [names removed])."""
    editor = scene.sequence_editor_create()
    path = os.path.abspath(bpy.path.abspath(path))
    mine = set(vocal_of(rig).get("strips", []))
    others = _claims(scene, skip=rig)
    own = [strip for strip in editor.strips_all if strip.type == "SOUND" and strip.name in mine
           and strip.name not in others]
    keep = next((strip for strip in own if strip.sound is not None and _same_file(strip.sound.filepath, path)),
                None)
    keep_name = keep.name if keep is not None else ""
    removed = [strip.name for strip in own if strip.name != keep_name]
    for name in removed:
        _remove_strip(editor, editor.strips_all[name])
    strip = editor.strips_all[keep_name] if keep_name else None
    if strip is not None:
        if abs(strip.frame_start - start) > 1e-3:
            strip.frame_start = start
    else:
        reusable = set(others) | {s.name for s in sound_strips(scene)}
        strip = next((s for s in editor.strips_all if s.type == "SOUND" and s.name in reusable
                      and s.sound is not None and _same_file(s.sound.filepath, path)
                      and abs(s.frame_start - start) < 0.5), None)
        if strip is None:
            channel = max((s.channel for s in editor.strips_all), default=0) + 1
            strip = editor.strips.new_sound(os.path.splitext(os.path.basename(path))[0], path, channel, start)
    _track(scene, add=[strip.name], drop=removed)
    strip.mute = not scene.get(_SOUND_WANTED, True)
    _set_vocal(rig, path, [strip.name])
    return strip, removed


def overlapping_copies(scene, strip):
    """Other strips of the same sound file that play over `strip` (two copies sound out of step)."""
    if strip is None or strip.sound is None or scene.sequence_editor is None:
        return []
    return [other for other in scene.sequence_editor.strips_all
            if other.type == "SOUND" and other != strip and other.sound is not None
            and _same_file(other.sound.filepath, strip.sound.filepath)
            and other.frame_final_start < strip.frame_final_end and strip.frame_final_start < other.frame_final_end]


def vocal_warning(scene, rig):
    """'' or a line for the panel: another copy of the character's vocal file plays over its vocal strip."""
    own = set(vocal_of(rig).get("strips", [])) if rig is not None else set()
    for strip in sorted(rig_strips(scene, rig), key=lambda s: s.name not in own):   # its own vocal first
        copies = overlapping_copies(scene, strip)
        if copies:
            return "'%s' plays this vocal again over it (frames %d-%d): Remove Vocal, then Make Lipsync" % (
                copies[0].name, copies[0].frame_final_start, copies[0].frame_final_end - 1)
    return ""


def draw_vocal_warning(layout, context):
    """For the Lipsync box (L-ui wires it under the vocal row): a red line when two copies of the vocal overlap."""
    text = vocal_warning(context.scene, character.current(context))
    if text:
        row = layout.row()
        row.alert = True
        row.label(text=text, icon="ERROR")
    return bool(text)


def button_note(scene, rig, again):
    """The line under the Lipsync button: where it writes. Update keeps the frames it was made at; Make starts at
    the playhead and replaces the character's lipsync from before."""
    record = read_record(rig) if rig is not None else {}
    if again and record:
        return "Update: frames %d–%d, where it was made" % (int(record["start"]), int(record["end"]))
    if record:
        return "from frame %d · replaces frames %d–%d" % (scene.frame_current, int(record["start"]),
                                                          int(record["end"]))
    return "from frame %d" % scene.frame_current


# ---------------------------------------------------------------- Make and Clear
def make_lipsync(scene, rig, path, start, strength=1.0, add_audio=True, jaw=1.0, context=None, lyrics_path=""):
    """The whole thing. Returns facts for the report; raises ValueError with a message for the user.
    `jaw`: how far the lower jaw/teeth follow the mouth (0 = not at all; mouth_follow.py). `lyrics_path`: a text
    file with the lyrics (optional): the vowels then come from the words (lyrics.py). The character's lipsync
    from before is replaced (its keys, and its vocal strip moves or is replaced), wherever it started."""
    context = context or bpy.context
    if not face_sliders.is_set_up(rig):
        face_sliders.set_up(scene, rig)
    keys = mouth_keys(rig)
    if keys["OPEN"] is None:
        raise ValueError("This character has no mouth shape keys (A or an open mouth) to move")
    fps = scene.render.fps / scene.render.fps_base
    if lyrics_path:
        if not os.path.isfile(lyrics_path):
            raise ValueError("The lyrics file was not found: %s" % lyrics_path)
        try:
            opening, vowels, heard = analyse_with_lyrics(path, read_lyrics(lyrics_path), fps)
        except ValueError as error:
            raise ValueError("Lyrics: %s" % error) from error
    else:
        opening, vowels, heard = analyse(path, fps)
    if not opening.any():
        raise ValueError("The audio is silent")
    vowels = vowel_analysis.lead(vowels, fps)
    values = key_values(rig, opening, vowels, strength)
    follow = mouth_follow.plan(context, rig, keys["OPEN"]) if jaw > 0.0 else \
        {"kind": "off", "note": "Jaw Follow is 0"}
    amount = mouth_follow.amounts(opening, vowels, strength, jaw)
    if follow["kind"] == "shape":
        for name in follow["keys"]:
            values[name] = np.clip(values.get(name, 0.0) + amount, 0.0, 1.0)
    jaw_values = mouth_follow.channel_values(follow, amount)
    start = int(start)
    previous = read_record(rig)
    written = write_owned(rig, start, values, jaw_values, previous)
    end = written["end"]
    rests = mouth_follow.rest_values(follow)
    record = {"schema": _SCHEMA, "start": start, "end": end,
              "props": [face_sliders.prop_name(n) for n in values],
              "curves": [[curve_path, index, rests[(curve_path, index)]] for curve_path, index in jaw_values],
              "before": written["before"], "file": os.path.abspath(path),
              "lyrics": os.path.abspath(lyrics_path) if lyrics_path else "",
              "strips": vocal_of(rig).get("strips", [])}
    rig[_RECORD] = json.dumps(record)
    strip, overlaps = None, []
    if add_audio:
        strip, _removed = place_vocal(scene, rig, path, start)
        overlaps = [(other.name, other.frame_final_start, other.frame_final_end - 1)
                    for other in overlapping_copies(scene, strip)]
    extended = end > scene.frame_end
    if extended:
        scene.frame_end = end
    rig.update_tag()
    replaced = [int(previous["start"]), int(previous["end"])] if previous.get("start") is not None else None
    return {"frames": len(opening), "keys": written["keys"], "start": start, "end": end, "extended": extended,
            "mapping": {v: keys[v] for v in VOWELS}, "open": keys["OPEN"], "follow": follow["kind"],
            "follow_note": follow["note"], "vowels": _vowel_share(opening, vowels), "singer": heard,
            "replaced": replaced, "displaced": written["displaced"], "restored": written["restored"],
            "problems": written["problems"], "strip": strip.name if strip is not None else "",
            "overlaps": overlaps}


def clear_lipsync(rig, problems=None, facts=None):
    """Remove the lipsync's keys and put back what they covered (the user's own keys in its frames); channels left
    without keys go back to their value before the first Make. Returns the number of keys removed. Channels that
    could not be reset are added to `problems` (a list) for the report; `facts` (a dict) gets "restored". The vocal
    stays on the timeline and stays this character's (Remove Vocal takes it away)."""
    record = read_record(rig)
    if not record:
        if _RECORD in rig:   # unreadable (said in Activity): forget it, the keys stay
            del rig[_RECORD]
        return 0
    _adopt(rig, record)
    cleared = keyops.clear_owned(rig, FEATURE)
    _drop_empty(rig, _record_channels(rig, record))
    if facts is not None:
        facts["restored"] = cleared.restored
    frame = bpy.context.scene.frame_current
    before = _before_of(rig, record)
    home = face_sliders.owner(rig)
    for prop in record.get("props", []):
        path = face_sliders.slider_path(rig, prop)
        if prop in home:
            _settle(rig, path, 0, before.get((path, 0), 0.0), frame)
    for path, index, rest in record.get("curves", []):
        try:   # `rest`: the jaw closed, for a channel of a record without values from before
            _settle(rig, path, int(index), before.get((path, int(index)), rest), frame)
        except (ValueError, AttributeError, KeyError, TypeError) as error:   # the bone was renamed or removed since
            if problems is not None:
                problems.append("could not reset %s: %s" % (path, error))
    vocal = vocal_of(rig)
    if vocal.get("strips") and _VOCAL not in rig:
        rig[_VOCAL] = json.dumps(vocal)
    del rig[_RECORD]
    rig.update_tag()
    return cleared.removed


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_OT_Lipsync(Operator):
    bl_idname = "kyoushvi.lipsync"
    bl_label = "Lipsync from Audio..."
    bl_description = ("Pick a vocal-only audio file (an acapella). The mouth opens with the voice and takes the "
                      "shape of the sung vowels (A I U E O), starting at the current frame; the lower jaw and "
                      "teeth open with it. With a lyrics file set, the vowels come from the words (more exact) and "
                      "the lips close on m, b and p. The result is ordinary keyframes on the face sliders (and the "
                      "jaw), and the audio is added to the timeline. Making it again replaces this character's "
                      "lipsync; Update keeps the frames it was made at")
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default=AUDIO_TYPES, options={"HIDDEN"})
    again: bpy.props.BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return character.poll_rig(cls, context) is not None

    def invoke(self, context, _event):
        if self.again:
            rig = face_sliders.current_rig(context)
            path = context.scene.ky_lipsync_path or vocal_of(rig).get("file", "")
            if path and read_record(rig):
                self.filepath = path
                return self.execute(context)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    @registry.after_make(registry.LIPSYNC)
    @character.transaction
    def execute(self, context):
        scene = context.scene
        rig = face_sliders.current_rig(context)
        record = read_record(rig)
        again = self.again and bool(record)
        chosen = self.filepath or ((scene.ky_lipsync_path or vocal_of(rig).get("file", "")) if again else "")
        path = bpy.path.abspath(chosen) if chosen else ""
        if not os.path.isfile(path):
            self.report({"WARNING"}, "Choose an audio file first")
            return {"CANCELLED"}
        start = int(record["start"]) if again else scene.frame_current
        lyrics_path = bpy.path.abspath(scene.ky_lipsync_lyrics) if scene.ky_lipsync_lyrics else ""
        try:
            facts = make_lipsync(scene, rig, path, start, scene.ky_lipsync_strength,
                                 jaw=scene.ky_lipsync_jaw, context=context, lyrics_path=lyrics_path)
        except ValueError as error:
            self.report({"WARNING"}, str(error))
            return {"CANCELLED"}
        except (OSError, RuntimeError) as error:   # aud cannot read the file
            self.report({"ERROR"}, "Could not read the audio file: %s" % error)
            return {"CANCELLED"}
        _set_panel_path(scene, rig, chosen)
        self.report({"WARNING"} if facts["overlaps"] or facts["problems"] else {"INFO"},
                    report_text(scene, facts, again))
        return {"FINISHED"}


def report_text(scene, facts, again=False):
    """The Activity line of a Make or Update."""
    missing = [v for v, name in facts["mapping"].items() if name is None]
    note = " (no %s key: %s used)" % ("/".join(missing), facts["open"]) if missing else ""
    heard = " ".join("%s %d%%" % (v, round(100 * share)) for v, share in facts["vowels"].items())
    sung = facts["singer"]
    if "syllables" in sung:
        heard += "; lyrics: %d syllables, lips closed %d times" % (sung["syllables"], sung.get("closed", 0))
        if sung["skipped"]:
            heard += ", %d characters not read (write kanji/hanzi in romaji/pinyin)" % sung["skipped"]
    where = "Lipsync frames %d-%d" % (facts["start"], facts["end"])
    if again:
        where = "Lipsync updated at frames %d-%d (where it was made)" % (facts["start"], facts["end"])
    elif facts["replaced"] and facts["replaced"] != [facts["start"], facts["end"]]:
        where += " (replaces the one at frames %d-%d)" % tuple(facts["replaced"])
    parts = ["%s, %d keys%s; vowels %s; jaw/teeth: %s" % (where, facts["keys"], note, heard, facts["follow_note"])]
    if facts["displaced"]:
        parts.append("%d of your own keys in these frames are set aside under it (Clear Lipsync brings them back)"
                     % facts["displaced"])
    if facts["extended"]:
        parts.append("scene end moved to the end of the audio")
    if facts["strip"] and not sound_on(scene):
        parts.append("the vocal is muted on the timeline (Sound turns it on)")
    for name, first, last in facts["overlaps"]:
        parts.append("another copy of this vocal ('%s', frames %d-%d) plays over it out of step: Remove Vocal, "
                     "then Make Lipsync again, keeps one" % (name, first, last))
    parts.extend(facts.get("problems", []))
    return "; ".join(parts)


class KYOUSHVI_OT_ClearLipsync(Operator):
    bl_idname = "kyoushvi.clear_lipsync"
    bl_label = "Clear Lipsync"
    bl_description = ("Delete the mouth keyframes this character's lipsync made, wherever it started; your own "
                      "mouth keys it covered come back. The audio stays on the timeline")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and _RECORD in rig

    @registry.after_clear(registry.LIPSYNC)
    @character.transaction
    def execute(self, context):
        problems, facts = [], {}
        removed = clear_lipsync(face_sliders.current_rig(context), problems, facts)
        text = "%d lipsync keys removed" % removed
        if facts.get("restored"):
            text += ", %d of your own keys back" % facts["restored"]
        if problems:
            self.report({"WARNING"}, "%s; %s" % (text, "; ".join(problems)))
        else:
            self.report({"INFO"}, text)
        return {"FINISHED"}


class KYOUSHVI_OT_LipsyncClearAudio(Operator):
    bl_idname = "kyoushvi.lipsync_clear_audio"
    bl_label = "Remove Vocal"
    bl_description = ("Take this character's lipsync vocal off the timeline and out of this panel. The mouth "
                      "keyframes stay, and so do other characters' vocals. To lipsync again, Make Lipsync asks for "
                      "a vocal file")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = character.poll_rig(cls, context)
        return rig is not None and (bool(context.scene.ky_lipsync_path) or bool(rig_strips(context.scene, rig)))

    @character.transaction
    def execute(self, context):
        scene = context.scene
        rig = face_sliders.current_rig(context)
        name = vocal_name(scene, rig)
        removed, shared = remove_vocal(scene, rig)
        text = "Vocal %sremoved from the timeline (%d strip%s); the mouth keys stay" % (
            "'%s' " % name if name else "", removed, "" if removed == 1 else "s")
        if shared:
            text += "; %d strip%s stay%s for another character" % (shared, "" if shared == 1 else "s",
                                                                   "s" if shared == 1 else "")
        self.report({"INFO"}, text)
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_Lipsync, KYOUSHVI_OT_ClearLipsync, KYOUSHVI_OT_LipsyncClearAudio)


def register():
    bpy.types.Scene.ky_lipsync_path = StringProperty(name="Vocal File", subtype="FILE_PATH")
    bpy.types.Scene.ky_lipsync_strength = bpy.props.FloatProperty(
        name="Mouth Strength", default=1.0, min=0.0, max=1.5,
        description="How wide the mouth opens. 1 = as loud as the voice; lower for a subtler mouth")
    bpy.types.Scene.ky_lipsync_lyrics = StringProperty(
        name="Lyrics", subtype="FILE_PATH",
        description="Optional: a text file with the song's lyrics (romaji, Indonesian, pinyin, hiragana or "
                    "katakana; English is read letter by letter). The vowels then come from the words and only "
                    "their timing from the voice, and the lips close on m, b and p. Empty: from the voice alone")
    bpy.types.Scene.ky_lipsync_sound = bpy.props.BoolProperty(
        name="Sound", get=sound_on, set=set_sound_on, options=set(),
        description="Play this character's lipsync vocal with the timeline. Turn it off (mute) to hear another "
                    "sound instead, such as the reference video's. The vocal stays on the timeline as a muted "
                    "strip and the mouth keys do not change")
    bpy.types.Scene.ky_lipsync_jaw = bpy.props.FloatProperty(
        name="Jaw Follow", default=1.0, min=0.0, max=1.5,
        description="How far the lower jaw, teeth and tongue open with the mouth, on characters whose mouth "
                    "shapes do not move them already (Endfield / AKE face rigs, jaw bones). 0 = only the lips")
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in ("ky_lipsync_path", "ky_lipsync_strength", "ky_lipsync_jaw", "ky_lipsync_lyrics",
                 "ky_lipsync_sound"):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
