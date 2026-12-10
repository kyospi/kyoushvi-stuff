# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-06 posing in the tab (UX-12, PRODUCT-10): IK/FK switch + snap, Show face keys, Pose pie, Animate menu.

Synthetic Rigify rig (human metarig + rigify_generate; the rig's own panel script is run so Rigify's snap operators
exist). Checks (spec docs/kyoushvi/specs/U-06.md):
  U06-1 posing module, operators on activity.Operator (E-03)
  U06-2 IK/FK switch of each arm and leg keeps the pose within 1 mm / 1 deg, both ways, at 24/30/60 fps (Auto-key
        on: the keyed pose holds after a frame change, the frame before is unchanged)
  U06-3 Snap (no switch) keeps the pose, switch values unchanged
  U06-4 one undo step per click
  U06-5 Auto-key off: no keys written; on: the switch is keyed CONSTANT
  U06-6 Show face keys selects / deselects the head bone, no animation data change
  U06-7 Body tab <= 12 default-open controls incl. the Pose row (U-02 U02-8), Pose row draws no ky_* property
  U06-8 the Pose Mode pie: 6 actions, one add-on keymap item, removed on unregister
  U06-9 the Animate menu in the 3D View header holds Make Dance (searchable with F3), removed on unregister

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_06_posing_blender.py
"""
import hashlib
import math
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="animate_u06_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")

KEEP_MM = 1.0      # brief U-06: the pose stays within 1 mm after the switch / snap
KEEP_DEG = 1.0     # brief U-06 / PRODUCT-10: and within 1 degree
BODY_MAX = 12      # U-02 U02-8: <= 12 default-open controls per tab
PIE_ACTIONS = 6    # brief U-06: the pie holds 6 actions

from qa import expected_red  # noqa: E402

GATE = expected_red.Gate(Path(__file__).name, out=lambda text: print(text, flush=True))


def check(name, ok, detail=""):
    GATE.check(name, ok, str(detail)[:400] if detail != "" else "")


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
addon_utils.enable("rigify", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402

check("U06-0 add-on loaded from this checkout", Path(setup_wizard.__file__).resolve().is_relative_to(ROOT),
      setup_wizard.__file__)

try:
    from setup_wizard.kyoushvi import posing
except ImportError as error:
    check("U06-1 setup_wizard.kyoushvi.posing exists", False, error)
    GATE.finish()
    raise SystemExit(1) from error
from setup_wizard.kyoushvi import activity, animate_sections, animate_ui, character, pose_library  # noqa: E402

if not posing.KYOUSHVI_OT_SwitchIKFK.is_registered:   # until the integrator adds posing to the part list
    posing.register()
OPS = [posing.KYOUSHVI_OT_SwitchIKFK, posing.KYOUSHVI_OT_SnapIKFK, posing.KYOUSHVI_OT_ShowFaceKeys]
check("U06-1 posing operators registered and built on activity.Operator (E-03), each with a bl_description",
      all(cls.is_registered and activity.is_captured(cls) and len(cls.bl_description) > 40 for cls in OPS),
      [(cls.__name__, cls.is_registered, activity.is_captured(cls)) for cls in OPS])


# ---------------------------------------------------------------- synthetic Rigify rig
def run_rig_script(rig):
    _rid, body = pose_library.rig_script(rig)
    if body:
        exec(compile(body, "%s_ui.py" % rig.name, "exec"), {"__name__": "__main__"})


def build_base():
    for coll in (bpy.data.objects, bpy.data.armatures, bpy.data.actions, bpy.data.texts):
        for item in list(coll):
            coll.remove(item)
    bpy.ops.object.armature_human_metarig_add()
    meta = bpy.context.active_object
    bpy.ops.pose.rigify_generate()
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o is not meta)
    data = meta.data
    bpy.data.objects.remove(meta, do_unlink=True)
    bpy.data.armatures.remove(data)
    rig.name = rig.data.name = "Hero"
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Hero"
    head = rig.pose.bones["head"]
    head["kyf_smile"] = 0.0        # a face slider on its home bone, with keys
    rig.keyframe_insert('pose.bones["head"]["kyf_smile"]', frame=1)
    head["kyf_smile"] = 0.7
    rig.keyframe_insert('pose.bones["head"]["kyf_smile"]', frame=12)
    path = WORK / "u06_base.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)
    return path


BASE = build_base()


def pose_ik_controls(rig):
    """Bend every limb away from rest with its IK controls (the starting state is IK)."""
    bones = rig.pose.bones
    for side, sign in ((".L", 1.0), (".R", -1.0)):
        hand = bones["hand_ik" + side]
        hand.location = Vector((0.05 * sign, -0.12, 0.18))
        hand.rotation_mode = "XYZ"
        hand.rotation_euler = Euler((0.3, 0.2 * sign, -0.25 * sign))
        foot = bones["foot_ik" + side]
        foot.location = Vector((0.04 * sign, -0.10, 0.14))
        foot.rotation_mode = "XYZ"
        foot.rotation_euler = Euler((-0.35, 0.1 * sign, 0.15 * sign))
    bpy.context.view_layer.update()


def open_base(fps=30, auto_key=True):
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = fps, 1.0
    scene.frame_start, scene.frame_end = 1, 100
    scene.frame_set(20)
    scene.tool_settings.use_keyframe_insert_auto = auto_key
    rig = bpy.data.objects["Hero"]
    run_rig_script(rig)
    character.pick(bpy.context, rig)
    bpy.context.view_layer.objects.active = rig
    pose_ik_controls(rig)
    return scene, rig


FK_NAMES = {"ARM": ("upper_arm_fk", "forearm_fk", "hand_fk"), "LEG": ("thigh_fk", "shin_fk", "foot_fk")}


def pose_fk_chain(rig, limb, frame=None):
    """Turn the FK bones of `limb` to a new pose (used while the limb is FK); keyed on `frame` when given."""
    side = "." + limb[-1]
    # an IK chain bends its middle bone on one axis only (Rigify: local X), so the FK pose bends it on X alone
    turns = ((0.35, 0.10, -0.20), (0.45, 0.0, 0.0), (0.20, 0.15, -0.10))
    for name, turn in zip(FK_NAMES[limb[:3]], turns):
        bone = rig.pose.bones[name + side]
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = Euler(turn)
        if frame is not None:
            bone.keyframe_insert("rotation_euler", frame=frame)
    bpy.context.view_layer.update()


ORG = {"ARM": ("ORG-upper_arm", "ORG-forearm", "ORG-hand"), "LEG": ("ORG-thigh", "ORG-shin", "ORG-foot", "ORG-toe")}


def limb_pose(rig, limb):
    side = "." + limb[-1]
    world = rig.matrix_world
    out = {}
    for name in ORG[limb[:3]]:
        bone = rig.pose.bones[name + side]
        matrix = world @ bone.matrix
        out[name] = (matrix.to_quaternion(), matrix.translation.copy(), (world @ bone.tail).copy())
    return out


def pose_change(before, after):
    """(largest move in mm, largest turn in degrees) between two limb_pose() results."""
    move = turn = 0.0
    for name, (q1, head1, tail1) in before.items():
        q2, head2, tail2 = after[name]
        turn = max(turn, math.degrees(2.0 * math.acos(min(1.0, abs(q1.dot(q2))))))
        move = max(move, (head1 - head2).length * 1000.0, (tail1 - tail2).length * 1000.0)
    return move, turn


ENDS = ("ORG-hand", "ORG-foot", "ORG-toe")   # where the hand / foot is (the wrist / ankle and beyond)


def ends_change(before, after):
    """(largest move in mm of the hand / foot bones, largest turn in degrees of any bone of the limb)."""
    move = pose_change({k: v for k, v in before.items() if k in ENDS}, {k: v for k, v in after.items() if k in ENDS})[0]
    return move, pose_change(before, after)[1]


def switch_value(rig, limb):
    return float(rig.pose.bones[posing.limbs(rig)[limb].switch]["IK_FK"])


def all_poses(rig):
    return {limb: limb_pose(rig, limb) for limb in posing.LIMBS}


def worst(before, after):
    pairs = [pose_change(before[limb], after[limb]) for limb in before]
    return max(p[0] for p in pairs), max(p[1] for p in pairs)


# ---------------------------------------------------------------- U06-2 switch keeps the pose (24/30/60 fps)
scene, rig = open_base()
found = posing.limbs(rig)
check("U06-2a the four limbs are read from the rig's own Rigify panel script (IK->FK and FK->IK snaps)",
      sorted(found) == sorted(posing.LIMBS) and all(limb.fk2ik and limb.ik2fk for limb in found.values()),
      {name: (limb.switch, bool(limb.fk2ik), bool(limb.ik2fk)) for name, limb in found.items()})

# FK -> IK (Rigify's IK->FK snap): Rigify's IK chain stretches a little whenever it bends (ik_stretch 0.1 on
# thigh_ik / MCH-shin_ik and their arm twins, a property of the rig, not of the snap). The hand / foot land on the
# FK place and every bone keeps its angle within the threshold; the knee / elbow sits a few mm off (measured and
# printed, see docs/kyoushvi/specs/U-06.md section 2). IK -> FK has no such stretch: there the whole limb is checked.
for fps in (24, 30, 60):
    scene, rig = open_base(fps=fps)
    results = {}
    knee_mm = 0.0
    for limb in posing.LIMBS:
        scene.frame_set(19)
        frame19 = limb_pose(rig, limb)
        scene.frame_set(20)
        before = limb_pose(rig, limb)
        done = bpy.ops.kyoushvi.switch_ik_fk(limb=limb)
        to_fk = pose_change(before, limb_pose(rig, limb))
        fk_ok = done == {"FINISHED"} and switch_value(rig, limb) == 1.0
        scene.frame_set(21)
        scene.frame_set(20)
        held_fk = pose_change(before, limb_pose(rig, limb))
        scene.frame_set(19)
        frame19_after = pose_change(frame19, limb_pose(rig, limb))
        scene.frame_set(20)
        pose_fk_chain(rig, limb, frame=20)     # the user's new FK pose, keyed as Auto-key would
        before_back = limb_pose(rig, limb)
        done_back = bpy.ops.kyoushvi.switch_ik_fk(limb=limb)
        to_ik = ends_change(before_back, limb_pose(rig, limb))
        knee_mm = max(knee_mm, pose_change(before_back, limb_pose(rig, limb))[0])
        ik_ok = done_back == {"FINISHED"} and switch_value(rig, limb) == 0.0
        scene.frame_set(21)
        scene.frame_set(20)
        held_ik = ends_change(before_back, limb_pose(rig, limb))
        results[limb] = (fk_ok, ik_ok, to_fk, held_fk, frame19_after, to_ik, held_ik)
    moves = [m for r in results.values() for m, _t in r[2:]]
    turns = [t for r in results.values() for _m, t in r[2:]]
    ok = all(r[0] and r[1] for r in results.values()) and max(moves) <= KEEP_MM and max(turns) <= KEEP_DEG
    check("U06-2 at %d fps every arm and leg switches IK->FK (whole limb) and FK->IK (hand/foot) keeping the pose "
          "(<= %.0f mm, every bone <= %.0f deg; keyed pose holds after a frame change; frame before unchanged)"
          % (fps, KEEP_MM, KEEP_DEG), ok,
          "max %.4f mm %.4f deg; %s" % (max(moves), max(turns), {
              k: (r[0], r[1]) + tuple("%.3fmm/%.3fdeg" % p for p in r[2:]) for k, r in results.items()}))
    print("U06-2 measured at %d fps: IK->FK whole limb %.4f mm; FK->IK hand/foot %.4f mm; any bone %.4f deg; "
          "knee/elbow after FK->IK %.2f mm (Rigify IK stretch)" % (
              fps, max(m for r in results.values() for m, _t in r[2:5]),
              max(m for r in results.values() for m, _t in r[5:]), max(turns), knee_mm))

# ---------------------------------------------------------------- U06-3 snap without switching
scene, rig = open_base()
before = all_poses(rig)
switches = {limb: switch_value(rig, limb) for limb in posing.LIMBS}
done = bpy.ops.kyoushvi.snap_ik_fk(limb="ALL")
move, turn = worst(before, all_poses(rig))
switches_after = {limb: switch_value(rig, limb) for limb in posing.LIMBS}
# after the snap the FK chain sits where IK has the limb: flipping the switch by hand now shows the same pose
for limb in posing.LIMBS:
    rig.pose.bones[posing.limbs(rig)[limb].switch]["IK_FK"] = 1.0
bpy.context.view_layer.update()
move_fk, turn_fk = worst(before, all_poses(rig))
check("U06-3 Snap matches the hidden chain to the pose without switching (both chains within 1 mm / 1 deg)",
      done == {"FINISHED"} and move <= KEEP_MM and turn <= KEEP_DEG and move_fk <= KEEP_MM and turn_fk <= KEEP_DEG
      and switches_after == switches,
      "pose %.4f mm %.4f deg; FK chain %.4f mm %.4f deg; %s" % (move, turn, move_fk, turn_fk, switches_after))

# ---------------------------------------------------------------- U06-4 one undo step per click
scene, rig = open_base(auto_key=True)
bpy.ops.ed.undo_push(message="U06 before switch")
before = limb_pose(rig, "ARM_L")
done = bpy.ops.kyoushvi.switch_ik_fk("EXEC_DEFAULT", True, limb="ARM_L")   # a click: with its undo step
switched = float(bpy.data.objects["Hero"].pose.bones["upper_arm_parent.L"]["IK_FK"])
bpy.ops.ed.undo()
rig = bpy.data.objects["Hero"]
after_undo = float(rig.pose.bones["upper_arm_parent.L"]["IK_FK"])
undo_move, undo_turn = pose_change(before, limb_pose(rig, "ARM_L"))
curves = [c.data_path for c in posing.keyops.fcurves(rig) if "upper_arm_parent" in c.data_path]
check("U06-4 one Ctrl+Z undoes a whole switch click (switch, snap and keys)",
      done == {"FINISHED"} and switched == 1.0 and after_undo == 0.0 and undo_move <= KEEP_MM and not curves,
      "switched=%s after_undo=%s move=%.4f mm curves=%s" % (switched, after_undo, undo_move, curves))

# ---------------------------------------------------------------- U06-5 Auto-key decides the keys
scene, rig = open_base(auto_key=False)
curves_before = sorted((c.data_path, c.array_index) for c in posing.keyops.fcurves(rig))
done = bpy.ops.kyoushvi.switch_ik_fk(limb="LEG_R")
curves_after = sorted((c.data_path, c.array_index) for c in posing.keyops.fcurves(rig))
check("U06-5a Auto-key off: the switch writes no keys",
      done == {"FINISHED"} and switch_value(rig, "LEG_R") == 1.0 and curves_after == curves_before,
      sorted(set(curves_after) - set(curves_before))[:8])
scene, rig = open_base(auto_key=True)
done = bpy.ops.kyoushvi.switch_ik_fk(limb="LEG_R")
SWITCH_PATH = 'pose.bones["thigh_parent.R"]["IK_FK"]'
curve = next((c for c in posing.keyops.fcurves(rig) if c.data_path == SWITCH_PATH), None)
points = sorted((p.co.x, p.co.y, p.interpolation) for p in curve.keyframe_points) if curve else []
check("U06-5b Auto-key on: the switch is keyed CONSTANT on this frame, its old value on the frame before",
      done == {"FINISHED"} and points == [(19.0, 0.0, "CONSTANT"), (20.0, 1.0, "CONSTANT")], points)


# ---------------------------------------------------------------- U06-6 Show face keys
def anim_hash(rig):
    digest = hashlib.sha1()
    for c in sorted(posing.keyops.fcurves(rig), key=lambda c: (c.data_path, c.array_index)):
        digest.update(("%s%d" % (c.data_path, c.array_index)).encode())
        for p in c.keyframe_points:
            digest.update(("%.6f,%.6f" % tuple(p.co)).encode())
    return digest.hexdigest()


scene, rig = open_base(auto_key=False)
hash_before = anim_hash(rig)
switches = {limb: switch_value(rig, limb) for limb in posing.LIMBS}
on = bpy.ops.kyoushvi.show_face_keys()
head_on = rig.pose.bones["head"].select
shown_on = posing.face_keys_shown(bpy.context)
off = bpy.ops.kyoushvi.show_face_keys()
head_off = rig.pose.bones["head"].select
shown_off = posing.face_keys_shown(bpy.context)
check("U06-6 Show face keys selects the head (face slider home) in Pose Mode, a second click lets it go, and no "
      "animation data changes",
      on == {"FINISHED"} and off == {"FINISHED"} and head_on and shown_on and not head_off and not shown_off
      and rig.mode == "POSE" and anim_hash(rig) == hash_before
      and switches == {limb: switch_value(rig, limb) for limb in posing.LIMBS},
      (on, off, head_on, shown_on, head_off, shown_off, rig.mode))


# ---------------------------------------------------------------- U06-7 Body tab budget (U-02 U02-8)
class Recorder:
    """A fake UILayout that counts controls drawn before a More fold, like the U-02 budget check."""

    def __init__(self, log=None, in_more=False):
        self.log = log if log is not None else {"before_more": 0, "ops": [], "props": [], "labels": []}
        self.in_more = in_more

    def _count(self):
        if not self.in_more:
            self.log["before_more"] += 1

    def operator(self, idname, text=None, **_kw):
        self.log["ops"].append((idname, text, self.in_more))
        self._count()
        return _Props()

    def prop(self, _data, name, **_kw):
        self.log["props"].append((name, self.in_more))
        self._count()

    def prop_enum(self, _data, name, _value, **_kw):
        self.log["props"].append((name, self.in_more))
        self._count()

    def popover(self, *_a, **_kw):
        self._count()

    def menu(self, menu, text=None, **_kw):
        self.log["ops"].append(("menu:" + menu, text, self.in_more))
        self._count()

    def template_icon_view(self, *_a, **_kw):
        self._count()

    def template_list(self, *_a, **_kw):
        self._count()

    def label(self, text="", **_kw):
        self.log["labels"].append(text)

    def panel(self, _idname, default_closed=False):
        return Recorder(self.log, self.in_more), None   # More stays closed

    def menu_pie(self):
        return self

    def __getattr__(self, _name):
        def child(*_a, **_kw):
            return Recorder(self.log, self.in_more)
        return child


class _Props:
    def __setattr__(self, _name, _value):
        pass


class _Panel:
    def __init__(self, layout):
        self.layout = layout


scene, rig = open_base()
animate_ui.show_tab(bpy.context, "BODY")
bpy.context.window_manager.ky_motion_kind = "WALK"
top = Recorder()
animate_ui.KYOUSHVI_PT_Animate.draw(_Panel(top), bpy.context)
bar = Recorder()
posing.draw_bar(bar, bpy.context)
bar_ops = [op for op, _t, _m in bar.log["ops"]]
in_top = bool(bar_ops) and all(any(op == idname for idname, _t, _m in top.log["ops"]) for op in bar_ops)
sections = 0
detail = {"Pose row": bar.log["before_more"]}
for cls in animate_sections.SECTIONS_BY_TAB["BODY"]:
    if "DEFAULT_CLOSED" in getattr(cls, "bl_options", set()):
        continue
    rec = Recorder()
    cls.draw(_Panel(rec), bpy.context)
    detail[cls.bl_idname] = rec.log["before_more"]
    sections += rec.log["before_more"]
body_total = bar.log["before_more"] + sections
check("U06-7a the Pose row is drawn first in the Body tab (top bar) with Pose Character, the IK/FK switches, Snap "
      "and Show face keys",
      in_top and bar_ops[0] == "kyoushvi.pose_character" and "kyoushvi.switch_ik_fk" in bar_ops
      and "kyoushvi.snap_ik_fk" in bar_ops and "kyoushvi.show_face_keys" in bar_ops, (in_top, bar_ops))
check("U06-7b Body tab <= %d default-open controls counting the Pose row (U-02 U02-8)" % BODY_MAX,
      body_total <= BODY_MAX, "%d %s" % (body_total, detail))
print("U06-7 Body tab default-open controls: %d (%s)" % (body_total, detail))
check("U06-7c the Pose row draws no ky_* property (each ky_* stays in one panel, U02-10)",
      not [name for name, _m in bar.log["props"] if name.startswith("ky_")], bar.log["props"])
animate_ui.show_tab(bpy.context, "FACE")
other = Recorder()
animate_ui.KYOUSHVI_PT_Animate.draw(_Panel(other), bpy.context)
check("U06-7d the Pose row shows only on the Body tab",
      not any(op == "kyoushvi.switch_ik_fk" for op, _t, _m in other.log["ops"]), other.log["ops"])
animate_ui.show_tab(bpy.context, "CHARACTER")


# ---------------------------------------------------------------- U06-8 pie, U06-9 menu
def pie_items():
    kc = bpy.context.window_manager.keyconfigs.addon
    found = []
    for km in kc.keymaps if kc else ():
        for item in km.keymap_items:
            if item.idname == "wm.call_menu_pie" and getattr(item.properties, "name", "") == posing.PIE_MENU:
                found.append((km.name, item.type, item.shift, item.ctrl, item.alt))
    return found


def header_has_menu():
    funcs = getattr(bpy.types.VIEW3D_MT_editor_menus, "_dyn_ui_initialize", lambda: [])()
    return posing.draw_header_menu in funcs


pie = Recorder()
bpy.types.KYOUSHVI_MT_pose_pie.draw(_Panel(pie), bpy.context)
pie_ops = [op for op, _t, _m in pie.log["ops"]]
EXPECTED_PIE = {"kyoushvi.switch_ik_fk", "kyoushvi.snap_ik_fk", "kyoushvi.hands_relax", "kyoushvi.face_zero",
                "anim.keyframe_insert"}
check("U06-8a the Pose Mode pie holds %d actions (IK/FK arm, IK/FK leg, Snap, Relax Hands, Neutral face, Key "
      "selected)" % PIE_ACTIONS, len(pie_ops) == PIE_ACTIONS and EXPECTED_PIE <= set(pie_ops), pie.log["ops"])
items = pie_items()
check("U06-8b one hotkey in the add-on keymap (Pose)", len(items) == 1 and items[0][0] == "Pose", items)
SRC = Path(posing.__file__).read_text(encoding="utf-8")
check("U06-8c posing never saves preferences (the hotkey is never written to userpref.blend)",
      "save_userpref" not in SRC and "keyconfigs.user" not in SRC)
menu = Recorder()
bpy.types.KYOUSHVI_MT_animate.draw(_Panel(menu), bpy.context)
menu_ops = [op for op, _t, _m in menu.log["ops"]]
make_dance = bpy.ops.kyoushvi.make_bounce.get_rna_type().name
check("U06-9a the Animate menu sits in the 3D View header and holds Make Dance (F3 menu search finds it)",
      header_has_menu() and "kyoushvi.make_bounce" in menu_ops and make_dance == "Make Dance"
      and {"kyoushvi.make_walk_cycle", "kyoushvi.make_idle"} <= set(menu_ops), (header_has_menu(), menu_ops))

posing.unregister()
gone = (not pie_items() and not header_has_menu() and not hasattr(bpy.types, "KYOUSHVI_MT_pose_pie")
        and not hasattr(bpy.types, "KYOUSHVI_MT_animate") and not posing.KYOUSHVI_OT_SwitchIKFK.is_registered)
posing.register()
back = len(pie_items()) == 1 and header_has_menu() and posing.KYOUSHVI_OT_SwitchIKFK.is_registered
check("U06-9b unregister removes the pie, its hotkey, the header menu and the operators; register adds them once",
      gone and back, (gone, back, pie_items()))

GATE.finish()
