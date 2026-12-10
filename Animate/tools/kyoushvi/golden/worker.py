# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Headless Blender worker for the P0-05 golden suite.

Invoked by tools/kyoushvi/golden/build.py inside an isolated Blender 5.2 process
(--background --factory-startup, isolated BLENDER_USER_CONFIG / BLENDER_USER_SCRIPTS,
never writing userpref.blend and never saving over harness or user .blend files).

    blender --background --factory-startup --python-exit-code 1 --python tools/kyoushvi/golden/worker.py -- \\
        --job <job.json>
"""
import argparse
import json
import math
import os
import random
import sys
import tempfile
import traceback
import wave
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _parse_args():
    tail = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Build P0-05 golden scenes and per-frame metrics in Blender.")
    parser.add_argument("--job", required=True, help="JSON job specification written by build.py")
    return parser.parse_args(tail)


ARGS = _parse_args()
JOB = json.loads(Path(ARGS.job).read_text(encoding="utf-8"))
CHECKOUT = Path(JOB.get("repo_root") or REPO_ROOT).resolve()

# Load setup_wizard strictly from this checkout (never from the installed junction).
_real_root = os.path.realpath(str(CHECKOUT))
sys.path[:] = [_real_root] + [
    entry for entry in sys.path
    if entry != _real_root and not (
        entry and os.path.isfile(os.path.join(entry, "setup_wizard", "__init__.py"))
        and os.path.realpath(entry) != _real_root
    )
]
_tests_dir = str(CHECKOUT / "tests" / "kyoushvi")
if _tests_dir not in sys.path:
    sys.path.append(_tests_dir)

import addon_utils  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Quaternion, Vector  # noqa: E402

from tools.kyoushvi.golden import common  # noqa: E402
from tools.kyoushvi.qa import metrics  # noqa: E402


def _reraise(error):
    raise error


addon_utils.enable("setup_wizard", default_set=False, handle_error=_reraise)
import setup_wizard  # noqa: E402
from setup_wizard.kyoushvi import (  # noqa: E402
    anim_utils,
    bounce,
    copy_motion,
    face_sliders,
    jobs,
    lipsync,
    lyrics,
    performance_mode as pm,
    sway_spring,
    walk_generator,
)
import vowel_synth  # noqa: E402

ADDON_ORIGIN = os.path.dirname(os.path.realpath(setup_wizard.__file__))
ORIGIN_OK, ORIGIN_DETAIL = common.verify_addon_origin(ADDON_ORIGIN, CHECKOUT)
if not ORIGIN_OK:
    raise RuntimeError("Golden worker loaded wrong add-on origin: %s" % ORIGIN_DETAIL)

# Fixed 10-second romaji phrase with multiple m/b/p lip closures for deterministic lipsync goldens.
LIPSYNC_TEXT = (
    "sakura no hana ga mau yoru ni\n"
    "kimi to aruita michi wo omoidasu\n"
    "kaze ni fukarete mabushii asa\n"
    "mune no oku ni hibiku uta wo\n"
    "boku to kimi de mata utaou\n"
)
LIPSYNC_SEED = 105


def _find_rig(scene, prefer_name=None):
    rigs = pm.find_characters(scene)
    if prefer_name:
        for rig in rigs:
            if rig.name == prefer_name:
                return rig
    if rigs:
        return rigs[0]
    armatures = [obj for obj in scene.objects if obj.type == "ARMATURE"]
    if armatures:
        return armatures[0]
    raise RuntimeError("No character armature found in scene")


def _select_only(scene, rig):
    bpy.context.view_layer.objects.active = rig
    for obj in scene.objects:
        obj.select_set(obj == rig)
    if hasattr(scene, "ky_character"):
        try:
            scene.ky_character = rig.name
        except (TypeError, ValueError) as exc:
            print("golden worker: could not set ky_character=%r: %s" % (rig.name, exc), file=sys.stderr)


def _first_bone(rig, *candidates):
    bones = rig.pose.bones
    for name in candidates:
        if name in bones:
            return name
    return None


def _hair_tips(rig, limit=6):
    """Deterministic selection of up to `limit` hair (or clothes fallback) chain tip bones."""
    tips = []
    for part in ("HAIR", "CLOTHES"):
        chains = sway_spring.chains(rig, part)
        for chain in sorted(chains, key=lambda c: c[0].name if c else ""):
            if chain:
                name = chain[-1].name
                if name not in tips:
                    tips.append(name)
            if len(tips) >= limit:
                return tips
    return tips


def _sample_bones(scene, rig, bone_names, frames, where="tail"):
    """Evaluate `rig` at `frames` and return {bone_name: [(x, y, z), ...]}."""
    present = [n for n in bone_names if n in rig.pose.bones]
    if not present:
        return {}
    out = {n: [] for n in present}
    for frame in frames:
        whole = math.floor(frame)
        scene.frame_set(int(whole), subframe=float(frame - whole))
        mw = rig.matrix_world
        pb = rig.pose.bones
        for name in present:
            pt = mw @ getattr(pb[name], where)
            out[name].append((float(pt.x), float(pt.y), float(pt.z)))
    return out


def _key_count(rig):
    total = 0
    for curve in anim_utils.action_fcurves(rig):
        total += len(curve.keyframe_points)
    ad = rig.animation_data
    if ad is not None:
        for track in ad.nla_tracks:
            for strip in track.strips:
                if strip.action is not None:
                    for curve in anim_utils.action_fcurves(strip.action):
                        total += len(curve.keyframe_points)
    return total


def _curve_fingerprint(rig):
    """Canonical representation of all F-curves and NLA strips on `rig` for deterministic content hashing."""
    def _dump_curves(curves):
        rows = []
        for curve in sorted(curves, key=lambda c: (c.data_path, c.array_index)):
            pts = [
                (
                    round(float(kp.co.x), 4),
                    round(float(kp.co.y), 5),
                    round(float(kp.handle_left.x), 4),
                    round(float(kp.handle_left.y), 5),
                    round(float(kp.handle_right.x), 4),
                    round(float(kp.handle_right.y), 5),
                    kp.interpolation,
                )
                for kp in curve.keyframe_points
            ]
            rows.append({"path": curve.data_path, "idx": int(curve.array_index), "keys": pts})
        return rows

    data = {"action": _dump_curves(anim_utils.action_fcurves(rig)), "nla": []}
    ad = rig.animation_data
    if ad is not None:
        for track in sorted(ad.nla_tracks, key=lambda t: t.name):
            strips = []
            for strip in sorted(track.strips, key=lambda s: (s.frame_start, s.name)):
                strips.append({
                    "name": strip.name,
                    "start": round(float(strip.frame_start), 4),
                    "end": round(float(strip.frame_end), 4),
                    "blend": strip.blend_type,
                    "influence": round(float(strip.influence), 5),
                    "curves": _dump_curves(anim_utils.action_fcurves(strip.action)) if strip.action else [],
                })
            data["nla"].append({"track": track.name, "strips": strips})
    return data


def _run_spring(scene, rig, faults):
    """Bake hair & cloth spring synchronously through Animate's real spring job."""
    has_hair = bool(sway_spring.chains(rig, "HAIR"))
    has_cloth = bool(sway_spring.chains(rig, "CLOTHES"))
    if not (has_hair or has_cloth):
        return 0
    if hasattr(scene, "ky_spring_preset_hair"):
        scene.ky_spring_preset_hair = "SOFT" if "spring-freq" in faults else "CALM"
    if hasattr(scene, "ky_spring_preset"):
        scene.ky_spring_preset = "STIFF" if "spring-freq" in faults else "CLOTH"
    if hasattr(scene, "ky_spring_collide"):
        scene.ky_spring_collide = True
    target = "BOTH" if (has_hair and has_cloth) else ("HAIR" if has_hair else "CLOTHES")
    job = sway_spring.make_spring_job(bpy.context, rig, target=target, record=True)
    return int(jobs.run_sync(job) or 0)


def _key_object_location(obj, frames, vectors):
    for frame, vec in zip(frames, vectors):
        obj.location = vec
        obj.keyframe_insert(data_path="location", frame=frame)
    for curve in anim_utils.action_fcurves(obj):
        if curve.data_path == "location":
            for kp in curve.keyframe_points:
                kp.interpolation = "LINEAR"
            curve.update()


def _key_head_yaw(rig, keys_deg):
    head = rig.pose.bones.get("head")
    if head is None:
        raise RuntimeError("Rig lacks 'head' pose bone for head_shake clip")
    mode = head.rotation_mode
    for frame, deg in sorted(keys_deg.items()):
        q = Quaternion((0.0, 0.0, 1.0), math.radians(deg))
        if mode == "QUATERNION":
            head.rotation_quaternion = q
            head.keyframe_insert(data_path="rotation_quaternion", frame=frame)
        elif mode == "AXIS_ANGLE":
            axis, angle = q.to_axis_angle()
            head.rotation_axis_angle = (angle, axis.x, axis.y, axis.z)
            head.keyframe_insert(data_path="rotation_axis_angle", frame=frame)
        else:
            head.rotation_euler = q.to_euler(mode)
            head.keyframe_insert(data_path="rotation_euler", frame=frame)


def _make_lipsync_assets(temp_dir, duration_s=10.0):
    """Synthesize a deterministic 10-second vocal WAV + lyrics text file using vowel_synth."""
    wav_path = Path(temp_dir) / "golden_vocal_10s.wav"
    lyrics_path = Path(temp_dir) / "golden_lyrics_10s.txt"
    tokens, _skipped = lyrics.syllables(LIPSYNC_TEXT)
    signal, truth, closures = vowel_synth.phrase(
        "female", tokens, seed=LIPSYNC_SEED, reduce=(0.35, 0.6), bleed=0.20,
    )
    target_samples = int(round(duration_s * vowel_synth.RATE))
    if len(signal) < target_samples:
        pad = np.zeros(target_samples - len(signal), dtype=signal.dtype)
        signal = np.concatenate([signal, pad])
    else:
        signal = signal[:target_samples]
    peak = float(np.abs(signal).max())
    if peak > 1e-9:
        signal = 0.85 * signal / peak
    with wave.open(str(wav_path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(vowel_synth.RATE)
        handle.writeframes((signal * 32767.0).astype("<i2").tobytes())
    lyrics_path.write_text(LIPSYNC_TEXT, encoding="utf-8")
    return wav_path, lyrics_path, truth, closures


def _hair_deviation_metrics(rigid_map, sprung_map, fps):
    """Compute jitter_ratio, jitter_limit, peak/mean deviation (m) across hair tips."""
    if not rigid_map or not sprung_map:
        return {"hair_tips": 0, "hair_jitter_ratio": 0.0, "hair_jitter_limit": metrics.jitter_limit(0.25, fps),
                "hair_dev_max_m": 0.0, "hair_dev_mean_m": 0.0}, {}
    jitters, all_devs = [], []
    per_tip = {}
    for name in sorted(rigid_map.keys()):
        if name not in sprung_map:
            continue
        r_pts = rigid_map[name]
        s_pts = sprung_map[name]
        jr = metrics.jitter_ratio(s_pts, reference=r_pts)
        devs = [math.sqrt(sum((a - b) ** 2 for a, b in zip(sp, rp))) for sp, rp in zip(s_pts, r_pts)]
        jitters.append(jr)
        all_devs.extend(devs)
        per_tip[name] = {
            "jitter_ratio": round(jr, 5),
            "dev_max_m": round(max(devs, default=0.0), 5),
            "dev_mean_m": round(sum(devs) / max(len(devs), 1), 5),
        }
    return {
        "hair_tips": len(per_tip),
        "hair_jitter_ratio": round(max(jitters, default=0.0), 5),
        "hair_jitter_limit": round(metrics.jitter_limit(0.25, fps), 5),
        "hair_dev_max_m": round(max(all_devs, default=0.0), 5),
        "hair_dev_mean_m": round(sum(all_devs) / max(len(all_devs), 1), 5),
    }, per_tip


def _measure_gait(scene, rig, fps, frame_start, frame_end, step=0.25):
    """Sample DEF/ORG feet and torso at subframes and run qa/metrics.py gait functions."""
    frames = metrics.subframes(frame_start, frame_end, step=step)
    times = [(f - frame_start) / float(fps) for f in frames]
    left_bone = _first_bone(rig, "DEF-foot.L", "ORG-foot.L", "foot_ik.L")
    right_bone = _first_bone(rig, "DEF-foot.R", "ORG-foot.R", "foot_ik.R")
    torso_bone = _first_bone(rig, "torso", "hips", "root")
    if not (left_bone and right_bone):
        raise RuntimeError("Rig lacks foot bones for gait measurement")
    sampled = _sample_bones(scene, rig, [left_bone, right_bone] + ([torso_bone] if torso_bone else []),
                            frames, where="head")
    left_pts = sampled[left_bone]
    right_pts = sampled[right_bone]
    torso_pts = sampled.get(torso_bone, [])

    skate_l = metrics.foot_skate(left_pts, times)
    skate_r = metrics.foot_skate(right_pts, times)
    jumps_l = metrics.velocity_jumps(left_pts, times, fps)
    jumps_r = metrics.velocity_jumps(right_pts, times, fps)
    pop_l = metrics.pop_score(left_pts, times)
    pop_r = metrics.pop_score(right_pts, times)
    spm = metrics.steps_per_minute(left_pts, right_pts, times)
    ds = metrics.double_support(left_pts, right_pts, times)

    stride_y = max(p[1] for p in left_pts) - min(p[1] for p in left_pts)
    torso_bob = (max(p[2] for p in torso_pts) - min(p[2] for p in torso_pts)) if torso_pts else 0.0
    forward_dist = (math.hypot(torso_pts[-1][0] - torso_pts[0][0], torso_pts[-1][1] - torso_pts[0][1])
                    if len(torso_pts) >= 2 else 0.0)
    max_jump = max([j for _, j in jumps_l + jumps_r], default=0.0)

    summary = {
        "foot_skate_m": round(max(skate_l.worst, skate_r.worst), 5),
        "velocity_jump_max_cm_f": round(max_jump, 5),
        "pop_score": round(max(pop_l, pop_r), 5),
        "steps_per_minute": round(spm, 3),
        "double_support": round(ds, 5),
        "stride_range_m": round(stride_y, 5),
        "torso_bob_m": round(torso_bob, 5),
        "forward_distance_m": round(forward_dist, 5),
    }
    # Keep whole-frame samples in the per-frame metrics JSON so it stays compact and readable.
    whole_stride = int(round(1.0 / step))
    per_frame = {
        "frames": [int(round(frames[i])) for i in range(0, len(frames), whole_stride)],
        "left_foot": [[round(v, 5) for v in left_pts[i]] for i in range(0, len(frames), whole_stride)],
        "right_foot": [[round(v, 5) for v in right_pts[i]] for i in range(0, len(frames), whole_stride)],
        "torso": [[round(v, 5) for v in torso_pts[i]] for i in range(0, len(frames), whole_stride)]
        if torso_pts else [],
    }
    return summary, per_frame


def _build_walk(scene, rig, fps, frame_end, forward, faults):
    scene.ky_walk_style = "CASUAL"
    scene.ky_walk_body = "FEMALE"
    scene.ky_walk_mode = "FORWARD" if forward else "IN_PLACE"
    scene.ky_walk_cycles = 3
    params = walk_generator.params_from_scene(scene)
    if "walk-stride" in faults:
        params["stride"] = float(params.get("stride", 1.0)) * 1.25
    walk_generator.make_walk(rig, 1, params, forward=forward, cycles=3, rate=scene)

    frames = list(range(1, frame_end + 1))
    hair_tips = _hair_tips(rig) if forward else []
    rigid_hair = _sample_bones(scene, rig, hair_tips, frames, where="tail") if hair_tips else {}
    spring_bones = _run_spring(scene, rig, faults) if forward else 0
    sprung_hair = _sample_bones(scene, rig, hair_tips, frames, where="tail") if hair_tips else {}

    summary, per_frame = _measure_gait(scene, rig, fps, 1, frame_end, step=0.25)
    if forward:
        hair_sum, hair_tips_info = _hair_deviation_metrics(rigid_hair, sprung_hair, fps)
        summary.update(hair_sum)
        summary["spring_bones"] = spring_bones
        per_frame["hair_tips"] = hair_tips_info
    summary["key_count"] = _key_count(rig)
    return summary, per_frame


def _build_dance_128(scene, rig, fps, frame_end, faults):
    period = (60.0 / 128.0) * float(fps)
    style_key = scene.ky_bounce_style if scene.ky_bounce_style in bounce.STYLES else next(iter(bounce.STYLES))
    style = dict(bounce.STYLES[style_key], side=1.0)
    strength = 0.70 if "dance-strength" in faults else 1.0
    bounce.make_bounce(scene, rig, 1, frame_end, period, 1.0, style, strength=strength, half=False, chest=0.0,
                       phrasing=0.5, blend_in=0.25, blend_out=0.25, arms=True)

    frames = list(range(1, frame_end + 1))
    times = [(f - 1) / float(fps) for f in frames]
    hair_tips = _hair_tips(rig)
    rigid_hair = _sample_bones(scene, rig, hair_tips, frames, where="tail") if hair_tips else {}
    spring_bones = _run_spring(scene, rig, faults)
    sprung_hair = _sample_bones(scene, rig, hair_tips, frames, where="tail") if hair_tips else {}

    torso_bone = _first_bone(rig, "torso", "hips", "root")
    hand_l = _first_bone(rig, "hand_ik.L", "hand_fk.L", "DEF-hand.L")
    watch = [b for b in (torso_bone, hand_l) if b]
    body = _sample_bones(scene, rig, watch, frames, where="head")
    torso_z = [p[2] for p in body.get(torso_bone, [])]
    cpm = metrics.cycles_per_minute(torso_z, times) if len(torso_z) >= 3 else 0.0
    vert_range = (max(torso_z) - min(torso_z)) if torso_z else 0.0
    hand_pts = body.get(hand_l, [])
    hand_range = (max(p[2] for p in hand_pts) - min(p[2] for p in hand_pts)) if hand_pts else 0.0

    hair_sum, hair_tips_info = _hair_deviation_metrics(rigid_hair, sprung_hair, fps)
    summary = {
        "cycles_per_minute": round(cpm, 3),
        "vertical_range_m": round(vert_range, 5),
        "hand_range_m": round(hand_range, 5),
        "spring_bones": spring_bones,
        "key_count": _key_count(rig),
    }
    summary.update(hair_sum)
    per_frame = {
        "frames": frames,
        "torso_z": [round(z, 5) for z in torso_z],
        "hair_tips": hair_tips_info,
    }
    return summary, per_frame


def _build_object_jump(scene, rig, fps, frame_end, faults):
    frames = list(range(1, frame_end + 1))
    takeoff, flight, height = 0.5, 0.5, 0.30
    base = rig.location.copy()
    vectors = []
    for frame in frames:
        t = (frame - 1) / float(fps) - takeoff
        z = 4.0 * height * (t / flight) * (1.0 - t / flight) if 0.0 <= t <= flight else 0.0
        vectors.append(base + Vector((0.0, 0.0, z)))
    _key_object_location(rig, frames, vectors)

    hair_tips = _hair_tips(rig)
    rigid_hair = _sample_bones(scene, rig, hair_tips, frames, where="tail") if hair_tips else {}
    spring_bones = _run_spring(scene, rig, faults)
    sprung_hair = _sample_bones(scene, rig, hair_tips, frames, where="tail") if hair_tips else {}

    hair_sum, hair_tips_info = _hair_deviation_metrics(rigid_hair, sprung_hair, fps)
    land_start = int(round((takeoff + flight) * fps))
    land_end = min(len(frames), land_start + int(round(0.4 * fps)))
    landing_lag = 0.0
    for name in rigid_hair:
        for i in range(land_start, land_end):
            d = math.sqrt(sum((a - b) ** 2 for a, b in zip(sprung_hair[name][i], rigid_hair[name][i])))
            landing_lag = max(landing_lag, d)

    summary = {
        "jump_height_m": height,
        "landing_lag_m": round(landing_lag, 5),
        "spring_bones": spring_bones,
        "key_count": _key_count(rig),
    }
    summary.update(hair_sum)
    per_frame = {
        "frames": frames,
        "rig_z": [round(float(v.z), 5) for v in vectors],
        "hair_tips": hair_tips_info,
    }
    return summary, per_frame


def _build_head_shake(scene, rig, fps, frame_end, faults):
    step_at = 0.5
    over_s = 0.15
    turn_deg = 60.0
    f0 = 1 + int(round(step_at * fps))
    f1 = f0 + max(1, int(round(over_s * fps)))
    _key_head_yaw(rig, {1: 0.0, f0: 0.0, f1: turn_deg, frame_end: turn_deg})

    frames = list(range(1, frame_end + 1))
    times = [(f - 1) / float(fps) for f in frames]
    hair_tips = _hair_tips(rig)
    rigid_hair = _sample_bones(scene, rig, hair_tips, frames, where="tail") if hair_tips else {}
    spring_bones = _run_spring(scene, rig, faults)
    sprung_hair = _sample_bones(scene, rig, hair_tips, frames, where="tail") if hair_tips else {}
    head_pts = _sample_bones(scene, rig, ["head"], frames, where="head").get("head", [])

    hair_sum, hair_tips_info = _hair_deviation_metrics(rigid_hair, sprung_hair, fps)
    freq_hz, overshoot, settle_s = 0.0, 0.0, 0.0
    if hair_tips and head_pts:
        pivot = head_pts[0]
        tip_name = hair_tips[0]
        az = [math.degrees(math.atan2(p[0] - pivot[0], -(p[1] - pivot[1]))) for p in sprung_hair[tip_name]]
        # Unwrap azimuth so step_response sees a continuous curve.
        unwrapped = [az[0]]
        for val in az[1:]:
            delta = (val - unwrapped[-1] + 180.0) % 360.0 - 180.0
            unwrapped.append(unwrapped[-1] + delta)
        try:
            resp = metrics.step_response(times, unwrapped, step_time=step_at)
            freq_hz = resp.frequency
            overshoot = resp.overshoot
            settle_s = resp.settle if math.isfinite(resp.settle) else -1.0
        except ValueError:
            freq_hz, overshoot, settle_s = 0.0, 0.0, 0.0

    summary = {
        "step_frequency_hz": round(freq_hz, 4),
        "step_overshoot": round(overshoot, 4),
        "step_settle_s": round(settle_s, 4),
        "spring_bones": spring_bones,
        "key_count": _key_count(rig),
    }
    summary.update(hair_sum)
    per_frame = {
        "frames": frames,
        "hair_tips": hair_tips_info,
    }
    return summary, per_frame


def _build_lipsync_10s(scene, rig, fps, frame_end, temp_dir):
    wav_path, lyrics_path, _truth, closures = _make_lipsync_assets(temp_dir, duration_s=10.0)
    lipsync.make_lipsync(scene, rig, str(wav_path), 1, strength=1.0, add_audio=False,
                         lyrics_path=str(lyrics_path))

    holder = face_sliders.owner(rig)
    mouth_map = lipsync.mouth_keys(rig)
    vowel_props = []
    for vowel in lipsync.VOWELS:
        key_name = mouth_map.get(vowel)
        if key_name:
            prop = face_sliders.prop_name(key_name)
            if prop not in vowel_props:
                vowel_props.append(prop)
    if not vowel_props and mouth_map.get("OPEN"):
        vowel_props.append(face_sliders.prop_name(mouth_map["OPEN"]))

    frames = list(range(1, frame_end + 1))
    openness = []
    for frame in frames:
        scene.frame_set(frame)
        val = sum(float(holder.get(prop, 0.0)) for prop in vowel_props)
        openness.append(val)

    closure_indices = [min(len(openness) - 1, max(0, int(round(((s + e) * 0.5) * fps)))) for s, e in closures]
    runs = metrics.closed_runs(openness, threshold=0.1)
    holds = metrics.mbp_holds(openness, closure_indices, threshold=0.1, reach=2) if closure_indices else []
    active = sum(1 for v in openness if v >= 0.1)

    summary = {
        "openness_peak": round(max(openness, default=0.0), 5),
        "openness_mean": round(sum(openness) / max(len(openness), 1), 5),
        "active_frames": active,
        "closed_run_count": len(runs),
        "mbp_events": len(holds),
        "mbp_hold_min_frames": min(holds, default=0),
        "mbp_hold_mean_frames": round(sum(holds) / max(len(holds), 1), 3),
        "key_count": _key_count(rig),
    }
    per_frame = {
        "frames": frames,
        "openness": [round(v, 5) for v in openness],
        "mbp_holds": holds,
    }
    return summary, per_frame


def _append_source_character(scene, source_blend):
    """Append a second character rig + its meshes beside the target (same pattern as qa/q05_retarget.py)."""
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(str(source_blend)) as (found, wanted):
        wanted.objects = list(found.objects)
    added = [obj for obj in wanted.objects if obj is not None]
    rigs = [obj for obj in added if obj.type == "ARMATURE" and obj.get("gacha_game")]
    if not rigs:
        rigs = [obj for obj in added if obj.type == "ARMATURE"]
    if not rigs:
        raise RuntimeError("Source blend %s has no character rig" % source_blend)
    source_rig = rigs[0]
    for obj in added:
        if obj is source_rig or obj.parent is source_rig or any(
                m.type == "ARMATURE" and m.object is source_rig for m in getattr(obj, "modifiers", [])):
            if obj.name not in scene.collection.objects:
                scene.collection.objects.link(obj)
        elif obj not in before:
            bpy.data.objects.remove(obj, do_unlink=True)
    source_rig.location.x -= 1.2
    bpy.context.view_layer.update()
    return source_rig


def _build_copy_motion(scene, target_rig, source_blend, fps, frame_end, faults):
    if source_blend is None:
        # Synthetic mode: the synthetic base file already holds both Hero and Twin.
        rigs = pm.find_characters(scene)
        source_rig = next((r for r in rigs if r is not target_rig), None)
        if source_rig is None:
            raise RuntimeError("Synthetic scene needs two rigs for copy_motion")
    else:
        source_rig = _append_source_character(scene, source_blend)

    # Drive source with a deterministic walk cycle (+ optional walk-stride fault).
    _select_only(scene, source_rig)
    scene.ky_walk_style = "CASUAL"
    scene.ky_walk_body = "FEMALE"
    scene.ky_walk_mode = "IN_PLACE"
    scene.ky_walk_cycles = 2
    params = walk_generator.params_from_scene(scene)
    if "walk-stride" in faults:
        params["stride"] = float(params.get("stride", 1.0)) * 1.25
    walk_generator.make_walk(source_rig, 1, params, forward=False, cycles=2, rate=scene)

    # Copy motion from source onto target via Animate's real Copy Motion job.
    _select_only(scene, target_rig)
    if hasattr(scene, "ky_keys_every_frame"):
        scene.ky_keys_every_frame = False
    job = copy_motion.copy_job(
        bpy.context, source_rig, target_rig, 1, frame_end,
        part="WHOLE", body=True, face=True, move=True, hair=False, limbs="IK",
    )
    jobs.run_sync(job)

    summary, per_frame = _measure_gait(scene, target_rig, fps, 1, frame_end, step=0.25)
    summary["key_count"] = _key_count(target_rig)
    return summary, per_frame


def _run_task(task, out_dir, save_blend, faults, temp_dir):
    char_id = task["character"]
    clip_id = task["clip"]
    fps = int(task["fps"])
    duration_s = float(task["duration_s"])
    frame_start = 1
    frame_end = int(round(duration_s * fps))
    eid = common.entry_id(char_id, clip_id, fps)

    source_blend = Path(task["target_blend"])
    if not source_blend.is_file():
        raise FileNotFoundError("Missing harness blend: %s" % source_blend)

    random.seed(0)
    np.random.seed(0)
    bpy.ops.wm.open_mainfile(filepath=str(source_blend), load_ui=False)
    scene = bpy.context.scene
    scene.render.fps = fps
    scene.render.fps_base = 1.0
    scene.use_preview_range = False
    scene.frame_start = frame_start
    scene.frame_end = frame_end
    scene.frame_set(frame_start)

    rig = _find_rig(scene, prefer_name=task.get("prefer_rig"))
    _select_only(scene, rig)

    if clip_id == "walk_in_place":
        summary, per_frame = _build_walk(scene, rig, fps, frame_end, forward=False, faults=faults)
    elif clip_id == "walk_forward":
        summary, per_frame = _build_walk(scene, rig, fps, frame_end, forward=True, faults=faults)
    elif clip_id == "dance_128":
        summary, per_frame = _build_dance_128(scene, rig, fps, frame_end, faults=faults)
    elif clip_id == "object_jump":
        summary, per_frame = _build_object_jump(scene, rig, fps, frame_end, faults=faults)
    elif clip_id == "head_shake":
        summary, per_frame = _build_head_shake(scene, rig, fps, frame_end, faults=faults)
    elif clip_id == "lipsync_10s":
        summary, per_frame = _build_lipsync_10s(scene, rig, fps, frame_end, temp_dir=temp_dir)
    elif clip_id == "copy_motion":
        src = Path(task["source_blend"]) if task.get("source_blend") else None
        summary, per_frame = _build_copy_motion(scene, rig, src, fps, frame_end, faults=faults)
    else:
        raise ValueError("Unknown clip id %r" % clip_id)

    scene.frame_set(frame_start)
    blend_rel = "%s/%s_%dfps.blend" % (char_id, clip_id, fps)
    metrics_rel = "%s/%s_%dfps.metrics.json" % (char_id, clip_id, fps)
    out_blend = (out_dir / blend_rel).resolve()
    out_metrics = (out_dir / metrics_rel).resolve()
    out_blend.parent.mkdir(parents=True, exist_ok=True)

    # Safety: never overwrite the input harness blend.
    if os.path.realpath(str(out_blend)) == os.path.realpath(str(source_blend)):
        raise RuntimeError("Refusing to overwrite source blend %s" % source_blend)

    if save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), copy=True, compress=True)

    metrics_payload = {
        "schema": common.SCHEMA_VERSION,
        "id": eid,
        "character": char_id,
        "clip": clip_id,
        "fps": fps,
        "frame_start": frame_start,
        "frame_end": frame_end,
        "duration_s": duration_s,
        "summary": summary,
        "per_frame": per_frame,
    }
    content_payload = {
        "id": eid,
        "fps": fps,
        "frame_start": frame_start,
        "frame_end": frame_end,
        "summary": summary,
        "per_frame": per_frame,
        "curves": _curve_fingerprint(rig),
    }
    metrics_hash = common.canonical_hash(metrics_payload)
    content_hash = common.canonical_hash(content_payload)
    metrics_payload["metrics_hash"] = metrics_hash
    metrics_payload["content_hash"] = content_hash
    out_metrics.write_text(json.dumps(metrics_payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    entry = {
        "id": eid,
        "character": char_id,
        "character_name": task["character_name"],
        "game": task["game"],
        "harness_key": task.get("harness_key", ""),
        "clip": clip_id,
        "fps": fps,
        "frame_start": frame_start,
        "frame_end": frame_end,
        "duration_s": duration_s,
        "blend_rel": blend_rel,
        "metrics_rel": metrics_rel,
        "content_hash": content_hash,
        "metrics_hash": metrics_hash,
        "summary": summary,
        "status": "ok",
    }
    if clip_id == "copy_motion":
        entry["pair_requested"] = task.get("pair_requested", common.COPY_PAIR["pair_requested"])
        entry["pair_actual"] = task.get("pair_actual", "")
        entry["source_character"] = task.get("source_character", "")
        entry["target_character"] = task.get("target_character", task["character_name"])
        entry["fallback_reason"] = task.get("fallback_reason", "")
    return entry


def main():
    out_dir = common.guard_output_dir(Path(JOB["out_dir"]), repo_root=CHECKOUT)
    out_dir.mkdir(parents=True, exist_ok=True)
    save_blend = bool(JOB.get("save_blend", True))
    faults = list(JOB.get("faults") or [])
    result_path = Path(JOB["result_path"])

    entries = {}
    errors = []
    temp_dir = Path(tempfile.mkdtemp(prefix="animate_golden_work_"))
    try:
        for task in JOB["tasks"]:
            eid = common.entry_id(task["character"], task["clip"], int(task["fps"]))
            try:
                entry = _run_task(task, out_dir, save_blend, faults, temp_dir)
                entries[eid] = entry
                print("GOLDEN OK %s content=%s metrics=%s" % (
                    eid, entry["content_hash"][:10], entry["metrics_hash"][:10]), flush=True)
            except Exception as exc:
                tb = traceback.format_exc().strip().splitlines()
                msg = "%s: %s" % (type(exc).__name__, exc)
                errors.append({"id": eid, "error": msg, "tail": tb[-3:]})
                entries[eid] = {
                    "id": eid,
                    "character": task["character"],
                    "character_name": task["character_name"],
                    "game": task["game"],
                    "harness_key": task.get("harness_key", ""),
                    "clip": task["clip"],
                    "fps": int(task["fps"]),
                    "frame_start": 1,
                    "frame_end": int(round(float(task["duration_s"]) * int(task["fps"]))),
                    "duration_s": float(task["duration_s"]),
                    "blend_rel": "%s/%s_%dfps.blend" % (task["character"], task["clip"], int(task["fps"])),
                    "metrics_rel": "%s/%s_%dfps.metrics.json" % (task["character"], task["clip"], int(task["fps"])),
                    "content_hash": "",
                    "metrics_hash": "",
                    "summary": {},
                    "status": "error",
                    "error": msg,
                }
                print("GOLDEN FAIL %s - %s" % (eid, msg), flush=True)
    finally:
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

    payload = {
        "addon_origin": ADDON_ORIGIN,
        "blender_version": bpy.app.version_string,
        "entries": entries,
        "errors": errors,
    }
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
