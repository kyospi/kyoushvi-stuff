# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R6: Dance Side (X) and Up-down (Y), keyable over time (Kyoushvi 21 Nov 2026: "kapan harus ada gerakan ke
kanan/kiri, kapan hanya memantul atas bawah saja").

Runs on the invariants harness's synthetic Rigify character in a temporary folder. Measures the torso control's
movement in the rig's space with the dance layer on (sideways = rig X, up-down = rig Z).
Spec: docs/kyoushvi/specs/R6-dance-xy.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/r6_dance_xy_blender.py
"""
import hashlib
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

import bpy  # noqa: E402

from qa import invariants  # noqa: E402

RESULTS = []
WORK = Path(tempfile.mkdtemp(prefix="r6_xy_"))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import bounce, keyops, results  # noqa: E402

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)
invariants.build_characters(WORK)


def open_clean():
    ctx = invariants.open_file(invariants.base_file(WORK, 30, seeded=False))
    scene = ctx.scene
    scene.ky_bounce_follow = False
    scene.ky_bounce_bpm = 120.0
    scene.ky_bounce_style = "GROOVE"
    scene.ky_chest_bounce = True
    invariants._hide_meshes(ctx)
    return ctx


def layer_hash(rig):
    strip = bounce.bounce_strip(rig)
    digest = hashlib.sha1()
    for layer in strip.action.layers:
        for action_strip in layer.strips:
            for bag in action_strip.channelbags:
                for curve in sorted(bag.fcurves, key=lambda c: (c.data_path, c.array_index)):
                    digest.update(keyops.curve_fingerprint(curve).encode())
    return digest.hexdigest()


def torso_track(rig, frames):
    """{frame: torso head in rig space} with the dance on."""
    scene = bpy.context.scene
    out = {}
    for frame in frames:
        scene.frame_set(frame)
        out[frame] = rig.pose.bones["torso"].head.copy()
    return out


def spread(track, frames, axis):
    values = [track[f][axis] for f in frames]
    return max(values) - min(values)


def key_axis(rig, prop, frame, value):
    owner = bounce.axes_owner(rig)
    owner[prop] = value
    owner.keyframe_insert('["%s"]' % prop, frame=frame)


ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
frames = list(range(scene.frame_start, scene.frame_end + 1))
early, late = list(range(5, 55)), list(range(70, 171))

# ---------------------------------------------------------------- A: made as before, the controls appear
check("A0 before Make Dance the character has no Side / Up-down yet (the panel says to make it first)",
      not bounce.has_axes(hero))
ok, text = invariants.press("kyoushvi.make_bounce")
reference = torso_track(hero, frames)
plain_hash = layer_hash(hero)
check("A1 Make Dance adds Side (X) and Up-down (Y) to the character, both 1",
      ok and bounce.has_axes(hero) and bounce.axes_at(hero, 10) == (1.0, 1.0), bounce.axes_at(hero, 10))
check("A2 the dance at X = Y = 1 moves both ways (sideways and up-down)",
      spread(reference, late, 0) > 0.005 and spread(reference, late, 2) > 0.005,
      (round(spread(reference, late, 0) * 1000, 1), round(spread(reference, late, 2) * 1000, 1)))
check("A3 nothing changed: the panel does not ask for Update", not results.changed(scene, hero, results.DANCE))
ok, text = invariants.press("kyoushvi.make_bounce")
check("A4 making it again with X = Y = 1 gives the same layer", layer_hash(hero) == plain_hash)

# ---------------------------------------------------------------- B: side only until frame 59, then up-down only
key_axis(hero, "ky_dance_x", 59, 1.0)
key_axis(hero, "ky_dance_x", 60, 0.0)
check("B1 keying Side (X) asks for Update Dance", results.changed(scene, hero, results.DANCE))
ok, text = invariants.press("kyoushvi.make_bounce")
check("B2 Update Dance: done, and the panel is up to date", ok and not results.changed(scene, hero, results.DANCE),
      text[-120:])
track = torso_track(hero, frames)
check("B3 from frame 60 on (Side 0) the body does not move sideways (under 0.1 mm)",
      spread(track, late, 0) < 0.0001, "%.3f mm" % (spread(track, late, 0) * 1000))
up_down = max(abs(track[f][2] - reference[f][2]) for f in late)
check("B4 ... and bounces up and down exactly as before (under 0.1 mm)", up_down < 0.0001, "%.3f mm" % (up_down * 1000))
before = max((track[f] - reference[f]).length for f in early)
check("B5 before frame 55 the dance is the same as with Side 1 (under 0.1 mm)", before < 0.0001,
      "%.3f mm" % (before * 1000))
ok, text = invariants.press("kyoushvi.clear_bounce")
curve = keyops.find_fcurve(hero, bounce.axis_path(hero, "ky_dance_x"), 0)
check("B6 Clear Dance keeps the Side / Up-down keys (they are yours)", ok and curve is not None
      and len(curve.keyframe_points) == 2)

# ---------------------------------------------------------------- C: up-down off, sideways kept
ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
ok, text = invariants.press("kyoushvi.make_bounce")
reference = torso_track(hero, frames)
bounce.axes_owner(hero)["ky_dance_y"] = 0.0
check("C1 changing Up-down (Y) without keys asks for Update too", results.changed(scene, hero, results.DANCE))
ok, text = invariants.press("kyoushvi.make_bounce")
track = torso_track(hero, frames)
check("C2 Up-down 0: no bounce up and down (under 0.1 mm)", spread(track, late, 2) < 0.0001,
      "%.3f mm" % (spread(track, late, 2) * 1000))
side = max(abs(track[f][0] - reference[f][0]) for f in late)
check("C3 ... and the same sideways sway as before (under 0.1 mm)", side < 0.0001, "%.3f mm" % (side * 1000))

# ---------------------------------------------------------------- D: sitting FK legs keep their feet with X keyed
ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
from mathutils import Quaternion  # noqa: E402
for leg, sign in (("L", 1.0), ("R", -1.0)):
    parent = hero.pose.bones["thigh_parent." + leg]
    parent["IK_FK"] = 1.0
    parent.keyframe_insert('["IK_FK"]', frame=1)
    thigh, shin = hero.pose.bones["thigh_fk." + leg], hero.pose.bones["shin_fk." + leg]
    thigh.rotation_mode = shin.rotation_mode = "QUATERNION"
    thigh.rotation_quaternion = Quaternion((0, 1, 0), sign * math.radians(35)) @ Quaternion((1, 0, 0), math.radians(70))
    shin.rotation_quaternion = Quaternion((1, 0, 0), math.radians(-100))
    thigh.keyframe_insert("rotation_quaternion", frame=1)
    shin.keyframe_insert("rotation_quaternion", frame=1)
ok, text = invariants.press("kyoushvi.make_bounce")
key_axis(hero, "ky_dance_x", 59, 1.0)
key_axis(hero, "ky_dance_x", 60, 0.0)
key_axis(hero, "ky_dance_y", 100, 1.0)
key_axis(hero, "ky_dance_y", 120, 2.0)
ok, text = invariants.press("kyoushvi.make_bounce")
strip = bounce.bounce_strip(hero)
slip = 0.0
for frame in frames:
    strip.mute = True
    scene.frame_set(frame)
    still = {s: (hero.matrix_world @ hero.pose.bones["DEF-foot." + s].head).copy() for s in ("L", "R")}
    strip.mute = False
    scene.frame_set(frame)
    slip = max(slip, max(((hero.matrix_world @ hero.pose.bones["DEF-foot." + s].head) - still[s]).length
                         for s in ("L", "R")))
check("D1 sitting FK legs with Side / Up-down keyed (Up-down up to 2): the feet stay put on every frame (2 mm)",
      ok and slip < 0.002, "%.2f mm; %s" % (slip * 1000, text[-100:]))


def sit(rig):
    for leg, sign in (("L", 1.0), ("R", -1.0)):
        parent = rig.pose.bones["thigh_parent." + leg]
        parent["IK_FK"] = 1.0
        parent.keyframe_insert('["IK_FK"]', frame=1)
        thigh, shin = rig.pose.bones["thigh_fk." + leg], rig.pose.bones["shin_fk." + leg]
        thigh.rotation_mode = shin.rotation_mode = "QUATERNION"
        thigh.rotation_quaternion = (Quaternion((0, 1, 0), sign * math.radians(35))
                                     @ Quaternion((1, 0, 0), math.radians(70)))
        shin.rotation_quaternion = Quaternion((1, 0, 0), math.radians(-100))
        thigh.keyframe_insert("rotation_quaternion", frame=1)
        shin.keyframe_insert("rotation_quaternion", frame=1)


def foot_slip(scene, rig, frames):
    """Largest move of an FK foot with the dance layer on vs muted, over `frames` (m)."""
    strip = bounce.bounce_strip(rig)
    worst = 0.0
    for frame in frames:
        strip.mute = True
        scene.frame_set(frame)
        still = {s: (rig.matrix_world @ rig.pose.bones["DEF-foot." + s].head).copy() for s in ("L", "R")}
        strip.mute = False
        scene.frame_set(frame)
        worst = max(worst, max(((rig.matrix_world @ rig.pose.bones["DEF-foot." + s].head) - still[s]).length
                               for s in ("L", "R")))
    return worst


# D2 (merged review #5): a dance made at Strength 0 and then raised with the slider (influence only, nothing is
# made again) must keep the sitting FK feet too: the leg turns have to be in the layer already
ctx = open_clean()
hero, scene = ctx.hero, ctx.scene
sit(hero)
scene.ky_bounce_strength = 0.0
ok, text = invariants.press("kyoushvi.make_bounce")
raised = bounce.apply_strength(hero, 1.0)
slip_raised = foot_slip(scene, hero, frames)
check("D2 a dance made at Strength 0, then Strength 1 on the slider: the sitting FK feet stay put (2 mm, B-27)",
      ok and raised and slip_raised < 0.002, "%.2f mm; %s" % (slip_raised * 1000, text[-100:]))


# ---------------------------------------------------------------- E: the panel
class Recorder:
    def __init__(self):
        self.lines = []

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.lines.append((name, args, kwargs))
            return self
        return call


panel = Recorder()
bounce.draw_axes(panel, hero)
texts = [kw.get("text", "") for _name, _args, kw in panel.lines]
ops = [args[0] for name, args, _kw in panel.lines if name == "operator"]
check("E1 the Dance box shows Side (X) and Up-down (Y), each with a key button",
      "Side (X)" in texts and "Up-down (Y)" in texts and ops.count("kyoushvi.key_dance_axis") == 2, texts)
ctx = open_clean()
panel = Recorder()
bounce.draw_axes(panel, ctx.hero)
texts = [kw.get("text", "") for _name, _args, kw in panel.lines]
check("E2 before Make Dance it says to make the dance first", any("Make Dance first" in t for t in texts), texts)
scene = ctx.scene
invariants.press("kyoushvi.make_bounce")
scene.frame_set(40)
bounce.axes_owner(ctx.hero)["ky_dance_x"] = 0.25
ok, text = invariants.press("kyoushvi.key_dance_axis", axis="ky_dance_x")
check("E3 the key button keys the value at the current frame",
      ok and bounce.axes_at(ctx.hero, 40)[0] == 0.25
      and keyops.find_fcurve(ctx.hero, bounce.axis_path(ctx.hero, "ky_dance_x"), 0) is not None, text)

failed = [name for name, ok in RESULTS if not ok]
print("R6 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
if failed:
    raise SystemExit("FAILED: %s" % failed[0])
