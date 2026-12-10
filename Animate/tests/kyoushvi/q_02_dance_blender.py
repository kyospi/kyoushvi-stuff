# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-02: Dance with arms and phrasing, beat from the Song slot (ROADMAP-10 Q-02; MOTION-05, PRODUCT-04).

Tests:
  A (Q-02a): Song slot priority over lower-channel vocal/reference strips, accented downbeat detection, fallback.
  B (Q-02b): IK hand/pole follow shoulder (< 1 cm hand-to-shoulder) at 24/30/60 fps, IK_Stretch 0 & 1, Strength
             0.5/1/2 (no 180 deg wrist flip), posed & unposed IK/FK arms, A-pose arm drop, lagged hand sway,
             pole_vector, IK_parent Torso/Chest, Strength 0 & Clear data safety.
  C (Q-02c): Downbeat accent, no two bars identical (all pairs + Half Time), determinism, blend in/out in seconds
             at 24/30/60 fps, dip timing within 1 frame, per-rig settings, draw_dance UI, register/unregister.
  D (Compat): Old pre-Q-02 ky_bounce records + coexistence with B-27 (sitting FK legs) and R6 (keyed X/Y).
  E (review #6): Clear Dance takes out the kept-pose keys Make put in the rig action (and the action it made),
             pose exact; a kept channel the user keyed again stays; an older record without "kept" keeps them.
  H (real characters, MOTION-05 verify): Changli, Yvonne, Nanally from the harness, read-only: Groove at Strength 1
             hand-to-shoulder < 1 cm with lowered and with posed arms, dips within 1 frame, no two bars identical,
             Clear exact. R202_SKIP_HARNESS=1 skips them.

Set Q02_ROOT to another checkout (e.g. kyoushvi/main) to confirm RED before the fix.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_02_dance_blender.py
"""
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET_ROOT = Path(os.environ.get("Q02_ROOT", str(ROOT))).resolve()
sys.path.insert(0, str(TARGET_ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

import addon_utils  # noqa: E402
import bpy  # noqa: E402
from mathutils import Quaternion  # noqa: E402

from qa import invariants, q_02_dance_measure as measure  # noqa: E402

RESULTS = []
WORK = Path(tempfile.mkdtemp(prefix="q02_test_"))

# Acceptance thresholds and where they come from (none is read from bounce.py)
HAND_SHOULDER_LIMIT_MM = 10.0   # < 1 cm hand-to-shoulder change (ROADMAP Q-02, MOTION-05 verify)
DIP_ERR_LIMIT_FRAMES = 1.0      # dips within +-1 frame of the beat (ROADMAP Q-02, MOTION-05 verify)
# "No two bars identical" (ROADMAP Q-02): D-5 treats keys within 0.5 mm as the same motion (keyops thinning
# tolerance), so two bars count as different only when some sampled point differs by twice that
BAR_DIFF_MIN_MM = 1.0
ARM_DROP_MAX_DEG = 20.0         # the Walk's bodies hang the arms 8-13 deg out (walk_generator BODIES): 20 = widest + 7
HAND_SWAY_MIN_MM = 1.5          # the lagged hand sway is seen: the lane's first value (22 Nov), 3x D-5's 0.5 mm
DOWNBEAT_RATIO_MIN = 1.15       # a downbeat dips >= 1.15x a weak beat (Q-02.md section 2, the lane's criterion)
BLEND_EDGE_MAX_MM = 0.5         # dance fades from/to still at blend edges: within the D-5 tolerance (D-6 seconds)
FOOT_SLIP_LIMIT_MM = 2.0        # B-27 sitting FK legs still stay within 2 mm
HARNESS = [                     # real characters, opened read-only (never saved); R202_SKIP_HARNESS=1 skips them
    ("Changli", Path(r"E:\Keshii\Dev\test-runs\WUTHERING_WAVES\Changli_result.blend")),
    ("Yvonne", Path(r"E:\Keshii\Dev\test-runs\ARKNIGHTS_ENDFIELD\Yvonne_result.blend")),
    ("Nanally", Path(r"E:\Keshii\Dev\test-runs\NEVERNESS_TO_EVERNESS\Nanally_result.blend")),
]


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "cfg"))


def _reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=_reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import (  # noqa: E402
    animate_sections,
    animate_ui,
    bounce,
    character,
    keyops,
    reference,
    results,
    rig_settings,
    song,
)

check("S0 the add-on under test is the target checkout",
      Path(setup_wizard.__file__).resolve().parents[1] == TARGET_ROOT,
      setup_wizard.__file__)
invariants.build_characters(WORK)


def open_clean(fps=30, seeded=False, seconds=12.0):
    ctx = invariants.open_file(invariants.base_file(WORK, fps, seeded=seeded))
    scene = ctx.scene
    scene.frame_start = 1
    scene.frame_end = int(round(seconds * fps))
    scene.ky_bounce_follow = False
    scene.ky_bounce_bpm = 120.0
    scene.ky_bounce_style = "GROOVE"
    scene.ky_bounce_strength = 1.0
    scene.ky_bounce_half = False
    scene.ky_bounce_flip = False
    scene.ky_chest_bounce = True
    if hasattr(scene, "ky_bounce_phrasing"):
        scene.ky_bounce_phrasing = 0.5
    if hasattr(scene, "ky_bounce_blend_in"):
        scene.ky_bounce_blend_in = 0.5
    if hasattr(scene, "ky_bounce_blend_out"):
        scene.ky_bounce_blend_out = 0.5
    invariants._hide_meshes(ctx)
    return ctx


def layer_hash(rig):
    strip = bounce.bounce_strip(rig)
    if strip is None or strip.action is None:
        return None
    digest = hashlib.sha1()
    for layer in strip.action.layers:
        for action_strip in layer.strips:
            for bag in action_strip.channelbags:
                for curve in sorted(bag.fcurves, key=lambda c: (c.data_path, c.array_index)):
                    digest.update(keyops.curve_fingerprint(curve).encode())
    return digest.hexdigest()


def pose_snapshot(scene, rig, frames):
    names = ("torso", "chest", "head", "hand_ik.L", "hand_ik.R", "DEF-hand.L", "DEF-hand.R")
    keep = [n for n in names if n in rig.pose.bones]
    out = []
    for frame in frames:
        scene.frame_set(frame)
        out.append([rig.pose.bones[n].matrix.copy() for n in keep])
    return out


def max_pose_diff(a, b):
    worst = 0.0
    for fa, fb in zip(a, b):
        for ma, mb in zip(fa, fb):
            worst = max(worst, (ma.translation - mb.translation).length)
            worst = max(worst, ma.to_quaternion().rotation_difference(mb.to_quaternion()).angle)
    return worst


# ============================================================== A: Q-02a Song slot priority & downbeat
ctx = open_clean(fps=30, seconds=12.0)
scene, hero = ctx.scene, ctx.hero
vocal_wav = measure.accented_song(WORK / "vocal_95.wav", bpm=95.0, first=0.1, seconds=12.0, accent_gain=1.0)
ref_wav = measure.accented_song(WORK / "ref_105.wav", bpm=105.0, first=0.1, seconds=12.0, accent_gain=1.0)
song_wav = measure.accented_song(WORK / "song_120_db2.wav", bpm=120.0, first=0.25, seconds=12.0,
                                 downbeat_index=2, accent_gain=2.0)
editor = scene.sequence_editor_create()
vocal = editor.strips.new_sound("vocal", str(vocal_wav), 1, 1)
scene["_ky_lipsync_strips"] = json.dumps([vocal.name])
ref = editor.strips.new_sound(reference.SOUND_STRIP, str(ref_wav), 2, 1)
bpy.ops.kyoushvi.add_song(filepath=str(song_wav))
slot = song.strip(scene)
scene.ky_bounce_follow = True

check("A1 Dance takes its beat from the Song slot over lower-channel vocal and reference strips (PRODUCT-04)",
      bounce.sound_strip(scene) == slot, bounce.sound_strip(scene) and bounce.sound_strip(scene).name)
grid = bounce.beat_grid(scene)
period, beat, bpm, source = grid
expected_db = 1.0 + (0.25 + 2.0 * 0.5) * 30.0
bar_period = 4.0 * period
db_err = min(abs((beat - expected_db) % bar_period), bar_period - abs((beat - expected_db) % bar_period))
check("A2 beat_grid returns 4-tuple from Song slot with BPM within 1 and downbeat within 1 frame (Q-02a)",
      len(grid) == 4 and abs(bpm - 120.0) <= 1.0 and source == song_wav.name and db_err <= DIP_ERR_LIMIT_FRAMES,
      "bpm=%.2f src=%s db_err=%.2f f" % (bpm, source, db_err))
slot.mute = True
check("A3 a muted Song slot is skipped and falls back to the unmuted non-reference strip",
      bounce.sound_strip(scene) == vocal, bounce.sound_strip(scene) and bounce.sound_strip(scene).name)
slot.mute = False
song.remove(scene)
vocal.mute = True
check("A3 without a Song slot or vocal, reference sound is used; muted strips are never picked",
      bounce.sound_strip(scene) == ref, bounce.sound_strip(scene) and bounce.sound_strip(scene).name)


# ============================================================== B: Q-02b Arms follow body & A-pose drop
# B1: Clean Hero (unposed IK, IK_Stretch=1, 30 fps)
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
before_clean = pose_snapshot(scene, hero, (1, 30, 90, 175))
ok, text = invariants.press("kyoushvi.make_bounce")
frames_6s = list(range(scene.frame_start, scene.frame_end + 1))
arms_b1 = measure.measure_arms(scene, hero, frames_6s)
check("B1 unposed IK arms (Groove, Strength 1, IK_Stretch=1): hand-to-shoulder < 1 cm (ROADMAP Q-02)",
      ok and arms_b1["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM, arms_b1)
check("B1 unposed A-pose arms are lowered to a relaxed hang (< 20 deg from down) with a lagged sway (>= 1.5 mm)",
      arms_b1["arm_angle_before_deg"] > 45.0 and arms_b1["arm_angle_after_deg"] < ARM_DROP_MAX_DEG
      and arms_b1["hand_world_move_mm"] > 10.0 and arms_b1["hand_sway_mm"] >= HAND_SWAY_MIN_MM, arms_b1)

# B10 (part 1): Strength 0 and Clear Dance on unposed arms + Make twice idempotency
scene.ky_bounce_strength = 0.0
str0_diff = max_pose_diff(before_clean, pose_snapshot(scene, hero, (1, 30, 90, 175)))
scene.ky_bounce_strength = 1.0
h_first = layer_hash(hero)
invariants.press("kyoushvi.make_bounce")
h_second = layer_hash(hero)
invariants.press("kyoushvi.clear_bounce")
clear_diff = max_pose_diff(before_clean, pose_snapshot(scene, hero, (1, 30, 90, 175)))
check("B10 Strength 0 and Clear Dance restore unposed arms exactly, and Make twice gives the same layer",
      str0_diff < 1e-4 and clear_diff < 1e-4 and h_first == h_second,
      "str0=%.5f clear=%.5f same_hash=%s" % (str0_diff, clear_diff, h_first == h_second))


def arm_keys(rig):
    """{(path, index): key values} of the IK hands and poles in the dance layer."""
    strip = bounce.bounce_strip(rig)
    if strip is None or strip.action is None:
        return {}
    return {(c.data_path, c.array_index): [p.co.y for p in c.keyframe_points]
            for layer in strip.action.layers for action_strip in layer.strips for bag in action_strip.channelbags
            for c in bag.fcurves if "hand_ik" in c.data_path or "ik_target" in c.data_path}


# B11: a still rig is read on a few keys and the rest is worked out (Make Dance costs the same on a long song);
# the hands' keys must be the same motion as reading every key: within D-5's 0.5 mm, and far fewer reads
ctx = open_clean(fps=30, seconds=20.0)
scene, hero = ctx.scene, ctx.hero
reads = {}
for mode, frames in (("fit", bounce._FIT_FRAMES), ("all", 10 ** 6)):
    saved_fit, bounce._FIT_FRAMES = bounce._FIT_FRAMES, frames
    bounce.STATS.update(arm_reads=0, arm_fit_refused=0)
    try:
        invariants.press("kyoushvi.make_bounce")
    finally:
        bounce._FIT_FRAMES = saved_fit
    reads[mode] = (arm_keys(hero), bounce.STATS["arm_reads"], bounce.STATS["arm_fit_refused"])
key_gap = max((abs(a - b) for key, values in reads["fit"][0].items() for a, b in zip(values, reads["all"][0][key])),
              default=float("inf"))
check("B11 a still rig: hands from a few read keys match reading every key (<= 0.5 mm, D-5) with < 1/3 the reads",
      reads["fit"][0] and reads["fit"][0].keys() == reads["all"][0].keys() and key_gap <= 0.0005
      and reads["fit"][2] == 0 and reads["fit"][1] * 3 < reads["all"][1],
      "gap %.4f mm, reads %d vs %d, refused %d" % (key_gap * 1000.0, reads["fit"][1], reads["all"][1],
                                                     reads["fit"][2]))


def dance_samples(rig):
    """Make Dance once and return the keys it measures the arms on (what _arm_rows is given)."""
    seen = []
    original = bounce._arm_rows

    def spy(*args, **kwargs):
        seen.append(list(args[4]))
        return original(*args, **kwargs)

    bounce._arm_rows = spy
    try:
        invariants.press("kyoushvi.make_bounce")
    finally:
        bounce._arm_rows = original
    return seen[-1] if seen else []


def keys_reading_everything(rig):
    """Make Dance with the rig read on every key, still and danced (the path before the few-reads speed-up): the
    reference the few-reads path must match."""
    original = bounce._holds_still
    bounce._holds_still = lambda *args, **kwargs: False
    try:
        invariants.press("kyoushvi.make_bounce")
    finally:
        bounce._holds_still = original
    return arm_keys(rig)


def key_gap_of(a, b):
    return max((abs(x - y) for key, values in a.items() for x, y in zip(values, b.get(key, ()))),
               default=float("inf"))


# B12: a driver on the torso's scale (a channel the dance does not key) moves the shoulders away from the IK
# hands' parent (the root), and gives exactly the same value on the first, middle and last key of the dance, so
# three equal reads alone would call the rig still. The hands must come out as when every key is read, and keep
# hand-to-shoulder (Q-02b). (A driver on the root would not do: it carries the hands' parent along with the
# shoulders, which the hands' rows already allow for.)
ctx = open_clean(fps=30, seconds=20.0)
scene, hero = ctx.scene, ctx.hero
samples = dance_samples(hero)
a, b, c = samples[0], samples[len(samples) // 2], samples[-1]
torso = hero.pose.bones["torso"]
for curve in torso.driver_add("scale"):
    curve.driver.type = "SCRIPTED"
    curve.driver.expression = "1.0 + 0.1 * sin(pi * (frame - %r) / %r) * sin(pi * (frame - %r) / %r)" % (
        a, b - a, b, c - b)
lifts = []
for frame in (a, b, c, (a + b) / 2.0, (b + c) / 2.0 + 1.3):
    scene.frame_set(int(math.floor(frame)), subframe=frame - math.floor(frame))
    lifts.append(torso.scale[2] - 1.0)
driver_ok = max(abs(v) for v in lifts[:3]) < 1e-7 and min(abs(v) for v in lifts[3:]) > 0.01
bounce.STATS.update(arm_reads=0, arm_fit_refused=0)
invariants.press("kyoushvi.make_bounce")
few, few_reads = arm_keys(hero), bounce.STATS["arm_reads"]
arms_b12 = measure.measure_arms(scene, hero, list(range(scene.frame_start, scene.frame_end + 1, 3)))
every = keys_reading_everything(hero)
gap = key_gap_of(few, every)
check("B12 a rig a driver moves, equal on the first, middle and last key: hands as when every key is read "
      "(<= 0.5 mm, D-5), hand-to-shoulder < 1 cm",
      driver_ok and few and few.keys() == every.keys() and gap <= 0.0005
      and arms_b12["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM,
      "driver %s (%s), gap %.4f mm, reads %d, arm %.2f mm" % (
          driver_ok, ", ".join("%.4f" % v for v in lifts), gap * 1000.0, few_reads, arms_b12["max_dist_change_mm"]))

# B13: the same rig with every stillness check blinded (as for motion they cannot see): the fit's own check keys
# must refuse the fit, and the hands still come out as when every key is read
saved_still, saved_same = bounce._holds_still, bounce._same_points
bounce._holds_still = lambda *args, **kwargs: True
bounce._same_points = lambda *args, **kwargs: True
bounce.STATS.update(arm_reads=0, arm_fit_refused=0)
try:
    invariants.press("kyoushvi.make_bounce")
finally:
    bounce._holds_still, bounce._same_points = saved_still, saved_same
blind, refused = arm_keys(hero), bounce.STATS["arm_fit_refused"]
gap = key_gap_of(blind, every)
check("B13 motion the stillness checks miss: the fit is refused and the hands are as when every key is read "
      "(<= 0.5 mm, D-5)",
      driver_ok and blind and blind.keys() == every.keys() and refused == 1 and gap <= 0.0005,
      "refused %d, gap %.4f mm" % (refused, gap * 1000.0))

# B2: IK_Stretch = 0 at 24, 30, 60 fps
fps_errs = {}
for fps_val in (24, 30, 60):
    ctx = open_clean(fps=fps_val, seconds=6.0)
    scene, hero = ctx.scene, ctx.hero
    measure._set_ik_stretch(hero, 0.0)
    invariants.press("kyoushvi.make_bounce")
    step = 1 if fps_val <= 30 else 2
    res = measure.measure_arms(scene, hero, list(range(scene.frame_start, scene.frame_end + 1, step)))
    fps_errs[fps_val] = res["max_dist_change_mm"]
check("B2 IK_Stretch=0 at 24/30/60 fps: hand-to-shoulder < 1 cm at every rate (ROADMAP Q-02)",
      all(v < HAND_SHOULDER_LIMIT_MM for v in fps_errs.values()), fps_errs)

# B3: Strength 0.5 and 2.0 on unposed IK arms + no 180 deg wrist flip
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
measure._set_ik_stretch(hero, 0.0)
invariants.press("kyoushvi.make_bounce")
scene.frame_set(45)
wrist_str1 = hero.pose.bones["DEF-hand.L"].matrix.to_quaternion().copy()
scene.ky_bounce_strength = 0.5
arms_s05 = measure.measure_arms(scene, hero, list(range(1, 181)))
scene.frame_set(45)
wrist_s05_deg = math.degrees(wrist_str1.rotation_difference(hero.pose.bones["DEF-hand.L"].matrix.to_quaternion()).angle)
scene.ky_bounce_strength = 2.0
arms_s20 = measure.measure_arms(scene, hero, list(range(1, 181)))
check("B3 Strength 0.5 and 2.0 (IK_Stretch=0): hand-to-shoulder < 1 cm and no wrist flip (< 25 deg vs Str 1)",
      arms_s05["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM
      and arms_s20["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM
      and wrist_s05_deg < 25.0,
      "s0.5=%.2fmm (wrist %.1fdeg) s2.0=%.2fmm" % (
          arms_s05["max_dist_change_mm"], wrist_s05_deg, arms_s20["max_dist_change_mm"]))

# B4: Posed IK arms (keyed, IK_Stretch=0) at Strength 1.0 and 2.0
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
measure._set_ik_stretch(hero, 0.0)
measure._pose_arms_out(hero)
fp_posed = keyops.fingerprint(hero)
invariants.press("kyoushvi.make_bounce")
arms_p1 = measure.measure_arms(scene, hero, list(range(1, 181)))
scene.ky_bounce_strength = 2.0
arms_p2 = measure.measure_arms(scene, hero, list(range(1, 181)))
invariants.press("kyoushvi.clear_bounce")
check("B4 posed IK arms (Str 1 & 2, IK_Stretch=0): hand-to-shoulder < 1 cm, pose not dropped, Clear restores keys",
      arms_p1["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM
      and arms_p2["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM
      and abs(arms_p1["arm_angle_after_deg"] - arms_p1["arm_angle_before_deg"]) < 8.0
      and keyops.fingerprint(hero) == fp_posed,
      (arms_p1, arms_p2["max_dist_change_mm"]))

# B5: Posed IK arms (unkeyed!) kept by Make Dance and restored at Strength 0
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
measure._set_ik_stretch(hero, 0.0)
for side, sign in (("L", 1.0), ("R", -1.0)):
    hero.pose.bones["hand_ik." + side].location = (0.06 * sign, -0.15, 0.04)
before_unkeyed = pose_snapshot(scene, hero, (1, 45, 90))
invariants.press("kyoushvi.make_bounce")
arms_unkeyed = measure.measure_arms(scene, hero, list(range(1, 181)))
scene.ky_bounce_strength = 0.0
unkeyed_str0 = max_pose_diff(before_unkeyed, pose_snapshot(scene, hero, (1, 45, 90)))
check("B5 posed unkeyed IK arms: kept (not dropped), hand-to-shoulder < 1 cm, Strength 0 exact",
      arms_unkeyed["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM
      and abs(arms_unkeyed["arm_angle_after_deg"] - arms_unkeyed["arm_angle_before_deg"]) < 8.0
      and unkeyed_str0 < 1e-4,
      (arms_unkeyed["max_dist_change_mm"], round(unkeyed_str0, 5)))

# B6: pole_vector = True
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
measure._set_ik_stretch(hero, 0.0)
for side in ("L", "R"):
    hero.pose.bones["upper_arm_parent." + side]["pole_vector"] = True
invariants.press("kyoushvi.make_bounce")
arms_pole = measure.measure_arms(scene, hero, list(range(1, 181)))
strip = bounce.bounce_strip(hero)
pole_curves = [c for layer in strip.action.layers for s in layer.strips for bag in s.channelbags for c in bag.fcurves
               if "upper_arm_ik_target." in c.data_path]
check("B6 pole_vector on: elbow pole keyed in dance layer and hand-to-shoulder < 1 cm",
      len(pole_curves) >= 6 and arms_pole["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM,
      "pole_curves=%d dist=%.2fmm" % (len(pole_curves), arms_pole["max_dist_change_mm"]))

# B7: IK_parent switched to Torso/Chest (not Root)
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
measure._set_ik_stretch(hero, 0.0)
measure._pose_arms_out(hero)
for side in ("L", "R"):
    sw = hero.pose.bones["upper_arm_parent." + side]
    if "IK_parent" in sw:
        sw["IK_parent"] = 2  # Torso on Rigify human rig (0=None, 1=Root, 2=Torso, 3=Chest)
invariants.press("kyoushvi.make_bounce")
arms_parent = measure.measure_arms(scene, hero, list(range(1, 181)))
check("B7 hand_ik parented to torso/chest: no double-move, hand-to-shoulder < 1 cm",
      arms_parent["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM, arms_parent)

# B8: FK arms (unposed FK dropped in both QUATERNION and XYZ Euler modes; posed FK kept)
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
hero.pose.bones["upper_arm_fk.L"].rotation_mode = "QUATERNION"
hero.pose.bones["upper_arm_fk.R"].rotation_mode = "XYZ"
for side in ("L", "R"):
    sw = hero.pose.bones["upper_arm_parent." + side]
    sw["IK_FK"] = 1.0
    sw.keyframe_insert('["IK_FK"]', frame=1)
before_fk = pose_snapshot(scene, hero, (1, 45))
invariants.press("kyoushvi.make_bounce")
arms_fk = measure.measure_arms(scene, hero, list(range(1, 181)))
strip = bounce.bounce_strip(hero)
fk_paths = {c.data_path for layer in strip.action.layers for s in layer.strips for bag in s.channelbags
            for c in bag.fcurves if "upper_arm_fk." in c.data_path}
invariants.press("kyoushvi.clear_bounce")
clear_fk = max_pose_diff(before_fk, pose_snapshot(scene, hero, (1, 45)))
check("B8 unposed FK arms (Quat + Euler): dropped (< 20 deg), keyed in own rotation mode, < 1 cm, Clear restores",
      arms_fk["arm_angle_after_deg"] < ARM_DROP_MAX_DEG
      and arms_fk["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM
      and any("upper_arm_fk.L" in p and "rotation_quaternion" in p for p in fk_paths)
      and any("upper_arm_fk.R" in p and "rotation_euler" in p for p in fk_paths)
      and clear_fk < 1e-4,
      (arms_fk, sorted(fk_paths), round(clear_fk, 5)))

# B9: Seeded Hero (every control keyed, Euler chest)
ctx = open_clean(fps=30, seeded=True, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
invariants.press("kyoushvi.make_bounce")
arms_seeded = measure.measure_arms(scene, hero, list(range(1, 181)))
check("B9 seeded Hero (every control keyed, Euler chest): hand-to-shoulder < 1 cm",
      arms_seeded["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM, arms_seeded)


# ============================================================== C: Q-02c Phrasing, bars, downbeat, blend, UI
ctx = open_clean(fps=30, seconds=12.0)
scene, hero = ctx.scene, ctx.hero
bpy.ops.kyoushvi.add_song(filepath=str(song_wav))
scene.ky_bounce_follow = True
invariants.press("kyoushvi.make_bounce")
period, beat, _bpm, _src = bounce.beat_grid(scene)
in_start = scene.frame_start + 0.5 * 30.0 + 2.0
in_end = scene.frame_end - 0.5 * 30.0 - 2.0
dips_c1 = measure.measure_dips(scene, hero, beat, period, in_start, in_end)
db_depths = [d for k, d in dips_c1["depths_mm"] if (k % 4) == 0]
off_depths = [d for k, d in dips_c1["depths_mm"] if (k % 4) in (1, 3)]
db_ratio = (sum(db_depths) / len(db_depths)) / max(sum(off_depths) / len(off_depths), 1e-6)
bars_c3 = measure.measure_bars(scene, hero, beat, period, in_start, in_end)
blend_c5 = measure.measure_blend(scene, hero, scene.frame_start, scene.frame_end, 0.5, 0.5)

check("C1 Song-slot dance with phrasing + blend: every dip within 1 frame of its beat (ROADMAP Q-02)",
      dips_c1["beats"] >= 16 and dips_c1["max_err_frames"] <= DIP_ERR_LIMIT_FRAMES,
      "beats=%d max_err=%.3f f" % (dips_c1["beats"], dips_c1["max_err_frames"]))
weak_depths = [d for k, d in dips_c1["depths_mm"] if (k % 4) != 0]
check("C2 downbeat accent: every bar's first beat dips deeper than every other beat, >= 1.15x on average "
      "(MOTION-05 fix)",
      db_depths and weak_depths and min(db_depths) > max(weak_depths) and db_ratio >= DOWNBEAT_RATIO_MIN,
      "ratio=%.3f down=%.2fmm off=%.2fmm" % (
          db_ratio, sum(db_depths) / len(db_depths), sum(off_depths) / len(off_depths)))
check("C3 no two bars identical across 4 full bars: min pairwise diff >= 1 mm (ROADMAP Q-02)",
      bars_c3["bars"] >= 4 and bars_c3["min_pair_diff_mm"] >= BAR_DIFF_MIN_MM
      and bars_c3["min_consec_diff_mm"] >= BAR_DIFF_MIN_MM, bars_c3)

# Half Time bar uniqueness
scene.ky_bounce_half = True
invariants.press("kyoushvi.make_bounce")
bars_half = measure.measure_bars(scene, hero, beat, period, in_start, in_end)
check("C3 Half Time: no two bars identical (min pairwise diff >= 1 mm)",
      bars_half["bars"] >= 4 and bars_half["min_pair_diff_mm"] >= BAR_DIFF_MIN_MM, bars_half)
scene.ky_bounce_half = False

# Phrasing 0 turns off accent & variation cleanly
has_phrasing_prop = hasattr(scene, "ky_bounce_phrasing")
if has_phrasing_prop:
    scene.ky_bounce_phrasing = 0.0
    invariants.press("kyoushvi.make_bounce")
    dips_p0 = measure.measure_dips(scene, hero, beat, period, in_start, in_end)
    db0 = [d for k, d in dips_p0["depths_mm"] if (k % 4) == 0]
    off0 = [d for k, d in dips_p0["depths_mm"] if (k % 4) in (1, 3)]
    ratio0 = (sum(db0) / len(db0)) / max(sum(off0) / len(off0), 1e-6)
    bars_p0 = measure.measure_bars(scene, hero, beat, period, in_start, in_end)
    check("C2 Phrasing=0 gives uniform beats and repeating bars",
          abs(ratio0 - 1.0) < 0.02 and bars_p0["min_pair_diff_mm"] < 0.1,
          "ratio=%.3f bar_diff=%.3fmm" % (ratio0, bars_p0["min_pair_diff_mm"]))
    scene.ky_bounce_phrasing = 0.5
else:
    check("C2 Phrasing property exists on Scene", False, "missing ky_bounce_phrasing")

# C4: Determinism (two Makes bit-identical + Strength 1->0.5->1 round-trip exact on chest and < 0.01 mm on arms)
invariants.press("kyoushvi.make_bounce")
h1 = layer_hash(hero)
invariants.press("kyoushvi.make_bounce")
h2 = layer_hash(hero)
pose_c4 = pose_snapshot(scene, hero, (15, 45, 90, 150))
chest_c4 = hashlib.sha1("".join(
    keyops.curve_fingerprint(c)
    for layer in bounce.bounce_strip(hero).action.layers
    for s in layer.strips for bag in s.channelbags
    for c in sorted(bag.fcurves, key=lambda c: (c.data_path, c.array_index))
    if '"breast.' in c.data_path).encode()).hexdigest()
scene.ky_bounce_strength = 0.5
scene.ky_bounce_strength = 1.0
chest_c4_after = hashlib.sha1("".join(
    keyops.curve_fingerprint(c)
    for layer in bounce.bounce_strip(hero).action.layers
    for s in layer.strips for bag in s.channelbags
    for c in sorted(bag.fcurves, key=lambda c: (c.data_path, c.array_index))
    if '"breast.' in c.data_path).encode()).hexdigest()
round_diff = max_pose_diff(pose_c4, pose_snapshot(scene, hero, (15, 45, 90, 150)))
check("C4 deterministic: Make twice gives bit-identical layer; Strength round-trip restores chest & pose",
      h1 == h2 and chest_c4 == chest_c4_after and round_diff < 1e-5,
      (h1 == h2, chest_c4 == chest_c4_after, round(round_diff, 6)))

# C5 & C6: Blend in/out in seconds + dip timing across 24, 30, 60 fps (D-6)
blend_ok = True
dip_fps_errs = {}
blend_details = {}
for fps_val in (24, 30, 60):
    ctx = open_clean(fps=fps_val, seconds=10.0)
    scene, hero = ctx.scene, ctx.hero
    bpy.ops.kyoushvi.add_song(filepath=str(song_wav))
    scene.frame_end = int(round(10.0 * fps_val))
    scene.ky_bounce_follow = True
    if hasattr(scene, "ky_bounce_blend_in"):
        scene.ky_bounce_blend_in = 0.5
        scene.ky_bounce_blend_out = 0.5
    invariants.press("kyoushvi.make_bounce")
    p_f, b_f, _bpm, _src = bounce.beat_grid(scene)
    d_f = measure.measure_dips(scene, hero, b_f, p_f,
                               scene.frame_start + 0.5 * fps_val + 2.0,
                               scene.frame_end - 0.5 * fps_val - 2.0, sub=4)
    dip_fps_errs[fps_val] = d_f["max_err_frames"]
    bl = measure.measure_blend(scene, hero, scene.frame_start, scene.frame_end, 0.5, 0.5)
    blend_details[fps_val] = bl
    if bl["start_mm"] >= BLEND_EDGE_MAX_MM or bl["end_mm"] >= BLEND_EDGE_MAX_MM:
        blend_ok = False
    # Check blend-in is active at 0.25 s (less than full steady-state dip/sway)
    if bl["blend_in_mid_mm"] <= 0.1:
        blend_ok = False
check("C5 Blend In / Out in seconds (D-6): edges < 0.5 mm and mid-blend active at 24/30/60 fps",
      blend_ok and hasattr(scene, "ky_bounce_blend_in") and hasattr(scene, "ky_bounce_blend_out"),
      blend_details)
check("C6 dips within 1 frame at 24, 30 and 60 fps with Song slot, phrasing and blends (ROADMAP Q-02)",
      all(err <= DIP_ERR_LIMIT_FRAMES for err in dip_fps_errs.values()), dip_fps_errs)

# C7: Per-character settings
ctx = open_clean(fps=30, seconds=6.0)
scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
proxies_ok = all(rig_settings.proxy_of(p) is not None
                 for p in ("ky_bounce_phrasing", "ky_bounce_blend_in", "ky_bounce_blend_out"))
if proxies_ok:
    character.pick(bpy.context, hero)
    rig_settings.sync(scene)
    scene.ky_bounce_phrasing = 0.8
    scene.ky_bounce_blend_in = 1.0
    character.pick(bpy.context, twin)
    rig_settings.sync(scene)
    scene.ky_bounce_phrasing = 0.2
    scene.ky_bounce_blend_in = 0.25
    character.pick(bpy.context, hero)
    rig_settings.sync(scene)
    per_rig_ok = abs(scene.ky_bounce_phrasing - 0.8) < 1e-5 and abs(scene.ky_bounce_blend_in - 1.0) < 1e-5
else:
    per_rig_ok = False
check("C7 Phrasing and Blend In/Out are per-character settings (rig_settings proxies)",
      proxies_ok and per_rig_ok, (proxies_ok, per_rig_ok))


# C8: UI draw_dance + register/unregister cleanliness
class Recorder:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            return self
        return call


draw_ok = hasattr(bounce, "draw_dance")
drawn_props = []
if draw_ok:
    rec = Recorder()
    bounce.draw_dance(rec, bpy.context)
    drawn_props = [args[1] for name, args, _kw in rec.calls if name == "prop" and len(args) >= 2]
    draw_ok = all(p in drawn_props for p in ("ky_bounce_phrasing", "ky_bounce_blend_in", "ky_bounce_blend_out"))
bounce.unregister()
unreg_ok = all(not hasattr(bpy.types.Scene, p) and rig_settings.proxy_of(p) is None
               for p in ("ky_bounce_phrasing", "ky_bounce_blend_in", "ky_bounce_blend_out"))
bounce.register()
rereg_ok = all(hasattr(bpy.types.Scene, p) and rig_settings.proxy_of(p) is not None
               for p in ("ky_bounce_phrasing", "ky_bounce_blend_in", "ky_bounce_blend_out"))
check("C8 draw_dance draws Phrasing/Blend controls and unregister/register is clean",
      draw_ok and unreg_ok and rereg_ok, (drawn_props, unreg_ok, rereg_ok))


# C9: Phrasing and Blend In / Out are in the panel (Motion > Dance > More) and are dance settings: changing one asks
# for Update Dance and Update Dance makes the panel up to date again. A dance made before Q-02 has neither in its
# record: with the panel at their defaults it is up to date (no red Update on open), and changing Phrasing on it
# asks for Update Dance.
class Folds(Recorder):
    """A Recorder whose folds (layout.panel) are all open, as if the user had opened More."""

    def panel(self, *_args, **_kwargs):
        return self, self


def dance_more_props(context):
    layout = Folds()
    animate_ui.window_manager(context).ky_motion_kind = "DANCE"
    animate_sections.draw_motion(layout, context)
    return [args[1] for name, args, _kw in layout.calls if name == "prop" and len(args) >= 2]


PHRASE_PROPS = ("ky_bounce_phrasing", "ky_bounce_blend_in", "ky_bounce_blend_out")
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
character.pick(bpy.context, hero)
rig_settings.sync(scene)
drawn = dance_more_props(bpy.context)
invariants.press("kyoushvi.make_bounce")
fresh = not results.changed(scene, hero, results.DANCE)
lit = {}
for prop, value in zip(PHRASE_PROPS, (0.8, 1.0, 0.25)):
    before = getattr(scene, prop)
    setattr(scene, prop, value)
    lit[prop] = results.changed(scene, hero, results.DANCE)
    setattr(scene, prop, before)
back = not results.changed(scene, hero, results.DANCE)
scene.ky_bounce_phrasing = 0.8
ok_update, _ = invariants.press("kyoushvi.make_bounce")
updated = not results.changed(scene, hero, results.DANCE)
scene.ky_bounce_phrasing = bounce.PHRASING_DEFAULT
lit_default = results.changed(scene, hero, results.DANCE)
check("C9 Motion > Dance > More shows Phrasing, Blend In and Blend Out; changing one asks for Update Dance; "
      "Update Dance is up to date again",
      all(p in drawn for p in PHRASE_PROPS) and fresh and all(lit.values()) and back and ok_update and updated
      and lit_default,
      dict(drawn=[p for p in drawn if p.startswith("ky_bounce")], fresh=fresh, lit=lit, back=back, updated=updated,
           lit_default=lit_default))
entry = results.record(hero, results.DANCE)
entry["settings"] = {k: v for k, v in entry["settings"].items() if k not in ("phrasing", "blend_in", "blend_out")}
results.remember(hero, results.DANCE, entry)         # the record a dance made before Q-02 has
old_quiet = not results.changed(scene, hero, results.DANCE)
scene.ky_bounce_phrasing = 0.3
old_lit = results.changed(scene, hero, results.DANCE)
scene.ky_bounce_phrasing = bounce.PHRASING_DEFAULT
check("C9 a dance made before Q-02 (no Phrasing / Blend in its record) needs no Update at the default Phrasing and "
      "Blend; changing Phrasing on it asks for Update Dance", old_quiet and old_lit, (old_quiet, old_lit))


# ============================================================== D: Compat + B-27 & R6 coexistence
# D1: Old pre-Q-02 ky_bounce record opens, Strength works, Clear works
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
invariants.press("kyoushvi.make_bounce")
rec_data = json.loads(hero[bounce._TAG])
rec_data.pop("arms", None)
rec_data.pop("phrase", None)
if "swing" in rec_data:
    rec_data["swing"].pop("phrase", None)
hero[bounce._TAG] = json.dumps(rec_data)
str_ok = bounce.set_strength(hero, 1.5)
clr_ok, clr_txt = invariants.press("kyoushvi.clear_bounce")
check("D1 pre-Q-02 dance record (no arms/phrase fields): Strength and Clear work cleanly",
      str_ok and clr_ok and bounce.bounce_strip(hero) is None, clr_txt[-100:])

# D2: Coexistence with B-27 (sitting FK legs) + R6 (keyed Side X / Up-down Y) + Q-02 (arms + phrasing)
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
measure._set_ik_stretch(hero, 0.0)
for side, sign in (("L", 1.0), ("R", -1.0)):
    parent = hero.pose.bones["thigh_parent." + side]
    parent["IK_FK"] = 1.0
    parent.keyframe_insert('["IK_FK"]', frame=1)
    thigh, shin = hero.pose.bones["thigh_fk." + side], hero.pose.bones["shin_fk." + side]
    thigh.rotation_mode = shin.rotation_mode = "QUATERNION"
    thigh.rotation_quaternion = Quaternion((0, 1, 0), sign * math.radians(35)) @ Quaternion((1, 0, 0), math.radians(70))
    shin.rotation_quaternion = Quaternion((1, 0, 0), math.radians(-100))
    thigh.keyframe_insert("rotation_quaternion", frame=1)
    shin.keyframe_insert("rotation_quaternion", frame=1)
invariants.press("kyoushvi.make_bounce")
owner = bounce.axes_owner(hero)
owner["ky_dance_x"] = 1.0
owner.keyframe_insert('["ky_dance_x"]', frame=59)
owner["ky_dance_x"] = 0.0
owner.keyframe_insert('["ky_dance_x"]', frame=60)
ok_d2, _ = invariants.press("kyoushvi.make_bounce")
frames_d2 = list(range(1, 181))
arms_d2 = measure.measure_arms(scene, hero, frames_d2)
# Measure FK foot slip and Side=0 torso spread
strip = bounce.bounce_strip(hero)
slip = 0.0
xs_late = []
for f in frames_d2:
    strip.mute = True
    scene.frame_set(f)
    still_f = {s: (hero.matrix_world @ hero.pose.bones["DEF-foot." + s].head).copy() for s in ("L", "R")}
    strip.mute = False
    scene.frame_set(f)
    for s in ("L", "R"):
        slip = max(slip, ((hero.matrix_world @ hero.pose.bones["DEF-foot." + s].head) - still_f[s]).length)
    if 70 <= f <= 160:
        xs_late.append(hero.pose.bones["torso"].head.x)
side_spread_mm = (max(xs_late) - min(xs_late)) * 1000.0
check("D2 B-27 sitting FK legs + R6 keyed X/Y + Q-02 arms & phrasing all work together",
      ok_d2 and slip * 1000.0 < FOOT_SLIP_LIMIT_MM and side_spread_mm < 0.1
      and arms_d2["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM,
      "foot_slip=%.2fmm side_spread=%.3fmm arm_dist=%.2fmm" % (
          slip * 1000.0, side_spread_mm, arms_d2["max_dist_change_mm"]))

# ============================================================== E: Clear takes the kept-pose keys out (review #6)
# Make Dance keys a posed, unkeyed control once at the start so the COMBINE layer does not replace the pose. Clear
# must take those keys (and the "<rig>Action" Make created for them) out again, with the pose exactly as before,
# and must leave a kept key alone once the user keyed that channel again.
POSED = (("torso", "location", (0.0, 0.03, -0.02)),
         ("chest", "rotation_quaternion", tuple(Quaternion((1.0, 0.0, 0.0), math.radians(12.0)))))


def pose_user(rig):
    for name, channel, values in POSED:
        bone = rig.pose.bones[name]
        if channel == "rotation_quaternion":
            bone.rotation_mode = "QUATERNION"
        setattr(bone, channel, values)


def basis_of(rig):
    return {name: [tuple(getattr(rig.pose.bones[name], prop)) for prop in
                   ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")]
            for name in bounce.CONTROLS if name in rig.pose.bones}


def basis_diff(a, b):
    return max((abs(x - y) for name in a for pa, pb in zip(a[name], b[name]) for x, y in zip(pa, pb)), default=0.0)


def own_keys(rig):
    """Keys in the rig's own action slot (the dance layer's own action is not counted)."""
    return sum(len(curve.keyframe_points) for curve in keyops.fcurves(rig))


ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
action_before = hero.animation_data.action if hero.animation_data else None
actions_before = sorted(a.name for a in bpy.data.actions)
pose_user(hero)
basis_before = basis_of(hero)
ok_e1, _ = invariants.press("kyoushvi.make_bounce")
kept_e1 = json.loads(hero[bounce._TAG]).get("kept_keys")
made_action = hero.animation_data.action
keys_made = own_keys(hero)
dialog = animate_sections._dance_removal(bpy.context, hero) if hasattr(bounce, "kept_pose_keys") else None
invariants.press("kyoushvi.clear_bounce")
scene.frame_set(1)
basis_after = basis_of(hero)
check("E1 precondition: no rig action, two posed unkeyed controls, Make Dance keeps them with 7 keys",
      ok_e1 and action_before is None and kept_e1 == 2 and made_action is not None and keys_made == 7,
      "action_before=%s kept=%s keys=%s" % (action_before, kept_e1, keys_made))
check("E1 the Clear Dance dialog counts the 7 pose-holding keys it removes",
      dialog is not None and "7 pose-holding keyframes" in dialog.text, dialog.text if dialog else "no kept_pose_keys")
check("E1 Clear Dance removes the kept-pose keys and the action Make created, the pose stays exactly",
      (hero.animation_data.action is None and sorted(a.name for a in bpy.data.actions) == actions_before
       and basis_diff(basis_before, basis_after) < 1e-6),
      "action=%s keys_left=%d actions_new=%s pose_diff=%.2e" % (
          hero.animation_data.action.name if hero.animation_data.action else None, own_keys(hero),
          sorted(set(a.name for a in bpy.data.actions) - set(actions_before)),
          basis_diff(basis_before, basis_after)))

# E2: the rig has the user's own action: their curves stay byte-identical, only the kept keys go
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
head = hero.pose.bones["head"]
head.rotation_mode = "QUATERNION"
for frame, angle in ((1, 0.0), (40, 15.0), (90, -10.0)):
    head.rotation_quaternion = Quaternion((0.0, 0.0, 1.0), math.radians(angle))
    head.keyframe_insert("rotation_quaternion", frame=frame, group="head")
scene.frame_set(1)                                 # the head as its keys give it at frame 1, where E2 compares
pose_user(hero)
basis_e2 = basis_of(hero)
user_action = hero.animation_data.action
fp_user = keyops.fingerprint(hero)
paths_user = sorted((c.data_path, c.array_index) for c in keyops.fcurves(hero))
invariants.press("kyoushvi.make_bounce")
keys_e2 = own_keys(hero)
invariants.press("kyoushvi.make_bounce")          # Make again (Update Dance): clears, then keeps the pose again
kept_again = json.loads(hero[bounce._TAG]).get("kept_keys")
invariants.press("kyoushvi.clear_bounce")
scene.frame_set(1)
head_ok = hero.animation_data.action == user_action and keyops.fingerprint(hero) == fp_user
check("E2 with the user's own action: Make adds 7 kept keys, Make again keeps 2 controls again, Clear gives the "
      "action back byte-identical (same curves, same keys) and the pose exactly",
      keys_e2 == 12 + 7 and kept_again == 2 and head_ok
      and sorted((c.data_path, c.array_index) for c in keyops.fcurves(hero)) == paths_user
      and basis_diff(basis_e2, basis_of(hero)) < 1e-6,
      "keys after Make=%d kept again=%s same action=%s curves=%d/%d pose_diff=%.2e" % (
          keys_e2, kept_again, head_ok, len(keyops.fcurves(hero)), len(paths_user),
          basis_diff(basis_e2, basis_of(hero))))

# E3: a kept key the user keyed again (a second key on that channel) is theirs: Clear leaves that channel's keys
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
pose_user(hero)
invariants.press("kyoushvi.make_bounce")
torso = hero.pose.bones["torso"]
scene.frame_set(60)
torso.location = (0.0, 0.05, 0.0)
torso.keyframe_insert("location", frame=60, group="torso")
invariants.press("kyoushvi.clear_bounce")
torso_curves = [keyops.find_fcurve(hero, torso.path_from_id("location"), i) for i in range(3)]
chest_curves = [keyops.find_fcurve(hero, hero.pose.bones["chest"].path_from_id("rotation_quaternion"), i)
                for i in range(4)]
check("E3 a kept channel the user keyed again keeps both its keys; the untouched kept channel still goes",
      all(c is not None and len(c.keyframe_points) == 2 for c in torso_curves)
      and all(c is None for c in chest_curves),
      "torso keys=%s chest curves left=%d" % ([len(c.keyframe_points) if c else None for c in torso_curves],
                                              sum(c is not None for c in chest_curves)))

# E4: a dance made before this fix has no "kept" entry in its record: Clear leaves its keys, as it always did
ctx = open_clean(fps=30, seconds=6.0)
scene, hero = ctx.scene, ctx.hero
pose_user(hero)
basis_e4 = basis_of(hero)
invariants.press("kyoushvi.make_bounce")
record_e4 = json.loads(hero[bounce._TAG])
record_e4.pop("kept", None)
hero[bounce._TAG] = json.dumps(record_e4)
keys_e4 = own_keys(hero)
ok_e4, _ = invariants.press("kyoushvi.clear_bounce")
scene.frame_set(1)
check("E4 a dance record without the kept entry (older file): Clear keeps its pose keys and the pose",
      ok_e4 and keys_e4 == 7 and own_keys(hero) == 7 and basis_diff(basis_e4, basis_of(hero)) < 1e-6,
      "keys %d -> %d pose_diff=%.2e" % (keys_e4, own_keys(hero), basis_diff(basis_e4, basis_of(hero))))

# ============================================================== H: real characters (MOTION-05 verify: Changli)
# Opened read-only from the harness and never saved. Groove at Strength 1, 120 BPM, the defaults of Phrasing and
# Blend In / Out (what a click on Make Dance gives).
if os.environ.get("R202_SKIP_HARNESS") == "1":
    print("SKIP H real characters (R202_SKIP_HARNESS=1)", flush=True)
else:
    for label, path in HARNESS:
        if not path.is_file():
            print("SKIP H %s: %s not found" % (label, path), flush=True)
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        scene = bpy.context.scene
        rig = next((o for o in bpy.data.objects if o.type == "ARMATURE" and "torso" in o.pose.bones), None)
        if rig is None:
            check("H %s has a set-up rig" % label, False, path)
            continue
        character.pick(bpy.context, rig)
        fps = scene.render.fps / scene.render.fps_base
        scene.frame_start, scene.frame_end = 1, int(round(8.0 * fps))
        scene.ky_bounce_follow, scene.ky_bounce_bpm = False, 120.0
        scene.ky_bounce_style, scene.ky_bounce_strength = "GROOVE", 1.0
        scene.ky_bounce_half = scene.ky_bounce_flip = False
        for obj in bpy.data.objects:
            if obj.type == "MESH":
                obj.hide_viewport = True
        probe = [1, int(fps), int(3 * fps), scene.frame_end]
        before = pose_snapshot(scene, rig, probe)
        ok_make, _ = invariants.press("kyoushvi.make_bounce")
        period, beat, _bpm, _src = bounce.beat_grid(scene)
        frames = list(range(scene.frame_start, scene.frame_end + 1, 1 if fps <= 30 else 2))
        arms_h = measure.measure_arms(scene, rig, frames)
        inner = (scene.frame_start + 0.5 * fps + 2.0, scene.frame_end - 0.5 * fps - 2.0)
        dips_h = measure.measure_dips(scene, rig, beat, period, inner[0], inner[1], sub=4)
        bars_h = measure.measure_bars(scene, rig, beat, period, inner[0], inner[1])
        check("H %s (%d fps) Groove Strength 1: hand-to-shoulder change < 1 cm, A-pose arms lowered" % (label, fps),
              ok_make and arms_h["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM
              and arms_h["arm_angle_after_deg"] < ARM_DROP_MAX_DEG < arms_h["arm_angle_before_deg"], arms_h)
        check("H %s: every dip within 1 frame of its beat, no two bars identical" % label,
              dips_h["beats"] >= 8 and dips_h["max_err_frames"] <= DIP_ERR_LIMIT_FRAMES
              and bars_h["bars"] >= 2 and bars_h["min_pair_diff_mm"] >= BAR_DIFF_MIN_MM,
              "dip err %.2f f over %d beats, %s" % (dips_h["max_err_frames"], dips_h["beats"], bars_h))
        ok_clear, _ = invariants.press("kyoushvi.clear_bounce")
        after = pose_snapshot(scene, rig, probe)
        check("H %s: Clear Dance gives the pose back exactly" % label,
              ok_clear and bounce.bounce_strip(rig) is None and max_pose_diff(before, after) < 1e-5,
              "max diff %.2e" % max_pose_diff(before, after))
        measure._pose_arms_out(rig)
        ok_posed, _ = invariants.press("kyoushvi.make_bounce")
        arms_p = measure.measure_arms(scene, rig, frames)
        check("H %s: posed IK arms keep their pose and ride with the body (< 1 cm)" % label,
              ok_posed and arms_p["max_dist_change_mm"] < HAND_SHOULDER_LIMIT_MM
              and abs(arms_p["arm_angle_after_deg"] - arms_p["arm_angle_before_deg"]) < 2.0, arms_p)

failed = [name for name, ok in RESULTS if not ok]
print("Q-02 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: %s" % failed[0])
