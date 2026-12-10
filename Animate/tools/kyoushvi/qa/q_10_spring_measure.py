# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-10 spring solver v2: the numbers its acceptance check is made of (ROADMAP-10 Q-10; audit SECONDARY-01, -03,
-06, -12, -V3). Runs inside Blender on a synthetic character; reads only the evaluated pose after the real Make Spring
button, so the same code measures the old solver (before) and the new one (after).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_10_spring_measure.py \
        -- --out q10.json [--quick]

The character is the invariants harness's Hero (Rigify rig, a 33 cm hair strand behind the head, a skirt) with more
strands on the head bone: two bangs (8 cm, in front of the face), two side locks (18 cm), a long back strand (48 cm),
an ahoge (6 cm, pointing up), a 20 cm lock (jump test) and a 25 cm lock (step test). The deviation of a bone is the
angle between its direction with the spring and without it (the same frames before Make Spring).

measure_all(work, quick=False) -> {scenario: numbers}; each scenario function takes the work folder and returns a dict.
"""
import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

ROOT = Path(__file__).resolve().parents[3]
for entry in (ROOT, ROOT / "tools" / "kyoushvi"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from qa import invariants, metrics  # noqa: E402

HEAD = "DEF-spine.006"
CLAMP_DEG = 49.9      # at the clamp: the 50 degree limit the old solver pinned bones at (audit SECONDARY-01)
# name: (start offset from the head bone's tail (x, y, z), step per bone, bones)
STRANDS = {
    "bang.L": ((0.03, -0.095, -0.05), (0.0, -0.012, -0.04), 2),
    "bang.R": ((-0.03, -0.095, -0.05), (0.0, -0.012, -0.04), 2),
    "side.L": ((0.085, -0.02, -0.07), (0.006, 0.0, -0.06), 3),
    "side.R": ((-0.085, -0.02, -0.07), (-0.006, 0.0, -0.06), 3),
    "back_long": ((0.0, 0.095, -0.06), (0.0, 0.012, -0.08), 6),
    "ahoge": ((0.0, -0.01, 0.005), (0.0, -0.008, 0.03), 2),
    "lock20": ((-0.05, 0.085, -0.03), (0.0, 0.01, -0.05), 4),
    "lock25": ((0.05, 0.085, -0.03), (0.0, 0.008, -0.05), 5),
}
SECONDS = 6.0


def _names(prefix, count):
    return ["%s.%03d" % (prefix, index + 1) for index in range(count)]


def strand_bones(prefix):
    if prefix == "hair":
        return _names("hair", 4)
    return _names(prefix, STRANDS[prefix][2])


def all_strands():
    return ["hair"] + list(STRANDS)


def _add_strands(rig, extra=0):
    """Add the strands above (and `extra` more 6-bone chains around the back of the head, for the cost test)."""
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    head = edit[HEAD]
    top = head.tail.copy()
    made = []
    plan = [(prefix, Vector(start), Vector(step), count) for prefix, (start, step, count) in STRANDS.items()]
    for index in range(extra):
        angle = math.pi * (0.15 + 0.7 * index / max(extra - 1, 1))
        start = Vector((0.09 * math.cos(angle), 0.09 * math.sin(angle), -0.04 - 0.02 * (index % 3)))
        plan.append(("extra%02d" % index, start, Vector((0.01 * math.cos(angle), 0.01 * math.sin(angle), -0.05)), 6))
    for prefix, start, step, count in plan:
        previous = head
        for index in range(count):
            bone = edit.new("%s.%03d" % (prefix, index + 1))
            bone.head = top + start if index == 0 else previous.tail
            bone.tail = bone.head + step
            bone.parent = previous
            bone.use_connect = index > 0
            previous = bone
            made.append(bone.name)
    bpy.ops.object.mode_set(mode="OBJECT")
    collection = rig.data.collections_all.get("Hair") or rig.data.collections.new("Hair")
    for name in made:
        collection.assign(rig.data.bones[name])
    return made


def character_file(work, fps, extra=0):
    """<work>/q10_<fps>[_x<extra>].blend: the harness characters with the strands above, fps set, no keys."""
    work = Path(work)
    path = work / ("q10_%d%s.blend" % (fps, "_x%d" % extra if extra else ""))
    if path.exists():
        return path
    if not (work / "characters.blend").exists():
        invariants.build_characters(work)
    bpy.ops.wm.open_mainfile(filepath=str(work / "characters.blend"), load_ui=False)
    scene = bpy.context.scene
    rig = bpy.data.objects[invariants.HERO]
    _add_strands(rig, extra)
    scene.render.fps, scene.render.fps_base = int(fps), 1.0
    scene.frame_start, scene.frame_end = 1, int(round(SECONDS * fps))
    scene.frame_current = 1
    from setup_wizard.kyoushvi import character
    reason = character.pick(bpy.context, rig)
    if reason:
        raise RuntimeError("cannot pick the hero: %s" % reason)
    scene.ky_spring_collide = False   # Q-10 is the solver; collisions are Q-11
    scene.ky_motion_target = "HAIR"
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)
    return path


def open_scene(work, fps, extra=0):
    ctx = invariants.open_file(character_file(work, fps, extra))
    for obj in invariants.meshes_of(ctx.hero):
        obj.hide_viewport = True   # bones only: the measurements never read a mesh
    return ctx


# ---------------------------------------------------------------- sampling
def sample_bones(ctx, names, frames):
    """{name: [(head, tail) world positions per frame]} (one frame_set per frame)."""
    scene, rig = ctx.scene, ctx.hero
    world = rig.matrix_world
    out = {name: [] for name in names}
    bones = [(name, rig.pose.bones[name]) for name in names]
    for frame in frames:
        scene.frame_set(frame)
        world = rig.matrix_world.copy()
        for name, bone in bones:
            out[name].append((world @ bone.head, world @ bone.tail))
    return out


def _angle(a, b):
    a, b = (a[1] - a[0]), (b[1] - b[0])
    if a.length < 1e-9 or b.length < 1e-9:
        return 0.0
    return math.degrees(a.angle(b))


def deviations(sprung, rigid):
    """{name: [degrees per frame]} between the bone with and without the spring."""
    return {name: [_angle(s, r) for s, r in zip(sprung[name], rigid[name])] for name in sprung}


def chain_deviation(sprung, rigid, names):
    """Degrees per frame between the chain's root-to-tip line with and without the spring."""
    root, tip = names[0], names[-1]
    out = []
    for (s_root, _), (_, s_tip), (r_root, _), (_, r_tip) in zip(sprung[root], sprung[tip], rigid[root], rigid[tip]):
        out.append(_angle((s_root, s_tip), (r_root, r_tip)))
    return out


def percentile(values, share):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * share
    low = int(math.floor(position))
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def press_spring(ctx):
    started = time.perf_counter()
    ok, text = invariants.press("kyoushvi.bake_spring")
    if not ok:
        raise RuntimeError(text)
    return time.perf_counter() - started


def _frames(ctx):
    return list(range(ctx.scene.frame_start, ctx.scene.frame_end + 1))


def _hair_names():
    return [name for prefix in all_strands() for name in strand_bones(prefix)]


def _key_quaternion(rig, bone_name, keys, interpolation="BEZIER"):
    from setup_wizard.kyoushvi import keyops
    bone = rig.pose.bones[bone_name]
    bone.rotation_mode = "QUATERNION"
    frames = sorted(keys)
    path = bone.path_from_id("rotation_quaternion")
    for index in range(4):
        keyops.write(rig, None, path, index, frames, [keys[f][index] for f in frames], interpolation=interpolation)


def _key_location(owner, path, frames, vectors, interpolation="LINEAR"):
    from setup_wizard.kyoushvi import keyops
    for index in range(3):
        keyops.write(owner, None, path, index, frames, [v[index] for v in vectors], interpolation=interpolation)


def _yaw(degrees):
    """The head control's rotation turning the face sideways (about its own Y axis, which points up)."""
    half = math.radians(degrees) / 2.0
    return (math.cos(half), 0.0, math.sin(half), 0.0)


# ---------------------------------------------------------------- scenarios
def step_response(work, fps):
    """The body steps 10 cm sideways at 1 s (CONSTANT key on the torso): the 25 cm lock's tip X answer."""
    ctx = open_scene(work, fps)
    start = ctx.scene.frame_start
    step_frame = start + int(round(1.0 * fps))
    invariants._key_torso(ctx, {start: 0.0, step_frame: 0.1}, interpolation="CONSTANT")
    # The step's frequency and settle are the solver's (SECONDARY-03): measured on the bake as made, every-frame
    # keys on. Q-06 thins those keys within its own tolerance (q_06_thin measures that); its residual of about
    # 1 mm moves the zero crossings this reads (L-spring merge: 30 fps read 0.0 Hz, 60 fps 3.0 Hz, 1.15 each
    # unthinned).
    if hasattr(ctx.scene, "ky_keys_every_frame"):
        ctx.scene.ky_keys_every_frame = True
    press_spring(ctx)
    frames = _frames(ctx)
    tip = "lock25.005"
    samples = sample_bones(ctx, [tip], frames)[tip]
    xs = [tail.x for _head, tail in samples]
    times = [(f - start) / fps for f in frames]
    answer = metrics.step_response(times, [x - xs[0] for x in xs], (step_frame - start) / fps, start=0.0, final=0.1)
    return {"frequency": answer.frequency, "overshoot": answer.overshoot, "settle": answer.settle,
            "times": times, "x": xs}


def overlay(responses, low=0.9, high=2.9):
    """Largest gap (m) between the tip paths at 30 and 60 fps at the same times (2 s around the step)."""
    a, b = responses[30], responses[60]
    by_time = {round(t, 6): x for t, x in zip(b["times"], b["x"])}
    gaps = [abs(x - by_time[round(t, 6)]) for t, x in zip(a["times"], a["x"])
            if low <= t <= high and round(t, 6) in by_time]
    return max(gaps) if gaps else math.inf


def _walk_bake(work, style, fps, at, cut=0.0, stand=False):
    """A forward walk made at frame `at` (standing before it), Make Spring from frame 1: (names, frames, rigid,
    sprung), the samples without and with the spring. cut: metres the rig object stands to the side on frame 0 and
    before (a CONSTANT key: the body jumps into frame 1, as from another shot). stand: the body stands in the walk's
    first pose before the walk instead of the pose Make Walk started from."""
    ctx = open_scene(work, fps)
    scene = ctx.scene
    scene.ky_walk_mode = "FORWARD"
    scene.ky_walk_style = style
    scene.frame_set(at)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    if not ok:
        raise RuntimeError(text)
    from setup_wizard.kyoushvi.anim_utils import action_fcurves
    if stand:
        # Make Walk keys the pose it started from on the frame before the walk (here the rest pose, not the walk's
        # first pose): with stand the body stands in the walk's first pose instead, so the only motion into frame 1
        # is the cut (cut_start compares a cut with no motion at all)
        for curve in action_fcurves(ctx.hero):
            for point in curve.keyframe_points:
                if abs(point.co[0] - (at - 1)) < 1e-6:
                    point.co[1] = curve.evaluate(at)
            curve.update()
    if cut:
        rig = ctx.hero
        home = rig.location.copy()
        rig.location = home + Vector((cut, 0.0, 0.0))
        rig.keyframe_insert("location", frame=0)
        rig.location = home
        rig.keyframe_insert("location", frame=1)
        for curve in action_fcurves(rig):
            if curve.data_path == "location":
                for point in curve.keyframe_points:
                    if point.co[0] < 0.5:
                        point.interpolation = "CONSTANT"
    scene.frame_start = 1   # the bake starts at frame 1 whatever the walk's first frame is
    scene.frame_set(1)
    # the solver's motion as made, every-frame keys on (as in step_response): Q-06 thins the keys within 0.3 degrees,
    # which moves a 48 cm tip up to 2.5 mm between keys, differently in each bake (q_06_thin measures the thinning)
    if hasattr(scene, "ky_keys_every_frame"):
        scene.ky_keys_every_frame = True
    names = _hair_names()
    frames = _frames(ctx)
    rigid = sample_bones(ctx, names, frames)
    press_spring(ctx)
    sprung = sample_bones(ctx, names, frames)
    return names, frames, rigid, sprung


def _beyond(sprung, rigid, name, i):
    """How far a tip moves from frame i - 1 to i beyond what the body moves it (a vector)."""
    return (sprung[name][i][1] - sprung[name][i - 1][1]) - (rigid[name][i][1] - rigid[name][i - 1][1])


def forward_walk(work, style, fps=30, lead=1.0):
    """Forward walk (Walk Generator, made at frame 1): mean / p99 / max deviation of every strand bone, bones at the
    clamp (SECONDARY-01), and the start of the bake (SECONDARY-12): how much faster than the body a tip moves in
    frames 1-10 against ten frames two seconds in, and against the same walk made `lead` seconds later after
    standing (baked from frame 1 too, so the solver has the standing before it): the largest gap in mm/frame between
    the two in the walk's first ten frames is what the start of a bake adds."""
    names, frames, rigid, sprung = _walk_bake(work, style, fps, 1)
    angles = [a for values in deviations(sprung, rigid).values() for a in values]

    def excess(first, last):
        """The largest move of a tip per frame beyond what the body moves it, over frames[first:last]."""
        worst, where = 0.0, None
        for name in names:
            for i in range(max(first, 1), min(last, len(frames))):
                size = _beyond(sprung, rigid, name, i).length
                if size > worst:
                    worst, where = size, (name, frames[i])
        return worst, where

    start_jump, start_where = excess(1, 10)
    # the same over ten frames two seconds in: how much the walk itself moves the hair once it is going
    steady_jump, _where = excess(int(2 * fps), int(2 * fps) + 9)
    shift = int(round(lead * fps))
    _names, later_frames, later_rigid, later_sprung = _walk_bake(work, style, fps, 1 + shift)
    body_gap = max((rigid[name][i][1] - later_rigid[name][i + shift][1]).length
                   for name in names for i in range(10))
    gap, gap_at, later_jump = 0.0, None, 0.0
    for name in names:
        for i in range(1, 10):
            here = _beyond(sprung, rigid, name, i)
            there = _beyond(later_sprung, later_rigid, name, i + shift)
            later_jump = max(later_jump, there.length)
            if (here - there).length > gap:
                gap, gap_at = (here - there).length, (name, frames[i])
    per_bone = deviations(sprung, rigid)
    strands = {}
    for prefix in all_strands():
        values = [a for name in strand_bones(prefix) for a in per_bone[name]]
        strands[prefix] = {"mean_deg": sum(values) / len(values), "max_deg": max(values),
                           "at_clamp": sum(1 for a in values if a >= CLAMP_DEG)}
    return {"mean_deg": sum(angles) / len(angles), "p99_deg": percentile(angles, 0.99), "max_deg": max(angles),
            "at_clamp": sum(1 for a in angles if a >= CLAMP_DEG), "start_excess_mm_per_frame": start_jump * 1000.0,
            "start_excess_at": start_where, "steady_excess_mm_per_frame": steady_jump * 1000.0,
            "after_standing_excess_mm_per_frame": later_jump * 1000.0, "start_gap_mm_per_frame": gap * 1000.0,
            "start_gap_at": gap_at, "start_gap_body_mm": body_gap * 1000.0, "lead_seconds": lead,
            "frames": len(frames), "strands": strands}


def cut_start(work, style="CASUAL", fps=30, cut=0.5):
    """The same forward walk baked from frame 1 twice, the body standing in the walk's first pose before frame 1:
    once as it is, once with the rig object `cut` metres to the side up to frame 0 (it jumps into frame 1, as from
    another shot). The largest gap in how far a tip moves per frame beyond the body over frames 1-10 between the two
    (mm/frame): a cut before the first frame is not hair motion to go on with."""
    names, frames, rigid, sprung = _walk_bake(work, style, fps, 1, stand=True)
    _names, _frames_cut, cut_rigid, cut_sprung = _walk_bake(work, style, fps, 1, cut=cut, stand=True)
    body_gap = max((rigid[name][i][1] - cut_rigid[name][i][1]).length for name in names for i in range(10))
    gap, gap_at = 0.0, None
    for name in names:
        for i in range(1, 10):
            size = (_beyond(sprung, rigid, name, i) - _beyond(cut_sprung, cut_rigid, name, i)).length
            if size > gap:
                gap, gap_at = size, (name, frames[i])
    return {"gap_mm_per_frame": gap * 1000.0, "gap_at": gap_at, "body_gap_mm": body_gap * 1000.0, "cut_m": cut}


def walk_start(work, style="CASUAL", fps=30, late=31, span=10):
    """SECONDARY-12: the first frames of a bake look as if the motion had been going on (no drop, no jolt). The
    forward walk is baked whole, then again from frame `late` only (preview range): over the `span` frames after
    `late`, the largest difference in how far a tip moves per frame between the two bakes (mm/frame)."""
    ctx = open_scene(work, fps)
    scene = ctx.scene
    scene.ky_walk_mode = "FORWARD"
    scene.ky_walk_style = style
    scene.frame_set(scene.frame_start)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    if not ok:
        raise RuntimeError(text)
    if hasattr(scene, "ky_keys_every_frame"):   # the solver's motion as made (as in _walk_bake), not Q-06's thinning
        scene.ky_keys_every_frame = True
    names = _hair_names()
    frames = list(range(late, late + span + 1))
    press_spring(ctx)
    whole = sample_bones(ctx, names, frames)
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = late, scene.frame_end
    press_spring(ctx)
    fresh = sample_bones(ctx, names, frames)
    worst = 0.0
    for name in names:
        for i in range(1, len(frames)):
            a = whole[name][i][1] - whole[name][i - 1][1]
            b = fresh[name][i][1] - fresh[name][i - 1][1]
            worst = max(worst, (a - b).length)
    return {"excess_mm_per_frame": worst * 1000.0, "from_frame": late}


def _azimuth(point, pivot):
    offset = point - pivot
    return math.degrees(math.atan2(offset.x, -offset.y))


def head_turn(work, fps=30, turn=60.0, at=1.0, over=0.2):
    """The head turns `turn` degrees in `over` s at `at` s and stops, the body still: per strand, how many frames the
    tip's turn lags the head's (at half the turn), and how many times it swings past where it ends up (by more than
    5 % of the turn)."""
    ctx = open_scene(work, fps)
    rig = ctx.hero
    start = ctx.scene.frame_start
    first = start + int(round(at * fps))
    last = first + int(round(over * fps))
    _key_quaternion(rig, "head", {start: _yaw(0.0), first: _yaw(0.0), last: _yaw(turn)})
    frames = _frames(ctx)
    prefixes = ["hair", "back_long", "lock25", "side.L"]
    tips = [strand_bones(p)[-1] for p in prefixes]
    rigid = sample_bones(ctx, tips + [HEAD], frames)
    press_spring(ctx)
    sprung = sample_bones(ctx, tips, frames)
    pivot = rigid[HEAD][0][0]
    times = [(f - start) / fps for f in frames]
    out = {}
    for prefix, tip in zip(prefixes, tips):
        base = _azimuth(rigid[tip][0][1], pivot)
        head_turn_deg = [_wrap(_azimuth(r[1], pivot) - base) for r in rigid[tip]]
        tip_turn = [_wrap(_azimuth(s[1], pivot) - base) for s in sprung[tip]]
        final = head_turn_deg[-1]
        out[prefix] = {"lag_frames": (_crossing(times, tip_turn, final / 2.0) - _crossing(times, head_turn_deg,
                                                                                         final / 2.0)) * fps,
                       "overshoots": _overshoots(times, tip_turn, final, at, 0.05),
                       "peak_over_deg": max(t - final for t in tip_turn) if final > 0 else 0.0}
        out[prefix]["lag_seconds"] = out[prefix]["lag_frames"] / fps
    return out


def _wrap(degrees):
    return (degrees + 180.0) % 360.0 - 180.0


def _crossing(times, values, level):
    for i in range(1, len(values)):
        a, b = values[i - 1], values[i]
        if (a - level) * (b - level) <= 0.0 and a != b:
            return times[i - 1] + (times[i] - times[i - 1]) * (level - a) / (b - a)
    return math.inf


def _overshoots(times, values, final, after, tolerance):
    """Peaks beyond `final` (on the far side) by more than tolerance * |final|, after time `after`."""
    band = abs(final) * tolerance
    sign = 1.0 if final >= 0 else -1.0
    error = [(v - final) * sign for t, v in zip(times, values)]
    count = 0
    for i in range(1, len(error) - 1):
        if times[i] < after:
            continue
        if error[i] > band and error[i] >= error[i - 1] and error[i] > error[i + 1]:
            count += 1
    return count


def still(work, fps=30, yaw=0.0):
    """No motion (the head held turned by `yaw` degrees): the largest deviation of any strand bone on any frame."""
    ctx = open_scene(work, fps)
    if yaw:
        _key_quaternion(ctx.hero, "head", {ctx.scene.frame_start: _yaw(yaw), ctx.scene.frame_end: _yaw(yaw)})
    names = _hair_names()
    frames = _frames(ctx)
    rigid = sample_bones(ctx, names, frames)
    press_spring(ctx)
    sprung = sample_bones(ctx, names, frames)
    angles = [a for values in deviations(sprung, rigid).values() for a in values]
    return {"max_deg": max(angles)}


def _jump_heights(fps, start, takeoff=1.0, flight=0.5, height=0.3):
    frames, heights = [], []
    for frame in range(start, start + int(round(SECONDS * fps))):
        t = (frame - start) / fps - takeoff
        z = 4.0 * height * (t / flight) * (1.0 - t / flight) if 0.0 <= t <= flight else 0.0
        frames.append(frame)
        heights.append(z)
    return frames, heights


def jump(work, fps=30, on="OBJECT"):
    """A 30 cm jump keyed on the rig object (Object Mode) or on the torso control: the 20 cm lock's tip deviation
    from its path without the spring (world space, per frame)."""
    ctx = open_scene(work, fps)
    rig = ctx.hero
    frames, heights = _jump_heights(fps, ctx.scene.frame_start)
    if on == "OBJECT":
        base = rig.location.copy()
        _key_location(rig, "location", frames, [base + Vector((0.0, 0.0, z)) for z in heights])
    else:
        torso = rig.pose.bones["torso"]
        to_local = torso.bone.matrix_local.to_3x3().inverted() @ rig.matrix_world.to_3x3().inverted()
        _key_location(rig, torso.path_from_id("location"), frames, [to_local @ Vector((0.0, 0.0, z)) for z in heights])
    tip = "lock20.004"
    rigid = sample_bones(ctx, [tip], frames)[tip]
    press_spring(ctx)
    sprung = sample_bones(ctx, [tip], frames)[tip]
    return {"deviation": [tuple(s[1] - r[1]) for s, r in zip(sprung, rigid)], "fps": fps}


def jump_compare(a, b, fps=30, land=1.5):
    """(largest gap between the two deviation paths as a share of the larger peak, landing lag in m on the lock)."""
    da = [Vector(v) for v in a["deviation"]]
    db = [Vector(v) for v in b["deviation"]]
    peak = max(max(v.length for v in da), max(v.length for v in db))
    gap = max((x - y).length for x, y in zip(da, db))
    first = int(round(land * fps))
    window = range(first, min(first + int(round(0.3 * fps)), len(da)))
    lag = max(max(da[i].length for i in window), max(db[i].length for i in window))
    return {"path_gap_share": gap / peak if peak > 1e-9 else math.inf, "landing_lag_m": lag, "peak_m": peak}


def dance(work, fps=30, override=None):
    """A synthetic dance (torso bob and sway, head nods and turns that stop): per strand, p99 of the chain's deviation
    and bones at the clamp. override: (strand prefix, Feel name) set on that chain's first bone before Make Spring."""
    ctx = open_scene(work, fps)
    rig, scene = ctx.hero, ctx.scene
    start = scene.frame_start
    frames = _frames(ctx)
    torso = rig.pose.bones["torso"]
    to_local = torso.bone.matrix_local.to_3x3().inverted()
    moves, head = [], {}
    for frame in frames:
        t = (frame - start) / fps
        beat = 0.5 * (1.0 - math.cos(2.0 * math.pi * 2.0 * t))   # two beats a second
        moves.append(to_local @ Vector((0.04 * math.sin(2.0 * math.pi * t), 0.0, -0.03 * beat)))
        nod = math.radians(10.0) * beat
        # the head turns from one side to the other (25 degrees each way) in a quarter second, every second, and holds
        turn = min(1.0, (t % 1.0) / 0.25)
        turn = turn * turn * (3.0 - 2.0 * turn)
        side = 1.0 if int(t) % 2 == 0 else -1.0
        yaw = math.radians(25.0) * side * (2.0 * turn - 1.0)
        head[frame] = tuple(Quaternion((1.0, 0.0, 0.0), nod) @ Quaternion((0.0, 1.0, 0.0), yaw))
    _key_location(rig, torso.path_from_id("location"), frames, moves, interpolation="BEZIER")
    _key_quaternion(rig, "head", head)
    if override is not None:
        prefix, feel = override
        rig.pose.bones[strand_bones(prefix)[0]]["ky_spring_feel"] = feel
    names = _hair_names()
    rigid = sample_bones(ctx, names, frames)
    press_spring(ctx)
    sprung = sample_bones(ctx, names, frames)
    per_bone = deviations(sprung, rigid)
    out = {}
    for prefix in all_strands():
        bones = strand_bones(prefix)
        chain = chain_deviation(sprung, rigid, bones)
        angles = [a for name in bones for a in per_bone[name]]
        out[prefix] = {"chain_p99_deg": percentile(chain, 0.99), "chain_mean_deg": sum(chain) / len(chain),
                       "at_clamp": sum(1 for a in angles if a >= CLAMP_DEG)}
    return out


def cost(work, fps=30, extra=22, collide=False):
    """Solver milliseconds per frame (Spring.ms_per_frame) and the whole Make Spring per frame on a rig with many
    strand bones, the torso swaying. collide: with the body capsules and the face and torso shells."""
    ctx = open_scene(work, fps, extra=extra)
    scene = ctx.scene
    frames = _frames(ctx)
    invariants._key_torso(ctx, {f: 0.05 * math.sin(2 * math.pi * (f - frames[0]) / fps) for f in frames})
    from setup_wizard.kyoushvi import jobs, sway_spring
    rig = ctx.hero
    bones = sum(len(chain) for chain in sway_spring.chains(rig, "HAIR"))
    parts = [sway_spring.Part("HAIR", sway_spring.PRESETS[scene.ky_spring_preset_hair], frames[0], frames[-1],
                              collide)]
    started = time.perf_counter()
    sim = jobs.run_sync(sway_spring.spring_steps(scene, rig, parts))
    stepping = time.perf_counter() - started
    return {"bones": bones, "collide": collide, "prepare_seconds": sim.prepare_seconds,
            "solver_ms_per_frame": sim.ms_per_frame,
            "solver_ms_per_frame_steady": getattr(sim, "ms_per_frame_steady", sim.ms_per_frame),
            "bake_ms_per_frame": 1000.0 * stepping / len(frames), "frames": len(frames)}


SCENARIOS = ("step", "walk", "head_turn", "still", "jump", "dance", "cost")


def measure_all(work, quick=False, only=SCENARIOS):
    work = Path(work)
    out = {}
    clock = time.perf_counter()
    if "step" in only:
        rates = (30, 60) if quick else (24, 30, 60)
        steps = {fps: step_response(work, fps) for fps in rates}
        out["step"] = {fps: {k: v for k, v in s.items() if k not in ("times", "x")} for fps, s in steps.items()}
        out["step_overlay_m"] = overlay(steps)
    if "walk" in only:
        out["walk"] = {style: forward_walk(work, style) for style in ("CASUAL", "HAPPY")}
        out["walk_start"] = walk_start(work)
        out["cut_start"] = cut_start(work)
    if "head_turn" in only:
        out["head_turn"] = head_turn(work)
    if "still" in only:
        out["still"] = {"rest": still(work), "turned": still(work, yaw=40.0)}
    if "jump" in only:
        out["jump"] = jump_compare(jump(work, on="OBJECT"), jump(work, on="TORSO"))
    if "dance" in only:
        out["dance"] = dance(work)
        out["dance_override"] = dance(work, override=("back_long", "STIFF"))["back_long"]
    if "cost" in only:
        out["cost"] = cost(work)
        out["cost_collide"] = cost(work, collide=True)
    out["seconds"] = time.perf_counter() - clock
    return out


def _json_safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="q_10_spring_measure")
    parser.add_argument("--out", default="")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--only", default=",".join(SCENARIOS))
    args = parser.parse_args(argv)
    invariants.enable_addon()
    work = Path(tempfile.mkdtemp(prefix="q10_"))
    numbers = _json_safe(measure_all(work, args.quick, tuple(args.only.split(","))))
    text = json.dumps(numbers, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print("Q10 NUMBERS " + json.dumps(numbers, sort_keys=True))


if __name__ == "__main__":
    main()
