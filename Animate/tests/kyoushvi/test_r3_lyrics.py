# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""R3 lipsync from lyrics: syllables are read from the lyrics and aligned to the voice (no Blender scene).

    python -m unittest tests/kyoushvi/test_r3_lyrics.py

Synthetic singing as in a song (short legato syllables, consonant dips, closed lips on m/b/p, breaths), so the
vowel guess from audio alone is put under the pressure it meets in real songs. Needs numpy: a Python without it
runs this file again with Blender's own Python (BLENDER_PYTHON, else the Blender 5.2 install).
"""
import importlib.util
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLENDER_PYTHON = os.environ.get(
    "BLENDER_PYTHON", r"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe")
FPS = 30
LYRICS = ("sakura no hana ga mau yoru ni\n"
          "kimi to aruita michi wo omoidasu\n"
          "boku wa mada yume no naka de\n"
          "kaze ni fukarete utau")
# (voice, seed, formant scale, pitch range, vowel reduction, music bleed): clean singing, then singing as in real
# songs (short vowels sliding toward the neutral vowel, a little music left in the stem), then a harder case
CASES = [("male", 1, 1.0, None, (0.0, 0.0), 0.0), ("female", 2, 1.0, None, (0.0, 0.0), 0.0),
         ("female", 3, 1.08, (300.0, 620.0), (0.25, 0.5), 0.15), ("male", 4, 0.95, (130.0, 330.0), (0.25, 0.5), 0.15),
         ("female", 5, 1.0, None, (0.35, 0.6), 0.25), ("male", 6, 1.0, None, (0.35, 0.6), 0.25)]
CLEAN = 2   # the first cases are clean singing

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Syllables(unittest.TestCase):
    """Reading the lyrics needs no numpy... but the module imports it, so it runs where numpy is."""

    @classmethod
    def setUpClass(cls):
        if not HAVE_NUMPY:
            raise unittest.SkipTest("runs under Blender's Python (see WithBlenderPython)")
        cls.lyrics = _load("lyrics", ROOT / "setup_wizard" / "kyoushvi" / "lyrics.py")

    def read(self, text):
        tokens, skipped = self.lyrics.syllables(text)
        return "".join(t["vowel"] if t["kind"] == "V" else t["kind"] for t in tokens), skipped

    def test_romaji_and_indonesian(self):
        self.assertEqual(self.read("sakura no hana"), ("AUAOAA", 0))
        self.assertEqual(self.read("aku cinta kamu"), ("AUIAAMU", 0))

    def test_lips_close_on_m_b_p(self):
        self.assertEqual(self.read("mama"), ("AMA", 0))       # the first m does not show: nothing before it
        self.assertEqual(self.read("ame ba pa"), ("AMEMAMA", 0))

    def test_long_vowels_and_y(self):
        self.assertEqual(self.read("saa"), ("A", 0))
        self.assertEqual(self.read("my sky"), ("II", 0))
        self.assertEqual(self.read("yuki"), ("UI", 0))

    def test_kana(self):
        self.assertEqual(self.read("\u3055\u304f\u3089"), ("AUA", 0))                    # sakura
        self.assertEqual(self.read("\u304d\u3087\u3046"), ("OU", 0))                      # kyou: small yo joins
        self.assertEqual(self.read("\u307f\u3093\u306a"), ("INA", 0))                     # minna (m at the start)
        self.assertEqual(self.read("\u3042\u307e\u30fc"), ("AMA", 0))                     # ama + long mark
        self.assertEqual(self.read("\u30e9\u30fc\u30e1\u30f3"), ("AMEN", 0))             # raamen

    def test_unreadable_characters_are_counted(self):
        text, skipped = self.read("\u685c sakura \u82b1")
        self.assertEqual((text, skipped), ("AUA", 2))

    def test_line_ends_are_marked(self):
        tokens, _ = self.lyrics.syllables("hana\nyume")
        self.assertEqual([t["line_end"] for t in tokens], [False, True, False, False, True])   # A A / U M E


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Alignment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vowels = _load("vowels", ROOT / "setup_wizard" / "kyoushvi" / "vowels.py")
        cls.lyrics = _load("lyrics", ROOT / "setup_wizard" / "kyoushvi" / "lyrics.py")
        cls.synth = _load("vowel_synth", ROOT / "tests" / "kyoushvi" / "vowel_synth.py")
        cls.tokens, _ = cls.lyrics.syllables(LYRICS)
        cls.results = []
        for voice, seed, scale, pitch, reduce, bleed in CASES:
            signal, truth, closures = cls.synth.phrase(voice, cls.tokens, seed=seed, scale=scale, pitch=pitch,
                                                       reduce=reduce, bleed=bleed)
            audio_opening, audio_vowels, _facts = cls.vowels.analyse_signal(signal, cls.synth.RATE, FPS)
            measured = cls.vowels.measure(signal, cls.synth.RATE, FPS)
            path = cls.lyrics.align(cls.tokens, measured, FPS)
            opening, weights = cls.lyrics.render(path, measured, FPS, cls.vowels.smooth_opening,
                                                 cls.vowels.blend_vowels)
            weights = cls.vowels.lead(weights, FPS)        # as the lipsync keys them, for both
            audio_vowels = cls.vowels.lead(audio_vowels, FPS)
            labels = cls.synth.frame_truth(truth, FPS, len(weights), margin=0.04)
            cls.results.append({"case": (voice, seed), "audio": cls._score(audio_vowels, labels),
                                "lyrics": cls._score(weights, labels), "opening": opening,
                                "closures": closures, "frames": len(weights)})

    @staticmethod
    def _score(weights, labels):
        hits = total = 0
        for frame_weights, label in zip(weights, labels):
            if label is None:
                continue
            total += 1
            if frame_weights is not None and max(frame_weights, key=frame_weights.get) == label:
                hits += 1
        return hits / max(total, 1)

    def test_lyrics_get_at_least_90_percent_of_the_frames_right(self):
        for result in self.results:
            self.assertGreaterEqual(result["lyrics"], 0.9, result["case"])

    def test_lyrics_beat_audio_alone_on_singing_like_real_songs(self):
        summary = [(r["case"], round(r["audio"], 2), round(r["lyrics"], 2)) for r in self.results]
        print("\nframes right, audio alone -> with lyrics:", summary)
        gains = [r["lyrics"] - r["audio"] for r in self.results[CLEAN:]]
        for gain in gains:
            self.assertGreater(gain, 0.03, summary)
        self.assertGreater(sum(gains) / len(gains), 0.1, summary)
        for result in self.results[:CLEAN]:     # clean singing: audio alone is already right; lyrics about as good
            self.assertGreater(result["lyrics"], result["audio"] - 0.04, summary)

    def test_lips_close_on_m_b_p(self):
        for result in self.results:
            for start, end in result["closures"]:   # 60 ms: under two frames; the lips meet within a frame of it
                frames = range(int(start * FPS) - 1, int(end * FPS) + 2)
                self.assertLess(min(result["opening"][f] for f in frames), 0.15, (result["case"], start))

    def test_too_many_syllables_for_the_audio_is_a_clear_error(self):
        measured = {"count": 10, "opening": np.ones(10), "distance": {}, "facts": {}}
        with self.assertRaises(ValueError):
            self.lyrics.align(self.tokens, measured, FPS)

    def test_lyrics_without_readable_vowels_are_a_clear_error(self):
        with self.assertRaises(ValueError):
            self.lyrics.align([], {"count": 10, "opening": np.ones(10), "distance": {}, "facts": {}}, FPS)


@unittest.skipIf(HAVE_NUMPY, "numpy is here: the tests run directly")
class WithBlenderPython(unittest.TestCase):
    def test_lyrics_under_blenders_python(self):
        if not os.path.isfile(BLENDER_PYTHON):
            self.skipTest("Blender's Python not found at %s (set BLENDER_PYTHON)" % BLENDER_PYTHON)
        done = subprocess.run([BLENDER_PYTHON, "-m", "unittest", "-v", str(Path(__file__).resolve())],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=900)
        self.assertEqual(done.returncode, 0, done.stdout[-3000:] + done.stderr[-3000:])


if __name__ == "__main__":
    sys.exit(unittest.main())
