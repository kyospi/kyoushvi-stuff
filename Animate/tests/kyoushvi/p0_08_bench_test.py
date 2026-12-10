# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-08 unit tests: CSV history, regression flagging on 50 ms sleep, GPU lock, isolation, and run_all --tier bench.

Spec: docs/kyoushvi/specs/P0-08.md. Findings: PERF-08, ENG-13, PERF-10, SETUP-14.
Runs in --tier fast without opening a Blender window (uses a Python stand-in for blender.exe).

    python -m unittest tests/kyoushvi/p0_08_bench_test.py
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RUN_ALL = ROOT / "tools" / "kyoushvi" / "run_all.py"
RUNNER = ROOT / "tools" / "kyoushvi" / "bench" / "runner.py"


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FAKE_BENCH_BLENDER = textwrap.dedent('''
    """Stand-in for windowed blender.exe used by P0-08 unit tests."""
    import json, os, sys
    from pathlib import Path

    print("Blender 5.2.3 LTS (stand-in for P0-08 tests)", flush=True)
    argv = sys.argv[1:]
    if "--background" in argv or "-b" in argv:
        print("FAIL bench Blender must never receive --background", flush=True)
        sys.exit(1)
    if "--enable-event-simulate" not in argv or "--factory-startup" not in argv:
        print("FAIL missing windowed startup flags", flush=True)
        sys.exit(1)
    lock_path = os.environ.get("ANIMATE_GPU_LOCK", "")
    if lock_path and not Path(lock_path).is_dir():
        print("FAIL GPU lock was not held while bench Blender ran: %s" % lock_path, flush=True)
        sys.exit(1)
    user_cfg = os.environ.get("BLENDER_USER_CONFIG", "")
    if not user_cfg or not Path(user_cfg).is_dir():
        print("FAIL missing isolated BLENDER_USER_CONFIG", flush=True)
        sys.exit(1)

    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    out_dir = Path(extra[extra.index("--out") + 1]) if "--out" in extra else Path(".")
    out_dir.mkdir(parents=True, exist_ok=True)

    frames = []
    cases = []
    faults = []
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
        else:
            i += 1
    if not cases:
        cases = ["SYNTHETIC"]
    if not frames:
        frames = [450]

    origin = os.environ.get("FAKE_ORIGIN", str(Path(os.environ.get("ANIMATE_HARNESS_ROOT", ".")) / "setup_wizard"))
    print("RUN_ALL origin: %s" % origin, flush=True)
    print("HARNESS_ORIGIN: %s" % origin, flush=True)
    print("HARNESS_BLENDER: 5.2.3 LTS", flush=True)

    mode = os.environ.get("FAKE_MODE", "pass")
    if mode == "write_userpref":
        (Path(user_cfg) / "userpref.blend").write_bytes(b"FAKE")

    sleep_spring_ms = 0.0
    sleep_sidebar_ms = 0.0
    for f in faults:
        if f.startswith("sleep-spring:"):
            sleep_spring_ms += float(f.split(":", 1)[1])
        elif f.startswith("sleep:"):
            sleep_spring_ms += float(f.split(":", 1)[1])
        elif f.startswith("sleep-sidebar:"):
            sleep_sidebar_ms += float(f.split(":", 1)[1])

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
                "make_spring_ms_per_frame": round(12.5 + sleep_spring_ms, 3),
                "auto_rebake_s": round(1.4 + (sleep_spring_ms * 0.15), 3),
                "make_walk_s": 0.18,
                "copy_motion_ms_per_frame": 16.2,
                "sidebar_draw_ms": round(1.8 + sleep_sidebar_ms, 3),
                "full_look_fps": 6.4,
                "fast_preview_fps": 34.2,
                "setup_s": 46.5,
                "setup_longest_stall_s": 1.1,
                "vram_delta_mb": 520.0,
                "render_s_per_frame": 2.35,
            })

    (out_dir / "bench_raw.json").write_text(json.dumps({
        "blender_version": "5.2.3 LTS",
        "addon_origin": origin,
        "rows": rows,
    }, indent=2), encoding="utf-8")
    print("PASS fake bench measured %d rows" % len(rows), flush=True)
    sys.exit(0)
''')


class BenchInfraTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p0_08_")
        self.addCleanup(self.temp.cleanup)
        self.tmp = Path(self.temp.name)

    def test_fault_parser_accepts_sleep_specs_and_rejects_bad(self):
        from tools.kyoushvi.bench import common as bcommon

        self.assertEqual(bcommon.parse_faults(["sleep:50"]), [("sleep-spring", 50.0)])
        self.assertEqual(
            bcommon.parse_faults(["sleep-spring:50", "sleep-sidebar:25.5"]),
            [("sleep-spring", 50.0), ("sleep-sidebar", 25.5)],
        )
        self.assertEqual(bcommon.parse_faults("sleep-walk:50,sleep-copy:10"), [("sleep-walk", 50.0), ("sleep-copy", 10.0)])
        with self.assertRaises(ValueError):
            bcommon.parse_faults(["bogus:50"])
        with self.assertRaises(ValueError):
            bcommon.parse_faults(["sleep:-5"])
        with self.assertRaises(ValueError):
            bcommon.parse_faults(["sleep:notanumber"])

    def test_csv_append_history_and_regression_detection(self):
        from tools.kyoushvi.bench import common as bcommon

        csv_path = self.tmp / "bench.csv"
        base_row = {
            "timestamp": "2026-11-28T13:00:00+07:00",
            "commit": "1111111111111111111111111111111111111111",
            "commit_short": "1111111",
            "branch": "ky/L-bench",
            "dirty": "0",
            "blender_version": "5.2.3 LTS",
            "character": "Changli",
            "game": "WUTHERING_WAVES",
            "frames": 450,
            "make_spring_ms_per_frame": 12.0,
            "auto_rebake_s": 1.35,
            "make_walk_s": 0.16,
            "copy_motion_ms_per_frame": 15.5,
            "sidebar_draw_ms": 1.85,
            "full_look_fps": 6.2,
            "fast_preview_fps": 33.5,
            "setup_s": 48.4,
            "setup_longest_stall_s": 1.05,
            "vram_delta_mb": 510.0,
            "render_s_per_frame": 2.2,
            "fault": "",
        }
        bcommon.append_csv_rows(csv_path, [base_row])
        rows = bcommon.read_csv_rows(csv_path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["character"], "Changli")
        self.assertEqual(rows[0]["frames"], "450")

        # Small noise within tolerance -> 0 regressions
        noisy_row = dict(base_row, commit_short="2222222", make_spring_ms_per_frame=12.8, sidebar_draw_ms=2.05)
        prev = bcommon.find_previous_row(rows, "Changli", 450)
        self.assertIsNotNone(prev)
        self.assertEqual(bcommon.compare_against_previous(noisy_row, prev), [])

        # Injected 50 ms sleep in spring -> flagged as regression (P0-08 / ENG-13)
        reg_spring = dict(base_row, commit_short="3333333", make_spring_ms_per_frame=62.0, fault="sleep-spring:50")
        regs = bcommon.compare_against_previous(reg_spring, prev)
        self.assertTrue(any(r["metric"] == "make_spring_ms_per_frame" for r in regs), regs)

        # Injected 50 ms sleep in sidebar -> flagged as regression
        reg_sidebar = dict(base_row, sidebar_draw_ms=51.85, fault="sleep-sidebar:50")
        regs_sb = bcommon.compare_against_previous(reg_sidebar, prev)
        self.assertTrue(any(r["metric"] == "sidebar_draw_ms" for r in regs_sb), regs_sb)

        # Injected 50 ms sleep in walk -> flagged as regression
        reg_walk = dict(base_row, make_walk_s=0.21, fault="sleep-walk:50")
        regs_wk = bcommon.compare_against_previous(reg_walk, prev)
        self.assertTrue(any(r["metric"] == "make_walk_s" for r in regs_wk), regs_wk)

        # FPS drop > 20% and above floor -> flagged as regression
        reg_fps = dict(base_row, fast_preview_fps=20.0)
        regs_fps = bcommon.compare_against_previous(reg_fps, prev)
        self.assertTrue(any(r["metric"] == "fast_preview_fps" for r in regs_fps), regs_fps)

        # Appending a faulted row does not poison baseline lookup (exclude_faulted=True)
        bcommon.append_csv_rows(csv_path, [reg_spring])
        rows2 = bcommon.read_csv_rows(csv_path)
        self.assertEqual(len(rows2), 2)
        clean_prev = bcommon.find_previous_row(rows2, "Changli", 450, exclude_faulted=True)
        self.assertEqual(clean_prev["commit_short"], "1111111")

    def test_runner_writes_csv_flags_50ms_sleep_and_enforces_invariants(self):
        fake_blender = self.tmp / "fake_bench_blender.py"
        fake_blender.write_text(FAKE_BENCH_BLENDER, encoding="utf-8")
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
        # 1. Baseline clean run writes CSV row and exits 0
        done1 = subprocess.run(cmd_base, capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(done1.returncode, 0, done1.stdout + done1.stderr)
        self.assertTrue(csv_path.is_file())
        self.assertFalse(lock_dir.exists())

        from tools.kyoushvi.bench import common as bcommon

        rows1 = bcommon.read_csv_rows(csv_path)
        self.assertEqual(len(rows1), 1)
        self.assertEqual(rows1[0]["character"], "Hero")
        self.assertEqual(rows1[0]["frames"], "450")
        self.assertEqual(rows1[0]["blender_version"], "5.2.3 LTS")

        # 2. Second run with injected 50 ms sleep MUST fail (exit 1) and flag regression against previous row
        done_fault = subprocess.run(
            cmd_base + ["--fault", "sleep:50"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertNotEqual(done_fault.returncode, 0, done_fault.stdout + done_fault.stderr)
        self.assertIn("regression", (done_fault.stdout + done_fault.stderr).lower())
        self.assertIn("make_spring_ms_per_frame", done_fault.stdout + done_fault.stderr)
        self.assertFalse(lock_dir.exists())

        # 3. userpref.blend written fails the runner
        env_pref = dict(os.environ, FAKE_MODE="write_userpref")
        done_pref = subprocess.run(cmd_base + ["--no-append"], env=env_pref, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(done_pref.returncode, 0, done_pref.stdout + done_pref.stderr)
        self.assertIn("userpref.blend", done_pref.stdout + done_pref.stderr)
        self.assertFalse(lock_dir.exists())

        # 4. Foreign add-on origin fails the runner
        other = self.tmp / "other_checkout"
        (other / ".git").mkdir(parents=True)
        (other / "setup_wizard").mkdir()
        (other / "setup_wizard" / "__init__.py").write_text("", encoding="utf-8")
        env_origin = dict(os.environ, FAKE_ORIGIN=str(other / "setup_wizard"))
        done_orig = subprocess.run(
            cmd_base + ["--no-append"], env=env_origin, capture_output=True, text=True, timeout=60
        )
        self.assertNotEqual(done_orig.returncode, 0, done_orig.stdout + done_orig.stderr)
        self.assertIn("outside this checkout", done_orig.stdout + done_orig.stderr)

    def test_run_all_registers_bench_tier_only_on_request(self):
        run_all = _load_module("run_all_p0_08", RUN_ALL)
        self.assertIn("bench", run_all.TIERS)

        # --tier fast, full, and windowed must NEVER include bench items
        for tier in ("fast", "full", "windowed"):
            items = run_all.discover(ROOT, tier=tier, skip_harness=True, lint=False)
            bench_items = [it for it in items if it.kind == "bench" or it.name == "p0_08_bench"]
            self.assertEqual(bench_items, [], "tier %s must never include bench items" % tier)

        # --tier bench discovers p0_08_bench as a serial heavy item
        b_items = run_all.discover(ROOT, tier="bench", skip_harness=False, lint=False)
        self.assertEqual([it.name for it in b_items], ["p0_08_bench"])
        self.assertTrue(b_items[0].heavy)

        # End-to-end run_all --tier bench --skip-harness with fake Blender
        fake_blender = self.tmp / "fake_bench_blender.py"
        fake_blender.write_text(FAKE_BENCH_BLENDER, encoding="utf-8")
        lock_dir = self.tmp / ".gpu.lock"
        summary = self.tmp / "summary.json"
        csv_path = self.tmp / "tier_bench.csv"
        env = dict(os.environ, ANIMATE_GPU_LOCK=str(lock_dir), ANIMATE_BENCH_CSV=str(csv_path))
        done = subprocess.run(
            [
                sys.executable, str(RUN_ALL),
                "--root", str(ROOT),
                "--tier", "bench",
                "--skip-harness",
                "--no-lint",
                "--blender", str(fake_blender),
                "--out", str(self.tmp / "run_all_out"),
                "--summary", str(summary),
            ],
            env=env, capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        data = json.loads(summary.read_text(encoding="utf-8"))
        self.assertEqual(data["totals"]["pass"], 1)
        self.assertEqual(data["totals"]["fail"], 0)
        self.assertTrue(csv_path.is_file())
        self.assertFalse(lock_dir.exists())


if __name__ == "__main__":
    unittest.main()
