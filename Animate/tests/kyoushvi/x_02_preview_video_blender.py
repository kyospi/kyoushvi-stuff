# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-02 Preview video: 50 % viewport MP4 with the Song slot (PERF-03, PRODUCT-14).

Spec: docs/kyoushvi/specs/X-02.md. Findings: PERF-03, PRODUCT-14 (docs/kyoushvi/AUDIT-10.json).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/x_02_preview_video_blender.py
"""
import json
import math
import os
import re
import struct
import sys
import tempfile
import wave
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import aud
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x02_preview_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


class FakeLayout:
    def __init__(self, log=None):
        self.log = {"labels": [], "operators": [], "props": []} if log is None else log

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def operator(self, idname, **_kwargs):
        self.log["operators"].append(idname)
        return SimpleNamespace()

    def prop(self, _data, name, **_kwargs):
        self.log["props"].append(name)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import reference, shorts_ready, song  # noqa: E402

check("X02P-0 add-on loaded from this checkout",
      Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()), setup_wizard.__file__)

try:
    from setup_wizard.kyoushvi import preview_video
    has_mod = True
except ImportError:
    preview_video = None
    has_mod = False

check("X02P-1 setup_wizard.kyoushvi.preview_video module exists (ROADMAP X-02, PRODUCT-14)", has_mod)
if not has_mod:
    print("X-02 PREVIEW FAILED: preview_video module missing (red baseline)", flush=True)
    sys.exit(1)

# ---- synthetic audio & MP4 box inspector (mirrors s1_80_song_sound_blender.py) ----
RATE = 44100
SONG_HZ, VOCAL_HZ, REF_HZ = 440.0, 2500.0, 3500.0


def write_wav(path, freq, seconds=0.6, amp=0.4):
    t = np.arange(int(round(seconds * RATE))) / RATE
    sig = amp * np.sin(2.0 * math.pi * freq * t)
    with wave.open(str(path), "wb") as h:
        h.setnchannels(1)
        h.setsampwidth(2)
        h.setframerate(RATE)
        h.writeframes((np.clip(sig, -1.0, 1.0) * 32767).astype("<i2").tobytes())
    return path


def boxes(data, start=0, end=None, out=None):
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
    tag, size, i = data[i], 0, i + 1
    for _ in range(4):
        b = data[i]
        i += 1
        size = (size << 7) | (b & 0x7F)
        if not b & 0x80:
            break
    return tag, i, size


def _bits(payload):
    clean = re.sub(b"\x00\x00\x03", b"\x00\x00", bytes(payload))
    bits = "".join("{:08b}".format(b) for b in clean)
    pos = [0]

    def ue():
        z = 0
        while bits[pos[0]] == "0":
            z += 1
            pos[0] += 1
        val = int(bits[pos[0]:pos[0] + z + 1], 2) - 1
        pos[0] += z + 1
        return val
    return ue


def probe_mp4(path):
    data = Path(path).read_bytes()
    found = {"handlers": [], "entries": []}
    for kind, start, _size, header in boxes(data):
        if kind == "hdlr":
            found["handlers"].append(data[start + header + 8:start + header + 12].decode("latin-1"))
        elif kind == "tkhd":
            ver = data[start + header]
            off = start + header + (88 if ver == 1 else 76)
            w_fixed, h_fixed = struct.unpack(">II", data[off:off + 8])
            w, h = w_fixed >> 16, h_fixed >> 16
            if w > 0 and h > 0:
                found["width"], found["height"] = w, h
        elif kind == "stsd":
            entry = start + header + 8
            etype = data[entry + 4:entry + 8].decode("latin-1")
            found["entries"].append(etype)
            if etype == "mp4a":
                body = entry + 8
                found["channels"] = struct.unpack(">H", data[body + 16:body + 18])[0]
                found["samplerate"] = struct.unpack(">I", data[body + 24:body + 28])[0] >> 16
                esds = data.find(b"esds", body)
                i = esds + 8
                tag, i, _ = _descriptor(data, i)
                if tag == 0x03:
                    flags = data[i + 2]
                    i += 3 + (2 if flags & 0x80 else 0) + (1 + data[i + 3] if flags & 0x40 else 0) + (
                        2 if flags & 0x20 else 0)
                    tag, i, _ = _descriptor(data, i)
                if tag == 0x04:
                    found["object_type"] = data[i]
            elif etype == "avc1":
                avcc = data.find(b"avcC", entry)
                cfg = avcc + 4
                sps_len = struct.unpack(">H", data[cfg + 6:cfg + 8])[0]
                sps = data[cfg + 8:cfg + 8 + sps_len]
                profile = sps[1]
                ue = _bits(sps[4:])
                ue()
                chroma, depth = 1, 0
                if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135):
                    chroma = ue()
                    depth = ue()
                found.update(chroma_format=chroma, bit_depth=8 + depth)
    return found


def amplitude(mono, rate, freq):
    t = np.arange(len(mono)) / rate
    return 2.0 * abs(np.dot(mono, np.exp(-2j * math.pi * freq * t))) / max(len(mono), 1)


SONG_WAV = write_wav(WORK / "song.wav", SONG_HZ, seconds=0.6)
VOCAL_WAV = write_wav(WORK / "vocal.wav", VOCAL_HZ, seconds=0.6)
REF_WAV = write_wav(WORK / "ref.wav", REF_HZ, seconds=0.6)

# ---- build scene ----
scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
mesh = bpy.data.meshes.new("Hero")
mesh.from_pydata([(x, y, z) for x in (-0.3, 0.3) for y in (-0.15, 0.15) for z in (0.0, 1.6)],
                 [], [(0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5)])
body = bpy.data.objects.new("Hero", mesh)
scene.collection.objects.link(body)
body.modifiers.new("Armature", "ARMATURE").object = rig
bpy.context.view_layer.update()

# No camera guard
try:
    preview_video.render_preview(scene, render_fn=lambda: {"FINISHED"})
    no_cam_raised = False
except ValueError:
    no_cam_raised = True
check("X02P-2 render_preview refuses cleanly when scene has no camera", no_cam_raised)

# Add song + vocal + reference + shot camera
editor = scene.sequence_editor_create()
vocal_strip = editor.strips.new_sound("vocal", str(VOCAL_WAV), 1, 1)
scene["_ky_lipsync_strips"] = json.dumps([vocal_strip.name])
ref_strip = editor.strips.new_sound(reference.SOUND_STRIP, str(REF_WAV), 2, 1)
song.add(scene, str(SONG_WAV))
song_strip = song.strip(scene)
shorts_ready.make_shot_ready(scene, "9:16", "FULL", fps=30, fast=False)
scene.frame_start, scene.frame_end = 1, 12

# Intentionally set non-MP4 user render settings to prove full snapshot & restore
render = scene.render
render.engine = "BLENDER_WORKBENCH"
render.resolution_percentage = 100
render.image_settings.media_type = "IMAGE"
render.image_settings.file_format = "PNG"
render.image_settings.color_mode = "RGBA"
render.filepath = str(WORK / "user_final_")
before_settings = (
    render.resolution_x,
    render.resolution_y,
    render.resolution_percentage,
    render.image_settings.media_type,
    render.image_settings.file_format,
    render.image_settings.color_mode,
    render.filepath,
    render.ffmpeg.format,
    render.ffmpeg.codec,
    render.ffmpeg.audio_codec,
)
before_mutes = {s.name: s.mute for s in scene.sequence_editor.strips_all}

# ---- render 50% preview MP4 using headless Workbench animation render as render_fn ----
observed = {}


def _headless_render():
    observed["scale"] = scene.render.resolution_percentage
    observed["format"] = scene.render.image_settings.file_format
    observed["codec"] = scene.render.ffmpeg.codec
    observed["audio_codec"] = scene.render.ffmpeg.audio_codec
    observed["mutes"] = {s.name: s.mute for s in scene.sequence_editor.strips_all}
    return bpy.ops.render.render(animation=True)


result = preview_video.render_preview(scene, out_dir=str(WORK / "previews"), render_fn=_headless_render)
out_file = Path(result["filepath"])
check("X02P-3 preview render writes 50% MP4 using H.264 + AAC (ROADMAP X-02, PRODUCT-14)",
      out_file.is_file() and out_file.suffix.lower() == ".mp4"
      and observed.get("scale") == 50
      and observed.get("format") == "FFMPEG"
      and observed.get("codec") == "H264"
      and observed.get("audio_codec") == "AAC",
      (out_file.name, observed))

check("X02P-4 vocal stem & reference sound muted during preview render while Song plays",
      observed["mutes"][vocal_strip.name] is True
      and observed["mutes"][ref_strip.name] is True
      and observed["mutes"][song_strip.name] is False,
      observed["mutes"])

facts = probe_mp4(out_file)
check("X02P-5 preview MP4 is 540x960 (50% of 1080x1920), H.264 4:2:0 8-bit, AAC 48 kHz stereo",
      sorted(facts["handlers"]) == ["soun", "vide"]
      and facts.get("width") == 540 and facts.get("height") == 960
      and "avc1" in facts["entries"] and facts.get("chroma_format") == 1 and facts.get("bit_depth") == 8
      and "mp4a" in facts["entries"] and facts.get("object_type") == 0x40
      and facts.get("samplerate") == 48000 and facts.get("channels") == 2,
      facts)

snd = aud.Sound(str(out_file))
srate, _ch = snd.specs
mono = snd.data().mean(axis=1)
amp_song = amplitude(mono, srate, SONG_HZ)
amp_vocal = amplitude(mono, srate, VOCAL_HZ)
amp_ref = amplitude(mono, srate, REF_HZ)
check("X02P-6 decoded preview MP4 audio contains the Song and mutes vocal/reference",
      amp_song > 0.1 and amp_vocal < 0.02 and amp_ref < 0.02,
      "song=%.3f vocal=%.4f ref=%.4f" % (amp_song, amp_vocal, amp_ref))

after_settings = (
    render.resolution_x,
    render.resolution_y,
    render.resolution_percentage,
    render.image_settings.media_type,
    render.image_settings.file_format,
    render.image_settings.color_mode,
    render.filepath,
    render.ffmpeg.format,
    render.ffmpeg.codec,
    render.ffmpeg.audio_codec,
)
after_mutes = {s.name: s.mute for s in scene.sequence_editor.strips_all}
check("X02P-7 all render settings and audio strip mutes restored exactly after preview render",
      after_settings == before_settings and after_mutes == before_mutes and song.MUTED_KEY not in scene,
      (after_settings == before_settings, after_mutes == before_mutes))

# ---- error path must also restore everything ----
try:
    def _boom():
        raise RuntimeError("simulated preview failure")
    preview_video.render_preview(scene, out_dir=str(WORK / "previews"), render_fn=_boom)
    boom_raised = False
except RuntimeError:
    boom_raised = True
after_err_settings = (
    render.resolution_x,
    render.resolution_y,
    render.resolution_percentage,
    render.image_settings.media_type,
    render.image_settings.file_format,
    render.image_settings.color_mode,
    render.filepath,
    render.ffmpeg.format,
    render.ffmpeg.codec,
    render.ffmpeg.audio_codec,
)
after_err_mutes = {s.name: s.mute for s in scene.sequence_editor.strips_all}
check("X02P-8 failed preview render still restores all render settings and audio strip mutes",
      boom_raised and after_err_settings == before_settings and after_err_mutes == before_mutes
      and not preview_video.is_running())

# ---- UI & operator metadata ----
layout = FakeLayout()
preview_video.draw(layout, bpy.context)
op_cls = preview_video.KYOUSHVI_OT_RenderPreviewVideo
check("X02P-9 draw() exposes Preview Video operator with plain bl_description",
      "kyoushvi.render_preview_video" in layout.log["operators"]
      and bool(getattr(op_cls, "bl_description", "").strip()),
      layout.log)

failed = [name for name, ok in RESULTS if not ok]
print("X-02 PREVIEW %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)),
      flush=True)
sys.exit(1 if failed else 0)
