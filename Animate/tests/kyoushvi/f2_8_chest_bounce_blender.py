# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.8 Chest Bounce: the chest bounces after the body like a mass on a soft spring (it lags, bounces back two or
three times and settles) after walk / idle, and on every beat as part of Beat Bounce (R2: fixed lag after every
dip, Strength and Clear of the bounce apply to it). R3 (17 Nov 2026): the chest is shifted, not only turned,
and Strength 3 moves it two to three times as far as Strength 1.

Spec: docs/kyoushvi/specs/F2.8.md. Synthetic rigs only.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/f2_8_chest_bounce_blender.py
"""
import json
import math
import sys
from pathlib import Path

import addon_utils
import bpy
from mathutils import Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import bounce, chest_bounce  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 30, 1.0


def make_rig(name, chest_names):
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
              ("DEF-spine.003", (0, 0, 1.1), (0, 0, 1.3), "torso"), ("head", (0, 0, 1.42), (0, 0, 1.55), "DEF-spine.003")]
    for side, sign in ((".L", 1.0), (".R", -1.0)):
        layout += [("foot_ik" + side, (0.09 * sign, 0.05, 0.1), (0.09 * sign, -0.08, 0.02), "root"),
                   (chest_names[side], (0.08 * sign, -0.08, 1.22), (0.09 * sign, -0.15, 1.20), "DEF-spine.003")]
    for bone_name, head, tail, parent in layout:
        bone = edit.new(bone_name)
        bone.head, bone.tail = head, tail
        bone.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="POSE")
    return rig


rig = make_rig("ChestRig", {".L": "breast.L", ".R": "breast.R"})
bones = rig.pose.bones
check("the breast controls are found", [b.name for b in chest_bounce.chest_bones(rig)] == ["breast.L", "breast.R"])


def shift_cm(bone):
    """How far a chest control is moved from its unposed place, in rig space (cm)."""
    base = bone.parent.matrix @ chest_bounce._rest_offset(bone)
    return (base.to_3x3() @ bone.matrix_basis.translation) * 100.0


def crossings(values, level=0.02):
    """How many times `values` change side, ignoring wobbles smaller than `level`."""
    signs = [1 if v > level else -1 for v in values if abs(v) > level]
    return sum(1 for a, b in zip(signs, signs[1:]) if a != b)


limit_one = chest_bounce.limit_for(rig, 1.0) * 100.0
# the body bobs for two seconds, then stands still for two
for frame in range(1, 121):
    bones["torso"].location = (0.0, 0.0, -0.03 * math.sin(2 * math.pi * frame / 15.0) if frame <= 60 else 0.0)
    bones["torso"].keyframe_insert("location", frame=frame)
facts = chest_bounce.bake(scene, rig, 1, 120)
shifts = []
for frame in range(1, 121):
    scene.frame_set(frame)
    shifts.append(shift_cm(bones["breast.L"]))
sizes = [s.length for s in shifts]
check("the chest moves while the body bobs, mostly up and down, never past the limit (2.4 % of the hip height)",
      facts and 0.5 < max(sizes[:60]) <= limit_one + 1e-4 and abs(facts["peak"] - max(sizes)) < 0.02
      and max(abs(s.z) for s in shifts) > 2.0 * max(abs(s.x) for s in shifts),
      (round(max(sizes[:60]), 2), round(limit_one, 2), facts and round(facts["peak"], 2)))
after_stop = [s.z for s in shifts[60:100]]
check("when the body stops, the chest bounces on two or three times, each smaller, then settles",
      crossings(after_stop) >= 3 and max(sizes[105:]) < 0.15 * max(sizes[:60]),
      (crossings(after_stop), [round(v, 2) for v in after_stop[::3]], round(max(sizes[105:]), 3)))


def side_z(bone, frames, late=0.0):
    out = []
    for frame in frames:
        scene.frame_set(int(math.floor(frame + late)), subframe=(frame + late) % 1.0)
        out.append(shift_cm(bone).z)
    return out


# Q-13 detune (replaces "both sides move alike"): the right side is the left side about 0.75 frame later
left_z = side_z(bones["breast.L"], range(10, 60))
misfit = {late: sum((a - b) ** 2 for a, b in zip(left_z, side_z(bones["breast.R"], range(10, 60), late)))
          for late in (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5)}
best = min(misfit, key=misfit.get)
check("both sides move alike, the right side 0.5-1 frame after the left (detune)",
      0.5 <= best <= 1.0 and misfit[best] < 0.01 * sum(v * v for v in left_z),
      (best, {k: round(v, 4) for k, v in misfit.items()}))
keys = {c.data_path + str(c.array_index): len(c.keyframe_points) for c in action_fcurves(rig) if "breast" in c.data_path}
check("the result is ordinary keyframes on the chest controls only (place and turn)",
      len(keys) == 2 * 7 and min(keys.values()) == 120, keys)
peak_one = facts["peak"]


def chest_motion(target, frames):
    """(largest shift, largest change from one frame to the next, largest turn in degrees) of the first chest
    control; shifts in cm."""
    bone = chest_bounce.chest_bones(target)[0]
    previous, peak, step, turn = None, 0.0, 0.0, 0.0
    for frame in frames:
        scene.frame_set(frame)
        now = shift_cm(bone)
        peak = max(peak, now.length)
        turn = max(turn, math.degrees(bone.matrix_basis.to_quaternion().angle))
        if previous is not None:
            step = max(step, (now - previous).length)
        previous = now
    return round(peak, 3), round(step, 3), round(turn, 2)


facts = chest_bounce.bake(scene, rig, 1, 120, strength=3.0)
strong = chest_motion(rig, range(1, 121))
check("Strength 3 moves the chest about two to three times as far, within its own larger limit; baking again "
      "replaces the keys",
      2.0 * peak_one < facts["peak"] <= chest_bounce.limit_for(rig, 3.0) * 100.0 + 1e-4
      and all(len(c.keyframe_points) == 120 for c in action_fcurves(rig) if "breast" in c.data_path),
      (round(peak_one, 2), round(facts["peak"], 2), strong))
check("the limit is eased into, not a hard stop",
      chest_bounce.soft_limit(0.5, 1.0, 2.0) == 0.5 and 1.9 < chest_bounce.soft_limit(5.0, 1.0, 2.0) < 2.0
      and abs(chest_bounce.soft_limit(1.001, 1.0, 2.0) - 1.001) < 1e-5)
check("Strength 0 does nothing", chest_bounce.bake(scene, rig, 1, 120, strength=0.0) is None)
removed = chest_bounce.clear(rig)
check("Clear removes the chest keys", removed == 2 * 7 * 120 and bones["breast.L"].rotation_quaternion.angle < 1e-6
      and bones["breast.L"].location.length < 1e-9, removed)
rig.animation_data_clear()   # synthetic rig without drivers: safe here

# hooks: walk, bounce
bpy.context.view_layer.objects.active = rig
scene.frame_set(1)
scene.ky_walk_body = "FEMALE"
scene.ky_chest_bounce = True
bpy.ops.kyoushvi.make_walk_cycle()
chest_keys = sum(len(c.keyframe_points) for c in action_fcurves(rig) if "breast" in c.data_path)
check("Make Walk Cycle adds the chest bounce when the toggle is on", chest_keys > 0, chest_keys)
bpy.ops.kyoushvi.clear_walk()
check("Clear (walk) removes it again",
      sum(len(c.keyframe_points) for c in action_fcurves(rig) if "breast" in c.data_path) == 0)
scene.ky_walk_body = "MALE"
bpy.ops.kyoushvi.make_walk_cycle()
check("the Male walk gets no chest bounce",
      sum(len(c.keyframe_points) for c in action_fcurves(rig) if "breast" in c.data_path) == 0)
bpy.ops.kyoushvi.clear_walk()
scene.ky_walk_body = "FEMALE"
scene.ky_chest_bounce = False
bpy.ops.kyoushvi.make_walk_cycle()
check("with the toggle off nothing is added",
      sum(len(c.keyframe_points) for c in action_fcurves(rig) if "breast" in c.data_path) == 0)
bpy.ops.kyoushvi.clear_walk()
scene.ky_chest_bounce = True

# Strength 3 hardly differed from 1 (Kyoushvi, 17 Nov 2026), and fast walks once made the chest jump in a frame
walks = {}
for fps in (30, 60):
    scene.render.fps = fps
    for style in ("HAPPY", "CUTE"):
        scene.ky_walk_style = style
        for strength in (1.0, 3.0):
            scene.ky_chest_bounce_strength = strength
            scene.frame_set(1)
            bpy.ops.kyoushvi.make_walk_cycle()
            walks[(style, fps, strength)] = chest_motion(rig, range(int(rig["ky_walk_start"]), int(rig["ky_walk_end"]) + 1))
            bpy.ops.kyoushvi.clear_walk()
scene.render.fps, scene.ky_walk_style, scene.ky_chest_bounce_strength = 30, "CASUAL", 1.0
limits = {s: chest_bounce.limit_for(rig, s) * 100.0 for s in (1.0, 3.0)}
# Clipped at the limit frame by frame, a strong walk flipped the chest 7 cm in two frames: the limit now turns the
# whole bounce down evenly, so Strength 3 is the same motion as Strength 1, only bigger (as fast for its size).
check("Female Happy / Cute at 30 and 60 fps: the chest moves, Strength 3 at least 1.8 times as far as 1, within "
      "the limits, and the same motion only bigger (it does not snap where it reaches the limit)",
      all(walks[(st, f, 1.0)][0] > 0.5 and walks[(st, f, 3.0)][0] >= 1.8 * walks[(st, f, 1.0)][0]
          and walks[(st, f, s)][0] <= limits[s] + 1e-3
          and walks[(st, f, 3.0)][1] / walks[(st, f, 3.0)][0] <= 1.15 * walks[(st, f, 1.0)][1] / walks[(st, f, 1.0)][0]
          for st in ("HAPPY", "CUTE") for f in (30, 60) for s in (1.0, 3.0)),
      {"%s %d S%g" % k: v for k, v in walks.items()})

pmx = make_rig("PmxRig", {".L": "胸上2.L", ".R": "胸上2.R"})
check("PMX models: the MMD chest bones under the spine are used",
      [b.name for b in chest_bounce.chest_bones(pmx)] == ["胸上2.L", "胸上2.R"])


# ---------------------------------------------------------------- Beat Bounce: the chest is part of the bounce (R2)
def drop(bone):
    """How far (cm) the chest control is moved down (negative: up), in any rotation mode."""
    return -shift_cm(bone).z


def chest_keys_in_own_action(target):
    return sum(len(c.keyframe_points) for c in action_fcurves(target) if "breast" in c.data_path or "胸" in c.data_path)


def layer_chest_curves(target):
    strip = bounce.bounce_strip(target)
    if strip is None or strip.action is None:
        return []
    return [c for layer in strip.action.layers for s in layer.strips for bag in s.channelbags for c in bag.fcurves
            if "breast" in c.data_path or "胸" in c.data_path]


def make_bounce(target, bpm=120.0, style="GROOVE", strength=1.0, chest=1.0, on=True):
    bpy.context.view_layer.objects.active = target
    scene.ky_bounce_style, scene.ky_bounce_flip, scene.ky_bounce_strength = style, False, strength
    scene.ky_bounce_follow, scene.ky_bounce_bpm, scene.ky_bounce_half = False, bpm, False
    scene.ky_chest_bounce, scene.ky_chest_bounce_strength = on, chest
    return bpy.ops.kyoushvi.make_bounce()


def chest_sizes(target, frames=range(30, 76)):
    """(largest drop, largest shift in any direction), cm, over whole frames."""
    bone = chest_bounce.chest_bones(target)[0]
    down = size = 0.0
    for frame in frames:
        scene.frame_set(frame)
        down = max(down, drop(bone))
        size = max(size, shift_cm(bone).length)
    return down, size


def per_beat(target, bpm, sub=10):
    """Per beat (beats 2-7, the first on frame 1): (torso lowest, chest lowest) on sub-frames, then on whole frames."""
    period = 30 * 60.0 / bpm
    beats = [1 + k * period for k in range(2, 8)]
    bone = chest_bounce.chest_bones(target)[0]
    rows = []
    for i in range(int((beats[0] - period / 2) * sub), int((beats[-1] + period / 2) * sub) + 1):
        frame = i / sub
        scene.frame_set(int(math.floor(frame)), subframe=frame - math.floor(frame))
        rows.append((frame, target.pose.bones["torso"].head.z, drop(bone)))
    found = []
    for b in beats:
        part = [r for r in rows if b - 0.4 * period <= r[0] <= b + 0.6 * period]
        whole = [r for r in part if abs(r[0] - round(r[0])) < 1e-6]
        found.append((min(part, key=lambda r: r[1])[0], max(part, key=lambda r: r[2])[0],
                      min(whole, key=lambda r: r[1])[0], max(whole, key=lambda r: r[2])[0]))
    return found, rows, beats, period


def snapshot(target, frames=(1, 23, 47, 61, 100)):
    out = []
    for frame in frames:
        scene.frame_set(frame)
        out.append([b.matrix.copy() for b in target.pose.bones])
    return out


def same(a, b, tolerance=1e-5):
    return all(max(abs(x - y) for row_a, row_b in zip(ma, mb) for x, y in zip(row_a, row_b)) < tolerance
               for frame_a, frame_b in zip(a, b) for ma, mb in zip(frame_a, frame_b))


scene.frame_start, scene.frame_end = 1, 150
before = snapshot(rig)
sub_offsets, sub_spreads, whole_spreads, whole_offsets = [], [], [], []
for bpm in (120.0, 126.0, 128.0):
    make_bounce(rig, bpm)
    found, rows, beats, period = per_beat(rig, bpm)
    offsets = [chest - torso for torso, chest, _wt, _wc in found]
    sub_offsets += offsets
    sub_spreads.append(max(offsets) - min(offsets))
    whole = [chest - torso for _t, _c, torso, chest in found]
    whole_offsets += whole
    whole_spreads.append(max(whole) - min(whole))
    if bpm == 120.0:
        one_beat = [r[2] for r in rows if beats[2] <= r[0] < beats[3]]
        lowest, highest = max(one_beat), min(one_beat)
check("Make Bounce puts the chest bounce into the bounce layer, not into the rig's own action",
      chest_keys_in_own_action(rig) == 0 and len(layer_chest_curves(rig)) == 14, len(layer_chest_curves(rig)))
check("on every beat the chest is lowest the same 1-5 frames after the body's lowest point (120/126/128 BPM: a "
      "spring, so the lag depends a little on the tempo, never on the beat)",
      all(1.0 <= o <= 5.0 for o in sub_offsets) and max(sub_spreads) <= 0.25,
      ([round(o, 1) for o in sub_offsets], [round(s, 2) for s in sub_spreads]))
check("on whole frames the offset spreads by at most 1 frame at each tempo",
      max(whole_spreads) <= 1 and all(1 <= o <= 5 for o in whole_offsets), (whole_offsets, whole_spreads))
check("after each dip the chest bounces back up past where it rests (a bounce, not just a dip)",
      highest < -0.3 * lowest and crossings(one_beat, 0.05 * lowest) >= 2,
      (round(lowest, 2), round(highest, 2), crossings(one_beat, 0.05 * lowest)))


def seen_peak(target, around=1 + 3 * 15, sub=20):
    """Largest shift of the first chest control on sub-frames over one beat (cm)."""
    bone = chest_bounce.chest_bones(target)[0]
    peak = 0.0
    for i in range(int((around - 2) * sub), int((around + 13) * sub)):
        frame = i / sub
        scene.frame_set(int(math.floor(frame)), subframe=frame - math.floor(frame))
        peak = max(peak, shift_cm(bone).length)
    return peak


bpy.context.view_layer.objects.active = rig
style = dict(bounce.STYLES["GROOVE"], side=1.0)
facts = bounce.make_bounce(scene, rig, 1, 150, 15.0, 1.0, style, 1.0, False, 1.0)
seen = seen_peak(rig)
check("at the defaults (Groove, Strength 1, Chest Strength 1) the chest is seen to move about 1-2 cm, and the "
      "report gives that seen size",
      0.8 <= seen <= 2.3 and abs(facts["chest_peak"] - seen) < 0.1, (round(seen, 2), facts["chest_peak"]))
make_bounce(rig, 120.0)
normal = chest_sizes(rig)[0]
scene.ky_bounce_strength = 0.0
check("bounce Strength 0: no chest motion, the pose is exactly what it was before",
      chest_sizes(rig)[1] < 1e-6 and same(before, snapshot(rig)), round(chest_sizes(rig)[1], 6))
scene.ky_bounce_strength = 2.0
deep = chest_sizes(rig)
scene.ky_bounce_strength = 0.5
half_size = chest_sizes(rig)[0]
scene.ky_bounce_strength = 0.25
quarter = chest_sizes(rig)[0]
peak_frame = max(range(30, 76), key=lambda f: (scene.frame_set(f), drop(chest_bounce.chest_bones(rig)[0]))[1])
scene.frame_set(peak_frame)
scene.ky_bounce_strength = 2.0           # into the eased part: the keys really change, not only the influence
bpy.context.view_layer.update()          # no frame change: the new keys must be used right away
live = drop(chest_bounce.chest_bones(rig)[0])
scene.frame_set(peak_frame)
check("bounce Strength scales the chest right away: in proportion while small, within the limit when big",
      abs(half_size - 2.0 * quarter) < 0.03 * half_size and normal < deep[0]
      and deep[1] <= chest_bounce.limit_for(rig, 2.0) * 100.0 + 1e-3
      and normal > half_size > 0.45 * normal and abs(live - drop(chest_bounce.chest_bones(rig)[0])) < 1e-4,
      (round(quarter, 2), round(half_size, 2), round(normal, 2), round(deep[0], 2), round(deep[1], 2), round(live, 2)))
make_bounce(rig, 120.0, chest=0.25)
small = chest_sizes(rig)[0]
make_bounce(rig, 120.0, chest=0.5)
medium = chest_sizes(rig)[0]
make_bounce(rig, 120.0, chest=3.0)
big = chest_sizes(rig)
check("Chest Strength scales the bounce (in proportion while small); Strength 3 moves it at least twice as far "
      "as 1 (it was 1.2 times), within its limit",
      abs(medium - 2.0 * small) < 0.03 * medium and big[0] >= 2.0 * normal
      and big[1] <= chest_bounce.limit_for(rig, 3.0) * 100.0 + 1e-3,
      (round(small, 2), round(medium, 2), round(normal, 2), round(big[0], 2), round(big[1], 2)))
make_bounce(rig, 120.0, style="CHILL")
chill = chest_sizes(rig)[0]
make_bounce(rig, 120.0, style="HYPE", strength=2.0, chest=3.0)
check("the style's energy sets the size (Chill < Groove), never past the limit",
      chill < 0.6 * normal and chest_sizes(rig)[1] <= chest_bounce.limit_for(rig, 6.0) * 100.0 + 1e-3,
      (round(chill, 2), round(chest_sizes(rig)[1], 2)))
make_bounce(rig, 120.0, on=False)
check("with Chest Bounce off the bounce leaves the chest alone",
      not layer_chest_curves(rig) and chest_sizes(rig)[1] < 1e-6 and chest_keys_in_own_action(rig) == 0)
make_bounce(rig, 120.0)
bpy.ops.kyoushvi.clear_bounce()
check("Clear (bounce) leaves no chest keys and the rig exactly as before",
      chest_keys_in_own_action(rig) == 0 and bounce.bounce_strip(rig) is None
      and not any(a.name.startswith("Animate Bounce") for a in bpy.data.actions) and same(before, snapshot(rig)))

make_bounce(rig, 120.0)
poll = bpy.ops.kyoushvi.clear_chest.poll()
result = bpy.ops.kyoushvi.clear_chest()
scene.frame_set(1 + 3 * 15)              # on a beat
dip = 0.95 - rig.pose.bones["torso"].head.z
check("Clear Chest takes the chest out of the bounce; the body keeps bouncing",
      poll and result == {"FINISHED"} and not layer_chest_curves(rig) and chest_sizes(rig)[1] < 1e-6
      and bounce.bounce_strip(rig) is not None and dip > 0.005, round(dip, 4))
make_bounce(rig, 120.0)
facts = chest_bounce.bake(scene, rig, 1, 150)
track = rig.animation_data.nla_tracks.get(bounce.TRACK)
check("Bake Chest over a bounce that already bounces the chest leaves the bounce out (no double bounce)",
      facts["peak"] < 0.05 and not track.mute and abs(chest_sizes(rig)[0] - normal) < 0.05,
      (round(facts["peak"], 3), track.mute))
chest_bounce.clear(rig)
bpy.ops.kyoushvi.clear_bounce()


# a bounce made before R2 baked the spring into the rig's own action: Clear and Make Bounce still remove it
def fake_old_bounce(target):
    make_bounce(target, 120.0, on=False)
    chest_bounce.bake(scene, target, 1, 150)
    for bone in chest_bounce.chest_bones(target):
        bone["ky_chest"] = True            # the tag before R2 (no frame ranges)
    record = json.loads(target["ky_bounce"])
    del record["chest"]
    target["ky_bounce"] = json.dumps(record)
    return chest_keys_in_own_action(target)


spring_keys = fake_old_bounce(rig)
bpy.ops.kyoushvi.clear_bounce()
check("Clear (bounce) on an older bounce still removes its baked chest keys",
      spring_keys > 0 and chest_keys_in_own_action(rig) == 0, spring_keys)
spring_keys = fake_old_bounce(rig)
make_bounce(rig, 120.0)
check("Make Bounce again on an older bounce removes its baked chest keys too (no old spring under the new bounce)",
      spring_keys > 0 and chest_keys_in_own_action(rig) == 0 and len(layer_chest_curves(rig)) == 14, spring_keys)
bpy.ops.kyoushvi.clear_bounce()
check("... and Clear then gives the rig back exactly", same(before, snapshot(rig)))

# a bounce made before the chest became a spring (17 Nov 2026): Strength changes keep its chest keys as they are
make_bounce(rig, 120.0)
record = json.loads(rig["ky_bounce"])
record["swing"] = {"fps": 30.0, "beat": 1.0, "period": 15.0, "first": 1.0, "last": 150.0, "down": 0.2, "sides": [0.0, 0.0]}
rig["ky_bounce"] = json.dumps(record)
keys_before = [tuple(p.co) for c in layer_chest_curves(rig) for p in c.keyframe_points]
scene.ky_bounce_strength = 1.5
check("an older bounce's chest keys stay when Strength changes (nothing breaks)",
      keys_before == [tuple(p.co) for c in layer_chest_curves(rig) for p in c.keyframe_points])
scene.ky_bounce_strength = 1.0
bpy.ops.kyoushvi.clear_bounce()

# one rule for Bake Chest (and Walk, Idle, Magic): the spring follows the rig's own animation only, a bounce is
# always left out, with or without its own chest bounce
bob = make_rig("BobRig", {".L": "breast.L", ".R": "breast.R"})
for frame in range(1, 151):
    bob.pose.bones["torso"].location = (0.0, 0.0, -0.03 * math.sin(2 * math.pi * frame / 15.0) if frame <= 60 else 0.0)
    bob.pose.bones["torso"].keyframe_insert("location", frame=frame)


def chest_key_values(target):
    return sorted((c.data_path, c.array_index, tuple(round(v, 6) for p in c.keyframe_points for v in p.co))
                  for c in action_fcurves(target) if "breast" in c.data_path)


chest_bounce.bake(scene, bob, 1, 150, tail=True)      # as the Make Chest button does (scene frames 1-150)
alone = chest_key_values(bob)
chest_bounce.clear(bob)
results = {}
for on in (False, True):
    make_bounce(bob, 120.0, on=on)
    bpy.context.view_layer.objects.active = bob
    result = bpy.ops.kyoushvi.bake_chest()
    track = bob.animation_data.nla_tracks.get(bounce.TRACK)
    results[on] = (result, chest_key_values(bob) == alone, track.mute, bool(layer_chest_curves(bob)))
    chest_bounce.clear(bob)
    bpy.ops.kyoushvi.clear_bounce()
check("Bake Chest over a bounce gives the same keys as without it, chest bounce in the bounce or not",
      results[False] == ({"FINISHED"}, True, False, False) and results[True] == ({"FINISHED"}, True, False, True)
      and alone, results)

# Bake Chest and Clear Chest touch only the frames they baked: the user's own chest keys elsewhere stay
breast = bob.pose.bones["breast.L"]
breast.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(8.0))
breast.keyframe_insert("rotation_quaternion", frame=200)
breast.keyframe_insert("rotation_quaternion", frame=50)
chest_bounce.bake(scene, bob, 1, 150)
frames = [round(p.co.x) for c in action_fcurves(bob) if c.data_path == breast.path_from_id("rotation_quaternion")
          for p in c.keyframe_points]
kept_after_bake = frames.count(200) == 4 and frames.count(50) == 4 and len(frames) == 4 * 151
chest_bounce.bake(scene, bob, 101, 180)           # a second range, overlapping the first
chest_bounce.clear_range(bob, 1, 30)               # e.g. Clear (walk) over part of it
frames = [round(p.co.x) for c in action_fcurves(bob) if c.data_path == breast.path_from_id("rotation_quaternion")
          for p in c.keyframe_points]
kept_after_range = frames.count(200) == 4 and min(frames) == 31 and len(frames) == 4 * (150 + 1)
removed = chest_bounce.clear(bob)
frames = [round(p.co.x) for c in action_fcurves(bob) if c.data_path == breast.path_from_id("rotation_quaternion")
          for p in c.keyframe_points]
locations = [p for c in action_fcurves(bob) if c.data_path == breast.path_from_id("location") for p in c.keyframe_points]
back = [round(math.degrees(Quaternion([c.evaluate(50.0) for c in sorted(
    (c for c in action_fcurves(bob) if c.data_path == breast.path_from_id("rotation_quaternion")),
    key=lambda c: c.array_index)]).angle), 3)]
check("Bake Chest replaces only its range; Clear removes only the baked frames and gives back the user's key on "
      "frame 50 it covered (Q-13, key ledger); the user's own key on frame 200 stays",
      kept_after_bake and kept_after_range and sorted(frames) == [50] * 4 + [200] * 4 and back == [8.0]
      and not locations and "ky_chest" not in breast,
      (kept_after_bake, kept_after_range, removed, sorted(set(frames))[:5], back, len(locations)))

euler = make_rig("EulerRig", {".L": "breast.L", ".R": "breast.R"})
for bone in chest_bounce.chest_bones(euler):
    bone.rotation_mode = "YXZ"           # the Endfield chest controls
euler_before = snapshot(euler)
make_bounce(euler, 120.0)
found = per_beat(euler, 120.0)[0]
check("Euler chest controls (Endfield) bounce the same, and keep their rotation mode",
      abs(chest_sizes(euler)[0] - normal) < 0.02 * normal and all(abs(c - t - sub_offsets[0]) < 0.15 for t, c, _a, _b in found)
      and [b.rotation_mode for b in chest_bounce.chest_bones(euler)] == ["YXZ", "YXZ"], round(chest_sizes(euler)[0], 2))
hand = euler.pose.bones["breast.R"]
hand.rotation_euler = (math.radians(6.0), 0.0, 0.0)
hand.keyframe_insert("rotation_euler", frame=200)      # the user's own key, outside the range Bake Chest uses
hand.rotation_euler = (0.0, 0.0, 0.0)
facts = chest_bounce.bake(scene, euler, 1, 150)
check("Bake Chest keeps an Euler control Euler, so the bounce's chest keeps working",
      [b.rotation_mode for b in chest_bounce.chest_bones(euler)] == ["YXZ", "YXZ"]
      and abs(chest_sizes(euler)[0] - normal) < 0.05 and chest_keys_in_own_action(euler) > 0,
      (round(chest_sizes(euler)[0], 2), [c.data_path for c in action_fcurves(euler) if "breast" in c.data_path][:1]))
chest_bounce.clear(euler)
hand_frames = [round(p.co.x) for c in action_fcurves(euler) if "breast" in c.data_path for p in c.keyframe_points]
hand.keyframe_delete("rotation_euler", frame=200)
hand.rotation_euler = (0.0, 0.0, 0.0)
check("Clear Chest removes both the baked Euler keys and the bounce's chest; the user's own Euler key stays",
      hand_frames == [200] * 3 and chest_keys_in_own_action(euler) == 0 and not layer_chest_curves(euler)
      and chest_sizes(euler)[1] < 1e-6, hand_frames[:6])
bpy.ops.kyoushvi.clear_bounce()
check("... and Clear gives them back exactly", same(euler_before, snapshot(euler)) and not layer_chest_curves(euler))
make_bounce(pmx, 120.0)
check("PMX chest bones bounce on the beat too", chest_sizes(pmx)[0] > 0.3, round(chest_sizes(pmx)[0], 2))
bpy.ops.kyoushvi.clear_bounce()

# Make Chest on a short jump keyed on the rig object (Kyoushvi, 17 Nov 2026: frames 1-15 in Object Mode, the chest
# did not move, and a jump landing on the last frame froze the chest there)
jump = make_rig("JumpRig", {".L": "breast.L", ".R": "breast.R"})
bpy.ops.object.mode_set(mode="OBJECT")
for frame, up in ((1, 0.0), (5, 0.35), (15, 0.0)):
    jump.location = (0.0, 0.0, up)
    jump.keyframe_insert("location", frame=frame)
own = jump.pose.bones["breast.L"]
own.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(5.0))
own.keyframe_insert("rotation_quaternion", frame=40)       # the user's own chest key after the jump
own.rotation_quaternion = Quaternion()
scene.frame_start, scene.frame_end = 1, 15
if hasattr(scene, "ky_character"):
    scene.ky_character = jump
bpy.context.view_layer.objects.active = jump
result = bpy.ops.kyoushvi.bake_chest()
lifts = []
for frame in range(1, 41):
    scene.frame_set(frame)
    lifts.append(shift_cm(own).z)
location_keys = sorted({round(p.co.x) for c in action_fcurves(jump) if c.data_path == own.path_from_id("location")
                        for p in c.keyframe_points})
after_landing = lifts[15:39]
peaks = []
for i in range(1, len(after_landing) - 1):
    if abs(after_landing[i]) >= abs(after_landing[i - 1]) and abs(after_landing[i]) >= abs(after_landing[i + 1]) \
            and abs(after_landing[i]) > 0.02:
        peaks.append(abs(after_landing[i]))
check("Make Chest follows the rig object's own movement (a jump keyed in Object Mode)",
      result == {"FINISHED"} and max(abs(v) for v in lifts[:15]) > 0.5, round(max(abs(v) for v in lifts[:15]), 2))
check("it goes on after the scene's last frame until the chest is at rest, stopping before the user's own key",
      location_keys and location_keys[-1] == 39 and abs(lifts[38]) < 1e-3
      and [round(p.co.x) for c in action_fcurves(jump) if c.data_path == own.path_from_id("rotation_quaternion")
           for p in c.keyframe_points].count(40) == 4,
      (location_keys[-3:], round(lifts[38], 4)))
check("after landing each bounce is smaller than the one before (a spring, even where the limit eases it)",
      len(peaks) >= 3 and all(b < a for a, b in zip(peaks, peaks[1:])), [round(p, 2) for p in peaks])
check("the panel's range stays the scene's frames; the frames after it are kept apart",
      chest_bounce._baked_ranges(own) == [[1.0, 15.0]] and chest_bounce._tails(own) == [[15.0, 39.0]],
      (chest_bounce._baked_ranges(own), chest_bounce._tails(own)))
chest_bounce.clear_range(jump, 1, 15)
left = [p for c in action_fcurves(jump) if c.data_path == own.path_from_id("location") for p in c.keyframe_points]
check("clearing the range clears the frames after it too; the user's own key stays",
      not left and not chest_bounce._tails(own)
      and [round(p.co.x) for c in action_fcurves(jump) if c.data_path == own.path_from_id("rotation_quaternion")
           for p in c.keyframe_points] == [40] * 4, len(left))

failed = [name for name, ok in RESULTS if not ok]
print("F2.8 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
