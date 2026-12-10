# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-01: the same seconds give the same motion at 24, 29.97, 30 and 60 fps (no Blender).

Spec: docs/kyoushvi/specs/S1-01.md. timebase.py is loaded on its own. The checks measure outcomes: a duration
round-trips through frames, a fixed-rate solver's clock stays on the frames' clock, a decay or a pull retuned
for another fps reaches the same state after the same seconds.

    python -m unittest tests/kyoushvi/s1_01_timebase_test.py
"""
import importlib.util
import math
import unittest
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi" / "timebase.py"
spec = importlib.util.spec_from_file_location("timebase_under_test", SOURCE)
timebase = importlib.util.module_from_spec(spec)
spec.loader.exec_module(timebase)

RATES = (24, 25, 30, 48, 50, 60, 120)


def scene(fps, base=1.0, start=1, end=250):
    return SimpleNamespace(render=SimpleNamespace(fps=fps, fps_base=base), frame_start=start, frame_end=end)


class FrameRateTests(unittest.TestCase):
    def test_reads_scene_render_settings_and_numbers(self):
        self.assertEqual(timebase.fps(scene(60)), 60.0)
        self.assertEqual(timebase.fps(scene(60).render), 60.0)
        self.assertEqual(timebase.fps(24), 24.0)
        ntsc = timebase.fps(scene(30, 1.001))
        self.assertAlmostEqual(ntsc, 29.97003, places=5)

    def test_rejects_rates_that_cannot_be_right(self):
        for bad in (0, -30, float("nan"), float("inf"), scene(30, 0.0)):
            with self.assertRaises(ValueError):
                timebase.fps(bad)


class SecondsTests(unittest.TestCase):
    def test_seconds_round_trip_at_every_rate(self):
        for rate in RATES + (scene(30, 1.001),):
            for seconds in (0.0, 0.05, 0.866, 1.5, 3.0, 60.0):
                frames = timebase.frames(seconds, rate)
                self.assertAlmostEqual(timebase.seconds(frames, rate), seconds, places=9)
                self.assertAlmostEqual(timebase.time_at(timebase.frame_at(seconds, rate, start=1), rate, start=1),
                                       seconds, places=9)

    def test_a_breath_lasts_the_same_time_at_any_fps(self):
        # Idle breath of 4 s: 15 breaths a minute whatever the scene's frame rate.
        for rate in RATES:
            period = timebase.frame_count(4.0, rate)
            self.assertAlmostEqual(timebase.per_minute(period, rate), 15.0, delta=0.4)

    def test_frame_count_rounds_half_up_and_respects_minimum(self):
        self.assertEqual(timebase.frame_count(0.5 / 24, 24), 1)    # half a frame rounds up
        self.assertEqual(timebase.frame_count(2.5 / 24, 24), 3)    # not banker's rounding
        self.assertEqual(timebase.frame_count(0.0, 60), 1)         # never 0 frames by default
        self.assertEqual(timebase.frame_count(0.0, 60, minimum=0), 0)

    def test_scene_duration_counts_both_ends(self):
        self.assertAlmostEqual(timebase.duration(scene(30, start=1, end=450)), 15.0)
        self.assertAlmostEqual(timebase.duration(scene(60, start=1, end=900)), 15.0)

    def test_labels_show_seconds_and_frames(self):
        self.assertEqual(timebase.describe(1.5, scene(30)), "1.5 s · 45 frames")
        self.assertEqual(timebase.describe(1.5, scene(60)), "1.5 s · 90 frames")
        self.assertEqual(timebase.describe(1 / 30, 30), "0.03 s · 1 frame")


class LegacyTests(unittest.TestCase):
    def test_frames_at_30_keep_their_duration_in_a_60_fps_scene(self):
        # Walk's old Cycle Length default 26 "frames" was tuned at 30 fps: 0.867 s per two steps.
        self.assertAlmostEqual(timebase.legacy_seconds(26), 26 / 30)
        for rate in RATES:
            frames = timebase.legacy_frames(26, rate)
            self.assertAlmostEqual(timebase.seconds(frames, rate), 26 / 30, places=9)
        self.assertAlmostEqual(timebase.legacy_frames(26, 60), 52.0)
        self.assertAlmostEqual(timebase.legacy_frames(90, 24), 72.0)  # Idle breath 90 at 30 = 3 s

    def test_steps_per_minute_of_a_legacy_walk_match_across_fps(self):
        # Two steps per cycle: a cycle stored as 26 frames at 30 fps walks the same pace at 24, 30, 60.
        paces = [2 * timebase.per_minute(timebase.legacy_frames(26, rate), rate) for rate in (24, 30, 60)]
        for pace in paces:
            self.assertAlmostEqual(pace, paces[0], places=9)


class PhysicsTests(unittest.TestCase):
    def test_bullet_substep_stays_near_one_720th_of_a_second(self):
        for rate in RATES + (scene(30, 1.001),):
            substeps = timebase.substeps_per_frame(rate)
            step = timebase.physics_step(rate, substeps)
            self.assertLess(abs(step * 720.0 - 1.0), 0.05, (rate, substeps, step))
        self.assertGreaterEqual(timebase.substeps_per_frame(2000), 1)

    def test_a_fixed_rate_solver_never_drifts_from_the_frames(self):
        for rate in RATES + (scene(30, 1.001),):
            fps = timebase.fps(rate)
            schedule = timebase.fixed_schedule(int(fps * 30), rate, step_rate=120.0)
            self.assertEqual(schedule[0], 0)
            total = 0
            for index, steps in enumerate(schedule):
                total += steps
                solver_time = total / 120.0
                frame_time = index / fps
                self.assertLessEqual(abs(solver_time - frame_time), 0.5 / 120.0 + 1e-12, (rate, index))

    def test_a_decay_retuned_for_another_fps_ends_in_the_same_place_after_one_second(self):
        keep_at_60 = 0.9  # velocity kept per frame, tuned at 60 fps
        expected = keep_at_60 ** 60
        for rate in (24, 30, 48):
            keep = timebase.rescale_keep(keep_at_60, 60, rate)
            self.assertAlmostEqual(keep ** rate, expected, places=12)

    def test_a_pull_toward_a_target_retuned_for_another_fps_closes_the_same_gap(self):
        gain_at_60 = 0.15

        def remaining(gain, frames):
            value = 0.0
            for _ in range(frames):
                value += gain * (1.0 - value)
            return 1.0 - value

        reference = remaining(gain_at_60, 60)
        for rate in (24, 30, 120):
            self.assertAlmostEqual(remaining(timebase.rescale_gain(gain_at_60, 60, rate), rate), reference,
                                   places=12)

    def test_physics_helpers_refuse_bad_values(self):
        for call in (lambda: timebase.physics_step(30, 0), lambda: timebase.substeps_per_frame(30, 0),
                     lambda: timebase.fixed_steps(3, 30, 0), lambda: timebase.rescale_gain(1.5, 60, 30),
                     lambda: timebase.rescale_keep(-0.1, 60, 30), lambda: timebase.per_minute(0, 30)):
            with self.assertRaises(ValueError):
                call()
        self.assertTrue(math.isclose(timebase.frame_step(scene(60)), 1 / 60))


if __name__ == "__main__":
    unittest.main()
