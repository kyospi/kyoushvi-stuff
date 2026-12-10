# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Review fixes in keyops (spec docs/kyoushvi/specs/FIX.md), without Blender.

    python -m unittest tests/kyoushvi/fix_keyops_test.py

A  one feature writing over (or cleared off) another feature's dense keys is linear per curve, not O(n^2): the
   time per curve stays bounded and does not grow with the square of the frames (review: 17.6 s for 12 x 900)
B  mend_buried: a user key a later write covered is edited or moved where it lies, and comes back that way when
   the covering feature is cleared (Undo Magic after Make Walk)
C  the ledger round-trips through its compact form; files written with the older form still load
"""
import importlib.util
import json
import random
import time
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "setup_wizard" / "kyoushvi" / "keyops.py"
spec = importlib.util.spec_from_file_location("keyops_fix_under_test", SOURCE)
keyops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(keyops)

ATTRS = {"interpolation": 2, "handle_type": 4}


def user_record(frame, value):
    return (float(frame), float(value), frame - 0.4, value + 0.1, frame + 0.4, value - 0.1,
            1.0, 0.5, 2.0, 1, 0, 0, 2, 3, False, True, False)


class World:
    """Curves in memory, the ledger through JSON after every session (as on an action)."""

    def __init__(self, curves=None):
        self.curves = curves or {}
        self.saved = json.dumps(keyops.Ledger().dump())

    def run(self, action):
        ledger = keyops.Ledger.load(json.loads(self.saved))

        def open_io(key, for_write):
            curve = self.curves.get(key)
            if curve is None or not curve.exists:
                if not for_write:
                    return None
                curve = self.curves.setdefault(key, keyops.MemoryCurve(exists=False))
            return curve

        session = keyops._Session(ledger, open_io)
        action(session)
        self.saved = json.dumps(session.ledger.dump())
        return session

    def write(self, key, feature, frames, values, displace=None):
        return self.run(lambda s: s.write(key, feature, list(frames), list(values), ATTRS, displace))

    def clear(self, feature):
        return self.run(lambda s: s.clear(feature))

    def keys(self, key):
        curve = self.curves.get(key)
        return {} if curve is None or not curve.exists else dict(curve.keys)


def curve_key(index):
    return ('pose.bones["hair_%02d"].rotation_quaternion' % (index // 4), index % 4)


class LinearCostTests(unittest.TestCase):
    def timed_cover(self, frames, curves):
        """Seconds per curve for: A writes `frames` keys, B writes over all of them (displace), A is cleared while
        buried, B is cleared (A's keys come back), then A is cleared."""
        world = World()
        span = list(range(1, frames + 1))
        for index in range(curves):
            world.write(curve_key(index), "spring", span, [0.1] * frames, displace=(1, frames))
        started = time.perf_counter()
        for index in range(curves):
            world.write(curve_key(index), "magic.hair", span, [0.2] * frames, displace=(1, frames))
        world.clear("spring")      # buried: only re-links the stacks
        world.write(curve_key(0), "spring", span, [0.3] * frames, displace=(1, frames))   # the re-bake on top
        world.clear("magic.hair")
        world.clear("spring")
        elapsed = time.perf_counter() - started
        for index in range(curves):
            self.assertEqual(world.keys(curve_key(index)), {}, "every key goes, every curve a feature made")
        return elapsed / curves

    def test_covering_900_dense_keys_is_bounded_per_curve(self):
        per_curve = self.timed_cover(900, 12)
        self.assertLess(per_curve, 0.05 * 3, "%.3f s per curve for 900 frames (four passes)" % per_curve)

    def test_cost_grows_linearly_with_the_frames(self):
        short = self.timed_cover(450, 6)
        long = self.timed_cover(3600, 6)
        # O(n^2) would make 8x the frames cost 64x; linear about 8x. Allow 20x for noise.
        self.assertLess(long, max(short, 1e-4) * 20, "450: %.4f s, 3600: %.4f s per curve" % (short, long))

    def test_preview_style_memory_match_is_linear(self):
        frames = [float(f) for f in range(1, 7201)]
        curve = keyops.MemoryCurve([(f,) for f in frames], exists=True)
        curve.frames()
        started = time.perf_counter()
        indices, positions = curve.match(frames)
        elapsed = time.perf_counter() - started
        self.assertEqual(len(positions), len(frames))
        self.assertLess(elapsed, 0.2, "%.3f s to match 7200 keys" % elapsed)

    def test_two_bakes_side_by_side_stay_one_run(self):
        joined = keyops.FrameSet.of(range(1, 101)).union(range(101, 201))
        self.assertEqual(joined.runs, [[1.0, 200.0, 1.0]])
        self.assertEqual(keyops.FrameSet.of([5]).union([7, 9, 11]).runs, [[5.0, 11.0, 2.0]])
        self.assertEqual(keyops.FrameSet.of(range(1, 11)).union([20]).frames(),
                         [float(f) for f in range(1, 11)] + [20.0])

    def test_one_frame_changes_match_a_full_rebuild(self):
        rng = random.Random(9)
        for _trial in range(200):
            base = sorted(rng.sample(range(0, 300), rng.randint(0, 80)))
            owner = keyops._Owner(keyops.FrameSet.of(base))
            truth = set(float(f) for f in base)
            for _step in range(rng.randint(1, 60)):
                frame = float(rng.randint(-5, 305))
                if rng.random() < 0.5:
                    owner.add_frame(frame)
                    truth.add(frame)
                else:
                    owner.drop_frame(frame)
                    truth.discard(frame)
                probe = float(rng.randint(-5, 305))
                self.assertEqual(owner.has(probe), probe in truth)
            self.assertEqual(owner.frames.frames(), sorted(truth))


class MendTests(unittest.TestCase):
    KEY = ('pose.bones["forearm_fk.L"].rotation_quaternion', 1)

    def shifted_then_walked(self, walk_window):
        """Keys at 10/20/30, moved +2 (as Magic's overlap does), then a walk covers walk_window."""
        world = World({self.KEY: keyops.MemoryCurve([user_record(f + 2, v) for f, v in
                                                    ((10, 1.0), (20, 2.0), (30, 3.0))])})
        lo, hi = walk_window
        world.write(self.KEY, "walk", range(lo, hi + 1), [0.5] * (hi - lo + 1), displace=(lo, hi))
        return world

    @staticmethod
    def back_by(shift):
        def change(frame, record):
            row = list(record)
            for spot in (0, 2, 4):
                row[spot] -= shift
            return frame - shift, tuple(row)
        return change

    def mend(self, world, frames, change):
        out = []
        world.run(lambda s: s._run(self.KEY, [lambda plan: out.append(plan.mend(frames, change))], for_write=False))
        changed, missing = out[0]
        return len(changed), len(missing)

    def test_a_buried_key_moved_back_returns_unshifted_when_the_walk_is_cleared(self):
        world = self.shifted_then_walked((5, 40))
        changed, missing = self.mend(world, [12.0, 22.0, 32.0], self.back_by(2.0))
        self.assertEqual((changed, missing), (3, 0))
        world.clear("walk")
        expected = {}
        for frame, value in ((10, 1.0), (20, 2.0), (30, 3.0)):
            row = list(user_record(frame + 2, value))
            for spot in (0, 2, 4):
                row[spot] -= 2.0
            expected[float(frame)] = tuple(row)
        self.assertEqual(world.keys(self.KEY), expected)

    def test_a_key_moved_out_of_the_walk_shows_at_once(self):
        world = self.shifted_then_walked((11, 40))    # the key at 12 moves to 10, outside the walk
        changed, _missing = self.mend(world, [12.0], self.back_by(2.0))
        self.assertEqual(changed, 1)
        self.assertIn(10.0, world.keys(self.KEY))
        self.assertEqual(world.keys(self.KEY)[10.0][1], 1.0)
        world.clear("walk")
        self.assertEqual(sorted(world.keys(self.KEY)), [10.0, 22.0, 32.0])

    def test_a_user_key_in_the_way_keeps_the_buried_key_where_it_was(self):
        world = self.shifted_then_walked((5, 40))
        world.curves[self.KEY].keys[45.0] = user_record(45, 9.0)
        changed, _missing = self.mend(world, [32.0], lambda frame, record: (45.0, record))
        self.assertEqual(changed, 0)
        world.clear("walk")
        self.assertEqual(sorted(world.keys(self.KEY)), [12.0, 22.0, 32.0, 45.0])

    def test_keys_that_are_not_buried_are_counted_as_not_found(self):
        world = self.shifted_then_walked((5, 15))
        changed, missing = self.mend(world, [12.0, 22.0], self.back_by(2.0))
        self.assertEqual((changed, missing), (1, 1))    # 22 is on the curve, not under the walk


class CompactLedgerTests(unittest.TestCase):
    def test_a_big_ledger_round_trips_and_is_smaller(self):
        rng = random.Random(4)
        ledger = keyops.Ledger()
        for index in range(20):
            owner = ledger.ensure(curve_key(index), "magic.hair")
            owner.frames = keyops.FrameSet.of(range(1, 301))
            for frame in range(1, 301):
                record = (float(frame), rng.uniform(-1, 1), frame - 0.3, 0.1, frame + 0.3, -0.1,
                          keyops.KEY_BACK, keyops.KEY_AMPLITUDE, keyops.KEY_PERIOD, 2, 4, 4, 0, 0, True, True, True)
                owner.put(frame, ("spring" if frame % 2 else keyops.USER, record if frame % 7 else None))
        dumped = ledger.dump()
        text = json.dumps(dumped, separators=(",", ":"))
        back = keyops.Ledger.load(json.loads(text))
        self.assertEqual(back.dump(), dumped)
        for key, owners in ledger.curves.items():
            for name, owner in owners.items():
                self.assertEqual(back.get(key, name).displaced, owner.displaced)
                self.assertEqual(back.get(key, name).frames, owner.frames)
        legacy = keyops._legacy_dump(ledger)
        self.assertEqual(keyops.Ledger.load(legacy).dump(), dumped, "the older form still loads")
        old_size = len(json.dumps(legacy, separators=(",", ":")))
        self.assertLess(len(text), old_size / 2, "%d bytes against %d" % (len(text), old_size))


if __name__ == "__main__":
    unittest.main()
