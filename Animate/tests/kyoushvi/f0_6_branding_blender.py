# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F0.6: the add-on presents itself as "Animate"; "Gacha Setup" survives only in the credit.

Spec: docs/kyoushvi/specs/F0.6.md.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/f0_6_branding_blender.py
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
OLD = "Gacha Setup"
CREDIT = "Animate is based on Gacha Setup by Mken, OctavoPE, Enthralpy and PaoloESAN (GPL-3.0)."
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


def all_subclasses(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from all_subclasses(sub)


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402

# ---- K1: identity in the add-on list ----
info = setup_wizard.bl_info
check("K1 the add-on is called Animate", info["name"] == "Animate", info["name"])
check("K1 the author is Kyoushvi", info["author"] == "Kyoushvi", info["author"])
# P0-01: the version follows docs/kyoushvi/STATUS.md (it was 0.1.0 until 20 Nov 2026)
import re  # noqa: E402
status_version = re.search(r"Versi add-on: \*\*(\d+\.\d+\.\d+)\*\*",
                           (REPO / "docs" / "kyoushvi" / "STATUS.md").read_text(encoding="utf-8"))
VERSION = ".".join(str(part) for part in info["version"])
check("K1 the version is the one STATUS.md names", status_version and status_version.group(1) == VERSION,
      (VERSION, status_version.group(1) if status_version else None))
check("K1 the location names the Animate tab", "Animate" in info["location"] and OLD not in info["location"],
      info["location"])
check("K1 the description does not mention the old name", OLD not in info["description"], info["description"])

# ---- K2 / K3: everything registered ----
ours = [cls for base in (bpy.types.Panel, bpy.types.Operator, bpy.types.Menu) for cls in all_subclasses(base)
        if cls.__module__.split(".")[0] == "setup_wizard" and getattr(cls, "is_registered", False)]
panels = [cls for cls in ours if issubclass(cls, bpy.types.Panel)]
old_tabs = sorted({"%s (%s)" % (cls.__name__, cls.bl_category) for cls in panels
                   if OLD in getattr(cls, "bl_category", "")})
check("K2 no panel sits in a 'Gacha Setup' tab", not old_tabs, old_tabs)
in_animate = [cls for cls in panels if getattr(cls, "bl_category", "") == "Animate"]
check("K2 the panels live in the Animate tab", len(in_animate) >= 20, "%d panels" % len(in_animate))
old_text = sorted("%s.%s" % (cls.__name__, attr) for cls in ours for attr in ("bl_label", "bl_description")
                  if OLD in (getattr(cls, attr, "") or ""))
check("K3 no registered class shows the old name in its label or tooltip", not old_text, old_text)
old_props = sorted("%s.%s" % (owner.__name__, prop.identifier)
                   for owner in (bpy.types.Scene, bpy.types.Object, bpy.types.WindowManager, bpy.types.Armature)
                   for prop in owner.bl_rna.properties if OLD in prop.name or OLD in prop.description)
check("K3 no property shows the old name", not old_props, old_props)

# ---- K4: source scan ----
ALLOWED = {  # file -> how many literals may stay, and why
    "kyoushvi/branding.py": 4,  # the GPL credit (sentence + wrapped first line) and the two old tab names it maps
    "character_rig_setup/rig_ui_utils.py": 1,  # list of old add-on names, used for a version lookup
    "ui/unified_ui_setup_wizard_menu.py": 1,  # upstream's header label, unreachable since F0.6
}
found = {}
leftovers = []
for path in sorted((REPO / "setup_wizard").rglob("*.py")):
    relative = path.relative_to(REPO / "setup_wizard").as_posix()
    tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
            skip.update(id(sub) for sub in ast.walk(node))
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            skip.add(id(node.value))  # docstring
        elif isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "bl_category" for target in node.targets):
            skip.update(id(sub) for sub in ast.walk(node))  # replaced at register time, see K2
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str) and OLD in node.value
                and id(node) not in skip and not node.value.startswith("http")):
            found[relative] = found.get(relative, 0) + 1
            if found[relative] > ALLOWED.get(relative, 0):
                leftovers.append("%s:%d %r" % (relative, node.lineno, node.value[:50]))
check("K4 the source shows 'Gacha Setup' to users only in the credit line", not leftovers, leftovers)

# ---- K5: About panel and preferences ----
from setup_wizard import preferences as addon_preferences  # noqa: E402
from setup_wizard.ui import unified_ui_setup_wizard_menu as unified_ui  # noqa: E402

for label, draw in (("About panel", unified_ui.CSW_PT_Updater_UI_Layout.draw),
                    ("preferences", addon_preferences.CharacterSetupWizardAddonPreferences.draw)):
    layout = FakeLayout()
    draw(SimpleNamespace(layout=layout), bpy.context)
    shown = " ".join(layout.log["labels"])
    has_credit = CREDIT in " ".join(shown.split())
    if label == "preferences":
        check("K5 preferences shows the full credit line", has_credit, layout.log["labels"])
    else:
        # name, version, build id (P0-01); Copy Debug Info is a button, not a label (P0-13)
        check("K5 the sidebar About panel stays short: no credit, no update note",
              not has_credit and len(layout.log["labels"]) == 3, layout.log["labels"])
    if label == "About panel":
        from setup_wizard.kyoushvi import build_info  # noqa: E402
        check("K5 About panel shows the name and version",
              "Animate" in layout.log["labels"] and any(VERSION in text for text in layout.log["labels"]),
              layout.log["labels"])
        check("K5 About panel shows the build id", "Build " + build_info.build_id() in layout.log["labels"],
              layout.log["labels"])
check("K5 the top panel is titled About", unified_ui.CSW_PT_Updater_UI_Layout.bl_label == "About",
      unified_ui.CSW_PT_Updater_UI_Layout.bl_label)

# ---- K6: files the add-on creates, README ----
service_source = (REPO / "setup_wizard" / "services" / "isolation" / "isolation_service.py").read_text(encoding="utf-8")
check("K6 the setup job folder is named after Animate",
      "GachaSetup_" not in service_source and 'prefix="Animate_"' in service_source)
from setup_wizard.kyoushvi import setup_report_ui  # noqa: E402
check("K6 the saved report text is named after Animate", setup_report_ui.REPORT_TEXT_NAME == "Animate Setup Report",
      setup_report_ui.REPORT_TEXT_NAME)
check("K6 README carries the credit line", CREDIT in (REPO / "README.md").read_text(encoding="utf-8"))

failed = [name for name, ok in RESULTS if not ok]
print("F0.6 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
