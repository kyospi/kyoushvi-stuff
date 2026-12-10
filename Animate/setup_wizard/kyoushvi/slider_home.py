# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Where Animate's sliders live on a rig: on a bone (Kyoushvi, 18 Nov 2026).

The face sliders ("kyf_*") and hand sliders ("kyh_*") were custom properties of the rig object. Keys on the
object show in the Dope Sheet and Timeline with every bone ("Only Show Selected" keeps the object's own
channels), so the face and hand keys cluttered every bone Kyoushvi clicked. They now live on a pose bone: the
face's on the head, each hand's on that hand's control, and their keys show only with that bone.
`move` takes sliders made before onto their bone: the values, their settings (range, description), their keys
in every action of the rig and the drivers that read them all follow.
"""
import bpy

from setup_wizard.kyoushvi import activity, anim_utils


def holder(rig, names):
    """The first of `names` that is a pose bone of the rig, or None (then the sliders stay on the object)."""
    pose = getattr(rig, "pose", None) if rig is not None else None
    if pose is None:
        return None
    return next((pose.bones[name] for name in names if name in pose.bones), None)


def path(bone, prop):
    """Data path of a slider from the rig object: on the bone, or on the object when `bone` is None."""
    key = '["%s"]' % bpy.utils.escape_identifier(prop)
    if bone is None:
        return key
    return 'pose.bones["%s"]%s' % (bpy.utils.escape_identifier(bone.name), key)


def _actions(rig):
    animation = rig.animation_data
    if animation is None:
        return []
    found = [animation.action] if animation.action else []
    for track in animation.nla_tracks:
        found += [strip.action for strip in track.strips if strip.action and strip.action not in found]
    return found


def _curves(action):
    if hasattr(action, "layers"):
        return [curve for layer in action.layers for strip in layer.strips for bag in strip.channelbags
                for curve in bag.fcurves]
    return list(action.fcurves)


def _driver_owners(rig):
    """Everything whose drivers may read a slider: the rig, and the shape keys of every mesh."""
    owners = [rig] + list(bpy.data.shape_keys)
    return [owner for owner in owners if owner.animation_data is not None]


def move(rig, bone, props):
    """Move object-level sliders `props` onto `bone` (values, settings, keys, driver reads). Returns how many
    moved; sliders already on the bone are left alone."""
    if bone is None:
        return 0
    moved = 0
    renames = {}
    for prop in props:
        if prop not in rig.keys():
            continue
        settings = rig.id_properties_ui(prop).as_dict()
        bone[prop] = rig[prop]
        bone.id_properties_ui(prop).update(**{k: v for k, v in settings.items()
                                              if k in ("min", "max", "soft_min", "soft_max", "default",
                                                       "description", "step", "precision", "subtype")})
        del rig[prop]
        renames[path(None, prop)] = path(bone, prop)
        moved += 1
    if not renames:
        return 0
    for action in _actions(rig):
        for curve in _curves(action):
            if curve.data_path in renames:
                curve.data_path = renames[curve.data_path]
    for owner in _driver_owners(rig):
        for curve in owner.animation_data.drivers:
            for variable in curve.driver.variables:
                for target in variable.targets:
                    if target.id == rig and target.data_path in renames:
                        target.data_path = renames[target.data_path]
            curve.driver.is_valid = True
    rig.update_tag()
    return moved


def on_object(rig, prefix):
    """Slider properties still on the rig object (made before they moved to a bone)."""
    if rig is None:
        return []
    return [key for key in rig.keys() if key.startswith(prefix)]


def remove_keys(rig, prefix):
    """Remove every key curve of the sliders with `prefix`, on the object or on any bone."""
    marker = '["%s' % prefix
    return anim_utils.remove_fcurves(rig, lambda curve: marker in curve.data_path)


# ---------------------------------------------------------------- Select the slider bone
# Kyoushvi (18 Nov 2026): after clicking another bone, getting back to the head or hand control meant finding a
# ring in the viewport (the hand's FK and IK controls sit on the same spot). One click selects it instead.
PARTS = (("FACE", "Head", "the face slider keys"),
         ("L", "Left hand", "the left hand's slider keys"),
         ("R", "Right hand", "the right hand's slider keys"))


def part_bone(rig, part):
    """The pose bone holding the sliders of `part` ("FACE", "L", "R"), or None."""
    from setup_wizard.kyoushvi import face_sliders, hand_sliders
    return face_sliders.holder(rig) if part == "FACE" else hand_sliders.holder(rig, part)


def _show(rig, bone):
    """Make `bone` visible (unhide it, turn on its bone collection). Returns the collection turned on, or ""."""
    bone.hide = False        # H in Pose Mode (Blender 5 keeps it on the pose bone)
    bone.bone.hide = False
    collections = list(bone.bone.collections)
    if not collections or any(c.is_visible_effectively for c in collections):
        return ""
    collection = collections[0]
    parent = collection
    while parent is not None:
        parent.is_visible = True
        parent = parent.parent
    if not collection.is_visible_effectively and any(c.is_solo for c in rig.data.collections_all):
        collection.is_solo = True   # other layers are pinned (solo): pin this one too
    return collection.name


def select_part(context, rig, part, extend=False):
    """Select the bone that holds `part`'s sliders in Pose Mode (so their keys show in the Dope Sheet and
    Timeline). Returns (bone, collection turned on or ""); raises ValueError when it cannot."""
    bone = part_bone(rig, part)
    if bone is None:
        raise ValueError("this character keeps its sliders on the rig object, so their keys show with every bone")
    if not rig.visible_get():
        raise ValueError("the character's rig is hidden in the viewport")
    active = context.view_layer.objects.active
    if active is not None and active != rig and active.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    context.view_layer.objects.active = rig
    rig.select_set(True)
    if rig.mode != "POSE":
        bpy.ops.object.mode_set(mode="POSE")
    turned_on = _show(rig, bone)
    if not extend:
        for other in rig.pose.bones:
            other.select = False
    bone.select = True
    rig.data.bones.active = bone.bone
    return bone, turned_on


class KYOUSHVI_OT_SelectSliderBone(activity.Operator):
    bl_idname = "kyoushvi.select_slider_bone"
    bl_label = "Select Slider Bone"
    bl_description = ("Select the bone that holds these sliders (Pose Mode), so their keyframes show in the Dope "
                      "Sheet and Timeline. Shift+click adds it to the bones already selected")
    bl_options = {"REGISTER", "UNDO"}

    part: bpy.props.EnumProperty(items=[(key, name, "") for key, name, _keys in PARTS])
    extend: bpy.props.BoolProperty(default=False, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, _context, properties):
        name, keys = next((n, k) for key, n, k in PARTS if key == properties.part)
        return ("Select the %s bone (Pose Mode), so %s show in the Dope Sheet and Timeline. Shift+click adds it to "
                "the bones already selected" % (name.lower(), keys))

    @classmethod
    def poll(cls, context):
        from setup_wizard.kyoushvi import performance_mode as pm
        return pm.current_rig(context) is not None

    def invoke(self, context, event):
        self.extend = event.shift
        return self.execute(context)

    def execute(self, context):
        from setup_wizard.kyoushvi import performance_mode as pm
        rig = pm.current_rig(context)
        name = next(n for key, n, _k in PARTS if key == self.part)
        try:
            bone, turned_on = select_part(context, rig, self.part, self.extend)
        except ValueError as error:
            self.report({"WARNING"}, "%s not selected: %s" % (name, error))
            return {"CANCELLED"}
        note = " (turned on the '%s' layer to show it)" % turned_on if turned_on else ""
        self.report({"INFO"}, "%s selected (%s): its slider keys show in the Dope Sheet%s" % (name, bone.name, note))
        return {"FINISHED"}


def register():
    if not KYOUSHVI_OT_SelectSliderBone.is_registered:
        bpy.utils.register_class(KYOUSHVI_OT_SelectSliderBone)


def unregister():
    if KYOUSHVI_OT_SelectSliderBone.is_registered:
        bpy.utils.unregister_class(KYOUSHVI_OT_SelectSliderBone)
