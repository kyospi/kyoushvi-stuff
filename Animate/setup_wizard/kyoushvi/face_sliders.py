# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Face sliders: one slider per expression (shape key) of the character, in a panel.

Kyoushvi found the in-viewport face rigs hard to control (R1.6), so every expression shape key gets a
plain slider. The slider is a custom property ("kyf_<key name>") on the head bone (on the rig object for a rig
without one; see slider_home.py), keyframed in the same action as the body. A driver adds the slider's value to the shape key with that name on every mesh
of the character (PMX models split one face over many meshes, each with the same keys). Keys a face
rig already drives keep their driver and get the slider added on top, so the old face rig still works.
Shape keys known to break the mesh (character_profile.py: NTE TD_Pout and the jawOpen_*_CLO correctives) get no
slider (S1-71). Clear Face Sliders asks first when it would delete keys or a set expression.
Spec: docs/kyoushvi/specs/R1.md (R1.6), docs/kyoushvi/specs/S1-71.md.
"""
import hashlib
import json

import bpy
from bpy.props import CollectionProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import PropertyGroup, UIList
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import autokey, character_profile, keyops, slider_home
from setup_wizard.kyoushvi import performance_mode as pm

PREFIX = "kyf_"
_VARIABLE = "kyf"
_RECORD = "ky_face_drivers"     # on each mesh's shape key datablock: {data path: [type, expression] or None}
_NAMES = "ky_face_keys"         # on the rig: JSON list of the shape key names that have a slider
_KEPT = "ky_face_unsafe_kept"   # on the rig: JSON list of unsafe keys whose older slider stays, because it has keys
_SKIP = character_profile.FACE_SKIP
CATEGORIES = character_profile.FACE_CATEGORIES


def category(name):
    return next((key for key, pattern in CATEGORIES if pattern.search(name)), "OTHER")


def prop_name(name):
    """The rig property of a shape key. ID property names hold at most 63 bytes."""
    prop = PREFIX + name
    if len(prop.encode("utf-8")) <= 63:
        return prop
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()[:6]
    short = prop
    while len((short + "~" + digest).encode("utf-8")) > 63:
        short = short[:-1]
    return short + "~" + digest


def _path(name):
    return 'key_blocks["%s"].value' % bpy.utils.escape_identifier(name)


# The sliders live on the head bone, so their keys show with the head only (slider_home.py).
HOLDERS = character_profile.FACE_SLIDER_HOLDERS


def holder(rig):
    """The pose bone the face sliders live on, or None (then the rig object)."""
    return slider_home.holder(rig, HOLDERS)


def owner(rig):
    """What holds the face sliders: the head bone, or the rig object."""
    return holder(rig) or rig


def slider_path(rig, prop):
    """Data path (from the rig object) of a face slider."""
    return slider_home.path(holder(rig), prop)


def needs_update(rig):
    """Sliders made before they moved to the head bone (Update moves them, values and keys stay), or sliders of
    shape keys known to break the mesh that Update can take away (S1-71)."""
    if not is_set_up(rig):
        return False
    if holder(rig) is not None and slider_home.on_object(rig, PREFIX):
        return True
    kept = set(kept_unsafe(rig))
    return any(name not in kept for name in unsafe_sliders(rig))


def unsafe_sliders(rig):
    """{name: reason} of the rig's sliders whose shape key is known to break the mesh (made before S1-71)."""
    return character_profile.unsafe_face_keys(names(rig), character_profile.game_of(rig))


def kept_unsafe(rig):
    """Unsafe sliders that stay because they have keys (Update never deletes keys)."""
    if rig is None or _KEPT not in rig:
        return []
    return list(json.loads(rig[_KEPT]))


def current_rig(context):
    """The character whose face the panel shows: the one every Animate feature works on (spec R2)."""
    return pm.current_rig(context)


def face_keys(scene, rig, unsafe=False):
    """{shape key name: [(mesh object, key block), ...]} for the rig's meshes, in the order of the mesh
    with the most keys. Keys that break the mesh on this character's game (character_profile) are left out
    unless `unsafe`."""
    meshes = [obj for obj in pm.character_meshes(scene, [rig])
              if obj.data.shape_keys and len(obj.data.shape_keys.key_blocks) > 1]
    meshes.sort(key=lambda obj: -len(obj.data.shape_keys.key_blocks))
    game = character_profile.game_of(rig)
    found = {}
    for obj in meshes:
        key = obj.data.shape_keys
        for block in key.key_blocks:
            if block == key.reference_key or _SKIP.search(block.name):
                continue
            if not unsafe and character_profile.face_key_problem(block.name, game):
                continue
            found.setdefault(block.name, []).append((obj, block))
    return found


def _driven(obj, name):
    key = obj.data.shape_keys
    return bool(key.animation_data and key.animation_data.drivers.find(_path(name)))


def names(rig):
    return json.loads(rig.get(_NAMES, "[]")) if rig is not None else []


def is_set_up(rig):
    return bool(names(rig))


def _expression_of(driver):
    """The driver as a scripted expression, so the slider can be added to it."""
    if driver.type == "SCRIPTED":
        return driver.expression
    variables = [v.name for v in driver.variables if v.name != _VARIABLE]
    if not variables:
        return "0"
    if driver.type == "SUM":
        return "+".join(variables)
    if driver.type == "AVERAGE":
        return "(%s)/%d" % ("+".join(variables), len(variables))
    return "%s(%s)" % (driver.type.lower(), ",".join(variables))   # MIN / MAX


def _add_variable(driver, rig, prop):
    variable = driver.variables.new()
    variable.name = _VARIABLE
    variable.type = "SINGLE_PROP"
    variable.targets[0].id_type = "OBJECT"
    variable.targets[0].id = rig
    variable.targets[0].data_path = slider_path(rig, prop)


def slider_keys(rig):
    """{slider property: key count} of the face slider curves in the rig's own action slot."""
    counts = {}
    if rig is None:
        return counts
    for curve in keyops.fcurves(rig):
        path = curve.data_path
        if not path.endswith('"]') or not len(curve.keyframe_points):
            continue
        prop = keyops.unescape_identifier(path[path.rfind('["') + 2:-2])
        if prop.startswith(PREFIX):
            counts[prop] = counts.get(prop, 0) + len(curve.keyframe_points)
    return counts


def _release(key, path, original):
    """Give the shape key's driver at `path` back as it was before its slider (or remove it, `original` None)."""
    drivers = key.animation_data.drivers if key.animation_data else None
    fcurve = drivers.find(path) if drivers is not None else None
    if fcurve is None:
        return
    if original is None:
        drivers.remove(fcurve)
        return
    driver = fcurve.driver
    variable = driver.variables.get(_VARIABLE)
    if variable is not None:
        driver.variables.remove(variable)
    driver.type = original[0]
    driver.expression = original[1]


def _drop_slider(scene, rig, name):
    """Take one slider away (an unsafe key's, made before S1-71): its drivers, its curve and its property. The
    shape key goes back to 0 when its slider was the only thing driving it, so the broken shape leaves the face."""
    path = _path(name)
    for obj in pm.character_meshes(scene, [rig]):
        key = obj.data.shape_keys
        if key is None or _RECORD not in key:
            continue
        record = json.loads(key[_RECORD])
        if path not in record:
            continue
        original = record.pop(path)
        _release(key, path, original)
        if original is None and name in key.key_blocks:
            key.key_blocks[name].value = 0.0
        key[_RECORD] = json.dumps(record)
    prop = prop_name(name)
    paths = {slider_path(rig, prop), slider_home.path(None, prop)}
    keyops.remove_fcurves(rig, lambda curve: curve.data_path in paths)
    owner(rig).pop(prop, None)
    rig.pop(prop, None)


def set_up(scene, rig):
    """Give every expression of the character a slider. Returns the number of sliders."""
    return set_up_report(scene, rig)["count"]


def set_up_report(scene, rig):
    """set_up, with what happened to the shape keys that break the mesh (character_profile): {"count": sliders,
    "left_out": [unsafe keys without a slider], "removed": [unsafe sliders made before, taken away now],
    "kept": [unsafe sliders made before that stay because they have keys], "reasons": {name: why}}."""
    every = face_keys(scene, rig, unsafe=True)
    unsafe = character_profile.unsafe_face_keys(every, character_profile.game_of(rig))
    had = set(names(rig))
    keyed = slider_keys(rig)
    kept = [name for name in unsafe if name in had and keyed.get(prop_name(name))]
    removed = [name for name in unsafe if name in had and name not in kept]
    for name in removed:
        _drop_slider(scene, rig, name)
    keys = {name: blocks for name, blocks in every.items() if name not in unsafe or name in kept}
    slider_home.move(rig, holder(rig), slider_home.on_object(rig, PREFIX))   # sliders made before: to the head
    home = owner(rig)
    touched = []
    for name, blocks in keys.items():
        prop = prop_name(name)
        low = min(block.slider_min for _obj, block in blocks)
        high = max(block.slider_max for _obj, block in blocks)
        if prop not in home:   # start where the key is now, so making the sliders changes nothing on screen
            home[prop] = 0.0 if any(_driven(obj, name) for obj, _block in blocks) else blocks[0][1].value
        home.id_properties_ui(prop).update(min=low, max=high, soft_min=low, soft_max=high, default=0.0,
                                           description="Face expression '%s'" % name)
        for obj, block in blocks:
            key = obj.data.shape_keys
            record = json.loads(key.get(_RECORD, "{}"))
            path = _path(name)
            fcurve = key.animation_data.drivers.find(path) if key.animation_data else None
            if path in record:
                touched.append(fcurve)
                continue
            if fcurve is None:
                fcurve = block.driver_add("value")
                fcurve.keyframe_points.clear()   # no 0..1 mapping curve: the key follows the slider exactly
                fcurve.driver.type = "SUM"
                _add_variable(fcurve.driver, rig, prop)
                record[path] = None
            else:
                driver = fcurve.driver
                record[path] = [driver.type, driver.expression]
                expression = _expression_of(driver)
                driver.type = "SCRIPTED"
                _add_variable(driver, rig, prop)
                driver.expression = "(%s)+%s" % (expression, _VARIABLE)
            touched.append(fcurve)
            key[_RECORD] = json.dumps(record)
    rig[_NAMES] = json.dumps(list(keys))
    if kept:
        rig[_KEPT] = json.dumps(kept)
    else:
        rig.pop(_KEPT, None)
    fill_list(rig)
    # Properties added from Python reach the evaluated rig only when it is tagged. A driver evaluated before
    # that (an undo push evaluates the scene) cannot find its slider and stays marked invalid, so both are
    # taken care of here.
    rig.update_tag()
    for fcurve in touched:
        if fcurve is not None:
            fcurve.driver.is_valid = True
    return {"count": len(keys), "left_out": [name for name in unsafe if name not in kept], "removed": removed,
            "kept": kept, "reasons": unsafe}


def remove(scene, rig):
    """Take the sliders away again; face rig drivers get their own expression back."""
    for obj in pm.character_meshes(scene, [rig]):
        key = obj.data.shape_keys
        if key is None or _RECORD not in key:
            continue
        record = json.loads(key[_RECORD])
        for path, original in record.items():
            _release(key, path, original)
        del key[_RECORD]
    props = {prop_name(name) for name in names(rig)}
    slider_home.remove_keys(rig, PREFIX)
    home = owner(rig)
    for prop in props:
        home.pop(prop, None)
        rig.pop(prop, None)
    rig.pop(_NAMES, None)
    rig.pop(_KEPT, None)
    rig.ky_face_items.clear()


def what_clear_deletes(rig):
    """(keys, sliders not at 0) that Clear Face Sliders would take away: for its confirmation."""
    if not is_set_up(rig):
        return 0, 0
    home = owner(rig)
    keys = sum(slider_keys(rig).values())
    set_values = sum(1 for name in names(rig) if abs(float(home.get(prop_name(name), 0.0))) > 1e-6)
    return keys, set_values


def zero(rig):
    home = owner(rig)
    for name in names(rig):
        home[prop_name(name)] = 0.0
    rig.update_tag()


def entries(rig):
    """[(home, prop, data path)] of every face slider (for autokey.key_changes)."""
    home = owner(rig)
    return [(home, prop, slider_path(rig, prop)) for prop in (prop_name(name) for name in names(rig)) if prop in home]


def key_all(rig, frame):
    """Keyframe every face slider at a frame (in the rig's action, group "Face")."""
    count = 0
    home = owner(rig)
    for name in names(rig):
        prop = prop_name(name)
        if prop in home:
            home.keyframe_insert('["%s"]' % bpy.utils.escape_identifier(prop), frame=frame, group="Face")
            count += 1
    return count


def fill_list(rig):
    rig.ky_face_items.clear()
    unsafe = unsafe_sliders(rig)
    for name in names(rig):
        item = rig.ky_face_items.add()
        item.name = name
        item.prop = prop_name(name)
        item.category = category(name)
        item.unsafe = unsafe.get(name, "")


# ---------------------------------------------------------------- Blender glue
class KYOUSHVI_PG_FaceItem(PropertyGroup):
    prop: StringProperty()
    category: StringProperty()
    unsafe: StringProperty()   # why the shape key breaks the mesh (an older slider kept for its keys), or ""


def labels(rig):
    """{shape key: plain label or ""} for the slider list (U-04, face_semantic.slider_labels); {} on any error, so
    the list still draws with the raw names."""
    from setup_wizard.kyoushvi import face_semantic
    try:
        return face_semantic.slider_labels(rig)
    except Exception:  # noqa: BLE001 - a label must never stop the panel from drawing
        return {}


def label_of(rig, name):
    """The text a face slider shows: its plain label, else the raw shape key name (kept in the tooltip)."""
    return labels(rig).get(name) or name


class KYOUSHVI_UL_FaceSliders(UIList):
    bl_idname = "KYOUSHVI_UL_FaceSliders"

    def draw_item(self, _context, layout, data, item, _icon, _active_data, _active_property, _index=0, _flt_flag=0):
        home = owner(data)
        if item.prop in home:
            # a shape key known to break the mesh, kept because it has keys: the warning icon says "avoid".
            # U-04: the plain label; the raw shape key name is in the tooltip (the slider's description)
            layout.prop(home, '["%s"]' % bpy.utils.escape_identifier(item.prop), text=label_of(data, item.name),
                        slider=True, icon="ERROR" if item.unsafe else "NONE")
        else:
            layout.label(text=item.name, icon="ERROR")

    def filter_items(self, context, data, propname):
        items = getattr(data, propname)
        wanted = context.scene.ky_face_category
        flags = [self.bitflag_filter_item if wanted == "ALL" or item.category == wanted else 0 for item in items]
        if self.filter_name:   # the search finds a slider by its plain label or its shape key name
            text = self.filter_name.lower()
            shown = labels(data)
            flags = [flag if text in item.name.lower() or text in (shown.get(item.name) or "").lower() else 0
                     for flag, item in zip(flags, items)]
        return flags, []


class _FaceOperator(Operator):
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return current_rig(context) is not None


class KYOUSHVI_OT_FaceSetUp(_FaceOperator):
    bl_idname = "kyoushvi.face_set_up"
    bl_label = "Make Face Sliders"
    bl_description = ("Give every facial expression of the character a slider in this panel. The sliders can be "
                      "keyframed like any other value; the old face controls keep working too. Their keys show "
                      "with the head bone (Update moves sliders made before onto it, keys included). Shape keys "
                      "known to break the face (NTE pout sticker and jaw correctives) get no slider")

    def execute(self, context):
        rig = current_rig(context)
        made = set_up_report(context.scene, rig)
        if not made["count"]:
            self.report({"WARNING"}, "This character has no facial expression shape keys")
            return {"CANCELLED"}
        notes = []
        if made["left_out"]:
            notes.append("%d shape keys that break the face left out (%s)" % (
                len(made["left_out"]), character_profile.describe_unsafe(made["left_out"])))
        if made["removed"]:
            notes.append("their %d older sliders removed" % len(made["removed"]))
        if made["kept"]:
            notes.append("%d kept because they have keys (marked with a warning icon): %s" % (
                len(made["kept"]), character_profile.describe_unsafe(made["kept"])))
        self.report({"WARNING"} if made["kept"] else {"INFO"},
                    "%d face sliders made%s" % (made["count"], "; " + "; ".join(notes) if notes else ""))
        return {"FINISHED"}


class KYOUSHVI_OT_FaceKey(_FaceOperator):
    bl_idname = "kyoushvi.face_key"
    bl_label = "Key Face"
    bl_description = "Keyframe every face slider at the current frame, so the expression is saved there"

    def execute(self, context):
        count = key_all(current_rig(context), context.scene.frame_current)
        self.report({"INFO"}, "Face keyed at frame %d (%d sliders)" % (context.scene.frame_current, count))
        return {"FINISHED"}


class KYOUSHVI_OT_FaceZero(_FaceOperator):
    bl_idname = "kyoushvi.face_zero"
    bl_label = "Neutral Face"
    bl_description = ("Set every face slider back to 0 (a neutral face). With Auto-key on, the sliders that move are "
                      "keyed at this frame; with it off, nothing is keyed")

    def execute(self, context):
        rig = current_rig(context)
        autokey.changed_by(context, rig, entries(rig), "Face", lambda: zero(rig))
        return {"FINISHED"}


class KYOUSHVI_OT_FaceRemove(_FaceOperator):
    bl_idname = "kyoushvi.face_remove"
    bl_label = "Clear Face Sliders"
    bl_description = ("Take the face sliders away again, with every key on them (it asks first when there are "
                      "keys or a set expression). The original face controls stay as they were")

    def invoke(self, context, event):
        rig = current_rig(context)
        keys, set_values = what_clear_deletes(rig)
        if not keys and not set_values:
            return self.execute(context)
        lost = []
        if keys:
            lost.append("%d face key%s" % (keys, "" if keys == 1 else "s"))
        if set_values:
            lost.append("%d slider%s not at 0" % (set_values, "" if set_values == 1 else "s"))
        return context.window_manager.invoke_confirm(
            self, event, title="Clear Face Sliders?", confirm_text="Clear", icon="WARNING",
            message="This deletes %s on %s. Ctrl+Z brings them back" % (
                " and ".join(lost), rig.get("gacha_character") or rig.name))

    def execute(self, context):
        rig = current_rig(context)
        keys, _set_values = what_clear_deletes(rig)
        remove(context.scene, rig)
        self.report({"INFO"}, "Face sliders removed (%d key%s deleted · Ctrl+Z)" % (keys, "" if keys == 1 else "s"))
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_PG_FaceItem, KYOUSHVI_UL_FaceSliders, KYOUSHVI_OT_FaceSetUp, KYOUSHVI_OT_FaceKey,
            KYOUSHVI_OT_FaceZero, KYOUSHVI_OT_FaceRemove)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    bpy.types.Object.ky_face_items = CollectionProperty(type=KYOUSHVI_PG_FaceItem)
    bpy.types.Object.ky_face_index = IntProperty(default=0)
    bpy.types.Scene.ky_face_category = EnumProperty(
        name="Face Part", default="ALL", description="Which face sliders to show",
        items=[("ALL", "All", "Every face slider"), ("EYES", "Eyes", "Blinks, eye shapes, pupils"),
               ("BROWS", "Brows", "Eyebrow shapes"), ("MOUTH", "Mouth", "Mouth shapes and vowels"),
               ("OTHER", "Other", "Cheeks, blush, effects and the rest")])


def unregister():
    for name in ("ky_face_items", "ky_face_index"):
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
    if hasattr(bpy.types.Scene, "ky_face_category"):
        del bpy.types.Scene.ky_face_category
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
