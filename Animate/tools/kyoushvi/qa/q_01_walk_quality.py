# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Walk quality measurements for ROADMAP-10 Q-01 (walk from key poses). Needs Blender (bpy).

Spec: docs/kyoushvi/specs/Q-01.md. Findings: MOTION-04, MOTION-08, MOTION-09 (AUDIT-10.json).

Everything here reads what the viewer sees on the deformed skeleton (DEF/ORG bones), sampled every 0.25 frame, with
the outcome metrics of metrics.py. Nothing is read from walk_generator's own numbers and no pass mark lives here: the
test compares the numbers with the audit's and the ROADMAP's figures.

Points measured on each foot
    ankle   DEF-foot head: the harness's "heel" point (invariants.FEET). It sits 8-9 cm above the heel, so it moves
            2-3 cm while the foot rolls flat off its heel, inside the harness's 1 cm "planted" band.
    ball    DEF-foot tail (the ball of the foot)
    heel    the middle of ORG-heel.02 (the back of the heel, on the floor)
    tip     DEF-toe tail (the toe tip)
The heel, ball and tip are the sole: "touching" for them means within TOUCH (2 mm) of their own lowest height for
0.08 s or more. The harness's 1 cm band is kept for the ankle and ball readings it makes itself (on a sole point
it would also count the last centimetre of the foot coming down as sliding).

API
    walk_numbers(ctx, *, style, body, mode, cycles=None, arm_swing=None, sliders=None) -> {numbers}
        sets the panel, presses Make Walk on Hero of an invariants scene (ctx from invariants.open_file), measures
    measure(scene, rig, fps, start, end, mode="FORWARD") -> {numbers} for a walk already on `rig`
    key_facts(rig, start, end) -> {"keys", "off_frame", "channels", "per_frame"}: the walk's keys on the rig
    keys_by_bone(rig, start, end) -> {bone: keys on its busiest channel}
    pelvis_yaw(rig, frames) -> (min, max) degrees of the hips' turn about the vertical
    posture(rig, frames) -> {"lean", "head", "shoulder", "toe_in", "hips_height"} averages (degrees, metres)
    leg_stretch(rig, frames) -> worst hip-to-ankle distance over the leg's own length (1.0 = straight)
    knee_bend(rig, frames) -> (least, mean, most) knee bend in degrees (a crouching walk bends a lot even at its least)
    sole_clearance(series) / double_support_periods(left, right, times): the sole's height above the floor per sample,
        and the stretches with both soles down, their ends placed between samples (whole samples would lose up to two)
"""
import math

import bpy
from mathutils import Vector

from . import metrics

SOLE = ("heel", "ball", "tip")
TOUCH = 0.002   # m: a point of the sole touches the floor (a measuring band, not a pass mark)


# ---------------------------------------------------------------- points
def _first(bones, *names):
    return next((bones[name] for name in names if name in bones), None)


def _lies_forward(bone):
    direction = bone.tail_local - bone.head_local
    return direction.length > 1e-6 and -direction.y >= 0.7 * direction.length


def readers(rig, side):
    """{point name: reader for metrics.sample} of one foot (only the points the rig has)."""
    bones = rig.pose.bones
    out = {}
    foot = _first(bones, "DEF-foot." + side)
    if foot is not None:
        out["ankle"] = metrics.bone_point(rig, foot.name, "head")
        out["ball"] = metrics.bone_point(rig, foot.name, "tail")
    toe = _first(bones, "DEF-toe." + side, "DEF-toe_ik." + side, "ORG-toe." + side)
    if toe is not None and _lies_forward(toe.bone):   # a toe bone pointing up has no tip on the floor
        out["tip"] = metrics.bone_point(rig, toe.name, "tail")
    heel = _first(bones, "ORG-heel.02." + side)
    if heel is not None:
        def read_heel(_frame, heel=heel):
            return tuple(rig.matrix_world @ ((heel.head + heel.tail) / 2.0))
        out["heel"] = read_heel
    return out


def _jumps_near_contacts(points, times, fps):
    """(largest velocity jump in cm/frame within one frame of a contact's start or end, its time): the harness's
    reading (invariants.measure_walk)."""
    edges = [t for c in metrics.contacts(points, times) for t in (c.start, c.end)]
    near = [(j, t) for t, j in metrics.velocity_jumps(points, times, fps)
            if any(abs(t - edge) <= 1.0 / fps for edge in edges)]
    return max(near, default=(0.0, None))


def _peak_speed(points, times):
    return max((math.dist(p0, p1) / (t1 - t0) for p0, p1, t0, t1 in zip(points, points[1:], times, times[1:])),
               default=0.0)


# ---------------------------------------------------------------- the sole on the floor
def sole_clearance(series):
    """Per sample: the height (m) of the sole's lowest point above that point's own lowest height in the clip."""
    lows = [min(p[2] for p in points) for points in series]
    return [min(points[i][2] - low for points, low in zip(series, lows)) for i in range(len(series[0]))]


def sole_down(series, height=TOUCH):
    """Per sample: True while any of the sole's points is within `height` of its own lowest height."""
    return [clearance <= height for clearance in sole_clearance(series)]


def _crossing(times, values, before, after, level):
    """The time between samples `before` and `after` where `values` passes `level` (linear in between)."""
    a, b = values[before], values[after]
    share = 1.0 if a == b else min(max((level - a) / (b - a), 0.0), 1.0)
    return times[before] + share * (times[after] - times[before])


def _runs(flags):
    """[(first, last)] index runs where flags is True."""
    runs, first = [], None
    for index, flag in enumerate(flags):
        if flag and first is None:
            first = index
        if first is not None and (not flag or index == len(flags) - 1):
            runs.append((first, index if flag else index - 1))
            first = None
    return runs


def double_support_periods(left, right, times, height=TOUCH):
    """Durations (s) of the stretches with both soles on the floor, between the first and the last landing (the
    start and the end of a clip are left out: a Forward walk stands on both feet there). `left` / `right`: the
    soles' clearances per sample (sole_clearance). Each stretch's start and end are placed between the samples
    where the clearance passes `height` (counting whole samples would lose up to two of them)."""
    lands = [first for side in (left, right) for first, _last in _runs([c <= height for c in side]) if first > 0]
    if len(lands) < 2:
        return []
    low, high = min(lands), max(lands)
    both = [max(a, b) for a, b in zip(left, right)]
    periods = []
    for first, last in _runs([c <= height for c in both]):
        if first >= low and last < high and last > first and first > 0 and last + 1 < len(times):
            periods.append(_crossing(times, both, last, last + 1, height)
                           - _crossing(times, both, first - 1, first, height))
    return periods


def landings(flags, times):
    return [times[first] for first, _last in _runs(flags) if first > 0]


def heel_off_shares(heel, sole, times, cycle):
    """For every landing: (time the heel leaves the floor - landing time) / cycle."""
    heel_runs = _runs(heel)
    shares = []
    for first, _last in _runs(sole):
        if first == 0:
            continue
        run = next(((a, b) for a, b in heel_runs if a >= first - 1), None)
        if run is not None and run[1] < len(times) - 1:
            shares.append((times[run[1]] - times[first]) / cycle)
    return shares


# ---------------------------------------------------------------- keys
def key_facts(rig, start, end):
    """The walk's keys (ledger feature "walk") in [start - 1, end + 1]: how many, how many off a whole frame, and
    keys per channel per frame."""
    from setup_wizard.kyoushvi import keyops
    keys = off = channels = 0
    for owned in keyops.owned(rig, "walk"):
        curve = keyops.find_fcurve(rig, owned.data_path, owned.index)
        if curve is None:
            continue
        frames = [p.co.x for p in curve.keyframe_points if start - 1.01 <= p.co.x <= end + 1.01]
        if not frames:
            continue
        channels += 1
        keys += len(frames)
        off += sum(1 for f in frames if abs(f - round(f)) > 1e-3)
    return {"keys": keys, "off_frame": off, "channels": channels,
            "per_frame": keys / max(1, channels) / max(1.0, end - start)}


def keys_by_bone(rig, start, end):
    from setup_wizard.kyoushvi import keyops
    found = {}
    for owned in keyops.owned(rig, "walk"):
        name, _rest = keyops.split_bone_path(owned.data_path)
        curve = keyops.find_fcurve(rig, owned.data_path, owned.index)
        if curve is None or name is None:
            continue
        count = sum(1 for p in curve.keyframe_points if start - 1.01 <= p.co.x <= end + 1.01)
        found[name] = max(found.get(name, 0), count)
    return found


# ---------------------------------------------------------------- body
def _hips_yaw(rig):
    bone = rig.pose.bones["hips"]
    turn = bone.matrix.to_3x3() @ bone.bone.matrix_local.to_3x3().inverted()
    forward = turn @ Vector((0.0, -1.0, 0.0))
    return math.degrees(math.atan2(forward.x, -forward.y))


def pelvis_yaw(rig, frames):
    values = metrics.sample(bpy.context.scene, frames, lambda _f: _hips_yaw(rig))
    return min(values), max(values)


def _pitch(bone):
    """Forward pitch (degrees) of a pose bone's direction against its rest direction, in the side view."""
    rest = bone.bone.matrix_local.to_3x3() @ Vector((0.0, 1.0, 0.0))
    posed = bone.matrix.to_3x3() @ Vector((0.0, 1.0, 0.0))
    return math.degrees(math.atan2(-posed.y, posed.z) - math.atan2(-rest.y, rest.z))


def posture(rig, frames):
    """Averages over `frames`: lean of the chest and pitch of the head (degrees, forward positive), shoulder height
    above the hips (m), toe-in of the feet (degrees, inward positive), hip height (m)."""
    bones = rig.pose.bones
    chest = _first(bones, "DEF-spine.003", "chest")
    head = _first(bones, "DEF-spine.006", "head")
    hips = _first(bones, "DEF-spine", "torso")
    shoulders = [b for b in (_first(bones, "DEF-shoulder." + s, "shoulder." + s) for s in ("L", "R")) if b]

    def read(_frame):
        toe_in = 0.0
        for side, sign in (("L", 1.0), ("R", -1.0)):
            foot = bones.get("DEF-foot." + side)
            if foot is not None:
                # The foot's turn about the vertical, read from where it carries the rig's side axis: a heel-up roll
                # turns about that axis and leaves it alone (the bone's own direction passes the vertical at
                # toe-off on some rigs, where its heading flips by 180 degrees).
                turn = foot.matrix.to_3x3() @ foot.bone.matrix_local.to_3x3().inverted()
                side_axis = turn @ Vector((1.0, 0.0, 0.0))
                toe_in += sign * math.degrees(math.atan2(-side_axis.y, side_axis.x)) / 2.0
        top = sum((rig.matrix_world @ b.tail).z for b in shoulders) / max(1, len(shoulders))
        hip_z = (rig.matrix_world @ hips.head).z
        return _pitch(chest), _pitch(head), top - hip_z, toe_in, hip_z

    rows = metrics.sample(bpy.context.scene, frames, read)
    names = ("lean", "head", "shoulder", "toe_in", "hips_height")
    return {name: sum(row[i] for row in rows) / len(rows) for i, name in enumerate(names)}


def leg_stretch(rig, frames):
    """Worst over `frames` and both legs of (hip to ankle distance) / (thigh + shin rest length)."""
    bones = rig.pose.bones
    lengths = {s: bones["ORG-thigh." + s].bone.length + bones["ORG-shin." + s].bone.length for s in ("L", "R")}

    def read(_frame):
        return max((bones["ORG-shin." + s].tail - bones["ORG-thigh." + s].head).length / lengths[s]
                   for s in ("L", "R"))

    return max(metrics.sample(bpy.context.scene, frames, read))


def knee_bend(rig, frames):
    """(least, mean, most) knee bend over `frames` and both legs, degrees: the angle between the thigh's and the
    shin's directions (0 = straight). A walk crouches when even the least bend is large."""
    bones = rig.pose.bones

    def read(_frame):
        out = []
        for side in ("L", "R"):
            thigh, shin = bones["ORG-thigh." + side], bones["ORG-shin." + side]
            a, b = (thigh.tail - thigh.head).normalized(), (shin.tail - shin.head).normalized()
            out.append(math.degrees(math.acos(max(-1.0, min(1.0, a.dot(b))))))
        return out

    values = [v for row in metrics.sample(bpy.context.scene, frames, read) for v in row]
    return min(values), sum(values) / len(values), max(values)


def arm_swing_per_cycle(rig, frames, cycle_frames):
    """Peak-to-peak swing (degrees) of the left upper arm in each whole cycle of `frames`: no two cycles alike when
    the style adds its variation."""
    bone = rig.pose.bones.get("DEF-upper_arm.L") or rig.pose.bones.get("upper_arm_fk.L")
    if bone is None:
        return []

    def read(_frame):
        direction = bone.matrix.to_3x3() @ Vector((0.0, 1.0, 0.0))
        return math.degrees(math.atan2(-direction.y, -direction.z))

    values = metrics.sample(bpy.context.scene, frames, read)
    out, first = [], frames[0]
    count = int((frames[-1] - first) // cycle_frames)
    for k in range(count):
        part = [v for f, v in zip(frames, values) if first + k * cycle_frames <= f < first + (k + 1) * cycle_frames]
        if part:
            out.append(max(part) - min(part))
    return out


# ---------------------------------------------------------------- one walk
def measure(scene, rig, fps, start, end, mode="FORWARD", step=0.25):
    """Every number of one walk already written on `rig` over frames [start, end]."""
    frames = metrics.subframes(start, end, step)
    times = [(f - start) / fps for f in frames]
    points = {(side, key): read for side in ("L", "R") for key, read in readers(rig, side).items()}
    rows = metrics.sample(scene, frames, lambda f: {k: read(f) for k, read in points.items()})
    path = {k: [row[k] for row in rows] for k in points}
    out = {"frames": (start, end), "fps": fps, "mode": mode}
    # The harness's own reading (invariants.measure_walk): ankle and ball, 1 cm band.
    out["steps_per_minute"] = metrics.steps_per_minute(path[("L", "ankle")], path[("R", "ankle")], times)
    out["harness_double_support"] = metrics.double_support(path[("L", "ankle")], path[("R", "ankle")], times)
    skate, jump = {}, (0.0, None)
    pops = 0.0
    for side in ("L", "R"):
        for key in ("ankle", "ball"):
            series = path[(side, key)]
            if mode == "FORWARD":   # In Place the planted foot rides a treadmill: no skate reading
                skate[key + "." + side] = metrics.foot_skate(series, times).worst * 1000.0
            found = _jumps_near_contacts(series, times, fps)
            if found[0] > jump[0]:
                jump = (found[0], (key + "." + side, found[1]))
            pops = max(pops, metrics.pop_score(series, times))
    out["harness_skate_mm"] = max(skate.values(), default=0.0)
    out["harness_skate_by_point"] = {k: round(v, 2) for k, v in skate.items()}
    out["contact_jump_cm_per_frame"], out["worst_jump"] = jump
    out["pop_score"] = pops
    # The sole: heel, ball and tip, touching within 2 mm.
    sole_skate = {}
    for side in ("L", "R"):
        for key in SOLE:
            if (side, key) in path and mode == "FORWARD":
                sole_skate[key + "." + side] = metrics.foot_skate(path[(side, key)], times, height=TOUCH).worst * 1000.0
    out["sole_skate_mm"] = max(sole_skate.values(), default=0.0)
    out["sole_skate_by_point"] = {k: round(v, 2) for k, v in sole_skate.items()}
    sole = [key for key in SOLE if all((side, key) in path for side in ("L", "R"))]
    out["sole_points"] = sole
    if "heel" in sole and len(sole) >= 2:
        clear = {side: sole_clearance([path[(side, key)] for key in sole]) for side in ("L", "R")}
        down = {side: [c <= TOUCH for c in clear[side]] for side in ("L", "R")}
        lands = sorted(landings(down["L"], times) + landings(down["R"], times))
        cycle = (2.0 * (lands[-1] - lands[0]) / (len(lands) - 1)) if len(lands) > 2 else None
        periods = double_support_periods(clear["L"], clear["R"], times)
        out["cycle_seconds"] = cycle
        out["double_support_periods"] = [p / cycle for p in periods] if cycle else []
        heel = {side: [p[2] <= min(q[2] for q in path[(side, "heel")]) + TOUCH for p in path[(side, "heel")]]
                for side in ("L", "R")}
        shares = [s for side in ("L", "R") for s in heel_off_shares(heel[side], down[side], times, cycle)] \
            if cycle else []
        out["heel_off"] = sum(shares) / len(shares) if shares else None
        out["last_landing_heel_first"] = _heel_first(path, down, times)
    out["foot_peak_speed"] = max(_peak_speed(path[(s, "ankle")], times) for s in ("L", "R"))
    whole = list(range(int(start), int(end) + 1))
    out["pelvis_yaw"] = pelvis_yaw(rig, whole) if "hips" in rig.pose.bones else (0.0, 0.0)
    out["leg_stretch"] = leg_stretch(rig, whole) if "ORG-thigh.L" in rig.pose.bones else None
    out["knee_bend"] = knee_bend(rig, whole) if "ORG-thigh.L" in rig.pose.bones else None
    out["posture"] = posture(rig, whole)
    out["keys"] = key_facts(rig, start, end)
    out["keys_by_bone"] = keys_by_bone(rig, start, end)
    return out


def _heel_first(path, down, times):
    """Whether the last landing of the clip touches the heel before the toe tip (a heel strike, not a stomp)."""
    last = max(((side, first) for side in ("L", "R") for first, _l in _runs(down[side]) if first > 0),
               key=lambda item: item[1], default=None)
    if last is None:
        return None
    side, first = last
    heel, tip = path[(side, "heel")], path[(side, "tip")]
    low_heel, low_tip = min(p[2] for p in heel), min(p[2] for p in tip)
    return heel[first][2] - low_heel <= tip[first][2] - low_tip


def walk_numbers(ctx, *, style="CASUAL", body="FEMALE", mode="FORWARD", cycles=None, arm_swing=None, sliders=None):
    """Make Walk on Hero (a clean invariants scene) with a style and body, and measure it. `sliders`: {scene
    property: value} set after the style (equal sliders for every style); arm_swing likewise. {numbers} or
    {"error": text}."""
    from . import invariants
    from setup_wizard.kyoushvi import results
    scene, rig = ctx.scene, ctx.hero
    scene.ky_walk_style = style       # fills the sliders
    scene.ky_walk_body = body
    scene.ky_walk_mode = mode
    for name, value in (sliders or {}).items():
        setattr(scene, name, value)
    if arm_swing is not None:
        scene.ky_walk_arm_swing = arm_swing
    if cycles is not None:
        scene.ky_walk_cycles = cycles
    scene.frame_current = scene.frame_start
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    if not ok:
        return {"error": text}
    invariants._hide_meshes(ctx)
    start, end = results.frame_range(rig, "walk")
    out = measure(scene, rig, ctx.fps, start, end, mode)
    out.update(style=style, body=body, report=text)
    return out
