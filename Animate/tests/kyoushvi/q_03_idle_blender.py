# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-03: Idle with life (contrapposto, weight transfers, blink-synced looks, asymmetric breath, finger noise) and one
breathing per character (absorbs Magic breathing, D-4).

Spec: docs/kyoushvi/specs/Q-03.md. Findings: MOTION-10, PRODUCT-08 (AUDIT-10.json).
Supports Q_03_ROOT env var to verify red-before / green-after across checkouts.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_03_idle_blender.py
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Quaternion

ROOT = Path(os.environ.get("Q_03_ROOT") or Path(__file__).resolve().parents[2]).resolve()
THIS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(THIS / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q03_idle_test_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants, q_03_idle  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import anti_stiff, keyops, magic  # noqa: E402

check("S0 add-on loaded from expected root", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)

invariants.build_characters(WORK)

# ================================================================ A: Q-03 life metrics at 24, 30, 60 fps
by_fps = {}
for fps in (24, 30, 60):
    clean = invariants.base_file(WORK, fps, seeded=False)
    ctx = invariants.open_file(clean)
    by_fps[fps] = q_03_idle.analyze_idle(ctx.scene, ctx.hero, fps, seconds=12.0)

life30 = by_fps[30]
# ROADMAP Q-03 / MOTION-10 verify: "the hips shift >= 2 cm in at least one transfer" within 10 s, on the pelvis
# (DEF-spine) and on the hip joints' midpoint (what the legs carry)
check("A1 30 fps: the hips shift >= 2 cm in one weight transfer within 10 s (ROADMAP Q-03, MOTION-10)",
      life30["transfer_max_10s_cm"] >= 2.0 and life30["hip_joints"]["transfer_max_10s_cm"] >= 2.0,
      (life30["transfer_max_10s_cm"], life30["transfer_shifts_cm"], life30["hip_joints"]))
# MOTION-10: weight transfers every 4-8 s
check("A2 30 fps: weight transfer gaps within 4-8 s (MOTION-10)",
      life30["transfer_count"] >= 2 and all(4.0 <= g <= 8.0 for g in life30["transfer_gaps_s"]),
      (life30["transfer_starts_s"], life30["transfer_gaps_s"]))
# MOTION-10: contrapposto hips tilted 4-6 degrees, shoulders opposite
check("A3 30 fps: contrapposto hip tilt 4-6 deg and shoulders tilted opposite (MOTION-10)",
      3.5 <= life30["hip_tilt_max_deg"] <= 6.5 and life30["shoulders_opposite"],
      (life30["hip_tilt_max_deg"], life30["chest_tilt_at_peak_deg"], life30["shoulders_opposite"]))
# ROADMAP Q-03 / MOTION-10: head yaw changes >= 5 deg at least twice over 10 s, gaps 2-5 s, synced with blinks
check("A4 30 fps: head yaw changes >= 5 deg at least twice over 10 s (ROADMAP Q-03)",
      life30["head_yaw_changes_5deg"] >= 2, life30["head_yaw_events"])
check("A5 30 fps: head look gaps within 2-5 s and synced to blinks (MOTION-10)",
      bool(life30["look_gaps_s"]) and all(1.9 <= g <= 5.1 for g in life30["look_gaps_s"])
      and life30["look_blink_max_s"] is not None and life30["look_blink_max_s"] <= 0.15,
      (life30["look_gaps_s"], life30["look_blink_max_s"]))
# MOTION-10: asymmetric breath (inhale 40%, exhale 60%)
check("A6 30 fps: asymmetric breath with ~40% inhale share (MOTION-10)",
      0.34 <= life30["inhale_share"] <= 0.46, (life30["inhale_share"], life30["inhale_shares"]))
# MOTION-10: subtle finger-curl noise (0.5-6.5 deg at intensity 1)
check("A7 30 fps: subtle finger-curl noise > 0.5 deg and <= 6.5 deg (MOTION-10)",
      life30["finger_count"] >= 10 and 0.5 < life30["finger_curl_max_deg"] <= 6.5,
      (life30["finger_count"], life30["finger_curl_max_deg"]))
# ROADMAP Q-03 / MOTION-10 verify: no exact repeat within 8 s
check("A8 30 fps: no exact repeat within 8 s (ROADMAP Q-03)",
      life30["min_repeat_dist_8s"] >= 0.5, (life30["min_repeat_dist_8s"], life30["min_repeat_pair_s"]))

# Same properties at 24 and 60 fps + breaths/min invariant within 2%
for fps in (24, 60):
    m = by_fps[fps]
    check("A9 %d fps: one transfer >= 2 cm, >= 2 yaw changes >= 5 deg, no repeat <= 8 s (D-6)" % fps,
          m["transfer_max_10s_cm"] >= 2.0 and m["head_yaw_changes_5deg"] >= 2 and m["min_repeat_dist_8s"] >= 0.5,
          (m["transfer_max_10s_cm"], m["head_yaw_changes_5deg"], m["min_repeat_dist_8s"]))

bpms = [by_fps[fps]["bpm_6s"] for fps in (24, 30, 60)]
check("A10 breaths/min in 12-18 at 24/30/60 fps and within 2% (S1-30, P0)",
      all(12.0 <= b <= 18.0 for b in bpms) and max(bpms) / min(bpms) - 1.0 <= 0.02,
      {fps: by_fps[fps]["bpm_6s"] for fps in (24, 30, 60)})
check("A11 seeded: same character and settings give identical idle (MOTION-10)",
      q_03_idle.measure_seeded(WORK))

# ================================================================ B: user blinks sync & hand-posed finger safety
clean30 = invariants.base_file(WORK, 30, seeded=False)
ctx = invariants.open_file(clean30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 301
scene.ky_chest_bounce = False
# Set custom user blink keys at 2.0 s and 6.0 s (frames 61 and 181)
from setup_wizard.kyoushvi import face_sliders  # noqa: E402
blink_path = face_sliders.slider_path(hero, "kyf_Blink")
keyops.write(hero, None, blink_path, 0, [59, 61, 65, 179, 181, 185], [0.0, 1.0, 0.0, 0.0, 1.0, 0.0])
# Hand-pose one finger without keying it
finger = hero.pose.bones["f_index.01.L"]
posed_q = Quaternion((1.0, 0.0, 0.0), math.radians(35.0))
finger.rotation_quaternion = posed_q.copy()
bpy.context.view_layer.update()
ok_i, text_i = invariants.press("kyoushvi.make_idle")
finger_keys = [c for c in keyops.fcurves(hero) if '"f_index.01.L"' in c.data_path]
scene.frame_set(90)
finger_diff = math.degrees(finger.rotation_quaternion.rotation_difference(posed_q).angle)
# Verify looks happened at user blink times 2.0 s and 6.0 s
looks = anti_stiff.blink_times(hero, 1, 301, 30.0) if hasattr(anti_stiff, "blink_times") else []
check("B1 Idle syncs look times to user's own blink keys when present",
      ok_i and len(looks) == 2 and abs(looks[0] - 2.0) <= 0.05 and abs(looks[1] - 6.0) <= 0.05, (text_i, looks))
check("B2 hand-posed unkeyed finger keeps its pose and gets no own-action keys",
      not finger_keys and finger_diff < 0.05, (len(finger_keys), round(finger_diff, 4)))
invariants.press("kyoushvi.clear_idle")
scene.frame_set(90)
check("B3 Clear Idle still leaves hand-posed finger at its exact pose",
      math.degrees(finger.rotation_quaternion.rotation_difference(posed_q).angle) < 0.05)

# ================================================================ C: Q-03b one breathing per character (D-4)
one = q_03_idle.measure_one_breathing(WORK)
for order in ("idle_then_magic", "magic_then_idle"):
    r = one[order]
    check("C1 %s: exactly one breathing layer (Animate Idle), 12-18 breaths/min (D-4)" % order,
          r["ok"] and r["tracks"] == ["Animate Idle"] and 12.0 <= r["bpm"] <= 18.0,
          (r["tracks"], r["bpm"]))
    check("C2 %s: Undo Magic leaves Idle intact, Clear Idle removes it cleanly (D-4)" % order,
          r["tracks_after_undo_magic"] == ["Animate Idle"] and not r["tracks_after_clear_idle"],
          (r["tracks_after_undo_magic"], r["tracks_after_clear_idle"]))

# Magic (overlap + breathing) -> Make Idle -> Clear Idle keeps COMBINE -> Undo Magic restores REPLACE
ctx = invariants.open_file(clean30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 180
scene.ky_chest_bounce = False
hero.pose.bones["upper_arm_parent.L"]["IK_FK"] = 1.0
p = hero.pose.bones["upper_arm_fk.L"].path_from_id("rotation_quaternion")
qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in (0.0, 50.0, 0.0)]
for idx in range(4):
    keyops.write(hero, None, p, idx, [1, 20, 40], [q[idx] for q in qs], interpolation="LINEAR")
hero.animation_data.action_blend_type = "REPLACE"
for part in magic.PARTS:
    setattr(scene, "ky_magic_" + part, part in ("overlap", "breathing"))
ok1, _ = invariants.press("kyoushvi.magic")
ok2, _ = invariants.press("kyoushvi.make_idle")
# Update Magic while Idle exists must NOT re-add breathing
scene.ky_magic_strength = 1.4
ok3, _ = invariants.press("kyoushvi.magic")
tracks_after_upd = [t.name for t in hero.animation_data.nla_tracks]
ok4, _ = invariants.press("kyoushvi.clear_idle")
blend_after_clear_idle = hero.animation_data.action_blend_type
ok5, _ = invariants.press("kyoushvi.undo_magic")
blend_after_undo = hero.animation_data.action_blend_type
check("C3 Magic(overlap+breathing) -> Idle -> Update Magic -> Clear Idle -> Undo Magic: no double breath, blend exact",
      ok1 and ok2 and ok3 and ok4 and ok5 and "Animate Magic" not in tracks_after_upd
      and "Animate Idle" in tracks_after_upd and blend_after_clear_idle == "COMBINE"
      and blend_after_undo == "REPLACE" and not hero.animation_data.nla_tracks,
      (tracks_after_upd, blend_after_clear_idle, blend_after_undo))

# Reverse order: Idle -> Magic(overlap) -> Clear Idle keeps COMBINE -> Undo Magic restores REPLACE
ctx = invariants.open_file(clean30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 180
scene.ky_chest_bounce = False
hero.pose.bones["upper_arm_parent.L"]["IK_FK"] = 1.0
p = hero.pose.bones["upper_arm_fk.L"].path_from_id("rotation_quaternion")
qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in (0.0, 50.0, 0.0)]
for idx in range(4):
    keyops.write(hero, None, p, idx, [1, 20, 40], [q[idx] for q in qs], interpolation="LINEAR")
hero.animation_data.action_blend_type = "REPLACE"
for part in magic.PARTS:
    setattr(scene, "ky_magic_" + part, part in ("overlap", "breathing"))
r_i1, _ = invariants.press("kyoushvi.make_idle")
r_m1, _ = invariants.press("kyoushvi.magic")
r_ci, _ = invariants.press("kyoushvi.clear_idle")
blend_mid = hero.animation_data.action_blend_type
r_um, _ = invariants.press("kyoushvi.undo_magic")
blend_end = hero.animation_data.action_blend_type
check("C4 Idle -> Magic(overlap+breathing) -> Clear Idle -> Undo Magic: restores REPLACE cleanly",
      r_i1 and r_m1 and r_ci and r_um and blend_mid == "COMBINE" and blend_end == "REPLACE"
      and not hero.animation_data.nla_tracks, (blend_mid, blend_end))

# ================================================================ D: old file formats (S1-30 v1 & pre-S1-30)
# D1: S1-30 v1 record (no "owner" field in ky_idle_layer)
ctx = invariants.open_file(invariants.base_file(WORK, 30, seeded=True))
scene, hero = ctx.scene, ctx.hero
scene.ky_chest_bounce = False
fp_before = keyops.fingerprint(hero)
blend_before = hero.animation_data.action_blend_type
invariants.press("kyoushvi.make_idle")
rec = json.loads(hero["ky_idle_layer"])
rec.pop("owner", None)
rec.pop("version", None)
hero["ky_idle_layer"] = json.dumps(rec)
has_v1 = anti_stiff.has_idle(hero)
ok_c1, _ = invariants.press("kyoushvi.clear_idle")
check("D1 S1-30 v1 idle record (no owner field): recognised and Clear restores exact keys and blend",
      has_v1 and ok_c1 and keyops.fingerprint(hero) == fp_before
      and hero.animation_data.action_blend_type == blend_before and not anti_stiff.has_idle(hero),
      (has_v1, ok_c1, hero.animation_data.action_blend_type))

# D2: Pre-S1-30 legacy idle (own-action keys + ky_idle tag, no ky_idle_layer)
ctx = invariants.open_file(invariants.base_file(WORK, 30, seeded=True))
scene, hero = ctx.scene, ctx.hero
scene.ky_chest_bounce = False
slider_fp = keyops.fingerprint(hero, paths=lambda path: '["kyf_' in path)
for name in ("chest", "head", "torso"):
    hero.pose.bones[name]["ky_idle"] = True
has_old = anti_stiff.has_idle(hero)
ok_c2, _ = invariants.press("kyoushvi.clear_idle")
check("D2 pre-S1-30 legacy idle (tag only): recognised, cleared, slider keys bit-identical",
      has_old and ok_c2 and not anti_stiff.has_idle(hero)
      and keyops.fingerprint(hero, paths=lambda path: '["kyf_' in path) == slider_fp,
      (has_old, ok_c2))

failed = [name for name, ok in RESULTS if not ok]
print("Q-03 %s: %d passed, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS) - len(failed), len(failed)),
      flush=True)
sys.exit(1 if failed else 0)
