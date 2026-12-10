# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-13: Copy Debug Info tells what happened, with tracebacks; the log file keeps it; another file empties Activity.

Spec: docs/kyoushvi/specs/P0-13.md. Synthetic rig, no game assets, no window.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_13_diagnostics_blender.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
WORK = Path(tempfile.mkdtemp(prefix="p0_13_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")   # never the user's own reports and logs
RESULTS = []
MARK = "forced P0-13 failure 4242"


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


class FakeLayout:
    def __init__(self, log=None):
        self.log = {"labels": [], "operators": []} if log is None else log

    def label(self, text="", **_kwargs):
        self.log["labels"].append(text)

    def operator(self, idname, **_kwargs):
        self.log["operators"].append(idname)
        return SimpleNamespace()

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard.kyoushvi import activity, branding, build_info, diagnostics, results, sway_spring  # noqa: E402
from setup_wizard.ui import unified_ui_setup_wizard_menu as unified_ui  # noqa: E402

scene = bpy.context.scene
scene.render.fps, scene.render.fps_base = 25, 1.0
scene.frame_start, scene.frame_end = 1, 48


def make_rig(name):
    rig = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [("root", (0, 0, 0), (0, 0.3, 0), None), ("torso", (0, 0, 0.95), (0, 0.25, 0.95), "root"),
              ("spine", (0, 0, 1.1), (0, 0, 1.3), "torso"), ("head", (0, 0, 1.42), (0, 0, 1.55), "spine"),
              ("hand.L", (0.4, 0, 1.2), (0.5, 0, 1.2), "spine"), ("hand.R", (-0.4, 0, 1.2), (-0.5, 0, 1.2), "spine")]
    for bone_name, head, tail, parent in layout:
        bone = edit.new(bone_name)
        bone.head, bone.tail = head, tail
        bone.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def copy_report():
    """Press Copy Debug Info; return (the JSON it saved, the clipboard text, the saved file)."""
    folder = WORK / "config" / "reports"
    before = set(folder.glob("debug-*.json")) if folder.is_dir() else set()
    result = bpy.ops.kyoushvi.copy_debug_info()
    saved = sorted(set(folder.glob("debug-*.json")) - before)
    text = saved[-1].read_text(encoding="utf-8") if saved else ""
    return result, (json.loads(text) if text else None), bpy.context.window_manager.clipboard, saved


rig = make_rig("DiagRig")
scene.ky_motion_target = "HAIR"
scene.ky_chest_bounce_strength = 1.75
results.remember(rig, results.WALK, {"settings": {"style": "HAPPY"}, "start": 1, "end": 40})

# ---- D1: an Animate operator that stops with an exception ends up in Activity and the report, with its traceback
original = sway_spring.find_rig


def broken_find_rig(_context):
    raise RuntimeError(MARK)


sway_spring.find_rig = broken_find_rig
raised = ""
try:
    bpy.ops.kyoushvi.bake_spring()
except RuntimeError as error:
    raised = str(error)
finally:
    sway_spring.find_rig = original
check("D1 Make Spring still raises for Blender to show", MARK in raised, raised[-200:])
shown = [entry["text"] for entry in activity.entries()]
check("D1 Activity shows that Make Spring stopped, in plain words",
      any(text.startswith("Make Spring stopped with an error: RuntimeError: " + MARK) for text in shown), shown)

result, report, clipboard, saved = copy_report()
check("D2 Copy Debug Info finishes and saves one report file", result == {"FINISHED"} and len(saved) == 1,
      (result, saved))
check("D2 the clipboard holds the same report as the file",
      not bpy.app.background or clipboard in ("", saved[0].read_text(encoding="utf-8") if saved else None),
      len(clipboard or ""))
report = report or {}
errors = [line for line in report.get("activity", []) if MARK in line.get("text", "")]
details = errors[-1].get("details", "") if errors else ""
check("D2 the report has the error line with its traceback",
      errors and "Traceback (most recent call last)" in details and "broken_find_rig" in details and MARK in details,
      details[-300:])
check("D2 the report names the build About shows",
      report.get("build_id") == build_info.build_id() and branding.build_text() == "Build " + report.get("build_id"),
      (report.get("build_id"), branding.build_text()))
check("D2 the report names this Blender", report.get("blender", {}).get("version") == bpy.app.version_string,
      report.get("blender"))
check("D2 the report has the scene's frame rate and range",
      report.get("scene", {}).get("frames_per_second") == 25.0 and report["scene"]["frame_end"] == 48,
      report.get("scene"))
character = report.get("character") or {}
check("D2 the report has the character, its game and its bone count",
      character.get("name") == "DiagRig" and character.get("game") == "WUTHERING_WAVES"
      and character.get("bones") == 6, character)
check("D2 the report has the scene's ky_* settings as set",
      report.get("settings", {}).get("ky_motion_target") == "HAIR"
      and abs(report.get("settings", {}).get("ky_chest_bounce_strength", 0) - 1.75) < 1e-6,
      {k: report.get("settings", {}).get(k) for k in ("ky_motion_target", "ky_chest_bounce_strength")})
check("D2 every setting in the report is a ky_* setting the scene has",
      report.get("settings") and all(name.startswith("ky_") and hasattr(scene, name) for name in report["settings"]),
      sorted(report.get("settings", {}))[:5])
check("D2 the report has what the Make buttons recorded on the rig (ky_made)",
      (character.get("ky_made") or {}).get("walk", {}).get("settings", {}).get("style") == "HAPPY",
      character.get("ky_made"))

# ---- D3: the rig fingerprint follows the bone names
first = diagnostics.fingerprint(rig)
rig.data.bones["hand.L"].name = "hand_renamed.L"
check("D3 renaming a bone changes the rig fingerprint, the same rig keeps it",
      diagnostics.fingerprint(rig) != first and diagnostics.fingerprint(rig) == diagnostics.fingerprint(rig),
      (first, diagnostics.fingerprint(rig)))

# ---- D4: a warning logged while an error is handled carries that error
try:
    raise ValueError("inner cause 77")
except ValueError:
    activity.log(bpy.context, activity.WARNING, "The light could not be turned")
last = activity.history()[-1]
check("D4 a warning logged inside an except block keeps the traceback",
      last["text"] == "The light could not be turned" and "inner cause 77" in last.get("details", ""), last)
activity.log(bpy.context, activity.WARNING, "A plain warning")
check("D4 a warning outside an except block has no traceback", "details" not in activity.history()[-1],
      activity.history()[-1])

# ---- D5: the report keeps the last 50 lines
for number in range(60):
    activity.log(bpy.context, activity.INFO, "line %d" % number)
_result, report, _clipboard, _saved = copy_report()
texts = [line["text"] for line in (report or {}).get("activity", [])]
check("D5 the report has exactly the last 50 Activity lines, oldest first",
      texts == ["line %d" % number for number in range(10, 60)], (len(texts), texts[:2], texts[-2:]))
check("D5 the panel itself still shows only the newest few", 0 < len(activity.entries()) <= activity.MAX_ENTRIES,
      len(activity.entries()))

# ---- D6: the log file has every line with tracebacks, in the config folder
status = diagnostics.log_status()
log_text = Path(status["path"]).read_text(encoding="utf-8") if status.get("path") else ""
check("D6 the log file is in <config>/animate/logs (here ANIMATE_CONFIG_DIR/logs)",
      status.get("path") and Path(status["path"]).parent == WORK / "config" / "logs", status)
check("D6 the log file starts with the build and Blender", build_info.build_id() in log_text.splitlines()[0]
      and bpy.app.version_string in log_text.splitlines()[0], log_text.splitlines()[:1])
check("D6 the log file has the forced error and its traceback",
      MARK in log_text and "Traceback (most recent call last)" in log_text and "line 59" in log_text,
      len(log_text))
check("D6 the log file writes without errors", status.get("error") == "", status.get("error"))

# ---- D7: About draws the build and the button; a broken listener never breaks a feature
layout = FakeLayout()
unified_ui.CSW_PT_Updater_UI_Layout.draw(SimpleNamespace(layout=layout), bpy.context)
check("D7 the About panel shows the build and Copy Debug Info",
      branding.build_text() in layout.log["labels"] and "kyoushvi.copy_debug_info" in layout.log["operators"],
      layout.log)


def broken_listener(_record):
    raise OSError("disk gone")


activity.add_listener(broken_listener)
entry = activity.log(bpy.context, activity.SUCCESS, "Walk made")
lines = activity.history()
check("D7 a failing listener is removed, the line still lands and the failure is noted",
      entry is not None and broken_listener not in activity._listeners
      and lines[-2]["text"] == "Walk made" and "disk gone" in lines[-1]["text"], [line["text"] for line in lines[-2:]])
os.environ.pop("ANIMATE_CONFIG_DIR")
check("D7 a background Blender without ANIMATE_CONFIG_DIR leaves the user's log folder alone",
      not diagnostics.logging_enabled())
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")

# ---- D8: opening another file empties Activity; the history and the log note which file
activity.log(bpy.context, activity.SUCCESS, "Walk made on the first file")
path = WORK / "second.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
check("D8 after opening another file Activity is empty", activity.entries() == [], activity.entries())
opened = activity.history()[-1]
check("D8 the history notes the opened file", opened["kind"] == "file" and opened["text"] == "Opened second.blend",
      opened)
check("D8 the earlier lines stay in the history for Copy Debug Info",
      any(line["text"] == "Walk made on the first file" for line in activity.history()))
log_text = Path(diagnostics.log_status()["path"]).read_text(encoding="utf-8")
check("D8 the log file notes the opened file", "Opened second.blend" in log_text)
activity.log(bpy.context, activity.SUCCESS, "Something on the second file")
check("D8 Activity works again after the file change",
      [entry["text"] for entry in activity.entries()] == ["Something on the second file"])

failed = [name for name, ok in RESULTS if not ok]
print("P0-13 diagnostics: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
