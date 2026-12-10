# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""After Effects files (E-06, decision D-14): an Alpha render also writes the sound and the timing for AE.

When the Shot renders a PNG sequence (Background Alpha, Q-25) and After Effects Files is on, two files are written
next to the frames once the render has finished:
- audio.wav: the scene's sound for the rendered range, 48 kHz 16-bit stereo, its first sample on frame_start. It
  sounds like the MP4 would (S1-80): while the song plays, the lipsync vocal stems and the reference video's sound
  are left out (song.render_mutes) so the vocal is not doubled; muted strips stay muted. Its length is exactly the
  range (the mixdown adds a few samples: they are cut). Not written when no sound strip plays in the range.
- markers.json: fps, the frame range, the timeline markers, the song's position, the Dance beats and each
  character's lipsync span. Every "seconds" counts from frame_start, which is second 0 of the image sequence and
  of the WAV in an AE composition (format: docs/kyoushvi/specs/E-06.md).
How: render_write notes that the running render wrote frames, render_complete checks the sequence's first frame is
there (a still F12 render saves one image without a frame number: no files for it), takes the folder and writes
the files on the main thread once the render job is gone (at once in background Blender); a cancelled render
writes nothing. Render settings are not touched: the mixdown gets its format as
operator arguments, and the strips muted for it get their sound back in a finally.
Nothing here reads or writes keys. Spec: docs/kyoushvi/specs/E-06.md. Finding: PRODUCT-16.
"""
import json
import math
import os
import re
import wave

import bpy
from bpy.app.handlers import persistent

from setup_wizard.kyoushvi import activity, character, timebase

PROP = "ky_shot_ae_files"
AUDIO_NAME = "audio.wav"
MARKERS_NAME = "markers.json"
AUDIO_RATE = 48000
LATE_WAIT = 5.0             # seconds to wait for a mixdown that writes its file after returning (Goo 5.2.1: ~0.5 s;
                            # a second mixdown in the same script run may never arrive, then aud mixes it)
SCHEMA, VERSION = "animate.ae_markers", 1
_BOUNCE_TAG = "ky_bounce"   # Dance's record on the rig (bounce._TAG): beat (frame), bpm, start, end
_TIMER_STEP = 0.05

_rendered = set()           # names of scenes whose running render has written frames


# ---------------------------------------------------------------- what and where
def wanted(scene):
    """True when a render of `scene` should leave After Effects files: the option is on, the background is Alpha
    and the output is an image sequence."""
    return (bool(getattr(scene, PROP, False)) and getattr(scene, "ky_shot_background", "") == "TRANSPARENT"
            and scene.render.image_settings.media_type == "IMAGE")


def folder(scene):
    """The folder the PNG frames of `scene` go to."""
    return os.path.dirname(bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start)))


def _images(scene):
    """The frames' file name with the frame number as #### (frame_####.png)."""
    first = os.path.basename(scene.render.frame_path(frame=scene.frame_start))
    return re.sub(r"\d+(?=\.[^.]*$)", lambda match: "#" * len(match.group()), first, count=1)


def _sounding(scene):
    """Sound strips that play somewhere in the rendered range."""
    editor = scene.sequence_editor
    if editor is None:
        return []
    return [item for item in editor.strips_all if item.type == "SOUND" and not item.mute and item.sound is not None
            and item.left_handle <= scene.frame_end and item.right_handle > scene.frame_start]


def sample_count(scene, rate=AUDIO_RATE):
    """Samples in the rendered range: frame_start to frame_end, both included."""
    return int(round(timebase.duration(scene) * rate))


# ---------------------------------------------------------------- audio.wav
def _read_pcm(path):
    """(channels, sample width, rate, PCM bytes) of the WAV at `path`. A header whose data size is not final yet (a
    writer that has not closed the file) is read up to the end of the file. ValueError when it is no PCM WAV."""
    import struct
    with open(path, "rb") as handle:
        blob = handle.read()
    if blob[:4] != b"RIFF" or blob[8:12] != b"WAVE":
        raise ValueError("not a WAV file")
    at, spec = 12, None
    while at + 8 <= len(blob):
        kind, size = blob[at:at + 4], struct.unpack("<I", blob[at + 4:at + 8])[0]
        body = at + 8
        if kind == b"fmt ":
            _code, channels, rate, _bytes, _align, bits = struct.unpack("<HHIIHH", blob[body:body + 16])
            spec = (channels, bits // 8, rate)
        elif kind == b"data":
            if spec is None:
                raise ValueError("WAV data before its format")
            end = body + size if 0 < size <= len(blob) - body else len(blob)
            block = spec[0] * spec[1]
            data = blob[body:end]
            return spec + (data[: len(data) - len(data) % block],)
        at = body + size + (size & 1)
    raise ValueError("WAV without a data chunk")


def _fit_length(path, samples, source=None):
    """Cut or pad (with silence) the WAV at `source` (default `path`) to exactly `samples` sample frames and write it
    to `path`. `source` is only read, so a writer that still holds it open does not matter."""
    if source is None:
        with wave.open(path, "rb") as handle:
            if handle.getnframes() == samples:
                return
    _write_fitted(path, samples, *_read_pcm(source or path))


def _write_fitted(path, samples, channels, width, rate, data):
    block = channels * width
    data = data[: samples * block] + bytes(max(0, samples * block - len(data)))
    temporary = path + ".part"
    with wave.open(temporary, "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(width)
        handle.setframerate(rate)
        handle.writeframes(data)
    os.replace(temporary, path)


def _blender_mixdown(scene, path):
    """Blender's own mixdown of `scene`'s range to `path`; returns the operator's result set."""
    window = bpy.context.window
    override = {"scene": scene}
    if window is not None:
        override["window"] = window
    with bpy.context.temp_override(**override):
        bpy.context.view_layer.update()   # the mutes reach the evaluated scene the mixdown reads
        return bpy.ops.sound.mixdown(filepath=path, check_existing=False, relative_path=False,
                                     container="WAV", codec="PCM", format="S16", channels="STEREO",
                                     mixrate=AUDIO_RATE)


def _late_mixdown(path, timeout, samples):
    """Wait up to `timeout` s for a mixdown that writes `path` after it returned, and take its sound as soon as it is
    whole. The Goo Engine 5.2.1 port does this: the file is complete about 0.5 s late, its header may stay unfinished
    and the file can disappear again soon after. Returns _read_pcm's tuple, or None when no whole file came."""
    import time
    deadline, size = time.monotonic() + timeout, -1
    while time.monotonic() < deadline:
        time.sleep(0.1)
        try:
            now = os.path.getsize(path)
            if now <= 0 or now != size:   # still growing (or not there yet)
                size = now
                continue
            pcm = _read_pcm(path)
        except (OSError, ValueError):     # gone again, or not readable yet
            size = -1
            continue
        if len(pcm[3]) >= 0.98 * samples * pcm[0] * pcm[1]:
            return pcm
    return None


def _strip_file(item, scratch):
    """A file path aud can open for the sound strip `item` (a packed sound is written into `scratch`)."""
    sound = item.sound
    if sound.packed_file is not None:
        os.makedirs(scratch, exist_ok=True)
        path = os.path.join(scratch, "%d_%s" % (len(os.listdir(scratch)), os.path.basename(sound.filepath) or "sound"))
        with open(path, "wb") as handle:
            handle.write(sound.packed_file.data)
        return path
    return bpy.path.abspath(sound.filepath, library=sound.library)


def _channel_muted(editor, item):
    channels = getattr(editor, "channels", None)
    return channels is not None and item.channel < len(channels) and channels[item.channel].mute


def _aud_mix(scene, path):
    """Mix the sounding strips of `scene`'s range to `path` with audaspace (aud), for builds whose mixdown operator
    reports FINISHED without writing a file (Goo Engine 5.2.1 port). Uses each strip's position, trim, sound offset
    and volume and the scene volume; strip pan, pitch and animated volume are not applied (the strip's current
    volume is used)."""
    import shutil
    import tempfile
    import aud
    fps = timebase.fps(scene)
    start, stop = scene.frame_start, scene.frame_end + 1
    scratch = tempfile.mkdtemp(prefix="animate_aud_")
    mix = None
    try:
        for item in _sounding(scene):
            if _channel_muted(scene.sequence_editor, item):
                continue
            begin, end = max(item.left_handle, start), min(item.right_handle, stop)
            if end <= begin:
                continue
            source = (begin - item.frame_start) / fps + item.sound_offset
            part = (aud.Sound.file(_strip_file(item, scratch)).resample(AUDIO_RATE, 2)
                    .rechannel(aud.CHANNELS_STEREO).limit(source, source + (end - begin) / fps)
                    .volume(item.volume * scene.audio_volume).delay((begin - start) / fps))
            mix = part if mix is None else mix.mix(part)
        if mix is None:   # every sounding strip sits on a muted channel: a silent WAV of the range
            with wave.open(path, "wb") as handle:
                handle.setnchannels(2)
                handle.setsampwidth(2)
                handle.setframerate(AUDIO_RATE)
                handle.writeframes(bytes(4 * sample_count(scene)))
            return
        mix.write(path, AUDIO_RATE, aud.CHANNELS_STEREO, aud.FORMAT_S16, aud.CONTAINER_WAV, aud.CODEC_PCM)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def mix_audio(scene, path):
    """Write the scene's sound for its frame range to `path` (WAV, 48 kHz, 16-bit, stereo), as the MP4 plays it.
    Returns how it was mixed: "blender" (Blender's mixdown, also when its file arrives late) or "aud" (the fallback,
    when the mixdown reported FINISHED but no file arrived within LATE_WAIT seconds)."""
    from setup_wizard.kyoushvi import song
    silenced = [item for item in song.render_mutes(scene) if not item.mute]
    import shutil
    import tempfile
    # The mixdown writes into a scratch folder and audio.wav is copied from it: a build that writes late and keeps
    # its file open (Goo Engine 5.2.1 port) can then never block audio.wav.
    scratch = tempfile.mkdtemp(prefix="animate_mixdown_")
    raw = os.path.join(scratch, AUDIO_NAME)
    samples = sample_count(scene)
    route, late = "blender", None
    try:
        for item in silenced:
            item.mute = True
        result = _blender_mixdown(scene, raw)
        if "FINISHED" in result and not os.path.isfile(raw):
            late = _late_mixdown(raw, LATE_WAIT, samples)
            if late is None:
                route = "aud"
                activity.log(bpy.context, activity.WARNING, "After Effects files: this Blender build's sound "
                             "mixdown wrote no file, so Animate mixed audio.wav itself (strip pan and pitch are not "
                             "applied)")
                raw = os.path.join(scratch, "aud_" + AUDIO_NAME)
                _aud_mix(scene, raw)
    finally:
        for item in silenced:
            item.mute = False
    try:
        if late is not None:
            _write_fitted(path, samples, *late)
        elif "FINISHED" not in result or not os.path.isfile(raw):
            raise RuntimeError("Blender could not mix the sound down to %s (%s)" % (path, sorted(result)))
        else:
            _fit_length(path, samples, source=raw)
    finally:
        # A file the late writer still holds open stays in the temp folder; the OS temp cleanup removes it.
        shutil.rmtree(scratch, ignore_errors=True)
    return route


# ---------------------------------------------------------------- markers.json
def _at(frame, start, fps):
    return (frame - start) / fps


def _record(rig, key, what):
    """The JSON record `key` on `rig`, {} when there is none or it cannot be read (logged)."""
    text = rig.get(key)
    if not text:
        return {}
    try:
        record = json.loads(text)
    except (TypeError, ValueError):
        activity.log(bpy.context, activity.WARNING, "After Effects files: the %s of %s could not be read, it is "
                     "left out of markers.json" % (what, character.display_name(rig)))
        return {}
    return record if isinstance(record, dict) else {}


def _beats(rig, scene, fps):
    record = _record(rig, _BOUNCE_TAG, "Dance record")
    try:
        bpm, beat = float(record["bpm"]), float(record["beat"])
        first, last = float(record["start"]), float(record["end"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (math.isfinite(bpm) and bpm > 0.0):
        return None
    period = fps * 60.0 / bpm
    low, high = max(first, scene.frame_start), min(last, scene.frame_end)
    frames = []
    k = math.ceil((low - beat) / period - 1e-9)
    while beat + k * period <= high + 1e-9:
        frames.append(round(beat + k * period, 4))
        k += 1
    return {"character": character.display_name(rig), "bpm": bpm, "frames": frames,
            "seconds": [_at(frame, scene.frame_start, fps) for frame in frames]}


def _lipsync(rig, scene, fps):
    from setup_wizard.kyoushvi import lipsync
    record = lipsync.read_record(rig)
    if record.get("start") is None:
        return None
    start = int(record["start"])
    return {"character": character.display_name(rig), "frame": start,
            "end_frame": int(record.get("end", start)), "seconds": _at(start, scene.frame_start, fps)}


def markers(scene, audio=None):
    """What markers.json holds for `scene` (a dict); `audio` is the WAV's file name or None."""
    from setup_wizard.kyoushvi import song
    fps = timebase.fps(scene)
    start, end = scene.frame_start, scene.frame_end
    marks = [{"name": mark.name, "frame": mark.frame, "offset": mark.frame - start,
              "seconds": _at(mark.frame, start, fps), "inside": start <= mark.frame <= end}
             for mark in sorted(scene.timeline_markers, key=lambda mark: (mark.frame, mark.name))]
    item = song.strip(scene)
    song_entry = None
    if item is not None:
        song_entry = {"name": item.name, "file": song.file_name(item), "frame": int(item.left_handle),
                      "seconds": _at(int(item.left_handle), start, fps)}
    rigs = sorted(character.all_rigs(scene), key=lambda rig: rig.name)
    beats = [entry for entry in (_beats(rig, scene, fps) for rig in rigs) if entry is not None]
    lips = [entry for entry in (_lipsync(rig, scene, fps) for rig in rigs) if entry is not None]
    return {"schema": SCHEMA, "version": VERSION, "fps": fps, "frame_start": start, "frame_end": end,
            "frame_count": end - start + 1, "duration": timebase.duration(scene), "images": _images(scene),
            "audio": audio, "audio_rate": AUDIO_RATE if audio else None, "markers": marks, "song": song_entry,
            "beats": beats, "lipsync": lips}


# ---------------------------------------------------------------- writing
def write(scene, target=None):
    """Write audio.wav (when a sound strip plays in the range) and markers.json into `target` (default: the folder
    of the PNG frames). Returns {"audio": path or None, "markers": path, "audio_route": "blender", "aud" or None}."""
    target = target or folder(scene)
    os.makedirs(target, exist_ok=True)
    audio = route = None
    if _sounding(scene):
        audio = os.path.join(target, AUDIO_NAME)
        route = mix_audio(scene, audio)
    path = os.path.join(target, MARKERS_NAME)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(markers(scene, AUDIO_NAME if audio else None), handle, indent=1, ensure_ascii=False)
    return {"audio": audio, "markers": path, "audio_route": route}


def _write_after_render(scene_name, target):
    scene = bpy.data.scenes.get(scene_name)
    if scene is None:
        return
    try:
        written = write(scene, target)
    except (OSError, RuntimeError, ValueError, wave.Error) as error:
        activity.log_exception(bpy.context, "After Effects files could not be written to %s: %s" % (target, error),
                               error)
        return
    names = " and ".join(os.path.basename(path) for path in (written["audio"], written["markers"]) if path)
    note = "" if written["audio"] else " (no sound plays in the rendered frames)"
    activity.log(bpy.context, activity.SUCCESS, "After Effects files: %s in %s%s" % (names, target, note))


def _schedule(callback):
    """Run `callback` on the main thread once the render job has finished."""
    def _tick():
        if bpy.app.is_job_running("RENDER"):
            return _TIMER_STEP
        callback()
        return None

    bpy.app.timers.register(_tick, first_interval=_TIMER_STEP)


@persistent
def _on_render_write(scene, *_args):
    if scene is not None and wanted(scene):
        _rendered.add(scene.name)


@persistent
def _on_render_complete(scene, *_args):
    if scene is None or scene.name not in _rendered:
        return
    _rendered.discard(scene.name)
    name, target = scene.name, folder(scene)   # now: a batch render moves on to the next format's folder
    if not os.path.isfile(bpy.path.abspath(scene.render.frame_path(frame=scene.frame_start))):
        return   # a still render (F12 with Save): its one image has no frame number, it is not a sequence
    if bpy.app.background:
        _write_after_render(name, target)
    else:
        _schedule(lambda: _write_after_render(name, target))


@persistent
def _on_render_cancel(scene, *_args):
    if scene is not None:
        _rendered.discard(scene.name)


# ---------------------------------------------------------------- panel
def draw(layout, context):
    """The After Effects Files tick box of the Background Alpha area."""
    layout.prop(context.scene, PROP)


_HANDLERS = (("render_write", _on_render_write), ("render_complete", _on_render_complete),
             ("render_cancel", _on_render_cancel))


def register():
    setattr(bpy.types.Scene, PROP, bpy.props.BoolProperty(
        name="After Effects Files", default=True,
        description="After an Alpha render, also write audio.wav (the sound of the rendered frames, as the MP4 "
                    "would play it) and markers.json (timeline markers, Dance beats, lipsync) next to the PNG "
                    "frames, for After Effects"))
    for handler_list, function in _HANDLERS:
        handlers = getattr(bpy.app.handlers, handler_list)
        if function not in handlers:
            handlers.append(function)


def unregister():
    _rendered.clear()
    for handler_list, function in _HANDLERS:
        handlers = getattr(bpy.app.handlers, handler_list)
        if function in handlers:
            handlers.remove(function)
    if hasattr(bpy.types.Scene, PROP):
        delattr(bpy.types.Scene, PROP)
