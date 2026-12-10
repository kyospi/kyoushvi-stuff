# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-06: an Alpha render also writes audio.wav and markers.json next to the PNG frames, for After Effects.

Spec: docs/kyoushvi/specs/E-06.md. Finding: PRODUCT-16. Decision: D-14.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/e_06_ae_bridge_blender.py

Synthetic sounds only: a 20 s "song" (quiet 300 Hz bed plus 1 kHz clicks at known song times), a lipsync vocal stem
(2.5 kHz) and a muted strip (3.5 kHz). A1-A3: a 15 s range that starts at 2 s, at 24/30/60 fps: the WAV length and
where the clicks land are measured in the file. B: markers.json against the timeline markers, a Dance record and a
lipsync record written by hand. C: a real (tiny, Workbench) Alpha render writes both files through the render
handlers; with the option off, a Keep background or a still render, nothing is written. D: render settings and
strip mutes are the same after every run.
"""
import json
import math
import sys
import tempfile
import wave
from pathlib import Path

import addon_utils
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="e_06_ae_"))

from qa import expected_red  # noqa: E402

SCOPE = Path(__file__).name
gate = expected_red.Gate(SCOPE)
RATE_IN = 44100
SONG_SECONDS = 20.0
CLICKS = (5.0, 12.5)                 # song seconds; the song starts at frame 1
RANGE_START_S, RANGE_S = 2.0, 15.0   # ROADMAP E-06: "within ±1 frame over 15 s"
SONG_HZ, BED_HZ, VOCAL_HZ, MUTED_HZ = 1000.0, 300.0, 2500.0, 3500.0
OUT_RATE = 48000                     # brief E-06: 48 kHz 16-bit stereo


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import character, song  # noqa: E402

gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
           setup_wizard.__file__)
try:
    from setup_wizard.kyoushvi import ae_bridge
except ImportError as error:
    gate.check("S0 the After Effects bridge exists (ae_bridge)", False, repr(error))
    gate.finish()


# ---------------------------------------------------------------- sounds
def write_wav(path, signal):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE_IN)
        handle.writeframes((np.clip(signal, -1.0, 1.0) * 32767).astype("<i2").tobytes())
    return str(path)


def tone(freq, seconds, amplitude):
    t = np.arange(int(round(seconds * RATE_IN))) / RATE_IN
    return amplitude * np.sin(2 * math.pi * freq * t)


def song_signal():
    signal = tone(BED_HZ, SONG_SECONDS, 0.05)
    for start in CLICKS:
        first, length = int(round(start * RATE_IN)), int(0.08 * RATE_IN)
        t = np.arange(length) / RATE_IN
        signal[first:first + length] += 0.6 * np.sin(2 * math.pi * SONG_HZ * t) * np.exp(-t * 20)
    return signal


SONG = write_wav(WORK / "song.wav", song_signal())
VOCAL = write_wav(WORK / "vocal.wav", tone(VOCAL_HZ, SONG_SECONDS, 0.15))
MUTED = write_wav(WORK / "muted.wav", tone(MUTED_HZ, SONG_SECONDS, 0.15))


def read_wav(path):
    with wave.open(str(path)) as handle:
        info = (handle.getnchannels(), handle.getsampwidth(), handle.getframerate(), handle.getnframes())
        data = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2").astype(float) / 32768.0
    return info, data.reshape(-1, info[0])


def level(mono, freq, rate):
    """Amplitude of a sine at `freq` in `mono` (single-bin DFT)."""
    t = np.arange(len(mono)) / rate
    return 2.0 * abs(np.dot(mono, np.exp(-2j * math.pi * freq * t))) / max(len(mono), 1)


def onsets(mono, rate, threshold=0.3):
    """Seconds where the signal first goes above `threshold` after at least 1 s below it."""
    loud = np.flatnonzero(np.abs(mono) > threshold)
    found, last = [], -10 * rate
    for index in loud:
        if index - last > rate:
            found.append(index / rate)
        last = index
    return found


# ---------------------------------------------------------------- scene
def settings_snapshot(scene):
    """Every plain render, image and ffmpeg setting, the frame range and each strip's mute."""
    out = {}
    for prefix, data in (("render", scene.render), ("image", scene.render.image_settings),
                         ("ffmpeg", scene.render.ffmpeg)):
        for prop in data.bl_rna.properties:
            if prop.type in {"POINTER", "COLLECTION"} or prop.identifier == "rna_type":
                continue
            value = getattr(data, prop.identifier)
            if hasattr(value, "__len__") and not isinstance(value, str):
                value = tuple(value)
            out[prefix + "." + prop.identifier] = value
    out["range"] = (scene.frame_start, scene.frame_end, scene.frame_current)
    editor = scene.sequence_editor
    out["mutes"] = sorted((item.name, item.mute) for item in editor.strips_all) if editor else []
    return out


def diff(before, after):
    return sorted(key for key in set(before) | set(after) if before.get(key) != after.get(key))


scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = scene.render.resolution_y = 16
scene.render.resolution_percentage = 100
editor = scene.sequence_editor_create()
song.add(scene, SONG)
vocal = editor.strips.new_sound("vocal", VOCAL, 3, 1)
scene["_ky_lipsync_strips"] = json.dumps(["vocal"])   # lipsync's own record of the vocal stems it put down
muted = editor.strips.new_sound("muted", MUTED, 4, 1)
muted.mute = True
gate.check("S1 the synthetic song is the Song slot and the vocal is a lipsync vocal stem",
           song.strip(scene) is not None and vocal in song.vocal_strips(scene))
scene.ky_shot_background = "TRANSPARENT"
gate.check("S1 After Effects Files is on by default", scene.ky_shot_ae_files is True)


# ---------------------------------------------------------------- A: the WAV at 24/30/60 fps over 15 s
for fps in (24, 30, 60):
    scene.render.fps, scene.render.fps_base = fps, 1.0
    for item in (song.strip(scene), vocal, muted):
        item.frame_start = 1                      # the first sample plays on frame 1
    start = 1 + int(round(RANGE_START_S * fps))
    scene.frame_start, scene.frame_end = start, start + int(round(RANGE_S * fps)) - 1
    scene.render.filepath = str(WORK / ("direct_%d" % fps) / "frame_")
    before = settings_snapshot(scene)
    written = ae_bridge.write(scene)
    changed = diff(before, settings_snapshot(scene))
    gate.check("D%d render settings, frame range and strip mutes unchanged" % fps, not changed, changed)
    audio = Path(written.get("audio") or "")
    gate.check("A%d audio.wav written next to the frames" % fps,
               audio.name == "audio.wav" and audio.parent == WORK / ("direct_%d" % fps) and audio.is_file(), written)
    if not audio.is_file():
        continue
    (channels, width, rate, count), data = read_wav(audio)
    gate.check("A%d WAV is 48 kHz 16-bit stereo (brief E-06)" % fps, (channels, width, rate) == (2, 2, OUT_RATE),
               (channels, width, rate))
    frames = scene.frame_end - scene.frame_start + 1
    error_frames = abs(count / rate - frames / fps) * fps
    gate.check("A%d WAV length = rendered range within 1 frame (ROADMAP E-06)" % fps, error_frames <= 1.0,
               "%d samples = %.4f s for %d frames (%.4f s): %.3f frames off" % (
                   count, count / rate, frames, frames / fps, error_frames))
    mono = data.mean(axis=1)
    found = onsets(mono, rate)
    expected = [(1 + c * fps - scene.frame_start) / fps for c in CLICKS]
    offs = [abs(f - e) * fps for f, e in zip(found, expected)]
    gate.check("A%d clicks land within ±1 frame of their frame (ROADMAP E-06)" % fps,
               len(found) == len(expected) and max(offs) <= 1.0,
               "found %s s, expected %s s, off %s frames" % (
                   [round(f, 4) for f in found], expected, [round(o, 3) for o in offs]))
    quiet = mono[: int(0.9 * rate)]               # before the first click: the bed only
    bed, vox, mute = level(quiet, BED_HZ, rate), level(quiet, VOCAL_HZ, rate), level(quiet, MUTED_HZ, rate)
    gate.check("A%d the song bed is there, the vocal stem is not doubled, the muted strip stays silent (S1-80)" % fps,
               bed > 0.03 and vox < 0.01 and mute < 0.01, "bed %.4f vocal %.4f muted %.4f" % (bed, vox, mute))
    gate.check("A%d the vocal plays again in the timeline afterwards" % fps, not vocal.mute and muted.mute)

# A4: without a song, the WAV is what the timeline plays (the vocal stem)
song_strip = song.strip(scene)
song_strip.mute = True
scene.render.filepath = str(WORK / "no_song" / "frame_")
written = ae_bridge.write(scene)
if written.get("audio"):
    (_c, _w, rate, _n), data = read_wav(written["audio"])
    vox = level(data.mean(axis=1)[:rate], VOCAL_HZ, rate)
    gate.check("A4 without a song the vocal stem is in the WAV", vox > 0.1, "vocal %.4f" % vox)
else:
    gate.check("A4 without a song the vocal stem is in the WAV", False, written)
song_strip.mute = False


# ---------------------------------------------------------------- F: Blender's mixdown says FINISHED but writes nothing
# Goo Engine 5.2.1 (unofficial port, build 0051aee0) does this. The bridge must then mix the strips itself (aud).
def measure(path, fps):
    """(clicks off in frames or None, bed, vocal, muted, frames off) of the WAV at `path` for the current range."""
    (_c, _w, rate, count), data = read_wav(path)
    mono = data.mean(axis=1)
    found = onsets(mono, rate)
    expected = [(1 + c * fps - scene.frame_start) / fps for c in CLICKS]
    offs = ([abs(f - e) * fps for f, e in zip(found, expected)] if len(found) == len(expected) else None)
    quiet = mono[: int(0.9 * rate)]
    frames = scene.frame_end - scene.frame_start + 1
    return (offs, level(quiet, BED_HZ, rate), level(quiet, VOCAL_HZ, rate), level(quiet, MUTED_HZ, rate),
            abs(count / rate - frames / fps) * fps, (_c, _w, rate))


real_mixdown = ae_bridge._blender_mixdown
fps = 30
scene.render.fps, scene.render.fps_base = fps, 1.0
start = 1 + int(round(RANGE_START_S * fps))
scene.frame_start, scene.frame_end = start, start + int(round(RANGE_S * fps)) - 1
scene.render.filepath = str(WORK / "real_30" / "frame_")
written = ae_bridge.write(scene)
real_wav = written.get("audio")
gate.check("F0 audio.wav is written by Blender's mixdown or, when that brings no file, by the fallback",
           bool(real_wav) and written.get("audio_route") in ("blender", "aud"), written)
# Blender 5.2 mixes synchronously ("blender"). The Goo 5.2.1 port writes the first mixdown of a script run late and
# later ones not at all while Python runs ("aud"): only a synchronous mixdown is a reference for the fallback.
reference = measure(real_wav, fps) if real_wav and written.get("audio_route") == "blender" else None
real_wait = ae_bridge.LATE_WAIT


def late_mixdown(scene, path):
    """A mixdown that returns FINISHED and writes its file 0.8 s later, from another thread (the Goo 5.2.1 port)."""
    import shutil
    import threading
    threading.Timer(0.8, shutil.copyfile, (real_wav, path)).start()
    return {"FINISHED"}


if real_wav:
    ae_bridge._blender_mixdown = late_mixdown
    try:
        scene.render.filepath = str(WORK / "late_30" / "frame_")
        late = ae_bridge.write(scene)
    finally:
        ae_bridge._blender_mixdown = real_mixdown
    gate.check("F4 a mixdown file that arrives late is waited for and used (no fallback)",
               late.get("audio_route") == "blender" and late.get("audio")
               and measure(late["audio"], fps)[1] == measure(real_wav, fps)[1], late)
ae_bridge._blender_mixdown = lambda scene, path: {"FINISHED"}       # claims success, never writes a file
ae_bridge.LATE_WAIT = 0.5
try:
    scene.render.filepath = str(WORK / "fallback_30" / "frame_")
    before = settings_snapshot(scene)
    written = ae_bridge.write(scene)
    gate.check("F0 render settings, frame range and strip mutes unchanged", not diff(before, settings_snapshot(scene)),
               diff(before, settings_snapshot(scene)))
    audio = Path(written.get("audio") or "")
    gate.check("F1 the mixdown wrote nothing: audio.wav is still written, by the fallback mix",
               audio.is_file() and written.get("audio_route") == "aud", written)
    if audio.is_file():
        offs, bed, vox, mute, frames_off, spec = measure(audio, fps)
        gate.check("F1 fallback WAV is 48 kHz 16-bit stereo, range length within 1 frame",
                   spec == (2, 2, OUT_RATE) and frames_off <= 1.0, (spec, frames_off))
        gate.check("F1 fallback clicks land within ±1 frame", offs is not None and max(offs) <= 1.0, offs)
        gate.check("F1 fallback: song bed there, vocal stem not doubled, muted strip silent",
                   bed > 0.03 and vox < 0.01 and mute < 0.01, "bed %.4f vocal %.4f muted %.4f" % (bed, vox, mute))
        if reference is not None:
            gate.check("F1 fallback bed level matches Blender's own mixdown within 10%",
                       abs(bed - reference[1]) <= 0.1 * reference[1], "fallback %.4f, mixdown %.4f" % (
                           bed, reference[1]))
        gate.check("F1 the vocal plays again in the timeline afterwards", not vocal.mute and muted.mute)
        # F2: the strip's volume is used
        song_strip.volume = 0.5
        scene.render.filepath = str(WORK / "fallback_half" / "frame_")
        half = ae_bridge.write(scene)
        song_strip.volume = 1.0
        if half.get("audio"):
            half_bed = measure(half["audio"], fps)[1]
            gate.check("F2 fallback uses the strip volume (0.5 halves the bed)", 0.4 <= half_bed / bed <= 0.6,
                       "%.4f / %.4f" % (half_bed, bed))
        else:
            gate.check("F2 fallback uses the strip volume (0.5 halves the bed)", False, half)
        # F3: a left-trimmed song keeps its clicks on their frames and is silent before its left handle
        song_strip.frame_offset_start = 3 * fps                 # song now starts at song second 3 = frame 1 + 3 fps
        scene.render.filepath = str(WORK / "fallback_trim" / "frame_")
        trimmed = ae_bridge.write(scene)
        song_strip.frame_offset_start = 0
        if trimmed.get("audio"):
            offs, bed_before, *_rest = measure(trimmed["audio"], fps)   # first 0.9 s = song seconds 2.0-2.9: trimmed
            gate.check("F3 trimmed song: clicks on their frames, silence before the left handle",
                       offs is not None and max(offs) <= 1.0 and bed_before < 0.005, (offs, bed_before))
        else:
            gate.check("F3 trimmed song: clicks on their frames, silence before the left handle", False, trimmed)
finally:
    ae_bridge._blender_mixdown = real_mixdown
    ae_bridge.LATE_WAIT = real_wait


# ---------------------------------------------------------------- B: markers.json
scene.render.fps = 30
scene.frame_start, scene.frame_end = 61, 510
for name, frame in (("intro", 61), ("drop", 151), ("hook", 307), ("before", 10), ("after", 900)):
    scene.timeline_markers.new(name, frame=frame)
rig = bpy.data.objects.new("Dancer", bpy.data.armatures.new("Dancer"))
scene.collection.objects.link(rig)
rig[character.GAME_KEY] = "WUWA"
rig["ky_bounce"] = json.dumps({"start": 1, "end": 400, "bpm": 120.0, "beat": 3.0})   # a beat every 15 frames
rig["ky_lipsync"] = json.dumps({"schema": 2, "start": 70, "end": 300})
scene.render.filepath = str(WORK / "markers" / "frame_")
written = ae_bridge.write(scene)
path = Path(written.get("markers") or "")
data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
gate.check("B1 markers.json written next to the frames", path.name == "markers.json"
           and path.parent == WORK / "markers", written)
gate.check("B2 fps, frame_start, frame_end", (data.get("fps"), data.get("frame_start"), data.get("frame_end"))
           == (30.0, 61, 510), {k: data.get(k) for k in ("fps", "frame_start", "frame_end")})
timeline = sorted((m.frame, m.name) for m in scene.timeline_markers)
listed = sorted((m.get("frame"), m.get("name")) for m in data.get("markers", []))
gate.check("B3 marker frames and names = the timeline markers exactly", listed == timeline, (listed, timeline))
bad = [m for m in data.get("markers", []) if m.get("seconds") != (m["frame"] - 61) / 30.0
       or m.get("offset") != m["frame"] - 61 or m.get("inside") != (61 <= m["frame"] <= 510)]
gate.check("B4 seconds = (frame - frame_start) / fps, offset and inside right", not bad and listed, bad)
beats = data.get("beats") or [{}]
expected_beats = [3.0 + 15.0 * k for k in range(0, 40) if 61 <= 3.0 + 15.0 * k <= 400]
gate.check("B5 Dance beats: every beat inside Dance and the render, seconds from frame_start",
           len(data.get("beats", [])) == 1 and beats[0].get("frames") == expected_beats
           and beats[0].get("seconds") == [(f - 61) / 30.0 for f in expected_beats]
           and beats[0].get("bpm") == 120.0, (beats[0].get("frames", [])[:3], expected_beats[:3]))
lip = data.get("lipsync") or [{}]
gate.check("B6 lipsync start and end per character", len(data.get("lipsync", [])) == 1
           and (lip[0].get("frame"), lip[0].get("end_frame"), lip[0].get("seconds")) == (70, 300, 9 / 30.0), lip)
gate.check("B7 song position and the image pattern", (data.get("song") or {}).get("frame") == 1
           and data.get("images") == "frame_####.png" and data.get("audio") == "audio.wav",
           (data.get("song"), data.get("images"), data.get("audio")))


# ---------------------------------------------------------------- C: through a real render
def render_into(folder, *, animation=True):
    scene.render.filepath = str(WORK / folder / "frame_")
    before = settings_snapshot(scene)
    bpy.ops.render.render(animation=animation, write_still=not animation)
    names = sorted(p.name for p in (WORK / folder).glob("*")) if (WORK / folder).is_dir() else []
    return names, diff(before, settings_snapshot(scene))


scene.frame_start, scene.frame_end = 31, 33
scene.ky_shot_background = "TRANSPARENT"
scene.ky_shot_ae_files = True
files, changed = render_into("render_on")
gate.check("C1 an Alpha render writes audio.wav and markers.json beside the PNG frames",
           "audio.wav" in files and "markers.json" in files and sum(f.endswith(".png") for f in files) == 3, files)
gate.check("D4 render settings unchanged after the Alpha render", not changed, changed)
scene.ky_shot_ae_files = False
files, changed = render_into("render_off")
gate.check("C2 option off: nothing but the PNG frames", files and all(f.endswith(".png") for f in files), files)
scene.ky_shot_ae_files = True
scene.ky_shot_background = "KEEP"
files, _changed = render_into("render_keep")
gate.check("C3 Keep background (MP4 path): no After Effects files", not any(
    f in ("audio.wav", "markers.json") for f in files), files)
scene.ky_shot_background = "TRANSPARENT"
files, _changed = render_into("render_still", animation=False)
gate.check("C4 a still render (F12) writes no After Effects files", not any(
    f in ("audio.wav", "markers.json") for f in files), files)
# a render stopped with Esc: frames were written, then render_cancel and (Blender still sends it) render_complete
scene.render.filepath = str(WORK / "render_cancel" / "frame_")
(WORK / "render_cancel").mkdir()
for frame in range(scene.frame_start, scene.frame_end + 1):
    (WORK / "render_cancel" / ("frame_%04d.png" % frame)).write_bytes(b"")
for handler_list in ("render_write", "render_cancel", "render_complete"):
    for function in list(getattr(bpy.app.handlers, handler_list)):
        if function.__module__.endswith("ae_bridge"):
            function(scene)
files = sorted(p.name for p in (WORK / "render_cancel").glob("*"))
gate.check("C5 a cancelled render writes no After Effects files", not any(
    f in ("audio.wav", "markers.json") for f in files), files)


# ---------------------------------------------------------------- E: the panel
class _Layout:
    def __init__(self):
        self.props = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: self

    def prop(self, data, name, **kwargs):
        self.props.append(name)
        return self


layout = _Layout()
ae_bridge.draw(layout, bpy.context)
gate.check("E1 the Alpha area offers After Effects Files", "ky_shot_ae_files" in layout.props, layout.props)
gate.check("E2 its label", bpy.types.Scene.bl_rna.properties["ky_shot_ae_files"].name == "After Effects Files")

gate.finish()
