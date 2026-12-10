# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Foot-landing smoothness measurements for W-02 (heel strike -> foot flat). Needs Blender (bpy).

Spec: docs/kyoushvi/specs/W-02.md.

Reads what the viewer sees on the deformed skeleton (DEF-foot elevation angle above horizontal, invariant to toe-in yaw,
plus heel/ball/tip positions from q_01_walk_quality.readers). No thresholds live here; tests compare these numbers
against the spec.

Measured over every interior landing phase (from the toes-up peak `t_peak` near heel strike until foot flat `t_flat`):
    peak_pitch_acc_1f   worst |d^2(pitch)/dt^2| (deg/s^2) at whole-frame cadence during landing [t_peak, t_flat]
    peak_pitch_acc_sub  worst |d^2(pitch)/dt^2| (deg/s^2) at 0.25-frame cadence during landing [t_peak, t_flat]
    peak_pitch_vel      worst downward angular speed (deg/s, positive magnitude) during landing
    end_vel_share       |pitch velocity on arrival at foot flat (<= 0.15 deg)| / peak_pitch_vel (ease-out check)
    overshoot_deg       worst rebound below flat (degrees) immediately after foot flat (ignores intentional heel-off)
    pre_freeze_s        longest stretch (seconds) around heel strike [t_land - 0.12, t_land + 0.04] where pitch sits
                        frozen (|vel| < 5 % of peak_pitch_vel while toes are raised > 3 deg)
"""
import math

from . import metrics, q_01_walk_quality as quality


def foot_pitch_deg(rig, side):
    """Elevation angle of DEF-foot (degrees; positive = toes up relative to rest pose), invariant to toe-in yaw."""
    foot = rig.pose.bones["DEF-foot." + side]
    rest = (foot.bone.tail_local - foot.bone.head_local).normalized()
    posed = (foot.tail - foot.head).normalized()
    rest_ang = math.atan2(rest.z, math.hypot(rest.x, rest.y))
    posed_ang = math.atan2(posed.z, math.hypot(posed.x, posed.y))
    return math.degrees(posed_ang - rest_ang)


def _landing_stats(times, pitch, lands, fps, step):
    """Per-side landing smoothness numbers from `pitch` sampled at `times` (every `step` frames)."""
    dt = step / float(fps)
    n = len(pitch)
    if n < 5:
        return {}
    vel = [(pitch[i + 1] - pitch[i - 1]) / (2.0 * dt) for i in range(1, n - 1)]
    # Half-frame (2*step) stencil for sub-frame accel: still 2x playback rate (120 Hz at 60 fps) to catch Bezier
    # handle spikes, without amplifying 0.02 deg float32 IK matrix quantization at 240 Hz (dt^2 = 1.7e-5).
    h_dt = 2.0 * dt
    acc = [(pitch[i + 2] - 2.0 * pitch[i] + pitch[i - 2]) / (h_dt * h_dt) for i in range(2, n - 2)]

    stride = max(1, int(round(1.0 / step)))
    f_idx = list(range(0, n, stride))
    p_f = [pitch[i] for i in f_idx]
    t_f = [times[i] for i in f_idx]
    dt_f = 1.0 / float(fps)
    acc_f = [(p_f[i + 1] - 2.0 * p_f[i] + p_f[i - 1]) / (dt_f * dt_f) for i in range(1, len(p_f) - 1)]

    peak_acc_sub = 0.0
    peak_acc_1f = 0.0
    peak_vel = 0.0
    worst_end_share = 0.0
    worst_overshoot = 0.0
    worst_freeze = 0.0
    measured = 0

    for t_land in lands:
        if t_land < 0.12 or t_land > times[-1] - 0.25:
            continue
        # Locate toes-up peak near heel strike ([t_land - 0.08, t_land + 0.04]) and foot-flat arrival after t_land.
        peak_win = [i for i in range(1, n - 1) if t_land - 0.08 <= times[i] <= t_land + 0.04]
        if not peak_win:
            continue
        peak_i = max(peak_win, key=lambda i: pitch[i])
        t_peak = times[peak_i]

        flat_i = None
        for i in range(peak_i, n - 1):
            if times[i] > t_land + 0.35:
                break
            if times[i] >= t_land and pitch[i] <= 0.15:
                flat_i = i
                break
        if flat_i is None or flat_i <= peak_i:
            continue
        t_flat = times[flat_i]
        measured += 1

        # Sub-frame landing metrics strictly over [t_peak, t_flat + 1/fps] (the heel-strike -> foot-flat roll).
        roll_win = [i for i in range(peak_i, min(n - 2, flat_i + stride + 1)) if i >= 2]
        if roll_win:
            peak_acc_sub = max(peak_acc_sub, max(abs(acc[i - 2]) for i in roll_win))
            down_vels = [-vel[i - 1] for i in roll_win if vel[i - 1] < 0.0]
            pv = max(down_vels, default=0.0)
            peak_vel = max(peak_vel, pv)

            if pv > 1.0:
                end_v = abs(vel[flat_i - 1])
                worst_end_share = max(worst_end_share, end_v / pv)
                # Landing bounce/overshoot: a negative dip that rebounds upward (not intentional heel-off).
                post = [pitch[j] for j in range(flat_i, min(n, flat_i + int(round(0.06 / dt)) + 1))]
                if len(post) >= 3:
                    low_p = min(post)
                    low_k = post.index(low_p)
                    if low_p < 0.0 and max(post[low_k:]) > low_p + 0.15:
                        worst_overshoot = max(worst_overshoot, -low_p)

                # Pre-contact freeze: longest stretch around heel strike with pitch > 3 deg and |vel| < 5 % of peak.
                freeze_win = [i for i in range(1, n - 1) if t_land - 0.12 <= times[i] <= t_land + 0.04]
                run = best_run = 0
                vel_eps = 0.05 * pv
                for i in freeze_win:
                    if pitch[i] > 3.0 and abs(vel[i - 1]) < vel_eps:
                        run += 1
                        best_run = max(best_run, run)
                    else:
                        run = 0
                worst_freeze = max(worst_freeze, best_run * dt)

        # Whole-frame landing acceleration over [t_peak, t_flat + 1/fps].
        win_f = [i for i in range(1, len(p_f) - 1) if t_peak <= t_f[i] <= t_flat + dt_f]
        if win_f:
            peak_acc_1f = max(peak_acc_1f, max(abs(acc_f[i - 1]) for i in win_f))

    return {
        "landings": measured,
        "peak_pitch_acc_1f": peak_acc_1f,
        "peak_pitch_acc_sub": peak_acc_sub,
        "peak_pitch_vel": peak_vel,
        "end_vel_share": worst_end_share,
        "overshoot_deg": worst_overshoot,
        "pre_freeze_s": worst_freeze,
    }


def measure(scene, rig, fps, start, end, step=0.25):
    """Measure foot landing smoothness for a walk already on `rig` over [start, end]."""
    frames = metrics.subframes(start, end, step)
    times = [(f - start) / float(fps) for f in frames]
    rdrs = {s: quality.readers(rig, s) for s in ("L", "R")}

    def read(f):
        out = {}
        for s in ("L", "R"):
            out[(s, "pitch")] = foot_pitch_deg(rig, s)
            for k, fn in rdrs[s].items():
                out[(s, k)] = fn(f)
        return out

    rows = metrics.sample(scene, frames, read)
    per_side = {}
    for side in ("L", "R"):
        pitch = [r[(side, "pitch")] for r in rows]
        sole_keys = [k for k in quality.SOLE if (side, k) in rows[0]]
        clear = quality.sole_clearance([[r[(side, k)] for r in rows] for k in sole_keys])
        down = [c <= quality.TOUCH for c in clear]
        lands = quality.landings(down, times)
        per_side[side] = _landing_stats(times, pitch, lands, fps, step)

    def worst(key):
        return max((per_side[s].get(key, 0.0) for s in ("L", "R")), default=0.0)

    return {
        "fps": fps,
        "landings": sum(per_side[s].get("landings", 0) for s in ("L", "R")),
        "peak_pitch_acc_1f": worst("peak_pitch_acc_1f"),
        "peak_pitch_acc_sub": worst("peak_pitch_acc_sub"),
        "peak_pitch_vel": worst("peak_pitch_vel"),
        "end_vel_share": worst("end_vel_share"),
        "overshoot_deg": worst("overshoot_deg"),
        "pre_freeze_s": worst("pre_freeze_s"),
        "per_side": per_side,
    }
