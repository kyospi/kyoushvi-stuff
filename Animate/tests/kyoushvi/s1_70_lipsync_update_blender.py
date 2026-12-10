# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-70 Lipsync Update and per-character vocal (audit RELIABILITY-03, SECONDARY-V5, UX-V4, RELIABILITY-08,
RELIABILITY-06).

Two synthetic singers (head, hinge jaw, five vowel keys and a Smile key) at 30 fps. Seeded "user" keys on the mouth
sliders, the jaw and other channels; every check compares hashes of the data the lipsync must not touch, frames
measured from the audio's length in seconds, and the strips on the timeline.
- Make at frame 1, playhead to 90, Strength changed, Update: one vocal strip, still at frame 1; every lipsync key
  inside the frames of the audio; the mouth follows the new Strength.
- Make again at frame 90: the old lipsync is gone everywhere, the user's keys it covered are back.
- Clear: 0 lipsync keys; the mouth channels hash exactly as before the first Make.
- Duet: each character's Make, Update, Sound and Remove Vocal leave the other one's keys and vocal alone; a vocal
  both share stays until the last one removes it.
- A lipsync from before S1-70 (plain keys, old record) is updated and cleared like before.
- Two copies of one vocal over each other are reported.
When the harness results exist (E:/Keshii/Dev/test-runs, opened read-only, never saved) Nanally gets the same
Make / Update / Clear round trip (R70_SKIP_HARNESS=1 skips it).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_70_lipsync_update_blender.py
"""
import json
import os
import sys
import tempfile
import wave
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "kyoushvi"))
RESULTS = []
WORK = Path(tempfile.mkdtemp(prefix="s1_70_lipsync_"))
FPS = 30


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import character, face_sliders, keyops, lipsync, mouth_shapes  # noqa: E402
import vowel_synth  # noqa: E402

check("S1-70 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)


# ---------------------------------------------------------------- vocals and singers
def write_wav(path, signal):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(vowel_synth.RATE)
        handle.writeframes((np.clip(signal, -1.0, 1.0) * 32767).astype("<i2").tobytes())
    return path, len(signal) / float(vowel_synth.RATE)


VOCAL_A, SECONDS_A = write_wav(WORK / "vocal_a.wav", vowel_synth.song("female", seed=2, repeats=1)[0])
VOCAL_B, SECONDS_B = write_wav(WORK / "vocal_b.wav", vowel_synth.song("male", seed=5, repeats=1)[0])
VOWEL_KEYS = ("A", "I", "U", "E", "O")

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene.render.fps, scene.render.fps_base = FPS, 1.0
scene.frame_start, scene.frame_end = 1, 300


def singer(name, x):
    """A head with a hinge jaw (it carries the lower lip, chin and teeth) and a mouth with five vowels and Smile.
    The vowel keys move the lips only, so Jaw Follow keys the jaw bone (mouth_follow 'jaw')."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    head = rig.data.edit_bones.new("head")
    head.head, head.tail = (x, 0.0, 1.40), (x, 0.0, 1.60)
    jaw = rig.data.edit_bones.new("jaw")
    jaw.head, jaw.tail, jaw.parent = (x, -0.035, 1.462), (x, -0.072, 1.438), head
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.pose.bones["jaw"].rotation_mode = "XYZ"
    y0, z0 = -0.07, 1.45
    parts, verts = {}, []
    for part, z, y in (("upper", z0 + 0.002, y0), ("lower", z0 - 0.002, y0), ("chin", z0 - 0.012, y0 + 0.002)):
        parts[part] = list(range(len(verts), len(verts) + 5))
        verts += [(x + dx, y, z) for dx in (-0.02, -0.01, 0.0, 0.01, 0.02)]
    parts["teeth"] = list(range(len(verts), len(verts) + 4))
    verts += [(x - 0.01, y0 + 0.005, z0 - 0.001), (x + 0.01, y0 + 0.005, z0 - 0.001),
              (x + 0.01, y0 + 0.005, z0 - 0.005), (x - 0.01, y0 + 0.005, z0 - 0.005)]
    faces = []
    for top, bottom in (("upper", "lower"), ("lower", "chin")):
        a, b = parts[top], parts[bottom]
        faces += [(a[i], a[i + 1], b[i + 1], b[i]) for i in range(4)]
    faces.append(tuple(parts["teeth"]))
    mesh = bpy.data.meshes.new(name + "Face")
    mesh.from_pydata(verts, [], faces)
    face = bpy.data.objects.new(name + "Face", mesh)
    scene.collection.objects.link(face)
    face.parent = rig
    face.modifiers.new("Armature", "ARMATURE").object = rig
    for group, members in (("head", ["upper"]), ("jaw", ["lower", "chin", "teeth"])):
        face.vertex_groups.new(name=group).add([i for part in members for i in parts[part]], 1.0, "REPLACE")
    face.shape_key_add(name="Basis")
    for key, moves in [("A", {"lower": -0.004, "chin": -0.002, "upper": 0.001}), ("I", {"lower": -0.001}),
                       ("U", {"upper": -0.001}), ("E", {"lower": -0.002}), ("O", {"lower": -0.003}),
                       ("Smile", {"upper": 0.0015})]:
        block = face.shape_key_add(name=key, from_mix=False)
        block.value = 0.0
        for part, dz in moves.items():
            for index in parts[part]:
                block.data[index].co.z += dz
    bpy.context.view_layer.update()
    face_sliders.set_up(scene, rig)
    return rig


SINGER = singer("Singer", 0.0)
PARTNER = singer("Partner", 1.0)


def slider(rig, name):
    return face_sliders.slider_path(rig, face_sliders.prop_name(name))


def mouth_paths(rig):
    return {slider(rig, v) for v in VOWEL_KEYS} | {rig.pose.bones["jaw"].path_from_id("rotation_euler")}


def other_paths(rig):
    """Every channel of the rig that is not the lipsync's (the 'foreign data' its buttons must leave alone)."""
    mouth = mouth_paths(rig)
    return lambda path: path not in mouth


def keys_on(rig, name):
    curve = keyops.find_fcurve(rig, slider(rig, name), 0)
    return [(round(p.co.x, 3), round(p.co.y, 4)) for p in curve.keyframe_points] if curve is not None else []


def mouth_keys_total(rig):
    return sum(len(c.keyframe_points) for c in keyops.fcurves(rig) if c.data_path in mouth_paths(rig))


def lipsync_frames(rig):
    """(first, last) of the frames the lipsync owns on the rig, or None."""
    spans = [(o.first, o.last) for o in keyops.owned(rig, lipsync.FEATURE) if o.count]
    return (min(a for a, _b in spans), max(b for _a, b in spans)) if spans else None


def vocal_strips(name=None):
    editor = scene.sequence_editor
    if editor is None:
        return []
    return [s for s in editor.strips_all if s.type == "SOUND" and s.sound is not None
            and (name is None or os.path.basename(bpy.path.abspath(s.sound.filepath)) == name)]


def press(idname, *args, **props):
    """Run an operator as a button does from a script; (result, Activity text of the call)."""
    from setup_wizard.kyoushvi import activity
    before = len(activity.history())
    try:
        result = getattr(bpy.ops.kyoushvi, idname.split(".")[1])(*args, **props)
    except RuntimeError as error:
        return {"ERROR"}, str(error)
    return result, " | ".join(r["text"] for r in activity.history()[before:])


def pick(rig):
    reason = character.pick(bpy.context, rig)
    if reason:
        raise RuntimeError(reason)


# The user's own work on the Singer: mouth keys inside and outside where the lipsync will go, jaw keys, a Smile
# key (not a lipsync channel) and a head key. Each curve has two keys or more: Blender does not compute the handles
# of a curve with one key, so its hash changes when anything recomputes them (keyops issue, not the lipsync's).
seeded = keyops.Writer(SINGER, None)
seeded.keys(slider(SINGER, "A"), 0, [20, 60, 250], [0.777, 0.555, 0.333], group="Face")
seeded.keys(slider(SINGER, "O"), 0, [75, 280], [0.444, 0.2], group="Face")
seeded.keys(slider(SINGER, "Smile"), 0, [40, 200], [0.3, 0.6], group="Face")
seeded.keys(SINGER.pose.bones["jaw"].path_from_id("rotation_euler"), 0, [30, 290], [0.05, 0.02], group="jaw")
seeded.keys(SINGER.pose.bones["head"].path_from_id("location"), 2, [1, 150], [0.0, 0.01], group="head")
seeded.commit()
JAW = SINGER.pose.bones["jaw"].path_from_id("rotation_euler")
USER_MOUTH = keyops.fingerprint(SINGER, paths=mouth_paths(SINGER))
USER_JAW = keyops.fingerprint(SINGER, paths={JAW})
SINGER_OTHER = keyops.fingerprint(SINGER, paths=other_paths(SINGER))

# ---------------------------------------------------------------- 1. Make at frame 1
pick(SINGER)
scene.frame_set(1)
result, text = press("kyoushvi.lipsync", filepath=str(VOCAL_A))
record = lipsync.read_record(SINGER)
check("S1-70 Make at frame 1 finishes and records its frames", result == {"FINISHED"} and record.get("start") == 1,
      (result, text))
span = record["end"] - record["start"] + 1
check("S1-70 the lipsync is as long as the vocal (seconds, within one frame)",
      abs(span / FPS - SECONDS_A) <= 1.0 / FPS + 1e-6, (span, round(SECONDS_A, 3)))
END = record["end"]
check("S1-70 one vocal strip, at frame 1, and it is the Singer's", len(vocal_strips()) == 1
      and vocal_strips()[0].frame_start == 1 and lipsync.vocal_of(SINGER)["strips"] == [vocal_strips()[0].name]
      and Path(lipsync.vocal_of(SINGER)["file"]) == VOCAL_A, [(s.name, s.frame_start) for s in vocal_strips()])
check("S1-70 the user's mouth keys inside the frames are set aside (and said so), the one outside stays",
      (20.0, 0.777) not in keys_on(SINGER, "A") and (250.0, 0.333) in keys_on(SINGER, "A")
      and lipsync.set_aside(SINGER) >= 4 and "set aside" in text, (lipsync.set_aside(SINGER), text))
check("S1-70 Make leaves every other channel exactly as it was (hash)",
      keyops.fingerprint(SINGER, paths=other_paths(SINGER)) == SINGER_OTHER)
peak_first = max(v for _f, v in keys_on(SINGER, "A") if 1 <= _f <= END)

# a mouth button click on top of the lipsync: the user's own key (it must survive Update and come back on Clear)
scene.frame_set(45)
mouth_shapes.apply_shape(bpy.context, SINGER, "MBP", 1.0, True, 0.0)
check("S1-70 a mouth button click is the user's key, not the lipsync's",
      (45.0, 0.0) in keys_on(SINGER, "A") and all(o.first != 45 or o.count != 1
                                                   for o in keyops.owned(SINGER, lipsync.FEATURE)))

# ---------------------------------------------------------------- 2. Update from frame 90
scene.frame_set(90)
scene.ky_lipsync_strength = 0.6
note = lipsync.button_note(scene, SINGER, True)
check("S1-70 the Update button says it writes where it was made", "1" in note and str(END) in note
      and "90" not in note, note)
result, text = press("kyoushvi.lipsync", "INVOKE_DEFAULT", again=True)
record = lipsync.read_record(SINGER)
check("S1-70 Update from frame 90 finishes and keeps start 1", result == {"FINISHED"} and record["start"] == 1
      and record["end"] == END, (result, text, record.get("start")))
check("S1-70 Update leaves exactly one vocal strip, still at frame 1",
      len(vocal_strips()) == 1 and vocal_strips()[0].frame_start == 1,
      [(s.name, s.frame_start, s.channel) for s in vocal_strips()])
check("S1-70 every lipsync key lies inside the frames of the audio",
      lipsync_frames(SINGER) is not None and 1 <= lipsync_frames(SINGER)[0]
      and lipsync_frames(SINGER)[1] <= END, (lipsync_frames(SINGER), END))
peak_update = max(v for _f, v in keys_on(SINGER, "A") if 1 <= _f <= END)
check("S1-70 the mouth follows the new Strength (A peak 0.6x, within 0.1)",
      abs(peak_update / peak_first - 0.6) <= 0.1, (round(peak_first, 3), round(peak_update, 3)))
check("S1-70 Update leaves other channels alone (hash)",
      keyops.fingerprint(SINGER, paths=other_paths(SINGER)) == SINGER_OTHER)

# ---------------------------------------------------------------- 3. Make again at frame 90: replaces
scene.frame_set(90)
result, text = press("kyoushvi.lipsync", filepath=str(VOCAL_A))
record = lipsync.read_record(SINGER)
check("S1-70 Make at frame 90 replaces the lipsync (start 90, one strip moved to 90)",
      result == {"FINISHED"} and record["start"] == 90 and len(vocal_strips()) == 1
      and vocal_strips()[0].frame_start == 90 and "replaces" in text, (text, [s.frame_start for s in vocal_strips()]))
first, last = lipsync_frames(SINGER)
check("S1-70 no lipsync key is left before frame 90", first >= 90 and last <= record["end"], (first, last))
check("S1-70 the user's keys the first lipsync covered before frame 90 are back",
      (20.0, 0.777) in keys_on(SINGER, "A") and (60.0, 0.555) in keys_on(SINGER, "A")
      and (45.0, 0.0) in keys_on(SINGER, "A") and (75.0, 0.444) in keys_on(SINGER, "O")
      and (280.0, 0.2) in keys_on(SINGER, "O"), (keys_on(SINGER, "A")[:6], keys_on(SINGER, "O")[:4]))

# ---------------------------------------------------------------- 4. Clear
result, text = press("kyoushvi.clear_lipsync")
check("S1-70 Clear leaves 0 lipsync keys", result == {"FINISHED"} and not keyops.owned(SINGER, lipsync.FEATURE)
      and "ky_lipsync" not in SINGER, (result, text))
check("S1-70 after Clear the mouth keys are the user's from before Make plus the click on every vowel",
      sorted(keys_on(SINGER, "A")) == [(20.0, 0.777), (45.0, 0.0), (60.0, 0.555), (250.0, 0.333)]
      and keys_on(SINGER, "O") == [(45.0, 0.0), (75.0, 0.444), (280.0, 0.2)]
      and all(keys_on(SINGER, v) == [(45.0, 0.0)] for v in ("I", "U", "E")),
      [(v, keys_on(SINGER, v)) for v in VOWEL_KEYS])
check("S1-70 after Clear the jaw hashes exactly as before the first Make",
      keyops.fingerprint(SINGER, paths={JAW}) == USER_JAW)
check("S1-70 Clear keeps the vocal on the timeline, still the Singer's",
      len(vocal_strips()) == 1 and lipsync.rig_strips(scene, SINGER) == vocal_strips()
      and bpy.ops.kyoushvi.lipsync_clear_audio.poll())
check("S1-70 Clear leaves other channels alone (hash)",
      keyops.fingerprint(SINGER, paths=other_paths(SINGER)) == SINGER_OTHER)
result, text = press("kyoushvi.lipsync_clear_audio")
check("S1-70 Remove Vocal takes the strip and the file away", result == {"FINISHED"} and not vocal_strips()
      and not scene.ky_lipsync_path and not lipsync.vocal_of(SINGER), (text, scene.ky_lipsync_path))
# the user's mouth keys without the click: what the user had before Make
for vowel in VOWEL_KEYS:
    curve = keyops.find_fcurve(SINGER, slider(SINGER, vowel), 0)
    if curve is not None:
        keyops.remove_keys(curve, frames=[45])
        if not len(curve.keyframe_points):
            keyops.remove_fcurves(SINGER, lambda c, p=curve.data_path: c.data_path == p)
check("S1-70 without the click, the mouth hashes exactly as before any lipsync",
      keyops.fingerprint(SINGER, paths=mouth_paths(SINGER)) == USER_MOUTH)

# ---------------------------------------------------------------- 5. a clean character: nothing is left at all
pick(PARTNER)
scene.frame_set(1)
partner_before = keyops.fingerprint(PARTNER)
result, _text = press("kyoushvi.lipsync", filepath=str(VOCAL_B))
scene.frame_set(120)
scene.ky_lipsync_strength = 1.2
result2, _text = press("kyoushvi.lipsync", again=True)
result3, _text = press("kyoushvi.clear_lipsync")
check("S1-70 on a character without keys: Make, Update at 120, Clear leave no mouth key and no empty curve",
      result == result2 == result3 == {"FINISHED"} and mouth_keys_total(PARTNER) == 0
      and not [c for c in keyops.fcurves(PARTNER) if c.data_path in mouth_paths(PARTNER)]
      and keyops.fingerprint(PARTNER) == partner_before, [c.data_path for c in keyops.fcurves(PARTNER)])
check("S1-70 Clear closes the mouth and the jaw (values before Make)",
      all(abs(face_sliders.owner(PARTNER)[face_sliders.prop_name(v)]) < 1e-6 for v in VOWEL_KEYS)
      and abs(PARTNER.pose.bones["jaw"].rotation_euler[0]) < 1e-6)
press("kyoushvi.lipsync_clear_audio")

# ---------------------------------------------------------------- 6. duet: A and B stay independent
scene.ky_lipsync_strength = 1.0
pick(SINGER)
scene.frame_set(1)
press("kyoushvi.lipsync", filepath=str(VOCAL_A))
singer_keys = keyops.fingerprint(SINGER)
pick(PARTNER)
scene.frame_set(31)
result, _text = press("kyoushvi.lipsync", filepath=str(VOCAL_B))
partner_keys = keyops.fingerprint(PARTNER)
strip_a, strip_b = vocal_strips("vocal_a.wav"), vocal_strips("vocal_b.wav")
check("S1-70 duet: both vocals on the timeline, each its character's, at its own start",
      result == {"FINISHED"} and len(strip_a) == len(strip_b) == 1 and strip_a[0].frame_start == 1
      and strip_b[0].frame_start == 31 and lipsync.rig_strips(scene, SINGER) == strip_a
      and lipsync.rig_strips(scene, PARTNER) == strip_b and keyops.fingerprint(SINGER) == singer_keys,
      [(s.name, s.frame_start) for s in vocal_strips()])
pick(SINGER)
check("S1-70 duet: the Singer's panel shows its own vocal", lipsync.vocal_name(scene) == "vocal_a.wav"
      and Path(bpy.path.abspath(scene.ky_lipsync_path)) == VOCAL_A, (lipsync.vocal_name(scene), scene.ky_lipsync_path))
scene.frame_set(200)
scene.ky_lipsync_strength = 0.5
result, _text = press("kyoushvi.lipsync", again=True)
check("S1-70 duet: the Singer's Update keeps the Partner's keys and vocal (hash, strip)",
      result == {"FINISHED"} and keyops.fingerprint(PARTNER) == partner_keys
      and vocal_strips("vocal_b.wav")[0].frame_start == 31 and len(vocal_strips()) == 2
      and lipsync.read_record(SINGER)["start"] == 1)
scene.ky_lipsync_strength = 1.0
pick(PARTNER)
scene.ky_lipsync_sound = False
check("S1-70 duet: Muted on the Partner mutes only the Partner's vocal",
      vocal_strips("vocal_b.wav")[0].mute and not vocal_strips("vocal_a.wav")[0].mute and not scene.ky_lipsync_sound)
pick(SINGER)
check("S1-70 duet: the Singer's toggle still reads Sound", scene.ky_lipsync_sound)
scene.ky_lipsync_sound = True   # for the next vocals
pick(PARTNER)
result, text = press("kyoushvi.lipsync_clear_audio")
check("S1-70 duet: Remove Vocal on the Partner leaves the Singer's vocal",
      result == {"FINISHED"} and len(vocal_strips("vocal_a.wav")) == 1 and not vocal_strips("vocal_b.wav"), text)
singer_keys = keyops.fingerprint(SINGER)
press("kyoushvi.clear_lipsync")
check("S1-70 duet: the Partner's Clear leaves the Singer's keys (hash)", keyops.fingerprint(SINGER) == singer_keys)

# one vocal for both (they sing together): one strip, kept until the last one removes it
scene.frame_set(1)
result, _text = press("kyoushvi.lipsync", filepath=str(VOCAL_A))
check("S1-70 shared vocal: the Partner singing the same file at the same frame shares the strip",
      result == {"FINISHED"} and len(vocal_strips("vocal_a.wav")) == 1
      and lipsync.vocal_of(PARTNER)["strips"] == lipsync.vocal_of(SINGER)["strips"],
      [(s.name, s.frame_start) for s in vocal_strips()])
result, text = press("kyoushvi.lipsync_clear_audio")
check("S1-70 shared vocal: Remove Vocal on one leaves it for the other",
      len(vocal_strips("vocal_a.wav")) == 1 and "another character" in text and not lipsync.vocal_of(PARTNER), text)
pick(SINGER)
press("kyoushvi.lipsync_clear_audio")
check("S1-70 shared vocal: Remove Vocal on the last one takes it off", not vocal_strips())
press("kyoushvi.clear_lipsync")
pick(PARTNER)
press("kyoushvi.clear_lipsync")

# ---------------------------------------------------------------- 7. two copies of one vocal over each other
pick(SINGER)
copy = scene.sequence_editor.strips.new_sound("copy by hand", str(VOCAL_A), 9, 40)
scene.ky_lipsync_path = str(VOCAL_A)
scene.frame_set(1)
result, text = press("kyoushvi.lipsync", filepath=str(VOCAL_A))
check("S1-70 two copies of the vocal playing over each other are reported (frames given)",
      result == {"FINISHED"} and "copy by hand" in text and "out of step" in text, text)
panel = SimpleNamespace(lines=[])
panel.row = lambda: panel
panel.label = lambda text="", icon="NONE": panel.lines.append((text, icon))
shown = lipsync.draw_vocal_warning(panel, bpy.context)
last = copy.frame_final_end - 1
check("S1-70 the panel draws the overlap in red with the copy's frames",
      shown and panel.alert and len(panel.lines) == 1 and "copy by hand" in panel.lines[0][0]
      and ("frames 40-%d" % last) in panel.lines[0][0], panel.lines)
press("kyoushvi.lipsync_clear_audio")
check("S1-70 ... and no warning once the vocal is removed", lipsync.vocal_warning(scene, SINGER) == "")
check("S1-70 ... and Remove Vocal takes both copies off", not vocal_strips(), [s.name for s in vocal_strips()])
press("kyoushvi.clear_lipsync")

# ---------------------------------------------------------------- 8. a lipsync from before S1-70
pick(SINGER)
before_old = keyops.fingerprint(SINGER, paths=mouth_paths(SINGER))
old_values = np.linspace(0.0, 0.9, 50)
for vowel in VOWEL_KEYS:
    lipsync.write_curve(SINGER, slider(SINGER, vowel), 0, old_values, 101, tolerance=None)
SINGER[lipsync._RECORD] = json.dumps({"start": 101, "end": 150, "props": [face_sliders.prop_name(v)
                                                                          for v in VOWEL_KEYS], "curves": []})
scene.frame_set(1)
result, _text = press("kyoushvi.lipsync", again=True, filepath=str(VOCAL_A))
record = lipsync.read_record(SINGER)
check("S1-70 an old lipsync updates at its own start, and its plain keys after the new end are gone",
      result == {"FINISHED"} and record["start"] == 101 and record.get("schema") == 2
      and lipsync_frames(SINGER)[0] >= 101, (record.get("start"), lipsync_frames(SINGER)))
press("kyoushvi.clear_lipsync")
press("kyoushvi.lipsync_clear_audio")
check("S1-70 after Clear only the user's keys from before are left (hash)",
      keyops.fingerprint(SINGER, paths=mouth_paths(SINGER)) == before_old)
lipsync.write_curve(SINGER, slider(SINGER, "A"), 0, old_values, 101, tolerance=None)
SINGER[lipsync._RECORD] = json.dumps({"start": 101, "end": 150, "props": [face_sliders.prop_name("A")],
                                      "curves": []})
result, text = press("kyoushvi.clear_lipsync")
check("S1-70 Clear of an old lipsync removes its 50 plain keys and keeps the user's (hash)",
      result == {"FINISHED"} and "50 lipsync keys removed" in text
      and keyops.fingerprint(SINGER, paths=mouth_paths(SINGER)) == before_old, text)

# ---------------------------------------------------------------- 9. a real character (harness, read-only)
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
NANALLY = HARNESS / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend"
if os.environ.get("R70_SKIP_HARNESS") or not NANALLY.is_file():
    print("SKIP Nanally (R70_SKIP_HARNESS or no %s)" % NANALLY)
else:
    bpy.ops.wm.open_mainfile(filepath=str(NANALLY), load_ui=False)
    scene = bpy.context.scene
    rig = character.all_rigs(scene)[0]
    pick(rig)
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    face_sliders.set_up(scene, rig)
    mouth = lipsync.mouth_keys(rig)
    paths = {face_sliders.slider_path(rig, face_sliders.prop_name(k)) for k in mouth.values() if k}
    hand = keyops.Writer(rig, None)
    hand.keys(next(iter(sorted(paths))), 0, [10, 400], [0.25, 0.75], group="Face")
    hand.commit()
    before = keyops.fingerprint(rig)
    scene.frame_set(1)
    made, text = press("kyoushvi.lipsync", filepath=str(VOCAL_A))
    scene.frame_set(90)
    scene.ky_lipsync_strength = 0.7
    updated, text2 = press("kyoushvi.lipsync", again=True)
    strips = [(s.frame_start, s.name) for s in scene.sequence_editor.strips_all if s.type == "SOUND"]
    end = lipsync.read_record(rig).get("end", 0)
    inside = lipsync_frames(rig)
    cleared, text3 = press("kyoushvi.clear_lipsync")
    check("S1-70 Nanally: Update from frame 90 leaves 1 strip at frame 1, keys inside 1..end, Clear gives back "
          "the rig exactly (hash)", made == updated == cleared == {"FINISHED"} and strips == [(1.0, "vocal_a")]
          and inside is not None and inside[0] >= 1 and inside[1] <= end and keyops.fingerprint(rig) == before,
          (strips, inside, end, text2[:120]))

failed = [name for name, ok in RESULTS if not ok]
print("S1-70 lipsync update: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
