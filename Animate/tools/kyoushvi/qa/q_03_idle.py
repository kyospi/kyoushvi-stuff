# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Q-03 measurements: standing idle with life and one breathing per character (ROADMAP-10 Q-03, D-4).

Spec: docs/kyoushvi/specs/Q-03.md. Findings MOTION-10 and PRODUCT-08 (AUDIT-10.json).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/qa/q_03_idle.py --
        --root <checkout>   measure that checkout's add-on (or env Q_03_ROOT); default: this checkout
        --fps 24,30,60      frame rates to test (default 24,30,60)
        --seconds 12        idle clip length in seconds (default 12)
        --blend <file>      optional real character .blend (opened read-only, never saved)
        --work <folder>     scratch directory for synthetic characters (default: temp dir)

Prints one "METRICS <json>" line. All metrics are measured from the evaluated Blender pose, never from module
constants.
"""
import argparse
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from qa import invariants, metrics  # noqa: E402

FINGER_RE = re.compile(r"^(f_(index|middle|ring|pinky)|thumb)\.0[123]\.[LR]$")


def use_checkout(root):
    root = str(Path(root).resolve())
    loaded = sys.modules.get("setup_wizard")
    if loaded is not None and Path(loaded.__file__).resolve().parents[1] != Path(root):
        raise RuntimeError("setup_wizard already loaded from %s" % Path(loaded.__file__).resolve().parents[1])
    if root in sys.path:
        sys.path.remove(root)
    sys.path.insert(0, root)
    invariants.enable_addon()


def _signed_angle_axis(q, axis):
    """Signed rotation angle (degrees) of quaternion `q` projected onto unit `axis`."""
    q = q.normalized()
    if q.w < 0.0:
        q = -q
    vec = Vector((q.x, q.y, q.z))
    proj = vec.dot(axis)
    return math.degrees(2.0 * math.atan2(proj, q.w))


def _bone_name(rig, *candidates):
    for name in candidates:
        if name in rig.pose.bones:
            return name
    return None


def _sample_idle(scene, rig, start, end, fps):
    """Evaluate the rig at every frame in [start, end] and return time series of world & pose quantities."""
    frames = list(range(int(start), int(end) + 1))
    times = [(f - start) / float(fps) for f in frames]
    hip_name = _bone_name(rig, "DEF-spine", "hips", "torso")
    hips_ctrl = _bone_name(rig, "hips", "DEF-spine")
    chest_name = _bone_name(rig, "chest", "DEF-spine.003")
    chest_def = _bone_name(rig, "DEF-spine.003", "chest")
    head_name = _bone_name(rig, "head", "DEF-spine.006")
    fingers = sorted(b.name for b in rig.pose.bones if FINGER_RE.match(b.name))
    # Sideways travel in world metres: the rig's own x axis as the world sees it (a rig scaled or rotated by its
    # import, as FBX and PMX rigs are, would otherwise give armature units instead of cm)
    to_world = rig.matrix_world.to_3x3()
    side_world = (to_world @ Vector((1.0, 0.0, 0.0))).normalized()

    def sideways(delta):
        return (to_world @ delta).dot(side_world)

    # Capture rest orientation (at start with idle muted? No: relative to bone rest matrix_local in rig space)
    rest_q = {name: rig.pose.bones[name].bone.matrix_local.to_quaternion()
              for name in (hips_ctrl, chest_name, head_name) if name}
    rest_hip = rig.pose.bones[hip_name].bone.head_local.copy() if hip_name else Vector()

    hip_x, hip_tilt, chest_tilt, chest_pitch, chest_z, head_yaw = [], [], [], [], [], []
    finger_angles = {name: [] for name in fingers}
    pose_vectors = []
    hand_l = _bone_name(rig, "DEF-hand.L", "hand_ik.L")
    shoulder_l = _bone_name(rig, "DEF-upper_arm.L", "shoulder.L")
    foot_l = _bone_name(rig, "DEF-foot.L", "foot_ik.L")
    hand_to_shoulder, foot_pos = [], []
    # The hip joints' midpoint (the pelvis as the legs see it), sideways in rig space
    joints = [name for name in ("DEF-thigh.L", "DEF-thigh.R") if name in rig.pose.bones]
    rest_joints = (sum((rig.pose.bones[n].bone.head_local for n in joints), Vector()) / len(joints)
                   if len(joints) == 2 else None)
    joint_x = []

    for frame in frames:
        scene.frame_set(frame)
        pb = rig.pose.bones
        hx = sideways(pb[hip_name].matrix.translation - rest_hip) if hip_name else 0.0
        hip_x.append(hx)
        if rest_joints is not None:
            joint_x.append(sideways((pb[joints[0]].head + pb[joints[1]].head) / 2.0 - rest_joints))
        if hips_ctrl:
            dq = pb[hips_ctrl].matrix.to_quaternion() @ rest_q[hips_ctrl].inverted()
            ht = _signed_angle_axis(dq, Vector((0.0, 1.0, 0.0)))
        else:
            ht = 0.0
        hip_tilt.append(ht)
        if chest_name:
            dq_c = pb[chest_name].matrix.to_quaternion() @ rest_q[chest_name].inverted()
            ct = _signed_angle_axis(dq_c, Vector((0.0, 1.0, 0.0)))
            cp = _signed_angle_axis(dq_c, Vector((1.0, 0.0, 0.0)))
        else:
            ct = cp = 0.0
        chest_tilt.append(ct)
        chest_pitch.append(cp)
        chest_z.append((rig.matrix_world @ pb[chest_def].head).z if chest_def else 0.0)
        if head_name:
            dq_h = pb[head_name].matrix.to_quaternion() @ rest_q[head_name].inverted()
            hy = _signed_angle_axis(dq_h, Vector((0.0, 0.0, 1.0)))
        else:
            hy = 0.0
        head_yaw.append(hy)
        fvec = []
        for fname in fingers:
            ang = math.degrees(pb[fname].matrix_basis.to_quaternion().angle)
            finger_angles[fname].append(ang)
            fvec.append(ang)
        if hand_l and shoulder_l:
            hand_to_shoulder.append((rig.matrix_world @ pb[hand_l].head
                                     - rig.matrix_world @ pb[shoulder_l].head).length)
        if foot_l:
            foot_pos.append((rig.matrix_world @ pb[foot_l].head).copy())
        # Pose vector in cm / degrees for repeat detection (include each finger weighted by 1/sqrt(n) so 30
        # independent finger curls contribute without dominating the body pose)
        row = [hx * 100.0, ht, ct, cp, hy]
        if "shoulder.L" in pb:
            row.append(math.degrees(pb["shoulder.L"].matrix_basis.to_quaternion().angle))
        if fvec:
            scale = 1.0 / math.sqrt(len(fvec))
            row.extend(ang * scale for ang in fvec)
        pose_vectors.append(row)

    return {
        "frames": frames, "times": times, "hip_x": hip_x, "hip_tilt": hip_tilt,
        "chest_tilt": chest_tilt, "chest_pitch": chest_pitch, "chest_z": chest_z,
        "head_yaw": head_yaw, "finger_angles": finger_angles, "pose_vectors": pose_vectors,
        "hand_to_shoulder": hand_to_shoulder, "foot_pos": foot_pos, "joint_x": joint_x,
    }


def _detect_transfers(hip_x, times, fps):
    """Find weight transfers: monotonic moves between stance sides of at least 1.5 cm."""
    lo, hi = min(hip_x), max(hip_x)
    mid = 0.5 * (lo + hi)
    span_cm = (hi - lo) * 100.0
    if span_cm < 1.0:
        return [], [], span_cm
    # Track crossings of mid with 25% hysteresis
    band = 0.25 * (hi - lo)
    state = 1 if hip_x[0] >= mid else -1
    starts, shifts = [], []
    last_ext = hip_x[0]
    for i, x in enumerate(hip_x):
        if state == 1:
            last_ext = max(last_ext, x)
            if x < mid - band:
                # Backtrack to find start of transition (velocity drops below 10% of peak)
                j = i
                while j > 0 and hip_x[j - 1] > hip_x[j] + 1e-5:
                    j -= 1
                starts.append(times[j])
                # Find end of transition
                k = i
                while k + 1 < len(hip_x) and hip_x[k + 1] < hip_x[k] - 1e-5:
                    k += 1
                shifts.append(abs(hip_x[k] - hip_x[j]) * 100.0)
                state = -1
                last_ext = hip_x[k]
        else:
            last_ext = min(last_ext, x)
            if x > mid + band:
                j = i
                while j > 0 and hip_x[j - 1] < hip_x[j] - 1e-5:
                    j -= 1
                starts.append(times[j])
                k = i
                while k + 1 < len(hip_x) and hip_x[k + 1] > hip_x[k] + 1e-5:
                    k += 1
                shifts.append(abs(hip_x[k] - hip_x[j]) * 100.0)
                state = 1
                last_ext = hip_x[k]
    gaps = [round(b - a, 3) for a, b in zip(starts, starts[1:])]
    return starts, shifts, span_cm, gaps


def _detect_yaw_changes(head_yaw, times, fps, min_deg=5.0, window_s=10.0):
    """Detect distinct look-target transitions of >= min_deg within the first window_s seconds."""
    # Compute frame-to-frame yaw speed (deg/s)
    n = len(head_yaw)
    speeds = [0.0] + [abs(head_yaw[i] - head_yaw[i - 1]) * fps for i in range(1, n)]
    moving = [s > 3.0 for s in speeds]
    events = []
    i = 1
    while i < n:
        if not moving[i]:
            i += 1
            continue
        start_i = i - 1
        while i < n and (moving[i] or (i + 1 < n and moving[i + 1])):
            i += 1
        end_i = min(i, n - 1)
        if times[start_i] > window_s:
            break
        delta = abs(head_yaw[end_i] - head_yaw[start_i])
        if delta >= min_deg:
            events.append((times[start_i], times[end_i], round(delta, 2)))
    return events


def _inhale_shares(signal, times):
    """For each full breath cycle (trough -> peak -> trough), compute inhale fraction."""
    # Find local extrema with simple hysteresis
    amp = (max(signal) - min(signal)) / 2.0
    if amp < 1e-4:
        return []
    mid = 0.5 * (max(signal) + min(signal))
    # Segment above / below mid to find one peak per positive lobe and one trough per negative lobe
    troughs, peaks = [], []
    n = len(signal)
    i = 0
    while i < n:
        if signal[i] <= mid:
            j = i
            while j < n and signal[j] <= mid:
                j += 1
            best = min(range(i, j), key=lambda k: signal[k])
            troughs.append(best)
            i = j
        else:
            j = i
            while j < n and signal[j] > mid:
                j += 1
            best = max(range(i, j), key=lambda k: signal[k])
            peaks.append(best)
            i = j
    shares = []
    for t0, t1 in zip(troughs, troughs[1:]):
        inside = [p for p in peaks if t0 < p < t1]
        if not inside:
            continue
        p = max(inside, key=lambda k: signal[k])
        span = times[t1] - times[t0]
        if span > 1.0:
            shares.append((times[p] - times[t0]) / span)
    return shares


def _min_repeat_distance(pose_vectors, times, min_dt=2.0, max_dt=8.0):
    """Smallest Euclidean distance between pose vectors separated by [min_dt, max_dt] seconds (sample step ~0.2 s)."""
    # Subsample to ~5 Hz so O(N^2) is instant
    step = max(1, int(round(0.2 / max(times[1] - times[0], 1e-4)))) if len(times) > 1 else 1
    idxs = list(range(0, len(times), step))
    best = float("inf")
    best_pair = None
    for a_pos, i in enumerate(idxs):
        vi = pose_vectors[i]
        ti = times[i]
        for j in idxs[a_pos + 1:]:
            dt = times[j] - ti
            if dt < min_dt - 1e-6:
                continue
            if dt > max_dt + 1e-6:
                break
            vj = pose_vectors[j]
            d = math.sqrt(sum((x - y) ** 2 for x, y in zip(vi, vj)))
            if d < best:
                best = d
                best_pair = (round(ti, 2), round(times[j], 2), round(dt, 2))
    return (0.0 if best == float("inf") else round(best, 4)), best_pair


def _keyed_blinks(scene, rig, start, end, fps):
    """Seconds after `start` at which the eyes close (the blink slider above 0.5), after Magic with only Blinks on;
    [] when the character gets no blink keys. The idle is sampled before this runs."""
    from setup_wizard.kyoushvi import keyops, magic
    for part in magic.PARTS:
        setattr(scene, "ky_magic_" + part, part == "blinks")
    ok, _text = invariants.press("kyoushvi.magic")
    owned = {(item.data_path, item.index) for item in keyops.owned(rig, magic.FEATURES["blinks"])} if ok else set()
    curves = [curve for curve in keyops.fcurves(rig)
              if (curve.data_path, curve.array_index) in owned and len(curve.keyframe_points)]
    if not curves:
        return []
    found, shut = [], False
    for frame in range(int(start), int(end) + 1):
        closed = curves[0].evaluate(frame) > 0.5
        if closed and not shut:
            found.append((frame - start) / float(fps))
        shut = closed
    return found


def analyze_idle(scene, rig, fps, seconds=12.0):
    start = 1
    end = start + int(round(seconds * fps))
    scene.render.fps, scene.render.fps_base = int(fps), 1.0
    scene.frame_start, scene.frame_end = start, end
    scene.ky_chest_bounce = False
    scene.ky_idle_intensity = 1.0
    scene.ky_idle_breath = 4.0
    ok, text = invariants.press("kyoushvi.make_idle")
    if not ok:
        return {"error": text}
    for obj in scene.objects:
        if obj.type == "MESH":
            obj.hide_viewport = True
    s = _sample_idle(scene, rig, start, end, fps)
    # 10 s slice for ROADMAP 10 s criteria
    n10 = min(len(s["times"]), int(round(10.0 * fps)) + 1)
    hip_x_10 = s["hip_x"][:n10]
    times_10 = s["times"][:n10]
    res_t = _detect_transfers(s["hip_x"], s["times"], fps)
    if len(res_t) == 3:
        t_starts, t_shifts, span_cm = res_t
        t_gaps = []
    else:
        t_starts, t_shifts, span_cm, t_gaps = res_t
    hip_shift_10_cm = (max(hip_x_10) - min(hip_x_10)) * 100.0
    # The same on the hip joints' midpoint: the largest single transfer that starts within the first 10 s
    joint = {"shift_10s_cm": None, "transfer_shifts_cm": [], "transfer_max_10s_cm": None}
    if s["joint_x"]:
        joint_10 = s["joint_x"][:n10]
        found = _detect_transfers(s["joint_x"], s["times"], fps)
        starts, shifts = (found[0], found[1]) if len(found) >= 2 else ([], [])
        inside = [shift for at, shift in zip(starts, shifts) if at <= 10.0]
        joint = {"shift_10s_cm": round((max(joint_10) - min(joint_10)) * 100.0, 3),
                 "transfer_shifts_cm": [round(v, 3) for v in shifts],
                 "transfer_max_10s_cm": round(max(inside), 3) if inside else 0.0}
    inside_hips = [shift for at, shift in zip(t_starts, t_shifts) if at <= 10.0]
    hip_tilt_peak = max(abs(v) for v in s["hip_tilt"])
    # Check shoulders opposite hips at max hip tilt frame
    peak_i = max(range(len(s["hip_tilt"])), key=lambda k: abs(s["hip_tilt"][k]))
    shoulders_opposite = (s["hip_tilt"][peak_i] * s["chest_tilt"][peak_i] < -0.5) if hip_tilt_peak > 0.5 else False

    yaw_events = _detect_yaw_changes(s["head_yaw"], s["times"], fps, min_deg=5.0, window_s=10.0)
    yaw_starts = [e[0] for e in yaw_events]
    yaw_gaps = [round(b - a, 3) for a, b in zip(yaw_starts, yaw_starts[1:])]
    # Sync to the blinks as they end up keyed: Magic's Blinks part (only) is pressed after the idle, and the
    # times its blink slider closes (above 0.5) are read back from the evaluated curve
    blinks = _keyed_blinks(scene, rig, start, end, fps)
    blink_dists = [min(abs(t - b) for b in blinks) for t in yaw_starts] if blinks and yaw_starts else []

    shares = _inhale_shares(s["chest_pitch"], s["times"])
    inhale_mean = sum(shares) / len(shares) if shares else 0.0
    finger_ranges = {name: round(max(vals) - min(vals), 3) for name, vals in s["finger_angles"].items() if vals}
    finger_max = max(finger_ranges.values()) if finger_ranges else 0.0
    min_dist, best_pair = _min_repeat_distance(s["pose_vectors"], s["times"], min_dt=2.0, max_dt=8.0)

    # Breaths per minute over 6 s (same window as p0_invariants) and over full clip
    n6 = min(len(s["times"]), int(round(6.0 * fps)) + 1)
    bpm_6s = metrics.breaths_per_minute(s["chest_z"][:n6], s["times"][:n6])
    bpm_full = metrics.breaths_per_minute(s["chest_z"], s["times"])

    hand_drift_cm = ((max(s["hand_to_shoulder"]) - min(s["hand_to_shoulder"])) * 100.0
                     if s["hand_to_shoulder"] else 0.0)
    foot_drift_cm = (max((p - s["foot_pos"][0]).length for p in s["foot_pos"]) * 100.0
                     if s["foot_pos"] else 0.0)

    torso = rig.pose.bones.get("torso")
    torso_height = ((rig.matrix_world.to_3x3() @ Vector((0.0, 0.0, torso.bone.head_local.z))).length
                    if torso is not None else None)
    return {
        "torso_height_m": round(torso_height, 4) if torso_height is not None else None,
        "hip_shift_10s_cm": round(hip_shift_10_cm, 3),
        "hip_shift_full_cm": round(span_cm, 3),
        "transfer_count": len(t_starts),
        "transfer_starts_s": [round(t, 3) for t in t_starts],
        "transfer_shifts_cm": [round(v, 3) for v in t_shifts],
        "transfer_gaps_s": t_gaps,
        "transfer_max_10s_cm": round(max(inside_hips), 3) if inside_hips else 0.0,
        "hip_joints": joint,
        "hip_tilt_max_deg": round(hip_tilt_peak, 3),
        "chest_tilt_at_peak_deg": round(s["chest_tilt"][peak_i], 3),
        "shoulders_opposite": shoulders_opposite,
        "head_yaw_changes_5deg": len(yaw_events),
        "head_yaw_events": yaw_events,
        "look_gaps_s": yaw_gaps,
        "look_blink_max_s": round(max(blink_dists), 3) if blink_dists else None,
        "inhale_share": round(inhale_mean, 4),
        "inhale_shares": [round(v, 4) for v in shares],
        "finger_count": len(finger_ranges),
        "finger_curl_max_deg": round(finger_max, 3),
        "min_repeat_dist_8s": min_dist,
        "min_repeat_pair_s": best_pair,
        "bpm_6s": round(bpm_6s, 3),
        "bpm_full": round(bpm_full, 3),
        "ik_hand_shoulder_drift_cm": round(hand_drift_cm, 3),
        "foot_drift_cm": round(foot_drift_cm, 3),
        "times_10_end": round(times_10[-1], 3),
    }


def _breathing_tracks(rig):
    anim = rig.animation_data
    if anim is None:
        return []
    out = []
    for track in anim.nla_tracks:
        if track.name in ("Animate Idle", "Animate Magic") and len(track.strips):
            out.append(track.name)
    return out


def measure_one_breathing(work):
    """Q-03b (D-4): Idle + Magic in both orders give one breathing layer and one breath rate."""
    from setup_wizard.kyoushvi import magic
    clean = invariants.base_file(work, 30, seeded=False)
    out = {}
    for order in ("idle_then_magic", "magic_then_idle"):
        ctx = invariants.open_file(clean)
        scene, hero = ctx.scene, ctx.hero
        scene.frame_start, scene.frame_end = 1, 361
        scene.ky_chest_bounce = False
        for part in magic.PARTS:
            setattr(scene, "ky_magic_" + part, part == "breathing")
        if order == "idle_then_magic":
            ok1, t1 = invariants.press("kyoushvi.make_idle")
            ok2, t2 = invariants.press("kyoushvi.magic")
        else:
            ok1, t1 = invariants.press("kyoushvi.magic")
            ok2, t2 = invariants.press("kyoushvi.make_idle")
        tracks = _breathing_tracks(hero)
        for obj in scene.objects:
            if obj.type == "MESH":
                obj.hide_viewport = True
        frames = list(range(1, 362))
        times = [(f - 1) / 30.0 for f in frames]
        chest = metrics.bone_point(hero, "DEF-spine.003", "head")
        heights = [p[2] for p in metrics.sample(scene, frames, chest)]
        bpm = metrics.breaths_per_minute(heights, times)
        ok_u, tu = invariants.press("kyoushvi.undo_magic")
        tracks_after_undo = _breathing_tracks(hero)
        ok_c, tc = invariants.press("kyoushvi.clear_idle")
        tracks_after_clear = _breathing_tracks(hero)
        out[order] = {
            "ok": bool(ok1 and ok2 and ok_u and ok_c),
            "tracks": tracks,
            "bpm": round(bpm, 3),
            "tracks_after_undo_magic": tracks_after_undo,
            "tracks_after_clear_idle": tracks_after_clear,
            "notes": [t1, t2, tu, tc],
        }
    return out


def measure_seeded(work):
    clean = invariants.base_file(work, 30, seeded=False)
    runs = []
    for _ in range(2):
        ctx = invariants.open_file(clean)
        ctx.scene.frame_start, ctx.scene.frame_end = 1, 301
        ctx.scene.ky_chest_bounce = False
        invariants.press("kyoushvi.make_idle")
        poses = []
        for frame in (1, 60, 150, 240, 301):
            ctx.scene.frame_set(frame)
            poses.append([tuple(round(v, 5) for row in ctx.hero.pose.bones[n].matrix for v in row)
                          for n in ("torso", "hips", "chest", "head", "shoulder.L")])
        runs.append(poses)
    return runs[0] == runs[1]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.environ.get("Q_03_ROOT") or str(Path(__file__).resolve().parents[3]))
    parser.add_argument("--fps", default="24,30,60")
    parser.add_argument("--seconds", type=float, default=12.0)
    parser.add_argument("--blend", default="")
    parser.add_argument("--work", default="")
    args = parser.parse_args(argv)

    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="q03_idle_"))
    work.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("ANIMATE_CONFIG_DIR", str(work / "config"))
    use_checkout(args.root)

    if args.blend:
        bpy.ops.wm.open_mainfile(filepath=str(Path(args.blend).resolve()), load_ui=False)
        from setup_wizard.kyoushvi import character
        rig = character.current(bpy.context)
        if rig is None:
            raise RuntimeError("No Animate character in %s" % args.blend)
        fps = int(round(bpy.context.scene.render.fps / bpy.context.scene.render.fps_base))
        res = {"blend": Path(args.blend).name, "rig": rig.name, "fps": fps,
               "life": analyze_idle(bpy.context.scene, rig, fps, args.seconds)}
        print("METRICS " + json.dumps(res, sort_keys=True), flush=True)
        return

    invariants.build_characters(work)
    rates = [int(x) for x in args.fps.split(",") if x.strip()]
    by_fps = {}
    for fps in rates:
        clean = invariants.base_file(work, fps, seeded=False)
        ctx = invariants.open_file(clean)
        by_fps[str(fps)] = analyze_idle(ctx.scene, ctx.hero, fps, args.seconds)

    bpms = [by_fps[str(fps)]["bpm_6s"] for fps in rates]
    spread = ((max(bpms) / min(bpms) - 1.0) * 100.0) if min(bpms) > 0 else 999.0
    out = {
        "root": str(Path(args.root).resolve()),
        "by_fps": by_fps,
        "life_30": by_fps.get("30") or by_fps[str(rates[0])],
        "fps_invariance": {"bpm": {str(f): by_fps[str(f)]["bpm_6s"] for f in rates},
                           "spread_pct": round(spread, 3)},
        "one_breathing": measure_one_breathing(work),
        "seeded_identical": measure_seeded(work),
    }
    print("METRICS " + json.dumps(out, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
