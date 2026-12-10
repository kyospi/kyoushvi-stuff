# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-12: STATUS.md follows its own rules, agrees with BUGS.md and bl_info, and never claims more than was checked.

Spec: docs/kyoushvi/specs/P0-12.md. No Blender.

    python -m unittest tests/kyoushvi/p0_12_status_test.py

The rules (STATUS.md, "Aturan status"): a fixed set of states; only Kyoushvi's dated message makes a row
accepted; at most 2 rows in trial; an open Kritis/Sedang/Rendah bug makes its row "failed B-xx"; every bug in
BUGS.md belongs to a row; a criterion an open bug hits is "not met"; the counts written in the file are the
counts of its table; the add-on version is bl_info's.
"""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "kyoushvi"
STATES = {"built", "in trial", "fixed, awaiting re-check", "accepted", "cut"}
CRITERIA = {"met", "not met", "not measured", "measured (agent)"}
HARMLESS = {"perlu cek", "tidak berbahaya"}   # tiers whose open bugs do not fail a row
DATE = re.compile(r"\b\d{1,2} (Jan|Feb|Mar|Apr|Mei|May|Jun|Jul|Agu|Aug|Sep|Okt|Oct|Nov|Des|Dec) 20\d\d\b")


def table(text, heading):
    """Rows (lists of cells) of the first Markdown table after `heading`."""
    part = text.split(heading, 1)[1]
    rows = []
    for line in part.splitlines()[1:]:
        if line.startswith("## "):
            break
        if line.startswith("|") and not re.match(r"^\|\s*-", line):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows[1:]   # without the header row


def state_of(cell):
    match = re.fullmatch(r"`([^`]+)`", cell)
    return match.group(1) if match else None


def bugs():
    """{B-xx: (tier, status text)} from BUGS.md's summary table."""
    found = {}
    for line in (DOCS / "BUGS.md").read_text(encoding="utf-8").split("## Detail")[0].splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and re.fullmatch(r"B-\d+", cells[0]):
            found[cells[0]] = (cells[1].lower(), cells[-1])
    return found


def is_open(status_text):
    return "terbuka" in status_text.lower()


class StatusRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (DOCS / "STATUS.md").read_text(encoding="utf-8")
        cls.rows = table(cls.text, "## Fitur")
        cls.scorecard = table(cls.text, "## Kriteria sukses")
        cls.bugs = bugs()

    def test_every_row_has_a_known_state(self):
        self.assertGreater(len(self.rows), 20)
        for row in self.rows:
            state = state_of(row[2])
            self.assertTrue(state in STATES or re.fullmatch(r"failed B-\d+", state or ""), row)

    def test_ids_are_unique(self):
        ids = [row[0] for row in self.rows]
        self.assertEqual(len(ids), len(set(ids)))

    def test_only_a_dated_message_from_kyoushvi_accepts_a_row(self):
        for row in self.rows:
            if state_of(row[2]) == "accepted":
                self.assertIn("Kyoushvi", row[3], row)
                self.assertRegex(row[3], DATE)

    def test_at_most_two_rows_are_in_trial(self):
        self.assertLessEqual(sum(1 for row in self.rows if state_of(row[2]) == "in trial"), 2)

    def test_every_bug_belongs_to_a_row(self):
        listed = {bug for row in self.rows for bug in re.findall(r"B-\d+", row[4])}
        self.assertEqual(set(self.bugs) - listed, set())
        self.assertEqual(listed - set(self.bugs), set())

    def test_an_open_bug_fails_its_row_and_a_failed_row_names_an_open_bug(self):
        for row in self.rows:
            state = state_of(row[2])
            for bug in re.findall(r"B-\d+", row[4]):
                tier, status = self.bugs[bug]
                if is_open(status) and tier not in HARMLESS:
                    self.assertEqual(state, "failed " + bug, row)
            if state and state.startswith("failed "):
                bug = state.split()[1]
                self.assertIn(bug, row[4])
                self.assertTrue(is_open(self.bugs[bug][1]), "%s is not open in BUGS.md" % bug)

    def test_criteria_hit_by_an_open_bug_are_not_met(self):
        for row in self.scorecard:
            state = state_of(row[3])
            self.assertIn(state, CRITERIA, row)
            open_hits = [bug for bug in re.findall(r"B-\d+", " ".join(row)) if is_open(self.bugs[bug][1])]
            if open_hits:
                self.assertEqual(state, "not met", row)
            if state == "met":
                self.assertIn("Kyoushvi", row[2], row)
        walk = [row for row in self.scorecard if "walk" in row[0].lower()]
        self.assertTrue(walk)
        if is_open(self.bugs["B-21"][1]):   # B-21: the walk runs twice too fast at 60 fps
            self.assertTrue(all(state_of(row[3]) == "not met" for row in walk), walk)

    def test_the_counts_written_down_are_the_counts_of_the_table(self):
        states = [state_of(row[2]) for row in self.rows]
        count = {
            "accepted": states.count("accepted"), "in trial": states.count("in trial"),
            "failed": sum(1 for state in states if state.startswith("failed ")),
            "fixed, awaiting re-check": states.count("fixed, awaiting re-check"),
            "built": states.count("built"), "cut": states.count("cut"),
        }
        line = re.search(r"^Jumlah: (\d+) baris; (.*)$", self.text, re.M)
        self.assertIsNotNone(line)
        self.assertEqual(int(line.group(1)), len(self.rows))
        written = {name: int(number) for name, number in re.findall(r"`([^`]+)` (\d+)", line.group(2))}
        self.assertEqual(written, count)
        accepted = [row for row in self.scorecard if "`accepted`" in row[0]][0]
        share = re.search(r"(\d+) dari (\d+)", accepted[2])
        self.assertEqual((int(share.group(1)), int(share.group(2))), (count["accepted"], len(self.rows) - count["cut"]))

    def test_the_addon_version_is_the_one_named_here(self):
        named = re.search(r"Versi add-on: \*\*(\d+\.\d+\.\d+)\*\*", self.text).group(1)
        source = (ROOT / "setup_wizard" / "__init__.py").read_text(encoding="utf-8")
        for node in ast.parse(source).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "bl_info" for t in node.targets):
                version = ".".join(str(part) for part in ast.literal_eval(node.value)["version"])
        self.assertEqual(version, named)

    def test_the_prd_points_here_instead_of_keeping_its_own_status(self):
        prd = (DOCS / "PRD.md").read_text(encoding="utf-8")
        section = prd.split("### 0.1", 1)[1].split("### 0.2", 1)[0]
        self.assertIn("STATUS.md", section)
        self.assertNotIn("menunggu dicoba Kyoushvi |", section)   # the old per-feature table is gone
        self.assertNotIn("5 dari 5 terpenuhi", prd.replace("\"5 dari 5 terpenuhi\" padahal", ""))
        criteria = prd.split("## 3.", 1)[1].split("## 4.", 1)[0]
        self.assertIn("STATUS.md", criteria)


if __name__ == "__main__":
    unittest.main()
