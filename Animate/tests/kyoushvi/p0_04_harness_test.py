# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-04 / ENG-05: real-character harness lives in tools/kyoushvi/harness/, resolves assets via ANIMATE_ASSETS,
imports the add-on from its own checkout with --factory-startup, stamps HEAD + Blender version on every report,
and turns the gate red on missing assets, stale commits, or wrong add-on origin.

Spec: docs/kyoushvi/specs/P0-04.md.

    python -m unittest tests/kyoushvi/p0_04_harness_test.py
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS_DIR = ROOT / "tools" / "kyoushvi" / "harness"

FAKE_BLENDER = textwrap.dedent('''
    """Stand-in for blender.exe used by P0-04 unit tests (no real Blender needed)."""
    import json
    import os
    import sys
    from pathlib import Path

    argv = sys.argv[1:]
    print("Blender 5.2.99-fake (hash deadbeef built 2026-11-27)", flush=True)
    print("FAKE_ARGV: " + json.dumps(argv), flush=True)
    print("FAKE_ENV: " + json.dumps({
        "BLENDER_USER_CONFIG": os.environ.get("BLENDER_USER_CONFIG", ""),
        "BLENDER_USER_SCRIPTS": os.environ.get("BLENDER_USER_SCRIPTS", ""),
        "ANIMATE_CONFIG_DIR": os.environ.get("ANIMATE_CONFIG_DIR", ""),
        "ANIMATE_HARNESS_ROOT": os.environ.get("ANIMATE_HARNESS_ROOT", ""),
        "ANIMATE_HARNESS_SCRIPT": os.environ.get("ANIMATE_HARNESS_SCRIPT", ""),
    }), flush=True)

    if "--version" in argv:
        sys.exit(0)

    if "--" not in argv:
        sys.exit(0)
    tail = argv[argv.index("--") + 1:]
    target = os.environ.get("ANIMATE_HARNESS_SCRIPT", "")
    forced_origin = os.environ.get("FAKE_ADDON_ORIGIN", "")

    if tail and tail[0].endswith("job.json"):
        job = json.loads(Path(tail[0]).read_text(encoding="utf-8"))
        status_path = Path(job["status_path"])
        result_path = Path(job["result_path"])
        status_path.write_text(json.dumps({
            "state": "SUCCESS",
            "message": "Setup completed successfully.",
            "steps": [{"name": "import_character_model", "state": "done"}],
            "borrowed_textures": [],
            "materials_without_data": [],
        }, indent=2), encoding="utf-8")
        result_path.write_bytes(b"BLENDER_FAKE_BLEND")
        origin = forced_origin or str(Path(job["gacha_addon_parent"]).resolve() / "setup_wizard")
        print("HARNESS_ORIGIN: " + origin, flush=True)
        print("HARNESS_BLENDER: 5.2.99-fake", flush=True)
        sys.exit(0)

    print("HARNESS_ORIGIN: " + (forced_origin or "none"), flush=True)
    print("HARNESS_BLENDER: 5.2.99-fake", flush=True)
    if target:
        print("FAKE_TARGET: " + target, flush=True)
    sys.exit(0)
''')


def _git(cwd, *args):
    done = subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), (done.stderr or done.stdout).strip()))
    return done.stdout.strip()


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _populate_fake_assets(root, cases):
    for rel in cases:
        folder = root / rel
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "dummy.uemodel").write_bytes(b"fake")


class HarnessInRepoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="p0_04_")
        cls.base = Path(cls.temp.name)
        cls.fake_blender = cls.base / "fake_blender.py"
        cls.fake_blender.write_text(FAKE_BLENDER, encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def _make_git_repo_with_worktree(self, name):
        """Create a real git repo (commit A) and a linked worktree (commit B) with the harness copied in."""
        main_repo = self.base / (name + "_main")
        wt_repo = self.base / (name + "_wt")
        main_repo.mkdir(parents=True)
        _git(main_repo, "init", "-b", "kyoushvi/main")
        _git(main_repo, "config", "user.email", "test@example.local")
        _git(main_repo, "config", "user.name", "Test")

        # Copy harness + minimal setup_wizard files needed by run_tests.py
        shutil.copytree(HARNESS_DIR, main_repo / "tools" / "kyoushvi" / "harness")
        (main_repo / "setup_wizard" / "kyoushvi").mkdir(parents=True)
        shutil.copy2(ROOT / "setup_wizard" / "kyoushvi" / "setup_report.py",
                     main_repo / "setup_wizard" / "kyoushvi" / "setup_report.py")
        (main_repo / "setup_wizard" / "services" / "isolation").mkdir(parents=True)
        (main_repo / "setup_wizard" / "services" / "isolation" / "isolated_runner.py").write_text(
            "# stub runner for unit test\n", encoding="utf-8")
        (main_repo / "setup_wizard" / "__init__.py").write_text("# stub addon\n", encoding="utf-8")

        _git(main_repo, "add", ".")
        _git(main_repo, "commit", "-m", "chore: initial main commit")
        main_head = _git(main_repo, "rev-parse", "HEAD")

        _git(main_repo, "worktree", "add", "-b", "ky/test-wt", str(wt_repo))
        (wt_repo / "setup_wizard" / "marker.txt").write_text("worktree change\n", encoding="utf-8")
        _git(wt_repo, "add", "setup_wizard/marker.txt")
        _git(wt_repo, "commit", "-m", "feat: worktree commit")
        wt_head = _git(wt_repo, "rev-parse", "HEAD")
        self.assertNotEqual(main_head, wt_head)
        return main_repo, main_head, wt_repo, wt_head

    def test_01_harness_scripts_present_and_no_hardcoded_main_repo(self):
        required = ("__init__.py", "common.py", "_worker_boot.py", "run_tests.py", "inspect_result.py", "smoke_features.py")
        for filename in required:
            path = HARNESS_DIR / filename
            self.assertTrue(path.is_file(), "missing %s (ROADMAP P0-04, ENG-05)" % path)
        smoke_text = (HARNESS_DIR / "smoke_features.py").read_text(encoding="utf-8")
        self.assertNotIn("gacha-setup-kyoushvi", smoke_text,
                         "smoke_features.py must not hardcode the main checkout path (ENG-05)")
        run_text = (HARNESS_DIR / "run_tests.py").read_text(encoding="utf-8")
        self.assertNotIn("gacha-setup-kyoushvi", run_text,
                         "run_tests.py must derive repo root from its own checkout (ENG-05)")

    def test_02_all_eight_cases_defined_and_resolved_via_animate_assets(self):
        common = _load_module("p0_04_common", HARNESS_DIR / "common.py")
        expected_keys = {
            "WUTHERING_WAVES", "ARKNIGHTS_ENDFIELD", "NEVERNESS_TO_EVERNESS",
            "WUWA_JINHSI", "WUWA_CARLOTTA", "AKE_LAEVATAIN_PMX", "NTE_MINT_SWIMSUIT", "NTE_ELYMS",
        }
        self.assertEqual(set(common.ALL_CASES), expected_keys)
        empty = self.base / "empty_assets_check"
        empty.mkdir(exist_ok=True)
        ok, _resolved, missing = common.check_assets(list(common.ALL_CASES), empty)
        self.assertFalse(ok, "empty ANIMATE_ASSETS must report missing assets (P0-04)")
        self.assertEqual(len(missing), len(expected_keys), missing)

        fake_assets = self.base / "full_assets_check"
        _populate_fake_assets(fake_assets, [case["rel_path"] for case in common.ALL_CASES.values()])
        ok2, resolved2, missing2 = common.check_assets(list(common.ALL_CASES), fake_assets)
        self.assertTrue(ok2, missing2)
        self.assertEqual(missing2, [])
        for key in expected_keys:
            self.assertTrue(Path(resolved2[key]).is_dir(), key)

    def test_03_worktree_report_carries_worktree_commit_and_blender_version(self):
        common = _load_module("p0_04_common_wt", HARNESS_DIR / "common.py")
        main_repo, main_head, wt_repo, wt_head = self._make_git_repo_with_worktree("wt_stamp")
        fake_assets = self.base / "wt_assets"
        _populate_fake_assets(fake_assets, [common.CASES[k]["rel_path"] for k in common.CASES])
        out_dir = self.base / "wt_out"

        env = dict(os.environ)
        env["ANIMATE_ASSETS"] = str(fake_assets)
        done = subprocess.run(
            [sys.executable, str(wt_repo / "tools" / "kyoushvi" / "harness" / "run_tests.py"),
             "--gate", "--jobs", "1", "--out", str(out_dir), "--blender", str(self.fake_blender)],
            cwd=str(wt_repo), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stdout + "\n" + done.stderr)

        manifest = json.loads((out_dir / "harness_report.json").read_text(encoding="utf-8"))
        self.assertTrue(manifest["ok"])
        self.assertEqual(manifest["git"]["head"], wt_head, "report must carry the worktree's commit (P0-04)")
        self.assertNotEqual(manifest["git"]["head"], main_head)
        self.assertEqual(manifest["blender_version"], "5.2.99-fake")

        for key in common.CASES:
            case_dir = out_dir / key
            summary = json.loads((case_dir / "summary.json").read_text(encoding="utf-8"))
            setup_report = json.loads((case_dir / "setup_report.json").read_text(encoding="utf-8"))
            job = json.loads((case_dir / "job.json").read_text(encoding="utf-8"))
            log_text = (case_dir / "blender.log").read_text(encoding="utf-8")

            self.assertEqual(summary["git"]["head"], wt_head)
            self.assertEqual(summary["blender_version"], "5.2.99-fake")
            self.assertEqual(Path(summary["addon_origin"]).resolve(), (wt_repo / "setup_wizard").resolve())
            self.assertEqual(setup_report["harness"]["git"]["head"], wt_head)
            self.assertEqual(setup_report["harness"]["blender_version"], "5.2.99-fake")
            self.assertEqual(Path(job["gacha_addon_parent"]).resolve(), wt_repo.resolve())
            self.assertIn("--factory-startup", log_text, "harness must run Blender with --factory-startup (P0-04)")
            fake_env = json.loads(log_text.split("FAKE_ENV:")[1].splitlines()[0].strip())
            self.assertTrue(fake_env["BLENDER_USER_CONFIG"])
            self.assertTrue(fake_env["BLENDER_USER_SCRIPTS"])
            self.assertNotIn("Blender Foundation", fake_env["BLENDER_USER_CONFIG"],
                             "Blender user config must be isolated from the user's Blender profile")
            self.assertNotIn("Blender Foundation", fake_env["BLENDER_USER_SCRIPTS"],
                             "Blender user scripts must be isolated from the installed junction")

        # Also: git_stamp preserves full path of dirty tracked files (no leading-space strip truncation)
        (wt_repo / "setup_wizard" / "marker.txt").write_text("dirty edit\n", encoding="utf-8")
        dirty_stamp = common.git_stamp(wt_repo)
        self.assertIn("setup_wizard/marker.txt", dirty_stamp["dirty"], dirty_stamp)

        # --verify --gate succeeds on the matching worktree commit + assets
        verify_ok = subprocess.run(
            [sys.executable, str(wt_repo / "tools" / "kyoushvi" / "harness" / "run_tests.py"),
             "--verify", str(out_dir), "--gate"],
            cwd=str(wt_repo), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            check=False,
        )
        self.assertEqual(verify_ok.returncode, 0, verify_ok.stdout + "\n" + verify_ok.stderr)

    def test_04_empty_animate_assets_turns_gate_red(self):
        _main_repo, _main_head, wt_repo, _wt_head = self._make_git_repo_with_worktree("empty_gate")
        empty_assets = self.base / "empty_gate_assets"
        empty_assets.mkdir(exist_ok=True)
        out_dir = self.base / "empty_gate_out"

        env = dict(os.environ)
        env["ANIMATE_ASSETS"] = str(empty_assets)
        done = subprocess.run(
            [sys.executable, str(wt_repo / "tools" / "kyoushvi" / "harness" / "run_tests.py"),
             "--gate", "--out", str(out_dir), "--blender", str(self.fake_blender)],
            cwd=str(wt_repo), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            check=False,
        )
        self.assertNotEqual(done.returncode, 0,
                            "removing assets (empty ANIMATE_ASSETS) must turn the gate red (P0-04, ENG-05)")
        combined = done.stdout + "\n" + done.stderr
        self.assertIn("FAIL", combined)
        self.assertNotIn("SKIP", combined)

    def test_05_stale_commit_report_turns_gate_red(self):
        common = _load_module("p0_04_common_stale", HARNESS_DIR / "common.py")
        main_repo, _main_head, wt_repo, _wt_head = self._make_git_repo_with_worktree("stale_gate")
        fake_assets = self.base / "stale_assets"
        _populate_fake_assets(fake_assets, [common.CASES[k]["rel_path"] for k in common.CASES])
        out_dir = self.base / "stale_out"

        env = dict(os.environ)
        env["ANIMATE_ASSETS"] = str(fake_assets)
        # Produce a valid report at wt_head
        run1 = subprocess.run(
            [sys.executable, str(wt_repo / "tools" / "kyoushvi" / "harness" / "run_tests.py"),
             "--gate", "--out", str(out_dir), "--blender", str(self.fake_blender)],
            cwd=str(wt_repo), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
            check=False,
        )
        self.assertEqual(run1.returncode, 0, run1.stdout + "\n" + run1.stderr)

        # Now verify that report from main_repo (different commit!) -> must turn gate RED
        verify_main = subprocess.run(
            [sys.executable, str(main_repo / "tools" / "kyoushvi" / "harness" / "run_tests.py"),
             "--verify", str(out_dir), "--gate"],
            cwd=str(main_repo), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            check=False,
        )
        self.assertNotEqual(verify_main.returncode, 0,
                            "a report from another commit must fail gate mode (P0-04, ENG-05)")
        self.assertIn("commit", (verify_main.stdout + verify_main.stderr).lower())

        # Also: verifying the valid report with empty ANIMATE_ASSETS -> must turn gate RED
        empty_assets = self.base / "stale_empty_assets"
        empty_assets.mkdir(exist_ok=True)
        env_empty = dict(env, ANIMATE_ASSETS=str(empty_assets))
        verify_no_assets = subprocess.run(
            [sys.executable, str(wt_repo / "tools" / "kyoushvi" / "harness" / "run_tests.py"),
             "--verify", str(out_dir), "--gate"],
            cwd=str(wt_repo), env=env_empty, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60, check=False,
        )
        self.assertNotEqual(verify_no_assets.returncode, 0,
                            "verifying a report with empty ANIMATE_ASSETS must fail gate mode (P0-04)")

    def test_06_wrong_addon_origin_turns_gate_red(self):
        common = _load_module("p0_04_common_origin", HARNESS_DIR / "common.py")
        main_repo, _main_head, wt_repo, _wt_head = self._make_git_repo_with_worktree("origin_gate")
        fake_assets = self.base / "origin_assets"
        _populate_fake_assets(fake_assets, [common.CASES["WUTHERING_WAVES"]["rel_path"]])
        out_dir = self.base / "origin_out"

        env = dict(os.environ)
        env["ANIMATE_ASSETS"] = str(fake_assets)
        env["FAKE_ADDON_ORIGIN"] = str(main_repo / "setup_wizard")
        done = subprocess.run(
            [sys.executable, str(wt_repo / "tools" / "kyoushvi" / "harness" / "run_tests.py"),
             "WUTHERING_WAVES", "--gate", "--out", str(out_dir), "--blender", str(self.fake_blender)],
            cwd=str(wt_repo), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            check=False,
        )
        self.assertNotEqual(done.returncode, 0,
                            "loading setup_wizard from another checkout must fail gate mode (ENG-05)")
        self.assertIn("origin", (done.stdout + done.stderr).lower())

    def test_07_legacy_output_protection(self):
        common = _load_module("p0_04_common_legacy", HARNESS_DIR / "common.py")
        legacy = self.base / "legacy_runs_sim"
        (legacy / "runs2").mkdir(parents=True)
        (legacy / "smoke_Changli.json").write_text("[]", encoding="utf-8")
        with self.assertRaises(ValueError):
            common.guard_output_dir(legacy)
        with self.assertRaises(ValueError):
            common.guard_output_dir(legacy / "runs2")
        # A fresh subfolder under harness/<commit> is allowed
        fresh = legacy / "harness" / "abc1234"
        self.assertEqual(common.guard_output_dir(fresh), fresh.resolve())


if __name__ == "__main__":
    unittest.main()
