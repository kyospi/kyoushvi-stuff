# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""B-40 (Kyoushvi, 4 Dec 2026: "setiap kali aku update motion selalu muncul warning error"): Physics and Damped
Tracking with Chest on, once the hair was baked before. The button bakes the chest first, and the chest's own hair &
cloth update (Q-13, results.made) started a job in a window: the button's hair & cloth bake was then refused ("Animate
is still busy with Chest: hair & cloth") and the hair was baked again with the values recorded before, not the panel's.

Headless Blender runs a job at once, so here the chest's update starts as it does in a window: it begins and keeps
running.

1. Damped Tracking with Chest on after a first bake: no error, no job of the chest's own, the hair baked with the
   panel's Tracking Softness (0.2; 0.4 before).
2. The same with Physics.
3. A part switched off is marked out of date (Update in Hair & cloth), its keys stay.
4. Make Chest alone still updates the hair and clothes after it (Q-13).
5. While a bake runs, the two buttons are greyed out (their poll says why) instead of a traceback from the bakes they
   call.

    blender --background --factory-startup --python-exit-code 1 \
        --python tests/kyoushvi/b40_hair_button_chest_blender.py
"""
import math
import sys
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:300] if detail else ""), flush=True)


def finish():
    failed = [name for name, ok in RESULTS if not ok]
    print("B-40: %d/%d passed" % (len(RESULTS) - len(failed), len(RESULTS)), flush=True)
    if failed:
        raise SystemExit(1)
    print("ALL PASS")


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import character, jobs, results, secondary  # noqa: E402
from qa import invariants  # noqa: E402

origin = Path(setup_wizard.__file__).resolve().parent
check("the add-on under test is this checkout", origin == (ROOT / "setup_wizard").resolve(), origin)

HAIR_BONES = ["hair.%d" % n for n in range(4)]
SKIRT_BONES = ["skirt.%d" % n for n in range(3)]
FRAMES = range(1, 61, 3)


def make_character():
    """A rig with a torso that turns, breast.L/R on the chest, a hair chain and a skirt chain (as x_01's)."""
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 60, 1
    rig = bpy.data.objects.new("Hero37", bpy.data.armatures.new("Hero37"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Hero37"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [
        ("root", (0, 0, 0), (0, 0.3, 0), None),
        ("torso", (0, 0, 1.0), (0, 0.2, 1.0), "root"),
        ("chest", (0, 0, 1.2), (0, 0, 1.4), "torso"),
        ("head", (0, 0, 1.5), (0, 0, 1.7), "chest"),
        ("breast.L", (0.08, -0.10, 1.28), (0.08, -0.18, 1.25), "chest"),
        ("breast.R", (-0.08, -0.10, 1.28), (-0.08, -0.18, 1.25), "chest"),
    ]
    layout += [(name, (0, 0.12, 1.65 - 0.14 * n), (0, 0.12, 1.51 - 0.14 * n), "head" if n == 0 else HAIR_BONES[n - 1])
               for n, name in enumerate(HAIR_BONES)]
    layout += [(name, (0.12, 0.0, 0.95 - 0.14 * n), (0.12, 0.0, 0.81 - 0.14 * n),
                "torso" if n == 0 else SKIRT_BONES[n - 1]) for n, name in enumerate(SKIRT_BONES)]
    for name, head_at, tail_at, parent in layout:
        bone = edit.new(name)
        bone.head, bone.tail = head_at, tail_at
        bone.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    hair_col = rig.data.collections.new("Hair")
    cloth_col = rig.data.collections.new("Clothes")
    for name in HAIR_BONES:
        hair_col.assign(rig.data.bones[name])
    for name in SKIRT_BONES:
        cloth_col.assign(rig.data.bones[name])
    torso = rig.pose.bones["torso"]
    torso.rotation_mode = "XYZ"
    for frame, turn in ((1, 0.0), (15, 0.7), (30, -0.7), (45, 0.5), (60, 0.0)):
        torso.rotation_euler = (0.0, 0.0, turn)
        torso.keyframe_insert("rotation_euler", frame=frame)
    character.pick(bpy.context, rig)
    scene.ky_motion_hair_on = True
    scene.ky_motion_clothes_on = True
    scene.ky_spring_collide = False
    scene.ky_spring_preset_hair = "CALM"
    scene.ky_spring_preset = "CLOTH"
    scene.ky_chest_bounce = True
    scene.ky_chest_bounce_strength = 1.0
    return scene, rig


def poses(rig, bones):
    """Each bone's pose matrix on FRAMES, as the scene plays it."""
    scene = bpy.context.scene
    seen = {}
    for frame in FRAMES:
        scene.frame_set(frame)
        seen.update({(name, frame): rig.pose.bones[name].matrix.copy() for name in bones})
    return seen


def apart_deg(a, b):
    """The largest turn between the same bone on the same frame in two pose sets, in degrees."""
    return max(math.degrees(a[key].to_quaternion().rotation_difference(b[key].to_quaternion()).angle) for key in a)


scene, rig = make_character()
ok0, said0 = invariants.press("kyoushvi.make_damped_track")
check("set-up: the first Damped Tracking makes the chest, the hair and the clothes (Softness 0.4)",
      ok0 and set(results.spring_parts(rig)) == {"HAIR", "CLOTHES"}
      and results.record(rig, results.CHEST) is not None
      and results.spring_parts(rig)["HAIR"]["settings"].get("softness") == 0.4, said0)

real_start = jobs.start
started = []


def window_start(context, job, operator=None, modal=None):
    """jobs.start as in a window for the chest's own hair & cloth update: the job begins and keeps running."""
    if job.name.endswith(": hair & cloth") and jobs._active is None:
        started.append(job.name)
        jobs.begin(job, undo=job.undo, log=True)
        return {"FINISHED"}
    return real_start(context, job, operator, modal)


def left_running():
    """The update jobs the press started; the one left running (it never ticks here) is let go."""
    names = list(started)
    started.clear()
    jobs._active = None
    return names


jobs.start = window_start
try:
    # ---- 1. Damped Tracking ----
    soft_04 = poses(rig, HAIR_BONES)
    scene.ky_spring_softness = 0.2
    ok, said = invariants.press("kyoushvi.make_damped_track")
    left = left_running()
    hair = results.spring_parts(rig)["HAIR"]["settings"]
    soft_02 = poses(rig, HAIR_BONES)
    check("1. Damped Tracking with Chest on after a first bake: no error", ok and "still busy" not in said, said)
    check("1. ... the chest leaves the hair and clothes to the button: no job of its own", left == [], left)
    check("1. ... the hair is baked with the panel's Tracking Softness (0.2, was 0.4) and plays it",
          hair.get("softness") == 0.2 and apart_deg(soft_04, soft_02) > 0.1,
          (hair, round(apart_deg(soft_04, soft_02), 4)))

    # ---- 2. Physics ----
    ok_p, said_p = invariants.press("kyoushvi.make_hair_cloth")
    left_p = left_running()
    physics = poses(rig, HAIR_BONES)
    check("2. Physics with Chest on: no error, no job of the chest's own, the hair made with Physics",
          ok_p and left_p == [] and scene.ky_spring_method == "PHYSICS"
          and results.spring_parts(rig)["HAIR"]["settings"].get("method") != "DAMPED"
          and apart_deg(soft_02, physics) > 0.1, (said_p, left_p))

    # ---- 3. a part switched off ----
    skirt = poses(rig, SKIRT_BONES)
    scene.ky_motion_clothes_on = False
    ok_s, said_s = invariants.press("kyoushvi.make_damped_track")
    left_s = left_running()
    cloth = results.spring_parts(rig)["CLOTHES"]["settings"]
    scene.ky_motion_clothes_on = True   # off shows the rest shape; on again they play their keys
    moved = apart_deg(skirt, poses(rig, SKIRT_BONES))
    check("3. a part switched off: no error, marked out of date (Update in Hair & cloth), its keys stay",
          ok_s and left_s == [] and cloth.get(secondary.STALE) is True and moved < 1e-4,
          (ok_s, left_s, cloth.get(secondary.STALE), round(moved, 6), said_s))

    # ---- 4. Make Chest alone ----
    ok_c, said_c = invariants.press("kyoushvi.bake_chest")
    left_c = left_running()
    check("4. Make Chest alone still updates the hair and clothes after it (Q-13): its job starts",
          ok_c and left_c == ["Chest: hair & cloth"], (said_c, left_c))

    # ---- 5. while a bake runs ----
    jobs.begin(jobs.Job("Hair & cloth", (step for step in ())), undo=False, log=False)   # runs now, never ticks here
    greyed = [bpy.ops.kyoushvi.make_damped_track.poll(), bpy.ops.kyoushvi.make_hair_cloth.poll()]
    jobs._active = None
    check("5. while a bake runs, Physics and Damped Tracking are greyed out (no traceback from the bakes they call)",
          greyed == [False, False], greyed)
finally:
    jobs.start = real_start
    jobs._active = None

finish()
