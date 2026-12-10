# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F0.2, Direct In-Scene mode: the step chain is followed and ends in a Setup Report.

Spec: docs/kyoushvi/specs/F0.2.md (section "Mode Direct").

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f0_2_direct_report_blender.py
"""
import os
import sys
from pathlib import Path

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
from setup_wizard import import_order  # noqa: E402
from setup_wizard.kyoushvi import direct_report, setup_report, setup_report_ui  # noqa: E402

scene = bpy.context.scene
preferences = bpy.context.preferences.addons["setup_wizard"].preferences
CHAIN = "wuthering_waves.setup_wizard_ui"
PLANNED = ["IMPORTANT_PLACEHOLDER_VALUE_KEEP_INDEX_ABOVE_0_setup_wizard_ui", "import_character_model",
           "import_materials", "rig_character", "wuwa_finish_setup"]
real_stdout = sys.stdout


def run_chain(stop_after=None):
    """What invoke_next_step_ui does for each step, with the steps' own printing in between."""
    for index in range(1, len(PLANNED)):
        direct_report.step_starting(CHAIN, PLANNED, index, "C:/characters/Changli")
        print("[WUWA] Notice merge eye highlight: boom" if PLANNED[index] == "rig_character"
              else "running " + PLANNED[index])
        if PLANNED[index] == stop_after:
            return
    direct_report.chain_finished(CHAIN)


# ---- isolated mode: nothing is followed ----
preferences.setup_execution_mode = "ISOLATED"
run_chain()
check("in Isolated mode the chain is not followed", not direct_report.is_following() and sys.stdout is real_stdout
      and not setup_report_ui.load_report(scene))

# ---- direct mode, all steps run ----
preferences.setup_execution_mode = "DIRECT"
run_chain()
report = setup_report_ui.load_report(scene)
check("Direct mode ends with a stored Setup Report", report is not None and not direct_report.is_following())
check("every step of the chain is listed as done",
      report and [(step["name"], step["state"]) for step in report["steps"]] == [(name, "done") for name in PLANNED[1:]],
      report and report["steps"])
check("what the steps printed is scanned: the silent failure shows up as a warning",
      report and report["status"] == setup_report.SUCCESS_WITH_WARNINGS
      and any("eye highlight" in (finding["name"] + finding["detail"]).lower() for finding in report["findings"]),
      report and [(finding["category"], finding["name"]) for finding in report["findings"]][:4])
check("stdout is given back", sys.stdout is real_stdout)
check("the report is in the Text Editor and on the status line",
      setup_report_ui.REPORT_TEXT_NAME in bpy.data.texts and scene.gacha_setup_status == report["headline"],
      scene.gacha_setup_status)

# ---- direct mode, the chain stops ----
run_chain(stop_after="rig_character")
check("an unfinished chain is still being followed", direct_report.is_following())
report = direct_report.finalize(scene)
states = {step["name"]: step["state"] for step in report["steps"]}
check("a chain that stopped is reported as FAILED with the step it stopped in",
      report["status"] == setup_report.FAILED and states == {
          "import_character_model": "done", "import_materials": "done", "rig_character": "failed",
          "wuwa_finish_setup": "not_run"} and "rig_character" in report["headline"], (report["headline"], states))
check("stdout is given back after a failure too", sys.stdout is real_stdout and not direct_report.is_following())

# ---- other chains and the isolated worker are left alone ----
direct_report.step_starting("genshin.setup_outlines", ["a", "b"], 1)
check("a short chain that is not a full setup is not followed", not direct_report.is_following())
os.environ["GACHA_SETUP_ISOLATED_WORKER"] = "1"
direct_report.step_starting(CHAIN, PLANNED, 1)
check("inside the isolated worker nothing is followed", not direct_report.is_following())
del os.environ["GACHA_SETUP_ISOLATED_WORKER"]

# ---- the real hook ----
calls = []
original = import_order.ComponentFunctionFactory.create_component_function
import_order.ComponentFunctionFactory.create_component_function = staticmethod(
    lambda name: (lambda *args, **kwargs: calls.append((name, kwargs.get("next_step_idx")))))
try:
    import_order.invoke_next_step_ui(CHAIN, 0, "WUTHERING_WAVES", file_directory="C:/characters/Changli")
finally:
    import_order.ComponentFunctionFactory.create_component_function = original
check("invoke_next_step_ui starts following a full setup in Direct mode",
      len(calls) == 1 and calls[0][1] == 1 and direct_report.is_following(), calls)
direct_report.finalize(scene)
preferences.setup_execution_mode = "ISOLATED"

failed = [name for name, ok in RESULTS if not ok]
print("F0.2-direct %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
