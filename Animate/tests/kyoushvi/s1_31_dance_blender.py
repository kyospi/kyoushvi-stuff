# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-31: Dance Strength per character, chest made again once after a drag, legs kept on the floor (ROADMAP-10).

Audit MOTION-V5 (one Strength for every dancer, the chest spring solved again on every slider tick) and MOTION-V1
(FK legs carried down by the dips, so the feet sink). Runs on the invariants harness's synthetic characters (a real
Rigify rig from the human metarig with breast bones, and a second character), in a temporary folder. Checks measure
hashes of the other dancer's layer, slider update times, and DEF-foot heights in the world.
Spec: docs/kyoushvi/specs/S1-31.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_31_dance_blender.py
"""
import hashlib
import json
import math
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

import bpy  # noqa: E402

from qa import invariants  # noqa: E402

RESULTS = []
WORK = Path(tempfile.mkdtemp(prefix="s1_31_"))
FRAME_BUDGET = 0.05    # s per slider update: 20 fps while dragging (ROADMAP S1-31)
SINK_LIMIT = 0.002     # m: DEF-foot may go at most 2 mm below where it stood (ROADMAP S1-31)


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import bounce, character, keyops, rig_settings, walk_generator as walk  # noqa: E402

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)
invariants.build_characters(WORK)


def open_clean(fps=30):
    ctx = invariants.open_file(invariants.base_file(WORK, fps, seeded=False))
    scene = ctx.scene
    scene.ky_bounce_follow = False
    scene.ky_bounce_bpm = 120.0
    scene.ky_chest_bounce = True
    invariants._hide_meshes(ctx)
    return ctx


def layer_hash(rig):
    """sha1 over the dance layer of `rig`: every key of its action and the strip's influence."""
    strip = bounce.bounce_strip(rig)
    if strip is None:
        return None
    digest = hashlib.sha1()
    for layer in strip.action.layers:
        for action_strip in layer.strips:
            for bag in action_strip.channelbags:
                for curve in sorted(bag.fcurves, key=lambda c: (c.data_path, c.array_index)):
                    digest.update(keyops.curve_fingerprint(curve).encode())
    influence = strip.fcurves.find("influence")
    values = [p.co.y for p in influence.keyframe_points] if influence is not None else [strip.influence]
    digest.update(repr([round(v, 6) for v in values]).encode())
    return digest.hexdigest()


def chest_hash(rig):
    strip = bounce.bounce_strip(rig)
    digest = hashlib.sha1()
    for layer in strip.action.layers:
        for action_strip in layer.strips:
            for bag in action_strip.channelbags:
                for curve in sorted(bag.fcurves, key=lambda c: (c.data_path, c.array_index)):
                    if '"breast.' in curve.data_path:
                        digest.update(keyops.curve_fingerprint(curve).encode())
    return digest.hexdigest()


def influence_of(rig):
    strip = bounce.bounce_strip(rig)
    curve = strip.fcurves.find("influence")
    return curve.keyframe_points[0].co.y if curve is not None and len(curve.keyframe_points) else strip.influence


def pick(rig):
    reason = character.pick(bpy.context, rig)
    rig_settings.sync(bpy.context.scene)
    return reason


def foot_heights(rig, frames):
    scene = bpy.context.scene
    out = []
    for frame in frames:
        scene.frame_set(frame)
        out.append(min((rig.matrix_world @ rig.pose.bones[name].head).z for name in ("DEF-foot.L", "DEF-foot.R")))
    return out


# ============================================================== K: Strength belongs to one character (MOTION-V5)
ctx = open_clean()
hero, twin, scene = ctx.hero, ctx.twin, ctx.scene
check("K0 Dance Strength is a per-character setting", rig_settings.proxy_of("ky_bounce_strength") is not None)
pick(hero)
scene.ky_bounce_strength = 1.0
ok, text = invariants.press("kyoushvi.make_bounce")
check("K1 Make Dance on the first character", ok and bounce.layer_chest(hero), text)
pick(twin)
scene.ky_bounce_strength = 1.4
ok, text = invariants.press("kyoushvi.make_bounce")
check("K1 ... and on the second, with its own Strength", ok and bounce.layer_chest(twin), text)
twin_hash, twin_chest = layer_hash(twin), chest_hash(twin)
pick(hero)
check("K2 picking the first character shows its own Strength", abs(scene.ky_bounce_strength - 1.0) < 1e-6,
      scene.ky_bounce_strength)
rebuilds = bounce.STATS["chest_rebuilds"]
scene.ky_bounce_strength = 0.5
check("K3 changing its Strength leaves the other dancer's layer bit-identical (influence and chest keys)",
      layer_hash(twin) == twin_hash)
check("K4 ... and changes its own: influence 0.25, its chest keys made again once, 0.5 kept in its record",
      abs(influence_of(hero) - 0.25) < 1e-6 and bounce.STATS["chest_rebuilds"] == rebuilds + 1
      and abs(json.loads(hero[bounce._TAG])["strength"] - 0.5) < 1e-9,
      (influence_of(hero), bounce.STATS["chest_rebuilds"] - rebuilds, json.loads(hero[bounce._TAG]).get("strength")))
pick(twin)
check("K5 picking the other dancer shows its Strength, 1.4, and changes nothing",
      abs(scene.ky_bounce_strength - 1.4) < 1e-6 and layer_hash(twin) == twin_hash, scene.ky_bounce_strength)

# ---- dragging: influence at once, chest once after the drag
pick(hero)
bounce.DEFER = True
rebuilds = bounce.STATS["chest_rebuilds"]
chest_before = chest_hash(hero)
times = []
for step in range(21):
    started = time.perf_counter()
    scene.ky_bounce_strength = 0.5 + step * 0.05
    times.append(time.perf_counter() - started)
check("K6 each slider step of a drag takes under 50 ms (20 fps or more)", max(times) < FRAME_BUDGET,
      "slowest %.1f ms" % (max(times) * 1000))
check("K7 during the drag the influence follows at once, the chest keys are not made again",
      abs(influence_of(hero) - 0.75) < 1e-6 and chest_hash(hero) == chest_before
      and bounce.STATS["chest_rebuilds"] == rebuilds, (influence_of(hero), bounce.STATS["chest_rebuilds"] - rebuilds))
time.sleep(bounce._SETTLE + 0.05)
next_call = bounce._on_timer()
check("K8 once the slider is still, the chest keys are made again exactly once",
      next_call is None and bounce.STATS["chest_rebuilds"] == rebuilds + 1 and chest_hash(hero) != chest_before,
      bounce.STATS["chest_rebuilds"] - rebuilds)
settled = chest_hash(hero)
bounce.set_strength(hero, 1.5)
check("K9 ... the same keys a direct Strength 1.5 gives", chest_hash(hero) == settled)
bounce.DEFER = None
check("K10 the other dancer was never touched", layer_hash(twin) == twin_hash)

# ============================================================== L: legs on the floor (MOTION-V1)
ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
frames = list(range(scene.frame_start, scene.frame_end + 1))
standing = min(foot_heights(hero, [1]))
ok, text = invariants.press("kyoushvi.make_bounce")
lowest = min(foot_heights(hero, frames))
check("L1 IK legs: the feet stay on the floor during the dips (DEF-foot at most 2 mm lower)",
      ok and lowest >= standing - SINK_LIMIT, "%.2f mm" % ((lowest - standing) * 1000))


def fk_legs(rig, animate=False):
    """Legs in FK as a library pose leaves them (keyed once), knees a little bent; animate=True moves them."""
    for side in ("L", "R"):
        parent = rig.pose.bones["thigh_parent." + side]
        parent["IK_FK"] = 1.0
        parent.keyframe_insert('["IK_FK"]', frame=1)
        thigh, shin = rig.pose.bones["thigh_fk." + side], rig.pose.bones["shin_fk." + side]
        thigh.rotation_quaternion = (math.cos(0.1), math.sin(0.1), 0.0, 0.0)
        shin.rotation_quaternion = (math.cos(-0.15), math.sin(-0.15), 0.0, 0.0)
        thigh.keyframe_insert("rotation_quaternion", frame=1)
        shin.keyframe_insert("rotation_quaternion", frame=1)
        if animate:
            thigh.rotation_quaternion = (math.cos(0.3), math.sin(0.3), 0.0, 0.0)
            thigh.keyframe_insert("rotation_quaternion", frame=60)


def switch_values(rig, side):
    path = walk.switch_path(rig, "thigh_parent." + side)
    return [round(walk.value_at(rig, path, 0, f), 6) for f in range(1, 181)]


# Without the fix: the same FK legs, the dance made with the leg step left out, show how far the feet sink
ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
fk_legs(hero)
standing_fk = min(foot_heights(hero, [1]))
original_plan = bounce.leg_plan
bounce.leg_plan = lambda rig, start, end: []
ok, text = invariants.press("kyoushvi.make_bounce")
bounce.leg_plan = original_plan
sunk = standing_fk - min(foot_heights(hero, frames))
check("L2 (control) FK legs left as they are would sink with the dips", ok and sunk > 0.005,
      "%.1f mm" % (sunk * 1000))

def leg_points(rig, frames, danced=True):
    """{frame: {side: (knee, ankle, thigh length, shin length)}} in the world, with the dance layer on or off."""
    strip = bounce.bounce_strip(rig)
    was = strip.mute if strip is not None else None
    if strip is not None:
        strip.mute = not danced
    out = {}
    for frame in frames:
        scene.frame_set(frame)
        row = {}
        for side in ("L", "R"):
            hip = rig.matrix_world @ rig.pose.bones["DEF-thigh." + side].head
            knee = rig.matrix_world @ rig.pose.bones["DEF-shin." + side].head
            ankle = rig.matrix_world @ rig.pose.bones["DEF-foot." + side].head
            row[side] = (knee, ankle, (knee - hip).length, (ankle - knee).length, hip)
        out[frame] = row
    if strip is not None:
        strip.mute = was
    return out


def compare(rig, frames):
    """(worst foot slip in m, worst turn of the knee's bend plane in degrees, worst bone length change in m) of the
    danced legs against the same frames without the dance. The knee may move forward as the hips dip; its bend plane
    turning means it swings sideways (the IK switch turned Elyms' 90 degrees)."""
    still, moving = leg_points(rig, frames, danced=False), leg_points(rig, frames, danced=True)
    slip = knee = length = 0.0
    for frame in frames:
        for side in ("L", "R"):
            k0, a0, t0, s0, h0 = still[frame][side]
            k1, a1, t1, s1, h1 = moving[frame][side]
            slip = max(slip, (a1 - a0).length)
            n0, n1 = (k0 - h0).cross(a0 - k0), (k1 - h1).cross(a1 - k1)
            if n0.length > 1e-6 and n1.length > 1e-6:
                knee = max(knee, math.degrees(n0.angle(n1)))
            length = max(length, abs(t1 - t0), abs(s1 - s0))
    return slip, knee, length


ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
fk_legs(hero)
switches_before = {side: switch_values(hero, side) for side in ("L", "R")}
action_before = keyops.fingerprint(hero)
ok, text = invariants.press("kyoushvi.make_bounce")
slip, knee, length = compare(hero, frames)
check("L3 static FK legs stay FK and in their pose: the feet stay put on every frame (within 2 mm)",
      ok and "legs stay FK" in text and slip < SINK_LIMIT, "%.2f mm; %s" % (slip * 1000, text[-160:]))
check("L4 ... the bones keep their length (0.5 mm) and the knees bend the same way (plane within 15 degrees)",
      length < 0.0005 and knee < 15.0, "length %.3f mm, knee plane %.1f deg" % (length * 1000, knee))
check("L5 the legs stay FK on every frame of the dance",
      {side: switch_values(hero, side) for side in ("L", "R")} == switches_before)
ok, text = invariants.press("kyoushvi.clear_bounce")
check("L6 Clear Dance: the legs' IK/FK, the pose and every key are as before",
      ok and {side: switch_values(hero, side) for side in ("L", "R")} == switches_before
      and keyops.fingerprint(hero) == action_before, text)

ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
fk_legs(hero, animate=True)
ok, text = invariants.press("kyoushvi.make_bounce")
slip, knee, length = compare(hero, frames)
check("L7 legs animated in FK during the dance: the dance is made and the feet follow their own animation (2 mm)",
      ok and slip < SINK_LIMIT and length < 0.0005, "%.2f mm, length %.3f mm; %s" % (slip * 1000, length * 1000, text[-120:]))

# ============================================================== N: the knees too (B-27, Kyoushvi 21 Nov 2026)
# Elyms sat on the floor in FK, knees up and open; Make Dance switched her legs to IK, which kept her feet but swung
# her knees 36-45 cm sideways (her rig's IK knee bends sideways) and shrank the legs.
def sitting_legs(rig):
    """FK legs as when sitting: thighs raised, knees bent hard and turned outwards, keyed once."""
    from mathutils import Quaternion
    for side, sign in (("L", 1.0), ("R", -1.0)):
        parent = rig.pose.bones["thigh_parent." + side]
        parent["IK_FK"] = 1.0
        parent.keyframe_insert('["IK_FK"]', frame=1)
        thigh, shin = rig.pose.bones["thigh_fk." + side], rig.pose.bones["shin_fk." + side]
        thigh.rotation_mode = shin.rotation_mode = "QUATERNION"
        thigh.rotation_quaternion = Quaternion((0, 1, 0), sign * math.radians(35)) @ Quaternion((1, 0, 0), math.radians(70))
        shin.rotation_quaternion = Quaternion((1, 0, 0), math.radians(-100))
        thigh.keyframe_insert("rotation_quaternion", frame=1)
        shin.keyframe_insert("rotation_quaternion", frame=1)


ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
sitting_legs(hero)
before = leg_points(hero, [1])[1]
fingerprint = keyops.fingerprint(hero)
ok, text = invariants.press("kyoushvi.make_bounce")
slip, knee, length = compare(hero, frames)
check("N1 sitting FK legs (knees up and open): the feet stay put on every frame (2 mm), legs FK",
      ok and slip < SINK_LIMIT and "legs stay FK" in text, "%.2f mm; %s" % (slip * 1000, text[-120:]))
check("N2 ... the bones keep their length and the knees do not swing sideways (plane within 15 degrees)",
      length < 0.0005 and knee < 15.0, "length %.3f mm, knee plane %.1f deg" % (length * 1000, knee))
scene.ky_bounce_strength = 2.0
slip2, knee2, length2 = compare(hero, frames)
check("N3 Strength 2 (twice the dips) reuses the leg turns made at Strength 1 (the slider stays quick): the feet "
      "stay within 3 mm (Elyms: 1.1 mm)", slip2 < 0.003 and length2 < 0.0005, "%.2f mm" % (slip2 * 1000))
ok, text = invariants.press("kyoushvi.clear_bounce")
after = leg_points(hero, [1])[1]
back = max((after[s][0] - before[s][0]).length for s in ("L", "R"))
check("N4 Clear Dance gives the sitting legs and every key back", ok and back < 1e-5
      and keyops.fingerprint(hero) == fingerprint, "%.4f mm" % (back * 1000))

# ============================================================== M: older files
ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
ok, text = invariants.press("kyoushvi.make_bounce")
record = json.loads(hero[bounce._TAG])
del record["strength"]                    # a dance made before S1-31 kept no Strength of its own
hero[bounce._TAG] = json.dumps(record)
strip = bounce.bounce_strip(hero)
curve = strip.fcurves.find("influence")
for point in curve.keyframe_points if curve is not None else []:
    point.co.y = 0.3
if curve is None:
    strip.influence = 0.3
rig_settings.remove(hero, "bounce_strength")
old = WORK / "old_dance.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(old), copy=True, check_existing=False)
ctx = invariants.open_file(old)
check("M1 an older dance opens with its own Strength, read from its layer (influence 0.3 = Strength 0.6)",
      abs(rig_settings.values(ctx.hero).get("bounce_strength", -1) - 0.6) < 1e-6,
      rig_settings.values(ctx.hero).get("bounce_strength"))

failed = [name for name, ok in RESULTS if not ok]
print("S1-31 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: %s" % failed[0])
