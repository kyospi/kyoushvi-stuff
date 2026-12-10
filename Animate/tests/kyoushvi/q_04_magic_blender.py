# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-04b: Magic as real polish — IK/FK evaluated-pose overlap layer, dense curve preservation on 128 BPM copied dance,
easing into stops, composition over Dance/Idle, and schema-2 / pre-S1-40 backwards compatibility.

Spec: docs/kyoushvi/specs/Q-04.md. Findings: MOTION-11, MOTION-V4 (AUDIT-10.json).
Supports Q_04_ROOT env var to verify red-before / green-after across checkouts.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_04_magic_blender.py
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

from mathutils import Quaternion

ROOT = Path(os.environ.get("Q_04_ROOT") or Path(__file__).resolve().parents[2]).resolve()
THIS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(THIS / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q04_magic_test_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants, q_04_magic  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import keyops, magic  # noqa: E402

check("S0 add-on loaded from expected root", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)

invariants.build_characters(WORK)

# ================================================================ A: IK arms hand lag (ROADMAP Q-04, MOTION-11)
ik = q_04_magic.measure_ik(WORK)
# ROADMAP Q-04 / MOTION-11 verify: IK arms hand lag >= 2 frames at 30 fps
check("A1 IK arms 30 fps: hand lag >= 2 frames (ROADMAP Q-04, MOTION-11)",
      ik["by_fps"]["30"]["ok"] and ik["lag_frames_30"] >= 2.0, ik["by_fps"]["30"])
# D-6: the same lag in seconds at 24, 30, 60 fps, within the project's 2 % norm for "same at 24/30/60" (q_01
# FPS_SAME, q_03 A10), and at least the ROADMAP Q-04 2 frames at every fps (24 fps: 0.083 s)
FPS_SAME = 0.02
secs = [ik["by_fps"][str(f)]["lag_seconds_crossing"] for f in (24, 30, 60)]
check("A2 IK arms 24/30/60 fps: the same lag in seconds within 2 % and >= 2 frames at each fps (D-6, ROADMAP Q-04)",
      min(secs) > 0 and max(secs) / min(secs) - 1.0 <= FPS_SAME
      and all(s >= 2.0 / f for s, f in zip(secs, (24, 30, 60))), ik["lag_seconds"])
# MOTION-11 / MOTION-V4: faded out in holds and zero outside frame range; own curves untouched
check("A3 IK arms: faded in holds (<= 1 mm), zero outside range, own curves bit-identical",
      all(v["hold_residual_mm"] <= 1.0 and v["outside_mm"] < 1e-3 and v["own_curves_unchanged"]
          for v in ik["by_fps"].values()),
      {k: (v["hold_residual_mm"], v["outside_mm"], v["own_curves_unchanged"]) for k, v in ik["by_fps"].items()})

# ================================================================ B: sparse FK arms (MOTION-V4 verify)
fk = q_04_magic.measure_fk_sparse(WORK)
check("B1 sparse FK arm: hand lag >= 2 frames (MOTION-V4 verify)",
      fk["ok"] and fk["lag_frames"] >= 2.0, fk)
check("B2 sparse FK arm: bend capped <= 12.5 deg, faded in hold <= 0.1 deg, own curves bit-identical (MOTION-V4)",
      fk["max_deg"] <= 12.5 and fk["hold_deg"] <= 0.1 and fk["own_curves_unchanged"], fk)

# ================================================================ C: copied 128 BPM dance (ROADMAP Q-04, MOTION-V4)
dance = q_04_magic.measure_dance(WORK)
for label in ("dense", "thinned"):
    d = dance[label]
    # ROADMAP Q-04 / MOTION-V4 verify: speed extremes within +-1 frame, hand-to-hip in holds <= 5 mm, dense unshifted
    check("C1 copied 128 BPM dance (%s): hand speed extremes within +-1 frame (ROADMAP Q-04, MOTION-V4)" % label,
          d["ok"] and d["peaks_before"] >= 4 and d["speed_extreme_max_shift_frames"] <= 1, d)
    check("C2 copied 128 BPM dance (%s): hand-to-hip in hold within 5 mm and curves bit-identical (MOTION-V4)" % label,
          d["hold_hand_hip_diff_mm"] <= 5.0 and d["curves_bit_identical"], d)

# C3: dense curve ONLY on non-zero array_index (Euler Z, index 2) must still be detected as dense
clean30 = invariants.base_file(WORK, 30, seeded=False)
ctx = invariants.open_file(clean30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 120
hero.pose.bones["upper_arm_parent.L"]["IK_FK"] = 1.0
bone = hero.pose.bones["forearm_fk.L"]
bone.rotation_mode = "XYZ"
frames = list(range(1, 121))
keyops.write(hero, None, bone.path_from_id("rotation_euler"), 2, frames,
             [0.5 * math.sin(2.0 * math.pi * f / 14.0) for f in frames])
is_dense_z = magic._dense(hero, ("shoulder.L", "upper_arm_fk.L", "forearm_fk.L", "hand_fk.L"), 1, 120) \
    if hasattr(magic, "_dense") else False
check("C3 dense curve keyed only on array_index=2 is still recognised as dense", is_dense_z)

# ================================================================ D: easing into stops (ROADMAP Q-04, MOTION-11)
ease = q_04_magic.measure_easing(WORK)
for key, label in (("fk_linear", "FK linear"), ("fk_bezier_vector", "FK Bezier-VECTOR"), ("ik_linear", "IK linear")):
    c = ease["cases"][key]
    check("D1 %s easing: arrival speed into stop clearly slowed (ratio <= 0.65), hold and foot exact (MOTION-11)"
          % label, c["ok"] and c["arrival_speed_ratio"] <= 0.65 and c["hold_err_mm"] <= 0.5 and c["foot_err_mm"] < 1e-3,
          c)

# D2: IK hand rotation-only linear move into stop also eases
ctx = invariants.open_file(clean30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 120
hero.pose.bones["upper_arm_parent.L"]["IK_FK"] = 0.0
hand = hero.pose.bones["hand_ik.L"]
hand.rotation_mode = "QUATERNION"
qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in (0.0, 0.0, 60.0, 60.0)]
for idx in range(4):
    keyops.write(hero, None, hand.path_from_id("rotation_quaternion"), idx, [1, 15, 45, 110],
                 [q[idx] for q in qs], interpolation="LINEAR")
q_before = []
for f in range(40, 47):
    scene.frame_set(f)
    q_before.append(hand.matrix_basis.to_quaternion().copy())
for part in magic.PARTS:
    setattr(scene, "ky_magic_" + part, part == "easing")
ok_r, text_r = invariants.press("kyoushvi.magic")
q_after = []
for f in range(40, 47):
    scene.frame_set(f)
    q_after.append(hand.matrix_basis.to_quaternion().copy())
spd_b = sum(math.degrees(a.rotation_difference(b).angle) for a, b in zip(q_before[2:5], q_before[3:6]))
spd_a = sum(math.degrees(a.rotation_difference(b).angle) for a, b in zip(q_after[2:5], q_after[3:6]))
check("D2 IK wrist rotation-only linear move into stop slows down (ratio <= 0.65)",
      ok_r and spd_b > 1.0 and spd_a / spd_b <= 0.65, (text_r, round(spd_a / max(spd_b, 1e-6), 3)))

# ================================================================ E: composition over Dance & schema-2 compatibility
# E1: Magic layered on top of Dance + user FK arm keys -> exact Undo
ctx = invariants.open_file(clean30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 120
scene.ky_bounce_follow = False
scene.ky_bounce_bpm = 120.0
scene.ky_chest_bounce = False
invariants.press("kyoushvi.make_bounce")
hero.pose.bones["upper_arm_parent.L"]["IK_FK"] = 1.0
p = hero.pose.bones["upper_arm_fk.L"].path_from_id("rotation_quaternion")
qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in (0.0, 50.0, 0.0)]
for idx in range(4):
    keyops.write(hero, None, p, idx, [1, 20, 40], [q[idx] for q in qs], interpolation="LINEAR")
snap_before = invariants.snapshot(ctx)
for part in magic.PARTS:
    setattr(scene, "ky_magic_" + part, part in ("overlap", "easing", "breathing"))
ok_m, text_m = invariants.press("kyoushvi.magic")
# Measure that evaluated arm differs from Dance-only (motion layer active) and Undo restores exact snapshot
scene.frame_set(22)
mat_magic = hero.pose.bones["DEF-hand.L"].matrix.copy()
ok_u, text_u = invariants.press("kyoushvi.undo_magic")
scene.frame_set(22)
mat_undone = hero.pose.bones["DEF-hand.L"].matrix.copy()
changes, _ = invariants.compare(ctx, snap_before, invariants.snapshot(ctx))
bad = {k: v[:2] for k, v in changes.items() if v}
check("E1 Magic over Dance + arm keys: applies motion layer and Undo Magic restores Dance + keys bit-identically",
      ok_m and ok_u and (mat_magic.translation - mat_undone.translation).length > 0.003 and not bad,
      (text_m, text_u, bad))

# E2: Schema 2 (S1-40) record with in-place shifted & eased keys -> Undo and Update both restore original keys
ctx = invariants.open_file(clean30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 120
hero.pose.bones["upper_arm_parent.L"]["IK_FK"] = 1.0
bone = hero.pose.bones["forearm_fk.L"]
path = bone.path_from_id("rotation_quaternion")
qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in (0.0, 45.0, 0.0)]
for idx in range(4):
    keyops.write(hero, None, path, idx, [1, 20, 40], [q[idx] for q in qs], interpolation="LINEAR")
fp_orig = keyops.fingerprint(hero)
# Hand-build a schema 2 record as S1-40 wrote it (backup + shifted/eased keys in place)
backup = hero.animation_data.action.copy()
backup.name = magic.BACKUP_PREFIX + hero.name
backup.use_fake_user = False
hero["ky_magic_backup"] = backup
token = "deadbeef1234"
hero.animation_data.action["ky_magic_token"] = token
shifts, eased_rec = [], []
for idx in range(4):
    c = keyops.find_fcurve(hero, path, idx)
    for pt in c.keyframe_points:
        pt.co.x += 2.0
        pt.handle_left.x += 2.0
        pt.handle_right.x += 2.0
        pt.interpolation = "BEZIER"
    c.update()
    runs = keyops.encode_runs([1.0, 20.0, 40.0])
    shifts.append({"p": path, "i": idx, "m": [[2.0, runs]]})
    eased_rec.append({"p": path, "i": idx, "e": runs})
hero["ky_magic"] = json.dumps({
    "schema": 2, "token": token, "backup": backup.name, "action": hero.animation_data.action.name,
    "slot": hero.animation_data.action_slot.identifier, "blend": "REPLACE", "created": False, "sealed": True,
    "start": 1, "end": 120, "skipped": {},
    "parts": {
        "overlap": {"inputs": {"start": 1, "end": 120, "strength": 1.0, "fps": 30.0}, "curves": shifts},
        "easing": {"inputs": {"start": 1, "end": 120}, "curves": eased_rec},
    },
})
# Update from schema 2 -> schema 3 must put old shifted/eased keys back in the own action and make the layer
for part in magic.PARTS:
    setattr(scene, "ky_magic_" + part, part in ("overlap", "easing"))
ok_up, text_up = invariants.press("kyoushvi.magic")
fp_after_upgrade = keyops.fingerprint(hero)
schema_now = json.loads(hero["ky_magic"]).get("schema")
ok_un, text_un = invariants.press("kyoushvi.undo_magic")
check("E2 Schema 2 record Update upgrades to schema 3, puts shifted/eased keys back bit-identically, Undo clean",
      ok_up and ok_un and schema_now == 3 and fp_after_upgrade == fp_orig and keyops.fingerprint(hero) == fp_orig
      and not hero.animation_data.nla_tracks,
      (text_up, schema_now, fp_after_upgrade == fp_orig, text_un))

failed = [name for name, ok in RESULTS if not ok]
print("Q-04 %s: %d passed, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS) - len(failed), len(failed)),
      flush=True)
sys.exit(1 if failed else 0)
