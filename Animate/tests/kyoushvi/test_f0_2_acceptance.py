# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F0.2 acceptance (spec K1-K5) against the reports written by the setup harness.

    python E:\\Keshii\\Dev\\test-runs\\run_tests.py
    python -m unittest tests/kyoushvi/test_f0_2_acceptance.py

The expected values describe the 14 Nov 2026 test assets after F0.3, F0.4 and F0.5.
When one of those features removes a warning, update the matching expectation here.
Tests skip when the harness has not produced a report (the game assets are not in the repo).
"""
import json
import os
import unittest
from pathlib import Path

RUNS = Path(os.environ.get("KYOUSHVI_TEST_RUNS", r"E:\Keshii\Dev\test-runs"))


def load(game):
    path = RUNS / game / "setup_report.json"
    if not path.is_file():
        raise unittest.SkipTest("no harness report at %s" % path)
    return json.loads(path.read_text(encoding="utf-8"))


def names(report, category, level=None):
    return sorted(f["name"] for f in report["findings"]
                  if f["category"] == category and (level is None or f["level"] == level))


class SetupReportAcceptance(unittest.TestCase):
    def assert_all_steps_done(self, report):
        self.assertTrue(report["steps"], "no steps recorded")
        self.assertEqual({step["state"] for step in report["steps"]}, {"done"}, report["steps"])

    def test_k1_nte_borrows_the_face_textures_and_reports_what_the_rip_lacks(self):
        # Before F0.3/F0.4 this report held face_d, eyes_d and four missing shader images.
        report = load("NEVERNESS_TO_EVERNESS")
        self.assertEqual(report["status"], "SUCCESS_WITH_WARNINGS")
        self.assertEqual(names(report, "character_texture", "warning"), ["T_player_010_nanally_hair_02_d.png"])
        self.assertEqual(names(report, "shader_texture"), [])
        borrowed = names(report, "borrowed_file", "note")
        for texture in ("T_player_010_nanally_face_d.png", "T_player_010_nanally_eyes_d.png"):
            self.assertIn(texture, borrowed)

    def test_k2_wuwa_has_no_skipped_step_since_f0_5(self):
        # Before F0.5 this report held "WUWA HEAD: merging eye highlight" (bug B-07).
        report = load("WUTHERING_WAVES")
        self.assertEqual(names(report, "skipped_step"), [])
        self.assertEqual(names(report, "setup_texture", "warning"), ["T_EyesSecondHeightLight04_EG.png"])

    def test_k3_endfield_reports_its_known_problems(self):
        # Before F0.5 this report also held "AKE SETUP: setting HC Child Of inverse" (bug B-08).
        report = load("ARKNIGHTS_ENDFIELD")
        self.assertEqual(names(report, "skipped_step"), [])
        self.assertEqual(names(report, "blender_data_error"), [])       # B-11 is a note since it was traced
        self.assertEqual(names(report, "compositor_import", "note"), ["NTCompositing Nodetree"])
        self.assertEqual(len(names(report, "importer_fallback", "note")), 1)

    def test_k4_one_line_per_texture_file_not_per_attempt(self):
        for game, distinct_files in (("WUTHERING_WAVES", 18), ("ARKNIGHTS_ENDFIELD", 21),
                                     ("NEVERNESS_TO_EVERNESS", 27)):
            with self.subTest(game=game):
                report = load(game)
                searched = set(names(report, "texture_search")) | set(names(report, "shader_texture"))
                self.assertEqual(len(searched), distinct_files)

    def test_k5_every_step_of_each_game_is_recorded_as_done(self):
        for game in ("WUTHERING_WAVES", "ARKNIGHTS_ENDFIELD", "NEVERNESS_TO_EVERNESS"):
            with self.subTest(game=game):
                self.assert_all_steps_done(load(game))


if __name__ == "__main__":
    unittest.main()
