# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-26 game detection and launch gate, plain Python (no Blender, no game assets).

    python -m unittest tests/kyoushvi/q_26_launch_test.py

Spec: docs/kyoushvi/specs/Q-26.md. Finding: SETUP-17 (AUDIT-10.json).
"""
import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi" / "game_detect.py"
spec = importlib.util.spec_from_file_location("game_detect_q26", SOURCE)
game_detect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(game_detect)


class Q26LaunchGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def make_files(self, rel, files):
        folder = self.root / rel
        folder.mkdir(parents=True, exist_ok=True)
        for name in files:
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"x")
        return folder

    def make_zip(self, name, entries):
        path = self.root / name
        with zipfile.ZipFile(path, "w") as handle:
            for entry in entries:
                handle.writestr(entry, b"x")
        return path

    def test_unknown_folder_asks_instead_of_guessing(self):
        folder = self.make_files("Mystery", ["body.fbx", "skin.png"])
        gate = game_detect.launch_gate(str(folder))
        self.assertIsNone(gate["game"])
        self.assertEqual(gate["how"], "ask")
        self.assertEqual(gate["pmx"], "")
        self.assertIn("Mystery", gate["why"])

    def test_known_folder_is_detected_without_asking(self):
        folder = self.make_files("Changli", ["R2T1ChangLiMd10011.fbx", "T_R2T1ChangLiMd10011Hair_D.png"])
        gate = game_detect.launch_gate(str(folder))
        self.assertEqual((gate["game"], gate["how"]), ("WUTHERING_WAVES", "detected"))

    def test_zip_is_detected_from_its_contents_not_its_parent_folder(self):
        # A zip placed next to WuWa files must be judged only by its own archive entries.
        self.make_files(".", ["R2T1ChangLiMd10011.fbx"])
        unknown_zip = self.make_zip("Mystery.zip", ["Mystery/body.fbx", "Mystery/skin.png"])
        wuwa_zip = self.make_zip("Changli.zip", ["Changli/R2T1ChangLiMd10011.fbx"])
        self.assertIsNone(game_detect.detect_game(str(unknown_zip)))
        self.assertEqual(game_detect.launch_gate(str(unknown_zip))["how"], "ask")
        self.assertEqual(game_detect.detect_game(str(wuwa_zip)), "WUTHERING_WAVES")
        self.assertEqual(game_detect.launch_gate(str(wuwa_zip))["how"], "detected")

    def test_7z_cannot_be_inspected_and_always_asks(self):
        archive = self.root / "mystery.7z"
        archive.write_bytes(b"7z\xbc\xaf\x27\x1c")
        gate = game_detect.launch_gate(str(archive))
        self.assertIsNone(gate["game"])
        self.assertEqual(gate["how"], "ask")
        self.assertIn(".7z", gate["why"])

    def test_pmx_file_and_pmx_only_folder_route_to_pmx_and_ask_when_unnamed(self):
        folder = self.make_files("MMD", ["Laevatain.pmx", "tex_body.png"])
        pmx = folder / "Laevatain.pmx"
        for target in (str(pmx), str(folder)):
            gate = game_detect.launch_gate(target)
            self.assertIsNone(gate["game"])
            self.assertEqual(gate["how"], "ask")
            self.assertEqual(Path(gate["pmx"]), pmx)
            self.assertIn(".pmx", gate["why"])

    def test_pmx_with_game_textures_detects_game_and_still_reports_pmx(self):
        folder = self.make_files("Laevatain", ["Laevatain.pmx", "T_actor_laevat_body_01_D.png"])
        gate = game_detect.launch_gate(str(folder))
        self.assertEqual(gate["game"], "ARKNIGHTS_ENDFIELD")
        self.assertEqual(gate["how"], "detected")
        self.assertEqual(Path(gate["pmx"]), folder / "Laevatain.pmx")

    def test_mixed_fbx_and_pmx_folder_keeps_fbx_path(self):
        folder = self.make_files("Mixed", ["hero.fbx", "hero.pmx"])
        self.assertEqual(game_detect.pmx_model(str(folder)), "")

    def test_zip_with_only_pmx_mentions_pmx_and_asks(self):
        archive = self.make_zip("mmd.zip", ["Hero/Hero.pmx", "Hero/tex.png"])
        gate = game_detect.launch_gate(str(archive))
        self.assertIsNone(gate["game"])
        self.assertEqual(gate["how"], "ask")
        self.assertIn(".pmx", gate["why"])

    def test_remembered_pick_satisfies_launch_gate_without_asking_again(self):
        folder = self.make_files("Mystery2", ["body.fbx"])
        picks = {game_detect.path_key(str(folder)): "ARKNIGHTS_ENDFIELD"}
        gate = game_detect.launch_gate(str(folder), picks)
        self.assertEqual((gate["game"], gate["how"]), ("ARKNIGHTS_ENDFIELD", "picked"))

    def test_is_gated_covers_animate_operators_only(self):
        self.assertTrue(game_detect.is_gated(SimpleNamespace(bl_idname="kyoushvi.setup_character")))
        self.assertTrue(game_detect.is_gated(SimpleNamespace(bl_idname="KYOUSHVI_OT_setup_character")))
        self.assertTrue(game_detect.is_gated(SimpleNamespace(bl_idname="kyoushvi.pick_game")))
        self.assertFalse(game_detect.is_gated(SimpleNamespace(bl_idname="hoyoverse.setup_wizard_ui")))
        self.assertFalse(game_detect.is_gated(None))

    def test_empty_or_none_path_asks_without_crashing(self):
        for bad in (None, ""):
            gate = game_detect.launch_gate(bad)
            self.assertIsNone(gate["game"])
            self.assertEqual(gate["how"], "ask")


if __name__ == "__main__":
    unittest.main()
