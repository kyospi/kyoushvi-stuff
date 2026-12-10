# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-60: Ragdoll Clear gives everything back, and the ragdoll is the same at every frame rate.

Spec: docs/kyoushvi/specs/S1-60.md (ROADMAP-10 S1-60, audit MOTION-V2 and MOTION-03).

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/s1_60_ragdoll_clear_blender.py [-- --parts A,B,C,D,E]

A  limp fall on a walking rig at 24, 30 and 60 fps: during the fall the hips, neck, shoulders and spine hold still;
   after Clear every curve (the walk's, the user's own keys, the IK/FK switches) is identical to before Make, the
   walk still owns its keys, the Euler chest stays Euler and unkeyed switches get their value back. Make twice
   (replace) then Clear: the same.
B  powered ragdoll hit by a hammer that moves at the same speed in seconds at 24, 30 and 60 fps: the chest's
   deflection peak (metres) is within 5 % of the 24 fps one and peaks at the same time (seconds).
C  limp fall at 24, 30 and 60 fps: the hips reach the same height at the same seconds after the start.
D  the real buttons on a Rigify character (qa/invariants.py): Make Walk, Make Ragdoll, Clear at 24, 30 and 60 fps:
   hips, neck, shoulder and spine curves identical to before Make Ragdoll.
E  a ragdoll made by an older Animate (no key ledger): Clear removes it and unfreezes the held controls.

S1_60_ROOT=<checkout> measures parts B and C on another checkout's add-on (the numbers before the fix).
"""
import argparse
import math
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy
from mathutils import Euler

ROOT = Path(os.environ.get("S1_60_ROOT") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
RESULTS = []
FPS_LIST = (24, 30, 60)
SAME = 0.05            # ROADMAP-10 S1-60: deflection within +-5 % at 24 and 60 fps


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def note(text):
    print("NOTE " + text, flush=True)


def reraise(error):
    raise error


def options():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="s1_60_ragdoll_clear_blender.py")
    parser.add_argument("--parts", default="A,B,C,D,E")
    return {part.strip().upper() for part in parser.parse_args(argv).parts.split(",") if part.strip()}


PARTS = options()
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import ragdoll  # noqa: E402
print("S1-60 add-on: %s" % Path(ragdoll.__file__).resolve().parent, flush=True)

LIMBS = ("upper_arm", "forearm", "hand", "thigh", "shin", "foot")
HELD = ("hips", "neck", "shoulder.L", "shoulder.R", "spine_fk", "spine_fk.001", "spine_fk.002", "spine_fk.003")
SWITCHES = ("upper_arm_parent.L", "upper_arm_parent.R", "thigh_parent.L", "thigh_parent.R")


def scene():
    return bpy.context.scene


def at(seconds, fps):
    """The frame `seconds` after frame 1."""
    return 1.0 + seconds * fps


def build_rig(fps):
    """A Rigify-like rig with the controls a ragdoll drives and the ones a limp fall holds still."""
    sc = scene()
    sc.render.fps, sc.render.fps_base = fps, 1.0
    sc.frame_start, sc.frame_end = 1, int(round(6.0 * fps))
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    rig = bpy.data.objects.new("HeroRig", bpy.data.armatures.new("HeroRig"))
    sc.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
              ("hips", (0, 0, 0.95), (0, 0.1, 0.95), "torso"),
              ("spine_fk", (0, 0, 0.95), (0, 0, 1.02), "torso"),
              ("spine_fk.001", (0, 0, 1.02), (0, 0, 1.1), "spine_fk"),
              ("spine_fk.002", (0, 0, 1.1), (0, 0, 1.2), "spine_fk.001"),
              ("spine_fk.003", (0, 0, 1.2), (0, 0, 1.32), "spine_fk.002"),
              ("chest", (0, 0, 1.1), (0, 0.15, 1.1), "torso"), ("neck", (0, 0, 1.35), (0, 0, 1.42), "chest"),
              ("head", (0, 0, 1.42), (0, 0, 1.55), "neck")]
    for side, sign in ((".L", 1.0), (".R", -1.0)):
        layout += [
            ("shoulder" + side, (0.02 * sign, 0, 1.32), (0.1 * sign, 0, 1.32), "chest"),
            ("upper_arm_fk" + side, (0.1 * sign, 0, 1.32), (0.2 * sign, 0, 1.1), "shoulder" + side),
            ("forearm_fk" + side, (0.2 * sign, 0, 1.1), (0.26 * sign, -0.04, 0.88), "upper_arm_fk" + side),
            ("hand_fk" + side, (0.26 * sign, -0.04, 0.88), (0.28 * sign, -0.05, 0.8), "forearm_fk" + side),
            ("thigh_fk" + side, (0.08 * sign, 0, 0.9), (0.08 * sign, 0.01, 0.5), "torso"),
            ("shin_fk" + side, (0.08 * sign, 0.01, 0.5), (0.08 * sign, 0.05, 0.1), "thigh_fk" + side),
            ("foot_fk" + side, (0.08 * sign, 0.05, 0.1), (0.08 * sign, -0.08, 0.02), "shin_fk" + side),
            ("upper_arm_parent" + side, (0.4 * sign, 0, 1.3), (0.4 * sign, 0, 1.4), "root"),
            ("thigh_parent" + side, (0.4 * sign, 0, 0.9), (0.4 * sign, 0, 1.0), "root"),
        ]
    for name, head, tail, parent in layout:
        bone = edit.new(name)
        bone.head, bone.tail = head, tail
        bone.parent = edit[parent] if parent else None
    for side in (".L", ".R"):
        for base in LIMBS:
            control = edit[base + "_fk" + side]
            bone = edit.new("ORG-" + base + side)
            bone.head, bone.tail, bone.roll = control.head, control.tail, control.roll
            bone.parent = control
    bpy.ops.object.mode_set(mode="POSE")
    for name in SWITCHES:
        rig.pose.bones[name]["IK_FK"] = 0.0
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
    return rig


def seed_walk(rig, fps):
    """A walk owned by the "walk" feature in the key ledger, plus the user's own keys, an Euler chest and IK/FK
    switches with and without curves."""
    from setup_wizard.kyoushvi import keyops
    bones = rig.pose.bones
    bones["chest"].rotation_mode = "XYZ"
    times = [0.125 * step for step in range(33)]          # 0 .. 4 s
    frames = [at(t, fps) for t in times]
    with keyops.Writer(rig, "walk") as walk:
        walk.keys('pose.bones["torso"].location', 1, frames, [-0.5 * t for t in times])
        walk.keys('pose.bones["torso"].location', 2, frames, [0.02 * math.sin(4.0 * math.pi * t) for t in times])
        for index, name in enumerate(HELD + ("thigh_fk.L", "thigh_fk.R", "upper_arm_fk.L", "upper_arm_fk.R")):
            path = bones[name].path_from_id("rotation_quaternion")
            rows = [Euler((0.15 * math.sin(2.0 * math.pi * t + index), 0.05 * math.cos(2.0 * math.pi * t + index),
                           0.04 * math.sin(math.pi * t + index)), "XYZ").to_quaternion() for t in times]
            for axis in range(4):
                walk.keys(path, axis, frames, [row[axis] for row in rows])
        for axis in range(3):
            walk.keys('pose.bones["chest"].rotation_euler', axis, frames,
                      [0.06 * math.sin(2.0 * math.pi * t + axis) for t in times])
    # the user's own keys: one on the neck between two walk keys inside the ragdoll, and IK/FK switch keys
    neck = bones["neck"].path_from_id("rotation_quaternion")
    keyops.write(rig, None, neck, 1, [at(1.65, fps) + 0.5], [0.2])
    for name in ("thigh_parent.L", "upper_arm_parent.R"):
        bones[name]["IK_FK"] = 0.0
        bones[name].keyframe_insert('["IK_FK"]', frame=at(0.1, fps))
        bones[name].keyframe_insert('["IK_FK"]', frame=round(at(3.8, fps)))
    bones["upper_arm_parent.L"]["IK_FK"] = 0.25     # no curve: a value of its own
    bones["thigh_parent.R"].keyframe_insert('["IK_FK"]', frame=at(0.1, fps))   # a curve with one key
    scene().frame_set(1)


def held_paths(rig):
    return {rig.pose.bones[name].path_from_id(prop) for name in HELD if name in rig.pose.bones
            for prop in ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")}


def points(rig):
    return {bone.name: (rig.matrix_world @ bone.head, rig.matrix_world @ bone.tail) for bone in rig.pose.bones}


def furthest(first, second):
    return max(max((first[name][0] - second[name][0]).length, (first[name][1] - second[name][1]).length)
               for name in first)


def state(rig, frames):
    """What Clear must give back: curve hashes, the walk's ledger, rotation modes, switches, the pose."""
    from setup_wizard.kyoushvi import keyops
    held = held_paths(rig)
    poses = {}
    for frame in frames:
        scene().frame_set(frame)
        poses[frame] = points(rig)
    return {"all": keyops.fingerprint(rig), "held": keyops.fingerprint(rig, paths=held),
            "walk": keyops.owned(rig, "walk"), "modes": {b.name: b.rotation_mode for b in rig.pose.bones},
            "switches": {name: float(rig.pose.bones[name]["IK_FK"]) for name in SWITCHES}, "poses": poses,
            "held_count": sum(1 for curve in keyops.fcurves(rig) if curve.data_path in held)}


def press(idname):
    module, name = idname.split(".")
    try:
        return getattr(getattr(bpy.ops, module), name)() == {"FINISHED"}
    except RuntimeError as error:
        print("press %s raised: %s" % (idname, error), flush=True)
        return False


def compare(tag, rig, before, frames):
    after = state(rig, frames)
    check("%s Clear: hips, neck, shoulder and spine curves identical to before Make" % tag,
          after["held"] == before["held"] and before["held_count"] >= 20,
          "%d held curves" % before["held_count"])
    check("%s Clear: every curve identical (walk, user keys, IK/FK)" % tag, after["all"] == before["all"])
    check("%s Clear: the walk still owns the same keys" % tag, after["walk"] == before["walk"],
          len(after["walk"]))
    check("%s Clear: rotation modes as before (chest %s)" % (tag, after["modes"]["chest"]),
          after["modes"] == before["modes"])
    check("%s Clear: IK/FK switches back (unkeyed one at 0.25)" % tag, after["switches"] == before["switches"],
          after["switches"])
    worst = max(furthest(after["poses"][frame], before["poses"][frame]) for frame in frames)
    check("%s Clear: the pose on frames in and after the ragdoll is as before" % tag, worst < 1e-5, worst)


# ---------------------------------------------------------------- A: limp fall on a walking rig, then Clear
def part_a():
    from setup_wizard.kyoushvi import keyops
    for fps in FPS_LIST:
        tag = "A limp@%d" % fps
        rig = build_rig(fps)
        seed_walk(rig, fps)
        sc = scene()
        start, length = int(round(at(1.2, fps))), int(round(1.0 * fps))
        end = start + length
        frames = [start, start + length // 2, end, end + 1, int(round(at(3.0, fps)))]
        before = state(rig, frames)
        sc.ky_ragdoll_mode, sc.ky_ragdoll_length = "LIMP", length
        sc.frame_set(start)
        made = press("kyoushvi.make_ragdoll")
        check("%s Make Ragdoll runs" % tag, made and rig.get("ky_ragdoll_end") == end, rig.get("ky_ragdoll_end"))
        held = [curve for curve in keyops.fcurves(rig) if curve.data_path in held_paths(rig)]
        moving = [(c.data_path, c.array_index) for c in held
                  if max(abs(c.evaluate(f) - c.evaluate(start)) for f in range(start, end + 1)) > 1e-6]
        check("%s during the fall the hips, neck, shoulders and spine hold still" % tag,
              held and not moving, moving[:4])
        chest = rig.pose.bones["chest"]
        euler = keyops.find_fcurve(rig, chest.path_from_id("rotation_euler"), 0)
        # D-5 (Q-06): Every-frame keys is off by default, so the fall keeps only the keys it needs; the ledger still
        # owns every frame of it (a thinned-out key is a hole, so Clear stays exact)
        owned = [row for row in keyops.owned(rig, ragdoll.FEATURE)
                 if row.data_path == chest.path_from_id("rotation_euler") and row.index == 0]
        check("%s the Euler chest stays Euler and gets the fall on rotation_euler" % tag,
              chest.rotation_mode == "XYZ" and euler is not None
              and 2 <= sum(1 for p in euler.keyframe_points if start <= p.co.x <= end) <= length + 1
              and owned and owned[0].first <= start and owned[0].last >= end
              and max(abs(euler.evaluate(f) - euler.evaluate(start)) for f in range(start, end + 1)) > 1e-3
              and keyops.find_fcurve(rig, chest.path_from_id("rotation_quaternion"), 0) is None,
              (sum(1 for p in euler.keyframe_points if start <= p.co.x <= end) if euler else None,
               [(row.first, row.last, row.count) for row in owned]))
        switch = keyops.find_fcurve(rig, 'pose.bones["upper_arm_parent.L"]["IK_FK"]')
        check("%s the limbs are FK from the start frame" % tag,
              switch is not None and switch.evaluate(start - 1) == 0.25 and switch.evaluate(start) == 1.0)
        cleared = press("kyoushvi.clear_ragdoll")
        check("%s Clear Ragdoll runs and leaves no ragdoll record" % tag,
              cleared and "ky_ragdoll" not in rig and "ky_ragdoll_start" not in rig
              and "ragdoll" not in keyops.features(rig))
        compare(tag, rig, before, frames)

        # Make twice (the second replaces the first, from another frame), then Clear
        sc.frame_set(start)
        press("kyoushvi.make_ragdoll")
        sc.frame_set(start + 3)
        again = press("kyoushvi.make_ragdoll")
        check("%s a second Make replaces the first" % tag,
              again and rig.get("ky_ragdoll_start") == start + 3, rig.get("ky_ragdoll_start"))
        press("kyoushvi.clear_ragdoll")
        compare(tag + " twice", rig, before, frames)


# ---------------------------------------------------------------- B: powered deflection at every fps
def make_hammer(fps):
    """A 30 cm block sweeping through the chest along -X, at the same speed in seconds at every fps."""
    mesh = bpy.data.meshes.new("Hammer")
    corners = [(x * 0.15, y * 0.15, z * 0.15) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    hammer = bpy.data.objects.new("Hammer", mesh)
    scene().collection.objects.link(hammer)
    for seconds, x in ((0.0, 1.6), (0.7083, 1.6), (1.0417, -1.6), (3.7083, -1.6)):   # 18 -> 26 at 24 fps
        hammer.location = (x, 0.0, 1.25)
        hammer.keyframe_insert("location", frame=at(seconds, fps))
    from setup_wizard.kyoushvi import keyops
    for curve in keyops.fcurves(hammer):
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
    return hammer


def standing(fps):
    rig = build_rig(fps)
    rig.pose.bones["torso"].keyframe_insert("location", frame=1)   # an action, as an animated character has
    for name in ("hips", "neck"):   # standing still, keyed: what a knocked-out body holds still
        rig.pose.bones[name].keyframe_insert("rotation_quaternion", frame=1)
    return rig


def chest_curve(rig, start, end):
    """[(seconds after the start, offset of the chest from where it stands in metres)] per frame."""
    sc = scene()
    rest = rig.matrix_world @ rig.pose.bones["chest"].bone.head_local
    out = []
    for frame in range(start, end + 1):
        sc.frame_set(frame)
        out.append(((frame - start) / sc.render.fps, (rig.matrix_world @ rig.pose.bones["chest"].head - rest).length))
    return out


def sample(curve, seconds):
    """The curve's value at `seconds`, linear between samples."""
    for (t0, v0), (t1, v1) in zip(curve, curve[1:]):
        if t0 <= seconds <= t1:
            return v0 + (v1 - v0) * (seconds - t0) / (t1 - t0 or 1.0)
    return curve[-1][1]


def worst_gap(curve, reference, until, slack=1.0 / 60.0):
    """The largest difference between two curves on a 1/24 s grid up to `until` seconds, where `curve` may be up to
    `slack` seconds early or late (one frame at 60 fps): on a steep slope a few milliseconds are centimetres."""
    worst = 0.0
    for step in range(int(until * 24)):
        t = step / 24.0
        wanted = sample(reference, t)
        worst = max(worst, min(abs(sample(curve, t + slack * k / 4.0) - wanted) for k in range(-4, 5)))
    return worst


def powered_clear(tag, rig, before, knocked):
    """Clear after a powered ragdoll: every curve and switch as before Make."""
    from setup_wizard.kyoushvi import keyops
    ragdoll.clear(rig)
    check("%s Clear (%s): every curve, switch and rotation mode as before Make" % (
        tag, "knocked out" if knocked else "recovered"),
        keyops.fingerprint(rig) == before[0] and {name: rig.pose.bones[name]["IK_FK"] for name in SWITCHES} == before[1]
        and {b.name: b.rotation_mode for b in rig.pose.bones} == before[2])


def snapshot_powered(rig):
    from setup_wizard.kyoushvi import keyops
    return (keyops.fingerprint(rig), {name: rig.pose.bones[name]["IK_FK"] for name in SWITCHES},
            {b.name: b.rotation_mode for b in rig.pose.bones})


def part_b():
    runs = {}
    for fps in FPS_LIST:
        rig = standing(fps)
        hammer = make_hammer(fps)
        start, length = int(round(at(0.375, fps))), int(round(2.5 * fps))
        before = snapshot_powered(rig)
        facts = ragdoll.make_ragdoll(bpy.context, rig, start, length, mode="POWERED", muscle=0.5, root_support=1.0,
                                     hit_objects=[hammer])
        curve = chest_curve(rig, start, start + length)
        powered_clear("B powered@%d" % fps, rig, before, facts["knockout"] is not None)
        if fps == 30:   # without root support the same hit knocks it down: the limbs stay FK, the body held still
            before = snapshot_powered(rig)
            knocked = ragdoll.make_ragdoll(bpy.context, rig, start, length, mode="POWERED", muscle=0.5,
                                           root_support=0.0, hit_objects=[hammer])
            check("B powered@30 with Root Support 0 the hit knocks it out", knocked["knockout"] is not None
                  and knocked["held"] > 0, (knocked["knockout"], knocked["held"]))
            powered_clear("B powered@30", rig, before, True)
        shift = (start - at(0.375, fps)) / fps    # the start frame is rounded: measure from the same second
        curve = [(t + shift, v) for t, v in curve]
        peak = max(curve, key=lambda item: item[1])
        runs[fps] = {"curve": curve, "peak": peak[1], "when": peak[0], "end": curve[-1][1],
                     "knockout": facts["knockout"], "substeps": facts.get("substeps")}
        note("B powered@%d: peak %.1f cm at %.3f s, end %.2f cm, knockout %s, substeps %s" % (
            fps, peak[1] * 100, peak[0], curve[-1][1] * 100, facts["knockout"], facts.get("substeps")))
    reference = runs[24]
    for fps in FPS_LIST[1:]:
        run = runs[fps]
        share = abs(run["peak"] - reference["peak"]) / reference["peak"]
        check("B powered@%d: the chest's deflection peak is within 5 %% of 24 fps" % fps, share <= SAME,
              "%.1f cm vs %.1f cm (%.1f %%)" % (run["peak"] * 100, reference["peak"] * 100, share * 100))
        check("B powered@%d: it peaks at the same time (within 1/24 s)" % fps,
              abs(run["when"] - reference["when"]) <= 1.0 / 24.0 + 1e-6,
              "%.3f s vs %.3f s" % (run["when"], reference["when"]))
        worst = worst_gap(run["curve"], reference["curve"], 2.4)
        check("B powered@%d: the whole deflection over time matches 24 fps (within 5 %% of the peak, 1/60 s)" % fps,
              worst <= SAME * reference["peak"], "worst %.1f cm" % (worst * 100))
    for fps in FPS_LIST:
        check("B powered@%d: the hit does not knock it out and it recovers (< 5 cm at the end)" % fps,
              runs[fps]["knockout"] is None and runs[fps]["end"] < 0.05, "%.2f cm" % (runs[fps]["end"] * 100))


# ---------------------------------------------------------------- C: limp fall timing at every fps
def part_c():
    """A pushed fall: a body let go in perfect balance tips forward or backward on rounding alone (measured: forward
    at 24 fps, backward at 60), so only a fall with a direction says whether the physics depends on the fps."""
    runs = {}
    for fps in FPS_LIST:
        rig = standing(fps)
        start, length = int(round(at(0.375, fps))), int(round(2.0 * fps))
        ragdoll.make_ragdoll(bpy.context, rig, start, length, push=1.5)
        sc = scene()
        hips, head = [], []
        for frame in range(start, start + length + 1):
            sc.frame_set(frame)
            t = (frame - start) / fps
            hips.append((t, (rig.matrix_world @ rig.pose.bones["torso"].head).z))
            head.append((t, (rig.matrix_world @ rig.pose.bones["head"].head).y))
        runs[fps] = (hips, head)
        note("C limp@%d: hips %.3f m at 0.5 s, %.3f m at the end; head %.3f m forward at the end" % (
            fps, sample(hips, 0.5), hips[-1][1], -head[-1][1]))
    drop = runs[24][0][0][1] - runs[24][0][-1][1]
    reach = abs(runs[24][1][-1][1])
    for fps in FPS_LIST[1:]:
        worst = worst_gap(runs[fps][0], runs[24][0], 2.0)
        check("C limp@%d: the hips fall the same way in seconds as at 24 fps (within 5 %% of the drop, 1/60 s)"
              % fps, worst <= SAME * drop, "worst %.1f cm of a %.1f cm drop" % (worst * 100, drop * 100))
        # where it lands, not the path there: the bounce off the floor is contact chaos (measured: 6.9 cm apart for
        # a few frames at 60 fps, while the hips stay within 1.7 cm)
        landed = abs(runs[fps][1][-1][1])
        check("C limp@%d: the head lands as far forward as at 24 fps (within 5 %%)" % fps,
              abs(landed - reach) <= SAME * reach, "%.1f cm vs %.1f cm" % (landed * 100, reach * 100))


# ---------------------------------------------------------------- D: Rigify character, the real buttons
def part_d():
    from qa import invariants
    from setup_wizard.kyoushvi import keyops
    work = Path(tempfile.mkdtemp(prefix="s1_60_"))
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
    for fps in FPS_LIST:
        tag = "D rigify@%d" % fps
        ctx = invariants.open_file(invariants.base_file(work, fps, seeded=False))
        rig, sc = ctx.hero, ctx.scene
        sc.frame_set(1)
        walked, text = invariants.press("kyoushvi.make_walk_cycle")
        start = int(round(at(1.0, fps)))
        length = int(round(1.0 * fps))
        held = held_paths(rig)
        roles = invariants.roles(rig)

        def body(path):
            # the hair, cloth and chest bones are baked again by secondary.py after a motion (not by the ragdoll)
            return roles.get(keyops.split_bone_path(path)[0], "BODY") not in ("CHEST", "HAIR", "CLOTHES")

        def secondary_hashes():
            return {(c.data_path, c.array_index): keyops.curve_fingerprint(c) for c in keyops.fcurves(rig)
                    if not body(c.data_path)}

        before = {"held": keyops.fingerprint(rig, paths=held), "body": keyops.fingerprint(rig, paths=body),
                  "modes": {b.name: b.rotation_mode for b in rig.pose.bones}, "secondary": secondary_hashes(),
                  "count": sum(1 for c in keyops.fcurves(rig) if c.data_path in held)}
        sc.ky_ragdoll_mode, sc.ky_ragdoll_length = "LIMP", length
        sc.frame_set(start)
        made, made_text = invariants.press("kyoushvi.make_ragdoll")
        frozen = [c for c in keyops.fcurves(rig) if c.data_path in held
                  and max(abs(c.evaluate(f) - c.evaluate(start)) for f in range(start, start + length + 1)) > 1e-6]
        check("%s Make Walk then Make Ragdoll (limp) run; the held controls hold still" % tag,
              walked and made and not frozen and before["count"] > 0, (text[:120], made_text[:160], len(frozen)))
        cleared, clear_text = invariants.press("kyoushvi.clear_ragdoll")
        check("%s Clear: hips, neck, shoulder and spine curves identical to before Make" % tag,
              cleared and keyops.fingerprint(rig, paths=held) == before["held"], (before["count"], clear_text[:160]))
        check("%s Clear: every body curve of the rig identical (walk, IK/FK, fingers)" % tag,
              keyops.fingerprint(rig, paths=body) == before["body"])
        check("%s Clear: rotation modes as before" % tag,
              {b.name: b.rotation_mode for b in rig.pose.bones} == before["modes"])
        now = secondary_hashes()
        note("%s chest, hair and cloth curves still baked on the fall after Clear: %d of %d (secondary.py, "
             "open issue in docs/kyoushvi/specs/S1-60.md)" % (
                 tag, sum(1 for key, value in before["secondary"].items() if now.get(key) != value),
                 len(before["secondary"])))


# ---------------------------------------------------------------- E: a ragdoll an older Animate made
def part_e():
    from setup_wizard.kyoushvi import keyops
    fps = 30
    rig = build_rig(fps)
    seed_walk(rig, fps)
    start, end = 40, 70
    bones = rig.pose.bones
    # what Animate 0.9.0 left: tagged controls keyed every frame, the frame before kept, CONSTANT holds
    tagged = bones["head"]
    tagged[ragdoll._TAG_START] = True
    path = tagged.path_from_id("rotation_quaternion")
    keyops.write(rig, None, path, 0, [float(f) for f in range(start - 1, end + 1)], [1.0] * (end - start + 2))
    hips = bones["hips"].path_from_id("rotation_quaternion")
    curve = keyops.find_fcurve(rig, hips, 1)
    value = curve.evaluate(start)
    keyops.remove_keys(curve, frame_range=(start, end))
    keyops.write(rig, None, hips, 1, [start, end], [value, value], interpolation="CONSTANT")
    rig[ragdoll._TAG_START], rig[ragdoll._TAG_END] = start, end
    scene().frame_set(start)
    cleared = ragdoll.clear(rig)
    head = keyops.find_fcurve(rig, path, 0)
    hips_curve = keyops.find_fcurve(rig, hips, 1)
    check("E Clear removes an older ragdoll's keys but keeps the frame before it",
          cleared.legacy and not any(start <= p.co.x <= end for p in head.keyframe_points)
          and any(abs(p.co.x - (start - 1)) < 1e-6 for p in head.keyframe_points), cleared)
    check("E Clear unfreezes the hips an older ragdoll held still",
          not any(abs(p.co.x - start) < 1e-6 or abs(p.co.x - end) < 1e-6 for p in hips_curve.keyframe_points)
          and ragdoll._TAG_START not in rig and ragdoll._TAG_START not in tagged)


def main():
    for part, run in (("A", part_a), ("B", part_b), ("C", part_c), ("E", part_e), ("D", part_d)):
        if part in PARTS:
            run()
    failed = [name for name, ok in RESULTS if not ok]
    print("S1-60 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)),
          flush=True)
    if failed or not RESULTS:
        raise SystemExit("FAILED: %s" % ", ".join(failed[:5]))


if __name__ == "__main__":
    main()
