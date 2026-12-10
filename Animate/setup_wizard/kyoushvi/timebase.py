# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""One time base for every Animate feature: durations live in seconds, frames are worked out at the scene's
real frame rate (ROADMAP-10 S1-01; audit MOTION-03, RELIABILITY-04, ENG-V1; decision D-6).

Setup makes WuWa and Endfield scenes 60 fps while Walk, Idle, Overlap and the spring counted in frames, so the
same preset ran twice as fast there. Features now store seconds (or a rate per second) and convert here.

No bpy import: a "rate" argument is a number (frames per second), a Scene (``.render``) or RenderSettings
(``.fps`` and ``.fps_base``). A rate of 0, below 0 or not finite raises ValueError.

Frame rate
    DEFAULT_FPS = 30                         frame rate for new shots (D-6)
    LEGACY_FPS = 30                          old settings were "frames at 30 fps"
    fps(rate) -> float                       render.fps / render.fps_base (30 / 1.001 = 29.97 for NTSC)

Seconds and frames
    frames(seconds, rate) -> float           a duration in frames, not rounded
    frame_count(seconds, rate, minimum=1) -> int      rounded half up, never below `minimum`
    seconds(frame_span, rate) -> float       a duration in frames back to seconds
    frame_at(time, rate, start=0.0) -> float           frame number `time` seconds after frame `start`
    time_at(frame, rate, start=0.0) -> float           seconds from frame `start` to `frame`
    duration(scene) -> float                 seconds from frame_start to frame_end, both included
    per_minute(period_frames, rate) -> float           cycles a minute for a period given in frames
    describe(seconds, rate) -> str           label text under a slider, e.g. "1.5 s · 45 frames"

Old settings stored in frames at 30 fps (convert when the operator runs; no file migration needed)
    legacy_seconds(frames_at_30) -> float    = value / 30
    legacy_frames(frames_at_30, rate) -> float         = value * fps / 30

Physics steps
    frame_step(rate) -> float                seconds one frame lasts
    substeps_per_frame(rate, step_rate=720.0, minimum=1) -> int
                                             round(step_rate / fps): Bullet substeps so the step stays
                                             about 1/720 s at any fps (ragdoll stiffness is inertia/step²)
    physics_step(rate, substeps) -> float    seconds one Bullet substep lasts
    fixed_steps(frame_index, rate, step_rate=120.0) -> int
                                             internal steps a fixed-rate solver runs to reach frame
                                             `frame_index` (counted from 0) from the frame before; the total
                                             after n frames is round(n * step_rate / fps), so there is no drift
    fixed_schedule(frame_count, rate, step_rate=120.0) -> [int]
                                             fixed_steps for frames 0 .. frame_count-1 (frame 0 runs 0 steps)
    rescale_keep(keep, from_rate, to_rate) -> float
                                             a per-frame "keep" factor (velocity kept, 1 - damping) tuned at
                                             from_rate, for to_rate: keep ** (from_fps / to_fps)
    rescale_gain(gain, from_rate, to_rate) -> float
                                             a per-frame "pull" toward a target tuned at from_rate, for
                                             to_rate: 1 - (1 - gain) ** (from_fps / to_fps)
"""
import math

DEFAULT_FPS = 30
LEGACY_FPS = 30
_SEPARATOR = " · "


def fps(rate):
    """Frames per second of `rate`: a number, a Scene or RenderSettings (fps / fps_base)."""
    render = getattr(rate, "render", rate)
    if hasattr(render, "fps"):
        base = float(getattr(render, "fps_base", 1.0) or 0.0)
        value = float(render.fps) / base if base > 0.0 else float("nan")
    else:
        value = float(rate)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("A frame rate must be above 0, got %r" % (value,))
    return value


def _round_half_up(value):
    return int(math.floor(value + 0.5))


def frames(seconds, rate):
    """`seconds` as a number of frames at `rate` (not rounded)."""
    return float(seconds) * fps(rate)


def frame_count(seconds, rate, minimum=1):
    """`seconds` as a whole number of frames at `rate`, rounded half up and at least `minimum`."""
    return max(int(minimum), _round_half_up(frames(seconds, rate)))


def seconds(frame_span, rate):
    """A duration of `frame_span` frames at `rate`, in seconds."""
    return float(frame_span) / fps(rate)


def frame_at(time, rate, start=0.0):
    """The frame number `time` seconds after frame `start`."""
    return float(start) + frames(time, rate)


def time_at(frame, rate, start=0.0):
    """Seconds from frame `start` to frame `frame`."""
    return seconds(float(frame) - float(start), rate)


def duration(scene):
    """Length of the scene's frame range in seconds (frame_start and frame_end both play)."""
    return seconds(scene.frame_end - scene.frame_start + 1, scene)


def per_minute(period_frames, rate):
    """Cycles a minute when one cycle takes `period_frames` frames at `rate`."""
    period = float(period_frames)
    if period <= 0.0:
        raise ValueError("A period must be above 0 frames, got %r" % (period,))
    return 60.0 * fps(rate) / period


def describe(seconds_value, rate):
    """Short text for under a slider: '1.5 s · 45 frames' at the scene's frame rate."""
    count = frame_count(seconds_value, rate, minimum=0)
    text = ("%.2f" % float(seconds_value)).rstrip("0").rstrip(".")
    return "%s s%s%d frame%s" % (text, _SEPARATOR, count, "" if count == 1 else "s")


def legacy_seconds(frames_at_30):
    """An old setting stored as frames at 30 fps, in seconds."""
    return float(frames_at_30) / LEGACY_FPS


def legacy_frames(frames_at_30, rate):
    """An old setting stored as frames at 30 fps, as frames at `rate` (same duration in seconds)."""
    return float(frames_at_30) * fps(rate) / LEGACY_FPS


def frame_step(rate):
    """Seconds one frame lasts at `rate`."""
    return 1.0 / fps(rate)


def substeps_per_frame(rate, step_rate=720.0, minimum=1):
    """Physics substeps per frame that keep one substep about 1/step_rate seconds long at any fps."""
    if step_rate <= 0.0:
        raise ValueError("A step rate must be above 0, got %r" % (step_rate,))
    return max(int(minimum), _round_half_up(float(step_rate) / fps(rate)))


def physics_step(rate, substeps):
    """Seconds one physics substep lasts when each frame at `rate` runs `substeps` substeps."""
    if int(substeps) < 1:
        raise ValueError("At least one substep per frame, got %r" % (substeps,))
    return 1.0 / (fps(rate) * int(substeps))


def _steps_until(frame_index, rate, step_rate):
    return _round_half_up(float(frame_index) * float(step_rate) / fps(rate))


def fixed_steps(frame_index, rate, step_rate=120.0):
    """Internal solver steps between frame `frame_index - 1` and frame `frame_index` (frames counted from 0).

    A solver that always steps 1/step_rate seconds stays in sync with the frames: the sum over frames 1..n is
    round(n * step_rate / fps), so its clock is never more than half a step away from the frame's time."""
    if step_rate <= 0.0:
        raise ValueError("A step rate must be above 0, got %r" % (step_rate,))
    index = int(frame_index)
    if index <= 0:
        return 0
    return _steps_until(index, rate, step_rate) - _steps_until(index - 1, rate, step_rate)


def fixed_schedule(frame_count_value, rate, step_rate=120.0):
    """fixed_steps for frames 0 .. frame_count_value - 1 as a list (the first frame is the start state)."""
    return [fixed_steps(index, rate, step_rate) for index in range(int(frame_count_value))]


def rescale_keep(keep, from_rate, to_rate):
    """A per-frame factor that keeps part of a value each frame (1 - damping), retuned for another fps.

    keep ** n over n frames at from_rate equals the result over the same seconds at to_rate."""
    keep = float(keep)
    if keep < 0.0:
        raise ValueError("A keep factor cannot be below 0, got %r" % (keep,))
    return keep ** (fps(from_rate) / fps(to_rate))


def rescale_gain(gain, from_rate, to_rate):
    """A per-frame pull toward a target (share of the remaining gap closed each frame), retuned for another fps."""
    gain = float(gain)
    if not 0.0 <= gain <= 1.0:
        raise ValueError("A gain must be between 0 and 1, got %r" % (gain,))
    return 1.0 - (1.0 - gain) ** (fps(from_rate) / fps(to_rate))
