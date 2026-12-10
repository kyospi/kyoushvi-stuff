# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-05 real-character golden suite verification (--tier full only).

References KYOUSHVI_TEST_RUNS without an R*_SKIP_HARNESS flag so run_all.py automatically
skips it in --tier fast and runs it in --tier full only. Rebuilds Changli (all 6 single clips)
and the Copy Motion pair (Elyms target) at 30 fps from P0-04 harness blends (opened read-only,
never saved over), verifies 100 % hash determinism against tools/kyoushvi/golden/manifest.json,
and verifies that --fault walk-stride makes compare.py flag only the walk goldens as changed.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_05_golden_harness_blender.py
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    suffix = " - " + str(detail)[:300] if detail else ""
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, suffix), flush=True)


def _reraise(err):
    raise err


addon_utils.enable("setup_wizard", default_set=False, handle_error=_reraise)

from tools.kyoushvi.golden import build, common, compare  # noqa: E402

MANIFEST_PATH = ROOT / "tools" / "kyoushvi" / "golden" / "manifest.json"
LEGACY_ROOT = os.environ.get("KYOUSHVI_TEST_RUNS", str(common.DEFAULT_RUNS_ROOT))

work = Path(tempfile.mkdtemp(prefix="p0_05_harness_"))
try:
    baseline = common.load_manifest(MANIFEST_PATH)
    check("repo golden manifest is valid and has 98 entries",
          not common.validate_manifest(baseline) and len(baseline["entries"]) == 98,
          len(baseline["entries"]))

    harness_dir = common.find_harness_dir(repo_root=ROOT, legacy_root=LEGACY_ROOT)
    blender = bpy.app.binary_path

    # 1. Rebuild Changli (6 single clips) + Copy Motion pair at 30 fps -> must match repo manifest bit-for-bit.
    out_clean = work / "clean"
    ok_c, man_c, _, errs_c = build.build_goldens(
        repo_root=ROOT,
        blender_path=blender,
        out_dir=out_clean,
        harness_dir=harness_dir,
        characters="changli",
        clips="walk_in_place,walk_forward,dance_128,object_jump,head_shake,lipsync_10s,copy_motion",
        fps_list="30",
        save_blend=False,
    )
    check("real-character rebuild (Changli + Copy Motion @ 30 fps) succeeds", ok_c and not errs_c, errs_c)

    if man_c:
        sub_base = common.make_manifest(
            {k: baseline["entries"][k] for k in man_c["entries"] if k in baseline["entries"]},
            repo_root=ROOT,
            blender_version=baseline["blender_version"],
            harness_commit=baseline["harness_commit"],
            fps_list=[30],
        )
        rep_same = compare.compare_manifests(sub_base, man_c)
        check("real-character rebuild matches baseline manifest hashes 100 % (deterministic)",
              rep_same["ok"] and rep_same["counts"]["unchanged"] == 7 and rep_same["counts"]["changed"] == 0,
              {"counts": rep_same["counts"], "changed": [c["id"] for c in rep_same["changed"]]})

    # 2. Seeded fault (--fault walk-stride) on real Changli flags walk goldens as changed, dance unchanged.
    out_fault = work / "fault"
    ok_f, man_f, _, errs_f = build.build_goldens(
        repo_root=ROOT,
        blender_path=blender,
        out_dir=out_fault,
        harness_dir=harness_dir,
        characters="changli",
        clips="walk_in_place,walk_forward,dance_128",
        fps_list="30",
        faults=["walk-stride"],
        save_blend=False,
    )
    check("real-character faulted rebuild (--fault walk-stride) completes", ok_f and not errs_f, errs_f)

    if man_f:
        sub_base_f = common.make_manifest(
            {k: baseline["entries"][k] for k in man_f["entries"] if k in baseline["entries"]},
            repo_root=ROOT,
            blender_version=baseline["blender_version"],
            harness_commit=baseline["harness_commit"],
            fps_list=[30],
        )
        rep_fault = compare.compare_manifests(sub_base_f, man_f)
        changed_ids = sorted(item["id"] for item in rep_fault["changed"])
        check("real-character --fault walk-stride reports walk goldens changed and dance unchanged",
              (not rep_fault["ok"])
              and changed_ids == ["changli/walk_forward_30fps", "changli/walk_in_place_30fps"]
              and rep_fault["unchanged"] == ["changli/dance_128_30fps"],
              {"changed": changed_ids, "unchanged": rep_fault["unchanged"]})
finally:
    shutil.rmtree(work, ignore_errors=True)

failed = [name for name, ok in RESULTS if not ok]
print("p0_05_golden_harness_blender: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
sys.exit(1 if failed else 0)
