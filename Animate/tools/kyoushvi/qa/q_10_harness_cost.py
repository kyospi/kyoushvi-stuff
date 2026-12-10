# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-10 / PERF-V2 cost on a real character (ROADMAP-10 Q-10: "simulation 8 ms/frame or less", Changli: 146 strand
bones, Both, Collide). Opens the harness file read-only (never saved), makes a 900-frame Casual forward walk at the
given fps (as tests/kyoushvi/s1_20_spring_one_pass_blender.py part C does) and runs the spring's frame loop through
sway_spring.spring_steps, which every Make Spring runs; nothing is written to the file.

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_10_harness_cost.py \\
        -- [--fps 30] [--frames 900] [--out cost.json]

measure(path, fps, frames) -> {"bones", "frames", "solver_ms_per_frame", "solver_ms_per_frame_steady",
"bake_ms_per_frame", "prepare_seconds"}.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[3]
for entry in (ROOT, ROOT / "tools" / "kyoushvi"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from qa import invariants  # noqa: E402

CHANGLI = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs")) / "WUTHERING_WAVES" / \
    "Changli_result.blend"


def measure(path=CHANGLI, fps=30, frames=900):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)   # read only: never saved
    invariants.enable_addon()
    from setup_wizard.kyoushvi import character, jobs, sway_spring, walk_generator
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = int(fps), 1.0
    rig = character.all_rigs(scene)[0]
    character.pick(bpy.context, rig)
    cycles = max(1, int(frames / fps / 0.8) + 1)
    walk_generator.make_walk(rig, 1, dict(walk_generator.STYLES["CASUAL"]), forward=True, cycles=cycles)
    scene.frame_start, scene.frame_end = 1, int(frames)
    scene.frame_set(1)
    parts = [sway_spring.Part(part, sway_spring.PRESETS[sway_spring.preset_for(scene, part)], 1, int(frames), True)
             for part in sway_spring.PARTS if sway_spring.chains(rig, part)]
    started = time.perf_counter()
    sim = jobs.run_sync(sway_spring.spring_steps(scene, rig, parts))
    seconds = time.perf_counter() - started
    return {"bones": len(sim.bones), "frames": len(sim.frames), "fps": fps,
            "solver_ms_per_frame": sim.ms_per_frame,
            "solver_ms_per_frame_steady": getattr(sim, "ms_per_frame_steady", sim.ms_per_frame),
            "bake_ms_per_frame": 1000.0 * seconds / max(len(sim.frames), 1), "prepare_seconds": sim.prepare_seconds}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="q_10_harness_cost")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--frames", type=int, default=900)
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)
    numbers = measure(CHANGLI, args.fps, args.frames)
    if args.out:
        Path(args.out).write_text(json.dumps(numbers, indent=1), encoding="utf-8")
    print("Q10 COST " + json.dumps(numbers, sort_keys=True))


if __name__ == "__main__":
    main()
