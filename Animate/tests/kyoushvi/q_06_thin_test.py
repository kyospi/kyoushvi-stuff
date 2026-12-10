# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-06 key thinning without Blender: the sign of zero in the ledger, the Bezier model, the error of each kind of
channel, the curvature margin, which keys may go, and the search itself against a stand-in for Blender's handles.

    python -m unittest tests/kyoushvi/q_06_thin_test.py

Spec: docs/kyoushvi/specs/Q-06.md. keyops.py is loaded on its own (bpy and numpy only inside the functions that
need them). The thinning math needs numpy: a Python without it runs this file again with Blender's own Python
(BLENDER_PYTHON, else the Blender 5.2 install), so every test always runs. Thresholds are the ROADMAP / AUDIT
numbers (0.3 degrees, 0.5 mm), never keyops' own constants.
"""
import importlib.util
import json
import math
import os
import random
import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "setup_wizard" / "kyoushvi" / "keyops.py"
BLENDER_PYTHON = os.environ.get(
    "BLENDER_PYTHON", r"C:\Program Files\Blender Foundation\Blender 5.2\5.2\python\bin\python.exe")
TOL_DEG = 0.3        # ROADMAP-10 Q-06, PERF-12
TOL_MM = 0.5         # ROADMAP-10 Q-06


def _load(name="keyops_q06"):
    spec = importlib.util.spec_from_file_location(name, SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


keyops = _load()

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    np = None
    HAVE_NUMPY = False

KEY = ('pose.bones["hair"].rotation_quaternion', 2)
ATTRS = {"interpolation": 2, "handle_type": 4}


def _bits(record):
    """Every field of a key record as bytes: -0.0 and 0.0 differ here, as in keyops.fingerprint."""
    return b"".join(struct.pack("<d", float(value)) for value in record)


class World:
    """MemoryCurves plus a ledger that goes through JSON after every operation, as on an action."""

    def __init__(self, curves):
        self.curves = curves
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


class SignOfZero(unittest.TestCase):
    """fix(keyops): a packed ledger column of 0.0 and -0.0 comes back with each sign."""

    def test_column_of_both_zeros_keeps_each_sign(self):
        for values in ([0.0, -0.0, 0.0], [-0.0, 0.0], [-0.0, -0.0, 0.0, -0.0]):
            packed = json.loads(json.dumps(keyops._pack_column(values, "f")))
            back = keyops._unpack_column(packed, len(values), "f")
            self.assertEqual([math.copysign(1.0, v) for v in back], [math.copysign(1.0, v) for v in values])

    def test_one_sign_still_packs_to_one_value(self):
        self.assertEqual(json.dumps(keyops._pack_column([-0.0, -0.0], "f")), "-0.0")
        self.assertEqual(keyops._pack_column([0.0, 0.0], "f"), 0.0)
        self.assertEqual(keyops._pack_column([3, 3], "i"), 3)

    def test_keys_written_over_and_cleared_come_back_bit_for_bit(self):
        # user keys whose handle values and value hold 0.0 and -0.0 (as rotation_quaternion[2] of a hair bone did)
        records = []
        for number, frame in enumerate(range(1, 11)):
            zero = -0.0 if number % 3 else 0.0
            records.append((float(frame), zero, frame - 0.33, zero, frame + 0.33, -zero, 1.70158, 0.8, 4.1,
                            2, 4, 4, 0, 0, True, True, True))
        world = World({KEY: keyops.MemoryCurve(records)})
        before = {q: _bits(record) for q, record in world.curves[KEY].keys.items()}
        world.run(lambda s: s.write(KEY, "probe", [3.0, 4.0, 5.0, 6.0], [0.1, 0.2, 0.3, 0.4], ATTRS,
                                    displace=(2.0, 8.0)))
        self.assertNotEqual(set(world.curves[KEY].keys), set())
        world.run(lambda s: s.clear("probe"))
        after = {q: _bits(record) for q, record in world.curves[KEY].keys.items()}
        self.assertEqual(after, before)

    def test_frame_shortcut_keeps_a_negative_zero_frame(self):
        record = (-0.0, 0.5, -0.33, 0.5, 0.33, 0.5, 1.70158, 0.8, 4.1, 2, 4, 4, 0, 0, True, True, True)
        packed = json.loads(json.dumps(keyops._pack_displaced([(keyops._q(-0.0), (keyops.USER, record))])))
        (_q, (_who, back)), = keyops._unpack_displaced(packed)
        self.assertEqual(_bits(back), _bits(record))


class Kinds(unittest.TestCase):
    def test_data_paths(self):
        cases = {'pose.bones["a"].rotation_quaternion': ("quaternion", 4), "rotation_euler": ("euler", 3),
                 'pose.bones["a"].rotation_axis_angle': ("axis_angle", 4), "delta_location": ("location", 0),
                 'pose.bones["a"].location': ("location", 0), "scale": ("scale", 0),
                 'pose.bones["head"]["kyf_smile"]': ("value", 0), 'key_blocks["Smile"].value': ("value", 0),
                 '["my_location"]': ("value", 0)}
        for path, expected in cases.items():
            self.assertEqual(keyops._thin_kind(path), expected, path)

    def test_tolerances(self):
        self.assertAlmostEqual(keyops._thin_tolerance("quaternion", 0.3, 0.5, None, None), math.radians(0.3))
        self.assertAlmostEqual(keyops._thin_tolerance("location", 0.3, 0.5, None, None), 0.0005)
        self.assertIsNone(keyops._thin_tolerance("scale", 0.3, 0.5, None, None))
        self.assertIsNone(keyops._thin_tolerance("value", 0.3, 0.5, 0.001, None))
        self.assertEqual(keyops._thin_tolerance("value", 0.3, 0.5, None, 0.01), 0.01)
        with self.assertRaises(ValueError):
            keyops._thin_tolerance("euler", -1.0, 0.5, None, None)

    def test_incomplete_rotation_groups_are_left_alone(self):
        self.assertIsNone(keyops._complete(4, [0, 1, 2, 3]))
        self.assertEqual(keyops._complete(4, [0, 1, 2]), "incomplete rotation")
        self.assertEqual(keyops._complete(3, [0, 1]), "incomplete rotation")
        self.assertIsNone(keyops._complete(0, [2]))

    def test_import_and_call_without_numpy(self):
        saved = sys.modules.get("numpy", "absent")
        sys.modules["numpy"] = None
        try:
            module = _load("keyops_no_numpy")
            self.assertTrue(hasattr(module, "thin_owned"))
            with self.assertRaises(module.KeyOpsError):
                module.thin_owned(object(), "spring")
            with self.assertRaises(ValueError):
                module.thin_owned(object(), "")
        finally:
            if saved == "absent":
                del sys.modules["numpy"]
            else:
                sys.modules["numpy"] = saved


# ---------------------------------------------------------------- numpy: the model and the errors

def _cubic_point(p0, p1, p2, p3, t):
    u = 1.0 - t
    return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3


def _hand_bezier(x0, y0, x1, y1, x2, y2, x3, y3, x):
    """One segment by hand: correct_bezpart as Blender writes it, then bisection on x(t)."""
    span = x3 - x0
    if abs(x0 - x1) > span:
        fac = span / abs(x0 - x1)
        x1, y1 = x0 - fac * (x0 - x1), y0 - fac * (y0 - y1)
    if abs(x3 - x2) > span:
        fac = span / abs(x3 - x2)
        x2, y2 = x3 - fac * (x3 - x2), y3 - fac * (y3 - y2)
    low, high = 0.0, 1.0
    for _ in range(200):
        mid = 0.5 * (low + high)
        if _cubic_point(x0, x1, x2, x3, mid) < x:
            low = mid
        else:
            high = mid
    return _cubic_point(y0, y1, y2, y3, 0.5 * (low + high))


def _table(frames, values, left, right, ipo=2, left_type=4, right_type=4, kind=0):
    count = len(frames)

    def column(value, dtype):
        return np.full((count, 1), value, dtype=dtype)

    co = np.stack([frames, values], axis=1).astype(np.float32)
    return {"co": co, "handle_left": np.asarray(left, dtype=np.float32),
            "handle_right": np.asarray(right, dtype=np.float32), "back": column(1.70158, np.float32),
            "amplitude": column(0.8, np.float32), "period": column(4.1, np.float32),
            "interpolation": np.asarray(ipo if np.ndim(ipo) else [ipo] * count, dtype=np.int32).reshape(-1, 1),
            "handle_left_type": np.asarray(left_type if np.ndim(left_type) else [left_type] * count,
                                           dtype=np.int32).reshape(-1, 1),
            "handle_right_type": np.asarray(right_type if np.ndim(right_type) else [right_type] * count,
                                            dtype=np.int32).reshape(-1, 1),
            "easing": column(0, np.int32), "type": np.asarray(kind if np.ndim(kind) else [kind] * count,
                                                                 dtype=np.int32).reshape(-1, 1),
            "select_control_point": column(True, np.bool_), "select_left_handle": column(True, np.bool_),
            "select_right_handle": column(True, np.bool_)}


def local_handles(x, y):
    """A stand-in for Blender's automatic clamped handles with smoothing NONE: slope from the two neighbours, flat
    at extremes and at the ends, handles a third of the way to each neighbour."""
    count = len(x)
    left = np.empty((count, 2), dtype=np.float64)
    right = np.empty((count, 2), dtype=np.float64)
    for i in range(count):
        if i == 0 or i == count - 1 or (y[i] - y[i - 1]) * (y[i + 1] - y[i]) <= 0.0:
            slope = 0.0
        else:
            slope = (y[i + 1] - y[i - 1]) / (x[i + 1] - x[i - 1])
        back = (x[i] - x[i - 1]) / 3.0 if i else 1.0 / 3.0
        ahead = (x[i + 1] - x[i]) / 3.0 if i < count - 1 else 1.0 / 3.0
        left[i] = (x[i] - back, y[i] - slope * back)
        right[i] = (x[i] + ahead, y[i] + slope * ahead)
    return left.astype(np.float32), right.astype(np.float32)


def _rot_matrix(axis, angle):
    c, s = math.cos(angle), math.sin(angle)
    if axis == "X":
        return [[1, 0, 0], [0, c, -s], [0, s, c]]
    if axis == "Y":
        return [[c, 0, s], [0, 1, 0], [-s, 0, c]]
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _euler_matrix(angles, order):
    """Blender's Euler: the first axis of `order` turns first (matrix = last @ ... @ first)."""
    matrix = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    for axis in order:
        matrix = _matmul(_rot_matrix(axis, angles["XYZ".index(axis)]), matrix)
    return matrix


def _matrix_angle(a, b):
    relative = _matmul([list(row) for row in zip(*a)], b)
    trace = relative[0][0] + relative[1][1] + relative[2][2]
    return math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0)))


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Model(unittest.TestCase):
    def test_segment_with_handles_a_third_of_the_way(self):
        kx = np.array([10.0, 11.0]),
        kx = np.array([10.0, 11.0])
        ky = np.array([0.2, 0.5])
        left = np.array([[9.6667, 0.1], [10.6667, 0.45]], dtype=np.float32)
        right = np.array([[10.3333, 0.3], [11.3333, 0.55]], dtype=np.float32)
        xs = np.array([10.0, 10.125, 10.5, 10.875, 11.0])
        got = keyops._bezier_at(np, kx, ky, left, right, xs)
        for x, value in zip(xs, got):
            hand = _hand_bezier(10.0, 0.2, float(right[0, 0]), float(right[0, 1]), float(left[1, 0]),
                                float(left[1, 1]), 11.0, 0.5, x)
            self.assertAlmostEqual(value, hand, places=9)

    def test_unequal_and_overlong_handles(self):
        kx = np.array([0.0, 4.0])
        ky = np.array([1.0, -1.0])
        # one handle at a time past the other key (both at once makes x(t) flat at t = 0.5: a triple root no
        # float solver pins down, Blender's own included)
        for right0, left1 in (((0.4, 1.8), (3.0, -0.2)), ((6.0, 2.5), (3.0, -0.2)), ((0.4, 1.8), (-3.0, 0.5)),
                              ((1.5, 1.0), (3.9, -1.0))):
            left = np.array([[-1.0, 1.0], left1], dtype=np.float32)
            right = np.array([right0, [5.0, -1.0]], dtype=np.float32)
            for x in (0.3, 1.0, 2.0, 3.3, 3.99):
                got = keyops._bezier_at(np, kx, ky, left, right, np.array([x]))[0]
                hand = _hand_bezier(0.0, 1.0, float(right[0, 0]), float(right[0, 1]), float(left[1, 0]),
                                    float(left[1, 1]), 4.0, -1.0, x)
                self.assertAlmostEqual(got, hand, places=8, msg=(right0, left1, x))

    def test_flat_segment(self):
        kx, ky = np.array([0.0, 1.0]), np.array([0.25, 0.25])
        flat = np.array([[-0.3, 0.25], [0.7, 0.25]], dtype=np.float32)
        self.assertEqual(list(keyops._bezier_at(np, kx, ky, flat, flat + [[0.6, 0.0], [0.6, 0.0]],
                                                np.array([0.5]))), [0.25])

    def test_curve_with_constant_linear_and_extrapolation(self):
        frames = np.array([1.0, 2.0, 3.0, 4.0])
        values = np.array([0.0, 1.0, 3.0, 2.0])
        left = [[0.5, -0.4], [1.6, 0.6], [2.6, 3.0], [3.6, 2.2]]
        right = [[1.5, 0.4], [2.4, 1.4], [3.4, 3.0], [4.5, 1.6]]
        table = _table(frames, values, left, right, ipo=[2, 1, 0, 2])
        xs = np.array([0.0, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0])
        constant = keyops._curve_at(np, table, xs, "CONSTANT")
        self.assertEqual(float(constant[0]), 0.0)
        self.assertEqual(float(constant[-1]), 2.0)
        self.assertAlmostEqual(float(constant[4]), 2.0)        # LINEAR from 1 to 3
        self.assertEqual(float(constant[6]), 3.0)              # CONSTANT hold
        hand = _hand_bezier(1.0, 0.0, 1.5, 0.4, 1.6, 0.6, 2.0, 1.0, 1.5)
        self.assertAlmostEqual(float(constant[2]), hand, places=6)
        linear = keyops._curve_at(np, table, xs, "LINEAR")
        self.assertAlmostEqual(float(linear[0]), 0.0 - (0.0 - -0.4) / (1.0 - 0.5) * 1.0, places=6)  # first handle
        self.assertAlmostEqual(float(linear[-1]), 2.0 - (2.0 - 1.6) / (4.0 - 4.5) * (4.0 - 5.0), places=5)
        lin_end = _table(frames, values, left, right, ipo=[1, 1, 1, 1])
        self.assertAlmostEqual(float(keyops._curve_at(np, lin_end, np.array([6.0]), "LINEAR")[0]), 0.0, places=6)

    def test_easing_is_not_modelled(self):
        table = _table(np.array([1.0, 2.0]), np.array([0.0, 1.0]), [[0.6, 0], [1.6, 1]], [[1.4, 0], [2.4, 1]],
                       ipo=[6, 2])
        self.assertTrue(math.isnan(float(keyops._curve_at(np, table, np.array([1.5]))[0])))


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Errors(unittest.TestCase):
    def test_quaternion_sign_and_known_angle(self):
        q = np.array([[0.9], [0.1], [-0.3], [0.2]])
        self.assertAlmostEqual(float(keyops._quat_angle(np, q, -q)[0]), 0.0, places=12)
        angle = math.radians(0.3)
        turn = np.array([[math.cos(angle / 2)], [0.0], [0.0], [math.sin(angle / 2)]])
        identity = np.array([[2.0], [0.0], [0.0], [0.0]])      # not unit length: normalized like a pose
        self.assertAlmostEqual(float(keyops._quat_angle(np, identity, turn)[0]), angle, places=12)

    def test_euler_six_orders_against_matrices(self):
        rng = random.Random(6)
        for order in ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"):
            for _ in range(20):
                a = [rng.uniform(-3, 3) for _ in range(3)]
                b = [value + rng.uniform(-0.2, 0.2) for value in a]
                got = keyops._thin_error(np, "euler", np.array(a).reshape(3, 1), np.array(b).reshape(3, 1),
                                         order=order)[0]
                self.assertAlmostEqual(float(got), _matrix_angle(_euler_matrix(a, order), _euler_matrix(b, order)),
                                       places=7, msg=order)

    def test_axis_angle_zero_axis_is_no_rotation(self):
        ref = np.array([[1.0], [0.0], [0.0], [0.0]])           # 1 radian about a zero axis
        cand = np.array([[0.0], [0.0], [0.0], [1.0]])          # no rotation
        self.assertAlmostEqual(float(keyops._thin_error(np, "axis_angle", ref, cand)[0]), 0.0)
        ref = np.array([[0.5], [0.0], [0.0], [3.0]])
        cand = np.array([[0.6], [0.0], [0.0], [1.0]])          # same axis, any length
        self.assertAlmostEqual(float(keyops._thin_error(np, "axis_angle", ref, cand)[0]), 0.1, places=10)

    def test_location_in_world_units(self):
        ref = np.array([[0.0], [0.0], [0.0]])
        cand = np.array([[0.0003], [0.0004], [0.0]])
        self.assertAlmostEqual(float(keyops._thin_error(np, "location", ref, cand, scale=2.0)[0]), 0.001)

    def test_margin_catches_a_peak_between_grid_points(self):
        # an error shaped like a parabola whose peak lies halfway between two grid points
        grid = np.arange(0.0, 3.01, 0.25)
        peak = 1.125
        true = 1.0 - 4.0 * (grid - peak) ** 2
        inner = np.ones(len(grid), dtype=bool)
        inner[0] = inner[-1] = False
        hat = keyops._with_margin(np, true, inner)
        self.assertGreaterEqual(float(hat.max()), 1.0 - 1e-12)
        self.assertLess(float(true.max()), 1.0)


# ---------------------------------------------------------------- numpy: the search

def _dense(frames, curves, smooth="local", movable=None, kinds=None):
    """Tables of every-frame keys with handles from the stand-in."""
    tables = []
    for number, values in enumerate(curves):
        # handles from the keys as stored (float32), as Blender computes them
        left, right = local_handles(np.float32(frames).astype(np.float64), np.float32(values).astype(np.float64))
        kind = kinds[number] if kinds is not None else 0
        tables.append(_table(frames, values, left, right, kind=kind))
    return tables


def _oracle(tables):
    def handles(chosen):
        out = []
        for table, rows in zip(tables, chosen):
            x = table["co"][rows, 0].astype(np.float64)
            y = table["co"][rows, 1].astype(np.float64)
            out.append(local_handles(x, y))
        return out
    return handles


def _turn(count, seed):
    rng = np.random.default_rng(seed)
    t = np.linspace(0.0, 1.0, count)
    angle = 0.6 * np.sin(2 * math.pi * (1.3 * t + rng.uniform())) + 0.25 * np.sin(2 * math.pi * 4.1 * t)
    axis = np.array([0.3, 0.8, 0.5])
    axis /= np.linalg.norm(axis)
    return np.stack([np.cos(angle / 2), *(axis[:, None] * np.sin(angle / 2))])


@unittest.skipUnless(HAVE_NUMPY, "runs under Blender's Python (see WithBlenderPython)")
class Search(unittest.TestCase):
    def _search(self, tables, movable, kind="quaternion", tol=math.radians(TOL_DEG)):
        search = keyops._ThinSearch(np, kind, tables, movable, tol, _oracle(tables), [True] * len(tables))
        search.search()
        return search

    def _fine_error(self, tables, search, kind="quaternion"):
        """The error of the thinned curves every sixteenth of a frame, from the stand-in's handles (not the
        search's own grid)."""
        frames = tables[0]["co"][:, 0].astype(np.float64)
        xs = np.arange(frames[0], frames[-1] + 1e-9, 1.0 / 16.0)
        ref, cand = [], []
        for channel, table in enumerate(tables):
            x = table["co"][:, 0].astype(np.float64)
            y = table["co"][:, 1].astype(np.float64)
            ref.append(keyops._bezier_at(np, x, y, table["handle_left"], table["handle_right"], xs))
            rows = np.flatnonzero(np.isin(np.arange(len(x)), search.gone(channel), invert=True))
            left, right = local_handles(x[rows], y[rows])
            cand.append(keyops._bezier_at(np, x[rows], y[rows], left, right, xs))
        return float(keyops._thin_error(np, kind, np.array(ref), np.array(cand)).max())

    def test_dense_rotation_thins_within_the_bound(self):
        frames = np.arange(1.0, 301.0)
        rows = _turn(len(frames), 3)
        tables = _dense(frames, rows)
        movable = [np.ones(len(frames), dtype=bool)] * 4
        search = self._search(tables, movable)
        gone = len(search.gone(0))
        self.assertGreater(gone, 200)
        self.assertLess(self._fine_error(tables, search), math.radians(TOL_DEG))
        for channel in range(1, 4):        # the four channels lose the same frames
            self.assertEqual(search.gone(channel).tolist(), search.gone(0).tolist())

    def test_location_bound_in_millimetres(self):
        frames = np.arange(1.0, 241.0)
        t = frames / 30.0
        rows = np.stack([0.05 * np.sin(1.7 * t), 0.03 * np.cos(2.3 * t), 0.02 * np.sin(0.9 * t + 1.0)])
        tables = _dense(frames, rows)
        search = self._search(tables, [np.ones(len(frames), dtype=bool)] * 3, kind="location", tol=TOL_MM / 1000.0)
        self.assertGreater(len(search.gone(0)), 100)
        self.assertLess(self._fine_error(tables, search, "location"), TOL_MM / 1000.0)

    def test_keys_outside_runs_keep_their_handles_and_frames(self):
        frames = np.arange(1.0, 201.0)
        rows = _turn(len(frames), 5)
        kinds = [np.where((frames >= 90) & (frames <= 94), 2, 0)] * 4       # a BREAKDOWN stretch (type 2)
        tables = _dense(frames, rows, kinds=kinds)
        movable = [np.isin(table["type"][:, 0], (0, 5)) for table in tables]
        movable[2] = movable[2] & (frames != 150)          # one channel's key at 150 may not go
        search = self._search(tables, movable)
        gone = set(frames[search.gone(0)].tolist())
        self.assertFalse(gone & {90.0, 91.0, 92.0, 93.0, 94.0, 150.0})
        kept = [np.flatnonzero(~np.isin(np.arange(len(frames)), search.gone(c))) for c in range(4)]
        found = _oracle(tables)(kept)
        for channel, (left, right) in enumerate(found):
            rows_kept = kept[channel]
            for frame in (89.0, 90.0, 92.0, 94.0, 95.0, 149.0, 150.0, 151.0):
                if frame not in (89.0, 95.0, 149.0, 151.0):
                    spot = int(np.flatnonzero(frames[rows_kept] == frame)[0])
                    row = rows_kept[spot]
                    self.assertTrue((left[spot] == tables[channel]["handle_left"][row]).all(), (channel, frame))
                    self.assertTrue((right[spot] == tables[channel]["handle_right"][row]).all(), (channel, frame))
        self.assertLess(self._fine_error(tables, search), math.radians(TOL_DEG))

    def test_short_runs_and_gaps_stay(self):
        frames = np.array([1.0, 2.0, 4.0, 5.0, 6.0, 7.5, 8.5, 9.5, 12.0, 14.0, 16.0])
        y = np.linspace(0.0, 0.2, len(frames))
        tables = _dense(frames, [np.cos(y), np.sin(y), np.zeros_like(y), np.zeros_like(y)])
        search = self._search(tables, [np.ones(len(frames), dtype=bool)] * 4)
        # runs of at least 3 keys one frame apart: 4-5-6 and 7.5-8.5-9.5; only their middle keys may go
        self.assertTrue(set(frames[search.gone(0)].tolist()) <= {5.0, 8.5})

    def test_nothing_movable_means_no_search(self):
        frames = np.arange(1.0, 50.0)
        tables = _dense(frames, _turn(len(frames), 9))
        search = keyops._ThinSearch(np, "quaternion", tables, [np.zeros(len(frames), dtype=bool)] * 4,
                                    math.radians(TOL_DEG), _oracle(tables), [True] * 4)
        self.assertEqual(search.runs, [])
        search.search()
        self.assertEqual(len(search.gone(0)), 0)

    def test_movable_rule(self):
        frames = np.arange(1.0, 9.0)
        table = _table(frames, frames * 0.1, np.zeros((8, 2)), np.zeros((8, 2)),
                       ipo=[2, 0, 1, 2, 2, 2, 2, 2], left_type=[4, 4, 4, 0, 3, 2, 1, 4],
                       right_type=[4, 4, 4, 0, 3, 2, 1, 4], kind=[0, 0, 0, 0, 0, 0, 0, 5])
        self.assertEqual(keyops._thin_movable(np, table).tolist(),
                         [True, False, False, False, False, False, False, True])
        for kind in (1, 2, 3, 4):       # EXTREME, BREAKDOWN, JITTER, MOVING_HOLD
            other = _table(frames[:1], frames[:1], np.zeros((1, 2)), np.zeros((1, 2)), kind=kind)
            self.assertFalse(bool(keyops._thin_movable(np, other)[0]))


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
