# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R3 lipsync from lyrics, the whole way in Blender: a lyrics text file and a vocal wav give mouth keys whose vowels
follow the words, with the lips closed on m/b/p (synthetic singing and mouth; no game assets).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r3_lyrics_blender.py
"""
import sys
import tempfile
import wave
from pathlib import Path

import addon_utils
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import anim_utils, face_sliders, lipsync, lyrics  # noqa: E402
import vowel_synth  # noqa: E402

FPS = 30
scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = FPS, 1.0
work = Path(tempfile.mkdtemp(prefix="ky_r3_lyrics_"))
TEXT = "sakura no hana ga mau yoru ni\nkimi to aruita michi wo omoidasu\n桜"   # one kanji: not readable
tokens, skipped = lyrics.syllables(TEXT)
signal, truth, closures = vowel_synth.phrase("female", tokens, seed=5, reduce=(0.35, 0.6), bleed=0.25)
song = work / "vocal.wav"
with wave.open(str(song), "wb") as handle:
    handle.setnchannels(1)
    handle.setsampwidth(2)
    handle.setframerate(vowel_synth.RATE)
    handle.writeframes((signal * 32767).astype("<i2").tobytes())
words = work / "lyrics.txt"
words.write_text(TEXT, encoding="utf-8")

# a head with a mouth that has all five vowel keys
rig = bpy.data.objects.new("Singer", bpy.data.armatures.new("Singer"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
head = rig.data.edit_bones.new("head")
head.head, head.tail = (0.0, 0.0, 1.4), (0.0, 0.0, 1.6)
bpy.ops.object.mode_set(mode="OBJECT")
mesh = bpy.data.meshes.new("Face")
mesh.from_pydata([(-0.02, -0.07, 1.45), (0.02, -0.07, 1.45), (0.0, -0.07, 1.44)], [], [(0, 1, 2)])
face = bpy.data.objects.new("Face", mesh)
scene.collection.objects.link(face)
face.parent = rig
face.modifiers.new("Armature", "ARMATURE").object = rig
face.vertex_groups.new(name="head").add([0, 1, 2], 1.0, "REPLACE")
face.shape_key_add(name="Basis")
for name in lipsync.VOWELS:
    block = face.shape_key_add(name=name, from_mix=False)
    block.data[2].co.z -= 0.01

scene.frame_set(1)
facts = lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False, lyrics_path=str(words))
singer = facts["singer"]
check("the lyrics are read: their syllables and closed lips are used, the kanji is reported as not read",
      singer.get("syllables") == sum(1 for t in tokens if t["kind"] == "V") and singer.get("skipped") == 1
      and singer.get("closed") == sum(1 for t in tokens if t["kind"] == "M"), singer)


def slider_curve(vowel):
    prop = face_sliders.prop_name(lipsync.mouth_keys(rig)[vowel])
    return next((c for c in anim_utils.action_fcurves(rig) if c.data_path.endswith('["%s"]' % prop)), None)


curves = {v: slider_curve(v) for v in lipsync.VOWELS}
check("every vowel slider is keyed", all(curves.values()), {v: bool(c) for v, c in curves.items()})


def value(vowel, frame):
    return curves[vowel].evaluate(frame) if curves[vowel] else 0.0


hits = total = 0
for vowel, start, end in truth:
    for frame in range(int(start * FPS) + 3, int(end * FPS) - 1):   # the middle of each sung syllable
        total += 1
        values = {v: value(v, frame + 1) for v in lipsync.VOWELS}   # keys start on frame 1 for audio frame 0
        hits += max(values, key=values.get) == vowel
check("the keyed mouth takes the vowel of the words in at least 90 % of the sung frames (hard singing: vowels "
      "sliding to neutral, music left in the stem)", hits / max(total, 1) >= 0.9, round(hits / max(total, 1), 3))
closed = []
for start, end in closures:
    frames = range(int(start * FPS), int(end * FPS) + 3)
    closed.append(min(sum(value(v, f) for v in lipsync.VOWELS) for f in frames))
check("the mouth closes on every m/b/p of the lyrics", max(closed) < 0.15, [round(c, 3) for c in closed])

face_paths = sorted({c.data_path for c in anim_utils.action_fcurves(rig) if '["kyf_' in c.data_path})
check("the face slider keys are on the head bone, not on the rig object (they showed with every bone)",
      face_paths and all(p.startswith('pose.bones["head"]') for p in face_paths)
      and not any(k.startswith("kyf_") for k in rig.keys()), face_paths[:2])

# face sliders made when they lived on the rig object: Update Face Sliders moves them, values and keys kept
head_bone = face_sliders.holder(rig)
values_before = {k: head_bone[k] for k in head_bone.keys() if k.startswith("kyf_")}
keys_before = sorted([tuple(k.co) for k in c.keyframe_points] for c in anim_utils.action_fcurves(rig)
                     if '["kyf_' in c.data_path)
for prop in list(values_before):
    rig[prop] = head_bone[prop]
    del head_bone[prop]
for curve in anim_utils.action_fcurves(rig):
    if '["kyf_' in curve.data_path:
        curve.data_path = curve.data_path[curve.data_path.index('["kyf_'):]
for curve in face.data.shape_keys.animation_data.drivers:
    for variable in curve.driver.variables:
        path = variable.targets[0].data_path
        if '["kyf_' in path:
            variable.targets[0].data_path = path[path.index('["kyf_'):]
offered = face_sliders.needs_update(rig)
face_sliders.set_up(scene, rig)
keys_after = sorted([tuple(k.co) for k in c.keyframe_points] for c in anim_utils.action_fcurves(rig)
                    if '["kyf_' in c.data_path)
reads = {v.targets[0].data_path for c in face.data.shape_keys.animation_data.drivers for v in c.driver.variables}
check("face sliders still on the rig object offer Update; it moves them to the head with their values, keys and "
      "driver reads", offered and not face_sliders.needs_update(rig)
      and {k: head_bone[k] for k in head_bone.keys() if k.startswith("kyf_")} == values_before
      and keys_after == keys_before and all(r.startswith('pose.bones["head"]') for r in reads if "kyf_" in r),
      (offered, sorted(reads)[:1]))
scene.frame_set(40)
key = face.data.shape_keys.key_blocks["A"]
face.data.shape_keys.update_tag()
bpy.context.view_layer.update()
check("... and the moved keys still move the mouth (driver reads the head bone)",
      abs(face.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.shape_keys.key_blocks["A"].value
          - curves["A"].evaluate(40)) < 1e-3 if curves["A"] else False,
      round(curves["A"].evaluate(40), 3) if curves["A"] else None)

bpy.context.view_layer.objects.active = rig
result = bpy.ops.kyoushvi.select_slider_bone(part="FACE")
check("Select Head (show keys) selects only the head bone, where the face keys are",
      result == {"FINISHED"} and rig.mode == "POSE" and [b.name for b in rig.pose.bones if b.select] == ["head"]
      and rig.data.bones.active.name == "head", [b.name for b in rig.pose.bones if b.select])
bpy.ops.object.mode_set(mode="OBJECT")

# the vocal on the timeline can be muted, to hear the reference video's sound instead (Kyoushvi, 18 Nov 2026)
from setup_wizard.kyoushvi import animate_sections, bounce  # noqa: E402


def drawn_vocal_toggle():
    """(text, icon) of the vocal's Sound toggle in the Face & mouth section, or None."""
    found = []

    class Layout:
        def __getattr__(self, name):
            if name == "prop":
                return lambda _data, prop, text=None, icon="NONE", **_kw: found.append((prop, text, icon))
            if name == "panel":   # open "More" fold (vocal Sound toggle lives in Lipsync > More per U-02 B3)
                return lambda *_a, **_kw: (Layout(), Layout())
            return lambda *_a, **_kw: Layout()

    animate_sections.draw_lipsync(Layout(), bpy.context)
    return next(((text, icon) for prop, text, icon in found if prop == "ky_lipsync_sound"), None)


def mouth_keys():
    return sorted((c.data_path, tuple(round(v, 5) for k in c.keyframe_points for v in k.co))
                  for c in anim_utils.action_fcurves(rig) if '["kyf_' in c.data_path)


scene.ky_lipsync_path = str(song)   # as Make Lipsync... sets it
lipsync.make_lipsync(scene, rig, str(song), 1, lyrics_path=str(words))
strips = lipsync.sound_strips(scene)
check("the vocal goes on the timeline with Sound on, and the section shows the toggle",
      len(strips) == 1 and not strips[0].mute and scene.ky_lipsync_sound
      and drawn_vocal_toggle() == ("Sound", "PLAY_SOUND"), drawn_vocal_toggle())
keys_before = mouth_keys()
scene.ky_lipsync_sound = False
check("Muted: the vocal strip stays on the timeline, muted, and the mouth keys do not change",
      [s.name for s in lipsync.sound_strips(scene)] == [strips[0].name] and strips[0].mute
      and not scene.ky_lipsync_sound and mouth_keys() == keys_before
      and drawn_vocal_toggle() == ("Muted", "MUTE_IPO_ON"), drawn_vocal_toggle())
lipsync.make_lipsync(scene, rig, str(song), 1, lyrics_path=str(words))
check("Lipsync again while Muted: still one vocal strip, still muted",
      len(lipsync.sound_strips(scene)) == 1 and lipsync.sound_strips(scene)[0].mute and not scene.ky_lipsync_sound)
check("Beat Bounce does not listen to a muted vocal", bounce.sound_strip(scene) is None,
      bounce.sound_strip(scene) and bounce.sound_strip(scene).name)
scene.ky_lipsync_sound = True
check("Sound plays the vocal again", not lipsync.sound_strips(scene)[0].mute and scene.ky_lipsync_sound)
older = scene.sequence_editor.strips.new_sound("vocal (an older file)", str(song), 30, 1)
scene[lipsync._STRIPS] = "[]"   # a vocal put there before the strips were tracked: found from the file
scene.ky_lipsync_sound = False
check("a vocal from before the toggle is muted too (found from the vocal file)", older.mute)
for strip in list(scene.sequence_editor.strips_all):
    scene.sequence_editor.strips.remove(strip)
scene.ky_lipsync_sound = True

# the vocal can be taken off the timeline (Kyoushvi, 18 Nov 2026); another sound and the mouth keys stay
lipsync.make_lipsync(scene, rig, str(song), 1, lyrics_path=str(words))
scene.ky_lipsync_path = str(song)
import shutil  # noqa: E402
music = work / "music.wav"   # another sound (a song, the reference's): a different file
shutil.copyfile(song, music)
other = scene.sequence_editor.strips.new_sound("song", str(music), 40, 30)
keys_before = mouth_keys()
sounds_before = len(bpy.data.sounds)
result = bpy.ops.kyoushvi.lipsync_clear_audio()
check("Remove Vocal: the vocal leaves the timeline and the panel; another sound and the mouth keys stay",
      result == {"FINISHED"} and not lipsync.sound_strips(scene) and not scene.ky_lipsync_path
      and [s.name for s in scene.sequence_editor.strips_all] == [other.name] and mouth_keys() == keys_before
      and len(bpy.data.sounds) == sounds_before - 1 and drawn_vocal_toggle() is None,
      ([s.name for s in scene.sequence_editor.strips_all], scene.ky_lipsync_path, drawn_vocal_toggle()))
check("... and with nothing left to remove, the button is off", not bpy.ops.kyoushvi.lipsync_clear_audio.poll())
scene.sequence_editor.strips.remove(other)

# vocals an older lipsync left (made before the strips were tracked, another file than the one chosen last): in
# Kyoushvi's file two stayed after Remove Vocal. Lipsync named them after the file without its extension.
old_vocal = work / "old vocal.wav"
shutil.copyfile(song, old_vocal)
editor = scene.sequence_editor
older = [editor.strips.new_sound("old vocal", str(old_vocal), 2, 1),
         editor.strips.new_sound("old vocal", str(old_vocal), 3, 140)]   # the second becomes "old vocal.001"
by_hand = editor.strips.new_sound("music.wav", str(music), 4, 1)   # Blender names a hand-added sound with ".wav"
check("vocals of an older lipsync are found (named after their file), a sound added by hand is not",
      sorted(s.name for s in lipsync.sound_strips(scene)) == sorted(s.name for s in older)
      and older[1].name == "old vocal.001", [s.name for s in lipsync.sound_strips(scene)])
check("... the section shows them with Sound / Muted and X although no vocal file is chosen",
      not scene.ky_lipsync_path and lipsync.vocal_name(scene) == "old vocal.wav"
      and drawn_vocal_toggle() == ("Sound", "PLAY_SOUND"), (lipsync.vocal_name(scene), drawn_vocal_toggle()))
scene.ky_lipsync_sound = False
check("... Muted mutes them, not the hand-added sound", all(s.mute for s in older) and not by_hand.mute)
result = bpy.ops.kyoushvi.lipsync_clear_audio()
check("... and Remove Vocal takes them off the timeline, the hand-added sound stays",
      result == {"FINISHED"} and [s.name for s in editor.strips_all] == ["music.wav"])
editor.strips.remove(by_hand)
scene.ky_lipsync_sound = True

too_long = work / "too_long.txt"
too_long.write_text("sakura " * 400, encoding="utf-8")
try:
    lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False, lyrics_path=str(too_long))
    message = ""
except ValueError as error:
    message = str(error)
check("lyrics longer than the audio give a clear message", message.startswith("Lyrics:") and "syllables" in message,
      message)
try:
    lipsync.make_lipsync(scene, rig, str(song), 1, add_audio=False, lyrics_path=str(work / "missing.txt"))
    message = ""
except ValueError as error:
    message = str(error)
check("a missing lyrics file gives a clear message", "not found" in message, message)
from setup_wizard.kyoushvi import results  # noqa: E402
scene.ky_lipsync_lyrics = ""
without = results.settings(scene, rig, results.LIPSYNC)
scene.ky_lipsync_lyrics = str(words)
with_lyrics = results.settings(scene, rig, results.LIPSYNC)
check("a lyrics file is part of the lipsync's settings (Update lights up when it changes); without one the "
      "settings stay as before, so older lipsyncs stay made", "lyrics" not in without
      and with_lyrics.get("lyrics", "").endswith("lyrics.txt"), (without, with_lyrics))

failed = [name for name, ok in RESULTS if not ok]
print("R3 lyrics %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
