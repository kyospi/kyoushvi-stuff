# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-09: run_all.py reports expected-red checks apart, and an expected-red check that passes makes the run red.

Spec: docs/kyoushvi/specs/P0-09.md. No Blender: a stand-in "Blender" runs small scripts that print the lines
tools/kyoushvi/qa/expected_red.py prints.

    python -m unittest -v tests/kyoushvi/p0_09_expected_red_test.py
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN_ALL = ROOT / "tools" / "kyoushvi" / "run_all.py"
spec = importlib.util.spec_from_file_location("run_all_under_test", RUN_ALL)
run_all = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_all)

FAKE_BLENDER = textwrap.dedent('''
    import runpy, sys, traceback
    print("Blender 9.9.9 (stand-in)", flush=True)
    script = sys.argv[sys.argv.index("--python") + 1]
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as error:
        code = error.code
        if isinstance(code, str):
            print(code, flush=True)
            code = 1
        sys.exit(code or 0)
    except BaseException:
        traceback.print_exc()
        sys.exit(1)
''')

TESTS = {
    "known_red_blender.py": textwrap.dedent('''
        print("PASS the scene is built")
        print("XFAIL walk@30 make: slider keys unchanged [MOTION-01] - 22 changed: kyf_A [x] - y")
        print("XFAIL idle@30 clear: control keys back as before Make [RELIABILITY-02]")
        print("PASS walk@30 make: scene settings unchanged")
    '''),
    "fixed_blender.py": textwrap.dedent('''
        print("PASS the scene is built")
        print("XPASS walk@30 make: slider keys unchanged [MOTION-01] - passes now: remove its entry")
        raise SystemExit("FAILED: 1 red check, first: XPASS walk@30 make: slider keys unchanged")
    '''),
    "new_red_blender.py": textwrap.dedent('''
        print("XFAIL walk@30 make: slider keys unchanged [MOTION-01]")
        print("PASS other")
        print("FAIL dance@30 make: slider keys unchanged - 3 changed")
    '''),
}


class ParseTest(unittest.TestCase):
    def test_xfail_and_xpass_lines_are_read_with_their_finding(self):
        facts = run_all.parse_output(TESTS["known_red_blender.py"].replace('print("', "").replace('")', ""))
        self.assertEqual(facts["passed"], 2)
        self.assertEqual(facts["failed"], 0)
        self.assertEqual(facts["xfail"], [["walk@30 make: slider keys unchanged", "MOTION-01"],
                                          ["idle@30 clear: control keys back as before Make", "RELIABILITY-02"]])
        self.assertEqual(run_all.verdict("blender", 0, False, facts),
                         ("pass", "2 checks, 2 expected red (MOTION-01, RELIABILITY-02)"))

    def test_an_xpass_is_red_and_names_the_registry(self):
        facts = run_all.parse_output("PASS built\nXPASS walk@60 keeps sliders [MOTION-01] - passes now\n")
        status, reason = run_all.verdict("blender", 0, False, facts)
        self.assertEqual(status, "fail")
        self.assertIn("tools/kyoushvi/qa/expected_red.json", reason)
        self.assertIn("walk@60 keeps sliders [MOTION-01]", reason)

    def test_xfail_lines_alone_check_nothing(self):
        facts = run_all.parse_output("XFAIL walk@30 x [MOTION-01]\n")
        self.assertEqual(run_all.verdict("blender", 0, False, facts)[0], "fail")   # no PASS line

    def test_unittest_with_expected_red_lines(self):
        text = "XFAIL lint a.py uses PRESETS in 'x' [ENG-01] - a.py:3\ntest_x (m.T.test_x) ... ok\n" \
               "Ran 1 test in 0.1s\n\nOK\n"
        status, reason = run_all.verdict("unit", 0, False, run_all.parse_output(text))
        self.assertEqual((status, reason), ("pass", "1 passed, 1 expected red checks"))


class RunAllExpectedRed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="p0_09_")
        cls.root = Path(cls.temp.name) / "checkout"
        tests = cls.root / "tests" / "kyoushvi"
        tests.mkdir(parents=True)
        for name, text in TESTS.items():
            (tests / name).write_text(text, encoding="utf-8")
        cls.blender = Path(cls.temp.name) / "fake_blender.py"
        cls.blender.write_text(FAKE_BLENDER, encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_all(self, *args):
        summary = Path(self.temp.name) / ("summary_%d.json" % time.monotonic_ns())
        command = [sys.executable, str(RUN_ALL), "--root", str(self.root), "--blender", str(self.blender),
                   "--no-lint", "--summary", str(summary), "--out", str(Path(self.temp.name) / "out")] + list(args)
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300, check=False)
        self.assertTrue(summary.is_file(), done.stdout + done.stderr)
        data = json.loads(summary.read_text(encoding="utf-8"))
        return done.returncode, done.stdout, data, {item["name"]: item for item in data["items"]}

    def test_expected_red_is_green_and_counted_apart(self):
        code, out, data, items = self.run_all("--only", "known_red*")
        self.assertEqual(code, 0, out)
        self.assertEqual(items["known_red_blender.py"]["status"], "pass")
        self.assertEqual([e["finding"] for e in items["known_red_blender.py"]["expected_red"]],
                         ["MOTION-01", "RELIABILITY-02"])
        self.assertEqual(data["totals"]["expected_red"], 2)
        self.assertEqual(data["expected_red"]["findings"], {"MOTION-01": 1, "RELIABILITY-02": 1})
        self.assertEqual(data["expected_red"]["items"][0]["item"], "known_red_blender.py")
        self.assertIn("expected red (known, not counted): 2 checks in 2 findings", out)

    def test_now_green_and_new_failures_are_red(self):
        code, out, data, items = self.run_all("--only", "fixed*", "--only", "new_red*")
        self.assertEqual(code, 1, out)
        self.assertEqual(items["fixed_blender.py"]["status"], "fail")
        self.assertIn("remove its entry from tools/kyoushvi/qa/expected_red.json", items["fixed_blender.py"]["reason"])
        self.assertEqual(data["expected_red"]["now_green"], [{"check": "walk@30 make: slider keys unchanged",
                                                              "finding": "MOTION-01", "item": "fixed_blender.py"}])
        self.assertEqual(items["new_red_blender.py"]["status"], "fail")
        self.assertEqual(items["new_red_blender.py"]["failed_checks"], ["dance@30 make: slider keys unchanged - 3 changed"])
        self.assertEqual(sorted(data["red"]), ["fixed_blender.py", "new_red_blender.py"])


class HarnessRegistration(unittest.TestCase):
    def test_the_harness_scripts_are_found_and_the_full_tier_adds_every_variant(self):
        items = {item.name: item for item in run_all.discover(ROOT, tier="full", lint=False)}
        for name in ("p0_invariants_blender.py", "p0_journey_blender.py", "test_p0_metrics.py",
                     "p0_09_expected_red_test.py"):
            self.assertIn(name, items)
            self.assertEqual(items[name].skip, "", name)
        variant = items["p0_invariants_blender.py[all-variants]"]
        self.assertEqual(variant.args, ["--variant-fps", "24,30,60"])
        self.assertTrue(items["p0_journey_blender.py"].heavy, "the journey renders: it runs alone")
        fast = {item.name: item for item in run_all.discover(ROOT, tier="fast", skip_harness=True, lint=False)}
        self.assertEqual(fast["p0_invariants_blender.py"].skip, "")
        self.assertTrue(fast["p0_invariants_blender.py[all-variants]"].skip)


if __name__ == "__main__":
    unittest.main()
