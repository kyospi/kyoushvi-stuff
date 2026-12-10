# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The hand sliders as they were before Q-17, kept as the reference an older file is made with (ROADMAP-10 Q-17 /
the L-hands brief C2: "a file made by main keeps its drivers and look until the user asks"). Not a test itself:
q_17_hands_blender.py imports it inside Blender and calls set_up(rig) to make the sliders "the old way".

This is setup_wizard/kyoushvi/hand_sliders.py of kyoushvi/main at 8618721, unchanged below this paragraph (its
operators are never registered).

Hand sliders: open and close each hand, and each finger, with plain sliders (F2.10, Kyoushvi 17 Nov 2026).

Per hand: Fist (-1 open wide, 0 as modelled, 1 fist), one slider per finger added to Fist (Fist 1 + Index -1
points), and Spread. The sliders are custom properties on each hand's control ("kyh_fist_L", "kyh_index_L", ... on
hand_fk.L; slider_home.py), so they are keyframed in the body's own action and play back.

Every rig the setup makes has Rigify fingers: a master control per finger and three segment controls, each under
an "MCH-<finger>.0N_drv" bone. Rigify already bends segments 2 and 3 with a driver from the master's scale
("(1-sy)*pi"); the sliders are added to those drivers, as the face sliders are to the face rig, so the masters,
hand-posed fingers and the Pose Library keep working on top. Segment 1 (the knuckle) has no driver: it gets one
(its MCH bone is put in the same Euler mode as segment 2). That bone copies the master's rotation with "Replace",
which would throw its own turn away, so the copy is set to "Before Original" (the master's turn still comes
first, the slider's bend after it); both are put back on Clear. The bend axis is the one
Rigify's own driver uses for that finger (it differs between rigs: Endfield thumbs bend on Z). Which way closes
is read from Rigify's own curl (the master scaled down a moment), the same for all three segments: on Endfield
the right thumb curls negative ("-((1-sy)*pi)"), and guessing from the palm's centre bent the pinky's knuckle
backward (Kyoushvi, 18 Nov 2026). Which way spreads each finger is measured on the rig when the sliders are made.
Clear gives back every driver and rotation mode exactly as it was.
Spec: docs/kyoushvi/specs/F2.10.md.
"""
import json
import math

import bpy
from bpy.types import Operator
from mathutils import Euler, Quaternion

from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi import slider_home

PREFIX = "kyh_"
SIDES = ("L", "R")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
_BONE = {"thumb": "thumb", "index": "f_index", "middle": "f_middle", "ring": "f_ring", "pinky": "f_pinky"}
_RECORD = "ky_hand_drivers"   # on the rig: {"data path|index": [type, expression] or None (a driver added here)}
_MODES = "ky_hand_modes"      # on the rig: {MCH bone: its rotation mode before}
_MIXES = "ky_hand_mixes"      # on the rig: {MCH bone: [Copy Rotation constraint, its mix mode before]}
_VERSION = "ky_hand_version"  # on the rig: how the sliders were made (an older make shows Update)
VERSION = 3                   # 2: closing read from Rigify's curl, thumb fitted to the hand; 3: the sliders on the
                              # hand bones, so their keys show with that hand only (18 Nov 2026)
# Each hand's sliders live on that hand's control (slider_home.py): their keys show with it only.
HOLDERS = ("hand_fk.%s", "hand_ik.%s", "hand.%s", "DEF-hand.%s")
# Degrees per segment (knuckle, middle, tip) at Fist 1, and at Fist -1 (open wide).
_CURL = {"thumb": (30.0, 45.0, 55.0)}
_CURL_FINGER = (75.0, 95.0, 70.0)
_OPEN = {"thumb": (-15.0, -5.0, -10.0)}
_OPEN_FINGER = (-20.0, -5.0, -10.0)
# Degrees at the knuckle at Spread 1 (the middle finger stays; the others fan out from it, the thumb from the index).
_SPREAD = {"thumb": 20.0, "index": 12.0, "middle": 0.0, "ring": 8.0, "pinky": 16.0}
_SPREAD_LOW = -0.5            # Spread below 0 brings the fingers together, at most half as far
_THUMB_GAP = 0.012            # m: at Fist 1 the thumb's tip rests this far out from the closed index and middle
                              # fingers (on them, not in them)
_THUMB_FAR = 0.02             # m: further than this from there, Rigify's own thumb axis is not used
_TEST = math.radians(10.0)    # the small turn used to find which way closes or spreads
_HAND, _FINGER, _SPREAD_VAR = "kyh_h", "kyh_f", "kyh_s"   # driver variables (Rigify's own is "sy")


def holder(rig, side):
    """The pose bone a hand's sliders live on, or None (then the rig object)."""
    return slider_home.holder(rig, [name % side for name in HOLDERS])


def home_of(rig, prop):
    """What holds a hand slider ("kyh_..._L" / "_R"): its hand's bone, or the rig object."""
    return holder(rig, prop[-1]) or rig


def slider_path(rig, prop):
    """Data path (from the rig object) of a hand slider."""
    return slider_home.path(holder(rig, prop[-1]), prop)


def prop_name(kind, side):
    """"kyh_fist_L", "kyh_index_R", "kyh_spread_L", ..."""
    return "%s%s_%s" % (PREFIX, kind, side)


def all_props():
    return [prop_name(kind, side) for side in SIDES for kind in ("fist",) + FINGERS + ("spread",)]


def _drv(finger, segment, side):
    return "MCH-%s.%02d_drv.%s" % (_BONE[finger], segment, side)


def _tip(finger, side):
    return "DEF-%s.03.%s" % (_BONE[finger], side)


def _drivers(rig):
    animation = rig.animation_data
    return animation.drivers if animation else None


def _driver_of(rig, bone, index=None):
    """The driver F-curve on a pose bone's rotation_euler (on `index`, or the first one), or None."""
    drivers = _drivers(rig)
    if drivers is None:
        return None
    path = 'pose.bones["%s"].rotation_euler' % bpy.utils.escape_identifier(bone)
    if index is not None:
        return drivers.find(path, index=index)
    return next((curve for curve in drivers if curve.data_path == path), None)


def hand_fingers(rig):
    """{side: [finger, ...]}: the fingers whose Rigify bend Animate can drive (all three MCH bones there, and
    segment 2 bent by a driver). Empty for a rig without Rigify fingers."""
    out = {}
    if rig is None or rig.type != "ARMATURE" or rig.pose is None:   # a new armature has no pose yet
        return out
    bones = rig.pose.bones
    for side in SIDES:
        found = [finger for finger in FINGERS
                 if all(_drv(finger, segment, side) in bones for segment in (1, 2, 3))
                 and _tip(finger, side) in bones and _driver_of(rig, _drv(finger, 2, side)) is not None]
        if found:
            out[side] = found
    return out


def is_set_up(rig):
    return rig is not None and _RECORD in rig


def needs_update(rig):
    """True for sliders made by an older version (the pinky and thumb could bend the wrong way; the sliders on
    the rig object, so their keys showed with every bone): Update makes them again and keeps the slider values
    and their keys."""
    return is_set_up(rig) and (rig.get(_VERSION, 1) < VERSION or bool(slider_home.on_object(rig, PREFIX)))


# ---------------------------------------------------------------- measuring the rig
def _palm_centre(rig, side):
    bones = rig.pose.bones
    points = [bones[_drv(f, 1, side)].head for f in ("index", "middle", "ring", "pinky") if _drv(f, 1, side) in bones]
    hand = bones.get("DEF-hand.%s" % side) or bones.get("ORG-hand.%s" % side)
    knuckles = sum(points[1:], points[0].copy()) / len(points)
    return (knuckles + hand.head) / 2.0 if hand is not None else knuckles


def _closing_sign(rig, finger, side, index):
    """+1 or -1: the sign Rigify's own curl gives segment 2 on the bend axis when the finger's master is scaled
    down (that is the way the finger closes). The master is put back as it was."""
    master = rig.pose.bones.get("%s.01_master.%s" % (_BONE[finger], side))
    if master is None:
        return 1.0
    saved = master.scale.copy()
    layer = bpy.context.view_layer
    try:
        master.scale = (saved.x, saved.y * 0.5, saved.z)
        layer.update()
        evaluated = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        value = evaluated.pose.bones[_drv(finger, 2, side)].rotation_euler[index]
    finally:
        master.scale = saved
        layer.update()
    return -1.0 if value < 0.0 else 1.0


def _thumb_fist(rig, side, knuckle, bend_index, spread_index, close):
    """How the thumb closes at Fist 1: (knuckle bend, knuckle swing) in radians on the knuckle's two axes, and
    (axis, sign) its segments 2 and 3 bend on, so the thumb's tip rests on the closed index and middle fingers.
    Bending on Rigify's axis alone left the thumb standing up like a thumbs-up, and on some rigs Rigify's own
    thumb curl hardly closes it (Mint's right thumb: 7.6 -> 5.8 cm from the palm, the left one 2.6 cm), so the
    pose is searched on the rig: the segments' axis among four (Rigify's axis or the other one, either way), then
    the knuckle on a coarse grid and a finer one. The other fingers' sliders must already be made; everything is
    put back as it was."""
    bones = rig.pose.bones
    scene, layer = bpy.context.scene, bpy.context.view_layer
    pose = bones[knuckle]
    segments = [bones[_drv("thumb", n, side)] for n in (2, 3)]
    rigify = [curve for curve in (_driver_of(rig, s.name, bend_index) for s in segments) if curve is not None]
    curl = [math.radians(a) for a in _CURL["thumb"][1:]]
    fist = prop_name("fist", side)
    meshes = [o for o in pm.character_meshes(scene, [rig]) if not o.hide_viewport]
    for obj in meshes:          # only the rig is needed: much faster
        obj.hide_viewport = True
    home = home_of(rig, fist)
    saved = home.get(fist, 0.0)
    modes = [s.rotation_mode for s in segments]
    try:
        for curve in rigify:    # the segments are turned by hand while searching
            curve.mute = True
        for segment in segments:
            if segment.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
                segment.rotation_mode = pose.rotation_mode
        home[fist] = 1.0
        rig.update_tag()
        pose.rotation_euler = (0.0, 0.0, 0.0)
        layer.update()
        names = ["DEF-%s.02.%s" % (_BONE[f], side) for f in ("index", "middle")]
        middles = [(bones[n].head + bones[n].tail) / 2.0 for n in names if n in bones]
        if not middles:
            return math.radians(_CURL["thumb"][0]) * close, 0.0, bend_index, close
        on = sum(middles[1:], middles[0].copy()) / len(middles)
        outward = (on - _palm_centre(rig, side)).normalized()
        target = on + outward * _THUMB_GAP

        def bend_segments(axis, sign):
            for segment, angle in zip(segments, curl):
                turned = Euler((0.0, 0.0, 0.0), segment.rotation_mode)
                turned[axis] = sign * angle
                segment.rotation_euler = turned

        def miss(bend, swing):
            turned = Euler((0.0, 0.0, 0.0), pose.rotation_mode)
            turned[bend_index], turned[spread_index] = math.radians(bend), math.radians(swing)
            pose.rotation_euler = turned
            layer.update()
            return (bones[_tip("thumb", side)].tail - target).length, bend, swing

        def search(axis, sign):
            """The knuckle's best (gap, bend, swing) with the segments bent on `axis`: a coarse grid, then
            finer around the best so far (about 50 tries)."""
            bend_segments(axis, sign)
            best = min(miss(b, s) for b in range(-30, 91, 30) for s in range(-60, 61, 30))
            for step in (15, 8, 4):
                _gap, b0, s0 = best
                best = min([best] + [miss(b, s) for b in (b0 - step, b0, b0 + step) for s in (s0 - step, s0, s0 + step)])
            return best

        best, axis, sign = search(bend_index, close), bend_index, close
        if best[0] > _THUMB_FAR:   # Rigify's own axis does not close this thumb: try the other three
            for other, way in ((bend_index, -close), (spread_index, 1.0), (spread_index, -1.0)):
                trial = search(other, way)
                if trial[0] < best[0]:
                    best, axis, sign = trial, other, way
        return math.radians(best[1]), math.radians(best[2]), axis, sign
    finally:
        pose.rotation_euler = (0.0, 0.0, 0.0)
        for segment, mode in zip(segments, modes):
            segment.rotation_euler = (0.0, 0.0, 0.0)
            segment.rotation_mode = mode
        for curve in rigify:
            curve.mute = False
        home[fist] = saved
        rig.update_tag()
        for obj in meshes:
            obj.hide_viewport = False
        layer.update()


def _turn_sign(rig, bone, mode, index, tip, target, closer):
    """+1 when turning `bone` a little on its Euler axis `index` moves `tip` closer to `target` (closer=True) or
    further from it (closer=False); -1 otherwise. The bone is put back as it was."""
    pose = rig.pose.bones[bone]
    saved = pose.rotation_mode, pose.rotation_quaternion.copy(), pose.rotation_euler.copy()
    layer = bpy.context.view_layer
    try:
        pose.rotation_mode = mode
        pose.rotation_euler = (0.0, 0.0, 0.0)
        layer.update()
        before = (rig.pose.bones[tip].tail - target).length
        turned = Euler((0.0, 0.0, 0.0), mode)
        turned[index] = _TEST
        pose.rotation_euler = turned
        layer.update()
        after = (rig.pose.bones[tip].tail - target).length
    finally:
        pose.rotation_mode = saved[0]
        pose.rotation_quaternion, pose.rotation_euler = saved[1], saved[2]
        layer.update()
    return 1.0 if (after < before) == closer else -1.0


# ---------------------------------------------------------------- drivers
def _add_variable(driver, rig, name, prop):
    variable = driver.variables.get(name) or driver.variables.new()
    variable.name = name
    variable.type = "SINGLE_PROP"
    variable.targets[0].id_type = "OBJECT"
    variable.targets[0].id = rig
    variable.targets[0].data_path = slider_path(rig, prop)


def _expression_of(driver):
    """The driver as a scripted expression, so a slider can be added to it."""
    if driver.type == "SCRIPTED":
        return driver.expression
    names = [v.name for v in driver.variables if not v.name.startswith("kyh_")]
    if not names:
        return "0"
    if driver.type == "SUM":
        return "+".join(names)
    if driver.type == "AVERAGE":
        return "(%s)/%d" % ("+".join(names), len(names))
    return "%s(%s)" % (driver.type.lower(), ",".join(names))   # MIN / MAX


def _bend(curl, opened):
    """Driver expression: the bend in radians for Fist + finger (clamped to -1..1)."""
    value = "(%s+%s)" % (_HAND, _FINGER)
    return "max(min(%s,1),0)*%.6f+min(max(%s,-1),0)*%.6f" % (value, math.radians(curl), value, math.radians(-opened))


def _drive(rig, record, bone, index, expression, variables):
    """Add `expression` (in the variables {name: rig property}) to the bone's rotation_euler[index]: on top of a
    driver already there, or as a new driver. Notes what was there in `record`. Returns the F-curve."""
    path = 'pose.bones["%s"].rotation_euler' % bpy.utils.escape_identifier(bone)
    key = "%s|%d" % (path, index)
    curve = _driver_of(rig, bone, index)
    if curve is None:
        curve = rig.pose.bones[bone].driver_add("rotation_euler", index)
        curve.keyframe_points.clear()   # no mapping curve: the bend follows the sliders exactly
        for modifier in list(curve.modifiers):
            curve.modifiers.remove(modifier)
        driver = curve.driver
        driver.type = "SCRIPTED"
        record.setdefault(key, None)
        base = None
    else:
        driver = curve.driver
        if key not in record:
            record[key] = [driver.type, driver.expression]
        original = record[key]
        base = original[1] if original and original[0] == "SCRIPTED" else _expression_of(driver)
        driver.type = "SCRIPTED"
    for name, prop in variables.items():
        _add_variable(driver, rig, name, prop)
    driver.expression = expression if base is None else "(%s)+(%s)" % (base, expression)
    return curve


def set_up(rig):
    """Make the hand sliders. Returns {side: [finger, ...]} that got them; raises ValueError without Rigify
    fingers."""
    found = hand_fingers(rig)
    if not found:
        raise ValueError("this character has no Rigify finger controls")
    if is_set_up(rig):
        _undo_rig(rig)   # made again (Update): the sliders, their values and keys stay
    # The hand is measured many times while the sliders are made: only the rig needs to be evaluated for that.
    meshes = [o for o in pm.character_meshes(bpy.context.scene, [rig]) if not o.hide_viewport]
    for obj in meshes:
        obj.hide_viewport = True
    try:
        return _set_up(rig, found)
    finally:
        for obj in meshes:
            obj.hide_viewport = False
        bpy.context.view_layer.update()


def _set_up(rig, found):
    record, modes, mixes, touched = {}, {}, {}, []
    bones = rig.pose.bones
    for side, fingers in found.items():
        thumb = None   # the thumb's knuckle is made last: its fist pose is found against the closed fingers
        home = holder(rig, side) or rig
        # sliders made before they lived on the hand bone: moved there, values and keys kept
        slider_home.move(rig, holder(rig, side), [p for p in slider_home.on_object(rig, PREFIX) if p.endswith(side)])
        for kind in ("fist",) + FINGERS + ("spread",):
            prop = prop_name(kind, side)
            if prop not in home:
                home[prop] = 0.0
            low = _SPREAD_LOW if kind == "spread" else -1.0
            hand = "left" if side == "L" else "right"
            if kind == "fist":
                text = "Open (-1) or close (1) the whole %s hand" % hand
            elif kind == "spread":
                text = "Spread the fingers of the %s hand (1) or bring them together (below 0)" % hand
            else:
                text = "Close (1) or open (-1) the %s of the %s hand, added to Fist" % (kind, hand)
            home.id_properties_ui(prop).update(min=low, max=1.0, soft_min=low, soft_max=1.0, default=0.0,
                                               description=text)
        for finger in fingers:
            second = _driver_of(rig, _drv(finger, 2, side))
            bend_index = second.array_index
            mode = bones[_drv(finger, 2, side)].rotation_mode
            if mode in ("QUATERNION", "AXIS_ANGLE"):
                mode = "XYZ"
            spread_index = 2 if bend_index == 0 else 0
            knuckle = _drv(finger, 1, side)
            if bones[knuckle].rotation_mode != mode:
                modes.setdefault(knuckle, bones[knuckle].rotation_mode)
            for constraint in bones[knuckle].constraints:
                if constraint.type == "COPY_ROTATION" and constraint.mix_mode == "REPLACE":
                    mixes[knuckle] = [constraint.name, constraint.mix_mode]
                    constraint.mix_mode = "BEFORE"   # the knuckle's own turn (the slider) now counts too
            close = _closing_sign(rig, finger, side, bend_index)
            curl = _CURL.get(finger, _CURL_FINGER)
            opened = _OPEN.get(finger, _OPEN_FINGER)
            variables = {_HAND: prop_name("fist", side), _FINGER: prop_name(finger, side)}
            bones[knuckle].rotation_mode = mode
            bones[knuckle].rotation_euler = (0.0, 0.0, 0.0)
            # Segments 2 and 3 now; the knuckle bends on the same axis (one roll along the chain). The thumb is
            # made after the other fingers.
            for segment in (2, 3) if finger != "thumb" else ():
                expression = "%g*(%s)" % (close, _bend(curl[segment - 1], opened[segment - 1]))
                touched.append(_drive(rig, record, _drv(finger, segment, side), bend_index, expression, variables))
            spread = 0.0
            if _SPREAD[finger]:
                away = _tip("index", side) if finger == "thumb" else _tip("middle", side)
                if away in bones:
                    spread = _turn_sign(rig, knuckle, mode, spread_index, _tip(finger, side),
                                        bones[away].tail.copy(), closer=False)
            if finger == "thumb":
                thumb = (knuckle, bend_index, spread_index, close, spread, variables)
                continue
            expression = "%g*(%s)" % (close, _bend(curl[0], opened[0]))
            touched.append(_drive(rig, record, knuckle, bend_index, expression, variables))
            if spread:
                expression = "%g*max(min(%s,1),%g)*%.6f" % (spread, _SPREAD_VAR, _SPREAD_LOW,
                                                            math.radians(_SPREAD[finger]))
                touched.append(_drive(rig, record, knuckle, spread_index, expression,
                                      {_SPREAD_VAR: prop_name("spread", side)}))
        if thumb is not None:
            knuckle, bend_index, spread_index, close, spread, variables = thumb
            rig.update_tag()
            for curve in touched:
                curve.driver.is_valid = True
            bend, swing, axis, sign = _thumb_fist(rig, side, knuckle, bend_index, spread_index, close)
            for segment in (2, 3):
                expression = "%g*(%s)" % (sign, _bend(_CURL["thumb"][segment - 1], _OPEN["thumb"][segment - 1]))
                touched.append(_drive(rig, record, _drv("thumb", segment, side), axis, expression, variables))
            value = "(%s+%s)" % (_HAND, _FINGER)
            opened = math.radians(-_OPEN["thumb"][0]) * close
            expression = "max(min(%s,1),0)*%.6f+min(max(%s,-1),0)*%.6f" % (value, bend, value, opened)
            touched.append(_drive(rig, record, knuckle, bend_index, expression, variables))
            expression = "max(min(%s,1),0)*%.6f" % (value, swing)
            if spread:
                expression += "+%g*max(min(%s,1),%g)*%.6f" % (spread, _SPREAD_VAR, _SPREAD_LOW,
                                                              math.radians(_SPREAD["thumb"]))
            touched.append(_drive(rig, record, knuckle, spread_index, expression,
                                  dict(variables, **{_SPREAD_VAR: prop_name("spread", side)})))
    rig[_RECORD] = json.dumps(record)
    rig[_MODES] = json.dumps(modes)
    rig[_MIXES] = json.dumps(mixes)
    rig[_VERSION] = VERSION
    # Properties added from Python reach the evaluated rig only when it is tagged; a driver evaluated before that
    # cannot find its slider and stays marked invalid (as with the face sliders).
    rig.update_tag()
    for curve in touched:
        curve.driver.is_valid = True
    return found


def remove(rig):
    """Take the sliders away: Rigify's drivers get their own expression back, the added drivers go, the knuckle
    bones get their rotation mode back, and the slider properties and their keys are removed."""
    if rig is None:
        return 0
    count = _undo_rig(rig)
    slider_home.remove_keys(rig, PREFIX)
    for prop in all_props():
        home_of(rig, prop).pop(prop, None)
        rig.pop(prop, None)
    rig.update_tag()
    return count


def _undo_rig(rig):
    """Give the rig back what the sliders changed (drivers, mixes, rotation modes); the sliders stay."""
    record = json.loads(rig.get(_RECORD, "{}"))
    modes = json.loads(rig.get(_MODES, "{}"))
    mixes = json.loads(rig.get(_MIXES, "{}"))
    drivers = _drivers(rig)
    for key, original in record.items():
        path, index = key.rsplit("|", 1)
        curve = drivers.find(path, index=int(index)) if drivers is not None else None
        if curve is None:
            continue
        if original is None:
            drivers.remove(curve)
            continue
        driver = curve.driver
        for name in (_HAND, _FINGER, _SPREAD_VAR):
            variable = driver.variables.get(name)
            if variable is not None:
                driver.variables.remove(variable)
        driver.type = original[0]
        driver.expression = original[1]
    for bone, (name, mix) in mixes.items():
        pose = rig.pose.bones.get(bone)
        constraint = pose.constraints.get(name) if pose is not None else None
        if constraint is not None:
            constraint.mix_mode = mix
    for bone, mode in modes.items():
        pose = rig.pose.bones.get(bone)
        if pose is not None:
            pose.rotation_euler = (0.0, 0.0, 0.0)
            pose.rotation_mode = mode
            pose.rotation_quaternion = Quaternion()
    for key in (_RECORD, _MODES, _MIXES, _VERSION):
        rig.pop(key, None)
    return len(record)


def relax(rig):
    for prop in all_props():
        home = home_of(rig, prop)
        if prop in home:
            home[prop] = 0.0
    rig.update_tag()


def mirror(rig, to_right=True):
    """Copy one hand's sliders to the other. Returns how many."""
    source, target = ("L", "R") if to_right else ("R", "L")
    count = 0
    for kind in ("fist",) + FINGERS + ("spread",):
        old, new = prop_name(kind, source), prop_name(kind, target)
        if old in home_of(rig, old) and new in home_of(rig, new):
            home_of(rig, new)[new] = home_of(rig, old)[old]
            count += 1
    rig.update_tag()
    return count


def key_all(rig, frame):
    """Keyframe every hand slider at a frame (in the rig's action, group "Hands")."""
    count = 0
    for prop in all_props():
        home = home_of(rig, prop)
        if prop in home:
            home.keyframe_insert('["%s"]' % bpy.utils.escape_identifier(prop), frame=frame, group="Hands")
            count += 1
    return count


# ---------------------------------------------------------------- operators
def _rig(context):
    return pm.current_rig(context)


class KYOUSHVI_OT_HandsSetUp(Operator):
    bl_idname = "kyoushvi.hands_set_up"
    bl_label = "Make Hand Sliders"
    bl_description = ("Add sliders that open and close each hand (Fist), each finger, and spread the fingers. "
                      "They work on top of the finger controls, and you can keyframe them. Takes a few seconds: "
                      "the thumb's fist is fitted to this character's hand")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(hand_fingers(_rig(context)))

    def execute(self, context):
        rig = _rig(context)
        again = is_set_up(rig)
        try:
            found = set_up(rig)
        except ValueError as error:
            self.report({"WARNING"}, "Hand sliders not made: %s" % error)
            return {"CANCELLED"}
        missing = [side for side in SIDES if side not in found]
        note = " (no %s hand fingers found)" % ("left" if missing == ["L"] else "right") if missing else ""
        if again:
            self.report({"INFO"}, "Hand sliders updated; their values and keys stay%s" % note)
            return {"FINISHED"}
        self.report({"INFO"}, "Hand sliders made: Fist, %s and Spread%s" % (
            ", ".join(f.title() for f in FINGERS), note))
        return {"FINISHED"}


class KYOUSHVI_OT_HandsRemove(Operator):
    bl_idname = "kyoushvi.hands_remove"
    bl_label = "Clear Hand Sliders"
    bl_description = "Remove the hand sliders and their keyframes; the finger controls work as before"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return is_set_up(_rig(context))

    def execute(self, context):
        remove(_rig(context))
        context.scene.frame_set(context.scene.frame_current)
        self.report({"INFO"}, "Hand sliders cleared")
        return {"FINISHED"}


class KYOUSHVI_OT_HandsKey(Operator):
    bl_idname = "kyoushvi.hands_key"
    bl_label = "Key Hands"
    bl_description = "Keyframe every hand slider on the current frame, so the hands play back this way"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return is_set_up(_rig(context))

    def execute(self, context):
        count = key_all(_rig(context), context.scene.frame_current)
        self.report({"INFO"}, "%d hand sliders keyed on frame %d" % (count, context.scene.frame_current))
        return {"FINISHED"}


class KYOUSHVI_OT_HandsMirror(Operator):
    bl_idname = "kyoushvi.hands_mirror"
    bl_label = "Mirror Hands"
    bl_description = "Give the other hand the same slider values"
    bl_options = {"REGISTER", "UNDO"}

    to_right: bpy.props.BoolProperty(name="Left to Right", default=True,
                                     description="Copy the left hand to the right one (off: right to left)")

    @classmethod
    def poll(cls, context):
        return is_set_up(_rig(context))

    def execute(self, context):
        mirror(_rig(context), self.to_right)
        self.report({"INFO"}, "Hand sliders copied %s" % ("left to right" if self.to_right else "right to left"))
        return {"FINISHED"}


class KYOUSHVI_OT_HandsRelax(Operator):
    bl_idname = "kyoushvi.hands_relax"
    bl_label = "Relax Hands"
    bl_description = "Put every hand slider back to 0: the hands as modelled (keyframes stay until you key again)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return is_set_up(_rig(context))

    def execute(self, context):
        relax(_rig(context))
        self.report({"INFO"}, "Hand sliders back to 0")
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_HandsSetUp, KYOUSHVI_OT_HandsRemove, KYOUSHVI_OT_HandsKey, KYOUSHVI_OT_HandsMirror,
            KYOUSHVI_OT_HandsRelax)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
