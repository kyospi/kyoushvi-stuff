# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Outcome metrics: numbers that say what the viewer sees, not what the code meant to do (ROADMAP-10 P0-10).

Spec: docs/kyoushvi/specs/P0-10.md. Findings: ENG-01, MOTION-13, SECONDARY-10 (AUDIT-10.json).

Every metric works on sampled data (positions in metres, times in seconds), so it is the same at any fps and can be
unit-tested without Blender. Only the standard library is used (the system Python has no numpy). The samplers at
the end read a Blender scene; they import nothing from bpy at module level.

Metrics
- Feet: ``contacts``, ``touch_downs``, ``foot_skate``, ``velocity_jumps``, ``pop_score``, ``steps_per_minute``,
  ``double_support``.
- Cycles: ``cycles_per_minute`` (breaths per minute is the same function: ``breaths_per_minute``).
- Springs: ``step_response`` (frequency, overshoot, settling time), ``jitter_ratio`` and ``jitter_limit``.
- Lipsync: ``closed_runs``, ``mbp_holds``.
- Framing: ``Camera``, ``camera_view`` (the same numbers as bpy_extras.object_utils.world_to_camera_view),
  ``inside_share`` and ``SHORT_SAFE_ZONE``.
- Blender: ``subframes``, ``sample``, ``bone_point``, ``camera_of``.

A threshold a test compares these numbers with comes from the spec of the outcome (the audit's verify text, a
published gait or platform figure), never from a constant of the module under test: tests/kyoushvi/
test_p0_metrics.py has a lint for that.
"""
import math
from dataclasses import dataclass, field

# ---------------------------------------------------------------- small vector helpers
def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _norm(v):
    return math.sqrt(sum(x * x for x in v))


def _scale(v, s):
    return tuple(x * s for x in v)


def _check_series(values, times):
    if len(values) != len(times):
        raise ValueError("values and times differ in length (%d, %d)" % (len(values), len(times)))
    if any(t1 <= t0 for t0, t1 in zip(times, times[1:])):
        raise ValueError("times must rise strictly")


def subframes(start, end, step=0.25):
    """Frames from `start` to `end` (both included) every `step` frames, as floats."""
    if step <= 0:
        raise ValueError("step must be above 0")
    count = int(math.floor((end - start) / step + 1e-9))
    return [start + index * step for index in range(count + 1)]


# ---------------------------------------------------------------- feet
@dataclass
class Contact:
    """One stretch of samples where a point stays on the ground: indices [first, last], times [start, end]."""
    first: int
    last: int
    start: float
    end: float

    @property
    def seconds(self):
        return self.end - self.start


def contacts(points, times, height=0.01, min_seconds=0.08, floor=None):
    """Stretches where the point is within `height` metres of the floor for at least `min_seconds`.

    floor: the ground height; default the lowest height the point reaches in the clip (z is up).
    """
    _check_series(points, times)
    if not points:
        return []
    ground = min(p[2] for p in points) if floor is None else floor
    found, first = [], None
    for index, point in enumerate(points):
        down = point[2] <= ground + height
        if down and first is None:
            first = index
        if first is not None and (not down or index == len(points) - 1):
            last = index if down else index - 1
            if times[last] - times[first] >= min_seconds:
                found.append(Contact(first, last, times[first], times[last]))
            first = None
    return found


@dataclass
class Skate:
    """How far a planted point slides: worst and summed slide (m) over its contacts, and the worst slide speed."""
    worst: float
    total: float
    speed: float
    per_contact: list = field(default_factory=list)


def foot_skate(points, times, height=0.01, min_seconds=0.08, floor=None, ground_velocity=(0.0, 0.0)):
    """Horizontal slide of a point while it is planted.

    For each contact: the largest horizontal distance from where the point touched down, after removing the motion
    of the ground itself (`ground_velocity` in m/s on x and y: (0, 0) for a forward walk, the treadmill speed for a
    walk in place). A foot that stays put gives 0.
    """
    slides, worst_speed = [], 0.0
    for contact in contacts(points, times, height, min_seconds, floor):
        origin, start = points[contact.first], times[contact.first]
        worst = 0.0
        previous = None
        for index in range(contact.first, contact.last + 1):
            elapsed = times[index] - start
            moved = (points[index][0] - origin[0] - ground_velocity[0] * elapsed,
                     points[index][1] - origin[1] - ground_velocity[1] * elapsed)
            worst = max(worst, math.hypot(*moved))
            if previous is not None:
                step = times[index] - times[index - 1]
                worst_speed = max(worst_speed, math.hypot(moved[0] - previous[0], moved[1] - previous[1]) / step)
            previous = moved
        slides.append(worst)
    return Skate(max(slides, default=0.0), sum(slides), worst_speed, slides)


def _velocities(points, times):
    """[(time in the middle, velocity in m/s)] between consecutive samples."""
    _check_series(points, times)
    return [((t0 + t1) / 2.0, _scale(_sub(p1, p0), 1.0 / (t1 - t0)))
            for p0, p1, t0, t1 in zip(points, points[1:], times, times[1:])]


def velocity_jumps(points, times, rate):
    """[(time, jump)]: how much the velocity changes between consecutive samples, in centimetres per frame.

    This is the unit of the audit's walk criterion (MOTION-04: "no jump > 0.5 cm/frame" with samples every 0.25
    frame). `rate` is the scene's frames per second. The jump is the length of the velocity change vector, so a
    sharp turn counts as much as a sudden stop.
    """
    if rate <= 0:
        raise ValueError("rate must be above 0")
    speeds = _velocities(points, times)
    per_frame = 100.0 / rate   # m/s -> cm/frame
    return [((ta + tb) / 2.0, _norm(_sub(vb, va)) * per_frame) for (ta, va), (tb, vb) in zip(speeds, speeds[1:])]


def pop_score(points, times, tau=0.03):
    """Largest acceleration as a share of what a real foot can do: max|a| * tau / peak speed.

    A real foot changes its velocity by at most its peak speed in about `tau` seconds (heel-strike transients take
    30-50 ms), so a score above 1 is a pop. Unlike velocity_jumps it does not depend on the fps or the sample step.
    0 for a point that does not move.
    """
    speeds = _velocities(points, times)
    peak = max((_norm(v) for _t, v in speeds), default=0.0)
    if peak <= 1e-9:
        return 0.0
    accelerations = [_norm(_sub(vb, va)) / (tb - ta) for (ta, va), (tb, vb) in zip(speeds, speeds[1:])]
    return max(accelerations, default=0.0) * tau / peak


def touch_downs(points, times, height=0.01, min_seconds=0.08, floor=None):
    """Times the point lands: starts of its contacts, except one already planted when the clip begins."""
    return [c.start for c in contacts(points, times, height, min_seconds, floor) if c.first > 0]


def steps_per_minute(left, right, times, height=0.01, min_seconds=0.08, floor=None):
    """Steps per minute from the touch-downs of both feet (each touch-down is one step).

    left/right: positions of the same point on each foot (a heel, or DEF-foot's head). Needs at least three
    touch-downs; returns 0.0 with fewer.
    """
    downs = sorted(t for points in (left, right) for t in touch_downs(points, times, height, min_seconds, floor))
    if len(downs) < 3:
        return 0.0
    return 60.0 * (len(downs) - 1) / (downs[-1] - downs[0])


def double_support(left, right, times, height=0.01, min_seconds=0.08, floor=None):
    """Share of the time between the first and the last touch-down when both feet are on the ground (0..1)."""
    spans = [contacts(points, times, height, min_seconds, floor) for points in (left, right)]
    downs = sorted(c.start for side in spans for c in side if c.first > 0)
    if len(downs) < 2:
        return 0.0
    first, last = downs[0], downs[-1]

    def planted(side, t):
        return any(c.start <= t <= c.end for c in side)

    inside = [t for t in times if first <= t <= last]
    if len(inside) < 2:
        return 0.0
    both = 0.0
    for t0, t1 in zip(inside, inside[1:]):
        middle = (t0 + t1) / 2.0
        if planted(spans[0], middle) and planted(spans[1], middle):
            both += t1 - t0
    return both / (last - first)


# ---------------------------------------------------------------- cycles
def _detrended(values, times):
    """Values minus their least-squares line, so a slow drift does not add or hide crossings."""
    n = len(values)
    mean_t, mean_v = sum(times) / n, sum(values) / n
    spread = sum((t - mean_t) ** 2 for t in times)
    slope = sum((t - mean_t) * (v - mean_v) for t, v in zip(times, values)) / spread if spread else 0.0
    return [v - mean_v - slope * (t - mean_t) for t, v in zip(times, values)]


def rising_crossings(values, times, hysteresis=0.25):
    """Times where the detrended signal crosses its middle going up, interpolated between samples.

    A crossing counts only after the signal went below -hysteresis * amplitude and before it rose above
    +hysteresis * amplitude, so noise around the middle is not counted twice.
    """
    _check_series(values, times)
    if len(values) < 3:
        return []
    level = _detrended(values, times)
    amplitude = (max(level) - min(level)) / 2.0
    if amplitude <= 1e-12:
        return []
    low, high = -hysteresis * amplitude, hysteresis * amplitude
    found, armed, last_below = [], False, None
    for index, value in enumerate(level):
        if value < low:
            armed = True
        if value <= 0.0:
            last_below = index
        if armed and value > high and last_below is not None:
            i = last_below
            a, b = level[i], level[i + 1]
            share = -a / (b - a) if b != a else 0.0
            found.append(times[i] + share * (times[i + 1] - times[i]))
            armed = False
    return found


def cycles_per_minute(values, times, hysteresis=0.25):
    """How many times a minute the signal goes round (from its rising middle crossings). 0.0 with fewer than two."""
    crossings = rising_crossings(values, times, hysteresis)
    if len(crossings) < 2:
        return 0.0
    return 60.0 * (len(crossings) - 1) / (crossings[-1] - crossings[0])


breaths_per_minute = cycles_per_minute


# ---------------------------------------------------------------- springs
@dataclass
class StepResponse:
    """A follower's answer to a step: ringing frequency (Hz), overshoot (share of the step), settling time (s after
    the step until it stays within the band), and the final value it was measured against."""
    frequency: float
    overshoot: float
    settle: float
    final: float
    peaks: list = field(default_factory=list)


def step_response(times, values, step_time, start=None, final=None, tolerance=0.05):
    """Measure how `values` follows a step that happens at `step_time`.

    start: the value before the step (default: the last sample before it); final: where it should end (default: the
    mean of the last 10 % of the samples). frequency: from the times between successive peaks of (value - final),
    0.0 when it does not ring. overshoot: the largest excursion beyond `final`, as a share of the step size.
    settle: time after the step until the value stays within tolerance * step of `final` (math.inf if it never does).
    """
    _check_series(values, times)
    after = [i for i, t in enumerate(times) if t >= step_time]
    if not after or after[0] == 0:
        raise ValueError("there must be samples before and after the step")
    first = after[0]
    begin = values[first - 1] if start is None else start
    tail = values[first + int(0.9 * (len(values) - first)):]
    end = (sum(tail) / len(tail) if tail else values[-1]) if final is None else final
    size = end - begin
    if abs(size) < 1e-12:
        raise ValueError("the step has no size")
    direction = 1.0 if size > 0 else -1.0
    error = [(values[i] - end) * direction for i in range(first, len(values))]
    overshoot = max(0.0, max(error)) / abs(size)
    band = tolerance * abs(size)
    settle = math.inf
    for index in range(len(error) - 1, -1, -1):
        if abs(error[index]) > band:
            settle = (times[first + index + 1] - step_time) if first + index + 1 < len(times) else math.inf
            break
    else:
        settle = 0.0
    # one peak per lobe (a run of samples on one side of the final value): its largest |error|, when that is inside
    # the lobe (not its first or the last sample) and above half the band. W-04: a 0.1 mm wobble at the bottom of a
    # swing (96.4, 96.3, 96.4, 96.3 mm) made two local maxima of one lobe, and 60 fps read 2.07 Hz for a 1.03 Hz swing
    peaks = []
    lobe = None   # [sign, largest |error|, its index]
    for index, value in enumerate(error + [0.0]):
        sign = (value > 0.0) - (value < 0.0)
        if lobe is not None and sign != lobe[0]:
            if 0 < lobe[2] < len(error) - 1 and lobe[1] > band / 2.0:
                peaks.append(times[first + lobe[2]])
            lobe = None
        if sign and lobe is None:
            lobe = [sign, abs(value), index]
        elif sign and abs(value) > lobe[1]:
            lobe[1], lobe[2] = abs(value), index
    # successive |error| peaks are half a period apart (one on each side of the final value)
    frequency = (len(peaks) - 1) / (2.0 * (peaks[-1] - peaks[0])) if len(peaks) >= 2 else 0.0
    return StepResponse(frequency, overshoot, settle, end, peaks)


def jitter_ratio(points, reference=None):
    """RMS of the second difference over RMS of the first difference of a path (or of its deviation from
    `reference`, the same path without the spring). Same definition as tests/kyoushvi/b24_hair_calm_blender.py.

    A sine wave of period P samples gives 2*sin(pi/P): 0.77 for 8 samples, 1.41 for 4, 2.0 for 2. Points may be
    numbers or tuples. 0.0 for a path that does not move.
    """
    rows = [p if isinstance(p, (tuple, list)) else (p,) for p in points]
    if reference is not None:
        base = [r if isinstance(r, (tuple, list)) else (r,) for r in reference]
        if len(base) != len(rows):
            raise ValueError("points and reference differ in length")
        rows = [_sub(p, r) for p, r in zip(rows, base)]
    if len(rows) < 3:
        return 0.0
    # means, not sums: the second difference has one term less, which would bias short paths low
    first = sum(_norm(_sub(b, a)) ** 2 for a, b in zip(rows, rows[1:])) / (len(rows) - 1)
    second = sum(_norm(tuple(c - 2 * b + a for a, b, c in zip(p0, p1, p2))) ** 2
                 for p0, p1, p2 in zip(rows, rows[1:], rows[2:])) / (len(rows) - 2)
    return math.sqrt(second / first) if first > 1e-24 else 0.0


def jitter_limit(period_seconds, rate):
    """jitter_ratio of a sine of `period_seconds` sampled at `rate` per second: a shake faster than that period
    scores higher. 2.0 when the period is two samples or less."""
    samples = period_seconds * rate
    return 2.0 if samples <= 2.0 else 2.0 * math.sin(math.pi / samples)


# ---------------------------------------------------------------- lipsync
def closed_runs(openness, threshold=0.1):
    """[(first frame index, length)] of the runs where the mouth openness is below `threshold`."""
    runs, first = [], None
    for index, value in enumerate(openness):
        if value < threshold:
            if first is None:
                first = index
        elif first is not None:
            runs.append((first, index - first))
            first = None
    if first is not None:
        runs.append((first, len(openness) - first))
    return runs


def mbp_holds(openness, events, threshold=0.1, reach=2):
    """For each m/b/p (a frame index into `openness`), how many frames the lips stay closed there.

    The run counted is the closed run that covers the event or starts or ends within `reach` frames of it
    (the closure may lead or trail the sound a little); 0 when there is none. SECONDARY-04 asks for 2 or more.
    """
    runs = closed_runs(openness, threshold)
    holds = []
    for event in events:
        near = [length for first, length in runs if first - reach <= event <= first + length - 1 + reach]
        holds.append(max(near, default=0))
    return holds


# ---------------------------------------------------------------- framing
# Where a short video's content is safe from the platform's buttons and captions, as (left, bottom, right, top) in
# view coordinates (0..1, origin bottom left). A composite of TikTok, Reels and Shorts guidance for 9:16: the
# right column of buttons (~15 %), the caption and music bar at the bottom (~20 %), the top bar (~10 %).
SHORT_SAFE_ZONE = (0.05, 0.20, 0.85, 0.90)
FULL_FRAME = (0.0, 0.0, 1.0, 1.0)


def _invert(matrix):
    """Inverse of a 4x4 matrix given as rows (Gauss-Jordan with partial pivoting)."""
    size = 4
    work = [list(map(float, row)) + [1.0 if i == j else 0.0 for j in range(size)] for i, row in enumerate(matrix)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda r: abs(work[r][column]))
        if abs(work[pivot][column]) < 1e-12:
            raise ValueError("the camera matrix cannot be inverted")
        work[column], work[pivot] = work[pivot], work[column]
        lead = work[column][column]
        work[column] = [x / lead for x in work[column]]
        for row in range(size):
            if row != column and work[row][column]:
                factor = work[row][column]
                work[row] = [x - factor * y for x, y in zip(work[row], work[column])]
    return [row[size:] for row in work]


@dataclass
class Camera:
    """What camera_view needs of a Blender camera and the render settings (Camera.view_frame's inputs)."""
    matrix_world: list                 # 4x4 rows
    lens: float = 50.0                 # mm
    sensor_width: float = 36.0         # mm
    sensor_height: float = 24.0        # mm
    sensor_fit: str = "AUTO"           # AUTO, HORIZONTAL, VERTICAL
    resolution: tuple = (1920, 1080)
    pixel_aspect: tuple = (1.0, 1.0)
    shift: tuple = (0.0, 0.0)
    kind: str = "PERSP"                # PERSP or ORTHO
    ortho_scale: float = 6.0

    def __post_init__(self):
        self._inverse = _invert(self.matrix_world)


def _fit(camera):
    """(x aspect, y aspect, half sensor in mm) as Blender's BKE_camera_view_frame_ex uses them."""
    aspx = camera.resolution[0] * camera.pixel_aspect[0]
    aspy = camera.resolution[1] * camera.pixel_aspect[1]
    fit = camera.sensor_fit
    if fit == "AUTO":
        fit = "HORIZONTAL" if aspx >= aspy else "VERTICAL"
    ratio = (1.0, aspy / aspx) if fit == "HORIZONTAL" else (aspx / aspy, 1.0)
    half_sensor = 0.5 * (camera.sensor_height if camera.sensor_fit == "VERTICAL" else camera.sensor_width)
    return ratio[0], ratio[1], half_sensor


def camera_view(camera, point):
    """(x, y, depth) of a world point in the camera's view: x and y are 0..1 inside the frame (origin bottom
    left), depth is the distance in front of the camera (negative behind it). Matches
    bpy_extras.object_utils.world_to_camera_view, which a Blender test cross-checks."""
    if camera.kind not in ("PERSP", "ORTHO"):
        raise ValueError("only perspective and orthographic cameras are supported, not %s" % camera.kind)
    x, y, z = (sum(camera._inverse[r][c] * v for c, v in enumerate(tuple(point) + (1.0,))) for r in range(3))
    depth = -z
    ratio_x, ratio_y, half_sensor = _fit(camera)
    if camera.kind == "ORTHO":
        half = camera.ortho_scale / 2.0
    else:
        if depth == 0.0:
            return 0.5, 0.5, 0.0
        half = half_sensor / camera.lens * depth
    return (0.5 + (x / (2.0 * half) - camera.shift[0]) / ratio_x,
            0.5 + (y / (2.0 * half) - camera.shift[1]) / ratio_y,
            depth)


def inside_share(camera, points, zone=FULL_FRAME):
    """Share (0..1) of the points that are in front of the camera and inside `zone` (left, bottom, right, top)."""
    if not points:
        return 0.0
    left, bottom, right, top = zone
    inside = 0
    for point in points:
        x, y, depth = camera_view(camera, point)
        inside += depth > 0.0 and left <= x <= right and bottom <= y <= top
    return inside / len(points)


# ---------------------------------------------------------------- Blender samplers
def sample(scene, frames, read):
    """[read(frame) for each frame], with the scene evaluated at that frame; a fraction is used as the subframe
    (-1.25 is frame -2, subframe 0.75). The scene is left on the last frame read."""
    out = []
    for frame in frames:
        whole = math.floor(frame)
        scene.frame_set(int(whole), subframe=float(frame - whole))
        out.append(read(frame))
    return out


def bone_point(rig, name, where="head"):
    """A reader for sample(): the world position of a pose bone's head or tail, as a tuple."""
    bone = rig.pose.bones[name]
    if where not in ("head", "tail"):
        raise ValueError("where must be head or tail")

    def read(_frame):
        return tuple(rig.matrix_world @ getattr(bone, where))
    return read


def camera_of(scene, camera_object=None):
    """Camera(...) of a Blender camera object (default: the scene's camera) with the scene's render settings."""
    obj = camera_object or scene.camera
    if obj is None or obj.type != "CAMERA":
        raise ValueError("the scene has no camera")
    data, render = obj.data, scene.render
    return Camera(matrix_world=[list(row) for row in obj.matrix_world], lens=data.lens,
                  sensor_width=data.sensor_width, sensor_height=data.sensor_height, sensor_fit=data.sensor_fit,
                  resolution=(render.resolution_x, render.resolution_y),
                  pixel_aspect=(render.pixel_aspect_x, render.pixel_aspect_y),
                  shift=(data.shift_x, data.shift_y), kind=data.type, ortho_scale=data.ortho_scale)
