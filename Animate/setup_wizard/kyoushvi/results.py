# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""What the Animate tab's Make buttons last made on a character, and with which settings (spec R2).

Every section of the Animate tab sums up in its header what is applied, and its main button reads
"Update ..." (lit up) when the settings in the panel differ from the ones the last result was made
with. Both read the record kept here, on the rig: rig["ky_made"] = JSON {feature: entry}.

The record is written in one place, made() and cleared(), called after a Make or Clear button finished: each
button declares it with @registry.after_make / @registry.after_clear on its execute(), and registry.FEATURES is the
table of those buttons (E-03; MAKERS and CLEARERS below are read from it). After a motion (Walk, Dance, Idle,
Ragdoll) is made, secondary.refresh_after_motion() bakes the hair, cloth and chest again for it.

Whether a result is there at all is read from the feature's own data (has_result), so a result made
before this record existed still shows; it just never asks for an Update.

A Make or Clear button that fails runs inside character.transaction() (S1-04): what it changed is put
back and nothing is recorded here, because the record is written only for a FINISHED button that
character.failed() does not flag.

Settings are per character (S1-05): settings() reads a rig's own values through rig_settings.view(), so the
panel of another character never lights this one's Update. Before a Make or Clear runs, rig_settings.sync()
makes sure the panel shows the character the button works on; after a Make, the panel's values are stored on
it. scene_values() turns a recorded entry back into panel values (migrate.py seeds older files with it).
"""
import contextlib
import json

import bpy

from setup_wizard.kyoushvi import (anti_stiff, bounce, chest_bounce, lipsync, magic, ragdoll, registry,
                                   rig_settings, sway_spring, timebase, walk_generator)
from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi.anim_utils import action_fcurves
from setup_wizard.kyoushvi.registry import CHEST, DANCE, IDLE, LIPSYNC, MAGIC, RAGDOLL, SPRING, WALK

RECORD = "ky_made"
MOTIONS = (WALK, DANCE, IDLE)      # the three choices of the Motion section (window_manager.ky_motion_kind, S1-95)
PARTS = ("HAIR", "CLOTHES")        # spring is recorded per part: each can be baked with its own preset

MAKERS = registry.makers()      # {Make bl_idname: feature}: the buttons that note what they made
CLEARERS = registry.clearers()  # {Clear bl_idname: feature}


# ---------------------------------------------------------------- the record
def _load(rig):
    try:
        data = json.loads(rig.get(RECORD, "{}"))
    except (TypeError, ValueError):
        return {}  # not ours (or damaged): treated as "no settings recorded"
    return data if isinstance(data, dict) else {}


def _save(rig, data):
    if data:
        rig[RECORD] = json.dumps(data, sort_keys=True)
    elif RECORD in rig:
        del rig[RECORD]


def record(rig, feature):
    """The last entry written for `feature`, or None."""
    return _load(rig).get(feature)


def remember(rig, feature, entry):
    data = _load(rig)
    data[feature] = entry
    _save(rig, data)


def forget(rig, feature, parts=None):
    """Drop a feature's entry; for SPRING, only `parts` of it when given."""
    data = _load(rig)
    if feature == SPRING and parts is not None:
        kept = {part: value for part, value in data.get(SPRING, {}).items() if part not in parts}
        if kept:
            data[SPRING] = kept
        else:
            data.pop(SPRING, None)
    else:
        data.pop(feature, None)
    _save(rig, data)


# ---------------------------------------------------------------- what is there
def key_span(rig, paths):
    """(first, last) keyed frame over the curves at `paths` in the rig's action, or None."""
    frames = [point.co.x for curve in action_fcurves(rig) if curve.data_path in paths
              for point in curve.keyframe_points]
    return (int(round(min(frames))), int(round(max(frames)))) if frames else None


def chest_span(rig):
    """Frames the chest spring keys in the rig's own action cover (Make Chest, and Walk or Idle with Chest
    Bounce on), or None. Read from the frames each chest control remembers it was baked on, so the user's own
    chest keys outside them do not count. A dance's chest swing is not here: it lives in the bounce layer
    (layer_chest_span)."""
    spans, older = [], []
    for bone in chest_bounce.chest_bones(rig):
        ranges = chest_bounce._baked_ranges(bone)
        if ranges is None:
            older.append(bone)  # baked before the ranges were remembered: all its chest keys count
        else:
            spans.extend((int(round(a)), int(round(b))) for a, b in ranges)
    if older:
        span = key_span(rig, {bone.path_from_id(path) for bone in older
                              for path in ("rotation_quaternion", "rotation_euler")})
        if span is not None:
            spans.append(span)
    return (min(a for a, _b in spans), max(b for _a, b in spans)) if spans else None


def layer_chest_span(rig):
    """Frames of the dance whose bounce layer swings the chest on the beat, or None."""
    if not bounce.layer_chest(rig) or bounce.bounce_strip(rig) is None:
        return None
    made = json.loads(rig.get(bounce._TAG, "{}"))
    return int(made.get("start", 0)), int(made.get("end", 0))


def spring_parts(rig):
    """{part: entry} of the spring results recorded on the rig."""
    return dict(record(rig, SPRING) or {})


def has_result(rig, feature):
    """Whether the rig carries what `feature` makes (read from the feature's own data)."""
    if rig is None:
        return False
    if feature == WALK:
        return walk_generator._TAG_START in rig
    if feature == DANCE:
        return bounce.bounce_strip(rig) is not None
    if feature == IDLE:
        return any(bone.get(anti_stiff._IDLE_TAG) for bone in anti_stiff.idle_controls(rig).values())
    if feature == RAGDOLL:
        return ragdoll._TAG_START in rig
    if feature == MAGIC:
        return magic._RECORD in rig
    if feature == LIPSYNC:
        return lipsync._RECORD in rig
    if feature == SPRING:
        return bool(spring_parts(rig))
    if feature == CHEST:  # baked in the rig's action, or swung on the beat in the bounce layer
        return chest_span(rig) is not None or layer_chest_span(rig) is not None
    raise ValueError("unknown feature %r" % feature)


def frame_range(rig, feature):
    """(start, end) of the result, or None when the rig does not say."""
    if feature == WALK and walk_generator._TAG_START in rig:
        return int(rig[walk_generator._TAG_START]), int(rig[walk_generator._TAG_END])
    if feature == RAGDOLL and ragdoll._TAG_START in rig:
        return int(rig[ragdoll._TAG_START]), int(rig[ragdoll._TAG_END])
    if feature == LIPSYNC and lipsync._RECORD in rig:
        made = json.loads(rig[lipsync._RECORD])
        return int(made["start"]), int(made["end"])
    if feature == CHEST:
        spans = [span for span in (chest_span(rig), layer_chest_span(rig)) if span is not None]
        return (min(a for a, _b in spans), max(b for _a, b in spans)) if spans else None
    entry = record(rig, feature) or {}
    if "start" in entry:
        return int(entry["start"]), int(entry["end"])
    return None


# ---------------------------------------------------------------- settings
def _round(value):
    return round(float(value), 4)


def _plain(values):
    return {key: _round(value) if isinstance(value, float) else value for key, value in values.items()}


def _values(scene, rig):
    """The settings of `rig` read like the scene's (rig_settings.view): the panel's while it shows `rig`."""
    return rig_settings.view(scene, rig)


def chest_used(scene, rig, feature):
    """Whether making `feature` now also bakes the chest spring into the rig's own action (chest_bounce.after):
    Walk and Idle. A dance swings the chest in its own bounce layer instead (its chest settings are part of the
    dance's settings), so the chest spring keys stay as they were."""
    values = _values(scene, rig)
    if feature not in (WALK, IDLE) or not values.ky_chest_bounce or values.ky_chest_bounce_strength <= 0.0:
        return False
    if feature == WALK and values.ky_walk_body == "MALE":
        return False
    return bool(chest_bounce.chest_bones(rig))


def _chest(values, rig, feature):
    if not chest_bounce.chest_bones(rig) or (feature == WALK and values.ky_walk_body == "MALE"):
        return {}  # the chest takes no part in this motion: its toggle is not one of its settings
    if not values.ky_chest_bounce:
        return {"chest": False}
    return {"chest": True, "chest_strength": _round(values.ky_chest_bounce_strength)}


def _spring_part(values, part):
    out = {"preset": sway_spring.preset_for(values, part), "collide": bool(values.ky_spring_collide)}
    if not getattr(values, "ky_spring_collide_scene", True):   # R8: noted only when off (a bake before R8 = on)
        out["objects"] = False
    if getattr(values, "ky_spring_method", "PHYSICS") == "DAMPED":
        # W-09: made by Damped Tracking, which Feel, Body and Objects do not change, unless it ran on the Physics
        # result (round 2, After Physics): then they do, and the record notes them
        damped = {"method": "DAMPED", "softness": _round(values.ky_spring_softness),
                  "limit": bool(values.ky_spring_limit)}
        if getattr(values, "ky_spring_after_physics", True):
            damped.update(out, physics=True)
        return damped
    limit = bool(getattr(values, "ky_spring_limit", out["collide"]))
    if limit != out["collide"]:   # W-09: noted only when it differs from Body (a bake before W-09: as Body)
        out["limit"] = limit
    return out


def target_parts(target):
    return PARTS if target == "BOTH" else (target,)


# Results whose keys sit on frames made from seconds: the scene's frame rate is one of their settings, so a new rate
# lights Update (review fix: a walk made at 30 fps stepped twice as fast at 60 with no Update shown). Magic records
# the rate per part itself.
TIMED = (WALK, DANCE, IDLE, RAGDOLL, LIPSYNC)
# A dance's Phrasing and Blend In / Out (Q-02c) with their defaults: recorded only when not at the default
_DANCE_PHRASE = {"phrasing": bounce.PHRASING_DEFAULT, "blend_in": bounce.BLEND_DEFAULT,
                 "blend_out": bounce.BLEND_DEFAULT}


def settings(scene, rig, feature):
    """`rig`'s current settings for `feature`, as they would be recorded by its Make button: the panel's while the
    panel shows `rig` (rig_settings), else the ones stored on the rig. Time-based results (TIMED) carry the scene's
    frame rate as "fps"."""
    made = _settings(scene, rig, feature)
    if feature in TIMED:
        made["fps"] = _round(timebase.fps(scene))
    return made


def _settings(scene, rig, feature):
    values = _values(scene, rig)
    if feature == WALK:
        made = _plain(walk_generator.params_from_scene(values))
        made.update(style=values.ky_walk_style, mode=values.ky_walk_mode, cycles=values.ky_walk_cycles)
        made.update(_chest(values, rig, feature))
        return made
    if feature == DANCE:
        song = bounce.sound_strip(scene) if values.ky_bounce_follow else None
        made = {"style": values.ky_bounce_style, "flip": bool(values.ky_bounce_flip),
                "half": bool(values.ky_bounce_half),
                "beat": "song " + song.name if song else _round(values.ky_bounce_bpm)}
        axes = bounce.axes_fingerprint(rig)
        if axes is not None:      # Side (X) / Up-down (Y) changed or keyed (R6): Update Dance reads them again
            made["axes"] = axes
        # Phrasing and Blend In / Out (Q-02c): only when not at their defaults, so a dance made before they existed
        # (its record has neither) stays "made" with the panel at the defaults
        for key, default in _DANCE_PHRASE.items():
            value = getattr(values, "ky_bounce_" + key)
            if abs(value - default) > 1e-6:
                made[key] = _round(value)
        made.update(_chest(values, rig, feature))
        return made
    if feature == IDLE:
        made = {"intensity": _round(values.ky_idle_intensity), "breath": values.ky_idle_breath}
        made.update(_chest(values, rig, feature))
        return made
    if feature == RAGDOLL:
        made = {"mode": values.ky_ragdoll_mode, "length": values.ky_ragdoll_length,
                "push": _round(values.ky_ragdoll_push)}
        if values.ky_ragdoll_mode == "POWERED":
            made.update(muscle=_round(values.ky_ragdoll_muscle), support=_round(values.ky_ragdoll_root_support),
                        hits=sorted(obj.name for obj in ragdoll.hit_objects(scene, rig)))
        else:
            made["stiffness"] = _round(values.ky_ragdoll_stiffness)
        return made
    if feature == MAGIC:
        made = {part: bool(getattr(values, "ky_magic_" + part)) for part in magic.PARTS}
        made["strength"] = _round(values.ky_magic_strength)
        made["eyes_gap"] = _round(values.ky_magic_eyes_gap)
        made["eyes_reach"] = _round(values.ky_magic_eyes_reach)
        made["eyes_center_blink"] = bool(values.ky_magic_eyes_center_blink)
        return made
    if feature == LIPSYNC:
        path = values.ky_lipsync_path
        made = {"file": bpy.path.abspath(path) if path else "", "strength": _round(values.ky_lipsync_strength),
                "jaw": _round(values.ky_lipsync_jaw)}
        if values.ky_lipsync_lyrics:   # only when set, so lipsyncs made before lyrics existed stay "made"
            made["lyrics"] = bpy.path.abspath(values.ky_lipsync_lyrics)
        return made
    if feature == SPRING:
        return {part: _spring_part(values, part) for part in target_parts(scene.ky_motion_target)}
    if feature == CHEST:
        return {"strength": _round(values.ky_chest_bounce_strength), "softness": _round(values.ky_chest_softness)}
    raise ValueError("unknown feature %r" % feature)


# The order a recorded setting shared by several features (the chest's) is taken in by scene_values() callers:
# the chest's own entry is written by every chest bake (Make Chest, Walk or Idle with Chest Bounce on).
SEED_ORDER = (CHEST, WALK, IDLE, DANCE, RAGDOLL, MAGIC, LIPSYNC, SPRING)
_WALK_PARAMS = ("stride", "step_height", "bounce", "hip_sway", "arm_swing", "arm_spread", "arm_clear", "cycle",
                "looseness", "foot_roll", "body",
                "style", "mode", "cycles")
_CHEST_KEYS = {"chest": "ky_chest_bounce", "chest_strength": "ky_chest_bounce_strength"}


def scene_values(scene, feature, made):
    """The panel values {scene property: value} that settings() turns into `made` (an entry's "settings"; for
    SPRING the {part: entry} record). The inverse of settings(), for seeding a character's own values from what
    its results were made with. Keys a setting cannot come back from (a ragdoll's hit objects) are left out."""
    made = made or {}
    out = {}
    if feature == SPRING:
        for part, entry in made.items():
            part_settings = (entry or {}).get("settings") or {}
            if part_settings.get("method") == "DAMPED":   # W-09
                out["ky_spring_method"] = "DAMPED"
                if "softness" in part_settings:
                    out["ky_spring_softness"] = float(part_settings["softness"])
                if "limit" in part_settings:
                    out["ky_spring_limit"] = bool(part_settings["limit"])
                out["ky_spring_after_physics"] = bool(part_settings.get("physics", False))
                if not part_settings.get("physics"):
                    continue   # round 1: alone, on the animation; on Physics (round 2) its Physics settings follow
            elif part_settings:
                out["ky_spring_method"] = "PHYSICS"
            if "preset" in part_settings:
                out["ky_spring_preset_hair" if part == "HAIR" else "ky_spring_preset"] = part_settings["preset"]
            if "collide" in part_settings:
                out["ky_spring_collide"] = bool(part_settings["collide"])
                out["ky_spring_limit"] = bool(part_settings.get("limit", part_settings["collide"]))
            if part_settings:
                out["ky_spring_collide_scene"] = bool(part_settings.get("objects", True))
        return out
    out.update({prop: made[key] for key, prop in _CHEST_KEYS.items() if key in made and feature != CHEST})
    if feature == WALK:
        out.update({"ky_walk_" + key: made[key] for key in _WALK_PARAMS if key in made})
    elif feature == DANCE:
        out.update({"ky_bounce_" + key: made[key] for key in ("style", "flip", "half") if key in made})
        # Phrasing / Blend are in the record only when not at their defaults (an unseeded setting reads its default)
        out.update({"ky_bounce_" + key: made[key] for key in _DANCE_PHRASE if key in made})
        beat = made.get("beat")
        if isinstance(beat, str) and beat.startswith("song "):
            out["ky_bounce_follow"] = True
        elif isinstance(beat, (int, float)):
            out["ky_bounce_bpm"] = float(beat)
            if bounce.sound_strip(scene) is not None:
                out["ky_bounce_follow"] = False   # a song plays: only a fixed tempo gives this beat back
    elif feature == IDLE:
        out.update({"ky_idle_" + key: made[key] for key in ("intensity", "breath") if key in made})
    elif feature == RAGDOLL:
        names = {"mode": "ky_ragdoll_mode", "length": "ky_ragdoll_length", "push": "ky_ragdoll_push",
                 "muscle": "ky_ragdoll_muscle", "support": "ky_ragdoll_root_support",
                 "stiffness": "ky_ragdoll_stiffness"}
        out.update({prop: made[key] for key, prop in names.items() if key in made})
    elif feature == MAGIC:
        keys = tuple(magic.PARTS) + ("strength", "eyes_gap", "eyes_reach", "eyes_center_blink")
        out.update({"ky_magic_" + key: made[key] for key in keys if key in made})
    elif feature == LIPSYNC:
        names = {"file": "ky_lipsync_path", "strength": "ky_lipsync_strength", "jaw": "ky_lipsync_jaw"}
        out.update({prop: made[key] for key, prop in names.items() if key in made})
        if "file" in made:
            out["ky_lipsync_lyrics"] = made.get("lyrics", "")
    elif feature == CHEST:
        if "strength" in made:
            out["ky_chest_bounce_strength"] = made["strength"]
    else:
        raise ValueError("unknown feature %r" % feature)
    return out


def changed(scene, rig, feature):
    """True when the rig has a result made with other settings than its own settings now (the panel's while
    the panel shows it).

    A result made before settings were recorded never counts as changed."""
    if rig is None or not has_result(rig, feature):
        return False
    if feature == SPRING:
        made = spring_parts(rig)
        values = _values(scene, rig)
        wanted = [part for part in target_parts(scene.ky_motion_target) if sway_spring.chains(rig, part)]
        done = [part for part in wanted if part in made]
        if not done:
            return False  # nothing of this target baked yet: the button makes it
        return len(done) < len(wanted) or any(made[part].get("settings") != _spring_part(values, part)
                                              for part in done)
    entry = record(rig, feature)
    if not entry or "settings" not in entry:
        return False
    now = settings(scene, rig, feature)
    if "fps" not in entry["settings"]:
        now.pop("fps", None)   # made before the rate was recorded: only a setting it knows can light Update
    if feature == CHEST and "softness" not in entry["settings"]:
        now.pop("softness", None)   # a chest made before Softness (Q-13): made at its default, 3 Hz
    return entry["settings"] != now


def rate_changed(scene, rig):
    """The time-based results of `rig` made at another frame rate than the scene's now: [(feature, fps made at)]."""
    out = []
    if getattr(rig, "pose", None) is None:
        return out   # an armature just made or appended has no pose yet, and so no result
    now = _round(timebase.fps(scene))
    for feature in TIMED:
        made = (record(rig, feature) or {}).get("settings") or {}
        if "fps" in made and made["fps"] != now and has_result(rig, feature):
            out.append((feature, made["fps"]))
    return out


# ---------------------------------------------------------------- written by the operators
_HELD = []   # chest_leaves_spring(): a button bakes the hair and clothes that are on itself right after the chest


@contextlib.contextmanager
def chest_leaves_spring(hold=True):
    """Around a chest bake by a button that bakes the hair and clothes that are on itself right after it (Physics,
    Damped Tracking; B-40). The chest's own hair & cloth update (Q-13, made()) is left out: in a window it started a
    job that refused the button's bake ("Animate is still busy with Chest: hair & cloth"), and it baked them again with
    the values recorded before, not the panel's. The parts switched off are still marked out of date. hold False:
    nothing is left out."""
    if not hold:
        yield
        return
    _HELD.append(True)
    try:
        yield
    finally:
        _HELD.pop()


def made(context, feature):
    """Record what a Make operator just made. Called after it finished."""
    scene = context.scene
    rig = pm.current_rig(context)
    if rig is None:
        return
    # The button made it with the panel's values: they are the character's own from now on (and are recorded)
    if rig_settings.shown(scene) == rig:
        rig_settings.flush(scene, rig)
    else:
        rig_settings.adopt(scene, rig)
    if feature == SPRING:
        parts = spring_parts(rig)
        values = _values(scene, rig)
        start, end = sway_spring.bake_range(scene)  # the frames Make Spring baked: the preview range when it is on
        for part in target_parts(scene.ky_motion_target):
            if sway_spring.chains(rig, part):
                parts[part] = {"settings": _spring_part(values, part), "start": start, "end": end}
        remember(rig, SPRING, parts)
        return
    entry = {"settings": settings(scene, rig, feature)}
    if feature in (DANCE, IDLE, MAGIC):
        entry.update(start=scene.frame_start, end=scene.frame_end)
    if feature == DANCE:
        entry["info"] = scene.ky_bounce_info  # the tempo it was made at, for the section header
    remember(rig, feature, entry)
    if feature == CHEST and spring_parts(rig):
        # Q-13, the chest before the hair everywhere: the hair's breast colliders follow the chest just made
        from setup_wizard.kyoushvi import secondary
        span = (scene.frame_start, scene.frame_end)
        if _HELD:   # B-40: the button bakes the parts that are on next, with the panel's values
            secondary.mark_switched_off(context, rig, CHEST, span)
        else:
            secondary.refresh_after_motion(context, rig, CHEST, span, True)
    if feature in MOTIONS and chest_used(scene, rig, feature):
        remember(rig, CHEST, {"settings": settings(scene, rig, CHEST)})  # the chest was baked with it
    if feature in MOTIONS or feature == RAGDOLL:
        from setup_wizard.kyoushvi import secondary
        span = frame_range(rig, feature) or (scene.frame_start, scene.frame_end)
        secondary.refresh_after_motion(context, rig, feature, span,
                                       chest_used(scene, rig, feature) if feature in (WALK, IDLE) else None)


def chest_left_dance(rig):
    """The chest swing was taken out of the dance's bounce layer (Clear Chest, Clear Hair & cloth): the dance's
    record now says it has no chest, so with Chest Bounce on, Motion lights up Update Dance to swing it again."""
    entry = record(rig, DANCE)
    made_with = (entry or {}).get("settings") or {}
    if not made_with.get("chest") or bounce.layer_chest(rig):
        return
    made_with = {key: value for key, value in made_with.items() if key != "chest_strength"}
    made_with["chest"] = False
    entry["settings"] = made_with
    remember(rig, DANCE, entry)


def cleared(context, feature):
    """Drop the record of what a Clear operator just removed."""
    if feature == DANCE:
        context.scene.ky_bounce_info = ""  # the tempo line belonged to the bounce that is gone
    rig = pm.current_rig(context)
    if rig is None:
        return
    if feature == SPRING:
        forget(rig, SPRING, target_parts(context.scene.ky_motion_target))
    else:
        forget(rig, feature)
    if feature == CHEST:
        chest_left_dance(rig)
    if feature in MOTIONS or feature == RAGDOLL:  # the hair swung with the motion that is gone: bake it again (S1-21)
        from setup_wizard.kyoushvi import secondary
        secondary.refresh_after_clear(context, rig, feature)


# ---------------------------------------------------------------- the buttons that call made() / cleared()
def is_tracked(cls):
    """Whether `cls`'s execute() declares that it calls made() or cleared() (registry.after_make / after_clear)."""
    return registry.declared(getattr(cls, "execute", None)) is not None
