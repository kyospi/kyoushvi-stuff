# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F0.2 Setup Report rules, runnable with plain Python (no Blender).

    python -m unittest tests/kyoushvi/test_f0_2_setup_report.py

Spec: docs/kyoushvi/specs/F0.2.md. Log lines below copy the format of real worker logs.
"""
import importlib.util
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard/kyoushvi/setup_report.py"
spec = importlib.util.spec_from_file_location("setup_report_under_test", SOURCE)
setup_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup_report)

CHAR_DIR = r"E:\assets\NTE_Nanally"
OK_STATUS = {"state": "SUCCESS", "message": "Setup completed successfully."}


def find(findings, category, name=None):
    return [f for f in findings if f["category"] == category and (name is None or f["name"] == name)]


class ScanLogTests(unittest.TestCase):
    def test_missing_character_png_is_a_warning(self):
        log = "[MAT] PNG NOT FOUND: %s\\T_player_010_nanally_face_d.png\n" % CHAR_DIR
        found = find(setup_report.scan_log(log), "character_texture", "T_player_010_nanally_face_d.png")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["level"], "warning")

    def test_repeated_search_misses_become_one_note_with_a_count(self):
        log = "Warning: Could not find 'Face_Blush.png' in 'E:\\assets\\Changli'\n" * 6
        found = setup_report.scan_log(log)
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["category"], found[0]["level"], found[0]["count"]),
                         ("texture_search", "note", 6))

    def test_swallowed_error_notice_is_a_warning_with_its_message(self):
        log = ("[WUWA HEAD] Notice merging eye highlight: 'WW_OT_SetUpHeadDriver' object has no attribute 'context'\n"
               "[WUWA HEAD] Notice merging eye highlight: 'WW_OT_SetUpHeadDriver' object has no attribute 'context'\n")
        found = find(setup_report.scan_log(log), "skipped_step")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["level"], "warning")
        self.assertEqual(found[0]["count"], 2)
        self.assertIn("merging eye highlight", found[0]["name"])
        self.assertIn("no attribute 'context'", found[0]["detail"])

    def test_importer_material_json_miss_is_a_note(self):
        found = find(setup_report.scan_log("[MAT] NOT FOUND: MI_5XingStar\n"), "importer_material")
        self.assertEqual([(f["name"], f["level"]) for f in found], [("MI_5XingStar", "note")])

    def test_setup_texture_not_found_is_a_warning(self):
        log = "[TEXTURE UTILS] Texture file not found: E:\\assets\\Changli\\T_EyesSecondHeightLight04_EG.png\n" * 4
        found = find(setup_report.scan_log(log), "setup_texture")
        self.assertEqual([(f["name"], f["level"], f["count"]) for f in found],
                         [("T_EyesSecondHeightLight04_EG.png", "warning", 4)])

    def test_fbx_fallback_that_worked_is_only_a_note(self):
        log = ("00:05.140  io.fbx           | ERROR Failed to import FBX file 'E:\\a\\Yvonne.fbx': 'Failed to load'\n"
               "[FBX IMPORT] Native importer failed; retrying Python FBX: Error: FBX Import: Cannot import file\n"
               "[FBX IMPORT] Imported with Python FBX fallback (import_scene.fbx)\n")
        found = setup_report.scan_log(log)
        self.assertEqual([(f["category"], f["level"]) for f in found], [("importer_fallback", "note")])

    def test_blender_id_user_error_is_a_warning(self):
        log = "00:31.203  lib.id           | ERROR ID user decrement error: MAFace (from '[Main]'): 0 <= 0\n"
        found = find(setup_report.scan_log(log), "blender_data_error")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["level"], "warning")

    def test_numbered_copies_of_one_datablock_count_as_one_data_error(self):
        log = ("00:31.203  lib.id           | ERROR ID user decrement error: MAFace (from '[Main]'): 0 <= 0\n"
               "00:32.531  lib.id           | ERROR ID user decrement error: MAFace.002 (from '[Main]'): 0 <= 0\n")
        found = find(setup_report.scan_log(log), "blender_data_error")
        self.assertEqual([(f["name"], f["count"]) for f in found], [("MAFace", 2)])

    def test_compositor_tree_of_a_temporary_scene_is_only_a_note(self):
        # B-11: traced to Blender's own user count for a scene loaded from an older shader file.
        log = ("00:31.203  lib.id           | ERROR ID user decrement error: NTCompositing Nodetree (from '[Main]'): 0 <= 0\n"
               "00:32.531  lib.id           | ERROR ID user decrement error: NTCompositing Nodetree.002 (from '[Main]'): 0 <= 0\n")
        found = setup_report.scan_log(log)
        self.assertEqual([(f["category"], f["level"], f["name"], f["count"]) for f in found],
                         [("compositor_import", "note", "NTCompositing Nodetree", 2)])

    def test_transient_driver_and_optional_bone_lines_are_notes(self):
        log = ("00:27.203  anim.driver      | WARNING Invalid driver on Object 'isaac FaceRig' - pose.bones[\"a\"].hide[0]\n"
               "00:27.203  anim.driver      | WARNING Invalid driver on Armature 'rig.002' - bones[\"b\"].bbone_easein[0]\n"
               "jaw DEF-jaw not found in <bpy_struct, Armature(\"Armature\") at 0x0000025445CA1308>\n")
        found = setup_report.scan_log(log)
        self.assertEqual({f["level"] for f in found}, {"note"})
        self.assertEqual(sum(f["count"] for f in find(found, "transient_driver")), 2)
        self.assertEqual([f["name"] for f in find(found, "optional_bone")], ["DEF-jaw"])

    def test_ordinary_lines_produce_nothing(self):
        log = "Info: Successfully rigged NTE character\n[GACHA SETUP WORKER] SUCCESS: Setup completed successfully.\n"
        self.assertEqual(setup_report.scan_log(log), [])


class BuildReportTests(unittest.TestCase):
    def test_clean_run_is_success(self):
        report = setup_report.build_report(dict(OK_STATUS), "Info: all good\n")
        self.assertEqual(report["status"], "SUCCESS")
        self.assertEqual(report["counts"], {"warning": 0, "note": 0})
        self.assertEqual(report["headline"], "Setup completed successfully.")

    def test_notes_alone_keep_success(self):
        report = setup_report.build_report(dict(OK_STATUS), "[MAT] NOT FOUND: MI_5XingStar\n")
        self.assertEqual(report["status"], "SUCCESS")
        self.assertEqual(report["counts"], {"warning": 0, "note": 1})

    def test_a_worn_material_without_data_is_a_warning_not_a_note(self):
        # B-16: Mint's swimsuit wore the shader's sample face textures while the report said SUCCESS.
        status = dict(OK_STATUS, materials_without_data=["MI_player_019_mint_swimsuit_02"],
                      borrowed_textures=[{"name": "MI_player_019_mint_swimsuit_03", "kind": "made",
                                          "from": "texture file names in the character's folders"}])
        log = ("[MAT] NOT FOUND: MI_player_019_mint_swimsuit_02\n"
               "[MAT] NOT FOUND: MI_player_019_mint_swimsuit_03\n")
        report = setup_report.build_report(status, log)
        self.assertEqual(report["status"], "SUCCESS_WITH_WARNINGS")
        self.assertEqual(sorted((f["level"], f["category"], f["name"]) for f in report["findings"]),
                         [("note", "made_material", "MI_player_019_mint_swimsuit_03"),
                          ("warning", "material_without_data", "MI_player_019_mint_swimsuit_02")])

    def test_any_warning_makes_success_with_warnings(self):
        log = "[MAT] PNG NOT FOUND: %s\\T_player_010_nanally_eyes_d.png\n" % CHAR_DIR
        report = setup_report.build_report(dict(OK_STATUS), log)
        self.assertEqual(report["status"], "SUCCESS_WITH_WARNINGS")
        self.assertEqual(report["headline"], "Setup finished with 1 warning")

    def test_used_missing_image_from_audit_upgrades_the_search_note(self):
        log = "Warning: Could not find '223748y0gzz6qqs0upd52p.png' in 'E:\\repo\\character_rig_setup'\n" * 8
        status = dict(OK_STATUS, audit={
            "missing_images": [{"name": "223748y0gzz6qqs0upd52p.png.001", "origin": "other",
                                "filepath": "E:\\repo\\shaders\\nte\\MATCAP\\223748y0gzz6qqs0upd52p.png",
                                "materials": ["MI_player_010_female_cloth_a.001"]}],
            "invalid_drivers": {"count": 0, "examples": []},
        })
        report = setup_report.build_report(status, log)
        self.assertEqual(find(report["findings"], "texture_search"), [])
        shader = find(report["findings"], "shader_texture")
        self.assertEqual([(f["name"], f["level"]) for f in shader], [("223748y0gzz6qqs0upd52p.png", "warning")])
        self.assertIn("MI_player_010_female_cloth_a.001", shader[0]["detail"])

    def test_used_missing_image_inside_character_folder_is_a_character_texture(self):
        status = dict(OK_STATUS, audit={
            "missing_images": [{"name": "T_body_d.png", "origin": "character",
                                "filepath": CHAR_DIR + "\\T_body_d.png", "materials": ["Body"]}],
            "invalid_drivers": {"count": 0, "examples": []},
        })
        report = setup_report.build_report(status, "")
        self.assertEqual([f["level"] for f in find(report["findings"], "character_texture", "T_body_d.png")],
                         ["warning"])

    def test_invalid_drivers_left_in_the_result_are_a_warning(self):
        status = dict(OK_STATUS, audit={"missing_images": [],
                                        "invalid_drivers": {"count": 3, "examples": ["Rig: pose.bones[\"a\"].hide"]}})
        found = find(setup_report.build_report(status, "")["findings"], "invalid_driver")
        self.assertEqual([(f["level"], f["count"]) for f in found], [("warning", 3)])

    def test_failed_audit_is_reported_not_hidden(self):
        report = setup_report.build_report(dict(OK_STATUS, audit_error="RuntimeError('boom')"), "")
        self.assertEqual(report["status"], "SUCCESS_WITH_WARNINGS")
        self.assertIn("boom", find(report["findings"], "audit_error")[0]["detail"])

    def test_unreadable_log_is_reported_not_hidden(self):
        report = setup_report.build_report(dict(OK_STATUS, log_error="FileNotFoundError('x.log')"), "")
        self.assertEqual(report["status"], "SUCCESS_WITH_WARNINGS")
        self.assertIn("x.log", find(report["findings"], "log_unreadable")[0]["detail"])

    def test_worker_error_is_failed_and_names_the_failed_step(self):
        status = {"state": "ERROR", "message": "Error during setup process.",
                  "traceback": "Traceback (most recent call last):\n  File x\nRuntimeError: rig_character: boom",
                  "steps": [{"name": "import_character_model", "state": "done"},
                            {"name": "rig_character", "state": "failed"},
                            {"name": "setup_head_driver", "state": "not_run"}]}
        report = setup_report.build_report(status, "")
        self.assertEqual(report["status"], "FAILED")
        self.assertTrue(report["headline"].startswith("Setup failed"))
        self.assertIn("RuntimeError: rig_character: boom", find(report["findings"], "setup_error")[0]["detail"])
        self.assertEqual(report["steps"][1], {"name": "rig_character", "state": "failed"})

    def test_missing_status_is_failed(self):
        self.assertEqual(setup_report.build_report({}, "")["status"], "FAILED")

    def test_warnings_are_listed_before_notes(self):
        log = "[MAT] NOT FOUND: MI_A\n[MAT] PNG NOT FOUND: E:\\c\\T_a_d.png\n"
        levels = [f["level"] for f in setup_report.build_report(dict(OK_STATUS), log)["findings"]]
        self.assertEqual(levels, ["warning", "note"])


class StepAndTextTests(unittest.TestCase):
    def test_steps_from_progress_marks_done_failed_and_not_run(self):
        steps = setup_report.steps_from_progress(
            ["import_character_model", "import_materials", "rig_character", "setup_head_driver"],
            ["import_character_model", "import_materials"],
            ["rig_character: boom"])
        self.assertEqual([s["state"] for s in steps], ["done", "done", "failed", "not_run"])

    def test_steps_skip_the_placeholder_entry(self):
        steps = setup_report.steps_from_progress(
            ["IMPORTANT_PLACEHOLDER_VALUE_KEEP_INDEX_ABOVE_0_setup_wizard_ui", "import_character_model"],
            ["import_character_model"], [])
        self.assertEqual(steps, [{"name": "import_character_model", "state": "done"}])

    def test_text_report_lists_status_steps_and_findings(self):
        log = "[MAT] PNG NOT FOUND: E:\\c\\T_face_d.png\n[MAT] NOT FOUND: MI_A\n"
        status = dict(OK_STATUS, steps=[{"name": "import_character_model", "state": "done"}])
        text = setup_report.format_text(setup_report.build_report(status, log))
        for expected in ("Setup finished with 1 warning", "import_character_model", "T_face_d.png", "MI_A"):
            self.assertIn(expected, text)


    def test_short_text_keeps_warnings_and_only_counts_the_notes(self):
        # Q-21 (SETUP-09) renamed the three tiers to Looks broken / May look different / Info.
        log = "[MAT] PNG NOT FOUND: E:\\c\\T_face_d.png\n[MAT] NOT FOUND: MI_A\n[MAT] NOT FOUND: MI_B\n"
        text = setup_report.format_text(setup_report.build_report(dict(OK_STATUS), log), include_notes=False)
        self.assertIn("Looks broken (1)", text)
        self.assertIn("T_face_d.png", text)
        self.assertIn("Info (2)", text)
        self.assertNotIn("MI_A", text)


if __name__ == "__main__":
    unittest.main()
