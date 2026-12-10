# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""The rig's own sidebar panels, tidied (Kyoushvi, 18 Nov 2026).

Every character rig carries its own "Rig Layers" and "Rig Properties" panels (a script in the .blend, written
when the rig was made). Kyoushvi asked for two changes:
- the solo buttons next to each bone collection show a pin instead of a star ("icon bintang ganti icon pin
  saja");
- the Rig Properties (FK/IK switches and the like for the selected bones) live inside Rig Layers, as one panel
  ("ini jadikan 1 di rig layer saja").
Both are done while the panels draw: the Rig Layers panel's layout is wrapped so a solo button drawn with the
star text gets the pin icon, and the Rig Properties panel's draw is called inside Rig Layers (in a fold, on top)
while its own panel is hidden. The scripts in the user's files are not changed, so every rig, old or new, gets
it, and turning the add-on off gives the original panels back.
The panels are registered when a file loads (or a rig is set up), so they are looked for every two seconds.
"""
import bpy
from bpy.app.handlers import persistent

_LAYERS = "VIEW3D_PT_rig_layers_"
_PROPERTIES = "VIEW3D_PT_rig_ui_"
_STAR = "★"            # the solo buttons' text in the rig scripts
_PIN = "PINNED"
_DONE = "_ky_tidied"        # on a panel class: already wrapped
_EVERY = 10.0               # slow safety-net timer (PERF-14): load_post handles normal loads; paused during playback

_last_counts = None         # (direct Panel subclass count, ((base_cls, sub_count), ...))
_has_pending = False        # True when an unregistered rig panel subclass was seen on the last scan
_registered = False


class PinLayout:
    """A layout that draws solo buttons ("is_solo" with the star as text) with a pin icon instead; everything
    else goes to the real layout unchanged, and the layouts it makes are wrapped the same way."""

    def __init__(self, layout):
        object.__setattr__(self, "_layout", layout)

    def __getattr__(self, name):
        attribute = getattr(self._layout, name)
        if name == "prop":
            return self._prop
        if callable(attribute):
            return lambda *args, **kwargs: _wrap(attribute(*args, **kwargs))
        return attribute

    def __setattr__(self, name, value):
        setattr(self._layout, name, value)

    def _prop(self, data, prop, *args, **kwargs):
        if prop == "is_solo" and kwargs.get("text") == _STAR:
            kwargs["text"] = ""
            kwargs["icon"] = _PIN
        return self._layout.prop(data, prop, *args, **kwargs)


class _Self:
    """The panel, seen through another layout (a panel's draw reads self.layout)."""

    def __init__(self, panel, layout):
        object.__setattr__(self, "_panel", panel)
        object.__setattr__(self, "layout", layout)

    def __getattr__(self, name):
        return getattr(self._panel, name)


def _wrap(result):
    if isinstance(result, tuple):
        return tuple(_wrap(item) for item in result)
    if result is not None and hasattr(result, "prop") and hasattr(result, "row"):
        return PinLayout(result)
    return result


def _panel_classes(base=bpy.types.Panel):
    for cls in base.__subclasses__():
        yield cls
        yield from _panel_classes(cls)


def _hide(cls):
    """Keep the panel registered (its operators and poll are used) but never shown on its own."""
    cls._ky_poll = cls.__dict__.get("poll")
    cls.poll = classmethod(lambda _cls, _context: False)
    setattr(cls, _DONE, True)


def _properties_shown(cls, context):
    poll = getattr(cls, "_ky_poll", None)
    if poll is None:
        return True
    return poll.__get__(None, cls)(context)


def _tidy(layers):
    """Wrap one Rig Layers panel class: pins, and its rig's Rig Properties drawn inside it."""
    rig_id = layers.bl_idname[len(_LAYERS):]
    draw_layers = layers.draw
    layers._ky_draw = draw_layers

    def draw(self, context):
        properties = getattr(bpy.types, _PROPERTIES + rig_id, None)
        if properties is not None and getattr(properties, _DONE, False) and _properties_shown(properties, context):
            header, body = self.layout.panel("ky_rig_properties_" + rig_id, default_closed=False)
            header.label(text="Rig Properties", icon="PROPERTIES")
            if body is not None:
                properties.draw(_Self(self, body.column()), context)
        draw_layers(_Self(self, PinLayout(self.layout)), context)

    layers.draw = draw
    setattr(layers, _DONE, True)


def _panel_counts_unchanged():
    """O(1) check whether the Panel subclass tree still has the same counts as the last scan (PERF-14)."""
    if _last_counts is None or _has_pending:
        return False
    direct_count, sub_counts = _last_counts
    if len(bpy.types.Panel.__subclasses__()) != direct_count:
        return False
    return all(len(base.__subclasses__()) == count for base, count in sub_counts)


def _record_panel_counts(pending):
    global _last_counts, _has_pending
    direct = bpy.types.Panel.__subclasses__()
    sub_counts = tuple((cls, len(subs)) for cls in direct for subs in (cls.__subclasses__(),) if subs)
    _last_counts = (len(direct), sub_counts)
    _has_pending = bool(pending)


def reset_cache():
    """Forget the cached Panel subclass count so the next tidy_rig_panels() scans."""
    global _last_counts, _has_pending
    _last_counts = None
    _has_pending = False


def tidy_rig_panels(force=False):
    """Tidy every rig panel registered so far (new ones only). Returns how many panels were changed.

    Skips walking bpy.types.Panel subclasses when the subclass count has not changed (PERF-14).
    """
    if not force and _panel_counts_unchanged():
        return 0
    changed = 0
    pending = False
    for cls in list(_panel_classes()):
        name = getattr(cls, "bl_idname", "") or ""
        if getattr(cls, _DONE, False):
            continue
        is_rig_panel = name.startswith(_LAYERS) or name.startswith(_PROPERTIES)
        if not cls.is_registered:
            if is_rig_panel:
                pending = True
            continue
        if name.startswith(_LAYERS):
            _tidy(cls)
            changed += 1
        elif name.startswith(_PROPERTIES):
            _hide(cls)
            changed += 1
    _record_panel_counts(pending)
    return changed


def untidy_rig_panels():
    """Give every rig panel its own draw and poll back (the add-on is turned off)."""
    for cls in list(_panel_classes()):
        if not getattr(cls, _DONE, False):
            continue
        if "_ky_draw" in cls.__dict__:
            cls.draw = cls._ky_draw
            del cls._ky_draw
        if "_ky_poll" in cls.__dict__:
            poll = cls._ky_poll
            del cls._ky_poll
            if poll is None:
                del cls.poll
            else:
                cls.poll = poll
        delattr(cls, _DONE)
    reset_cache()


def _is_playing():
    return any(
        getattr(window.screen, "is_animation_playing", False)
        for wm in bpy.data.window_managers
        for window in wm.windows
    )


def _start_timer(first_interval=_EVERY):
    if not _registered:
        return
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=first_interval, persistent=True)


def _stop_timer():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)


def _tick():
    if not _registered or _is_playing():
        return None  # no periodic Python work while playback is running (PERF-14)
    tidy_rig_panels()
    return _EVERY


@persistent
def _on_load_post(*_args):
    reset_cache()
    tidy_rig_panels(force=True)
    # Re-arm with a short first interval in case an auto-run rig UI script registers right after load_post.
    _stop_timer()
    _start_timer(first_interval=0.5)


@persistent
def _on_playback_start(*_args):
    _stop_timer()


@persistent
def _on_playback_stop(*_args):
    _start_timer(first_interval=_EVERY)


_HANDLERS = (
    ("load_post", _on_load_post),
    ("animation_playback_pre", _on_playback_start),
    ("animation_playback_post", _on_playback_stop),
)


def register():
    global _registered
    _registered = True
    reset_cache()
    for name, fn in _HANDLERS:
        group = getattr(bpy.app.handlers, name)
        if fn not in group:
            group.append(fn)
    _start_timer(first_interval=0.5)


def unregister():
    global _registered
    _registered = False
    _stop_timer()
    for name, fn in _HANDLERS:
        group = getattr(bpy.app.handlers, name)
        if fn in group:
            group.remove(fn)
    untidy_rig_panels()
