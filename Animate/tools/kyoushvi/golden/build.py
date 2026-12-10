# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""One-command golden suite builder for Animate (ROADMAP-10 P0-05; MOTION-13, SECONDARY-10, SETUP-06).

    python tools/kyoushvi/golden/build.py                       # rebuild all 8 harness chars + Copy Motion x 30/60 fps
    python tools/kyoushvi/golden/build.py --update-manifest     # rebuild and write tools/kyoushvi/golden/manifest.json
    python tools/kyoushvi/golden/build.py --fault walk-stride   # seeded change for compare verification
    python tools/kyoushvi/golden/build.py --synthetic --out <d> # fast synthetic Hero/Twin build (no game assets)

Every .blend and per-frame metric JSON is written outside the git repo under
E:/Keshii/Dev/test-runs/golden/<commit> (or --out). Harness .blend files are opened read-only
and never saved over. Blender runs headless with --factory-startup and an isolated user config
(userpref.blend is never written). Optional preview renders run under the GPU lock.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.golden import common  # noqa: E402
from tools.kyoushvi.windowed.lock import GpuLock  # noqa: E402

WORKER_SCRIPT = Path(__file__).resolve().parent / "worker.py"


def _parse_csv(raw, valid, label):
    if not raw:
        return list(valid)
    chosen = []
    for part in str(raw).split(","):
        token = part.strip().lower()
        if not token:
            continue
        if token not in valid:
            raise ValueError("Unknown %s %r (valid: %s)" % (label, token, ", ".join(valid)))
        if token not in chosen:
            chosen.append(token)
    return chosen


def _parse_fps(raw):
    if not raw:
        return list(common.DEFAULT_FPS)
    rates = []
    for part in str(raw).split(","):
        token = part.strip()
        if not token:
            continue
        fps = int(token)
        if fps <= 0:
            raise ValueError("fps must be > 0, got %d" % fps)
        if fps not in rates:
            rates.append(fps)
    return rates


def _create_synthetic_base(blender_path, repo_root, work_dir, profile_dir):
    """Build a synthetic Hero + Twin .blend using tools/kyoushvi/qa/invariants.py (no game assets)."""
    synth_blend = Path(work_dir) / "synthetic_hero_twin.blend"
    inv_tmp = Path(work_dir) / "inv_tmp"
    inv_tmp.mkdir(parents=True, exist_ok=True)
    script = Path(work_dir) / "make_synth.py"
    script.write_text(
        "import os, sys\n"
        "from pathlib import Path\n"
        "root = Path(%r).resolve()\n"
        "sys.path.insert(0, str(root))\n"
        "sys.path.insert(0, str(root / 'tools' / 'kyoushvi'))\n"
        "import bpy\n"
        "from qa import invariants\n"
        "invariants.enable_addon()\n"
        "path = invariants.build_characters(Path(%r))\n"
        "bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)\n"
        "bpy.ops.wm.save_as_mainfile(filepath=%r, copy=True)\n"
        % (str(repo_root), str(inv_tmp), str(synth_blend)),
        encoding="utf-8",
    )
    env = common.isolated_blender_env(profile_dir, repo_root)
    cmd = common.command_for_blender(blender_path) + [
        "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(script),
    ]
    done = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300, check=False)
    if done.returncode != 0 or not synth_blend.is_file():
        tail = (done.stdout + "\n" + done.stderr)[-1500:]
        raise RuntimeError("Failed to create synthetic golden base (exit %d):\n%s" % (done.returncode, tail))
    return synth_blend


def _harness_commit_of(harness_dir):
    report_path = Path(harness_dir) / "harness_report.json"
    if report_path.is_file():
        try:
            data = json.loads(report_path.read_text(encoding="utf-8"))
            short = ((data.get("git") or {}).get("short")) or ""
            if short:
                return short
        except (OSError, ValueError) as exc:
            print("golden build: could not read %s: %s" % (report_path, exc), file=sys.stderr)
    return Path(harness_dir).name or "legacy"


def _plan_tasks(
    *,
    synthetic,
    synth_blend,
    harness_dir,
    char_ids,
    clip_ids,
    fps_list,
):
    """Build grouped per-character worker task lists + selected character/clip metadata."""
    grouped = []
    if synthetic:
        selected_chars = [{"id": "hero", "name": "Hero", "game": "SYNTHETIC", "harness_key": "SYNTHETIC"}]
        single_tasks = []
        for clip_id in clip_ids:
            clip = common.CLIP_BY_ID[clip_id]
            if clip["kind"] != "single":
                continue
            for fps in fps_list:
                single_tasks.append({
                    "character": "hero",
                    "character_name": "Hero",
                    "game": "SYNTHETIC",
                    "harness_key": "SYNTHETIC",
                    "clip": clip_id,
                    "fps": fps,
                    "duration_s": clip["duration_s"],
                    "target_blend": str(synth_blend),
                    "prefer_rig": "Hero",
                })
        if single_tasks:
            grouped.append(("hero", single_tasks))
        if "copy_motion" in clip_ids:
            clip = common.CLIP_BY_ID["copy_motion"]
            pair_tasks = [{
                "character": "hero",
                "character_name": "Hero",
                "game": "SYNTHETIC",
                "harness_key": "SYNTHETIC",
                "clip": "copy_motion",
                "fps": fps,
                "duration_s": clip["duration_s"],
                "target_blend": str(synth_blend),
                "prefer_rig": "Twin",
                "source_blend": None,
                "pair_requested": "Hero->Twin",
                "pair_actual": "Hero->Twin",
                "source_character": "Hero",
                "target_character": "Twin",
                "fallback_reason": "",
            } for fps in fps_list]
            grouped.append(("hero_copy", pair_tasks))
        selected_clips = [dict(common.CLIP_BY_ID[cid]) for cid in clip_ids]
        return grouped, selected_chars, selected_clips, []

    selected_chars = [dict(common.CHARACTER_BY_ID[cid]) for cid in char_ids]
    needed_keys = [c["harness_key"] for c in selected_chars]
    if "copy_motion" in clip_ids:
        for cid in (common.COPY_PAIR["target_id"], common.COPY_PAIR["fallback_source_id"]):
            hk = common.CHARACTER_BY_ID[cid]["harness_key"]
            if hk not in needed_keys:
                needed_keys.append(hk)

    resolved, missing = common.resolve_character_blends(needed_keys, harness_dir)
    if missing:
        return [], selected_chars, [dict(common.CLIP_BY_ID[cid]) for cid in clip_ids], missing

    for char in selected_chars:
        char_blend = resolved[char["harness_key"]]
        tasks = []
        for clip_id in clip_ids:
            clip = common.CLIP_BY_ID[clip_id]
            if clip["kind"] != "single":
                continue
            for fps in fps_list:
                tasks.append({
                    "character": char["id"],
                    "character_name": char["name"],
                    "game": char["game"],
                    "harness_key": char["harness_key"],
                    "clip": clip_id,
                    "fps": fps,
                    "duration_s": clip["duration_s"],
                    "target_blend": str(char_blend),
                })
        if tasks:
            grouped.append((char["id"], tasks))

    if "copy_motion" in clip_ids:
        target_char = common.CHARACTER_BY_ID[common.COPY_PAIR["target_id"]]
        target_blend = resolved[target_char["harness_key"]]
        fluorite = common.resolve_fluorite_blend(harness_dir)
        if fluorite is not None:
            src_blend = fluorite
            src_name = "Fluorite"
            pair_actual = "Fluorite->Elyms"
            fallback_reason = ""
        else:
            fb_char = common.CHARACTER_BY_ID[common.COPY_PAIR["fallback_source_id"]]
            src_blend = resolved[fb_char["harness_key"]]
            src_name = fb_char["name"]
            pair_actual = "%s->%s" % (src_name, target_char["name"])
            fallback_reason = "Fluorite_result.blend not in P0-04 harness; used Endfield->NTE fallback"
        clip = common.CLIP_BY_ID["copy_motion"]
        pair_tasks = [{
            "character": target_char["id"],
            "character_name": target_char["name"],
            "game": target_char["game"],
            "harness_key": target_char["harness_key"],
            "clip": "copy_motion",
            "fps": fps,
            "duration_s": clip["duration_s"],
            "target_blend": str(target_blend),
            "source_blend": str(src_blend),
            "pair_requested": common.COPY_PAIR["pair_requested"],
            "pair_actual": pair_actual,
            "source_character": src_name,
            "target_character": target_char["name"],
            "fallback_reason": fallback_reason,
        } for fps in fps_list]
        grouped.append(("copy_motion_pair", pair_tasks))

    selected_clips = [dict(common.CLIP_BY_ID[cid]) for cid in clip_ids]
    return grouped, selected_chars, selected_clips, []


def _run_worker_group(
    blender_path, repo_root, out_dir, group_name, tasks, *, save_blend, faults, profile_dir, timeout_s, use_gpu_lock,
):
    work_dir = Path(tempfile.mkdtemp(prefix="animate_golden_job_"))
    try:
        job_path = work_dir / "job.json"
        result_path = work_dir / "result.json"
        job = {
            "repo_root": str(repo_root),
            "out_dir": str(out_dir),
            "save_blend": bool(save_blend),
            "faults": list(faults),
            "tasks": tasks,
            "result_path": str(result_path),
        }
        job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")
        env = common.isolated_blender_env(profile_dir, repo_root)
        cmd = common.command_for_blender(blender_path) + [
            "--background", "--factory-startup", "--python-exit-code", "1",
            "--python", str(WORKER_SCRIPT), "--", "--job", str(job_path),
        ]
        log_path = out_dir / "logs" / ("%s.log" % group_name)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()

        def _invoke():
            return subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout_s, check=False)

        if use_gpu_lock:
            with GpuLock():
                done = _invoke()
        else:
            done = _invoke()

        elapsed = time.monotonic() - started
        combined = done.stdout + ("\n--- STDERR ---\n" + done.stderr if done.stderr else "")
        log_path.write_text(combined, encoding="utf-8")
        result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else None
        return done.returncode, elapsed, result, log_path
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def build_goldens(
    *,
    repo_root=ROOT,
    blender_path=None,
    out_dir=None,
    harness_dir=None,
    characters=None,
    clips=None,
    fps_list=None,
    faults=(),
    synthetic=False,
    save_blend=True,
    update_manifest=False,
    manifest_target=None,
    timeout_s=1800,
    use_gpu_lock=False,
):
    """Build golden scenes & per-frame metrics and write manifest.json to `out_dir`.

    Returns (ok: bool, manifest: dict, out_dir: Path, errors: list[str]).
    """
    repo = Path(repo_root).resolve()
    blender = blender_path or os.environ.get("BLENDER") or common.DEFAULT_BLENDER
    dest = common.guard_output_dir(out_dir or common.default_output_dir(repo), repo_root=repo)
    dest.mkdir(parents=True, exist_ok=True)

    char_ids = _parse_csv(characters, [c["id"] for c in common.CHARACTERS], "character")
    clip_ids = _parse_csv(clips, [c["id"] for c in common.CLIPS], "clip")
    rates = _parse_fps(fps_list)
    parsed_faults = common.parse_faults(faults)

    profile_dir = Path(tempfile.mkdtemp(prefix="animate_golden_profile_"))
    synth_dir = None
    try:
        synth_blend = None
        h_dir = None
        h_commit = "synthetic"
        if synthetic:
            synth_dir = Path(tempfile.mkdtemp(prefix="animate_golden_synth_"))
            synth_blend = _create_synthetic_base(blender, repo, synth_dir, profile_dir)
        else:
            h_dir = common.find_harness_dir(repo_root=repo, explicit=harness_dir)
            h_commit = _harness_commit_of(h_dir)

        grouped, selected_chars, selected_clips, missing = _plan_tasks(
            synthetic=synthetic,
            synth_blend=synth_blend,
            harness_dir=h_dir,
            char_ids=char_ids,
            clip_ids=clip_ids,
            fps_list=rates,
        )
        if missing:
            return False, None, dest, ["Missing harness blend(s): " + "; ".join(missing)]

        all_entries = {}
        errors = []
        bver = common.blender_version_from_cli(blender) or ""
        t0 = time.monotonic()

        for group_name, tasks in grouped:
            print("golden build: %s (%d items)..." % (group_name, len(tasks)), flush=True)
            rc, elapsed, result, log_path = _run_worker_group(
                blender, repo, dest, group_name, tasks,
                save_blend=save_blend, faults=parsed_faults, profile_dir=profile_dir,
                timeout_s=timeout_s, use_gpu_lock=use_gpu_lock,
            )
            if result is None:
                errors.append("%s: worker exited %d without result (log %s)" % (group_name, rc, log_path))
                continue
            if result.get("blender_version"):
                bver = result["blender_version"]
            all_entries.update(result.get("entries") or {})
            for err in result.get("errors") or []:
                errors.append("%s: %s" % (err.get("id"), err.get("error")))
            if rc != 0 and not result.get("errors"):
                errors.append("%s: worker exited %d (log %s)" % (group_name, rc, log_path))
            print("golden build: %s finished in %.1f s (exit %d)" % (group_name, elapsed, rc), flush=True)

        total_s = time.monotonic() - t0
        manifest = common.make_manifest(
            all_entries,
            repo_root=repo,
            blender_version=bver,
            harness_commit=h_commit,
            fps_list=rates,
            characters=selected_chars,
            clips=selected_clips,
            faults=parsed_faults,
            output_root_hint=None if not synthetic else "synthetic",
        )
        out_manifest = common.save_manifest(manifest, dest / "manifest.json")
        print("golden build: wrote %s (%d entries, %d errors, %.1f s)" % (
            out_manifest, len(all_entries), len(errors), total_s), flush=True)
        print("golden build: D-13 reference clips status = %s" % manifest["reference_clips"]["status"], flush=True)

        if update_manifest and not errors and not parsed_faults and not synthetic:
            target_manifest = (
                Path(manifest_target) if manifest_target
                else (repo / "tools" / "kyoushvi" / "golden" / "manifest.json")
            )
            common.save_manifest(manifest, target_manifest)
            print("golden build: updated repo manifest %s" % target_manifest, flush=True)

        return not errors, manifest, dest, errors
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)
        if synth_dir is not None:
            shutil.rmtree(synth_dir, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rebuild Animate P0-05 golden scenes and per-frame metrics.")
    parser.add_argument("--root", default=str(ROOT), help="Checkout root (default: this repo/worktree)")
    parser.add_argument("--blender", default=None, help="Path to blender.exe")
    parser.add_argument("--out", default=None,
                        help="Output folder outside the repo (default: test-runs/golden/<commit>)")
    parser.add_argument("--harness-dir", default=None, help="P0-04 harness directory (auto-discovered if omitted)")
    parser.add_argument("--characters", default=None, help="Comma-separated character ids (default: all 8)")
    parser.add_argument("--clips", default=None, help="Comma-separated clip ids (default: all 7)")
    parser.add_argument("--fps", default=None, help="Comma-separated frame rates (default: 30,60)")
    parser.add_argument("--fault", action="append", default=[], help="Seeded fault(s), e.g. walk-stride")
    parser.add_argument("--synthetic", action="store_true", help="Build on synthetic Hero/Twin rig (no game assets)")
    parser.add_argument("--no-save-blend", action="store_true", help="Skip saving output .blend files (metrics only)")
    parser.add_argument("--update-manifest", action="store_true",
                        help="Write tools/kyoushvi/golden/manifest.json after a clean non-faulted build")
    parser.add_argument("--timeout", type=int, default=1800, help="Per-character worker timeout in seconds")
    options = parser.parse_args(argv)

    ok, _manifest, _dest, errors = build_goldens(
        repo_root=options.root,
        blender_path=options.blender,
        out_dir=options.out,
        harness_dir=options.harness_dir,
        characters=options.characters,
        clips=options.clips,
        fps_list=options.fps,
        faults=options.fault,
        synthetic=options.synthetic,
        save_blend=not options.no_save_blend,
        update_manifest=options.update_manifest,
        timeout_s=options.timeout,
    )
    if errors:
        for err in errors:
            print("golden build ERROR: %s" % err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
