# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.10 Hand sliders: Fist, one slider per finger and Spread for each hand, on a real Rigify rig (generated from
the human metarig, as the setup's rigs are).

Spec: docs/kyoushvi/specs/F2.10.md.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/f2_10_hand_sliders_blender.py
"""
import json
import sys
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("rigify", default_set=True, handle_error=reraise)
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import animate_sections, hand_sliders as hs  # noqa: E402
from setup_wizard.kyoushvi.anim_utils import action_fcurves  # noqa: E402

scene = bpy.context.scene
layer = bpy.context.view_layer
bpy.ops.object.armature_human_metarig_add()
metarig = bpy.context.active_object
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.pose.rigify_generate()
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o is not metarig and "f_index.01_master.L" in o.pose.bones)
metarig.hide_set(True)
rig["gacha_game"] = "WUTHERING_WAVES"       # an Animate character
scene.ky_character = rig
layer.objects.active = rig
pb = rig.pose.bones
check("a Rigify rig has the finger controls the sliders need",
      hs.hand_fingers(rig) == {"L": list(hs.FINGERS), "R": list(hs.FINGERS)}, hs.hand_fingers(rig))


def drivers_now():
    return {(d.data_path, d.array_index): (d.driver.type, d.driver.expression) for d in rig.animation_data.drivers}


def mixes_now():
    return {b.name: [c.mix_mode for c in b.constraints if c.type == "COPY_ROTATION"] for b in pb
            if b.name.startswith("MCH-") and "01_drv" in b.name}


def pose_now():
    layer.update()
    return {b.name: b.matrix.copy() for b in pb}


def same_pose(a, b, tolerance=1e-5):
    return max(max(abs(x - y) for row_a, row_b in zip(a[n], b[n]) for x, y in zip(row_a, row_b)) for n in a) < tolerance


def tips(side):
    centre = hs._palm_centre(rig, side)
    return {f: (pb[hs._tip(f, side)].tail - centre).length for f in hs.FINGERS}


def value_of(prop):
    return hs.home_of(rig, prop)[prop]


def put(**values):
    for prop in hs.all_props():
        if prop in hs.home_of(rig, prop):
            hs.home_of(rig, prop)[prop] = 0.0
    for name, value in values.items():
        hs.home_of(rig, name)[name] = value
    rig.update_tag()
    layer.update()


drivers_before, mixes_before, pose_before = drivers_now(), mixes_now(), pose_now()
modes_before = {b.name: b.rotation_mode for b in pb}
draw_before = animate_sections.KYOUSHVI_PT_AnimateHands
result = bpy.ops.kyoushvi.hands_set_up()
check("Make Hand Sliders makes Fist, five finger sliders and Spread for each hand",
      result == {"FINISHED"} and hs.is_set_up(rig) and all(p in hs.home_of(rig, p) for p in hs.all_props()), result)
check("making them changes nothing on screen", same_pose(pose_before, pose_now()))

put()
rest_l, rest_r = tips("L"), tips("R")
put(kyh_fist_L=1.0, kyh_fist_R=1.0)
fist_l, fist_r = tips("L"), tips("R")
closer = {s: {f: round(1.0 - fist[f] / rest[f], 2) for f in hs.FINGERS}
          for s, fist, rest in (("L", fist_l, rest_l), ("R", fist_r, rest_r))}
check("Fist 1 closes the hand: every fingertip at least 35 % closer to the palm (the thumb 15 %)",
      all(closer[s][f] >= (0.15 if f == "thumb" else 0.35) for s in hs.SIDES for f in hs.FINGERS), closer)
check("left and right close alike", all(abs(closer["L"][f] - closer["R"][f]) < 0.05 for f in hs.FINGERS), closer)


def evaluated_turns(side):
    """{finger: (knuckle turn, segment 2 turn)} on the bend axis of the MCH bones, as evaluated."""
    bones = rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
    out = {}
    for f in hs.FINGERS:
        index = hs._driver_of(rig, hs._drv(f, 2, side)).array_index
        out[f] = (bones[hs._drv(f, 1, side)].rotation_euler[index], bones[hs._drv(f, 2, side)].rotation_euler[index])
    return out


turns = evaluated_turns("L")
check("every knuckle bends the same way as the joint after it (the pinky's bent backward, Kyoushvi 18 Nov 2026)",
      all(k * s > 0 for f, (k, s) in turns.items() if f != "thumb"),
      {f: (round(k, 2), round(s, 2)) for f, (k, s) in turns.items()})
names = ["DEF-f_index.02.L", "DEF-f_middle.02.L"]
on_fingers = sum(((pb[n].head + pb[n].tail) / 2.0 for n in names), pb[names[0]].head * 0.0) / 2.0
gap = (pb[hs._tip("thumb", "L")].tail - on_fingers).length
check("at Fist 1 the thumb folds onto the closed index and middle fingers (it stood up like a thumbs-up)",
      gap < 0.035, round(gap * 100, 2))


def master_curl_tips(side):
    """Fingertips with every master scaled down (Rigify's own curl), sliders at 0."""
    put()
    for f in hs.FINGERS:
        pb["%s.01_master.%s" % (hs._BONE[f], side)].scale = (1.0, 0.6, 1.0)
    layer.update()
    out = {f: pb[hs._tip(f, side)].tail.copy() for f in hs.FINGERS}
    for f in hs.FINGERS:
        pb["%s.01_master.%s" % (hs._BONE[f], side)].scale = (1.0, 1.0, 1.0)
    layer.update()
    return out


def same_way_as_rigify(side):
    put()
    rest = {f: pb[hs._tip(f, side)].tail.copy() for f in hs.FINGERS}
    curled = master_curl_tips(side)
    put(**{hs.prop_name("fist", side): 1.0})
    closed = {f: pb[hs._tip(f, side)].tail.copy() for f in hs.FINGERS}
    put()
    return {f: round((closed[f] - rest[f]).normalized().dot((curled[f] - rest[f]).normalized()), 2) for f in hs.FINGERS}


agree = same_way_as_rigify("R")
check("every finger closes the way Rigify's own curl closes it", all(v > 0.3 for v in agree.values()), agree)
# Endfield's right thumb curls with "-((1-sy)*pi)": a rig whose Rigify curl turns the other way must close too
bpy.ops.kyoushvi.hands_remove()
for segment in (2, 3):
    curve = hs._driver_of(rig, hs._drv("thumb", segment, "R"))
    curve.driver.expression = "-(%s)" % curve.driver.expression
layer.update()
bpy.ops.kyoushvi.hands_set_up()
put(kyh_fist_R=1.0)
names = ["DEF-f_index.02.R", "DEF-f_middle.02.R"]
on_fingers = sum(((pb[n].head + pb[n].tail) / 2.0 for n in names), pb[names[0]].head * 0.0) / 2.0
gap = (pb[hs._tip("thumb", "R")].tail - on_fingers).length
put()
check("on a rig whose Rigify thumb curl is turned around, the thumb still folds onto the closed fingers",
      gap < 0.035, round(gap * 100, 2))
bpy.ops.kyoushvi.hands_remove()
for segment in (2, 3):
    curve = hs._driver_of(rig, hs._drv("thumb", segment, "R"))
    curve.driver.expression = curve.driver.expression[2:-1]
drivers_before = drivers_now()
bpy.ops.kyoushvi.hands_set_up()
put(kyh_fist_L=-1.0)
opened = tips("L")
check("Fist -1 opens the hand: the fingertips (not the thumb) go further from the palm",
      all(opened[f] > rest_l[f] for f in hs.FINGERS if f != "thumb"),
      {f: round((opened[f] - rest_l[f]) * 100, 2) for f in hs.FINGERS})
put(kyh_index_L=1.0)
index_only = tips("L")
check("a finger slider moves that finger only",
      rest_l["index"] - index_only["index"] > 0.01
      and all(abs(index_only[f] - rest_l[f]) < 1e-5 for f in hs.FINGERS if f != "index"),
      {f: round((rest_l[f] - index_only[f]) * 100, 3) for f in hs.FINGERS})
put(kyh_fist_L=1.0, kyh_index_L=-1.0)
point = tips("L")
check("Fist 1 with Index -1 points: the index stays out, the other fingers close",
      abs(point["index"] - rest_l["index"]) < 0.25 * rest_l["index"]
      and all(point[f] < 0.65 * rest_l[f] for f in ("middle", "ring", "pinky")),
      {f: round(point[f] / rest_l[f], 2) for f in hs.FINGERS})
put()
span0 = (pb[hs._tip("index", "L")].tail - pb[hs._tip("pinky", "L")].tail).length
put(kyh_spread_L=1.0)
span1 = (pb[hs._tip("index", "L")].tail - pb[hs._tip("pinky", "L")].tail).length
put(kyh_spread_L=-0.5)
span_in = (pb[hs._tip("index", "L")].tail - pb[hs._tip("pinky", "L")].tail).length
check("Spread fans the fingers out (1) and brings them together (below 0)", span1 > span0 * 1.15 and span_in < span0,
      (round(span0 * 100, 2), round(span1 * 100, 2), round(span_in * 100, 2)))

# on top of the finger controls: Rigify's master curl and the sliders add up
put(kyh_fist_L=0.5)
slider_only = tips("L")["middle"]
pb["f_middle.01_master.L"].scale = (1.0, 0.8, 1.0)
layer.update()
both = tips("L")["middle"]
put()
master_only = tips("L")["middle"]
pb["f_middle.01_master.L"].scale = (1.0, 1.0, 1.0)
check("the sliders work on top of the finger controls (master curl and slider add up)",
      both < slider_only - 0.002 and both < master_only - 0.002,
      (round(slider_only * 100, 2), round(master_only * 100, 2), round(both * 100, 2)))

put(kyh_fist_L=0.7, kyh_thumb_L=-0.3, kyh_spread_L=0.4)
bpy.ops.kyoushvi.hands_mirror(to_right=True)
check("Mirror gives the right hand the left hand's values",
      all(abs(value_of(hs.prop_name(k, "R")) - value_of(hs.prop_name(k, "L"))) < 1e-9
          for k in ("fist",) + hs.FINGERS + ("spread",)))

# keyframes: the sliders animate
scene.frame_set(1)
put()
bpy.ops.kyoushvi.hands_key()
scene.frame_set(20)                     # a keyed slider takes its keyed value on a frame change: set it after
put(kyh_fist_L=1.0)
bpy.ops.kyoushvi.hands_key()
keyed = {c.data_path for c in action_fcurves(rig) if '["kyh_' in c.data_path}
scene.frame_set(1)
at_one = tips("L")["middle"]
scene.frame_set(20)
at_twenty = tips("L")["middle"]
check("Key Hands keys every slider and the hand plays back open, then closed",
      len(keyed) == len(hs.all_props()) and at_twenty < 0.6 * at_one, (len(keyed), round(at_one, 3), round(at_twenty, 3)))
# sliders made by the first version (18 Nov 2026: pinky and thumb could bend the wrong way) offer Update, which keeps
# the slider values and their keys
rig[hs._VERSION] = 1
values = {p: value_of(p) for p in hs.all_props()}
keys_before = sorted((c.data_path, len(c.keyframe_points)) for c in action_fcurves(rig) if '["kyh_' in c.data_path)


class _Log:
    def __init__(self):
        self.ops = []

    def __getattr__(self, name):
        if name == "operator":
            return lambda idname, text="", icon="NONE", **_kw: (self.ops.append((idname, text)), type("P", (), {})())[1]
        if name == "panel":
            return lambda *_a, **_kw: (_Log(), None)
        return lambda *_a, **_kw: self


log = _Log()
animate_sections.draw_hands(log, bpy.context)
result = bpy.ops.kyoushvi.hands_set_up()
keys_after = sorted((c.data_path, len(c.keyframe_points)) for c in action_fcurves(rig) if '["kyh_' in c.data_path)
# U-07 (1 Dec 2026): the red "Update Hand Sliders" row became the one "Upgrade this file" button (setup_chores)
check("sliders made by an older version show Upgrade this file, and Update keeps their values and keys",
      ("kyoushvi.upgrade_file", "Upgrade this file") in log.ops and result == {"FINISHED"}
      and not hs.needs_update(rig) and {p: value_of(p) for p in hs.all_props()} == values and keys_after == keys_before,
      (log.ops[:2], len(keys_after), len(keys_before)))
check("the hand slider keys are on each hand's bone, not on the rig object (they showed with every bone)",
      keyed and all(c.startswith('pose.bones["hand_fk.%s"]' % c[-3]) for c in keyed)
      and not any(k.startswith("kyh_") for k in rig.keys()), sorted(keyed)[:2])

# sliders made when they lived on the rig object (before 18 Nov 2026): Update moves them, values and keys kept
legacy_values = {p: value_of(p) for p in hs.all_props()}
legacy_keys = {c.data_path: [tuple(k.co) for k in c.keyframe_points] for c in action_fcurves(rig)
               if '["kyh_' in c.data_path}
for prop in hs.all_props():
    bone = hs.home_of(rig, prop)
    rig[prop] = bone[prop]
    del bone[prop]
for curve in action_fcurves(rig):
    if '["kyh_' in curve.data_path:
        curve.data_path = curve.data_path[curve.data_path.index('["kyh_'):]
for curve in rig.animation_data.drivers:
    for variable in curve.driver.variables:
        if variable.targets[0].data_path.startswith("pose.bones") and '["kyh_' in variable.targets[0].data_path:
            path = variable.targets[0].data_path
            variable.targets[0].data_path = path[path.index('["kyh_'):]
offered = hs.needs_update(rig)
result = bpy.ops.kyoushvi.hands_set_up()
moved_keys = {c.data_path: [tuple(k.co) for k in c.keyframe_points] for c in action_fcurves(rig)
              if '["kyh_' in c.data_path}
check("sliders still on the rig object offer Update; it moves them to the hand bones with their values and keys",
      offered and result == {"FINISHED"} and not any(k.startswith("kyh_") for k in rig.keys())
      and {p: value_of(p) for p in hs.all_props()} == legacy_values
      and sorted(v for v in moved_keys.values()) == sorted(v for v in legacy_keys.values())
      and all(path.startswith("pose.bones") for path in moved_keys), (offered, result, list(moved_keys)[:1]))
scene.frame_set(20)
check("... and the moved keys still play the hand", tips("L")["middle"] < 0.6 * at_one, round(tips("L")["middle"], 3))
bpy.ops.kyoushvi.hands_relax()
# Q-17 replaced "Relax puts every slider back to 0" (ROADMAP-10 Q-17: "Relaxed default (Fist 0.2-0.3, pinky curled
# most)"); the curl itself is measured on a hand mesh in q_17_hands_blender.py
check("Relax gives each hand the relaxed default: Fist 0.2-0.3, Spread 0, the pinky's slider above the index's",
      all(0.2 <= value_of(hs.prop_name("fist", s)) <= 0.3 and value_of(hs.prop_name("spread", s)) == 0.0
          and value_of(hs.prop_name("pinky", s)) > value_of(hs.prop_name("index", s)) for s in hs.SIDES),
      {p: round(value_of(p), 3) for p in hs.all_props()})

check("the Hands header says the sliders are there, with Clear",
      animate_sections.hands_status(bpy.context, rig)[:3] == ("Sliders", "kyoushvi.hands_remove", True),
      animate_sections.hands_status(bpy.context, rig))
result = bpy.ops.kyoushvi.hands_remove()
check("Clear gives back Rigify's drivers, constraint mixes and rotation modes exactly; the sliders and their keys go",
      result == {"FINISHED"} and drivers_now() == drivers_before and mixes_now() == mixes_before
      and {b.name: b.rotation_mode for b in pb} == modes_before and not any(p in hs.home_of(rig, p) or p in rig for p in hs.all_props())
      and not any('["kyh_' in c.data_path for c in action_fcurves(rig)) and not hs.is_set_up(rig),
      (len(drivers_now()), len(drivers_before)))
scene.frame_set(1)
check("... and the pose is exactly as before", same_pose(pose_before, pose_now()))
bpy.ops.kyoushvi.hands_set_up()
bpy.ops.kyoushvi.hands_set_up()                        # made again: no doubled drivers
expressions = [e for (_p, _i), (_t, e) in drivers_now().items() if "kyh_" in e]
check("making them twice gives the same drivers (nothing added twice)",
      all(e.count("kyh_h+kyh_f") <= 2 for e in expressions) and len(json.loads(rig[hs._RECORD])) == len(
          [e for e in expressions]), len(expressions))

# one click back to a hand's control (its keys show with that bone only); Kyoushvi could not find the FK ring
bpy.context.view_layer.objects.active = rig
if rig.mode != "POSE":
    bpy.ops.object.mode_set(mode="POSE")
for bone in rig.pose.bones:
    bone.select = False
rig.pose.bones["torso"].select = True
rig.data.bones.active = rig.data.bones["torso"]
result = bpy.ops.kyoushvi.select_slider_bone(part="L")
check("Select Left: only hand_fk.L is selected and active, in Pose Mode (its slider keys show)",
      result == {"FINISHED"} and rig.mode == "POSE" and [b.name for b in rig.pose.bones if b.select] == ["hand_fk.L"]
      and rig.data.bones.active.name == "hand_fk.L", [b.name for b in rig.pose.bones if b.select])
result = bpy.ops.kyoushvi.select_slider_bone(part="R", extend=True)
check("Shift+click Right adds hand_fk.R to the selection",
      result == {"FINISHED"} and sorted(b.name for b in rig.pose.bones if b.select) == ["hand_fk.L", "hand_fk.R"])
layer = rig.pose.bones["hand_fk.L"].bone.collections[0]
layer.is_visible = False
rig.pose.bones["hand_fk.L"].hide = True   # hidden with H too
bpy.ops.object.mode_set(mode="OBJECT")
result = bpy.ops.kyoushvi.select_slider_bone(part="L")
check("a hidden hand layer is turned on, from Object Mode too",
      result == {"FINISHED"} and layer.is_visible and not rig.pose.bones["hand_fk.L"].hide and rig.mode == "POSE"
      and [b.name for b in rig.pose.bones if b.select] == ["hand_fk.L"], (layer.name, rig.mode))
from setup_wizard.kyoushvi import slider_home  # noqa: E402
check("the Face button selects the head of this rig", slider_home.part_bone(rig, "FACE").name == "head")
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.kyoushvi.hands_remove()

# a rig without Rigify fingers
plain = bpy.data.objects.new("Plain", bpy.data.armatures.new("Plain"))
scene.collection.objects.link(plain)
plain["gacha_game"] = "WUTHERING_WAVES"
scene.ky_character = plain
check("a rig without Rigify fingers: no button, and the section says so",
      not bpy.ops.kyoushvi.hands_set_up.poll() and not hs.hand_fingers(plain))

failed = [name for name, ok in RESULTS if not ok]
print("F2.10 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
