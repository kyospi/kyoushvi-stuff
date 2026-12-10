# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The character Animate works on, and the safety net around its Make, Update and Clear buttons (S1-04).

Which character
    all_rigs(scene) -> [rig]       every rig a setup made in the scene, hidden or not (scene-wide work: Fast preview)
    rigs(context) -> [rig]         the ones a button can work on: in the view layer, visible and editable (not linked)
    current(context) -> rig | None the one the buttons work on: the picked one, else the active object's, else the first
    scene_rig(scene, view_layer)   current() without a context
    problem(rig, view_layer) -> "" or why that rig cannot be worked on, in plain words
    why_none(context) -> ""        or why current() is None
    pick(context, rig) -> ""       make `rig` the one (or say why not); in Pose Mode the pose moves to it as well
    rig_of(obj, rigs), is_character(obj), display_name(rig)
  rigs() and current() are memoized in a window: one sidebar redraw asks dozens of times (every poll and header).
  The memo is keyed on an update counter (every depsgraph update, file load, undo and redo moves it), the scene,
  the view layer and the object count, and lives at most MAX_AGE seconds. It is dropped before undo, redo and file
  loads free data, and a hit whose object was deleted (Blender then invalidates its Python reference) or changed
  pointer is thrown away, so it never hands out a deleted object. It is off in background mode (scripts change the
  scene between calls without updates); set_memo(True) turns it on for tests.

The buttons
    poll_rig(cls, context, modes=None) -> rig | None   for an operator's poll(): None, with the reason as the
        button's tooltip (poll_message_set), when there is no usable character, the mode is not Object or Pose Mode,
        Pose Mode is on another rig, or a long job is running.
    RigOperator                    mixin whose poll() is poll_rig()
    @transaction / @transaction(owners=fn)   runs an operator's execute() in a Transaction. If it raises: everything
        the transaction holds is put back, one red ERROR line goes to Activity (traceback in the history and the log
        file), the user gets a plain-language report, and it returns {'CANCELLED'}, so results.made() never runs and
        no undo step is pushed. When something could not be put back, an UNDO operator returns {'FINISHED'} instead
        (flagged with failed(), so results still skips it): the half-done state is one undo step, and the line says
        to press Ctrl+Z.
    Transaction(context, owners, name)   the same as a with-block for code that is not an operator
    in_transaction(), failed(operator), last_failure()

What a transaction holds: for each owner (default: current(context)) its whole action (keyops.hold: one copy made in
C, a few milliseconds also for 584 curves x 1800 keys, removed again when the button ends), the action and slot it
uses, its NLA tracks and strips, its custom properties and transforms and those of its pose bones; for the file:
which objects, actions and scenes exist (new ones are removed again), the scene's frame range, current frame and
frame rate, the sequencer's strips (new ones are removed) and the window's scene. Not held: drivers, constraints,
modifiers, shape-key values, materials, scene settings other than the frames. Something that was deleted (an
object, an action, an NLA track) cannot be brought back; that counts as "could not put everything back".

Spec: docs/kyoushvi/specs/S1-04.md.
"""
import functools
import sys
import time
import traceback

import bpy
from bpy.app.handlers import persistent

GAME_KEY = "gacha_game"          # stamped on the rig by every game's setup
MOTION_SOURCE_KEY = "ky_motion_source"  # W-07: external Rigify rig for Copy/Save Motion only (never a character)
CHARACTER_PROP = "ky_character"  # Scene: the character picked in the Animate panel (animate_ui)
MODES = frozenset({"OBJECT", "POSE"})
MAX_AGE = 0.5                    # seconds a memoized rig list may be reused, whatever the counter says
_RIGIFY_LIMB = (
    "foot_ik.L", "foot_ik.R", "foot_fk.L", "foot_fk.R",
    "thigh_fk.L", "thigh_fk.R", "upper_arm_fk.L", "upper_arm_fk.R",
    "hand_ik.L", "hand_ik.R",
)

_MODE_NAMES = {
    "EDIT_MESH": "Edit Mode", "EDIT_ARMATURE": "Edit Mode", "EDIT_CURVE": "Edit Mode", "EDIT_CURVES": "Edit Mode",
    "EDIT_SURFACE": "Edit Mode", "EDIT_TEXT": "Edit Mode", "EDIT_METABALL": "Edit Mode", "EDIT_LATTICE": "Edit Mode",
    "EDIT_GREASE_PENCIL": "Edit Mode", "EDIT_POINTCLOUD": "Edit Mode", "SCULPT": "Sculpt Mode",
    "SCULPT_CURVES": "Sculpt Mode", "SCULPT_GREASE_PENCIL": "Sculpt Mode", "PAINT_WEIGHT": "Weight Paint",
    "PAINT_VERTEX": "Vertex Paint", "PAINT_TEXTURE": "Texture Paint", "PARTICLE": "Particle Edit",
    "PAINT_GREASE_PENCIL": "Draw Mode", "WEIGHT_GREASE_PENCIL": "Weight Paint", "VERTEX_GREASE_PENCIL": "Vertex Paint",
}


# ---------------------------------------------------------------- telling a character
def is_character(obj):
    return obj is not None and obj.type == "ARMATURE" and bool(obj.get(GAME_KEY))


def display_name(rig):
    """The character's name as the panel, the picker and the Activity lines show it (U-04): the name typed on the
    card, else the per-game rule on the setup folder or model name (character_profile.display_name), else the rig's
    own name."""
    from setup_wizard.kyoushvi import character_profile
    return character_profile.display_name(rig, rig.name)


def all_rigs(scene):
    """Every rig a setup made in `scene`, also hidden, excluded or linked ones: for work on the whole scene."""
    return [obj for obj in scene.objects if is_character(obj)]


def _has_rigify_controls(obj):
    pose = getattr(obj, "pose", None)
    if pose is None:
        return False
    bones = pose.bones
    return "torso" in bones and "root" in bones and any(name in bones for name in _RIGIFY_LIMB)


def is_motion_source(obj):
    """True when `obj` is an external rig marked for Copy Motion / Save Motion only (W-07; never a character)."""
    return obj is not None and obj.type == "ARMATURE" and not is_character(obj) and bool(obj.get(MOTION_SOURCE_KEY))


def can_be_motion_source(obj):
    """True when `obj` is a non-Animate Rigify rig that can be marked as a motion source (W-07)."""
    return obj is not None and obj.type == "ARMATURE" and not is_character(obj) and _has_rigify_controls(obj)


def all_motion_sources(scene):
    """Every rig marked as a motion source in `scene` (W-07); never included in all_rigs()."""
    return [obj for obj in scene.objects if is_motion_source(obj)]


def copy_sources(scene):
    """Every rig Copy Motion / Save Motion can read from: Animate characters plus marked motion sources (W-07)."""
    return all_rigs(scene) + all_motion_sources(scene)


def _has_animation(obj):
    anim = getattr(obj, "animation_data", None)
    if anim is None:
        return False
    return anim.action is not None or (anim.use_nla and len(anim.nla_tracks) > 0)


def current_motion_source(context=None, *, scene=None, view_layer=None):
    """The marked motion source to save from (W-07): active one if marked, else the first usable one in the scene."""
    scene, view_layer = _scene_and_layer(context, scene, view_layer)
    if scene is None:
        return None
    marked = [obj for obj in all_motion_sources(scene) if not problem(obj, view_layer)]
    if not marked:
        return None
    active = view_layer.objects.active if view_layer is not None else None
    rig = rig_of(active, marked)
    return rig if rig is not None else marked[0]


def candidate_motion_source(context=None, *, scene=None, view_layer=None):
    """A non-Animate Rigify rig in the scene that is not marked yet (W-07): active rig first, else animated, else
    first usable one in scene order."""
    scene, view_layer = _scene_and_layer(context, scene, view_layer)
    if scene is None:
        return None
    candidates = [
        obj for obj in scene.objects
        if can_be_motion_source(obj) and not is_motion_source(obj) and not problem(obj, view_layer)
    ]
    if not candidates:
        return None
    active = view_layer.objects.active if view_layer is not None else None
    rig = rig_of(active, candidates)
    if rig is not None:
        return rig
    animated = next((obj for obj in candidates if _has_animation(obj)), None)
    return animated if animated is not None else candidates[0]


def mark_motion_source(rig, enabled=True):
    """Mark or unmark an external Rigify rig as a motion source (W-07). Never touches gacha_game."""
    global _motion_source_epoch
    if enabled:
        if not can_be_motion_source(rig):
            raise ValueError("Not a non-Animate Rigify rig")
        rig[MOTION_SOURCE_KEY] = True
    else:
        if rig is not None and MOTION_SOURCE_KEY in rig:
            del rig[MOTION_SOURCE_KEY]
    _motion_source_epoch += 1
    invalidate()


def rig_of(obj, rigs):
    """The character rig `obj` belongs to: the rig itself, or the rig a mesh is deformed by or parented to."""
    if obj is None:
        return None
    if obj in rigs:
        return obj
    if obj.type == "MESH":
        for modifier in obj.modifiers:
            if modifier.type == "ARMATURE" and modifier.object in rigs:
                return modifier.object
    if obj.parent is not None and obj.parent in rigs:
        return obj.parent
    return None


def _layer_collections(view_layer, obj):
    """[(layer collection, excluded)] of the collections `obj` is in, `excluded` also counting a parent's checkbox."""
    homes = set(obj.users_collection)
    found = []
    stack = [(view_layer.layer_collection, False)]
    while stack:
        layer, parent_excluded = stack.pop()
        excluded = parent_excluded or layer.exclude
        if layer.collection in homes:
            found.append((layer, excluded))
        stack.extend((child, excluded) for child in layer.children)
    return found


def _hidden_reason(obj, view_layer, label):
    layers = _layer_collections(view_layer, obj)
    if layers and all(excluded for _layer, excluded in layers):
        return "%s's collection is unticked in the Outliner (excluded from this view layer). Tick it to use %s" % (
            label, label)
    if obj.hide_viewport:
        return "%s is turned off in viewports. Turn it on with the screen icon in the Outliner" % label
    if view_layer.objects.get(obj.name) != obj:
        return "%s is not in this view layer" % label   # hide_get() would raise for it
    if obj.hide_get(view_layer=view_layer):
        return "%s is hidden. Show it with the eye icon in the Outliner, or Alt+H in the 3D view" % label
    return "%s is in a hidden collection. Show that collection in the Outliner" % label


def problem(obj, view_layer=None):
    """Why the buttons cannot work on `obj` in `view_layer`, in plain words; "" when they can."""
    if obj is None:
        return "There is no character"
    try:
        label = display_name(obj)
    except ReferenceError:
        return "That character was deleted"
    if obj.library is not None:
        return ("%s is linked from another file, so Animate cannot change it. Make it a Library Override first "
                "(Object > Library Override > Make)" % label)
    if not obj.is_editable:
        return ("%s is a library override that cannot be edited. Make it editable first (Outliner, right-click > "
                "Library Override > Make Editable)" % label)
    if view_layer is not None and not obj.visible_get(view_layer=view_layer):
        return _hidden_reason(obj, view_layer, label)
    return ""


# ---------------------------------------------------------------- the memo
_epoch = 0
_motion_source_epoch = 0
_memo = {}
_memo_on = None   # None: on in a window, off in background mode
_MISS = object()
_stats = {"hits": 0, "misses": 0}


class _Stale(Exception):
    """A memoized object is gone or is another one now."""


def invalidate(*_args):
    """Forget every memoized rig list (called by the handlers; call it after changing which rigs exist)."""
    global _epoch
    _epoch += 1
    _memo.clear()


def motion_source_epoch():
    """Counter bumped only when motion-source marks or file/undo state change (keeps X-03 transform caches warm)."""
    return _motion_source_epoch


@persistent
def _on_change(*_args):
    invalidate()


# The character picked last in this session, per scene name. Picking writes ID data (Scene.ky_character, the
# selection, the active object), so Ctrl+Z after a Make used to take the pick back too, and the next Make landed on
# the other character (review fix). The pick is a choice, not an edit: after undo and redo it is put back while
# that character still exists. Opening a file forgets it.
_LAST_PICK = {}


@persistent
def _keep_pick(*_args):
    global _motion_source_epoch
    _motion_source_epoch += 1
    invalidate()
    context = bpy.context
    scene = getattr(context, "scene", None)
    name = _LAST_PICK.get(scene.name) if scene is not None else None
    rig = bpy.data.objects.get(name) if name else None
    if rig is None or rig.name not in scene.objects or getattr(scene, CHARACTER_PROP, None) == rig:
        return
    view_layer = context.view_layer
    if problem(rig, view_layer):
        return
    mode = context.mode
    if mode == "OBJECT" or (mode == "POSE" and view_layer.objects.active == rig):
        pick(context, rig)
    elif mode != "POSE":   # Edit, Sculpt, paint: only the pick (pick() does the same there)
        setattr(scene, CHARACTER_PROP, rig)
        invalidate()


@persistent
def _forget_pick(*_args):
    global _motion_source_epoch
    _motion_source_epoch += 1
    invalidate()
    _LAST_PICK.clear()


_HANDLERS = ("depsgraph_update_post", "load_pre", "load_post", "undo_pre", "undo_post", "redo_pre", "redo_post")


def set_memo(enabled):
    """True / False forces the memo on or off; None goes back to the default (on unless in background mode)."""
    global _memo_on
    _memo_on = enabled
    invalidate()


def memo_enabled():
    return _memo_on if _memo_on is not None else not bpy.app.background


def memo_stats():
    """{"hits", "misses"} since the last reset_stats(): how often a memoized list was reused."""
    return dict(_stats)


def reset_stats():
    _stats.update(hits=0, misses=0)


def _pointer(obj):
    return obj.as_pointer() if obj is not None else 0


def _key(kind, scene, view_layer, extra=()):
    return (kind, _epoch, scene.as_pointer(), _pointer(view_layer), len(bpy.data.objects)) + tuple(extra)


def _recall(key):
    hit = _memo.get(key)
    if hit is None or time.monotonic() - hit[0] > MAX_AGE:
        return _MISS
    return hit[1]


def _remember(key, value):
    if len(_memo) > 64:
        _memo.clear()
    _memo[key] = (time.monotonic(), value)


def _entry(obj):
    return obj, obj.as_pointer()


def _resolve(entry):
    """The memoized object, checked first: a deleted object's Python reference raises ReferenceError (Blender
    invalidates it when the ID is freed), and the memo is dropped before undo, redo and file loads free data."""
    obj, pointer = entry
    try:
        if obj.as_pointer() != pointer:
            raise _Stale(pointer)
    except ReferenceError:
        raise _Stale(pointer) from None
    return obj


# ---------------------------------------------------------------- which character
def _layer_for(scene, view_layer):
    """`view_layer` when it belongs to `scene`; else the window's one for that scene; else its first used one."""
    if view_layer is not None and view_layer.id_data == scene:
        return view_layer
    context = bpy.context
    if context.scene == scene and getattr(context, "view_layer", None) is not None:
        return context.view_layer
    layers = list(scene.view_layers)
    return next((layer for layer in layers if layer.use), layers[0] if layers else None)


def _scene_and_layer(context, scene, view_layer):
    if context is not None:
        scene = scene if scene is not None else getattr(context, "scene", None)
        view_layer = view_layer if view_layer is not None else getattr(context, "view_layer", None)
    if scene is None:
        scene = bpy.context.scene
    if scene is None:
        return None, None
    return scene, _layer_for(scene, view_layer)


def _scan(scene, view_layer):
    return [obj for obj in scene.objects if is_character(obj) and not problem(obj, view_layer)]


def rigs(context=None, *, scene=None, view_layer=None):
    """The characters a button can work on now, in scene order: in the view layer, visible and editable."""
    scene, view_layer = _scene_and_layer(context, scene, view_layer)
    if scene is None:
        return []
    if not memo_enabled():
        return _scan(scene, view_layer)
    key = _key("rigs", scene, view_layer)
    cached = _recall(key)
    if cached is not _MISS:
        try:
            found = [_resolve(entry) for entry in cached]
        except _Stale:
            found = _MISS  # an object in the memo was freed or replaced: scan again below
        if found is not _MISS:
            _stats["hits"] += 1
            return found
    _stats["misses"] += 1
    found = _scan(scene, view_layer)
    _remember(key, tuple(_entry(obj) for obj in found))
    return found


def _choose(found, picked, active):
    if picked is not None and picked in found:
        return picked
    rig = rig_of(active, found)
    if rig is not None:
        return rig
    return found[0] if found else None


def current(context=None, *, scene=None, view_layer=None):
    """The character every Animate button works on, or None (spec R2, S1-04).

    The one picked in the panel; else the active object's character; else the first one. Only rigs() count: a
    hidden, excluded or linked character is never worked on behind the user's back (why_none() says why)."""
    scene, view_layer = _scene_and_layer(context, scene, view_layer)
    if scene is None:
        return None
    picked = getattr(scene, CHARACTER_PROP, None)
    active = view_layer.objects.active if view_layer is not None else None
    if not memo_enabled():
        return _choose(rigs(scene=scene, view_layer=view_layer), picked, active)
    key = _key("current", scene, view_layer, (_pointer(picked), _pointer(active)))
    cached = _recall(key)
    if cached is not _MISS:
        try:
            rig = _resolve(cached) if cached is not None else None
        except _Stale:
            rig = _MISS  # the memoized rig was freed or replaced: choose again below
        if rig is not _MISS:
            _stats["hits"] += 1
            return rig
    rig = _choose(rigs(scene=scene, view_layer=view_layer), picked, active)
    _remember(key, _entry(rig) if rig is not None else None)
    return rig


def scene_rig(scene, view_layer=None):
    """current() for a scene (and view layer) instead of a context."""
    return current(scene=scene, view_layer=view_layer)


def why_none(context=None, *, scene=None, view_layer=None):
    """Why current() is None, in plain words; "" when there is a character to work on."""
    scene, view_layer = _scene_and_layer(context, scene, view_layer)
    if scene is None:
        return "There is no scene"
    if current(scene=scene, view_layer=view_layer) is not None:
        return ""
    every = all_rigs(scene)
    if not every:
        return "Set up a character first (Character tab)"
    picked = getattr(scene, CHARACTER_PROP, None)
    rig = picked if picked is not None and picked in every else every[0]
    reason = problem(rig, view_layer)
    if len(every) > 1:
        return "None of the %d characters can be used now. %s" % (len(every), reason)
    return reason


def _deselect_all(view_layer):
    for obj in view_layer.objects:
        if obj.select_get(view_layer=view_layer):
            obj.select_set(False, view_layer=view_layer)


def pick(context, rig):
    """Make `rig` the character the buttons work on. Returns "" or why it was not picked.

    In Object Mode the rig also becomes the active, selected object. In Pose Mode on another rig, the pose moves to
    `rig`, so the rig being posed and the rig the buttons write to are the same one (RELIABILITY-09). In other modes
    (Edit, Sculpt, paint) only the pick changes: the buttons wait for Object or Pose Mode anyway."""
    scene, view_layer = context.scene, context.view_layer
    reason = problem(rig, view_layer)
    if reason:
        return reason
    _LAST_PICK[scene.name] = rig.name   # kept out of undo: see _keep_pick
    previous = getattr(scene, CHARACTER_PROP, None)
    if previous != rig:
        setattr(scene, CHARACTER_PROP, rig)
    invalidate()
    from setup_wizard.kyoushvi import rig_settings
    rig_settings.sync(scene, view_layer)   # the panel shows this character's own settings now (S1-05)
    active = view_layer.objects.active
    mode = context.mode
    if mode == "OBJECT":
        if active != rig:
            _deselect_all(view_layer)
            rig.select_set(True, view_layer=view_layer)
            view_layer.objects.active = rig
        return ""
    if mode == "POSE" and active != rig and rig.type == "ARMATURE":
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
            _deselect_all(view_layer)
            rig.select_set(True, view_layer=view_layer)
            view_layer.objects.active = rig
            bpy.ops.object.mode_set(mode="POSE")
        except RuntimeError as error:
            if previous != rig:
                setattr(scene, CHARACTER_PROP, previous)
            if previous is not None:
                _LAST_PICK[scene.name] = previous.name
            else:
                _LAST_PICK.pop(scene.name, None)
            invalidate()
            return "Pose Mode could not move to %s (%s). Go back to Object Mode and pick it again" % (
                display_name(rig), error)
        invalidate()
    return ""


# ---------------------------------------------------------------- the buttons: poll
def mode_name(mode):
    if mode in _MODE_NAMES:
        return _MODE_NAMES[mode]
    return "Edit Mode" if mode.startswith("EDIT") else mode.replace("_", " ").title() + " Mode"


def _modes_text(modes):
    names = [name for mode, name in (("OBJECT", "Object Mode"), ("POSE", "Pose Mode")) if mode in modes]
    return " or ".join(names) if names else "another mode"


def blocker(context, modes=MODES):
    """(rig, reason): the character a button would work on, and why it cannot run now ("" when it can)."""
    rig = current(context)
    if rig is None:
        return None, why_none(context)
    mode = getattr(context, "mode", "OBJECT") or "OBJECT"
    if mode not in modes:
        how = " (Tab)" if mode.startswith("EDIT") else " (the mode menu at the top left of the 3D view)"
        return rig, "Leave %s first%s: this button works in %s" % (mode_name(mode), how, _modes_text(modes))
    if mode == "POSE":
        active = getattr(context, "active_object", None)
        if active is not None and active != rig and active.type == "ARMATURE" and rig.mode != "POSE":
            return rig, ("Pose Mode is on %s, but this button works on %s. Pick %s under Character, or go back "
                         "to Object Mode" % (display_name(active), display_name(rig), display_name(active)))
    jobs = sys.modules.get("setup_wizard.kyoushvi.jobs")
    if jobs is not None and jobs.would_refuse():
        return rig, jobs.busy_text()
    return rig, ""


def poll_rig(cls, context, modes=None):
    """For an operator's poll(): the character it works on, or None with the reason as the button's tooltip."""
    rig, reason = blocker(context, modes if modes is not None else getattr(cls, "ky_modes", MODES))
    if reason:
        set_message = getattr(cls, "poll_message_set", None)
        if set_message is not None:
            set_message(reason)
        return None
    return rig


class RigOperator:
    """Mixin for an operator that works on the character: poll() is poll_rig(). Put it before Operator in the
    bases. `ky_modes` lists the modes it runs in (Object and Pose Mode by default)."""
    ky_modes = MODES

    @classmethod
    def poll(cls, context):
        return poll_rig(cls, context) is not None


# ---------------------------------------------------------------- the buttons: transaction
_TRANSFORMS = ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")
_ANIMATION = ("action_blend_type", "action_influence", "action_extrapolation")

_stack = []            # transactions running now, innermost last
_last_failure = None


class Problem:
    """One thing a rollback could not put back."""
    __slots__ = ("what", "error", "details")

    def __init__(self, what, error, details):
        self.what, self.error, self.details = what, error, details

    def __repr__(self):
        return "%s: %s: %s" % (self.what, type(self.error).__name__, self.error)


def _plain(value):
    """An ID property's value as plain Python (groups to dicts, arrays to lists); anything else as it is."""
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return to_dict()
    to_list = getattr(value, "to_list", None)
    if callable(to_list):
        return to_list()
    return value


def _custom(target):
    """{key: (value, ui data or None)} of `target`'s custom properties."""
    saved = {}
    for key in target.keys():
        value = _plain(target[key])
        ui = None
        if isinstance(value, (int, float, str, list)):   # bool is an int; groups and ID pointers keep no UI data
            try:
                ui = target.id_properties_ui(key).as_dict()
            except TypeError:  # this property type keeps no UI data (min, max, description): nothing to keep
                ui = None
        saved[key] = (value, ui)
    return saved


def _transforms(target):
    if not hasattr(target, "rotation_mode"):
        return None
    values = {"rotation_mode": target.rotation_mode}
    for name in _TRANSFORMS:
        values[name] = tuple(getattr(target, name))
    return values


def _put_custom(target, saved):
    for key in [key for key in target.keys() if key not in saved]:
        del target[key]
    for key, (value, ui) in saved.items():
        if key in target:
            now = _plain(target[key])
            if type(now) is type(value) and now == value:
                continue
        recreated = key not in target or type(_plain(target[key])) is not type(value)
        if recreated and key in target:
            del target[key]
        target[key] = value
        if recreated and ui:
            target.id_properties_ui(key).update(**ui)


def _put_transforms(target, values):
    if values is None:
        return
    if target.rotation_mode != values["rotation_mode"]:
        target.rotation_mode = values["rotation_mode"]   # first: changing the mode converts the rotation
    for name in _TRANSFORMS:
        if tuple(getattr(target, name)) != values[name]:
            setattr(target, name, values[name])


class _Owner:
    """What a transaction holds of one owner (a rig): keys, action, NLA, custom properties, transforms."""

    def __init__(self, owner):
        from setup_wizard.kyoushvi import keyops
        self.owner = owner
        self.name = owner.name
        self.keys = keyops.hold(owner)   # a copy of the action; KeyOpsError (a linked action) stops the transaction
        animation = owner.animation_data
        self.had_animation = animation is not None
        self.animation = {name: getattr(animation, name) for name in _ANIMATION} if animation is not None else None
        self.tracks = []
        if animation is not None:
            for track in animation.nla_tracks:
                self.tracks.append((track.as_pointer(), track.name,
                                    {strip.as_pointer() for strip in track.strips}))
        self.parts = [(None, _custom(owner), _transforms(owner))]
        pose = getattr(owner, "pose", None) if getattr(owner, "type", None) == "ARMATURE" else None
        if pose is not None:
            self.parts.extend((bone.name, _custom(bone), _transforms(bone)) for bone in pose.bones)

    def restore_tracks(self, problems):
        animation = self.owner.animation_data
        if animation is None:
            if self.tracks:
                problems.append(Problem("the NLA tracks of %s" % self.name, LookupError("they were removed"), ""))
            return
        kept = {pointer: strips for pointer, _name, strips in self.tracks}
        now = {track.as_pointer(): track for track in animation.nla_tracks}
        for pointer, track in now.items():
            if pointer not in kept:
                animation.nla_tracks.remove(track)
                continue
            for strip in [strip for strip in track.strips if strip.as_pointer() not in kept[pointer]]:
                track.strips.remove(strip)
            gone = kept[pointer] - {strip.as_pointer() for strip in track.strips}
            if gone:
                problems.append(Problem("NLA track '%s' of %s" % (track.name, self.name),
                                        LookupError("%d strip(s) were removed" % len(gone)), ""))
        for pointer, name, _strips in self.tracks:
            if pointer not in now:
                problems.append(Problem("NLA track '%s' of %s" % (name, self.name), LookupError("it was removed"), ""))

    def restore_keys(self):
        from setup_wizard.kyoushvi import keyops
        keyops.put_back(self.keys)

    def release(self):
        from setup_wizard.kyoushvi import keyops
        keyops.release(self.keys)

    def restore_animation(self):
        animation = self.owner.animation_data
        if animation is None:
            return
        if self.animation is not None:
            for name, value in self.animation.items():
                if getattr(animation, name) != value:
                    setattr(animation, name, value)
            return
        # It had no animation data: drop the empty one the failed button made (never one with drivers or tracks)
        if animation.action is None and not len(animation.nla_tracks) and not len(animation.drivers):
            self.owner.animation_data_clear()

    def restore_parts(self, problems):
        pose = getattr(self.owner, "pose", None) if getattr(self.owner, "type", None) == "ARMATURE" else None
        for bone_name, custom, transforms in self.parts:
            if bone_name is None:
                target = self.owner
            else:
                target = pose.bones.get(bone_name) if pose is not None else None
                if target is None:
                    problems.append(Problem("bone '%s' of %s" % (bone_name, self.name), LookupError("it is gone"), ""))
                    continue
            _put_transforms(target, transforms)
            _put_custom(target, custom)


class Transaction:
    """Remember the state a button may change, to put it back if the button fails (see the module docstring).

        with Transaction(context, [rig], "Make Walk") as tx:   # on an exception: rollback, then the exception goes on
            ...
    Or begin() / rollback() -> [Problem] / close() by hand. `owners` default to current(context)."""

    def __init__(self, context, owners=None, name="Animate"):
        self.context = context
        self.name = name
        if owners is None:
            rig = current(context)
            owners = [rig] if rig is not None else []
        unique = []
        for owner in owners:
            if owner is not None and owner not in unique:
                unique.append(owner)
        self.owners = unique
        self.states = []
        self.problems = []
        self.begun = False
        self.seconds = 0.0

    def begin(self):
        started = time.perf_counter()
        context = self.context
        self.scene = context.scene
        scene = self.scene
        self.frames = (scene.frame_start, scene.frame_end, scene.frame_current, scene.frame_subframe)
        self.rate = (scene.render.fps, scene.render.fps_base)
        self.window = getattr(context, "window", None)
        self.window_scene = self.window.scene if self.window is not None else None
        editor = scene.sequence_editor
        self.had_editor = editor is not None
        self.strips = {strip.as_pointer() for strip in editor.strips_all} if editor is not None else set()
        self.states = []
        try:
            for owner in self.owners:
                self.states.append(_Owner(owner))
        except Exception:
            self._release_holds()   # the copies made so far must not stay in the file
            raise
        # after the holds: their copies are ours, not "made by the button"
        self.objects = {obj.as_pointer() for obj in bpy.data.objects}
        self.actions = {action.as_pointer() for action in bpy.data.actions}
        self.scenes = {item.as_pointer() for item in bpy.data.scenes}
        self.begun = True
        self.seconds = time.perf_counter() - started
        return self

    def _release_holds(self):
        problems = []
        for state in self.states:
            self._attempt(problems, "the copy held of %s" % state.name, state.release)
        return problems

    def __enter__(self):
        return self.begin()

    def __exit__(self, kind, error, _traceback):
        if error is None:
            self.close()
        elif self.begun:
            self.rollback()
        return False

    def close(self):
        """Forget what was held (the button finished): the action copies go. Returns [Problem] (normally [])."""
        problems = self._release_holds()
        for problem in problems:
            print("Animate: %s could not drop %s: %r\n%s" % (self.name, problem.what, problem.error, problem.details),
                  file=sys.stderr)
        self.states = []
        self.begun = False
        return problems

    def _attempt(self, problems, what, function, *args):
        try:
            function(*args)
        except Exception as error:  # noqa: BLE001 - one part that cannot be put back must not stop the others
            problems.append(Problem(what, error, traceback.format_exc()))

    def rollback(self):
        """Put back what the transaction holds. Returns the [Problem] it could not put back (also in .problems)."""
        problems = []
        if not self.begun:
            return problems
        if self.window is not None and self.window_scene is not None:
            self._attempt(problems, "the window's scene", self._restore_window)
        for state in self.states:
            self._attempt(problems, "the NLA tracks of %s" % state.name, state.restore_tracks, problems)
        for state in self.states:
            self._attempt(problems, "the keyframes of %s" % state.name, state.restore_keys)
        for state in self.states:
            self._attempt(problems, "the action settings of %s" % state.name, state.restore_animation)
        self._attempt(problems, "the sequencer strips", self._restore_strips, problems)
        self._attempt(problems, "the objects it made", self._remove_new_objects, problems)
        self._attempt(problems, "the actions it made", self._remove_new_actions)
        self._attempt(problems, "the scenes it made", self._remove_new_scenes)
        self._attempt(problems, "the frame range", self._restore_frames)
        for state in self.states:
            self._attempt(problems, "the pose and properties of %s" % state.name, state.restore_parts, problems)
        problems.extend(self.close())
        self.problems = problems
        return problems

    def _restore_window(self):
        if self.window.scene != self.window_scene:
            self.window.scene = self.window_scene

    def _restore_strips(self, problems):
        editor = self.scene.sequence_editor
        if editor is None:
            if self.strips:
                problems.append(Problem("the sequencer", LookupError("its strips were removed"), ""))
            return
        for strip in [strip for strip in editor.strips if strip.as_pointer() not in self.strips]:
            editor.strips.remove(strip)
        left = {strip.as_pointer() for strip in editor.strips_all}
        if self.strips - left:
            problems.append(Problem("the sequencer", LookupError("%d strip(s) were removed" % len(self.strips - left)),
                                    ""))
        if not self.had_editor and not len(editor.strips_all):
            self.scene.sequence_editor_clear()

    def _remove_new_objects(self, problems):
        owners = {owner.as_pointer() for owner in self.owners}
        for obj in [obj for obj in bpy.data.objects if obj.as_pointer() not in self.objects]:
            if obj.as_pointer() not in owners and obj.library is None:
                bpy.data.objects.remove(obj, do_unlink=True)
        gone = len(self.objects - {obj.as_pointer() for obj in bpy.data.objects})
        if gone:
            problems.append(Problem("the objects", LookupError("%d object(s) were deleted" % gone), ""))

    def _remove_new_actions(self):
        for action in [action for action in bpy.data.actions if action.as_pointer() not in self.actions]:
            if action.library is None and action.users - int(action.use_fake_user) <= 0:
                bpy.data.actions.remove(action)

    def _remove_new_scenes(self):
        for item in [item for item in bpy.data.scenes if item.as_pointer() not in self.scenes]:
            if item != self.scene and not any(window.scene == item for window in bpy.context.window_manager.windows):
                bpy.data.scenes.remove(item)

    def _restore_frames(self):
        scene = self.scene
        start, end, frame, subframe = self.frames
        if (scene.render.fps, scene.render.fps_base) != self.rate:
            scene.render.fps, scene.render.fps_base = self.rate
        if (scene.frame_start, scene.frame_end) != (start, end):
            scene.frame_start, scene.frame_end = start, end
        if (scene.frame_current, scene.frame_subframe) != (frame, subframe):
            scene.frame_set(frame, subframe=subframe)  # before the pose goes back: frame_set evaluates the keys


def in_transaction():
    """True while a transaction() runs (Activity's own wrapper then leaves the error line to it)."""
    return bool(_stack)


def failed(operator):
    """True when `operator` stopped with an error inside transaction() (results.made() must not run)."""
    return bool(getattr(operator, "ky_failed", False))


def last_failure():
    """What the last failed transaction() said and did, or None: operator, label, error, text, restored,
    problems, result."""
    return dict(_last_failure) if _last_failure is not None else None


def _label(operator):
    cls = type(operator)
    return getattr(cls, "bl_label", "") or cls.__name__


def _owners(operator, context, owners):
    if owners is None:
        rig = current(context)
        return [rig] if rig is not None else []
    return list(owners(operator, context) or [])


def _report_failure(operator, context, label, error, problems, began=True):
    """One ERROR line (traceback in its details) and the operator's report; the set execute() returns."""
    global _last_failure
    from setup_wizard.kyoushvi import activity
    cause = "%s: %s" % (type(error).__name__, error)
    undoable = "UNDO" in (getattr(type(operator), "bl_options", None) or set())
    if not began:
        outcome = "It did not start, so nothing was changed."
    elif not problems:
        outcome = "Nothing was changed."
    elif undoable:
        outcome = "Animate could not put everything back: press Ctrl+Z to undo what is left."
    else:
        outcome = "Animate could not put everything back (%s)." % ", ".join(problem.what for problem in problems[:3])
    text = "%s stopped with an error: %s. %s Copy Debug Info in About has the details" % (label, cause, outcome)
    details = activity.error_details(error) or ""
    for problem in problems:
        details += "\nCould not put back %s: %s: %s\n%s" % (
            problem.what, type(problem.error).__name__, problem.error, problem.details)
    result = {"FINISHED"} if (began and problems and undoable) else {"CANCELLED"}
    operator.ky_failed = True
    _last_failure = {"operator": getattr(type(operator), "bl_idname", ""), "label": label, "error": cause,
                     "text": text, "restored": began and not problems, "problems": [repr(p) for p in problems],
                     "result": set(result)}
    print("Animate: %s\n%s" % (text, details), file=sys.stderr)
    activity.report(operator, activity.ERROR, text, details=details)
    return result


def transaction(execute=None, *, owners=None):
    """Decorate an operator's execute(self, context): it runs in a Transaction (see the module docstring).

    `owners(operator, context)` -> the IDs whose keys and properties are held; default [current(context)].
    Nested inside another transaction (a button that runs another), an error is put back here and raised on:
    the outermost transaction logs it once."""
    def wrap(function):
        @functools.wraps(function)
        def run(self, context):
            label = _label(self)
            try:
                tx = Transaction(context, _owners(self, context, owners), label).begin()
            except Exception as error:  # noqa: BLE001 - nothing was held, so the button must not start at all
                if _stack:
                    raise
                return _report_failure(self, context, label, error, [], began=False)
            _stack.append(tx)
            try:
                result = function(self, context)
            except Exception as error:  # noqa: BLE001 - every failure is put back, logged and reported below
                _stack.pop()
                problems = tx.rollback()
                if _stack:
                    raise
                return _report_failure(self, context, label, error, problems)
            _stack.pop()
            tx.close()
            return result

        run.ky_transaction = True
        return run

    return wrap(execute) if execute is not None else wrap


def is_transaction(function):
    return bool(getattr(function, "ky_transaction", False))


# ---------------------------------------------------------------- register
_PICK_HANDLERS = (("undo_post", _keep_pick), ("redo_post", _keep_pick), ("load_post", _forget_pick))


def register():
    for name in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_change not in handlers:
            handlers.append(_on_change)
    for name, function in _PICK_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if function not in handlers:
            handlers.append(function)
    invalidate()


def unregister():
    for name in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if _on_change in handlers:
            handlers.remove(_on_change)
    for name, function in _PICK_HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if function in handlers:
            handlers.remove(function)
    invalidate()
    _stack.clear()
