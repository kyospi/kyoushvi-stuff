# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""P0-10: the outcome metrics on synthetic data with known answers, the constant lint, and the expected-red registry.

Spec: docs/kyoushvi/specs/P0-10.md (metrics), docs/kyoushvi/specs/P0-09.md (registry). No Blender, no numpy.

    python -m unittest -v tests/kyoushvi/test_p0_metrics.py

Every expected number below is worked out from the synthetic signal itself (its period, its step, its geometry),
never read from the code under test. The lint test scans every tests/kyoushvi file: a new assertion built from a
MAX_* or PRESETS constant fails it; the ones known today are expected red (ENG-01) and printed as XFAIL lines.
"""
import math
import random
import sys
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "kyoushvi"))

from qa import constant_lint, expected_red, metrics  # noqa: E402

SCOPE = Path(__file__).name


# ---------------------------------------------------------------- synthetic feet
def walk(cycle=1.0, stance=0.6, stride=0.8, lift=0.05, seconds=4.0, rate=120.0, slide=0.0, smooth=True,
         treadmill=0.0):
    """Left and right foot paths of an ideal walk: each foot stands still for `stance` of the cycle, then swings
    `stride` metres forward along an arc of height `lift`. The right foot is half a cycle behind. slide: metres
    a planted foot slides forward over its stance; treadmill: the ground moves back at this speed (m/s).
    smooth: the foot lifts straight up for the first and last 10 % of the swing and eases forward in between
    (velocity 0 at both ends, sin^2 arc); else it starts and stops at full speed (a linear swing on a sine arc: the
    kinks of a foot pop)."""
    times = [i / rate for i in range(int(seconds * rate) + 1)]

    def foot(offset):
        out = []
        for t in times:
            phase_time = t + offset * cycle
            k, phase = divmod(phase_time / cycle, 1.0)
            base = k * stride
            if phase < stance:
                x = base + slide * (phase / stance)
                z = 0.0
            else:
                s = (phase - stance) / (1.0 - stance)
                moving = min(1.0, max(0.0, (s - 0.1) / 0.8))
                share = 0.5 - 0.5 * math.cos(math.pi * moving) if smooth else s
                x = base + slide + (stride - slide) * share
                z = lift * (math.sin(math.pi * s) ** 2 if smooth else math.sin(math.pi * s))
            out.append((x - treadmill * t, 0.1 if offset == 0 else -0.1, z))
        return out
    return times, foot(0.0), foot(0.5)


class FeetTest(unittest.TestCase):
    def test_steps_per_minute_counts_both_feet(self):
        for cycle in (1.0, 1.25, 0.8):
            times, left, right = walk(cycle=cycle)
            # one touch-down per foot per cycle: 2 steps per cycle
            self.assertAlmostEqual(metrics.steps_per_minute(left, right, times), 120.0 / cycle, delta=0.5)

    def test_steps_per_minute_needs_three_touch_downs(self):
        times, left, right = walk(seconds=0.9)
        self.assertEqual(metrics.steps_per_minute(left, right, times), 0.0)

    def test_double_support_share(self):
        for stance in (0.6, 0.65):
            # the sine arc leaves the ground at once, so the contact is the stance itself (to 3 ms at 1 mm)
            times, left, right = walk(stance=stance, smooth=False)
            # both feet planted when the two stances overlap: 2*stance - 1 of the cycle
            self.assertAlmostEqual(metrics.double_support(left, right, times, height=0.001), 2 * stance - 1.0,
                                   delta=0.02)

    def test_a_planted_foot_that_stays_put_has_no_skate(self):
        times, left, _right = walk()
        skate = metrics.foot_skate(left, times, height=0.001)
        self.assertLess(skate.worst, 1e-9)
        self.assertGreaterEqual(len(skate.per_contact), 3)

    def test_skate_is_how_far_the_planted_foot_slides(self):
        times, left, _right = walk(slide=0.012)
        skate = metrics.foot_skate(left, times, height=0.001)
        self.assertAlmostEqual(skate.worst, 0.012, places=6)
        self.assertAlmostEqual(skate.total, 0.012 * len(skate.per_contact), places=6)
        self.assertGreater(skate.speed, 0.012 / 0.6 * 0.99)     # at least 1.2 cm over the 0.6 s stance

    def test_in_place_walk_measured_against_the_treadmill(self):
        times, left, _right = walk(treadmill=0.8)
        moving = metrics.foot_skate(left, times, height=0.001)
        self.assertGreater(moving.worst, 0.4)    # the foot travels back 0.8 m/s * 0.6 s with the ground
        fixed = metrics.foot_skate(left, times, height=0.001, ground_velocity=(-0.8, 0.0))
        self.assertLess(fixed.worst, 1e-9)

    def test_contacts_ignore_a_brush_shorter_than_min_seconds(self):
        times = [i / 100.0 for i in range(101)]
        points = [(0.0, 0.0, 0.0 if 0.5 <= t <= 0.52 else 0.1) for t in times]
        self.assertEqual(metrics.contacts(points, times, height=0.01, min_seconds=0.05), [])
        self.assertEqual(len(metrics.contacts(points, times, height=0.01, min_seconds=0.01)), 1)

    def test_velocity_jumps_of_a_sudden_stop(self):
        rate = 30.0
        step = 0.25 / rate                          # every 0.25 frame
        times = [i * step for i in range(41)]
        speed = 1.5                                 # m/s, then a dead stop at the middle sample
        points = [(min(t, times[20]) * speed, 0.0, 0.0) for t in times]
        jumps = metrics.velocity_jumps(points, times, rate)
        # 1.5 m/s = 5 cm per frame at 30 fps, lost within one sample
        self.assertAlmostEqual(max(j for _t, j in jumps), speed * 100.0 / rate, places=6)

    def test_velocity_jumps_of_a_smooth_swing_follow_its_acceleration(self):
        rate, period, amplitude = 30.0, 0.8, 0.2
        step = 0.25 / rate
        times = [i * step for i in range(int(2 * period / step))]
        points = [(amplitude * math.sin(2 * math.pi * t / period), 0.0, 0.0) for t in times]
        jumps = metrics.velocity_jumps(points, times, rate)
        peak_acceleration = amplitude * (2 * math.pi / period) ** 2
        # largest velocity change per sample = a * dt, in cm per frame
        self.assertAlmostEqual(max(j for _t, j in jumps), peak_acceleration * step * 100.0 / rate, delta=0.01)

    def test_pop_score_does_not_depend_on_fps(self):
        smooth, kinked = [], []
        for rate in (24.0, 30.0, 60.0):
            times, left, _right = walk(rate=rate * 4)
            smooth.append(metrics.pop_score(left, times))
            times, left, _right = walk(rate=rate * 4, smooth=False)
            kinked.append(metrics.pop_score(left, times))
        self.assertLess(max(smooth), 1.0)
        self.assertGreater(min(kinked), 1.0)
        self.assertLess(max(smooth) - min(smooth), 0.05)        # same motion, same score at every fps

    def test_series_must_match(self):
        with self.assertRaises(ValueError):
            metrics.contacts([(0, 0, 0)], [0.0, 1.0])
        with self.assertRaises(ValueError):
            metrics.contacts([(0, 0, 0), (0, 0, 0)], [1.0, 1.0])


# ---------------------------------------------------------------- cycles
class CycleTest(unittest.TestCase):
    def test_breaths_per_minute_of_a_drifting_noisy_breath(self):
        chance = random.Random(4)
        for per_minute in (12.0, 15.0, 40.0):
            hz = per_minute / 60.0
            times = [i / 30.0 for i in range(30 * 30)]
            values = [0.02 * math.sin(2 * math.pi * hz * t) + 0.001 * t + chance.gauss(0.0, 0.002) for t in times]
            self.assertAlmostEqual(metrics.breaths_per_minute(values, times), per_minute, delta=per_minute * 0.02)

    def test_flat_signal_has_no_cycles(self):
        times = [i / 30.0 for i in range(90)]
        self.assertEqual(metrics.cycles_per_minute([0.5] * 90, times), 0.0)


# ---------------------------------------------------------------- springs
def second_order(zeta, hz, seconds=3.0, rate=240.0, delay=0.5, size=0.1):
    """Unit step response of a mass on a spring (natural frequency hz, damping ratio zeta), stepping at `delay`."""
    omega = 2 * math.pi * hz
    times = [i / rate for i in range(int(seconds * rate))]
    values = []
    for t in times:
        if t < delay:
            values.append(0.0)
            continue
        s = t - delay
        if zeta < 1.0:
            wd = omega * math.sqrt(1 - zeta ** 2)
            y = 1 - math.exp(-zeta * omega * s) * (math.cos(wd * s) + zeta / math.sqrt(1 - zeta ** 2) * math.sin(wd * s))
        else:
            y = 1 - (1 + omega * s) * math.exp(-omega * s)       # critically damped
        values.append(size * y)
    return times, values


class SpringTest(unittest.TestCase):
    def test_step_response_of_an_underdamped_spring(self):
        zeta, hz = 0.2, 3.0
        times, values = second_order(zeta, hz)
        answer = metrics.step_response(times, values, step_time=0.5, final=0.1)
        damped = hz * math.sqrt(1 - zeta ** 2)
        self.assertAlmostEqual(answer.frequency, damped, delta=damped * 0.02)
        self.assertAlmostEqual(answer.overshoot, math.exp(-zeta * math.pi / math.sqrt(1 - zeta ** 2)), delta=0.01)
        envelope = -math.log(0.05 * math.sqrt(1 - zeta ** 2)) / (zeta * 2 * math.pi * hz)
        # the response is inside the 5 % band once its envelope is, and at most half a ringing period earlier
        self.assertLessEqual(answer.settle, envelope + 1e-3)
        self.assertGreaterEqual(answer.settle, envelope - 0.5 / damped)

    def test_a_tiny_wobble_in_one_swing_is_not_a_second_peak(self):
        # W-04: 0.1 mm of wobble at the bottom of one swing (the 60 fps spring step) read as two peaks, doubling the
        # frequency (2.07 Hz for a 1.03 Hz swing)
        zeta, hz = 0.2, 1.0
        times, values = second_order(zeta, hz)
        wobbly = [v + (0.0001 * (-1) ** i if 0.9 < t < 1.3 else 0.0) for i, (t, v) in enumerate(zip(times, values))]
        answer = metrics.step_response(times, wobbly, step_time=0.5, final=0.1)
        damped = hz * math.sqrt(1 - zeta ** 2)
        self.assertAlmostEqual(answer.frequency, damped, delta=damped * 0.05)

    def test_critically_damped_spring_does_not_ring(self):
        times, values = second_order(1.0, 3.0)
        answer = metrics.step_response(times, values, step_time=0.5, final=0.1)
        self.assertEqual(answer.frequency, 0.0)
        self.assertLess(answer.overshoot, 1e-6)
        # 1 - (1 + wt) e^-wt = 0.95 at wt = 4.74
        self.assertAlmostEqual(answer.settle, 4.744 / (2 * math.pi * 3.0), delta=1.0 / 240 + 1e-3)

    def test_step_response_needs_a_step(self):
        times = [i / 30.0 for i in range(30)]
        with self.assertRaises(ValueError):
            metrics.step_response(times, [0.0] * 30, step_time=0.5)
        with self.assertRaises(ValueError):
            metrics.step_response(times, [0.0] * 30, step_time=0.0)

    def test_jitter_ratio_of_sines(self):
        for samples in (8, 4, 16):
            path = [(math.sin(2 * math.pi * i / samples), 0.0, 0.0) for i in range(samples * 10)]
            self.assertAlmostEqual(metrics.jitter_ratio(path), 2 * math.sin(math.pi / samples), delta=0.01)
            self.assertAlmostEqual(metrics.jitter_limit(samples / 30.0, 30.0), 2 * math.sin(math.pi / samples),
                                   places=9)

    def test_jitter_ratio_against_a_reference_path(self):
        rate = 30.0
        smooth = [(0.3 * math.sin(2 * math.pi * 0.5 * i / rate), 0.0, 0.0) for i in range(120)]
        shaky = [(x + 0.002 * (-1) ** i, y, z) for i, (x, y, z) in enumerate(smooth)]
        self.assertAlmostEqual(metrics.jitter_ratio(shaky, smooth), 2.0, places=6)   # a shake every frame
        self.assertGreater(metrics.jitter_ratio(shaky, smooth), metrics.jitter_limit(0.25, rate))
        self.assertLess(metrics.jitter_ratio(smooth), metrics.jitter_limit(0.25, rate))


# ---------------------------------------------------------------- lipsync
class LipsyncTest(unittest.TestCase):
    def test_closed_runs(self):
        openness = [0.5, 0.05, 0.02, 0.4, 0.0, 0.6, 0.03, 0.03, 0.03]
        self.assertEqual(metrics.closed_runs(openness), [(1, 2), (4, 1), (6, 3)])

    def test_mbp_holds_per_event(self):
        openness = [0.6] * 30
        for frame in (5, 6):            # a 2-frame closure at 5-6
            openness[frame] = 0.0
        openness[15] = 0.05             # a 1-frame closure
        holds = metrics.mbp_holds(openness, [6, 14, 25])
        self.assertEqual(holds, [2, 1, 0])
        self.assertEqual(metrics.mbp_holds(openness, [25], reach=0), [0])


# ---------------------------------------------------------------- framing
IDENTITY = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


class FramingTest(unittest.TestCase):
    def test_centre_and_edges_of_a_landscape_camera(self):
        camera = metrics.Camera(IDENTITY, lens=50.0, sensor_width=36.0, resolution=(1920, 1080))
        self.assertEqual(metrics.camera_view(camera, (0.0, 0.0, -5.0)), (0.5, 0.5, 5.0))
        half_width = 18.0 / 50.0 * 5.0              # half the sensor over the lens, at 5 m
        x, y, _depth = metrics.camera_view(camera, (half_width, half_width * 1080 / 1920, -5.0))
        self.assertAlmostEqual(x, 1.0, places=9)
        self.assertAlmostEqual(y, 1.0, places=9)

    def test_portrait_auto_fit_puts_the_sensor_on_the_height(self):
        camera = metrics.Camera(IDENTITY, lens=50.0, sensor_width=36.0, resolution=(1080, 1920))
        half_height = 18.0 / 50.0 * 5.0
        self.assertAlmostEqual(metrics.camera_view(camera, (0.0, half_height, -5.0))[1], 1.0, places=9)
        self.assertAlmostEqual(metrics.camera_view(camera, (half_height * 1080 / 1920, 0.0, -5.0))[0], 1.0, places=9)
        vertical = metrics.Camera(IDENTITY, lens=50.0, sensor_height=24.0, sensor_fit="VERTICAL",
                                  resolution=(1920, 1080))
        self.assertAlmostEqual(metrics.camera_view(vertical, (0.0, 12.0 / 50.0 * 5.0, -5.0))[1], 1.0, places=9)

    def test_shift_and_orthographic(self):
        shifted = metrics.Camera(IDENTITY, resolution=(1920, 1080), shift=(0.1, 0.0))
        self.assertAlmostEqual(metrics.camera_view(shifted, (0.0, 0.0, -5.0))[0], 0.4, places=9)
        ortho = metrics.Camera(IDENTITY, kind="ORTHO", ortho_scale=6.0, resolution=(1000, 1000))
        self.assertAlmostEqual(metrics.camera_view(ortho, (3.0, -3.0, -50.0))[0], 1.0, places=9)
        self.assertAlmostEqual(metrics.camera_view(ortho, (3.0, -3.0, -50.0))[1], 0.0, places=9)

    def test_a_moved_and_turned_camera(self):
        # 90 degrees about X: the camera looks along +Y with +Z up, from 10 m behind the origin
        turned = [[1, 0, 0, 0], [0, 0, -1, -10], [0, 1, 0, 1], [0, 0, 0, 1]]
        camera = metrics.Camera(turned, lens=50.0, resolution=(1080, 1920))
        x, y, depth = metrics.camera_view(camera, (0.0, 0.0, 1.0))
        self.assertAlmostEqual(x, 0.5, places=9)
        self.assertAlmostEqual(y, 0.5, places=9)
        self.assertAlmostEqual(depth, 10.0, places=9)
        self.assertLess(metrics.camera_view(camera, (0.0, -20.0, 1.0))[2], 0.0)      # behind the camera

    def test_inside_share(self):
        camera = metrics.Camera(IDENTITY, resolution=(1080, 1920))
        points = [(0.0, 0.0, -5.0), (0.0, 0.0, 5.0), (50.0, 0.0, -5.0), (0.0, -1.6, -5.0)]
        self.assertEqual(metrics.inside_share(camera, points), 0.5)       # centre and low point in, behind/side out
        # the low point (y ~ 0.06) is under the caption bar of a short video
        self.assertEqual(metrics.inside_share(camera, points, metrics.SHORT_SAFE_ZONE), 0.25)


# ---------------------------------------------------------------- the constant lint
def lint(source):
    return constant_lint.scan_source(textwrap.dedent(source), "t_blender.py")


class ConstantLintTest(unittest.TestCase):
    def test_a_threshold_from_a_cap_constant_is_found(self):
        found = lint('''
            from setup_wizard.kyoushvi import sway_spring as motion
            check("bends at most the limit", bend <= motion.MAX_SPRING_ANGLE * 2 + 0.01, bend)
        ''')
        self.assertEqual([(v.constants, v.label) for v in found], [(("MAX_SPRING_ANGLE",), "bends at most the limit")])

    def test_taint_follows_assignments(self):
        found = lint('''
            from setup_wizard.kyoushvi import look
            colour, brightness = look.PRESETS["WARM"]
            wanted = [c * brightness for c in colour]
            check("the light is the preset", close(light.color, wanted))
        ''')
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].constants, ("PRESETS",))

    def test_imported_by_name_and_unittest_asserts(self):
        found = lint('''
            from setup_wizard.kyoushvi.activity import MAX_ENTRIES
            import setup_wizard.kyoushvi.sway_spring as spring
            assert len(entries) <= MAX_ENTRIES
            self.assertLessEqual(angle, spring.MAX_SPRING_ANGLE)
        ''')
        self.assertEqual(sorted(v.constants for v in found), [("MAX_ENTRIES",), ("MAX_SPRING_ANGLE",)])

    def test_a_preset_as_input_is_fine(self):
        self.assertEqual(lint('''
            from setup_wizard.kyoushvi import sway_spring
            count = sway_spring.bake_spring(rig, scene, "HAIR", 1, 24, *sway_spring.PRESETS["HAIR"])
            check("the hair was baked", count > 0, count)
            for name in sway_spring.PRESETS:
                check("preset %s settles" % name, settle(name) < 1.5)
            stiffness, damping, gravity = sway_spring.PRESETS["SOFT"]
            check("a soft strand rings", ringing(stiffness, damping) > 0.0)
        '''), [])

    def test_constants_of_other_modules_are_fine(self):
        self.assertEqual(lint('''
            import math
            from somewhere import MAX_X
            check("x", v <= math.MAX_ANYTHING and v <= MAX_X)
        '''), [])

    def test_a_module_loaded_from_its_file(self):
        found = lint('''
            import importlib.util
            ease = importlib.util.module_from_spec(spec)
            self.assertEqual(curve, ease.PRESETS["Easy Ease"])
        ''')
        self.assertEqual(len(found), 1)

    def test_no_test_file_builds_an_assertion_from_a_cap_or_preset_constant(self):
        registry = expected_red.Registry.load()
        gate = expected_red.Gate(SCOPE, registry, out=print)
        files = sorted((ROOT / "tests" / "kyoushvi").glob("*.py"))
        violations = constant_lint.scan_files(files)
        seen = set()
        for violation in violations:
            if violation.name in seen:
                continue
            seen.add(violation.name)
            gate.check(violation.name, False, "%s:%d" % (Path(violation.path).name, violation.line))
        for entry in registry.for_scope(SCOPE):
            if entry.check.startswith("lint ") and entry not in gate.used:
                gate.check(entry.check, True, "no assertion like this is left")
        red = gate.red()
        self.assertEqual(red, [], "new assertions built from MAX_*/PRESETS constants, or registry entries to remove "
                                  "(see the FAIL/XPASS lines above)")
        self.assertGreater(len(files), 20)


# ---------------------------------------------------------------- the registry
class RegistryTest(unittest.TestCase):
    def test_every_entry_names_a_real_finding_and_test_file(self):
        registry = expected_red.Registry.load()
        known = expected_red.finding_ids()
        tests = {path.name for path in (ROOT / "tests" / "kyoushvi").glob("*.py")}
        for entry in registry.entries:
            with self.subTest(entry=entry.check):
                self.assertIn(entry.finding, known)
                self.assertIn(entry.scope, tests)
                self.assertGreater(len(entry.why), 10)
        self.assertEqual(len({(e.scope, e.check) for e in registry.entries}), len(registry.entries),
                         "two entries with the same scope and check")

    def test_verdicts_and_lines(self):
        entry = expected_red.Entry("MOTION-01", "x_blender.py", "walk@* keeps sliders", "Walk clears by prefix")
        registry = expected_red.Registry([entry])
        lines = []
        gate = expected_red.Gate("x_blender.py", registry, out=lines.append)
        gate.check("walk@30 keeps sliders", False, "3 curves changed")
        gate.check("idle@30 keeps sliders", True)
        self.assertEqual(lines[0], "XFAIL walk@30 keeps sliders [MOTION-01] - 3 curves changed")
        self.assertEqual(lines[1], "PASS idle@30 keeps sliders")
        self.assertEqual(gate.finish()["xfail"], 1)
        gate.check("walk@60 keeps sliders", True)
        self.assertTrue(lines[-1].startswith("XPASS walk@60 keeps sliders [MOTION-01] - passes now: remove"))
        with self.assertRaises(SystemExit):
            gate.finish()
        other = expected_red.Gate("y_blender.py", registry, out=lines.append)
        other.check("walk@30 keeps sliders", False)
        self.assertTrue(lines[-1].startswith("FAIL walk@30"), "an entry covers its own test file only")

    def test_a_broken_registry_is_an_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "r.json"
            path.write_text('{"schema": 1, "entries": [{"finding": "MOTION-01", "scope": "a.py"}]}', encoding="utf-8")
            with self.assertRaises(expected_red.RegistryError):
                expected_red.Registry.load(path)
            path.write_text('{"schema": 1, "entries": [{"finding": "walk", "scope": "a.py", "check": "x", '
                            '"why": "because of reasons"}]}', encoding="utf-8")
            with self.assertRaises(expected_red.RegistryError):
                expected_red.Registry.load(path)


if __name__ == "__main__":
    unittest.main()
