# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Features that exist only in the Kyoushvi fork.

They live here, apart from upstream's files, so merging upstream stays easy.

register() loads the parts one at a time (S1-04): a part whose import or register() raises is cleaned up
(its unregister() runs), printed to the console, logged as a red ERROR line in Activity with its traceback,
and listed by failed_parts(); About shows a red line naming it (draw_failures). The other parts, and the
upstream setup registered before this package, still load. Spec: docs/kyoushvi/specs/S1-04.md.
"""
import importlib
import sys
import traceback

PACKAGE = __name__

# The parts in the order they register: (module, function). Most register() a module's classes and properties.
_REGISTER = (
    ("activity", "register"),
    ("diagnostics", "register"),   # Copy Debug Info in About, Activity into the log file (P0-13)
    ("jobs", "register"),          # the one job operator: long bakes run a little at a time, Esc stops them (S1-03)
    ("character", "register"),     # which character the buttons work on, and its rig list memo (S1-04)
    ("rig_settings", "register"),  # each character keeps its own panel settings (S1-05)
    ("slider_home", "register"),
    ("anti_stiff", "register"),
    ("texture_fix", "register"),
    ("look", "register"),
    ("face_sliders", "register"),
    ("hand_sliders", "register"),
    ("lipsync", "register"),
    ("mouth_shapes", "register"),  # mouth buttons in Face & mouth (R4)
    ("face_semantic", "register"),  # face expressions, Eyes, face controls (Q-16)
    ("shader_choice", "register"),
    ("light_aim", "register"),     # Turn / Height sliders for the Light empty (X-14)
    ("bounce", "register"),
    ("chest_bounce", "register"),
    ("magic", "register"),
    ("reference", "register"),
    ("shot_extras", "register"),
    ("ragdoll", "register"),
    ("pose_library", "register"),
    ("posing", "register"),        # IK/FK switch + snap, Show face keys, Pose pie, Animate menu (U-06)
    ("copy_motion", "register"),   # Copy Motion and the Body/Face/Move/Hair choices of the library (R5)
    ("motion_import", "register"),  # Import VMD Motion / VMD Camera (Beta, Q-27); pastes through copy_motion
    ("setup_report_ui", "register"),
    ("performance_mode_ui", "register"),
    ("shorts_ready", "register"),
    ("song", "register"),          # the Song slot and the sound of the video (S1-80)
    ("templates", "register"),     # Short templates: Dance, Sing, Showcase, Pose reveal (U-10)
    ("walk_generator", "register"),
    ("sway_spring", "register"),
    ("skirt_follow", "register"),  # Skirt Follows Legs in Hair & cloth (R7)
    ("secondary", "register"),
    ("animate_ui", "register"),
    ("animate_sections", "register"),  # the Animate tab's sections: children of animate_ui's Animate tab
    ("ae_curve", "register"),      # its Easing panel is the tab's last section, so it registers after them
    ("shader_settings", "hide_upstream_panels"),  # their settings are drawn in the Character tab now
    ("rig_panels", "register"),    # pins on the rig's solo buttons, Rig Properties inside Rig Layers
    ("migrate", "register"),       # older files upgraded when they open (S1-05); last: it reads every part's data
)
# Done once every part has registered: "rig settings" wraps the panel's per-character settings (S1-05). Activity
# lines of the buttons and the notes of the Make and Clear buttons are declared in the source, not hooked here
# (E-03): every operator is built on activity.Operator, and registry.FEATURES with its decorators says what runs
# after each Make and Clear.
_HOOKS = ("rig settings",)
# The order they unregister in: a running job stops first (its meshes shown again) while every module is there.
_UNREGISTER = (
    "jobs", "migrate", "rig settings", "rig_panels", "slider_home", "ae_curve",
    "animate_sections", "animate_ui", "secondary", "motion_import", "copy_motion", "posing", "pose_library",
    "ragdoll",
    "anti_stiff",
    "skirt_follow", "sway_spring", "walk_generator", "templates", "song", "shorts_ready", "performance_mode_ui",
    "setup_report_ui",
    "texture_fix",
    "look", "reference", "magic", "chest_bounce", "bounce", "light_aim", "shader_choice", "face_semantic",
    "mouth_shapes", "lipsync",
    "hand_sliders", "face_sliders", "shot_extras", "rig_settings", "character", "diagnostics", "activity",
)
# What the user calls each part (About, Activity).
TITLES = {
    "activity": "Activity", "diagnostics": "Copy Debug Info", "jobs": "Long bakes", "character": "Character picker",
    "slider_home": "Slider bones", "anti_stiff": "Idle", "texture_fix": "Fix Textures", "look": "Look",
    "face_sliders": "Face sliders", "hand_sliders": "Hand sliders", "lipsync": "Lipsync",
    "mouth_shapes": "Mouth buttons", "face_semantic": "Face expressions & eyes", "shader_choice": "Shader choice",
    "light_aim": "Light direction",
    "bounce": "Dance", "chest_bounce": "Chest",
    "magic": "Magic", "reference": "Reference media", "shot_extras": "Shot extras", "ragdoll": "Ragdoll",
    "pose_library": "Poses & library", "copy_motion": "Copy Motion", "motion_import": "VMD motion & camera",
    "posing": "Posing (IK/FK, pie)",
    "setup_report_ui": "Setup Report",
    "performance_mode_ui": "Fast preview", "shorts_ready": "Shot", "song": "Song", "templates": "Short templates",
    "walk_generator": "Walk",
    "sway_spring": "Hair & cloth", "skirt_follow": "Skirt Follows Legs", "secondary": "Hair & cloth after a motion",
    "animate_ui": "Animate panel",
    "animate_sections": "Animate sections", "ae_curve": "Easing", "shader_settings": "Shader panel",
    "rig_panels": "Rig Layers",
    "rig_settings": "Settings per character", "rig settings": "Settings per character in the panel",
    "migrate": "Upgrade of older files",
}

_loaded = []     # names of the parts whose register function ran to the end, in order
_failures = []   # {"part", "title", "stage", "error", "details"}


def title(part):
    return TITLES.get(part, part.replace("_", " ").capitalize())


def failed_parts():
    """[{"part", "title", "stage" (import, register, hooks, unregister), "error", "details"}] of this session."""
    return [dict(failure) for failure in _failures]


def loaded_parts():
    return list(_loaded)


def _activity():
    module = sys.modules.get(PACKAGE + ".activity")
    return module if module is not None and "activity" in _loaded else None


def _fail(part, stage, error, cleanup=""):
    """Note a part that broke: console, Activity (a red ERROR line with the traceback) and failed_parts()."""
    details = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    if cleanup:
        details += "\nCleaning up after it also failed:\n" + cleanup
    failure = {"part": part, "title": title(part), "stage": stage, "error": "%s: %s" % (type(error).__name__, error),
               "details": details}
    _failures.append(failure)
    file_name = part.replace(" ", "_") + ".py" if part not in _HOOKS else "kyoushvi/__init__.py"
    if stage == "unregister":
        text = "Animate could not switch off %s (%s): %s" % (title(part), file_name, failure["error"])
    else:
        text = ("Animate could not load %s (%s): %s. The rest of Animate still works. Copy Debug Info in About has "
                "the details" % (title(part), file_name, failure["error"]))
    print("Animate: %s\n%s" % (text, details), file=sys.stderr)
    activity = _activity()
    if activity is not None:
        try:
            activity.log(None, activity.ERROR, text, details=details)
        except Exception:  # noqa: BLE001 - the console has it (printed above) and About lists the part
            print("Animate: Activity could not log that:\n" + traceback.format_exc(), file=sys.stderr)


def _import(part):
    try:
        return importlib.import_module(PACKAGE + "." + part)
    except Exception as error:  # noqa: BLE001 - a part that cannot be imported is listed; the rest still loads
        _fail(part, "import", error)
        return None


def _clean_up(module):
    """Undo what a part that broke halfway registered. Returns the traceback text when that failed too."""
    unregister_part = getattr(module, "unregister", None)
    if not callable(unregister_part):
        return ""
    try:
        unregister_part()
    except Exception:  # noqa: BLE001 - reported with the failure it belongs to
        return traceback.format_exc()
    return ""


def _hook(part):
    try:
        if part == "rig settings":
            if "rig_settings" not in _loaded:
                return
            importlib.import_module(PACKAGE + ".rig_settings").hook()
    except Exception as error:  # noqa: BLE001 - the buttons still work without their per-character settings
        _fail(part, "hooks", error)
        return
    _loaded.append(part)


def register(parts=None):
    """Register every fork part (or `parts`: [(module, function)]), each on its own; see the module docstring."""
    _loaded.clear()
    _failures.clear()
    for part, function in (parts if parts is not None else _REGISTER):
        module = _import(part)
        if module is None:
            continue
        try:
            getattr(module, function)()
        except Exception as error:  # noqa: BLE001 - one broken part must not stop the rest of Animate loading
            _fail(part, "register", error, cleanup=_clean_up(module) if function == "register" else "")
            continue
        _loaded.append(part)
    for part in _HOOKS:
        _hook(part)


def _release(part):
    if part == "rig settings":
        sys.modules[PACKAGE + ".rig_settings"].unhook()
    else:
        module = sys.modules.get(PACKAGE + "." + part)
        unregister_part = getattr(module, "unregister", None)
        if callable(unregister_part):
            unregister_part()


def unregister():
    """Unregister the parts that registered, in _UNREGISTER's order; one that raises does not stop the others."""
    for part in _UNREGISTER:
        if part not in _loaded:
            continue
        try:
            _release(part)
        except Exception as error:  # noqa: BLE001 - the other parts must still be switched off
            _fail(part, "unregister", error)
    known = {name for name, _function in _REGISTER}   # shader_settings only hides panels: nothing to switch off
    for part in [part for part in _loaded if part not in _UNREGISTER and part not in known]:  # from register(parts)
        try:
            _release(part)
        except Exception as error:  # noqa: BLE001 - the other parts must still be switched off
            _fail(part, "unregister", error)
    _loaded.clear()


def failure_text():
    """The About line: "Not loaded: Dance, Chest. ..." or "" when every part loaded."""
    names = []
    for failure in _failures:
        if failure["stage"] != "unregister" and failure["title"] not in names:
            names.append(failure["title"])
    if not names:
        return ""
    return "Not loaded: %s. The rest works. Copy Debug Info has the details" % ", ".join(names)


def draw_failures(layout, context=None):
    """A red line in About naming the parts that did not load (nothing when every part loaded)."""
    text = failure_text()
    if not text:
        return
    activity = _activity()
    if context is not None and activity is not None:
        activity.draw_wrapped(layout, context, "CANCEL", text, max_lines=0, alert=True)
        return
    column = layout.column(align=True)
    column.alert = True
    column.label(text=text, icon="CANCEL")
