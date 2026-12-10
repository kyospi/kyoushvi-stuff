# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""One keying model for the face, hand and mouth controls (U-05, audit UX-09).

Before this there were three: the mouth buttons keyed on every click (their own Key toggle, on by default), the
face expression buttons had another Key toggle, and Neutral, Relax Hands and Mirror Hands never keyed. A slider
or button change on a slider that already had keys snapped back at the next frame change, without a word.

Now one switch decides, and it is Blender's own Auto-key (the record button of the Timeline,
`scene.tool_settings.use_keyframe_insert_auto`): there is no second copy that can disagree with it.
- Sliders (face, Fist, Spread, fingers) are plain properties: with Auto-key on, Blender keys a slider that already
  has keys when you drag it, so the change survives a scrub (the snap-back case). A slider without keys keeps its
  value anyway; Key Expression / Key Hands (or I over the slider) give it its first key.
- Buttons that set many sliders at once (mouth shapes and expressions, face expressions, Neutral, Relax Hands,
  Mirror Hands) key the sliders they change at the current frame when Auto-key is on, as the user's own keys
  (keyops, no feature), and key nothing when it is off.
`mirror()` gives the old toggle properties (Scene.ky_face_key, Scene.ky_mouth_key) as views of the same switch, so
panels that still draw them show and set Auto-key itself.

API: is_on(context_or_scene) -> bool; mirror(description) -> BoolProperty; draw(layout, context) -> the toggle;
     values(entries) -> {path: value}; key_changes(context, rig, entries, before, group) -> keys written
     (entries: [(home, prop, data path)]). Spec: docs/kyoushvi/specs/U-05.md.
"""
from bpy.props import BoolProperty

from setup_wizard.kyoushvi import keyops

LABEL = "Auto-key"
TIP = ("Blender's own Auto-key (the record button of the Timeline). On: the face, hand and mouth buttons key what "
       "they change at this frame, and dragging a slider that already has keys keys it again, so the change stays "
       "when the frame changes. Off: changes are only shown until the frame changes")


def _scene(context_or_scene):
    return getattr(context_or_scene, "scene", None) or context_or_scene


def is_on(context_or_scene):
    """True when Blender's Auto-key is on for this scene (a context or a scene)."""
    scene = _scene(context_or_scene)
    settings = getattr(scene, "tool_settings", None)
    return bool(settings is not None and settings.use_keyframe_insert_auto)


def _get(scene):
    return is_on(scene)


def _set(scene, value):
    scene.tool_settings.use_keyframe_insert_auto = bool(value)


def mirror(description=TIP):
    """A Scene BoolProperty that reads and writes Blender's Auto-key (nothing of its own is stored)."""
    return BoolProperty(name=LABEL, description=description, get=_get, set=_set)


def draw(layout, context, text=LABEL):
    """The one Auto-key toggle (Blender's own setting) for a section of the panel."""
    layout.prop(context.scene.tool_settings, "use_keyframe_insert_auto", text=text, toggle=True, icon="REC")


def values(entries):
    """{data path: current value} of [(home, prop, data path)] (the state before a button changes them)."""
    return {path: float(home[prop]) for home, prop, path in entries if prop in home}


def key_changes(context, rig, entries, before, group):
    """With Auto-key on: key, at the current frame, every slider of `entries` whose value differs from `before`
    (values()), as the user's own keys. Returns how many were keyed (0 with Auto-key off)."""
    if rig is None or not is_on(context):
        return 0
    frame = context.scene.frame_current
    writer = keyops.Writer(rig, None)
    count = 0
    for home, prop, path in entries:
        if prop not in home or path not in before:
            continue
        value = float(home[prop])
        if abs(value - before[path]) <= 1e-6:
            continue
        writer.keys(path, 0, [frame], [value], group=group)
        count += 1
    if count:
        writer.commit()
    return count


def changed_by(context, rig, entries, group, change):
    """Run change() (a button's work on the sliders of `entries`) and key what it changed when Auto-key is on."""
    before = values(entries)
    result = change()
    key_changes(context, rig, entries, before, group)
    return result

