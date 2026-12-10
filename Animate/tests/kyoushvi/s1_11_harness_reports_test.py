# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-11 / ENG-V3: the new report rules leave the harness characters' Setup Reports as they were.

    python -m unittest tests/kyoushvi/s1_11_harness_reports_test.py

Reads the worker logs and status files the harness left under E:/Keshii/Dev/test-runs (read only; KYOUSHVI_TEST_RUNS
names another folder) and builds each report twice: with setup_report.py as it is on kyoushvi/main (git show) and as
it is in this checkout. Every finding, the status and the headline must be the same. Spec: docs/kyoushvi/specs/S1-11.md.
"""
import importlib.util
import json
import os
import subprocess
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", "E:/Keshii/Dev/test-runs"))
BASE = os.environ.get("S1_11_BASE_REF", "kyoushvi/main")


def module_from_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def module_at(ref):
    source = subprocess.run(["git", "-C", str(ROOT), "show", "%s:setup_wizard/kyoushvi/setup_report.py" % ref],
                            capture_output=True, text=True, encoding="utf-8", check=True).stdout
    module = types.ModuleType("setup_report_" + ref.replace("/", "_"))
    exec(compile(source, "%s:setup_report.py" % ref, "exec"), module.__dict__)   # noqa: S102 - our own file at ref
    return module


def harness_runs():
    """(name, status dict, log text) for every harness character with a worker log."""
    runs = []
    for log in sorted(RUNS.glob("*/blender.log")) + sorted(RUNS.glob("runs2/*/blender.log")):
        folder = log.parent
        status_file = folder / "status.json"
        status = json.loads(status_file.read_text(encoding="utf-8")) if status_file.is_file() else {"state": "SUCCESS"}
        runs.append((folder.name, status, log.read_text(encoding="utf-8", errors="replace")))
    return runs


@unittest.skipUnless(RUNS.is_dir(), "no harness results at %s" % RUNS)
class HarnessReportsUnchanged(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = module_at(BASE)
        cls.new = module_from_file("setup_report_now", ROOT / "setup_wizard" / "kyoushvi" / "setup_report.py")
        cls.runs = harness_runs()

    def test_there_are_harness_logs(self):
        names = [name for name, _status, _log in self.runs]
        self.assertTrue(any("WUTHERING" in n or "WUWA" in n for n in names), names)
        self.assertTrue(any("ENDFIELD" in n or "AKE" in n for n in names), names)

    def test_every_report_is_the_same(self):
        # Q-20/Q-21 updated material_without_data's advice to mention Repair Look; status, headline, every
        # finding's (level, category, name, count) and all other categories' details remain identical.
        for name, status, log in self.runs:
            with self.subTest(character=name):
                old = self.old.build_report(status, log)
                new = self.new.build_report(status, log)
                self.assertEqual((new["status"], new["headline"]), (old["status"], old["headline"]))
                key = lambda f: (f["level"], f["category"], f["name"], f["count"])  # noqa: E731
                self.assertEqual([key(f) for f in new["findings"]], [key(f) for f in old["findings"]])
                for f_new, f_old in zip(new["findings"], old["findings"]):
                    if f_new["category"] == "material_without_data":
                        self.assertIn("Repair Look", f_new["detail"])
                    else:
                        self.assertEqual(f_new["detail"], f_old["detail"])

    def test_no_harness_log_has_an_unreadable_texture(self):
        for name, _status, log in self.runs:
            with self.subTest(character=name):
                self.assertNotIn("Texture unreadable", log)


if __name__ == "__main__":
    unittest.main()
