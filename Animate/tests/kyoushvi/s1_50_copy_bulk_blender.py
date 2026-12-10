# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-50: Copy Motion and the library paste write their keys in bulk, hold the IK/FK switches, and run as jobs.

Spec: docs/kyoushvi/specs/S1-50.md. Audit MOTION-15, PERF-05, MOTION-V1 (docs/kyoushvi/AUDIT-10.json).

Synthetic part: the invariants harness characters (a Rigify rig generated from the human metarig, face and hand
sliders, a hair chain; "Twin" is its duplicate), seeded with keys on every control and slider at 30 fps. Each case
runs the code before S1-50 as a reference on the same file (the solve evaluated twice per frame with every goal and
influence set again, keys removed one by one, keyframe_insert per control and frame) and the new code on a fresh
copy of it, and compares outcomes: the F-curves of the body channels hashed with every key field, the IK/FK and hand
slider values on every frame outside the pasted frames, what Clear (keyops.clear_owned) gives back, what Esc leaves.

Real part (skipped with R5_SKIP_HARNESS=1 or when E:/Keshii/Dev/test-runs is missing): Changli (WuWa) is opened
read-only (never saved), Yvonne (Endfield) appended in memory, 120 frames compared with the reference, then
3600 frames copied with Hair off and timed (acceptance: under 30 s).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_50_copy_bulk_blender.py
"""
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import addon_utils
import bpy
from mathutils import Euler, Quaternion

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="animate_s1_50_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")
RESULTS = []
TIME_LIMIT = 30.0          # seconds for 3600 frames Changli -> Yvonne, hair excluded (ROADMAP-10 S1-50)
LONG = 3600


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail != "" else ""), flush=True)


def note(text):
    print("NOTE " + text, flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402

check("the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().is_relative_to(ROOT),
      setup_wizard.__file__)
from qa import invariants  # noqa: E402

from setup_wizard.kyoushvi import activity, character, copy_motion, jobs, keyops, pose_library, secondary  # noqa: E402
from setup_wizard.kyoushvi import library_store as store  # noqa: E402

FEATURE = copy_motion.FEATURE
HAND_PARTS = ("WHOLE", "UPPER", "HANDS")


# ---------------------------------------------------------------- the code before S1-50, as a reference
def reference_capture(rig, first, last):
    """Body frames the way copy_motion.capture read them before S1-50: pose_library.capture on every frame, with the
    controls looked up and the rest directions worked out again each time."""
    scene = bpy.context.scene
    rest, frames, offsets = None, [], []
    for frame in range(first, last + 1):
        scene.frame_set(frame)
        inverse = pose_library._root_delta(rig).inverted()
        now_rest, turns = {}, {}
        for name, entry in pose_library.controls(rig).items():
            source = entry.source
            pose = (inverse @ source.matrix).to_3x3().normalized().to_quaternion()
            local = source.bone.matrix_local
            turns[name] = pose_library._rounded(pose @ local.to_quaternion().inverted())
            now_rest[name] = pose_library._rounded((local.to_3x3() @ pose_library._Y).normalized())
        torso = rig.pose.bones.get("torso")
        offset = pose_library._rounded(((inverse @ torso.matrix).translation - torso.bone.matrix_local.translation)
                                       / pose_library._hip_height(rig))
        rest = rest or now_rest
        frames.append(turns)
        offsets.append(offset)
    return rest, frames, offsets


def reference_body(rig, item, start, part="WHOLE", ease=0):
    """The body as pose_library.apply_motion pasted it before S1-50 (commit ea65f14): every frame stepped with
    frame_set, then every goal and the influence set, then a view-layer update; the range's keys removed one by
    one; one keyframe_insert per control and frame. The switches and hand sliders are prepared as now (MOTION-V1
    holds): they hold the very same values on every whole frame of the paste as the old keys did."""
    context, scene = bpy.context, bpy.context.scene
    plan = pose_library.plan_motion(context, rig, item, start, part, ease)
    spec = {"names": list(plan.names), "modes": {name: plan.known[name].control.rotation_mode for name in plan.names},
            "start": plan.start, "end": plan.end}
    with keyops.Writer(rig, FEATURE) as prep:
        if part in HAND_PARTS:
            copy_motion.queue_quiet_hand_sliders(prep, rig, plan.start, plan.end)
        pose_library.queue_switches(prep, scene, plan)
    rig.update_tag()
    records = []
    solver = pose_library._Solver(scene, rig, plan.names)
    try:
        for index, position in enumerate(plan.positions):
            turns, offset = store.frame_at(item, position)
            scene.frame_set(start + index)
            solver.weight, solver.placed = None, {}   # set again on every frame, as the old aim() did
            solver.aim(pose_library._desired(rig, plan.known, item, turns, offset, plan.names),
                       store.blend_weight(index, plan.count, ease))
            context.view_layer.update()
            records.append(solver.read())
    finally:
        solver.close()
    paths = {plan.known[name].control.path_from_id("rotation_quaternion") for name in plan.names}
    if "torso" in plan.names:
        paths.add(plan.known["torso"].control.path_from_id("location"))
    for curve in keyops.fcurves(rig):
        if curve.data_path in paths:
            for point in reversed(list(curve.keyframe_points)):
                if plan.start - 1e-4 <= point.co.x <= plan.end + 1e-4:
                    curve.keyframe_points.remove(point)
    last = {}
    for index, values in enumerate(records):
        for name, (location, rotation) in values.items():
            control = plan.known[name].control
            control.rotation_mode = "QUATERNION"
            if name in last:
                rotation.make_compatible(last[name])
            last[name] = rotation
            control.rotation_quaternion = rotation
            control.keyframe_insert("rotation_quaternion", frame=start + index)
            if name == "torso":
                control.location = location
                control.keyframe_insert("location", frame=start + index)
    scene.frame_set(start)
    return spec


# ---------------------------------------------------------------- outcome readers
def body_outcome(rig, spec):
    """The body a paste left on `rig`, for the controls of `spec` (made by reference_body while its file was open):
    (fingerprints over every key field of the channels of the controls that were quaternions, plus the torso's
    location, {control: [orientation per pasted frame]} of the others). Controls in Euler or axis-angle mode keep
    their mode since S1-50 (RELIABILITY-08), so they are compared by the orientation their keys give."""
    prints, turns = {}, {}
    frames = range(spec["start"], spec["end"] + 1)
    for name in spec["names"]:
        bone = rig.pose.bones[name]
        if spec["modes"][name] == "QUATERNION":
            path = bone.path_from_id("rotation_quaternion")
            for index in range(4):
                curve = keyops.find_fcurve(rig, path, index)
                prints[(path, index)] = keyops.curve_fingerprint(curve) if curve is not None else None
        else:
            prop, width = pose_library.rotation_prop(bone.rotation_mode)
            curves = [keyops.find_fcurve(rig, bone.path_from_id(prop), index) for index in range(width)]
            rows = []
            for frame in frames:
                v = [curve.evaluate(frame) if curve is not None else 0.0 for curve in curves]
                if bone.rotation_mode == "QUATERNION":
                    rows.append(Quaternion(v).normalized())
                elif bone.rotation_mode == "AXIS_ANGLE":
                    rows.append(Quaternion(v[1:], v[0]))
                else:
                    rows.append(Euler(v, bone.rotation_mode).to_quaternion())
            turns[name] = rows
        if name == "torso":
            path = bone.path_from_id("location")
            for index in range(3):
                curve = keyops.find_fcurve(rig, path, index)
                prints[(path, index)] = keyops.curve_fingerprint(curve) if curve is not None else None
    return prints, turns


def same_body(reference, mine):
    """(ok, detail): every quaternion control's curves identical, every other control within 0.001 deg."""
    ref_prints, ref_turns = reference
    my_prints, my_turns = mine
    differs = [key for key in ref_prints if ref_prints[key] != my_prints.get(key)]
    worst = max((a.rotation_difference(b).angle for name in ref_turns for a, b in zip(ref_turns[name], my_turns[name])),
                default=0.0)
    ok = not differs and all(ref_prints.values()) and math.degrees(worst) < 1e-3 and set(ref_turns) == set(my_turns)
    return ok, "%d curves identical, %d Euler controls within %.2g deg; differ: %s" % (
        len(ref_prints) - len(differs), len(ref_turns), math.degrees(worst), differs[:2])


def modes_kept(rig, spec):
    return all(rig.pose.bones[name].rotation_mode == mode for name, mode in spec["modes"].items())


def values_by_frame(rig, path, frames):
    """A property's value on each frame as the action gives it (its fixed value when it has no curve)."""
    curve = keyops.find_fcurve(rig, path)
    if curve is None or not len(curve.keyframe_points):
        value = float(rig.path_resolve(path))
        return [value for _frame in frames]
    return [round(float(curve.evaluate(frame)), 6) for frame in frames]


def switch_paths(rig):
    return [bone.path_from_id('["IK_FK"]') for bone in rig.pose.bones if "IK_FK" in bone]


def hand_paths(rig):
    from setup_wizard.kyoushvi import hand_sliders
    return [hand_sliders.slider_path(rig, prop) for prop in hand_sliders.all_props()
            if prop in hand_sliders.home_of(rig, prop)]


def curve_prints(rig):
    return {(curve.data_path, curve.array_index): keyops.curve_fingerprint(curve) for curve in keyops.fcurves(rig)}


def gaze_paths(rig):
    """The channels eye_gaze's own writer keys on this rig (it writes them itself, unowned: see the spec)."""
    from setup_wizard.kyoushvi import eye_gaze, face_sliders
    way = eye_gaze.writer(bpy.context, rig)
    if way is None:
        return set()
    if way.mode == "control":
        return {rig.pose.bones[way.control].path_from_id("location")}
    return {face_sliders.slider_path(rig, face_sliders.prop_name(name)) for name in eye_gaze.axis_keys(way.directions)}


def own_keys_outside(rig, path, start, end):
    """(frame, value) of a curve's keys outside [start - 1, end + 1], exactly as stored."""
    curve = keyops.find_fcurve(rig, path)
    return [tuple(point.co) for point in curve.keyframe_points
            if point.co.x < start - 1 - 1e-3 or point.co.x > end + 1 + 1e-3] if curve is not None else []


def old_hand_values(rig, path, start, end, frames):
    """A hand slider's values on `frames` as the code before S1-50 left it under a copy over [start, end]: its keys
    in the range removed and 0 keyed at start and end (keyframe_insert: BEZIER, auto clamped), so it ramped down from
    its previous key and back up to its next one. Worked out on a scratch empty, from the slider's keys now."""
    curve = keyops.find_fcurve(rig, path)
    if curve is None or not len(curve.keyframe_points):
        value = float(rig.path_resolve(path))
        return [value if frame < start - 1 or frame > end + 1 else 0.0 for frame in frames]
    keys = [(point.co.x, point.co.y) for point in curve.keyframe_points]
    scratch = bpy.data.objects.new("S1-50 scratch", None)
    try:
        scratch["v"] = 0.0
        keyops.write(scratch, None, '["v"]', 0, [k[0] for k in keys], [k[1] for k in keys])
        copy = keyops.find_fcurve(scratch, '["v"]')
        keyops.remove_keys(copy, frame_range=(start, end))
        keyops.write(scratch, None, '["v"]', 0, [start, end], [0.0, 0.0])
        return [round(float(copy.evaluate(frame)), 6) for frame in frames]
    finally:
        action = scratch.animation_data.action if scratch.animation_data else None
        bpy.data.objects.remove(scratch)
        if action is not None and action.users == 0:
            bpy.data.actions.remove(action)


def scene_state():
    """What a stopped job must leave as it found it, besides the keys."""
    scene = bpy.context.scene
    twin = bpy.data.objects.get(invariants.TWIN)
    animation = twin.animation_data if twin is not None else None
    return {"hidden": {obj.name: obj.hide_viewport for obj in scene.objects},
            "objects": sorted(obj.name for obj in bpy.data.objects),
            "frame": scene.frame_current,
            "twin": (animation.action.name if animation and animation.action else None,
                     animation.action_slot.identifier if animation and animation.action_slot else None)}


def every_frame_fk(scene):
    """The path S1-50 locks: a key on every frame (set by the callers) and FK limbs. Since Q-05 the buttons default
    to IK limbs (MOTION-06); those are checked in tests/kyoushvi/q05_*.py."""
    scene.ky_keys_every_frame = True
    scene.ky_copy_limbs = "FK"


def open_base():
    ctx = invariants.open_file(BASE)
    scene = ctx.scene
    # D-5 (Q-06): the keys are compared field for field with the code before S1-50, so they are kept as made (the
    # thinning Every-frame keys off gives is measured by q_06_thin_blender.py and q_06_wiring_blender.py)
    scene.ky_keys_every_frame = True
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = START, END
    scene.ky_copy_source = ctx.twin
    scene.ky_copy_hair = False
    scene.ky_library_part, scene.ky_library_flip = "WHOLE", False
    every_frame_fk(scene)
    return ctx


def copy_item(ctx, first, last):
    return copy_motion.capture(bpy.context, ctx.twin, first, last, face=True, move=True)


# ---------------------------------------------------------------- synthetic characters
FPS = 30
START, END = 31, 120
BASE = invariants.base_file(WORK, FPS, seeded=True)

# capture: the new reader gives exactly the numbers the old one did
ctx = open_base()
rest_old, frames_old, offsets_old = reference_capture(ctx.twin, START, END)
item = copy_item(ctx, START, END)
check("capture: the body read once per rig gives exactly the pre-S1-50 numbers (%d frames)" % (END - START + 1),
      item["rest"] == rest_old and item["frames"] == frames_old and item["root"] == offsets_old,
      (len(item["frames"]), len(frames_old)))

# reference paste on Hero
before_switch = {path: values_by_frame(ctx.hero, path, range(1, 182)) for path in switch_paths(ctx.hero)}
before_hands = {path: values_by_frame(ctx.hero, path, range(1, 182)) for path in hand_paths(ctx.hero)}
old_hands = {path: old_hand_values(ctx.hero, path, START, END, range(1, 182)) for path in hand_paths(ctx.hero)}
own_hand_keys = {path: own_keys_outside(ctx.hero, path, START, END) for path in hand_paths(ctx.hero)}
prints_before = curve_prints(ctx.hero)
modes_before = {bone.name: bone.rotation_mode for bone in ctx.hero.pose.bones}
started = time.perf_counter()
spec = reference_body(ctx.hero, item, START)
reference_seconds = time.perf_counter() - started
reference = body_outcome(ctx.hero, spec)

# the button on a fresh copy of the same file
ctx = open_base()
activity.clear()
started = time.perf_counter()
result = bpy.ops.kyoushvi.copy_motion()
copy_seconds = time.perf_counter() - started
ok, detail = same_body(reference, body_outcome(ctx.hero, spec))
check("Copy Motion: body keys identical to the pre-S1-50 code, every key field", result == {"FINISHED"} and ok,
      (result, detail))
check("RELIABILITY-08: every control keeps its rotation mode (chest XYZ and shoulders YXZ stay Euler)",
      modes_kept(ctx.hero, spec) and {spec["modes"][n] for n in spec["names"]} != {"QUATERNION"},
      sorted({spec["modes"][n] for n in spec["names"]}))
paths = {path for path, _index in reference[0]}
note("synthetic %d frames: reference %.2f s, Copy Motion (capture + paste) %.2f s" % (
    END - START + 1, reference_seconds, copy_seconds))

frames_all = list(range(1, 182))
outside = [index for index, frame in enumerate(frames_all) if frame < START - 1 or frame > END + 1]
inside = [index for index, frame in enumerate(frames_all) if START <= frame <= END]
after_switch = {path: values_by_frame(ctx.hero, path, frames_all) for path in switch_paths(ctx.hero)}
kept = [path for path in after_switch
        if [after_switch[path][i] for i in outside] != [before_switch[path][i] for i in outside]]
fk_inside = all(after_switch[path][i] == 1.0 for path in after_switch for i in inside)
check("MOTION-V1: the IK/FK switches are FK on the copied frames only; every frame outside keeps its value",
      len(after_switch) == 4 and not kept and fk_inside, (kept, fk_inside))
constant = [keyops.find_fcurve(ctx.hero, path).keyframe_points[0].interpolation for path in after_switch]
check("MOTION-V1: the switches are CONSTANT holds (no in-between values)", set(constant) == {"CONSTANT"}, constant)
after_hands = {path: values_by_frame(ctx.hero, path, frames_all) for path in hand_paths(ctx.hero)}
edges = [index for index, frame in enumerate(frames_all) if frame in (START - 1, END + 1)]


def worst(values, of):
    return max(abs(values[path][i] - before_hands[path][i]) for path in values for i in of)


check("hand sliders: 0 on the copied frames, and exactly their own values on the frames just before and after",
      after_hands and all(after_hands[p][i] == 0.0 for p in after_hands for i in inside)
      and worst(after_hands, edges) < 1e-6, (len(after_hands), worst(after_hands, edges)))
check("hand sliders: every key of their own outside the copied frames is kept exactly (frame and value)",
      all(own_keys_outside(ctx.hero, path, START, END) == keys for path, keys in own_hand_keys.items())
      and any(own_hand_keys.values()))
# Between those keys and the copied frames the curve changes as for any key put in (auto-clamped handles follow
# their new neighbours); before S1-50 the slider ramped from its previous key down to 0 and back up instead.
check("hand sliders outside the copied frames move at most a third of what they did before S1-50",
      worst(after_hands, outside) <= worst(old_hands, outside) / 3.0,
      "now %.3f, before S1-50 %.3f" % (worst(after_hands, outside), worst(old_hands, outside)))
owned = {(entry.data_path, entry.index): entry for entry in keyops.owned(ctx.hero, FEATURE)}
spans = [(entry.first, entry.last, entry.count) for key, entry in owned.items() if key in reference[0]]
check("ledger: every body curve is owned by '%s' on exactly the copied frames" % FEATURE,
      len(spans) == len(reference[0]) and set(spans) == {(float(START), float(END), END - START + 1)}, set(spans))
lines = [entry["text"] for entry in activity.entries()]
check("Activity: one line says what was copied, from whom, onto whom, which frames",
      any("copied onto" in text and "%d-%d" % (START, END) in text for text in lines), lines[:3])

# copying again: the same keys, the earlier copy is not stacked under the new one
first_values = {key: [tuple(point.co) for point in keyops.find_fcurve(ctx.hero, *key).keyframe_points]
                for key in reference[0]}
first_owned = sorted((e.data_path, e.index, e.first, e.last, e.count, e.displaced)
                     for e in keyops.owned(ctx.hero, FEATURE))
started = time.perf_counter()
again = bpy.ops.kyoushvi.copy_motion()
again_seconds = time.perf_counter() - started
again_owned = sorted((e.data_path, e.index, e.first, e.last, e.count, e.displaced)
                     for e in keyops.owned(ctx.hero, FEATURE))
drift = max(abs(a[1] - b[1]) for key in reference[0] for a, b in zip(
    first_values[key], [tuple(point.co) for point in keyops.find_fcurve(ctx.hero, *key).keyframe_points]))
same_frames = all([a[0] for a in first_values[key]]
                  == [p.co.x for p in keyops.find_fcurve(ctx.hero, *key).keyframe_points] for key in reference[0])
check("copying the same range again replaces the first copy: the same frames and ledger, nothing layered under it",
      again == {"FINISHED"} and again_owned == first_owned and same_frames, round(again_seconds, 2))
check("... and the same values within 0.01 deg (the target's own pose under the goals: float rounding only)",
      math.degrees(2.0 * drift) < 0.01, "%.2g" % drift)
note("copy again over its own keys: %.2f s" % again_seconds)

# the copy is a layer: taking it out gives back the character's own keys exactly
gaze = gaze_paths(ctx.hero)
keyops.clear_owned(ctx.hero, FEATURE)
prints_after = curve_prints(ctx.hero)
changed = sorted({key for key in set(prints_before) | set(prints_after)
                  if prints_before.get(key) != prints_after.get(key)})
check("Clear (keyops.clear_owned) after two copies gives back every key of Hero exactly as before (%d curves; "
      "the gaze, written by eye_gaze itself, is the only exception)" % len(prints_before),
      all(path in gaze for path, _index in changed), (changed[:4], sorted(gaze)))
note("curves the gaze writer changed for good: %d (%s)" % (len(changed), ", ".join(sorted(gaze))))

# a target with no animation of its own: frame k is read from the source and frame k-1 solved in one evaluation
CLEAN = invariants.base_file(WORK, FPS, seeded=False)


def open_clean():
    """Hero without keys of its own (the usual Copy Motion target), Twin keyed like a user's file."""
    import random
    ctx = invariants.open_file(CLEAN)
    invariants._seed_rig(ctx.twin, FPS, random.Random(2))
    scene = ctx.scene
    scene.ky_keys_every_frame = True   # D-5: compared with the code before S1-50, as in open_base
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = START, END
    scene.ky_copy_source = ctx.twin
    scene.ky_copy_hair = False
    scene.ky_library_part, scene.ky_library_flip = "WHOLE", False
    every_frame_fk(scene)
    return ctx


ctx = open_clean()
item = copy_item(ctx, START, END)
spec = reference_body(ctx.hero, item, START)
reference = body_outcome(ctx.hero, spec)
ctx = open_clean()
started = time.perf_counter()
facts = jobs.run_sync(copy_motion.copy_job(bpy.context, ctx.twin, ctx.hero, START, END, hair=False))
one_pass_seconds = time.perf_counter() - started
ok, detail = same_body(reference, body_outcome(ctx.hero, spec))
check("one pass (the target has no animation of its own): body keys identical to the pre-S1-50 code",
      facts.get("passes") == 1 and ok, (facts.get("passes"), detail))
note("one pass, %d frames: %.2f s" % (END - START + 1, one_pass_seconds))
everything = curve_prints(ctx.hero)
ctx = open_clean()
still = copy_motion._holds_still
copy_motion._holds_still = lambda *_args: False   # the same copy, forced through the two passes
try:
    facts = jobs.run_sync(copy_motion.copy_job(bpy.context, ctx.twin, ctx.hero, START, END, hair=False))
finally:
    copy_motion._holds_still = still
other = curve_prints(ctx.hero)
check("one pass and two passes give the same curves on the target: body, face, movement, switches (%d curves)"
      % len(everything), facts.get("passes") == 2 and other == everything,
      sorted(key for key in set(other) | set(everything) if other.get(key) != everything.get(key))[:3])
ctx = open_base()
facts = jobs.run_sync(copy_motion.copy_job(bpy.context, ctx.twin, ctx.hero, START, END, hair=False))
check("two passes when the target has keys of its own in the copied frames (its frames must be solved one by one)",
      facts.get("passes") == 2, facts.get("passes"))

# Esc in the middle of the paste changes nothing
ctx = open_base()
before_all = keyops.fingerprint(ctx.hero)
before_twin = keyops.fingerprint(ctx.twin)
props_before = {(bone.name, key): bone[key] for bone in ctx.hero.pose.bones for key in bone.keys()
                if isinstance(bone[key], (int, float))}
state_before = scene_state()
job = copy_motion.copy_job(bpy.context, ctx.twin, ctx.hero, START, END, hair=False)
runner = jobs.begin(job, undo=False, log=True)
while runner.running and runner.done < (END - START + 1) + 20:
    runner.tick(0.0)
seen_text = runner.text
in_paste = runner.running and runner.done >= (END - START + 1) + 20
twin_still = ctx.twin.animation_data.action is None   # stilled while the frames are stepped
runner.cancel("test")
props_after = {(bone.name, key): bone[key] for bone in ctx.hero.pose.bones for key in bone.keys()
               if isinstance(bone[key], (int, float))}
check("Esc during the paste: Hero's keys, switches and sliders are all as before", in_paste
      and keyops.fingerprint(ctx.hero) == before_all and props_after == props_before, (seen_text, runner.state))
check("Esc: rotation modes, Twin's keys and action, hidden objects and the frame are back; no helper is left",
      {b.name: b.rotation_mode for b in ctx.hero.pose.bones} == modes_before
      and keyops.fingerprint(ctx.twin) == before_twin and scene_state() == state_before,
      [k for k in state_before if scene_state()[k] != state_before[k]])
check("while the frames were stepped Twin (hidden) stood still: its action was off and is back now", twin_still)
check("the job shows progress: a total of capture + paste + keying, and a line per frame",
      job.total == 2 * (END - START + 1) + 1 and "copying frame" in seen_text, (job.total, seen_text))
check("Activity says the stop changed nothing",
      any("stopped" in entry["text"] and "Nothing was changed" in entry["text"] for entry in activity.entries()),
      [entry["text"] for entry in activity.entries()][:2])

# library Apply with Ease: the switches fade (BEZIER ramps, as before) and the body is identical
ctx = open_base()
motion = copy_item(ctx, 1, 48)
motion = dict(motion, name="Ramp", category="Test")
store.save_item(pose_library.config_root(), motion)
pose_library.refresh()
PASTE = 70
spec = reference_body(ctx.hero, motion, PASTE, "ARMS", 6)
reference = body_outcome(ctx.hero, spec)
ctx = open_base()
pose_library.refresh()
scene = ctx.scene
scene.ky_library_item, scene.ky_library_part, scene.ky_library_ease = "motion/Ramp", "ARMS", 6
scene.ky_copy_face = scene.ky_copy_move = False
scene.frame_set(PASTE)
applied = bpy.ops.kyoushvi.apply_library_item()
ok, detail = same_body(reference, body_outcome(ctx.hero, spec))
check("library Apply with Ease 6: body keys identical to the pre-S1-50 code (the influence changes near the ends)",
      applied == {"FINISHED"} and ok, detail)
switch = keyops.find_fcurve(ctx.hero, ctx.hero.pose.bones["upper_arm_parent.L"].path_from_id('["IK_FK"]'))
points = [(point.co.x, point.co.y, point.interpolation) for point in switch.keyframe_points] if switch else []
check("library Apply with Ease: the arm fades to FK over the ease and back (start, +6, end-6, end)",
      [p[:2] for p in points] == [(70.0, 0.0), (76.0, 1.0), (111.0, 1.0), (117.0, 0.0)], points)

# hair, cloth and chest are baked again with every other character hidden and still
ctx = open_base()
spring = {"HAIR": {"preset": "HAIR", "collide": False}}
seen = {}
original_rebake = secondary.rebake_spring_steps   # a generator inside the job since the review fix (FIX.md)


def spy(scene, rig, *args, **kwargs):
    seen["twin hidden"] = ctx.twin.hide_viewport
    seen["twin still"] = ctx.twin.animation_data.action is None
    seen["twin meshes hidden"] = all(obj.hide_viewport for obj in invariants.meshes_of(ctx.twin))
    return (yield from original_rebake(scene, rig, *args, **kwargs))


secondary.rebake_spring_steps = spy
try:
    item = copy_item(ctx, START, END)
    item["secondary"] = {"spring": spring, "chest": None}
    facts = copy_motion.apply(bpy.context, ctx.hero, item, START, "WHOLE", 0, True, False, False, True)
finally:
    secondary.rebake_spring_steps = original_rebake
check("hair & cloth are baked again inside a stepping block: the other character is hidden and stands still",
      seen == {"twin hidden": True, "twin still": True, "twin meshes hidden": True}
      and "hair & cloth" in facts["hair"], (seen, facts["hair"], facts["problem"]))
check("... and everything is shown again afterwards", not ctx.twin.hide_viewport
      and ctx.twin.animation_data.action is not None)

# a keyed library pose switches to FK from its frame on and leaves the frames before it alone (MOTION-V1)
ctx = open_base()
pose = copy_motion.capture(bpy.context, ctx.twin, 40, 40, kind="pose")
pose = dict(pose, name="Stand", category="Test")
store.save_item(pose_library.config_root(), pose)
pose_library.refresh()
scene = ctx.scene
POSE_AT = 60
for path in switch_paths(ctx.hero):   # one limb already animated in IK and FK, the others not keyed
    if "upper_arm_parent.R" in path:
        keyops.write(ctx.hero, None, path, 0, [1, 20], [0.0, 1.0], interpolation="CONSTANT")
before_switch = {path: values_by_frame(ctx.hero, path, range(1, POSE_AT)) for path in switch_paths(ctx.hero)}
scene.ky_library_item, scene.ky_library_part, scene.ky_library_key, scene.ky_library_blend = "pose/Stand", "WHOLE", \
    True, 1.0
scene.frame_set(POSE_AT)
posed = bpy.ops.kyoushvi.apply_library_item()
after_switch = {path: values_by_frame(ctx.hero, path, range(1, POSE_AT)) for path in switch_paths(ctx.hero)}
from_pose = {path: values_by_frame(ctx.hero, path, range(POSE_AT, 181)) for path in switch_paths(ctx.hero)}
check("MOTION-V1: a keyed library pose leaves every frame before it as it was",
      posed == {"FINISHED"} and after_switch == before_switch,
      [p for p in before_switch if before_switch[p] != after_switch[p]])
check("MOTION-V1: ... and is FK from its frame on (until the switch's own next key)",
      all(set(values) == {1.0} for values in from_pose.values()),
      {p[-25:]: sorted(set(v)) for p, v in from_pose.items()})


# ---------------------------------------------------------------- real characters (optional)
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
CHANGLI = HARNESS / "WUTHERING_WAVES" / "Changli_result.blend"
YVONNE = HARNESS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"


def open_real(frames):
    """Changli's result file (opened, never saved) with Yvonne appended next to her, Changli keyed over `frames`
    frames at 30 fps (sparse keys on arms, chest, head, a leg, the hips and three face sliders), Yvonne picked."""
    from setup_wizard.kyoushvi import face_sliders
    from setup_wizard.kyoushvi import performance_mode as pm
    bpy.ops.wm.open_mainfile(filepath=str(CHANGLI), load_ui=False)
    scene = bpy.context.scene
    changli = pm.find_characters(scene)[0]
    with bpy.data.libraries.load(str(YVONNE)) as (found, wanted):
        wanted.objects = list(found.objects)
    yvonne = next(o for o in wanted.objects if o is not None and o.type == "ARMATURE" and o.get("gacha_game"))
    for obj in wanted.objects:
        if obj is not None and (obj is yvonne or obj.parent is yvonne or any(
                m.type == "ARMATURE" and m.object is yvonne for m in getattr(obj, "modifiers", []))):
            scene.collection.objects.link(obj)
    yvonne.location.x += 1.5
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.ky_keys_every_frame = True   # D-5: compared with the code before S1-50, as in open_base
    scene.frame_start, scene.frame_end = 1, frames
    scene.use_preview_range = False
    face_sliders.set_up(scene, changli)
    owner = face_sliders.owner(changli)
    for frame in range(1, frames + 1, 15):
        phase = frame / 30.0
        for name, axis, amount in (("upper_arm_fk.L", (0, 1, 0), 40), ("upper_arm_fk.R", (0, 1, 0), 35),
                                   ("forearm_fk.L", (1, 0, 0), 30), ("chest", (1, 0, 0), 10),
                                   ("head", (0, 0, 1), 15), ("thigh_fk.L", (1, 0, 0), 20)):
            bone = changli.pose.bones[name]
            bone.rotation_mode = "QUATERNION"
            bone.rotation_quaternion = Quaternion(axis, math.radians(amount * math.sin(phase * 2.1 + len(name))))
            bone.keyframe_insert("rotation_quaternion", frame=frame)
        torso = changli.pose.bones["torso"]
        torso.location = (0.02 * math.sin(phase), 0.0, 0.03 * math.sin(phase * 3))
        torso.keyframe_insert("location", frame=frame)
        for key in ("A", "M_Smile_L", "E_Close"):
            prop = face_sliders.prop_name(key)
            if prop in owner:
                owner[prop] = 0.5 + 0.5 * math.sin(phase * 1.7 + len(key))
                owner.keyframe_insert('["%s"]' % prop, frame=frame)
    reason = character.pick(bpy.context, yvonne)   # as the character picker does: Pose Mode moves to Yvonne
    scene.ky_copy_source = changli
    scene.ky_copy_hair = False
    scene.ky_library_part, scene.ky_library_flip = "WHOLE", False
    every_frame_fk(scene)
    return scene, changli, yvonne, reason


if os.environ.get("R5_SKIP_HARNESS") or not (CHANGLI.is_file() and YVONNE.is_file()):
    print("SKIP harness characters (R5_SKIP_HARNESS or no %s)" % HARNESS)
else:
    SHORT = 120
    scene, changli, yvonne, reason = open_real(SHORT)
    item = copy_motion.capture(bpy.context, changli, 1, SHORT)
    spec = reference_body(yvonne, item, 1)
    reference = body_outcome(yvonne, spec)
    scene, changli, yvonne, reason = open_real(SHORT)
    facts = jobs.run_sync(copy_motion.copy_job(bpy.context, changli, yvonne, 1, SHORT, hair=False))
    ok, detail = same_body(reference, body_outcome(yvonne, spec))
    check("Changli -> Yvonne, %d frames: body keys identical to the pre-S1-50 code (%d pass)" % (
        SHORT, facts.get("passes", 0)), ok and modes_kept(yvonne, spec), (reason, detail))

    scene, changli, yvonne, reason = open_real(LONG)
    activity.clear()
    started = time.perf_counter()
    result = bpy.ops.kyoushvi.copy_motion()
    took = time.perf_counter() - started
    print("Changli -> Yvonne, %d frames, hair off: %.1f s (%.2f ms a frame)" % (LONG, took, 1000.0 * took / LONG))
    print("\n".join(entry["text"] for entry in activity.entries()))
    torso = keyops.find_fcurve(yvonne, yvonne.pose.bones["torso"].path_from_id("rotation_quaternion"), 0)
    keyed = [point.co.x for point in torso.keyframe_points] if torso else []
    check("Changli -> Yvonne, %d frames: a key on every frame" % LONG,
          result == {"FINISHED"} and keyed == [float(f) for f in range(1, LONG + 1)], (result, len(keyed)))
    # The 30 s budget is wall-clock time on a shared laptop (34-40 s measured in the review, 26 s in the lane):
    # enforced in the full tier, where runs are timed on purpose. The fast tier keeps a check that catches a real
    # regression (an O(n^2) path doubles the time) without turning red on a busy machine.
    if os.environ.get("ANIMATE_TIER", "full") == "full":
        check("Changli -> Yvonne, %d frames with hair off in under %d s (MOTION-15)" % (LONG, TIME_LIMIT),
              took < TIME_LIMIT, "%.1f s" % took)
    else:
        print("INFO MOTION-15 budget %d s is checked in the full tier; this run took %.1f s" % (TIME_LIMIT, took))
        check("Changli -> Yvonne, %d frames with hair off in under %d s, twice the budget (fast tier)"
              % (LONG, 2 * TIME_LIMIT), took < 2 * TIME_LIMIT, "%.1f s" % took)

failed = [name for name, ok in RESULTS if not ok]
print("S1-50 copy bulk: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)))
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
