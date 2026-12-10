# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Review fixes in what the panel says and picks (docs/kyoushvi/specs/FIX.md). Synthetic Hero/Twin.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/fix_ui_blender.py

U1  pick Twin -> Make Walk -> Ctrl+Z: Twin is still the picked character, the next Make Walk lands on Twin
U2  a character with only an Idle: the Motion header (row on Walk) still offers Clear Idle
U3  the Undo Magic question counts what Magic added and says that work made after Magic stays
U4  popups leave zero counts out
U5  Undo History names: Make Walk, Clear Walk, Clear Idle, Clear Ragdoll
"""
import os
import sys
import tempfile
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
WORK = Path(tempfile.mkdtemp(prefix="fix_ui_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))

from qa import invariants  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:500]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


invariants.enable_addon()
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import animate_sections, animate_ui, results  # noqa: E402

check("S0 the add-on under test is this checkout", Path(setup_wizard.__file__).resolve().parents[1] == ROOT,
      setup_wizard.__file__)
invariants.build_characters(WORK)
CLEAN30 = invariants.base_file(WORK, 30, seeded=False)
PATH30 = invariants.base_file(WORK, 30)

# ================================================================ U1: the pick stays out of undo
invariants.open_file(CLEAN30)
bpy.ops.ed.undo_push(message="fix_ui: file open")
wm = bpy.context.window_manager
wm.ky_character_choice = invariants.TWIN           # the picker (window manager: no undo step of its own)
bpy.context.scene.frame_current = 1
done = bpy.ops.kyoushvi.make_walk_cycle("EXEC_DEFAULT", True)    # a click: its own undo step
twin = bpy.data.objects[invariants.TWIN]
first = done == {"FINISHED"} and results.has_result(twin, results.WALK)
bpy.ops.ed.undo()
scene = bpy.context.scene
twin, hero = bpy.data.objects[invariants.TWIN], bpy.data.objects[invariants.HERO]
picked = scene.ky_character.name if scene.ky_character else ""
check("U1 Ctrl+Z after Make Walk takes the walk back but not the pick",
      first and not results.has_result(twin, results.WALK) and picked == invariants.TWIN
      and wm.ky_character_choice == invariants.TWIN, (picked, wm.ky_character_choice))
done = bpy.ops.kyoushvi.make_walk_cycle("EXEC_DEFAULT", True)
check("U1 ... the next Make Walk lands on Twin again, not on Hero",
      done == {"FINISHED"} and results.has_result(bpy.data.objects[invariants.TWIN], results.WALK)
      and not results.has_result(bpy.data.objects[invariants.HERO], results.WALK))

# ================================================================ U2: Motion header with only an Idle
ctx = invariants.open_file(CLEAN30)
ok, text = invariants.press("kyoushvi.make_idle")
animate_ui.window_manager(bpy.context).ky_motion_kind = "WALK"
status, clear, has, _icon = animate_sections.motion_status(bpy.context, ctx.hero)
check("U2 only an Idle, the row on Walk: the header still offers its Clear (Clear Idle)",
      ok and clear == "kyoushvi.clear_idle" and has and "Idle" in status, (text, status, clear, has))

# ================================================================ U3: the Undo Magic question
ctx = invariants.open_file(PATH30)
ok, text = invariants.press("kyoushvi.magic")
asked = animate_sections.question(bpy.context, "kyoushvi.undo_magic")
check("U3 Undo Magic asks with a count of what Magic added and says later work stays",
      ok and asked.keys and asked.keys > 0 and "made after Magic stay" in asked.message
      and "lost" not in asked.message, asked.message)

# ================================================================ U4 / U5
check("U4 zero counts are left out of the popups",
      animate_sections._and(["0 spring keyframes", "2,160 chest keyframes"]) == "2,160 chest keyframes"
      and animate_sections._and(["0 walk keyframes"]) == "0 walk keyframes")
labels = {idname: animate_sections.operator_class(idname).bl_label
          for idname in ("kyoushvi.make_walk_cycle", "kyoushvi.clear_walk", "kyoushvi.clear_idle",
                         "kyoushvi.clear_ragdoll")}
check("U5 Undo History names match the questions",
      labels == {"kyoushvi.make_walk_cycle": "Make Walk", "kyoushvi.clear_walk": "Clear Walk",
                 "kyoushvi.clear_idle": "Clear Idle", "kyoushvi.clear_ragdoll": "Clear Ragdoll"}, labels)

failed = [name for name, ok in RESULTS if not ok]
print("SUMMARY %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
if failed:
    sys.exit(1)
