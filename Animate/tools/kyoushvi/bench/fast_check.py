# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-08 fast synthetic budget check for --tier fast (no window, no GPU, a few seconds).

Runs inside headless Blender 5.2 (imported by tests/kyoushvi/x_08_budgets_blender.py or executed
directly via `blender --background --factory-startup --python tools/kyoushvi/bench/fast_check.py`).
Measures the fast synthetic subset of ROADMAP-10 Phase 3 and STATUS.md Scorecard budgets, applies
optional seeded faults (`--fault sleep:50`, `--fault sleep-sidebar:10`, `--fault sleep-activity:5`,
`--fault budget:auto_switch_s`, etc.), and evaluates the combined X-08 budget + >20% regression gate.
"""
import glob
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.bench import budgets  # noqa: E402
from tools.kyoushvi.bench import common as bcommon  # noqa: E402
from tools.kyoushvi.bench import measure as bmeasure  # noqa: E402

ALL_PROBES = ("sidebar", "activity", "rig_panels", "shader_cache", "auto_switch", "setup_stall", "rebake")


def _build_synthetic_900_rig():
    """Build a synthetic 900-frame rig matching X-01 (walk controls, chest, hair & skirt chains)."""
    from setup_wizard.kyoushvi import character

    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 900, 1

    rig = bpy.data.objects.new("Hero900", bpy.data.armatures.new("Hero900"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Hero"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    edit = rig.data.edit_bones
    layout = [
        ("root", (0, 0, 0), (0, 0.3, 0), None),
        ("torso", (0, 0, 1.0), (0, 0.2, 1.0), "root"),
        ("chest", (0, 0, 1.2), (0, 0, 1.4), "torso"),
        ("head", (0, 0, 1.5), (0, 0, 1.7), "chest"),
        ("foot_ik.L", (0.1, 0.05, 0.1), (0.1, 0.25, 0.1), "root"),
        ("foot_ik.R", (-0.1, 0.05, 0.1), (-0.1, 0.25, 0.1), "root"),
        ("breast.L", (0.08, -0.10, 1.28), (0.08, -0.18, 1.25), "chest"),
        ("breast.R", (-0.08, -0.10, 1.28), (-0.08, -0.18, 1.25), "chest"),
    ]
    layout += [
        ("hair.%d" % n, (0, 0.12, 1.65 - 0.14 * n), (0, 0.12, 1.51 - 0.14 * n),
         "head" if n == 0 else "hair.%d" % (n - 1))
        for n in range(4)
    ]
    layout += [
        ("skirt.%d" % n, (0.12, 0.0, 0.95 - 0.14 * n), (0.12, 0.0, 0.81 - 0.14 * n),
         "torso" if n == 0 else "skirt.%d" % (n - 1))
        for n in range(3)
    ]
    for name, head_at, tail_at, parent in layout:
        bone = edit.new(name)
        bone.head, bone.tail = head_at, tail_at
        bone.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")

    hair_col = rig.data.collections.new("Hair")
    cloth_col = rig.data.collections.new("Clothes")
    for n in range(4):
        hair_col.assign(rig.data.bones["hair.%d" % n])
    for n in range(3):
        cloth_col.assign(rig.data.bones["skirt.%d" % n])

    character.pick(bpy.context, rig)
    scene.ky_motion_target = "BOTH"
    scene.ky_spring_collide = False
    scene.ky_spring_preset_hair = "CALM"
    scene.ky_spring_preset = "CLOTH"
    scene.ky_chest_bounce = True
    scene.ky_chest_bounce_strength = 1.0
    return scene, rig


def _probe_sidebar():
    """Measure X-03 Animate sidebar redraw (1800f synthetic spring, 600 F-curves, all 9 sections open)."""
    from setup_wizard.kyoushvi import character
    from tools.kyoushvi.qa import x_03_sidebar as qa

    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 1800, 1
    rig, _fcurves = qa.build_synthetic_spring_rig(scene, bpy.context.view_layer, spring_bones=150, frames=1800)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    scene.ky_character = rig
    scene.ky_tab = "ANIMATE"
    character.set_memo(True)
    try:
        sb_ms = bmeasure.measure_sidebar_draw_ms(bpy.context, runs=5, open_all=True, include_activity=False, warmup=2)
    finally:
        character.set_memo(None)
    return {"sidebar_draw_ms": sb_ms}


def _probe_activity():
    """Measure X-04 Activity panel redraw with 20 x 1K textures cached."""
    from setup_wizard.kyoushvi import vram

    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    mesh = bpy.data.meshes.new("VramProbe")
    mesh.from_pydata([(-0.5, 0, 0), (0.5, 0, 0), (0.5, 0, 1), (-0.5, 0, 1)], [], [(0, 1, 2, 3)])
    mat = bpy.data.materials.new("VramProbe_Mat")
    mat.use_nodes = True
    for idx in range(20):
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.new("X08_Probe_%02d" % idx, 1024, 1024, alpha=True)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("VramProbe", mesh)
    scene.collection.objects.link(obj)
    vram.estimate_scene(scene)
    act_ms = bmeasure.measure_activity_draw_ms(bpy.context, runs=7, warmup=2)
    return {"activity_draw_ms": act_ms}


def _probe_rig_panels():
    """Measure X-03 PERF-14 rig_panels.tidy_rig_panels() skip-scan time when Panel count is unchanged."""
    from setup_wizard.kyoushvi import rig_panels

    rig_panels.tidy_rig_panels()
    samples = []
    for _ in range(15):
        t0 = time.perf_counter()
        rig_panels.tidy_rig_panels()
        samples.append((time.perf_counter() - t0) * 1000.0)
    return {"rig_panels_no_change_ms": round(statistics.median(samples), 4)}


def _probe_shader_cache():
    """Measure X-03b disk glob/listdir calls across 20 cached shader redraws."""
    from setup_wizard.kyoushvi import shader_choice

    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    rig = bpy.data.objects.new("ShaderProbeRig", bpy.data.armatures.new("ShaderProbeRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "Probe"

    with tempfile.TemporaryDirectory(prefix="x08_shader_") as tmp:
        shader_dir = Path(tmp) / "Shaders"
        shader_dir.mkdir(parents=True)
        (shader_dir / "WuWa_Jonn_v1.4.blend").write_bytes(b"")
        char_dir = Path(tmp) / "Char"
        char_dir.mkdir(parents=True)
        scene.ky_character_path = str(char_dir)
        scene.ky_shader_wuwa = "JONN"
        shader_choice.invalidate_cache()
        # Cold lookup warms cache
        shader_choice.find_jonn(scene)

        counts = {"calls": 0}
        real_glob = glob.glob
        real_listdir = os.listdir

        def _counted_glob(*args, **kwargs):
            counts["calls"] += 1
            return real_glob(*args, **kwargs)

        def _counted_listdir(*args, **kwargs):
            counts["calls"] += 1
            return real_listdir(*args, **kwargs)

        glob.glob = _counted_glob
        os.listdir = _counted_listdir
        try:
            for _ in range(20):
                shader_choice.card_lines(scene, rig)
                shader_choice.find_jonn(scene)
        finally:
            glob.glob = real_glob
            os.listdir = real_listdir
    return {"shader_redraw_globs": counts["calls"]}


def _probe_auto_switch():
    """Measure X-02 Auto mode play->Fast & stop->Full max switch time in headless Blender."""
    from setup_wizard.kyoushvi import performance_mode as pm
    from setup_wizard.kyoushvi import performance_mode_ui as pm_ui

    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    rig = bpy.data.objects.new("AutoProbeRig", bpy.data.armatures.new("AutoProbeRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "AutoProbe"
    mesh = bpy.data.meshes.new("AutoProbeBody")
    mesh.from_pydata([(-0.2, 0, 0), (0.2, 0, 0), (0.2, 0, 1), (-0.2, 0, 1)], [], [(0, 1, 2, 3)])
    body = bpy.data.objects.new("AutoProbeBody", mesh)
    body.parent = rig
    scene.collection.objects.link(body)

    play_pre = [h for h in bpy.app.handlers.animation_playback_pre if getattr(h, "__module__", "") == pm_ui.__name__]
    play_post = [h for h in bpy.app.handlers.animation_playback_post if getattr(h, "__module__", "") == pm_ui.__name__]

    scene.ky_perf_auto = True
    try:
        t0 = time.perf_counter()
        for h in play_pre:
            h(scene, None)
        dt_play = time.perf_counter() - t0
        fast_ok = pm.is_enabled(scene)

        t1 = time.perf_counter()
        for h in play_post:
            h(scene, None)
        dt_stop = time.perf_counter() - t1
        full_ok = not pm.is_enabled(scene)
    finally:
        scene.ky_perf_auto = False
        if pm.is_enabled(scene):
            pm_ui.switch(scene, False)

    extra_s = float(bmeasure._EXTRA_SLEEP_MS.get("auto", 0.0)) / 1000.0
    if not (fast_ok and full_ok):
        # Force a clear budget violation if Auto handlers did not actually toggle Fast preview
        return {"auto_switch_s": 99.0}
    return {"auto_switch_s": round(max(dt_play, dt_stop) + extra_s, 4)}


def _probe_setup_stall():
    """Measure X-07 non-XIYAG after_setup_rigs main-thread stall."""
    from setup_wizard.kyoushvi import shader_choice

    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    rig = bpy.data.objects.new("StallProbeRig", bpy.data.armatures.new("StallProbeRig"))
    scene.collection.objects.link(rig)
    rig["gacha_game"] = "WUTHERING_WAVES"
    rig["gacha_character"] = "StallProbe"
    scene.ky_shader_wuwa = "BUILT_IN"

    t0 = time.perf_counter()
    shader_choice.after_setup_rigs(bpy.context, scene, [rig])
    stall_s = time.perf_counter() - t0
    extra_s = float(bmeasure._EXTRA_SLEEP_MS.get("setup", 0.0)) / 1000.0
    return {"setup_non_xiyag_stall_s": round(stall_s + extra_s, 4)}


def _measure_rebake_on_rig(scene, rig, secondary, *, faults=()):
    """Setup 1..900 baseline cleanly, then install faults and time Make Walk + X-01 partial causal re-bake."""
    # Seed gentle torso motion outside the walk so outer keys are non-trivial, matching X-01.
    torso = rig.pose.bones["torso"]
    for f, x in ((1, 0.0), (40, 0.15), (80, -0.12), (120, 0.0), (700, 0.0), (760, 0.18), (820, -0.14), (860, 0.0)):
        torso.location = (x, 0.0, 0.0)
        torso.keyframe_insert("location", frame=f)

    bpy.ops.kyoushvi.bake_spring()
    bpy.ops.kyoushvi.bake_chest()

    rebake_box = {"s": 0.0}
    orig_refresh = secondary.refresh_after_motion

    def _timed_refresh(*args, **kwargs):
        t_r = time.perf_counter()
        try:
            return orig_refresh(*args, **kwargs)
        finally:
            rebake_box["s"] += time.perf_counter() - t_r

    restorers = bmeasure.apply_faults(faults) if faults else []
    secondary.refresh_after_motion = _timed_refresh
    try:
        scene.frame_current = 300
        scene.ky_walk_style = "CASUAL"
        scene.ky_walk_mode = "FORWARD"
        scene.ky_walk_cycles = 3
        t0 = time.perf_counter()
        res = bpy.ops.kyoushvi.make_walk_cycle()
        total_s = time.perf_counter() - t0
    finally:
        secondary.refresh_after_motion = orig_refresh
        for restore in reversed(restorers):
            restore()

    if res != {"FINISHED"}:
        return {"make_walk_s": 999.0, "auto_rebake_s": 999.0}
    rebake_s = rebake_box["s"] if rebake_box["s"] > 0.0 else total_s
    walk_s = max(0.0, total_s - rebake_box["s"])
    return {
        "make_walk_s": round(walk_s, 4),
        "auto_rebake_s": round(rebake_s, 4),
    }


def run_fast_budgets(*, faults=(), only=None, baseline_rows=(), rel_threshold=bcommon.DEFAULT_REGRESSION_PCT):
    """Run the fast synthetic budget subset in headless Blender and return measurements + X-08 gate verdict."""
    parsed_faults = bcommon.parse_faults(faults)
    fault_str = bcommon.format_faults(parsed_faults)
    selected = tuple(only) if only else ALL_PROBES

    started = time.perf_counter()
    row = {
        "character": "Hero",
        "game": "SYNTHETIC",
        "frames": 900,
        "fault": fault_str,
    }

    sleep_faults = [f for f in parsed_faults if f[0] != "budget"]
    non_rebake_probes = [p for p in selected if p != "rebake"]
    probe_fns = {
        "sidebar": _probe_sidebar,
        "activity": _probe_activity,
        "rig_panels": _probe_rig_panels,
        "shader_cache": _probe_shader_cache,
        "auto_switch": _probe_auto_switch,
        "setup_stall": _probe_setup_stall,
    }

    if non_rebake_probes:
        restorers = bmeasure.apply_faults(sleep_faults) if sleep_faults else []
        try:
            for name in non_rebake_probes:
                fn = probe_fns.get(name)
                if fn is None:
                    raise ValueError("unknown fast budget probe %r (known: %s)" % (name, ", ".join(ALL_PROBES)))
                row.update(fn())
        finally:
            for restore in reversed(restorers):
                restore()

    if "rebake" in selected:
        from setup_wizard.kyoushvi import secondary

        scene, rig = _build_synthetic_900_rig()
        row.update(
            _measure_rebake_on_rig(
                scene, rig, secondary,
                faults=sleep_faults,
            )
        )

    row = budgets.apply_budget_faults(row, parsed_faults)
    verdict = budgets.check_gate([row], baseline_rows=baseline_rows, tier="fast", rel_threshold=rel_threshold)
    elapsed_s = round(time.perf_counter() - started, 3)
    return {
        "row": row,
        "verdict": verdict,
        "elapsed_s": elapsed_s,
        "fault": fault_str,
    }


def _main(argv):
    import addon_utils

    def _reraise(error):
        raise error

    addon_utils.enable("setup_wizard", default_set=True, handle_error=_reraise)

    args = argv[argv.index("--") + 1:] if "--" in argv else []
    faults = []
    only = []
    baseline_csv = None
    json_out = None
    rel_threshold = bcommon.DEFAULT_REGRESSION_PCT
    i = 0
    while i < len(args):
        tok = args[i]
        if tok == "--fault" and i + 1 < len(args):
            faults.append(args[i + 1])
            i += 2
        elif tok == "--only" and i + 1 < len(args):
            only.extend(x.strip() for x in args[i + 1].split(",") if x.strip())
            i += 2
        elif tok == "--baseline-csv" and i + 1 < len(args):
            baseline_csv = args[i + 1]
            i += 2
        elif tok == "--json" and i + 1 < len(args):
            json_out = args[i + 1]
            i += 2
        elif tok == "--regression-pct" and i + 1 < len(args):
            rel_threshold = float(args[i + 1])
            i += 2
        else:
            i += 1

    baseline_rows = bcommon.read_csv_rows(baseline_csv) if baseline_csv else []
    out = run_fast_budgets(
        faults=faults,
        only=only or None,
        baseline_rows=baseline_rows,
        rel_threshold=rel_threshold,
    )
    verdict = out["verdict"]
    for item in verdict["budget_checks"]:
        print("%s X-08 budget %s - %s" % ("PASS" if item["ok"] else "FAIL", item["budget_id"], item["detail"]),
              flush=True)
    for reg in verdict["regressions"]:
        print("FAIL P0-08 regression %s %df vs %s: %s" % (
            reg["character"], reg["frames"], reg.get("prev_commit", "prev"), reg["detail"]), flush=True)
    if json_out:
        Path(json_out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(
        "X-08 fast check: %s (%d budgets, %d failed, %d regressions, %.2fs)" % (
            "GREEN" if verdict["ok"] else "RED",
            len(verdict["budget_checks"]),
            len(verdict["budget_failures"]),
            len(verdict["regressions"]),
            out["elapsed_s"],
        ),
        flush=True,
    )
    sys.exit(0 if verdict["ok"] else 1)


if __name__ == "__main__":
    _main(sys.argv)
