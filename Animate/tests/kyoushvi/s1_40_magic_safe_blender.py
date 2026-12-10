# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-40: Magic never destroys work (D-15). Update Magic remakes only what changed, Undo Magic takes out only what
Magic did, and a missing safety copy changes nothing.

Spec: docs/kyoushvi/specs/S1-40.md. Synthetic characters from tools/kyoushvi/qa/invariants.py (Rigify Hero with
sliders, hair, skirt and chest, plus Twin), a real lipsync of a synthetic sung phrase (vowel_synth).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_40_magic_safe_blender.py

A  Magic -> Lipsync -> hand key -> Strength 1 -> 2 -> Update -> Undo, against the same work without Magic
B  a part switched off, Update with nothing changed, Undo on a character keyed only on its arms
C  the safety copy deleted: Update and Undo refuse, the panel shows Forget Magic, Forget Magic, Magic again
D  the character appended into a new file: the copy comes along, Undo is exact
E  a Magic made before S1-40: Undo with and without work after it, and Update
F  60 fps: the overlap delay is the same in seconds
"""
import json
import math
import os
import sys
import tempfile
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
WORK = Path(tempfile.mkdtemp(prefix="s1_40_magic_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))   # never the user's own log files

from qa import invariants, metrics, q_04_magic  # noqa: E402

RESULTS = []
CHAIN_ARM = ("upper_arm_fk.L", "forearm_fk.L", "hand_fk.L")
CHAIN_HEAD = ("neck", "head")
ONE_FRAME_AT_30 = 1.0 / 30.0     # the spec's overlap unit: one frame at 30 fps per chain level at Strength 1


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def info(text):
    print("INFO " + text, flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import animate_sections, character, keyops, magic, results, sway_spring  # noqa: E402

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)


# ---------------------------------------------------------------- helpers
def vocal_file():
    import vowel_synth
    from setup_wizard.kyoushvi import lyrics
    tokens, _skipped = lyrics.syllables("mabo pami bomu")
    signal, _truth, _closures = vowel_synth.phrase("female", tokens, seed=3)
    path = WORK / "vocal.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(vowel_synth.RATE)
        handle.writeframes((signal * 32767).astype("<i2").tobytes())
    return path


def prints(rig, test=None):
    """{(data path, index): keyops.curve_fingerprint} of the rig's own curves."""
    return {(c.data_path, c.array_index): keyops.curve_fingerprint(c) for c in keyops.fcurves(rig)
            if test is None or test(c.data_path)}


def action_prints(action, identifier):
    slot = next((s for s in action.slots if s.identifier == identifier), None)
    out = {}
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot) if slot is not None else None
            if bag is not None:
                out.update({(c.data_path, c.array_index): keyops.curve_fingerprint(c) for c in bag.fcurves})
    return out


def frames_of(rig, path, index=0):
    curve = keyops.find_fcurve(rig, path, index)
    return [p.co.x for p in curve.keyframe_points] if curve is not None else []


def rotation_path(bone):
    attr = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}.get(bone.rotation_mode,
                                                                                         "rotation_euler")
    return bone.path_from_id(attr)


def chain_frames(rig, bones):
    return {name: frames_of(rig, rotation_path(rig.pose.bones[name]), 0) for name in bones if name in rig.pose.bones}


def shifts_in_seconds(before, after, start, end, fps):
    """{bone: (shift of every key inside [start, end] in seconds, largest move of a key outside)} or None for a bone
    whose keys do not line up (a key added or lost)."""
    out = {}
    for name, old in before.items():
        new = after.get(name, [])
        if len(new) != len(old) or not old:
            out[name] = None
            continue
        inside = {round((b - a) / fps, 6) for a, b in zip(old, new) if start - 0.01 <= a <= end + 0.01}
        outside = max([abs(b - a) for a, b in zip(old, new) if not start - 0.01 <= a <= end + 0.01] or [0.0])
        out[name] = (inside.pop() if len(inside) == 1 else None, outside)
    return out


def role_test(ctx, *roles):
    def test(path):
        bone, _rest = keyops.split_bone_path(path)
        return ctx.roles.get(bone) in roles
    return test


def slider_test(path):
    return '["kyf_' in path


def magic_tracks(rig):
    animation = rig.animation_data
    return [t.name for t in animation.nla_tracks if t.name.startswith("Animate Magic")] if animation else []


def magic_actions():
    return sorted(a.name for a in bpy.data.actions if a.name.startswith("Animate Magic"))


def layer_angle(rig, bone_name, track_name=None):
    """Largest rotation (degrees) a Magic NLA layer gives `bone_name` (supports both quaternion and Euler controls)."""
    track = rig.animation_data.nla_tracks.get(track_name or magic.TRACK)
    if track is None or not len(track.strips):
        return 0.0
    strip = track.strips[0]
    q_path = 'pose.bones["%s"].rotation_quaternion' % bone_name
    e_path = 'pose.bones["%s"].rotation_euler' % bone_name
    q_vals, e_cols = [], {}
    for layer in strip.action.layers:
        for lstrip in layer.strips:
            bag = lstrip.channelbag(strip.action_slot)
            for curve in (bag.fcurves if bag else ()):
                if curve.data_path == q_path and curve.array_index == 0:
                    q_vals = [p.co.y for p in curve.keyframe_points]
                elif curve.data_path == e_path:
                    e_cols[curve.array_index] = [p.co.y for p in curve.keyframe_points]
    if q_vals:
        return max(math.degrees(2.0 * math.acos(max(-1.0, min(1.0, w)))) for w in q_vals)
    if e_cols:
        mode = rig.pose.bones[bone_name].rotation_mode
        n = min(len(col) for col in e_cols.values())
        return max(math.degrees(Euler((e_cols.get(0, [0.0] * n)[i], e_cols.get(1, [0.0] * n)[i],
                                       e_cols.get(2, [0.0] * n)[i]), mode).to_quaternion().angle) for i in range(n))
    return 0.0


def motion_layer_peak(rig):
    """Peak rotation angle (deg) written by Magic's Q-04 motion layer across its bones."""
    track = rig.animation_data.nla_tracks.get(magic.MOTION_TRACK)
    if track is None or not len(track.strips):
        return 0.0
    strip = track.strips[0]
    bones = set()
    for layer in strip.action.layers:
        for lstrip in layer.strips:
            bag = lstrip.channelbag(strip.action_slot)
            for curve in (bag.fcurves if bag else ()):
                bone, _rest = keyops.split_bone_path(curve.data_path)
                if bone:
                    bones.add(bone)
    return max((layer_angle(rig, name, magic.MOTION_TRACK) for name in bones), default=0.0)


def press(idname, **props):
    return invariants.press(idname, **props)


def lipsync(ctx):
    ctx.scene.frame_current = ctx.scene.frame_start
    return press("kyoushvi.lipsync", filepath=str(VOCAL))


def hand_key(ctx, seconds=2.5, value=0.3141):
    """A key the user sets on the left hand after Magic, on a curve that already exists."""
    frame = ctx.scene.frame_start + int(round(seconds * ctx.fps))
    path = rotation_path(ctx.hero.pose.bones["hand_fk.L"])
    keyops.write_curve(keyops.find_fcurve(ctx.hero, path, 1), [frame], [value])
    return path, 1, frame, value


def has_key(rig, path, index, frame, value):
    curve = keyops.find_fcurve(rig, path, index)
    return any(abs(p.co.x - frame) < 1e-3 and abs(p.co.y - value) < 1e-5 for p in (curve.keyframe_points if curve else ()))


def changed_domains(changes):
    return {domain: found[:3] for domain, found in changes.items() if found}


VOCAL = vocal_file()
invariants.build_characters(WORK)
PATH30 = invariants.base_file(WORK, 30)
CLEAN30 = invariants.base_file(WORK, 30, seeded=False)
PATH60 = invariants.base_file(WORK, 60)

# ================================================================ A: the same work with and without Magic
ctx = invariants.open_file(PATH30)
ok_y, text_y = lipsync(ctx)
user_y = hand_key(ctx)
plain_print = keyops.fingerprint(ctx.hero)
plain_snapshot = invariants.snapshot(ctx)
check("A0 without Magic: Lipsync and a hand key made", ok_y and has_key(ctx.hero, *user_y), text_y)

ctx = invariants.open_file(PATH30)
hero, start, end, fps = ctx.hero, ctx.scene.frame_start, ctx.scene.frame_end, ctx.fps
before_prints = prints(hero)
before_chain = chain_frames(hero, CHAIN_ARM + CHAIN_HEAD)
own_action = hero.animation_data.action
started = time.perf_counter()
ok, text = press("kyoushvi.magic")
info("Magic took %.2f s" % (time.perf_counter() - started))
record = json.loads(hero.get("ky_magic", "{}"))
copy = hero.get("ky_magic_backup")
check("A1 Make Magic finished and keeps a copy of the animation from before it, held by the rig",
      ok and isinstance(copy, bpy.types.Action) and copy.name == record.get("backup")
      and action_prints(copy, hero.animation_data.action_slot.identifier) == before_prints, text)
check("A1 ... the copy is not on the timeline (no NLA track of it) and the rig keeps its own action",
      not [t for t in hero.animation_data.nla_tracks if any(s.action == copy for s in t.strips)]
      and hero.animation_data.action == own_action, [t.name for t in hero.animation_data.nla_tracks])
magic_chain = chain_frames(hero, CHAIN_ARM + CHAIN_HEAD)
first = shifts_in_seconds(before_chain, magic_chain, start, end, fps)
motion_track = hero.animation_data.nla_tracks.get(magic.MOTION_TRACK)
motion_strip = motion_track.strips[0] if motion_track and len(motion_track.strips) else None
first_peak = motion_layer_peak(hero)
# Q-04: overlap & easing live in Magic's Combine layer limited to [start, end]; user's own chain keys never move
check("A2 overlap: user's own chain keys do not shift; Magic's motion layer covers [start, end] (Q-04)",
      all(first[name] is not None and first[name][0] == 0.0 for name in first)
      and motion_strip is not None and int(round(motion_strip.frame_start)) == start
      and int(round(motion_strip.frame_end)) == end,
      (first, motion_strip.frame_start if motion_strip else None, motion_strip.frame_end if motion_strip else None))
check("A2 ... the motion layer carries real follow-through lag on the chain (Q-04)",
      first_peak > 0.2 and json.loads(hero.get("ky_magic", "{}")).get("schema") == magic.SCHEMA,
      (round(first_peak, 3), record.get("motion", {}).get("lag")))
check("A2 ... keys outside the frame range do not move", all(first[name][1] < 1e-6 for name in first), first)

ok, text = lipsync(ctx)
lipsync_print = keyops.fingerprint(hero, paths=slider_test)
user = hand_key(ctx)
check("A3 Lipsync and a hand key after Magic", ok and has_key(hero, *user), text)
secondary_before = prints(hero, role_test(ctx, "HAIR", "CLOTHES", "CHEST"))
shoulder_before = layer_angle(hero, "shoulder.L")
ctx.scene.ky_magic_strength = 2.0
started = time.perf_counter()
ok, text = press("kyoushvi.magic")
info("Update Magic took %.2f s" % (time.perf_counter() - started))
check("A4 Strength 2 lights Update and the press updates Magic", ok and "Magic updated" in text, text)
check("A4 ... the lipsync's keys are exactly as the lipsync made them",
      keyops.fingerprint(hero, paths=slider_test) == lipsync_print)
check("A4 ... the hand key made after Magic is still there with its value", has_key(hero, *user), user)
second = shifts_in_seconds(before_chain, chain_frames(hero, CHAIN_ARM + CHAIN_HEAD), start, end, fps)
second_peak = motion_layer_peak(hero)
check("A4 ... Strength 2 rebuilds the motion layer with stronger lag while user chain keys stay untouched (Q-04)",
      all(second.get(name) is not None and second[name][0] == 0.0 for name in CHAIN_HEAD + CHAIN_ARM[:2])
      and second_peak > first_peak * 1.15, (round(first_peak, 3), round(second_peak, 3)))
shoulder_after = layer_angle(hero, "shoulder.L")
check("A4 ... the breathing layer was made again, twice as deep",
      shoulder_before > 0 and 1.9 <= shoulder_after / shoulder_before <= 2.1, (shoulder_before, shoulder_after))
check("A4 ... hair, clothes and chest keys were not touched (their settings did not change)",
      prints(hero, role_test(ctx, "HAIR", "CLOTHES", "CHEST")) == secondary_before)
started = time.perf_counter()
ok, text = press("kyoushvi.undo_magic")
info("Undo Magic took %.2f s" % (time.perf_counter() - started))
check("A5 Undo Magic finished", ok, text)
check("A5 ... the whole animation is exactly the same work made without Magic (every field of every key)",
      keyops.fingerprint(hero) == plain_print)
undone = invariants.snapshot(ctx)
changes, _owned = invariants.compare(ctx, plain_snapshot, undone)
check("A5 ... and so are the pose, rotation modes, settings, NLA, the other character and the scene",
      not changed_domains(changes), changed_domains(changes))
check("A5 ... no Magic layer, copy, record or token is left",
      not magic_tracks(hero) and not magic_actions() and "ky_magic" not in hero and "ky_magic_backup" not in hero
      and "ky_magic_token" not in hero.animation_data.action, (magic_tracks(hero), magic_actions()))

# ================================================================ B: one part off, nothing changed, a clean rig
ctx = invariants.open_file(CLEAN30)
hero, start, end, fps = ctx.hero, ctx.scene.frame_start, ctx.scene.frame_end, ctx.fps
for name, degrees in (("upper_arm_fk.L", 40.0), ("forearm_fk.L", 30.0), ("hand_fk.L", 20.0), ("head", 15.0)):
    bone = hero.pose.bones[name]
    bone.rotation_mode = "QUATERNION"
    path = bone.path_from_id("rotation_quaternion")
    frames = [start + round(s * fps) for s in (0.5, 2.0, 4.0)]
    for index, values in ((0, [1.0, math.cos(math.radians(degrees) / 2), 1.0]),
                          (1, [0.0, math.sin(math.radians(degrees) / 2), 0.0])):
        keyops.write(hero, None, path, index, frames, values, interpolation="LINEAR")
# A strand named in pinyin and in no bone collection (NTE, Endfield): the spring files it under Hair itself (B-23),
# so Magic must own and take out its keys too.
bpy.context.view_layer.objects.active = hero
bpy.ops.object.mode_set(mode="EDIT")
edit = hero.data.edit_bones
parent = edit["head"]
for name in ("Bn_houfa_01", "Bn_houfa_02"):
    strand = edit.new(name)
    strand.head = parent.tail + Vector((0.0, 0.06, -0.02)) if parent.name == "head" else parent.tail
    strand.tail = strand.head + Vector((0.0, 0.02, -0.08))
    strand.parent = parent
    parent = strand
bpy.ops.object.mode_set(mode="OBJECT")
ctx.refresh()
check("B0 the pinyin strand is in no bone collection yet",
      not list(hero.data.bones["Bn_houfa_01"].collections), [c.name for c in hero.data.bones["Bn_houfa_01"].collections])
clean_before = invariants.snapshot(ctx)
clean_print = keyops.fingerprint(hero)
ok, text = press("kyoushvi.magic")
from setup_wizard.kyoushvi import face_sliders  # noqa: E402
blink_path = face_sliders.slider_path(hero, face_sliders.prop_name(magic.blink_key(hero)))
blink_values = [p.co.y for p in keyops.find_fcurve(hero, blink_path, 0).keyframe_points] \
    if keyops.find_fcurve(hero, blink_path, 0) else []
check("B1 Magic on a character keyed only on its arms and head: the eyes blink (the slider reaches 1)",
      ok and blink_values and max(blink_values) > 0.99, text)
strand_path = hero.pose.bones["Bn_houfa_02"].path_from_id("rotation_quaternion")
# D-5 (Q-06): Every-frame keys is off by default, so the strand keeps only the keys its swing needs (10 here, not
# one per frame); they are Magic's hair keys and the strand turns with them
strand_rows = [row for row in keyops.owned(hero, magic.FEATURES["hair"]) if row.data_path == strand_path]
strand_turns = [[keyops.find_fcurve(hero, strand_path, index).evaluate(frame) for index in range(4)]
                for frame in range(round(strand_rows[0].first), round(strand_rows[0].last) + 1)] if strand_rows else []
check("B1 ... the pinyin strand follows the head too (it got spring keys)",
      len(frames_of(hero, strand_path, 0)) >= 2 and strand_rows
      and max(max(column) - min(column) for column in zip(*strand_turns)) > 1e-3,
      (len(frames_of(hero, strand_path, 0)), [(row.first, row.last, row.count) for row in strand_rows]))
spring = results.spring_parts(hero)
check("B1 ... its hair and clothes count as Hair & cloth results, with the Feels Magic used",
      set(spring) == {"HAIR", "CLOTHES"} and all(entry.get("start") == start and entry.get("end") == end
                                                 for entry in spring.values()), spring)
kept_parts = prints(hero, lambda p: not slider_test(p))
kept_layer = layer_angle(hero, "shoulder.L")
ctx.scene.ky_magic_blinks = False
ok, text = press("kyoushvi.magic")
check("B2 Blinks off and Update: the blink keys are gone, the eyes open again",
      ok and keyops.find_fcurve(hero, blink_path, 0) is None
      and abs(face_sliders.owner(hero).get(face_sliders.prop_name(magic.blink_key(hero)), 0.0)) < 1e-9, text)
check("B2 ... overlap, easing, hair, clothes, chest and breathing are as they were",
      prints(hero, lambda p: not slider_test(p)) == kept_parts and abs(layer_angle(hero, "shoulder.L") - kept_layer) < 1e-9,
      text)
same = keyops.fingerprint(hero)
ok, text = press("kyoushvi.magic")
check("B3 pressed again with nothing changed: nothing changes", ok and "up to date" in text
      and keyops.fingerprint(hero) == same, text)
ok, text = press("kyoushvi.undo_magic")
check("B4 Undo Magic: every key back, Magic's own curves gone",
      ok and keyops.fingerprint(hero) == clean_print, text)
changes, _owned = invariants.compare(ctx, clean_before, invariants.snapshot(ctx))
check("B4 ... the unkeyed pose of hair, chest and breathing controls is back too, and Hair & cloth's record is gone",
      not changed_domains(changes) and not results.spring_parts(hero), changed_domains(changes))

ok, text = press("kyoushvi.magic")
hair_test = role_test(ctx, "HAIR", "CLOTHES")
magic_hair = prints(hero, hair_test)
from setup_wizard.kyoushvi import secondary  # noqa: E402
secondary.rebake_spring(ctx.scene, hero)     # what a new Walk or Dance does to the recorded Hair & cloth results
# Q-12: the re-bake is Hair & cloth's spring layer now, over the hair's own keys: the hair as it shows, not only the
# rig's action, is what Undo Magic must leave alone
shown_names = [name for name in hero.pose.bones.keys() if hair_test(hero.pose.bones[name].path_from_id("location"))]


def hair_shown():
    out = []
    for frame in range(ctx.scene.frame_start, ctx.scene.frame_end + 1, 7):
        ctx.scene.frame_set(frame)
        out.append([tuple(round(v, 5) for v in hero.pose.bones[n].matrix_basis.to_quaternion()) for n in shown_names])
    return out


rebaked = prints(hero, hair_test)
rebaked_shown = hair_shown()
ok_undo, text = press("kyoushvi.undo_magic")
check("B5 hair baked again after Magic (a new motion's re-bake) is Hair & cloth's now: Undo Magic leaves it",
      ok and ok_undo and magic_hair and shown_names and sway_spring.layer_keys(hero) > 0
      and prints(hero, hair_test) == rebaked and hair_shown() == rebaked_shown
      and {"HAIR", "CLOTHES"} <= set(results.spring_parts(hero)), text)

# ================================================================ C: the safety copy deleted
ctx = invariants.open_file(PATH30)
hero = ctx.hero
ok, text = press("kyoushvi.magic")
copy = hero.get("ky_magic_backup")
copy_name = copy.name if copy else ""
bpy.data.actions.remove(copy)
after_magic = keyops.fingerprint(hero)
actions = sorted(a.name for a in bpy.data.actions)
ctx.scene.ky_magic_strength = 1.5
ok, text = press("kyoushvi.magic")
check("C1 the copy deleted: Update Magic refuses and says why",
      not ok and "safety copy" in text and copy_name in text, text)
check("C1 ... and nothing changed: every key, every action", keyops.fingerprint(hero) == after_magic
      and sorted(a.name for a in bpy.data.actions) == actions and hero.animation_data.action is not None)
ok, text = press("kyoushvi.undo_magic")
check("C2 Undo Magic refuses too, nothing changed", not ok and keyops.fingerprint(hero) == after_magic, text)
check("C3 the panel's problem line says it", "safety copy" in magic.problem(hero), magic.problem(hero))


class _Layout:
    """Records what a draw function puts in the panel."""

    def __init__(self, seen):
        self.seen, self.alert = seen, False

    def box(self):
        return _Layout(self.seen)

    def column(self, **_kwargs):
        return _Layout(self.seen)

    def row(self, **_kwargs):
        return _Layout(self.seen)

    def label(self, text="", icon="NONE"):
        self.seen.append(("label", text, icon))

    def operator(self, idname, text="", icon="NONE"):
        self.seen.append(("operator", idname, icon))


seen = []
drawn = magic.draw_problem(_Layout(seen), bpy.context)
check("C3 ... and draw_problem draws it with a Forget Magic button",
      drawn and ("operator", "kyoushvi.forget_magic", "UNLINKED") in seen and any(k == "label" for k, *_r in seen), seen)


class _PanelLayout:
    """Records the operators a whole section draws, in order; any other layout call gives another recorder."""

    def __init__(self, operators):
        self.operators = operators

    def operator(self, idname, **_kwargs):
        self.operators.append(idname)
        return SimpleNamespace()

    def panel(self, _idname, **_kwargs):
        return _PanelLayout(self.operators), None   # More stays closed: only the section's own rows

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: _PanelLayout(self.operators)


def alive_operators():
    """The operators the Make it alive section draws for the current character, as the panel draws them."""
    drawn = []
    animate_sections.draw_alive(_PanelLayout(drawn), bpy.context)
    return drawn


drawn = alive_operators()
check("C3 ... and the Make it alive section shows it right under the Magic button (ui wiring)",
      "kyoushvi.magic" in drawn and drawn[drawn.index("kyoushvi.magic") + 1:][:1] == ["kyoushvi.forget_magic"], drawn)
ok, text = press("kyoushvi.forget_magic")
check("C4 Forget Magic: the keys stay, Magic's record and breathing layer are gone",
      ok and keyops.fingerprint(hero) == after_magic and "ky_magic" not in hero and not magic_tracks(hero)
      and not [f for f in keyops.features(hero) if f.startswith("magic.")] and not magic.problem(hero), text)
ok, text = press("kyoushvi.magic")
check("C5 Magic can be made again afterwards, with a new copy",
      ok and isinstance(hero.get("ky_magic_backup"), bpy.types.Action), text)
check("C5 ... and the section shows no Forget Magic while the copy is there",
      "kyoushvi.magic" in alive_operators() and "kyoushvi.forget_magic" not in alive_operators(), alive_operators())

# ================================================================ D: appended into a new file
ctx = invariants.open_file(PATH30)
pre_magic = keyops.fingerprint(ctx.hero)
ok, text = press("kyoushvi.magic")
source = WORK / "s1_40_append_source.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(source), copy=True, check_existing=False)
bpy.ops.wm.read_homefile(use_empty=True)
if not addon_utils.check("setup_wizard")[1]:
    invariants.enable_addon()
with bpy.data.libraries.load(str(source), link=False) as (_src, dst):
    dst.objects = ["Hero"]
appended = dst.objects[0]
bpy.context.scene.collection.objects.link(appended)
bpy.context.view_layer.update()
character.invalidate()
copy = appended.get("ky_magic_backup")
check("D1 Append brings the copy of the animation along", ok and isinstance(copy, bpy.types.Action),
      (text, copy, [a.name for a in bpy.data.actions]))
character.pick(bpy.context, appended)
ok, text = press("kyoushvi.undo_magic")
check("D2 Undo Magic on the appended character gives back the animation from before Magic, exactly",
      ok and keyops.fingerprint(appended) == pre_magic and not magic_actions(), text)


# ================================================================ E: a Magic made before S1-40
def depths(rig):
    out = {}
    for chain in magic.CHAINS:
        names = {n for n in chain if n in rig.pose.bones}
        for name in names:
            depth, parent = 0, rig.pose.bones[name].parent
            while parent is not None:
                depth += parent.name in names
                parent = parent.parent
            if depth:
                out[name] = depth
    return out


def legacy_magic(ctx, strength=1.0):
    """What Make Magic did before S1-40: copy the action (fake user, by name only), shift whole chain curves, ease
    every linear upper-body key, add the breathing layer, and write a record without a schema."""
    hero, scene = ctx.hero, ctx.scene
    animation = hero.animation_data
    action = animation.action
    backup = action.copy()
    backup.name = "Animate Magic backup " + hero.name
    backup.use_fake_user = True
    hero["ky_magic"] = json.dumps({"backup": backup.name, "action": action.name, "blend": animation.action_blend_type,
                                   "start": scene.frame_start, "end": scene.frame_end})
    delay = max(1, round(strength * ctx.fps / 30.0))
    levels = depths(hero)
    for curve in keyops.fcurves(hero):
        name, rest = keyops.split_bone_path(curve.data_path)
        if name in levels and rest.startswith("."):
            for point in curve.keyframe_points:
                for attr in ("co", "handle_left", "handle_right"):
                    getattr(point, attr).x += delay * levels[name]
            curve.update()
        if magic._UPPER_BODY.match(curve.data_path):
            for point in curve.keyframe_points:
                if point.interpolation == "LINEAR":
                    point.interpolation = "BEZIER"
                    point.handle_left_type = point.handle_right_type = "AUTO_CLAMPED"
            curve.update()
    layer = bpy.data.actions.new("Animate Magic " + hero.name)
    slot = layer.slots.new(id_type="OBJECT", name=hero.name)
    bag = layer.layers.new("Layer").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    for index, (a, b) in enumerate(((1.0, 0.9998), (0.0, 0.02))):
        curve = bag.fcurves.new('pose.bones["shoulder.L"].rotation_quaternion', index=index)
        curve.keyframe_points.insert(scene.frame_start, a)
        curve.keyframe_points.insert(scene.frame_start + 50, b)
    track = animation.nla_tracks.new()
    track.name = "Animate Magic"
    strip = track.strips.new("Magic", scene.frame_start, layer)
    strip.action_slot = slot
    strip.blend_type = "COMBINE"
    animation.action_blend_type = "COMBINE"


ctx = invariants.open_file(PATH30)
legacy_before = keyops.fingerprint(ctx.hero)
legacy_snapshot = invariants.snapshot(ctx)
legacy_magic(ctx)
ok, text = press("kyoushvi.undo_magic")
changes, _owned = invariants.compare(ctx, legacy_snapshot, invariants.snapshot(ctx))
check("E1 an older Magic with nothing made after it: Undo gives back the animation exactly, no copy left",
      ok and keyops.fingerprint(ctx.hero) == legacy_before and not magic_actions() and not changed_domains(changes),
      (text, changed_domains(changes), magic_actions()))

ctx = invariants.open_file(PATH30)
hero = ctx.hero
pre_legacy = prints(hero)
legacy_magic(ctx)
mouth = face_sliders.slider_path(hero, "kyf_A")
mouth_frames = [ctx.scene.frame_start + round(s * ctx.fps) for s in (1.0, 1.2, 1.4)]
keyops.write(hero, "lipsync", mouth, 0, mouth_frames, [0.0, 0.8, 0.1])
user = hand_key(ctx)
edited = prints(hero)
ok, text = press("kyoushvi.undo_magic")
now = prints(hero)
hand_key_curve = (user[0], user[1])
others = [key for key in pre_legacy if key not in ((mouth, 0), hand_key_curve)]
check("E2 an older Magic with a lipsync and a hand key after it: Undo keeps both curves as they are",
      ok and now.get((mouth, 0)) == edited[(mouth, 0)] and now.get(hand_key_curve) == edited[hand_key_curve], text)
check("E2 ... every other curve is exactly as before that Magic",
      all(now.get(key) == pre_legacy[key] for key in others) and set(now) == set(pre_legacy),
      [key for key in others if now.get(key) != pre_legacy[key]][:4])
check("E2 ... the copy from before it stays as a normal action and the Activity line says so",
      "stay as they are" in text and bpy.data.actions.get("Animate Magic backup Hero") is not None
      and bpy.data.actions["Animate Magic backup Hero"].use_fake_user, text)

ctx = invariants.open_file(PATH30)
hero = ctx.hero
pre_legacy = prints(hero)
legacy_magic(ctx)
keyops.write(hero, "lipsync", mouth, 0, mouth_frames, [0.0, 0.8, 0.1])
edited = prints(hero)
ok, text = press("kyoushvi.undo_magic")
now = prints(hero)
check("E4 an older Magic with only a lipsync after it: the lipsync stays, every other curve is back, no copy is left",
      ok and now.get((mouth, 0)) == edited[(mouth, 0)] and set(now) == set(pre_legacy)
      and all(now[key] == pre_legacy[key] for key in pre_legacy if key != (mouth, 0)) and not magic_actions(),
      (text, magic_actions()))

ctx = invariants.open_file(PATH30)
hero = ctx.hero
pre_legacy = prints(hero)
pre_chain = chain_frames(hero, ("forearm_fk.L",))
legacy_magic(ctx)
user = hand_key(ctx)
edited = prints(hero)
ok, text = press("kyoushvi.magic")
moved = shifts_in_seconds(pre_chain, chain_frames(hero, ("forearm_fk.L",)), ctx.scene.frame_start,
                          ctx.scene.frame_end, ctx.fps)
check("E3 Update on an older Magic: it is taken out first, the hand curve edited since keeps its keys",
      ok and "older Magic" in text and prints(hero).get((user[0], user[1])) == edited[(user[0], user[1])], text)
check("E3 ... and the new Magic restores the forearm keys and writes the schema-3 motion layer (Q-04)",
      moved.get("forearm_fk.L") and abs(moved["forearm_fk.L"][0]) < 1e-6
      and motion_layer_peak(hero) > 0.2 and json.loads(hero["ky_magic"]).get("schema") == magic.SCHEMA,
      (moved, round(motion_layer_peak(hero), 3)))

# ================================================================ F: 60 fps
FPS_SAME = 0.02     # the project's norm for "same at 24/30/60" (q_01 FPS_SAME, q_03 A10)

# Own keys at 60 fps: the full Magic button on the seeded file shifts none of them
ctx = invariants.open_file(PATH60)
before60 = chain_frames(ctx.hero, CHAIN_ARM + CHAIN_HEAD)
ok60, text60 = press("kyoushvi.magic")
at60 = shifts_in_seconds(before60, chain_frames(ctx.hero, CHAIN_ARM + CHAIN_HEAD), ctx.scene.frame_start,
                         ctx.scene.frame_end, ctx.fps)


def hand_lag_seconds(fps):
    """Delay in seconds the full Make Magic gives an IK hand move (out 0.5-1.5 s, q_04_magic._key_ik_arm_move):
    where the hand passes half its travel, after Magic minus before (the crossing measure of q_04_magic.measure_ik).
    The seeded file's slow random keys get too little follow-through to time."""
    ctx = invariants.open_file(invariants.base_file(WORK, fps, seeded=False))
    scene, hero = ctx.scene, ctx.hero
    scene.frame_start, scene.frame_end = 1, 1 + int(round(6.0 * fps))
    q_04_magic._key_ik_arm_move(hero, fps, start=1, interp="BEZIER")
    q_04_magic._hide_meshes(scene)
    frames = list(range(scene.frame_start, scene.frame_end + 1))
    reader = metrics.bone_point(hero, "DEF-hand.L", "head")
    before = [Vector(point) for point in metrics.sample(scene, frames, reader)]
    ok_lag, _text = press("kyoushvi.magic")
    after = [Vector(point) for point in metrics.sample(scene, frames, reader)]
    d0, d1 = before[int(round(0.4 * fps))], before[int(round(1.6 * fps))]
    axis = (d1 - d0).normalized()
    lo, hi = int(round(0.4 * fps)), int(round(2.2 * fps))
    half = 0.5 * (d1 - d0).length
    t_before = q_04_magic._crossing_time([(p - d0).dot(axis) for p in before][lo:hi], frames[lo:hi], half)
    t_after = q_04_magic._crossing_time([(p - d0).dot(axis) for p in after][lo:hi], frames[lo:hi], half)
    if not ok_lag or t_before is None or t_after is None:
        return None
    return round((t_after - t_before) / fps, 5)


lag30, lag60 = hand_lag_seconds(30), hand_lag_seconds(60)
# The timing itself, not the peak angle: Magic delays the hand by the same seconds at 30 and 60 fps
check("F1 at 60 fps Magic delays an IK hand by the same seconds as at 30 fps (within 2 %, >= 2 frames) and leaves "
      "own keys unshifted (Q-04, D-6)",
      ok60 and all(at60.get(n) and abs(at60[n][0]) < 1e-6 for n in first)
      and lag30 is not None and lag60 is not None and lag30 >= 2.0 / 30 and lag60 >= 2.0 / 60
      and abs(lag60 - lag30) / lag30 <= FPS_SAME,
      {"lag_seconds": (lag30, lag60), "own keys": text60})

failed = [name for name, passed in RESULTS if not passed]
print("S1-40 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed[:5]))
