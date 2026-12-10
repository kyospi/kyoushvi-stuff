# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""After Effects style easing as cubic Bezier handles. Pure Python, no `bpy`.

After Effects describes the ease between two keyframes with an *influence* (percent of the
segment's duration) and a *speed* on each side. That is exactly a cubic Bezier in
(time, value), which is also what a Blender F-curve segment is, so the handles computed here
give the same curve in both programs. Spec: docs/kyoushvi/specs/F2.1.md.
"""
import json

# Normalized cubic-bezier (x1, y1, x2, y2): x is time 0..1, y is value 0..1 between the keys.
PRESETS = {
    "Linear": (1 / 3, 1 / 3, 2 / 3, 2 / 3),
    "Easy Ease": (1 / 3, 0.0, 2 / 3, 1.0),
    "Ease In": (0.0, 0.0, 2 / 3, 1.0),     # eases into the second key (AE "Easy Ease In")
    "Ease Out": (1 / 3, 0.0, 1.0, 1.0),    # eases out of the first key (AE "Easy Ease Out")
    "Strong": (0.7, 0.0, 0.3, 1.0),
    "Overshoot": (0.3, 0.0, 0.3, 1.35),
    "Anticipate": (0.4, -0.35, 0.7, 1.0),
}

_MIN_INFLUENCE = 0.1    # percent, the limits After Effects uses
_MAX_INFLUENCE = 100.0


def _clamp_influence(percent):
    return min(max(percent, _MIN_INFLUENCE), _MAX_INFLUENCE) / 100.0


def handles_from_influence(key0, key1, out_influence, out_speed, in_influence, in_speed):
    """Handles for the segment key0 -> key1 from After Effects' influence (%) and speed (value per frame).

    Returns (right handle of key0, left handle of key1) as (frame, value) pairs.
    """
    (t0, v0), (t1, v1) = key0, key1
    duration = t1 - t0
    out_time = duration * _clamp_influence(out_influence)
    in_time = duration * _clamp_influence(in_influence)
    return (t0 + out_time, v0 + out_speed * out_time), (t1 - in_time, v1 - in_speed * in_time)


def handles_from_bezier(key0, key1, bezier):
    """Handles for the segment from a normalized cubic-bezier (x1, y1, x2, y2)."""
    (t0, v0), (t1, v1) = key0, key1
    x1, y1, x2, y2 = bezier
    duration, change = t1 - t0, v1 - v0
    return (t0 + x1 * duration, v0 + y1 * change), (t0 + x2 * duration, v0 + y2 * change)


def bezier_from_influence(out_influence, out_speed, in_influence, in_speed):
    """Normalized cubic-bezier (x1, y1, x2, y2) from influence (%) and speed on each side.

    This is the curve editor's view of a handle: its length in time is the influence, its slope
    is the speed. Speeds here are relative to the segment's average speed (value change divided
    by duration): 0 stops at the key like Easy Ease, 1 keeps the straight-line speed. Inverse of
    influence_from_bezier.
    """
    out_time, in_time = _clamp_influence(out_influence), _clamp_influence(in_influence)
    return (out_time, out_speed * out_time, 1.0 - in_time, 1.0 - in_speed * in_time)


def influence_from_bezier(bezier):
    """(out influence %, out speed, in influence %, in speed) of a normalized cubic-bezier.

    Speeds are relative to the segment's average speed, as in bezier_from_influence. A handle
    shorter than After Effects' 0.1% minimum is read as 0.1%.
    """
    x1, y1, x2, y2 = bezier
    out_time = max(min(x1, 1.0), _MIN_INFLUENCE / 100.0)
    in_time = max(min(1.0 - x2, 1.0), _MIN_INFLUENCE / 100.0)
    return out_time * 100.0, y1 / out_time, in_time * 100.0, (1.0 - y2) / in_time


def average_speed(key0, key1):
    """Value change per frame of the straight line key0 -> key1 (After Effects speed of 'relative 1')."""
    (t0, v0), (t1, v1) = key0, key1
    return (v1 - v0) / (t1 - t0) if t1 != t0 else 0.0


def bezier_from_handles(key0, right, left, key1):
    """Normalized cubic-bezier of an F-curve segment, the inverse of handles_from_bezier.

    Returns None when the segment has no duration or does not change value: its shape cannot
    be expressed relative to the change. Handle times are kept inside the segment.
    """
    (t0, v0), (t1, v1) = key0, key1
    duration, change = t1 - t0, v1 - v0
    if duration <= 0 or abs(change) < 1e-9:
        return None

    def inside(value):
        return min(max(value, 0.0), 1.0)

    return (inside((right[0] - t0) / duration), (right[1] - v0) / change,
            inside((left[0] - t0) / duration), (left[1] - v0) / change)


def sample_bezier(bezier, count=48):
    """`count` + 1 points (x, y) along the normalized curve (0, 0) -> (1, 1), for drawing it."""
    x1, y1, x2, y2 = bezier
    points = []
    for step in range(count + 1):
        u = step / count
        b, c, d = 3 * (1 - u) ** 2 * u, 3 * (1 - u) * u * u, u ** 3  # the (1 - u)^3 weight multiplies (0, 0)
        points.append((b * x1 + c * x2 + d, b * y1 + c * y2 + d))
    return points


def bezier_value(key0, right, left, key1, frame):
    """Value of the cubic Bezier key0, right, left, key1 at `frame` (reference for the tests)."""
    def point(u, index):
        a, b, c, d = key0[index], right[index], left[index], key1[index]
        return ((1 - u) ** 3) * a + 3 * ((1 - u) ** 2) * u * b + 3 * (1 - u) * u * u * c + (u ** 3) * d

    low, high = 0.0, 1.0
    for _ in range(60):  # time is monotonic along the curve, so bisection finds the parameter
        middle = (low + high) / 2
        if point(middle, 0) < frame:
            low = middle
        else:
            high = middle
    return point((low + high) / 2, 1)


def load_presets(path):
    """Read {name: [x1, y1, x2, y2]} from a JSON file. Returns (presets, problems)."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        return {}, ["Could not read %s: %s" % (path, error)]
    if not isinstance(data, dict):
        return {}, ["%s does not hold a list of named presets" % path]
    presets, problems = {}, []
    for name, values in data.items():
        try:
            numbers = tuple(float(value) for value in values)
        except (TypeError, ValueError):
            numbers = ()
        if len(numbers) != 4:
            problems.append("Preset '%s' needs four numbers (x1, y1, x2, y2)" % name)
        elif not (0.0 <= numbers[0] <= 1.0 and 0.0 <= numbers[2] <= 1.0):
            problems.append("Preset '%s': x1 and x2 must be between 0 and 1" % name)
        else:
            presets[str(name)] = numbers
    return presets, problems
