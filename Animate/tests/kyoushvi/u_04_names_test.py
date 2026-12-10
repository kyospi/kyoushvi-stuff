# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""U-04 human names, the parts without Blender: the display-name rule and the friendly face slider labels.

The names of the 8 harness characters (rig name, rig["gacha_character"], game, setup folder) and the face slider keys
of Changli, Yvonne, Nanally, Mint and Laevatain were read from their setup results on 1 Dec 2026, read-only
(tests/kyoushvi/data/u_04_names.json, names only). Thresholds come from the ROADMAP-10 row U-04 and audit UX-11, not
from the code under test (spec docs/kyoushvi/specs/U-04.md).

    python -m unittest tests/kyoushvi/u_04_names_test.py
"""
import importlib.util
import json
import re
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


profile = _load("u04_character_profile", "setup_wizard/kyoushvi/character_profile.py")
DATA = json.loads((ROOT / "tests/kyoushvi/data/u_04_names.json").read_text(encoding="utf-8"))["characters"]
# The names players know (the harness folders, the WuWa wiki names), not what the code makes of the model names
KNOWN = {"Changli": "Changli", "Jinhsi": "Jinhsi", "Carlotta": "Carlotta", "Yvonne": "Yvonne", "Nanally": "Nanally",
         "Mint": "Mint", "Elyms": "Elyms", "Laevatain": "Laevatain"}
FRIENDLY_SHARE = 0.80          # ROADMAP U-04 / UX-11 verify: 80 % or more of the face sliders have a mapped label
MEASURED = ("Changli", "Yvonne", "Nanally")   # the brief's three (WuWa, Endfield, NTE)
CODE_LIKE = re.compile(r"\d|^R\d+T\d+|md\d|rig$|^RIG-", re.IGNORECASE)


def rig_of(who, folder=True, typed=""):
    entry = DATA[who]
    rig = {"gacha_character": entry["gacha_character"], profile.GAME_KEY: entry["game"]}
    if folder:
        rig[profile.SOURCE_KEY] = entry["folder"]
    if typed is not None:
        rig[profile.NAME_EDIT] = typed
    return rig


class DisplayName(unittest.TestCase):
    def test_eight_harness_characters_from_the_model_name(self):
        """Old files have no setup folder on the rig: the model name alone gives the known name."""
        got = {who: profile.display_name(rig_of(who, folder=False), DATA[who]["rig"]) for who in KNOWN}
        print("U04 names from the model name:", got)
        self.assertEqual(got, KNOWN)

    def test_eight_harness_characters_from_the_setup_folder(self):
        got = {who: profile.display_name(rig_of(who), DATA[who]["rig"]) for who in KNOWN}
        print("U04 names from the setup folder:", got)
        for who, name in got.items():
            self.assertTrue(name.lower().startswith(KNOWN[who].lower()), (who, name))   # Mint: "Mint swimsuit"
            self.assertFalse(CODE_LIKE.search(name), (who, name))

    def test_wuwa_code_is_never_shown(self):
        self.assertEqual(profile.model_display_name("R2T1ChangliMd10011", profile.WUWA), "Changli")
        self.assertEqual(profile.model_display_name("R2T1Changlimd10011"), "Changli")   # game unknown: any rule
        self.assertEqual(profile.folder_display_name("D:/rips/R2T1Jinximd10011.fbx", profile.WUWA), "Jinhsi")
        self.assertEqual(profile.folder_display_name(r"C:\WUWA\CHARACTER\Changli\Default", profile.WUWA),
                         "Changli")

    def test_typed_name_wins_and_clearing_it_gives_the_rule_back(self):
        self.assertEqual(profile.display_name(rig_of("Changli", typed="Changli (Shot 2)")), "Changli (Shot 2)")
        self.assertEqual(profile.display_name(rig_of("Changli", typed="   ")), "Changli")
        self.assertEqual(profile.rule_display_name(rig_of("Changli", typed="X")), "Changli")

    def test_generic_folders_fall_back_to_the_model(self):
        rig = {"gacha_character": "R2T1Kamolamd10011", profile.GAME_KEY: profile.WUWA,
               profile.SOURCE_KEY: "C:/Users/me/Downloads/Default"}
        self.assertEqual(profile.display_name(rig), "Carlotta")
        self.assertEqual(profile.display_name({}, "MyRig"), "MyRig")
        self.assertEqual(profile.display_name(None, "MyRig"), "MyRig")


class FaceLabels(unittest.TestCase):
    def labels(self, who):
        entry = DATA[who]
        return entry["face_keys"], profile.face_labels(entry["face_keys"], entry["game"])

    def test_eighty_percent_of_face_sliders_have_a_friendly_label(self):
        total = friendly = 0
        for who in MEASURED:
            keys, labels = self.labels(who)
            mapped = [k for k in keys if labels[k] and labels[k] != k]
            share = len(mapped) / len(keys)
            print("U04 %s: %d/%d face sliders with a friendly label (%.0f %%)" % (who, len(mapped), len(keys),
                                                                                   100 * share))
            self.assertGreaterEqual(share, FRIENDLY_SHARE, (who, [k for k in keys if k not in mapped]))
            total, friendly = total + len(keys), friendly + len(mapped)
        print("U04 all three: %d/%d (%.0f %%)" % (friendly, total, 100.0 * friendly / total))

    def test_q16_names_come_first(self):
        _keys, labels = self.labels("Changli")
        self.assertEqual(labels["E_Close"], "Blink")
        self.assertEqual(labels["Pupil_L"], "Look left")
        self.assertEqual(labels["E_Close.L"], "Wink left")
        self.assertEqual(labels["E_Smile_L"], "Happy eyes ^ ^ L")
        _keys, labels = self.labels("Yvonne")
        self.assertEqual(labels["Blink"], "Blink")
        self.assertEqual(labels["eye_offset_l_L"], "Look left L")
        _keys, labels = self.labels("Nanally")
        self.assertEqual(labels["biyan"], "Blink")
        self.assertEqual(labels["look_U"], "Look up")

    def test_one_label_names_one_slider(self):
        for who in ("Changli", "Yvonne", "Nanally", "Mint", "Laevatain"):
            keys, labels = self.labels(who)
            shown = [labels[k] or k for k in keys]
            self.assertEqual(len(set(s.lower() for s in shown)), len(shown), who)

    def test_unknown_words_stay_raw(self):
        self.assertEqual(profile.face_labels(["S_05", "B_AH_L"], profile.WUWA), {"S_05": "", "B_AH_L": ""})
        self.assertEqual(profile.face_labels(["zixing"], profile.NTE), {"zixing": ""})
        self.assertEqual(profile.face_labels(["Brow_Wiggle"], ""), {"Brow_Wiggle": ""})   # no game, no guess

    def test_readings(self):
        cases = {(profile.WUWA, "A"): "Vowel A", (profile.WUWA, "Pupil_Down.R"): "Pupils down R",
                 (profile.WUWA, "L_F"): "Shoulder L front", (profile.WUWA, "C_ZL_Face"): "Cheek L",
                 (profile.ENDFIELD, "brow_angry_l_L"): "Brows angry big L",
                 (profile.ENDFIELD, "mouth_o_happy"): "Mouth vowel O happy",
                 (profile.NTE, "EL_Doubt_02_CLO"): "Eyes doubtful closed 2",
                 (profile.NTE, "TDS_leizhu_04"): "Effect teardrops 4", (profile.NTE, "fennu_zui"): "Angry mouth"}
        for (game, name), want in cases.items():
            self.assertEqual(profile.face_labels([name], game)[name], want, name)


if __name__ == "__main__":
    unittest.main()
