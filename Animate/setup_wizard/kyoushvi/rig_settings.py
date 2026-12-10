# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Per-character settings: every character keeps its own panel values (S1-05).

The Animate panel draws scene properties (scene.ky_walk_stride, scene.ky_magic_strength, ...), but the results live
on each rig. With two characters in one scene, picking the other one used to light a red "Update" that nothing had
earned, and Make then used the first character's Feel and Strength (UX-V2, ENG-11, RELIABILITY-06). Now:

- Each rig object carries a PropertyGroup, `rig.ky_settings` (KYOUSHVI_PG_RigSettings): `ky_schema`, the version of
  Animate's data layout on that rig (stamped by migrate.py), and the rig's own values by key ("walk_stride", ...).
- Scene properties named with proxy() are UI proxies: the panel shows the values of one character, the one in
  `scene.ky_panel_rig`. When the picked character changes (sync()), the panel's values are stored on the character
  it showed and the new character's stored values are loaded: proxies declared `first` (the style enums) before
  the rest, because a style's update rewrites the sliders. A character with nothing stored keeps what the panel
  shows, as before S1-05, and stores it from then on.
- Changing a proxy in the panel writes it back to the shown character at once (its update callback is wrapped).
  Loading never runs a proxy's own update (no side effects on other characters) unless it is declared
  `load_update` (the walk style, so a style row and its sliders always agree).

Public API (for every lane):
    get(rig, key, default=<panel value>, *, scene=None) -> value
    set(rig, key, value, *, scene=None) -> bool
    remove(rig, key) -> bool; values(rig) -> dict; schema(rig) -> int; stamp(rig, version=SCHEMA)
    view(scene, rig) -> object whose attributes read like the scene's, but with `rig`'s values for the proxies
    proxy(name, feature, *, first=False, load_update=False) -> Proxy
    scene_property(name, prop, feature, *, first=False, load_update=False): register a proxy scene property
    proxies(feature=None) -> [Proxy]; proxy_of(name_or_key) -> Proxy | None; drop(name) -> bool
    with paused(): panel values change without being stored and without the panel switching character
    shown(scene) -> rig | None; sync(scene, view_layer=None) -> rig | None; load(scene, rig); flush(scene, rig=None)
    adopt(scene, rig): the panel's values become rig's own, and the panel shows it (migrate.py, older files)
    facts(rig) -> dict (Copy Debug Info)
Spec: docs/kyoushvi/specs/S1-05.md.
"""
import math

import bpy
from bpy.app.handlers import persistent
from bpy.props import IntProperty, PointerProperty
from bpy.types import PropertyGroup

from setup_wizard.kyoushvi import activity, character

SCHEMA = 1                 # Animate's data layout on a rig; migrate.py upgrades rigs below it
GROUP = "ky_settings"      # Object: the PropertyGroup
VALUES = "values"          # inside the group: {key: value}
SHOWN_PROP = "ky_panel_rig"  # Scene: the character whose values the panel's proxies show now
_MISSING = object()
_SIMPLE = (bool, int, float, str)


class KYOUSHVI_PG_RigSettings(PropertyGroup):
    """Animate's own data on a character's rig object."""
    ky_schema: IntProperty(
        name="Animate Data Version", default=0, min=0, options={"HIDDEN"},
        description="Which layout Animate's data on this character has. Files from older Animate versions are "
                    "upgraded when they open")


# ---------------------------------------------------------------- the store on the rig
def _group(rig):
    return getattr(rig, GROUP, None) if rig is not None else None


def _writable(rig):
    """Whether Animate may write on `rig`: not linked from another file, and editable."""
    try:
        return rig is not None and rig.library is None and bool(rig.is_editable)
    except ReferenceError:   # the rig was deleted: there is nothing to write on
        return False


def _stored(rig):
    """The rig's stored values (an IDPropertyGroup), or None when nothing is stored."""
    group = _group(rig)
    return group.get(VALUES) if group is not None else None


def _plain(value):
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if hasattr(value, "to_list"):
        return value.to_list()
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _same(a, b):
    """Equal as settings: floats within float32 rounding, lists item by item, a bool never equal to a number."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(float(a), float(b), rel_tol=1e-6, abs_tol=1e-7)
    return a == b


def _check_value(key, value):
    if isinstance(value, _SIMPLE):
        return value
    if isinstance(value, (list, tuple)) and all(isinstance(item, (bool, int, float)) for item in value):
        return list(value)
    raise ValueError("Setting %r must be a bool, int, float, str or a list of numbers, not %r" % (key, value))


def _put(rig, key, value):
    """Store one value; returns True when it changed."""
    value = _check_value(key, _plain(value))
    stored = _stored(rig)
    if stored is not None and key in stored and _same(_plain(stored[key]), value):
        return False
    group = _group(rig)
    if stored is None:
        group[VALUES] = {}
        stored = group[VALUES]
    stored[key] = value
    return True


def values(rig):
    """{key: value} stored on the rig (a copy; empty when nothing is stored)."""
    stored = _stored(rig)
    return {key: _plain(stored[key]) for key in stored.keys()} if stored is not None else {}


def schema(rig):
    """Version of Animate's data layout on the rig: 0 for a rig no Animate since S1-05 has seen."""
    group = _group(rig)
    return int(group.ky_schema) if group is not None else 0


def stamp(rig, version=SCHEMA):
    """Note that the rig's data has layout `version` (migrate.py calls it after upgrading)."""
    if _writable(rig) and schema(rig) != version:
        _group(rig).ky_schema = version


def remove(rig, key):
    """Forget a stored value. Returns True when there was one."""
    stored = _stored(rig)
    if stored is None or key not in stored or not _writable(rig):
        return False
    del stored[key]
    return True


def facts(rig):
    """What Copy Debug Info shows about a rig's own settings."""
    if rig is None:
        return None
    return {"schema": schema(rig), "values": values(rig)}


# ---------------------------------------------------------------- proxies: scene properties that show one rig
class Proxy:
    """A scene property that shows the value of the character the panel shows."""
    __slots__ = ("name", "key", "feature", "first", "load_update", "original")

    def __init__(self, name, feature, first=False, load_update=False):
        self.name = name
        self.key = key_of(name)
        self.feature = feature
        self.first = bool(first)
        self.load_update = bool(load_update)
        self.original = None   # the property definition before its update was wrapped

    def __repr__(self):
        return "Proxy(%r, feature=%r, first=%r, load_update=%r)" % (self.name, self.feature, self.first,
                                                                     self.load_update)


_proxies = {}         # scene property name -> Proxy (declaration order)
_wrapped = {}         # scene property name -> the definition before it was wrapped
_state = {"loading": 0, "paused": 0, "hooked": False}

# The settings of a character, by feature. Each lane may take its rows over (proxy() in its own register()):
# a second declaration of the same name only updates it.
DEFAULTS = (
    ("walk", "ky_walk_style", True, True), ("walk", "ky_walk_body", True, False),
    ("walk", "ky_walk_mode", True, False), ("walk", "ky_walk_cycles"), ("walk", "ky_walk_stride"),
    ("walk", "ky_walk_step_height"), ("walk", "ky_walk_bounce"), ("walk", "ky_walk_hip_sway"),
    ("walk", "ky_walk_arm_swing"), ("walk", "ky_walk_looseness"), ("walk", "ky_walk_foot_roll"),
    ("walk", "ky_walk_arm_spread"), ("walk", "ky_walk_arm_clear"),
    ("walk", "ky_walk_cycle"),
    ("dance", "ky_bounce_style", True, False), ("dance", "ky_bounce_flip"), ("dance", "ky_bounce_follow"),
    ("dance", "ky_bounce_bpm"), ("dance", "ky_bounce_half"),
    ("idle", "ky_idle_intensity"), ("idle", "ky_idle_breath"), ("idle", "ky_overlap_delay"),
    ("ragdoll", "ky_ragdoll_mode", True, False), ("ragdoll", "ky_ragdoll_length"), ("ragdoll", "ky_ragdoll_push"),
    ("ragdoll", "ky_ragdoll_muscle"), ("ragdoll", "ky_ragdoll_root_support"), ("ragdoll", "ky_ragdoll_stiffness"),
    ("magic", "ky_magic_overlap"), ("magic", "ky_magic_easing"), ("magic", "ky_magic_breathing"),
    ("magic", "ky_magic_hair"), ("magic", "ky_magic_chest"), ("magic", "ky_magic_blinks"),
    ("magic", "ky_magic_eyes"), ("magic", "ky_magic_eyes_gap"), ("magic", "ky_magic_eyes_reach"),
    ("magic", "ky_magic_eyes_center_blink"), ("magic", "ky_magic_strength"),
    ("lipsync", "ky_lipsync_path"), ("lipsync", "ky_lipsync_lyrics"), ("lipsync", "ky_lipsync_strength"),
    ("lipsync", "ky_lipsync_jaw"),
    ("spring", "ky_spring_preset_hair", True, False), ("spring", "ky_spring_preset", True, False),
    ("spring", "ky_spring_collide"), ("spring", "ky_spring_collide_scene"),
    ("spring", "ky_spring_limit"), ("spring", "ky_spring_softness"), ("spring", "ky_spring_method"),   # W-09
    ("spring", "ky_spring_after_physics"),   # W-09 round 2
    ("spring", "ky_sway_strength"), ("spring", "ky_sway_speed"),
    ("chest", "ky_chest_bounce"), ("chest", "ky_chest_bounce_strength"),
)
# ky_bounce_strength is a "dance" proxy too, declared in bounce.register() (S1-31).
# Not proxies on purpose: ky_lipsync_sound (get/set over the timeline's strips: S1-70), the hair/clothes on-off
# toggles and ky_motion_target (scene-wide switches), and everything of Shot, Render, Look, the library and the picker.


def key_of(name):
    """The key a scene property's value is stored under on a rig: "ky_walk_stride" -> "walk_stride"."""
    return name[3:] if name.startswith("ky_") else name


def proxy(name, feature, *, first=False, load_update=False):
    """Declare scene property `name` a per-character setting of `feature`. Safe to repeat (updates the
    declaration). `first`: loaded before the others (a style enum whose update rewrites sliders). `load_update`:
    its own update callback also runs when a character's value is loaded. Once hook() has run (after register),
    the property is wrapped right away when it exists."""
    spec = _proxies.get(name)
    if spec is None:
        spec = _proxies[name] = Proxy(name, feature, first, load_update)
    else:
        spec.feature, spec.first, spec.load_update = feature, bool(first), bool(load_update)
    if _state["hooked"] and hasattr(bpy.types.Scene, name):
        _wrap_proxy(spec)
    return spec


def drop(name):
    """Stop keeping scene property `name` per character (its definition is put back unwrapped when it still is
    the wrapped one). Values already stored on rigs stay. Returns True when it was a proxy."""
    spec = _proxies.pop(name, None)
    definition = _wrapped.pop(name, None)
    current = _definition(name)
    if definition is not None and current is not None and _is_ours(current):
        setattr(bpy.types.Scene, name, definition)
    return spec is not None


class paused:
    """with rig_settings.paused(): ... changes panel values without storing them on a character, and without
    the panel switching character (a script that sets scene values for a moment, a test building an old file)."""

    def __enter__(self):
        _state["paused"] += 1
        return self

    def __exit__(self, *_exc):
        _state["paused"] -= 1
        return False


def scene_property(name, prop, feature, *, first=False, load_update=False):
    """Register `Scene.<name> = prop` as a per-character setting in one call (for a module's register())."""
    setattr(bpy.types.Scene, name, prop)
    return proxy(name, feature, first=first, load_update=load_update)


def proxies(feature=None):
    """The declared proxies (of `feature`), in load order: `first` ones before the rest."""
    found = [spec for spec in _proxies.values() if feature is None or spec.feature == feature]
    return [spec for spec in found if spec.first] + [spec for spec in found if not spec.first]


def proxy_of(name_or_key):
    spec = _proxies.get(name_or_key)
    if spec is not None:
        return spec
    return next((spec for spec in _proxies.values() if spec.key == name_or_key), None)


def _definition(name):
    """The registered definition of Scene.<name> (bpy.props' deferred property), or None."""
    found = getattr(bpy.types.Scene, name, None)
    return found if hasattr(found, "function") and hasattr(found, "keywords") else None


def _is_ours(definition):
    return getattr((definition.keywords or {}).get("update"), "ky_rig_settings", False)


def _rewrap(name, make_update):
    """Register Scene.<name> again with its update callback wrapped. Returns True when it is wrapped now."""
    definition = _definition(name)
    if definition is None:
        return False
    if _is_ours(definition):
        return True
    keywords = {key: value for key, value in definition.keywords.items() if key != "attr"}
    if "get" in keywords or "set" in keywords:
        raise ValueError("Scene.%s is computed (get/set), so it cannot hold a character's value" % name)
    update = make_update(keywords.get("update"))
    update.ky_rig_settings = True
    keywords["update"] = update
    _wrapped[name] = definition
    setattr(bpy.types.Scene, name, definition.function(**keywords))
    return True


def _check_type(spec):
    prop = bpy.types.Scene.bl_rna.properties.get(spec.name)
    if prop is None:
        return
    if prop.type in ("POINTER", "COLLECTION") or (prop.type == "ENUM" and prop.is_enum_flag):
        raise ValueError("Scene.%s is a %s property; only numbers, switches, text and single choices can be "
                         "kept per character" % (spec.name, prop.type.lower()))


def _wrap_proxy(spec):
    _check_type(spec)

    def make_update(original):
        def update(scene, context):
            _proxy_changed(spec, original, scene, context)
        return update

    if _rewrap(spec.name, make_update):
        spec.original = _wrapped.get(spec.name)
        return True
    return False


def _wrap_picker():
    def make_update(original):
        def update(scene, context):
            if original is not None:
                original(scene, context)
            sync(scene, getattr(context, "view_layer", None))
        return update

    return _rewrap(character.CHARACTER_PROP, make_update)


def hook():
    """Wrap the update of every declared proxy that is registered, and of the picker (Scene.ky_character), so a
    change in the panel is stored on the character at once. Called by kyoushvi.register() after every part
    registered; safe to repeat. Returns the names wrapped; a proxy that cannot be one gets a WARNING line."""
    _state["hooked"] = True
    done = []
    for spec in proxies():
        try:
            if _wrap_proxy(spec):
                done.append(spec.name)
        except ValueError as error:
            activity.log(None, activity.WARNING, "Animate keeps %s for all characters together: %s" % (
                spec.name, error))
    if _wrap_picker():
        done.append(character.CHARACTER_PROP)
    return done


def unhook():
    """Put back the property definitions hook() wrapped (when they are still the wrapped ones)."""
    _state["hooked"] = False
    for name, definition in list(_wrapped.items()):
        current = _definition(name)
        if current is not None and _is_ours(current):
            setattr(bpy.types.Scene, name, definition)
        spec = _proxies.get(name)
        if spec is not None:
            spec.original = None
    _wrapped.clear()


def is_hooked(name):
    """Whether Scene.<name>'s update is wrapped now."""
    definition = _definition(name)
    return definition is not None and _is_ours(definition)


# ---------------------------------------------------------------- which character the panel shows
def shown(scene):
    """The character whose values the panel's proxies show now, or None."""
    try:
        return getattr(scene, SHOWN_PROP, None) if scene is not None else None
    except ReferenceError:   # the scene itself was freed
        return None


def _read(scene, spec):
    return _plain(getattr(scene, spec.name))


def _set_shown(scene, rig):
    if shown(scene) != rig:
        setattr(scene, SHOWN_PROP, rig)


def flush(scene, rig=None):
    """Store the panel's values on `rig` (default: the character the panel shows). Returns how many changed."""
    rig = shown(scene) if rig is None else rig
    if not _writable(rig):
        return 0
    changed = 0
    for spec in proxies():
        if hasattr(scene, spec.name):
            changed += _put(rig, spec.key, _read(scene, spec))
    return changed


def adopt(scene, rig):
    """The panel's values become `rig`'s own (stored on it) and the panel shows `rig`, without loading anything:
    a file from before S1-05 showed the picked character's settings in the scene. Returns how many changed."""
    if not _writable(rig):
        return 0
    changed = flush(scene, rig)
    _state["loading"] += 1
    try:
        _set_shown(scene, rig)
    finally:
        _state["loading"] -= 1
    return changed


def load(scene, rig):
    """Show `rig`'s stored values in the panel (the `first` proxies first) and remember that it shows `rig`.
    Values the rig has not stored stay as they are. Returns the names whose value changed."""
    stored = values(rig)
    changed, problems = [], []
    _state["loading"] += 1
    try:
        for spec in proxies():
            if spec.key not in stored or not hasattr(scene, spec.name):
                continue
            value = stored[spec.key]
            if _same(_read(scene, spec), value):
                continue
            try:
                setattr(scene, spec.name, value)
            except (TypeError, ValueError) as error:   # an enum item that is gone, a value of another type
                problems.append("%s (%s)" % (spec.name, error))
                continue
            changed.append(spec.name)
        _set_shown(scene, rig)
    finally:
        _state["loading"] -= 1
    if problems:
        activity.log(None, activity.WARNING, "%s's stored settings could not all be shown: %s. The panel keeps its "
                     "own value there" % (character.display_name(rig), "; ".join(problems)))
    return changed


def _busy():
    if _state["loading"] or _state["paused"] or character.in_transaction():
        return True
    from setup_wizard.kyoushvi import jobs
    return jobs.busy()


def sync(scene, view_layer=None):
    """Make the panel show the character the buttons work on now (character.current()). When that changed, the
    panel's values are stored on the character it showed, and the new one's are loaded (then stored too, so a
    character with nothing stored keeps the values it was shown with). Returns the character shown, or None.
    Nothing changes while a value is being loaded, inside a button's transaction or while a job runs."""
    if scene is None or not hasattr(scene, SHOWN_PROP) or _busy():
        return shown(scene)
    rig = character.current(scene=scene, view_layer=view_layer)
    before = shown(scene)
    if rig is None or rig == before:
        return before   # no character to show: the panel keeps the last one's values
    if before is not None:
        flush(scene, before)
    load(scene, rig)
    flush(scene, rig)
    return rig


def _proxy_changed(spec, original, scene, context):
    """A proxy's update: store the new value on the character the panel shows, then run the property's own
    update (while a value is loaded: only for `load_update` proxies, and nothing is stored)."""
    if _state["loading"]:
        if spec.load_update and original is not None:
            original(scene, context)
        return
    if _state["paused"]:
        if original is not None:
            original(scene, context)
        return
    rig = shown(scene)
    if rig is None:   # the panel showed nobody yet: show the character now, keeping the value just set
        value = _read(scene, spec)
        rig = sync(scene, getattr(context, "view_layer", None))
        if rig is not None and not _same(_read(scene, spec), value):
            _state["loading"] += 1
            try:
                setattr(scene, spec.name, value)
            finally:
                _state["loading"] -= 1
    if rig is not None and _writable(rig):
        _put(rig, spec.key, _read(scene, spec))
    if original is not None:
        original(scene, context)


# ---------------------------------------------------------------- reading and writing one character's values
def _window_scene():
    return getattr(bpy.context, "scene", None)


def get(rig, key, default=_MISSING, *, scene=None):
    """The value of setting `key` ("walk_stride", or the scene property name) for `rig`.

    While the panel of `scene` (default: the window's scene) shows `rig`, the panel's value; else the value stored
    on the rig; else `default`. Without a default, a proxy's key falls back to the panel's value and any other key
    to None."""
    spec = proxy_of(key)
    store_key = spec.key if spec is not None else key
    scene = scene if scene is not None else _window_scene()
    if spec is not None and scene is not None and hasattr(scene, spec.name) and shown(scene) == rig:
        return _read(scene, spec)
    stored = _stored(rig)
    if stored is not None and store_key in stored:
        return _plain(stored[store_key])
    if default is not _MISSING:
        return default
    if spec is not None and scene is not None and hasattr(scene, spec.name):
        return _read(scene, spec)
    return None


def set(rig, key, value, *, scene=None):  # noqa: A001 - the module's API reads rig_settings.set(rig, key, value)
    """Store `value` for setting `key` on `rig`. When the panel of `scene` (default: the window's scene) shows
    `rig` and `key` is a proxy, the panel shows the new value too (its own update does not run). Returns True when
    the stored value changed. Raises ValueError for a linked rig or a value that cannot be stored."""
    if not _writable(rig):
        raise ValueError("%s is linked from another file or not editable: its settings cannot change" % (
            getattr(rig, "name", rig),))
    spec = proxy_of(key)
    changed = _put(rig, spec.key if spec is not None else key, value)
    scene = scene if scene is not None else _window_scene()
    if spec is not None and scene is not None and hasattr(scene, spec.name) and shown(scene) == rig:
        _state["loading"] += 1
        try:
            if not _same(_read(scene, spec), _plain(value)):
                setattr(scene, spec.name, value)
        finally:
            _state["loading"] -= 1
    return changed


class View:
    """Read `rig`'s settings like the scene's: `view(scene, rig).ky_walk_stride`. A proxy gives the rig's value (the
    panel's while the panel shows the rig, else the stored one, else the panel's); any other attribute is the
    scene's own. Read only."""
    __slots__ = ("_scene", "_rig", "_live")

    def __init__(self, scene, rig):
        object.__setattr__(self, "_scene", scene)
        object.__setattr__(self, "_rig", rig)
        object.__setattr__(self, "_live", rig is None or shown(scene) == rig)

    def __getattr__(self, name):
        scene = object.__getattribute__(self, "_scene")
        spec = _proxies.get(name)
        if spec is None or object.__getattribute__(self, "_live"):
            return getattr(scene, name)
        stored = _stored(object.__getattribute__(self, "_rig"))
        if stored is not None and spec.key in stored:
            return _plain(stored[spec.key])
        return getattr(scene, name)

    def __setattr__(self, name, value):
        raise AttributeError("a settings view is read only; use rig_settings.set(rig, key, value)")


def view(scene, rig):
    return View(scene, rig)


# ---------------------------------------------------------------- Blender glue
@persistent
def _on_depsgraph(scene, depsgraph):
    """The picked character can change without the picker: the active object, a hidden or deleted rig."""
    sync(scene, getattr(depsgraph, "view_layer", None))


_CLASSES = (KYOUSHVI_PG_RigSettings,)


def register():
    for spec in DEFAULTS:
        feature, name = spec[0], spec[1]
        first = spec[2] if len(spec) > 2 else False
        load_update = spec[3] if len(spec) > 3 else False
        proxy(name, feature, first=first, load_update=load_update)
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    setattr(bpy.types.Object, GROUP, PointerProperty(type=KYOUSHVI_PG_RigSettings, options={"HIDDEN"}))
    setattr(bpy.types.Scene, SHOWN_PROP, PointerProperty(
        name="Panel Character", type=bpy.types.Object, options={"HIDDEN"},
        description="The character whose settings the Animate panel shows now"))
    if _on_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)


def unregister():
    if _on_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph)
    unhook()
    for owner, name in ((bpy.types.Scene, SHOWN_PROP), (bpy.types.Object, GROUP)):
        if hasattr(owner, name):
            delattr(owner, name)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
    _proxies.clear()
