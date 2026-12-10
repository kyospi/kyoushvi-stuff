# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""S1-02: the key ledger never loses a key it did not write, without Blender.

Spec: docs/kyoushvi/specs/S1-02.md. keyops.py is loaded on its own (it imports bpy and numpy only inside the
Blender functions), and its ownership engine runs against MemoryCurve, the in-memory stand-in for an F-curve.
The heart of the file is a randomized check of the promise Clear makes: clearing feature X leaves the curve
exactly as if X had never written, and clearing every feature gives back the user's own keys.

    python -m unittest tests/kyoushvi/s1_02_keyops_test.py
"""
import importlib.util
import json
import random
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi" / "keyops.py"
spec = importlib.util.spec_from_file_location("keyops_under_test", SOURCE)
keyops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(keyops)

ATTRS = {"interpolation": 2, "handle_type": 4}
KEY = ('pose.bones["torso"].location', 2)


def user_record(frame, value):
    """A key the user made by hand, with settings no feature writes (so a wrong restore shows)."""
    return (float(frame), float(value), frame - 0.4, value + 0.1, frame + 0.4, value - 0.1,
            1.0, 0.5, 2.0, 1, 0, 0, 2, 3, False, True, False)


class World:
    """Curves in memory plus a ledger that goes through JSON after every operation, as on an action."""

    def __init__(self, curves=None):
        self.curves = curves or {}
        self.saved = json.dumps(keyops.Ledger().dump())

    def session(self):
        ledger = keyops.Ledger.load(json.loads(self.saved))

        def open_io(key, for_write):
            curve = self.curves.get(key)
            if curve is None or not curve.exists:
                if not for_write:
                    return None
                curve = self.curves.setdefault(key, keyops.MemoryCurve(exists=False))
            return curve

        return keyops._Session(ledger, open_io)

    def run(self, action):
        session = self.session()
        action(session)
        self.saved = json.dumps(session.ledger.dump())
        return session

    def write(self, feature, frames, values, key=KEY, displace=None):
        return self.run(lambda s: s.write(key, feature, list(frames), list(values), ATTRS, displace))

    def clear(self, feature, lo=None, hi=None):
        return self.run(lambda s: s.clear(feature, lo, hi))

    def keys(self, key=KEY):
        curve = self.curves.get(key)
        return {} if curve is None or not curve.exists else dict(curve.keys)

    def ledger(self):
        return keyops.Ledger.load(json.loads(self.saved))


def with_user_keys(frames_values, key=KEY):
    return World({key: keyops.MemoryCurve([user_record(f, v) for f, v in frames_values])})


class PathTests(unittest.TestCase):
    def test_escape_matches_blender_rules(self):
        # bpy.utils.escape_identifier('a"b\\c\td') gives a\"b\\c\td in Blender 5.2
        self.assertEqual(keyops.escape_identifier('a"b\\c\td'), 'a\\"b\\\\c\\td')
        for name in ('hand.L', 'odd "quoted" bone', 'back\\slash', 'tab\tand\nnewline', '胸上2.L'):
            self.assertEqual(keyops.unescape_identifier(keyops.escape_identifier(name)), name)

    def test_bone_transform_matcher_takes_only_that_bones_transforms(self):
        match = keyops.transform_matcher(["hand.L", "head"])
        self.assertTrue(match('pose.bones["hand.L"].rotation_quaternion'))
        self.assertTrue(match('pose.bones["head"].location'))
        for other in ('pose.bones["hand.L.001"].rotation_quaternion',  # a different bone that starts the same
                      'pose.bones["head"]["kyf_smile"]',                # face slider on the head bone
                      'pose.bones["hand.L"]["kyh_fist"]',               # hand slider
                      'pose.bones["hand.L"]["IK_FK"]',
                      'pose.bones["head"].constraints["Track"].influence',
                      'pose.bones["head"].bbone_curveinx',
                      'location', '["kyf_blink"]'):
            self.assertFalse(match(other), other)

    def test_matcher_handles_quotes_in_bone_names(self):
        name = 'strap "left"'
        path = keyops.transform_path(name, "location")
        self.assertEqual(path, 'pose.bones["strap \\"left\\""].location')
        self.assertTrue(keyops.transform_matcher([name])(path))
        self.assertEqual(keyops.split_bone_path(path), (name, ".location"))
        self.assertTrue(keyops.is_transform_path(path, bone=name))
        self.assertFalse(keyops.is_transform_path('pose.bones["strap \\"left\\""]["kyf_x"]'))

    def test_matcher_refuses_a_non_transform_channel(self):
        with self.assertRaises(ValueError):
            keyops.transform_matcher(["head"], props=("bbone_curveinx",))


class FrameSetTests(unittest.TestCase):
    def test_a_long_bake_is_one_run_and_round_trips(self):
        frames = list(range(1, 1801))
        runs = keyops.encode_runs(frames)
        self.assertEqual(len(runs), 1)
        self.assertEqual(keyops.decode_runs(runs), [float(f) for f in frames])

    def test_random_sets_round_trip_and_split_like_brute_force(self):
        rng = random.Random(7)
        for _trial in range(300):
            frames = sorted({rng.choice([rng.randint(-20, 200), rng.randint(0, 400) * 0.5])
                             for _ in range(rng.randint(0, 60))})
            fs = keyops.FrameSet.of(frames)
            self.assertEqual(fs.frames(), [float(f) for f in frames])
            self.assertEqual(len(fs), len(frames))
            lo, hi = sorted((rng.uniform(-30, 210), rng.uniform(-30, 210)))
            inside, outside = fs.split(lo, hi)
            self.assertEqual(inside.frames(), [f for f in frames if lo - 0.01 <= f <= hi + 0.01])
            self.assertEqual(outside.frames(), [f for f in frames if not lo - 0.01 <= f <= hi + 0.01])
            extra = [rng.randint(-20, 200) for _ in range(rng.randint(0, 10))]
            self.assertEqual(fs.union(extra).frames(), sorted({float(f) for f in frames + extra}))
            drop = rng.sample(frames, min(len(frames), 5)) if frames else []
            self.assertEqual(fs.discard(drop).frames(), [f for f in frames if f not in drop])
            for probe in frames[:5]:
                self.assertIn(probe + 0.004, fs)  # Blender treats keys 0.01 apart as the same key
            if frames:
                self.assertNotIn(max(frames) + 0.6, fs)

    def test_one_sided_ranges(self):
        fs = keyops.FrameSet.of(range(10, 21))
        self.assertEqual(fs.within(None, 12), [10.0, 11.0, 12.0])
        self.assertEqual(fs.within(19, None), [19.0, 20.0])


class LedgerTests(unittest.TestCase):
    def test_clear_gives_back_the_users_keys_exactly(self):
        world = with_user_keys([(10, 1.0), (20, 2.0), (30, 3.0)])
        before = world.keys()
        world.write("walk", range(15, 26), [0.5] * 11)  # covers the user's key at 20
        self.assertEqual(len(world.keys()), 2 + 11)
        result = world.clear("walk")
        self.assertEqual(world.keys(), before)
        self.assertEqual(result.stats["restored"], 1)
        self.assertEqual(result.stats["removed"], 11)
        self.assertEqual(world.ledger().features(), [])

    def test_a_curve_the_feature_made_goes_away_on_clear(self):
        world = World()
        world.write("spring", range(1, 101), [0.0] * 100)
        self.assertTrue(world.curves[KEY].exists)
        session = world.clear("spring")
        self.assertFalse(world.curves[KEY].exists)
        self.assertEqual(session.stats["curves_removed"], 1)

    def test_a_curve_the_feature_made_goes_away_after_an_update_over_its_own_keys(self):
        # Make Spring, then Update Spring (displace over its own frames), then Clear: the curve the feature made
        # must still go (review fix: the clear step dropped the record that held "created").
        for second in (range(1, 101), range(1, 121), range(20, 81)):
            world = World()
            world.write("spring", range(1, 101), [0.0] * 100, displace=(1, 100))
            world.write("spring", second, [0.5] * len(second), displace=(second[0], second[-1]))
            self.assertTrue(world.ledger().get(KEY, "spring").created, list(second)[:2])
            session = world.clear("spring")
            self.assertFalse(world.curves[KEY].exists, "update over %r left an empty curve" % (second,))
            self.assertEqual(session.stats["curves_removed"], 1)

    def test_replace_then_write_keeps_the_curve_the_feature_made(self):
        # Writer(replace=True): the clear and the write are two passes over the curve in one session.
        world = with_user_keys([])
        world.curves[KEY] = keyops.MemoryCurve(exists=False)
        world.write("walk", range(1, 41), [0.1] * 40)
        world.curves[KEY].keys[500.0] = user_record(500, 2.0)   # the user keys the walk's curve far away

        def update(session):
            session.clear("walk")
            session.write(KEY, "walk", list(range(1, 31)), [0.2] * 30, ATTRS)

        world.run(update)
        world.curves[KEY].keys.pop(500.0)                       # ... and deletes that key again
        world.clear("walk")
        self.assertFalse(world.curves[KEY].exists)

    def test_a_curve_the_user_had_stays_when_empty(self):
        world = World({KEY: keyops.MemoryCurve(exists=True)})
        world.write("walk", [1, 2], [0.0, 1.0])
        world.clear("walk")
        self.assertTrue(world.curves[KEY].exists)
        self.assertEqual(world.keys(), {})

    def test_overlapping_features_clear_in_either_order(self):
        for order in (("walk", "idle"), ("idle", "walk")):
            world = with_user_keys([(5, 1.0), (12, 2.0), (40, 3.0)])
            original = world.keys()
            world.write("walk", range(1, 31), [0.1] * 30)
            after_walk = world.keys()
            world.write("idle", range(10, 51, 2), [0.2] * 21)
            world.clear(order[0])
            if order[0] == "idle":
                self.assertEqual(world.keys(), after_walk)
            world.clear(order[1])
            self.assertEqual(world.keys(), original, order)
            self.assertEqual(world.ledger().features(), [])

    def test_clear_inside_a_range_only(self):
        world = with_user_keys([(50, 9.0)])
        world.write("walk", range(1, 101), [0.3] * 100)
        world.clear("walk", 40, 60)
        keys = world.keys()
        self.assertEqual(keys[50.0], user_record(50, 9.0))
        self.assertEqual(sorted(k for k in keys if 40 <= k <= 60), [50.0])
        self.assertEqual(len(keys), 100 - 21 + 1)
        self.assertEqual([o for o in world.ledger().features()], ["walk"])
        world.clear("walk")
        self.assertEqual(world.keys(), {50.0: user_record(50, 9.0)})

    def test_displace_window_moves_keys_out_of_the_way_and_back(self):
        # A switch hold: keys at 49/50 and 120/121, and nothing else may sit between them.
        world = with_user_keys([(1, 0.0), (80, 0.3), (200, 0.0)])
        world.write("lipsync", [60, 61], [0.7, 0.8])
        original = world.keys()
        world.write("walk", [49, 50, 120, 121], [0.0, 1.0, 1.0, 0.0], displace=(49, 121))
        self.assertEqual(sorted(world.keys()), [1.0, 49.0, 50.0, 120.0, 121.0, 200.0])
        world.clear("walk")
        self.assertEqual(world.keys(), original)
        self.assertEqual(world.ledger().features(), ["lipsync"])  # lipsync owns its keys again
        world.clear("lipsync")
        self.assertEqual(sorted(world.keys()), [1.0, 80.0, 200.0])

    def test_a_key_the_user_deleted_is_not_taken_from_the_next_writer(self):
        world = World()
        world.write("walk", range(1, 11), [1.0] * 10)
        world.curves[KEY].keys.pop(5.0)  # the user deletes walk's key at frame 5
        world.write("idle", [5], [2.0])  # idle writes on the now empty frame
        world.clear("walk")
        self.assertEqual(list(world.keys()), [5.0])
        self.assertEqual(world.keys()[5.0][1], 2.0)

    def test_claim_records_keys_written_by_older_code(self):
        world = with_user_keys([(1, 0.0), (2, 1.0), (3, 2.0)])
        world.run(lambda s: s.claim(KEY, "walk", [2.0, 3.0, 9.0]))
        self.assertEqual(len(world.ledger().get(KEY, "walk").frames), 2)  # frame 9 has no key
        world.clear("walk")
        self.assertEqual(list(world.keys()), [1.0])

    def test_unowned_writes_take_frames_from_features(self):
        world = World()
        world.write("walk", range(1, 6), [1.0] * 5)
        world.write(None, [3], [7.0])  # like keyframe_insert by older code
        world.clear("walk")
        self.assertEqual(list(world.keys()), [3.0])
        self.assertEqual(world.keys()[3.0][1], 7.0)

    def test_a_user_key_nudged_by_less_than_blenders_threshold_still_counts_as_that_frame(self):
        world = with_user_keys([(10.004, 1.0), (20.0, 2.0)])
        before = world.keys()
        world.write("walk", [10, 20], [0.5, 0.6])  # Blender would treat 10.004 as the same key as 10
        self.assertEqual(sorted(world.keys()), [10.0, 20.0])
        world.write("idle", [10, 11], [0.7, 0.8], displace=(9, 12))
        world.clear("walk")
        world.clear("idle")
        self.assertEqual(world.keys(), before)

    def test_records_are_found_within_the_threshold_in_large_ledgers(self):
        owner = keyops._Owner()
        for frame in range(5000):
            owner.put(frame + 0.004, ("", (frame,)))
        self.assertEqual(owner.beneath(1234.0), ("", (1234,)))      # 0.004 away: the same key for Blender
        self.assertEqual(owner.beneath(1234.013), ("", (1234,)))    # 0.009 away: still the same key
        self.assertIsNone(owner.beneath(1234.02))                   # 0.016 away: another frame
        self.assertIsNone(owner.beneath(1234.5))
        self.assertEqual(owner.pop_beneath(4999.0), ("", (4999,)))
        self.assertEqual(len(owner.displaced), 4999)

    def test_bad_samples_are_refused(self):
        for frames, values in (([1, 1], [0, 0]), ([2, 1], [0, 0]), ([1, 2], [0]), ([1, 2], [0, float("nan")])):
            with self.assertRaises(ValueError):
                World().write("walk", frames, values)


class RandomizedPromiseTests(unittest.TestCase):
    """Clearing X == X never wrote; clearing everything == the user's keys. Random histories with overlapping
    writes, displace windows (holds), partial clears and every clear order."""

    FEATURES = ("walk", "idle", "magic")

    def history(self, rng):
        ops = []
        for _ in range(rng.randint(1, 9)):
            feature = rng.choice(self.FEATURES)
            start = rng.randint(0, 40)
            step = rng.choice([1, 1, 2, 3])
            frames = list(range(start, start + step * rng.randint(1, 15), step))
            values = [round(rng.uniform(-1, 1), 3) for _ in frames]
            displace = None
            if rng.random() < 0.2:
                displace = (frames[0], frames[-1])
            ops.append((feature, frames, values, displace))
        return ops

    def play(self, user, ops, skip=None):
        world = with_user_keys(user)
        for feature, frames, values, displace in ops:
            if feature != skip:
                world.write(feature, frames, values, displace=displace)
        return world

    def test_clear_one_feature_equals_never_writing_it(self):
        rng = random.Random(2026)
        for trial in range(400):
            user = [(f, round(rng.uniform(-2, 2), 2)) for f in sorted(rng.sample(range(0, 60), rng.randint(0, 12)))]
            ops = self.history(rng)
            for feature in self.FEATURES:
                world = self.play(user, ops)
                world.clear(feature)
                self.assertEqual(world.keys(), self.play(user, ops, skip=feature).keys(),
                                 "trial %d, clear %s" % (trial, feature))

    def test_clearing_everything_in_any_order_returns_the_users_keys(self):
        rng = random.Random(11)
        for trial in range(400):
            user = [(f, round(rng.uniform(-2, 2), 2)) for f in sorted(rng.sample(range(0, 60), rng.randint(0, 12)))]
            ops = self.history(rng)
            world = self.play(user, ops)
            order = list(self.FEATURES)
            rng.shuffle(order)
            for feature in order:
                world.clear(feature)
            self.assertEqual(world.keys(), with_user_keys(user).keys(), "trial %d order %s" % (trial, order))
            self.assertEqual(world.ledger().features(), [], "trial %d" % trial)

    def test_partial_clears_then_full_clears_return_the_users_keys(self):
        rng = random.Random(5)
        for trial in range(300):
            user = [(f, 1.0 + f) for f in sorted(rng.sample(range(0, 60), rng.randint(0, 10)))]
            world = self.play(user, self.history(rng))
            for _ in range(rng.randint(1, 4)):
                lo = rng.randint(-5, 50)
                world.clear(rng.choice(self.FEATURES), lo, lo + rng.randint(0, 20))
            for feature in self.FEATURES:
                world.clear(feature)
            self.assertEqual(world.keys(), with_user_keys(user).keys(), "trial %d" % trial)


if __name__ == "__main__":
    unittest.main()
