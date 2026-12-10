# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""W-11 Rotate Sphere: one click turns on Blender's own rotate gizmo for posing, a second click puts things back.

Synthetic armature picked as the Animate character (no Rigify needed: the button only changes viewport tool
settings). Checks (spec docs/kyoushvi/specs/W-11.md):
  W11-1 operator kyoushvi.rotate_sphere on activity.Operator (E-03) with a bl_description
  W11-2 poll: off in Object Mode, on in Pose Mode on the character
  W11-3 on: tool builtin.rotate, orientation Gimbal for an Euler bone / Local for a quaternion bone, pivot
        Individual Origins, gizmos shown in every 3D View of the screen; rotate_sphere_on() says so
  W11-4 off: tool, orientation, pivot and gizmo flags back to what they were before; also after the rotate tool
        was left by hand in between (4b)
  W11-5 the pose, keyframes and selection are untouched (0 change)
  W11-6 Poses & library holds the button (depressed while on) and, while on, the Local / Gimbal choice; the Pose
        row is unchanged (U02-8: Body tab <= 12 default-open controls)

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/w11_rotate_sphere_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="animate_w11_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")

from qa import expected_red  # noqa: E402

GATE = expected_red.Gate(Path(__file__).name, out=lambda text: print(text, flush=True))


def check(name, ok, detail=""):
    GATE.check(name, ok, str(detail)[:400] if detail != "" else "")


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402

check("W11-0 add-on loaded from this checkout", Path(setup_wizard.__file__).resolve().is_relative_to(ROOT),
      setup_wizard.__file__)

from setup_wizard.kyoushvi import activity, animate_sections, animate_ui, character, posing  # noqa: E402

OP = getattr(posing, "KYOUSHVI_OT_RotateSphere", None)
if OP is None:
    check("W11-1 posing.KYOUSHVI_OT_RotateSphere exists", False, "missing")
    GATE.finish()
    raise SystemExit(1)
if not posing.KYOUSHVI_OT_SwitchIKFK.is_registered:
    posing.register()
check("W11-1 kyoushvi.rotate_sphere registered on activity.Operator with a bl_description",
      OP.is_registered and activity.is_captured(OP) and OP.bl_idname == "kyoushvi.rotate_sphere"
      and len(OP.bl_description) > 40, (OP.is_registered, activity.is_captured(OP)))

# ---------------------------------------------------------------- scene: one armature, two bones, a key
context = bpy.context
scene = context.scene
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.object.armature_add()
rig = context.object
rig.name = "Hero"
rig["gacha_game"] = "WUTHERING_WAVES"
rig["gacha_character"] = "Hero"
bpy.ops.object.mode_set(mode="EDIT")
child = rig.data.edit_bones.new("Arm")
child.head, child.tail = (0, 0, 1), (0, 0, 2)
child.parent = rig.data.edit_bones["Bone"]
bpy.ops.object.mode_set(mode="POSE")
character.pick(context, rig)
euler_bone, quat_bone = rig.pose.bones["Arm"], rig.pose.bones["Bone"]
euler_bone.rotation_mode = "XYZ"
euler_bone.rotation_euler = (0.3, 0.1, -0.2)
quat_bone.rotation_quaternion = (0.9, 0.1, 0.2, 0.1)
rig.keyframe_insert('pose.bones["Arm"].rotation_euler', frame=1)
rig.data.bones.active = rig.data.bones["Arm"]
for bone in rig.pose.bones:
    bone.select = bone.name == "Arm"

views = [area.spaces.active for area in context.screen.areas if area.type == "VIEW_3D"]
slot = scene.transform_orientation_slots[0]
tools = scene.tool_settings


def tool_id():
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    return tool.idname if tool is not None else None


def state():
    return (tool_id(), slot.type, tools.transform_pivot_point,
            tuple((space.show_gizmo, space.show_gizmo_tool) for space in views))


def key_points():
    action = rig.animation_data.action
    if hasattr(action, "fcurves"):
        curves = list(action.fcurves)
    else:
        curves = [fc for layer in action.layers for strip in layer.strips for bag in strip.channelbags
                  for fc in bag.fcurves]
    return [tuple(point.co) for fc in curves for point in fc.keyframe_points]


def pose_snapshot():
    return ([tuple(b.rotation_euler) + tuple(b.rotation_quaternion) + tuple(b.location) for b in rig.pose.bones],
            key_points(), [b.select for b in rig.pose.bones])


# A starting state unlike the one the button sets, so the restore is visible.
bpy.ops.wm.tool_set_by_id(name="builtin.move", space_type="VIEW_3D")
slot.type = "VIEW"
tools.transform_pivot_point = "MEDIAN_POINT"
for space in views:
    space.show_gizmo, space.show_gizmo_tool = True, False
before, pose_before = state(), pose_snapshot()

# ---------------------------------------------------------------- W11-2 poll
bpy.ops.object.mode_set(mode="OBJECT")
off_in_object = not bpy.ops.kyoushvi.rotate_sphere.poll()
bpy.ops.object.mode_set(mode="POSE")
check("W11-2 off in Object Mode, on in Pose Mode", off_in_object and bpy.ops.kyoushvi.rotate_sphere.poll(),
      (off_in_object,))

# ---------------------------------------------------------------- W11-3 on (Euler bone active -> Gimbal)
result = bpy.ops.kyoushvi.rotate_sphere()
on = state()
check("W11-3 on: rotate tool, Gimbal for an Euler bone, Individual Origins, gizmos shown, is on",
      result == {"FINISHED"} and on[0] == "builtin.rotate" and on[1] == "GIMBAL"
      and on[2] == "INDIVIDUAL_ORIGINS" and all(flags == (True, True) for flags in on[3])
      and posing.rotate_sphere_on(context), (result, on))

# ---------------------------------------------------------------- W11-4 off
bpy.ops.kyoushvi.rotate_sphere()
check("W11-4 off: tool, orientation, pivot and gizmos back to before", state() == before
      and not posing.rotate_sphere_on(context), (state(), before))

# quaternion bone active -> Local
rig.data.bones.active = rig.data.bones["Bone"]
bpy.ops.kyoushvi.rotate_sphere()
check("W11-3b on: Local for a quaternion bone", slot.type == "LOCAL", slot.type)
bpy.ops.kyoushvi.rotate_sphere()
rig.data.bones.active = rig.data.bones["Arm"]

# the rotate tool left by hand while on: the next on / off still puts back the state from before the first click
bpy.ops.kyoushvi.rotate_sphere()
bpy.ops.wm.tool_set_by_id(name="builtin.select_box", space_type="VIEW_3D")
bpy.ops.kyoushvi.rotate_sphere()
bpy.ops.kyoushvi.rotate_sphere()
after_manual = state()
check("W11-4b tool left by hand: orientation, pivot and gizmos from before the first click come back",
      after_manual[1:] == before[1:] and after_manual[0] == "builtin.select_box", (after_manual, before))
bpy.ops.wm.tool_set_by_id(name="builtin.move", space_type="VIEW_3D")

# ---------------------------------------------------------------- W11-5 nothing else changes
check("W11-5 pose, keys and selection untouched", pose_snapshot() == pose_before)


# ---------------------------------------------------------------- W11-6 the button in Poses & library
class Recorder:
    def __init__(self):
        self.log = {"ops": [], "props": []}

    def __getattr__(self, name):
        return lambda *args, **kwargs: self

    def row(self, *args, **kwargs):
        return self

    def column(self, *args, **kwargs):
        return self

    def panel(self, *args, **kwargs):
        return self, None   # the "More" sub-panel stays closed

    def operator(self, idname, *args, **kwargs):
        self.log["ops"].append((idname, kwargs.get("depress", False)))
        return type("Props", (), {})()

    def prop_enum(self, data, prop, value, *args, **kwargs):
        self.log["props"].append((prop, value))
        return self

    def prop(self, data, prop, *args, **kwargs):
        self.log["props"].append((prop, None))
        return self


def draw(draw_function):
    layout = Recorder()
    draw_function(layout, context)
    return layout.log["ops"], layout.log["props"]


animate_ui.open_tab = lambda _context: "BODY"
off_ops, _props = draw(animate_sections.draw_library)
bpy.ops.kyoushvi.rotate_sphere()
on_ops, on_props = draw(animate_sections.draw_library)
bar_ops, _props = draw(posing.draw_bar)
bpy.ops.kyoushvi.rotate_sphere()
check("W11-6 Poses & library: the button (depressed while on) and Local / Gimbal while on",
      ("kyoushvi.rotate_sphere", False) in off_ops and ("kyoushvi.rotate_sphere", True) in on_ops
      and ("type", "LOCAL") in on_props and ("type", "GIMBAL") in on_props, (off_ops, on_ops, on_props))
check("W11-6 the Pose row stays as it was (U02-8: Body tab <= 12 default-open controls)",
      all(op != "kyoushvi.rotate_sphere" for op, _depress in bar_ops), bar_ops)

GATE.finish()
