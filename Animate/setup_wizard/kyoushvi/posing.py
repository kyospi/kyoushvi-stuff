# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Posing without leaving the Animate tab (U-06, audit UX-12 / PRODUCT-10).

- IK/FK switch per arm and leg that keeps the pose: Rigify's own snap buttons of the rig (read from the rig's panel
  script, like pose_library.ik_snaps), then the rig's IK_FK switch. IK -> FK: `pose.rigify_generic_snap_<rig id>`
  (the "FK->IK" button: the FK bones go where IK has the limb). FK -> IK: `pose.rigify_limb_ik2fk_<rig id>`
  (the "IK->FK" button: the IK controls go where FK has the limb). One click = one undo step. With Auto-key on the
  switch is keyed CONSTANT on this frame and its old value on the frame before (that frame keeps its pose), and
  Rigify's snap keys the controls it moved; with Auto-key off nothing is keyed (autokey.is_on).
- Snap: the hidden chain of each limb is matched to the visible pose, the switch stays.
- Show face keys: selects / lets go the bone that holds the face sliders (slider_home), so their keys show in the
  Dope Sheet and Timeline. No animation data changes.
- The Pose row (draw_bar): first in the Body tab, drawn by the top bar while Body is open.
- A Pose Mode pie (Shift+Q, add-on keymap only) and an Animate menu in the 3D View header (F3 menu search finds
  its Make buttons, e.g. "Dance" finds Make Dance).
API: LIMBS; limbs(rig) -> {key: Limb}; is_fk(rig, limb); switch(context, rig, keys) / snap(context, rig, keys) ->
     Done; face_keys_shown(context); draw_bar(layout, context); draw_header_menu; PIE_MENU. Spec:
     docs/kyoushvi/specs/U-06.md.
"""
import json
import re

import bpy

from setup_wizard.kyoushvi import activity, autokey, keyops, pose_library, slider_home
from setup_wizard.kyoushvi import performance_mode as pm
from setup_wizard.kyoushvi.activity import Operator

LIMBS = ("ARM_L", "ARM_R", "LEG_L", "LEG_R")
LABELS = {"ARM_L": "Arm L", "ARM_R": "Arm R", "LEG_L": "Leg L", "LEG_R": "Leg R"}
SWITCH_PROP = pose_library.SWITCH_PROP       # "IK_FK": 0 = IK, 1 = FK (Rigify)
KEEP_DEGREES = 1.0                           # U-06 / PRODUCT-10: a switch keeps the pose within this
PIE_MENU = "KYOUSHVI_MT_pose_pie"
HOTKEY = ("Q", {"shift": True})              # Shift+Q in Pose Mode: free in Blender 5.2's default keymap

_FK2IK_OPERATOR = "rigify_generic_snap_"
_FK2IK_CALL = re.compile(r"operator\('pose\.%s([A-Za-z0-9_]+)'[^\n]*\n((?:[ \t]*props\.\w+ = '[^\n]*'\n)+)"
                         % _FK2IK_OPERATOR)
_PROP = re.compile(r"props\.(\w+) = '([^\n]*)'")
_SIDE = re.compile(r"[._ -]([LR])$", re.I)


class Limb:
    """One arm or leg: its switch bone, Rigify's IK->FK snap (pose_library.Snap) and FK->IK snap (operator id,
    properties)."""

    def __init__(self, key, ik2fk, fk2ik):
        self.key, self.ik2fk, self.fk2ik = key, ik2fk, fk2ik
        self.switch = ik2fk.switch

    def fk2ik_operator(self):
        return self.fk2ik[0] if self.fk2ik else ""


def _limb_key(switch):
    side = _SIDE.search(switch)
    if side is None:
        return ""
    name = switch.lower()
    part = "ARM" if "arm" in name else "LEG" if ("thigh" in name or "leg" in name) else ""
    return "%s_%s" % (part, side.group(1).upper()) if part else ""


def _fk2ik_snaps(rig_id, body):
    """{first FK bone: (operator id, properties)} of the rig's FK->IK buttons."""
    found = {}
    for operator_id, block in _FK2IK_CALL.findall(body or ""):
        if operator_id != rig_id:
            continue
        values = dict(_PROP.findall(block))
        try:
            output = json.loads(values.get("output_bones") or "[]")
        except ValueError:
            output = []   # a button this version cannot read: that limb gets no switch (said on the click)
        if output and values.get("input_bones"):
            found.setdefault(output[0], (_FK2IK_OPERATOR + rig_id, values))
    return found


_cache = {}


def limbs(rig):
    """{"ARM_L"...: Limb} for the arms and legs of `rig` that have both Rigify snap buttons in the rig's panel
    script. Empty for a rig without one. Read once per rig (draws stay cheap)."""
    if rig is None or rig.type != "ARMATURE":
        return {}
    rig_id = str(rig.data.get("rig_id", "") or "")
    key = (rig.name, rig_id, len(bpy.data.texts))
    if key in _cache:
        return _cache[key]
    found = {}
    if rig_id:
        _rid, body = pose_library.rig_script(rig)
        backwards = _fk2ik_snaps(rig_id, body)
        for switch, snap in pose_library.ik_snaps(rig).items():
            name = _limb_key(switch)
            fk = snap.bones("fk_bones")
            if name in LIMBS and fk and fk[0] in backwards:
                found[name] = Limb(name, snap, backwards[fk[0]])
    if len(_cache) > 32:
        _cache.clear()
    _cache[key] = found
    return found


def is_fk(rig, limb):
    """Whether `limb` (a Limb or None) shows its FK chain (IK_FK above one half)."""
    if limb is None:
        return False
    bone = rig.pose.bones.get(limb.switch)
    return bone is not None and SWITCH_PROP in bone and float(bone[SWITCH_PROP]) > 0.5


def _side_of_active(rig):
    bone = rig.data.bones.active
    match = _SIDE.search(bone.name) if bone is not None else None
    return match.group(1).upper() if match else ""


def resolve(rig, which):
    """The limb keys a button means: one limb, "ARM"/"LEG" (the side of the active bone, else both), or "ALL"."""
    if which in LIMBS:
        return [which]
    if which == "ALL":
        return list(LIMBS)
    side = _side_of_active(rig)
    return ["%s_%s" % (which, side)] if side else ["%s_L" % which, "%s_R" % which]


class Done:
    """What switch() / snap() did: the limbs (keys) changed, the largest turn (degrees) and move (metres) of their
    bones, how many switch keys were written, and problems (shown as warnings)."""

    def __init__(self):
        self.changed, self.turn, self.move, self.keyed, self.problems = [], 0.0, 0.0, 0, []


def _run(context, rig, operator, values):
    with context.temp_override(active_object=rig, object=rig, selected_objects=[rig]):
        return getattr(bpy.ops.pose, operator)(**values)


def _available(operator):
    try:
        getattr(bpy.ops.pose, operator).get_rna_type()
    except (AttributeError, KeyError, RuntimeError):
        return False
    return True


_MISSING = ("The rig's own panel script is not running in this file, so its IK/FK snap is missing. Allow Auto Run "
            "Python Scripts (Preferences > Save & Load) and open the file again")


def _work(context, rig, keys, flip):
    """Snap (and with flip, switch) each limb of `keys`. Returns a Done."""
    done = Done()
    found = limbs(rig)
    todo = []
    for key in keys:
        if key in found:
            todo.append(found[key])
        else:
            done.problems.append("%s: this rig has no Rigify IK/FK switch for it" % LABELS.get(key, key))
    if not todo:
        return done
    if not (_available(todo[0].ik2fk.operator) and _available(todo[0].fk2ik_operator())):
        raise RuntimeError(_MISSING)
    bones = rig.pose.bones
    scene = context.scene
    frame = scene.frame_current
    watched = [name for limb in todo for name in pose_library._limb_bones(rig, limb.ik2fk)]
    before = pose_library._pose_of(rig, watched)
    keyed = autokey.is_on(scene)
    for limb in todo:
        bone = bones[limb.switch]
        path = bone.path_from_id('["%s"]' % SWITCH_PROP)
        old = float(bone[SWITCH_PROP])
        earlier = pose_library._value_at(rig, path, frame - 1)
        fk_now = old > 0.5
        if fk_now:
            result = _run(context, rig, limb.ik2fk.operator, limb.ik2fk.values)      # IK controls <- FK pose
        else:
            result = _run(context, rig, limb.fk2ik[0], limb.fk2ik[1])                # FK bones <- IK pose
        if "FINISHED" not in result:
            done.problems.append("%s: Rigify's snap did not run (%s)" % (LABELS[limb.key], ", ".join(result)))
            continue
        if flip:
            new = 0.0 if fk_now else 1.0
            bone[SWITCH_PROP] = new
            if keyed:
                frames, values = ([frame - 1, frame], [earlier, new]) if abs(earlier - new) > 1e-6 else ([frame],
                                                                                                        [new])
                keyops.write(rig, None, path, 0, frames, values, interpolation="CONSTANT")
                done.keyed += 1
            elif keyops.find_fcurve(rig, path) is not None:
                done.problems.append("%s: its switch has keys and Auto-key is off, so it goes back when the frame "
                                     "changes. Turn on Auto-key (the record button) to keep it" % LABELS[limb.key])
        done.changed.append(limb.key)
    rig.update_tag()
    context.view_layer.update()
    done.turn, done.move = pose_library._pose_change(before, pose_library._pose_of(rig, watched))
    return done


def switch(context, rig, keys):
    """Switch each limb of `keys` between IK and FK, keeping the pose (U-06). Raises RuntimeError when the rig's
    panel script does not run in this file."""
    return _work(context, rig, keys, flip=True)


def snap(context, rig, keys):
    """Match the hidden chain of each limb of `keys` to its visible pose; the switch stays."""
    return _work(context, rig, keys, flip=False)


_LIMB_ITEMS = [(key, LABELS[key], "") for key in LIMBS] + [
    ("ARM", "Arm", "The arm on the side of the active bone (both arms when it has no side)"),
    ("LEG", "Leg", "The leg on the side of the active bone (both legs when it has no side)"),
    ("ALL", "All", "Both arms and both legs")]


def _report(operator, done, verb):
    for problem in done.problems:
        activity.report(operator, activity.WARNING, problem)
    if not done.changed:
        return {"CANCELLED"}
    names = ", ".join(LABELS[key] for key in done.changed)
    if done.turn > KEEP_DEGREES:
        activity.report(operator, activity.WARNING, "%s: %s, but the pose moved by up to %.1f deg (Ctrl+Z undoes it)"
                        % (verb, names, done.turn))
    else:
        keyed = ", switch keyed on this frame" if done.keyed else ""
        activity.report(operator, activity.SUCCESS, "%s: %s, pose kept%s" % (verb, names, keyed))
    return {"FINISHED"}


class _LimbOperator(Operator):
    bl_options = {"REGISTER", "UNDO"}

    limb: bpy.props.EnumProperty(name="Limb", items=_LIMB_ITEMS, default="ALL")

    @classmethod
    def poll(cls, context):
        return pm.current_rig(context) is not None


class KYOUSHVI_OT_SwitchIKFK(_LimbOperator):
    bl_idname = "kyoushvi.switch_ik_fk"
    bl_label = "Switch IK/FK"
    bl_description = (
        "Switch this arm or leg between IK (move it by the hand or foot control) and FK (turn each bone) without "
        "changing the pose, with the rig's own Rigify snap. With Auto-key on, the switch is keyed on this frame "
        "and the frames before keep their pose. Ctrl+Z undoes it")

    @classmethod
    def description(cls, context, properties):
        rig = pm.current_rig(context)
        if rig is None or properties.limb not in LIMBS:
            return cls.bl_description
        limb = limbs(rig).get(properties.limb)
        if limb is None:
            return "This rig has no Rigify IK/FK switch for this limb"
        now, other = ("FK", "IK") if is_fk(rig, limb) else ("IK", "FK")
        return ("%s is in %s. Click to switch it to %s without changing the pose (Rigify's own snap). With Auto-key "
                "on, the switch is keyed on this frame. Ctrl+Z undoes it" % (LABELS[properties.limb], now, other))

    def execute(self, context):
        rig = pm.current_rig(context)
        try:
            done = switch(context, rig, resolve(rig, self.limb))
        except RuntimeError as error:
            activity.report(self, activity.ERROR, str(error))
            return {"CANCELLED"}
        return _report(self, done, "IK/FK switched")


class KYOUSHVI_OT_SnapIKFK(_LimbOperator):
    bl_idname = "kyoushvi.snap_ik_fk"
    bl_label = "Snap IK/FK"
    bl_description = (
        "Match the hidden controls of the arms and legs to the pose you see (the FK bones to the IK pose, or the IK "
        "controls to the FK pose), so a later switch does not jump. Nothing switches. Ctrl+Z undoes it")

    def execute(self, context):
        rig = pm.current_rig(context)
        try:
            done = snap(context, rig, resolve(rig, self.limb))
        except RuntimeError as error:
            activity.report(self, activity.ERROR, str(error))
            return {"CANCELLED"}
        return _report(self, done, "Snapped")


def face_keys_shown(context):
    """Whether the face slider bone is selected in Pose Mode (its keys show in the Dope Sheet)."""
    rig = pm.current_rig(context)
    bone = slider_home.part_bone(rig, "FACE") if rig is not None else None
    return bool(bone is not None and rig.mode == "POSE" and bone.select)


class KYOUSHVI_OT_ShowFaceKeys(Operator):
    bl_idname = "kyoushvi.show_face_keys"
    bl_label = "Show Face Keys"
    bl_description = (
        "Show or hide the face slider keys in the Dope Sheet and Timeline: selects the head bone that holds the "
        "face sliders (Pose Mode) together with the bones already selected, or lets it go. No keys change")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return pm.current_rig(context) is not None

    def execute(self, context):
        rig = pm.current_rig(context)
        if face_keys_shown(context):
            bone = slider_home.part_bone(rig, "FACE")
            bone.select = False
            activity.report(self, activity.INFO, "Face keys hidden (%s let go)" % bone.name)
            return {"FINISHED"}
        try:
            bone, turned_on = slider_home.select_part(context, rig, "FACE", extend=True)
        except ValueError as error:
            activity.report(self, activity.WARNING, "Face keys not shown: %s" % error)
            return {"CANCELLED"}
        note = " (turned on the '%s' layer to show it)" % turned_on if turned_on else ""
        activity.report(self, activity.INFO, "Face keys shown: %s selected%s" % (bone.name, note))
        return {"FINISHED"}


# ---------------------------------------------------------------- Rotate Sphere (W-11)
ROTATE_TOOL = "builtin.rotate"
_DEFAULT_TOOL = "builtin.select_box"   # what Pose Mode shows before any tool was picked in this workspace
# What the button changed, per workspace (as_pointer), to put back on the second click: session only, never saved
# in the .blend. {workspace: {"tool", "scene", "orientation", "pivot", "gizmos": {space: (show_gizmo, show_tool)}}}
_rotate_saved = {}


def _tool_id(context):
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    return tool.idname if tool is not None else _DEFAULT_TOOL


def _views(context):
    screen = context.screen
    return [area.spaces.active for area in screen.areas if area.type == "VIEW_3D"] if screen is not None else []


def _saved(context):
    return _rotate_saved.get(context.workspace.as_pointer()) if context.workspace is not None else None


def rotate_sphere_on(context):
    """Whether the Rotate Sphere button is on in this workspace: it turned the rotate tool on and that tool is still
    the active one."""
    return _saved(context) is not None and _tool_id(context) == ROTATE_TOOL


def _orientation_for(rig):
    """Gimbal shows the Euler axes a bone really turns on; a quaternion bone has none, so Local."""
    bone = rig.pose.bones.get(rig.data.bones.active.name) if rig.data.bones.active is not None else None
    mode = bone.rotation_mode if bone is not None else "QUATERNION"
    return "GIMBAL" if mode not in {"QUATERNION", "AXIS_ANGLE"} else "LOCAL"


def _put_back(scene, saved, views):
    """Orientation, pivot and gizmo flags as they were before the button (the tool is set by the caller)."""
    slot, tools = scene.transform_orientation_slots[0], scene.tool_settings
    slot.type, tools.transform_pivot_point = saved["orientation"], saved["pivot"]
    for space in views:
        flags = saved["gizmos"].get(space.as_pointer())
        if flags is not None:
            space.show_gizmo, space.show_gizmo_tool = flags


class KYOUSHVI_OT_RotateSphere(Operator):
    bl_idname = "kyoushvi.rotate_sphere"
    bl_label = "Rotate Sphere"
    bl_description = (
        "Turn on Blender's rotate gizmo for posing: drag a colored ring to turn the bone on one axis, the white ring "
        "to turn it toward you, inside the circle to turn it freely. Ctrl snaps by 5 degrees. Click again to get "
        "your previous tool back. No pose or keys change")
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        rig = pm.current_rig(context)
        if rig is None or context.mode != "POSE" or context.object is not rig:
            cls.poll_message_set("Select the character's rig in Pose Mode first")
            return False
        if context.workspace is None:
            cls.poll_message_set("Use it from the 3D View sidebar")
            return False
        return True

    def execute(self, context):
        scene = context.scene
        slot, tools = scene.transform_orientation_slots[0], scene.tool_settings
        views = _views(context)
        key = context.workspace.as_pointer()
        if rotate_sphere_on(context):
            saved = _rotate_saved.pop(key)
            _put_back(scene, saved, views)
            try:
                bpy.ops.wm.tool_set_by_id(name=saved["tool"], space_type="VIEW_3D")
            except RuntimeError as error:
                activity.report(self, activity.WARNING, "Rotate Sphere off, but the %s tool could not come back (%s): "
                                "pick a tool in the toolbar" % (saved["tool"], error))
                return {"FINISHED"}
            activity.report(self, activity.INFO, "Rotate Sphere off: %s tool back" % saved["tool"].split(".")[-1])
            return {"FINISHED"}
        stale = _rotate_saved.get(key)
        if stale is not None:
            # The rotate tool was left by hand: the orientation, pivot and gizmos from before the first click are
            # still the ones to put back, only the tool to go back to is the one picked since.
            stale["tool"] = _tool_id(context)
        else:
            _rotate_saved[key] = {
                "tool": _tool_id(context), "scene": scene.name, "orientation": slot.type,
                "pivot": tools.transform_pivot_point,
                "gizmos": {space.as_pointer(): (space.show_gizmo, space.show_gizmo_tool) for space in views}}
        bpy.ops.wm.tool_set_by_id(name=ROTATE_TOOL, space_type="VIEW_3D")
        slot.type = _orientation_for(context.object)
        tools.transform_pivot_point = "INDIVIDUAL_ORIGINS"
        for space in views:
            space.show_gizmo = space.show_gizmo_tool = True
        activity.report(self, activity.INFO, "Rotate Sphere on (%s axes): drag a ring, or inside the circle"
                        % slot.type.capitalize())
        return {"FINISHED"}


def _release_rotate_sphere():
    """Unregister while the button is on: orientation and pivot go back (the tool stays; no window context here)."""
    for saved in _rotate_saved.values():
        scene = bpy.data.scenes.get(saved["scene"])
        if scene is not None:
            _put_back(scene, saved, ())
    _rotate_saved.clear()


def draw_rotate_sphere(row, layout, context):
    """The Rotate Sphere button in `row` and, while it is on, the Local / Gimbal choice under it in `layout`.
    Drawn by Poses & library (closed by default), so the Body tab's default-open controls stay within U02-8."""
    if not KYOUSHVI_OT_RotateSphere.is_registered:
        return   # the part did not load (About names it): no dead button
    on = rotate_sphere_on(context)
    row.operator(KYOUSHVI_OT_RotateSphere.bl_idname, text="Rotate", icon="ORIENTATION_GIMBAL", depress=on)
    if on:
        axes = layout.row(align=True)
        slot = context.scene.transform_orientation_slots[0]
        axes.prop_enum(slot, "type", "LOCAL")
        axes.prop_enum(slot, "type", "GIMBAL")


# ---------------------------------------------------------------- the Pose row (first in the Body tab)
def draw_bar(layout, context):
    """Pose Character, Show face keys, IK/FK per limb and Snap: drawn by the top bar while the Body tab is open."""
    from setup_wizard.kyoushvi import animate_ui
    if not KYOUSHVI_OT_SwitchIKFK.is_registered or animate_ui.open_tab(context) != "BODY":
        return   # the part did not load (About names it): no dead buttons
    rig = pm.current_rig(context)
    if rig is None:
        return
    column = layout.column(align=True)
    row = column.row(align=True)
    row.operator("kyoushvi.pose_character", icon="POSE_HLT")
    row.operator(KYOUSHVI_OT_ShowFaceKeys.bl_idname, text="Face Keys", icon="KEYTYPE_KEYFRAME_VEC",
                 depress=face_keys_shown(context))
    row = column.row(align=True)
    found = limbs(rig)
    for key in LIMBS:
        row.operator(KYOUSHVI_OT_SwitchIKFK.bl_idname, text=LABELS[key], depress=is_fk(rig, found.get(key))).limb = key
    row.operator(KYOUSHVI_OT_SnapIKFK.bl_idname, text="", icon="SNAP_ON").limb = "ALL"


# ---------------------------------------------------------------- Pose Mode pie and the Animate menu
class KYOUSHVI_MT_pose_pie(bpy.types.Menu):
    bl_idname = PIE_MENU
    bl_label = "Animate Pose"

    def draw(self, _context):
        pie = self.layout.menu_pie()
        pie.operator(KYOUSHVI_OT_SwitchIKFK.bl_idname, text="IK/FK Arm", icon="CON_KINEMATIC").limb = "ARM"   # W
        pie.operator(KYOUSHVI_OT_SwitchIKFK.bl_idname, text="IK/FK Leg", icon="CON_KINEMATIC").limb = "LEG"   # E
        pie.operator("anim.keyframe_insert", text="Key Selected", icon="KEY_HLT")                             # S
        pie.operator(KYOUSHVI_OT_SnapIKFK.bl_idname, text="Snap IK/FK", icon="SNAP_ON").limb = "ALL"           # N
        pie.operator("kyoushvi.hands_relax", text="Relax Hands", icon="VIEW_PAN")                              # NW
        pie.operator("kyoushvi.face_zero", text="Neutral Face", icon="USER")                                  # NE


# The main Make buttons, in tab order: the header menu makes them findable with F3 (menu search).
MAKE = (
    ("kyoushvi.make_walk_cycle", "Make Walk"), ("kyoushvi.make_bounce", "Make Dance"),
    ("kyoushvi.make_idle", "Make Idle"), None,
    ("kyoushvi.make_eyes", "Make Eyes"), ("kyoushvi.lipsync", "Make Lipsync..."), None,
    ("kyoushvi.magic", "Make Magic"), ("kyoushvi.make_hair_cloth", "Make Hair & Cloth (Physics)"),
    ("kyoushvi.make_damped_track", "Make Hair & Cloth (Damped Tracking)"), None,
    ("kyoushvi.make_shot_ready", "Make Shot Ready"),
)


class KYOUSHVI_MT_animate(bpy.types.Menu):
    bl_idname = "KYOUSHVI_MT_animate"
    bl_label = "Animate"

    def draw(self, _context):
        layout = self.layout
        layout.operator("kyoushvi.pose_character", icon="POSE_HLT")
        layout.operator("wm.call_menu_pie", text="Pose Pie (Shift+Q)", icon="MESH_CIRCLE").name = PIE_MENU
        layout.separator()
        for item in MAKE:
            if item is None:
                layout.separator()
            else:
                layout.operator(item[0], text=item[1])


def draw_header_menu(self, context):
    """The Animate menu in the 3D View header (Object and Pose Mode)."""
    if context.mode in {"OBJECT", "POSE"}:
        self.layout.menu(KYOUSHVI_MT_animate.bl_idname)


def _hotkey_items(keymap):
    return [item for item in keymap.keymap_items
            if item.idname == "wm.call_menu_pie" and getattr(item.properties, "name", "") == PIE_MENU]


def _add_hotkey():
    """Shift+Q in Pose Mode opens the pie: on the add-on keyconfig only (never saved in userpref.blend)."""
    config = bpy.context.window_manager.keyconfigs.addon
    if config is None:
        return
    keymap = config.keymaps.new(name="Pose", space_type="EMPTY")
    if not _hotkey_items(keymap):
        item = keymap.keymap_items.new("wm.call_menu_pie", HOTKEY[0], "PRESS", **HOTKEY[1])
        item.properties.name = PIE_MENU


def _remove_hotkey():
    config = bpy.context.window_manager.keyconfigs.addon
    keymap = config.keymaps.get("Pose") if config is not None else None
    for item in _hotkey_items(keymap) if keymap is not None else ():
        keymap.keymap_items.remove(item)


CLASSES = (KYOUSHVI_OT_SwitchIKFK, KYOUSHVI_OT_SnapIKFK, KYOUSHVI_OT_ShowFaceKeys, KYOUSHVI_OT_RotateSphere,
           KYOUSHVI_MT_pose_pie,
           KYOUSHVI_MT_animate)


def register():
    for cls in CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_editor_menus.remove(draw_header_menu)   # never twice
    bpy.types.VIEW3D_MT_editor_menus.append(draw_header_menu)
    _add_hotkey()


def unregister():
    _remove_hotkey()
    bpy.types.VIEW3D_MT_editor_menus.remove(draw_header_menu)
    for cls in reversed(CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    _cache.clear()
    _release_rotate_sphere()
