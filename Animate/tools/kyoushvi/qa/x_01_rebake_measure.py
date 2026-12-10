# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Measure X-01 partial causal re-bake before/after numbers on synthetic 900-frame rig and optional Changli.

Run headless via Blender:
    blender --background --factory-startup --python tools/kyoushvi/qa/x_01_rebake_measure.py -- [--root P] [--changli]
"""
import argparse
import os
import sys
import time
from pathlib import Path

import addon_utils
import bpy


def _parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[3]))
    parser.add_argument("--changli", action="store_true")
    return parser.parse_args(argv)


def _make_synthetic():
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.frame_start, scene.frame_end, scene.frame_current = 1, 900, 1
    rig = bpy.data.objects.new("Hero900", bpy.data.armatures.new("Hero900"))
    scene.collection.objects.link(rig)
    rig["gacha_game"], rig["gacha_character"] = "WUTHERING_WAVES", "Hero900"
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
    layout += [("hair.%d" % n, (0, 0.12, 1.65 - 0.14 * n), (0, 0.12, 1.51 - 0.14 * n),
                "head" if n == 0 else "hair.%d" % (n - 1)) for n in range(4)]
    layout += [("skirt.%d" % n, (0.12, 0.0, 0.95 - 0.14 * n), (0.12, 0.0, 0.81 - 0.14 * n),
                "torso" if n == 0 else "skirt.%d" % (n - 1)) for n in range(3)]
    for name, head_at, tail_at, parent in layout:
        bone = edit.new(name)
        bone.head, bone.tail = head_at, tail_at
        bone.parent = edit[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    hc, cc = rig.data.collections.new("Hair"), rig.data.collections.new("Clothes")
    for n in range(4):
        hc.assign(rig.data.bones["hair.%d" % n])
    for n in range(3):
        cc.assign(rig.data.bones["skirt.%d" % n])
    return scene, rig


def main():
    args = _parse_args()
    root = Path(args.root).resolve()
    sys.path.insert(0, str(root))
    addon_utils.enable("setup_wizard", default_set=True, handle_error=lambda e: (_ for _ in ()).throw(e))
    from setup_wizard.kyoushvi import character, results, secondary  # noqa: E402

    # 1. Synthetic 900f + 105f Make Walk
    scene, rig = _make_synthetic()
    character.pick(bpy.context, rig)
    scene.ky_motion_target = "BOTH"
    scene.ky_spring_collide = False
    scene.ky_spring_preset_hair = "CALM"
    scene.ky_spring_preset = "CLOTH"
    scene.ky_chest_bounce = True
    bpy.ops.kyoushvi.bake_spring()
    bpy.ops.kyoushvi.bake_chest()
    scene.frame_current = 300
    scene.ky_walk_style = "CASUAL"
    scene.ky_walk_mode = "FORWARD"
    scene.ky_walk_cycles = 3
    t0 = time.perf_counter()
    bpy.ops.kyoushvi.make_walk_cycle()
    t_walk = time.perf_counter() - t0
    walk = results.frame_range(rig, results.WALK)
    t1 = time.perf_counter()
    secondary.refresh_after_motion(bpy.context, rig, results.WALK, walk, True)
    t_rebake = time.perf_counter() - t1
    plan = secondary.plan_spring(scene, rig, walk)
    pieces, _st, _cl = secondary.plan_chest(scene, rig, walk, True)
    print("SYNTHETIC root=%s walk=%s make_walk=%.3fs rebake=%.3fs spring=%s chest=%s" % (
        root.name, walk, t_walk, t_rebake, [(p[0], p[3], p[4]) for p in plan.bake], pieces), flush=True)

    # 2. Optional Changli 900f + 105f Make Walk (read-only)
    changli = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs")) / "WUTHERING_WAVES" / \
        "Changli_result.blend"
    if args.changli and changli.exists():
        bpy.ops.wm.open_mainfile(filepath=str(changli), load_ui=False)
        ch_scene = bpy.context.scene
        ch_scene.render.fps, ch_scene.render.fps_base = 30, 1.0
        ch_scene.frame_start, ch_scene.frame_end, ch_scene.frame_current = 1, 900, 1
        ch_rig = character.all_rigs(ch_scene)[0]
        character.pick(bpy.context, ch_rig)
        ch_scene.ky_motion_target = "BOTH"
        ch_scene.ky_spring_collide = True
        ch_scene.ky_spring_preset_hair = "CALM"
        ch_scene.ky_spring_preset = "CLOTH"
        ch_scene.ky_chest_bounce = True
        bpy.ops.kyoushvi.bake_spring()
        bpy.ops.kyoushvi.bake_chest()
        ch_scene.frame_current = 200
        ch_scene.ky_walk_style = "CASUAL"
        ch_scene.ky_walk_mode = "FORWARD"
        ch_scene.ky_walk_cycles = 3
        t0 = time.perf_counter()
        bpy.ops.kyoushvi.make_walk_cycle()
        ch_walk_s = time.perf_counter() - t0
        ch_walk = results.frame_range(ch_rig, results.WALK)
        t1 = time.perf_counter()
        secondary.refresh_after_motion(bpy.context, ch_rig, results.WALK, ch_walk, True)
        ch_rebake_s = time.perf_counter() - t1
        ch_plan = secondary.plan_spring(ch_scene, ch_rig, ch_walk)
        ch_pieces, _st, _cl = secondary.plan_chest(ch_scene, ch_rig, ch_walk, True)
        print("CHANGLI root=%s walk=%s make_walk=%.2fs rebake=%.2fs spring=%s chest=%s" % (
            root.name, ch_walk, ch_walk_s, ch_rebake_s, [(p[0], p[3], p[4]) for p in ch_plan.bake], ch_pieces),
            flush=True)


if __name__ == "__main__":
    main()
