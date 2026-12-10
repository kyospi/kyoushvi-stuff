# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-17 relaxed hands, real fist: on a real Rigify rig (generated from the human metarig) given a skinned hand mesh
(tools/kyoushvi/qa/q_17_hands.build_test_hand), measured on that mesh by the Q-17 measuring tool, which does not
use the add-on's own measuring code.

Spec: docs/kyoushvi/specs/Q-17.md. Row Q-17 (ROADMAP-10.md), finding SECONDARY-15 (AUDIT-10.json).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_17_hands_blender.py

Then the eight harness characters (E:/Keshii/Dev/test-runs, read-only): the ROADMAP outcome on each one's own hand
mesh after a fresh Make. R17_SKIP_HARNESS=1 = the synthetic rig only.
"""
import importlib.util
import json
import os
import statistics
import sys
import time
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RESULTS = []

# ROADMAP-10 Q-17 / SECONDARY-15 (verify): "tips 1 cm or less from the palm, 0 finger intersections"; "Relaxed
# default (Fist 0.2-0.3, pinky curled most)"; "Spread reduced by 0.3 x Fist".
ROADMAP_TIP_CM = 1.0
ROADMAP_RELAXED_FIST = (0.2, 0.3)
ROADMAP_SPREAD_PER_FIST = 0.3


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


addon_utils.enable("rigify", default_set=True, handle_error=reraise)
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import hand_sliders as hs, keyops  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

qa = _load("q_17_hands", ROOT / "tools" / "kyoushvi" / "qa" / "q_17_hands.py")
reference = _load("q_17_reference", ROOT / "tests" / "kyoushvi" / "q_17_reference.py")

scene = bpy.context.scene
layer = bpy.context.view_layer
bpy.ops.object.armature_human_metarig_add()
metarig = bpy.context.active_object
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.pose.rigify_generate()
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o is not metarig
           and "f_index.01_master.L" in o.pose.bones)
metarig.hide_set(True)
rig["gacha_game"] = "WUTHERING_WAVES"
scene.ky_character = rig
layer.objects.active = rig
hand_mesh = qa.build_test_hand(bpy, rig)
hands = {s: qa.HandMesh(rig, s, [hand_mesh]) for s in qa.SIDES}
check("the test hand has a palm and a pad on every finger, both sides",
      all(h.usable() and h.pad["thumb"] for h in hands.values()),
      {s: {k: len(v) for k, v in h.tris.items()} for s, h in hands.items()})


def put(**values):
    for prop in hs.all_props():
        home = hs.home_of(rig, prop)
        if prop in home:
            home[prop] = 0.0
    for name, value in values.items():
        hs.home_of(rig, name)[name] = value
    rig.update_tag()
    layer.update()


def pose_now():
    layer.update()
    return {b.name: b.matrix.copy() for b in rig.pose.bones}


def same_pose(a, b, tolerance=1e-5):
    return max(max(abs(x - y) for ra, rb in zip(a[n], b[n]) for x, y in zip(ra, rb)) for n in a) < tolerance


def drivers_now():
    return {(d.data_path, d.array_index): (d.driver.type, d.driver.expression) for d in rig.animation_data.drivers}


def state():
    return {s: (hands[s].skinned(), qa.tip_directions(rig, s)) for s in qa.SIDES}


drivers_before, pose_before = drivers_now(), pose_now()
times = []
for _run in range(3):   # main's Make (the frozen writer), for the before/after time
    started = time.perf_counter()
    reference.set_up(rig)
    times.append(time.perf_counter() - started)
    hs.remove(rig)
print("METRIC make_seconds_before median %.2f of %s" % (statistics.median(times), [round(t, 2) for t in times]),
      flush=True)
times = []
for _run in range(3):
    if hs.is_set_up(rig):
        hs.remove(rig)
    started = time.perf_counter()
    result = bpy.ops.kyoushvi.hands_set_up()
    times.append(time.perf_counter() - started)
print("METRIC make_seconds median %.2f of %s" % (statistics.median(times), [round(t, 2) for t in times]), flush=True)
fit = hs.fit_of(rig)
check("Make Hand Sliders fits each fist to the hand mesh (both hands)",
      result == {"FINISHED"} and fit.get("mesh") == {"L": True, "R": True}
      and all(f in fit["scale"].get(s, {}) for s in qa.SIDES for f in qa.CLOSING), fit)
check("making them changes nothing on screen", same_pose(pose_before, pose_now()))

put()
rest = state()
rest_pairs = {s: qa.crossing_pairs(hands[s], rest[s][0]) for s in qa.SIDES}
put(kyh_fist_L=1.0, kyh_fist_R=1.0)
fist = state()
gaps, crossings, thumbs, sinks = {}, {}, {}, {}
for side in qa.SIDES:
    points = fist[side][0]
    palm = hands[side].tree(points, ["contact"])
    gaps[side] = {f: round(qa.nearest(palm, points, hands[side].pad[f]) * 100.0, 2) for f in qa.CLOSING}
    sinks[side] = qa.into_palm(hands[side], points, rest[side][0])
    pairs = qa.crossing_pairs(hands[side], points)
    crossings[side] = {"%s-%s" % k: len(v - rest_pairs[side][k]) for k, v in pairs.items() if v - rest_pairs[side][k]}
    on = hands[side].tree(points, ["index", "middle"])
    thumbs[side] = round(qa.nearest(on, points, hands[side].pad["thumb"]) * 100.0, 2)
check("Fist 1: every fingertip 1 cm or less from the palm (ROADMAP Q-17), both hands",
      all(g <= ROADMAP_TIP_CM for s in gaps for g in gaps[s].values()), gaps)
check("Fist 1: no fingertip goes into the palm (its tip segment crosses no palm triangle)",
      not any(v for s in sinks for v in sinks[s].values()), sinks)
check("Fist 1: 0 finger-finger intersections, thumb included (ROADMAP Q-17)",
      not any(crossings.values()), crossings)
check("Fist 1: the thumb's pad rests on the closed index and middle fingers (1 cm or less; not in them: the "
      "crossing check counts the thumb)", all(g <= ROADMAP_TIP_CM for g in thumbs.values()), thumbs)
# Settling (27 Nov 2026): the finished fist is checked as its outcome is measured; the thumb turns on its own axis
fit = hs.fit_of(rig)
faults = fit.get("faults", {})
check("the fit records the finished fist as settled: 0 crossings, 0 into the palm, fingertips and thumb in reach",
      set(faults) == set(qa.SIDES) and all(f == {"crossings": 0, "into": 0, "far_mm": 0.0, "thumb_mm": 0.0}
                                           for f in faults.values()), faults)


def twist_driver(side):
    """(axis, expression) of the thumb knuckle's driver on the axis that is neither its bend nor its swing."""
    knuckle = hs._drv("thumb", 1, side)
    bend = hs._driver_of(rig, hs._drv("thumb", 2, side)).array_index
    axes = {c.array_index: c.driver.expression for c in rig.animation_data.drivers
            if c.data_path == 'pose.bones["%s"].rotation_euler' % knuckle}
    swing = 2 if bend == 0 else 0
    return {axis: text for axis, text in axes.items() if axis not in (bend, swing)}


twists = fit.get("thumb_twist", {})
check("the thumb turns on its own axis as it closes, by the twist the fit recorded (a driver only when it turns)",
      set(twists) == set(qa.SIDES) and all(bool(twist_driver(s)) == bool(twists[s]) for s in qa.SIDES),
      {s: (twists.get(s), twist_driver(s)) for s in qa.SIDES})

# Relax Hands: a relaxed default instead of every slider at 0
put()
bpy.ops.kyoushvi.hands_relax()
layer.update()
values = {p: round(hs.home_of(rig, p)[p], 3) for p in hs.all_props()}
relaxed = state()
curl = {s: qa.curls(rest[s][1], relaxed[s][1]) for s in qa.SIDES}
check("Relax Hands: Fist 0.2-0.3 on each hand (ROADMAP Q-17)",
      all(ROADMAP_RELAXED_FIST[0] <= values[hs.prop_name("fist", s)] <= ROADMAP_RELAXED_FIST[1] for s in qa.SIDES),
      values)
check("Relax Hands: the pinky is curled most and the index least (evaluated, both hands)",
      all(max(qa.CLOSING, key=curl[s].get) == "pinky" and min(qa.CLOSING, key=curl[s].get) == "index"
          for s in qa.SIDES), {s: {f: round(v, 1) for f, v in c.items()} for s, c in curl.items()})
relaxed_pairs = {s: qa.crossing_pairs(hands[s], relaxed[s][0]) for s in qa.SIDES}
check("Relax Hands: 0 finger-finger intersections",
      not any(v - rest_pairs[s][k] for s in qa.SIDES for k, v in relaxed_pairs[s].items()))
check("Relax Hands sets values only: no key is added", not any('["kyh_' in c.data_path for c in action_fcurves(rig)))


def spread_turn(side, finger):
    """The knuckle's evaluated turn on its spread axis (the axis that is not Rigify's bend axis)."""
    bones = rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
    bend = hs._driver_of(rig, hs._drv(finger, 2, side)).array_index
    return bones[hs._drv(finger, 1, side)].rotation_euler[2 if bend == 0 else 0]


put(kyh_spread_L=1.0, kyh_spread_R=1.0)
open_turn = {s: {f: spread_turn(s, f) for f in ("index", "ring", "pinky")} for s in qa.SIDES}
put(kyh_fist_L=1.0, kyh_fist_R=1.0)
fist_turn = {s: {f: spread_turn(s, f) for f in ("index", "ring", "pinky")} for s in qa.SIDES}
ratio = {s: {f: round(fist_turn[s][f] / open_turn[s][f], 3) for f in open_turn[s]} for s in qa.SIDES}
check("Spread 0, Fist 1: each knuckle turns -0.3 x its Spread-1 angle, so the fist closes together (ROADMAP Q-17)",
      all(abs(r + ROADMAP_SPREAD_PER_FIST) < 0.01 for s in ratio for r in ratio[s].values()), ratio)
put(kyh_spread_L=1.0, kyh_fist_L=1.0, kyh_index_L=-1.0)
check("... a finger opened by its own slider (Fist 1 + Index -1) keeps its full spread",
      abs(spread_turn("L", "index") - open_turn["L"]["index"]) < 1e-5,
      (round(spread_turn("L", "index"), 4), round(open_turn["L"]["index"], 4)))
put()

# The relaxed hand for Walk and Idle: keys through the caller's own Writer (Clear takes them out), or a layer
frames = [1, 25]
writer = keyops.Writer(rig, "q17_test")
queued = hs.queue_relaxed(rig, writer, frames)
writer.commit()
keyed = {c.data_path: [round(k.co[1], 4) for k in c.keyframe_points] for c in action_fcurves(rig)
         if '["kyh_' in c.data_path}
wanted = {hs.slider_path(rig, p): [round(v, 4)] * len(frames)
          for s in qa.SIDES for p, v in hs.relaxed_values(rig, s).items()}
check("queue_relaxed keys the relaxed values through the caller's Writer, on each hand's bone",
      queued == len(wanted) * len(frames) and keyed == wanted, (queued, list(keyed)[:2]))
keyops.clear_owned(rig, "q17_test")
check("... and the caller's Clear takes those keys out again",
      not any('["kyh_' in c.data_path and len(c.keyframe_points) for c in action_fcurves(rig)))
layer_action = bpy.data.actions.new("Q17 layer")
slot = layer_action.slots.new(id_type="OBJECT", name=rig.name)
bag = layer_action.layers.new("Idle").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
written = hs.write_relaxed(rig, bag, frames)
in_bag = {c.data_path: [round(k.co[1], 4) for k in c.keyframe_points] for c in bag.fcurves}
check("write_relaxed writes the relaxed values into a layer's channelbag", written == len(wanted) * len(frames)
      and in_bag == wanted, (written, len(in_bag)))
bpy.data.actions.remove(layer_action)

# Old files: sliders made by main (a frozen copy of its writer) keep their drivers and look until Update
hs.remove(rig)
check("Clear after the fitted Make gives back Rigify's drivers exactly", drivers_now() == drivers_before)
reference.set_up(rig)
old_drivers = drivers_now()
put(kyh_fist_L=0.6, kyh_index_R=-0.4)
scene.frame_set(1)
hs.key_all(rig, 1)
old_values = {p: hs.home_of(rig, p)[p] for p in hs.all_props()}
old_keys = sorted((c.data_path, tuple(tuple(k.co) for k in c.keyframe_points)) for c in action_fcurves(rig)
                  if '["kyh_' in c.data_path)
check("a file made before Q-17 is up to date for F2.10 (no red Update), the fit is offered, its drivers stay",
      hs.is_set_up(rig) and not hs.needs_update(rig) and hs.refit_available(rig) and drivers_now() == old_drivers,
      (hs.needs_update(rig), hs.refit_available(rig)))


class _Log:
    """A stand-in layout that records the buttons drawn."""

    def __init__(self):
        self.ops = []

    def operator(self, idname, text="", icon="NONE", **_kw):
        self.ops.append((idname, text))


offer = _Log()
drawn = hs.draw_fit_offer(offer, rig)
check("... the Hands section can draw a plain Fit button for it (Make again)",
      drawn and [op[0] for op in offer.ops] == ["kyoushvi.hands_set_up"], offer.ops)


class _Panel:
    """A stand-in layout for a whole section: records every button on any sub-layout; folds stay closed."""

    def __init__(self, log=None):
        self.log = log if log is not None else []

    def operator(self, idname, text="", **_kw):
        self.log.append((idname, text))
        return type("Props", (), {})()

    def panel(self, *_args, **_kw):
        return _Panel(self.log), None

    def __getattr__(self, _name):
        return lambda *a, **k: _Panel(self.log)


from setup_wizard.kyoushvi import animate_sections, character  # noqa: E402

section = _Panel()
current = character.current(bpy.context)   # the Hands section draws for the current character only
animate_sections.draw_hands(section, bpy.context)
# U-07 (1 Dec 2026): the Hands section offers the refit through the one "Upgrade this file" button (setup_chores)
check("... and the Hands section (animate_sections.draw_hands) draws it, once, as a plain button",
      current == rig and section.log.count(("kyoushvi.upgrade_file", "Upgrade this file")) == 1
      and not any(text.startswith("Update") for _idname, text in section.log), section.log)
hs.set_up(rig)
new_keys = sorted((c.data_path, tuple(tuple(k.co) for k in c.keyframe_points)) for c in action_fcurves(rig)
                  if '["kyh_' in c.data_path)
check("Update (Make again) fits it and keeps the slider values and keys bit-identical; no Fit button after",
      not hs.refit_available(rig) and {p: hs.home_of(rig, p)[p] for p in hs.all_props()} == old_values
      and new_keys == old_keys and not hs.draw_fit_offer(_Log(), rig), json.dumps(hs.fit_of(rig))[:200])
hs.remove(rig)
check("Clear after Update gives back Rigify's drivers and the pose exactly",
      drivers_now() == drivers_before and same_pose(pose_before, pose_now())
      and not any('["kyh_' in c.data_path for c in action_fcurves(rig)))

# Make is a job since Q-17 (5-15 s on the harness characters): Esc at any step gives the rig back as it was


def driver_vars():
    return {(d.data_path, d.array_index): sorted((v.name, v.targets[0].data_path) for v in d.driver.variables)
            for d in rig.animation_data.drivers}


def stop_after(count):
    """Run Make's steps `count` times, then stop it as Esc does (the generator is closed at its yield)."""
    steps = hs.make_steps(rig)
    for _step in range(count):
        next(steps)
    steps.close()


bare_vars = driver_vars()
stop_after(60)
check("Esc during a first Make leaves no sliders: Rigify's drivers, the pose and no slider properties",
      drivers_now() == drivers_before and driver_vars() == bare_vars and not hs.is_set_up(rig)
      and same_pose(pose_before, pose_now()) and not any(p in hs.home_of(rig, p) for p in hs.all_props()))
hs.set_up(rig)
put(kyh_fist_L=0.4, kyh_spread_R=0.3)
made = (drivers_now(), driver_vars(), json.dumps(hs.fit_of(rig), sort_keys=True), pose_now())
stop_after(120)
check("Esc during Update gives back the sliders exactly as they were (drivers, their variables, the fit, the pose)",
      (drivers_now(), driver_vars(), json.dumps(hs.fit_of(rig), sort_keys=True)) == made[:3]
      and same_pose(made[3], pose_now()) and abs(hs.home_of(rig, "kyh_fist_L")["kyh_fist_L"] - 0.4) < 1e-9)
hs.remove(rig)
steps, count, longest = hs.make_steps(rig), 0, 0.0
last = time.perf_counter()
try:
    while True:
        next(steps)
        now = time.perf_counter()
        count, longest, last = count + 1, max(longest, now - last), now
except StopIteration:
    longest = max(longest, time.perf_counter() - last)
print("METRIC make_steps %d longest %.3f s" % (count, longest), flush=True)
check("Make runs as job steps, none longer than 2 s (Phase 1: no block over 2 s without progress)",
      count > 10 and longest < 2.0 and hs.is_set_up(rig), (count, round(longest, 3)))
hs.remove(rig)

# Settling crossing fingers: the index made to turn into the middle finger at a fist is turned back until no two
# fingers cross (_fan_fit, run by Make on the finished sliders)
found = hs.hand_fingers(rig)
skins = {s: k for s, k in hs.hand_skins(rig, [hand_mesh]).items() if k.usable()}
put()
modelled = {s: k.modelled() for s, k in skins.items()}
signs = {}
pushed = {s: {"take": ROADMAP_SPREAD_PER_FIST, "fan": {"index": 0.3}} for s in skins}   # 17 deg into the middle
hs._drain(hs._set_up(rig, found, {}, with_thumb=False, converge=pushed, signs=signs))


def four_crossings():
    put(kyh_fist_L=1.0, kyh_fist_R=1.0)
    out = {}
    for side in qa.SIDES:
        pairs = qa.crossing_pairs(hands[side], hands[side].skinned())
        out[side] = sum(len(v - rest_pairs[side][k]) for k, v in pairs.items() if "thumb" not in k)
    put()
    return out


crossed = four_crossings()
fans = hs._drain(hs._fan_fit(rig, skins, modelled, signs))
hs._undo_rig(rig)
settled = {s: {"take": ROADMAP_SPREAD_PER_FIST, "fan": {f: pushed[s]["fan"].get(f, 0.0) + fans.get(s, {}).get(f, 0.0)
                                                         for f in qa.CLOSING}} for s in skins}
hs._drain(hs._set_up(rig, found, {}, with_thumb=False, converge=settled, signs=signs))
after = four_crossings()
check("fingers that cross at Fist 1 are turned apart at the knuckle until none cross (settling)",
      all(crossed[s] > 0 for s in qa.SIDES) and not any(after.values()), (crossed, after, fans))
hs.remove(rig)
check("... and Clear gives back Rigify's drivers exactly", drivers_now() == drivers_before)

# A rig without a hand mesh (the invariant Hero, F2.10's test rig) gets the table, as before
bpy.data.objects.remove(hand_mesh)
layer.update()
result = bpy.ops.kyoushvi.hands_set_up()
fit = hs.fit_of(rig)
check("without a hand mesh the sliders are made from the table (no fit), and the relaxed hand still curls the "
      "pinky most", result == {"FINISHED"} and fit.get("mesh") == {"L": False, "R": False} and not fit.get("scale")
      and max(qa.CLOSING, key=lambda f: hs.relaxed_values(rig, "L")[hs.prop_name(f, "L")]) == "pinky", fit)
hs.remove(rig)

# The eight harness characters (read-only, nothing is saved; R17_SKIP_HARNESS=1 = the synthetic rig only): the
# ROADMAP Q-17 outcome on each character's own hand mesh, measured by the tool after a fresh Make.
if os.environ.get("R17_SKIP_HARNESS") != "1":
    rows = {}
    for name, relative in qa.FILES.items():
        path = qa.HARNESS / relative
        if not path.exists():
            rows[name] = None
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        addon_utils.enable("rigify", default_set=True, handle_error=reraise)
        addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
        from setup_wizard.kyoushvi import hand_sliders as hs   # noqa: E402 (the add-on after the file is opened)
        character = qa._find_rig(bpy)
        if character is None:
            rows[name] = None
            continue
        if hs.is_set_up(character):
            hs.remove(character)
        rows[name] = qa.measure_rig(bpy, hs, character, name)
        sides = rows[name]["sides"]
        print("METRIC harness %s make %.2f s (%s steps, longest %.2f s) %s" % (
            name, rows[name]["make_seconds"], rows[name].get("make_steps"), rows[name].get(
                "make_longest_step_seconds", 0.0), json.dumps({s: {
                    "tip_cm": max(d["fist_tip_distance_cm"].values()), "into": sum(d["fist_tip_into_palm"].values()),
                    "crossings": d["fist_crossings"], "thumb_cm": d["fist_thumb_distance_cm"],
                    "thumb_facing_deg": d["fist_thumb_facing_deg"], "relaxed_crossings": d["relaxed_crossings"]}
                    for s, d in sides.items() if d.get("usable")})), flush=True)
    found_all = {n: r is not None and all(r["sides"][s].get("usable") for s in qa.SIDES) for n, r in rows.items()}
    check("harness: all 8 characters open with a Rigify hand rig and a usable hand mesh on both sides",
          len(rows) == 8 and all(found_all.values()), found_all)
    measured = {n: r["sides"] for n, r in rows.items() if found_all[n]}
    tips = {n: {s: max(d["fist_tip_distance_cm"].values()) for s, d in sd.items()} for n, sd in measured.items()}
    check("harness, Fist 1: every fingertip 1 cm or less from the palm on all 8 characters (ROADMAP Q-17)",
          all(g <= ROADMAP_TIP_CM for t in tips.values() for g in t.values()), tips)
    into = {n: {s: sum(d["fist_tip_into_palm"].values()) for s, d in sd.items()} for n, sd in measured.items()}
    check("harness, Fist 1: no fingertip goes into the palm on all 8 characters",
          not any(v for t in into.values() for v in t.values()), into)
    crossed = {n: {s: d["fist_crossings"] for s, d in sd.items() if d["fist_crossings"]} for n, sd in measured.items()}
    check("harness, Fist 1: 0 finger-finger intersections, thumb included, on all 8 characters (ROADMAP Q-17)",
          not any(crossed.values()), crossed)
    thumbs = {n: {s: d["fist_thumb_distance_cm"] for s, d in sd.items()} for n, sd in measured.items()}
    check("harness, Fist 1: the thumb's pad 1 cm or less from the closed index and middle on all 8 characters "
          "(its own target)", all(g is not None and g <= ROADMAP_TIP_CM for t in thumbs.values() for g in t.values()),
          thumbs)

failed = [name for name, ok in RESULTS if not ok]
print("Q-17 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
