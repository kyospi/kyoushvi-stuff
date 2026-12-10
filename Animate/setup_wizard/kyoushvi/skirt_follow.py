# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Skirt follows legs (R7, Kyoushvi 21 Nov 2026: "coba bantu atasi cloth yang tidak sesuai ini", Elyms sitting; she
chose "Ikut paha di rig").

A sitting character lifts her thighs about 80 degrees while a skirt hangs straight down from the hips: the skirt
cuts through the thighs. The spring may swing a strand only 50 degrees from where it hangs (MAX_SPRING_ANGLE), so it
cannot drape it over them; and without Make Spring nothing moves it at all. So the skirt chains next to a thigh follow
that thigh a share of the way, in the rig itself: seen while posing, with or without a spring (the spring swings
around where the skirt now hangs).

How (Rigify's own way of blending parents, SwitchParentBuilder): each such chain's first bone gets a helper bone
(PREFIX + its name) with the same rest, no parent of its own, and an Armature constraint over the chain's old parent
(1 - share) and the thigh (share); the chain's first bone hangs from the helper. With share 0 that is exactly the old
parenting (the bone's keys mean what they meant, the rig's object can move), so turning it off sets the shares to 0.
- The share comes from where the chain hangs at rest (its bones' tails): next to the thigh's skin (the leg's capsule
  radius, B-29) and up to FALLOFF away, most in front of the thigh (FRONT), little at the side and back (SIDE); two
  thighs (a panel between the legs) share it.
- Built once (Edit Mode for the helpers), on the button in Hair & cloth (Skirt Follows Legs), never behind the user's
  back: Make Spring bakes around whatever the skirt does. Whether a character has it on: PROP on its rig.
Spec: docs/kyoushvi/specs/R7-skirt-follow.md.

R8 (Kyoushvi, 27 Nov 2026, Laevatain PMX sitting on a car's wing): apply() first files hair/clothes bones the setup
left in "Other" (physics_bones.file_unfiled, as Make Spring does), so a PMX skirt (スカート_*) is found before any
Make Spring. Following the thigh's whole transform (about the hip joint) is what lays a skirt hung from the waist
over the lap: turning the chains about their own heads instead was tried and made it stand out like a tutu.
"""
import json

import bpy
from setup_wizard.kyoushvi.activity import Operator
from mathutils.geometry import intersect_point_line

from setup_wizard.kyoushvi import character, physics_bones

PROP = "ky_skirt_follow"            # on the rig: True while the user has it on
PREFIX = "MCH-skirt_follow."
CONSTRAINT = "Animate Skirt Follow"
COLLECTION = "Animate Helpers"
SHARES = "ky_follow"                # on a helper pose bone: JSON {"parent": name or "", "legs": {thigh: share}}
OLD_PARENT = "ky_follow_parent"     # on a helper bone (armature data), from the moment it is made: the chain's old
                                    # parent ("" = none), so a run that stopped before SHARES was written loses nothing
TOUCH = 0.06                        # m off the thigh's skin a chain still follows it fully (a skirt flares out)
FALLOFF = 0.15                      # m beyond that where it stops following
FRONT, SIDE = 0.75, 0.15            # the share right next to a thigh, in front of it / at its side and back
_TOTAL = 0.9                        # the thighs' shares together never take the whole chain from the hips
_LEGS = (("ORG-thigh.L", "DEF-thigh.L"), ("ORG-thigh.R", "DEF-thigh.R"))
_DEFAULT_RADIUS = 0.07


def _thighs(rig):
    """[(bone followed, bone measured)] per side: the ORG thigh (FK or IK, as the leg moves), its deform bone's skin."""
    out = []
    for names in _LEGS:
        found = [n for n in names if n in rig.data.bones]
        if found:
            out.append((found[0], names[1] if names[1] in rig.data.bones else found[0]))
    return out


def shares(scene, rig):
    """{chain's first bone: {thigh: share}} for the clothes chains hanging next to a thigh (rest pose, rig space)."""
    from setup_wizard.kyoushvi import sway_spring
    legs = _thighs(rig)
    if not legs:
        return {}
    radius = dict(sway_spring.body_colliders(scene, rig))
    bones = rig.data.bones
    out = {}
    for chain in sway_spring.chains(rig, "CLOTHES"):
        points = [b.bone.tail_local for b in chain]
        found = {}
        for followed, measured in legs:
            leg = bones[followed]
            best = None
            for point in points:
                closest, t = intersect_point_line(point, leg.head_local, leg.tail_local)
                if t < 0.0:
                    closest = leg.head_local
                elif t > 1.0:
                    closest = leg.tail_local
                offset = point - closest
                if best is None or offset.length < best.length:
                    best = offset
            skin = radius.get(measured, _DEFAULT_RADIUS)
            near = max(0.0, 1.0 - max(best.length - skin - TOUCH, 0.0) / FALLOFF)
            front = max(0.0, -best.normalized().y) if best.length > 1e-6 else 0.0   # Rigify faces -Y
            share = near * (SIDE + (FRONT - SIDE) * front)
            if share > 0.02:
                found[followed] = share
        total = sum(found.values())
        if total > _TOTAL:
            found = {name: value * _TOTAL / total for name, value in found.items()}
        if found:
            out[chain[0].name] = {name: round(value, 3) for name, value in found.items()}
    return out


def helpers(rig):
    """{chain's first bone: its helper pose bone} for the chains already following."""
    out = {}
    for bone in rig.pose.bones:
        if bone.name.startswith(PREFIX) and SHARES in bone:
            name = bone.name[len(PREFIX):]
            if name in rig.pose.bones:
                out[name] = bone
    return out


def is_on(rig):
    """True when the character's skirt follows its legs now (turned on, a helper with a share above 0)."""
    if rig is None or getattr(rig, "pose", None) is None or not rig.get(PROP, False):
        return False
    for helper in helpers(rig).values():
        constraint = _constraint(helper)
        legs = json.loads(helper[SHARES]).get("legs") or {}
        if constraint is not None and any(t.subtarget in legs and t.weight > 0.0 for t in constraint.targets):
            return True
    return False


def _constraint(helper):
    return helper.constraints.get(CONSTRAINT)


def _in_edit_mode(rig, work):
    """Run work(edit_bones) in the rig's Edit Mode; the mode and the active object are put back."""
    view_layer = bpy.context.view_layer
    active, mode = view_layer.objects.active, rig.mode
    view_layer.objects.active = rig
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        return work(rig.data.edit_bones)
    finally:
        bpy.ops.object.mode_set(mode=mode if mode in ("POSE", "OBJECT") else "OBJECT")
        view_layer.objects.active = active


def _unbuild(edit, made):
    """Put the chains of `made` {first bone: (old parent, was connected)} back on their old parents and remove the
    helpers that were made for them (the skirt hangs from the hips exactly as before)."""
    for name, (parent, connected) in made.items():
        bone, helper = edit.get(name), edit.get(PREFIX + name)
        if bone is not None:
            bone.parent = edit.get(parent) if parent else None
            bone.use_connect = connected
        if helper is not None:
            edit.remove(helper)


def _build_helpers(rig, names):
    """Make the helper bones of `names` (chains' first bones) that are missing. Edit Mode; the mode and the active
    object are put back. When it fails part way, the helpers made so far are taken out again and the error goes on.
    Returns {first bone: (old parent name or "", was connected)} of the helpers made."""
    made = {}

    def build(edit):
        try:
            for name in names:
                bone = edit.get(name)
                if bone is None or edit.get(PREFIX + name) is not None:
                    continue
                helper = edit.new(PREFIX + name)
                made[name] = (bone.parent.name if bone.parent is not None else "", bone.use_connect)
                helper[OLD_PARENT] = made[name][0]
                helper.head, helper.tail, helper.roll = bone.head.copy(), bone.tail.copy(), bone.roll
                helper.use_deform = False
                bone.use_connect = False
                bone.parent = helper
        except Exception:
            _unbuild(edit, made)
            made.clear()
            raise
        return made

    if not names:
        return made
    _in_edit_mode(rig, build)
    collection = rig.data.collections.get(COLLECTION) or rig.data.collections.new(COLLECTION)
    collection.is_visible = False
    for name in made:
        collection.assign(rig.data.bones[PREFIX + name])
    return made


def _old_parent(rig, name, made):
    """The parent the chain `name` had before its helper: from this run, or kept on the helper bone itself."""
    if name in made:
        return made[name][0]
    bone = rig.data.bones.get(PREFIX + name)
    return str(bone.get(OLD_PARENT, "")) if bone is not None else ""


def _set_shares(rig, helper, on):
    record = json.loads(helper[SHARES])
    parent, legs = record.get("parent") or "", record.get("legs") or {}
    constraint = _constraint(helper)
    if constraint is None:
        constraint = helper.constraints.new("ARMATURE")
        constraint.name = CONSTRAINT
        constraint.use_deform_preserve_volume = True   # blends turns, not matrices (a matrix blend shrank the bone)
    while len(constraint.targets):
        constraint.targets.remove(constraint.targets[0])
    used = {name: (value if on else 0.0) for name, value in legs.items()}
    if parent:
        target = constraint.targets.new()
        target.target, target.subtarget, target.weight = rig, parent, 1.0 - sum(used.values())
    for name, value in used.items():
        target = constraint.targets.new()
        target.target, target.subtarget, target.weight = rig, name, value


def apply(scene, rig, on=True):
    """Make the skirt follow the legs (on) or hang from the hips as before (off: shares 0). Builds the helpers that
    are missing. Returns the number of chains that follow. Raises ValueError for a rig that cannot be changed."""
    if rig is None or rig.type != "ARMATURE":
        raise ValueError("Pick a character first")
    if rig.library is not None or (rig.override_library is not None and not rig.data.is_editable):
        raise ValueError("%s comes from another file: its rig cannot change" % rig.name)
    if not on:
        for helper in helpers(rig).values():
            _set_shares(rig, helper, False)
        rig[PROP] = False
        rig.update_tag()
        return 0
    physics_bones.file_unfiled(rig)   # R8: a PMX skirt (スカート) the setup left in "Other"
    wanted = shares(scene, rig)
    have = helpers(rig)
    made = _build_helpers(rig, [name for name in wanted if name not in have])
    try:
        for name, legs in wanted.items():
            helper = rig.pose.bones.get(PREFIX + name)
            if helper is None:
                continue
            old = json.loads(helper[SHARES]) if SHARES in helper else {"parent": _old_parent(rig, name, made)}
            helper[SHARES] = json.dumps({"parent": old.get("parent", ""), "legs": legs})
            _set_shares(rig, helper, True)
        for name, helper in helpers(rig).items():      # chains that no longer hang next to a leg stop following
            if name not in wanted:
                record = json.loads(helper[SHARES]) if SHARES in helper else {"parent": _old_parent(rig, name, made)}
                record["legs"] = {}
                helper[SHARES] = json.dumps(record)
                _set_shares(rig, helper, True)
    except Exception:
        if made:   # merged review #4: the chains this run moved onto new helpers go back to their old parents
            _in_edit_mode(rig, lambda edit: _unbuild(edit, made))
        raise
    rig[PROP] = bool(wanted)   # only after the helpers are built and set (merged review #4)
    rig.update_tag()
    return len(wanted)


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_OT_SkirtFollow(character.RigOperator, Operator):
    bl_idname = "kyoushvi.skirt_follow"
    bl_label = "Skirt Follows Legs"
    bl_description = ("Skirts and coat tails next to the legs follow the thighs part of the way, so a sitting or "
                      "kneeling character's skirt lies over her legs instead of cutting through them. Seen while "
                      "you pose, with or without Make Spring (bake the spring again afterwards). Click again to turn "
                      "it off: the skirt then hangs from the hips exactly as before")
    bl_options = {"REGISTER", "UNDO"}

    @character.transaction
    def execute(self, context):
        from setup_wizard.kyoushvi import performance_mode as pm
        rig = pm.current_rig(context)
        if rig is None:
            self.report({"WARNING"}, "No character set up by Animate was found in this scene")
            return {"CANCELLED"}
        try:
            if is_on(rig):
                apply(context.scene, rig, False)
                self.report({"INFO"}, "Skirt Follows Legs is off: the skirt hangs from the hips as before")
                return {"FINISHED"}
            count = apply(context.scene, rig, True)
        except ValueError as error:   # raised before anything changed (no character, or a linked rig)
            self.report({"WARNING"}, "Skirt Follows Legs not set up: %s" % error)
            return {"CANCELLED"}
        # Any other error goes on to @character.transaction (merged review #4): it puts the rig's properties back,
        # logs one ERROR line in Activity and pushes no undo step; apply() has put the bones back itself.
        if not count:
            self.report({"WARNING"}, "No skirt or coat hangs next to the legs (Clothes bones near the thighs)")
            return {"CANCELLED"}
        self.report({"INFO"}, "Skirt Follows Legs: %d clothes chain%s follow the thighs. Make Spring again to "
                    "bake the swing around it" % (count, "" if count == 1 else "s"))
        return {"FINISHED"}


def draw(layout, rig):
    """The Skirt Follows Legs toggle in Hair & cloth (pressed while on)."""
    if rig is None or not _thighs(rig):
        return
    layout.operator(KYOUSHVI_OT_SkirtFollow.bl_idname, icon="MOD_CLOTH", depress=is_on(rig))


def register():
    if not KYOUSHVI_OT_SkirtFollow.is_registered:
        bpy.utils.register_class(KYOUSHVI_OT_SkirtFollow)


def unregister():
    if KYOUSHVI_OT_SkirtFollow.is_registered:
        bpy.utils.unregister_class(KYOUSHVI_OT_SkirtFollow)
