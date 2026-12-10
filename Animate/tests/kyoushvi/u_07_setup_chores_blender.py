# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-07 setup chores automatic (audit UX-10).

A  After Set Up Character (hooks.after_append on "Hero" of the invariants harness with its sliders taken away, as
   a fresh setup leaves it): the character has face sliders and hand sliders without a click.
B  Fix Textures is drawn only when the broken-texture count is above 0.
C  An R2-era file (hand sliders made by the pre-Q-17 code, version 1, the face slider list not filled; saved and
   opened again, so migrate.py runs): the panel shows no red Update button, only "Upgrade this file"; after it the
   sliders are up to date, keep their values and keys, and work (Fist L bends the index finger, face A moves the
   face mesh).
D  Harness (E:\\Keshii\\Dev\\test-runs, read-only copy in a temp folder; R407_SKIP_HARNESS=1 skips it): Changli's
   setup result gets face and hand sliders from the same post-setup call, timed.

U07_ROOT=<checkout> runs the same checks on another checkout's add-on (the numbers before U-07).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/u_07_setup_chores_blender.py
"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import bpy

ROOT = Path(os.environ.get("U07_ROOT") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
sys.path.insert(0, str(ROOT / "tests" / "kyoushvi"))
RESULTS = []
os.environ.setdefault("ANIMATE_CONFIG_DIR", tempfile.mkdtemp(prefix="u07_cfg_"))
HARNESS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))
CHANGLI = HARNESS / "WUTHERING_WAVES" / "Changli_result.blend"


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    text = str(detail)[:300]
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + text if text else ""), flush=True)


from qa import invariants  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="u07_"))
ctx = invariants.open_file(invariants.base_file(work, 30, seeded=False))
from setup_wizard.kyoushvi import animate_sections, face_sliders, hand_sliders, hooks, texture_fix  # noqa: E402
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402

try:
    from setup_wizard.kyoushvi import setup_chores  # noqa: E402
except ImportError:
    setup_chores = None


class FakeLayout:
    def __init__(self, log=None):
        self.log = log if log is not None else {"operators": [], "alert": []}
        self.alert = False

    def operator(self, idname, text="", **_kwargs):
        self.log["operators"].append((idname, text))
        if self.alert:
            self.log["alert"].append(text)
        return FakeLayout(self.log)

    def panel(self, *_args, **_kwargs):   # an open "More" fold
        return FakeLayout(self.log), FakeLayout(self.log)

    def __getattr__(self, _name):
        return lambda *_args, **_kwargs: FakeLayout(self.log)


# ---------------------------------------------------------------- A: a fresh setup gets its sliders
scene = ctx.scene
for rig in pm.find_characters(scene):
    face_sliders.remove(scene, rig)
    hand_sliders.remove(rig)
fresh = [rig.name for rig in pm.find_characters(scene) if not face_sliders.is_set_up(rig)
         and not hand_sliders.is_set_up(rig)]
started = time.perf_counter()
hooks.after_append(bpy.context, scene)
seconds = time.perf_counter() - started
new = [bpy.data.objects[name] for name in hooks._run.get("rigs", [])]
made = [(rig.name, face_sliders.is_set_up(rig), len(face_sliders.names(rig)), hand_sliders.is_set_up(rig))
        for rig in new]
check("U-07 A the setup hook made face and hand sliders (%.2f s)" % seconds,
      len(fresh) == 2 and new and all(face and count > 0 and hands for _n, face, count, hands in made), made)
check("U-07 A the face slider list is filled (no Update Face Sliders)",
      new and all(len(rig.ky_face_items) == len(face_sliders.names(rig)) > 0 for rig in new),
      [(rig.name, len(rig.ky_face_items)) for rig in new])
hooks._run.clear()

# ---------------------------------------------------------------- B: Fix Textures only above 0
fix_drawn = {}
for count in (0, -1, 3):
    scene.ky_broken_textures = count
    layout = FakeLayout()
    texture_fix.draw(layout, bpy.context)
    fix_drawn[count] = [text for idname, text in layout.log["operators"] if idname == "kyoushvi.fix_textures"]
check("U-07 B Fix Textures: hidden at 0 and on a file without broken textures, shown at 3",
      fix_drawn[0] == [] and fix_drawn[-1] == [] and len(fix_drawn[3]) == 1, fix_drawn)

# ---------------------------------------------------------------- C: an R2-era file
import q_17_reference  # noqa: E402

ctx = invariants.open_file(invariants.base_file(work, 30, seeded=False))
scene, rig = ctx.scene, ctx.hero
hand_sliders.remove(rig)
q_17_reference.set_up(rig)
rig[hand_sliders._VERSION] = 1          # made before R3 (the pinky and thumb could bend the wrong way)
rig.pop(hand_sliders._FIT, None)         # and before Q-17 (no fit to the hand)
rig.ky_face_items.clear()                # the face slider list of an R2 file is not filled
fist = hand_sliders.prop_name("fist", "L")
hand_sliders.home_of(rig, fist)[fist] = 0.7
hand_sliders.home_of(rig, fist).keyframe_insert('["%s"]' % fist, frame=1, group="Hands")
old = work / "r2_era.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(old), copy=True, check_existing=False)
ctx = invariants.open_file(old)
scene, rig = ctx.scene, ctx.hero


def panel():
    layout = FakeLayout()
    animate_sections.draw_face(layout, bpy.context)
    animate_sections.draw_hands(layout, bpy.context)
    return layout.log


log = panel()
updates = [text for _idname, text in log["operators"] if text.startswith("Update") or text.startswith("Fit Fist")]
upgrade_texts = [text for idname, text in log["operators"] if idname == "kyoushvi.upgrade_file"]
print("R2-era panel: red %s, update buttons %s, upgrade %s" % (log["alert"], updates, upgrade_texts))
check("U-07 C an R2-era file needs an upgrade (face list, hand version, fist fit)",
      setup_chores is not None and set(sum(setup_chores.pending_in(scene).values(), [])) >= {"face sliders",
                                                                                          "hand sliders"},
      setup_chores and setup_chores.pending_in(scene))
check("U-07 C panel (with the animate_sections wiring of the L-auto handoff): no red Update button",
      not log["alert"] and not updates, (log["alert"], updates))
check("U-07 C panel: one 'Upgrade this file' button", len(upgrade_texts) >= 1 and set(upgrade_texts) == {
    "Upgrade this file"}, upgrade_texts)
helper = FakeLayout()
drawn = setup_chores is not None and setup_chores.draw_upgrade(helper, bpy.context)
check("U-07 C setup_chores.draw_upgrade draws exactly 'Upgrade this file', not red",
      drawn and helper.log["operators"] == [("kyoushvi.upgrade_file", "Upgrade this file")] and not helper.log["alert"],
      helper.log)

result = bpy.ops.kyoushvi.upgrade_file() if setup_chores is not None and bpy.ops.kyoushvi.upgrade_file.poll() \
    else {"NOT AVAILABLE"}
scene.frame_set(1)
check("U-07 C Upgrade this file: nothing left to upgrade, hand sliders current and fitted, face list filled",
      result == {"FINISHED"} and not setup_chores.pending_in(scene)
      and rig.get(hand_sliders._VERSION, 1) == hand_sliders.VERSION and not hand_sliders.refit_available(rig)
      and len(rig.ky_face_items) == len(face_sliders.names(rig)) > 0, result)
log = panel()
check("U-07 C after it the panel shows no Update and no Upgrade button",
      not [t for _i, t in log["operators"] if t.startswith(("Update", "Fit Fist", "Upgrade"))],
      [t for _i, t in log["operators"] if t.startswith(("Update", "Fit Fist", "Upgrade"))])
home = hand_sliders.home_of(rig, fist)
from setup_wizard.kyoushvi import anim_utils  # noqa: E402
keyed = any('["%s"]' % fist in c.data_path for c in anim_utils.action_fcurves(rig))
check("U-07 C Fist L keeps its value and its key", abs(float(home[fist]) - 0.7) < 1e-4 and keyed,
      (float(home[fist]), keyed))


def bone_turn(name):
    bpy.context.view_layer.update()
    return rig.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones[name].matrix.copy()


finger = next(b.name for b in rig.pose.bones if b.name.startswith("DEF-f_index.02.L"))
home[fist] = 0.0
rig.update_tag()
opened = bone_turn(finger)
home[fist] = 1.0
rig.update_tag()
closed = bone_turn(finger)
moved = max(abs(a - b) for ra, rb in zip(opened, closed) for a, b in zip(ra, rb))
check("U-07 C the hand sliders work after the upgrade: Fist L 0 -> 1 bends the index (%.3f)" % moved, moved > 0.01,
      moved)
face = next(obj for obj in pm.character_meshes(scene, [rig]) if obj.data.shape_keys)
face_home = face_sliders.owner(rig)


def face_points():
    face.update_tag()
    rig.update_tag()
    bpy.context.view_layer.update()
    mesh = face.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    points = [tuple(v.co) for v in mesh.vertices]
    face.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
    return points


face_home[face_sliders.prop_name("A")] = 0.0
rest = face_points()
face_home[face_sliders.prop_name("A")] = 1.0
open_mouth = face_points()
shift = max(abs(a - b) for pa, pb in zip(rest, open_mouth) for a, b in zip(pa, pb))
check("U-07 C the face sliders work after the upgrade: A 0 -> 1 moves the face (%.4f)" % shift, shift > 1e-3, shift)

# ---------------------------------------------------------------- D: Changli (harness, read-only copy)
if os.environ.get("R407_SKIP_HARNESS") or not CHANGLI.is_file():
    print("SKIP harness Changli (no %s or R407_SKIP_HARNESS)" % CHANGLI)
else:
    copy = work / "changli_copy.blend"
    shutil.copy2(CHANGLI, copy)
    bpy.ops.wm.open_mainfile(filepath=str(copy), load_ui=False)
    scene = bpy.context.scene
    rigs = pm.find_characters(scene)
    had = [(face_sliders.is_set_up(r), hand_sliders.is_set_up(r)) for r in rigs]
    for r in rigs:          # the harness result may be newer than this row: start from a fresh setup's state
        face_sliders.remove(scene, r)
        hand_sliders.remove(r)
    started = time.perf_counter()
    done = setup_chores.after_setup(bpy.context, scene, rigs) if setup_chores else []
    seconds = time.perf_counter() - started
    got = [(r.name, len(face_sliders.names(r)), hand_sliders.is_set_up(r)) for r in rigs]
    print("Changli: had %s, post-setup %.2f s, %s, made %s" % (had, seconds, done, got))
    check("U-07 D Changli: face and hand sliders after the setup, no click (%.2f s)" % seconds,
          rigs and all(count > 0 and hands for _n, count, hands in got), got)
    check("U-07 D Changli: nothing to upgrade right after the setup",
          setup_chores is not None and not setup_chores.pending_in(scene), setup_chores and
          setup_chores.pending_in(scene))

shutil.rmtree(work, ignore_errors=True)
failed = [name for name, ok in RESULTS if not ok]
print("U-07 setup chores: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)))
sys.exit(1 if failed else 0)
