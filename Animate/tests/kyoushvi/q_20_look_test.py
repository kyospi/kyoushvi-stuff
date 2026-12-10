# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-20 NTE pre-flight, whole-rip exact lookup and opt-in borrow candidates, plain Python (no Blender).

    python -m unittest tests/kyoushvi/q_20_look_test.py

Spec: docs/kyoushvi/specs/Q-20.md. Findings: SETUP-01, SETUP-10 (AUDIT-10.json).
"""
import importlib.util
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(rel):
    spec = importlib.util.spec_from_file_location(Path(rel).stem + "_q20", ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


texture_search = load("setup_wizard/kyoushvi/texture_search.py")
q20_look = load("tools/kyoushvi/qa/q20_look.py")


def png_bytes(colour=(180, 120, 100), size=2):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = (b"\x00" + bytes(colour) * size) * size
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def fake_uemodel(materials):
    out = bytearray(b"UEMODEL\x00")
    for name in materials:
        raw = name.encode("ascii")
        out += struct.pack("<i", len(raw)) + raw + b"\x00"
    return bytes(out)


def fake_binary_fbx(materials):
    out = bytearray(b"Kaydara FBX Binary  \x00")
    for name in materials:
        out += name.encode("ascii") + b"\x00\x01Material\x00"
    return bytes(out)


def game_path(name):
    return "/Game/Hero/%s.%s" % (name, name)


class Q20PreFlightAndRipTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.rip = Path(self.temp.name) / "rip"
        self.broken = self.rip / "Character" / "Hero" / "Hero"
        self.complete = self.rip / "Character" / "Hero" / "Hero swimsuit"
        self.other = self.rip / "Character" / "Other" / "Other"
        self.shared = self.rip / "Texture" / "CoreMaterials"
        for d in (self.broken, self.complete, self.other, self.shared):
            d.mkdir(parents=True)

        # Broken outfit: face exists (borrowed from swimsuit), cloth has no JSON/tex, hair JSON wants missing tex,
        # accessory JSON wants tex sitting in another character's folder in the rip.
        (self.broken / "player_010_hero_skin.uemodel").write_bytes(fake_uemodel([
            "MI_player_010_hero_face", "MI_player_010_female_cloth_a",
            "MI_player_010_female_hair_a", "MI_player_010_hero_acc",
        ]))
        (self.broken / "MI_player_010_hero_face.json").write_text(
            json.dumps({"Textures": {"BaseColor": game_path("T_player_010_hero_face_d")}}), encoding="utf-8")
        (self.broken / "MI_player_010_female_hair_a.json").write_text(
            json.dumps({"Textures": {"BaseColor": game_path("T_player_010_hero_hair_02_d")}}), encoding="utf-8")
        (self.broken / "MI_player_010_hero_acc.json").write_text(
            json.dumps({"Textures": {"BaseColor": game_path("T_shared_acc_d")}}), encoding="utf-8")

        # Complete sibling outfit: all materials have textures.
        (self.complete / "player_010_hero_swimsuit.uemodel").write_bytes(fake_uemodel([
            "MI_player_010_hero_face", "MI_player_010_hero_swim_body", "MI_player_010_hero_swim_hair",
        ]))
        (self.complete / "T_player_010_hero_face_d.png").write_bytes(png_bytes((240, 210, 195)))
        (self.complete / "MI_player_010_hero_swim_body.json").write_text(
            json.dumps({"Textures": {"BaseColor": game_path("T_player_010_hero_swim_body_d")}}), encoding="utf-8")
        (self.complete / "T_player_010_hero_swim_body_d.png").write_bytes(png_bytes((100, 140, 220)))
        (self.complete / "MI_player_010_hero_swim_hair.json").write_text(
            json.dumps({"Textures": {"BaseColor": game_path("T_player_010_hero_swim_hair_d")}}), encoding="utf-8")
        (self.complete / "T_player_010_hero_swim_hair_d.png").write_bytes(png_bytes((210, 160, 150)))

        # Another character in the rip holds T_shared_acc_d.png
        (self.other / "T_shared_acc_d.png").write_bytes(png_bytes((200, 180, 100)))

    def test_model_materials_reads_uemodel_and_fbx(self):
        self.assertEqual(
            texture_search.model_materials(str(self.broken / "player_010_hero_skin.uemodel")),
            ["MI_player_010_female_cloth_a", "MI_player_010_female_hair_a",
             "MI_player_010_hero_acc", "MI_player_010_hero_face"],
        )
        fbx = self.broken / "extra.fbx"
        fbx.write_bytes(fake_binary_fbx(["MI_body", "MI_hair"]))
        self.assertEqual(texture_search.model_materials(str(fbx)), ["MI_body", "MI_hair"])

    def test_preflight_lists_missing_parts_and_suggests_complete_sibling_outfit(self):
        found = texture_search.preflight(str(self.broken))
        missing_mats = [p["material"] for p in found["check"]["parts"]]
        # Face (from sibling) and acc (from other character in rip) are present; cloth & hair are missing.
        self.assertEqual(missing_mats, ["MI_player_010_female_cloth_a", "MI_player_010_female_hair_a"])
        self.assertEqual([Path(p) for p in found["complete"]], [self.complete])
        text = texture_search.broken_text(found["check"]["parts"])
        self.assertIn("clothes", text)
        self.assertIn("hair", text)

    def test_complete_outfit_passes_preflight_cleanly(self):
        found = texture_search.preflight(str(self.complete))
        self.assertEqual(found["check"]["parts"], [])
        self.assertEqual(found["complete"], [])

    def test_find_in_rip_searches_other_characters_and_skips_unreadable(self):
        # Put a zero-byte broken copy in broken/ — must skip it and return the readable copy in Other/
        (self.broken / "T_shared_acc_d.png").write_bytes(b"")
        path, label = texture_search.find_in_rip(str(self.broken), ["t_shared_acc_d"])
        self.assertEqual(Path(path), self.other / "T_shared_acc_d.png")
        self.assertIn("other characters", label)

    def test_find_in_rip_prefers_shared_textures_before_other_characters(self):
        (self.shared / "T_shared_acc_d.png").write_bytes(png_bytes((120, 150, 210)))
        path, label = texture_search.find_in_rip(str(self.broken), ["t_shared_acc_d"])
        self.assertEqual(Path(path), self.shared / "T_shared_acc_d.png")
        self.assertIn("shared textures", label)

    def test_colour_candidates_offers_sibling_same_part_textures_only_for_opt_in_borrow(self):
        cands = texture_search.colour_candidates(str(self.broken), "MI_player_010_female_hair_a")
        self.assertEqual([Path(p).name for p, _why in cands], ["T_player_010_hero_swim_hair_d.png"])
        self.assertIn("Hero swimsuit", cands[0][1])

    def test_look_shares_classifies_black_magenta_and_lit_pixels(self):
        # 2 near-black, 1 magenta, 7 lit mid-tone, 2 transparent -> mask=10, black=0.2, magenta=0.1, bad=0.3
        pixels = (
            [0.05, 0.05, 0.05, 1.0] * 2
            + [0.95, 0.05, 0.95, 1.0] * 1
            + [0.6, 0.5, 0.4, 1.0] * 7
            + [0.0, 0.0, 0.0, 0.0] * 2
        )
        shares = q20_look.look_shares(pixels)
        self.assertEqual(shares["mask"], 10)
        self.assertAlmostEqual(shares["black"], 0.2)
        self.assertAlmostEqual(shares["magenta"], 0.1)
        self.assertAlmostEqual(shares["bad"], 0.3)


if __name__ == "__main__":
    unittest.main()
