# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""F2.1 easing math, plain Python.

    python -m unittest tests/kyoushvi/test_f2_1_ease_math.py
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard/kyoushvi/ease_math.py"
spec = importlib.util.spec_from_file_location("ease_math_under_test", SOURCE)
ease = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ease)


class EaseMathTests(unittest.TestCase):
    def assertPointsClose(self, left, right):
        for a, b in zip(left, right):
            self.assertAlmostEqual(a[0], b[0], places=4)
            self.assertAlmostEqual(a[1], b[1], places=4)

    def test_influence_and_speed_give_the_after_effects_handles(self):
        # 20 frames, value 0 -> 100. Out: 50% influence at speed 2/frame. In: 25% at speed 0.
        right, left = ease.handles_from_influence((10, 0), (30, 100), 50, 2.0, 25, 0.0)
        self.assertPointsClose([right, left], [(20, 20), (25, 100)])

    def test_easy_ease_preset_equals_a_third_influence_at_zero_speed(self):
        preset = ease.handles_from_bezier((0, 0), (30, 90), ease.PRESETS["Easy Ease"])
        influence = ease.handles_from_influence((0, 0), (30, 90), 100 / 3, 0.0, 100 / 3, 0.0)
        self.assertPointsClose(preset, influence)

    def test_linear_preset_puts_the_handles_on_the_straight_line(self):
        right, left = ease.handles_from_bezier((0, 10), (9, 40), ease.PRESETS["Linear"])
        self.assertPointsClose([right, left], [(3, 20), (6, 30)])

    def test_reference_curve_passes_through_both_keys_and_eases(self):
        k0, k1 = (0, 0), (30, 90)
        right, left = ease.handles_from_bezier(k0, k1, ease.PRESETS["Easy Ease"])
        self.assertAlmostEqual(ease.bezier_value(k0, right, left, k1, 0), 0, places=4)
        self.assertAlmostEqual(ease.bezier_value(k0, right, left, k1, 30), 90, places=4)
        self.assertAlmostEqual(ease.bezier_value(k0, right, left, k1, 15), 45, places=3)
        self.assertLess(ease.bezier_value(k0, right, left, k1, 5), 90 * 5 / 30)  # slow start

    def test_influence_is_clamped_to_what_after_effects_allows(self):
        right, _left = ease.handles_from_influence((0, 0), (10, 10), 500, 0.0, 0, 0.0)
        self.assertAlmostEqual(right[0], 10.0, places=4)   # 100% at most
        _right, left = ease.handles_from_influence((0, 0), (10, 10), 50, 0.0, 0, 0.0)
        self.assertAlmostEqual(left[0], 9.99, places=2)    # 0.1% at least

    def test_every_built_in_preset_is_four_numbers_with_time_inside_the_segment(self):
        for name, values in ease.PRESETS.items():
            with self.subTest(preset=name):
                self.assertEqual(len(values), 4)
                self.assertTrue(0.0 <= values[0] <= 1.0 and 0.0 <= values[2] <= 1.0)

    def test_presets_load_from_a_json_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "presets.json"
            path.write_text(json.dumps({"Snap": [0.9, 0, 0.1, 1], "Bad": [1, 2], "Out of range": [2, 0, 0.5, 1]}),
                            encoding="utf-8")
            presets, problems = ease.load_presets(str(path))
        self.assertEqual(presets, {"Snap": (0.9, 0.0, 0.1, 1.0)})
        self.assertEqual(len(problems), 2)

    # ---- curve editor (R2): handle position <-> influence / speed ----
    def test_handle_position_round_trips_through_influence_and_speed(self):
        for name, bezier in ease.PRESETS.items():
            with self.subTest(preset=name):
                influence = ease.influence_from_bezier(bezier)
                back = ease.bezier_from_influence(*influence)
                for got, want in zip(back, bezier):
                    # Ease In / Ease Out have a zero-length handle; After Effects' 0.1% minimum applies.
                    self.assertAlmostEqual(got, want, delta=0.001 + 1e-9)

    def test_influence_and_speed_round_trip_through_the_handle_position(self):
        for values in ((33.333, 0.0, 33.333, 0.0), (75.0, 1.5, 10.0, -0.4), (100.0, 1.0, 0.5, 2.0)):
            with self.subTest(values=values):
                back = ease.influence_from_bezier(ease.bezier_from_influence(*values))
                for got, want in zip(back, values):
                    self.assertAlmostEqual(got, want, places=6)

    def test_easy_ease_reads_as_a_third_influence_at_zero_speed(self):
        out_influence, out_speed, in_influence, in_speed = ease.influence_from_bezier(ease.PRESETS["Easy Ease"])
        self.assertAlmostEqual(out_influence, 100 / 3, places=4)
        self.assertAlmostEqual(in_influence, 100 / 3, places=4)
        self.assertAlmostEqual(out_speed, 0.0)
        self.assertAlmostEqual(in_speed, 0.0)

    def test_linear_reads_as_the_average_speed_on_both_sides(self):
        _out, out_speed, _in, in_speed = ease.influence_from_bezier(ease.PRESETS["Linear"])
        self.assertAlmostEqual(out_speed, 1.0)
        self.assertAlmostEqual(in_speed, 1.0)

    def test_relative_speed_gives_the_same_handles_as_after_effects_speed(self):
        k0, k1 = (10, 5), (40, 65)        # average speed 2 per frame
        bezier = ease.bezier_from_influence(60, 0.5, 20, 1.5)
        speed = ease.average_speed(k0, k1)
        self.assertAlmostEqual(speed, 2.0)
        self.assertPointsClose(ease.handles_from_bezier(k0, k1, bezier),
                               ease.handles_from_influence(k0, k1, 60, 0.5 * speed, 20, 1.5 * speed))

    def test_segment_handles_round_trip_through_the_normalized_curve(self):
        for k0, k1 in (((1, 0), (21, 10)), ((5, 3), (8, -4))):    # rising and falling segments
            for name, bezier in ease.PRESETS.items():
                with self.subTest(segment=(k0, k1), preset=name):
                    right, left = ease.handles_from_bezier(k0, k1, bezier)
                    back = ease.bezier_from_handles(k0, right, left, k1)
                    for got, want in zip(back, bezier):
                        self.assertAlmostEqual(got, want, places=6)

    def test_a_flat_segment_has_no_normalized_curve(self):
        self.assertIsNone(ease.bezier_from_handles((0, 2), (3, 2), (6, 2), (9, 2)))
        self.assertIsNone(ease.bezier_from_handles((4, 0), (4, 0), (4, 1), (4, 1)))

    def test_handle_times_outside_the_segment_are_kept_inside(self):
        bezier = ease.bezier_from_handles((0, 0), (-2, 1), (14, 9), (10, 10))
        self.assertEqual((bezier[0], bezier[2]), (0.0, 1.0))

    def test_sampled_curve_runs_from_the_first_to_the_second_key(self):
        points = ease.sample_bezier(ease.PRESETS["Easy Ease"], 20)
        self.assertEqual(len(points), 21)
        self.assertPointsClose([points[0], points[-1]], [(0, 0), (1, 1)])
        self.assertPointsClose([points[10]], [(0.5, 0.5)])
        self.assertTrue(all(a[0] <= b[0] for a, b in zip(points, points[1:])))

    def test_a_broken_preset_file_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.json"
            path.write_text("{not json", encoding="utf-8")
            presets, problems = ease.load_presets(str(path))
        self.assertEqual(presets, {})
        self.assertEqual(len(problems), 1)


if __name__ == "__main__":
    unittest.main()
