# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-06 wiring (D-5): the buttons that bake every frame keep only the keys the motion needs unless the Scene option
Every-frame keys is on (ROADMAP-10 Q-06, spec docs/kyoushvi/specs/Q-06.md, handoff L-thin-handoff.md).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/q_06_wiring_blender.py

The synthetic characters of tools/kyoushvi/qa/invariants.py, seeded like a user's file (keys of the user on every
control, also on the hair, before, inside and after a bake), at 30 fps (D-6). Every scenario runs twice on a freshly
opened copy of the same file: with Every-frame keys on (the "before": the bake as made, as before the wiring) and with
it off (the default). Numbers are measured from outside the thinner with tools/kyoushvi/qa/q_06_thin.py (FCurve.evaluate
at every whole frame and every eighth of a frame between, key counts, keyops.fingerprint).

    W1 Make Spring (hair and clothes): option on = a key on every frame of each curve the default thins; off = only
       keys taken away, within 0.3 deg of the dense bake everywhere, kept keys on whole frames, the layer covers the
       same frames; Clear Spring gives back the rig exactly as before Make Spring. Since Q-12 the spring is the NLA
       layer "Animate Spring" over the hair's own keys: W1 and W3 read its curves, and the angle is measured on what
       shows (the layer combined with the hair's own keys), not on the layer's values alone
    W2 Make Ragdoll: the same, location within 0.5 mm (held controls keep their two keys); Clear Ragdoll gives back the
       rig exactly
    W3 Copy Motion with hair & cloth baked again (the job, one step per tick): option off = the copy keys thinned within
       0.3 deg / 0.5 mm of the dense copy, the hair & cloth baked again on that body thinned too (how far it strays
       from the dense copy's hair is a new simulation: reported), the status line says "fewer keys" and "fewer hair &
       cloth keys" while it thins; Esc there puts the character back exactly; no scratch action left
    W4 the option: off by default, not animatable, drawn in More of Hair & cloth, Ragdoll and Poses & library
"""
import importlib.util
import os
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler

ROOT = Path(__file__).resolve().parents[2]
METRIC = ROOT / "tools" / "kyoushvi" / "qa" / "q_06_thin.py"

# ROADMAP-10 Q-06 / D-5 (numbers of the roadmap, not keyops constants)
DEG = 0.3       # largest angle a thinned rotation may stray from the bake
MM = 0.5        # largest distance a thinned location may stray, millimetres
FPS = 30        # D-6 default rate
OPTION = "ky_keys_every_frame"

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, (" - %s" % (detail,)) if detail != "" else ""), flush=True)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


metric = load("q_06_thin", METRIC)
metric.use_checkout(ROOT)
invariants = metric.invariants
WORK = Path(os.environ.get("Q06_WORK") or tempfile.mkdtemp(prefix="q06_wiring_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
invariants.enable_addon()
from setup_wizard.kyoushvi import (animate_sections, copy_motion, jobs, keyops, ragdoll,  # noqa: E402
                                   sway_spring)

BASE = invariants.base_file(WORK, FPS)
COPY, SPRING = copy_motion.FEATURE, sway_spring.FEATURE


def press(idname):
    ok, text = invariants.press(idname)
    if not ok:
        raise RuntimeError(text)
    return text


def rotation_mode(rig, path):
    bone = keyops.split_bone_path(path)[0]
    return rig.pose.bones[bone].rotation_mode if bone in rig.pose.bones else "XYZ"


def deviation(rig, dense, thin):
    """(largest angle in degrees, largest distance in mm) between two captures of the same groups: whole frames and
    every eighth of a frame between them."""
    degrees = millimetres = 0.0
    for path, samplings in dense.items():
        for before, after in zip(samplings, thin[path]):
            if path.endswith("rotation_quaternion"):
                degrees = max(degrees, float(metric.angle_deg(before, after).max()))
            elif path.endswith("rotation_euler"):
                degrees = max(degrees, float(metric.euler_angle_deg(before, after, rotation_mode(rig, path)).max()))
            elif path.endswith("location"):
                millimetres = max(millimetres, float(np.linalg.norm(before - after, axis=0).max()) * 1000.0)
    return degrees, millimetres


def transforms(groups):
    return {path: curves for path, curves in groups.items()
            if path.endswith(("rotation_quaternion", "rotation_euler", "location"))}


def owned_frames(rig, feature):
    """{(data_path, index): (key frames inside the frames `feature` owns there, first, last, ledger count)} of its
    location / rotation curves."""
    found = {}
    for row in keyops.owned(rig, feature):
        if not row.data_path.endswith(("rotation_quaternion", "rotation_euler", "location")):
            continue
        curve = keyops.find_fcurve(rig, row.data_path, row.index)
        frames = metric.key_frames(curve).astype(np.float64) if curve is not None else np.empty(0)
        inside = frames[(frames >= row.first - 0.01) & (frames <= row.last + 0.01)]
        found[(row.data_path, row.index)] = (inside, row.first, row.last, row.count)
    return found


def layer_groups(rig):
    """{data_path: [FCurve by array index]} of the spring layer's curves (Q-12: the spring keys live in the action of
    the NLA track sway_spring.LAYER_TRACK, not in the rig's own action)."""
    track = sway_spring.layer_track(rig)
    strip = track.strips[0] if track is not None and len(track.strips) else None
    found = {}
    if strip is not None and strip.action is not None:
        for layer in strip.action.layers:
            for action_strip in layer.strips:
                bag = action_strip.channelbag(strip.action_slot)
                for curve in (bag.fcurves if bag is not None else ()):
                    found.setdefault(curve.data_path, {})[curve.array_index] = curve
    return transforms({path: [by_index[index] for index in sorted(by_index)] for path, by_index in found.items()})


def layer_print(rig):
    """(every spring-layer curve with its keys' fingerprint, the rig's NLA track names): Esc and Clear must leave
    the layer exactly as it was (the rig's own action is keyops.fingerprint's)."""
    curves = tuple((path, curve.array_index, keyops.curve_fingerprint(curve))
                   for path, group in sorted(layer_groups(rig).items()) for curve in group)
    animation = rig.animation_data
    return curves, tuple(track.name for track in (animation.nla_tracks if animation is not None else ()))


def layer_span(rig):
    """(first, last) frame the spring layer's parts cover (its record)."""
    parts = sway_spring.layer_parts(rig)
    return min(first for first, _last in parts.values()), max(last for _first, last in parts.values())


def layer_frames(rig, groups):
    """owned_frames() for the layer: {(data_path, index): (key frames inside the layer's frames, first, last, None)}."""
    start, end = layer_span(rig)
    found = {}
    for path, curves in groups.items():
        for curve in curves:
            frames = metric.key_frames(curve).astype(np.float64)
            found[(path, curve.array_index)] = (frames[(frames >= start - 0.01) & (frames <= end + 0.01)], start, end,
                                                None)
    return found


def _hamilton(first, second):
    """Quaternion product first ⊗ second of columns (4, n)."""
    w1, x1, y1, z1 = first
    w2, x2, y2, z2 = second
    return np.array([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


def _unit(columns):
    length = np.linalg.norm(columns, axis=0)
    length[length == 0.0] = 1.0
    return columns / length


def _euler_columns(columns, mode):
    return np.array([tuple(Euler(columns[:, number], mode).to_quaternion()) for number in range(columns.shape[1])]).T


def shown_capture(rig, groups, start, end):
    """What shows of each layered rotation at every whole frame and eighth of a frame, as quaternion columns keyed by
    the bone's rotation_quaternion path: the layer ⊗ the hair's own keys (NLA Combine), or the layer alone on a bone
    without rotation keys."""
    whole, between = metric.positions(start, end)
    shown = {}
    for path, curves in groups.items():
        if not path.endswith(("rotation_quaternion", "rotation_euler")):
            continue
        own = [keyops.find_fcurve(rig, path, index) for index in range(len(curves))]
        keyed = all(curve is not None and len(curve.keyframe_points) for curve in own)
        name = path.rsplit(".", 1)[0] + ".rotation_quaternion"
        samples = []
        for frames in (whole, between):
            layer = metric.sample(curves, frames)
            base = metric.sample(own, frames) if keyed else None
            if path.endswith("rotation_quaternion"):
                samples.append(_hamilton(_unit(layer), _unit(base)) if keyed else layer)
            else:
                mode = rotation_mode(rig, path)
                samples.append(_euler_columns(layer + base if keyed else layer, mode))
        shown[name] = tuple(samples)
    return shown


def compare_frames(dense, thin):
    """(curves the thinning took keys from, those whose dense bake has a key on every frame of its window, every
    thinned curve keeps a subset of the dense frames, the ledger windows are the same)."""
    thinned = [key for key in dense if key in thin and len(thin[key][0]) < len(dense[key][0])]
    every = [key for key in thinned
             if len(dense[key][0]) == round(dense[key][2] - dense[key][1]) + 1
             and np.array_equal(dense[key][0], np.arange(dense[key][1], dense[key][2] + 1))]
    subset = all(np.isin(thin[key][0], dense[key][0]).all() for key in dense if key in thin)
    same_ledger = {key: value[1:] for key, value in dense.items()} == {key: value[1:] for key, value in thin.items()}
    return thinned, every, subset, same_ledger


def run_feature(make, clear, feature, every, setup=None, layered=False):
    """Open the base file, set the option, (setup), Make; returns facts measured on the result, then Clear.
    layered: the feature writes the spring layer (Q-12), not keys of the rig's own action."""
    ctx = invariants.open_file(BASE)
    scene, hero = ctx.scene, ctx.hero
    scene.frame_current = 1
    if setup is not None:
        setup(ctx)
    setattr(scene, OPTION, every)
    before = keyops.fingerprint(hero)
    layer_before = layer_print(hero)
    said = press(make)
    if layered:
        groups = layer_groups(hero)
        start, end = layer_span(hero)
        capture, owned = shown_capture(hero, groups, start, end), layer_frames(hero, groups)
    else:
        groups = transforms(metric.owned_groups(hero, feature))
        rows = keyops.owned(hero, feature)
        start, end = min(row.first for row in rows), max(row.last for row in rows)
        capture, owned = metric.capture(groups, start, end), owned_frames(hero, feature)
    facts = {"text": said, "keys": metric.key_count(groups), "start": start, "end": end, "capture": capture,
             "owned": owned, "frame_facts": metric.frame_facts(groups, start, end), "actions": metric.action_names()}
    press(clear)
    facts["cleared_exactly"] = keyops.fingerprint(hero) == before and layer_print(hero) == layer_before
    facts["rig"] = hero
    return facts


def judge(tag, dense, thin):
    thinned, every, subset, same_ledger = compare_frames(dense["owned"], thin["owned"])
    check("%s, Every-frame keys on: each curve the default thins has a key on every frame of the bake, as before the "
          "wiring (%d of %d curves, frames %d-%d)" % (tag, len(thinned), len(dense["owned"]), dense["start"],
                                                     dense["end"]),
          thinned and len(every) == len(thinned), ([key for key in thinned if key not in every][:3], dense["text"]))
    check("%s, option off: only keys taken away (a subset of the dense frames), the ledger owns the same frames "
          "(thinned keys are holes)" % tag, subset and same_ledger, (subset, same_ledger))
    degrees, millimetres = deviation(thin["rig"], dense["capture"], thin["capture"])
    print("INFO %s: %d -> %d keys (%.2fx), %.5f deg, %.4f mm" % (tag, dense["keys"], thin["keys"],
                                                               dense["keys"] / max(thin["keys"], 1), degrees,
                                                               millimetres), flush=True)
    check("%s, option off (default): fewer keys than one per frame" % tag,
          (thin["start"], thin["end"]) == (dense["start"], dense["end"]) and 0 < thin["keys"] < dense["keys"],
          (dense["keys"], thin["keys"]))
    check("%s, option off: within %g deg and %g mm of the dense bake at every frame and eighth of a frame"
          % (tag, DEG, MM), degrees < DEG and millimetres < MM, (degrees, millimetres))
    check("%s, option off: channels share their frames, kept keys on whole frames" % tag,
          thin["frame_facts"] == (0, 0), thin["frame_facts"])
    check("%s: Clear gives back the rig exactly as before Make, with and without thinning" % tag,
          dense["cleared_exactly"] and thin["cleared_exactly"])
    check("%s: thinning leaves no scratch action behind" % tag, thin["actions"] == dense["actions"],
          sorted(thin["actions"] ^ dense["actions"]))


# ---------------------------------------------------------------- W1 Make Spring
def walk(ctx):
    press("kyoushvi.make_walk_cycle")
    ctx.scene.frame_current = 1
    ctx.scene.ky_motion_target = "BOTH"


judge("W1 Make Spring",
      run_feature("kyoushvi.bake_spring", "kyoushvi.clear_spring", sway_spring.FEATURE, True, walk, layered=True),
      run_feature("kyoushvi.bake_spring", "kyoushvi.clear_spring", sway_spring.FEATURE, False, walk, layered=True))


# ---------------------------------------------------------------- W2 Make Ragdoll
def ragdoll_frames(ctx):
    ctx.scene.ky_ragdoll_length = 24
    ctx.scene.frame_current = 60


judge("W2 Make Ragdoll",
      run_feature("kyoushvi.make_ragdoll", "kyoushvi.clear_ragdoll", ragdoll.FEATURE, True, ragdoll_frames),
      run_feature("kyoushvi.make_ragdoll", "kyoushvi.clear_ragdoll", ragdoll.FEATURE, False, ragdoll_frames))


# ---------------------------------------------------------------- W3 Copy Motion with hair & cloth again
def copy_run(every, stop_at=""):
    ctx = invariants.open_file(BASE)
    scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
    setattr(scene, OPTION, every)
    scene.ky_motion_target = "BOTH"
    scene.frame_current = 1
    jobs.run_sync(sway_spring.make_spring_job(bpy.context, hero, "BOTH", record=True))   # hair to bake again
    before = keyops.fingerprint(hero), layer_print(hero)
    actions = metric.action_names()
    job = copy_motion.copy_job(bpy.context, twin, hero, scene.frame_start, scene.frame_end, hair=True)
    runner = jobs.begin(job, undo=False, log=False)
    texts, stopped = set(), False
    while runner.running:
        runner.tick(0.0)          # one step per tick
        texts.add(runner.text)
        if stop_at and runner.text == stop_at and runner.running:
            runner.cancel("Esc")
            stopped = True
    facts = {"state": runner.state, "texts": texts, "stopped": stopped, "rig": hero,
             "restored": (keyops.fingerprint(hero), layer_print(hero)) == before,
             "no_scratch": metric.action_names() == actions}
    start, end = scene.frame_start, scene.frame_end
    groups = transforms(metric.owned_groups(hero, copy_motion.FEATURE))
    facts[COPY] = {"keys": metric.key_count(groups), "capture": metric.capture(groups, start, end),
                   "frame_facts": metric.frame_facts(groups, start, end)}
    groups = layer_groups(hero)   # Q-12: the hair & cloth baked again is the spring layer
    facts[SPRING] = {"keys": metric.key_count(groups), "capture": shown_capture(hero, groups, start, end),
                     "frame_facts": metric.frame_facts(groups, start, end)}
    return facts


dense = copy_run(True)
thin = copy_run(False)
check("W3 Copy Motion with hair, Every-frame keys on: the job finishes without a thinning step",
      dense["state"] == jobs.FINISHED and not {"fewer keys", "fewer hair & cloth keys"} & dense["texts"],
      sorted(dense["texts"])[:8])
check("W3 Copy Motion, option off: the status says it thins the copy keys and then the hair & cloth keys",
      thin["state"] == jobs.FINISHED and {"fewer keys", "fewer hair & cloth keys"} <= thin["texts"],
      sorted(thin["texts"])[:8])
degrees, millimetres = deviation(thin["rig"], dense[COPY]["capture"], thin[COPY]["capture"])
print("INFO W3 copy keys: %d -> %d keys, %.5f deg, %.4f mm" % (dense[COPY]["keys"], thin[COPY]["keys"], degrees,
                                                             millimetres), flush=True)
check("W3 Copy Motion, option off: fewer copy keys, within %g deg and %g mm of the dense copy" % (DEG, MM),
      0 < thin[COPY]["keys"] < dense[COPY]["keys"] and degrees < DEG and millimetres < MM,
      (dense[COPY]["keys"], thin[COPY]["keys"], degrees, millimetres))
# The hair is baked again on the body as it now plays (thinned, within 0.3 deg), so its swing is a new simulation:
# how far it strays from the dense copy's hair is reported, not judged (the thinning itself is judged in W1 and in
# q_06_thin_blender.py, where the same simulation is thinned).
degrees, _millimetres = deviation(thin["rig"], dense[SPRING]["capture"], thin[SPRING]["capture"])
print("INFO W3 hair & cloth baked again on the thinned body: %d -> %d keys, %.5f deg from the dense copy's hair "
      "(reported, not judged)" % (dense[SPRING]["keys"], thin[SPRING]["keys"], degrees), flush=True)
check("W3 Copy Motion, option off: fewer hair & cloth keys baked again",
      0 < thin[SPRING]["keys"] < dense[SPRING]["keys"], (dense[SPRING]["keys"], thin[SPRING]["keys"]))
for feature, label in ((COPY, "copy keys"), (SPRING, "hair & cloth keys baked again")):
    check("W3 Copy Motion, option off: %s share their frames, on whole frames" % label,
          thin[feature]["frame_facts"] == (0, 0), thin[feature]["frame_facts"])
for stop_at in ("fewer keys", "fewer hair & cloth keys"):
    stopped = copy_run(False, stop_at)
    check("W3 Esc while Copy Motion shows '%s': the character is back exactly, no scratch action" % stop_at,
          stopped["stopped"] and stopped["state"] == jobs.CANCELLED and stopped["restored"] and stopped["no_scratch"],
          (stopped["stopped"], stopped["state"], stopped["restored"], stopped["no_scratch"]))


# ---------------------------------------------------------------- W4 the option itself
class Layout:
    """Records the properties a section draws, with every More fold open."""

    def __init__(self, props):
        self.props = props

    def prop(self, _data, name, **_kwargs):
        self.props.append(name)

    def panel(self, _idname, **_kwargs):
        return Layout(self.props), Layout(self.props)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: Layout(self.props)


ctx = invariants.open_file(BASE)
definition = bpy.types.Scene.bl_rna.properties[OPTION]
check("W4 Every-frame keys is off by default and cannot be keyframed",
      getattr(ctx.scene, OPTION) is False and definition.default is False and not definition.is_animatable,
      (getattr(ctx.scene, OPTION), definition.default, definition.is_animatable))
drawn = {}
for section, draw in (("Hair & cloth", animate_sections.draw_hair), ("Ragdoll", animate_sections.draw_ragdoll),
                      ("Poses & library", animate_sections.draw_library)):
    props = []
    draw(Layout(props), bpy.context)
    drawn[section] = OPTION in props
# U-02 / UX-05: each ky_* property has exactly one home (Hair & cloth > More; still governs Spring, Copy & Ragdoll).
check("W4 the option has one home: More of Hair & cloth (U-02 / UX-05)",
      drawn == {"Hair & cloth": True, "Ragdoll": False, "Poses & library": False}, drawn)

failed = [name for name, ok in RESULTS if not ok]
print("Q-06 wiring: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
