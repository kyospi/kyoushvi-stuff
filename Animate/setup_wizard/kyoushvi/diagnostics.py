# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Copy Debug Info and Animate's log file, so a bug report says what happened (ROADMAP-10 P0-13).

- **Copy Debug Info** (About panel): one JSON report on the clipboard and in ``<config>/animate/reports``:
  the build id, Blender, the open file, the scene's frame rate and range, the characters (game, bone count,
  a fingerprint of the bone names), every ``ky_*`` scene setting, what the Make buttons recorded on the
  character (``ky_made``) and the last 50 Activity lines with the tracebacks of any errors.
- **Log file**: every Activity line of the session, with tracebacks, in ``<config>/animate/logs``
  (session_log.py: one file per session, rotated at 1 MB, the 10 newest sessions kept). Written while
  Blender runs with a window, or when ANIMATE_CONFIG_DIR is set (tests); a background Blender (the setup
  worker, a test run by hand) leaves the user's log folder alone.

``<config>`` is Blender's user config folder, or ANIMATE_CONFIG_DIR, as for the pose library.
Spec: docs/kyoushvi/specs/P0-13.md.
"""
import datetime
import glob
import hashlib
import json
import os
import platform
import sys

import bpy
from setup_wizard.kyoushvi.activity import Operator

from setup_wizard.kyoushvi import activity, build_info, paths, session_log
from setup_wizard.kyoushvi import performance_mode as pm

SCHEMA = 1
LOGS, REPORTS = "logs", "reports"
KEEP_REPORTS = 20
MAX_SETTING_TEXT = 4000   # characters of one text setting in the report (the setup report JSON can be long)

_log = None   # session_log.SessionLog once the first line is written


# ---------------------------------------------------------------- folders
def config_dir(*parts):
    """``<Blender user config>/animate/<parts>``, or ANIMATE_CONFIG_DIR/<parts> (the same base as the library)."""
    base = os.environ.get("ANIMATE_CONFIG_DIR") or os.path.join(bpy.utils.user_resource("CONFIG"), "animate")
    return os.path.join(base, *parts)


# ---------------------------------------------------------------- the log file
def logging_enabled():
    return bool(os.environ.get("ANIMATE_CONFIG_DIR")) or not bpy.app.background


def session():
    """This session's SessionLog (created on first use), or None while logging is off."""
    global _log
    if _log is None and logging_enabled():
        _log = session_log.SessionLog(config_dir(LOGS), make_dir=paths.ensure_dir)
        _log.write("%s Animate %s, Blender %s, %s" % (
            datetime.datetime.now().astimezone().isoformat(timespec="seconds"), build_info.build_id(),
            bpy.app.version_string, platform.platform()))
    return _log


def _on_record(record):
    log = session()
    if log is not None:
        log.write(session_log.format_record(record))   # never raises; a failure is kept in log.error


def log_status():
    log = _log
    return {"enabled": logging_enabled(), "path": log.path if log else None, "error": log.error if log else "",
            "folder": config_dir(LOGS)}


# ---------------------------------------------------------------- the report
def _plain(value):
    """A Blender property value as JSON-ready data."""
    if isinstance(value, bpy.types.ID):
        return value.name
    if isinstance(value, (bool, int, str)) or value is None:
        if isinstance(value, str) and len(value) > MAX_SETTING_TEXT:
            return value[:MAX_SETTING_TEXT] + "... (%d characters)" % len(value)
        return value
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    try:
        return [_plain(part) for part in value]   # vectors, colours, arrays
    except TypeError:
        return str(value)


def scene_settings(scene):
    """Every ky_* property Animate keeps on the scene, by name."""
    settings = {}
    for prop in scene.bl_rna.properties:
        name = prop.identifier
        if not name.startswith("ky_") or prop.type == "COLLECTION":
            continue
        settings[name] = _plain(getattr(scene, name))
    return settings


def fingerprint(rig):
    """12 hex characters that change when the rig's bone names change (same rig = same fingerprint)."""
    names = "\n".join(sorted(bone.name for bone in rig.data.bones))
    return hashlib.sha1(names.encode("utf-8")).hexdigest()[:12]


def _game(rig):
    from setup_wizard.kyoushvi import shader_settings
    try:
        return shader_settings.game_of(rig)
    except Exception as error:  # noqa: BLE001 - the report must still come out; the failure is in it
        return "unknown (%s: %s)" % (type(error).__name__, error)


def _made(rig):
    from setup_wizard.kyoushvi import results
    raw = rig.get(results.RECORD)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError) as error:
        return {"unreadable": str(raw)[:MAX_SETTING_TEXT], "error": str(error)}


def rig_facts(rig):
    if rig is None:
        return None
    return {
        "name": rig.name,
        "game": _game(rig),
        "bones": len(rig.data.bones),
        "fingerprint": fingerprint(rig),
        "bone_collections": sorted(collection.name for collection in rig.data.collections_all),
        "action": rig.animation_data.action.name if rig.animation_data and rig.animation_data.action else None,
        "ky_made": _made(rig),
        "ky_settings": _rig_settings(rig),   # the character's own panel settings and data version (S1-05)
    }


def _rig_settings(rig):
    from setup_wizard.kyoushvi import rig_settings
    if not hasattr(rig, rig_settings.GROUP):
        return None   # the part did not load (failed_parts says why)
    return rig_settings.facts(rig)


def _setup_report(scene):
    raw = getattr(scene, "ky_setup_report", "")
    if not raw:
        return None
    try:
        report = json.loads(raw)
    except ValueError as error:
        return {"unreadable": str(error)}
    return {key: report.get(key) for key in ("status", "headline", "counts", "build")}


def _failed_parts():
    from setup_wizard import kyoushvi
    return kyoushvi.failed_parts()


def _addons(context):
    return sorted(addon.module for addon in context.preferences.addons)


def debug_info(context):
    """The whole report as a dict."""
    scene = context.scene
    render = scene.render
    current = pm.current_rig(context)
    return {
        "schema": SCHEMA,
        "made": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "build_id": build_info.build_id(),
        "build": dict(build_info.current()),
        "blender": {"version": bpy.app.version_string, "hash": _text(bpy.app.build_hash),
                    "background": bool(bpy.app.background)},
        "python": sys.version.split()[0],
        "os": platform.platform(),
        "file": bpy.data.filepath or "(unsaved)",
        "scene": {
            "name": scene.name,
            "fps": render.fps,
            "fps_base": round(render.fps_base, 6),
            "frames_per_second": round(render.fps / render.fps_base, 4) if render.fps_base else None,
            "frame_start": scene.frame_start, "frame_end": scene.frame_end, "frame_current": scene.frame_current,
            "resolution": [render.resolution_x, render.resolution_y, render.resolution_percentage],
        },
        "character": rig_facts(current),
        "characters": [rig.name for rig in pm.find_characters(scene)],
        "settings": scene_settings(scene),
        "setup_report": _setup_report(scene),
        "activity": activity.history(),
        "failed_parts": _failed_parts(),   # parts of Animate that did not load this session (S1-04)
        "log": log_status(),
        "addons": _addons(context),
    }


def _text(value):
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def save_report(text):
    """Write a report into <config>/animate/reports and keep the KEEP_REPORTS newest. Returns its path."""
    folder = paths.ensure_dir(config_dir(REPORTS))
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(folder, "debug-%s.json" % stamp)
    number = 1
    while os.path.exists(path):
        number += 1
        path = os.path.join(folder, "debug-%s-%d.json" % (stamp, number))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    reports = sorted(glob.glob(os.path.join(glob.escape(folder), "debug-*.json")), key=os.path.getmtime)
    for old in reports[:-KEEP_REPORTS]:
        os.remove(old)
    return path


class KYOUSHVI_OT_CopyDebugInfo(Operator):
    bl_idname = "kyoushvi.copy_debug_info"
    bl_label = "Copy Debug Info"
    bl_description = (
        "Copy a report to paste into a bug message: which Animate and Blender this is, the scene's frame rate, "
        "the character, Animate's settings and its last 50 actions with any errors. It is also saved as a "
        "file in Animate's reports folder. Nothing in the scene changes"
    )

    def execute(self, context):
        text = json.dumps(debug_info(context), indent=1, ensure_ascii=False, default=str)
        context.window_manager.clipboard = text
        try:
            path = save_report(text)
        except OSError as error:
            self.report({"WARNING"}, "Debug info copied to the clipboard, but it could not be saved as a file "
                                     "(%s)" % error)
            return {"FINISHED"}
        self.report({"INFO"}, "Debug info copied to the clipboard and saved as %s" % os.path.basename(path))
        return {"FINISHED"}


def draw_diagnostics(layout, context):
    """The About panel's part: Copy Debug Info, and why the log file stopped if it did."""
    layout.operator(KYOUSHVI_OT_CopyDebugInfo.bl_idname, icon="COPYDOWN")
    log = _log
    if log is not None and log.error:
        activity.draw_wrapped(layout, context, "ERROR", "The log file could not be written: " + log.error)


_CLASSES = (KYOUSHVI_OT_CopyDebugInfo,)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    activity.add_listener(_on_record)


def unregister():
    global _log
    activity.remove_listener(_on_record)
    if _log is not None:
        _log.close()
        _log = None
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
