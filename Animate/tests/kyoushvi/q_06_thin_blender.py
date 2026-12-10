# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-06 Bezier-aware key thinning in Blender: the acceptance rows of docs/kyoushvi/specs/Q-06.md, section 2.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_06_thin_blender.py

Synthetic characters of tools/kyoushvi/qa/invariants.py for the rows that need scenes the harness has not (a 900-frame
spring with 146 hair and cloth bones walking with head turns, a 240-frame Copy Motion dance, a file seeded with user
keys), plus Changli from the harness for PERF-12's own verify (900-frame Make Spring). The scenes and every number come
from tools/kyoushvi/qa/q_06_thin.py, loaded as a module: deviations from FCurve.evaluate and the evaluated pose,
ownership from keyops.fingerprint, never from the thinner's own report. Thresholds are ROADMAP-10 / AUDIT-10 numbers
written here (P0-10), never keyops' constants.

    30 fps   spring (PERF-12), dance (MOTION-08), ledger (data safety), kinds (plain curves), an "old file"
    24, 60   spring and ledger again (frame-rate independence; ratios reported, not judged)
    extras   Blender's enum values, Euler orders against mathutils, the curve model against FCurve.evaluate,
             curves with modifiers / locked / incomplete rotations left alone, owners without keys
    Changli  E:/Keshii/Dev/test-runs (read only; R206_SKIP_HARNESS=1 skips it): a 900-frame walk at the file's own
             rate, Make Spring (Both, the panel's Feels) with Collide off and on, thin_owned: ratio (judged on the
             smooth bake; with Collide the bake jitters and the ratio is reported), deviation, others, Clear

Time limits (8 s for the 900-frame spring, a job step 0.25 s planning and 1 s writing) are wall-clock budgets of the
spec for an idle machine: enforced in the full tier (ANIMATE_TIER=full); the fast tier checks twice the budget.
"""
import importlib.util
import os
import random
import tempfile
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler

ROOT = Path(__file__).resolve().parents[2]
METRIC = ROOT / "tools" / "kyoushvi" / "qa" / "q_06_thin.py"
TIER = os.environ.get("ANIMATE_TIER", "full")
FULL = TIER == "full"

# ROADMAP-10 Q-06 and AUDIT-10 PERF-12 / MOTION-08 (numbers, not keyops constants)
RATIO = 5.0                 # "5-10x fewer keys" (more than 10x is not a failure while the deviation holds)
DEG = 0.3                   # PERF-12: deviation under 0.3 degrees; D-5 default tolerance
MOTION08_DEG = 0.5          # MOTION-08: max deviation < 0.5 degrees
MOTION08_KEYS = 0.25        # MOTION-08: on average <= 1 key per 4 frames
MM = 0.5                    # ROADMAP-10 Q-06: 0.5 mm
SCALE_TOL, VALUE_TOL = 0.001, 0.01      # the tolerances the kinds scenario passes for scale and other values
AGAIN = 0.01                # spec: a second call removes at most 1 % more keys
SECONDS = 8.0               # spec 4.7: 900-frame spring, idle machine
PLAN_STEP, WRITE_STEP = 0.25, 1.0       # spec 2: a job's planning step and its writing step
BUDGET = 1.0 if FULL else 2.0           # the fast tier checks twice the wall-clock budgets
MODEL = 1e-6                # spec 4.4: model against FCurve.evaluate, times the value range
CHANGLI = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs")) / "WUTHERING_WAVES" / \
    "Changli_result.blend"
SKIP_HARNESS = os.environ.get("R206_SKIP_HARNESS") == "1"

RESULTS = []


_GATE = []    # the expected-red registry (qa/expected_red.py), loaded on the first check


def check(name, ok, detail=""):
    """PASS / FAIL, or XFAIL / XPASS for a check registered in qa/expected_red.json (L-spring merge: PERF-12)."""
    if not _GATE:
        _GATE.append(load("expected_red", ROOT / "tools" / "kyoushvi" / "qa" / "expected_red.py"))
    red = _GATE[0]
    entry = red.Registry.load().match(name, Path(__file__).name)
    kind = red.verdict(bool(ok), entry)
    RESULTS.append((name, kind in (red.PASS, red.XFAIL)))
    print(red.line(kind, name, str(detail) if detail != "" else "", entry), flush=True)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


metric = load("q_06_thin", METRIC)
reference = load("q_06_reference", ROOT / "tests" / "kyoushvi" / "q_06_reference.py")
metric.use_checkout(ROOT)
invariants = metric.invariants


# ---------------------------------------------------------------- the spec's rows
def spring_rows(numbers, fps, full_rows):
    tag = "spring %d fps" % fps
    print("INFO %s: %d -> %d keys (%.3fx), %.5f deg on frames, %.5f between, pose %.5f, keys per bone %s, %s s"
          % (tag, numbers["keys_before"], numbers["keys_after"], numbers["ratio"], numbers["max_deg"],
             numbers["max_deg_between"], numbers.get("pose_max_deg", -1), numbers["keys_per_bone"],
             numbers["seconds_runs"]))
    if full_rows:
        check("%s: at least %gx fewer keys (ROADMAP Q-06, PERF-12)" % (tag, RATIO), numbers["ratio"] >= RATIO,
              numbers["ratio"])
    check("%s: under %g deg on every frame (PERF-12)" % (tag, DEG), numbers["max_deg"] < DEG, numbers["max_deg"])
    check("%s: under %g deg every eighth of a frame between" % (tag, DEG), numbers["max_deg_between"] < DEG,
          numbers["max_deg_between"])
    if "pose_max_deg" in numbers:
        check("%s: under %g deg in the evaluated pose" % (tag, DEG), numbers["pose_max_deg"] < DEG,
              numbers["pose_max_deg"])
    check("%s: kept keys on whole frames, no key on a new frame (MOTION-08)" % tag,
          numbers["keys_off_whole_frames"] == 0 and numbers["keys_on_new_frames"] == 0,
          (numbers["keys_off_whole_frames"], numbers["keys_on_new_frames"]))
    check("%s: the four quaternion channels of a bone share their frames" % tag,
          numbers["groups_not_sharing_frames"] == 0, numbers["groups_not_sharing_frames"])
    check("%s: other curves of the rig and the other character bit-identical" % tag,
          numbers["other_curves_identical"] and numbers["other_character_identical"])
    check("%s: Clear after thinning = Clear of the dense bake" % tag, numbers["clear_equals_dense_clear"])
    check("%s: no temporary action left behind" % tag, numbers["actions_left_behind"] == [],
          numbers["actions_left_behind"])
    again = numbers.get("again")
    if again is not None:
        check("%s: a second call removes at most %d %% more keys" % (tag, AGAIN * 100),
              again["keys_removed"] <= AGAIN * numbers["keys_after"], again["keys_removed"])
        check("%s: after a second call still under %g deg from the dense bake" % (tag, DEG),
              again["max_deg"] < DEG and again["max_deg_between"] < DEG, (again["max_deg"], again["max_deg_between"]))
    print("INFO %s: .blend %d -> %d bytes" % (tag, numbers["blend_bytes_dense"], numbers["blend_bytes_after"]))
    if not full_rows:
        return
    seconds = numbers["seconds"]
    check("%s: thinning in %g s or less (%s budget %g s; median of %d)" % (tag, SECONDS * BUDGET, TIER, SECONDS,
                                                                           len(numbers["seconds_runs"])),
          seconds <= SECONDS * BUDGET, seconds)
    linear = numbers["linear_rule"]
    check("%s: fewer keys than the straight-line rule of lipsync._thin at %g deg, which strays over %g deg in "
          "Blender's curve (PERF-12)" % (tag, DEG, DEG),
          numbers["keys_after"] < linear["keys"] and linear["max_deg_blender"] > DEG,
          (numbers["keys_after"], linear["keys"], linear["max_deg_blender"]))
    job = numbers["job"]
    check("%s: as a job, planning steps up to %g s and the writing step up to %g s" % (
        tag, PLAN_STEP * BUDGET, WRITE_STEP * BUDGET),
        job["longest_planning_step_s"] <= PLAN_STEP * BUDGET and job["write_step_s"] <= WRITE_STEP * BUDGET,
        (job["longest_planning_step_s"], job["write_step_s"], job["steps"]))
    check("%s: the job leaves the same keys as thin_owned" % tag, job["same_keys_as_thin_owned"])
    stopped = job["stopped_halfway"]
    check("%s: a job stopped halfway (Esc) changes nothing and leaves no temporary action" % tag,
          stopped["fingerprint_unchanged"] and stopped["actions_left_behind"] == [], stopped)


def dance_rows(numbers):
    for run, tol in zip(numbers["runs"], (MOTION08_DEG, DEG)):
        tag = "dance 240 frames, tol %g deg" % tol
        print("INFO %s: %d -> %d keys (%.3fx), %.4f keys per frame (moving %.4f), %.5f deg quaternion, %.5f deg "
              "Euler, %.5f mm" % (tag, run["keys_before"], run["keys_after"], run["ratio"], run["keys_per_frame"],
                                  run["keys_per_frame_moving"], run["max_deg_quaternion"], run["max_deg_euler"],
                                  run["max_mm_location"]))
        check("%s: on average 1 key per 4 frames or fewer (MOTION-08)" % tag,
              run["keys_per_frame"] <= MOTION08_KEYS and run["keys_per_frame_moving"] <= MOTION08_KEYS,
              (run["keys_per_frame"], run["keys_per_frame_moving"]))
        check("%s: under %g deg (quaternion and Euler) and %g mm" % (tag, tol, MM),
              run["max_deg_quaternion"] < tol and run["max_deg_euler"] < tol and run["max_mm_location"] < MM,
              (run["max_deg_quaternion"], run["max_deg_euler"], run["max_mm_location"]))
        check("%s: channels share frames, keys on whole frames" % tag,
              run["groups_not_sharing_frames"] == 0 and run["keys_off_whole_frames"] == 0
              and run["keys_on_new_frames"] == 0)
        check("%s: IK/FK switch holds and sliders untouched" % tag, run["switch_keys_kept"])
        check("%s: other curves bit-identical, Clear after thinning = Clear of the dense paste" % tag,
              run["other_curves_identical"] and run["clear_equals_dense_clear"])


LEDGER_ROWS = ("clear_exact", "foreign_keys_identical", "other_curves_identical", "probe_cleared_gives_thinned_back",
               "probe_cleared_gives_thinned_back_values", "clear_probe_then_spring_exact",
               "clear_spring_then_probe_exact", "update_then_clear_exact", "ledger_empty_after_clear")


def ledger_rows(numbers, fps):
    tag = "ledger %d fps" % fps
    print("INFO %s: %d -> %d keys, %.5f / %.5f deg, user keys set aside %d, restored by Clear %d"
          % (tag, numbers["keys_dense"], numbers["keys_after"], numbers["max_deg"], numbers["max_deg_between"],
             numbers["user_keys_set_aside_by_the_bake"], numbers["clear_restored_keys"]))
    check("%s: keys were thinned" % tag, numbers["keys_after"] < numbers["keys_dense"])
    check("%s: under %g deg on frames and between" % (tag, DEG),
          numbers["max_deg"] < DEG and numbers["max_deg_between"] < DEG)
    for row in LEDGER_ROWS:
        check("%s: %s" % (tag, row.replace("_", " ")), numbers[row])
    check("%s: user keys on the hair curves outside the bake: the curve there unchanged (0.0)" % tag,
          numbers["curve_outside_bake_max_change"] == 0.0, numbers["curve_outside_bake_max_change"])
    check("%s: Update on the thinned file keeps the channels' frames shared" % tag,
          numbers["update_groups_not_sharing_frames"] == 0)
    check("%s: Clear gives back the user keys the bake set aside" % tag,
          numbers["clear_restored_keys"] == numbers["user_keys_set_aside_by_the_bake"],
          (numbers["clear_restored_keys"], numbers["user_keys_set_aside_by_the_bake"]))
    part = numbers["partial"]
    check("%s: part (frames %s, hair only): thinned, under %g deg, the rest bit-identical, Clear exact"
          % (tag, part["frames"], DEG),
          part["keys_after"] < part["keys_before"] and part["max_deg"] < DEG and part["max_deg_between"] < DEG
          and part["keys_outside_range_identical"] and part["other_paths_identical"] and part["clear_exact"],
          (part["keys_before"], part["keys_after"], part["max_deg"]))


def kinds_rows(numbers):
    plain, tolerant = numbers["runs"]
    for name, unit_limit in (("quaternion", DEG), ("euler", DEG), ("axis_angle", DEG), ("location", MM),
                             ("mixed", DEG)):
        kind = plain["kinds"][name]
        check("kinds: %s thinned (%d -> %d) and under %g %s every eighth of a frame"
              % (name, kind["keys_before"], kind["keys_after"], unit_limit, kind["unit"]),
              kind["keys_after"] < kind["keys_before"] and kind["max"] < unit_limit, kind["max"])
    for name in ("scale", "custom", "shape_key"):
        check("kinds: %s left alone with the default tolerances (bit-identical)" % name,
              plain["kinds"][name]["untouched"])
    for name, limit in (("scale", SCALE_TOL), ("custom", VALUE_TOL), ("shape_key", VALUE_TOL)):
        kind = tolerant["kinds"][name]
        check("kinds: %s with tol %g thinned (%d -> %d), under it" % (name, limit, kind["keys_before"],
                                                                     kind["keys_after"]),
              kind["keys_after"] < kind["keys_before"] and kind["max"] < limit, kind["max"])
    for run in (plain, tolerant):
        check("kinds (%s): Constant, Linear, Vector, Free, Aligned keys bit-identical, the curve around them "
              "unchanged" % run["call"],
              run["mixed_special_keys_identical"] and run["mixed_curve_around_special_keys_max_change"] == 0.0,
              run["mixed_curve_around_special_keys_max_change"])
        check("kinds (%s): every kind keeps whole frames and shared frames" % run["call"],
              all(kind["keys_off_whole_frames"] == 0 and kind["channels_not_sharing_frames"] == 0
                  and kind["keys_on_new_frames"] == 0 for kind in run["kinds"].values()))


def old_file_rows(work, fps):
    """A ledger written by the packer before Q-06 (tests/kyoushvi/q_06_reference.py): thinning, Update and Clear
    give exactly what Clear gives on that file without thinning (COMMON 4, old files)."""
    keyops = metric.keyops_module()
    dense = metric._file(work, "q06_ledger_dense")
    ctx = invariants.open_file(dense)
    repacked = reference.old_ledger_text(keyops, ctx.hero)
    old = Path(work) / ("q06_ledger_oldpack_%dfps.blend" % fps)
    metric._save(old)
    ctx = invariants.open_file(old)
    keyops.clear_owned(ctx.hero, metric.SPRING)
    plain = keyops.fingerprint(ctx.hero)
    ctx = invariants.open_file(old)
    paths = {row.data_path for row in keyops.owned(ctx.hero, metric.SPRING)}
    others = keyops.fingerprint(ctx.hero, paths=lambda path: path not in paths), keyops.fingerprint(ctx.twin)
    thinned = keyops.thin_owned(ctx.hero, metric.SPRING)
    same_others = (keyops.fingerprint(ctx.hero, paths=lambda path: path not in paths),
                   keyops.fingerprint(ctx.twin)) == others
    keyops.clear_owned(ctx.hero, metric.SPRING)
    after_thin = keyops.fingerprint(ctx.hero)
    ctx = invariants.open_file(old)
    keyops.thin_owned(ctx.hero, metric.SPRING)
    ctx.scene.frame_current = 1
    metric._press("kyoushvi.bake_spring")             # Update on the thinned old file
    metric._press("kyoushvi.clear_spring")
    after_update = keyops.fingerprint(ctx.hero)
    check("old file %d fps (ledger packed the old way, %d records): thinned, other curves bit-identical"
          % (fps, repacked), thinned.keys_after < thinned.keys_before and same_others,
          (thinned.keys_before, thinned.keys_after))
    check("old file %d fps: Clear after thinning = Clear without thinning" % fps, after_thin == plain)
    check("old file %d fps: thinning, Update, Clear = Clear without thinning" % fps, after_update == plain)


# ---------------------------------------------------------------- extras (synthetic, quick)
def extras():
    keyops = metric.keyops_module()
    rna = bpy.types.Keyframe.bl_rna.properties
    codes = {"CONSTANT": keyops._IPO_CONSTANT, "LINEAR": keyops._IPO_LINEAR, "BEZIER": keyops._IPO_BEZIER}
    ok = all(rna["interpolation"].enum_items[name].value == code for name, code in codes.items())
    ok &= rna["handle_left_type"].enum_items["AUTO_CLAMPED"].value == keyops._HANDLE_AUTO_CLAMPED
    ok &= sorted(rna["type"].enum_items[name].value for name in ("KEYFRAME", "GENERATED")) == sorted(keyops._THIN_TYPES)
    check("extras: the thinner's enum codes are Blender's", ok)

    chance = random.Random(606)
    worst = 0.0
    for order in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"):
        for _ in range(30):
            angles = [chance.uniform(-3.0, 3.0) for _ in range(3)]
            mine = keyops._euler_quat(np, np.array(angles).reshape(3, 1), order)[:, 0]
            theirs = Euler(angles, order).to_quaternion()
            worst = max(worst, min(float(np.abs(mine - np.array(theirs)).max()),
                                   float(np.abs(mine + np.array(theirs)).max())))
    # mathutils computes in float32: agreement to its precision
    check("extras: Euler orders give mathutils' rotations", worst < 1e-6, worst)

    scene = bpy.context.scene
    holder = bpy.data.objects.new("Q06 Model", None)
    scene.collection.objects.link(holder)
    holder.animation_data_create().action = bpy.data.actions.new("Q06 Model Action")
    frames = np.arange(1.0, 61.0)
    cases = (("CONT_ACCEL", "CONSTANT", None), ("CONT_ACCEL", "LINEAR", None), ("NONE", "CONSTANT", None),
             ("NONE", "LINEAR", None), ("CONT_ACCEL", "LINEAR", "mixed"))
    worst, scale = 0.0, 1.0
    for index, (smoothing, extend, mixed) in enumerate(cases):
        curve = holder.animation_data.action.fcurve_ensure_for_datablock(holder, '["q06_model"]', index=index)
        curve.auto_smoothing = smoothing
        curve.extrapolation = extend
        values = np.cumsum([chance.uniform(-0.2, 0.2) for _ in frames])
        points = curve.keyframe_points
        points.add(len(frames))
        co = np.empty(len(frames) * 2, dtype=np.float32)
        co[0::2], co[1::2] = frames, values
        points.foreach_set("co", co)
        if mixed:
            for number, point in enumerate(points):
                if number % 7 == 2:
                    point.interpolation = "LINEAR"
                elif number % 7 == 4:
                    point.interpolation = "CONSTANT"
                elif number % 7 == 5:
                    point.handle_left_type = point.handle_right_type = "FREE"
                    point.handle_right = (point.co[0] + 0.45, point.co[1] + 0.1)
        curve.update()
        table = keyops._sorted_table(np, curve)
        xs = np.arange(frames[0] - 5.0, frames[-1] + 5.0, 0.125)
        model = keyops._curve_at(np, table, xs, curve.extrapolation)
        real = np.array([curve.evaluate(float(x)) for x in xs])
        scale = max(1.0, float(np.ptp(values)))
        worst = max(worst, float(np.abs(model - real).max()) / scale)
    check("extras: the curve model equals FCurve.evaluate (CONT_ACCEL and NONE, CONSTANT and LINEAR extrapolation, "
          "mixed keys), within %g of the range" % MODEL, worst <= MODEL, worst)

    # groups the thinner must leave alone
    other = bpy.data.objects.new("Q06 Skip", None)
    scene.collection.objects.link(other)
    other.animation_data_create().action = bpy.data.actions.new("Q06 Skip Action")
    curves = {}
    for path, channels in (("rotation_quaternion", 4), ("rotation_euler", 3), ("delta_rotation_quaternion", 3)):
        rows = metric._turn_rows(120, 70 + channels) if channels == 4 or path.startswith("delta") else \
            np.stack([metric._motion(120, 80 + index, 0.6) for index in range(3)])
        curves[path] = [metric._plain_curve(other, path, index, np.arange(1.0, 121.0), rows[index], "CONT_ACCEL")
                        for index in range(channels)]
    curves["rotation_quaternion"][1].modifiers.new("NOISE")
    curves["rotation_euler"][2].lock = True
    prints = {path: [keyops.curve_fingerprint(curve) for curve in group] for path, group in curves.items()}
    returned = keyops.thin_fcurves([curve for group in curves.values() for curve in group])
    reasons = dict(returned.skipped)
    check("extras: a group with an F-modifier, a locked curve, an incomplete rotation is skipped with its reason",
          reasons == {"rotation_quaternion": "modifiers", "rotation_euler": "locked",
                      "delta_rotation_quaternion": "incomplete rotation"}, reasons)
    check("extras: the skipped curves are bit-identical",
          all([keyops.curve_fingerprint(curve) for curve in group] == prints[path] for path, group in curves.items()))

    empty = bpy.data.objects.new("Q06 Empty", None)
    scene.collection.objects.link(empty)
    nothing = keyops.thin_owned(empty, "spring")
    check("extras: thin_owned on an object without an action changes nothing and says so",
          (nothing.keys_before, nothing.keys_after, nothing.curves, nothing.groups, nothing.skipped) == (0, 0, 0, 0, []),
          nothing)
    try:
        keyops.thin_owned(empty, "")
        check("extras: thin_owned without a feature name is refused", False)
    except ValueError:
        check("extras: thin_owned without a feature name is refused", True)
    check("extras: no temporary action left behind",
          not [action.name for action in bpy.data.actions if action.name.startswith("Animate thinning")])


def frame_curvature(rig):
    """How much the dense spring bake bends from one frame to the next: for each bone, the 90th percentile over
    frames of the angle between its rotation and the mean of its two neighbours' (degrees); the median bone and the
    worst bone. A smooth motion bends little per frame; jitter bends about as much as it moves."""
    keyops = metric.keyops_module()
    groups = metric.owned_groups(rig, metric.SPRING)
    bends = []
    for path, curves in groups.items():
        if not path.endswith("rotation_quaternion"):
            continue
        rows = []
        for curve in curves:
            co = np.empty(len(curve.keyframe_points) * 2, dtype=np.float32)
            curve.keyframe_points.foreach_get("co", co)
            rows.append(co[1::2].astype(np.float64))
        quat = keyops._unit_quat(np, np.array(rows))
        middle = keyops._unit_quat(np, quat[:, :-2] + quat[:, 2:])
        bends.append(float(np.percentile(np.degrees(keyops._quat_angle(np, quat[:, 1:-1], middle)), 90)))
    return float(np.median(bends)), float(max(bends))


def changli_rows(work):
    """PERF-12's verify on a real character: Changli (harness file, never saved there), a 900-frame walk, Make
    Spring for hair and clothes (Collide with Body off, then on: the panel's default), thin_owned on the saved copy
    (q_06_thin.measure_baked). The ROADMAP ratio is judged on the smooth bake; with Collide the bake jitters from
    frame to frame (measured here as frame_curvature) and a zig-zag cannot lose keys within 0.3 degrees, so that
    ratio is reported with the jitter, and everything else is judged."""
    if SKIP_HARNESS or not CHANGLI.exists():
        print("SKIP Changli (%s)" % ("R206_SKIP_HARNESS=1" if SKIP_HARNESS else "no %s" % CHANGLI), flush=True)
        return
    from setup_wizard.kyoushvi import character, walk_generator
    for collide in (False, True):
        bpy.ops.wm.open_mainfile(filepath=str(CHANGLI), load_ui=False)      # read only: copies go to `work`
        scene = bpy.context.scene
        rig = character.all_rigs(scene)[0]
        character.pick(bpy.context, rig)
        walk_generator.make_walk(rig, 1, dict(walk_generator.STYLES["CASUAL"]), forward=True, cycles=35)
        scene.frame_start, scene.frame_end = 1, 900
        scene.frame_set(1)
        scene.ky_motion_target = "BOTH"
        scene.ky_spring_collide = collide
        metric.keep_every_frame(scene)   # the dense bake as made; thin_owned below measures the thinning
        # Q-12: the Make Spring button writes the spring layer (its thinning: q_06_wiring_blender.py); thin_owned is
        # measured on the same bake keyed into the action through the ledger, as Magic and files before Q-12 hold it
        made = {"FINISHED"} if metric.bake_spring_in_action(scene, rig) else {"CANCELLED"}
        bend, bend_max = frame_curvature(rig)
        baked = Path(work) / ("q06_changli_spring%s.blend" % ("_collide" if collide else ""))
        metric._save(baked)
        numbers = metric.measure_baked(baked, work, rig.name, repeat=3 if FULL and not collide else 1)
        tag = "Changli %s fps, frames %s, %d bones, Collide %s" % (numbers["fps"], numbers["frames"],
                                                                  numbers["bones"], "on" if collide else "off")
        print("INFO %s: %d -> %d keys (%.3fx), %.5f / %.5f deg, %s s, .blend %d -> %d bytes; the bake bends %.3f deg "
              "per frame (p90, median bone; worst bone %.3f)"
              % (tag, numbers["keys_before"], numbers["keys_after"], numbers["ratio"], numbers["max_deg"],
                 numbers["max_deg_between"], numbers["seconds_runs"], numbers["blend_bytes_dense"],
                 numbers["blend_bytes_after"], bend, bend_max), flush=True)
        check("%s: the spring bake made the keys" % tag, made == {"FINISHED"} and numbers["keys_before"] > 0, made)
        if collide:
            print("INFO %s: %.3fx fewer keys, reported (not judged): the bake jitters, %.3f deg per frame on the "
                  "median bone against a %g deg tolerance" % (tag, numbers["ratio"], bend, DEG), flush=True)
        else:
            check("%s: at least %gx fewer keys (PERF-12 verify)" % (tag, RATIO), numbers["ratio"] >= RATIO,
                  numbers["ratio"])
            check("%s: thinning in %g s or less (%s budget %g s)" % (tag, SECONDS * BUDGET, TIER, SECONDS),
                  numbers["seconds"] <= SECONDS * BUDGET, numbers["seconds"])
        check("%s: under %g deg on frames and between, and in the evaluated pose" % (tag, DEG),
              numbers["max_deg"] < DEG and numbers["max_deg_between"] < DEG and numbers.get("pose_max_deg", 0.0) < DEG,
              (numbers["max_deg"], numbers["max_deg_between"], numbers.get("pose_max_deg")))
        check("%s: whole frames, shared frames, no new frames" % tag,
              numbers["keys_off_whole_frames"] == 0 and numbers["groups_not_sharing_frames"] == 0
              and numbers["keys_on_new_frames"] == 0)
        check("%s: every other curve and object bit-identical, Clear after thinning = Clear without" % tag,
              numbers["others_identical"] and numbers["clear_equals_dense_clear"]
              and numbers["actions_left_behind"] == [])


def main():
    work = Path(os.environ.get("Q06_WORK") or tempfile.mkdtemp(prefix="q06_test_"))
    work.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
    invariants.enable_addon()
    started = time.perf_counter()
    # Q06_RATES=30 (or "" for none) runs fewer rates, e.g. to look at the Changli part alone
    rates = [int(rate) for rate in os.environ.get("Q06_RATES", "30,24,60").split(",") if rate.strip()]
    for fps in rates:
        metric.use_rate(fps)
        mark = time.perf_counter()
        full_rows = fps == 30
        spring = metric.measure_spring(work, repeat=3 if (FULL and full_rows) else 1, job=full_rows,
                                       linear=full_rows)
        spring_rows(spring, fps, full_rows)
        if not full_rows:
            print("INFO spring %d fps: ratio %.3f (reported, not judged: the spec's 5-10x band is at 30 fps)"
                  % (fps, spring["ratio"]))
        ledger_rows(metric.measure_ledger(work), fps)
        old_file_rows(work, fps)
        if full_rows:
            dance_rows(metric.measure_dance(work))
            kinds_rows(metric.measure_kinds(work))
        print("INFO %d fps rows took %.1f s" % (fps, time.perf_counter() - mark), flush=True)
    extras()
    mark = time.perf_counter()
    changli_rows(work)
    print("INFO Changli rows took %.1f s" % (time.perf_counter() - mark), flush=True)
    failed = [name for name, ok in RESULTS if not ok]
    print("Q-06 thinning: %d/%d passed in %.1f s (%s tier)" % (len(RESULTS) - len(failed), len(RESULTS),
                                                              time.perf_counter() - started, TIER))
    if failed:
        raise SystemExit("FAILED: " + "; ".join(failed))


main()
