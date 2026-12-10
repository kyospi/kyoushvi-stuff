# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-03: run_all.py gives one exit code that is red whenever any test is broken (no Blender needed).

Spec: docs/kyoushvi/specs/P0-03.md.

    python -m unittest tests/kyoushvi/p0_03_run_all_test.py

A throw-away checkout holds small test files that pass, fail in each way a real one can (a FAIL line with exit
code 0, a crash, silence, a hang, a skipped-only unittest), and a stand-in "Blender" (a Python script that runs
_blender_boot.py like Blender's --python would). Every case reads run_all's JSON summary and its exit code.
"""
import contextlib
import importlib.util
import io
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

FAKE_BLENDER = textwrap.dedent('''
    """Stands in for blender.exe: runs the --python script like Blender does with --python-exit-code 1."""
    import runpy, sys, traceback
    print("Blender 9.9.9 (stand-in for run_all tests)", flush=True)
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
    "good_blender.py": 'print("PASS first check")\nprint("PASS second check - detail")\n',
    "failline_blender.py": 'print("PASS fine")\nprint("FAIL the arm bends backwards - 170 deg")\n',
    "crash_blender.py": 'print("PASS before the crash")\nraise RuntimeError("boom")\n',
    "exitcode_blender.py": 'print("PASS looked fine")\nraise SystemExit("FAILED: one check")\n',
    "silent_blender.py": 'x = 1\n',
    "skips_blender.py": 'print("PASS walk keys")\nprint("SKIP Changli: no heel point")\nprint("SKIP harness part")\n',
    "onlyskip_blender.py": 'print("SKIP harness part (R9_SKIP_HARNESS=1)")\n',
    "slow_blender.py": 'import time\nprint("PASS started")\ntime.sleep(60)\n',
    "flags_blender.py": textwrap.dedent('''
        import os
        # reads E:/Keshii/Dev/test-runs characters unless R9_SKIP_HARNESS is set
        flags = {name: os.environ.get(name) for name in ("R2_SKIP_HARNESS", "R4_SKIP_HARNESS", "R5_SKIP_HARNESS",
                                                         "R9_SKIP_HARNESS")}
        print("PASS flags %s" % sorted(flags.items()))
        print("PASS config %s" % os.environ.get("ANIMATE_CONFIG_DIR"))
    '''),
    "test_ok.py": textwrap.dedent('''
        import unittest
        class Ok(unittest.TestCase):
            def test_one(self):
                self.assertEqual(1 + 1, 2)
            def test_two(self):
                self.assertTrue(True)
        if __name__ == "__main__":
            unittest.main()
    '''),
    "test_bad.py": textwrap.dedent('''
        import unittest
        class Bad(unittest.TestCase):
            def test_wrong(self):
                self.assertEqual(1 + 1, 3)
    '''),
    "test_allskip.py": textwrap.dedent('''
        import unittest
        class Skips(unittest.TestCase):
            def test_needs_assets(self):
                raise unittest.SkipTest("no assets on this machine")
    '''),
    "test_needs_reports.py": textwrap.dedent('''
        import os, unittest
        RUNS = os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\\Keshii\\Dev\\test-runs")
        class Reports(unittest.TestCase):
            def test_reports(self):
                self.assertTrue(True)
    '''),
    "helper_module.py": 'VALUE = 3  # imported by other tests, not a test itself\n',
}


def overlap(first, second):
    return first[0] < second[1] and second[0] < first[1]


class RunAllOnFakeCheckout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="p0_03_")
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

    def run_all(self, *args, root=None):
        summary = Path(self.temp.name) / ("summary_%d.json" % time.monotonic_ns())
        command = [sys.executable, str(RUN_ALL), "--root", str(root or self.root), "--blender", str(self.blender),
                   "--no-lint", "--summary", str(summary), "--out", str(Path(self.temp.name) / "out")] + list(args)
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300, check=False)
        self.assertTrue(summary.is_file(), done.stdout + done.stderr)
        data = json.loads(summary.read_text(encoding="utf-8"))
        return done.returncode, data, {item["name"]: item for item in data["items"]}

    def test_every_way_of_failing_is_red_and_the_rest_green(self):
        started = time.monotonic()
        code, data, items = self.run_all("--timeout", "4", "--jobs", "2")
        took = time.monotonic() - started
        self.assertEqual(code, 1)
        self.assertEqual(data["exit_code"], 1)
        expect = {
            "good_blender.py": "pass", "flags_blender.py": "pass", "test_ok.py": "pass",
            "failline_blender.py": "fail", "crash_blender.py": "fail", "exitcode_blender.py": "fail",
            "silent_blender.py": "fail", "slow_blender.py": "timeout", "test_bad.py": "fail",
            "test_allskip.py": "skipped", "test_needs_reports.py": "pass",
            "skips_blender.py": "pass", "onlyskip_blender.py": "skipped",
        }
        self.assertEqual({name: items[name]["status"] for name in expect}, expect)
        self.assertNotIn("helper_module.py", items)   # no unittest in it: not a test
        self.assertEqual(sorted(data["red"]), sorted(name for name, status in expect.items()
                                                    if status in ("fail", "timeout")))
        self.assertEqual(items["good_blender.py"]["checks"], {"passed": 2, "failed": 0})
        self.assertEqual(items["failline_blender.py"]["failed_checks"], ["the arm bends backwards - 170 deg"])
        self.assertEqual(items["test_ok.py"]["tests"]["passed"], 2)
        self.assertIn("blender", items["good_blender.py"])
        # SKIP lines are reported per test and in the totals, and never make the run red by themselves
        self.assertEqual(items["skips_blender.py"]["skip_lines"],
                         {"count": 2, "lines": ["Changli: no heel point", "harness part"]})
        self.assertNotIn("skip_lines", items["good_blender.py"])
        self.assertEqual(data["totals"]["skip_lines"], 3)
        self.assertNotIn("skips_blender.py", data["red"])
        # the hung script was stopped at the timeout, not after its 60 s sleep
        self.assertLess(items["slow_blender.py"]["seconds"], 30)
        self.assertLess(took, 120)
        for name in expect:
            if items[name]["log"]:
                self.assertTrue(Path(items[name]["log"]).is_file(), name)

    def test_only_the_selected_tests_run_and_green_is_zero(self):
        code, data, items = self.run_all("--only", "good*", "--only", "test_ok")
        self.assertEqual(code, 0)
        ran = sorted(name for name, item in items.items() if item["status"] != "skipped")
        self.assertEqual(ran, ["good_blender.py", "test_ok.py"])
        self.assertEqual(data["totals"]["pass"], 2)

    def test_skip_harness_sets_every_flag_and_skips_tests_that_need_reports(self):
        _code, _data, items = self.run_all("--only", "flags*", "--only", "test_needs_reports*", "--skip-harness")
        self.assertEqual(items["flags_blender.py"]["status"], "pass")
        log = Path(items["flags_blender.py"]["log"]).read_text(encoding="utf-8")
        for flag in ("R2_SKIP_HARNESS", "R4_SKIP_HARNESS", "R5_SKIP_HARNESS", "R9_SKIP_HARNESS"):
            self.assertIn("('%s', '1')" % flag, log)
        config = [line for line in log.splitlines() if line.startswith("PASS config ")][0][len("PASS config "):]
        self.assertTrue(config and Path(config).is_dir() and Path(self.temp.name) in Path(config).parents, config)
        self.assertEqual(items["test_needs_reports.py"]["status"], "skipped")
        _code, _data, items = self.run_all("--only", "flags*")
        log = Path(items["flags_blender.py"]["log"]).read_text(encoding="utf-8")
        self.assertIn("('R2_SKIP_HARNESS', None)", log)

    def test_jobs_run_side_by_side_and_heavy_tests_run_alone(self):
        root = Path(self.temp.name) / "timing"
        tests = root / "tests" / "kyoushvi"
        tests.mkdir(parents=True)
        times = Path(self.temp.name) / "times"
        times.mkdir()
        body = textwrap.dedent('''
            import time, pathlib
            start = time.time()
            time.sleep(1.5)
            pathlib.Path(r"%s", "%s.txt").write_text("%%r %%r" %% (start, time.time()))
            print("PASS slept")
        ''')
        for name in ("a", "b", "c"):
            (tests / ("par_%s_blender.py" % name)).write_text(body % (times, name), encoding="utf-8")
        (tests / "heavy_blender.py").write_text("# bpy.ops.render.render(write_still=True) in the real one\n" +
                                                body % (times, "heavy"), encoding="utf-8")
        code, _data, items = self.run_all("--jobs", "2", root=root)
        self.assertEqual(code, 0, items)
        self.assertTrue(items["heavy_blender.py"]["serial"])
        spans = {name: tuple(float(v) for v in (times / ("%s.txt" % name)).read_text().split())
                 for name in ("a", "b", "c", "heavy")}
        pairs = [("a", "b"), ("a", "c"), ("b", "c")]
        self.assertTrue(any(overlap(spans[x], spans[y]) for x, y in pairs), spans)   # two at once
        self.assertFalse(any(overlap(spans["heavy"], spans[x]) for x in "abc"), spans)  # heavy alone
        code, _data, _items = self.run_all("--jobs", "1", root=root)
        spans = {name: tuple(float(v) for v in (times / ("%s.txt" % name)).read_text().split())
                 for name in ("a", "b", "c")}
        self.assertFalse(any(overlap(spans[x], spans[y]) for x, y in pairs), spans)  # one at a time

    def test_an_addon_from_another_checkout_is_red(self):
        other = Path(self.temp.name) / "other_checkout"
        (other / ".git").mkdir(parents=True)
        (other / "setup_wizard").mkdir()
        (other / "setup_wizard" / "__init__.py").write_text("", encoding="utf-8")
        copy = Path(self.temp.name) / "plain_copy" / "setup_wizard"
        copy.mkdir(parents=True)
        (copy / "__init__.py").write_text("", encoding="utf-8")
        root = Path(self.temp.name) / "origin"
        tests = root / "tests" / "kyoushvi"
        tests.mkdir(parents=True)
        loader = textwrap.dedent('''
            import sys, importlib
            sys.path.insert(0, r"%s")
            importlib.import_module("setup_wizard")
            import colorsys  # any first import after it: the boot notes where setup_wizard came from
            print("PASS imported")
        ''')
        (tests / "wrong_checkout_blender.py").write_text(loader % other, encoding="utf-8")
        (tests / "plain_copy_blender.py").write_text(loader % copy.parent, encoding="utf-8")
        _code, _data, items = self.run_all("--jobs", "1", root=root)
        self.assertEqual(items["wrong_checkout_blender.py"]["status"], "fail")
        self.assertIn("another checkout", items["wrong_checkout_blender.py"]["reason"])
        self.assertEqual(items["plain_copy_blender.py"]["status"], "pass")
        self.assertEqual(Path(items["plain_copy_blender.py"]["addon_origin"]).resolve(), copy.resolve())


def load_run_all():
    spec = importlib.util.spec_from_file_location("run_all_under_test", RUN_ALL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Rules(unittest.TestCase):
    """The parts of run_all that decide, called directly (their progress lines kept out of this test's output)."""

    @classmethod
    def setUpClass(cls):
        cls.run_all = load_run_all()

    def setUp(self):
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def test_unittest_output_with_a_delegated_run_counts_as_passed(self):
        text = ("test_a (m.A.test_a) ... skipped 'runs under Blender's Python'\n"
                "test_b (m.B.test_b) ... ok\n\n----\nRan 2 tests in 3.1s\n\nOK (skipped=1)\n")
        facts = self.run_all.parse_output(text)
        self.assertEqual((facts["ran"], facts["unit_ok"], facts["skipped_tests"]), (2, 1, 1))
        self.assertEqual(self.run_all.verdict("unit", 0, False, facts)[0], "pass")

    def test_a_check_behind_a_truncated_blender_error_still_counts(self):
        # Blender cuts long error lines with "... truncated" and no line break (seen in p0_13's log)
        text = ('PASS one\n  File "C:\\very\\long\\path... truncatedPASS two - detail\n'
                'Error: Python... truncatedFAIL three - wrong\n')
        facts = self.run_all.parse_output(text)
        self.assertEqual((facts["passed"], facts["failed"]), (2, 1))
        self.assertEqual(facts["failed_checks"], ["three - wrong"])
        self.assertEqual(self.run_all.verdict("blender", 0, False, facts)[0], "fail")

    def test_skip_lines_of_a_blender_test_are_counted_and_never_red(self):
        # merged review 26 Nov 2026: q_01 skipped the double support check of a rig without a heel in silence
        text = ("PASS walk keys\nSKIP Changli 60 fps: both feet down not measured (sole points ['ball'])\n"
                "PASS steps per minute\nSKIP: harness characters (R5_SKIP_HARNESS=1)\nSKIPPED is a word, not a skip\n")
        facts = self.run_all.parse_output(text)
        self.assertEqual((facts["passed"], facts["failed"], facts["skip_lines"]), (2, 0, 2))
        self.assertEqual(facts["skips"], ["Changli 60 fps: both feet down not measured (sole points ['ball'])",
                                          "harness characters (R5_SKIP_HARNESS=1)"])
        status, reason = self.run_all.verdict("blender", 0, False, facts)
        self.assertEqual(status, "pass")
        self.assertIn("2 SKIP lines", reason)
        # a FAIL next to a SKIP stays red; a skip never hides a failed check
        facts = self.run_all.parse_output(text + "FAIL feet slide 3 cm\n")
        self.assertEqual(self.run_all.verdict("blender", 0, False, facts)[0], "fail")
        # nothing but SKIP lines: like an all-skipped unittest file, shown as skipped (not green, not red)
        facts = self.run_all.parse_output("SKIP harness part (R28_SKIP_HARNESS=1)\n")
        status, reason = self.run_all.verdict("blender", 0, False, facts)
        self.assertEqual(status, "skipped")
        self.assertIn("R28_SKIP_HARNESS", reason)
        # and a crash after a SKIP line is still red
        self.assertEqual(self.run_all.verdict("blender", 1, False, facts)[0], "fail")
        # many SKIP lines: all counted, the first SKIP_LINES_KEPT kept
        many = self.run_all.parse_output("PASS a\n" + "".join("SKIP part %d\n" % i for i in range(40)))
        self.assertEqual((many["skip_lines"], len(many["skips"])), (40, self.run_all.SKIP_LINES_KEPT))

    def test_missing_ruff_is_skipped_unless_lint_is_required(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tools" / "kyoushvi").mkdir(parents=True)
            (root / "tools" / "kyoushvi" / "ok.py").write_text("x = 1\n", encoding="utf-8")
            original = self.run_all.find_ruff
            self.run_all.find_ruff = lambda _explicit=None: (None, ["no ruff here"])
            try:
                for required, expected in ((False, "skipped"), (True, "fail")):
                    options = self.run_all.parse_args(["--root", folder] + (["--require-lint"] if required else []))
                    runner = self.run_all.Runner(root, options, root / "run")
                    result = runner.run_lint(self.run_all.Item("ruff", "lint"))
                    self.assertEqual(result["status"], expected)
                (root / "tools" / "kyoushvi" / "broken.py").write_text("def (:\n", encoding="utf-8")
                runner = self.run_all.Runner(root, self.run_all.parse_args(["--root", folder]), root / "run2")
                result = runner.run_lint(self.run_all.Item("ruff", "lint"))
                self.assertEqual(result["status"], "fail")
                self.assertIn("broken.py", result["failed_checks"][0])
            finally:
                self.run_all.find_ruff = original

    def test_a_ruff_finding_makes_lint_red(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fake = root / "fake_ruff.py"
            fake.write_text(textwrap.dedent('''
                import sys
                if "--version" in sys.argv:
                    print("ruff 0.0.0 (stand-in)"); sys.exit(0)
                print("setup_wizard/kyoushvi/x.py:3:1: F401 `os` imported but unused")
                print("Found 1 error.")
                sys.exit(1)
            '''), encoding="utf-8")
            options = self.run_all.parse_args(["--root", folder, "--ruff", str(fake)])
            result = self.run_all.Runner(root, options, root / "run").run_lint(self.run_all.Item("ruff", "lint"))
            self.assertEqual(result["status"], "fail")
            self.assertEqual(result["failed_checks"], ["setup_wizard/kyoushvi/x.py:3:1: F401 `os` imported but unused"])

    def test_the_real_suite_is_found_and_sorted_into_groups(self):
        items = {item.name: item for item in self.run_all.discover(ROOT, "fast", skip_harness=True)}
        blender = [name for name, item in items.items() if item.kind == "blender" and "[" not in name]
        units = [name for name, item in items.items() if item.kind == "unit"]
        self.assertEqual(sorted(blender), sorted(path.name for path in (ROOT / "tests" / "kyoushvi")
                                                 .glob("*_blender.py")))
        self.assertIn(Path(__file__).name, units)
        self.assertNotIn("vowel_synth.py", items)
        self.assertTrue(items["test_f0_2_acceptance.py"].skip)          # needs harness reports
        self.assertFalse(items["r5_copy_motion_blender.py"].skip)        # synthetic part still runs
        self.assertIn("R5_SKIP_HARNESS", items["r5_copy_motion_blender.py"].skip_flags)
        full = {item.name: item for item in self.run_all.discover(ROOT, "full")}
        self.assertTrue(full["r5_copy_motion_blender.py"].heavy)        # real characters: alone
        self.assertFalse(full["f0_1_fork_safety_blender.py[installed]"].skip)


if __name__ == "__main__":
    unittest.main()
