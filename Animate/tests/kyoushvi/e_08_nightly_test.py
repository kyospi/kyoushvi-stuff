# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-08 (ENG-04): nightly.ps1 runs the full and bench tiers and writes an Indonesian morning report.

Spec: docs/kyoushvi/specs/L-tools.md. No Blender: the report is built from fake run_all summaries, and one real
nightly.ps1 run selects a single unit test (run_all --only) with the bench tier skipped.

    python -m unittest -v tests/kyoushvi/e_08_nightly_test.py
"""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NIGHTLY = ROOT / "tools" / "kyoushvi" / "nightly.ps1"
REPORT = ROOT / "tools" / "kyoushvi" / "nightly_report.py"


def load_report():
    spec = importlib.util.spec_from_file_location("nightly_report_under_test", REPORT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def item(name, status, kind="blender", failed=(), seconds=12.0):
    return {"name": name, "kind": kind, "status": status, "reason": "", "seconds": seconds,
            "failed_checks": list(failed), "log": "C:/runs/%s.log" % name}


def summary(items, tier, seconds=100.0):
    red = [entry["name"] for entry in items if entry["status"] in ("fail", "timeout", "error")]
    return {"schema": 1, "seconds": seconds, "git": {"short": "abc1234", "branch": "kyoushvi/main", "dirty": []},
            "options": {"tier": tier}, "red": red, "exit_code": 1 if red else 0,
            "totals": {"pass": sum(entry["status"] == "pass" for entry in items),
                       "skipped": sum(entry["status"] == "skipped" for entry in items)},
            "expected_red": {"checks": 2, "findings": {"MOTION-13": 2}, "now_green": []}, "items": items}


class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = load_report()

    def test_red_rows_first_and_bench_regressions(self):
        full = summary([item("a_green_blender.py", "pass"), item("b_red_blender.py", "fail", failed=["hair rests"]),
                        item("c_skip_blender.py", "skipped"), item("d_slow_blender.py", "timeout")], "full")
        bench = summary([item("p0_08_bench", "fail", kind="bench", failed=[
            "P0-08 regression changli 250f: setup_s regressed: 10.0 -> 13.0 s (+30.0% > 20%)",
            "bench runner: something else"])], "bench")
        hooks = [{"name": "golden suite (P0-05)", "status": "missing"},
                 {"name": "review pack (P0-07)", "status": "missing"}]
        text = self.report.render(full, bench, hooks, date="2026-12-02")
        self.assertIn("MERAH", text)
        red_at = text.index("b_red_blender.py")
        self.assertLess(red_at, text.index("a_green_blender.py"))
        self.assertLess(text.index("d_slow_blender.py"), text.index("a_green_blender.py"))
        self.assertIn("hair rests", text)
        regress = text.index("## Regresi bench")
        self.assertIn("setup_s regressed", text[regress:])
        self.assertLess(red_at, regress)
        self.assertEqual(text.count("belum ada"), 2)
        self.assertIn("2026-12-02", text)

    def test_all_green(self):
        full = summary([item("a_green_blender.py", "pass")], "full")
        bench = summary([item("p0_08_bench", "pass", kind="bench")], "bench")
        text = self.report.render(full, bench, [], date="2026-12-02")
        self.assertIn("HIJAU", text)
        self.assertNotIn("MERAH", text)
        self.assertIn("Tidak ada regresi", text)

    def test_missing_summary_is_red(self):
        text = self.report.render(None, None, [], date="2026-12-02")
        self.assertIn("MERAH", text)
        self.assertIn("tidak ada hasil", text)


@unittest.skipUnless(sys.platform == "win32", "nightly.ps1 is for the Windows laptop")
class NightlyRunTest(unittest.TestCase):
    def test_one_selected_test_writes_a_green_report(self):
        tmp = Path(tempfile.mkdtemp(prefix="e_08_"))
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(NIGHTLY),
                 "-ReportDir", str(tmp), "-Only", "p0_12_status_test.py", "-SkipBench", "-NoLint"],
                capture_output=True, text=True, timeout=900)
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, out[-3000:])
            reports = list(tmp.glob("laporan-*.md"))
            self.assertEqual(len(reports), 1, out[-3000:])
            text = reports[0].read_text(encoding="utf-8")
            self.assertIn("HIJAU", text)
            self.assertIn("p0_12_status_test.py", text)
            self.assertIn("dilewati", text)   # the bench tier was skipped on purpose
            run = json.loads(next(tmp.glob("*/full/summary.json")).read_text(encoding="utf-8"))
            self.assertEqual(run["options"]["tier"], "full")
            self.assertEqual(run["options"]["jobs"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
