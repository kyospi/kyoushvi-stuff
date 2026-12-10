# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-02 (ENG-06, D-10): tools/kyoushvi/backup.ps1 makes a restorable off-disk git bundle and reports its age.

Spec: docs/kyoushvi/specs/L-tools.md. No Blender. The source repo is a small temp repo made with `git archive HEAD`
(tools/kyoushvi, tests/kyoushvi, docs/kyoushvi, setup_wizard/__init__.py), so the run stays fast; the real repo
was measured by hand (numbers in docs/kyoushvi/specs/L-tools-handoff.md).

    python -m unittest -v tests/kyoushvi/p0_02_backup_test.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKUP = ROOT / "tools" / "kyoushvi" / "backup.ps1"
ARCHIVED = ["tools/kyoushvi", "tests/kyoushvi", "docs/kyoushvi", "setup_wizard/__init__.py", "pyproject.toml"]
CLONE_TESTS = ["tests/kyoushvi/p0_09_expected_red_test.py", "tests/kyoushvi/p0_12_status_test.py"]
GIT_ID = ["-c", "user.name=backup-test", "-c", "user.email=backup-test@localhost", "-c", "core.autocrlf=false"]


def git(*args, cwd):
    return subprocess.run(["git", *GIT_ID, *args], cwd=str(cwd), capture_output=True, text=True, check=True)


def backup(*args):
    """Run backup.ps1 with arguments; (exit code, combined output)."""
    proc = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(BACKUP), *args],
                          capture_output=True, text=True, timeout=600)
    return proc.returncode, proc.stdout + proc.stderr


@unittest.skipUnless(sys.platform == "win32", "backup.ps1 is for the Windows laptop")
class BackupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="p0_02_"))
        cls.repo = cls.tmp / "repo"
        cls.repo.mkdir()
        archive = cls.tmp / "src.tar"
        subprocess.run(["git", "archive", "-o", str(archive), "HEAD", *ARCHIVED], cwd=str(ROOT), check=True)
        subprocess.run(["tar", "-xf", str(archive), "-C", str(cls.repo)], check=True)
        git("init", "-q", "-b", "main", cwd=cls.repo)
        git("add", "-A", cwd=cls.repo)
        git("commit", "-q", "-m", "snapshot", cwd=cls.repo)
        git("branch", "side", cwd=cls.repo)   # --all must carry every branch
        # Files that must never reach the backup folder (untracked, so only the plain-file copy could leak them).
        (cls.repo / "tools" / "kyoushvi" / "rig.blend").write_bytes(b"BLENDER-v500")
        (cls.repo / "tests" / "kyoushvi" / "motion.vmd").write_bytes(b"Vocaloid Motion Data 0002")
        cls.harness = cls.tmp / "harness"
        (cls.harness / "chars").mkdir(parents=True)
        (cls.harness / "run_tests.py").write_text("print('harness')\n", encoding="utf-8")
        (cls.harness / "dance.vmd").write_bytes(b"Vocaloid Motion Data 0002")
        (cls.harness / "chars" / "char.blend").write_bytes(b"BLENDER-v500")
        cls.dest = cls.tmp / "dest"
        cls.dest.mkdir()
        for day in range(1, 16):   # 15 old bundles + today's = 16: the two oldest must go
            (cls.dest / ("animate-2020-01-%02d.bundle" % day)).write_bytes(b"old")
        started = time.monotonic()
        cls.code, cls.out = backup("-Dest", str(cls.dest), "-Repo", str(cls.repo), "-HarnessDir", str(cls.harness))
        cls.seconds = time.monotonic() - started
        cls.today = cls.dest / ("animate-%s.bundle" % time.strftime("%Y-%m-%d"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_run_succeeds_and_prints_age(self):
        print("backup run: exit %s in %.1f s" % (self.code, self.seconds))
        self.assertEqual(self.code, 0, self.out)
        self.assertRegex(self.out, r"backup: newest bundle animate-\d{4}-\d\d-\d\d\.bundle, age [\d.]+ h \(GREEN")

    def test_clone_from_bundle_passes_unit_tests(self):
        self.assertTrue(self.today.is_file(), self.out)
        clone = self.tmp / "clone"
        subprocess.run(["git", "clone", "-q", str(self.today), str(clone)], check=True, capture_output=True)
        branches = git("branch", "-r", cwd=clone).stdout
        self.assertIn("origin/side", branches)
        proc = subprocess.run([sys.executable, "-m", "unittest", *CLONE_TESTS], cwd=str(clone),
                              capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn("OK", proc.stderr)

    def test_keeps_newest_14(self):
        bundles = sorted(path.name for path in self.dest.glob("animate-*.bundle"))
        self.assertEqual(len(bundles), 14, bundles)
        self.assertNotIn("animate-2020-01-01.bundle", bundles)
        self.assertNotIn("animate-2020-01-02.bundle", bundles)
        self.assertIn("animate-2020-01-03.bundle", bundles)
        self.assertIn(self.today.name, bundles)
        self.assertEqual(list(self.dest.glob("*.tmp")), [])

    def test_scripts_copied_without_assets(self):
        scripts = self.dest / "scripts"
        self.assertTrue((scripts / "tools" / "kyoushvi" / "run_all.py").is_file(), self.out)
        self.assertTrue((scripts / "tests" / "kyoushvi" / "p0_09_expected_red_test.py").is_file())
        self.assertTrue((scripts / "harness" / "run_tests.py").is_file())
        leaked = [str(path) for path in scripts.rglob("*") if path.suffix.lower() in (".blend", ".vmd")]
        self.assertEqual(leaked, [])

    def test_check_is_red_when_newest_is_older_than_24h(self):
        dest = self.tmp / "stale"
        dest.mkdir()
        old = dest / "animate-2020-02-01.bundle"
        old.write_bytes(b"old")
        stamp = time.time() - 30 * 3600
        os.utime(old, (stamp, stamp))
        code, out = backup("-Dest", str(dest), "-Check")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"age 30(\.\d)? h \(RED")

    def test_check_is_green_for_a_fresh_bundle(self):
        code, out = backup("-Dest", str(self.dest), "-Check")
        self.assertEqual(code, 0, out)
        self.assertIn("GREEN", out)

    def test_check_is_red_without_bundles(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        code, out = backup("-Dest", str(empty), "-Check")
        self.assertEqual(code, 1, out)
        self.assertIn("RED", out)


if __name__ == "__main__":
    unittest.main()
