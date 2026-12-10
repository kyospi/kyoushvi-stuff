#!/usr/bin/env python3
# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""CLI for the Animate P0-07 visual review pack (ROADMAP-10 P0-07, SETUP-06, PRODUCT-07).

Builds per-change visual review packs outside the repo (default E:/Keshii/Dev/test-runs/review/<change>):
- contact sheet (front, 3/4, face) + short turntable + 3 s Material Preview 540x960 playblasts
  on 3 reference characters (Changli, Yvonne, Nanally; harness results opened read-only)
- black/magenta pixel gate (missing textures / black shaders fail)
- CIEDE2000 & SSIM against a signed baseline (first run creates it unsigned)
- static offline HTML index (`index.html`) with Approve/Reject buttons writing `decision.json`

Examples (Windows):
    python tools/kyoushvi/review/pack.py --change walk-v2 --features walk
    python tools/kyoushvi/review/pack.py --change jonn-check --cases WUTHERING_WAVES --force-jonn --skip-playblasts
    python tools/kyoushvi/review/pack.py --sign-baseline --from E:/Keshii/Dev/test-runs/review/walk-v2
    python tools/kyoushvi/review/pack.py --serve E:/Keshii/Dev/test-runs/review/walk-v2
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
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.kyoushvi.review import (  # noqa: E402
    DEFAULT_BASELINE_DIR,
    DEFAULT_CASES,
    DEFAULT_FEATURES,
    DEFAULT_REVIEW_OUT_BASE,
    baseline,
    decision,
    html_index,
    metrics,
)
from tools.kyoushvi.windowed import common as wcommon  # noqa: E402
from tools.kyoushvi.windowed.lock import GpuLock, default_lock_path  # noqa: E402

WORKER_SCRIPT = Path(__file__).resolve().parent / "capture_worker.py"
_RUN_ALL_ORIGIN_RE = re.compile(r"^RUN_ALL origin:\s*(.+?)\s*$", re.M)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Build or sign an Animate P0-07 visual review pack outside the repo."
    )
    parser.add_argument("--change", default=None, help="Change identifier (output: test-runs/review/<change>)")
    parser.add_argument(
        "--features",
        nargs="+",
        default=None,
        help="Affected feature names for 3 s 540x960 playblasts (comma or space separated; default: walk)",
    )
    parser.add_argument(
        "--cases",
        nargs="+",
        default=None,
        help="P0-04 harness case keys (default: WUTHERING_WAVES ARKNIGHTS_ENDFIELD NEVERNESS_TO_EVERNESS)",
    )
    parser.add_argument("--out", default=None, help="Override output folder (outside repo)")
    parser.add_argument(
        "--baseline",
        default=str(DEFAULT_BASELINE_DIR),
        help="Baseline folder path (default: E:/Keshii/Dev/test-runs/review/_baseline)",
    )
    parser.add_argument("--harness-dir", default=None, help="P0-04 harness output directory (read-only)")
    parser.add_argument("--blender", default=None, help="Blender executable (default: $BLENDER or Blender 5.2)")
    parser.add_argument("--root", default=str(ROOT), help="Checkout root to load add-on from")
    parser.add_argument("--force-jonn", action="store_true", help="Apply Jonn shader to WuWa character(s) in memory")
    parser.add_argument("--jonn-blend", default="", help="Optional path to JONN_WW_SHADER*.blend")
    parser.add_argument("--skip-turntable", action="store_true", help="Skip 3 s turntable capture")
    parser.add_argument("--skip-playblasts", action="store_true", help="Skip 3 s feature playblast captures")
    parser.add_argument("--seconds", type=float, default=3.0, help="Playblast length in seconds (default 3.0)")
    parser.add_argument(
        "--turntable-seconds", type=float, default=3.0, help="Turntable length in seconds (default 3.0)"
    )
    parser.add_argument(
        "--max-black-share",
        type=float,
        default=metrics.DEFAULT_MAX_BLACK_SHARE,
        help="Pixel gate max near-black share on silhouette (default %.2f)" % metrics.DEFAULT_MAX_BLACK_SHARE,
    )
    parser.add_argument(
        "--max-magenta-share",
        type=float,
        default=metrics.DEFAULT_MAX_MAGENTA_SHARE,
        help="Pixel gate max magenta share on silhouette (default %.3f)" % metrics.DEFAULT_MAX_MAGENTA_SHARE,
    )
    parser.add_argument("--timeout", type=float, default=900.0, help="Per-character Blender timeout in seconds")
    parser.add_argument("--lock-path", default=None, help="Override shared GPU lock directory")
    parser.add_argument("--lock-timeout", type=float, default=1800.0, help="Seconds to wait for GPU lock")

    # Utility submodes
    parser.add_argument("--sign-baseline", action="store_true", help="Sign the baseline folder")
    parser.add_argument("--from", dest="from_pack", default=None, help="Pack folder to seed & sign the baseline from")
    parser.add_argument("--signer", default="Kyoushvi", help="Signer name stored in baseline.json")
    parser.add_argument("--serve", default=None, help="Serve an existing pack folder on 127.0.0.1 for 1-click save")
    parser.add_argument("--port", type=int, default=8765, help="Port for --serve (default 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Do not launch browser with --serve")
    return parser.parse_args(argv)


def _normalize_features(raw_features):
    if not raw_features:
        return list(DEFAULT_FEATURES)
    out = []
    for item in raw_features:
        for part in str(item).split(","):
            token = part.strip()
            if token and token not in out:
                out.append(token)
    return out or list(DEFAULT_FEATURES)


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
    match = _RUN_ALL_ORIGIN_RE.search(text)
    if match:
        return match.group(1).strip()
    return wcommon.parse_worker_log(text).get("addon_origin")


def _run_capture_character(
    *,
    blender,
    root,
    harness_dir,
    case_key,
    character_name,
    blend_path,
    out_dir,
    features,
    args,
):
    profile_dir = Path(tempfile.mkdtemp(prefix="animate_review_profile_"))
    try:
        resolved_lock = default_lock_path(args.lock_path)
        extra_env = {
            "ANIMATE_WINDOWED_SCRIPT": str(WORKER_SCRIPT),
            "ANIMATE_GPU_LOCK": str(resolved_lock),
            "KYOUSHVI_TEST_RUNS": str(harness_dir),
        }
        env = wcommon.isolated_blender_env(profile_dir, root, extra=extra_env)
        script_args = [
            "--case-key", case_key,
            "--character", character_name,
            "--blend", str(blend_path),
            "--out", str(out_dir),
            "--features", ",".join(features),
            "--seconds", str(args.seconds),
            "--turntable-seconds", str(args.turntable_seconds),
        ]
        if args.force_jonn and case_key.startswith(("WUTHERING_WAVES", "WUWA")):
            script_args.append("--force-jonn")
            if args.jonn_blend:
                script_args.extend(["--jonn-blend", args.jonn_blend])
        if args.skip_turntable:
            script_args.append("--skip-turntable")
        if args.skip_playblasts:
            script_args.append("--skip-playblasts")

        cmd = wcommon.windowed_blender_command(
            blender, WORKER_SCRIPT, script_args=script_args, geometry=(0, 0, 1280, 900)
        )
        log_path = out_dir / ("capture_%s.log" % character_name)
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
        errors = []
        if timed_out:
            errors.append("timed out after %.1f s" % elapsed)
        pref_file = Path(env["BLENDER_USER_CONFIG"]) / "userpref.blend"
        if pref_file.exists():
            errors.append("userpref.blend was written inside %s" % env["BLENDER_USER_CONFIG"])
        origin = _extract_origin(text)
        if origin:
            ok_origin, detail = wcommon.verify_addon_origin(origin, root)
            if not ok_origin:
                errors.append(detail)
        if code != 0:
            errors.append("Blender exited with code %s (see %s)" % (code, log_path))

        worker_json = out_dir / ("worker_%s.json" % character_name)
        if not worker_json.is_file():
            errors.append("worker did not write %s" % worker_json.name)
            return None, errors
        return json.loads(worker_json.read_text(encoding="utf-8")), errors
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)


def _aggregate_pixel_gate(view_gates):
    """Aggregate per-view pixel gates; full-body views ('front', 'three_quarter') gate pass/fail."""
    gating_views = [v for v in ("front", "three_quarter") if v in view_gates] or list(view_gates)
    if not gating_views:
        return {
            "passed": False,
            "black_share": 0.0,
            "magenta_share": 0.0,
            "mask_pixels": 0,
            "reason": "no rendered views to inspect",
            "views": {},
        }
    worst_black = max(view_gates[v]["black_share"] for v in gating_views)
    worst_magenta = max(view_gates[v]["magenta_share"] for v in gating_views)
    min_mask = min(view_gates[v]["mask_pixels"] for v in gating_views)
    failed_reasons = [
        "%s: %s" % (v, view_gates[v]["reason"]) for v in gating_views if not view_gates[v]["passed"]
    ]
    return {
        "passed": not failed_reasons,
        "black_share": round(worst_black, 5),
        "magenta_share": round(worst_magenta, 5),
        "mask_pixels": int(min_mask),
        "reason": "ok" if not failed_reasons else "; ".join(failed_reasons),
        "views": view_gates,
    }


def _aggregate_baseline_diff(char_name, comparisons):
    prefix = "%s/" % char_name
    matched = [val for key, val in comparisons.items() if key.startswith(prefix)]
    if not matched:
        return {"mean_delta_e": None, "p95_delta_e": None, "changed_share": None, "ssim": None, "views": {}}
    return {
        "mean_delta_e": round(sum(v["mean_delta_e"] for v in matched) / len(matched), 4),
        "p95_delta_e": round(max(v["p95_delta_e"] for v in matched), 4),
        "changed_share": round(sum(v["changed_share"] for v in matched) / len(matched), 4),
        "ssim": round(sum(v["ssim"] for v in matched) / len(matched), 5),
        "views": {key[len(prefix):]: val for key, val in comparisons.items() if key.startswith(prefix)},
    }


def _cmd_sign_baseline(args):
    bdir = Path(args.baseline).resolve()
    from_images = None
    source_change = args.change
    git_info = wcommon.git_stamp(Path(args.root).resolve())
    bver = None
    if args.from_pack:
        pack_dir = Path(args.from_pack).resolve()
        metrics_file = pack_dir / "review_metrics.json"
        if not metrics_file.is_file():
            print("FAIL sign-baseline: %s not found" % metrics_file, flush=True)
            return 1
        data = json.loads(metrics_file.read_text(encoding="utf-8"))
        source_change = source_change or data.get("change") or pack_dir.name
        git_info = data.get("git") or git_info
        bver = data.get("blender_version")
        from_images = {}
        for ch in data.get("characters", []):
            cname = ch["character"]
            for vname, rel in (ch.get("views") or {}).items():
                p = pack_dir / rel
                if p.is_file():
                    from_images["%s/%s" % (cname, vname)] = p
    manifest = baseline.sign_baseline(
        bdir,
        signer=args.signer,
        source_change=source_change,
        from_images=from_images,
        git_info=git_info,
        blender_version=bver,
    )
    print("PASS baseline signed: %s by %s (%d images)" % (
        bdir, manifest["signed_by"], len(manifest["images"])
    ), flush=True)
    return 0


def _cmd_serve(args):
    pack_dir = Path(args.serve).resolve()
    if not (pack_dir / "index.html").is_file():
        print("FAIL serve: index.html not found in %s" % pack_dir, flush=True)
        return 1
    server = decision.make_server(pack_dir, host="127.0.0.1", port=args.port)
    url = "http://127.0.0.1:%d/index.html" % server.server_address[1]
    print("Serving review pack at %s (Ctrl+C to stop)" % url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped review pack server.", flush=True)
    finally:
        server.server_close()
    return 0


def build_pack(args):
    root = Path(args.root).resolve()
    change = args.change
    if not change:
        if args.out:
            change = Path(args.out).name
        else:
            change = "review-%s" % datetime.date.today().isoformat()

    out_dir = Path(args.out).resolve() if args.out else (DEFAULT_REVIEW_OUT_BASE / change).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    baseline_dir = Path(args.baseline).resolve()
    features = _normalize_features(args.features)
    case_keys = list(args.cases) if args.cases else list(DEFAULT_CASES)

    blender = args.blender or os.environ.get("BLENDER") or wcommon.DEFAULT_BLENDER
    if not Path(blender).is_file():
        print("FAIL review pack: Blender not found at %s" % blender, flush=True)
        return 2

    harness_dir = wcommon.find_harness_dir(root, explicit=args.harness_dir)
    resolved, missing = wcommon.resolve_character_blends(case_keys, harness_dir)
    if missing:
        for item in missing:
            print("FAIL review pack: missing harness character: %s" % item, flush=True)
        return 1

    bver = wcommon.blender_version_from_cli(blender)
    git_info = wcommon.git_stamp(root)
    started_all = time.monotonic()

    characters = []
    capture_errors = []
    image_map = {}

    for key in case_keys:
        cname = wcommon.ALL_CASES[key]["character"]
        wdata, errs = _run_capture_character(
            blender=blender,
            root=root,
            harness_dir=harness_dir,
            case_key=key,
            character_name=cname,
            blend_path=resolved[key],
            out_dir=out_dir,
            features=features,
            args=args,
        )
        if errs:
            for err in errs:
                capture_errors.append("%s: %s" % (cname, err))
                print("FAIL review pack %s: %s" % (cname, err), flush=True)
        if wdata is None:
            characters.append({
                "key": key,
                "character": cname,
                "game": key,
                "views": {},
                "contact_sheet": None,
                "turntable": None,
                "playblasts": {},
                "pixel_gate": _aggregate_pixel_gate({}),
                "baseline_diff": _aggregate_baseline_diff(cname, {}),
            })
            continue

        view_gates = {}
        for vname, rel in sorted((wdata.get("views") or {}).items()):
            vpath = out_dir / rel
            if vpath.is_file():
                view_gates[vname] = metrics.evaluate_pixel_gate_file(
                    vpath,
                    max_black_share=args.max_black_share,
                    max_magenta_share=args.max_magenta_share,
                )
                image_map["%s/%s" % (cname, vname)] = vpath

        wdata["pixel_gate"] = _aggregate_pixel_gate(view_gates)
        characters.append(wdata)

    base_result = baseline.compare_or_seed(
        out_dir,
        baseline_dir,
        image_map,
        change=change,
        git_info=git_info,
        blender_version=bver,
    )
    comparisons = base_result.get("comparisons") or {}
    for ch in characters:
        ch["baseline_diff"] = _aggregate_baseline_diff(ch["character"], comparisons)
        pg = ch["pixel_gate"]
        bd = ch["baseline_diff"]
        tag = "PASS" if pg["passed"] else "FAIL"
        print(
            "%s pixel_gate %s: black=%.1f%% magenta=%.1f%% dE2000=%s SSIM=%s (%s)" % (
                tag,
                ch["character"],
                pg["black_share"] * 100.0,
                pg["magenta_share"] * 100.0,
                "%.2f" % bd["mean_delta_e"] if bd["mean_delta_e"] is not None else "-",
                "%.4f" % bd["ssim"] if bd["ssim"] is not None else "-",
                pg["reason"],
            ),
            flush=True,
        )

    pixel_gate_passed = bool(characters) and all(ch["pixel_gate"]["passed"] for ch in characters)
    integrity_ok = not base_result.get("integrity_errors")
    report = {
        "schema": 1,
        "change": change,
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "elapsed_seconds": round(time.monotonic() - started_all, 2),
        "git": git_info,
        "blender_version": bver,
        "harness_dir": str(harness_dir),
        "out_dir": str(out_dir),
        "features": features,
        "force_jonn": bool(args.force_jonn),
        "pixel_gate_passed": pixel_gate_passed,
        "capture_errors": capture_errors,
        "baseline": {
            "status": base_result["status"],
            "signed": base_result["signed"],
            "signed_by": base_result.get("signed_by"),
            "signed_at": base_result.get("signed_at"),
            "source_change": base_result.get("source_change"),
            "baseline_dir": base_result["baseline_dir"],
            "integrity_errors": base_result.get("integrity_errors") or [],
        },
        "characters": characters,
    }
    report["layout_budget"] = html_index.layout_budget(report)

    (out_dir / "review_metrics.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    index_path = html_index.write_index(out_dir, report)
    print(
        "REVIEW_PACK change=%s index=%s pixel_gate=%s baseline=%s screens=%.2f elapsed=%.1fs" % (
            change,
            index_path,
            "PASS" if pixel_gate_passed else "FAIL",
            base_result["status"],
            report["layout_budget"]["estimated_screens_800px"],
            report["elapsed_seconds"],
        ),
        flush=True,
    )
    if capture_errors or not pixel_gate_passed or not integrity_ok:
        return 1
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args(argv)
    if args.serve:
        return _cmd_serve(args)
    if args.sign_baseline:
        return _cmd_sign_baseline(args)
    return build_pack(args)


if __name__ == "__main__":
    sys.exit(main())
