# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Activity: the last few things Animate did, shown at the bottom of every tab of the panel.

Every Animate operator's ``self.report(...)`` lands here on its own: every operator class is built on this module's
Operator (imported in place of bpy.types.Operator, E-03), so feature modules need no extra code. Code that is
not an operator (a property's update, a timer) calls log() directly. When an operator with Blender's
UNDO option finishes, its success lines also say how to undo it ("... · Ctrl+Z", see UNDO_HINTS).

Entries live in memory for this Blender session only (one window manager per session) and are
never written to the .blend file. Opening another file empties the list (P0-13), so it never shows
what was done to the file before. The Fast preview status line is not an entry: it is read from
the scene every time the panel draws, so it is always current.

Behind the list, history() keeps the last HISTORY_ENTRIES lines of the session for Copy Debug Info,
each with its time, the file it happened in and, for a warning, the traceback of the error being
handled when it was logged. An Animate operator that stops with an exception is logged here too
(with its traceback) before Blender shows its own error. Listeners (add_listener) get every line as
it is logged; diagnostics.py writes them to a log file.

Levels (S1-04): SUCCESS, INFO, WARNING (something was skipped or needs a look) and ERROR (an action
failed). ERROR lines are drawn red, and an operator's ERROR report lands at that level. A button run
inside character.transaction() logs its failure here exactly once, through report(). A button that runs another
one (the asking Clear buttons of animate_sections, S1-95) tells with mark() and logged_since() whether the other one
already said what went wrong, so the failure is not logged twice.

Spec: docs/kyoushvi/specs/R2.md, docs/kyoushvi/specs/P0-13.md, docs/kyoushvi/specs/S1-04.md,
docs/kyoushvi/specs/S1-95.md.
"""
import collections
import datetime
import os
import sys
import traceback

import bpy
from bpy.app.handlers import persistent

MAX_ENTRIES = 6
HISTORY_ENTRIES = 50   # what Copy Debug Info reports (P0-13)
MAX_LINES = 3  # per entry; the full text is also in Blender's status bar and Info log
SUCCESS, WARNING, INFO, ERROR = "SUCCESS", "WARNING", "INFO", "ERROR"
ICONS = {SUCCESS: "CHECKMARK", WARNING: "ERROR", INFO: "INFO", ERROR: "CANCEL"}
RED = frozenset({ERROR})  # levels drawn with the alert colour

_ERROR_REPORTS = frozenset({"ERROR", "ERROR_INVALID_INPUT", "ERROR_INVALID_CONTEXT", "ERROR_OUT_OF_MEMORY"})
_WARNING_REPORTS = frozenset({"WARNING"})
_SUCCESS_REPORTS = frozenset({"INFO", "OPERATOR"})
_REPORT_TYPES = {ERROR: {"ERROR"}, WARNING: {"WARNING"}, SUCCESS: {"INFO"}, INFO: {"INFO"}}

DOT = " · "
# How to take back what an operator did, added to its success line once it finished (spec R2:
# every entry says how to undo). Operators with Blender's UNDO option get "Ctrl+Z" unless named here.
UNDO_HINTS = {"kyoushvi.magic": "Undo Magic in the header"}
NO_UNDO_HINT = frozenset({
    "kyoushvi.edit_curve",                # the curve overlay says Enter / Esc itself
    "kyoushvi.undo_magic",                # it is the undo
    "kyoushvi.toggle_performance_mode",   # the switch itself goes back
})

_entries = []  # oldest first: {"level", "text", "count", "undo"}
_history = collections.deque(maxlen=HISTORY_ENTRIES)  # oldest first: what Copy Debug Info reports
_logged = [0]  # every line logged this session, repeats included: mark() / logged_since() count from it
_levels = collections.deque(maxlen=HISTORY_ENTRIES)  # (number, level) of the latest lines, for logged_since()
_listeners = []  # callables(record) told about every line as it is logged
_running = []  # one list per Animate operator executing right now: the success entries it logged


# ---------------------------------------------------------------- the log
def log(context, level, text, details=None):
    """Add one line to Activity. `level` is SUCCESS, WARNING, INFO or ERROR. Returns the entry, or None.

    `details` (text) goes to the history and the log file only, never to the panel. A WARNING or ERROR
    logged while an exception is being handled gets that exception's traceback as its details by itself.
    """
    text = " ".join(str(text).split())
    if not text:
        return None
    if level not in ICONS:
        level = INFO
    if details is None and level in (WARNING, ERROR) and sys.exc_info()[0] is not None:
        details = traceback.format_exc()
    last = _entries[-1] if _entries else None
    if last and last["level"] == level and last["text"] == text:
        last["count"] += 1  # the same thing twice in a row: one line with a count
        entry = last
    else:
        entry = {"level": level, "text": text, "count": 1, "undo": ""}
        _entries.append(entry)
        del _entries[:-MAX_ENTRIES]
    _remember(level, text, details)
    _redraw(context)
    return entry


def error_details(error=None):
    """The traceback of `error` (default: the exception being handled now) as text, or None."""
    if error is not None and error.__traceback__ is not None:
        return "".join(traceback.format_exception(type(error), error, error.__traceback__))
    if sys.exc_info()[0] is not None:
        return traceback.format_exc()
    return repr(error) if error is not None else None


def log_exception(context, text, error=None):
    """Log a WARNING with the traceback of `error` (default: the exception being handled now)."""
    return log(context, WARNING, text, details=error_details(error))


def log_error(context, text, error=None):
    """Log a red ERROR line with the traceback of `error` (default: the exception being handled now)."""
    return log(context, ERROR, text, details=error_details(error))


def report(operator, level, text, details=None):
    """Log one line and show `text` as `operator`'s report in Blender's status bar, without the report
    being copied into Activity a second time. `details` (a traceback) reaches the history and the log file.
    Called from Python, an ERROR report makes the bpy.ops call raise RuntimeError, as Blender does."""
    context = bpy.context
    entry = log(context, level, text, details=details)
    if entry is not None and level == SUCCESS and _running:
        _running[-1][1].append(entry)
    blender_report = bpy.types.Operator.__getattribute__(operator, "report")   # not the one that logs again
    blender_report(_REPORT_TYPES.get(level, {"INFO"}), " ".join(str(text).split()))
    return entry


def _file_name():
    path = getattr(bpy.data, "filepath", "")
    return os.path.basename(path) if path else "(unsaved file)"


def mark():
    """A point in the log: logged_since(mark) then says what was logged after it (history() is capped, so its
    length does not tell)."""
    return _logged[0]


def logged_since(point):
    """Levels of the lines logged after `point` (a mark()), oldest first; at most the last HISTORY_ENTRIES."""
    return [level for number, level in _levels if number > point]


def _remember(level, text, details, kind="entry"):
    """Add a line to the history (a repeat of the last one only counts up) and tell the listeners."""
    _logged[0] += 1
    _levels.append((_logged[0], level))
    last = _history[-1] if _history else None
    if last and kind == "entry" and last["kind"] == kind and last["level"] == level and last["text"] == text \
            and not details and not last.get("details"):
        last["count"] += 1
        record = dict(last, repeat=True)
    else:
        record = {"time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "kind": kind,
                  "level": level, "text": text, "count": 1, "file": _file_name()}
        if details:
            record["details"] = str(details).rstrip()
        _history.append(record)
    for listener in list(_listeners):
        try:
            listener(record)
        except Exception as error:  # noqa: BLE001 - a broken listener must not break the feature that logged
            remove_listener(listener)
            details = traceback.format_exc()
            print("Animate: an Activity listener failed and was removed:\n" + details)
            _history.append({"time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                             "kind": "entry", "level": WARNING, "count": 1, "file": _file_name(),
                             "text": "Animate stopped writing its log file (%s)" % error, "details": details})


def history():
    """The last HISTORY_ENTRIES lines of this session, oldest first (copies): time, kind ("entry", or "file"
    for an opened file), level, text, count, file and, when there was an error, its details (traceback)."""
    return [dict(record) for record in _history]


def add_listener(listener):
    """Call `listener(record)` for every line logged from now on (a record as history() gives it; a repeat
    of the last line comes again with "repeat": True). A listener must not raise."""
    if listener not in _listeners:
        _listeners.append(listener)


def remove_listener(listener):
    if listener in _listeners:
        _listeners.remove(listener)


def line_text(entry):
    """An entry as Activity shows it: the text, the repeat count, then how to undo it."""
    text = entry["text"] if entry["count"] == 1 else "%s (x%d)" % (entry["text"], entry["count"])
    return text + DOT + entry["undo"] if entry.get("undo") else text


def undo_hint(cls):
    """How to undo what operator class `cls` did, or "" when Activity should not say."""
    idname = getattr(cls, "bl_idname", "")
    if idname in NO_UNDO_HINT or "UNDO" not in (getattr(cls, "bl_options", None) or set()):
        return ""
    return UNDO_HINTS.get(idname, "Ctrl+Z")


def entries():
    """Newest first, at most MAX_ENTRIES."""
    return [dict(entry) for entry in reversed(_entries)]


def clear(context=None):
    """Empty the panel's list. The history for Copy Debug Info stays."""
    _entries.clear()
    _redraw(context)


@persistent
def _on_load_post(*_args):
    """Another file was opened: what Activity listed was done to the previous one, so it goes (P0-13).
    The history notes the file change, so Copy Debug Info still tells which file an error came from."""
    _entries.clear()
    _remember(INFO, "Opened " + _file_name(), None, kind="file")


def level_for_report(kind):
    """Activity level for an operator report type set, or None for reports users never see."""
    kinds = set(kind)
    if kinds & _ERROR_REPORTS:
        return ERROR
    if kinds & _WARNING_REPORTS:
        return WARNING
    if kinds & _SUCCESS_REPORTS:
        return SUCCESS
    if kinds & {"PROPERTY"}:
        return INFO
    return None  # DEBUG


def log_reports(context, reports):
    """Log [(report type set, message)] pairs, as an operator's reports would be."""
    for kind, message in reports:
        level = level_for_report(kind)
        if level:
            log(context, level, message)


def _redraw(context):
    window_manager = getattr(context, "window_manager", None) or bpy.context.window_manager
    if window_manager is None:
        return
    for window in window_manager.windows:
        screen = window.screen
        if screen is None:
            continue
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


# ---------------------------------------------------------------- operator reports
def _wrap_execute(cls):
    """`cls`'s execute, run so that once it FINISHED its success lines say how to undo it, and an exception it
    stops with is logged. Returns the wrapper, or None when there is nothing (left) to wrap."""
    original = cls.__dict__.get("execute") or getattr(cls, "execute", None)
    if not callable(original) or getattr(original, "ky_activity_original", None) is not None:
        return None  # invoke or modal only, or an execute a base class already runs this way

    def execute(self, context):
        if _running and _running[-1][0] is self:
            return original(self, context)  # a base class's execute, called by the subclass's wrapper
        _running.append((self, []))
        try:
            result = original(self, context)
        except Exception as error:
            # Blender shows its own error box; Activity and Copy Debug Info keep what happened (P0-13). Inside
            # an Animate transaction (S1-04) the outermost one puts things back and says it, once.
            if not _in_transaction():
                log_error(context, "%s stopped with an error: %s: %s. Copy Debug Info in About has the details" % (
                    getattr(type(self), "bl_label", "") or type(self).__name__, type(error).__name__, error), error)
            raise
        finally:
            logged = _running.pop()[1]
        hint = undo_hint(type(self)) if result and "FINISHED" in result else ""
        for entry in logged if hint else ():
            entry["undo"] = hint
        return result

    execute.__doc__ = original.__doc__
    execute.ky_activity_original = original
    return execute


class Operator(bpy.types.Operator):
    """The base of every Animate operator (E-03, ENG-15): what it reports also lands in Activity.

    Modules import it in place of bpy.types.Operator (`from setup_wizard.kyoushvi.activity import Operator`), so it
    is declared in the source, not attached when the add-on registers. Blender resolves its own functions (report)
    before a Python subclass's methods, so a report() method here would never be called; the attribute lookup is
    the place to hand out one that also logs, the way bpy.types.Operator itself hands out the operator's
    properties. When a subclass is defined, its execute is run through _wrap_execute (undo hint, ERROR line).
    """

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        wrapper = _wrap_execute(cls)
        if wrapper is not None:
            cls.execute = wrapper

    def __getattribute__(self, name):
        if name != "report":
            return super().__getattribute__(name)
        blender_report = super().__getattribute__("report")

        def report(type, message):  # noqa: A002 - same signature as bpy.types.Operator.report
            level = level_for_report(type)
            if level:
                entry = log(bpy.context, level, message)
                if entry is not None and level == SUCCESS and _running:
                    _running[-1][1].append(entry)
            return blender_report(type, message)

        return report


def _in_transaction():
    """True while a character.transaction() runs: that one logs a failure, so the wrapper stays quiet."""
    character = sys.modules.get("setup_wizard.kyoushvi.character")
    return character is not None and character.in_transaction()


def operator_classes(package):
    """Every Operator class defined in the modules of `package`."""
    found = []

    def walk(base):
        for cls in base.__subclasses__():
            if cls.__module__.startswith(package + ".") and cls not in found:
                found.append(cls)
            walk(cls)

    walk(bpy.types.Operator)
    return found


def is_captured(cls):
    """Whether `cls`'s reports reach Activity: it is built on Operator above."""
    return isinstance(cls, type) and issubclass(cls, Operator)


# ---------------------------------------------------------------- Fast preview status
def count_text(number, word):
    """"1 material", "7 materials"."""
    return "%d %s%s" % (number, word, "" if number == 1 else "s")


def performance_line(scene):
    """The Fast preview status, or "" while the scene shows the full look."""
    from setup_wizard.kyoushvi import performance_mode as pm
    if not pm.is_enabled(scene):
        return ""
    counts = pm.summary(scene)
    return "Fast preview: %s light, %d kept. Renders use the full look" % (
        count_text(counts.get("lightened", 0), "material"), counts.get("kept", 0))


# ---------------------------------------------------------------- drawing
# Room a sidebar label loses to the panel's margins, the sidebar's tab strip, a box around it and its
# icon, in pixels at UI scale 1. Measured on Blender 5.2's 280 px sidebar: 80 for a label with an icon
# in a panel, about 92 inside a box (the character card); a little generous on purpose.
LABEL_MARGIN = 96
_DEFAULT_REGION_WIDTH = 300  # no region (headless, or drawn from a script)


def ui_scale(context):
    preferences = getattr(context, "preferences", None) or bpy.context.preferences
    return (preferences.system.ui_scale if preferences else 0.0) or 1.0  # 0 without a window


def text_width(context, text):
    """Width of `text` in pixels in the sidebar's font, as Blender draws a label."""
    import blf
    preferences = getattr(context, "preferences", None) or bpy.context.preferences
    points = preferences.ui_styles[0].widget.points if preferences else 11.0
    blf.size(0, points * ui_scale(context))
    return blf.dimensions(0, text)[0]


def label_room(context):
    """Pixels a label's text may take in the sidebar region `context` draws in."""
    region = getattr(context, "region", None)
    width = region.width if region is not None else _DEFAULT_REGION_WIDTH * ui_scale(context)
    return max(width - LABEL_MARGIN * ui_scale(context), 60.0)


def _split_word(word, context, room):
    """A word wider than the room (a long file name), cut into pieces that fit."""
    pieces, piece = [], ""
    for char in word:
        if piece and text_width(context, piece + char) > room:
            pieces.append(piece)
            piece = ""
        piece += char
    return pieces + [piece]


def wrap(text, context, max_lines=MAX_LINES):
    """`text` split into lines that fit the sidebar, measured with Blender's own font."""
    room = label_room(context)
    lines, line = [], ""
    for word in text.split():
        candidate = line + " " + word if line else word
        if text_width(context, candidate) <= room:
            line = candidate
            continue
        if line:
            lines.append(line)
        pieces = _split_word(word, context, room) if text_width(context, word) > room else [word]
        lines += pieces[:-1]
        line = pieces[-1]
    if line or not lines:
        lines.append(line)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and text_width(context, last + "...") > room:
            last = last[:-1]
        lines[-1] = last.rstrip() + "..."
    return lines


def draw_wrapped(layout, context, icon, text, max_lines=MAX_LINES, alert=False):
    """A label that wraps onto more lines instead of being cut off in a narrow sidebar."""
    column = layout.column(align=True)
    column.alert = alert
    for number, line in enumerate(wrap(text, context, max_lines)):
        column.label(text=line, icon=icon if number == 0 else ("BLANK1" if icon != "NONE" else "NONE"))
    return column


def draw_header(layout, _context):
    """The right side of the Activity panel's header: how the last action went (also while folded),
    then Clear. While the list is empty a blank keeps Clear's place."""
    row = layout.row(align=True)
    if _entries:
        row.alert = _entries[-1]["level"] in RED
        row.label(text="", icon=ICONS[_entries[-1]["level"]])
        row.operator("kyoushvi.clear_activity", text="", icon="X", emboss=False)
    else:
        row.label(text="", icon="BLANK1")


def draw(layout, context):
    """The Activity panel's body: the Fast preview status and the latest entries, newest first."""
    body = layout
    status = performance_line(context.scene)
    if status:
        draw_wrapped(body, context, ICONS[INFO], status)
    from setup_wizard.kyoushvi import vram  # vram imports this module: import here (X-04)
    vram.draw_activity(body, context)
    if not _entries:
        if not status:
            body.label(text="What Animate does shows up here", icon="BLANK1")
        return
    for entry in entries():
        draw_wrapped(body, context, ICONS[entry["level"]], line_text(entry), alert=entry["level"] in RED)


class KYOUSHVI_OT_ClearActivity(Operator):
    bl_idname = "kyoushvi.clear_activity"
    bl_label = "Clear Activity"
    bl_description = "Empty the Activity list. Nothing in the scene changes"

    def execute(self, context):
        clear(context)
        return {"FINISHED"}


_CLASSES = (KYOUSHVI_OT_ClearActivity,)


def register():
    for cls in _CLASSES:
        if not cls.is_registered:
            bpy.utils.register_class(cls)
    if _on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_post)


def unregister():
    if _on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post)
    for cls in reversed(_CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)
