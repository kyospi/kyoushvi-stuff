# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-05 synthetic headless Blender test: full golden build, determinism, and seeded fault compare.

Runs in --tier fast --skip-harness (no game assets, no real-character harness). Builds all 7 clips
on the synthetic Hero/Twin rig at 30 and 60 fps twice -> verifies 100 % identical hashes, then
rebuilds walk + dance with --fault walk-stride -> verifies compare reports the walk goldens as
changed with metric deltas while dance remains unchanged, and exercises golden/run.py.

    blender --background --factory-startup --python-exit-code 1 --python tests/kyoushvi/p0_05_golden_synth_blender.py
"""
import json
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

from tools.kyoushvi.golden import build, common, compare, run as golden_run  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="p0_05_synth_"))
try:
    blender = bpy.app.binary_path
    out_a = work / "run_a"
    out_b = work / "run_b"
    out_fault = work / "run_fault"
    out_nightly = work / "nightly_report"

    # 1. Build all 7 clips at 30 and 60 fps on synthetic Hero/Twin (14 entries).
    ok_a, man_a, _, errs_a = build.build_goldens(
        repo_root=ROOT, blender_path=blender, out_dir=out_a,
        fps_list="30,60", synthetic=True, save_blend=True,
    )
    check("synthetic golden build A succeeds (all 7 clips x 30/60 fps)", ok_a and not errs_a, errs_a)
    check("build A produced 14 golden entries with valid schema",
          man_a is not None and len(man_a["entries"]) == 14 and not common.validate_manifest(man_a),
          len(man_a["entries"]) if man_a else None)
    check("D-13 reference clips hook is 'belum ada' in manifest",
          man_a is not None and man_a["reference_clips"]["status"] == "belum ada",
          man_a["reference_clips"] if man_a else None)
    if man_a:
        blends_ok = all((out_a / e["blend_rel"]).is_file() for e in man_a["entries"].values())
        metrics_ok = all((out_a / e["metrics_rel"]).is_file() for e in man_a["entries"].values())
        check("every golden wrote .blend and .metrics.json outside the repo", blends_ok and metrics_ok)

    # 2. Rebuild a second time on the same commit -> deterministic hashes (0 changed).
    ok_b, man_b, _, errs_b = build.build_goldens(
        repo_root=ROOT, blender_path=blender, out_dir=out_b,
        fps_list="30,60", synthetic=True, save_blend=False,
    )
    check("synthetic golden build B succeeds", ok_b and not errs_b, errs_b)
    if man_a and man_b:
        rep_same = compare.compare_manifests(man_a, man_b)
        check("two builds on the same commit give 100 % identical hashes (deterministic)",
              rep_same["ok"] and rep_same["counts"]["unchanged"] == 14 and rep_same["counts"]["changed"] == 0,
              rep_same["counts"])

    # 3. Seeded change (--fault walk-stride) makes compare report walk goldens as changed, dance unchanged.
    ok_f, man_f, _, errs_f = build.build_goldens(
        repo_root=ROOT, blender_path=blender, out_dir=out_fault,
        clips="walk_in_place,walk_forward,dance_128", fps_list="30",
        faults=["walk-stride"], synthetic=True, save_blend=False,
    )
    check("faulted build (--fault walk-stride) completes cleanly", ok_f and not errs_f, errs_f)
    if man_a and man_f:
        subset_base = common.make_manifest(
            {k: man_a["entries"][k] for k in man_f["entries"]},
            repo_root=ROOT, blender_version=man_a["blender_version"], harness_commit="synthetic", fps_list=[30],
        )
        rep_fault = compare.compare_manifests(subset_base, man_f)
        changed_ids = sorted(item["id"] for item in rep_fault["changed"])
        check("--fault walk-stride makes compare report walk goldens as changed and dance unchanged",
              (not rep_fault["ok"])
              and changed_ids == ["hero/walk_forward_30fps", "hero/walk_in_place_30fps"]
              and rep_fault["unchanged"] == ["hero/dance_128_30fps"],
              {"changed": changed_ids, "unchanged": rep_fault["unchanged"]})
        walk_delta = next((c["metric_deltas"] for c in rep_fault["changed"] if "walk_in_place" in c["id"]), {})
        check("walk-stride compare report includes non-empty metric deltas", bool(walk_delta), walk_delta)

    # 4. Nightly hook entry script (tools/kyoushvi/golden/run.py) works in compare-only mode.
    base_manifest_file = out_a / "manifest.json"
    code_ok = golden_run.main([
        "--out", str(out_nightly), "--baseline", str(base_manifest_file), "--compare-only", str(out_b),
    ])
    check("golden/run.py exits 0 on identical build and writes report files",
          code_ok == 0 and (out_nightly / "compare_report.json").is_file()
          and (out_nightly / "compare_report.md").is_file(),
          code_ok)
    rep_json = json.loads((out_nightly / "compare_report.json").read_text(encoding="utf-8"))
    check("golden/run.py report JSON confirms ok=True and 14 unchanged",
          rep_json.get("ok") is True and rep_json["counts"]["unchanged"] == 14, rep_json["counts"])
finally:
    shutil.rmtree(work, ignore_errors=True)

failed = [name for name, ok in RESULTS if not ok]
print("p0_05_golden_synth_blender: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)), flush=True)
sys.exit(1 if failed else 0)
