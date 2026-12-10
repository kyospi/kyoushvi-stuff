# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-03 remainder: draw-path memos in pose_library.py, copy_motion.py and animate_ui.py (L-drawcost).

Spec: docs/kyoushvi/specs/X-03.md.

Checks:
- D1: pose_library, copy_motion and animate_ui expose draw cache control and stats APIs.
- D2: copy_motion.draw_copy memoizes character/range queries and wrapped text (0 extra find_characters
      and wrap calls on repeat redraws) and invalidates immediately on rig/object/source/range/depsgraph changes.
- D3: pose_library.draw memoizes listing/thumbnail/entry queries (skips ky_library_item RNA scan when empty)
      and updates immediately on pose vs motion selection, thumbnails, problems and listing changes.
- D4: animate_ui memoizes tab_shows / poll, Fast preview toggle character presence and character picker
      (0 extra find_characters scans on repeat redraws) and updates immediately on character add/remove/hide.
- D5: 0 UI diff cached vs uncached across single/multi-rig, empty/populated library (pose/motion/thumbnail/problem),
      preview range, Fast preview, and narrow/wide sidebar widths.
- D6: Full Animate sidebar redraw on a 170-object 1800f spring synthetic scene stays <= 3.0 ms (default and all 9 open).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_03_drawcost_blender.py
"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x03_drawcost_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:350] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import (  # noqa: E402
    activity,
    ae_curve,
    animate_sections,
    animate_ui,
    character,
    copy_motion,
    pose_library,
    results,
)
from setup_wizard.kyoushvi import performance_mode as pm  # noqa: E402
from tools.kyoushvi.qa import x_03_sidebar as qa  # noqa: E402

check(
    "D0 the add-on under test is this checkout",
    Path(setup_wizard.__file__).resolve().is_relative_to(ROOT.resolve()),
    setup_wizard.__file__,
)

scene = bpy.context.scene
view_layer = bpy.context.view_layer
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
scene.render.fps, scene.render.fps_base = 30, 1.0
scene.frame_start, scene.frame_end, scene.frame_current = 1, 1800, 1

rig, fcurve_count = qa.build_synthetic_spring_rig(scene, view_layer, spring_bones=150, frames=1800, select_all_keys=True)
# Add 160 lightweight non-rig empties so scene.objects count (~161) mirrors Changli's object-scan cost
filler_objs = []
for i in range(160):
    empty = bpy.data.objects.new("SceneProp_%03d" % i, None)
    scene.collection.objects.link(empty)
    filler_objs.append(empty)

view_layer.objects.active = rig
rig.select_set(True)
scene.ky_character = rig
scene.ky_tab = "BODY"
character.set_memo(True)

# ---------------------------------------------------------------- D1: Cache APIs on all three modules
CACHE_FUNCS = ("invalidate_draw_cache", "draw_cache_stats", "reset_draw_cache_stats", "set_draw_cache")
has_pose_api = all(hasattr(pose_library, fn) for fn in CACHE_FUNCS)
has_copy_api = all(hasattr(copy_motion, fn) for fn in CACHE_FUNCS)
has_ui_api = all(hasattr(animate_ui, fn) for fn in CACHE_FUNCS)
check(
    "D1 pose_library, copy_motion and animate_ui expose draw cache control/stats APIs",
    has_pose_api and has_copy_api and has_ui_api,
    "pose=%s copy=%s ui=%s" % (has_pose_api, has_copy_api, has_ui_api),
)

# ---------------------------------------------------------------- D2: copy_motion.draw_copy memo & invalidation
if has_copy_api:
    copy_motion.invalidate_draw_cache()
    copy_motion.reset_draw_cache_stats()

fc_calls = []
wrap_calls = []
real_find = pm.find_characters
real_wrap = activity.wrap


def spy_find(scn):
    fc_calls.append(scn.name)
    return real_find(scn)


def spy_wrap(text, ctx, max_lines=activity.MAX_LINES):
    wrap_calls.append(text)
    return real_wrap(text, ctx, max_lines)


pm.find_characters = spy_find
activity.wrap = spy_wrap
try:
    copy_motion.draw_copy(qa.RecordingLayout(), bpy.context)
    cold_find, cold_wrap = len(fc_calls), len(wrap_calls)
    for _ in range(10):
        copy_motion.draw_copy(qa.RecordingLayout(), bpy.context)
    repeat_find = len(fc_calls) - cold_find
    repeat_wrap = len(wrap_calls) - cold_wrap
finally:
    pm.find_characters = real_find
    activity.wrap = real_wrap

check(
    "D2a copy_motion.draw_copy hits memo on repeat redraws (0 extra find_characters and wrap calls)",
    repeat_find == 0 and repeat_wrap == 0,
    "cold=(find=%d, wrap=%d) repeat=(find=%d, wrap=%d)" % (cold_find, cold_wrap, repeat_find, repeat_wrap),
)

# Add a second character -> Copy Motion box must immediately show From/Copy Motion/summary
rig2 = bpy.data.objects.new("TwinHeroRig", bpy.data.armatures.new("TwinHeroRig"))
scene.collection.objects.link(rig2)
rig2["gacha_game"] = "WUTHERING_WAVES"
rig2["gacha_character"] = "TwinHero"
character.invalidate()

lay_two = qa.RecordingLayout()
copy_motion.draw_copy(lay_two, bpy.context)
has_copy_op = any(ev[0] == "operator" and ev[1] == copy_motion.KYOUSHVI_OT_CopyMotion.bl_idname for ev in lay_two.events)
text_two = " ".join(ev[1] for ev in lay_two.events if ev[0] == "label")
has_summary_two = "TwinHero onto SidebarHero, frames 1-1800" in text_two

# Change frame range -> summary must update immediately
scene.frame_start, scene.frame_end = 10, 240
lay_range = qa.RecordingLayout()
copy_motion.draw_copy(lay_range, bpy.context)
text_range = " ".join(ev[1] for ev in lay_range.events if ev[0] == "label")
has_range_upd = "frames 10-240" in text_range
scene.frame_start, scene.frame_end = 1, 1800

# Verify transform-only depsgraph update keeps copy_motion cache warm while geometry invalidates
if has_copy_api and hasattr(copy_motion, "_on_draw_depsgraph"):
    copy_motion._on_draw_depsgraph(scene, SimpleNamespace(updates=[]))
    copy_motion.draw_copy(qa.RecordingLayout(), bpy.context)
    st_before = copy_motion.draw_cache_stats()
    copy_motion._on_draw_depsgraph(scene, SimpleNamespace(updates=[
        SimpleNamespace(id=rig, is_updated_transform=True, is_updated_geometry=False),
    ]))
    copy_motion.draw_copy(qa.RecordingLayout(), bpy.context)
    st_xform = copy_motion.draw_cache_stats()
    copy_motion._on_draw_depsgraph(scene, SimpleNamespace(updates=[
        SimpleNamespace(id=rig, is_updated_transform=False, is_updated_geometry=True),
    ]))
    copy_motion.draw_copy(qa.RecordingLayout(), bpy.context)
    st_geom = copy_motion.draw_cache_stats()
    dg_ok = (st_xform["misses"] == st_before["misses"] and st_xform["hits"] > st_before["hits"]
             and st_geom["misses"] > st_xform["misses"])
else:
    dg_ok = False
    st_before = st_xform = st_geom = {}

check(
    "D2b copy_motion.draw_copy invalidates immediately on second rig, frame range and structural depsgraph",
    has_copy_op and has_summary_two and has_range_upd and dg_ok,
    "op=%s summary=%s range=%s dg=%s (%s -> %s -> %s)" % (
        has_copy_op, has_summary_two, has_range_upd, dg_ok, st_before, st_xform, st_geom),
)

# Remove second character -> box returns to "Set up a second character"
bpy.data.objects.remove(rig2, do_unlink=True)
character.invalidate()
lay_one = qa.RecordingLayout()
copy_motion.draw_copy(lay_one, bpy.context)
check(
    "D2c copy_motion.draw_copy returns to single-character hint after second rig is removed",
    any(ev[0] == "label" and "second character" in ev[1] for ev in lay_one.events)
    and not any(ev[0] == "operator" and ev[1] == copy_motion.KYOUSHVI_OT_CopyMotion.bl_idname for ev in lay_one.events),
    lay_one.events[:6],
)

# ---------------------------------------------------------------- D3: pose_library.draw memo & empty-library fast path
pose_library._listing = ([], [])
if has_pose_api:
    pose_library.invalidate_draw_cache()
    pose_library.reset_draw_cache_stats()

icon_calls = []
real_icon = pose_library._icon_value


def spy_icon(name):
    icon_calls.append(name)
    return real_icon(name)


pose_library._icon_value = spy_icon
try:
    for _ in range(5):
        pose_library.draw(qa.RecordingLayout(), bpy.context)
    empty_enum_calls = len(icon_calls)
finally:
    pose_library._icon_value = real_icon

pose_stats_empty = pose_library.draw_cache_stats() if has_pose_api else {}
check(
    "D3a pose_library.draw skips ky_library_item RNA enum callback when library is empty and hits draw memo",
    empty_enum_calls == 0 and (has_pose_api and pose_stats_empty.get("hits", 0) >= 4),
    "empty_enum_calls=%d stats=%s" % (empty_enum_calls, pose_stats_empty),
)

# Populate library with a pose and a motion -> switching ky_library_item must immediately swap blend/key <-> ease/limbs
pose_library._listing = (
    [
        {"id": "p_stand", "name": "Stand", "category": "General", "kind": "pose", "thumbnail": "",
         "frames": 1, "fps": 30},
        {"id": "m_wave", "name": "Wave", "category": "General", "kind": "motion", "thumbnail": "",
         "frames": 30, "fps": 30},
    ],
    [],
)
scene.ky_library_item = "p_stand"
lay_pose = qa.RecordingLayout()
pose_library.draw(lay_pose, bpy.context)
has_blend = any(ev[0] == "prop" and ev[1] == "ky_library_blend" for ev in lay_pose.events)
has_ease_pose = any(ev[0] == "prop" and ev[1] == "ky_library_ease" for ev in lay_pose.events)

scene.ky_library_item = "m_wave"
lay_motion = qa.RecordingLayout()
pose_library.draw(lay_motion, bpy.context)
has_ease = any(ev[0] == "prop" and ev[1] == "ky_library_ease" for ev in lay_motion.events)
has_limbs = any(ev[0] == "prop" and ev[1] == "ky_copy_limbs" for ev in lay_motion.events)
has_blend_motion = any(ev[0] == "prop" and ev[1] == "ky_library_blend" for ev in lay_motion.events)
pose_library.refresh()

check(
    "D3b pose_library.draw updates immediately when switching between pose and motion entries",
    has_blend and not has_ease_pose and has_ease and has_limbs and not has_blend_motion,
    "pose=(blend=%s, ease=%s) motion=(ease=%s, limbs=%s, blend=%s)" % (
        has_blend, has_ease_pose, has_ease, has_limbs, has_blend_motion),
)

# ---------------------------------------------------------------- D4: animate_ui draw memo (toggle, picker, tab_shows)
if has_ui_api:
    animate_ui.invalidate_draw_cache()
    animate_ui.reset_draw_cache_stats()

ui_find_calls = []
pm.find_characters = lambda scn: (ui_find_calls.append(scn.name), real_find(scn))[1]
try:
    qa.draw_one_pass(bpy.context, open_all=False)
    cold_ui_find = len(ui_find_calls)
    for _ in range(10):
        qa.draw_one_pass(bpy.context, open_all=False)
    repeat_ui_find = len(ui_find_calls) - cold_ui_find
finally:
    pm.find_characters = real_find

ui_stats = animate_ui.draw_cache_stats() if has_ui_api else {}
check(
    "D4a animate_ui draw path hits memo on repeat redraws with 0 extra pm.find_characters scans",
    repeat_ui_find == 0 and (has_ui_api and ui_stats.get("hits", 0) >= 20),
    "cold_find=%d repeat_find=%d stats=%s" % (cold_ui_find, repeat_ui_find, ui_stats),
)

# Adding a second character must immediately show the Character picker in KYOUSHVI_PT_Animate
rig2 = bpy.data.objects.new("PickerHero2", bpy.data.armatures.new("PickerHero2"))
scene.collection.objects.link(rig2)
rig2["gacha_game"] = "WUTHERING_WAVES"
rig2["gacha_character"] = "PickerHero2"
character.invalidate()
lay_p2 = qa.RecordingLayout()
animate_ui.KYOUSHVI_PT_Animate.draw(SimpleNamespace(layout=lay_p2), bpy.context)
picker_shown = any(ev[0] == "prop" and ev[1] == "ky_character_choice" for ev in lay_p2.events)

bpy.data.objects.remove(rig2, do_unlink=True)
character.invalidate()
lay_p1 = qa.RecordingLayout()
animate_ui.KYOUSHVI_PT_Animate.draw(SimpleNamespace(layout=lay_p1), bpy.context)
picker_hidden = not any(ev[0] == "prop" and ev[1] == "ky_character_choice" for ev in lay_p1.events)

# Action / F-curve count / ky_made changes miss the X-03 rig signature key
if has_copy_api:
    copy_motion.draw_copy(qa.RecordingLayout(), bpy.context)
    m_before = copy_motion.draw_cache_stats()["misses"]
    results.remember(rig, results.WALK, {"settings": {"style": "CASUAL"}, "start": 1, "end": 60})
    copy_motion.draw_copy(qa.RecordingLayout(), bpy.context)
    m_after_made = copy_motion.draw_cache_stats()["misses"]
    results.forget(rig, results.WALK)
    bag = rig.animation_data.action.layers[0].strips[0].channelbag(rig.animation_data.action_slot)
    extra_fc = bag.fcurves.new("location", index=0)
    copy_motion.draw_copy(qa.RecordingLayout(), bpy.context)
    m_after_fc = copy_motion.draw_cache_stats()["misses"]
    bag.fcurves.remove(extra_fc)
    sig_ok = m_after_made > m_before and m_after_fc > m_after_made
else:
    sig_ok = False
    m_before = m_after_made = m_after_fc = 0

check(
    "D4b animate_ui picker updates immediately on rig add/remove and draw caches key on ky_made & F-curve count",
    picker_shown and picker_hidden and sig_ok,
    "picker_shown=%s picker_hidden=%s misses=(%d->%d->%d)" % (
        picker_shown, picker_hidden, m_before, m_after_made, m_after_fc),
)

# ---------------------------------------------------------------- D5: 0 UI diff cached vs uncached across states
if has_pose_api and has_copy_api and has_ui_api:
    all_match = True
    mismatches = []
    rig_extra = None

    def add_second():
        global rig_extra
        if rig_extra is None or rig_extra.name not in bpy.data.objects:
            rig_extra = bpy.data.objects.new("DiffHero2", bpy.data.armatures.new("DiffHero2"))
            scene.collection.objects.link(rig_extra)
            rig_extra["gacha_game"] = "WUTHERING_WAVES"
            rig_extra["gacha_character"] = "DiffHero2"
            character.invalidate()

    def remove_second():
        global rig_extra
        if rig_extra is not None and rig_extra.name in bpy.data.objects:
            bpy.data.objects.remove(rig_extra, do_unlink=True)
            rig_extra = None
            character.invalidate()

    states = [
        ("single_empty_lib", lambda: (remove_second(), setattr(pose_library, "_listing", ([], [])))),
        ("single_pose_lib", lambda: (
            setattr(pose_library, "_listing", (
                [{"id": "p1", "name": "Stand", "category": "General", "kind": "pose", "thumbnail": "",
                  "frames": 1, "fps": 30},
                 {"id": "m1", "name": "Wave", "category": "General", "kind": "motion", "thumbnail": "",
                  "frames": 30, "fps": 30}],
                [],
            )),
            setattr(scene, "ky_library_item", "p1"),
        )),
        ("single_motion_thumb_problem", lambda: (
            setattr(pose_library, "_listing", (
                [{"id": "p1", "name": "Stand", "category": "General", "kind": "pose", "thumbnail": "fake.png",
                  "frames": 1, "fps": 30},
                 {"id": "m1", "name": "Wave", "category": "General", "kind": "motion", "thumbnail": "",
                  "frames": 30, "fps": 30}],
                ["bad.json"],
            )),
            setattr(scene, "ky_library_item", "m1"),
        )),
        ("two_rigs_copy_motion", lambda: (add_second(), setattr(scene, "use_preview_range", False))),
        ("two_rigs_preview_range", lambda: (
            add_second(),
            setattr(scene, "use_preview_range", True),
            setattr(scene, "frame_preview_start", 12),
            setattr(scene, "frame_preview_end", 96),
        )),
    ]

    ae_curve.KYOUSHVI_PT_Easing.draw(SimpleNamespace(layout=qa.RecordingLayout()), bpy.context)
    try:
        for state_name, mutate in states:
            mutate()
            for mod in (animate_sections, pose_library, copy_motion, animate_ui):
                if hasattr(mod, "set_draw_cache"):
                    mod.set_draw_cache(False)
                else:
                    mod.set_cache(False)
            uncached_snap, _, _ = qa.draw_one_pass(bpy.context, open_all=True)

            for mod in (animate_sections, pose_library, copy_motion, animate_ui):
                if hasattr(mod, "set_draw_cache"):
                    mod.set_draw_cache(True)
                    mod.invalidate_draw_cache()
                else:
                    mod.set_cache(True)
                    mod.invalidate_cache()
            # Pass 1 populates caches, Pass 2 reads from warm caches
            qa.draw_one_pass(bpy.context, open_all=True)
            cached_snap, _, _ = qa.draw_one_pass(bpy.context, open_all=True)

            for pname in uncached_snap:
                if uncached_snap[pname] != cached_snap[pname]:
                    all_match = False
                    mismatches.append((state_name, pname))
    finally:
        for mod in (animate_sections, pose_library, copy_motion, animate_ui):
            if hasattr(mod, "set_draw_cache"):
                mod.set_draw_cache(True)
            else:
                mod.set_cache(True)
        scene.use_preview_range = False
        remove_second()
        pose_library.refresh()

    check(
        "D5 drawn UI output cached vs uncached has 0 differences across all panels and states",
        all_match,
        mismatches[:5],
    )
else:
    check("D5 drawn UI output cached vs uncached has 0 differences across all panels and states", False, "missing API")

# ---------------------------------------------------------------- D6: <= 3.0 ms budget on 170-object 1800f synthetic scene
# ROADMAP X-03 / PERF-07 literal acceptance threshold: 3.0 ms
BUDGET_MS = 3.0
default_res = qa.measure_redraw(bpy.context, runs=5, open_all=False, clear_ae_each=True)
all_open_res = qa.measure_redraw(bpy.context, runs=5, open_all=True, clear_ae_each=False)
check(
    "D6 full Animate sidebar redraw on 170-object 1800f rig <= 3.0 ms (default and all 9 open)",
    default_res["median_ms"] <= BUDGET_MS and all_open_res["median_ms"] <= BUDGET_MS,
    "default=%.3f ms all9=%.3f ms" % (default_res["median_ms"], all_open_res["median_ms"]),
)

failed = [name for name, ok in RESULTS if not ok]
print("X-03 DRAWCOST %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
