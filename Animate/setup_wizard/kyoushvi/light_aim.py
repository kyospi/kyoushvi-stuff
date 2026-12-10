# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Turn and Height sliders for the character's light (X-14, Kyoushvi 4 Dec 2026, "Ya, buatkan").

The shaders read the light direction from the character's `Light` empty: AKE and NoTables from LC - LF (its
children), XIYAG's Sun from LC towards LF (B-41), Fast preview from the empty's -Z. Turning that empty with R needs
the right axis (in front view R turns it around its own direction, so nothing changes). These sliders aim it in
plain terms instead: Turn = from which side (0 front, + from the right of the frame, as the Shot preset Right),
Height = from how high (+ from above).

The sliders read the empty every time they are drawn, so they always show the real direction, also after the empty
was turned by hand. Such properties cannot be keyed, so setting them keys the empty's rotation when Auto Keying is
on or the rotation is already animated, and the key button beside them keys it at this frame.
Spec: docs/kyoushvi/specs/X-14.md.
"""
import math

import bpy
from mathutils import Matrix, Vector

from setup_wizard.kyoushvi import activity, shot_extras
from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi.activity import Operator
from setup_wizard.kyoushvi.anim_utils import action_fcurves

MAX_HEIGHT = math.radians(89.0)      # straight up or down has no side: Turn would mean nothing there
_ROTATION_PATHS = {"QUATERNION": "rotation_quaternion", "AXIS_ANGLE": "rotation_axis_angle"}


def lights(scene, rig):
    return shot_extras.light_objects(scene, rig) if rig is not None else []


def has_light(scene, rig):
    return bool(lights(scene, rig))


def _child_point(light, name):
    """World position of the light's child `name` (LC / LF), from the light's matrix as it is now."""
    child = next((c for c in light.children if c.name.split(".")[0] == name), None)
    if child is None:
        return None
    return (light.matrix_world @ child.matrix_parent_inverse @ child.matrix_basis).translation


def direction(light):
    """World direction towards the light: LC - LF when the empty has them (what AKE reads), else its -Z."""
    lc, lf = _child_point(light, "LC"), _child_point(light, "LF")
    if lc is not None and lf is not None and (lc - lf).length > 1e-6:
        return (lc - lf).normalized()
    return -light.matrix_world.to_3x3().normalized().col[2]


def turn_height(vector):
    """(turn, height) in radians of a direction towards the light."""
    turn = math.atan2(vector.x, -vector.y) if abs(vector.x) + abs(vector.y) > 1e-9 else 0.0
    return turn, math.asin(max(-1.0, min(1.0, vector.z)))


def _vector(turn, height):
    return Vector((math.sin(turn) * math.cos(height), -math.cos(turn) * math.cos(height), math.sin(height)))


def aim(light, turn=None, height=None):
    """Turn the light empty about its own origin so the light comes from `turn` / `height` (radians; None keeps)."""
    now = direction(light)
    old_turn, old_height = turn_height(now)
    turn = old_turn if turn is None else turn
    height = old_height if height is None else max(-MAX_HEIGHT, min(MAX_HEIGHT, height))
    spin = Matrix.Rotation(turn - old_turn, 4, "Z")          # Turn: around the world's up axis
    turned = (spin.to_3x3() @ now).normalized()
    tilt = turned.rotation_difference(_vector(turn, height)).to_matrix().to_4x4()   # Height: a level axis
    pivot = light.matrix_world.translation.copy()
    old_euler = light.rotation_euler.copy()
    light.matrix_world = Matrix.Translation(pivot) @ tilt @ spin @ Matrix.Translation(-pivot) @ light.matrix_world
    if light.rotation_mode not in _ROTATION_PATHS:            # no 360 degree jumps between keys
        light.rotation_euler = light.matrix_basis.to_3x3().normalized().to_euler(light.rotation_mode, old_euler)


def _rotation_path(light):
    return _ROTATION_PATHS.get(light.rotation_mode, "rotation_euler")


def is_animated(light):
    """True when the empty's rotation is keyed: a rotation set without a key snaps back on the next frame."""
    path = _rotation_path(light)
    return any(curve.data_path == path for curve in action_fcurves(light))


def key(scene, light):
    light.keyframe_insert(_rotation_path(light), frame=scene.frame_current)


def key_direction(scene, rig):
    """Key the rotation of the character's light empties at this frame. Returns their names."""
    found = lights(scene, rig)
    for light in found:
        key(scene, light)
    return [light.name for light in found]


def _set(rig, turn=None, height=None):
    scene = bpy.context.scene
    for light in lights(scene, rig):
        must_key = scene.tool_settings.use_keyframe_insert_auto or is_animated(light)
        aim(light, turn, height)
        if must_key:      # a set value on an animated rotation would snap back on the next frame
            key(scene, light)


def _read(rig, index):
    found = lights(bpy.context.scene, rig)
    return turn_height(direction(found[0]))[index] if found else 0.0


def _get_turn(rig):
    return _read(rig, 0)


def _set_turn(rig, value):
    _set(rig, turn=value)


def _get_height(rig):
    return _read(rig, 1)


def _set_height(rig, value):
    _set(rig, height=value)


class KYOUSHVI_OT_KeyLightDirection(Operator):
    bl_idname = "kyoushvi.key_light_direction"
    bl_label = "Key Light Direction"
    bl_description = ("Save where the light comes from at this frame (a keyframe on the Light empty), so the light "
                      "can move during the animation")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return has_light(context.scene, pm.current_rig(context))

    def execute(self, context):
        names = key_direction(context.scene, pm.current_rig(context))
        self.report({"INFO"}, "Light direction keyed at frame %d (%s)" % (context.scene.frame_current,
                                                                           ", ".join(names)))
        return {"FINISHED"}


def draw(layout, context, rig):
    """The Light row of the Character card: Turn, Height and the key button."""
    from setup_wizard.kyoushvi import animate_sections   # the sidebar's per-redraw memo (X-03); it imports the UI
    shown = animate_sections._memo(("light_aim", animate_sections._draw_epoch, rig.as_pointer()),
                                   lambda: has_light(context.scene, rig))
    if not shown:
        note = layout.column()
        note.enabled = False
        activity.draw_wrapped(note, context, "LIGHT_SUN", "Light: this character has no Light empty to aim")
        return
    row = layout.row(align=True)
    row.label(text="", icon="LIGHT_SUN")
    row.prop(rig, "ky_light_turn", text="Turn")
    row.prop(rig, "ky_light_height", text="Height")
    row.operator(KYOUSHVI_OT_KeyLightDirection.bl_idname, text="", icon="KEY_HLT")


_CLASSES = (KYOUSHVI_OT_KeyLightDirection,)


def register():
    bpy.types.Object.ky_light_turn = bpy.props.FloatProperty(
        name="Light Turn", subtype="ANGLE", min=-math.pi, max=math.pi, get=_get_turn, set=_set_turn,
        description="From which side the light comes: 0 is from the front, more is from the right of the frame, "
                    "less from the left, 180 from behind. Turns the Light empty")
    bpy.types.Object.ky_light_height = bpy.props.FloatProperty(
        name="Light Height", subtype="ANGLE", min=-math.pi / 2, max=math.pi / 2, get=_get_height,
        set=_set_height,
        description="From how high the light comes: 0 is level, more is from above, less from below. Turns the "
                    "Light empty")
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    for name in ("ky_light_turn", "ky_light_height"):
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
