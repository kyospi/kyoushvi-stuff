# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-11 report rules and file checks, with plain Python (no Blender).

    python -m unittest tests/kyoushvi/s1_11_setup_report_test.py

Spec: docs/kyoushvi/specs/S1-11.md. Findings: SETUP-08 (second audit merged into the report), ENG-V3 (textures
that exist but cannot be read). The log lines copy the format texture_utils.load_or_get_image prints.
"""
import importlib.util
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

KYOUSHVI = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi"


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_under_test", KYOUSHVI / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


setup_report = load("setup_report")
texture_search = load("texture_search")


def png_bytes(width=2, height=2):
    """A real PNG file's bytes (signature, IHDR, IDAT, IEND)."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x80\x80\x80" * width for _row in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def warnings_of(findings, category):
    return [f for f in findings if f["category"] == category and f["level"] == setup_report.WARNING]


class UnreadableFileTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="s1_11_files_"))

    def write(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return str(path)

    def test_a_zero_byte_png_is_unreadable(self):
        reason = texture_search.unreadable_reason(self.write("T_player_010_nanally_face_d.png", b""))
        self.assertIn("empty", reason)

    def test_a_real_png_is_readable(self):
        self.assertEqual(texture_search.unreadable_reason(self.write("good.png", png_bytes())), "")

    def test_a_renamed_file_is_unreadable(self):
        reason = texture_search.unreadable_reason(self.write("face.jpg", png_bytes()))
        self.assertIn("not a JPG image", reason)

    def test_a_truncated_header_is_unreadable(self):
        self.assertIn("not a PNG image", texture_search.unreadable_reason(self.write("cut.png", b"\x89PN")))
        self.assertIn("too short", texture_search.unreadable_reason(self.write("cut.tga", b"\x00" * 10)))

    def test_webp_dds_and_exr_signatures(self):
        self.assertEqual(texture_search.unreadable_reason(self.write("a.webp", b"RIFF\x10\x00\x00\x00WEBPVP8 ")), "")
        self.assertIn("WEBP", texture_search.unreadable_reason(self.write("b.webp", b"RIFF\x10\x00\x00\x00AVI LIST")))
        self.assertEqual(texture_search.unreadable_reason(self.write("c.dds", b"DDS |" + b"\x00" * 120)), "")
        self.assertEqual(texture_search.unreadable_reason(self.write("d.exr", b"\x76\x2f\x31\x01" + b"\x00" * 8)), "")

    def test_a_missing_file_is_not_this_check(self):
        self.assertEqual(texture_search.unreadable_reason(str(self.folder / "gone.png")), "")


class LogRuleTests(unittest.TestCase):
    def test_texture_unreadable_line_is_a_warning_naming_the_file(self):
        log = "[TEXTURE UTILS] Texture unreadable: E:\\rip\\Nanally\\T_player_010_nanally_face_d.png\n" * 3
        found = warnings_of(setup_report.scan_log(log), "texture_unreadable")
        self.assertEqual([(f["name"], f["count"]) for f in found], [("T_player_010_nanally_face_d.png", 3)])

    def test_failed_to_load_and_reload_are_warnings(self):
        log = ("[TEXTURE UTILS] Failed to load 'E:\\rip\\a_d.png': Error: Cannot read 'a_d.png': No such file\n"
               "[TEXTURE UTILS] Failed to reload 'E:/rip/b_d.png': RuntimeError: Error: bad\n")
        found = warnings_of(setup_report.scan_log(log), "texture_load_failed")
        self.assertEqual(sorted(f["name"] for f in found), ["a_d.png", "b_d.png"])
        self.assertTrue(all(f["detail"] for f in found))

    def test_an_unreadable_texture_turns_the_report_into_warnings(self):
        log = "[TEXTURE UTILS] Texture unreadable: E:\\rip\\T_player_010_nanally_face_d.png\n"
        report = setup_report.build_report({"state": "SUCCESS"}, log)
        self.assertEqual(report["status"], setup_report.SUCCESS_WITH_WARNINGS)
        self.assertIn("T_player_010_nanally_face_d.png", setup_report.format_text(report))
        self.assertEqual(setup_report.texture_warning_count(report), 1)   # the Fix Textures button counts it

    def test_the_worker_audit_of_unreadable_images_is_reported(self):
        status = {"state": "SUCCESS", "audit": {"unreadable_images": [{
            "name": "T_face_d.png.001", "filepath": "E:\\rip\\T_face_d.png", "reason": "the file is empty (0 bytes)",
            "materials": ["M_Face"]}]}}
        report = setup_report.build_report(status, "Warning: Could not find 'T_face_d.png' in 'E:\\rip'\n")
        found = warnings_of(report["findings"], "texture_unreadable")
        self.assertEqual([f["name"] for f in found], ["T_face_d.png"])
        self.assertIn("0 bytes", found[0]["detail"])
        self.assertFalse([f for f in report["findings"] if f["category"] == "texture_search"])


class MergeTests(unittest.TestCase):
    def clean(self):
        return setup_report.build_report({"state": "SUCCESS", "steps": [{"name": "rig_character", "state": "done"}]},
                                         "")

    def test_an_append_error_makes_a_clean_report_failed(self):
        merged = setup_report.merge_scene_audit(self.clean(), [{
            "level": setup_report.ERROR, "category": "append_error", "name": "RuntimeError: boom", "detail": ""}])
        self.assertEqual(merged["status"], setup_report.FAILED)
        self.assertTrue(merged["headline"].startswith("Setup failed: Adding the character to your scene failed"))
        self.assertIn("RuntimeError: boom", setup_report.format_text(merged))
        self.assertTrue(merged["scene_checked"])

    def test_an_unmarked_rig_is_never_success(self):
        merged = setup_report.merge_scene_audit(self.clean(), [{
            "level": setup_report.ERROR, "category": "unmarked_rig", "name": "RIG-Hero", "detail": "no tag"}])
        self.assertEqual(merged["status"], setup_report.FAILED)

    def test_a_worker_failure_keeps_its_own_headline(self):
        failed = setup_report.build_report({"state": "ERROR", "message": "rig_character: boom"}, "")
        merged = setup_report.merge_scene_audit(failed, [{"level": setup_report.WARNING, "category": "scene_step",
                                                          "name": "x", "detail": "y"}])
        self.assertEqual((merged["status"], merged["headline"]), (setup_report.FAILED, failed["headline"]))

    def test_a_texture_the_worker_reported_is_not_repeated(self):
        worker = setup_report.build_report({"state": "SUCCESS"}, "[MAT] PNG NOT FOUND: E:\\c\\T_Face_D.png\n")
        merged = setup_report.merge_scene_audit(worker, [{
            "level": setup_report.WARNING, "category": "shader_texture", "name": "T_Face_D.png.001", "detail": ""}])
        self.assertEqual(merged["counts"]["warning"], 1)
        self.assertEqual(merged["scene_findings"], 0)

    def test_scene_notices_from_the_main_process(self):
        log = ("[GACHA SETUP] Compositor sync notice: KeyError: 'GranTurismoWrapper [APPEND]'\n"
               "[GACHA SETUP] Cleanup notice: [WinError 32] in use\n")
        merged = setup_report.merge_scene_audit(self.clean(), [], log)
        steps = {f["name"]: f["level"] for f in merged["findings"] if f["category"] == "scene_step"}
        self.assertEqual(steps, {"Compositor sync": setup_report.WARNING, "Cleanup": setup_report.NOTE})
        self.assertEqual(merged["status"], setup_report.SUCCESS_WITH_WARNINGS)

    def test_worker_notices_keep_their_old_reading(self):
        # The same words in a worker log are judged by the worker rules only (harness reports unchanged).
        line = "[AKE FACE RIG] Collection cleanup notice: StructRNA of type Collection has been removed\n"
        self.assertEqual(setup_report.scan_log(line), [])

    def test_nothing_new_keeps_success(self):
        merged = setup_report.merge_scene_audit(self.clean(), [])
        self.assertEqual((merged["status"], merged["headline"]),
                         (setup_report.SUCCESS, "Setup completed successfully."))

    def test_no_worker_report_still_gives_a_report(self):
        merged = setup_report.merge_scene_audit(None, [{"level": setup_report.NOTE, "category": "scene_kept",
                                                        "name": "30 fps", "detail": ""}])
        self.assertEqual(merged["status"], setup_report.SUCCESS)
        self.assertEqual(merged["counts"]["note"], 1)


if __name__ == "__main__":
    unittest.main()
