# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-16 semantic face layer, the parts without Blender: per-game control lists and the outcome measures.

The shape key names of the seven harness characters (WuWa Changli, Jinhsi, Carlotta; Endfield Yvonne; NTE Nanally,
Mint; AKE PMX Laevatain) were read from their setup results on 21 Nov 2026 (tests/kyoushvi/data/q16_face_keys.json,
names only). Thresholds come from the spec (docs/kyoushvi/specs/Q-16.md), not from the code under test.

    python -m unittest tests/kyoushvi/q16_face_semantic_test.py
"""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


profile = _load("q16_character_profile", "setup_wizard/kyoushvi/character_profile.py")
qa = _load("q16_qa_face", "tools/kyoushvi/qa/q16_face.py")
CHARACTERS = json.loads((ROOT / "tests/kyoushvi/data/q16_face_keys.json").read_text(encoding="utf-8"))
EYE_BROW_LOOK = [c for c in profile.CONTROL_IDS if profile.CONTROL[c][2] in ("EYES", "BROWS", "LOOK")]


class Controls(unittest.TestCase):
    def test_every_game_character_has_every_control(self):
        # the spec: about two dozen controls on every game's characters; the stamped games have all of them
        for name, data in CHARACTERS.items():
            if name == "Laevatain":
                continue
            found = profile.face_controls(data["keys"], data["game"])
            self.assertEqual(sorted(set(profile.CONTROL_IDS) - set(found)), [], name)

    def test_pmx_character_without_look_keys(self):
        # Laevatain (PMX on an Endfield rig) moves her eyes with bones, so she has no look keys; her blinks, winks,
        # brows and four of the eye shapes are found under their MMD names
        found = profile.face_controls(CHARACTERS["Laevatain"]["keys"], CHARACTERS["Laevatain"]["game"])
        for control in ("BLINK", "WINK_L", "WINK_R", "EYES_HAPPY", "EYES_WIDE", "EYES_HALF", "EYES_ANGRY",
                        "BROW_UP", "BROW_DOWN", "BROW_ANGRY", "BROW_SAD", "BROW_HAPPY", "MOUTH_SURPRISED"):
            self.assertIn(control, found)
        self.assertNotIn("LOOK_LEFT", found)

    def test_keys_exist_on_the_character(self):
        for name, data in CHARACTERS.items():
            names = set(data["keys"])
            for control, keys in profile.face_controls(data["keys"], data["game"]).items():
                self.assertTrue(set(keys) <= names, (name, control, keys))

    def test_left_is_the_characters_left(self):
        # measured: WuWa .L, Endfield _L, NTE _L / _l and PMX _L keys move the +X eye (the character's left)
        for name, data in CHARACTERS.items():
            found = profile.face_controls(data["keys"], data["game"])
            left, right = found["WINK_L"], found["WINK_R"]
            self.assertNotEqual(left, right, name)
            self.assertTrue(all(k.lower().endswith(("l", ".l", "_l")) for k in left) or "２" in left[0], (name, left))

    def test_unsafe_keys_never_used(self):
        names = CHARACTERS["Nanally"]["keys"]
        used = {k for keys in profile.face_controls(names, profile.NTE).values() for k in keys}
        self.assertFalse(used & set(profile.unsafe_face_keys(names, profile.NTE)))

    def test_own_game_first(self):
        # a key that exists under two games' names is taken from the character's own game list first
        names = ["E_Close", "Blink"]
        self.assertEqual(profile.control_keys("BLINK", names, profile.WUWA), ("E_Close",))
        self.assertEqual(profile.control_keys("BLINK", names, profile.ENDFIELD), ("Blink",))

    def test_case_of_a_name(self):
        self.assertEqual(profile.control_keys("WINK_L", ["biyan_l", "biyan_r"], profile.NTE), ("biyan_l",))

    def test_a_set_needs_all_its_keys(self):
        self.assertEqual(profile.control_keys("EYES_HAPPY", ["E_Smile_L"], profile.WUWA), ())


class Measures(unittest.TestCase):
    def test_blinks(self):
        times = [i / 30.0 for i in range(31)]
        values = [0.0] * 31
        for i, v in zip(range(10, 17), (0.5, 1.0, 1.0, 0.75, 0.5, 0.25, 0.0)):
            values[i] = v
        found = qa.blinks(values, times)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0].start, 9 / 30.0)
        self.assertAlmostEqual(found[0].end, 16 / 30.0)
        self.assertLess(found[0].closing, found[0].opening)

    def test_darts(self):
        times = [i / 30.0 for i in range(20)]
        gazes = [(0.0, 0.0)] * 5 + [(0.1, 0.0)] * 10 + [(0.1, 0.05)] * 5
        found = qa.darts(gazes, times)
        self.assertEqual(len(found), 2)
        self.assertAlmostEqual(found[0].size, 0.1)
        self.assertAlmostEqual(found[0].end - found[0].start, 1 / 30.0)

    def test_per_minute_and_error(self):
        self.assertAlmostEqual(qa.per_minute(17, 60.0), 17.0)
        self.assertAlmostEqual(qa.gaze_error([(0.2, 0.0)], [(0.0, 0.0)])[0], 0.2 * qa.FULL_LOOK_DEG)

    def test_unmatched_controls(self):
        self.assertEqual(qa.unmatched_controls(["B_Anger", "S_01", "E_Smile_L"]), ["BROW_ANGRY", "EYES_HAPPY"])

    def test_wuwa_ground_truth_keys_exist(self):
        names = set(CHARACTERS["Changli"]["keys"])
        for control, keys in qa.WUWA_CONTROL_KEYS.items():
            self.assertTrue(set(keys) <= names, control)


if __name__ == "__main__":
    unittest.main()
