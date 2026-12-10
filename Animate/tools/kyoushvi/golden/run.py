# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Nightly hook entry point for the P0-05 golden suite (called by tools/kyoushvi/nightly.ps1).

    python tools/kyoushvi/golden/run.py --out <report_dir>
    python tools/kyoushvi/golden/run.py --out <report_dir> --synthetic --baseline <manifest.json>

Rebuilds the goldens from the current checkout (outside the repo under E:/Keshii/Dev/test-runs/golden/<commit>
or --build-dir), compares them against tools/kyoushvi/golden/manifest.json (or --baseline), writes
compare_report.json and compare_report.md into --out, and exits 0 when unchanged or 1 on any change/failure.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.golden import build, common, compare  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build and compare Animate P0-05 goldens (E-08 nightly hook).")
    parser.add_argument("--out", required=True, help="Directory for compare_report.json and compare_report.md")
    parser.add_argument("--build-dir", default=None, help="Directory for built golden .blend/.metrics.json files")
    parser.add_argument("--baseline", default=str(common.REPO_MANIFEST_PATH),
                        help="Baseline manifest.json (default: tools/kyoushvi/golden/manifest.json)")
    parser.add_argument("--root", default=str(ROOT), help="Checkout root")
    parser.add_argument("--blender", default=None, help="Path to blender.exe")
    parser.add_argument("--harness-dir", default=None, help="P0-04 harness directory")
    parser.add_argument("--characters", default=None, help="Comma-separated character ids")
    parser.add_argument("--clips", default=None, help="Comma-separated clip ids")
    parser.add_argument("--fps", default=None, help="Comma-separated frame rates")
    parser.add_argument("--fault", action="append", default=[], help="Seeded fault(s), e.g. walk-stride")
    parser.add_argument("--synthetic", action="store_true", help="Run against synthetic Hero/Twin rig")
    parser.add_argument("--no-save-blend", action="store_true", help="Skip saving output .blend files")
    parser.add_argument("--compare-only", default=None,
                        help="Skip build and compare this existing manifest/dir against --baseline")
    options = parser.parse_args(argv)

    out_dir = Path(options.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    baseline_path = Path(options.baseline)
    if not baseline_path.is_file():
        print("golden run: missing baseline manifest %s" % baseline_path, file=sys.stderr)
        return 1

    if options.compare_only:
        candidate = common.load_manifest(options.compare_only)
    else:
        ok, candidate, _dest, errors = build.build_goldens(
            repo_root=options.root,
            blender_path=options.blender,
            out_dir=options.build_dir,
            harness_dir=options.harness_dir,
            characters=options.characters,
            clips=options.clips,
            fps_list=options.fps,
            faults=options.fault,
            synthetic=options.synthetic,
            save_blend=not options.no_save_blend,
            update_manifest=False,
        )
        if not ok or candidate is None:
            for err in errors:
                print("golden run ERROR: %s" % err, file=sys.stderr)
            if candidate is None:
                return 1

    baseline = common.load_manifest(baseline_path)
    report = compare.compare_manifests(baseline, candidate)
    json_path, md_path = compare.write_report(report, out_dir)
    counts = report["counts"]
    print(
        "golden run: %s (unchanged=%d changed=%d missing=%d added=%d failed=%d) -> %s"
        % ("OK" if report["ok"] else "CHANGED", counts["unchanged"], counts["changed"],
           counts["missing"], counts["added"], counts["failed"], md_path),
        flush=True,
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
