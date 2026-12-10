# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-01: a release zip is exactly one commit and names its build; a working copy says "dev <commit>".

Spec: docs/kyoushvi/specs/P0-01.md. Needs git, no Blender. Makes one zip (about 60 MB) in a temporary folder.

    python -m unittest tests/kyoushvi/p0_01_build_identity_test.py
"""
import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / "tools" / "kyoushvi" / "release.py"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True,
                          check=True).stdout.strip()


def bl_info_version(source):
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "bl_info" for t in node.targets):
            return ".".join(str(part) for part in ast.literal_eval(node.value)["version"])
    return None


class WorkingCopy(unittest.TestCase):
    def test_the_checkout_is_dev_at_its_own_commit(self):
        build_info = load("build_info_dev", ROOT / "setup_wizard" / "kyoushvi" / "build_info.py")
        info = build_info.build()
        head = git("rev-parse", "HEAD")
        self.assertEqual(info["channel"], "dev")
        self.assertEqual(info["commit"], head)
        self.assertEqual(info["id"], "dev " + head[:7])
        self.assertEqual(info["version"], bl_info_version((ROOT / "setup_wizard" / "__init__.py").read_text("utf-8")))

    def test_the_version_is_the_one_status_names(self):
        status = (ROOT / "docs" / "kyoushvi" / "STATUS.md").read_text(encoding="utf-8")
        named = re.search(r"Versi add-on: \*\*(\d+\.\d+\.\d+)\*\*", status)
        self.assertIsNotNone(named)
        self.assertEqual(bl_info_version((ROOT / "setup_wizard" / "__init__.py").read_text("utf-8")), named.group(1))

    def test_worktree_and_packed_refs_are_read_from_git_files(self):
        build_info = load("build_info_refs", ROOT / "setup_wizard" / "kyoushvi" / "build_info.py")
        commit = "0123456789abcdef0123456789abcdef01234567"
        with tempfile.TemporaryDirectory() as folder:
            main = Path(folder, "main", ".git")
            (main / "worktrees" / "lane").mkdir(parents=True)
            (main / "packed-refs").write_text("# pack-refs with: peeled\n%s refs/heads/lane/g-x\n" % commit,
                                              encoding="utf-8")
            lane_git = main / "worktrees" / "lane"
            (lane_git / "HEAD").write_text("ref: refs/heads/lane/g-x\n", encoding="utf-8")
            (lane_git / "commondir").write_text("../..\n", encoding="utf-8")
            worktree = Path(folder, "lane")
            (worktree / "setup_wizard").mkdir(parents=True)
            (worktree / ".git").write_text("gitdir: %s\n" % lane_git, encoding="utf-8")
            self.assertEqual(build_info.head_commit(str(worktree / "setup_wizard")), commit)
            (lane_git / "HEAD").write_text(commit[::-1] + "\n", encoding="utf-8")   # detached
            self.assertEqual(build_info.head_commit(str(worktree / "setup_wizard")), commit[::-1])
            outside = Path(folder, "copy_without_git", "setup_wizard")
            outside.mkdir(parents=True)
            self.assertIsNone(build_info.head_commit(str(outside)))
            loose = Path(folder, "plain")
            (loose / ".git" / "refs" / "heads").mkdir(parents=True)
            (loose / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            (loose / ".git" / "refs" / "heads" / "main").write_text(commit + "\n", encoding="utf-8")
            self.assertEqual(build_info.head_commit(str(loose)), commit)


class ReleaseZip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="p0_01_")
        cls.out = Path(cls.temp.name)
        done = subprocess.run([sys.executable, str(RELEASE), "--out", str(cls.out), "--json"], capture_output=True,
                              text=True, check=False)
        if done.returncode != 0:
            raise AssertionError("release.py failed: %s %s" % (done.stdout, done.stderr))
        cls.result = json.loads(done.stdout)
        cls.zip_path = Path(cls.result["zip"])
        cls.head = git("rev-parse", "HEAD")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_the_zip_is_named_after_the_version_and_commit(self):
        version = bl_info_version(git("show", "HEAD:setup_wizard/__init__.py"))
        self.assertEqual(self.zip_path.name, "animate-%s-%s.zip" % (version, self.head[:7]))
        self.assertEqual(self.zip_path.parent, self.out)
        self.assertEqual(self.result["build_id"], "%s-%s" % (version, self.head[:7]))

    def test_the_zip_holds_exactly_the_committed_addon_and_the_stamp(self):
        committed = set(git("ls-tree", "-r", "--name-only", "HEAD", "setup_wizard").splitlines())
        with zipfile.ZipFile(self.zip_path) as archive:
            names = set(archive.namelist())
            self.assertEqual(names, committed | {"setup_wizard/_build.py"})
            init = archive.read("setup_wizard/__init__.py").replace(b"\r\n", b"\n")
        blob = subprocess.run(["git", "-C", str(ROOT), "show", "HEAD:setup_wizard/__init__.py"], capture_output=True,
                              check=True).stdout.replace(b"\r\n", b"\n")
        self.assertEqual(init, blob)   # the commit's file, not whatever is on disk

    def test_the_installed_zip_reports_the_same_build_everywhere(self):
        with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(self.zip_path) as archive:
            for name in ("setup_wizard/__init__.py", "setup_wizard/_build.py", "setup_wizard/kyoushvi/build_info.py"):
                archive.extract(name, folder)
            stamp = load("stamp_of_zip", Path(folder, "setup_wizard", "_build.py")).BUILD
            build_info = load("build_info_zip", Path(folder, "setup_wizard", "kyoushvi", "build_info.py"))
            info = build_info.build(os.path.join(folder, "setup_wizard"))
        self.assertEqual(stamp["commit"], self.head)
        self.assertEqual(stamp["describe"], git("describe", "--tags", "--match", "kyoushvi-v*", "--always", "HEAD"))
        self.assertEqual(info["channel"], "release")
        self.assertEqual(info["id"], self.result["build_id"])
        self.assertIn(info["id"], self.zip_path.name)

    def test_a_second_run_leaves_the_zip_alone(self):
        before = self.zip_path.stat().st_mtime_ns
        done = subprocess.run([sys.executable, str(RELEASE), "--out", str(self.out), "--json"], capture_output=True,
                              text=True, check=True)
        again = json.loads(done.stdout)
        self.assertFalse(again["written"])
        self.assertEqual(self.zip_path.stat().st_mtime_ns, before)


if __name__ == "__main__":
    unittest.main()
