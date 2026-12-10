#!/usr/bin/env python3
# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""CLI wrapper to capture U-01 280 px mockup screenshots on a real harness character (Changli) under the GPU lock.

Example (Windows):
    python tools/kyoushvi/mockups/run_u01_capture.py
"""
import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.windowed import common as wcommon  # noqa: E402
from tools.kyoushvi.windowed import runner as wrunner  # noqa: E402

CAPTURE_SCRIPT = Path(__file__).resolve().parent / "capture_u01.py"
DEFAULT_OUT_DIR = ROOT / "docs" / "kyoushvi" / "ui" / "U-01"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Capture U-01 Mockup A and B windowed 280 px screenshots.")
    parser.add_argument("--case", default="WUTHERING_WAVES", help="P0-04 harness case key (default WUTHERING_WAVES)")
    parser.add_argument("--harness-dir", default=None, help="Override P0-04 harness directory")
    parser.add_argument("--out", default=str(DEFAULT_OUT_DIR), help="Output directory for PNGs")
    parser.add_argument("--blender", default=None, help="Blender executable path")
    args = parser.parse_args(argv)

    harness_dir = wcommon.find_harness_dir(ROOT, explicit=args.harness_dir)
    resolved, missing = wcommon.resolve_character_blends([args.case], harness_dir)
    if missing:
        for item in missing:
            print("FAIL U-01 capture: missing harness character: %s" % item, flush=True)
        return 1

    blend_path = resolved[args.case]
    log_dir = Path(tempfile.mkdtemp(prefix="u01_capture_log_"))
    runner_argv = [
        "--root", str(ROOT),
        "--out", str(log_dir),
        "--geometry", "0", "0", "1280", "980",
        "--script", str(CAPTURE_SCRIPT),
        "--script-arg=--blend",
        "--script-arg=%s" % blend_path,
        "--script-arg=--out",
        "--script-arg=%s" % Path(args.out).resolve(),
        "--script-arg=--meta-dir",
        "--script-arg=%s" % log_dir,
    ]
    if args.blender:
        runner_argv.extend(["--blender", args.blender])
    return wrunner.main(runner_argv)


if __name__ == "__main__":
    sys.exit(main())
