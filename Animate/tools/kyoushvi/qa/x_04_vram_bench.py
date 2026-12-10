# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-04 RTX 3050 VRAM & Laptop-safe render benchmark on read-only harness characters (PERF-10, SETUP-14).

Acquires the shared GPU lock (E:/Keshii/Dev/wt/.gpu.lock) before touching the GPU or nvidia-smi,
measures per-character texture VRAM estimate vs nvidia-smi delta, 9:16 render s/frame (default vs
Laptop safe), and a 9:16 + 4:5 batch peak VRAM check (target < 3.2 GB). Never saves harness .blend files.

    blender --background --factory-startup --python tools/kyoushvi/qa/x_04_vram_bench.py -- --frames 3
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

LOCK_DIR = Path(r"E:\Keshii\Dev\wt\.gpu.lock")
HARNESS_ROOT = Path(r"E:\Keshii\Dev\test-runs")
HARNESS_CHARS = (
    ("Changli", HARNESS_ROOT / "WUTHERING_WAVES" / "Changli_result.blend"),
    ("Carlotta", HARNESS_ROOT / "runs2" / "WUWA_CARLOTTA" / "Carlotta_result.blend"),
    ("Jinhsi", HARNESS_ROOT / "runs2" / "WUWA_JINHSI" / "Jinhsi_result.blend"),
    ("Yvonne", HARNESS_ROOT / "ARKNIGHTS_ENDFIELD" / "Yvonne_result.blend"),
    ("Laevatain", HARNESS_ROOT / "runs2" / "AKE_LAEVATAIN_PMX" / "Laevatain_result.blend"),
    ("Nanally", HARNESS_ROOT / "NEVERNESS_TO_EVERNESS" / "Nanally_result.blend"),
    ("Mint", HARNESS_ROOT / "runs2" / "NTE_MINT_SWIMSUIT" / "Mint_result.blend"),
)


def acquire_lock(timeout_s=600.0):
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            os.mkdir(LOCK_DIR)
            return
        except FileExistsError:
            if LOCK_DIR.exists():
                age = time.time() - LOCK_DIR.stat().st_mtime
                if age > 45 * 60:
                    os.rmdir(LOCK_DIR)
                    continue
            if time.monotonic() > deadline:
                raise TimeoutError("Timed out waiting for GPU lock %s" % LOCK_DIR)
            time.sleep(5.0)


def release_lock():
    if LOCK_DIR.exists():
        os.rmdir(LOCK_DIR)


def touch_lock():
    if LOCK_DIR.exists():
        os.utime(LOCK_DIR, None)


def nvidia_used_mb():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True, timeout=5.0,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        token = line.strip()
        if token.replace(".", "", 1).isdigit():
            return float(token)
    return None


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", type=int, default=2, help="Frames to render per character for s/frame")
    parser.add_argument("--batch-frames", type=int, default=3, help="Frames per format for 9:16+4:5 batch check")
    parser.add_argument("--chars", type=str, default="", help="Comma-separated subset of characters")
    parser.add_argument("--out", type=str, default="", help="Optional JSON output path")
    args = parser.parse_args(argv)

    import addon_utils
    import bpy

    addon_utils.enable("setup_wizard", default_set=True)
    from setup_wizard.kyoushvi import shot_extras, shorts_ready, vram

    wanted = {c.strip().lower() for c in args.chars.split(",") if c.strip()} if args.chars else None
    chars = [(n, p) for n, p in HARNESS_CHARS if p.is_file() and (wanted is None or n.lower() in wanted)]
    work = Path(tempfile.mkdtemp(prefix="x04_bench_"))

    acquire_lock()
    try:
        baseline_mb = nvidia_used_mb()
        results = {"baseline_vram_mb": baseline_mb, "characters": [], "batch": None}
        print("BENCH_BASELINE nvidia_smi_mb=%s" % baseline_mb, flush=True)

        for name, blend in chars:
            touch_lock()
            bpy.ops.wm.open_mainfile(filepath=str(blend))
            scene = bpy.context.scene
            est = vram.estimate_scene(scene)
            shorts_ready.make_shot_ready(scene, "9:16", "FULL", fast=False)
            scene.render.engine = "BLENDER_EEVEE"
            scene.render.resolution_percentage = 100
            scene.render.image_settings.media_type = "IMAGE"
            scene.render.image_settings.file_format = "PNG"
            scene.frame_start, scene.frame_end = 1, max(1, args.frames)

            # Default render timing & VRAM
            pre_def = nvidia_used_mb()
            scene.render.filepath = str(work / ("%s_def_" % name))
            t0 = time.perf_counter()
            peak_def = pre_def or 0.0
            for f in range(1, args.frames + 1):
                scene.frame_set(f)
                scene.render.filepath = str(work / ("%s_def_%02d.png" % (name, f)))
                bpy.ops.render.render(write_still=True)
                cur = nvidia_used_mb()
                if cur is not None:
                    peak_def = max(peak_def, cur)
            t_def = (time.perf_counter() - t0) / max(1, args.frames)

            # Laptop-safe render timing & VRAM
            vram.apply_laptop_safe(scene)
            t1 = time.perf_counter()
            peak_ls = nvidia_used_mb() or 0.0
            for f in range(1, args.frames + 1):
                scene.frame_set(f)
                scene.render.filepath = str(work / ("%s_ls_%02d.png" % (name, f)))
                bpy.ops.render.render(write_still=True)
                cur = nvidia_used_mb()
                if cur is not None:
                    peak_ls = max(peak_ls, cur)
            t_ls = (time.perf_counter() - t1) / max(1, args.frames)
            vram.restore_laptop_safe(scene)

            delta_def_mb = (peak_def - baseline_mb) if (baseline_mb is not None and peak_def) else None
            delta_ls_mb = (peak_ls - baseline_mb) if (baseline_mb is not None and peak_ls) else None
            row = {
                "name": name,
                "images": est["image_count"],
                "est_tex_mb": round(est["texture_bytes"] / (1024 * 1024), 1),
                "est_1k_mb": round(est["capped_1k_bytes"] / (1024 * 1024), 1),
                "default_s_per_frame": round(t_def, 3),
                "laptop_safe_s_per_frame": round(t_ls, 3),
                "peak_default_mb": peak_def,
                "peak_laptop_safe_mb": peak_ls,
                "delta_default_mb": round(delta_def_mb, 1) if delta_def_mb is not None else None,
                "delta_laptop_safe_mb": round(delta_ls_mb, 1) if delta_ls_mb is not None else None,
            }
            results["characters"].append(row)
            print("BENCH_CHAR %s" % json.dumps(row), flush=True)

        # 9:16 + 4:5 batch check on Changli with Laptop safe
        changli = HARNESS_ROOT / "WUTHERING_WAVES" / "Changli_result.blend"
        if changli.is_file():
            touch_lock()
            bpy.ops.wm.open_mainfile(filepath=str(changli))
            scene = bpy.context.scene
            shorts_ready.make_shot_ready(scene, "9:16", "FULL", fast=False)
            vram.apply_laptop_safe(scene)
            scene.render.engine = "BLENDER_EEVEE"
            scene.render.resolution_percentage = 100
            scene.frame_start, scene.frame_end = 1, max(1, args.batch_frames)
            scene.render.filepath = str(work / "batch_out_")
            peak_batch = nvidia_used_mb() or 0.0
            t0 = time.perf_counter()
            for ratio in ("9:16", "4:5"):
                shorts_ready.make_shot_ready(scene, ratio, "FULL", fast=False)
                scene.render.filepath = str(work / ("batch_%s_" % ratio.replace(":", "x")))
                bpy.ops.render.render(animation=True)
                cur = nvidia_used_mb()
                if cur is not None:
                    peak_batch = max(peak_batch, cur)
            elapsed = time.perf_counter() - t0
            results["batch"] = {
                "character": "Changli",
                "formats": ["9:16", "4:5"],
                "frames_per_format": args.batch_frames,
                "elapsed_s": round(elapsed, 2),
                "peak_vram_mb": peak_batch,
                "peak_vram_gb": round(peak_batch / 1024.0, 3),
                "delta_vram_mb": round(peak_batch - baseline_mb, 1) if baseline_mb is not None else None,
                "under_3_2_gb": (peak_batch / 1024.0) < 3.2 if peak_batch else None,
            }
            print("BENCH_BATCH %s" % json.dumps(results["batch"]), flush=True)
            _ = shot_extras  # keep import validated

        if args.out:
            Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")
    finally:
        release_lock()


if __name__ == "__main__":
    main()
