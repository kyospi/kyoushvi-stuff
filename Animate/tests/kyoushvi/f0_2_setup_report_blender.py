# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F0.2 Setup Report inside Blender: result audit, step progress, storage and panel.

Spec: docs/kyoushvi/specs/F0.2.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f0_2_setup_report_blender.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail) if detail else ""), flush=True)


def reraise(error):
    raise error


class FakeLayout:
    """Records what a draw() function puts on screen."""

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
work = Path(tempfile.mkdtemp(prefix="f02_report_"))
character_dir = work / "character"
character_dir.mkdir()
scene = bpy.context.scene

# ---------------------------------------------------------------- result audit
from setup_wizard.kyoushvi import setup_audit, setup_report, setup_report_ui  # noqa: E402


def file_image(name, filepath):
    image = bpy.data.images.new(name, 4, 4)
    image.source = "FILE"
    image.filepath = filepath
    return image


mesh = bpy.data.meshes.new("Body")
mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
body = bpy.data.objects.new("Body", mesh)
scene.collection.objects.link(body)

material = bpy.data.materials.new("BodyMaterial")
material.use_nodes = True
nodes = material.node_tree.nodes
nodes.new("ShaderNodeTexImage").image = file_image("T_body_d.png", str(character_dir / "T_body_d.png"))
nodes.new("ShaderNodeTexImage").image = bpy.data.images.new("generated_ok", 4, 4)
existing = character_dir / "T_exists_d.png"
bpy.data.images.new("writer", 4, 4).save(filepath=str(existing))
nodes.new("ShaderNodeTexImage").image = file_image("T_exists_d.png", str(existing))
group = bpy.data.node_groups.new("ShaderGroup", "ShaderNodeTree")
group.nodes.new("ShaderNodeTexImage").image = file_image("matcap.png.001", str(work / "elsewhere" / "matcap.png"))
nodes.new("ShaderNodeGroup").node_tree = group
mesh.materials.append(material)
file_image("unused_missing.png", str(character_dir / "unused_missing.png"))

curve = body.driver_add("location", 0)
variable = curve.driver.variables.new()
variable.targets[0].id = body
variable.targets[0].data_path = "this_property_does_not_exist"
curve.driver.expression = variable.name
scene.frame_set(2)
bpy.context.view_layer.update()

audit = setup_audit.collect_audit(str(character_dir))
missing = {item["name"]: item for item in audit["missing_images"]}
check("audit lists only used images whose file is missing",
      sorted(missing) == ["T_body_d.png", "matcap.png.001"], sorted(missing))
check("audit marks a missing file inside the character folder as a character texture",
      missing.get("T_body_d.png", {}).get("origin") == "character")
check("audit marks a missing file elsewhere (found inside a node group) as other",
      missing.get("matcap.png.001", {}).get("origin") == "other")
check("audit names the materials that use the image",
      missing.get("T_body_d.png", {}).get("materials") == ["BodyMaterial"])
check("audit counts invalid drivers left in the result",
      audit["invalid_drivers"]["count"] == 1, audit["invalid_drivers"])

# ---------------------------------------------------------------- step progress
from setup_wizard.services.isolation.workflow import checked_workflow  # noqa: E402


def fake_import_order(failing=None):
    def create_component_function(name):
        def run(*_args, **_kwargs):
            if name == failing:
                raise RuntimeError("boom")
            return {"FINISHED"}
        return run
    factory = type("ComponentFunctionFactory", (), {
        "create_component_function": staticmethod(create_component_function)})
    return SimpleNamespace(ComponentFunctionFactory=factory)


steps = ["IMPORTANT_PLACEHOLDER_VALUE_KEEP_INDEX_ABOVE_0_setup_wizard_ui", "import_character_model", "rig_character"]
order = fake_import_order()
with checked_workflow(order, steps) as progress:
    for step in steps[1:]:
        order.ComponentFunctionFactory.create_component_function(step)()
check("workflow hands out the steps that finished, in order",
      progress and progress.get("done") == steps[1:], progress)

order = fake_import_order(failing="rig_character")
progress = None
try:
    with checked_workflow(order, steps) as progress:
        for step in steps[1:]:
            order.ComponentFunctionFactory.create_component_function(step)()
except RuntimeError:
    pass
described = setup_report.steps_from_progress(steps, progress["done"], progress["failures"]) if progress else []
check("a failing step is recorded as failed",
      [s["state"] for s in described] == ["done", "failed"], described)

# ---------------------------------------------------------------- report storage + panel
log_path = work / "isolated_blender.log"
log_path.write_text(
    "[WUWA HEAD] Notice merging eye highlight: 'WW_OT_SetUpHeadDriver' object has no attribute 'context'\n"
    + "".join("[MAT] PNG NOT FOUND: E:\\c\\T_%d_d.png\n" % i for i in range(7)),
    encoding="utf-8")
status = {"state": "SUCCESS", "message": "Setup completed successfully.", "audit": audit,
          "steps": [{"name": "import_character_model", "state": "done"}]}

report = setup_report_ui.finalize_job(scene, status, str(log_path))
stored = json.loads(scene.ky_setup_report)
check("the report is stored on the scene", stored == report and stored["status"] == "SUCCESS_WITH_WARNINGS",
      stored.get("status"))
text = bpy.data.texts.get(setup_report_ui.REPORT_TEXT_NAME)
check("the report is saved as a text datablock",
      text is not None and report["headline"] in text.as_string() and "T_body_d.png" in text.as_string())
check("a plain success message is replaced by the warning headline",
      setup_report_ui.final_status_text(scene, "Setup completed successfully.") == report["headline"],
      setup_report_ui.final_status_text(scene, "Setup completed successfully."))
check("other status messages are left alone",
      setup_report_ui.final_status_text(scene, "Error appending character: x") == "Error appending character: x")

layout = FakeLayout()
setup_report_ui.draw_summary(layout, bpy.context)
warning_names = [f["name"] for f in report["findings"] if f["level"] == "warning"]
panel_text = " ".join(layout.log["labels"])  # a long line wraps onto more labels
shown = [name for name in warning_names if name in panel_text]
check("the panel shows at most 5 warnings", len(shown) == 5, "%d of %d shown" % (len(shown), len(warning_names)))
check("the panel says how many more warnings the report holds",
      any("%d more" % (len(warning_names) - 5) in label for label in layout.log["labels"]), layout.log["labels"])
check("the panel offers the Setup Report button", "kyoushvi.show_setup_report" in layout.log["operators"])
check("the Setup Report operator runs", bpy.ops.kyoushvi.show_setup_report("EXEC_DEFAULT") == {"FINISHED"})

unreadable = setup_report_ui.finalize_job(scene, dict(status), str(work / "no_such.log"))
check("an unreadable log is reported, not ignored",
      any(f["category"] == "log_unreadable" for f in unreadable["findings"]))

# ---------------------------------------------------------------- host: failed job
from setup_wizard.services.isolation import isolation_service  # noqa: E402

status_path = work / "status.json"
status_path.write_text(json.dumps({
    "state": "ERROR", "message": "Error during setup process.",
    "traceback": "Traceback (most recent call last):\nRuntimeError: rig_character: boom",
    "steps": [{"name": "rig_character", "state": "failed"}]}), encoding="utf-8")
log_path.write_text("[GACHA SETUP WORKER] ERROR: Error during setup process.\n", encoding="utf-8")
process = subprocess.Popen([sys.executable, "-c", "pass"])
process.wait()
isolation_service._ACTIVE_JOB = {
    "process": process, "status_path": str(status_path), "result_path": str(work / "missing.blend"),
    "job_dir": str(work), "log_path": str(log_path), "log_handle": open(os.devnull, "w"),
    "originating_scene_name": scene.name,
}
isolation_service._poll_job()
stored = json.loads(scene.ky_setup_report)
check("a failed job stores a FAILED report with the failed step",
      stored["status"] == "FAILED" and stored["steps"] == [{"name": "rig_character", "state": "failed"}],
      stored["status"])
check("a failed job keeps the failure in the panel status", scene.gacha_setup_status.startswith("Setup failed"),
      scene.gacha_setup_status)

layout = FakeLayout()
isolation_service.draw_setup_status_box(layout, bpy.context, SimpleNamespace())
check("the setup status box includes the report summary",
      "kyoushvi.show_setup_report" in layout.log["operators"])

failed = [name for name, ok in RESULTS if not ok]
print("F0.2 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
