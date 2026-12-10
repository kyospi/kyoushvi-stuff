# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""X-16 unit tests: Goo match stats and job runner, without Blender.

Spec: docs/kyoushvi/specs/X-16.md.

    python -m unittest tests/kyoushvi/x_16_goo_match_test.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi" / "goo_match"))

import run as gm_run  # noqa: E402
import stats  # noqa: E402


def image(colour, size=(8, 6)):
    a = np.zeros((size[1], size[0], 3), np.float32)
    a[:] = colour
    return a


def two_region_mask():
    m = image((0, 0, 0))
    m[:, :4] = stats.REGION_COLOURS["hair"]
    m[:, 4:] = stats.REGION_COLOURS["face"]
    return m


class Stats(unittest.TestCase):
    def test_identical_is_zero(self):
        masks = stats.region_masks(two_region_mask())
        a = image((120, 80, 40))
        self.assertEqual(set(stats.compare(a, a.copy(), masks).values()), {0.0})

    def test_shift_in_one_region(self):
        masks = stats.region_masks(two_region_mask())
        a = image((100, 100, 100))
        b = a.copy()
        b[:, :4] += 12          # hair only
        result = stats.compare(a, b, masks)
        self.assertEqual(result["hair"], 12.0)
        self.assertEqual(result["face"], 0.0)
        self.assertEqual(result["character"], 6.0)

    def test_regions_from_mask(self):
        masks = stats.region_masks(two_region_mask())
        self.assertEqual(int(masks["hair"].sum()), 24)
        self.assertEqual(int(masks["face"].sum()), 24)
        self.assertNotIn("cloth", masks)

    def test_character_leaves_out_other(self):
        # 'other' is props and backdrops (XIYAG's cylinder and sphere): not part of the character's score
        m = two_region_mask()
        m[:2, :] = stats.REGION_COLOURS["other"]
        masks = stats.region_masks(m)
        self.assertIn("other", masks)
        self.assertFalse((masks["character"] & masks["other"]).any())
        self.assertEqual(int(masks["character"].sum()), 48 - 16)

    def test_size_mismatch_is_an_error(self):
        masks = stats.region_masks(two_region_mask())
        with self.assertRaises(ValueError):
            stats.compare(image((0, 0, 0)), image((0, 0, 0), (4, 4)), masks)

    def test_rank_knockouts_largest_first(self):
        ranking = stats.rank_knockouts({"Cast Shadows": {"character": 4.0}, "Ambient Lighting": {"character": 9.5},
                                        "Scene Depth": {"character": 1.0}})
        self.assertEqual([name for name, _ in ranking], ["Ambient Lighting", "Cast Shadows", "Scene Depth"])

    def test_run_writes_stats_and_sheet(self):
        with tempfile.TemporaryDirectory() as d:
            def save(name, a):
                Image.fromarray(a.astype(np.uint8)).save(Path(d) / name)

            save("mask.png", two_region_mask())
            save("goo.png", image((100, 100, 100)))
            b = image((100, 100, 100))
            b[:, 4:] += 20
            save("van.png", b)
            ko = image((100, 100, 100))
            ko[:, :4] += 5
            save("ko_cs.png", ko)
            out = stats.run({"dir": d, "mask": "mask.png", "pairs": [["goo.png", "van.png", "src"]],
                             "reference": "goo.png", "knockouts": {"Cast Shadows": "ko_cs.png"}})
            self.assertEqual(out["pairs"]["src"]["face"], 20.0)
            self.assertEqual(out["ranking"][0][0], "Cast Shadows")
            self.assertTrue((Path(d) / "sheet_src.png").exists())
            sheet = np.asarray(Image.open(Path(d) / "sheet_src.png"))
            self.assertEqual(sheet.shape[1], 24)          # three panels side by side
            self.assertEqual(int(sheet[0, 20, 0]), 80)    # |difference| x4 in the third panel
            self.assertTrue(json.loads((Path(d) / "stats.json").read_text(encoding="utf-8"))["pairs"])


class Runner(unittest.TestCase):
    def cfg(self, d):
        return {"out_dir": str(Path(d) / "r"), "blender": {"goo": "goo.exe", "van": "van.exe"},
                "files": {"tt": {"path": "C:/x/Tangtang.blend", "face": "face_01"}}, "jobs": ["goo:tt:face:vp+ko:Cast Shadows"]}

    def test_parse_job(self):
        self.assertEqual(gm_run.parse_job("van:tt:body:vp+std"), ("van", "tt", "body", "vp+std"))
        with self.assertRaises(ValueError):
            gm_run.parse_job("cycles:tt:face:f12")
        with self.assertRaises(ValueError):
            gm_run.parse_job("goo:tt:side:f12")

    def test_png_name_is_file_safe(self):
        self.assertEqual(gm_run.png_name("tt", "face", "goo", "vp+ko:Cast Shadows"), "tt_face_goo_vp-ko-Cast-Shadows.png")

    def test_command(self):
        with tempfile.TemporaryDirectory() as d:
            out, cmd = gm_run.command(self.cfg(d), "goo:tt:face:vp+ko:Cast Shadows")
            self.assertEqual(cmd[0], "goo.exe")
            self.assertIn("C:/x/Tangtang.blend", cmd)
            self.assertIn("--factory-startup", cmd)
            self.assertEqual(cmd[cmd.index("--variant") + 1], "vp+ko:Cast Shadows")
            self.assertEqual(cmd[cmd.index("--face") + 1], "face_01")
            self.assertTrue(str(out).endswith("tt_face_goo_vp-ko-Cast-Shadows.png"))

    def test_refused_while_gate_runs(self):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            result = gm_run.run(self.cfg(d), gate_check=lambda: True, runner=lambda *a, **k: calls.append(a))
        self.assertEqual(calls, [])
        self.assertIn("refused", result[0][1])

    def test_existing_png_is_kept(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = self.cfg(d)
            out, _ = gm_run.command(cfg, cfg["jobs"][0])
            out.parent.mkdir(parents=True)
            out.write_bytes(b"png")
            result = gm_run.run(cfg, gate_check=lambda: False, runner=lambda *a, **k: self.fail("rendered"))
        self.assertEqual(result[0][1], "kept")

    def test_lock_is_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            with gm_run.Lock(Path(d) / "bl.lock"):
                with self.assertRaises(TimeoutError):
                    with gm_run.Lock(Path(d) / "bl.lock", wait=0):
                        pass
            self.assertFalse((Path(d) / "bl.lock").exists())


if __name__ == "__main__":
    unittest.main()
