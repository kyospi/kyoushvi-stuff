# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The Animate tab's sections (spec R2): Reference, Motion, Make it alive, Face & mouth, Hair & cloth,
Ragdoll, Poses & library, and Easing (ae_curve.py, last). Each is a top-level panel of the Animate
sidebar tab with its own header bar (Kyoushvi, 17 Nov 2026, like MMD Tools), shown while the Animate
tab is open and the scene has a character.

Every section follows the same rules, so the tab reads the same everywhere:
- its header says what is applied on the character (from results.py) and has one small Clear (X)
  button, or Undo for Magic, drawn only while there is something to remove (a blank keeps its place);
- its body is: choices -> ONE main button ("Make ..."; "Update ..." with the refresh icon, pressed in, when the
  choices differ from the ones the last result was made with; never red, U-09) -> which frames it writes -> a
  closed "More" fold with the advanced sliders;
- one icon per meaning (ui_style.ICONS, U-09): Make uses the feature's icon, Clear is X, Undo (Magic only) is
  LOOP_BACK, Update is FILE_REFRESH.

The sections draw the feature modules' operators and properties themselves, so those modules keep
their logic and stay easy to merge.

Destructive clicks ask first (S1-95, UX-07): every header X, and Clear Face Sliders / Clear Hand Sliders under
More, runs the section's Clear through an asking operator (kyoushvi.ask_<clear>, see "asking Clear" below). The
click opens Blender's confirm popup with what goes and how many keyframes; the tooltip says the same. The Clear then
makes the one undo step, under its own name. The Walk | Dance | Idle row of Motion is panel state on the window
manager, like the tabs (animate_ui.py), so a click on it makes no undo step either.
Spec: docs/kyoushvi/specs/S1-95.md.
"""
import array
import collections
import json
import math
import os
import traceback

import bpy
from bpy.app.handlers import persistent
from bpy.types import Panel
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import (activity, anim_utils, animate_ui, anti_stiff, bounce, chest_bounce, face_semantic,
                                   face_sliders, hand_sliders, keyops, lipsync, magic, motion_import, mouth_shapes,
                                   pose_library, ragdoll, reference, results, rig_settings, skirt_follow, sway_spring,
                                   ui_style, walk_generator)
from setup_wizard.kyoushvi import autokey, character, setup_chores
from setup_wizard.kyoushvi import performance_mode as pm

MAIN_SCALE_Y = animate_ui.MAIN_SCALE_Y
DASH, DOT = "–", " · "  # en dash, middle dot

# Motion: the three kinds of body motion. Make operator, noun, icon, Clear operator.
MOTION_KINDS = (("WALK", "Walk", "Walk in place or forward, with a body type and a style"),
                ("DANCE", "Dance", "Groove to the beat of the song in the timeline (Beat Bounce)"),
                ("IDLE", "Idle", "Stand and breathe, shifting the weight a little"))
MOTION = {
    "WALK": (results.WALK, "kyoushvi.make_walk_cycle", "Walk", ui_style.ICONS["walk"], "kyoushvi.clear_walk"),
    "DANCE": (results.DANCE, "kyoushvi.make_bounce", "Dance", ui_style.ICONS["dance"], "kyoushvi.clear_bounce"),
    "IDLE": (results.IDLE, "kyoushvi.make_idle", "Idle", ui_style.ICONS["idle"], "kyoushvi.clear_idle"),
}
ICONS = ui_style.ICONS  # one icon per concept, for every section (U-09)


# ---------------------------------------------------------------- shared pieces
def frames_text(span, short=False):
    """"frames 1-104" ("1-104" when short), with an en dash."""
    start, end = span
    text = "%d%s%d" % (start, DASH, end) if start != end else "%d" % start
    return text if short else ("frames " if start != end else "frame ") + text


def scene_frames(scene):
    return scene.frame_start, scene.frame_end


def enum_name(data, prop, value=None):
    """The label an enum property shows for `value` (its current value by default)."""
    value = getattr(data, prop) if value is None else value
    item = data.bl_rna.properties[prop].enum_items.get(value)
    return item.name if item is not None else str(value)


# Header room, measured on a 280 px sidebar at UI scale 1 (R2 screenshots): fold arrow, icon and gap
# before the name and after it; the Clear button, the drag grip and the tab strip after the status.
_HEADER_PX = 132


def _title_width(context, name):
    """Width of a section's name in the panel-title font."""
    import blf
    preferences = getattr(context, "preferences", None) or bpy.context.preferences
    points = preferences.ui_styles[0].panel_title.points if preferences else 12.0
    blf.size(0, points * activity.ui_scale(context))
    return blf.dimensions(0, name)[0]


def fit(text, name, context):
    """Shorten a header status so it never runs over the section's name in a narrow sidebar: drop the
    details after the first part one by one (the frames go last), then cut it short with "...".
    Measured with Blender's own fonts, so a wide sidebar shows the whole text."""
    region = getattr(context, "region", None)
    if region is None or not text:
        return text  # no sidebar to measure (tests, scripts): the whole text
    scale = activity.ui_scale(context)

    def _compute():
        room = region.width - _HEADER_PX * scale - _title_width(context, name)
        parts = text.split(DOT)
        while activity.text_width(context, DOT.join(parts)) > room and len(parts) > 1:
            del parts[1 if len(parts) > 2 else -1]
        shortened = DOT.join(parts)
        if activity.text_width(context, shortened) > room:
            while len(shortened) > 1 and activity.text_width(context, shortened.rstrip() + "...") > room:
                shortened = shortened[:-1]
            shortened = shortened.rstrip() + "..." if len(shortened) > 1 else ""
        return shortened

    return _memo(("fit", text, name, region.width, round(float(scale), 4)), _compute)


def draw_status(layout, context, name, text, clear="", enabled=False, icon="X"):
    """A section header's right side: what is applied, then the one Clear (or Undo) button. `clear` is the
    section's own Clear; the button runs it through its asking operator (S1-95), so a stray click only opens
    the question."""
    row = layout.row(align=True)
    text = fit(text, name, context)
    if text:
        row.label(text=text)
    if clear and enabled:
        row.operator(asking(clear), text="", icon=icon, emboss=False)
    elif clear:  # nothing to remove: no greyed-out button, a blank keeps its place so the text does not jump
        row.label(text="", icon="BLANK1")


def main_button(layout, operator, noun, icon, changed=False, text=None):
    """The section's one main button. Returns its operator properties."""
    row = layout.row(align=True)
    row.scale_y = MAIN_SCALE_Y
    # changed: the panel's choices differ from the last result's. Refresh icon and pressed in, not red (U-09).
    label = text or ("Update %s" if changed else "Make %s") % noun
    return row.operator(operator, text=label, icon=ICONS["update"] if changed else icon, depress=changed)


def frame_note(layout, text):
    """Which frames the main button writes, right under it."""
    row = layout.row()
    row.alignment = "CENTER"
    row.label(text=text)


def more(layout, idname):
    """A closed "More" fold for the advanced sliders. Returns its body, or None while it is closed."""
    header, body = layout.panel(idname, default_closed=True)
    header.label(text="More")
    return body


def _json(rig, key):
    try:
        data = json.loads(rig.get(key, "{}"))
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------- per-redraw draw cache (X-03, PERF-07)
# Keyed on (rig pointer, rig["ky_made"], action pointer, F-curve count) plus lightweight O(1) discriminators for
# panel settings and extra rig tags. Invalidated on depsgraph updates, file loads and undo/redo.
_DRAW_CACHE_MAX = 256
_DRAW_MISS = object()
_draw_cache = {}
_draw_epoch = 0
_draw_cache_enabled = True
_draw_stats = {"hits": 0, "misses": 0}
_last_object_count = -1
_HARD_CACHE_HANDLERS = ("load_pre", "load_post", "undo_pre", "undo_post", "redo_pre", "redo_post")


def invalidate_cache(*_args):
    """Forget every cached sidebar status / draw query."""
    global _draw_epoch
    _draw_epoch += 1
    _draw_cache.clear()


@persistent
def _on_cache_invalidate(*_args):
    global _last_object_count
    _last_object_count = -1
    invalidate_cache()


@persistent
def _on_depsgraph_update(_scene, depsgraph=None):
    """Invalidate on structural/geometry/action/scene updates; keep the memo warm on transform-only posing/scrubbing."""
    global _last_object_count
    obj_count = len(bpy.data.objects)
    if obj_count != _last_object_count or depsgraph is None:
        _last_object_count = obj_count
        invalidate_cache()
        return
    updates = depsgraph.updates
    if not updates:
        return
    for update in updates:
        if update.is_updated_geometry or not isinstance(update.id, bpy.types.Object) or not update.is_updated_transform:
            invalidate_cache()
            return


def set_cache(enabled):
    """Turn the per-redraw sidebar cache on or off (for tests)."""
    global _draw_cache_enabled
    _draw_cache_enabled = bool(enabled)
    invalidate_cache()


def cache_stats():
    """{"hits", "misses"} since the last reset_cache_stats()."""
    return dict(_draw_stats)


def reset_cache_stats():
    _draw_stats.update(hits=0, misses=0)


def _rig_signature(rig):
    """Core per-redraw cache key for `rig`: (rig pointer, ky_made, action pointer, F-curve count)."""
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


def _nla_count(rig):
    anim = rig.animation_data if rig is not None else None
    return len(anim.nla_tracks) if anim is not None else 0


def _driver_count(rig):
    anim = rig.animation_data if rig is not None else None
    return len(anim.drivers) if anim is not None else 0


def _bone_count(rig):
    return len(rig.pose.bones) if rig is not None and rig.pose is not None else 0


def _memo(key, compute):
    if not _draw_cache_enabled:
        return compute()
    hit = _draw_cache.get(key, _DRAW_MISS)
    if hit is not _DRAW_MISS:
        _draw_stats["hits"] += 1
        return hit
    _draw_stats["misses"] += 1
    value = compute()
    if len(_draw_cache) >= _DRAW_CACHE_MAX:
        _draw_cache.clear()
    _draw_cache[key] = value
    return value


def _has_chest_bones(rig, sig=None):
    if rig is None:
        return False
    return _memo(("has_chest", _draw_epoch, _rig_signature(rig) if sig is None else sig, _bone_count(rig)),
                 lambda: bool(chest_bounce.chest_bones(rig)))


def _has_hand_fingers(rig, sig=None):
    if rig is None:
        return False
    return _memo(("has_fingers", _draw_epoch, _rig_signature(rig) if sig is None else sig, _bone_count(rig),
                  _driver_count(rig)), lambda: bool(hand_sliders.hand_fingers(rig)))


def _hand_needs_update(rig, sig=None):
    if rig is None:
        return False
    return _memo(("hand_upd", _draw_epoch, _rig_signature(rig) if sig is None else sig, hand_sliders._RECORD in rig,
                  rig.get(hand_sliders._VERSION, 1), len(rig.keys())),
                 lambda: hand_sliders.needs_update(rig))


def _face_ui_state(rig, sig=None):
    """(is_set_up, needs_update, has_holder) for draw_face(), cached per redraw."""
    if rig is None:
        return (False, False, False)
    key = ("face_ui", _draw_epoch, _rig_signature(rig) if sig is None else sig, str(rig.get(face_sliders._NAMES, "")),
           str(rig.get(face_sliders._KEPT, "")), len(rig.ky_face_items), len(rig.keys()))

    def _compute():
        set_up = face_sliders.is_set_up(rig)
        if not set_up:
            return (False, False, False)
        upd = len(rig.ky_face_items) != len(face_sliders.names(rig)) or face_sliders.needs_update(rig)
        return (True, upd, face_sliders.holder(rig) is not None)

    return _memo(key, _compute)


def _spring_parts(rig, sig=None):
    if rig is None:
        return {}
    return _memo(("spring_parts", _draw_epoch, _rig_signature(rig) if sig is None else sig),
                 lambda: results.spring_parts(rig))


def _draw_wrapped(layout, context, icon, text, max_lines=activity.MAX_LINES, alert=False):
    """Cached wrapper around activity.draw_wrapped: avoids repeated text_width loops on every redraw."""
    region = getattr(context, "region", None)
    width = region.width if region is not None else 0
    scale = round(float(activity.ui_scale(context)), 4)
    lines = _memo(("wrap", text, width, scale, max_lines), lambda: activity.wrap(text, context, max_lines))
    column = layout.column(align=True)
    column.alert = alert
    for number, line in enumerate(lines):
        column.label(text=line, icon=icon if number == 0 else ("BLANK1" if icon != "NONE" else "NONE"))
    return column


def _vocal_name(scene, rig, sig=None):
    """Cached wrapper around lipsync.vocal_name: avoids scanning scene strips and character claims on every redraw."""
    path = scene.ky_lipsync_path
    if path:
        return os.path.basename(bpy.path.abspath(path))
    editor = scene.sequence_editor
    if editor is None or not editor.strips_all:
        return ""
    key = (
        "vocal_name", _draw_epoch, scene.as_pointer(), len(editor.strips_all),
        _rig_signature(rig) if sig is None else sig,
        str(scene.get(lipsync._STRIPS, "")),
        str(rig.get(lipsync._VOCAL, "")) if rig is not None else "",
    )
    return _memo(key, lambda: lipsync.vocal_name(scene, rig))


def _settings_token(scene, rig, feature, extra=None):
    """O(1) tuple of the panel/rig values results.changed(scene, rig, feature) depends on."""
    values = rig_settings.view(scene, rig)
    if feature == results.SPRING:
        return (_bone_count(rig), scene.ky_motion_target, values.ky_spring_preset_hair, values.ky_spring_preset,
                bool(values.ky_spring_collide), bool(getattr(values, "ky_spring_collide_scene", True)),
                bool(getattr(values, "ky_spring_limit", True)), getattr(values, "ky_spring_softness", 0.4),
                getattr(values, "ky_spring_method", "PHYSICS"),
                bool(getattr(values, "ky_spring_after_physics", True)))   # W-09
    if feature == results.CHEST:
        return (values.ky_chest_bounce_strength, values.ky_chest_softness, str(rig.get(bounce._TAG, "")))
    fps = (scene.render.fps, scene.render.fps_base)
    if feature == results.WALK:
        return (fps, values.ky_walk_body, values.ky_walk_style, values.ky_walk_mode, values.ky_walk_cycles,
                values.ky_walk_stride, values.ky_walk_step_height, values.ky_walk_bounce, values.ky_walk_hip_sway,
                values.ky_walk_arm_swing, values.ky_walk_cycle, values.ky_walk_looseness, values.ky_walk_foot_roll,
                values.ky_walk_arm_spread, bool(values.ky_walk_arm_clear), bool(values.ky_chest_bounce),
                values.ky_chest_bounce_strength, rig.get(walk_generator._TAG_START))
    if feature == results.DANCE:
        axes_holder = bounce.axes_owner(rig)
        axes_vals = (tuple(axes_holder.get(prop) for prop, _label, _tip in bounce.AXES)
                     if axes_holder is not None else ())
        return (fps, values.ky_bounce_style, bool(values.ky_bounce_flip), bool(values.ky_bounce_half),
                bool(values.ky_bounce_follow), values.ky_bounce_bpm, values.ky_bounce_phrasing,
                values.ky_bounce_blend_in, values.ky_bounce_blend_out, bool(values.ky_chest_bounce),
                values.ky_chest_bounce_strength, axes_vals, extra)
    if feature == results.IDLE:
        return (fps, values.ky_idle_intensity, values.ky_idle_breath, bool(values.ky_chest_bounce),
                values.ky_chest_bounce_strength, str(rig.get(anti_stiff._RECORD, "")))
    if feature == results.MAGIC:
        return (tuple(bool(getattr(values, "ky_magic_" + part)) for part in magic.PARTS),
                values.ky_magic_strength, values.ky_magic_eyes_gap, values.ky_magic_eyes_reach,
                bool(values.ky_magic_eyes_center_blink), str(rig.get(magic._RECORD, "")))
    if feature == results.LIPSYNC:
        return (fps, values.ky_lipsync_path, values.ky_lipsync_strength, values.ky_lipsync_jaw,
                values.ky_lipsync_lyrics, str(rig.get(lipsync._RECORD, "")))
    if feature == results.RAGDOLL:
        return (fps, values.ky_ragdoll_mode, values.ky_ragdoll_length, values.ky_ragdoll_push,
                values.ky_ragdoll_muscle, values.ky_ragdoll_root_support, values.ky_ragdoll_stiffness,
                rig.get(ragdoll._TAG_START), extra)
    return None


def _feature_changed(scene, rig, feature, extra=None, sig=None):
    if rig is None:
        return False
    token = _settings_token(scene, rig, feature, extra)
    if token is None:
        return results.changed(scene, rig, feature)
    key = ("changed", feature, _draw_epoch, _rig_signature(rig) if sig is None else sig, _nla_count(rig), token)
    return _memo(key, lambda: results.changed(scene, rig, feature))


# ---------------------------------------------------------------- asking Clear (S1-95, UX-07)
# The header X sits right next to the panel's drag grip: one stray click used to delete all the hand animation or a
# hair bake that took a minute, without a word. Now the X runs the section's Clear through a small asking operator
# (one per Clear, made from ASKS below): the click opens Blender's confirm popup that says what goes, with the number
# of keyframes, and only its button runs the Clear. Its tooltip says the same.
# The asking operator has no UNDO option and is not registered as "last operator": the Clear it runs makes the one
# undo step, under the Clear's own name, and is what Undo History, the redo panel and Activity's "Ctrl+Z" refer to.
# From a script (EXEC_DEFAULT) it clears without asking, like Blender's own confirming operators.
# The counts follow each Clear's own rules (the frames and bones it recorded) and change nothing;
# tests/kyoushvi/s1_95_guards_blender.py checks that every count is exactly what the Clear then removes.
# text: what the question says; keys: keyframes removed (None: not counted); back: keyframes that come back (a
# feature whose keys go through the key ledger, keyops, gives back the keys it covered when it is cleared)
Removal = collections.namedtuple("Removal", "text keys back", defaults=(0,))
Question = collections.namedtuple("Question", "title message confirm keys error back", defaults=(0,))
_EDGE = 1e-4                      # the frame tolerance the Clears use
_EVERYWHERE = (-math.inf, math.inf)
_TRANSFORMS = ("location", "rotation_quaternion", "rotation_euler")


def _count(number, noun):
    """"1 walk keyframe", "1,240 walk keyframes"."""
    return "%s %s%s" % (format(number, ","), noun, "" if number == 1 else "s")


def _and(parts):
    """"a", "a and b", "a, b and c" (empty parts and zero counts such as "0 spring keyframes" left out, unless
    nothing else is left)."""
    given = [part for part in parts if part]
    parts = [part for part in given if not part.startswith("0 ")] or given[:1]
    if len(parts) < 2:
        return parts[0] if parts else ""
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def _frames_of(curve):
    """The frames of a curve's keys, read in one call."""
    count = len(curve.keyframe_points)
    if not count:
        return ()
    values = array.array("f", bytes(8 * count))   # (frame, value) per key
    curve.keyframe_points.foreach_get("co", values)
    return values[0::2]


def _keys_of(curves, wanted, windows=None, tag=""):
    """{(tag, data path, index, frame)}: the keys of `curves` on the channels wanted(path, index) accepts that lie
    in one of the (start, end) frame windows, or anywhere when `windows` is None. A set, so a key two parts of a
    Clear would both take counts once."""
    found = set()
    for curve in curves:
        if not wanted(curve.data_path, curve.array_index):
            continue
        for frame in _frames_of(curve):
            if windows is None or any(start - _EDGE <= frame <= end + _EDGE for start, end in windows):
                found.add((tag, curve.data_path, curve.array_index, round(frame, 3)))
    return found


def _ledger(rig, feature, paths=None):
    """(keys removed, keys that come back) when the Clear takes out `feature`'s keys through the key ledger
    (keyops.clear_owned): worked out by keyops.preview_clear on copies, so nothing changes."""
    done = keyops.preview_clear(rig, feature, paths=paths)
    return done.removed, done.restored


def _back(number):
    """The sentence for the keys a ledger Clear gives back ("" when none)."""
    if not number:
        return ""
    return " The %s it covered %s back." % (_count(number, "keyframe"), "comes" if number == 1 else "come")


def _rig_curves(rig):
    return anim_utils.action_fcurves(rig)


def _action_curves(action):
    return [curve for layer in action.layers for strip in layer.strips for bag in strip.channelbags
            for curve in bag.fcurves]


def _span(start, end):
    return frames_text((int(round(start)), int(round(end))))


def _chest_keys(rig, start=None, end=None):
    """The keys chest_bounce.clear(rig, start, end) takes from the rig's own action: on each chest control, the
    frames it was baked on (and the settle tail after them). A Clear of some frames only does so when a chest
    control was baked at all (chest_bounce.clear_range)."""
    bones = chest_bounce.chest_bones(rig)
    if start is not None and not any(bone.get(chest_bounce._TAG) for bone in bones):
        return set()
    curves = _rig_curves(rig)
    found = set()
    for bone in bones:
        ranges, tails = chest_bounce._baked_ranges(bone), chest_bounce._tails(bone)
        if ranges == [] and not tails:
            continue
        if start is None:
            windows = [_EVERYWHERE] if ranges is None else [tuple(piece) for piece in ranges + tails]
        else:
            windows = [(start, end)] if ranges is None else [
                (max(a, start), min(b, end)) for a, b in ranges if a <= end and b >= start]
            windows += [(a, b) for a, b in tails if start <= a <= end]
        paths = {bone.path_from_id(prop) for prop in _TRANSFORMS}
        if windows:
            found |= _keys_of(curves, lambda path, _index, paths=paths: path in paths, windows)
    return found


def _layer_chest_keys(rig):
    """The chest keys in the dance's layer, which a whole Clear of the chest takes out too (bounce.remove_chest)."""
    names = bounce.layer_chest(rig)
    strip = bounce.bounce_strip(rig)
    if not names or strip is None or strip.action is None:
        return set()
    paths = {rig.pose.bones[name].path_from_id(prop) for name in names if name in rig.pose.bones
             for prop in _TRANSFORMS}
    return _keys_of(_action_curves(strip.action), lambda path, _index: path in paths, tag="dance layer")


def _chest_part(keys):
    return _count(len(keys), "chest keyframe") if keys else ""


def _layer_keys(rig, track_name):
    """Every key of the actions on the rig's NLA tracks called `track_name` (an Animate layer the Clear removes)."""
    animation = rig.animation_data
    found = set()
    for track in [track for track in (animation.nla_tracks if animation else ()) if track.name == track_name]:
        for strip in track.strips:
            if strip.action is not None:
                found |= _keys_of(_action_curves(strip.action), lambda _path, _index: True, tag=strip.action.name)
    return found


def _legacy_walk_keys(rig):
    """A walk made before S1-30 (bones tagged "ky_walk", no record): the keys walk_generator._adopt_legacy hands to
    the ledger before the Clear takes the walk's keys out (transforms of the tagged bones on the walk's frames, the
    IK/FK switch keys on its first frame)."""
    if walk_generator._TAG_START not in rig or walk_generator._RECORD in rig:
        return set()
    start, end = float(rig[walk_generator._TAG_START]), float(rig[walk_generator._TAG_END])
    test = keyops.transform_matcher([bone for bone in rig.pose.bones if bone.get(walk_generator._LEGACY_TAG)])
    curves = _rig_curves(rig)
    found = _keys_of(curves, lambda path, _index: test(path), [(start, end)])
    names = json.loads(rig.get(walk_generator._TAG_SWITCH, "{}"))
    switches = {walk_generator.switch_path(rig, name) for name in names} - {None}
    return found | {key for key in _keys_of(curves, lambda path, index: path in switches and index == 0)
                    if abs(key[3] - start) < 1e-3}


def _walk_removal(_context, rig):
    """kyoushvi.clear_walk: the chest bounce of the walk's frames, then every key the walk owns in the key ledger
    (S1-30); the keys the walk covered come back."""
    if not walk_generator.has_walk(rig):
        return Removal("There is no walk to remove.", 0)
    record = walk_generator._record(rig)
    chest = set()
    if walk_generator._TAG_START in rig:
        start, end = float(rig[walk_generator._TAG_START]), float(rig[walk_generator._TAG_END])
        chest = _chest_keys(rig, start, end)
    else:
        start, end = float(record.get("start", 0)), float(record.get("end", 0))
    removed, back = _ledger(rig, walk_generator.FEATURE)
    if chest:
        back += chest_bounce.preview_back(rig, start, end)   # Q-13: chest keys go through the key ledger too
    walk = len(_legacy_walk_keys(rig) - chest) + removed
    return Removal("Removes %s on %s.%s" % (_and([_count(walk, "walk keyframe"), _chest_part(chest)]),
                                            _span(start, end), _back(back)), walk + len(chest), back)


def _dance_removal(_context, rig):
    """kyoushvi.clear_bounce: the whole dance layer (its own action), the legs' IK switch keys it kept in the rig's
    action (key ledger, S1-31), the one key per posed, unkeyed control Make put in the rig's action to keep the pose
    (the pose itself stays), and from a dance made before R2 the chest keys it baked into the rig's action."""
    old = _json(rig, bounce._TAG)
    chest = _chest_keys(rig, old.get("start", 0), old.get("end", 0)) if old and "chest" not in old else set()
    layer = _layer_keys(rig, bounce.TRACK)
    legs, back = _ledger(rig, bounce.FEATURE) if old.get("legs") else (0, 0)
    kept = bounce.kept_pose_keys(rig)
    span = results.frame_range(rig, results.DANCE)
    where = " on " + _span(*span) if span else ""
    parts = [_count(len(layer), "dance keyframe"), _count(legs, "leg keyframe") if legs else "",
             _count(kept, "pose-holding keyframe") if kept else "", _chest_part(chest)]
    return Removal("Removes the dance layer: %s%s.%s Your own animation stays." % (_and(parts), where, _back(back)),
                   len(layer) + legs + kept + len(chest), back)


def _idle_removal(context, rig):
    """kyoushvi.clear_idle: the chest bounce of the idle's frames, then the idle layer (S1-30: its own action on
    the NLA track "Animate Idle") and the keys it kept the pose with (key ledger); an idle made before S1-30: the
    transform keys of its controls on its frames."""
    if not anti_stiff.has_idle(rig):
        return Removal("There is no idle to remove.", 0)
    span = anti_stiff.idle_range(rig, context.scene)
    chest = _chest_keys(rig, span[0], span[1]) if span is not None else set()
    back = chest_bounce.preview_back(rig, span[0], span[1]) if chest else 0   # Q-13: the key ledger
    if anti_stiff._record(rig):
        held, kept_back = _ledger(rig, anti_stiff.FEATURE)
        back += kept_back
        idle = len(_layer_keys(rig, anti_stiff.TRACK)) + held
    else:   # anti_stiff._clear_legacy
        test = keyops.transform_matcher([bone for bone in anti_stiff.idle_controls(rig).values()
                                         if bone.get(anti_stiff._IDLE_TAG)])
        legacy = anti_stiff._legacy_range(rig, context.scene)
        window = [(legacy[0] - 1e-3, legacy[1] + 1e-3)] if legacy is not None else []
        idle = len(_keys_of(_rig_curves(rig), lambda path, _index: test(path), window) - chest)
    where = " on " + _span(*span) if span is not None else ""
    return Removal("Removes %s%s.%s" % (_and([_count(idle, "idle keyframe"), _chest_part(chest)]), where,
                                        _back(back)), idle + len(chest), back)


def _magic_removal(_context, rig):
    """kyoushvi.undo_magic (S1-40): takes out the keys and the breathing layer Magic added (key ledger counts, worked
    out on copies), the overlap and easing layer of a Magic made since Q-04 (schema 3: its own action on the track
    "Animate Magic Motion", and the pose keys it kept for posed controls without keys) and puts back the keys an
    older Magic moved or eased; work made after Magic stays (review fix: the question said that work was lost)."""
    record = _json(rig, magic._RECORD)
    where = " on %s" % _span(record["start"], record["end"]) if "start" in record and "end" in record else ""
    made = record.get("parts") if isinstance(record.get("parts"), dict) else {}
    if record and magic.is_legacy(record):
        return Removal("Takes out the older Magic%s and puts back the curves it changed. Curves you changed after it "
                       "stay as they are." % where, None)
    removed = back = 0
    for part in magic._REBUILT:
        if part in made:
            done = keyops.preview_clear(rig, magic.FEATURES[part])
            removed, back = removed + done.removed, back + done.restored
    if "breathing" in made:
        removed += len(_layer_keys(rig, (made.get("breathing") or {}).get("track", magic.TRACK)))
    motion = magic._motion_entry(record) or {}
    if motion.get("layer"):   # magic._motion_remove: the layer's track and action, then the pose keys it kept
        done = keyops.preview_clear(rig, magic.MOTION_FEATURE)
        removed += done.removed + len(_layer_keys(rig, motion.get("track", magic.MOTION_TRACK)))
        back += done.restored
    moved = sum(len(shifts) for shifts in magic._decode_shifts(made.get("overlap")).values())
    eased = sum(len(frames) for frames in magic._decode_eased(made.get("easing")).values())
    added = [magic._LABELS[part] for part in magic.PARTS if part in made
             and (part in magic._REBUILT or (part in magic._MOTION and motion.get("layer")))]
    puts = _and([_count(moved, "keyframe") + " it moved" if moved else "",
                 _count(eased, "keyframe") + " it eased" if eased else ""])
    text = "Takes out what Magic added%s" % where
    if added:
        text += " (%s: %s)" % (_and(added), _count(removed, "keyframe"))
    if puts:
        text += " and puts back the %s" % puts
    text += ".%s Keys, lipsync and motions made after Magic stay." % _back(back)
    return Removal(text, removed, back)


def _lipsync_removal(_context, rig):
    """kyoushvi.clear_lipsync: every mouth key the lipsync owns in the key ledger (S1-70), wherever it was made; the
    mouth keys it covered come back. A lipsync made before S1-70: the keys on its channels in its frames, which the
    Clear hands to the ledger first (lipsync._adopt)."""
    record = _json(rig, lipsync._RECORD)
    if not record:
        return Removal("There is no lipsync to remove.", 0)
    keys, back = _ledger(rig, lipsync.FEATURE)
    if int(record.get("schema", 1)) < lipsync._SCHEMA:
        channels = set(lipsync._record_channels(rig, record))
        keys += len(_keys_of(_rig_curves(rig), lambda path, index: (path, index) in channels,
                             [(record["start"] - 1e-3, record["end"] + 1e-3)]))
    return Removal("Removes %s on %s.%s The vocal stays on the timeline." % (
        _count(keys, "mouth keyframe"), _span(record["start"], record["end"]), _back(back)), keys, back)


def _slider_keys(rig, prefix):
    marker = '["%s' % prefix       # the sliders live on a bone or on the rig (slider_home.remove_keys)
    return _keys_of(_rig_curves(rig), lambda path, _index: marker in path)


def _hands_removal(_context, rig):
    """kyoushvi.hands_remove: every hand slider and every key it has."""
    sliders = [prop for prop in hand_sliders.all_props() if prop in hand_sliders.home_of(rig, prop) or prop in rig]
    keys = _slider_keys(rig, hand_sliders.PREFIX)
    return Removal("Removes %s and their %s. The finger controls stay." % (
        _count(len(sliders), "hand slider"), _count(len(keys), "keyframe") if keys else "values"), len(keys))


def _face_removal(_context, rig):
    """kyoushvi.face_remove: every face slider and every key it has."""
    keys = _slider_keys(rig, face_sliders.PREFIX)
    return Removal("Removes %s and their %s. The face's own controls stay." % (
        _count(len(face_sliders.names(rig)), "face slider"), _count(len(keys), "keyframe") if keys else "values"),
        len(keys))


def _hair_removal(_context, rig):
    """kyoushvi.clear_hair_cloth: the spring keys of every hair and cloth bone (the spring layer's since Q-12, and an
    older bake's in the key ledger, S1-20; the keys they covered come back), the live sway, and the chest bounce (the
    rig's own and the dance layer's)."""
    chains = sway_spring.chains(rig, "BOTH")
    paths = {sway_spring._rotation_path(bone) for chain in chains for bone in chain}
    spring, back = _ledger(rig, sway_spring.FEATURE, paths=paths) if paths else (0, 0)
    spring += len(_legacy_spring_keys(rig, paths))
    spring += sway_spring.layer_keys(rig, {bone.name for chain in chains for bone in chain})
    swaying = {bone.name for chain in chains for bone in chain if bone.get(sway_spring._SWAY_TAG)}
    chest = (_chest_keys(rig) | _layer_chest_keys(rig)) if chest_bounce.chest_bones(rig) else set()
    back += chest_bounce.preview_back(rig) if chest else 0   # Q-13: the key ledger
    parts = [_count(spring, "spring keyframe"),
             "the sway of %s" % _count(len(swaying), "bone") if swaying else "", _chest_part(chest)]
    return Removal("Removes %s.%s The body's animation stays." % (_and(parts), _back(back)), spring + len(chest),
                   back)


def _legacy_spring_keys(rig, paths):
    """Spring keys baked before S1-20 that the ledger does not know yet: the ones inside the frames the rig's spring
    record names, which the Clear hands to the ledger first (sway_spring.adopt_legacy) and then removes. None on a
    rig with the spring layer (Q-12): there the record's frames hold the user's own hair keys."""
    if sway_spring.LAYER_RECORD in rig or sway_spring.layer_track(rig) is not None:
        return set()
    recorded = results.spring_parts(rig)
    known = {(item.data_path, item.index) for item in keyops.owned(rig, sway_spring.FEATURE)}
    found = set()
    for part in sway_spring.target_parts("BOTH"):
        entry = recorded.get(part) or {}
        if "start" not in entry:
            continue
        wanted = sway_spring.spring_paths(rig, part) & paths
        found |= _keys_of(_rig_curves(rig), lambda path, index, wanted=wanted: path in wanted and index < 4
                          and (path, index) not in known, [(float(entry["start"]), float(entry["end"]))])
    return found


def _ragdoll_removal(_context, rig):
    """kyoushvi.clear_ragdoll: every key the ragdoll owns in the key ledger (S1-60); the animation it covered (walk,
    dance, own keys, the IK/FK switches) comes back. A ragdoll made before the ledger: its bones' keys on its frames,
    the IK/FK switch keys up to the frame after them and the two holds of a limp fall (ragdoll._clear_legacy)."""
    owned = ragdoll.FEATURE in keyops.features(rig)
    if not owned and ragdoll._TAG_START not in rig:
        return Removal("There is no ragdoll to remove.", 0)
    if owned or ragdoll._RECORD in rig:
        keys, back = _ledger(rig, ragdoll.FEATURE) if owned else (0, 0)
    else:
        keys, back = len(_legacy_ragdoll_keys(rig)), 0
    if ragdoll._TAG_START in rig:
        where = " on " + _span(int(rig[ragdoll._TAG_START]), int(rig[ragdoll._TAG_END]))
    else:
        where = ""
    return Removal("Removes %s%s.%s The motion before the ragdoll stays." % (
        _count(keys, "ragdoll keyframe"), where, _back(back)), keys, back)


def _legacy_ragdoll_keys(rig):
    """The keys ragdoll._clear_legacy removes from a ragdoll made before the key ledger."""
    start, end = int(rig[ragdoll._TAG_START]), int(rig[ragdoll._TAG_END])
    paths = {bone.path_from_id(prop) for bone in rig.pose.bones if bone.get(ragdoll._TAG_START)
             for prop in ("rotation_quaternion", "location")}
    switches = {bone.path_from_id() + ragdoll._SWITCH for bone in ragdoll._switch_bones(rig)}
    curves = _rig_curves(rig)
    keys = _keys_of(curves, lambda path, _index: path in paths, [(start, end)])
    keys |= _keys_of(curves, lambda path, _index: path not in paths and path in switches, [(start, end + 1)])
    for curve in ragdoll._held_curves(rig):
        if curve.data_path in paths or curve.data_path in switches:
            continue
        pair = [point for point in curve.keyframe_points
                if abs(point.co.x - start) < 1e-3 or abs(point.co.x - end) < 1e-3]
        if len(pair) == 2 and all(point.interpolation == "CONSTANT" for point in pair) \
                and abs(pair[0].co.y - pair[1].co.y) < 1e-6:
            keys |= {("", curve.data_path, curve.array_index, round(point.co.x, 3)) for point in pair}
    return keys


def _reference_removal(context, _rig):
    """kyoushvi.remove_reference: the clip and its sound strip leave the file; the file on disk stays."""
    clip = reference.reference_clip(context.scene)
    return Removal("Takes %s out of this file. The video or picture itself stays on disk." % (
        '"%s"' % clip.name if clip is not None else "the reference"), 0)


# (the Clear, the question, its OK button, what it takes away). The order is the sections' order.
ASKS = (
    ("kyoushvi.remove_reference", "Remove Reference?", "Remove", _reference_removal),
    ("kyoushvi.clear_walk", "Clear Walk?", "Clear", _walk_removal),
    ("kyoushvi.clear_bounce", "Clear Dance?", "Clear", _dance_removal),
    ("kyoushvi.clear_idle", "Clear Idle?", "Clear", _idle_removal),
    ("kyoushvi.undo_magic", "Undo Magic?", "Undo Magic", _magic_removal),
    ("kyoushvi.clear_lipsync", "Clear Lipsync?", "Clear", _lipsync_removal),
    ("kyoushvi.face_remove", "Clear Face Sliders?", "Clear", _face_removal),
    ("kyoushvi.hands_remove", "Clear Hand Sliders?", "Clear", _hands_removal),
    ("kyoushvi.clear_hair_cloth", "Clear Hair & Cloth?", "Clear", _hair_removal),
    ("kyoushvi.clear_ragdoll", "Clear Ragdoll?", "Clear", _ragdoll_removal),
)
_ASKS = {target: (title, confirm, removal) for target, title, confirm, removal in ASKS}
_NEEDS_NO_RIG = {"kyoushvi.remove_reference"}


def operator_class(idname):
    """The registered Python class of operator `idname` ("kyoushvi.clear_walk"), or None."""
    module, _dot, name = idname.partition(".")
    return bpy.types.Operator.bl_rna_get_subclass_py("%s_OT_%s" % (module.upper(), name))


def undoable(idname):
    """True when operator `idname` makes an undo step (Blender's UNDO option)."""
    cls = operator_class(idname)
    return cls is not None and "UNDO" in (getattr(cls, "bl_options", None) or set())


def removal(context, target):
    """What the Clear `target` would take away now, as a Removal; nothing changes. Raises what the count raised."""
    _title, _confirm, count = _ASKS[target]
    rig = pm.current_rig(context)
    if rig is None and target not in _NEEDS_NO_RIG:
        return Removal("There is no character to clear.", 0)
    return count(context, rig)


def question(context, target):
    """The confirm popup of the Clear `target`: Question(title, message, confirm, keys, error, back), `back` = the
    keyframes it gives back. A count that fails still asks: the message says the count is missing and why, `error`
    holds the traceback."""
    title, confirm, _count_removal = _ASKS[target]
    error = ""
    try:
        found = removal(context, target)
    except Exception as failure:  # noqa: BLE001 - the question still asks; it says why the count is missing
        found = Removal("Animate could not count what goes (%s: %s)." % (type(failure).__name__, failure), None)
        error = traceback.format_exc()
    undo = " Ctrl+Z brings it back." if undoable(target) else " Ctrl+Z cannot bring it back."
    return Question(title, found.text + undo, confirm, found.keys, error, found.back)


def run_clear(context, target, title=""):
    """Run the Clear `target` as its own button would: it makes the undo step under its own name and writes its
    own Activity lines. Returns {'FINISHED'} or {'CANCELLED'}."""
    module, _dot, name = target.partition(".")
    point = activity.mark()
    try:
        # undo=True: called from Python, an operator makes no undo step unless asked to. This operator has no UNDO
        # option, so the Clear's step is the only one, named after the Clear.
        result = getattr(getattr(bpy.ops, module), name)("EXEC_DEFAULT", True)
    except RuntimeError as error:
        said = set(activity.logged_since(point))
        if not said & {activity.ERROR, activity.WARNING}:  # a poll that failed: the Clear itself said nothing
            reason = (str(error).strip().splitlines() or [type(error).__name__])[-1]
            if "poll() failed" in reason:   # Blender's words for it; the traceback in the details keeps them
                reason = "there is nothing it can clear right now (or another mode or a running job is in the way)"
            activity.log_error(context, "%s did not run: %s" % (title.rstrip("?") or target, reason), error)
        return {"CANCELLED"}
    return {"FINISHED"} if "FINISHED" in result else {"CANCELLED"}


class _AskFirst:
    """What every asking operator does; ASK_CLASSES are made from ASKS with this as their base."""
    bl_options = {"INTERNAL"}   # no UNDO: the Clear it runs makes the undo step; INTERNAL keeps it out of F3 search
    ky_target = ""
    ky_title = ""

    @classmethod
    def poll(cls, context):
        target = operator_class(cls.ky_target)
        if target is None:
            cls.poll_message_set("%s is not loaded" % cls.ky_target)
            return False
        poll = getattr(target, "poll", None)
        return True if poll is None else bool(poll(context))   # greyed out, and why, exactly like the Clear

    @classmethod
    def description(cls, context, _properties):
        target = operator_class(cls.ky_target)
        said = (getattr(target, "bl_description", "") or cls.ky_title.rstrip("?")).rstrip(". ")
        return "%s. Asks first: %s" % (said, question(context, cls.ky_target).message)

    def invoke(self, context, event):
        asked = question(context, self.ky_target)
        if asked.error:
            activity.log(context, activity.WARNING, "%s %s" % (self.ky_title, asked.message), details=asked.error)
        return context.window_manager.invoke_confirm(self, event, title=asked.title, message=asked.message,
                                                     confirm_text=asked.confirm, icon="WARNING")

    def execute(self, context):
        return run_clear(context, self.ky_target, self.ky_title)


def _asking_class(target, title):
    name = target.partition(".")[2]
    does = title.rstrip("?")
    return type("KYOUSHVI_OT_ask_" + name, (_AskFirst, Operator), {
        "__module__": __name__,
        "__doc__": "Ask before %s" % does,
        "bl_idname": "kyoushvi.ask_" + name,
        "bl_label": does + "...",
        "bl_description": "%s, after asking: the question says what goes and how many keyframes, and only its "
                          "button clears" % does,
        "ky_target": target,
        "ky_title": title,
    })


ASK_CLASSES = tuple(_asking_class(target, title) for target, title, _confirm, _removal in ASKS)
_ASKING = {cls.ky_target: cls.bl_idname for cls in ASK_CLASSES}


def asking(idname):
    """The operator a button should run for `idname`: its asking operator when it is a Clear that asks first."""
    return _ASKING.get(idname, idname)


class _Section(animate_ui._TabPanel, Panel):
    """A top-level panel of a task tab (Body, Face or Polish); hidden while the scene has no character."""
    bl_options = {"DEFAULT_CLOSED"}
    tab = "BODY"


# ---------------------------------------------------------------- Reference (drawn in top-bar popover, D-7 = B3)
def reference_status(context, _rig):
    scene = context.scene
    key = ("ref_status", _draw_epoch, scene.as_pointer(), len(bpy.data.movieclips), scene.ky_ref_clip,
           scene.ky_ref_layout)

    def _compute():
        clip = reference.reference_clip(scene)
        text = clip.name + DOT + enum_name(scene, "ky_ref_layout").lower() if clip else ""
        return text, "kyoushvi.remove_reference", clip is not None, ICONS["clear"]

    return _memo(key, _compute)


def draw_reference(layout, context):
    scene = context.scene
    clip = reference.reference_clip(scene)
    if clip is None:
        main_button(layout, "kyoushvi.add_reference", "", ICONS["reference"], text="Add Reference...")
        frame_note(layout, "from frame %d" % scene.ky_ref_start)
        _draw_wrapped(layout, context, "INFO", "or drag a video or picture onto the 3D view")
        return
    column = layout.column(align=True)
    column.label(text=clip.name, icon=ICONS["reference"] if clip.source == "MOVIE" else "FILE_IMAGE")
    if clip.source == "MOVIE":
        row = column.row(align=True)
        row.label(text="%d frames, %g fps" % (clip.frame_duration, clip.fps), icon="BLANK1")
        if reference.sound_strip(scene) is None:
            row.label(text="No sound", icon="BLANK1")
        else:   # on: the video's sound plays; off: muted, e.g. under a lipsync vocal or a song
            on = scene.ky_ref_sound
            toggle = row.row(align=True)
            toggle.ui_units_x = 4.2   # as narrow as "Muted" with its icon: the frames and fps keep their room
            toggle.prop(scene, "ky_ref_sound", toggle=True, text="Sound" if on else "Muted",
                        icon=ICONS["sound_on"] if on else ICONS["sound_off"])
    layout.prop(scene, "ky_ref_start")
    layout.row(align=True).prop(scene, "ky_ref_layout", expand=True)
    shown = reference.has_ui(context) and bool(reference.showing_areas(context, clip))
    if shown:
        main_button(layout, "kyoushvi.hide_reference", "", ICONS["hide_window"], text="Hide Reference")
    else:
        main_button(layout, "kyoushvi.show_reference", "", ICONS["show_window"], text="Show Reference")
    if clip.source == "MOVIE":
        frame_note(layout, frames_text((scene.ky_ref_start, scene.ky_ref_start + clip.frame_duration - 1)))
    else:
        frame_note(layout, "from frame %d" % scene.ky_ref_start)
    mismatch = reference.fps_mismatch(scene)
    if mismatch is not None:
        _draw_wrapped(layout, context, "ERROR", "Video %g fps, scene %g fps" % (
            mismatch, scene.render.fps / scene.render.fps_base))
        layout.operator("kyoushvi.reference_fps")
    body = more(layout, "ky_more_reference")
    if body is None:
        return
    body.prop(scene, "ky_ref_in_camera")
    body.operator("kyoushvi.add_reference", text="Use Another Video or Picture...", icon="FILEBROWSER")
    if clip.source == "MOVIE":
        body.operator("kyoushvi.rebuild_reference_proxy", icon="FILE_REFRESH")  # X-06


# ---------------------------------------------------------------- Motion
def motion_summary(scene, rig, kind):
    """One motion's header text, e.g. "Walk . Female . Happy . 1-104"."""
    feature, _operator, noun, _icon, _clear = MOTION[kind]
    made = (results.record(rig, feature) or {}).get("settings") or {}
    words = [noun]
    if kind == "WALK":
        for prop, key in (("ky_walk_body", "body"), ("ky_walk_style", "style")):
            if key in made:
                words.append(enum_name(scene, prop, made[key]))
    elif kind == "DANCE":
        if "style" in made:
            words.append(enum_name(scene, "ky_bounce_style", made["style"]))
        info = (results.record(rig, feature) or {}).get("info")
        if info:
            words.append(info.split(" from ")[0])
    span = results.frame_range(rig, feature)
    if span:
        words.append(frames_text(span, short=True))
    return DOT.join(words)


def motion_kind(context=None):
    """WALK, DANCE or IDLE: which motion the Motion section shows (panel state on the window manager, S1-95)."""
    holder = animate_ui.window_manager(context)
    return getattr(holder, "ky_motion_kind", "WALK") if holder is not None else "WALK"


def motion_status(context, rig):
    scene = context.scene
    kind = motion_kind(context)
    key = (
        "motion_status", _draw_epoch, _rig_signature(rig), _nla_count(rig), kind,
        rig.get(walk_generator._TAG_START) if rig is not None else None,
        rig.get(walk_generator._TAG_END) if rig is not None else None,
        str(rig.get(anti_stiff._RECORD, "")) if rig is not None else "",
        str(rig.get(bounce._TAG, "")) if rig is not None else "",
    )

    def _compute():
        feature, _operator, _noun, _icon, clear = MOTION[kind]
        applied = [other for other, *_rest in MOTION_KINDS if results.has_result(rig, MOTION[other][0])]
        if kind in applied:
            rest = [other for other in applied if other != kind]
            text = motion_summary(scene, rig, kind)
        else:
            rest, text = applied, ""
        if rest:
            text = " + ".join(([text] if text else []) + [MOTION[other][2] for other in rest])
        if kind not in applied and len(applied) == 1:
            # The Walk | Dance | Idle row is the session's (S1-95) and starts on Walk: a file with only a Dance or an
            # Idle still shows that motion's Clear (review fix).
            return text, MOTION[applied[0]][4], True, ICONS["clear"]
        return text, clear, kind in applied, ICONS["clear"]

    return _memo(key, _compute)


def draw_motion(layout, context):
    scene = context.scene
    rig = pm.current_rig(context)
    sig = _rig_signature(rig)
    # Walk | Dance | Idle is a tab row: on the window manager, so a click makes no undo step (S1-95, UX-16)
    layout.row(align=True).prop(animate_ui.window_manager(context), "ky_motion_kind", expand=True)
    kind = motion_kind(context)
    feature, operator, noun, icon, _clear = MOTION[kind]
    column = layout.column(align=True)
    song_name = ""
    if kind == "WALK":
        # B3: Style row, then Female|Male and In Place|Forward on one row (no duplicate Chest toggle; D-4).
        column.row(align=True).prop(scene, "ky_walk_style", expand=True)
        pair = layout.row()
        pair.row(align=True).prop(scene, "ky_walk_body", expand=True)
        pair.row(align=True).prop(scene, "ky_walk_mode", expand=True)
    elif kind == "DANCE":
        grid = column.grid_flow(row_major=True, columns=3, even_columns=True, align=True)
        for key in bounce.STYLES:
            grid.prop_enum(scene, "ky_bounce_style", key)
        song = bounce.sound_strip(scene)
        song_name = song.name if song is not None else ""
        beat = layout.column(align=True)
        if song is not None:
            beat.prop(scene, "ky_bounce_follow", text="Follow the Song (%s)" % song.name, toggle=True, icon="SOUND")
        if song is None or not scene.ky_bounce_follow:
            beat.prop(scene, "ky_bounce_bpm")
        row = beat.row(align=True)
        row.prop(scene, "ky_bounce_half", toggle=True)
        row.prop(scene, "ky_bounce_flip", toggle=True)
    else:
        column.prop(scene, "ky_idle_intensity", slider=True)
        anti_stiff.draw_breath(column, context)  # Breath Length in seconds, with its frames and breaths/min
    main_button(layout, operator, noun, icon, _feature_changed(scene, rig, feature, extra=song_name, sig=sig))
    if kind == "WALK":
        frame_note(layout, "from frame %d%s%s" % (scene.frame_current, DOT,
                                                activity.count_text(scene.ky_walk_cycles, "cycle")))
    else:
        frame_note(layout, frames_text(scene_frames(scene)))
    body = more(layout, "ky_more_motion")
    if body is None:
        return
    column = body.column(align=True)
    if kind == "WALK":
        column.prop(scene, "ky_walk_cycles")
        for name in ("ky_walk_stride", "ky_walk_step_height", "ky_walk_bounce", "ky_walk_hip_sway",
                     "ky_walk_arm_swing", "ky_walk_arm_spread", "ky_walk_looseness", "ky_walk_foot_roll"):
            column.prop(scene, name, slider=True)
        column.prop(scene, "ky_walk_arm_clear")   # W-01: hands held off the hips
        walk_generator.draw_cycle(column, context)  # Cycle Length in seconds, with its frames and steps/min
    elif kind == "DANCE":
        column.label(text="Changes this character right away:")  # Strength is per character since S1-31
        column.prop(scene, "ky_bounce_strength", slider=True)
        bounce.draw_axes(body, rig)   # Side (X) / Up-down (Y), keyable (R6)
        bounce.draw_dance(body, context)   # Phrasing, Blend In / Out (Q-02c): Make turns into Update Dance
    motion_import.draw_motion_import(body, context)   # VMD dance + camera, Beta (Q-27, inside Motion > More per B3)


class KYOUSHVI_PT_AnimateMotion(_Section):
    bl_label = "Motion"
    bl_idname = "KYOUSHVI_PT_AnimateMotion"
    bl_order = 20
    bl_options = set()  # the section most shots start with: open by default
    tab = "BODY"

    def draw_header(self, context):
        self.layout.label(icon=MOTION[motion_kind(context)][3])

    def draw_header_preset(self, context):
        draw_status(self.layout, context, "Motion", *motion_status(context, pm.current_rig(context)))

    def draw(self, context):
        draw_motion(self.layout, context)


# ---------------------------------------------------------------- Make it alive
def alive_status(_context, rig):
    raw = str(rig.get(magic._RECORD, "")) if rig is not None and magic._RECORD in rig else None
    key = ("alive_status", _draw_epoch, _rig_signature(rig), raw)

    def _compute():
        record = _json(rig, magic._RECORD) if raw is not None else None
        text = ""
        if record is not None:
            text = "Magic"
            if "start" in record:
                text += DOT + frames_text((int(record["start"]), int(record["end"])), short=True)
        return text, "kyoushvi.undo_magic", record is not None, ICONS["undo"]

    return _memo(key, _compute)


_MAGIC_UI_PARTS = (
    ("overlap", "Overlap"),
    ("easing", "Easing"),
    ("blinks", "Blinks"),
)


def draw_alive(layout, context):
    scene = context.scene
    rig = pm.current_rig(context)
    # D-4 / B3: Breathing is absorbed into Motion > Idle; Hair & Chest live in Hair & cloth.
    row = layout.row(align=True)
    for part, label in _MAGIC_UI_PARTS:
        row.prop(scene, "ky_magic_" + part, text=label, toggle=True)
    main_button(layout, "kyoushvi.magic", "Magic", ICONS["alive"], _feature_changed(scene, rig, results.MAGIC))
    magic.draw_problem(layout, context)   # red box + Forget Magic only when the copy is gone or the action replaced
    frame_note(layout, frames_text(scene_frames(scene)) + DOT + "Idle is in Motion")
    body = more(layout, "ky_more_alive")
    if body is None:
        return
    body.prop(scene, "ky_magic_strength", slider=True)
    magic.draw_eyes_options(body, context)   # W-03 Eye Glances
    # D-4: Overlap Selected lives inside Make it alive > More.
    box = body.box()
    box.label(text="Overlap selected bones", icon=ICONS["overlap"])
    ready = context.mode == "POSE" and len(getattr(context, "selected_pose_bones", None) or []) >= 2
    row = box.row(align=True)
    row.prop(scene, "ky_overlap_delay")
    button = row.row(align=True)
    button.enabled = ready
    button.operator("kyoushvi.overlap_selected", text="Make Overlap", icon=ICONS["overlap"])
    if not ready:
        _draw_wrapped(box, context, "INFO", "Needs Pose Mode with a bone and its children selected")


class KYOUSHVI_PT_AnimateAlive(_Section):
    bl_label = "Make it alive"
    bl_idname = "KYOUSHVI_PT_AnimateAlive"
    bl_order = 40
    bl_options = set()  # B3: open by default on Polish tab
    tab = "POLISH"

    def draw_header(self, _context):
        self.layout.label(icon=ICONS["alive"])

    def draw_header_preset(self, context):
        draw_status(self.layout, context, "Make it alive", *alive_status(context, pm.current_rig(context)))

    def draw(self, context):
        draw_alive(self.layout, context)


# ---------------------------------------------------------------- Face: Expressions & eyes + Lipsync (B3)
_QUICK_EXPRESSIONS = ("HAPPY", "SMUG", "WINK", "LAUGH", "SAD", "SURPRISED", "ANGRY", "SLEEPY")


def face_status(_context, rig):
    key = (
        "face_status", _draw_epoch, _rig_signature(rig),
        str(rig.get(face_sliders._NAMES, "")) if rig is not None else "",
        len(rig.ky_face_items) if rig is not None else 0,
    )

    def _compute():
        if rig is not None and face_sliders.is_set_up(rig):
            return activity.count_text(len(rig.ky_face_items), "slider"), "", False, ICONS["clear"]
        return "", "", False, ICONS["clear"]

    return _memo(key, _compute)


def lipsync_status(_context, rig):
    key = (
        "lipsync_status", _draw_epoch, _rig_signature(rig),
        str(rig.get(lipsync._RECORD, "")) if rig is not None else "",
    )

    def _compute():
        lipsynced = results.has_result(rig, results.LIPSYNC)
        if not lipsynced:
            return "", "kyoushvi.clear_lipsync", False, ICONS["clear"]
        made = (results.record(rig, results.LIPSYNC) or {}).get("settings") or {}
        text = os.path.basename(made["file"]) if made.get("file") else "Lipsync"
        return text, "kyoushvi.clear_lipsync", True, ICONS["clear"]

    return _memo(key, _compute)


def draw_face(layout, context):
    """Face tab, section 1 (B3): Expressions & eyes (<= 7 controls before More, full tools in More)."""
    scene = context.scene
    rig = pm.current_rig(context)
    sig = _rig_signature(rig)
    set_up, needs_update, has_holder = _face_ui_state(rig, sig=sig)
    if not set_up:
        main_button(layout, "kyoushvi.face_set_up", "Face Sliders", ICONS["face"])
        return
    setup_chores.draw_upgrade(layout, context)   # U-07: one 'Upgrade this file' instead of the red Update buttons
    found = face_semantic.controls(rig)
    recipes = face_semantic.recipes_for(found) if found else {}
    lit = face_semantic.active_expression(rig) if recipes else ""
    expr_map = {eid: text for eid, text, _tip, _rec in face_semantic.EXPRESSIONS}
    quick = [eid for eid in _QUICK_EXPRESSIONS if eid in recipes][:3]
    expr_row = layout.row(align=True)
    expr_row.operator("kyoushvi.face_zero", text="Neutral", depress=not lit)
    for eid in quick:
        expr_row.operator("kyoushvi.face_expression", text=expr_map[eid], depress=eid == lit).expression = eid
    eyes_row = layout.row(align=True)
    eyes_row.label(text="Eyes:")
    eyes_row.prop(scene, "ky_eyes_look", text="")
    eyes_row.prop(scene, "ky_eyes_blink", text="Auto Blink", toggle=True)
    main_button(layout, "kyoushvi.face_key", "", ICONS["key"], text="Key Expression")
    body = more(layout, "ky_more_face")
    if body is None:
        return
    if recipes:
        ebox = body.box()
        row = ebox.row(align=True)
        row.prop(scene, "ky_face_amount", slider=True)
        toggle = row.row(align=True)
        toggle.ui_units_x = 3.2
        autokey.draw(toggle, context)   # U-05: Blender's own Auto-key is the one keying switch
        grid = ebox.grid_flow(row_major=True, columns=4, even_columns=True, even_rows=True, align=True)
        for expression_id, text, _tip, _recipe in face_semantic.EXPRESSIONS:
            if expression_id in recipes:
                grid.operator("kyoushvi.face_expression", text=text,
                              depress=expression_id == lit).expression = expression_id
    eye_box = body.box()
    eye_box.label(text="Eyes options", icon="HIDE_OFF")
    rate_row = eye_box.row(align=True)
    rate_row.active = scene.ky_eyes_blink
    rate_row.prop(scene, "ky_eyes_blink_rate", text="Per minute")
    eye_box.prop(scene, "ky_eyes_darts", toggle=True)
    if scene.ky_eyes_look == "OBJECT":
        eye_box.prop(rig, face_semantic.TARGET, text="")
    made_eyes = face_semantic.has_result(rig)
    lit_eyes = made_eyes and face_semantic.changed(scene, rig)
    erow = eye_box.row(align=True)
    emain = erow.row(align=True)
    emain.operator("kyoushvi.make_eyes", text="Update Eyes" if lit_eyes else "Make Eyes",
                   icon=ICONS["update"] if lit_eyes else ICONS["eyes"], depress=lit_eyes)
    if made_eyes:
        erow.operator("kyoushvi.clear_eyes", text="", icon=ICONS["clear"])
    mouth_shapes.draw(body, context, rig)
    if found:
        face_semantic.draw_controls(body, context, rig, found)
    body.row(align=True).prop(scene, "ky_face_category", expand=True)
    body.template_list("KYOUSHVI_UL_FaceSliders", "", rig, "ky_face_items", rig, "ky_face_index", rows=8)
    if has_holder:
        body.operator("kyoushvi.select_slider_bone", text="Select Head (show keys)",
                      icon="RESTRICT_SELECT_OFF").part = "FACE"
    face = [c for c in rig.data.collections_all if c.name.lower().startswith("face")]
    if face:
        row = body.row(align=True)
        row.label(text="Face rig:")
        for collection in face:
            row.prop(collection, "is_visible", text=collection.name.replace("Face", "").strip(" ()") or "Show",
                     toggle=True)
    body.operator(asking("kyoushvi.face_remove"), text="Clear Face Sliders", icon=ICONS["clear"])   # asks first


def draw_lipsync(layout, context):
    """Face tab, section 2 (B3): Lipsync (Lyrics with folder button + Make Lipsync; Strength/Jaw/Vocal in More)."""
    scene = context.scene
    rig = pm.current_rig(context)
    sig = _rig_signature(rig)
    layout.prop(scene, "ky_lipsync_lyrics", text="Lyrics", icon="TEXT")   # FILE_PATH draws folder icon automatically
    path = scene.ky_lipsync_path
    vocal = _vocal_name(scene, rig, sig=sig)
    if vocal:
        lipsync.draw_vocal_warning(layout, context)
    changed = bool(path) and _feature_changed(scene, rig, results.LIPSYNC, sig=sig)
    button = main_button(layout, "kyoushvi.lipsync", "Lipsync", ICONS["lipsync"], changed,
                         text=None if changed else "Make Lipsync...")
    button.again = changed
    note_text = lipsync.button_note(scene, rig, changed)
    if vocal and vocal not in note_text:
        note_text = note_text + DOT + vocal
    frame_note(layout, note_text)
    body = more(layout, "ky_more_lipsync")
    if body is None:
        return
    sliders = body.column(align=True)
    sliders.prop(scene, "ky_lipsync_strength", slider=True)   # B3: Strength under More
    sliders.prop(scene, "ky_lipsync_jaw", slider=True)
    if vocal:
        row = body.row(align=True)
        row.label(text=vocal, icon="FILE_SOUND")
        on = scene.ky_lipsync_sound
        toggle = row.row(align=True)
        toggle.ui_units_x = 4.2
        toggle.prop(scene, "ky_lipsync_sound", toggle=True, text="Sound" if on else "Muted",
                    icon=ICONS["sound_on"] if on else ICONS["sound_off"])
        row.operator("kyoushvi.lipsync_clear_audio", text="Clear Vocal", icon=ICONS["clear"])


class KYOUSHVI_PT_AnimateFace(_Section):
    bl_label = "Expressions & eyes"
    bl_idname = "KYOUSHVI_PT_AnimateFace"
    bl_order = 30
    bl_options = set()  # B3: open by default on Face tab
    tab = "FACE"

    def draw_header(self, _context):
        self.layout.label(icon=ICONS["face"])

    def draw_header_preset(self, context):
        draw_status(self.layout, context, "Expressions & eyes", *face_status(context, pm.current_rig(context)))

    def draw(self, context):
        draw_face(self.layout, context)


class KYOUSHVI_PT_AnimateLipsync(_Section):
    bl_label = "Lipsync"
    bl_idname = "KYOUSHVI_PT_AnimateLipsync"
    bl_order = 31
    bl_options = set()  # B3: open by default on Face tab
    tab = "FACE"

    def draw_header(self, _context):
        self.layout.label(icon=ICONS["lipsync"])

    def draw_header_preset(self, context):
        draw_status(self.layout, context, "Lipsync", *lipsync_status(context, pm.current_rig(context)))

    def draw(self, context):
        draw_lipsync(self.layout, context)


# ---------------------------------------------------------------- Hands
HAND_ROWS = (("fist", "Fist"), ("thumb", "Thumb"), ("index", "Index"), ("middle", "Middle"), ("ring", "Ring"),
             ("pinky", "Pinky"), ("spread", "Spread"))


def hands_status(_context, rig):
    key = ("hands_status", _draw_epoch, _rig_signature(rig), rig is not None and hand_sliders._RECORD in rig)

    def _compute():
        set_up = hand_sliders.is_set_up(rig)
        return ("Sliders" if set_up else ""), "kyoushvi.hands_remove", set_up, ICONS["clear"]

    return _memo(key, _compute)


def draw_hands(layout, context):
    rig = pm.current_rig(context)
    sig = _rig_signature(rig)
    if not _has_hand_fingers(rig, sig=sig):
        _draw_wrapped(layout, context, "INFO", "This character has no finger controls")
        return
    if not hand_sliders.is_set_up(rig):
        main_button(layout, "kyoushvi.hands_set_up", "Hand Sliders", ICONS["hands"])
        _draw_wrapped(layout, context, "NONE", "Open or close each hand, and each finger, with sliders")
        return
    setup_chores.draw_upgrade(layout, context)   # U-07: older sliders (B-22, Q-17 fist fit) upgrade from one button
    # B3: Fist L/R + Spread L/R + Relax Hands + Key Hands before More (6 controls <= 12); individual fingers in More
    for kind, label in (("fist", "Fist"), ("spread", "Spread")):
        row = layout.row(align=True)
        for side in hand_sliders.SIDES:
            prop = hand_sliders.prop_name(kind, side)
            home = hand_sliders.home_of(rig, prop)
            if prop in home:
                row.prop(home, '["%s"]' % prop, text="%s %s" % (label, side), slider=True)
            else:
                row.label(text="-")
    layout.operator("kyoushvi.hands_relax", text="Relax Hands", icon=ICONS["hands"])
    autokey.draw(layout, context)
    main_button(layout, "kyoushvi.hands_key", "", ICONS["key"], text="Key Hands")
    body = more(layout, "ky_more_hands")
    if body is None:
        return
    table = body.column(align=True)
    split = table.split(factor=ui_style.SPLIT, align=True)
    split.label(text="")
    heads = split.row(align=True)
    heads.alignment = "EXPAND"
    for side, title in (("L", "Left"), ("R", "Right")):
        if hand_sliders.holder(rig, side) is not None:   # the column title selects that hand: its keys show
            heads.operator("kyoushvi.select_slider_bone", text=title, icon="RESTRICT_SELECT_OFF").part = side
        else:
            heads.label(text=title)
    for kind, title in HAND_ROWS:
        if kind in ("fist", "spread"):
            continue
        split = table.split(factor=ui_style.SPLIT, align=True)
        split.label(text=title)
        row = split.row(align=True)
        for side in hand_sliders.SIDES:
            prop = hand_sliders.prop_name(kind, side)
            home = hand_sliders.home_of(rig, prop)
            if prop in home:
                row.prop(home, '["%s"]' % prop, text="", slider=True)
            else:
                row.label(text="-")
    mrow = body.row(align=True)
    mrow.operator("kyoushvi.hands_mirror", text="Mirror L->R", icon=ICONS["mirror"]).to_right = True
    mrow.operator("kyoushvi.hands_mirror", text="Mirror R->L", icon=ICONS["mirror"]).to_right = False
    body.operator(asking("kyoushvi.hands_remove"), text="Clear Hand Sliders", icon=ICONS["clear"])   # asks first


class KYOUSHVI_PT_AnimateHands(_Section):
    bl_label = "Hands"
    bl_idname = "KYOUSHVI_PT_AnimateHands"
    bl_order = 22
    tab = "BODY"

    def draw_header(self, _context):
        self.layout.label(icon=ICONS["hands"])

    def draw_header_preset(self, context):
        draw_status(self.layout, context, "Hands", *hands_status(context, pm.current_rig(context)))

    def draw(self, context):
        draw_hands(self.layout, context)


# ---------------------------------------------------------------- Hair & cloth (Hair, Cloth, Chest, Breeze)
class _HairClothButton(character.RigOperator):
    """Physics and Damped Tracking (W-09, Kyoushvi 4 Dec 2026: "1 tombol itu ganti dengan physics dan damped
    tracking"): the chest first when Chest is on, then the hair and clothes that are on, moved by `ky_method`
    (sway_spring.METHODS), noted per character in ky_spring_method. Greyed out while Animate bakes (B-40): the bakes it
    calls would refuse with a traceback."""
    bl_options = {"REGISTER"}
    ky_method = "PHYSICS"

    def _run(self, context, modal):
        scene = context.scene
        rig = pm.current_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        hair_on = bool(scene.ky_motion_hair_on)
        cloth_on = bool(scene.ky_motion_clothes_on)
        chest_on = bool(scene.ky_chest_bounce) and _has_chest_bones(rig)
        if not (hair_on or cloth_on or chest_on):
            self.report({"WARNING"}, "Turn on at least one of Hair, Cloth or Chest first")
            return {"CANCELLED"}
        target = "BOTH" if hair_on and cloth_on else ("HAIR" if hair_on else "CLOTHES")
        spring = (hair_on or cloth_on) and bool(sway_spring.chains(rig, target))
        did_chest = False
        if chest_on:
            # B-40: the hair and clothes that are on are baked next with the panel's values, so the chest leaves them
            # to that bake (its own update started a job in a window, and that job refused this bake)
            with results.chest_leaves_spring(spring):
                res = bpy.ops.kyoushvi.bake_chest()
            did_chest = "FINISHED" in res
        if hair_on or cloth_on:
            scene.ky_motion_target = target
            if spring:
                if scene.ky_spring_method != self.ky_method:
                    scene.ky_spring_method = self.ky_method
                if modal:
                    return bpy.ops.kyoushvi.bake_spring("INVOKE_DEFAULT")
                return bpy.ops.kyoushvi.bake_spring()
        return {"FINISHED"} if did_chest else {"CANCELLED"}

    def invoke(self, context, _event):
        return self._run(context, modal=True)

    def execute(self, context):
        return self._run(context, modal=False)


class KYOUSHVI_OT_MakeHairCloth(_HairClothButton, Operator):
    bl_idname = "kyoushvi.make_hair_cloth"
    bl_label = "Make Hair & Cloth (Physics)"
    bl_description = (
        "Bake the hair and clothes that are on with physics: they swing, fall back and keep out of the body "
        "(Engine: Animate's spring, or the PMX author's rigid bodies). The chest too when Chest is on. "
        "Keys you set yourself stay untouched"
    )
    ky_method = "PHYSICS"


class KYOUSHVI_OT_MakeDampedTrack(_HairClothButton, Operator):
    bl_idname = "kyoushvi.make_damped_track"
    bl_label = "Make Hair & Cloth (Damped Tracking)"
    bl_description = (
        "Bake the hair and clothes that are on with damped tracking, as MikuMikuRig does: each bone lags a little "
        "behind the movement, then catches up. With After Physics on (under More) the Physics bake runs first and the "
        "tracking goes on top of it; off, the tracking alone, with no collision. Limit Distance keeps the hair off "
        "the face, Tracking Softness sets how much it lags. The chest too when Chest is on. "
        "Keys you set yourself stay untouched"
    )
    ky_method = "DAMPED"


def hair_status(context, rig):
    key = (
        "hair_status", _draw_epoch, _rig_signature(rig), _nla_count(rig), _driver_count(rig),
        str(rig.get(bounce._TAG, "")) if rig is not None else "",
        str(rig.get(sway_spring.LAYER_RECORD, "")) if rig is not None else "",
    )

    def _compute():
        words = []
        parts = results.spring_parts(rig) if rig is not None else {}
        made = [entry.get("settings") or {} for entry in parts.values()]
        physics = [settings for settings in made if settings.get("method") != "DAMPED"]   # W-09
        if physics:
            presets = sorted({settings.get("preset", "HAIR") for settings in physics})
            words.append("Spring " + "/".join(enum_name(context.scene, "ky_spring_preset", p) for p in presets))
            if any(settings.get("collide") for settings in physics):
                words.append("collide")
        if len(physics) < len(made):
            words.append("Damped Tracking on Physics" if any(settings.get("physics") for settings in made)
                         else "Damped Tracking")
        has_sway = (rig is not None and rig.pose is not None
                    and any(bone.get(sway_spring._SWAY_TAG) for bone in rig.pose.bones))
        if has_sway:
            words.append("breeze")
        has_chest = results.has_result(rig, results.CHEST)
        if has_chest:  # baked, or swung on the beat by the dance
            words.append("chest")
        has_any = rig is not None and (bool(parts) or has_chest or has_sway or sway_spring.layer_track(rig) is not None)
        return DOT.join(words), "kyoushvi.clear_hair_cloth", has_any, ICONS["clear"]

    return _memo(key, _compute)


def draw_hair(layout, context):
    """Polish tab, section 2 (B3/D-4/UX-05): single home for Hair, Cloth, Chest, and Breeze."""
    scene = context.scene
    rig = pm.current_rig(context)
    sig = _rig_signature(rig)
    has_chest = _has_chest_bones(rig, sig=sig)
    row = layout.row(align=True)
    row.prop(scene, "ky_motion_hair_on", text="Hair", toggle=True, icon=ICONS["hair_moves"])
    row.prop(scene, "ky_motion_clothes_on", text="Cloth", toggle=True, icon=ICONS["clothes_move"])
    chest_sub = row.row(align=True)
    chest_sub.active = has_chest
    chest_sub.prop(scene, "ky_chest_bounce", text="Chest", toggle=True, icon=ICONS["chest"])
    # B3: Feel on ONE row before More (per-part Cloth feel & Bones choice live in More).
    feel_prop = "ky_spring_preset_hair" if scene.ky_motion_target != "CLOTHES" else "ky_spring_preset"
    # The label sits on its own line: with "Feel:" beside it, five presets were cut ("Flo...") in a real 280 px
    # sidebar (windowed capture 1 Dec 2026), although the headless width estimate left 2.8 px.
    layout.label(text="Feel:")
    layout.row(align=True).prop(scene, feel_prop, expand=True)
    if rig is not None and rig.get("setup_wizard_pmx"):   # W-08: the PMX author's physics, for PMX characters
        layout.row(align=True).prop(scene, "ky_spring_engine", text="Engine")   # the Physics button's (W-09)
    col_row = layout.row(align=True)
    col_row.label(text="Collide:")
    col_row.prop(scene, "ky_spring_collide", text="Body")
    col_row.prop(scene, "ky_spring_collide_scene", text="Objects")
    # W-09 (Kyoushvi: "ditambahkan opsi limit distance, jadi ada opsi kapan aku harus memilih limit distance saja"):
    # Limit Distance is a switch of its own, under Body and Objects (a third checkbox in that row is cut at 280 px).
    layout.prop(scene, "ky_spring_limit", text="Limit Distance")
    if has_chest and scene.ky_chest_bounce:
        layout.prop(scene, "ky_chest_softness", text="Chest Softness", slider=True)   # B3: Chest Softness (0-1)
    spring_changed = _feature_changed(scene, rig, results.SPRING, sig=sig)
    chest_changed = has_chest and _feature_changed(scene, rig, results.CHEST, sig=sig)
    # W-09: two main buttons in one row ("disini buat 2 tombol"). The one the result was made with lights up when the
    # panel's choices changed (refresh icon, pressed in): "Update Damped Tracking" would not fit next to Physics.
    lit = spring_changed or chest_changed
    damped = scene.ky_spring_method == "DAMPED"
    row = layout.row(align=True)
    row.scale_y = MAIN_SCALE_Y
    row.operator("kyoushvi.make_hair_cloth", text="Physics", icon=ICONS["update"] if lit and not damped
                 else ICONS["hair"], depress=lit and not damped)
    row.operator("kyoushvi.make_damped_track", text="Damped Tracking",
                 icon=ICONS["update"] if lit and damped else ICONS["damped_track"], depress=lit and damped)
    note = frames_text(sway_spring.bake_range(scene)) + DOT + "redone after Motion"
    frame_note(layout, note)
    body = more(layout, "ky_more_hair")
    if body is None:
        return
    body.prop(scene, "ky_spring_softness", slider=True)   # W-09: Damped Tracking's lag (MMR's influence)
    body.prop(scene, "ky_spring_after_physics", text="After Physics")   # W-09 round 2: tracking on Physics
    if has_chest:
        crow = body.row(align=True)
        crow.operator("kyoushvi.bake_chest", text="Update Chest" if chest_changed else "Make Chest Only",
                      icon=ICONS["update"] if chest_changed else ICONS["chest"], depress=chest_changed)
        body.prop(scene, "ky_chest_bounce_strength", text="Chest Strength", slider=True)
    t_split = body.split(factor=ui_style.SPLIT, align=True)
    t_split.label(text="Bones")
    t_split.row(align=True).prop(scene, "ky_motion_target", expand=True)
    other_feel = "ky_spring_preset" if feel_prop == "ky_spring_preset_hair" else "ky_spring_preset_hair"
    other_label = "Cloth feel" if other_feel == "ky_spring_preset" else "Hair feel"
    f_split = body.split(factor=ui_style.SPLIT, align=True)
    f_split.label(text=other_label)
    f_split.row(align=True).prop(scene, other_feel, expand=True)
    # D-4: Sway renamed to Breeze under More
    bbox = body.box()
    bbox.label(text="Breeze (live hair motion)", icon=ICONS["sway"])
    brow = bbox.row(align=True)
    brow.operator("kyoushvi.add_sway", text="Make Breeze", icon=ICONS["sway"])
    brow.operator("kyoushvi.remove_sway", text="Clear Breeze", icon=ICONS["clear"])
    bcol = bbox.column(align=True)
    bcol.prop(scene, "ky_sway_strength", slider=True)
    bcol.prop(scene, "ky_sway_speed", slider=True)
    skirt_follow.draw(body, rig)   # R7: skirts next to the legs follow the thighs (sitting, kneeling)
    # D-5 / UX-05: single home for Every-frame keys (used by Spring, Copy Motion, and Ragdoll)
    body.prop(scene, keyops.EVERY_FRAME_PROP)


class KYOUSHVI_PT_AnimateHairCloth(_Section):
    bl_label = "Hair & cloth"
    bl_idname = "KYOUSHVI_PT_AnimateHairCloth"
    bl_order = 41
    bl_options = set()  # B3: open by default on Polish tab
    tab = "POLISH"

    def draw_header(self, _context):
        self.layout.label(icon=ICONS["hair"])

    def draw_header_preset(self, context):
        draw_status(self.layout, context, "Hair & cloth", *hair_status(context, pm.current_rig(context)))

    def draw(self, context):
        draw_hair(self.layout, context)


# ---------------------------------------------------------------- Ragdoll (Beta)
def ragdoll_status(context, rig):
    key = (
        "ragdoll_status", _draw_epoch, _rig_signature(rig),
        rig.get(ragdoll._TAG_START) if rig is not None else None,
        rig.get(ragdoll._TAG_END) if rig is not None else None,
    )

    def _compute():
        made = results.has_result(rig, results.RAGDOLL)
        if not made:
            return "Beta", "kyoushvi.clear_ragdoll", False, ICONS["clear"]
        settings = (results.record(rig, results.RAGDOLL) or {}).get("settings") or {}
        words = [enum_name(context.scene, "ky_ragdoll_mode", settings["mode"]) if "mode" in settings else "Ragdoll"]
        span = results.frame_range(rig, results.RAGDOLL)
        if span:
            words.append(frames_text(span, short=True))
        return DOT.join(words), "kyoushvi.clear_ragdoll", True, ICONS["clear"]

    return _memo(key, _compute)


def draw_ragdoll(layout, context):
    scene = context.scene
    rig = pm.current_rig(context)
    layout.row(align=True).prop(scene, "ky_ragdoll_mode", expand=True)
    hit_names = ()
    if scene.ky_ragdoll_mode == "POWERED":
        hits = ragdoll.hit_objects(scene, rig) if rig else []
        hit_names = tuple(sorted(obj.name for obj in hits))
        row = layout.row(align=True)
        row.label(text="Hit objects: %d" % len(hits), icon="OBJECT_DATA")
        row.operator("kyoushvi.add_hit_objects", text="", icon="ADD")
        row.operator("kyoushvi.clear_hit_objects", text="", icon=ICONS["clear"])
    main_button(layout, "kyoushvi.make_ragdoll", "Ragdoll", ICONS["ragdoll"],
                _feature_changed(scene, rig, results.RAGDOLL, extra=hit_names))
    frame_note(layout, "Beta" + DOT + "from frame %d%s%d frames" % (scene.frame_current, DOT, scene.ky_ragdoll_length))
    body = more(layout, "ky_more_ragdoll")
    if body is None:
        return
    column = body.column(align=True)
    if scene.ky_ragdoll_mode == "POWERED":
        column.prop(scene, "ky_ragdoll_muscle", slider=True)
        column.prop(scene, "ky_ragdoll_root_support", slider=True)
    else:
        column.prop(scene, "ky_ragdoll_stiffness", slider=True)
    column.prop(scene, "ky_ragdoll_length")
    column.prop(scene, "ky_ragdoll_push")


class KYOUSHVI_PT_AnimateRagdoll(_Section):
    bl_label = "Ragdoll (Beta)"
    bl_idname = "KYOUSHVI_PT_AnimateRagdoll"
    bl_order = 23
    tab = "BODY"

    def draw_header(self, _context):
        self.layout.label(icon=ICONS["ragdoll"])

    def draw_header_preset(self, context):
        draw_status(self.layout, context, "Ragdoll (Beta)", *ragdoll_status(context, pm.current_rig(context)))

    def draw(self, context):
        draw_ragdoll(self.layout, context)


# ---------------------------------------------------------------- Poses & library
def library_status(_context, _rig):
    """What the library holds, e.g. "3 poses . 1 motion" (it changes no character, so there is no Clear)."""
    listing = pose_library._listing
    key = ("lib_status", id(listing) if listing is not None else 0, len(listing[0]) if listing is not None else -1)

    def _compute():
        entries = pose_library.listing()[0]
        words = [activity.count_text(count, kind) for kind in ("pose", "motion")
                 for count in [sum(1 for entry in entries if entry["kind"] == kind)] if count]
        return DOT.join(words), "", False, ICONS["clear"]

    return _memo(key, _compute)


def draw_library(layout, context):
    """Body tab, section 2 (B3/UX-04): compact pose/motion picker + Apply before More; Copy & Save in More."""
    from setup_wizard.kyoushvi import copy_motion
    scene = context.scene
    entries, problems = pose_library.listing()
    if pose_library._draw_cache_enabled:
        rig = pm.current_rig(context)
        entries_key = (
            pose_library._draw_epoch,
            id(entries),
            len(entries),
            entries[0].get("id", "") if entries else "",
            pose_library._rig_signature(rig),
        )
        meta = pose_library._draw_cache.get(entries_key)
        if meta is not None:
            pose_library._draw_stats["hits"] += 1
            has_thumbs, by_id = meta
        else:
            pose_library._draw_stats["misses"] += 1
            has_thumbs = any(entry.get("thumbnail") for entry in entries)
            by_id = {entry["id"]: entry for entry in entries if "id" in entry}
            if len(pose_library._draw_cache) >= pose_library._DRAW_CACHE_MAX:
                pose_library._draw_cache.clear()
            pose_library._draw_cache[entries_key] = (has_thumbs, by_id)
        if pose_library.selected_entry is not pose_library._DEFAULT_SELECTED_ENTRY:
            entry = pose_library.selected_entry(scene)
        else:
            entry = by_id.get(scene.ky_library_item) if by_id else None
    else:
        has_thumbs = any(entry.get("thumbnail") for entry in entries)
        entry = pose_library.selected_entry(scene) if entries else None

    top = layout.row(align=True)
    top.operator("kyoushvi.pose_character", icon=ICONS["library"])
    pose_library.draw_back_to_ik(top, context)
    from setup_wizard.kyoushvi import posing
    posing.draw_rotate_sphere(top, layout, context)   # W-11
    column = layout.column(align=True)
    column.prop(scene, "ky_library_search", text="", icon="VIEWZOOM")
    if has_thumbs:
        column.template_icon_view(scene, "ky_library_item", show_labels=True, scale=5.0, scale_popup=5.0)
    row = column.row(align=True)
    row.prop(scene, "ky_library_item", text="")
    row.operator(pose_library.KYOUSHVI_OT_DeleteLibraryItem.bl_idname, text="", icon="TRASH")
    if problems:
        _draw_wrapped(layout, context, "ERROR", "%d unreadable file(s) in the library folder" % len(problems))
    opt = layout.column(align=True)
    row = opt.row(align=True)
    row.prop(scene, "ky_library_part", text="")
    row.prop(scene, "ky_library_flip", toggle=True)
    if entry is not None and entry["kind"] == "motion":
        opt.prop(scene, "ky_library_ease")
        copy_motion.draw_limbs(opt, context)
    else:
        row = opt.row(align=True)
        row.prop(scene, "ky_library_blend", slider=True)
        row.prop(scene, "ky_library_key", text="", icon="KEYINGSET", toggle=True)
    apply_row = layout.row(align=True)
    apply_row.scale_y = MAIN_SCALE_Y
    apply_row.operator(pose_library.KYOUSHVI_OT_ApplyLibraryItem.bl_idname, icon="PASTEDOWN")
    body = more(layout, "ky_more_library")
    if body is None:
        return
    copy_motion.draw_includes(body, context)
    copy_motion.draw_copy(body, context)
    box = body.box()
    scol = box.column(align=True)
    scol.prop(scene, "ky_library_name")
    scol.prop(scene, "ky_library_category")
    srow = box.row(align=True)
    srow.operator(pose_library.KYOUSHVI_OT_SavePose.bl_idname, icon="OUTLINER_OB_ARMATURE")
    srow.operator(pose_library.KYOUSHVI_OT_SaveMotion.bl_idname, icon="ACTION")
    srow.operator(pose_library.KYOUSHVI_OT_OpenLibraryFolder.bl_idname, text="", icon="FILE_FOLDER")


class KYOUSHVI_PT_AnimateLibrary(_Section):
    bl_label = "Poses & library"
    bl_idname = "KYOUSHVI_PT_AnimateLibrary"
    bl_order = 21
    tab = "BODY"

    def draw_header(self, _context):
        self.layout.label(icon=ICONS["library"])

    def draw_header_preset(self, context):
        draw_status(self.layout, context, "Poses & library", *library_status(context, None))

    def draw(self, context):
        draw_library(self.layout, context)


# Ordered by tab (Body 20-23, Face 30-31, Polish 40-41), then Easing (ae_curve.KYOUSHVI_PT_Easing, bl_order 42).
SECTIONS = (
    KYOUSHVI_PT_AnimateMotion, KYOUSHVI_PT_AnimateLibrary, KYOUSHVI_PT_AnimateHands, KYOUSHVI_PT_AnimateRagdoll,
    KYOUSHVI_PT_AnimateFace, KYOUSHVI_PT_AnimateLipsync,
    KYOUSHVI_PT_AnimateAlive, KYOUSHVI_PT_AnimateHairCloth,
)
SECTIONS_BY_TAB = {
    "BODY": (KYOUSHVI_PT_AnimateMotion, KYOUSHVI_PT_AnimateLibrary, KYOUSHVI_PT_AnimateHands,
             KYOUSHVI_PT_AnimateRagdoll),
    "FACE": (KYOUSHVI_PT_AnimateFace, KYOUSHVI_PT_AnimateLipsync),
    "POLISH": (KYOUSHVI_PT_AnimateAlive, KYOUSHVI_PT_AnimateHairCloth),
}
EASING_ORDER = 42
# The function behind each section's header: (context, rig) -> (text, Clear operator, enabled, icon).
STATUS = {
    KYOUSHVI_PT_AnimateMotion: motion_status,
    KYOUSHVI_PT_AnimateLibrary: library_status,
    KYOUSHVI_PT_AnimateHands: hands_status,
    KYOUSHVI_PT_AnimateRagdoll: ragdoll_status,
    KYOUSHVI_PT_AnimateFace: face_status,
    KYOUSHVI_PT_AnimateLipsync: lipsync_status,
    KYOUSHVI_PT_AnimateAlive: alive_status,
    KYOUSHVI_PT_AnimateHairCloth: hair_status,
}
_MOTION_TEXT = "Which body motion the Motion section makes"


def _kind_number(kind):
    return [value for value, _label, _description in MOTION_KINDS].index(kind)


def _get_scene_kind(_scene):
    """Scene.ky_motion_kind, kept for scripts and older tests: the choice is the window manager's."""
    return _kind_number(motion_kind())


def _set_scene_kind(_scene, number):
    animate_ui.window_manager().ky_motion_kind = MOTION_KINDS[number][0]


# Panel state (S1-95): a click on Walk | Dance | Idle makes no undo step on the window manager. Not animatable.
_WINDOW_PROPERTIES = {
    "ky_motion_kind": bpy.props.EnumProperty(name="Motion", items=MOTION_KINDS, default="WALK", options=set(),
                                             description=_MOTION_TEXT),
}
_SCENE_PROPERTIES = {
    # a pass-through to the window manager's choice for scripts and older tests; the panel never draws it
    "ky_motion_kind": bpy.props.EnumProperty(name="Motion", items=MOTION_KINDS, get=_get_scene_kind,
                                             set=_set_scene_kind, options={"HIDDEN"}, description=_MOTION_TEXT),
}
_CLASSES = (KYOUSHVI_OT_MakeHairCloth, KYOUSHVI_OT_MakeDampedTrack) + SECTIONS + ASK_CLASSES


def register():
    for name, prop in _SCENE_PROPERTIES.items():
        setattr(bpy.types.Scene, name, prop)
    for name, prop in _WINDOW_PROPERTIES.items():
        setattr(bpy.types.WindowManager, name, prop)
    for cls in _CLASSES:  # safe to repeat, like the rest of the fork
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    for tab, panels in SECTIONS_BY_TAB.items():
        animate_ui.TAB_PANELS[tab] = panels
    for name in _HARD_CACHE_HANDLERS:
        group = getattr(bpy.app.handlers, name)
        if _on_cache_invalidate not in group:
            group.append(_on_cache_invalidate)
    if _on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)
    invalidate_cache()


def unregister():
    if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)
    for name in _HARD_CACHE_HANDLERS:
        group = getattr(bpy.app.handlers, name)
        if _on_cache_invalidate in group:
            group.remove(_on_cache_invalidate)
    invalidate_cache()
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in _WINDOW_PROPERTIES:
        if hasattr(bpy.types.WindowManager, name):
            delattr(bpy.types.WindowManager, name)
    for name in _SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
