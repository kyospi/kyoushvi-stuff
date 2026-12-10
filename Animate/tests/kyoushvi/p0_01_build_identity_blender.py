# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-01: the add-on installed from a release zip shows one build id in About, the Setup Report and the debug report.

Spec: docs/kyoushvi/specs/P0-01.md. Makes a zip of HEAD with tools/kyoushvi/release.py (needs git), unzips it
into a temporary add-ons folder and enables the add-on from there, as an install from the zip would.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_01_build_identity_blender.py
"""
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

REPO = Path(__file__).resolve().parents[2]
WORK = Path(tempfile.mkdtemp(prefix="p0_01_"))
os.environ["ANIMATE_CONFIG_DIR"] = str(WORK / "config")
RESULTS = []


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


done = subprocess.run([sys.executable, str(REPO / "tools" / "kyoushvi" / "release.py"), "--out", str(WORK / "zips"),
                       "--json"], capture_output=True, text=True, check=False)
check("B0 release.py makes a zip of HEAD", done.returncode == 0, (done.stdout + done.stderr)[-300:])
release = json.loads(done.stdout) if done.returncode == 0 else {}
addons = WORK / "addons"
with zipfile.ZipFile(release["zip"]) as archive:
    archive.extractall(addons)
sys.path.insert(0, str(addons))
addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import build_info, diagnostics, setup_report, setup_report_ui  # noqa: E402
from setup_wizard.ui import unified_ui_setup_wizard_menu as unified_ui  # noqa: E402

check("B1 the add-on was loaded from the unzipped release",
      Path(setup_wizard.__file__).resolve().parent == (addons / "setup_wizard").resolve(), setup_wizard.__file__)
stamp_id = release.get("build_id")
check("B1 the installed copy knows it is a release of that commit",
      build_info.current()["channel"] == "release" and build_info.build_id() == stamp_id
      and build_info.current()["commit"] == release["stamp"]["commit"], (build_info.current(), stamp_id))

layout = FakeLayout()
unified_ui.CSW_PT_Updater_UI_Layout.draw(SimpleNamespace(layout=layout), bpy.context)
check("B2 About shows the release's build id", "Build " + stamp_id in layout.log["labels"], layout.log["labels"])

report = setup_report_ui.store_report(bpy.context.scene, setup_report.build_report({"state": "SUCCESS"}, ""))
stored = json.loads(bpy.context.scene.ky_setup_report)
text = bpy.data.texts[setup_report_ui.REPORT_TEXT_NAME].as_string()
check("B3 the Setup Report is stamped with the same build", stored.get("build") == stamp_id
      and ("Build: " + stamp_id) in text.splitlines()[:3], (stored.get("build"), text.splitlines()[:3]))
earlier = setup_report.build_report({"state": "SUCCESS"}, "")
earlier["build"] = "0.8.9-0000000"
setup_report_ui.store_report(bpy.context.scene, earlier)
check("B3 a report keeps the build that made it when it is stored again",
      json.loads(bpy.context.scene.ky_setup_report)["build"] == "0.8.9-0000000")

info = diagnostics.debug_info(bpy.context)
check("B4 Copy Debug Info names the same build", info["build_id"] == stamp_id and info["build"]["channel"] == "release",
      info["build_id"])

declared = tuple(setup_wizard.bl_info["blender"])
check("B5 bl_info names the Blender the add-on is tested on (5.2) and this Blender satisfies it",
      declared[:2] == tuple(bpy.app.version[:2]) and declared <= tuple(bpy.app.version), (declared, bpy.app.version))
check("B5 the zip's version is bl_info's", stamp_id.split("-")[0] == ".".join(map(str, setup_wizard.bl_info["version"])),
      stamp_id)

failed = [name for name, ok in RESULTS if not ok]
print("P0-01 build identity: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
if failed:
    raise SystemExit("FAILED: " + "; ".join(failed))
