# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-08 unit tests: scorecard & Phase 3 budgets as gate assertions + >20% regression gate (PERF-08).

Spec: docs/kyoushvi/specs/X-08.md. Finding: PERF-08.
Runs in --tier fast without opening a Blender window (uses a Python stand-in for blender.exe).

    python -m unittest tests/kyoushvi/x_08_budgets_test.py
"""
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RUNNER = ROOT / "tools" / "kyoushvi" / "bench" / "runner.py"

FAKE_BUDGET_BLENDER = textwrap.dedent('''
    """Stand-in for windowed blender.exe used by X-08 budget-gate unit tests."""
    import json, os, sys
    from pathlib import Path

    print("Blender 5.2.3 LTS (stand-in for X-08 tests)", flush=True)
    argv = sys.argv[1:]
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    out_dir = Path(extra[extra.index("--out") + 1]) if "--out" in extra else Path(".")
    out_dir.mkdir(parents=True, exist_ok=True)

    frames = []
    cases = []
    faults = []
    skip_preview = False
    i = 0
    while i < len(extra):
        tok = extra[i]
        if tok == "--frames" and i + 1 < len(extra):
            frames.extend(int(x) for x in extra[i + 1].split(",") if x.strip())
            i += 2
        elif tok == "--case" and i + 1 < len(extra):
            cases.append(extra[i + 1].split("=", 1)[0])
            i += 2
        elif tok == "--fault" and i + 1 < len(extra):
            faults.append(extra[i + 1])
            i += 2
        elif tok == "--skip-preview":
            skip_preview = True
            i += 1
        else:
            i += 1
    if not cases:
        cases = ["SYNTHETIC"]
    if not frames:
        frames = [450]

    origin = str(Path(os.environ.get("ANIMATE_HARNESS_ROOT", ".")) / "setup_wizard")
    print("RUN_ALL origin: %s" % origin, flush=True)
    print("HARNESS_ORIGIN: %s" % origin, flush=True)
    print("HARNESS_BLENDER: 5.2.3 LTS", flush=True)

    sleep_spring_ms = 0.0
    sleep_sidebar_ms = 0.0
    sleep_activity_ms = 0.0
    sleep_auto_ms = 0.0
    for f in faults:
        if f.startswith("sleep-spring:") or f.startswith("sleep:"):
            sleep_spring_ms += float(f.split(":", 1)[1])
        elif f.startswith("sleep-sidebar:"):
            sleep_sidebar_ms += float(f.split(":", 1)[1])
        elif f.startswith("sleep-activity:"):
            sleep_activity_ms += float(f.split(":", 1)[1])
        elif f.startswith("sleep-auto:"):
            sleep_auto_ms += float(f.split(":", 1)[1])

    names = {
        "WUTHERING_WAVES": ("Changli", "WUTHERING_WAVES"),
        "ARKNIGHTS_ENDFIELD": ("Yvonne", "ARKNIGHTS_ENDFIELD"),
        "NEVERNESS_TO_EVERNESS": ("Nanally", "NEVERNESS_TO_EVERNESS"),
        "SYNTHETIC": ("Hero", "SYNTHETIC"),
    }
    rows = []
    for key in cases:
        char, game = names.get(key, (key, key))
        for n in frames:
            rows.append({
                "character": char,
                "game": game,
                "frames": n,
                "make_spring_ms_per_frame": round(28.0 + sleep_spring_ms, 3),
                "auto_rebake_s": round(1.5 + (sleep_spring_ms * 0.15), 3),
                "make_walk_s": 2.4,
                "copy_motion_ms_per_frame": 25.0,
                "sidebar_draw_ms": round(1.8 + sleep_sidebar_ms, 3),
                "activity_draw_ms": round(0.45 + sleep_activity_ms, 3),
                "full_look_fps": 3.8,
                "smooth_full_look_fps": 19.2,
                "fast_preview_fps": 28.5 if char != "Nanally" else 15.8,
                "auto_switch_s": round(0.065 + (sleep_auto_ms / 1000.0), 4),
                "preview_450_s": None if skip_preview else 42.5,
                "setup_s": 44.0,
                "setup_longest_stall_s": 1.8,
                "vram_delta_mb": 650.0,
                "render_s_per_frame": 2.1,
            })

    (out_dir / "bench_raw.json").write_text(json.dumps({
        "blender_version": "5.2.3 LTS",
        "addon_origin": origin,
        "rows": rows,
    }, indent=2), encoding="utf-8")
    print("PASS fake X-08 bench measured %d rows" % len(rows), flush=True)
    sys.exit(0)
''')


class BudgetsTableAndGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="x08_unit_")
        self.addCleanup(self.temp.cleanup)
        self.tmp = Path(self.temp.name)

    def test_budget_table_covers_scorecard_and_phase3_with_sources(self):
        from tools.kyoushvi.bench import budgets

        self.assertTrue(len(budgets.BUDGETS) >= 10)
        ids = [b.id for b in budgets.BUDGETS]
        self.assertEqual(len(ids), len(set(ids)), "budget ids must be unique")

        by_metric = {b.metric: b for b in budgets.BUDGETS}
        # Exact ROADMAP-10 & STATUS.md thresholds (literals from spec)
        self.assertEqual(by_metric["sidebar_draw_ms"].limit, 3.0)
        self.assertEqual(by_metric["activity_draw_ms"].limit, 1.0)
        self.assertEqual(by_metric["auto_rebake_s"].limit, 2.0)
        self.assertEqual(by_metric["auto_switch_s"].limit, 0.3)
        self.assertEqual(by_metric["preview_450_s"].limit, 90.0)
        self.assertEqual(by_metric["smooth_full_look_fps"].limit, 15.0)
        self.assertEqual(by_metric["make_walk_s"].limit, 60.0)
        self.assertEqual(by_metric["setup_s"].limit, 180.0)
        self.assertEqual(by_metric["shader_redraw_globs"].limit, 0)
        self.assertEqual(by_metric["rig_panels_no_change_ms"].limit, 0.2)
        self.assertEqual(by_metric["setup_non_xiyag_stall_s"].limit, 2.0)

        for b in budgets.BUDGETS:
            self.assertIn(b.op, ("<=", "<", ">="))
            self.assertIn(b.tier, ("fast", "bench", "both"))
            self.assertTrue(b.source.strip(), "budget %s missing source row" % b.id)
            self.assertTrue(b.unit.strip(), "budget %s missing unit" % b.id)

        table_text = budgets.format_budget_table()
        self.assertIn("ROADMAP X-03", table_text)
        self.assertIn("ROADMAP X-02", table_text)
        self.assertIn("ROADMAP X-01", table_text)

    def test_check_row_and_check_gate_pass_clean_and_fail_every_violation(self):
        from tools.kyoushvi.bench import budgets

        clean_changli = {
            "character": "Changli",
            "game": "WUTHERING_WAVES",
            "frames": 450,
            "make_spring_ms_per_frame": 30.0,
            "auto_rebake_s": 12.0,
            "make_walk_s": 2.5,
            "copy_motion_ms_per_frame": 28.0,
            "sidebar_draw_ms": 1.9,
            "activity_draw_ms": 0.46,
            "full_look_fps": 3.8,
            "smooth_full_look_fps": 20.04,
            "fast_preview_fps": 29.5,
            "auto_switch_s": 0.075,
            "preview_450_s": 40.59,
            "setup_s": 52.5,
            "setup_longest_stall_s": 4.1,
            "vram_delta_mb": 629.0,
            "render_s_per_frame": 1.92,
            "fault": "",
        }
        checks = budgets.check_row(clean_changli, tier="bench")
        self.assertTrue(checks, "expected budget checks for Changli")
        self.assertEqual([c for c in checks if not c["ok"]], [], checks)

        # Nanally clean row (fast_preview_fps 15.6 is known gap; Smooth Full Look 17.43 >= 15 passes!)
        clean_nanally = dict(
            clean_changli,
            character="Nanally",
            game="NEVERNESS_TO_EVERNESS",
            smooth_full_look_fps=17.43,
            fast_preview_fps=15.63,
            preview_450_s=43.18,
            vram_delta_mb=947.0,
        )
        n_checks = budgets.check_row(clean_nanally, tier="bench")
        self.assertEqual([c for c in n_checks if not c["ok"]], [], n_checks)

        # Each violated budget MUST fail
        violations = [
            ("sidebar_draw_ms", 3.5),
            ("activity_draw_ms", 1.5),
            ("smooth_full_look_fps", 14.2),
            ("auto_switch_s", 0.35),
            ("preview_450_s", 95.0),
            ("setup_s", 195.0),
            ("make_walk_s", 65.0),
            ("vram_delta_mb", 3400.0),
            ("fast_preview_fps", 20.0),
        ]
        for metric, bad_val in violations:
            bad_row = dict(clean_changli, **{metric: bad_val})
            bad_checks = budgets.check_row(bad_row, tier="bench")
            failed_metrics = [c["metric"] for c in bad_checks if not c["ok"]]
            self.assertIn(metric, failed_metrics, "expected %s=%s to violate budget" % (metric, bad_val))

        # Synthetic 900-frame shot checks X-01 auto_rebake_s <= 2.0 s
        synth_ok = {
            "character": "Hero",
            "frames": 900,
            "sidebar_draw_ms": 1.65,
            "activity_draw_ms": 0.35,
            "rig_panels_no_change_ms": 0.03,
            "shader_redraw_globs": 0,
            "auto_rebake_s": 1.55,
            "auto_switch_s": 0.002,
            "make_walk_s": 0.25,
            "setup_non_xiyag_stall_s": 0.001,
        }
        self.assertEqual([c for c in budgets.check_row(synth_ok, tier="fast") if not c["ok"]], [])
        synth_bad = dict(synth_ok, auto_rebake_s=2.45)
        self.assertIn("auto_rebake_s", [c["metric"] for c in budgets.check_row(synth_bad, tier="fast") if not c["ok"]])

        # Combined gate fails on > 20% regression even when absolute budget still passes
        regressed = dict(clean_changli, sidebar_draw_ms=2.95, make_spring_ms_per_frame=42.0)
        verdict = budgets.check_gate([regressed], [clean_changli], tier="bench", rel_threshold=0.20)
        self.assertFalse(verdict["ok"])
        self.assertEqual(verdict["budget_failures"], [])
        self.assertTrue(any(r["metric"] == "make_spring_ms_per_frame" for r in verdict["regressions"]))

        # Saturated WDDM 0.0 MiB legacy baseline does not false-alarm on a healthy 629 MiB reading,
        # while a real positive baseline (947 -> 1300 MiB) still flags > 20% regression.
        saturated_prev = dict(clean_changli, vram_delta_mb=0.0)
        v_sat = budgets.check_gate([clean_changli], [saturated_prev], tier="bench", rel_threshold=0.20)
        self.assertTrue(v_sat["ok"], v_sat)
        vram_reg = dict(clean_nanally, vram_delta_mb=1300.0)
        v_vreg = budgets.check_gate([vram_reg], [clean_nanally], tier="bench", rel_threshold=0.20)
        self.assertFalse(v_vreg["ok"])
        self.assertTrue(any(r["metric"] == "vram_delta_mb" for r in v_vreg["regressions"]))

    def test_fault_parser_and_budget_faults(self):
        from tools.kyoushvi.bench import budgets
        from tools.kyoushvi.bench import common as bcommon

        self.assertEqual(bcommon.parse_faults(["sleep-activity:5"]), [("sleep-activity", 5.0)])
        self.assertEqual(bcommon.parse_faults(["sleep-auto:350"]), [("sleep-auto", 350.0)])
        self.assertEqual(bcommon.parse_faults(["budget:sidebar_draw_ms"]), [("budget", "sidebar_draw_ms")])
        self.assertEqual(
            bcommon.parse_faults(["break-budget:smooth_full_look_fps=8.5"]),
            [("budget", "smooth_full_look_fps=8.5")],
        )
        self.assertEqual(
            bcommon.format_faults([("sleep-spring", 50.0), ("budget", "sidebar_draw_ms")]),
            "sleep-spring:50,budget:sidebar_draw_ms",
        )
        with self.assertRaises(ValueError):
            bcommon.parse_faults(["budget:not_a_real_metric"])
        with self.assertRaises(ValueError):
            bcommon.parse_faults(["budget:sidebar_draw_ms=nope"])

        row = {"character": "Changli", "frames": 450, "sidebar_draw_ms": 1.5, "smooth_full_look_fps": 19.5}
        mutated = budgets.apply_budget_faults(row, [("budget", "sidebar_draw_ms"), ("budget", "smooth_full_look_fps=9")])
        self.assertGreater(mutated["sidebar_draw_ms"], 3.0)
        self.assertEqual(mutated["smooth_full_look_fps"], 9.0)

    def test_csv_header_migration_from_p0_08_21_columns(self):
        from tools.kyoushvi.bench import common as bcommon

        csv_path = self.tmp / "legacy_bench.csv"
        old_cols = (
            "timestamp,commit,commit_short,branch,dirty,blender_version,character,game,frames,"
            "make_spring_ms_per_frame,auto_rebake_s,make_walk_s,copy_motion_ms_per_frame,"
            "sidebar_draw_ms,full_look_fps,fast_preview_fps,setup_s,setup_longest_stall_s,"
            "vram_delta_mb,render_s_per_frame,fault\n"
        )
        old_row = (
            "2026-11-28T16:22:15+07:00,4bfed16e,4bfed16,ky/L-bench,0,5.2.3 LTS,Changli,WUTHERING_WAVES,450,"
            "34.056,12.215,5.6996,34.86,2.639,3.45,29.75,52.54,4.141,0.0,5.41,\n"
        )
        csv_path.write_text(old_cols + old_row, encoding="utf-8")

        new_row = {
            "timestamp": "2026-11-29T02:30:00+07:00",
            "commit": "56baca7",
            "commit_short": "56baca7",
            "branch": "ky/L-budgets",
            "dirty": "0",
            "blender_version": "5.2.3 LTS",
            "character": "Changli",
            "game": "WUTHERING_WAVES",
            "frames": 450,
            "make_spring_ms_per_frame": 31.0,
            "auto_rebake_s": 11.8,
            "make_walk_s": 2.6,
            "copy_motion_ms_per_frame": 29.0,
            "sidebar_draw_ms": 1.8,
            "activity_draw_ms": 0.45,
            "full_look_fps": 3.7,
            "smooth_full_look_fps": 19.5,
            "fast_preview_fps": 29.4,
            "auto_switch_s": 0.072,
            "preview_450_s": 41.2,
            "setup_s": 50.0,
            "setup_longest_stall_s": 4.0,
            "vram_delta_mb": 620.0,
            "render_s_per_frame": 1.95,
            "fault": "",
        }
        bcommon.append_csv_rows(csv_path, [new_row])
        rows = bcommon.read_csv_rows(csv_path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["commit_short"], "4bfed16")
        self.assertEqual(rows[0]["make_spring_ms_per_frame"], "34.056")
        self.assertEqual(rows[0]["smooth_full_look_fps"], "")
        self.assertEqual(rows[1]["commit_short"], "56baca7")
        self.assertEqual(rows[1]["smooth_full_look_fps"], "19.5")
        self.assertEqual(rows[1]["activity_draw_ms"], "0.45")

    def test_runner_asserts_budgets_and_fails_on_seeded_budget_or_regression(self):
        fake_blender = self.tmp / "fake_budget_blender.py"
        fake_blender.write_text(FAKE_BUDGET_BLENDER, encoding="utf-8")
        lock_dir = self.tmp / ".gpu.lock"
        csv_path = self.tmp / "bench.csv"
        out_dir = self.tmp / "out"

        cmd_base = [
            sys.executable, str(RUNNER),
            "--blender", str(fake_blender),
            "--root", str(ROOT),
            "--out", str(out_dir),
            "--csv", str(csv_path),
            "--lock-path", str(lock_dir),
            "--synthetic",
            "--quick",
        ]

        # 1. Seeded broken budget fails EVEN WITH NO PRIOR BASELINE CSV (proves budget assertion, not just diff)
        done_budget = subprocess.run(
            cmd_base + ["--fault", "budget:sidebar_draw_ms", "--no-append"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertNotEqual(done_budget.returncode, 0, done_budget.stdout + done_budget.stderr)
        self.assertIn("FAIL X-08 budget", done_budget.stdout + done_budget.stderr)
        self.assertIn("sidebar_draw_ms", done_budget.stdout + done_budget.stderr)
        self.assertFalse(lock_dir.exists())

        # 2. Seeded real timing fault breaking activity budget (sleep-activity:5 -> 5.45 ms > 1.0 ms)
        done_act = subprocess.run(
            cmd_base + ["--fault", "sleep-activity:5", "--no-append"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertNotEqual(done_act.returncode, 0, done_act.stdout + done_act.stderr)
        self.assertIn("activity_draw_ms", done_act.stdout + done_act.stderr)

        # 3. Clean run passes all budgets and writes CSV
        done_ok = subprocess.run(cmd_base, capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(done_ok.returncode, 0, done_ok.stdout + done_ok.stderr)
        self.assertIn("PASS X-08 budget", done_ok.stdout)
        report = json.loads((out_dir / "bench_report.json").read_text(encoding="utf-8"))
        self.assertTrue(report["ok"])
        self.assertEqual(report["budget_failures"], [])

        # 4. Seeded regression (--fault sleep:50) fails against the clean CSV row
        done_reg = subprocess.run(
            cmd_base + ["--fault", "sleep:50", "--no-append"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertNotEqual(done_reg.returncode, 0, done_reg.stdout + done_reg.stderr)
        self.assertIn("FAIL P0-08 regression", done_reg.stdout + done_reg.stderr)
        self.assertIn("make_spring_ms_per_frame", done_reg.stdout + done_reg.stderr)


if __name__ == "__main__":
    unittest.main()
