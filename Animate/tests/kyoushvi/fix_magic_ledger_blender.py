# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Review fixes: Undo Magic and Clear give back the user's keys after later work covered Magic's (FIX.md).

Spec: docs/kyoushvi/specs/FIX.md. Synthetic Hero/Twin from tools/kyoushvi/qa/invariants.py.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/fix_magic_ledger_blender.py

P1  rig REPLACE -> Magic (breathing) -> Make Idle -> Undo Magic: still Combine (the Idle layer needs it); Clear
    Idle: REPLACE again (the blend from before Magic)
P2  Magic (overlap) -> Make Walk -> Undo Magic -> Clear Walk: the arm and head keys are exactly as before Magic
P2e the same with easing on linear keys
P4  Make Spring -> Magic (hair) -> Make Walk -> Undo Magic -> Clear Walk -> Clear Hair & cloth: hair and clothes keys
    exactly as before Make Spring, no Magic record left in the key ledger
P5  a clean file: Make Spring -> Update Spring -> Clear: no empty hair or clothes curve left behind
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="fix_magic_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants  # noqa: E402

RESULTS = []
CHAINS = ("shoulder.L", "upper_arm_fk.L", "forearm_fk.L", "hand_fk.L", "shoulder.R", "upper_arm_fk.R",
          "forearm_fk.R", "hand_fk.R", "chest", "neck", "head")


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:500]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import keyops, magic, sway_spring  # noqa: E402

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)


def press(idname, **props):
    return invariants.press(idname, **props)


def prints(rig, test):
    return {(c.data_path, c.array_index): keyops.curve_fingerprint(c) for c in keyops.fcurves(rig) if test(c.data_path)}


def chain_test(path):
    bone, rest = keyops.split_bone_path(path)
    return bone in CHAINS and rest.startswith(".rotation")


def role_test(ctx, *roles):
    def test(path):
        bone, _rest = keyops.split_bone_path(path)
        return ctx.roles.get(bone) in roles
    return test


def only(scene, *parts):
    for part in magic.PARTS:
        setattr(scene, "ky_magic_" + part, part in parts)


def differ(a, b):
    return sorted(key for key in set(a) | set(b) if a.get(key) != b.get(key))


invariants.build_characters(WORK)
PATH30 = invariants.base_file(WORK, 30)
CLEAN30 = invariants.base_file(WORK, 30, seeded=False)

# ================================================================ P1: the blend after Undo / Clear
ctx = invariants.open_file(PATH30)
hero = ctx.hero
hero.animation_data.action_blend_type = "REPLACE"
only(ctx.scene, "breathing")
ok_m, text_m = press("kyoushvi.magic")
ok_i, text_i = press("kyoushvi.make_idle")
idle_record = json.loads(hero.get("ky_idle_layer", "{}"))
check("P1 Magic (breathing) then Make Idle: the Idle notes REPLACE, the blend from before Magic",
      ok_m and ok_i and idle_record.get("blend") == "REPLACE", (text_m, text_i, idle_record.get("blend")))
ok_u, text_u = press("kyoushvi.undo_magic")
tracks = [t.name for t in hero.animation_data.nla_tracks]
check("P1 Undo Magic: the action stays Combine while the Idle layer is there",
      ok_u and "Animate Idle" in tracks and hero.animation_data.action_blend_type == "COMBINE",
      (text_u, tracks, hero.animation_data.action_blend_type))
ok_c, text_c = press("kyoushvi.clear_idle")
check("P1 Clear Idle: the blend from before Magic is back (REPLACE)",
      ok_c and hero.animation_data.action_blend_type == "REPLACE", (text_c, hero.animation_data.action_blend_type))

def motion_layer_keys(rig):
    """Keyframes written into Magic's Q-04 motion layer (Animate Magic Motion)."""
    anim = rig.animation_data
    track = anim.nla_tracks.get(magic.MOTION_TRACK) if anim else None
    if track is None or not len(track.strips):
        return 0
    strip = track.strips[0]
    return sum(len(curve.keyframe_points) for layer in strip.action.layers for lstrip in layer.strips
               for bag in lstrip.channelbags for curve in bag.fcurves)


# ================================================================ P2: overlap under a later walk
ctx = invariants.open_file(PATH30)
hero = ctx.hero
before = prints(hero, chain_test)
only(ctx.scene, "overlap")
ok_m, text_m = press("kyoushvi.magic")
moved = differ(before, prints(hero, chain_test))
layer_keys_p2 = motion_layer_keys(hero)
ok_w, text_w = press("kyoushvi.make_walk_cycle")
ok_u, text_u = press("kyoushvi.undo_magic")
ok_c, text_c = press("kyoushvi.clear_walk")
after = prints(hero, chain_test)
# Q-04: overlap lives in Magic's Combine layer (never mutating user keys); Undo Magic removes the layer cleanly
check("P2 Magic overlap wrote its motion layer and left the user's own chain keys untouched (Q-04)",
      ok_m and layer_keys_p2 >= 10 and not moved, (text_m, layer_keys_p2, len(moved)))
check("P2 Make Walk -> Undo Magic -> Clear Walk: every arm, chest and head key exactly as before Magic",
      ok_w and ok_u and ok_c and not differ(before, after) and motion_layer_keys(hero) == 0,
      (text_u, differ(before, after)[:6], motion_layer_keys(hero)))
check("P2 ... and Undo Magic did not claim keys it could not put back",
      "could not put" not in text_u, text_u)

# ================================================================ P2e: easing under a later walk
ctx = invariants.open_file(CLEAN30)
hero, start, fps = ctx.hero, ctx.scene.frame_start, ctx.fps
for name, degrees in (("upper_arm_fk.L", 40.0), ("forearm_fk.L", 30.0), ("hand_fk.L", 20.0), ("head", 15.0)):
    bone = hero.pose.bones[name]
    bone.rotation_mode = "QUATERNION"
    path = bone.path_from_id("rotation_quaternion")
    frames = [start + round(s * fps) for s in (0.5, 2.0, 4.0)]
    for index, values in ((0, [1.0, math.cos(math.radians(degrees) / 2), 1.0]),
                          (1, [0.0, math.sin(math.radians(degrees) / 2), 0.0])):
        keyops.write(hero, None, path, index, frames, values, interpolation="LINEAR")
before = prints(hero, chain_test)
only(ctx.scene, "easing")
ok_m, text_m = press("kyoushvi.magic")
eased_layer = motion_layer_keys(hero)
ok_w, _text_w = press("kyoushvi.make_walk_cycle")
ok_u, text_u = press("kyoushvi.undo_magic")
ok_c, _text_c = press("kyoushvi.clear_walk")
after = prints(hero, chain_test)
check("P2e Magic eased in its motion layer, then Walk -> Undo Magic -> Clear Walk: the keys are linear again, exactly",
      ok_m and eased_layer > 0 and ok_w and ok_u and ok_c and not differ(before, after)
      and motion_layer_keys(hero) == 0, (text_m, eased_layer, text_u, differ(before, after)))

# ================================================================ P2s: schema-2 buried keys still mend under Walk
ctx = invariants.open_file(CLEAN30)
hero, start, fps = ctx.hero, ctx.scene.frame_start, ctx.fps
for name, degrees in (("upper_arm_fk.L", 40.0), ("forearm_fk.L", 30.0), ("hand_fk.L", 20.0)):
    bone = hero.pose.bones[name]
    bone.rotation_mode = "QUATERNION"
    path = bone.path_from_id("rotation_quaternion")
    frames = [start + round(s * fps) for s in (0.5, 2.0, 4.0)]
    for index, values in ((0, [1.0, math.cos(math.radians(degrees) / 2), 1.0]),
                          (1, [0.0, math.sin(math.radians(degrees) / 2), 0.0])):
        keyops.write(hero, None, path, index, frames, values, interpolation="LINEAR")
before_s2 = prints(hero, chain_test)
backup_s2 = hero.animation_data.action.copy()
backup_s2.name = magic.BACKUP_PREFIX + hero.name
backup_s2.use_fake_user = False
hero["ky_magic_backup"] = backup_s2
hero.animation_data.action["ky_magic_token"] = "s2buried1234"
shifts_s2, eased_s2 = [], []
for name, depth in (("upper_arm_fk.L", 1), ("forearm_fk.L", 2), ("hand_fk.L", 3)):
    path = hero.pose.bones[name].path_from_id("rotation_quaternion")
    for idx in (0, 1):
        c = keyops.find_fcurve(hero, path, idx)
        orig = [p.co.x for p in c.keyframe_points]
        for pt in c.keyframe_points:
            pt.co.x += depth
            pt.handle_left.x += depth
            pt.handle_right.x += depth
            pt.interpolation = "BEZIER"
        c.update()
        runs = keyops.encode_runs(orig)
        shifts_s2.append({"p": path, "i": idx, "m": [[float(depth), runs]]})
        eased_s2.append({"p": path, "i": idx, "e": runs})
hero["ky_magic"] = json.dumps({
    "schema": 2, "token": "s2buried1234", "backup": backup_s2.name, "action": hero.animation_data.action.name,
    "slot": hero.animation_data.action_slot.identifier, "blend": "REPLACE", "created": False, "sealed": True,
    "start": start, "end": ctx.scene.frame_end, "skipped": {},
    "parts": {"overlap": {"inputs": {"start": start, "end": ctx.scene.frame_end}, "curves": shifts_s2},
              "easing": {"inputs": {"start": start, "end": ctx.scene.frame_end}, "curves": eased_s2}},
})
ok_w2, _ = press("kyoushvi.make_walk_cycle")
ok_u2, text_u2 = press("kyoushvi.undo_magic")
ok_c2, _ = press("kyoushvi.clear_walk")
check("P2s schema-2 in-place shifts/easing buried under Walk still mend back bit-identically",
      ok_w2 and ok_u2 and ok_c2 and not differ(before_s2, prints(hero, chain_test)) and "could not put" not in text_u2,
      (text_u2, differ(before_s2, prints(hero, chain_test))[:4]))

# ================================================================ P4: Magic's hair under a later spring re-bake
ctx = invariants.open_file(PATH30)
hero = ctx.hero
hair = role_test(ctx, "HAIR", "CLOTHES")
before = prints(hero, hair)
steps = [press("kyoushvi.bake_spring")]
only(ctx.scene, "hair")
steps.append(press("kyoushvi.magic"))
steps.append(press("kyoushvi.make_walk_cycle"))
steps.append(press("kyoushvi.undo_magic"))
features_after_undo = keyops.features(hero)
steps.append(press("kyoushvi.clear_walk"))
steps.append(press("kyoushvi.clear_spring"))
after = prints(hero, hair)
check("P4 every step finished", all(ok for ok, _text in steps), [text for ok, text in steps if not ok])
check("P4 Undo Magic leaves no Magic hair layer in the key ledger", "magic.hair" not in features_after_undo,
      features_after_undo)
check("P4 Spring -> Magic -> Walk -> Undo Magic -> Clear Walk -> Clear Hair & cloth: hair and clothes keys exactly "
      "as before Make Spring", not differ(before, after) and "magic.hair" not in keyops.features(hero),
      (len(differ(before, after)), keyops.features(hero)))

# ================================================================ P5: Update Spring then Clear on a clean file
ctx = invariants.open_file(CLEAN30)
hero = ctx.hero
hair = role_test(ctx, "HAIR", "CLOTHES")
curves_before = len(prints(hero, hair))
ok_b, text_b = press("kyoushvi.bake_spring")
# Q-12: Make Spring writes its own layer, not the rig's action: what it made is counted in both
made = len(prints(hero, hair)) + sway_spring.layer_keys(hero)
ctx.scene.ky_spring_preset = [item.identifier for item in
                              bpy.types.Scene.bl_rna.properties["ky_spring_preset"].enum_items
                              if item.identifier != ctx.scene.ky_spring_preset][0]
ok_u, text_u = press("kyoushvi.bake_spring")
ok_c, text_c = press("kyoushvi.clear_spring")
left = [key for key, _print in prints(hero, hair).items()]
check("P5 Make Spring -> Update Spring -> Clear: no hair or clothes curve left (as many as before: %d)"
      % curves_before, ok_b and ok_u and ok_c and made > 0 and len(left) == curves_before,
      (text_u, text_c, made, left[:4]))

failed = [name for name, ok in RESULTS if not ok]
print("SUMMARY %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
if failed:
    sys.exit(1)
