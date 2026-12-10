#!/usr/bin/env python3
# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Headless real-character setup harness for Animate (ROADMAP-10 P0-04, ENG-05).

Copied from E:/Keshii/Dev/test-runs/run_tests.py into tools/kyoushvi/harness/ as the harness of record:
- Resolves game assets strictly via ANIMATE_ASSETS (default: E:/Keshii/Ngedit/3D Asset).
- Imports the add-on from this harness's own git checkout (never the installed junction) using --factory-startup.
- Stamps every report (summary.json, setup_report.json, harness_report.json, inspect.json, smoke_*.json)
  with git HEAD and the Blender version.
- Writes into a new commit-stamped folder (default: E:/Keshii/Dev/test-runs/harness/<short-head>) and refuses
  to overwrite the legacy test-runs/runs2, legacy game folders, or legacy smoke_*.json files.
- Runs setups serially (one at a time, CPU work).
- In --gate mode, missing assets, stale commits, wrong add-on origin, or setup failures exit non-zero.

Examples:
    python tools/kyoushvi/harness/run_tests.py --gate
    python tools/kyoushvi/harness/run_tests.py --all --inspect --gate
    python tools/kyoushvi/harness/run_tests.py --verify E:/Keshii/Dev/test-runs/harness/<commit> --gate
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402

WORKER_BOOT = HERE / "_worker_boot.py"
INSPECT_SCRIPT = HERE / "inspect_result.py"
SMOKE_SCRIPT = HERE / "smoke_features.py"


def load_setup_report(repo_root):
    """Load the checkout's pure-Python setup_report.py without importing bpy."""
    path = Path(repo_root) / "setup_wizard" / "kyoushvi" / "setup_report.py"
    spec = importlib.util.spec_from_file_location("ky_harness_setup_report", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_case(key, char_dir, out_root, repo_root, blender, profile_dir, assets_dir, timeout,
             run_inspect=False, inspect_no_render=False, run_smoke=False, smoke_lib=None):
    """Run one character setup serially inside Blender --background --factory-startup."""
    info = common.ALL_CASES[key]
    game = info["game"]
    name = info["character"]
    out = common.case_output_dir(out_root, key)
    out.mkdir(parents=True, exist_ok=True)

    result_path = out / ("%s_result.blend" % name)
    status_path = out / "status.json"
    job_path = out / "job.json"
    log_path = out / "blender.log"
    runner = Path(repo_root).resolve() / "setup_wizard" / "services" / "isolation" / "isolated_runner.py"

    job = {
        "game_type": game,
        "character_directory": str(char_dir),
        "selected_model_file": "",
        "is_archive": False,
        "archive_path": "",
        "gacha_module": "setup_wizard",
        "gacha_addon_parent": str(Path(repo_root).resolve()),
        "status_path": str(status_path),
        "result_path": str(result_path),
    }
    job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

    env = common.isolated_blender_env(
        profile_dir,
        repo_root,
        config_dir=out / "_animate_cfg",
        extra={"ANIMATE_HARNESS_SCRIPT": str(runner)},
    )
    cmd = common.command_for_blender(blender) + [
        "--background",
        "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(WORKER_BOOT),
        "--", str(job_path),
    ]

    t0 = time.time()
    timed_out = False
    try:
        with open(log_path, "w", encoding="utf-8", errors="replace") as log_file:
            log_file.write("$ %s\n" % subprocess.list2cmdline(cmd))
            log_file.flush()
            code = subprocess.run(
                cmd, stdout=log_file, stderr=subprocess.STDOUT, cwd=str(out), env=env, timeout=timeout, check=False
            ).returncode
    except subprocess.TimeoutExpired:
        code = -1
        timed_out = True
    elapsed = round(time.time() - t0, 1)

    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
    parsed = common.parse_worker_log(log_text)
    bver = parsed["blender_version"] or common.blender_version_from_cli(blender)
    origin = parsed["addon_origin"]
    origin_ok, origin_detail = common.verify_addon_origin(origin, repo_root)

    try:
        status = json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        status = {"state": "NO_STATUS", "message": str(exc)}

    stamp = common.make_stamp(repo_root, bver, addon_origin=origin, assets=assets_dir)
    report_mod = load_setup_report(repo_root)
    report = report_mod.build_report(status, log_text)
    report["harness"] = stamp
    (out / "setup_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "setup_report.txt").write_text(report_mod.format_text(report), encoding="utf-8")

    failures = []
    if timed_out:
        failures.append("timed out after %ss" % timeout)
    if code != 0:
        failures.append("Blender exited with %s" % code)
    if status.get("state") != "SUCCESS":
        failures.append("status state=%s (%s)" % (status.get("state"), status.get("message")))
    if not result_path.is_file():
        failures.append("result .blend not created")
    if not origin_ok:
        failures.append("bad add-on origin: %s" % origin_detail)
    if not bver:
        failures.append("Blender version not recorded")

    inspect_summary = None
    if run_inspect and result_path.is_file():
        inspect_dir = out / "inspect"
        inspect_dir.mkdir(parents=True, exist_ok=True)
        icmd = common.command_for_blender(blender) + [
            "--background", "--factory-startup", "--python-exit-code", "1",
            str(result_path),
            "--python", str(INSPECT_SCRIPT),
            "--", str(inspect_dir), "--root", str(Path(repo_root).resolve()),
        ] + (["--no-render"] if inspect_no_render else [])
        ienv = common.isolated_blender_env(profile_dir, repo_root, config_dir=out / "_inspect_cfg")
        with open(inspect_dir / "inspect.log", "w", encoding="utf-8", errors="replace") as ilog:
            icode = subprocess.run(icmd, stdout=ilog, stderr=subprocess.STDOUT, cwd=str(inspect_dir),
                                   env=ienv, timeout=600, check=False).returncode
        inspect_file = inspect_dir / "inspect.json"
        if icode != 0 or not inspect_file.is_file():
            failures.append("inspect_result failed (exit %s)" % icode)
        else:
            inspect_summary = json.loads(inspect_file.read_text(encoding="utf-8"))

    smoke_summary = None
    if run_smoke and result_path.is_file():
        smoke_dir = Path(out_root) / "smoke"
        smoke_dir.mkdir(parents=True, exist_ok=True)
        lib_dir = Path(smoke_lib) if smoke_lib else (smoke_dir / "_library")
        lib_dir.mkdir(parents=True, exist_ok=True)
        scmd = common.command_for_blender(blender) + [
            "--background", "--factory-startup", "--python-exit-code", "1",
            str(result_path),
            "--python", str(SMOKE_SCRIPT),
            "--", name, str(lib_dir), "--out-dir", str(smoke_dir), "--root", str(Path(repo_root).resolve()),
        ]
        senv = common.isolated_blender_env(profile_dir, repo_root, config_dir=lib_dir)
        with open(smoke_dir / ("smoke_%s.log" % name), "w", encoding="utf-8", errors="replace") as slog:
            scode = subprocess.run(scmd, stdout=slog, stderr=subprocess.STDOUT, cwd=str(smoke_dir),
                                   env=senv, timeout=900, check=False).returncode
        smoke_file = smoke_dir / ("smoke_%s.json" % name)
        if scode != 0 or not smoke_file.is_file():
            failures.append("smoke_features failed for %s (exit %s)" % (name, scode))
        else:
            smoke_summary = json.loads(smoke_file.read_text(encoding="utf-8"))

    summary = {
        **stamp,
        "case": key,
        "game": game,
        "character": name,
        "character_directory": str(char_dir),
        "exit_code": code,
        "timed_out": timed_out,
        "seconds": elapsed,
        "state": status.get("state"),
        "message": status.get("message"),
        "report_status": report["status"],
        "warnings": report["counts"]["warning"],
        "notes": report["counts"]["note"],
        "result_blend": result_path.is_file(),
        "result_mb": round(result_path.stat().st_size / 1e6, 1) if result_path.is_file() else 0.0,
        "ok": not failures,
        "failures": failures,
    }
    if inspect_summary is not None:
        summary["inspect"] = {
            "rigify_rig": inspect_summary.get("rigify_rig"),
            "bones": inspect_summary.get("bones"),
            "meshes": inspect_summary.get("meshes"),
            "images_used": inspect_summary.get("images_used"),
            "images_missing_count": inspect_summary.get("images_missing_count"),
            "preview_error": inspect_summary.get("preview_error"),
        }
    if smoke_summary is not None:
        summary["smoke"] = {
            "passed": smoke_summary.get("passed"),
            "failed": smoke_summary.get("failed"),
            "ok": smoke_summary.get("ok"),
        }

    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    verdict = "PASS" if summary["ok"] else "FAIL"
    print("%s %s (%s): state=%s report=%s warnings=%d %.1fs mb=%.1f%s" % (
        verdict, key, name, summary["state"], summary["report_status"], summary["warnings"],
        elapsed, summary["result_mb"], (" - " + "; ".join(failures)) if failures else "",
    ), flush=True)
    return summary


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run Animate headless real-character setups from this checkout.")
    parser.add_argument("cases", nargs="*", help="Case keys to run (default: core 3; --all runs all 8)")
    parser.add_argument("--all", action="store_true", help="Run all 8 harness characters (CASES + EXTRA)")
    parser.add_argument("--assets", default=None, help="Override ANIMATE_ASSETS folder")
    parser.add_argument("--out", default=None, help="New output folder (default: test-runs/harness/<short-head>)")
    parser.add_argument("--root", default=str(common.REPO_ROOT),
                        help="Checkout root (default: this harness's checkout)")
    parser.add_argument("--blender", default=None, help="Blender executable (default: $BLENDER or Blender 5.2)")
    parser.add_argument("--timeout", type=int, default=1800, help="Timeout per character setup in seconds")
    parser.add_argument("--jobs", type=int, default=1,
                        help="Parallel setups (must be 1: real-character setups are CPU-heavy and run serially)")
    parser.add_argument("--inspect", action="store_true", help="Also run inspect_result.py on each result .blend")
    parser.add_argument("--no-render", action="store_true",
                        help="Pass --no-render to inspect_result.py (CPU-only inspection, no GPU render)")
    parser.add_argument("--smoke", action="store_true", help="Also run smoke_features.py on each result .blend")
    parser.add_argument("--gate", action="store_true",
                        help="Gate mode: fail non-zero on missing assets, stale commits, wrong origin, or failures")
    parser.add_argument("--verify", default=None, metavar="DIR",
                        help="Verify an existing harness output folder against current HEAD and ANIMATE_ASSETS")
    parser.add_argument("--list", action="store_true", help="List selected cases and resolved asset paths")
    return parser.parse_args(argv)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args(argv)
    if args.jobs != 1:
        print("FAIL --jobs must be 1 (real-character setups run one at a time)", file=sys.stderr)
        return 2
    repo_root = Path(args.root).resolve()
    assets_dir = common.assets_root(args.assets)

    if args.cases:
        selected = list(args.cases)
    elif args.all:
        selected = list(common.ALL_CASES)
    else:
        selected = list(common.CASES)

    unknown = [key for key in selected if key not in common.ALL_CASES]
    if unknown:
        print("FAIL unknown case(s): %s (valid: %s)" % (", ".join(unknown), ", ".join(common.ALL_CASES)),
              file=sys.stderr)
        return 2

    if args.verify:
        expected = selected if (args.cases or args.all) else None
        ok, failures, details = common.verify_gate(
            args.verify,
            repo_root=repo_root,
            assets=args.assets,
            expected_cases=expected,
            require_inspect=args.inspect,
            require_smoke=args.smoke,
        )
        if ok:
            print("PASS harness gate verified %d case(s) at %s (%s)" % (
                len(details["cases"]), (details["expected_head"] or "?")[:7], args.verify), flush=True)
            return 0
        for failure in failures:
            print("FAIL %s" % failure, flush=True)
        return 1

    if args.list:
        ok, resolved, missing = common.check_assets(selected, assets_dir)
        for key in selected:
            info = common.ALL_CASES[key]
            status = str(resolved[key]) if key in resolved else "MISSING"
            print("%-24s %-12s %s" % (key, info["character"], status))
        if missing:
            for item in missing:
                print("FAIL %s" % item, file=sys.stderr)
            return 1 if args.gate else 0
        return 0

    out_target = Path(args.out) if args.out else common.default_output_dir(repo_root)
    try:
        out_root = common.guard_output_dir(out_target)
    except ValueError as exc:
        print("FAIL %s" % exc, file=sys.stderr)
        return 2

    blender = args.blender or os.environ.get(common.BLENDER_ENV) or common.DEFAULT_BLENDER
    if not Path(blender).is_file():
        print("FAIL Blender not found at %s (use --blender or $BLENDER)" % blender, file=sys.stderr)
        return 2

    out_root.mkdir(parents=True, exist_ok=True)
    ok_assets, resolved, missing = common.check_assets(selected, assets_dir, extract_dir=out_root / "_extracted")
    if not ok_assets:
        bver = common.blender_version_from_cli(blender)
        manifest = {
            **common.make_stamp(repo_root, bver, assets=assets_dir),
            "gate": bool(args.gate),
            "cases": selected,
            "ok": False,
            "failures": ["missing asset: %s" % item for item in missing],
            "results": [],
        }
        (out_root / "harness_report.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        for item in missing:
            print("FAIL missing asset: %s" % item, flush=True)
        return 1

    bver_cli = common.blender_version_from_cli(blender)
    profile_dir = Path(tempfile.mkdtemp(prefix="animate_harness_profile_"))
    smoke_lib = out_root / "smoke" / "_library"
    results = []
    t_all = time.time()
    try:
        for key in selected:
            results.append(run_case(
                key,
                resolved[key],
                out_root,
                repo_root,
                blender,
                profile_dir,
                assets_dir,
                args.timeout,
                run_inspect=args.inspect,
                inspect_no_render=args.no_render,
                run_smoke=args.smoke,
                smoke_lib=smoke_lib,
            ))
    finally:
        # Keep failure diagnostics in out_root; clean up temporary Blender profile.
        import shutil
        shutil.rmtree(profile_dir, ignore_errors=True)

    bver = next((r["blender_version"] for r in results if r.get("blender_version")), bver_cli)
    failures = [("%s: %s" % (r["case"], "; ".join(r["failures"]))) for r in results if not r["ok"]]
    manifest = {
        **common.make_stamp(repo_root, bver, assets=assets_dir),
        "gate": bool(args.gate),
        "cases": selected,
        "seconds": round(time.time() - t_all, 1),
        "ok": not failures,
        "failures": failures,
        "results": results,
    }
    (out_root / "harness_report.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.gate:
        gate_ok, gate_failures, _details = common.verify_gate(
            out_root,
            repo_root=repo_root,
            assets=assets_dir,
            expected_cases=selected,
            require_inspect=args.inspect,
            require_smoke=args.smoke,
        )
        if not gate_ok:
            for item in gate_failures:
                print("FAIL gate: %s" % item, flush=True)
            return 1

    if failures:
        print("HARNESS_FAIL %d/%d cases failed (report: %s)" % (
            len(failures), len(results), out_root / "harness_report.json"), flush=True)
        return 1
    print("ALL_DONE %d/%d PASS at %s (report: %s)" % (
        len(results), len(results), (manifest["git"].get("short") or "nogit"),
        out_root / "harness_report.json"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
