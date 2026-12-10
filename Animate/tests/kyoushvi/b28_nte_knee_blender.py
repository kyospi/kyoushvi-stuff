# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-28: the Rigify IK knees of NTE characters bend forward, not sideways, and the thigh keeps its length.

Rigify's 'automatic' leg takes the knee hinge from the plane of the rest leg (rigify.utils.bones.compute_chain_x_axis);
a leg straighter than about 2 mm falls back to the thigh's own roll. Expykit leaves NTE's Bip001 roll on the metarig,
with the thigh's X axis along the front-back axis, so Elyms (knee 0.3 mm off the hip-ankle line) bent its knees
sideways and the thigh shrank 0.42 -> 0.34 m in IK. Nanally (10.8 mm) and Mint (7.9 mm) were never affected.
The NTE setup now gives a straight metarig knee a small forward bend and turns the leg roll to the forward hinge
(setup_wizard/kyoushvi/leg_hinge.py, called from character_rig_setup/nte_rig_script.py before Rigify generates).

Measure: IK_FK 0, foot_ik lifted 25 cm in rig space. The knee (ORG-shin head) must move forward (the foot's direction
on the floor) by at least 10 cm and sideways by at most 2 cm; the thigh keeps at least 88 % of its rest length
(WuWa/Endfield harness rigs: 94-96 %, Elyms before the fix: 81 %).

Synthetic part: Rigify's human metarig with NTE-like legs (straight, 0.3 mm forward like Elyms, knock-kneed 4 mm) and
the thigh's X along +Y, as Expykit leaves it; leg_hinge.ensure_forward_knees, then Rigify generates. A metarig whose
knees already bend forward is left exactly as it was.
Harness part (E:/Keshii/Dev/test-runs, opened read-only, never saved): Nanally, Mint and Elyms (NTE), Changli and
Yvonne (WuWa, Endfield) as the reference. R28_SKIP_HARNESS=1 skips it.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/b28_nte_knee_blender.py
"""
import os
import sys
from pathlib import Path

import addon_utils
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

from qa import invariants  # noqa: E402

RUNS = Path(r"E:\Keshii\Dev\test-runs")
HARNESS = {
    "Nanally": RUNS / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend",
    "Mint": RUNS / "runs2" / "NTE_MINT_SWIMSUIT" / "Mint_result.blend",
    "Elyms": RUNS / "runs2" / "NTE_ELYMS" / "Elyms_result.blend",
    "Changli": RUNS / "WUTHERING_WAVES" / "Changli_result.blend",
    "Yvonne": RUNS / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend",
}
LIFT = 0.25            # m, foot_ik raised in rig space
MIN_FORWARD = 10.0     # cm the knee moves forward
MAX_SIDEWAYS = 2.0     # cm the knee moves sideways
MIN_THIGH = 0.88       # thigh length kept, ratio of rest
UP = Vector((0.0, 0.0, 1.0))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:400]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


def finish():
    failed = [name for name, ok in RESULTS if not ok]
    print("B28 %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
    sys.exit(1 if failed else 0)


invariants.enable_addon()
addon_utils.enable("rigify", default_set=True)
import setup_wizard  # noqa: E402

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)
try:
    from setup_wizard.kyoushvi import leg_hinge
except ImportError as error:
    leg_hinge = None
    check("S1 setup_wizard.kyoushvi.leg_hinge exists", False, error)


# ---------------------------------------------------------------- measuring
def rest_pose(rig):
    """IK on, every control at rest. In memory only: no file is saved."""
    data = rig.animation_data
    if data:
        data.action = None
        for track in data.nla_tracks:
            track.mute = True
    for bone in rig.pose.bones:
        bone.location = (0.0, 0.0, 0.0)
        bone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        bone.rotation_euler = (0.0, 0.0, 0.0)
        bone.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
        bone.scale = (1.0, 1.0, 1.0)
    for side in "LR":
        rig.pose.bones["thigh_parent." + side]["IK_FK"] = 0.0
    rig.update_tag()
    bpy.context.view_layer.update()


def ik_lift(rig):
    """{side: (forward cm, sideways cm, thigh length ratio)} after foot_ik is lifted LIFT m in rig space."""
    rest_pose(rig)
    bones = rig.pose.bones
    knee = {s: bones["ORG-shin." + s].head.copy() for s in "LR"}
    thigh = {s: bones["ORG-thigh." + s].length for s in "LR"}
    for side in "LR":
        foot_ik = bones["foot_ik." + side]
        foot_ik.matrix = Matrix.Translation((0.0, 0.0, LIFT)) @ foot_ik.matrix
        bpy.context.view_layer.update()
    out = {}
    for side in "LR":
        toe_way = rig.data.bones["ORG-foot." + side].matrix_local.col[1].xyz
        forward = Vector((toe_way.x, toe_way.y, 0.0)).normalized()
        moved = bones["ORG-shin." + side].head - knee[side]
        org = bones["ORG-thigh." + side]
        out[side] = (moved.dot(forward) * 100.0, moved.dot(UP.cross(forward)) * 100.0,
                     (org.tail - org.head).length / thigh[side])
    return out


def bends_forward(rig):
    out = ik_lift(rig)
    ok = all(f >= MIN_FORWARD and abs(s) <= MAX_SIDEWAYS and t >= MIN_THIGH for f, s, t in out.values())
    text = "; ".join("%s forward %+.1f cm, sideways %+.1f cm, thigh %.0f %%" % (side, f, s, t * 100.0)
                     for side, (f, s, t) in out.items())
    return ok, text


# ---------------------------------------------------------------- synthetic metarigs
def wipe():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for arm in list(bpy.data.armatures):
        bpy.data.armatures.remove(arm)


def metarig(forward=None, inward=0.0):
    """Rigify's human metarig in Edit Mode. forward=None keeps its legs; otherwise each knee sits on the hip-ankle
    line, `forward` m to the front and `inward` m toward the other leg, and the thigh/shin X axis points to +Y."""
    wipe()
    bpy.ops.object.armature_human_metarig_add()
    meta = bpy.context.active_object
    bpy.ops.object.mode_set(mode='EDIT')
    if forward is not None:
        edit = meta.data.edit_bones
        for side, outward in (("L", 1.0), ("R", -1.0)):
            thigh, shin = edit["thigh." + side], edit["shin." + side]
            knee = thigh.head.lerp(shin.tail, 0.48) + Vector((-outward * inward, -forward, 0.0))
            thigh.tail = knee
            shin.head = knee
            for bone in (thigh, shin):
                bone.align_roll(Vector((-1.0, 0.0, 0.0)))   # X along +Y: Expykit's roll on Elyms
    return meta


def frames(meta):
    return {b.name: (b.head.copy(), b.tail.copy(), round(b.roll, 6)) for b in meta.data.edit_bones}


def generate(meta):
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.pose.rigify_generate()
    return next(o for o in bpy.data.objects if o.type == 'ARMATURE' and o is not meta)


CASES = (("straight", 0.0, 0.0), ("0.3 mm forward (Elyms)", 0.0003, 0.0), ("knock-kneed 4 mm", 0.0, 0.004))

ok, text = bends_forward(generate(metarig(0.0003)))
check("S2 control: without leg_hinge the Elyms-like knee does not bend forward", not ok, text)

for index, (label, forward, inward) in enumerate(CASES if leg_hinge else (), start=3):
    meta = metarig(forward, inward)
    before = frames(meta)
    changed = leg_hinge.ensure_forward_knees(meta.data.edit_bones)
    after = frames(meta)
    hips_ankles = all((before[n][0] - after[n][0]).length < 1e-6 for n in ("thigh.L", "thigh.R")) and all(
        (before[n][1] - after[n][1]).length < 1e-6 for n in ("shin.L", "shin.R"))
    knee_moves = max((before["thigh." + s][1] - after["thigh." + s][1]).length for s in "LR")
    leg = (before["shin.L"][1] - before["thigh.L"][0]).length
    others = [n for n in before if n not in ("thigh.L", "thigh.R", "shin.L", "shin.R") and before[n] != after[n]]
    check("S%d %s: only the knee moves, by at most 1 %% of the leg" % (index, label),
          hips_ankles and not others and knee_moves <= 0.01 * leg and sorted(changed) == ["L", "R"],
          "knee moved %.1f mm of %.0f mm leg, other bones changed %s, sides %s"
          % (knee_moves * 1000, leg * 1000, others[:4], changed))
    ok, text = bends_forward(generate(meta))
    check("S%d %s: the IK knee bends forward" % (index, label), ok, text)

if leg_hinge:
    meta = metarig()
    before = frames(meta)
    changed = leg_hinge.ensure_forward_knees(meta.data.edit_bones)
    check("S6 knees that already bend forward (Rigify's metarig, like Nanally/Mint) are left exactly as they were",
          not changed and frames(meta) == before, changed)

source = (ROOT / "setup_wizard" / "character_rig_setup" / "nte_rig_script.py").read_text(encoding="utf-8")
check("S7 the NTE setup calls leg_hinge.ensure_forward_knees on the metarig", "leg_hinge.ensure_forward_knees(" in source)

# ---------------------------------------------------------------- harness characters
if os.environ.get("R28_SKIP_HARNESS") == "1":
    print("SKIP harness part (R28_SKIP_HARNESS=1)", flush=True)
else:
    for index, (name, path) in enumerate(HARNESS.items(), start=10):
        if not path.exists():
            check("H%d %s: harness result exists" % (index, name), False,
                  "%s missing: python E:/Keshii/Dev/test-runs/run_tests.py <case>" % path)
            continue
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        rig = next((o for o in bpy.data.objects if o.type == 'ARMATURE' and o.pose
                    and "thigh_parent.L" in o.pose.bones), None)
        if rig is None:
            check("H%d %s: a Rigify rig with legs" % (index, name), False, path)
            continue
        ok, text = bends_forward(rig)
        check("H%d %s: the IK knee bends forward" % (index, name), ok, text)

finish()
