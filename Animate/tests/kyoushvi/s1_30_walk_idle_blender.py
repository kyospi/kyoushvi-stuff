# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-30: Walk and Idle own only their keys, count time in seconds, keep IK/FK and the root (ROADMAP-10).

Audit MOTION-01, -03, -07, -V1, -V3, RELIABILITY-02, -04, -V3, UX-02. Runs on the invariants harness's synthetic
characters (a real Rigify rig from the human metarig, face and hand sliders, a second character), built in a
temporary folder. Every check measures what Blender shows: curve hashes, world matrices of DEF bones, steps and
breaths per minute in seconds. Spec: docs/kyoushvi/specs/S1-30.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/s1_30_walk_idle_blender.py
"""
import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

import bpy  # noqa: E402
from mathutils import Quaternion, Vector  # noqa: E402

from qa import invariants, metrics  # noqa: E402

RESULTS = []
WORK = Path(tempfile.mkdtemp(prefix="s1_30_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import (anti_stiff, keyops, migrate, rig_settings, walk_generator as walk)  # noqa: E402

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)
invariants.build_characters(WORK)


def sliders(path):
    return '["kyf_' in path or '["kyh_' in path


def fingerprint(rig, test=None):
    return keyops.fingerprint(rig, paths=test)


def modes(rig):
    return {bone.name: bone.rotation_mode for bone in rig.pose.bones}


def switch(rig, name):
    return walk.switch_path(rig, name)


def value_at(rig, path, frame, index=0):
    return walk.value_at(rig, path, index, frame)


def world(rig, bone_name, frame, where="head"):
    scene = bpy.context.scene
    scene.frame_set(int(math.floor(frame)), subframe=frame - math.floor(frame))
    bone = rig.pose.bones[bone_name]
    return rig.matrix_world @ (bone.head if where == "head" else bone.tail)


def press(idname):
    ok, text = invariants.press(idname)
    return ok, text


def open_clean(fps):
    ctx = invariants.open_file(invariants.base_file(WORK, fps, seeded=False))
    ctx.scene.ky_chest_bounce = False      # the chest spring is another lane's (chest_bounce); measured elsewhere
    return ctx


def open_seeded(fps):
    ctx = invariants.open_file(invariants.base_file(WORK, fps))
    ctx.scene.ky_chest_bounce = False
    return ctx


# ============================================================== A: Walk owns only its keys (MOTION-01, -07)
ctx = open_seeded(30)
hero, scene = ctx.hero, ctx.scene
walked = keyops.transform_matcher([hero.pose.bones[n] for n in ("torso", "head", "foot_ik.L", "hand_fk.L")])
before = {"all": fingerprint(hero), "sliders": fingerprint(hero, sliders), "modes": modes(hero),
          "fingers": fingerprint(hero, keyops.transform_matcher([b for b in hero.pose.bones
                                                                   if b.name.startswith("f_index")])),
          "torso": [tuple(p.co) for p in keyops.find_fcurve(hero, 'pose.bones["torso"].location', 2).keyframe_points],
          "ik_fk": {n: hero.pose.bones[n]["IK_FK"] for n in walk.ARM_SWITCHES + walk.LEG_SWITCHES}}
scene.ky_walk_cycles = 2
scene.frame_set(31)
ok, text = press("kyoushvi.make_walk_cycle")
start, end = hero[walk._TAG_START], hero[walk._TAG_END]
check("A1 Make Walk finishes: 2 cycles of Cycle Length seconds from frame 31",
      ok and start == 31 and abs((end - start) / ctx.fps - 2 * scene.ky_walk_cycle) <= 1.0 / ctx.fps,
      (start, end, text))
check("A2 face and hand slider keys are bit-identical after Make (MOTION-01)",
      fingerprint(hero, sliders) == before["sliders"])
check("A3 controls the walk does not move keep their keys (fingers)",
      fingerprint(hero, keyops.transform_matcher([b for b in hero.pose.bones if b.name.startswith("f_index")]))
      == before["fingers"])
torso_now = [tuple(p.co) for p in keyops.find_fcurve(hero, 'pose.bones["torso"].location', 2).keyframe_points]
outside = [co for co in before["torso"] if not start - 1 <= co[0] <= end + 1]
check("A4 the user's torso keys outside the walk's frames stay (MOTION-07)",
      all(any(abs(co[0] - k[0]) < 1e-3 and abs(co[1] - k[1]) < 1e-6 for k in torso_now) for co in outside), outside)
inside = [co for co in before["torso"] if start <= co[0] <= end]
check("A5 a user key inside the walk is set aside while the walk is there (it comes back on Clear)",
      inside and not any(any(abs(co[0] - k[0]) < 1e-3 and abs(co[1] - k[1]) < 1e-6 for k in torso_now)
                         for co in inside) and any(o.displaced for o in keyops.owned(hero, "walk")), inside)
check("A6 rotation modes are unchanged after Make (Euler chest, shoulders and heels keyed in their own mode)",
      modes(hero) == before["modes"], [n for n, m in modes(hero).items() if before["modes"][n] != m][:5])
scene.ky_walk_stride *= 1.2
scene.frame_set(31)
ok, text = press("kyoushvi.make_walk_cycle")
check("A7 Update: sliders still bit-identical, modes unchanged", ok and fingerprint(hero, sliders) == before["sliders"]
      and modes(hero) == before["modes"], text)
ok, text = press("kyoushvi.clear_walk")
check("A8 Clear: every curve of the rig is bit-identical to before Make (user keys back)",
      ok and fingerprint(hero) == before["all"], text)
check("A9 Clear: IK/FK switches, rotation modes and the record are as before",
      {n: hero.pose.bones[n]["IK_FK"] for n in walk.ARM_SWITCHES + walk.LEG_SWITCHES} == before["ik_fk"]
      and modes(hero) == before["modes"] and walk._RECORD not in hero and walk._TAG_START not in hero)

# ============================================================== B: Idle is a layer (RELIABILITY-02, UX-02)
ctx = open_seeded(30)
hero, scene = ctx.hero, ctx.scene
scene.frame_start, scene.frame_end = 105, 250     # the audit's case: a walk on 1-104, a head key at 200
action_before = fingerprint(hero)
blend_before = hero.animation_data.action_blend_type
chest_world = []
for frame in range(105, 251, 5):
    chest_world.append(world(hero, "DEF-spine.003", frame).z)
ok, text = press("kyoushvi.make_idle")
strip = anti_stiff.idle_strip(hero)
check("B1 Make Idle writes nothing into the rig's own action (all its curves bit-identical)",
      ok and fingerprint(hero) == action_before, text)
check("B2 the idle is its own Combine layer on top of which the rig's action plays",
      strip is not None and strip.blend_type == "COMBINE" and hero.animation_data.action_blend_type == "COMBINE"
      and strip.action is not None and strip.action is not hero.animation_data.action)
moved = max(abs(world(hero, "DEF-spine.003", frame).z - z) for frame, z in zip(range(105, 251, 5), chest_world))
check("B3 the idle is seen: the chest rises and falls on top of the user's animation", moved > 1e-4,
      "%.2f mm" % (moved * 1000))
scene.ky_idle_intensity = 2.0
ok, text = press("kyoushvi.make_idle")
check("B4 Update Idle: the rig's own action is still bit-identical, one idle track",
      ok and fingerprint(hero) == action_before
      and len([t for t in hero.animation_data.nla_tracks if t.name == anti_stiff.TRACK]) == 1, text)
ok, text = press("kyoushvi.clear_idle")
check("B5 Clear Idle: the walk keys on 1-104 and the head key at 200 are untouched (whole action bit-identical)",
      ok and fingerprint(hero) == action_before, text)
check("B6 Clear Idle removes the layer and gives the rig its blend back",
      anti_stiff.idle_strip(hero) is None and hero.animation_data.action_blend_type == blend_before
      and not anti_stiff.has_idle(hero))
back = max(abs(world(hero, "DEF-spine.003", frame).z - z) for frame, z in zip(range(105, 251, 5), chest_world))
check("B7 after Clear the body moves exactly as before the idle", back < 1e-6, "%.4f mm" % (back * 1000))

# ============================================================== C: time in seconds (MOTION-03, RELIABILITY-04)
rates = {}
for fps in (24, 30, 60):
    numbers = invariants.measure_walk(open_clean(fps))
    breaths = invariants.measure_idle(open_clean(fps))
    rates[fps] = (numbers.get("steps_per_minute", 0.0), breaths.get("breaths_per_minute", 0.0))
    check("C1 Casual walk at %d fps: 105-115 steps per minute" % fps, 105.0 <= rates[fps][0] <= 115.0,
          numbers.get("error") or "%.1f steps/min" % rates[fps][0])
    check("C2 Idle at %d fps: 12-18 breaths per minute" % fps, 12.0 <= rates[fps][1] <= 18.0,
          breaths.get("error") or "%.1f/min" % rates[fps][1])
for index, what in ((0, "steps"), (1, "breaths")):
    values = [rates[fps][index] for fps in (24, 30, 60)]
    check("C3 the same %s per minute at 24, 30 and 60 fps (within 2 %%)" % what,
          min(values) > 0 and max(values) / min(values) - 1.0 <= 0.02, [round(v, 2) for v in values])
for fps in (24, 30, 60):
    ctx = open_clean(fps)
    hero, scene = ctx.hero, ctx.scene
    chain = [hero.pose.bones[n] for n in ("hair.001", "hair.002")]
    path = chain[1].path_from_id("rotation_quaternion")
    keyops.write(hero, None, path, 1, [10.0, 40.0], [0.0, 0.2])
    frames = anti_stiff.delay_frames(scene)
    anti_stiff.overlap_selected(hero, chain, frames)
    shifted = keyops.find_fcurve(hero, path, 1).keyframe_points[0].co.x - 10.0
    check("C4 Overlap Delay at %d fps: the child lags %.3f s, within half a frame of %.3f s" % (
          fps, shifted / fps, scene.ky_overlap_delay),
          abs(shifted / fps - scene.ky_overlap_delay) <= 0.5 / fps + 1e-6 and shifted == round(shifted), shifted)

# ============================================================== D: IK/FK (MOTION-V1, RELIABILITY-V3)
ctx = open_clean(30)
hero, scene = ctx.hero, ctx.scene
hand = hero.pose.bones["hand_ik.L"]
keyops.write(hero, None, hand.path_from_id("location"), 0, [10.0], [0.1])     # an IK hand pose at frame 10
keyops.write(hero, None, hand.path_from_id("location"), 2, [10.0], [0.05])
scene.frame_set(10)
hand_before = hero.pose.bones["DEF-hand.L"].matrix.copy()
scene.ky_walk_cycles = 2
scene.frame_set(60)
ok, text = press("kyoushvi.make_walk_cycle")
start, end = hero[walk._TAG_START], hero[walk._TAG_END]
scene.frame_set(10)
gap = (hero.pose.bones["DEF-hand.L"].matrix - hand_before)
check("D1 the IK arm posed at frame 10 is exactly where it was (RELIABILITY-V3)",
      ok and max(abs(v) for row in gap for v in row) < 1e-5, text)
arm = switch(hero, "upper_arm_parent.L")
check("D2 arms: IK on frames 1-58, FK inside the walk, IK again after it",
      all(value_at(hero, arm, f) == 0.0 for f in range(1, start - 1))
      and all(value_at(hero, arm, f) == 1.0 for f in range(start, end + 1))
      and value_at(hero, arm, end + 2) == 0.0, (start, end))
ok, text = press("kyoushvi.clear_walk")
check("D3 Clear: no IK/FK key is left and the arms are IK again",
      ok and keyops.find_fcurve(hero, arm) is None and hero.pose.bones["upper_arm_parent.L"]["IK_FK"] == 0.0, text)

ctx = open_clean(30)
hero, scene = ctx.hero, ctx.scene
legs = {name: switch(hero, name) for name in walk.LEG_SWITCHES}
for name in legs:                    # a library pose leaves the legs in FK, keyed once (keyframe_insert, as it does)
    hero.pose.bones[name]["IK_FK"] = 1.0
    hero.pose.bones[name].keyframe_insert('["IK_FK"]', frame=1)


def switch_state(rig, path):
    """The keys of a switch (frame, value, interpolation) and its value on every frame. A lone key's handles are
    left out: Blender recomputes them whenever a neighbour comes and goes, and they do not change the value."""
    curve = keyops.find_fcurve(rig, path)
    keys = [(round(p.co.x, 3), round(p.co.y, 6), p.interpolation) for p in curve.keyframe_points] if curve else None
    return keys, [round(value_at(rig, path, f), 6) for f in range(1, 131)]


legs_before = {name: switch_state(hero, path) for name, path in legs.items()}
scene.ky_walk_cycles = 2
scene.frame_set(50)
ok, text = press("kyoushvi.make_walk_cycle")
start, end = hero[walk._TAG_START], hero[walk._TAG_END]
left = legs["thigh_parent.L"]
check("D4 FK legs are held in IK for the walk, FK before it (frames 1-48 unchanged)",
      ok and all(value_at(hero, left, f) == 1.0 for f in range(1, start - 1))
      and all(value_at(hero, left, f) == 0.0 for f in range(start, end + 1)) and "Legs held in IK" in text, text)
ys = [world(hero, "DEF-foot.L", f).y for f in range(start, end + 1)]
check("D5 ... and the legs walk: the foot travels back and forth (MOTION-V1)", max(ys) - min(ys) > 0.2,
      "%.3f m" % (max(ys) - min(ys)))
ok, text = press("kyoushvi.clear_walk")
check("D6 Clear: the legs' IK/FK keys and their value on every frame are as before",
      ok and all(switch_state(hero, path) == legs_before[name] for name, path in legs.items()), text)

# ============================================================== E: the root (MOTION-V3)
TURN = math.radians(19.0)


def turn_root(rig):
    root = rig.pose.bones["root"]
    rest = root.bone.matrix_local.to_quaternion()
    root.rotation_quaternion = rest.inverted() @ Quaternion((0.0, 0.0, 1.0), TURN) @ rest
    bpy.context.view_layer.update()
    return root.matrix_basis.copy()


def same(a, b, eps=1e-6):
    return max(abs(x - y) for row_a, row_b in zip(a, b) for x, y in zip(row_a, row_b)) < eps


ctx = open_clean(30)
hero, scene = ctx.hero, ctx.scene
basis = turn_root(hero)
root_mode = hero.pose.bones["root"].rotation_mode
scene.ky_walk_mode = "IN_PLACE"
scene.ky_walk_cycles = 2
results = []
for step, idname in (("Make", "kyoushvi.make_walk_cycle"), ("Update", "kyoushvi.make_walk_cycle"),
                     ("Clear", "kyoushvi.clear_walk")):
    if step == "Update":
        scene.ky_walk_stride *= 1.1
    scene.frame_set(1)
    ok, text = press(idname)
    scene.frame_set(20)
    results.append((step, ok, same(hero.pose.bones["root"].matrix_basis, basis),
                    not any('"root"' in c.data_path for c in keyops.fcurves(hero))))
check("E1 In Place: a root turned 19 degrees stays unchanged through Make, Update and Clear (no root keys)",
      all(ok and kept and no_keys for _step, ok, kept, no_keys in results)
      and hero.pose.bones["root"].rotation_mode == root_mode, results)


def skate_of(rig, start, end):
    frames = metrics.subframes(start, end, 0.25)
    times = [(f - start) / 30.0 for f in frames]
    read = metrics.bone_point(rig, "DEF-foot.L", "head")
    points = metrics.sample(bpy.context.scene, frames, read)
    return metrics.foot_skate(points, times).worst


skates = {}
for turned in (False, True):
    ctx = open_clean(30)
    hero, scene = ctx.hero, ctx.scene
    invariants._hide_meshes(ctx)
    basis = turn_root(hero) if turned else hero.pose.bones["root"].matrix_basis.copy()
    scene.ky_walk_mode = "FORWARD"
    scene.ky_walk_cycles = 3
    scene.frame_set(1)
    ok, text = press("kyoushvi.make_walk_cycle")
    start, end = hero[walk._TAG_START], hero[walk._TAG_END]
    skates[turned] = skate_of(hero, start, end)
    if not turned:
        continue
    travel = world(hero, "root", end) - world(hero, "root", start)
    facing = Quaternion((0.0, 0.0, 1.0), TURN) @ Vector((0.0, -1.0, 0.0))
    check("E2 Forward: the character travels the way its turned root faces",
          ok and travel.length > 0.5 and math.degrees(travel.angle(facing)) < 1.0,
          "%.2f degrees off, %.2f m" % (math.degrees(travel.angle(facing)), travel.length))
    cycle = json.loads(hero[walk._RECORD])["cycle_seconds"] * 30.0
    worst = 0.0
    for index in range(3):
        begin = start + index * cycle
        # Q-01: from its heel strike the foot stands flat for about 0.3 of a cycle, then the heel lifts and the
        # foot peels off its toes (the control moves); before Q-01 it stood still for half a cycle.
        planted = [world(hero, "foot_ik.L", begin + cycle / 4 * k / 20.0) for k in range(21)]
        worst = max(worst, max((p - planted[0]).length for p in planted))
    check("E3 Forward with the turned root: the planted foot control stays put (under 1 mm) until its heel lifts",
          worst < 0.001, "%.3f mm" % (worst * 1000))
    ok, text = press("kyoushvi.clear_walk")
    scene.frame_set(20)
    check("E4 Clear: the root's turn and place are back, with no root keys left",
          ok and same(hero.pose.bones["root"].matrix_basis, basis)
          and not any('"root"' in c.data_path for c in keyops.fcurves(hero)), text)
check("E5 turning the root adds no foot drift (DEF-foot skate within 1 mm of the unturned walk)",
      abs(skates[True] - skates[False]) < 0.001, "%.2f vs %.2f mm" % (skates[True] * 1000, skates[False] * 1000))

# ============================================================== G: older files
ctx = open_clean(30)
hero, twin, scene = ctx.hero, ctx.twin, ctx.scene
scene.ky_walk_style = "HAPPY"
for key in ("walk_cycle", "idle_breath", "overlap_delay"):
    rig_settings.remove(hero, key)       # the picked character shows the panel's own (old) values
for key, value in (("walk_cycle", 39), ("idle_breath", 90), ("walk_style", "CASUAL")):
    rig_settings.set(twin, key, value)   # the other character's own values, in frames as an older Animate kept them
# The panel's values as an older Animate saved them: whole frames. Nothing may read them through the properties
# before the file is saved (Blender drops a stored value whose type no longer matches when it is read).
system = scene.bl_system_properties_get()
system["ky_walk_cycle"], system["ky_idle_breath"], system["ky_overlap_delay"] = 20, 150, 4
old = WORK / "old_settings.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(old), copy=True, check_existing=False)
ctx = invariants.open_file(old)
scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
from setup_wizard.kyoushvi import activity  # noqa: E402
check("G1 an old Cycle Length of 20 frames with Happy chosen opens as the Happy walk's time in seconds",
      abs(scene.ky_walk_cycle - walk.STYLES["HAPPY"]["cycle"]) < 1e-5, scene.ky_walk_cycle)
check("G2 an old Breath Length of 150 frames opens as 5 s; an old Delay of 4 frames as 4/30 s",
      abs(scene.ky_idle_breath - 5.0) < 1e-5 and abs(scene.ky_overlap_delay - 4 / 30.0) < 1e-5,
      (scene.ky_idle_breath, scene.ky_overlap_delay))
check("G2 ... and Activity says so in one line",
      any("in seconds" in line["text"] for line in activity.history()), [h["text"][:120] for h in activity.history()])
stored = rig_settings.values(twin)
check("G3 the other character's own old values are seconds too (39 frames = 1.3 s, Breath 90 = 4 s)",
      abs(stored.get("walk_cycle", 0) - 1.3) < 1e-5 and abs(stored.get("idle_breath", 0) - 4.0) < 1e-5, stored)
again = migrate.upgrade()
check("G4 the upgrade is idempotent: opening again changes nothing",
      not any(again["counts"].get(name) for name in walk._STEPS + anti_stiff._STEPS), again["counts"])

# A walk made before S1-30: tagged bones, keys written by keyframe_insert, IK/FK noted on the rig
ctx = open_seeded(30)
hero, scene = ctx.hero, ctx.scene
sliders_before = fingerprint(hero, sliders)
torso = hero.pose.bones["torso"]
torso_curve = keyops.find_fcurve(hero, torso.path_from_id("location"), 2)
outside = [tuple(p.co) for p in torso_curve.keyframe_points if not 31 - 1e-3 <= p.co.x <= 70 + 1e-3]
for frame, z in ((31, 0.01), (45, -0.02), (70, 0.0)):
    torso.location.z = z
    torso.keyframe_insert("location", index=2, frame=frame)
torso["ky_walk"] = True
arm = hero.pose.bones["upper_arm_parent.L"]
arm["IK_FK"] = 1.0
arm.keyframe_insert('["IK_FK"]', frame=31)
hero[walk._TAG_START], hero[walk._TAG_END] = 31, 70
hero[walk._TAG_SWITCH] = json.dumps({"upper_arm_parent.L": 0.0})
ok, text = press("kyoushvi.clear_walk")
now = [tuple(p.co) for p in keyops.find_fcurve(hero, torso.path_from_id("location"), 2).keyframe_points]
check("G5 Clear of an older walk removes its keys in its frames only; the rest of the torso curve stays",
      ok and not any(31 - 1e-3 <= co[0] <= 70 + 1e-3 for co in now)
      and all(any(abs(co[0] - k[0]) < 1e-3 and abs(co[1] - k[1]) < 1e-6 for k in now) for co in outside), text)
check("G6 ... never touches slider keys, and its tags and IK/FK note are gone",
      fingerprint(hero, sliders) == sliders_before and "ky_walk" not in torso and walk._TAG_START not in hero
      and walk._TAG_SWITCH not in hero and walk._RECORD not in hero)

# ============================================================== H: what the panel says
ctx = open_clean(30)
check("H1 Cycle Length is shown with its frames and pace at this frame rate",
      walk.cycle_note(ctx.scene).startswith("1.08 s") and "steps/min" in walk.cycle_note(ctx.scene),
      walk.cycle_note(ctx.scene))
check("H2 Breath Length is shown with its frames and breaths a minute", "breaths/min" in
      anti_stiff.breath_note(ctx.scene), anti_stiff.breath_note(ctx.scene))

failed = [name for name, ok in RESULTS if not ok]
print("S1-30 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: %s" % failed[0])
