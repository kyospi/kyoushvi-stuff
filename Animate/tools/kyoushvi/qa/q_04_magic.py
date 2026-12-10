# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-04 measurements: Magic overlap/easing as real polish and Make/Update Magic as a job (ROADMAP-10 Q-04, FIX.md).

Spec: docs/kyoushvi/specs/Q-04.md. Findings MOTION-11 and MOTION-V4 (AUDIT-10.json), S1-03 / FIX.md.

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_04_magic.py --
        --root <checkout>            add-on checkout to measure (or env Q_04_ROOT); default: this checkout
        --only ik,fk,dance,easing,job  scenarios to run (default: all)
        --frames 900                 frame count for the job tick-budget benchmark
        --blend <file>               optional real character .blend (read-only, never saved)
        --work <folder>              scratch directory for synthetic characters

Prints one "METRICS <json>" line. All metrics come from evaluated poses, F-curve fingerprints and wall-clock ticks.
"""
import argparse
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from qa import invariants, metrics  # noqa: E402


def use_checkout(root):
    root = str(Path(root).resolve())
    loaded = sys.modules.get("setup_wizard")
    if loaded is not None and Path(loaded.__file__).resolve().parents[1] != Path(root):
        raise RuntimeError("setup_wizard already loaded from %s" % Path(loaded.__file__).resolve().parents[1])
    if root in sys.path:
        sys.path.remove(root)
    sys.path.insert(0, root)
    invariants.enable_addon()


def _only(scene, *parts):
    from setup_wizard.kyoushvi import magic
    for part in magic.PARTS:
        setattr(scene, "ky_magic_" + part, part in parts)


def _hide_meshes(scene):
    for obj in scene.objects:
        if obj.type == "MESH":
            obj.hide_viewport = True


def _crossing_time(series, frames, level):
    """Interpolated frame where `series` first crosses `level` upward."""
    for i in range(1, len(series)):
        if series[i - 1] < level <= series[i]:
            span = series[i] - series[i - 1]
            frac = (level - series[i - 1]) / span if span > 1e-12 else 0.0
            return frames[i - 1] + frac * (frames[i] - frames[i - 1])
    return None


def _xcorr_lag(src, dst, max_lag=12):
    """Lag in samples (positive = dst later than src) maximizing correlation of first differences."""
    ds = [b - a for a, b in zip(src, src[1:])]
    dd = [b - a for a, b in zip(dst, dst[1:])]
    n = len(ds)
    scores = {}
    for lag in range(-max_lag, max_lag + 1):
        lo = max(0, -lag)
        hi = min(n, n - lag)
        if hi <= lo:
            continue
        scores[lag] = sum(ds[i] * dd[i + lag] for i in range(lo, hi))
    best = max(scores, key=scores.get)
    if best - 1 in scores and best + 1 in scores:
        y0, y1, y2 = scores[best - 1], scores[best], scores[best + 1]
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-12:
            return best + 0.5 * (y0 - y2) / denom
    return float(best)


def _key_ik_arm_move(rig, fps, start=1, interp="BEZIER"):
    """Smooth or linear IK hand motion: move out 0.5-1.5 s, hold 1.5-3.0 s, return 3.0-4.0 s, hold 4.0-5.5 s."""
    from setup_wizard.kyoushvi import keyops
    rig.pose.bones["upper_arm_parent.L"]["IK_FK"] = 0.0
    hand = rig.pose.bones["hand_ik.L"]
    hand.rotation_mode = "QUATERNION"
    times = (0.0, 0.5, 1.5, 3.0, 4.0, 5.5)
    frames = [start + round(t * fps) for t in times]
    # Move hand 0.22 m forward/up in bone-local Y/Z
    ys = (0.0, 0.0, -0.18, -0.18, 0.0, 0.0)
    zs = (0.0, 0.0, 0.16, 0.16, 0.0, 0.0)
    loc = hand.path_from_id("location")
    keyops.write(rig, None, loc, 0, frames, [0.0] * len(frames), interpolation=interp)
    keyops.write(rig, None, loc, 1, frames, list(ys), interpolation=interp)
    keyops.write(rig, None, loc, 2, frames, list(zs), interpolation=interp)
    rot = hand.path_from_id("rotation_quaternion")
    angles = (0.0, 0.0, 30.0, 30.0, 0.0, 0.0)
    qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in angles]
    for idx in range(4):
        keyops.write(rig, None, rot, idx, frames, [q[idx] for q in qs], interpolation=interp)


def measure_ik(work):
    """MOTION-11: IK arms hand lag at 24, 30, 60 fps + hold residual + outside range."""
    from setup_wizard.kyoushvi import keyops
    by_fps = {}
    for fps in (24, 30, 60):
        clean = invariants.base_file(work, fps, seeded=False)
        ctx = invariants.open_file(clean)
        scene, hero = ctx.scene, ctx.hero
        start, end = 1, 1 + int(round(6.0 * fps))
        scene.frame_start, scene.frame_end = start, end
        _key_ik_arm_move(hero, fps, start=start, interp="BEZIER")
        _hide_meshes(scene)
        # Also key a frame outside range to verify outside-range untouched
        out_frame = end + 10
        frames = list(range(start, end + 1))
        reader = metrics.bone_point(hero, "DEF-hand.L", "head")
        before = [Vector(p) for p in metrics.sample(scene, frames, reader)]
        scene.frame_set(out_frame)
        out_before = Vector(reader(out_frame))
        fp_before = keyops.fingerprint(hero)

        _only(scene, "overlap")
        scene.ky_magic_strength = 1.0
        ok, text = invariants.press("kyoushvi.magic")
        after = [Vector(p) for p in metrics.sample(scene, frames, reader)]
        scene.frame_set(out_frame)
        out_after = Vector(reader(out_frame))
        fp_after = keyops.fingerprint(hero)

        # Measure displacement along travel vector during rise (0.4 s .. 2.0 s)
        d0 = before[int(round(0.4 * fps))]
        d1 = before[int(round(1.6 * fps))]
        axis = (d1 - d0).normalized()
        s_src = [(p - d0).dot(axis) for p in before]
        s_dst = [(p - d0).dot(axis) for p in after]
        lo_i, hi_i = int(round(0.4 * fps)), int(round(2.2 * fps))
        half = 0.5 * (d1 - d0).length
        t_src = _crossing_time(s_src[lo_i:hi_i], frames[lo_i:hi_i], half)
        t_dst = _crossing_time(s_dst[lo_i:hi_i], frames[lo_i:hi_i], half)
        cross_lag = (t_dst - t_src) if (t_src is not None and t_dst is not None) else 0.0
        xcorr = _xcorr_lag(s_src[lo_i:hi_i], s_dst[lo_i:hi_i], max_lag=int(round(0.4 * fps)))
        # Hold residual in 2.2..2.8 s (well inside the 1.5..3.0 s hold)
        h_lo, h_hi = int(round(2.2 * fps)), int(round(2.8 * fps))
        hold_mm = max((a - b).length for a, b in zip(before[h_lo:h_hi], after[h_lo:h_hi])) * 1000.0
        outside_mm = (out_after - out_before).length * 1000.0
        by_fps[str(fps)] = {
            "ok": ok, "lag_frames_crossing": round(cross_lag, 3),
            "lag_frames_xcorr": round(xcorr, 3),
            "lag_seconds_crossing": round(cross_lag / fps, 4),
            "lag_seconds_xcorr": round(xcorr / fps, 4),
            "hold_residual_mm": round(hold_mm, 3),
            "outside_mm": round(outside_mm, 4),
            "own_curves_unchanged": fp_before == fp_after,
            "note": text,
        }
    return {
        "by_fps": by_fps,
        "lag_frames_30": by_fps["30"]["lag_frames_crossing"],
        "lag_seconds": {k: v["lag_seconds_crossing"] for k, v in by_fps.items()},
        "outside_mm": max(v["outside_mm"] for v in by_fps.values()),
    }


def measure_fk_sparse(work):
    """MOTION-V4 sparse stiff animation: >= 2 frames hand lag, capped degrees, 0 in hold, own curves bit-identical."""
    from setup_wizard.kyoushvi import keyops
    clean = invariants.base_file(work, 30, seeded=False)
    ctx = invariants.open_file(clean)
    scene, hero = ctx.scene, ctx.hero
    scene.frame_start, scene.frame_end = 1, 180
    hero.pose.bones["upper_arm_parent.L"]["IK_FK"] = 1.0
    for name, deg in (("upper_arm_fk.L", 60.0), ("forearm_fk.L", 30.0), ("hand_fk.L", 20.0)):
        bone = hero.pose.bones[name]
        bone.rotation_mode = "QUATERNION"
        path = bone.path_from_id("rotation_quaternion")
        frames = [1, 20, 40, 180]
        qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in (0.0, deg, 0.0, 0.0)]
        for idx in range(4):
            keyops.write(hero, None, path, idx, frames, [q[idx] for q in qs], interpolation="LINEAR")
    _hide_meshes(scene)
    frames = list(range(1, 181))
    hand_read = metrics.bone_point(hero, "DEF-hand.L", "head")
    before_pos = [Vector(p) for p in metrics.sample(scene, frames, hand_read)]
    before_rot = {}
    for name in ("upper_arm_fk.L", "forearm_fk.L", "hand_fk.L"):
        before_rot[name] = []
    for f in frames:
        scene.frame_set(f)
        for name in before_rot:
            before_rot[name].append(hero.pose.bones[name].matrix_basis.to_quaternion().copy())
    fp_before = keyops.fingerprint(hero)

    _only(scene, "overlap")
    scene.ky_magic_strength = 1.0
    ok, text = invariants.press("kyoushvi.magic")
    after_pos = [Vector(p) for p in metrics.sample(scene, frames, hand_read)]
    after_rot = {name: [] for name in before_rot}
    for f in frames:
        scene.frame_set(f)
        for name in after_rot:
            after_rot[name].append(hero.pose.bones[name].matrix_basis.to_quaternion().copy())
    fp_after = keyops.fingerprint(hero)

    axis = (before_pos[19] - before_pos[0]).normalized()
    s_src = [(p - before_pos[0]).dot(axis) for p in before_pos]
    s_dst = [(p - before_pos[0]).dot(axis) for p in after_pos]
    half = 0.5 * (before_pos[19] - before_pos[0]).length
    t_src = _crossing_time(s_src[:25], frames[:25], half)
    t_dst = _crossing_time(s_dst[:35], frames[:35], half)
    lag_cross = (t_dst - t_src) if (t_src is not None and t_dst is not None) else 0.0
    lag_xcorr = _xcorr_lag(s_src[:55], s_dst[:55], max_lag=10)
    max_deg = max(math.degrees(a.rotation_difference(b).angle)
                  for name in before_rot for a, b in zip(before_rot[name], after_rot[name]))
    hold_deg = max(math.degrees(a.rotation_difference(b).angle)
                   for name in before_rot for a, b in zip(before_rot[name][80:150], after_rot[name][80:150]))
    return {
        "ok": ok, "lag_frames": round(lag_cross, 3), "lag_frames_xcorr": round(lag_xcorr, 3),
        "max_deg": round(max_deg, 3), "hold_deg": round(hold_deg, 4),
        "own_curves_unchanged": fp_before == fp_after, "note": text,
    }


def _build_copied_dance(work, every_frame=True):
    """Build Twin dancing at 128 BPM with sharp arm beats + a hand-on-hip hold, then Copy Motion onto Hero."""
    from setup_wizard.kyoushvi import character, keyops
    clean = invariants.base_file(work, 30, seeded=False)
    ctx = invariants.open_file(clean)
    scene, hero, twin = ctx.scene, ctx.hero, ctx.twin
    fps = 30
    start, end = 1, 180
    scene.frame_start, scene.frame_end = start, end
    scene.ky_bounce_follow = False
    scene.ky_bounce_bpm = 128.0
    scene.ky_chest_bounce = False
    character.pick(bpy.context, twin)
    invariants.press("kyoushvi.make_bounce")
    # Put Twin's left arm in FK with 128 BPM hits (period 0.46875 s = 14.0625 frames) during 0..3.3 s,
    # then a held hand-near-hip pose during 3.6..5.2 s
    twin.pose.bones["upper_arm_parent.L"]["IK_FK"] = 1.0
    beat_period = 60.0 / 128.0
    # Dense frames on Twin
    frames = list(range(start, end + 1))
    ua_angles, fa_angles, ha_angles = [], [], []
    for f in frames:
        t = (f - start) / float(fps)
        if t < 3.3:
            phase = (t / beat_period) * 2.0 * math.pi
            ua_angles.append(35.0 * math.sin(phase))
            fa_angles.append(45.0 * math.sin(phase + 0.3))
            ha_angles.append(25.0 * math.sin(phase + 0.5))
        elif t < 3.6:
            u = (t - 3.3) / 0.3
            u = u * u * (3.0 - 2.0 * u)
            ua_angles.append(35.0 * math.sin(3.3 / beat_period * 2.0 * math.pi) * (1.0 - u) + 15.0 * u)
            fa_angles.append(45.0 * math.sin(3.3 / beat_period * 2.0 * math.pi + 0.3) * (1.0 - u) + 55.0 * u)
            ha_angles.append(25.0 * math.sin(3.3 / beat_period * 2.0 * math.pi + 0.5) * (1.0 - u) + 10.0 * u)
        else:
            ua_angles.append(15.0)
            fa_angles.append(55.0)
            ha_angles.append(10.0)
    for name, series in (("upper_arm_fk.L", ua_angles), ("forearm_fk.L", fa_angles), ("hand_fk.L", ha_angles)):
        bone = twin.pose.bones[name]
        bone.rotation_mode = "QUATERNION"
        path = bone.path_from_id("rotation_quaternion")
        qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in series]
        for idx in range(4):
            keyops.write(twin, None, path, idx, frames, [q[idx] for q in qs])
    # Copy Motion onto Hero
    character.pick(bpy.context, hero)
    scene.ky_copy_source = twin
    if hasattr(scene, "ky_keys_every_frame"):
        scene.ky_keys_every_frame = bool(every_frame)
    ok_c, text_c = invariants.press("kyoushvi.copy_motion")
    if not ok_c:
        raise RuntimeError("copy_motion failed: %s" % text_c)
    return ctx


def _speed_peaks(points, fps, lo, hi):
    """Frame indices (relative to lo) of local maxima of hand speed."""
    speeds = [(points[i] - points[i - 1]).length * fps for i in range(1, len(points))]
    thresh = 0.35 * max(speeds[lo:hi]) if hi > lo else 0.0
    peaks = []
    for i in range(max(lo, 1), min(hi, len(speeds) - 1)):
        if speeds[i] >= speeds[i - 1] and speeds[i] > speeds[i + 1] and speeds[i] >= thresh:
            peaks.append(i)
    return peaks


def measure_dance(work):
    """MOTION-V4: copied 128 BPM dance speed extremes within +-1 frame, hold hand-to-hip <= 5 mm, dense unchanged."""
    from setup_wizard.kyoushvi import keyops
    out = {}
    for label, every_frame in (("dense", True), ("thinned", False)):
        ctx = _build_copied_dance(work, every_frame=every_frame)
        scene, hero = ctx.scene, ctx.hero
        _hide_meshes(scene)
        frames = list(range(1, 181))
        hand_r = metrics.bone_point(hero, "DEF-hand.L", "head")
        hip_r = metrics.bone_point(hero, "DEF-spine", "head")
        before_hand = [Vector(p) for p in metrics.sample(scene, frames, hand_r)]
        before_hip = [Vector(p) for p in metrics.sample(scene, frames, hip_r)]
        fp_before = keyops.fingerprint(hero)

        _only(scene, "overlap", "easing")
        scene.ky_magic_strength = 1.0
        ok, text = invariants.press("kyoushvi.magic")
        after_hand = [Vector(p) for p in metrics.sample(scene, frames, hand_r)]
        after_hip = [Vector(p) for p in metrics.sample(scene, frames, hip_r)]
        fp_after = keyops.fingerprint(hero)

        peaks_before = _speed_peaks(before_hand, 30, 5, 95)
        peaks_after = _speed_peaks(after_hand, 30, 5, 95)
        shifts = [min(abs(pa - pb) for pa in peaks_after) for pb in peaks_before] if peaks_after else [99]
        # Hold region: 4.0..5.0 s -> frames 120..150 (indices 119..149)
        diffs_mm = [abs((after_hand[i] - after_hip[i]).length - (before_hand[i] - before_hip[i]).length) * 1000.0
                    for i in range(120, 150)]
        out[label] = {
            "ok": ok, "peaks_before": len(peaks_before), "peaks_after": len(peaks_after),
            "speed_extreme_max_shift_frames": max(shifts) if shifts else 0,
            "hold_hand_hip_diff_mm": round(max(diffs_mm), 3),
            "curves_bit_identical": fp_before == fp_after,
            "note": text,
        }
    return {
        "dense": out["dense"], "thinned": out["thinned"],
        "speed_extreme_max_shift_frames": max(out["dense"]["speed_extreme_max_shift_frames"],
                                              out["thinned"]["speed_extreme_max_shift_frames"]),
        "hold_hand_hip_diff_mm": max(out["dense"]["hold_hand_hip_diff_mm"],
                                     out["thinned"]["hold_hand_hip_diff_mm"]),
        "curves_bit_identical": out["dense"]["curves_bit_identical"] and out["thinned"]["curves_bit_identical"],
    }


def measure_easing(work):
    """MOTION-11: easing slows constant-velocity moves into stops (both LINEAR and VECTOR Bezier; FK and IK)."""
    from setup_wizard.kyoushvi import keyops
    out = {}
    for kind, interp in (("fk_linear", "LINEAR"), ("fk_bezier_vector", "BEZIER"), ("ik_linear", "LINEAR")):
        clean = invariants.base_file(work, 30, seeded=False)
        ctx = invariants.open_file(clean)
        scene, hero = ctx.scene, ctx.hero
        scene.frame_start, scene.frame_end = 1, 150
        if kind.startswith("fk"):
            hero.pose.bones["upper_arm_parent.L"]["IK_FK"] = 1.0
            bone = hero.pose.bones["upper_arm_fk.L"]
            bone.rotation_mode = "QUATERNION"
            path = bone.path_from_id("rotation_quaternion")
            frames_k = [1, 15, 45, 120]
            qs = [Quaternion((1.0, 0.0, 0.0), math.radians(a)) for a in (0.0, 0.0, 60.0, 60.0)]
            for idx in range(4):
                curve = keyops.write(hero, None, path, idx, frames_k, [q[idx] for q in qs], interpolation=interp)
                if interp == "BEZIER":
                    # Flatten handles to VECTOR so speed is constant into the stop despite BEZIER interpolation
                    c = keyops.find_fcurve(hero, path, idx)
                    for pt in c.keyframe_points:
                        pt.handle_left_type = pt.handle_right_type = "VECTOR"
                    c.update()
            _ = curve
        else:
            _key_ik_arm_move(hero, 30, start=1, interp="LINEAR")
        # Also key foot_ik.L linearly to verify feet are never touched
        foot = hero.pose.bones["foot_ik.L"]
        keyops.write(hero, None, foot.path_from_id("location"), 1, [1, 15, 45, 120], [0.0, 0.0, 0.2, 0.2],
                     interpolation="LINEAR")
        _hide_meshes(scene)
        frames = list(range(1, 151))
        hand_r = metrics.bone_point(hero, "DEF-hand.L", "head")
        foot_r = metrics.bone_point(hero, "DEF-foot.L", "head")
        before_hand = [Vector(p) for p in metrics.sample(scene, frames, hand_r)]
        before_foot = [Vector(p) for p in metrics.sample(scene, frames, foot_r)]

        _only(scene, "easing")
        scene.ky_magic_strength = 1.0
        ok, text = invariants.press("kyoushvi.magic")
        after_hand = [Vector(p) for p in metrics.sample(scene, frames, hand_r)]
        after_foot = [Vector(p) for p in metrics.sample(scene, frames, foot_r)]

        # Stop is at frame 45 (index 44). Measure speed in last 3 frames before stop (indices 41..44)
        stop_i = 44
        spd_before = sum((before_hand[i] - before_hand[i - 1]).length for i in range(stop_i - 2, stop_i + 1)) / 3.0
        spd_after = sum((after_hand[i] - after_hand[i - 1]).length for i in range(stop_i - 2, stop_i + 1)) / 3.0
        ratio = spd_after / spd_before if spd_before > 1e-9 else 1.0
        # Hold value accuracy (frames 50..85: inside the 1.5..3.0 s hold before the 3.0 s return move)
        hold_err_mm = max((a - b).length for a, b in zip(before_hand[50:85], after_hand[50:85])) * 1000.0
        foot_err_mm = max((a - b).length for a, b in zip(before_foot, after_foot)) * 1000.0
        # Step response of the move projected onto travel direction (up to end of hold at frame 85)
        d0, d1 = before_hand[14], before_hand[44]
        axis = (d1 - d0).normalized()
        times = [(f - 1) / 30.0 for f in frames]
        proj = [(p - d0).dot(axis) for p in after_hand]
        sr = metrics.step_response(times[10:85], proj[10:85], step_time=(15 - 1) / 30.0,
                                   start=0.0, final=(d1 - d0).length)
        out[kind] = {
            "ok": ok, "arrival_speed_ratio": round(ratio, 4),
            "hold_err_mm": round(hold_err_mm, 4), "foot_err_mm": round(foot_err_mm, 4),
            "overshoot": round(sr.overshoot, 4), "settle_s": round(sr.settle, 4), "note": text,
        }
    return {
        "cases": out,
        "arrival_ratio_fk": out["fk_linear"]["arrival_speed_ratio"],
        "arrival_ratio_fk_bezier": out["fk_bezier_vector"]["arrival_speed_ratio"],
        "arrival_ratio_ik": out["ik_linear"]["arrival_speed_ratio"],
    }


def _full_state(ctx):
    """invariants.snapshot plus bpy.data.actions names, bone collections and rig custom property keys."""
    hero = ctx.hero
    colls = {c.name: sorted(b.name for b in c.bones) for c in hero.data.collections}
    face_drivers = {}
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data.shape_keys and obj.data.shape_keys.animation_data:
            face_drivers[obj.name] = len(obj.data.shape_keys.animation_data.drivers)
    return {
        "snap": invariants.snapshot(ctx),
        "actions": sorted(a.name for a in bpy.data.actions),
        "collections": colls,
        "face_drivers": face_drivers,
        "rig_keys": sorted(k for k in hero.keys() if k != "_RNA_UI"),
    }


def _diff_state(ctx, before, after):
    changes, _owned = invariants.compare(ctx, before["snap"], after["snap"])
    diffs = {k: v[:3] for k, v in changes.items() if v}
    if before["actions"] != after["actions"]:
        diffs["actions"] = (before["actions"], after["actions"])
    if before["collections"] != after["collections"]:
        diffs["collections"] = (before["collections"], after["collections"])
    if before["face_drivers"] != after["face_drivers"]:
        diffs["face_drivers"] = (before["face_drivers"], after["face_drivers"])
    if before["rig_keys"] != after["rig_keys"]:
        diffs["rig_keys"] = (before["rig_keys"], after["rig_keys"])
    return diffs


def measure_job(work, n_frames=900):
    """Q-04a: 900-frame tick budget + Esc at every phase leaves every hash unchanged."""
    from setup_wizard.kyoushvi import jobs, magic
    clean = invariants.base_file(work, 30, seeded=False)
    ctx = invariants.open_file(clean)
    scene, hero = ctx.scene, ctx.hero
    scene.frame_start, scene.frame_end = 1, n_frames
    _key_ik_arm_move(hero, 30, start=1, interp="LINEAR")

    if not hasattr(magic, "magic_job"):
        started = time.perf_counter()
        ok, text = invariants.press("kyoushvi.magic")
        elapsed = time.perf_counter() - started
        return {"has_job": False, "ok": ok, "seconds": round(elapsed, 3),
                "longest_step_s": round(elapsed, 3), "steps": 1, "esc_phases": {}, "note": text}

    # 1. Tick budget over n_frames
    job = magic.magic_job(bpy.context, hero, 1, n_frames)
    runner = jobs.begin(job, undo=False, log=True)
    started = time.perf_counter()
    longest = 0.0
    longest_text = ""
    longest_magic = 0.0
    longest_magic_text = ""
    step_times = []
    steps = 0
    phases = []
    overflows = 0
    while runner.running:
        before_text = runner.text
        t0 = time.perf_counter()
        runner.tick(0.0)
        dt = time.perf_counter() - t0
        steps += 1
        step_times.append(dt)
        if dt > longest:
            longest = dt
            longest_text = before_text or runner.text
        # Steps owned by magic.py itself (sway_spring's collider/preroll and chest_bounce's post-loop write are
        # G-spring's sub-generators, measured separately too)
        if "colliders" not in (before_text or "") and "chest frame 900" not in (before_text or ""):
            if dt > longest_magic:
                longest_magic = dt
                longest_magic_text = before_text or runner.text
        phase = (runner.text or "").split("frame")[0].strip()
        if phase and (not phases or phases[-1] != phase):
            phases.append(phase)
        if runner.total > 0 and runner.done > runner.total:
            overflows += 1
    total_s = time.perf_counter() - started
    step_times.sort()
    p99_step = step_times[int(0.99 * (len(step_times) - 1))] if step_times else 0.0

    # 2. Esc at every phase (fresh rig with unfiled pinyin bone and NO face sliders!)
    esc_phases = {}
    # (phase name, text in the status line, at its n-th step, keys per write step): "saving batch" stops between
    # two of the batches the hair keys are written in (tiny batches, so there are several), after some committed
    targets = (("reading", "reading", 1, None), ("overlap", "overlap", 1, None), ("chest", "chest", 1, None),
               ("hair", "hair", 1, None), ("writing hair keys", "writing hair", 2, 200),
               ("saving batch", "saving keys", 6, 200), ("thinning", "thinning", 1, None))
    batch_size = magic.SPRING_KEYS_STEP if hasattr(magic, "SPRING_KEYS_STEP") else None
    for want, word, nth, keys_step in targets:
        if batch_size is not None:
            magic.SPRING_KEYS_STEP = keys_step or batch_size
        ctx2 = invariants.open_file(clean)
        scene2, hero2 = ctx2.scene, ctx2.hero
        scene2.frame_start, scene2.frame_end = 1, 90
        _key_ik_arm_move(hero2, 30, start=1, interp="LINEAR")
        # Remove face sliders so blinks must set them up; add unfiled pinyin hair bone
        invariants.press("kyoushvi.face_remove")
        bpy.context.view_layer.objects.active = hero2
        bpy.ops.object.mode_set(mode="EDIT")
        edit = hero2.data.edit_bones
        parent = edit["head"]
        for bname in ("Bn_houfa_01", "Bn_houfa_02"):
            b = edit.new(bname)
            b.head = parent.tail + Vector((0.0, 0.06, -0.02)) if parent.name == "head" else parent.tail
            b.tail = b.head + Vector((0.0, 0.02, -0.08))
            b.parent = parent
            parent = b
        bpy.ops.object.mode_set(mode="OBJECT")
        ctx2.refresh()
        state_before = _full_state(ctx2)
        job2 = magic.magic_job(bpy.context, hero2, 1, 90)
        r2 = jobs.begin(job2, undo=False, log=True)
        hit, seen = False, 0
        while r2.running:
            r2.tick(0.0)
            if word in (r2.text or "").lower():
                seen += 1
                if seen >= nth:
                    hit = True
                    break
        t_esc = time.perf_counter()
        if r2.running:
            r2.cancel("Esc")
        esc_ms = (time.perf_counter() - t_esc) * 1000.0
        diffs = _diff_state(ctx2, state_before, _full_state(ctx2))
        esc_phases[want] = {"hit": hit, "state": r2.state, "esc_ms": round(esc_ms, 2), "diffs": diffs}
    if batch_size is not None:
        magic.SPRING_KEYS_STEP = batch_size

    return {
        "has_job": True, "state": runner.state, "seconds": round(total_s, 3),
        "steps": steps, "longest_step_s": round(longest, 4), "longest_text": longest_text,
        "longest_magic_step_s": round(longest_magic, 4), "longest_magic_text": longest_magic_text,
        "p99_step_s": round(p99_step, 4),
        "phases": phases, "progress_overflows": overflows, "esc_phases": esc_phases,
    }


def measure_blend(blend_path):
    """Real harness character (read-only): IK arm lag + Magic job time & longest step."""
    from setup_wizard.kyoushvi import character, jobs, keyops, magic
    bpy.ops.wm.open_mainfile(filepath=str(Path(blend_path).resolve()), load_ui=False)
    scene = bpy.context.scene
    rig = character.current(bpy.context)
    if rig is None:
        raise RuntimeError("No Animate character in %s" % blend_path)
    fps = int(round(scene.render.fps / scene.render.fps_base))
    start, end = 1, 1 + int(round(4.0 * fps))
    scene.frame_start, scene.frame_end = start, end
    if "hand_ik.L" in rig.pose.bones and "upper_arm_parent.L" in rig.pose.bones:
        _key_ik_arm_move(rig, fps, start=start, interp="LINEAR")
    _hide_meshes(scene)
    fp_before = keyops.fingerprint(rig)
    hand_name = "DEF-hand.L" if "DEF-hand.L" in rig.pose.bones else "hand_ik.L"
    frames = list(range(start, end + 1))
    reader = metrics.bone_point(rig, hand_name, "head")
    before = [Vector(p) for p in metrics.sample(scene, frames, reader)]
    t0 = time.perf_counter()
    if hasattr(magic, "magic_job"):
        runner = jobs.begin(magic.magic_job(bpy.context, rig, start, end), undo=False, log=True)
        longest = longest_magic = 0.0
        longest_text = longest_magic_text = ""
        steps = 0
        while runner.running:
            before_text = runner.text or ""
            s0 = time.perf_counter()
            runner.tick(0.0)
            dt = time.perf_counter() - s0
            steps += 1
            if dt > longest:
                longest, longest_text = dt, before_text
            # as in measure_job: sway_spring's collider set-up and chest_bounce's write after its last frame are
            # G-spring's sub-generators, not steps of magic.py
            if "colliders" not in before_text and "chest frame %d" % end not in before_text and dt > longest_magic:
                longest_magic, longest_magic_text = dt, before_text
        ok = runner.state == "FINISHED"
    else:
        ok, _text = invariants.press("kyoushvi.magic")
        longest = longest_magic = time.perf_counter() - t0
        longest_text = longest_magic_text = "kyoushvi.magic"
        steps = 1
    elapsed = time.perf_counter() - t0
    after = [Vector(p) for p in metrics.sample(scene, frames, reader)]
    d0 = before[int(round(0.4 * fps))]
    d1 = before[int(round(1.6 * fps))]
    axis = (d1 - d0).normalized() if (d1 - d0).length > 1e-6 else Vector((0, 1, 0))
    lo_i, hi_i = int(round(0.4 * fps)), int(round(2.2 * fps))
    s_src = [(p - d0).dot(axis) for p in before]
    s_dst = [(p - d0).dot(axis) for p in after]
    t_src = _crossing_time(s_src[lo_i:hi_i], frames[lo_i:hi_i], 0.5 * (d1 - d0).length)
    t_dst = _crossing_time(s_dst[lo_i:hi_i], frames[lo_i:hi_i], 0.5 * (d1 - d0).length)
    lag = (t_dst - t_src) if (t_src is not None and t_dst is not None) else 0.0
    ok_u, _tu = invariants.press("kyoushvi.undo_magic")
    fp_undone = keyops.fingerprint(rig)
    return {
        "blend": Path(blend_path).name, "rig": rig.name, "fps": fps, "frames": end - start + 1,
        "ok": ok and ok_u, "seconds": round(elapsed, 3), "steps": steps,
        "longest_step_s": round(longest, 4), "longest_text": longest_text,
        "longest_magic_step_s": round(longest_magic, 4), "longest_magic_text": longest_magic_text,
        "ik_lag_frames": round(lag, 3),
        "ik_lag_seconds": round(lag / fps, 4), "undo_exact": fp_before == fp_undone,
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.environ.get("Q_04_ROOT") or str(Path(__file__).resolve().parents[3]))
    parser.add_argument("--only", default="ik,fk,dance,easing,job")
    parser.add_argument("--frames", type=int, default=900)
    parser.add_argument("--blend", default="")
    parser.add_argument("--work", default="")
    args = parser.parse_args(argv)

    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="q04_magic_"))
    work.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
    use_checkout(args.root)

    if args.blend:
        print("METRICS " + json.dumps(measure_blend(args.blend), sort_keys=True), flush=True)
        return

    invariants.build_characters(work)
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    out = {"root": str(Path(args.root).resolve())}
    if "ik" in only:
        out["ik"] = measure_ik(work)
    if "fk" in only:
        out["fk"] = measure_fk_sparse(work)
    if "dance" in only:
        out["dance"] = measure_dance(work)
    if "easing" in only:
        out["easing"] = measure_easing(work)
    if "job" in only:
        out["job"] = measure_job(work, n_frames=args.frames)
    print("METRICS " + json.dumps(out, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
