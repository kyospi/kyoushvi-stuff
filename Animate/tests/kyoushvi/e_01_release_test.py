# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""E-01 release pipeline, without Blender: CHANGELOG grouping, version check, local tag guard.

    python -m unittest tests/kyoushvi/e_01_release_test.py

Spec: docs/kyoushvi/specs/E-01.md. Every git test runs in a throwaway repository in a temp folder (never this
checkout), so no tag is ever made here.
"""
import contextlib
import importlib.util
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("animate_release", ROOT / "tools" / "kyoushvi" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

US, RS = "\x1f", "\x1e"


def fixture_log():
    """git log --format=%H%x1f%cs%x1f%s%x1e output, newest first, as release.py reads it."""
    rows = [
        ("a" * 40, "2026-11-30", "feat(posing): pose library thumbnails"),
        ("b" * 40, "2026-11-29", "fix(spring): no jitter at 60 fps"),
        ("c" * 40, "2026-11-29", "test(spring): jitter check"),
        ("d" * 40, "2026-11-28", "docs: PANDUAN dance section"),
        ("e" * 40, "2026-11-28", "Merge branch 'ky/L-pose' into ky/fase5-b6"),
        ("f" * 40, "2026-11-27", "perf(keyops): ledger lookups O(1)"),
        ("1" * 40, "2026-11-26", "feat(dance)!: tempo follows the Song slot"),
        ("2" * 40, "2026-11-25", "chore: tidy"),
        ("3" * 40, "2026-11-24", "fix: About shows the build id"),
    ]
    return "".join("%s%s%s%s%s%s\n" % (sha, US, day, US, subject, RS) for sha, day, subject in rows)


class ChangelogGrouping(unittest.TestCase):
    def test_groups_and_order(self):
        commits = release.parse_log(fixture_log())
        self.assertEqual(len(commits), 9)
        groups, skipped = release.group_commits(commits)
        self.assertEqual(list(groups), ["feat", "fix", "perf", "docs"])
        self.assertEqual([c["subject"] for c in groups["feat"]],
                         ["pose library thumbnails", "tempo follows the Song slot"])   # newest first
        self.assertEqual([c["subject"] for c in groups["fix"]], ["no jitter at 60 fps", "About shows the build id"])
        self.assertEqual([c["scope"] for c in groups["perf"]], ["keyops"])
        self.assertEqual(len(groups["docs"]), 1)
        self.assertEqual(skipped, 3)                                   # test, merge, chore
        self.assertTrue(groups["feat"][1]["breaking"])

    def test_section_text(self):
        groups, skipped = release.group_commits(release.parse_log(fixture_log()))
        text = release.render_section("## 0.9.0 (belum ditag)", groups, skipped, "fork point 8a18b2c")
        titles = [line for line in text.splitlines() if line.startswith("### ")]
        self.assertEqual(titles, ["### Fitur baru", "### Perbaikan", "### Performa", "### Dokumentasi"])
        self.assertIn("- **posing**: pose library thumbnails (`aaaaaaa`)", text)
        self.assertIn("- **dance**: tempo follows the Song slot **(breaking)** (`1111111`)", text)
        self.assertIn("- About shows the build id (`3333333`)", text)
        self.assertLess(text.index("aaaaaaa"), text.index("1111111"))
        self.assertIn("3 commit lain", text)

    def test_merge_keeps_older_releases(self):
        old = "# Changelog\n\nintro\n\n## 0.9.0 (belum ditag)\n\nstale\n\n## 0.8.0 (2026-11-01)\n\nkept\n"
        new = release.merge_changelog(old, "## 0.9.0 (belum ditag)\n\nfresh\n", "0.9.0")
        self.assertIn("fresh", new)
        self.assertNotIn("stale", new)
        self.assertIn("## 0.8.0 (2026-11-01)\n\nkept", new)
        self.assertLess(new.index("fresh"), new.index("kept"))
        self.assertTrue(new.startswith("# Changelog"))

    def test_next_version(self):
        groups, _ = release.group_commits(release.parse_log(fixture_log()))
        self.assertEqual(release.propose_next("0.9.0", groups), "0.10.0")
        only_fix = {"fix": groups["fix"]}
        self.assertEqual(release.propose_next("0.9.0", only_fix), "0.9.1")


def _git(root, *args):
    subprocess.run(["git", "-C", str(root)] + list(args), check=True, capture_output=True)


class RepoCase(unittest.TestCase):
    """A tiny repository shaped like Animate: bl_info, STATUS.md, CHANGELOG.md."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="e_01_repo_"))
        self.addCleanup(shutil.rmtree, self.root, True)
        _git(self.root, "init", "-q")
        _git(self.root, "config", "user.name", "test")
        _git(self.root, "config", "user.email", "test@example.invalid")
        _git(self.root, "config", "core.autocrlf", "false")
        self.write_versions("0.9.0", "0.9.0")
        (self.root / "CHANGELOG.md").write_text("# Changelog\n\n## 0.9.0 (belum ditag)\n\n- x\n", encoding="utf-8")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-q", "-m", "feat: first")

    def write_versions(self, status, bl_info):
        package = self.root / "setup_wizard"
        package.mkdir(exist_ok=True)
        (package / "__init__.py").write_text(
            'bl_info = {"name": "Animate", "version": (%s), "blender": (5, 2, 0)}\n' % ", ".join(bl_info.split(".")),
            encoding="utf-8")
        status_file = self.root / "docs" / "kyoushvi" / "STATUS.md"
        status_file.parent.mkdir(parents=True, exist_ok=True)
        status_file.write_text("# Status\n\nVersi add-on: **%s** (bl_info follows).\n" % status, encoding="utf-8")

    def tags(self):
        return subprocess.run(["git", "-C", str(self.root), "tag", "-l"], capture_output=True, text=True).stdout

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = release.main(["--root", str(self.root)] + list(args))
        return code, out.getvalue() + err.getvalue()


class VersionCheck(RepoCase):
    def test_match_is_green(self):
        ok, message = release.check_version("HEAD", root=self.root)
        self.assertTrue(ok, message)

    def test_mismatch_is_red(self):
        self.write_versions("0.10.0", "0.9.0")
        _git(self.root, "commit", "-q", "-am", "docs: status says 0.10.0")
        ok, message = release.check_version("HEAD", root=self.root)
        self.assertFalse(ok)
        self.assertIn("0.10.0", message)
        self.assertIn("0.9.0", message)
        code, text = self.run_main("--tag", "--dry-run")
        self.assertEqual(code, 1, text)
        self.assertEqual(self.tags(), "")


class TagGuard(RepoCase):
    def test_dirty_tree_refused(self):
        (self.root / "setup_wizard" / "__init__.py").write_text("bl_info = {'version': (0, 9, 0)}\n# edit\n",
                                                                 encoding="utf-8")
        code, text = self.run_main("--tag")
        self.assertEqual(code, 1, text)
        self.assertIn("dirty", text)
        self.assertEqual(self.tags(), "")

    def test_porcelain_paths_keep_the_first_letter(self):
        stripped = " M setup_wizard/a.py\nM  b.py\n?? notes.txt".strip()      # git() strips the leading blank
        self.assertEqual(release._porcelain_paths(stripped), ["setup_wizard/a.py", "b.py", "notes.txt"])

    def test_untracked_file_refused(self):
        (self.root / "notes.txt").write_text("x", encoding="utf-8")
        code, text = self.run_main("--tag")
        self.assertEqual(code, 1, text)
        self.assertEqual(self.tags(), "")

    def test_dry_run_on_clean_tree_makes_no_tag(self):
        code, text = self.run_main("--tag", "--dry-run")
        self.assertEqual(code, 0, text)
        self.assertIn("kyoushvi-v0.9.0", text)
        self.assertEqual(self.tags(), "")

    def test_changelog_must_name_the_version(self):
        (self.root / "CHANGELOG.md").write_text("# Changelog\n\n## Belum dirilis\n", encoding="utf-8")
        _git(self.root, "commit", "-q", "-am", "docs: changelog")
        code, text = self.run_main("--tag", "--dry-run")
        self.assertEqual(code, 1, text)
        self.assertIn("CHANGELOG", text)

    def test_tag_is_annotated_and_local_then_refused_twice(self):
        code, text = self.run_main("--tag")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.tags().split(), ["kyoushvi-v0.9.0"])
        kind = subprocess.run(["git", "-C", str(self.root), "cat-file", "-t", "kyoushvi-v0.9.0"],
                              capture_output=True, text=True).stdout.strip()
        self.assertEqual(kind, "tag")                                   # annotated, not lightweight
        code, text = self.run_main("--tag")
        self.assertEqual(code, 1, text)
        self.assertIn("already", text)

    def test_changelog_written_since_last_tag(self):
        _git(self.root, "tag", "-a", "kyoushvi-v0.9.0", "-m", "x")
        (self.root / "a.txt").write_text("a", encoding="utf-8")
        _git(self.root, "add", "a.txt")
        _git(self.root, "commit", "-q", "-m", "fix(ui): label fits")
        code, text = self.run_main("--changelog")
        self.assertEqual(code, 0, text)
        body = (self.root / "CHANGELOG.md").read_text(encoding="utf-8")
        new_section = body.split("## 0.9.0")[0]
        self.assertIn("## Belum dirilis", new_section)
        self.assertIn("label fits", new_section)
        self.assertNotIn("first", new_section)                          # before the tag: not in the new section
        self.assertRegex(body, r"## 0[.]9[.]0 [(][0-9]{4}-[0-9]{2}-[0-9]{2}[)]\s+- x")   # older section kept, retitled


if __name__ == "__main__":
    unittest.main()
