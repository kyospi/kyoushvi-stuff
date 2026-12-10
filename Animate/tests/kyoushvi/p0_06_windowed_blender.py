# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-06 headless Blender check: expected panel registry, section-hiding fault, curve-card fault, evaluated mesh check.

Spec: docs/kyoushvi/specs/P0-06.md. Findings: ENG-V2, UX-15.
Runs inside --tier fast (headless, synthetic). The real windowed run lives in tools/kyoushvi/windowed/ and runs
only via --tier windowed.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_06_windowed_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="p0_06_headless_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(TMP / "animate_cfg"))

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), str(detail)[:400]))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail != "" else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=False, handle_error=reraise)

import setup_wizard  # noqa: E402
from tools.kyoushvi.windowed import common as wcommon  # noqa: E402
from tools.kyoushvi.windowed import probe_ui  # noqa: E402

check(
    "P0-06 addon loaded from this checkout",
    Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
    setup_wizard.__file__,
)

# 1. Every expected panel in EXPECTED_SECTIONS is registered in Blender
missing_panels = []
for tab in wcommon.EXPECTED_TABS:
    for panel_id in wcommon.expected_panels_for_tab(tab):
        if not hasattr(bpy.types, panel_id):
            missing_panels.append("%s:%s" % (tab, panel_id))
check(
    "P0-06 every expected panel across 5 tabs is registered in Blender",
    not missing_panels,
    missing_panels,
)

# 2. Synthetic character rig + mesh evaluation helper
bpy.ops.wm.read_homefile(use_empty=True)
arm_data = bpy.data.armatures.new("HeroArm")
arm = bpy.data.objects.new("Hero", arm_data)
bpy.context.scene.collection.objects.link(arm)
arm["gacha_game"] = "WUTHERING_WAVES"
arm["gacha_character"] = "SyntheticHero"

mesh_data = bpy.data.meshes.new("HeroBody")
mesh_data.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
mesh_obj = bpy.data.objects.new("HeroBody", mesh_data)
mesh_obj.parent = arm
bpy.context.scene.collection.objects.link(mesh_obj)
bpy.context.view_layer.update()

mesh_report = probe_ui.measure_evaluated_meshes(bpy.context.scene, arm)
check(
    "P0-06 measure_evaluated_meshes counts > 0 vertices on synthetic mesh",
    mesh_report["total_eval_verts"] == 4 and mesh_report["empty_major_meshes"] == [],
    mesh_report,
)

# Empty evaluated mesh (zero-vertex mesh with modifiers stripped/empty) is flagged
empty_report = probe_ui.evaluate_mesh_gate(
    {"total_raw_verts": 69618, "total_eval_verts": 0, "empty_major_meshes": ["LOD0"]},
    is_wuwa=True,
)
check(
    "P0-06 WuWa 0-vertex evaluated mesh fails the mesh gate",
    not empty_report[0],
    empty_report[1],
)

# 3. Seeded fault hide-section actually hides a section's poll and is caught
faults = wcommon.parse_faults(["hide-section:KYOUSHVI_PT_AnimateHands"])
restorers = probe_ui.apply_faults(faults)
try:
    hands_cls = getattr(bpy.types, "KYOUSHVI_PT_AnimateHands")
    from setup_wizard.kyoushvi import animate_ui
    animate_ui.show_tab(bpy.context, "BODY")
    poll_after = hands_cls.poll(bpy.context)
    check(
        "P0-06 hide-section fault forces target panel poll to False",
        poll_after is False,
        poll_after,
    )
finally:
    for restore in reversed(restorers):
        restore()

hands_cls = getattr(bpy.types, "KYOUSHVI_PT_AnimateHands")
check(
    "P0-06 restoring hide-section fault brings panel poll back to True",
    hands_cls.poll(bpy.context) is True,
    hands_cls.poll(bpy.context),
)

# 4. Seeded fault break-curve-card raises when draw_card is called
from setup_wizard.kyoushvi import curve_editor  # noqa: E402

cfaults = wcommon.parse_faults(["break-curve-card"])
crestorers = probe_ui.apply_faults(cfaults)
caught = ""
try:
    curve_editor.draw_card(None, None)
except RuntimeError as exc:
    caught = str(exc)
finally:
    for restore in reversed(crestorers):
        restore()
check(
    "P0-06 break-curve-card fault raises RuntimeError in curve_editor.draw_card",
    "seeded fault" in caught.lower(),
    caught,
)

failed = [name for name, ok, _ in RESULTS if not ok]
print("P0-06 headless: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
if failed:
    raise SystemExit(1)
