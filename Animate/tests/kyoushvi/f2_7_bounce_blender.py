# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.7 Beat Bounce: tempo from a song, dip on the beat, layered on top of existing animation.

Spec: docs/kyoushvi/specs/F2.7.md. Synthetic rig and synthetic songs only.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/f2_7_bounce_blender.py
"""
import json
import math
import sys
import tempfile
import time
import wave
from pathlib import Path

import addon_utils
import bpy
import numpy as np
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []
work = Path(tempfile.mkdtemp(prefix="f27_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import bounce  # noqa: E402

RATE = 44100


def song(path, bpm, first, seconds, offbeat_hats=True, seed=1):
    """Kick on every beat, hi-hat between beats, a little noise: a beat we know."""
    rng = np.random.default_rng(seed)
    audio = rng.normal(0.0, 0.01, int(seconds * RATE))
    kick_t = np.arange(int(0.15 * RATE)) / RATE
    kick = np.sin(2 * np.pi * (55 + 90 * np.exp(-kick_t * 40)) * kick_t) * np.exp(-kick_t * 18)
    hat = rng.normal(0.0, 1.0, int(0.03 * RATE)) * np.exp(-np.arange(int(0.03 * RATE)) / RATE * 120) * 0.25
    beat = 60.0 / bpm
    t = first
    while t < seconds - 0.2:
        i = int(t * RATE)
        audio[i:i + len(kick)] += kick[:len(audio) - i]
        j = int((t + beat / 2) * RATE)
        if offbeat_hats and j + len(hat) < len(audio):
            audio[j:j + len(hat)] += hat
        t += beat
    audio = audio / np.abs(audio).max() * 0.8
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes((audio * 32767).astype("<i2").tobytes())


# ---------------------------------------------------------------- tempo
for bpm, first in ((128.0, 0.30), (95.0, 0.12), (150.0, 0.45)):
    path = work / ("song_%d.wav" % bpm)
    song(path, bpm, first, 20.0)
    found_bpm, found_first = bounce.detect_beats(str(path))
    period = 60.0 / bpm
    miss = abs((found_first - first + period / 2) % period - period / 2)
    check("tempo of a %d BPM song is found within 1 BPM, beats within 1 frame at 30 fps" % bpm,
          abs(found_bpm - bpm) <= 1.0 and miss <= 1.0 / 30.0, "%.2f BPM, beat off by %.3f s" % (found_bpm, miss))
long_song = work / "long.wav"
song(long_song, 112.0, 0.5, 180.0)
started = time.perf_counter()
found = bounce.detect_beats(str(long_song))
seconds = time.perf_counter() - started
check("a 3-minute song is read in under 3 seconds", seconds < 3.0 and abs(found[0] - 112.0) <= 1.0,
      "%.2f s, %.2f BPM" % (seconds, found[0]))

# ---------------------------------------------------------------- the rig
scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0
rig = bpy.data.objects.new("BounceRig", bpy.data.armatures.new("BounceRig"))
scene.collection.objects.link(rig)
rig["gacha_game"] = "WUTHERING_WAVES"
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
edit = rig.data.edit_bones
layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
          ("hips", (0, 0, 0.95), (0, 0.1, 0.9), "torso"), ("chest", (0, 0, 1.1), (0, 0, 1.3), "torso"),
          ("head", (0, 0, 1.42), (0, 0, 1.6), "chest")]
for side, sign in ((".L", 1.0), (".R", -1.0)):
    layout += [("shoulder" + side, (0.02 * sign, 0, 1.32), (0.1 * sign, 0, 1.32), "chest")]
for name, head, tail, parent in layout:
    bone = edit.new(name)
    bone.head, bone.tail = head, tail
    bone.parent = edit[parent] if parent else None
bpy.ops.object.mode_set(mode="POSE")
bones = rig.pose.bones
for bone in bones:
    bone.rotation_mode = "QUATERNION"
# the user's own animation: torso keyed off to one side, chest posed but not keyed
bones["torso"].location = bounce._local_offset(bones["torso"], Vector((0.1, 0.0, 0.0)))
bones["torso"].keyframe_insert("location", frame=1)
bones["chest"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(10.0))
scene.frame_start, scene.frame_end = 1, 300


def snapshot(frames=(1, 37, 150, 299)):
    out = []
    for frame in frames:
        scene.frame_set(frame)
        out.append([bones[n].matrix.copy() for n in bounce.CONTROLS])
    return out


def same(a, b, tolerance=1e-5):
    return all(max(abs(x - y) for row_a, row_b in zip(ma, mb) for x, y in zip(row_a, row_b)) < tolerance
               for frame_a, frame_b in zip(a, b) for ma, mb in zip(frame_a, frame_b))


before = snapshot()
song(work / "track.wav", 120.0, 0.25, 12.0)
editor = scene.sequence_editor_create()
editor.strips.new_sound("track", str(work / "track.wav"), 1, 1)
scene.ky_bounce_follow = True
started = time.perf_counter()
result = bpy.ops.kyoushvi.make_bounce()
made_in = time.perf_counter() - started
strip = bounce.bounce_strip(rig)
check("Make Bounce: one click, the bounce is its own layer added on top (under 1 s for 10 s)",
      result == {"FINISHED"} and strip is not None and strip.blend_type == "COMBINE"
      and rig.animation_data.action_blend_type == "COMBINE" and made_in < 1.0, "%.2f s" % made_in)
check("the tempo comes from the song in the timeline", scene.ky_bounce_info.startswith("120."), scene.ky_bounce_info)

period = 30 * 60.0 / 120.0                  # 15 frames
beat0 = 1 + 0.25 * 30                       # the strip starts at frame 1, first beat 0.25 s in
heights, sides = [], []
for frame in range(30, 121):
    scene.frame_set(frame)
    heights.append((frame, bones["torso"].head.z))
    sides.append((frame, bones["torso"].head.x))
lows = [f for (f, z), (_f0, z0), (_f1, z1) in zip(heights[1:-1], heights[:-2], heights[2:]) if z <= z0 and z <= z1]
beats = [beat0 + k * period for k in range(20) if 30 <= beat0 + k * period <= 121]
off = [min(abs(f - b) for b in beats) for f in lows]
check("the body is lowest on the beat (within 1 frame)", lows and max(off) <= 1.0, (lows, [round(b, 1) for b in beats]))
at_beats = [dict(sides)[int(round(b))] - 0.1 for b in beats[:4]]
check("it sways one way on one beat and the other way on the next, around the user's own offset",
      all(a * b < 0 for a, b in zip(at_beats, at_beats[1:])), [round(v, 4) for v in at_beats])
kept = json.loads(rig["ky_bounce"])["kept_keys"]
scene.ky_bounce_strength = 0.0
check("Strength 0: the pose is exactly what it was before the bounce (the unkeyed chest pose was kept)",
      kept == 1 and same(before, snapshot()), kept)
scene.ky_bounce_strength = 2.0
scene.frame_set(int(round(beats[0])))
deep = 0.95 - bones["torso"].head.z
scene.ky_bounce_strength = 1.0
scene.frame_set(int(round(beats[0])))
normal = 0.95 - bones["torso"].head.z
check("Strength scales the bounce right away", abs(deep - 2.0 * normal) < 1e-4 and normal > 0.01,
      (round(normal, 4), round(deep, 4)))
scene.ky_bounce_follow = False
scene.ky_bounce_bpm = 100.0
scene.ky_bounce_style = "HYPE"
bpy.ops.kyoushvi.make_bounce()
check("Make Bounce again replaces the layer; without a song the BPM field is used",
      len([t for t in rig.animation_data.nla_tracks if t.name == bounce.TRACK]) == 1
      and scene.ky_bounce_info.startswith("100.0"), scene.ky_bounce_info)
result = bpy.ops.kyoushvi.clear_bounce()
check("Clear removes the layer and its action, and gives the rig its own mode back",
      result == {"FINISHED"} and bounce.bounce_strip(rig) is None and rig.animation_data.action_blend_type == "REPLACE"
      and not any(a.name.startswith("Animate Bounce") for a in bpy.data.actions) and same(before, snapshot()))

# ---------------------------------------------------------------- variations (second reference video)
def head_roll():
    head = bones["head"]
    side = head.matrix.to_3x3() @ head.bone.matrix_local.to_3x3().inverted() @ Vector((1.0, 0.0, 0.0))
    return math.degrees(math.atan2(-side.z, side.x))


def head_turn():
    head = bones["head"]
    return math.degrees((head.matrix.to_3x3() @ head.bone.matrix_local.to_3x3().inverted()).to_quaternion().angle)


def on_beats(style, flip=False):
    """Head roll, head turn, torso side offset and dip, sampled just after beats 2-5 (120 BPM, 30 fps)."""
    scene.ky_bounce_style, scene.ky_bounce_flip, scene.ky_bounce_strength = style, flip, 1.0
    scene.ky_bounce_follow, scene.ky_bounce_bpm = False, 120.0
    bpy.ops.kyoushvi.make_bounce()
    rows = []
    for beat in range(2, 6):
        scene.frame_set(1 + beat * 15 + 2)   # the head follows the beat a little later
        rows.append((head_roll(), head_turn(), bones["torso"].head.x - 0.1, 0.95 - bones["torso"].head.z))
    bpy.ops.kyoushvi.clear_bounce()
    return rows


bop, flipped, groove = on_beats("BOP"), on_beats("BOP", flip=True), on_beats("GROOVE")
sway, nod = on_beats("SWAY"), on_beats("NOD")
check("Bop: on every beat the head tilts to the same side, clearly",
      all(r[0] > 6.0 for r in bop) or all(r[0] < -6.0 for r in bop), [round(r[0], 1) for r in bop])
check("Bop Flip: the tilt goes to the other side", all(a[0] * b[0] < 0 for a, b in zip(bop, flipped)),
      [round(r[0], 1) for r in flipped])
check("Groove still alternates its tilt beat by beat", all(a[0] * b[0] < 0 for a, b in zip(groove, groove[1:])),
      [round(r[0], 1) for r in groove])
check("Sway: sways further than Groove with a smaller dip",
      max(abs(r[2]) for r in sway) > max(abs(r[2]) for r in groove) and max(r[3] for r in sway) < max(r[3] for r in groove),
      ([round(r[2], 4) for r in sway], [round(r[3], 4) for r in sway]))
check("Nod: the head nods on the beat while the body hardly dips",
      min(r[1] for r in nod) >= 5.0 and max(r[3] for r in nod) < 0.01,
      ([round(r[1], 1) for r in nod], [round(r[3], 4) for r in nod]))

failed = [name for name, ok in RESULTS if not ok]
print("F2.7 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
