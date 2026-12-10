# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-04a: Make and Update Magic as a jobs.Job with progress and Esc (FIX.md, ROADMAP-10 S1-03).

Spec: docs/kyoushvi/specs/Q-04.md.
Supports Q_04_ROOT env var to verify red-before / green-after across checkouts.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_04_job_blender.py
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy

ROOT = Path(os.environ.get("Q_04_ROOT") or Path(__file__).resolve().parents[2]).resolve()
THIS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(THIS / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="q04_job_test_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants, q_04_magic  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import jobs, keyops, magic, results  # noqa: E402

check("S0 add-on loaded from expected root", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)

invariants.build_characters(WORK)
CLEAN30 = invariants.base_file(WORK, 30, seeded=False)
PATH30 = invariants.base_file(WORK, 30, seeded=True)

# ================================================================ J1: 900-frame tick budget & progress
res = q_04_magic.measure_job(WORK, n_frames=900)
check("J1 magic.magic_job exists and finishes on a 900-frame synthetic character (FIX.md)",
      res.get("has_job") and res.get("state") == "FINISHED", res)
# ROADMAP S1-03 / brief: Magic's own steps < 0.20 s and p99 step < 0.05 s (UI repaints >= 5/s; sway_spring's
# one collider+preroll step is G-spring's sub-generator, same as FIX.md K6 ~0.21-0.33 s)
check("J2 900-frame Magic job: Magic's own longest step < 0.2 s (%.3f s at %r) and p99 < 0.05 s (%.4f s)"
      % (res.get("longest_magic_step_s", 99.0), res.get("longest_magic_text", ""), res.get("p99_step_s", 99.0)),
      res.get("has_job") and res.get("longest_magic_step_s", 99.0) < 0.20 and res.get("p99_step_s", 99.0) < 0.05
      and res.get("longest_step_s", 99.0) < 0.50,
      (res.get("steps"), res.get("seconds"), res.get("longest_magic_step_s"), res.get("longest_magic_text"),
       res.get("longest_step_s"), res.get("longest_text"), res.get("p99_step_s")))
check("J3 progress never overflows (done <= total) and covers multiple phases",
      res.get("has_job") and res.get("progress_overflows") == 0 and len(res.get("phases", [])) >= 4,
      (res.get("progress_overflows"), res.get("phases")))

# ================================================================ J4: Esc at EVERY phase on fresh rig
# (with unfiled pinyin hair bones AND without face sliders!)
for phase, info in res.get("esc_phases", {}).items():
    check("J4 Esc during fresh Magic '%s' phase stops < 1 s and leaves every hash unchanged" % phase,
          info["hit"] and info["state"] == "CANCELLED" and info["esc_ms"] < 1000.0 and not info["diffs"],
          info)

# ================================================================ J5: Esc during Update Magic
ctx = invariants.open_file(PATH30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 90
ok_m, text_m = invariants.press("kyoushvi.magic")
scene.ky_magic_strength = 1.8
scene.ky_spring_preset_hair = "SOFT" if scene.ky_spring_preset_hair != "SOFT" else "HAIR"
before_upd = q_04_magic._full_state(ctx)
if hasattr(magic, "magic_job"):
    runner = jobs.begin(magic.magic_job(bpy.context, hero, 1, 90, strength=1.8), undo=False, log=True)
    hit_hair = False
    while runner.running:
        runner.tick(0.0)
        if "hair" in (runner.text or "").lower():
            hit_hair = True
            break
    t0 = time.perf_counter()
    if runner.running:
        runner.cancel("Esc")
    esc_ms = (time.perf_counter() - t0) * 1000.0
    diffs_upd = q_04_magic._diff_state(ctx, before_upd, q_04_magic._full_state(ctx))
    check("J5 Esc during Update Magic (hair phase) stops < 1 s and leaves old Magic intact (0 diffs)",
          ok_m and hit_hair and runner.state == "CANCELLED" and esc_ms < 1000.0 and not diffs_upd,
          (hit_hair, runner.state, round(esc_ms, 2), diffs_upd))
else:
    check("J5 Esc during Update Magic", False, "no magic_job")

# ================================================================ J6: Esc during Update of legacy pre-S1-40 Magic
ctx = invariants.open_file(PATH30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 90
action = hero.animation_data.action
backup = action.copy()
backup.name = "Animate Magic backup " + hero.name
backup.use_fake_user = True
hero["ky_magic"] = json.dumps({"backup": backup.name, "action": action.name, "blend": "REPLACE",
                               "start": 1, "end": 90})
layer = bpy.data.actions.new("Animate Magic " + hero.name)
slot = layer.slots.new(id_type="OBJECT", name=hero.name)
bag = layer.layers.new("L").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
c = bag.fcurves.new('pose.bones["shoulder.L"].rotation_quaternion', index=0)
c.keyframe_points.insert(1, 1.0)
tr = hero.animation_data.nla_tracks.new()
tr.name = "Animate Magic"
st = tr.strips.new("Magic", 1, layer)
st.action_slot = slot
st.blend_type = "COMBINE"
hero.animation_data.action_blend_type = "COMBINE"
before_leg = q_04_magic._full_state(ctx)
if hasattr(magic, "magic_job"):
    runner = jobs.begin(magic.magic_job(bpy.context, hero, 1, 90), undo=False, log=True)
    hit_read = False
    while runner.running:
        runner.tick(0.0)
        if "reading" in (runner.text or "").lower():
            hit_read = True
            break
    if runner.running:
        runner.cancel("Esc")
    diffs_leg = q_04_magic._diff_state(ctx, before_leg, q_04_magic._full_state(ctx))
    check("J6 Esc during Update of legacy pre-S1-40 Magic restores legacy record, backup and track (0 diffs)",
          hit_read and runner.state == "CANCELLED" and not diffs_leg, (hit_read, runner.state, diffs_leg))
else:
    check("J6 Esc during Update of legacy pre-S1-40 Magic", False, "no magic_job")

# ================================================================ J11: Esc after an orphan Magic breathing is replaced
# LOW 3 (review 26 Nov): Magic's breathing layer whose entry the Magic record lost (anti_stiff still says the
# layer is Magic's) was deleted outright by breathing_steps; a Transaction cannot bring a deleted NLA track back,
# so Esc after that step left the character without its breathing track. Retired instead, Esc restores it.
def _tracks(rig):
    animation = rig.animation_data
    return [(t.name, t.mute, [s.action.name if s.action else "" for s in t.strips])
            for t in (animation.nla_tracks if animation else ())]


ctx = invariants.open_file(PATH30)
scene, hero = ctx.scene, ctx.hero
scene.frame_start, scene.frame_end = 1, 90
from setup_wizard.kyoushvi import anti_stiff  # noqa: E402
ok_o, _text_o = invariants.press("kyoushvi.magic")
record_o = magic.record_of(hero) or {}
had_breath = "breathing" in record_o.get("parts", {}) and anti_stiff.owner_of(hero) == "magic"
if had_breath:
    del record_o["parts"]["breathing"]          # the orphan: the layer stays, Magic's record forgot it
    magic._save(hero, record_o)
tracks_before = _tracks(hero)
before_orphan = q_04_magic._full_state(ctx)
runner = jobs.begin(magic.magic_job(bpy.context, hero, 1, 90), undo=False, log=True)
hit_breath = retired_seen = False
while runner.running:
    runner.tick(0.0)
    if "breathing" in (runner.text or "").lower():
        hit_breath = True
        if runner.running:
            runner.tick(0.0)    # one step into breathing_steps: the orphan layer is taken out here
        retired_seen = any(name.endswith(" (old)") for name, _mute, _acts in _tracks(hero))
        break
if runner.running:
    runner.cancel("Esc")
tracks_after = _tracks(hero)
diffs_orphan = q_04_magic._diff_state(ctx, before_orphan, q_04_magic._full_state(ctx))
check("J11 Esc after Update Magic replaced an orphan Magic breathing layer brings its NLA track back "
      "(name, mute, action) with 0 diffs (LOW 3)",
      ok_o and had_breath and hit_breath and retired_seen and runner.state == "CANCELLED"
      and tracks_after == tracks_before and not diffs_orphan,
      (ok_o, had_breath, hit_breath, retired_seen, runner.state, tracks_before, tracks_after, diffs_orphan))

# ================================================================ J7: Job commit records panel result & matches execute
ctx1 = invariants.open_file(CLEAN30)
ctx1.scene.frame_start, ctx1.scene.frame_end = 1, 90
q_04_magic._key_ik_arm_move(ctx1.hero, 30, start=1, interp="LINEAR")
ok_e, _ = invariants.press("kyoushvi.magic")
fp_exec = keyops.fingerprint(ctx1.hero)

ctx2 = invariants.open_file(CLEAN30)
ctx2.scene.frame_start, ctx2.scene.frame_end = 1, 90
q_04_magic._key_ik_arm_move(ctx2.hero, 30, start=1, interp="LINEAR")
if hasattr(magic, "magic_job"):
    runner = jobs.begin(magic.magic_job(bpy.context, ctx2.hero, 1, 90, record=True), undo=False, log=True)
    while runner.running:
        runner.tick(0.0)
    fp_job = keyops.fingerprint(ctx2.hero)
    has_rec = results.record(ctx2.hero, results.MAGIC) is not None
    check("J7 magic_job commit records results.MAGIC and matches execute() bit-identically",
          ok_e and runner.state == "FINISHED" and has_rec and fp_job == fp_exec,
          (runner.state, has_rec, fp_job == fp_exec))
else:
    check("J7 magic_job commit records results.MAGIC", False, "no magic_job")

# ================================================================ J8: MagicError on missing backup (legacy & v3)
ctx = invariants.open_file(PATH30)
scene, hero = ctx.scene, ctx.hero
hero["ky_magic"] = json.dumps({"backup": "MissingBackupAction", "action": hero.animation_data.action.name,
                               "blend": "REPLACE", "start": 1, "end": 90})
before_err = q_04_magic._full_state(ctx)
ok_err, text_err = invariants.press("kyoushvi.magic")
diffs_err = q_04_magic._diff_state(ctx, before_err, q_04_magic._full_state(ctx))
check("J8 missing legacy backup refuses with CANCELLED and 0 changes",
      not ok_err and "safety copy" in text_err and not diffs_err, (ok_err, text_err, diffs_err))

# Busy refusal when another job is active
ctx = invariants.open_file(CLEAN30)
dummy = jobs.Job("Other Job", (jobs.Progress(i, 5, "step") for i in range(5)))
r_other = jobs.begin(dummy, undo=False, log=False)
try:
    ok_busy, text_busy = invariants.press("kyoushvi.magic")
finally:
    r_other.cancel("done")
check("J9 Make Magic refuses cleanly (CANCELLED) while another job is running",
      not ok_busy and ("busy" in text_busy.lower() or "still" in text_busy.lower()), (ok_busy, text_busy))

# ================================================================ J10: the tooltip tells what Magic replaces
# Hair, clothes and chest are baked into the rig's own action as Magic-owned keys (magic._owned_bake, keyops
# displace), so a promise that every own key stays as it is would be false (merged review 26 Nov, MEDIUM).
tip = magic.KYOUSHVI_OT_Magic.bl_description
check("J10 Make Magic tooltip makes no 'your keys stay exactly' promise and says hair, clothes and chest keys are "
      "replaced until Undo Magic",
      "stay exactly" not in tip and all(word in tip for word in ("hair", "clothes", "chest", "replaced", "Undo Magic")),
      tip)

failed = [name for name, ok in RESULTS if not ok]
print("Q-04-JOB %s: %d passed, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS) - len(failed), len(failed)),
      flush=True)
sys.exit(1 if failed else 0)
