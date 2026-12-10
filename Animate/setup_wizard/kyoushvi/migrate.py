# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Bring Animate's data in a file up to date when the file opens (S1-05, RELIABILITY-11).

Kyoushvi's trial files come from many Animate versions (v0.6 to v0.8 in five days), each with a slightly different
layout. Before this, every feature guessed the older layouts on its own, missed actions nobody had assigned, and
showed red Update buttons for data that only needed moving. Now one load_post handler upgrades every character
of the file, then writes one Activity line saying what it changed (no line when nothing needed it):

- **sliders**: face sliders (kyf_*) and hand sliders (kyh_*) still on the rig object move onto their bone (the
  head, each hand's control) with their values, settings, keys and driver reads (slider_home.move). Hand sliders
  made by v0.7.5 (version 2) differ from today's only in where they live, so they count as up to date then.
- **slider paths**: every action that animates the rig or was made for it (its action, NLA strips, Magic's
  backup, unassigned actions with a slot named after it) gets its slider curves pointed at the bone the slider
  lives on now, and so do drivers (rig and shape keys). The key ledger follows (keyops.rename_paths).
- **chest ranges**: a chest bake from before ranges were remembered (bone["ky_chest"] = True) gets the frame
  range of its keys, so the chest keys the user adds later are no longer counted as baked.
- **vocal strips**: vocal strips lipsync made before strips were tracked join the scene's tracked list, and each
  character's lipsync record notes its own strips ("strips": [names]).
- **settings**: per-character settings (rig_settings): the picked character keeps what the panel showed; the
  other characters get the settings their results were made with, so picking them lights no false Update.

Every step is idempotent and runs on every load, so a layout that comes back is repaired again. Rigs get
`ky_settings.ky_schema = SCHEMA`. A rig saved by a newer Animate (higher schema) is left alone, with a WARNING;
a linked rig is left alone. A step that fails is logged with its traceback and the others still run.

API for lanes:
    add_step(name, run, describe, *, scene=False)   run(rig) -> int, or run(scene, fresh_rigs) -> int for scene steps;
                                                   describe(count) -> phrase for the Activity line
    remove_step(name) -> bool; seed_from_records(scene, rig) -> int
    upgrade() -> {"counts": {step: n}, "rigs": [names], "line": str, "skipped": [names], "newer": [names]}
    channels_of(rig) -> [(action, slot)]; actions_of(rig) -> [action]; broken_paths(rig) -> [(action, path, index)]
Spec: docs/kyoushvi/specs/S1-05.md.
"""
import json
import traceback

import bpy
from bpy.app.handlers import persistent

from setup_wizard.kyoushvi import (activity, anim_utils, character, chest_bounce, face_sliders, hand_sliders, keyops,
                                   lipsync, magic, results, rig_settings, slider_home)

SCHEMA = rig_settings.SCHEMA
SLIDER_PREFIXES = (face_sliders.PREFIX, hand_sliders.PREFIX)


class Step:
    __slots__ = ("name", "run", "describe", "scene")

    def __init__(self, name, run, describe, scene=False):
        self.name, self.run, self.describe, self.scene = name, run, describe, bool(scene)


STEPS = []   # in the order they run: the rig steps, then the scene steps


def add_step(name, run, describe, *, scene=False):
    """Add (or replace, by name) an upgrade step. Rig steps run first, for every editable character rig:
    run(rig) -> number of things changed. Scene steps then run per scene: run(scene, fresh) -> number, where
    `fresh` is the set of rigs that had schema 0 before this upgrade. describe(count) -> a short phrase for the one
    Activity line. Steps must be idempotent: they run on every load."""
    step = Step(name, run, describe, scene)
    for number, known in enumerate(STEPS):
        if known.name == name:
            STEPS[number] = step
            return step
    STEPS.append(step)
    return step


def remove_step(name):
    """Take a step out (by name). Returns True when there was one."""
    for number, known in enumerate(STEPS):
        if known.name == name:
            del STEPS[number]
            return True
    return False


def _plural(count, word, many=None):
    return "%d %s" % (count, word if count == 1 else (many or word + "s"))


# ---------------------------------------------------------------- which actions belong to a rig
def _strip_actions(strips):
    for strip in strips:
        if strip.type == "META":
            yield from _strip_actions(strip.strips)
        elif strip.action is not None:
            yield strip.action, strip.action_slot


def _object_slots(action):
    return [slot for slot in action.slots if slot.target_id_type in ("OBJECT", "UNSPECIFIED")]


def _slot_named(action, identifiers):
    return next((slot for slot in action.slots if slot.identifier in identifiers), None)


def _magic_backup(rig):
    """The action Undo Magic would bring back for `rig`, or None."""
    raw = rig.get(magic._RECORD)
    if not raw:
        return None
    try:
        name = json.loads(raw).get("backup")
    except (TypeError, ValueError, AttributeError) as error:
        activity.log(None, activity.WARNING, "%s's Magic record is unreadable (%s); its backup is left as it is" % (
            character.display_name(rig), error))
        return None
    return bpy.data.actions.get(name) if name else None


def channels_of(rig):
    """(action, slot) pairs that animate `rig` or were made for it: the rig's action and its slot, its NLA strips,
    Magic's backup of its action, and actions nobody uses whose slot is named after the rig. Never calls
    ActionSlot.users(): it crashes Blender 5.2 on armatures made from Python."""
    pairs, seen = [], set()

    def add(action, slot):
        if action is None or slot is None or action.library is not None:
            return
        key = (action.as_pointer(), slot.handle)
        if key not in seen:
            seen.add(key)
            pairs.append((action, slot))

    animation = rig.animation_data
    identifiers = {"OB" + rig.name}
    if animation is not None:
        add(animation.action, animation.action_slot)
        if animation.action_slot is not None:
            identifiers.add(animation.action_slot.identifier)
        for track in animation.nla_tracks:
            for action, slot in _strip_actions(track.strips):
                slots = _object_slots(action)
                add(action, slot if slot is not None else (slots[0] if len(slots) == 1 else None))
    backup = _magic_backup(rig)
    if backup is not None:
        slots = _object_slots(backup)
        add(backup, _slot_named(backup, identifiers) or (slots[0] if len(slots) == 1 else None))
    for action in bpy.data.actions:
        if action.library is None and action.users <= int(action.use_fake_user):
            add(action, _slot_named(action, identifiers))
    return pairs


def actions_of(rig):
    found = []
    for action, _slot in channels_of(rig):
        if action not in found:
            found.append(action)
    return found


def _bag(action, slot):
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                if bag.slot_handle == slot.handle:
                    return bag
    return None


def broken_paths(rig):
    """[(action, data_path, index)] of curves in the rig's actions (channels_of) that do not resolve on the rig."""
    broken = []
    for action, slot in channels_of(rig):
        bag = _bag(action, slot)
        for curve in (bag.fcurves if bag is not None else ()):
            try:
                rig.path_resolve(curve.data_path)
            except ValueError:
                broken.append((action, curve.data_path, curve.array_index))
    return broken


# ---------------------------------------------------------------- step: sliders onto their bones
def _move_sliders(rig):
    moved = 0
    face = face_sliders.holder(rig)
    props = slider_home.on_object(rig, face_sliders.PREFIX)
    if face is not None and props:
        moved += slider_home.move(rig, face, props)
    for side in hand_sliders.SIDES:
        bone = hand_sliders.holder(rig, side)
        props = [prop for prop in slider_home.on_object(rig, hand_sliders.PREFIX) if prop.endswith(side)]
        if bone is not None and props:
            moved += slider_home.move(rig, bone, props)
    # Version 3 of the hand sliders only moved them onto the hand bones (hand_sliders.VERSION): a version 2 make
    # whose sliders are on the bones now is a version 3 make. Version 1 still needs Update Hand Sliders.
    if (hand_sliders.is_set_up(rig) and rig.get(hand_sliders._VERSION, 1) == 2
            and not slider_home.on_object(rig, hand_sliders.PREFIX)):
        rig[hand_sliders._VERSION] = 3   # a note of where they live, not a slider moved: not counted
    return moved


# ---------------------------------------------------------------- step: slider paths in every action
def _object_slider(data_path):
    """The slider a path on the rig object names (["kyf_smile"] -> "kyf_smile"), or None."""
    if not (data_path.startswith('["') and data_path.endswith('"]')):
        return None
    name = keyops.unescape_identifier(data_path[2:-2])
    return name if name.startswith(SLIDER_PREFIXES) else None


def _slider_bone(rig, prop):
    """The pose bone that holds slider `prop` now, when it is not on the rig object any more; else None."""
    if prop in rig.keys():
        return None
    if prop.startswith(face_sliders.PREFIX):
        bone = face_sliders.holder(rig)
    else:
        bone = hand_sliders.holder(rig, prop[-1]) if prop[-1] in hand_sliders.SIDES else None
    return bone if bone is not None and prop in bone.keys() else None


def _merge_keys(source, target):
    """Copy the keys of `source` onto `target` at frames `target` has no key on."""
    frames = [point.co.x for point in target.keyframe_points]
    for point in source.keyframe_points:
        if any(abs(point.co.x - frame) < 1e-4 for frame in frames):
            continue
        new = target.keyframe_points.insert(point.co.x, point.co.y, options={"FAST"})
        new.interpolation = point.interpolation
        new.handle_left_type, new.handle_right_type = point.handle_left_type, point.handle_right_type
        new.handle_left, new.handle_right = point.handle_left, point.handle_right
    target.update()


def _fix_slider_paths(rig):
    fixed = 0
    for action, slot in channels_of(rig):
        bag = _bag(action, slot)
        if bag is None:
            continue
        renames = {}
        for curve in list(bag.fcurves):
            prop = _object_slider(curve.data_path)
            bone = _slider_bone(rig, prop) if prop else None
            if bone is None:
                continue
            new = slider_home.path(bone, prop)
            renames[curve.data_path] = new
            twin = bag.fcurves.find(new, index=curve.array_index)
            if twin is None:
                curve.data_path = new
            else:   # the bone's curve exists too (keyed after the move): keep it, adding the keys only the old had
                _merge_keys(curve, twin)
                bag.fcurves.remove(curve)
            fixed += 1
        if renames:
            keyops.rename_paths(action, renames, slot=slot)
    owners = [rig] + [key for key in bpy.data.shape_keys if key.library is None]
    for owner in owners:
        animation = owner.animation_data
        if animation is None:
            continue
        for curve in animation.drivers:
            touched = False
            for variable in curve.driver.variables:
                for target in variable.targets:
                    if target.id != rig:
                        continue
                    prop = _object_slider(target.data_path)
                    bone = _slider_bone(rig, prop) if prop else None
                    if bone is not None:
                        target.data_path = slider_home.path(bone, prop)
                        touched = True
                        fixed += 1
            if touched:
                curve.driver.is_valid = True
    if fixed:
        rig.update_tag()
    return fixed


# ---------------------------------------------------------------- step: chest bake ranges
def _chest_ranges(rig):
    fixed = 0
    for bone in chest_bounce.chest_bones(rig):
        tag = bone.get(chest_bounce._TAG)
        if not tag or isinstance(tag, str):
            continue   # never baked, or the ranges are known
        paths = {bone.path_from_id(prop) for prop in ("location", "rotation_quaternion", "rotation_euler")}
        frames = [point.co.x for curve in anim_utils.action_fcurves(rig) if curve.data_path in paths
                  for point in curve.keyframe_points]
        # an older bake counted every chest key of the bone as baked: the same keys, now as a range
        chest_bounce._store_ranges(bone, [[float(min(frames)), float(max(frames))]] if frames else [])
        fixed += 1
    return fixed


# ---------------------------------------------------------------- step: vocal strips
def _track_strips(scene, _fresh):
    editor = scene.sequence_editor
    if editor is None:
        return 0
    tracked = lipsync._tracked(scene)
    sounds = [strip for strip in editor.strips_all if strip.type == "SOUND"]
    guessed = [strip.name for strip in sounds if strip.name not in tracked and lipsync._made_before_tracking(strip)]
    noted = set(guessed)   # strips whose tracking changed: tracked on the scene, or noted by their character
    if guessed:
        tracked = tracked + guessed
        scene[lipsync._STRIPS] = json.dumps(tracked)
    names = set(tracked)
    for rig in character.all_rigs(scene):
        raw = rig.get(lipsync._RECORD) if rig.library is None else None
        if not raw:
            continue
        try:
            record = json.loads(raw)
        except ValueError as error:
            activity.log(None, activity.WARNING, "%s's lipsync record is unreadable (%s); its vocal strips are not "
                         "noted" % (character.display_name(rig), error))
            continue
        if "strips" in record or "start" not in record:
            continue
        vocal = ((results.record(rig, results.LIPSYNC) or {}).get("settings") or {}).get("file") or ""
        mine = [strip.name for strip in sounds if strip.name in names and strip.sound is not None
                and int(round(strip.frame_start)) == int(record["start"])
                and (not vocal or lipsync._same_file(strip.sound.filepath, vocal))]
        record["strips"] = mine
        rig[lipsync._RECORD] = json.dumps(record)
        noted.update(mine)
    return len(noted)


# ---------------------------------------------------------------- step: settings per character
def seed_from_records(scene, rig):
    """Store on `rig` the settings its recorded results were made with (results.scene_values), for every setting
    it has not stored yet. Returns how many values were stored."""
    have = rig_settings.values(rig)
    stored = 0
    for feature in results.SEED_ORDER:
        entry = results.record(rig, feature)
        if not entry:
            continue
        made = entry if feature == results.SPRING else entry.get("settings")
        if not made:
            continue
        for name, value in results.scene_values(scene, feature, made).items():
            key = rig_settings.key_of(name)
            if key in have or rig_settings.proxy_of(name) is None:
                continue
            rig_settings.set(rig, key, value, scene=scene)
            have[key] = value
            stored += 1
    return stored


def _seed_settings(scene, fresh):
    count = 0
    current = character.current(scene=scene)
    if current in fresh and rig_settings.shown(scene) is None:
        rig_settings.adopt(scene, current)   # the panel showed this one's settings: they stay its own
        count += 1
    for rig in character.all_rigs(scene):
        if rig in fresh and rig != rig_settings.shown(scene) and rig.library is None and seed_from_records(scene, rig):
            count += 1
    return count


add_step("sliders", _move_sliders, lambda n: "%s moved onto %s bone%s" % (
    _plural(n, "slider"), "its" if n == 1 else "their", "" if n == 1 else "s"))
add_step("slider paths", _fix_slider_paths,
         lambda n: "%s fixed, Magic backups too" % _plural(n, "slider key path"))
add_step("chest ranges", _chest_ranges, lambda n: "%s got %s frame range" % (
    _plural(n, "chest bake"), "its" if n == 1 else "their"))
add_step("vocal strips", _track_strips, lambda n: "%s tracked" % _plural(n, "vocal strip"), scene=True)
add_step("settings", _seed_settings, lambda n: "%s %s own settings" % (
    _plural(n, "character"), "keeps its" if n == 1 else "keep their"), scene=True)


# ---------------------------------------------------------------- the upgrade
def _run(step, failures, *args):
    try:
        return int(step.run(*args) or 0)
    except Exception as error:  # noqa: BLE001 - one step that breaks must not stop the others; it is logged below
        where = character.display_name(args[0]) if not step.scene else "scene " + args[0].name
        failures.setdefault(step.name, []).append((where, error, traceback.format_exc()))
        return 0


def _log_failures(failures):
    """One WARNING line per step that failed, naming where; the tracebacks go to the details."""
    for name, found in failures.items():
        first = found[0][1]
        activity.log(None, activity.WARNING, "Animate could not upgrade the %s of %s (%s: %s). The rest of the file "
                     "was upgraded; Copy Debug Info in About has the details" % (
                         name, ", ".join(where for where, _error, _text in found), type(first).__name__, first),
                     details="\n".join(text for _where, _error, text in found))


def upgrade():
    """Upgrade every character of the open file (see the module docstring). Returns what was done; writes one
    Activity line when something changed."""
    counts = {step.name: 0 for step in STEPS}
    touched, skipped, newer, fresh = [], [], [], set()
    failures = {}
    for rig in [obj for obj in bpy.data.objects if character.is_character(obj)]:
        if not rig_settings._writable(rig):
            skipped.append(rig.name)
            continue
        version = rig_settings.schema(rig)
        if version > SCHEMA:
            newer.append(rig.name)
            continue
        if version < SCHEMA:
            fresh.add(rig)
        for step in STEPS:
            if not step.scene:
                done = _run(step, failures, rig)
                counts[step.name] += done
                if done and rig.name not in touched:
                    touched.append(rig.name)
    for scene in bpy.data.scenes:
        if scene.library is not None:
            continue
        for step in STEPS:
            if step.scene:
                counts[step.name] += _run(step, failures, scene, fresh)
    for rig in fresh:
        rig_settings.stamp(rig)
    for scene in bpy.data.scenes:
        if scene.library is None:
            rig_settings.sync(scene)
    _log_failures(failures)
    phrases = [step.describe(counts[step.name]) for step in STEPS if counts[step.name]]
    line = ""
    if phrases:
        names = [character.display_name(bpy.data.objects[name]) for name in touched]
        shown = " (%s%s)" % (", ".join(names[:4]), ", ..." if len(names) > 4 else "") if names else ""
        line = "Upgraded this file from an older Animate%s: %s" % (shown, "; ".join(phrases))
        activity.log(None, activity.INFO, line)
    for name in newer:
        activity.log(None, activity.WARNING, "%s was saved by a newer Animate (data version %d, this one knows %d): "
                     "its Animate data is left as it is" % (name, rig_settings.schema(bpy.data.objects[name]),
                                                            SCHEMA))
    return {"counts": counts, "rigs": touched, "line": line, "skipped": skipped, "newer": newer,
            "fresh": sorted(rig.name for rig in fresh), "failed": sorted(failures)}


@persistent
def _on_load_post(*_args):
    upgrade()


def _data_open():
    """False while Blender starts up: add-ons register before the file loads, and load_post upgrades it then."""
    return isinstance(bpy.data, bpy.types.BlendData)


def register():
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)
    if _data_open():
        upgrade()   # switched on with a file already open


def unregister():
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
