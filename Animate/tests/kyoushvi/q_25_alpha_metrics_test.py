# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-25 image metrics without Blender: matte (lost alpha) and dark fringe, on pictures whose truth is built in.

    python -m unittest tests/kyoushvi/q_25_alpha_metrics_test.py

Spec: docs/kyoushvi/specs/Q-25.md. tools/kyoushvi/qa/q25_alpha.py needs numpy: a Python without it runs this file
again with Blender's own Python (BLENDER_PYTHON, else the Blender 5.2 install). The fringe cases are made the way a
compositor makes them: a curve applied to straight colour (clean) or to premultiplied colour (the fault), so the
expected darkening is computed here from the curve, never taken from the module.
"""
import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "tools" / "kyoushvi" / "qa"
BLENDER_PYTHON = os.environ.get(
    "BLENDER_PYTHON", r"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe")

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    np = None
    HAVE_NUMPY = False


def _load(name):
    if str(QA) not in sys.path:
        sys.path.insert(0, str(QA))
    spec = importlib.util.spec_from_file_location(name + "_test_copy", QA / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def disc(colour, size=96, radius=30.0, ramp=4.0):
    """A disc of one straight colour whose rim falls from alpha 1 to 0 over `ramp` pixels (an anti-aliased edge)."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float64)
    distance = np.hypot(x - size / 2.0, y - size / 2.0)
    alpha = np.clip((radius - distance) / ramp, 0.0, 1.0)
    image = np.zeros((size, size, 4))
    image[..., :3] = colour
    image[..., 3] = alpha
    image[alpha == 0.0, :3] = 0.0
    return image


def curve(values):
    """A tonemapper-like curve with a dark toe (display values 0..1)."""
    return np.clip(values, 0.0, 1.0) ** 1.8


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Matte(unittest.TestCase):
    def setUp(self):
        self.q = _load("q25_alpha")

    def test_same_alpha_is_a_clean_matte(self):
        raw = disc((0.6, 0.4, 0.3))
        out = raw.copy()
        out[..., :3] = curve(raw[..., :3])
        result = self.q.matte(raw, out)
        self.assertEqual((result["changed"], result["background"], result["see_through"], result["halo"]),
                         (0.0, 0.0, 0.0, 0.0))

    def test_one_8bit_step_is_rounding_not_a_change(self):
        raw = disc((0.6, 0.4, 0.3))
        out = raw.copy()
        covered = raw[..., 3] > 0
        out[covered, 3] = np.clip(raw[covered, 3] - 1.0 / 255.0, 0.0, 1.0)
        self.assertEqual(self.q.matte(raw, out)["changed"], 0.0)

    def test_opaque_background_is_lost_alpha(self):
        raw = disc((0.6, 0.4, 0.3))
        out = raw.copy()
        out[..., 3] = 1.0
        result = self.q.matte(raw, out)
        self.assertEqual(result["background"], 1.0)
        self.assertEqual(result["halo"], 1.0)
        self.assertEqual(result["see_through"], 0.0)

    def test_blurred_alpha_is_see_through_and_halo(self):
        raw = disc((0.6, 0.4, 0.3), ramp=1.0)
        out = raw.copy()
        alpha = raw[..., 3]
        soft = alpha.copy()
        for axis in (0, 1):   # a 7 px box blur, like a compositor's soft edge
            soft = sum(np.roll(soft, shift, axis=axis) for shift in range(-3, 4)) / 7.0
        out[..., 3] = soft
        result = self.q.matte(raw, out)
        full = alpha >= 254.5 / 255.0
        self.assertAlmostEqual(result["see_through"], float((soft[full] < 254.5 / 255.0).mean()), places=6)
        self.assertGreater(result["see_through"], 0.0)
        self.assertGreater(result["halo"], 0.0)
        self.assertGreater(result["changed"], 0.0)


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Fringe(unittest.TestCase):
    def setUp(self):
        self.q = _load("q25_alpha")
        self.look = _load("q24_look")

    def scene(self):
        """Three discs side by side (dark outline, skin, bright) in one picture."""
        parts = [disc(colour) for colour in ((0.08, 0.07, 0.09), (0.62, 0.36, 0.26), (0.92, 0.86, 0.80))]
        return np.concatenate(parts, axis=1)

    def test_curve_on_straight_colour_has_no_fringe(self):
        raw = self.scene()
        out = raw.copy()
        out[..., :3] = curve(raw[..., :3])
        result = self.q.fringe(raw, out)
        self.assertGreater(result["edge_pixels"], 300)
        self.assertEqual(result["measured"], 1.0)
        self.assertEqual(result["dark"], 0.0)
        self.assertAlmostEqual(result["median"], 0.0, places=6)

    def test_curve_on_premultiplied_colour_is_a_dark_fringe(self):
        raw = self.scene()
        alpha = raw[..., 3:4]
        out = raw.copy()
        safe = np.where(alpha > 0, alpha, 1.0)
        out[..., :3] = np.where(alpha > 0, curve(raw[..., :3] * alpha) / safe, 0.0)   # f(c * a) / a
        result = self.q.fringe(raw, out)
        # The truth from the curve: per edge pixel, L* of f(c * a) / a against L* of f(c).
        edge = (alpha[..., 0] >= 0.05) & (alpha[..., 0] <= 0.95)
        clean = raw.copy()
        clean[..., :3] = curve(raw[..., :3])
        shift = self.look.srgb_to_lab(out)[..., 0][edge] - self.look.srgb_to_lab(clean)[..., 0][edge]
        self.assertAlmostEqual(result["dark"], float((shift <= -2.0).mean()), places=6)
        self.assertGreater(result["dark"], 0.5)
        low, _middle, high = result["by_alpha"]
        self.assertLess(low, high)   # the fault grows as alpha falls
        self.assertLess(result["median"], -2.0)

    def test_brighter_edges_are_not_dark_but_move_the_median(self):
        raw = self.scene()
        out = raw.copy()
        out[..., :3] = curve(raw[..., :3])
        edge = (raw[..., 3] >= 0.05) & (raw[..., 3] <= 0.95)
        out[edge, :3] = np.clip(out[edge, :3] * 1.3, 0.0, 1.0)
        result = self.q.fringe(raw, out)
        self.assertEqual(result["dark"], 0.0)
        self.assertGreater(result["median"], 1.0)


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Interior(unittest.TestCase):
    def setUp(self):
        self.q = _load("q25_alpha")

    def test_erode_square(self):
        mask = np.zeros((9, 9), dtype=bool)
        mask[2:7, 2:7] = True
        inner = self.q.erode(mask, 1)
        expected = np.zeros((9, 9), dtype=bool)
        expected[3:6, 3:6] = True
        self.assertTrue((inner == expected).all())

    def test_edge_only_change_leaves_the_interior(self):
        raw = disc((0.6, 0.4, 0.3), size=128, radius=40.0)
        before = raw.copy()
        after = raw.copy()
        edge = (raw[..., 3] > 0) & (raw[..., 3] < 1)
        after[edge, :3] = 0.0
        result = self.q.interior_change(before, after, raw)
        self.assertGreater(result["pixels"], 1000)
        self.assertEqual(result["visible"], 0.0)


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
