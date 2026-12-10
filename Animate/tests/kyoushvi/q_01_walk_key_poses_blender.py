# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""ROADMAP-10 Q-01: a walk from key poses (audit MOTION-04, MOTION-08, MOTION-09).

Spec: docs/kyoushvi/specs/Q-01.md. Measurements: tools/kyoushvi/qa/q_01_walk_quality.py (DEF/ORG bones sampled
every 0.25 frame, metrics.py). Synthetic: the invariants harness's Rigify Hero (every rig set up by Animate has these
controls). Real characters (R101_SKIP_HARNESS=1 skips them): Changli (WuWa) and Yvonne (Endfield) from test-runs,
opened and never saved.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_01_walk_key_poses_blender.py
    Q01_ROOT=<checkout> Q01_BASELINE=1 Q01_REPORT=<json> ...   numbers of another checkout's walk (before Q-01):
                                                                 checks print as INFO, nothing fails

Pass marks and where they come from (never from walk_generator):
    sole skate < 2 mm                  MOTION-04 verify ("planted DEF-foot skate < 2 mm"), on the heel, ball and toe
                                       tip while they touch the floor (the harness's ankle point: see the spec)
    foot jump <= 0.5 cm/frame          MOTION-04 verify, the harness's reading (0.25-frame samples, one frame around a
                                       contact), at 24, 30 and 60 fps, every style and body
    double support 8-12 % per period   MOTION-04 verify; stance 0.6 (ROADMAP Q-01) gives two such periods per cycle
    105-115 steps a minute (Casual)    ROADMAP S1-30 / MOTION-03; the same within 2 % at 24, 30, 60 fps
    pelvis yaw >= 3 degrees, Arm Swing 0   MOTION-09 verify (per side)
    every walk key on a whole frame    MOTION-08 verify
    legs never longer than thigh + shin    ROADMAP Q-01 ("lower the hips so the knee stays soft at maximum stride")
    the user's keys back bit for bit   keyops ownership rules (Clear gives back the user's keys with all their fields)
    styles at equal sliders differ by 3 degrees of posture or 0.03 cycle of timing (spec: the smallest difference a
    viewer reads in a 1080 px Short; the blind ID >= 80 % is Kyoushvi's own check)
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parents[2]
ROOT = Path(os.environ.get("Q01_ROOT") or HERE)      # the add-on under test
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q01_walk_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants, q_01_walk_quality as quality  # noqa: E402

BASELINE = os.environ.get("Q01_BASELINE") == "1"
REPORT = os.environ.get("Q01_REPORT")
SKIP_HARNESS = os.environ.get("R101_SKIP_HARNESS") == "1"
TEST_RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
REAL = (("Changli", TEST_RUNS / "WUTHERING_WAVES" / "Changli_result.blend"),
        ("Yvonne", TEST_RUNS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"))

SKATE_MM = 2.0
JUMP = 0.5
DOUBLE_SUPPORT = (0.08, 0.12)
STEPS = (105.0, 115.0)
FPS_SAME = 0.02
PELVIS_YAW = 3.0
POSTURE_APART, TIMING_APART = 3.0, 0.03
ALL_FPS = (24, 30, 60)
STYLES = ("CASUAL", "HAPPY", "TIRED", "CUTE")
BODIES = ("FEMALE", "MALE")

RESULTS = []
NUMBERS = {}


def check(name, ok, detail=""):
    if BASELINE:
        print("INFO %s %s%s" % ("pass" if ok else "fail", name, " - " + str(detail)[:400] if detail else ""),
              flush=True)
        return
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def rounded(value):
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, (list, tuple)):
        return [rounded(v) for v in value]
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    return value


def clean(fps):
    ctx = invariants.open_file(invariants.base_file(WORK, fps, seeded=False))
    ctx.scene.ky_chest_bounce = False   # the chest spring is L-chest's; it is measured in f2_8
    return ctx


def walk(fps, **settings):
    started = time.perf_counter()
    numbers = quality.walk_numbers(clean(fps), **settings)
    numbers["took"] = time.perf_counter() - started
    key = "%s@%d %s %s %s" % ("walk", fps, settings.get("style", "CASUAL"), settings.get("body", "FEMALE"),
                              settings.get("mode", "FORWARD"))
    if settings.get("arm_swing") is not None or settings.get("sliders"):
        key += " (" + ",".join(sorted(list((settings.get("sliders") or {})) + (["arm_swing"] if settings.get(
            "arm_swing") is not None else []))) + ")"
    NUMBERS[key] = rounded(numbers)
    print("INFO %s %s" % (key, json.dumps(rounded({k: v for k, v in numbers.items()
                                                    if k not in ("keys_by_bone", "report")}))), flush=True)
    return numbers


def periods_ok(numbers):
    shares = numbers.get("double_support_periods") or []
    return bool(shares) and all(DOUBLE_SUPPORT[0] <= s <= DOUBLE_SUPPORT[1] for s in shares[1:-1] or shares)


def main():
    invariants.enable_addon()
    import setup_wizard
    from setup_wizard.kyoushvi import keyops, walk_generator
    check("Q0 the add-on under test is %s" % ("the baseline checkout" if BASELINE else "this checkout"),
          Path(setup_wizard.__file__).resolve().parents[1] == ROOT.resolve(), setup_wizard.__file__)
    invariants.build_characters(WORK)

    # ---------------------------------------------------------------- A: Casual at 24, 30, 60 fps (the default)
    casual = {fps: walk(fps) for fps in ALL_FPS}
    for fps, n in casual.items():
        tag = "A@%d Casual Forward" % fps
        if "error" in n:
            check(tag + ": made", False, n["error"])
            continue
        check(tag + ": every walk key on a whole frame (MOTION-08)", n["keys"]["off_frame"] == 0 and n["keys"]["keys"],
              n["keys"])
        check(tag + ": the sole does not slide while it touches the floor (under %.0f mm)" % SKATE_MM,
              n["sole_skate_mm"] < SKATE_MM, n["sole_skate_by_point"])
        check(tag + ": no foot jump over %.1f cm/frame at toe-off or heel strike (harness reading)" % JUMP,
              n["contact_jump_cm_per_frame"] <= JUMP, "%.3f at %s" % (n["contact_jump_cm_per_frame"],
                                                                     n["worst_jump"]))
        check(tag + ": no pop (pop score under 1)", n["pop_score"] < 1.0, "%.2f" % n["pop_score"])
        check(tag + ": both feet down %d-%d %% of the cycle in each double support" % tuple(
            100 * v for v in DOUBLE_SUPPORT), periods_ok(n), [round(s, 3) for s in n.get("double_support_periods", [])])
        check(tag + ": %d-%d steps per minute" % STEPS, STEPS[0] <= n["steps_per_minute"] <= STEPS[1],
              "%.1f" % n["steps_per_minute"])
        check(tag + ": no leg stretched (knees stay soft at the longest step)",
              n["leg_stretch"] is not None and n["leg_stretch"] <= 1.0, n["leg_stretch"])
        check(tag + ": the walk starts from rest and its last landing is a heel strike",
              n.get("last_landing_heel_first") is True, n.get("last_landing_heel_first"))
    rates = [n["steps_per_minute"] for n in casual.values() if "error" not in n]
    if len(rates) == 3:
        spread = (max(rates) - min(rates)) / (sum(rates) / 3.0)
        check("A the same steps per minute at 24, 30 and 60 fps (within 2 %)", spread <= FPS_SAME,
              [round(r, 1) for r in rates])

    # ---------------------------------------------------------------- B: every style and body at 24, 30, 60 fps
    for style in STYLES:
        for body in BODIES:
            rates = []
            for fps in ALL_FPS:
                n = casual[fps] if (style, body) == ("CASUAL", "FEMALE") else walk(fps, style=style, body=body)
                tag = "B@%d %s %s" % (fps, style.title(), body.title())
                if "error" in n:
                    check(tag + ": made", False, n["error"])
                    continue
                rates.append(n["steps_per_minute"])
                check(tag + ": keys on whole frames, the sole does not slide, no stretched leg",
                      n["keys"]["off_frame"] == 0 and n["sole_skate_mm"] < SKATE_MM and n["leg_stretch"] <= 1.0,
                      (n["keys"]["off_frame"], n["sole_skate_by_point"], n["leg_stretch"]))
                check(tag + ": no foot jump over %.1f cm/frame (harness reading), no pop" % JUMP,
                      n["contact_jump_cm_per_frame"] <= JUMP and n["pop_score"] < 1.0,
                      "%.3f at %s, pop %.2f" % (n["contact_jump_cm_per_frame"], n["worst_jump"], n["pop_score"]))
                check(tag + ": both feet down %d-%d %% of the cycle in each double support" % tuple(
                    100 * v for v in DOUBLE_SUPPORT), periods_ok(n),
                    [round(s, 3) for s in n.get("double_support_periods", [])])
            if len(rates) == len(ALL_FPS):
                spread = (max(rates) - min(rates)) / (sum(rates) / len(rates))
                check("B %s %s: the same steps per minute at 24, 30 and 60 fps (within 2 %%)" % (
                    style.title(), body.title()), spread <= FPS_SAME, [round(r, 1) for r in rates])

    # ---------------------------------------------------------------- C: pelvis turn with Arm Swing 0 (MOTION-09)
    for body in BODIES:
        n = walk(30, body=body, arm_swing=0.0)
        low, high = n["pelvis_yaw"]
        check("C Casual %s, Arm Swing 0: the pelvis still turns %.0f degrees or more to each side" % (
            body.title(), PELVIS_YAW), min(-low, high) >= PELVIS_YAW, (round(low, 2), round(high, 2)))

    # ---------------------------------------------------------------- D: styles differ in posture and timing
    equal = {name: getattr(clean(30).scene, name) for name in (
        "ky_walk_stride", "ky_walk_step_height", "ky_walk_bounce", "ky_walk_hip_sway", "ky_walk_arm_swing",
        "ky_walk_cycle", "ky_walk_looseness", "ky_walk_foot_roll")}   # Casual's sliders for every style
    looks = {}
    for style in STYLES:
        n = walk(30, style=style, sliders=equal)
        looks[style] = n
    for i, a in enumerate(STYLES):
        for b in STYLES[i + 1:]:
            pa, pb = looks[a]["posture"], looks[b]["posture"]
            apart = max(abs(pa[k] - pb[k]) for k in ("lean", "head", "toe_in"))
            timing = abs((looks[a].get("heel_off") or 0.0) - (looks[b].get("heel_off") or 0.0))
            check("D %s and %s with the same sliders: %.0f degrees of posture or %.2f cycle of timing apart" % (
                a.title(), b.title(), POSTURE_APART, TIMING_APART), apart >= POSTURE_APART or timing >= TIMING_APART,
                "posture %.1f deg, heel-off %.3f cycle" % (apart, timing))

    # ---------------------------------------------------------------- E: seeded variation, same seed = same keys
    ctx = clean(30)
    ctx.scene.ky_walk_mode = "IN_PLACE"
    ctx.scene.ky_walk_cycles = 4
    ctx.scene.frame_set(1)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    first = keyops.fingerprint(ctx.hero)
    cycle_frames = json.loads(ctx.hero[walk_generator._RECORD])["cycle_seconds"] * ctx.fps
    swings = quality.arm_swing_per_cycle(ctx.hero, list(range(1, int(ctx.hero[walk_generator._TAG_END]) + 1)),
                                         cycle_frames)
    ctx.scene.frame_set(1)                 # measuring moved the playhead; Make writes from it
    ok2, _text = invariants.press("kyoushvi.make_walk_cycle")
    check("E the same settings make the same keys again (seeded variation)", ok and ok2
          and keyops.fingerprint(ctx.hero) == first, text)
    check("E no two cycles alike: the arm swing differs from cycle to cycle",
          len(swings) >= 3 and max(swings) - min(swings) > 0.2, [round(s, 2) for s in swings])

    # ---------------------------------------------------------------- F: In Place and the frames before the walk
    ctx = clean(30)
    hand = ctx.hero.pose.bones["DEF-hand.L"]
    ctx.scene.frame_set(10)
    before = [tuple(row) for row in hand.matrix]
    ctx.scene.ky_walk_mode = "IN_PLACE"
    ctx.scene.frame_set(40)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    ctx.scene.frame_set(10)
    after = [tuple(row) for row in hand.matrix]
    check("F frames before the walk keep their pose", ok and max(abs(x - y) for ra, rb in zip(before, after)
                                                                for x, y in zip(ra, rb)) < 1e-5, text)
    n = walk(30, mode="IN_PLACE")
    check("F In Place: keys on whole frames, no stretched leg, %d-%d steps per minute" % STEPS,
          n["keys"]["off_frame"] == 0 and n["leg_stretch"] <= 1.0 and STEPS[0] <= n["steps_per_minute"] <= STEPS[1],
          (n["keys"]["off_frame"], n["leg_stretch"], round(n["steps_per_minute"], 1)))

    # ---------------------------------------------------------------- I: the user's keys inside the walk
    ctx = clean(30)
    hero = ctx.hero
    mine = {}
    for name in ("forearm_fk.L", "hand_fk.L", "head", "foot_ik.L"):
        bone = hero.pose.bones[name]
        prop = "location" if name.startswith("foot") else walk_generator.rotation_prop(bone)
        path = bone.path_from_id(prop)
        width = len(getattr(bone, prop))
        for index in range(width):
            rest = getattr(bone, prop)[index]
            keyops.write(hero, None, path, index, [16, 61, 121], [rest + 0.01, rest + 0.05, rest],
                         interpolation="LINEAR")
        mine[path] = width
    before = keyops.fingerprint(hero)
    ctx.scene.frame_set(1)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    stacked = [(path, round(point.co.x)) for path, width in mine.items() for index in range(width)
               for point in keyops.find_fcurve(hero, path, index).keyframe_points
               if round(point.co.x) in (16, 61, 121) and abs(point.co.x - round(point.co.x)) < 1e-3]
    check("I a walk over the user's keys puts no key of its own on their frames (they are set aside, not buried)",
          ok and not stacked, stacked[:4] or text)
    ctx.scene.ky_walk_stride *= 1.1
    ok_u, _text = invariants.press("kyoushvi.make_walk_cycle")
    ok_c, text_c = invariants.press("kyoushvi.clear_walk")
    check("I ... Update, then Clear: the user's keys come back bit for bit", ok_u and ok_c
          and keyops.fingerprint(hero) == before, text_c)

    # ---------------------------------------------------------------- H: a walk made by Animate 0.9 (old defaults)
    if not BASELINE:
        older_file()

    # ---------------------------------------------------------------- G: real characters (never saved)
    for name, path in REAL:
        if SKIP_HARNESS or not path.exists():
            print("SKIP G %s (%s)" % (name, "R101_SKIP_HARNESS=1" if SKIP_HARNESS else "no %s" % path), flush=True)
            continue
        real(name, path)
        real(name, path, rate=24)

    if REPORT:
        Path(REPORT).write_text(json.dumps(NUMBERS, indent=1, sort_keys=True), encoding="utf-8")
        print("INFO numbers written to %s" % REPORT, flush=True)
    failed = [name for name, ok in RESULTS if not ok]
    print("Q-01 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
    sys.exit(1 if failed else 0)


def older_file():
    """A file from Animate 0.9 whose panel never stored Stride, Bounce or Foot Roll: its walk was made with the old
    defaults (0.42, 0.025, 20), which the panel no longer reads."""
    from setup_wizard.kyoushvi import migrate, results, rig_settings, walk_generator
    ctx = clean(30)
    scene, hero = ctx.scene, ctx.hero
    for name, old in walk_generator.OLD_DEFAULTS.items():
        setattr(scene, name, old)
    scene.frame_set(1)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    props = scene.bl_system_properties_get()
    for name in walk_generator.OLD_DEFAULTS:
        del props[name]                     # as if the sliders were never moved
        rig_settings.remove(hero, rig_settings.key_of(name))
    false_update = results.changed(scene, hero, results.WALK)
    report = migrate.upgrade()
    again = walk_generator.keep_old_sliders(scene)
    check("H a walk made with Animate 0.9's default sliders lights no Update after the file opens",
          ok and false_update and not results.changed(scene, hero, results.WALK) and again == 0,
          (false_update, report.get("line"), again))
    check("H ... and the sliders read the values it was made with",
          all(abs(getattr(scene, name) - old) < 1e-4 for name, old in walk_generator.OLD_DEFAULTS.items()),
          {name: round(getattr(scene, name), 4) for name in walk_generator.OLD_DEFAULTS})


def real(name, path, rate=None):
    """Make Walk (Casual Female Forward) on a harness character, at the file's frame rate or at `rate` (the file is
    opened, never saved)."""
    from setup_wizard.kyoushvi import character, results
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
    scene = bpy.context.scene
    if rate is not None:
        scene.render.fps, scene.render.fps_base = rate, 1.0
    rig = next((obj for obj in scene.objects if obj.type == "ARMATURE" and "foot_ik.L" in obj.pose.bones), None)
    if rig is None:
        check("G %s: a Rigify rig with foot controls" % name, False, path)
        return
    character.pick(bpy.context, rig)
    for obj in scene.objects:
        if obj.type == "MESH":
            obj.hide_viewport = True   # only the skeleton is measured
    scene.ky_chest_bounce = False
    scene.ky_walk_style, scene.ky_walk_body, scene.ky_walk_mode = "CASUAL", "FEMALE", "FORWARD"
    scene.ky_walk_cycles = 3
    scene.frame_set(scene.frame_start)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    if not ok:
        check("G %s: Make Walk" % name, False, text)
        return
    fps = scene.render.fps / scene.render.fps_base
    start, end = results.frame_range(rig, "walk")
    n = quality.measure(scene, rig, fps, start, end)
    NUMBERS["real %s@%d" % (name, round(fps))] = rounded({k: v for k, v in n.items() if k != "keys_by_bone"})
    print("INFO real %s %s" % (name, json.dumps(rounded({k: v for k, v in n.items() if k != "keys_by_bone"}))),
          flush=True)
    tag = "G %s (%d fps)" % (name, round(fps))
    check(tag + ": every walk key on a whole frame", n["keys"]["off_frame"] == 0, n["keys"])
    check(tag + ": the sole does not slide while it touches the floor (under %.0f mm)" % SKATE_MM,
          n["sole_skate_mm"] < SKATE_MM, n["sole_skate_by_point"])
    if n["leg_stretch"] is not None:
        check(tag + ": no leg stretched", n["leg_stretch"] <= 1.0, n["leg_stretch"])
    check(tag + ": no foot jump over %.1f cm/frame (harness reading), no pop" % JUMP,
          n["contact_jump_cm_per_frame"] <= JUMP and n["pop_score"] < 1.0,
          "%.3f at %s, pop %.2f" % (n["contact_jump_cm_per_frame"], n["worst_jump"], n["pop_score"]))
    sole = n.get("sole_points") or []
    if "heel" in sole and len(sole) >= 2:   # the measure times the sole only with a heel and one more point on it
        # An empty list (no double support found) fails: a walk at 0 % both feet down must not skip the check
        check(tag + ": both feet down %d-%d %% of the cycle in each double support" % tuple(
            100 * v for v in DOUBLE_SUPPORT), periods_ok(n),
            [round(s, 3) for s in n.get("double_support_periods") or []])
    else:
        # Said out loud, not skipped in silence (merged review 26 Nov 2026): this rig's sole is read without a heel
        print("SKIP %s: both feet down not measured, the rig has no heel point on its sole (sole points %s)"
              % (tag, sole), flush=True)
        NUMBERS.setdefault("double support not measured", []).append("%s %s" % (name, sole))
    check(tag + ": %d-%d steps per minute" % STEPS, STEPS[0] <= n["steps_per_minute"] <= STEPS[1],
          "%.1f" % n["steps_per_minute"])


main()
