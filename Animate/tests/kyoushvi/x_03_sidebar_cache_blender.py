# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-03: sidebar draw caches (ROADMAP-10 X-03; audit PERF-07, PERF-14).

Spec: docs/kyoushvi/specs/X-03.md.

Checks (synthetic 1800-frame spring rig, no game assets):
- C1: Full Animate sidebar redraw (default layout, Easing folded) <= 3.0 ms with 600 F-curves x 1800 keys.
- C2: Full Animate sidebar redraw (all 9 sections open, steady-state) <= 3.0 ms with 600 F-curves x 1800 keys.
- C3: Easing counts keys only while open (0 scans when folded), uses numpy, accurate counts/ranges and selected_segments.
- C4: animate_sections per-redraw memo keyed on (rig pointer, ky_made, action pointer, F-curve count); hits on repeat
      redraws and invalidates immediately when rig, ky_made, action, F-curve count, or panel settings change.
- C5: Nothing drawn changes: exact diff (labels, icons, operators, props, folds) cached vs uncached across states.
- C6: rig_panels skips scan when Panel subclass count is unchanged, tidies newly registered panels, and pauses its
      periodic timer during playback (PERF-14).

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/x_03_sidebar_cache_blender.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
WORK = Path(tempfile.mkdtemp(prefix="x03_sidebar_"))
os.environ.setdefault("ANIMATE_CONFIG_DIR", str(WORK / "config"))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, " - " + str(detail)[:400] if detail else ""), flush=True)


def reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=True, handle_error=reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import (  # noqa: E402
    ae_curve,
    animate_sections,
    bounce,
    character,
    magic,
    pose_library,
    results,
    rig_panels,
)
from tools.kyoushvi.qa import x_03_sidebar as qa  # noqa: E402

origin = Path(setup_wizard.__file__).resolve().parent
check("S0 the add-on under test is this checkout", origin == (ROOT / "setup_wizard").resolve(), origin)

scene = bpy.context.scene
view_layer = bpy.context.view_layer
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
scene.render.fps, scene.render.fps_base = 30, 1.0
scene.frame_start, scene.frame_end, scene.frame_current = 1, 1800, 1

# Build synthetic 1800-frame spring rig (600 F-curves x 1800 keys = 1,080,000 keys, all selected in Object Mode)
rig, fcurve_count = qa.build_synthetic_spring_rig(scene, view_layer, spring_bones=150, frames=1800, select_all_keys=True)
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
scene.ky_character = rig
scene.ky_tab = "BODY"
character.set_memo(True)

# ---------------------------------------------------------------- C1 & C2: 3 ms redraw budget (ROADMAP X-03, PERF-07)
# ROADMAP X-03 / PERF-07 literal acceptance threshold: 3.0 ms
BUDGET_MS = 3.0

default_res = qa.measure_redraw(bpy.context, runs=5, open_all=False, clear_ae_each=True)
check(
    "C1 full Animate sidebar redraw (default, Easing folded, 1800f spring) <= 3.0 ms (ROADMAP X-03, PERF-07)",
    default_res["median_ms"] <= BUDGET_MS,
    "median=%.3f ms (min=%.3f max=%.3f) %s" % (
        default_res["median_ms"], default_res["min_ms"], default_res["max_ms"],
        {k: round(v, 3) for k, v in default_res["per_panel_median_ms"].items() if v >= 0.1},
    ),
)

all_open_res = qa.measure_redraw(bpy.context, runs=5, open_all=True, clear_ae_each=False)
check(
    "C2 full Animate sidebar redraw (all 9 sections open, steady-state, 1800f spring) <= 3.0 ms (ROADMAP X-03, PERF-07)",
    all_open_res["median_ms"] <= BUDGET_MS,
    "median=%.3f ms (min=%.3f max=%.3f) %s" % (
        all_open_res["median_ms"], all_open_res["min_ms"], all_open_res["max_ms"],
        {k: round(v, 3) for k, v in all_open_res["per_panel_median_ms"].items() if v >= 0.1},
    ),
)

# ---------------------------------------------------------------- C3: Easing counts keys only while open, with numpy
# Fold Easing by running 2 header-only passes (simulating user folding the panel)
for _ in range(2):
    ae_curve.KYOUSHVI_PT_Easing.draw_header_preset(SimpleNamespace(layout=qa.RecordingLayout()), bpy.context)

ae_curve._summary_cache.clear()
calls = []
real_editable = ae_curve.editable_fcurves


def spy_editable(context):
    calls.append(1)
    return real_editable(context)


ae_curve.editable_fcurves = spy_editable
try:
    folded_header = qa.RecordingLayout()
    ae_curve.KYOUSHVI_PT_Easing.draw_header_preset(SimpleNamespace(layout=folded_header), bpy.context)
    folded_scans = len(calls)

    # Now open Easing: draw() runs -> counts with numpy
    open_body = qa.RecordingLayout()
    t0 = time.perf_counter()
    ae_curve.KYOUSHVI_PT_Easing.draw(SimpleNamespace(layout=open_body), bpy.context)
    open_cold_ms = (time.perf_counter() - t0) * 1000.0
    after_open_scans = len(calls)

    # Next redraw while Easing stays open: header + body share the warm cache (0 extra scans!)
    open_header = qa.RecordingLayout()
    open_body2 = qa.RecordingLayout()
    ae_curve.KYOUSHVI_PT_Easing.draw_header_preset(SimpleNamespace(layout=open_header), bpy.context)
    ae_curve.KYOUSHVI_PT_Easing.draw(SimpleNamespace(layout=open_body2), bpy.context)
    warm_scans = len(calls) - after_open_scans

    # Fold Easing again: 2 header-only passes, then clear cache and draw header -> 0 scans!
    ae_curve.KYOUSHVI_PT_Easing.draw_header_preset(SimpleNamespace(layout=qa.RecordingLayout()), bpy.context)
    ae_curve._summary_cache.clear()
    calls.clear()
    ae_curve.KYOUSHVI_PT_Easing.draw_header_preset(SimpleNamespace(layout=qa.RecordingLayout()), bpy.context)
    refolded_scans = len(calls)
finally:
    ae_curve.editable_fcurves = real_editable

expected_segs = fcurve_count * (1800 - 1)
expected_label = "%d segments · frames 1–1800" % expected_segs
expected_header_label = "%d segments" % expected_segs
check(
    "C3a Easing folded performs 0 keyframe scans (PERF-07)",
    folded_scans == 0 and refolded_scans == 0
    and not any("segment" in ev[1] for ev in folded_header.events if ev[0] == "label"),
    "folded_scans=%d refolded_scans=%d header=%s" % (folded_scans, refolded_scans, folded_header.events),
)
check(
    "C3b Easing open counts 1800f spring segments accurately and shares cache between header and body",
    after_open_scans == 1 and warm_scans == 0
    and any(ev[0] == "label" and ev[1] == expected_label for ev in open_body.events)
    and any(ev[0] == "label" and ev[1] == expected_header_label for ev in open_header.events),
    "open_cold=%.1f ms scans=%d warm=%d header=%s" % (open_cold_ms, after_open_scans, warm_scans, open_header.events),
)

# Check numpy selection_summary and selected_segments on tricky partial selections
cube = bpy.data.objects.new("EaseProbe", None)
scene.collection.objects.link(cube)
for frame, val in ((5, 0.0), (10, 1.0), (20, 2.0), (30, 3.0), (50, 4.0)):
    cube.location.x = val
    cube.keyframe_insert("location", index=0, frame=frame)
rig.select_set(False)
cube.select_set(True)
view_layer.objects.active = cube
fc_probe = ae_curve.editable_fcurves(bpy.context)[0]
for idx, pt in enumerate(fc_probe.keyframe_points):
    pt.select_control_point = idx in (0, 2, 3, 4)  # isolated key 0 + 2 segments (2-3, 3-4) -> frames 20..50
ae_curve._summary_cache.clear()
summary_probe = ae_curve.selection_summary(bpy.context)
segs_probe = ae_curve.selected_segments(bpy.context)
check(
    "C3c numpy selection_summary & selected_segments handle isolated and multi-segment selections accurately",
    summary_probe == (2, 20.0, 50.0) and [(c.data_path, i) for c, i in segs_probe] == [("location", 2), ("location", 3)],
    (summary_probe, [(c.data_path, i) for c, i in segs_probe]),
)
cube.select_set(False)
bpy.data.objects.remove(cube, do_unlink=True)
rig.select_set(True)
view_layer.objects.active = rig

# ---------------------------------------------------------------- C4: animate_sections memo & invalidation (PERF-07)
has_cache_api = all(hasattr(animate_sections, fn) for fn in ("invalidate_cache", "cache_stats", "reset_cache_stats",
                                                             "set_cache"))
check("C4a animate_sections exposes cache control and stats API", has_cache_api)
if has_cache_api:
    animate_sections.invalidate_cache()
    animate_sections.reset_cache_stats()
    qa.draw_one_pass(bpy.context, open_all=True)
    after_first = animate_sections.cache_stats()
    qa.draw_one_pass(bpy.context, open_all=True)
    after_second = animate_sections.cache_stats()
    second_hits = after_second["hits"] - after_first["hits"]
    second_misses = after_second["misses"] - after_first["misses"]
    check(
        "C4b repeated Animate sidebar redraw hits animate_sections memo with 0 new misses",
        second_hits >= 8 and second_misses == 0,
        "first=%s second=%s delta_hits=%d delta_misses=%d" % (after_first, after_second, second_hits, second_misses),
    )

    # Invalidation check 1: changing a scene setting immediately lights the Physics button (W-09: the method of the
    # result; the button keeps its text and gets the refresh icon, pressed in)
    scene.ky_spring_preset_hair = "SOFT"
    snap_changed, _, _ = qa.draw_one_pass(bpy.context, open_all=True)
    hair_ops = [ev for ev in snap_changed["KYOUSHVI_PT_AnimateHairCloth"]["body"] if ev[0] == "operator"]
    spring_btn = next((ev for ev in hair_ops if ev[1] == "kyoushvi.make_hair_cloth"), None)
    check(
        "C4c changing a panel setting misses cache and lights the Physics button immediately",
        spring_btn is not None and spring_btn[2] == "Physics"
        and (spring_btn[3], spring_btn[4], spring_btn[7]) == ("FILE_REFRESH", False, True),  # U-09: refresh, pressed
        spring_btn,
    )
    scene.ky_spring_preset_hair = "HAIR"

    # Invalidation check 2: changing ky_made immediately updates header status
    results.forget(rig, results.SPRING)
    snap_forgot, _, _ = qa.draw_one_pass(bpy.context, open_all=True)
    hair_preset_after = snap_forgot["KYOUSHVI_PT_AnimateHairCloth"]["preset"]
    check(
        "C4d changing ky_made invalidates memo and updates Hair & cloth header immediately",
        not any("Spring" in ev[1] for ev in hair_preset_after if ev[0] == "label"),
        hair_preset_after,
    )
    results.remember(rig, results.SPRING, {
        "HAIR": {"settings": {"preset": "HAIR", "collide": True}, "start": 1, "end": 1800},
        "CLOTHES": {"settings": {"preset": "CLOTHES", "collide": True}, "start": 1, "end": 1800},
    })

    # Invalidation check 3: changing action pointer or F-curve count misses the rig key
    before_misses = animate_sections.cache_stats()["misses"]
    bag = rig.animation_data.action.layers[0].strips[0].channelbag(rig.animation_data.action_slot)
    extra_fc = bag.fcurves.new("location", index=0)
    qa.draw_one_pass(bpy.context, open_all=True)
    after_fc_misses = animate_sections.cache_stats()["misses"]
    bag.fcurves.remove(extra_fc)
    check(
        "C4e adding an F-curve changes the cache key and misses the memo",
        after_fc_misses > before_misses,
        "before=%d after=%d" % (before_misses, after_fc_misses),
    )

    # Invalidation check 4: switching to a second rig misses and shows the second rig's state
    rig2 = bpy.data.objects.new("SecondHeroRig", bpy.data.armatures.new("SecondHeroRig"))
    scene.collection.objects.link(rig2)
    rig2["gacha_game"] = "WUTHERING_WAVES"
    rig2["gacha_character"] = "SecondHero"
    view_layer.objects.active = rig2
    bpy.ops.object.mode_set(mode="EDIT")
    rig2.data.edit_bones.new("root").tail = (0, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    view_layer.objects.active = rig
    scene.ky_character = rig2
    character.invalidate()
    snap_rig2, _, _ = qa.draw_one_pass(bpy.context, open_all=True)
    hair_preset_rig2 = snap_rig2["KYOUSHVI_PT_AnimateHairCloth"]["preset"]
    check(
        "C4f switching to another rig misses the memo and draws the second rig's empty Hair & cloth status",
        not any("Spring" in ev[1] for ev in hair_preset_rig2 if ev[0] == "label"),
        hair_preset_rig2,
    )
    scene.ky_character = rig
    bpy.data.objects.remove(rig2, do_unlink=True)
    character.invalidate()

    # Invalidation check 5: Dance Side (X) on torso pose bone misses cache and lights Update Dance
    scene.ky_motion_kind = "DANCE"
    bounce.ensure_axes(rig)
    bounce_track = rig.animation_data.nla_tracks.new()
    bounce_track.name = bounce.TRACK
    bounce_act = bpy.data.actions.new("X03TestBounce")
    bounce_track.strips.new("X03Bounce", 1, bounce_act)
    results.remember(rig, results.DANCE, {"settings": results.settings(scene, rig, results.DANCE), "start": 1, "end": 30})
    qa.draw_one_pass(bpy.context, open_all=True)
    axes_owner = bounce.axes_owner(rig)
    axes_owner["ky_dance_x"] = 1.5
    snap_dance_axis, _, _ = qa.draw_one_pass(bpy.context, open_all=True)
    motion_ops = [ev for ev in snap_dance_axis["KYOUSHVI_PT_AnimateMotion"]["body"] if ev[0] == "operator"]
    dance_btn = next((ev for ev in motion_ops if ev[1] == "kyoushvi.make_bounce"), None)
    check(
        "C4g changing Dance Side (X) on torso bone misses memo and lights Update Dance immediately",
        dance_btn is not None and dance_btn[2] == "Update Dance"
        and (dance_btn[3], dance_btn[4], dance_btn[7]) == ("FILE_REFRESH", False, True),  # U-09: refresh, pressed
        dance_btn,
    )
    axes_owner["ky_dance_x"] = 1.0
    rig.animation_data.nla_tracks.remove(bounce_track)
    bpy.data.actions.remove(bounce_act)
    results.forget(rig, results.DANCE)
    scene.ky_motion_kind = "WALK"

    # Invalidation check 6: transform-only depsgraph update (posing/scrubbing) keeps memo warm; geometry update clears
    animate_sections._on_depsgraph_update(scene, SimpleNamespace(updates=[]))  # sync object count
    qa.draw_one_pass(bpy.context, open_all=True)
    before_scrub = animate_sections.cache_stats()
    xform_only = SimpleNamespace(updates=[SimpleNamespace(id=rig, is_updated_transform=True,
                                                          is_updated_geometry=False)])
    animate_sections._on_depsgraph_update(scene, xform_only)
    qa.draw_one_pass(bpy.context, open_all=True)
    after_scrub = animate_sections.cache_stats()
    geom_upd = SimpleNamespace(updates=[SimpleNamespace(id=rig, is_updated_transform=False,
                                                        is_updated_geometry=True)])
    animate_sections._on_depsgraph_update(scene, geom_upd)
    qa.draw_one_pass(bpy.context, open_all=True)
    after_geom = animate_sections.cache_stats()
    check(
        "C4h transform-only depsgraph update keeps memo warm while geometry update invalidates it",
        (after_scrub["misses"] == before_scrub["misses"] and after_scrub["hits"] > before_scrub["hits"]
         and after_geom["misses"] > after_scrub["misses"]),
        "before=%s after_scrub=%s after_geom=%s" % (before_scrub, after_scrub, after_geom),
    )

# ---------------------------------------------------------------- C5: Nothing drawn changes (cached vs uncached diff)
if has_cache_api:
    all_match = True
    mismatches = []
    # Test multiple scene/rig states (Motion kinds, Magic record, library listing, changed settings)
    states = [
        ("walk_default", lambda: setattr(scene, "ky_motion_kind", "WALK")),
        ("dance_mode", lambda: setattr(scene, "ky_motion_kind", "DANCE")),
        ("idle_mode", lambda: setattr(scene, "ky_motion_kind", "IDLE")),
        ("magic_applied", lambda: rig.__setitem__(magic._RECORD, '{"start": 1, "end": 60, "parts": {}}')),
        ("spring_changed", lambda: setattr(scene, "ky_spring_preset_hair", "SOFT")),
        ("library_items", lambda: setattr(pose_library, "_listing", (
            [{"id": "p1", "name": "Stand", "category": "General", "kind": "pose", "thumbnail": "",
              "frames": 1, "fps": 30},
             {"id": "m1", "name": "Wave", "category": "General", "kind": "motion", "thumbnail": "",
              "frames": 30, "fps": 30}],
            [],
        ))),
    ]
    # Open Easing so both header and body of Easing are compared too
    ae_curve.KYOUSHVI_PT_Easing.draw(SimpleNamespace(layout=qa.RecordingLayout()), bpy.context)
    try:
        for state_name, mutate in states:
            mutate()
            animate_sections.set_cache(False)
            uncached_snap, _, _ = qa.draw_one_pass(
                bpy.context, open_all=True, open_folds={"ky_more_motion", "ky_more_alive", "ky_more_hair",
                                                        "ky_more_ragdoll", "ky_more_face", "ky_more_hands"},
            )
            animate_sections.set_cache(True)
            animate_sections.invalidate_cache()
            # Pass 1 populates cache, Pass 2 reads exclusively from cache
            qa.draw_one_pass(
                bpy.context, open_all=True, open_folds={"ky_more_motion", "ky_more_alive", "ky_more_hair",
                                                        "ky_more_ragdoll", "ky_more_face", "ky_more_hands"},
            )
            cached_snap, _, _ = qa.draw_one_pass(
                bpy.context, open_all=True, open_folds={"ky_more_motion", "ky_more_alive", "ky_more_hair",
                                                        "ky_more_ragdoll", "ky_more_face", "ky_more_hands"},
            )
            for pname in uncached_snap:
                if uncached_snap[pname] != cached_snap[pname]:
                    all_match = False
                    mismatches.append((state_name, pname))
    finally:
        animate_sections.set_cache(True)
        scene.ky_motion_kind = "WALK"
        scene.ky_spring_preset_hair = "HAIR"
        if magic._RECORD in rig:
            del rig[magic._RECORD]
        pose_library.refresh()
    check(
        "C5 cached draw output matches uncached draw output identically across all panels and states",
        all_match,
        mismatches[:5],
    )

# ---------------------------------------------------------------- C6: rig_panels skip-scan & playback pause (PERF-14)
rig_panels.tidy_rig_panels()
t0 = time.perf_counter()
for _ in range(20):
    res_unchanged = rig_panels.tidy_rig_panels()
unchanged_ms = (time.perf_counter() - t0) * 1000.0 / 20.0
# Verify _panel_classes was NOT walked when count is unchanged
walk_calls = []
real_panel_classes = rig_panels._panel_classes


def spy_panel_classes(base=bpy.types.Panel):
    walk_calls.append(1)
    return real_panel_classes(base)


rig_panels._panel_classes = spy_panel_classes
try:
    rig_panels.tidy_rig_panels()
    skipped_walk = len(walk_calls) == 0
finally:
    rig_panels._panel_classes = real_panel_classes

check(
    "C6a rig_panels.tidy_rig_panels() skips full panel walk when Panel subclass count is unchanged (PERF-14)",
    res_unchanged == 0 and skipped_walk and unchanged_ms < 0.2,
    "skipped_walk=%s avg=%.4f ms" % (skipped_walk, unchanged_ms),
)

# Register new rig panels and verify tidy_rig_panels() catches them automatically
TEST_RIG_ID = "x03test99"


class _TestRigLayers(bpy.types.Panel):
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Item"
    bl_label = "Rig Layers: X03"
    bl_idname = "VIEW3D_PT_rig_layers_" + TEST_RIG_ID

    def draw(self, _context):
        self.layout.prop(SimpleNamespace(is_solo=False), "is_solo", text="★")


class _TestRigProps(bpy.types.Panel):
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Item"
    bl_label = "Rig Properties: X03"
    bl_idname = "VIEW3D_PT_rig_ui_" + TEST_RIG_ID

    def draw(self, _context):
        self.layout.label(text="FK/IK")


bpy.utils.register_class(_TestRigLayers)
bpy.utils.register_class(_TestRigProps)
try:
    tidied_new = rig_panels.tidy_rig_panels()
    tidied_again = rig_panels.tidy_rig_panels()
    check(
        "C6b rig_panels detects newly registered rig panels and tidies them once",
        tidied_new >= 2 and tidied_again == 0 and getattr(_TestRigLayers, "_ky_tidied", False)
        and not _TestRigProps.poll(bpy.context),
        (tidied_new, tidied_again),
    )
    rig_panels.untidy_rig_panels()
    retidied = rig_panels.tidy_rig_panels()
    check("C6c untidy_rig_panels resets cached count so panels are tidied again", retidied >= 2, retidied)
finally:
    rig_panels.untidy_rig_panels()
    bpy.utils.unregister_class(_TestRigLayers)
    bpy.utils.unregister_class(_TestRigProps)

# Check playback timer pause (PERF-14 verify: no periodic Python timer during playback)
has_playback_hooks = hasattr(rig_panels, "_on_playback_start") and hasattr(rig_panels, "_on_playback_stop")
if has_playback_hooks:
    rig_panels._on_playback_start()
    paused = not bpy.app.timers.is_registered(rig_panels._tick)
    rig_panels._on_playback_stop()
    resumed = bpy.app.timers.is_registered(rig_panels._tick)
    slow_interval = rig_panels._EVERY >= 5.0
    check(
        "C6d rig_panels pauses periodic timer during playback and resumes slow safety-net timer after (PERF-14)",
        paused and resumed and slow_interval,
        "paused=%s resumed=%s every=%s" % (paused, resumed, rig_panels._EVERY),
    )
else:
    check("C6d rig_panels pauses periodic timer during playback (PERF-14)", False, "missing playback hooks")

failed = [name for name, ok in RESULTS if not ok]
print("X-03 %s: %d checks, %d failed" % ("FAILED" if failed else "PASSED", len(RESULTS), len(failed)), flush=True)
sys.exit(1 if failed else 0)
