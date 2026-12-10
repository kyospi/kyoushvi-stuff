# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F1.4 game detection from a character folder's file names (plain Python, no assets).

    python -m unittest tests/kyoushvi/test_f1_4_game_detect.py
"""
import importlib.util
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard/kyoushvi/game_detect.py"
spec = importlib.util.spec_from_file_location("game_detect_under_test", SOURCE)
game_detect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(game_detect)

SAMPLES = {
    "WUTHERING_WAVES": ["R2T1ChangLiMd10011.uemodel", "Textures/T_R2T1ChangLiMd10011Face_D.png",
                        "Materials/MI_R2T1ChangLiMd10011Face.json"],
    "ARKNIGHTS_ENDFIELD": ["Yvonne.fbx", "Textures/T_actor_yvonne_body_01_D.png",
                           "Textures/T_actor_yvonne_face_01_D.png"],
    "NEVERNESS_TO_EVERNESS": ["player_010_nanally_skin.uemodel", "T_player_010_nanally_02_d.png",
                              "MI_player_010_nanally_face.json"],
    "GENSHIN_IMPACT": ["Cs_Avatar_Girl_Sword_Furina.fbx", "Avatar_Girl_Sword_Furina_Tex_Body_Diffuse.png"],
    "HONKAI_STAR_RAIL": ["Avatar_Acheron_00.fbx", "Avatar_Acheron_00_Body_Color.png",
                         "Avatar_Acheron_00_Body_LightMap.png"],
}


class GameDetectTests(unittest.TestCase):
    def make(self, names):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for name in names:
            path = Path(temp.name) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")
        return temp.name

    def test_each_supported_naming_pattern_is_recognised(self):
        for game, names in SAMPLES.items():
            with self.subTest(game=game):
                self.assertEqual(game_detect.detect_game(self.make(names)), game)

    def test_an_unknown_folder_gives_no_guess(self):
        self.assertIsNone(game_detect.detect_game(self.make(["model.fbx", "diffuse.png"])))

    def test_a_missing_folder_gives_no_guess(self):
        self.assertIsNone(game_detect.detect_game(r"Z:\no\such\folder"))

    def test_a_model_file_is_detected_through_its_folder(self):
        folder = self.make(SAMPLES["ARKNIGHTS_ENDFIELD"])
        self.assertEqual(game_detect.detect_game(str(Path(folder) / "Yvonne.fbx")), "ARKNIGHTS_ENDFIELD")

    def test_the_game_with_the_most_matching_files_wins(self):
        names = SAMPLES["WUTHERING_WAVES"] + ["T_actor_common_matcap_05_D.png"]
        self.assertEqual(game_detect.detect_game(self.make(names)), "WUTHERING_WAVES")

    def test_a_kept_pick_of_a_game_the_list_does_not_have_is_dropped(self):
        # merged review 26 Nov 2026 (LOW 4): a .blend's pick was used without a check and the launch failed
        known = {"WUTHERING_WAVES", "NEVERNESS_TO_EVERNESS"}
        kept = {"c:\\a": "WUTHERING_WAVES", "c:\\b": "NOT_A_GAME", "c:\\c": "", "": "WUTHERING_WAVES",
                "c:\\d": "wuthering_waves"}
        self.assertEqual(game_detect.clean_picks(kept, known), {"c:\\a": "WUTHERING_WAVES"})
        self.assertEqual(game_detect.clean_picks(["WUTHERING_WAVES"], known), {})
        self.assertEqual(game_detect.clean_picks(None, known), {})


if __name__ == "__main__":
    unittest.main()
