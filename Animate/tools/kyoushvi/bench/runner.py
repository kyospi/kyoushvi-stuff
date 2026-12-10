#!/usr/bin/env python3
# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Host-side runner for Animate P0-08 windowed benchmarks (PERF-08, ENG-13, PERF-10, SETUP-14).

Acquires the shared GPU lock (E:/Keshii/Dev/wt/.gpu.lock), launches windowed Blender 5.2 with an
isolated temporary BLENDER_USER_CONFIG (never touching Kyoushvi's Blender or writing userpref.blend),
measures Changli, Yvonne, and Nanally at 450, 900, and 1800 frames, appends commit-stamped rows to
an external CSV (default E:/Keshii/Dev/test-runs/bench/bench.csv), and flags any regression against
the previous clean row (including an injected 50 ms sleep via --fault sleep:50).

Examples (Windows):
    python tools/kyoushvi/bench/runner.py --quick
    python tools/kyoushvi/bench/runner.py --quick --fault sleep:50
    python tools/kyoushvi/bench/runner.py
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.bench import budgets  # noqa: E402
from tools.kyoushvi.bench import common as bcommon  # noqa: E402
from tools.kyoushvi.windowed import common as wcommon  # noqa: E402
from tools.kyoushvi.windowed.lock import GpuLock, default_lock_path  # noqa: E402

_RUN_ALL_ORIGIN_RE = re.compile(r"^RUN_ALL origin:\s*(.+?)\s*$", re.M)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Run Animate P0-08 windowed benchmarks under the shared GPU lock and write bench CSV."
    )
    parser.add_argument("--blender", default=None, help="Blender executable (default: $BLENDER or Blender 5.2)")
    parser.add_argument("--root", default=str(bcommon.REPO_ROOT), help="Checkout root to benchmark")
    parser.add_argument("--out", default=None, help="Per-run log/JSON output dir (default outside repo)")
    parser.add_argument(
        "--csv",
        default=None,
        help="CSV path to append rows (default: $ANIMATE_BENCH_CSV or E:/Keshii/Dev/test-runs/bench/bench.csv)",
    )
    parser.add_argument(
        "--baseline-csv",
        default=None,
        help="Optional separate CSV to compare regressions against (default: same as --csv)",
    )
    parser.add_argument("--no-append", action="store_true", help="Do not append rows to --csv (dry run)")
    parser.add_argument(
        "--harness-dir",
        default=None,
        help="P0-04 harness output dir holding *_result.blend (default: newest harness run)",
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Quick iteration mode: 1 character (Changli) at 450 frames, reusing harness setup seconds",
    )
    parser.add_argument(
        "--cases",
        nargs="+",
        default=None,
        help="P0-04 harness case keys (default: WUTHERING_WAVES ARKNIGHTS_ENDFIELD NEVERNESS_TO_EVERNESS)",
    )
    parser.add_argument(
        "--frames",
        nargs="+",
        type=int,
        default=None,
        help="Frame counts to benchmark (default: 450 900 1800; --quick uses 450)",
    )
    parser.add_argument(
        "--render-frames",
        type=int,
        default=2,
        help="Frames to render per character for render s/frame (default 2)",
    )
    parser.add_argument(
        "--fresh-setup",
        action="store_true",
        help="Run fresh P0-04 background setup to measure setup_s on this commit (default: reuse harness summary.json)",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Run benchmark on a synthetic Hero rig instead of real harness characters",
    )
    parser.add_argument(
        "--fault",
        action="append",
        default=[],
        help="Seeded fault (e.g. sleep:50, sleep-sidebar:10, sleep-activity:5, sleep-auto:350, budget:sidebar_draw_ms)",
    )
    parser.add_argument(
        "--skip-preview",
        action="store_true",
        help="Skip the 450-frame Preview Video benchmark (faster iteration; preview_450_s budget not asserted)",
    )
    parser.add_argument(
        "--no-budgets",
        action="store_true",
        help="Skip X-08 absolute budget assertions (regression check still runs)",
    )
    parser.add_argument(
        "--regression-pct",
        type=float,
        default=bcommon.DEFAULT_REGRESSION_PCT,
        help="Relative regression threshold vs previous row (default 0.20 = 20%%)",
    )
    parser.add_argument(
        "--geometry",
        nargs=4,
        type=int,
        default=list(wcommon.DEFAULT_GEOMETRY),
        metavar=("X", "Y", "W", "H"),
    )
    parser.add_argument("--timeout", type=float, default=3600.0, help="Seconds before killing Blender (default 3600)")
    parser.add_argument("--lock-path", default=None, help="Override GPU lock directory path")
    parser.add_argument("--lock-timeout", type=float, default=1800.0, help="Seconds to wait for GPU lock")
    parser.add_argument("--keep-profile", action="store_true", help="Keep temporary BLENDER_USER_CONFIG after exit")
    return parser.parse_args(argv)


def _kill_tree(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
    else:
        proc.kill()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()


def _extract_origin(text):
    m = _RUN_ALL_ORIGIN_RE.search(text)
    if m:
        return m.group(1).strip()
    return wcommon.parse_worker_log(text).get("addon_origin")


def _read_harness_setup_seconds(harness_dir, case_key):
    """Read background setup seconds recorded in P0-04 harness <case>/summary.json (0.0 if absent)."""
    cdir = wcommon.case_output_dir(harness_dir, case_key)
    summary_path = cdir / "summary.json"
    if not summary_path.is_file():
        return 0.0
    try:
        data = json.loads(summary_path.read_text(encoding="utf-8"))
        return float(data.get("seconds") or 0.0)
    except (OSError, ValueError, TypeError):
        return 0.0


def _run_fresh_setup(root, blender, case_keys, out_dir, timeout):
    """Run P0-04 harness run_tests.py serially into a temp subfolder to measure live background setup_s."""
    setup_out = out_dir / "fresh_setup"
    harness_runner = root / "tools" / "kyoushvi" / "harness" / "run_tests.py"
    cmd = [
        sys.executable,
        str(harness_runner),
        "--root", str(root),
        "--blender", str(blender),
        "--out", str(setup_out),
        "--cases", *case_keys,
    ]
    log_path = out_dir / "fresh_setup.log"
    with open(log_path, "wb") as handle:
        done = subprocess.run(cmd, stdout=handle, stderr=subprocess.STDOUT, timeout=timeout, check=False)
    if done.returncode != 0:
        return None, "fresh setup failed (exit %s; see %s)" % (done.returncode, log_path)
    return setup_out, ""


def run_bench(args):
    root = Path(args.root).resolve()
    blender = args.blender or os.environ.get("BLENDER") or bcommon.DEFAULT_BLENDER
    if not Path(blender).is_file():
        print("FAIL bench runner: Blender not found at %s" % blender, flush=True)
        return 2

    try:
        faults = bcommon.parse_faults(args.fault)
    except ValueError as exc:
        print("FAIL bench runner: %s" % exc, flush=True)
        return 2
    fault_str = bcommon.format_faults(faults)

    out_dir = Path(args.out).resolve() if args.out else bcommon.default_output_dir(root)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_explicit = args.csv is not None or bool(os.environ.get(bcommon.BENCH_CSV_ENV, "").strip())
    csv_path = bcommon.default_csv_path(args.csv)
    baseline_csv = Path(args.baseline_csv).resolve() if args.baseline_csv else csv_path

    frames = list(args.frames) if args.frames else list(bcommon.QUICK_FRAMES if args.quick else bcommon.DEFAULT_FRAMES)
    case_keys = list(args.cases) if args.cases else list(bcommon.QUICK_CASES if args.quick else bcommon.CORE_CASES)

    script_args = [
        "--out", str(out_dir),
        "--frames", ",".join(str(f) for f in frames),
        "--render-frames", str(max(1, int(args.render_frames))),
    ]
    if args.skip_preview:
        script_args.append("--skip-preview")
    for kind, val in faults:
        if kind != "budget":
            script_args.extend(["--fault", "%s:%s" % (kind, val)])

    harness_dir = wcommon.find_harness_dir(root, explicit=args.harness_dir)
    if args.synthetic:
        script_args.append("--synthetic")
    else:
        if args.fresh_setup:
            fresh_dir, err = _run_fresh_setup(root, blender, case_keys, out_dir, timeout=args.timeout)
            if err:
                print("FAIL bench runner: %s" % err, flush=True)
                return 1
            setup_dir = fresh_dir
        else:
            setup_dir = harness_dir

        # Resolve target blends plus partner blends for Copy Motion
        partner_keys = sorted({bcommon.partner_case_for(k) for k in case_keys})
        resolved, missing = wcommon.resolve_character_blends(case_keys, setup_dir)
        if missing:
            for item in missing:
                print("FAIL bench runner: missing harness character: %s" % item, flush=True)
            return 1
        partners_resolved, _p_missing = wcommon.resolve_character_blends(partner_keys, harness_dir)
        for key in case_keys:
            script_args.extend(["--case", "%s=%s" % (key, resolved[key])])
            bg_s = _read_harness_setup_seconds(setup_dir, key)
            script_args.extend(["--bg-setup", "%s=%.3f" % (key, bg_s)])
            pkey = bcommon.partner_case_for(key)
            if pkey in partners_resolved:
                script_args.extend(["--partner", "%s=%s" % (key, partners_resolved[pkey])])

    profile_dir = Path(tempfile.mkdtemp(prefix="animate_bench_profile_"))
    try:
        resolved_lock = default_lock_path(args.lock_path)
        extra_env = {
            "ANIMATE_WINDOWED_SCRIPT": str(bcommon.MEASURE_SCRIPT),
            "ANIMATE_GPU_LOCK": str(resolved_lock),
            "KYOUSHVI_TEST_RUNS": str(harness_dir),
        }
        if fault_str:
            extra_env[bcommon.FAULTS_ENV] = fault_str
        env = wcommon.isolated_blender_env(profile_dir, root, extra=extra_env)
        cmd = wcommon.windowed_blender_command(
            blender,
            bcommon.MEASURE_SCRIPT,
            script_args=script_args,
            geometry=tuple(args.geometry),
        )
        log_path = out_dir / "bench_measure.log"

        started = time.monotonic()
        with GpuLock(args.lock_path, timeout_s=args.lock_timeout):
            options = {}
            if os.name == "nt":
                options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            with open(log_path, "wb") as log_file:
                log_file.write(("$ %s\n" % subprocess.list2cmdline([str(p) for p in cmd])).encode("utf-8"))
                log_file.flush()
                proc = subprocess.Popen(
                    [str(p) for p in cmd],
                    cwd=str(root),
                    env=env,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    **options,
                )
                timed_out = False
                try:
                    code = proc.wait(timeout=args.timeout)
                except subprocess.TimeoutExpired:
                    _kill_tree(proc)
                    code = proc.returncode
                    timed_out = True

        elapsed = time.monotonic() - started
        text = log_path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            if line.startswith(("PASS ", "FAIL ", "SKIP ", "RUN_ALL origin:", "HARNESS_", "P0-08 ")):
                print(line, flush=True)

        failures = []
        if timed_out:
            failures.append("timed out after %.1f s" % elapsed)
        pref_file = Path(env["BLENDER_USER_CONFIG"]) / "userpref.blend"
        if pref_file.exists():
            failures.append("userpref.blend was written inside %s" % env["BLENDER_USER_CONFIG"])
        origin = _extract_origin(text)
        if origin:
            ok_origin, detail = wcommon.verify_addon_origin(origin, root)
            if not ok_origin:
                failures.append(detail)

        raw_path = out_dir / "bench_raw.json"
        raw_data = None
        if raw_path.is_file():
            try:
                raw_data = json.loads(raw_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                failures.append("unreadable bench_raw.json: %s" % exc)
        else:
            failures.append("bench_raw.json not written (exit=%s; see %s)" % (code, log_path))

        if code != 0 and not failures:
            failures.append("Blender exited with code %s (see %s)" % (code, log_path))

        stamp = wcommon.git_stamp(root)
        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        bver = (raw_data or {}).get("blender_version") or wcommon.blender_version_from_cli(blender) or ""
        measured_rows = list((raw_data or {}).get("rows") or [])
        if not measured_rows and not failures:
            failures.append("benchmark produced 0 rows")

        existing_rows = bcommon.read_csv_rows(baseline_csv)
        csv_rows = []
        all_regressions = []
        all_budget_checks = []
        all_budget_failures = []
        real_required = None
        if not args.synthetic:
            req = {"sidebar_draw_ms", "activity_draw_ms", "smooth_full_look_fps", "auto_switch_s"}
            if not args.skip_preview:
                req.add("preview_450_s")
            real_required = req

        for item in measured_rows:
            row = {
                "timestamp": now_iso,
                "commit": stamp.get("head") or "",
                "commit_short": stamp.get("short") or "",
                "branch": stamp.get("branch") or "",
                "dirty": "1" if stamp.get("dirty") else "0",
                "blender_version": bver,
                "character": item.get("character", ""),
                "game": item.get("game", ""),
                "frames": int(item.get("frames", 0)),
                "make_spring_ms_per_frame": item.get("make_spring_ms_per_frame"),
                "auto_rebake_s": item.get("auto_rebake_s"),
                "make_walk_s": item.get("make_walk_s"),
                "copy_motion_ms_per_frame": item.get("copy_motion_ms_per_frame"),
                "sidebar_draw_ms": item.get("sidebar_draw_ms"),
                "activity_draw_ms": item.get("activity_draw_ms"),
                "full_look_fps": item.get("full_look_fps"),
                "smooth_full_look_fps": item.get("smooth_full_look_fps"),
                "fast_preview_fps": item.get("fast_preview_fps"),
                "auto_switch_s": item.get("auto_switch_s"),
                "preview_450_s": item.get("preview_450_s"),
                "setup_s": item.get("setup_s"),
                "setup_longest_stall_s": item.get("setup_longest_stall_s"),
                "vram_delta_mb": item.get("vram_delta_mb"),
                "render_s_per_frame": item.get("render_s_per_frame"),
                "fault": fault_str,
            }
            row = budgets.apply_budget_faults(row, faults)
            csv_rows.append(row)

            if not args.no_budgets:
                b_checks = budgets.check_row(row, tier="bench", require_metrics=real_required)
                all_budget_checks.extend(b_checks)
                for chk in b_checks:
                    tag = "PASS" if chk["ok"] else "FAIL"
                    print(
                        "%s X-08 budget %s %df %s - %s%s" % (
                            tag,
                            row["character"],
                            row["frames"],
                            chk["budget_id"],
                            chk["detail"],
                            (" [fault=%s]" % fault_str) if fault_str else "",
                        ),
                        flush=True,
                    )
                    if not chk["ok"]:
                        all_budget_failures.append(chk)

            prev = bcommon.find_previous_row(existing_rows, row["character"], row["frames"], exclude_faulted=True)
            if prev is None:
                print(
                    "PASS P0-08 %s %df: baseline recorded (no previous clean row in %s)"
                    % (row["character"], row["frames"], baseline_csv.name),
                    flush=True,
                )
            else:
                regs = bcommon.compare_against_previous(row, prev, rel_threshold=args.regression_pct)
                if regs:
                    for reg in regs:
                        msg = "%s %df vs %s: %s%s" % (
                            row["character"],
                            row["frames"],
                            prev.get("commit_short") or "prev",
                            reg["detail"],
                            (" [fault=%s]" % fault_str) if fault_str else "",
                        )
                        all_regressions.append(dict(reg, character=row["character"], frames=row["frames"]))
                        print("FAIL P0-08 regression %s" % msg, flush=True)
                else:
                    print(
                        "PASS P0-08 %s %df: no regression vs %s"
                        % (row["character"], row["frames"], prev.get("commit_short") or "prev"),
                        flush=True,
                    )

        written_csv = None
        if csv_rows and not args.no_append and not failures:
            # Never pollute the default production bench.csv with faulted runs; write explicit --csv or a sidecar.
            target_csv = csv_path if (not fault_str or csv_explicit) else (out_dir / "bench_fault.csv")
            bcommon.append_csv_rows(target_csv, csv_rows)
            written_csv = str(target_csv)
            print("PASS P0-08 CSV written: %d row(s) appended to %s" % (len(csv_rows), target_csv), flush=True)

        report = {
            "timestamp": now_iso,
            "git": stamp,
            "blender_version": bver,
            "elapsed_s": round(elapsed, 2),
            "fault": fault_str,
            "csv_path": written_csv,
            "baseline_csv": str(baseline_csv),
            "rows": csv_rows,
            "budget_checks": all_budget_checks,
            "budget_failures": all_budget_failures,
            "regressions": all_regressions,
            "failures": failures,
            "ok": not failures and not all_regressions and not all_budget_failures and bool(csv_rows),
        }
        (out_dir / "bench_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

        for msg in failures:
            print("FAIL bench runner: %s" % msg, flush=True)

        return 0 if report["ok"] else 1
    finally:
        if not args.keep_profile:
            shutil.rmtree(profile_dir, ignore_errors=True)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args(argv)
    return run_bench(args)


if __name__ == "__main__":
    sys.exit(main())
