# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-71 the per-game list of face shape keys that break the mesh (character_profile.py, plain Python, no bpy).

The names are the mouth keys of the NTE test characters Nanally and Mint (harness results, 20 Nov 2026) plus
WuWa, Endfield and PMX mouth keys, so the checks are on real names, not on the patterns themselves.

    python -m unittest tests/kyoushvi/s1_71_character_profile_test.py
"""
import importlib.util
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard/kyoushvi/character_profile.py"
spec = importlib.util.spec_from_file_location("character_profile_under_test", SOURCE)
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)

NTE = "NEVERNESS_TO_EVERNESS"
NTE_CLO = ["jawOpen_Angry_01_CLO", "jawOpen_CatMouth_CLO", "jawOpen_Chew_01_CLO", "jawOpen_Despise_01_CLO",
           "jawOpen_Doubt_01_CLO", "jawOpen_Evil_01_CLO", "jawOpen_Feeling_01_CLO", "jawOpen_Happy_01_CLO",
           "jawOpen_Sad_01_CLO", "jawOpen_Smile_01_CLO", "jawOpen_Surprised_01_CLO", "jawOpen_Thorny_01_CLO",
           "jawOpen_Tired_01_CLO"]
NTE_SAFE = ["jawOpen", "jawOpen_a", "jawOpen_yi", "jawOpen_wu", "jawOpen_ei", "jawOpen_o", "jawOpen_Angry_01_OP",
            "jawOpen_CatMouth_OP", "jawOpen_Happy_01_OP", "jawOpen_Feeling_02_OP", "jawOpen_Shout_01_OP",
            "EL_Angry_01_CLO", "EL_Happy_l_CLO", "EL_Smile_01_CLO", "TD_LickMouth_R", "TD_LickMouth_C", "TD_Hate",
            "TD_Sweaty", "buman_zui", "daxiao_zui", "weixiao_zui", "Blink_L"]
OTHER_GAMES = ["A", "I", "U", "E", "O", "M_Smile_L", "M_Laugh", "mouth_happy_m", "mouth_angry_m", "あ", "にやり",
               "Mouth_Neko02", "vrc.v_aa", "Fcl_MTH_A"]


class UnsafeFaceKeyTests(unittest.TestCase):
    def test_nte_characters_lose_exactly_the_pout_sticker_and_the_clo_family(self):
        names = NTE_SAFE + ["TD_Pout"] + NTE_CLO
        unsafe = profile.unsafe_face_keys(names, NTE)
        self.assertEqual(list(unsafe), ["TD_Pout"] + NTE_CLO)
        self.assertEqual(profile.safe_face_keys(names, NTE), NTE_SAFE)
        self.assertTrue(all(unsafe.values()), "every left-out key has a reason for the report")

    def test_open_partners_eye_correctives_and_other_td_keys_stay(self):
        for name in NTE_SAFE:
            self.assertEqual(profile.face_key_problem(name, NTE), "", name)

    def test_names_differ_only_in_case_or_suffix_are_not_caught(self):
        for name in ("td_pout", "TD_Pout_02", "jawOpen_Angry_01_CLOSE", "jawopen_angry_01_clo", "jawOpen__CLO"):
            self.assertEqual(profile.face_key_problem(name, NTE), "", name)

    def test_the_list_is_per_game(self):
        names = NTE_SAFE + ["TD_Pout"] + NTE_CLO
        for game in ("WUTHERING_WAVES", "ARKNIGHTS_ENDFIELD"):
            self.assertEqual(profile.safe_face_keys(names, game), names, game)
        self.assertEqual(profile.safe_face_keys(names, ""), NTE_SAFE, "no game stamp: every game's list counts")

    def test_other_games_mouth_keys_are_safe_everywhere(self):
        self.assertEqual(profile.safe_face_keys(OTHER_GAMES, ""), OTHER_GAMES)

    def test_game_comes_from_the_rig_stamp(self):
        self.assertEqual(profile.game_of({"gacha_game": NTE}), NTE)
        self.assertEqual(profile.game_of({}), "")
        self.assertEqual(profile.game_of(None), "")

    def test_report_line_is_short(self):
        self.assertEqual(profile.describe_unsafe(["TD_Pout"]), "TD_Pout")
        self.assertEqual(profile.describe_unsafe(["TD_Pout"] + NTE_CLO),
                         "TD_Pout, jawOpen_Angry_01_CLO, jawOpen_CatMouth_CLO and 11 more")


if __name__ == "__main__":
    unittest.main()
