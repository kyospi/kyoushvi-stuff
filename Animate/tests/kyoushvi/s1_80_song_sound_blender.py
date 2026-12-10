# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-80: the MP4 has sound, and the Song slot sets the length, the beat and what the video plays.

Spec: docs/kyoushvi/specs/S1-80.md. Findings: SETUP-04, PRODUCT-01, PRODUCT-04.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_80_song_sound_blender.py

Synthetic sounds (no game assets): a "song" (a quiet 300 Hz bed plus 1 kHz clicks at 0.5, 1.0 and 1.5 s, 2.01 s
long), a "vocal stem" (2.5 kHz) tracked by lipsync, and the reference video's sound (3.5 kHz). The MP4s are rendered
(Workbench, small size) and then measured as files: the MP4 boxes say which codecs, sample rate and channels the
tracks have, the H.264 SPS says the picture is 4:2:0 8-bit, the sound is decoded (aud) and the clicks are found in
it to measure the alignment, and the vocal and reference tones are measured to prove they were muted.
"""
import json
import math
import re
import struct
import sys
import tempfile
from pathlib import Path

import addon_utils
import aud
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="s1_80_song_"))

from qa import expected_red, invariants  # noqa: E402

SCOPE = Path(__file__).name
FPS = 30
SONG_SECONDS = 2.01      # not a whole number of frames: the scene must round to the song, not cut it
CLICKS = (0.5, 1.0, 1.5)
SONG_HZ, BED_HZ, VOCAL_HZ, REFERENCE_HZ = 1000.0, 300.0, 2500.0, 3500.0
RATE = 44100             # the WAVs; the MP4 must come out at 48 kHz
gate = expected_red.Gate(SCOPE)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import bounce, reference, shot_extras, song  # noqa: E402

gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
           setup_wizard.__file__)


# ---------------------------------------------------------------- sounds
def write_wav(path, signal):
    import wave
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes((np.clip(signal, -1.0, 1.0) * 32767).astype("<i2").tobytes())
    return path


def tone(freq, seconds, amplitude):
    t = np.arange(int(round(seconds * RATE))) / RATE
    return amplitude * np.sin(2 * math.pi * freq * t)


def song_signal():
    signal = tone(BED_HZ, SONG_SECONDS, 0.15)
    for start in CLICKS:
        first, length = int(start * RATE), int(0.08 * RATE)
        t = np.arange(length) / RATE
        signal[first:first + length] += 0.6 * np.sin(2 * math.pi * SONG_HZ * t) * np.exp(-t * 20)
    return signal


SONG = write_wav(WORK / "my song.wav", song_signal())
VOCAL = write_wav(WORK / "vocal.wav", tone(VOCAL_HZ, 2.0, 0.4))
REFERENCE = write_wav(WORK / "reference.wav", tone(REFERENCE_HZ, 2.0, 0.4))
NOT_SOUND = WORK / "notes.wav"
NOT_SOUND.write_text("this is not a sound", encoding="utf-8")


# ---------------------------------------------------------------- reading the MP4
def boxes(data, start=0, end=None, out=None):
    """[(type, start, size, header)] of the MP4 box tree (containers opened)."""
    end = len(data) if end is None else end
    out = [] if out is None else out
    i = start
    while i + 8 <= end:
        size, kind = struct.unpack(">I4s", data[i:i + 8])
        header = 8
        if size == 1:
            size, header = struct.unpack(">Q", data[i + 8:i + 16])[0], 16
        elif size == 0:
            size = end - i
        if size < header:
            break
        kind = kind.decode("latin-1")
        out.append((kind, i, size, header))
        if kind in ("moov", "trak", "mdia", "minf", "stbl", "edts", "dinf"):
            boxes(data, i + header, i + size, out)
        i += size
    return out


def _descriptor(data, i):
    """(tag, payload start, payload size) of an MPEG-4 descriptor."""
    tag, size, i = data[i], 0, i + 1
    for _ in range(4):
        byte = data[i]
        i += 1
        size = (size << 7) | (byte & 0x7F)
        if not byte & 0x80:
            break
    return tag, i, size


def _bits(payload):
    """Exp-Golomb reader over an RBSP (emulation prevention bytes removed)."""
    clean = re.sub(b"\x00\x00\x03", b"\x00\x00", bytes(payload))
    bits = "".join("{:08b}".format(byte) for byte in clean)
    position = [0]

    def ue():
        zeros = 0
        while bits[position[0]] == "0":
            zeros += 1
            position[0] += 1
        value = int(bits[position[0]:position[0] + zeros + 1], 2) - 1
        position[0] += zeros + 1
        return value
    return ue


def probe_mp4(path):
    """What the file says about itself: codecs, sample rate, channels, AAC bitrate, H.264 chroma and bit depth."""
    data = Path(path).read_bytes()
    found = {"handlers": [], "entries": []}
    tree = boxes(data)
    for kind, start, size, header in tree:
        if kind == "hdlr":
            found["handlers"].append(data[start + header + 8:start + header + 12].decode("latin-1"))
        elif kind == "mdhd":
            version = data[start + header]
            timescale = struct.unpack(">I", data[start + header + (20 if version else 12):][:4])[0]
            found.setdefault("timescales", []).append(timescale)
        elif kind == "stsd":
            entry = start + header + 8
            entry_type = data[entry + 4:entry + 8].decode("latin-1")
            found["entries"].append(entry_type)
            if entry_type == "mp4a":
                body = entry + 8
                found["channels"] = struct.unpack(">H", data[body + 16:body + 18])[0]
                found["samplerate"] = struct.unpack(">I", data[body + 24:body + 28])[0] >> 16
                esds = data.find(b"esds", body)
                i = esds + 8                     # after type and version/flags
                tag, i, _size = _descriptor(data, i)
                if tag == 0x03:
                    flags = data[i + 2]
                    i += 3 + (2 if flags & 0x80 else 0) + (1 + data[i + 3] if flags & 0x40 else 0) + (
                        2 if flags & 0x20 else 0)
                    tag, i, _size = _descriptor(data, i)
                if tag == 0x04:
                    found["object_type"] = data[i]
                    found["avg_bitrate"] = struct.unpack(">I", data[i + 9:i + 13])[0]
            elif entry_type == "avc1":
                avcc = data.find(b"avcC", entry)
                config = avcc + 4
                sps_length = struct.unpack(">H", data[config + 6:config + 8])[0]
                sps = data[config + 8:config + 8 + sps_length]
                profile = sps[1]
                ue = _bits(sps[4:])
                ue()                              # seq_parameter_set_id
                chroma, depth = 1, 0
                if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135):
                    chroma = ue()
                    depth = ue()
                found.update(profile=profile, chroma_format=chroma, bit_depth=8 + depth)
    match = re.search(rb"crf=([0-9.]+)", data)
    found["crf"] = float(match.group(1)) if match else None
    return found


def decode(path):
    """(samples x channels float array, sample rate, channels) of the MP4's sound track."""
    sound = aud.Sound(str(path))
    rate, channels = sound.specs
    return sound.data(), int(rate), int(channels)


def amplitude(mono, rate, freq):
    t = np.arange(len(mono)) / rate
    return 2.0 * abs(np.dot(mono, np.exp(-2j * math.pi * freq * t))) / max(len(mono), 1)


def onsets(mono, rate, freq, window=0.004, quiet=0.2):
    """Times where the tone at `freq` starts (rises through half of its loudest level). A click decays slowly, so its
    level wavers around the threshold on the way down: a rise within `quiet` seconds of the last start is the same
    click."""
    size = int(window * rate)
    t = np.arange(size) / rate
    probe = np.exp(-2j * math.pi * freq * t)
    level = np.array([abs(np.dot(mono[i:i + size], probe)) for i in range(0, len(mono) - size, size // 4)])
    threshold = level.max() / 2.0
    starts = []
    for index in range(1, len(level)):
        when = index * (size // 4) / rate
        if level[index] >= threshold > level[index - 1] and (not starts or when - starts[-1] > quiet):
            starts.append(when)
    return starts


def movie(path):
    clip = bpy.data.movieclips.load(str(path))
    frames, fps = clip.frame_duration, float(clip.fps)
    bpy.data.movieclips.remove(clip)
    return frames, fps


# ---------------------------------------------------------------- the scene
def build_scene():
    scene = bpy.context.scene
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    mesh = bpy.data.meshes.new("Hero")
    corners = [(x, y, z) for x in (0.2, 0.8) for y in (-0.15, 0.15) for z in (0.0, 1.6)]
    mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4),
                                   (1, 3, 7, 5)])
    body = bpy.data.objects.new("Hero", mesh)
    scene.collection.objects.link(body)
    body.modifiers.new("Armature", "ARMATURE").object = rig
    scene.ky_shot_fps = str(FPS)
    scene.frame_start, scene.frame_end = 1, 24
    bpy.context.view_layer.update()
    return scene


def put_vocal_and_reference(scene):
    """The vocal stem as lipsync leaves it (tracked by name) and the reference video's sound, lowest channels."""
    editor = scene.sequence_editor_create()
    vocal = editor.strips.new_sound("vocal", str(VOCAL), 1, scene.frame_start)
    scene["_ky_lipsync_strips"] = json.dumps([vocal.name])
    ref = editor.strips.new_sound(reference.SOUND_STRIP, str(REFERENCE), 2, scene.frame_start)
    return vocal, ref


def render_movie(scene, name, frames=None):
    render = scene.render
    render.engine = "BLENDER_WORKBENCH"
    render.resolution_percentage = 10
    render.filepath = str(WORK / (name + "_"))
    if frames is not None:
        scene.frame_end = scene.frame_start + frames - 1
    seen = []

    def during(*_args):
        seen.append({item.name: item.mute for item in scene.sequence_editor.strips_all})
    bpy.app.handlers.render_pre.append(during)
    try:
        bpy.ops.render.render(animation=True)
    finally:
        bpy.app.handlers.render_pre.remove(during)
    return Path(bpy.path.abspath(render.frame_path(frame=scene.frame_start))), seen


scene = build_scene()
vocal, ref = put_vocal_and_reference(scene)
frame = 1.0 / FPS

# ---- 1. Add Song
gate.check("S1 a file that is not a sound is refused", bpy.ops.kyoushvi.add_song(filepath=str(NOT_SOUND))
           == {"CANCELLED"} and song.strip(scene) is None and (scene.frame_start, scene.frame_end) == (1, 24))
gate.check("S1 Add Song runs", bpy.ops.kyoushvi.add_song(filepath=str(SONG)) == {"FINISHED"})
item = song.strip(scene)
gate.check("S1 the song is on the timeline from the first frame", item is not None and item.frame_start == 1,
           item and item.frame_start)
others = [s for s in scene.sequence_editor.strips if s != item]
gate.check("S1 the song sits on a channel of its own", item is not None and not any(
    s.channel == item.channel and s.left_handle < item.right_handle and s.right_handle > item.left_handle
    for s in others), item and item.channel)
length = (scene.frame_end - scene.frame_start + 1) / FPS
gate.check("S1 the scene is as long as the song (within 1 frame)", abs(length - SONG_SECONDS) <= frame,
           "scene %.3f s, song %.3f s" % (length, SONG_SECONDS))
gate.check("S1 the scene's last frame is the song strip's last frame (nothing of the strip is cut)",
           item is not None and scene.frame_end == int(item.right_handle) - 1,
           item and "scene ends %d, strip ends %d" % (scene.frame_end, int(item.right_handle) - 1))
gate.check("S1 a missing file is refused and the song stays",
           bpy.ops.kyoushvi.add_song(filepath=str(WORK / "missing.mp3")) == {"CANCELLED"} and song.strip(scene) == item)
gate.check("S1 adding the same song again replaces it (one song strip, no orphan sound)",
           bpy.ops.kyoushvi.add_song(filepath=str(SONG)) == {"FINISHED"} and len(song.songs(scene)) == 1
           and sum(1 for sound in bpy.data.sounds if Path(bpy.path.abspath(sound.filepath)).name == SONG.name) == 1)
item = song.strip(scene)

# ---- 2. the song is seconds: a new frame rate keeps the scene as long as the song
scene.ky_shot_fps = "60"
length = (scene.frame_end - scene.frame_start + 1) / 60.0
gate.check("S2 at 60 fps the scene is still as long as the song (within 1 frame)",
           abs(length - SONG_SECONDS) <= 1.0 / 60 and scene.frame_end > 100, "frames 1-%d" % scene.frame_end)
scene.frame_end = 40
scene.ky_shot_fps = str(FPS)
gate.check("S2 a range the user set is left alone when the frame rate changes", scene.frame_end == 40, scene.frame_end)
gate.check("S2 Fit to Song makes the scene as long as the song again", bpy.ops.kyoushvi.fit_song() == {"FINISHED"}
           and abs((scene.frame_end - scene.frame_start + 1) / FPS - SONG_SECONDS) <= frame, scene.frame_end)

# ---- 3. the beat: Dance would follow which file? (Q-02: the Song slot wins while it plays; muted, Dance falls
# back to the vocal stem on the lower channel and the panel says so)
item.mute = True
source, warning = song.beat_source(scene)
item.mute = False
gate.check("S3 the panel warns when Dance would follow the vocal stem instead of the song",
           source == vocal and "vocal" in warning, warning)
gate.check("S3 no warning while the Song slot plays", song.beat_source(scene) == (item, ""), song.beat_source(scene))
gate.check("S3 Dance takes its beat from the Song slot even with a vocal stem on a lower channel",
           bounce.sound_strip(scene) == item, bounce.sound_strip(scene) and bounce.sound_strip(scene).name)

# ---- 4. Shot Ready and the render
gate.check("S4 Make Shot Ready runs", bpy.ops.kyoushvi.make_shot_ready() == {"FINISHED"})
kind, text = song.render_sound(scene)
gate.check("S4 the Render tab says the song is heard and the vocal and reference are muted",
           kind == song.SONG and SONG.name in text and "muted" in text, text)
before = {s.name: s.mute for s in scene.sequence_editor.strips_all}
path, seen = render_movie(scene, "with_song")
gate.check("S4 the short renders to an MP4", path.is_file() and path.suffix == ".mp4", path.name)
gate.check("S4 while rendering the vocal stem and the reference sound are muted and the song plays",
           bool(seen) and all(f[vocal.name] and f[ref.name] and not f[item.name] for f in seen), seen[:1])
after = {s.name: s.mute for s in scene.sequence_editor.strips_all}
gate.check("S4 after the render every strip plays or is muted as before", after == before, (before, after))
gate.check("S4 nothing is left marked as muted for a render", song.MUTED_KEY not in scene)

facts = probe_mp4(path)
print("INFO probe %s" % {k: v for k, v in facts.items()}, flush=True)
gate.check("S5 the MP4 has a picture track and a sound track", sorted(facts["handlers"]) == ["soun", "vide"],
           facts["handlers"])
gate.check("S5 the picture is H.264, 4:2:0, 8-bit (yuv420p)", "avc1" in facts["entries"]
           and facts.get("chroma_format") == 1 and facts.get("bit_depth") == 8,
           (facts.get("profile"), facts.get("chroma_format"), facts.get("bit_depth")))
gate.check("S5 the sound is AAC (MPEG-4 audio)", "mp4a" in facts["entries"] and facts.get("object_type") == 0x40,
           facts.get("object_type"))
gate.check("S5 the sound is 48 kHz stereo", facts.get("samplerate") == 48000 and facts.get("channels") == 2,
           (facts.get("samplerate"), facts.get("channels")))
bitrate = facts.get("avg_bitrate") or 0
gate.check("S5 the AAC bitrate is about 192 kbps (150-230)", 150000 <= bitrate <= 230000, bitrate)
if facts.get("crf") is not None:
    gate.check("S5 the picture is encoded at x264 crf 20 or better (Blender's default Medium is 23)",
               facts["crf"] <= 20.0, facts["crf"])
else:
    print("INFO no x264 settings string in the file: the crf could not be read", flush=True)

samples, rate, channels = decode(path)
mono = samples.mean(axis=1)
sound_seconds = len(mono) / rate
frames, movie_fps = movie(path)
video_seconds = frames / movie_fps
gate.check("S6 the decoded sound is 48 kHz stereo", rate == 48000 and channels == 2, (rate, channels))
gate.check("S6 the video lasts as long as the song (within 1 frame)", abs(video_seconds - SONG_SECONDS) <= frame,
           "%d frames at %g fps = %.3f s, song %.3f s" % (frames, movie_fps, video_seconds, SONG_SECONDS))
gate.check("S6 the sound lasts as long as the video (within 1 frame)", abs(sound_seconds - video_seconds) <= frame,
           "sound %.3f s, video %.3f s" % (sound_seconds, video_seconds))
starts = onsets(mono, rate, SONG_HZ)
offsets = [min((abs(s - c) for s in starts), default=9.9) for c in CLICKS]
gate.check("S6 the song's clicks are where the song has them (within 1 frame)", len(starts) == len(CLICKS)
           and max(offsets) <= frame, "clicks at %s s, off by %s ms" % (
               [round(s, 4) for s in starts], [round(o * 1000, 1) for o in offsets]))
song_level = amplitude(mono, rate, BED_HZ)
vocal_level, ref_level = amplitude(mono, rate, VOCAL_HZ), amplitude(mono, rate, REFERENCE_HZ)
gate.check("S6 the song is heard", song_level > 0.05, "%.4f" % song_level)
gate.check("S6 the vocal stem is not in the video (under 1 % of the song)", vocal_level < 0.01 * song_level,
           "%.5f vs %.4f" % (vocal_level, song_level))
gate.check("S6 the reference sound is not in the video (under 1 % of the song)", ref_level < 0.01 * song_level,
           "%.5f vs %.4f" % (ref_level, song_level))

# ---- 7. a render that was stopped, or that never finished
song._on_render_init(scene)
muted_now = (vocal.mute, ref.mute)
for handler in list(bpy.app.handlers.render_cancel):
    if getattr(handler, "__module__", "") == song.__name__:
        handler(scene)
gate.check("S7 Esc during a render gives the vocal and reference their sound back",
           muted_now == (True, True) and (vocal.mute, ref.mute) == (False, False), (muted_now, vocal.mute, ref.mute))

# ---- 8. without a song nothing is muted: the timeline is what the video plays
gate.check("S8 Remove Song runs", bpy.ops.kyoushvi.remove_song() == {"FINISHED"} and song.strip(scene) is None)
reference.set_sound_on(scene, False)        # the user muted the reference video's sound
kind, text = song.render_sound(scene)
gate.check("S8 the Render tab says only the vocal stem is heard", kind == song.VOCAL, text)
path, seen = render_movie(scene, "vocal_only", frames=15)
samples, rate, channels = decode(path)
mono = samples.mean(axis=1)
gate.check("S8 without a song the vocal stem is in the video", amplitude(mono, rate, VOCAL_HZ) > 0.05,
           "%.4f" % amplitude(mono, rate, VOCAL_HZ))
gate.check("S8 and the reference the user muted is not", amplitude(mono, rate, REFERENCE_HZ) < 0.005,
           "%.5f" % amplitude(mono, rate, REFERENCE_HZ))
gate.check("S8 nothing was muted for that render", all(not f[vocal.name] for f in seen) and ref.mute, seen[:1])
vocal.mute = True
gate.check("S8 with nothing playing the Render tab says the video will be silent",
           song.render_sound(scene)[0] == song.NONE, song.render_sound(scene)[1])
vocal.mute = False
shot_extras.set_background(scene, "TRANSPARENT")
gate.check("S8 PNG frames: the Render tab says they carry no sound", song.render_sound(scene)[0] == song.FRAMES)
shot_extras.set_background(scene, "KEEP")
gate.check("S8 back to an MP4 the sound track is there again", song.render_sound(scene)[0] == song.VOCAL,
           song.render_sound(scene)[1])

# ---- 9. a song added first is the beat Dance reads
for strip in list(scene.sequence_editor.strips):
    scene.sequence_editor.strips.remove(strip)
beat_song = invariants.beat_song(WORK / "beat song.wav", bpm=120.0, seconds=8.0, first=0.25)
gate.check("S9 Add Song (an 8 s song at 120 BPM)", bpy.ops.kyoushvi.add_song(filepath=str(beat_song)) == {"FINISHED"})
editor = scene.sequence_editor
late_vocal = editor.strips.new_sound("vocal", str(VOCAL), max(s.channel for s in editor.strips_all) + 1,
                                     scene.frame_start)
scene["_ky_lipsync_strips"] = json.dumps([late_vocal.name])
period, beat, bpm, source = bounce.beat_grid(scene)
gate.check("S9 Dance reads its tempo from the song (120 BPM, within 1 BPM)", abs(bpm - 120.0) <= 1.0
           and source == beat_song.name, "%.2f BPM from %s" % (bpm, source))
first_kick = scene.frame_start + 0.25 * FPS
gate.check("S9 and its beats fall on the song's kicks (within 1 frame)",
           min(abs((beat - first_kick) % period), period - abs((beat - first_kick) % period)) <= 1.0,
           "beat at frame %.2f, kick at %.2f, %.2f frames apart" % (beat, first_kick, period))
gate.check("S9 the panel names the song as the beat", song.beat_source(scene) == (song.strip(scene), ""),
           song.beat_source(scene)[1])
length = (scene.frame_end - scene.frame_start + 1) / FPS
gate.check("S9 the scene is as long as the 8 s song (within 1 frame)", abs(length - 8.0) <= frame, "%.3f s" % length)

# ---- 10. a render that crashed: the file opens with the vocal playing again
song._on_render_init(scene)
gate.check("S10 a render mutes the vocal while a song plays", late_vocal.mute)
crashed = WORK / "crashed.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(crashed), copy=True)
song._on_render_done(scene)
bpy.ops.wm.open_mainfile(filepath=str(crashed))
scene = bpy.context.scene
reopened = scene.sequence_editor.strips_all.get("vocal")
gate.check("S10 opening that file gives the vocal its sound back", reopened is not None and not reopened.mute
           and song.MUTED_KEY not in scene, reopened and reopened.mute)

gate.finish()
