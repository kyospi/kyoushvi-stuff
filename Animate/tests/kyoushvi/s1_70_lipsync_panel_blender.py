# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-70 panel wiring (integration of lane L-face): what the Lipsync box in Face & mouth draws.

Two synthetic singers at 30 fps and one synthetic vocal. The Face & mouth section is drawn into a recording
layout and the checks read the lines it shows, then compare them with what the buttons do:
- the line under the Lipsync button names the playhead before any lipsync, the frames it replaces after one, and
  the frames it was made at once the settings changed (Update); those frames come from the vocal's length in
  seconds, and Update really writes there;
- the vocal row shows the picked character's own vocal only;
- a second copy of the vocal over it draws one red line with the copy's name and frames, for its character only.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_70_lipsync_panel_blender.py
"""
import re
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
WORK = Path(tempfile.mkdtemp(prefix="s1_70_panel_"))
FPS = 30


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import animate_sections, character, face_sliders, keyops, lipsync  # noqa: E402
import vowel_synth  # noqa: E402

check("S1-70 panel: the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)

signal = vowel_synth.song("female", seed=3, repeats=1)[0]
VOCAL = WORK / "vocal_panel.wav"
with wave.open(str(VOCAL), "wb") as handle:
    handle.setnchannels(1)
    handle.setsampwidth(2)
    handle.setframerate(vowel_synth.RATE)
    handle.writeframes((np.clip(signal, -1.0, 1.0) * 32767).astype("<i2").tobytes())
SECONDS = len(signal) / float(vowel_synth.RATE)
FRAMES = SECONDS * FPS   # how many frames the vocal lasts, from its length in seconds

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene.render.fps, scene.render.fps_base = FPS, 1.0
scene.frame_start, scene.frame_end = 1, 300
scene.ky_lipsync_jaw = 0.0   # no jaw bone on these singers


def singer(name, x):
    """A head bone and a small mouth mesh with the five vowel keys, its face sliders set up."""
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    head = rig.data.edit_bones.new("head")
    head.head, head.tail = (x, 0.0, 1.40), (x, 0.0, 1.60)
    bpy.ops.object.mode_set(mode="OBJECT")
    verts = [(x + dx, -0.07, z) for z in (1.452, 1.448) for dx in (-0.02, 0.0, 0.02)]
    mesh = bpy.data.meshes.new(name + "Face")
    mesh.from_pydata(verts, [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    face = bpy.data.objects.new(name + "Face", mesh)
    scene.collection.objects.link(face)
    face.parent = rig
    face.modifiers.new("Armature", "ARMATURE").object = rig
    face.vertex_groups.new(name="head").add(list(range(len(verts))), 1.0, "REPLACE")
    face.shape_key_add(name="Basis")
    for index, key in enumerate(("A", "I", "U", "E", "O")):
        block = face.shape_key_add(name=key, from_mix=False)
        block.value = 0.0
        for vertex in (3, 4, 5):
            block.data[vertex].co.z -= 0.001 * (index + 1)
    bpy.context.view_layer.update()
    face_sliders.set_up(scene, rig)
    return rig


SINGER = singer("Singer", 0.0)
PARTNER = singer("Partner", 1.0)


class Layout:
    """Records the labels and buttons a draw function makes, with the red (alert) state of their row."""

    def __init__(self, log=None):
        self.log = log if log is not None else {"labels": [], "operators": []}
        self.alert = False

    def label(self, text="", icon="NONE", **_kwargs):
        self.log["labels"].append((text, icon, self.alert))

    def operator(self, idname, text="", icon="NONE", **_kwargs):
        self.log["operators"].append((idname, text, self.alert))
        return SimpleNamespace()

    def panel(self, *_args, **_kwargs):   # open "More" fold (vocal row lives in Lipsync > More per U-02 B3)
        return Layout(self.log), Layout(self.log)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: Layout(self.log)


def draw():
    layout = Layout()
    animate_sections.draw_lipsync(layout, bpy.context)
    return layout.log


def note(log):
    """The line right under the Lipsync button (frame_note)."""
    lines = [text for text, _icon, _alert in log["labels"]
             if text.startswith(("from frame", "Update: frames"))]
    return lines[-1] if lines else ""


def frames_in(text):
    return [int(n) for n in re.findall(r"\d+", text)]


def vocal_rows(log):
    """The vocal row's file name (the section's own header line has the same sound icon)."""
    return [text for text, icon, _alert in log["labels"] if icon == "FILE_SOUND" and not text.startswith("Lipsync")]


def warnings(log):
    return [(text, alert) for text, icon, alert in log["labels"] if icon == "ERROR" and "vocal" in text]


def pick(rig):
    reason = character.pick(bpy.context, rig)
    if reason:
        raise RuntimeError(reason)


def press(name, *args, **props):
    try:
        return getattr(bpy.ops.kyoushvi, name)(*args, **props)
    except RuntimeError as error:
        return {"ERROR: %s" % error}


def owned_frames(rig):
    spans = [(o.first, o.last) for o in keyops.owned(rig, lipsync.FEATURE) if o.count]
    return (min(a for a, _b in spans), max(b for _a, b in spans)) if spans else None


# ---------------------------------------------------------------- 1. before any lipsync
pick(SINGER)
scene.frame_set(12)
log = draw()
check("S1-70 panel: before any lipsync the line under the button names the playhead",
      note(log) == "from frame 12", note(log))

# ---------------------------------------------------------------- 2. made at frame 1, playhead at 90
scene.frame_set(1)
result = press("lipsync", filepath=str(VOCAL))
scene.frame_set(90)
log = draw()
numbers = frames_in(note(log))
check("S1-70 panel: after Make, the line names the playhead and the frames it would replace",
      result == {"FINISHED"} and "replaces" in note(log) and len(numbers) == 3 and numbers[0] == 90
      and numbers[1] == 1, (result, note(log)))
check("S1-70 panel: the replaced frames are as long as the vocal (seconds, within one frame)",
      len(numbers) == 3 and abs((numbers[2] - numbers[1] + 1) - FRAMES) <= 1.0, (numbers, round(FRAMES, 2)))
END = numbers[2] if len(numbers) == 3 else None
check("S1-70 panel: the vocal row shows the Singer's vocal file", vocal_rows(log) == [VOCAL.name], vocal_rows(log))
check("S1-70 panel: no red line while only one copy of the vocal plays", warnings(log) == [], warnings(log))

# ---------------------------------------------------------------- 3. settings changed: Update
scene.ky_lipsync_strength = 0.6
log = draw()
buttons = [(text, alert) for idname, text, alert in log["operators"] if idname == "kyoushvi.lipsync"]
check("S1-70 panel: changed settings turn the button into Update Lipsync (refresh icon, not red: U-09)",
      buttons == [("Update Lipsync", False)], buttons)  # U-09 / UX-17: Update has the refresh icon, not alert red
check("S1-70 panel: the Update line names the frames it was made at, not the playhead",
      note(log).startswith("Update: frames") and frames_in(note(log)) == [1, END], (note(log), END))
result = press("lipsync", "INVOKE_DEFAULT", again=True)
strips = [s for s in scene.sequence_editor.strips_all if s.type == "SOUND"]
span = owned_frames(SINGER)
check("S1-70 panel: Update writes where the line said (keys inside 1..end, the vocal still at frame 1)",
      result == {"FINISHED"} and span is not None and span[0] >= 1 and END is not None and span[1] <= END
      and [s.frame_start for s in strips] == [1], (result, span, END, [(s.name, s.frame_start) for s in strips]))

# ---------------------------------------------------------------- 4. the other character's panel
pick(PARTNER)
log = draw()
check("S1-70 panel: the Partner's panel shows no vocal row of the Singer's vocal", vocal_rows(log) == [],
      vocal_rows(log))
check("S1-70 panel: the Partner's line names the playhead and replaces nothing", note(log) == "from frame 90",
      note(log))

# ---------------------------------------------------------------- 5. a second copy of the vocal over it
COPY = scene.sequence_editor.strips.new_sound("copy by hand", str(VOCAL), 9, 40).name
pick(SINGER)
log = draw()
shown = warnings(log)
last = frames_in(shown[0][0])[-1] if shown else None
check("S1-70 panel: a copy of the vocal over it draws one red line with the copy's name",
      len(shown) == 1 and shown[0][1] and COPY in shown[0][0], shown)
check("S1-70 panel: the red line gives the copy's frames (from 40, as long as the vocal within one frame)",
      shown and ("frames 40-%d" % last) in shown[0][0] and abs((last - 40 + 1) - FRAMES) <= 1.0,
      (shown, round(FRAMES, 2)))
pick(PARTNER)
check("S1-70 panel: the Partner's panel draws no red line for the Singer's vocal", warnings(draw()) == [])
pick(SINGER)
press("lipsync_clear_audio")
check("S1-70 panel: after Remove Vocal the red line is gone",
      warnings(draw()) == [] and COPY not in [s.name for s in scene.sequence_editor.strips_all])

failed = [name for name, ok in RESULTS if not ok]
print("S1-70 lipsync panel: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
