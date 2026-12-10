# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-80 panel wiring (integration of lane L-shot): the Song slot in the Shot tab and the sound line in Render.

One synthetic song (a WAV written here, 3.5 s, 48 kHz stereo) in an empty 30 fps scene. The Shot and Render
panels are drawn into a recording layout and the checks read what they show, then press the buttons they draw:
- the Song slot is its own add-on part ("Song" in About), its render handlers are there exactly once, also after
  the add-on is switched off and on again twice, and none are left once it is off;
- before a song the Shot tab draws Add Song above Make Shot Ready, and Render names no song;
- after Add Song the Shot tab names the file with its length, the length and the Render frames both match the
  WAV's own length in seconds (within 1 frame), Dance's beat line names the song, and Render names the song;
- a scene made shorter than the song draws one red line with Fit to Song; pressing it gives the song's length;
- Remove Song, as drawn, takes the song off and keeps the scene's length; the slot shows Add Song again.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_80_song_panel_blender.py
"""
import math
import re
import sys
import tempfile
import wave
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = []
WORK = Path(tempfile.mkdtemp(prefix="s1_80_panel_"))
FPS = 30
RATE = 48000
SECONDS = 3.5


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard import kyoushvi  # noqa: E402
from setup_wizard.kyoushvi import animate_ui  # noqa: E402

check("S1-80 panel: the add-on under test is this checkout",
      Path(setup_wizard.__file__).resolve().parents[1] == ROOT, setup_wizard.__file__)


# ---------------------------------------------------------------- the part
HANDLER_LISTS = ("render_init", "render_complete", "render_cancel", "load_post")


def song_handlers():
    """How many Song slot functions each handler list holds (looked up by module, not by identity)."""
    return {name: sum(1 for f in getattr(bpy.app.handlers, name)
                      if getattr(f, "__module__", "") == "setup_wizard.kyoushvi.song") for name in HANDLER_LISTS}


def add_song_registered():
    return hasattr(bpy.types, "KYOUSHVI_OT_AddSong") or "add_song" in dir(bpy.ops.kyoushvi)


loaded = kyoushvi.loaded_parts()
check("S1-80 panel: the Song slot loads as its own part, right after the Shot",
      "song" in loaded and "shorts_ready" in loaded and loaded.index("song") == loaded.index("shorts_ready") + 1,
      loaded)
check("S1-80 panel: About calls the part 'Song'", kyoushvi.TITLES.get("song") == "Song", kyoushvi.TITLES.get("song"))
check("S1-80 panel: no part failed to load", not kyoushvi.failed_parts(), kyoushvi.failed_parts())
check("S1-80 panel: each render handler of the song is there once", set(song_handlers().values()) == {1},
      song_handlers())
addon_utils.disable("setup_wizard", default_set=True, handle_error=reraise)
off = song_handlers()
check("S1-80 panel: switched off, no song handler and no Add Song button are left",
      set(off.values()) == {0} and not add_song_registered(), off)
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
addon_utils.disable("setup_wizard", default_set=True, handle_error=reraise)
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
check("S1-80 panel: switched off and on twice, each song handler is still there once",
      set(song_handlers().values()) == {1} and add_song_registered(), song_handlers())

from setup_wizard.kyoushvi import animate_ui, shorts_ready  # noqa: E402,F811 - the modules as enabled now


# ---------------------------------------------------------------- the scene
def write_song(path, seconds):
    """A stereo 48 kHz WAV: a soft 220 Hz tone with a click on every beat at 120 BPM."""
    count = int(round(seconds * RATE))
    frames = bytearray()
    for n in range(count):
        t = n / RATE
        value = 0.2 * math.sin(2 * math.pi * 220.0 * t)
        if (t % 0.5) < 0.01:
            value += 0.6
        sample = int(max(-1.0, min(1.0, value)) * 32767)
        frames += sample.to_bytes(2, "little", signed=True) * 2
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(bytes(frames))
    with wave.open(str(path), "rb") as handle:
        return handle.getnframes() / float(handle.getframerate())


SONG = WORK / "panel_song.wav"
SONG_SECONDS = write_song(SONG, SECONDS)   # the file's own length, read back from its header

scene = bpy.context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene.render.fps, scene.render.fps_base = FPS, 1.0
scene.frame_start, scene.frame_end = 1, 300
shorts_ready.apply_video_output(scene.render)   # the MP4 that Make Shot Ready sets (no character needed here)


class Layout:
    """Records the labels and buttons a draw function makes, in order, with the red (alert) state of their row."""

    def __init__(self, log=None):
        self.log = log if log is not None else {"labels": [], "operators": []}
        self.alert = False

    def label(self, text="", icon="NONE", **_kwargs):
        self.log["labels"].append((text, icon, self.alert))

    def operator(self, idname, text="", icon="NONE", **_kwargs):
        self.log["operators"].append((idname, text, self.alert))
        return SimpleNamespace()

    def panel(self, *_args, **_kwargs):
        return Layout(self.log), None

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: Layout(self.log)


def draw(panel):
    layout = Layout()
    panel.draw(SimpleNamespace(layout=layout), bpy.context)
    return layout.log


def shot():
    return draw(animate_ui.KYOUSHVI_PT_AnimateShot)


def render():
    return draw(animate_ui.KYOUSHVI_PT_AnimateRender)


def operators(log):
    return [idname for idname, _text, _alert in log["operators"]]


def labels(log):
    return [text for text, _icon, _alert in log["labels"]]


def press(name, **props):
    try:
        return getattr(bpy.ops.kyoushvi, name)(**props)
    except RuntimeError as error:
        return {"ERROR: %s" % error}


def scene_seconds():
    return (scene.frame_end - scene.frame_start + 1) / float(FPS)


def render_frames(log):
    """The first and last frame the Render tab says it renders."""
    for text in labels(log):
        found = re.search(r"frames (\d+)\D+(\d+)", text)
        if found:
            return int(found.group(1)), int(found.group(2))
    return None


ONE_FRAME = 1.0 / FPS

# ---------------------------------------------------------------- before a song
log = shot()
ops = operators(log)
check("S1-80 panel: without a song the Shot tab draws Add Song above Make Shot Ready",
      "kyoushvi.add_song" in ops and "kyoushvi.make_shot_ready" in ops
      and ops.index("kyoushvi.add_song") < ops.index("kyoushvi.make_shot_ready"), ops)
check("S1-80 panel: ... and no Remove Song or Fit to Song yet",
      "kyoushvi.remove_song" not in ops and "kyoushvi.fit_song" not in ops, ops)
before = render()
check("S1-80 panel: Render says the video is silent before any sound, and names no song",
      not any(SONG.name in text for text in labels(before))
      and any(icon == "MUTE_IPO_ON" for _text, icon, _alert in before["labels"]), before["labels"])

# ---------------------------------------------------------------- Add Song
result = press("add_song", filepath=str(SONG))
check("S1-80 panel: Add Song finishes", result == {"FINISHED"}, result)
log = shot()
named = [text for text in labels(log) if SONG.name in text]
shown = [float(m.group(1)) for text in named for m in [re.search(r"([\d.]+) s\b", text)] if m]
check("S1-80 panel: the Shot tab names the song file with its length",
      bool(named) and bool(shown), labels(log))
check("S1-80 panel: the length shown is the WAV's own length (within 1 frame)",
      bool(shown) and abs(shown[0] - SONG_SECONDS) <= ONE_FRAME, (shown, SONG_SECONDS))
check("S1-80 panel: the scene is as long as the song (within 1 frame)",
      abs(scene_seconds() - SONG_SECONDS) <= ONE_FRAME, (scene.frame_start, scene.frame_end, SONG_SECONDS))
ops = operators(log)
check("S1-80 panel: the slot draws Replace (Add Song) and Remove Song, and no Fit to Song while it fits",
      "kyoushvi.add_song" in ops and "kyoushvi.remove_song" in ops and "kyoushvi.fit_song" not in ops, ops)
check("S1-80 panel: Dance's beat line names the song",
      any(text.startswith("Beat from") and SONG.name in text for text in labels(log)), labels(log))
after = render()
span = render_frames(after)
check("S1-80 panel: Render names the song as the video's sound",
      any(SONG.name in text and not alert for text, _icon, alert in after["labels"]), after["labels"])
check("S1-80 panel: the frames Render shows last as long as the song (within 1 frame)",
      span is not None and abs((span[1] - span[0] + 1) / float(FPS) - SONG_SECONDS) <= ONE_FRAME,
      (span, SONG_SECONDS))

# ---------------------------------------------------------------- a scene shorter than the song
scene.frame_end = scene.frame_start + 2 * FPS - 1   # 2 s
log = shot()
red = [(text, icon) for text, icon, alert in log["labels"] if alert and icon == "TIME"]
fit = [alert for idname, _text, alert in log["operators"] if idname == "kyoushvi.fit_song"]
check("S1-80 panel: a scene shorter than the song draws one red line with both lengths",
      len(red) == 1 and len(re.findall(r"[\d.]+ s", red[0][0])) == 2, red)
check("S1-80 panel: ... and a red Fit to Song button", fit == [True], log["operators"])
result = press("fit_song")
check("S1-80 panel: Fit to Song gives the song's length again (within 1 frame)",
      result == {"FINISHED"} and abs(scene_seconds() - SONG_SECONDS) <= ONE_FRAME,
      (result, scene.frame_start, scene.frame_end))
check("S1-80 panel: ... and the red line is gone", not [1 for _t, icon, alert in shot()["labels"]
                                                      if alert and icon == "TIME"], shot()["labels"])

# ---------------------------------------------------------------- Remove Song
kept = (scene.frame_start, scene.frame_end)
result = press("remove_song")
log = shot()
check("S1-80 panel: Remove Song takes the song off and keeps the scene's length",
      result == {"FINISHED"} and (scene.frame_start, scene.frame_end) == kept
      and not any(SONG.name in text for text in labels(log)), (result, kept, labels(log)))
check("S1-80 panel: ... and the slot shows Add Song again",
      "kyoushvi.add_song" in operators(log) and "kyoushvi.remove_song" not in operators(log), operators(log))
check("S1-80 panel: Render names no song any more", not any(SONG.name in text for text in labels(render())),
      labels(render()))

failed = [name for name, ok in RESULTS if not ok]
print("S1-80 panel: %d checks, %d failed" % (len(RESULTS), len(failed)))
if failed:
    sys.exit(1)
