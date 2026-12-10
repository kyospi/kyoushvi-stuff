# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-24 image metrics without Blender: sRGB to L*a*b*, CIEDE2000, and the three outcome shares.

    python -m unittest tests/kyoushvi/q_24_look_metrics_test.py

Spec: docs/kyoushvi/specs/Q-24.md. tools/kyoushvi/qa/q24_look.py needs numpy: a Python without it runs this file
again with Blender's own Python (BLENDER_PYTHON, else the Blender 5.2 install), so every test always runs. The
reference numbers are published ones (Sharma, Wu, Dalal 2005 CIEDE2000 test pairs; the sRGB/CIELAB standard values),
never the module's own constants.
"""
import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tools" / "kyoushvi" / "qa" / "q24_look.py"
BLENDER_PYTHON = os.environ.get(
    "BLENDER_PYTHON", r"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe")

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    np = None
    HAVE_NUMPY = False


def _load():
    spec = importlib.util.spec_from_file_location("q24_look_test_copy", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Sharma, Wu, Dalal (2005), "The CIEDE2000 color-difference formula", table 1: (Lab1, Lab2, ΔE00).
SHARMA_PAIRS = [
    ((50.0000, 2.6772, -79.7751), (50.0000, 0.0000, -82.7485), 2.0425),
    ((50.0000, 3.1571, -77.2803), (50.0000, 0.0000, -82.7485), 2.8615),
    ((50.0000, 0.0000, 0.0000), (50.0000, -1.0000, 2.0000), 2.3669),
    ((50.0000, -1.0000, 2.0000), (50.0000, 0.0000, 0.0000), 2.3669),
    ((50.0000, 2.4900, -0.0010), (50.0000, -2.4900, 0.0009), 7.1792),
    ((50.0000, 2.5000, 0.0000), (73.0000, 25.0000, -18.0000), 27.1492),
    ((50.0000, 2.5000, 0.0000), (50.0000, 3.2592, 0.3350), 1.0000),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((22.7233, 20.0904, -46.6940), (23.0331, 14.9730, -42.5619), 2.0373),
    ((90.8027, -2.0831, 1.4410), (91.1528, -1.6435, 0.0447), 1.4441),
    ((2.0776, 0.0795, -1.1350), (0.9033, -0.0636, -0.5514), 0.9082),
]


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Colour(unittest.TestCase):
    def setUp(self):
        self.q = _load()

    def test_sharma_pairs(self):
        lab1 = np.array([pair[0] for pair in SHARMA_PAIRS])
        lab2 = np.array([pair[1] for pair in SHARMA_PAIRS])
        got = self.q.delta_e00(lab1, lab2)
        for (_a, _b, expected), value in zip(SHARMA_PAIRS, got):
            self.assertAlmostEqual(float(value), expected, places=4)

    def test_srgb_to_lab_reference_colours(self):
        # sRGB white, black, red and a mid grey in CIELAB D65 (IEC 61966-2-1 with the CIE 1976 formulas).
        pixels = np.array([[[255, 255, 255], [0, 0, 0], [255, 0, 0], [119, 119, 119]]], dtype=np.uint8)
        lab = self.q.srgb_to_lab(pixels)[0]
        self.assertAlmostEqual(lab[0][0], 100.0, places=2)
        self.assertLess(abs(lab[0][1]) + abs(lab[0][2]), 0.05)
        self.assertAlmostEqual(lab[1][0], 0.0, places=4)
        self.assertAlmostEqual(lab[2][0], 53.24, places=1)
        self.assertAlmostEqual(lab[2][1], 80.09, places=1)
        self.assertAlmostEqual(lab[2][2], 67.20, places=1)
        self.assertAlmostEqual(lab[3][0], 50.0, delta=0.3)

    def test_eight_bit_and_float_agree(self):
        pixels = np.array([[[10, 200, 77], [250, 3, 128]]], dtype=np.uint8)
        a = self.q.srgb_to_lab(pixels)
        b = self.q.srgb_to_lab(pixels.astype(np.float32) / 255.0)
        self.assertLess(float(np.abs(a - b).max()), 1e-5)


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Shares(unittest.TestCase):
    def setUp(self):
        self.q = _load()

    def _grey(self, value, size=(10, 10)):
        return np.full(size + (3,), value, dtype=np.uint8)

    def test_same_picture_is_zero(self):
        picture = np.random.default_rng(3).integers(0, 256, (20, 30, 3), dtype=np.uint8)
        self.assertEqual(self.q.mean_delta_e(picture, picture), 0.0)
        self.assertEqual(self.q.changed_share(picture, picture), 0.0)

    def test_changed_share_counts_only_the_mask(self):
        a, b = self._grey(120), self._grey(120)
        b[:, :3] = 200                      # 30 % of the columns change a lot
        self.assertAlmostEqual(self.q.changed_share(a, b), 0.3)
        mask = np.zeros((10, 10), dtype=bool)
        mask[:, :5] = True                  # half the picture: 3 of 5 columns changed
        self.assertAlmostEqual(self.q.changed_share(a, b, mask), 0.6)

    def test_a_change_under_the_visible_limit_is_not_counted(self):
        a, b = self._grey(120), self._grey(121)   # one 8-bit step of grey: ΔE00 about 0.3
        self.assertLess(self.q.mean_delta_e(a, b), 1.0)
        self.assertEqual(self.q.changed_share(a, b), 0.0)

    def test_rim_counts_brighter_pixels_only(self):
        base = self._grey(100)
        lit = base.copy()
        lit[0, :] = 220                     # brighter row: rim
        lit[1, :] = 10                      # darker row: shadow, not a rim
        silhouette = np.ones((10, 10), dtype=bool)
        self.assertAlmostEqual(self.q.rim_share(base, lit, silhouette), 0.1)

    def test_masks(self):
        rgba = np.zeros((4, 4, 4), dtype=np.uint8)
        rgba[:2, :, 3] = 255
        self.assertEqual(int(self.q.alpha_mask(rgba).sum()), 8)
        white = np.zeros((4, 4, 3), dtype=np.uint8)
        white[0, 0] = 255
        self.assertEqual(int(self.q.bright_mask(white).sum()), 1)

    def test_bad_input_is_refused(self):
        with self.assertRaises(ValueError):
            self.q.mean_delta_e(self._grey(1, (4, 4)), self._grey(1, (5, 4)))
        with self.assertRaises(ValueError):
            self.q.changed_share(self._grey(1), self._grey(1), np.zeros((10, 10), dtype=bool))
        with self.assertRaises(ValueError):
            self.q.alpha_mask(self._grey(1))


class WithBlenderPython(unittest.TestCase):
    @unittest.skipIf(HAVE_NUMPY, "numpy is here: the tests above ran")
    def test_under_blenders_python(self):
        if not os.path.isfile(BLENDER_PYTHON):
            self.skipTest("Blender's Python not found at %s (set BLENDER_PYTHON)" % BLENDER_PYTHON)
        done = subprocess.run([BLENDER_PYTHON, "-m", "unittest", "-v", str(Path(__file__).resolve())],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=600)
        self.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-3000:])
        self.assertIn("OK", done.stderr[-200:])


if __name__ == "__main__":
    sys.exit(unittest.main())
