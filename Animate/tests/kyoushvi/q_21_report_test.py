# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-21 Setup Report tiers, unused-texture rule-out and repair updates, plain Python (no Blender).

    python -m unittest tests/kyoushvi/q_21_report_test.py

Spec: docs/kyoushvi/specs/Q-21.md. Findings: SETUP-09, RELIABILITY-15 (AUDIT-10.json).
"""
import importlib.util
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi" / "setup_report.py"
spec = importlib.util.spec_from_file_location("setup_report_q21", SOURCE)
setup_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup_report)

OK_STATUS = {"state": "SUCCESS", "message": "Setup completed successfully."}


class Q21TierAndRuleOutTests(unittest.TestCase):
    def test_three_tiers_in_formatted_text(self):
        status = dict(OK_STATUS, materials_without_data=["MI_player_010_female_hair_a"],
                      audit={"missing_images": [], "unreadable_images": [], "sampled_images": [],
                             "parts": {"MI_player_010_female_hair_a": {
                                 "meshes": ["player_010_nanally_skin_LOD0"], "base_colour": "missing",
                                 "part": "hair", "short": "female_hair_a", "wanted": ""}}})
        log = ("[TEXTURE UTILS] Texture file not found: E:\\c\\T_EyesSecondHeightLight04_EG.png\n"
               "[TEXTURE UTILS] Texture file not found: E:\\c\\T_DefaultNormalMask_M.png\n"
               "[MAT] NOT FOUND: MI_Unused\n")
        report = setup_report.build_report(status, log)
        text = setup_report.format_text(report)
        self.assertIn("Looks broken (1)", text)
        self.assertIn("May look different (1)", text)
        self.assertIn("Info (2)", text)
        self.assertIn("player_010_nanally_skin_LOD0", text)
        self.assertIn("the shading mask may be missing", text)   # the effect is named, not the file's role word
        self.assertIn("the eye highlight", text)

    def test_texture_a_render_compare_cleared_becomes_info_note(self):
        # ROADMAP Q-21 / RELIABILITY-15: Changli/Carlotta's T_EyesSecondHeightLight04_EG.png is found when present
        # and sampled by no material (tools/kyoushvi/qa/q21_render_compare.py), so it drops to Info -> SUCCESS.
        status = dict(OK_STATUS, audit={
            "missing_images": [], "unreadable_images": [],
            "sampled_images": ["t_r2t1changlimd10011face_d.png"],
            "parts": {"WW - Face Changli": {"meshes": ["Changli_LOD0"], "base_colour": "ok",
                                            "part": "face", "short": "WW - Face Changli", "wanted": ""}},
        })
        log = "[TEXTURE UTILS] Texture file not found: E:\\c\\T_EyesSecondHeightLight04_EG.png\n" * 4
        report = setup_report.build_report(status, log)
        self.assertEqual(report["status"], setup_report.SUCCESS)
        self.assertEqual(report["counts"]["warning"], 0)
        unused = [f for f in report["findings"] if f["category"] == "texture_unused"]
        self.assertEqual(len(unused), 1)
        self.assertEqual(unused[0]["level"], setup_report.NOTE)
        self.assertEqual(setup_report.tier_of(unused[0]), setup_report.INFO)
        self.assertIn("render compare", unused[0]["detail"])

    def test_not_sampled_is_no_evidence_without_a_render_compare(self):
        # The setup builds an image node only for a file it found, so a missing texture is never sampled: that
        # alone does not show the render is the same. A texture no compare cleared stays a warning.
        status = dict(OK_STATUS, audit={"missing_images": [], "unreadable_images": [], "sampled_images": [],
                                        "parts": {}})
        log = ("[TEXTURE UTILS] Texture file not found: E:\\c\\T_Unknown_EM.png\n"
               "[MAT] PNG NOT FOUND: E:\\c\\T_Body_D.png\n")
        report = setup_report.build_report(status, log)
        self.assertEqual(report["status"], setup_report.SUCCESS_WITH_WARNINGS)
        tiers = {f["name"]: setup_report.tier_of(f) for f in report["findings"] if f["level"] == setup_report.WARNING}
        # an effect texture is "May look different"; a colour texture of the character keeps "Looks broken"
        self.assertEqual(tiers, {"T_Unknown_EM.png": setup_report.DIFFERENT, "T_Body_D.png": setup_report.BROKEN})
        self.assertFalse(any(f["category"] == "texture_unused" for f in report["findings"]))

    def test_missing_colour_texture_merges_into_part_looks_broken_finding(self):
        status = dict(OK_STATUS, audit={
            "missing_images": [], "unreadable_images": [], "sampled_images": [],
            "parts": {"MI_player_010_female_hair_b": {
                "meshes": ["player_010_nanally_skin_LOD0"], "base_colour": "missing",
                "part": "hair", "short": "female_hair_b", "wanted": "t_player_010_nanally_hair_02_d"}},
        })
        log = "[MAT] PNG NOT FOUND: E:\\rip\\T_player_010_nanally_hair_02_d.png\n"
        report = setup_report.build_report(status, log)
        self.assertEqual(report["status"], setup_report.SUCCESS_WITH_WARNINGS)
        broken = [f for f in report["findings"] if setup_report.tier_of(f) == setup_report.BROKEN]
        self.assertEqual([(f["category"], f["name"]) for f in broken],
                         [("no_base_colour", "MI_player_010_female_hair_b")])
        self.assertIn("player_010_nanally_skin_LOD0", broken[0]["detail"])
        self.assertIn("T_player_010_nanally_hair_02_d.png", broken[0]["detail"])

    def test_old_worker_audit_without_sampled_images_keeps_warnings_unchanged(self):
        status = dict(OK_STATUS, audit={"missing_images": [], "invalid_drivers": {"count": 0, "examples": []}})
        log = "[TEXTURE UTILS] Texture file not found: E:\\c\\T_EyesSecondHeightLight04_EG.png\n"
        report = setup_report.build_report(status, log)
        self.assertEqual(report["status"], setup_report.SUCCESS_WITH_WARNINGS)
        self.assertEqual(report["counts"]["warning"], 1)

    def test_with_repairs_moves_parts_out_of_broken_and_lists_stand_ins_under_different(self):
        status = dict(OK_STATUS, materials_without_data=["MI_player_010_female_cloth_a", "MI_player_010_female_hair_a"])
        report = setup_report.build_report(status, "")
        self.assertEqual(setup_report.broken_parts(report),
                         ["MI_player_010_female_cloth_a", "MI_player_010_female_hair_a"])
        updated = setup_report.with_repairs(report, [
            {"material": "MI_player_010_female_cloth_a", "kind": "stand_in",
             "detail": "stand-in colour 'MISSING TEX - female_cloth_a'"},
            {"material": "MI_player_010_female_hair_a", "kind": "rip_texture",
             "detail": "linked T_hair_d.png from other characters"},
        ])
        self.assertEqual(setup_report.broken_parts(updated), [])
        self.assertEqual(updated["status"], setup_report.SUCCESS_WITH_WARNINGS)
        tiers = {f["name"]: setup_report.tier_of(f) for f in updated["findings"]}
        self.assertEqual(tiers["MI_player_010_female_cloth_a"], setup_report.DIFFERENT)
        self.assertEqual(tiers["MI_player_010_female_hair_a"], setup_report.INFO)
        text = setup_report.format_text(updated)
        self.assertNotIn("Looks broken", text)
        self.assertIn("May look different (1)", text)
        self.assertIn("MISSING TEX - female_cloth_a", text)

    def test_role_and_effect_helpers(self):
        self.assertEqual(setup_report.texture_role("T_EyesSecondHeightLight04_EG.png"), "fx")
        self.assertEqual(setup_report.texture_role("T_DefaultNormalMask_M.png"), "mask")
        self.assertEqual(setup_report.texture_role("T_Body_D.png"), "colour")
        self.assertEqual(setup_report.effect_of("T_EyesSecondHeightLight04_EG.png"), "the eye highlight")
        self.assertEqual(setup_report.effect_of("T_HDMF_EM.png"), "the glow")
        self.assertEqual(setup_report.effect_of("T_DefaultNormalMask_M.png"), "the shading mask")
        self.assertTrue(setup_report.render_same("T_EyesSecondHeightLight03_EG.PNG"))
        self.assertFalse(setup_report.render_same("T_DefaultNormalMask_M.png"))

    def test_sampled_stem_matches_across_extensions_and_shared_wanted_colour(self):
        status = dict(OK_STATUS, audit={
            "missing_images": [], "unreadable_images": [],
            "sampled_images": ["t_hdmf_em.png"],
            "parts": {
                "MI_cloth_a": {"meshes": ["Hero"], "base_colour": "missing", "part": "clothes",
                               "short": "cloth_a", "wanted": "t_shared_cloth_d"},
                "MI_cloth_b": {"meshes": ["Hero"], "base_colour": "missing", "part": "clothes",
                               "short": "cloth_b", "wanted": "t_shared_cloth_d"},
            },
        })
        log = ("[TEXTURE UTILS] Texture file not found: E:\\c\\T_HDMF_EM.tga\n"
               "[MAT] PNG NOT FOUND: E:\\c\\T_shared_cloth_d.png\n")
        report = setup_report.build_report(status, log)
        by_cat = {f["category"]: [] for f in report["findings"]}
        for f in report["findings"]:
            by_cat[f["category"]].append(f)
        self.assertEqual([f["name"] for f in by_cat.get("texture_unused", [])], ["T_HDMF_EM.tga"])
        self.assertEqual(len(by_cat.get("no_base_colour", [])), 2)
        self.assertTrue(all("T_shared_cloth_d.png" in f["detail"] for f in by_cat["no_base_colour"]))


class Q21RenderCompareInputTests(unittest.TestCase):
    """tools/kyoushvi/qa/q21_render_compare.py puts each texture the setup did not find where the setup looked for
    it. The path must come out of a report of either rule set: a kept effect texture's detail ends with
    ' (the shading mask may be missing)', a cleared one's with '; a render compare shows ...'."""

    def setUp(self):
        tool = Path(__file__).resolve().parents[2] / "tools" / "kyoushvi" / "qa" / "q21_render_compare.py"
        tool_spec = importlib.util.spec_from_file_location("q21_render_compare_test", tool)
        self.tool = importlib.util.module_from_spec(tool_spec)
        tool_spec.loader.exec_module(self.tool)

    def test_paths_inside_the_folder_from_warnings_and_notes(self):
        status = dict(OK_STATUS, audit={"missing_images": [], "unreadable_images": [], "sampled_images": [],
                                        "parts": {}})
        log = ("[TEXTURE UTILS] Texture file not found: E:\\c\\Default\\T_DefaultNormalMask_M.png\n"
               "[TEXTURE UTILS] Texture file not found: E:\\c\\Default\\T_EyesSecondHeightLight03_EG.png\n"
               "[TEXTURE UTILS] Texture file not found: E:\\c\\Default\\T_HDMF_EM.png\n"
               "[TEXTURE UTILS] Texture file not found: E:\\other\\T_Elsewhere_M.png\n")
        report = setup_report.build_report(status, log)
        details = {f["name"]: f["detail"] for f in report["findings"]}
        self.assertIn("(the shading mask may be missing)", details["T_DefaultNormalMask_M.png"])
        self.assertIn("; a render compare shows", details["T_EyesSecondHeightLight03_EG.png"])
        found = self.tool.missing_inside(report, "E:\\c")
        self.assertEqual(found, {name: "E:\\c\\Default\\" + name for name in (
            "T_DefaultNormalMask_M.png", "T_EyesSecondHeightLight03_EG.png", "T_HDMF_EM.png")})


if __name__ == "__main__":
    unittest.main()
