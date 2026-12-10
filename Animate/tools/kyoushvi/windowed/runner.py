#!/usr/bin/env python3
# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Host-side runner for the Animate P0-06 windowed tier (ROADMAP-10 P0-06, ENG-V2, UX-15).

Acquires the shared GPU lock (E:/Keshii/Dev/wt/.gpu.lock), prepares a temporary isolated
BLENDER_USER_CONFIG (never Kyoushvi's preferences, never writing userpref.blend), launches
Blender 5.2 with a real window and --enable-event-simulate, and verifies add-on origin and
PASS/FAIL checks.

Examples (Windows):
    python tools/kyoushvi/windowed/runner.py
    python tools/kyoushvi/windowed/runner.py --cases WUTHERING_WAVES
    python tools/kyoushvi/windowed/runner.py --cases WUTHERING_WAVES --fault hide-section:KYOUSHVI_PT_AnimateHands
    python tools/kyoushvi/windowed/runner.py --synthetic
    python tools/kyoushvi/windowed/runner.py --script tests/kyoushvi/s1_03_jobs_windowed.py
"""
import argparse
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

from tools.kyoushvi.windowed import common as wcommon  # noqa: E402
from tools.kyoushvi.windowed.lock import GpuLock, default_lock_path  # noqa: E402

_CHECK_RE = re.compile(r"^(PASS|FAIL)\b[ \t:\-]*(.*)$", re.M)
_RUN_ALL_ORIGIN_RE = re.compile(r"^RUN_ALL origin:\s*(.+?)\s*$", re.M)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Run Animate windowed checks under the shared GPU lock and isolated temp user config."
    )
    parser.add_argument("--blender", default=None, help="Blender executable (default: $BLENDER or Blender 5.2)")
    parser.add_argument("--root", default=str(wcommon.REPO_ROOT), help="Checkout root to test (default: this repo)")
    parser.add_argument(
        "--out",
        default=None,
        help="Output directory (default: E:/Keshii/Dev/test-runs/windowed/<head>)",
    )
    parser.add_argument(
        "--harness-dir",
        default=None,
        help="P0-04 harness output directory (default: newest harness run)",
    )
    parser.add_argument(
        "--cases",
        nargs="+",
        default=None,
        help="P0-04 harness case keys to run (default: core 3 = WUTHERING_WAVES ARKNIGHTS_ENDFIELD "
        "NEVERNESS_TO_EVERNESS)",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Run probe_ui on a synthetic Hero rig instead of harness characters",
    )
    parser.add_argument(
        "--skip-fps",
        action="store_true",
        help="Skip Measure Playback FPS (for quick fault-injection checks)",
    )
    parser.add_argument(
        "--fault",
        action="append",
        default=[],
        help="Seeded fault (e.g. hide-section:KYOUSHVI_PT_AnimateHands, break-curve-card)",
    )
    parser.add_argument(
        "--script",
        default=None,
        help="Run an existing windowed script (e.g. tests/kyoushvi/s1_03_jobs_windowed.py)",
    )
    parser.add_argument(
        "--script-arg",
        action="append",
        default=[],
        help="Extra argument forwarded after -- to --script",
    )
    parser.add_argument(
        "--geometry",
        nargs=4,
        type=int,
        default=list(wcommon.DEFAULT_GEOMETRY),
        metavar=("X", "Y", "W", "H"),
    )
    parser.add_argument("--timeout", type=float, default=900.0, help="Seconds before terminating Blender (default 900)")
    parser.add_argument(
        "--lock-path",
        default=None,
        help="Override GPU lock directory path (default E:/Keshii/Dev/wt/.gpu.lock)",
    )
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


def run_windowed(args):
    root = Path(args.root).resolve()
    blender = args.blender or os.environ.get("BLENDER") or wcommon.DEFAULT_BLENDER
    if not Path(blender).is_file():
        print("FAIL windowed runner: Blender not found at %s" % blender, flush=True)
        return 2

    # Validate fault specs early
    try:
        faults = wcommon.parse_faults(args.fault)
    except ValueError as exc:
        print("FAIL windowed runner: %s" % exc, flush=True)
        return 2

    out_dir = Path(args.out).resolve() if args.out else wcommon.default_output_dir(root)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.script:
        target_script = Path(args.script)
        if not target_script.is_absolute():
            target_script = (root / target_script).resolve()
        if not target_script.is_file():
            print("FAIL windowed runner: script not found: %s" % target_script, flush=True)
            return 2
        script_args = list(args.script_arg)
        harness_dir = wcommon.find_harness_dir(root, explicit=args.harness_dir)
    else:
        target_script = wcommon.PROBE_SCRIPT
        script_args = ["--out", str(out_dir)]
        if args.skip_fps:
            script_args.append("--skip-fps")
        for kind, target in faults:
            script_args.extend(["--fault", "%s:%s" % (kind, target) if target else kind])
        harness_dir = wcommon.find_harness_dir(root, explicit=args.harness_dir)
        if args.synthetic:
            script_args.append("--synthetic")
        else:
            case_keys = list(args.cases) if args.cases else list(wcommon.CORE_CASES)
            resolved, missing = wcommon.resolve_character_blends(case_keys, harness_dir)
            if missing:
                for item in missing:
                    print("FAIL windowed runner: missing P0-04 harness character: %s" % item, flush=True)
                return 1
            for key in case_keys:
                script_args.extend(["--case", "%s=%s" % (key, resolved[key])])

    profile_dir = Path(tempfile.mkdtemp(prefix="animate_windowed_profile_"))
    try:
        resolved_lock = default_lock_path(args.lock_path)
        extra_env = {
            "ANIMATE_WINDOWED_SCRIPT": str(target_script),
            "ANIMATE_GPU_LOCK": str(resolved_lock),
            "KYOUSHVI_TEST_RUNS": str(harness_dir),
        }
        if args.fault:
            extra_env[wcommon.FAULTS_ENV] = ",".join(args.fault)
        env = wcommon.isolated_blender_env(profile_dir, root, extra=extra_env)
        cmd = wcommon.windowed_blender_command(
            blender,
            target_script,
            script_args=script_args,
            geometry=tuple(args.geometry),
        )
        log_path = out_dir / ("%s.log" % target_script.stem)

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
        # Echo PASS/FAIL/RUN_ALL lines so run_all.py can parse them directly.
        prefixes = ("PASS ", "FAIL ", "SKIP ", "RUN_ALL origin:", "HARNESS_", "P0-06 ", "MEASURE ", "RESULT ")
        for line in text.splitlines():
            if line.startswith(prefixes):
                print(line, flush=True)

        # Post-run invariants enforced by the host runner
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
        matches = _CHECK_RE.findall(text)
        passed_n = sum(1 for kind, _ in matches if kind == "PASS")
        failed_n = sum(1 for kind, _ in matches if kind == "FAIL")
        if code != 0 and not failed_n:
            failures.append("Blender exited with code %s (see %s)" % (code, log_path))
        if passed_n == 0 and failed_n == 0 and not failures:
            failures.append("windowed script printed no PASS/FAIL checks")

        for msg in failures:
            print("FAIL windowed runner: %s" % msg, flush=True)

        if failures or failed_n or code != 0:
            return 1
        return 0
    finally:
        if not args.keep_profile:
            shutil.rmtree(profile_dir, ignore_errors=True)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args(argv)
    return run_windowed(args)


if __name__ == "__main__":
    sys.exit(main())
