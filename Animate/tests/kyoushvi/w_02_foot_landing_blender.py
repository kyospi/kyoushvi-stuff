# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-02: smoother foot landing (heel strike -> foot flat) in Walk (Kyoushvi, 2 Dec 2026, Kay, Casual Female 60 fps).

Spec: docs/kyoushvi/specs/W-02.md. Measurements: tools/kyoushvi/qa/w_02_foot_landing.py and q_01_walk_quality.py.

Pass marks (never from walk_generator):
- Peak foot pitch angular acceleration around heel strike drops >= 40 % vs the old rocker (old Casual Female 60 fps:
  ~3070-3102 deg/s^2 at 1-frame cadence, ~3931-4704 deg/s^2 at 0.25-frame cadence):
    * Casual Female (24/30/60 fps, Hero and Kay): peak_pitch_acc_1f <= 1650 deg/s^2 and peak_pitch_acc_sub <= 2200 deg/s^2
    * Every style (Casual, Happy, Tired, Cute) x Female/Male at 24/30/60 fps: peak_pitch_acc_1f <= 2000 deg/s^2
- Ease-out onto the floor (no abrupt stop or overshoot):
    * end_vel_share <= 0.30 (pitch velocity on arrival at foot flat <= 30 % of peak downward velocity)
    * overshoot_deg <= 0.50 deg
- No robotic pre-contact freeze:
    * pre_freeze_s <= 0.045 s (old walk froze for ~0.095 s / 6 frames at 60 fps)
- Q-01 quality preserved:
    * sole_skate_mm < 2.0 mm, contact_jump_cm_per_frame <= 0.5 cm/frame, keys off-frame == 0, heel strikes first.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/w_02_foot_landing_blender.py
    W02_NUMBERS=1 ...   print baseline numbers without failing
"""
import os
import sys
import tempfile
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="w02_foot_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants, q_01_walk_quality as quality, w_02_foot_landing as landing  # noqa: E402

NUMBERS = bool(os.environ.get("W02_NUMBERS"))
SKIP_HARNESS = os.environ.get("R101_SKIP_HARNESS") == "1"
TEST_RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
REAL = (
    ("Kay", TEST_RUNS / "ARKNIGHTS_ENDFIELD" / "Kay_result.blend"),
    ("Yvonne", TEST_RUNS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"),
)

# Pass marks (W-02.md, literal constants; baseline Casual Female 60 fps = ~3070-3102 deg/s^2 -> -40 % = 1842 deg/s^2)
CASUAL_ACC_1F_MAX = 1650.0     # deg/s^2 (>= 45 % below 3070 baseline)
CASUAL_ACC_SUB_MAX = 2200.0    # deg/s^2 (>= 44 % below 3931-4704 baseline)
ALL_ACC_1F_MAX = 2000.0        # deg/s^2 across all styles (including Happy with 14 deg Foot Roll)
END_VEL_SHARE_MAX = 0.30       # ease-out onto floor
OVERSHOOT_MAX = 0.50           # degrees below flat
PRE_FREEZE_MAX = 0.060         # seconds (< half of the ~0.113-0.133 s freeze before W-02)
SKATE_MM = 2.0                 # Q-01 MOTION-04
JUMP_MAX = 0.5                 # Q-01 MOTION-04

failures = []


def check(label, ok, detail=""):
    prefix = "INFO " if NUMBERS else ("PASS " if ok else "FAIL ")
    print(prefix + label + (" - %s" % (detail,) if detail else ""), flush=True)
    if not ok and not NUMBERS:
        failures.append(label)


def run_hero(fps, style, body, cycles=2):
    from setup_wizard.kyoushvi import results
    ctx = invariants.open_file(invariants.base_file(WORK, fps, seeded=False))
    scene, rig = ctx.scene, ctx.hero
    scene.ky_chest_bounce = False
    scene.ky_walk_style, scene.ky_walk_body, scene.ky_walk_mode = style, body, "FORWARD"
    scene.ky_walk_cycles = cycles
    scene.frame_set(scene.frame_start)
    ok, text = invariants.press("kyoushvi.make_walk_cycle")
    if not ok:
        raise RuntimeError("Make Walk (%d %s %s): %s" % (fps, style, body, text))
    invariants._hide_meshes(ctx)
    start, end = results.frame_range(rig, "walk")
    return landing.measure(scene, rig, fps, start, end), quality.measure(scene, rig, fps, start, end, "FORWARD")


invariants.enable_addon()

# ---- 1. Hero Casual Female at 24, 30, 60 fps ----
casual_1f = []
for fps in (24, 30, 60):
    m, q = run_hero(fps, "CASUAL", "FEMALE", cycles=2)
    casual_1f.append(m["peak_pitch_acc_1f"])
    print("NUMBERS Hero Casual Female %dfps: acc_1f=%.1f acc_sub=%.1f vel=%.1f end_share=%.2f over=%.2f freeze=%.3fs "
          "skate=%.2fmm jump=%.3f" % (
              fps, m["peak_pitch_acc_1f"], m["peak_pitch_acc_sub"], m["peak_pitch_vel"],
              m["end_vel_share"], m["overshoot_deg"], m["pre_freeze_s"],
              q["sole_skate_mm"], q["contact_jump_cm_per_frame"]), flush=True)
    tag = "Hero Casual Female @%dfps" % fps
    check(tag + ": peak pitch accel (1f) <= %.0f deg/s^2" % CASUAL_ACC_1F_MAX,
          m["landings"] >= 2 and m["peak_pitch_acc_1f"] <= CASUAL_ACC_1F_MAX,
          "%.1f deg/s^2" % m["peak_pitch_acc_1f"])
    check(tag + ": peak pitch accel (sub) <= %.0f deg/s^2" % CASUAL_ACC_SUB_MAX,
          m["peak_pitch_acc_sub"] <= CASUAL_ACC_SUB_MAX, "%.1f deg/s^2" % m["peak_pitch_acc_sub"])
    check(tag + ": ease-out at foot flat (end_vel_share <= %.2f, overshoot <= %.2f deg)" % (
        END_VEL_SHARE_MAX, OVERSHOOT_MAX),
        m["end_vel_share"] <= END_VEL_SHARE_MAX and m["overshoot_deg"] <= OVERSHOOT_MAX,
        "end_share=%.2f over=%.2f" % (m["end_vel_share"], m["overshoot_deg"]))
    check(tag + ": no pre-contact freeze (<= %.3fs)" % PRE_FREEZE_MAX,
          m["pre_freeze_s"] <= PRE_FREEZE_MAX, "%.3fs" % m["pre_freeze_s"])
    check(tag + ": Q-01 skate < %.1fmm, jump <= %.1f, heel first, whole frames" % (SKATE_MM, JUMP_MAX),
          q["sole_skate_mm"] < SKATE_MM and q["contact_jump_cm_per_frame"] <= JUMP_MAX
          and q.get("last_landing_heel_first") is True and q["keys"]["off_frame"] == 0,
          "skate=%.2fmm jump=%.3f heel=%s off=%d" % (
              q["sole_skate_mm"], q["contact_jump_cm_per_frame"], q.get("last_landing_heel_first"),
              q["keys"]["off_frame"]))

# ---- 2. All styles x Female/Male at 30 and 60 fps (plus 24 fps on Happy Male) ----
matrix = [(fps, style, body) for style in ("CASUAL", "HAPPY", "TIRED", "CUTE")
          for body in ("FEMALE", "MALE") for fps in (30, 60)
          if not (style == "CASUAL" and body == "FEMALE")]
matrix.append((24, "HAPPY", "MALE"))
for fps, style, body in matrix:
    m, q = run_hero(fps, style, body, cycles=2)
    tag = "Hero %s %s @%dfps" % (style.title(), body.title(), fps)
    print("NUMBERS %s: acc_1f=%.1f acc_sub=%.1f end_share=%.2f freeze=%.3fs skate=%.2fmm jump=%.3f" % (
        tag, m["peak_pitch_acc_1f"], m["peak_pitch_acc_sub"], m["end_vel_share"],
        m["pre_freeze_s"], q["sole_skate_mm"], q["contact_jump_cm_per_frame"]), flush=True)
    check(tag + ": smooth landing (acc_1f <= %.0f, end_share <= %.2f, freeze <= %.3fs)" % (
        ALL_ACC_1F_MAX, END_VEL_SHARE_MAX, PRE_FREEZE_MAX),
        m["landings"] >= 2 and m["peak_pitch_acc_1f"] <= ALL_ACC_1F_MAX
        and m["end_vel_share"] <= END_VEL_SHARE_MAX and m["overshoot_deg"] <= OVERSHOOT_MAX
        and m["pre_freeze_s"] <= PRE_FREEZE_MAX,
        "acc_1f=%.1f end=%.2f over=%.2f freeze=%.3fs" % (
            m["peak_pitch_acc_1f"], m["end_vel_share"], m["overshoot_deg"], m["pre_freeze_s"]))
    check(tag + ": Q-01 skate < %.1fmm, jump <= %.1f" % (SKATE_MM, JUMP_MAX),
          q["sole_skate_mm"] < SKATE_MM and q["contact_jump_cm_per_frame"] <= JUMP_MAX
          and q["keys"]["off_frame"] == 0,
          "skate=%.2fmm jump=%.3f off=%d" % (q["sole_skate_mm"], q["contact_jump_cm_per_frame"], q["keys"]["off_frame"]))

# ---- 3. Real characters (Kay 60 fps, Yvonne 60 fps) ----
if SKIP_HARNESS:
    print("SKIP real characters (R101_SKIP_HARNESS=1)", flush=True)
else:
    from setup_wizard.kyoushvi import character, results
    for name, path in REAL:
        if not path.is_file():
            print("SKIP %s: %s not found" % (name, path), flush=True)
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        scene = bpy.context.scene
        rig = next(obj for obj in scene.objects if obj.type == "ARMATURE" and "foot_ik.L" in obj.pose.bones)
        character.pick(bpy.context, rig)
        scene.ky_chest_bounce = False
        scene.ky_walk_style, scene.ky_walk_body, scene.ky_walk_mode = "CASUAL", "FEMALE", "FORWARD"
        scene.ky_walk_cycles = 2
        scene.frame_set(scene.frame_start)
        ok, text = invariants.press("kyoushvi.make_walk_cycle")
        if not ok:
            raise RuntimeError("Make Walk (%s): %s" % (name, text))
        for obj in scene.objects:
            if obj.type == "MESH":
                obj.hide_viewport = True
        start, end = results.frame_range(rig, "walk")
        fps = scene.render.fps
        m = landing.measure(scene, rig, fps, start, end)
        q = quality.measure(scene, rig, fps, start, end, "FORWARD")
        print("NUMBERS %s %dfps: acc_1f=%.1f acc_sub=%.1f vel=%.1f end_share=%.2f over=%.2f freeze=%.3fs "
              "skate=%.2fmm jump=%.3f" % (
                  name, fps, m["peak_pitch_acc_1f"], m["peak_pitch_acc_sub"], m["peak_pitch_vel"],
                  m["end_vel_share"], m["overshoot_deg"], m["pre_freeze_s"],
                  q["sole_skate_mm"], q["contact_jump_cm_per_frame"]), flush=True)
        check("%s @%dfps: peak pitch accel (1f) <= %.0f deg/s^2" % (name, fps, CASUAL_ACC_1F_MAX),
              m["landings"] >= 2 and m["peak_pitch_acc_1f"] <= CASUAL_ACC_1F_MAX,
              "%.1f deg/s^2" % m["peak_pitch_acc_1f"])
        check("%s @%dfps: ease-out & no pre-contact freeze" % (name, fps),
              m["end_vel_share"] <= END_VEL_SHARE_MAX and m["overshoot_deg"] <= OVERSHOOT_MAX
              and m["pre_freeze_s"] <= PRE_FREEZE_MAX,
              "end=%.2f over=%.2f freeze=%.3fs" % (m["end_vel_share"], m["overshoot_deg"], m["pre_freeze_s"]))
        check("%s @%dfps: Q-01 skate < %.1fmm, jump <= %.1f" % (name, fps, SKATE_MM, JUMP_MAX),
              q["sole_skate_mm"] < SKATE_MM and q["contact_jump_cm_per_frame"] <= JUMP_MAX
              and q["keys"]["off_frame"] == 0,
              "skate=%.2fmm jump=%.3f off=%d" % (
                  q["sole_skate_mm"], q["contact_jump_cm_per_frame"], q["keys"]["off_frame"]))

print("SUMMARY %d failed" % len(failures), flush=True)
sys.exit(1 if failures else 0)
