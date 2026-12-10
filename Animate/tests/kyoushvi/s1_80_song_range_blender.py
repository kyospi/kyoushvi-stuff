# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-80: with a song in the Song slot, Dance, Hair & cloth, Chest and Magic cover the whole song, not the old range.

Spec: docs/kyoushvi/specs/S1-80.md. Finding: PRODUCT-04.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_80_song_range_blender.py

The invariants harness character (a Rigify "Hero" with hair and skirt chains, no game assets), seeded like a user's
file, in a 6 s scene at 30 fps. An 8 s song at 120 BPM goes in through Add Song, so the song is longer than the scene
was. Each button then runs once on a fresh copy of the file. The keys it wrote are found by comparing every key of
every action the character plays (its own action and its NLA strips) before and after the button, not by asking the
add-on: they must start in the song's first second and reach into its last second, past the old end of the scene.
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="s1_80_range_"))

from qa import expected_red, invariants  # noqa: E402

SCOPE = Path(__file__).name
FPS = 30
SONG_SECONDS = 8.0
SONG_BPM = 120.0
gate = expected_red.Gate(SCOPE)

invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import bounce, song  # noqa: E402

gate.check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
           setup_wizard.__file__)

BUTTONS = (("Dance", "kyoushvi.make_bounce"), ("Hair & cloth", "kyoushvi.bake_spring"), ("Chest", "kyoushvi.bake_chest"),
           ("Magic", "kyoushvi.magic"))


def played_actions(rig):
    """The actions the character plays: its own and those of its NLA strips."""
    data = rig.animation_data
    if data is None:
        return []
    found = [data.action] if data.action is not None else []
    for track in data.nla_tracks:
        found += [strip.action for strip in track.strips if strip.action is not None and strip.action not in found]
    return found


def keys(rig):
    """{(action, path, index): {(frame, value)}} of every key the character plays."""
    out = {}
    for action in played_actions(rig):
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        out[(action.name, curve.data_path, curve.array_index)] = {
                            (round(point.co.x, 3), round(point.co.y, 5)) for point in curve.keyframe_points}
    return out


def new_frames(before, after):
    """Frames of the keys that are new or changed."""
    frames = []
    for channel, points in after.items():
        frames += [frame for frame, _value in points - before.get(channel, set())]
    return frames


base = invariants.base_file(WORK, FPS, seeded=True)
beat_song = invariants.beat_song(WORK / "song for the short.wav", bpm=SONG_BPM, seconds=SONG_SECONDS, first=0.25)
old_end = int(round(invariants.SECONDS * FPS))
for label, idname in BUTTONS:
    ctx = invariants.open_file(base)
    scene = ctx.scene
    gate.check("%s: precondition, the scene is %.0f s before the song" % (label, invariants.SECONDS),
               (scene.frame_start, scene.frame_end) == (1, old_end), (scene.frame_start, scene.frame_end))
    ok, text = invariants.press("kyoushvi.add_song", filepath=str(beat_song))
    gate.check("%s: Add Song runs" % label, ok, text)
    first, last = scene.frame_start, scene.frame_end
    gate.check("%s: the scene is as long as the song (within 1 frame)" % label,
               abs((last - first + 1) / FPS - SONG_SECONDS) <= 1.0 / FPS, "frames %d-%d" % (first, last))
    if label == "Dance":
        period, _beat, bpm, source = bounce.beat_grid(scene)
        gate.check("Dance: the beat comes from the song (120 BPM, within 1 BPM)",
                   abs(bpm - SONG_BPM) <= 1.0 and source == beat_song.name and song.beat_source(scene)[1] == "",
                   "%.2f BPM from %r" % (bpm, source))
    before = keys(ctx.hero)
    ok, text = invariants.press(idname)
    gate.check("%s: the button runs" % label, ok, text)
    frames = new_frames(before, keys(ctx.hero))
    span = (min(frames), max(frames)) if frames else None
    print("INFO %s wrote %d keys over frames %s (song frames %d-%d)" % (label, len(frames), span, first, last),
          flush=True)
    gate.check("%s: it starts in the song's first second" % label, span is not None and span[0] <= first + FPS, span)
    gate.check("%s: it reaches into the song's last second, past the old end at frame %d" % (label, old_end),
               span is not None and span[1] >= last - FPS + 1 and span[1] > old_end, span)

gate.finish()
