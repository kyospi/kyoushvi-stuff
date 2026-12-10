# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F0.3 smart texture search, runnable with plain Python (no Blender, no game assets).

    python -m unittest tests/kyoushvi/test_f0_3_texture_search.py

Builds a tiny fake rip that mirrors how the NTE 1.4 rip spreads one character's files
over several outfit folders. Spec: docs/kyoushvi/specs/F0.3.md.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi"


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_under_test", ROOT / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def game_path(name):
    return "/Game/Characters/Player/Hero/%s.%s" % (name, name)


class TextureSearchTests(unittest.TestCase):
    def setUp(self):
        self.search = load("texture_search")
        self.temp = tempfile.TemporaryDirectory()
        rip = Path(self.temp.name) / "rip"
        self.hero = rip / "Character" / "Hero" / "Hero"
        files = {
            "Character/Hero/Hero/model.uemodel": "",
            "Character/Hero/Hero/T_own_d.png": "",
            "Character/Hero/Hero/MI_face.json": json.dumps({"Textures": {
                "BaseColor": game_path("T_face_d"), "LightMap": game_path("T_face_m"),
                "Ramp": game_path("T_curve"), "Own": game_path("T_own_d"),
                "Hair": game_path("T_hair_d"), "Default": game_path("T_default")}}),
            "Character/Hero/Hero swimsuit/T_face_d.png": "",
            "Character/Hero/Hero nighty/T_face_m.png": "",
            "Character/Hero/Hero nighty/MI_eyelash.json": json.dumps({"Textures": {"BaseColor": game_path("T_lash_d")}}),
            "Character/Hero/Hero nighty/T_lash_d.png": "",
            "Character/Hero/Prop/Rock/T_curve.hdr": "",
            "Character/Other/Other/T_face_d.png": "",
            "Character/Other/Other/Matcap05.png": "",
            "Texture/CoreMaterials/DefaultTextures/T_default.png": "",
        }
        for relative, content in files.items():
            path = rip / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.rip = rip
        self.result = self.search.prepare(str(self.hero), ["MI_face", "MI_eyelash.001", "MI_unknown"])

    def tearDown(self):
        self.temp.cleanup()

    def relative(self, path):
        return Path(path).relative_to(self.rip).as_posix()

    def test_textures_named_by_the_characters_json_are_borrowed_from_sibling_outfits(self):
        images = {name: self.relative(path) for name, path in self.search.borrowed_images(str(self.hero)).items()}
        self.assertEqual(images["T_face_d.png"], "Character/Hero/Hero swimsuit/T_face_d.png")
        self.assertEqual(images["T_face_m.png"], "Character/Hero/Hero nighty/T_face_m.png")

    def test_a_sibling_outfit_wins_over_another_character(self):
        images = self.search.borrowed_images(str(self.hero))
        self.assertNotIn("Other", self.relative(images["T_face_d.png"]))

    def test_deeper_folders_of_the_same_character_are_searched_too(self):
        images = self.search.borrowed_images(str(self.hero))
        self.assertEqual(self.relative(images["T_curve.hdr"]), "Character/Hero/Prop/Rock/T_curve.hdr")

    def test_the_shared_texture_folder_of_the_rip_is_searched(self):
        images = self.search.borrowed_images(str(self.hero))
        self.assertEqual(self.relative(images["T_default.png"]),
                         "Texture/CoreMaterials/DefaultTextures/T_default.png")

    def test_files_the_character_folder_already_has_are_not_borrowed(self):
        self.assertNotIn("T_own_d.png", self.search.borrowed_images(str(self.hero)))

    def test_a_missing_material_json_is_borrowed_with_the_textures_it_names(self):
        jsons = [self.relative(path) for path in self.search.borrowed_json_files(str(self.hero))]
        self.assertEqual(jsons, ["Character/Hero/Hero nighty/MI_eyelash.json"])
        self.assertIn("T_lash_d.png", self.search.borrowed_images(str(self.hero)))

    def test_what_cannot_be_found_is_listed_as_missing(self):
        self.assertEqual(self.result["missing_textures"], ["T_hair_d"])
        self.assertEqual(self.result["missing_materials"], ["MI_unknown"])

    def test_every_borrowed_file_is_recorded_with_its_origin(self):
        records = {record["name"]: record for record in self.search.records()}
        self.assertEqual(records["T_face_d.png"]["from"], "Hero swimsuit")
        self.assertEqual(records["MI_eyelash.json"]["kind"], "material")
        self.assertEqual(records["T_default.png"]["from"], "Texture/CoreMaterials/DefaultTextures")

    def test_preparing_twice_changes_nothing(self):
        before = (dict(self.search.borrowed_images(str(self.hero))), list(self.search.records()))
        self.search.prepare(str(self.hero), ["MI_face", "MI_eyelash.001", "MI_unknown"])
        self.assertEqual((dict(self.search.borrowed_images(str(self.hero))), list(self.search.records())), before)

    def test_a_folder_that_was_not_prepared_borrows_nothing(self):
        other = self.rip / "Character" / "Other" / "Other"
        self.assertEqual(self.search.borrowed_images(str(other)), {})
        self.assertEqual(self.search.borrowed_json_files(str(other)), [])

    def test_shader_images_are_looked_up_across_the_whole_character_folder_of_the_rip(self):
        found = self.search.resolve_missing_images(str(self.hero), ["Matcap05.png", "Nope.png", "T_own_d.png"])
        self.assertEqual({name: self.relative(path) for name, path in found.items()},
                         {"Matcap05.png": "Character/Other/Other/Matcap05.png"})
        self.assertIn("Matcap05.png", self.search.borrowed_images(str(self.hero)))
        self.assertEqual({r["name"]: r["from"] for r in self.search.records()}["Matcap05.png"], "Other/Other")

    def test_choosing_an_outfit_folder_still_searches_the_characters_other_folders(self):
        # B-13: "Mint/Mint swimsuit" was chosen; its siblings are "Mint", "Mint fashion 1", ... whose
        # names do not start with "Mint swimsuit", so nothing at all was searched.
        swimsuit = self.rip / "Character" / "Hero" / "Hero swimsuit"
        (swimsuit / "MI_swim.json").write_text(json.dumps({"Textures": {
            "Face": game_path("T_lash_d"), "Own": game_path("T_face_d")}}), encoding="utf-8")
        result = self.search.prepare(str(swimsuit), ["MI_swim"])
        self.assertEqual(result["missing_textures"], [])
        self.assertEqual(self.relative(self.search.borrowed_images(str(swimsuit))["T_lash_d.png"]),
                         "Character/Hero/Hero nighty/T_lash_d.png")
        found = self.search.resolve_missing_images(str(swimsuit), ["Matcap05.png"])
        self.assertEqual(self.relative(found["Matcap05.png"]), "Character/Other/Other/Matcap05.png")

    def test_a_folder_inside_an_unrelated_parent_is_not_treated_as_an_outfit(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("Downloads/Mint swimsuit", "Downloads/Some game", "Downloads/Music"):
                (Path(root) / name).mkdir(parents=True)
            folder = Path(root) / "Downloads" / "Mint swimsuit"
            (folder / "MI_face.json").write_text(
                json.dumps({"Textures": {"BaseColor": game_path("T_face_d")}}), encoding="utf-8")
            self.search.prepare(str(folder), ["MI_face"])
            self.assertIsNone(self.search._prepared[self.search._key(str(folder))]["parent"])

    def test_a_material_without_its_file_is_made_from_texture_names(self):
        # B-16: "Mint swimsuit" has T_..._swimsuit_03_d/_m but no MI_..._swimsuit_03.json, so the
        # material kept the shader's sample (face) textures and the report still said SUCCESS.
        swimsuit = self.rip / "Character" / "Hero" / "Hero swimsuit"
        for name in ("T_hero_swim_03_d.png", "T_hero_swim_03_m.png", "T_hero_swim_01_n.png"):
            (swimsuit / name).write_text("", encoding="utf-8")
        (self.rip / "Character" / "Hero" / "Hero nighty" / "T_hero_swim_03_n.png").write_text("", encoding="utf-8")
        result = self.search.prepare(str(swimsuit), ["MI_hero_swim_03.001", "MI_hero_swim_01", "Outline"])
        made = self.search.borrowed_json_files(str(swimsuit))
        self.assertEqual([Path(path).name for path in made], ["MI_hero_swim_03.json"])
        textures = json.loads(Path(made[0]).read_text(encoding="utf-8"))["Textures"]
        self.assertEqual(sorted(value.rsplit("/", 1)[-1].split(".")[0] for value in textures.values()),
                         ["T_hero_swim_03_d", "T_hero_swim_03_m", "T_hero_swim_03_n"])
        self.assertEqual(self.relative(self.search.borrowed_images(str(swimsuit))["T_hero_swim_03_n.png"]),
                         "Character/Hero/Hero nighty/T_hero_swim_03_n.png")
        self.assertNotIn("MI_hero_swim_03", result["missing_materials"])
        self.assertIn("MI_hero_swim_01", result["missing_materials"])
        self.assertEqual(self.search.materials_without_data(), ["MI_hero_swim_01", "MI_unknown"])
        made_records = [r for r in self.search.records() if r["kind"] == "made"]
        self.assertEqual([(r["name"], r["from"]) for r in made_records],
                         [("MI_hero_swim_03", "texture file names in the character's folders")])
        self.assertTrue(str(made[0]).startswith(str(Path(tempfile.gettempdir()))), made[0])

    def test_a_flat_folder_without_siblings_just_reports_missing(self):
        with tempfile.TemporaryDirectory() as flat:
            folder = Path(flat) / "Lonely"
            folder.mkdir()
            (folder / "MI_face.json").write_text(
                json.dumps({"Textures": {"BaseColor": game_path("T_face_d")}}), encoding="utf-8")
            result = self.search.prepare(str(folder), ["MI_face"])
            self.assertEqual(result["missing_textures"], ["T_face_d"])
            self.assertEqual(self.search.borrowed_images(str(folder)), {})


class ReportTests(unittest.TestCase):
    def test_a_borrowed_texture_is_a_note_and_no_longer_a_missing_texture_warning(self):
        report_module = load("setup_report")
        log = ("[MAT] PNG NOT FOUND: E:\\rip\\Hero\\T_face_d.png\n"
               "[MAT] PNG NOT FOUND: E:\\rip\\Hero\\T_hair_d.png\n")
        status = {"state": "SUCCESS", "message": "ok", "borrowed_textures": [
            {"name": "T_face_d.png", "from": "Hero swimsuit", "kind": "texture"}]}
        report = report_module.build_report(status, log)
        warnings = [f["name"] for f in report["findings"] if f["category"] == "character_texture"]
        borrowed = [f for f in report["findings"] if f["category"] == "borrowed_file"]
        self.assertEqual(warnings, ["T_hair_d.png"])
        self.assertEqual([(f["name"], f["level"]) for f in borrowed], [("T_face_d.png", "note")])
        self.assertIn("Hero swimsuit", borrowed[0]["detail"])


if __name__ == "__main__":
    unittest.main()
