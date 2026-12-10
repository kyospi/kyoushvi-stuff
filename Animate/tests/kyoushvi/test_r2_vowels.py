# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R2 lipsync vowels: synthetic sung vowels (male and female, gliding pitch) are recognised (no Blender scene).

    python -m unittest tests/kyoushvi/test_r2_vowels.py

The classifier needs numpy. A Python without numpy runs this file again with Blender's own Python
(BLENDER_PYTHON, else the Blender 5.2 install), so the test always runs.
"""
import importlib.util
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLENDER_PYTHON = os.environ.get(
    "BLENDER_PYTHON", r"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe")
FPS = 24
# (voice, seed, formant scale, pitch range): light and deep voices, a belted tenor, a low alto, a high soprano
CASES = [("male", 1, 1.0, None), ("female", 2, 1.0, None), ("male", 3, 1.0, (130.0, 330.0)),
         ("female", 4, 1.0, (180.0, 420.0)), ("female", 7, 1.08, (300.0, 620.0)), ("male", 8, 0.95, None)]

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Vowels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vowels = _load("vowels", ROOT / "setup_wizard" / "kyoushvi" / "vowels.py")
        cls.synth = _load("vowel_synth", ROOT / "tests" / "kyoushvi" / "vowel_synth.py")
        cls.results = []
        for voice, seed, scale, pitch in CASES:
            signal, truth = cls.synth.song(voice, seed=seed, scale=scale, pitch=pitch)
            started = time.perf_counter()
            opening, weights, facts = cls.vowels.analyse_signal(signal, cls.synth.RATE, FPS)
            seconds = time.perf_counter() - started
            labels = cls.synth.frame_truth(truth, FPS, len(weights))
            cls.results.append(((voice, seed), cls.synth.accuracy(weights, labels), facts, seconds,
                                len(signal) / cls.synth.RATE, opening, labels))

    def test_every_vowel_is_recognised_in_80_percent_of_its_frames(self):
        for case, accuracy, _facts, _s, _length, _o, _l in self.results:
            for vowel, share in accuracy.items():
                self.assertGreaterEqual(share, 0.8, "%s %s: %s" % (case, vowel, accuracy))

    def test_o_is_found(self):
        for case, accuracy, _facts, _s, _length, _o, _l in self.results:
            self.assertGreaterEqual(accuracy["O"], 0.8, "%s: %s" % (case, accuracy))

    def test_deep_voices_get_a_smaller_singer_scale_than_light_ones(self):
        scales = {case: facts["scale"] for case, _a, facts, _s, _length, _o, _l in self.results}
        self.assertLess(scales[("male", 1)], scales[("female", 2)], scales)

    def test_silence_closes_the_mouth_and_singing_opens_it(self):
        for case, _a, _facts, _s, _length, opening, labels in self.results:
            sung = sorted(o for o, label in zip(opening, labels) if label)
            self.assertGreater(sung[0], 0.1, case)                  # quiet vowels (a high I) open less
            self.assertGreater(sung[len(sung) // 2], 0.4, case)
            self.assertLess(opening[0], 0.05, case)   # each song starts with a short silence

    def test_fast_enough(self):
        for case, _a, _facts, seconds, length, _o, _l in self.results:
            self.assertLess(seconds, 0.25 * length, "%s: %.2f s for %.1f s of audio" % (case, seconds, length))


@unittest.skipIf(HAVE_NUMPY, "numpy is here: Vowels runs directly")
class WithBlenderPython(unittest.TestCase):
    def test_vowels_under_blenders_python(self):
        if not os.path.isfile(BLENDER_PYTHON):
            self.skipTest("Blender's Python not found at %s (set BLENDER_PYTHON)" % BLENDER_PYTHON)
        done = subprocess.run([BLENDER_PYTHON, "-m", "unittest", "-v", str(Path(__file__).resolve())],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=600)
        self.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-3000:])


if __name__ == "__main__":
    sys.exit(unittest.main())
